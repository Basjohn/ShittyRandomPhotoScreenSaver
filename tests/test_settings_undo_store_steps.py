"""L2-e: Undo covers theme clicks and Arrange Apply (``ui/settings_undo.store_step``) on the real SettingsDialog.

A theme click and an Arrange Apply are one Undo step each: Undo puts back every store key the step wrote, through
SettingsManager, and the dialog's controls re-read the store; the session journal then sees no net change. Test-owned
profile; themes are picked from the catalogue at run time and no theme, preset or default value is asserted. The dialog
is never shown.
"""
from __future__ import annotations

import logging

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QRect, Qt
from PySide6.QtWidgets import QApplication

from core.animation import AnimationManager
from core.settings.capability_activation import set_widget_family_activated
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import same_stored_value
from engine import settings_session as session_module
from ui.settings_dialog import SettingsDialog
from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
from ui.settings_undo import settings_undo_for
from ui.styled_popup import StyledPopup
from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme
from core.settings.stored_values import thaw
from tests.test_settings_session_l2d_revert import rig  # noqa: F401 (the L2-d live-session fixture)

pytestmark = pytest.mark.qt


@pytest.fixture
def dialog(tmp_path):
    QApplication.instance() or QApplication([])
    settings_theme, widget_theme = get_active_settings_theme(), get_active_widget_theme()
    manager = SettingsManager(application=f"settings_undo_steps_{tmp_path.name}", storage_base_dir=tmp_path)
    widgets = thaw(manager.get("widgets", {}))
    widgets = set_widget_family_activated(widgets, "weather", True)
    widgets["weather"].update(enabled=True, monitor="ALL")       # one arrangeable widget on every display
    manager.set("widgets", widgets)
    manager.set("sources.folders", [str(tmp_path)])
    animations = AnimationManager()
    result = SettingsDialog(manager, animations)
    QCoreApplication.processEvents()
    try:
        yield result, manager
    finally:
        result.isVisible = lambda: False
        result.close()
        QCoreApplication.processEvents()
        result.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        animations.cleanup()
        assert manager.flush(timeout=5.0)
        set_active_settings_theme(settings_theme)
        set_active_widget_theme(widget_theme)


def _saved(manager):
    store = manager._settings
    return {key: store.value(key) for key in store.allKeys()}


def _open_tab(dialog, key):
    index = dialog._tab_index_for_key(key)
    dialog._switch_tab(index, animate=False)
    QCoreApplication.processEvents()
    return dialog.content_stack.widget(index)


def _journal(manager):
    """A bare session journal on the real store observer (``engine/settings_session.py``, read-only use)."""
    session = session_module.SettingsSession(1, "gen", "", 0.0, 0, 0)
    session.read_begin_state()
    remove = manager.observe_store_changes(session.record)
    assert remove is not None
    return session, remove


def _differs_from_start(session, manager):
    return sorted(key for key, start in session.journal.items()
                  if not same_stored_value(manager.peek_store_key(key), start)) + sorted(session.unjournaled)


def _current_id(theme_list):
    item = theme_list.currentItem()
    return None if item is None else item.data(Qt.ItemDataRole.UserRole)


def _other_row(theme_list):
    """Another row whose theme draws differently from the active one (two names may share one look)."""
    from ui.appearance_active import get_active_appearance
    from ui.appearance_catalog import get_current_appearance_catalog
    active = get_active_appearance()
    drawn = {entry.theme_id for entry in get_current_appearance_catalog().entries
             if entry.theme.settings != active.settings and entry.theme.widgets != active.widgets}
    for row in range(theme_list.count()):
        if theme_list.item(row).data(Qt.ItemDataRole.UserRole) in drawn:
            return row
    raise AssertionError("the catalogue offers no second selectable theme")


@pytest.fixture
def drawings():
    """Every time a scope is drawn again: "window" or "widgets"."""
    from ui.settings_theme_runtime import subscribe_settings_theme
    from ui.widget_theme_active import subscribe_widget_theme
    heard = []
    off = [subscribe_settings_theme(lambda theme: heard.append("window")),
           subscribe_widget_theme(lambda theme: heard.append("widgets"))]
    yield heard
    for unsubscribe in off:
        unsubscribe()


