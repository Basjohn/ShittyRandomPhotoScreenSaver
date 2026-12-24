"""Framed basin projection and terrain/water shaders over shared Scene3D owners.

Neon Lake (mode id ``shockwave_grid``; its keys, runtime and Settings are ``shockwave_grid_*``) is mapped
in ``Docs/Reference/Naming.md``; ``SHOCKWAVE_*`` here are its onset waves, not the mode's old name.

Authored base height alone classifies water. Its travelling waves join the visible
shore through the shallow fringe; dry land retains its independent bounded lift.
The view is the shared framed physical camera (``core.settings.framed_camera``): orbit, dolly, pan and
flight move a real eye over the land; audio cannot change framing or target sizing.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from core.settings import framed_camera as fc
from core.settings.neon_lake_camera import SPEC, floor_reaction, terrain_floor
from core.constants.neon_lake_world import (
    CONTINUATION_DESCENT, DISTANT_CURVATURE, DISTANT_FLAT, FAR_BANK, FAR_BANK_REACH, FAR_HILLS, FAR_PLANE, SHORE_FOOT, SHORE_HEIGHT,
    WATER_PEAK,
)
from rendering.gl_programs.heightfield_glsl import HEIGHTFIELD_GLSL, HEIGHTFIELD_WIRE_GLSL
from rendering.gl_programs.heightfield_volume_glsl import HEIGHTFIELD_VOLUME_GLSL
from rendering.gl_programs.heightfield_glsl import HEIGHTFIELD_GLSL as _SKY_HEIGHTFIELD_GLSL
from rendering.gl_programs.neon_celestial import NEON_CELESTIAL_GLSL, NEON_SKY_MAP_GLSL
from rendering.gl_programs.neon_terrain_reaction import REACTION_GLSL
from rendering.gl_programs.neon_rays import BEAM_NOISE_GLSL, ECLIPSE_BEAMS_GLSL
from rendering.gl_programs.neon_struck_water import RAINED_WATER_GLSL
from rendering.gl_programs.neon_swell import SWELL_GLSL
from rendering.gl_programs.neon_vertex_trace import TRACE_EDGE_GLSL, TRACE_GLSL, TRACE_LIGHT, TRACE_MARK_GROWTH
from rendering.gl_programs.neon_lake_basin_options import NEON_LAKE_MAX_BANDS
from rendering.gl_programs.scene3d import SCENE3D_GLSL, SCENE3D_ORBIT_GLSL, SCENE_OUTPUT_DITHER_GLSL
from rendering.gl_programs.shockwave_grid_program import (
    SHOCKWAVE_DEPTH, SHOCKWAVE_EVENTS, SHOCKWAVE_WAVE_GLSL, SHOCKWAVE_HALF_WIDTH,
)



def basin_pixel_scale(matrix, viewport) -> float:
    """Physical pixels per item unit, from Quick's actual affine item transform.

    The viewport belongs to the whole window, not the framed card. Dividing
    that window's width by the card width makes marks grow as a card shrinks.
    Area scale also preserves uniform marks under a rotated item transform.
    """
    determinant = matrix[0] * matrix[5] - matrix[1] * matrix[4]
    return math.sqrt(abs(determinant) * viewport[2] * viewport[3]) / (2.0 * abs(matrix[15]))


#: The widest cell of the ground's lattice at a place: this much of the basin, and this much more for each basin past
#: the authored land (``neon_lake_basin_mesh._axis``).
UNSEEN_CELL = (0.05, 0.12)


@dataclass(frozen=True, slots=True)
class BasinView:
    """One frame's physical camera (the shared framed-camera standard) on the card's interior ``field``."""
    eye: tuple[float, float, float]
    right: tuple[float, float, float]
    up: tuple[float, float, float]
    back: tuple[float, float, float]
    tan: tuple[float, float]
    field: tuple[float, float, float, float]

    def view(self, point) -> tuple[float, float, float]:
        rel = tuple(p - e for p, e in zip(point, self.eye))
        return tuple(sum(a * b for a, b in zip(rel, axis)) for axis in (self.right, self.up, self.back))

    def depth(self, point) -> float:
        return -self.view(point)[2]

    def item_point(self, point) -> tuple[float, float]:
        """CPU mirror of basinItem (callers check ``depth`` first for points behind the eye)."""
        x, y, z = self.view(point)
        depth = max(-z, 1e-6)
        fx, fy, width, height = self.field
        return (fx + 0.5 * width + 0.5 * width * x / (depth * self.tan[0]),
                fy + 0.5 * height - 0.5 * height * y / (depth * self.tan[1]))

    def ray(self, u: float, v: float) -> tuple[float, float, float]:
        """World direction through card interior UV (v down), as the sky shader casts it."""
        nx, ny = (2.0 * u - 1.0) * self.tan[0], (1.0 - 2.0 * v) * self.tan[1]
        d = tuple(nx * r + ny * up - b for r, up, b in zip(self.right, self.up, self.back))
        norm = math.sqrt(sum(c * c for c in d))
        return tuple(c / norm for c in d)


def orbit_view(turn: float, tilt: float, field=(0.0, 0.0, 1800.0, 1000.0), *, scale: float = 1.0,
               pan=(0.0, 0.0), fov: float = 30.0, position=(0.0, 0.0, 0.0)) -> BasinView:
    """A view from settings-unit pose values with no terrain floor (tools and contracts)."""
    axes = fc.camera_axes(SPEC, turn, tilt)
    eye, _offset = fc.resolve_camera_position(SPEC, turn, tilt, scale, pan[0], pan[1], fov, position, axes=axes)
    tan = fc.viewport_tangents(fov, field[2] / field[3], 1., SPEC.fov_range)
    return BasinView(eye, axes[:3], axes[3:6], axes[6:9], tan, tuple(field))


# The newest eye and what it was resolved from (the terrain record by identity, the pose and floor inputs by value).
# The camera floor reads the terrain's cells round the eye; its inputs change only with the terrain, the brush, the
# Terrain Reaction amounts and the camera, so a frame at rest reuses the eye instead of evaluating the floor again.
_EYE_MEMO: list = [None, None, None]


def basin_view(parameters, field, *, aperture_scale: float = 1.) -> BasinView:
    """Shared physical eye over the fixed terrain; only the observed aperture can resize."""
    def get(name):
        return parameters["shockwave_grid_" + name]
    aspect = field[2] / field[3]
    turn, tilt, fov = float(get("turn")), float(get("tilt")), float(get("camera_fov"))
    axes = fc.camera_axes(SPEC, turn, tilt)
    terrain, height, reaction = get("terrain"), float(get("terrain_height")), floor_reaction(parameters)
    pose = (turn, tilt, float(get("scene_scale")), float(get("scene_pan_x")), float(get("scene_pan_y")), fov,
            tuple(float(v) for v in get("camera_position")), height, reaction)
    if _EYE_MEMO[0] is terrain and _EYE_MEMO[1] == pose:
        eye = _EYE_MEMO[2]
    else:
        eye, _offset = fc.resolve_camera_position(
            SPEC, *pose[:6], get("camera_position"), None,
            terrain_floor(terrain, height, SHOCKWAVE_HALF_WIDTH, reaction), axes=axes)
        _EYE_MEMO[:] = [terrain, pose, eye]
    tan = fc.viewport_tangents(fov, aspect, aperture_scale, SPEC.fov_range)
    return BasinView(eye, axes[:3], axes[3:6], axes[6:9], tan, tuple(field))




# The authored grid may reach past the basin toward the horizon: grid uv = (basin uv + xy) * z.
# Every distance and constant in these shaders is in basin uv; only heightfield reads convert.
# A program that never sets the uniform sees the identity (an unextended grid).
# The generated landscape (continuation, far hills, distant curvature, the fade of detail and glow) belongs to the
# authored origin: the square the grid had before the terrain brush grew it (uTerrainOrigin, in grid uv; the whole
# grid otherwise). Stored cells past the origin lie over that landscape, so growing the grid moves nothing.
# A program compiled with NEON_LAKE_UNGROWN (``neon_program``, for a grid the brush never grew) takes the whole grid
# as its origin: every grown-grid branch is a constant and compiles away, so an ungrown grid pays nothing for them;
# its overlay sampler (uTerrainDelta) is not declared at all, so a build that binds every declared sampler (the
# native core's) binds none for it.
_GRID_GLSL = """
uniform vec3 uTerrainGrid = vec3(0.0, 0.0, 1.0);
uniform vec4 uTerrainOrigin = vec4(0.0, 0.0, 1.0, 1.0);
#ifdef NEON_LAKE_UNGROWN
#define NEON_TERRAIN_ORIGIN vec4(0.0, 0.0, 1.0, 1.0)
bool basinGrown() { return false; }
#else
#define NEON_TERRAIN_ORIGIN uTerrainOrigin
bool basinGrown() { return uTerrainOrigin != vec4(0.0, 0.0, 1.0, 1.0); }
#endif
vec2 basinGrid(vec2 uv) { return (uv + uTerrainGrid.xy) * uTerrainGrid.z; }
#define SCENE_HEIGHTFIELD_GRID(uv) basinGrid(uv)
// Distance outside the authored origin, in basin uv (0 on it).
float basinOutside(vec2 uv) {
    vec2 grid = basinGrid(uv);
    return length(grid - clamp(grid, NEON_TERRAIN_ORIGIN.xy, NEON_TERRAIN_ORIGIN.zw)) / uTerrainGrid.z;
}
// Distance past the stored grid, in basin uv (0 on it): the same as basinOutside until the brush grows the grid.
float basinPastGrid(vec2 uv) {
    vec2 grid = basinGrid(uv);
    return length(grid - clamp(grid, vec2(0.0), vec2(1.0))) / uTerrainGrid.z;
}
"""

# The land past the authored grid, as constants and as ground.
_FAR_LAND_GLSL = f"""
const float SHOCKWAVE_DEPTH = {SHOCKWAVE_DEPTH:.6f};
const float WATER_PEAK = {WATER_PEAK:.6f};
const float LAND_CONTOUR_SPACING = 0.03; // Contour Lines: world depth between the range's wireframe rows
// Contour Lines' land: the raised ground beyond the basin's near edge (the range and its foothills), not the
// dunes in front of it nor the low banks. Shared by the lines and the marks that give way to them.
float basinContourRegion(vec2 uv,float base) {{ return smoothstep(0.15,0.3,base)*smoothstep(0.0,0.08,uv.y); }}
const vec2 FAR_HILLS_LEVEL = vec2({FAR_HILLS[0]:.6f}, {FAR_HILLS[1]:.6f});
const vec4 FAR_HILLS_WAVE = vec4({FAR_HILLS[2]:.6f}, {FAR_HILLS[3]:.6f}, {FAR_HILLS[4]:.6f}, {FAR_HILLS[5]:.6f});
const float DISTANT_FLAT = {DISTANT_FLAT:.6f};
const vec2 CONTINUATION_DESCENT = vec2({CONTINUATION_DESCENT[0]:.6f}, {CONTINUATION_DESCENT[1]:.6f});
const float DISTANT_CURVATURE = {DISTANT_CURVATURE:.6f};
const float FAR_PLANE_DISTANCE = {FAR_PLANE:.6f};
// The broad hills the land settles into toward the horizon (mirrored in neon_terrain_extent and the editor).
float basinFarHills(vec2 uv) {{
    return FAR_HILLS_LEVEL.x+FAR_HILLS_LEVEL.y*sin(FAR_HILLS_WAVE.x*uv.x+FAR_HILLS_WAVE.y*uv.y)
                                              *cos(FAR_HILLS_WAVE.z*uv.y-FAR_HILLS_WAVE.w*uv.x);
}}
"""

_PROJECTION = _GRID_GLSL + _FAR_LAND_GLSL + f"""
uniform mat4 uMatrix;
uniform vec4 uField;
// The shared framed physical camera (core.settings.framed_camera): eye and right/up/back world axes,
// and tan of the half field of view on x and y.
uniform vec3 uEye;
uniform vec3 uRight;
uniform vec3 uUp;
uniform vec3 uBack;
uniform vec2 uTan;
uniform float uHalfWidth;
uniform float uHorizon;
uniform int uBarCount;
uniform float uBars[{NEON_LAKE_MAX_BANDS}];
uniform float uHeightScale;
"""
_POSE = """
vec3 basinViewPoint(vec3 world) {
    vec3 rel = world - uEye;
    return vec3(dot(rel, uRight), dot(rel, uUp), dot(rel, uBack));
}
vec2 basinItem(vec3 world) {
    vec3 v = basinViewPoint(world);
    float depth = max(-v.z, 1e-6);
    return uField.xy + 0.5 * uField.zw + 0.5 * uField.zw * vec2(v.x / (depth * uTan.x), -v.y / (depth * uTan.y));
}
vec3 basinUnview(vec3 v) {
    return v.x * uRight + v.y * uUp + v.z * uBack;
}
// True homogeneous camera projection for the overscanned landscape: keep the numerator
// linear in view position and let GL clip at the near plane (flattening to pixel XY
// before clipping divides by negative/near-zero depths and produces giant sheets).
const float BASIN_NEAR = 0.04;
float basinFar() { return FAR_PLANE_DISTANCE; }
vec4 basinClip(vec3 world) {
    vec3 v = basinViewPoint(world);
    float depth = -v.z;
    vec2 centre = uField.xy + 0.5 * uField.zw;
    vec2 numerator = 0.5 * uField.zw * vec2(v.x / uTan.x, -v.y / uTan.y);
    vec4 clip = uMatrix * vec4(centre * depth + numerator, 0.0, depth);
    float farPlane = basinFar();
    clip.z = ((farPlane + BASIN_NEAR) * depth - 2.0 * farPlane * BASIN_NEAR) / (farPlane - BASIN_NEAR);
    return clip;
}
"""

# Depth Scale: vertex marks and ridge lines drawn as if on the land itself, growing toward the camera from
# their ordinary on-screen size at BASIN_DEPTH_REFERENCE scene units to at most BASIN_DEPTH_GROWTH_MAX times
# it. Farther marks keep their size, so no mark ever shrinks below the authored physical-pixel diameter.
BASIN_DEPTH_REFERENCE = 2.4
BASIN_DEPTH_GROWTH_MAX = 3.0
_DEPTH_SCALE = f"""
const float BASIN_DEPTH_REFERENCE = {BASIN_DEPTH_REFERENCE:.6f};
const float BASIN_DEPTH_GROWTH_MAX = {BASIN_DEPTH_GROWTH_MAX:.6f};
uniform float uDepthScale; // 0 keeps marks and ridge lines one size on screen
float basinDepthGrowth(float depth) {{
    return 1.0+uDepthScale*(clamp(BASIN_DEPTH_REFERENCE/max(depth,1e-3),1.0,BASIN_DEPTH_GROWTH_MAX)-1.0);
}}
"""

SHORE_HEIGHT_GLSL = """
#ifndef BASIN_SHORE_HEIGHT
#define BASIN_SHORE_HEIGHT """ + str(SHORE_HEIGHT) + """
#endif
"""

# The still ground: the stored cells, the land generated past them and a grown grid's overlay, as the basin, the
# skyline and the entries that settle Growth's sites (``neon_growth_sites``) all read it.
_GROUND_GLSL = """
uniform sampler2D uTerrain;
#ifndef NEON_LAKE_UNGROWN
uniform sampler2D uTerrainDelta; // a grown grid's overlay (read only while basinGrown())
#endif
uniform int uTerrainSize;
// The artist owns only 0..1. Continue that exact boundary into deterministic
// land rather than indefinitely clamping a last row of hills (or water).
// The origin's own cells, read as the grid's edge was before the grid grew past it: samples stop at the origin's
// square. An ungrown grid takes the ordinary samplers (the origin is the texture).
ivec4 basinOriginCells() { return ivec4(round(NEON_TERRAIN_ORIGIN*float(uTerrainSize-1))); }
vec2 basinOriginTexel(vec2 grid) {
    // Points on the origin's edge sit on a cell line: snap them, or one side's cells leak into the other's.
    vec2 p=grid*float(uTerrainSize-1), whole=round(p);
    return mix(p,whole,lessThan(abs(p-whole),vec2(1e-3)));
}
float basinOriginHeight(vec2 grid) {
    if (!basinGrown()) return sceneHeightfield(uTerrain,uTerrainSize,grid);
    ivec4 cells=basinOriginCells();
    vec2 p=clamp(basinOriginTexel(grid),vec2(cells.xy),vec2(cells.zw));
    ivec2 c0=min(ivec2(floor(p)),cells.zw), c1=min(c0+1,cells.zw);
    vec2 f=p-vec2(c0);
    // Water is decided on the origin's own cells alone, exactly: the filtered read below may weigh in a
    // neighbouring cell past the origin by a rounding step.
    float exact=mix(mix(texelFetch(uTerrain,c0,0).r,texelFetch(uTerrain,ivec2(c1.x,c0.y),0).r,f.x),
                    mix(texelFetch(uTerrain,ivec2(c0.x,c1.y),0).r,texelFetch(uTerrain,c1,0).r,f.x),f.y);
    if (exact==0.0) return 0.0;
    // The height itself is the same filtered read the edge had before the grid grew (the snapped texel sits on
    // the origin's own row or column), so the generated land does not shift by a filtering step.
    return max(textureLod(uTerrain,(p+0.5)/float(uTerrainSize),0.0).r,1e-30);
}
float basinOriginCurve(vec2 grid) {
    if (!basinGrown()) return sceneHeightfieldCurve(uTerrain,uTerrainSize,grid);
    ivec4 cells=basinOriginCells();
    vec2 p=clamp(basinOriginTexel(grid),vec2(cells.xy),vec2(cells.zw));
    ivec2 cell=ivec2(floor(p));
    vec4 wx=sceneHeightfieldWeights(p.x-float(cell.x)),wy=sceneHeightfieldWeights(p.y-float(cell.y));
    float height=0.0;
    for (int y=0;y<4;++y) for (int x=0;x<4;++x)
        height+=wx[x]*wy[y]*texelFetch(uTerrain,clamp(cell+ivec2(x-1,y-1),cells.xy,cells.zw),0).r;
    return height;
}
float basinContinuation(vec2 uv) {
    vec2 grid=basinGrid(uv);
    vec2 edge=clamp(grid,NEON_TERRAIN_ORIGIN.xy,NEON_TERRAIN_ORIGIN.zw);
    vec2 delta=grid-edge;
    float distance=length(delta)/uTerrainGrid.z;
    float boundary=basinOriginHeight(edge);
    if (distance<1e-6) return boundary;
    // Water reaching the grid's edge keeps flowing outward to the horizon (a painted stream or coast),
    // never stopping at a wall of rolling land; dry edges roll away as before.
    if (sceneHeightfieldWater(boundary)) return 0.0;
    vec2 inward=clamp(edge-sign(delta)/float(uTerrainSize-1),NEON_TERRAIN_ORIGIN.xy,NEON_TERRAIN_ORIGIN.zw);
    float interior=basinOriginHeight(inward);
    // Continue the local edge derivative only in a thin transition strip.
    // Retaining the last border height indefinitely made tall ridges look like
    // mountain-shaped extrusion running to the end of the world.
    float slope=clamp((boundary-interior)*float(uTerrainSize-1)*uTerrainGrid.z,-0.8,0.8);
    float nearSlope=0.20*slope*min(distance,0.16);
    float descent=smoothstep(CONTINUATION_DESCENT.x,CONTINUATION_DESCENT.y,distance);
    // A broad, low rolling *landform*, not the infinitely extruded editor
    // border or a perfectly flat far plane. Gentle undulations give the
    // accepted depth-tested skyline a natural distant silhouette.
    float backgroundHeight=0.12+0.065*sin(2.7*uv.x+1.7*uv.y)
                            *cos(2.4*uv.y-0.8*uv.x)
                            +0.040*sin(1.1*uv.y-2.3*uv.x);
    // The boundary and its derivative are exact at distance zero; well away
    // from it the surface turns into subdued rolling ground, never a wall.
    float rolling=max(0.025,mix(boundary+nearSlope,backgroundHeight,descent));
    return mix(rolling,basinFarHills(uv),smoothstep(1.1,2.2,distance));
}
// The generated landscape's smooth surface: the origin's cubic on it, its continuation past it.
float basinGeneratedCurve(vec2 uv) {
    vec2 edge=clamp(basinGrid(uv),NEON_TERRAIN_ORIGIN.xy,NEON_TERRAIN_ORIGIN.zw);
    if (basinOutside(uv)<1e-6) return basinOriginCurve(edge);
    float base=basinOriginHeight(edge);
    if (sceneHeightfieldWater(base)) return 0.0;
    // Exactly continuous with the cubic surface at the editor boundary.
    float boundary=basinOriginCurve(edge);
    float continued=max(0.0,boundary+basinContinuation(uv)-base);
    return mix(continued,basinFarHills(uv),smoothstep(1.1,2.2,basinOutside(uv)));
}
// A grown grid's cells past the origin are an overlay on the generated land: the scene adds each cell's delta
// (stored minus generated, uTerrainDelta: zero wherever the brush never painted), smoothed by the land's own cubic.
// Past the grid's edge the edge's delta eases out over the continuation's descent, so paint never ends in a wall.
// Returns how much of the delta applies at uv (0: none can) and the grid uv to read it at.
float basinOverlay(vec2 uv,out vec2 edge) {
    vec2 grid=basinGrid(uv);
    edge=clamp(grid,vec2(0.0),vec2(1.0));
    // Well inside the origin no grown cell is within the cubic's reach.
    vec2 inner=min(grid-NEON_TERRAIN_ORIGIN.xy,NEON_TERRAIN_ORIGIN.zw-grid)*float(uTerrainSize-1);
    if (min(inner.x,inner.y)>=2.0) return 0.0;
    return 1.0-smoothstep(CONTINUATION_DESCENT.x,CONTINUATION_DESCENT.y,length(grid-edge)/uTerrainGrid.z);
}
float basinBase(vec2 uv) {
    // On the origin: its stored cells. Past it: the generated land, under the grown cells' overlay.
    if (basinOutside(uv)<1e-6) return sceneHeightfield(uTerrain,uTerrainSize,basinGrid(uv));
    float generated=basinContinuation(uv);
#ifdef NEON_LAKE_UNGROWN
    return generated;
#else
    if (!basinGrown()) return generated;
    // Water is the stored cells' own (bilinear zero) on the grid and the generated land's past it.
    if (basinPastGrid(uv)<1e-6) {
        if (sceneHeightfieldWater(sceneHeightfield(uTerrain,uTerrainSize,basinGrid(uv)))) return 0.0;
    } else if (sceneHeightfieldWater(generated)) return 0.0;
    vec2 edge;
    float overlay=basinOverlay(uv,edge);
    if (overlay<=0.0) return max(generated,1e-6);
    return max(1e-6,generated+overlay*sceneHeightfield(uTerrainDelta,uTerrainSize,edge));
#endif
}
float basinCurve(vec2 uv) {
    float generated=basinGeneratedCurve(uv);
#ifdef NEON_LAKE_UNGROWN
    return generated;
#else
    if (!basinGrown()) return generated;
    vec2 edge;
    float overlay=basinOverlay(uv,edge);
    if (overlay<=0.0) return generated;
    if (basinPastGrid(uv)>=1e-6 && sceneHeightfieldWater(basinContinuation(uv))) return generated;
    return max(0.0,generated+overlay*sceneHeightfieldCurve(uTerrainDelta,uTerrainSize,edge));
#endif
}
"""
#: The ground alone, for a program that draws nothing (after ``HEIGHTFIELD_GLSL``).
NEON_GROUND_GLSL = _GRID_GLSL + _FAR_LAND_GLSL + _GROUND_GLSL

_DISTANT_DROP_GLSL = """
// The shallow convex distant world: everything past the authored basin's immediate continuation falls away
// toward a real horizon, water included (a stream carried on from the grid's edge stayed flat while the land
// beside it fell, and stood above it as a long raised causeway to the horizon).
float basinDistantDrop(vec2 uv) {
    float distance=max(0.0,basinOutside(uv)-DISTANT_FLAT);
    return DISTANT_CURVATURE*distance*distance;
}
// Programs that read the distant land let the sky's horizon glow follow its real horizon (neon_celestial).
#define BASIN_HAS_DISTANT_LAND 1
"""
# The far land alone, for what needs only the horizon it makes (``neon_sky_map``).
NEON_FAR_GROUND_GLSL = _GRID_GLSL + _FAR_LAND_GLSL + _DISTANT_DROP_GLSL

_TERRAIN = SHORE_HEIGHT_GLSL + REACTION_GLSL + _GROUND_GLSL + SWELL_GLSL + """
uniform vec2 uLand; // height, static detail
uniform vec2 uTime;  // the scene's clock (steady_clock)
uniform float uWaterDetail;
uniform sampler2D uShoreMap; // the visible shoreline as one smooth curve (neon_shore): cells from it, above 0 over water
uniform int uPass; // 0 reflected land, 1 complete surface
uniform int uMarks; // surface or unique displaced vertices
uniform int uDepthOnly; // shared surface depth prepass for celestial transmission
uniform float uPointPx;
float basinShore(vec2 uv) { return textureLod(uShoreMap,basinGrid(uv),0.0).r; }
// Whether water covers a place: up to the shoreline on the authored origin, by the generated land past it.
bool basinWet(vec2 uv,float base,float shore) {
    return basinOutside(uv)<1e-6 ? shore>0.0 : sceneHeightfieldWater(base);
}
const float SHORE_FOOT = """ + str(SHORE_FOOT) + """; // cells over which the land rises from the shoreline
const float FAR_BANK = """ + str(FAR_BANK) + ", FAR_BANK_REACH = " + str(FAR_BANK_REACH) + """; // past the origin, over its own height instead
const float SHORE_WAVE = 1.0; // cells over which the waves settle onto it
float basinDetailFade(vec2 uv) {
    // Detail and glow carry well out over the land toward the horizon before settling into its haze.
    return 1.0-smoothstep(1.2,4.5,basinOutside(uv));
}
float basinDistanceFade(vec2 uv) {
    // Land keeps full coverage everywhere, toward the camera too (2026-11-05): it reaches the horizon all round,
    // and the camera floor's collision keeps the near plane out of it, so the old camera-facing skirt fade only
    // left land floating over the sky once the eye could roam past it. Only detail fades with distance. The sky is
    // drawn only where no land stands (21 Dec 2026), so land that faded again would show nothing behind it.
    return 1.0;
}
float basinDetail(vec2 p) {
    // Fixed spatial detail: never animated or driven by audio.
    return 0.5 + 0.25*sin(19.0*p.x + 7.0*p.y) + 0.25*cos(23.0*p.y - 9.0*p.x);
}
float basinEnergy(vec2 uv) {
    if (uBarCount <= 0 || uHorizon <= 0.0) return 0.0;
    float f=clamp(uv.x,0.0,0.9999)*float(uBarCount)-0.5;
    int i0=clamp(int(floor(f)),0,uBarCount-1),i1=min(i0+1,uBarCount-1);
    float level=mix(uBars[i0],uBars[i1],fract(f));
    return clamp(pow(clamp(level,0.0,1.0),1.15)*clamp(uHeightScale,1.0,1.85),0.0,1.0)*uHorizon/0.6;
}
""" + _DISTANT_DROP_GLSL + """const vec2 SPIRE_HIT = vec2(0.05, 0.85);
// How far Growth raised the last land point asked for (Spire Glow's measure): 0 to 1 for the tallest spires, less for
// mounds (they stand lower), and eased against Growth's own amount, so a low Growth still shows its glow.
float basinRaised = 0.0;
float basinLandHeight(vec2 uv,float base,float curved) {
    vec2 p=vec2((uv.x*2.0-1.0)*uHalfWidth,-uv.y*SHOCKWAVE_DEPTH);
    // The land rises from the smooth shoreline: from the painted cells' own edge its foot was a staircase of walls.
    float foot=mix(smoothstep(0.0,SHORE_FOOT,-basinShore(uv)),smoothstep(0.0,FAR_BANK,base),
                   smoothstep(0.0,FAR_BANK_REACH,basinOutside(uv)));
    float height=curved*foot*uLand.x*(1.0+0.16*uLand.y*basinDetail(p));
    // Terrain Reaction reshapes the land by the music: zero at the shore, never below a floor
    // share of its authored height, faded with the distant continuation's detail.
    if (uReaction.x>0.0) {
        // Zero at the water and easing in up the bank over the smooth land's own rise: on the cells' height alone
        // it came in within a quarter of a cell, and a strong reshaping stood as a wall along the shore.
        float land=foot*smoothstep(0.0,0.08,base)*smoothstep(BASIN_SHORE_HEIGHT,0.10,curved)*basinDetailFade(uv);
        // Its patterns and Growth lift (or lower) the land.
        float authored=height;
        float room=(1.0-REACTION_FLOOR)*authored;
        float growth=basinGrowth(p);
        // Growth Region: far land only (past the authored terrain's edge) or by elevation through the shaper's
        // curve. Everywhere (0) weighs nothing, so the usual Growth is untouched.
        if (growth>0.0 && uGrowthPlace.y>0.5)
            growth*=uGrowthPlace.y<1.5 ? smoothstep(GROWTH_FAR_LAND.x,GROWTH_FAR_LAND.y,basinOutside(uv))
                                       : reactionBiasAt(curved);
        if (growth>0.0) basinRaised=land*growth/(GROWTH_HEIGHT.y*sqrt(uReactionForms.x));
        else basinRaised=0.0;
        float change=uLand.x*(basinReaction(uv,curved,p,land)+land*growth);
        // Downward, the change eases onto the floor share instead of stopping at it: a hard stop creased the
        // land along the line where it was reached.
        height+=change<0.0 ? -room*tanh(-change/max(room,1e-6)) : change;
        // Indents carve bowls into what stands there, onto their own lower floor.
        float press=land*basinIndent(p);
        if (press>0.0) height-=basinIndentDepth(press,height,authored,uLand.x);
    }
    // A shallow convex distant world produces a real terrain/sky tangency,
    // rather than an exposed remote mesh edge or an infinitely flat plane.
    // The authored basin and its immediate continuation are untouched.
    return height-basinDistantDrop(uv);
}
// Spire Glow at the point ``basinLandHeight`` was last asked for: the amount, times the hit, times how far it rose.
// Songs rest near a hit of 0.3 between kicks and peak at 0.45 to 0.75, so the hit's S-curve spans that range: dim
// between kicks, bright on one, with the loudest alone at full. The height's share eases toward 1, never pinned.
float basinSpireGlow() {
    return uReactionForms.w*smoothstep(SPIRE_HIT.x,SPIRE_HIT.y,uReactionDrives.z)*(1.0-exp(-2.4*basinRaised));
}
vec3 basinSurface(vec2 uv, out float crest, out float energy) {
    vec2 p = vec2((uv.x*2.0 - 1.0)*uHalfWidth, -uv.y*SHOCKWAVE_DEPTH);
    float base = basinBase(uv);
    float outer=basinOutside(uv);
    // Waves travel on along a stream that leaves the grid as water, easing out toward the horizon.
    vec2 wave = outer<1e-6 || sceneHeightfieldWater(base)
              ? shockwaveHeight(p)*(1.0-smoothstep(0.6,2.4,outer)) : vec2(0.0);
    // Water Swell is the water's own shape: as far as it is on, the lone rings and the idle ridge give way to it.
    if (uSwell.w>0.0) wave=wave*(1.0-uSwell.w)+vec2(basinSwellHeight(p,uWaterTime)*(1.0-smoothstep(0.6,2.4,outer)),0.0);
    crest = min(wave.y, 2.5);
    energy = basinEnergy(uv)*(1.0-smoothstep(0.0,0.55,outer));
    float height;
    // The waves run up to the smooth shoreline and settle there, so the water's edge never moves and never shows a cell.
    float shore=basinShore(uv);
    if (basinWet(uv,base,shore)) {
        float ripple=WATER_PEAK*tanh(wave.x/WATER_PEAK)+0.0025*uWaterDetail*sin(15.0*p.x+18.0*p.y+clockSwings(uWaterTime,0.4));
        height=smoothstep(0.0,SHORE_WAVE,shore)*ripple-basinDistantDrop(uv);
    } else {
        height=basinLandHeight(uv,base,basinCurve(uv));
    }
    return vec3(p.x, height, p.y);
}
"""

# Eleven of twelve of the ground's triangles stand beside or behind the eye, and working out where the music has put
# their corners is most of what the ground costs. A corner is first asked whether anything there could be seen at all.
_UNSEEN_GLSL = f"""
// The highest the land can stand, at any drive of the music (``basinLandHeight``), and the water's crest.
float basinCeiling() {{
    float raised=uReaction.x>0.0 ? REACTION_HEIGHT*uReaction.x*(uReaction.y+uReaction.z+uReaction.w)
                                 +uReactionForms.x*max(GROWTH_HEIGHT.x,GROWTH_HEIGHT.y)*float(GROWTH_SLOTS) : 0.0;
    return max(WATER_PEAK+0.01,uLand.x*(1.25+raised));
}}
// Whether no land at ``uv``, at any height, nor a triangle or a mark with a corner there, can reach the picture: the box
// that holds them all lies past one side of the view, with a quarter of its half width to spare for a mark's size and
// the skyline's lift. ``clip``: a point of that box, for the corner that is then left there. ``up``: -1 the mirrored
// land; ``sway``: how far its ripple moves it.
const float UNSEEN_CELL = {UNSEEN_CELL[0]:.6f}, UNSEEN_CELL_GROWTH = {UNSEEN_CELL[1]:.6f};   // the widest cell here (``_axis``)
bool basinUnseen(vec2 uv,float up,float sway,out vec4 clip) {{
    float outer=basinOutside(uv), cell=UNSEEN_CELL+UNSEEN_CELL_GROWTH*outer;
    float near=max(0.0,outer-1.5*cell-DISTANT_FLAT), far=max(0.0,outer+1.5*cell-DISTANT_FLAT);
    float top=basinCeiling()-DISTANT_CURVATURE*near*near, bottom=-WATER_PEAK-0.01-DISTANT_CURVATURE*far*far;
    vec3 middle=vec3((uv.x*2.0-1.0)*uHalfWidth,up*0.5*(top+bottom),-uv.y*SHOCKWAVE_DEPTH);
    vec3 reach=vec3(cell*2.0*uHalfWidth+sway,0.5*(top-bottom),cell*SHOCKWAVE_DEPTH);
    clip=basinClip(middle);
    vec4 x=basinClip(middle+vec3(1.0,0.0,0.0))-clip,y=basinClip(middle+vec3(0.0,1.0,0.0))-clip,
         z=basinClip(middle+vec3(0.0,0.0,1.0))-clip;
    vec4 past=vec4(clip.xy,-clip.xy)-1.25*clip.w;
    past-=abs(vec4(x.xy,-x.xy)-1.25*x.w)*reach.x+abs(vec4(y.xy,-y.xy)-1.25*y.w)*reach.y
         +abs(vec4(z.xy,-z.xy)-1.25*z.w)*reach.z;
    return max(max(past.x,past.y),max(past.z,past.w))>0.0;
}}
"""

_BODY_VISIBILITY = f"""
vec4 basinVisibleBody(vec3 eye,vec3 ray,float stripeWidth,out vec3 hitPoint) {{
    vec4 body=basinCelestial(eye,ray,stripeWidth,hitPoint);
    if (body.a>0.0) {{
        vec2 uv=vec2(hitPoint.x/(2.0*uHalfWidth)+0.5,-hitPoint.z/SHOCKWAVE_DEPTH);
        if (basinOutside(uv)<1e-6) {{
            float base=basinBase(uv);
            if (hitPoint.y<=(sceneHeightfieldWater(base) ? -basinDistantDrop(uv) : basinLandHeight(uv,base,basinCurve(uv))))
                body=vec4(0.0);
        }}
    }}
    return body;
}}
"""

NEON_VERTEX_SOURCE = (
    "#version 460 core\nlayout(location=0) in vec2 aUv;\n"
    + SHOCKWAVE_EVENTS.glsl(3) + SCENE3D_ORBIT_GLSL + HEIGHTFIELD_GLSL + _PROJECTION + SHOCKWAVE_WAVE_GLSL + _POSE
    + _DEPTH_SCALE + _TERRAIN + _UNSEEN_GLSL + TRACE_EDGE_GLSL + TRACE_GLSL
    + """
