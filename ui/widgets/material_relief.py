"""What a theme's material lays over a flat fill in the Settings and Studio windows, by the cards' own recipe
(``rendering/quick/qml/MaterialSurface.qml``): light falling across Glass, grain on Acrylic, grain and a haze on Frosted,
smoke on Smoked, and a lit edge. The blurred glass under it is the window's own."""
from __future__ import annotations

from dataclasses import dataclass, fields
from functools import lru_cache
from math import ceil, cos, pi, sin

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QTransform
from PySide6.QtWidgets import (
    QAbstractScrollArea, QDialog, QPushButton, QStyle, QStyleOptionButton, QStylePainter, QWidget,
)


from core.settings.surface_borders import settings_corner_radius
from ui.settings_surface_composition import MAIN_BUTTON_FILL
from ui.settings_theme_runtime import get_active_settings_theme


@dataclass(frozen=True, slots=True)
class Relief:
    edge: float                 # light along the edge that faces up, shade along the one that faces down
    sheen: float = 0.0          # light falling across from the upper left
    shade: float = 0.0          # and what it leaves dark, toward the lower right
    haze: float = 0.0           # toward white
    smoke: float = 0.0          # toward black
    grain: float = 0.0
    gloss: float = 0.0          # a reflection across the flat glass pane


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
    "glass": Relief(edge=.80, shade=.34, gloss=.17),
    "acrylic": Relief(edge=.55, sheen=.12, shade=.26, grain=.055),
    "frosted": Relief(edge=.55, sheen=.08, shade=.20, haze=.04),
    "mica": Relief(edge=.40, sheen=.08, shade=.24),
    "smoked": Relief(edge=.45, sheen=.10, shade=.32, grain=.04),
    "off": Relief(edge=0.0),
}


@lru_cache(maxsize=1)
def _grain() -> QImage:
    """One still tile of light and dark specks, a device pixel each."""
    return _grain_tile(cast=False)


def _grain_tile(*, cast: bool) -> QImage:
    """Write premultiplied pixels directly. Acrylic uses the rotated pattern with dimmer light specks."""
    side = 128
    tile = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    for y in range(side):
        for x in range(side):
            sample = _speck(y, side - 1 - x) if cast else _speck(x, y)
            tone = 2 * sample - 255
            if cast and tone > 0:
                tone = round(tone * .5)
            tile.setPixel(x, y, tone * 0x01010101 if tone > 0 else -tone << 24)
    return tile


def _speck(x: int, y: int, more: int = 0) -> int:
    """0 to 255, by chance but always the same."""
    word = (x * 0x9E3779B9 ^ (y * 0x85EBCA6B + 0x27D4EB2F + more * 0x165667B1)) & 0xFFFFFFFF
    word = ((word ^ word >> 16) * 0x7FEB352D) & 0xFFFFFFFF
    return (((word ^ word >> 15) * 0x846CA68B) & 0xFFFFFFFF) >> 24


def _cast() -> QImage:
    return _grain_tile(cast=True)


