"""L2-d: Revert Changes on the live Settings session, against the REAL SettingsDialog and the real SettingsManager.

Temporary profile only (never the operator's); the dialog is never shown (``show`` is a no-op on the test subclass and
the confirmation popup opens with ``WA_DontShowOnScreen``). Values are synthetic or derived from what is stored (a
bool flipped, an int moved by one), never a pinned preset, default or theme value. Each test names what it guards; the
negative controls were run by breaking that line (see the builder's report).
"""
from __future__ import annotations

import threading

import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QApplication

from core.settings.session_changes import ABSENT
from engine import settings_session as s
from engine import settings_session_revert as r
from tests.test_settings_session_state_machine import _Rig
from ui.styled_popup import StyledPopup

pytestmark = pytest.mark.qt


def _never_shown_dialog_class():
    from ui.settings_dialog import SettingsDialog

    class NeverShownSettingsDialog(SettingsDialog):
        """The production dialog; the session's show/raise/activate/native-window calls do nothing."""

        def show(self):
            pass

        def raise_(self):
            pass

        def activateWindow(self):
            pass

        def winId(self):
            return 0

    return NeverShownSettingsDialog


@pytest.fixture
def popups(monkeypatch):
    """Every StyledPopup the dialog opens: opened for real (window modal, no nested loop) but never on a screen."""
    opened = []
    real_open = StyledPopup.open

    def open_off_screen(self):
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        opened.append(self)
        real_open(self)
    monkeypatch.setattr(StyledPopup, "open", open_off_screen)
    yield opened
    for popup in opened:
        try:
            popup.close()
        except RuntimeError:
            pass


@pytest.fixture
def rig(monkeypatch, settings_manager, tmp_path):
    QApplication.instance() or QApplication([])
    rig = _Rig(monkeypatch)
    settings_manager.set("sources.folders", [str(tmp_path)])
    rig.engine.settings_manager = settings_manager
    rig.manager = settings_manager
    rig.dialog_cls = _never_shown_dialog_class()
    yield rig
    dialog = rig.dialog
    if dialog is not None:
        dialog._closing = True
        dialog.deleteLater()
    QCoreApplication.processEvents()
    settings_manager.flush(timeout=5.0)


def _turn():
    QCoreApplication.processEvents()


def _click(popup, value):
    from ui.styled_popup import _BUTTON_VALUE_PROPERTY
    from ui.widgets.outlined_button import OutlinedButton
    button = next(b for b in popup.findChildren(OutlinedButton) if b.property(_BUTTON_VALUE_PROPERTY) == value)
    button.click()
    _turn()


def _display_tab(dialog):
    return dialog._get_tab_instance("display")


# --- rule 1: one settle method, used by the close and by the revert ------------------------------------------------

def test_close_settles_the_tabs_through_the_one_method(rig, monkeypatch):
    """`self.settle_pending_tab_saves()` in `closeEvent` (no second loop over `flush_pending_changes`)."""
    rig.open()
    dialog = rig.dialog
    calls = []
    monkeypatch.setattr(type(dialog), "settle_pending_tab_saves", lambda self, **kw: calls.append(kw))
    dialog.close()
    assert calls == [{}]