out vec3 vWorld;
out vec2 vUv;
out float vCrest;
out float vEnergy;
out vec3 vSurfaceNormal;
out float vPointPx;
out float vSpire;                        // Spire Glow at this point (0 = none)
out float vTrace;                        // Vertex Trace at this point: how far it takes the trace's colour
uniform int uSmoothGlass;
void main() {
    vec4 clip;
    if (basinUnseen(aUv, uPass == 0 ? -1.0 : 1.0, uPass == 0 ? 0.05*uWaterDetail : 0.0, clip)) {
        vWorld = vSurfaceNormal = vec3(0.0);
        vUv = aUv;
        vCrest = vEnergy = vPointPx = vSpire = vTrace = 0.0;
        gl_Position = clip;
        return;
    }
    vec3 world = basinSurface(aUv, vCrest, vEnergy);
    vSpire = uReactionForms.w > 0.0 ? basinSpireGlow() : 0.0;   // of this point, before the normal's neighbours
    vTrace = uTraceCount > 0 ? basinTrace(aUv) : 0.0;
    vSurfaceNormal=vec3(0.0,1.0,0.0);
    // Glass, the ground an eclipse's rays fall on and the direct land marks (whose brightness follows the relief) take the
    // true normal.
    if (uPass==1 && uDepthOnly==0 && (uMarks==1 || uSmoothGlass==1)) {
        // Central derivatives of the very same displaced surface, evaluated
        // only for these. Interpolation removes per-triangle highlight steps;
        // water, shore taper, cubic land and growth retain one height owner.
        float step=0.25/(float(uTerrainSize-1)*uTerrainGrid.z);   // a quarter grid cell, in basin uv
        float crest,energy;
        vec3 dx=basinSurface(aUv+vec2(step,0.0),crest,energy)
               -basinSurface(aUv-vec2(step,0.0),crest,energy);
        vec3 dz=basinSurface(aUv+vec2(0.0,step),crest,energy)
               -basinSurface(aUv-vec2(0.0,step),crest,energy);
        vSurfaceNormal=normalize(cross(dx,dz));
    }
    if (uPass == 0) {
        world.y = -world.y;
        world.x += (0.015+0.035*min(abs(world.y),1.0))*uWaterDetail
                   *sin(world.z*65.0+clockSwings(uWaterTime,0.18));
    }
    vWorld = world;
    vUv = aUv;
    clip = basinClip(world);
    if (uMarks == 1) clip.z -= 0.0001*clip.w;
    vPointPx=uPointPx*basinDepthGrowth(clip.w);
    if (vTrace>0.0) vPointPx*=1.0+""" + repr(TRACE_MARK_GROWTH) + """*basinTraceEdge(vTrace,clip.w);
    gl_PointSize=vPointPx;
    gl_Position = clip;
}
"""
)

# What the glass and the water see along a mirrored ray: the sky from its map (``neon_sky_map``), the Sun or Moon in front
# of it worked out here, sharp.
_MIRRORED_SKY_GLSL = NEON_SKY_MAP_GLSL + """
uniform sampler2D uSkyMap;
// shown: how much of the Sun/Moon itself is in it (the lake's own path stands for it there).
vec3 basinVisibleSkyRadiance(vec3 eye,vec3 ray,float shown) {
    vec3 hitPoint;
    vec4 body=basinVisibleBody(eye,ray,0.0,hitPoint), sky=vec4(0.0,0.0,0.0,basinSkyAlpha());
    if (sky.a>0.0) sky.rgb=textureLod(uSkyMap,basinSkyMapUv(ray),0.0).rgb;
    body.a*=shown;
    return basinCompositeSkyBody(sky,body);
}
vec3 basinVisibleSkyRadiance(vec3 eye,vec3 ray) { return basinVisibleSkyRadiance(eye,ray,1.0); }
"""
_SHORELINE_GLSL = """
// shore: basinShore here; shorePerPixel: its fwidth, the caller's, taken in uniform control flow (R-210).
float basinShoreLight(vec2 uv, float shore, float shorePerPixel) {
    // Only the authored grid draws a shore line: the rolling land outside it has its own water's edge, unlit.
    if (basinOutside(uv)>1e-6) return 0.0;
    float distance=abs(shore)/max(shorePerPixel,0.0001);
    return (1.0-smoothstep(0.45,1.15,distance))
           +0.12*exp(-pow(distance/2.8,2.0));
}
"""

_SURFACE_NORMAL_GLSL = """
vec3 basinSurfaceNormal(vec3 areaNormal) {
    // At a grazing/degenerate raster derivative the oriented area is zero.
    // normalize(0) is undefined: one NaN emission texel polluted every bloom
    // level. Its zero-area limit contributes no directional lighting.
    return areaNormal*inversesqrt(max(dot(areaNormal,areaNormal),1e-20));
}
"""

# Spire Glow's light at full: the colour's cover on a raised face (low, and only toward the tip: the lines and points
# carry the light), and what a face, a contour line, a mark and a ridge add to the bloom.
_SPIRE_GLSL = """
const float SPIRE_FACE = 0.34;
const float SPIRE_FACE_LIGHT = 0.5;
const float SPIRE_LINE_LIGHT = 1.8;
const float SPIRE_MARK_LIGHT = 1.6;
const float SPIRE_RIDGE_LIGHT = 1.4;
"""

NEON_FRAGMENT_SOURCE = (
    "#version 460 core\nlayout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n"
    + _SPIRE_GLSL + TRACE_EDGE_GLSL + f"const float TRACE_LIGHT = {TRACE_LIGHT!r};\n" + SHOCKWAVE_EVENTS.glsl(3) + SCENE3D_GLSL + SCENE3D_ORBIT_GLSL + HEIGHTFIELD_WIRE_GLSL + _PROJECTION + HEIGHTFIELD_VOLUME_GLSL + SHOCKWAVE_WAVE_GLSL + _POSE + _TERRAIN + NEON_CELESTIAL_GLSL + _BODY_VISIBILITY + _MIRRORED_SKY_GLSL + _SHORELINE_GLSL + _SURFACE_NORMAL_GLSL
    + "#ifdef NEON_RAIN\n" + RAINED_WATER_GLSL + "#endif\n"
    + """
