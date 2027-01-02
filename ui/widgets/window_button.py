"""Minimise, maximise and close of a window of ours, Settings' magnifier and the player's full screen beside them:
strokes on the bare glass, a box of the theme's material only under the pointer.

The strokes are drawn, not written: a font sets "−", "□" and "×" each at its own height, so none stood in the middle.
The box is drawn too, on whole device pixels: a style sheet's began on half a pixel at 150 % and bled past its corners.
It is filled with the theme's own title bar colours and wears the relief of the theme's material (``material_relief``),
over the window's blurred glass. They have the title's
weight and its cast shadow; where the glass is too clear for them a tight one lies around them instead
(``titlebar.button.halo``)."""
from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QPushButton, QWidget

from core.settings.surface_borders import settings_corner_radius
from ui.settings_theme_runtime import get_active_settings_theme
from ui.widgets.material_relief import BUTTON_RELIEF, lay_relief

_NAMES = {"find": "Find a Setting", "minimize": "Minimise", "maximize": "Maximise", "close": "Close"}
_GLYPH = 12.0                   # its side, and the strokes' width, in logical pixels: the weight of the title's letters
_STROKE = 2.6
_SHADOW = .6                    # the title's own cast, this much of its way: the strokes are that much smaller
_FOCUS, _FOCUS_INSET = 2.0, 3.0      # the edge of keyboard focus: far enough inside that its shadow is not cut off
#: (how far it reaches past a stroke, how much of the shadow's colour), from the outside in.
HALO_RINGS = ((3.4, .07), (2.6, .10), (1.8, .14), (1.1, .18), (.5, .20))


@lru_cache(maxsize=48)
def material_box(width: int, height: int, radius: float, fill: tuple[int, int, int, int], mode: str,
                 pressed: bool) -> QImage:
    """The box in device pixels."""
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    whole, body = QRectF(image.rect()), QPainterPath()
    body.addRoundedRect(whole, radius, radius)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillPath(body, QColor(*fill))
    # The relief lies on the box only, as strong as the box itself covers.
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    lay_relief(painter, whole, radius, BUTTON_RELIEF.get(mode, BUTTON_RELIEF["off"]), line=max(1.0, round(height / 30)),
               pressed=pressed)
    painter.end()
    return image


def glyph_path(kind: str, box: QRectF, *, restores: bool = False, step: float = 0.0) -> QPainterPath:
    path = QPainterPath()
    if kind == "minimize":
        path.moveTo(box.left(), box.center().y())
        path.lineTo(box.right(), box.center().y())
    elif kind == "maximize" and restores:
        # Two panes: of the back one, up and to the right, its top and its right side are seen.
        path.addRect(box.adjusted(0, step, -step, 0))
        path.moveTo(box.left() + step, box.top())
        path.lineTo(box.topRight())
        path.lineTo(box.right(), box.bottom() - step)
    elif kind == "maximize":
        path.addRect(box)
    elif kind == "fullscreen":
        # Four corners: outward to fill the screen, turned inward to leave it.
        arm = box.width() * (.28 if restores else .36)          # inward the corners stand back to back
        for x, across in ((box.left(), arm), (box.right(), -arm)):
            for y, down in ((box.top(), arm), (box.bottom(), -arm)):
                bend = QPointF(x + across, y + down) if restores else QPointF(x, y)
                path.moveTo(x if restores else x + across, bend.y())
                path.lineTo(bend)
                path.lineTo(bend.x(), y if restores else y + down)
    elif kind == "find":
        glass = QRectF(box.topLeft(), box.size() * .74)
        path.addEllipse(glass)
        path.moveTo(glass.center() + QPointF(glass.width(), glass.height()) * (.5 * math.sqrt(.5)))
        path.lineTo(box.bottomRight() + QPointF(box.width(), box.height()) * .03)     # its flat end reaches as far as the glass
    else:
        path.moveTo(box.topLeft())
        path.lineTo(box.bottomRight())
        path.moveTo(box.topRight())
        path.lineTo(box.bottomLeft())
    return path


def _strokes(painter: QPainter, path: QPainterPath, width: float, reach: float, color: QColor, halo: QColor) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for past, share in HALO_RINGS if halo.alpha() else ():
        ring = QColor(halo)
        ring.setAlphaF(halo.alphaF() * share)
        painter.setPen(QPen(ring, width + 2 * past * reach, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
    painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin))
    painter.drawPath(path)


def fill_role(kind: str, *, over: bool, pressed: bool) -> str:
    """The theme's colour behind the strokes; at rest the glass itself in every shipped theme."""
    if kind == "close":
        return "window.titlebar.close.hover" if over or pressed else "window.titlebar.button.surface"
    return "window.titlebar.button." + ("pressed" if pressed else "hover" if over else "surface")


