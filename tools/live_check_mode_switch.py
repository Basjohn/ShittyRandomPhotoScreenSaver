"""Visualizer mode switches inside the invisible live check (``tools/visualizer_live_check.py --mode-switch``).

At each requested time the runner makes the production cycle gesture, ``DisplayManager._cycle_quick_visualizer_mode``
(what a double-click or the context menu's cycle runs: the next enabled mode, through the Expanded Visualizer's
takeover when one is active), and records its completion where production persists it
(``DisplayManager._complete_quick_visualizer_mode_change``, called once the target is fully presented).

* **One at a time:** a switch due while the previous one is still in flight, or before the generation revealed, fires
  when that one completes (or at the reveal).
* **Recorded per switch:** the scheduled and fired times, the mode before, the mode the cycle should reach (what the
  production gesture picks, ``expected_cycle_mode``: the next enabled mode, or while the Expanded Visualizer is
  expanded the next one that can be expanded), the mode that completed and when (runner time, wall time and
  ``perf_counter_ns``, the frame trace's clock, so the parent's readings can align with it), and on the native route
  the bound content's warm-up reading at the completion (``native_warm_reading``: the build's units, its pipeline
  creates, fast creates and longest create, the records it spent warming; ABI 53; the units primed on the job thread,
  their compile time there, the waits, fallbacks and skipped; ABI 59).
* **Read by the parent** (``analyse_mode_switches`` with the trace's swaps): each switch's largest swap gap between
  its fire and its completion beside its warm reading.
* **Fails the run** (``analyse_mode_switches``): a switch that never completed within ``COMPLETION_TIMEOUT_MS``, one
  that completed on an unexpected mode, or a process exit before the ``--exit-after`` deadline's terminal stop.

The runner writes ``mode_switch.json`` after every edge, so a run that dies still leaves it.
"""
from __future__ import annotations

import json
import time
import weakref
from functools import partial
from pathlib import Path

from tools.live_check_settings_roundtrip import EXIT_AFTER_REASON, parse_settings_roundtrip

COMPLETION_TIMEOUT_MS = 20_000


def parse_mode_switch(text: str) -> list[float]:
    """``AT[,AT...]`` seconds after the runner starts -> sorted, distinct, positive times."""
    try:
        return parse_settings_roundtrip(text)
    except ValueError as exc:
        raise ValueError(str(exc).replace("--settings-roundtrip", "--mode-switch")) from None


def expected_cycle_mode(manager, before: str, mode_activation) -> tuple[str, bool]:
    """(the mode the production cycle gesture requests from ``before``, whether the view is expanded).

    The takeover's rule (``core.expanded_visualizer_takeover._mode_cycle_requested``): expanded, the next enabled
    mode that can be expanded (none: it stays); otherwise the next enabled mode. The live run of 30 Nov expected
    ``sphere`` after ``devcurve`` on an expanded Dashboard view, whose cycle rightly skips the incapable sphere and
    extruded_spectrum for shockwave_grid."""
    from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id, visualizer_mode_cycle_order

    coordinator = getattr(manager, "_expanded_display_coordinator", None)
    phase = getattr(getattr(coordinator, "phase", None), "value", None)
    if coordinator is None or phase != "expanded" or getattr(coordinator, "_retired", False):
        return str(next_visualizer_mode_id(before, mode_activation)), False
    capable = getattr(getattr(coordinator, "_services", None), "mode_capable", None)
    if not callable(capable):
        capable = manager._expanded_display_mode_capable
    order = visualizer_mode_cycle_order(before, mode_activation)
    return str(next((mode for mode in order if capable(str(mode))), before)), True


def native_warm_reading(owner) -> dict | None:
    """The native route's bound content's warm-up reading (``NativeVisualizerRoute.bound_content_status``), or None
    off the native route. A module before audit M2 reports lifetime creates and no build fields (``per_build``
    False)."""
    runtime = getattr(owner, "_presentation_runtime", None)
    item = getattr(getattr(runtime, "scene_controller", None), "visualizer_item", None)
    route = getattr(item, "_native_route", None)
    reading = route.bound_content_status() if route is not None else None
    if reading is None:
        return None
    mode, status = reading
    if status is None:
        return {"mode": mode, "status": None}
    return {"mode": mode, "per_build": status.warm_build > 0, "build": status.warm_build,
            "units": status.build_units, "units_pending": status.warm_pending, "units_done_total": status.warm_done,
            "records_warming": status.warm_records, "created": status.pipelines_created,
            "fast": status.fast_creates, "create_ms": round(status.create_ns / 1e6, 3),
            "max_create_ms": round(status.max_create_ns / 1e6, 3),
            "total_created": status.total_created, "total_create_ms": round(status.total_create_ns / 1e6, 3),
            "primed": status.primed, "prime_ms": round(status.prime_ns / 1e6, 3), "prime_waits": status.prime_waits,
            "prime_fallbacks": status.prime_fallbacks, "prime_skipped": status.prime_skipped,
            "drawn": status.binds > 0 and status.drawn_bind == status.binds, "failing": bool(status.failing)}


