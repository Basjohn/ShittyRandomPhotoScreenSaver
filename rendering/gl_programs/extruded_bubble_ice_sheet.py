"""Extruded Bubble's ice sheet (N6.8): broken floes on the water, seen from below, with one large gap where the light comes in.

The sheet is one map of a square of the surface, ``SHEET_SPAN`` units a side and the same again beyond it, made once on the
GPU, a part a step (``core.extruded_ice``): how far inside a floe a place is (below 0: how far out in open water), the small
swells and worn hollows of its underside, the threads of light and the cracks in it, how deep the floe lies. The floes are
slabs of three sizes, a few very large, with broken edges and dark water between them, the large ones the deepest. The map lies in the world with its one large gap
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
// Slabs of one size: a many-sided slab round each of points strewn one a cell of ``wide`` units, ``apart`` of them left out,
// each drawn back from its neighbours by a chance of its own, so there is dark water between them. (How far inside one in
// units, its chance.) They are ``LONG`` times as long as wide.
const float LONG = 1.55;
vec2 slabs(vec2 at, int n, float apart, vec2 back, uint seed) {
    ivec2 of = ivec2(max(int(float(n) / LONG + 0.5), 1), n);
    vec2 p = at / SPAN * vec2(of);                         // whole cells a side, so the sheet goes on past the map's edge
    ivec2 home = ivec2(floor(p));
    vec2 points[25];
    ivec2 cells[25];
    for (int k = 0; k < 25; ++k) {
        ivec2 c = home + ivec2(k % 5 - 2, k / 5 - 2), w = ((c % of) + of) % of;
        points[k] = vec2(c) + 0.5 + 0.44 * (vec2(skyLattice2(w, seed), skyLattice2(w, seed + 1u)) * 2.0 - 1.0);
        cells[k] = w;
    }
    vec2 best = vec2(-9.0, 0.0);
    for (int i = 0; i < 25; ++i) {
        if (skyLattice2(cells[i], seed + 2u) < apart) continue;
        float own = 9.0, shrunk = mix(back.x, back.y, skyLattice2(cells[i], seed + 3u));
        for (int j = 0; j < 25; ++j) {
            if (i == j) continue;
            vec2 way = points[j] - points[i], facing = normalize(way);
            own = min(own, dot(0.5 * (points[i] + points[j]) - p, facing) * SPAN / length(facing * vec2(of)) - shrunk);
        }
        if (own > best.x) best = vec2(own, skyLattice2(cells[i], seed + 4u));
    }
    return best;
}
// How far a break bites into an edge: sharp notches between worn teeth.
float bite(vec2 uv, int n, uint seed) { return 1.0 - abs(2.0 * sway(uv, n, seed) - 1.0); }
void place(ivec2 texel) {
    vec2 uv = (vec2(texel) + 0.5) / vec2(imageSize(uSheetOut)), at = uv * SPAN;
    vec2 torn = at + vec2(1.10, 0.80) * swayed(uv, 9, 631u) + 0.42 * swayed(uv, 27, 633u) + 0.20 * swayed(uv, 78, 635u) + 0.07 * swayed(uv, 200, 637u);
    // A few very large slabs, more of a third of their size, and brash in the water between.
    vec2 great = slabs(torn, 7, 0.24, vec2(0.15, 0.80), 611u), middling = slabs(torn + 3.1, 18, 0.22, vec2(0.10, 0.50), 621u), brash = slabs(torn + 7.7, 46, 0.30, vec2(0.05, 0.20), 641u);
    // A slab lies right before the sun, with a narrow lead round it: its light comes through that slab and past its edges.
    vec2 from = torn - 0.5 * SPAN;
    float over = 3.1 - max(length(from * vec2(0.62, 1.0)), 1.12 * abs(dot(from, vec2(0.35, 0.80)))), gap = (length((from - vec2(0.5, 0.2)) / vec2(5.6, 3.8)) - 1.0) * 3.8;
    great.x = min(great.x, gap);
    middling.x = min(min(middling.x, -great.x - 0.30), gap + 0.75);
    brash.x = min(min(brash.x, -max(great.x, middling.x) - 0.12), gap + 1.0);
    if (over > middling.x) middling = vec2(over, 1.0);
    float broken = 0.46 * bite(uv, 23, 661u) + 0.12 * bite(uv, 71, 663u) + 0.07 * bite(uv, 210, 665u);
    vec2 floe = great.x - broken > -0.02 ? vec2(great.x - broken, mix(0.62, 1.0, great.y)) : middling.x - 0.8 * broken > -0.02 ? vec2(middling.x - 0.8 * broken, mix(0.30, 0.62, middling.y))
              : vec2(brash.x - 0.25 * broken, mix(0.12, 0.26, brash.y));
    floe.x = max(floe.x, max(great.x, middling.x) - broken);
    // The underside is calm: long low swells, worn hollows in some places, and hardly a grain.
    vec2 bent = uv + 0.30 * swayed(uv, 41, 671u) / SPAN;
    vec2 worn = hollows(bent, ivec2(26, 40), 675u), small = hollows(bent + 0.11, ivec2(66, 104), 677u);
    float shown = smoothstep(0.36, 0.66, sway(uv, 19, 681u));
    float relief = 0.50 + 0.46 * (sway(uv, 17, 691u) - 0.5) + 0.15 * (sway(uv, 46, 693u) - 0.5) + shown * (0.17 * worn.x + 0.05 * small.x) + 0.030 * (sway(uv, 150, 697u) - 0.5) + 0.018 * (sway(uv, 330, 695u) - 0.5);
    // Threads of light where the hollows meet, in those places only; and a few long cracks, each a line of its own.
    float net = shown * max(exp(-13.0 * worn.y), 0.55 * exp(-9.0 * small.y));
    float crack = 9.0;
    for (int k = 0; k < 2; ++k) {
        float line = abs(sway(uv + 0.0012 * swayed(uv, 90, 701u), 7 + 4 * k, 703u + uint(k)) - 0.5) * SPAN / float(7 + 4 * k) * 0.55;
        crack = min(crack, line + 0.10 * smoothstep(0.45, 0.30, sway(uv, 13, 707u + uint(k))));
    }
    net = max(net, 0.85 * exp(-pow(crack / 0.020, 2.0)));
    imageStore(uSheetOut, texel, vec4(floe.x, relief, net, floe.y));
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
    map.x -= ice_sheet.x + 5.0 * (1.0 - ice_now.w);
    return map;
}
"""