in vec3 vWorld;
in vec2 vUv;
in float vCrest;
in float vEnergy;
in vec3 vSurfaceNormal;
in float vPointPx;
in float vSpire;
in float vTrace;
uniform vec4 uSpireGlowColor;     // Spire Glow's colour; alpha scales it
uniform vec3 uTraceColor;         // Vertex Trace's colour
uniform vec4 uLineColor;
uniform vec4 uCrestColor;
uniform vec4 uWaterColor;
uniform float uReflection;
uniform float uScroll;            // how fast the water's lines run up the lake, on the scene's clock
uniform float uFloor;
uniform float uGlow;
uniform float uEdgePx;
uniform float uCurveCells;
uniform int uWireDisplay; // edge, point and glass bits
uniform vec4 uTerrainFillColor;
uniform vec4 uVertexColor;
uniform vec4 uVertexAccentColor;
uniform vec4 uVertexOutlineColor;
uniform vec4 uGlassTint;
uniform vec2 uGlass; // strength, roughness
uniform float uLightStrength;
uniform vec4 uWaterLineGlowColor; // the water lines' glow colour; alpha mixes it in over their ripple palette
uniform float uWaterLineGlow;     // their glow, relative to the shared surface glow
uniform float uWaterShine;        // the water's own surface: tinted body with a rippled mirror of the sky
uniform float uShoreGlow;         // the water's edge glow along the visible shoreline (0 = only the shoreline)
uniform vec4 uShoreGlowColor;     // its colour; alpha mixes it in over the shoreline's own palette
uniform float uWaterGlint;        // the Sun/Moon's glittering path on the water below it (0 = none)
uniform float uContourLines;      // level lines over the land's slopes (0 = none)
uniform vec4 uGlintLight;         // halo intensity, halo reactivity (0, 0 with the halo off), midband, beat pulse
uniform float uWaterReact;        // Water Reaction times the music drive (shockwave_music_drive; 0 = none)
uniform vec4 uRayLight;           // an eclipse's light in the picture (right, down, in its heights), the beams' drift, its height in pixels
uniform vec4 uRayFan;             // the way its lit side lies (right, down), 1 while its rays are drawn, its radius
uniform vec3 uRayColour;          // the rays' colour times their strength
// Water Lines: the face lines (wave curves, ripple network, shore rings, sheen) and the edge line (the shoreline),
// with the glow that belongs to each. 1 draws them as authored, 0 hides them and skips their work.
uniform vec2 uWaterLines = vec2(1.0);
vec4 sceneEmission(vec3 rgb) { return vec4(rgb, dot(rgb, vec3(0.2126,0.7152,0.0722))); }
// Screen distance in physical pixels to the visible shoreline (negative up the dry bank). Far out, where the stored
// distance runs level, the place's own step on the screen stands in for its width. Widths are the caller's.
float basinShorePixels(float shore,float shorePerPixel,vec2 uvPerPixel) {
    float cellsPerPixel=0.25*length(uvPerPixel)*float(uTerrainSize-1)*uTerrainGrid.z;
    return shore/max(max(shorePerPixel,cellsPerPixel),1e-4);
}
// The land in the water's mirror, without a second render target: march the mirrored ray outward over the
// coarse land height and keep the highest elevation the land reaches along it (a horizon profile for that
// direction). Coverage is how far the ray lies below that profile; rim is a narrow band at the profile itself,
// the mirrored skyline's glow. Bounded: 30 geometrically growing steps to about 7 scene units.
float basinMirrorLand(vec3 origin,vec3 dir,float softness,out float rim) {
    float horizontal=max(length(dir.xz),1e-4);
    float elevation=dir.y/horizontal;
    vec3 level=vec3(dir.x,0.0,dir.z)/horizontal;
    float profile=-1.0;
    float t=0.04;
    for (int i=0;i<30;++i) {
        vec3 p=origin+level*t;
        vec2 uv=vec2(p.x/(2.0*uHalfWidth)+0.5,-p.z/SHOCKWAVE_DEPTH);
        float base=basinBase(uv);
        // Only land stands in the mirror. Counting the water's rest level as land made every swell trough
        // (water below its rest height) mirror "land" all round it: a dark blob in the middle of the lake.
        if (sceneHeightfieldWater(base)) { t*=1.19; continue; }
        float h=base*uLand.x-basinDistantDrop(uv);
        profile=max(profile,(h-origin.y)/t);
        t*=1.19;
    }
    float gap=profile-elevation;
    rim=exp(-pow(gap/(0.6*softness),2.0));
    return smoothstep(-softness,softness,gap);
}
// The glitter path: broken bright streaks on the water in a column under the body on screen, widening and
// fading toward the viewer. Artistic, like a painted moon path: it does not need the mirror angle.
// ``depthPerPixel`` is fwidth(world.z) from the caller, so the streaks fade to their mean before aliasing.
// Small ripples whose crests run across the view (their trains travel along the view's heading on the water),
// as wind ripples on a still lake look from its shore. Returns the height (-1..1) and its slope (world x/z);
// each train fades to flat where it would alias (perPixel: world units per pixel).
float basinRipple(vec2 xz,float perPixel,out vec2 slope) {
    vec2 heading=normalize(vec2(-uBack.x,-uBack.z)+vec2(1e-5,0.0));
    vec2 side=vec2(-heading.y,heading.x);
    vec2 w=vec2(dot(xz,side),dot(xz,heading));
    // Pass 5: two longer trains (crests a world unit or so wide across the view, a few tenths apart along it)
    // survive at the lake's distance, where the short ones fade before they alias: the mock's far water is
    // broken into short horizontal glints right across the lake.
    const vec4 K[6]=vec4[6](vec4(3.0,38.0,1.10,0.40),vec4(-5.0,52.0,-0.90,0.30),
                            vec4(8.0,29.0,0.70,0.45),vec4(-2.0,71.0,1.30,0.22),
                            vec4(2.6,12.0,0.55,0.38),vec4(-4.1,16.5,-0.45,0.32));
    float height=0.0,total=0.0;
    vec2 g=vec2(0.0);
    for (int i=0;i<6;++i) {
        float fade=clamp(2.0-length(K[i].xy)*perPixel*2.2,0.0,1.0);   // gone below ~3 pixels a wave
        float phase=dot(K[i].xy,w)+clockSwings(uWaterTime,0.11*K[i].z)+float(i)*1.7;
        height+=K[i].w*fade*sin(phase);
        g+=K[i].w*fade*K[i].xy*cos(phase);
        total+=K[i].w;
    }
    slope=(side*g.x+heading*g.y)*(0.0035/total);
    return height/total;
}
#ifndef NEON_RAIN
const float GLINT_STEEP=0.17;
// A cell of what runs with the clock goes round with it (clockRuns), the same one within 512 of 0.
int basinRound(int cell) { return ((cell+512)&1023)-512; }
float basinRippleNoise(ivec2 cell) {
    uint x=uint(cell.x)*1597334677u^uint(cell.y)*3812015801u;
    x=(x^(x>>16))*2246822519u; x=(x^(x>>13))*3266489917u;
    return float((x^(x>>16))>>8)/16777215.0;
}
// How smooth noise that runs along y rises along each axis here.
vec2 basinRippleSlope(vec2 p) {
    ivec2 cell=ivec2(floor(p));
    vec2 f=fract(p),u=f*f*(3.0-2.0*f),rise=6.0*f*(1.0-f);
    int up=basinRound(cell.y),next=basinRound(cell.y+1);
    float a=basinRippleNoise(ivec2(cell.x,up)),b=basinRippleNoise(ivec2(cell.x+1,up)),c=basinRippleNoise(ivec2(cell.x,next)),d=basinRippleNoise(ivec2(cell.x+1,next));
    return rise*vec2(b-a+(a-b-c+d)*u.y,c-a+(a-b-c+d)*u.x);
}
vec2 basinAhead() { return normalize(vec2(-uBack.x,-uBack.z)+vec2(1e-5,0.0)); }
// The lake's wavelets here: their slope across the view and along it, and how much slope lies in the ones under a
// pixel's size, which are not drawn. Six sizes, each drawn out across the view as wind ripples lie, slid over and
// turned from the last, so the water has no pattern of its own.
vec3 basinWavelets(vec3 world,vec2 span) {
    vec2 heading=basinAhead(),side=vec2(-heading.y,heading.x);
    float drawn=mix(0.3,0.15,uSwell.w);           // Water Swell's lie longer: thin strokes, never lozenges
    vec2 at=vec2(drawn*dot(world.xz,side),dot(world.xz,heading)),reach=vec2(drawn,1.0)*span,slope=vec2(0.0);
    float loose=0.0,fine=6.0,tall=0.0;
    if (uSwell.w>0.0) tall=abs(uEye.y-world.y)/max(dot(uEye-world,uEye-world)*2.0*uTan.y,1e-4);
    mat2 turned=mat2(0.99,0.14,-0.14,0.99);
    for (int i=0; i<6; ++i) {
        float seen=1.0-smoothstep(mix(0.3,0.20,uSwell.w),mix(0.95,0.60,uSwell.w),fine*max(reach.x,reach.y)),steep=i<2 ? 0.6*GLINT_STEEP : GLINT_STEEP;
        // Under Water Swell a wavelet that would stand taller than a stroke in the picture stays low: no pools of light.
        if (uSwell.w>0.0) steep*=mix(1.0,mix(1.5,0.10,smoothstep(0.005,0.0175,tall/fine)),uSwell.w);
        if (seen>0.0) slope+=seen*steep*basinRippleSlope(at*fine+vec2(17.0*float(i),clockRuns(uWaterTime,(i%2==0 ? 0.11 : -0.09)*sqrt(fine))));
        loose+=(1.0-seen*seen)*0.12*steep*steep;
        fine*=2.07; at=turned*at; turned=transpose(turned);
    }
    return vec3(slope,loose);
}
// Where the wavelets are finer than a pixel their light still falls in rows: the finest ones that can be drawn stand
// for them, one size easing into the next with distance, so a low, far path keeps dark water in it.
float basinSparkle(vec3 world,vec2 span) {
    vec2 heading=basinAhead(),side=vec2(-heading.y,heading.x),at=vec2(0.16*dot(world.xz,side),dot(world.xz,heading));
    float size=log2(0.4/max(max(0.16*span.x,span.y),1e-5)),whole=floor(size),part=size-whole;
    vec2 both=vec2(0.0);
    for (int i=0; i<2; ++i) {
        float fine=exp2(whole+float(i));
        vec2 p=at*fine+vec2(31.0*(whole+float(i)),clockRuns(uWaterTime,0.5)),f=fract(p),u=f*f*(3.0-2.0*f);
        ivec2 cell=ivec2(floor(p));
        int up=basinRound(cell.y),next=basinRound(cell.y+1);
        both[i]=mix(mix(basinRippleNoise(ivec2(cell.x,up)),basinRippleNoise(ivec2(cell.x+1,up)),u.x),
                    mix(basinRippleNoise(ivec2(cell.x,next)),basinRippleNoise(ivec2(cell.x+1,next)),u.x),u.y);
    }
    return smoothstep(0.42,0.80,mix(both.x,both.y,part));
}
// The path as it is on real water: a wavelet shines where it lies at just the slope that mirrors the body to the eye,
// so far water is an even sheen and near water breaks into separate flecks.
#define GLINT_SHARE sqrt(uWaterGlint)      // a lower setting thins the light, its flecks stay bright
const float GLINT_GLOW=0.7;         // the flecks keep dark water between them: more light spread would fill it
const float SKYLINE_GLOW=0.6;
float basinWaterGlint(vec3 world,vec3 wavelets,vec2 span) {
    vec3 middle=normalize(uEye-world)+normalize(uBodyPosition-world);
    vec2 need=-middle.xz/max(middle.y,1e-3),heading=basinAhead(),side=vec2(-heading.y,heading.x);
    float radius=0.5*uBodySize/max(length(uBodyPosition-world),1e-3);
    // Drawn longer than these low waves would make it, so it still crosses the lake seen from high above; under the
    // flecks lies the soft light of the waves too small to tell apart.
    vec2 asked=vec2(0.9*dot(need,side),0.55*dot(need,heading)),off=wavelets.xy-asked;
    float body=radius*radius+0.0018,wide=body+wavelets.z;
    float sheen=0.2*exp(-0.5*(asked.x*asked.x/0.004+asked.y*asked.y/0.02));
    float light=1.5*pow(body/wide,0.34)*exp(-0.5*dot(off,off)/wide),unseen=wavelets.z/(wavelets.z+0.0035);
    if (light+sheen<0.01) return 0.0;
    light*=mix(0.8,3.4*basinSparkle(world,span),0.4+0.6*unseen);
    return 1.15*(1.0-exp(-0.9*(light+sheen)));   // eased to full: a near fleck keeps its shape
}
// Noise along one line, -1 to 1, straight from one turn to the next.
float basinRippleLine(float at,int salt) {
    float cell=floor(at),f=at-cell;
    return 2.0*mix(basinRippleNoise(ivec2(basinRound(int(cell)),salt)),basinRippleNoise(ivec2(basinRound(int(cell)+1),salt)),f)-1.0;
}
// Level strokes in the picture, a few pixels tall and tapered to both ends, one size easing into the next with distance:
// at: beside the path in the picture, and up the lake (which they run by themselves, BESIDE_RUNS a second); size: strokes to a
// scene height, in twos; tilt: how they lie.
const float BESIDE_RUNS=0.030;
float basinStrokes(vec2 at,float size,float tilt,int salt) {
    float whole=floor(size),part=size-whole;
    vec2 both=vec2(0.0);
    for (int i=0; i<2; ++i) {
        float rows=exp2(whole+float(i));
        vec2 p=vec2(11.0*at.x+0.37*(whole+float(i)),at.y*rows+clockRuns(uWaterTime,BESIDE_RUNS*rows)+tilt*at.x),f=fract(p),u=f*f*(3.0-2.0*f);
        ivec2 cell=ivec2(floor(p));
        int across=cell.x+salt*(int(whole)+i),up=basinRound(cell.y)+salt,next=basinRound(cell.y+1)+salt;
        both[i]=mix(mix(basinRippleNoise(ivec2(across,up)),basinRippleNoise(ivec2(across+1,up)),u.x),
                    mix(basinRippleNoise(ivec2(across,next)),basinRippleNoise(ivec2(across+1,next)),u.x),u.y);
    }
    return mix(both.x,both.y,part);
}
// Where this water lies: beside the light's path in the picture, and up the lake.
vec2 basinBeside(vec3 world) {
    vec3 middle=normalize(uEye-world)+normalize(uBodyPosition-world);
    vec2 heading=basinAhead();
    return vec2(-dot(middle.xz,vec2(-heading.y,heading.x)),dot(world.xz,heading));
}
// Smooth noise along one row of strokes.
float basinAlongRow(int row,float along,int salt) {
    float cell=floor(along),f=along-cell;
    f=f*f*(3.0-2.0*f);
    return mix(basinRippleNoise(ivec2(basinRound(int(cell))+salt,row)),basinRippleNoise(ivec2(basinRound(int(cell)+1)+salt,row)),f);
}
// Rows that stand closer here and wider there: which row a height lies in (x) and how fast they follow each other (y). up: a
// height that stands still; pace: how fast the rows run over it.
vec2 basinRows(float up,float pace,int salt) {
    float at=0.31*up+clockRuns(uWaterTime,0.31*pace),cell=floor(at),f=at-cell;
    float from=basinRippleNoise(ivec2(basinRound(int(cell)),salt)),to=basinRippleNoise(ivec2(basinRound(int(cell)+1),salt));
    return vec2(up+clockRuns(uWaterTime,pace)+1.30*mix(from,to,f*f*(3.0-2.0*f)),1.0+1.30*0.31*(to-from)*6.0*f*(1.0-f));
}
// The thin lines light draws on near water: two webs that lean against each other and cross (x, y), a finer one that
// glitters (z), and the two webs again with a broader pen and longer strokes (w), each 0..1. Every row holds one line that
// wanders up and down in it and comes and goes in points, its width told in heights of `fine`, so none is ever a blob. No
// two rows are alike: one is long and broad, the next a few short hairs. The nearer the water the more of them.
vec4 basinGlintLines(vec2 at,float fine) {
    float size=log2(1.0/(7.5*fine)),whole=floor(size),part=size-whole;
    vec4 both[2];
    for (int i=0; i<2; ++i) {
        float rows=exp2(whole+float(i)),runs=BESIDE_RUNS*rows;
        both[i]=vec4(0.0);
        for (int k=0; k<3; ++k) {
            // Their lean wanders, or two webs of one angle each are a net.
            vec2 p=k==2 ? vec2(26.0*at.x,1.6*at.y*rows+4.0*at.x)
                        : vec2(8.0*at.x+0.37*(whole+float(i)),at.y*rows+(k==0 ? 11.0 : -9.0)*at.x+1.2*sin(7.0*at.x+0.21*at.y*rows+clockSwings(uWaterTime,0.21*runs)+2.1*float(k)));
            int salt=(41+18*k)*(int(whole)+i);
            vec2 stands=k==2 ? vec2(p.y+clockRuns(uWaterTime,1.6*runs),1.0) : basinRows(p.y,runs,salt+3181);
            int row=basinRound(int(floor(stands.x)));
            float kind=k==2 ? 0.0 : basinRippleNoise(ivec2(row,salt+5639)),pen=k==2 ? 1.6 : mix(1.30,0.55,kind);
            // The finer web slides along its rows too.
            float slides=k==2 ? 0.9 : 0.0,lengths=1.7*mix(0.7,2.8,kind*kind);
            float off=abs(fract(stands.x)-mix(0.28,0.72,basinAlongRow(row,p.x+clockRuns(uWaterTime,slides),salt)))/(pen*stands.y*rows*fine);
            float lasts=basinAlongRow(row,lengths*p.x+clockRuns(uWaterTime,lengths*slides),salt+7919),on=smoothstep(0.40,0.72,lasts);
            both[i][k]=on*(1.0-smoothstep(0.7*on,0.7*on+0.9,off));
            on=smoothstep(0.20,0.58,lasts);
            if (k<2) both[i].w=max(both[i].w,on*(1.0-smoothstep(on,on+1.0,off)));
        }
    }
    return mix(both[0],both[1],part);
}
// The path on Water Swell's lake: a narrow bright core that sways from side to side as it comes near, joined all the way
// far off, near the viewer a bundle of thin crossing lines; and long level threads that reach far out of it. lean: how the
// sea and the rings lean here across the view and along it: they bend the core and break it. lines: ``basinGlintLines``.
// The voice is heard here, along all of it: it widens the core, sends glints far out to both sides and makes them glitter.
// A ring (ring: how far this is one) mirrors the Moon a second time on its shoulders, in the path's own fine lines: so a hit is
// seen on calm water, and the glints beside it give way to it (keep: what it leaves). On a running sea its steep front also
// catches light in fine strokes to both sides, green where it is far from the path (front), and where it crosses the path
// the strokes are thinner and end raggedly, or they would stand on it like rungs.
float basinSwellPath(vec3 world,vec3 wavelets,vec2 lean,vec2 span,vec2 at,vec4 lines,float keep,float ring,float front,vec3 lamp) {
    vec3 sight=uEye-world;
    float distant=length(sight);
    vec3 middle=sight/distant+normalize(uBodyPosition-world);
    vec2 heading=basinAhead();
    float voice=uSwell.y,aside=at.x,down=log(distant),wide=max((1.0+1.1*voice)*mix(0.55,1.0,keep),1.0);   // never less than at rest
    float sway=0.030*basinRippleLine(10.0*down+clockRuns(uWaterTime,0.16),11)+0.021*basinRippleLine(27.0*down+clockRuns(uWaterTime,0.23),29);
    // A ring bends the core where it crosses it; what its shoulder shows of it a second time is drawn by itself (struck).
    float bend=0.05*tanh(18.0*lean.x*middle.y);
    float pen=mix(0.014,0.021,smoothstep(1.7,1.0,distant))*wide,off=(aside-sway-bend-0.70*wavelets.x*middle.y)/pen;
    // As steep as on calm water, however high the sea raises it: steeper, its light would close into loops.
    float runs=SWELL_RING_CLEAR(uSwell.x),need=aside-sway,leans=0.9*lean.x/(1.0+0.7*runs)*middle.y;
    // A ring just begun is not as high yet as it is wide: its shoulder shows more than it leans, never more than it need, or
    // half of it went dark until the hit's second sound came.
    leans=sign(leans)*max(abs(leans),min((1.0+0.7*lamp.y)*abs(leans),abs(need)));
    float shoulder=(need-leans-0.15*wavelets.x*middle.y)/pen;
    float over=wavelets.y+lean.y-0.42*dot(-middle.xz,heading)/max(middle.y,1e-3);
    float beyond=abs(aside-0.5*sway)/(0.13*(1.0+2.0*voice));
    if (beyond>2.6 && front<=0.0) return 0.0;
    // A 1080th of the picture, or a pixel where that is more: what the strokes are measured by.
    float fine=max(span.y,distant*distant/max(abs(sight.y),1e-3)*uTan.y/540.0),size=log2(1.0/(2.5*fine));
    float one=basinStrokes(at,size,13.0,7),two=basinStrokes(at,size,-9.0,23),near=smoothstep(1.95,1.25,distant),web=max(lines.x,lines.y);
    float shows=exp(-0.5*over*over/(0.030+wavelets.z));             // a slope turned from the Moon breaks it
    // No two strokes end at one line; where rings cross a running sea's path, and between them, they are thin, short and few
    // on a soft gleam, or they stood there like the rungs of a ladder. They lie further apart there: the light is the same.
    float crossed=runs*max(ring,smoothstep(0.10,0.55,1.0-keep)),torn=basinStrokes(vec2(2.4*at.x,at.y),size-0.7,4.0,61),ragged=(1.5+2.2*crossed)*(torn-0.5);
    off=(off+ragged)/(1.0+0.85*crossed); shoulder+=ring*runs*ragged;
    // Where it leans further than it need, all of it is lit: between its two lines there was a hole.
    shoulder*=mix(0.52,1.0,smoothstep(-0.4,0.4,shoulder*clamp((aside-sway)/(1.5*pen),-1.0,1.0)));
    lines.w=mix(lines.w,1.15*web*smoothstep(0.42,0.62,torn),crossed);
    float core=mix(exp(-0.5*off*off)*(0.16+1.3*smoothstep(0.34,0.74,0.5*(one+two))),exp(-0.27*off*off)*(0.03+0.16*crossed*(0.4+1.2*torn)+1.5*lines.w*(0.18+1.10*smoothstep(0.36,0.64,0.5*(one+two)))),near)*(0.52+0.48*shows);
    core*=1.0-0.75*ring*runs*(1.0-near);                         // far off its back is turned up to the viewer: strokes on it were slabs
    // A ring just begun (lamp.y) is a soft gleam, strongest where it is steepest and broken in wide pieces: its band is
    // still narrow, and whole strokes across it were bars.
    float struck=ring*exp(-mix(0.9,0.45,lamp.y)*shoulder*shoulder-pow(aside/mix(0.14,0.18,lamp.y),2.0))*(0.52+0.48*shows)
                *mix(mix(0.20,0.05,runs)+1.45*lines.w,(0.24+0.62*torn)*pow(lamp.z,2.2),lamp.y)*mix(1.0,near,runs);
    core=max(core,struck);
    // No stray thread runs across a ring; on a running sea, all of it ringed, as many are left as lie on a calm one.
    keep=max(keep,0.5*runs)*(1.0-0.75*ring);
    float threads=exp(-pow(beyond,1.5))*mix(smoothstep(0.66-0.12*voice,0.90,max(one,two)),web*(0.55+0.65*voice),near)*shows*keep;
    float glitter=voice*voice*lines.z*exp(-1.3*beyond)*(0.4+0.6*shows)*keep;
    float arc=front*exp(-pow(aside/0.22,2.0))*lines.w*mix(0.25,1.0,near);
    return 1.0-exp(-1.8*core-1.25*threads-1.5*glitter-0.9*arc);
}
#else
#define GLINT_SHARE uWaterGlint
const float GLINT_GLOW=1.4, SKYLINE_GLOW=0.9;
float basinWaterGlint(vec3 world,float depthPerPixel,float ripple,float screenPerPixel) {
    vec3 body=basinViewPoint(uBodyPosition);
    vec3 here=basinViewPoint(world);
    if (body.z>-0.05 || here.z>-0.01) return 0.0;
    // Screen position in units of the vertical half-aperture on both axes, so the column is not stretched.
    vec2 b=body.xy/(-body.z*uTan.y);
    vec2 h=here.xy/(-here.z*uTan.y);
    float radius=uBodySize/max(length(uBodyPosition-uEye),1e-3)/uTan.y;
    float below=b.y-h.y;
    if (below<=0.0) return 0.0;
    // Pass 6: a broader, longer column (the mocks' reflection reaches from the far shore to the near one).
    float width=radius*(0.6+0.5*below);
    float column=exp(-pow((h.x-b.x)/max(width,1e-4),2.0));
    float reach=exp(-below/3.0);
    // The path is the ripples' crests catching the body: many short bright streaks, softening into an even
    // shimmer where the ripples are too fine to draw.
    float detail=clamp(1.5-35.0*depthPerPixel,0.0,1.0);
    float glitter=mix(0.3,pow(smoothstep(0.25,0.95,0.5+0.5*ripple),2.0),detail);
    // Each streak is a thin sharp line (a wavelet's crest a pixel or two tall, a few pixels apart on screen,
    // wavering with the ripples), not a soft lozenge.
    float lines=0.5+0.5*sin(6.2832*h.y/max(4.5*screenPerPixel,1e-6)+0.6*ripple+1.3*sin(h.x*37.0));
    glitter*=0.35+2.4*pow(lines,4.0);
    return min(3.0*column*reach*glitter,1.0);
}
#endif
""" + BEAM_NOISE_GLSL + ECLIPSE_BEAMS_GLSL + """
// An eclipse's rays as this ground shows them: they hang in the mist that lies low over the land and the water, so a far
// valley is full of light, the crest before it stands dark against it and near water is clear; and they touch what leans to
// them. slope: how far this is ground with a slope of its own; rough: the wavelets' slope across the view and along it; swell: the sea's and the rings' (world x, z).
float basinLandsEnd(vec3 world) { return smoothstep(2.0,3.4,length(world-uEye))*(1.0-smoothstep(0.03,0.15,world.y)); }
vec3 basinMoonlight(vec3 world,vec3 normal,float slope,float wetness,vec2 rough,vec2 swell,float strokes) {
    vec3 sight=world-uEye,toLight=normalize(uBodyPosition-world);
    // Held to heights the land reaches: a sliver of a triangle seen edge-on has its place worked out far beyond its own
    // corners, where the mist's sum is infinity times nothing.
    float distant=min(length(sight),200.0),high=clamp(world.y,-1.0,2.0),drop=uEye.y-high,thin=0.24;
    // The mist between the eye and here, thinning upward; the air close by is clear.
    float flat_=abs(drop)<1e-3 ? 1.0 : (1.0-exp(-drop/thin))*thin/drop;
    float mist=1.0-exp(-1.9*max(distant-0.98,0.0)*exp(-max(high,0.0)*(1.0-wetness)/thin)*flat_);
    // A face turned from the light lies in the hill's own shade, and the mist before it with it.
    float turned=dot(normal,toLight);
    mist*=mix(mix(0.62,0.38+0.62*smoothstep(-0.75,0.0,turned),slope),1.0,wetness);
    vec2 way=clamp((basinItem(world)-uField.xy)/uField.w,-4.0,4.0)-uRayLight.xy;
    // They also cross the clear air before this ground, faint and straight: a beam goes on over the lake, and over what
    // stands in it.
    float through=eclipseBeams(way,uRayFan,uRayLight.z,uRayLight.w,0.0);
    // A wave bends them: its face shows them from beside where they fall, a steep one no further, or they would run in loops.
    way.x+=wetness*(0.13*rough.x+0.024*tanh(4.2*swell.x));
    float beams=eclipseBeams(way,uRayFan,uRayLight.z,uRayLight.w*mix(1.0,0.12,wetness),0.005*log2(max(distant,0.05))*(1.0-basinLandsEnd(world)));
    float touched=mix(0.11*slope*(1.0-mist)*smoothstep(-0.35,0.55,turned),
                      0.24*smoothstep(-0.05,0.16,-rough.y-0.6*dot(swell,toLight.xz))*smoothstep(0.55,1.1,distant),wetness);
    float light=1.7*(beams*(mist*mix(1.0,0.55+0.9*smoothstep(-0.10,0.10,-rough.y),wetness)+touched)+mix(0.10,0.24*smoothstep(0.45,1.25,distant),wetness)*(1.0-mist)*through);
    // Where the flat land ends, far off, it is as light as the sky it meets: brighter, its end was a level bar.
    light*=1.0-0.72*(1.0-wetness)*basinLandsEnd(world);
    // A hill stands before the beams that hang behind it: the nearer it is, the less of them lies between it and the eye. On the
    // side the lit limb turns away from there is little to stand before, and that little stays.
    light*=mix(mix(mix(0.42,1.0,smoothstep(1.2,2.6,distant)),1.0,0.85-0.85*smoothstep(-0.55,0.15,dot(normalize(way+1e-5),uRayFan.xy))),1.0,wetness);
    // On the lake they lie in its own strokes, whole only far off, where no stroke is seen.
    light*=mix(1.0,mix(0.60+1.40*strokes,1.0,smoothstep(1.3,2.6,distant)),wetness);
    // On the land it stays under what its marks and crests give, or they stand dark in it.
    light=mix(0.62,0.70,wetness)*(1.0-exp(-1.35*light));
    // Pale where it is strong, the air's own colour where it fades; dry ground scatters it warmer, water mirrors it as it is.
    float pale=smoothstep(0.02,0.50,light);
    return uRayColour*mix(mix(basinAirColour(),vec3(1.0),0.45),mix(vec3(1.14,0.97,1.06),vec3(1.0),wetness),pale)*light;
}
void main() {
    float detailFade=basinDetailFade(vUv);
    float distanceFade=basinDistanceFade(vUv);
    // Every derivative the pass takes, taken here: in uniform control flow, before any lane can leave (R-210; Vulkan
    // ends a discarded lane, so a derivative after it reads a lane that is gone). Each is of the very operand the code
    // below reads where it used to take it, under the same uniform gates; the widths are passed on. The marks take none,
    // the depth prepass the shoreline's alone.
    float landContour=vWorld.z/LAND_CONTOUR_SPACING;
    float landContourPerPixel=0.0;
    vec2 uvPerPixel=vec2(0.0);
    float shore=basinShore(vUv);
    float shorePerPixel=0.0;
    float depthPerPixel=0.0;
    float screenPerPixel=0.0, fwidthX=0.0;
    vec2 rippleSlope=vec2(0.0);
    float rippleHeight=0.0;
    vec3 worldArea=vec3(0.0);
#ifdef NEON_RAIN
    vec4 struck=vec4(0.0);               // the struck water here: height, slope (x, z), bend
#endif
    float rippleField=0.0, rippleChange=0.0;
    float reactA=0.0, reactB=0.0, reactWidthA=0.0, reactWidthB=0.0;
    vec2 waveCoordinates=vec2(0.0), waveCoordinateWidths=vec2(0.0);
    float waveContour=0.0, waveContourWidth=0.0, sheenPerPixel=0.0, ringPerPixel=0.0;
    float glassWeight=(uWireDisplay&4)!=0 ? uGlass.x*uGlassTint.a : 0.0;
    float roughness=clamp(uGlass.y,0.045,0.5);
    if (uDepthOnly==1) shorePerPixel=fwidth(shore);
    if (uDepthOnly==0 && uMarks==0) {
        landContourPerPixel=fwidth(landContour);
        uvPerPixel=fwidth(vUv);
        shorePerPixel=fwidth(shore);
        depthPerPixel=fwidth(vWorld.z);
        fwidthX=fwidth(vWorld.x);
        vec3 viewHere=basinViewPoint(vWorld);
        screenPerPixel=fwidth(viewHere.y/min(viewHere.z*uTan.y,-1e-4));
        rippleHeight=basinRipple(vWorld.xz,max(fwidth(vWorld.x),depthPerPixel),rippleSlope);
        worldArea=cross(dFdx(vWorld),dFdy(vWorld));
#ifdef NEON_RAIN
        struck=basinStruck(vWorld.xz,max(fwidth(vWorld.x),depthPerPixel));
#endif
        if (uWaterLines.x>0.0) {
            // Shining water's ripple network (below).
            vec2 wp=vWorld.xz*0.75;
            rippleField=sin(wp.x*7.0+wp.y*11.0+clockSwings(uWaterTime,0.12))+sin(-wp.x*9.0+wp.y*13.0-clockSwings(uWaterTime,0.1))
                        +0.7*sin(wp.x*3.0-wp.y*17.0+clockSwings(uWaterTime,0.08)+vWorld.y*8.0);
            rippleChange=fwidth(rippleField);
            // The water's curves, sheen and shore rings (below).
            waveCoordinates=sceneHeightfieldWaterCurveCoordinates(vUv,vWorld.y,uCurveCells,uTime,uScroll/SHOCKWAVE_DEPTH);
            waveContour=sceneHeightfieldWaterContour(vWorld.y,uCurveCells);
            waveCoordinateWidths=fwidth(waveCoordinates);
            waveContourWidth=fwidth(waveContour);
            sheenPerPixel=fwidth(vWorld.z*26.0+0.35*sin(vWorld.x*5.0)+vWorld.y*9.0);
            float bankUv=max(shore,0.0)/(float(uTerrainSize-1)*uTerrainGrid.z);
            ringPerPixel=fwidth(bankUv*36.0);
        }
        if (uWaterReact>0.0 && uWaterLines.x>0.0) {
            // Water Reaction's two crossing ripple families (below).
            vec2 rq=vWorld.xz*2.2;
            // Each family is warped by two slow fields, so the cells are irregular (caustic light), not a ruled grid.
            reactA=sin(rq.x*4.1+rq.y*6.3+clockSwings(uWaterTime,0.16)+1.1*sin(rq.y*2.3-rq.x*1.3+clockSwings(uWaterTime,0.07))
                       +0.45*sin(rq.x*5.3+rq.y*3.7-clockSwings(uWaterTime,0.05)));
            reactB=sin(-rq.x*4.7+rq.y*5.6-clockSwings(uWaterTime,0.13)+1.1*sin(rq.y*2.1+rq.x*1.6-clockSwings(uWaterTime,0.05))
                       +0.45*sin(-rq.x*4.9+rq.y*4.1+clockSwings(uWaterTime,0.06)));
            reactWidthA=fwidth(reactA);
            reactWidthB=fwidth(reactB);
        }
    }
    if (distanceFade<0.001) discard;
    if (uDepthOnly==1) {
        // The land's depth: the sky, drawn after it at the far plane, stands only where no land does.
        // Under the water it lays the lake's bed, dark and as solid as the Water Colour is: what the water lets through is
        // that, never the desktop behind the card. It runs on under the wet fringe, two of its pixels up the bank.
        float fringe=max(shorePerPixel,0.05);
        float bed=basinOutside(vUv)<1e-6 ? 1.0-smoothstep(fringe,2.0*fringe,-shore) : (basinWet(vUv,basinBase(vUv),shore) ? 1.0 : 0.0);
        // With the least the water's own surface covers it comes to what the land beside it does: solid at a whole Floor,
        // as see-through as the land at a lower one.
        float solid=uFloor*uWaterColor.a,own=max(0.55*solid,0.6*uWaterShine);
        FragColor=vec4(0.0,0.0,0.0,bed*max(solid-own,0.0)/max(1.0-own,1e-4));
        Emission=vec4(0.0,0.0,0.0,distanceFade);
        return;
    }
    // Classification is sampled again at the fragment: interpolated displaced
    // heights cannot turn land into water or move a shore during a beat.
    float base = basinBase(vUv);
    bool water = basinWet(vUv,base,shore);
    vec3 reflectionPlane=vec3(0.0);
    if (uPass == 0) {
        if (water || uReflection <= 0.0) discard;
        vec3 eye = uEye;
        float denominator = vWorld.y - eye.y;
        if (abs(denominator) < 1e-4) discard;
        float t = -eye.y / denominator;
        if (t <= 0.0 || t >= 1.0) discard;
        vec3 plane = mix(eye,vWorld,t);
        reflectionPlane=plane;
        vec2 uv = vec2(plane.x/(2.0*uHalfWidth)+0.5, -plane.z/SHOCKWAVE_DEPTH);
        // Reflections follow the water wherever it is, including a stream continuing past the grid.
        if (!basinWet(uv,basinBase(uv),basinShore(uv))) discard;
    }
    if (uMarks == 1) {
        float radius=length(gl_PointCoord-0.5);
        float coverage=1.0-smoothstep(0.25,0.5,radius);
        if ((uWireDisplay&4)!=0) {
            // A subpixel hole can remove the entire small marker. Fill its
            // core smoothly until the outlined shape has enough real pixels.
            float outline=smoothstep(0.18,0.28,radius);
            coverage*=mix(1.0,outline,smoothstep(3.0,5.0,vPointPx));
        }
        if (coverage<0.01) discard;
        vec4 pointColour=mix(uVertexColor,uVertexAccentColor,clamp(water ? vCrest*0.6 :
                         0.45+0.35*sin(vWorld.x*3.0+vWorld.z*2.0)+base*0.25,0.0,1.0));
        if ((uWireDisplay&4)!=0) pointColour=uVertexOutlineColor;
        vec3 palette=pointColour.rgb;
        float gain=water ? 0.65+0.4*vCrest : 0.65+vEnergy*clamp(base+0.15,0.0,1.0);
        if (!water && uPass==1) {
            // Marks light with the land's relief: slopes facing the authored Sun/Moon direction (whether or not
            // the body is shown, so hiding it never relights the land) shine, the far sides of crests and the
            // troughs fall dark, so the dotted land reads as shaped ground rather than an even carpet.
            vec3 toLight=normalize(uBodyPosition-vWorld);
            vec3 toEye=normalize(uEye-vWorld);
            float facing=0.5+0.5*dot(vSurfaceNormal,normalize(toLight+toEye));
            gain*=0.35+1.05*facing*facing;
        }
        if (uRayFan.z>0.0) coverage*=1.0-basinLandsEnd(vWorld);          // lost in the light the land ends in
        // Marks belong to the land: a shining water surface replaces them (crests keep their curves).
        // They fade in over the bank's first half cell, so a shining shore never ends in a row of them.
        float wetMark=water ? 1.0 : (basinOutside(vUv)<1e-6 ? 1.0-smoothstep(0.0,0.5,-shore) : 0.0);
        coverage*=1.0-smoothstep(0.0,0.6,uWaterShine)*wetMark;
        // Where Contour Lines draw the high land's slopes, the lines are its surface: the marks give way, so
        // ranges read as a contour wireframe and the dots stay on the dunes and gentle ground.
        if (uContourLines>0.0 && !water)
            coverage*=1.0-uContourLines*basinContourRegion(vUv,base);
        if (uPass==0) coverage*=uReflection*0.55*exp(-abs(vWorld.y)*1.5)*(1.0-0.6*uWaterShine)
                           *smoothstep(-0.5,0.6,sin(reflectionPlane.z*95.0+clockSwings(uWaterTime,0.16)));
        float alpha=coverage*pointColour.a*distanceFade*detailFade;
        vec3 markLight=palette*gain;
        // Vertex Trace: the mark takes the trace's colour, with a light at the front's edge.
        if (vTrace>0.0) markLight=mix(markLight,uTraceColor,vTrace);
        // Spire Glow: a raised mark takes the chosen colour and adds its light.
        float spire=vSpire>0.0 ? vSpire*uSpireGlowColor.a : 0.0;
        if (spire>0.0) markLight=mix(markLight,uSpireGlowColor.rgb,min(spire,1.0));
        FragColor=vec4(min(markLight,vec3(1.0)),alpha);
        Emission=sceneEmission(markLight*alpha*uGlow);
        // Where both light one mark the spire's light stands and the trace's gives way: one light, not their sum.
        if (vTrace>0.0) Emission+=sceneEmission(uTraceColor*TRACE_LIGHT*basinTraceEdge(vTrace,distance(uEye,vWorld))*alpha
                                                *(1.0-min(spire,1.0)));
        if (spire>0.0) Emission+=sceneEmission(uSpireGlowColor.rgb*spire*alpha*SPIRE_MARK_LIGHT);
        return;
    }
    // The shoreline (shore), the land lines' measures and every width are taken above.
    vec3 landLineGlow=vec3(0.0);
    // Shining water's lines: a network of interfering ripples drawn as thin lines (the lake reads as water,
    // not a ruled grid), brightening with the music's crests and spectrum energy.
    // Broad enough to draw as lines across the lake rather than crowd into a fade.
    // Its own slow clock only: carried along by Scroll it marched across the lake (busy, not gentle).
    float rippleDistance=0.0, rippleClarity=0.0;
    if (uWaterLines.x>0.0) {
        rippleDistance=abs(rippleField)/max(rippleChange,1e-5);
        // Where the lines would crowd closer than a few pixels they fade out instead of sparkling.
        rippleClarity=1.0-smoothstep(0.9,1.8,rippleChange);
    }
    // How far the land's own fill has taken over from the water's, inland from its edge.
    float inland=basinOutside(vUv)<1e-6 ? smoothstep(0.0,1.0,-shore) : smoothstep(0.0,0.055,base);
    // The shoreline at its authored strength; Water Lines scales it where it is composed (after any clamp).
    float shoreLight=0.0;
    if (uWaterLines.y>0.0) shoreLight=basinShoreLight(vUv,shore,shorePerPixel);
    // Only water and its wet fringe draw lines here (the land's mesh wires are retired).
    float line=0.0;
    float crest = clamp(vCrest,0.0,2.5);
    vec3 palette = mix(uLineColor.rgb,uCrestColor.rgb,clamp((water ? crest*0.6 :
                      0.45+0.35*sin(vWorld.x*3.0+vWorld.z*2.0)+base*0.25),0.0,1.0));
    vec3 n = basinSurfaceNormal(glassWeight>0.0 || uRayFan.z>0.0 ? vSurfaceNormal : worldArea);
    float light = 0.3 + 0.7*abs(dot(n,normalize(vec3(-0.4,1.0,0.5))));
    vec3 waterFill=uWaterColor.rgb*(0.60+0.10*light);
    vec3 landFill=uTerrainFillColor.rgb+palette*(0.025+0.055*light);
#ifdef NEON_RAIN
    landFill=mix(landFill,basinRainMist(),max(0.9*basinRainMistOver(length(vWorld-uEye))*exp(-max(vWorld.y,0.0)*10.0),
                                                0.8*smoothstep(0.90,0.97,vUv.y)));   // farther land stands paler in it
#endif
    // Water reaches right up to the drawn shoreline, its edge a pixel soft.
    float wetShore=basinOutside(vUv)<1e-6 ? 1.0-smoothstep(0.0,max(shorePerPixel,0.05),-shore) : 0.0;
    float waterCoverage=water ? 1.0 : wetShore;
    vec3 fill=water ? waterFill : mix(waterFill,landFill,inland*(1.0-wetShore));
    // Water Reaction (pass 7): the mocks' high-react lake, a glowing net of two crossing ripple families (the
    // ripple colour one way, the crest colour the other, whitening where they cross) that lights with the music.
    // Its own slow clock (not Scroll); fades where its lines would crowd under ~5 px. Off (0) does no work.
    float reactNet=0.0;
    vec3 reactColour=vec3(0.0);
    // The whole net (its thin cores and the soft light either side) is the water's face lines' pattern: Water Lines
    // fades it and skips it at 0, leaving only the lake's flat lift below.
    if (uWaterReact>0.0 && uWaterLines.x>0.0) {
        // The two families and their widths are taken above.
        float fa=reactA, fb=reactB;
        float wa=max(reactWidthA,1e-5), wb=max(reactWidthB,1e-5);
        float width=(0.8+1.2*uWaterReact)*uEdgePx;
        float la=(1.0-smoothstep(0.0,width,abs(fa)/wa))*(1.0-smoothstep(0.35,0.7,wa))*uWaterLines.x;
        float lb=(1.0-smoothstep(0.0,width,abs(fb)/wb))*(1.0-smoothstep(0.35,0.7,wb))*uWaterLines.x;
        // A soft light either side of each line: light on the water, not hairlines.
        float ga=exp(-abs(fa)/(4.0*wa))*(1.0-smoothstep(0.25,0.55,wa))*uWaterLines.x;
        float gb=exp(-abs(fb)/(4.0*wb))*(1.0-smoothstep(0.25,0.55,wb))*uWaterLines.x;
        reactNet=clamp(max(la,lb)+0.35*max(ga,gb),0.0,1.0);
        // The mocks' net leans violet-magenta: the ripple family takes a third of the crest colour.
        reactColour=(mix(uLineColor.rgb,uCrestColor.rgb,0.35)*(la+0.35*ga)+uCrestColor.rgb*(lb+0.35*gb))
                    /max(la+lb+0.35*(ga+gb),1e-4);
        reactColour=mix(reactColour,vec3(1.0),0.45*la*lb);
    }
    if (waterCoverage>0.0 && uWaterLines.x>0.0) {
        float waveWire=sceneHeightfieldWaterCurves(waveCoordinates,waveContour,waveCoordinateWidths,waveContourWidth,
                                                   uEdgePx);
        // The fine sheen lines drift with Scroll at a quarter of its pace: hairlines a few pixels apart moving a
        // pixel a frame read as shimmer noise over the whole lake rather than flowing water.
        float ripple=vWorld.z*26.0+clockRuns(uTime,0.25*26.0*uScroll)+0.35*sin(vWorld.x*5.0)+vWorld.y*9.0;
        float distance=abs(fract(ripple-0.5)-0.5)/max(sheenPerPixel,1e-5);
        float sheen=1.0-smoothstep(0.0,0.65*uEdgePx,distance);
        // A shining surface shows its water, not a ruled grid: the resting curves fade, crests stay whole.
        // A passing crest lights its curves gently (they used to flash at over half strength, the lake's busiest motion).
        float curveCoverage=waveWire*(0.11*(1.0-0.8*uWaterShine)+0.22*min(crest,1.5));
        // Pass 6: faint at rest (long smooth curves across a mirror read as scratches, not water), still lit by
        // the music's crests.
        float network=(1.0-smoothstep(0.0,0.9*uEdgePx,rippleDistance))*rippleClarity
                      *(0.06+0.22*min(crest,1.5)+0.2*vEnergy)*min(3.0*uWaterDetail,1.4);   // Water Detail 0: none
        // Rings lapping out from every shore (concentric round an island), drifting slowly outward and
        // fading over open water; drawn as the network's lines, so they glow with it.
        float bankUv=max(shore,0.0)/(float(uTerrainSize-1)*uTerrainGrid.z);
        float ringPhase=bankUv*36.0-clockRuns(uWaterTime,0.06);
        float ringPx=abs(fract(ringPhase)-0.5)/max(ringPerPixel,1e-5);
        float rings=(1.0-smoothstep(0.0,1.1*uEdgePx,ringPx))*exp(-bankUv/0.06)
                    *(1.0-smoothstep(0.12,0.22,ringPerPixel))*min(3.0*uWaterDetail,1.4)*(0.8+1.6*uWaterReact)
                    *(water ? smoothstep(0.004,0.02,bankUv) : 0.0);
        network=max(network,rings);
        curveCoverage=mix(curveCoverage,clamp(network,0.0,1.0),uWaterShine);
        float sheenCoverage=sheen*(0.12+0.08*crest)*uWaterDetail;
        line=(1.0-(1.0-curveCoverage)*(1.0-sheenCoverage))*waterCoverage*uWaterLines.x;
    }
    float ridgeWeight=clamp(base*0.8+0.2*light+0.15*sin(vWorld.x*7.0+vWorld.z*5.0),0.0,1.0);
    vec3 wire=palette*(water ? 0.65+0.55*crest : 0.65+0.2*ridgeWeight+1.65*vEnergy*ridgeWeight);
    // General land/water mesh wires are retired, but independently composed
    // travelling water accents remain. The lake perimeter is separate below.
    if (waterCoverage<=0.0) line=0.0;
    if (uPass == 0) {
        // Reflection has no land fill. Broken horizontal water bands split
        // the mirrored wires into trails instead of accumulated opaque slabs.
        vec2 p=reflectionPlane.xz;
        float ripple=sin(p.y*65.0 + p.x*3.0 + clockSwings(uWaterTime,0.18))
                    + 0.45*sin(p.y*117.0-p.x*11.0-clockSwings(uWaterTime,0.09));
        float breakup=mix(0.02,1.0,smoothstep(0.0,0.8,ripple));
        float decay=exp(-abs(vWorld.y)*1.5);
        shoreLight*=uWaterLines.y;
        float alpha=max(line*uLineColor.a,shoreLight*uCrestColor.a)*uReflection*0.85*breakup*decay*distanceFade;
        if (alpha < 0.002) discard;
        vec3 reflected=wire*1.6+palette*shoreLight;
        FragColor=vec4(reflected,alpha);
        vec3 lineGlow=mix(wire,uWaterLineGlowColor.rgb*(0.65+0.55*crest),uWaterLineGlowColor.a)*uWaterLineGlow;
        Emission=sceneEmission((lineGlow*1.6+palette*shoreLight)*alpha*uGlow*0.45);
        return;
    }
    // The original event crest illuminates curved water detail. Keep troughs
    // dark instead of covering each crest with an opaque luminous sheet.
    float ring = water ? clamp(crest*0.03,0.0,0.08) : 0.0;   // gentle: a crest washing the lake read as busy flashing patches
    vec3 eye=uEye;
    vec3 view=normalize(eye-vWorld);
    n=faceforward(n,-view,n);
    vec4 bodyColour=uBodyKind==0 ? uSunColor : uMoonColor;
    vec3 toBody=normalize(uBodyPosition-vWorld);
    // Shadowing by the authored relief is marched only on the authored grid: land rolling on past it toward
    // the horizon is lit unshadowed (most of the land on screen; the march there cost more than all the rest).
    bool bodyLight=uSunEnabled==1 && (uLightStrength>0.0 || glassWeight>0.0)
                   && (basinOutside(vUv)>1e-6 || !sceneHeightfieldVolumeLightOccluded(uTerrain,uTerrainSize,vWorld+vec3(0.0,0.005,0.0),
                                                          uBodyPosition,uHalfWidth,SHOCKWAVE_DEPTH,uLand.x/1.25));
    if (bodyLight && uLightStrength>0.0) {
        fill+=bodyColour.rgb*bodyColour.a*uLightStrength*max(dot(n,toBody),0.0)*0.32;
    }
    // The wet fringe is as see-through as the water it belongs to (an opaque land fill there showed every
    // square water cell beside an island or cove as a block).
    float fillAlpha=uFloor*mix(uTerrainFillColor.a,uWaterColor.a*0.55,waterCoverage);
    vec3 shineEmission=vec3(0.0);
    // Land settled into the distant haze (detail faded out) shows none of its glass, so it skips the material;
    // land past the authored grid takes one environment sample instead of the rough five (the terrain reaching
    // on to the horizon is most of the land on screen, distant and small, where the blur is under a pixel).
    if (glassWeight>0.0 && detailFade>0.001) {
        SceneMaterial material=SceneMaterial(uGlassTint.rgb,roughness,0.0,0.5,vec3(0.0));
        vec3 reflected=reflect(-view,n);
        vec3 environment=basinVisibleSkyRadiance(vWorld,reflected);
        if (basinOutside(vUv)<1e-6 && roughness>0.12) {
            vec3 tangent=normalize(cross(reflected,abs(reflected.y)<0.9 ? vec3(0.0,1.0,0.0) : vec3(1.0,0.0,0.0)));
            vec3 bitangent=cross(reflected,tangent);
            environment=(environment*2.0
                         +basinVisibleSkyRadiance(vWorld,normalize(reflected+tangent*roughness))
                         +basinVisibleSkyRadiance(vWorld,normalize(reflected-tangent*roughness))
                         +basinVisibleSkyRadiance(vWorld,normalize(reflected+bitangent*roughness))
                         +basinVisibleSkyRadiance(vWorld,normalize(reflected-bitangent*roughness)))/6.0;
        }
        // Emissive neon sky is a lighting source: retain dark face interiors
        // while the shared Fresnel response exposes continuous grazing curves.
        vec3 glass=uGlassTint.rgb*0.035+environment*3.0*sceneEnvironmentBrdf(sceneMaterialF0(material),roughness,max(dot(n,view),1e-4));
        if (bodyLight) glass+=sceneBrdfLight(material,n,view,toBody,bodyColour.rgb*bodyColour.a*0.7);
        // Glossy rims: grazing glass the Sun/Moon can see catches its light along every crest and silhouette (a
        // Fresnel sheen in the body's colour), so rolling glass dunes read as polished, rim-lit forms.
        if (bodyLight) {
            float grazing=1.0-clamp(dot(n,view),0.0,1.0);
            // Only surfaces facing the body's side catch it (a body below their horizon lights nothing).
            glass+=bodyColour.rgb*bodyColour.a*pow(grazing,4.0)*0.9*smoothstep(0.0,0.25,dot(n,toBody));
        }
        fill=mix(fill,glass,glassWeight);
        fillAlpha=max(fillAlpha,glassWeight*0.85);
    }
    // Water reads as water whatever the land's surface style: a tinted body under a rippled mirror of
    // the real sky (Fresnel: dark looking down, bright at grazing angles). The Sun/Moon at infinity
    // appear in it as a natural glint. Land keeps its own material.
    // The wet fringe below the visible shoreline shines as water too (a dark mirror stopping at the square
    // control cells drew their staircase inside every gentle shore).
    float wetness=water ? 1.0 : wetShore;
#ifndef NEON_RAIN
    vec3 wavelets=wetness>0.0 && (uWaterGlint>0.0 || uWaterShine*uWaterDetail>0.0) ? basinWavelets(vWorld,vec2(fwidthX,depthPerPixel))
                                                                                  : vec3(0.0);
#endif
    // Water Swell here: the sea and the hits' rings, each its height, its slope and its crest. The wavelets ride on it: they
    // are the voice's, flat while it rests and steep while it sings.
    vec4 sea=vec4(0.0);
    vec4 rings=vec4(0.0,0.0,0.0,1.0);
    vec2 lean=vec2(0.0);                 // how it all leans across the view and along it, for the Moon's path
    // Of a ring's front what is left before its crest hides it is a sliver as bright as all of it: a hard line, no crest.
    float softly=1.0;
    vec3 lamp=vec3(1.0,0.0,1.0);
    if (wetness>0.0 && uSwell.w>0.0) {
        float settles=(basinOutside(vUv)<1e-6 ? smoothstep(0.0,SHORE_WAVE,shore) : 1.0)*(1.0-smoothstep(0.6,2.4,basinOutside(vUv)));
        sea=basinSwell(vWorld.xz,max(fwidthX,0.6*depthPerPixel),uWaterTime,rings,lamp)*settles;
        rings=vec4(rings.xyz*settles,mix(1.0,rings.w,settles));
#ifndef NEON_RAIN
        vec2 ahead=basinAhead(),across=vec2(-ahead.y,ahead.x);
        vec2 steep=mix(vec2(1.0),vec2(0.35+0.45*uSwell.y,0.55+0.35*uSwell.x+0.6*uSwell.y),uSwell.w);
        wavelets.xy*=steep*rings.w;
        wavelets.z=wavelets.z*steep.y*steep.y+(0.010*uSwell.x*uSwell.x+0.004*uSwell.y)*settles*smoothstep(0.012,0.05,depthPerPixel);
        // The sea breaks the path along its length and leaves its width to the voice; a ring bends it whole.
        lean=vec2(0.25*dot(across,sea.yz)+dot(across,rings.yz),dot(ahead,0.45*sea.yz+rings.yz));
        float shown=dot(normalize(vec3(-sea.y-rings.y,1.0,-sea.z-rings.z)),view)/max(view.y,0.02);
        softly=mix(1.0,0.12+0.88*smoothstep(0.35,1.0,shown),max(smoothstep(0.02,0.10,length(rings.yz)),smoothstep(0.0015,0.005,abs(rings.x))));
#endif
    }
#ifndef NEON_RAIN
    vec2 beside=vec2(0.0);
    vec4 glintLines=vec4(0.0);
    if (wetness>0.0 && uSwell.w>0.0) {
        beside=basinBeside(vWorld);
        // A 1080th of the picture, or a pixel where that is more.
        vec3 down=uEye-vWorld;
        glintLines=basinGlintLines(beside,max(depthPerPixel,dot(down,down)/max(abs(down.y),1e-3)*uTan.y/540.0));
    }
#endif
    if (wetness>0.0 && uWaterShine>0.0) {
        vec2 rp=vWorld.xz*vec2(9.0,13.0);
        vec3 ripple=vec3(sin(rp.x+clockSwings(uWaterTime,0.06))+0.5*sin(rp.y*1.7-clockSwings(uWaterTime,1.7*0.045)),0.0,
                         cos(rp.y-clockSwings(uWaterTime,0.045))+0.5*cos(rp.x*1.3+clockSwings(uWaterTime,1.3*0.06)));
        // Water Detail 0: a still mirror; otherwise the slow swell and the small ripples tilt it.
        // The mirror leans only partly with the mesh's facets: their flat triangles, tilting as waves pass,
        // made the reflection jump in blotches from triangle to triangle (busy motion on a calm lake).
        vec3 calm=normalize(mix(vec3(0.0,1.0,0.0),n,0.08));
        vec3 wn=normalize(calm+0.04*uWaterDetail*ripple+vec3(-rippleSlope.x,0.0,-rippleSlope.y)*mix(8.0,18.0,smoothstep(0.15,0.4,uWaterDetail))*uWaterDetail);
#ifdef NEON_RAIN
        vec2 rainedTilt=basinRainedTilt(struck);
        vec3 swell=basinRainedSwell(vWorld.xz);
        wn=normalize(vec3(-0.06*swell.y,1.0,-0.06*swell.z)-vec3(rainedTilt.x,0.0,rainedTilt.y));
#endif
        if (uSwell.w>0.0) wn=normalize(wn-vec3(sea.y+rings.y,0.0,sea.z+rings.z));
        vec3 mirror=reflect(-view,wn);
#ifdef NEON_RAIN
        mirror.y=sqrt(mirror.y*mirror.y+0.0036);      // a steep ring turns the mirror past the horizon: no crease there
        mirror=normalize(mirror);
#else
        // The mirror shows the sky above the water; a wave that turns it past the horizon draws no crease there.
        mirror.y=uSwell.w>0.0 ? sqrt(mirror.y*mirror.y+0.0036*uSwell.w) : abs(mirror.y);
#endif
#ifdef NEON_RAIN
        vec3 sky=basinVisibleSkyRadiance(vWorld,mirror);
#else
        vec3 sky=basinVisibleSkyRadiance(vWorld,mirror,1.0-min(2.0*uWaterGlint,1.0));
#endif
        // The land and its glowing skyline in the mirror, as strong as Water Reflection; ripples break it up.
        if (uReflection>0.0) {
            float rim;
#ifdef NEON_RAIN
            // Water that is rained on is matt: the far hills lie in it without an edge.
            float land=basinMirrorLand(vWorld,mirror,0.10,rim)*uReflection;
            rim=0.0;                                               // nor a line of their glow
#else
            // The wavelets lean the mirror too: the skyline's glow lies on the water in flecks, never as a drawn ring.
            vec2 ahead=basinAhead();
            vec3 leaned=vec3(ahead.x*wavelets.y-ahead.y*wavelets.x,0.0,ahead.y*wavelets.y+ahead.x*wavelets.x);
            vec3 broken=reflect(-view,normalize(wn-0.6*leaned));
            broken.y=abs(broken.y);
            float land=basinMirrorLand(vWorld,broken,0.10+0.05*uWaterDetail+1.2*sqrt(wavelets.z),rim)*uReflection;
            // Near, where each wave is seen, the flecks would be outlines; a swell's waves are seen further off.
            rim*=smoothstep(0.006*uSwell.w,0.006+0.014*uSwell.w,wavelets.z);
#endif
            vec3 landColour=uTerrainFillColor.rgb*0.7+sky*0.08;
            vec3 skylineColour=min(uCrestColor.rgb*0.85,vec3(1.0))*uCrestColor.a;
            sky=mix(sky,landColour,land)+skylineColour*rim*uReflection*SKYLINE_GLOW;
        }
        float fresnel=0.04+0.96*pow(1.0-clamp(dot(wn,view),0.0,1.0),5.0);
        vec3 depthTint=uWaterColor.rgb*(0.45+0.35*light);
        // A neon lake is a dark mirror: even looking down it shows the sky and land above it (an artistic
        // floor on the Fresnel term), brightening toward grazing angles.
        // Pass 6: darker (the mocks' lakes are near-black mirrors whose light is the reflection column and the
        // glints): a lower floor and a darker body.
        float mirrorWeight=clamp((0.12+0.88*fresnel)*(0.35+0.65*uWaterShine),0.0,1.0);
        vec3 surface=mix(depthTint*0.8,sky,mirrorWeight);
        // A passing wave lifts the body itself, not only its crest lines, so music moves the water (gently:
        // a swell washing the whole lake read as a bright sheet).
        surface+=palette*smoothstep(0.3,1.8,crest)*0.07;
        // Ripple highlights: each crest catches the bright band above the far horizon, in the water's own
        // line/crest colours, so the lake shimmers in short horizontal strokes (brighter with the music).
        vec2 heading=normalize(vec2(-uBack.x,-uBack.z)+vec2(1e-5,0.0));
        vec3 glowDirection=normalize(vec3(heading.x,0.10,heading.y));
        float highlight=pow(clamp(dot(mirror,glowDirection),0.0,1.0),16.0)*smoothstep(0.55,0.95,rippleHeight);
        vec3 shimmer=mix(uLineColor.rgb,uCrestColor.rgb,0.5+0.5*sin(vWorld.x*2.3+vWorld.z*1.7));
#ifndef NEON_RAIN
        surface+=shimmer*highlight*(0.3+0.3*min(crest,1.5)+0.25*vEnergy)*uWaterDetail*0.9;
#else
        float lone;
        vec4 ridge=basinCrest(vWorld.xz,struck,lone);
        surface+=basinRainedLight(struck,vWorld.xz,heading,ridge,lone,swell,fresnel,max(fwidthX,depthPerPixel));
        // Far off the drops' own spray stands over the water as mist, in the sky's light.
        surface=mix(surface,basinRainMist(),0.8*basinRainMistOver(length(vWorld-uEye)));
#endif
        // Pass 5: the mock's lake is a dark mirror broken everywhere into short horizontal glints (its ripples'
        // crests catching the glowing ridges and sky), not a smooth sheet: every ripple crest takes a faint
        // stroke of the water's colours, brightening toward grazing angles and with the music.
#ifndef NEON_RAIN
        // A stroke is the face of a wavelet leaning to the bright band over the far shore; finer than a pixel they are a sheen.
        float strokes=clamp((wavelets.y-0.07)/0.24,0.0,1.6),spread=wavelets.z/(wavelets.z+0.004);
        float glints=mix(strokes*strokes*strokes,0.10,spread)*(0.5+0.5*fresnel);
        if (uSwell.w>0.0) {
            vec2 across=vec2(-basinAhead().y,basinAhead().x),along=basinAhead(),body=normalize(toBody.xz+1e-5);
            vec3 leaned=reflect(-view,normalize(wn-0.8*vec3(across.x*wavelets.x+along.x*wavelets.y,0.0,across.y*wavelets.x+along.y*wavelets.y)));
            // A calm lake holds the glow that lies low over the far shore, most under the Moon, in long quiet bands (low).
            // A running one shows its waves: the side turned to the Moon is lit, the other dark, a crest and a ring's edge bright.
            vec2 slope=sea.yz+rings.yz;
            float turned=-dot(body,slope),lively=smoothstep(0.015,0.10,length(slope));
            float under=pow(max(dot(normalize(vWorld.xz-uEye.xz+1e-5),body),0.0),5.0);        // most under the Moon
            // A slope that leans the mirror to the dark sky keeps most of that glow: a sea is never darker than the calm.
            float low=max(exp(-sqrt(leaned.y*leaned.y+0.0016)/0.20)*(0.45+0.55*pow(max(dot(normalize(leaned.xz+1e-5),body),0.0),6.0)),
                          0.72*exp(-abs(view.y)/0.20)*(0.45+0.55*under));
            // Broken by the wavelets that ride on it: short pieces of light, never a drawn line.
            // Steeper than any swell, a hit's front is the brightest of them.
            float facing=turned-0.55*wavelets.y,faces=(smoothstep(0.02,0.26,facing)+0.6*smoothstep(0.28,0.62,facing))*lively;
            // On a high sea's far sides the small waves that ride there still catch some.
            faces=max(faces,0.62*uSwell.x*smoothstep(0.015,0.16,-wavelets.y)*lively);
            // Near the viewer a lit face is no smooth patch but the thin lines of its ripples, gathered at the crest.
            float close=smoothstep(1.45,0.85,length(vWorld-uEye)),crested=smoothstep(0.07,0.19,sea.w/clamp(1.1*uSwell.x,0.35,1.0)),ringed=smoothstep(0.02,0.10,length(rings.yz));
            // A ring's band is seen so from further off, or it is a pale smear.
            float drawn=max(close,0.85*ringed*smoothstep(2.8,1.5,length(vWorld-uEye)));
            faces*=mix(1.0,(0.10+1.5*max(glintLines.x,glintLines.y))*(0.55+0.9*max(crested,ringed)),drawn*(1.0-0.8*ringed*(1.0-SWELL_RING_CLEAR(uSwell.x))));
            surface*=1.0-(0.42-0.20*ringed)*uSwell.w*smoothstep(0.02,0.20,-turned)*lively;     // the far side of a wave lies in its shade
            // A ring's own share of it goes out evenly all along the ring: its steepest end stood alone for half a second.
            faces*=softly*mix(1.0,lamp.x,length(rings.yz)/(length(rings.yz)+length(sea.yz)+1e-4));
            ringed*=lamp.x;
            // Far from the Moon's way a loud passage's crests and rings catch the light by themselves, on their side of the
            // Moon, or half the lake would sleep.
            float raised=smoothstep(0.10,0.95,uSwell.x)*(1.0-under)*max(crested,ringed)*smoothstep(-0.05,0.07,facing)*softly;
            raised*=mix(1.0,mix(0.35+1.6*max(glintLines.x,glintLines.y),0.62+0.55*glintLines.w,ringed),close);
            // The side of the lake the lit limb turns away from lies dark at rest. The music's waves show themselves there by what
            // they mirror: a face that leans over far enough turns the Moon and its glow to the eye, the calm lake does not.
            vec2 from=(basinItem(vWorld)-uField.xy)/uField.w-uRayLight.xy;
            float gone=uRayFan.z>0.0 ? 1.0-smoothstep(-0.55,0.15,dot(normalize(from+1e-5),uRayFan.xy)) : 1.0-under;
            if (gone>0.0) {
                vec3 face=reflect(-view,normalize(wn-0.5*vec3(slope.x,0.0,slope.y)-0.8*vec3(across.x*wavelets.x+along.x*wavelets.y,0.0,across.y*wavelets.x+along.y*wavelets.y))),
                     flat_=reflect(-view,vec3(0.0,1.0,0.0));
                // The glow about the Moon (x), and what of it lies low along the far shore, less with the way from under it (y).
                vec2 shownGlow=vec2(pow(max(dot(face,toBody),0.0),6.0),exp(-abs(face.y)/0.20)*(0.35+0.65*pow(max(dot(normalize(face.xz+1e-5),body),0.0),2.0))),
                     calmGlow=vec2(pow(max(dot(flat_,toBody),0.0),6.0),exp(-abs(flat_.y)/0.20)*(0.35+0.65*pow(max(dot(normalize(flat_.xz+1e-5),body),0.0),2.0)));
                float driven=clamp(1.15*smoothstep(0.08,0.85,uSwell.x)+0.35*uSwell.y,0.0,1.2),drawnNear=smoothstep(2.3,1.1,length(vWorld-uEye));
                float mirrored=dot(max(shownGlow-calmGlow,vec2(0.0)),vec2(1.3,0.8))*mix(1.0,0.22+1.5*max(glintLines.x,glintLines.y),drawnNear)
                              +0.60*uSwell.y*glintLines.z*max(shownGlow.x,shownGlow.y)*drawnNear
                              +0.16*uSwell.x*max(glintLines.x,glintLines.y)*drawnNear;       // a loud sea is nowhere without a line of light
                mirrored/=1.0+0.55*mirrored;
                surface+=uSwell.w*gone*driven*mirrored*1.30*softly*mix(basinAirColour(),bodyColour.rgb,0.08+0.40*mirrored*mirrored);
            }
            surface+=uSwell.w*(basinAirColour()*0.22*low+mix(basinAirColour(),bodyColour.rgb,0.22)*((0.17+0.14*under)*faces+0.38*raised));
            glints=mix(glints,min(glints*(0.3+0.5*faces+1.2*raised),0.5),uSwell.w);      // fine sparkle only, and never past its colour
        }
#else
        float glints=0.0;                             // the strokes of a calm evening: rain breaks them up
#endif
        fill=mix(fill,surface,uWaterShine*wetness);
        // The glints sit on top of the mirror in the ridges' colours (the mock's violet-magenta strokes).
        vec3 glintColour=mix(uLineColor.rgb,uCrestColor.rgb,0.7);
        fill+=glintColour*glints*(0.9+0.6*min(crest,1.5)+0.5*vEnergy)*min(2.0*uWaterDetail,1.0)*uWaterShine*wetness;
        fillAlpha=max(fillAlpha,uWaterShine*wetness*(0.6+0.4*fresnel));
        shineEmission=sky*fresnel*uWaterShine*wetness*0.12;   // pass 6: a dark mirror's own glow stays faint
    }
    // The same continuous surface settles into opaque atmospheric land at
    // its far horizon. Keep depth/coverage while fading detail and glow.
    if (!water) {
        vec3 distant=uSkyColor.rgb*(0.65+0.08*uSkyStrength)+uTerrainFillColor.rgb*0.08;
        fill=mix(distant,fill,detailFade);
        fillAlpha=mix(1.0,fillAlpha,detailFade);
    }
    // No normal/grazing skyline approximation: it lit broad internal slopes,
    // not the visible terrain/sky boundary. Skyline now has its own thin pass.
    float lineAlpha=line*uLineColor.a;
    float ringAlpha=ring*uCrestColor.a;
    float shoreAlpha=clamp(shoreLight*(0.55+0.95*vEnergy+0.8*uWaterReact),0.0,1.0)*uCrestColor.a*uWaterLines.y;
    vec3 premult=fill*fillAlpha*(1.0-lineAlpha)+wire*lineAlpha;
    float alpha=fillAlpha*(1.0-lineAlpha)+lineAlpha;
    premult=premult*(1.0-ringAlpha)+palette*ringAlpha;
    alpha=alpha*(1.0-ringAlpha)+ringAlpha;
    vec3 shoreColour=mix(uLineColor.rgb,uCrestColor.rgb,clamp(0.5+0.45*sin(vWorld.x*3.0+vWorld.z*2.0),0.0,1.0));
    premult=premult*(1.0-shoreAlpha)+shoreColour*shoreAlpha;
    alpha=alpha*(1.0-shoreAlpha)+shoreAlpha;
    // Spire Glow: the land Growth raised lights in the chosen colour on a hit, most at the tallest tips. The face is
    // tinted under the lines, which take the colour themselves.
    float spire=vSpire>0.0 && !water ? vSpire*uSpireGlowColor.a*(1.0-wetShore)*detailFade : 0.0;
    float spireFace=0.0;
    if (spire>0.0) {
        spireFace=SPIRE_FACE*min(spire*sqrt(spire),1.0);
        premult=premult*(1.0-spireFace)+uSpireGlowColor.rgb*spireFace;
        alpha=alpha*(1.0-spireFace)+spireFace;
    }
    // Contour Lines: the range drawn as a wireframe of rows across it (lines of constant depth draped over the
    // land, so every ridge and foothill shows its profile slice), a few pixels apart at least (they fade where
    // they would crowd), in the palette leaning toward the ridge colour and brightening with the spectrum's
    // energy. Crests themselves are the skyline pass's silhouettes.
    if (uPass==1 && uContourLines>0.0) {
        float dry=(water ? 0.0 : 1.0)*(1.0-wetShore)*detailFade*smoothstep(0.0,0.05,base);
        float contourPx=abs(fract(landContour-0.5)-0.5)/max(landContourPerPixel,1e-5);
        float contour=(1.0-smoothstep(0.35,1.1,contourPx))*(1.0-smoothstep(0.2,0.45,landContourPerPixel))
                      *basinContourRegion(vUv,base);
        float contourAlpha=clamp(contour*uContourLines*0.7*(0.75+1.1*vEnergy),0.0,1.0)*dry;
        vec3 contourColour=mix(uLineColor.rgb,palette,0.3+0.4*smoothstep(0.4,0.9,base));
        if (vTrace>0.0) contourColour=mix(contourColour,uTraceColor,vTrace);    // the lines stand in the marks' rows
        if (spire>0.0) contourColour=mix(contourColour,uSpireGlowColor.rgb,min(spire,1.0));
        premult=premult*(1.0-contourAlpha)+contourColour*contourAlpha;
        alpha=alpha*(1.0-contourAlpha)+contourAlpha;
        landLineGlow=contourColour*contourAlpha*0.9;
        if (vTrace>0.0) landLineGlow+=uTraceColor*contourAlpha*TRACE_LIGHT*basinTraceEdge(vTrace,distance(uEye,vWorld))
                                     *(1.0-min(spire,1.0));
        if (spire>0.0) landLineGlow+=uSpireGlowColor.rgb*contourAlpha*spire*SPIRE_LINE_LIGHT;
    }
    // Shore Glow: light along the actual visible shoreline, spreading over the water (a short lip up the
    // dry bank), in screen pixels so near and distant shores glow alike. It only ever adds to the shoreline.
    float edgeGlow=0.0;
    vec3 edgeColour=mix(shoreColour,uShoreGlowColor.rgb,uShoreGlowColor.a);
    // It belongs to the shoreline: Water Lines fades it with the line and skips it when the line is hidden.
    if (uShoreGlow>0.0 && uWaterLines.y>0.0 && basinOutside(vUv)<1e-6) {
        float px=basinShorePixels(shore,shorePerPixel,uvPerPixel);
        float reach=1.2+2.8*min(uShoreGlow,2.0);
        edgeGlow=(px>=0.0 ? exp(-px/reach) : exp(px/(0.35*reach)))*uShoreGlow*(0.75+0.5*vEnergy+0.8*uWaterReact);
        float edgeAlpha=clamp(0.45*edgeGlow,0.0,0.85)*uWaterLines.y;
        edgeGlow*=uWaterLines.y;
        premult=premult*(1.0-edgeAlpha)+edgeColour*edgeAlpha;
        alpha=alpha*(1.0-edgeAlpha)+edgeAlpha;
    }
    // Sun/Moon path: glittering streaks on the water under the body, brightening with the halo's music.
    float glintLight=0.0;
    vec3 glintColour=mix(bodyColour.rgb,vec3(1.0),0.15);
    if (wetness>0.0 && uWaterGlint>0.0 && uSunEnabled==1) {
        float gain=uGlintLight.x>0.0 ? basinCelestialHaloGain(uGlintLight.xy,uGlintLight.z,uGlintLight.w) : 1.0;
#ifndef NEON_RAIN
        // The higher the sea, the steeper a ring stands on it: only its steepest line is its front.
        float high=smoothstep(0.45,0.90,uSwell.x),ring=smoothstep(0.02,0.10,length(rings.yz))*lamp.x;
        float front=uSwell.w>0.0 ? SWELL_RING_CLEAR(uSwell.x)*smoothstep(mix(0.07,0.18,high),mix(0.27,0.46,high),-dot(normalize(uBodyPosition.xz-vWorld.xz),rings.yz))*softly*lamp.x : 0.0;
        float path=(uSwell.w>0.0 ? basinSwellPath(vWorld,wavelets,lean,vec2(fwidthX,depthPerPixel),beside,glintLines,rings.w,ring,front,lamp) : basinWaterGlint(vWorld,wavelets,vec2(fwidthX,depthPerPixel)))
                   *(basinOutside(vUv)<1e-6 ? smoothstep(0.0,0.8,shore) : 1.0);     // never on a hill's wet foot
#else
        float path=basinWaterGlint(vWorld,depthPerPixel,rippleHeight,screenPerPixel);
#endif
        glintLight=GLINT_SHARE*wetness*path*(0.75+0.25*gain+0.6*uWaterReact)*bodyColour.a;
        if (uSwell.w>0.0) {
            // Green where it fades and the Moon's own pale light in the middle.
            glintLight=min(glintLight,0.92);
            glintColour=mix(glintColour,mix(basinAirColour()*0.75,bodyColour.rgb,smoothstep(0.05,0.55,glintLight)),uSwell.w);
        }
        float glintAlpha=clamp(glintLight,0.0,1.0);
        premult=premult*(1.0-glintAlpha)+glintColour*glintAlpha;
        alpha=alpha*(1.0-glintAlpha)+glintAlpha;
    }
    vec3 reactLight=vec3(0.0);
    // The lake's lift reaches wherever the net draws; as Water Lines hides the net it eases onto the rest of the water
    // too (where the net had faded to nothing), so at 0 it is one flat lift over the whole lake, with no pattern.
    float reactLift=reactNet>0.0 ? 1.0 : 1.0-uWaterLines.x;
    if (uWaterReact>0.0 && waterCoverage>0.0 && reactLift>0.0) {
        // Convex in the drive: a quiet passage's net stays faint, a loud one's vivid.
        float reactGain=uWaterReact*sqrt(uWaterReact);
        float reactAlpha=clamp(reactNet*reactGain*1.4,0.0,0.95)*waterCoverage;
        premult=premult*(1.0-reactAlpha)+reactColour*reactAlpha;
        alpha=alpha*(1.0-reactAlpha)+reactAlpha;
        reactLight=reactColour*reactAlpha*1.3;
        // The whole lake lifts a little in the net's colours (the mocks' high-react water is lit, not black).
        premult+=mix(uLineColor.rgb,uCrestColor.rgb,0.6)*0.10*reactGain*waterCoverage*(1.0-reactAlpha)*reactLift;
    }
    // An eclipse's rays on this ground, and in the mist before it.
    if (uRayFan.z>0.0) {
#ifndef NEON_RAIN
        vec2 rough=water ? wavelets.xy : vec2(0.0);
#else
        vec2 rough=vec2(0.0);
#endif
        // The foot of a bank is a row of coarse facets, no slope of its own.
        float slope=basinOutside(vUv)<1e-6 ? smoothstep(0.5,4.0,-shore) : 1.0;
        premult+=basinMoonlight(vWorld,n,slope,wetness,rough,sea.yz+rings.yz,
#ifndef NEON_RAIN
            uSwell.w>0.0 ? max(glintLines.x,glintLines.y) : 0.285
#else
            0.285
#endif
            )*alpha;
    }
    vec3 shown=premult/max(alpha,1e-4);
    // Where the path, the lit waves and the rays meet there is more light than fits: it keeps its colour (each channel cut
    // at full by itself left flat grey on the far water).
    if (uRayFan.z>0.0) shown/=max(1.0,max(shown.r,max(shown.g,shown.b)));
    FragColor=vec4(min(shown,vec3(1.0)),alpha*distanceFade);
    // Only water carries lines here; their glow takes its own colour and strength.
    vec3 lineGlow=mix(wire,uWaterLineGlowColor.rgb*(0.65+0.55*crest),uWaterLineGlowColor.a)*uWaterLineGlow;
    Emission=sceneEmission((lineGlow*lineAlpha + palette*ringAlpha*0.45+shoreColour*shoreAlpha
                           +fill*fillAlpha*glassWeight*0.12+shineEmission*fillAlpha
                           +edgeColour*edgeGlow*1.2+glintColour*glintLight*GLINT_GLOW*(1.0-0.65*uSwell.w)+landLineGlow+reactLight)
                           *uGlow*distanceFade*detailFade);
    if (spire>0.0) Emission+=sceneEmission(uSpireGlowColor.rgb*spireFace*SPIRE_FACE_LIGHT*distanceFade);
}
"""
)

# Screen-space silhouette of the real displaced terrain. Draw the SAME triangle
# lattice shifted up just over one physical pixel, slightly farther in depth.
# The existing terrain depth hides all interior fragments. No projected-column
# max and no separate guessed mountain topology; output only where land meets sky.
#: The way over the ground (x, z) that keeps a point's own column of the screen, for a camera without roll: the camera's
#: heading in the middle of the picture, fanning out toward its sides. side: the point's view x over its depth.
COLUMN_AWAY_GLSL = """
vec2 basinColumnAway(vec3 right, vec3 back, float side) {
    return normalize(normalize(-back.xz+vec2(1e-5,0.0))+right.xz*side*length(back.xz));
}
"""
NEON_SKYLINE_VERTEX_SOURCE = (
    "#version 460 core\nlayout(location=0) in vec2 aUv;\n"
    + SHOCKWAVE_EVENTS.glsl(3) + SCENE3D_ORBIT_GLSL + HEIGHTFIELD_GLSL
    + _PROJECTION + SHOCKWAVE_WAVE_GLSL + _POSE + _DEPTH_SCALE + _TERRAIN + _UNSEEN_GLSL + COLUMN_AWAY_GLSL
    + """