def test_cancel_drops_a_pending_coalesced_widgets_save_and_flush_writes_it(rig):
    """`cancel_pending_changes` in `ui/tabs/widgets_tab.py`: the queued save's token goes stale, nothing lands."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    tab = dialog._get_tab_instance("widgets")
    tab.ensure_programmatic_widget_sections_built("clock")
    start = manager.get("widgets.clock.enabled")
    tab.clock_enabled.blockSignals(True)
    tab.clock_enabled.setChecked(not bool(start))
    tab.clock_enabled.blockSignals(False)
    tab._save_settings()                       # pending: the rig queues the 200 ms single-shot
    dialog.settle_pending_tab_saves(cancel=True)
    rig.drain()
    assert manager.get("widgets.clock.enabled") == start
    tab._save_settings()
    dialog.settle_pending_tab_saves()          # the close's flush writes it
    assert manager.get("widgets.clock.enabled") == (not bool(start))


# --- the route: the control exists only with a session -----------------------------------------------------------------

def test_without_a_session_the_control_is_absent(settings_manager, tmp_path):
    """Legacy route (`/s`, CONFIG): nobody calls `attach_session_revert`, the box stays hidden."""
    QApplication.instance() or QApplication([])
    from core.animation import AnimationManager
    settings_manager.set("sources.folders", [str(tmp_path)])
    dialog = _never_shown_dialog_class()(settings_manager, AnimationManager())
    try:
        assert dialog.revert_changes_box.isHidden() and not dialog.revert_changes_btn.isEnabled()
    finally:
        dialog._closing = True
        dialog.deleteLater()
        _turn()


def test_the_session_attaches_the_control_disabled_until_a_net_change(rig):
    """`attach_revert_link` in `_build_and_show`; `RevertState.available` needs a count."""
    rig.open()
    dialog = rig.dialog
    assert not dialog.revert_changes_box.isHidden()
    assert not dialog.revert_changes_btn.isEnabled()
    assert "Nothing has changed" in dialog.revert_changes_btn.toolTip()


def test_the_enabled_state_follows_the_journal_through_the_change_notices(rig):
    """`settings_changed.connect(self._on_store_notice)` and the one posted refresh; no timer."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    start = manager.get("display.same_image_all_monitors")
    manager.set("display.same_image_all_monitors", not bool(start))
    assert not dialog.revert_changes_btn.isEnabled()       # posted, not yet delivered
    _turn()
    assert dialog.revert_changes_btn.isEnabled() and "1 setting changed" in dialog.revert_changes_btn.toolTip()
    manager.set("display.same_image_all_monitors", start)  # back at the start: no net change
    _turn()
    assert not dialog.revert_changes_btn.isEnabled()


def test_dialog_view_state_alone_does_not_enable_the_control(rig):
    """`UI_USER_SETTINGS`: a remembered tab or bucket state is not a changed setting."""
    rig.open()
    rig.manager.set("ui.synth_l2d_view_state", {"open": True})
    _turn()
    assert not rig.dialog.revert_changes_btn.isEnabled()
    rig.manager.set("ui.settings_borderless", not bool(rig.manager.get("ui.settings_borderless")))
    _turn()
    assert rig.dialog.revert_changes_btn.isEnabled()


# --- the confirmation and the revert against the real dialog ----------------------------------------------------------