def _smoke() -> QImage:
    """Vary the density of the tint at three scales. Wrap both axes so the sheet has no seams."""
    width, height = 96, 56
    density = QImage(width + 2, height + 2, QImage.Format.Format_ARGB32_Premultiplied)
    # Include a wrapped sample on each side for the interpolation at the tile boundary.
    for row in range(height + 2):
        y = 2 * pi * (row - 1) / height
        for column in range(width + 2):
            x = 2 * pi * (column - 1) / width
            # Warp a slow, oblique flow. The fine layers follow the same folds as the deep ones.
            flow = x + 2 * y + .74 * sin(2 * x - y) + .33 * cos(x + 3 * y)
            depth = sin(flow) + .54 * cos(2 * flow - x) + .27 * sin(5 * flow + y)
            tone = round(34 * depth)
            # Premultiplied grey. Absorb much more light than the exposed side scatters.
            density.setPixel(column, row, (tone * 0x01010101) if tone > 0 else (-4 * tone << 24))
    scale = 7
    enlarged = density.scaled(density.size() * scale, Qt.AspectRatioMode.IgnoreAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
    return enlarged.copy(scale, scale, width * scale, height * scale)


def _plates() -> QImage:
    """A still tile of thin flat plates that lie over one another, as mica splits: each a little lighter or darker than what
    is under it, with a hair of light on its edge."""
    width, height = 576, 384
    tile = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    tile.fill(0)
    painter = QPainter(tile)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    extent = QRectF(0, 0, width, height)
    for number in range(40):
        by_chance = [_speck(number, which, 3) / 255 for which in range(16)]
        x, y, corners = by_chance[0] * width, by_chance[1] * height, 5 + number % 3
        plate = QPolygonF([QPointF(x + cos(turn) * (76 + 96 * by_chance[3 + corner]),
                                   y + sin(turn) * (23 + 60 * by_chance[3 + corner]))
                           for corner in range(corners) for turn in [(corner + .7 * by_chance[2]) * 2 * pi / corners]])
        # A single light catches the upper cleavage, leaving the lower face in shadow.
        face = QLinearGradient(x - 34, y - 38, x + 34, y + 38)
        if number % 2:
            face.setColorAt(0, _light(.16 + .14 * by_chance[12]))
            face.setColorAt(1, _light(.035))
        else:
            face.setColorAt(0, _shade(.14))
            face.setColorAt(1, _shade(.50 + .22 * by_chance[12]))
        edge = QLinearGradient(x, y - 40, x, y + 12)
        edge.setColorAt(0, _light(.52))
        edge.setColorAt(1, _shade(.12))
        painter.setBrush(face)
        painter.setPen(QPen(QBrush(edge), 1.0))
        bounds = plate.boundingRect().adjusted(-1, -1, 1, 1)
        for right in (-width, 0, width):
            for low in (-height, 0, height):
                if not bounds.translated(right, low).intersects(extent):
                    continue
                painter.translate(right, low)
                painter.drawPolygon(plate)
                painter.translate(-right, -low)
    painter.end()
    return tile


#: What lies in a material, as a tile of device pixels.
_BODIES = {"frost": _grain, "grain": _cast, "plates": _plates, "smoke": _smoke}


@lru_cache(maxsize=None)
def _body(name: str) -> QImage:
    return _BODIES[name]()


@lru_cache(maxsize=16)
def _body_in(name: str, fill: tuple[int, int, int, int], own: float) -> QImage:
    """The body in ``fill``'s own colour, by the share ``own``: white light would take the colour from it."""
    tile = _body(name).copy()
    painter = QPainter(tile)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    painter.fillRect(tile.rect(), QColor(*fill[:3], round(255 * own)))
    painter.end()
    return tile


def body_of(raised: Raised, fill: QColor) -> QImage:
    """The tile that lies in ``fill``."""
    # The specks in ground glass scatter white light even over a strong colour.
    own = 0.0 if raised.body == "frost" else round(coloured(fill), 2)
    return _body_in(raised.body, fill.getRgb(), own) if own else _body(raised.body)


def _lay_body(painter: QPainter, path: QPainterPath, raised: Raised, fill: QColor, start: QPointF, dots: float,
              share: float = 1.0) -> None:
    """The material's body in ``path``, its tile beginning at ``start``, a pixel of it to a device pixel."""
    if not raised.body:
        return
    painter.fillPath(path, _shade(deeper_under(raised, fill) * share))
    lies = QBrush(body_of(raised, fill))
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


def _glass_gloss(rect: QRectF, light: float, shade: float) -> QBrush:
    """The panel catches a single broad reflection from above the upper left corner."""
    glow = QRadialGradient(-.12, -.61, 1.65)
    for at, strength in ((.37, 1.0), (.45, .72), (.56, .32), (.67, .21), (.693, .4)):
        glow.setColorAt(at, _light(strength * light))
    for at, strength in ((.696, .31), (.77, .48), (1.0, 1.0)):
        glow.setColorAt(at, _shade(strength * shade))
    brush = QBrush(glow)
    brush.setTransform(QTransform.fromTranslate(rect.left(), rect.top()).scale(rect.width(), min(640., rect.height())))
    return brush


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
    if relief.gloss:
        painter.fillPath(body, _glass_gloss(rect, relief.gloss, relief.shade))
    elif relief.shade:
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
    and no other: the ``sheet``'s lights and depths from full light (1) to full depth (-1), and its ``body`` (``_BODIES``),
    as strong as ``much``. Light runs along ``slant``, or out from it when the reflection has a radius."""
    light: float
    deep: float
    rim: float
    sheet: tuple[tuple[float, float], ...]
    slant: tuple[float, float] = (470.0, 215.0)
    radius: float = 0.0
    body: str = ""
    much: float = 0.0
    on_colour: float = 0.0                  # how much of it a coloured fill gets, in its own colour (``coloured``)
    under: float = 0.0                      # and how much deeper that fill is under it
    on_pale: float = 1.0                    # how much of the body a pale fill gets, or its dark words would lose by it


#: Buttons, tabs, folding headings and segments are cut from one sheet that lies across their page: each shows the part it
#: stands on, so no two are alike. A light of its own on every one of them is gloss and looks cheap (operator, 28 Dec).
#: And each material is told by its own body, not by how strong one common sheet is (operator, 29 Dec: "always frosted").
RAISED = {
    # A window reflected on one flat pane. Its bright edge crosses the gaps between controls.
    "glass": Raised(light=.17, deep=.34, rim=.30, slant=(-86.0, -195.0), radius=600.0, sheet=(
        (0.0, -.74), (.11, -1.0), (.17, -.95), (.174, .93), (.195, .68), (.25, .4),
        (.36, .15), (.372, .36), (.38, -.47), (.40, -.48), (.404, .64), (.411, .6), (.414, -.53),
        (.56, -.88), (.62, -.9), (.66, -.25), (.67, .77), (.77, .42), (.79, 1.0), (.795, -.6), (1.0, -.74))),
    # A cast plate: even, with a fine dense grain.
    "acrylic": Raised(light=.115, deep=.23, rim=.23, slant=(530.0, 240.0), body="grain", much=.072,
                      on_colour=.22, under=.085, on_pale=.7,
                      sheet=((0.0, -.35), (.19, .8), (.31, .48), (.54, -.70), (.77, -.98), (1.0, -.35))),
    # Ground glass: diffuse light beneath fine frost, with the same grain carried into the panels.
    "frosted": Raised(light=.10, deep=.19, rim=.24, slant=(365.0, 315.0), body="frost", much=.076,
                      on_colour=.073, under=.05, on_pale=.86, sheet=(
        (0.0, -.35), (.11, .52), (.20, 1.0), (.285, .64), (.44, -.80), (.50, -.94),
        (.64, -.28), (.74, .55), (.80, .63), (.91, -.12), (1.0, -.35))),
    # A dull mineral that splits into thin flat plates.
    "mica": Raised(light=.05, deep=.20, rim=.19, slant=(800.0, 300.0), body="plates", much=.175,
                   on_colour=.60, under=.16, on_pale=.45,
                   sheet=((0.0, -.35), (.5, -.75), (1.0, -.35))),
    "smoked": Raised(light=.025, deep=.34, rim=.24, body="smoke", much=.46, under=.14,
                     on_colour=.38, on_pale=.12, slant=(610.0, 300.0),
                     sheet=((0.0, -.55), (.34, -.1), (.72, -1.0), (1.0, -.55))),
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


_A_POPUPS_ROW = QPointF(160.0, 226.0)          # the middle of a popup's foot on the sheet: its lights cross there


def _sheet_place(owner: QWidget, raised: Raised) -> QPointF:
    """Where ``owner`` lies on the sheet. A popup is smaller than the dark between two lights of Glass, so there its sheet
    is measured from its foot, where its buttons stand, and they catch one at any size."""
    place, window = _page_place(owner), owner.window()
    if not raised.radius or not isinstance(window, QDialog) or window.height() >= 480:
        return place
    return place + _A_POPUPS_ROW - QPointF(window.width() // 2, window.height())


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
    end = start + QPointF(*raised.slant)
    sheet = QRadialGradient(end, raised.radius) if raised.radius else QLinearGradient(start, end)
    sheet.setSpread(QLinearGradient.Spread.RepeatSpread)
    for at, turn in raised.sheet:
        sheet.setColorAt(at, _light(light * turn) if turn > 0 else _shade(-deep * turn))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillPath(body, sheet)
    _lay_body(painter, body, raised, QColor(*fill), start, dots)
    lay_relief(painter, where, radius, Relief(edge=raised.rim), line=1.0, dots=dots)
    painter.end()
    return image


def lay_raised(painter: QPainter, owner: QWidget, rect: QRectF, radius: float, fill: QColor) -> None:
    """The active theme's material over ``rect`` of ``owner``, which has ``fill`` already; its words come after it. What
    is switched off stays plain."""
    mode = get_active_settings_theme().backdrop.mode
    if mode in RAISED and owner.isEnabled():
        # The cut begins where 100, 125, 150 and 175 % all have a whole pixel, or its grain would blur.
        corner = QPointF(rect.left() // 4 * 4, rect.top() // 4 * 4)
        place = _sheet_place(owner, RAISED[mode]) + corner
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
        if button.objectName() == "mainButton":
            fill = MAIN_BUTTON_FILL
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
                  _BODY_OF_A_PANEL if over else panel_share(fill))


def _fill_of(role: str):
    """The colour of ``role``; one the composition derives is named with its ``@``."""
    theme = get_active_settings_theme()
    return theme.derived_color(role[1:]) if role.startswith("@") else theme.color(role)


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
               QColor(*_fill_of(fill).as_tuple()))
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
