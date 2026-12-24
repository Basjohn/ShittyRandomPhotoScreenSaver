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
from rendering.gl_programs.extruded_bubble_relief import RELIEF_COMPUTE
from rendering.gl_programs import extruded_bubble_shelf_slabs as slabs
from rendering.gl_programs.extruded_bubble_shelf_net import NET_ACROSS, NET_READ_GLSL
from rendering.gl_programs.extruded_bubble_water_glsl import current_surface
from rendering.gl_programs.light_view_glsl import LIGHT_DEPTH_GLSL, LIGHT_VIEW_GLSL
from rendering.gl_programs.portable import AsWritten, portable_family
from rendering.gl_programs.scene3d import SCENE3D_HASH_GLSL

#: The map as the rock reads it: how much of the sun arrives (compared), and how far off what stops it stands (plain).
SHELF_MAP = "shelf_map"
SHELF_SAMPLERS = {**EB_SAMPLERS, "uShelfLit": 12, "uShelfStands": 13, "uShelfNet": 3}
#: The stand: the most stalks Kelp Density grows there (whole stands of the habitat's), the blades each carries, where it
#: is rooted (world x and z) and how far its plants stand from there.
SHELF_STEMS, SHELF_LEAVES = 24, 2
#: The rows of a blade's strip: more than a forest's leaf, for its turns.
BLADE_ROWS = 96
STAND_PLACE, STAND_REACH = (-9.3, 3.6), 0.42
#: The tallest stalk and the longest blade (world units, at Kelp Height and Leaf Size 1).
STALK_TALLEST, BLADE_LONGEST = 3.0, 12.4
#: The ledge's height, and what the map must cover of it (world x and z, low and high).
SHELF_HEIGHT = -2.8
#: How it rises along x and z, and the most its swells and stones stand over that: under it nothing is seen of a bubble.
SHELF_RISE, SHELF_SWELL = (0.010, -0.080), 0.25
#: How far a place (x, z) lies inside its far edge, before that is worn into bays: the world's middle, and how that runs
#: along x right and left of it.
SHELF_ENDS = (13.0, 0.40, 0.96)
#: How far toward the home view it is seen before the water takes it.
SHELF_NEAR = 24.0
SHELF_EDGE = "{p}.y + " + "{0} + {1} * max({{p}}.x, 0.0) + {2} * min({{p}}.x, 0.0)".format(*SHELF_ENDS)
SHELF_LOW, SHELF_HIGH = (-13.0, -17.0), (17.0, 12.0)
#: What the map holds is not quite what stands there. A far sun lays every frond's shadow the same way and as narrow as the
#: frond, which the eye, low over the ledge, sees as a line: each plant's shadow turns its own way round the plant's foot
#: (sideways by up to this share of its height) and each blade's is this many times as wide. Both are nothing at the foot.
SHADOW_FAN, SHADOW_BROAD = 1.15, 2.4


