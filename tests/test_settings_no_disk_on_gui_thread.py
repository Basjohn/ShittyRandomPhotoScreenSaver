"""The settings package touches no file on the GUI thread once a process runs (Settings_Architecture.md,
proposal 8).

Every settings write goes to the ordered writer (``JsonSettingsStore.sync`` only admits a snapshot); the preset
catalogue is read whole at startup (the settings load resolves every mode's preset index) and checked against the disk
by the settings disk owner (``visualizer_presets.check_presets_on_disk``); what the GUI thread asks of it (a preset's
file, the presets folder) is answered from memory; and the dialogs' file actions (Save To Preset, Save Preset As,
import, export) run on the owner while the GUI thread waits responsive (``disk_owner``). These tests
run the saver's clicks, a display move's Save, Settings opening a mode page, Settings and Studio edits and every file
action with every file-system entry point watched (``tests/_gui_thread_disk_watch.py``), and fail on any call the
settings package makes from the GUI thread. Not watched: a profile's startup load (the store's construction, which also
reads every catalogue, before any window). Fresh default stores and synthetic presets only.
"""
from __future__ import annotations

import sys
import threading

import pytest

from core.settings import visualizer_presets as vp
from tests import _gui_thread_disk_watch as disk
from tests import _settings_cost_counters as cost_counters
from tests.test_settings_visualizer_route_write_cost import (
    VISUALIZER_ROUTE_SETTINGS,
    _SliderEdits,
    _manager,
    _mode_click,
    _mode_pairs,
    _preset_clicks,
    _route_write,
    _saver,
    _settings_edit,
    _steppable_modes,
    _studio_edit,
)


class _WorkerCompute:
    """The thread manager's COMPUTE seam, run on a thread of its own (the preparation is a worker's, as in the saver),
    joined before ``run`` returns."""

    def __init__(self) -> None:
        self.jobs: list = []

    def submit_compute_task(self, func, *args, category=None, **kwargs):
        self.jobs.append((func, args, kwargs))
        return "task"

    def run(self) -> None:
        while self.jobs:
            func, args, kwargs = self.jobs.pop(0)
            worker = threading.Thread(target=func, args=args, kwargs=kwargs, name="test-compute")
            worker.start()
            worker.join(120)


def _loaded_catalogue() -> None:
    """Every mode's preset list loaded, as the settings load at startup leaves it."""
    vp.catalogue_token()
    assert not any(vp._is_unbuilt(mode) for mode in vp.MODES)


def _no_touches(touches: disk.DiskTouches, what: str) -> None:
    assert not touches.touches, f"{what} touched the disk on the GUI thread: " + "; ".join(touches.sites())


def _clicking_saver(store, mode):
    saver, owner, _compute = _saver(store, mode)
    compute = _WorkerCompute()
    saver._thread_manager = compute
    return saver, owner, compute


def test_the_saver_clicks_and_a_display_move_touch_no_disk_on_the_gui_thread(tmp_path, monkeypatch, qt_app):
    _loaded_catalogue()
    mode = _steppable_modes()[0]
    store = _manager(tmp_path)
    store.set("widgets.spotify_visualizer.mode", mode)
    saver, owner, compute = _clicking_saver(store, mode)
    unused = cost_counters.Costs(floor=1)
    touches = disk.watch(monkeypatch)
    for _path, _spent in _preset_clicks(store, saver, owner, compute, mode, unused):
        pass
    _no_touches(touches, "a preset click (prepared, cold, Select Preset, onto and off Custom)")
    (first, target), *_rest = _mode_pairs()
    store = _manager(tmp_path)                                  # a profile's load is the startup's: not watched
    touches.touches.clear()
    store.set("widgets.spotify_visualizer.mode", first)
    saver, owner, compute = _clicking_saver(store, first)
    for prepared in (True, False, True):
        other = first if owner.controller.mode_id == target else target
        _mode_click(store, saver, owner, compute, other, unused, prepared=prepared)
    _no_touches(touches, "a mode click (prepared and cold)")
    for key in VISUALIZER_ROUTE_SETTINGS:
        _route_write(store, key)
    store.get("widgets.spotify_visualizer")
    store.set("widgets.spotify_visualizer.mode", first)
    store.save()
    _no_touches(touches, "a display move's Save, a read, a write and its sync")


