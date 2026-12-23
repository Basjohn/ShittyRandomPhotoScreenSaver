"""Draw boxes round the faces and figures of a wallpaper with the mouse: the Showcase page's "Mark the subject".

The picture is shown as Fill shows it on a 16:9 display, with the slide's cards as faint outlines. Dragging on the picture
draws a box of the chosen kind; a click on a box picks it, Delete or ``Remove the box`` takes it away. ``Done`` hands the boxes
over (``tools/showcase_subjects.py`` keeps them and says what they forbid), also when there are none: then the wallpaper
counts as looked at, with nobody in it.
"""
from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from tools.showcase_subjects import Box

COLOURS = {"face": QColor("#ffb45c"), "figure": QColor("#6fc3ff"), "writing": QColor("#7ddc9a")}
#: A drag shorter than this (of the picture's width) is a click.
SMALLEST = 0.012


class _Canvas(QWidget):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.kind = "face"
        self.boxes: list[Box] = []
        self.picked: int | None = None
        self._picture, self._cards = QImage(), []
        self._from: QPointF | None = None
        self._to: QPointF | None = None

    def show_picture(self, picture: QImage, boxes: Sequence[Box], cards: Sequence[tuple[float, float, float, float]]) -> None:
        self._picture, self.boxes, self._cards = picture, list(boxes), list(cards)
        self.picked = self._from = self._to = None
        self.update()

    def area(self) -> QRectF:
        """Where the picture stands: 16:9, as large as fits, in the middle."""
        width = min(self.width(), self.height() * 16 / 9)
        height = width * 9 / 16
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def _at(self, point: QPointF) -> QPointF:
        area = self.area()
        return QPointF(min(1.0, max(0.0, (point.x() - area.x()) / area.width())),
                       min(1.0, max(0.0, (point.y() - area.y()) / area.height())))

    def _on(self, left: float, top: float, right: float, bottom: float) -> QRectF:
        area = self.area()
        return QRectF(area.x() + left * area.width(), area.y() + top * area.height(),
                      (right - left) * area.width(), (bottom - top) * area.height())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._from = self._to = self._at(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._from is not None:
            self._to = self._at(event.position())
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._from is None or event.button() != Qt.MouseButton.LeftButton:
            return
        start, end = self._from, self._at(event.position())
        self._from = self._to = None
        left, right = sorted((start.x(), end.x()))
        top, bottom = sorted((start.y(), end.y()))
        if right - left >= SMALLEST and bottom - top >= SMALLEST:
            self.boxes.append(Box(self.kind, left, top, right, bottom))
            self.picked = len(self.boxes) - 1
            self.changed.emit()
        else:                                                 # the smallest box under the mouse
            under = [number for number, box in enumerate(self.boxes)
                     if box.left <= end.x() <= box.right and box.top <= end.y() <= box.bottom]
            self.picked = min(under, key=lambda number: self.boxes[number].area) if under else None
            self.changed.emit()
        self.update()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.remove()
            return
        super().keyPressEvent(event)

    def remove(self) -> None:
        if self.picked is not None:
            self.boxes.pop(self.picked)
            self.picked = None
            self.changed.emit()
            self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if not self._picture.isNull():
            painter.drawImage(self.area(), self._picture)
        painter.setPen(QPen(QColor(255, 255, 255, 110), 1, Qt.PenStyle.DashLine))
        painter.setBrush(QColor(10, 14, 22, 70))
        for left, top, width, height in self._cards:
            painter.drawRoundedRect(self._on(left, top, left + width, top + height), 5, 5)
        for number, box in enumerate(self.boxes):
            self._draw(painter, box.kind, self._on(box.left, box.top, box.right, box.bottom), number == self.picked)
        if self._from is not None and self._to is not None:
            left, right = sorted((self._from.x(), self._to.x()))
            top, bottom = sorted((self._from.y(), self._to.y()))
            self._draw(painter, self.kind, self._on(left, top, right, bottom), True)

    @staticmethod
    def _draw(painter: QPainter, kind: str, rect: QRectF, strong: bool) -> None:
        colour = COLOURS[kind]
        painter.setPen(QPen(colour, 3 if strong else 2))
        painter.setBrush(QColor(colour.red(), colour.green(), colour.blue(), 60 if strong else 28))
        painter.drawRect(rect)
        painter.drawText(rect.adjusted(6, 4, -4, -4), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop), kind)


class SubjectEditor(QWidget):
    """The canvas with its buttons; ``done`` carries the boxes, ``left`` says nothing is to change."""

    done = Signal(list)
    left = Signal()

    def __init__(self) -> None:
        super().__init__()
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        self.canvas = _Canvas()
        rows.addWidget(self.canvas, 1)
        line = QHBoxLayout()
        line.addWidget(QLabel("Draw round"))
        self.kinds = QButtonGroup(self)
        self.kind_btns: dict[str, QPushButton] = {}
        for kind, label, tip in (("face", "Face", "No card and no clock may lie on it"),
                                 ("figure", "Figure", "A person, an animal, a sign that belongs to the scene: no clock on it, "
                                                      "and it stays in one piece and mostly visible"),
                                 ("writing", "Writing", "A web address, a title, a signature: this wallpaper is not proposed "
                                                        "again, but it can still be chosen")):
            button = self.kind_btns[kind] = QPushButton(label)
            button.setObjectName(kind)                        # in the colour of its boxes: a choice, not an answer
            button.setCheckable(True)
            button.setToolTip(tip)
            button.clicked.connect(lambda _checked=False, kind=kind: setattr(self.canvas, "kind", kind))
            self.kinds.addButton(button)
            line.addWidget(button)
        self.kind_btns["face"].setChecked(True)
        self.remove_btn = QPushButton("Remove the box")
        self.remove_btn.clicked.connect(self.canvas.remove)
        line.addSpacing(14)
        line.addWidget(self.remove_btn)
        hint = QLabel("Drag a box on the picture · click one to pick it")
        hint.setObjectName("muted")
        line.addWidget(hint, 1)
        self.leave_btn = QPushButton("Leave as it was")
        self.leave_btn.clicked.connect(self.left)
        self.done_btn = QPushButton("Done")
        self.done_btn.setObjectName("primary")
        self.done_btn.clicked.connect(lambda: self.done.emit(list(self.canvas.boxes)))
        line.addWidget(self.leave_btn)
        line.addWidget(self.done_btn)
        rows.addLayout(line)
        self.canvas.changed.connect(self._settle)
        self._settle()

    def open(self, picture: QImage, boxes: Sequence[Box], cards: Sequence[tuple[float, float, float, float]]) -> None:
        self.canvas.show_picture(picture, boxes, cards)
        self._settle()
        self.canvas.setFocus()

    def _settle(self) -> None:
        self.remove_btn.setEnabled(self.canvas.picked is not None)
        self.done_btn.setText("Done" if self.canvas.boxes else "Nobody in it")
