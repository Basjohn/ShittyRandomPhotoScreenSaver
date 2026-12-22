"""Abyssal Lanterns' clock (N4.m): what the music gives the lantern chains, as a few numbers a frame.

The chains themselves are the GPU's (``rendering.gl_programs.extruded_bubble_lanterns``: every link's place is a function
of its colony and of ``swim``). Here is only what has to be remembered from one step to the next: how far they have swum,
how loud each part of the sound is held, and the last hits of each part, by their age. A hit is never a brightness here:
its age is what lets it be seen running down a chain, and any frame rate gives the same age.

The voice and the drums move different things: the voice's loudness is held as a glow and, slower, as a sway of the curves; a
kick or a snare is a hit, and runs. Three parts, each heard by its own colonies: the voice's (every hit), the bass's (the
kick) and the highs' (the snare). Nothing here touches Qt or GL, and
nothing of the bubbles' own reaction is read or changed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

PARTS = ("voice", "bass", "highs")
#: The hits kept for each part, and the least time between two alike (s): one has run its strand before the next sets out,
#: and together they are longer than a hit lives (``HIT_LIFE``).
HITS = 8
HIT_APART = 0.42
HIT_LIFE = 1.3
#: Units of water a second at Drift Speed 1.
SWIM_PACE = 0.55
#: A frame's numbers: how far swum, how loud each part and the phrase are, how far the voice sways the curves, then each part's hit ages and strengths.
NUMBERS = 6 + 2 * len(PARTS) * HITS
_HEARS = {"kick": (0, 1), "snare": (0, 2)}
_GONE = 99.0                                             # an age past every hit's life


@dataclass(frozen=True, slots=True)
class LanternControls:
    """What the Settings decide of the clock."""

    speed: float = 1.0
    idle: float = 0.5                                    # how much of its pace a chain keeps while nothing plays


def heard(bands: tuple[float, float, float]) -> tuple[float, float, float]:
    """How loud each part is, from the body feed (bass, mid, high). A voice lives between the mids and the highs, so its
    colony hears both; the curve opens the quiet half and never reaches a ceiling."""
    bass, mid, high = (max(0.0, float(v)) for v in bands)
    voice = 0.70 * mid + 0.45 * high
    return tuple(1.0 - math.exp(-1.9 * v ** 1.25) for v in (voice, bass, high))


class LanternClock:
    """The chains' memory. ``advance`` is exact in ``dt``: the same music gives the same numbers at any frame rate."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._swim = 0.0
        self._levels = [0.0, 0.0, 0.0]
        self._phrase = 0.0
        self._sway = 0.0
        self._live = 0.0
        self._hits: list[list[list[float]]] = [[], [], []]              # each part's [age, strength], newest first

    def advance(self, dt: float, controls: LanternControls, live: bool, bands: tuple[float, float, float],
                onsets: tuple[tuple[str, float], ...] = ()) -> tuple[float, ...]:
        dt = float(dt)
        if not math.isfinite(dt) or dt < 0.0 or not all(math.isfinite(float(v)) for v in bands):
            raise ValueError("Abyssal Lanterns' step and its bands are finite, and time never goes back")
        wanted = heard(bands) if live else (0.0, 0.0, 0.0)
        voice = self._levels[0]
        for part, target in enumerate(wanted):
            held = self._levels[part]
            # It rises within a syllable and lets go over the end of the word; the bass and the highs a little faster.
            pace = (0.10 if part == 0 else 0.07) if target > held else (0.65 if part == 0 else 0.45)
            self._levels[part] = target + (held - target) * math.exp(-dt / pace)
        # A curve has weight: it swings after the voice, never with a jerk.
        voice = 0.5 * (voice + self._levels[0])
        self._sway = voice + (self._sway - voice) * math.exp(-dt / 0.40)
        phrase = 0.5 * wanted[0] + 0.3 * wanted[1] + 0.2 * wanted[2]
        before, before_live = self._phrase, self._live
        self._phrase = phrase + (self._phrase - phrase) * math.exp(-dt / 1.8)
        self._live = float(live) + (self._live - float(live)) * math.exp(-dt / 0.8)
        # The pace moves between its two ends over the step: their middle is as near as a step can be.
        playing, running = 0.5 * (before_live + self._live), 0.5 * (before + self._phrase)
        rest = 0.6 * max(0.0, min(1.0, float(controls.idle)))
        self._swim += dt * SWIM_PACE * max(0.0, float(controls.speed)) * (rest + (0.75 + 0.5 * running - rest) * playing)
        for hits in self._hits:
            for hit in hits:
                hit[0] += dt
            while hits and hits[-1][0] > HIT_LIFE:
                hits.pop()
        for kind, weight in onsets if live else ():
            if kind not in _HEARS or not weight > 0.0:
                continue
            strength = 1.0 - math.exp(-1.9 * float(weight) ** 1.5)
            for hits in (self._hits[part] for part in _HEARS[kind]):
                # One hit at a time: a roll is a glow, not a strobe. But the accent after a ghost note is always seen.
                if hits and hits[0][0] < HIT_APART and strength < 1.5 * hits[0][1]:
                    continue
                if len(hits) < HITS:                                    # full: none still running is dropped for it
                    hits.insert(0, [0.0, strength])
        return self.numbers()

    def numbers(self) -> tuple[float, ...]:
        ages, strengths = [], []
        for hits in self._hits:
            row = hits + [[_GONE, 0.0]] * (HITS - len(hits))
            ages += [hit[0] for hit in row]
            strengths += [hit[1] for hit in row]
        return (self._swim, *self._levels, self._phrase, self._sway, *ages, *strengths)


__all__ = ["HITS", "HIT_APART", "HIT_LIFE", "LanternClock", "LanternControls", "NUMBERS", "PARTS", "SWIM_PACE", "heard"]
