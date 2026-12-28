"""Every page of Settings stands in one frame: its title at one place, its pills of one size, its boxes between the same
edges with room for their shadows, and nothing moves sideways when there is something to scroll (operator, 28 Dec: "Pill
alignment and material would also be good to have inside each tab page. Alignment in general and good use of space is
always a win.")."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QGroupBox, QLabel, QScrollArea, QWidget

from ui.tabs.page_frame import CAST_ROOM, PAGE_MARGIN, PageBar, build_page_frame, page_around
from ui.widgets.nav_pill import NavPill

TABS = ("sources", "display", "transitions", "widgets", "layout", "visualizers", "scene3d", "accessibility", "themes", "quick_start")


def _in(widget: QWidget, root: QWidget) -> tuple[int, int, int]:
    place = widget.mapTo(root, QPoint(0, 0))
    return place.x(), place.x() + widget.width(), place.y()


@pytest.fixture(scope="module")
def dialog(qt_app, tmp_path_factory):
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    settings = SettingsManager(application="page-frame", storage_base_dir=tmp_path_factory.mktemp("frame"))
    window = SettingsDialog(settings)
    window.resize(1300, 780)
    window.ensurePolished()
    try:
        yield window
    finally:
        window.deleteLater()


@pytest.mark.parametrize("key", TABS)
def test_a_page_stands_in_the_one_frame(dialog, key):
    dialog._switch_tab(dialog._tab_index_for_key(key))
    tab = dialog._tab_widgets[key]
    tab.grab()                                              # lays it out without a window
    QApplication.processEvents()
    tab.grab()
    scroll = tab.findChild(QScrollArea)
    assert isinstance(scroll.verticalScrollBar(), PageBar)
    assert not tab.styleSheet()                             # a sheet here styles the whole page once more at every theme
    content = scroll.widget()
    margins = content.layout().contentsMargins()
    assert (margins.left(), margins.top(), margins.right()) == (PAGE_MARGIN, PAGE_MARGIN, CAST_ROOM)
    title = next(label for label in content.findChildren(QLabel) if label.fontInfo().pixelSize() == 18)
    assert _in(title, content)[::2] == (PAGE_MARGIN, PAGE_MARGIN)
    pills = [pill for pill in content.findChildren(NavPill) if pill.isVisibleTo(content)]
    assert len({pill.height() for pill in pills}) <= 1
    right = content.width() - 2 * CAST_ROOM
    assert all(PAGE_MARGIN <= _in(pill, content)[0] and _in(pill, content)[1] <= right for pill in pills)
    if len({pill.y() for pill in pills}) > 1:               # a full row ends where the boxes do
        assert max(_in(pill, content)[1] for pill in pills) == right
    for box in content.findChildren(QGroupBox):
        outer = box.parentWidget()
        while outer is not content and not isinstance(outer, QGroupBox):
            outer = outer.parentWidget()
        if outer is content and box.isVisibleTo(content):
            assert _in(box, content)[:2] == (PAGE_MARGIN, right), box.title()


def test_a_page_is_as_wide_with_something_to_scroll_as_without(qt_app):
    tab = QWidget()
    scroll, layout = build_page_frame(tab, "Title", "Words")
    tall = QWidget()
    layout.addWidget(tall)
    tab.resize(600, 300)
    widths = []
    for height in (20, 900):
        tall.setFixedHeight(height)
        tab.grab()
        QApplication.processEvents()
        tab.grab()
        widths.append((scroll.widget().width(), scroll.verticalScrollBar().maximum() > 0))
    assert widths[0][0] == widths[1][0] and [scrolls for _width, scrolls in widths] == [False, True]
    tab.deleteLater()


def test_what_holds_a_box_has_room_for_its_shadow_before_it_is_styled(qt_app):
    page = page_around(QGroupBox("One"))
    margins = page.layout().contentsMargins()
    assert (margins.left(), margins.right(), margins.bottom()) == (0, CAST_ROOM, CAST_ROOM)
    page.deleteLater()


def test_the_words_beside_a_heading_go_where_it_goes(qt_app):
    from PySide6.QtWidgets import QVBoxLayout

    from ui.tabs.shared_styles import build_bucket_toggle

    host = QWidget()
    toggle, _body, _rows = build_bucket_toggle(QVBoxLayout(host), "Layout", words="Font, Margin")
    words = next(label for label in host.findChildren(QLabel) if label.text() == "Font, Margin")
    assert words.isVisibleTo(host) and toggle.accessibleDescription() == "Font, Margin"
    host.resize(900, 200)

    def place() -> int:
        host.grab(), host.grab()                            # laid out without a window
        return toggle.mapTo(host, QPoint(0, 0)).x()

    closed = place()
    toggle.setChecked(True)
    assert not words.isVisibleTo(host) and place() == closed    # not in the middle of the row its words have left
    toggle.setChecked(False)
    toggle.setVisible(False)
    assert not words.isVisibleTo(host)
    host.deleteLater()


def test_the_words_of_a_heading_come_back_when_another_one_closes_it(qt_app):
    from ui.tabs.shared_styles import build_bucket_toggle, set_bucket_toggle_checked

    host = QWidget()
    rows = QVBoxLayout(host)
    headings = [build_bucket_toggle(rows, title, words=f"In {title}")[0] for title in ("One", "Two")]

    def seen() -> list[str]:
        return [label.text() for label in host.findChildren(QLabel) if label.isVisibleTo(host) and label.text().startswith("In ")]

    headings[0].click()
    assert headings[0].isChecked() and seen() == ["In Two"]
    headings[1].click()
    assert not headings[0].isChecked() and seen() == ["In One"]
    set_bucket_toggle_checked(headings[1], False)
    assert seen() == ["In One", "In Two"]
    host.deleteLater()


def test_a_heading_names_what_is_in_it():
    from core.settings.controls import names_beside
    from core.settings.widget_settings import WIDGET_SETTINGS, Folded, words_of

    assert names_beside(["Show Album:", "Album", "Enable Mute", "Details (Rain)", ""]) == "Album, Mute, Details"
    assert names_beside(map(str, range(9))) == "0, 1, 2, 3, 4, 5 and more"
    for spec in WIDGET_SETTINGS.values():
        for row in spec.rows:
            if isinstance(row, Folded):
                assert words_of(row) and row.title != words_of(row), (spec.widget_id, row.title)


def test_a_pill_has_room_for_its_chosen_name_and_the_dot_behind_it(qt_app, monkeypatch):
    from PySide6.QtGui import QFontMetrics

    from ui.theme_typography import selected_tab_font
    from ui.widgets import nav_pill

    pill = NavPill("Waveform Ribbon")
    pill.ensurePolished()
    name = QFontMetrics(selected_tab_font(pill.font())).horizontalAdvance(pill.text())
    assert name > pill.fontMetrics().horizontalAdvance(pill.text()) and pill.sizeHint().width() >= name
    dots = []
    monkeypatch.setattr(nav_pill, "paint_marker_dot", lambda _painter, x, _y, _ink: dots.append(x))
    pill.set_marked(True)
    pill.setChecked(True)
    pill.resize(pill.sizeHint())
    pill.grab()
    assert dots[-1] >= pill.width() / 2 + name / 2 - 1
    pill.deleteLater()
