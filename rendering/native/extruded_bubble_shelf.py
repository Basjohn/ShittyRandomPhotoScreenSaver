"""Extruded Bubble's sunlit shelf on the native core (N4.h, Canopy Cut): Ground's second choice. What the program, its
values and its variant take from the settings; the texts are ``rendering.gl_programs.extruded_bubble_shelf``'s.

``shelf_of`` is the one reader of its settings. It is None for every other scene, whose variant then has no name for it
and whose program holds none of its passes, targets or samplers; without Leaf Shadows the shelf itself has no map.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

#: The sun's depth map, and the taps the ledge takes of it: to find what stands in the light, to read its edge.
MAP_SIZE = (2048, 2048)
TAPS = (16, 16)
#: The widest a shadow's edge is looked for, in texels of the map.
WIDEST = 14.0
#: Shadow Softness, none to all of it: half the sun's width at a distance of one, so how fast an edge widens.
SUN_WIDTHS = (0.002, 0.032)
#: The bright water stands nearer the middle of the view than the sun that casts: turned this far round (degrees) and as
#: low as this share of its height. With the one sun of a real scene in the frame, every shadow runs at the eye; the
#: ledge's picture has the glare in one corner and the shadows across it.
GLARE_TURN, GLARE_HEIGHT = 27.0, 0.62
#: Caustic Size 1: how many of the net's cells one world unit holds.
CAUSTIC_CELLS = 0.55


@dataclass(frozen=True)
class ShelfLook:
    """``sun``: toward the sun that casts, ``glare``: toward the bright water it is seen through (world, unit);
    ``sun_width``: half its width at a distance of one; ``shade``: Leaf Shadows; ``cells``: the caustics' cells a unit."""

    sun: tuple[float, float, float]
    glare: tuple[float, float, float]
    sun_width: float
    shade: float
    stone: tuple[float, float, float]
    caustics: float
    cells: float

    @property
    def shadow(self) -> str:
        """The shadow its packs are built with (``extruded_bubble_shelf.SHADOWS``)."""
        return "map" if self.shade > 0.0 else "none"


def _toward(around: float, height: float) -> tuple[float, float, float]:
    """The direction at an angle round the scene (0 straight ahead of the home view, right of it positive) and a height."""
    return (math.sin(around) * math.cos(height), math.sin(height), -math.cos(around) * math.cos(height))


def shelf_of(parameters: Mapping[str, Any]) -> ShelfLook | None:
    from rendering.quick.visualizer.implementation_values import parameter

    def own(name: str) -> Any:
        return parameter(parameters, f"extruded_bubble_{name}")

    if not own("kelp") or own("kelp_ground") != "Shelf" or own("light_type") != "Sunlit Surface":
        return None
    from core.settings.visualizer_paths import admit_path, direction_of

    x, _y, z = direction_of(admit_path(own("light_direction"), [0.0, 55.0], "light"))
    around = math.atan2(-x, z) if math.hypot(x, z) > 1e-4 else 0.0
    height = math.radians(float(own("shelf_sun_height")))
    glare = around - math.copysign(min(math.radians(GLARE_TURN), abs(around)), around)
    stone = tuple(max(0.0, min(255.0, float(c))) / 255.0 for c in list(own("shelf_stone"))[:3])
    softness = max(0.0, min(1.0, float(own("shelf_shadow_softness"))))
    return ShelfLook(sun=_toward(around, height), glare=_toward(glare, GLARE_HEIGHT * height),
                     sun_width=SUN_WIDTHS[0] + (SUN_WIDTHS[1] - SUN_WIDTHS[0]) * softness,
                     shade=max(0.0, min(1.0, float(own("shelf_shadow")))), stone=stone,
                     caustics=float(own("shelf_caustics")), cells=CAUSTIC_CELLS / max(float(own("shelf_caustic_size")), 0.1))


def shelf_knobs(knobs: dict, parameters: Mapping[str, Any]) -> dict:
    """The scene's far sun moved to the ledge's: the water, its rays and the glass are lit from where it is seen."""
    look = shelf_of(parameters)
    if look is None:
        return knobs
    return {**knobs, "sun": look.glare, "sun_below": look.glare, "spec_dir": look.glare}


def shelf_density(parameters: Mapping[str, Any]) -> float:
    """Kelp Density as the plants' records take it: on the shelf all of it is the one stand (``SHELF_STEMS``)."""
    from rendering.gl_programs.extruded_bubble_habitat import STEMS
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_STEMS
    from rendering.quick.visualizer.implementation_values import parameter

    return max(0.0, min(1.0, float(parameter(parameters, "extruded_bubble_kelp_density")))) * SHELF_STEMS / STEMS