def test_confirmed_revert_returns_the_store_and_re_reads_the_controls(rig, popups):
    """`revert_session_changes`: write-back through `revert_session`, then `_reload_after_revert` re-reads the tab."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    display = _display_tab(dialog)
    start_same = bool(manager.get("display.same_image_all_monitors"))
    start_interval = int(manager.get("timing.interval"))
    display.same_image_check.click()                       # a real gesture: the tab writes the store
    display.interval_spin.setValue(start_interval + 1)
    assert manager.get("display.same_image_all_monitors") == (not start_same)
    assert manager.get("timing.interval") == start_interval + 1
    _turn()
    assert dialog.revert_changes_btn.isEnabled()
    dialog.revert_changes_btn.click()
    assert len(popups) == 1 and dialog._revert_popup is popups[0]
    assert "2 settings" in popups[0]._message and "cannot undo" in popups[0]._message
    assert "preset and theme files" in popups[0]._message and "folder scans" in popups[0]._message
    assert not dialog.revert_changes_btn.isEnabled()       # one confirmation at a time
    _click(popups[0], "revert")
    assert manager.get("display.same_image_all_monitors") == start_same
    assert manager.get("timing.interval") == start_interval
    assert display.same_image_check.isChecked() == start_same     # the control was re-read
    assert display.interval_spin.value() == start_interval
    assert not dialog.revert_changes_btn.isEnabled()
    assert not any(k.startswith(("display.", "timing.")) for k in rig.engine._settings_session.journal)
    assert len(popups) == 1                                # a full revert shows no outcome popup


def test_keep_changes_writes_nothing(rig, popups):
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    start = bool(manager.get("display.same_image_all_monitors"))
    _display_tab(dialog).same_image_check.click()
    _turn()
    dialog.revert_changes_btn.click()
    _click(popups[0], "keep")
    assert manager.get("display.same_image_all_monitors") == (not start)
    assert dialog.revert_changes_btn.isEnabled()


def test_the_revert_cancels_pending_tab_saves_before_its_write_back(rig, monkeypatch):
    """the order in `revert_session_changes`: settle(cancel=True), then the link's revert, then the re-read."""
    rig.open()
    dialog = rig.dialog
    order = []
    monkeypatch.setattr(type(dialog), "settle_pending_tab_saves",
                        lambda self, cancel=False: order.append(("settle", cancel)))
    real_revert = dialog._revert_link.revert
    monkeypatch.setattr(dialog._revert_link, "revert", lambda: (order.append("revert"), real_revert())[1])
    monkeypatch.setattr(type(dialog), "_reload_after_revert", lambda self: order.append("reload"))
    dialog.revert_session_changes()
    assert order == [("settle", True), "revert", "reload"]


def test_a_partial_revert_is_shown_plainly_and_the_control_follows_the_journal(rig, popups, monkeypatch):
    """the `elif result.unrestored:` branch; the control re-syncs from the journal."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    manager.set("synth_l2d.alpha", 2)
    monkeypatch.setattr(dialog._revert_link, "revert", lambda: s.RevertResult(True, "", ("synth_l2d.alpha",)))
    dialog.revert_session_changes()
    _turn()
    assert len(popups) == 1 and "could not be returned" in popups[0]._message and "synth_l2d.alpha" in popups[0]._message
    assert dialog.revert_changes_btn.isEnabled()           # the key is still a net change in the journal


def test_a_failed_revert_is_shown_plainly(rig, popups, monkeypatch):
    rig.open()
    dialog = rig.dialog
    monkeypatch.setattr(dialog._revert_link, "revert", lambda: s.RevertResult(False, "synthetic failure"))
    dialog.revert_session_changes()
    assert len(popups) == 1 and popups[0]._title == "Revert Failed" and "synthetic failure" in popups[0]._message


# --- disabled with the session's reason after a reset or an import -------------------------------------------------------

def test_reset_to_defaults_blocks_the_revert_with_the_sessions_reason(rig, popups):
    """`if key == "*":` in `SessionRevertLink._on_store_notice`; the label shows `session.revert_blocker`."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    manager.set("synth_l2d.alpha", 1)
    dialog._on_reset_to_defaults_clicked()
    _turn()
    session = rig.engine._settings_session
    assert session.revert_blocker == r.WHOLE_STORE_BLOCKER
    assert not dialog.revert_changes_btn.isEnabled()
    assert not dialog.revert_changes_reason.isHidden() and r.WHOLE_STORE_BLOCKER in dialog.revert_changes_reason.text()
    assert s.revert_session(rig.engine) == s.RevertResult(False, r.WHOLE_STORE_BLOCKER)


def test_an_import_blocks_the_revert(rig, tmp_path):
    rig.open()
    manager = rig.manager
    snapshot = tmp_path / "synthetic_l2d.sst"
    assert manager.export_to_sst(str(snapshot))
    manager.set("synth_l2d.alpha", 1)
    assert manager.import_from_sst(str(snapshot))
    _turn()
    assert rig.engine._settings_session.revert_blocker == r.WHOLE_STORE_BLOCKER
    assert not rig.dialog.revert_changes_btn.isEnabled()


