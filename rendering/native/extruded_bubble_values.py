"""Extruded Bubble's native values (Current_Plan.md N5.6, "Native record and route"): every block member each of its
twelve programs draws with, as the Python renderer sets it (``QuickExtrudedBubbleRenderer.render``, its
``_capture_probe`` and ``_draw_shafts``), split by what decides it:

- ``state_values``: what follows the frame (the simulation's state: its populations, phases, followers, stream and
  drift, and the camera's pose: its axes, eye and the light it sees, which an orbit, a flight or Auto Rotate move every
  frame), the route's record (``extruded_bubble_native_schema``), each member named for its program
  (``extruded_bubble_shaders.member_name``);
- ``settings_values``: what the Settings and the card decide (the lens, the targets' sizes, the scene's knobs and
  every member the renderer never sets, at its block's initial value), the route's settings, a member one pass alone
  draws with scoped to it (``<member>@<pass>``: each cube face's view, each blur direction's step). They read no pose,
  so a moving camera never changes them (N5.6: Auto Rotate re-packed every setting every frame).

The Python renderer packs the last value each member was set to in its frame (``_Uniforms``), so each function here
follows the renderer's order of sets, restricted to its side's members (``STATE_MEMBERS``). The arithmetic is the
renderer's own (its module's helpers are called, never copied).
"""
from __future__ import annotations

import functools
import math
import zlib
from collections.abc import Mapping
from typing import Any

from rendering.native.extruded_bubble_shaders import (
    HABITAT, PROBE_DEEPEST, PROGRAMS, SAME_STATE, block_layout, member_name)

#: The members a program's frame state decides (the record's), by program: every other member is a setting.
_COMMON_STATE = frozenset({"uTime", "uSurfaceTravel", "uRays", "uFanReach", "uStreak", "uDustAlong", "uDustAcross"})
_DRIFT = frozenset({"uChainDriftEnabled", "uSnowDriftOffset", "uSpeckDriftOffset"})
#: The camera's pose as each program reads it (``_pose_values``): every scene program's axes, eye and light direction;
#: the traced glass and the trails' view and the light on screen; the specks' view. The cube faces' views and the
#: proxies' are their passes' own (scoped settings), never the pose.
_POSE = frozenset({"uViewToWorld", "uEye", "uSunBelow"})
_VIEW_POSE = _POSE | {"uWorldToView", "uSunScreen"}
STATE_MEMBERS: dict[str, frozenset] = {
    "backdrop": _COMMON_STATE | _POSE,
    "probe_backdrop": _COMMON_STATE | (_POSE - {"uViewToWorld"}),
    "shafts": _COMMON_STATE | _POSE | {"uFlicker", "uShimmer", "uParticleAtten", "uBlock0", "uBlock1", "uBlock2",
                                       "uBlock3"},
    "blur": frozenset(),
    "shells": _COMMON_STATE | _VIEW_POSE,
    "clusters": _COMMON_STATE | _VIEW_POSE,
    "beads": _COMMON_STATE | _VIEW_POSE | _DRIFT | {
        "uStreamAcross", "uStreamDepth", "uStreamWorld", "uSceneFaces", "uBeadCount", "uBeadSize", "uChainFill",
        "uChainActivity", "uSnowFill", "uFizzFill", "uBeadTravel", "uSnowDrift", "uSnowCount", "uFizzPer",
        "uWakeCount", "uTrailTime"},
    "near": _COMMON_STATE | _VIEW_POSE,
    "near_clusters": _COMMON_STATE | _VIEW_POSE,
    "proxies": _COMMON_STATE | _POSE,
    "specks": _COMMON_STATE | _POSE | _DRIFT | {
        "uWorldToView", "uSpecks", "uSpeckBloom", "uParticleActivity", "uParticleRadiusShare", "uStreamWorld",
        "uStreamAcross", "uSpeckTravel", "uSceneFaces"},
    "trails": _COMMON_STATE | _VIEW_POSE | {"uTrailTime"},
    # The Kelp Habitat's three draws (one name for all): the pose, the light in the water and the current's numbers.
    HABITAT: frozenset({"uEye", "uWorldToView", "uSunBelow", "uRays", "uSurfaceTravel", "uKelpSway", "uKelpCurrent"}),
}
#: Abyssal Lanterns' record fields (``core.abyssal_lanterns``): what of the frame is there, how loud each part is held,
#: and each part's hits by age and strength, two vec4 a part.
ICE_FIELDS = ("ice_now", "ice_drift")
LANTERN_FIELDS = ("lantern_counts", "lantern_levels", *(f"lantern_ages_{i}" for i in range(6)),
                  *(f"lantern_hits_{i}" for i in range(6)))
#: The programs whose block takes a pass of its own per draw (the native passes' names).
FACE_PASSES = tuple(f"probe_backdrop_f{face}" for face in range(6))
PROXY_PASSES = tuple(f"proxies_f{face}" for face in range(6))
BLUR_PASSES = ("blur_x", "blur_y")
_GLASS = ("shells", "clusters", "near", "near_clusters", "beads")
#: The near layer's highlight (``DefocusLayer.composite``'s default, which the renderer keeps).
_HIGHLIGHT = 0.25
_NUMBERS = {"float": 1, "int": 1, "uint": 1, "bool": 1, "vec2": 2, "vec3": 3, "vec4": 4, "mat3": 9, "mat4": 16}
_INTEGER = ("int", "uint", "bool")


def block_members(program: str) -> dict[str, str]:
    """The program's block members (unprefixed) -> GLSL type, the core's own members left out."""
    from rendering.native.mode import MODE_CORE_MEMBERS

    return {name: kind for name, kind in block_layout(program).fields if name not in MODE_CORE_MEMBERS}


def state_fields() -> tuple[tuple[str, str, str], ...]:
    """(record field, program, member) of every state member a program's block declares, in program order; the near
    layer's are the glass's (``SAME_STATE``)."""
    out = []
    for program in (*(p for p in PROGRAMS if p not in SAME_STATE), HABITAT):
        members = block_members(program)
        out += [(member_name(program, m), program, m) for m in members if m in STATE_MEMBERS[program]]
    return tuple(out)


def _defaults(program: str) -> dict[str, Any]:
    """Each member's initial value (``block_defaults``: zeros, the fullscreen family's light shape)."""
    from rendering.gl_programs.extruded_bubble_program import FULLSCREEN_BLOCK, FULLSCREEN_DEFAULTS

    shaped = FULLSCREEN_DEFAULTS if block_layout(program) is FULLSCREEN_BLOCK else {}
    out: dict[str, Any] = {}
    for name, kind in block_members(program).items():
        count = _NUMBERS[kind]
        zero = 0 if kind in _INTEGER else 0.0
        out[name] = shaped.get(name, zero if count == 1 else (zero,) * count)
    return out


# ------------------------------------------------------------------------------------------- the read-keyed memo

_ABSENT = object()
# Entries each cache keeps: one per card drawing Extruded Bubble at once (each display its own card size and
# parameters), so two displays alternating never evict each other every frame.
_KEPT = 8


class _ByIdentity:
    """``function(subject)`` kept for the last ``_KEPT`` subjects, by identity (newest first)."""

    __slots__ = ("_function", "_entries")

    def __init__(self, function) -> None:
        self._function = function
        self._entries: list = []

    def __call__(self, subject: Any) -> Any:
        entries = self._entries
        for i, (kept, value) in enumerate(entries):
            if kept is subject:
                if i:
                    entries.insert(0, entries.pop(i))
                return value
        value = self._function(subject)
        entries.insert(0, (subject, value))
        del entries[_KEPT:]
        return value


def _lookup_of(parameters: Mapping) -> dict:
    entries = getattr(parameters, "entries", None)
    return dict(entries) if isinstance(entries, tuple) else dict(parameters.items())


_lookups = _ByIdentity(_lookup_of)


def _by_name(parameters: Mapping) -> Mapping:
    """``parameters`` for lookups by name in constant time (a ``FrozenFields`` scans its entries for each name), kept
    for the frame's parameters (both memos and the record read them)."""
    if isinstance(parameters, (dict, _Reads)):
        return parameters
    return _lookups(parameters)


class _Reads(Mapping):
    """A frame's parameters as a function reads them: each name it looks up is kept with what it found (iterating
    keeps every name)."""

    __slots__ = ("_parameters", "_lookup", "read")

    def __init__(self, parameters: Mapping) -> None:
        self._parameters = parameters
        self._lookup = _by_name(parameters)
        self.read: dict[str, Any] = {}

    def __getitem__(self, name: str) -> Any:
        value = self._lookup.get(name, _ABSENT)
        self.read[name] = value
        if value is _ABSENT:
            raise KeyError(name)
        return value

    def __contains__(self, name: object) -> bool:
        value = self._lookup.get(name, _ABSENT)
        self.read[name] = value
        return value is not _ABSENT

    def __iter__(self):
        for name in self._parameters:
            self.read[name] = self._lookup.get(name, _ABSENT)
        return iter(self._parameters)

    def __len__(self) -> int:
        return len(self._parameters)


