"""The numbers of the clock that never grows coarse: what the record carries of a time. ``rendering.gl_programs.steady_clock``
is its shader side and says how it is used."""
from __future__ import annotations

import math

#: Ticks a second, and after how many units of ``clockRuns`` it comes round. A pace is kept to 1 / ``PACES`` a second.
TICKS, ROUND = 256, 1024
PACES = 2 ** 32 // (TICKS * ROUND)


def steady(seconds: float) -> tuple[float, float]:
    """``seconds`` since the start as the two numbers of a ``clock``: both are exact in 32 bits, the second to 1/65536 s."""
    ticks = float(seconds) * TICKS
    whole = math.floor(ticks)
    return float((whole >> 16) & 0xFFFF), (whole & 0xFFFF) + (ticks - whole)


__all__ = ["PACES", "ROUND", "TICKS", "steady"]
