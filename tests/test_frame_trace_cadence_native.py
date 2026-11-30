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
    assert "repeats/s=unavailable(native revision missing)" in out
    assert not re.search(r"repeats/s=\s*0\.0", out)
    swap = re.search(r"^swap screen=1 .*>25ms=(\d+)", out, re.MULTILINE)
    assert swap and int(swap.group(1)) == 1, out


def test_native_freshness_is_explicitly_unavailable(capsys) -> None:
    cadence.fresh_presentation(_native_rows(), {1: 60.0})
    out = capsys.readouterr().out
    assert "fresh native screen=1 unavailable" in out
    assert "publish->swap median=" not in out


def test_python_revision_repeat_count_remains_measured(capsys) -> None:
    rows = [(1_000_000_000 + i * 10_000, cadence.LOGICAL_PUBLISH, 1, i, i, 3) for i in range(60)]
    rows.extend([(1_010_000_000, cadence.RENDER_DRAW, 1, 7, 7, 3),
                 (1_020_000_000, cadence.RENDER_DRAW, 1, 7, 7, 3)])
    cadence.per_second(sorted(rows), verbose=False)
    out = capsys.readouterr().out
    assert "repeats/s=   1.0" in out and "unavailable" not in out