out vec2 vUv;
out float vContourFade;
out float vTerrainBase;
out float vRidgeVary;
out float vRidgeNear;
out float vRidgeOver;                 // how far the land still climbs above this point on screen, in lifts
out float vSpire;
out vec2 vRidgeLit;                  // an eclipse's light on it, and how far it is a crest that hides land
uniform float uOutlineLiftNdc; // physical-pixel lift, supplied by renderer viewport
uniform float uHorizonThickness;
uniform vec4 uRidgeLight;             // an eclipse's light in the picture (right, down, in its heights), 1 while there is one, the picture's width in its heights
vec3 basinSkylinePoint(vec2 uv) {
    float base=basinBase(uv);
    return vec3((uv.x*2.0-1.0)*uHalfWidth,
                sceneHeightfieldWater(base) ? -basinDistantDrop(uv) : basinLandHeight(uv,base,basinCurve(uv)),
                -uv.y*SHOCKWAVE_DEPTH);
}
void main() {
    vec4 clip;
    if (basinUnseen(aUv,1.0,0.0,clip)) {
        vUv=aUv;
        vContourFade=vTerrainBase=vRidgeVary=vRidgeNear=vRidgeOver=vSpire=0.0;
        vRidgeLit=vec2(0.0);
        gl_Position = clip;
        return;
    }
    float base=basinBase(aUv);
    float smoothed=basinCurve(aUv);
    vec3 world=vec3((aUv.x*2.0-1.0)*uHalfWidth,
                    sceneHeightfieldWater(base) ? -basinDistantDrop(aUv) : basinLandHeight(aUv,base,smoothed),
                    -aUv.y*SHOCKWAVE_DEPTH);
    vSpire=uReactionForms.w>0.0 ? basinSpireGlow() : 0.0;
    clip=basinClip(world);
    // Near ridges draw thicker with Depth Scale, like the marks on the same land.
    float growth=basinDepthGrowth(clip.w);
    float width=mix(1.8,uHorizonThickness,smoothstep(0.0,0.25,basinOutside(aUv)))*growth;
    // Pass 6: ridges on the authored land swell and thin along their length (the mocks' near dune crests are
    // soft glows that widen, brighten and fade out, not one even stroke); the distant horizon keeps its
    // authored thickness. A smooth function of the land position, so it stays put on the ground.
    float vary=0.5+0.5*sin(world.x*2.3+world.z*1.1+1.7*sin(world.z*0.9-world.x*0.6));
    vary=0.65*vary+0.35*(0.5+0.5*sin(world.x*5.3-world.z*3.1+0.8));
    float inside=1.0-smoothstep(0.0,0.25,basinOutside(aUv));
    // Never wider than 1.45x: the lift is a screen shift of the whole land, and a larger one exposed the lifted
    // copy over a near dune's own face as a solid lobe (Preset 3, lead review 2026-11-06). Near ridges get their
    // breadth from a softer core and its glow instead.
    float nearRidge=smoothstep(1.05,1.6,growth);
    width*=mix(1.0,mix(0.45,1.45,vary),inside);
    vRidgeVary=mix(1.0,vary,inside);
    vRidgeNear=inside*nearRidge;
    vRidgeLit=vec2(1.0);
    if (uRidgeLight.z>0.0) {
        // An eclipse draws its crests with a fine pen: bright under the Moon, a hair far from it.
        vec2 at=vec2(0.5+0.5*clip.x/max(clip.w,1e-4),0.5-0.5*clip.y/max(clip.w,1e-4))*vec2(uRidgeLight.w,1.0);
        vRidgeLit.x=exp(-length(at-uRidgeLight.xy)/0.62);
        width*=mix(0.42,0.80,vRidgeLit.x);
        vRidgeLit.y=smoothstep(0.02,0.14,world.y);          // no pen on flat land: the plain behind a valley ends in the light
    }
    clip.y+=uOutlineLiftNdc*width*clip.w;
    // Farther than the same real surface, never internal paint: a fixed NDC offset, or 2% of the view
    // distance where that is more (near land, whose NDC depth changes fast, otherwise let the lifted copy
    // paint over its own face).
    float farPlane=basinFar();
    float farther=clip.w*((farPlane+BASIN_NEAR)-2.0*farPlane*BASIN_NEAR/(1.02*max(clip.w,1e-4)))/(farPlane-BASIN_NEAR);
    // Pass 7: a face climbing up the screen as it recedes (near land seen grazing) gains depth fast per pixel. Over
    // the lift the real surface there lies farther than 2% behind this vertex, so the lifted copy showed over the
    // land's own face as a broad sheet (Depth Scale 1, thickness 3). Push the copy behind the depth that face
    // reaches over the lift: the surface's own depth per NDC height, three quarters of a cell farther from the eye.
    // At a crest the land beyond falls away on screen, so no extra offset applies and the ridge stays in front of
    // farther land (a whole cell also swallowed interior crests in front of the next dune: Preset 3's near bands).
    // Looking along the camera's heading instead, hills at the picture's sides kept solid patches (17 Dec).
    vec2 away=basinColumnAway(uRight,uBack,basinViewPoint(world).x/max(clip.w,1e-4));
    vec2 toward=vec2(away.x/(2.0*uHalfWidth),-away.y/SHOCKWAVE_DEPTH);
    toward*=0.75/(float(uTerrainSize-1)*uTerrainGrid.z*max(abs(toward.x),abs(toward.y)));
    // Only where the face climbs on past the lift (rising further on screen than the lift): a crest within the lift is a
    // silhouette, whose copy must stay in front of the land beyond it. Eased in, never popped. A broad near dune climbs
    // the lift over several cells, so near land looks further ahead: one cell alone took such a slope for a crest, and
    // the copy painted solid patches with torn ends over its face (Preset 3 and 5's near hills, 17 Dec).
    float lift=uOutlineLiftNdc*width, from=(clip.y-lift*clip.w)/max(clip.w,1e-4);
    float extra=0.0, highest=0.0, lastRise=0.0, lastDepth=clip.w, walked=1.0;
    int looks=vRidgeNear>0.0 ? 7 : 1;
    for (int ahead=0; ahead<looks; ++ahead) {
        vec4 next=basinClip(basinSkylinePoint(aUv+toward*walked));
        float rise=next.y/max(next.w,1e-4)-from;
        // Over the top, hiding land behind it: what rises beyond is other land, and this is a crest with a line. A dip
        // that hides less than half a lift is only a ripple in the slope.
        if (next.w<=clip.w || rise<highest-0.5*lift) break;
        if (rise>lift && highest<=lift)
            extra=min(1.5*(mix(lastDepth,next.w,clamp((lift-lastRise)/max(rise-lastRise,1e-6),0.0,1.0))-clip.w),0.5*clip.w);
        highest=max(highest,rise);
        if (highest>3.0*lift) break;                                // climbed well past it
        lastRise=rise; lastDepth=next.w; walked*=1.5;
    }
    vRidgeOver=min(highest/max(lift,1e-6),3.0);
    if (uRidgeLight.z>0.0 && highest<=lift) {
        // Its line fades to both ends: it is as strong as the land behind the crest dips out of sight.
        float dip=0.0,walk=1.5;
        for (int beyond=0; beyond<5; ++beyond) {
            vec4 next=basinClip(basinSkylinePoint(aUv+toward*walk));
            float rise=next.y/max(next.w,1e-4)-from;
            if (rise>0.5*lift) break;
            dip=max(dip,-rise); walk*=2.0;
        }
        vRidgeLit.y*=smoothstep(0.5,7.0,dip/max(lift,1e-6));
    }
    extra*=smoothstep(1.0,2.0,vRidgeOver);
    float behind=clip.w*((farPlane+BASIN_NEAR)-2.0*farPlane*BASIN_NEAR/max(clip.w+extra,1e-4))/(farPlane-BASIN_NEAR);
    clip.z=max(max(clip.z+0.0012*clip.w,farther),behind);
    gl_Position=clip;
    vUv=aUv;
    vTerrainBase=base;
    // The only skyline is the visible, displaced terrain itself. Exactly
    // share its outer coverage: resurrecting faded mesh with a distant
    // radiance floor drew disconnected straight stripes above the horizon.
    vContourFade=basinDistanceFade(aUv);
    // Land right at the eye has no skyline: a ridge crossing the near plane drew one smeared bar.
    // Its fixed depth offset is too small for a slope that close, so the lifted copy also painted over it.
    vContourFade*=smoothstep(0.4,1.0,clip.w);
}
"""
)
NEON_SKYLINE_FRAGMENT_SOURCE = (
    "#version 460 core\nlayout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n"
    + HEIGHTFIELD_GLSL + _SPIRE_GLSL
    + """
