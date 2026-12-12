"""Retained Achievement Pulse presentation state and runtime bridge.

Steam provider, cache, selection, request cadence and decoded-image ownership
remain in the existing Achievement Pulse runtime.  This module projects that
accepted state into stable Qt models and presentation-only style/config values.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QObject,
    Property,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor

from core.settings.default_contract import require_canonical_default
from ui.resources.assets import resource_url
from core.steam.achievement_pulse import AchievementPulseSelection
from rendering.custom_child_geometry import (
    CustomChildSize,
    child_role_map,
    clamp_child_geometry,
)
from rendering.widget_descriptors import get_widget_runtime_descriptor
from widgets.steam_achievement_preparation import (
    AchievementPulsePreparedPresentation,
    AchievementPulseRuntimeConfig,
)
from widgets.steam_card_models import (
    SteamCardViewModel,
    build_steam_connect_required_view_model,
)
from .achievement_pulse_layout import (
    achievement_capsule_geometry,
    achievement_field_rail_count,
    achievement_pulse_authored_size,
    normalize_achievement_artwork_shape,
    normalize_achievement_capsule_font_size,
    normalize_achievement_square_artwork_size,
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
)
from .surface_material import normalize_pulse_child_surface_mode
from .steam_common import (
    SteamCardFieldListModel,
    SteamSemanticPalette,
    accepted_local_image_source,
    as_bool as _as_bool,
    bounded_float as _bounded_float,
    bounded_int as _bounded_int,
    optional_appid as _optional_appid,
    project_steam_card_style,
    project_steam_semantic_palette,
    rgba as _rgba,
)


_STEAM_LOGO = resource_url("branding/logos/Steam_Logo_Cropped.png")
_STEAM_DEFAULTS = require_canonical_default("widgets.steam")
_ACHIEVEMENT_DEFAULTS = require_canonical_default("widgets.achievement_pulse")
if not isinstance(_STEAM_DEFAULTS, Mapping) or not isinstance(_ACHIEVEMENT_DEFAULTS, Mapping):
    raise TypeError("Canonical Steam/Achievement Pulse defaults must be mappings")

_FIELD_IDS: tuple[str, ...] = (
    "total",
    "latest",
    "playtime",
    "previous",
    "source",
    "selected",
)
_FIELD_DEFAULTS: tuple[tuple[str, bool], ...] = tuple(
    (field_id, bool(_ACHIEVEMENT_DEFAULTS[f"show_{field_id}"]))
    for field_id in _FIELD_IDS
)

# ``latest`` controls the unlock text/icon hierarchy, not a supporting bottom
# capsule.  Keep it in the runtime field-visibility contract while excluding it
# from authored capsule-rail occupancy.
_NON_CAPSULE_FIELD_IDS = frozenset({"latest"})


@dataclass(frozen=True)
class AchievementPulsePresentationConfig:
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
    custom_appid: int | None
    field_visibility: tuple[tuple[str, bool], ...]
    latest_unlock_count: int
    show_latest_artwork: bool
    show_artwork: bool
    artwork_shape: str
    square_artwork_size: int
    double_capsules: bool
    progress_pulse: bool
    progress_circle_material: bool
    # The pulse ring's and its inner circle's own surfaces: a material id or
    # "inherit" (follow the card). Never card settings.
    progress_ring_surface_material: str
    progress_circle_surface_material: str
    shelf_style: bool
    capsule_font_size: int
    capsule_fill_color: tuple[int, int, int, int]
    capsule_border_color: tuple[int, int, int, int]
    progress_disc_material_color: tuple[int, int, int, int]
    # The pulse circle's ring colour. Deliberately not named "border": Borderless
    # hides border fields, and the pulse circle is a special object, not a border.
    progress_ring_color: tuple[int, int, int, int]
    refresh_minutes: int
    show_connection_info_icon: bool

    @classmethod
    def from_widgets_mapping(
        cls,
        widgets: Mapping[str, object],
    ) -> "AchievementPulsePresentationConfig":
        """Project canonical shared-Steam and Achievement Pulse settings."""

        default_shared = _STEAM_DEFAULTS
        default_card = _ACHIEVEMENT_DEFAULTS
        shared = widgets.get("steam", {}) if isinstance(widgets, Mapping) else {}
        card = (
            widgets.get("achievement_pulse", {})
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
                _as_bool(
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
            font_size=_bounded_int(
                merged_card.get("font_size"),
                int(default_card["font_size"]),
                8,
                96,
            ),
            text_color=_rgba(
                merged_card.get("color"),
                tuple(default_card["color"]),
            ),
            show_background=_as_bool(
                merged_card.get("show_background"),
                bool(default_card["show_background"]),
            ),
            background_color=_rgba(
                merged_card.get("bg_color"),
                tuple(default_card["bg_color"]),
            ),
            background_opacity=_bounded_float(
                merged_card.get("bg_opacity"),
                float(default_card["bg_opacity"]),
                0.0,
                1.0,
            ),
            border_color=_rgba(
                merged_card.get("border_color"),
                tuple(default_card["border_color"]),
            ),
            border_opacity=_bounded_float(
                merged_card.get("border_opacity"),
                float(default_card["border_opacity"]),
                0.0,
                1.0,
            ),
            header_fill_color=_rgba(
                merged_card.get("header_fill_color"),
                tuple(default_card["header_fill_color"]),
            ),
            header_border_color=_rgba(
                merged_card.get("header_border_color"),
                tuple(default_card["header_border_color"]),
            ),
            header_text_color=_rgba(
                merged_card.get("header_text_color"),
                tuple(default_card["header_text_color"]),
            ),
            selection_mode=str(
                merged_card.get("selection_mode") or default_card["selection_mode"]
            ),
            custom_appid=_optional_appid(merged_card.get("custom_appid")),
            field_visibility=field_visibility,
            latest_unlock_count=_bounded_int(
                merged_card.get("latest_unlock_count"),
                int(default_card["latest_unlock_count"]),
                1,
                5,
            ),
            show_latest_artwork=_as_bool(
                merged_card.get("show_latest_achievement_artwork"),
                bool(default_card["show_latest_achievement_artwork"]),
            ),
            show_artwork=_as_bool(
                merged_card.get("show_artwork"),
                bool(default_card["show_artwork"]),
            ),
            artwork_shape=normalize_achievement_artwork_shape(
                merged_card.get("artwork_shape", default_card["artwork_shape"])
            ),
            square_artwork_size=normalize_achievement_square_artwork_size(
                merged_card.get(
                    "square_artwork_size",
                    default_card["square_artwork_size"],
                )
            ),
            double_capsules=_as_bool(
                merged_card.get("double_capsules"),
                bool(default_card["double_capsules"]),
            ),
            progress_pulse=_as_bool(
                merged_card.get("progress_pulse"),
                bool(default_card["progress_pulse"]),
            ),
            progress_circle_material=_as_bool(
                merged_card.get("progress_circle_material"),
                bool(default_card["progress_circle_material"]),
            ),
            progress_ring_surface_material=normalize_pulse_child_surface_mode(
                merged_card.get("progress_ring_surface_material")
            ),
            progress_circle_surface_material=normalize_pulse_child_surface_mode(
                merged_card.get("progress_circle_surface_material")
            ),
            shelf_style=_as_bool(
                merged_card.get("shelf_style"),
                bool(default_card["shelf_style"]),
            ),
            capsule_font_size=normalize_achievement_capsule_font_size(
                merged_card.get(
                    "capsule_font_size",
                    default_card["capsule_font_size"],
                )
            ),
            capsule_fill_color=_rgba(
                merged_card.get("capsule_fill_color"),
                tuple(default_card["capsule_fill_color"]),
            ),
            capsule_border_color=_rgba(
                merged_card.get("capsule_border_color"),
                tuple(default_card["capsule_border_color"]),
            ),
            # This colour is resolved against the active theme below. It is
            # used only when the optional material progress-disc is admitted.
            progress_disc_material_color=tuple(default_card["capsule_border_color"]),
            progress_ring_color=tuple(default_card["capsule_border_color"]),
            refresh_minutes=_bounded_int(
                merged_shared.get("refresh_minutes"),
                int(default_shared["refresh_minutes"]),
                5,
                1440,
            ),
            semantic_palette=SteamSemanticPalette(),
            show_connection_info_icon=_as_bool(
                merged_shared.get("show_connection_info_icon"),
                bool(default_shared["show_connection_info_icon"]),
            ),
        )
        header_fill, header_border, header_text = resolve_header_colors(
            "achievement_pulse",
            values=card if isinstance(card, Mapping) else {},
            defaults=default_card if isinstance(default_card, Mapping) else {},
            fill=config.header_fill_color,
            border=config.header_border_color,
            text=config.header_text_color,
        )
        semantic_palette = project_steam_semantic_palette(
            fallback=SteamSemanticPalette(
                artwork_surface=(12, 15, 20, 230),
                # The portrait/wide artwork frame is a real opaque outline.
                # The previous translucent white fallback made the edge change
                # apparent weight with whatever image/background sat beneath it.
                artwork_border=(199, 213, 224, 255),
                artwork_gradient_start=(105, 115, 124, 255),
                artwork_gradient_middle=(105, 115, 124, 255),
                artwork_gradient_end=(23, 27, 32, 255),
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
        capsule_fill_override = configured_rgba_override(
            card if isinstance(card, Mapping) else {},
            default_card if isinstance(default_card, Mapping) else {},
            "capsule_fill_color",
            config.capsule_fill_color,
        )
        capsule_border_override = configured_rgba_override(
            card if isinstance(card, Mapping) else {},
            default_card if isinstance(default_card, Mapping) else {},
            "capsule_border_color",
            config.capsule_border_color,
        )
        capsule_fill = resolve_rgba_role(
            "steam.metric.surface",
            local_roles={"local.surface.alt": config.capsule_fill_color},
            fallback=config.capsule_fill_color,
            explicit=capsule_fill_override,
        )
        capsule_border = resolve_rgba_role(
            "steam.metric.border",
            local_roles={"local.border": config.capsule_border_color},
            fallback=config.capsule_border_color,
            explicit=capsule_border_override,
        )
        # Distinct material tint, deliberately NOT the 38-alpha flat capsule
        # fill. Give the already-resolved progress-border colour to the local
        # accent fallback; authored Widget Theme accents take precedence.
        progress_disc_material = resolve_rgba_role(
            "steam.progress.disc",
            local_roles={"local.accent": capsule_border},
            fallback=capsule_border,
        )
        return replace(
            config,
            text_color=text_color,
            capsule_fill_color=capsule_fill,
            capsule_border_color=capsule_border,
            progress_disc_material_color=progress_disc_material,
            progress_ring_color=capsule_border,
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
    def runtime_config(self) -> AchievementPulseRuntimeConfig:
        return AchievementPulseRuntimeConfig(
            selection=AchievementPulseSelection(
                mode=self.selection_mode,
                custom_appid=self.custom_appid,
            ),
            field_visibility=dict(self.field_visibility),
            latest_unlock_count=self.latest_unlock_count,
            show_latest_artwork=self.show_latest_artwork,
            show_artwork=self.show_artwork,
            artwork_shape=self.artwork_shape,
            refresh_minutes=self.refresh_minutes,
            show_connection_info_icon=self.show_connection_info_icon,
        )

    @property
    def authored_size(self) -> tuple[float, float]:
        return self.authored_size_for()

    def authored_size_for(self, capsule_rows: int = 0) -> tuple[float, float]:
        """The authored canvas; ``capsule_rows`` (the capsules actually shown) raises the
        field rails when a card carries more capsules than this config's enabled fields."""
        total_enabled = any(
            field_id == "total" and enabled
            for field_id, enabled in self.field_visibility
        )
        progress_pulse_visible = self.progress_pulse and total_enabled
        field_count = sum(
            1
            for field_id, enabled in self.field_visibility
            if enabled
            and field_id not in _NON_CAPSULE_FIELD_IDS
            and not (progress_pulse_visible and field_id == "total")
        )
        capsule_height, capsule_gap = achievement_capsule_geometry(
            font_family=self.font_family,
            capsule_font_size=self.capsule_font_size,
        )
        size = achievement_pulse_authored_size(
            show_artwork=self.show_artwork,
            artwork_shape=self.artwork_shape,
            artwork_size=self.square_artwork_size,
            field_rail_count=achievement_field_rail_count(
                max(field_count, int(capsule_rows)),
                double_capsules=self.double_capsules,
                columns=2 if progress_pulse_visible else 3,
                shelf_style=self.shelf_style,
            ),
            capsule_height=capsule_height,
            capsule_gap=capsule_gap,
        )
        return float(size.width()), float(size.height())


