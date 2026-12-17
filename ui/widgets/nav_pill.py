"""The checkable pill of Settings' sub-navigation."""
from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QPushButton, QWidget

#: The selected pill's font as the shared style writes it (``shared_styles.NAV_TAB_FONT_STYLE_ACTIVE``).
_SELECTED_WEIGHT, _SELECTED_SPACING = QFont.Weight.Bold, 0.5


class NavPill(QPushButton):
    """Wide enough for its label in the selected, bolder font: Qt measures a button in its plain font, so a pill with a
    long label lost its first and last letters while it was selected."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)

    def sizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        selected = QFont(self.font())
        selected.setWeight(_SELECTED_WEIGHT)
        selected.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, _SELECTED_SPACING)
        text = self.text()
        extra = QFontMetrics(selected).horizontalAdvance(text) - self.fontMetrics().horizontalAdvance(text)
        return QSize(hint.width() + max(0, extra), hint.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()


__all__ = ["NavPill"]