class _ReadMemo:
    """``function(parameters, *rest)`` kept until a parameter it read, or ``rest``, changes: a frame's parameters
    carry what moves every frame (the camera's pose, the floor follower), which a settings function never reads, so a
    whole-mapping key missed every frame. Inside another memo's call the names this one read are read again through
    the outer one's ``_Reads`` (its check does that), so the outer key holds them too. The last ``_KEPT`` results are
    kept (newest first), one per card drawing at once."""

    __slots__ = ("_function", "_entries")

    def __init__(self, function) -> None:
        self._function = function
        self._entries: list = []

    def __call__(self, parameters: Mapping, *rest: Any) -> Any:
        entries = self._entries
        lookup = None
        for i, (read, kept_rest, kept) in enumerate(entries):
            if kept_rest != rest:
                continue
            if lookup is None:
                lookup = _by_name(parameters)
            for name, value in read:
                if lookup.get(name, _ABSENT) != value:
                    break
            else:
                if i:
                    entries.insert(0, entries.pop(i))
                return kept
        reads = _Reads(parameters)
        value = self._function(reads, *rest)
        entries.insert(0, (tuple(reads.read.items()), rest, value))
        del entries[_KEPT:]
        return value


# ------------------------------------------------------------------------------------------------- the scene

def _scene_of(parameters) -> dict:
    """The Settings-decided pieces both sides read (the renderer's ``scene_knobs`` and its stream path), once per
    Settings change (``_scene``)."""
    from core.settings.visualizer_paths import admit_path, world_point
    from rendering.gl_programs.extruded_bubble_scene import scene_knobs
    from rendering.gl_programs.scene3d import scene3d_detail
    from rendering.native.extruded_bubble_shelf import shelf_knobs
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations.extruded_bubble import _FIZZ_PER_BUBBLE, _floats

    knobs = _placed_light(shelf_knobs(scene_knobs(parameters), parameters), parameters)
    path = admit_path(parameter(parameters, "extruded_bubble_stream_direction"), [0., 0.], "stream")
    detail = scene3d_detail(parameter(parameters, "scene3d_detail"))
    trails = float(parameter(parameters, "extruded_bubble_wake_trails"))
    scene = {
        "knobs": knobs, "path": path, "source": _floats(world_point(path[:3])), "end": _floats(world_point(path[3:])),
        "detail": detail, "trails": trails, "trail_opacity": float(parameter(parameters, "extruded_bubble_trail_opacity")),
        "soft_tails": float(parameter(parameters, "extruded_bubble_soft_tails")), "trail_fizz": _FIZZ_PER_BUBBLE * detail.particles * trails,
        "scene_emission": 1 if parameter(parameters, "extruded_bubble_emission_geometry") == "SCENE" else 0,
    }
    return scene


_scene = _ReadMemo(_scene_of)


#: Fixed Light Place (world): how far above the surface the light stands that the water and the glass see.
_PLACE_LIGHT = 2.0


def _placed_light(knobs: dict, parameters) -> dict:
    """Fixed Light Place on a sunlit surface: the light stands over one place of the water (where its axis, through the
    middle of Light Source to End, meets the surface), for every program alike; without it the knobs as they are.

    Opening Width widens its patch of the surface. A wider one lies under a farther light: its rays run more alike, and the
    glass sees it from farther off along the axis, so each bubble's glint stands at its rim, as under the open sky."""
    from rendering.gl_programs.extruded_bubble_light_grid import PLACE_RISE, PLACE_WIDTH
    from rendering.native.extruded_bubble_shelf import on_shelf

    # The sunlit shelf always has the far sun.
    if knobs["mode"] != "surface" or not _own(parameters, "light_fixed") or on_shelf(parameters):
        return {**knobs, "light_place": (0.0, 0.0, 0.0, 0.0)}
    below, surface = [float(v) for v in knobs["sun_below"]], float(knobs["surface"])
    middle = [0.5 * (float(a) + float(b)) for a, b in zip(knobs["light_source"], knobs["light_end"])]
    rise = (surface - middle[1]) / max(below[1], 0.35)
    x, z = middle[0] + below[0] * rise, middle[2] + below[2] * rise
    wide = float(_own(parameters, "light_width"))
    far = _PLACE_LIGHT * wide ** 3
    return {**knobs, "light_place": (x, surface + PLACE_RISE * wide, z, PLACE_WIDTH * wide), "glow": 0.6,
            "light_seen": (x, surface + _PLACE_LIGHT, z),
            "light_source": (x + below[0] * far, surface + below[1] * far, z + below[2] * far)}


def _positional(knobs: dict) -> bool:
    return knobs["mode"] == "deep" or knobs["light_place"][3] > 0.0


def _deep(knobs: dict, eye) -> dict:
    """A light with a place (the deep emitter, the fixed opening): its direction from the eye."""
    if not _positional(knobs):
        return knobs
    to_emitter = tuple(float(p) - float(e) for p, e in zip(knobs.get("light_seen", knobs["light_source"]), eye))
    distance = math.sqrt(sum(v * v for v in to_emitter))
    return {**knobs, "sun_below": tuple(v / distance for v in to_emitter)} if distance > 1e-6 else knobs


# ------------------------------------------------------------------------------------------------- the record

def _pose_values(parameters, scene: dict, geometry: dict) -> tuple[dict, dict, dict, tuple[float, float]]:
    """The camera's pose members (the renderer's ``render``: ``parameter_camera`` at the card's aspect and aperture,
    its deep light toward the emitter from the eye, the light on screen): what every scene program, the glass and
    trails, and the specks read; and its lens's tangents."""
    from rendering.gl_programs.extruded_bubble_scene import light_on_screen, parameter_camera
    from rendering.quick.visualizer.implementations.extruded_bubble import _floats

    card_w, card_h = geometry.get("card_size", geometry["size"])   # the card's: the glass reads the light on it
    view_to_world, world_to_view, eye, tan, projection = parameter_camera(parameters, card_w / card_h,
                                                                           geometry["aperture"])
    knobs = _deep(scene["knobs"], eye)
    common = {"uViewToWorld": _floats(view_to_world), "uEye": _floats(eye), "uSunBelow": _floats(knobs["sun_below"])}
    view = {**common, "uWorldToView": _floats(world_to_view),
            "uSunScreen": light_on_screen(knobs["sun_below"], world_to_view, projection, (card_w, card_h))}
    return common, view, {**common, "uWorldToView": _floats(world_to_view)}, tan


#: A lens circle in pixels from which the near layer is drawn, where the glass's own is 1.5: a frame may show the card at
#: another size than its record was made for. A bubble's square reaches this far past its radius at most (the core's 1.05).
NEAR_CIRCLE, NEAR_SQUARE = 1.0, 1.06


def near_layer_holds(shells, clusters, pose: Mapping[str, Any], tan, knobs: Mapping[str, Any], widest: float) -> bool:
    """Whether any body of the frame may stand in the glass's near layer: while none does the layer is neither drawn nor
    spread over the picture. By the glass's own rule (``ebLens`` and the two vertex stages that read it): a body whose lens
    circle is over 1.5 pixels, for its nearness or for the share of the picture it covers, until the circle comes to
    EB_LENS_FADE's end and the body has faded out; a fused one by all its members. ``widest``: the layer's widest circle
    (``_near_spread``). The shells are sifted together by their depth alone; the few left are asked one by one."""
    import numpy as np

    from rendering.gl_programs.extruded_bubble_shade_glsl import EB_LENS_FADE

    (wide, high), turned = tan, pose["uViewToWorld"]
    (rx, ry, rz), (ux, uy, uz), (bx, by, bz), (ex, ey, ez) = turned[0:3], turned[3:6], turned[6:9], pose["uEye"]
    over, up = math.hypot(1.0, wide), math.hypot(1.0, high)
    scale = max(widest / 1.6 * float(knobs.get("aperture", 3.0)) / 3.0, 1e-6)      # ``settings_values``: near_coc
    focus, aspect, least, gone = float(knobs.get("focus", 4.2)), wide / high, NEAR_CIRCLE / widest, 1.02 * EB_LENS_FADE[1]

    def front_at(circle: float) -> float:
        """How near the front of a body is whose circle is this share of the widest."""
        by_scale = circle * widest / scale
        return focus / (1.0 + by_scale) if focus > 2.5 * (1.0 + by_scale) else focus - 2.5 * by_scale

    def place(x: float, y: float, z: float) -> tuple[float, float, float]:
        x, y, z = x - ex, y - ey, z - ez
        return x * rx + y * ry + z * rz, x * ux + y * uy + z * uz, -(x * bx + y * by + z * bz)

    def on_picture(at: tuple[float, float, float], reach: float) -> bool:
        return abs(at[0]) - wide * at[2] < over * reach and abs(at[1]) - high * at[2] < up * reach

    def circle(at: tuple[float, float, float], size: float) -> float:
        """The lens circle of one body as a share of the widest."""
        away, span = at[2], 1.0
        front, under = away - size, away * away - size * size
        for middle, t in ((at[0], wide), (at[1], high)):
            if away > size * 1.00001:
                root = size * math.sqrt(middle * middle + under)
                low, top = max((middle * away - root) / (under * t), -1.0), min((middle * away + root) / (under * t), 1.0)
            elif (off := math.hypot(middle, away)) <= size:          # round the eye: all of the picture
                low, top = -1.0, 1.0
            else:                                                    # across the lens's plane beside it: by its angles
                aside, half, edge = math.atan2(middle, away), math.asin(size / off), math.atan(t)
                low, top = (math.tan(min(max(v, -edge), edge)) / t for v in (aside - half, aside + half))
            span *= max(top - low, 0.0)
        share = min(max((0.5 * math.sqrt(span * aspect) / min(aspect, 1.0) - 0.30) / 0.22, 0.0), 1.0)
        return max(scale * max(focus - front, 0.0) / max(front, 2.5) / widest, share * share * (3.0 - 2.0 * share))

    steady, large = shells[:, 7], math.sqrt(over * up) / (0.29 * min(tan))           # nearer than large of it, it covers .30
    front = (ex * bx + ey * by + ez * bz) - shells[:, :3] @ np.array((bx, by, bz), np.float32) - steady
    maybe = (front > front_at(gone)) & (front < np.maximum(steady * large, front_at(least)))
    for x, y, z, radius, _seed, kind, opacity, size in shells[maybe, :8].tolist():
        at = place(x, y, z)
        if on_picture(at, NEAR_SQUARE * radius) and kind < 0.5 and opacity > 0.0 and least < circle(at, size) < gone:
            return True
    for row in clusters.tolist():
        members = [(place(*row[k:k + 3]), row[k + 3]) for k in range(0, 4 * int(row[12]), 4)]
        if (any(on_picture(at, size + row[13]) for at, size in members)              # its blend swells it
                and least < max(circle(at, size) for at, size in members) < gone):
            return True
    return False


