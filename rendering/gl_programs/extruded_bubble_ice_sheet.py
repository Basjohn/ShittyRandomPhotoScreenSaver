"""Extruded Bubble's ice sheet (N6.8): one broken cover of ice over all of the water, seen from below, and the light through it.

**The map** is a square of the surface, ``SHEET_SPAN`` units a side and the same again beyond it, made once on the GPU, a part a
step (``core.extruded_ice``): how far the next opening is (below 0: in one), how thick the ice is, how cloudy, how much of a great
floe. The cover is closed. A few great floes (``FLOES``), no two of a size, are its thick places and rise out of the thin ice by wide
slopes; open are only narrow leads and a few small holes. It goes slowly with the stream (``SHEET_PACE``) and comes round after a
span; the sun keeps its place, and the ice passes under it.

**The skin** (``SKIN_COMPUTE``) is the wet, worn surface of the ice, a second map that repeats every ``SKIN_SPAN`` units: cups of
two sizes that meet in ridges, how each leans and how near the next ridge is.

**The ice is a body** (``iceLit``): nothing is seen through it. The day goes into it above, by far the most round the sun
(``dayOver``), and spreads: thin ice glows, thick ice is deep and dark, and through its edge on the sun's side light comes in from the
thinner ice there (``iceGlows``). Snow lies on it unevenly, and where it is blown bare it blazes, the nearer the sun the more. In
thin ice its upper side gathers the light into a net. Far off, banks of haze stand before it (``hazeAt``).

**The light** (``SHEET_LIGHT_COMPUTE``) is made from the map when it is whole: how much of the day comes down through each place,
all of it through an opening, less through thick or snowed-over ice, and that spread at three widths, for light goes sideways
in ice as it goes down. The light on a floe's side and the rays under the sheet read this one light, so they agree from every side.

``iced_water`` puts the sheet into a water text. Where a view ray would meet the surface it first crosses the depth the ice hangs
down: marched there, it meets the ice, or in an opening the open water that is drawn without ice.
``iced_shafts`` hangs the rays under it (``iceShafts``): one shaft under each open place of a loose grid that goes with the ice, all
from where the sun stands.

Ice Sheet moves how wide the openings are: from a closed cover to loose floes to open water, and nothing is made anew for it.
"""
from __future__ import annotations

from core.extruded_ice import FROST_STEPS
from rendering.gl_programs.extruded_bubble_ice_body import ICE_BODY_GLSL
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL

SHEET_SIDE, SHEET_SPAN = 2048, 48.0
#: The parts the map is made in, a part a step.
SHEET_PARTS = 32
if SHEET_PARTS > FROST_STEPS or SHEET_SIDE % (8 * SHEET_PARTS):
    raise ValueError("the sheet's map is made in whole rows of workgroups within the ice clock's steps")
SHEET_IMAGE = ("ice_sheet_map", (SHEET_SIDE, SHEET_SIDE), "rgba16f")
SHEET_SAMPLER, SHEET_BINDING = "uSheetMap", 26
#: Members its programs have over the open water's: the clock's numbers (the record's), and (how far a floe's edge is drawn
#: back, how far the deepest ice hangs, how far the rays lean along x and z for each unit down); how far the stream has come (the
#: record's) and how far the sheet goes along x and z for each unit of it.
SHEET_MEMBERS = ("vec4 ice_now;", "vec4 ice_drift;", "vec4 ice_sheet;", "vec4 ice_sheet_way;")
#: How far the thickest floe hangs into the water, and how far inside a floe the innermost place is (units).
SHEET_DEEP, SHEET_INNER = 3.00, 7.0
#: How fast the sheet goes with the stream (a share of its pace): the light keeps its place, and the ice passes under it.
SHEET_PACE = 0.50

#: The floes that carry the ceiling, no two of a size: where the middle of each lies in the square, how long and how broad half of
#: it is (units), which way it lies (radians), how deep it hangs (of ``SHEET_DEEP``).
FLOES = ((7.0, 8.0, 12.6, 5.0, 0.62, 0.92), (26.0, 4.5, 6.2, 4.2, -0.45, 0.66), (41.0, 13.0, 9.0, 4.6, 0.98, 0.84), (20.0, 20.5, 11.8, 4.8, 0.40, 1.00),
         (36.5, 27.5, 5.0, 3.6, -0.75, 0.54), (6.5, 32.5, 8.0, 5.0, 1.25, 0.78), (25.0, 38.0, 7.0, 4.4, 0.10, 0.88), (42.5, 41.0, 9.6, 4.4, 0.55, 0.72),
         (13.0, 44.5, 3.0, 2.2, -0.30, 0.42), (31.0, 15.0, 2.2, 1.7, 0.20, 0.30))
#: How many sides a floe is broken to.
FLOE_SIDES = 7

#: The way the plates run, as the world's x lies in the map: away from the home view to its right, so that seen from below
#: they come down toward the light.
SHEET_ALONG = (0.50, 0.866)

