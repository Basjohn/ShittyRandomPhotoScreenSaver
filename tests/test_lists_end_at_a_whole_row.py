"""The theme list and Guided Setup's lists in columns never end in a sliver of a cut-off row, whatever their height."""
from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidgetItem

from tests._invisible_windows import keep_off_screen
from ui.appearance_catalog import BUILTIN_APPEARANCE
from ui.onboarding.common import CheckList
from ui.widgets.theme_list import ThemeListWidget


def _themes(filled_first: bool):
    rows = ThemeListWidget()

    def fill():
        for index in range(40):
            rows.add_theme_item(QListWidgetItem(f"Theme {index}"), BUILTIN_APPEARANCE)
    return rows, fill, filled_first


def _checks(_filled_first: bool):
    rows = CheckList(columns=3, row_height=40)

    def fill():
        for index in range(40):
            item = QListWidgetItem(f"Choice {index}")
            item.setCheckState(Qt.CheckState.Checked)
            rows.addItem(item)
    return rows, fill, True


@pytest.mark.parametrize("make", (_themes, _checks))
@pytest.mark.parametrize("filled_first", (True, False))
def test_whole_rows_fill_the_list_at_every_height(qt_app, make, filled_first):
    rows, fill, first = make(filled_first)
    if first:
        fill()
    keep_off_screen(rows)
    rows.resize(600, 300)
    rows.show()
    try:
        if not first:
            fill()
        heights = set()
        for height in (300, 311, 322, 333, 344, 287, 300):
            rows.resize(600, height)
            for _ in range(3):
                qt_app.processEvents()
            room, row = rows.viewport().height(), rows.visualItemRect(rows.item(0)).height()
            assert room % row == 0, (height, room, row)
            shown = room // row
            assert rows.viewportMargins().bottom() < shown          # not even one pixel a row was left over
            assert rows.verticalScrollBar().maximum() > 0
            heights.add(row)
        assert len(heights) > 1 and max(heights) < 1.2 * min(heights)       # shared out, not stretched
    finally:
        rows.close()
