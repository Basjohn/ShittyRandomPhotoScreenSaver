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
import weakref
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


def _window() -> QObject:
    from PySide6.QtQuick import QQuickWindow

    return QQuickWindow()


def _item() -> QObject:
    from PySide6.QtQuick import QQuickItem

    return QQuickItem()


def _engine() -> QObject:
    from PySide6.QtQml import QQmlEngine

    return QQmlEngine()


@pytest.mark.parametrize("kind", [QObject, QTimer, _engine, _window, _item])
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
    if kind is not QObject:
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


# what nobody closed: a receiver under the application is alive and owned, so the census passes it ----------------------------

def _receivers() -> int:
    from rendering.quick.visualizer.native_route import _EdgeReceiver

    _deliver_the_ends()
    return sum(type(child) is _EdgeReceiver for child in QCoreApplication.instance().children())


def test_a_closed_background_item_leaves_no_edge_receiver(monkeypatch):
    from rendering.quick.render.background_item import BackgroundRenderItem
    from rendering.quick.transitions import implementation_registry as registry

    class Window(QObject):
        afterRendering = Signal()

        def isExposed(self) -> bool:  # noqa: N802 - Qt's name
            return True

    ran, window, reporter, item = [], Window(), _Asks(), BackgroundRenderItem()
    monkeypatch.setattr(registry, "next_quick_transition_warm_unit", lambda _name: lambda: ran.append(1))
    monkeypatch.setattr(item, "window", lambda: window)
    before = _receivers()
    crumble = SimpleNamespace(transition_id="crumble", parameters=())
    assert item.schedule_warm_step(crumble, reporter, 1)
    assert _receivers() == before + 1
    item.close_native_layer()
    assert _receivers() == before
    assert not item.schedule_warm_step(crumble, reporter, 2)            # closed: it arms no other
    window.afterRendering.emit()
    assert _receivers() == before and ran == []


def _edges_nobody_closes(source: str) -> list[str]:
    """``Class.attribute`` of every ``_WindowEdge`` kept in ``source`` that no method of its class closes: one that reads
    the attribute and calls ``close`` on it, on what it took out of it, or on what it walks over."""
    import ast

    def makes_an_edge(node) -> bool:
        return any(isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "_WindowEdge"
                   for n in ast.walk(node))

    def attribute(node) -> str | None:
        node = node.value if isinstance(node, ast.Subscript) else node
        return node.attr if isinstance(node, ast.Attribute) and getattr(node.value, "id", "") == "self" else None

    left = []
    for owner in (n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ClassDef)):
        kept, closed, made = set(), set(), 0
        for method in (n for n in owner.body if isinstance(n, ast.FunctionDef)):
            read_as: dict[str, set] = {}
            for node in ast.walk(method):
                pairs = []
                if isinstance(node, ast.Assign):
                    if makes_an_edge(node.value):
                        made += 1
                        kept |= {name for target in node.targets if (name := attribute(target))}
                    for target in node.targets:
                        both = isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple)
                        pairs += list(zip(target.elts, node.value.elts)) if both else [(target, node.value)]
                elif isinstance(node, ast.For):
                    pairs.append((node.target, node.iter))
                for target, value in pairs:
                    if isinstance(target, ast.Name):
                        read_as.setdefault(target.id, set()).update(
                            name for n in ast.walk(value) if (name := attribute(n)))
            for node in ast.walk(method):
                if isinstance(node, ast.Attribute) and node.attr == "close":
                    closed |= {attribute(node.value)} | read_as.get(getattr(node.value, "id", ""), set())
        if made and not kept:
            left.append(f"{owner.name}: an edge kept in no attribute")
        left += [f"{owner.name}.{name}" for name in sorted(kept - closed)]
    return left


def test_every_window_edge_of_the_product_is_closed_by_its_owner():
    from pathlib import Path

    root, owners, left = Path(__file__).resolve().parents[1], [], []
    for folder in ("core", "engine", "rendering", "ui", "widgets"):
        for path in (root / folder).rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            if "_WindowEdge(" in source:
                owners.append(path.name)
                left += [f"{path.name}: {name}" for name in _edges_nobody_closes(source)]
    assert {"background_item.py", "native_background.py", "native_route.py"} <= set(owners)
    assert left == []


