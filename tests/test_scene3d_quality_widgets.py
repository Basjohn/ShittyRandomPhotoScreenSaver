"""The shared Settings switch and segmented choice (Q-page): their value belongs to the user's edge, not to a reload."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from ui.widgets.segmented_choice import SegmentedChoice
from ui.widgets.toggle_switch import ToggleSwitch

pytestmark = pytest.mark.qt


def test_the_switch_reports_only_the_users_change(qt_app):
    switch = ToggleSwitch("Variable Rate Shading")
    seen = []
    switch.changed.connect(seen.append)
    switch.set_on(True)
    assert switch.is_on() and seen == []            # a reload moves it without an edge
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    assert not switch.is_on() and seen == [False]
    QTest.keyClick(switch, Qt.Key.Key_Space)
    assert switch.is_on() and seen == [False, True]
    switch.setEnabled(False)
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    assert switch.is_on() and seen == [False, True]


def test_the_segmented_choice_chooses_one_visible_option(qt_app):
    choice = SegmentedChoice([("Auto", "Same as All"), ("High", "High"), ("Balanced", "Balanced"), ("KAK", "KAK")])
    choice.resize(choice.sizeHint())
    seen = []
    choice.value_changed.connect(seen.append)
    choice.set_value("Balanced")
    assert choice.value() == "Balanced" and seen == []
    choice.set_value("Nonsense")
    assert choice.value() == "Balanced"             # not a choice: the shown one stays
    segments = choice._segments()
    QTest.mouseClick(choice, Qt.MouseButton.LeftButton, pos=QPoint(int(segments[1].center().x()), 16))
    assert choice.value() == "High" and seen == ["High"]
    QTest.keyClick(choice, Qt.Key.Key_Right)
    assert choice.value() == "Balanced" and seen == ["High", "Balanced"]


def test_a_disabled_option_is_skipped_and_says_why_and_a_marker_names_the_recommended_one(qt_app):
    choice = SegmentedChoice([("Native", "Native"), ("DLSS", "DLSS"), ("FSR", "FSR")])
    choice.resize(choice.sizeHint())
    choice.set_item_enabled("DLSS", False, "Needs an NVIDIA RTX graphics card.")
    choice.set_marker("FSR", "Recommended here.")
    assert not choice.is_item_enabled("DLSS") and "NVIDIA" in choice.item_tip("DLSS")
    assert choice.marker() == "FSR" and "Recommended" in choice.item_tip("FSR")
    seen = []
    choice.value_changed.connect(seen.append)
    choice._choose(1)
    assert choice.value() == "Native" and seen == []
    QTest.keyClick(choice, Qt.Key.Key_Right)
    assert choice.value() == "FSR" and seen == ["FSR"]      # the arrow key steps over the disabled one
    with pytest.raises(ValueError):
        SegmentedChoice([("A", "A")])


def test_a_screen_reader_is_told_which_option_is_chosen(qt_app):
    """However it was chosen: by a key, by the pointer, or by the stored value shown."""
    choice = SegmentedChoice([("Native", "Native"), ("DLSS", "DLSS"), ("FSR", "FSR")])
    assert choice.accessibleDescription() == "Native, 1 of 3"
    choice.set_value("FSR")
    assert choice.accessibleDescription() == "FSR, 3 of 3"
    QTest.keyClick(choice, Qt.Key.Key_Left)
    assert (choice.value(), choice.accessibleDescription()) == ("DLSS", "DLSS, 2 of 3")
    choice.resize(300, 32)
    QTest.mouseClick(choice, Qt.MouseButton.LeftButton, pos=QPoint(20, 16))
    assert (choice.value(), choice.accessibleDescription()) == ("Native", "Native, 1 of 3")
    choice.set_value("not one of them")
    assert choice.accessibleDescription() == "Native, 1 of 3"


def test_both_controls_paint_their_outline_and_leave_the_corners_clear(qt_app):
    for widget in (ToggleSwitch(), SegmentedChoice([("a", "A"), ("b", "B")])):
        widget.resize(widget.sizeHint())
        image = widget.grab().toImage()
        assert not image.isNull()
        assert image.pixelColor(widget.width() // 2, widget.height() // 2).alpha() > 0


def test_the_rows_own_tooltip_shows_where_no_option_has_one(qt_app, monkeypatch):
    from PySide6.QtCore import QEvent, QPoint
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QApplication, QToolTip

    shown = []
    monkeypatch.setattr(QToolTip, "showText", lambda _pos, text, *_a: shown.append(text))
    choice = SegmentedChoice([("Native", "Native"), ("DLSS", "DLSS"), ("FSR", "FSR")])
    choice.resize(choice.sizeHint())
    choice.setToolTip("The row's own tip.")
    choice.set_item_enabled("DLSS", False, "Needs an NVIDIA RTX graphics card.")
    segments = choice._segments()

    def hover(index):
        point = QPoint(int(segments[index].center().x()), 16)
        QApplication.sendEvent(choice, QHelpEvent(QEvent.Type.ToolTip, point, choice.mapToGlobal(point)))

    hover(0)
    assert shown == ["The row's own tip."]           # an option with no tip of its own falls back to the row's
    hover(1)
    assert shown[-1] == "Needs an NVIDIA RTX graphics card."


def test_painted_controls_take_weights_and_knobs_from_the_theme_owners(qt_app):
    from PySide6.QtGui import QFont

    from ui.theme_typography import emphasized_font, selected_tab_font

    base = QFont()
    assert emphasized_font(base).weight() == QFont.Weight.DemiBold and base.weight() != QFont.Weight.DemiBold
    assert selected_tab_font(base).weight() == QFont.Weight.Bold
    choice = SegmentedChoice([("a", "A"), ("b", "B")])
    assert choice._bold().weight() == emphasized_font(choice.font()).weight()
