"""What a theme's material lays over a flat fill in the Settings and Studio windows, by the cards' own recipe
(``rendering/quick/qml/MaterialSurface.qml``): light falling across Glass, grain on Acrylic, grain and a haze on Frosted,
smoke on Smoked, and a lit edge. The blurred glass under it is the window's own."""
from __future__ import annotations

from dataclasses import dataclass, fields
from functools import lru_cache
from math import ceil, cos, pi, sin

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QTransform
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


def _speck(x: int, y: int, more: int = 0) -> int:
    """0 to 255, by chance but always the same."""
    word = (x * 0x9E3779B9 ^ (y * 0x85EBCA6B + 0x27D4EB2F + more * 0x165667B1)) & 0xFFFFFFFF
    word = ((word ^ word >> 16) * 0x7FEB352D) & 0xFFFFFFFF
    return (((word ^ word >> 15) * 0x846CA68B) & 0xFFFFFFFF) >> 24


def _cast(_by: int) -> QImage:
    """The grain with its light specks fainter than its dark ones: else it lies on a dark fill as a grey veil."""
    tile, side = QImage(128, 128, QImage.Format.Format_ARGB32), _grain().width()
    for y in range(side):
        for x in range(side):
            speck = _grain().pixelColor(y, side - 1 - x)            # not Frosted's own specks once more
            tile.setPixelColor(x, y, QColor(speck.red(), speck.red(), speck.red(),
                                            round(speck.alpha() * (.5 if speck.red() > 127 else 1.0))))
    return tile.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def _blank_tile(width: int, height: int, by: int) -> tuple[QImage, QPainter]:
    """A tile whose shapes are drawn ``by`` times as large, and the painter on it."""
    tile = QImage(width * by, height * by, QImage.Format.Format_ARGB32_Premultiplied)
    tile.fill(0)
    painter = QPainter(tile)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(by, by)
    return tile, painter


def _hair(colour: QColor) -> QPen:
    pen = QPen(colour, 1.0)
    pen.setCosmetic(True)               # a device pixel, however large the shapes are
    return pen


def _plates(by: int) -> QImage:
    """A still tile of thin flat plates that lie over one another, as mica splits: each a little lighter or darker than what
    is under it, with a hair of light on its edge."""
    width, height = 420, 300
    tile, painter = _blank_tile(width, height, by)
    for number in range(30):
        by_chance = [_speck(number, which, 3) / 255 for which in range(16)]
        x, y, corners = by_chance[0] * width, by_chance[1] * height, 5 + number % 3
        plate = QPolygonF([QPointF(x + cos(turn) * (60 + 84 * by_chance[3 + corner]),
                                   y + sin(turn) * (26 + 44 * by_chance[3 + corner]))
                           for corner in range(corners) for turn in [(corner + .7 * by_chance[2]) * 2 * pi / corners]])
        painter.setBrush(_light(.10 + .22 * by_chance[12]) if number % 2 else _shade(.16 + .30 * by_chance[12]))
        painter.setPen(_hair(_light(.18 + .34 * by_chance[13])))
        for right in (-width, 0, width):
            for low in (-height, 0, height):
                painter.drawPolygon(plate.translated(right, low))
    painter.end()
    return tile


def _layers(by: int) -> QImage:
    """A still tile of smoke caught in glass: broad flat layers that swell and run out over one another, each darkening what
    is under it, with a faint hair of light on its upper edge. Flat tones and firm edges: soft ones glow."""
    width, height = 480, 260
    tile, painter = _blank_tile(width, height, by)
    for number in range(9):
        chance = [_speck(number, which, 11) / 255 for which in range(8)]
        middle, sway = height * (number * 4 % 9 + .5 * chance[0]) / 9, 10 + 14 * chance[1]
        upper, lower = [], []
        for step in range(0, width + 1, 5):
            along = 2 * pi * step / width                       # whole turns only, or the tile would show its seam
            line = middle + sway * sin(along + 6.3 * chance[2]) + 5 * sin(2 * along + 6.3 * chance[3])
            thick = (20 + 20 * chance[4]) * max(0.0, .35 + .65 * sin(along + 6.3 * chance[5]))
            upper.append(QPointF(step, line - thick)), lower.append(QPointF(step, line + thick * .7))
        body, edge = QPolygonF(upper + lower[::-1]), QPolygonF(upper)
        for low in (-height, 0, height):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_shade(.34 + .30 * chance[6]))
            painter.drawPolygon(body.translated(0, low))
            painter.setPen(_hair(_light(.12 + .14 * chance[7])))
            painter.drawPolyline(edge.translated(0, low))
    painter.end()
    return tile


