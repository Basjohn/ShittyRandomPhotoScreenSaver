"""A painted, inert picture of the saver's right-click menu for Settings (Layout, Context Menu).

It is given the menu's own ``QuickContextMenuEntry`` rows, from the composition the saver uses, and paints them in the
active Widget Theme's menu palette (``project_quick_context_menu_palette``) with the measures of
``rendering/quick/qml/ContextMenu.qml``. Pointing at a row lights it, and pointing at a submenu row opens its list, as
the saver does. A click does nothing: the widget has no action to call. It holds no timer. Made with ``lit``, an action's
id, it is a still of its rows with that one lit (Guided Setup's Ready page).
"""
from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from rendering.quick.context_menu import (
    QuickContextMenuEntry,
    project_quick_context_menu_palette,
)
from rendering.quick.menu_icons import ICON_BOX, menu_icon_svg
from ui.settings_theme_runtime import get_active_settings_theme

_MENU_WIDTH, _ROW, _SEPARATOR = 292.0, 38.0, 7.0
_SUB_WIDTH, _SUB_ROW = 244.0, 34.0
_MARGIN = 20.0


def _menu_height(entries: Iterable[QuickContextMenuEntry]) -> float:
    return 16.0 + sum(_SEPARATOR if entry.kind == "separator" else _ROW for entry in entries)


@lru_cache(maxsize=64)
def _icon(name: str, ink: str, pixels: int) -> QImage:
    return QImage.fromData(menu_icon_svg(name, ink, pixels), "svg")