@pytest.fixture
def visualizers_tab(qt_app, tmp_path):
    from PySide6.QtWidgets import QDialog, QVBoxLayout
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from ui.tabs.visualizers_tab import VisualizersTab
    built = []

    def build(mode, before_tab=lambda: None):
        manager = _manager(tmp_path)
        manager.set("widgets", {"spotify_visualizer": {
            "enabled": True, "mode": mode,
            "mode_activation": build_visualizer_mode_activation([mode]),
            f"preset_{mode}": vp.get_custom_preset_index(mode)}})
        before_tab()                                          # the profile is loaded (startup: not watched)
        dialog = QDialog()
        QVBoxLayout(dialog).addWidget(tab := VisualizersTab(manager))
        built.append((dialog, manager))
        return tab
    yield build
    for dialog, _manager_ in built:
        dialog.deleteLater()
    qt_app.processEvents()
    for _dialog, manager in built:
        manager.flush(timeout=5.)


def test_settings_opening_a_mode_and_its_edits_touch_no_disk_on_the_gui_thread(visualizers_tab, monkeypatch):
    from ui.studio.settings_link import VisualizerSettingsStore
    _loaded_catalogue()
    mode = _steppable_modes()[0]
    watched = []
    tab = visualizers_tab(mode, before_tab=lambda: watched.append(disk.watch(monkeypatch)))
    touches = watched[0]
    _no_touches(touches, "the Visualizers tab opening")
    assert vp.wait_for_preset_catalogue_disk_owner()
    tab._select_mode_page(mode)                                # the page's folder check runs on the disk owner
    assert vp.wait_for_preset_catalogue_disk_owner()
    _no_touches(touches, "Settings opening a mode page")
    store = VisualizerSettingsStore(tab, mode)
    edits = _SliderEdits(mode)
    for _round in range(2):
        _studio_edit(store, edits)
        _settings_edit(tab, mode, store, edits)()
    _no_touches(touches, "a Studio edit or a Settings edit")


def test_a_page_follows_a_catalogue_its_disk_owner_reloaded(visualizers_tab, monkeypatch, qt_app):
    """The folder check moved off the GUI thread: a change it finds still reaches the open page (1C.1)."""
    from PySide6.QtCore import QCoreApplication
    _loaded_catalogue()
    mode = _steppable_modes()[0]
    tab = visualizers_tab(mode)
    tab._select_mode_page(mode)
    slider = tab._get_visualizer_preset_slider(mode)
    assert vp.wait_for_preset_catalogue_disk_owner()
    shown = []
    monkeypatch.setattr(type(slider), "refresh_preset_catalog",
                        lambda self, desired=None, **kwargs: shown.append((desired, kwargs)))
    monkeypatch.setattr(vp, "reload_presets_if_changed", lambda _mode: True)   # the folder changed on disk
    vp.check_presets_on_disk(mode, on_reloaded=slider_notice(slider))
    assert vp.wait_for_preset_catalogue_disk_owner()
    QCoreApplication.processEvents()
    assert shown == [(vp.get_active_preset_index(tab._settings, mode), {"reload": False})]


def slider_notice(slider):
    import weakref
    from ui.tabs.media.preset_slider import _reloaded_notice
    return _reloaded_notice(weakref.ref(slider))


# --- negative controls: the watch sees what the GUI thread did before, and only the GUI thread ------------------

