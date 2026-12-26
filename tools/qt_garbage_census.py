"""Which Qt objects would only Python's cyclic collector end, and where were they made?

Python's cyclic collection runs on whichever thread happens to allocate. A ``QObject`` that Python owns and that hangs in
a reference cycle is destroyed right there, so a worker may run ``~QQmlEngine`` or ``~QTimer`` and the process dies of a
corrupted heap some time later (26 Dec 2026, ``Docs/Guardrails.md``). The census finds such objects before a worker does:

* automatic collection is off, so nothing goes unseen;
* at every edge (:meth:`QtGarbageCensus.look`: each turn of the event loop that has a ``deleteLater`` to deliver, before
  it does, others as far as time allows, and wherever the driver asks) one collection with ``gc.DEBUG_SAVEALL`` hands
  over what it would have freed;
* of that, what counts is a ``QObject`` whose C++ side still lives, that Python owns (a C++ parent takes it over, and so
  does ``deleteLater()`` called from Python; a signal connected to ``obj.deleteLater`` does not), and whose type PySide
  does not keep for the main thread anyway (``ENDED_ON_THE_MAIN_THREAD``, measured);
* ``tracemalloc`` says where each was made, the garbage itself says what holds it.

The drivers are the tests and harnesses that exist. As a pytest plugin it looks at every test it runs::

    .venv/Scripts/python tools/run_turn.py -- .venv/Scripts/python -m pytest -p tools.qt_garbage_census \
        --qt-garbage-out .artifacts/scratch/census.json tests/test_settings_exit_renewal.py

``--qt-garbage-provoke`` finds nothing out and proves instead: the same edges really collect on a worker.
"""
from __future__ import annotations

import gc
import json
import threading
import time
import tracemalloc
from collections import Counter, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import shiboken6
from PySide6.QtCore import QAbstractEventDispatcher, QCoreApplication, QObject
from PySide6.QtGui import QWindow
from PySide6.QtQuick import QQuickItem
from PySide6.QtWidgets import QWidget

REPO_ROOT = Path(__file__).resolve().parents[1]
#: PySide hands these to the main thread itself, whichever thread collects (PySide 6.12.1, one object of each of 35
#: types collected on a worker). Every other ``QObject`` is destroyed on the collecting thread.
ENDED_ON_THE_MAIN_THREAD = (QWidget, QWindow, QQuickItem)
_FRAMES = 12                                     # how much of the call stack is kept for each allocation
_DRIVERS = ("tests/", "tools/", "native/core/python/")


@dataclass(frozen=True)
class Orphan:
    """One Qt object that only the collector would have ended."""

    type_name: str
    made_at: str            # the innermost line of this project that made it
    asked_by: str           # the innermost line of a test or a tool above it ("" when the product made it by itself)
    held_by: str            # the cycle it is in, or what it hangs on
    edge: str

    @property
    def by_the_product(self) -> bool:
        return bool(self.made_at) and not self.made_at.startswith(_DRIVERS)

    def __str__(self) -> str:
        by = f", for {self.asked_by}" if self.asked_by and self.asked_by != self.made_at else ""
        return f"{self.type_name} made at {self.made_at or 'an unknown place'}{by} ({self.edge}); {self.held_by}"


def ends_where_it_is_collected(obj: object) -> bool:
    """A living ``QObject`` that Python owns and that PySide would destroy on the collecting thread."""
    return (isinstance(obj, QObject) and not isinstance(obj, ENDED_ON_THE_MAIN_THREAD)
            and shiboken6.isValid(obj) and shiboken6.ownedByPython(obj))


def collect_on_a_worker() -> None:
    """One full collection on a thread that is not the main one: what the interpreter does at any allocation there."""
    worker = threading.Thread(target=gc.collect, name="collects")
    worker.start()
    worker.join()


def _name(obj: object) -> str:
    kind = type(obj)
    if kind.__name__ in {"function", "method", "builtin_function_or_method"}:
        return f"{getattr(obj, '__qualname__', kind.__name__)}()"
    return kind.__qualname__


