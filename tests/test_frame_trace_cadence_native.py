"""``tools/frame_trace_cadence.py`` counts the native core's draws and swaps (operator, 28 Nov: on Vulkan it reported
draws/s 0 and no swap gaps while the trace held tens of thousands of ``NATIVE_VISUALIZER_DRAW`` / ``_SWAP`` events)."""
from __future__ import annotations

import re

from core.performance.frame_trace import FrameTraceEvent
from tools import frame_trace_cadence as cadence


def _native_rows(seconds: int = 2, hz: int = 100) -> list[tuple]:
    """A native route's trace on screen 1: a publication, a native draw and a native swap per frame, with one swap
    gap of 80 ms in the middle. A native draw carries the Qt frame cycle as its revision."""
    rows, ts, period = [], 1_000_000_000, 1_000_000_000 // hz
    for frame in range(seconds * hz):
        if frame == hz:
            ts += 80_000_000
        rows.append((ts, int(FrameTraceEvent.LOGICAL_PUBLISH), 1, frame, ts, 3))
        rows.append((ts + 1_000, int(FrameTraceEvent.NATIVE_VISUALIZER_DRAW), 1, frame + 1, 0, 3))
        rows.append((ts + 2_000, int(FrameTraceEvent.NATIVE_VISUALIZER_SWAP), 1, frame + 1, 0, 3))
        ts += period
    return rows


def test_native_draws_and_swaps_are_counted(capsys) -> None:
    rows = _native_rows()
    cadence.per_second(rows, verbose=False)
    cadence.gaps(rows, publish_ms=16.0, swap_ms=25.0)
    out = capsys.readouterr().out
    draws = [float(value) for value in re.findall(r"draws/s=\s*([\d.]+)", out)]
    assert draws and min(draws) > 0.0, out
    assert re.search(r"repeats/s=\s*0\.0", out), out           # the Qt cycle is never read as a repeated revision
    swap = re.search(r"^swap screen=1 .*>25ms=(\d+)", out, re.MULTILINE)
    assert swap and int(swap.group(1)) == 1, out
