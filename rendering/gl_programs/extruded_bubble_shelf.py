"""Extruded Bubble's sunlit shelf: a pale ledge with a sparse stand of kelp, whose fronds cast shadows with edges (N4.h,
Canopy Cut).

The habitat's own texts (``extruded_bubble_habitat``) with these of their own: the ground is a ledge and one stand of
long winding blades grows at its side; the stalks and blades are drawn a second time into a depth map, from the sun
(``rendering.native.light_fit``), bent by the same ``kelpStem`` and ``leafPoint``; the rock is pale and everything is lit
by one far sun, shaded by that map (``light_view_glsl``) and by no light grid; and the water behind has that sun's glare
in it. Vulkan only.
"""
from __future__ import annotations

from rendering.gl_programs import extruded_bubble_habitat as kelp
from rendering.gl_programs.extruded_bubble_program import EB_SAMPLERS
from rendering.gl_programs.light_view_glsl import LIGHT_DEPTH_GLSL, LIGHT_VIEW_GLSL
from rendering.gl_programs.portable import portable_family
from rendering.gl_programs.scene3d import SCENE3D_HASH_GLSL

#: The map as the rock reads it: how much of the sun arrives (compared), and how far off what stops it stands (plain).
SHELF_MAP = "shelf_map"
SHELF_SAMPLERS = {**EB_SAMPLERS, "uShelfLit": 12, "uShelfStands": 13}
#: The stand: the most stalks Kelp Density grows there (whole stands of the habitat's), the blades each carries, where it
#: is rooted (world x and z) and how far its plants stand from there.
SHELF_STEMS, SHELF_LEAVES = 24, 2
#: The rows of a blade's strip: more than a forest's leaf, for its turns.
BLADE_ROWS = 64
STAND_PLACE, STAND_REACH = (-9.0, 1.6), 2.9
#: The tallest stalk and the longest blade (world units, at Kelp Height and Leaf Size 1).
STALK_TALLEST, BLADE_LONGEST = 3.0, 10.6
#: The ledge's height, and what the map must cover of it (world x and z, low and high).
SHELF_HEIGHT = -2.8
SHELF_LOW, SHELF_HIGH = (-11.0, -13.0), (17.0, 14.0)


