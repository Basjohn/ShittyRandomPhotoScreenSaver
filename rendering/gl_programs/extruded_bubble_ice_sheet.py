"""Extruded Bubble's ice sheet (N6.8): broken floes on the water, seen from below, with one large gap where the light comes in.

The sheet is one map of a square of the surface, ``SHEET_SPAN`` units a side and the same again beyond it, made once on the
GPU, a part a step (``core.extruded_ice``): how far inside a floe a place is (below 0: how far out in open water), the small
worn hollows of its underside, the threads of light between them, how deep the floe lies. The floes are long, thin plates that
lie closely side by side, some deeper than others, with cracks between them. The map lies in the world with its one large gap
round the light's own place, so it holds still as the camera moves and follows the light when that is moved.

``iced_water`` puts it into a water text. Where a view ray would meet the surface it first crosses the depth the ice hangs
down: marched there, it meets an underside or the wall of a gap, and past them all the open water that is drawn without ice.
``iced_shafts`` lets the light's rays through by the same map: a ray stands under a gap or is dimmed. It also leans them the
way Light Source to End runs, where they would hang straight down from a fixed place.

Ice Sheet moves where a floe ends, so the floes grow out of the water and shrink again, and nothing is made anew for it.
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
#: back, how far the deepest ice hangs, how far the rays lean along x and z for each unit down).
SHEET_MEMBERS = ("vec4 ice_now;", "vec4 ice_sheet;")
#: How far the thickest floe hangs into the water, and how far inside a floe the innermost place is (units).
SHEET_DEEP, SHEET_INNER = 0.62, 2.4

#: The way the plates run, as the world's x lies in the map: away from the home view to its right, so that seen from below
#: they come down toward the light.
SHEET_ALONG = (0.50, 0.866)

SHEET_COMPUTE = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform writeonly image2D uSheetOut;
layout(std140, binding = 0) uniform SheetWork {{ uvec4 u_srpss_compute; }};
const int BAND = {SHEET_SIDE // SHEET_PARTS}, PARTS = {SHEET_PARTS};
const float SPAN = {SHEET_SPAN:.1f};
const vec2 SHEET_ALONG = vec2({SHEET_ALONG[0]}, {SHEET_ALONG[1]});       // the world's x, in the map
""" + SCENE3D_SKY_GLSL + """
// All of it goes round with the square: a lattice of ``n`` cells a side.
float chance(ivec2 c, int n, uint seed) { return skyLattice2(((c % n) + n) % n, seed); }
float sway(vec2 uv, int n, uint seed) {
    vec2 p = uv * float(n), cell = floor(p), f = p - cell, u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    ivec2 a = ivec2(cell);
    return mix(mix(chance(a, n, seed), chance(a + ivec2(1, 0), n, seed), u.x), mix(chance(a + ivec2(0, 1), n, seed), chance(a + 1, n, seed), u.x), u.y);
}
vec2 swayed(vec2 uv, int n, uint seed) { return vec2(sway(uv, n, seed), sway(uv, n, seed + 1u)) * 2.0 - 1.0; }
// Worn hollows, one round each of points strewn one a cell, each leaning its own way (how high the underside stands there, how
// far off the ridge to the next hollow is; both in cells). ``n``: cells along the square's two sides.
vec2 hollows(vec2 uv, ivec2 n, uint seed) {
    vec2 p = uv * vec2(n), near = vec2(0.0);
    ivec2 home = ivec2(floor(p)), whose = home;
    float best = 9.0, next = 9.0;
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 c = home + ivec2(i, j), w = ((c % n) + n) % n;
        vec2 off = p - vec2(c) - 0.5 - 0.42 * (vec2(skyLattice2(w, seed), skyLattice2(w, seed + 1u)) * 2.0 - 1.0);
        float d = length(off);
        if (d < best) { next = best; best = d; near = off; whose = w; } else next = min(next, d);
    }
    vec2 lean = vec2(skyLattice2(whose, seed + 2u), skyLattice2(whose, seed + 3u)) * 2.0 - 1.0;
    return vec2(0.95 * best * best + 0.55 * dot(near, lean), next - best);
}
float softMin(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
// The floes: long plates, a plate a cell, about ``LONG`` times as long as wide. (How far inside one, its chance.)
const ivec2 PLATES = ivec2(4, 13);
const float LONG = SPAN / float(PLATES.x) / (SPAN / float(PLATES.y));
vec2 floes(vec2 at) {
    vec2 p = at / (SPAN / float(PLATES.y)) * vec2(1.0 / LONG, 1.0);
    vec2 points[25];
    ivec2 cells[25];
    ivec2 home = ivec2(floor(p));
    for (int k = 0; k < 25; ++k) {
        ivec2 c = home + ivec2(k % 5 - 2, k / 5 - 2), w = ((c % PLATES) + PLATES) % PLATES;
        points[k] = vec2(c) + 0.5 + 0.40 * (vec2(skyLattice2(w, 611u), skyLattice2(w, 612u)) * 2.0 - 1.0);
        cells[k] = w;
    }
    vec2 best = vec2(-9.0, 0.0);
    for (int i = 0; i < 25; ++i) {
        float own = 9.0;
        for (int j = 0; j < 25; ++j) {
            if (i == j) continue;
            vec2 way = points[j] - points[i];
            float apart = length(way), wide = skyLattice2(cells[i] + cells[j], 617u);
            vec2 facing = way / apart;
            // From cells to units across this seam. Nearly all seams are cracks, a few of them leads.
            float across = (SPAN / float(PLATES.y)) / length(facing * vec2(1.0 / LONG, 1.0));
            own = softMin(own, dot(0.5 * (points[i] + points[j]) - p, facing) * across - 0.05 - 1.25 * wide * wide * wide, 0.35);
        }
        if (own > best.x) best = vec2(own, skyLattice2(cells[i], 619u));
    }
    return best;
}
void place(ivec2 texel) {
    vec2 uv = (vec2(texel) + 0.5) / vec2(imageSize(uSheetOut)), at = uv * SPAN, off = at - 0.5 * SPAN;
    vec2 torn = at + vec2(1.9, 1.1) * swayed(uv, 8, 631u) + vec2(0.95, 0.70) * swayed(uv, 26, 633u) + vec2(0.42, 0.34) * swayed(uv, 74, 635u) + 0.16 * swayed(uv, 190, 637u);
    vec2 floe = floes(torn), from = torn - 0.5 * SPAN;
    // One large gap round the light, longer the way the plates run; and open water on the side away from the light.
    float gap = (length(from / vec2(6.6, 2.9)) - 1.0) * 2.9, east = dot(off, SHEET_ALONG);
    float field = softMin(softMin(floe.x, gap, 0.5), east + 15.0 + 5.0 * (sway(uv, 7, 621u) - 0.5), 0.5);
    // The underside: hollows in hollows, longer the way the plates run, which is the way it is seen along.
    vec2 bent = uv + (0.24 * swayed(uv, 41, 641u) + 0.09 * swayed(uv, 120, 643u)) / SPAN;
    vec2 large = hollows(bent, ivec2(25, 48), 645u), small = hollows(bent + 0.11, ivec2(68, 122), 655u), least = hollows(bent + 0.23, ivec2(180, 290), 665u);
    float relief = 0.50 + 0.42 * large.x + 0.20 * small.x + 0.075 * least.x;
    // The threads: the ridges between the hollows, whole in some places and gone in others.
    float shown = smoothstep(0.30, 0.72, sway(uv, 47, 681u)), finer = smoothstep(0.42, 0.80, sway(uv, 63, 683u));
    float net = max(exp(-15.0 * large.y) * (0.25 + 0.75 * shown), 0.75 * exp(-10.0 * small.y) * finer);
    imageStore(uSheetOut, texel, vec4(field, relief, net, mix(0.35, 1.0, floe.y)));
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
const float SHEET_SPAN = {SHEET_SPAN:.1f};
const vec2 SHEET_ALONG = vec2({SHEET_ALONG[0]}, {SHEET_ALONG[1]});
""" + """
// The large gap: round the light's own place, or where the far sun stands from the middle of the water.
vec2 sheetMiddle() {
    return uLightPlace.w > 0.0 ? uLightPlace.xz : uWorldCenter.xz + uSunBelow.xz / max(uSunBelow.y, 0.35) * (uSurfaceY - uWorldCenter.y);
}
vec4 sheetAt(vec2 place) {
    vec2 from = (place - sheetMiddle()) / SHEET_SPAN;
    vec2 in_ = vec2(dot(from, vec2(SHEET_ALONG.x, -SHEET_ALONG.y)), dot(from, SHEET_ALONG.yx));
    vec4 map = textureLod(uSheetMap, in_ + 0.5, 0.0);
    // The map holds one sheet: past its edge is open water, not the next floes over.
    map.x = min(map.x, (0.46 - max(abs(in_.x), abs(in_.y))) * SHEET_SPAN + 2.0 * (map.w - 0.5));
    map.x -= ice_sheet.x + 5.0 * (1.0 - ice_now.w);
    return map;
}
"""