# --- the unproven list (plan L2-d): structured roots, display leaves that started absent, a racing write ---------------

@pytest.mark.parametrize("root", ["transitions", "widget_theme", "visualizer_custom_presets", "widgets"])
def test_a_root_map_write_back_restores_and_removes_children_of_every_structured_root(rig, root):
    """`manager.set(root, mapping)` in `revert_session` for roots other than `ui` and `widgets.global`."""
    manager = rig.manager
    start_root = manager.get(root, None)
    rig.open()
    manager.set(f"{root}.synth_l2d_new", {"n": 1})          # created in the session: removed by the revert
    changed = None
    if isinstance(start_root, dict):
        # an existing child moved (derived from what is stored, never pinned)
        for name, value in start_root.items():
            if type(value) is bool or type(value) is int:
                changed = name
                manager.set(f"{root}.{name}", (not value) if type(value) is bool else value + 1)
                break
    result = s.revert_session(rig.engine)
    assert result.reverted and result.unrestored == ()
    assert not manager.contains(f"{root}.synth_l2d_new")
    if changed is not None:
        assert manager.get(f"{root}.{changed}") == start_root[changed]
    _turn()
    assert not rig.dialog.revert_changes_btn.isEnabled()
    assert r.changed_setting_count(dict(rig.engine._settings_session.journal), manager.peek_store_key) == 0


def test_a_display_leaf_that_started_absent_is_removed_beside_a_section_write_back(rig):
    """`start is not ABSENT` routes an absent `display.*` leaf to the flat `manager.remove`."""
    manager = rig.manager
    assert not manager.contains("display.synth_l2d_absent")
    start_same = manager.get("display.same_image_all_monitors")
    rig.open()
    manager.set("display.synth_l2d_absent", 7)
    manager.set("display.same_image_all_monitors", not bool(start_same))
    session = rig.engine._settings_session
    assert session.journal["display.synth_l2d_absent"] is ABSENT
    result = s.revert_session(rig.engine)
    assert result.reverted and result.unrestored == ()
    assert not manager.contains("display.synth_l2d_absent")
    assert manager.get("display.same_image_all_monitors") == start_same
    assert "display.synth_l2d_absent" not in session.journal


def test_a_background_write_racing_the_revert_lands_after_it_and_re_enables_the_control(rig):
    """`with manager.change_set()` in `revert_session` holds the manager and store lock through write, check and pop:
    a write from another thread that starts inside the revert can only land after it, and is journaled again."""
    manager = rig.manager
    assert not manager.contains("synth_l2d.raced")
    rig.open()
    manager.set("synth_l2d.raced", 1)
    session = rig.engine._settings_session
    started, done = threading.Event(), threading.Event()
    writer = threading.Thread(
        target=lambda: (started.set(), manager.set("synth_l2d.raced", 2), done.set()), daemon=True)
    real_peek = type(manager).peek_store_key
    inside = []

    def peek_then_race(self, key):
        if not inside:                                   # first peek: inside the change set, lock held
            inside.append(manager._settings._lock._is_owned())
            writer.start()
            started.wait(timeout=10)                     # the writer is running; it cannot take the lock until we leave
            inside.append(done.is_set())
        return real_peek(self, key)
    type(manager).peek_store_key = peek_then_race
    try:
        result = s.revert_session(rig.engine)
    finally:
        type(manager).peek_store_key = real_peek
    writer.join(timeout=10)
    assert inside == [True, False]                       # raced inside the lock, and had not landed there
    assert result.reverted and result.unrestored == ()
    assert done.is_set() and manager.get("synth_l2d.raced") == 2      # it landed after the revert
    assert session.journal["synth_l2d.raced"] is ABSENT   # journaled again from the reverted (absent) start
    _turn()
    _turn()
    assert rig.dialog.revert_changes_btn.isEnabled()     # the queued notice reached the control
