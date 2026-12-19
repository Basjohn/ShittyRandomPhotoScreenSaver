"""The settings package touches no file on the GUI thread once a process runs (Settings_Architecture_For_Growth.md,
proposal 8).

Every settings write goes to the ordered writer (``JsonSettingsStore.sync`` only admits a snapshot); the preset
catalogue is read whole at startup (the settings load resolves every mode's preset index) and checked against the disk by its
disk owner (``visualizer_presets.check_presets_on_disk``), and what the GUI thread asks of it (a preset's file, the
presets folder) is answered from memory. These tests run the
saver's clicks, a display move's Save, Settings opening a mode page, a Settings edit and Studio edits with every
file-system entry point watched (``tests/_gui_thread_disk_watch.py``), and fail on any call the settings package makes
from the GUI thread. Not watched: a profile's startup load (the store's construction, which also reads every catalogue) and explicit file
actions (Save To Preset, Save Preset As, import and export), each its own user's request. Fresh default stores only.
"""
from __future__ import annotations

import threading

import pytest

from core.settings import visualizer_presets as vp
from tests import _gui_thread_disk_watch as disk
from tests import _settings_cost_counters as cost_counters
from tests.test_settings_visualizer_route_write_cost import (
    KEY_LOCAL_VISUALIZER_SETTINGS,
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
    for key in KEY_LOCAL_VISUALIZER_SETTINGS:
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
            "enabled": True, "visualizers_enabled": True, "mode": mode,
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
