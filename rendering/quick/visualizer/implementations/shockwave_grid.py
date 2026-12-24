"""Neon Lake's terms (the Shockwave mode identity), as the native route draws it.

The native generic mode draws the lake (``rendering/native/shockwave_grid_*``): one static mesh and authored height
texture, reflected land then terrain/water, the optional sky and bloom. This module holds what the route reads of a
frame: the quality, the lattice keys, the surface style, the light terms and the program values (wave, reaction,
celestial) as the native packs read them.
"""
from __future__ import annotations

import math
import zlib

import numpy as np

from rendering.gl_programs.scene3d import scene3d_detail, scene_samples
from rendering.gl_programs.neon_lake_basin_program import NEON_BLOCK
from rendering.gl_programs.neon_celestial import basin_body_position, celestial_placement
from rendering.gl_programs.neon_terrain_reaction import growth_cell_scale
from rendering.gl_programs.neon_lake_basin_options import (
    BASIN_BODY_MODES, BASIN_GROWTH_REGIONS, BASIN_MOON_STYLES, BASIN_SURFACE_STYLES, BASIN_TRACE_STARTS,
)
from rendering.gl_programs.neon_vertex_trace import trace_horizon
from rendering.gl_programs.shockwave_grid_program import (
    shockwave_amplitude, shockwave_grid_cells, shockwave_idle, shockwave_wave_speed,
)
from rendering.gl_programs.scene3d_shafts import ShaftLight
from rendering.gl_programs.steady_clock import steady
from ..implementation_values import parameter, rgba


def _set_array(values: dict, name: str, size: int, items, width: int = 1) -> None:
    """``items`` (flat, ``width`` floats an element) over the first elements of the std140 array ``name``, the rest
    kept as they stood (as ``glUniform*fv`` with fewer elements left them); the block takes the array's bytes."""
    key = name + "#std140"
    array = values.get(key)
    if array is None:
        array = values[key] = np.zeros((size, 4), np.float32)
    data = np.asarray(items, np.float32).reshape(-1, width)
    array[:len(data), :width] = data
    values[name] = array.tobytes()


def _array_size(layout, name: str) -> int:
    kind = dict(layout.fields)[name]
    return int(kind[kind.index("[") + 1:-1])

_REACTION_SIZES = {name: _array_size(NEON_BLOCK, name) for name in ("uReactionBands", "uReactionLanes", "uReactionBias")}


def shockwave_quality(parameters) -> tuple[int, float, tuple[int, int]]:
    detail = scene3d_detail(parameter(parameters, "scene3d_detail"))
    glow = float(parameter(parameters, "shockwave_grid_glow")) if detail.post_effects else 0.0
    cells=shockwave_grid_cells(detail.grid_cells)
    if _wire_display(parameters)&2:
        frequency=12.0+40.0*float(parameter(parameters,"shockwave_grid_density"))
        cells=(max(cells[0],math.ceil(frequency*1.5)),max(cells[1],math.ceil(frequency)))
        # Ten percent more vertices by area; keep marks on the same surface
        # lattice rather than introducing a second approximation/depth owner.
        cells=tuple(round(value*math.sqrt(1.10)) for value in cells)
    return scene_samples(detail), glow, cells


def water_lines_amount(parameters) -> float:
    """Water Lines (0..1): how much of the water's face lines and shoreline, with their glow, is drawn."""
    return max(0.0, min(1.0, float(parameter(parameters, "shockwave_grid_water_lines"))))


def spire_glow_amount(parameters) -> float:
    """Spire Glow (0..1) while Growth raises land for it to light, else 0 (the shaders skip it)."""
    if float(parameter(parameters, "shockwave_grid_terrain_growth")) <= 0.0:
        return 0.0
    return max(0.0, min(1.0, float(parameter(parameters, "shockwave_grid_terrain_spire_glow"))))


