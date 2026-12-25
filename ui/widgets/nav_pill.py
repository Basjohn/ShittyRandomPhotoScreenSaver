"""The checkable pills of Settings' sub-navigation."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import QPushButton, QWidget

from ui.theme_typography import selected_tab_font
from ui.widgets.continuous_border import theme_color
from ui.widgets.segmented_choice import mode_ink, paint_marker_dot


class NavPill(QPushButton):
    """Wide enough for its label in the selected, bolder font: Qt measures a button in its plain font, so a pill with a
    long label lost its first and last letters while it was selected."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)

    def sizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        selected = selected_tab_font(self.font())
        text = self.text()
        extra = QFontMetrics(selected).horizontalAdvance(text) - self.fontMetrics().horizontalAdvance(text)
        return QSize(hint.width() + max(0, extra), hint.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()


class ModePill(QPushButton):
    """A pill in the mode controls' style (``MODE_TOGGLE_BUTTON_STYLE``) that can carry the house's marker, the dot after
    its name (the segmented choice's), in the ink its name has. The dot sits in the pill's own padding: marking a pill
    moves nothing."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self._marked = False

    def marked(self) -> bool:
        return self._marked

    def set_marked(self, marked: bool) -> None:
        if bool(marked) != self._marked:
            self._marked = bool(marked)
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self._marked:
            return
        if not self.isEnabled():
            ink = theme_color("control.mode.disabled_text")
        elif self.isChecked() or self.underMouse():
            ink = mode_ink("checked" if self.isChecked() else "hover")
        else:
            ink = theme_color("control.mode.text")
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle = QRectF(self.rect()).center()
        paint_marker_dot(painter, middle.x() + self.fontMetrics().horizontalAdvance(self.text()) / 2.0, middle.y(), ink)
        painter.end()


__all__ = ["ModePill", "NavPill"]