SHEET_COMPUTE = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform writeonly image2D uSheetOut;
layout(std140, binding = 0) uniform SheetWork {{ uvec4 u_srpss_compute; }};
const int BAND = {SHEET_SIDE // SHEET_PARTS}, PARTS = {SHEET_PARTS};
const float SPAN = {SHEET_SPAN:.1f}, DEEP = {SHEET_DEEP:.2f};
const vec2 SHEET_ALONG = vec2({SHEET_ALONG[0]}, {SHEET_ALONG[1]});       // the world's x, in the map
const int FLOES = {len(FLOES)}, SIDES = {FLOE_SIDES};
const vec4 FLOE_LIES[FLOES] = vec4[]({", ".join("vec4(%.2f, %.2f, %.2f, %.2f)" % f[:4] for f in FLOES)});
const vec2 FLOE_HANGS[FLOES] = vec2[]({", ".join("vec2(%.2f, %.3f)" % f[4:] for f in FLOES)});
""" + SCENE3D_SKY_GLSL + """
// All of it goes round with the square: a lattice of ``n`` cells a side.
float chance(ivec2 c, int n, uint seed) { return skyLattice2(((c % n) + n) % n, seed); }
float sway(vec2 uv, int n, uint seed) {
    vec2 p = uv * float(n), cell = floor(p), f = p - cell, u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    ivec2 a = ivec2(cell);
    return mix(mix(chance(a, n, seed), chance(a + ivec2(1, 0), n, seed), u.x), mix(chance(a + ivec2(0, 1), n, seed), chance(a + 1, n, seed), u.x), u.y);
}
vec2 swayed(vec2 uv, int n, uint seed) { return vec2(sway(uv, n, seed), sway(uv, n, seed + 1u)) * 2.0 - 1.0; }
// How far off (units) the line runs along which a noise crosses its middle: a net of long bent lines that never end.
float crossing(vec2 uv, int n, uint seed) {
    const float E = 0.0010;
    float here = sway(uv, n, seed) - 0.5;
    vec2 rise = vec2(sway(uv + vec2(E, 0.0), n, seed), sway(uv + vec2(0.0, E), n, seed)) - 0.5 - here;
    return abs(here) / max(length(rise) / (E * SPAN), 0.02);
}
// The great floes: how thick each makes the ice here (of ``SHEET_DEEP``), and how much of a floe the place is (0 .. 1). Each is a
// piece of a few sides, its corners worn round, that rises out of the thin ice by a wide slope; where two meet they grow together.
vec2 floes(vec2 at, float bent) {
    float thick = 0.0, great = 0.0;
    for (int i = 0; i < FLOES; ++i) {
        vec2 off = at - FLOE_LIES[i].xy;
        off -= SPAN * round(off / SPAN);
        float inside = 0.0;
        for (int k = 0; k < SIDES; ++k) {
            float turn = 6.2831853 * (float(k) + 0.7 * chance(ivec2(i, k), 64, 601u)) / float(SIDES);
            vec2 out_ = vec2(cos(turn), sin(turn));                          // along the floe and across it
            float far = length(FLOE_LIES[i].zw * out_) * mix(0.72, 1.16, chance(ivec2(i, k), 64, 603u)), lies = FLOE_HANGS[i].x;
            vec2 way = vec2(out_.x * cos(lies) - out_.y * sin(lies), out_.x * sin(lies) + out_.y * cos(lies));
            inside += exp(-1.6 * (far - dot(off, way)));
        }
        float share = smoothstep(-1.6, 2.6, -log(max(inside, 1e-30)) / 1.6 + bent), own = share * FLOE_HANGS[i].y;
        thick += own * own * own * own; great = max(great, share);
    }
    return vec2(sqrt(sqrt(thick)), great);
}
// Pits the water has worn, bowls that meet in ridges (0: the middle of one, about 1: a ridge).
float pits(vec2 uv, int n, uint seed) {
    vec2 p = uv * float(n);
    ivec2 home = ivec2(floor(p));
    float best = 9.0;
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 c = home + ivec2(i, j);
        vec2 off = p - vec2(c) - 0.5 - 0.40 * (vec2(chance(c, n, seed), chance(c, n, seed + 1u)) * 2.0 - 1.0);
        best = min(best, dot(off, off) / mix(0.45, 1.10, chance(c, n, seed + 2u)));
    }
    return min(best, 1.2);
}
void place(ivec2 texel) {
    vec2 uv = (vec2(texel) + 0.5) / vec2(imageSize(uSheetOut)), at = uv * SPAN;
    vec2 torn = at + 1.5 * swayed(uv, 7, 629u) + 0.85 * swayed(uv, 17, 631u) + 0.26 * swayed(uv, 41, 633u);
    vec2 floe = floes(torn, 2.4 * (sway(uv, 12, 675u) - 0.5) + 0.7 * (sway(uv, 29, 677u) - 0.5));
    // The ice between them is thin, here a skin and there a good slab, with keels where it was pressed together.
    float slab = 0.55 * sway(uv, 9, 701u) + 0.30 * sway(uv, 21, 703u) + 0.15 * sway(uv, 47, 705u);
    float pressed = 1.0 - abs(2.0 * sway(uv + 0.8 * swayed(uv, 19, 707u) / SPAN, 10, 709u) - 1.0);
    pressed *= pressed; pressed *= pressed; pressed *= pressed;
    float thick = mix(0.08, 0.62, smoothstep(0.30, 0.74, slab)) + 0.34 * pressed * smoothstep(0.42, 0.68, sway(uv, 6, 711u));
    thick += 0.62 * DEEP * floe.x * (0.80 + 0.62 * (sway(uv, 8, 691u) - 0.5) + 0.36 * (sway(uv, 17, 693u) - 0.5));
    // Its underside is worn: wide swells, and in patches the water's pits, bowls that meet in ridges.
    vec2 bent = uv + 0.35 * swayed(uv, 40, 671u) / SPAN;
    float worn = smoothstep(0.42, 0.68, sway(uv, 11, 687u));
    thick += (0.20 * (sway(uv, 31, 695u) - 0.5) + 0.07 * (sway(uv, 74, 697u) - 0.5) + worn * (0.15 * (pits(bent, 19, 681u) - 0.5) + 0.06 * (pits(bent + 0.21, 47, 684u) - 0.5))) * smoothstep(0.10, 0.70, thick);
    // Open are only narrow leads that wander between the floes, here a hand wide and there closed again, and a few small holes.
    vec2 split = uv + (0.95 * swayed(uv, 15, 713u) + 0.28 * swayed(uv, 44, 715u) + 0.08 * swayed(uv, 110, 717u)) / SPAN;
    float lead = crossing(split, 8, 721u) - mix(-0.55, 0.40, smoothstep(0.42, 0.78, sway(uv, 13, 723u)));
    lead = min(lead, crossing(split + 0.37, 17, 725u) - mix(-0.60, 0.26, smoothstep(0.50, 0.78, sway(uv, 16, 727u))));
    ivec2 cell = ivec2(floor(split * 22.0));
    vec2 hole = (fract(split * 22.0) - 0.5 - 0.25 * (vec2(chance(cell, 22, 731u), chance(cell, 22, 732u)) * 2.0 - 1.0)) * SPAN / 22.0;
    if (chance(cell, 22, 733u) < 0.12) lead = min(lead, length(hole) - mix(0.06, 0.30, chance(cell, 22, 734u)));
    float clouds = 0.55 * sway(uv, 10, 741u) + 0.45 * sway(uv, 27, 743u);
    imageStore(uSheetOut, texel, vec4(clamp(lead + 2.0 * floe.y, -1.0, 6.9), clamp(thick, 0.05, DEEP), clouds, floe.y));
}
void main() {
    int from = u_srpss_compute.z != 0u ? 0 : int(u_srpss_compute.y);
    ivec2 due = clamp(ivec2(from, int(u_srpss_compute.x)), 0, PARTS);
    for (int part = due.x; part < due.y; ++part) place(ivec2(gl_GlobalInvocationID.xy) + ivec2(0, part * BAND));
}
"""

#: The light under the sheet: its side, the parts it is made in, the step the first is made at (the map is whole by then).
LIGHT_SIDE, LIGHT_PARTS, LIGHT_FROM = 512, 8, SHEET_PARTS + 1
if LIGHT_FROM + LIGHT_PARTS > FROST_STEPS or SHEET_SIDE % LIGHT_SIDE:
    raise ValueError("the sheet's light is made after its map and within the ice clock's steps")
LIGHT_IMAGE = ("ice_sheet_light", (LIGHT_SIDE, LIGHT_SIDE), "rgba16f")
LIGHT_SAMPLER, LIGHT_BINDING = "uSheetLight", 27

SHEET_LIGHT_COMPUTE = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform readonly image2D uSheetIn;
layout(rgba16f, binding = 10) uniform writeonly image2D uSheetLightOut;
layout(std140, binding = 0) uniform SheetWork {{ uvec4 u_srpss_compute; }};
const int SIDE = {SHEET_SIDE}, BAND = {LIGHT_SIDE // LIGHT_PARTS}, PARTS = {LIGHT_PARTS}, FROM = {LIGHT_FROM};
const float UNIT = {SHEET_SIDE / SHEET_SPAN:.6f};                // texels of the map to a unit
""" + SCENE3D_SKY_GLSL + """
float chance(ivec2 c, int n, uint seed) { return skyLattice2(((c % n) + n) % n, seed); }
float sway(vec2 uv, int n, uint seed) {
    vec2 p = uv * float(n), cell = floor(p), f = p - cell, u = f * f * (3.0 - 2.0 * f);
    ivec2 a = ivec2(cell);
    return mix(mix(chance(a, n, seed), chance(a + ivec2(1, 0), n, seed), u.x), mix(chance(a + ivec2(0, 1), n, seed), chance(a + 1, n, seed), u.x), u.y);
}
// Snow lies on the ice in drifts: little light comes through under them.
float snowed(vec2 uv) { return smoothstep(0.34, 0.72, 0.60 * sway(uv, 15, 731u) + 0.28 * sway(uv, 37, 733u) + 0.12 * sway(uv, 90, 735u)); }
float comesThrough(vec2 texel) {
    ivec2 at = ((ivec2(floor(texel)) % SIDE) + SIDE) % SIDE;
    vec4 map = imageLoad(uSheetIn, at);
    return mix(1.0, exp(-1.15 * map.y) * mix(0.80, 0.45, snowed((vec2(at) + 0.5) / float(SIDE))), smoothstep(-0.05, 0.12 + 0.5 * map.y, map.x));
}
// The light of all places round one, the nearest the most: ``wide`` units its half width.
float spreadOut(vec2 texel, float wide, int looks) {
    float sum = 0.0;
    for (int k = 0; k < looks; ++k) {
        float r = sqrt(-2.0 * log(1.0 - (float(k) + 0.5) / float(looks))) * wide * UNIT, round_ = 2.39996323 * float(k);
        sum += comesThrough(texel + r * vec2(cos(round_), sin(round_)));
    }
    return sum / float(looks);
}
void place(ivec2 to) {
    vec2 uv = (vec2(to) + 0.5) / vec2(imageSize(uSheetLightOut)), texel = uv * float(SIDE);
    imageStore(uSheetLightOut, to, vec4(spreadOut(texel, 0.10, 24), spreadOut(texel, 0.55, 64), spreadOut(texel, 2.6, 128), snowed(uv)));
}
void main() {
    int from = u_srpss_compute.z != 0u ? 0 : int(u_srpss_compute.y);
    ivec2 due = clamp(ivec2(from, int(u_srpss_compute.x)) - FROM, 0, PARTS);
    for (int part = due.x; part < due.y; ++part) place(ivec2(gl_GlobalInvocationID.xy) + ivec2(0, part * BAND));
}
"""

