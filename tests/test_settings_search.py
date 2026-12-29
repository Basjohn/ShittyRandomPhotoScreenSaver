"""Settings' search box (``ui/settings_search.py``): a word finds a setting, and choosing it leads to the control with its
folds open, or to what keeps the control out of sight. It passes the gates and writes no setting.

The words are taken from the pages and the declarations themselves; no wording, count or default is asserted.
"""
from __future__ import annotations

from copy import deepcopy
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt, QVariantAnimation
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

from core.settings.capability_activation import set_widget_family_activated
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import thaw
from core.settings.widget_family_catalog import get_widget_family_descriptors
from core.settings.widget_settings import GMAIL, SYSTEM_STATS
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


def test_a_swatch_it_leads_to_has_the_focus(dialog):
    index = _index(dialog, "display")
    swatch = dialog.display_tab.widget_glow_color_btn
    dialog.display_tab.widget_glow_on_hover_check.setChecked(True)      # its rows stand while one glows
    entry = next(one for one in index.entries if one.target.tab == "display" and one.target.control(dialog.display_tab) is swatch)
    assert dialog.search_box.go_to(entry)
    assert dialog.focusWidget() is swatch


def test_a_hidden_control_leads_to_what_governs_it_and_changes_nothing(dialog, manager):
    spec = SYSTEM_STATS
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


@pytest.mark.parametrize("placed_in_edit", (False, True))
def test_the_gates_of_a_declared_control_are_those_of_its_page(dialog, manager, placed_in_edit):
    """What the index says stands in the way, and what the built page hides or greys, are the same for every setting."""
    from rendering.widget_descriptors import CUSTOM_POSITION_OPTION_LABEL
    from ui.settings_search_index import _stopped
    if placed_in_edit:
        assert GMAIL.sizes
        for key, value in (("position", CUSTOM_POSITION_OPTION_LABEL), (GMAIL.switch.key, True)):
            manager.set(f"widgets.{GMAIL.widget_id}.{key}", value)
    index = _index(dialog, "widgets")
    tab = dialog.widgets_tab
    for page in tab.unbuilt_pages():
        tab.build_page(page)
    now = index.standing()
    wrong = [name for name, entry in index._declared if entry.target.tab == "widgets"
             and (control := entry.target.control(tab)) is not None
             and bool(_stopped(control, tab)) != any(now.failed(gate) for gate in entry.gates)]
    assert wrong == []


def test_a_control_that_is_free_for_a_second_reason_is_not_said_to_wait(dialog):
    from core.settings.widget_settings import WIDGET_SETTINGS
    index = _index(dialog)
    spec, control = next((spec, one) for spec in WIDGET_SETTINGS.values() for one in spec.page_controls
                         if getattr(one, "or_enabled_when", ()))
    gate = index._by_name[f"{spec.widget_id}.{control.key}"].gates[-1]
    now = index.standing()
    now.value = lambda name: next((accepted[0] for names, accepted in gate.or_terms if name in names), object())
    assert now.failed(gate) is None
    now.value = lambda name: object()
    assert now.failed(gate) is not None


def test_no_declared_control_is_missing(dialog):
    from rendering.transition_registry import is_transition_available
    from rendering.transition_settings import iter_transition_settings
    from rendering.widget_descriptors import get_widgets_tab_settings_section_descriptors
    from core.settings.visualizer_mode_settings import iter_mode_settings
    index = _index(dialog)
    names = {name for name, _entry in index._declared}
    assert [name for name, entry in index._declared if not entry.label.strip()] == []
    for section in get_widgets_tab_settings_section_descriptors():
        for spec in section.spec.sections if section.spec is not None else ():
            for control in spec.page_controls:
                assert any(name.startswith(f"{spec.widget_id}.{control.key}") for name in names), (spec.widget_id, control.key)
    for spec in iter_transition_settings():
        if is_transition_available(spec.name):
            for control in spec.all_controls:
                assert f"{spec.section}/{control.key}" in names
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


def test_escape_empties_the_box_then_closes_it_and_enter_never_closes_settings(dialog, monkeypatch):
    closed = []
    monkeypatch.setattr(dialog, "close_interactively", lambda: closed.append(True))
    box = _opened(dialog)
    QTest.keyClick(box, Qt.Key.Key_Return)
    QTest.keyClicks(box, "zz")
    QTest.keyClick(box, Qt.Key.Key_Return)
    QTest.keyClick(box, Qt.Key.Key_Escape)
    assert box.text() == "" and not box._list.isVisibleTo(dialog) and box.isVisible()
    QTest.keyClick(box, Qt.Key.Key_Escape)
    assert not box.isVisible() and not closed
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert closed == [True]


def _opened(dialog):
    """The box as a click on the magnifier opens it."""
    dialog.show()
    dialog.activateWindow()
    QTest.qWait(30)
    box = dialog.search_box
    assert not box.isVisible() and box.button.isVisible()
    QTest.mouseClick(box.button, Qt.MouseButton.LeftButton)
    assert box.isVisible() and dialog.focusWidget() is box
    return box


