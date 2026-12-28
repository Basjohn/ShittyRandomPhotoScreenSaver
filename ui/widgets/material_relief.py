"""What a theme's material lays over a flat fill in the Settings and Studio windows, by the cards' own recipe
(``rendering/quick/qml/MaterialSurface.qml``): light falling across Glass, grain on Acrylic, grain and a haze on Frosted,
smoke on Smoked, and a lit edge. The blurred glass under it is the window's own."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QRectF
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QTransform


from ui.settings_theme_runtime import get_active_settings_theme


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
    "glass": Relief(edge=.90, sheen=.30, shade=.36),
    "acrylic": Relief(edge=.60, sheen=.16, shade=.28, grain=.11),
    "frosted": Relief(edge=.60, sheen=.10, shade=.20, haze=.06, grain=.10),
    "mica": Relief(edge=.40, sheen=.08, shade=.24),
    "smoked": Relief(edge=.45, sheen=.12, shade=.32, grain=.06),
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


def lay_relief(painter: QPainter, rect: QRectF, radius: float, relief: Relief, *, line: float, dots: float = 1.0,
               pressed: bool = False, inset: float = 0.0) -> None:
    """``relief`` over the rounded ``rect``; ``line``: how wide its lit edge is, ``inset``: how far inside a border.
    ``dots``: device pixels to one of the painter's units, so that a grain is one device pixel. Pressed, the light comes
    from below, as from a surface pushed in."""
    body = QPainterPath()
    body.addRoundedRect(rect, radius, radius)
    if relief.smoke:
        painter.fillPath(body, _shade(relief.smoke))
    if relief.haze:
        painter.fillPath(body, _light(relief.haze))
    if relief.sheen:
        # On a large panel the light ends where it would on a card, not halfway down a long page.
        across, down = min(rect.width() * .7, 520.0), min(rect.height(), 420.0)
        start, end = (rect.bottom(), rect.bottom() - down) if pressed else (rect.top(), rect.top() + down)
        light = QLinearGradient(rect.left(), start, rect.left() + across, end)
        light.setColorAt(0, _light(relief.sheen))
        light.setColorAt(.75, _light(0))
        painter.fillPath(body, light)
    if relief.shade:
        dark = QLinearGradient(rect.left(), rect.top(), rect.left() + min(rect.width(), 900.0), rect.top() + min(rect.height(), 700.0))
        dark.setColorAt(.10, _shade(0))
        dark.setColorAt(1, _shade(relief.shade))
        painter.fillPath(body, dark)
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
        for path, step in ((outer, inset), (inner, inset + line)):
            path.addRoundedRect(rect.adjusted(step, step, -step, -step), max(0.0, radius - step), max(0.0, radius - step))
        painter.fillPath(outer.subtracted(inner), lit)


def lay_panel_relief(painter: QPainter, frame: QRectF, radius: float) -> None:
    """The active theme's material on a panel, under its fill and inside its border. Only panels that cover for their
    words wear it (``@panel.relief``, ``ui/settings_surface_composition.py``); every other one stays as its theme has it."""
    theme = get_active_settings_theme()
    if theme.derived_color("panel.relief").a:
        lay_relief(painter, frame.adjusted(1, 1, -1, -1), max(0.0, radius - 1), PANEL_RELIEF.get(theme.backdrop.mode, PANEL_RELIEF["off"]),
                   line=1.0, dots=painter.deviceTransform().m11(), inset=.5)


__all__ = ["BUTTON_RELIEF", "PANEL_RELIEF", "Relief", "lay_panel_relief", "lay_relief"]