_SHEET_SEEN_GLSL = """
// How far the ice hangs down at a place: a slab as deep as it lies, with a broken, sloping side.
float sheetHangs(vec4 map) {
    if (map.x <= 0.0) return 0.0;
    float in_ = 1.0 - min(map.x / ((0.10 + 0.44 * map.w) * (0.45 + 1.1 * map.y)), 1.0);
    return ice_sheet.y * map.w * (0.10 + 0.90 * (1.0 - in_ * in_)) * (0.80 + 0.40 * map.y);
}
// The ice a view ray meets before the surface (its light, how much of the pixel it takes).
vec4 sheetSeen(vec3 ray, vec3 from, float whole, float footprint, vec3 medium) {
    float level = length(ray.xz), s = max((uSurfaceY - ice_sheet.y - from.y) / ray.y, 0.05), before = s;
    if (whole > 90.0) return vec4(0.0);
    float finest = max((whole - s) / 34.0, 0.015);
    vec4 map = vec4(0.0);
    bool met = false;
    for (int i = 0; i < 40 && s < whole; ++i) {
        map = sheetAt(from.xz + ray.xz * s);
        float clear = uSurfaceY - (from.y + ray.y * s) - sheetHangs(map);
        if (clear < 0.0) { met = true; break; }
        before = s;
        // As far as no ice can be: the underside is only so steep, and in open water none is nearer than the next floe's edge.
        s += max(max(finest, clear / (ray.y + 1.6 * level)), -map.x * 0.70 / max(level, 0.05));
    }
    if (!met) {
        s = whole;
        map = sheetAt(from.xz + ray.xz * s);
        if (sheetHangs(map) <= 0.0) return vec4(0.0);
    }
    for (int i = 0; i < 6; ++i) {
        float half_ = 0.5 * (before + s);
        vec4 there = sheetAt(from.xz + ray.xz * half_);
        if (uSurfaceY - (from.y + ray.y * half_) < sheetHangs(there)) { s = half_; map = there; } else before = half_;
    }
    vec2 at = from.xz + ray.xz * s;
    float e = max(0.030, 0.7 * footprint), hangs = uSurfaceY - (from.y + ray.y * s);
    // The slab's own form (its side, its swells), and how deep it is here.
    vec4 px = sheetAt(at + vec2(e, 0.0)), nx = sheetAt(at - vec2(e, 0.0)), pz = sheetAt(at + vec2(0.0, e)), nz = sheetAt(at - vec2(0.0, e));
    vec2 slope = vec2(sheetHangs(px) - sheetHangs(nx), sheetHangs(pz) - sheetHangs(nz)) / (2.0 * e);
    vec3 n = -normalize(vec3(slope.x, 1.0, slope.y));
    float side = smoothstep(0.30, 0.95, length(slope)), deep = ice_sheet.y * map.w;
    // Its side is broken ice, cloudy all through it: read where it is in the water, or it would hang there in stripes.
    vec3 broken = vec3(at.x, 1.6 * hangs, at.y);
    float rough = skyNoise3(broken * 2.1, 951u) * 0.6 + skyNoise3(broken * 5.7, 953u) * 0.4;
    // Where the sun stands, as the eye sees its gap; how much of it there is over the ice here.
    vec3 toSun = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - from) : uSunBelow;
    float away = distance(sheetMiddle(), at), sunlit = uLightPlace.w > 0.0 ? 0.17 + 0.95 * exp(-away * away / 70.0) + 0.55 * exp(-away / 11.0) : 0.6;
    vec3 sun = mix(uSkyTint, vec3(1.0), 0.86) * sunlit, toward = uLightPlace.w > 0.0 ? normalize(vec3(sheetMiddle() - at, 0.0).xzy + vec3(0.0, 0.8, 0.0)) : uSunBelow;
    float music = 0.80 + 0.20 * ice_now.x + 0.10 * ice_now.y;
    // The underside: daylight that has come down through the slab, the bluer and darker the deeper it is, cloudier in some
    // places; light creeps in from the edges. Its swells stand a little apart by how they are turned to the sun.
    float cloudy = smoothstep(0.25, 0.80, map.y), edge = exp(-map.x * 1.5), lean = 0.5 + 0.5 * clamp(dot(slope, toward.xz) * 1.6, -1.0, 1.0);
    vec3 under = medium * 0.35 + sun * vec3(0.90, 1.08, 0.94) * iceThrough(0.35 + 2.6 * hangs * (1.0 - 0.45 * edge)) * (0.14 + 0.30 * cloudy + 0.30 * edge) * mix(0.72, 1.35, lean);
    under += sun * iceThread(1.0 - map.z, 0.80) * (0.24 + 0.95 * smoothstep(0.35, 1.2, sunlit)) * music;
    // Right before the sun no swell sends it to the eye: what comes through there is the spread light below.
    float before_ = uLightPlace.w > 0.0 ? smoothstep(0.93, 0.985, dot(ray, toSun)) : 0.0;
    under += sun * iceThrough(0.25) * iceGlint(ray, 0.80 * vec3(slope.x, 0.0, slope.y), toSun) * music * 0.8 * (1.0 - before_);
    under *= 1.0 - 0.30 * before_;
    // The side: pale broken ice, lit from the gap where it is turned to it, light through its thin upper part elsewhere.
    float turned_ = clamp(dot(vec3(n.x, 0.25, n.z), toward) * 0.35 + 0.35, 0.0, 1.0), up = 1.0 - clamp(hangs / max(deep, 0.05), 0.0, 1.0);
    vec3 wall = medium * 0.40 + sun * mix(vec3(0.20, 0.62, 0.86), vec3(0.86, 0.97, 1.0), smoothstep(0.35, 0.95, turned_ * 0.6 + rough * 0.6)) * (0.02 + 0.46 * turned_ + 0.22 * up) * mix(0.45, 1.40, rough);
    vec3 light = mix(under, wall, side);
    // The sun behind it: the ice hides the disc and spreads its light, a wide white glow in the thin and cloudy places, blue in
    // the deep ones.
    float aim = uLightPlace.w > 0.0 ? max(dot(ray, toSun), 0.0) : 0.0, a4 = aim * aim * aim * aim, a32 = a4 * a4;
    a32 *= a32; a32 *= a32;
    float a128 = a32 * a32 * a32 * a32;
    light += mix(uSkyTint, vec3(1.0), 0.7) * iceThrough(0.10 + 1.9 * hangs) * (0.12 * a32 + 0.26 * a128 + 0.55 * a128 * a128 * a128 * a128) * mix(0.22, 1.35, mix(cloudy, rough, side));
    // Its heart, right before the disc: nearly white, softened by the ice and uneven with its clouds.
    float heart = a128 * a128 * a128 * a128; heart *= heart;
    light += mix(uSkyTint, vec3(1.0), 0.85) * uSurfaceGain * (0.62 * heart * heart + 0.30 * heart) * mix(0.70, 1.15, cloudy);
    // The broken rim, where the side turns under: bright, here and there more.
    float rim = 4.0 * side * (1.0 - side);
    light += sun * vec3(0.85, 0.96, 1.0) * rim * mix(0.10, 0.75, rough * rough) * music;
    float distance_ = uLightPlace.w > 0.0 ? s * (0.06 + 0.014 * s) : s;
    // Far off its pattern is finer than a pixel, and the water has all but hidden it.
    float seen = clamp(max(map.x, 0.02) / (1.5 * footprint), 0.0, 1.0) * (1.0 - smoothstep(38.0, 62.0, s));
    return vec4(waterMedium(light * uSurfaceGain, distance_, mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), uLightPlace.w > 0.0 ? 0.65 : 0.0), medium), seen);
}
"""

