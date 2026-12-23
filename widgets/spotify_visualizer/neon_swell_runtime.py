"""What the music says to Neon Lake's Water Swell (``rendering.gl_programs.neon_swell`` draws it): a sea, a chop, rings.

- The sea is the passage: how loud it is, eased over a beat or two. Calm in a quiet one, high in a loud one.
- The chop is the voice: a held note, a pause and a new phrase are each seen in the Moon's path. It comes at once and goes
  slowly, so the path's light breathes with a phrase and does not jump with its syllables.
- A ring is a hit: as high as its own part of the music jumps in it (``hit_strength``), its front steep for a snare's
  crack and soft for a kick's thump, the steeper the more sudden the jump.

While nothing plays the lake lies nearly flat and runs on at ``IDLE_PACE`` of its speed; a loud passage runs faster than a
quiet one (``PACE``), so where its waves stand is the song's own and no two passages meet the same ones. It begins at
another moment of its water each time (``LAKE_STARTS``), told by the capture clock's second, so a replay meets the same one.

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
CHOP_FOLLOW = (0.12, 0.42)
#: How steep a ring's front is at least, and how much steeper when all of the hit's jump comes within ``HIT_SUDDEN``
#: seconds (two steps of the analysis; one that takes the whole of ``HIT_SPAN`` gets nothing of it).
HIT_FRONTS = {"kick": (0.05, 0.25), "snare": (0.75, 0.25)}
HIT_SUDDEN = 0.0235
#: The loudness at which half the sea stands, and how much louder makes it 73 %, 88 %, 95 % ... Over ten recorded songs a
#: passage lies at 5.3 (a quiet start), 8.4 (the middle of them all) and 12.7 (the loudest chorus): 6, 45 and 97 % of the sea.
SEA_LOUDNESS = (8.6, 1.2)
#: A hit's second sound, a snare close on a kick, makes its ring as high as it asks within these seconds, quickly at first. At
#: once, the ring that had only begun to show stood there whole from one picture to the next.
RING_GROWS = 0.08
#: Where a kick's rings begin and a snare's: so far to either side of the Sun's or Moon's path, so far up the lake. They
#: run through its light, which bends in them; a kick's begin nearest it and nearest the eye.
RING_PLACES = {"kick": (0.24, 0.65, 1.15), "snare": (0.45, 0.90, 1.60)}
#: How fast the water runs while nothing plays, in a passage that raises no sea and in one that raises all of it, and the
#: seconds it takes to get there.
IDLE_PACE = 0.4
PACE = (0.8, 1.35)
PACE_FOLLOW = (0.5, 1.6)
#: The seconds of its own water the lake may begin at. From 0 on, two equally loud songs showed one and the same sea.
LAKE_STARTS = 90.0
#: A step longer than this (a stall, a park) moves no water.
LONGEST_STEP = 1.0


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
        self._begun = False
        self._loudness = self._chop = self._clock = 0.0
        self._pace = IDLE_PACE
        self._serial = self._hits = 0
        self._parts: tuple[tuple[float, float, float, float], ...] = ()       # when; bass, mid, high
        # when, x, z; strength and attack; what it had of both before its second sound, and when that came. Newest first.
        self._rings: list[tuple[float, float, float, tuple[float, float], tuple[float, float], float]] = []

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
        if not self._begun:
            self._begun, self._clock = True, LAKE_STARTS * (int(max(0.0, now)) * 0.6180339887 % 1.0)
        self._loudness = follow(self._loudness, max(0.0, float(loudness)) if playing else 0.0, SEA_FOLLOW, dt)
        self._chop = follow(self._chop, unit(voice) if playing else 0.0, CHOP_FOLLOW, dt)
        sea = sea_level(self._loudness)
        self._pace = follow(self._pace, PACE[0] + (PACE[1] - PACE[0]) * sea if playing else IDLE_PACE, PACE_FOLLOW, dt)
        self._clock += dt * self._pace if dt < LONGEST_STEP else 0.0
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
        rings = tuple((x, z, now - when, *self._grown(ring, now)) for ring in self._rings for when, x, z in (ring[:3],))
        return WaterSwell(sea, self._chop, rings, True, self._clock)

    @staticmethod
    def _grown(ring, now: float) -> tuple[float, float]:
        """The strength and attack a ring shows now."""
        *_place, asked, had, since = ring
        left = 1.0 - unit((now - since) / RING_GROWS)
        return tuple(to + (of - to) * left * left for to, of in zip(asked, had))

    def _hit(self, onset, now: float, intensity: float, path: float) -> None:
        if onset.kind not in HIT_SCALE:
            return
        latest = self._parts[-1]
        jumps = {part: latest[part] - min(one[part] for one in self._parts) for part in ((1,) if onset.kind == "kick" else (2, 3))}
        part = max(jumps, key=jumps.get)
        strength = hit_strength(onset.kind, jumps[part] * audible(float(onset.loudness)), intensity)
        if strength <= 0.0:
            return
        # The most of the jump that came at once. (Not the last moments' share: an onset is told a step or more late.)
        most = max((late[part] - early[part] for k, early in enumerate(self._parts) for late in self._parts[k + 1:]
                    if late[0] - early[0] <= HIT_SUDDEN), default=0.0)
        least, more = HIT_FRONTS[onset.kind]
        attack = least + more * unit((most / jumps[part] - HIT_SUDDEN / HIT_SPAN) / (1.0 - HIT_SUDDEN / HIT_SPAN))
        if self._rings and now - self._rings[0][0] < SWELL_RING_APART:        # one hit's two sounds, or a flam: one ring
            when, x, z, asked, *_grows = self._rings[0]
            if (strength, attack) > asked:
                self._rings[0] = (when, x, z, (strength, attack), self._grown(self._rings[0], now), now)
            return
        x, z = ring_place(self._hits, str(onset.kind), path)
        self._hits += 1
        self._rings.insert(0, (now, x, z, (strength, attack), (strength, attack), now))


__all__ = ["WaterSwellState", "light_path", "ring_place", "sea_level"]
