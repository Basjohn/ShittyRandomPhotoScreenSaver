"""Smoke carried by a flow (N6.3; Docs/Tasks/Design/N6_3_Smoke.md): the numbers both halves share, and what follows the
clock.

The native core keeps the air and the smoke on two grids and carries both on by the time that has passed
(``rendering.gl_programs.smoke_flow``). A grid holds only what is smooth: how much smoke is at a place, where along the
wave and when it was let go. What the music was at that time (``SAID``) is kept beside them, so the smoke can be drawn
with the music written in it, as fine as the picture is.

This half keeps the frame's own clock: the ticks passed, what the music says now and the whirls a hit lets go. No Qt,
no GPU."""
from __future__ import annotations

import math
from dataclasses import dataclass

#: The clock's ticks a second: finer than any frame, so no time is lost in a frame that is not drawn.
TICKS_PER_SECOND = 480
#: Cells of the two grids (across, up): the air's, and the smoke's, ``FINE`` of its cells to one of the air's.
AIR_CELLS, FINE = (256, 80), 4
SMOKE_CELLS = (AIR_CELLS[0] * FINE, AIR_CELLS[1] * FINE)
#: What the music said is kept this many times a second, for this many seconds (longer than any smoke lives).
SAID_PER_SECOND, SAID_SECONDS = 64, 16
#: The longest step the flow takes at once (seconds), and the gap past which the smoke starts afresh.
LONGEST_STEP, GAP = 1.0 / 15.0, 2.0
#: Ticks come round at this many (a gap over the turn is told from their difference, never from their size), and so does
#: the time the threads are drawn with (seconds): a whole number of ``SAID_SECONDS``.
ROUND, TIME_ROUND = 1 << 30, 1024
#: Paths that may smoke at once, and the whirls standing at once.
RIBBONS, WHIRLS = 4, 3
#: How long a whirl lives, how soon it is wound up, the least time between two (seconds).
WHIRL_LIFE, WHIRL_RISE, WHIRL_APART = 6.5, 0.8, 2.2
#: The share of the smoke's climb a whirl climbs with.
WHIRL_CLIMB = 0.6
#: How soon the smoke let go rises and falls with what feeds it (seconds): the music drops out for a frame now and then.
SWELL, EBB = 0.25, 0.6
#: A hit's line: how soon it is there and how soon it is over (seconds). Eased, so its light comes and goes.
LINE_RISE, LINE_FALL = 0.035, 0.11
#: The voice's share of the smoke eases over this (seconds).
VOICE_EASE = 0.12


@dataclass(frozen=True)
class SmokeAir:
    """The air a frame's smoke moves in: how fast it lifts and drifts (world units a second), how strongly it curls."""
    rise: float = 0.8
    wind: float = 0.0
    curl: float = 1.0


@dataclass(frozen=True)
class SmokeControls:
    """A mode's settings for its smoke, each pair a quiet and a loud end."""
    amount: tuple = (0.3, 1.0)
    rise: tuple = (0.6, 1.1)
    wind: float = 0.9
    curl: tuple = (0.7, 1.3)
    whirls: float = 1.0
    place: float = 0.3      # where along the picture (0 left, 1 right)

    def air(self, share: float, side: float = 1.0) -> SmokeAir:
        """``side``: which way along world x the smoke trails, behind what it leaves."""
        return SmokeAir(_between(self.rise, share), self.wind * side, _between(self.curl, share))

    def amount_at(self, share: float) -> float:
        return _between(self.amount, share)


def _between(ends: tuple, share: float) -> float:
    return ends[0] + (ends[1] - ends[0]) * min(max(float(share), 0.0), 1.0)


@dataclass(frozen=True)
class SmokeFrame:
    """What the native record takes of a frame."""
    step: int               # ticks reached (``ROUND``)
    time: float             # the same in seconds (``TIME_ROUND``)
    amount: float           # how much smoke is let go
    line: float             # how strongly a hit is writing its line now (0..1)
    voice: float            # how full the smoke let go now is of what is held: a voice, a pad (0..1)
    air: SmokeAir
    carried: float          # world x a second the wave travels, and its smoke with it
    travelled: float        # what world x lacks of a piece of the wave's own number (``TIME_ROUND``), so threads stay on it
    at: float               # world x the source is at
    span: tuple             # the grids' left edge, foot, width and height in the world
    whirls: tuple           # each: world x and y, turning speed now (its sign the way), size; a size of 0 is none