def _crystals(by: int) -> QImage:
    """A still tile of frost on a pane: thin needles with shorter ones at sixty degrees, each a line of light with its shade
    under it, as if it were etched."""
    width, height = 420, 300
    tile, painter = _blank_tile(width, height, by)

    def needle(x: float, y: float, turn: float, long: float, lit: float) -> None:
        end = QPointF(x + cos(turn) * long, y + sin(turn) * long)
        for right in (-width, 0, width):
            for low in (-height, 0, height):
                painter.setPen(_hair(_shade(lit * .9)))
                painter.drawLine(QPointF(x + right, y + low + 1), end + QPointF(right, low + 1))
                painter.setPen(_hair(_light(lit)))
                painter.drawLine(QPointF(x + right, y + low), end + QPointF(right, low))

    for number in range(20):
        chance = [_speck(number, which, 23) / 255 for which in range(6)]
        x, y, turn = chance[0] * width, chance[1] * height, 2 * pi * chance[2]
        long, lit = 46 + 60 * chance[3], .30 + .35 * chance[4]
        needle(x, y, turn, long, lit)
        for knot in range(1, 7):
            at, side = long * knot / 7, long * .42 * (1 - knot / 8)
            for way in (-pi / 3, pi / 3):
                needle(x + cos(turn) * at, y + sin(turn) * at, turn + way, side, lit * .75)
    painter.end()
    return tile


#: What lies in a material, as a tile of device pixels.
_BODIES = {"grain": _cast, "plates": _plates, "layers": _layers, "crystals": _crystals}


@lru_cache(maxsize=None)
def _body(name: str, by: int = 1) -> QImage:
    return _BODIES[name](by)


@lru_cache(maxsize=16)
def _body_in(name: str, fill: tuple[int, int, int, int], own: float, by: int) -> QImage:
    """The body in ``fill``'s own colour, by the share ``own``: white light would take the colour from it."""
    tile = _body(name, by).copy()
    painter = QPainter(tile)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    painter.fillRect(tile.rect(), QColor(*fill[:3], round(255 * own)))
    painter.end()
    return tile


def body_of(raised: Raised, fill: QColor, by: int = 1) -> QImage:
    """The tile that lies in ``fill``."""
    own = round(coloured(fill), 2)
    return _body_in(raised.body, fill.getRgb(), own, by) if own else _body(raised.body, by)


def _lay_body(painter: QPainter, path: QPainterPath, raised: Raised, fill: QColor, start: QPointF, dots: float,
              share: float = 1.0, by: int = 1) -> None:
    """The material's body in ``path``, its tile beginning at ``start``, a pixel of it to a device pixel."""
    if not raised.body:
        return
    painter.fillPath(path, _shade(deeper_under(raised, fill) * share))
    lies = QBrush(body_of(raised, fill, by))
    lies.setTransform(QTransform.fromScale(1 / dots, 1 / dots) * QTransform.fromTranslate(start.x(), start.y()))
    painter.setOpacity(body_share(raised, fill) * share)
    painter.fillPath(path, lies)
    painter.setOpacity(1.0)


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
    """A raised control's material: how light and how deep its page's sheet gets, its rim, and what makes it that material
    and no other: the ``sheet``'s lights and depths along its ``slant``, from full light (1) to full depth (-1), and the
    ``body`` in it (``_BODIES``), as strong as ``much``."""
    light: float
    deep: float
    rim: float
    sheet: tuple[tuple[float, float], ...]
    slant: tuple[float, float] = (470.0, 215.0)
    grain: float = 0.0
    body: str = ""
    much: float = 0.0
    on_colour: float = 0.0                  # how much of it a coloured fill gets, in its own colour (``coloured``)
    under: float = 0.0                      # and how much deeper that fill is under it
    on_pale: float = 1.0                    # how much of the body a pale fill gets, or its dark words would lose by it