_SHEET_OPEN_GLSL = """
// How much of the light that comes down through a place of the surface arrives below it: all under a gap, softer the deeper.
float sheetOpen(vec2 place, float below) {
    float edge = 0.25 + 0.045 * max(below, 0.0);
    return mix(0.24, 1.0, smoothstep(edge, -edge, sheetAt(place).x));
}
#ifdef KELP_LIGHT_GRID
vec2 iceLean() { return vec2(0.0); }             // the kelp's shade is laid under a light straight over it
#else
vec2 iceLean() { return ice_sheet.zw; }
#endif
// Where the leaning rays meet, over the light's own place.
vec3 raysMeet() { return uLightPlace.xyz + vec3(iceLean().x, 0.0, iceLean().y) * max(uLightPlace.y - uShaftY, 0.5); }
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
        light += smoothstep(0.34, 0.78, broad) * (0.34 * edge * edge + 0.95 * thread * thread * (0.25 + edge) * shows) * (1.0 - 0.20 * float(i));
        shade += broad - 0.5;
    }
    vec3 hue = mix(uShaftColour, uWater / max(max(uWater.r, max(uWater.g, uWater.b)), 1e-3), 0.55);
    return medium * (0.42 * shade) + hue * light * (0.055 + 0.6 * dot(medium, vec3(0.3333)));
}
"""