class ModeSwitchDriver:
    """Runner side: schedules the cycle gesture on the engine's display manager and records each completion."""

    def __init__(self, times, *, began: float, state_path: Path | None = None,
                 timeout_ms: int = COMPLETION_TIMEOUT_MS, memory_probe=None) -> None:
        self.times = list(times)
        # ``--roundtrip-memory`` with switches and no round trips: R-175's classification at each completed switch.
        self.memory_probe = memory_probe
        self.began = float(began)
        self.state_path = Path(state_path) if state_path is not None else None
        self.timeout_ms = int(timeout_ms)
        self.switches: list[dict] = []
        self.events: list[dict] = []
        self.exit: dict | None = None
        self._current: dict | None = None
        self._waiting: list[int] = []
        self._engine_ref = None
        self._revealed_generation = None

    def install(self, *, engine_class=None, manager_class=None, patch=setattr) -> None:
        """Wrap the engine's initialize/stop/reveal and the display manager's mode completion (production classes)."""
        if engine_class is None:
            from engine.screensaver_engine import ScreensaverEngine as engine_class
        if manager_class is None:
            from engine.display_manager import DisplayManager as manager_class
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
                driver._on_reveal(engine)

        complete = manager_class._complete_quick_visualizer_mode_change

        def recorded_complete(manager, mode_id, *args, **kwargs):
            try:
                return complete(manager, mode_id, *args, **kwargs)
            finally:
                driver._on_complete(str(mode_id))

        for owner, name, value in (
            (engine_class, "initialize", initialize_and_schedule), (engine_class, "stop", recorded_stop),
            (engine_class, "_freeze_revealed_generation", recorded_reveal),
            (manager_class, "_complete_quick_visualizer_mode_change", recorded_complete),
        ):
            patch(owner, name, value)

    def attach(self, engine) -> None:
        """Arm one GUI-thread one-shot per switch (harness scheduling; the engine is the context)."""
        from PySide6.QtCore import QTimer

        self._engine_ref = weakref.ref(engine)
        now = time.monotonic()
        for index, at in enumerate(self.times):
            QTimer.singleShot(max(0, int(round((self.began + at - now) * 1000.0))), engine, partial(self.fire, index))
        self._event("armed", times=self.times)

    @staticmethod
    def _owner(engine):
        manager = getattr(engine, "display_manager", None)
        owner = getattr(manager, "_quick_visualizer_owner", None)
        if owner is None or getattr(owner, "is_retired", False):
            return manager, None
        return manager, owner

    def _admissible(self, engine) -> bool:
        state = getattr(engine._get_state(), "name", "")
        _manager, owner = self._owner(engine)
        return (state == "RUNNING" and owner is not None
                and self._revealed_generation == getattr(engine, "_runtime_generation", None)
                and not getattr(engine, "_settings_dialog_active", False))

    def fire(self, index: int) -> None:
        engine = self._engine_ref() if self._engine_ref is not None else None
        if engine is None:
            self._event("engine_gone", index=index)
            return
        if self._current is not None or not self._admissible(engine):
            if index not in self._waiting:
                self._waiting.append(index)
                self._event("deferred", index=index)
            return
        manager, owner = self._owner(engine)
        controller = owner.controller
        before = str(controller.mode_id)
        mode_activation = getattr(getattr(controller, "settings_model", None), "mode_activation", None)
        expected, expanded = expected_cycle_mode(manager, before, mode_activation)
        record = {"index": index, "scheduled_at": self.times[index], "fired_at": self._now(), "fired_wall": time.time(),
                  "fired_ns": time.perf_counter_ns(), "from_mode": before, "expected_mode": expected,
                  "expanded": expanded, "completed": False}
        self.switches.append(record)
        self._current = record
        self._flush()
        from PySide6.QtCore import QTimer

        QTimer.singleShot(self.timeout_ms, engine, partial(self._timeout, record))
        manager._cycle_quick_visualizer_mode()
        record["request_returned_at"] = self._now()
        self._flush()

    def _timeout(self, record: dict) -> None:
        if record.get("completed") or self._current is not record:
            return
        record["timed_out"] = True
        self._event("timeout", index=record["index"])
        self._current = None
        self._next_waiting()

    def _on_complete(self, mode_id: str) -> None:
        record = self._current
        self._event("complete", mode=mode_id, index=record["index"] if record is not None else None)
        if record is None:
            return
        record.update(completed=True, completed_mode=mode_id, completed_at=self._now(), completed_wall=time.time(),
                      completed_ns=time.perf_counter_ns())
        record["total_ms"] = round((record["completed_at"] - record["fired_at"]) * 1000.0, 1)
        engine = self._engine_ref() if self._engine_ref is not None else None
        _manager, owner = self._owner(engine) if engine is not None else (None, None)
        if owner is not None:
            try:
                record["native_warm"] = native_warm_reading(owner)
            except Exception as exc:  # noqa: BLE001 - a report extra, never the switch's verdict
                record["native_warm"] = {"error": repr(exc)}
        self._current = None
        self._flush()
        if self.memory_probe is not None and engine is not None:
            # After the completion was timed and recorded: the census stalls the GUI turn it runs in.
            self.memory_probe.observe(engine, index=f"switch{record['index']}:{mode_id}")
        self._next_waiting()

    def _on_reveal(self, engine) -> None:
        self._revealed_generation = getattr(engine, "_runtime_generation", None)
        self._event("reveal", generation=self._revealed_generation)
        if self._current is None:
            self._next_waiting()

    def _next_waiting(self) -> None:
        engine = self._engine_ref() if self._engine_ref is not None else None
        if engine is None or not self._waiting:
            return
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, engine, partial(self.fire, self._waiting.pop(0)))   # after this handler returns

    def _now(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def _event(self, name: str, **fields) -> None:
        self.events.append({"event": name, "at": self._now(), "wall": time.time(), **fields})
        self._flush()

    def finish(self) -> None:
        self.exit = {"at": self._now()}
        self._flush()

    def state(self) -> dict:
        return {"times": self.times, "switches": self.switches, "events": self.events, "exit": self.exit}

    def _flush(self) -> None:
        if self.state_path is not None:
            self.state_path.write_text(json.dumps(self.state(), indent=1), encoding="utf-8")


def largest_swap_gap(swaps_by_screen: dict | None, begin_ns: int | None, end_ns: int | None) -> dict | None:
    """The largest interval between consecutive swaps of one screen that overlaps [begin_ns, end_ns]
    (``live_check_view_orbit.trace_swaps``, perf_counter ns): the longest present stall around a switch, its start
    as an offset from ``begin_ns``. None without swaps or a window."""
    if not swaps_by_screen or begin_ns is None or end_ns is None:
        return None
    best = None
    for screen, swaps in swaps_by_screen.items():
        for a, b in zip(swaps, swaps[1:]):
            if b < begin_ns or a > end_ns:
                continue
            if best is None or b - a > best[0]:
                best = (b - a, a, screen)
    if best is None:
        return None
    return {"gap_ms": round(best[0] / 1e6, 2), "at_ms": round((best[1] - begin_ns) / 1e6, 1), "screen": best[2]}


def analyse_mode_switches(state: dict | None, *, times: list[float], returncode: int | None,
                          swaps_by_screen: dict | None = None) -> dict:
    failures: list[str] = []
    if returncode not in (0, None):
        failures.append(f"the saver process exited with code {returncode}")
    if state is None:
        failures.append("the runner left no mode_switch.json (it never armed the switches)")
        return {"switches": [], "failures": failures}
    by_index = {record["index"]: record for record in state.get("switches", [])}
    rows = []
    for index, at in enumerate(times):
        record = by_index.get(index)
        if record is None:
            failures.append(f"mode switch {index} at {at:g}s never fired")
            continue
        if not record.get("completed"):
            failures.append(f"mode switch {index} ({record['from_mode']} -> {record['expected_mode']}) never completed")
        elif record.get("completed_mode") != record.get("expected_mode"):
            failures.append(f"mode switch {index} completed on {record.get('completed_mode')}, "
                            f"expected {record.get('expected_mode')}")
        rows.append({"index": index, "at": at, "fired_at": record.get("fired_at"), "from": record.get("from_mode"),
                     "to": record.get("completed_mode"), "total_ms": record.get("total_ms"),
                     "expanded": record.get("expanded"), "native_warm": record.get("native_warm"),
                     "largest_swap_gap": largest_swap_gap(swaps_by_screen, record.get("fired_ns"),
                                                          record.get("completed_ns"))})
    if not any(event["event"] == "exit_after_stop" for event in state.get("events", [])):
        failures.append("the process ended without the --exit-after terminal stop (a process exit during the run)")
    return {"switches": rows, "failures": failures}


def print_mode_switches(summary: dict) -> None:
    for row in summary["switches"]:
        print(f"mode switch {row['index']} at {row['at']:g}s: {row['from']} -> {row['to']} in {row['total_ms']} ms")
        warm, gap = row.get("native_warm"), row.get("largest_swap_gap")
        if warm and "units" in warm:
            print(f"  warm: build {warm['build']} units {warm['units']} (pending {warm['units_pending']}) "
                  f"records {warm['records_warming']} created {warm['created']} fast {warm['fast']} "
                  f"max {warm['max_create_ms']} ms total {warm['create_ms']} ms drawn={warm['drawn']}"
                  + ("" if warm["per_build"] else " [pre-M2 module: lifetime creates]"))
        if gap:
            print(f"  largest swap gap {gap['gap_ms']} ms at +{gap['at_ms']} ms (screen {gap['screen']})")
    for failure in summary["failures"]:
        print(f"FAIL mode switch: {failure}")
