"""The preparing of the next click on the Visualizer (``engine/visualizer_next_steps.py``): when it starts, that one job
runs at a time, and that nothing it meets blocks the next one. The steps themselves: test_visualizer_prepared_steps.py.
Every case stands for a break that no other test noticed (audit of 28 Dec 2026)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QObject, Signal

import engine.visualizer_next_steps as steps_module
from core.settings.session_changes import STORE_RELOADED
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
from tests._display_manager_doubles import admit_double, bare_display_manager


class _Window(QObject):
    frameSwapped = Signal()


class _Pool:
    """Keeps what was submitted until the test runs it."""

    def __init__(self) -> None:
        self.jobs: list = []
        self.full = False

    def submit_compute_task(self, job, **_kwargs):
        if self.full:
            raise RuntimeError("no worker takes it")
        self.jobs.append(job)

    def run(self) -> None:
        self.jobs.pop(0)()


@pytest.fixture
def rig(qt_app, monkeypatch):
    from core.threading.manager import ThreadManager
    from rendering.quick.visualizer import native_route

    monkeypatch.setattr(ThreadManager, "run_on_ui_thread", staticmethod(lambda call: call()))
    monkeypatch.setattr(steps_module, "SETTLE_FRAMES", 3)
    ahead, resolved, observers = [], [], []
    monkeypatch.setattr(native_route, "load_ahead", lambda modes, _threads: ahead.append(tuple(modes)))
    activation = build_visualizer_mode_activation(("spectrum", "bubble"))
    owner = SimpleNamespace(is_retired=False, controller=SimpleNamespace(
        mode_id="spectrum", settings_model=SimpleNamespace(mode_activation=activation)))

    def observe(observer):
        observers.append(observer)
        return lambda: observers.remove(observer)

    settings = SimpleNamespace(resolve_visualizer_mode_activation=lambda mode: resolved.append(("mode", mode)),
                               prepare_visualizer_preset_steps=lambda mode: resolved.append(("presets", mode)),
                               observe_store_changes=observe)
    pool, window = _Pool(), _Window()
    manager = bare_display_manager(settings_manager=settings, _thread_manager=pool, visualizer=owner,
                                   visualizer_on=SimpleNamespace(runtime=SimpleNamespace(window=window)))
    return SimpleNamespace(manager=manager, steps=manager.visualizer_next_steps, pool=pool, window=window, ahead=ahead,
                           resolved=resolved, observers=observers, settings=settings, owner=owner)


def _present(window, count) -> None:
    for _ in range(count):
        window.frameSwapped.emit()
    QCoreApplication.processEvents()


# When it starts ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key, prepares", [
    ("widgets", True), (STORE_RELOADED, True), ("widgets.spotify_visualizer", True), ("visualizer_custom_presets", True),
    ("widgets.spotify_visualizer.mode", True), ("widgets.clock", False), ("widgets.spotify_visualizer_else", False)])
def test_a_write_of_what_the_steps_came_from_prepares_later_and_never_under_the_stores_lock(rig, key, prepares):
    rig.steps.begin()
    rig.observers[0]((key,), {})
    assert rig.steps.countdown is None                          # the store still holds its lock here
    QCoreApplication.processEvents()
    assert (rig.steps.countdown is not None) is prepares


def test_the_store_is_no_longer_watched_when_the_admission_ends(rig):
    rig.steps.begin()
    rig.steps.begin()
    assert len(rig.observers) == 1
    rig.steps.end()
    assert rig.observers == [] and rig.steps.watch is None
    rig.steps.begin()
    assert len(rig.observers) == 1


def test_a_write_without_a_visualizer_prepares_nothing(rig):
    admit_double(rig.manager)
    rig.steps.settings_written()
    assert rig.steps.countdown is None and rig.pool.jobs == []


def test_a_retired_manager_neither_prepares_nor_loads_modes(rig):
    rig.steps._submit()
    rig.manager._retired = True
    rig.steps.prepare()
    assert rig.steps.countdown is None
    rig.pool.run()
    assert rig.ahead == [] and rig.pool.jobs == []


def test_a_frame_from_before_the_disarm_is_not_counted(rig):
    rig.steps.prepare()
    rig.window.frameSwapped.emit()                              # queued, and comes after the new count begins
    rig.steps.countdown.disarm()
    rig.steps.countdown.swapped()
    assert not rig.steps.countdown.armed and rig.steps.countdown._left == 3 and rig.pool.jobs == []


def test_a_running_count_goes_on_the_new_display(rig):
    rig.steps.display_changed()
    assert rig.steps.countdown is None                          # nothing ran
    rig.steps.prepare()
    other = _Window()
    admit_double(rig.manager, rig.manager.visualizer_admission.visualizer,
                 SimpleNamespace(runtime=SimpleNamespace(window=other)))
    rig.steps.display_changed()
    _present(rig.window, 5)
    assert rig.pool.jobs == []
    _present(other, 3)
    assert len(rig.pool.jobs) == 1


# The job -----------------------------------------------------------------------------------------------------------------
def test_one_job_runs_at_a_time_and_what_was_asked_meanwhile_follows_once(rig):
    rig.steps._submit()
    rig.steps._submit()
    rig.steps._submit()
    assert len(rig.pool.jobs) == 1
    rig.pool.run()
    assert len(rig.pool.jobs) == 1
    rig.pool.run()
    assert rig.pool.jobs == []
    assert rig.resolved == [("mode", "bubble"), ("presets", "spectrum")] * 2 and rig.ahead == [("bubble",)] * 2


def test_what_was_asked_meanwhile_waits_for_a_count_that_runs(rig):
    rig.steps._submit()
    rig.steps._submit()
    rig.steps.prepare()
    rig.pool.run()
    assert rig.pool.jobs == []
    _present(rig.window, 3)
    assert len(rig.pool.jobs) == 1


def test_the_expanded_views_next_mode_is_its_own_affair(rig):
    rig.manager._expanded_display_coordinator = SimpleNamespace(blocks_ordinary_layout=True)
    rig.steps._submit()
    rig.pool.run()
    assert rig.resolved == [("presets", "spectrum")]


@pytest.mark.parametrize("broken, kept", [("resolve_visualizer_mode_activation", ("presets", "spectrum")),
                                          ("prepare_visualizer_preset_steps", ("mode", "bubble"))])
def test_one_half_that_fails_does_not_cost_the_other(rig, broken, kept):
    def fails(_mode):
        raise RuntimeError("a damaged preset")

    setattr(rig.settings, broken, fails)
    rig.steps._submit()
    rig.pool.run()
    assert rig.resolved == [kept] and rig.ahead == [("bubble",)]


def test_a_job_no_worker_took_does_not_block_the_next(rig):
    rig.pool.full = True
    rig.steps._submit()
    rig.pool.full = False
    rig.steps._submit()
    assert len(rig.pool.jobs) == 1
