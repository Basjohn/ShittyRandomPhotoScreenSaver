"""The ice's clock (N6.8): what the music gives Extruded Bubble's ice, as a few numbers a frame.

The ice itself is the GPU's. Here is only what has to be remembered from one step to the next. **Frost** creeps over the
glass while a passage is loud and draws back in quiet: it gains ground in small surges, one with each hit, and rests between
them, so the music is read from how it grows and never from a light that jumps. The highs wake the grains that sparkle in it.

Three things last as long as a bubble does (``IceClock.shells``): **its place on its way**, by which the side turned from the
light is settled once, so that no bubble drags its frost round itself as it passes the light; **how far it has frozen since it
set out**, by the way it has come; and **how far each join has frozen** since two shells met.

The drifting lumps **turn**, for as long as is summed here, so a change of Chunk Rotation never makes one jump.

Nothing here touches Qt or GL, and nothing of the bubbles' own reaction is read or changed.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from core.extruded_shelf import on_shelf

#: A frame's numbers: how frozen the passage wants the glass (0 quiet .. 1 loud), how loud the highs are held, how far the
#: sparkle has run, how far the ice has come into sight since it came on, how many steps of making it are due, and how long
#: the lumps have turned (s, at Chunk Rotation 1).
NUMBERS = 6
#: The frost's rime, plates and light, and the ice sheet's map, are made once on the GPU, a part a step, so that no frame does
#: it all (``rendering.gl_programs.extruded_bubble_frost.FROST_WORK``, ``extruded_bubble_ice_sheet``); the steps a second; how
#: long the ice then comes into sight (s).
FROST_STEPS, STEPS_A_SECOND, COMES = 42, 60.0, 1.2
#: How long frost takes to cover most of the way a passage opens to it, between hits, and to draw back, at Freeze Speed 1 (s).
CREEPS, DRAWS_BACK = 5.5, 7.0
#: What a hit of full weight adds to that pace, and how long its surge lasts (s).
SURGE, SURGE_LASTS = 5.0, 0.22
#: How long a join takes to freeze between hits, at Freeze Speed 1 (s), and how much of a hit's push it gets.
JOINS, JOIN_SURGE = 2.4, 0.25
#: How much of the way before it a bubble takes to freeze over, at Freeze Speed 1; and the least way that is counted for (units).
GROWS_OVER, LEAST_WAY = 0.6, 4.0
#: The joins a formation of three may have, by its members' places in it.
PAIRS = ((0, 1), (0, 2), (1, 2))
#: How fast the highs are taken and let go (s), and how fast the sparkle runs at rest and while they are loud (turns a second).
HIGHS_UP, HIGHS_DOWN = 0.05, 0.40
RUNS = (0.10, 0.55)

#: The order of the ice scene (``own_way``): how many ways the water round the stream's axis is parted into for the bubbles and
#: as many between them for the lumps; how far they wind outward (turns a unit); and how much of the middle is left to the one
#: bubble that leads.
WAYS, WINDS, MIDDLE = 4, 0.032, 4.4


def own_way(across: float, deep: float, lumps: bool) -> tuple[float, float]:
    """Where a bubble (or a lump) crosses the stream, moved from a place drawn anywhere to the ways its kind has: lumps and
    bubbles go beside each other and never into each other, and the middle is left free. Even places stay even. The lumps'
    shader has the same (``OWN_WAY_GLSL`` in ``extruded_bubble_ice_lumps``)."""
    out = math.sqrt(across * across + deep * deep + MIDDLE * MIDDLE)
    turn = (math.atan2(deep, across) / math.tau + WINDS * out) * WAYS
    way = math.floor(turn)
    angle = ((way + 0.5 * (turn - way) + (0.5 if lumps else 0.0)) / WAYS - WINDS * out) * math.tau
    return out * math.cos(angle), out * math.sin(angle)


def ice_parts(parameters) -> tuple[str, ...]:
    """The parts of the ice this scene draws ("frost", "sheet", "lumps", "dust"): one at 0 is not in the program at all."""
    if not bool(parameters["extruded_bubble_ice"]):
        return ()
    # Ice lies on a surface in sight, and not on the sunlit shelf's, whose water is its own.
    water = parameters["extruded_bubble_light_type"] == "Sunlit Surface" and not on_shelf(parameters)
    return (*(("frost",) if max(float(v) for v in parameters["extruded_bubble_frost"]) > 0.0 else ()),
            *(("sheet",) if float(parameters["extruded_bubble_ice_sheet"]) > 0.0 and water else ()),
            *(("lumps",) if max(float(v) for v in parameters["extruded_bubble_ice_chunks"]) > 0.0 else ()),
            *(("dust",) if float(parameters["extruded_bubble_ice_dust"]) > 0.0 else ()))


def ice_leads(parameters) -> bool:
    """Whether one bubble leads and the rest keep clear of it (the simulation's ``led``): where one can, and One Bubble Leads is on."""
    return bool(parameters["extruded_bubble_leader"]) and ice_ordered(parameters)


def ice_ordered(parameters) -> bool:
    """Whether the scene can have the ice scene's order: ice on or in the water, and bubbles all through it."""
    return bool({"sheet", "lumps"} & {*ice_parts(parameters)}) and str(parameters["extruded_bubble_emission_geometry"]) == "SCENE"


@dataclass(frozen=True, slots=True)
class IceControls:
    """What the Settings decide of the clock."""

    freeze_speed: float = 1.0
    rotation: float = 1.0        # how fast the lumps turn
    drawn: bool = True           # whether there is any ice: what has to be made for it is made when it comes on


class IceClock:
    """The ice's memory. ``advance`` is exact in ``dt``: the same music gives the same numbers at any frame rate."""

    def __init__(self) -> None:
        self.off()
        self.reset()

    def reset(self) -> None:
        """Another song: the frost starts over. What was made for it on the GPU stays."""
        self._frozen = self._highs = self._run = self._surge = self._gained = self._turned = 0.0
        self._ways: dict[float, tuple[float, float, float]] = {}
        self._grown: dict[float, tuple[float, float, float, float, float]] = {}     # where it was last, how far frozen, how much a unit
        self._speed = 1.0
        self._joins: dict[tuple[float, float], float] = {}

    def off(self) -> None:
        """The ice left the scene, and what was made for it with it."""
        self._made = 0.0

    def advance(self, dt: float, controls: IceControls, live: bool, passage: float, bands: tuple[float, float, float],
                onsets: tuple[tuple[str, float], ...] = ()) -> tuple[float, ...]:
        dt = float(dt)
        if not math.isfinite(dt) or dt < 0.0 or not all(math.isfinite(float(v)) for v in (passage, *bands)):
            raise ValueError("the ice's step and the music it hears are finite, and time never goes back")
        wanted = max(0.0, min(1.0, float(passage))) if live else 0.0
        speed = self._speed = max(0.0, float(controls.freeze_speed))
        # The hits so far, each fading: what they add over the step is their fade's own sum.
        surged = SURGE * self._surge * SURGE_LASTS * (1.0 - math.exp(-dt / SURGE_LASTS))
        self._surge *= math.exp(-dt / SURGE_LASTS)
        self._gained = speed * (dt + JOIN_SURGE * surged) / JOINS
        way = (dt + surged) / CREEPS if wanted > self._frozen else dt / DRAWS_BACK
        self._frozen = wanted + (self._frozen - wanted) * math.exp(-speed * way)
        high = 1.0 - math.exp(-1.9 * max(0.0, float(bands[2])) ** 1.25) if live else 0.0
        before = self._highs
        self._highs = high + (self._highs - high) * math.exp(-dt / (HIGHS_UP if high > self._highs else HIGHS_DOWN))
        self._run += dt * (RUNS[0] + (RUNS[1] - RUNS[0]) * 0.5 * (before + self._highs))
        self._turned += dt * max(0.0, float(controls.rotation))
        self._made = self._made + dt if controls.drawn else 0.0
        for _kind, weight in onsets if live else ():
            if weight > 0.0:
                self._surge = min(1.0, self._surge + (1.0 - math.exp(-1.9 * float(weight) ** 1.5)))
        return self.numbers()

    def shells(self, bubbles: tuple[float, ...], clusters: tuple[float, ...],
               stream: tuple[float, float, float],
               track: Callable[[tuple[float, ...], tuple[float, ...]], float] | None = None) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """After a step's ``advance``: each bubble's place on its way (where it passes the middle of the water, from the step
        it was first seen in) and how far it has frozen since it set out (0 to 1), four numbers a bubble; and how far its joins
        have frozen, 0 to 1, three numbers a formation (``PAIRS``). Two that were born joined have grown so; ``bubbles`` and
        ``clusters`` are the simulation's records. ``track``: how far the water goes on from a place in a direction; without it
        every bubble is frozen through."""
        ways, new, out, grown_ = self._ways, set(), [], self._grown
        for i in range(0, len(bubbles), 8):
            who = bubbles[i + 6]
            way = ways.get(who)
            if way is None:
                along = sum(bubbles[i + k] * stream[k] for k in range(3))
                way = ways[who] = tuple(bubbles[i + k] - along * stream[k] for k in range(3))
                new.add(who)
            out += way
            out.append(1.0 if track is None else self._freezes(grown_, who, tuple(bubbles[i:i + 3]), bubbles[i + 4], stream, track))
        if len(ways) > len(bubbles) // 4 + 64:                   # the greater part of them have left
            here = set(bubbles[6::8])
            self._ways = {who: way for who, way in ways.items() if who in here}
            self._grown = {who: grown for who, grown in grown_.items() if who in here}
        held, joins, grown = self._joins, {}, []
        for i in range(0, len(clusters), 4):
            slots = [8 * int(slot) for slot in clusters[i + 1:i + 1 + int(clusters[i])]]
            for one, two in PAIRS:
                far = 0.0
                if two < len(slots):
                    a, b = slots[one], slots[two]
                    key = (min(bubbles[a + 6], bubbles[b + 6]), max(bubbles[a + 6], bubbles[b + 6]))
                    if key in held:
                        far = joins[key] = min(1.0, held[key] + self._gained)
                    elif key[0] in new or key[1] in new:
                        far = joins[key] = 1.0
                    elif math.dist(bubbles[a:a + 3], bubbles[b:b + 3]) < bubbles[a + 3] + bubbles[b + 3]:
                        joins[key] = 0.0
                grown.append(far)
        self._joins = joins
        return tuple(out), tuple(grown)

    def _freezes(self, held: dict, who: float, place: tuple[float, ...], seen: float, stream, track) -> float:
        """How far a bubble has frozen: by the way it has come down the stream since it set out, so that it is whole well before
        its way ends, however fast it goes. It never thaws by this. One that was there from the first (whole at first sight,
        where one that sets out comes into sight) is as old as its place."""
        before = held.get(who)
        if before is None:
            left = track(place, stream)
            come = track(place, tuple(-v for v in stream)) if seen >= 1.0 else 0.0
            each = 1.0 / (GROWS_OVER * max(left + come, LEAST_WAY))
            far = min(1.0, self._speed * come * each)
        else:
            moved = sum((now - then) * way for now, then, way in zip(place, before, stream))
            far, each = before[3], before[4]
            if moved > 0.0:
                far = min(1.0, far + self._speed * moved * each)
        held[who] = (*place, far, each)
        return far

    def numbers(self) -> tuple[float, ...]:
        steps = min(math.floor(self._made * STEPS_A_SECOND + 1e-6), FROST_STEPS)
        part = max(0.0, min(1.0, (self._made - FROST_STEPS / STEPS_A_SECOND) / COMES))
        return (self._frozen, self._highs, self._run, part * part * (3.0 - 2.0 * part), float(steps), self._turned)


__all__ = ["COMES", "CREEPS", "DRAWS_BACK", "FROST_STEPS", "GROWS_OVER", "IceClock", "IceControls", "JOINS", "NUMBERS", "PAIRS", "STEPS_A_SECOND",
           "ice_leads", "ice_ordered", "ice_parts"]
