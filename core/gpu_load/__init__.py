"""What the graphics card really does: one reader and one number, for every figure the app shows or logs.

``nvml`` reads the NVIDIA driver's own library, ``number`` makes one load of busy time and clock, ``reader`` gives both
to a figure on screen or says why there is none. Never a started program and never Windows' counters: they cost
hundreds of times as much (the design and its measurements: ``Docs/Reference/System_Stats_Widget.md`` 4.5).
"""
from __future__ import annotations

from collections import deque
from functools import lru_cache

from core.gpu_load import nvml
from core.gpu_load.reader import GpuLoadReader, GpuReading, process_memory

#: How the number comes about, for the tooltips.
GPU_LOAD_EXPLAINED = (
    "How hard the graphics card works, as a share of the most it can do. Task Manager only counts how much of the time "
    "it was busy, and a card that slows down to save power is busy for longer with the same work."
)


#: What the performance text (``--perf``) showed, one ``(the mode's GPU ms a frame, GpuReading)`` a second, either
#: ``None`` where unknown. The log's next usage line takes them all.
text_seconds: deque[tuple[float | None, GpuReading | None]] = deque(maxlen=60)

_installed = lru_cache(maxsize=1)(nvml.installed)


def driver_present() -> bool:
    """Whether a GPU figure can be expected here, for a layout that must know it before anything is read: a driver is
    installed, and no reader of this process has given it up."""
    return _installed() and not process_memory.unreadable


__all__ = ["GPU_LOAD_EXPLAINED", "GpuLoadReader", "GpuReading", "driver_present"]