def test_a_theme_click_is_one_step_restoring_theme_and_every_written_key(dialog, drawings):
    """The click, its undo and its redo each draw each scope once (a linked choice used to activate the widgets' half
    twice) and write one key."""
    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    theme_list = tab.theme_list
    owner = settings_undo_for(tab)
    row = _other_row(theme_list)
    old_id = _current_id(theme_list)
    saved_before = _saved(manager)
    themes_before = (get_active_settings_theme(), get_active_widget_theme())
    session, remove = _journal(manager)
    written = []
    manager.settings_changed.connect(lambda key, _value: written.append(key))
    drawings.clear()
    try:
        assert not owner.can_undo
        theme_list.setCurrentRow(row)                              # the click
        QCoreApplication.processEvents()
        assert drawings == ["window", "widgets"] and written == ["appearance.selected_id"]
        new_id = _current_id(theme_list)
        saved_after = _saved(manager)
        themes_after = (get_active_settings_theme(), get_active_widget_theme())
        assert new_id != old_id and saved_after != saved_before and owner.can_undo
        assert themes_after != themes_before
        assert _differs_from_start(session, manager)               # the click is a net change ..

        drawings.clear()
        assert owner.undo()
        QCoreApplication.processEvents()
        assert drawings == ["window", "widgets"]
        assert _saved(manager) == saved_before                     # .. every key it wrote is back, nothing else moved
        assert (get_active_settings_theme(), get_active_widget_theme()) == themes_before
        assert _current_id(theme_list) == old_id                   # the list re-read the store
        assert _differs_from_start(session, manager) == []         # the undo leaves no net change
        assert session.net_changed_keys(manager) == [] and session.widget_theme_changes() == []
        assert not owner.can_undo and owner.can_redo

        drawings.clear()
        assert owner.redo()
        QCoreApplication.processEvents()
        assert drawings == ["window", "widgets"]
        assert _saved(manager) == saved_after
        assert (get_active_settings_theme(), get_active_widget_theme()) == themes_after
        assert _current_id(theme_list) == new_id
    finally:
        remove()


def test_a_preview_activation_that_persists_nothing_is_no_step(dialog):
    from ui.appearance_active import activate_appearance
    from ui.appearance_catalog import BUILTIN_APPEARANCE
    from ui.settings_undo import store_step

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    with store_step(tab, manager):
        activate_appearance(BUILTIN_APPEARANCE)
    assert not owner.can_undo


def _layout_arrange(dialog):
    layout = _open_tab(dialog, "layout")
    layout.arrange_toggle.setChecked(True)
    arrange = layout.arrange
    assert arrange.model.session.items(), "the test profile enables an arrangeable widget"
    return arrange


def _drag(arrange):
    item = arrange.model.session.items()[0]
    arrange.model.move(item.source_key, QRect(item.current_global_rect).translated(40, 20), snap=False)
    arrange._pending_changed()
    assert arrange.model.pending


def _placement(arrange):
    item = arrange.model.session.items()[0]
    return QRect(item.current_global_rect)


def test_arrange_apply_is_one_step_and_arrange_rereads_the_store(dialog):
    owner_dialog, manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    saved_before, placed_before = _saved(manager), _placement(arrange)
    session, remove = _journal(manager)
    try:
        _drag(arrange)
        assert not owner.can_undo                                  # a draft is no step
        assert arrange.apply()
        saved_after, placed_after = _saved(manager), _placement(arrange)
        assert saved_after != saved_before and placed_after != placed_before and owner.can_undo
        assert _differs_from_start(session, manager)

        assert owner.undo()
        assert _saved(manager) == saved_before
        assert _placement(arrange) == placed_before                # the canvas follows the store
        assert same_stored_value(arrange.model._committed, manager.get("widgets"))
        assert _differs_from_start(session, manager) == [] and session.net_changed_keys(manager) == []

        assert owner.redo()
        assert _saved(manager) == saved_after and _placement(arrange) == placed_after
    finally:
        remove()


