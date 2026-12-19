"""The checkable pill of Settings' sub-navigation."""
from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QPushButton, QWidget

from ui.theme_typography import selected_tab_font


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


__all__ = ["NavPill"]
