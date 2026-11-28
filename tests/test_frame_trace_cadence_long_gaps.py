"""``tools/frame_trace_cadence.py`` lists every gap of a second or more, labelled (28 Nov 23:40 run: its report left
out gaps over 1 s, so the 3.9 s render-thread hold of the first Waveform Ribbon activation never showed)."""
from __future__ import annotations

import re

from core.performance.frame_trace import FrameTraceEvent
from tools import frame_trace_cadence as cadence

_PUBLISH = int(FrameTraceEvent.LOGICAL_PUBLISH)
_SWAP = int(FrameTraceEvent.NATIVE_VISUALIZER_SWAP)
_FRAME_BEGIN = cadence.QUICK_BEFORE_FRAME
_MS = 1_000_000


def _frame(rows, ts, generation, *, publish=True, swap=True):
    rows.append((ts, _FRAME_BEGIN, 1, 0, 0, generation))
    if publish:
        rows.append((ts + 1_000, _PUBLISH, 1, 0, ts, generation))
    if swap:
        rows.append((ts + 2_000, _SWAP, 1, 0, 0, generation))


def _trace():
    """At 100 Hz on screen 1: 1 s of frames, a 3.9 s hold with no Qt frame at all (its next Qt frame begins just
    before its next publication, as in the run), 1 s of frames, 2 s of Qt frames with nothing published, 1 s of
    frames, a 5 s silence across which the runtime generation changes, then 1 s of the new generation."""
    rows, ts = [], 1_000 * _MS
    for _ in range(100):
        _frame(rows, ts, 0)
        ts += 10 * _MS
    ts += 3_900 * _MS
    for _ in range(100):
        _frame(rows, ts, 0)
        ts += 10 * _MS
    for _ in range(200):
        _frame(rows, ts, 0, publish=False, swap=False)
        ts += 10 * _MS
    for _ in range(100):
        _frame(rows, ts, 0)
        ts += 10 * _MS
    ts += 5_000 * _MS
    for _ in range(100):
        _frame(rows, ts, 1)
        ts += 10 * _MS
    return sorted(rows)


def test_every_gap_of_a_second_or_more_is_listed_with_its_label() -> None:
    found = [(series, label, round(gap / 1000, 1)) for series, _screen, _at, gap, label in cadence.long_gaps(_trace())]
    assert found == [
        ("publish", "render_thread_held", 3.9), ("swap", "render_thread_held", 3.9),
        ("publish", "publisher_stopped", 2.0), ("swap", "visualizer_idle", 2.0),
        ("publish", "new_runtime_generation", 5.0), ("swap", "new_runtime_generation", 5.0),
    ]


def test_the_report_prints_them_and_keeps_them_out_of_the_gap_statistics(capsys) -> None:
    cadence.gaps(_trace(), publish_ms=16.0, swap_ms=25.0)
    out = capsys.readouterr().out
    assert len(re.findall(r"^long gap ", out, re.MULTILINE)) == 6, out
    assert "long gap swap screen=1 at=0.99s gap=3.91s render_thread_held" in out, out
    publish = re.search(r"^publish screen=1 .* max=([\d.]+)ms", out, re.MULTILINE)
    assert publish and float(publish.group(1)) < 1000.0, out