def test_stay_in_arrange_then_undo_is_refused_and_keeps_the_draft_and_the_step(dialog, monkeypatch, caplog):
    """Ruling: user work is never lost silently. With an unapplied draft open no store step runs; the step stays."""
    owner_dialog, manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    widgets_before = manager.get("widgets")
    _drag(arrange)
    assert arrange.apply()
    widgets_applied = manager.get("widgets")
    _drag(arrange)                                                 # a second draft, built on the applied state
    draft_placement = _placement(arrange)
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", "stay") or 1)
    owner_dialog.isVisible = lambda: True
    assert owner_dialog.close() is False and arrange.model.pending  # Stay In Arrange
    with caplog.at_level(logging.INFO, logger="ui.settings_undo"):
        assert not owner.undo()
    assert "refused" in caplog.text and "Arrange draft" in caplog.text
    assert same_stored_value(manager.get("widgets"), widgets_applied)   # nothing written
    assert arrange.model.pending and _placement(arrange) == draft_placement and owner.can_undo
    arrange.discard()                                              # the operator settles the draft: Undo runs
    assert owner.undo()
    assert same_stored_value(manager.get("widgets"), widgets_before)
    assert same_stored_value(arrange.model._committed, manager.get("widgets"))


def test_an_unapplied_draft_holds_a_theme_step_too(dialog):
    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    tab.theme_list.setCurrentRow(_other_row(tab.theme_list))
    assert owner.can_undo
    arrange = _layout_arrange(owner_dialog)
    _drag(arrange)
    saved = _saved(manager)                                        # after the tab switch (it stores the last tab)
    assert not owner.undo() and owner.can_undo and _saved(manager) == saved
    arrange.discard()
    assert owner.undo() and _saved(manager) != saved


def test_cancel_in_arrange_is_no_step(dialog):
    owner_dialog, _manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    _drag(arrange)
    arrange.discard()
    assert not owner.can_undo


# --- a store step is applied only while the store still holds what it left -----------------------------------------

def _step_child(owner):
    """A ``widgets.<child>`` key the last store step wrote, and that child's first bool leaf other than ``enabled``."""
    for key in owner._undo[-1].after:
        root, _, child = key.partition(".")
        section = owner._undo[-1].after[key]
        if root == "widgets" and isinstance(section, dict):
            leaf = next((name for name, value in section.items() if isinstance(value, bool) and name != "enabled"), None)
            if leaf is not None:
                return child, leaf
    raise AssertionError("the Apply wrote no widget section with a bool leaf")


def _tab_edit(manager, child, leaf):
    """A later edit of the same section that is not an Undo step (a Widgets-page checkbox save writes the root)."""
    widgets = thaw(manager.get("widgets"))
    widgets[child][leaf] = not widgets[child][leaf]
    manager.set("widgets", widgets)
    return widgets[child][leaf]


def test_a_later_tab_edit_survives_an_undo_which_is_refused_and_dropped(dialog, caplog):
    owner_dialog, manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    _drag(arrange)
    assert arrange.apply()
    child, leaf = _step_child(owner)
    edited = _tab_edit(manager, child, leaf)
    saved = _saved(manager)
    with caplog.at_level(logging.INFO, logger="ui.settings_undo"):
        assert not owner.undo()
    assert f"widgets.{child}" in caplog.text and "dropped" in caplog.text
    assert manager.get("widgets")[child][leaf] == edited and _saved(manager) == saved
    assert not owner.can_undo and not owner.can_redo


def test_undo_then_a_later_edit_then_redo_is_refused_and_the_redo_history_is_dropped(dialog):
    owner_dialog, manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    _drag(arrange)
    assert arrange.apply()
    child, leaf = _step_child(owner)
    _drag(arrange)
    assert arrange.apply()                                         # a second Apply: its redo is built on the first
    assert owner.undo() and owner.undo()
    edited = _tab_edit(manager, child, leaf)
    saved = _saved(manager)
    assert not owner.redo()
    assert manager.get("widgets")[child][leaf] == edited and _saved(manager) == saved
    assert not owner.can_redo


