"""A page stack as tall as the page it shows.

``QStackedWidget`` measures its largest page whatever it shows (its layout decides, so overriding the widget's hints
does nothing): in a scroll area every short page scrolled into nothing. A box layout skips hidden widgets, so here the
pages sit in one and only the current page is visible.
"""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ui.settings_unseen import show_page


class CurrentPageStack(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._current: QWidget | None = None

    def addWidget(self, page: QWidget) -> None:
        """Add a page; the first one shows, as in ``QStackedWidget``."""
        if self._current is None:
            self._current = page
        else:
            show_page(page, False)
        self.layout().addWidget(page)

    def currentWidget(self) -> QWidget | None:
        return self._current

    def setCurrentWidget(self, page: QWidget) -> None:
        if page is self._current:
            return
        if self.layout().indexOf(page) < 0:
            raise ValueError("the page was never added to this stack")
        previous, self._current = self._current, page
        if previous is not None:
            show_page(previous, False)
        show_page(page, True)


__all__ = ["CurrentPageStack"]
