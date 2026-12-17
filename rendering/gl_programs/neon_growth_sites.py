"""Where Neon Lake's Growth stands on the land: each mound or spire settles on the crest it would have leaned against.

Growth's sites lie on a fixed lattice (``neon_terrain_reaction``), which knows nothing of the land under them: a spire
beside a hill's summit rose as a separate lobe on its shoulder, with two tips. Two compute entries of the native core
work out where the sites stand, from the very ground the mesh is drawn on (``NEON_GROUND_GLSL``, the same heightfield
texture):

- ``climb``: each site near the scene climbs to the highest ground within its reach, so the hill itself grows; a site
  left beside a summit goes on up to it; one the climb leaves on a steep slope gives way; flat land and water keep the
  lattice's place;
- ``settle``: one summit carries one site, the one the music wakes first; and each small patch of the land is given the
  sites that reach it, so a point of the land reads one or two instead of searching the nine cells round it.

They write one image the basin's and the skyline's stages read (``uGrowthSites``). Nothing in it follows the music, so
both run only when the land, Growth Shape, Growth Density or Terrain Height changes (the record's ``growth_ground``,
``shockwave_grid_values``); a frame pays for neither.
"""
from __future__ import annotations

from rendering.gl_programs.heightfield_glsl import HEIGHTFIELD_GLSL
from rendering.gl_programs.neon_lake_basin_program import (
    NEON_GROUND_GLSL, NEON_SAMPLERS, ungrown_source, without_initialisers)
from rendering.gl_programs.neon_terrain_reaction import (
    GROWTH_BLOCK, GROWTH_LATTICE_GLSL, GROWTH_PATCHES, GROWTH_SLOTS)
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING

#: How far a site climbs to the ground it stands on, in cells; one left beside a summit goes on at most SHARED_SUMMIT
#: further, so its bump ends within two cells of its lattice cell (``settle``'s search).
CLIMB = 0.7
#: The land's slope (world height per world unit) over which a site on a hillside gives way.
SLOPE_GIVES_WAY = (0.22, 0.42)
#: A summit closer than this (cells) to a site is the site's own. Two sites on one share it: the one the music wakes
#: first keeps it.
SHARED_SUMMIT = 0.45

