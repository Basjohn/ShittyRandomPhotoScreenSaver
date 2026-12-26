"""Extruded Bubble's ice sheet (N6.8): broken floes on the water, seen from below, with one large gap where the light comes in.

The sheet is one map of a square of the surface, ``SHEET_SPAN`` units a side and the same again beyond it, made once on the
GPU, a part a step (``core.extruded_ice``): how far inside a floe a place is (below 0: how far out in open water), how its
underside is scalloped, the threads of light under its skin, how thick the floe is. It lies in the world with its large gap
round the light's own place, so it holds still as the camera moves and follows the light when that is moved.

``iced_water`` puts it into a water text. Where a view ray would meet the surface it first crosses the depth the ice hangs
down: marched there, it meets an underside or the wall of a gap, and past them all the open water that is drawn without ice.
``iced_shafts`` lets the light's rays through by the same map: a ray stands under a gap or is dimmed.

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
#: back, how far the deepest ice hangs, nothing, nothing).
SHEET_MEMBERS = ("vec4 ice_now;", "vec4 ice_sheet;")
#: How far the thickest floe hangs into the water, and how far inside a floe the innermost place is (units).
SHEET_DEEP, SHEET_INNER = 2.1, 3.6

SHEET_COMPUTE = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform writeonly image2D uSheetOut;
layout(std140, binding = 0) uniform SheetWork {{ uvec4 u_srpss_compute; }};
const int BAND = {SHEET_SIDE // SHEET_PARTS}, PARTS = {SHEET_PARTS};
const float SPAN = {SHEET_SPAN:.1f};
""" + SCENE3D_SKY_GLSL + """
// All of it goes round with the square: a lattice of ``n`` cells a side.
float chance(ivec2 c, int n, uint seed) { return skyLattice2(((c % n) + n) % n, seed); }
float sway(vec2 uv, int n, uint seed) {
    vec2 p = uv * float(n), cell = floor(p), f = p - cell, u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    ivec2 a = ivec2(cell);
    return mix(mix(chance(a, n, seed), chance(a + ivec2(1, 0), n, seed), u.x), mix(chance(a + ivec2(0, 1), n, seed), chance(a + 1, n, seed), u.x), u.y);
}
vec2 swayed(vec2 uv, int n, uint seed) { return vec2(sway(uv, n, seed), sway(uv, n, seed + 1u)) * 2.0 - 1.0; }
// The nearest two of points strewn one a cell, in cells; ``whose``: the nearest one's cell.
vec2 strewn(vec2 uv, int n, uint seed, out ivec2 whose) {
    vec2 p = uv * float(n), best = vec2(9.0);
    ivec2 home = ivec2(floor(p));
    whose = home;
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 c = home + ivec2(i, j);
        float d = distance(p, vec2(c) + 0.5 + 0.42 * (vec2(chance(c, n, seed), chance(c, n, seed + 1u)) * 2.0 - 1.0));
        if (d < best.x) { best = vec2(d, best.x); whose = c; } else best.y = min(best.y, d);
    }
    return best;
}
float softMin(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
// The floes: a plate a cell, the ones round the middle and some more gone. (How far inside one, how thick it is.)
const int PLATES = 6;
vec2 floes(vec2 at) {
    const float EACH = SPAN / float(PLATES);
    vec2 points[25];
    ivec2 cells[25];
    bool here[25];
    ivec2 home = ivec2(floor(at / EACH));
    for (int k = 0; k < 25; ++k) {
        ivec2 c = home + ivec2(k % 5 - 2, k / 5 - 2);
        points[k] = (vec2(c) + 0.5 + 0.36 * (vec2(chance(c, PLATES, 611u), chance(c, PLATES, 612u)) * 2.0 - 1.0)) * EACH;
        vec2 off = points[k] - 0.5 * SPAN;
        off -= SPAN * round(off / SPAN);
        cells[k] = ((c % PLATES) + PLATES) % PLATES;
        // The farther from the gap, the more open water.
        here[k] = length(off) > 6.0 && chance(c, PLATES, 613u) > 0.05 + 0.95 * smoothstep(9.0, 18.0, length(off));
    }
    vec2 best = vec2(-9.0, 0.0);
    for (int i = 0; i < 25; ++i) {
        if (!here[i]) continue;
        float own = 9.0;
        for (int j = 0; j < 25; ++j) {
            if (i == j) continue;
            vec2 way = points[j] - points[i];
            float apart = length(way);
            // Some seams are cracks, some leads a swimmer could take.
            float wide = here[j] ? chance(cells[i] + cells[j], 64, 617u) : 0.5;
            own = softMin(own, dot(0.5 * (points[i] + points[j]) - at, way / apart) - 0.10 - 0.95 * wide * wide * wide, 0.9);
        }
        if (own > best.x) best = vec2(own, chance(cells[i], PLATES, 619u));
    }
    return best;
}
void place(ivec2 texel) {
    vec2 uv = (vec2(texel) + 0.5) / vec2(imageSize(uSheetOut)), at = uv * SPAN;
    vec2 torn = at + 2.0 * swayed(uv, 11, 631u) + 0.9 * swayed(uv, 27, 633u);
    vec2 floe = floes(torn);
    ivec2 whose;
    // Melt has hollowed the underside: dimples with worn cusps between them, small ones in large ones.
    vec2 bent = uv + (0.55 * swayed(uv, 37, 641u) + 0.20 * swayed(uv, 90, 643u)) / SPAN;
    vec2 large = strewn(bent, 30, 645u, whose), small = strewn(bent + 0.11, 72, 647u, whose), least = strewn(bent + 0.23, 160, 649u, whose);
    float field = floe.x + 0.75 * (0.45 - large.x) + 0.26 * (0.45 - small.x), thick = mix(0.45, 1.0, floe.y);
    float relief = 0.50 * large.x * large.x * 1.6 + 0.34 * small.x * small.x * 1.6 + 0.16 * least.x * least.x * 1.6;
    relief = clamp(mix(relief, sway(uv, 17, 661u), 0.22), 0.0, 1.0);
    // The light that waves have gathered, caught under the skin: a net of fine threads.
    vec2 pulled = uv + (0.50 * swayed(uv, 50, 671u) + 0.25 * swayed(uv, 120, 673u)) / SPAN;
    vec2 wide = strewn(pulled, 62, 675u, whose), fine = strewn(pulled + 0.37, 140, 677u, whose);
    float net = exp(-17.0 * (wide.y - wide.x)) * (0.2 + 1.5 * sway(uv, 40, 681u) * sway(uv, 55, 682u)) + 0.6 * exp(-12.0 * (fine.y - fine.x)) * smoothstep(0.35, 0.8, sway(uv, 60, 683u));
    imageStore(uSheetOut, texel, vec4(field, relief, net, thick * (0.8 + 0.4 * sway(uv, 9, 685u))));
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
""" + """
// The large gap: round the light's own place, or where the far sun stands from the middle of the water.
vec2 sheetMiddle() {
    return uLightPlace.w > 0.0 ? uLightPlace.xz : uWorldCenter.xz + uSunBelow.xz / max(uSunBelow.y, 0.35) * (uSurfaceY - uWorldCenter.y);
}
vec4 sheetAt(vec2 place) {
    vec4 map = textureLod(uSheetMap, (place - sheetMiddle()) / SHEET_SPAN + 0.5, 0.0);
    map.x -= ice_sheet.x + 5.0 * (1.0 - ice_now.w);
    return map;
}
"""

