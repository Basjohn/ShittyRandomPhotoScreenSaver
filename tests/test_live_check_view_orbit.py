"""The live check's ``--orbit-reset`` (``tools/live_check_view_orbit.py``): the production orbit drag and release and
the camera reset on the shown display's runtime, each view write's GUI calls timed, and the swap intervals that
overlap each commit read from the trace's swaps; a gesture that never fires or a write that never commits fails."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest

from tools import live_check_view_orbit as view_orbit
from tools import visualizer_live_check as live_check


def test_the_two_times_parse_in_order_and_are_forwarded_to_the_runner(tmp_path):
    args = live_check.build_parser().parse_args(["--mode", "shockwave_grid", "--orbit-reset", "50,30"])
    assert args.orbit_reset == [30.0, 50.0]
    command = live_check.runner_command(args, tmp_path, None)
    assert command[command.index("--orbit-reset") + 1] == "30,50"
    plain = live_check.runner_command(live_check.build_parser().parse_args(["--mode", "spectrum"]), tmp_path, None)
    assert "--orbit-reset" not in plain
    for bad in ("30", "30,40,50", "0,5", "5,5"):
        with pytest.raises(ValueError):
            view_orbit.parse_orbit_reset(bad)


def _state(commit_ms: float, *, reset_commits: bool = True) -> dict:
    ms = 1_000_000
    calls = [{"call": "_commit_quick_view_persist", "gesture": "orbit", "depth": 0, "begin_ns": 100 * ms,
              "end_ns": int((100 + commit_ms) * ms), "ms": commit_ms},
             {"call": "_refresh_all_quick_context_menus", "gesture": "orbit", "depth": 1, "begin_ns": 101 * ms,
              "end_ns": 102 * ms, "ms": 1.0}]
    if reset_commits:
        calls.append({"call": "_write_quick_view_persist_now", "gesture": "reset", "depth": 0, "begin_ns": 300 * ms,
                      "end_ns": 302 * ms, "ms": 2.0})
    return {"gestures": [{"kind": "orbit", "fired_at": 1.0}, {"kind": "reset", "fired_at": 3.0}], "calls": calls,
            "events": [{"event": "exit_after_stop"}]}


def test_each_commit_is_read_against_the_swap_intervals_that_overlap_it():
    ms = 1_000_000
    swaps = {0: [t * ms for t in (80, 91, 102, 113, 290, 301, 312)]}        # one 177 ms gap far from both commits
    quick = view_orbit.analyse_view_orbit(_state(3.0), swaps, late_ms=25.0, returncode=0)
    assert quick["failures"] == []
    orbit, reset = quick["gestures"]
    assert orbit["writes"][0]["overlapping_swap_intervals_ms"] == [11.0, 11.0]     # 100-103 ms spans 102
    assert reset["writes"][0]["overlapping_swap_intervals_ms"] == [11.0, 11.0]
    assert not any(w["over_budget"] for row in quick["gestures"] for w in row["writes"])
    # A commit that holds the GUI past the budget is seen in the swap interval it stretches.
    slow_swaps = {0: [t * ms for t in (80, 91, 135, 146, 290, 301, 312)]}
    slow = view_orbit.analyse_view_orbit(_state(40.0), slow_swaps, late_ms=25.0, returncode=0)
    assert slow["gestures"][0]["writes"][0]["worst_swap_interval_ms"] == 44.0
    assert slow["gestures"][0]["writes"][0]["over_budget"]


def test_a_write_that_never_commits_or_a_missing_state_fails_the_run():
    swaps = {0: [t * 1_000_000 for t in (91, 102, 113)]}
    summary = view_orbit.analyse_view_orbit(_state(3.0, reset_commits=False), swaps, late_ms=25.0, returncode=0)
    assert summary["failures"] == ["the reset's view write never committed"]
    assert view_orbit.analyse_view_orbit(None, {}, late_ms=25.0, returncode=0)["failures"]


def _fakes():
    from PySide6.QtCore import QObject, Signal

    class _Runtime(QObject):
        view_orbit_requested = Signal(float, float)
        view_orbit_finished = Signal()
        view_camera_reset_requested = Signal()

    class _Manager:
        def __init__(self):
            self.steps = []
            self.runtime = _Runtime()
            self.displays = [SimpleNamespace(is_retired=False, runtime=self.runtime)]
            self.runtime.view_orbit_requested.connect(lambda *step: self.steps.append(step))
            self.runtime.view_orbit_finished.connect(lambda: self._persist_quick_visualizer_view())
            self.runtime.view_camera_reset_requested.connect(lambda: self._reset_quick_visualizer_camera())

        def _persist_quick_visualizer_view(self, *, settle_motion=True):
            self._commit_quick_view_persist(1, True, None)

        def _reset_quick_visualizer_camera(self):
            self._write_quick_view_persist_now(None, None, None)

        def _commit_quick_view_persist(self, ticket, ok, prepared):
            self._refresh_all_quick_context_menus()

        def _write_quick_view_persist_now(self, settings, build, finish):
            self._refresh_all_quick_context_menus()

        def _refresh_all_quick_context_menus(self):
            time.sleep(0.002)

    class _Engine(QObject):
        def __init__(self):
            super().__init__()
            self.display_manager = _Manager()

        def initialize(self):
            return True

        def stop(self, *, reason=None):
            return None

        def _freeze_revealed_generation(self):
            return None

    return _Engine, _Manager


@pytest.mark.qt
def test_the_orbit_and_the_reset_go_through_the_runtime_signals_and_time_each_write(qt_app, qtbot, monkeypatch,
                                                                                   tmp_path):
    engine_class, manager_class = _fakes()
    # The reset comes 1.45 s after the orbit: both are timed from `began`, so a GUI stall at the orbit's start (a full
    # run's earlier modules) once let the 0.4 s reset land mid-drag, with 4 of the 12 steps delivered.
    driver = view_orbit.ViewOrbitDriver([0.05, 1.5], began=time.monotonic(), state_path=tmp_path / "view_orbit.json")
    driver.install(engine_class=engine_class, manager_class=manager_class, patch=monkeypatch.setattr)
    engine = engine_class()
    assert engine.initialize()
    engine._freeze_revealed_generation()
    qtbot.waitUntil(lambda: len(engine.display_manager.steps) == view_orbit.DRAG_STEPS and any(
        c["call"] == "_write_quick_view_persist_now" for c in driver.calls), timeout=8000)
    assert engine.display_manager.steps == [view_orbit.DRAG_STEP] * view_orbit.DRAG_STEPS
    engine.stop(reason="cli_exit_after")
    state = json.loads((tmp_path / "view_orbit.json").read_text("utf-8"))
    by_gesture = {kind: [(c["call"], c["depth"]) for c in state["calls"] if c["gesture"] == kind]
                  for kind in ("orbit", "reset")}
    assert by_gesture["orbit"] == [("_refresh_all_quick_context_menus", 2), ("_commit_quick_view_persist", 1),
                                   ("_persist_quick_visualizer_view", 0)]
    assert by_gesture["reset"] == [("_refresh_all_quick_context_menus", 2), ("_write_quick_view_persist_now", 1),
                                   ("_reset_quick_visualizer_camera", 0)]
    around = [min(c["begin_ns"] for c in state["calls"]) - 1, max(c["end_ns"] for c in state["calls"]) + 1]
    summary = view_orbit.analyse_view_orbit(state, {0: around}, late_ms=25.0, returncode=0)
    assert summary["failures"] == []
    # A write made at once inside the gesture's handler is read as that handler's GUI turn.
    assert [w["call"] for row in summary["gestures"] for w in row["writes"]] == [
        "_persist_quick_visualizer_view", "_reset_quick_visualizer_camera"]


def test_the_native_routes_swaps_are_read_and_a_commit_without_swaps_around_it_fails(tmp_path):
    """On Vulkan the native route draws the Visualizer: its swaps are ``NATIVE_VISUALIZER_SWAP`` (after the matching
    ``NATIVE_VISUALIZER_DRAW``), never ``FRAME_SWAP``. Reading only ``FRAME_SWAP`` left every commit with no interval
    (worst None, never over budget: N5.5's Vulkan T). A commit no swap interval surrounds is never a pass."""
    from core.performance.frame_trace import FrameTraceEvent
    from tools.frame_trace_report import HEADER, MAGIC, RECORD

    ms, draw, swap = 1_000_000, int(FrameTraceEvent.NATIVE_VISUALIZER_DRAW), int(FrameTraceEvent.NATIVE_VISUALIZER_SWAP)
    rows = []
    for revision, t in enumerate((80, 91, 135, 146, 290, 301, 312), start=1):
        rows += [(t * ms - ms, draw, 0, revision, 0, 7), (t * ms, swap, 0, revision, 0, 7)]
    rows.append((200 * ms, swap, 0, 99, 0, 7))           # a swap with no draw of its own is not a Visualizer frame
    path = tmp_path / "native.bin"
    path.write_bytes(HEADER.pack(MAGIC, 1, RECORD.size, 0) + b"".join(RECORD.pack(*row) for row in rows))
    swaps = view_orbit.trace_swaps(path)
    assert swaps == {0: [t * ms for t in (80, 91, 135, 146, 290, 301, 312)]}
    slow = view_orbit.analyse_view_orbit(_state(40.0), swaps, late_ms=25.0, returncode=0)
    assert slow["gestures"][0]["writes"][0]["worst_swap_interval_ms"] == 44.0 and slow["failures"] == []
    blind = view_orbit.analyse_view_orbit(_state(40.0), {}, late_ms=25.0, returncode=0)
    assert blind["failures"] == ["the orbit's view write has no swap interval around it",
                                 "the reset's view write has no swap interval around it"]
