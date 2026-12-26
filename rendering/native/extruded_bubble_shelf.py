"""Extruded Bubble's sunlit shelf on the native core (N4.h, Canopy Cut): Ground's second choice. What the program, its
values and its variant take from the settings; the texts are ``rendering.gl_programs.extruded_bubble_shelf``'s.

``shelf_shadow`` says whether a scene stands on it and which shadow it has, for whoever only needs that; ``shelf_of``
reads the rest. Both are None for every other scene, whose variant then has no name for it and whose program holds none
of its passes, targets or samplers; without Leaf Shadows the shelf itself has no map.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

#: Per 3D Detail tier: the side of the sun's depth map, and the taps the ledge takes of it (as many to find what stands in
#: the light as to read its edge).
MAP_SIDES = {"High": 2048, "Balanced": 1536, "Performance": 1024, "KAK": 1024}
MAP_TAPS = {"High": 16, "Balanced": 12, "Performance": 8, "KAK": 6}
#: The widest a shadow's edge is looked for, as a share of the map.
WIDEST = 22.0 / 2048.0
#: Shadow Softness, none to all of it: half the sun's width at a distance of one, so how fast an edge widens.
SUN_WIDTHS = (0.002, 0.032)
#: The bright water stands nearer the middle of the view than the sun that casts: turned this far round (degrees) and as
#: low as this share of its height. With the one sun of a real scene in the frame, every shadow runs at the eye; the
#: ledge's picture has the glare in one corner and the shadows across it.
GLARE_TURN, GLARE_HEIGHT = 36.0, 0.45
#: The record's field of what the music does to the surface (``surface_fields``).
SURFACE_FIELD = "shelf_surface"
#: The current's way in the valley, and where the shelf's stream rises straight up (x right, z toward the home view).
CURRENT_WAY = (0.94, 0.342)
#: The most of the picture's height a bubble covers, however near it drifts.
WIDEST_SEEN = 0.21
#: Toward the picture's edge that comes down: from and to where (a share of the way from its middle to its edge), and to
#: how much of it, so that a bubble the music swells there is not cut off and does not fill the picture.
EASED_FROM, EASED_TO, EASED = 0.50, 0.80, 0.25
#: The water over the ledge that bubbles rise in, as the home view sees it (``OpenWater``'s numbers, in order).
WATER_SEEN = (15.0, 6.5, 32.0, 1.08, 17.0, (-1.5, 12.5))
#: The haze takes a bubble's glass: from and to how far off, and how much of it.
PALE_FROM, PALE_TO, PALE = 11.0, 31.0, 0.52
#: The height over the ledge the bead chains come in over: their feet stand on it.
CHAINS_RISE_IN = 0.12


@dataclass(frozen=True)
class ShelfLook:
    """``sun``: toward the sun that casts, ``glare``: toward the bright water it is seen through (world, unit);
    ``sun_width``: half its width at a distance of one; ``shade``: Leaf Shadows; ``squares``: how many of
    the caustics' squares (``extruded_bubble_shelf_net``) a unit holds."""

    sun: tuple[float, float, float]
    glare: tuple[float, float, float]
    sun_width: float
    shade: float
    stone: tuple[float, float, float]
    caustics: float
    squares: float


def _toward(around: float, height: float) -> tuple[float, float, float]:
    """The direction at an angle round the scene (0 straight ahead of the home view, right of it positive) and a height."""
    return (math.sin(around) * math.cos(height), math.sin(height), -math.cos(around) * math.cos(height))


def _own(parameters: Mapping[str, Any], name: str) -> Any:
    from rendering.quick.visualizer.implementation_values import parameter

    return parameter(parameters, f"extruded_bubble_{name}")


