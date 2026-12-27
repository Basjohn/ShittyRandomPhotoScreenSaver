"""The great masses of Extruded Bubble's ice ceiling (N6.8), drawn with mesh shaders: thick melted floes that run along one way and
overlap, a few great ones, middle ones between them, small ones last (``MASSES``).

A mass hangs from the surface. Round its middle its rim swells and shrinks in lobes (``rimAt``); its underside is a belly with broad
swells, worn into cups that meet in sharp ridges (``cupsAt``), and comes up to the rim in a round side (``massAt``). All of that is where the mesh's corners stand, no picture of it: a body
is divided the finer the larger it stands on screen. The sheet's map asks the same functions how deep the ice is (``massesHang``).
"""
from __future__ import annotations

import math

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_VERTEX_GLSL
from rendering.gl_programs.extruded_bubble_ice_body import ICE_BODY_GLSL
from rendering.gl_programs.extruded_bubble_ice_sheet import (
    _SHEET_PLACE_GLSL, _SHEET_SEEN_GLSL, SHEET_ALONG, SHEET_DEEP, SHEET_PARTS, SHEET_SIDE, SHEET_SPAN)
from rendering.gl_programs.extruded_bubble_water_glsl import BASIN_MEDIUM_GLSL, SHAFT_SAMPLING_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.steady_clock import STEADY_ROUNDS_GLSL

#: The floes of a square: its middle, which way it runs (radians), half its length and breadth, how deep it hangs (units). Great and
#: middle ones that run one way (from home a diagonal), each with water round it, and the small pieces that broke off them.
MASSES = ((25.0, 16.1, 0.17, 9.19, 3.28, 1.86), (6.1, 16.4, 0.22, 8.92, 3.28, 1.54), (42.3, 35.5, 0.45, 8.79, 3.19, 1.31), (11.0, 2.0, 0.05, 8.87, 3.27, 1.87), (17.3, 41.6, 0.21, 9.11, 3.54, 1.26),
          (46.4, 28.7, 0.32, 8.59, 3.22, 1.42), (33.8, 47.9, 0.06, 9.00, 3.48, 1.28), (44.3, 8.2, 0.10, 8.87, 3.19, 1.59), (3.8, 24.4, 0.16, 3.81, 1.69, 0.85), (3.0, 20.8, 0.21, 2.81, 1.33, 1.06),
          (34.7, 39.7, 0.37, 4.46, 1.87, 0.86), (9.3, 34.8, 0.25, 4.24, 1.77, 0.82), (25.9, 27.1, 0.39, 4.50, 1.98, 0.56), (9.7, 7.4, 0.10, 3.89, 1.81, 0.58), (6.5, 42.9, 0.65, 4.41, 1.97, 0.86),
          (28.7, 33.6, 0.60, 4.31, 1.84, 1.01), (10.5, 22.8, 0.02, 3.91, 1.79, 0.72), (18.2, 34.4, 0.03, 4.32, 1.94, 0.90), (11.0, 27.8, 0.36, 4.22, 1.80, 1.04), (15.8, 10.6, -0.05, 4.58, 1.90, 0.74),
          (37.7, 12.7, 0.31, 3.95, 1.69, 0.72), (46.9, 1.6, 0.76, 4.52, 1.91, 1.01), (25.6, 10.9, -0.01, 3.25, 1.51, 0.67), (35.2, 36.0, 1.13, 1.55, 0.83, 0.58), (15.8, 7.3, -0.51, 1.60, 0.84, 0.42),
          (16.2, 46.3, 0.21, 1.37, 0.74, 0.31), (36.2, 29.1, 0.32, 1.95, 0.98, 0.59), (6.0, 11.8, 0.08, 2.02, 0.99, 0.36), (28.5, 20.7, -0.16, 1.01, 0.61, 0.58), (32.4, 13.2, 0.35, 2.02, 1.06, 0.33),
          (44.2, 40.9, 0.51, 1.17, 0.67, 0.32), (15.1, 20.4, -0.27, 1.71, 0.87, 0.43), (20.1, 19.5, 0.37, 1.17, 0.67, 0.51), (9.4, 11.2, 1.02, 2.02, 1.06, 0.30), (8.1, 31.6, -0.26, 1.14, 0.66, 0.41),
          (31.8, 20.7, -0.21, 1.52, 0.82, 0.42), (27.0, 23.6, 0.19, 1.93, 1.00, 0.28), (14.9, 31.8, -0.18, 1.57, 0.81, 0.44), (33.5, 4.4, -0.22, 1.31, 0.71, 0.35), (12.9, 13.6, 0.20, 1.20, 0.69, 0.38),
          (41.7, 23.1, -0.35, 1.36, 0.74, 0.57), (32.1, 42.2, 0.31, 2.09, 0.98, 0.39), (29.2, 42.5, 0.71, 1.00, 0.60, 0.51), (44.5, 12.4, -0.16, 1.29, 0.73, 0.39), (21.5, 37.1, -0.43, 1.81, 0.92, 0.50),
          (38.6, 43.1, -0.02, 1.91, 0.98, 0.38), (23.0, 47.4, 0.37, 1.64, 0.83, 0.41), (23.7, 22.9, -1.01, 0.82, 0.46, 0.14), (47.1, 20.2, -1.41, 0.79, 0.42, 0.19), (47.2, 24.6, -0.01, 0.80, 0.49, 0.17),
          (12.7, 25.5, -1.45, 0.86, 0.45, 0.23), (6.3, 28.1, -0.48, 0.68, 0.37, 0.23), (16.0, 18.7, 1.12, 0.66, 0.37, 0.28), (5.3, 26.9, 1.00, 0.67, 0.38, 0.17), (11.6, 14.1, 1.38, 0.35, 0.23, 0.28),
          (33.6, 34.3, -0.34, 0.67, 0.40, 0.19), (6.1, 9.3, 0.81, 0.90, 0.48, 0.19), (30.4, 11.1, 0.74, 0.74, 0.43, 0.26), (35.0, 26.6, 1.48, 0.89, 0.48, 0.14), (14.3, 6.4, -0.34, 0.82, 0.43, 0.23),
          (39.4, 29.9, 1.48, 0.65, 0.40, 0.22), (23.0, 19.9, -0.72, 0.83, 0.43, 0.13), (2.8, 5.2, -0.07, 0.71, 0.40, 0.29), (29.6, 12.6, -0.67, 0.71, 0.43, 0.19), (23.7, 0.8, -0.75, 0.39, 0.24, 0.13),
          (4.7, 35.1, 1.18, 0.48, 0.29, 0.19), (44.0, 22.9, 0.19, 0.72, 0.42, 0.29), (29.1, 30.1, -0.53, 0.45, 0.29, 0.20), (16.1, 28.6, 0.96, 0.69, 0.37, 0.28), (13.8, 26.5, -0.50, 0.51, 0.32, 0.23),
          (27.5, 8.2, 0.59, 0.89, 0.53, 0.20), (23.9, 20.6, -0.95, 0.77, 0.42, 0.31), (36.3, 4.8, 0.47, 0.70, 0.43, 0.31), (24.2, 31.5, -0.40, 0.79, 0.45, 0.31), (11.2, 45.8, -1.04, 0.82, 0.47, 0.32),
          (14.1, 24.9, 1.06, 0.52, 0.30, 0.23), (46.8, 33.1, -1.01, 0.59, 0.36, 0.25), (35.1, 16.8, -0.28, 0.84, 0.47, 0.24), (29.1, 3.7, -1.15, 0.82, 0.48, 0.21), (45.0, 45.3, 1.47, 0.71, 0.42, 0.30),
          (26.9, 44.0, 0.85, 0.44, 0.27, 0.19), (12.0, 32.6, -0.66, 0.88, 0.45, 0.29), (15.1, 16.3, -1.07, 0.66, 0.36, 0.14), (25.7, 8.9, 0.49, 0.34, 0.23, 0.27), (39.5, 39.0, -0.66, 0.80, 0.45, 0.13),
          (5.2, 45.9, 0.92, 0.78, 0.46, 0.24), (18.2, 18.2, 0.81, 0.61, 0.34, 0.23), (7.4, 30.0, 0.73, 0.90, 0.46, 0.14), (16.0, 21.9, -0.26, 0.77, 0.44, 0.28), (33.4, 32.7, -0.10, 0.58, 0.36, 0.31),
          (35.8, 27.3, -1.31, 0.29, 0.20, 0.28), (24.9, 29.4, -0.20, 0.61, 0.35, 0.21), (26.9, 21.4, 0.51, 0.74, 0.42, 0.28), (41.8, 11.9, 0.13, 0.72, 0.44, 0.24), (47.3, 18.4, -1.01, 0.46, 0.29, 0.19))