#: How much of the picture's height a bubble of the ice scene covers at most: its largest are far larger than the rest.
ICE_WIDEST = 0.36
#: And a fused one: the lens lets a bubble go from 0.38 of the picture on, a fused one by the size it is drawn, swelled, where
#: one alone goes by its size at rest. So with its swell and the widening toward the picture's edge it stays under that.
ICE_FUSED_WIDEST = 0.30
#: And a bead: a string's or a trail's keeps the size it has in the middle distance.
ICE_BEAD_WIDEST = 0.013
#: A string of beads begins to fade so far under the lowest of the floes (units), and is gone where that hangs.
ICE_STRINGS_FADE = 3.0


def beads_under_ice(parameters, tangent: float) -> tuple[float, float, float]:
    """``uBeadsUnderIce`` for a picture whose half height is seen at ``tangent``: the ice scene's; nothing in any other, whose beads
    go to the top of the water and are as wide as they are near."""
    from core.constants.extruded_bubble_world import WATER_SURFACE_Y
    from rendering.gl_programs.extruded_bubble_ice_sheet import SHEET_DEEP

    iced = {*ice_parts(parameters)} & {"sheet", "lumps"}
    if not iced:
        return (0.0, 0.0, 0.0)
    gone = WATER_SURFACE_Y - SHEET_DEEP if "sheet" in iced else 1e6      # without floes only the box ends them
    return (gone - ICE_STRINGS_FADE, gone, ICE_BEAD_WIDEST * tangent)


def _held_small(parameters, geometry: dict, pose: Mapping[str, Any], shells, clusters, wakes, pale: bool = True) -> tuple:
    """The shelf's bubbles as near as they may come (``extruded_bubble_shelf.held_small``), and as pale as they are far; the ice
    scene's (without ``pale``) only the first, and each one's tail with its beads as small as it is."""
    import numpy as np

    from core.constants.extruded_bubble_world import WAKE_RADIUS
    from rendering.native.extruded_bubble_shelf import WIDEST_SEEN, held_small, paled

    tangent = math.tan(math.radians(0.5 * float(_own(parameters, "camera_fov")))) * float(geometry["aperture"])
    card_w, card_h = geometry.get("card_size", geometry["size"])
    turned = pose["uViewToWorld"]
    seen = {"axes": (turned[0:3], turned[3:6], turned[6:9]), "aspect": card_w / card_h}
    seen["widest"] = WIDEST_SEEN if pale else ICE_WIDEST
    if not pale and ice_ordered(parameters):          # led or not: the switch moves no bubble that is there
        from widgets.spotify_visualizer.extruded_bubble_simulation import LEADS

        seen["leads"] = LEADS * max(0.5, min(2.0, float(_own(parameters, "large_size"))))
    # A fused one by one of its bodies, then what joins them (its blend) by the same: the shelf's by its first, the ice scene's
    # by its largest.
    shells = held_small(shells, pose["uEye"], tangent, **seen)
    if not pale:
        blend = clusters[:, 13] / np.maximum(clusters[:, 3], 1e-6) if len(clusters) else None
        clusters = held_small(clusters, pose["uEye"], tangent, places=(0, 4, 8), radii=(3, 7, 11), largest=True,
                              **{**seen, "widest": ICE_FUSED_WIDEST})
        if blend is not None:
            clusters[:, 13] = blend * clusters[:, 3]
    else:
        clusters = held_small(clusters, pose["uEye"], tangent, places=(0, 4, 8), radii=(7, 11, 13, 3), **seen)
    if pale:
        return paled(shells, pose["uEye"], (6,)), paled(clusters, pose["uEye"], (16, 17, 18)), wakes
    return shells, clusters, held_small(wakes, pose["uEye"], tangent, radii=(3, WAKE_RADIUS, 7), **seen)


@functools.lru_cache(maxsize=1024)
def _has_tail(ident: int, share: float) -> bool:
    from widgets.spotify_visualizer.extruded_bubble_wake import trails

    return trails(ident, share)


def soft_tails(wakes, held, share: float, stream, leans=None):
    """The rows of the bubbles with a soft tail at Soft Tails ``share``, laid straight behind the bubble as it is drawn, down the
    stream and aside by as much as Drift has carried it (``leans_of``: as its dust), and as much shorter as it is drawn smaller. ``held``: ``wakes``, held small. A row says how strong its tail is where a
    trail's says that there is one. The simulation keeps these bubbles' way for the length alone: a trail's path sways and the
    water drifts, so of a large slow bubble tail and dust pointed two ways."""
    import numpy as np

    from core.constants.extruded_bubble_world import WAKE_PATH, WAKE_POINTS, WAKE_SPACING, WAKE_STRIDE

    those = [row for row, who in enumerate(wakes[:, 4].tolist()) if _has_tail(int(who), share)] if share > 0.0 else []
    those = [row for row in those if wakes[row, WAKE_SPACING] > 0.0]          # its way is kept only since it has had a tail
    if not those:
        return np.empty((0, WAKE_STRIDE), np.float32)
    wakes, rows = wakes[those], held[those]
    path = rows[:, WAKE_PATH:].reshape(len(rows), WAKE_POINTS, 3)
    chain = np.concatenate([rows[:, None, :3], path], 1)
    smaller = rows[:, 7] / np.maximum(wakes[:, 7], 1e-6)
    behind = np.cumsum(np.linalg.norm(np.diff(chain, axis=1), axis=2), 1) * smaller[:, None]
    goes = np.asarray(stream, np.float32)[None, :]
    if leans:
        goes = goes + np.asarray([leans.get(who, _UPRIGHT) for who in wakes[:, 4].tolist()], np.float32)
        goes /= np.maximum(np.linalg.norm(goes, axis=1, keepdims=True), 1e-6)
    rows[:, WAKE_PATH:] = (rows[:, None, :3] - behind[..., None] * goes[:, None, :]).reshape(len(rows), -1)
    rows[:, WAKE_SPACING] *= smaller
    rows[:, 8] = min(1.0, 1.5 * share)
    return rows


def _own(parameters, name: str) -> Any:
    """One of the mode's settings. A frame without it is a fault, never a default of this file's (``parameter``)."""
    from rendering.quick.visualizer.implementation_values import parameter

    return parameter(parameters, f"extruded_bubble_{name}")


def _kelp(parameters, name: str) -> Any:
    return _own(parameters, f"kelp{name}")


def kelp_layout_values(parameters) -> dict[str, Any]:
    """What the habitat's two entries work from (their block's members, by name)."""
    return {"kelp_seed": int(_kelp(parameters, "_layout")), "kelp_slope": float(_kelp(parameters, "_slopes")),
            "kelp_boulders": float(_kelp(parameters, "_boulders")),
            "kelp_height": float(_kelp(parameters, "_height"))}


def kelp_layout(parameters) -> int:
    """One number for the settled habitat (the record's ``kelp_layout``, the entries' trigger): it changes with what they
    work from and with nothing else, and is one number while the habitat is off."""
    from rendering.native.extruded_bubble_shelf import on_shelf

    if not _kelp(parameters, ""):
        return 0
    from_ = tuple(kelp_layout_values(parameters).items())
    if on_shelf(parameters):                                 # another ground: its own entries
        from_ = (*from_, ("ground", "shelf"))
    return 1 + zlib.crc32(repr(from_).encode()) % (2 ** 31 - 2)


def kelp_sway(state: Any) -> tuple[float, float]:
    """The sway's phase as a clock: the scene's own (music-owned, still in silence but for Idle). One pace whatever the
    current: a pace of its own would throw it, long run up, at each move of the slider."""
    from rendering.gl_programs.steady_clock import steady

    return steady(float(state.motion_phase) * 0.6)