@dataclass(frozen=True)
class AchievementPulsePresentationStyle:
    card_style: OverlayCardStyle
    text_shadow_enabled: bool
    text_shadow_soft: bool
    text_shadow_color: QColor
    text_shadow_offset_x: float
    text_shadow_offset_y: float

    @classmethod
    def project(
        cls,
        config: AchievementPulsePresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> "AchievementPulsePresentationStyle":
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
class AchievementPulseUnlockRow:
    identity: str
    text: str


class AchievementPulseUnlockListModel(QAbstractListModel):
    IdentityRole = int(Qt.ItemDataRole.UserRole) + 1
    TextRole = IdentityRole + 1

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows: tuple[AchievementPulseUnlockRow, ...] = ()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = int(Qt.ItemDataRole.DisplayRole)):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        return {
            self.IdentityRole: row.identity,
            self.TextRole: row.text,
            int(Qt.ItemDataRole.DisplayRole): row.text,
        }.get(int(role))

    def roleNames(self) -> dict[int, bytes]:  # noqa: N802
        return {
            self.IdentityRole: b"unlockIdentity",
            self.TextRole: b"unlockText",
        }

    @property
    def rows(self) -> tuple[AchievementPulseUnlockRow, ...]:
        return self._rows

    def replace_rows(self, values: Iterable[str]) -> bool:
        resolved = tuple(
            AchievementPulseUnlockRow(f"{index}:{text}", str(text))
            for index, text in enumerate(values)
            if str(text).strip()
        )
        if resolved == self._rows:
            return False
        previous = self._rows
        old_count = len(previous)
        new_count = len(resolved)
        common = min(old_count, new_count)
        if new_count < old_count:
            self.beginRemoveRows(QModelIndex(), new_count, old_count - 1)
            self._rows = previous[:new_count]
            self.endRemoveRows()
        elif new_count > old_count:
            self.beginInsertRows(QModelIndex(), old_count, new_count - 1)
            self._rows = (*previous, *resolved[old_count:])
            self.endInsertRows()
        if common:
            mutable = list(self._rows)
            changed = []
            for index in range(common):
                if mutable[index] != resolved[index]:
                    mutable[index] = resolved[index]
                    changed.append(index)
            self._rows = tuple(mutable)
            if changed:
                self.dataChanged.emit(
                    self.index(min(changed), 0),
                    self.index(max(changed), 0),
                    [self.IdentityRole, self.TextRole],
                )
        if new_count > common:
            self._rows = resolved
        return True