def _put(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the ice sheet goes into a water text at a place it holds once: {old!r}")
    return text.replace(old, new)


def iced_water(fragment: str) -> str:
    """A water text (the backdrop's, or the bubbles' cube's) with the sheet over it."""
    veils = fragment[fragment.index("    if (uVeils > 0.0) {"):fragment.index("    if (uFloor.x > 0.0")]
    fragment = _put(fragment, veils, "    if (uVeils > 0.0) colour += currents(ray, rayOrigin, basinMedium(ray, 0.0)) * uVeils * (1.0 - overhead) * uLightStrength;\n")
    fragment = _put(fragment, "    vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);\n",
                    "    vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);\n    float overhead = smoothstep(0.30, 0.55, ray.y);      // the surface and its ice hide what flows behind them\n")
    fragment = _put(fragment, "vec3 basinWater(vec3 ray, vec3 rayOrigin, float detail, float shafts) {",
                    _SHEET_PLACE_GLSL + ICE_BODY_GLSL + _CURRENTS_GLSL + _SHEET_SEEN_GLSL + "vec3 openWater(vec3 ray, vec3 rayOrigin, float detail, float shafts, out vec4 ice) {\n    ice = vec4(0.0);")
    fragment = _put(fragment, "    if (ray.y <= 0.015) return medium;\n",
                    "    if (ray.y <= 0.015) return medium;\n    ice = sheetSeen(ray, rayOrigin, distance_, footprint, medium);\n    if (ice.a >= 1.0) return ice.rgb;\n")
    end = "vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65), medium);         // toward grey, as the kelp is seen\n}\n"
    return _put(fragment, end, end + """vec3 basinWater(vec3 ray, vec3 rayOrigin, float detail, float shafts) {
    vec4 ice;
    vec3 water = openWater(ray, rayOrigin, detail, shafts, ice);
    // One hot sun, bare only where water lies between the slabs before it; the ice spreads its light (``sheetSeen``).
    if (uLightPlace.w > 0.0) {
        float aim = max(dot(ray, normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - rayOrigin)), 0.0), a4 = aim * aim * aim * aim, a32 = a4 * a4, glare;
        a32 *= a32; a32 *= a32; glare = a32 * a32;
        float hot = glare * glare * glare * glare; hot *= hot; hot *= hot; hot *= hot;
        water += mix(uSkyTint, vec3(1.0), 0.85) * uSurfaceGain * 2.8 * hot;
        water += mix(uSkyTint, vec3(1.0), 0.6) * uSurfaceGain * 0.28 * glare * glare * glare;
    }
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
