"""Stable retained Media presentation with transport, volume and mute projection."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
import json
import math
import re
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Property, Signal
from PySide6.QtGui import QColor, QImage

from core.media.provider_registry import (
    get_media_provider_header_name,
    preserve_provider_setting,
)
from core.settings.default_contract import require_canonical_default
from ui.resources.assets import resource_url
from ui.widget_theme_active import get_active_widget_theme
from core.settings.shadow_direction import (
    resolve_directional_extensions,
    resolve_signed_offset,
)
from rendering.quick.shadow_snapshot import QuickShadowSnapshot
from rendering.quick.media_artwork import MediaArtworkImageProvider
from rendering.custom_child_geometry import (
    CustomChildSize,
    child_role_map,
    clamp_child_geometry,
)
from rendering.widget_descriptors import get_widget_runtime_descriptor

if TYPE_CHECKING:
    from widgets.media_runtime import MediaRuntimeSnapshot
    from widgets.media_volume_runtime import MediaVolumeRuntimeSnapshot
    from widgets.system_mute_runtime import SystemMuteRuntimeSnapshot

from .theme_projection import (
    drawn_card_corners,
    resolve_soft_text_shadow,
    configured_rgba_override,
    resolve_card_surface_colors,
    resolve_header_colors,
    resolve_primary_text_color,
    resolve_rgba_role,
    theme_surface_mode,
)

from .host import (
    ORDINARY_CARD_SHADOW_BASE,
    ORDINARY_TEXT_SHADOW_BASE,
    OrdinaryWidgetPresentationHost,
    OverlayCardStyle,
    OverlayWidgetGeometry,
    RetainedOverlayWidget,
)


_PROVIDER_LOGOS = {
    "spotify": "Spotify_Primary_Logo_RGB_Black.png",
    # A generic browser AUMID cannot prove the site. Never show a Spotify logo
    # for YouTube Music or any other tab selected through the browser fallback.
    "spotify_browser": "",
    "musicbee": "icons8-musicbee-96.png",
    "yt_music": "YouTube_Music_Icon_RGB.png",
    "apple_music": "Apple_Music_Icon_RGB.png",
}


def _bounded_float(value: object, default: float, low: float, high: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = float(default)
    return max(low, min(high, parsed))


def _bounded_int(value: object, default: int, low: int, high: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = int(default)
    return max(low, min(high, parsed))


def _as_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "on"}:
            return True
        if normalized in {"false", "0", "no", "off"}:
            return False
    return default if value is None else bool(value)


def _rgba(
    value: object, default: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    if isinstance(value, QColor):
        color = QColor(value)
    elif isinstance(value, (tuple, list)) and len(value) in {3, 4}:
        channels = list(value)
        if len(channels) == 3:
            channels.append(255)
        try:
            color = QColor(*(max(0, min(255, int(channel))) for channel in channels))
        except (TypeError, ValueError):
            color = QColor(*default)
    else:
        color = QColor(str(value)) if value is not None else QColor()
    if not color.isValid():
        color = QColor(*default)
    return color.red(), color.green(), color.blue(), color.alpha()


def _with_alpha(rgba: tuple[int, int, int, int], scale: float) -> QColor:
    color = QColor(*rgba)
    color.setAlpha(max(0, min(255, int(round(color.alpha() * scale)))))
    return color


_TITLE_CASE_WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
_TITLE_CASE_CONTRACTION_SUFFIXES = frozenset({"d", "ll", "m", "re", "s", "t", "ve"})


def _title_case_metadata(value: object) -> str:
    """Normalize one provider metadata field to stable display title case.

    Runtime/provider truth stays untouched; only the retained presentation snapshot
    is normalized. Apostrophe contractions remain natural (``DON'T`` -> ``Don't``)
    while proper-name apostrophe segments still capitalize (``O'NEILL`` ->
    ``O'Neill``). Hyphen/slash separated words are handled by the regex as
    independent lexical segments.
    """

    text = str(value or "").strip()
    if not text:
        return ""

    def _normalize_word(match: re.Match[str]) -> str:
        word = match.group(0).lower()
        pieces = re.split(r"(['’])", word)
        if pieces and pieces[0]:
            pieces[0] = pieces[0][0].upper() + pieces[0][1:]
        for index in range(2, len(pieces), 2):
            segment = pieces[index]
            if segment and segment not in _TITLE_CASE_CONTRACTION_SUFFIXES:
                pieces[index] = segment[0].upper() + segment[1:]
        return "".join(pieces)

    return _TITLE_CASE_WORD_RE.sub(_normalize_word, text)


@dataclass(frozen=True)
class MediaPresentationConfig:
    widget_id: str
    provider: str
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
    show_header_frame: bool
    show_album: bool
    show_playback_state: bool
    artwork_size: int
    rounded_artwork_border: bool
    show_controls: bool
    playback_progress_enabled: bool
    playback_progress_height: int
    playback_progress_fill_color: tuple[int, int, int, int]
    playback_progress_shadow_enabled: bool
    playback_progress_glow_enabled: bool
    playback_progress_glow_color: tuple[int, int, int, int]
    app_volume_enabled: bool
    app_volume_fill_color: tuple[int, int, int, int]
    app_volume_border_color: tuple[int, int, int, int]
    app_volume_border_width_px: float
    app_volume_track_color: tuple[int, int, int, int]
    controls_surface_color: tuple[int, int, int, int]
    controls_surface_material: str
    controls_border_color: tuple[int, int, int, int]
    controls_separator_color: tuple[int, int, int, int]
    controls_icon_color: tuple[int, int, int, int]
    system_mute_background_color: tuple[int, int, int, int]
    system_mute_border_color: tuple[int, int, int, int]
    system_mute_inner_border_color: tuple[int, int, int, int]
    system_mute_icon_color: tuple[int, int, int, int]
    system_mute_muted_icon_color: tuple[int, int, int, int]
    playback_progress_track_color: tuple[int, int, int, int]
    playback_progress_shadow_color: tuple[int, int, int, int]
    system_mute_enabled: bool

    @classmethod
    def from_mapping(
        cls,
        values: Mapping[str, object],
        *,
        widget_id: str = "media",
    ) -> "MediaPresentationConfig":
        """Normalize Media state with canonical defaults as the repair baseline."""

        defaults = require_canonical_default("widgets.media")
        if not isinstance(defaults, Mapping):
            raise TypeError("Canonical widgets.media default must be a mapping")
        merged = dict(defaults)
        if isinstance(values, Mapping):
            merged.update(values)
        transport_material = str(merged["controls_surface_material"]).strip().lower()
        # "flat" shipped briefly in the earlier cumulative handoff. Preserve
        # those users' choice when the setting is renamed Normal.
        if transport_material == "flat":
            transport_material = "normal"
        if transport_material not in {"inherit", "normal"}:
            transport_material = "inherit"
        return cls(
            widget_id=str(widget_id or "media"),
            provider=preserve_provider_setting(merged["provider"] or defaults["provider"]),
            font_family=str(merged["font_family"] or defaults["font_family"]),
            font_size=_bounded_int(merged["font_size"], int(defaults["font_size"]), 8, 256),
            text_color=_rgba(merged["color"], tuple(defaults["color"])),
            show_background=_as_bool(merged["show_background"], bool(defaults["show_background"])),
            background_color=_rgba(merged["bg_color"], tuple(defaults["bg_color"])),
            background_opacity=_bounded_float(merged["bg_opacity"], float(defaults["bg_opacity"]), 0.0, 1.0),
            border_color=_rgba(merged["border_color"], tuple(defaults["border_color"])),
            border_opacity=_bounded_float(merged["border_opacity"], float(defaults["border_opacity"]), 0.0, 1.0),
            header_fill_color=_rgba(merged["header_fill_color"], tuple(defaults["header_fill_color"])),
            header_border_color=_rgba(merged["header_border_color"], tuple(defaults["header_border_color"])),
            header_text_color=_rgba(merged["header_text_color"], tuple(defaults["header_text_color"])),
            show_header_frame=_as_bool(merged["show_header_frame"], bool(defaults["show_header_frame"])),
            show_album=_as_bool(merged["show_album"], bool(defaults["show_album"])),
            show_playback_state=_as_bool(merged["show_playback_state"], bool(defaults["show_playback_state"])),
            artwork_size=_bounded_int(merged["artwork_size"], int(defaults["artwork_size"]), 48, 512),
            rounded_artwork_border=_as_bool(merged["rounded_artwork_border"], bool(defaults["rounded_artwork_border"])),
            show_controls=_as_bool(merged["show_controls"], bool(defaults["show_controls"])),
            playback_progress_enabled=_as_bool(
                merged["playback_progress_enabled"], bool(defaults["playback_progress_enabled"])
            ),
            playback_progress_height=_bounded_int(
                merged["playback_progress_height"], int(defaults["playback_progress_height"]), 3, 18
            ),
            playback_progress_fill_color=_rgba(
                merged["playback_progress_fill_color"], tuple(defaults["playback_progress_fill_color"])
            ),
            playback_progress_track_color=_rgba(
                merged["playback_progress_track_color"], tuple(defaults["playback_progress_track_color"])
            ),
            playback_progress_shadow_color=_rgba(
                merged["playback_progress_shadow_color"], tuple(defaults["playback_progress_shadow_color"])
            ),
            playback_progress_shadow_enabled=_as_bool(
                merged["playback_progress_shadow_enabled"], bool(defaults["playback_progress_shadow_enabled"])
            ),
            playback_progress_glow_enabled=_as_bool(
                merged["playback_progress_glow_enabled"], bool(defaults["playback_progress_glow_enabled"])
            ),
            playback_progress_glow_color=_rgba(
                merged["playback_progress_glow_color"], tuple(defaults["playback_progress_glow_color"])
            ),
            app_volume_enabled=_as_bool(
                merged["spotify_volume_enabled"], bool(defaults["spotify_volume_enabled"])
            ),
            app_volume_fill_color=_rgba(
                merged["spotify_volume_fill_color"], tuple(defaults["spotify_volume_fill_color"])
            ),
            app_volume_border_color=_rgba(
                merged["spotify_volume_border_color"], tuple(defaults["spotify_volume_border_color"])
            ),
            app_volume_border_width_px=_bounded_float(
                merged["spotify_volume_border_width_px"],
                float(defaults["spotify_volume_border_width_px"]), 0.0, 8.0
            ),
            app_volume_track_color=_rgba(
                merged["spotify_volume_track_color"], tuple(defaults["spotify_volume_track_color"])
            ),
            system_mute_enabled=_as_bool(
                merged["mute_button_enabled"], bool(defaults["mute_button_enabled"])
            ),
            controls_surface_color=_rgba(merged["bg_color"], tuple(defaults["bg_color"])),
            controls_surface_material=transport_material,
            controls_border_color=_rgba(merged["border_color"], tuple(defaults["border_color"])),
            controls_separator_color=_rgba(merged["border_color"], tuple(defaults["border_color"])),
            controls_icon_color=_rgba(merged["color"], tuple(defaults["color"])),
            system_mute_background_color=_rgba(merged["bg_color"], tuple(defaults["bg_color"])),
            system_mute_border_color=_rgba(merged["border_color"], tuple(defaults["border_color"])),
            system_mute_inner_border_color=_rgba(merged["border_color"], tuple(defaults["border_color"])),
            system_mute_icon_color=_rgba(merged["color"], tuple(defaults["color"])),
            system_mute_muted_icon_color=_rgba(merged["color"], tuple(defaults["color"])),
        )

    @classmethod
    def from_widgets_mapping(
        cls, widgets: Mapping[str, object]
    ) -> "MediaPresentationConfig":
        defaults = require_canonical_default("widgets.media")
        if not isinstance(defaults, Mapping):
            raise TypeError("Canonical widgets.media default must be a mapping")
        values = widgets.get("media", {})
        merged = dict(defaults)
        current = values if isinstance(values, Mapping) else {}
        if isinstance(values, Mapping):
            merged.update(values)
        config = cls.from_mapping(merged)
        from .surface_material import resolve_media_controls_surface_mode
        outline_width = config.app_volume_border_width_px
        if outline_width == float(defaults["spotify_volume_border_width_px"]):    # untouched: the theme's
            outline_width = get_active_widget_theme().value("media.volume.outline.width")
        config = replace(config, app_volume_border_width_px=outline_width, controls_surface_material=theme_surface_mode(
            resolve_media_controls_surface_mode(widgets), "media.transport.material"))

        header_fill, header_border, header_text = resolve_header_colors(
            "media",
            values=current,
            defaults=defaults,
            fill=config.header_fill_color,
            border=config.header_border_color,
            text=config.header_text_color,
        )

        controls_surface = QColor(*config.background_color)
        controls_surface.setAlpha(
            max(150, min(235, int(round(150 + 85 * config.background_opacity))))
        )
        controls_surface_rgba = (
            controls_surface.red(), controls_surface.green(),
            controls_surface.blue(), controls_surface.alpha(),
        )
        local_common = {
            "local.surface": controls_surface_rgba,
            "local.surface.alt": config.background_color,
            "local.border": (255, 255, 255, 85),
            "local.separator": (255, 255, 255, 56),
            "local.text": config.text_color,
            "local.muted": (200, 200, 200, 180),
            "local.accent": config.playback_progress_fill_color,
        }
        volume_fill_override = configured_rgba_override(
            current, defaults,
            "spotify_volume_fill_color", config.app_volume_fill_color,
        )
        volume_outline_override = configured_rgba_override(
            current, defaults,
            "spotify_volume_border_color", config.app_volume_border_color,
        )
        volume_track_override = configured_rgba_override(
            current, defaults,
            "spotify_volume_track_color", config.app_volume_track_color,
        )
        progress_track_override = configured_rgba_override(
            current, defaults,
            "playback_progress_track_color", config.playback_progress_track_color,
        )
        progress_fill_override = configured_rgba_override(
            current, defaults,
            "playback_progress_fill_color", config.playback_progress_fill_color,
        )
        progress_shadow_override = configured_rgba_override(
            current, defaults,
            "playback_progress_shadow_color", config.playback_progress_shadow_color,
        )
        progress_glow_override = configured_rgba_override(
            current, defaults,
            "playback_progress_glow_color", config.playback_progress_glow_color,
        )
        card_background, card_border = resolve_card_surface_colors(
            values=current,
            defaults=defaults,
            background_color=config.background_color,
            background_opacity=config.background_opacity,
            border_color=config.border_color,
            border_opacity=config.border_opacity,
        )
        text_color = resolve_primary_text_color(
            values=current,
            defaults=defaults,
            text_color=config.text_color,
        )
        local_common["local.text"] = text_color
        transport_outline = resolve_rgba_role(
            "media.transport.border", local_roles=local_common, fallback=(255, 255, 255, 85)
        )

        return replace(
            config,
            text_color=text_color,
            background_color=card_background,
            background_opacity=1.0,
            border_color=card_border,
            border_opacity=1.0,
            header_fill_color=header_fill,
            header_border_color=header_border,
            header_text_color=header_text,
            controls_surface_color=resolve_rgba_role(
                "media.transport.surface", local_roles=local_common, fallback=controls_surface_rgba
            ),
            controls_border_color=transport_outline,
            # One semantic border authority for this bar, regardless of theme.
            controls_separator_color=transport_outline,
            controls_icon_color=resolve_rgba_role(
                "media.transport.icon", local_roles=local_common, fallback=config.text_color
            ),
            system_mute_background_color=resolve_rgba_role(
                "media.mute.surface", local_roles=local_common, fallback=config.background_color
            ),
            system_mute_border_color=resolve_rgba_role(
                "media.mute.border", local_roles={**local_common, "local.border": (255, 255, 255, 65)},
                fallback=(255, 255, 255, 65),
            ),
            system_mute_inner_border_color=resolve_rgba_role(
                "media.mute.inner_border", local_roles={**local_common, "local.border": (0, 0, 0, 60)},
                fallback=(0, 0, 0, 60),
            ),
            system_mute_icon_color=resolve_rgba_role(
                "media.mute.icon", local_roles=local_common, fallback=config.text_color
            ),
            system_mute_muted_icon_color=resolve_rgba_role(
                "media.mute.muted_icon", local_roles=local_common, fallback=(200, 200, 200, 180)
            ),
            app_volume_track_color=resolve_rgba_role(
                "media.volume.track",
                local_roles={**local_common, "local.surface": config.app_volume_track_color},
                fallback=config.app_volume_track_color, explicit=volume_track_override,
            ),
            app_volume_fill_color=resolve_rgba_role(
                "media.volume.fill",
                local_roles={**local_common, "local.accent": config.app_volume_fill_color},
                fallback=config.app_volume_fill_color, explicit=volume_fill_override,
            ),
            app_volume_border_color=resolve_rgba_role(
                "media.volume.outline",
                local_roles={**local_common, "local.border": config.app_volume_border_color},
                fallback=config.app_volume_border_color, explicit=volume_outline_override,
            ),
            playback_progress_track_color=resolve_rgba_role(
                "media.progress.track",
                local_roles={**local_common, "local.surface.alt": config.playback_progress_track_color},
                fallback=config.playback_progress_track_color, explicit=progress_track_override,
            ),
            playback_progress_fill_color=resolve_rgba_role(
                "media.progress.fill", local_roles=local_common,
                fallback=config.playback_progress_fill_color, explicit=progress_fill_override,
            ),
            playback_progress_glow_color=resolve_rgba_role(
                "media.progress.glow", local_roles=local_common,
                fallback=config.playback_progress_glow_color, explicit=progress_glow_override,
            ),
            playback_progress_shadow_color=resolve_rgba_role(
                "media.progress.shadow",
                local_roles={**local_common, "local.muted": config.playback_progress_shadow_color},
                fallback=config.playback_progress_shadow_color, explicit=progress_shadow_override,
            ),
        )


@dataclass(frozen=True)
class MediaPresentationStyle:
    card_style: OverlayCardStyle
    text_shadow_enabled: bool
    text_shadow_soft: bool
    text_shadow_color: QColor
    text_shadow_offset_x: float
    text_shadow_offset_y: float
    surface_shadow_enabled: bool
    surface_shadow_color: QColor
    surface_shadow_blur: float
    surface_shadow_offset_x: float
    surface_shadow_offset_y: float

    @classmethod
    def project(
        cls,
        config: MediaPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> "MediaPresentationStyle":
        shadow = QuickShadowSnapshot.from_mapping(shadow_values)
        card_offset = resolve_signed_offset(shadow.direction, *ORDINARY_CARD_SHADOW_BASE)
        card_extensions = resolve_directional_extensions(
            shadow.direction, shadow.frame_extra_offset
        )
        text_offset = resolve_signed_offset(
            shadow.direction,
            ORDINARY_TEXT_SHADOW_BASE[0] + shadow.text_extra_offset,
            ORDINARY_TEXT_SHADOW_BASE[1] + shadow.text_extra_offset,
        )
        # Media sub-surfaces share the global card-shadow direction vector. QML
        # applies the small per-surface displacement multipliers and bounded cached
        # blur requested for artwork, transport, and app-volume framing.
        surface_offset = resolve_signed_offset(
            shadow.direction, *ORDINARY_CARD_SHADOW_BASE
        )
        shadow_rgba = shadow.color
        return cls(
            card_style=OverlayCardStyle(
                shell_enabled=config.show_background,
                background_color=_with_alpha(
                    config.background_color, config.background_opacity
                ),
                border_color=_with_alpha(config.border_color, config.border_opacity),
                border_width=max(0.0, float(border_width)),
                **drawn_card_corners("media"),
                padding=20.0,
                shadow_enabled=(
                    config.show_background
                    and shadow.enabled
                ),
                shadow_color=_with_alpha(
                    shadow_rgba,
                    shadow.frame_opacity,
                ),
                shadow_blur=shadow.blur_radius,
                shadow_offset_x=float(card_offset[0]),
                shadow_offset_y=float(card_offset[1]),
                shadow_extend_left=card_extensions[0],
                shadow_extend_top=card_extensions[1],
                shadow_extend_right=card_extensions[2],
                shadow_extend_bottom=card_extensions[3],
            ),
            text_shadow_enabled=shadow.text_enabled,
            text_shadow_soft=resolve_soft_text_shadow(
                shadow, bare_ink=None if config.show_background else config.text_color),
            text_shadow_color=_with_alpha(
                shadow_rgba,
                shadow.text_opacity,
            ),
            text_shadow_offset_x=float(text_offset[0]),
            text_shadow_offset_y=float(text_offset[1]),
            surface_shadow_enabled=shadow.enabled,
            surface_shadow_color=_with_alpha(
                shadow_rgba,
                shadow.frame_opacity * 0.45,
            ),
            surface_shadow_blur=max(
                2.0,
                min(6.0, shadow.blur_radius * 0.25),
            ),
            surface_shadow_offset_x=float(surface_offset[0]),
            surface_shadow_offset_y=float(surface_offset[1]),
        )


@dataclass(frozen=True)
class MediaPresentationSnapshot:
    config: MediaPresentationConfig
    style: MediaPresentationStyle
    revision: int = 0
    provider: str = "spotify"
    has_track: bool = False
    title: str = "No Media Playing"
    artist: str = ""
    album: str = ""
    playback_state: str = "unknown"
    can_play_pause: bool = False
    can_previous: bool = False
    can_next: bool = False
    can_seek: bool = False
    position_ms: int = 0
    duration_ms: int = 0
    artwork_source: str = ""
    interaction_enabled: bool = False
    app_volume_revision: int = 0
    app_volume_supported: bool = False
    app_volume_runtime_available: bool = False
    app_volume_level: float = 1.0
    system_mute_revision: int = 0
    system_mute_runtime_available: bool = False
    system_muted: bool = False


class MediaPresentationModel(QObject):
    """Stable coherent snapshot consumer for one retained Media card."""

    stateChanged = Signal()
    customGeometryChanged = Signal()
    volumeTargetChanged = Signal(str, str)

    def __init__(
        self,
        config: MediaPresentationConfig,
        style: MediaPresentationStyle,
        artwork_provider: MediaArtworkImageProvider,
        runtime_service: Any | None = None,
        volume_runtime_service: Any | None = None,
        system_mute_runtime_service: Any | None = None,
        *,
        runtime_generation: int | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._runtime_generation = runtime_generation
        self._thread_manager = None
        self._runtime_service = runtime_service
        self._volume_runtime_service = volume_runtime_service
        self._volume_runtime_attached = False
        self._system_mute_runtime_service = system_mute_runtime_service
        self._system_mute_runtime_attached = False
        self._artwork_provider = artwork_provider
        self._artwork_identity = ""
        self._snapshot = MediaPresentationSnapshot(
            config=config,
            style=style,
            provider=config.provider,
        )
        # CUSTOM side-resize owns only this presentation-local logical box.
        # Settings remain the sole authority for font/artwork values; corner/
        # wheel resize continues to apply the retained root's uniform transform.
        self._content_extent: tuple[int, int] | None = None
        # CUSTOM child geometry is presentation-only retained state. The shared
        # session owns normalized persistence in size_payload.child_geometry;
        # Media projects the descriptor map as one constant-size retained value,
        # never one Python field/schema branch per newly admitted child role.
        descriptor = get_widget_runtime_descriptor("media")
        if descriptor is None or not descriptor.custom_child_roles:
            raise RuntimeError("Media CUSTOM child-role descriptor is missing")
        self._custom_child_roles = child_role_map(descriptor.custom_child_roles)
        self._custom_child_geometry: dict[str, CustomChildSize] = {
            role_id: CustomChildSize() for role_id in self._custom_child_roles
        }
        self._active = False
        self._retired = False

    def set_runtime_service(self, service: Any) -> None:
        if self._retired:
            raise RuntimeError("cannot inject a retired Media presentation model")
        if self._active and service is not self._runtime_service:
            raise RuntimeError("cannot replace the active Media runtime service")
        self._runtime_service = service

    def set_volume_runtime_service(self, service: Any) -> None:
        """Inject the existing presentation-neutral app-volume lease."""

        if self._retired:
            raise RuntimeError("cannot inject a retired Media presentation model")
        if self._active and service is not self._volume_runtime_service:
            raise RuntimeError("cannot replace the active Media volume runtime service")
        self._volume_runtime_service = service

    def set_system_mute_runtime_service(self, service: Any) -> None:
        """Inject the existing presentation-neutral system-mute lease."""

        if self._retired:
            raise RuntimeError("cannot inject a retired Media presentation model")
        if self._active and service is not self._system_mute_runtime_service:
            raise RuntimeError("cannot replace the active system-mute runtime service")
        self._system_mute_runtime_service = service

    @property
    def config(self) -> MediaPresentationConfig:
        return self._snapshot.config

    @property
    def style(self) -> MediaPresentationStyle:
        return self._snapshot.style

    @property
    def is_active(self) -> bool:
        return self._active and not self._retired

    def activate(self, thread_manager: Any) -> None:
        if self._retired:
            raise RuntimeError("cannot activate a retired Media presentation model")
        if self._active:
            return
        service = self._runtime_service
        if service is None:
            raise RuntimeError("Media runtime service is not configured")
        self._thread_manager = thread_manager
        service.set_thread_manager(thread_manager)
        service.attach_consumer(self)
        self._active = True
        if not service.start():
            self._active = False
            service.detach_consumer(self)
            raise RuntimeError("Media runtime service failed to start")
        try:
            self._start_volume_runtime_if_enabled()
            self._start_system_mute_runtime_if_enabled()
        except Exception:
            self._stop_and_detach_system_mute_runtime()
            self._stop_and_detach_volume_runtime()
            self._active = False
            service.stop()
            service.detach_consumer(self)
            raise

    def retire(self) -> None:
        if self._retired:
            return
        self._retired = True
        self._active = False
        service = self._runtime_service
        self._stop_and_detach_system_mute_runtime()
        self._stop_and_detach_volume_runtime()
        if service is not None:
            service.stop()
            service.detach_consumer(self)
        self._release_artwork()

    def apply_config(self, config: MediaPresentationConfig) -> bool:
        self._last_apply_moved_provider = False
        if config == self.config:
            return False
        provider_changed = config.provider != self.config.provider
        self._last_apply_moved_provider = provider_changed
        if provider_changed:
            self._release_artwork()
            self._replace_snapshot(
                replace(
                    self._snapshot,
                    config=config,
                    provider=config.provider,
                    has_track=False,
                    title="No Media Playing",
                    artist="",
                    album="",
                    playback_state="unknown",
                    can_play_pause=False,
                    can_previous=False,
                    can_next=False,
                    can_seek=False,
                    position_ms=0,
                    duration_ms=0,
                    artwork_source="",
                )
            )
        else:
            self._replace_snapshot(replace(self._snapshot, config=config))
        if provider_changed and self._runtime_service is not None:
            self._runtime_service.set_provider_runtime(
                config.provider, source="settings"
            )
        if provider_changed and self._volume_runtime_service is not None:
            self._volume_runtime_service.set_provider_runtime(config.provider)
        self._sync_volume_runtime_activation()
        self._sync_system_mute_runtime_activation()
        return True

    def live_apply_divergence(self) -> str | None:
        """L3-c audit S4: why the runtime services do not run this model's provider (None: they do). A retired shared
        owner refuses ``set_provider`` and the lease falls back to the owner's old provider; the Settings live apply
        then fails into the rebuild rather than keep a model and a store naming a provider nothing runs. Asked only of
        the last ``apply_config`` that moved the provider: a runtime failover (``on_media_runtime_provider_changed``)
        legitimately runs another provider than the config names."""
        from core.media.provider_registry import preserve_provider_setting

        if not getattr(self, "_last_apply_moved_provider", False):
            return None
        wanted = preserve_provider_setting(self.config.provider)
        runtime = self._runtime_service
        if runtime is not None and preserve_provider_setting(runtime.provider) != wanted:
            return f"the Media runtime kept provider {runtime.provider!r}, the config names {wanted!r}"
        volume = self._volume_runtime_service
        configured = getattr(volume, "configured_provider", None)
        if volume is not None and configured is not None and preserve_provider_setting(configured) != wanted:
            return f"the app-volume runtime kept provider {configured!r}, the config names {wanted!r}"
        return None

    def apply_style(self, style: MediaPresentationStyle) -> bool:
        if style == self.style:
            return False
        self._replace_snapshot(replace(self._snapshot, style=style))
        return True

    def request_refresh(self) -> bool:
        return bool(
            self.is_active
            and self._runtime_service is not None
            and self._runtime_service.refresh(bust_cache=True)
        )

    def set_interaction_enabled(self, enabled: bool) -> bool:
        """Project the display-local Ctrl/Interaction admission fact."""

        normalized = bool(enabled)
        if normalized == self._snapshot.interaction_enabled:
            return False
        self._replace_snapshot(
            replace(self._snapshot, interaction_enabled=normalized)
        )
        return True

    def set_content_extent(
        self,
        width: float | None,
        height: float | None,
    ) -> bool:
        """Apply one CUSTOM-only Media reflow box.

        The shared CUSTOM owner supplies the logical *outer* retained footprint,
        including the optional fixed-width volume accessory. QML consumes this
        box to reflow the card while keeping Settings-owned style/runtime values
        untouched; admitted child geometry remains a sibling CUSTOM payload. No
        source/runtime ownership changes here.
        """

        if width is None or height is None:
            return self.clear_content_extent()
        try:
            resolved_width = int(round(float(width)))
            resolved_height = int(round(float(height)))
        except (TypeError, ValueError):
            return False
        resolved_width = max(520, min(4000, resolved_width))
        resolved_height = max(210, min(4000, resolved_height))
        extent = (resolved_width, resolved_height)
        if extent == self._content_extent:
            return False
        self._content_extent = extent
        self.stateChanged.emit()
        return True

    def clear_content_extent(self) -> bool:
        """Return Media to its canonical config-derived authored content box."""

        if self._content_extent is None:
            return False
        self._content_extent = None
        self.stateChanged.emit()
        return True

    def set_custom_child_geometry(self, child_geometry: object) -> bool:
        """Project descriptor-normalized Media child geometry into retained state.

        This is called only at CUSTOM hydration/edit payload boundaries. It does
        not touch GSMTC, artwork decoding, volume ownership, mute ownership or
        Settings. One narrow signal updates retained geometry consumers without
        waking unrelated Media state bindings on every drag sample.
        """

        raw = child_geometry if isinstance(child_geometry, Mapping) else {}
        resolved: dict[str, CustomChildSize] = {}
        for role_id, role in self._custom_child_roles.items():
            value = raw.get(role_id) if isinstance(raw, Mapping) else None
            if not isinstance(value, Mapping):
                resolved[role_id] = CustomChildSize()
                continue
            resolved[role_id] = clamp_child_geometry(
                role,
                value.get("width_scale", 1.0),
                value.get("height_scale", 1.0),
                value.get("x_offset", 0.0),
                value.get("y_offset", 0.0),
                value.get("alignment"),
                value.get("anchor"),
            )
        if resolved == self._custom_child_geometry:
            return False
        self._custom_child_geometry = resolved
        self.customGeometryChanged.emit()
        return True

    def _custom_geometry_for(self, role_id: str) -> CustomChildSize:
        return self._custom_child_geometry.get(role_id, CustomChildSize())

    @Property("QVariantMap", notify=customGeometryChanged)
    def customChildGeometry(self) -> dict[str, dict[str, object]]:
        return {
            role_id: geometry.to_mapping()
            for role_id, geometry in self._custom_child_geometry.items()
            if not geometry.is_authored
        }

    def request_transport(self, key: str) -> bool:
        """Route one admitted semantic transport action to the existing owner."""

        normalized = str(key or "").strip().lower()
        service = self._runtime_service
        if not self.is_active or service is None:
            return False
        if normalized == "play" and self.canPlayPause:
            handled = bool(service.play_pause(execute=True))
        elif normalized == "previous" and self.canPrevious:
            handled = bool(service.previous_track(execute=True))
        elif normalized == "next" and self.canNext:
            handled = bool(service.next_track(execute=True))
        else:
            return False
        if not handled:
            self.request_refresh()
        return handled

    def request_seek(self, fraction: float) -> bool:
        """Route one admitted semantic seek without owning playback position."""

        service = self._runtime_service
        if (
            not self.is_active
            or service is None
            or not self.canSeek
            or not self.progressAvailable
        ):
            return False
        try:
            parsed_fraction = float(fraction)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(parsed_fraction):
            return False
        bounded_fraction = max(0.0, min(1.0, parsed_fraction))
        return bool(service.seek_fraction(bounded_fraction, execute=True))

    def request_app_volume(self, level: float) -> bool:
        """Route one semantic app-volume level to the existing volume owner."""

        service = self._volume_runtime_service
        if (
            not self.is_active
            or service is None
            or not self.config.app_volume_enabled
            or not self._snapshot.app_volume_supported
            or not self._snapshot.app_volume_runtime_available
        ):
            return False
        clamped = max(0.0, min(1.0, float(level)))
        return bool(service.set_volume_optimistic(clamped))

    def request_app_volume_step(self, direction: int) -> bool:
        """Apply one admitted keyboard/wheel step through the same owner."""

        if direction == 0:
            return False
        delta = 0.05 if direction > 0 else -0.05
        return self.request_app_volume(self._snapshot.app_volume_level + delta)

    def request_system_mute_toggle(self) -> bool:
        """Route one semantic mute toggle to the existing endpoint owner."""

        service = self._system_mute_runtime_service
        if (
            not self.is_active
            or service is None
            or not self.config.system_mute_enabled
            or not self._snapshot.system_mute_runtime_available
        ):
            return False
        return bool(service.toggle_mute())

    def request_system_volume_step(self, delta: float) -> float | None:
        """Route one admitted global-volume step through the mute owner."""

        service = self._system_mute_runtime_service
        if (
            not self.is_active
            or service is None
            or not self.config.system_mute_enabled
            or not self._snapshot.system_mute_runtime_available
        ):
            return None
        return service.step_system_volume(float(delta))

    def has_live_system_mute_runtime(self) -> bool:
        service = self._system_mute_runtime_service
        return bool(
            self.is_active
            and service is not None
            and self.config.system_mute_enabled
            and self._snapshot.system_mute_runtime_available
            and service.is_running()
        )

    def request_system_mute_refresh(
        self, *, force: bool = False, source: str = "refresh"
    ) -> bool:
        service = self._system_mute_runtime_service
        if not self.is_active or service is None or not service.is_running():
            return False
        return bool(service.request_refresh(force=force, source=source))

    def is_media_consumer_alive(self) -> bool:
        return self.is_active

    def is_media_volume_consumer_alive(self) -> bool:
        return self.is_active

    def is_system_mute_consumer_alive(self) -> bool:
        return self.is_active

    def on_media_runtime_snapshot(self, snapshot: MediaRuntimeSnapshot) -> None:
        if not self.is_active:
            return
        try:
            revision = int(snapshot.revision)
            info = snapshot.info
            provider = str(snapshot.provider)
        except (AttributeError, TypeError, ValueError):
            return
        if revision <= self._snapshot.revision:
            return
        artwork_source = self._project_artwork(snapshot)
        if info is None:
            next_snapshot = replace(
                self._snapshot,
                revision=revision,
                provider=provider,
                has_track=False,
                title="No Media Playing",
                artist="",
                album="",
                playback_state="unknown",
                can_play_pause=False,
                can_previous=False,
                can_next=False,
                can_seek=False,
                position_ms=0,
                duration_ms=0,
                artwork_source=artwork_source,
            )
        else:
            state = str(getattr(info.state, "value", info.state))
            position = max(0, int(info.position_ms or 0))
            duration = max(0, int(info.duration_ms or 0))
            next_snapshot = replace(
                self._snapshot,
                revision=revision,
                provider=provider,
                has_track=True,
                title=_title_case_metadata(info.title or "Unknown Title"),
                artist=_title_case_metadata(
                    info.artist or info.album_artist or "Unknown Artist"
                ),
                album=_title_case_metadata(info.album or ""),
                playback_state=state,
                can_play_pause=bool(info.can_play_pause),
                can_previous=bool(info.can_previous),
                can_next=bool(info.can_next),
                can_seek=bool(info.can_seek),
                position_ms=min(position, duration) if duration else position,
                duration_ms=duration,
                artwork_source=artwork_source,
            )
        self._replace_snapshot(next_snapshot)

    def on_media_runtime_provider_changed(
        self,
        old_provider: str,
        provider: str,
        *,
        source: str,
        persist: bool,
    ) -> None:
        del old_provider, source, persist
        if not self.is_active:
            return

        # Media provider failover is runtime-authoritative for the whole Media
        # family, including the shared app-volume owner. Previously the
        # transport/artwork runtime could switch (for example
        # spotify_browser -> spotify) while the volume owner stayed configured
        # for the original Settings provider. Browser volume begins
        # deliberately unsupported until GSMTC supplies an exact host identity,
        # so that stale provider left the external rail permanently absent even
        # after Media had a valid fallback session. Keep the volume owner on
        # the same provider epoch; the subsequent volume-target callback supplies
        # the exact browser process when the new provider is spotify_browser.
        volume_service = self._volume_runtime_service
        if volume_service is not None:
            volume_service.set_provider_runtime(provider)

        self._release_artwork()
        self._replace_snapshot(
            replace(
                self._snapshot,
                provider=str(provider or self.config.provider),
                has_track=False,
                title="No Media Playing",
                artist="",
                album="",
                playback_state="unknown",
                can_play_pause=False,
                can_previous=False,
                can_next=False,
                can_seek=False,
                position_ms=0,
                duration_ms=0,
                artwork_source="",
            )
        )

    def on_media_runtime_volume_target(self, provider: str, source_id: str) -> None:
        if self.is_active:
            service = self._volume_runtime_service
            if service is not None and self._volume_runtime_attached:
                service.set_runtime_volume_source(provider, source_id)
            self.volumeTargetChanged.emit(str(provider), str(source_id))

    def on_media_volume_runtime_snapshot(
        self, snapshot: MediaVolumeRuntimeSnapshot
    ) -> None:
        """Project one accepted app-volume revision without owning its cadence."""

        if not self.is_active:
            return
        try:
            revision = int(snapshot.revision)
            supported = bool(snapshot.supported)
            available = bool(snapshot.available)
            level = max(0.0, min(1.0, float(snapshot.level)))
        except (AttributeError, TypeError, ValueError):
            return
        if revision <= self._snapshot.app_volume_revision:
            return
        self._replace_snapshot(
            replace(
                self._snapshot,
                app_volume_revision=revision,
                app_volume_supported=supported,
                app_volume_runtime_available=available,
                app_volume_level=level,
            )
        )

    def on_system_mute_runtime_snapshot(
        self, snapshot: SystemMuteRuntimeSnapshot
    ) -> None:
        """Project one accepted event-driven system-mute revision."""

        if not self.is_active:
            return
        try:
            revision = int(snapshot.revision)
            available = bool(snapshot.available)
            muted = bool(snapshot.muted)
        except (AttributeError, TypeError, ValueError):
            return
        if revision <= self._snapshot.system_mute_revision:
            return
        self._replace_snapshot(
            replace(
                self._snapshot,
                system_mute_revision=revision,
                system_mute_runtime_available=available,
                system_muted=muted,
            )
        )

    def _start_volume_runtime_if_enabled(self) -> None:
        service = self._volume_runtime_service
        if service is None or not self.config.app_volume_enabled:
            return
        try:
            if not self._volume_runtime_attached:
                service.set_thread_manager(self._thread_manager)
                service.attach_consumer(self)
                self._volume_runtime_attached = True
            if not service.start():
                raise RuntimeError("Media volume runtime service failed to start")
            snapshot = service.current_snapshot()
            if snapshot is not None:
                self.on_media_volume_runtime_snapshot(snapshot)
        except Exception:
            if self._volume_runtime_attached:
                service.stop()
                service.detach_consumer(self)
                self._volume_runtime_attached = False
            raise

    def _sync_volume_runtime_activation(self) -> None:
        if not self.is_active:
            return
        service = self._volume_runtime_service
        if self.config.app_volume_enabled:
            self._start_volume_runtime_if_enabled()
            return
        if service is not None and self._volume_runtime_attached:
            service.stop()

    def _stop_and_detach_volume_runtime(self) -> None:
        service = self._volume_runtime_service
        if service is not None and self._volume_runtime_attached:
            service.stop()
            service.detach_consumer(self)
            self._volume_runtime_attached = False

    def _start_system_mute_runtime_if_enabled(self) -> None:
        service = self._system_mute_runtime_service
        if service is None or not self.config.system_mute_enabled:
            return
        try:
            if not self._system_mute_runtime_attached:
                service.set_thread_manager(self._thread_manager)
                service.attach_consumer(self)
                self._system_mute_runtime_attached = True
            if not service.start():
                raise RuntimeError("system-mute runtime service failed to start")
            snapshot = service.current_snapshot()
            if snapshot is not None:
                self.on_system_mute_runtime_snapshot(snapshot)
        except Exception:
            self._stop_and_detach_system_mute_runtime()
            raise

    def _sync_system_mute_runtime_activation(self) -> None:
        if not self.is_active:
            return
        service = self._system_mute_runtime_service
        if self.config.system_mute_enabled:
            self._start_system_mute_runtime_if_enabled()
            return
        if service is not None and self._system_mute_runtime_attached:
            service.stop()

    def _stop_and_detach_system_mute_runtime(self) -> None:
        service = self._system_mute_runtime_service
        if service is not None and self._system_mute_runtime_attached:
            service.stop()
            service.detach_consumer(self)
            self._system_mute_runtime_attached = False

    def _project_artwork(self, snapshot: MediaRuntimeSnapshot) -> str:
        key = snapshot.artwork.key
        identity = self._artwork_provider.identity_for_key(key)
        if not identity:
            self._release_artwork()
            return ""
        if identity == self._artwork_identity:
            return self._snapshot.artwork_source
        image = snapshot.artwork.image
        if not isinstance(image, QImage) or image.isNull():
            self._release_artwork()
            return ""
        source = self._artwork_provider.publish(key, image)
        self._release_artwork()
        self._artwork_identity = identity if source else ""
        return source

    def _release_artwork(self) -> None:
        if self._artwork_identity:
            self._artwork_provider.release(self._artwork_identity)
            self._artwork_identity = ""

    def _replace_snapshot(self, snapshot: MediaPresentationSnapshot) -> None:
        if snapshot == self._snapshot:
            return
        self._snapshot = snapshot
        self.stateChanged.emit()

    @Property(int, notify=stateChanged)
    def revision(self) -> int:
        return self._snapshot.revision

    @Property(str, notify=stateChanged)
    def title(self) -> str:
        return self._snapshot.title

    @Property(str, notify=stateChanged)
    def artist(self) -> str:
        return self._snapshot.artist

    @Property(str, notify=stateChanged)
    def album(self) -> str:
        return self._snapshot.album

    @Property(str, notify=stateChanged)
    def playbackState(self) -> str:
        return self._snapshot.playback_state

    @Property(str, notify=stateChanged)
    def providerName(self) -> str:
        return get_media_provider_header_name(self._snapshot.provider) or "MEDIA"

    @Property(str, notify=stateChanged)
    def providerLogoSource(self) -> str:
        filename = _PROVIDER_LOGOS.get(self._snapshot.provider.lower(), "")
        return resource_url(f"branding/logos/{filename}") if filename else ""

    @Property(str, notify=stateChanged)
    def artworkSource(self) -> str:
        return self._snapshot.artwork_source

    @Property(bool, notify=stateChanged)
    def hasArtwork(self) -> bool:
        return bool(self._snapshot.artwork_source)

    @Property(bool, notify=stateChanged)
    def hasTrack(self) -> bool:
        return self._snapshot.has_track

    @Property(bool, notify=stateChanged)
    def canPlayPause(self) -> bool:
        return self._snapshot.can_play_pause

    @Property(bool, notify=stateChanged)
    def canPrevious(self) -> bool:
        return self._snapshot.can_previous

    @Property(bool, notify=stateChanged)
    def canNext(self) -> bool:
        return self._snapshot.can_next

    @Property(bool, notify=stateChanged)
    def canSeek(self) -> bool:
        # A capability flag without a known timeline must not admit a seek.
        # The progress rail itself remains present while track data refreshes.
        return self._snapshot.can_seek and self._snapshot.duration_ms > 0

    @Property(float, notify=stateChanged)
    def progressFraction(self) -> float:
        duration = self._snapshot.duration_ms
        return 0.0 if duration <= 0 else self._snapshot.position_ms / duration

    @Property(bool, notify=stateChanged)
    def interactionEnabled(self) -> bool:
        return self._snapshot.interaction_enabled

    @Property(float, notify=stateChanged)
    def progressHeight(self) -> float:
        return float(self.config.playback_progress_height)

    @Property(QColor, notify=stateChanged)
    def progressFillColor(self) -> QColor:
        return QColor(*self.config.playback_progress_fill_color)

    @Property(QColor, notify=stateChanged)
    def progressTrackColor(self) -> QColor:
        return QColor(*self.config.playback_progress_track_color)

    @Property(QColor, notify=stateChanged)
    def progressShadowColor(self) -> QColor:
        return QColor(*self.config.playback_progress_shadow_color)

    @Property(bool, notify=stateChanged)
    def progressShadowEnabled(self) -> bool:
        return self.config.playback_progress_shadow_enabled

    @Property(bool, notify=stateChanged)
    def progressGlowEnabled(self) -> bool:
        return self.config.playback_progress_glow_enabled

    @Property(QColor, notify=stateChanged)
    def progressGlowColor(self) -> QColor:
        return QColor(*self.config.playback_progress_glow_color)

    @Property(QColor, notify=stateChanged)
    def controlsSurfaceColor(self) -> QColor:
        return QColor(*self.config.controls_surface_color)

    @Property(str, notify=stateChanged)
    def controlsSurfaceMaterial(self) -> str:
        """The one General transport surface choice, shared by card and fullscreen."""
        return self.config.controls_surface_material

    @Property(float, notify=stateChanged)
    def controlsSurfaceOpacityAdjust(self) -> float:
        """Bar-only density adjustment, independent of the Media card and volume."""
        return float(self.style.card_style.media_controls_opacity_adjust)

    @Property(bool, notify=stateChanged)
    def controlsGuard(self) -> bool:
        """The transport bar's own legibility guard, never the card's."""
        return self.style.card_style.media_controls_guard

    @Property(bool, notify=stateChanged)
    def appVolumeGuard(self) -> bool:
        """The volume child's own legibility guard, never the card's."""
        return self.style.card_style.media_volume_guard

    @Property(QColor, notify=stateChanged)
    def controlsBorderColor(self) -> QColor:
        return QColor(*self.config.controls_border_color)

    @Property(QColor, notify=stateChanged)
    def controlsSeparatorColor(self) -> QColor:
        return QColor(*self.config.controls_separator_color)

    @Property(QColor, notify=stateChanged)
    def controlsIconColor(self) -> QColor:
        return QColor(*self.config.controls_icon_color)

    @Property(bool, notify=stateChanged)
    def appVolumeAvailable(self) -> bool:
        return bool(
            self.config.app_volume_enabled
            and self._snapshot.has_track
            and self._snapshot.app_volume_supported
            and self._snapshot.app_volume_runtime_available
        )

    @Property(float, notify=stateChanged)
    def appVolumeLevel(self) -> float:
        return self._snapshot.app_volume_level

    @Property(QColor, notify=stateChanged)
    def appVolumeTrackColor(self) -> QColor:
        return QColor(*self.config.app_volume_track_color)

    @Property(QColor, notify=stateChanged)
    def appVolumeBorderColor(self) -> QColor:
        return QColor(*self.config.app_volume_border_color)

    @Property(float, notify=stateChanged)
    def appVolumeBorderWidth(self) -> float:
        """Shared track/fill outline width in logical pixels (current authored default: 2.5)."""
        return float(self.config.app_volume_border_width_px)

    @Property(QColor, notify=stateChanged)
    def appVolumeFillColor(self) -> QColor:
        # The persisted RGBA swatch is presentation truth.  Do not hide a
        # special-case alpha transform here; future Widget Themes need the same
        # role to round-trip exactly through Settings.
        return QColor(*self.config.app_volume_fill_color)

    @Property(bool, notify=stateChanged)
    def systemMuteAvailable(self) -> bool:
        return bool(
            self.config.system_mute_enabled
            and self._snapshot.has_track
            and self._snapshot.system_mute_runtime_available
        )

    @Property(bool, notify=stateChanged)
    def systemMuted(self) -> bool:
        return self._snapshot.system_muted

    @Property(bool, notify=stateChanged)
    def controlsBandAvailable(self) -> bool:
        return self.controlsAvailable or self.systemMuteAvailable

    @Property(QColor, notify=stateChanged)
    def systemMuteBackgroundColor(self) -> QColor:
        return QColor(*self.config.system_mute_background_color)

    @Property(QColor, notify=stateChanged)
    def systemMuteBorderColor(self) -> QColor:
        return QColor(*self.config.system_mute_border_color)

    @Property(QColor, notify=stateChanged)
    def systemMuteInnerBorderColor(self) -> QColor:
        return QColor(*self.config.system_mute_inner_border_color)

    @Property(QColor, notify=stateChanged)
    def systemMuteIconColor(self) -> QColor:
        if self._snapshot.system_muted:
            return QColor(*self.config.system_mute_muted_icon_color)
        return QColor(*self.config.system_mute_icon_color)

    @Property(str, notify=stateChanged)
    def fontFamily(self) -> str:
        return self.config.font_family

    @Property(float, notify=stateChanged)
    def fontSize(self) -> float:
        return float(self.config.font_size)

    @Property(QColor, notify=stateChanged)
    def textColor(self) -> QColor:
        return QColor(*self.config.text_color)

    @Property(float, notify=stateChanged)
    def artworkSize(self) -> float:
        return float(self.config.artwork_size)

    @Property(bool, notify=stateChanged)
    def contentExtentActive(self) -> bool:
        return self._content_extent is not None

    @Property(float, notify=stateChanged)
    def contentExtentWidth(self) -> float:
        return float(self._content_extent[0]) if self._content_extent is not None else 0.0

    @Property(float, notify=stateChanged)
    def contentExtentHeight(self) -> float:
        return float(self._content_extent[1]) if self._content_extent is not None else 0.0

    @Property(bool, notify=stateChanged)
    def roundedArtwork(self) -> bool:
        return self.config.rounded_artwork_border

    @Property(float, notify=customGeometryChanged)
    def customArtworkWidthScale(self) -> float:
        return float(self._custom_geometry_for("artwork").width_scale)

    @Property(float, notify=customGeometryChanged)
    def customArtworkHeightScale(self) -> float:
        return float(self._custom_geometry_for("artwork").height_scale)

    @Property(float, notify=customGeometryChanged)
    def customArtworkXOffset(self) -> float:
        return float(self._custom_geometry_for("artwork").x_offset)

    @Property(float, notify=customGeometryChanged)
    def customArtworkYOffset(self) -> float:
        return float(self._custom_geometry_for("artwork").y_offset)

    @Property(float, notify=customGeometryChanged)
    def customSeekWidthScale(self) -> float:
        return float(self._custom_geometry_for("seek_bar").width_scale)

    @Property(float, notify=customGeometryChanged)
    def customSeekHeightScale(self) -> float:
        return float(self._custom_geometry_for("seek_bar").height_scale)

    @Property(float, notify=customGeometryChanged)
    def customSeekXOffset(self) -> float:
        return float(self._custom_geometry_for("seek_bar").x_offset)

    @Property(float, notify=customGeometryChanged)
    def customSeekYOffset(self) -> float:
        return float(self._custom_geometry_for("seek_bar").y_offset)

    @Property(float, notify=customGeometryChanged)
    def customVolumeWidthScale(self) -> float:
        return float(self._custom_geometry_for("volume_bar").width_scale)

    @Property(float, notify=customGeometryChanged)
    def customVolumeHeightScale(self) -> float:
        return float(self._custom_geometry_for("volume_bar").height_scale)

    @Property(float, notify=customGeometryChanged)
    def customVolumeXOffset(self) -> float:
        return float(self._custom_geometry_for("volume_bar").x_offset)

    @Property(float, notify=customGeometryChanged)
    def customVolumeYOffset(self) -> float:
        return float(self._custom_geometry_for("volume_bar").y_offset)

    @Property(float, notify=customGeometryChanged)
    def customTransportWidthScale(self) -> float:
        return float(self._custom_geometry_for("transport_controls").width_scale)

    @Property(float, notify=customGeometryChanged)
    def customTransportHeightScale(self) -> float:
        return float(self._custom_geometry_for("transport_controls").height_scale)

    @Property(float, notify=customGeometryChanged)
    def customTransportXOffset(self) -> float:
        return float(self._custom_geometry_for("transport_controls").x_offset)

    @Property(float, notify=customGeometryChanged)
    def customTransportYOffset(self) -> float:
        return float(self._custom_geometry_for("transport_controls").y_offset)

    @Property(QColor, notify=stateChanged)
    def artworkBorderColor(self) -> QColor:
        return QColor(self.style.card_style.border_color)

    @Property(float, notify=stateChanged)
    def artworkBorderWidth(self) -> float:
        border = self.style.card_style
        if border.border_width <= 0.0 or border.border_color.alpha() <= 0:
            return 0.0
        return 3.25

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
        border = self.style.card_style
        if border.border_width <= 0.0 or border.border_color.alpha() <= 0:
            return 0.0
        # Shared branded-header language: a lighter inner frame than the outer card,
        # matching Gmail's projection without hard-coded translucent white.
        return max(1.0, border.border_width - 3.0)

    @Property(bool, notify=stateChanged)
    def showHeaderFrame(self) -> bool:
        return self.config.show_header_frame

    @Property(bool, notify=stateChanged)
    def showAlbum(self) -> bool:
        if not self.config.show_album:
            return False
        # Vertical direct-resize sheds lower-priority metadata before the sane
        # Media floor.  Authored/uniform-only layouts preserve Settings exactly.
        return self._content_extent is None or self._content_extent[1] >= 255

    @Property(bool, notify=stateChanged)
    def showPlaybackState(self) -> bool:
        if not self.config.show_playback_state:
            return False
        return self._content_extent is None or self._content_extent[1] >= 225

    @Property(bool, notify=stateChanged)
    def controlsAvailable(self) -> bool:
        # Presentation presence is not a playback capability. During provider
        # handovers a track can retain its title/artwork while all three action
        # flags are briefly unavailable; removing this band also reflows the
        # seek/artwork rails and can strand a compact CUSTOM edit. The individual
        # controls remain disabled by their existing capability gates.
        return self.config.show_controls and self._snapshot.has_track

    @Property(bool, notify=stateChanged)
    def progressAvailable(self) -> bool:
        # Reserve the seek band for a track even while the duration is unknown.
        # The fraction is already zero in that state; canSeek gates interaction.
        return self.config.playback_progress_enabled and self._snapshot.has_track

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

    @Property(bool, notify=stateChanged)
    def surfaceShadowEnabled(self) -> bool:
        return self.style.surface_shadow_enabled

    @Property(QColor, notify=stateChanged)
    def surfaceShadowColor(self) -> QColor:
        return QColor(self.style.surface_shadow_color)

    @Property(float, notify=stateChanged)
    def surfaceShadowBlur(self) -> float:
        return self.style.surface_shadow_blur

    @Property(float, notify=stateChanged)
    def surfaceShadowOffsetX(self) -> float:
        return self.style.surface_shadow_offset_x

    @Property(float, notify=stateChanged)
    def surfaceShadowOffsetY(self) -> float:
        return self.style.surface_shadow_offset_y

    @Property(str, notify=stateChanged)
    def transportBarLook(self) -> str:
        """The Media card's transport bar look (the properties MediaPresentation.qml binds on its bar) as one JSON
        object of plain values, for the one bar's second drawing: the Expanded Visualizer's Now Playing Media Controls.
        A string, never QColor or a map: either read through a QML ``var`` stays a value-type reference connected to
        this model's notify signal until the JS heap is collected, so an unloaded overlay would leave connections
        behind on the one Media model."""

        def name(color) -> str:
            return QColor(color).name(QColor.NameFormat.HexArgb)

        return json.dumps({
            "surfaceColor": name(self.controlsSurfaceColor),
            "materialFillColor": name(self.appVolumeTrackColor),
            "materialMode": self.controlsSurfaceMaterial,
            # The fullscreen copy follows Media's resolved material, not a
            # possibly different per-Visualizer card material override.
            "sourceMaterial": str(self.style.card_style.surface_material),
            "sourceOpacityAdjust": float(self.style.card_style.surface_opacity_adjust),
            "childOpacityAdjust": self.controlsSurfaceOpacityAdjust,
            "sourceTextColor": name(self.style.card_style.surface_text_color),
            "borderColor": name(self.controlsBorderColor),
            "separatorColor": name(self.controlsSeparatorColor),
            "iconColor": name(self.controlsIconColor),
            "shadowEnabled": bool(self.surfaceShadowEnabled),
            "shadowColor": name(self.surfaceShadowColor),
            "shadowBlur": float(self.surfaceShadowBlur),
            "shadowOffsetX": float(self.surfaceShadowOffsetX),
            "shadowOffsetY": float(self.surfaceShadowOffsetY),
            "fontSize": float(self.fontSize),
        }, sort_keys=True)

    @Property(str, notify=stateChanged)
    def seekBarLook(self) -> str:
        """The Media card's seek bar look (the progress traits MediaPresentation.qml binds on its MediaSeekBar) as one
        JSON object of plain values, for the one seek bar's second drawing: the Expanded Visualizer's Now Playing seek
        bar. A string for the reason ``transportBarLook`` gives. ``height`` is the Settings-authored seek height."""

        def name(color) -> str:
            return QColor(color).name(QColor.NameFormat.HexArgb)

        return json.dumps({
            "trackColor": name(self.progressTrackColor),
            "fillColor": name(self.progressFillColor),
            "shadowEnabled": bool(self.progressShadowEnabled),
            "shadowColor": name(self.progressShadowColor),
            "glowEnabled": bool(self.progressGlowEnabled),
            "glowColor": name(self.progressGlowColor),
            "height": float(self.progressHeight),
        }, sort_keys=True)

    @Property(str, notify=stateChanged)
    def artworkLook(self) -> str:
        """The Media card's artwork frame look (its border colour and stroke, the Rounded Artwork option) as one JSON
        object of plain values, for the artwork's second drawing: the Expanded Visualizer's Now Playing artwork (plan
        1B.7d). A string for the reason ``transportBarLook`` gives."""

        return json.dumps({
            "borderColor": QColor(self.artworkBorderColor).name(QColor.NameFormat.HexArgb),
            "borderWidth": float(self.artworkBorderWidth),
            "rounded": bool(self.roundedArtwork),
        }, sort_keys=True)


class RetainedMediaPresentation:
    def __init__(
        self,
        *,
        host: OrdinaryWidgetPresentationHost,
        model: MediaPresentationModel,
        geometry: OverlayWidgetGeometry,
        fade_opacity: float = 1.0,
    ) -> None:
        self._model = model
        self._retained: RetainedOverlayWidget = host.create_family_widget(
            "media",
            initial_properties={"mediaModel": model},
            object_name=model.config.widget_id,
            model_identity=model.config.widget_id,
            geometry=geometry,
            fade_opacity=fade_opacity,
            card_style=model.style.card_style,
        )
        self._retained.add_retirement_callback(model.retire)
        self._retained.set_custom_layout_size_payload_handler(
            self._apply_custom_layout_size_payload
        )
        host.set_widget_input_state_handler(self._retained, self.apply_input_state)
        refresh = getattr(self._retained.item, "refreshRequested", None)
        if refresh is not None and hasattr(refresh, "connect"):
            refresh.connect(model.request_refresh)
        for signal_name, key in (
            ("playPauseRequested", "play"),
            ("previousRequested", "previous"),
            ("nextRequested", "next"),
        ):
            signal = getattr(self._retained.item, signal_name, None)
            if signal is not None and hasattr(signal, "connect"):
                signal.connect(
                    lambda _key=key: self._handle_transport_requested(_key)
                )
        volume = getattr(self._retained.item, "appVolumeLevelRequested", None)
        if volume is not None and hasattr(volume, "connect"):
            volume.connect(self._handle_app_volume_requested)
        volume_step = getattr(self._retained.item, "appVolumeStepRequested", None)
        if volume_step is not None and hasattr(volume_step, "connect"):
            volume_step.connect(self._handle_app_volume_step_requested)
        mute = getattr(self._retained.item, "systemMuteToggleRequested", None)
        if mute is not None and hasattr(mute, "connect"):
            mute.connect(self._handle_system_mute_requested)
        seek = getattr(self._retained.item, "seekFractionRequested", None)
        if seek is not None and hasattr(seek, "connect"):
            seek.connect(self._handle_seek_requested)

    @property
    def item(self):
        return self._retained.item

    @property
    def model(self) -> MediaPresentationModel:
        return self._model

    def activate(self, thread_manager: Any) -> None:
        self._model.activate(thread_manager)

    def set_geometry(self, geometry: OverlayWidgetGeometry) -> None:
        self._retained.set_geometry(geometry)

    def _apply_custom_layout_size_payload(
        self,
        payload: Mapping[str, object],
    ) -> None:
        # Media keeps H9's one uniform retained transform for corner/wheel
        # resize, while side handles may additionally carry one CUSTOM-only
        # logical content box. Admitted child geometry is nested in the same
        # size_payload authority; stale pre-H9 per-value font/artwork payloads
        # remain ignored rather than becoming a second Settings owner.
        extent = payload.get("content_extent") if isinstance(payload, Mapping) else None
        if isinstance(extent, (tuple, list)) and len(extent) == 2:
            self._model.set_content_extent(extent[0], extent[1])
        else:
            self._model.clear_content_extent()
        child_geometry = payload.get("child_geometry") if isinstance(payload, Mapping) else None
        self._model.set_custom_child_geometry(child_geometry)

    def set_fade_opacity(self, opacity: float) -> None:
        self._retained.set_fade_opacity(opacity)

    def set_interaction_enabled(self, enabled: bool) -> bool:
        return self._model.set_interaction_enabled(enabled)

    def apply_input_state(self, input_state: object) -> bool:
        """Resolve primitive display input facts into pointer-action admission."""

        if isinstance(input_state, Mapping):
            value = input_state.get
        else:
            def value(name: str, default: object) -> object:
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

    def apply_config(
        self,
        config: MediaPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> None:
        self._model.apply_config(config)
        style = MediaPresentationStyle.project(
            config, shadow_values, border_width=border_width
        )
        self._model.apply_style(style)
        self._retained.set_card_style(style.card_style)

    def _handle_transport_requested(self, key: str) -> bool:
        if not self._model.interactionEnabled:
            return False
        return self._model.request_transport(key)

    def _handle_app_volume_requested(self, level: float) -> bool:
        if not self._model.interactionEnabled:
            return False
        return self._model.request_app_volume(level)

    def _handle_app_volume_step_requested(self, direction: int) -> bool:
        if not self._model.interactionEnabled:
            return False
        return self._model.request_app_volume_step(int(direction))

    def _handle_seek_requested(self, fraction: float) -> bool:
        if not self._model.interactionEnabled:
            return False
        return self._model.request_seek(fraction)

    def request_app_volume_step(self, direction: int) -> bool:
        """Route an already-admitted keyboard app-volume step."""

        return self._model.request_app_volume_step(direction)

    def request_transport(self, key: str) -> bool:
        """Route an already-admitted keyboard transport action."""

        return self._model.request_transport(key)

    def request_seek(self, fraction: float) -> bool:
        """Route an already-admitted seek (the Expanded Visualizer's Now Playing seek bar, plan 1B.7g) to the card's
        own seek owner, as ``request_transport`` routes its Media Controls."""

        return self._model.request_seek(fraction)

    def request_system_mute_toggle(self) -> bool:
        """Route an already-admitted keyboard system-mute action."""

        return self._model.request_system_mute_toggle()

    def _handle_system_mute_requested(self) -> bool:
        if not self._model.interactionEnabled:
            return False
        return self._model.request_system_mute_toggle()

    def request_system_volume_step(self, delta: float) -> float | None:
        """Route an already-admitted global-volume step."""

        return self._model.request_system_volume_step(delta)

    def has_live_system_mute_runtime(self) -> bool:
        return self._model.has_live_system_mute_runtime()

    def request_system_mute_refresh(
        self, *, force: bool = False, source: str = "refresh"
    ) -> bool:
        return self._model.request_system_mute_refresh(force=force, source=source)

    def retire(self) -> bool:
        return self._retained.retire()


__all__ = [
    "MediaPresentationConfig",
    "MediaPresentationModel",
    "MediaPresentationSnapshot",
    "MediaPresentationStyle",
    "RetainedMediaPresentation",
]