def _made(obj: object) -> tuple[str, str]:
    trace = tracemalloc.get_object_traceback(obj)
    lines: list[str] = []
    for frame in reversed(list(trace or ())):                       # innermost first
        try:
            lines.append(f"{Path(frame.filename).resolve().relative_to(REPO_ROOT).as_posix()}:{frame.lineno}")
        except ValueError:
            continue
    made = next((line for line in lines if not line.startswith((".venv", "tools/qt_garbage_census"))), "")
    return made, next((line for line in lines if line.startswith(_DRIVERS)), "")


class _Holders:
    """Who refers to whom inside one collection's garbage."""

    def __init__(self, garbage: list[object]) -> None:
        self._by_id = {id(obj): obj for obj in garbage}
        self._referrers: dict[int, list[int]] = {}
        for key, obj in self._by_id.items():
            for held in gc.get_referents(obj):
                if id(held) in self._by_id:
                    self._referrers.setdefault(id(held), []).append(key)

    def describe(self, obj: object) -> str:
        """The shortest way back to itself, else the nearest holders."""
        start, came_from, queue = id(obj), {id(obj): 0}, deque([id(obj)])
        order: list[int] = []
        while queue:
            node = queue.popleft()
            for holder in self._referrers.get(node, ()):
                if holder == start:
                    path = [node]
                    while path[-1] != start:
                        path.append(came_from[path[-1]])
                    return "in a cycle: " + " <- ".join(_name(self._by_id[key]) for key in (*reversed(path), start))
                if holder not in came_from:
                    came_from[holder] = node
                    queue.append(holder)
                    order.append(holder)
        return "held by " + (" <- ".join(_name(self._by_id[key]) for key in order[:6]) or "nothing the collector sees")


class QtGarbageCensus:
    """Use as a context on the main thread; ``orphans`` is what was found, each object once."""

    def __init__(self, *, every_turn: bool = True, provoke: bool = False) -> None:
        self.orphans: list[Orphan] = []
        self.looks = 0
        self._every_turn = every_turn
        self._provoke = provoke
        self._looking = False
        self._dispatcher: Any = None
        self._deliver: Any = None
        self._was_enabled = True
        self._own_trace = False
        self._delete_later: Any = None
        self._due = False                        # something was given to deleteLater and is not delivered yet
        self._not_before = 0.0

    def __enter__(self) -> "QtGarbageCensus":
        self._was_enabled = gc.isenabled()
        gc.disable()
        gc.collect()
        gc.freeze()                              # what existed before is not looked at, and not walked at every turn
        if not tracemalloc.is_tracing():
            tracemalloc.start(_FRAMES)
            self._own_trace = True
        self._dispatcher = QAbstractEventDispatcher.instance() if self._every_turn else None
        if self._dispatcher is not None:
            self._dispatcher.awake.connect(self._turn)       # before the turn's posted events: a deleteLater still waits
            self._deliver = QCoreApplication.sendPostedEvents       # what a driver without an event loop calls instead
            QCoreApplication.sendPostedEvents = staticmethod(self._look_and_deliver)
            self._delete_later = QObject.deleteLater
            QObject.deleteLater = self._note_the_end()
        return self

    def __exit__(self, *_exc: object) -> None:
        if self._dispatcher is not None:
            self._dispatcher.awake.disconnect(self._turn)
            self._dispatcher = None
            QCoreApplication.sendPostedEvents = staticmethod(self._deliver)
            QObject.deleteLater = self._delete_later
        try:
            self.look("at the end")
        finally:
            gc.unfreeze()
            if self._own_trace:
                tracemalloc.stop()
            if self._was_enabled:
                gc.enable()

    def _note_the_end(self) -> Any:
        def noted(obj: QObject) -> None:
            self._due = True
            self._delete_later(obj)

        return noted

    def _turn(self) -> None:
        started = time.perf_counter()
        if self._due or started >= self._not_before:
            self.look("in the event loop")
            now = time.perf_counter()
            self._not_before = now + 4.0 * (now - started)      # a turn that ends nothing: a fifth of the time at most

    def _look_and_deliver(self, *args: Any) -> None:
        self._turn()
        self._deliver(*args)

    def look(self, edge: str) -> list[Orphan]:
        """One edge: what would a collection end here? What it finds is then freed, on this thread."""
        if self._looking or threading.current_thread() is not threading.main_thread():
            return []
        self._looking = True
        try:
            self.looks += 1
            self._due = False
            if self._provoke:
                collect_on_a_worker()
                return []
            return self._take(edge)
        finally:
            self._looking = False

    def _take(self, edge: str) -> list[Orphan]:
        flags = gc.get_debug()
        gc.set_debug(flags | gc.DEBUG_SAVEALL)
        try:
            gc.collect()
        finally:
            gc.set_debug(flags)
        garbage = list(gc.garbage)
        gc.garbage.clear()
        found: list[Orphan] = []
        lost = [obj for obj in garbage if ends_where_it_is_collected(obj)]
        if lost:
            holders = _Holders(garbage)
            for obj in lost:
                kind = type(obj)
                found.append(Orphan(f"{kind.__module__}.{kind.__qualname__}", *_made(obj), holders.describe(obj), edge))
            del holders, obj
        if garbage:
            del garbage, lost
            gc.collect()
        self.orphans += found
        return found


