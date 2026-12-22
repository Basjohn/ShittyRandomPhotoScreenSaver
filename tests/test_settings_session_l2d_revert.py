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
    """Without a display session (CONFIG or Diagnostic): no attach_session_revert, so the button stays hidden."""
    QApplication.instance() or QApplication([])
    from core.animation import AnimationManager
    settings_manager.set("sources.folders", [str(tmp_path)])
    dialog = _never_shown_dialog_class()(settings_manager, AnimationManager())
    try:
        assert dialog.revert_changes_btn.isHidden() and not dialog.revert_changes_btn.isEnabled()
    finally:
        dialog._closing = True
        dialog.deleteLater()
        _turn()


def test_the_session_attaches_the_control_disabled_until_a_net_change(rig):
    """`attach_revert_link` in `_build_and_show`; `RevertState.available` needs a count."""
    rig.open()
    dialog = rig.dialog
    assert not dialog.revert_changes_btn.isHidden()
    assert not dialog.revert_changes_btn.isEnabled()
    assert "Nothing has changed" in dialog.revert_changes_btn.toolTip()


def test_the_control_casts_the_sidebar_buttons_shadow_and_dims_its_text_when_disabled(rig):
    """`settingsNavCast` in `control_shadow.py` (the tab buttons' `NAV_TAB_SHADOW`, cast into the sidebar like
    theirs) and the disabled text rule in `OutlinedButton`'s trailing style (the theme's disabled text role)."""
    from PySide6.QtGui import QColor, QPalette
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.widgets import control_shadow

    rig.open()
    dialog = rig.dialog
    button, tab = dialog.revert_changes_btn, dialog.tab_buttons[0]
    sidebar = tab.parentWidget()
    helper = getattr(button, "_settings_cast_shadow_helper", None)
    tab_helper = getattr(tab, "_settings_cast_shadow_helper", None)
    assert helper is not None and tab_helper is not None
    assert helper.config is tab_helper.config is control_shadow.NAV_TAB_SHADOW
    assert button.parentWidget() is sidebar and helper.overlay.parentWidget() is sidebar
    # The cast takes no layout room (the sidebar has none to spare at the dialog's minimum height): the button's row
    # is the button's own height.
    row = dialog.revert_changes_row
    row.invalidate()
    assert row.minimumSize().height() <= button.sizeHint().height()

    button.ensurePolished()
    enabled_text = button.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText)
    disabled = QColor(*get_active_settings_theme().color("control.ghost_action.disabled_text").as_tuple())
    assert button.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText) == disabled
    assert enabled_text != disabled


def test_the_enabled_state_follows_the_journal_through_the_store_observer(rig):
    """`observe_store_changes(self._on_store_write)` and the one posted refresh; no timer."""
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
    rig.manager.set("ui.settings_borders", "bordered" if rig.manager.get("ui.settings_borders") == "borderless" else "borderless")
    _turn()
    assert rig.dialog.revert_changes_btn.isEnabled()


def test_a_widgets_tab_write_that_publishes_no_notice_enables_the_control(rig):
    """The link follows the store's observer: Reset Widget Colours to Theme writes `set_widgets_map(...,
    emit_change=False)` (`widgets_tab_defaults.py`) and, as the session's first change, still enables the control."""
    from ui.tabs import widgets_tab_defaults as defaults
    from core.settings.surface_borders import THEME_BORDERS, WIDGETS_BORDERS_KEY

    manager = rig.manager
    manager.set(WIDGETS_BORDERS_KEY, THEME_BORDERS)          # so the reset publishes nothing of its own
    seeded = None
    for section in defaults._THEME_COLOR_OVERRIDE_SECTIONS:
        for key, default_value in manager.get_widget_defaults(section).items():
            if defaults._is_theme_family_color_override_key(key):
                synthetic = [1, 2, 3, 255] if default_value != [1, 2, 3, 255] else [4, 5, 6, 255]
                manager.set(f"widgets.{section}.{key}", synthetic)     # an override, before the session
                seeded = f"widgets.{section}.{key}"
                break
        if seeded:
            break
    assert seeded is not None
    rig.open()
    dialog = rig.dialog
    tab = dialog._get_tab_instance("widgets")
    _turn()
    assert not dialog.revert_changes_btn.isEnabled()
    notices = []
    manager.settings_changed.connect(lambda key, _value: notices.append(key))
    assert seeded in defaults._reset_family_color_overrides_to_theme(tab)
    assert not [key for key in notices if key.startswith("widgets")]   # no notice for it
    _turn()
    assert dialog.revert_changes_btn.isEnabled()