_SHEET_SEEN_GLSL = """
// How far the ice hangs down at a place: a plate as deep as it lies, its edge worn round.
float sheetHangs(vec4 map) {
    return map.x <= 0.0 ? 0.0 : ice_sheet.y * map.w * (1.0 - exp(-5.0 * map.x)) * (0.86 + 0.28 * map.y);
}
// The ice a view ray meets before the surface (its light, how much of the pixel it takes).
vec4 sheetSeen(vec3 ray, vec3 from, float whole, float footprint, vec3 medium) {
    float level = length(ray.xz), s = max((uSurfaceY - ice_sheet.y - from.y) / ray.y, 0.05), before = s;
    if (whole > 90.0) return vec4(0.0);
    float finest = max((whole - s) / 60.0, 0.015);
    vec4 map = vec4(0.0);
    bool met = false;
    for (int i = 0; i < 26 && s < whole; ++i) {
        map = sheetAt(from.xz + ray.xz * s);
        float clear = uSurfaceY - (from.y + ray.y * s) - sheetHangs(map);
        if (clear < 0.0) { met = true; break; }
        before = s;
        // As far as no ice can be: the underside is only so steep, and in open water none is nearer than the next floe's edge.
        s += max(max(finest, clear / (ray.y + 1.6 * level)), -map.x * 0.75 / max(level, 0.05));
    }
    if (!met) {
        s = whole;
        map = sheetAt(from.xz + ray.xz * s);
        if (sheetHangs(map) <= 0.0) return vec4(0.0);
    }
    for (int i = 0; i < 5; ++i) {
        float half_ = 0.5 * (before + s);
        vec4 there = sheetAt(from.xz + ray.xz * half_);
        if (uSurfaceY - (from.y + ray.y * half_) < sheetHangs(there)) { s = half_; map = there; } else before = half_;
    }
    vec2 at = from.xz + ray.xz * s;
    float e = max(0.026, 0.7 * footprint), hangs = sheetHangs(map);
    // The hollows go on round the edge and up the floe's side: they are read aslant by the depth, or they would hang there in stripes.
    vec2 worn = at + vec2(1.5, -1.1) * (hangs - ice_sheet.y);
    vec4 skin = sheetAt(worn), px = sheetAt(worn + vec2(e, 0.0)), nx = sheetAt(worn - vec2(e, 0.0)), pz = sheetAt(worn + vec2(0.0, e)), nz = sheetAt(worn - vec2(0.0, e));
    vec2 slope = vec2(px.y - nx.y, pz.y - nz.y) / (2.0 * e);
    // Where the sun stands, as the eye sees its gap; how much of it there is over the ice here.
    vec3 toSun = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - from) : uSunBelow;
    float away = distance(sheetMiddle(), at), sunlit = uLightPlace.w > 0.0 ? 0.10 + 1.0 * exp(-away * away / 60.0) + 0.45 * exp(-away / 9.0) : 0.6;
    vec3 sun = mix(uSkyTint, vec3(1.0), 0.86) * sunlit;
    float music = 0.80 + 0.20 * ice_now.x + 0.10 * ice_now.y;
    // The body: the dark of the water, darkest in the hollows, blue where light has come down through it.
    float hollow = smoothstep(0.40, 0.88, skin.y), side = 1.0 - smoothstep(0.05, 0.45, map.x);
    vec3 light = medium * mix(0.16, 0.70, hollow) + sun * iceThrough(1.3 + 1.2 * hangs + 1.2 * (1.0 - hollow)) * mix(0.05, 0.50, hollow * hollow);
    // Its light: the facets that send the sun on, the ridges between them, the rim.
    light += sun * iceThrough(0.20) * iceGlint(ray, 0.62 * vec3(slope.x, 0.0, slope.y), toSun) * music * (1.0 - 0.5 * side);
    light += sun * iceThread(1.0 - skin.z, 0.72) * 1.15 * music;
    float rim = exp(-pow(map.x / max(0.045, 1.2 * footprint), 2.0));
    light += (sun * 1.0 + medium * 0.6) * rim * (0.25 + 0.75 * smoothstep(0.35, 0.65, skin.y));
    float distance_ = uLightPlace.w > 0.0 ? s * (0.06 + 0.014 * s) : s;
    // Far off its pattern is finer than a pixel, and the water has all but hidden it.
    float seen = clamp(map.x / (1.5 * footprint), 0.0, 1.0) * (1.0 - smoothstep(38.0, 62.0, s));
    return vec4(waterMedium(light * uSurfaceGain, distance_, mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), uLightPlace.w > 0.0 ? 0.65 : 0.0), medium), seen);
}
"""