def bind_trace(values, parameters, mode_state, view, half_width) -> None:
    """Vertex Trace: the fronts alive this frame (how far each has run, how deep its colour goes, times the amount and
    the colour's own opacity) and, from the Settings, its colour, order, tail and the card's horizon."""
    *colour, opacity = rgba(parameter(parameters, "shockwave_grid_vertex_trace_color"))
    share = opacity * max(0.0, min(1.0, float(parameter(parameters, "shockwave_grid_vertex_trace"))))
    fronts = mode_state.terrain_trace if share > 0.0 else ()
    values["uTraceCount"] = len(fronts)
    values["uTraceHeads"] = tuple(head for head, _depth in fronts)
    values["uTraceDepths"] = tuple(depth * share for _head, depth in fronts)
    values["uTraceColor"] = tuple(colour)
    values["uTracePlace"] = (
        float(BASIN_TRACE_STARTS.get(str(parameter(parameters, "shockwave_grid_vertex_trace_start")), 1)),
        max(0.05, float(parameter(parameters, "shockwave_grid_vertex_trace_length"))), trace_horizon(view, half_width), 0.0)


def bind_wave(values, parameters, mode_state, half_width) -> None:
    """The lake's travelling waves and idle swell (``shockwaveHeight``)."""
    values["uWave"] = (shockwave_amplitude(float(parameter(parameters, "shockwave_grid_wave_height"))),
                       shockwave_wave_speed(float(parameter(parameters, "shockwave_grid_wave_speed"))))
    values["uIdle"] = tuple(shockwave_idle(
        float(parameter(parameters, "shockwave_grid_wave_height")), float(parameter(parameters, "shockwave_grid_idle")),
        float(mode_state.animation_time), half_width))


#: How high Idle Swell keeps the sea where the music raises none (Water Swell on).
SWELL_IDLE = 0.12
#: The Water Swell from which the lake's lone rings and idle ridge have wholly given way to it.
SWELL_WHOLE = 0.3


def bind_swell(values, parameters, mode_state, half_width) -> None:
    """Water Swell (``basinSwell``): the sea and the chop at the amount, how far they are the lake's water, the rings."""
    amount = max(0.0, min(1.0, float(parameter(parameters, "shockwave_grid_water_swell"))))
    swell = mode_state.water_swell
    rings = swell.rings if amount > 0.0 else ()
    idle = SWELL_IDLE * max(0.0, min(1.0, float(parameter(parameters, "shockwave_grid_idle"))))
    values["uSwell"] = (amount * (swell.sea + idle * (1.0 - swell.sea)), amount * swell.chop, float(len(rings)),
                        min(1.0, amount / SWELL_WHOLE))
    values["uSwellRings"] = tuple((x * half_width, z, age, amount * strength) for x, z, age, strength, _attack in rings)
    values["uSwellFronts"] = tuple(attack for *_ring, attack in rings)


def bind_reaction(values, parameters, mode_state, terrain) -> None:
    """Terrain Reaction for a program sampling the land height: amounts, lane drives, phase, the
    shaper's baked elevation tables, and Growth / Indents with their drives (strength 0 turns the
    shader's reaction off; an amount of 0 its landforms)."""
    reaction = _reaction_vector(parameters)
    if not (mode_state.events or any(mode_state.terrain_bands) or any(mode_state.terrain_forms)):
        # Nothing drives the land this frame (silence, no wave alive): every term is zero, so the shader is
        # told the reaction is off and skips its work per vertex instead of computing zeros.
        reaction = (0.0, *reaction[1:])
    values["uReaction"] = tuple(reaction)
    _set_array(values, "uReactionBands", _REACTION_SIZES["uReactionBands"], mode_state.terrain_bands)
    values["uReactionPhase"] = float(mode_state.terrain_phase)
    values["uReactionMaximum"] = float(terrain["maximum"])
    lanes, bias = _reaction_tables(parameter(parameters, "shockwave_grid_terrain_shaper"))
    values["uReactionLanes"] = lanes
    values["uReactionBias"] = bias
    values["uReactionForms"] = (reaction[0] * float(parameter(parameters, "shockwave_grid_terrain_growth")),
                                float(parameter(parameters, "shockwave_grid_terrain_growth_shape")),
                                reaction[0] * float(parameter(parameters, "shockwave_grid_terrain_indents")),
                                spire_glow_amount(parameters) if reaction[0] > 0.0 and mode_state.terrain_forms[2] > 0.0
                                else 0.0)
    values["uSpireGlowColor"] = tuple(rgba(parameter(parameters, "shockwave_grid_terrain_spire_glow_color")))
    values["uReactionDrives"] = tuple(mode_state.terrain_forms)
    # Growth Density as the site cell's scale (1 at the usual) and Growth Region (0 everywhere: no weighting).
    values["uGrowthPlace"] = (
        growth_cell_scale(parameter(parameters, "shockwave_grid_terrain_growth_density")),
        float(BASIN_GROWTH_REGIONS.get(str(parameter(parameters, "shockwave_grid_terrain_growth_region")), 0)))


