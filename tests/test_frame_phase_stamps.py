"""Native_Parity_And_Timing_Proof, a stall's kind: the render thread's frame phases stamped in C++ (ABI 81, ``rendering.native.frame_phases``), so a
frame trace names a stall's kind: a Python slot that waited for the GIL, or the render thread's own wait.

The naming is behaviour over synthetic stamps (no exact figures). The live test draws frames on a hidden host and
checks the stamps arrive on the clock ``time.perf_counter_ns`` reads and stop when switched off."""
from __future__ import annotations

import time
from types import SimpleNamespace

from rendering.native import frame_phases as fp

_MS = 1_000_000


def _phase(name: str) -> int:
    return fp.PHASES.index(name)


def _frame(cycle: int, start: int, *, render_ns: int) -> list[tuple[int, int, int]]:
    """One frame's stamps: every phase 1 ms apart, the render pass taking ``render_ns``."""
    stamps, t = [], start
    for phase in range(len(fp.PHASES)):
        stamps.append((cycle, phase, t))
        t += render_ns if fp.PHASES[phase] == "before_render_pass_recording" else _MS
    return stamps


def test_a_python_slot_late_after_its_stamp_is_named_a_gil_wait():
    native = _frame(1, 0, render_ns=_MS)
    python = {_phase("after_rendering"): [native[_phase("after_rendering")][2] + 60 * _MS],
              _phase("before_rendering"): [native[_phase("before_rendering")][2] + _MS // 10]}

    kinds = fp.stall_kinds(native, python)

    assert [(kind, where) for _ns, kind, where, _len in kinds["stalls"]] == [("gil", "after_rendering")]
    assert max(kinds["gil_wait_ns"]["before_rendering"]) < fp.STALL_NS


def test_a_long_gap_between_two_stamps_is_named_the_render_threads_own():
    native = _frame(1, 0, render_ns=_MS) + _frame(2, 100 * _MS, render_ns=80 * _MS)

    kinds = fp.stall_kinds(native, {})

    assert [(kind, where) for _ns, kind, where, _len in kinds["stalls"]] == [
        ("render_thread", "before_render_pass_recording->after_render_pass_recording")]


def test_control_nothing_long_names_no_stall():
    native = _frame(1, 0, render_ns=_MS) + _frame(2, 20 * _MS, render_ns=2 * _MS)
    python = {phase: [native[phase][2] + _MS // 5] for phase in range(fp.PYTHON_PHASE_EVENT_BASE - 48, 7)}

    assert fp.stall_kinds(native, python)["stalls"] == []


def test_the_drain_writes_each_stamp_as_a_native_frame_phase_record():
    from core.performance.frame_trace import FrameTraceEvent

    written = []
    sink = SimpleNamespace(record=lambda event, **fields: written.append((event, fields)))
    host = SimpleNamespace(phase_stamps=lambda: ([(3, 7, 123), (6, 7, 456)], 2))

    assert fp.drain_to_frame_trace(sink, host, screen_index=1) == 2
    assert [event for event, _fields in written] == [FrameTraceEvent.NATIVE_FRAME_PHASE] * 2
    assert written[0][1] == {"screen_index": 1, "revision": 7, "auxiliary": 3, "timestamp_ns": 123}


def test_the_python_phase_records_line_up_with_the_native_phases():
    from core.performance.frame_trace import FrameTraceEvent

    for offset, name in enumerate(fp.PHASES[:7]):
        event = FrameTraceEvent(fp.PYTHON_PHASE_EVENT_BASE + offset)
        assert event.name == "QUICK_" + name.upper(), (event, name)


def test_the_core_stamps_a_hidden_hosts_frames_on_perf_counters_clock(native_core):
    from rendering.quick import bootstrap

    # The process keeps one hidden host at the size it was made (an earlier test may have made it): take it as it is.
    kept = bootstrap.native_hidden_host_size()
    host = (bootstrap.native_hidden_host(kept[0], kept[1], dpr=kept[2], timestamps=len(kept) > 3) if kept
            else bootstrap.native_hidden_host(64, 32))
    module = bootstrap.native_core().module
    assert abs(module.monotonic_ns() - time.perf_counter_ns()) < 50 * _MS
    host.set_phase_stamps(True)
    try:
        start = time.perf_counter_ns()
        host.frames(3)
        end = time.perf_counter_ns()
        stamps, dropped = host.phase_stamps()
        assert dropped == 0
        phases = {fp.PHASES[phase] for phase, _cycle, _ns in stamps}
        assert {"before_rendering", "after_rendering"} <= phases
        assert all(start <= ns <= end for _phase, _cycle, ns in stamps)
    finally:
        host.set_phase_stamps(False)
    host.frames(2)
    assert host.phase_stamps()[0] == []
