"""Where the lumps of Extruded Bubble's drifting ice are, on the CPU: the simulation's side of
``rendering.gl_programs.extruded_bubble_ice_lumps``, whose shaders draw them on the same way."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from core.constants.extruded_bubble_world import WORLD_CENTER, WORLD_HALF
from core.extruded_ice import MIDDLE, WAYS, WINDS
from core.sky_lattice import sky_lattice2
from core.steady_clock import PACES
from widgets.spotify_visualizer.extruded_bubble_drift import COURSE_AXIS, carried
from widgets.spotify_visualizer.extruded_bubble_geometry import stream_basis

#: The most lumps under way at once (half of them stand out of the picture).
LUMPS = 72
#: How far up its way a body sets out at most where Drift goes steadily one way (units).
EASES = 9.0


def _chances(lumps, life, salt):
    """``chances`` of these lumps."""
    return sky_lattice2(lumps[..., None], life[..., None], salt + np.arange(4))


@lru_cache(maxsize=2)
def _lumps_of(along: tuple):
    """What of the lumps never changes while the stream goes this way."""
    n, along = np.arange(LUMPS), np.asarray(along) / math.hypot(*along)
    side = np.asarray(stream_basis(along)[0])
    own, kind = (_chances(n, np.zeros(LUMPS, int), salt) for salt in (821, 861))
    dealt = np.array([int(f"{(5 * k + 3) & 0xFFFFFFFF:032b}"[::-1], 2) >> 8 for k in range(LUMPS)])
    large = ((dealt + 0.5) / 16777216.0) ** 3.6
    whole = 2.0 * float(np.abs(along) @ np.asarray(WORLD_HALF))
    pace = np.floor((1.0 - 0.30 * np.sqrt(large)) * (0.92 + 0.16 * own[:, 0]) / whole * PACES + 0.5) / PACES       # as the clock keeps it
    lane = (np.array([0.8566749, 0.7338919, 0.6287067]) * n[:, None] + 0.37) % 1.0
    return along, side, np.cross(along, side), whole, pace, 7.5385973 * n + 0.06 * own[:, 1], lane, large, 0.55 - 0.27 * large, math.tau * kind, (1.0 - 0.30 * np.sqrt(large)) * (0.92 + 0.16 * own[:, 0])


class LumpsUnderWay:
    """Where the lumps are when the stream has come so far, and how large: ``lumpUnderWay`` and ``lumpPath`` on the CPU, for the
    loud handle of Ice Chunks. The bubbles keep clear of the lumps when they set out. ``all_of_them``: those this handle never
    shows too (else they are left out). Where one crosses the water is reckoned once each time it sets out."""

    def __init__(self, direction, loud: float, all_of_them: bool = False) -> None:
        self.asked = (tuple(direction), loud)
        self._along, self._side, self._deep, self._whole, *each = _lumps_of(tuple(map(float, direction)))
        share, large = (np.arange(LUMPS) + 0.5) / LUMPS, each[3]
        many = (0.12 + 1.98 * large) * _eased(share - 0.10, share + 0.02, 1.02 * float(loud))
        self._which = np.arange(LUMPS) if all_of_them else np.flatnonzero(many)
        self._pace, self._begun, self._lane, _large, self._sway, self._kind, self._own = (v[self._which] for v in each)
        self._many, self.most = many[self._which], (0.030 + 0.115 * large)[self._which]   # the most of its distance each is ever seen wide
        self._axes, self._life = np.stack([self._side, self._deep, self._along]), np.empty((0, 0), np.int64)

    def _cross(self, new) -> None:
        """The lumps that have set out anew: where they cross, and where on their way they are gone."""
        _way, which = np.nonzero(new)
        where = _chances(self._which[which], self._life[new], 831)
        at = ((self._lane[which] + 0.16 * (where[..., :3] - 0.5)) % 1.0 * 2.0 - 1.0) * WORLD_HALF
        u, v = at @ self._side, at @ self._deep
        out = np.sqrt(u * u + v * v + MIDDLE * MIDDLE)
        turn = (np.arctan2(v, u) / math.tau + WINDS * out) * WAYS
        lie = np.floor(turn)
        angle = ((lie + 0.5 * (turn - lie) + 0.5) / WAYS - WINDS * out) * math.tau
        self._across[new], self._down[new], self._gone[new] = out * np.cos(angle), out * np.sin(angle), 0.62 + 0.35 * where[..., 3]

    def _drifted(self, course, travel, s):
        """Where they cross now that Drift has carried them (``lumpPath``): from the course as it is, also for a time to come."""
        pace = self._pace * self._whole
        born = travel - s / pace
        own, across, down = self._own, self._across, self._down
        if course.steady():
            goes = (course.at(born + 0.75, slice(6, 15)) - course.at(born - 2.25, slice(6, 15))) * (own * 0.5 * self._whole / pace / 3.0)[..., None]
            out = np.maximum(np.hypot(across, down), COURSE_AXIS)
            nearer, hold = out / (out + np.maximum(goes[..., 8], 0.0)), np.minimum(1.0, EASES / np.maximum(np.hypot(goes[..., 0], goes[..., 1]), 1e-6))
            across, down = across * nearer - goes[..., 0] * hold, down * nearer - goes[..., 1] * hold
        aside, inward = carried(course.at(travel) - course.at(born), self._kind[:, 3], across, down)
        return across + own * aside, down + own * inward

    def at(self, travel, course=None):
        """Places (each way, each lump, 3) and half widths (0: none) at one or more ways the stream has come (units). Those close
        under the surface are there too, where the shader has none. ``course``: what Drift has done (``DriftCourse``)."""
        way = (np.asarray(travel, float).reshape(-1, 1) * self._pace + self._begun) % 1024.0
        life = way.astype(np.int64)
        on = way - life
        if self._life.shape != life.shape:
            self._life = np.full(life.shape, -1)
            self._across, self._down, self._gone = np.zeros((3, *life.shape))
        new = life != self._life
        if new.any():
            self._life = life
            self._cross(new)
        s = on * self._whole
        across, down = (self._across, self._down) if course is None else self._drifted(course, np.asarray(travel, float).reshape(-1, 1), s)
        aside = across + self._sway * np.sin(0.43 * s + self._kind[:, 1])
        inward = down + 0.7 * self._sway * np.sin(0.31 * s + self._kind[:, 2])
        places = np.stack([aside, inward, s - 0.5 * self._whole], -1) @ self._axes + WORLD_CENTER
        return places, self._many * _eased(0.0, 0.05, on) * np.sqrt(np.maximum(1.0 - _eased(0.35 * self._gone, self._gone, on), 0.0))


def _eased(low, high, x):
    """``smoothstep`` of arrays."""
    t = np.minimum(np.maximum((x - low) / (high - low), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


__all__ = ["EASES", "LUMPS", "LumpsUnderWay"]
