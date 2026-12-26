"""What the native core recorded in a frame, counted in C++ where it records it (ABI 94; ``native/core/src/frame_work.h``).

Passes, draws, dispatches, uploads and what else the core hands the GPU, per window and always on: ``Host.work_counts()``
gives how many frames had work, the last of them, all of them, and each surface's share by its item's label (a mode, a
preset, a transition). They are the core's own: Qt Quick's cards, texts and shadows stand in none of them.

Two readings give the work between them exactly (:meth:`Work.since`), and the same content records the same work whatever
else is on screen or the machine does: that is the proof that an addition costs the other modes nothing. A record that
drew, computed, copied and sent nothing (a content waits, warms or keeps its picture) is therefore counted nowhere, not
even its barrier: how often that happens is the machine's.

With a frame trace on, each window's totals go into it at a presented frame, those that changed
(``FrameTraceEvent.NATIVE_FRAME_WORK``; revision: the window's frames with work; auxiliary: :func:`packed`). They are
totals, so a frame whose drain came late or never is not lost, and :func:`work_between` reads any stretch of it.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

#: ``FrameWork::Count`` in ``frame_work.h`` (part of the ABI; a test holds the two equal), in its order.
NAMES: tuple[str, ...] = ("render_passes", "compute_passes", "draws", "indirect_draws", "mesh_draws", "dispatches",
                          "update_batches", "upload_bytes", "copies", "mip_chains", "readbacks", "barriers", "upscales",
                          "lifts")
#: A trace record's auxiliary holds which count it is, and above that its total.
_WHICH_BITS = 4
assert len(NAMES) <= 1 << _WHICH_BITS


@dataclass(frozen=True)
class Work:
    """``frames``: how many had work; ``last``: that of them which came last; ``total``: all of them."""

    frames: int
    last: dict[str, int]
    total: dict[str, int]

    def since(self, before: "Work") -> "Work":
        """The frames after ``before``, a reading of the same window or surface."""
        return Work(self.frames - before.frames, self.last,
                    {name: value - before.total[name] for name, value in self.total.items()})

    def per_frame(self) -> dict[str, float]:
        """The totals over the frames; empty when none had work."""
        return {name: value / self.frames for name, value in self.total.items()} if self.frames else {}


@dataclass(frozen=True)
class Share(Work):
    """The part of a surface (``kind`` "content" or "background") or a backdrop ("backdrop")."""

    kind: str = "content"
    label: str = ""


@dataclass(frozen=True)
class WindowWork(Work):
    #: Those on the window now, in its order; what one that left recorded stays in the window's totals.
    shares: tuple[Share, ...] = field(default=())


def _named(numbers: Iterable[int]) -> dict[str, int]:
    return dict(zip(NAMES, (int(n) for n in numbers), strict=True))


def window_work(raw: tuple) -> WindowWork:
    """``host_work_counts``' answer, named."""
    frames, last, total, shares = raw
    return WindowWork(int(frames), _named(last), _named(total), tuple(
        Share(int(share_frames), _named(share_last), _named(share_total), kind=str(kind), label=str(label))
        for kind, label, share_frames, share_last, share_total in shares))


def packed(which: int, total: int) -> int:
    return int(total) << _WHICH_BITS | int(which)


def unpacked(auxiliary: int) -> tuple[int, int]:
    """(which count, its total)."""
    return int(auxiliary) & ((1 << _WHICH_BITS) - 1), int(auxiliary) >> _WHICH_BITS


class TraceDrain:
    """Writes one window's totals into a frame trace, each when it changed. A total the full trace refused is written
    again at the next frame: it is never taken for written."""

    def __init__(self, sink: Any, *, screen_index: int) -> None:
        self._sink, self._screen = sink, int(screen_index)
        self._written = [0] * len(NAMES)

    def drain(self, host: Any) -> None:
        from core.performance.frame_trace import FrameTraceEvent

        work = host.work_counts()
        for which, name in enumerate(NAMES):
            total = work.total[name]
            if total != self._written[which] and self._sink.record(
                    FrameTraceEvent.NATIVE_FRAME_WORK, screen_index=self._screen, revision=work.frames,
                    auxiliary=packed(which, total)):
                self._written[which] = total


def _usual(steps: list[tuple[int, list[int]]], frames: int, which: int) -> float:
    """One count of the middle frame: half the ``frames`` had no more, half no less. A reading of several frames (its
    drain came late) stands for each of them."""
    seen = 0
    for value, passed in sorted((work[which] / passed, passed) for passed, work in steps):
        seen += passed
        if seen * 2 >= frames:
            return value
    return 0.0


def work_between(records: Iterable[tuple[int, int, int, int]], start: int, stop: int) -> dict[int, dict[str, Any]]:
    """``{screen: {"frames": how many, "usual": {count: ...}, "total": {count: ...}}}`` of the stretch ``[start, stop)`` of
    a trace: what its middle frame recorded, and all of its frames together. The two apart, for what comes once (a mesh,
    a picture and its levels) stands in the total and in no usual frame, whatever number of frames it is met among.

    ``records``: (time, screen, revision, auxiliary) of the ``NATIVE_FRAME_WORK`` records in time order. Those of one
    number of frames are one reading, and a total they do not name stands as it was. A window made again counts from
    zero, so a number of frames that falls begins another run of readings. A run's work is its last reading in the
    stretch less the last one before it, or less its first, where it begins inside. A screen without a frame of work in
    the stretch is left out."""
    runs: dict[int, list[list[tuple[int, int, dict[int, int]]]]] = {}
    for time, screen, frames, auxiliary in records:
        which, total = unpacked(auxiliary)
        held = runs.setdefault(int(screen), [[]])
        if held[-1] and frames < held[-1][-1][1]:
            held.append([])
        run = held[-1]
        if run and frames == run[-1][1]:
            run[-1][2][which] = total
        else:
            run.append((int(time), int(frames), {**(run[-1][2] if run else {}), which: total}))
    out: dict[int, dict[str, Any]] = {}
    for screen, held in runs.items():
        steps: list[tuple[int, list[int]]] = []                # the frames of each reading, and their work
        for run in held:
            inside = [reading for reading in run if reading[0] < stop]
            first = max((k for k, reading in enumerate(inside) if reading[0] < start), default=0)
            steps += [(frames - before_frames, [now.get(which, 0) - before.get(which, 0) for which in range(len(NAMES))])
                      for (_, before_frames, before), (_, frames, now) in zip(inside[first:], inside[first + 1:])]
        done = sum(passed for passed, _work in steps)
        if done:
            out[screen] = {"frames": done,
                           "usual": {name: _usual(steps, done, which) for which, name in enumerate(NAMES)},
                           "total": {name: sum(work[which] for _passed, work in steps)
                                     for which, name in enumerate(NAMES)}}
    return out


__all__ = ["NAMES", "Share", "TraceDrain", "WindowWork", "Work", "packed", "unpacked", "window_work", "work_between"]