#: A patch of a mass: so many squares along each side; and how many patches round and from the middle to the rim at each fineness, and
#: how long half a mass is on screen (pixels) where each ends.
PATCH = 10
LEVELS = ((5, 1), (10, 2), (20, 4), (36, 7), (60, 12))
LEVEL_ENDS = (24.0, 90.0, 300.0, 900.0)
GROUPS = 9 * len(MASSES)

MASS_GLSL = f"""
const int MASSES = {len(MASSES)};
const vec4 MASS_LIES[MASSES] = vec4[]({", ".join("vec4(%.3f, %.3f, %.4f, %.4f)" % (m[0], m[1], math.cos(m[2]), math.sin(m[2])) for m in MASSES)});
const vec3 MASS_WIDE[MASSES] = vec3[]({", ".join("vec3(%.3f, %.3f, %.3f)" % m[3:6] for m in MASSES)});
const float MASS_SPAN = {SHEET_SPAN:.1f};
""" + """
vec2 toWorld(vec2 v) { return v.x * vec2(SHEET_ALONG.x, -SHEET_ALONG.y) + v.y * vec2(SHEET_ALONG.y, SHEET_ALONG.x); }
vec2 massOwn(int mass) { return vec2(float(mass) * 17.3, float(mass) * 7.9); }
// Cups the water has worn, each a bowl to its own size round its own middle; where two meet they leave a sharp ridge. How deep the
// ice hangs under it (0 in the middle of a cup, the most on a ridge) and how that rises, in cups.
struct Cups { float hangs; vec2 rise, next; float over; vec2 lean; };     // the rise beyond the nearest ridge; how much deeper that cup lies here
Cups cupsAt(vec2 p, uint seed) {
    ivec2 home = ivec2(floor(p));
    Cups own = Cups(9.0, vec2(0.0), vec2(0.0), 9.0, vec2(0.0));
    float second = 9.0;
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 c = home + ivec2(i, j);
        float a = skyLattice2(c, seed), b = skyLattice2(c, seed + 1u), wide = mix(0.30, 1.35, fract(a * 7.31 + b * 3.17));
        vec2 off = p - vec2(c) - 0.5 - 0.40 * (vec2(a, b) * 2.0 - 1.0);
        float d = dot(off, off) / wide;
        if (d < own.hangs) { second = own.hangs; own.next = own.rise; own.hangs = d; own.rise = 2.0 * off / wide; own.lean = fract(vec2(a, b) * 13.7) - 0.5; }
        else if (d < second) { second = d; own.next = 2.0 * off / wide; }
    }
    own.over = second - own.hangs;
    own.hangs = min(own.hangs, 1.1);
    return own;
}
// The cups of a mass, by the place on its underside: only here and there is it worn into them, between it is smooth; how wide they
// are, and how drawn out along it, is each floe's own.
const float CUP = 0.95, CUP_HANGS = 0.30;
float cupOf(int mass) { return CUP * mix(0.50, 1.0, smoothstep(0.6, 3.6, MASS_WIDE[mass].y)) * mix(0.75, 1.35, fract(float(mass) * 0.618)); }
vec2 cupDrawn(int mass) { return vec2(mix(0.45, 1.0, fract(float(mass) * 0.367)), 1.0); }
vec2 cupPlace(int mass, vec2 q) { q += massOwn(mass); return (q + 1.1 * (vec2(skyNoise2(q * 0.45, 931u), skyNoise2(q * 0.45, 932u)) - 0.5)) * cupDrawn(mass) / cupOf(mass); }
float wornAt(int mass, vec2 q) { q += massOwn(mass); return 0.25 + 0.75 * smoothstep(0.36, 0.58, 0.7 * skyNoise2(q * 0.40, 933u) + 0.3 * skyNoise2(q * 0.8, 934u)); }
// How far the rim lies from the middle, that way round: a broken piece of a few sides, its corners worn round.
float rimAt(int mass, vec2 way, out float round_) {
    vec3 wide = MASS_WIDE[mass];
    float own = min(wide.y / 1.8, 1.0), sum = 0.0;
    int sides = 5 + mass % 4;
    for (int k = 0; k < sides; ++k) {
        float turn = 6.2831853 * (float(k) + 0.75 * skyLattice2(ivec2(mass, k), 601u)) / float(sides);
        vec2 out_ = vec2(cos(turn), sin(turn));
        float x = max(dot(way, out_), 0.0) / (length(wide.xy * out_) * mix(0.80, 1.08, skyLattice2(ivec2(mass, k), 603u)));
        x *= x; x *= x; sum += x * x * x;                                       // to the twelfth
    }
    float r = pow(max(sum, 1e-20), -1.0 / 12.0);
    vec2 q = r * way + massOwn(mass);
    r *= 1.0 + 0.34 * (skyNoise2(q * 0.30 / own, 901u) - 0.5) + 0.26 * (skyNoise2(q * 0.85 / own, 902u) - 0.5);
    q = r * way + massOwn(mass);
    round_ = clamp(0.98 * r, 0.35 * wide.y, 1.35 * wide.x);
    // Where the rim of a long floe runs nearly away from its middle a bite would fold it back on itself: there it takes little.
    vec2 e = q - massOwn(mass);
    e = normalize(e / (wide.xy * wide.xy));
    float square = dot(e, way) * dot(e, way);
    // Bites the water has taken out of it, whose corners stand out: large ones here and there, small ones in some stretches.
    r -= own * smoothstep(0.45, 0.75, skyNoise2(q * 0.35 / own, 905u)) * 0.62 * square * smoothstep(0.62, 0.02, cupsAt(q * 0.9 / own, 906u).hangs);
    r += own * smoothstep(0.35, 0.70, skyNoise2(q * 0.55 / own, 907u)) * 0.24 * square * (smoothstep(0.0, 0.75, cupsAt(q * 2.6 / own, 909u).hangs) * 0.6 - 0.35);
    return clamp(r, 0.35 * wide.y, 1.35 * wide.x);
}
// How deep it hangs at a place (its own units along and across; ``in_``: how far inside the rim): a lens, thin at its
// edge, with keels and hollows of every size, no two floes alike; the cups are not in it.
float bellyAt(int mass, vec2 p, float in_) {
    vec3 wide = MASS_WIDE[mass];
    vec2 q = p + massOwn(mass);
    float slope = 1.0 + 0.35 * ((mass % 3) == 0 ? -1.0 : 1.0) * p.x / wide.x, own = min(wide.y / 1.8, 1.0);
    float swells = 0.75 * (skyNoise2(q * vec2(0.26, 0.40) / own, 911u) - 0.5) + 0.42 * (skyNoise2(q * vec2(0.7, 1.0) / own, 913u) - 0.5) + 0.16 * (skyNoise2(q * 2.1 / own, 915u) - 0.5);
    return max(wide.z * slope * (0.16 + 0.92 * pow(max(1.0 - dot(p / wide.xy, p / wide.xy) * 0.85, 0.0), 0.7) * (1.0 - 0.75 * exp(-in_ / (0.10 + 0.10 * own))) * (0.85 + 1.2 * swells)), 0.07 * wide.z + 0.035);
}
float sideAt(int mass, vec2 way, float rim) { return min(0.03 + MASS_WIDE[mass].z * mix(0.05, 0.14, skyNoise2(rim * way * 0.6 + massOwn(mass), 921u)), 0.3 * rim); }
// A place of its underside: ``round_`` it (radians), ``out_`` from the middle (0) to the rim (1). (Along, down, across.) ``skin``: the
// same place on its skin laid flat, by which the cups lie on it; ``inside``: how far from the rim.
const float LEVEL_PART = 0.80;                  // so much of the way out is underside, the rest its round side
// What a way round has for all places along it: the dear part, so a patch finds it once a line from the middle to the rim.
struct Rim { float low, high, side; };
vec2 wayOf(float round_) { return vec2(cos(round_), sin(round_)); }
Rim rimOf(int mass, vec2 way) {
    Rim r;
    r.high = rimAt(mass, way, r.low);
    r.side = sideAt(mass, way, r.low);
    return r;
}
vec3 massAt(int mass, vec2 way, Rim at, float out_, out vec2 skin, out float inside) {
    float low = at.low, high = at.high, turn = 1.5707963 * clamp((out_ - LEVEL_PART) / (1.0 - LEVEL_PART), 0.0, 1.0), rim = mix(min(low, high + 0.10), high, sin(turn) * sin(turn)), side = at.side;
    float r = out_ < LEVEL_PART ? (rim - side) * out_ / LEVEL_PART : rim - side * (1.0 - sin(turn)), deep = bellyAt(mass, min(r, low) * way, max(low - r, 0.0));
    skin = way * (out_ < LEVEL_PART ? r : rim - side + turn * 0.5 * (side + deep));
    r += 0.8 * side * sin(2.0 * turn) * (skyNoise2(skin * 2.3 + massOwn(mass), 923u) - 0.5);
    inside = rim - r;
    return vec3(r * way.x, -deep * cos(turn), r * way.y);
}
// How deep the masses hang at a place of the square.
float massesHang(vec2 at) {
    float deep = 0.0;
    for (int m = 0; m < MASSES; ++m) {
        vec2 off = at - MASS_LIES[m].xy;
        off -= MASS_SPAN * round(off / MASS_SPAN);
        float r = length(off);
        if (r > 1.45 * MASS_WIDE[m].x + 0.6) continue;
        vec2 p = vec2(dot(off, MASS_LIES[m].zw), dot(off, vec2(-MASS_LIES[m].w, MASS_LIES[m].z))), way = p / max(r, 1e-3);
        float low, rim = rimAt(m, way, low), side = sideAt(m, way, rim), in_ = rim - r;
        if (in_ <= 0.0) continue;
        float t = 1.0 - min(in_ / side, 1.0);
        deep = max(deep, bellyAt(m, p, in_) * sqrt(1.0 - t * t));
    }
    return deep;
}
"""

