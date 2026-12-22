"""What the music says to Neon Lake's Water Swell (``rendering.gl_programs.neon_swell`` draws it): a sea, a chop, rings.

- The sea is the passage: how loud it is, eased over a beat or two. Calm in a quiet one, high in a loud one.
- The chop is the voice, followed closely: a held note, a pause and a new phrase are each seen in the Moon's path.
- A ring is a hit, as strong as its own part of the music jumps in it (``hit_strength``).

Each has its own look, so the three can be told apart at once. All of it on fixed scales
(``Docs/Guides/Visualizer_Reactivity_Authoring.md`` 2B), nothing compared with what the song did before. The passage's
own intensity is full through a long loud chorus; the sea reads the loudness itself and eases toward its height without
reaching it, so the loudest chorus still stands above a loud one. Pure numbers: no Qt, no drawing.
"""
from __future__ import annotations

import math

from core.constants.neon_lake_world import NOMINAL_HALF_WIDTH
from rendering.gl_programs.neon_celestial import basin_body_position, celestial_placement
from rendering.gl_programs.neon_swell import SWELL_RING_APART, SWELL_RING_LIFE, SWELL_RINGS
from widgets.spotify_visualizer.concrete_rain_frame_runtime import HIT_SCALE, HIT_SPAN, follow, hit_strength, unit
from widgets.spotify_visualizer.render_state import WaterSwell
from widgets.spotify_visualizer.transient_bus import audible

#: Seconds in which the sea gets up and lies down (``PassageIntensity``'s), and the chop.
SEA_FOLLOW = (0.5, 1.2)
CHOP_FOLLOW = (0.05, 0.20)
#: The loudness at which half the sea stands, and how much louder makes it 73 %, 88 %, 95 % ... Over ten recorded songs a
#: passage lies at 5.3 (a quiet start), 8.4 (the middle of them all) and 12.7 (the loudest chorus): 6, 45 and 97 % of the sea.
SEA_LOUDNESS = (8.6, 1.2)
#: Where a kick's rings begin and a snare's: so far to either side of the Sun's or Moon's path, so far up the lake. They
#: run through its light, which bends in them; a kick's begin nearest it and nearest the eye.
RING_PLACES = {"kick": (0.24, 0.65, 1.15), "snare": (0.45, 0.90, 1.60)}
MOVING = 0.002


def sea_level(loudness: float) -> float:
    """How much of the sea a passage of ``loudness`` raises: 0 in silence, ever nearer 1, never there."""
    half, louder = SEA_LOUDNESS
    still = 1.0 / (1.0 + math.exp(half / louder))
    return (1.0 / (1.0 + math.exp((half - max(0.0, float(loudness))) / louder)) - still) / (1.0 - still)


def light_path(parameters) -> float:
    """How far to the side the Sun's or Moon's path on the water runs with each step up the lake (0: none is up, or it
    moves on its own)."""
    if not parameters["shockwave_grid_sun_enabled"] or parameters["shockwave_grid_sun_orbit_enabled"]:
        return 0.0
    place = basin_body_position(*(parameters[f"shockwave_grid_sun_{axis}"] for axis in "xyz"), NOMINAL_HALF_WIDTH, 0.0, False, 0.0)
    (x, _y, z), _size = celestial_placement(place, 1.0, (0.0, 0.0, 0.0))
    return max(-0.8, min(0.8, x / -z)) if z < 0.0 else 0.0


def ring_place(number: int, kind: str, path: float) -> tuple[float, float]:
    """Where the ``number``-th ring begins: spread evenly about the light's ``path``, never two in a row at one spot."""
    side, near, far = RING_PLACES[kind]
    across, away = (0.5 + number * 0.7548777) % 1.0, (0.5 + number * 0.5698403) % 1.0
    up = near + (far - near) * away
    return path * up + side * (2.0 * across - 1.0), -up


class WaterSwellState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._last_ts: float | None = None
        self._loudness = self._chop = 0.0
        self._serial = self._hits = 0
        self._parts: tuple[tuple[float, float, float, float], ...] = ()       # when; bass, mid, high
        self._rings: list[tuple[float, float, float, float]] = []             # when, x, z, strength; newest first

    def rebase_clock(self) -> None:
        """Display power resumed after a park: the next step integrates no parked gap."""
        self._last_ts = None

    def advance(self, *, now_ts: float, playing: bool, intensity: float, loudness: float, voice: float,
                bands: tuple[float, float, float], onsets, path: float = 0.0) -> WaterSwell:
        """One step on the capture clock: ``loudness`` and ``intensity`` are the bus's, ``voice`` is
        ``music_drive_target``'s, ``bands`` the fixed-scale bass, middle and top, ``onsets`` the new ones, oldest first;
        ``path`` is ``light_path``'s."""
        now = float(now_ts)
        if not math.isfinite(now):
            raise ValueError("Water Swell's capture time must be finite")
        if self._last_ts is not None and now < self._last_ts:                 # the clock went back: a new activation
            self.reset()
        dt = 0.0 if self._last_ts is None else now - self._last_ts
        self._last_ts = now
        self._loudness = follow(self._loudness, max(0.0, float(loudness)) if playing else 0.0, SEA_FOLLOW, dt)
        self._chop = follow(self._chop, unit(voice) if playing else 0.0, CHOP_FOLLOW, dt)
        sea = sea_level(self._loudness)
        bass, mid, high = (unit(v) if playing else 0.0 for v in bands)
        # The step before always counts: after one longer than the span a hit would have nothing to stand above.
        recent = tuple(one for one in self._parts if 0.0 <= now - one[0] <= HIT_SPAN) or self._parts[-1:]
        self._parts = (*recent, (now, bass, mid, high))
        for onset in onsets:
            if onset.serial > self._serial:
                self._serial = onset.serial
                if playing:
                    self._hit(onset, now, float(intensity), float(path))
        self._rings = [ring for ring in self._rings if now - ring[0] < SWELL_RING_LIFE][:SWELL_RINGS]
        rings = tuple((x, z, now - when, strength) for when, x, z, strength in self._rings)
        return WaterSwell(sea, self._chop, rings, bool(rings) or sea > MOVING or self._chop > MOVING)

    def _hit(self, onset, now: float, intensity: float, path: float) -> None:
        if onset.kind not in HIT_SCALE:
            return
        latest = self._parts[-1]
        jumps = [latest[part] - min(one[part] for one in self._parts) for part in (1, 2, 3)]
        strength = hit_strength(onset.kind, (jumps[0] if onset.kind == "kick" else max(jumps[1:]))
                                * audible(float(onset.loudness)), intensity)
        if strength <= 0.0:
            return
        if self._rings and now - self._rings[0][0] < SWELL_RING_APART:        # one hit's two sounds, or a flam: one ring
            when, x, z, before = self._rings[0]
            self._rings[0] = (when, x, z, max(before, strength))
            return
        x, z = ring_place(self._hits, str(onset.kind), path)
        self._hits += 1
        self._rings.insert(0, (now, x, z, strength))


__all__ = ["WaterSwellState", "light_path", "ring_place", "sea_level"]
