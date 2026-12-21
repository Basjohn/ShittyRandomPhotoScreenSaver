"""Extruded Bubble's sunlit shelf: a pale ledge with a sparse stand of kelp, whose fronds cast shadows with edges (N4.h,
Canopy Cut).

The habitat's own texts (``extruded_bubble_habitat``) with three things of their own: the ground is a ledge and the
stand grows at one side of it; the stalks and leaves are drawn a second time into a depth map, from the sun
(``rendering.native.light_fit``), bent by the same ``kelpStem`` and ``leafPoint``; and the rock is pale, lit by one far
sun through the moving surface and shaded by that map (``light_view_glsl``). Vulkan only.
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
#: Where the stand is rooted (world x and z) and how far its plants stand from there.
STAND_PLACE, STAND_REACH = (-10.4, 1.0), 2.3
#: The ledge's height, and what the map must cover of it (world x and z, low and high).
SHELF_HEIGHT = -4.0
SHELF_LOW, SHELF_HIGH = (-12.0, -14.0), (16.0, 14.0)


def _swapped(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the habitat's text holds {old[:40]!r} once")
    return text.replace(old, new)


def _function(text: str, head: str, body: str) -> str:
    """``text`` with the function that starts with ``head`` replaced by ``body`` (it ends at the first closing brace that
    starts a line)."""
    start = text.index(head)
    return text[:start] + body.strip("\n") + "\n" + text[text.index("\n}\n", start) + 3:]


# The ledge: its near left edge is broken, its far edge falls away into the water, and between them it only swells.
_BANK_GLSL = """
float shelfInside(vec2 p) {
    float broken = 1.3 * (skyFbm2(p * 0.55 + 3.0, 3, 811u + kelp_seed) - 0.5) + 0.5 * (skyFbm2(p * 1.9, 2, 813u) - 0.5);
    float near_ = dot(p - vec2(-7.4, 4.6), normalize(vec2(0.86, -0.50))) + 1.6 * broken;
    float far_ = p.y + 13.0 + 2.0 * (skyFbm2(vec2(p.x * 0.22, 5.0), 3, 817u) - 0.5) - 0.10 * p.x;
    return min(near_, far_);
}
float kelpBank(vec2 p) {
    float top = """ + f"{SHELF_HEIGHT:.2f}" + """ + 0.9 * (skyFbm2(p * 0.13 + 1.7, 2, 821u) - 0.5) + 0.035 * p.x;
    float inside = shelfInside(p), away = max(-inside, 0.0);
    // Off the ledge the rock steps down, twice, then falls away.
    float drop = 0.75 * smoothstep(0.0, 0.55, away) + 0.55 * smoothstep(1.1, 1.7, away) + 2.6 * smoothstep(2.4, 6.0, away);
    return top - drop;
}
"""
_ROCKS_GLSL = """
float kelpRocks(vec2 p) {
    vec2 warp = vec2(skyFbm2(p * 0.6, 3, 823u), skyFbm2(p * 0.6 + 5.1, 3, 827u)) - 0.5;
    float swell = 0.30 * (skyFbm2(p * 0.42 + warp, 3, 829u) - 0.5) + 0.16 * (skyFbm2(p * 1.5 + 2.0 * warp, 4, 831u) - 0.5);
    // Bedding: low steps that run along the ledge, and a few long worn cracks.
    float bed = p.y * 0.55 + 0.16 * p.x + 1.9 * warp.x, stepped = 0.07 * (smoothstep(0.60, 0.92, fract(bed)) - fract(bed));
    float crack = 1.0 - smoothstep(0.0, 0.035, abs(skyFbm2(p * 0.33 + 0.8 * warp + 9.0, 3, 837u) - 0.5));
    return kelp_boulders * (swell + stepped - 0.09 * crack);
}
"""


def _compute(text: str) -> str:
    return _function(_function(text, "float kelpBank(vec2 p) {", _BANK_GLSL), "float kelpRocks(vec2 p) {", _ROCKS_GLSL)


GROUND_COMPUTE = _compute(kelp.GROUND_COMPUTE)
# One stand, its plants tall and thin, their leaves long: the first stands of the count are drawn, the rest never grow.
PLANTS_COMPUTE = _function(_compute(kelp.PLANTS_COMPUTE), "void main() {", f"""
const vec2 STAND_PLACE = vec2({STAND_PLACE[0]:.2f}, {STAND_PLACE[1]:.2f});
const float STAND_REACH = {STAND_REACH:.2f};
""" + """
void main() {
    int i = int(gl_GlobalInvocationID.x);
    if (i >= STEMS + TUFTS) return;
    vec4 rows[3] = vec4[3](vec4(0.0), vec4(0.0), vec4(0.0));
    if (i < STEMS) {
        uint own = uint(i) * 197u + 3u;
        float turn = 2.39996 * float(i) + 6.2831853 * kelpRandom(own, 44u), reach = STAND_REACH * sqrt((float(i) + 0.4) / 8.0);
        vec2 p = STAND_PLACE + reach * vec2(cos(turn), 0.8 * sin(turn));
        float h = kelpHeight(p), vary = kelpRandom(own, 47u), seed = kelpRandom(own, 46u);
        float tall = mix(2.6, 5.0, vary) * kelp_height;
        vec2 lean = vec2(0.10, -0.02) + 0.22 * vec2(kelpRandom(own, 50u) - 0.5, kelpRandom(own, 51u) - 0.5);
        rows[0] = vec4(p.x, h - 0.12, p.y, tall);
        rows[1] = vec4(lean, 6.2831853 * kelpRandom(own, 52u), seed);
        rows[2] = vec4(kelpRocks(p), 0.050, mix(5.0, 7.5, kelpRandom(own, 54u)), kelpRandom(own, 55u));
    }
    for (int r = 0; r < PLANT_ROWS; ++r) kelpPlants[i * PLANT_ROWS + r] = rows[r];
}
""")

# The ledge never gives way under the eye: the camera stands over it.
_CAP = "return uEye.y - 4.1 - 4.2 * t + aside * (0.66 + 0.012 * aside);"


# A short stalk draws out into one long blade that winds as it trails, and now and then a second lower down: few and
# far apart, so each one's shadow can be told from the next.
_BLADE = "KelpLeaf kelpLeaf(KelpPlant k, int plant, int leaf, bool tuft, out vec4 r) {"
_BLADE_GLSL = _BLADE + """
    uint key = uint(plant) * 64u + uint(leaf);
    r = vec4(sceneRandom(key, 3u, 71u), sceneRandom(key, 5u, 73u), sceneRandom(key, 7u, 79u), sceneRandom(key, 11u, 83u));
    float grown = tuft || leaf > 1 ? 0.0 : leaf == 0 ? 1.0 : 0.62 * step(0.5, r.x);
    KelpLeaf l;
    l.base = kelpStem(k, leaf == 0 ? 0.97 : 0.5);
    l.out_ = normalize(0.45 * uKelpAlong + 1.7 * vec2(0.5 * r.y, r.z - 0.5));
    l.length_ = k.leaf * mix(0.8, 1.15, r.z) * grown * uKelpLeaf;
    l.width = 0.046 * l.length_ * mix(0.8, 1.2, r.w);
    l.rise = mix(1.05, 1.45, r.x) - 0.5 * uKelpCurrent.y;
    l.curl = mix(0.1, 0.8, r.y);
    l.roll = 4.0 * (r.w - 0.5);
    l.seed = r.z;
    l.wiry = 0.45;
    return l;
}
"""


def bladed(text: str) -> str:
    return _function(text, _BLADE, _BLADE_GLSL)


def standing(text: str) -> str:
    """A habitat text whose ground keeps its height wherever the eye is, and whose stalks carry long blades."""
    text = _swapped(text, _CAP, "return uEye.y - 0.6;")
    return bladed(text) if _BLADE in text else text


SHELF_COMPUTE = {"ground": GROUND_COMPUTE, "plants": PLANTS_COMPUTE,
                 "shade_count": standing(kelp.SHADE_COUNT_COMPUTE), "shade_sweep": standing(kelp.SHADE_SWEEP_COMPUTE)}

_LIGHT_UNIFORMS_GLSL = """
uniform mat4 shelf_light;    // world to the map
uniform vec4 shelf_sun;      // toward the sun; how wide it is (its half width at a distance of one)
"""

# The same stalks and leaves as the scene's, seen from the sun: a stalk's ribbon faces it.
_CAST_HEAD = ("#version 460 core\n" + SCENE3D_HASH_GLSL + "uniform vec3 uEye;\n" + _LIGHT_UNIFORMS_GLSL + kelp._GRID_GLSL
              + kelp._STEM_UNIFORMS_GLSL + kelp._STEM_GLSL + standing(kelp._GIVES_GLSL) + kelp._SEEN_GLSL + LIGHT_VIEW_GLSL)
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
const int LEAF_ROWS = {kelp.LEAF_ROWS};
const int LEAF_COLUMNS = {kelp.LEAF_COLUMNS};
""" + bladed(kelp._LEAF_GLSL) + """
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

# How much of the sun reaches a place of the rock: what the fronds leave of it, its edge as wide as the sun is over how
# far off the frond stands.
SHADOW_NONE_GLSL = "float shelfLit(vec3 p, vec3 lie) { return 1.0; }\n"
SHADOW_MAP_GLSL = LIGHT_VIEW_GLSL + LIGHT_DEPTH_GLSL + """
uniform sampler2DShadow uShelfLit;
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