def test_guided_setup_disables_the_control_and_its_end_re_syncs_it(rig):
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    manager.set("display.same_image_all_monitors", not bool(manager.get("display.same_image_all_monitors")))
    _turn()
    assert dialog.revert_changes_btn.isEnabled()
    dialog.run_guided_setup()
    assert dialog._guided_setup_panel is not None
    assert not dialog.revert_changes_btn.isEnabled() and "Guided Setup" in dialog.revert_changes_btn.toolTip()
    dialog._end_guided_setup()
    assert dialog.revert_changes_btn.isEnabled()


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
    rig.manager.set("synth_l2d.alpha", 1)
    order = []
    monkeypatch.setattr(type(dialog), "settle_pending_tab_saves",
                        lambda self, cancel=False: (order.append(("settle", cancel)), [])[1])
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
    rig.manager.set("synth_l2d.alpha", 1)
    monkeypatch.setattr(dialog._revert_link, "revert", lambda: s.RevertResult(False, "synthetic failure"))
    dialog.revert_session_changes()
    assert len(popups) == 1 and popups[0]._title == "Revert Failed" and "synthetic failure" in popups[0]._message


def _pending_clock_edit(rig):
    """A Widgets-tab edit still in its coalescer (not in the store): returns (tab, the stored value, the typed one)."""
    tab = rig.dialog._get_tab_instance("widgets")
    tab.ensure_programmatic_widget_sections_built("clock")
    start = bool(rig.manager.get("widgets.clock.enabled"))
    tab.clock_enabled.blockSignals(True)
    tab.clock_enabled.setChecked(not start)
    tab.clock_enabled.blockSignals(False)
    tab._save_settings()
    assert rig.manager.get("widgets.clock.enabled") == start
    return tab, start, not start


def test_a_revert_the_session_says_is_not_available_flushes_pending_edits_instead_of_dropping_them(
        rig, popups, monkeypatch):
    """`if not state.available:` in `revert_session_changes`: nothing is cancelled, and no revert is tried."""
    rig.open()
    rig.manager.set("synth_l2d.alpha", 1)
    tab, _start, typed = _pending_clock_edit(rig)
    rig.engine._settings_session.revert_blocker = "synthetic blocker"
    calls = []
    real_cancel = type(tab).cancel_pending_changes
    monkeypatch.setattr(type(tab), "cancel_pending_changes", lambda self: (calls.append("cancel"), real_cancel(self))[1])
    real_revert = rig.dialog._revert_link.revert
    monkeypatch.setattr(rig.dialog._revert_link, "revert", lambda: (calls.append("revert"), real_revert())[1])
    rig.dialog.revert_session_changes()
    rig.drain()
    assert calls == []
    assert rig.manager.get("widgets.clock.enabled") == typed
    assert popups and "synthetic blocker" in popups[-1]._message


def test_a_revert_refused_after_the_cancel_writes_the_dropped_edits_back(rig, popups, monkeypatch):
    """`flush_pending_changes(force=True)` for the tabs a refused revert's cancel dropped."""
    rig.open()
    rig.manager.set("synth_l2d.alpha", 1)
    _tab, _start, typed = _pending_clock_edit(rig)
    monkeypatch.setattr(rig.dialog._revert_link, "revert", lambda: s.RevertResult(False, "synthetic refusal"))
    rig.dialog.revert_session_changes()
    rig.drain()
    assert rig.manager.get("widgets.clock.enabled") == typed
    assert "synthetic refusal" in popups[-1]._message


def test_a_successful_revert_clears_the_undo_history(rig):
    """`undo.clear()` after a revert: an Undo step from before it cannot write over the reverted values."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    undo = dialog._settings_undo
    owner = _display_tab(dialog)
    undo.record(owner, 1, 2, lambda value: manager.set("synth_l2d.undo", value))
    manager.set("synth_l2d.undo", 2)
    assert undo.can_undo
    result = dialog.revert_session_changes()
    assert result.reverted and not manager.contains("synth_l2d.undo")
    assert not undo.can_undo and not undo.undo()
    assert not manager.contains("synth_l2d.undo")


def test_a_write_landing_while_the_confirmation_is_open_is_counted_in_the_result(rig, popups):
    """the count is taken again at confirm time; when it moved, the result states the real one."""
    rig.open()
    dialog, manager = rig.dialog, rig.manager
    manager.set("synth_l2d.alpha", 1)
    _turn()
    dialog.revert_changes_btn.click()
    assert "1 setting " in popups[0]._message
    writer = threading.Thread(target=lambda: manager.set("synth_l2d.beta", 1), daemon=True)
    writer.start()
    writer.join(timeout=10)
    _click(popups[0], "revert")
    assert not manager.contains("synth_l2d.alpha") and not manager.contains("synth_l2d.beta")
    assert len(popups) == 2 and "2 settings returned" in popups[1]._message and "not 1" in popups[1]._message


def test_visualizers_cancel_drops_its_pending_save_and_a_forced_flush_writes_it(rig):
    """`VisualizersTab.cancel_pending_changes` through the real settle method (the coalescer is the rig's queue)."""
    from core.settings.fullscreen_overlays import DISPLAY_STYLE_KEY

    rig.open()
    dialog, manager = rig.dialog, rig.manager
    tab = dialog._get_tab_instance("visualizers")

    def stored():
        section = manager.get("widgets", {}).get("spotify_visualizer", {})
        return (section.get("fullscreen_overlays") or {}).get(DISPLAY_STYLE_KEY)

    combo = tab._fullscreen_page.display_style
    before = stored()
    combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())
    typed = str(combo.currentData())
    assert typed != before and tab._save_coalesce_pending
    dropped = dialog.settle_pending_tab_saves(cancel=True)
    assert tab in dropped and not tab._save_coalesce_pending
    rig.drain()
    assert stored() == before
    tab.flush_pending_changes(force=True)
    assert stored() == typed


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
    assert r.WHOLE_STORE_BLOCKER in dialog.revert_changes_btn.toolTip()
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