def _swapped(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the habitat's text holds {old[:40]!r} once")
    return text.replace(old, new)


def _function(text: str, head: str, body: str) -> str:
    """``text`` with the function that starts with ``head`` replaced by ``body`` (it ends at the first closing brace that
    starts a line)."""
    start = text.index(head)
    return text[:start] + body.strip("\n") + "\n" + text[text.index("\n}\n", start) + 3:]


# The ledge rises gently away from the eye to its far edge, worn round and broken into bays; past it the ground goes down
# in great steps to a reef that stands far out in the water.
_BANK_GLSL = """
float kelpBank(vec2 p) {
    float top = """ + f"{SHELF_HEIGHT:.2f} + {SHELF_RISE[1]:.3f} * (p.y - 5.0) + {SHELF_RISE[0]:.3f}" + """ * p.x + 0.55 * (skyFbm2(p * 0.11 + 1.7, 2, 821u) - 0.5);
    // Its far edge runs from the near left to the far right.
    float past = -(""" + SHELF_EDGE.format(p="p") + """ + 2.6 * (skyFbm2(vec2(p.x * 0.24, 5.0 + kelp_seed), 4, 817u) - 0.5));
    if (past < -1.0) return top;
    float lumps = skyFbm2(p * 0.30 + 3.3, 5, 819u) - 0.5, out_ = max(past + 1.0, 0.0);
    float down = 0.95 * (sqrt(out_ * out_ + 5.0) - 2.236);
    down = 7.4 * (1.0 - exp(-down / 7.4));
    // Its steps: beds that stand out of the slope.
    float beds = down * 0.80 + 1.4 * lumps, f = fract(beds);
    down += (smoothstep(0.0, 0.55, f) - f) * 0.85 * smoothstep(1.0, 3.0, out_);
    float reef = smoothstep(7.0, 17.0, past) * (1.3 + 3.4 * smoothstep(0.30, 0.80, skyFbm2(p * 0.055 + 9.1, 2, 825u)) + 2.6 * (skyFbm2(p * 0.19 + 2.7, 4, 827u) - 0.5) + 1.2 * lumps);
    return top - down + 2.2 * lumps * smoothstep(0.5, 6.0, out_) + reef;
}
"""
#: The ledge's front, for its shape and its cuts: its corner, and the way it runs from there to the near right.
FRONT_CORNER, FRONT_WAY = (-9.0, 2.7), (0.743, 0.669)
#: The few crevices that run from the broken front into the whole rock: from and to (along the front, in from it), half
#: the most of the width (world units), a seed. Each narrows to nothing at both ends.
CUTS = (((3.2, 0.9), (2.2, 6.4), 0.150, 3.1), ((6.0, 0.8), (4.9, 7.2), 0.170, 11.7), ((8.95, 0.8), (9.3, 6.2), 0.160, 23.9))


def _cuts() -> str:
    (cx, cz), (fx, fz) = FRONT_CORNER, FRONT_WAY
    world = lambda q: f"{cx + fx * q[0] + fz * q[1]:.3f}, {cz + fz * q[0] - fx * q[1]:.3f}"  # noqa: E731
    runs = ", ".join(f"vec4({world(a)}, {world(b)})" for a, b, _w, _s in CUTS)
    sizes = ", ".join(f"vec2({w:.3f}, {seed:.1f})" for _a, _b, w, seed in CUTS)
    return f"const int CUTS = {len(CUTS)};\nconst vec4 CUT_RUN[CUTS] = vec4[CUTS]({runs});\nconst vec2 CUT_SIZE[CUTS] = vec2[CUTS]({sizes});\n"


#: How far inside its front a place lies (from the corner).
_FRONT_GLSL = """
float ledgeInside(vec2 q) { return max(dot(q, vec2(-0.215, -0.977)), dot(q, vec2(""" + f"{FRONT_WAY[1]:.3f}, {-FRONT_WAY[0]:.3f}" + """))); }
"""
#: ``ledgeCut``: the crevice nearest a place: how far off its middle the place lies, half its width there, and the way that
#: is measured in (no width: none near). It wanders, and is wide and narrow along its run.
_CUTS_GLSL = _cuts() + """
vec2 ledgeCut(vec2 p, float reach, out vec2 across) {
    vec2 found = vec2(1e3, 0.0);
    across = vec2(1.0, 0.0);
    for (int i = 0; i < CUTS; ++i) {
        vec2 run = CUT_RUN[i].zw - CUT_RUN[i].xy, from = p - CUT_RUN[i].xy;
        float long_ = length(run), u = dot(from, run) / (long_ * long_), seed = CUT_SIZE[i].y;
        vec2 aside = vec2(-run.y, run.x) / long_;
        float off = dot(from, aside);
        if (u < 0.0 || u > 1.0 || abs(off) > 1.0 + reach) continue;
        float at = u * long_;
        // It leaves the front in the gap between two slabs, then wanders.
        off -= smoothstep(0.0, 0.45, u) * 1.1 * (skyNoise2(vec2(at * 0.62, seed), 911u) - 0.5) + 0.34 * (skyNoise2(vec2(at * 2.1, seed), 913u) - 0.5) + 0.075 * (skyNoise2(vec2(at * 7.0, seed), 915u) - 0.5);
        float wide = CUT_SIZE[i].x * smoothstep(0.0, 0.16, u) * pow(1.0 - u, 0.75) * mix(0.35, 1.45, skyNoise2(vec2(at * 1.3, seed + 5.0), 917u));
        if (abs(off) - wide < abs(found.x) - found.y) { found = vec2(off, wide); across = aside; }
    }
    return found;
}
"""
# Its near left front is broken off: slabs of their own stand there (``extruded_bubble_shelf_slabs``), and the ground goes
# down behind them to the rubble they fell on. The stand grows from the crevice in that corner.
_ROCKS_GLSL = _FRONT_GLSL + """
float kelpRocks(vec2 p) {
    uint s = 823u + kelp_seed;
    vec2 warp = vec2(skyFbm2(p * 0.6, 3, s), skyFbm2(p * 0.6 + 5.1, 3, s + 4u)) - 0.5, q = p - vec2(""" + f"{FRONT_CORNER[0]:.2f}, {FRONT_CORNER[1]:.2f}" + """);
    // Whole rock, worn uneven at every size its grid can hold.
    float rough = skyFbm2(p * 1.15 + warp, 3, 831u) - 0.5, swell = 0.20 * (skyFbm2(p * 0.34 + warp, 2, 829u) - 0.5) + 0.20 * rough + 0.05 * (abs(2.0 * skyNoise2(p * 3.3 + 2.0 * warp, 833u) - 1.0) - 0.5);
    float inside = ledgeInside(q) + 0.5 * warp.x;
    // Past the last slab no stone of its own covers the break: it eases there into a long slope, never a bare wall.
    float eased = smoothstep(10.5, 16.0, dot(q, vec2(""" + f"{FRONT_WAY[0]:.3f}, {FRONT_WAY[1]:.3f}" + """)));
    float high = -0.09 * (1.0 - smoothstep(1.3, 2.3, inside)) - 2.4 * (1.0 - smoothstep(0.35 - 7.0 * eased, 1.25, inside));
    float rubble = -2.1 + min(kelp_boulders, 1.0) * (0.60 * kelpStones(p, 1.5, 0.85, 839u) + 0.30 * kelpStones(p + 3.1, 0.6, 0.8, 841u));
    rubble = kelpMost(rubble, -1.25 - 0.40 * length(p - vec2(""" + f"{STAND_PLACE[0]:.2f}, {STAND_PLACE[1]:.2f}" + """)) + 0.8 * kelpStones(p + 1.3, 0.55, 0.9, 843u), 0.08);
    return kelpMost(high, rubble, 0.05) + swell;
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
        uint own = uint(i) * 251u + 3u;
        float turn = 2.39996 * float(i) + 0.5 * kelpRandom(own, 44u), reach = STAND_REACH * sqrt((float(i) + 0.4) / float(SHELF_STEMS));
        vec2 p = STAND_PLACE + reach * vec2(cos(turn), 0.6 * sin(turn)) + vec2(1.1 * (fract(0.618034 * float(i) + 0.12) - 0.5), 0.0);
        float h = min(kelpHeight(p), kelpHeight(STAND_PLACE)), vary = kelpRandom(own, 47u), seed = kelpRandom(own, 46u);
        float tall = STALK_TALLEST * mix(0.55, 0.95, vary) * kelp_height;
        // All from one foot, deep in the crevice, they part from one another as they rise.
        vec2 lean = 0.10 * vec2(cos(turn), sin(turn)) + 0.08 * vec2(kelpRandom(own, 50u) - 0.5, kelpRandom(own, 51u) - 0.5);
        rows[0] = vec4(p.x, h - 0.45, p.y, tall);
        rows[1] = vec4(lean, turn, seed);
        // Its place in the fan: 0 the most upright, 1 the one the current lays furthest over; any few of them are spread.
        rows[2] = vec4(kelpRocks(p), 0.050, mix(9.6, 11.0, kelpRandom(own, 54u)), fract(0.618034 * float(i) + 0.12));
    }
    for (int r = 0; r < PLANT_ROWS; ++r) kelpPlants[i * PLANT_ROWS + r] = rows[r];
}
""")

# The ledge never gives way under the eye: the camera stands over it, and its shadows keep their place.
_CAP = "return uEye.y - 4.1 - 4.2 * t + aside * (0.66 + 0.012 * aside);"
_KEPT = "return mix(0.45, 1.0, smoothstep(0.5, 3.0, kelpAside(p)));"

