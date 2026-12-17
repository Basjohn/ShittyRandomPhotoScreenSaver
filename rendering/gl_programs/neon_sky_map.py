"""Neon Lake's mirrored sky, worked out once: the glass and the water read it from a map instead of making it again.

A fragment of glass or water asks what the sky shows along its mirrored ray, up to five times on rough glass. Making
the sky there (the horizon's march over the far hills, the nebula's and the clouds' noise) was the largest part of
Preset 3's frame. The sky along a ray does not depend on who asks, but for the horizon's height, so one compute entry
of the native core writes it for every direction, seen from the lake's middle just over the water, and the lake reads
it (``basinVisibleSkyRadiance``). The Sun and the Moon stay worked out per fragment, sharp; stars are not mirrored
(rippled water and glass would smear them into sparks).

The map is drawn again only when what it shows changes: a setting, or the nebula's or clouds' drift by a step too small
to see (the record's ``sky_map``, ``shockwave_grid_values``). Still skies cost nothing after their first frame.
"""
from __future__ import annotations

from rendering.gl_programs.neon_celestial import NEON_CELESTIAL_GLSL, NEON_SKY_MAP_GLSL, NEON_SKY_MAP_SIZE
from rendering.gl_programs.neon_lake_basin_program import (
    NEON_FAR_GROUND_GLSL, NEON_SAMPLERS, ungrown_source, without_initialisers)
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING

#: The eye the horizon is seen from: this far over the water at the lake's middle.
EYE_HEIGHT = 0.02

_map = "#version 460 core\n#define BASIN_NO_DERIVATIVES 1\n" + NEON_FAR_GROUND_GLSL + f"""
uniform float uHalfWidth;
uniform vec2 uLand; // height, static detail
uniform vec2 uTraceCentre; // the lake's middle (world x, z)
""" + NEON_CELESTIAL_GLSL + NEON_SKY_MAP_GLSL + f"""
layout(local_size_x=8, local_size_y=8) in;
layout(rgba16f, binding=0) writeonly uniform image2D uMap;
void main() {{
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(at, ivec2(NEON_SKY_MAP_SIZE)))) return;
    vec3 eye = vec3(uTraceCentre.x, {EYE_HEIGHT:.6f}, uTraceCentre.y);
    imageStore(uMap, at, vec4(basinSkyMirrored(eye, basinSkyMapRay(at)), 1.0));
}}
"""

#: The converted text, its one std140 block named for the basin's members (``neon_lake_basin_program``).
_, (NEON_SKY_MAP_SOURCE,), NEON_SKY_MAP_BLOCK = portable_program(
    None, (without_initialisers(_map),), block="NeonSkyMap", samplers=NEON_SAMPLERS,
    binding=SCENE3D_COMPUTE_BLOCK_BINDING)
del _map


def sky_map_groups() -> tuple[int, int, int]:
    return NEON_SKY_MAP_SIZE // 8, NEON_SKY_MAP_SIZE // 8, 1


def sky_map_source(grown: bool) -> str:
    """The entry's text; a grid the brush never grew takes the build without the grown grid's branches."""
    return NEON_SKY_MAP_SOURCE if grown else ungrown_source(NEON_SKY_MAP_SOURCE)


__all__ = ["EYE_HEIGHT", "NEON_SKY_MAP_BLOCK", "NEON_SKY_MAP_SOURCE", "sky_map_groups", "sky_map_source"]
