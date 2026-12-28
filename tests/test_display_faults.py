"""One display of several fails, or its turn comes late, and the others go on: real units on the screens there are (one screen may
stand in for several). No window is shown."""
from __future__ import annotations

import gc
import importlib
from itertools import count as counted
from types import SimpleNamespace
import weakref

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QGuiApplication
from shiboken6 import isValid

from core.threading.manager import ThreadManager
from engine import display_manager as module
from engine.displays_look import DisplaysLook
from engine.layout_slot_previews import LayoutSlotPreviews
from rendering.quick.display_unit import QuickDisplayUnit
from rendering.quick.window import QuickDisplayWindow
from tests._display_manager_doubles import admit_double

_GENERATIONS = counted(9100)


def _settle(turns: int = 30) -> None:
    for _ in range(turns):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def displays_on(qt_app, monkeypatch):
    """``displays_on(count)``: a manager that believes in ``count`` screens."""
    made = []

    def make(count: int, **kwargs):
        real = list(QGuiApplication.screens())
        screens = [real[index % len(real)] for index in range(count)]
        monkeypatch.setattr(module, "QGuiApplication", SimpleNamespace(screens=lambda: list(screens)))
        monkeypatch.setattr(module.DisplayManager, "_get_allowed_screen_indices", lambda _self, n: set(range(n)))
        manager = module.DisplayManager(runtime_generation=next(_GENERATIONS), **kwargs)
        made.append(manager)
        return manager

    yield make
    for manager in made:
        if manager.displays:
            manager.cleanup()
        if not manager._retired:
            manager.retire_runtime()
    _settle()


@pytest.fixture
def shows(monkeypatch):
    """The screens in the order they were shown. ``shows.refuse`` holds those that cannot be."""
    class Shows(list):
        refuse: set[int] = set()

    shown = Shows()

    def show(unit) -> None:
        if unit.screen_index in shown.refuse:
            raise RuntimeError("this display refuses to show")
        shown.append(unit.screen_index)

    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", show)
    return shown


def _windows(manager) -> list[QuickDisplayWindow]:
    return [window for window in QGuiApplication.allWindows()
            if isinstance(window, QuickDisplayWindow) and int(window._runtime_generation) == manager._runtime_generation]


# Each in its turn ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("count", [2, 3, 4])
def test_every_display_is_shown_once_and_in_order(displays_on, shows, qtbot, count) -> None:
    assert displays_on(count).initialize_displays() == count
    assert shows == [0]
    qtbot.waitUntil(lambda: len(shows) == count, timeout=3000)
    qtbot.wait(module.STAGGER_MS)
    assert shows == list(range(count))


def test_a_display_whose_start_has_ended_is_not_shown_any_more(displays_on, shows, qtbot) -> None:
    manager = displays_on(3)
    manager.initialize_displays()
    late = manager.displays[1:]
    manager.cleanup()
    manager.displays = late                             # as if they had refused to retire
    qtbot.wait(3 * module.STAGGER_MS)
    manager.displays = []
    assert shows == [0]


def test_a_display_that_left_before_its_turn_is_not_shown(displays_on, shows, qtbot) -> None:
    manager = displays_on(3)
    manager.initialize_displays()
    gone = manager.displays.pop(1)
    qtbot.waitUntil(lambda: 2 in shows, timeout=3000)
    manager._begin_quick_unit_retirement(gone)
    assert shows == [0, 2]


# One that cannot be shown ----------------------------------------------------------------------------------------------
def test_the_others_go_on_when_one_cannot_be_shown(displays_on, shows, qtbot, monkeypatch) -> None:
    shows.refuse = {1}
    manager = displays_on(2)
    first_frames, bound = [], []
    manager.authoritative_first_frames_ready.connect(first_frames.append)
    manager.initialize_displays()
    stays = manager.displays[0]
    admit_double(manager, manager.visualizer_admission.visualizer, stays)
    monkeypatch.setattr(manager.expanded_overlays, "bind_media", bound.append)
    manager.startup_reveal.wallpaper_screens.add(0)
    qtbot.waitUntil(lambda: manager.displays == [stays], timeout=3000)
    admit_double(manager, manager.visualizer_admission.visualizer)
    assert first_frames == [manager._runtime_generation]        # it waits for the failed one no longer
    assert bound == [stays]                                     # Now Playing has its card again
    qtbot.waitUntil(lambda: not manager._retiring_quick_units, timeout=5000)
    keys = stays.runtime.input_controller
    keys.set_ctrl_held(True)
    assert keys.is_ctrl_mode_active()