def _swapped(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the habitat's text holds {old[:40]!r} once")
    return text.replace(old, new)


def _function(text: str, head: str, body: str) -> str:
    """``text`` with the function that starts with ``head`` replaced by ``body`` (it ends at the first closing brace that
    starts a line)."""
    start = text.index(head)
    return text[:start] + body.strip("\n") + "\n" + text[text.index("\n}\n", start) + 3:]


# The ledge: its near left edge is broken into blocks that step down, its far edge falls away into the water; between
# them it is a slab that rises gently away from the eye.
_BANK_GLSL = """
float shelfInside(vec2 p) {
    float broken = 1.1 * (skyFbm2(p * 0.55 + 3.0, 3, 811u + kelp_seed) - 0.5) + 0.14 * (skyFbm2(p * 1.9, 2, 813u) - 0.5);
    float near_ = dot(p - vec2(-5.8, 3.5), normalize(vec2(0.62, -0.78))) + 1.8 * broken;
    float far_ = p.y + 15.0 + 2.0 * (skyFbm2(vec2(p.x * 0.22, 5.0), 3, 817u) - 0.5) - 0.10 * p.x;
    return min(near_, far_);
}
float kelpBank(vec2 p) {
    float top = """ + f"{SHELF_HEIGHT:.2f}" + """ + 0.7 * (skyFbm2(p * 0.11 + 1.7, 2, 821u) - 0.5) + 0.055 * p.x + 0.030 * max(5.0 - p.y, 0.0);
    float away = max(-shelfInside(p), 0.0);
    return top - 2.6 * smoothstep(2.6, 6.0, away);
}
"""
# What stands on the bank: the slab's bedding and cracks, and off its near edge the blocks it broke into.
_ROCKS_GLSL = """
float kelpRocks(vec2 p) {
    vec2 warp = vec2(skyFbm2(p * 0.6, 3, 823u), skyFbm2(p * 0.6 + 5.1, 3, 827u)) - 0.5;
    float swell = 0.26 * (skyFbm2(p * 0.34 + warp, 2, 829u) - 0.5) + 0.05 * (skyFbm2(p * 2.6 + 2.0 * warp, 3, 831u) - 0.5);
    // Bedding: a few low steps that run along the ledge, and long worn cracks, wide apart.
    float bed = p.y * 0.30 + 0.10 * p.x + 1.7 * warp.x, stepped = 0.10 * (smoothstep(0.80, 0.90, fract(bed)) - fract(bed));
    float crack = 1.0 - smoothstep(0.0, 0.012, abs(skyFbm2(p * 0.23 + 0.5 * warp + 9.0, 3, 837u) - 0.5));
    float slab = swell + stepped - 0.03 * crack;
    // The blocks: cut off upright where the slab ends, each a step lower than the last, with gaps between.
    float away = -shelfInside(p), cut = smoothstep(0.0, 0.42, away);
    float blocks = 0.85 * kelpStones(p + 0.25 * warp, 2.1, 0.85, 839u) + 0.30 * kelpStones(p, 0.8, 0.8, 841u);
    float below = -0.70 - 1.15 * smoothstep(1.3, 1.5, away + 0.5 * warp.y) - 0.7;
    return kelp_boulders * mix(slab, below + blocks, cut) + (1.0 - kelp_boulders) * -1.6 * smoothstep(0.0, 1.2, away);
}
"""


def _compute(text: str) -> str:
    return _function(_function(text, "float kelpBank(vec2 p) {", _BANK_GLSL), "float kelpRocks(vec2 p) {", _ROCKS_GLSL)


GROUND_COMPUTE = _compute(kelp.GROUND_COMPUTE)
# One stand, its stalks short and thin: every stalk of the count has its own place in it, the rest never grow.
PLANTS_COMPUTE = _function(_compute(kelp.PLANTS_COMPUTE), "void main() {", f"""
const vec2 STAND_PLACE = vec2({STAND_PLACE[0]:.2f}, {STAND_PLACE[1]:.2f});
const float STAND_REACH = {STAND_REACH:.2f}, STALK_TALLEST = {STALK_TALLEST:.2f};
const int SHELF_STEMS = {SHELF_STEMS};
""" + """
void main() {
    int i = int(gl_GlobalInvocationID.x);
    if (i >= STEMS + TUFTS) return;
    vec4 rows[3] = vec4[3](vec4(0.0), vec4(0.0), vec4(0.0));
    if (i < SHELF_STEMS) {
        uint own = uint(i) * 197u + 3u;
        float turn = 2.39996 * float(i) + 0.9 * kelpRandom(own, 44u), reach = STAND_REACH * sqrt((float(i) + 0.4) / float(SHELF_STEMS));
        vec2 p = STAND_PLACE + reach * vec2(0.9 * cos(turn), 1.35 * sin(turn));
        float h = kelpHeight(p), vary = kelpRandom(own, 47u), seed = kelpRandom(own, 46u);
        float tall = STALK_TALLEST * mix(0.5, 1.0, vary) * kelp_height;
        // The stalks part from one another as they rise.
        vec2 lean = vec2(0.06, 0.0) + vec2(0.14, 0.30) * vec2(cos(turn), sin(turn)) + 0.10 * vec2(kelpRandom(own, 50u) - 0.5, kelpRandom(own, 51u) - 0.5);
        rows[0] = vec4(p.x, h - 0.12, p.y, tall);
        rows[1] = vec4(lean, turn, seed);
        rows[2] = vec4(kelpRocks(p), 0.074, mix(7.2, 9.4, kelpRandom(own, 54u)), kelpRandom(own, 55u));
    }
    for (int r = 0; r < PLANT_ROWS; ++r) kelpPlants[i * PLANT_ROWS + r] = rows[r];
}
""")

# The ledge never gives way under the eye: the camera stands over it, and its shadows keep their place.
_CAP = "return uEye.y - 4.1 - 4.2 * t + aside * (0.66 + 0.012 * aside);"
_KEPT = "return mix(0.45, 1.0, smoothstep(0.5, 3.0, kelpAside(p)));"

# A stalk draws out into one long blade, and now and then a second lower down: few and far apart, so each one's shadow can
# be told from the next. Each leaves its own way and winds as it trails.
_BLADE = "KelpLeaf kelpLeaf(KelpPlant k, int plant, int leaf, bool tuft, out vec4 r) {"
_BLADE_GLSL = _BLADE + """
    uint key = uint(plant) * 64u + uint(leaf);
    r = vec4(sceneRandom(key, 3u, 71u), sceneRandom(key, 5u, 73u), sceneRandom(key, 7u, 79u), sceneRandom(key, 11u, 83u));
    float grown = leaf == 0 ? 1.0 : 0.62 * step(0.55, r.x), turn = k.yaw + 2.1 * float(leaf) + 0.8 * (r.y - 0.5);
    KelpLeaf l;
    l.base = kelpStem(k, leaf == 0 ? 0.97 : 0.45);
    l.out_ = normalize(vec2(cos(turn), sin(turn)) + uKelpAlong * (0.75 + 1.4 * uKelpCurrent.y) + vec2(1e-4));
    l.length_ = k.leaf * mix(0.86, 1.12, r.z) * grown * uKelpLeaf;
    l.width = 0.028 * l.length_ * mix(0.8, 1.2, r.w);
    l.rise = mix(1.16, 1.44, r.x) - 0.4 * uKelpCurrent.y;
    l.curl = mix(0.10, 1.25, r.y * r.y);
    l.roll = 1.6 * (r.w - 0.5);
    l.seed = r.z;
    l.wiry = 0.0;
    return l;
}
"""
_POINT = "vec3 leafPoint(KelpLeaf l, float t, float v) {"
_POINT_GLSL = _POINT + """
    float a = l.rise - l.curl * t * sqrt(t);
    vec3 at = t * vec3(0.1127017, 0.5, 0.8872983), turned = l.rise - l.curl * at * sqrt(at);
    vec2 arc = t * l.length_ * vec2(dot(cos(turned), vec3(5.0, 8.0, 5.0)), dot(sin(turned), vec3(5.0, 8.0, 5.0))) / 18.0;
    vec3 outward = vec3(l.out_.x, 0.0, l.out_.y), side = vec3(-l.out_.y, 0.0, l.out_.x);
    float phase = uKelpCurrent.x * 1.6 + 17.0 * l.seed, start = 23.0 * l.seed;
    // It winds: to one side and back, wider as it goes, and leans over and rises again as it does.
    float wind = start + t * (6.2 + 2.6 * fract(l.seed * 5.3)), swing = t * (1.35 - 0.55 * t);
    vec3 middle = l.base + outward * arc.x + vec3(0.0, arc.y, 0.0)
                + l.length_ * swing * (0.085 * side * (sin(wind) - 0.4 * sin(start)) + 0.095 * outward * (cos(wind + 0.8) - 0.4 * cos(start + 0.8)));
    // Its face lies between the sun's side and the open ledge, so it is broad to the eye and in its shadow; it rolls to
    // either side of that as it climbs, now and then past its edge.
    const vec2 FACES = vec2(-0.6, -0.8);
    float faced = atan(-dot(FACES, side.xz), -dot(FACES, outward.xz));
    float roll = faced + 0.35 * l.roll + 1.05 * sin(t * 8.5 + 6.2831853 * l.seed) + 0.40 * sin(t * 15.0 + 19.0 * l.seed);
    vec3 over = outward * -sin(a) + vec3(0.0, cos(a), 0.0);
    vec3 across = side * cos(roll) + over * sin(roll), up = over * cos(roll) - side * sin(roll);
    // Narrow where it leaves the stalk, long at its full width, drawn out to a fine tip.
    float width = l.width * 1.45 * smoothstep(-0.02, 0.22, t) * pow(max(1.0 - t, 0.0), 0.42), waves = l.length_ / l.width * 0.22;
    float ruffle = v * v * 0.09 * (sin(t * waves * 6.2831853 + 31.0 * l.seed + (v > 0.0 ? 0.0 : 2.1) - phase * 0.5)
                                   + 0.5 * sin(t * waves * 9.3 + 11.0 * l.seed + v));
    vec3 p = middle + across * v * width + up * width * (ruffle - 0.16 * v * v);
    // Under the surface it lies along it.
    float high = max(p.y - 8.2, 0.0);
    p.y -= high - 0.35 * (1.0 - exp(-high / 0.35));
    // A slow wave runs down the blade toward its tip; a hit shakes it.
    p += side * l.length_ * t * t * (0.10 * uKelpCurrent.z * 8.0 * sin(phase - 3.0 * t)
                                     + 0.07 * uKelpCurrent.w * sin(phase * 5.0 - 7.0 * t));
    return p;
}
"""
# A forest's stalk wanders as it climbs; these few stand almost straight.
_WRIGGLE = "vec2 off = k.lean * s + curve + bent;"
# Few stalks: drawn in the order they stand in the records, which no light grid sorts here.
_NTH = "int kelpNth(int place) { return int(kelpPlants[(STEMS + TUFTS) * PLANT_ROWS + place].x); }"


def standing(text: str) -> str:
    """A habitat text whose ground keeps its height wherever the eye is, and whose stalks carry the shelf's blades."""
    if _CAP in text:
        text = _swapped(_swapped(text, _CAP, "return uEye.y - 0.6;"), _KEPT, "return 1.0;")
    if _WRIGGLE in text:
        text = _swapped(text, _WRIGGLE, "vec2 off = k.lean * s + 0.3 * curve + bent;")
    if _BLADE in text:
        text = _function(_function(text, _BLADE, _BLADE_GLSL), _POINT, _POINT_GLSL)
    text = text.replace(_NTH, "int kelpNth(int place) { return place; }")
    text = text.replace(f"const int LEAF_ROWS = {kelp.LEAF_ROWS};", f"const int LEAF_ROWS = {BLADE_ROWS};")
    return text.replace(f"const int STEM_LEAVES = {kelp.STEM_LEAVES};", f"const int STEM_LEAVES = {SHELF_LEAVES};")


def blade_vertices() -> int:
    return kelp.LEAF_COLUMNS * 2 * (BLADE_ROWS + 1) + 2 * (kelp.LEAF_COLUMNS - 1)


SHELF_COMPUTE = {"ground": GROUND_COMPUTE, "plants": PLANTS_COMPUTE}

_LIGHT_UNIFORMS_GLSL = """
uniform mat4 shelf_light;    // world to the map
uniform vec4 shelf_sun;      // toward the sun; how wide it is (its half width at a distance of one)
"""

# The same stalks and leaves as the scene's, seen from the sun: a stalk's ribbon faces it.
_CAST_HEAD = ("#version 460 core\n" + SCENE3D_HASH_GLSL + "uniform vec3 uEye;\n" + _LIGHT_UNIFORMS_GLSL
              + standing(kelp._GRID_GLSL + kelp._STEM_UNIFORMS_GLSL + kelp._STEM_GLSL + kelp._GIVES_GLSL) + kelp._SEEN_GLSL
              + LIGHT_VIEW_GLSL)
STEM_CAST_VERTEX = _CAST_HEAD + f"const int STEM_RINGS = {kelp.STEM_RINGS};\n" + kelp._RADIUS_GLSL + """
void main() {
    KelpPlant k = kelpSeen(gl_InstanceID);
    float s = float(gl_VertexID >> 1) / float(STEM_RINGS), side = float(gl_VertexID & 1) * 2.0 - 1.0;
    vec3 p = kelpStem(k, s), along = kelpStem(k, s + 0.012) - kelpStem(k, max(s - 0.012, 0.0)) + vec3(0.0, 1e-5, 0.0);
    vec3 across = normalize(cross(along, shelf_sun.xyz) + vec3(1e-5, 0.0, 0.0));
    gl_Position = k.height > 0.0 ? lightClip(lightPlace(shelf_light, p + across * side * stemRadius(k, s))) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""
LEAF_CAST_VERTEX = _CAST_HEAD + f"""
const int LEAF_ROWS = {BLADE_ROWS};
const int LEAF_COLUMNS = {kelp.LEAF_COLUMNS};
""" + standing(kelp._LEAF_GLSL) + """
void main() {
    int plant = gl_InstanceID / STEM_LEAVES;
    KelpPlant k = kelpSeen(plant);
    int column = gl_VertexID / (2 * (LEAF_ROWS + 1) + 2), within = gl_VertexID % (2 * (LEAF_ROWS + 1) + 2);
    if (within >= 2 * (LEAF_ROWS + 1)) {
        if (within == 2 * (LEAF_ROWS + 1)) within -= 1; else { ++column; within = 0; }
    }
    vec4 r;
    KelpLeaf l = kelpLeaf(k, plant, gl_InstanceID % STEM_LEAVES, false, r);
    vec3 p = leafPoint(l, float(within >> 1) / float(LEAF_ROWS), float(column + (within & 1)) / float(LEAF_COLUMNS) * 2.0 - 1.0);
    gl_Position = k.height > 0.0 ? lightClip(lightPlace(shelf_light, p)) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""
CAST_FRAGMENT = "#version 460 core\nvoid main() {}\n"

# How much of the sun reaches a place: what the fronds leave of it. ``shelfLit``, on the ledge: its edge as wide as the sun
# is over how far off the frond stands. ``shelfPast``, on a blade or a stalk: what stands nearer the sun than itself.
_NONE_GLSL = "float shelfLit(vec3 p, vec3 lie) { return 1.0; }\nfloat shelfPast(vec3 p) { return 1.0; }\n"
_LIT_GLSL = LIGHT_VIEW_GLSL + LIGHT_DEPTH_GLSL + "uniform sampler2DShadow uShelfLit;\n"
_ROCK_MAP_GLSL = _LIT_GLSL + """
uniform sampler2D uShelfStands;
uniform vec4 shelf_map;      // the map's reach in map widths; the widest edge looked for (map widths); taps to find, to read
float shelfLit(vec3 p, vec3 lie) {
    vec3 place = lightPlace(shelf_light, p);
    vec2 texels = vec2(textureSize(uShelfStands, 0)), slope = lightSlope(shelf_light, lie, texels);
    float turn = 6.2831853 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    float gap = lightDepthGap(uShelfStands, place, slope, vec2(shelf_map.y), int(shelf_map.z), turn);
    if (gap <= 0.0) return 1.0;
    float edge = clamp(shelf_sun.w * gap * shelf_map.x, 1.0 / texels.x, shelf_map.y);
    return lightDepthLit(uShelfLit, place, slope, vec2(edge), int(shelf_map.w), turn);
}
"""
_KELP_MAP_GLSL = _LIT_GLSL + """
float shelfPast(vec3 p) {
    vec3 place = lightPlace(shelf_light, p + shelf_sun.xyz * 0.30);          // clear of its own folds
    return lightDepthLit(uShelfLit, place, vec2(0.0), 2.5 / vec2(textureSize(uShelfLit, 0)), 5, 0.0);
}
"""
#: The shadows each draw is built with: from the map, or none (the text then has no map in it).
SHADOWS = ("map", "none")

# The one far sun over everything that stands there, in place of the habitat's window and its light grid. Every text of
# the shelf's takes its light and the water before it from here.
_WINDOW = "float habitatLight(vec3 p, float gather, out vec3 toward) {"
_SUN_GLSL = _LIGHT_UNIFORMS_GLSL + """
uniform vec3 shelf_stone;    // the ledge's own colour
uniform vec3 shelf_look;     // how dark a shadow lies; the caustics' strength; how many of their cells a unit holds
""" + "/*SHADOW*/" + _WINDOW + """
    toward = shelf_sun.xyz;
    habitatArrives = mix(1.0, shelfPast(p), shelf_look.x);
    habitatOpen = uLightStrength * 1.25;
    return habitatArrives * habitatOpen;
}
"""
_GRID_SAMPLER = "uniform sampler3D uKelpShade;    // how much of the light arrives (``SHADE_GRID_GLSL``)\n"
#: How much of the water between it and the eye the shelf is seen through: near the stand little, far out all of it, so
#: the ledge's end sinks into the water.
_CLEAR = "mix(0.40, 0.92, smoothstep(10.0, 30.0, distance(p, uEye)))"


# A thin blade in open sun: an even light through it, the net faint on it, and yellow where a deep forest's leaf is green.
_BLADE_LOOK = (
    ("light *= 0.36 + 2.1 * net * (1.0 - smoothstep(0.02, 0.10, look.net) * 0.8);",
     "light *= mix(0.50, 1.22, smoothstep(0.36, 0.60, skyNoise2(vec2(t * 11.0 + 37.0 * seed, 1.5 * v + 0.12 * uSurfaceTravel), 889u))) + 0.35 * net * (1.0 - smoothstep(0.02, 0.10, look.net) * 0.8);"),
    ("float thin = clamp(mix(0.42, k.blade.z, 0.70) * (0.60 + 0.8 * broad) * (0.75 + 0.5 * t), 0.0, 1.4);",
     "float rib = exp(-v * v * 260.0) * (1.0 - t), thin = clamp(mix(0.66, k.blade.z, 0.30) * (0.62 + 0.75 * broad) * (0.85 + 0.4 * t), 0.0, 1.4) * (1.0 - 0.55 * rib);"),
    ("+ outward * up * k.blade.y) * 1.25);", "+ outward * up * k.blade.y) * 0.45);"),
    ("mix(vec3(0.62, 0.84, 0.70), vec3(1.24, 1.06, 0.56), smoothstep(0.22, 0.95, thin));",
     "mix(vec3(0.80, 0.86, 0.42), vec3(1.16, 1.06, 0.50), smoothstep(0.22, 0.85, thin));"),
)
_SCALLOPS = ("deep_ = 0.02 + 0.08 * skyNoise2(", "deep_ = 0.004 + 0.016 * skyNoise2(")      # its margin all but whole
_STALK_LOOK = (
    ("mix(uKelpColour * vec3(0.22, 0.26, 0.30), uKelpColour * vec3(0.60, 0.70, 0.50), 0.6 * s + 0.4 * knot)",
     "mix(uKelpColour * vec3(0.80, 0.66, 0.24), uKelpColour * vec3(0.96, 0.86, 0.34), 0.6 * s + 0.4 * knot)"),
    ("(0.9 * max(dot(n, toward), 0.0) + 0.05)", "(0.9 * max(dot(n, toward), 0.0) + 0.75)"),
)


def _sunlit(text: str, shadow: str) -> str:
    """A habitat fragment lit by the shelf's sun, with its shadow or without, and seen through clearer water."""
    text = _function(_swapped(text, _GRID_SAMPLER, ""), _WINDOW, _SUN_GLSL.replace("/*SHADOW*/", shadow))
    text = _swapped(text, "vec3 sight = p - uEye;\n    float far = length(sight);",
                    f"vec3 sight = (p - uEye) * {_CLEAR};\n    float far = length(sight);")
    if _SCALLOPS[0] in text:
        text = _swapped(text, *_SCALLOPS)
    for old, new in _BLADE_LOOK if "vec3 leafLight(" in text else _STALK_LOOK if "vec3 stemLight(" in text else ():
        text = _swapped(text, old, new)
    return text


_HEAD, _MAIN = kelp.HABITAT_SOURCES["rock"].split("void main() {", 1)
ROCK_MAIN = """
vec2 warpOf(vec2 p) { return vec2(skyNoise2(p * 3.1, 871u), skyNoise2(p * 3.1 + 5.0, 873u)); }
void main() {
    float wideX = length(dFdx(vWorld)), wideY = length(dFdy(vWorld)), footprint = mix(min(wideX, wideY), max(wideX, wideY), 0.25) * lensSoft(vWorld);
    vec3 lie = normalize(vNormal), toward = shelf_sun.xyz;
    // The habitat's stone relief at two sizes, turned against each other, so the tile never shows: small on the worn top,
    // rough on the broken sides.
    float broken = 1.0 - smoothstep(0.55, 0.92, lie.y);
    Stone fine = stoneAt(vWorld * 1.7, lie, footprint * 1.7);
    vec3 turned = vec3(0.8 * vWorld.x - 0.6 * vWorld.z, vWorld.y, 0.6 * vWorld.x + 0.8 * vWorld.z) * 0.62 + 5.3;
    Stone broad = stoneAt(turned, normalize(vec3(0.8 * lie.x - 0.6 * lie.z, lie.y, 0.6 * lie.x + 0.8 * lie.z)), footprint * 0.62);
    vec3 wide = vec3(0.8 * broad.rise.x + 0.6 * broad.rise.z, broad.rise.y, -0.6 * broad.rise.x + 0.8 * broad.rise.z);
    vec3 rise = mix(0.46, 0.85, broken) * fine.rise + mix(0.20, 0.60, broken) * wide, n = normalize(lie - (rise - lie * dot(rise, lie)));
    float open_ = 0.6 * fine.open_ + 0.4 * broad.open_, lies = min(vHollow, 1.0);
    // Weathered: broad paler and browner patches, pits where silt has gathered, a fine grain.
    float patch_ = skyFbm2(vWorld.xz * 0.55 + 0.3 * vWorld.y, 4, 853u), silt = smoothstep(0.60, 0.72, skyFbm2(vWorld.xz * 2.3, 4, 855u));
    float grain = mix(0.5, skyNoise2(vWorld.xz * 23.0, 857u) * 0.6 + skyNoise2(vWorld.xz * 57.0, 858u) * 0.4, 1.0 - smoothstep(0.012, 0.05, footprint));
    float pits = smoothstep(0.66, 0.98, skyNoise2(vWorld.xz * 24.0 + 1.8 * warpOf(vWorld.xz * 2.3), 867u)) + 0.8 * smoothstep(0.66, 0.98, skyNoise2(vWorld.xz * 61.0, 869u));
    pits *= 1.0 - smoothstep(0.012, 0.045, footprint);
    vec3 stone = shelf_stone * mix(0.88, 1.08, smoothstep(0.32, 0.68, patch_)) * mix(0.70, 1.24, grain) * (1.0 - 0.45 * min(pits, 1.0))
               * mix(vec3(1.0), vec3(0.84, 0.77, 0.66), 0.22 * silt) * mix(vec3(0.84, 0.76, 0.64), vec3(1.0), smoothstep(0.2, 0.55, open_));
    // The surface gathers the sun into a net that slides over the rock, drawn along the way the light leans.
    vec2 lean = vWorld.xz - toward.xz / max(toward.y, 0.2) * vWorld.y;
    vec2 warp = vec2(skyFbm2(lean * 0.45 + 0.05 * uSurfaceTravel, 3, 859u), skyFbm2(lean * 0.45 + 7.7, 3, 863u)) - 0.5;
    vec2 cell = (lean + 1.5 * warp) * shelf_look.z;
    float net = waterCaustics(cell, uSurfaceTravel * 0.45), wideNet = footprint * shelf_look.z;
    net = mix(net * net * 1.25 + 0.25 * net, 0.16, smoothstep(0.05, 0.30, wideNet));
    // It gathers in patches: here a bright web, there an even light.
    float web = smoothstep(0.34, 0.62, skyFbm2(lean * 0.16 + vec2(0.04 * uSurfaceTravel, 3.1), 2, 865u));
    float sunlight = mix(1.0, 0.74 + 5.2 * net * (0.30 + 0.70 * web), shelf_look.y);
    float face = max(dot(n, toward), 0.0) * smoothstep(-0.05, 0.12, dot(lie, toward));
    float lit = face > 0.0 ? mix(1.0, shelfLit(vWorld, lie), shelf_look.x) : 0.0;
    // The water's own light, most of it scattered back pale by the ledge itself: a shadow is grey, a little blue.
    vec3 water = basinMedium(vec3(n.x, abs(n.y), n.z), 0.0);
    vec3 round_ = (mix(water, vec3(dot(water, vec3(0.30, 0.45, 0.25))), 0.72) * 1.5 + uLightColour * 0.035 * uLightStrength) * (0.55 + 0.45 * n.y);
    vec3 warm = uLightColour * vec3(1.10, 1.0, 0.82);                   // what sunlight is once the ledge has thrown it about
    vec3 colour = stone * (warm * uLightStrength * 4.3 * face * lit * sunlight + round_ * 1.20)
                * mix(0.30, 1.0, lies) * mix(0.55, 1.0, open_);
    habitatSolid(colour, vWorld);
}
"""


def draw_family():
    """The scene's three draws, each with its shadow and without, converted: ({key: text}, their one block)."""
    sources = {**kelp.HABITAT_SOURCES, "rock": _HEAD + ROCK_MAIN}
    texts = {f"{name}_vertex": standing(sources[f"{name}_vertex"]) for name in ("rock", "stem", "leaf")}
    for name in ("rock", "stem", "leaf"):
        mapped = _ROCK_MAP_GLSL + "float shelfPast(vec3 p) { return 1.0; }\n" if name == "rock" else _KELP_MAP_GLSL
        texts |= {f"{name}_map": _sunlit(sources[name], mapped), f"{name}_none": _sunlit(sources[name], _NONE_GLSL)}
    programs = tuple((f"{name}_vertex", (f"{name}_{shadow}",)) for name in ("rock", "stem", "leaf") for shadow in SHADOWS)
    return portable_family(texts, programs, block="EbShelf", samplers=SHELF_SAMPLERS)


# The water behind: the sun stands in it as a glare that whitens the corner it is in, and the surface over it is bright,
# broken by its waves, down to a last line of light far out.
_SHELF_WATER_GLSL = """
vec3 shelfWater(vec3 ray, vec3 rayOrigin, float shafts) {
    vec3 medium = basinMedium(ray, shafts);
    float away = 1.0 - max(dot(ray, uSunBelow), 0.0);
    vec3 white = mix(uLightColour, vec3(1.0), 0.5);
    // Beams stand out all round it, each its own length and breadth, slowly passing; Light Rays sets how strongly.
    vec3 side = normalize(cross(uSunBelow, vec3(0.0, 1.0, 0.0))), up = cross(side, uSunBelow);
    float round_ = atan(dot(ray, side), dot(ray, up)), beams = 0.0;
    for (int i = 0; i < 2; ++i) {                            // read twice, a turn apart, so it closes without a seam
        float at = round_ + 6.2831853 * float(i), share = i == 0 ? smoothstep(-3.1415927, -2.2, round_) : 1.0 - smoothstep(-3.1415927, -2.2, round_);
        if (share <= 0.0) continue;
        float broad = skyNoise2(vec2(at * 4.3 + 0.05 * uSurfaceTravel, 0.05 * uSurfaceTravel), 881u), fine = skyNoise2(vec2(at * 13.0 - 0.09 * uSurfaceTravel, 4.0), 883u);
        beams += share * smoothstep(0.42, 0.80, 0.62 * broad + 0.38 * fine) * (0.5 + skyNoise2(vec2(at * 31.0, 0.12 * uSurfaceTravel), 887u));
    }
    float near_ = exp(-away * 24.0);
    vec3 pale = mix(uShaftColour, uWater * 2.0, 0.45);
    vec3 glare = uLightStrength * (white * (4.5 * exp(-away * 650.0) + 1.15 * exp(-away * 120.0) + 0.30 * near_)
                                   + pale * 0.30 * exp(-away * 5.5)
                                   + mix(pale, white, 0.55) * beams * (0.10 + 1.5 * uRays) * (0.75 * near_ + 0.40 * exp(-away * 9.0)) * smoothstep(0.0, 0.012, away));
    float distance_ = (SURFACE_Y - rayOrigin.y) / max(ray.y, 0.015);
    vec2 hit = rayOrigin.xz + (ray * distance_).xz;
    vec2 across = dFdx(hit), down = dFdy(hit);
    if (ray.y <= 0.015) return medium + glare;
    // Seen along it, a pixel covers a long strip of it: looked up in steps down the strip.
    vec2 strip = dot(across, across) > dot(down, down) ? across : down;
    float narrow = min(length(across), length(down)), long_ = length(strip), foot = max(narrow, long_ / 4.0);
    vec3 sum = vec3(0.0);
    vec2 sunward = normalize(uSunBelow.xz + vec2(1e-5));
    for (int i = 0; i < 4; ++i) {
        vec3 n = waveletNormal((hit + strip * ((float(i) + 0.5) / 4.0 - 0.5)) * 0.36, uSurfaceTravel, foot * 0.36);
        // A face tipped toward the sun lets it through; the others mirror the water and the pale ledge below.
        vec3 mirrored = reflect(ray, -n);
        float tip = dot(-n.xz, sunward), lean = dot(n.xz, ray.xz);
        float beam = max(dot(normalize(ray + 0.75 * vec3(-n.x, 0.0, -n.z)), uSunBelow), 0.0);
        vec3 below = uWater * (0.45 + 0.75 * smoothstep(-0.9, 0.2, mirrored.y)) + uShaftColour * 0.06 * smoothstep(0.0, 0.5, abs(lean));
        float open_ = smoothstep(0.30, 0.62, lean);
        sum += below * mix(0.55, 1.0, exp(-away * 3.0)) + mix(uSkyTint, vec3(1.0), 0.35) * uSurfaceGain * (0.02 + 0.42 * exp(-away * 2.6)) * open_
             + white * uSurfaceGain * (1.6 * pow(beam, 90.0) + 0.42 * pow(beam, 14.0)) * smoothstep(-0.05, 0.25, tip + 0.1);
    }
    float seen = exp(-distance_ * mix(0.055, 0.022, exp(-away * 2.2))) * smoothstep(0.015, 0.10, ray.y);
    return mix(medium, sum * 0.25, seen) + glare;
}
"""


def shelf_backdrop(text: str) -> str:
    """The backdrop's converted text with the shelf's water in it."""
    text = _swapped(text, "vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);", "vec3 colour = shelfWater(ray, rayOrigin, shafts);")
    return _swapped(text, "void main() {", _SHELF_WATER_GLSL + "void main() {")


def cast_family():
    return portable_family({"stem_vertex": STEM_CAST_VERTEX, "leaf_vertex": LEAF_CAST_VERTEX, "cast": CAST_FRAGMENT},
                           (("stem_vertex", ("cast",)), ("leaf_vertex", ("cast",))), block="EbShelfCast",
                           samplers=SHELF_SAMPLERS)


__all__ = ["BLADE_LONGEST", "SHADOWS", "SHELF_COMPUTE", "SHELF_HEIGHT", "SHELF_HIGH", "SHELF_LEAVES", "SHELF_LOW", "SHELF_MAP",
           "SHELF_STEMS", "STALK_TALLEST", "STAND_PLACE", "STAND_REACH", "cast_family", "draw_family", "shelf_backdrop",
           "standing"]
