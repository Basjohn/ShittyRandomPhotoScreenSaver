"""Which single blocks of the Voxel Sphere's shell the voice and the tracer stand on: never more than three each.

``sphere_frame_runtime`` hears the music and says how loud and how bright; this module only says where, block by block:

* ``VoiceBlocks``: the voice stands on three blocks of the surface, side by side, the bright one between or at the corner
  of two dimmer ones. When a phrase opens elsewhere the two go out, the bright one walks there over the shell one block at a
  time, and the next three form there.
* ``TracerBlocks``: three blocks, each on its own way over the shell. They go by the distance the music's events queue,
  one after the other, and lie still without. Two that come close part, outward, each in a direction of its own.

Pure logic: no Qt, no clock of its own (the runtime's step is passed in), the same draw of chances in every run.
"""
from __future__ import annotations

import heapq
import math
import random
from functools import lru_cache

from widgets.spotify_visualizer.sphere_zones import leading_blocks, shell_blocks, surface_blocks

Direction = tuple[float, float, float]

#: No more than this many blocks are ever lit for the voice, and none more for the tracer.
BLOCKS = 3
#: One of the voice's: its direction (x, y, z), its share of the voice's light and its share of the voice's height.
VOICE_BLOCK_FLOATS = 5
#: One of the tracer's: its direction and its share of the tracer's light.
TRACER_BLOCK_FLOATS = 4

#: The two beside the bright one: their share of its light and of its height.
_BESIDE_LIGHT = (0.50, 0.40)
_BESIDE_STANDS = (0.84, 0.72)
#: They go out in this time, the bright one walks a block in this, standing this share of its height, and as it arrives
#: the next two come up in this.
_PARTS_S = 0.10
_STEP_S = 0.060
_WALKS_AT = 0.45
_FORMS_S = 0.22

#: The tracer's light is out at this drive and lower.
TRACER_OUT = 0.05

#: Two blocks no farther apart than this (radians) touch, across an edge at the most.
_BESIDE = 0.30

#: How far the tracer travels (radians) while each of its blocks moves on once. At its fastest, 1.9 a second, a block is
#: lit a third of a second, so none of them flashes.
_TRACER_STAY = 0.66
#: How far a block of it leaps, and nearer than this two of them are a clump and part.
_LEAP = (0.15, 0.50)
_APART = 0.72
#: It turns at most this much of its own accord, and this much from straight outward when it parts (radians).
_STRAYS = 0.40
_PARTS_WITHIN = 1.0
#: Where it sets out: its three blocks this far round a middle, itself this far from the picture's (radians).
_SETS_OUT = 0.42
_SEEN = (0.25, 0.80)


def _dot(a: Direction, b: Direction) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _angle(a: Direction, b: Direction) -> float:
    return math.acos(max(-1.0, min(1.0, _dot(a, b))))


def _unit(a: Direction) -> Direction:
    length = math.sqrt(_dot(a, a))
    return (a[0] / length, a[1] / length, a[2] / length) if length > 1.0e-9 else (0.0, 0.0, 0.0)


def _along(at: Direction, way: Direction) -> Direction:
    """``way`` as it runs over the shell at ``at`` (a unit tangent; any one where it has none)."""
    lies = _dot(at, way)
    flat = _unit((way[0] - lies * at[0], way[1] - lies * at[1], way[2] - lies * at[2]))
    if flat != (0.0, 0.0, 0.0):
        return flat
    return _along(at, (0.0, 1.0, 0.0) if abs(at[1]) < 0.9 else (1.0, 0.0, 0.0))


def _turned(at: Direction, way: Direction, angle: float) -> Direction:
    """The tangent ``way`` at ``at``, turned by ``angle``."""
    x, y, z = at
    side = (y * way[2] - z * way[1], z * way[0] - x * way[2], x * way[1] - y * way[0])
    c, s = math.cos(angle), math.sin(angle)
    return way[0] * c + side[0] * s, way[1] * c + side[1] * s, way[2] * c + side[2] * s