def test_undo_after_the_bare_engine_revert_is_refused(dialog):
    """Through the engine entry alone (no dialog wiring clears the history) the step is still refused: the store no
    longer holds what it left."""
    from types import SimpleNamespace

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    session, remove = _journal(manager)
    try:
        session.state, session.observed = session_module.OPEN, True
        tab.theme_list.setCurrentRow(_other_row(tab.theme_list))
        assert owner.can_undo
        result = session_module.revert_session(SimpleNamespace(_settings_session=session, settings_manager=manager))
        assert result.reverted and not result.unrestored
        saved = _saved(manager)
        assert not owner.undo()
        assert _saved(manager) == saved and not owner.can_undo
    finally:
        remove()


def test_undo_after_a_reset_is_refused(dialog):
    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    tab.theme_list.setCurrentRow(_other_row(tab.theme_list))
    assert owner.can_undo
    manager.reset_to_defaults()
    owner_dialog._reload_all_tab_settings()
    saved = _saved(manager)
    assert not owner.undo()
    assert _saved(manager) == saved and not owner.can_undo


# --- a colour edit, a key that started absent, the thread filter -----------------------------------------------------

def test_the_working_copy_of_a_colour_edit_has_its_row_and_goes_with_an_undo(dialog, drawings):
    """An edit under Style Overrides selects the working copy; the Themes list shows it, follows it and drops it."""
    from ui.appearance_active import get_active_appearance
    from ui.appearance_selection import edit_widget_color
    from ui.settings_theme_spec import Rgba
    from ui.settings_undo import store_step

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    rows, old_id, saved_before = tab.theme_list.count(), _current_id(tab.theme_list), _saved(manager)
    drawings.clear()
    with store_step(tab, manager):
        edit_widget_color(manager, "card.border", Rgba(1, 2, 3, 200))
    assert tab.theme_list.count() == rows + 1 and _current_id(tab.theme_list) == "custom"
    assert tab.theme_list.currentItem().text() == get_active_appearance().name in tab.theme_status.text()
    assert drawings == ["widgets"]                                 # a widget colour leaves the Settings window alone
    with store_step(tab, manager):
        edit_widget_color(manager, "card.border", Rgba(9, 9, 9, 200))
    assert tab.theme_list.count() == rows + 1                      # the same row, not one per edit
    saved_after = _saved(manager)
    assert owner.undo() and _current_id(tab.theme_list) == "custom" and owner.undo()
    QCoreApplication.processEvents()
    assert _saved(manager) == saved_before and _saved(manager) != saved_after
    assert tab.theme_list.count() == rows and _current_id(tab.theme_list) == old_id


def test_a_key_that_started_absent_is_removed_by_undo_and_restored_by_redo(dialog):
    from core.settings.session_changes import ABSENT
    from ui.settings_undo import store_step

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    assert manager.peek_store_key("synth_l2e.fresh") is ABSENT
    with store_step(tab, manager):
        manager.set("synth_l2e.fresh", 7)
    assert owner._undo[-1].before == {"synth_l2e.fresh": ABSENT}
    assert owner.undo() and manager.peek_store_key("synth_l2e.fresh") is ABSENT
    assert owner.redo() and manager.peek_store_key("synth_l2e.fresh") == 7


def test_a_write_from_another_thread_during_the_click_is_not_part_of_the_step(dialog):
    import threading
    from ui.settings_undo import store_step

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    with store_step(tab, manager):
        manager.set("synth_l2e.mine", 1)
        worker = threading.Thread(target=manager.set, args=("synth_l2e.other", 2))
        worker.start()
        worker.join()
    assert set(owner._undo[-1].before) == {"synth_l2e.mine"}
    assert owner.undo()
    assert manager.peek_store_key("synth_l2e.other") == 2


# --- the shared write-back keeps its groups ---------------------------------------------------------------------------

