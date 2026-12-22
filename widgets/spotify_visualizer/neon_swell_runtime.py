"""What the music says to Neon Lake's Water Swell (``rendering.gl_programs.neon_swell`` draws it): a sea, a chop, rings.

- The sea is the passage: calm in a quiet one, running in a loud one, and within it the voice lifts and lowers it.
- The chop is the voice itself, followed closely, so a held note, a pause and a new phrase are each seen on the water.
- A ring is a hit, as strong as its own part of the music jumps in it (``hit_strength``).

All of it on fixed scales (``Docs/Guides/Visualizer_Reactivity_Authoring.md`` 2B): the passage's intensity, the voice on
the music drive's scale, the body bands. Nothing is compared with what the song did before, and each is held under its
limit in the loudest passage, where the voice and the hits still have room. Pure numbers: no Qt, no drawing.
"""
from __future__ import annotations

import math

from rendering.gl_programs.neon_swell import SWELL_RING_APART, SWELL_RING_LIFE, SWELL_RINGS
from rendering.gl_programs.shockwave_grid_program import shockwave_origin
from widgets.spotify_visualizer.concrete_rain_frame_runtime import HIT_SCALE, HIT_SPAN, follow, hit_strength, unit
from widgets.spotify_visualizer.render_state import WaterSwell
from widgets.spotify_visualizer.transient_bus import audible

#: Seconds in which the sea gets up and lies down, and the chop.
SEA_FOLLOW = (0.55, 1.3)
CHOP_FOLLOW = (0.06, 0.24)
#: The sea a passage raises in silence of the voice, what the voice adds in it, and what a voice alone raises.
SEA_SHARES = (0.62, 0.30, 0.08)
#: The chop a voice raises in the quietest passage and in the loudest.
CHOP_SHARES = (0.25, 0.95)
#: The passage's intensity where the sea begins to get up and where all of it stands.
SEA_PASSAGE = (0.10, 0.90)
MOVING = 0.0005


def sea_level(intensity: float) -> float:
    """How much of the sea a passage of ``intensity`` raises, 0..1, easing out of the quiet and into the loudest."""
    low, high = SEA_PASSAGE
    t = unit((float(intensity) - low) / (high - low))
    return t * t * (3.0 - 2.0 * t)


class WaterSwellState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._last_ts: float | None = None
        self._sea = self._chop = 0.0
        self._serial = self._hits = 0
        self._parts: tuple[tuple[float, float, float, float], ...] = ()       # when; bass, mid, high
        self._rings: list[tuple[float, float, float, float]] = []             # when, x, z, strength; newest first

    def rebase_clock(self) -> None:
        """Display power resumed after a park: the next step integrates no parked gap."""
        self._last_ts = None

    def advance(self, *, now_ts: float, playing: bool, intensity: float, voice: float,
                bands: tuple[float, float, float], onsets) -> WaterSwell:
        """One step on the capture clock: ``voice`` is ``music_drive_target``'s, ``bands`` the fixed-scale bass, middle
        and top, ``onsets`` the bus's new ones, oldest first."""
        now = float(now_ts)
        if not math.isfinite(now):
            raise ValueError("Water Swell's capture time must be finite")
        if self._last_ts is not None and now < self._last_ts:                 # the clock went back: a new activation
            self.reset()
        dt = 0.0 if self._last_ts is None else now - self._last_ts
        self._last_ts = now
        voice = unit(voice) if playing else 0.0
        level = sea_level(intensity) if playing else 0.0
        passage, sung, alone = SEA_SHARES
        self._sea = follow(self._sea, level * (passage + sung * voice) + alone * voice, SEA_FOLLOW, dt)
        quiet, loud = CHOP_SHARES
        self._chop = follow(self._chop, voice * (quiet + (loud - quiet) * level), CHOP_FOLLOW, dt)
        bass, mid, high = (unit(v) if playing else 0.0 for v in bands)
        # The step before always counts: after one longer than the span a hit would have nothing to stand above.
        recent = tuple(one for one in self._parts if 0.0 <= now - one[0] <= HIT_SPAN) or self._parts[-1:]
        self._parts = (*recent, (now, bass, mid, high))
        for onset in onsets:
            if onset.serial > self._serial:
                self._serial = onset.serial
                if playing:
                    self._hit(onset, now, float(intensity))
        self._rings = [ring for ring in self._rings if now - ring[0] < SWELL_RING_LIFE][:SWELL_RINGS]
        rings = tuple((x, z, now - when, strength) for when, x, z, strength in self._rings)
        moving = bool(rings) or self._sea > MOVING or self._chop > MOVING or level > 0.0
        return WaterSwell(min(self._sea, 1.0), min(self._chop, 1.0), rings, moving)

    def _hit(self, onset, now: float, intensity: float) -> None:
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
        x, z = shockwave_origin(self._hits, str(onset.kind))
        self._hits += 1
        self._rings.insert(0, (now, x, z, strength))


__all__ = ["WaterSwellState", "sea_level"]