in vec2 vUv;
in float vContourFade;
in float vTerrainBase;
in float vRidgeVary;
in float vRidgeNear;
in float vRidgeOver;
in float vSpire;
in vec2 vRidgeLit;
uniform vec4 uSpireGlowColor;
uniform sampler2D uTerrain;
uniform int uTerrainSize;
uniform vec4 uCrestColor;
uniform vec4 uRidgeLight;
uniform float uGlow;
uniform float uMidband;
void main() {
    // Water boundary is handled by its own existing shoreline, not this pass.
    // The border extension must use its true continued land classification,
    // not a clamp to an unrelated authored edge row.
    bool outside=any(lessThan(vUv,vec2(0.0))) || any(greaterThan(vUv,vec2(1.0)));
    if ((!outside && vTerrainBase<0.035) || vContourFade<0.005) discard;
    // Fading where the ridge thins; near ridges are a softer, translucent core whose bloom carries them.
    float alpha=uCrestColor.a*vContourFade*mix(0.3,1.0,smoothstep(0.05,0.8,vRidgeVary))*(1.0-0.35*vRidgeNear);
    // A near hill's line ends at its crest: what would lie on the face below it (more than a lift still to climb) fades.
    alpha*=1.0-smoothstep(0.0,0.15,vRidgeNear)*smoothstep(1.0,1.4,vRidgeOver);
    // Broad near ridges breathe with the midband half as much: their wide glow pumping read as busy foreground.
    float midband=clamp(uMidband,0.0,1.0)*(1.0-0.5*vRidgeNear);
    vec3 colour=min(uCrestColor.rgb*(0.78+0.16*midband),vec3(1.0));
    if (uRidgeLight.z>0.0) {
        // Held to 0..1: at the edge of a sliver seen edge-on the two are carried on far beyond their corners' values, and one
        // such pixel burnt a white disc into the bloom for a frame (23 Dec, Crescent Gap in motion).
        vec2 pen=clamp(vRidgeLit,0.0,1.0);
        alpha*=mix(0.34,1.0,pen.x)*pen.y;
        colour=mix(colour,mix(uCrestColor.rgb,vec3(1.0),0.62),smoothstep(0.35,0.95,pen.x));
    }
    alpha=clamp(alpha,0.0,1.0);
    float spire=vSpire>0.0 ? vSpire*uSpireGlowColor.a : 0.0;
    if (spire>0.0) colour=mix(colour,uSpireGlowColor.rgb,min(spire,1.0));
    FragColor=vec4(colour,alpha);
    // The ridges' glow swells with the music's midband (smoothed upstream, so it breathes rather than flickers).
    vec3 emission=colour*alpha*(0.45+0.4*uGlow)*(1.0+0.9*midband);
    if (spire>0.0) emission+=uSpireGlowColor.rgb*spire*alpha*SPIRE_RIDGE_LIGHT;
    Emission=vec4(emission,dot(emission,vec3(0.2126,0.7152,0.0722)));
}
"""
)

NEON_SKY_VERTEX_SOURCE = """#version 460 core
layout(location=0) in vec2 aUv;
out vec2 vUv;
uniform mat4 uMatrix;
uniform vec4 uField;
void main() {
    vUv=aUv;
    // At the far plane (depth exactly 1): the depth test keeps the sky, its body and its shafts' source off the land
    // before a pixel of them is worked out. The fragment writes no depth, which would put that test after it.
    gl_Position=uMatrix*vec4(uField.xy+aUv*uField.zw,0.0,1.0);
    gl_Position.z=gl_Position.w;
}
"""
NEON_SKY_FRAGMENT_SOURCE = (
    "#version 460 core\nlayout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n"
    "layout(location=2) out vec4 ShaftSource;\n"
    + SHOCKWAVE_EVENTS.glsl(3) + SCENE3D_ORBIT_GLSL + _PROJECTION + SHOCKWAVE_WAVE_GLSL + _POSE
    + _SKY_HEIGHTFIELD_GLSL + _TERRAIN + NEON_CELESTIAL_GLSL + _BODY_VISIBILITY + SCENE_OUTPUT_DITHER_GLSL
    + """
