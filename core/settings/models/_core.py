"""The interaction settings and the cards' shadows, read from the store."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from core.settings.default_contract import require_canonical_default

if TYPE_CHECKING:
    from core.settings.settings_manager import SettingsManager


def _coerce_widget_glow_color(value: Any) -> Optional[List[int]]:
    """Validate an authored colour while preserving ``None`` as Use Theme."""

    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("widget glow colour requires four RGBA channels or None")
    try:
        channels = [int(channel) for channel in value]
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("widget glow colour requires numeric RGBA channels") from exc
    if any(channel < 0 or channel > 255 for channel in channels):
        raise ValueError("widget glow colour channels must be in [0, 255]")
    return channels

def _coerce_widget_glow_intensity(value: Any) -> int:
    """Clamp persisted percentage; corrupt state returns to canonical authority."""

    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError, OverflowError):
        return int(require_canonical_default("input.widget_glow_intensity"))


def _coerce_widget_glow_distance(value: Any) -> int:
    """Clamp authored halo distance; corrupt state returns to canonical authority."""

    try:
        return max(6, min(48, int(value)))
    except (TypeError, ValueError, OverflowError):
        return int(require_canonical_default("input.widget_glow_distance"))


@dataclass
class InputSettings:
    """Input settings projected from canonical product defaults."""

    interaction_mode: bool = bool(require_canonical_default("input.interaction_mode"))
    halo_shape: str = str(require_canonical_default("input.halo_shape"))
    widget_glow_on_hover: bool = bool(require_canonical_default("input.widget_glow_on_hover"))
    widget_glow_on_click: bool = bool(require_canonical_default("input.widget_glow_on_click"))
    widget_glow_intensity: int = int(require_canonical_default("input.widget_glow_intensity"))
    widget_glow_distance: int = int(require_canonical_default("input.widget_glow_distance"))
    widget_glow_color: Optional[List[int]] = field(
        default_factory=lambda: require_canonical_default("input.widget_glow_color")
    )
    widget_glow_jedi_mode: bool = bool(require_canonical_default("input.widget_glow_jedi_mode"))
    always_show_glyphs: bool = bool(require_canonical_default("input.always_show_glyphs"))
    show_3d_control_hints: bool = bool(require_canonical_default("input.show_3d_control_hints"))

    @classmethod
    def from_settings(cls, settings: "SettingsManager") -> "InputSettings":
        return cls(
            interaction_mode=settings.get_bool("input.interaction_mode"),
            halo_shape=str(settings.get("input.halo_shape")).lower(),
            widget_glow_on_hover=settings.get_bool("input.widget_glow_on_hover"),
            widget_glow_on_click=settings.get_bool("input.widget_glow_on_click"),
            widget_glow_intensity=_coerce_widget_glow_intensity(settings.get("input.widget_glow_intensity")),
            widget_glow_distance=_coerce_widget_glow_distance(settings.get("input.widget_glow_distance")),
            widget_glow_color=_coerce_widget_glow_color(settings.get("input.widget_glow_color")),
            widget_glow_jedi_mode=settings.get_bool("input.widget_glow_jedi_mode"),
            always_show_glyphs=settings.get_bool("input.always_show_glyphs"),
            show_3d_control_hints=settings.get_bool("input.show_3d_control_hints"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "input.interaction_mode": self.interaction_mode,
            "input.halo_shape": self.halo_shape,
            "input.widget_glow_on_hover": self.widget_glow_on_hover,
            "input.widget_glow_on_click": self.widget_glow_on_click,
            "input.widget_glow_intensity": self.widget_glow_intensity,
            "input.widget_glow_distance": self.widget_glow_distance,
            "input.widget_glow_color": None if self.widget_glow_color is None else list(self.widget_glow_color),
            "input.widget_glow_jedi_mode": self.widget_glow_jedi_mode,
            "input.always_show_glyphs": self.always_show_glyphs,
            "input.show_3d_control_hints": self.show_3d_control_hints,
        }


@dataclass
class ShadowSettings:
    """Widget shadow settings projected from canonical Widget defaults."""

    enabled: bool = bool(require_canonical_default("widgets.shadows.enabled"))
    text_enabled: bool = bool(require_canonical_default("widgets.shadows.text_enabled"))
    soft_text_on_light_themes: bool = bool(require_canonical_default("widgets.shadows.soft_text_on_light_themes"))
    header_enabled: bool = bool(require_canonical_default("widgets.shadows.header_enabled"))
    color: List[int] = field(default_factory=lambda: require_canonical_default("widgets.shadows.color"))
    blur_radius: int = int(require_canonical_default("widgets.shadows.blur_radius"))
    text_opacity: float = float(require_canonical_default("widgets.shadows.text_opacity"))
    frame_opacity: float = float(require_canonical_default("widgets.shadows.frame_opacity"))
    direction: str = str(require_canonical_default("widgets.shadows.direction"))
    frame_extra_offset: int = int(require_canonical_default("widgets.shadows.frame_extra_offset"))
    text_extra_offset: int = int(require_canonical_default("widgets.shadows.text_extra_offset"))

    @classmethod
    def from_settings(cls, settings: "SettingsManager") -> "ShadowSettings":
        """Project persisted shadow state with canonical repair at one boundary."""

        return cls._project(lambda name: settings.get(f"widgets.shadows.{name}"))

    @classmethod
    def from_widgets_map(cls, widgets: Any) -> "ShadowSettings":
        """Project a plain widgets map (a Settings draft) with the same repair."""

        section = widgets.get("shadows") if isinstance(widgets, Mapping) else None
        values = section if isinstance(section, Mapping) else {}
        return cls._project(values.get)

    @classmethod
    def _project(cls, lookup: Any) -> "ShadowSettings":
        def canonical(name: str) -> Any:
            return require_canonical_default(f"widgets.shadows.{name}")

        def read(name: str) -> Any:
            try:
                value = lookup(name)
            except Exception:
                return canonical(name)
            return canonical(name) if value is None else value

        def as_bool(name: str) -> bool:
            raw = read(name)
            default = bool(canonical(name))
            if isinstance(raw, bool):
                return raw
            if isinstance(raw, str):
                normalized = raw.strip().lower()
                if normalized in {"true", "1", "yes", "on"}:
                    return True
                if normalized in {"false", "0", "no", "off"}:
                    return False
                return default
            return bool(raw)

        def as_int(name: str) -> int:
            try:
                return int(read(name))
            except (TypeError, ValueError, OverflowError):
                return int(canonical(name))

        def as_float(name: str) -> float:
            try:
                return float(read(name))
            except (TypeError, ValueError, OverflowError):
                return float(canonical(name))

        raw_color = read("color")
        try:
            color = [int(channel) for channel in raw_color]
        except (TypeError, ValueError, OverflowError):
            color = list(canonical("color"))
        if len(color) != 4 or any(channel < 0 or channel > 255 for channel in color):
            color = list(canonical("color"))

        from core.settings.shadow_direction import ShadowDirection

        raw_direction = str(read("direction") or "").strip().upper()
        try:
            direction = ShadowDirection(raw_direction).value
        except ValueError:
            direction = ShadowDirection(str(canonical("direction")).strip().upper()).value

        return cls(
            enabled=as_bool("enabled"),
            text_enabled=as_bool("text_enabled"),
            soft_text_on_light_themes=as_bool("soft_text_on_light_themes"),
            header_enabled=as_bool("header_enabled"),
            color=color,
            blur_radius=as_int("blur_radius"),
            text_opacity=as_float("text_opacity"),
            frame_opacity=as_float("frame_opacity"),
            direction=direction,
            frame_extra_offset=as_int("frame_extra_offset"),
            text_extra_offset=as_int("text_extra_offset"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "widgets.shadows.enabled": self.enabled,
            "widgets.shadows.text_enabled": self.text_enabled,
            "widgets.shadows.soft_text_on_light_themes": self.soft_text_on_light_themes,
            "widgets.shadows.header_enabled": self.header_enabled,
            "widgets.shadows.color": list(self.color),
            "widgets.shadows.blur_radius": self.blur_radius,
            "widgets.shadows.text_opacity": self.text_opacity,
            "widgets.shadows.frame_opacity": self.frame_opacity,
            "widgets.shadows.direction": self.direction,
            "widgets.shadows.frame_extra_offset": self.frame_extra_offset,
            "widgets.shadows.text_extra_offset": self.text_extra_offset,
        }
