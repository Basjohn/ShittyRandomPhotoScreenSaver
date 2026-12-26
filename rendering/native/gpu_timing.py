"""The per-pass GPU timer's Python face (D5.3's first service, D8 plus 2; Current_Plan.md item 8b, N2.6).

The timer lives in the native core's frame driver (``native/core/src/gpu_timer.h``): while a host's timer is on, every
pass the core records is bracketed whole (raw timestamps on Vulkan, ``GL_TIME_ELAPSED`` on OpenGL), and QRhi's own
whole-frame figure is read where the host's QRhi was created with timestamps (the only figure QRhi gives on D3D11 and
D3D12). Results are read latched, frames later, never waited for, and queued in the core; ``Host.gpu_samples()`` drains
the queue on the GUI thread. While the timer is off the core holds no timer and no query object.

This module turns drained samples into frame-trace records (``core.performance.frame_trace``), in the form the frame
trace's other durations take and ``tools/frame_trace_report.py`` reads: one record per figure, its duration in
nanoseconds (the unit ``GL_TIME_ELAPSED`` reports), summarised there as median, p95 and p99 milliseconds per pass kind.

Admission: ``--gpu-pass-timing`` (``core.diagnostics.experiment_flags``), and only with a frame trace to write into
(``gpu_pass_timing_wanted``). The backend owner (``rendering.quick.bootstrap``, N2.7) switches each window host's timer on
when this admits it and drains it into the trace at the window's presented frames (queued to the GUI thread); window
hosts exist only on the Vulkan rehearsal path. Admitted, the owner also creates each product window's QRhi with
timestamps before its first show (step 8.0), so the frame figure (Qt's whole command buffer) sits beside the passes.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Any, Iterable

#: The figure kinds (``GpuPassKind`` in ``gpu_timer.h``); the frame trace's ``logical_timestamp_ns`` field carries them.
GPU_PASS_KINDS = {0: "frame", 1: "probe", 2: "surface", 3: "load", 4: "backdrop", 5: "scenepass"}
#: A scene-pass figure's part (``GpuUnitPart`` in ``gpu_timer.h``, N5.2h): the unit itself, its nearest copies, its own
#: mips, the texture chains before the passes, the closing clear; and (``time_scene_run_parts``; on Vulkan since ABI 95)
#: a scene run's opening (begin, clear, clearing draw), each of its passes, its end-of-pass resolves and a pass's
#: depth-only first run in place of its unit.
GPU_UNIT_PARTS = {0: "unit", 1: "nearest", 2: "self_mips", 3: "chains", 4: "last_clear", 5: "run_open", 6: "run_draw",
                  7: "run_resolve", 8: "run_depth"}
#: The parts a run is told in.
GPU_RUN_PARTS = (5, 6, 7, 8)
#: The timer's options (``GpuTimerConfig``): ``keep_when_off`` and ``wait_for_results`` are negative controls.
TIMER_OPTIONS = ("enabled", "keep_when_off", "wait_for_results")
#: The known-cost pass's options (``LoadConfig`` in ``load_pass.h``); ``timing="before"`` is a negative control.
LOAD_OPTIONS = ("width", "height", "draws", "iterations", "timing")
LOAD_TIMINGS = ("pass", "before")


@dataclass(frozen=True)
class GpuCounts:
    """What one scene-pass unit worked on (the harness control ``count_scene_passes``, Vulkan): vertex invocations,
    primitives into and out of the clipper, fragment and compute invocations, and the samples that passed every test."""

    vertices: int
    primitives_in: int
    primitives: int
    fragments: int
    compute: int
    samples_passed: int


@dataclass(frozen=True)
class GpuSample:
    """One figure: ``kind`` (``GPU_PASS_KINDS``), the frame edge the pass was recorded at (-1 for QRhi's frame figure,
    whose frame Qt does not name), the edge its result was read at, and the GPU time in nanoseconds. A scene-pass figure
    (N5.2h) also names its program pass (-1: none) and its part (``GPU_UNIT_PARTS``), and holds its counts when
    they were asked for (``GpuCounts``)."""

    kind: int
    frame: int
    read_at: int
    nanoseconds: int
    pass_index: int = -1
    part: int = 0
    counts: GpuCounts | None = None

    @property
    def part_name(self) -> str:
        return GPU_UNIT_PARTS.get(self.part, str(self.part))

    @property
    def kind_name(self) -> str:
        return GPU_PASS_KINDS.get(self.kind, str(self.kind))

    @property
    def milliseconds(self) -> float:
        return self.nanoseconds / 1_000_000.0

    @property
    def latency(self) -> int | None:
        """Frames between the pass's recording and the read of its result (None for a frame figure)."""
        return None if self.frame < 0 else self.read_at - self.frame