#: The sheet's map (``extruded_bubble_ice_sheet``), made from the floes that hang there: whether a place lies under one (above 0),
#: how thick the ice is.
SHEET_COMPUTE = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform writeonly image2D uSheetOut;
layout(std140, binding = 0) uniform SheetWork {{ uvec4 u_srpss_compute; }};
const int BAND = {SHEET_SIDE // SHEET_PARTS}, PARTS = {SHEET_PARTS};
const float SPAN = {SHEET_SPAN:.1f}, DEEP = {SHEET_DEEP:.2f};
const vec2 SHEET_ALONG = vec2({SHEET_ALONG[0]}, {SHEET_ALONG[1]});       // the world's x, in the map
""" + SCENE3D_SKY_GLSL + MASS_GLSL + """
void place(ivec2 texel) {
    float thick = max(massesHang((vec2(texel) + 0.5) / vec2(imageSize(uSheetOut)) * SPAN), 0.06);
    imageStore(uSheetOut, texel, vec4(2.5 * min(thick, 0.6) - 0.5, min(thick, DEEP), 0.0, 0.0));
}
void main() {
    int from = u_srpss_compute.z != 0u ? 0 : int(u_srpss_compute.y);
    ivec2 due = clamp(ivec2(from, int(u_srpss_compute.x)), 0, PARTS);
    for (int part = due.x; part < due.y; ++part) place(ivec2(gl_GlobalInvocationID.xy) + ivec2(0, part * BAND));
}
"""

# The block its stages read.
_BLOCK = """
layout(std140, binding = 14) uniform EbIcePlates {
    mat4 specks_u_projection;
    mat3 specks_u_world_to_view;
    vec3 specks_u_eye;
    float specks_u_pixel;
    vec3 backdrop_u_world_center;
    vec4 backdrop_u_light_place;
    vec3 backdrop_u_sun_below;
    vec3 backdrop_u_deep;
    vec3 backdrop_u_water;
    vec3 backdrop_u_sky_tint;
    vec3 backdrop_u_shaft_colour;
    vec3 backdrop_u_absorb;
    float backdrop_u_shaft_white;
    float backdrop_u_glow;
    float backdrop_u_light_strength;
    float backdrop_u_surface_y;
    float backdrop_u_surface_gain;
    float backdrop_u_surface_sky;
    vec2 backdrop_u_surface_travel;
    float backdrop_u_rays;
    float backdrop_u_ray_cut;
    vec2 backdrop_u_frame_size;
    vec2 backdrop_u_shaft_content_px;
    vec4 ice_now;
    vec4 ice_drift;
    vec4 ice_sheet;
    vec4 ice_sheet_way;
    vec2 u_target_px;
    vec4 u_scene_item;
};
#define uEye specks_u_eye
#define uWorldCenter backdrop_u_world_center
#define uLightPlace backdrop_u_light_place
#define uSunBelow backdrop_u_sun_below
#define uDeep backdrop_u_deep
#define uWater backdrop_u_water
#define uSkyTint backdrop_u_sky_tint
#define uAbsorb backdrop_u_absorb
#define uShaftColour backdrop_u_shaft_colour
#define uShaftWhite backdrop_u_shaft_white
#define uGlow backdrop_u_glow
#define uLightStrength backdrop_u_light_strength
#define uSurfaceY backdrop_u_surface_y
#define uSurfaceGain backdrop_u_surface_gain
#define uSurfaceSky backdrop_u_surface_sky
#define uSurfaceTravel backdrop_u_surface_travel
"""
_SHEET_ONLY_PLACE = _SHEET_PLACE_GLSL[_SHEET_PLACE_GLSL.index("const float SHEET_SPAN"):_SHEET_PLACE_GLSL.index("vec4 sheetAt(")]

_STAGE = "#version 460 core\n#extension GL_EXT_mesh_shader : require\n" + _BLOCK + SCENE3D_SKY_GLSL + STEADY_ROUNDS_GLSL + SRPSS_TARGET_CLIP_VERTEX_GLSL + _SHEET_ONLY_PLACE + MASS_GLSL + f"""
const ivec2 LEVEL[{len(LEVELS)}] = ivec2[]({", ".join("ivec2(%d, %d)" % level for level in LEVELS)});
const float LEVEL_END[{len(LEVEL_ENDS)}] = float[]({", ".join(map(str, LEVEL_ENDS))});
const int PATCH = {PATCH};
""" + """
struct IceMass { vec2 at; int mass; int level; float whole; };
taskPayloadSharedEXT IceMass told;
// Whether a ball (in view) lies wholly beyond one side of the frame (four), or behind the eye.
bool beyond(int side, vec3 v, float radius) {
    if (side == 4) return -v.z <= -radius;
    int r = side >> 1;
    float s = (side & 1) == 0 ? 1.0 : -1.0;
    vec4 plane = vec4(specks_u_projection[0][3] + s * specks_u_projection[0][r], specks_u_projection[1][3] + s * specks_u_projection[1][r],
                      specks_u_projection[2][3] + s * specks_u_projection[2][r], specks_u_projection[3][3] + s * specks_u_projection[3][r]);
    return dot(plane, vec4(v, 1.0)) < -radius * length(plane.xyz);
}
"""

#: A workgroup a mass and a repeat of the square.
MASSES_TASK = _STAGE + """
layout(local_size_x = 1) in;
bool seen(vec3 v, float radius) {
    for (int side = 0; side < 5; ++side) if (beyond(side, v, radius)) return false;
    return true;
}
void main() {
    int index = int(gl_WorkGroupID.x), mass = index % MASSES, around = index / MASSES;
    vec2 off = MASS_LIES[mass].xy - sheetPlace(uEye.xz) * MASS_SPAN;
    off += MASS_SPAN * (vec2(around % 3 - 1, around / 3 - 1) - round(off / MASS_SPAN));
    vec3 wide = MASS_WIDE[mass];
    vec2 place = uEye.xz + toWorld(off);
    vec3 view = specks_u_world_to_view * (vec3(place.x, uSurfaceY - 0.5 * wide.z, place.y) - uEye);
    float reach = 1.45 * wide.x + 0.8, far = length(view), pixels = wide.x / (max(far - 0.8 * wide.x, 1.0) * specks_u_pixel);
    int level = 0;
    while (level < LEVEL_END.length() && pixels >= LEVEL_END[level]) ++level;
    // The less ice the setting leaves (and while the ice comes or goes), the smaller a floe, one after the other; at last there is none.
    float left = iceCover();
    told.whole = smoothstep(0.0, 1.0, 1.7 * left - 0.7 * fract(float(mass) * 0.618034 + 0.31));
    told.at = place; told.mass = mass; told.level = level;
    EmitMeshTasksEXT(told.whole > 0.02 && far < 90.0 && seen(view, reach) ? uint(LEVEL[level].x * LEVEL[level].y) : 0u, 1, 1);
}
"""

MASSES_MESH = _STAGE + f"""
layout(local_size_x = 32) in;
layout(triangles, max_vertices = {(PATCH + 1) ** 2}, max_primitives = {2 * PATCH ** 2}) out;
""" + """
layout(location = 0) out vec3 vWorld[];
layout(location = 1) out vec3 vNormal[];
layout(location = 2) out vec3 vOwn[];               // its place on the skin laid flat, how far inside the rim
layout(location = 3) flat out int vMass[];
vec3 turned(vec3 v) { vec4 lies = MASS_LIES[told.mass]; v.xz = toWorld(v.x * lies.zw + v.z * vec2(-lies.w, lies.z)); return v; }
// Where a place of the mass stands in the world.
vec3 stands(vec3 local, float out_) {
    local *= told.whole;
    // It floats: no piece lies level, and each rocks slowly in the water, the small ones the most.
    float light = 1.0 / (1.0 + 1.6 * MASS_WIDE[told.mass].x), own = fract(float(told.mass) * 0.754);
    vec2 lean = light * (0.55 * (vec2(fract(float(told.mass) * 0.569), fract(float(told.mass) * 0.292)) * 2.0 - 1.0)
                         + 0.10 * vec2(sin(clockAngle(ice_drift.xy, 0.55 + 0.4 * own) + 40.0 * own), sin(clockAngle(ice_drift.xy, 0.47 + 0.3 * own) + 70.0 * own)));
    local.y += dot(lean, local.xz) + 0.06 * light * sin(clockAngle(ice_drift.xy, 0.62 + 0.3 * own) + 23.0 * own);
    local.y = min(local.y, -0.02 * smoothstep(1.0, 0.9, out_));
    vec3 world = turned(local);
    world.xz += told.at;
    // Far off the ceiling grows calm: no body stands out of it against the water behind.
    world.y = uSurfaceY + local.y * mix(1.0, 0.04, smoothstep(24.0, 54.0, distance(world.xz, uEye.xz)));
    return world;
}
// The lines from the middle to the rim that the patch's corners lie on, and one beside each on either side, that say which way it faces.
const int SIDE = PATCH + 1;
shared Rim sRims[3 * SIDE];                         // (not the way itself: handed over it moves a corner by its last bit)
shared uint sBeyond;                                // the sides of the frame that every corner lies beyond
const float CUPS_MOVE = 0.6;                        // the most the cups move a corner (CUP_HANGS of the widest, leaning), and more
float lineAt(ivec2 patch_, ivec2 form, int line) { return 6.2831853 * ((float(patch_.x) + float(line) / float(PATCH)) / float(form.x)); }
void main() {
    ivec2 form = LEVEL[told.level], patch_ = ivec2(int(gl_WorkGroupID.x) % form.x, int(gl_WorkGroupID.x) / form.x);
    int me = int(gl_LocalInvocationIndex);
    float e = 0.6 / float(PATCH * form.y), f = 3.14 / float(PATCH * form.x);
    if (me == 0) sBeyond = 31u;
    for (int k = me; k < 3 * SIDE; k += 32) {
        float round_ = lineAt(patch_, form, k % SIDE);
        sRims[k] = rimOf(told.mass, wayOf(k < SIDE ? round_ : k < 2 * SIDE ? round_ + f : round_ - f));
    }
    barrier();
    uint beyond_ = 31u;
    for (int v = me; v < SIDE * SIDE; v += 32) {
        float out_ = clamp((float(patch_.y) + float(v / SIDE) / float(PATCH)) / float(form.y), 0.0, 1.0), inside;
        vec2 skin;
        vec3 view = specks_u_world_to_view * (stands(massAt(told.mass, wayOf(lineAt(patch_, form, v % SIDE)), sRims[v % SIDE], out_, skin, inside), out_) - uEye);
        for (int side = 0; side < 5; ++side) if (!beyond(side, view, CUPS_MOVE)) beyond_ &= ~(1u << side);
    }
    atomicAnd(sBeyond, beyond_);
    barrier();
    // A patch that stands wholly beside the frame ends here, before its cups and its light.
    if (sBeyond != 0u) { SetMeshOutputsEXT(0u, 0u); return; }
    SetMeshOutputsEXT(uint(SIDE * SIDE), uint(2 * PATCH * PATCH));
    for (int v = me; v < SIDE * SIDE; v += 32) {
        float out_ = clamp((float(patch_.y) + float(v / SIDE) / float(PATCH)) / float(form.y), 0.0, 1.0), b = min(max(out_, 0.03), 1.0 - e), inside, none;
        vec2 skin, no;
        int line = v % SIDE;
        float round_ = lineAt(patch_, form, line);
        vec2 way = wayOf(round_);
        vec3 local = massAt(told.mass, way, sRims[line], out_, skin, inside);
        // Which way it faces, from the places beside it; the cups lie on that, and what they add to it is the pixel's.
        vec3 along = massAt(told.mass, wayOf(round_ + f), sRims[SIDE + line], b, no, none) - massAt(told.mass, wayOf(round_ - f), sRims[2 * SIDE + line], b, no, none), across = massAt(told.mass, way, sRims[line], b + e, no, none) - massAt(told.mass, way, sRims[line], b - e, no, none);
        vec3 n = cross(across, along);
        n = dot(n, n) > 1e-14 ? normalize(n) : vec3(0.0, -1.0, 0.0);
        float cup = cupOf(told.mass);
        local += n * CUP_HANGS * cup * (cupsAt(cupPlace(told.mass, skin), 941u).hangs - 0.30) * wornAt(told.mass, skin) * smoothstep(1.0, 0.93, out_) * min(1.0, 2.0 * MASS_WIDE[told.mass].z);
        vec3 world = stands(local, out_);
        gl_MeshVerticesEXT[v].gl_Position = srpssTargetClip(specks_u_projection * vec4(specks_u_world_to_view * (world - uEye), 1.0), u_scene_item.zw, u_target_px);
        vWorld[v] = world; vNormal[v] = turned(n); vOwn[v] = vec3(skin, inside * told.whole); vMass[v] = told.mass;
    }
    for (int t = me; t < PATCH * PATCH; t += 32) {
        uint a = uint(t / PATCH * SIDE + t % PATCH), up = a + uint(SIDE);
        gl_PrimitiveTriangleIndicesEXT[2 * t] = uvec3(a, a + 1u, up);
        gl_PrimitiveTriangleIndicesEXT[2 * t + 1] = uvec3(a + 1u, up + 1u, up);
    }
}
"""

MASSES_VERTEX = "#version 460 core\n" + _BLOCK + """
layout(location = 0) out vec3 vWorld;
layout(location = 1) out vec3 vNormal;
layout(location = 2) out vec3 vOwn;
layout(location = 3) flat out int vMass;
void main() { vWorld = uEye; vNormal = vec3(0.0); vOwn = vec3(0.0); vMass = 0; gl_Position = vec4(2.0, 2.0, 2.0, 1.0); }
"""

MASSES_FRAGMENT = "#version 460 core\nlayout(early_fragment_tests) in;\nlayout(location = 0) out vec4 FragColor;\nlayout(location = 1) out vec4 Emission;\n" + _BLOCK + """
layout(binding = 4) uniform sampler2D uShafts;
layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vNormal;
layout(location = 2) in vec3 vOwn;
layout(location = 3) flat in int vMass;
""" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + _SHEET_PLACE_GLSL + ICE_BODY_GLSL + _SHEET_SEEN_GLSL + MASS_GLSL + """
const vec3 TAKES = vec3(1.15, 0.36, 0.15);                    // what a unit of this ice takes out of the light
const float BENDS = 1.22;                                     // how much more slowly light goes in it than in the water
// A ridge's cups, their rise at a pixel: sharp, but as wide as the water leaves it (and as the pixel needs).
vec2 riseAt(Cups c, float cup, float worn, out float ridge) {
    float off = c.over / max(length(c.rise - c.next), 0.05) * cup;                  // how far off the ridge is (units)
    ridge = exp(-off / worn);
    return mix(0.7 * c.rise + 1.3 * c.lean, 0.5 * (c.rise + c.next), 0.5 * ridge);
}
// How the top of the ice leans at a place: soft swells, that go with it.
vec2 swell(vec2 at, float each, uint seed) { return 2.4 * vec2(iceNoise(at, each, seed) - 0.5, iceNoise(at + 31.7, each, seed + 1u) - 0.5); }
void main() {
    vec3 to_ = vWorld - uEye, ray = normalize(to_), n = vNormal / max(length(vNormal), 1e-4);
    float far = length(to_), foot = far * specks_u_pixel, under = max(uSurfaceY - vWorld.y, 0.0), inside = max(vOwn.z, 0.0), cup = cupOf(vMass);
    foot /= clamp(abs(dot(n, ray)), 0.25, 1.0);
    vec2 q = vOwn.xy + massOwn(vMass);
    // Where it is worn into cups they lie on it, and finer ones in them, as the pixel can hold them; else it is smooth.
    float ridge, fine, uneven = skyNoise2(q * 1.3, 936u), worn = 0.010 + 0.085 * uneven * uneven * uneven + 0.45 * foot, small = 0.30 * cup, cups = wornAt(vMass, vOwn.xy), shows = max(smoothstep(0.38, 0.58, skyNoise2(q * 0.55, 935u)), smoothstep(0.35, 0.8, length(n.xz)));
    Cups large = cupsAt(cupPlace(vMass, vOwn.xy), 941u), little = cupsAt(cupPlace(vMass, vOwn.xy) / 0.30 + 5.0, 945u);
    vec2 rise = riseAt(large, cup, worn, ridge) * cupDrawn(vMass), finer = riseAt(little, small, worn, fine) * cupDrawn(vMass);
    float holds = cups * (1.0 - smoothstep(0.25, 0.9, foot / cup)), holdsFine = shows * (1.0 - smoothstep(0.25, 0.9, foot / small));
    vec2 g = CUP_HANGS * (holds * rise + 0.60 * holdsFine * finer);
    vec2 slope = toWorld(g.x * MASS_LIES[vMass].zw + g.y * vec2(-MASS_LIES[vMass].w, MASS_LIES[vMass].z));
    float level_ = length(n.xz);
    vec2 e = level_ > 1e-3 ? n.xz / level_ : vec2(1.0, 0.0);                       // outward: round the rim it turns up the wall
    vec3 wet = normalize(n - dot(slope, e) * vec3(-n.y * e.x, level_, -n.y * e.y) - (slope.y * e.x - slope.x * e.y) * vec3(-e.y, 0.0, e.x));
    float faces = dot(wet, ray);
    if (faces > -0.03) wet = normalize(wet - (faces + 0.03) * ray);
    vec3 to = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - uEye) : uSunBelow, lobe = sunward(ray, to);
    vec2 on = uLightPlace.w > 0.0 ? normalize(uLightPlace.xz - vWorld.xz + 1e-4) : normalize(uSunBelow.xz + 1e-4);
    vec3 bent = refract(ray, wet, 1.0 / BENDS), light, pale = mix(uSkyTint, vec3(1.0), 0.75), hot = pale * vec3(0.80, 1.0, 1.04);
    float level = length(bent.xz), toTop = under / max(bent.y, 0.05), toSide = (inside + 0.2 * MASS_WIDE[vMass].y) / max(level, 0.05), through = min(toTop, toSide), keeps = smoothstep(0.04, -0.20, faces);
    vec3 out_ = vWorld + bent * through;
    // Each floe is of its own ice: some clear as glass, some white with fine air; and in each there are places of the other kind.
    float kind = fract(float(vMass) * 0.618034 + 0.2), air = 0.6 * iceNoise(vWorld.xz + 0.6 * bent.xz * min(through, 1.0), 0.7, 961u) + 0.4 * iceNoise(vWorld.xz + 0.3 * bent.xz * min(through, 1.0), 2.1, 963u);
    float milk = smoothstep(0.66, 0.20, kind + 1.1 * (0.5 - air));
    // Clear: the eye goes through to its top, and there out into the day or is turned back into the deep. The light that has come in
    // through the uneven top lies in it in threads that cross in bright knots.
    float blur = 0.6 * length(fwidth(out_.xz)) + 0.25 * foot;
    vec2 broad = 0.42 * (1.0 - smoothstep(0.35, 1.1, blur)) * swell(out_.xz, 0.75, 951u) + 0.22 * (1.0 - smoothstep(0.15, 0.5, blur)) * swell(out_.xz, 1.9, 953u);
    vec3 up = normalize(vec3(-broad.x, 1.0, -broad.y)), sunAt = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x - out_.x, uLightPlace.y - uSurfaceY, uLightPlace.z - out_.z)) : uSunBelow;
    float c = clamp(dot(bent, up), 0.0, 1.0), k = 1.0 - 1.60 * (1.0 - c * c), opens = smoothstep(-0.35, 0.60, k);
    vec3 above = normalize(1.27 * (bent - c * up) + up * sqrt(max(k, 0.02)));
    float aim = max(dot(above, sunAt), 0.0), off = uLightPlace.w > 0.0 ? distance(out_.xz, uLightPlace.xz) : 12.0, here = uLightPlace.w > 0.0 ? distance(vWorld.xz, uLightPlace.xz) : 12.0;
    float day = 0.62 + 1.3 * exp(-off / 10.0) + 3.2 * exp(-off * off / 12.0) + (1.0 + 4.0 * exp(-off * off / 60.0)) * pow(aim, 6.0) + 10.0 * pow(aim, 50.0), sun = 0.80 + 1.2 * exp(-here / 12.0) + 1.6 * exp(-here * here / 40.0), lies_in = 0.74 + 0.60 * exp(-here / 12.0);
    vec3 body = exp(-TAKES * min(through, 2.6));
    float toOpen = under * inside / max(under + inside, 0.01), turned_ = max(clamp(0.5 + 0.8 * dot(wet.xz, on) / max(length(vec2(wet.y, 0.35)), 0.1), 0.0, 1.25), 0.85 * lobe.x);
    float bodied = smoothstep(0.02, 0.45, toOpen), facet = mix(0.40, 1.45, smoothstep(0.15, 0.95, turned_));
    vec3 beyond = 1.15 * basinMedium(bent, 0.0) / uSurfaceGain * body;
    vec3 clear = mix(pale * vec3(0.55, 0.92, 1.0) * day * opens * mix(0.4, 1.0, keeps) * body * mix(vec3(0.16, 0.34, 0.42), vec3(0.95), bodied) * facet, beyond, 0.85 * smoothstep(0.8, 1.5, toTop / max(toSide, 0.01))) + mix(uSkyTint, vec3(1.0), 0.3) * vec3(0.004, 0.034, 0.066);
    clear += pale * lies_in * 0.58 * (1.0 - exp(-2.2 * toOpen)) * exp(-TAKES * (0.75 + 1.0 * toOpen)) * mix(0.25, 1.35, turned_ * turned_);
    vec2 turned2 = vec2(dot(bent.xz, vec2(SHEET_ALONG.x, -SHEET_ALONG.y)), dot(bent.xz, vec2(SHEET_ALONG.y, SHEET_ALONG.x))), lies = q + min(0.7 * through, 1.4) * vec2(dot(turned2, MASS_LIES[vMass].zw), dot(turned2, vec2(-MASS_LIES[vMass].w, MASS_LIES[vMass].z))), sway_ = vec2(iceNoise(lies, 0.8, 971u), iceNoise(lies, 0.8, 972u)) - 0.5;
    float thin = 0.008 + 0.050 * uneven * uneven + 0.9 * blur, a = abs(iceNoise(lies + 0.9 * sway_, 1.7, 973u) - 0.5), b = abs(iceNoise(lies - 0.7 * sway_, 2.9, 975u) - 0.5), where = smoothstep(0.40, 0.66, iceNoise(lies, 0.45, 977u));
    float threads = (exp(-a / thin) + 0.8 * exp(-b / thin)) * 0.5 + 2.6 * exp(-(a + b) / thin);
    clear += hot * sun * mix(vec3(1.0), body, 0.6) * threads * where * 1.30 * min(1.0, 0.024 / thin + 0.12) * mix(0.25, 1.0, bodied);
    // White: the light wanders in it and comes out everywhere, blue where it is far to the open; its skin is pitted.
    vec2 along = vec2(0.50, 1.0) * q + 0.35 * (vec2(iceNoise(vWorld.xz, 1.6, 985u), iceNoise(vWorld.xz, 1.6, 986u)) - 0.5);
    float pits = smoothstep(0.30, 0.56, 0.62 * skyNoise2(along * 2.6, 987u) + 0.38 * skyNoise2(along * 6.5, 989u)), knobs = smoothstep(0.56, 0.74, 0.5 * skyNoise2(along * 3.9, 991u) + 0.5 * skyNoise2(along * 9.0, 993u));
    float grain = 0.75 + 0.5 * iceNoise(vWorld.xz + 0.7 * vWorld.y, 6.0, 979u);
    vec3 white = pale * vec3(0.80, 0.95, 1.05) * mix(lies_in, sun, 0.35) * 1.05 * (1.0 - 0.55 * exp(-6.0 * toOpen)) * exp(-TAKES * (0.30 + 0.80 * toOpen)) * mix(vec3(1.05), mix(vec3(0.34, 0.60, 0.76), vec3(1.0), pits) + 0.75 * knobs, 1.0 - smoothstep(0.06, 0.25, foot)) * mix(0.30, 1.25, turned_ * turned_) * grain;
    light = mix(clear, white, 0.88 * milk);
    // Its wedges give off what they hold: the ridges between cups and the very edge of the floe, a fine white line; and where a small
    // face stands right to the sun it glints.
    float line_ = keeps * (ridge * holds * min(1.0, 0.018 / worn) + 0.55 * fine * holdsFine * min(1.0, 0.012 / worn)) * smoothstep(0.30, 0.75, skyNoise2(q * 1.1, 937u)) * (0.25 + turned_ * turned_);
    float edge = length(vec2(inside, under)), rimmed = exp(-edge / (0.018 + 0.7 * foot)) * min(1.0, 0.024 / (0.018 + 0.7 * foot) + 0.15);
    float glint = max(ridge * holds, fine * holdsFine) * smoothstep(0.52, 0.72, skyNoise2(q * 5.0, 981u)) * smoothstep(0.35, 0.6, skyNoise2(q * 0.8, 983u)) * smoothstep(0.35, 0.9, turned_) * (1.0 - smoothstep(0.02, 0.08, foot));
    light += hot * sun * (2.0 * line_ + 3.4 * rimmed * mix(0.45, 1.3, skyNoise2(q * 0.8, 939u)) + 4.5 * glint);
    light *= 0.86 + 0.16 * ice_now.x + 0.08 * ice_now.y;
    vec2 pixel = fragPixel(u_target_px) - shaftContentOrigin(u_target_px, backdrop_u_frame_size), allocation = vec2(textureSize(uShafts, 0));
    float s = texture(uShafts, shaftSampleUv(pixel / backdrop_u_frame_size, allocation, backdrop_u_shaft_content_px)).r;
    float shafts = backdrop_u_rays * (backdrop_u_ray_cut > 0.0 ? s * smoothstep(backdrop_u_ray_cut * 0.6, backdrop_u_ray_cut * 1.6, s) * 1.2 + s * 0.3 : s * 1.4);
    vec3 medium = mix((0.90 - 0.55 * lobe.y) * basinMedium(ray, 0.0), basinMedium(ray, shafts), mix(0.10, 1.0, smoothstep(0.24, 0.0, ray.y)));
    medium = mix(medium, basinMedium(ray, shafts), 0.45 * smoothstep(12.0, 34.0, far));
    light += 0.22 * medium / uSurfaceGain * (1.0 - 0.75 * lobe.y);
    vec3 colour = waterMedium(light * uSurfaceGain, iceFar(vWorld.xz, far), mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65), medium);
    // Far off it is thin to the eye: the day that lies in the water beside it lies in it too, and at last both go into one ceiling.
    float past = max(uSurfaceY - uEye.y, 0.1) / max(ray.y, 0.015);
    vec3 thin_ = 0.50 * medium + 0.40 * basinMedium(ray, 0.0) * smoothstep(0.02, 0.15, ray.y) + farDay(vWorld.xz, lobe) * (1.0 - smoothstep(24.0, 78.0, past));
    colour = mix(mix(colour + thin_ * smoothstep(12.0, 28.0, far) * (0.52 * facet * grain + 0.34 * pits) * exp(-2.0 * colour.g), thin_, 0.75 * smoothstep(32.0, 52.0, far)), farCeiling(ray, uEye, past, shafts, lobe), 0.92 * smoothstep(24.0, 78.0, past));
    FragColor = vec4(colour, 1.0);
    vec3 glow = max(colour - 1.2, 0.0) * 0.12;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
}
"""

__all__ = ["GROUPS", "MASSES", "MASSES_FRAGMENT", "MASSES_MESH", "MASSES_TASK", "MASSES_VERTEX", "MASS_GLSL", "SHEET_COMPUTE"]
