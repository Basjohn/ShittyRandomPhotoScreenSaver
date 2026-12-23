"""Layout-owned connector rails for the children of a Settings disclosure.

The QWidget/layout tree is the hierarchy. In particular, a nested bucket's
header is a child here, but its body paints its own descendants. No registration
or copy of the settings schema is needed, including for lazily added controls.
"""
from __future__ import annotations

from collections.abc import Iterator

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QLabel, QLayout, QLayoutItem, QSizePolicy, QVBoxLayout, QWidget

from ui.settings_theme_runtime import get_active_settings_theme


BUCKET_CHILD_INDENT = 18  # logical pixels; one shared gutter per hierarchy level
RAIL_AT = 4               # where the rail stands in that gutter
BRANCH_CLEARANCE = 7      # between a branch and the words it leads to: touching them, it read as a minus sign


def _rail_pen() -> QPen:
    color = QColor(*get_active_settings_theme().bucket_rail_color().as_tuple())
    color.setAlphaF(color.alphaF() * 0.42)
    pen = QPen(color, 1.0)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    return pen


class RailLine(QWidget):
    """One thin line in the rails' colour: upright between two lists that stand side by side, level from a name to what
    belongs to it in the next column. It takes the room its layout has left."""

    def __init__(self, orientation: Qt.Orientation, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        grow, thin = QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        self._level = orientation == Qt.Orientation.Horizontal
        self.setSizePolicy(*((grow, thin) if self._level else (thin, grow)))
        (self.setFixedHeight if self._level else self.setFixedWidth)(1)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setPen(_rail_pen())
        painter.drawLine(QPointF(0.5, 0.5), QPointF(self.width() - 0.5, 0.5) if self._level
                         else QPointF(0.5, self.height() - 0.5))
        painter.end()


def _items(layout: QLayout) -> list[QLayoutItem]:
    return [layout.itemAt(index) for index in range(layout.count())]


def _first_visible_widget(items: list[QLayoutItem], owner: QWidget, *, words: bool = False) -> QWidget | None:
    """Find the leading visible label/control, without entering a child bucket (``words``: explanatory text counts)."""
    for item in items:
        widget = item.widget()
        if widget is not None:
            if (isinstance(widget, BucketTreeBody) or not widget.isVisibleTo(owner)
                    or (widget.property("settingsAnnotation") and not words)):
                continue
            if isinstance(widget, QLabel) and not widget.text() and widget.pixmap().isNull():
                continue  # empty alignment placeholders are not visible controls
            inner = widget.layout()
            if inner is not None:
                leading = _first_visible_widget(_items(inner), owner, words=words)
                if leading is not None:
                    return leading
                continue
            return widget
        inner = item.layout()
        if inner is not None:
            leading = _first_visible_widget(_items(inner), owner, words=words)
            if leading is not None:
                return leading
    return None


def _row_start(items: list[QLayoutItem], owner: QWidget) -> QWidget | None:
    """Where one horizontal row begins, or None for a row that holds no control.

    A row's own label can carry a description style (Guided Setup's form rows, a status line before its button). It is
    still where the row begins: a rail that went on to the control ran straight through its words."""
    if _first_visible_widget(items, owner) is None:
        return None
    return _first_visible_widget(items, owner, words=True)


def _rows_of(layout: QLayout) -> Iterator[list[QLayoutItem]]:
    """The rows a layout shows: each row of a grid (check boxes in columns, a table), or the whole of any other. A grid
    row whose first place is empty has no start of its own at the rail."""
    if not isinstance(layout, QGridLayout):
        yield _items(layout)
        return
    for row in range(layout.rowCount()):
        first = layout.itemAtPosition(row, 0)
        if first is not None:
            yield [first]


def _row_widgets(layout: QLayout, owner: QWidget) -> Iterator[QWidget]:
    """Unwrap vertical grouping hosts, but preserve horizontal form rows.

    Settings uses both bare layouts and transparent QWidgets to group rows.
    Neither creates a hierarchy level. Only a bucket body owns descendants.
    """
    for index in range(layout.count()):
        item = layout.itemAt(index)
        widget = item.widget()
        if widget is not None:
            if (isinstance(widget, BucketTreeBody) or not widget.isVisibleTo(owner)
                    or widget.property("settingsAnnotation")):
                continue
            if isinstance(widget, QLabel) and not widget.text() and widget.pixmap().isNull():
                continue
            inner = widget.layout()
            if isinstance(inner, QVBoxLayout):
                yield from _row_widgets(inner, owner)
            elif inner is not None:
                yield from filter(None, (_row_start(row, owner) for row in _rows_of(inner)))
            else:
                yield widget
        else:
            inner = item.layout()
            if isinstance(inner, QVBoxLayout):
                yield from _row_widgets(inner, owner)
            elif inner is not None:
                yield from filter(None, (_row_start(row, owner) for row in _rows_of(inner)))


class BucketTreeBody(QWidget):
    """A normal bucket body with a subtle rail behind its immediate child rows.

    Layout requests already own insertion, conditions and disclosure reflow.
    They also invalidate this decoration; no child observers, timers, retained
    endpoints or geometry writes are involved. Paint only visits this level's
    layout items and the leading widget of each row, never descendant bodies.
    """

    def event(self, event) -> bool:  # type: ignore[override]
        handled = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest:
            self.update()
        return handled

    def branch_anchors(self) -> tuple[QPointF, ...]:
        """Current visible row/header starts in body-local logical coordinates."""
        layout = self.layout()
        if layout is None:
            return ()
        anchors = []
        for leading in _row_widgets(layout, self):
            if leading.width() <= 0 or leading.height() <= 0:
                continue
            origin = leading.mapTo(self, QPoint(0, 0))
            anchors.append(QPointF(origin.x(), origin.y() + leading.height() / 2.0))
        return tuple(anchors)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        anchors = self.branch_anchors()
        if not anchors:
            return
        # The endpoints always come from the actual widgets, including after resize/DPI/condition changes.
        rail_x = RAIL_AT + 0.5
        anchors = tuple(point for point in anchors if point.x() > rail_x + BRANCH_CLEARANCE)
        if not anchors:
            return
        path = QPainterPath(QPointF(rail_x, 0.0))
        path.lineTo(rail_x, max(point.y() for point in anchors))
        for point in anchors:
            path.moveTo(rail_x, point.y())
            path.lineTo(point.x() - BRANCH_CLEARANCE, point.y())
        painter = QPainter(self)
        painter.setClipRect(event.rect())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(_rail_pen())
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()
