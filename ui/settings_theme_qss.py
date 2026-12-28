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
#: theme's material. Its fill is dense and carries words, so this lies in the fill itself: no second thing is drawn. What
#: would cost the words contrast stays off them, the light under light words and the shade under dark ones: they stand
#: between these two places on the way across.
RAISED = {"glass": (.20, .26), "acrylic": (.16, .22), "frosted": (.13, .16), "mica": (.10, .18), "smoked": (.12, .26),
          "off": (0.0, 0.0)}
WORDS_FROM, WORDS_TO = .3, .7


def raised_stops(mode: str, fill: Rgba) -> tuple[tuple[float, Rgba], ...]:
    """``fill`` as a control raised in ``mode``'s material has it from its upper left corner (0) to its lower right (1).
    A pale fill has no light to gain and needs less shade to show it."""
    sheen, shade = RAISED.get(mode, RAISED["off"])
    if not (sheen or shade):
        return ((0.0, fill),)
    pale = (.2126 * fill.r + .7152 * fill.g + .0722 * fill.b) / 255

    def laid(tone: int, share: float) -> Rgba:
        cover = 1 - (1 - fill.a / 255) * (1 - share)
        return fill if cover == 0.0 else Rgba(*(round((channel * fill.a / 255 * (1 - share) + tone * share) / cover)
                                                for channel in fill.as_tuple()[:3]), round(255 * cover))

    return ((0.0, laid(255, sheen)), (WORDS_FROM, fill), *(((WORDS_TO, fill),) if pale > .5 else ()),
            (1.0, laid(0, shade * (1 - .7 * pale))))


def render_qss_raised(mode: str, fill: Rgba) -> str:
    """The same for a style sheet's ``background-color``."""
    stops = raised_stops(mode, fill)
    if len(stops) == 1:
        return render_qss_rgba255(fill)
    return ("qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            + ", ".join(f"stop:{place:g} {render_qss_rgba255(color)}" for place, color in stops) + ")")


__all__ = ["RAISED", "raised_stops", "render_qss_color", "render_qss_raised", "render_qss_rgba255"]