def test_the_write_back_groups_structured_roots_sections_and_flat_keys():
    """``write_back_store_values``: one write per structured root, one per section, flat keys singly, ABSENT removed."""
    from contextlib import contextmanager
    from core.settings.session_changes import ABSENT
    from core.settings.store_write_back import write_back_store_values

    class _Manager:
        def __init__(self):
            self.calls = []

        @contextmanager
        def change_set(self):
            self.calls.append("begin")
            yield
            self.calls.append("end")

        def get(self, key, default=None):
            return {"kept": 1, "gone": 2} if key == "widgets" else default

        def set(self, key, value):
            self.calls.append(("set", key, value))

        def remove(self, key):
            self.calls.append(("remove", key))

    manager = _Manager()
    write_back_store_values(manager, {"widgets.new": 3, "widgets.gone": ABSENT, "display.alpha": 1, "display.beta": 2,
                                      "synth.flat": 4, "synth.gone": ABSENT})
    assert manager.calls == ["begin", ("set", "widgets", {"kept": 1, "new": 3}),
                             ("set", "display", {"alpha": 1, "beta": 2}),
                             ("set", "synth.flat", 4), ("remove", "synth.gone"), "end"]


def test_settle_runs_before_the_check_and_the_dialog_callables_are_held_weakly(dialog):
    """``settle`` (pending tab saves, wired with L2-d) runs before a store step is checked: a write it makes to the
    step's keys refuses the step. ``reread`` and ``settle`` do not keep the dialog alive."""
    import weakref
    from ui.settings_undo import store_step

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    assert isinstance(owner._reread, weakref.WeakMethod)
    with store_step(tab, manager):
        manager.set("synth_l2e.settled", 1)
    owner._settle = lambda: (lambda: manager.set("synth_l2e.settled", 2))     # a pending save of the same key
    assert not owner.undo()
    assert manager.peek_store_key("synth_l2e.settled") == 2


def test_after_the_dialogs_revert_the_undo_history_is_empty(rig):
    """Through the dialog's Revert Changes (L2-d) the history is cleared: there is no step left to refuse."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    tab = _open_tab(dialog, "themes")
    owner = settings_undo_for(tab)
    tab.theme_list.setCurrentRow(_other_row(tab.theme_list))
    assert owner.can_undo
    result = dialog.revert_session_changes()
    rig.drain()
    assert result.reverted
    saved = _saved(manager)
    assert not owner.can_undo and not owner.undo() and _saved(manager) == saved


# --- a tab's pending coalesced save at Undo time is settled first ----------------------------------------------------

def _pending_clock_edit(dialog, manager):
    """A Widgets-tab Clock edit still in its 200 ms coalescer (not in the store): returns the typed value."""
    tab = dialog._get_tab_instance("widgets")
    tab.ensure_programmatic_widget_sections_built("clock")
    start = bool(manager.get("widgets.clock.enabled"))
    tab.clock_enabled.blockSignals(True)
    tab.clock_enabled.setChecked(not start)
    tab.clock_enabled.blockSignals(False)
    tab._save_settings()
    assert manager.get("widgets.clock.enabled") == start
    return not start


def test_a_pending_save_of_the_steps_section_is_written_first_and_refuses_the_step(dialog):
    from PySide6.QtTest import QTest

    owner_dialog, manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    _drag(arrange)
    assert arrange.apply()
    assert "widgets.clock" in owner._undo[-1].after              # the Apply wrote the Clock section
    typed = _pending_clock_edit(owner_dialog, manager)
    assert not owner.undo()                                       # the flushed edit is newer than the step
    QTest.qWait(400)                                              # past the coalescer: nothing lands late
    assert manager.get("widgets.clock.enabled") == typed


def test_a_pending_save_of_another_section_and_the_undo_both_hold(dialog):
    from PySide6.QtTest import QTest

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    theme_id = _current_id(tab.theme_list)
    tab.theme_list.setCurrentRow(_other_row(tab.theme_list))
    assert not any(key.startswith("widgets.clock") for key in owner._undo[-1].after)
    typed = _pending_clock_edit(owner_dialog, manager)
    assert owner.undo()
    QTest.qWait(400)
    assert manager.get("widgets.clock.enabled") == typed          # the re-read did not throw the typed edit away
    assert _current_id(tab.theme_list) == theme_id