def test_the_check_names_an_edge_that_is_only_disarmed_negative_control():
    owner = """
class Owner:
    def arm(self):
        self._edge = _WindowEdge("afterRendering", self.fired)
        self._others["a"] = _WindowEdge("afterRendering", self.fired)
    def close(self):
        self._edge.disarm()
        for edge in self._others.values():
            edge.close()
"""
    assert _edges_nobody_closes(owner) == ["Owner._edge"]
    assert _edges_nobody_closes(owner.replace("self._edge.disarm()", "self._edge.close()")) == []


# a Studio that does not come up, or whose window goes ------------------------------------------------------------------------

@pytest.mark.usefixtures("native_core")
@pytest.mark.parametrize("fails", ["before its shell", "with its shell half built"])
def test_a_studio_that_fails_at_a_mode_switch_ends_what_it_made(fails, monkeypatch):
    """The session's bridge is new and the shell of the one before cannot end it; an engine that was built ends too."""
    from tests.test_studio_retired_bridge import TOY_MODE
    from ui.studio.controller import StudioController
    from ui.studio.surface import StudioShellHost

    controller, _old, _stores, surfaces = _switched_studio()
    made, ends = {}, {}
    if fails == "before its shell":
        def broken(studio):
            made["bridge"] = studio.bridge
            raise RuntimeError("the work did not start")

        monkeypatch.setattr(StudioController, "_start_work", broken)
    else:
        def broken(host, *_args):
            made.update(bridge=host.bridge, engine=host.engine, component=host._component)
            host.itself = host                                 # nobody's last reference ends it
            raise RuntimeError("the shell did not come up")

        monkeypatch.setattr(StudioShellHost, "_follow_pixels", broken)
    monkeypatch.setattr(logging.getLogger("ui.studio.editor_controller"), "disabled", True)
    controller.request_mode_switch(TOY_MODE)
    assert controller.state == "closed" and made
    made["controller"] = controller
    for name, obj in made.items():
        _watch(ends, name, obj)
    names = list(made)
    del controller, _old, _stores, surfaces, obj
    made.clear()
    _collect_on_a_worker_round_the_delivery()
    _assert_all_ended_on_the_main_thread(ends, names)
    order = list(ends)
    assert order.index("bridge") < order.index("controller")
    assert "engine" not in ends or order.index("engine") < order.index("bridge")


@pytest.mark.usefixtures("native_core")
def test_a_lost_studio_window_lets_its_viewport_and_route_go(monkeypatch):
    """With a real frame bound: the route's stream, its shared memory and its window edges are not the window's."""
    import time

    from tests._invisible_windows import keep_off_screen
    from tests.test_studio_native_preview import _open as open_studio
    from ui.studio import surface as surface_module

    class OffScreen(surface_module.StudioWindowSurface):
        def __init__(self, controller, *, size, present_on_show) -> None:
            super().__init__(controller)
            self.window.resize(*size)

        def show(self) -> None:
            keep_off_screen(self.window)
            self.window.show()

    failures: list = []
    monkeypatch.setattr(surface_module.logger, "exception", lambda *args: failures.append(args))
    before = _receivers()
    controller, surface = open_studio("spectrum", OffScreen)
    viewport = surface.viewport
    until = time.monotonic() + 30.0
    while viewport.route._memory is None and time.monotonic() < until:
        surface.window.update()
        QCoreApplication.processEvents()
    assert viewport.route._identity is not None and viewport.route._memory is not None      # it is bound
    assert _receivers() > before
    del surface
    controller.surface.window.deleteLater()                    # destroyed by somebody else
    _deliver_the_ends()
    assert controller.state == "closed"
    assert viewport._detached and viewport.route.closed and viewport.route._memory is None
    assert _receivers() == before and failures == []


# older ones of the same kind -------------------------------------------------------------------------------------------------

