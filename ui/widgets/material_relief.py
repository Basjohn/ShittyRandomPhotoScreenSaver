"""What a theme's material lays over a flat fill in the Settings and Studio windows, by the cards' own recipe
(``rendering/quick/qml/MaterialSurface.qml``): light falling across Glass, grain on Acrylic, grain and a haze on Frosted,
smoke on Smoked, and a lit edge. The blurred glass under it is the window's own."""
from __future__ import annotations

from dataclasses import dataclass, fields
from functools import lru_cache

from PySide6.QtCore import QRectF
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QTransform


from ui.settings_theme_qss import raised_stops
from ui.settings_theme_runtime import get_active_settings_theme
from ui.settings_theme_spec import Rgba


@dataclass(frozen=True, slots=True)
class Relief:
    edge: float                 # light along the edge that faces up, shade along the one that faces down
    sheen: float = 0.0          # light falling across from the upper left
    shade: float = 0.0          # and what it leaves dark, toward the lower right
    haze: float = 0.0           # toward white
    smoke: float = 0.0          # toward black
    grain: float = 0.0


#: As strong as a button of 40 by 30 pixels needs to show it.
BUTTON_RELIEF = {
    "glass": Relief(edge=.46, sheen=.24),
    "acrylic": Relief(edge=.24, sheen=.08, grain=.075),
    "frosted": Relief(edge=.30, haze=.12, grain=.065),
    "mica": Relief(edge=.18, sheen=.04),
    "smoked": Relief(edge=.22, sheen=.07, smoke=.16, grain=.035),
    "off": Relief(edge=.12),
}
#: A panel's lies under its fill, which lets a third to a half of it through. So the words lose nothing by it: over a
#: bright desktop only the shade shows and over a dark one only the light, never past the desktop the fill reckons with.
PANEL_RELIEF = {
    "glass": Relief(edge=.80, sheen=.17, shade=.34),
    "acrylic": Relief(edge=.55, sheen=.12, shade=.26, grain=.055),
    "frosted": Relief(edge=.55, sheen=.08, shade=.20, haze=.06, grain=.06),
    "mica": Relief(edge=.40, sheen=.08, shade=.24),
    "smoked": Relief(edge=.45, sheen=.10, shade=.32, grain=.04),
    "off": Relief(edge=0.0),
}


@lru_cache(maxsize=1)
def _grain() -> QImage:
    """One still tile of light and dark specks, a device pixel each."""
    side, tile = 128, QImage(128, 128, QImage.Format.Format_ARGB32)
    for y in range(side):
        for x in range(side):
            speck = (x * 0x9E3779B9 ^ (y * 0x85EBCA6B + 0x27D4EB2F)) & 0xFFFFFFFF
            speck = ((speck ^ speck >> 16) * 0x7FEB352D) & 0xFFFFFFFF
            speck = (((speck ^ speck >> 15) * 0x846CA68B) & 0xFFFFFFFF) >> 24
            tile.setPixelColor(x, y, QColor(255, 255, 255, 2 * speck - 255) if speck > 127
                               else QColor(0, 0, 0, 255 - 2 * speck))
    return tile.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def _light(share: float) -> QColor:
    return QColor(255, 255, 255, round(255 * share))


def _shade(share: float) -> QColor:
    return QColor(0, 0, 0, round(255 * share))


def _light_to_shade(rect: QRectF, relief: Relief) -> QLinearGradient:
    """The sheen and the shade in one fill. On a large panel they end where they would on a card, not at the foot of a
    long page."""
    across = QLinearGradient(rect.left(), rect.top(), rect.left() + min(rect.width(), 900.0),
                             rect.top() + min(rect.height(), 700.0))
    for place in (0.0, .1, .25, .4, .7, 1.0):
        light, dark = relief.sheen * max(0.0, 1 - place / .4), relief.shade * max(0.0, (place - .1) / .9)
        cover = 1 - (1 - light) * (1 - dark)
        tone = 0 if cover == 0 else round(255 * light * (1 - dark) / cover)
        across.setColorAt(place, QColor(tone, tone, tone, round(255 * cover)))
    return across


