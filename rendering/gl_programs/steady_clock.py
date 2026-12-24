"""A clock for shaders that never grows coarse, however long it has run.

A 32-bit float of seconds has a step of .008 s after a day and .016 s after two: whatever is worked out from it moves in
jumps. So the record carries a count of whole ticks in two numbers (``steady``), and a shader never sees the time: it asks how
far something of a fixed pace has come. That is one whole-number multiplication, which goes round by itself exactly where the
answer does, so nothing jumps when the count begins again either (after 194 days).

``clockRuns(clock, pace)``: how far something has come that covers ``pace`` a second, 0 up to 1024 and round again. Good
wherever 1024 further is the same place: a scroll through noise whose table is 1024 wide (or a half, a quarter ... of that), or
whole turns. What is scaled or turned after it has moved no longer goes round there: scale the pace instead,
``noise(p * s + clockRuns(clock, pace * s))``.
``clockTurns(clock, pace, starts)``: the same for what comes again and again: which time this is (its whole part, for a seed)
and how far it is on (``fract``).
``clockSwings(clock, pace)``: for ``sin`` and ``cos``: radians, ``pace`` of them a second.
``clockRound(x)``: a count that ran with the clock, as the same number (-512 up to 512) after every round: for a seed.

For whoever writes the next Visualizer: no time and no way gone reaches a shader as one float. Hand over a clock and how fast
a thing goes; a way the music drives is summed in Python and handed over as a clock too (``steady(way)``, asked at pace 1).
Keep what stands still apart from what moves, and ask for every scaled, turned or octave's pace by itself. Noise that runs is
``skyNoise2`` or ``skyFbm2`` with a pace (``scene3d_sky``); a lattice of one's own has to go round after 1024 cells (or a
half, a quarter ...). A drift worked out in Python has to be a whole number of its rounds in the clock's (2^24 s), or it
leaps there. ``tests/test_steady_clock.py`` reads the texts of the modes that keep to this: put a new one in.
"""
from __future__ import annotations

import math

#: Ticks a second, and after how many units of ``clockRuns`` it comes round. A pace is kept to 1 / ``PACES`` a second.
TICKS, ROUND = 256, 1024
PACES = 2 ** 32 // (TICKS * ROUND)

STEADY_CLOCK_GLSL = f"""
#ifndef STEADY_CLOCK
#define STEADY_CLOCK
float clockRuns(vec2 clock, float pace) {{      // rendering/gl_programs/steady_clock.py says how
    uint own = uint(abs(pace) * {float(PACES)} + 0.5), at = ((uint(clock.x) << 16) + uint(clock.y)) * own + uint(fract(clock.y) * float(own));
    return (pace < 0.0 ? -1.0 : 1.0) * float(at) / {float(2 ** 32 // ROUND)};
}}
vec2 clockRuns(vec2 clock, vec2 pace) {{ return vec2(clockRuns(clock, pace.x), clockRuns(clock, pace.y)); }}
float clockTurns(vec2 clock, float pace, float starts) {{ return mod(clockRuns(clock, pace) + starts, {float(ROUND)}); }}
float clockRound(float x) {{ return mod(x + {float(ROUND // 2)}, {float(ROUND)}) - {float(ROUND // 2)}; }}
float clockSwings(vec2 clock, float pace) {{ return 6.283185307 * clockRuns(clock, pace / 6.283185307); }}
#endif
"""

#: For noise that runs through its own cells: ``clockCells(clock, pace, rest)``, the whole cells it has come (``clockRuns``
#: 0 up to 1024) and the ``rest`` of one, each exact, so a slow sky moves as finely in the last cell as in the first.
STEADY_CELLS_GLSL = STEADY_CLOCK_GLSL + f"""
#ifndef STEADY_CELLS
#define STEADY_CELLS
int clockCells(vec2 clock, float pace, out float rest) {{
    uint own = uint(abs(pace) * {float(PACES)} + 0.5), at = ((uint(clock.x) << 16) + uint(clock.y)) * own + uint(fract(clock.y) * float(own));
    int way = pace < 0.0 ? -1 : 1;
    rest = float(way) * float(at & {2 ** 32 // ROUND - 1}u) / {float(2 ** 32 // ROUND)};
    return way * int(at / {2 ** 32 // ROUND}u);
}}
#endif
"""


#: The same for what starts over with every round of its own: ``clockFract(clock, pace)`` 0 up to 1, exact however far it has
#: come (a place along a path, a tile that repeats), and ``clockAngle(clock, pace)``, ``clockSwings`` as finely.
STEADY_ROUNDS_GLSL = STEADY_CELLS_GLSL + """
#ifndef STEADY_ROUNDS
#define STEADY_ROUNDS
float clockFract(vec2 clock, float pace) { float rest; clockCells(clock, pace, rest); return rest; }
vec2 clockFract(vec2 clock, vec2 pace) { return vec2(clockFract(clock, pace.x), clockFract(clock, pace.y)); }
float clockAngle(vec2 clock, float pace) { return 6.283185307 * clockFract(clock, pace / 6.283185307); }
#endif
"""


def steady(seconds: float) -> tuple[float, float]:
    """``seconds`` since the start as the two numbers of a ``clock``: both are exact in 32 bits, the second to 1/65536 s."""
    ticks = float(seconds) * TICKS
    whole = math.floor(ticks)
    return float((whole >> 16) & 0xFFFF), (whole & 0xFFFF) + (ticks - whole)


__all__ = ["PACES", "ROUND", "STEADY_CELLS_GLSL", "STEADY_CLOCK_GLSL", "STEADY_ROUNDS_GLSL", "TICKS", "steady"]
