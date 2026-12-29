"""Settings' search box (``ui/settings_search.py``): a word finds a setting, and choosing it leads to the control with its
folds open, or to what keeps the control out of sight. It passes the gates and writes no setting.

The words are taken from the pages and the declarations themselves; no wording, count or default is asserted.
"""
from __future__ import annotations

from copy import deepcopy

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.settings.capability_activation import set_widget_family_activated
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import thaw
from core.settings.widget_family_catalog import get_widget_family_descriptors
from ui.settings_reading_order import goes_by

pytestmark = pytest.mark.qt


@pytest.fixture
def manager(tmp_path):
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="settings_search", storage_base_dir=tmp_path)
    widgets = thaw(manager.get("widgets"))
    for family in get_widget_family_descriptors():
        widgets = set_widget_family_activated(widgets, family.family_id, True)
    manager.set("widgets", widgets)
    manager.set("sources.folders", [str(tmp_path)])
    yield manager
    assert manager.flush(timeout=5.0)


@pytest.fixture
def dialog(manager):
    from ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog(manager)
    QCoreApplication.processEvents()
    yield dialog
    dialog.close()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def _index(dialog, *tabs):
    """The box's index with ``tabs`` built and read, as it is once the typing rests."""
    box = dialog.search_box
    box._typed("a")
    box._letters += 1                           # nothing more is read behind the test
    for key in tabs:
        dialog._ensure_tab_built(dialog._tab_index_for_key(key))
        box._index.read(key)
    return box._index


def _stored(manager):
    """All settings but which page and which fold is open."""
    return {root: deepcopy(thaw(manager.get(root))) for root in
            ("widgets", "transitions", "display", "accessibility", "sources", "input", "timing", "scene3d", "appearance")}


def _shown_control(dialog, entry):
    tab = dialog.__dict__[f"{entry.target.tab}_tab"]
    control = entry.target.control(tab)
    return control is not None and control.isVisibleTo(tab)


def _in_sight(index, entries):
    now = index.standing()
    return [entry for entry in entries if index.governor(entry, now) is None and index.offered(entry)]


def test_a_word_of_every_top_page_finds_its_control_and_lands_on_it(dialog, manager):
    index = _index(dialog, *dialog._tab_keys)
    before = _stored(manager)
    for key in dialog._tab_keys:
        entries = _in_sight(index, [entry for entry in index.entries if entry.target.tab == key])
        entry = max(entries, key=lambda one: len(one.place))        # the deepest: in a fold where the page has one
        found, _more = index.find(f"{entry.label} {' '.join(entry.place)}", 100)
        assert entry in found, key
        assert dialog.search_box.go_to(entry)
        assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == key
        assert _shown_control(dialog, entry), (key, entry.label)
    assert _stored(manager) == before


def test_a_fold_on_the_way_opens(dialog):
    index = _index(dialog, "accessibility")
    page = dialog.accessibility_tab
    row = page._pause_controls["font_size"]
    assert not row.isVisibleTo(page)
    entry = next(one for one in index.entries if one.target.tab == "accessibility" and one.target.control(page) is row)
    assert dialog.search_box.go_to(entry)
    assert row.isVisibleTo(page)


def test_a_hidden_control_leads_to_what_governs_it_and_changes_nothing(dialog, manager):
    from core.settings.widget_settings import SYSTEM_STATS as spec
    widgets = thaw(manager.get("widgets"))
    widgets[spec.widget_id][spec.switch.key] = False
    manager.set("widgets", widgets)
    index = _index(dialog)
    entry = index._by_name[f"{spec.widget_id}.{spec.rows[0].rows[0].key}"]
    governor = index.governor(entry)
    assert spec.switch.text in governor.words
    before = _stored(manager)
    assert dialog.search_box.go_to(entry)
    tab = dialog.widgets_tab
    switch = getattr(tab, spec.control_attr(spec.switch.key))
    assert governor.target.control(tab) is switch and switch.isVisibleTo(tab) and not switch.isChecked()
    assert not entry.target.control(tab).isVisibleTo(tab)
    assert dialog.search_box._mark._control is switch
    assert _stored(manager) == before


def test_a_greyed_control_of_a_page_made_by_hand_leads_to_its_switch(dialog):
    index = _index(dialog, "accessibility")
    page = dialog.accessibility_tab
    page.pixel_shift_enabled.setChecked(False)
    entry = next(one for one in index.entries if one.target.tab == "accessibility"
                 and one.target.control(page) is page.pixel_shift_rate_slider)
    assert index.governor(entry).target.control(page) is page.pixel_shift_enabled
    page.pixel_shift_enabled.setChecked(True)
    assert index.governor(entry) is None