_SHEET_SEEN_GLSL = """
// How far the ice hangs down at a place: a worn lip at a floe's edge, its scalloped underside further in.
float sheetHangs(vec4 map) {
    return map.x <= 0.0 ? 0.0 : ice_sheet.y * map.w * (0.40 + 0.60 * map.y) * (1.0 - exp(-1.7 * map.x));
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
    float e = max(0.035, footprint), hangs = sheetHangs(map);
    float dx = sheetHangs(sheetAt(at + vec2(e, 0.0))) - sheetHangs(sheetAt(at - vec2(e, 0.0)));
    float dz = sheetHangs(sheetAt(at + vec2(0.0, e))) - sheetHangs(sheetAt(at - vec2(0.0, e)));
    vec3 n = normalize(vec3(-dx, -2.0 * e, -dz));
    vec2 toGap = sheetMiddle() - at;
    float away = length(toGap);
    vec2 gapWay = toGap / max(away, 1e-3);
    // The sun over the ice, the most round the gap; and how far it is from here to open water on the gap's side.
    float sunlit = uLightPlace.w > 0.0 ? 0.03 + 1.10 * exp(-away * away / 85.0) + 0.42 * exp(-away / 8.0) : 0.55;
    float slope = map.x - sheetAt(at + gapWay * 0.25).x, aside = map.x / clamp(slope * 4.0, 0.12, 1.0);
    vec3 sun = mix(uSkyTint, vec3(1.0), 0.86) * sunlit;
    // Along the ray inside: light come down from above, or in by the side, met by milk and by the bright threads.
    vec3 inside = refract(ray, n, 1.0 / 1.10), light = vec3(0.0);
    float rest = hangs / max(inside.y, 0.30), kept = 1.0;
    for (int i = 0; i < 4; ++i) {
        float gone = (float(i) + 0.4) / 4.0 * min(rest, 2.6), over = max(hangs - inside.y * gone, 0.0);
        vec4 there = sheetAt(at + inside.xz * gone);
        float held = 1.0 - exp(-(0.16 + 0.50 * there.y + 14.0 * there.z * there.z * (0.65 + 0.25 * ice_now.x + 0.10 * ice_now.y)) * min(rest, 2.6) * 0.25);
        light += (iceGlows(sun, over * 1.9, gone * 1.0, kept * held) + 0.8 * iceGlows(sun, max(aside, 0.0) * 1.3 + 0.1, gone * 1.0, kept * held)) * 1.25;
        kept *= 1.0 - held;
    }
    // What is thin lets the bright sky itself through.
    light += sun * 1.35 * iceThrough(rest * 1.3) * kept * smoothstep(-0.05, 0.4, ray.y);
    // Worn cusps stand in the light, the hollows between them in their own dark; and the threads the waves have gathered.
    light *= mix(0.30, 1.45, smoothstep(0.08, 0.75, map.y));
    float threads = sheetAt(at + inside.xz * 0.12).z;
    light += sun * iceThrough(0.35 + 0.35 * hangs) * threads * threads * (1.05 + 0.25 * ice_now.x + 0.10 * ice_now.y);
    // Its skin only helps: what faces the gap, and the water mirrored where it is seen along it.
    light += sun * iceThrough(0.25) * 0.42 * clamp(dot(n, normalize(vec3(gapWay.x, -0.10, gapWay.y))), 0.0, 1.0);
    // Ice without sun of its own is no darker than the water round it.
    light += medium * (0.75 * exp(-2.0 * sunlit) + 0.10 + 0.6 * pow(1.0 - clamp(-dot(ray, n), 0.0, 1.0), 4.0));
    float distance_ = uLightPlace.w > 0.0 ? s * (0.09 + 0.024 * s) : s;
    return vec4(waterMedium(light * uSurfaceGain, distance_, mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), uLightPlace.w > 0.0 ? 0.65 : 0.0), medium), clamp(map.x / (1.5 * footprint), 0.0, 1.0));
}
"""

