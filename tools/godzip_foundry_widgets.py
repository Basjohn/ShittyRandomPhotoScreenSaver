"""Small building blocks of GODZIP Foundry's pages: a grid that wraps, a page that scrolls, the launcher cards.

Nothing here knows the repository or starts anything; colours come from ``godzip_foundry_theme``'s style sheet by object
name.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)


def scrolling_page(page: QWidget) -> tuple[QScrollArea, QVBoxLayout]:
    """A scroll area over the page's own glass, and the column its panels go into. What does not fit is scrolled to; a
    plain column in a window lower than its content squeezed its rows into each other (operator, 24 Dec: "diagnostic
    flags are ALWAYS cut off weirdly")."""
    area = QScrollArea(page)
    area.setObjectName("foundryPage")
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName("foundryPageContent")
    column = QVBoxLayout(content)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(10)
    area.setWidget(content)
    return area, column


class WrapGrid(QWidget):
    """Cells of one width, as many beside each other as fit; the rows follow when the width changes."""

    def __init__(self, cell_width: int, *, columns: int = 4, spacing: tuple[int, int] = (10, 10),
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cell_width = cell_width
        self._most = columns
        self._cells: list[QWidget] = []
        self._columns = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(spacing[0])
        self._grid.setVerticalSpacing(spacing[1])

    @property
    def columns(self) -> int:
        return self._columns

    def add(self, cell: QWidget) -> None:
        self._cells.append(cell)
        self._columns = 0
        self._arrange()

    def clear(self) -> None:
        while self._grid.count():
            widget = self._grid.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._cells.clear()
        self._columns = 0

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """One column is wide enough, however many stand beside each other now: or the page could never get narrower."""
        return QSize(self._cell_width, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self) -> None:
        gap = self._grid.horizontalSpacing()
        columns = max(1, min(self._most, (self.width() + gap) // (self._cell_width + gap)))
        if columns == self._columns or not self._cells:
            return
        for old in range(self._columns):
            self._grid.setColumnStretch(old, 0)
        self._columns = columns
        for index, cell in enumerate(self._cells):
            self._grid.addWidget(cell, *divmod(index, columns))
        for column in range(columns):
            self._grid.setColumnStretch(column, 1)


class ElidedLabel(QLabel):
    """One line that loses its end (a path: its middle) where it does not fit; the whole text is its tooltip."""

    def __init__(self, text: str = "", *, elide: Qt.TextElideMode = Qt.TextElideMode.ElideRight) -> None:
        super().__init__()
        self._elide = elide
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.show_text(text)

    def show_text(self, text: str) -> None:
        self._whole = text
        self.setToolTip(text)
        self._fit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._fit()

    def _fit(self) -> None:
        room = max(0, self.contentsRect().width())
        self.setText(self.fontMetrics().elidedText(self._whole, self._elide, room))


class FlagItem(QWidget):
    """A switch of the app's command line with what it does under it; a click on either ticks it."""

    def __init__(self, flag: str, about: str) -> None:
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.check = QCheckBox(flag)
        self.check.setObjectName("runFlag")
        self.check.setToolTip(about)
        column.addWidget(self.check)
        self.about = ElidedLabel(about)
        self.about.setObjectName("runFlagAbout")
        self.about.setContentsMargins(28, 0, 0, 0)               # under the name, beside the round tick
        column.addWidget(self.about)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.check.toggle()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class LauncherCard(QPushButton):
    """One tool: its name, what it is for and the exact command behind it. A click starts it, the small button copies."""

    copied = Signal(str)

    def __init__(self, title: str, about: str, command: str) -> None:
        super().__init__()
        self.command = command
        self.setObjectName("launcherCard")
        self.setAccessibleName(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{about}\n\n{command}")
        row = QHBoxLayout(self)
        row.setContentsMargins(13, 8, 8, 8)
        row.setSpacing(6)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        row.addLayout(texts, 1)
        for text, name in ((title, "launcherTitle"), (about, "launcherAbout")):
            label = ElidedLabel(text)
            label.setObjectName(name)
            label.setToolTip("")
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            texts.addWidget(label)
        self.copy_button = QPushButton("Copy")
        self.copy_button.setObjectName("launcherCopy")
        self.copy_button.setToolTip(f"Copy the command:\n{command}")
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.clicked.connect(lambda: self.copied.emit(self.command))
        row.addWidget(self.copy_button, 0, Qt.AlignmentFlag.AlignVCenter)


class PathLink(QPushButton):
    """A folder's path as a link that opens it; a long path loses its middle, never its end."""

    def __init__(self, path: str, tooltip: str) -> None:
        super().__init__()
        self._path = path
        self.setObjectName("pathLink")
        self.setAccessibleName(path)
        self.setToolTip(f"{tooltip}\n{path}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setText(path)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self._path) + 10, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(90, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(self._path, Qt.TextElideMode.ElideMiddle, max(0, self.width() - 6)))