#: Nebula Drift at 1, in radians of sky a second.
NEBULA_STREAM = 0.012


def bind_celestial(values,parameters,half_width,animation_time,view,drift_time):
    authored=basin_body_position(*(float(parameter(parameters,"shockwave_grid_sun_"+axis)) for axis in "xyz"),
                                 half_width,float(animation_time),bool(parameter(parameters,"shockwave_grid_sun_orbit_enabled")),
                                 float(parameter(parameters,"shockwave_grid_sun_orbit_speed")))
    # At infinity: a fixed direction and apparent size, whatever the camera does.
    position,size=celestial_placement(authored,float(parameter(parameters,"shockwave_grid_sun_size")),view.eye)
    values["uBodyPosition"]=tuple(position)
    values["uBodySize"]=size
    values["uBodyKind"]=int(BASIN_BODY_MODES[str(parameter(parameters,"shockwave_grid_sun_mode"))])
    values["uSunEnabled"]=int(bool(parameter(parameters,"shockwave_grid_sun_enabled")))
    values["uMoonPhase"]=float(parameter(parameters,"shockwave_grid_moon_phase"))
    values["uMoonTilt"]=math.radians(float(parameter(parameters,"shockwave_grid_moon_tilt")))
    values["uMoonStyle"]=int(BASIN_MOON_STYLES[str(parameter(parameters,"shockwave_grid_moon_style"))])
    rays=rgba(parameter(parameters,"shockwave_grid_sun_rays_color" if _rays_admitted(parameters) else "shockwave_grid_moon_color"))[:3]
    values["uMoonRim"]=tuple(float(v)/max(*rays,1e-3) for v in rays)
    values["uSkyEnabled"]=int(bool(parameter(parameters,"shockwave_grid_sky_enabled")))
    values["uSkyStrength"]=float(parameter(parameters,"shockwave_grid_sky_strength"))
    for uniform,key in (("uSunColor","sun_color"),("uMoonColor","moon_color"),("uSkyColor","sky_color"),
                        ("uStarColor","star_color"),("uStarGlowColor","star_glow_color"),
                        ("uCloudColor","cloud_color"),("uHorizonColor","horizon_color"),
                        ("uNebulaColorA","nebula_color_a"),("uNebulaColorB","nebula_color_b")):
        values[uniform]=tuple(rgba(parameter(parameters,"shockwave_grid_"+key)))
    clouds=bool(parameter(parameters,"shockwave_grid_volumetric_clouds"))
    values["uClouds"]=(*(float(parameter(parameters,"shockwave_grid_cloud_"+part))
                         for part in ("coverage","softness","scale")),
                       float(parameter(parameters,"shockwave_grid_cloud_opacity")) if clouds else 0.0)
    values["uCloudThreads"]=max(0.0,min(1.0,float(parameter(parameters,"shockwave_grid_cloud_threads"))))
    # The clouds and the nebula drift on their own clock, the animation clock sped up by the music (``drift_time``): the
    # shaders get how fast each goes and the clock, never how far it has come (``steady_clock``).
    values["uSkyClock"]=steady(drift_time)
    drift=0.03*float(parameter(parameters,"shockwave_grid_cloud_drift"))
    values["uCloudDrift"]=(drift,0.37*drift)
    values["uNebula"]=(float(parameter(parameters,"shockwave_grid_nebula_intensity"))
                       if bool(parameter(parameters,"shockwave_grid_nebula_enabled")) else 0.0,
                       *(float(parameter(parameters,"shockwave_grid_nebula_"+part))
                         for part in ("scale","filaments","dust")))
    values["uNebulaTurn"]=2.0*math.pi*float(parameter(parameters,"shockwave_grid_nebula_position"))
    # The gas streams along its band: at most two thirds of a degree of sky a second.
    values["uNebulaDrift"]=NEBULA_STREAM*float(parameter(parameters,"shockwave_grid_nebula_drift"))
    return position,size


