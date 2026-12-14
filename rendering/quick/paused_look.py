"""The PAUSED indicator's look (Current_Plan 13.6; ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decisions 5
and 10): a centred label, white at 80 %, inside one rounded white border at 80 %, over the 0.45 dim.

One owner resolves the look from three sources, in this order (the Widget Theme rule ``rendering/quick/widgets/
theme_projection``: a stored value that differs from the canonical default is the user's own):

1. the user's value (``accessibility.pause.*``, the Accessibility tab's PAUSE section), when it differs from the
   default;
2. the active Widget Theme's role (``overlay.paused.text``, ``overlay.paused.border``; optional, so a theme that does
   not define them leaves the default);
3. the canonical default (``core/settings/default_settings.py``).

The border thickness is resolution-scaled by default: ``clamp(round(height / 180), 6, 12)`` device pixels (6 at 1080, 8
at 1440, 12 at 2160), the one rule the QML binding evaluates on the display's height (``DisplayScene.qml``,
``pausedBorderWidthPx``); ``thickness_for_height`` is that rule for tests and tools.

Float (decision 15) rides with the look: its switch, speed (1-10) and Motion Trail (0-10, 0 draws none) are plain
values the scene's one native tick reads. Qt-free.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from core.settings.default_contract import require_canonical_default

#: The scaled thickness rule: one device pixel row per 180 device pixels of display height, within these bounds.
THICKNESS_DIVISOR = 180
THICKNESS_MIN_PX = 6
THICKNESS_MAX_PX = 12
#: The text size's reference height: ``font_size`` is device pixels at this display height and scales with it.
FONT_REFERENCE_HEIGHT = 1080
#: Float Speed runs 1 to 10 and Motion Trail 0 to 10, 0 for no trail (decision 15).
FLOAT_STEP_MIN = 1
FLOAT_STEP_MAX = 10
FLOAT_TRAIL_MIN = 0

_PREFIX = "accessibility.pause."
_TEXT_ROLE = "overlay.paused.text"
_BORDER_ROLE = "overlay.paused.border"


def thickness_for_height(device_height_px: float) -> int:
    """The scaled border thickness in device pixels for a display ``device_height_px`` tall."""
    return max(THICKNESS_MIN_PX, min(THICKNESS_MAX_PX, int(round(float(device_height_px) / THICKNESS_DIVISOR))))


@dataclass(frozen=True)
class PausedLook:
    """What the PAUSED overlay draws; the scene controller hands it to ``DisplayScene.qml`` as properties."""

    text_color: tuple[int, int, int, int]
    text_opacity: float
    font_family: str
    font_size: int
    border_enabled: bool
    border_scale_with_resolution: bool
    border_thickness: int
    border_color: tuple[int, int, int, int]
    border_opacity: float
    border_radius: float          # percent of the label box's shorter side (0-50)
    dim_opacity: float            # the Paused Dim behind PAUSED, 0-0.9
    resume_glow: float            # the pause glow's strength 0-1 (0 when the glow is off)
    float_enabled: bool = False   # PAUSED drifts edge to edge while it shows (decision 15)
    float_speed: int = 3          # 1-10: the average speed on each axis is speed * 0.3 % of the height a second
    float_trail: int = 3          # 0-10 fading, blurred copies behind PAUSED while it floats (0: none)
    move_enabled: bool = False    # Move Every 10 Minutes (decision 16); the display manager's moves read it here


def _canonical(name: str) -> Any:
    return require_canonical_default(_PREFIX + name)


def _rgba(value: Any, fallback: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    try:
        parts = tuple(max(0, min(255, int(part))) for part in value)
    except (TypeError, ValueError):
        return fallback
    return parts if len(parts) == 4 else fallback


def _int(value: Any, fallback: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return int(fallback)


def _themed(theme: Any, role: str, stored: tuple[int, int, int, int], default: tuple[int, int, int, int]):
    """The user's colour when it differs from the default, else the theme's role, else the default."""
    if theme is None or stored != default:
        return stored
    try:
        from ui.settings_theme_spec import Rgba
        from ui.widget_visual_roles import resolve_widget_visual_color

        resolved = resolve_widget_visual_color(theme, role, fallback=Rgba(*default))
        return tuple(int(part) for part in resolved.color.as_tuple())
    except Exception:
        return stored


def resolve_paused_look(get: Callable[[str], Any], *, theme: Any = None) -> PausedLook:
    """Resolve the look from the store (``get(key)``: ``SettingsManager.get``) and the active Widget Theme."""
    default_text = _rgba(_canonical("text_color"), (255, 255, 255, 255))
    default_border = _rgba(_canonical("border_color"), (255, 255, 255, 255))
    text = _themed(theme, _TEXT_ROLE, _rgba(get(_PREFIX + "text_color"), default_text), default_text)
    border = _themed(theme, _BORDER_ROLE, _rgba(get(_PREFIX + "border_color"), default_border), default_border)

    def stored(name: str) -> Any:
        value = get(_PREFIX + name)
        return _canonical(name) if value is None else value

    family = str(stored("font_family") or _canonical("font_family"))
    return PausedLook(
        text_color=text,
        text_opacity=_int(stored("text_opacity"), _canonical("text_opacity"), 0, 100) / 100.0,
        font_family=family,
        font_size=_int(stored("font_size"), _canonical("font_size"), 12, 400),
        border_enabled=bool(stored("border_enabled")),
        border_scale_with_resolution=bool(stored("border_scale_with_resolution")),
        border_thickness=_int(stored("border_thickness"), _canonical("border_thickness"), 1, 48),
        border_color=border,
        border_opacity=_int(stored("border_opacity"), _canonical("border_opacity"), 0, 100) / 100.0,
        border_radius=float(_int(stored("border_radius"), _canonical("border_radius"), 0, 50)),
        dim_opacity=_int(stored("dim_opacity"), _canonical("dim_opacity"), 0, 90) / 100.0,
        resume_glow=(_int(stored("resume_glow_strength"), _canonical("resume_glow_strength"), 0, 100) / 100.0
                     if bool(stored("resume_glow_enabled")) else 0.0),
        float_enabled=bool(stored("float_enabled")),
        float_speed=_int(stored("float_speed"), _canonical("float_speed"), FLOAT_STEP_MIN, FLOAT_STEP_MAX),
        float_trail=_int(stored("float_trail"), _canonical("float_trail"), FLOAT_TRAIL_MIN, FLOAT_STEP_MAX),
        move_enabled=bool(stored("move_enabled")),
    )


__all__ = ["FLOAT_STEP_MAX", "FLOAT_STEP_MIN", "FLOAT_TRAIL_MIN", "FONT_REFERENCE_HEIGHT", "PausedLook", "THICKNESS_DIVISOR",
           "THICKNESS_MAX_PX", "THICKNESS_MIN_PX", "resolve_paused_look", "thickness_for_height"]