_HEAD, _MAIN = kelp.HABITAT_SOURCES["rock"].split("void main() {", 1)
ROCK_HEAD, ROCK_MAIN = _HEAD + _LIGHT_UNIFORMS_GLSL + """
uniform vec3 shelf_stone;    // the ledge's own colour
uniform vec4 shelf_look;     // the sun's strength, the water's light round it, the caustics' strength, their size
uniform float shelf_water;   // how much of the water between it and the eye the ledge is seen through
""", """
void main() {
    float wideX = length(dFdx(vWorld)), wideY = length(dFdy(vWorld)), footprint = mix(min(wideX, wideY), max(wideX, wideY), 0.25) * lensSoft(vWorld);
    vec3 lie = normalize(vNormal), toward = shelf_sun.xyz;
    // The habitat's stone relief at two sizes, turned against each other, so the tile never shows.
    Stone fine = stoneAt(vWorld, lie, footprint);
    vec3 turned = vec3(0.8 * vWorld.x - 0.6 * vWorld.z, vWorld.y, 0.6 * vWorld.x + 0.8 * vWorld.z) * 0.31 + 5.3;
    Stone broad = stoneAt(turned, normalize(vec3(0.8 * lie.x - 0.6 * lie.z, lie.y, 0.6 * lie.x + 0.8 * lie.z)), footprint * 0.31);
    vec3 wide = vec3(0.8 * broad.rise.x + 0.6 * broad.rise.z, broad.rise.y, -0.6 * broad.rise.x + 0.8 * broad.rise.z);
    vec3 rise = 0.42 * fine.rise + 0.34 * wide, n = normalize(lie - (rise - lie * dot(rise, lie)));
    float open_ = 0.55 * fine.open_ + 0.45 * broad.open_, lies = min(vHollow, 1.0);
    float patch_ = skyFbm2(vWorld.xz * 0.8, 4, 853u), grain = skyNoise2(vWorld.xz * 19.0, 857u);
    vec3 stone = shelf_stone * mix(0.72, 1.12, smoothstep(0.3, 0.7, patch_)) * mix(0.86, 1.08, grain) * mix(vec3(0.92, 0.80, 0.62), vec3(1.0), smoothstep(0.2, 0.6, open_));
    // The surface gathers the sun into a net that slides over the rock, drawn along the way the light leans.
    vec2 lean = vWorld.xz - toward.xz / max(toward.y, 0.2) * vWorld.y;
    vec2 warp = vec2(skyFbm2(lean * 0.5 + 0.05 * uSurfaceTravel, 3, 859u), skyFbm2(lean * 0.5 + 7.7, 3, 863u)) - 0.5;
    float net = waterCaustics((lean * vec2(0.75, 1.0) + 0.9 * warp) * shelf_look.w, uSurfaceTravel * 0.45);
    net *= mix(1.0, 0.25, smoothstep(0.05, 0.22, footprint * shelf_look.w));
    float sunlight = mix(1.0, 0.62 + 2.6 * net, shelf_look.z);
    float face = max(dot(n, toward), 0.0) * smoothstep(-0.05, 0.12, dot(lie, toward)), lit = face > 0.0 ? shelfLit(vWorld, lie) : 0.0;
    // The water's own light, half of it scattered back pale by the ledge itself: a shadow is grey, not the water's hue.
    vec3 water = basinMedium(vec3(n.x, abs(n.y), n.z), 0.0);
    vec3 round_ = (mix(water, vec3(dot(water, vec3(0.30, 0.45, 0.25))), 0.6) * 1.9 + uShaftColour * 0.06) * (0.55 + 0.45 * n.y);
    vec3 colour = stone * (uLightColour * uLightStrength * shelf_look.x * face * lit * sunlight + round_ * shelf_look.y)
                * mix(0.35, 1.0, lies) * mix(0.62, 1.0, open_);
    vec3 behind, seen = habitatSeen(colour, mix(uEye, vWorld, shelf_water), behind);
    FragColor = vec4(seen, 1.0 - lensCircle(distance(uEye, vWorld)) / KELP_LENS_WIDEST);
    Emission = vec4(0.0);
}
"""