# One that cannot be built ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("fails_in", ["its connections", "its cards", "its look"])
def test_a_display_that_cannot_be_finished_leaves_nothing_behind(displays_on, shows, monkeypatch, fails_in) -> None:
    built = []
    create = module.create_quick_display_unit

    def remember(**kwargs):
        unit = create(**kwargs)
        built.append(weakref.ref(unit.runtime))
        return unit

    def failing(do, screen_of):
        def then_refuse(*args, **kwargs):
            answer = do(*args, **kwargs)
            if screen_of(*args) == 1:
                raise RuntimeError("this display cannot be finished")
            return answer
        return then_refuse

    monkeypatch.setattr(module, "create_quick_display_unit", remember)
    if fails_in == "its connections":                   # half of them made
        monkeypatch.setattr(LayoutSlotPreviews, "attach", failing(LayoutSlotPreviews.attach, lambda _slots, unit: unit.screen_index))
    elif fails_in == "its cards":
        monkeypatch.setattr(QuickDisplayUnit, "bind_families", failing(QuickDisplayUnit.bind_families,
                                                                       lambda unit: unit.screen_index))
    else:
        monkeypatch.setattr(DisplaysLook, "configure", failing(DisplaysLook.configure, lambda _look, unit: unit.screen_index))
    gc.disable()                                        # the collector may end no window: it runs on any thread (R-318)
    try:
        manager = displays_on(2)
        assert manager.initialize_displays() == 1
        assert list(manager._retiring_quick_units) == [1]       # the end of these displays waits for it
        _settle()
        assert not manager._retiring_quick_units and len(_windows(manager)) == 1
        assert isValid(built[0]()) and not (built[1]() and isValid(built[1]()))     # pytest's log may hold its shell
        manager.cleanup()
        manager.retire_runtime()
        _settle(200)
        assert _windows(manager) == []
    finally:
        gc.enable()


@pytest.mark.parametrize("part", ["runtime.QuickTransitionController", "display_unit.QuickDisplayPresenter"])
def test_a_display_that_fails_while_it_is_put_together_leaves_no_window(displays_on, shows, monkeypatch, part) -> None:
    """Nobody has it yet, so nobody could retire it."""
    file, name = part.split(".")
    place = importlib.import_module(f"rendering.quick.{file}")
    real, made = getattr(place, name), []

    def second_refuses(*args, **kwargs):
        made.append(True)
        if len(made) == 2:
            raise RuntimeError("this display cannot be put together")
        return real(*args, **kwargs)

    monkeypatch.setattr(place, name, second_refuses)
    gc.disable()
    try:
        manager = displays_on(2)
        assert manager.initialize_displays() == 1
        assert manager._quick_ctrl_coordinator.listener_count == 1 and not manager._retiring_quick_units
        _settle()
        assert len(_windows(manager)) == 1
    finally:
        gc.enable()


@pytest.mark.parametrize("fails_in", ["the Visualizer", "the desktop's picture"])
def test_the_displays_are_shown_without_what_cannot_be_built(displays_on, shows, qtbot, monkeypatch, fails_in) -> None:
    from engine import startup_reveal

    def refuse(*_args, **_kwargs):
        raise RuntimeError("not today")

    manager = displays_on(2, desktop_startup_crossfade_enabled=True)
    if fails_in == "the Visualizer":
        monkeypatch.setattr(manager.visualizer_admission, "admit", refuse)
        monkeypatch.setattr(manager.startup_reveal, "seed_from_desktop", lambda _displays: None)
    else:
        monkeypatch.setattr(startup_reveal, "capture_startup_desktop_pixmap", refuse)
    assert manager.initialize_displays() == 2
    qtbot.waitUntil(lambda: shows == [0, 1], timeout=3000)
    assert manager.startup_reveal.desktop_screens == set()


# The end of them all ---------------------------------------------------------------------------------------------------
def test_a_display_that_does_not_quiesce_keeps_none_from_its_end(displays_on, shows, monkeypatch) -> None:
    manager = displays_on(3)
    manager.initialize_displays()
    units, asked = list(manager.displays), []

    def quiesce(unit) -> None:
        asked.append(unit.screen_index)
        if unit.screen_index == 1:
            raise RuntimeError("its window is gone")

    monkeypatch.setattr(QuickDisplayUnit, "quiesce", quiesce)
    manager.quiesce_all()
    assert asked == [0, 1, 2]
    manager.cleanup()
    assert manager.displays == [] and all(unit.is_retired for unit in units)


def test_a_monitor_change_that_leaves_every_display_alone_builds_none_again(displays_on, shows) -> None:
    manager = displays_on(len(QGuiApplication.screens()), thread_manager=ThreadManager())
    kept, changed = [], []
    manager.displays_kept.connect(lambda: kept.append(True))
    manager.monitors_changed.connect(changed.append)
    manager.initialize_displays()
    manager.monitor_watch.signature = ()                # another monitor than these came or went
    manager.monitor_watch._look("a monitor SRPSS is not shown on")
    assert kept == [True] and changed == []