def shelf_counts(parameters: Mapping[str, Any]) -> dict[str, int]:
    """The plants and blades drawn, whole stands at a time (the lens blurs none of them)."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_LEAVES

    stems = math.ceil(round(shelf_density(parameters) * kelp.STEMS / kelp.STAND, 6)) * kelp.STAND
    return {"kelp_stems": stems, "kelp_leaves": stems * SHELF_LEAVES}


def shelf_fit(sun, height: float, leaf: float):
    """The sun's view of the stand, cut to the ledge its shadow lands on. Everything in it is a setting's, nothing the
    music's or the camera's, so the map stands still."""
    from rendering.gl_programs.extruded_bubble_shelf import (
        BLADE_LONGEST, SHELF_HEIGHT, SHELF_HIGH, SHELF_LOW, STALK_TALLEST, STAND_PLACE, STAND_REACH)
    from rendering.native.light_fit import box_corners, fit_light

    # A stalk leans by a third of its height, more down the current (toward +x); its blade trails from its tip.
    away = STAND_REACH + 0.34 * STALK_TALLEST * height + BLADE_LONGEST * leaf
    x, z = STAND_PLACE
    casters = box_corners((x - 0.6 * away, SHELF_HEIGHT - 2.5, z - 0.8 * away),
                          (x + away, min(SHELF_HEIGHT + STALK_TALLEST * height + BLADE_LONGEST * leaf, 9.0), z + 0.8 * away))
    receivers = box_corners((SHELF_LOW[0], SHELF_HEIGHT - 1.5, SHELF_LOW[1]), (SHELF_HIGH[0], SHELF_HEIGHT + 1.6, SHELF_HIGH[1]))
    return fit_light(tuple(-c for c in sun), casters, MAP_SIZE, receivers=receivers)


def shelf_values(parameters: Mapping[str, Any]) -> dict[str, Any]:
    """The shelf's members and counts by the names its texts and passes give them; nothing without it."""
    look = shelf_of(parameters)
    if look is None:
        return {}
    from rendering.native.extruded_bubble_values import _kelp

    fit = shelf_fit(look.sun, float(_kelp(parameters, "_height")), float(_kelp(parameters, "_leaf_size")))
    # The draws share one block, so its members are filled whichever shadow they were built with.
    return {"shelf_sun": (*look.sun, look.sun_width), "shelf_stone": look.stone,
            "shelf_look": (look.shade, look.caustics, look.cells), "shelf_light": fit.place,
            "shelf_map": (fit.reach / (fit.texel * MAP_SIZE[0]), WIDEST / MAP_SIZE[0], float(TAPS[0]), float(TAPS[1]))}


def cast_passes(pack, shadow: str) -> list:
    """The stalks and blades into the map: no colour, the depth alone."""
    if shadow != "map":
        return []
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP, blade_vertices
    from rendering.native.mode import ModePass, PassGeometry

    return [ModePass(f"shelf_cast_{name}", pack("eb_shelf_cast.frag"), "replace", target=SHELF_MAP, depth_test="less_equal",
                     depth_write=True,
                     geometry=PassGeometry(pack(f"eb_shelf_cast_{name}.vert"), topology="triangle_strip", vertices=vertices,
                                           instances=instances, storage=(("EbKelpPlants", kelp.PLANTS),)))
            for name, vertices, instances in (("leaf", blade_vertices(), "kelp_leaves"),
                                              ("stem", kelp.stem_vertices(), "kelp_stems"))]


def map_samplers(shadow: str, draw: str) -> tuple:
    """What a draw reads the map with: the ledge compares it and looks for the blade in the light, the kelp compares."""
    if shadow != "map":
        return ()
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP
    from rendering.native.mode import PassSampler

    lit = PassSampler("uShelfLit", f"{SHELF_MAP}.depth", "linear", compare="less_equal")
    return (lit, PassSampler("uShelfStands", f"{SHELF_MAP}.depth", "nearest")) if draw == "rock" else (lit,)


def map_targets(shadow: str) -> list:
    if shadow != "map":
        return []
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP
    from rendering.native.mode import ModeTarget

    return [ModeTarget(SHELF_MAP, (), size=(1, 1), depth=True, allocation="exact")]


def map_sizes(parameters: Mapping[str, Any]) -> dict:
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP

    look = shelf_of(parameters)
    return {} if look is None or look.shadow != "map" else {SHELF_MAP: MAP_SIZE}


__all__ = ["ShelfLook", "cast_passes", "map_samplers", "map_sizes", "map_targets", "shelf_counts", "shelf_density", "shelf_fit",
           "shelf_knobs", "shelf_of", "shelf_values"]