# A stalk draws out into one long ribbon, and now and then a second, short one lower down. All go down the current, one
# nearly upright and the next laid further over, so there is open water between them and each one's shadow can be told
# from the next.
_BLADE = "KelpLeaf kelpLeaf(KelpPlant k, int plant, int leaf, bool tuft, out vec4 r) {"
_BLADE_GLSL = _BLADE + """
    uint key = uint(plant) * 64u + uint(leaf);
    r = vec4(sceneRandom(key, 3u, 71u), sceneRandom(key, 5u, 73u), sceneRandom(key, 7u, 79u), sceneRandom(key, 11u, 83u));
    float grown = leaf == 0 ? 1.0 : 0.46 * step(0.55, r.x), over = leaf == 0 ? k.stand : fract(k.stand + 0.5);
    KelpLeaf l;
    // It carries on the way its stalk ends and turns down the current, a little to one side of it or the other.
    vec3 way = normalize(kelpStem(k, 1.0) - kelpStem(k, 0.94) + vec3(1e-4, 0.0, 0.0));
    float aside = mix(0.20, -0.42, over) + 0.3 * (r.y - 0.5);
    l.base = kelpStem(k, leaf == 0 ? 1.0 : 0.55);
    l.out_ = mat2(cos(aside), sin(aside), -sin(aside), cos(aside)) * uKelpAlong;
    l.length_ = k.leaf * mix(0.92, 1.12, r.z) * grown * uKelpLeaf;
    l.width = 0.0165 * k.leaf * (leaf == 0 ? 1.0 : 0.7) * uKelpLeaf * mix(0.85, 1.15, r.w) * step(0.01, grown);
    l.rise = clamp(atan(way.y, max(dot(way.xz, l.out_), 0.0)), 0.95, 1.45);
    l.curl = l.rise - mix(1.30, 0.16, pow(over, 0.75));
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
    float phase = 17.0 * l.seed, start = 23.0 * l.seed, wind = 6.2 + 2.6 * fract(l.seed * 5.3);
    vec3 middle = l.base + outward * arc.x + vec3(0.0, arc.y, 0.0), over = outward * -sin(a) + vec3(0.0, cos(a), 0.0);
    // It turns over and over as it climbs, half a turn at a time: a ribbon in one long twist, its middle winding with it.
    // At the foot its face lies between the sun's side and the open ledge.
    const vec2 FACES = vec2(-0.6, -0.8);
    float faced = atan(-dot(FACES, side.xz), -dot(FACES, outward.xz)), own = fract(l.seed * 7.31);
    float half_ = t * l.length_ * mix(0.36, 0.46, own) + l.seed, roll = faced + 0.35 * l.roll + (own < 0.5 ? 3.1415927 : -3.1415927) * (half_ - 0.05 * sin(6.2831853 * half_));
    middle += l.length_ * t * smoothstep(0.0, 0.16, t) * (0.050 * side * (sin(start + t * wind) - sin(start)) + 0.020 * over * sin(1.7 * start + t * wind * 1.6))
            + 0.45 * l.width * smoothstep(0.05, 0.25, t) * (side * sin(roll) - over * cos(roll));
    vec3 across = side * cos(roll) + over * sin(roll), up = over * cos(roll) - side * sin(roll);
    // Narrow where it leaves the stalk, long at its full width, drawn out to a fine tip.
    float width = l.width * 1.45 * smoothstep(-0.02, 0.20, t) * pow(max(1.0 - t, 0.0), 0.38) + 0.018 * (1.0 - smoothstep(0.0, 0.10, t)), waves = l.length_ / l.width * 0.13;
    float ruffle = v * v * 0.09 * (sin(t * waves * 6.2831853 + 31.0 * l.seed + (v > 0.0 ? 0.0 : 2.1) - phase * 0.5 - clockAngle(uKelpSway, 0.8))
                                   + 0.5 * sin(t * waves * 9.3 + 11.0 * l.seed + v));
    vec3 p = middle + across * v * width + up * width * (ruffle - 0.50 * v * v);
    // Under the surface it lies along it.
    float high = max(p.y - 8.2, 0.0);
    p.y -= high - 0.35 * (1.0 - exp(-high / 0.35));
    // A slow wave runs down the blade toward its tip; a hit shakes it.
    p += side * l.length_ * t * t * (0.10 * uKelpCurrent.y * 8.0 * sin(phase + clockAngle(uKelpSway, 1.6) - 3.0 * t)
                                     + 0.07 * uKelpCurrent.z * sin(phase * 5.0 + clockAngle(uKelpSway, 8.0) - 7.0 * t));
    return p;
}
"""
# A forest's stalk wanders as it climbs; these few stand almost straight.
_WRIGGLE = "vec2 off = k.lean * s + curve + bent;"
#: How far down the current they stand in still water, a share of their height: the most upright and the furthest over.
STANDING_LEAN = (-0.04, 0.50)
# Few stalks: drawn in the order they stand in the records, which no light grid sorts here.
_NTH = "int kelpNth(int place) { return int(kelpPlants[(STEMS + TUFTS) * PLANT_ROWS + place].x); }"


def standing(text: str) -> str:
    """A habitat text whose ground keeps its height wherever the eye is, and whose stalks carry the shelf's blades."""
    if _CAP in text:
        text = _swapped(_swapped(text, _CAP, "return uEye.y - 0.6;"), _KEPT, "return 1.0;")
    if _WRIGGLE in text:
        text = _swapped(text, _WRIGGLE, f"vec2 off = (k.lean + mix({STANDING_LEAN[0]:.2f}, {STANDING_LEAN[1]:.2f}, k.stand) * uKelpAlong) * s + 0.3 * curve + bent;")
    if _BLADE in text:
        text = _function(_function(text, _BLADE, _BLADE_GLSL), _POINT, _POINT_GLSL)
    text = text.replace(_NTH, "int kelpNth(int place) { return place; }")
    text = text.replace(f"const int LEAF_ROWS = {kelp.LEAF_ROWS};", f"const int LEAF_ROWS = {BLADE_ROWS};")
    return text.replace(f"const int STEM_LEAVES = {kelp.STEM_LEAVES};", f"const int STEM_LEAVES = {SHELF_LEAVES};")


def _stalk_vertex(text: str) -> str:
    """The scene's stalk, carried up into its blade (``stalkAt``)."""
    text = _swapped(text, "#version 460 core\n", "#version 460 core\n" + SCENE3D_HASH_GLSL)
    text = _swapped(text, "out vec3 vWorld;", standing(kelp._LEAF_GLSL) + _STALK_GLSL + "out vec3 vWorld;")
    text = _swapped(text, "    vec3 p = kelpStem(k, s);\n", "    vec4 r;\n    KelpLeaf l = kelpLeaf(k, gl_InstanceID, 0, false, r);\n    vec3 p = stalkAt(k, l, s);\n    p += normalize(uEye - p) * 0.03 * smoothstep(0.6, 0.8, s);        // before the blade it runs up\n")
    text = _swapped(text, "kelpStem(k, s + 0.012) - kelpStem(k, max(s - 0.012, 0.0))", "stalkAt(k, l, s + 0.012) - stalkAt(k, l, s - 0.012)")
    return _swapped(text, "float radius = stemRadius(k, s);", "float radius = stalkRadius(k, s);")


def blade_vertices() -> int:
    return kelp.LEAF_COLUMNS * 2 * (BLADE_ROWS + 1) + 2 * (kelp.LEAF_COLUMNS - 1)


