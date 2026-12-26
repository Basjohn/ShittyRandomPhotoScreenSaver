"""Every Qt object that Python made ends on the GUI thread, whichever thread Python's collector runs on (R-318).

A ``QObject`` without a C++ parent that hangs in a reference cycle is destroyed by the cyclic collector, on whichever
thread allocated last: a worker ran ``~QQmlEngine`` and the process died of a corrupted heap later. Two kinds of proof:

* the round trips: ``tools/qt_garbage_census.py`` watches the real display generation, the Studios and the replay rig
  being made and ended, and names every Qt object only the collector would have ended, with where it was made;
* the provocations: the collection really runs on a worker at the moment that used to be the wrong one, and the thread
  that ``destroyed`` was sent on is read.
"""
from __future__ import annotations

import gc
import logging
import threading
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer, Signal

from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import (  # noqa: F401  (fixtures)
    _fresh_start,
    _retire_manager,
    frig,
    two_displays,
)
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)
from tests.test_studio_retired_bridge import _switched_studio
from tests.test_theme_studio_lifecycle import _open as open_theme_studio
from tests.test_theme_studio_lifecycle import themes  # noqa: F401  (fixture)
from tools.qt_garbage_census import QtGarbageCensus, collect_on_a_worker

pytestmark = pytest.mark.qt


@pytest.fixture(autouse=True)
def only_the_collections_of_the_test(qt_app):
    was_enabled = gc.isenabled()
    gc.collect()
    gc.disable()
    yield
    if was_enabled:
        gc.enable()


def _deliver_the_ends(times: int = 4) -> None:
    for _ in range(times):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _watch(ends: dict, name: str, obj: QObject) -> None:
    """``ends[name]``: whether ``obj`` ended on the main thread."""
    obj.destroyed.connect(
        lambda *_a, ends=ends, name=name: ends.__setitem__(name, threading.current_thread() is threading.main_thread()),
        Qt.ConnectionType.DirectConnection)


def _collect_on_a_worker_round_the_delivery() -> None:
    """A worker collects between the end and its delivery, and again after it: what an ended owner left behind."""
    collect_on_a_worker()
    _deliver_the_ends()
    collect_on_a_worker()


def _assert_all_ended_on_the_main_thread(ends: dict, names) -> None:
    assert ends == dict.fromkeys(names, True)


def _assert_nothing_is_the_collectors(census: QtGarbageCensus, *, made_in_a_test: tuple[str, ...] = ()) -> None:
    """``made_in_a_test``: stand-ins of the driving tests, which no product code can end."""
    left = [str(orphan) for orphan in census.orphans if not orphan.made_at.startswith(made_in_a_test or ("\0",))]
    assert left == [], "Qt objects only Python's collector would end:\n" + "\n".join(left)


# the round trips ------------------------------------------------------------------------------------------------------------

def test_a_retired_display_generation_leaves_no_qt_object_to_the_collector(frig):  # noqa: F811
    with QtGarbageCensus() as census:
        manager = _fresh_start(frig)
        assert manager.displays
        manager._watch_prepared_step_inputs()                  # what a Visualizer's admission starts
        manager._drop_quick_visualizer_preparation()
        manager._watch_prepared_step_inputs()
        _retire_manager(frig.app, manager)
        frig.fresh.remove(manager)
        del manager                                            # the engine drops its reference; the end is not delivered
        census.look("the generation's end is due")
        _deliver_the_ends()
    _assert_nothing_is_the_collectors(census)


@pytest.mark.usefixtures("native_core")
def test_a_studio_opened_switched_and_closed_leaves_no_qt_object_to_the_collector():
    with QtGarbageCensus() as census:
        studio = _switched_studio()
        studio[0].close()
        del studio
        census.look("closed")
        _deliver_the_ends()
    _assert_nothing_is_the_collectors(census)


