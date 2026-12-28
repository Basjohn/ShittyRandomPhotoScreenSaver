"""A camera orbit and a camera reset inside the invisible live check (``tools/visualizer_live_check.py --orbit-reset``).

At the first requested time the runner makes the production orbit gesture on the shown display's runtime: a short
drag (``view_orbit_requested`` steps, as ``RuntimeInputOwner`` emits them for a drag) and its release
(``view_orbit_finished``), so ``VisualizerView.save`` (``engine.visualizer_view``) saves the view. At the second time it
makes the camera reset (``view_camera_reset_requested``: the R key and the card glyph's one route,
``VisualizerView.reset``). Both write the view inside their handler through
``store`` (``SettingsManager.write_visualizer_view``: only the view's keys, on the GUI).

* **Recorded per gesture** (``view_orbit.json``, written after every edge): when it fired, and every GUI call of the
  write's path with its ``perf_counter_ns`` begin and end (the frame trace's clock): the gesture's own handler
  (``save``, ``reset``), the view write inside them (``store``), and any
  context-menu refresh (neither gesture makes one since 18 Dec: a recorded one is a regression).
* **Read from the trace** (``analyse_view_orbit``): for each gesture's handler that holds a view write, the swap
  intervals on the GUI's screens that overlap it, the largest one, and whether it is past the budget (``LATE_MS`` of
  the live check).
* **Fails the run:** a gesture that never fired, a write that never committed, a write no swap interval surrounds
  (nothing judged it), or the process ending before the ``--exit-after`` deadline.
"""
from __future__ import annotations

import json
import time
import weakref
from functools import partial
from pathlib import Path

from tools.live_check_settings_roundtrip import EXIT_AFTER_REASON, parse_settings_roundtrip

#: The drag: this many orbit steps (turn, tilt) one ``DRAG_STEP_MS`` apart, then the release.
DRAG_STEPS = 12
DRAG_STEP_MS = 16
DRAG_STEP = (0.5, 0.0)
#: The GUI calls timed on the write's path: the view's, and the display manager's.
TIMED_VIEW_CALLS = ("save", "reset", "store")
TIMED_MANAGER_CALLS = ("_refresh_all_quick_context_menus",)
#: The call that stores the view (inside the gesture's handler).
WRITE_CALL = "store"


def parse_orbit_reset(text: str) -> list[float]:
    """``ORBIT_AT,RESET_AT`` seconds after the runner starts -> the two times, the orbit first."""
    try:
        times = parse_settings_roundtrip(text)
    except ValueError as exc:
        raise ValueError(str(exc).replace("--settings-roundtrip", "--orbit-reset")) from None
    if len(times) != 2:
        raise ValueError(f"--orbit-reset takes two times (the orbit, then the reset), got {text!r}")
    return times