class SmokeClock:
    """The smoke's own state between frames."""

    def __init__(self) -> None:
        self._time = 0.0
        self._amount = self._line = self._hit = self._voice = 0.0
        self._whirls: list[tuple] = []
        self._last = -math.inf
        self._serial = 0

    def advance(self, dt: float, air: SmokeAir, *, amount: float = 1.0, at: float = 0.0, view: tuple = (-6.0, 6.0),
                top: float = 5.5, travel: float = 0.0, speed: float = 0.0, hit: float = 0.0, voice: float = 0.0,
                whirl: float = 0.0, side: float = 1.0) -> SmokeFrame:
        """One frame on. ``view``, ``top``: the world x the picture shows and the height of its top edge. ``travel``,
        ``speed``: the wave's way and pace against world x's ``side``. ``hit`` (0..1) writes a line, and lets a whirl go
        where ``whirl`` (its strength at a full hit) is above 0."""
        dt = max(float(dt), 0.0)
        self._time += dt
        self._amount = _eased(self._amount, amount, dt, SWELL, EBB)
        self._voice = _eased(self._voice, min(max(voice, 0.0), 1.0), dt, VOICE_EASE, VOICE_EASE)
        self._hit = max(self._hit * math.exp(-dt / LINE_FALL), min(max(float(hit), 0.0), 1.0))
        self._line = _eased(self._line, self._hit, dt, LINE_RISE, LINE_FALL)
        carried, width = -side * speed, max(view[1] - view[0], 1e-3)
        self._whirls = [(born, x + dt * (carried + air.wind), y + dt * WHIRL_CLIMB * air.rise, power, size)
                        for born, x, y, power, size in self._whirls if self._time - born < WHIRL_LIFE]
        if whirl > 0.0 and hit >= 0.25 and self._time - self._last >= WHIRL_APART:
            self._last, self._serial = self._time, self._serial + 1
            # Every third turns the other way, and each stands on another part of the picture than the last: a street of
            # them, not a screw.
            turn, share = -1.0 if self._serial % 3 == 0 else 1.0, math.fmod(self._serial * 0.618034, 1.0)
            self._whirls.append((self._time, view[0] + width * (0.12 + 0.76 * share), top * (0.42 + 0.2 * (1.0 - share)),
                                 side * turn * whirl * (0.5 + 0.5 * hit), 0.09 * width * (0.8 + 0.5 * share)))
            self._whirls = self._whirls[-WHIRLS:]
        rows = [(x, y, power * _wound(self._time - born), size) for born, x, y, power, size in self._whirls]
        rows += [(0.0, 0.0, 0.0, 0.0)] * (WHIRLS - len(rows))
        cell = max(1.1 * width / SMOKE_CELLS[0], 1.12 * max(top, 1e-3) / SMOKE_CELLS[1])
        middle, across = 0.5 * (view[0] + view[1]), cell * SMOKE_CELLS[0]
        return SmokeFrame(int(self._time * TICKS_PER_SECOND) % ROUND, math.fmod(self._time, TIME_ROUND), self._amount,
                          self._line, self._voice, air, carried, (side * travel) % TIME_ROUND, float(at),
                          (middle - 0.5 * across, 0.0, across, cell * SMOKE_CELLS[1]), tuple(rows))


def _wound(age: float) -> float:
    """How strongly a whirl of that age turns: wound up, then spent."""
    left = min(max((WHIRL_LIFE - age) / (0.4 * WHIRL_LIFE), 0.0), 1.0)
    return (1.0 - math.exp(-age / WHIRL_RISE)) * left * left * (3.0 - 2.0 * left)


def _eased(value: float, target: float, dt: float, up: float, down: float) -> float:
    return value + (target - value) * (1.0 - math.exp(-dt / (up if target > value else down)))


__all__ = ["AIR_CELLS", "FINE", "GAP", "LONGEST_STEP", "RIBBONS", "ROUND", "SAID_PER_SECOND", "SAID_SECONDS",
           "SMOKE_CELLS", "SmokeAir", "SmokeClock", "SmokeControls", "SmokeFrame", "TICKS_PER_SECOND", "TIME_ROUND",
           "WHIRLS", "WHIRL_LIFE"]