def paint_focus_edge(painter: QPainter, body: QRectF, radius: float, dots: float, color: QColor, halo: QColor,
                     within: float = _FOCUS_INSET, width: float = _FOCUS) -> None:
    """The edge of keyboard focus, ``within`` logical pixels inside ``body``; all else in device pixels, ``dots`` of them to a
    logical one."""
    line = round(width * dots)
    inset = round(within * dots) + line / 2
    edge = QPainterPath()
    edge.addRoundedRect(body.adjusted(inset, inset, -inset, -inset), radius, radius)
    _strokes(painter, edge, line, dots, color, halo)


def into_device_pixels(painter: QPainter, body: QRectF) -> tuple[float, QRectF]:
    """From here on ``painter`` counts in device pixels. How many make a logical one, and the whole ones inside ``body``:
    no edge drawn along them is half of one or cut off."""
    logical = painter.deviceTransform()
    dots = logical.m11()
    x, y = math.ceil(logical.dx() + body.x() * dots - .01), math.ceil(logical.dy() + body.y() * dots - .01)
    wide = math.floor(logical.dx() + body.right() * dots + .01) - x
    high = math.floor(logical.dy() + body.bottom() * dots + .01) - y
    painter.setWorldTransform(QTransform.fromScale(1 / dots, 1 / dots).translate(-logical.dx(), -logical.dy()), True)
    return dots, QRectF(x, y, wide, high)


def paint_window_button(painter: QPainter, width: float, height: float, kind: str, *, over: bool = False,
                        pressed: bool = False, focused: bool = False, restores: bool = False,
                        on_glass: bool = True) -> None:
    """The whole button, from (0, 0) of ``painter``, in the active theme. ``on_glass``: the bar lets the desktop through and
    its title casts a shadow, as in Settings; the Studio's is solid and flat, and so are the strokes on it."""
    theme = get_active_settings_theme()

    def look(part: str) -> QColor:
        return QColor(*theme.derived_color(f"titlebar.button.{part}").as_tuple())

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    dots, whole = into_device_pixels(painter, QRectF(0, 0, width, height))
    x, y, wide, high = (int(part) for part in whole.getRect())
    fill, halo = theme.color(fill_role(kind, over=over, pressed=pressed)).as_tuple(), look("halo")
    if not on_glass:
        halo.setAlpha(0)
    if fill[3]:
        painter.drawImage(QPoint(x, y), material_box(wide, high, settings_corner_radius(4, 10) * dots, fill,
                                                     theme.backdrop.mode, pressed))
        halo.setAlpha(round(halo.alpha() * (1 - .6 * fill[3] / 255)))           # the box carries the strokes too
    stroke = max(1, round(_STROKE * dots))
    outer = round(_GLYPH * dots) + stroke
    outer += (wide - outer) % 2
    left, top = x + (wide - outer) / 2, y + (high - outer) // 2
    if kind == "minimize":
        top = y + (high - stroke) // 2 - (outer - stroke) / 2
    box = QRectF(left, top, outer, outer).adjusted(stroke / 2, stroke / 2, -stroke / 2, -stroke / 2)
    strokes = glyph_path(kind, box, restores=restores, step=round(4 * dots))
    if on_glass and not halo.alpha():
        cast = theme.shadow("text.title")
        offset = QPointF(round(cast.offset_x * _SHADOW * dots), round(cast.offset_y * _SHADOW * dots))
        _strokes(painter, strokes.translated(offset), stroke, dots, QColor(*cast.color.as_tuple()), halo)
    _strokes(painter, strokes, stroke, dots, look("text"), halo)
    if focused:
        paint_focus_edge(painter, whole, max(0.0, (settings_corner_radius(4, 10) - 1) * dots), dots, look("focus"),
                         look("halo"))
    painter.restore()


class WindowButton(QPushButton):
    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind
        self.restores = False                                   # maximise: the window is maximised, a click restores it
        self.setObjectName("titleBarCloseButton" if kind == "close" else "titleBarButton")
        self.setAccessibleName(_NAMES[kind])
        self.setFixedSize(40, 30)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)            # a click leaves no focus edge behind

    def set_restores(self, restores: bool) -> None:
        if restores != self.restores:
            self.restores = restores
            self.setAccessibleName("Restore" if restores else _NAMES[self._kind])
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        paint_window_button(painter, self.width(), self.height(), self._kind, over=self.underMouse(),
                            pressed=self.isDown(), focused=self.hasFocus(), restores=self.restores)
        painter.end()


__all__ = ["WindowButton", "fill_role", "into_device_pixels", "material_box", "paint_focus_edge",
           "paint_window_button"]