def kelp_current(parameters, state: Any) -> tuple[float, float, float]:
    """The current as the bend reads it: (the lean, the sway's width, the flutter). The lean follows the held passages, the
    flutter the hits."""
    current = float(_kelp(parameters, "_current"))
    lean = 0.10 * current + 0.16 * float(_kelp(parameters, "_bend")) * max(0.0, min(1.0, float(state.sustain)))
    return (lean, 0.05 * current,
            float(_kelp(parameters, "_flutter")) * max(0.0, min(1.0, float(state.flash))))


def kelp_blurs(parameters) -> bool:
    """Near Kelp, Blurs: what stands near the eye keeps its place and the lens spreads it (the shelf's stand withers)."""
    from rendering.native.extruded_bubble_shelf import on_shelf

    return _kelp(parameters, "_near") == "Blurs" and not on_shelf(parameters)


def kelp_counts(parameters) -> dict[str, int]:
    """The plants and leaves Kelp Density draws, whole stands at a time (the last one part grown)."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.native.extruded_bubble_shelf import on_shelf, shelf_counts

    if on_shelf(parameters):
        return shelf_counts(parameters)
    density = max(0.0, min(1.0, float(_kelp(parameters, "_density"))))
    stems = math.ceil(density * kelp.STEMS / kelp.STAND) * kelp.STAND
    tufts = math.ceil(density * kelp.TUFTS / kelp.TUFT_STAND) * kelp.TUFT_STAND
    return {"kelp_stems": stems, "kelp_leaves": stems * kelp.STEM_LEAVES + tufts * kelp.tuft_strips(),
            "kelp_near_strips": kelp.near_strips(stems) if kelp_blurs(parameters) else 0}


#: The bubbles a lantern goes round and may be hidden by: the largest, up to this many, from this radius up.
LANTERN_GLASS, LANTERN_GLASS_FROM = 96, 0.12


def lantern_glass(shells, clusters):
    """Those bubbles' rows (centre, radius as far as it has faded in), a fused formation's bodies each its own."""
    import numpy as np

    rows = np.empty((len(shells), 4), np.float32)
    rows[:, :3], rows[:, 3] = shells[:, :3], shells[:, 3] * np.sqrt(np.clip(shells[:, 6], 0.0, 1.0))
    bodies = np.array(clusters[:, :12], np.float32).reshape(-1, 4)
    bodies[:, 3] *= np.sqrt(np.clip(clusters[:, 16:19], 0.0, 1.0)).reshape(-1)
    rows = np.concatenate((rows, bodies))
    rows = rows[rows[:, 3] > LANTERN_GLASS_FROM]
    return rows if len(rows) <= LANTERN_GLASS else rows[np.argsort(-rows[:, 3], kind="stable")[:LANTERN_GLASS]]


def lantern_values(numbers: tuple, glass: int) -> dict[str, tuple]:
    """The record's lantern fields from the frame's numbers (none while they are off: all zero)."""
    from core.abyssal_lanterns import NUMBERS
    from rendering.gl_programs.steady_clock import steady

    held = tuple(numbers) or (0.0,) * NUMBERS
    if len(held) != NUMBERS:
        raise ValueError(f"Abyssal Lanterns' clock gives {NUMBERS} numbers, not {len(held)}")
    swim, levels, sway, rest = held[0], held[1:5], held[5], held[6:]
    rows = [tuple(rest[i:i + 4]) for i in range(0, len(rest), 4)]
    return dict(zip(LANTERN_FIELDS, ((float(glass), *steady(swim), sway), tuple(levels), *rows)))


def lantern_look(parameters) -> dict[str, Any]:
    """What the Settings decide of the lanterns (their entry's and their draws' members, by name)."""
    from rendering.gl_programs.extruded_bubble_lanterns import COLONIES, LINKS

    colonies = max(1, min(COLONIES, int(_own(parameters, "lanterns_colonies"))))
    colours = {f"lantern_colour_{i}": tuple((max(0.0, min(255.0, float(c))) / 255.0) ** 1.6 for c in list(_own(parameters, f"lanterns_{part}_colour"))[:3])
               for i, part in enumerate(("voice", "bass", "highs"))}
    return {**colours, "lantern_colonies": float(colonies), "lantern_links": colonies * LINKS,
            "lantern_size": float(_own(parameters, "lanterns_size")), "lantern_glow": tuple(float(v) for v in _own(parameters, "lanterns_glow")),
            "lantern_reach": float(_own(parameters, "lanterns_reach")), "lantern_on_glass": float(_own(parameters, "lanterns_on_glass")),
            "lantern_in_water": float(_own(parameters, "lanterns_in_water")), "lantern_pulse": float(_own(parameters, "lanterns_pulse")),
            "lantern_hold": float(bool(_own(parameters, "lanterns_hold_colours"))),
            "lantern_front@lanterns_behind": 0.0, "lantern_front@lanterns_front": 1.0}


@functools.lru_cache(maxsize=1)
def _still_course() -> bytes:
    from widgets.spotify_visualizer.extruded_bubble_drift import DriftCourse

    return DriftCourse().rows()


#: A row of the bubbles that leave a trail of ice dust: its place and its radius at rest; who it is, how much of it is there,
#: its radius as drawn, and how much smaller it is drawn for standing near the eye; how far aside Drift takes it a unit of the
#: stream (``leans``), and one free.
ICE_WAKE_FLOATS, LEAST_WAKE = 12, 0.6


_UPRIGHT = (0.0, 0.0, 0.0)


def leans_of(state: Any) -> dict[float, tuple[float, float, float]]:
    """Of each bubble, by who it is, how far aside Drift takes it while the stream takes it a unit on: what it leaves behind lies
    along the way it came (the simulation's ``leans``)."""
    held = state.leans
    return {held[i]: held[i + 1:i + 4] for i in range(0, len(held), 4)}


def ice_wakes(state: Any, shells, clusters):
    """Those rows, from the bubbles as they are drawn: each on its own and each of a fused formation, by its radius at rest (so a
    trail starts at the smallest it is drawn and never beats with the music), though never less than ``LEAST_WAKE`` of its own
    radius: a trail as thin as a deep breath's end would lie inside the bubble for most of the music."""
    import numpy as np

    from widgets.spotify_visualizer.extruded_bubble_simulation import share_at_rest

    rest = max(share_at_rest(tuple(_own(state.parameters, "breathing")), tuple(_own(state.parameters, "small_pulse"))), LEAST_WAKE)
    records = np.asarray(state.bubbles, dtype=np.float64).reshape(-1, 8)
    steady = records[:, 3] / np.maximum(1.0 + records[:, 5], 0.05)
    rows = np.zeros((len(records), ICE_WAKE_FLOATS), np.float32)
    rows[:, 3], rows[:, 4] = steady * rest, np.mod(records[:, 6], 4096.0)
    alone = np.flatnonzero((records[:, 7] < 0.0) & (records[:, 4] > 0.0))
    rows[alone, :3], rows[alone, 5], rows[alone, 6], rows[alone, 7] = shells[:, :3], shells[:, 6], shells[:, 3], shells[:, 7] / np.maximum(steady[alone], 1e-6)
    formations = [f for f in (state.clusters[i:i + 4] for i in range(0, len(state.clusters), 4)) if int(f[0]) >= 2]
    for held, formation in zip(clusters, formations):
        for place in range(int(formation[0])):
            who = int(formation[1 + place])
            rows[who, :3], rows[who, 5], rows[who, 6] = held[4 * place:4 * place + 3], held[16 + place], held[4 * place + 3]
            rows[who, 7] = held[4 * place + 3] / max(records[who, 3], 1e-6)
    leans = leans_of(state)
    if leans and len(rows):
        rows[:, 8:11] = [leans.get(who, _UPRIGHT) for who in records[:, 6].tolist()]
    return rows[(rows[:, 3] > 0.0) & (rows[:, 5] > 0.0)]


def ice_parts(parameters) -> tuple[str, ...]:
    """The parts of the ice this scene draws ("frost", "sheet", "lumps", "dust"): one at 0 is not in the program at all."""
    from rendering.native.extruded_bubble_shelf import on_shelf

    if not bool(_own(parameters, "ice")):
        return ()
    # Ice lies on a surface in sight, and not on the sunlit shelf's, whose water is its own.
    water = _own(parameters, "light_type") == "Sunlit Surface" and not on_shelf(parameters)
    return (*(("frost",) if max(float(v) for v in _own(parameters, "frost")) > 0.0 else ()),
            *(("sheet",) if float(_own(parameters, "ice_sheet")) > 0.0 and water else ()),
            *(("lumps",) if max(float(v) for v in _own(parameters, "ice_chunks")) > 0.0 else ()),
            *(("dust",) if float(_own(parameters, "ice_dust")) > 0.0 else ()))


def ice_leads(parameters) -> bool:
    """Whether one bubble leads and the rest keep clear of it (the simulation's ``led``): where one can, and One Bubble Leads is on."""
    return bool(_own(parameters, "leader")) and ice_ordered(parameters)


def ice_ordered(parameters) -> bool:
    """Whether the scene can have the ice scene's order: ice on or in the water, and bubbles all through it."""
    return bool({"sheet", "lumps"} & {*ice_parts(parameters)}) and str(_own(parameters, "emission_geometry")) == "SCENE"


def glass_atmosphere(parameters) -> float:
    """Atmosphere as the bubbles have it: frosted glass is clear glass, whole."""
    from rendering.gl_programs.extruded_bubble_shade_glsl import EB_CLEAR_WHOLE

    own = float(_own(parameters, "atmosphere"))
    return max(own, float(EB_CLEAR_WHOLE)) if "frost" in ice_parts(parameters) else own


def ice_values(numbers: tuple, travel: float) -> dict[str, Any]:
    """The record's ice fields from the frame's numbers (none while it is off: all zero): what the drawing reads; how far the
    stream has come and how long the lumps have turned, each a steady clock; and the steps of making the frost and the
    sheet that are due (their entries' trigger)."""
    from core.extruded_ice import NUMBERS
    from rendering.gl_programs.steady_clock import steady

    held = tuple(numbers) or (0.0,) * NUMBERS
    if len(held) != NUMBERS:
        raise ValueError(f"the ice's clock gives {NUMBERS} numbers, not {len(held)}")
    drift = (*steady(travel), *steady(held[5])) if numbers else (0.0,) * 4
    return {"ice_now": held[:4], "ice_drift": drift, "frost_step": int(held[4])}


#: How unlike one another the bubbles' frost is: at a middling level some are all but clear and some frozen all round.
FROST_UNLIKE = 1.0


def ice_look(parameters) -> dict[str, Any]:
    """What the Settings decide of the ice (its programs' members, by name): each part's own, for the parts that are drawn (the
    core refuses a value no pass reads)."""
    from rendering.gl_programs.extruded_bubble_ice_sheet import SHEET_DEEP, SHEET_INNER, SHEET_PACE
    from core.settings.visualizer_paths import admit_path, direction_of

    parts, look = ice_parts(parameters), {}
    if "frost" in parts:
        colour = tuple((max(0.0, min(255.0, float(c))) / 255.0) ** 1.6 for c in list(_own(parameters, "rime_colour"))[:3])
        look.update({"frost_share": (*(float(v) for v in _own(parameters, "frost")), FROST_UNLIKE, float(_own(parameters, "rime_sparkle"))),
                     "frost_colour": (*colour, 0.0)})
    if "sheet" in parts:
        from rendering.gl_programs.extruded_bubble_scene import scene_knobs

        below = [float(v) for v in scene_knobs(parameters)["sun_below"]]         # the light's own way, not the eye's to it
        look["ice_sheet"] = (SHEET_INNER * (1.0 - float(_own(parameters, "ice_sheet"))) ** 1.5, SHEET_DEEP,
                             below[0] / max(below[1], 0.35), below[2] / max(below[1], 0.35))
        goes = direction_of(admit_path(_own(parameters, "stream_direction"), [0.0, 0.0], "stream"))             # it goes with the stream
        look["ice_sheet_way"] = (SHEET_PACE * goes[0], SHEET_PACE * goes[2], 0.0, 0.0)
    if {*parts} & {"lumps", "dust"}:                          # one block, theirs
        look["ice_chunks"] = (*(float(v) for v in _own(parameters, "ice_chunks")), 0.0, 0.0)
        look["ice_dust"] = (float(_own(parameters, "ice_dust")), 0.0, 0.0, 0.0)
    return look


def away_from_light(state: Any, knobs: dict):
    """The way each bubble of the frame is turned from the scene's light: the side its ice climbs, from the bowl over its
    bottom (``frostSettle``). A light with a place is the brightest spot of a surface that is lit all over: its ice climbs
    toward the side opposite that spot, but no farther round than ``FROST_LEAN``, also where the bubble is level with it or
    passes over it. From where the bubble passes
    the middle of the water, which it keeps for life (``IceClock.shells``), so it never turns while the bubble travels; it
    turns when the light is moved."""
    import numpy as np

    from rendering.gl_programs.extruded_bubble_frost import FROST_LEAN

    records = np.asarray(state.bubbles, dtype=np.float64).reshape(-1, 8)
    if not _positional(knobs):
        away = np.broadcast_to(-np.asarray(knobs["spec_dir"], dtype=np.float64), (len(records), 3))
    else:
        ways = np.asarray(state.ice_ways, dtype=np.float64).reshape(-1, 4)[:, :3] if state.ice_ways else records[:, :3]
        spot = np.asarray(knobs["light_source"], dtype=np.float64)
        up, away = (1.0 if spot[1] >= 0.0 else -1.0), ways - spot
        aside = np.hypot(away[:, 0], away[:, 2])
        lean = np.minimum(np.arctan2(aside, np.maximum(-up * away[:, 1], 0.0)), FROST_LEAN)
        away *= (np.sin(lean) / np.maximum(aside, 1e-6))[:, None]
        away[:, 1] = -up * np.cos(lean)
    return (away / np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-6)).astype(np.float32)