@pytest.mark.usefixtures("native_core_loaded")
def test_a_studio_whose_window_was_lost_leaves_no_qt_object_to_the_collector():
    from tests.test_waveform_studio_second_mode import Presence, ToyAdapter, ToyStore
    from ui.studio.controller import StudioController
    from ui.studio.surface import StudioWindowSurface

    class NeverShown(StudioWindowSurface):
        def show(self) -> None:
            return None

    with QtGarbageCensus() as census:
        controller = StudioController(ToyAdapter(), ToyStore(), Presence(), NeverShown)
        assert controller.open()
        controller.surface.window.deleteLater()                # destroyed by somebody else
        _deliver_the_ends()
        assert controller.state == "closed"
        del controller
        census.look("lost")
        _deliver_the_ends()
    _assert_nothing_is_the_collectors(census)


def test_a_studio_that_could_not_open_leaves_no_qt_object_to_the_collector(themes, monkeypatch):  # noqa: F811
    from tests import test_theme_studio_lifecycle as lifecycle

    def refused(*_args, **_kwargs):
        raise RuntimeError("no window")

    monkeypatch.setattr(lifecycle, "StageSurface", refused)
    monkeypatch.setattr(logging.getLogger("ui.studio.editor_controller"), "disabled", True)  # a kept record keeps the session
    with QtGarbageCensus() as census:
        controller = open_theme_studio(themes)
        assert controller.state == "closed" and themes.popups
        themes.popups.clear()
        del controller
        census.look("failed")
        _deliver_the_ends()
    _assert_nothing_is_the_collectors(census, made_in_a_test=("tests/",))


@pytest.mark.usefixtures("native_core")
def test_the_replay_rig_leaves_no_qt_object_to_the_collector():
    from tools.visualizer_replay.owner_worker_gate import OwnerRig

    with QtGarbageCensus() as census:
        replay = OwnerRig("spectrum", worker=False)
        try:
            replay.build()
        finally:
            replay.close()
        del replay
        census.look("closed")
    _assert_nothing_is_the_collectors(census)


# the provocations: a worker collects round the delivery of the end ----------------------------------------------------------

def _cycle(obj: QObject) -> QObject:
    """``obj``, whose last references will be those of a cycle."""
    garbage: list = [obj]
    garbage.append(garbage)
    return obj


class _Asks(QObject):
    asks = Signal()


@pytest.mark.parametrize("kind", [QObject, QTimer])
def test_delete_later_called_from_python_is_an_owner_and_a_signal_connected_to_it_is_not(kind):
    """What every end in the product leans on, and the trap beside it (PySide 6.12.1): the call hands the object to Qt,
    a connection to ``obj.deleteLater`` runs in C++ and leaves it Python's until the event loop comes round."""
    called, connected, asks = {}, {}, _Asks()
    obj = _cycle(kind())
    _watch(called, "object", obj)
    obj.deleteLater()
    del obj
    collect_on_a_worker()
    assert called == {}
    _deliver_the_ends()
    _assert_all_ended_on_the_main_thread(called, ["object"])
    if kind is QTimer:
        return                                                 # a timer stopped on a worker may take the process with it
    obj = _cycle(kind())
    _watch(connected, "object", obj)
    asks.asks.connect(obj.deleteLater)
    asks.asks.emit()
    del obj
    collect_on_a_worker()
    assert connected == {"object": False}


def test_a_retired_display_generation_ends_on_the_main_thread(frig):  # noqa: F811
    """The generation's engine and components, its runtimes, and the manager with what it made."""
    from PySide6.QtQml import QQmlComponent

    manager, ends = _fresh_start(frig), {}
    manager._watch_prepared_step_inputs()
    manager._prepare_quick_visualizer_next_steps()
    factory = manager._quick_scene_factory
    components = [value for value in vars(factory).values() if isinstance(value, QQmlComponent)]
    components += factory._ordinary_widget_family_components.values()
    assert len(components) > 3
    watched = {"manager": manager, "warm reporter": manager._idle_warm_reporter,
               "inputs watch": manager._prepared_step_inputs_watch[0],
               "countdown": manager._quick_visualizer_settle_edge, "factory": factory, "engine": factory._engine}
    watched.update((f"component {index}", component) for index, component in enumerate(components))
    watched.update((f"runtime {unit.screen_index}", unit.runtime) for unit in manager.displays)
    for name, obj in watched.items():
        _watch(ends, name, obj)
    names = list(watched)
    del watched, components, factory, obj
    _retire_manager(frig.app, manager)
    frig.fresh.remove(manager)
    del manager
    _collect_on_a_worker_round_the_delivery()
    _assert_all_ended_on_the_main_thread(ends, names)


