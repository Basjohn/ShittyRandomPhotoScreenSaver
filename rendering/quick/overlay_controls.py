"""The overlay control glyphs (``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decisions 6, 7 and 11): borderless
text glyphs in the display's top-right corner, revealed by hovering the corner.

One owner resolves what a display draws:

- the glyph set, which is the product's (selective drawing, operator 14 Dec): the screensaver and the Dashboard both
  draw Pause, Settings and Exit. The scene draws the list it is given, so SMP can give its own. Minimize is parked,
  built but drawn by no product (``Docs/Future_Work/Minimize_Options.md``): the hide to the tray it was built on
  drops the display windows' scene graph, and the operator chooses among the options there once SMP needs it;
- the look: the active Widget Theme's ``overlay.control.glyph`` colour (optional, so a theme that omits it keeps
  white) at its ``overlay.control.opacity`` (decision 6: 0.6 unless the theme says otherwise), and the lane's size
  (30 px on a 2160-pixel-high display, scaled with the display's height; a constant, since nothing edits it). The
  glyphs are vectors, since Jost has no pause, play or cog glyph.

Qt-free.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: The glyph ids, in drawing order from the left; the scene maps each to its character and tooltip.
MINIMIZE = "minimize"
PAUSE = "pause"
SETTINGS = "settings"
EXIT = "exit"

SCREENSAVER_CONTROLS: tuple[str, ...] = (PAUSE, SETTINGS, EXIT)
#: The Dashboard drew Minimize first, as (MINIMIZE, PAUSE, SETTINGS, EXIT); parked (operator, 14 Dec: deferred until
#: SMP needs it), so it draws the screensaver's set and no click reaches Minimize's route.
DASHBOARD_CONTROLS: tuple[str, ...] = SCREENSAVER_CONTROLS
#: Built, kept and drawn by no product until its architecture is chosen (``Docs/Future_Work/Minimize_Options.md``).
PARKED_CONTROLS: tuple[str, ...] = (MINIMIZE,)

#: Each glyph's tooltip, upper case like the hover edit glyphs'; the Pause glyph reads RESUME while a click resumes
#: (the scene's own choice). Decision 14 renames PAUSE to "PAUSE DISPLAY" once SMP ships beside the saver; nothing
#: gates on SMP yet.
CONTROL_TIPS: dict[str, str] = {MINIMIZE: "MINIMIZE", PAUSE: "PAUSE", SETTINGS: "SETTINGS", EXIT: "EXIT"}

GLYPH_ROLE = "overlay.control.glyph"
GLYPH_OPACITY_ROLE = "overlay.control.opacity"
GLYPH_PX_AT_REFERENCE = 30
REFERENCE_HEIGHT_PX = 2160
_DEFAULT_COLOR = (255, 255, 255, 255)


@dataclass(frozen=True, slots=True)
class OverlayControlsLook:
    color: tuple[int, int, int, int]
    opacity: float


def controls_for_role(role: Any) -> tuple[str, ...]:
    """The glyph set a display window draws for its policy role (``rendering.quick.state.QuickWindowRole``)."""
    value = str(getattr(role, "value", role) or "")
    return DASHBOARD_CONTROLS if value.startswith("dashboard") else SCREENSAVER_CONTROLS


def glyph_px_for_height(device_height_px: float) -> int:
    """The glyph's size in device pixels: 30 on a 2160-pixel-high display, in proportion elsewhere (the rule the QML
    binding evaluates on the display's height)."""
    return max(1, round(GLYPH_PX_AT_REFERENCE * float(device_height_px) / REFERENCE_HEIGHT_PX))


def resolve_overlay_controls_look(*, theme: Any = None) -> OverlayControlsLook:
    """The glyphs' look from the active Widget Theme (None: the defaults)."""
    from ui.appearance_roles import DEFAULT_WIDGET_VALUES

    color = _DEFAULT_COLOR
    if theme is not None:
        try:
            from ui.settings_theme_spec import Rgba
            from ui.widget_visual_roles import resolve_widget_visual_color

            resolved = resolve_widget_visual_color(theme, GLYPH_ROLE, fallback=Rgba(*_DEFAULT_COLOR))
            color = tuple(int(part) for part in resolved.color.as_tuple())
        except Exception:
            color = _DEFAULT_COLOR
    values = getattr(theme, "values", DEFAULT_WIDGET_VALUES)
    return OverlayControlsLook(color=color, opacity=values[GLYPH_OPACITY_ROLE])


__all__ = ["CONTROL_TIPS", "DASHBOARD_CONTROLS", "EXIT", "GLYPH_OPACITY_ROLE", "GLYPH_PX_AT_REFERENCE", "GLYPH_ROLE",
           "MINIMIZE", "OverlayControlsLook", "PAUSE", "REFERENCE_HEIGHT_PX", "SCREENSAVER_CONTROLS", "SETTINGS",
           "controls_for_role", "glyph_px_for_height", "resolve_overlay_controls_look"]
