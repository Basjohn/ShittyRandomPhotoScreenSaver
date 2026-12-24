"""Neon Lake's native values (Current_Plan.md N5.5, "The port": worker record and settings; persisted id
``shockwave_grid``): every block member its three programs (basin, skyline, sky) draw with, as the Python renderer sets
it (``QuickShockwaveGridRenderer.render``), split by what decides it:

- ``state_values``: what follows the frame (the events and their count, the bars, the mid-band mean and beat pulse,
  the music drive, the camera's pose with its terrain-floor eye, the Sun or Moon placement on its orbit, the beat-star
  cells, the clocks, the idle swell, the reaction's drives and its off flag), the
  route's record (``core.visualizer_engine.shockwave_grid_native_schema``), each member named for its program
  (``member_name``), plus the record's own fields (``record_fields``: the events stream, the shaft light, the skips);
- ``settings_values``: what the Settings and the card decide (every other member, at the renderer's value or its
  block's initial value where the renderer never sets it), the route's settings, read once per change of a parameter
  they read or of the card (``settings``).

The members the renderer flips between draws of one program (``VARIANT_MEMBERS``: ``uPass``, ``uMarks``,
``uDepthOnly``, ``uSkyPass``) are neither: each native pass is compiled with its own value (the program's variants).

The arithmetic is the mode module's own: its binders (``bind_wave``, ``bind_reaction``, ``bind_celestial``) write
into plain dicts here and its module's helpers are called, never copied. The Python renderer keeps each program's
values between frames and leaves an array's tail as an earlier frame left it (``_set_array``); the tails past the
live count are never read (the shaders loop to ``uBarCount``, ``uBeatStarCount``), so here they are zero.
"""
from __future__ import annotations

import math
import struct
import zlib
from functools import lru_cache
from typing import Any

import numpy as np

from rendering.gl_programs.steady_clock import steady

#: The programs, in the order of a frame.
PROGRAMS = ("sky", "basin", "skyline")
#: The per-draw flips, each a compile-time variant of the native pass (never a record or settings value).
VARIANT_MEMBERS = frozenset({"uPass", "uMarks", "uDepthOnly", "uSkyPass"})
_POSE = frozenset({"uEye", "uRight", "uUp", "uBack"})
_CELESTIAL_TIME = frozenset({"uBodyPosition", "uBodySize", "uSkyClock"})
_REACTION_STATE = frozenset({"uReaction", "uReactionBands", "uReactionPhase", "uReactionForms", "uReactionDrives",
                             "uEventCount"})
#: The members a program's frame state decides (the record's), by program: every other member is a setting.
STATE_MEMBERS: dict[str, frozenset] = {
    "basin": _POSE | _CELESTIAL_TIME | _REACTION_STATE | {
        "uIdle", "uBarCount", "uBars", "uGlintLight", "uWaterReact", "uTime", "uWaterTime",
        "uTraceCount", "uTraceHeads", "uTraceDepths", "uSwell", "uSwellRings", "uSwellFronts", "uRayLight", "uRayFan", "uRayColour"},
    "skyline": _POSE | _REACTION_STATE | {"uMidband", "uRidgeLight"},
    "sky": _POSE | _CELESTIAL_TIME | {"uMidband", "uBeatPulse", "uBeatStarCount", "uBeatStarCells"},
}
#: How fast Separate Beams come and go: a new set of them every 22 s, each easing into the next; a whole number of the
#: drift's rounds (``neon_rays.BEAM_SETS``) in one round of the shaders' clock (``steady_clock``).
SHAFT_DRIFT = 185.0 / 4096.0
#: How the rays fall off with their way from the light at full Separate Beams (``uThrow``; 1: the plain mean of the way).
BEAM_THROW = 0.55
#: Where an eclipse's rays run out from: this far from its middle toward its lit side, in radii.
ECLIPSE_LIGHT = 0.42
#: How much more the rays light at a full sea (Water Swell): what a high hill or a wave's far side takes from them, the music gives.
RAY_LIFT = 0.36
_NUMBERS = {"float": 1, "int": 1, "uint": 1, "bool": 1, "vec2": 2, "vec3": 3, "vec4": 4, "mat3": 9, "mat4": 16}
_INTEGER = ("int", "uint", "bool")


def block_layout(program: str):
    """The program's pass block (``neon_lake_basin_program``'s ``NeonBasin``, ``NeonSkyline``, ``NeonSky``)."""
    from rendering.gl_programs.neon_lake_basin_program import NEON_BLOCK, NEON_SKY_BLOCK, NEON_SKYLINE_BLOCK

    return {"basin": NEON_BLOCK, "skyline": NEON_SKYLINE_BLOCK, "sky": NEON_SKY_BLOCK}[program]


def member_name(program: str, member: str) -> str:
    """A block member's name in a program's native text, the record or settings field that fills it
    (``member_name("basin", "uEye")`` -> ``basin_u_eye``; the rule's owner is Waveform's, as Extruded Bubble's)."""
    from rendering.native.extruded_bubble_shaders import member_name as named

    return named(program, member)


def member_type(glsl_type: str) -> tuple[str, int]:
    """(element type, elements) of a block member's GLSL type (``float[64]`` -> (``float``, 64))."""
    if "[" in glsl_type:
        base, count = glsl_type[:-1].split("[")
        return base, int(count)
    return glsl_type, 1


def member_numbers(glsl_type: str) -> int:
    """The numbers a member takes (every element's components)."""
    base, count = member_type(glsl_type)
    return _NUMBERS[base] * count