#: Buttons, tabs, folding headings and segments are cut from one sheet that lies across their page: each shows the part it
#: stands on, so no two are alike. A light of its own on every one of them is gloss and looks cheap (operator, 28 Dec).
#: And each material is told by its own body, not by how strong one common sheet is (operator, 29 Dec: "always frosted").
RAISED = {
    # Clear: nothing in it, only broad reflections with a firm edge that lie across the page.
    "glass": Raised(light=.17, deep=.34, rim=.30, slant=(360.0, 250.0), sheet=(
        (0.0, -.85), (.12, -1.0), (.135, .75), (.24, 1.0), (.255, -.15), (.29, -.25), (.305, .5), (.34, .55), (.355, -.55),
        (.60, -1.0), (.615, .35), (.70, .6), (.715, -.35), (1.0, -.85))),
    # A cast plate: even, with a fine dense grain.
    "acrylic": Raised(light=.02, deep=.16, rim=.16, slant=(900.0, 500.0), body="grain", much=.13,
                      on_colour=.30, under=.10, on_pale=.7,
                      sheet=((0.0, .4), (.5, -.6), (1.0, .4))),
    # Dense and grained, in broad uneven light, with ice crystals etched into it.
    "frosted": Raised(light=.10, deep=.16, rim=.18, grain=.06, body="crystals", much=.30, on_colour=.55, under=.12, on_pale=.8, sheet=(
        (0.0, -.2), (.09, .55), (.17, 1.0), (.24, .25), (.33, -.7), (.42, -.1), (.50, .45), (.58, -.45), (.70, -1.0),
        (.80, -.3), (.88, .3), (1.0, -.2))),
    # A dull mineral that splits into thin flat plates.
    "mica": Raised(light=.05, deep=.20, rim=.12, slant=(800.0, 300.0), body="plates", much=.18,
                      on_colour=.60, under=.16, on_pale=.45,
                   sheet=((0.0, -.35), (.5, -.75), (1.0, -.35))),
    # Dark, with flat layers of smoke caught in it. Never soft ones: they glow (operator, 29 Dec: "a lump of light instead of
    # our typical flat lifted/raised styling").
    "smoked": Raised(light=0.0, deep=.04, rim=.20, sheet=((0.0, -1.0), (1.0, -1.0)), body="layers", much=.66, on_colour=.60,
                     under=.14, on_pale=.30),
}


def _page_place(owner: QWidget) -> QPointF:
    """Where ``owner`` stands on what scrolls with it, or in its window: the sheet moves with its page."""
    child, place = owner, QPointF()
    while (parent := child.parentWidget()) is not None and not child.isWindow():
        if isinstance(parent.parentWidget(), QAbstractScrollArea) and parent is parent.parentWidget().viewport():
            break
        place += QPointF(child.pos())
        child = parent
    return place


def _luma(fill: QColor) -> float:
    return (.2126 * fill.red() + .7152 * fill.green() + .0722 * fill.blue()) / 255


def _pale(fill: QColor) -> float:
    return max(0.0, min(1.0, (_luma(fill) - .5) / .2))


def coloured(fill: QColor) -> float:
    """How far ``fill`` is one that pale words stand on without contrast to spare and that has to be told by its colour, such
    as the chosen tab's: 0 to 1. The body's lightest place on it is no lighter than the plain fill."""
    def ramp(value: float, start: float, end: float) -> float:
        return max(0.0, min(1.0, (value - start) / (end - start)))

    luma, parts = _luma(fill), (fill.redF(), fill.greenF(), fill.blueF())
    return (ramp(luma, .10, .20) * ramp(luma, .62, .54)
            * max(ramp(max(parts) - min(parts), .10, .20), ramp(luma, .26, .34)))