#: The relief tiles without the stone's few straight splits: on pale rock in open sun they are long dark hairlines.
SHELF_COMPUTE = {"ground": GROUND_COMPUTE, "plants": PLANTS_COMPUTE,
                 "slabs": _compute(kelp._compute("layout(local_size_x = 8, local_size_y = 8) in;", slabs.SLABS_MAIN)),
                 "relief": _swapped(_swapped(RELIEF_COMPUTE, "h -= 0.018 * split;", ""), " * (1.0 - 0.8 * split)", "")}

_LIGHT_UNIFORMS_GLSL = """
uniform mat4 shelf_light;    // world to the map
uniform vec4 shelf_sun;      // toward the sun; how wide it is (its half width at a distance of one)
"""

# The same stalks and leaves as the scene's, seen from the sun: a stalk's ribbon faces it.
_STALK_GLSL = """
// A stalk's point at u, 0 to 1: the stalk to STALK_ENDS, then up into its blade, whose midrib it is, until it is gone.
const float STALK_ENDS = 0.70, RIB = 0.20;
vec3 stalkAt(KelpPlant k, KelpLeaf l, float u) {
    return u <= STALK_ENDS ? kelpStem(k, max(u, 0.0) / STALK_ENDS) : leafPoint(l, (u - STALK_ENDS) / (1.0 - STALK_ENDS) * RIB, 0.0);
}
float stalkRadius(KelpPlant k, float u) {
    float s = min(u / STALK_ENDS, 1.0);
    return k.radius * mix(1.0, 0.36, s) * sqrt(1.0 - clamp((u - STALK_ENDS) / (1.0 - STALK_ENDS), 0.0, 1.0))
         * (1.0 + 0.30 * (skyNoise2(vec2(s * k.height * 2.3, 31.0 * k.seed), 769u) - 0.5));
}
"""
_FAN_GLSL = f"const float SHADOW_FAN = {SHADOW_FAN:.2f}, SHADOW_BROAD = {SHADOW_BROAD:.2f}, SHADOW_FOOT = {SHELF_HEIGHT + 0.12:.2f};" + """
// A plant's shadow turned round its foot (SHADOW_FAN): where it leaves the rock, not where its root is, deep in the
// crevice, or its shadow would come down on the ledge beside it.
vec3 fanned(vec3 p, KelpPlant k, int plant) {
    vec2 aside = normalize(vec2(-shelf_sun.z, shelf_sun.x) + vec2(1e-5));
    p.xz += aside * SHADOW_FAN * mix(1.75, -0.98, pow(k.stand, 0.7)) * max(p.y - max(k.root.y, SHADOW_FOOT), 0.0);
    return p;
}
"""
_CAST_HEAD = ("#version 460 core\n" + SCENE3D_HASH_GLSL + "uniform vec3 uEye;\n" + _LIGHT_UNIFORMS_GLSL
              + standing(kelp._GRID_GLSL + kelp._STEM_UNIFORMS_GLSL + kelp._STEM_GLSL + kelp._GIVES_GLSL) + kelp._SEEN_GLSL
              + LIGHT_VIEW_GLSL)
