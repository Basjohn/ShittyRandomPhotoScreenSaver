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


#: How much light a raised control's fill has at its upper left corner and how much shade at its lower right one, by the
#: theme's material. Its fill is dense and carries words, so this lies in the fill itself: no second thing is drawn.
RAISED = {"glass": (.15, .26), "acrylic": (.12, .22), "frosted": (.10, .16), "mica": (.08, .18), "smoked": (.09, .26),
          "off": (0.0, 0.0)}


def raised_stops(mode: str, fill: Rgba) -> tuple[tuple[float, Rgba], ...]:
    """``fill`` as a control raised in ``mode``'s material has it from its upper left corner (0) to its lower right (1).
    A pale fill has no light to gain and needs less shade to show it."""
    sheen, shade = RAISED.get(mode, RAISED["off"])
    pale = (.2126 * fill.r + .7152 * fill.g + .0722 * fill.b) / 255
    shade *= 1 - .7 * pale

    def lit(place: float) -> Rgba:
        light, dark = sheen * max(0.0, 1 - place / .5), shade * max(0.0, (place - .2) / .8)
        cover = 1 - (1 - fill.a / 255) * (1 - light) * (1 - dark)
        if cover == 0.0:
            return fill
        parts = (fill.a / 255 * (1 - light) * (1 - dark), light * (1 - dark))
        return Rgba(*(round((channel * parts[0] + 255 * parts[1]) / cover) for channel in fill.as_tuple()[:3]), round(255 * cover))

    return tuple((place, lit(place)) for place in (0.0, .25, .5, 1.0)) if sheen or shade else ((0.0, fill),)


def render_qss_raised(mode: str, fill: Rgba) -> str:
    """The same for a style sheet's ``background-color``."""
    stops = raised_stops(mode, fill)
    if len(stops) == 1:
        return render_qss_rgba255(fill)
    return ("qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            + ", ".join(f"stop:{place:g} {render_qss_rgba255(color)}" for place, color in stops) + ")")


__all__ = ["RAISED", "raised_stops", "render_qss_color", "render_qss_raised", "render_qss_rgba255"]