def _smooth(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def nearest_block(direction: Direction) -> int:
    """The block the voice can lead from (``leading_blocks``) that lies nearest to ``direction``."""
    blocks = shell_blocks()
    return max(leading_blocks(), key=lambda at: _dot(blocks[at], direction))


@lru_cache(maxsize=None)
def _within(block: int, least: float, most: float) -> tuple[int, ...]:
    """The blocks between ``least`` and ``most`` radians from ``block``."""
    blocks = shell_blocks()
    return tuple(at for at, other in enumerate(blocks) if at != block and least <= _angle(blocks[block], other) <= most)


@lru_cache(maxsize=None)
def beside(block: int) -> tuple[int, ...]:
    """The blocks that touch ``block``, nearest first."""
    blocks = shell_blocks()
    away = sorted((_angle(blocks[block], other), at) for at, other in enumerate(blocks) if at != block)
    return tuple(at for angle, at in away if angle < _BESIDE)


@lru_cache(maxsize=None)
def groups_with(block: int) -> tuple[tuple[int, int], ...]:
    """The pairs that join ``block`` in a group: each of them shares a whole face with it, and they form a corner with it
    where that can be, a row where not."""
    blocks, near = shell_blocks(), leading_blocks().get(block, ())
    pairs = [(a, b) for index, a in enumerate(near) for b in near[index + 1:]]
    corners = [pair for pair in pairs if _angle(blocks[pair[0]], blocks[pair[1]]) < _BESIDE]
    return tuple(corners or pairs)


@lru_cache(maxsize=32)
def way_over_the_shell(start: int, end: int) -> tuple[int, ...]:
    """The way from one block to another, every one beside the last (both ends in it): short, and over the surface
    blocks where they reach."""
    blocks = shell_blocks()
    came: dict[int, int] = {}
    cost = {start: 0.0}
    waiting = [(0.0, start)]
    while waiting:
        spent, at = heapq.heappop(waiting)
        if at == end:
            break
        if spent > cost[at]:
            continue
        for other in beside(at):
            # Small steps before long ones, and round what lies at the foot of a step of the ball.
            total = spent + _angle(blocks[at], blocks[other]) ** 1.5 * (1.0 if other in surface_blocks() else 2.5)
            if total < cost.get(other, math.inf):
                cost[other], came[other] = total, at
                heapq.heappush(waiting, (total, other))
    way = [end]
    while way[-1] != start:
        way.append(came[way[-1]])
    return tuple(reversed(way))


class VoiceBlocks:
    """The voice's one bright block and the two beside it."""

    def __init__(self) -> None:
        self._way: tuple[int, ...] = ()
        self._walked = 0.0
        self._formed = 0.0
        self._company: tuple[int, ...] = ()
        self._places = 0

    @property
    def blocks(self) -> tuple[int, ...]:
        """The blocks it is on now, and the one it is stepping to."""
        at = int(self._walked)
        return self._way[at:at + 2] + (self._company if self._formed > 0.0 else ())

    @property
    def settled(self) -> bool:
        """Whether it has arrived where it was last sent."""
        return bool(self._way) and self._walked >= len(self._way) - 1

    def go_to(self, place: Direction) -> None:
        """A phrase opens at ``place`` (a block's direction): walk there. The very first one forms where it opens."""
        end = nearest_block(place)
        if not self._way:
            self._way = (end,)
            return
        # From where it is now, also in the middle of a walk: the step it is on is finished first.
        at = int(self._walked)
        ahead = self._way[at:at + 2]
        self._walked -= at
        self._way = (ahead if len(ahead) < 2 or self._walked > 0.0 else ahead[:1])
        self._way = self._way[:-1] + way_over_the_shell(self._way[-1], end)

    def step(self, dt: float) -> tuple[float, ...]:
        """One frame on: ``BLOCKS`` times ``VOICE_BLOCK_FLOATS`` numbers (nothing while no phrase has opened yet)."""
        if not self._way:
            return ()
        dt = max(0.0, dt)
        last = len(self._way) - 1
        if self.settled and not self._formed:
            self._company = self._joined_by(self._way[-1])
        if not self.settled or self._company not in groups_with(self._way[-1]):
            self._formed = max(0.0, self._formed - dt / _PARTS_S)
            # One of the two has gone before the first step, or four blocks would be lit.
            if self._formed <= 0.5 and not self.settled:
                self._walked = min(float(last), self._walked + dt / _STEP_S)
        else:
            self._formed = min(1.0, self._formed + dt / _FORMS_S)
        at = min(int(self._walked), last)
        over = _smooth((self._walked - at - 0.2) / 0.6)                    # it stands on a block, then is on the next
        stands = _WALKS_AT + (1.0 - _WALKS_AT) * _smooth(self._formed)
        out = [(self._way[at], 1.0 - over, stands * (1.0 - over))]
        if over > 0.0:
            out.append((self._way[at + 1], over, stands * over))
        if self._formed > 0.0:
            first, second = self._company
            out.append((first, _BESIDE_LIGHT[0] * _smooth(2.0 * self._formed), _BESIDE_STANDS[0] * _smooth(2.0 * self._formed)))
            if self._formed > 0.5:
                share = _smooth(2.0 * self._formed - 1.0)
                out.append((second, _BESIDE_LIGHT[1] * share, _BESIDE_STANDS[1] * share))
        return _packed(out, VOICE_BLOCK_FLOATS)

    def _joined_by(self, block: int) -> tuple[int, int]:
        """The two that join it on ``block``: not the same two each time it stands there."""
        groups = groups_with(block)
        self._places += 1
        return groups[(block + self._places) % len(groups)]


class TracerBlocks:
    """The tracer's three blocks."""

    def __init__(self) -> None:
        self._random = random.Random(20261226)
        self._at: list[int] = []
        self._ways: list[Direction] = []
        self._clock = 0.0

    @property
    def blocks(self) -> tuple[int, ...]:
        return tuple(self._at)

    def rest(self) -> None:
        """It has gone out: the next time it sets out anew."""
        self._at = []

    def step(self, travelled: float, viewer: Direction, taken: tuple[int, ...] = ()) -> tuple[float, ...]:
        """``travelled`` radians on: ``BLOCKS`` times ``TRACER_BLOCK_FLOATS`` numbers. ``viewer`` is the shell's
        direction towards the viewer, ``taken`` the blocks it keeps off (the voice's)."""
        if not self._at:
            self._set_out(viewer, taken)
        before = self._clock
        self._clock += max(0.0, travelled) / _TRACER_STAY
        for own in range(BLOCKS):
            # They take turns, a third of a stay apart: one comes up as another goes out.
            if math.floor(self._clock + own / BLOCKS) > math.floor(before + own / BLOCKS):
                self._leap(own, viewer, taken)
        out = []
        for own, block in enumerate(self._at):
            stay = (self._clock + own / BLOCKS) % 1.0
            out.append((block, _smooth(3.0 * stay) * _smooth(3.0 * (1.0 - stay))))
        return _packed(out, TRACER_BLOCK_FLOATS)

    def _set_out(self, viewer: Direction, taken: tuple[int, ...]) -> None:
        blocks, chance = shell_blocks(), self._random
        turn = chance.uniform(0.0, math.tau)
        off = chance.uniform(*_SEEN)
        way = _turned(viewer, _along(viewer, (0.0, 1.0, 0.0)), chance.uniform(0.0, math.tau))
        middle = _unit(tuple(math.cos(off) * v + math.sin(off) * w for v, w in zip(viewer, way)))
        self._at, self._ways = [], []
        for own in range(BLOCKS):
            way = _turned(middle, _along(middle, (0.0, 1.0, 0.0)), turn + own * math.tau / BLOCKS)
            spot = _unit(tuple(math.cos(_SETS_OUT) * m + math.sin(_SETS_OUT) * w for m, w in zip(middle, way)))
            free = [at for at in range(len(blocks)) if at not in taken and at not in self._at]
            block = max(free, key=lambda at: _dot(blocks[at], spot))
            self._at.append(block)
            self._ways.append(_along(blocks[block], way))

    def _leap(self, own: int, viewer: Direction, taken: tuple[int, ...]) -> None:
        blocks, chance = shell_blocks(), self._random
        here, way = blocks[self._at[own]], self._ways[own]
        others = [blocks[at] for index, at in enumerate(self._at) if index != own]
        near = [other for other in others if _angle(here, other) < _APART]
        if near:
            # A clump: outward, away from the ones beside it, each its own way.
            middle = tuple(sum(other[axis] for other in near) for axis in range(3))
            way = _turned(here, _along(here, tuple(-value for value in middle)), chance.uniform(-_PARTS_WITHIN, _PARTS_WITHIN))
        else:
            way = _turned(here, way, chance.uniform(-_STRAYS, _STRAYS))
        # What wanders round the ball's edge turns back to where it is seen.
        hidden = max(0.0, min(1.0, (0.45 - _dot(here, viewer)) / 0.6))
        home = _along(here, viewer)
        way = _along(here, tuple(w + 1.6 * hidden * h for w, h in zip(way, home)))
        free = [at for at in _within(self._at[own], *_LEAP) if at not in taken and at not in self._at]

        def suits(at: int) -> float:
            there = blocks[at]
            crowd = sum(max(0.0, 1.0 - _angle(there, other) / _APART) for other in others)
            return _dot(_along(here, there), way) - 1.5 * crowd

        block = max(free, key=suits)
        self._at[own] = block
        self._ways[own] = _along(blocks[block], way)


def _packed(rows: list[tuple[float, ...]], width: int) -> tuple[float, ...]:
    """Each row's block as its direction, its shares after it; the rows that are missing as zeros."""
    blocks = shell_blocks()
    out: list[float] = []
    for block, *shares in rows:
        out.extend((*blocks[block], *shares))
    return tuple(out + [0.0] * (BLOCKS * width - len(out)))


__all__ = ["BLOCKS", "TRACER_BLOCK_FLOATS", "TRACER_OUT", "TracerBlocks", "VOICE_BLOCK_FLOATS", "VoiceBlocks", "beside",
           "groups_with", "nearest_block", "way_over_the_shell"]