def samples_from(raw: Iterable[Any]) -> tuple[GpuSample, ...]:
    """The module's rows (``host_gpu_samples``: kind, frame, read_at, nanoseconds[, pass, part[, six counts]]) as
    samples."""
    out = []
    for row in raw:
        values = [int(value) for value in row]
        counts = GpuCounts(*values[6:]) if len(values) > 6 else None
        out.append(GpuSample(*values[:6], counts=counts))
    return tuple(out)


def mode_ms(samples: Iterable[GpuSample]) -> float | None:
    """The shown mode's GPU ms a frame: the middle frame of ``samples``, as ``mode_load`` measures it.

    The core records a frame's photo layer first and the mode after it, both as "surface". So while frames with two are
    there (a photo moves) only those count, each with its last one; otherwise a frame's one surface is the mode."""
    frames: dict[int, list[float]] = {}
    for sample in samples:
        if sample.kind_name == "surface":
            frames.setdefault(sample.frame, []).append(sample.milliseconds)
    both = [times[-1] for times in frames.values() if len(times) > 1]
    return median(both or [times[-1] for times in frames.values()]) if frames else None


def gpu_pass_timing_wanted(flags: Any, sink: Any) -> bool:
    """Whether a host's timer is switched on: admitted by ``--gpu-pass-timing`` and a frame trace exists to write into.
    Either missing, the timer stays off and the core holds no query object."""
    return bool(getattr(flags, "gpu_pass_timing", False)) and sink is not None


def write_to_frame_trace(sink: Any, samples: Iterable[GpuSample], *, screen_index: int = -1) -> int:
    """Each sample as one frame-trace record (``FrameTraceEvent.GPU_PASS_TIME``, or ``GPU_FRAME_TIME`` for QRhi's
    whole-frame figure): ``auxiliary`` the GPU time in nanoseconds, ``revision`` the frame edge the pass was recorded at
    (for a frame figure, the edge it was read at), ``logical_timestamp_ns`` the kind (``GPU_PASS_KINDS``). The record's
    own time is when it was written (the drain), not when the GPU ran. Returns the records the sink took (a full ring
    drops, as for every trace producer)."""
    from core.performance.frame_trace import FrameTraceEvent

    written = 0
    for sample in samples:
        frame_figure = sample.kind == 0
        event = FrameTraceEvent.GPU_FRAME_TIME if frame_figure else FrameTraceEvent.GPU_PASS_TIME
        revision = sample.read_at if frame_figure else sample.frame
        if sink.record(event, screen_index=int(screen_index), revision=int(revision),
                       logical_timestamp_ns=int(sample.kind), auxiliary=int(sample.nanoseconds)):
            written += 1
    return written


__all__ = ["GPU_PASS_KINDS", "GPU_RUN_PARTS", "GPU_UNIT_PARTS", "GpuCounts", "GpuSample", "LOAD_OPTIONS",
           "LOAD_TIMINGS", "TIMER_OPTIONS", "gpu_pass_timing_wanted", "mode_ms", "samples_from", "write_to_frame_trace"]