def shelf_shadow(parameters: Mapping[str, Any]) -> str | None:
    """The shadow the shelf's packs are built with (``extruded_bubble_shelf.SHADOWS``); None for a scene off the shelf."""
    if (not _own(parameters, "kelp") or _own(parameters, "kelp_ground") != "Shelf"
            or _own(parameters, "light_type") != "Sunlit Surface"):
        return None
    return "map" if float(_own(parameters, "shelf_shadow")) > 0.0 else "none"


def on_shelf(parameters: Mapping[str, Any]) -> bool:
    return shelf_shadow(parameters) is not None


def shelf_of(parameters: Mapping[str, Any]) -> ShelfLook | None:
    from rendering.gl_programs.extruded_bubble_shelf_net import NET_ACROSS

    def own(name: str) -> Any:
        return _own(parameters, name)

    if not on_shelf(parameters):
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
                     caustics=float(own("shelf_caustics")), squares=1.0 / (NET_ACROSS * max(float(own("shelf_caustic_size")), 0.1)))


def shelf_knobs(knobs: dict, parameters: Mapping[str, Any]) -> dict:
    """The scene's far sun moved to the ledge's: the water, its rays and the glass are lit from where it is seen."""
    look = shelf_of(parameters)
    if look is None:
        return knobs
    return {**knobs, "sun": look.glare, "sun_below": look.glare, "spec_dir": look.glare}


def current_way(parameters: Mapping[str, Any]) -> tuple[float, float]:
    """The one current of a scene with kelp, a unit way across the world (x and z): the kelp leans down it and the surface
    (on the shelf the light it gathers too) travels down it, so none of them can go its own way. On the shelf it goes where
    Stream Direction carries the bubbles."""
    from core.settings.visualizer_paths import admit_path, direction_of

    if not on_shelf(parameters):
        return CURRENT_WAY
    x, _y, z = direction_of(admit_path(_own(parameters, "stream_direction"), [0.0, 0.0], "stream"))
    across = math.hypot(x, z)
    return (x / across, z / across) if across > 0.02 else CURRENT_WAY


def surface_way(parameters: Mapping[str, Any]) -> tuple[float, float]:
    """``uSurfaceWay`` down the current, as long as every scene's."""
    from rendering.gl_programs.extruded_bubble_water_glsl import SURFACE_WAY

    x, z = current_way(parameters)
    long_ = math.hypot(*SURFACE_WAY)
    return -x * long_, -z * long_


def ledge(parameters: Mapping[str, Any]) -> tuple[float, float, float] | None:
    """The ground the bubbles rise from: its height at the world's middle, over its swells, and its rise along x and z;
    None off the shelf, whose bubbles rise out of the deep."""
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_HEIGHT, SHELF_RISE, SHELF_SWELL

    return (SHELF_HEIGHT - 5.0 * SHELF_RISE[1] + SHELF_SWELL, *SHELF_RISE) if on_shelf(parameters) else None


def open_water(parameters: Mapping[str, Any]):
    """The water over that ground, which bubbles rise from all of; None off the shelf."""
    from widgets.spotify_visualizer.extruded_bubble_geometry import OpenWater

    return OpenWater(*WATER_SEEN) if on_shelf(parameters) else None


def surface_travel(parameters: Mapping[str, Any], state: Any) -> float:
    """How far the scene's surface has gone: the ledge's by its own slow clock (the simulation's), every other's by the
    music's."""
    return float(state.surface[0]) if state.surface and on_shelf(parameters) else float(state.motion_phase)


def surface_fields(parameters: Mapping[str, Any], state: Any) -> dict[str, tuple]:
    """The record's field the ledge's water alone reads: how high its swells stand and how much it glints, 0 at rest."""
    swells, glints = state.surface[1:3] if state.surface and on_shelf(parameters) else (0.0, 0.0)
    return {SURFACE_FIELD: (float(swells), float(glints), 0.0, 0.0)}


