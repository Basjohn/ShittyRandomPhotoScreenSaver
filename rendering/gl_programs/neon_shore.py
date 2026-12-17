"""Neon Lake's shoreline as one smooth curve: how far each place lies from it, worked out once per land.

The land is painted in square cells, and the water's edge followed them: its glow started at the cells' corners, the
visible contour wobbled once a cell, and the land's foot rose along a staircase. Seen low over the lake every wobble
stood up as a tooth, and moving water showed them as sharp blocks. Three compute entries of the native core turn the
painted land into a signed distance to one smooth shoreline, in grid cells, above 0 over water:

- ``level``: the land's smooth height at each place, its cube root, which runs nearly straight through a cubic's foot;
- ``edge``: how far that is from the visible shoreline's height (``BASIN_SHORE_HEIGHT``), within a cell of it;
- ``smooth``: the covered share of the land round each place, under a wide bell, read back as a distance (exact for a
  straight coast). It smooths the cells away, and is held within ``HOLD`` of a cell of the painted contour, so islands,
  coves and inlets stay. Far out over the water it runs on as the stored distance to the bank.

The shoreline's light and glow, the rings, the waves' ease and the land's foot all read the one image (``uShoreMap``).
Nothing in it follows the music: it runs again only when the land changes (the record's ``shore_ground``).
"""
from __future__ import annotations

from rendering.gl_programs.heightfield_glsl import HEIGHTFIELD_GLSL
from rendering.gl_programs.neon_lake_basin_program import (
    NEON_GROUND_GLSL, NEON_SAMPLERS, SHORE_HEIGHT_GLSL, ungrown_source, without_initialisers)
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING

#: The image's side: two places a cell on the largest grid, four and a half on the presets'.
NEON_SHORE_SIZE = 512
#: The bell's width (one sigma) and how far the smooth shoreline may leave the painted contour, in cells.
SPREAD = 1.8
HOLD = 0.4

_HEAD = f"""#version 460 core
const int NEON_SHORE_SIZE = {NEON_SHORE_SIZE};
"""
_CELLS = """
float shoreTexels() { return float(NEON_SHORE_SIZE) / float(uTerrainSize - 1); }   // places to a cell
"""

_level = _HEAD + HEIGHTFIELD_GLSL + NEON_GROUND_GLSL + """
layout(local_size_x=8, local_size_y=8) in;
layout(r32f, binding=0) writeonly uniform image2D uLevel;
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(at, ivec2(NEON_SHORE_SIZE)))) return;
    vec2 uv = (vec2(at) + 0.5) / float(NEON_SHORE_SIZE) / uTerrainGrid.z - uTerrainGrid.xy;
    // A cell-wide box over the cubic: alone, its contour on painted cells kinks once a cell.
    float halfCell = 0.5 / (float(uTerrainSize - 1) * uTerrainGrid.z);
    float height = 0.25 * (basinCurve(uv + vec2(halfCell, halfCell)) + basinCurve(uv + vec2(-halfCell, halfCell))
                           + basinCurve(uv + vec2(halfCell, -halfCell)) + basinCurve(uv - vec2(halfCell)));
    imageStore(uLevel, at, vec4(pow(max(height, 0.0), 1.0 / 3.0)));
}
"""

_edge = _HEAD + SHORE_HEIGHT_GLSL + "uniform int uTerrainSize;\n" + _CELLS + """
layout(local_size_x=8, local_size_y=8) in;
layout(r32f, binding=0) readonly uniform image2D uLevel;
layout(r32f, binding=1) writeonly uniform image2D uEdge;
float levelAt(ivec2 at) { return imageLoad(uLevel, clamp(at, ivec2(0), ivec2(NEON_SHORE_SIZE - 1))).r; }
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(at, ivec2(NEON_SHORE_SIZE)))) return;
    vec2 rise = 0.5 * shoreTexels() * vec2(levelAt(at + ivec2(1, 0)) - levelAt(at - ivec2(1, 0)),
                                           levelAt(at + ivec2(0, 1)) - levelAt(at - ivec2(0, 1)));
    float cells = (pow(BASIN_SHORE_HEIGHT, 1.0 / 3.0) - levelAt(at)) / max(length(rise), 1e-4);
    imageStore(uEdge, at, vec4(clamp(cells, -1.0, 1.0)));
}
"""