def test_the_gates_of_a_declared_control_are_those_of_its_page(dialog):
    """What the index says stands in the way, and what the built page hides or greys, are the same for every setting."""
    from ui.settings_search_index import _stopped
    index = _index(dialog, "widgets")
    tab = dialog.widgets_tab
    tab.ensure_all_sections_built()
    now = index.standing()
    wrong = [name for name, entry in index._declared if entry.target.tab == "widgets"
             and (control := entry.target.control(tab)) is not None
             and bool(_stopped(control, tab)) != any(now.failed(gate) for gate in entry.gates)]
    assert wrong == []


def test_no_declared_control_is_missing(dialog):
    from rendering.transition_registry import is_transition_available
    from rendering.transition_settings import iter_transition_settings
    from rendering.widget_descriptors import get_widgets_tab_settings_section_descriptors
    from core.settings.visualizer_mode_settings import iter_mode_settings
    index = _index(dialog)
    names = {name for name, _entry in index._declared}
    for section in get_widgets_tab_settings_section_descriptors():
        for spec in section.spec.sections if section.spec is not None else ():
            for control in spec.page_controls:
                assert any(name.startswith(f"{spec.widget_id}.{control.key}") for name in names), (spec.widget_id, control.key)
    for spec in iter_transition_settings():
        if is_transition_available(spec.name):
            for control in (*spec.all_controls, *spec.custom_controls):
                assert f"{spec.section}/{control.field}" in names
    for spec in iter_mode_settings():
        if any(entry.target.view.get("mode_id") == spec.mode_id for _name, entry in index._declared):
            assert any(control.key in names for control in spec.controls), spec.mode_id


def test_a_refused_gate_stays_where_it_was(dialog, monkeypatch):
    index = _index(dialog, "widgets", "accessibility")
    dialog._switch_tab(dialog._tab_index_for_key("widgets"))
    here = dialog.widgets_tab.get_view_state()
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.show()
    monkeypatch.setattr(dialog, "_resolve_leaving_widget_page", lambda: False)
    elsewhere = [next(entry for entry in index.entries if entry.target.tab == "accessibility"),
                 next(entry for _name, entry in index._declared if entry.target.tab == "widgets"
                      and entry.target.view["subtab_id"] != here["subtab_id"])]
    for entry in elsewhere:
        assert not dialog.search_box.go_to(entry)
        assert dialog.content_stack.currentWidget() is dialog.widgets_tab
        assert dialog.widgets_tab.get_view_state() == here


def test_escape_empties_the_box_first_and_enter_never_closes_settings(dialog, monkeypatch):
    closed = []
    monkeypatch.setattr(dialog, "close_interactively", lambda: closed.append(True))
    box = dialog.search_box
    QTest.keyClick(box, Qt.Key.Key_Return)
    QTest.keyClicks(box, "zz")
    QTest.keyClick(box, Qt.Key.Key_Return)
    QTest.keyClick(box, Qt.Key.Key_Escape)
    assert box.text() == "" and not box._list.isVisibleTo(dialog) and not closed
    QTest.keyClick(box, Qt.Key.Key_Escape)
    assert closed == [True]


def test_words_begin_words_and_either_spelling_finds_the_other(dialog):
    index = _index(dialog)
    def labels(typed):
        return [entry.label for entry in index.find(typed, 1000)[0]]
    assert labels("colour") and labels("COLOR") == labels("colour")
    assert labels("olour") == []
    first = labels("opacity")
    in_label = ["opacity" in label.lower() for label in first]
    assert in_label == sorted(in_label, reverse=True) and in_label[0]


def test_nothing_is_known_or_read_before_the_first_letter(dialog):
    assert dialog.search_box._index is None
    built = set(dialog._built_tab_indices)
    dialog.search_box._come_here()
    assert dialog.search_box._index is None and dialog._built_tab_indices == built


def test_a_control_hidden_for_good_is_not_found_and_one_with_a_switch_is(dialog):
    index = _index(dialog, "accessibility")
    page = dialog.accessibility_tab
    entry = next(one for one in index.entries if one.target.tab == "accessibility"
                 and one.target.control(page) is page.dimming_enabled)
    page.dimming_enabled.hide()
    assert not index.offered(entry)
    goes_by(page.dimming_enabled, page.pixel_shift_enabled)
    assert index.offered(entry)