_SHEET_OPEN_GLSL = """
// How much of the light that comes down through a place of the surface arrives below it: all under a gap, softer the deeper.
float sheetOpen(vec2 place, float below) {
    float edge = 0.25 + 0.045 * max(below, 0.0);
    return mix(0.10, 1.0, smoothstep(edge, -edge, sheetAt(place).x));
}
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
    placed = "sheetOpen(uLightPlace.xz + (p.xz - uLightPlace.xz) * (uLightPlace.y - uShaftY) / max(uLightPlace.y - p.y, 0.5), uShaftY - p.y)"
    fragment = _put(fragment, "const int PLACED_LINES = 72;", _SHEET_PLACE_GLSL + _SHEET_OPEN_GLSL + "const int PLACED_LINES = 72;")
    fragment = _put(fragment, "float placedArrives(vec3 p) { return 1.0; }", f"float placedArrives(vec3 p) {{ return {placed}; }}")
    fragment = _put(fragment, "float placedArrives(vec3 p) { return textureLod(uKelpShade, shadeAt(p, uLightPlace.xyz), 0.0).r; }",
                    f"float placedArrives(vec3 p) {{ return textureLod(uKelpShade, shadeAt(p, uLightPlace.xyz), 0.0).r * {placed}; }}")
    sunlit = "sheetOpen(p.xz + uSunBelow.xz / max(uSunBelow.y, 0.2) * (uShaftY - p.y), uShaftY - p.y)"
    fragment = _put(fragment, "        float extent = sceneLightSupport(p);\n", f"        float extent = sceneLightSupport(p);\n        if (extent > 0.0) extent *= {sunlit};\n")
    return _put(fragment, "        sum += acceptedBeamExtent(p) * shaftPattern(", f"        sum += {sunlit} * acceptedBeamExtent(p) * shaftPattern(")


__all__ = ["SHEET_BINDING", "SHEET_COMPUTE", "SHEET_DEEP", "SHEET_IMAGE", "SHEET_INNER", "SHEET_MEMBERS", "SHEET_PARTS", "SHEET_SAMPLER", "SHEET_SIDE",
           "SHEET_SPAN", "iced_shafts", "iced_water"]