def test_the_watch_sees_the_former_gui_thread_folder_check_and_preset_file_check(tmp_path, monkeypatch, qt_app):
    _loaded_catalogue()
    mode = _steppable_modes()[0]
    touches = disk.watch(monkeypatch)
    vp.reload_presets_if_changed(mode)                         # what a page opening ran on the GUI thread
    assert ("os.scandir", "visualizer_presets.py:<genexpr>") in touches.touches, touches.sites()     # _folder_state
    touches.touches.clear()
    original = vp.get_preset_file_path

    def checked_on_disk(mode_id, index):                       # the former lookup: is the file still there?
        path = original(mode_id, index)
        return path if path is not None and path.is_file() else None
    monkeypatch.setattr(vp, "get_preset_file_path", checked_on_disk)
    store = _manager(tmp_path)
    store.set("widgets.spotify_visualizer.mode", mode)
    saver, owner, compute = _clicking_saver(store, mode)
    touches.touches.clear()
    list(_preset_clicks(store, saver, owner, compute, mode, cost_counters.Costs(floor=1)))
    assert any(call == "os.path.isfile" for call, _site in touches.touches), touches.sites()


def test_the_watch_leaves_other_threads_alone(monkeypatch):
    _loaded_catalogue()
    mode = _steppable_modes()[0]
    touches = disk.watch(monkeypatch)
    worker = threading.Thread(target=vp.reload_presets_if_changed, args=(mode,))
    worker.start()
    worker.join(60)
    assert touches.touches == []


def test_a_preset_files_path_is_the_catalogues_record(monkeypatch):
    """No disk check per lookup: the path is the one the catalogue loaded the preset from."""
    _loaded_catalogue()
    mode = _steppable_modes()[0]
    touches = disk.watch(monkeypatch)
    paths = [vp.get_preset_file_path(mode, index) for index in range(vp.get_custom_preset_index(mode))]
    assert touches.touches == []
    assert all(path is not None and path.parent.name == mode for path in paths)
    assert vp.get_preset_file_path(mode, vp.get_custom_preset_index(mode)) is None


# --- the explicit file actions: on the settings disk owner, the GUI thread told on completion -------------------

def _synthetic_preset(mode: str, slot: int, name: str) -> dict:
    """A preset payload from code (never a shipped preset): the mode and its name, every value the mode's default."""
    return {"mode": mode, "name": name, "preset_index": slot,
            "snapshot": {"widgets": {"spotify_visualizer": {"mode": mode}}}}


@pytest.fixture
def synthetic_presets(tmp_path, monkeypatch):
    """Warm every owned catalogue, then restore the original registry objects after workers drain."""
    import json
    from collections import deque
    from core.settings import session_changes, visualizer_preset_indices as indices
    root = tmp_path / "presets"
    for mode in vp.MODES:
        (root / mode).mkdir(parents=True)
        for slot in range(2):
            (root / mode / f"preset_{slot + 1}_synthetic_{slot + 1}.json").write_text(
                json.dumps(_synthetic_preset(mode, slot, f"Synthetic {slot + 1}")), encoding="utf-8")
    monkeypatch.setattr(vp, "_presets_root", lambda: root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: tmp_path / "no_overrides")
    monkeypatch.setattr(vp, '_PRESETS', {mode: [vp._custom_preset()] for mode in vp.MODES})
    for name in ('_PRESET_SOURCE_PATHS', '_PRESET_SOURCE_SLOTS', '_LOADED_SOURCE_PATHS', '_LOADED_FOLDER_STATE'):
        monkeypatch.setattr(vp, name, {mode: type(value)() for mode, value in getattr(vp, name).items()})
    monkeypatch.setattr(indices, '_REPORTED', set())
    monkeypatch.setattr(session_changes, '_outside_count', 0)
    monkeypatch.setattr(session_changes, '_outside_last_not_carried', 0)
    monkeypatch.setattr(session_changes, '_outside_recent', deque(maxlen=session_changes._outside_recent.maxlen))
    vp.reload_presets()
    yield root
    assert vp.wait_for_preset_catalogue_disk_owner()


