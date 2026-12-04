"""The shared two-line toggle button of the theme pages.

One checkable button whose label is two centred lines ("Borderless" over "Settings"; "Borderless" over "Widgets"),
styled by the one shared ``THEME_TWO_LINE_BUTTON_STYLE`` through the shared-style binding, so it follows the active
Settings theme live. Its accessible name is the two lines read as one phrase.
"""
from __future__ import annotations

from PySide6.QtWidgets import QPushButton, QWidget

from ui.tabs import shared_styles


class TwoLineButton(QPushButton):
    def __init__(self, first: str, second: str, parent: QWidget | None = None) -> None:
        super().__init__(f"{first}\n{second}", parent)
        self._lines = (first, second)
        self.setCheckable(True)
        self.setAccessibleName(f"{first} {second}")
        shared_styles.bind_shared_styles(self, "THEME_TWO_LINE_BUTTON_STYLE", base_style="")

    def lines(self) -> tuple[str, str]:
        return self._lines