_smooth = _HEAD + HEIGHTFIELD_GLSL + "uniform sampler2D uTerrain;\nuniform int uTerrainSize;\n" + _CELLS + f"""
layout(local_size_x=8, local_size_y=8) in;
layout(r32f, binding=0) readonly uniform image2D uEdge;
layout(r32f, binding=1) writeonly uniform image2D uShore;
const float SPREAD = {SPREAD:.6f};
const float HOLD = {HOLD:.6f};
const int REACH = 6; // cells, past three of the bell's widths
float inverseErf(float x) {{
    float l = log(max(1.0 - x * x, 1e-9)), t = 4.3307467 + 0.5 * l;                // 2 / (pi * 0.147)
    return sign(x) * sqrt(max(sqrt(max(t * t - l / 0.147, 0.0)) - t, 0.0));
}}
void main() {{
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(at, ivec2(NEON_SHORE_SIZE)))) return;
    int cell = max(1, int(round(shoreTexels())));
    float inCells = float(cell) / shoreTexels(), land = 0.0, whole = 0.0;
    for (int j = -REACH; j <= REACH; ++j) for (int i = -REACH; i <= REACH; ++i) {{
        float weight = exp(-float(i * i + j * j) * inCells * inCells / (2.0 * SPREAD * SPREAD));
        float edge = imageLoad(uEdge, clamp(at + ivec2(i, j) * cell, ivec2(0), ivec2(NEON_SHORE_SIZE - 1))).r;
        land += weight * clamp(0.5 - edge, 0.0, 1.0);
        whole += weight;
    }}
    float shore = 1.4142136 * SPREAD * inverseErf(1.0 - 2.0 * clamp(land / whole, 0.0005, 0.9995));
    // Held to the painted contour near it; a cell away that contour says only which side it is on.
    float own = imageLoad(uEdge, at).r;
    shore = clamp(shore, own - HOLD - 8.0 * smoothstep(0.5, 1.0, -own), own + HOLD + 8.0 * smoothstep(0.5, 1.0, own));
    vec2 uv = (vec2(at) + 0.5) / float(NEON_SHORE_SIZE);
    float bank = sceneHeightfieldBankDistance(uTerrain, uTerrainSize, uv) * float(uTerrainSize - 1);
    imageStore(uShore, at, vec4(mix(shore, max(shore, bank), smoothstep(3.0, 5.0, shore))));
}}
"""

#: The converted texts (one std140 block for the three), as Growth's entries are (``neon_growth_sites``).
_, (_LEVEL_SOURCE, _EDGE_SOURCE, _SMOOTH_SOURCE), NEON_SHORE_BLOCK = portable_program(
    None, tuple(without_initialisers(text) for text in (_level, _edge, _smooth)), block="NeonShore",
    samplers=NEON_SAMPLERS, binding=SCENE3D_COMPUTE_BLOCK_BINDING)
del _level, _edge, _smooth


def shore_groups() -> tuple[int, int, int]:
    """Every entry's groups: one invocation for each place of the image."""
    return NEON_SHORE_SIZE // 8, NEON_SHORE_SIZE // 8, 1


def shore_sources(grown: bool) -> dict[str, str]:
    """The entries' texts by name, in the order they run; only ``level`` reads a grown grid's overlay."""
    return {"level": _LEVEL_SOURCE if grown else ungrown_source(_LEVEL_SOURCE),
            "edge": _EDGE_SOURCE, "smooth": _SMOOTH_SOURCE}


__all__ = ["HOLD", "NEON_SHORE_BLOCK", "NEON_SHORE_SIZE", "SPREAD", "shore_groups", "shore_sources"]