#: The shadow's sources the rock can be built with: the map, or none (the text then has no map in it).
SHADOWS = {"map": SHADOW_MAP_GLSL, "none": SHADOW_NONE_GLSL}


def rock_fragment(shadow: str) -> str:
    return ROCK_HEAD + SHADOWS[shadow] + ROCK_MAIN


def draw_family(fragments: dict[str, str]):
    """The scene's three draws and the caster's two, converted: ({key: text}, their one block)."""
    sources = kelp.HABITAT_SOURCES
    texts = {**{f"{name}_vertex": standing(sources[f"{name}_vertex"]) for name in ("rock", "stem", "leaf")},
             "stem": sources["stem"], "leaf": sources["leaf"], **fragments}
    programs = [("stem_vertex", ("stem",)), ("leaf_vertex", ("leaf",)), *(("rock_vertex", (name,)) for name in fragments)]
    return portable_family(texts, tuple(programs), block="EbShelf", samplers=SHELF_SAMPLERS)


def cast_family():
    return portable_family({"stem_vertex": STEM_CAST_VERTEX, "leaf_vertex": LEAF_CAST_VERTEX, "cast": CAST_FRAGMENT},
                           (("stem_vertex", ("cast",)), ("leaf_vertex", ("cast",))), block="EbShelfCast",
                           samplers=SHELF_SAMPLERS)


__all__ = ["SHADOWS", "SHELF_COMPUTE", "SHELF_HEIGHT", "SHELF_HIGH", "SHELF_LOW", "SHELF_MAP", "STAND_PLACE",
           "STAND_REACH", "cast_family", "draw_family", "rock_fragment", "standing"]