_STEM_CAST_VERTEX = _CAST_HEAD + f"const int STEM_RINGS = {kelp.STEM_RINGS};\n" + standing(kelp._LEAF_GLSL) + _STALK_GLSL + _FAN_GLSL + """
void main() {
    KelpPlant k = kelpSeen(gl_InstanceID);
    float s = float(gl_VertexID >> 1) / float(STEM_RINGS), side = float(gl_VertexID & 1) * 2.0 - 1.0;
    vec4 r;
    KelpLeaf l = kelpLeaf(k, gl_InstanceID, 0, false, r);
    vec3 p = fanned(stalkAt(k, l, s), k, gl_InstanceID), along = fanned(stalkAt(k, l, s + 0.012), k, gl_InstanceID)
        - fanned(stalkAt(k, l, s - 0.012), k, gl_InstanceID) + vec3(0.0, 1e-5, 0.0);
    vec3 across = normalize(cross(along, shelf_sun.xyz) + vec3(1e-5, 0.0, 0.0));
    gl_Position = k.height > 0.0 ? lightClip(lightPlace(shelf_light, p + across * side * stalkRadius(k, s) * 2.0)) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""
_LEAF_CAST_VERTEX = _CAST_HEAD + f"""
const int LEAF_ROWS = {BLADE_ROWS};
const int LEAF_COLUMNS = {kelp.LEAF_COLUMNS};
""" + standing(kelp._LEAF_GLSL) + _FAN_GLSL + """
void main() {
    int plant = gl_InstanceID / STEM_LEAVES;
    KelpPlant k = kelpSeen(plant);
    int column = gl_VertexID / (2 * (LEAF_ROWS + 1) + 2), within = gl_VertexID % (2 * (LEAF_ROWS + 1) + 2);
    if (within >= 2 * (LEAF_ROWS + 1)) {
        if (within == 2 * (LEAF_ROWS + 1)) within -= 1; else { ++column; within = 0; }
    }
    vec4 r;
    KelpLeaf l = kelpLeaf(k, plant, gl_InstanceID % STEM_LEAVES, false, r);
    float t = float(within >> 1) / float(LEAF_ROWS);
    vec3 middle = leafPoint(l, t, 0.0), p = leafPoint(l, t, float(column + (within & 1)) / float(LEAF_COLUMNS) * 2.0 - 1.0);
    p = fanned(middle + (p - middle) * mix(1.0, SHADOW_BROAD, smoothstep(0.0, 0.3, t)), k, plant);
    // A stalk's short second blade casts none: a few long shadows with light between them, not a grating.
    gl_Position = k.height > 0.0 && gl_InstanceID % STEM_LEAVES == 0 ? lightClip(lightPlace(shelf_light, p)) : vec4(2.0, 2.0, 2.0, 1.0);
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
    // Where the sun only grazes the stone, looked for from a little off it: never the stone's own next step.
    vec3 place = lightPlace(shelf_light, p + lie * 0.035 * (1.0 - smoothstep(0.10, 0.55, dot(lie, shelf_sun.xyz))));
    vec2 texels = vec2(textureSize(uShelfStands, 0)), slope = lightSlope(shelf_light, lie, texels);
    float turn = 6.2831853 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    float gap = lightDepthGap(uShelfStands, place, slope, vec2(shelf_map.y), int(shelf_map.z), turn);
    if (gap <= 0.0) return 1.0;
    // Hard where it touches; wide and pale far from what casts it, whose light the water has filled in from all round.
    float wide = shelf_sun.w * gap * shelf_map.x, off = gap * shelf_map.x / length(vec3(shelf_light[0][0], shelf_light[1][0], shelf_light[2][0]));
    float left = lightDepthLit(uShelfLit, place, slope, vec2(clamp(wide, 1.0 / texels.x, shelf_map.y)), int(shelf_map.w), turn);
    return 1.0 - (1.0 - left) * mix(1.0, 0.74, smoothstep(4.0, 16.0, off));
}
"""
_KELP_MAP_GLSL = _LIT_GLSL + """
uniform vec4 shelf_map;
float shelfPast(vec3 p) {
    vec3 place = lightPlace(shelf_light, p + shelf_sun.xyz * 0.45);          // clear of its own folds
    return lightDepthLit(uShelfLit, place, vec2(0.0), 0.0032 * vec2(1.0), int(shelf_map.w), 0.0);   // wider than the map's own steps
}
"""
#: The shadows each draw is built with: from the map, or none (the text then has no map in it).
SHADOWS = ("map", "none")

# The one far sun over everything that stands there, in place of the habitat's window and its light grid. Every text of
# the shelf's takes its light and the water before it from here.
#: How far down the current the light the surface gathers goes for one of its travel: as its longest swell does.
NET_PACE = 1.6
_WINDOW = "float habitatLight(vec3 p, float gather, out vec3 toward) {"
_SUN_GLSL = _LIGHT_UNIFORMS_GLSL + """
uniform vec3 shelf_stone;    // the ledge's own colour
uniform vec3 shelf_look;     // how dark a shadow lies; the caustics' strength; how many of the net's squares a unit holds
// Where the light at a place came through the surface; it moves with it, so fast (units a unit of its travel).
vec2 shelfLean(vec3 p) { return p.xz - shelf_sun.xz / max(shelf_sun.y, 0.2) * p.y; }
vec2 shelfPace() { return -""" + f"{NET_PACE:.2f}" + """ * uKelpAlong; }
""" + "/*SHADOW*/" + _WINDOW + """
    toward = shelf_sun.xyz;
    habitatArrives = mix(1.0, shelfPast(p), 0.65 * shelf_look.x);      // a thin blade lets some of it by
    habitatOpen = uLightStrength * 1.25;
    return habitatArrives * habitatOpen;
}
"""
_GRID_SAMPLER = "uniform sampler3D uKelpShade;    // how much of the light arrives (``SHADE_GRID_GLSL``)\n"
#: How much of the water between it and the eye the shelf is seen through: near the stand little, far out all of it, so
#: the ledge's end goes into the water's own blue and the reef behind it is a shape in the haze.
_CLEAR = "mix(0.38, 0.80, smoothstep(12.0, 46.0, distance(p, uEye)))"


# A thin blade in open sun: an even light through it, the surface's own net soft on it, and yellow where a deep forest's
# leaf is green.
_BLADE_LOOK = (
    ("float strand = 1.0 - abs(2.0 * skyNoise2(k.drawn, vec2(0.10, -0.07), uSurfaceTravel, 761u) - 1.0), cross_ = 1.0 - abs(2.0 * skyNoise2(k.drawn * 1.7 + 13.0, vec2(-0.09), uSurfaceTravel, 769u) - 1.0);\n    float net = pow(strand, 7.0) + 0.6 * pow(cross_, 9.0);",
     "vec2 net_at = shelfLean(p) * shelf_look.z;\n    float net = netRead(net_at * 0.7 + clockFract(uSurfaceTravel, shelfPace() * shelf_look.z * 0.7), dFdx(net_at), dFdy(net_at), 0.6, 2.4);"),
    ("light *= 0.36 + 2.1 * net * (1.0 - smoothstep(0.02, 0.10, look.net) * 0.8);",
     "light *= mix(0.52, 1.12, smoothstep(0.34, 0.64, skyNoise2(vec2(t * 11.0 + 37.0 * seed, 1.5 * v), vec2(0.0, 0.12), uKelpSway, 889u))) + 0.32 * shelf_look.y * (net - 0.75);"),
    ("float thin = clamp(mix(0.42, k.blade.z, 0.70) * (0.60 + 0.8 * broad) * (0.75 + 0.5 * t), 0.0, 1.4);",
     "float rib = exp(-v * v * 260.0) * (1.0 - t), thin = clamp(mix(0.66, k.blade.z, 0.30) * (0.62 + 0.75 * broad) * (0.85 + 0.4 * t), 0.0, 1.4) * (1.0 - 0.55 * rib);"),
    ("+ outward * up * k.blade.y) * 1.25);", "+ outward * up * k.blade.y) * 0.45);"),
    ("mix(vec3(0.62, 0.84, 0.70), vec3(1.24, 1.06, 0.56), smoothstep(0.22, 0.95, thin));",
     "mix(vec3(0.46, 0.55, 0.18), vec3(1.02, 0.86, 0.36), smoothstep(0.22, 0.95, thin));"),
    ("through = 0.22 + 0.78 * abs(facing);", "through = 0.16 + 0.84 * abs(facing) * abs(facing);"),
    # Against the sun it glows; away from it a blade is olive.
    ("float forward = 0.55 + 1.0 * pow(max(dot(-eye, toward), 0.0), 3.0)",
     "float forward = 0.40 + 1.5 * pow(max(dot(-eye, uSunBelow), 0.0), 5.0) + 0.6 * pow(max(dot(-eye, uSunBelow), 0.0), 40.0)"),
)
_LEAF_HEAD = "struct LeafLook {"
_CRESTS = ("* crest * light * 1.2 *", "* 0.0 *")                              # no beads of light on it: lone white dots here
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
        text = _swapped(_swapped(text, *_SCALLOPS), *_CRESTS)
    for old, new in _BLADE_LOOK if "vec3 leafLight(" in text else _STALK_LOOK if "vec3 stemLight(" in text else ():
        text = _swapped(text, old, new)
    if "vec3 leafLight(" in text:
        text = _swapped(text, _LEAF_HEAD, NET_READ_GLSL + "uniform vec2 uKelpSway;\n" + _LEAF_HEAD)
    return text


_HEAD, _MAIN = kelp.HABITAT_SOURCES["rock"].split("void main() {", 1)
ROCK_MAIN = NET_READ_GLSL + _CUTS_GLSL + """
// Noise laid on from above, and through the rock itself where a side is broken, so nothing is drawn out down it.
float grainOf(vec3 p, float size, float broken, uint seed) {
    float a = broken < 1.0 ? skyNoise2(p.xz * size, seed) : 0.0, b = broken > 0.0 ? skyNoise3(p * size, seed) : 0.0;
    return mix(a, b, broken);
}
float patchOf(vec3 p, float size, float broken, uint seed) {
    float a = broken < 1.0 ? skyFbm2(p.xz * size, 4, seed) : 0.0, b = broken > 0.0 ? skyFbm3(p * size, 3, seed) : 0.0;
    return mix(a, b, broken);
}
void main() {
    float wideX = length(dFdx(vWorld)), wideY = length(dFdy(vWorld)), footprint = mix(min(wideX, wideY), max(wideX, wideY), 0.25) * lensSoft(vWorld);
    vec3 lie = normalize(vNormal), toward = shelf_sun.xyz;
    // The habitat's stone relief at two sizes, turned against each other, so the tile never shows: small on the worn top,
    // rough on the broken sides.
    float slab = step(3.0, vHollow), sunk = 0.0, arrives = 1.0, held = 1.0;
    vec3 place = vWorld;
    // A crevice: two walls that meet, found by the eye's own way down between them, so it is as deep and as wide as it
    // looks. The wall that faces the sun is lit from its lip down to where the other's shade falls on it.
    vec2 across, cut = slab > 0.0 ? vec2(1e3, 0.0) : ledgeCut(vWorld.xz, 0.4, across);
    float ragged = 1.0 + 0.55 * (skyNoise2(vWorld.xz * 11.0, 919u) - 0.5), wide_ = cut.y * ragged, e = cut.x / max(wide_, 1e-4);
    if (wide_ > 0.004 && abs(e) < 2.2) {
        const float STEEP = 2.3;                                       // how deep, of half its width
        float there = min(wide_ / max(footprint, 1e-4), 1.0), off = cut.x;
        if (abs(e) < 1.0) {
            vec3 way = normalize(vWorld - uEye);
            float deep = STEEP * wide_, along = dot(way.xz, across) / max(-way.y, 0.12), right = 1.0 + along * STEEP, left = 1.0 - along * STEEP;
            float down = min(right > 1e-3 ? deep * (1.0 - e) / right : 1e3, left > 1e-3 ? deep * (1.0 + e) / left : 1e3);
            down = clamp(down, 0.0, deep);
            off += along * down;
            place += way * (down / max(-way.y, 0.12));
            sunk = down / deep;
            // Up from there toward the sun: over the other lip, or into the wall under it.
            float leans = dot(toward.xz, across), gap = abs(leans) > 1e-3 ? (sign(leans) * wide_ - off) / leans : 1e3;
            arrives = mix(1.0, smoothstep(-0.05, 0.22, (gap * toward.y - down) / deep), there);
            held = mix(1.0, mix(0.12, 1.0, pow(1.0 - sunk, 1.4)), there);
        }
        // Its walls, and its lips worn round over about half its width more.
        float tilt = abs(e) < 1.0 ? STEEP : 1.3 * pow(1.0 - (abs(e) - 1.0) / 1.2, 2.0);
        lie = normalize(lie - vec3(across.x, 0.0, across.y) * sign(off) * tilt * there);
    }
    float broken = 1.0 - smoothstep(0.55, 0.92, lie.y), solid = max(max(broken, slab), step(0.001, sunk));
    Stone fine = stoneAt(place * 1.7, lie, footprint * 1.7);
    vec3 turned = vec3(0.8 * place.x - 0.6 * place.z, place.y, 0.6 * place.x + 0.8 * place.z) * 0.62 + 5.3;
    Stone broad = stoneAt(turned, normalize(vec3(0.8 * lie.x - 0.6 * lie.z, lie.y, 0.6 * lie.x + 0.8 * lie.z)), footprint * 0.62);
    vec3 wide = vec3(0.8 * broad.rise.x + 0.6 * broad.rise.z, broad.rise.y, -0.6 * broad.rise.x + 0.8 * broad.rise.z);
    vec3 rise = mix(0.70, 0.90, broken) * fine.rise + mix(0.42, 0.65, broken) * wide;
    // Where a slab turns out of the sun its grain would draw the last of the light out into streaks.
    rise *= mix(1.0, mix(0.30, 1.0, smoothstep(0.05, 0.50, abs(dot(lie, toward)))), slab);
    vec3 n = normalize(lie - (rise - lie * dot(rise, lie)));
    float open_ = 0.6 * fine.open_ + 0.4 * broad.open_, lies = min(vHollow - 4.0 * slab, 1.0);
    // Weathered: broad paler and browner patches, pits where silt has gathered, a fine grain.
    float patch_ = patchOf(place, 0.55, solid, 853u), silt = smoothstep(0.42, 0.74, patchOf(place, 2.3, solid, 855u));
    float near_ = 1.0 - smoothstep(0.012, 0.05, footprint), grain = 0.5, pits = 0.0;
    if (near_ > 0.0) {
        grain = mix(0.5, grainOf(place, 23.0, solid, 857u) * 0.6 + grainOf(place, 57.0, solid, 858u) * 0.4, near_);
        pits = smoothstep(0.66, 0.98, grainOf(place, 21.0, solid, 867u)) + 0.8 * smoothstep(0.66, 0.98, grainOf(place, 61.0, solid, 869u));
    }
    pits *= 1.0 - smoothstep(0.012, 0.045, footprint);
    vec3 stone = shelf_stone * mix(0.86, 1.06, smoothstep(0.30, 0.70, patch_)) * mix(0.82, 1.14, grain) * (1.0 - 0.16 * min(pits, 1.0))
               * mix(vec3(1.0), vec3(0.84, 0.77, 0.66), 0.40 * silt) * mix(vec3(0.94, 0.91, 0.87), vec3(1.0), smoothstep(0.1, 0.7, open_));
    // The surface gathers the sun into a net (``extruded_bubble_shelf_net``) that slides over the rock with it.
    vec2 lean = shelfLean(vWorld), pace = shelfPace(), net_at = lean * shelf_look.z, goes = pace * shelf_look.z, net_x = dFdx(net_at), net_y = dFdy(net_at);
    float sunlight = 1.0;
    if (shelf_look.y > 0.0) {
        // How deep the water gathered it changes from place to place: here bright threads, there soft cells of light. The
        // square is bent and read a second time, larger and turned, for its bunches: it never shows that it repeats.
        vec2 warp = vec2(skyFbm2(lean * 0.16, pace * 0.16, uSurfaceTravel, 2, 859u), skyFbm2(lean * 0.16 + 7.7, pace * 0.16, uSurfaceTravel, 2, 863u)) - 0.5;
        float deep = smoothstep(0.36, 0.60, skyFbm2(lean * 0.21 + vec2(0.0, 3.1), pace * 0.21, uSurfaceTravel, 2, 865u));
        vec2 bent = net_at + 0.16 * warp, runs = clockFract(uSurfaceTravel, goes);
        float net = netRead(bent + runs, net_x, net_y, 0.25 + 0.75 * deep, 1.1);
        // The chop's own smaller net between the threads, and the light they shed round them in the water.
        net = 0.62 * net + 0.24 * netRead(vec2(0.28 * bent.x - 0.96 * bent.y, 0.96 * bent.x + 0.28 * bent.y) * 1.9
                                     + clockFract(uSurfaceTravel, vec2(0.28 * goes.x - 0.96 * goes.y, 0.96 * goes.x + 0.28 * goes.y) * 1.9), net_x * 1.9, net_y * 1.9, 0.9, 1.1)
            + 0.20 * netSoft(bent + runs, 1.0, 4.4);
        float bunch = netSoft(vec2(0.8 * net_at.x - 0.6 * net_at.y, 0.6 * net_at.x + 0.8 * net_at.y) * 0.37 + 0.3
                              + clockFract(uSurfaceTravel, vec2(0.8 * goes.x - 0.6 * goes.y, 0.6 * goes.x + 0.8 * goes.y) * 0.37), 0.0, 4.6);
        net *= mix(0.55, 1.45, smoothstep(0.75, 1.30, bunch));
        // On an upright side the leaning light draws it out into streaks: there it is an even light.
        net = mix(1.0, net, smoothstep(0.25, 0.70, lie.y));
        sunlight = mix(mix(1.0, 0.40 + 0.66 * net + 0.12 * net * net, shelf_look.y), 0.62, smoothstep(0.0, 0.25, sunk));   // none gathers in a gap
    }
    float face = max(dot(n, toward), 0.0) * smoothstep(-0.05, 0.12, dot(lie, toward)) * arrives;
    float lit = face > 0.0 ? mix(1.0, shelfLit(vWorld, lie), shelf_look.x) : 0.0;
    // The water's own light, most of it scattered back pale by the ledge itself: a shadow is grey, a little blue.
    vec3 water = basinMedium(vec3(n.x, abs(n.y), n.z), 0.0);
    vec3 round_ = (mix(water, vec3(dot(water, vec3(0.30, 0.45, 0.25))), 0.62) * 1.5 + uLightColour * 0.035 * uLightStrength) * (0.55 + 0.45 * n.y);
    // Under a blade the bright water it hides is missing too.
    // What is left there is the water's own blue, where the rock lies open to it.
    // As far as the sun would reach the face: no step where it turns from it.
    round_ *= mix(vec3(1.0), mix(vec3(0.66), vec3(0.48, 0.61, 0.76), smoothstep(0.50, 0.85, min(n.y, lie.y)) * (1.0 - smoothstep(0.0, 0.2, sunk))),
                  (1.0 - lit) * smoothstep(0.0, 0.35, face));
    vec3 warm = uLightColour * vec3(1.20, 1.0, 0.74);                   // what sunlight is once the ledge has thrown it about
    vec3 colour = stone * (warm * uLightStrength * 2.05 * face * lit * sunlight + round_ * 1.15)
                * mix(0.26, 1.0, lies) * mix(mix(0.74, 0.55, broken), 1.0, open_) * held;
    habitatSolid(colour, vWorld);
}
"""


# The slabs of the broken front: the ground's own fragment over the points they were settled as. A slab goes down with the
# ledge where that gives way to the eye.
_SLAB_VERTEX = "#version 460 core\n" + kelp._VIEW_GLSL + slabs.SLAB_POINT_GLSL + kelp._PLACE_GLSL + standing(kelp._GIVES_GLSL) + """
out vec3 vWorld;
out vec3 vNormal;
out float vHollow;
void main() {
    int at = slabPoint(gl_VertexID, gl_InstanceID);
    vec4 a = kelpSlabs[at], b = kelpSlabs[at + 1];
    float cap = kelpCap(a.xz);
    vWorld = vec3(a.x, a.y + kelpStands(cap, b.w, kelpKept(cap, b.w)) - b.w, a.z);
    vNormal = b.xyz;
    vHollow = a.w + 4.0;                                     // a slab's own: the ledge's joints are not drawn on it
    gl_Position = kelpClip(vWorld);
}
"""
_SLAB_CAST_VERTEX = ("#version 460 core\nuniform vec3 uEye;\n" + _LIGHT_UNIFORMS_GLSL + slabs.SLAB_POINT_GLSL + standing(kelp._GIVES_GLSL) + LIGHT_VIEW_GLSL + """
void main() {
    int at = slabPoint(gl_VertexID, gl_InstanceID);
    vec4 a = kelpSlabs[at], b = kelpSlabs[at + 1];
    float cap = kelpCap(a.xz);
    gl_Position = lightClip(lightPlace(shelf_light, vec3(a.x, a.y + kelpStands(cap, b.w, kelpKept(cap, b.w)) - b.w, a.z)));
}
""")


def shelf_vertices() -> AsWritten:
    """The three draws' vertex texts on this ground, not yet converted."""
    texts = {f"{name}_vertex": standing(kelp.HABITAT_SOURCES[f"{name}_vertex"]) for name in ("rock", "stem", "leaf")}
    return AsWritten({**texts, "stem_vertex": _stalk_vertex(texts["stem_vertex"]), "slab_vertex": _SLAB_VERTEX})


