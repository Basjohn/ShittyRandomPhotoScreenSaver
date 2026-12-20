"""The render thread's frame phases stamped in C++ (ABI 81; ``native/core/src/phase_stamps.h``; Native_Parity_And_Timing_Proof, a stall's kind).

A frame trace's Python slots on Qt Quick's frame signals (``scene_controller._trace_*``) need the GIL, so a GPU or driver
block and a Python thread holding the GIL looked the same in a trace. With a frame trace on, each hosted window's frame
driver stamps the same phases in C++ before any Python slot on the signal runs (connected at the host's attach), on the
clock ``time.perf_counter_ns`` reads. They are drained on the GUI thread at each presented frame into the trace as
``FrameTraceEvent.NATIVE_FRAME_PHASE`` (revision: the native frame cycle; auxiliary: the phase). A Python QUICK_* record
later than its phase's stamp by much is a GIL wait; a gap between two stamps is the render thread's own (Qt, the GPU or
the driver).
"""
from __future__ import annotations

from typing import Any

#: ``FramePhase`` in ``phase_stamps.h`` (part of the ABI), in a frame's order.
PHASES: tuple[str, ...] = ("before_frame_begin", "before_synchronizing", "after_synchronizing", "before_rendering",
                           "before_render_pass_recording", "after_render_pass_recording", "after_rendering",
                           "frame_swapped")


def drain_to_frame_trace(sink: Any, host: Any, *, screen_index: int) -> int:
    """The host's stamps since the last drain, written to ``sink``; returns how many the core dropped (its ring was
    full: the drain fell behind)."""
    from core.performance.frame_trace import FrameTraceEvent

    stamps, dropped = host.phase_stamps()
    for phase, cycle, ns in stamps:
        sink.record(FrameTraceEvent.NATIVE_FRAME_PHASE, screen_index=int(screen_index), revision=int(cycle),
                    auxiliary=int(phase), timestamp_ns=int(ns))
    return int(dropped)


#: The trace's Python records of the same signals (``FrameTraceEvent.QUICK_BEFORE_FRAME_BEGIN`` .. ``QUICK_AFTER_RENDERING``):
#: event ``PYTHON_PHASE_EVENT_BASE + phase`` for phases 0-6 (``frame_swapped`` has no Python record of its own).
PYTHON_PHASE_EVENT_BASE = 48
#: A wait or gap at least this long is named a stall (the 18 Dec hitches were 50 ms and more).
STALL_NS = 40_000_000


def stall_kinds(native: list[tuple[int, int, int]], python: dict[int, list[int]]) -> dict:
    """Name what each long render-thread wait was, from one screen's stamps.

    ``native``: (cycle, phase, ns) stamps; ``python``: {phase: [ns, ...]} of the Python records of phases 0-6. Each
    Python record is paired with its phase's latest stamp at or before it: the difference is how long its slot waited
    (for the GIL: nothing else runs between Qt's two calls on the signal). Each frame's consecutive stamps give the render
    thread's own gaps (Qt, the GPU or the driver). Returns ``{"gil_wait_ns": {phase name: [waits]}, "render_gap_ns":
    {"a->b": [gaps]}, "stalls": [(ns, kind, where, length_ns), ...]}`` with stalls at least ``STALL_NS`` long."""
    from bisect import bisect_right

    by_phase: dict[int, list[int]] = {}
    by_cycle: dict[int, list[tuple[int, int]]] = {}
    for cycle, phase, ns in native:
        by_phase.setdefault(int(phase), []).append(int(ns))
        by_cycle.setdefault(int(cycle), []).append((int(ns), int(phase)))
    waits: dict[str, list[int]] = {}
    stalls: list[tuple[int, str, str, int]] = []
    for phase, stamps_py in python.items():
        stamps = sorted(by_phase.get(int(phase), ()))
        for ns in stamps_py:
            index = bisect_right(stamps, int(ns)) - 1
            if index < 0 or int(ns) - stamps[index] >= 1_000_000_000:
                continue
            wait = int(ns) - stamps[index]
            waits.setdefault(PHASES[int(phase)], []).append(wait)
            if wait >= STALL_NS:
                stalls.append((stamps[index], "gil", PHASES[int(phase)], wait))
    gaps: dict[str, list[int]] = {}
    for stamps in by_cycle.values():
        stamps.sort()
        for (ns_a, phase_a), (ns_b, phase_b) in zip(stamps, stamps[1:]):
            label = f"{PHASES[phase_a]}->{PHASES[phase_b]}"
            gaps.setdefault(label, []).append(ns_b - ns_a)
            if ns_b - ns_a >= STALL_NS:
                stalls.append((ns_a, "render_thread", label, ns_b - ns_a))
    stalls.sort()
    return {"gil_wait_ns": waits, "render_gap_ns": gaps, "stalls": stalls}


__all__ = ["PHASES", "PYTHON_PHASE_EVENT_BASE", "STALL_NS", "drain_to_frame_trace", "stall_kinds"]
