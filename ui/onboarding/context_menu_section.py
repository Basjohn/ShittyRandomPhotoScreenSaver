"""Settings, Layout, Context Menu: which rows the saver's right-click menu holds, with the menu itself beside them.

The rows are ``core.settings.context_menu_rows``' table; the page keeps none of its own. What it shows is always the
stored value (``refresh``), and one click is one write of ``input.context_menu_hidden_rows``.
"""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, QSize
from PySide6.QtWidgets import QBoxLayout, QCheckBox, QFrame, QGroupBox, QHBoxLayout, QVBoxLayout, QWidget

from core.settings.context_menu_rows import (
    CONTEXT_MENU_SECTIONS,
    HIDDEN_ROWS_KEY,
    hidden_context_menu_rows,
    with_context_menu_row,
)
from rendering.quick.context_menu_facts import StoredContextMenu
from ui.onboarding.common import action, checkbox, text_label
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs.shared_styles import style_group_box
from ui.widgets.context_menu_preview import ContextMenuPreview

_COLUMN_GAP = 20


class _SectionLine(QFrame):
    """The menu's own separator between two groups of rows, in the page's border colour."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(1)

    def paintEvent(self, _event) -> None:
        from PySide6.QtGui import QColor, QPainter

        color = QColor(*get_active_settings_theme().color("panel.border").as_tuple())
        color.setAlpha(min(color.alpha(), 90))
        QPainter(self).fillRect(self.rect(), color)


class ContextMenuSection(QWidget):
    def __init__(self, settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.menu = StoredContextMenu()
        self.checks: dict[str, QCheckBox] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(text_label(
            "Choose what the right-click menu shows on the saver. Turning a row off only takes it out of the menu: "
            "its keys and glyphs still work."))

        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.columns.setSpacing(_COLUMN_GAP)
        layout.addLayout(self.columns)
        self._rows_group = QGroupBox("Menu Rows")
        style_group_box(self._rows_group)
        rows = QVBoxLayout(self._rows_group)
        rows.setContentsMargins(0, 12, 0, 0)
        rows.setSpacing(2)
        for index, section in enumerate(CONTEXT_MENU_SECTIONS):
            if index:
                rows.addWidget(_SectionLine())
            for row in section:
                check = checkbox(row.label)
                check.setToolTip(row.tip)
                check.toggled.connect(lambda shown, row_id=row.row_id: self._toggle(row_id, bool(shown)))
                self.checks[row.row_id] = check
                rows.addWidget(check)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 6, 0, 0)
        self.show_all = action("Show every row", self._show_every_row)
        buttons.addWidget(self.show_all)
        buttons.addStretch()
        rows.addLayout(buttons)
        rows.addStretch()
        self.columns.addWidget(self._rows_group, 2)

        preview_column = QVBoxLayout()
        preview_column.setSpacing(8)
        self.preview = ContextMenuPreview()
        preview_column.addWidget(self.preview)
        self.note = text_label("")
        preview_column.addWidget(self.note)
        preview_column.addStretch()
        self.columns.addLayout(preview_column, 3)

    def refresh(self) -> None:
        """Every circle, the preview and its note from the store."""
        hidden = hidden_context_menu_rows(self.settings.get(HIDDEN_ROWS_KEY))
        for row_id, check in self.checks.items():
            with QSignalBlocker(check):
                check.setChecked(row_id not in hidden)
        self.show_all.setEnabled(bool(hidden))
        menu = self.menu.read(self.settings)
        self.preview.set_entries(menu.entries)
        over_a_card = "card_settings" not in hidden
        if not menu.entries:
            note = ("Right-click opens this menu only over a card now, for that card's settings."
                    if over_a_card else "Right-click opens nothing now.") + " Esc still leaves the saver."
        elif menu.absent:
            note = "Not in the menu yet: " + "; ".join(f"{row.label} needs {row.needs}" for row in menu.absent) + "."
        else:
            note = "Point at a row to see its list."
        if menu.entries and over_a_card:
            note += " Over a card there is one more row, which opens that card's settings."
        self.note.setText(note)

    def _toggle(self, row_id: str, shown: bool) -> None:
        self.settings.set(HIDDEN_ROWS_KEY, with_context_menu_row(self.settings.get(HIDDEN_ROWS_KEY), row_id, shown))
        self.refresh()

    def _show_every_row(self) -> None:
        stored = self.settings.get(HIDDEN_ROWS_KEY)
        for row_id in self.checks:
            stored = with_context_menu_row(stored, row_id, True)
        self.settings.set(HIDDEN_ROWS_KEY, stored)
        self.refresh()

    def minimumSizeHint(self) -> QSize:
        """As narrow as the wider column: side by side, the two columns' sum would keep the page from ever stacking."""
        hint = super().minimumSizeHint()
        return QSize(max(self._rows_group.minimumSizeHint().width(), self.preview.minimumSizeHint().width()),
                     hint.height())

    def resizeEvent(self, event) -> None:
        """The preview stands beside the rows where both fit, under them otherwise."""
        super().resizeEvent(event)
        needed = self._rows_group.minimumSizeHint().width() + _COLUMN_GAP + self.preview.minimumSizeHint().width()
        direction = (QBoxLayout.Direction.LeftToRight if event.size().width() >= needed
                     else QBoxLayout.Direction.TopToBottom)
        if self.columns.direction() != direction:
            self.columns.setDirection(direction)


__all__ = ["ContextMenuSection"]