def draw_family():
    """The scene's three draws, each with its shadow and without, converted: ({key: text}, their one block)."""
    sources = {**kelp.HABITAT_SOURCES, "rock": _HEAD + ROCK_MAIN}
    texts = shelf_vertices()
    for name in ("rock", "stem", "leaf"):
        mapped = _ROCK_MAP_GLSL + "float shelfPast(vec3 p) { return 1.0; }\n" if name == "rock" else _KELP_MAP_GLSL
        texts |= {f"{name}_map": _sunlit(sources[name], mapped), f"{name}_none": _sunlit(sources[name], _NONE_GLSL)}
    programs = tuple((f"{name}_vertex", (f"{name}_{shadow}",)) for name in ("rock", "stem", "leaf") for shadow in SHADOWS)
    programs += (("slab_vertex", ("rock_map",)),)
    return portable_family(texts, programs, block="EbShelf", samplers=SHELF_SAMPLERS)


#: What the music does to the surface over the ledge: one member more in its water's block (``SURFACE_FIELD``).
_SURFACE_MEMBER = "    vec4 shelf_surface;       // how high its swells stand and how much it glints, 0 at rest\n"


def with_surface(text: str) -> str:
    """A converted fullscreen text whose block carries it."""
    start = text.index("uniform EbFullscreen {")
    end = text.index("\n};", start) + 1
    return text[:end] + _SURFACE_MEMBER + text[end:]


