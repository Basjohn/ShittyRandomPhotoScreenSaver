"""Extruded Bubble's sunlit shelf on the native core (N4.h, Canopy Cut): what the program, its values and its variant take
from it. The texts are ``rendering.gl_programs.extruded_bubble_shelf``'s.

No setting asks for it yet: ``LOOK`` is None in the product, the variant then has no name for it, and the program holds
none of its passes, targets or samplers. A capture sets it, as it does ``extruded_bubble.LENS_SHIFT``.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ShelfLook:
    """``sun``: toward it, as it is seen from the water (world); ``sun_width``: half its width at a distance of one, so how
    fast a shadow's edge widens; ``shadow``: "map" or "none" (``extruded_bubble_shelf.SHADOWS``); ``strength``,
    ``ambient``: the sun's light on the rock and the water's own round it."""

    sun: tuple[float, float, float] = (-0.87, 0.36, -0.30)
    sun_width: float = 0.008
    shadow: str = "map"
    map_size: tuple[int, int] = (2048, 2048)
    stone: tuple[float, float, float] = (0.62, 0.56, 0.46)
    strength: float = 3.4
    ambient: float = 0.7
    caustics: float = 0.85
    caustic_size: float = 0.62
    water: float = 0.6                   # how much of the water before it the ledge is seen through
    taps: tuple[int, int] = (16, 16)      # to find what stands in the light, to read its edge


LOOK: ShelfLook | None = None
#: The widest a shadow's edge is looked for, in texels of the map.
WIDEST = 14.0


def shelf_of() -> ShelfLook | None:
    return LOOK


def _unit(v) -> tuple[float, ...]:
    length = math.sqrt(sum(float(c) * float(c) for c in v))
    return tuple(float(c) / length for c in v)


def shelf_knobs(knobs: dict) -> dict:
    """The scene's one far sun moved to the look's: water, rays, glass and rock are lit from the same place."""
    look = shelf_of()
    if look is None or knobs["mode"] != "surface":
        return knobs
    sun = _unit(look.sun)
    return {**knobs, "sun": sun, "sun_below": sun, "spec_dir": sun}


def shelf_fit(look: ShelfLook, height: float, leaf: float):
    """The sun's view of the stand, cut to the ledge its shadow lands on. Everything in it is a setting's, nothing the
    music's or the camera's, so the map stands still."""
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_HEIGHT, SHELF_HIGH, SHELF_LOW, STAND_PLACE, STAND_REACH
    from rendering.native.light_fit import box_corners, fit_light

    # A stalk (5 at most) leans by a third of its height, more down the current (toward +x); its blade (8.6 at most)
    # trails from its tip.
    away = STAND_REACH + 0.34 * 5.0 * height + 8.6 * leaf
    x, z = STAND_PLACE
    casters = box_corners((x - 0.5 * away, SHELF_HEIGHT - 1.5, z - 0.8 * away),
                          (x + away, min(SHELF_HEIGHT + 5.0 * height + 8.6 * leaf, 9.0), z + 0.8 * away))
    receivers = box_corners((SHELF_LOW[0], SHELF_HEIGHT - 1.5, SHELF_LOW[1]), (SHELF_HIGH[0], SHELF_HEIGHT + 1.2, SHELF_HIGH[1]))
    return fit_light(tuple(-c for c in _unit(look.sun)), casters, look.map_size, receivers=receivers)


def shelf_values(parameters: Mapping[str, Any]) -> dict[str, Any]:
    """The shelf's members and counts by the names its texts and passes give them; nothing without it."""
    look = shelf_of()
    if look is None:
        return {}
    from rendering.gl_programs.extruded_bubble_habitat import STEM_LEAVES
    from rendering.native.extruded_bubble_values import _kelp, kelp_counts

    out = {"shelf_sun": (*_unit(look.sun), float(look.sun_width)), "shelf_stone": tuple(look.stone),
           "shelf_water": float(look.water),
           "shelf_look": (look.strength, look.ambient, look.caustics, look.caustic_size)}
    fit = shelf_fit(look, float(_kelp(parameters, "_height")), float(_kelp(parameters, "_leaf_size")))
    wide = fit.texel * look.map_size[0]
    # The draws share one block, so its members are filled whichever shadow the rock was built with.
    out |= {"shelf_light": fit.place,
            "shelf_map": (fit.reach / wide, WIDEST / look.map_size[0], float(look.taps[0]), float(look.taps[1]))}
    if look.shadow == "map":
        out["shelf_cast_leaves"] = kelp_counts(parameters)["kelp_stems"] * STEM_LEAVES
    return out


def cast_passes(pack, shadow: str) -> list:
    """The stalks and leaves into the map: no colour, the depth alone."""
    if shadow != "map":
        return []
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP
    from rendering.native.mode import ModePass, PassGeometry

    return [ModePass(f"shelf_cast_{name}", pack("eb_shelf_cast.frag"), "replace", target=SHELF_MAP, depth_test="less_equal",
                     depth_write=True,
                     geometry=PassGeometry(pack(f"eb_shelf_cast_{name}.vert"), topology="triangle_strip", vertices=vertices,
                                           instances=instances, storage=(("EbKelpPlants", kelp.PLANTS),)))
            for name, vertices, instances in (("leaf", kelp.leaf_vertices(), "shelf_cast_leaves"),
                                              ("stem", kelp.stem_vertices(), "kelp_stems"))]


def map_samplers(shadow: str) -> tuple:
    if shadow != "map":
        return ()
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP
    from rendering.native.mode import PassSampler

    return (PassSampler("uShelfLit", f"{SHELF_MAP}.depth", "linear", compare="less_equal"),
            PassSampler("uShelfStands", f"{SHELF_MAP}.depth", "nearest"))


def map_targets(shadow: str) -> list:
    if shadow != "map":
        return []
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP
    from rendering.native.mode import ModeTarget

    return [ModeTarget(SHELF_MAP, (), size=(1, 1), depth=True, allocation="exact")]


def map_sizes() -> dict:
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP

    look = shelf_of()
    return {} if look is None or look.shadow != "map" else {SHELF_MAP: tuple(look.map_size)}


__all__ = ["LOOK", "ShelfLook", "cast_passes", "map_samplers", "map_sizes", "map_targets", "shelf_fit", "shelf_knobs", "shelf_of",
           "shelf_values"]
