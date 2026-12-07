"""Undo/Redo while Guided Setup is up (plan: "a focused real-dialog Undo/Redo transaction check combining the
Visualizers tab's pending save with a Guided Setup Arrange draft").

Guided Setup replaces the tabs inside the dialog and writes only to its draft (``ui/onboarding/draft.py``), which
commits each recorded key whole at Finish. Found here (7 Dec): an Undo while it was up put a hidden tab's value back
in the store, under the draft's recorded ``widgets`` root, and Finish then wrote the stale root over it, losing the
Undo silently. Undo and Redo are now held while Guided Setup is up (``ui/settings_undo.py``), and a tab's coalesced
edit still pending when it opens is written first (``SettingsDialog.run_guided_setup``). The Visualizers tab builds its
slider buckets per mode page, so the recorded slider is the Widgets tab's (the same coalesced save,
``settle_pending_tab_saves``, serves both).

The real SettingsDialog, never shown; a test-owned profile.
"""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QRect, Qt
from PySide6.QtTest import QTest

import pytest

import logging

from tests.test_settings_undo import _steppable_slider, dialog  # noqa: F401  (fixture)
from ui.settings_undo import settings_undo_for

pytestmark = pytest.mark.qt


def _widgets_slider(owner_dialog):
    index = owner_dialog._tab_index_for_key("widgets")
    owner_dialog._switch_tab(index, animate=False)
    QCoreApplication.processEvents()
    page = owner_dialog.content_stack.widget(index)
    page.ensure_programmatic_widget_sections_built("clock")
    QCoreApplication.processEvents()
    slider = _steppable_slider(page)
    assert slider is not None
    return page, slider


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _leaf(widgets, key):
    _root, section, leaf = key.split(".", 2)
    return widgets[section][leaf]


def _step(manager, slider, *, settle: bool):
    """The user steps ``slider`` once (one recorded edit): the stored widgets root before it, right after it and, with
    ``settle``, once the tab's coalescer has saved it (None without: the save is left pending)."""
    before = manager.get("widgets")
    QTest.keyClick(slider, Qt.Key.Key_Right)
    pending = manager.get("widgets")
    if not settle:
        return before, pending, None
    QTest.qWait(400)
    return before, pending, manager.get("widgets")


def _moved_key(before, after):
    # The tab's save also normalises other leaves of the section; the slider's own leaf is the one number that moved.
    moved = [f"widgets.{section}.{leaf}" for section, values in after.items() if isinstance(values, dict)
             for leaf, value in values.items()
             if _number(value) and _number((before.get(section) or {}).get(leaf)) and value != before[section][leaf]]
    assert len(moved) == 1, moved
    return moved[0]


def _stepped(owner_dialog, manager):
    page, slider = _widgets_slider(owner_dialog)
    before, _pending, after = _step(manager, slider, settle=True)
    key = _moved_key(before, after)
    assert settings_undo_for(page).can_undo
    return page, key, _leaf(before, key), _leaf(after, key)


def _guided_setup_with_an_applied_arrange_draft(owner_dialog):
    owner_dialog.run_guided_setup()
    panel = owner_dialog._guided_setup_panel
    assert panel is not None
    panel.show_page("arrange")
    QCoreApplication.processEvents()
    arrange = panel.pages["arrange"][0]
    item = arrange.model.session.items()[0]
    arrange.model.move(item.source_key, QRect(item.current_global_rect).translated(40, 20), snap=False)
    arrange._pending_changed()
    assert arrange.apply() and panel.settings.pending          # recorded in the draft: the widgets root
    return panel


def _finish(panel):
    """Guided Setup's Finish: the draft committed, the panel closed (``finish`` without its sources gate)."""
    panel.settings.commit()
    panel.close_setup(True)
    QCoreApplication.processEvents()


def test_undo_and_redo_are_held_while_guided_setup_is_up_and_run_once_it_ends(dialog, caplog):
    owner_dialog, manager, _page = dialog
    page, key, before, after = _stepped(owner_dialog, manager)
    owner = settings_undo_for(page)
    panel = _guided_setup_with_an_applied_arrange_draft(owner_dialog)
    with caplog.at_level(logging.INFO, logger="ui.settings_undo"):
        assert not owner.undo() and not owner.redo()
    QTest.qWait(400)
    assert manager.get(key) == after and owner.can_undo                  # nothing written under the draft; kept
    assert "Undo refused: Guided Setup is open" in caplog.text
    _finish(panel)
    assert owner_dialog._guided_setup_panel is None and manager.get(key) == after
    assert owner.undo()
    QTest.qWait(400)
    assert manager.get(key) == before


def test_negative_control_without_the_hold_finish_overwrites_the_undo(dialog, monkeypatch):
    from ui import settings_undo

    owner_dialog, manager, _page = dialog
    page, key, before, after = _stepped(owner_dialog, manager)
    monkeypatch.setattr(settings_undo, "_guided_setup_open", lambda dialog: False)
    panel = _guided_setup_with_an_applied_arrange_draft(owner_dialog)
    assert settings_undo_for(page).undo()
    QTest.qWait(400)
    assert manager.get(key) == before                                    # the Undo reached the store ...
    _finish(panel)
    assert manager.get(key) == after                                     # ... and Finish wrote it over, silently


def test_an_edit_still_pending_when_guided_setup_opens_is_in_the_store_first(dialog):
    owner_dialog, manager, _page = dialog
    _page, slider = _widgets_slider(owner_dialog)
    before, pending, _after = _step(manager, slider, settle=False)
    assert pending == before                                             # still in the tab's coalescer
    owner_dialog.run_guided_setup()
    assert owner_dialog._guided_setup_panel is not None
    key = _moved_key(before, manager.get("widgets"))                     # written at the open, not later
    assert owner_dialog._guided_setup_panel.settings.get(key) == manager.get(key)


def test_negative_control_without_the_settle_the_edit_is_still_pending_under_guided_setup(dialog, monkeypatch):
    owner_dialog, manager, _page = dialog
    _page, slider = _widgets_slider(owner_dialog)
    before, _pending, _after = _step(manager, slider, settle=False)
    monkeypatch.setattr(owner_dialog, "settle_pending_tab_saves", lambda **_k: [])
    owner_dialog.run_guided_setup()
    assert owner_dialog._guided_setup_panel is not None and manager.get("widgets") == before
    QTest.qWait(400)                                                     # it lands later, under the open draft
    assert manager.get("widgets") != before
