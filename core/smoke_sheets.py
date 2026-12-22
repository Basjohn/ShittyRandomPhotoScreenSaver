"""Smoke as moving sheets (N6.3; Docs/Tasks/Design/N6_3_Smoke.md): the numbers both halves share, and what follows the clock.

A wick is a short line on whatever smokes. Every second step it leaves a line of points behind; the native core carries
each through the air (``rendering.gl_programs.smoke_sheets``), and the lines drawn together are a sheet of smoke. Points
never read a neighbour, so a frame runs every step that is due at once and any frame rate gives the same smoke.

This half keeps the frame's own clock: the step, where the air has moved to, and the whirls a hit let go. No Qt, no GPU."""
from __future__ import annotations

import math
from dataclasses import dataclass

#: Steps a second; a wick leaves a line every ``EVERY`` of them. Lines a wick keeps, points in one, wicks a program has.
STEPS_PER_SECOND, EVERY = 60, 2
ROWS, COLUMNS, WICKS = 384, 64, 4
#: A point's bytes: place and smoke, drift and birth step, colour.
POINT_BYTES = 48
#: The longest life a line can have: what the kept lines cover.
LONGEST = (ROWS - 2) * EVERY / STEPS_PER_SECOND
#: Steps past this many in one frame are a gap, not a slow frame: the smoke starts afresh.
MOST_DUE = 120
#: Birth steps are kept in a float beside other values: they come round at this many (a line's age never does).
ROUND = 1 << 20
#: Whirls standing at once; how long one lives and how soon it is wound up (seconds); the least time between two.
WHIRLS, WHIRL_LIFE, WHIRL_RISE, WHIRL_APART = 4, 7.5, 0.7, 2.0
#: Seconds a wick rides along with what smokes before it lets go, at the speed ``RIDE_SPEED`` (world units a second): it
#: rides about as far at any speed, so a slow ribbon's smoke is not cut into puffs. A spot has two, half a ride apart, one rising as the other
#: falls, so a spot never stops smoking; ``RIDE_LAG`` keeps the spots from changing over together.
RIDE, RIDE_SPEED, RIDE_LAG = 4.0, 1.5, 0.23
#: Seconds its amount takes to follow more music, and less: what feeds it can flicker for a frame, smoke cannot.
SWELL, EBB = 0.25, 1.2
#: Seconds a wick's height takes to follow what it lies on: waves run past it, and smoke that bobs with each of them
#: leaves in zigzags.
SETTLE = 0.4
#: Seconds a point of a wick takes to smoke again, and to stop, where what it lies on comes and goes: a line that starts
#: or ends at full smoke is a straight cut through the sheet.
LIGHT_UP, DIE_DOWN = 0.3, 0.35
#: The share of the air's speed the eddies move with: a little less than the smoke, so it runs through them.
EDDY_SHARE = 0.8


@dataclass(frozen=True)
class SmokeAir:
    """The air a frame's smoke moves in: how fast it lifts and drifts (world units a second), how strongly it curls."""
    rise: float = 0.8
    wind: float = 0.9
    curl: float = 1.0


@dataclass(frozen=True)
class SmokeControls:
    """A mode's settings for its smoke, each pair a quiet and a loud end."""
    amount: tuple = (0.3, 1.0)
    rise: tuple = (0.6, 1.1)
    wind: float = 0.9
    curl: tuple = (0.7, 1.3)
    whirls: float = 1.0
    size: float = 1.0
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
    """What the native record takes of a frame: the step reached and how far past it the frame is (0..1), where the air
    has moved to, and each whirl (birth step, wick, turning speed, size; a size of 0 is none)."""
    step: int
    past: float
    amount: float
    air: SmokeAir
    moved: tuple
    whirls: tuple
    at: float = 0.0         # world x its first spot stands at
    rides: tuple = ()       # each wick's: how far along from its spot, its share of the smoke, which ride it is on


class SmokeClock:
    """The smoke's own state between frames."""

    def __init__(self) -> None:
        self._time = 0.0
        self._ridden = 0.0      # rides since the start
        self._amount = 0.0
        self._moved = [0.0, 0.0]
        self._whirls: list[tuple] = []
        self._last = -math.inf
        self._serial = 0
        self._rides = [None] * WICKS

    def _ride(self, wick: int) -> tuple[int, float]:
        """The wick's ride by number, and its share of its spot's smoke."""
        turn = self._ridden + 0.5 * (wick % 2) + RIDE_LAG * (wick // 2)
        return int(turn), math.sin(math.pi * turn) ** 2

    def advance(self, dt: float, air: SmokeAir, *, amount: float = 1.0, at: float = 0.0, travel: float = 0.0, speed: float = 0.0, hit: float = 0.0, whirl: float = 0.0, size: float = 1.0, side: float = 1.0) -> SmokeFrame:
        """One frame on: ``hit`` (0..1) lets a whirl go where ``whirl`` (its strength at a full hit) is above 0."""
        self._time += max(float(dt), 0.0)
        pace = min(max(abs(speed) / RIDE_SPEED, 0.3), 1.6) / RIDE
        self._ridden += max(float(dt), 0.0) * pace
        self._amount += (amount - self._amount) * (1.0 - math.exp(-dt / (SWELL if amount > self._amount else EBB)))
        self._moved[0] += dt * air.wind * EDDY_SHARE
        self._moved[1] += dt * air.rise * EDDY_SHARE
        self._whirls = [w for w in self._whirls if self._time - w[0] < WHIRL_LIFE]
        if whirl > 0.0 and hit >= 0.25 and self._time - self._last >= WHIRL_APART:
            self._last, self._serial = self._time, self._serial + 1
            # Every third turns the other way, by the other spot: a street of them, not a screw.
            spot, turn = (1, -1.0) if self._serial % 3 == 0 else (0, 1.0)
            wick = max((2 * spot, 2 * spot + 1), key=lambda w: self._ride(w)[1])
            scale = size * (1.1 + 0.6 * math.fmod(self._serial * 0.618, 1.0))
            self._whirls.append((self._time, wick, side * turn * whirl * (0.5 + 0.5 * hit), scale))
            self._whirls = self._whirls[-WHIRLS:]
        rides = []
        for wick in range(WICKS):
            serial, share = self._ride(wick)
            if self._rides[wick] is None or self._rides[wick][0] != serial:     # it starts ahead of its spot and ends past it
                self._rides[wick] = (serial, travel, speed / pace * 0.5)
            _serial, since, ahead = self._rides[wick]
            rides.append((ahead - (travel - since), share, float(serial % 1024 + 1)))
        steps = self._time * STEPS_PER_SECOND
        step = int(steps)
        rows = [(int(born * STEPS_PER_SECOND) % ROUND, wick, power, scale) for born, wick, power, scale in self._whirls]
        rows += [(0, 0, 0.0, 0.0)] * (WHIRLS - len(rows))
        return SmokeFrame(step, steps - step, self._amount, air, (*self._moved, self._time), tuple(rows), float(at), tuple(rides))


__all__ = ["COLUMNS", "DIE_DOWN", "EDDY_SHARE", "EVERY", "LIGHT_UP", "LONGEST", "MOST_DUE", "POINT_BYTES", "ROUND", "ROWS", "SETTLE", "STEPS_PER_SECOND",
           "SmokeAir", "SmokeClock", "SmokeControls", "SmokeFrame", "WHIRLS", "WHIRL_LIFE", "WHIRL_RISE", "WICKS"]