class ViewOrbitDriver:
    """Runner side: schedules the orbit and the reset on the engine's display manager and times the write's path."""

    def __init__(self, times, *, began: float, state_path: Path | None = None) -> None:
        self.times = list(times)
        self.began = float(began)
        self.state_path = Path(state_path) if state_path is not None else None
        self.gestures: list[dict] = []
        self.calls: list[dict] = []
        self.events: list[dict] = []
        self.exit: dict | None = None
        self._engine_ref = None
        self._revealed = False
        self._depth = 0

    def install(self, *, engine_class=None, manager_class=None, view_class=None, patch=setattr) -> None:
        if engine_class is None:
            from engine.screensaver_engine import ScreensaverEngine as engine_class
        if manager_class is None:
            from engine.display_manager import DisplayManager as manager_class
        if view_class is None:
            from engine.visualizer_view import VisualizerView as view_class
        driver = self
        initialize = engine_class.initialize

        def initialize_and_schedule(engine, *args, **kwargs):
            result = initialize(engine, *args, **kwargs)
            if result and driver._engine_ref is None:
                driver.attach(engine)
            return result

        stop = engine_class.stop

        def recorded_stop(engine, *args, **kwargs):
            try:
                return stop(engine, *args, **kwargs)
            finally:
                if kwargs.get("reason") == EXIT_AFTER_REASON:
                    driver._event("exit_after_stop")

        reveal = engine_class._freeze_revealed_generation

        def recorded_reveal(engine, *args, **kwargs):
            try:
                return reveal(engine, *args, **kwargs)
            finally:
                driver._revealed = True
                driver._event("reveal")

        patches = [(engine_class, "initialize", initialize_and_schedule), (engine_class, "stop", recorded_stop),
                   (engine_class, "_freeze_revealed_generation", recorded_reveal)]
        for timed_class, names in ((view_class, TIMED_VIEW_CALLS), (manager_class, TIMED_MANAGER_CALLS)):
            for name in names:
                patches.append((timed_class, name, self._timed(name, getattr(timed_class, name))))
        for owner, name, value in patches:
            patch(owner, name, value)

    def _timed(self, name: str, function):
        driver = self

        def timed(timed_self, *args, **kwargs):
            begin = time.perf_counter_ns()
            driver._depth += 1
            try:
                return function(timed_self, *args, **kwargs)
            finally:
                driver._depth -= 1
                end = time.perf_counter_ns()
                if driver.gestures:
                    driver.calls.append({"call": name, "gesture": driver.gestures[-1]["kind"], "depth": driver._depth,
                                         "begin_ns": begin, "end_ns": end, "ms": round((end - begin) / 1e6, 3)})
                    if driver._depth == 0:
                        driver._flush()

        return timed

    def attach(self, engine) -> None:
        from PySide6.QtCore import QTimer

        self._engine_ref = weakref.ref(engine)
        now = time.monotonic()
        for kind, at in zip(("orbit", "reset"), self.times):
            QTimer.singleShot(max(0, int(round((self.began + at - now) * 1000.0))), engine, partial(self.fire, kind))
        self._event("armed", times=self.times)

    @staticmethod
    def _runtime(engine):
        """The first live Quick display's runtime (the one whose input signals the gestures arrive on)."""
        manager = getattr(engine, "display_manager", None)
        for display in tuple(getattr(manager, "displays", ()) or ()):
            runtime = getattr(display, "runtime", None)
            if not getattr(display, "is_retired", True) and hasattr(runtime, "view_orbit_requested"):
                return runtime
        return None

    def fire(self, kind: str) -> None:
        engine = self._engine_ref() if self._engine_ref is not None else None
        runtime = self._runtime(engine) if engine is not None else None
        if runtime is None or not self._revealed:
            self._event("not_fired", kind=kind, revealed=self._revealed)
            return
        from PySide6.QtCore import QTimer

        record = {"kind": kind, "fired_at": self._now(), "fired_ns": time.perf_counter_ns()}
        self.gestures.append(record)
        if kind == "reset":
            runtime.view_camera_reset_requested.emit()
            record["released_ns"] = time.perf_counter_ns()
            self._flush()
            return
        for step in range(DRAG_STEPS):
            QTimer.singleShot(step * DRAG_STEP_MS, engine, partial(runtime.view_orbit_requested.emit, *DRAG_STEP))

        def release():
            record["released_ns"] = time.perf_counter_ns()
            runtime.view_orbit_finished.emit()
            self._flush()

        QTimer.singleShot(DRAG_STEPS * DRAG_STEP_MS, engine, release)
        self._flush()

    def _now(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def _event(self, name: str, **fields) -> None:
        self.events.append({"event": name, "at": self._now(), **fields})
        self._flush()

    def finish(self) -> None:
        self.exit = {"at": self._now()}
        self._flush()

    def state(self) -> dict:
        return {"times": self.times, "gestures": self.gestures, "calls": self.calls, "events": self.events,
                "exit": self.exit}

    def _flush(self) -> None:
        if self.state_path is not None:
            self.state_path.write_text(json.dumps(self.state(), indent=1), encoding="utf-8")


def trace_swaps(path: Path) -> dict[int, list[int]]:
    """The frame trace's Visualizer swaps by screen, perf_counter ns: the Python node's (``FRAME_SWAP``) and the native
    route's (``NATIVE_VISUALIZER_SWAP`` after its own ``NATIVE_VISUALIZER_DRAW``, as the live check pairs them). On
    Vulkan the native route draws and only the second kind is recorded, so reading the first alone judged nothing."""
    from core.performance.frame_trace import FrameTraceEvent
    from tools.frame_trace_report import HEADER, RECORD, _read_trace_chain

    raw, _segments = _read_trace_chain(path)
    out: dict[int, list[int]] = {}
    native_draws: dict[tuple, int] = {}
    native_swaps: dict[tuple, int] = {}
    for i in range((len(raw) - HEADER.size) // RECORD.size):
        ts, event, screen, revision, _logical, aux = RECORD.unpack_from(raw, HEADER.size + i * RECORD.size)
        if event == FrameTraceEvent.FRAME_SWAP:
            out.setdefault(int(screen), []).append(int(ts))
        elif event == FrameTraceEvent.NATIVE_VISUALIZER_DRAW:
            native_draws[(screen, aux, revision)] = int(ts)
        elif event == FrameTraceEvent.NATIVE_VISUALIZER_SWAP:
            key = (screen, aux, revision)
            if key in native_draws and native_draws[key] <= ts:
                native_swaps.setdefault(key, int(ts))
    for (screen, _aux, _revision), ts in native_swaps.items():
        out.setdefault(int(screen), []).append(ts)
    return {screen: sorted(swaps) for screen, swaps in out.items()}


def analyse_view_orbit(state: dict | None, swaps_by_screen: dict[int, list[int]], *, late_ms: float,
                       returncode: int | None) -> dict:
    """Each gesture's write: its GUI calls, the swap intervals of every screen that overlap its commit
    (``swaps_by_screen``: ``trace_swaps``) and the largest of them against ``late_ms``."""
    failures: list[str] = []
    if returncode not in (0, None):
        failures.append(f"the saver process exited with code {returncode}")
    if state is None:
        return {"gestures": [], "failures": failures + ["the runner left no view_orbit.json"]}
    intervals = [(a, b) for swaps in swaps_by_screen.values() for a, b in zip(sorted(swaps), sorted(swaps)[1:])]
    rows = []
    for kind in ("orbit", "reset"):
        gesture = next((g for g in state.get("gestures", ()) if g["kind"] == kind), None)
        if gesture is None:
            failures.append(f"the {kind} never fired")
            continue
        calls = [c for c in state.get("calls", ()) if c["gesture"] == kind]
        # The GUI turn that holds a write: the outermost timed call around the view write (the gesture's handler).
        committed = [c for c in calls if c["call"] == WRITE_CALL]
        writes = [c for c in calls if c["depth"] == 0
                  and any(c["begin_ns"] <= w["begin_ns"] and w["end_ns"] <= c["end_ns"] for w in committed)]
        if not writes:
            failures.append(f"the {kind}'s view write never committed")
        row = {"kind": kind, "fired_at": gesture["fired_at"],
               "calls": [{k: c[k] for k in ("call", "depth", "ms")} for c in calls]}
        for write in writes:
            # The interval that holds the commit's end, and every interval that overlaps the commit.
            overlapping = sorted((a, b) for a, b in intervals if b >= write["begin_ns"] and a <= write["end_ns"])
            worst = max(((b - a) / 1e6 for a, b in overlapping), default=None)
            if worst is None:
                failures.append(f"the {kind}'s view write has no swap interval around it")
            row.setdefault("writes", []).append({
                "call": write["call"], "ms": write["ms"],
                "overlapping_swap_intervals_ms": [round((b - a) / 1e6, 2) for a, b in overlapping],
                "worst_swap_interval_ms": None if worst is None else round(worst, 2),
                "over_budget": worst is not None and worst > late_ms})
        rows.append(row)
    if not any(event["event"] == "exit_after_stop" for event in state.get("events", ())):
        failures.append("the process ended without the --exit-after terminal stop (a process exit during the run)")
    return {"gestures": rows, "late_ms": late_ms, "failures": failures}


def print_view_orbit(summary: dict) -> None:
    for row in summary["gestures"]:
        for write in row.get("writes", ()):
            print(f"view {row['kind']} at {row['fired_at']:g}s: {write['call']} {write['ms']} ms on the GUI, "
                  f"worst overlapping swap interval {write['worst_swap_interval_ms']} ms"
                  + (" OVER BUDGET" if write["over_budget"] else ""))
    for failure in summary["failures"]:
        print(f"FAIL view orbit: {failure}")