# ``climb``: each cell's site as (its place in cells from the cell's corner, the share of its height it keeps, the hash
# of when it wakes). The outermost cells stay: past them every site stands at its own place, and the two must meet. The
# loose texts are gone once converted: what draws, bakes and is probed is the block form.
_climb = "#version 460 core\n" + HEIGHTFIELD_GLSL + NEON_GROUND_GLSL + GROWTH_LATTICE_GLSL + f"""
uniform float uHalfWidth;
uniform vec2 uLand; // height, static detail
layout(local_size_x=8, local_size_y=8) in;
layout(rgba32f, binding=0) writeonly uniform image2D uClimbed;
const float CLIMB = {CLIMB:.6f}, SHARED_SUMMIT = {SHARED_SUMMIT:.6f};
const float WORTH_A_STEP = 0.0001;                                // level land's rounding moves nothing
const vec2 SLOPE_GIVES_WAY = vec2({SLOPE_GIVES_WAY[0]:.6f}, {SLOPE_GIVES_WAY[1]:.6f});
const ivec2 SEARCH[3] = ivec2[3](ivec2(3, 12), ivec2(2, 8), ivec2(2, 8)); // rings and spokes, each pass finer
float growthGround(vec2 site, float cell) {{
    // The drawn land at Terrain Height 1 (0 on water), without its fixed fine detail: hills, not their grain.
    vec2 p = site * cell, uv = vec2(p.x / (2.0 * uHalfWidth) + 0.5, -p.y / SHOCKWAVE_DEPTH);
    float base = basinBase(uv);
    return sceneHeightfieldWater(base) ? 0.0 : basinCurve(uv) * smoothstep(0.0, 0.015, base);
}}
float growthFirm(vec2 site, float cell) {{
    // The share of its height a site keeps on the slope it stands on.
    const vec2 step = vec2(0.06, 0.0);
    vec2 rise = vec2(growthGround(site + step.xy, cell) - growthGround(site - step.xy, cell),
                     growthGround(site + step.yx, cell) - growthGround(site - step.yx, cell));
    return 1.0 - smoothstep(SLOPE_GIVES_WAY.x, SLOPE_GIVES_WAY.y, length(rise) * uLand.x / (2.0 * step.x * cell));
}}
void main() {{
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(at, GROWTH_BLOCK))) return;
    vec2 corner = vec2(at + GROWTH_FIRST);
    float cell = growthCell();
    vec2 home = growthHome(reactionSite(at + GROWTH_FIRST, GROWTH_SEED)), best = home;
    float top = growthGround(corner + home, cell), reach = CLIMB;
    for (int k = 0; k < 3; ++k) {{
        vec2 from = best;
        for (int ring = 1; ring <= SEARCH[k].x; ++ring) for (int spoke = 0; spoke < SEARCH[k].y; ++spoke) {{
            float turn = 6.28318531 * float(spoke) / float(SEARCH[k].y);
            vec2 way = from + reach * float(ring) / float(SEARCH[k].x) * vec2(cos(turn), sin(turn)) - home;
            way *= min(1.0, CLIMB / max(length(way), 1e-6));          // never past the whole climb from home
            float height = growthGround(corner + home + way, cell);
            if (height > top + WORTH_A_STEP) {{ top = height; best = home + way; }}
        }}
        reach /= 1.5 * float(SEARCH[k].x);
    }}
    float share = 1.0;
    if (any(equal(at, ivec2(0))) || any(equal(at, GROWTH_BLOCK - 1))) best = home;
    else if (top > 0.0) {{
        share = growthFirm(corner + best, cell);
        // Its climb may end on a shoulder, where it would raise a second tip beside the summit and keep the summit's
        // own site from it: a summit this near (higher ground with lower round it, not merely more slope) is where it
        // stands. Not within two cells of the block's edge: past it every site stands at its own place.
        if (share > 0.0 && all(greaterThan(at, ivec2(1))) && all(lessThan(at, GROWTH_BLOCK - 2))) {{
            const float LOOK = 1.12 * SHARED_SUMMIT;                      // past it, so a slope's top lies outside
            vec2 stop = best, summit = best;
            reach = LOOK;
            for (int k = 0; k < 3; ++k) {{
                vec2 from = summit;
                for (int ring = 1; ring <= 4; ++ring) for (int spoke = 0; spoke < 12; ++spoke) {{
                    float turn = 6.28318531 * float(spoke) / 12.0;
                    vec2 way = from + reach * float(ring) / 4.0 * vec2(cos(turn), sin(turn)) - stop;
                    way *= min(1.0, LOOK / max(length(way), 1e-6));
                    float height = growthGround(corner + stop + way, cell);
                    if (height > top + WORTH_A_STEP) {{ top = height; summit = stop + way; }}
                }}
                reach /= 6.0;
            }}
            if (length(summit - stop) < SHARED_SUMMIT) {{
                best = summit;
                share *= growthFirm(corner + best, cell);
            }}
        }}
    }}
    imageStore(uClimbed, at, vec4(best, share, reactionSite(at + GROWTH_FIRST, GROWTH_KIND_SEED).x));
}}
"""