def grown_on_the_way(state: Any, parameters):
    """How much of the frost the passage opens each bubble has by now (0 to 1): all of it with Grows On The Way at 0; with it at
    1 none where the bubble set out, and more the farther it has come (``IceClock.shells``)."""
    import numpy as np

    count = len(state.bubbles) // 8
    if not state.ice_ways:
        return np.ones(count, dtype=np.float32)
    grown = np.asarray(state.ice_ways, dtype=np.float64).reshape(-1, 4)[:, 3]
    return (1.0 - float(_own(parameters, "frost_grows")) * (1.0 - grown)).astype(np.float32)


def surface_opacity(state: Any, shells, clusters) -> tuple:
    """The rows as the glass's draws read them: a bubble that dissolves at the surface stands whole, but for what the drawing
    itself takes from it, and its opacity carries in whole pairs how much of it is gone (``DISSOLVE_STEPS``); every other row
    is as it is. All else that asks a bubble's opacity (its tail, its dust, its glint in others) has the fade."""
    import numpy as np

    from rendering.gl_programs.extruded_bubble_glass_glsl import DISSOLVE_STEPS

    if not state.dissolved or not any(state.dissolved):
        return shells, clusters
    records, gone = np.asarray(state.bubbles, dtype=np.float64).reshape(-1, 8), np.asarray(state.dissolved, dtype=np.float64)

    def held(opacity, slots):
        """``opacity``: a row's own; ``slots``: whose it is."""
        fades, far = records[slots, 4], gone[slots]
        steps = np.clip(np.rint(far * DISSOLVE_STEPS), 1, DISSOLVE_STEPS)
        return np.where((far > 0.0) & (fades > 0.0), np.minimum(opacity / np.maximum(fades, 1e-6), 1.0) + 2.0 * steps, opacity)

    alone = np.flatnonzero((records[:, 7] < 0.0) & (records[:, 4] > 0.0))[:len(shells)]
    shells, clusters = shells.copy(), clusters.copy()
    shells[:, 6] = held(shells[:, 6], alone)
    row = 0
    for i in range(0, len(state.clusters), 4):
        count = int(state.clusters[i])
        if count < 2 or row >= len(clusters):
            continue
        slots = np.asarray(state.clusters[i + 1:i + 1 + count], dtype=int)
        clusters[row, 16:16 + count] = held(clusters[row, 16:16 + count], slots)
        row += 1
    return shells, clusters