def lay_relief(painter: QPainter, rect: QRectF, radius: float, relief: Relief, *, line: float, dots: float = 1.0,
               pressed: bool = False) -> None:
    """``relief`` over the rounded ``rect``; ``line``: how wide its lit edge is.
    ``dots``: device pixels to one of the painter's units, so that a grain is one device pixel. Pressed, the light comes
    from below, as from a surface pushed in."""
    body = QPainterPath()
    body.addRoundedRect(rect, radius, radius)
    if relief.smoke:
        painter.fillPath(body, _shade(relief.smoke))
    if relief.haze:
        painter.fillPath(body, _light(relief.haze))
    if relief.shade:
        painter.fillPath(body, _light_to_shade(rect, relief))
    elif relief.sheen:
        across, down = rect.width() * .7, rect.height()
        start, end = (rect.bottom(), rect.bottom() - down) if pressed else (rect.top(), rect.top() + down)
        light = QLinearGradient(rect.left(), start, rect.left() + across, end)
        light.setColorAt(0, _light(relief.sheen))
        light.setColorAt(.75, _light(0))
        painter.fillPath(body, light)
    if relief.grain:
        grain = QBrush(_grain())
        grain.setTransform(QTransform.fromScale(1 / dots, 1 / dots))
        painter.setOpacity(relief.grain)
        painter.fillPath(body, grain)
        painter.setOpacity(1.0)
    if relief.edge:
        top, bottom = (rect.bottom(), rect.top()) if pressed else (rect.top(), rect.bottom())
        lit = QLinearGradient(0, top, 0, bottom)
        lit.setColorAt(0, _light(relief.edge))
        lit.setColorAt(.65, _light(0))
        lit.setColorAt(.6501, _shade(0))
        lit.setColorAt(1, _shade(relief.edge * .55))
        outer, inner = QPainterPath(), QPainterPath()
        for path, step in ((outer, 0.0), (inner, line)):
            path.addRoundedRect(rect.adjusted(step, step, -step, -step), max(0.0, radius - step), max(0.0, radius - step))
        painter.fillPath(outer.subtracted(inner), lit)


def raised_brush(fill: QColor) -> QBrush:
    """The fill of a raised control that paints itself, as the style sheets have it (``render_qss_raised``)."""
    stops = raised_stops(get_active_settings_theme().backdrop.mode, Rgba(*fill.getRgb()))
    if len(stops) == 1:
        return QBrush(fill)
    across = QLinearGradient(0.0, 0.0, 0.0, 1.0)
    across.setCoordinateMode(QLinearGradient.CoordinateMode.ObjectMode)
    for place, color in stops:
        across.setColorAt(place, QColor(*color.as_tuple()))
    return QBrush(across)


_THROUGH_A_FILL = .42           # what a covering panel's fill lets through


def lay_panel_relief(painter: QPainter, frame: QRectF, radius: float, *, border: float = 1.0, over: bool = False) -> None:
    """The active theme's material on a panel, under its fill and inside its border. Only panels that cover for their
    words wear it (``@panel.relief``, ``ui/settings_surface_composition.py``), as much of it as the theme takes of the
    cover; every other one stays as its theme has it.
    ``over``: the style sheet has laid the fill already, so the relief comes on it, as faint as it would show through."""
    theme = get_active_settings_theme()
    share = theme.derived_color("panel.relief").a / 255 * (_THROUGH_A_FILL if over else 1.0)
    if share:
        relief = PANEL_RELIEF.get(theme.backdrop.mode, PANEL_RELIEF["off"])
        relief = Relief(*(getattr(relief, part.name) * share for part in fields(relief)))
        lay_relief(painter, frame.adjusted(border, border, -border, -border), max(0.0, radius - border), relief,
                   line=1.0, dots=painter.deviceTransform().m11())


__all__ = ["BUTTON_RELIEF", "PANEL_RELIEF", "Relief", "lay_panel_relief", "lay_relief", "raised_brush"]