def ledge_edge(parameters: Mapping[str, Any]) -> tuple[float, float, float, float]:
    """Where that ground ends far off (``extruded_bubble_shelf.SHELF_EDGE``) and toward the home view; nowhere off it."""
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_ENDS, SHELF_NEAR

    return (*SHELF_ENDS, SHELF_NEAR) if on_shelf(parameters) else (0.0, 0.0, 0.0, 0.0)


def shelf_density(parameters: Mapping[str, Any]) -> float:
    """Kelp Density as the plants' records take it: on the shelf all of it is the one stand (``SHELF_STEMS``)."""
    from rendering.gl_programs.extruded_bubble_habitat import STEMS
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_STEMS

    return max(0.0, min(1.0, float(_own(parameters, "kelp_density")))) * SHELF_STEMS / STEMS


def shelf_counts(parameters: Mapping[str, Any]) -> dict[str, int]:
    """The plants and blades drawn, whole stands at a time (the lens blurs none of them)."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_LEAVES

    stems = math.ceil(round(shelf_density(parameters) * kelp.STEMS / kelp.STAND, 6)) * kelp.STAND
    return {"kelp_stems": stems, "kelp_leaves": stems * SHELF_LEAVES}


def _tier(parameters: Mapping[str, Any]) -> str:
    from rendering.gl_programs.scene3d import scene3d_detail
    from rendering.quick.visualizer.implementation_values import parameter

    return scene3d_detail(parameter(parameters, "scene3d_detail")).name


def shelf_fit(sun, height: float, leaf: float, side: int = MAP_SIDES["High"]):
    """The sun's view of the stand, cut to the ledge its shadow lands on. Everything in it is a setting's, nothing the
    music's or the camera's, so the map stands still."""
    from rendering.gl_programs.extruded_bubble_shelf import (
        BLADE_LONGEST, SHADOW_FAN, SHELF_HEIGHT, SHELF_HIGH, SHELF_LOW, STALK_TALLEST, STAND_PLACE, STAND_REACH)
    from rendering.native.light_fit import box_corners, fit_light

    # A stalk leans by a third of its height; its blade trails from its tip, to any side of the stand.
    # Its shadow is cast from beside it, by a share of how high it stands (SHADOW_FAN): a blade's too, which reaches
    # furthest where what it lies out and what its height turns it aside add up to most.
    away = STAND_REACH + (0.34 + SHADOW_FAN) * STALK_TALLEST * height + math.hypot(1.0, SHADOW_FAN) * BLADE_LONGEST * leaf
    x, z = STAND_PLACE
    casters = box_corners((x - away, SHELF_HEIGHT - 2.5, z - away),
                          (x + away, min(SHELF_HEIGHT + STALK_TALLEST * height + BLADE_LONGEST * leaf, 9.0), z + away))
    receivers = box_corners((SHELF_LOW[0], SHELF_HEIGHT - 2.5, SHELF_LOW[1]), (SHELF_HIGH[0], SHELF_HEIGHT + 2.2, SHELF_HIGH[1]))
    return fit_light(tuple(-c for c in sun), casters, (side, side), receivers=receivers)


def shelf_values(parameters: Mapping[str, Any]) -> dict[str, Any]:
    """The shelf's members and counts by the names its texts and passes give them; nothing without it."""
    look = shelf_of(parameters)
    if look is None:
        return {}
    tier = _tier(parameters)
    side, taps = MAP_SIDES[tier], float(MAP_TAPS[tier])
    fit = shelf_fit(look.sun, float(_own(parameters, "kelp_height")), float(_own(parameters, "kelp_leaf_size")), side)
    # The draws share one block, so its members are filled whichever shadow they were built with.
    return {"shelf_sun": (*look.sun, look.sun_width), "shelf_stone": look.stone,
            "shelf_look": (look.shade, look.caustics, look.squares), "shelf_light": fit.place,
            "shelf_map": (fit.reach / (fit.texel * side), WIDEST, taps, taps)}


