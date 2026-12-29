"""What a theme's material lays over a flat fill in the Settings and Studio windows, by the cards' own recipe
(``rendering/quick/qml/MaterialSurface.qml``): light falling across Glass, grain on Acrylic, grain and a haze on Frosted,
smoke on Smoked, and a lit edge. The blurred glass under it is the window's own."""
from __future__ import annotations

from dataclasses import dataclass, fields
from functools import lru_cache
from math import ceil

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QTransform
from PySide6.QtWidgets import (
    QAbstractScrollArea, QPushButton, QStyle, QStyleOptionButton, QStylePainter, QWidget,
)


from core.settings.surface_borders import settings_corner_radius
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


@dataclass(frozen=True, slots=True)
class Raised:
    """A raised control's material: how light and how deep the page's glass gets, its rim, and what lies in it."""
    light: float
    deep: float
    rim: float
    grain: float = 0.0


#: Buttons, tabs, folding headings and segments are cut from one sheet that lies across their page: each shows the part it
#: stands on, so no two are alike. A light of its own on every one of them is gloss and looks cheap (operator, 28 Dec).
RAISED = {
    "glass": Raised(light=.15, deep=.34, rim=.26),
    "acrylic": Raised(light=.09, deep=.24, rim=.16, grain=.055),
    "frosted": Raised(light=.10, deep=.16, rim=.18, grain=.06),
    "mica": Raised(light=.06, deep=.20, rim=.12),
    "smoked": Raised(light=.06, deep=.30, rim=.14, grain=.04),
}
#: The sheet's lights and depths along its slant, from full light (1) to full depth (-1): broad, uneven, without an edge.
_SHEET = ((0.0, -.2), (.09, .55), (.17, 1.0), (.24, .25), (.33, -.7), (.42, -.1), (.50, .45), (.58, -.45), (.70, -1.0),
          (.80, -.3), (.88, .3), (1.0, -.2))
_SLANT = (470.0, 215.0)


def _page_place(owner: QWidget) -> QPointF:
    """Where ``owner`` stands on what scrolls with it, or in its window: the sheet moves with its page."""
    child, place = owner, QPointF()
    while (parent := child.parentWidget()) is not None and not child.isWindow():
        if isinstance(parent.parentWidget(), QAbstractScrollArea) and parent is parent.parentWidget().viewport():
            break
        place += QPointF(child.pos())
        child = parent
    return place


def sheet_shares(raised: Raised, fill: QColor) -> tuple[float, float]:
    """How light and how deep the sheet gets on ``fill``. One that is not dark gets no light, a thin one less, and a pale one
    hardly any depth: the words on it must lose nothing by it."""
    luma = (.2126 * fill.red() + .7152 * fill.green() + .0722 * fill.blue()) / 255
    return raised.light * max(0.0, 1 - luma / .3) * fill.alphaF() ** 2, raised.deep * max(0.0, 1 - luma / .5) + .02


@lru_cache(maxsize=256)
def _cut_of_the_sheet(mode: str, fill: tuple[int, int, int, int], place: tuple[int, int], side: tuple[int, int],
                      rect: tuple[float, float, float, float], radius: float, dots: float) -> QImage:
    """What one control shows of its page's sheet, in device pixels: made once, since it stays while the control does.
    ``place``: where the picture's corner is on the page, ``side`` how large it is, ``rect`` what of it is covered."""
    raised, where = RAISED[mode], QRectF(*rect)
    image = QImage(round(side[0] * dots), round(side[1] * dots), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    image.setDevicePixelRatio(dots)
    light, deep = sheet_shares(raised, QColor(*fill))
    body, start = QPainterPath(), -QPointF(*place)
    body.addRoundedRect(where, radius, radius)
    sheet = QLinearGradient(start, start + QPointF(*_SLANT))
    sheet.setSpread(QLinearGradient.Spread.RepeatSpread)
    for at, turn in _SHEET:
        sheet.setColorAt(at, _light(light * turn) if turn > 0 else _shade(-deep * turn))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillPath(body, sheet)
    lay_relief(painter, where, radius, Relief(edge=raised.rim, grain=raised.grain), line=1.0, dots=dots)
    painter.end()
    return image


def lay_raised(painter: QPainter, owner: QWidget, rect: QRectF, radius: float, fill: QColor) -> None:
    """The active theme's material over ``rect`` of ``owner``, which has ``fill`` already; its words come after it. What
    is switched off stays plain."""
    mode = get_active_settings_theme().backdrop.mode
    if mode in RAISED and owner.isEnabled():
        # The cut begins where 100, 125, 150 and 175 % all have a whole pixel, or its grain would blur.
        corner = QPointF(rect.left() // 4 * 4, rect.top() // 4 * 4)
        place = _page_place(owner) + corner
        painter.drawImage(corner, _cut_of_the_sheet(
            mode, fill.getRgb(), (round(place.x()), round(place.y())),
            (ceil(rect.right() - corner.x()), ceil(rect.bottom() - corner.y())), rect.translated(-corner).getRect(),
            radius, painter.device().devicePixelRatioF()))


class _RaisedPaint(QObject):
    """Paints buttons somebody else made, such as those of Qt's own colour dialog."""

    def eventFilter(self, button, event) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.Paint:
            return False
        fill = f"control.button.{'hover_surface' if button.underMouse() else 'surface'}"
        raised_button(button, fill, settings_corner_radius(8.0, 15.0), 1.5).end()
        return True


def raise_buttons_of(owner: QWidget) -> None:
    """The material on every push button in ``owner`` that is not one of ours, for as long as ``owner`` lives."""
    paint = _RaisedPaint(owner)
    for button in owner.findChildren(QPushButton):
        button.installEventFilter(paint)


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


def raised_button(button: QPushButton, fill: str, radius: float, inset: float, *, worded: bool = True) -> QStylePainter:
    """``button`` as its style sheet has it, with the material between its fill (``fill``: that colour's role) and its
    words, which the caller writes himself if it is not ``worded``. The painter goes back for what else stands on it; the
    caller ends it."""
    option = QStyleOptionButton()
    button.initStyleOption(option)
    painter = QStylePainter(button)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.drawControl(QStyle.ControlElement.CE_PushButtonBevel, option)
    lay_raised(painter, button, QRectF(button.rect()).adjusted(inset, inset, -inset, -inset), max(0.0, radius - inset),
               QColor(*get_active_settings_theme().color(fill).as_tuple()))
    if worded:
        painter.drawControl(QStyle.ControlElement.CE_PushButtonLabel, option)
    return painter


class RaisedButton(QPushButton):
    """A button of an ordinary style sheet with the material in it. ``family``: whose roles its fills are
    (``family.surface``, ``family.hover_surface``); ``corners``: its corner's radius, and the most it gets."""

    def __init__(self, text: str, family: str, corners: tuple[float, float], parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._family, self._corners = family, corners

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        fill = f"{self._family}.{'hover_surface' if self.underMouse() else 'surface'}"
        raised_button(self, fill, settings_corner_radius(*self._corners), 1.0).end()


__all__ = ["BUTTON_RELIEF", "PANEL_RELIEF", "Relief", "RAISED", "Raised", "RaisedButton", "lay_panel_relief", "lay_raised", "lay_relief", "raise_buttons_of", "raised_button"]