def block_members(program: str) -> dict[str, str]:
    """The program's block members (unprefixed) -> GLSL type: the core's own and the variants left out."""
    from rendering.native.mode import MODE_CORE_MEMBERS

    return {name: kind for name, kind in block_layout(program).fields
            if name not in MODE_CORE_MEMBERS and name not in VARIANT_MEMBERS}


def state_fields() -> tuple[tuple[str, str, str], ...]:
    """(record field, program, member) of every state member a program's block declares, in program order."""
    out = []
    for program in PROGRAMS:
        out += [(member_name(program, m), program, m) for m in block_members(program) if m in STATE_MEMBERS[program]]
    return tuple(out)


def _defaults(program: str) -> dict[str, Any]:
    """Each member's value before any draw sets it (``_program_values``: ``NEON_DEFAULTS``, else zeros)."""
    from rendering.gl_programs.neon_lake_basin_program import NEON_DEFAULTS

    out: dict[str, Any] = {}
    for name, kind in block_members(program).items():
        base, _count = member_type(kind)
        zero = 0 if base in _INTEGER else 0.0
        numbers = member_numbers(kind)
        out[name] = NEON_DEFAULTS.get(name, zero if numbers == 1 else (zero,) * numbers)
    return out


def _padded(items, numbers: int) -> tuple[float, ...]:
    """``items`` (flat floats) over an array member's first numbers, the rest zero."""
    flat = tuple(float(v) for v in items)[:numbers]
    return flat + (0.0,) * (numbers - len(flat))


def _array_numbers(program: str, member: str) -> int:
    return member_numbers(block_members(program)[member])


# ------------------------------------------------------------------------------------------------- the card

def card_geometry(presentation: Any) -> dict:
    """What the card decides of the frame (the renderer's ``_view`` and its marks): the oriented content's logical
    rect (the field), the framed aperture, its device pixels and their origin, the item's physical pixels per unit
    (``basin_pixel_scale``), the frame's matrix and viewport (the shaft light's place: ``_apply_shafts``) and the scene
    target's bucketed allocation (``SceneTarget.allocation``), from the render node's frame for ``presentation``
    (``drawn_card_frame``)."""
    from rendering.gl_programs.neon_lake_basin_program import basin_pixel_scale
    from rendering.quick.scene3d.frame import item_pixel_rect, orient_visualizer_scene_frame
    from rendering.native.scene_targets import bucket_pixels as _bucket
    from rendering.quick.visualizer.framed_view import drawn_card_frame
    from widgets.spotify_visualizer.presentation_geometry import framed_aperture_scale

    frame = orient_visualizer_scene_frame(drawn_card_frame(presentation))
    x, y, width, height = item_pixel_rect(frame)
    size = (max(1, int(width)), max(1, int(height)))
    return {"field": tuple(float(v) for v in frame.logical_content_rect),
            "aperture": float(framed_aperture_scale(frame.snapshot.presentation, content=True)),
            "size": size, "allocation": (_bucket(size[0]), _bucket(size[1])), "origin": (int(x), int(y)),
            "pixel_scale": float(basin_pixel_scale(frame.matrix_values, frame.viewport)),
            "matrix": tuple(float(v) for v in frame.matrix_values),
            "viewport": tuple(int(v) for v in frame.viewport)}


def _view(parameters, geometry: dict):
    """The renderer's camera (``_view``: ``basin_view`` on the card's field at its framed aperture)."""
    from rendering.gl_programs.neon_lake_basin_program import basin_view

    return basin_view(parameters, geometry["field"], aperture_scale=geometry["aperture"])


def _terrain_place(terrain) -> dict:
    """The terrain adoption's members (``_adopt_terrain``): the basin-to-grid transform and the origin's rect."""
    return {"uTerrainGrid": tuple(float(v) for v in terrain.get("grid", (0.0, 0.0, 1.0))),
            "uTerrainOrigin": tuple(float(v) for v in terrain.get("origin_rect", (0.0, 0.0, 1.0, 1.0)))}


# ------------------------------------------------------------------------------------------------- the frame