# The water behind: the sun stands in it as a glare that whitens the corner it is in, and the surface over it is bright,
# broken by its waves, down to a last line of light far out.
_SHELF_WATER_GLSL = """
// Its waves: long calm swells with a little chop on them; ``calm``: the same with less of the chop.
vec3 shelfSwell(vec2 p, vec2 t, float footprint, out vec3 calm) {
    vec2 rise = vec2(0.0), swell = vec2(0.0);
    float amplitude = 0.56, wave = 3.0, turn = 1.35;
    for (int i = 0; i < 7; ++i) {
        // The music lifts the chop, and less the swells under it: those alone would open one wide flat window.
        float high = amplitude * (1.0 + shelf_surface.x * (i < 2 ? 0.18 : 0.50));
        float keep = 1.0 - smoothstep(0.35, 0.8, footprint / wave);
        if (keep <= 0.0) break;
        mat2 m = mat2(cos(turn), sin(turn), -sin(turn), cos(turn));
        vec2 stretch = vec2(1.0, 0.62) / wave;
        vec3 w = placedWave((m * p) * stretch + 5.7 * float(i), (m * SURFACE_WAY) * (0.6 + 0.25 * float(i)) * stretch, t, 947u + uint(i));
        vec2 slope = high * keep * ((w.yz * stretch) * m);
        rise += slope;
        swell += slope * (i < 2 ? 1.0 : 0.42);
        amplitude *= 0.51; wave *= 0.52; turn += i % 2 == 0 ? 0.55 : -0.8;
    }
    calm = normalize(vec3(-swell.x * 1.6, 1.0, -swell.y * 1.6));
    return normalize(vec3(-rise.x * 1.6, 1.0, -rise.y * 1.6));
}
vec3 shelfWater(vec3 ray, vec3 rayOrigin, float shafts) {
    vec3 medium = basinMedium(ray, shafts);
    float away = 1.0 - max(dot(ray, uSunBelow), 0.0);
    vec3 white = mix(uLightColour, vec3(1.0), 0.5);
    // Beams stand out all round it, each its own length and breadth, slowly passing; Light Rays sets how strongly.
    vec3 side = normalize(cross(uSunBelow, vec3(0.0, 1.0, 0.0))), up = cross(side, uSunBelow);
    float round_ = atan(dot(ray, side), dot(ray, up)), beams = 0.0, passing = 0.6 * uTime;
    for (int i = 0; i < 2; ++i) {                            // read twice, a turn apart, so it closes without a seam
        float at = round_ + 6.2831853 * float(i), share = i == 0 ? smoothstep(-3.1415927, -2.2, round_) : 1.0 - smoothstep(-3.1415927, -2.2, round_);
        if (share <= 0.0) continue;
        float broad = skyNoise2(vec2(at * 4.3 + 0.05 * passing, 0.05 * passing), 881u), fine = skyNoise2(vec2(at * 13.0 - 0.09 * passing, 4.0), 883u);
        beams += share * smoothstep(0.42, 0.80, 0.62 * broad + 0.38 * fine) * (0.5 + skyNoise2(vec2(at * 31.0, 0.12 * passing), 887u));
    }
    float near_ = exp(-away * 24.0);
    vec3 pale = mix(uShaftColour, uWater * 2.0, 0.45);
    vec3 glare = uLightStrength * (white * (5.0 * exp(-away * 800.0) + 0.75 * exp(-away * 190.0) + 0.17 * near_)
                                   + pale * 0.17 * exp(-away * 5.5)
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
    float window = mix(0.80, 0.49, smoothstep(0.10, 0.42, ray.y));      // how squarely the eye must meet a face to see through it
    for (int i = 0; i < 4; ++i) {
        vec3 calm, n = shelfSwell((hit + strip * ((float(i) + 0.5) / 4.0 - 0.5)) * 0.36, uSurfaceTravel, foot * 0.36, calm);
        // Seen from below, the sky comes through only where a wave's face is turned to the eye past the angle at which water
        // mirrors: a few wide windows overhead, their edges broken by the chop. All else mirrors the water and the ledge.
        vec3 mirrored = reflect(ray, -n);
        float tip = dot(-n.xz, sunward), turned = dot(ray, calm);
        float beam = max(dot(normalize(ray + 0.75 * vec3(-n.x, 0.0, -n.z)), uSunBelow), 0.0);
        vec3 below = uWater * (0.50 + 0.60 * smoothstep(-0.85, 0.1, mirrored.y)) + uShaftColour * 0.05 * smoothstep(0.1, 0.6, turned);
        // At a window's edge the sky is squeezed and dim, and the chop bends what is in it: never one flat white.
        float chop = dot(ray, n) - turned, met = turned + (0.42 + 0.22 * shelf_surface.x) * chop, open_ = smoothstep(window - 0.01, window + 0.07, met), within = smoothstep(window, window + 0.30, met);
        // The wider it opens to the music the less its middle blinds, so the ripples show in it to its brightest place.
        // Round the sun, which is as bright as can be, the music adds nothing.
        float rippled = clamp(1.0 + (0.6 + 4.4 * shelf_surface.x) * chop, 0.22, 1.12) * (1.0 - 0.60 * shelf_surface.x * within * within), far_ = smoothstep(0.015, 0.16, away);
        sum += below * mix(0.62, 0.74, exp(-away * 3.0)) + mix(uSkyTint, vec3(1.0), 0.15 + 0.55 * within) * uSurfaceGain * open_ * rippled * (1.0 + far_ * (0.10 * shelf_surface.x + 0.14 * shelf_surface.y)) * (0.12 + 0.88 * within * within + 0.16 * exp(-away * 2.6))
             + white * uSurfaceGain * (1.0 + 1.2 * far_ * shelf_surface.y) * (3.2 * pow(beam, 150.0) + 0.55 * pow(beam, 40.0) + 0.07 * pow(beam, 12.0)) * smoothstep(-0.05, 0.25, tip + 0.1);
    }
    float seen = exp(-distance_ * mix(0.055, 0.022, exp(-away * 2.2))) * smoothstep(0.015, 0.10, ray.y);
    return mix(medium, sum * 0.25, seen) + glare;
}
"""


def shelf_backdrop(text: str) -> str:
    """The backdrop's converted text with the shelf's water in it."""
    text = with_surface(current_surface(text))
    text = _swapped(text, "vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);", "vec3 colour = shelfWater(ray, rayOrigin, shafts);")
    return _swapped(text, "void main() {", _SHELF_WATER_GLSL + "void main() {")


def cast_family():
    return portable_family({"stem_vertex": _STEM_CAST_VERTEX, "leaf_vertex": _LEAF_CAST_VERTEX, "slab_vertex": _SLAB_CAST_VERTEX, "cast": CAST_FRAGMENT},
                           (("stem_vertex", ("cast",)), ("leaf_vertex", ("cast",)), ("slab_vertex", ("cast",))), block="EbShelfCast",
                           samplers=SHELF_SAMPLERS)


__all__ = ["BLADE_LONGEST", "SHADOWS", "SHELF_COMPUTE", "SHELF_HEIGHT", "SHELF_HIGH", "SHELF_LEAVES", "SHELF_LOW", "SHELF_MAP",
           "SHELF_STEMS", "STALK_TALLEST", "STAND_PLACE", "STAND_REACH", "cast_family", "draw_family", "shelf_backdrop",
           "shelf_vertices", "standing", "with_surface"]