@dataclass(frozen=True)
class AchievementPulsePresentationSnapshot:
    config: AchievementPulsePresentationConfig
    style: AchievementPulsePresentationStyle
    card: SteamCardViewModel
    artwork_source: str = ""
    artwork_identity: str = ""
    latest_artwork_source: str = ""
    latest_artwork_identity: str = ""
    interaction_enabled: bool = False


class AchievementPulsePresentationModel(QObject):
    """Stable retained state for one Achievement Pulse card."""

    stateChanged = Signal()
    customGeometryChanged = Signal()
    fadeRequested = Signal()
    progressPulseRequested = Signal()

    def __init__(
        self,
        config: AchievementPulsePresentationConfig,
        style: AchievementPulsePresentationStyle,
        *,
        runtime_service: Any | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        card = build_steam_connect_required_view_model("achievement_pulse")
        self._snapshot = AchievementPulsePresentationSnapshot(
            config=config,
            style=style,
            card=card,
        )
        self._field_model = SteamCardFieldListModel(self)
        self._capsule_rows = 0
        self._unlock_model = AchievementPulseUnlockListModel(self)
        self._achievement_runtime_service = runtime_service
        self._runtime_attached = False
        self._active = False
        self._retired = False
        self._last_progress_percent: int | None = None
        # CUSTOM-only logical content box used by side-axis reflow.  The
        # authored config remains immutable Settings truth underneath.
        self._content_extent: tuple[int, int] | None = None
        # CUSTOM editable-child factors remain presentation-local while the
        # parent session owns persistence. Keep all admitted child roles in one
        # retained model state so one payload application emits at most one
        # geometry-only notification during active editing.
        self._custom_header_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_header_alignment = "left"
        self._custom_header_anchor = ""
        self._custom_artwork_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_badge_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_progress_circle_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_game_name_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_game_name_alignment = "left"
        self._custom_first_achievement_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_first_achievement_alignment = "left"
        self._custom_achievement_list_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._custom_achievement_list_alignment = "left"
        self._custom_field_group_geometry: tuple[float, float, float, float] = (1.0, 1.0, 0.0, 0.0)
        self._work_suspension = ProviderWorkSuspension("Achievement Pulse")
        descriptor = get_widget_runtime_descriptor("achievement_pulse")
        if descriptor is None or not descriptor.custom_child_roles:
            raise RuntimeError("Achievement Pulse CUSTOM child-role descriptor is missing")
        self._custom_child_roles = child_role_map(descriptor.custom_child_roles)

    @property
    def config(self) -> AchievementPulsePresentationConfig:
        return self._snapshot.config

    @property
    def style(self) -> AchievementPulsePresentationStyle:
        return self._snapshot.style

    @property
    def card(self) -> SteamCardViewModel:
        return self._snapshot.card

    @property
    def field_model(self) -> SteamCardFieldListModel:
        return self._field_model

    @property
    def unlock_model(self) -> AchievementPulseUnlockListModel:
        return self._unlock_model

    @property
    def is_active(self) -> bool:
        return self._active and not self._retired

    def is_achievement_consumer_alive(self) -> bool:
        return self.is_active

    def set_achievement_runtime_service(self, service: Any) -> None:
        if self._retired or self._active:
            raise RuntimeError(
                "cannot replace Achievement Pulse runtime after activation"
            )
        if self._achievement_runtime_service is service:
            return
        if self._achievement_runtime_service is not None:
            raise RuntimeError(
                "Achievement Pulse presentation already has a runtime service"
            )
        self._achievement_runtime_service = service

    def _admission_settled(self) -> bool:
        """Whether the runtime's startup has completed (its cache load landed, artwork included): ``connect_required`` is
        both the placeholder before the load and the final no-connection card, so the runtime says when it is done."""
        service = self._achievement_runtime_service
        return bool(service is not None and service.is_settled())

    def on_runtime_settled(self) -> None:
        """The runtime's startup settled without a change signal (a cache miss, a landed artwork)."""
        self._work_suspension.check()

    def set_presentation_covered(self, covered: bool) -> bool:
        """The display's widget work suspension edge (the Expanded Visualizer's cover, or the saver paused): the
        provider's cadence stops while suspended and resumes with the runtime's own cadence at the lift
        (``rendering.quick.widgets.work_suspension``). Bound by the retained presentation to its widget's cover edge."""
        return self._work_suspension.apply(covered, self._achievement_runtime_service, active=self._active and not self._retired)

    def activate(self, thread_manager: Any | None = None) -> bool:
        if self._retired:
            raise RuntimeError("cannot activate a retired Achievement Pulse model")
        if self._active:
            return True
        service = self._achievement_runtime_service
        if service is not None:
            if thread_manager is None:
                raise RuntimeError(
                    "Achievement Pulse runtime activation requires ThreadManager"
                )
            service.configure(self.config.runtime_config)
            service.set_thread_manager(thread_manager)
            service.attach_consumer(self)
            self._runtime_attached = True
        self._active = True
        if service is not None and not service.start(start_fade_after_load=True):
            self._active = False
            service.detach_consumer(self)
            self._runtime_attached = False
            self._achievement_runtime_service = None
            raise RuntimeError("Achievement Pulse runtime service failed to start")
        self._work_suspension.admitted(
            self._achievement_runtime_service, self.stateChanged, active=lambda: self._active and not self._retired, settled=self._admission_settled
        )
        return True

    @staticmethod
    def _progress_value(card: SteamCardViewModel) -> tuple[str, int | None, bool]:
        """Return the authored Total text, numeric percent and visibility.

        Progress Pulse is a presentation of the existing ``total`` field, not a
        second achievement-progress authority.  Parsing is deliberately narrow:
        the canonical resolver emits ``NN%`` or ``Unknown``.
        """

        for field in card.fields:
            if field.field_id != "total":
                continue
            text = str(field.value or "").strip()
            numeric = None
            if text.endswith("%"):
                try:
                    numeric = max(0, min(100, int(round(float(text[:-1])))))
                except (TypeError, ValueError):
                    numeric = None
            return text, numeric, bool(field.enabled)
        return "", None, False

    def on_achievement_presentation(
        self,
        presentation: AchievementPulsePreparedPresentation,
        *,
        animate: bool,
    ) -> None:
        del animate
        if not self.is_active or presentation.model.card_id != "achievement_pulse":
            return
        card = presentation.model
        progress_text, progress_percent, progress_visible = self._progress_value(card)
        del progress_text
        pulse_requested = bool(
            self.config.progress_pulse
            and progress_visible
            and progress_percent is not None
            and self._last_progress_percent is not None
            and progress_percent != self._last_progress_percent
        )
        if progress_percent is not None:
            self._last_progress_percent = progress_percent

        rows = (
            tuple(field for field in card.fields if field.field_id != "total")
            if self.config.progress_pulse
            else card.fields
        )
        rows_changed = self._field_model.replace_rows(rows)
        # The canvas reserves a rail for every capsule shown: the field group is
        # anchored to the bottom, so a capsule the canvas did not make room for
        # would push the group up into the artwork and metric column.
        self._capsule_rows = self._field_model.rowCount()
        unlocks_changed = self._unlock_model.replace_rows(card.latest_unlocks)
        snapshot = replace(
            self._snapshot,
            card=card,
            artwork_source=accepted_local_image_source(
                presentation.artwork,
                presentation.artwork_identity,
            ),
            artwork_identity=str(presentation.artwork_identity or ""),
            latest_artwork_source=accepted_local_image_source(
                presentation.latest_artwork,
                presentation.latest_artwork_identity,
            ),
            latest_artwork_identity=str(
                presentation.latest_artwork_identity or ""
            ),
        )
        state_changed = snapshot != self._snapshot
        self._snapshot = snapshot
        if rows_changed or unlocks_changed or state_changed:
            self.stateChanged.emit()
        if pulse_requested:
            self.progressPulseRequested.emit()

    def request_achievement_fade(self) -> None:
        if self.is_active:
            self.fadeRequested.emit()

    def request_manual_refresh(self) -> bool:
        return bool(
            self.is_active
            and self._snapshot.interaction_enabled
            and self._achievement_runtime_service is not None
            and self._achievement_runtime_service.request_manual_refresh()
        )

    def store_action_target(self) -> str | None:
        appid = self.card.appid
        if not self.is_active or not self._snapshot.interaction_enabled:
            return None
        return str(appid) if appid is not None and int(appid) > 0 else None

    def notify_fade_complete(self) -> None:
        if self.is_active and self._achievement_runtime_service is not None:
            self._achievement_runtime_service.on_presentation_fade_complete()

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
        """Apply a CUSTOM-only logical canvas for side-axis reflow.

        The shared CUSTOM owner admits the physical width against the retained
        family's reported painted-child requirement. The authored size remains
        the Restore reference, not a second width clamp here: reversed cards
        may trim only a measured empty leading gutter. Height retains the
        authored minimum, while corner/wheel keep uniform whole-card scaling.
        """

        if width is None or height is None:
            return self.clear_content_extent()
        try:
            resolved_width = int(round(float(width)))
            resolved_height = int(round(float(height)))
        except (TypeError, ValueError):
            return False
        base_width, base_height = self.config.authored_size_for(self._capsule_rows)
        # A below-authored content box is meaningful only while the card is
        # semantically reversed. The retained QML exposes measured *left* paint
        # clearance for that orientation; unflipped geometry must not silently
        # replay a stale narrow box against its full authored canvas.
        width_floor = 48 if self._custom_header_alignment == "right" else int(round(base_width))
        resolved_width = max(width_floor, min(4000, resolved_width))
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
        """Project descriptor-normalized dense-card child geometry.

        The shared CUSTOM owner remains authoritative for gesture math and
        persistence. Achievement Pulse only projects the retained result, using
        one geometry-only signal so pointer samples do not wake provider/state
        bindings or create a family-local transaction path.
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
        badge = _resolved("badge")
        progress = _resolved("progress_circle")
        game_name = _resolved("game_name")
        first_achievement = _resolved("first_achievement")
        achievement_list = _resolved("achievement_list")
        field_group = _resolved("field_group")
        next_values = (
            (header.width_scale, header.height_scale, header.x_offset, header.y_offset),
            header.alignment or self._custom_child_roles["header"].authored_alignment,
            str(header.anchor or ""),
            (artwork.width_scale, artwork.height_scale, artwork.x_offset, artwork.y_offset),
            (badge.width_scale, badge.height_scale, badge.x_offset, badge.y_offset),
            (progress.width_scale, progress.height_scale, progress.x_offset, progress.y_offset),
            (game_name.width_scale, game_name.height_scale, game_name.x_offset, game_name.y_offset),
            game_name.alignment or self._custom_child_roles["game_name"].authored_alignment,
            (first_achievement.width_scale, first_achievement.height_scale, first_achievement.x_offset, first_achievement.y_offset),
            first_achievement.alignment or self._custom_child_roles["first_achievement"].authored_alignment,
            (achievement_list.width_scale, achievement_list.height_scale, achievement_list.x_offset, achievement_list.y_offset),
            achievement_list.alignment or self._custom_child_roles["achievement_list"].authored_alignment,
            (field_group.width_scale, field_group.height_scale, field_group.x_offset, field_group.y_offset),
        )
        current_values = (
            self._custom_header_geometry,
            self._custom_header_alignment,
            self._custom_header_anchor,
            self._custom_artwork_geometry,
            self._custom_badge_geometry,
            self._custom_progress_circle_geometry,
            self._custom_game_name_geometry,
            self._custom_game_name_alignment,
            self._custom_first_achievement_geometry,
            self._custom_first_achievement_alignment,
            self._custom_achievement_list_geometry,
            self._custom_achievement_list_alignment,
            self._custom_field_group_geometry,
        )
        if next_values == current_values:
            return False
        (
            self._custom_header_geometry,
            self._custom_header_alignment,
            self._custom_header_anchor,
            self._custom_artwork_geometry,
            self._custom_badge_geometry,
            self._custom_progress_circle_geometry,
            self._custom_game_name_geometry,
            self._custom_game_name_alignment,
            self._custom_first_achievement_geometry,
            self._custom_first_achievement_alignment,
            self._custom_achievement_list_geometry,
            self._custom_achievement_list_alignment,
            self._custom_field_group_geometry,
        ) = next_values
        self.customGeometryChanged.emit()
        return True

    def apply_config(self, config: AchievementPulsePresentationConfig) -> bool:
        """Live appearance entry (the family binder limits which fields may move: never the runtime's settings)."""
        if self._retired or config == self.config:
            return False
        self._snapshot = replace(self._snapshot, config=config)
        self.stateChanged.emit()
        return True

    def apply_style(self, style: AchievementPulsePresentationStyle) -> bool:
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
        if self._achievement_runtime_service is not None and self._runtime_attached:
            self._achievement_runtime_service.stop()
            self._achievement_runtime_service.detach_consumer(self)
        self._runtime_attached = False
        self._achievement_runtime_service = None
        self._field_model.replace_rows(())
        self._unlock_model.replace_rows(())

    @Property(QObject, constant=True)
    def fieldModel(self) -> QObject:
        return self._field_model

    @Property(QObject, constant=True)
    def unlockModel(self) -> QObject:
        return self._unlock_model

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
        color = QColor(self.card.accent)
        return color if color.isValid() else QColor(199, 213, 224, 255)

    @Property(str, constant=True)
    def logoSource(self) -> str:
        return _STEAM_LOGO

    @Property(str, notify=stateChanged)
    def artworkSource(self) -> str:
        return self._snapshot.artwork_source

    @Property(str, notify=stateChanged)
    def latestArtworkSource(self) -> str:
        return self._snapshot.latest_artwork_source

    @Property(bool, notify=stateChanged)
    def showArtwork(self) -> bool:
        return self.config.show_artwork

    @Property(bool, notify=stateChanged)
    def showLatestArtwork(self) -> bool:
        return self.config.show_latest_artwork

    @Property(str, notify=stateChanged)
    def artworkShape(self) -> str:
        return self.config.artwork_shape

    @Property(float, notify=stateChanged)
    def squareArtworkSize(self) -> float:
        return float(self.config.square_artwork_size)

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
        return self._custom_header_alignment

    @Property(str, notify=customGeometryChanged)
    def customHeaderAnchor(self) -> str:
        return self._custom_header_anchor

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
    def customBadgeWidthScale(self) -> float:
        return float(self._custom_badge_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customBadgeHeightScale(self) -> float:
        return float(self._custom_badge_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customBadgeXOffset(self) -> float:
        return float(self._custom_badge_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customBadgeYOffset(self) -> float:
        return float(self._custom_badge_geometry[3])

    @Property(float, notify=customGeometryChanged)
    def customProgressCircleScale(self) -> float:
        return float(self._custom_progress_circle_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customProgressCircleXOffset(self) -> float:
        return float(self._custom_progress_circle_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customProgressCircleYOffset(self) -> float:
        return float(self._custom_progress_circle_geometry[3])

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
        return self._custom_game_name_alignment

    @Property(float, notify=customGeometryChanged)
    def customFirstAchievementWidthScale(self) -> float:
        return float(self._custom_first_achievement_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customFirstAchievementHeightScale(self) -> float:
        return float(self._custom_first_achievement_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customFirstAchievementXOffset(self) -> float:
        return float(self._custom_first_achievement_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customFirstAchievementYOffset(self) -> float:
        return float(self._custom_first_achievement_geometry[3])

    @Property(str, notify=customGeometryChanged)
    def customFirstAchievementAlignment(self) -> str:
        return self._custom_first_achievement_alignment

    @Property(float, notify=customGeometryChanged)
    def customAchievementListWidthScale(self) -> float:
        return float(self._custom_achievement_list_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customAchievementListHeightScale(self) -> float:
        return float(self._custom_achievement_list_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customAchievementListXOffset(self) -> float:
        return float(self._custom_achievement_list_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customAchievementListYOffset(self) -> float:
        return float(self._custom_achievement_list_geometry[3])

    @Property(str, notify=customGeometryChanged)
    def customAchievementListAlignment(self) -> str:
        return self._custom_achievement_list_alignment

    @Property(float, notify=customGeometryChanged)
    def customFieldGroupWidthScale(self) -> float:
        return float(self._custom_field_group_geometry[0])

    @Property(float, notify=customGeometryChanged)
    def customFieldGroupHeightScale(self) -> float:
        return float(self._custom_field_group_geometry[1])

    @Property(float, notify=customGeometryChanged)
    def customFieldGroupXOffset(self) -> float:
        return float(self._custom_field_group_geometry[2])

    @Property(float, notify=customGeometryChanged)
    def customFieldGroupYOffset(self) -> float:
        return float(self._custom_field_group_geometry[3])

    @Property(bool, notify=stateChanged)
    def doubleCapsules(self) -> bool:
        return self.config.double_capsules

    @Property(bool, notify=stateChanged)
    def progressPulseEnabled(self) -> bool:
        return self.config.progress_pulse

    @Property(bool, notify=stateChanged)
    def progressCircleMaterialEnabled(self) -> bool:
        return self.config.progress_circle_material

    @Property(bool, notify=stateChanged)
    def shelfStyle(self) -> bool:
        return self.config.shelf_style

    @Property(bool, notify=stateChanged)
    def totalFieldEnabled(self) -> bool:
        return self._progress_value(self.card)[2]

    @Property(str, notify=stateChanged)
    def progressText(self) -> str:
        text, _numeric, _visible = self._progress_value(self.card)
        return text or "Unknown"

    @Property(float, notify=stateChanged)
    def capsuleFontSize(self) -> float:
        return float(self.config.capsule_font_size)

    @Property(float, notify=stateChanged)
    def capsuleHeight(self) -> float:
        return achievement_capsule_geometry(
            font_family=self.config.font_family,
            capsule_font_size=self.config.capsule_font_size,
        )[0]

    @Property(float, notify=stateChanged)
    def capsuleGap(self) -> float:
        return achievement_capsule_geometry(
            font_family=self.config.font_family,
            capsule_font_size=self.config.capsule_font_size,
        )[1]

    @Property(QColor, notify=stateChanged)
    def capsuleFillColor(self) -> QColor:
        return QColor(*self.config.capsule_fill_color)

    @Property(QColor, notify=stateChanged)
    def capsuleBorderColor(self) -> QColor:
        return QColor(*self.config.capsule_border_color)

    @Property(QColor, notify=stateChanged)
    def progressRingColor(self) -> QColor:
        return QColor(*self.config.progress_ring_color)

    @Property(str, notify=stateChanged)
    def progressRingSurfaceMaterial(self) -> str:
        return self.config.progress_ring_surface_material

    @Property(str, notify=stateChanged)
    def progressCircleSurfaceMaterial(self) -> str:
        return self.config.progress_circle_surface_material

    @Property(QColor, notify=stateChanged)
    def progressDiscMaterialColor(self) -> QColor:
        return QColor(*self.config.progress_disc_material_color)

    @Property(QColor, notify=stateChanged)
    def steamMetricSeparatorColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.metric_separator)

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
    def steamArtworkGradientStartColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_gradient_start)

    @Property(QColor, notify=stateChanged)
    def steamArtworkGradientEndColor(self) -> QColor:
        return QColor(*self.config.semantic_palette.artwork_gradient_end)

    @Property(str, notify=stateChanged)
    def fontFamily(self) -> str:
        return self.config.font_family

    @Property(float, notify=stateChanged)
    def fontSize(self) -> float:
        return float(self.config.font_size)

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
        return self.config.authored_size_for(self._capsule_rows)[0]

    @Property(float, notify=stateChanged)
    def baseAuthoredHeight(self) -> float:
        return self.config.authored_size_for(self._capsule_rows)[1]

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


class RetainedAchievementPulsePresentation:
    """One retained Achievement Pulse item with semantic action routing."""

    def __init__(
        self,
        *,
        host: OrdinaryWidgetPresentationHost,
        model: AchievementPulsePresentationModel,
        geometry: OverlayWidgetGeometry,
        fade_opacity: float = 0.0,
        on_settings_requested: Callable[[str], Any] | None = None,
        on_steam_action_requested: Callable[[str, str], bool] | None = None,
    ) -> None:
        self._model = model
        self._on_settings_requested = on_settings_requested
        self._on_steam_action_requested = on_steam_action_requested
        self._retained: RetainedOverlayWidget = host.create_family_widget(
            "achievement_pulse",
            initial_properties={"achievementModel": model},
            object_name="achievement_pulse",
            model_identity="achievement_pulse",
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
    def model(self) -> AchievementPulsePresentationModel:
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
        # Side handles may carry one logical content box. Historical per-value
        # artwork/font keys remain ignored. In CUSTOM the shared child_geometry
        # payload owns admitted child rectangles while preserved Settings values
        # remain the non-CUSTOM/reset baseline.
        # A trimmed width is valid only when the saved Header is right-aligned.
        # Hydrate that semantic state before validating the saved content box;
        # the previous order silently restored a truncated CUSTOM parent with
        # an untrimmed inner canvas on fresh generation construction.
        child_geometry = payload.get("child_geometry") if isinstance(payload, Mapping) else None
        self._model.set_custom_child_geometry(child_geometry)
        extent = payload.get("content_extent") if isinstance(payload, Mapping) else None
        if isinstance(extent, (tuple, list)) and len(extent) == 2:
            self._model.set_content_extent(extent[0], extent[1])
        else:
            self._model.clear_content_extent()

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
        style = AchievementPulsePresentationStyle.project(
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
    "AchievementPulsePresentationConfig",
    "AchievementPulsePresentationModel",
    "AchievementPulsePresentationSnapshot",
    "AchievementPulsePresentationStyle",
    "AchievementPulseUnlockListModel",
    "AchievementPulseUnlockRow",
    "RetainedAchievementPulsePresentation",
]