class ContextMenuPreview(QWidget):
    def __init__(self, parent: QWidget | None = None, *, lit: str = "") -> None:
        super().__init__(parent)
        self._lit = lit
        self._entries: tuple[QuickContextMenuEntry, ...] = ()
        self._room = 0.0                 # the tallest menu shown so far: turning rows off never moves the page
        self._hovered: int | None = None
        self._hovered_child: int | None = None
        self._open: int | None = None
        self.setMouseTracking(not lit)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAccessibleName("Context menu preview")

    @property
    def entries(self) -> tuple[QuickContextMenuEntry, ...]:
        return self._entries

    @property
    def open_submenu(self) -> QuickContextMenuEntry | None:
        return None if self._open is None else self._entries[self._open]

    def set_entries(self, entries: Iterable[QuickContextMenuEntry]) -> None:
        """Show ``entries``. The palette is read at each paint, so a theme change needs only ``update()``."""
        entries = tuple(entries)
        if entries != self._entries:
            self._entries = entries
            self._hovered_child = self._open = None
            self._hovered = next((i for i, entry in enumerate(entries) if self._lit and entry.action_id == self._lit), None)
            self._room = max(self._room, _menu_height(entries))
            self.setAccessibleDescription(", ".join(entry.label for entry in entries if entry.label))
            self.updateGeometry()
        self.update()

    # ----------------------------------------------------------------------------------------------- geometry
    def sizeHint(self) -> QSize:
        submenu = 0.0 if self._lit else _SUB_WIDTH
        return QSize(int(_MENU_WIDTH + submenu + 2 * _MARGIN), int(self._room + 2 * _MARGIN))

    def minimumSizeHint(self) -> QSize:
        """Room for an open list to leave the left two thirds of the menu's rows free to point at."""
        if self._lit:
            return self.sizeHint()
        return QSize(int(_MARGIN * 1.5 + _MENU_WIDTH * 2 / 3 + _SUB_WIDTH), int(self._room + 2 * _MARGIN))

    def _menu_rect(self) -> QRectF:
        return QRectF(_MARGIN, _MARGIN, _MENU_WIDTH, _menu_height(self._entries))

    def _row_rects(self) -> list[QRectF]:
        menu, rects = self._menu_rect(), []
        top = menu.top() + 8.0
        for entry in self._entries:
            height = _SEPARATOR if entry.kind == "separator" else _ROW
            rects.append(QRectF(menu.left() + 6.0, top, menu.width() - 12.0, height))
            top += height
        return rects

    def _shown_children(self) -> tuple[tuple[QuickContextMenuEntry, ...], int]:
        """The open submenu's rows that fit beside the menu, and how many do not (a display has more room)."""
        children = self.open_submenu.children if self.open_submenu is not None else ()
        room = int((self.height() - 2 * _MARGIN - 12.0) // _SUB_ROW)
        if len(children) <= room:
            return children, 0
        return children[:max(0, room - 1)], len(children) - max(0, room - 1)

    def _submenu_rect(self) -> QRectF:
        if self._open is None:
            return QRectF()
        children, more = self._shown_children()
        height = 12.0 + _SUB_ROW * (len(children) + bool(more))
        parent = self._row_rects()[self._open]
        left = min(parent.right() - 2.0, self.width() - _MARGIN / 2 - _SUB_WIDTH)
        top = max(_MARGIN, min(parent.top(), self.height() - _MARGIN - height))
        return QRectF(left, top, _SUB_WIDTH, height)

    # ----------------------------------------------------------------------------------------------- pointer
    def mouseMoveEvent(self, event) -> None:
        if self._lit:
            return
        position = QPointF(event.position())
        hovered, child, opened = None, None, self._open
        submenu = self._submenu_rect()
        if self._open is not None and submenu.contains(position):
            index = int((position.y() - submenu.top() - 6.0) // _SUB_ROW)
            children, _more = self._shown_children()
            child = index if 0 <= index < len(children) and children[index].enabled else None
        else:
            hovered = next((index for index, rect in enumerate(self._row_rects()) if rect.contains(position)
                            and self._entries[index].kind != "separator" and self._entries[index].enabled), None)
            opened = hovered if hovered is not None and self._entries[hovered].kind == "submenu" else None
        if (hovered, child, opened) != (self._hovered, self._hovered_child, self._open):
            self._hovered, self._hovered_child, self._open = hovered, child, opened
            self.update()

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        if self._lit:
            return
        self._hovered = self._hovered_child = self._open = None
        self.update()

    # ----------------------------------------------------------------------------------------------- painting
    @staticmethod
    def _font(pixels: int, weight: QFont.Weight) -> QFont:
        """The menu's text as the saver draws it: a light Widget Theme takes the stronger face (``ThemedText.qml``)."""
        from ui.theme_semantics import widget_theme_is_light
        from ui.theme_typography import light_palette_font
        from ui.widget_theme_active import get_active_widget_theme

        font = QFont("Jost")
        font.setPixelSize(pixels)
        font.setWeight(weight)
        return light_palette_font(font) if widget_theme_is_light(get_active_widget_theme()) else font

    @staticmethod
    def _circle(painter: QPainter, centre: QPointF, radius: float, border: QColor, fill: QColor | None) -> None:
        painter.setPen(QPen(border, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(centre, radius - 1.0, radius - 1.0)
        if fill is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawEllipse(centre, radius / 2, radius / 2)

    def _glyph(self, painter: QPainter, centre: QPointF, glyph: str, ink: QColor) -> None:
        """The icon ``glyph`` about ``centre``, on the screen's own pixels (``ContextMenu.qml``'s ``MenuGlyph``)."""
        ratio = self.devicePixelRatioF()
        left, top = (round((at - ICON_BOX / 2) * ratio) / ratio for at in (centre.x(), centre.y()))
        picture = _icon(glyph, ink.name(), round(ICON_BOX * ratio))
        opacity = painter.opacity()
        painter.setOpacity(opacity * ink.alphaF())
        painter.drawImage(QRectF(left, top, picture.width() / ratio, picture.height() / ratio), picture)
        painter.setOpacity(opacity)

    @staticmethod
    def _surface(painter: QPainter, rect: QRectF, radius: float, fill: QColor, border: QColor) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        for step in range(7, 0, -1):         # a soft cast, down and to the right
            painter.setBrush(QColor(0, 0, 0, 9))
            painter.drawRoundedRect(rect.translated(3.0, 3.0).adjusted(-step, -step, step, step),
                                    radius + step, radius + step)
        painter.setBrush(fill)
        painter.setPen(QPen(border, 3.0))
        painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1.5, radius - 1.5)

    def _stage(self, painter: QPainter) -> None:
        """A plain dusk behind the menu, standing for the picture on the display, framed as the page's panels are."""
        frame = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(frame, 12.0, 12.0)
        shade = QLinearGradient(frame.topLeft(), frame.bottomRight())
        shade.setColorAt(0.0, QColor(62, 84, 112))
        shade.setColorAt(0.55, QColor(44, 58, 82))
        shade.setColorAt(1.0, QColor(92, 78, 96))
        painter.fillPath(path, shade)
        painter.setPen(QPen(QColor(*get_active_settings_theme().color("panel.border").as_tuple()), 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self._stage(painter)
        if not self._entries:
            painter.setPen(QColor(255, 255, 255, 225))
            painter.setFont(self._font(15, QFont.Weight.DemiBold))
            painter.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, "No menu: every row is off")
            return
        style = project_quick_context_menu_palette()

        def color(rgba) -> QColor:
            return QColor(*rgba)

        self._surface(painter, self._menu_rect(), 10.0, color(style.menu_surface), color(style.menu_border))
        font, ink = self._font(14, QFont.Weight.DemiBold), color(style.menu_text)
        left_middle = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        for index, (entry, rect) in enumerate(zip(self._entries, self._row_rects())):
            if entry.kind == "separator":
                painter.setPen(QPen(color(style.menu_separator), 1.0))
                middle = round(rect.center().y()) + 0.5
                painter.drawLine(QPointF(rect.left() + 12.0, middle), QPointF(rect.right() - 12.0, middle))
                continue
            row = rect.adjusted(5.0, 3.0, -5.0, -3.0)
            painter.setOpacity(1.0 if entry.enabled else 0.45)
            if index == self._hovered or index == self._open:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color(style.menu_selected_surface))
                painter.drawRoundedRect(row, 6.0, 6.0)
            end = QPointF(row.right() - 18.0, row.center().y())          # a row's state, or its submenu's arrow
            if entry.kind in ("toggle", "choice"):
                self._circle(painter, end, 10.0, color(style.menu_indicator_border),
                             color(style.menu_indicator_fill) if entry.checked else None)
            elif entry.kind == "submenu":
                self._glyph(painter, end, "submenu", ink)
            if entry.glyph:
                self._glyph(painter, QPointF(row.left() + 19.0, row.center().y()), entry.glyph, ink)
            painter.setPen(ink)
            painter.setFont(font)
            left, right = row.left() + 37.0, row.right() - 34.0
            painter.drawText(QRectF(left, row.top(), right - left, row.height()), left_middle,
                             QFontMetricsF(font).elidedText(entry.label, Qt.TextElideMode.ElideRight, right - left))
        painter.setOpacity(1.0)
        if self._open is not None:
            self._paint_submenu(painter, style, color)

    def _paint_submenu(self, painter: QPainter, style, color) -> None:
        rect = self._submenu_rect()
        surface = color(style.submenu_surface)
        self._surface(painter, rect, 8.0, surface, color(style.submenu_border))
        children, more = self._shown_children()
        left_middle = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        for index, child in enumerate(children):
            row = QRectF(rect.left() + 4.0, rect.top() + 6.0 + index * _SUB_ROW, rect.width() - 8.0, _SUB_ROW)
            painter.setOpacity(1.0 if child.enabled else 0.45)
            fill = (style.submenu_selected_surface if index == self._hovered_child
                    else style.submenu_checked_surface if child.checked else None)
            if fill is not None:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color(fill))
                painter.drawRoundedRect(row, 4.0, 4.0)
            if child.kind != "action":
                self._circle(painter, QPointF(row.left() + 15.0, row.center().y()), 9.0,
                             color(style.submenu_indicator_border),
                             color(style.submenu_indicator_fill) if child.checked else None)
            font = self._font(13, QFont.Weight.Bold if child.checked else QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(color(style.submenu_checked_text if child.checked else style.submenu_text))
            if child.glyph:
                self._glyph(painter, QPointF(row.left() + 15.0, row.center().y()), child.glyph, color(style.submenu_text))
            text = QRectF(row.left() + 33.0, row.top(), row.width() - 41.0, row.height())
            painter.drawText(text, left_middle,
                             QFontMetricsF(font).elidedText(child.label, Qt.TextElideMode.ElideRight, text.width()))
        painter.setOpacity(1.0)
        if more:
            row = QRectF(rect.left() + 37.0, rect.top() + 6.0 + len(children) * _SUB_ROW, rect.width() - 45.0, _SUB_ROW)
            painter.setFont(self._font(13, QFont.Weight.DemiBold))
            painter.setPen(color(style.submenu_text))
            painter.drawText(row, left_middle, f"and {more} more")


__all__ = ["ContextMenuPreview"]