def test_a_reveal_watch_leaves_no_class_and_no_filter_behind():
    from PySide6.QtWidgets import QWidget

    from ui.studio.presence import RevealWatch

    settings, ends = QWidget(), {}
    settings.winId()
    first, second = RevealWatch(settings), RevealWatch(settings)
    assert type(first._qt_filter) is type(second._qt_filter)
    assert type(first._native_filter) is type(second._native_filter)
    for name, watch in (("disarmed", first), ("dropped", second)):
        _watch(ends, name, watch._qt_filter)
    first.disarm()
    armed, done = weakref.ref(second), weakref.ref(first)
    del first, second, watch
    _collect_on_a_worker_round_the_delivery()
    assert ends == {"disarmed": True} and done() is None
    assert armed() is not None and armed().active              # the Studio that made it is gone; it still records
    settings.deleteLater()
    del settings
    _collect_on_a_worker_round_the_delivery()
    assert armed() is None
    _assert_all_ended_on_the_main_thread(ends, ["disarmed", "dropped"])


def test_a_page_closed_during_a_city_lookup_ends_no_qt_object_on_the_lookups_thread(monkeypatch):
    from PySide6.QtWidgets import QLineEdit

    from ui.widgets.geocode_completer import GeocodeCompleter

    asked, answer, failed, ends = threading.Event(), threading.Event(), [], {}

    def fetch(_query, should_continue=None):
        asked.set()
        assert answer.wait(20)
        return ["Paris, France"]

    monkeypatch.setattr(GeocodeCompleter, "_fetch_cities", staticmethod(fetch))
    page = QLineEdit()
    completer = GeocodeCompleter(page)
    completer._pending_query = "par"
    _watch(ends, "signals", completer._signals)
    _watch(ends, "model", completer._model)

    def look_up(work) -> None:
        try:
            work("par")
        except BaseException as exc:                           # noqa: BLE001 - the pool would log it
            failed.append(repr(exc))

    worker = threading.Thread(target=look_up, args=(completer._do_fetch,))
    worker.start()
    assert asked.wait(20)
    page.deleteLater()
    del page, completer
    _deliver_the_ends()
    answer.set()
    worker.join(20)
    assert not worker.is_alive()
    collect_on_a_worker()
    assert failed == []
    _assert_all_ended_on_the_main_thread(ends, ["signals", "model"])


def test_a_page_never_ends_between_a_lookups_last_check_and_its_answer(monkeypatch):
    from PySide6.QtWidgets import QLineEdit

    from ui.widgets.geocode_completer import GeocodeCompleter

    answering, ended, failed = threading.Event(), threading.Event(), []

    class Slow:                                                # the page ends just before the signal is taken
        def __init__(self, signals) -> None:
            self.signals = signals

        @property
        def results_ready(self):
            answering.set()
            ended.wait(0.5)
            return self.signals.results_ready

    monkeypatch.setattr(GeocodeCompleter, "_fetch_cities", staticmethod(lambda _query, should_continue=None: ["Paris"]))
    page = QLineEdit()
    completer = GeocodeCompleter(page)
    completer._pending_query, completer._signals = "par", Slow(completer._signals)

    def look_up() -> None:
        try:
            completer._do_fetch("par")
        except BaseException as exc:                           # noqa: BLE001 - the pool would log it
            failed.append(repr(exc))

    worker = threading.Thread(target=look_up)
    worker.start()
    assert answering.wait(20)
    page.deleteLater()
    _deliver_the_ends()
    ended.set()
    worker.join(20)
    assert not worker.is_alive() and failed == []


def test_a_captures_scene_ends_its_component_with_its_engine():
    from PySide6.QtQml import QQmlEngine

    from rendering.quick.visualizer.native_capture import capture_stage

    engine, ends = QQmlEngine(), {}
    component, root = capture_stage(engine, (0, 0, 0), None)
    _watch(ends, "component", _cycle(component))
    root.deleteLater()
    engine.deleteLater()
    del engine, component, root
    _collect_on_a_worker_round_the_delivery()
    _assert_all_ended_on_the_main_thread(ends, ["component"])