def _mesh_key(lattice) -> str:
    (columns, rows), extent, reach = lattice
    # Painted tiles (up to 256 of them): named by their count and a digest of their exact bounds.
    grown = ("" if reach is None else
             f" painted {len(reach)} tiles {zlib.crc32(repr(reach).encode('ascii')):08x}")
    return f"basin {columns}x{rows} reach {','.join(f'{v:.4f}' for v in extent)}{grown}"


def _point_key(lattice) -> str:
    (columns, rows), extent = lattice
    return f"basin vertices {columns}x{rows} reach {','.join(f'{v:.4f}' for v in extent)}"


def _wire_display(parameters):
    return BASIN_SURFACE_STYLES[str(parameter(parameters,"shockwave_grid_wire_display"))]


_REACTION_TABLES: list = [None, None]


def _std140_floats(values, size: int) -> bytes:
    """A float array's std140 bytes (one float in each 16-byte element), ``size`` elements."""
    array = np.zeros((size, 4), np.float32)
    array[:len(values), 0] = np.asarray(values, np.float32)
    return array.tobytes()


def _reaction_tables(tables):
    """The baked shaper tables in their pass blocks' std140 form: packed once per baked tables (their lane tuple's
    identity), not on each of a frame's two programs."""
    lanes = tables["lanes"]
    if _REACTION_TABLES[0] is not lanes:
        bias = tables["bias"]
        _REACTION_TABLES[:] = [lanes, (_std140_floats(lanes, _REACTION_SIZES["uReactionLanes"]),
                                       _std140_floats(bias, _REACTION_SIZES["uReactionBias"]))]
    return _REACTION_TABLES[1]


def _reaction_vector(parameters) -> tuple[float, float, float, float]:
    """(strength, peaks, pulses, swell); strength 0 while React to Music is off."""
    enabled = bool(parameter(parameters, "shockwave_grid_terrain_reaction_enabled"))
    strength = float(parameter(parameters, "shockwave_grid_terrain_reaction_strength")) if enabled else 0.0
    return (strength, *(float(parameter(parameters, f"shockwave_grid_terrain_{part}"))
                        for part in ("peaks", "pulses", "swell")))


def _sky_admitted(parameters):
    return bool(parameter(parameters,"shockwave_grid_sky_enabled") or parameter(parameters,"shockwave_grid_sun_enabled"))


# Ray Strength 1 is this bright at the source's heart (the shafts are the source's average along each way).
RAY_GAIN = 1.6


def _shaft_light(parameters, view, body_position):
    """This frame's ``ShaftLight``: where the Sun/Moon sits on the card (it may lie outside), how far the rays
    reach (Ray Length) and their colour times Ray Strength; ``None`` while the body is behind the camera."""
    if view.depth(body_position) < 0.05:
        return None
    point = view.item_point(body_position)
    colour = rgba(parameter(parameters, "shockwave_grid_sun_rays_color"))
    gain = RAY_GAIN * float(parameter(parameters, "shockwave_grid_sun_rays_strength")) * colour[3]
    return ShaftLight(item_point=point, reach=0.15 + 0.85 * float(parameter(parameters, "shockwave_grid_sun_rays_length")),
                      colour=(colour[0] * gain, colour[1] * gain, colour[2] * gain))


def _halo_light(parameters) -> tuple[float, float]:
    """(Halo Intensity, Halo Reactivity) while the celestial halo is on, else (0, 0)."""
    if not bool(parameter(parameters, "shockwave_grid_celestial_glow_enabled")):
        return 0.0, 0.0
    return (float(parameter(parameters, "shockwave_grid_celestial_glow_strength")),
            float(parameter(parameters, "shockwave_grid_celestial_glow_reactivity")))


def _rays_admitted(parameters):
    return bool(parameter(parameters,"shockwave_grid_sun_enabled") and parameter(parameters,"shockwave_grid_sun_rays_enabled")
                and float(parameter(parameters,"shockwave_grid_sun_rays_strength"))>0.0)


__all__ = ["bind_celestial", "bind_reaction", "bind_trace", "bind_wave", "shockwave_quality",
           "spire_glow_amount", "water_lines_amount"]