# ``settle``: what the land reads, a patch of it at a time: (a site's place in cells from the block's corner, its radius,
# its kind), the sites that reach the patch first, then a zero radius.
_settle = "#version 460 core\n" + GROWTH_LATTICE_GLSL + f"""
layout(local_size_x=8, local_size_y=8) in;
layout(rgba32f, binding=0) readonly uniform image2D uClimbed;
layout(rgba32f, binding=1) writeonly uniform image2D uSites;
const float SHARED_SUMMIT = {SHARED_SUMMIT:.6f};
float growthShare(ivec2 at, vec4 own) {{
    // A climb ends at most 1.95 cells from its corner, so no summit is shared further than three cells away. Of two
    // sites there, the later waker leaves the earlier what that one keeps, so they never stand side by side.
    float share = own.z;
    for (int j = -3; j <= 3; ++j) for (int i = -3; i <= 3; ++i) {{
        ivec2 near = at + ivec2(i, j);
        if ((i == 0 && j == 0) || any(lessThan(near, ivec2(0))) || any(greaterThanEqual(near, GROWTH_BLOCK))) continue;
        vec4 other = imageLoad(uClimbed, near);
        if (distance(vec2(i, j) + other.xy, own.xy) >= SHARED_SUMMIT) continue;
        if (other.w < own.w || (other.w == own.w && (j < 0 || (j == 0 && i < 0)))) share = min(share, 1.0 - other.z);
    }}
    return share;
}}
void main() {{
    ivec2 here = ivec2(gl_GlobalInvocationID.xy), home = here / GROWTH_PATCHES;
    vec2 low = vec2(here) / float(GROWTH_PATCHES), high = low + 1.0 / float(GROWTH_PATCHES);
    int slot = 0;
    for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {{
        if (slot == GROWTH_SLOTS) break;
        ivec2 at = home + ivec2(i, j), c = at + GROWTH_FIRST;
        vec3 site = reactionSite(c, GROWTH_SEED);
        vec3 kind = reactionSite(c, GROWTH_KIND_SEED);
        vec2 place = growthHome(site);
        bool inside = all(greaterThanEqual(at, ivec2(0))) && all(lessThan(at, GROWTH_BLOCK));
        vec4 own = inside ? imageLoad(uClimbed, at) : vec4(place, 1.0, kind.x);   // past the block: its own place
        vec2 centre = vec2(at) + own.xy;
        float radius = growthRadius(site);
        if (length(max(max(low - centre, centre - high), 0.0)) >= radius) continue;        // reaches none of the patch
        float share = inside ? growthShare(at, own) : 1.0;
        if (share <= 0.0) continue;
        imageStore(uSites, here + ivec2(0, slot * GROWTH_BLOCK.y * GROWTH_PATCHES),
                   vec4(centre, radius, growthKindPacked(kind.x, share * (0.55 + 0.45 * kind.y))));
        ++slot;
    }}
    if (slot < GROWTH_SLOTS) imageStore(uSites, here + ivec2(0, slot * GROWTH_BLOCK.y * GROWTH_PATCHES), vec4(0.0));
}}
"""

#: The converted texts (one std140 block for both), as the basin's are (``neon_lake_basin_program``).
_, (NEON_GROWTH_CLIMB_SOURCE, NEON_GROWTH_SETTLE_SOURCE), NEON_GROWTH_BLOCK = portable_program(
    None, (without_initialisers(_climb), without_initialisers(_settle)), block="NeonGrowth",
    samplers=NEON_SAMPLERS, binding=SCENE3D_COMPUTE_BLOCK_BINDING)
del _climb, _settle


def growth_image_size() -> tuple[int, int]:
    """The land's image of settled sites: the block's patches across, a slot for each block of its rows."""
    return GROWTH_BLOCK[0] * GROWTH_PATCHES, GROWTH_BLOCK[1] * GROWTH_PATCHES * GROWTH_SLOTS


def growth_groups() -> tuple[int, int, int]:
    """``settle``'s groups: one invocation for each patch of the block (``climb`` runs over its own image)."""
    return GROWTH_BLOCK[0] * GROWTH_PATCHES // 8, GROWTH_BLOCK[1] * GROWTH_PATCHES // 8, 1


def growth_sources(grown: bool) -> dict[str, str]:
    """The two entries' texts by name; a grid the brush never grew takes the build that reads no overlay
    (``neon_program``)."""
    climb = NEON_GROWTH_CLIMB_SOURCE if grown else ungrown_source(NEON_GROWTH_CLIMB_SOURCE)
    return {"climb": climb, "settle": NEON_GROWTH_SETTLE_SOURCE}


__all__ = ["CLIMB", "NEON_GROWTH_BLOCK", "NEON_GROWTH_CLIMB_SOURCE", "NEON_GROWTH_SETTLE_SOURCE",
           "SHARED_SUMMIT", "SLOPE_GIVES_WAY", "growth_groups", "growth_image_size",
           "growth_sources"]