in vec2 vUv;
uniform int uSkyPass; // 0 background, 2 depth-tested body, 3 light-shaft source (depth-tested)
uniform float uMidband; // existing spectrum midband, no new DSP owner
uniform float uBeatPulse;
uniform vec2 uCelestialGlow; // brightness, musical response
uniform int uCelestialRimVertices;
// The camera's question to the Sun/Moon. A wide picture stretches a sphere away from its middle into a tilted egg;
// the sky's lamp is drawn as the round disc it is, at the same place and of the same area: the ray through the same
// point of a picture that faces the body. Its reflections and its light keep the true sphere.
vec3 basinBodyRay(vec3 ray) {
    vec3 forward=normalize(uBodyPosition-uEye);
    float off=-dot(forward,uBack), here=-dot(ray,uBack);
    if (off<0.05 || here<1e-4) return ray;
    vec3 right=normalize(uRight-forward*dot(uRight,forward)), up=cross(right,forward);
    vec2 from=vec2(dot(ray,uRight),dot(ray,uUp))/here-vec2(dot(forward,uRight),dot(forward,uUp))/off;
    from*=off*sqrt(off);
    return normalize(forward+right*from.x+up*from.y);
}
void main() {
    vec2 ndc=vec2(2.0*vUv.x-1.0,1.0-2.0*vUv.y);
    vec3 ray=normalize(basinUnview(vec3(ndc*uTan,-1.0)));
    vec3 eye=uEye, bodyRay=basinBodyRay(ray);
    // Every derivative the pass takes, taken here: in uniform control flow, before any lane can leave (R-210; Vulkan
    // ends a discarded lane, so a derivative after it reads a lane that is gone). Each is of the very operand the
    // pass below reads; the widths are passed on.
    float stripeWidth=0.0, limbWidth=0.0;
    vec2 angleGradient=vec2(0.0), sparkleWidth=vec2(0.0);
    BasinStarWidths starWidths=BasinStarWidths(vec2(0.0),vec2(0.0),vec2(0.0));
    if (uSkyPass==2) {
        ray=bodyRay;
        stripeWidth=fwidth(basinCelestialStripePhase(eye,ray));
        vec3 centre=uBodyPosition-eye;
        float separation=length(centre);
        vec3 forward=centre/max(separation,1e-5);
        float facing=dot(ray,forward);
        float radius=uBodySize/max(separation,1e-5);
        float normalizedAngle=length(cross(ray,forward))/max(facing*radius,1e-5);
        limbWidth=fwidth(normalizedAngle);
        angleGradient=vec2(dFdx(normalizedAngle),dFdy(normalizedAngle));
    } else if (uSkyPass!=3) {
        starWidths=basinStarWidths(ray/max(length(ray),1e-8));    // basinSkyBackground's unit ray
        sparkleWidth=fwidth(basinStarGrid(ray));                   // the beat stars' emission, along ray itself
    }
    if (uSkyPass==3) {
        // Only the shaft source is written here (SceneTarget.shaft_writes); at the far plane, so the
        // terrain and water already drawn leave it out where they stand in front of the light.
        float source=basinShaftSource(eye,ray,bodyRay);
        if (abs(source)<0.0001 && !(uBodyKind==1 && uMoonStyle==2)) discard;    // an eclipse's sky is all told from its ground
        ShaftSource=vec4(source,0.0,0.0,1.0);
        return;
    }
    if (uSkyPass==2) {
        // When the orbit brings the sphere close to (or around) the camera,
        // its enormous apparent disc must not wash out the whole card.
        // Preserve full orbital position and all lighting/reflection queries;
        // only the camera's visible-body pass is attenuated.
        float cameraCoverage=basinCameraBodyCoverage(length(eye-uBodyPosition),uBodySize);
        if (cameraCoverage<=0.0001) discard;
        vec3 centre=uBodyPosition-eye;
        float separation=length(centre);
        vec3 forward=centre/max(separation,1e-5);
        float facing=dot(ray,forward);
        float radius=uBodySize/max(separation,1e-5);
        // Analytic screen-angular corona OUTSIDE the sphere. It never creates
        // a second mesh or changes orbital body/light/reflection ownership.
        float normalizedAngle=length(cross(ray,forward))/max(facing*radius,1e-5);
        // Past here the widest glow at its highest gain is a small part of one step of colour: most of the sky.
        if (normalizedAngle>8.5) discard;
        vec3 bodyPoint;
        vec4 body=basinCelestial(eye,ray,stripeWidth,bodyPoint);
        body.a*=cameraCoverage;
        // The silhouette is antialiased over a pixel and a half inside the limb: the sphere's own limb feather is
        // far thinner than a pixel and stepped into a staircase once the glow no longer covered it.
        float limbPixel=max(limbWidth,1e-4);
        body.a*=1.0-smoothstep(1.0-1.5*limbPixel,1.0,normalizedAngle);
        float away=normalizedAngle-1.0;                                // to the silhouette, in body radii
        bool crescent=uBodyKind==1 && uMoonStyle==1;
        if (crescent) {
            // The light alone: its own edge, antialiased the same way, and no body where it is not.
            vec2 shape=basinMoonCrescent(eye,ray);
            away=shape.x;
            away=mix(away,max(normalizedAngle-1.0,0.0),basinMoonFilled());     // the rim closes over the gap as it goes
            body=vec4(basinMoonCrescentColour(shape.y),clamp(uMoonColor.a,0.0,1.0)*cameraCoverage*basinMoonCrescentCover(shape,normalizedAngle-1.0,1.5*limbPixel));
        }
        // The glow round the silhouette, phase-free: it surrounds the ENTIRE body, the Moon's shaded side too. Phase
        // gates the surface and the optional rim marks, never the surrounding glow. It starts at full strength on the
        // limb itself, under the body's own antialiased edge, so no dark line parts the two.
        float out_=max(away,0.0), front=step(0.0,facing)*cameraCoverage;
        vec4 bodyColour=(uBodyKind==0 ? uSunColor : uMoonColor);
        float haloGain=basinCelestialHaloGain(uCelestialGlow,uMidband,uBeatPulse);
        // A corona over about a quarter of the radius and a wide bloom over about its own diameter (the bright body
        // lighting the night air round it); land in front hides both (this pass is depth-tested).
        float haloAlpha=bodyColour.a*haloGain*front*(uBodyKind==1 ? 0.26*exp(-out_/0.26)+0.085*exp(-out_/0.95)
                                                                  : 0.23*exp(-out_/0.26)+0.04*exp(-out_/0.8));
        // The Moon's limb: a fine bright rim, as strong just inside the edge as just outside it. Along the shaded side
        // it is fainter the less of the Moon is lit: a gibbous Moon's sliver ends in a bright line, a crescent's dark
        // body in a breath of light.
        float limbGlow=0.0;
        if (crescent) limbGlow=bodyColour.a*front*(1.0-exp(-3.0*haloGain));
        else if (uBodyKind==1) {
            float lit=basinMoonLitShare();
            // The glow leans to the lit side, the more the less of the Moon is lit; it never leaves the dark side.
            vec3 outward=ray-forward*facing;
            float toward=0.5+0.5*dot(outward/max(length(outward),1e-6),normalize(basinMoonLightDirection(eye)-forward*dot(basinMoonLightDirection(eye),forward)+1e-5));
            bool eclipse=uMoonStyle==2;       // its glow is its lit limb's alone, and its dark side ends without a line
            haloAlpha*=mix(eclipse ? 0.05 : mix(0.38,1.0,lit),1.0,eclipse ? smoothstep(0.22,0.95,toward) : smoothstep(0.1,0.85,toward));
            limbGlow=bodyColour.a*front*(1.0-exp(-3.0*haloGain))*(eclipse ? smoothstep(0.45,0.95,toward)
                     : mix(mix(0.10,0.92,lit*lit),1.0,basinMoonRimIllumination(eye,ray)));
        }
        vec3 glowColour=bodyColour.rgb;
        // The further the Moon's light goes the more it is the air's: its glow belongs to the sky it stands in. An eclipse's
        // is of its rays' colour from the edge on.
        if (uBodyKind==1 && uMoonStyle==2) glowColour=mix(basinMoonEdgeColour(),bodyColour.rgb*uMoonRim,1.0-exp(-out_/0.08));
        else if (uBodyKind==1) glowColour*=mix(vec3(1.0),basinAirColour(),0.8*(1.0-exp(-out_/0.22)));
        float rimMarks=0.0;
        if (uCelestialRimVertices!=0 && uCelestialGlow.x>0.0 && facing>0.0) {
            rimMarks=basinCelestialRimMarks(eye,ray,normalizedAngle,angleGradient)*cameraCoverage;
            haloAlpha+=0.24*bodyColour.a*haloGain*rimMarks;
        }
        // Intensity and optional rim rewards may overlap; alpha remains a
        // coverage value even at maximum settings, never extrapolated blending.
        // Loud passages saturate softly (1-exp), so the corona never flattens into an opaque ring.
        haloAlpha=min(1.0-exp(-haloAlpha),0.98);
        float rim=0.0, outer=1.0-(1.0-haloAlpha)*(1.0-0.8*limbGlow*exp(-out_/0.035));
        if (uBodyKind==1 && !crescent && body.a>0.0001) {
            // The lit face needs none: it is as bright to its very edge.
            vec3 at=normalize(bodyPoint-uBodyPosition);
            if (uMoonStyle!=2) rim=limbGlow*smoothstep(0.935,0.962,normalizedAngle)*(1.0-basinMoonIllumination(at,eye));
        }
        float alpha=body.a+outer*(1.0-body.a);
        if (alpha<0.0001) discard;
        vec3 premult=(body.rgb+(clamp(bodyColour.rgb,0.0,1.0)-body.rgb)*rim)*body.a
                    +glowColour*outer*(1.0-body.a)+bodyColour.rgb*0.16*haloGain*rimMarks*body.a*bodyColour.a;
        vec3 colour=min(premult/max(alpha,1e-5),vec3(1.0));
        // The glow on an eclipse's black face goes down over so few steps of the scene's colour that each would be a line.
        if (uBodyKind==1 && uMoonStyle==2) colour=max(colour+sceneOutputDither(ivec2(gl_FragCoord.xy)),vec3(0.0));
        FragColor=vec4(colour,alpha);
        // The whole lunar surface emits softly, following its lit/shaded
        // albedo. A rim-only emitter read as a detached glowing tube. Keep
        // the boundary subordinate to this broad source and preserve texture.
        vec3 emission;
        if (uBodyKind==1) {
            // Bound surface radiance before shared bloom: linear gain clipped
            // the bright face white through loud passages at maximum settings.
            // The exterior halo keeps its stronger musical response.
            float surfaceGain=0.04*haloGain/(1.0+0.8*haloGain);
            emission=body.rgb*body.a*surfaceGain+glowColour*0.20*haloAlpha*(1.0-body.a)
                     +bodyColour.rgb*(0.04*rim*body.a+0.18*haloGain*rimMarks*body.a*bodyColour.a);
        } else {
            emission=(body.rgb*body.a
                     +bodyColour.rgb*(haloAlpha*(1.0-body.a)
                                      +0.9*haloGain*rimMarks*body.a*bodyColour.a))*0.20;
        }
        Emission=vec4(emission,dot(emission,vec3(0.2126,0.7152,0.0722)));
        // Sun/Moon are celestial background. Their authored analytic sphere
        // still supplies apparent pose, phase, reflection and illumination,
        // but the SAME land depth owns their visible horizon/sky coverage.
    } else {
        // One celestial coverage evaluation for ordinary stars AND the
        // independent beat-star emission attachment. No duplicate ray hits.
        float starVisibility=1.0-basinCelestialSkyMask(eye,bodyRay);
        FragColor=basinSkyBackground(eye,ray,starVisibility,starWidths);
        if (FragColor.a<0.0001) discard;
        // The sky's slow dark gradient into the 8-bit scene colour: one output step of dither (no contour bands).
        FragColor.rgb=max(FragColor.rgb+sceneOutputDither(ivec2(gl_FragCoord.xy)),vec3(0.0));
        // Separate small radiance buffer entry for event stars, not the entire
        // sky (which would turn on widespread bloom and flatten the scene).
        vec3 sparkle=basinBeatStarColour()*uStarColor.a*basinBeatStarLight(eye,ray,uStarGlow,starVisibility,sparkleWidth)*0.95;
        Emission=vec4(sparkle,dot(sparkle,vec3(0.2126,0.7152,0.0722)));
    }
}
"""
)

# N1.6 (``portable_program``): each program's loose uniforms become ONE std140 pass block its stages declare, the
# land's samplers at the units the renderer binds (the stored cells 4, a grown grid's overlay 5; an ungrown grid never
# reads the overlay). A uniform's initialiser is not Vulkan GLSL: the composed sources drop it and the block starts
# from it instead (``NEON_DEFAULTS``); the shared pieces above keep theirs for the probes that draw them loose. The
# renderer (``rendering.quick.visualizer.implementations.shockwave_grid``) keeps each program's values as its uniforms
# held them and packs them for each draw.
from rendering.gl_programs.portable import portable_program  # noqa: E402

NEON_HEIGHT_UNIT, NEON_OVERLAY_UNIT, NEON_GROWTH_UNIT, NEON_SKY_MAP_UNIT, NEON_SHORE_UNIT = 4, 5, 6, 7, 8
NEON_FIELD_UNIT = 9
NEON_SAMPLERS = {"uTerrain": NEON_HEIGHT_UNIT, "uTerrainDelta": NEON_OVERLAY_UNIT, "uGrowthSites": NEON_GROWTH_UNIT,
                 "uSkyMap": NEON_SKY_MAP_UNIT, "uShoreMap": NEON_SHORE_UNIT, "uFieldShape": NEON_FIELD_UNIT}
# What a uniform declared with an initialiser read before any draw set it.
NEON_DEFAULTS = {"uTerrainGrid": (0.0, 0.0, 1.0), "uTerrainOrigin": (0.0, 0.0, 1.0, 1.0), "uWaterLines": (1.0, 1.0)}
_INITIALISED = re.compile(r"^([ \t]*uniform[ \t]+\w+[ \t]+(\w+))[ \t]*=[^;\n]*;", re.M)


def without_initialisers(source: str) -> str:
    """``source`` with each ``uniform T name = value;`` declared as ``uniform T name;`` (its value in
    ``NEON_DEFAULTS``; an initialised uniform missing there is an error, so no default is lost silently)."""
    unknown = sorted({match.group(2) for match in _INITIALISED.finditer(source)} - set(NEON_DEFAULTS))
    if unknown:
        raise ValueError(f"initialised uniforms without a block default: {unknown}")
    return _INITIALISED.sub(lambda match: match.group(1) + ";", source)


# The basin (terrain and water) draws its pass block since its port (N5.5, 29 Nov): on the block the Glass surfaces
# draw a few pixels one 8-bit level apart from the loose form in OpenGL (19-215 of 549 recorded frames, the
# 2026-11-14 identity record), ruled an accepted likeness under the port's lower strictness. ``NEON_VERTEX_SOURCE``
# and ``NEON_FRAGMENT_SOURCE`` stay the loose texts the GPU probes compile around ``basinSurface``
# (``tests/test_neon_lake_reaction.py``, ``tools/visualizer_replay/neon_lake_music_response.py``); the product and the
# native core draw the converted ``NEON_BASIN_*`` texts.
NEON_BASIN_VERTEX_SOURCE, (NEON_BASIN_FRAGMENT_SOURCE,), NEON_BLOCK = portable_program(
    without_initialisers(NEON_VERTEX_SOURCE), (without_initialisers(NEON_FRAGMENT_SOURCE),), block="NeonBasin",
    samplers=NEON_SAMPLERS)
NEON_SKYLINE_VERTEX_SOURCE, (NEON_SKYLINE_FRAGMENT_SOURCE,), NEON_SKYLINE_BLOCK = portable_program(
    without_initialisers(NEON_SKYLINE_VERTEX_SOURCE), (without_initialisers(NEON_SKYLINE_FRAGMENT_SOURCE),),
    block="NeonSkyline", samplers=NEON_SAMPLERS)
NEON_SKY_VERTEX_SOURCE, (NEON_SKY_FRAGMENT_SOURCE,), NEON_SKY_BLOCK = portable_program(
    without_initialisers(NEON_SKY_VERTEX_SOURCE), (without_initialisers(NEON_SKY_FRAGMENT_SOURCE),),
    block="NeonSky", samplers=NEON_SAMPLERS)

_PROGRAM_SOURCES = {"basin": (NEON_BASIN_VERTEX_SOURCE, NEON_BASIN_FRAGMENT_SOURCE),
                    "skyline": (NEON_SKYLINE_VERTEX_SOURCE, NEON_SKYLINE_FRAGMENT_SOURCE),
                    "sky": (NEON_SKY_VERTEX_SOURCE, NEON_SKY_FRAGMENT_SOURCE)}
_UNGROWN_SUFFIX = " ungrown"


def ungrown_source(source: str) -> str:
    version, newline, rest = source.partition("\n")
    return version + newline + "#define NEON_LAKE_UNGROWN\n" + rest


@lru_cache(maxsize=None)
def _ungrown_sources(name: str) -> tuple[str, str]:
    # Derived on demand from the listed sources, never held as module-level shader text: the Vulkan readiness scan
    # sees only the two basin sources it already lists, which these convert with at the port.
    vertex, fragment = _PROGRAM_SOURCES[name]
    return ungrown_source(vertex), ungrown_source(fragment)


def rained_source(source: str) -> str:
    """The build that reads the struck water (``neon_struck_water``)."""
    version, newline, rest = source.partition("\n")
    return version + newline + "#define NEON_RAIN\n" + rest


def still_source(source: str) -> str:
    """The ground's build for a lake without Water Swell and a sky without an eclipse's rays: both are nothing in it, so
    what they would draw compiles away. Only skipped, their code still cost every other lake 3 to 9 % of its picture."""
    head, block, rest = source.partition("uniform NeonBasin {")
    members, end, rest = rest.partition("};\n")
    if not (block and end):
        raise ValueError("a basin stage declares its NeonBasin block once")
    return head + block + members + end + "const vec4 STILL = vec4(0.0);\n" + re.sub(r"\b(uSwell|uRayFan)\b", "STILL", rest)


def neon_program(name: str, grown: bool) -> tuple[str, str, str]:
    """Program ``name``'s key and its vertex and fragment sources: for a grid the brush never grew, the build in
    which the whole grid is the origin, so the grown-grid branches compile away (1C.10 a: an ungrown grid paid for
    them since 1B.5); a grown grid's build reads its origin and overlay. Same block layout, same pixels."""
    if grown:
        return (name, *_PROGRAM_SOURCES[name])
    return (name + _UNGROWN_SUFFIX, *_ungrown_sources(name))


__all__ = ["BasinView", "basin_view", "orbit_view", "NEON_VERTEX_SOURCE", "NEON_FRAGMENT_SOURCE",
           "NEON_BASIN_VERTEX_SOURCE", "NEON_BASIN_FRAGMENT_SOURCE",
           "NEON_SKY_VERTEX_SOURCE", "NEON_SKY_FRAGMENT_SOURCE", "NEON_SKYLINE_VERTEX_SOURCE", "NEON_SKYLINE_FRAGMENT_SOURCE",
           "NEON_BLOCK", "NEON_SKYLINE_BLOCK", "NEON_SKY_BLOCK", "NEON_DEFAULTS", "NEON_HEIGHT_UNIT", "NEON_OVERLAY_UNIT",
           "NEON_FAR_GROUND_GLSL", "NEON_GROUND_GLSL", "NEON_GROWTH_UNIT", "NEON_SAMPLERS", "NEON_SHORE_UNIT", "NEON_SKY_MAP_UNIT",
           "SHORE_HEIGHT_GLSL", "neon_program", "rained_source", "still_source", "ungrown_source",
           "without_initialisers"]
