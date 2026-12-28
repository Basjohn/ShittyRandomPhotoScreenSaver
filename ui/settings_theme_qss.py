"""QSS colour serialization for semantic Settings themes.

Qt style-sheet colour properties accept alpha-capable QColor syntax. Keep the
historical compact ``#RRGGBB`` spelling for fully opaque values, but never make
opacity a semantic restriction: translucent values render as integer-alpha
``rgba(r, g, b, a)``.
"""

from __future__ import annotations

from ui.settings_theme_spec import Rgba


def render_qss_rgba255(value: Rgba) -> str:
    """Render one RGBA value using Qt's integer-alpha QSS syntax."""

    return f"rgba({value.r}, {value.g}, {value.b}, {value.a})"


def render_qss_color(value: Rgba) -> str:
    """Render one semantic colour without imposing an opacity constraint."""

    if value.a == 255:
        return f"#{value.r:02x}{value.g:02x}{value.b:02x}"
    return render_qss_rgba255(value)


#: How much deeper a raised control's fill is at its foot, by the theme's material. Its fill is dense and carries words, so
#: this lies in the fill itself: nothing more is drawn. It has no light on it: a highlight on something this small reads as
#: gloss and looks cheap (operator, 28 Dec).
RAISED = {"glass": .26, "acrylic": .22, "frosted": .16, "mica": .20, "smoked": .26, "off": 0.0}


def raised_stops(mode: str, fill: Rgba) -> tuple[tuple[float, Rgba], ...]:
    """``fill`` as a control raised in ``mode``'s material has it from its top (0) to its foot (1): itself as far as its
    words go, then deeper. A pale fill shows it with less, and its dark words must not lose by it."""
    depth = RAISED.get(mode, 0.0)
    if not depth:
        return ((0.0, fill),)
    pale = (.2126 * fill.r + .7152 * fill.g + .0722 * fill.b) / 255
    share = depth * (1 - .8 * pale)
    cover = 1 - (1 - fill.a / 255) * (1 - share)
    foot = Rgba(*(round(channel * fill.a / 255 * (1 - share) / cover) for channel in fill.as_tuple()[:3]), round(255 * cover))
    return ((0.0, fill), (.7 if pale > .5 else .5, fill), (1.0, foot))


def render_qss_raised(mode: str, fill: Rgba) -> str:
    """The same for a style sheet's ``background-color``."""
    stops = raised_stops(mode, fill)
    if len(stops) == 1:
        return render_qss_rgba255(fill)
    return ("qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            + ", ".join(f"stop:{place:g} {render_qss_rgba255(color)}" for place, color in stops) + ")")


__all__ = ["RAISED", "raised_stops", "render_qss_color", "render_qss_raised", "render_qss_rgba255"]
