"""Retained Abandonment Issues presentation state and runtime bridge.

Provider, cache, selection, refresh and rotation cadence remain owned by the
existing neutral Abandonment runtime. This module owns only accepted retained
state, semantic action admission and presentation-only configuration.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor

from core.settings.default_contract import require_canonical_default
from ui.resources.assets import resource_url
from core.steam.abandonment_issues import AbandonmentSelection, parse_appid_list
from rendering.custom_child_geometry import (
    CustomChildSize,
    child_role_map,
    clamp_child_geometry,
)
from rendering.widget_descriptors import get_widget_runtime_descriptor
from widgets.steam_abandonment_preparation import (
    AbandonmentPreparedPresentation,
    AbandonmentRuntimeConfig,
)
from widgets.steam_abandonment_layout import (
    abandonment_authored_size,
    abandonment_field_slot_count,
    normalize_abandonment_artwork_shape,
    normalize_abandonment_artwork_size,
)
from widgets.steam_card_models import (
    SteamCardViewModel,
    build_steam_connect_required_view_model,
)

from .work_suspension import ProviderWorkSuspension
from .host import (
    OrdinaryWidgetPresentationHost,
    OverlayCardStyle,
    OverlayWidgetGeometry,
    RetainedOverlayWidget,
)
from .theme_projection import (
    configured_rgba_override,
    resolve_card_surface_colors,
    resolve_header_colors,
    resolve_primary_text_color,
    resolve_rgba_role,
    tile_wash,
)
from .steam_common import (
    SteamCardFieldListModel,
    SteamSemanticPalette,
    accepted_local_image_source,
    as_bool,
    bounded_float,
    bounded_int,
    optional_appid,
    project_steam_card_style,
    project_steam_semantic_palette,
    rgba,
)


_STEAM_LOGO = resource_url("branding/logos/Steam_Logo_Cropped.png")
_STEAM_DEFAULTS = require_canonical_default("widgets.steam")
_ABANDONMENT_DEFAULTS = require_canonical_default("widgets.abandonment_issues")
if not isinstance(_STEAM_DEFAULTS, Mapping) or not isinstance(_ABANDONMENT_DEFAULTS, Mapping):
    raise TypeError("Canonical Steam/Abandonment defaults must be mappings")

_FIELD_IDS: tuple[str, ...] = (
    "playtime",
    "achievements",
    "last_unlock",
    "last_played",
    "archive_class",
    "queue",
    "source",
    "pinned",
)
_FIELD_DEFAULTS: tuple[tuple[str, bool], ...] = tuple(
    (field_id, bool(_ABANDONMENT_DEFAULTS[f"show_{field_id}"]))
    for field_id in _FIELD_IDS
)


@dataclass(frozen=True)
class AbandonmentIssuesPresentationConfig:
    font_family: str
    font_size: int
    text_color: tuple[int, int, int, int]
    show_background: bool
    background_color: tuple[int, int, int, int]
    background_opacity: float
    border_color: tuple[int, int, int, int]
    border_opacity: float
    header_fill_color: tuple[int, int, int, int]
    header_border_color: tuple[int, int, int, int]
    header_text_color: tuple[int, int, int, int]
    semantic_palette: SteamSemanticPalette
    selection_mode: str
    pinned_appid: int | None
    minimum_playtime_minutes: int
    preferred_max_playtime_minutes: int
    preferred_max_unlocked_achievements: int
    minimum_inactivity_days: int
    preferred_minimum_inactivity_days: int
    never_show_appids: tuple[int, ...]
    field_visibility: tuple[tuple[str, bool], ...]
    show_rediscovery_message: bool
    show_artwork: bool
    artwork_shape: str
    artwork_size: int
    accent_color: tuple[int, int, int, int]
    guilt_desaturater: bool
    guilt_desaturation_strength: int
    refresh_minutes: int
    show_connection_info_icon: bool

    @classmethod
    def from_widgets_mapping(
        cls,
        widgets: Mapping[str, object],
    ) -> "AbandonmentIssuesPresentationConfig":
        """Project canonical shared-Steam and Abandonment settings."""

        default_shared = _STEAM_DEFAULTS
        default_card = _ABANDONMENT_DEFAULTS
        shared = widgets.get("steam", {}) if isinstance(widgets, Mapping) else {}
        card = (
            widgets.get("abandonment_issues", {})
            if isinstance(widgets, Mapping)
            else {}
        )
        merged_shared = dict(default_shared)
        merged_card = dict(default_card)
        if isinstance(shared, Mapping):
            merged_shared.update(shared)
        if isinstance(card, Mapping):
            merged_card.update(card)

        field_visibility = tuple(
            (
                field_id,
                as_bool(
                    merged_card.get(f"show_{field_id}"),
                    bool(default_card[f"show_{field_id}"]),
                ),
            )
            for field_id in _FIELD_IDS
        )
        config = cls(
            font_family=str(
                merged_card.get("font_family") or default_card["font_family"]
            ),
            font_size=bounded_int(
                merged_card.get("font_size"),
                int(default_card["font_size"]),
                8,
                96,
            ),
            text_color=rgba(
                merged_card.get("color"),
                tuple(default_card["color"]),
            ),
            show_background=as_bool(
                merged_card.get("show_background"),
                bool(default_card["show_background"]),
            ),
            background_color=rgba(
                merged_card.get("bg_color"),
                tuple(default_card["bg_color"]),
            ),
            background_opacity=bounded_float(
                merged_card.get("bg_opacity"),
                float(default_card["bg_opacity"]),
                0.0,
                1.0,
            ),
            border_color=rgba(
                merged_card.get("border_color"),
                tuple(default_card["border_color"]),
            ),
            border_opacity=bounded_float(
                merged_card.get("border_opacity"),
                float(default_card["border_opacity"]),
                0.0,
                1.0,
            ),
            header_fill_color=rgba(
                merged_card.get("header_fill_color"),
                tuple(default_card["header_fill_color"]),
            ),
            header_border_color=rgba(
                merged_card.get("header_border_color"),
                tuple(default_card["header_border_color"]),
            ),
            header_text_color=rgba(
                merged_card.get("header_text_color"),
                tuple(default_card["header_text_color"]),
            ),
            selection_mode=str(
                merged_card.get("selection_mode") or default_card["selection_mode"]
            ),
            pinned_appid=optional_appid(merged_card.get("pinned_appid")),
            minimum_playtime_minutes=bounded_int(
                merged_card.get("minimum_playtime_minutes"),
                int(default_card["minimum_playtime_minutes"]),
                0,
                1_000_000,
            ),
            preferred_max_playtime_minutes=bounded_int(
                merged_card.get("preferred_max_playtime_hours"),
                int(default_card["preferred_max_playtime_hours"]),
                1,
                100_000,
            )
            * 60,
            preferred_max_unlocked_achievements=bounded_int(
                merged_card.get("preferred_max_unlocked_achievements"),
                int(default_card["preferred_max_unlocked_achievements"]),
                0,
                100_000,
            ),
            minimum_inactivity_days=bounded_int(
                merged_card.get("minimum_inactivity_weeks"),
                int(default_card["minimum_inactivity_weeks"]),
                0,
                100_000,
            )
            * 7,
            preferred_minimum_inactivity_days=bounded_int(
                merged_card.get("preferred_minimum_inactivity_weeks"),
                int(default_card["preferred_minimum_inactivity_weeks"]),
                0,
                100_000,
            )
            * 7,
            never_show_appids=parse_appid_list(
                merged_card.get("never_show_appids", default_card["never_show_appids"])
            ),
            field_visibility=field_visibility,
            show_rediscovery_message=as_bool(
                merged_card.get("show_rediscovery_message"),
                bool(default_card["show_rediscovery_message"]),
            ),
            show_artwork=as_bool(
                merged_card.get("show_artwork"),
                bool(default_card["show_artwork"]),
            ),
            artwork_shape=normalize_abandonment_artwork_shape(
                merged_card.get("artwork_shape", default_card["artwork_shape"])
            ),
            artwork_size=normalize_abandonment_artwork_size(
                merged_card.get("artwork_size", default_card["artwork_size"])
            ),
            accent_color=rgba(
                merged_card.get("accent_color"),
                tuple(default_card["accent_color"]),
            ),
            guilt_desaturater=as_bool(
                merged_card.get("guilt_desaturater"),
                bool(default_card["guilt_desaturater"]),
            ),
            guilt_desaturation_strength=bounded_int(
                merged_card.get("guilt_desaturation_strength"),
                int(default_card["guilt_desaturation_strength"]),
                0,
                100,
            ),
            refresh_minutes=bounded_int(
                merged_shared.get("refresh_minutes"),
                int(default_shared["refresh_minutes"]),
                5,
                1440,
            ),
            semantic_palette=SteamSemanticPalette(),
            show_connection_info_icon=as_bool(
                merged_shared.get("show_connection_info_icon"),
                bool(default_shared["show_connection_info_icon"]),
            ),
        )
        header_fill, header_border, header_text = resolve_header_colors(
            "abandonment_issues",
            values=card if isinstance(card, Mapping) else {},
            defaults=default_card if isinstance(default_card, Mapping) else {},
            fill=config.header_fill_color,
            border=config.header_border_color,
            text=config.header_text_color,
        )
        accent_override = configured_rgba_override(
            card if isinstance(card, Mapping) else {},
            default_card if isinstance(default_card, Mapping) else {},
            "accent_color",
            config.accent_color,
        )
        accent_color = resolve_rgba_role(
            "abandonment_issues.accent",
            local_roles={"local.accent": config.accent_color},
            fallback=config.accent_color,
            explicit=accent_override,
        )
        accent_r, accent_g, accent_b, _ = accent_color
        semantic_palette = project_steam_semantic_palette(
            fallback=SteamSemanticPalette(
                info_text=(30, 20, 10, 230),
                artwork_surface=(20, 21, 24, 190),
                artwork_border=(accent_r, accent_g, accent_b, 199),
                artwork_stripe=(255, 255, 255, 38),
                artwork_gradient_start=(accent_r, accent_g, accent_b, 79),
                artwork_gradient_middle=(72, 48, 32, 150),
                artwork_gradient_end=(18, 20, 23, 205),
                metric_surface=(accent_r, accent_g, accent_b, 69),
                metric_border=(accent_r, accent_g, accent_b, 199),
                metric_inner_border=(accent_r, accent_g, accent_b, 99),
                metric_separator=(accent_r, accent_g, accent_b, 110),
            )
        )
        card_background, card_border = resolve_card_surface_colors(
            values=card if isinstance(card, Mapping) else {},
            defaults=default_card if isinstance(default_card, Mapping) else {},
            background_color=config.background_color,
            background_opacity=config.background_opacity,
            border_color=config.border_color,
            border_opacity=config.border_opacity,
        )
        text_color = resolve_primary_text_color(
            values=card if isinstance(card, Mapping) else {},
            defaults=default_card if isinstance(default_card, Mapping) else {},
            text_color=config.text_color,
        )
        return replace(
            config,
            text_color=text_color,
            accent_color=accent_color,
            background_color=card_background,
            background_opacity=1.0,
            border_color=card_border,
            border_opacity=1.0,
            header_fill_color=header_fill,
            header_border_color=header_border,
            header_text_color=header_text,
            semantic_palette=semantic_palette,
        )

    @property
    def runtime_config(self) -> AbandonmentRuntimeConfig:
        return AbandonmentRuntimeConfig(
            selection=AbandonmentSelection(
                mode=self.selection_mode,
                pinned_appid=self.pinned_appid,
                minimum_playtime_minutes=self.minimum_playtime_minutes,
                preferred_max_playtime_minutes=self.preferred_max_playtime_minutes,
                preferred_max_unlocked_achievements=(
                    self.preferred_max_unlocked_achievements
                ),
                minimum_inactivity_days=self.minimum_inactivity_days,
                preferred_minimum_inactivity_days=(
                    self.preferred_minimum_inactivity_days
                ),
                never_show_appids=self.never_show_appids,
            ),
            field_visibility=dict(self.field_visibility),
            show_artwork=self.show_artwork,
            artwork_shape=self.artwork_shape,
            guilt_desaturater=self.guilt_desaturater,
            guilt_desaturation_strength=self.guilt_desaturation_strength,
            refresh_minutes=self.refresh_minutes,
            show_connection_info_icon=self.show_connection_info_icon,
            show_rediscovery_message=self.show_rediscovery_message,
        )

    @property
    def authored_size(self) -> tuple[float, float]:
        size = abandonment_authored_size(
            show_artwork=self.show_artwork,
            artwork_shape=self.artwork_shape,
            artwork_size=self.artwork_size,
            field_count=abandonment_field_slot_count(
                dict(self.field_visibility)
            ),
        )
        return float(size.width()), float(size.height())


@dataclass(frozen=True)
class AbandonmentIssuesPresentationStyle:
    card_style: OverlayCardStyle
    text_shadow_enabled: bool
    text_shadow_soft: bool
    text_shadow_color: QColor
    text_shadow_offset_x: float
    text_shadow_offset_y: float

    @classmethod
    def project(
        cls,
        config: AbandonmentIssuesPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> "AbandonmentIssuesPresentationStyle":
        projection = project_steam_card_style(
            show_background=config.show_background,
            background_color=config.background_color,
            background_opacity=config.background_opacity,
            border_color=config.border_color,
            border_opacity=config.border_opacity,
            shadow_values=shadow_values,
            border_width=border_width,
        )
        return cls(
            card_style=projection.card_style,
            text_shadow_enabled=projection.text_shadow_enabled,
            text_shadow_soft=projection.text_shadow_soft,
            text_shadow_color=projection.text_shadow_color,
            text_shadow_offset_x=projection.text_shadow_offset_x,
            text_shadow_offset_y=projection.text_shadow_offset_y,
        )


@dataclass(frozen=True)
class AbandonmentIssuesPresentationSnapshot:
    config: AbandonmentIssuesPresentationConfig
    style: AbandonmentIssuesPresentationStyle
    card: SteamCardViewModel
    artwork_source: str = ""
    artwork_identity: str = ""
    desaturation_bucket: int = 0
    interaction_enabled: bool = False


class AbandonmentIssuesPresentationModel(QObject):
    """Stable retained state for one archival Abandonment card."""

    stateChanged = Signal()
    customGeometryChanged = Signal()
    fadeRequested = Signal()
    contentTransitionRequested = Signal()

    def __init__(
        self,
        config: AbandonmentIssuesPresentationConfig,
        style: AbandonmentIssuesPresentationStyle,
        *,
        runtime_service: Any | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._snapshot = AbandonmentIssuesPresentationSnapshot(
            config=config,
            style=style,
            card=build_steam_connect_required_view_model("abandonment_issues"),
        )
        self._field_model = SteamCardFieldListModel(self)
        self._runtime_service = runtime_service
        self._runtime_attached = False
        self._active = False
        self._retired = False
        self._pending_presentation: AbandonmentPreparedPresentation | None = None
        # CUSTOM-only logical canvas; Settings-authored geometry remains the
        # baseline and corner/wheel scaling remains one shared outer transform.
        self._content_extent: tuple[int, int] | None = None
        # CUSTOM child geometry stays presentation-local. The shared CUSTOM
        # session owns normalized persistence in size_payload.child_geometry;
        # Abandonment only projects descriptor-admitted retained presentation state.
        self._custom_header_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_header_alignment = "left"
        self._custom_header_anchor = ""
        self._custom_artwork_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_backlog_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_game_name_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_game_name_alignment = "left"
        self._custom_flavour_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_flavour_alignment = "left"
        self._custom_last_visit_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_last_visit_alignment = "left"
        self._custom_shelf_group_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_shelf_group_alignment = "left"
        descriptor = get_widget_runtime_descriptor("abandonment_issues")
        if descriptor is None or not descriptor.custom_child_roles:
            raise RuntimeError("Abandonment CUSTOM child-role descriptor is missing")
        self._custom_child_roles = child_role_map(descriptor.custom_child_roles)
        self._pending_manual_refresh = False
        self._pending_rotation = False
        self._work_suspension = ProviderWorkSuspension("Abandonment Issues")

    @property
    def config(self) -> AbandonmentIssuesPresentationConfig:
        return self._snapshot.config

    @property
    def style(self) -> AbandonmentIssuesPresentationStyle:
        return self._snapshot.style

    @property
    def card(self) -> SteamCardViewModel:
        return self._snapshot.card

    @property
    def field_model(self) -> SteamCardFieldListModel:
        return self._field_model

    @property
    def is_active(self) -> bool:
        return self._active and not self._retired

    @property
    def has_pending_transition(self) -> bool:
        return self._pending_presentation is not None

    def is_abandonment_consumer_alive(self) -> bool:
        return self.is_active

    def set_runtime_service(self, service: Any) -> None:
        if self._retired or self._active:
            raise RuntimeError(
                "cannot replace Abandonment runtime after activation"
            )
        if self._runtime_service is service:
            return
        if self._runtime_service is not None:
            raise RuntimeError(
                "Abandonment presentation already has a runtime service"
            )
        self._runtime_service = service

    def _admission_settled(self) -> bool:
        """Whether the runtime's startup has completed (its cache load landed, artwork included): ``connect_required`` is
        both the placeholder before the load and the final no-connection card, so the runtime says when it is done."""
        service = self._runtime_service
        return bool(service is not None and service.is_settled())

    def on_runtime_settled(self) -> None:
        """The runtime's startup settled without a change signal (a cache miss, a landed artwork)."""
        self._work_suspension.check()

    def set_presentation_covered(self, covered: bool) -> bool:
        """The display's widget work suspension edge (the Expanded Visualizer's cover, or the saver paused): the
        provider's cadence stops while suspended and resumes with the runtime's own cadence at the lift
        (``rendering.quick.widgets.work_suspension``). Bound by the retained presentation to its widget's cover edge."""
        return self._work_suspension.apply(covered, self._runtime_service, active=self._active and not self._retired)

    def activate(self, thread_manager: Any | None = None) -> bool:
        if self._retired:
            raise RuntimeError("cannot activate a retired Abandonment model")
        if self._active:
            return True
        service = self._runtime_service
        if service is not None:
            if thread_manager is None:
                raise RuntimeError("Abandonment runtime activation requires ThreadManager")
            service.configure(self.config.runtime_config)
            service.set_thread_manager(thread_manager)
            service.attach_consumer(self)
            self._runtime_attached = True
        self._active = True
        if service is not None and not service.start(start_fade_after_load=True):
            self._active = False
            service.detach_consumer(self)
            self._runtime_attached = False
            self._runtime_service = None
            raise RuntimeError("Abandonment runtime service failed to start")
        self._work_suspension.admitted(
            self._runtime_service, self.stateChanged, active=lambda: self._active and not self._retired, settled=self._admission_settled
        )
        return True

    def on_abandonment_presentation(
        self,
        presentation: AbandonmentPreparedPresentation,
        *,
        animate: bool,
    ) -> None:
        if (
            not self.is_active
            or presentation.model.card_id != "abandonment_issues"
        ):
            return
        if animate:
            self._pending_presentation = presentation
            self.contentTransitionRequested.emit()
            return
        self._pending_presentation = None
        self._commit_presentation(presentation)
        self._flush_deferred_actions()

    def _commit_presentation(
        self,
        presentation: AbandonmentPreparedPresentation,
    ) -> None:
        card = presentation.model
        rows_changed = self._field_model.replace_rows(card.fields)
        snapshot = replace(
            self._snapshot,
            card=card,
            artwork_source=accepted_local_image_source(
                presentation.artwork,
                presentation.artwork_identity,
            ),
            artwork_identity=str(presentation.artwork_identity or ""),
            desaturation_bucket=max(0, int(presentation.desaturation_bucket)),
        )
        state_changed = snapshot != self._snapshot
        self._snapshot = snapshot
        if rows_changed or state_changed:
            self.stateChanged.emit()

    @Slot(result=bool)
    def commitPendingPresentation(self) -> bool:  # noqa: N802
        presentation = self._pending_presentation
        if not self.is_active or presentation is None:
            return False
        self._pending_presentation = None
        self._commit_presentation(presentation)
        self._flush_deferred_actions()
        return True

    def request_abandonment_fade(self) -> None:
        if self.is_active:
            self.fadeRequested.emit()

    def request_manual_refresh(self) -> bool:
        if (
            not self.is_active
            or not self._snapshot.interaction_enabled
            or self._runtime_service is None
        ):
            return False
        if self.has_pending_transition:
            self._pending_manual_refresh = True
            return True
        return bool(self._runtime_service.request_manual_refresh())

    def on_abandonment_rotation_due(self) -> bool:
        if not self.is_active or self._runtime_service is None:
            return False
        if self.has_pending_transition:
            self._pending_rotation = True
            return True
        return bool(self._runtime_service.request_cache_rotation())

    def _flush_deferred_actions(self) -> None:
        service = self._runtime_service
        if service is None or not self.is_active:
            self._pending_manual_refresh = False
            self._pending_rotation = False
            return
        if self._pending_manual_refresh:
            self._pending_manual_refresh = False
            service.request_manual_refresh()
        if self._pending_rotation:
            self._pending_rotation = False
            service.request_cache_rotation()

    def notify_fade_complete(self) -> None:
        if self.is_active and self._runtime_service is not None:
            self._runtime_service.on_presentation_fade_complete()

    def set_interaction_enabled(self, enabled: bool) -> bool:
        normalized = bool(enabled)
        if normalized == self._snapshot.interaction_enabled:
            return False
        self._snapshot = replace(
            self._snapshot,
            interaction_enabled=normalized,
        )
        self.stateChanged.emit()
        return True

    def set_content_extent(
        self, width: float | None, height: float | None
    ) -> bool:
        """Apply a CUSTOM-only logical canvas for side-axis reflow."""

        if width is None or height is None:
            return self.clear_content_extent()
        try:
            resolved_width = int(round(float(width)))
            resolved_height = int(round(float(height)))
        except (TypeError, ValueError):
            return False
        base_width, base_height = self.config.authored_size
        resolved_width = max(int(round(base_width)), min(4000, resolved_width))
        resolved_height = max(int(round(base_height)), min(4000, resolved_height))
        extent = (resolved_width, resolved_height)
        if extent == self._content_extent:
            return False
        self._content_extent = extent
        self.stateChanged.emit()
        return True

    def clear_content_extent(self) -> bool:
        if self._content_extent is None:
            return False
        self._content_extent = None
        self.stateChanged.emit()
        return True

    def set_custom_child_geometry(self, child_geometry: object) -> bool:
        """Project descriptor-normalized dense-card child factors.

        No provider/runtime/settings ownership crosses this boundary. One narrow
        signal updates the retained geometry/presentation consumers while the shared
        CUSTOM session remains the sole persistence and gesture owner.
        """

        raw = child_geometry if isinstance(child_geometry, Mapping) else {}

        def _resolved(role_id: str) -> CustomChildSize:
            role = self._custom_child_roles[role_id]
            value = raw.get(role_id) if isinstance(raw, Mapping) else None
            if not isinstance(value, Mapping):
                return CustomChildSize()
            return clamp_child_geometry(
                role,
                value.get("width_scale", 1.0),
                value.get("height_scale", 1.0),
                value.get("x_offset", 0.0),
                value.get("y_offset", 0.0),
                value.get("alignment"),
                value.get("anchor"),
            )

        header = _resolved("header")
        artwork = _resolved("artwork")
        backlog = _resolved("backlog_block")
        game_name = _resolved("game_name")
        flavour = _resolved("flavour_text")
        last_visit = _resolved("last_visit")
        shelf_group = _resolved("shelf_group")
        next_values = (
            (header.width_scale, header.height_scale, header.x_offset, header.y_offset),
            header.alignment or self._custom_child_roles["header"].authored_alignment,
            str(header.anchor or ""),
            (artwork.width_scale, artwork.height_scale, artwork.x_offset, artwork.y_offset),
            (backlog.width_scale, backlog.height_scale, backlog.x_offset, backlog.y_offset),
            (game_name.width_scale, game_name.height_scale, game_name.x_offset, game_name.y_offset),
            game_name.alignment or self._custom_child_roles["game_name"].authored_alignment,
            (flavour.width_scale, flavour.height_scale, flavour.x_offset, flavour.y_offset),
            flavour.alignment or self._custom_child_roles["flavour_text"].authored_alignment,
            (last_visit.width_scale, last_visit.height_scale, last_visit.x_offset, last_visit.y_offset),
            last_visit.alignment or self._custom_child_roles["last_visit"].authored_alignment,
            (shelf_group.width_scale, shelf_group.height_scale, shelf_group.x_offset, shelf_group.y_offset),
            shelf_group.alignment or self._custom_child_roles["shelf_group"].authored_alignment,
        )
        current_values = (
            self._custom_header_geometry,
            self._custom_header_alignment,
            self._custom_header_anchor,
            self._custom_artwork_geometry,
            self._custom_backlog_geometry,
            self._custom_game_name_geometry,
            self._custom_game_name_alignment,
            self._custom_flavour_geometry,
            self._custom_flavour_alignment,
            self._custom_last_visit_geometry,
            self._custom_last_visit_alignment,
            self._custom_shelf_group_geometry,
            self._custom_shelf_group_alignment,
        )
        if next_values == current_values:
            return False
        (
            self._custom_header_geometry,
            self._custom_header_alignment,
            self._custom_header_anchor,
            self._custom_artwork_geometry,
            self._custom_backlog_geometry,
            self._custom_game_name_geometry,
            self._custom_game_name_alignment,
            self._custom_flavour_geometry,
            self._custom_flavour_alignment,
            self._custom_last_visit_geometry,
            self._custom_last_visit_alignment,
            self._custom_shelf_group_geometry,
            self._custom_shelf_group_alignment,
        ) = next_values
        self.customGeometryChanged.emit()
        return True

    def store_action_target(self) -> str | None:
        appid = self.card.appid
        if not self.is_active or not self._snapshot.interaction_enabled:
            return None
        return str(appid) if appid is not None and int(appid) > 0 else None

    def apply_config(self, config: AbandonmentIssuesPresentationConfig) -> bool:
        """Present resolved theme inputs; the family binder admits only appearance fields."""
        if self._retired or config == self.config:
            return False
        self._snapshot = replace(self._snapshot, config=config)
        self.stateChanged.emit()
        return True

    def apply_style(self, style: AbandonmentIssuesPresentationStyle) -> bool:
        if self._retired or style == self.style:
            return False
        self._snapshot = replace(self._snapshot, style=style)
        self.stateChanged.emit()
        return True

    def retire(self) -> None:
        if self._retired:
            return
        self._retired = True
        self._work_suspension.retire()          # no admission wait or queued stop outlives the model
        self._active = False
        self._pending_presentation = None
        self._pending_manual_refresh = False
        self._pending_rotation = False
        if self._runtime_service is not None and self._runtime_attached:
            self._runtime_service.stop()
            self._runtime_service.detach_consumer(self)
        self._runtime_attached = False
        self._runtime_service = None
        self._field_model.replace_rows(())

    @Property(QObject, constant=True)
    def fieldModel(self) -> QObject:
        return self._field_model

    @Property(str, notify=stateChanged)
    def headerText(self) -> str:
        return self.card.header

    @Property(str, notify=stateChanged)
    def title(self) -> str:
        return self.card.title

    @Property(str, notify=stateChanged)
    def subtitle(self) -> str:
        return self.card.subtitle

    @Property(str, notify=stateChanged)
    def metricLabel(self) -> str:
        return self.card.metric_label

    @Property(str, notify=stateChanged)
    def metricValue(self) -> str:
        return self.card.metric_value

    @Property(str, notify=stateChanged)
    def statusText(self) -> str:
        return self.card.status

    @Property(str, notify=stateChanged)
    def viewState(self) -> str:
        return self.card.state

    @Property(int, notify=stateChanged)
    def appid(self) -> int:
        return int(self.card.appid or 0)

    @Property(bool, notify=stateChanged)
    def interactionEnabled(self) -> bool:
        return self._snapshot.interaction_enabled

    @Property(bool, notify=stateChanged)
    def showConnectionInfo(self) -> bool:
        return self.card.show_connection_info

    @Property(str, notify=stateChanged)
    def connectionInfoTarget(self) -> str:
        return self.card.connection_info_target

    @Property(str, notify=stateChanged)
    def connectionInfoTooltip(self) -> str:
        return self.card.connection_info_tooltip

    @Property(str, notify=stateChanged)
    def settingsTarget(self) -> str:
        return self.card.settings_target

    @Property(str, notify=stateChanged)
    def actionText(self) -> str:
        return self.card.action_text

    @Property(str, notify=stateChanged)
    def actionLabel(self) -> str:
        return self.card.action_label

    @Property(QColor, notify=stateChanged)
    def accentColor(self) -> QColor:
        return QColor(*self.config.accent_color)

    @Property(str, constant=True)
    def logoSource(self) -> str:
        return _STEAM_LOGO

    @Property(str, notify=stateChanged)
    def artworkSource(self) -> str:
        return self._snapshot.artwork_source

    @Property(str, notify=stateChanged)
    def artworkIdentity(self) -> str:
        return self._snapshot.artwork_identity

    @Property(int, notify=stateChanged)
    def desaturationBucket(self) -> int:
        return self._snapshot.desaturation_bucket

    @Property(bool, notify=stateChanged)
    def showArtwork(self) -> bool:
        return self.config.show_artwork

    @Property(str, notify=stateChanged)
    def artworkShape(self) -> str:
        return self.config.artwork_shape

    @Property(float, notify=stateChanged)
    def artworkSize(self) -> float:
        return float(self.config.artwork_size)

    @Property(float, notify=customGeometryChanged)
    def customHeaderWidthScale(self) -> float:
        return float(self._custom_header_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customHeaderHeightScale(self) -> float:
        return float(self._custom_header_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customHeaderXOffset(self) -> float:
        return float(self._custom_header_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customHeaderYOffset(self) -> float:
        return float(self._custom_header_geometry[3])

    @Property(str, notify=customGeometryChanged)
    def customHeaderAlignment(self) -> str:
        return str(self._custom_header_alignment)

    @Property(str, notify=customGeometryChanged)
    def customHeaderAnchor(self) -> str:
        return str(self._custom_header_anchor)

    @Property(float, notify=customGeometryChanged)
    def customArtworkWidthScale(self) -> float:
        return float(self._custom_artwork_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customArtworkHeightScale(self) -> float:
        return float(self._custom_artwork_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customArtworkXOffset(self) -> float:
        return float(self._custom_artwork_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customArtworkYOffset(self) -> float:
        return float(self._custom_artwork_geometry[3])

    @Property(float, notify=customGeometryChanged)
    def customBacklogWidthScale(self) -> float:
        return float(self._custom_backlog_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customBacklogHeightScale(self) -> float:
        return float(self._custom_backlog_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customBacklogXOffset(self) -> float:
        return float(self._custom_backlog_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customBacklogYOffset(self) -> float:
        return float(self._custom_backlog_geometry[3])

    @Property(float, notify=customGeometryChanged)
    def customGameNameWidthScale(self) -> float:
        return float(self._custom_game_name_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customGameNameHeightScale(self) -> float:
        return float(self._custom_game_name_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customGameNameXOffset(self) -> float:
        return float(self._custom_game_name_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customGameNameYOffset(self) -> float:
        return float(self._custom_game_name_geometry[3])

    @Property(str, notify=customGeometryChanged)
    def customGameNameAlignment(self) -> str:
        return str(self._custom_game_name_alignment)

    @Property(float, notify=customGeometryChanged)
    def customFlavourWidthScale(self) -> float:
        return float(self._custom_flavour_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customFlavourHeightScale(self) -> float:
        return float(self._custom_flavour_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customFlavourXOffset(self) -> float:
        return float(self._custom_flavour_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customFlavourYOffset(self) -> float:
        return float(self._custom_flavour_geometry[3])

    @Property(str, notify=customGeometryChanged)
    def customFlavourAlignment(self) -> str:
        return str(self._custom_flavour_alignment)

    @Property(float, notify=customGeometryChanged)
    def customLastVisitWidthScale(self) -> float:
        return float(self._custom_last_visit_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customLastVisitHeightScale(self) -> float:
        return float(self._custom_last_visit_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customLastVisitXOffset(self) -> float:
        return float(self._custom_last_visit_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customLastVisitYOffset(self) -> float:
        return float(self._custom_last_visit_geometry[3])

    @Property(str, notify=customGeometryChanged)
    def customLastVisitAlignment(self) -> str:
        return str(self._custom_last_visit_alignment)

    @Property(float, notify=customGeometryChanged)
    def customShelfGroupWidthScale(self) -> float:
        return float(self._custom_shelf_group_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customShelfGroupHeightScale(self) -> float:
        return float(self._custom_shelf_group_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customShelfGroupXOffset(self) -> float:
        return float(self._custom_shelf_group_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customShelfGroupYOffset(self) -> float:
        return float(self._custom_shelf_group_geometry[3])

    @Property(str, notify=customGeometryChanged)
    def customShelfGroupAlignment(self) -> str:
        return str(self._custom_shelf_group_alignment)

    @Property(QColor, notify=stateChanged)
    def steamInfoSurfaceColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.info_surface)

    @Property(QColor, notify=stateChanged)
    def steamInfoBorderColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.info_border)

    @Property(QColor, notify=stateChanged)
    def steamInfoTextColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.info_text)

    @Property(QColor, notify=stateChanged)
    def steamTooltipSurfaceColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.tooltip_surface)

    @Property(QColor, notify=stateChanged)
    def steamTooltipBorderColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.tooltip_border)

    @Property(QColor, notify=stateChanged)
    def steamTooltipTextColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.tooltip_text)

    @Property(QColor, notify=stateChanged)
    def steamArtworkSurfaceColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_surface)

    @Property(QColor, notify=stateChanged)
    def steamArtworkBorderColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_border)

    @Property(QColor, notify=stateChanged)
    def steamArtworkStripeColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_stripe)

    @Property(QColor, notify=stateChanged)
    def steamArtworkGradientStartColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_gradient_start)

    @Property(QColor, notify=stateChanged)
    def steamArtworkGradientMiddleColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_gradient_middle)

    @Property(QColor, notify=stateChanged)
    def steamArtworkGradientEndColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_gradient_end)

    @Property(QColor, notify=stateChanged)
    def steamMetricSurfaceColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.metric_surface)

    @Property(QColor, notify=stateChanged)
    def steamMetricBorderColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.metric_border)

    @Property(QColor, notify=stateChanged)
    def steamMetricInnerBorderColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.metric_inner_border)

    @Property(QColor, notify=stateChanged)
    def steamMetricSeparatorColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.metric_separator)

    @Property(str, notify=stateChanged)
    def fontFamily(self) -> str:
        return self.config.font_family

    @Property(float, notify=stateChanged)
    def fontSize(self) -> float:
        return float(self.config.font_size)

    @Property(QColor, notify=stateChanged)
    def tileColor(self) -> QColor:
        # The Feed tile's fill: a faint wash of the body ink, not the palette's opaque slab.
        return QColor(*tile_wash(self.config.text_color))

    @Property(QColor, notify=stateChanged)
    def headerFillColor(self) -> QColor:
        return QColor(*self.config.header_fill_color)

    @Property(QColor, notify=stateChanged)
    def headerBorderColor(self) -> QColor:
        return QColor(*self.config.header_border_color)

    @Property(QColor, notify=stateChanged)
    def headerTextColor(self) -> QColor:
        return QColor(*self.config.header_text_color)

    @Property(float, notify=stateChanged)
    def headerBorderWidth(self) -> float:
        return max(1.0, self.style.card_style.border_width - 3.0)

    @Property(QColor, notify=stateChanged)
    def textColor(self) -> QColor:
        return QColor(*self.config.text_color)

    @Property(bool, notify=stateChanged)
    def textShadowEnabled(self) -> bool:
        return self.style.text_shadow_enabled

    @Property(bool, notify=stateChanged)
    def textShadowSoft(self) -> bool:
        return self.style.text_shadow_soft

    @Property(QColor, notify=stateChanged)
    def textShadowColor(self) -> QColor:
        return QColor(self.style.text_shadow_color)

    @Property(float, notify=stateChanged)
    def textShadowOffsetX(self) -> float:
        return self.style.text_shadow_offset_x

    @Property(float, notify=stateChanged)
    def textShadowOffsetY(self) -> float:
        return self.style.text_shadow_offset_y

    @Property(float, notify=stateChanged)
    def baseAuthoredWidth(self) -> float:
        return self.config.authored_size[0]

    @Property(float, notify=stateChanged)
    def baseAuthoredHeight(self) -> float:
        return self.config.authored_size[1]

    @Property(bool, notify=stateChanged)
    def contentExtentActive(self) -> bool:
        return self._content_extent is not None

    @Property(float, notify=stateChanged)
    def authoredWidth(self) -> float:
        return (
            float(self._content_extent[0])
            if self._content_extent is not None
            else self.baseAuthoredWidth
        )

    @Property(float, notify=stateChanged)
    def authoredHeight(self) -> float:
        return (
            float(self._content_extent[1])
            if self._content_extent is not None
            else self.baseAuthoredHeight
        )


class RetainedAbandonmentIssuesPresentation:
    """One retained archive card with semantic action routing."""

    def __init__(
        self,
        *,
        host: OrdinaryWidgetPresentationHost,
        model: AbandonmentIssuesPresentationModel,
        geometry: OverlayWidgetGeometry,
        fade_opacity: float = 0.0,
        on_settings_requested: Callable[[str], Any] | None = None,
        on_steam_action_requested: Callable[[str, str], bool] | None = None,
    ) -> None:
        self._model = model
        self._on_settings_requested = on_settings_requested
        self._on_steam_action_requested = on_steam_action_requested
        self._retained: RetainedOverlayWidget = host.create_family_widget(
            "abandonment_issues",
            initial_properties={"abandonmentModel": model},
            object_name="abandonment_issues",
            model_identity="abandonment_issues",
            geometry=geometry,
            fade_opacity=fade_opacity,
            card_style=model.style.card_style,
        )
        self._retained.add_retirement_callback(model.retire)
        # Suspended work (Expanded cover, or paused) stops the provider's cadence; nothing is retired.
        self._retained.set_cover_handler(model.set_presentation_covered)
        self._retained.set_custom_layout_size_payload_handler(
            self._apply_custom_layout_size_payload
        )
        host.set_widget_input_state_handler(self._retained, self.apply_input_state)
        self._connect("refreshRequested", model.request_manual_refresh)
        self._connect("settingsRequested", self._handle_settings_requested)
        self._connect("storeRequested", self._handle_store_requested)
        model.fadeRequested.connect(self._handle_fade_requested)

    def _connect(self, signal_name: str, callback: Callable[..., Any]) -> None:
        signal = getattr(self._retained.item, signal_name, None)
        if signal is not None and hasattr(signal, "connect"):
            signal.connect(callback)

    @property
    def item(self):
        return self._retained.item

    @property
    def model(self) -> AbandonmentIssuesPresentationModel:
        return self._model

    def activate(self, thread_manager: Any | None = None) -> bool:
        return self._model.activate(thread_manager)

    def set_geometry(self, geometry: OverlayWidgetGeometry) -> None:
        self._retained.set_geometry(geometry)

    def set_fade_opacity(self, opacity: float) -> None:
        self._retained.set_fade_opacity(opacity)

    def set_interaction_enabled(self, enabled: bool) -> bool:
        return self._model.set_interaction_enabled(enabled)

    def _apply_custom_layout_size_payload(
        self,
        payload: Mapping[str, Any],
    ) -> None:
        # Side handles may carry one logical content box. Authored Settings
        # values remain the reset/non-CUSTOM baseline; descriptor-admitted child
        # geometry is projected from the same canonical CUSTOM size payload.
        extent = payload.get("content_extent") if isinstance(payload, Mapping) else None
        if isinstance(extent, (tuple, list)) and len(extent) == 2:
            self._model.set_content_extent(extent[0], extent[1])
        else:
            self._model.clear_content_extent()
        child_geometry = payload.get("child_geometry") if isinstance(payload, Mapping) else None
        self._model.set_custom_child_geometry(child_geometry)

    def apply_input_state(self, input_state: object) -> bool:
        if isinstance(input_state, Mapping):
            value = input_state.get
        else:
            def value(name, default):
                return getattr(input_state, name, default)
        enabled = (
            bool(value("admission_open", True))
            and not bool(value("exiting", False))
            and (
                bool(value("interaction_mode_enabled", False))
                or bool(value("ctrl_held", False))
            )
        )
        return self._model.set_interaction_enabled(enabled)

    def apply_style(
        self,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> None:
        style = AbandonmentIssuesPresentationStyle.project(
            self._model.config,
            shadow_values,
            border_width=border_width,
        )
        self._model.apply_style(style)
        self._retained.set_card_style(style.card_style)

    def _handle_settings_requested(self, target: str) -> bool:
        normalized = str(target or "").strip()
        if (
            not self._model.is_active
            or not self._model.interactionEnabled
            or not normalized
            or self._on_settings_requested is None
        ):
            return False
        return bool(self._on_settings_requested(normalized))

    def _handle_store_requested(self) -> bool:
        target = self._model.store_action_target()
        if target is None or self._on_steam_action_requested is None:
            return False
        return bool(self._on_steam_action_requested("store", target))

    def _handle_fade_requested(self) -> None:
        if not self._model.is_active:
            return
        self._retained.set_fade_opacity(1.0)
        self._model.notify_fade_complete()

    def retire(self) -> bool:
        return self._retained.retire()


__all__ = [
    "AbandonmentIssuesPresentationConfig",
    "AbandonmentIssuesPresentationModel",
    "AbandonmentIssuesPresentationSnapshot",
    "AbandonmentIssuesPresentationStyle",
    "RetainedAbandonmentIssuesPresentation",
]
