"""Bounded CPU ribbon-path reference. No Qt/GL, clock, simulation or EB coupling.

Coordinates are caller-owned, monotonically increasing logical sample times (or
another declared absolute parameter), never normalized by the live sample count.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


MAX_PATH_SAMPLES = 256
MAX_SUBDIVISIONS = 8
MAX_STRIP_STATIONS = (MAX_PATH_SAMPLES - 1)*MAX_SUBDIVISIONS + 1
CUSP_COSINE = -1 + 1e-6  # two chords nearer to a reversal than this end the strip
MAX_WORLD_MAGNITUDE = 1e6
MAX_TWIST_MAGNITUDE = 1e6
MAX_COORDINATE_MAGNITUDE = 1e12
# How many flat pieces stand for the curve, across the sheet and from knot to knot (a quarter of a unit). A piece lies off
# the curve by its length squared over eight times the curve's radius. A curled sheet of cloth rolls over tightly: with 24
# across its outline on a pale floor went in bumps of 2 to 4 pixels at 4K; along it, a crest half a unit round is 1.2 pixels
# off with two stations and half a pixel with three. A bowed sheet of light bends far less across: 16 lie within a third of a
# pixel where 8 were nearly four off, and four stations are enough along it: as many pieces as the eight by eight of before.
CLOTH_STRIPS, CLOTH_STATIONS = 48, 3
BOW_STRIPS, BOW_STATIONS = 16, 4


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