def _moved_setting(mode: str) -> tuple[str, object]:
    """One of the mode's own sliders at a value away from its canonical default."""
    from core.settings.visualizer_mode_settings import Slider, require_mode_settings
    from core.settings.visualizer_preset_file import canonical_mode_defaults
    from core.settings.visualizer_view_orbit import visualizer_view_keys
    view = set(visualizer_view_keys(mode))
    control = next(control for control in require_mode_settings(mode).controls
                   if isinstance(control, Slider) and control.key not in view)
    default = canonical_mode_defaults(mode).get(control.key)
    for share in (0.37, 0.71):
        value = control.admit(control.low + (control.high - control.low) * share, default)
        if value != default:
            return control.key, value
    raise AssertionError(f"no value away from {control.key}'s default")


def _identities(mode: str) -> list[str]:
    from core.settings.visualizer_preset_indices import preset_identity
    return [preset_identity(name) for name in vp.get_preset_names(mode)]


def _file_actions(root, tmp_path, mode):
    """Every explicit file action of the settings package, as its dialog runs it (name, action)."""
    from core.settings import sst_io
    from core.settings import visualizer_preset_file as preset_file
    from core.settings import visualizer_preset_transfer as transfer
    store = _manager(tmp_path)
    key, value = _moved_setting(mode)
    snapshot = tmp_path / "exported.sst"
    archive = tmp_path / "presets.zip"
    return [
        ("Save Preset As", lambda: preset_file.write_new_preset_file(
            mode, root / mode / "preset_3_saved_as.json", _synthetic_preset(mode, 2, "Saved As"))),
        ("Save To Preset", lambda: preset_file.save_changes_to_preset(mode, 0, {key: value})),
        ("the overwrite check", lambda: preset_file.preset_file_state(vp.get_preset_file_path(mode, 1))),
        ("settings export", lambda: sst_io.export_to_sst(store, str(snapshot))),
        ("the import chooser", lambda: sst_io.available_snapshot_categories(str(snapshot))),
        ("settings import", lambda: sst_io.import_from_sst(store, str(snapshot))),
        ("preset export", lambda: transfer.export_visualizer_presets_zip(archive)),
        ("preset import", lambda: transfer.import_visualizer_presets_archive(archive)),
    ], store


def test_the_file_actions_touch_no_disk_on_the_gui_thread(synthetic_presets, tmp_path, monkeypatch, qt_app):
    mode = _steppable_modes()[0]
    actions, store = _file_actions(synthetic_presets, tmp_path, mode)
    touches = disk.watch(monkeypatch)
    for name, action in actions:
        result = action()
        assert result not in (None, False, {}, ()), f"{name} did nothing"
        _no_touches(touches, name)
    # Settings' close flush stays a bounded wait on the ordered writer (it touches no file): a local event loop there
    # would run inside the close fade's animation callback, which stops every later animation of the process
    # (tests/test_settings_window_motion.py, 19 Dec).
    store.set("widgets.spotify_visualizer.mode", mode)
    assert store.flush(timeout=5.0)
    _no_touches(touches, "Settings' close flush")


def test_the_watch_sees_each_file_action_run_on_the_gui_thread(synthetic_presets, tmp_path, monkeypatch, qt_app):
    """Negative control: with no owner to hand them to (each action run where it is asked), every action is seen."""
    from core.settings import disk_owner
    mode = _steppable_modes()[0]
    actions, _store = _file_actions(synthetic_presets, tmp_path, mode)
    monkeypatch.setattr(disk_owner, "_gui_thread_application", lambda: None)
    touches = disk.watch(monkeypatch)
    for name, action in actions:
        touches.touches.clear()
        action()
        assert touches.touches, f"{name} ran on the GUI thread unseen"


