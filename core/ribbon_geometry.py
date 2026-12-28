"""Bounded CPU ribbon-path reference. No Qt/GL, clock, simulation or EB coupling.

Coordinates are caller-owned, monotonically increasing logical sample times (or
another declared absolute parameter), never normalized by the live sample count.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


MAX_PATH_SAMPLES = 256
MAX_WORLD_MAGNITUDE = 1e6
MAX_TWIST_MAGNITUDE = 1e6
MAX_COORDINATE_MAGNITUDE = 1e12


@dataclass(frozen=True, slots=True)
class PathSample:
    coordinate: float
    position: tuple[float, float, float]
    half_width: float = .25
    twist: float = 0.

    def admitted(self) -> 'PathSample':
        try:
            q, width, twist = float(self.coordinate), float(self.half_width), float(self.twist)
            point = tuple(float(v) for v in self.position)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError('Invalid ribbon sample') from error
        if len(point) != 3 or not all(math.isfinite(v) for v in (q, *point, width, twist)) or abs(q) > MAX_COORDINATE_MAGNITUDE or not 0 < width <= MAX_WORLD_MAGNITUDE or abs(twist) > MAX_TWIST_MAGNITUDE or any(abs(v) > MAX_WORLD_MAGNITUDE for v in point):
            raise ValueError('Ribbon samples require finite coordinates, positive width and bounded position/width/twist')
        return PathSample(q, point, width, twist)
