"""The ice's clock (N6.8): what the music gives Extruded Bubble's ice, as a few numbers a frame.

The ice itself is the GPU's. Here is only what has to be remembered from one step to the next. **Frost** creeps over the
glass while a passage is loud and draws back in quiet: it gains ground in small surges, one with each hit, and rests between
them, so the music is read from how it grows and never from a light that jumps. The highs wake the grains that sparkle in it.

Nothing here touches Qt or GL, and nothing of the bubbles' own reaction is read or changed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

#: A frame's numbers: how frozen the passage wants the glass (0 quiet .. 1 loud), how loud the highs are held, how far the
#: sparkle has run, how far the frost has come into sight since the ice came on, and how many steps of making it are due.
NUMBERS = 5
#: The frost's rime, plates and light are made once on the GPU, a part a step, so that no frame does it all
#: (``rendering.gl_programs.extruded_bubble_frost.FROST_WORK``); the steps a second; how long it then comes into sight (s).
FROST_STEPS, STEPS_A_SECOND, COMES = 42, 60.0, 1.2
#: How long frost takes to cover most of the way a passage opens to it, between hits, and to draw back, at Freeze Speed 1 (s).
CREEPS, DRAWS_BACK = 5.5, 7.0
#: What a hit of full weight adds to that pace, and how long its surge lasts (s).
SURGE, SURGE_LASTS = 5.0, 0.22
#: How fast the highs are taken and let go (s), and how fast the sparkle runs at rest and while they are loud (turns a second).
HIGHS_UP, HIGHS_DOWN = 0.05, 0.40
RUNS = (0.10, 0.55)


@dataclass(frozen=True, slots=True)
class IceControls:
    """What the Settings decide of the clock."""

    freeze_speed: float = 1.0
    frost: bool = True           # whether there is any: what has to be made for it is made when it comes on


class IceClock:
    """The ice's memory. ``advance`` is exact in ``dt``: the same music gives the same numbers at any frame rate."""

    def __init__(self) -> None:
        self.off()
        self.reset()

    def reset(self) -> None:
        """Another song: the frost starts over. What was made for it on the GPU stays."""
        self._frozen = self._highs = self._run = self._surge = 0.0

    def off(self) -> None:
        """The frost left the scene, and what was made for it with it."""
        self._made = 0.0

    def advance(self, dt: float, controls: IceControls, live: bool, passage: float, bands: tuple[float, float, float],
                onsets: tuple[tuple[str, float], ...] = ()) -> tuple[float, ...]:
        dt = float(dt)
        if not math.isfinite(dt) or dt < 0.0 or not all(math.isfinite(float(v)) for v in (passage, *bands)):
            raise ValueError("the ice's step and the music it hears are finite, and time never goes back")
        wanted = max(0.0, min(1.0, float(passage))) if live else 0.0
        speed = max(0.0, float(controls.freeze_speed))
        # The hits so far, each fading: what they add over the step is their fade's own sum.
        surged = SURGE * self._surge * SURGE_LASTS * (1.0 - math.exp(-dt / SURGE_LASTS))
        self._surge *= math.exp(-dt / SURGE_LASTS)
        way = (dt + surged) / CREEPS if wanted > self._frozen else dt / DRAWS_BACK
        self._frozen = wanted + (self._frozen - wanted) * math.exp(-speed * way)
        high = 1.0 - math.exp(-1.9 * max(0.0, float(bands[2])) ** 1.25) if live else 0.0
        before = self._highs
        self._highs = high + (self._highs - high) * math.exp(-dt / (HIGHS_UP if high > self._highs else HIGHS_DOWN))
        self._run += dt * (RUNS[0] + (RUNS[1] - RUNS[0]) * 0.5 * (before + self._highs))
        self._made = self._made + dt if controls.frost else 0.0
        for _kind, weight in onsets if live else ():
            if weight > 0.0:
                self._surge = min(1.0, self._surge + (1.0 - math.exp(-1.9 * float(weight) ** 1.5)))
        return self.numbers()

    def numbers(self) -> tuple[float, ...]:
        steps = min(math.floor(self._made * STEPS_A_SECOND + 1e-6), FROST_STEPS)
        part = max(0.0, min(1.0, (self._made - FROST_STEPS / STEPS_A_SECOND) / COMES))
        return (self._frozen, self._highs, self._run, part * part * (3.0 - 2.0 * part), float(steps))


__all__ = ["COMES", "CREEPS", "DRAWS_BACK", "FROST_STEPS", "IceClock", "IceControls", "NUMBERS", "STEPS_A_SECOND"]