def test_a_file_action_keeps_the_gui_thread_running_and_hands_back_its_error(qt_app):
    """The GUI thread waits in an event loop (a queued notice runs meanwhile, so it paints); an action's exception
    reaches the dialog that asked, which shows it as before."""
    from PySide6.QtCore import QTimer
    from core.settings.disk_owner import run_file_action
    started, ran = threading.Event(), []

    def slow() -> str:
        started.set()
        assert ticked.wait(30), "the GUI thread did not run its events while the action ran"
        return threading.current_thread().name

    ticked = threading.Event()
    QTimer.singleShot(0, lambda: (ran.append(True), ticked.set()))
    assert run_file_action(slow) == "SRPSSSettingsDisk" and ran == [True]

    def failing() -> None:
        raise PermissionError("read-only")
    with pytest.raises(PermissionError, match="read-only"):
        run_file_action(failing)


# --- an in-app save updates the catalogue at once (not after the folder check) -----------------------------------

@pytest.fixture
def no_folder_check(monkeypatch):
    """The folder check finds nothing: whatever the catalogue shows after a save, the save put there."""
    import ui.tabs.media.preset_slider as preset_slider
    monkeypatch.setattr(vp, "reload_presets_if_changed", lambda _mode: False)
    monkeypatch.setattr(preset_slider, "check_presets_on_disk", lambda _mode, on_reloaded=None: None)


@pytest.mark.parametrize("mutated", (False, True), ids=("saved", "catalogue_not_updated"))
def test_a_mode_reopened_right_after_save_preset_as_shows_the_saved_preset(
        synthetic_presets, no_folder_check, visualizers_tab, monkeypatch, mutated):
    import ui.tabs.media.preset_slider as preset_slider
    mode = _steppable_modes()[0]
    if mutated:                                            # the save leaves the catalogue to the folder check
        monkeypatch.setattr(vp, "reload_presets", lambda mode=None: None)
    target = synthetic_presets / mode / "preset_3_saved_here.json"
    monkeypatch.setattr(preset_slider.QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(target), ""))
    monkeypatch.setattr(preset_slider.StyledPopup, "exec", lambda self: None)
    tab = visualizers_tab(mode)
    tab._select_mode_page(mode)
    slider = tab._get_visualizer_preset_slider(mode)
    touches = disk.watch(monkeypatch, also=("ui/tabs/media/preset_slider.py",))
    index = slider._save_custom_preset_as(select_saved=True)
    _no_touches(touches, "Save Preset As")
    reopened = visualizers_tab(mode)                           # the mode opened again: what the catalogue holds
    reopened._select_mode_page(mode)
    names = reopened._get_visualizer_preset_slider(mode)._preset_names
    if mutated:
        assert index is None and "Saved Here" not in str(names)
        return
    assert target.is_file() and index is not None
    assert "Saved Here" in _identities(mode) and "Saved Here" in str(names)


@pytest.mark.parametrize("mutated", (False, True), ids=("saved", "catalogue_not_updated"))
def test_save_to_preset_shows_in_the_catalogue_at_once(synthetic_presets, no_folder_check, monkeypatch, qt_app,
                                                       mutated):
    from core.settings import visualizer_preset_file as preset_file
    mode = _steppable_modes()[0]
    key, value = _moved_setting(mode)
    if mutated:
        monkeypatch.setattr(vp, "replace_preset_from_saved_payload", lambda *_a, **_k: False)
        monkeypatch.setattr(vp, "reload_presets", lambda mode=None: None)
    result = preset_file.save_changes_to_preset(mode, 0, {key: value})
    assert result.written
    shown = vp.get_preset_settings(mode, 0).get(key)
    assert (shown != value) if mutated else (shown == value)


# --- what the GUI thread's wait holds (Auditor, 19 Dec) -------------------------------------------------------------

def _held_action(release: threading.Event, during):
    """An action that runs until ``release``; ``during()`` runs on the GUI thread inside the wait, then releases."""
    from PySide6.QtCore import QTimer

    def act() -> str:
        assert release.wait(30), "the GUI thread's queued call never ran inside the wait"
        return "done"

    def inside() -> None:
        try:
            during()
        finally:
            release.set()
    QTimer.singleShot(0, inside)
    return act