def state_values(state: Any, geometry: dict) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, bytes]]:
    """The frame's state members by program, its counts (the draws' instances, the near layer's gate, each drift
    family's capacity, output offset, carry and groups) and its instance streams' float32 rows (each truncated to its
    buffer's capacity, as ``_Instances.upload``). ``geometry``: the drawn card's (``card_geometry``), which the
    camera's pose is seen through (its aspect and aperture, the light's pixel on screen)."""
    import numpy as np

    from rendering.gl_programs.extruded_bubble_scene import (
        SPECKS_FULL, bubble_instances, cluster_instances, glint_proxies, ray_motion, ray_strength, screen_streak,
        speck_amount, wake_instances)
    from rendering.gl_programs.extruded_bubble_ice_lumps import FREE_BUBBLES, WAKE_GRAINS
    from rendering.gl_programs.steady_clock import steady
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations import extruded_bubble as eb
    from rendering.quick.visualizer.implementations.extruded_bubble_drift_solver import drift_layout
    from rendering.native.extruded_bubble_shelf import on_shelf, surface_fields, surface_travel
    from widgets.spotify_visualizer.extruded_bubble_geometry import scene_source_face_weights, stream_basis
    from widgets.spotify_visualizer.extruded_bubble_material_paths import chain_draw_count

    parameters = state.parameters
    scene = _scene(parameters)
    knobs = scene["knobs"]
    floats = eb._floats
    # Where frost is drawn a row says which way its shells are turned from the light, how much of their frost they have by now, and
    # how far their joins have frozen.
    iced = set(ice_parts(parameters))
    away = np.column_stack((away_from_light(state, knobs), grown_on_the_way(state, parameters))) if "frost" in iced else None
    shells = bubble_instances(state.bubbles, away)
    clusters = cluster_instances(state.bubbles, state.clusters, away, state.ice_joins)
    pose, view_pose, speck_pose, tan = _pose_values(parameters, scene, geometry)
    wakes = came = wake_instances(state.wakes)
    if on_shelf(parameters):
        shells, clusters, wakes = _held_small(parameters, geometry, pose, shells, clusters, wakes)
    elif iced & {"sheet", "lumps"}:                          # no bubble of the ice scene fills the view (operator, 23 Dec)
        shells, clusters, wakes = _held_small(parameters, geometry, pose, shells, clusters, wakes, pale=False)
    rows = {"shells": shells[:eb._SHELL_CAPACITY],
            "wakes": wakes[:eb.MAX_BUBBLES * 2],
            "soft_tails": soft_tails(came, wakes, scene["soft_tails"], state.stream, leans_of(state))[:eb.MAX_BUBBLES * 2],
            "clusters": clusters[:eb._CLUSTER_CAPACITY],
            "proxies": glint_proxies(shells, knobs["sun_below"], float(knobs["proxy_power"]),
                                     light_source=(knobs["light_source"] if _positional(knobs) else None)
                                     )[:eb._SHELL_CAPACITY]}
    rows["lantern_glass"] = lantern_glass(rows["shells"], rows["clusters"]) if state.lanterns else np.empty((0, 4), np.float32)
    rows["ice_wakes"] = ice_wakes(state, shells, clusters)[:eb.MAX_BUBBLES] if "dust" in iced else np.empty((0, ICE_WAKE_FLOATS), np.float32)
    drawn_shells, drawn_clusters = surface_opacity(state, rows["shells"], rows["clusters"])
    streams = {name: np.ascontiguousarray(r, dtype=np.float32).tobytes() for name, r in {**rows, "shells": drawn_shells, "clusters": drawn_clusters}.items()}
    streams["ice_course"] = (state.ice_course or _still_course()) if iced & {"lumps", "dust"} else b""
    shell_count, cluster_count, wake_count = len(rows["shells"]), len(rows["clusters"]), len(rows["wakes"])

    # The drift layout the draws read (``drift_layout``: every live family, chain rows first).
    families = tuple(state.drift_families)
    layout = drift_layout(families)
    material = bool(families)
    drift = {"uChainDriftEnabled": int(material and "chains" in layout),
             "uSnowDriftOffset": layout["snow"] + 1 if material and "snow" in layout else 0,
             "uSpeckDriftOffset": layout["specks"] + 1 if material and "specks" in layout else 0}

    flicker, reach = ray_motion(parameters, state.rays, state.sustain)
    stream = floats(state.stream)
    dust_across, _depth = stream_basis(stream)
    common = {"uTime": steady(state.motion_phase), "uSurfaceTravel": steady(surface_travel(parameters, state)),
              "uRays": float(ray_strength(parameters, state.rays)) * float(knobs["light_strength"]),
              "uFanReach": float(float(knobs.get("fan_reach", 0.6)) * reach), "uStreak": floats(screen_streak(state.stream)),
              "uDustAlong": stream, "uDustAcross": dust_across}
    leaders = sorted((tuple(float(v) for v in row[:4]) for row in shells if row[3] > 0.0), key=lambda b: -b[3])[:4]
    leaders += [(0.0, 0.0, 0.0, 0.0)] * (4 - len(leaders))
    shafts = {"uFlicker": flicker, "uShimmer": steady(state.shimmer),
              "uParticleAtten": max(0.0, min(0.08, 0.08 * float(state.emission))),
              **{f"uBlock{i}": bubble for i, bubble in enumerate(leaders)}}

    chain_fill, snow_fill, fizz_fill = eb._procedural_fill(parameters, eb.chain_drive(state), state.emission)
    idle = eb._idle_activity(state.level)
    beads = chain_draw_count(chain_fill, parameter(parameters, "extruded_bubble_bead_chains")) * eb._BEADS_PER_CHAIN
    snow = math.ceil(snow_fill)
    fizz_per = math.ceil(max(fizz_fill, scene["trail_fizz"]))
    across, depth_axis = stream_basis(stream)
    faces = floats(scene_source_face_weights(scene["path"][:3], stream))
    bead_values = {
        **drift, "uStreamAcross": across, "uStreamDepth": depth_axis, "uStreamWorld": stream, "uSceneFaces": faces,
        "uBeadCount": beads,
        "uBeadSize": float(parameter(parameters, "extruded_bubble_bead_size"))
        * (0.9 + 0.2 * max(0.0, min(1.0, float(state.level)))),
        "uChainFill": chain_fill, "uChainActivity": float(state.chain_activity), "uSnowFill": snow_fill,
        "uFizzFill": fizz_fill, "uBeadTravel": steady(eb._BEAD_CLIMB * float(state.microbubble_travel)),
        "uSnowDrift": steady(eb._SNOW_CARRY * float(state.particle_travel)), "uSnowCount": snow, "uFizzPer": fizz_per,
        "uWakeCount": wake_count, "uTrailTime": steady(state.motion_phase)}
    share, brightness = speck_amount(state.emission)
    glow_react = max(0.0, min(1.0, float(parameter(parameters, "extruded_bubble_particle_glow_reactivity"))))
    glow = 1.0 + glow_react * (0.50 * float(state.rays) + 0.20 * float(state.flash))
    specks = round(SPECKS_FULL * share * scene["detail"].particles)
    speck_values = {
        **drift, "uSpecks": brightness, "uSpeckBloom": float(knobs["speck_bloom"]) * glow,
        "uParticleActivity": idle, "uParticleRadiusShare": 0.25 + 0.75 * idle, "uStreamWorld": stream,
        "uStreamAcross": across, "uSpeckTravel": steady(eb._SPECK_CARRY * float(state.particle_travel)), "uSceneFaces": faces}

    values: dict[str, dict[str, Any]] = {}
    for program in PROGRAMS:
        members = block_members(program)
        mine = {} if program == "blur" else {**common, **pose}
        if program in (*_GLASS, "trails"):
            mine.update(view_pose)
        mine.update({"shafts": shafts, "beads": bead_values, "specks": {**speck_pose, **speck_values},
                     "trails": {"uTrailTime": steady(state.motion_phase)}}.get(program, {}))
        values[program] = {m: v for m, v in mine.items() if m in members and m in STATE_MEMBERS[program]}
    habitat = {**common, **view_pose, "uKelpSway": kelp_sway(state), "uKelpCurrent": kelp_current(parameters, state)}
    values[HABITAT] = {m: habitat[m] for m in STATE_MEMBERS[HABITAT]}

    near = bool(shell_count or cluster_count)
    # Clear glass has no such layer (``settings_values``); frost's twigs reach past what is asked here.
    if near and glass_atmosphere(parameters) <= 0.0 and "frost" not in iced:
        card = geometry.get("card_size", geometry["size"])
        near = near_layer_holds(rows["shells"], rows["clusters"], pose, tan, knobs,
                                eb._near_spread(eb._optical_height(parameters, geometry["aperture"], *card)))
    counts: dict[str, Any] = {
        "speck_count": int(specks), "bead_instances": int(beads + snow + wake_count * fizz_per),
        "trail_instances": int(wake_count) if scene["trails"] > 0.0 and scene["trail_opacity"] > 0.0 else 0,
        "soft_tail_instances": len(rows["soft_tails"]), "near_layer": int(near), "kelp_layout": kelp_layout(parameters),
        **lantern_values(state.lanterns, len(rows["lantern_glass"])), **ice_values(state.ice, float(state.travel)),
        "ice_wake_grains": (FREE_BUBBLES + len(rows["ice_wakes"]) * WAKE_GRAINS) if "dust" in iced else 0, **surface_fields(parameters, state)}
    by_name = {family.family: family for family in families}
    from widgets.spotify_visualizer.extruded_bubble_drift_log import FAMILIES

    for family in FAMILIES:
        descriptor = by_name.get(family)
        capacity = int(descriptor.capacity) if descriptor is not None else 0
        counts[f"{family}_capacity"] = capacity
        counts[f"{family}_out_offset"] = int(layout.get(family, 0))
        counts[f"{family}_carry"] = float(descriptor.carry) if descriptor is not None else 0.0
        counts[f"{family}_groups"] = capacity if family == "chains" else -(-capacity // 256)
    return values, counts, streams


# ----------------------------------------------------------------------------------------------- the settings

def card_geometry(presentation: Any, scaled: bool = False) -> dict:
    """What the card decides of the frame: the oriented content's device pixels, the framed aperture, the scene
    target's allocation (bucketed; a scaled scene's is exact, ABI 85) and the shafts' half resolution (``render``'s
    ``item_pixel_rect``, ``framed_aperture_scale``, ``SceneTarget.allocation``, ``_ShaftTargets.size``). ``scaled`` (the whole-scene
    upscale, ``extruded_bubble_upscale``): the scene's pixels are the scaled scene's, and ``card_size`` keeps the card's
    (its aspect); without it the dict is exactly as before."""
    from dataclasses import replace

    from rendering.native.scene_targets import bucket_pixels as _bucket
    from rendering.quick.visualizer.native_route import waveform_card_size
    from widgets.spotify_visualizer.presentation_geometry import framed_aperture_scale

    width, height = waveform_card_size(presentation)
    # The aperture of the frame the Python renderer draws in (``orient_visualizer_scene_frame``: the logical viewport
    # extent, unturned). The physical extent under an odd quarter turn zoomed the native scene by the card's aspect.
    if presentation.content_rotation_quarters & 1:
        presentation = replace(presentation, viewport_extent=presentation.logical_viewport_extent,
                               content_rotation_quarters=0)
    aperture = framed_aperture_scale(presentation)
    if scaled:
        from rendering.native.extruded_bubble_upscale import scaled_size

        sw, sh = scaled_size(width, height)
        return {"size": (sw, sh), "aperture": aperture, "allocation": (sw, sh),
                "shafts": (max(1, sw // 2), max(1, sh // 2)), "card_size": (width, height),
                "card_allocation": (_bucket(width), _bucket(height))}
    return {"size": (width, height), "aperture": aperture,
            "allocation": (_bucket(width), _bucket(height)), "shafts": (max(1, width // 2), max(1, height // 2))}


def settings_values(parameters, geometry: dict) -> dict[str, Any]:
    """The route's settings by name (``<program>_<member>``, ``<program>_<member>@<pass>``, the post steps' own)."""
    from rendering.gl_programs.scene3d_defocus import DEFOCUS_TAPS
    from rendering.gl_programs.scene3d_probe import scene3d_probe_face_rotation, scene3d_probe_projection
    from rendering.gl_programs.extruded_bubble_scene import camera
    from rendering.native.extruded_bubble_shelf import CHAINS_RISE_IN, ledge, ledge_edge, on_shelf, surface_way
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations import extruded_bubble as eb
    from widgets.spotify_visualizer.extruded_bubble_geometry import WORLD_CENTER, WORLD_HALF, WORLD_UNIT

    scene = _scene(parameters)
    shelf = on_shelf(parameters)
    floats = eb._floats
    width, height = geometry["size"]
    aperture = geometry["aperture"]
    optical = eb._optical_height(parameters, aperture, width, height)
    # The lens alone (``parameter_camera``'s tangents and projection read no pose): the pose members below are the
    # record's (``_pose_values``) and are left out of the settings, so the axes and eye here are placeholders.
    card_w, card_h = geometry.get("card_size", geometry["size"])   # a scaled scene keeps the card's aspect
    view_to_world, world_to_view, tan, projection = camera(
        0.0, 0.0, card_w / card_h, fov_y_degrees=float(parameter(parameters, "extruded_bubble_camera_fov")),
        aperture_scale=aperture)
    eye = (0.0, 0.0, 0.0)
    knobs = scene["knobs"]
    probe_size = eb._PROBE_SIZE[scene["detail"].name]
    probe_levels = int(math.log2(probe_size)) + 1
    pixel = 2.0 * tan[1] / height
    # P2.3: under the whole-scene upscale the specks, the glass, the trails and the near layer draw on the card at its
    # size, so their pixels are the card's; the opaque scene's stay the scaled scene's (without it the two are one).
    card_pixel = 2.0 * tan[1] / card_h
    card_optical = eb._optical_height(parameters, aperture, card_w, card_h)
    card_allocation = geometry.get("card_allocation", geometry["allocation"])
    shift = tuple(float(v) for v in eb.LENS_SHIFT)      # the Python owner's (zero in the product)
    values ={program: _defaults(program) for program in PROGRAMS}

    def put(program: str, given: dict) -> None:
        held = values[program]
        for name, value in given.items():
            if name in held:
                held[name] = value

    put("beads", {"uDriftFadeOut": 0.0})
    put("specks", {"uDriftFadeOut": 0.0})
    common = eb._common({**knobs, "fan_reach": float(knobs.get("fan_reach", 0.6))}, view_to_world=view_to_world,
                        eye=eye, tan=tan, time=0.0, surface_travel=0.0, rays=0.0, streak=(0.0, 1.0))
    axis = tuple(0.5 * (s + e) for s, e in zip(scene["source"], scene["end"]))
    common.update({"uDustBands": (float(knobs["band_freq"]), float(WORLD_UNIT), float(knobs["band_gather"])),
                   "uEmberBand": (*axis, float(knobs.get("ember_band", 0.0))), "uLightPlace": knobs["light_place"],
                   # The ledge's own water is wavelets whatever the style: what mirrors it sees the same.
                   "uWavelets": float(shelf or _own(parameters, "surface_style") == "Wavelets"),
                   "uSurfaceWay": surface_way(parameters) if _kelp(parameters, "") else (0.0, 0.0),
                   "uMurk": float(_own(parameters, "murk")),
                   "uPositionalLight": 1.0 if _positional(knobs) else 0.0})
    for program in PROGRAMS:
        if program != "blur":
            put(program, common)
    put("shafts", {"uLensShift": shift, "uRaySource": floats(knobs["ray_source"]), "uRayEnd": floats(knobs["ray_end"]),
                   "uLightFaces": floats(knobs["scene_light"]["faces"]),
                   "uLightTravel": floats(knobs["scene_light"]["travel"]),
                   "uLightAxis": floats(knobs["scene_light"]["axis"]),
                   "uLightReach": floats(knobs["scene_light"]["reach"])})
    view = {"uProjection": floats(projection), "uPixel": card_pixel, "uPixelSize": card_pixel,
            "uFrameSize": (float(card_w), float(card_h)), "uProbeLevels": float(probe_levels), "uLensShift": shift}
    near_coc, near_max = 22.0 * card_optical / 941.0, eb._near_spread(card_optical)
    scene_coc = 22.0 * optical / 941.0                   # the kelp drawn in the scene
    for program in _GLASS:
        put(program, {**view, **eb._glass(knobs, program in ("near", "near_clusters")), "uNearCoc": near_coc,
                      "uNearMax": near_max,
                      "uAtmosphere": glass_atmosphere(parameters), "uOpenSun": float(shelf)})
    put("trails", {**view, "uTrailOpacity": scene["trail_opacity"], "uFocus": float(knobs.get("focus", 4.2)), "uAperture": float(knobs.get("aperture", 3.0)),
                   "uNearCoc": near_coc, "uNearMax": near_max})
    spread = float(parameter(parameters, "extruded_bubble_particle_spread"))
    put("beads", {"uWorldCenter": WORLD_CENTER, "uWorldHalf": WORLD_HALF, "uStreamSource": scene["source"],
                  "uStreamEnd": scene["end"], "uParticleSpread": spread, "uSceneEmission": scene["scene_emission"],
                  "uBeadsPerChain": eb._BEADS_PER_CHAIN,
                  "uBeadScatter": float(parameter(parameters, "extruded_bubble_bead_scatter")),
                  "uStreamWander": float(_own(parameters, "stream_wander")),
                  "uBirthFloor": (*ledge(parameters), CHAINS_RISE_IN) if shelf else (0.0, 0.0, 0.0, 0.0),
                  "uBirthEdge": ledge_edge(parameters), "uBeadsUnderIce": beads_under_ice(parameters, tan[1]),
                  "uStreamLanes": float(knobs.get("stream_lanes", 0.0)),
                  "uLaneCount": float(_own(parameters, "lane_count")), "uTrailFizz": scene["trail_fizz"]})
    for program in ("trails", "beads"):
        put(program, {"uTrails": scene["trails"]})
    put("specks", {"uRowMajor": 0, "uProjection": floats(projection),
                   "uPixel": card_pixel, "uParticleLighting": 1.0, "uSpeckWarm": floats(knobs["speck_warm"]),
                   "uWorldCenter": WORLD_CENTER, "uWorldHalf": WORLD_HALF, "uWorldUnit": WORLD_UNIT,
                   "uParticleSpread": spread, "uSceneEmission": scene["scene_emission"],
                   "uSpeckSource": scene["source"], "uSpeckEnd": scene["end"],
                   "uWarmShare": float(knobs["warm_share"]),
                   "uClouds": (float(knobs["cloud_contrast"]), float(knobs["cloud_floor"]),
                               float(knobs["cloud_glow"])),
                   "uBandFreq": float(knobs["band_freq"]), "uBandGather": float(knobs["band_gather"]),
                   "uSpeckSize": float(knobs["speck_size"])})
    put("proxies", {"uSpecks": 1.0, "uSpeckBloom": 0.0, "uParticleActivity": 1.0, "uParticleLighting": 0.0,
                    "uParticleRadiusShare": 1.0, "uSpeckWarm": floats(knobs["light"]), "uRowMajor": 1,
                    "uPixel": 2.0 / probe_size})
    put("probe_backdrop", {"uTan": (1.0, 1.0), "uLensShift": (0.0, 0.0), "uProbeMode": 1.0,
                           "uFrameSize": (float(probe_size), float(probe_size)), "uCardHeight": float(probe_size)})
    put("backdrop", {"uLensShift": shift, "uFrameSize": (float(width), float(height)), "uCardHeight": float(card_h),
                     "uShaftContentPx": floats(geometry["shafts"])})
    allocation = (float(card_allocation[0]), float(card_allocation[1]))
    for program in (*_GLASS, "trails"):
        put(program, {"uTargetSize": allocation})

    habitat = bool(_kelp(parameters, ""))
    if habitat:
        values[HABITAT] = _defaults(HABITAT)
        put(HABITAT, {**common, "uProjection": floats(projection), "uFrameSize": (float(width), float(height)),
                      "uShaftContentPx": floats(geometry["shafts"]),
                      "uKelpLens": (float(knobs.get("focus", 4.2)), float(knobs.get("aperture", 3.0)), 0.6 * scene_coc),
                      **_kelp_look(parameters, knobs)})

    # Each pass's own: the cube faces' views and the blur's directions (scoped; the unscoped member is no pass's).
    scoped: dict[str, Any] = {}
    # The nearest kelp draws with the glass, on the card (P2.3); the shelf's program has no such pass.
    if habitat and not shelf and (card_w, card_h) != (width, height):
        scoped[f"{member_name(HABITAT, 'uFrameSize')}@kelp_near"] = (float(card_w), float(card_h))
        scoped[f"{member_name(HABITAT, 'uKelpLens')}@kelp_near"] = (
            float(knobs.get("focus", 4.2)), float(knobs.get("aperture", 3.0)), 0.6 * near_coc)
    # The water a lump moves bends the scene by so many of its own pixels, and under an upscaler it stands in the scaled one:
    # with the card's its bend was half as strong again, and a bright place of the floe behind a lump showed twice (26 Dec).
    if "lumps" in ice_parts(parameters) and (card_w, card_h) != (width, height):
        scoped[f"{member_name('specks', 'uPixel')}@ice_troughs"] = pixel
    face_projection = floats(scene3d_probe_projection(0.05, 200.0))
    for face in range(6):
        rotation = floats(scene3d_probe_face_rotation(face))
        scoped[f"{member_name('probe_backdrop', 'uViewToWorld')}@{FACE_PASSES[face]}"] = rotation
        scoped[f"{member_name('proxies', 'uWorldToView')}@{PROXY_PASSES[face]}"] = rotation
        scoped[f"{member_name('proxies', 'uProjection')}@{PROXY_PASSES[face]}"] = face_projection
    # The march's grain needs the whole blur; the placed shafts have none, and their streaks are a pixel or two wide.
    reach = 0.3 if knobs["light_place"][3] > 0.0 else 1.0
    for name, step in zip(BLUR_PASSES, ((reach, 0.0), (0.0, reach))):
        scoped[f"{member_name('blur', 'uStep')}@{name}"] = step
    for program, member in (("probe_backdrop", "uViewToWorld"), ("proxies", "uWorldToView"),
                            ("proxies", "uProjection"), ("blur", "uStep")):
        values[program].pop(member, None)

    out: dict[str, Any] = {}
    if habitat:
        from rendering.native.extruded_bubble_shelf import shelf_values

        out.update(kelp_layout_values(parameters), **kelp_counts(parameters), **shelf_values(parameters))
    if bool(_own(parameters, "lanterns")):
        out.update(lantern_look(parameters))
    if ice_parts(parameters):
        out.update(ice_look(parameters))
    # Bubbles with Atmosphere soften by themselves: their program has no near layer to fill.
    clear = glass_atmosphere(parameters) > 0.0
    for program in values:
        if clear and program in SAME_STATE:
            continue
        for member, value in values[program].items():
            if member not in STATE_MEMBERS[program]:
                out[member_name(program, member)] = _plain(value)
    out.update({name: _plain(value) for name, value in scoped.items()})
    # The gather spreads the widest circle still drawn, not the whole lens budget: a near shell has faded out by
    # EB_LENS_FADE's end, and a budget twice that read every mid circle (16-36 px at 4K) from 16 px texels, the
    # operator's "low detail bubble" (30 Nov). The same taps from 8 px texels halve the error at those circles.
    from rendering.gl_programs.extruded_bubble_program import EB_LENS_FADE
    gather = near_max * EB_LENS_FADE[1]
    tap_area = math.pi * gather * gather / DEFOCUS_TAPS
    out.update({"u_bloom_strength": float(eb._BLOOM), "u_hdr_exposure": 1.0,
                PROBE_DEEPEST: probe_deepest(probe_levels, glass_atmosphere(parameters))})
    if not clear:
        out.update({"u_defocus_radius": float(gather), "u_defocus_highlight": _HIGHLIGHT,
                    "u_defocus_level": max(int(math.floor(math.log2(max(math.sqrt(tap_area), 1.0)))), 0)})
    return out


def probe_deepest(levels: int, atmosphere: float) -> int:
    """The deepest level of the probe the glass reads. The clear glass (whole from ``EB_CLEAR_WHOLE``: ``shadeBubble``
    returns before the first look) reads its skin at ``uProbeLevels - 5`` and its specks at 3; the first look's cone
    widens to the last level."""
    from rendering.gl_programs.extruded_bubble_shade_glsl import EB_CLEAR_WHOLE

    if atmosphere < EB_CLEAR_WHOLE:
        return levels - 1
    return max(min(levels - 1, 3), levels - 5, 0)


def _kelp_look(parameters, knobs: dict) -> dict[str, Any]:
    """The habitat's own members the Settings decide: its light (the bright window in the surface over the valley, or the
    deep scene's emitter), the current's way and the leaves' look."""
    below = knobs["sun_below"]
    if _positional(knobs):
        light = tuple(float(v) for v in knobs.get("light_seen", knobs["light_source"]))
    else:
        rise = (float(knobs["surface"]) + 2.0) / max(float(below[1]), 0.2)
        light = tuple(float(v) * rise for v in below)
    colour = [max(0.0, min(255.0, float(c))) / 255.0 for c in list(_kelp(parameters, "_colour"))[:3]]
    from rendering.gl_programs.extruded_bubble_light_grid import PLACE_RISE
    from rendering.native.extruded_bubble_shelf import current_way, on_shelf, shelf_density
    from widgets.spotify_visualizer.extruded_bubble_geometry import WATER_SURFACE_Y

    shelf = on_shelf(parameters)
    density = shelf_density(parameters) if shelf else float(_kelp(parameters, "_density"))
    # Its rays meet over the same window: a fixed light's own, so shadow and ray agree at any Opening Width. A deep light
    # has no window (its surface lies far above): the grid stands over the emitter, as high as it always does.
    place = (tuple(knobs["light_place"][:3]) if knobs["light_place"][3] > 0.0
             else (light[0], min(float(knobs["surface"]), float(WATER_SURFACE_Y)) + PLACE_RISE, light[2]))
    return {"uKelpLight": light, "uKelpPlace": place, "uKelpAlong": current_way(parameters), "uKelpColour": tuple(colour),
            "uKelpGlow": float(_kelp(parameters, "_glow")),
            "uKelpLeaf": float(_kelp(parameters, "_leaf_size")),
            "uKelpNear": 1.0 if kelp_blurs(parameters) else 0.0,
            "uKelpStems": kelp_counts(parameters)["kelp_stems"],
            "uKelpDensity": max(0.0, min(1.0, density))}


def _plain(value: Any) -> Any:
    """A value as JSON numbers (tuples of floats, ints kept)."""
    if isinstance(value, (bool, int)):
        return int(value)
    if isinstance(value, float) or hasattr(value, "__float__") and not hasattr(value, "__len__"):
        return float(value)
    return tuple(_plain(v) for v in value)


def _settings_of(parameters, geometry_key: tuple, _lens_shift: tuple) -> dict:
    return settings_values(parameters, dict(geometry_key))


_settings = _ReadMemo(_settings_of)
_geometries = _ByIdentity(lambda presentation: card_geometry(presentation))
_scaled_geometries = _ByIdentity(lambda presentation: card_geometry(presentation, scaled=True))


def drawn_geometry(presentation: Any, scaled: bool = False) -> dict:
    """``card_geometry`` of the drawn card, kept while the presentation is the same (the route asks every frame:
    its settings and its record; one entry per card drawing at once)."""
    return (_scaled_geometries if scaled else _geometries)(presentation)


def scene_geometry(snapshot: Any) -> dict:
    """The drawn snapshot's scene geometry: scaled while its Render Method is DLSS (``scene3d_render_method``), the
    one choice its settings, its record and its target sizes all read."""
    from rendering.native.extruded_bubble_upscale import upscale_on

    return drawn_geometry(snapshot.presentation, upscale_on(snapshot.logical.mode_state.parameters))


def settings(snapshot: Any, card: dict) -> dict:
    """The route's settings function (``GENERIC_MODE_SETTINGS``): computed once per change of a parameter it reads,
    the card or the lens shift (never per frame: a moving camera, the floor follower read none)."""
    geometry = scene_geometry(snapshot)
    from rendering.quick.visualizer.implementations.extruded_bubble import LENS_SHIFT

    return _settings(snapshot.logical.mode_state.parameters, tuple(sorted(geometry.items())), tuple(LENS_SHIFT))


__all__ = ["BLUR_PASSES", "FACE_PASSES", "PROXY_PASSES", "STATE_MEMBERS", "block_members", "card_geometry",
           "drawn_geometry", "scene_geometry", "settings", "settings_values", "state_fields", "state_values"]
