"""L2-e: Undo covers theme clicks and Arrange Apply (``ui/settings_undo.store_step``) on the real SettingsDialog.

A theme click and an Arrange Apply are one Undo step each: Undo puts back every store key the step wrote, through
SettingsManager, and the dialog's controls re-read the store; the session journal then sees no net change. Test-owned
profile; themes are picked from the catalogue at run time and no theme, preset or default value is asserted. The dialog
is never shown.
"""
from __future__ import annotations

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

pytestmark = pytest.mark.qt


@pytest.fixture
def dialog(tmp_path):
    QApplication.instance() or QApplication([])
    settings_theme, widget_theme = get_active_settings_theme(), get_active_widget_theme()
    manager = SettingsManager(application=f"settings_undo_steps_{tmp_path.name}", storage_base_dir=tmp_path)
    widgets = manager.get("widgets", {})
    set_widget_family_activated(widgets, "weather", True)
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


def _other_row(theme_list, accept):
    current = _current_id(theme_list)
    for row in range(theme_list.count()):
        theme_id = theme_list.item(row).data(Qt.ItemDataRole.UserRole)
        if theme_id != current and accept(theme_id):
            return row
    raise AssertionError("the catalogue offers no second selectable theme")


def _settings_theme_ok(tab):
    from ui.widget_theme_selection import read_widget_theme_state, synced_widget_theme_id_for_settings
    from ui.widget_theme_catalog import get_current_widget_theme_catalog
    state = read_widget_theme_state(tab._settings)
    return lambda theme_id: (not state.keep_synced
                             or synced_widget_theme_id_for_settings(get_current_widget_theme_catalog(), theme_id))


def _widget_theme_ok(tab):
    from ui.widget_theme_catalog import get_current_widget_theme_catalog
    from ui.widget_theme_selection import read_widget_theme_state, synced_settings_theme_id_for_widget
    state = read_widget_theme_state(tab._settings)
    catalog = get_current_widget_theme_catalog()
    return lambda theme_id: (catalog.entry_by_id(theme_id) is not None and (
        not state.keep_synced or (synced_settings_theme_id_for_widget(catalog, theme_id) is not None
                                  and tab._catalog.entry_by_id(synced_settings_theme_id_for_widget(catalog, theme_id)))))


@pytest.mark.parametrize("which", ["settings", "widget"])
def test_a_theme_click_is_one_step_restoring_theme_and_every_written_key(dialog, which):
    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    theme_list = tab.theme_list if which == "settings" else tab.widget_theme_list
    accept = _settings_theme_ok(tab) if which == "settings" else _widget_theme_ok(tab)
    owner = settings_undo_for(tab)
    row = _other_row(theme_list, accept)
    old_id = _current_id(theme_list)
    saved_before = _saved(manager)
    themes_before = (get_active_settings_theme(), get_active_widget_theme())
    session, remove = _journal(manager)
    try:
        assert not owner.can_undo
        theme_list.setCurrentRow(row)                              # the click
        QCoreApplication.processEvents()
        new_id = _current_id(theme_list)
        saved_after = _saved(manager)
        themes_after = (get_active_settings_theme(), get_active_widget_theme())
        assert new_id != old_id and saved_after != saved_before and owner.can_undo
        assert themes_after != themes_before
        assert _differs_from_start(session, manager)               # the click is a net change ..

        assert owner.undo()
        QCoreApplication.processEvents()
        assert _saved(manager) == saved_before                     # .. every key it wrote is back, nothing else moved
        assert (get_active_settings_theme(), get_active_widget_theme()) == themes_before
        assert _current_id(theme_list) == old_id                   # the list re-read the store
        assert _differs_from_start(session, manager) == []         # the undo leaves no net change
        assert session.net_changed_keys(manager) == [] and session.widget_theme_changes() == []
        assert not owner.can_undo and owner.can_redo

        assert owner.redo()
        QCoreApplication.processEvents()
        assert _saved(manager) == saved_after
        assert (get_active_settings_theme(), get_active_widget_theme()) == themes_after
        assert _current_id(theme_list) == new_id
    finally:
        remove()


def test_a_preview_activation_that_persists_nothing_is_no_step(dialog):
    from ui.widget_theme_selection import activate_widget_theme_state, read_widget_theme_state
    from ui.settings_theme_catalog import read_persisted_theme_id
    from ui.settings_undo import store_step

    owner_dialog, manager = dialog
    tab = _open_tab(owner_dialog, "themes")
    owner = settings_undo_for(tab)
    with store_step(tab, manager):
        activate_widget_theme_state(manager, read_widget_theme_state(manager),
                                    settings_theme_id=read_persisted_theme_id(manager), persist=False)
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


def test_stay_in_arrange_then_undo_drops_the_draft_and_shows_the_store(dialog, monkeypatch):
    owner_dialog, manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    widgets_before, placed_before = manager.get("widgets"), _placement(arrange)
    _drag(arrange)
    assert arrange.apply()
    _drag(arrange)                                                 # a second draft, built on the applied state
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", "stay") or 1)
    owner_dialog.isVisible = lambda: True
    assert owner_dialog.close() is False and arrange.model.pending  # Stay In Arrange
    assert owner.undo()                    # (the refused close saved the dialog geometry under ``ui``: not a step)
    assert same_stored_value(manager.get("widgets"), widgets_before)
    assert not arrange.model.pending and _placement(arrange) == placed_before
    assert same_stored_value(arrange.model._committed, manager.get("widgets"))


def test_cancel_in_arrange_is_no_step(dialog):
    owner_dialog, _manager = dialog
    arrange = _layout_arrange(owner_dialog)
    owner = settings_undo_for(arrange)
    _drag(arrange)
    arrange.discard()
    assert not owner.can_undo