def test_a_display_that_retires_alone_hands_its_runtime_to_qt():
    """A lost monitor: the manager lives on and drops the unit, so nothing holds the runtime until its end is due."""
    from rendering.quick.display_unit import QuickDisplayUnit

    class Runtime(QObject):
        retirement_completed = Signal(int)

        def close_runtime(self) -> bool:
            self.retirement_completed.emit(3)
            return True

    class Unit:                                                # what ``retire`` reads of itself
        _retired, _visualizer_owner, _ctrl_key, _runtime_generation = False, None, (3, 0), 3
        _presenter = SimpleNamespace(retire=lambda: None)
        _ctrl_coordinator = SimpleNamespace(forget=lambda _key: None)

        def _release_terminal_generation_references(self, _generation: int) -> None:
            self._runtime = None

    unit, ends = Unit(), {}
    unit._runtime = _cycle(Runtime())
    _watch(ends, "runtime", unit._runtime)
    assert QuickDisplayUnit.retire(unit)
    del unit
    _collect_on_a_worker_round_the_delivery()
    _assert_all_ended_on_the_main_thread(ends, ["runtime"])


def test_a_window_edge_left_in_a_cycle_never_loses_its_receiver_to_a_worker():
    from rendering.quick.visualizer.native_route import _WindowEdge

    class Window(QObject):
        afterRendering = Signal()

    class Route:
        def __init__(self) -> None:
            self.edge = _WindowEdge("afterRendering", self.fired)
            self.calls = 0

        def fired(self) -> None:
            self.calls += 1

    window, ends = Window(), {}
    for name in ("closed", "left"):
        route = Route()
        route.edge.arm(window)
        window.afterRendering.emit()
        QCoreApplication.processEvents()
        assert route.calls == 1                                # it still delivers
        _watch(ends, name, route.edge._receiver)
        if name == "closed":
            route.edge.close()
            assert not route.edge
        del route
        _collect_on_a_worker_round_the_delivery()
    assert ends == {"closed": True}                            # the other is the application's, idle, until it ends


@pytest.mark.usefixtures("native_core")
def test_a_closed_studio_ends_on_the_main_thread_and_its_bridge_after_the_shell():
    controller, old_bridge, _stores, surfaces = _switched_studio()
    ends: dict = {}
    watched = {"controller": controller, "bridge": controller.bridge, "surface": surfaces[-1],
               "engine": surfaces[-1].host.engine, "component": surfaces[-1].host._component,
               "replaced bridge": old_bridge}
    for name, obj in watched.items():
        _watch(ends, name, obj)
    names = list(watched)
    controller.close()
    del controller, old_bridge, _stores, surfaces, watched, obj
    _collect_on_a_worker_round_the_delivery()
    _assert_all_ended_on_the_main_thread(ends, names)
    order = list(ends)
    assert order.index("engine") < order.index("bridge") < order.index("controller")       # R-200


@pytest.mark.parametrize("fails", [False, True], ids=["closed", "failed while being built"])
def test_an_engine_session_ends_its_beat_engine_itself(fails, monkeypatch):
    """The worker process has no event loop that could end it later, and its own threads collect too."""
    from core.visualizer_engine.engine_worker import EngineSession
    from core.visualizer_engine.packet_mailbox import PacketMailbox

    reader, ends = PacketMailbox(role="reader"), {}
    configure = EngineSession._configure

    def watched(session, *args, **kwargs):
        _watch(ends, "engine", session._engine)
        if fails:
            raise RuntimeError("no configuration")
        return configure(session, *args, **kwargs)

    monkeypatch.setattr(EngineSession, "_configure", watched)
    try:
        if fails:
            with pytest.raises(RuntimeError, match="no configuration"):
                EngineSession(mapping=reader.mapping_name, mode="spectrum", runtime_generation=1)
        else:
            session = EngineSession(mapping=reader.mapping_name, mode="spectrum", runtime_generation=1)
            assert ends == {}
            session.close()
            session.close()                                    # twice is once
            del session
    finally:
        reader.close()
    collect_on_a_worker()
    _assert_all_ended_on_the_main_thread(ends, ["engine"])
