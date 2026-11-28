"""A finished orbit's save and a camera reset write the view with their settings cost off the GUI thread.

The operator's 28 Nov 23:40 run stalled the GUI 131-136 ms at each orbit save and camera reset: both roots read
(deep copies), the section normalised twice, the Custom cache normalised and the publication copied, all on the frame
path (50-70 ms of it on the real profile, the rest load). The write is now prepared on COMPUTE and the GUI commits it
without normalising; one the store moved past is rebuilt against the current store.
"""
from __future__ import annotations

import threading
from copy import deepcopy

import pytest

import core.settings.settings_manager as settings_module
from core.settings.visualizer_presets import get_custom_preset_index
from tests.test_visualizer_view_orbit import _DEFAULTS, _host

_MODE = "extruded_spectrum"


class _DeferredCompute:
    """COMPUTE as the product has it (the callback runs on the worker), started when the test says so."""

    def __init__(self):
        self.tasks = []

    def submit_compute_task(self, func, *args, callback=None, category="", **kwargs):
        self.tasks.append((func, args, kwargs, callback))
        return f"task{len(self.tasks)}"

    def run_all_on_a_worker(self):
        from core.threading.manager import TaskResult

        tasks, self.tasks = self.tasks, []

        def work():
            for func, args, kwargs, callback in tasks:
                try:
                    result = TaskResult(success=True, result=func(*args, **kwargs), task_id="t")
                except Exception as exc:  # pragma: no cover - surfaces in the assertions
                    result = TaskResult(success=False, error=exc, task_id="t")
                if callback is not None:
                    callback(result)

        worker = threading.Thread(target=work)
        worker.start()
        worker.join()


def _settings(tmp_path, name):
    from core.settings.settings_manager import SettingsManager

    settings = SettingsManager(application=f"view_persist_{name}", storage_base_dir=tmp_path / name)
    section = {**deepcopy(_DEFAULTS), "mode": _MODE, f"preset_{_MODE}": get_custom_preset_index(_MODE)}
    settings.replace_visualizer_runtime_preset_state(section, {})
    return settings


def _manager(settings, thread_manager):
    from types import SimpleNamespace

    from tests._display_manager_doubles import bare_display_manager, visualizer_owner_double

    controller = SimpleNamespace(mode_id=_MODE, presentation_state=_host())
    return bare_display_manager(
        _quick_visualizer_owner=visualizer_owner_double(controller),
        _quick_view_orbit_pending=None,
        settings_manager=settings,
        _thread_manager=thread_manager,
        _widgets_config_snapshot={},
        _refresh_all_quick_context_menus=lambda: None,
        _refresh_quick_visualizer_edit_content_envelope=lambda: None,
    )


def _orbit_and_release(manager):
    from engine.display_manager import DisplayManager

    for _ in range(12):
        DisplayManager._orbit_quick_visualizer_view(manager, 0.5, 0.25)
    DisplayManager._persist_quick_visualizer_view(manager)


@pytest.fixture
def gui_costs(monkeypatch):
    """Whole-section normalisations and settings reads made on the GUI (main) thread."""
    seen = {"normalize": 0, "get": 0}
    real_normalize = settings_module.normalize_visualizer_section_mapping
    real_get = settings_module.SettingsManager.get

    def normalize(*args, **kwargs):
        if threading.current_thread() is threading.main_thread():
            seen["normalize"] += 1
        return real_normalize(*args, **kwargs)

    def get(self, *args, **kwargs):
        if threading.current_thread() is threading.main_thread():
            seen["get"] += 1
        return real_get(self, *args, **kwargs)

    monkeypatch.setattr(settings_module, "normalize_visualizer_section_mapping", normalize)
    monkeypatch.setattr(settings_module.SettingsManager, "get", get)
    return seen


def test_an_orbit_save_normalises_and_reads_nothing_on_the_gui_and_stores_what_the_synchronous_save_stores(
        tmp_path, qt_app, gui_costs):
    from PySide6.QtCore import QCoreApplication

    # The reference: the same orbit saved synchronously (no worker).
    reference = _settings(tmp_path, "reference")
    _orbit_and_release(_manager(reference, None))
    expected = reference.get("widgets.spotify_visualizer")

    settings = _settings(tmp_path, "deferred")
    compute = _DeferredCompute()
    manager = _manager(settings, compute)
    gui_costs.update(normalize=0, get=0)
    _orbit_and_release(manager)
    assert gui_costs == {"normalize": 0, "get": 0}      # the old save normalised twice and read both roots here
    assert len(compute.tasks) == 1
    compute.run_all_on_a_worker()
    QCoreApplication.processEvents()                      # the GUI commit
    assert gui_costs == {"normalize": 0, "get": 0}        # the commit normalises nothing either
    assert settings.get("widgets.spotify_visualizer") == expected
    assert manager._widgets_config_snapshot["spotify_visualizer"][f"{_MODE}_turn"] == expected[f"{_MODE}_turn"]


def test_a_write_the_store_moved_past_is_rebuilt_against_the_current_store(tmp_path, qt_app):
    from PySide6.QtCore import QCoreApplication

    settings = _settings(tmp_path, "moved")
    compute = _DeferredCompute()
    manager = _manager(settings, compute)
    _orbit_and_release(manager)
    compute.run_all_on_a_worker()                          # prepared against the store as it was
    settings.set("widgets.spotify_visualizer.mode", "bubble")   # another write lands before the commit
    QCoreApplication.processEvents()
    stored = settings.get("widgets.spotify_visualizer")
    live = manager._quick_visualizer_owner.controller.presentation_state
    from widgets.spotify_visualizer.view_orbit import view_orbit_values

    assert stored["mode"] == "bubble"                      # the other write survives
    assert {key: stored[key] for key in view_orbit_values(live, _MODE)} == pytest.approx(
        view_orbit_values(live, _MODE))                     # and the view is saved


def test_retirement_writes_a_view_still_on_compute_once(tmp_path, qt_app):
    from PySide6.QtCore import QCoreApplication

    from engine.display_manager import DisplayManager

    settings = _settings(tmp_path, "retire")
    compute = _DeferredCompute()
    manager = _manager(settings, compute)
    _orbit_and_release(manager)
    before = settings.get("widgets.spotify_visualizer")
    DisplayManager._drain_quick_view_persist(manager)
    after = settings.get("widgets.spotify_visualizer")
    assert after != before                                 # written by the drain
    revision = settings._store_state_revision()
    compute.run_all_on_a_worker()
    QCoreApplication.processEvents()
    assert settings._store_state_revision() == revision    # the late worker result writes nothing
