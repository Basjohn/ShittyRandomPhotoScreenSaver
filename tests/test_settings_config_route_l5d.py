"""L5-d: the Settings-only launch (CONFIG) has no display runtime, so only the store's semantics apply.

Through the real ``main.run_config_session`` with the real SettingsDialog (never shown) over a test-owned store: no
display generation is bound, no session journal exists, so no Revert Changes control is offered, while a user edit
saves at once and Undo/Redo put it back and forward through the store. The event loop is the test's (it edits and
closes the dialog, then returns as ``app.exec`` would).
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import main
from tests.test_settings_session_l2d_revert import _never_shown_dialog_class
from tests.test_settings_undo import _steppable_slider
from ui.settings_undo import settings_undo_for

pytestmark = pytest.mark.qt


def _wait_for(condition, timeout_ms: int = 10_000) -> None:
    """Run the event loop until ``condition`` holds (a loaded machine delays the tab's debounced save past any fixed
    wait); the assertions after it judge the outcome."""
    import time

    deadline = time.monotonic() + timeout_ms / 1000.0
    while not condition() and time.monotonic() < deadline:
        QTest.qWait(20)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def test_the_config_route_opens_settings_with_no_display_generation_no_revert_and_a_working_undo(monkeypatch,
                                                                                                  tmp_path):
    from core.settings.settings_manager import SettingsManager

    QApplication.instance() or QApplication([])
    store = SettingsManager(application=f"settings_config_l5d_{tmp_path.name}", storage_base_dir=tmp_path)
    store.set("sources.folders", [str(tmp_path)])
    seen: dict = {}

    class RecordedDialog(_never_shown_dialog_class()):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            seen["dialog"] = self

    monkeypatch.setattr(main, "SettingsManager", lambda: store)
    monkeypatch.setattr(main, "_settings_dialog_class", lambda: RecordedDialog)

    class Loop:
        """``app.exec``: the user's session in the open dialog, then its close."""

        def exec(self):
            dialog = seen["dialog"]
            seen["generation"] = dialog._runtime_generation
            seen["prepares"] = dialog._preparation is not None
            seen["revert"] = (dialog.revert_changes_btn.isHidden(), dialog.revert_changes_btn.isEnabled(),
                              dialog._revert_link)
            index = dialog._tab_index_for_key("widgets")
            dialog._switch_tab(index)
            QCoreApplication.processEvents()
            page = dialog.content_stack.widget(index)
            page.ensure_programmatic_widget_sections_built("clock")
            QCoreApplication.processEvents()
            slider = _steppable_slider(page)
            owner = settings_undo_for(page)
            before = store.get("widgets.clock")
            QTest.keyClick(slider, Qt.Key.Key_Right)
            _wait_for(lambda: store.get("widgets.clock") != before)     # the tab's debounced save (not a fixed wait)
            edited = store.get("widgets.clock")
            # The tab's save also normalises other leaves; the slider's own leaf is the one number that moved.
            (leaf,) = [name for name, value in edited.items() if _number(value) and _number(before.get(name))
                       and value != before[name]]
            seen["leaf"], seen["edited"] = leaf, edited[leaf]
            seen["undone"] = owner.undo()
            _wait_for(lambda: store.get(f"widgets.clock.{leaf}") == before[leaf])
            seen["restored"] = store.get(f"widgets.clock.{leaf}") == before[leaf]
            seen["redone"] = owner.redo()
            _wait_for(lambda: store.get(f"widgets.clock.{leaf}") == seen["edited"])
            dialog.close()
            QCoreApplication.processEvents()
            return 0

        def sendPostedEvents(self, *args):
            QCoreApplication.sendPostedEvents(*args)

    try:
        assert main.run_config_session(Loop()) == (0, False)
        assert seen["generation"] is None                                 # no display runtime is bound
        assert seen["revert"] == (True, False, None)                      # no session: no Revert Changes
        assert seen["prepares"]                                           # the user's own Settings: Visualizers ahead
        assert seen["undone"] and seen["restored"] and seen["redone"]
        assert store.get(f"widgets.clock.{seen['leaf']}") == seen["edited"]  # the redo stays saved
    finally:
        dialog = seen.get("dialog")
        if dialog is not None:
            dialog._closing = True
            dialog.deleteLater()
            QCoreApplication.processEvents()
        assert store.flush(timeout=5.0)