@pytest.mark.parametrize("root", ["transitions", "appearance", "visualizer_custom_presets", "widgets"])
def test_a_root_map_write_back_restores_and_removes_children_of_every_structured_root(rig, root):
    """`manager.set(root, mapping)` in `revert_session` for roots other than `ui` and `widgets.global`."""
    manager = rig.manager
    manager.set(f"{root}.synth_l2d_existing", {"n": 1, "flag": False})   # a child that exists before the session
    start_root = manager.get(root, None)
    rig.open()
    manager.set(f"{root}.synth_l2d_new", {"n": 1})          # created in the session: removed by the revert
    manager.set(f"{root}.synth_l2d_existing", {"n": 2, "flag": True})    # an existing child changed
    changed = None
    # A stored child changed too, where the root has one (derived from what is stored, never pinned): a scalar
    # child, or the first scalar leaf of a mapping child (`widgets.<family>`, a custom preset).
    for name, value in (start_root.items() if isinstance(start_root, dict) else ()):
        if name.startswith("synth_l2d"):
            continue
        if type(value) is bool or type(value) is int:
            changed = name
            manager.set(f"{root}.{name}", (not value) if type(value) is bool else value + 1)
            break
        if isinstance(value, dict):                     # a stored mapping is read-only (FrozenDict)
            leaf = next((k for k, v in value.items() if type(v) is bool or type(v) is int), None)
            if leaf is not None:
                changed = name
                moved = dict(value)
                moved[leaf] = (not value[leaf]) if type(value[leaf]) is bool else value[leaf] + 1
                manager.set(f"{root}.{name}", moved)
                break
    if changed is not None:
        assert manager.get(f"{root}.{changed}") != start_root[changed]
    result = s.revert_session(rig.engine)
    assert result.reverted and result.unrestored == ()
    assert not manager.contains(f"{root}.synth_l2d_new")
    assert manager.get(f"{root}.synth_l2d_existing") == {"n": 1, "flag": False}
    if changed is not None:
        assert manager.get(f"{root}.{changed}") == start_root[changed]
    if root in ("widgets", "visualizer_custom_presets") and any(
            not k.startswith("synth_l2d") for k in (start_root or {})):
        assert changed is not None                           # a real existing child was exercised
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


# --- the theme catalogue leaves with the dialog: nothing of the session reads it afterwards ------------------------------

def test_a_close_settles_the_stored_theme_while_the_dialog_lives_and_no_revert_runs_after(rig, monkeypatch, qtbot):
    """`_finish_close` settles before `deleteLater`, and `revert_session` refuses once `finished` left OPEN. A read after
    the dialog is destroyed would find the active theme only, so a choice written to the store alone would be lost."""
    import shiboken6
    from PySide6.QtCore import QEvent
    from ui import appearance_catalog as catalogs, appearance_selection as selection
    from ui.appearance_active import activate_appearance, get_active_appearance

    before = get_active_appearance()
    reads = []
    real = selection.get_current_appearance_catalog
    try:
        rig.open()
        dialog, link = rig.dialog, rig.dialog._revert_link
        entries = real().entries
        chosen = next(entry.theme for entry in entries if entry.theme != get_active_appearance())
        monkeypatch.setattr(selection, "get_current_appearance_catalog",
                            lambda: reads.append(shiboken6.isValid(dialog)) or real())
        rig.manager.set(selection.SELECTED_ID_KEY, chosen.theme_id)          # the store alone: nothing drew it yet
        assert get_active_appearance() != chosen and reads == []

        dialog.finished.emit(0)
        assert not link.revert().reverted                                    # closing, the dialog still alive
        assert reads == []

        def ended():
            rig.drain()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            return not shiboken6.isValid(dialog) and rig.engine._settings_session is None
        qtbot.waitUntil(ended, timeout=8000)
        rig.dialog = None
        assert reads and all(reads)
        assert get_active_appearance() == chosen
        assert not s.revert_session(rig.engine).reverted and all(reads)
        assert rig.manager.get(selection.SELECTED_ID_KEY) == chosen.theme_id

        # What the catalogue kept is enough for whoever asks late: the stored choice is the active theme.
        assert len(catalogs.get_current_appearance_catalog().entries) < len(entries)
        late = selection.resolve_stored_appearance(rig.manager)
        assert late.theme is get_active_appearance() and not late.error
    finally:
        activate_appearance(before)