class _Clicked:
    """A never-shown window with a Save button: its native window is where the window system's input and closes
    arrive (``QTest`` on the ``QWindow`` goes through Qt's window-system queue, modality checks included)."""

    def __init__(self, on_click=lambda: None):
        from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

        class _Window(QWidget):
            def __init__(self, owner):
                super().__init__()
                self.owner = owner

            def keyPressEvent(self, event):  # noqa: N802 (Qt)
                self.owner.keys += 1

            def closeEvent(self, event):  # noqa: N802 (Qt)
                self.owner.closes += 1
                event.ignore()                                 # the test window stays to be inspected

        self.keys = self.closes = self.clicks = 0
        self.window = _Window(self)
        self.window.resize(200, 120)
        self.button = QPushButton("Save", self.window)
        QVBoxLayout(self.window).addWidget(self.button)
        self.button.clicked.connect(lambda: self._clicked(on_click))
        self.window.winId()
        self.native = self.window.windowHandle()

    def _clicked(self, on_click):
        self.clicks += 1
        on_click()

    def click(self, double=False):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        point = self.button.mapTo(self.window, self.button.rect().center())
        QTest.mouseClick(self.native, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
        if double:
            QTest.mouseDClick(self.native, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)

    def key(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.window.setFocus()
        QTest.keyClick(self.native, Qt.Key.Key_A)

    def native_close(self):
        """WM_CLOSE posted to the native window, as Alt+F4 and the title bar's close send it."""
        import ctypes
        ctypes.windll.user32.PostMessageW(int(self.window.winId()), 0x0010, 0, 0)

    def dispose(self):
        self.window.deleteLater()


@pytest.fixture
def no_guard(monkeypatch):
    """Negative control: the wait without its modal guard."""
    from core.settings import disk_owner

    class _NoGuard:
        def show(self):
            pass

        def close(self):
            pass
    monkeypatch.setattr(disk_owner, "_ModalGuard", _NoGuard)


@pytest.mark.skipif(sys.platform != "win32", reason="the window system's close is posted as WM_CLOSE")
@pytest.mark.parametrize("guarded", (True, False), ids=("guarded", "no_guard_control"))
def test_the_wait_blocks_window_system_input_and_closes_and_replays_nothing(qt_app, request, guarded):
    from PySide6.QtCore import QCoreApplication
    from core.settings.disk_owner import run_file_action
    if not guarded:
        request.getfixturevalue("no_guard")
    opened, seen = [], {}
    existing = _Clicked()

    def during() -> None:
        existing.click(double=True)
        existing.key()
        existing.native_close()
        opened.append(_Clicked())                              # a window opened during the wait
        opened[0].click()
        QCoreApplication.processEvents()
        seen.update(clicks=existing.clicks, keys=existing.keys, closes=existing.closes, new=opened[0].clicks)

    assert run_file_action(_held_action(threading.Event(), during)) == "done"
    for _ in range(5):
        QCoreApplication.processEvents()                       # anything queued for later would arrive now
    if not guarded:
        assert seen["clicks"] >= 1 and seen["new"] == 1 and seen["closes"] == 1
    else:
        assert seen == {"clicks": 0, "keys": 0, "closes": 0, "new": 0}
        assert (existing.clicks, existing.keys, existing.closes, opened[0].clicks) == (0, 0, 0, 0)   # nothing replayed
        existing.click()
        assert existing.clicks == 1                            # input reaches the window again
    existing.dispose()
    opened[0].dispose()


@pytest.mark.parametrize("guarded", (True, False), ids=("guarded", "no_guard_control"))
def test_a_double_click_on_save_saves_once(qt_app, request, guarded):
    """The first click's save runs; the second click lands during its wait and is dropped, never replayed."""
    from PySide6.QtCore import QCoreApplication
    from core.settings.disk_owner import run_file_action
    if not guarded:
        request.getfixturevalue("no_guard")
    saves = []
    holder = {}

    def save() -> None:
        if saves:                                              # the control's second click: counted, not saved again
            return
        saves.append("started")
        saves[0] = run_file_action(_held_action(threading.Event(), lambda: holder["window"].click()))
    holder["window"] = window = _Clicked(on_click=save)
    window.click()
    for _ in range(5):
        QCoreApplication.processEvents()
    if guarded:
        assert saves == ["done"] and window.clicks == 1
    else:
        assert window.clicks == 2                              # the second click saved again
    window.dispose()


def test_a_queued_mode_switch_during_the_wait_applies_and_the_action_keeps_its_result(tmp_path, qt_app):
    from core.settings.disk_owner import run_file_action
    first, other = _steppable_modes()[:2]
    store = _manager(tmp_path)
    store.set("widgets.spotify_visualizer.mode", first)
    action = _held_action(threading.Event(), lambda: store.set("widgets.spotify_visualizer.mode", other))
    assert run_file_action(action) == "done"
    assert store.get("widgets.spotify_visualizer.mode") == other
    assert store.flush(timeout=5.0)


def test_a_stalled_action_is_reported_and_its_notice_taken_down(monkeypatch, caplog, qt_app):
    import logging
    from core.settings import disk_owner
    shown, dismissed = threading.Event(), []
    monkeypatch.setattr(disk_owner, "SLOW_ACTION_S", 0.05)
    monkeypatch.setattr(disk_owner, "_slow_notice", lambda message: (shown.set(), dismissed.append)[1] and
                        (lambda: dismissed.append(message)))

    def stalled() -> str:
        assert shown.wait(30), "no notice while the action stalled"
        return "done"
    with caplog.at_level(logging.WARNING):
        assert disk_owner.run_file_action(stalled) == "done"
    assert len(dismissed) == 1 and "disk" in dismissed[0]
    assert any("not answering" in record.getMessage() for record in caplog.records)


def test_after_the_application_quit_the_wait_sleeps_instead_of_spinning(monkeypatch, qt_app):
    """A nested loop returns at once after QCoreApplication.exit(); the wait then sleeps on the completion."""
    import time
    import PySide6.QtCore as qtcore
    from core.settings.disk_owner import run_file_action
    returns = []

    class _QuitLoop(qtcore.QEventLoop):
        def exec(self, *args):  # noqa: A003 (Qt)
            returns.append(1)
            return 0
    monkeypatch.setattr(qtcore, "QEventLoop", _QuitLoop)

    def slow() -> str:
        time.sleep(0.3)
        return "done"
    assert run_file_action(slow) == "done"
    assert 1 <= len(returns) <= 60, len(returns)             # ~30 short sleeps, not a busy spin


def test_a_preset_file_removed_after_the_load_fails_in_the_writer_with_a_clear_message(
        synthetic_presets, no_folder_check, visualizers_tab, monkeypatch):
    """The catalogue answers a preset's path from its record (no disk check per lookup), so a file removed since is
    found by the writer: Save To Preset names it missing, as a prompt, never a traceback."""
    from core.settings import visualizer_preset_file as preset_file
    from ui.studio.settings_link import VisualizerSettingsStore
    from ui.styled_popup import StyledPopup
    mode = _steppable_modes()[0]
    key, value = _moved_setting(mode)
    tab = visualizers_tab(mode)
    path = vp.get_preset_file_path(mode, 0)
    path.unlink()
    assert vp.get_preset_file_path(mode, 0) == path                    # the record still names it
    assert preset_file.preset_file_state(path) == "missing"
    with pytest.raises(preset_file.PresetFileMissing):
        preset_file.save_changes_to_preset(mode, 0, {key: value})
    prompts = []
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: prompts.append((popup._title, popup._message)) or 1)
    store = VisualizerSettingsStore(tab, mode)
    store._origin = 0
    assert store._write_preset({key: value}, None) is False
    assert [title for title, _message in prompts] == ["Preset File Missing"]
    assert str(path) in prompts[0][1] and "Traceback" not in prompts[0][1]