def held_small(rows, eye, tangent: float, places: tuple[int, ...] = (0,), radii: tuple[int, ...] = (3, 7), axes=None,
               aspect: float = 1.0, widest: float = WIDEST_SEEN, leads: float = 0.0, largest: bool = False):
    """Instance rows whose bubbles never cover more of the picture than ``widest`` of its height: one that comes
    nearer is drawn smaller about its middle, the more the nearer, so it stays a whole bright bubble and never becomes a
    ring round the eye. By its steady radius (the last of ``radii``), its distance and where its middle is in the picture
    (``axes``: the camera's right, up and back; ``aspect``: the picture's), so its breathing keeps its own share. ``places``: where its bodies' places stand in a row (a fused one is drawn in about its first).
    ``leads``: the steady radius from which one may be seen that wide, a smaller one so much less (0: all alike): what
    leads a picture leads it from every side, and a small one that comes near is no larger than it. ``largest``: a fused
    one goes by the largest of its bodies (``places`` and ``radii`` in the same order), wherever it stands in the row: by a
    small first one the large beside it outgrew the hold on every beat, and was gone at the lens until the next."""
    import numpy as np

    if not len(rows):
        return rows
    rows = np.array(rows, dtype=np.float32)
    middle, own = rows[:, :3].copy(), rows[:, radii[-1]].copy()
    if largest:
        which, every = rows[:, list(radii)].argmax(1), np.arange(len(rows))
        middle = np.stack([rows[:, at:at + 3] for at in places], 1)[every, which]
        own = rows[:, list(radii)][every, which]
    toward = middle - np.asarray(eye, dtype=np.float32)
    away = np.linalg.norm(toward, axis=1)
    if leads > 0.0:
        widest = widest * np.clip((own / leads) ** 0.8, 0.1, 1.0)
    if axes is not None:
        right, up, back = (toward @ np.asarray(axis, dtype=np.float32) for axis in axes)
        out = np.maximum(np.abs(right) / aspect, np.abs(up)) / (np.maximum(-back, 0.05) * tangent)
        t = np.clip((out - EASED_FROM) / (EASED_TO - EASED_FROM), 0.0, 1.0)
        widest = widest * (1.0 - (1.0 - EASED) * t * t * (3.0 - 2.0 * t))
    much = own / np.maximum(away * tangent * widest, 1e-3)
    share = (1.0 + much ** 3) ** (-1.0 / 3.0)
    for at in places:
        rows[:, at:at + 3] = middle + (rows[:, at:at + 3] - middle) * share[:, None]
    for at in radii:
        rows[:, at] *= share
    return rows


def paled(rows, eye, opacities: tuple[int, ...]):
    """Instance rows whose bubbles grow paler with their distance (``opacities``: where a row holds them), as all else in
    the water does: the farthest are outlines."""
    import numpy as np

    if not len(rows):
        return rows
    rows = np.array(rows, dtype=np.float32)
    away = np.linalg.norm(rows[:, :3] - np.asarray(eye, dtype=np.float32), axis=1)
    t = np.clip((away - PALE_FROM) / (PALE_TO - PALE_FROM), 0.0, 1.0)
    rows[:, list(opacities)] *= (1.0 - PALE * t * t * (3.0 - 2.0 * t))[:, None]
    return rows


def net_passes(pack) -> list:
    """The net of light, traced once a frame before the ledge reads it."""
    from rendering.gl_programs.extruded_bubble_shelf_net import NET, net_instances, net_vertices
    from rendering.native.mode import ModePass, PassGeometry

    return [ModePass("shelf_net", pack("eb_shelf_net.frag"), "additive", target=NET,
                     geometry=PassGeometry(pack("eb_shelf_net.vert"), topology="triangle_strip", vertices=net_vertices(),
                                           instances=net_instances()))]