def deeper_under(raised: Raised, fill: QColor) -> float:
    """How much deeper ``fill`` gets under the body, so that the body's light shows on it: a coloured fill, and a little a
    pale one, on which white light would not be seen."""
    return raised.under * (coloured(fill) + .25 * _pale(fill))


def body_share(raised: Raised, fill: QColor) -> float:
    """How strongly the material's body lies in ``fill``: a little less in a thin one, which has less of its own under it."""
    own, pale = coloured(fill), _pale(fill)
    plain = min(1.0, .5 + .8 * fill.alphaF()) * raised.much * (1 - pale * (1 - raised.on_pale))
    return plain * (1 - own) + raised.on_colour * own


def sheet_shares(raised: Raised, fill: QColor) -> tuple[float, float]:
    """How light and how deep the sheet gets on ``fill``. One that is not dark gets no light, a thin one less, and a pale one
    hardly any depth: the words on it must lose nothing by it."""
    luma = _luma(fill)
    flat = len({turn for _at, turn in raised.sheet}) == 1          # nothing in it: a chosen fill would only get duller
    deep = raised.deep * max(0.0, 1 - luma / .5) * (1 - .75 * coloured(fill) if flat else 1.0)
    return raised.light * max(0.0, 1 - luma / .3) * fill.alphaF() ** 2, deep + .02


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
    sheet = QLinearGradient(start, start + QPointF(*raised.slant))
    sheet.setSpread(QLinearGradient.Spread.RepeatSpread)
    for at, turn in raised.sheet:
        sheet.setColorAt(at, _light(light * turn) if turn > 0 else _shade(-deep * turn))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillPath(body, sheet)
    _lay_body(painter, body, raised, QColor(*fill), start, dots)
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


_BODY_OF_A_PANEL = .55          # a panel is large and full of small words: it shows about half of what a button does
_THROUGH_A_FILL = .42           # what a covering panel's fill lets through


def panel_share(fill: QColor) -> float:
    """How strongly the body lies under a panel's ``fill``, so that what comes through is ``_BODY_OF_A_PANEL``."""
    return min(1.6, _BODY_OF_A_PANEL / max(.05, 1 - fill.alphaF()))


def lay_panel_relief(painter: QPainter, frame: QRectF, radius: float, *, border: float = 1.0, over: bool = False) -> None:
    """The active theme's material on a panel, under its fill and inside its border: its body on every panel, as strongly as
    the fill needs it to show through, and light and shade only on those that cover for their words (``@panel.relief``,
    ``ui/settings_surface_composition.py``), as much of them as the theme takes of the cover.
    ``over``: the style sheet has laid the fill already, so all of it comes on it, as faint as it would show through."""
    theme = get_active_settings_theme()
    share = theme.derived_color("panel.relief").a / 255 * (_THROUGH_A_FILL if over else 1.0)
    raised, dots = RAISED.get(theme.backdrop.mode), painter.deviceTransform().m11()
    inner, inside = frame.adjusted(border, border, -border, -border), max(0.0, radius - border)
    if share:
        relief = PANEL_RELIEF.get(theme.backdrop.mode, PANEL_RELIEF["off"])
        lay_relief(painter, inner, inside, Relief(*(getattr(relief, part.name) * share for part in fields(relief))),
                   line=1.0, dots=dots)
    if raised is not None and raised.body:
        fill, path = QColor(*theme.color("panel.group.surface").as_tuple()), QPainterPath()
        path.addRoundedRect(inner, inside, inside)
        _lay_body(painter, path, raised, fill, inner.topLeft(), dots,
                  _BODY_OF_A_PANEL if over else panel_share(fill), by=2)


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


__all__ = ["BUTTON_RELIEF", "PANEL_RELIEF", "Relief", "RAISED", "Raised", "RaisedButton", "body_of", "body_share", "deeper_under",
           "lay_panel_relief", "lay_raised", "lay_relief", "panel_share", "raise_buttons_of", "raised_button", "sheet_shares"]