def table(orphans: Iterable[Orphan]) -> list[dict[str, Any]]:
    """Type and place, most numerous first."""
    groups: dict[tuple[str, str], list[Orphan]] = {}
    for orphan in orphans:
        groups.setdefault((orphan.type_name, orphan.made_at), []).append(orphan)
    rows = [{"type": kind, "made_at": place, "count": len(group), "product": group[0].by_the_product,
             "asked_by": sorted({o.asked_by for o in group if o.asked_by})[:8],
             "edges": dict(Counter(o.edge for o in group)),
             "held_by": [text for text, _n in Counter(o.held_by for o in group).most_common(3)]}
            for (kind, place), group in groups.items()]
    return sorted(rows, key=lambda row: (not row["product"], -row["count"], row["made_at"]))


# ------------------------------------------------------------------------------------------------- the pytest plugin

def pytest_addoption(parser: Any) -> None:
    group = parser.getgroup("qt garbage census")
    group.addoption("--qt-garbage-out", default="", help="where the census is written (JSON); default: only printed")
    group.addoption("--qt-garbage-provoke", action="store_true", help="collect on a worker at every edge instead")


def pytest_configure(config: Any) -> None:
    config._qt_garbage = []
    if not config.getoption("--qt-garbage-provoke"):
        tracemalloc.start(_FRAMES)               # for the whole session: a module's fixture outlives one test


def _pytest_protocol(item: Any, nextitem: Any):
    config = item.config
    with QtGarbageCensus(provoke=config.getoption("--qt-garbage-provoke")) as census:
        item._qt_garbage_census = census
        yield
    del item._qt_garbage_census
    config._qt_garbage += [(item.nodeid, orphan) for orphan in census.orphans]


def _pytest_call(item: Any):
    yield
    census = getattr(item, "_qt_garbage_census", None)
    if census is not None:
        census.look("after the test's body")


try:
    import pytest
except ImportError:                              # the census itself needs no pytest
    pass
else:
    pytest_runtest_protocol = pytest.hookimpl(hookwrapper=True)(_pytest_protocol)
    pytest_runtest_call = pytest.hookimpl(hookwrapper=True)(_pytest_call)


def pytest_terminal_summary(terminalreporter: Any, config: Any) -> None:
    rows = table(orphan for _test, orphan in config._qt_garbage)
    terminalreporter.section("Qt objects only the collector would end")
    for row in rows:
        terminalreporter.write_line(f"{'PRODUCT' if row['product'] else 'rig    '} {row['count']:5} {row['type']}  "
                                    f"{row['made_at']}  {row['edges']}")
        for text in row["held_by"]:
            terminalreporter.write_line(f"               {text}")
    if not rows:
        terminalreporter.write_line("none")
    if out := config.getoption("--qt-garbage-out"):
        tests: dict[str, int] = Counter(test for test, _orphan in config._qt_garbage)
        Path(out).write_text(json.dumps({"rows": rows, "tests": tests}, indent=1), encoding="utf-8")


__all__ = ["ENDED_ON_THE_MAIN_THREAD", "Orphan", "QtGarbageCensus", "collect_on_a_worker",
           "ends_where_it_is_collected", "table"]