_SHEET_OPEN_GLSL = """
// How much of the light that comes down through a place of the surface arrives below it: all under a gap, softer the deeper.
float sheetOpen(vec2 place, float below) {
    float edge = 0.25 + 0.045 * max(below, 0.0);
    return mix(0.10, 1.0, smoothstep(edge, -edge, sheetAt(place).x));
}
#ifdef KELP_LIGHT_GRID
vec2 iceLean() { return vec2(0.0); }             // the kelp's shade is laid under a light straight over it
#else
vec2 iceLean() { return ice_sheet.zw; }
#endif
// Where the leaning rays meet, over the light's own place.
vec3 raysMeet() { return uLightPlace.xyz + vec3(iceLean().x, 0.0, iceLean().y) * max(uLightPlace.y - uShaftY, 0.5); }
"""


def _put(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the ice sheet goes into a water text at a place it holds once: {old!r}")
    return text.replace(old, new)


def iced_water(fragment: str) -> str:
    """A water text (the backdrop's, or the bubbles' cube's) with the sheet over it."""
    fragment = _put(fragment, "vec3 basinWater(vec3 ray, vec3 rayOrigin, float detail, float shafts) {",
                    _SHEET_PLACE_GLSL + ICE_BODY_GLSL + _SHEET_SEEN_GLSL + "vec3 openWater(vec3 ray, vec3 rayOrigin, float detail, float shafts, out vec4 ice) {\n    ice = vec4(0.0);")
    fragment = _put(fragment, "    if (ray.y <= 0.015) return medium;\n",
                    "    if (ray.y <= 0.015) return medium;\n    ice = sheetSeen(ray, rayOrigin, distance_, footprint, medium);\n    if (ice.a >= 1.0) return ice.rgb;\n")
    end = "vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65), medium);         // toward grey, as the kelp is seen\n}\n"
    return _put(fragment, end, end + """vec3 basinWater(vec3 ray, vec3 rayOrigin, float detail, float shafts) {
    vec4 ice;
    vec3 water = openWater(ray, rayOrigin, detail, shafts, ice);
    return mix(water, ice.rgb, ice.a);
}
""")


def iced_shafts(fragment: str) -> str:
    """The shafts' text with the light let through by the sheet's gaps, under a light with a place and the far sun."""
    placed = "sheetOpen(raysMeet().xz + (p.xz - raysMeet().xz) * (uLightPlace.y - uShaftY) / max(uLightPlace.y - p.y, 0.5), uShaftY - p.y)"
    fragment = _put(fragment, "const int PLACED_LINES = 72;", _SHEET_PLACE_GLSL + _SHEET_OPEN_GLSL + "const int PLACED_LINES = 72;")
    fragment = _put(fragment, "float placedArrives(vec3 p) { return 1.0; }", f"float placedArrives(vec3 p) {{ return {placed}; }}")
    fragment = _put(fragment, "float placedArrives(vec3 p) { return textureLod(uKelpShade, shadeAt(p, uLightPlace.xyz), 0.0).r; }",
                    f"float placedArrives(vec3 p) {{ return textureLod(uKelpShade, shadeAt(p, uLightPlace.xyz), 0.0).r * {placed}; }}")
    for old, new in (("vec2 q = (p.xz - uLightPlace.xz) * rise / ((rise + below) * uLightPlace.w);", "vec2 q = (p.xz + iceLean() * below - uLightPlace.xz) * rise / ((rise + below) * uLightPlace.w);"),
                     ("vec3 from = rayOrigin - uLightPlace.xyz;", "vec3 from = rayOrigin - raysMeet();"),
                     ("normalize(vec3(cos(turn) * ring, -rise, sin(turn) * ring));", "normalize(vec3(cos(turn) * ring - iceLean().x * rise, -rise, sin(turn) * ring - iceLean().y * rise));"),
                     ("placedArrives(uLightPlace.xyz + along * down)", "placedArrives(raysMeet() + along * down)")):
        fragment = _put(fragment, old, new)
    sunlit = "sheetOpen(p.xz + uSunBelow.xz / max(uSunBelow.y, 0.2) * (uShaftY - p.y), uShaftY - p.y)"
    fragment = _put(fragment, "        float extent = sceneLightSupport(p);\n", f"        float extent = sceneLightSupport(p);\n        if (extent > 0.0) extent *= {sunlit};\n")
    return _put(fragment, "        sum += acceptedBeamExtent(p) * shaftPattern(", f"        sum += {sunlit} * acceptedBeamExtent(p) * shaftPattern(")


__all__ = ["SHEET_BINDING", "SHEET_COMPUTE", "SHEET_DEEP", "SHEET_IMAGE", "SHEET_INNER", "SHEET_MEMBERS", "SHEET_PARTS", "SHEET_SAMPLER", "SHEET_SIDE",
           "SHEET_SPAN", "iced_shafts", "iced_water"]