def slab_geometry(pack, name: str, cull: str = "none"):
    """The broken front's slabs, from the points their entry settled."""
    from rendering.gl_programs.extruded_bubble_shelf_slabs import SLABS, slab_instances, slab_vertices
    from rendering.native.mode import PassGeometry

    return PassGeometry(pack(name), topology="triangle_strip", vertices=slab_vertices(), instances=slab_instances(),
                        storage=(("EbKelpSlabs", SLABS),), cull=cull)


def slab_entry(pack):
    from rendering.gl_programs.extruded_bubble_shelf_slabs import SLABS, slab_groups
    from rendering.native.mode import ComputeBinding, ComputePass

    return ComputePass("kelp_slabs", pack("eb_shelf_slabs.comp"), groups=slab_groups(), trigger="kelp_layout",
                       bindings=(ComputeBinding("EbKelpSlabs", SLABS, access="write"),))


def slab_buffers() -> dict[str, int]:
    from rendering.gl_programs.extruded_bubble_shelf_slabs import SLABS, slab_bytes

    return {SLABS: slab_bytes()}


def cast_passes(pack, shadow: str) -> list:
    """The stalks, the blades and the slabs into the map: no colour, the depth alone."""
    if shadow != "map":
        return []
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP, blade_vertices
    from rendering.native.mode import ModePass, PassGeometry

    casters = {name: PassGeometry(pack(f"eb_shelf_cast_{name}.vert"), topology="triangle_strip", vertices=vertices,
                                  instances=instances, storage=(("EbKelpPlants", kelp.PLANTS),))
               for name, vertices, instances in (("leaf", blade_vertices(), "kelp_leaves"),
                                                 ("stem", kelp.stem_vertices(), "kelp_stems"))}
    casters["slab"] = slab_geometry(pack, "eb_shelf_cast_slab.vert")
    return [ModePass(f"shelf_cast_{name}", pack("eb_shelf_cast.frag"), "replace", target=SHELF_MAP, depth_test="less_equal",
                     depth_write=True, geometry=geometry) for name, geometry in casters.items()]


def map_samplers(shadow: str, draw: str) -> tuple:
    """What a draw reads: the net of light, and the map, which the ledge compares and looks for the blade in the light in
    and the kelp compares."""
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP
    from rendering.gl_programs.extruded_bubble_shelf_net import NET
    from rendering.native.mode import PassSampler

    net = (PassSampler("uShelfNet", f"{NET}.colour", "linear", "repeat", "linear"),) if draw != "stem" else ()
    if shadow != "map":
        return net
    lit = PassSampler("uShelfLit", f"{SHELF_MAP}.depth", "linear", compare="less_equal")
    return (*net, lit, PassSampler("uShelfStands", f"{SHELF_MAP}.depth", "nearest")) if draw == "rock" else (*net, lit)


def map_targets(shadow: str) -> list:
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP
    from rendering.gl_programs.extruded_bubble_shelf_net import NET, NET_SIDE
    from rendering.native.mode import ModeTarget, TargetAttachment

    net = ModeTarget(NET, (TargetAttachment("colour", "rgba16f"),), size=(NET_SIDE, NET_SIDE), allocation="exact", mips=True)
    return [net] if shadow != "map" else [net, ModeTarget(SHELF_MAP, (), size=(1, 1), depth=True, allocation="exact")]


def map_sizes(parameters: Mapping[str, Any]) -> dict:
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP

    if shelf_shadow(parameters) != "map":
        return {}
    side = MAP_SIDES[_tier(parameters)]
    return {SHELF_MAP: (side, side)}


__all__ = ["ShelfLook", "cast_passes", "current_way", "held_small", "ledge", "ledge_edge", "map_samplers", "map_sizes", "map_targets", "on_shelf", "open_water", "paled", "shelf_counts", "shelf_density",
           "shelf_fit", "shelf_knobs", "shelf_of", "shelf_shadow", "shelf_values",
           "surface_fields", "surface_travel", "surface_way"]