def test_only_the_magnifier_is_seen_until_it_is_asked_and_again_when_the_box_is_left(dialog):
    before = dialog.tab_buttons[0]
    dialog.show()
    dialog.activateWindow()
    QTest.qWait(30)
    before.setFocus()
    box = _opened(dialog)
    assert dialog.rect().contains(box.geometry())
    QTest.mouseClick(box.button, Qt.MouseButton.LeftButton)
    assert not box.isVisible() and dialog.focusWidget() is before
    box._shortcut.activated.emit()
    assert box.isVisible()
    QTest.keyClicks(box, "opacity")
    dialog.resize(dialog.width() + 60, dialog.height())
    QCoreApplication.processEvents()
    page = dialog.content_stack
    assert box.isVisible() and box.geometry().right() < page.mapTo(dialog, page.rect().topRight()).x()
    before.setFocus()                           # the user went elsewhere
    assert not box.isVisible() and not box._list.isVisible() and dialog.focusWidget() is before
    dialog._shell_stack.addWidget(other := QWidget())
    dialog._shell_stack.setCurrentWidget(other)     # as Guided Setup does
    box._shortcut.activated.emit()
    assert not box.isVisible() and not box.button.isVisible()
    dialog._shell_stack.setCurrentWidget(dialog._shell_content)
    assert box.button.isVisible()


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


def _rest(dialog, until, seconds=30.0):
    """The user stops typing and stays in the box."""
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        QTest.qWait(10)
    return until()


def test_what_no_declaration_has_is_read_from_every_page_while_the_keys_rest(dialog, monkeypatch):
    from ui import settings_search
    from ui.tabs.gmail_account import GmailAccount
    monkeypatch.setattr(settings_search, "_BUILD_AFTER_MS", 25)
    box = dialog.search_box
    QTest.keyClicks(box, "a")
    assert _rest(dialog, lambda: box._to_read() is None)
    account = dialog.widgets_tab.findChild(GmailAccount)
    assert account is not None
    assert any(entry.target.widget is not None and entry.target.widget() is account.sign_out for entry in box._index.entries)
    assert set(dialog._tab_keys) <= set(box._index._read)
    assert dialog.widgets_tab.unbuilt_pages() == dialog.transitions_tab.unbuilt_pages() == []


def test_nothing_more_is_built_once_the_box_is_left(dialog):
    from PySide6.QtGui import QFocusEvent
    box = dialog.search_box
    built = set(dialog._built_tab_indices)
    waiting = []
    dialog._schedule_runtime_single_shot = lambda _delay, callback: waiting.append(callback)
    box._typed("a")
    QApplication.sendEvent(box, QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.MouseFocusReason))
    count = len(waiting)
    for callback in list(waiting):
        callback()
    assert count and len(waiting) == count and dialog._built_tab_indices == built


def test_what_a_switch_on_a_setup_page_keeps_away_leads_to_that_switch(dialog, manager):
    """A family that is off, and a transition that is off, also from the page of another transition."""
    from core.settings.capability_activation import is_transition_activated
    index = _index(dialog, "widgets", "transitions")
    widgets, transitions = dialog.widgets_tab, dialog.transitions_tab
    names = list(transitions._activation_checkboxes)
    off, other = (next(name for name in names if is_transition_activated(manager.get("transitions"), name) is on
                       and any(entry.target.view.get("pill") == name for _n, entry in index._declared)) for on in (False, True))
    dialog._switch_tab(dialog._tab_index_for_key("transitions"))
    transitions.restore_view_state({"pill": other})
    entry = next(entry for _name, entry in index._declared if entry.target.view.get("pill") == off)
    assert dialog.search_box.go_to(entry)
    box = transitions._activation_checkboxes[off]
    assert dialog.search_box._mark._control is box and box.isVisibleTo(transitions)

    manager.set("widgets", set_widget_family_activated(thaw(manager.get("widgets")), "gmail", False))
    entry = index._by_name[f"{GMAIL.widget_id}.{GMAIL.switch.key}"]
    assert index.governor(entry).target.control(widgets) is widgets._family_activation_checkboxes["gmail"]


def test_a_held_enter_never_presses_what_it_leads_to(dialog):
    box = dialog.search_box
    gone = []
    box.go_to = gone.append
    QTest.keyClicks(box, "opacity")
    box._list.show()
    box._list.isVisible = lambda: True
    QTest.keyPress(box, Qt.Key.Key_Return)
    QApplication.sendEvent(box, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "", True))
    assert gone == []
    QTest.keyRelease(box, Qt.Key.Key_Return)
    assert len(gone) == 1
    QTest.keyRelease(box, Qt.Key.Key_Return)
    assert len(gone) == 1


def test_the_mark_comes_once_stands_and_goes(dialog):
    """Never up and down again: its strength rises, holds, falls and is gone."""
    index = _index(dialog, "accessibility")
    entry = next(iter(_in_sight(index, [one for one in index.entries if one.target.tab == "accessibility"])))
    assert dialog.search_box.go_to(entry)
    mark = dialog.search_box._mark
    motion = mark.findChild(QVariantAnimation)
    assert motion.loopCount() == 1
    motion.pause()
    strengths = []
    for step in range(101):
        motion.setCurrentTime(int(motion.duration() * step / 100 * 0.999))
        strengths.append(mark._strength)
    top = strengths.index(max(strengths))
    assert strengths[0] < 0.05 and max(strengths) == 1.0 and strengths[-1] < 0.05
    assert strengths[:top + 1] == sorted(strengths[:top + 1]) and strengths[top:] == sorted(strengths[top:], reverse=True)
    motion.resume()
    motion.setCurrentTime(motion.duration())
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(mark)


def test_a_line_has_one_line_and_the_answers_of_a_list_find_it(dialog):
    from core.settings.controls import Choice
    index = _index(dialog, "themes", "widgets")
    assert [entry.label for entry in index.entries if len(entry.label.splitlines()) != 1] == []
    control = next(one for one in GMAIL.page_controls if isinstance(one, Choice) and one.labels)
    entry = index._by_name[f"{GMAIL.widget_id}.{control.key}"]
    assert all(entry in index.find(f"{answer} {entry.label}", 100)[0] for answer in control.labels)