#: The skin of the ice's underside: a square of worn cups that repeats, its side, its span (units), the parts it is made in.
SKIN_SIDE, SKIN_SPAN, SKIN_PARTS = 1024, 12.0, 8
if SKIN_PARTS > FROST_STEPS or SKIN_SIDE % (8 * SKIN_PARTS):
    raise ValueError("the ice's skin is made in whole rows of workgroups within the ice clock's steps")
SKIN_IMAGE = ("ice_sheet_skin", (SKIN_SIDE, SKIN_SIDE), "rgba16f")
SKIN_SAMPLER, SKIN_BINDING = "uSheetSkin", 28
#: How many cups lie along the square, the wide ones and the small ones in them.
SKIN_CUPS = (16, 38)

SKIN_COMPUTE = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform writeonly image2D uSheetSkinOut;
layout(std140, binding = 0) uniform SheetWork {{ uvec4 u_srpss_compute; }};
const int BAND = {SKIN_SIDE // SKIN_PARTS}, PARTS = {SKIN_PARTS};
const float SPAN = {SKIN_SPAN:.1f};
const ivec2 CUPS = ivec2({SKIN_CUPS[0]}, {SKIN_CUPS[1]});
""" + SCENE3D_SKY_GLSL + """
float chance(ivec2 c, int n, uint seed) { return skyLattice2(((c % n) + n) % n, seed); }
float sway(vec2 uv, int n, uint seed) {
    vec2 p = uv * float(n), cell = floor(p), f = p - cell, u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    ivec2 a = ivec2(cell);
    return mix(mix(chance(a, n, seed), chance(a + ivec2(1, 0), n, seed), u.x), mix(chance(a + ivec2(0, 1), n, seed), chance(a + 1, n, seed), u.x), u.y);
}
vec2 swayed(vec2 uv, int n, uint seed) { return vec2(sway(uv, n, seed), sway(uv, n, seed + 1u)) * 2.0 - 1.0; }
// Cups worn by the water, of many sizes, each a bowl round its own middle; where two meet they leave a sharp ridge. (How the
// skin rises here, a unit a unit; how far off the ridge is, in cups.)
vec3 cups(vec2 uv, int n, uint seed) {
    vec2 p = uv * float(n), rise = vec2(0.0);
    ivec2 home = ivec2(floor(p));
    float best = 9.0, next = 9.0;
    for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        ivec2 c = home + ivec2(i, j);
        float wide = mix(0.62, 1.35, chance(c, n, seed + 2u));
        vec2 off = p - vec2(c) - 0.5 - 0.44 * (vec2(chance(c, n, seed), chance(c, n, seed + 1u)) * 2.0 - 1.0);
        float d = length(off) / wide;
        if (d < best) {
            next = best; best = d;
            rise = 2.0 * off / (wide * wide) * mix(0.55, 1.15, chance(c, n, seed + 3u)) + 0.14 * (vec2(chance(c, n, seed + 4u), chance(c, n, seed + 5u)) * 2.0 - 1.0);
        } else next = min(next, d);
    }
    return vec3(rise, next - best);
}
void place(ivec2 texel) {
    vec2 uv = (vec2(texel) + 0.5) / vec2(imageSize(uSheetSkinOut)), bent = uv + (0.30 * swayed(uv, 9, 741u) + 0.12 * swayed(uv, 25, 743u)) / SPAN;
    vec3 wide = cups(bent, CUPS.x, 745u), small = cups(bent + 0.13, CUPS.y, 755u);
    float shown = smoothstep(0.30, 0.65, sway(uv, 7, 765u));
    imageStore(uSheetSkinOut, texel, vec4(wide.xy + 0.55 * shown * small.xy, wide.z, mix(1.0, small.z, shown)));
}
void main() {
    int from = u_srpss_compute.z != 0u ? 0 : int(u_srpss_compute.y);
    ivec2 due = clamp(ivec2(from, int(u_srpss_compute.x)), 0, PARTS);
    for (int part = due.x; part < due.y; ++part) place(ivec2(gl_GlobalInvocationID.xy) + ivec2(0, part * BAND));
}
"""

#: Where the map lies and how far inside a floe a place is.
_SHEET_PLACE_GLSL = f"""
layout(binding = {SHEET_BINDING}) uniform sampler2D {SHEET_SAMPLER};
layout(binding = {LIGHT_BINDING}) uniform sampler2D {LIGHT_SAMPLER};
const float SHEET_SPAN = {SHEET_SPAN:.1f}, SKIN_SPAN = {SKIN_SPAN:.1f}, SKIN_CUP = {SKIN_SPAN / SKIN_CUPS[0]:.4f};
const vec2 SHEET_ALONG = vec2({SHEET_ALONG[0]}, {SHEET_ALONG[1]});
const float SHEET_NONE = {SHEET_INNER:.1f};                   // how far the edges are drawn back where the setting leaves no ice
""" + """
// The map's middle: the light's own place, or where the far sun stands from the middle of the water.
vec2 sheetMiddle() {
    return uLightPlace.w > 0.0 ? uLightPlace.xz : uWorldCenter.xz + uSunBelow.xz / max(uSunBelow.y, 0.35) * (uSurfaceY - uWorldCenter.y);
}
vec2 sheetPlace(vec2 place) {
    vec2 from = (place - sheetMiddle()) / SHEET_SPAN, way = ice_sheet_way.xy / SHEET_SPAN;
    // The map repeats, so it goes round without a jump however far the stream has come.
    return vec2(dot(from, vec2(SHEET_ALONG.x, -SHEET_ALONG.y)), dot(from, SHEET_ALONG.yx)) + 0.5
         - clockFract(ice_drift.xy, vec2(dot(way, vec2(SHEET_ALONG.x, -SHEET_ALONG.y)), dot(way, SHEET_ALONG.yx)));
}
vec4 sheetAt(vec2 place) {
    vec4 map = textureLod(uSheetMap, sheetPlace(place), 0.0);
    float back = ice_sheet.x + SHEET_NONE * (1.0 - ice_now.w);
    map.x -= back;
    return map;
}
// The day that comes down through a place of the sheet (1: all of it): close to it, spread a little, spread wide; and how
// much snow lies there. Where the setting has drawn the floes back there is more of it.
vec4 sheetLight(vec2 place) {
    vec4 light = textureLod(uSheetLight, sheetPlace(place), 0.0);
    light.rgb = mix(light.rgb, vec3(1.0), clamp(ice_sheet.x / SHEET_NONE + 1.0 - ice_now.w, 0.0, 1.0));
    return light;
}
// How closely a way points at the sun: over a wide angle, over a narrow one, over little more than its disc.
vec3 sunward(vec3 way, vec3 toSun) { float off = 1.0 - dot(way, toSun); return exp(-off * vec3(5.0, 38.0, 330.0)); }
"""

_SHEET_SEEN_GLSL = f"""
layout(binding = {SKIN_BINDING}) uniform sampler2D {SKIN_SAMPLER};
""" + """
const float LENS = 2.6;                                      // the sky through an opening straight overhead
const float BLAZE = 5.0;                                    // the sun itself in the openings
const float SUN_WIDE = 3.4, SUN_CORE = 10.0, BESIDE = 1.3, NET = 2.0;    // the day round the sun and at it, what comes in from the side, the net of light
const float BELOW = 0.55;                                   // the water's own light on the ice
const vec3 ICE_TAKES = vec3(1.30, 0.50, 0.24);              // what a unit of ice takes out of the light
const float FALLS = 0.07;                                   // the day that is left in the ice far from the sun
const float WATER_ROUGH = 0.10;                             // how far the slopes of a place lean apart, that no pixel shows
const vec2 SHEET_FAR = vec2(0.018, 0.0020);                  // how much water stands before the ceiling, by the way to it
const float SHEET_STEEP = 3.2;
// A noise of ``each`` cells a unit that goes with the sheet.
float iceNoise(vec2 at, float each, uint seed) { return skyNoise2(at * each, -ice_sheet_way.xy * each, ice_drift.xy, seed); }
// How far the ice hangs down at a place: it thins out to nothing toward an opening, never steeper than the march below looks for.
float sheetHangs(vec4 map) {
    map.y = min(map.y, 0.07);                                // what hangs deeper is a body of its own
    float in_ = 1.0 - clamp(map.x / (0.30 + 0.90 * map.y), 0.0, 1.0);
    return map.y * (1.0 - in_ * in_);
}
// The skin at a place: how it rises (x, z), how near a ridge of its wide cups and of its small ones is (units). Laid on twice,
// the second time smaller and turned, so that it never shows that it repeats; what a pixel cannot hold is let go.
vec4 skinAt(vec2 at, float footprint) {
    const mat2 TURNED = mat2(0.7986, 0.6018, -0.6018, 0.7986);
    const float SMALLER = 2.37;
    vec4 a = textureLod(uSheetSkin, at / SKIN_SPAN - clockFract(ice_drift.xy, ice_sheet_way.xy / SKIN_SPAN), 0.0);
    vec4 b = textureLod(uSheetSkin, (TURNED * at) * SMALLER / SKIN_SPAN + 0.31 - clockFract(ice_drift.xy, (TURNED * ice_sheet_way.xy) * SMALLER / SKIN_SPAN), 0.0);
    vec2 keep = 1.0 - smoothstep(vec2(0.25), vec2(0.90), footprint / (SKIN_CUP * vec2(1.0, 1.0 / SMALLER)));
    return vec4(a.xy * keep.x + 0.50 * keep.y * (b.xy * TURNED), a.z * SKIN_CUP, min(a.w * 0.45, b.z / SMALLER) * SKIN_CUP);
}
// The day seen up through a wet face, ice or water: the sky, the sun's wide light in it. ``rough``: see ``iceOpens``.
vec3 dayThrough(vec3 ray, vec3 n, vec3 sun, float rough) {
    float c = clamp(dot(ray, n), 0.0, 1.0), k = 1.0 - 1.769 * (1.0 - c * c);
    vec3 out_ = normalize(1.33 * (ray - c * n) + n * sqrt(0.5 * (k + sqrt(k * k + rough * rough))));
    float s = max(dot(out_, sun), 0.0);
    return (uSkyTint * (0.28 + 0.30 * out_.y) * uSurfaceSky + mix(uSkyTint, vec3(1.0), 0.85) * (0.45 * uSurfaceSky * pow(s, 6.0) + 1.4 * pow(s, 40.0 / (1.0 + 60.0 * rough * rough)))) * iceOpens(k, rough);
}
// The ice a way from ``from`` meets before the surface, ``whole`` along it: how far that is, and the map there (none: an opening).
// ``lip``: where the way has passed closest under a thick place before, and how much of the pixel that place takes.
bool sheetMeets(vec3 ray, vec3 from, float whole, float pixel, out float s, out vec4 map, out vec2 lip) {
    float level = length(ray.xz), before = max((uSurfaceY - ice_sheet.y - from.y) / ray.y, 0.05), finest = max((whole - before) / 260.0, 0.010), was = 1e3, best = 2.0 * pixel;
    s = before; map = vec4(0.0); lip = vec2(0.0);
    bool met = false;
    for (int i = 0; i < 110 && s < whole; ++i) {
        map = sheetAt(from.xz + ray.xz * s);
        float clear = uSurfaceY - (from.y + ray.y * s) - sheetHangs(map);
        if (clear < 0.0005 * s) { met = true; break; }               // nearer than a pixel is touched
        if (clear > was && was < best * before) { best = was / before; lip = vec2(before, 1.0 - 0.5 * best / pixel); }
        was = clear; before = s;
        // As far as no ice can be: the underside is only so steep.
        s += max(finest, clear / (ray.y + SHEET_STEEP * level));
    }
    // One that skims along the ice until its steps are spent is met where it is.
    if (!met && s >= whole) {
        s = whole;
        map = sheetAt(from.xz + ray.xz * s);
        if (map.x <= 0.0) return false;
    }
    for (int i = 0; i < 6; ++i) {
        float half_ = 0.5 * (before + s);
        vec4 there = sheetAt(from.xz + ray.xz * half_);
        if (uSurfaceY - (from.y + ray.y * half_) < sheetHangs(there)) { s = half_; map = there; } else before = half_;
    }
    return true;
}
// White beside dark: where the waves over a gap or over thin ice turn the sun itself to the eye. Round its place more than half of
// the water does, farther off single glints; between them nothing.
float sunBlaze(vec2 at, vec2 slope, float footprint) {
    if (uLightPlace.w <= 0.0) return 0.0;
    float off = distance(at, uLightPlace.xz);
    vec2 q = at + 0.9 * slope;
    float lit = 0.60 * skyNoise2(q * vec2(0.75, 1.05), vec2(0.11, -0.07), uSurfaceTravel, 981u) + 0.28 * skyNoise2(q * vec2(1.9, 2.5), vec2(-0.13, 0.09), uSurfaceTravel, 983u) + 0.12 * skyNoise2(q * 5.1, vec2(0.17, 0.15), uSurfaceTravel, 985u);
    float need = 0.40 + 0.031 * off, soft = 0.040 + 0.40 * footprint;
    return smoothstep(need - soft, need + soft, lit) * (0.40 + 9.0 * clamp(lit - need, 0.0, 0.16)) * exp(-off * 0.07);
}
// The water before the far ice is not everywhere as clear: banks of haze hang there, so the ice is lost at unlike distances.
float hazeAt(vec2 at, float s) { return mix(1.0, 0.35 + 3.4 * smoothstep(0.28, 0.75, 0.65 * iceNoise(at, 0.075, 981u) + 0.35 * iceNoise(at, 0.21, 983u)), smoothstep(10.0, 24.0, s)); }
// The day over the ice at a place: from everywhere a little, by far the most round where the sun stands.
vec3 dayOver(vec2 at, vec3 lobe) {
    vec3 day = mix(uSkyTint, vec3(1.0), 0.55);
    if (uLightPlace.w <= 0.0) return day;
    float off = distance(at, uLightPlace.xz), core = off / 1.6, near_ = off / 6.0;
    return day * mix(FALLS, 1.0, lobe.x * sqrt(lobe.x)) + mix(uSkyTint, vec3(1.0), 0.85) * (SUN_WIDE * exp(-near_ * near_) + SUN_CORE * exp(-core * core));
}
// The light the ice sends down from a place: the day that has come through it here, white where it is thin, blue and then dark
// where it is thick; and what comes in from the side, through its edge, from thinner ice on the sun's side. ``lean``: how the
// skin leans (outward, x and z), ``milk``: how cloudy it is there.
vec3 iceGlows(vec2 at, float hangs, vec2 lean, float milk, vec3 lobe, vec2 toSun) {
    vec4 there = sheetLight(at + toSun * (0.12 + 0.70 * hangs));
    float faces = dot(lean, toSun) / sqrt(1.0 + dot(lean, lean)), deep = smoothstep(0.10, 0.90, hangs);
    vec3 own = 1.35 * exp(-ICE_TAKES * (0.85 + 1.15 * hangs) - 0.95 * hangs) * mix(0.75, 1.25, milk);
    vec3 beside = exp(-ICE_TAKES * (0.24 + 0.30 * hangs)) * mix(there.g, there.b, 0.5 * deep) * mix(0.30, 1.0, milk) * clamp(0.40 + 1.10 * faces, 0.0, 1.5);
    return dayOver(at, lobe) * own * mix(1.0, 0.88 + 0.22 * faces, deep) + dayOver(at + toSun * (0.12 + 0.70 * hangs), lobe) * BESIDE * deep * beside;
}
// How the ice's underside goes down at a place, along x and z.
vec2 sheetSlope(vec2 at, float e) {
    return vec2(sheetHangs(sheetAt(at + vec2(e, 0.0))) - sheetHangs(sheetAt(at - vec2(e, 0.0))), sheetHangs(sheetAt(at + vec2(0.0, e))) - sheetHangs(sheetAt(at - vec2(0.0, e)))) / (2.0 * e);
}
// The light of the ice at a place ``s`` along a way (``foot``: a pixel there). It is a body: nothing is seen through it, light goes
// into it above and spreads.
vec3 iceLit(vec3 ray, vec3 from, float s, vec4 map, float foot, vec3 lobe, vec3 to, vec2 toSun) {
    vec2 at = from.xz + ray.xz * s, slide = ray.xz / max(ray.y, 0.30), on = uLightPlace.w > 0.0 ? (uLightPlace.xz - at) / max(distance(uLightPlace.xz, at), 1.5) : toSun;
    float hangs = uSurfaceY - (from.y + ray.y * s);
    vec2 slope = sheetSlope(at, max(0.060, 0.7 * foot));
    // At the very edge a pixel holds all of the far flank, lit by the sun: a bright row of dots. The edge keeps the light of the
    // ice that leads up to it, so it is read a step nearer to the eye there.
    float edge = 1.0 - smoothstep(0.02, 0.17, (ray.y + dot(ray.xz, slope)) / sqrt(1.0 + dot(slope, slope)));
    if (edge > 0.0) { at -= normalize(ray.xz) * edge * 0.45; map = sheetAt(at); slope = sheetSlope(at, 0.12); }
    // Where it turns away a pixel takes in a longer strip of it: what is finer than that is not picked out of it by chance.
    float grazes = clamp((ray.y + dot(ray.xz, slope)) / sqrt(1.0 + dot(slope, slope)), 0.10, 1.0);
    foot *= clamp(ray.y / grazes, 1.0, 8.0);
    // Its skin is worn into cups in patches and smooth between; clouds hang in it at three depths, and it is grained.
    vec4 skin = skinAt(at, foot);
    float cells = mix(0.10, 1.0, smoothstep(0.40, 0.66, iceNoise(at, 0.36, 965u))), deep = smoothstep(0.10, 0.90, hangs);
    vec2 lean = -slope + 0.34 * cells * skin.xy;
    float clouds = 0.34 * map.z + 0.30 * iceNoise(at + 0.30 * slide, 0.9, 951u) + 0.22 * iceNoise(at + 0.18 * slide, 2.4, 953u) + 0.14 * iceNoise(at + 0.08 * slide, 6.1, 954u);
    float held = 1.0 - smoothstep(0.15, 0.50, 11.0 * foot), finer = 1.0 - smoothstep(0.15, 0.50, 27.0 * foot);
    float grain = 1.0 + (0.34 * held * (iceNoise(at, 11.0, 955u) - 0.5) + 0.26 * finer * (iceNoise(at, 27.0, 956u) - 0.5)) * mix(0.4, 1.4, smoothstep(0.35, 0.65, iceNoise(at, 0.6, 957u)));
    float milk = clamp(0.5 + 2.6 * (clouds - 0.5), 0.0, 1.0), way = hangs * mix(1.0, 0.72 + 0.35 * smoothstep(0.0, 0.32, skin.z), cells) * mix(1.25, 0.80, milk);
    vec3 light = iceGlows(at, way, lean, milk, lobe, on) * grain;
    // Snow lies on it unevenly: where it is blown bare the day comes in, small places and wide ones, each with a soft border of its
    // own; the nearer the sun the more they blaze.
    vec2 blown = at + 0.4 * slide + 0.22 * vec2(iceNoise(at, 2.1, 985u), iceNoise(at, 2.1, 987u));
    float bare = 0.46 * iceNoise(blown, 1.25, 971u) + 0.34 * iceNoise(blown, 3.3, 973u) + 0.20 * mix(0.5, iceNoise(blown, 8.9, 975u), 1.0 - smoothstep(0.2, 0.6, 8.9 * foot));
    float own_ = mix(0.015, 0.11, iceNoise(at, 0.8, 977u));
    float off = uLightPlace.w > 0.0 ? distance(at, uLightPlace.xz) : 20.0, blaze = exp(-off * off / 70.0);
    light *= mix(mix(0.86, 0.36, blaze), mix(1.35, 4.4, blaze), (0.45 * smoothstep(0.55 - own_, 0.55 + own_, bare) + 0.75 * smoothstep(0.52, 0.76, bare)) * exp(-0.8 * way));
    // Its ridges stand pale where they lean to the sun.
    float faces = clamp(0.5 + dot(lean, on) / sqrt(1.0 + dot(lean, lean)), 0.0, 1.3), rim = cells * (exp(-skin.z / (0.035 + 0.8 * foot)) * min(1.0, 0.05 / (0.035 + 0.8 * foot)) + 0.4 * exp(-skin.w / (0.020 + 0.8 * foot)) * min(1.0, 0.03 / (0.02 + 0.8 * foot)));
    light *= 1.0 + 1.10 * rim * faces * faces;
    // Where a thick place turns away the sight goes through its edge alone: that glows, the more the further it turns, and the most
    // on the sun's side.
    float level = exp(-ray.y / 0.28), turned = max(exp(-grazes / 0.28) - level, 0.0) / (1.0 - level);
    light += dayOver(at + on * 0.8, lobe) * vec3(0.28, 0.76, 1.0) * 0.42 * turned * turned * smoothstep(0.25, 0.9, hangs) * mix(0.35, 1.3, clamp(faces, 0.0, 1.0)) * (1.0 - smoothstep(14.0, 34.0, s));
    // Near the sun, in thin ice, its upper side gathers the light into a net, here thin and there broad; and there are old
    // cracks in it, healed white.
    float uneven = iceNoise(at, 2.7, 958u), broad = mix(0.3, 3.0, uneven * uneven), fine = 0.010 * broad + 0.5 * foot;
    vec4 above = skinAt(at + slide * (0.20 + 0.5 * hangs) + 5.3, 1.3 * foot);
    vec2 core = exp(-above.zw / fine) * min(1.0, 0.03 / fine);
    light += dayOver(at, lobe) * NET * (0.15 + 0.85 * exp(-off * off / 80.0)) * exp(-1.7 * hangs) * smoothstep(0.45, 0.80, iceNoise(at, 0.55, 957u)) * (core.x + 0.6 * core.y + 2.0 * core.x * core.y) * vec3(0.46, 0.90, 1.0);
    float crack = abs(iceNoise(at + 0.3 * slide, 0.42, 961u) - 0.5) + 0.10 * abs(iceNoise(at + 0.3 * slide, 2.1, 963u) - 0.5);
    light *= 1.0 + (0.45 * exp(-crack / (0.005 + 0.4 * foot)) + 0.25 * exp(-crack / 0.035)) * smoothstep(0.35, 0.60, uneven);
    // The sun itself, through what little ice there is before it: a round light that thick ice puts out.
    if (uLightPlace.w > 0.0) { float o = 1.0 - dot(ray, to); light += mix(uSkyTint, vec3(1.0), 0.75) * exp(-(ICE_TAKES + 0.5) * way) * (0.35 * exp(-o * 260.0) + 3.5 * exp(-o * 1500.0)); }
    return light;
}
// The ice a view ray meets before the surface (its light, how much of the pixel it takes).
vec4 sheetSeen(vec3 ray, vec3 from, float whole, float footprint, vec3 medium) {
    if (whole > 110.0) return vec4(0.0);
    float s, pixel = max(footprint * ray.y / whole, 1e-4);
    vec4 map;
    vec2 lip, toSun = uLightPlace.w > 0.0 ? normalize(uLightPlace.xz - from.xz) : normalize(uSunBelow.xz + 1e-4);
    bool met = sheetMeets(ray, from, whole, pixel, s, map, lip);
    if (!met && lip.y <= 0.0) return vec4(0.0);
    vec3 to = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - from) : uSunBelow, lobe = sunward(ray, to), light = vec3(0.0);
    float covers = 0.0, foot = footprint * s / whole;
    if (met) {
        light = iceLit(ray, from, s, map, foot, lobe, to, toSun);
        covers = clamp(map.x / (2.0 * foot), 0.0, 1.0);
    }
    // The edge of a thick place against what lies behind it is as soft as a pixel or two.
    if (lip.y > 0.0) {
        light = mix(light * covers, iceLit(ray, from, lip.x, sheetAt(from.xz + ray.xz * lip.x), footprint * lip.x / whole, lobe, to, toSun), lip.y) / max(mix(covers, 1.0, lip.y), 1e-3);
        covers = mix(covers, 1.0, lip.y);
        if (!met) s = lip.x;
    }
    // The water's own light on it from below: far from the sun ice is milky water, never darker than what it hangs in.
    light += BELOW * medium / uSurfaceGain * (1.0 - 0.75 * lobe.y);
    light *= 0.86 + 0.16 * ice_now.x + 0.08 * ice_now.y;
    float distance_ = uLightPlace.w > 0.0 ? (s * SHEET_FAR.x + s * s * SHEET_FAR.y) * hazeAt(from.xz + ray.xz * s, s) : s;
    return vec4(waterMedium(light * uSurfaceGain, distance_, mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), uLightPlace.w > 0.0 ? 0.65 : 0.0), medium), covers);
}
"""

_SHEET_OPEN_GLSL = """
// How much of the light that comes down through a place of the surface arrives below it: all under a gap, softer the deeper.
float sheetOpen(vec2 place, float below) {
    float edge = 0.25 + 0.045 * max(below, 0.0);
    return mix(0.30, 1.0, smoothstep(edge, -edge, sheetAt(place).x));
}
#ifdef KELP_LIGHT_GRID
vec2 iceLean() { return vec2(0.0); }             // the kelp's shade is laid under a light straight over it
#else
vec2 iceLean() { return ice_sheet.zw; }
#endif
"""

#: The rays under the whole sheet, for a light with a place: the light that has come down through the leads and thin places of it
#: stands in the water in shafts, one under each open place of a loose grid that goes with the ice, so a shaft wanders with its
#: gap and is born and dies with it only. No two are of a width, a strength or a reach. They come from high over the light's
#: place, so near it they fan out and farther off they run side by side. Each is measured exactly along the ray, not marched.
_COLUMNS_GLSL = """
const float SHAFTS_SHOW = 1.05, SHAFTS_MIST = 0.024;
const float SHAFT_EACH = 2.3;                    // the grid's cells (units)
const int SHAFT_CELLS = 7;                       // how many of them lie to every side of the middle
float shaftFibres(float x, float down, float seed, float foot) {
    // The light in a shaft is a bundle of finer ones: a noise across it that hardly changes along it.
    float sum = 0.0, weight = 0.0, each = 2.1, keep = 1.0;
    for (int k = 0; k < 3; ++k) {
        float held = 1.0 - smoothstep(0.20, 0.55, each * foot);
        sum += keep * mix(0.5, skyNoise2(vec2(x * each + seed * 37.0, down * 0.05 * each + seed * 11.0), vec2(0.05, -0.03) * float(k + 1), uTime, 971u + uint(k)), held);
        weight += keep; keep *= 0.62; each *= 2.3;
    }
    return sum / weight;
}
float iceShafts(vec3 ray, vec3 rayOrigin) {
    const float RISE = 16.0;
    vec3 meet = vec3(uLightPlace.x + iceLean().x * RISE, uShaftY + RISE, uLightPlace.z + iceLean().y * RISE), from = rayOrigin - meet;
    vec2 middle = mix(uWorldCenter.xz, uLightPlace.xz, 0.5) / SHAFT_EACH, rest;
    ivec2 whole = ivec2(clockCells(ice_drift.xy, -ice_sheet_way.x / SHAFT_EACH, rest.x), clockCells(ice_drift.xy, -ice_sheet_way.y / SHAFT_EACH, rest.y));
    ivec2 home = ivec2(floor(middle + rest));
    float pixel = 2.0 * uTan.y / max(u_target_px.y, 1.0), sum = 0.0, dRay = dot(ray, from);
    for (int j = -SHAFT_CELLS; j <= SHAFT_CELLS; ++j) for (int i = -SHAFT_CELLS; i <= SHAFT_CELLS; ++i) {
        ivec2 cell = home + ivec2(i, j), who = skyRound(cell + whole);
        float a = skyLattice2(who, 975u), b = skyLattice2(who, 976u), c = skyLattice2(who, 977u), d = skyLattice2(who, 978u);
        vec2 place = vec2(cell) + 0.5 + 0.44 * (vec2(a, b) * 2.0 - 1.0) - rest, off = place - middle;
        // The grid's border goes with the ice; a shaft comes and goes there unseen.
        float there = 1.0 - smoothstep(float(SHAFT_CELLS) - 1.6, float(SHAFT_CELLS) - 0.4, length(off));
        if (there <= 0.0) continue;
        place *= SHAFT_EACH;
        vec3 along = normalize(vec3(place.x, uShaftY, place.y) - meet);
        float bent = dot(ray, along), across = max(1.0 - bent * bent, 0.012), dAlong = dot(along, from);
        float s = max((bent * dAlong - dRay) / across, 0.0), down = dot(from + ray * s, along), below = -along.y * down - RISE;
        if (down <= 0.0 || below <= 0.0) continue;
        // Broad and narrow ones, and each as much wider as it has come farther.
        float width = mix(0.24, 1.35, c * c) * (1.0 + below / RISE) * (1.0 + 0.025 * below);
        vec3 away = from + ray * s - along * down;
        float gone = dot(away, away) / (width * width);
        if (gone > 5.0) continue;
        vec4 light = sheetLight(place);
        float open_ = smoothstep(0.24, 0.52, mix(light.r, light.g, 0.35 + 0.5 * c));
        if (open_ <= 0.0) continue;
        float x = dot(away, cross(ray, along)) * inversesqrt(across) / width, foot = pixel * s / width;
        float fibres = shaftFibres(x, down, d, foot), reach = mix(6.0, 24.0, b * b);
        float own = open_ * there * mix(0.12, 1.0, d * d) * mix(1.4, 0.9, c * c) * (0.65 + 2.6 * exp(-dot(place - uLightPlace.xz, place - uLightPlace.xz) / 60.0));       // the most where the sun itself stands over the gap
        // It begins softly under the ice, is uneven along its way, and loses itself in the depth.
        own *= smoothstep(0.2, 5.0, below) * exp(-below / reach) * (0.45 + 1.1 * skyNoise2(vec2(down * 0.16, d * 91.0), vec2(0.04, 0.0), uTime, 979u));
#ifdef KELP_LIGHT_GRID
        own *= textureLod(uKelpShade, shadeAt(rayOrigin + ray * s, uLightPlace.xyz), 0.0).r;
#endif
        sum += own * exp(-gone) * (0.04 + 5.2 * fibres * fibres * fibres * (0.6 + fibres)) * min(inversesqrt(across), 2.6) * width / (0.35 + 0.65 * width) * exp(-s * 0.040) * smoothstep(0.4, 4.0, s);
    }
    // Between them the light that has lost its way: a faint mist, a little brighter under the open water.
    float mist = 0.0;
    for (int i = 0; i < 7; ++i) {
        float s = 2.0 + 4.6 * float(i);
        vec3 p = rayOrigin + ray * s;
        float below = uShaftY - p.y;
        if (below > 0.0) mist += 1.15 * sheetLight(meet.xz + (p.xz - meet.xz) * RISE / (RISE + below)).b * smoothstep(1.0, 9.0, below) * exp(-below * 0.06 - s * 0.05);
    }
    vec3 toSun = normalize(vec3(uLightPlace.x, uShaftY, uLightPlace.z) - rayOrigin);
    sum /= 1.0 + 0.45 * sum;                      // where many lie over one another they do not add up to a wall
    return (SHAFTS_SHOW * sum + SHAFTS_MIST * mist) * (0.30 + 0.85 * exp(-3.6 * (1.0 - dot(ray, toSun))));
}
"""


#: Light Veils in water with ice over it: the current itself, long soft folds of lighter water drawn out along the stream. The
#: open water's net of light looks up two moving sheets of cells and three warps at three depths in every pixel, some 3 ms at
#: 4K; these folds are lattice noise read far along the stream and fine across it, fifteen looks in all.
_CURRENTS_GLSL = """
vec3 currents(vec3 ray, vec3 rayOrigin, vec3 medium) {
    vec3 along = normalize(uDustAlong), across = uDustAcross, deep = cross(along, across);
    float light = 0.0, shade = 0.0;
    for (int i = 0; i < 3; ++i) {
        float d = 9.0 + 8.0 * float(i), wide = 1.0 + 0.45 * float(i);
        vec3 p = rayOrigin + ray * d - uWorldCenter;
        vec2 q = vec2(dot(p, along), dot(p, across) + 0.35 * dot(p, deep)) / wide + 17.0 * float(i);
        // The water bends slowly on its way; the folds lie side by side in it, broad ones with finer ones in them.
        float bend = skyNoise2(q * vec2(0.085, 0.14), vec2(-0.012, 0.0), uTime, 421u + uint(i));
        float over = q.y + 5.2 * bend;
        float broad = skyNoise2(vec2(q.x * 0.055, over * 0.42), vec2(-0.016, 0.0), uTime, 431u + uint(i));
        float fold = skyNoise2(vec2(q.x * 0.10, over * 1.05 + 1.9 * broad), vec2(-0.030, 0.0), uTime, 441u + uint(i));
        float fine = skyNoise2(vec2(q.x * 0.17, over * 3.1 + 2.6 * fold), vec2(-0.050, 0.0), uTime, 451u + uint(i));
        float edge = 1.0 - abs(2.0 * fold - 1.0), thread = 1.0 - abs(2.0 * fine - 1.0);
        // Wisps, not lines: a fold shows its threads here and there along its way.
        float shows = smoothstep(0.40, 0.72, skyNoise2(vec2(q.x * 0.21, over * 0.70), vec2(-0.040, 0.0), uTime, 461u + uint(i)));
        edge *= edge; thread *= thread;
        light += smoothstep(0.34, 0.78, broad) * (0.40 * edge + 0.30 * thread * thread * edge * shows) * (1.0 - 0.20 * float(i));
        shade += broad - 0.5;
    }
    vec3 hue = mix(uShaftColour, uWater / max(max(uWater.r, max(uWater.g, uWater.b)), 1e-3), 0.55);
    return medium * (0.20 * shade) + hue * light * (0.055 + 0.6 * dot(medium, vec3(0.3333)));
}
"""


def _put(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the ice sheet goes into a water text at a place it holds once: {old!r}")
    return text.replace(old, new)


def iced_water(fragment: str) -> str:
    """A water text (the backdrop's, or the bubbles' cube's) with the sheet over it. The ice looks up into the day by the open
    water's own surface: its waves are bent the more by the ice's ``lens``, and it is one sky and one sun."""
    fragment = _put(fragment, "vec3 waveletSurface(vec2 hit, vec3 medium, vec3 ray, float footprint) {\n", "vec3 waveletSurface(vec2 hit, vec2 lens, float waves, vec3 medium, vec3 ray, float footprint) {\n")
    fragment = _put(fragment, "    float near_ = dot(off, off) / area,", "    rise = rise * waves + lens; swell *= waves; curve *= waves;\n    float near_ = dot(off, off) / area,")
    fragment = _put(fragment, "distance_ * (0.17 + 0.034 * distance_)", "distance_ * SHEET_FAR.x + distance_ * distance_ * SHEET_FAR.y")
    fragment = _put(fragment, "// Wavelets under the far sun:", "vec3 waveletSurface(vec2 hit, vec3 medium, vec3 ray, float footprint) { return waveletSurface(hit, vec2(0.0), 1.0, medium, ray, footprint); }\n// Wavelets under the far sun:")
    veils = fragment[fragment.index("    if (uVeils > 0.0) {"):fragment.index("    if (uFloor.x > 0.0")]
    fragment = _put(fragment, veils, "    if (uVeils > 0.0) colour += currents(ray, rayOrigin, basinMedium(ray, 0.0)) * uVeils * (1.0 - overhead) * uLightStrength * (0.55 + 3.0 * min(shafts, 1.2));       // the folds are lit where shafts stand among them\n")
    fragment = _put(fragment, "    vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);\n",
                    "    vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);\n    float overhead = smoothstep(0.30, 0.55, ray.y);      // the surface and its ice hide what flows behind them\n")
    fragment = _put(fragment, "vec3 basinWater(vec3 ray, vec3 rayOrigin, float detail, float shafts) {",
                    _SHEET_PLACE_GLSL + ICE_BODY_GLSL + _CURRENTS_GLSL + _SHEET_SEEN_GLSL + "vec3 openWater(vec3 ray, vec3 rayOrigin, float detail, float shafts, out vec4 ice) {\n    ice = vec4(0.0);")
    fragment = _put(fragment, "    if (ray.y <= 0.015) return medium;\n",
                    "    if (ray.y <= 0.015) return medium;\n    // The rays are added before the surface once: what stands between it and the eye is the water alone, and little of them.\n    medium = mix((0.90 - 0.55 * sunward(ray, uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - rayOrigin) : uSunBelow).y) * basinMedium(ray, 0.0), medium, mix(0.10, 1.0, smoothstep(0.24, 0.0, ray.y)));\n    ice = sheetSeen(ray, rayOrigin, distance_, footprint, medium);\n    if (ice.a >= 1.0) return ice.rgb;\n")
    end = "vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65), medium);         // toward grey, as the kelp is seen\n}\n"
    return _put(fragment, end, end + """vec3 basinWater(vec3 ray, vec3 rayOrigin, float detail, float shafts) {
    vec4 ice;
    vec3 water = openWater(ray, rayOrigin, detail, shafts, ice);
    // The less ice there is, the less of a ceiling: the water's own surface again.
    float cover = ice_now.w * (1.0 - clamp(ice_sheet.x / SHEET_NONE, 0.0, 1.0));
    // Straight up one sees the sky through a gap, broken by the waves in it.
    if (ice.a < 1.0 && cover > 0.0 && ray.y > 0.40 && uLightPlace.w > 0.0) {
        float away = (uSurfaceY - rayOrigin.y) / ray.y;
        vec2 there = rayOrigin.xz + ray.xz * away;
        vec3 lobe = sunward(ray, normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - rayOrigin)), day = normalize(vec3(uLightPlace.x - there.x, uLightPlace.y - uSurfaceY, uLightPlace.z - there.y));
        water += (0.16 + 0.60 * lobe.x + 0.60 * lobe.y) * LENS * 0.8 * smoothstep(0.55, 0.95, cover) * smoothstep(0.40, 0.62, ray.y) * uSurfaceGain * vec3(0.42, 0.86, 1.0) * dayThrough(ray, waveletNormal(there, uSurfaceTravel, 0.004 * away), day, WATER_ROUGH);
    }
    // The gaps in the water's own colour; the water before one and below the horizon is as it is without ice.
    vec3 seen = mix(water * mix(vec3(1.0), vec3(0.74, 0.97, 1.0), smoothstep(0.04, 0.22, ray.y)), ice.rgb, ice.a);
    // One sun: its light in the water before it, over ice and gap alike; its heart is what the surface and the ice let through.
    if (uLightPlace.w > 0.0) {
        float off = 1.0 - dot(ray, normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - rayOrigin));
        // Its own sharp disc only where an opening goes by before it (through ice: ``sheetSeen``).
        seen += uSurfaceGain * (mix(uSkyTint, vec3(1.0), 0.75) * (1.0 - ice.a) * (0.18 * exp(-off * 260.0) + 1.5 * exp(-off * 1500.0) + 6.0 * exp(-off * 9000.0)) + uShaftColour * (0.05 * exp(-off * 420.0) + 0.04 * exp(-off * 60.0)));
    }
    if (ray.y <= 0.0) return mix(seen, water, 0.92 * cover);                 // as the far ceiling ends, so no line lies between them
    // Near the sun the open water between the slabs is the brightest there is. Farther and farther off slabs and water run
    // together into one soft ceiling, lit as the sheet is over a wide place there, and that goes over into the water.
    float s = (uSurfaceY - rayOrigin.y) / max(ray.y, 0.015), off = smoothstep(24.0, 78.0, s);
    vec3 toSun = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - rayOrigin) : uSunBelow, lobe = sunward(ray, toSun), day = mix(uSkyTint, vec3(1.0), 0.55) * uSurfaceGain;
    if (ice.a < 1.0 && uLightPlace.w > 0.0) {
        vec2 there = rayOrigin.xz + ray.xz * s;
        float wide = s * 0.0012 / max(ray.y, 0.05);
        seen += (1.0 - ice.a) * cover * 0.40 * basinMedium(ray, 0.0) * smoothstep(0.02, 0.15, ray.y);
        // An opening is where the day comes in: never darker than the ice round it.
        seen += (1.0 - ice.a) * smoothstep(0.45, 0.95, cover) * uSurfaceGain * mix(0.45, 0.90, lobe.x) * dayOver(there, lobe) * vec3(0.45, 0.88, 1.0) * (1.0 - off) * clamp(0.80 + 1.5 * dot(waveletNormal(there, uSurfaceTravel, wide).xz, normalize(toSun.xz + 1e-4)), 0.45, 2.2);
        seen += (1.0 - ice.a) * cover * uSurfaceGain * vec3(0.84, 0.97, 1.0) * BLAZE * 1.2 * (0.06 + 0.94 * exp(-dot(there - uLightPlace.xz, there - uLightPlace.xz) / 60.0)) * sunBlaze(there, waveletNormal(there, uSurfaceTravel, wide).xz, wide);
    }
    seen += (1.0 - ice.a) * day * vec3(0.72, 0.96, 1.0) * 0.05 * lobe.x * (1.0 - off) * smoothstep(0.02, 0.15, ray.y) * cover;
    if (off > 0.0) {
        float wide = sheetLight(rayOrigin.xz + ray.xz * min(s, 60.0)).b;
        vec3 medium = mix((0.90 - 0.55 * lobe.y) * basinMedium(ray, 0.0), basinMedium(ray, shafts), mix(0.10, 1.0, smoothstep(0.24, 0.0, ray.y))), far = day * vec3(0.30, 0.62, 0.72) * wide * wide * (0.42 + 1.2 * lobe.x + 1.1 * lobe.y) * smoothstep(0.0, 0.16, ray.y);
        seen = mix(seen, medium + far * exp(-0.045 * s), 0.92 * off * cover);
    }
    return seen;
}
""")


def iced_shafts(fragment: str) -> str:
    """The shafts' text with the light let through by the sheet, under a light with a place and the far sun."""
    fragment = _put(fragment, "        FragColor = vec4(placedShafts(ray, rayOrigin) * murk *", "        FragColor = vec4(iceShafts(ray, rayOrigin) * murk *")
    fragment = _put(fragment, "const float SCENE_SIDE_SCATTER", _COLUMNS_GLSL + "const float SCENE_SIDE_SCATTER")
    fragment = _put(fragment, "const int PLACED_LINES = 72;", _SHEET_PLACE_GLSL + _SHEET_OPEN_GLSL + "const int PLACED_LINES = 72;")
    sunlit = "sheetOpen(p.xz + uSunBelow.xz / max(uSunBelow.y, 0.2) * (uShaftY - p.y), uShaftY - p.y)"
    fragment = _put(fragment, "        float extent = sceneLightSupport(p);\n", f"        float extent = sceneLightSupport(p);\n        if (extent > 0.0) extent *= {sunlit};\n")
    return _put(fragment, "        sum += acceptedBeamExtent(p) * shaftPattern(", f"        sum += {sunlit} * acceptedBeamExtent(p) * shaftPattern(")


__all__ = ["LIGHT_BINDING", "LIGHT_IMAGE", "LIGHT_PARTS", "LIGHT_SAMPLER", "LIGHT_SIDE", "SHEET_BINDING", "SHEET_COMPUTE", "SHEET_DEEP", "SHEET_IMAGE", "SHEET_INNER", "SHEET_LIGHT_COMPUTE", "SHEET_MEMBERS", "SHEET_PACE", "SHEET_PARTS", "SHEET_SAMPLER", "SHEET_SIDE",
           "SHEET_SPAN", "SKIN_COMPUTE", "SKIN_IMAGE", "SKIN_PARTS", "SKIN_SAMPLER", "SKIN_SIDE", "iced_shafts", "iced_water"]