@lru_cache(maxsize=8)
def _resting_midband(count: int) -> float:
    """The midband of ``count`` bars while nothing plays."""
    from rendering.quick.visualizer.implementations.spectrum import prepare_spectrum_shader_levels
    from widgets.spotify_visualizer.spectrum_temporal_contract import idle_spectrum_baseline

    bars = tuple(idle_spectrum_baseline(count))
    levels, _peaks = prepare_spectrum_shader_levels(bars, bars, bar_count=count)
    presence = levels[count // 4:max(count // 4 + 1, count * 3 // 5)]
    return sum(presence) / len(presence) if presence else 0.0


def frame_terms(logical: Any, geometry: dict) -> dict[str, Any]:
    """The frame's derived terms, as ``render`` computes them before its draws."""
    from rendering.gl_programs.neon_lake_basin_options import NEON_LAKE_MAX_BANDS
    from rendering.gl_programs.shockwave_grid_program import (
        SHOCKWAVE_HALF_WIDTH, shockwave_event_records, shockwave_music_drive)
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations.spectrum import prepare_spectrum_shader_levels

    state = logical.mode_state
    parameters = state.parameters
    count = min(NEON_LAKE_MAX_BANDS, int(logical.common.bar_count))
    levels, _peaks = prepare_spectrum_shader_levels(logical.common.bars, state.peaks, bar_count=count)
    low, high = count // 4, max(count // 4 + 1, count * 3 // 5)
    presence = levels[low:high]
    midband = max(0.0, min(1.0, sum(presence) / len(presence))) if presence else 0.0
    if float(parameter(parameters, "shockwave_grid_water_swell")) > 0.0:
        midband = max(midband, _resting_midband(count))         # music never gives this lake less light than rest does
    beat_pulse = max((min(1.0, strength) * math.exp(-age * 2.8)
                      for age, _x, _z, strength in state.events if age >= 0.0), default=0.0)
    water_amount = max(0.0, min(1.0, float(parameter(parameters, "shockwave_grid_water_reaction"))))
    return {"count": count, "levels": tuple(levels[:count]), "midband": midband, "beat_pulse": beat_pulse,
            "water_amount": water_amount,
            "music_drive": shockwave_music_drive(state.events) if water_amount > 0.0 else 0.0,
            "half_width": SHOCKWAVE_HALF_WIDTH,
            "events": shockwave_event_records(tuple(state.events), SHOCKWAVE_HALF_WIDTH),
            "view": _view(parameters, geometry)}


def _star_bursts(state, terms: dict, body_position, body_size) -> tuple:
    """The beat-star cells (``starscape_beat_cells`` against the terrain and the body, as ``render``)."""
    from rendering.gl_programs.neon_starscape import starscape_beat_cells
    from rendering.quick.visualizer.implementation_values import parameter, rgba

    parameters = state.parameters
    if not bool(parameter(parameters, "shockwave_grid_starscape_beat")):
        return ()
    terrain = parameter(parameters, "shockwave_grid_terrain")
    moon = str(parameter(parameters, "shockwave_grid_sun_mode")) == "Moon"
    body_shown = (bool(parameter(parameters, "shockwave_grid_sun_enabled"))
                  and rgba(parameter(parameters, "shockwave_grid_" + ("moon_color" if moon else "sun_color")))[3] > 0.0)
    return tuple(starscape_beat_cells(
        state.events, terms["view"],
        terrain=(terrain["size"], terrain["data"], terms["half_width"],
                 float(parameter(parameters, "shockwave_grid_terrain_height")), tuple(terrain.get("grid", (0.0, 0.0, 1.0)))),
        body=(*body_position, body_size) if body_shown else None))


def _all_values(logical: Any, geometry: dict, terms: dict | None = None) -> dict[str, dict[str, Any]]:
    """Every member each program draws with on this frame, in the renderer's order of sets (state and settings)."""
    from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_MAX_RIDGE, shockwave_ridge_breath
    from rendering.quick.visualizer.implementation_values import parameter, rgba
    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    state = logical.mode_state
    parameters = state.parameters
    terms = frame_terms(logical, geometry) if terms is None else terms
    view, half_width = terms["view"], terms["half_width"]
    terrain = parameter(parameters, "shockwave_grid_terrain")
    samples, glow, cells = ng.shockwave_quality(parameters)
    style = ng._wire_display(parameters)

    def bind_view(values):
        values.update(_terrain_place(terrain))
        values.update({"uField": tuple(view.field), "uEye": tuple(view.eye), "uRight": tuple(view.right),
                       "uUp": tuple(view.up), "uBack": tuple(view.back), "uTan": tuple(view.tan)})

    def reaction(values, program):
        ng.bind_reaction(values, parameters, state, terrain)
        # The std140 forms the renderer packs (``_set_array``, ``_reaction_tables``) as their numbers.
        values["uReactionBands"] = _padded(state.terrain_bands, _array_numbers(program, "uReactionBands"))
        tables = parameter(parameters, "shockwave_grid_terrain_shaper")
        values["uReactionLanes"] = _padded(tables["lanes"], _array_numbers(program, "uReactionLanes"))
        values["uReactionBias"] = _padded(tables["bias"], _array_numbers(program, "uReactionBias"))

    out = {program: _defaults(program) for program in PROGRAMS}
    sky, basin, skyline = out["sky"], out["basin"], out["skyline"]

    bind_view(sky)
    body_position, body_size = ng.bind_celestial(sky, parameters, half_width, state.animation_time, view,
                                                 state.sky_drift_time)
    sky["uMidband"] = terms["midband"]
    sky["uHalfWidth"] = half_width
    sky["uLand"] = (float(parameter(parameters, "shockwave_grid_terrain_height")),
                    float(parameter(parameters, "shockwave_grid_terrain_detail")))
    sky["uCelestialRimVertices"] = int(bool(parameter(parameters, "shockwave_grid_celestial_rim_vertices")))
    sky["uBeatPulse"] = terms["beat_pulse"]
    sky["uCelestialGlow"] = (float(parameter(parameters, "shockwave_grid_celestial_glow_strength"))
                             if bool(parameter(parameters, "shockwave_grid_celestial_glow_enabled")) else 0.0,
                             float(parameter(parameters, "shockwave_grid_celestial_glow_reactivity")))
    sky["uStarGlow"] = (float(parameter(parameters, "shockwave_grid_star_glow_strength")),
                        float(parameter(parameters, "shockwave_grid_star_glow_reactivity")),
                        float(parameter(parameters, "shockwave_grid_star_size")))
    bursts = _star_bursts(state, terms, body_position, body_size)
    sky["uBeatStarCount"] = len(bursts)
    sky["uBeatStarCells"] = _padded((v for item in bursts for v in item), _array_numbers("sky", "uBeatStarCells"))
    sky["uShaftSpread"] = float(parameter(parameters, "shockwave_grid_sun_rays_spread"))

    bind_view(basin)
    ng.bind_celestial(basin, parameters, half_width, state.animation_time, view, state.sky_drift_time)
    basin["uHalfWidth"] = half_width
    basin["uEventCount"] = len(terms["events"])
    ng.bind_wave(basin, parameters, state, half_width)
    ng.bind_swell(basin, parameters, state, half_width)
    basin["uSwellFronts"] = _padded(basin["uSwellFronts"], _array_numbers("basin", "uSwellFronts"))
    basin["uSwellRings"] = _padded((v for ring in basin["uSwellRings"] for v in ring), _array_numbers("basin", "uSwellRings"))
    basin["uHorizon"] = SHOCKWAVE_MAX_RIDGE * float(parameter(parameters, "shockwave_grid_horizon"))
    basin["uBarCount"] = terms["count"]
    basin["uBars"] = _padded(terms["levels"], _array_numbers("basin", "uBars"))
    basin["uHeightScale"] = float(parameter(parameters, "spectrum_height_scale"))
    basin["uScroll"] = 0.6 * float(parameter(parameters, "shockwave_grid_scroll"))
    for uniform, key in (("uLineColor", "line_color"), ("uCrestColor", "crest_color"), ("uWaterColor", "water_color")):
        basin[uniform] = tuple(rgba(parameter(parameters, "shockwave_grid_" + key)))
    basin["uFloor"] = float(parameter(parameters, "shockwave_grid_floor"))
    basin["uGlow"] = glow
    basin["uWaterLineGlowColor"] = tuple(rgba(parameter(parameters, "shockwave_grid_water_line_glow_color")))
    basin["uWaterLineGlow"] = float(parameter(parameters, "shockwave_grid_water_line_glow"))
    basin["uWaterShine"] = float(parameter(parameters, "shockwave_grid_water_shine"))
    depth_scale = float(parameter(parameters, "shockwave_grid_depth_scale"))
    basin["uDepthScale"] = depth_scale
    basin["uShoreGlow"] = float(parameter(parameters, "shockwave_grid_shore_glow"))
    basin["uShoreGlowColor"] = tuple(rgba(parameter(parameters, "shockwave_grid_shore_glow_color")))
    basin["uWaterGlint"] = float(parameter(parameters, "shockwave_grid_water_glint"))
    basin["uContourLines"] = float(parameter(parameters, "shockwave_grid_contour_lines"))
    basin["uGlintLight"] = (*ng._halo_light(parameters), terms["midband"], terms["beat_pulse"])
    basin["uWaterReact"] = terms["water_amount"] * terms["music_drive"]
    water_lines = ng.water_lines_amount(parameters)
    basin["uWaterLines"] = (water_lines, water_lines)
    basin["uEdgePx"] = 0.75
    basin["uCurveCells"] = 12.0 + 40.0 * float(parameter(parameters, "shockwave_grid_density"))
    basin["uWireDisplay"] = int(style)
    for uniform, key in (("uTerrainFillColor", "terrain_fill_color"), ("uVertexColor", "vertex_color"),
                         ("uVertexAccentColor", "vertex_accent_color"),
                         ("uVertexOutlineColor", "vertex_outline_color"), ("uGlassTint", "glass_tint")):
        basin[uniform] = tuple(rgba(parameter(parameters, "shockwave_grid_" + key)))
    basin["uGlass"] = (float(parameter(parameters, "shockwave_grid_glass_strength")),
                       float(parameter(parameters, "shockwave_grid_glass_roughness")))
    basin["uSmoothGlass"] = int(bool(style & 4) and float(parameter(parameters, "shockwave_grid_glass_strength")) > 0.0
                                and rgba(parameter(parameters, "shockwave_grid_glass_tint"))[3] > 0.0)
    basin["uLightStrength"] = (float(parameter(parameters, "shockwave_grid_sun_rays_strength"))
                               if ng._rays_admitted(parameters) else 0.0)
    reaction(basin, "basin")
    ng.bind_trace(basin, parameters, state, view, half_width)
    for member in ("uTraceHeads", "uTraceDepths"):
        basin[member] = _padded(basin[member], _array_numbers("basin", member))
    basin["uTraceCentre"] = _lake_middle(terrain, half_width)
    basin["uTerrainSize"] = int(terrain["size"])
    basin["uLand"] = sky["uLand"]
    basin["uTime"] = steady(state.animation_time)
    basin["uWaterTime"] = steady(state.water_swell.clock) if basin["uSwell"][3] > 0.0 else basin["uTime"]
    basin["uWaterDetail"] = float(parameter(parameters, "shockwave_grid_water_detail"))
    basin["uReflection"] = float(parameter(parameters, "shockwave_grid_water_reflection"))
    # The marks' diameter in physical pixels (``_draw_scene``; the card's own scale, the marks' style).
    basin["uPointPx"] = (1.9 if style & 4 else (2.1 if style == 2 else 1.7)) * geometry["pixel_scale"]

    bind_view(skyline)
    skyline["uHalfWidth"] = half_width
    skyline["uTerrainSize"] = int(terrain["size"])
    skyline["uLand"] = sky["uLand"]
    skyline["uEventCount"] = len(terms["events"])
    reaction(skyline, "skyline")
    skyline["uCrestColor"] = basin["uCrestColor"]
    skyline["uGlow"] = glow
    skyline["uMidband"] = shockwave_ridge_breath(terms["midband"], terms["music_drive"], terms["water_amount"])
    # Two device pixels of the card's clip space (the renderer's window viewport; the native scene is the card's).
    skyline["uOutlineLiftNdc"] = 2.0 / max(geometry["size"][1], 1)
    skyline["uHorizonThickness"] = float(parameter(parameters, "shockwave_grid_horizon_thickness"))
    skyline["uDepthScale"] = depth_scale
    for program, values in out.items():
        members = block_members(program)
        for name in tuple(values):
            if name not in members:
                del values[name]
    terms["body"] = (tuple(body_position), float(body_size))
    light = moonlight(parameters, terms, geometry, float(state.animation_time), float(state.water_swell.sea))
    basin.update(light)
    if light["uRayFan"][2] > 0.0:
        basin["uSmoothGlass"] = 1                     # what an eclipse's rays fall on has no facets either
    skyline["uRidgeLight"] = (*light["uRayLight"][:2], light["uRayFan"][2], float(geometry["field"][2] / geometry["field"][3]))
    return out


# ------------------------------------------------------------------------------------------------- the record

#: The record's own fields beyond the members (``record_fields``).
EVENT_FLOATS = 4


def shaft_drift(seconds: float) -> float:
    """How far the beams have come and gone since the start: it goes round, so its steps never grow coarse."""
    from rendering.gl_programs.neon_rays import BEAM_SETS

    return math.fmod(SHAFT_DRIFT * float(seconds), BEAM_SETS)


def _shaft(parameters, terms: dict, geometry: dict, animation_time: float, sea: float = 0.0) -> dict[str, Any]:
    """The shaft light (``_shaft_light``): on while the rays are admitted and the body in front of the camera; its
    place in the scene's uv (``rays_u_light``: the item point through the frame's matrix into the content's pixels,
    over the scene target's bucketed allocation, as ``SceneTarget._apply_shafts``; the content at its bottom rows,
    the uv's rows top-down) and
    its colour times strength (the composite's ``u_shaft_colour``; zero while off), and the beams' part in the picture
    (``rays_u_fan``, ``rays_u_beams``: ``neon_rays``). While off the rays' passes draw
    nothing, but each still opens its run, and a target's first run of every record clears it (``ModeContent::recordPasses``
    in ``native/core/src/mode_content.cpp``: the clear draw on Vulkan, the pass's clear on OpenGL; ``drawPass`` alone
    honours ``when``), so the composite
    reads a zeroed ``shafts_a``, never memory nothing wrote, even on a level made this record (checkpoint audit 13 F1,
    29 Nov: no NaN × 0)."""
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    light = ng._shaft_light(parameters, terms["view"], terms["body"][0]) if ng._rays_admitted(parameters) else None
    if light is None:
        return {"shaft_on": 0, "rays_u_light": (0.0, 0.0), "u_shaft_colour": (0.0, 0.0, 0.0), "rays_u_fan": (0.0,) * 4,
                "rays_u_beams": (0.0,) * 3}
    m = geometry["matrix"]
    vx, vy, vw, vh = geometry["viewport"]
    x, y = geometry["origin"]
    width, height = geometry["allocation"]

    def target_pixel(ix, iy):
        clip = [m[row] * ix + m[4 + row] * iy + m[12 + row] for row in range(4)]
        w = clip[3] if clip[3] else 1.0
        return vx - x + (clip[0] / w + 1.0) * 0.5 * vw, vy - y + (clip[1] / w + 1.0) * 0.5 * vh

    px, py = target_pixel(*light.item_point)
    lean, way = _lit_way(parameters)
    toward = target_pixel(light.item_point[0] + way[0], light.item_point[1] + way[1])
    across = max(math.hypot(toward[0] - px, toward[1] - py), 1e-6)
    lit = ((toward[0] - px) / across, (py - toward[1]) / across)
    if lean > 0.0:
        aside, below = _eclipse_light(lit, _body_radius(terms) * vh)
        px, py = px + aside, py - below
    beams = float(parameter(parameters, "shockwave_grid_sun_rays_beams"))
    return {"shaft_on": 1, "rays_u_light": (float(px / width), float(1.0 - py / height)),
            "u_shaft_colour": _lifted(light.colour, sea),
            "rays_u_fan": (*lit, lean, _body_radius(terms)),
            "rays_u_beams": (beams, shaft_drift(animation_time) if beams > 0.0 else 0.0, float(height / vh))}


def _eclipse_light(lit: tuple[float, float], radius: float) -> tuple[float, float]:
    """Where an eclipse's rays run out from, from its middle (right, down): its lit limb, not its dark face."""
    return radius * ECLIPSE_LIGHT * lit[0], radius * ECLIPSE_LIGHT * lit[1]


def _lifted(colour, sea: float) -> tuple[float, ...]:
    """The rays' colour in a passage that raises the sea by ``sea``: the louder it is, the more they light."""
    return tuple(float(v) * (1.0 + RAY_LIFT * sea) for v in colour)


def moonlight(parameters, terms: dict, geometry: dict, animation_time: float, sea: float) -> dict[str, tuple[float, ...]]:
    """An eclipse's rays for the ground that catches them (``basinMoonlight``): the light's place in the picture (right and
    down from its upper left corner, in its heights), how far its beams have come and gone and the picture's height in
    pixels; the fan (``rays_u_fan``'s); the rays' colour. All zero while there are none, and for any other body."""
    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    lean, way = _lit_way(parameters)
    light = ng._shaft_light(parameters, terms["view"], terms["body"][0]) if lean > 0.0 and ng._rays_admitted(parameters) else None
    if light is None:
        return {"uRayLight": (0.0,) * 4, "uRayFan": (0.0,) * 4, "uRayColour": (0.0,) * 3}
    x, y, _width, height = geometry["field"]
    radius = _body_radius(terms)
    aside, below = _eclipse_light(way, radius)
    return {"uRayLight": ((light.item_point[0] - x) / height + aside, (light.item_point[1] - y) / height + below,
                          shaft_drift(animation_time), float(geometry["size"][1])),
            "uRayFan": (*way, lean, radius), "uRayColour": _lifted(light.colour, sea)}


def eclipsed(parameters) -> bool:
    """Whether the body is an eclipsed Moon."""
    return _lit_way(parameters)[0] > 0.0


def _lit_way(parameters) -> tuple[float, tuple[float, float]]:
    """How far the rays keep to the body's lit side (an eclipsed Moon's alone do), and where that side lies in the picture
    (right, down), as ``basinMoonLitWay`` turns it."""
    from rendering.quick.visualizer.implementation_values import parameter

    eclipse = (str(parameter(parameters, "shockwave_grid_sun_mode")) == "Moon"
               and str(parameter(parameters, "shockwave_grid_moon_style")) == "Eclipse")
    tilt = math.radians(float(parameter(parameters, "shockwave_grid_moon_tilt")))
    side = 1.0 if float(parameter(parameters, "shockwave_grid_moon_phase")) <= 0.5 else -1.0
    return float(eclipse), (side * math.cos(tilt), math.sin(tilt))


def _body_radius(terms: dict) -> float:
    """The Sun or Moon's radius in heights of the picture, as ``basinBodyRay`` draws it."""
    (centre, size), view = terms["body"], terms["view"]
    way = tuple(c - e for c, e in zip(centre, view.eye))
    distance = math.sqrt(sum(v * v for v in way))
    off = max(-sum(v * b for v, b in zip(way, view.back)) / max(distance, 1e-6), 0.05)
    return 0.5 * size / max(distance, 1e-6) / (view.tan[1] * off * math.sqrt(off))


def shaft_reach(parameters) -> float:
    """The rays' reach (``_shaft_light``'s, clamped as ``LightShafts.apply`` takes it): Ray Length alone, so a
    setting; read through the owner with a body in front of a camera that places it nowhere in particular."""
    from types import SimpleNamespace

    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    front = SimpleNamespace(depth=lambda _point: 1.0, item_point=lambda _point: (0.0, 0.0))
    return float(max(0.0, min(1.0, ng._shaft_light(parameters, front, (0.0, 0.0, 0.0)).reach)))


_GROUNDS: list = []          # (cells, overlay, place, mark, the lake's middle in basin uv)
#: The terrains whose marks are kept (newest first): one for each card drawing at once, and the last edits.
_GROUNDS_KEPT = 4


def _ground_facts(terrain) -> tuple[int, tuple[float, float]]:
    """A terrain's cells, overlay and place as one number, and where its water lies (the middle of the water cells in
    the basin's uv; the basin's own middle without water). Worked out once for each: its bytes are compared by
    identity, as a brush stroke or another preset brings new ones."""
    data, delta, place = terrain["data"], terrain.get("delta"), (terrain.get("grid"), terrain.get("origin_rect"))
    for entry in _GROUNDS:
        if entry[0] is data and entry[1] is delta and entry[2] == place:
            return entry[3:]
    mark = zlib.crc32(repr(place).encode("ascii"), zlib.crc32(delta or b"", zlib.crc32(data)))
    _GROUNDS.insert(0, (data, delta, place, mark, _water_middle(terrain)))
    del _GROUNDS[_GROUNDS_KEPT:]
    return _GROUNDS[0][3:]


def _water_middle(terrain) -> tuple[float, float]:
    size = int(terrain["size"])
    heights = np.frombuffer(terrain["data"], np.float32).reshape(size, size, -1)[..., 0]
    rows, columns = np.nonzero(heights == 0.0)                  # ``sceneHeightfieldWater``
    if len(rows):
        grid_x, grid_y, scale = _terrain_place(terrain)["uTerrainGrid"]
        u, v = columns / (size - 1) / scale - grid_x, rows / (size - 1) / scale - grid_y
        inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
        if inside.any():
            return float(u[inside].mean()), float(v[inside].mean())
    return 0.5, 0.5


def _ground_mark(terrain) -> int:
    return _ground_facts(terrain)[0]


def _lake_middle(terrain, half_width: float) -> tuple[float, float]:
    """The lake's middle on the ground (world x, z)."""
    from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_DEPTH

    u, v = _ground_facts(terrain)[1]
    return (2.0 * u - 1.0) * half_width, -v * SHOCKWAVE_DEPTH


def growth_ground(parameters, basin: dict) -> int:
    """What Growth's sites settle on, as one number: the land, Growth Shape, Growth Density and Terrain Height (the
    members the entries read). The core settles them again when it changes (``neon_growth_sites``); 0 while Growth
    is off, so turning it on is a change. The settings decide, not the frame: a silent one draws no Growth, and its
    sites are still the ones the next hit stands on."""
    from rendering.quick.visualizer.implementation_values import parameter

    if not (bool(parameter(parameters, "shockwave_grid_terrain_reaction_enabled"))
            and float(parameter(parameters, "shockwave_grid_terrain_reaction_strength"))
            * float(parameter(parameters, "shockwave_grid_terrain_growth")) > 0.0):
        return 0
    settings = struct.pack("<3d", basin["uReactionForms"][1], basin["uGrowthPlace"][0], basin["uLand"][0])
    return zlib.crc32(settings, _ground_mark(parameter(parameters, "shockwave_grid_terrain"))) & 0x7FFFFFFF or 1


def shore_ground(parameters) -> int:
    """The land the smooth shoreline is worked out from, as one number (``neon_shore``): the core works it out again when
    it changes."""
    from rendering.quick.visualizer.implementation_values import parameter

    return _ground_mark(parameter(parameters, "shockwave_grid_terrain")) & 0x7FFFFFFF or 1


#: The steps the mirrored sky's map follows a drift in: the nebula's in radians of sky, the clouds' on their plane. Each is
#: under a tenth of the map's texel, so the mirror flows.
SKY_MAP_STEPS = (0.0015, 0.0008)


def sky_map(basin: dict, drift_time: float) -> int:
    """What the mirrored sky's map shows, as one number (``neon_sky_map``): the settings it reads and how far its gas
    and clouds have drifted by ``drift_time``. The core draws the map again when it changes; 0 while there is no sky to mirror."""
    if not basin["uSkyEnabled"] or basin["uSkyStrength"] <= 0.0:
        return 0
    terms = [*basin["uSkyColor"], *basin["uHorizonColor"], *basin["uCloudColor"], basin["uLand"][0],
             basin["uHalfWidth"], *basin["uTraceCentre"], *basin["uClouds"], basin["uCloudThreads"], basin["uNebula"][0]]
    if basin["uNebula"][0] > 0.0:
        terms += [*basin["uNebula"], *basin["uNebulaColorA"], *basin["uNebulaColorB"], basin["uNebulaTurn"],
                  basin["uNebulaDrift"] * drift_time // SKY_MAP_STEPS[0]]
    if basin["uClouds"][3] > 0.0:
        # Lit from the body's side: its direction as seen from far off, to about a degree.
        length = max(math.sqrt(sum(v * v for v in basin["uBodyPosition"])), 1e-6)
        terms += [basin["uCloudDrift"][0] * drift_time // SKY_MAP_STEPS[1], basin["uSunEnabled"],
                  *basin["uMoonColor" if basin["uBodyKind"] else "uSunColor"],
                  *(round(64.0 * v / length) for v in basin["uBodyPosition"])]
    return zlib.crc32(struct.pack(f"<{len(terms)}d", *terms)) & 0x7FFFFFFF or 1


#: For how long a hit stays in the records: longer than any two frames lie apart, shorter than the field remembers its place.
HIT_KEPT = 0.25


def rain_fields(state, terms: dict) -> dict[str, Any]:
    """The struck water's part of the record (``neon_rain``): the steps made so far, how hard it rains, and the newest
    waves of the music, each a large drop where its wave begins. All zero without rain."""
    from core.surface_field import HITS, SLOTS, slot_counts, steps_due
    from rendering.gl_programs.neon_rain import rain_values
    from rendering.gl_programs.neon_struck_water import FIELD
    from rendering.gl_programs.shockwave_grid_program import shockwave_music_drive
    from rendering.quick.visualizer.implementation_values import parameter

    amount = float(parameter(state.parameters, "shockwave_grid_rain"))
    reach = float(parameter(state.parameters, "shockwave_grid_rain_reaction"))
    steps = steps_due(state.animation_time) if amount > 0.0 else 0
    out = {"field_steps": steps, **{f"field_slot_{k}": n for k, n in enumerate(slot_counts(steps) if steps else (0,) * SLOTS)},
           "u_field_rain": (0.0,) * 4, "u_field_hits": (0.0,) * (4 * HITS)}
    if amount <= 0.0:
        return out
    rate, deep = rain_values(amount, float(parameter(state.parameters, "shockwave_grid_rain_drop")),
                             reach * shockwave_music_drive(state.events))
    out["u_field_rain"] = (*FIELD.middle, rate, deep)
    recent = [e for e in state.events if 0.0 <= e[0] < HIT_KEPT][-HITS:] if reach > 0.0 else []
    asked = [v for _age, x, z, strength in recent for v in (float(x) * terms["half_width"], float(z), reach * float(strength), 0.0)]
    out["u_field_hits"] = (*asked, *(0.0,) * (4 * HITS - len(asked)))
    return out


def state_values(logical: Any, presentation: Any, geometry: dict) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The frame's state members by program and the record's own fields: the events' std430 rows (at least one, as
    the renderer binds), the shaft light, and the skips (``drawn``: the content fades in and has an area;
    ``reflections``: the mirrored passes while drawn, Reflection is above 0 and the eye above the water;
    ``shaft_on``: the shaft source and the rays while drawn and the light is in front of the camera). Each pass takes
    one skip, so the narrower two hold ``drawn`` too."""
    from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_EVENTS
    from rendering.quick.visualizer.implementation_values import parameter

    terms = frame_terms(logical, geometry)
    values = _all_values(logical, geometry, terms)
    members = {program: {m: v for m, v in values[program].items() if m in STATE_MEMBERS[program]}
               for program in PROGRAMS}
    parameters = logical.mode_state.parameters
    rows = SHOCKWAVE_EVENTS.pack(terms["events"] or [{"age": 0.0, "x": 0.0, "z": 0.0, "strength": 0.0}])
    field = geometry["field"]
    drawn = int(float(presentation.content_fade) > 0.0 and field[2] > 0.0 and field[3] > 0.0)
    shaft = _shaft(parameters, terms, geometry, logical.mode_state.animation_time, float(logical.mode_state.water_swell.sea))
    shaft["shaft_on"] = int(drawn and shaft["shaft_on"])
    fields: dict[str, Any] = {
        "events": bytes(rows), "events_floats": len(rows) // 4, "drawn": drawn,
        "reflections": int(drawn and float(parameter(parameters, "shockwave_grid_water_reflection")) > 0.0
                           and terms["view"].eye[1] > 0.001),
        "growth_ground": growth_ground(parameters, values["basin"]), "sky_map": sky_map(values["basin"], float(logical.mode_state.sky_drift_time)),
        "shore_ground": shore_ground(parameters), **rain_fields(logical.mode_state, terms),
        **shaft}
    return members, fields


# ----------------------------------------------------------------------------------------------- the settings

def quiet_frame(parameters) -> Any:
    """A logical frame of ``parameters`` with no music and no time (no bars, events or drives): what the settings
    are read from, so no frame state can reach them."""
    from types import SimpleNamespace

    from widgets.spotify_visualizer.render_state import ShockwaveGridFrame, VisualizerCommonState

    return SimpleNamespace(mode_state=ShockwaveGridFrame(parameters=parameters),
                           common=VisualizerCommonState(bars=(), bar_count=0))


def settings_values(parameters, geometry: dict) -> dict[str, Any]:
    """The route's settings by name (``<program>_<member>``) and the post steps' own: every member no frame state
    decides, as the renderer draws it, the rays' reach (``rays_u_reach``), the bloom's strength (``1.4 x Glow``, the
    renderer's scope) and the composite's exposure (0: Python's scene is not HDR, so nothing is tone mapped). Every
    variant's names: ``settings`` keeps those the drawn variant reads."""
    from rendering.native.shockwave_grid_shaders import RAYS_PROGRAM
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    values = _all_values(quiet_frame(parameters), geometry)
    out: dict[str, Any] = {}
    for program in PROGRAMS:
        for member, value in values[program].items():
            if member not in STATE_MEMBERS[program]:
                out[member_name(program, member)] = _plain(value)
    out[member_name(RAYS_PROGRAM, "uReach")] = shaft_reach(parameters)
    # Separate beams carry: they reach over the land and the water before them, where an even glow ends at the skyline.
    out[member_name(RAYS_PROGRAM, "uThrow")] = 1.0 - (1.0 - BEAM_THROW) * float(parameter(parameters, "shockwave_grid_sun_rays_beams"))
    _samples, glow, _cells = ng.shockwave_quality(parameters)
    out["u_bloom_strength"] = float(1.4 * glow)
    out["u_hdr_exposure"] = 0.0
    if float(parameter(parameters, "shockwave_grid_rain")) > 0.0:
        out.update(_rain_settings(parameters))
    return out


def _rain_settings(parameters) -> dict[str, Any]:
    from rendering.gl_programs.neon_struck_water import FIELD
    from rendering.gl_programs.surface_field import field_values
    from rendering.native.shockwave_grid_program import FIELD_SETTINGS
    from rendering.quick.visualizer.implementation_values import parameter

    values = {**field_values(FIELD, 0.0, 0.0),
              "rain_look": [float(parameter(parameters, "shockwave_grid_rain")),
                            float(parameter(parameters, "shockwave_grid_rain_splashes")), 0.0, 0.0]}
    return {name: _plain(tuple(values[name])) for name in FIELD_SETTINGS}


def _settings_of(parameters, geometry_key: tuple) -> dict:
    from rendering.native.shockwave_grid_program import reads, variant_of_parameters

    # The core refuses a setting no declared pass reads: the drawn variant's names only.
    read = reads(variant_of_parameters(parameters))
    return {name: value for name, value in settings_values(parameters, dict(geometry_key)).items() if name in read}


def _memos():
    from rendering.native.extruded_bubble_values import _ByIdentity, _ReadMemo

    return _ReadMemo(_settings_of), _ByIdentity(card_geometry)


_settings, _geometries = _memos()


def drawn_geometry(presentation: Any) -> dict:
    """``card_geometry`` of the drawn card, kept while the presentation is the same (the route asks every frame)."""
    return _geometries(presentation)


def settings(snapshot: Any, card: dict) -> dict:
    """The route's settings function (``GENERIC_MODE_SETTINGS``): computed once per change of a parameter it reads
    or of the card (never per frame: the music and the clock read none)."""
    geometry = drawn_geometry(snapshot.presentation)
    return _settings(snapshot.logical.mode_state.parameters, tuple(sorted(geometry.items())))


def _plain(value: Any) -> Any:
    """A value as JSON numbers (tuples of floats, ints kept)."""
    if isinstance(value, (bool, int)):
        return int(value)
    if isinstance(value, float) or hasattr(value, "__float__") and not hasattr(value, "__len__"):
        return float(value)
    return tuple(_plain(v) for v in value)


# ----------------------------------------------------------------------------------------------- the terrain

def terrain_textures(parameters) -> dict[str, tuple[bytes, tuple[int, int], str] | None]:
    """The heightfield's textures by sampler (``_ensure_heightfields``): the stored cells (height, bank distance) as
    RGBA32F, blue 0 and alpha 1 as Python's RG upload leaves them, and for a grown grid its overlay as R32F (None
    otherwise: the overlay is removed). Rows in Python's upload order (the core's 32-bit float textures take them as
    given: the C++ box's read-back proof)."""
    import numpy as np

    from rendering.quick.visualizer.implementation_values import parameter

    terrain = parameter(parameters, "shockwave_grid_terrain")
    size = int(terrain["size"])
    cells = np.frombuffer(terrain["data"], dtype="<f4").reshape(size * size, 2)
    rgba = np.zeros((size * size, 4), dtype="<f4")
    rgba[:, :2] = cells
    rgba[:, 3] = 1.0
    delta = terrain.get("delta")
    return {"uTerrain": (rgba.tobytes(), (size, size), "rgba32f"),
            "uTerrainDelta": None if delta is None else (bytes(delta), (size, size), "r32f")}


__all__ = ["PROGRAMS", "STATE_MEMBERS", "VARIANT_MEMBERS", "block_layout", "block_members", "card_geometry",
           "drawn_geometry", "frame_terms", "member_name", "member_numbers", "member_type", "quiet_frame", "settings",
           "settings_values", "shaft_reach", "state_fields", "state_values", "terrain_textures"]
