"""Extruded Bubble's Kelp Habitat: rock slopes with rooted kelp under the mode's own water (N6.2).

The native core makes all of it; Python sends a key, counts and the current's few numbers. Two compute entries settle
the habitat once a change (the record's ``kelp_layout``, ``extruded_bubble_values``), and a frame pays for neither:

- ``ground``: one height function of the fixed world (a valley under the open middle, slopes climbing at both sides,
  boulders and ledges) sampled on a grid that is fine where the bubbles are and wide beyond them: each node's height,
  normal and how hollow it lies (``EbKelpGround``);
- ``plants``: each plant tries places in its stand until one is a root zone of that ground outside the open corridor
  (``EbKelpPlants``: root and height, lean, kind, leaves, radius, seed).

Three draws read those buffers in their vertex stages, with no mesh: ``rock`` (the grid, a strip a row), ``stalk`` (a
ribbon facing the eye, shaded round) and ``leaf`` (a strip five points wide, curved in closed form and attached at its
stalk's own bent point, so it never comes loose). The bend is worked out from the rest pose each frame (``kelpStem``).

Everything is lit from the bright window in the surface over the valley. A leaf is thin: light behind it comes through
it. The water between the eye and a surface veils it toward the backdrop's own water (``basinMedium``, the one function
both read). Vulkan only: the Python OpenGL renderer draws the mode without it.
"""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_program import (
    BASIN_MEDIUM_GLSL, EB_SAMPLERS, SHAFT_SAMPLING_GLSL)
from rendering.gl_programs.extruded_bubble_light_grid import (
    SHADE, SHADE_COUNT, SHADE_GRID_GLSL, SHADE_SIZE,
)
from rendering.gl_programs.extruded_bubble_relief import BLADE_GLSL, RELIEF_COMPUTE, STONE_GLSL
from rendering.gl_programs.portable import AsWritten, portable_family
from rendering.gl_programs.scene3d import SCENE3D_HASH_GLSL, SCENE_OIT_GLSL
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.steady_clock import STEADY_ROUNDS_GLSL

#: The ground's grid: nodes across (x) and along (z), its half reach and its middle (world units).
GROUND_NODES = (768, 768)
GROUND_REACH = (32.0, 32.0)
GROUND_MIDDLE = (0.0, 0.0)
#: How the nodes spread: the share of the reach at u is u * (first + second * u^4).
GROUND_SPREAD = (0.55, 0.45)
#: The most plants of each kind, the leaves each carries, and how many plants make a stand.
STEMS, TUFTS = 360, 900
STEM_LEAVES, TUFT_LEAVES = 9, 24
STAND, TUFT_STAND = 3, 9
#: The share of tufts that are fine wiry weed; the rest are small kelp.
WIRY = 0.88
#: The strips: rings along a stalk, rows along a leaf.
STEM_RINGS, LEAF_ROWS, LEAF_COLUMNS = 30, 28, 4
#: The rows of a strip the lens blurs, a stalk's and a leaf's alike.
NEAR_ROWS = 30
#: A plant's record and a ground node's (vec4s); after the plants' records stands the order the stalks are drawn in.
PLANT_ROWS, GROUND_ROWS = 3, 2
#: The storage the two entries write and the draws read (block bindings: the beads' drift and wakes, unused here).
GROUND, PLANTS = "kelp_ground", "kelp_plants"
GROUND_BINDING, PLANTS_BINDING = 6, 7
#: The light grid's counting buffer and its image as the two entries bind them (``extruded_bubble_light_grid``).
SHADE_COUNT_BINDING, SHADE_IMAGE_BINDING = 12, 13
#: The compute entries' own block.
COMPUTE_BLOCK_BINDING = 14


def stem_vertices() -> int:
    return 2 * (STEM_RINGS + 1)


def leaf_vertices() -> int:
    """A leaf's columns as one strip, each joined to the next by two repeated points."""
    return LEAF_COLUMNS * 2 * (LEAF_ROWS + 1) + 2 * (LEAF_COLUMNS - 1)


def near_vertices() -> int:
    return 2 * (NEAR_ROWS + 1)


def near_strips(stems: int) -> int:
    """The strips the lens may blur: each stalk's leaves and the stalk."""
    return stems * (STEM_LEAVES + 1)


def tuft_strips() -> int:
    """The strips a tuft is drawn with: its leaves are narrow, one to each of a strip's columns."""
    return TUFT_LEAVES // LEAF_COLUMNS


def ground_vertices() -> int:
    return 2 * GROUND_NODES[0]


def ground_rows() -> int:
    return GROUND_NODES[1] - 1


def buffer_bytes() -> dict[str, int]:
    return {GROUND: 16 * GROUND_ROWS * GROUND_NODES[0] * GROUND_NODES[1], PLANTS: 16 * (PLANT_ROWS * (STEMS + TUFTS) + STEMS),
            SHADE_COUNT: 4 * SHADE_SIZE[0] * SHADE_SIZE[1] * SHADE_SIZE[2]}


def shade_groups() -> dict[str, tuple[int, int, int]]:
    """The light grid's two entries' groups: every plant, every column."""
    return {"count": (-(-(STEMS + TUFTS) // 32), 1, 1), "sweep": (-(-SHADE_SIZE[0] // 8), -(-SHADE_SIZE[1] // 8), 1)}


_GRID_GLSL = f"""
const ivec2 GROUND_NODES = ivec2({GROUND_NODES[0]}, {GROUND_NODES[1]});
const vec2 GROUND_REACH = vec2({GROUND_REACH[0]:.1f}, {GROUND_REACH[1]:.1f});
const vec2 GROUND_MIDDLE = vec2({GROUND_MIDDLE[0]:.1f}, {GROUND_MIDDLE[1]:.1f});
const vec2 GROUND_SPREAD = vec2({GROUND_SPREAD[0]:.2f}, {GROUND_SPREAD[1]:.2f});
const int STEMS = {STEMS};
const int TUFTS = {TUFTS};
const int STEM_LEAVES = {STEM_LEAVES};
const int TUFT_LEAVES = {TUFT_LEAVES};
const int STAND = {STAND};
const int TUFT_STAND = {TUFT_STAND};
const float WIRY = {WIRY:.2f};       // the share of tufts that are wiry weed, the rest small kelp
const int GROUND_ROWS = {GROUND_ROWS};
""" + """
vec2 groundPlace(ivec2 node) {
    // Fine as far as the eye circles, wide at the rim: never a step between two densities.
    vec2 u = vec2(node) / vec2(GROUND_NODES - 1) * 2.0 - 1.0, a = u * u;
    return GROUND_MIDDLE + GROUND_REACH * u * (GROUND_SPREAD.x + GROUND_SPREAD.y * a * a);
}
"""

# The height of the ground at any place (the entries alone call it: the draws read the grid). It is a bank and the
# boulders on it, kept apart: where the eye needs room the bank gives way, and the same boulders stand on it lower down.
_HEIGHT_GLSL = """
float kelpRandom(uint key, uint salt) { return sceneRandom(key, salt, 977u + kelp_seed); }
float kelpMost(float a, float b, float k) {          // the higher of two, joined softly
    float m = clamp(0.5 + 0.5 * (a - b) / k, 0.0, 1.0);
    return mix(b, a, m) + k * m * (1.0 - m);
}
float kelpLeast(float a, float b, float k) { return -kelpMost(-a, -b, k); }
// Boulders packed in warped cells: rounded blocks, each broken along two flat faces of its own and lying its own way.
// How high they stand over a place, 0 between them.
float kelpStones(vec2 p, float cell, float most, uint salt) {
    vec2 q = p / cell;
    ivec2 home = ivec2(floor(q));
    float top = 0.0;
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 at = home + ivec2(i, j);
        uint key = uint(at.x + 4096) * 0x8da6b343u ^ uint(at.y + 4096) * 0xd8163841u;
        vec4 r = vec4(kelpRandom(key, salt), kelpRandom(key, salt + 1u), kelpRandom(key, salt + 2u),
                      kelpRandom(key, salt + 3u));
        if (r.w > most) continue;
        vec4 f = vec4(kelpRandom(key, salt + 4u), kelpRandom(key, salt + 5u), kelpRandom(key, salt + 6u), kelpRandom(key, salt + 7u));
        vec2 d = q - (vec2(at) + 0.2 + 0.6 * r.xy);
        float turn = 6.2831853 * r.z;
        d = mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * d * vec2(0.78, 1.28);
        float size = 0.40 + 0.34 * f.x, away = length(d) / size;
        if (away >= 1.0) continue;
        float high = size * (0.46 + 0.34 * f.y), dome = high * pow(1.0 - away * away, 0.70);
        // Its top lies in a plane of its own, and one side is sheared off.
        float lid = high * (0.80 + 0.10 * f.z) + dot(d, vec2(0.42 * (f.z - 0.5), 0.50 * (f.w - 0.5)) * 1.6);
        float side = 6.2831853 * f.w, shear = high * 1.15 - 1.3 * max(dot(d, vec2(cos(side), sin(side))) - 0.30 * size, 0.0);
        dome = kelpLeast(kelpLeast(dome, lid, 0.05 * size), shear, 0.04 * size);
        top = kelpMost(top, max(dome, 0.0), 0.035);
    }
    return max(top - 0.009, 0.0) * cell;
}
// The bank: a valley that wanders along the view, past its floor climbing at both sides, never through the surface.
float kelpBank(vec2 p) {
    uint s = 401u + kelp_seed * 31u;
    vec2 warp = vec2(skyFbm2(p * 0.12, 3, s), skyFbm2(p * 0.12 + 7.3, 3, s + 7u)) - 0.5, w = p + 4.0 * warp;
    float across = w.x - 1.1 * sin(p.y * 0.16 + 1.3), out_ = max(abs(across) - 1.6, 0.0);
    float climb = kelp_slope * (0.62 * out_ + 0.030 * out_ * out_);
    climb = 6.4 * (1.0 - exp(-climb / 6.4));
    // The middle of the scene lies deepest, so from every side the eye looks over a rim and down.
    float h = mix(-7.2, -3.6, smoothstep(4.0, 14.0, length(p))) + climb + 1.0 * (skyFbm2(p * 0.15 + 3.1, 2, s + 13u) - 0.5) * (1.0 + 0.30 * out_);
    // A clear bowl round the home view, whatever the layout: the eye never starts inside a rock.
    float bowl = -4.2 + 0.75 * max(length((p - vec2(0.0, 15.0)) * vec2(1.0, 0.8)) - 1.6, 0.0);
    return kelpLeast(bowl, h, 1.6);
}
// What lies on it: great boulders, smaller ones between and on them, rubble in their hollows, layered and worn.
float kelpRocks(vec2 p) {
    uint s = 401u + kelp_seed * 31u;
    vec2 grit = p + 0.55 * (vec2(skyFbm2(p * 0.7, 3, s + 23u), skyFbm2(p * 0.7 + 5.1, 3, s + 29u)) - 0.5);
    float h = 1.35 * kelpStones(grit, 3.7, 0.80, 11u);
    h = kelpMost(h, 0.66 * h + 1.1 * kelpStones(grit + 9.3, 1.75, 0.80, 19u), 0.08);
    h = kelpMost(h, 0.84 * h + 1.05 * kelpStones(grit + 4.1, 0.74, 0.84, 31u), 0.04);
    h = kelpMost(h, 0.95 * h + 1.00 * kelpStones(p + 0.06 * grit, 0.34, 0.80, 43u), 0.02);
    // Layers: each rock's own bedding shows as low steps in its sides.
    float bed = h * 4.2 + dot(p, vec2(0.55, 0.35)) + 1.6 * skyFbm2(p * 0.5, 2, s + 41u), worn = skyFbm2(p * 3.1, 4, s + 37u) - 0.5;
    h += 0.085 * (smoothstep(0.55, 0.95, fract(bed)) - fract(bed)) * smoothstep(0.1, 0.5, h) + 0.26 * worn + 0.11 * (skyFbm2(p * 5.1 + 3.7, 2, s + 47u) - 0.5);
    return kelp_boulders * h;
}
float kelpHeight(vec2 p) { return kelpBank(p) + kelpRocks(p); }
"""


def _compute(head: str, body: str) -> str:
    return ("#version 460 core\n" + head + f"""
layout(std140, binding = {COMPUTE_BLOCK_BINDING}) uniform EbKelpLayout {{
    uint kelp_seed;
    float kelp_slope;
    float kelp_boulders;
    float kelp_height;
}};
""" + SCENE3D_WATER_GLSL + _GRID_GLSL + _HEIGHT_GLSL + body)


GROUND_COMPUTE = _compute("layout(local_size_x = 8, local_size_y = 8) in;", f"""
layout(std430, binding = {GROUND_BINDING}) writeonly buffer EbKelpGround {{ vec4 kelpGround[]; }};
""" + """
void main() {
    ivec2 node = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(node, GROUND_NODES))) return;
    vec2 p = groundPlace(node);
    vec2 e = 0.5 * (groundPlace(min(node + 1, GROUND_NODES - 1)) - groundPlace(max(node - 1, ivec2(0))));
    e = max(e, vec2(0.05));
    float h = kelpRocks(p);
    vec2 bank = vec2(kelpBank(p + vec2(e.x, 0.0)) - kelpBank(p - vec2(e.x, 0.0)),
                     kelpBank(p + vec2(0.0, e.y)) - kelpBank(p - vec2(0.0, e.y))) / (2.0 * e);
    vec2 rocks = vec2(kelpRocks(p + vec2(e.x, 0.0)) - kelpRocks(p - vec2(e.x, 0.0)),
                      kelpRocks(p + vec2(0.0, e.y)) - kelpRocks(p - vec2(0.0, e.y))) / (2.0 * e);
    // How hollow it lies: the rock round it against its own height, near and a little further out. Above 1 it is a
    // crest: the rock falls away from it all round.
    float hollow = 0.0;
    for (int i = 0; i < 16; ++i) {
        float turn = 2.3999632 * float(i), reach = 0.14 + 0.011 * float(i * i);
        hollow += clamp((kelpRocks(p + reach * vec2(cos(turn), sin(turn))) - h) / reach, -0.8, 1.2) / 16.0;
    }
    int at = GROUND_ROWS * (node.y * GROUND_NODES.x + node.x);
    kelpGround[at] = vec4(kelpBank(p), bank, h);
    kelpGround[at + 1] = vec4(rocks, clamp(1.0 - 1.15 * hollow, 0.08, 1.4), 0.0);
}
""")

PLANTS_COMPUTE = _compute("layout(local_size_x = 64) in;", f"""
layout(std430, binding = {PLANTS_BINDING}) writeonly buffer EbKelpPlants {{ vec4 kelpPlants[]; }};
const int PLANT_ROWS = {PLANT_ROWS};
""" + """
// The corridor the bubbles and the light keep, wider toward the far water than beside the eye.
float kelpOpen(vec2 p) { return 4.2 + 1.6 * smoothstep(12.0, -10.0, p.y); }
void main() {
    int i = int(gl_GlobalInvocationID.x);
    if (i >= STEMS + TUFTS) return;
    bool tuft = i >= STEMS;
    int stand = tuft ? 5000 + (i - STEMS) / TUFT_STAND : i / STAND;
    bool young = !tuft && stand % 2 == 1;         // every other stand is low and rises from the deep middle, under the light
    vec4 rows[3] = vec4[3](vec4(0.0), vec4(0.0), vec4(0.0));
    for (int tries = 0; tries < 24; ++tries) {
        // A stand picks its place, then its plants theirs round it.
        uint group = uint(stand) * 131u + uint(tries), own = uint(i) * 197u + uint(tries) * 7u + 3u;
        vec2 u = vec2(kelpRandom(group, 41u), kelpRandom(group, 42u));
        float side = kelpRandom(uint(stand), 43u) < 0.5 ? -1.0 : 1.0;
        vec2 p = tuft ? vec2((u.x * 2.0 - 1.0) * 11.0, 13.0 - 22.0 * u.y)
               : young ? (2.0 + 9.5 * sqrt(u.x)) * vec2(cos(6.2831853 * u.y), sin(6.2831853 * u.y))
                       : vec2(side * (kelpOpen(vec2(0.0, 13.0 - 30.0 * u.y)) + 11.0 * pow(u.x, 1.5)), 13.0 - 30.0 * u.y);
        float turn = 6.2831853 * kelpRandom(own, 44u), reach = (tuft ? 0.55 : 0.42) * sqrt(kelpRandom(own, 45u));
        p += reach * vec2(cos(turn), sin(turn));
        float h = kelpHeight(p);
        vec2 slope = vec2(kelpHeight(p + vec2(0.15, 0.0)) - h, kelpHeight(p + vec2(0.0, 0.15)) - h) / 0.15;
        bool open = abs(p.x) < (tuft || young ? 0.0 : kelpOpen(p) - 0.6);
        bool eye = length(p - vec2(0.0, 15.0)) < (tuft ? 2.2 : young ? 9.0 : 3.4);     // never in the home camera's face
        if (open || eye || length(slope) > (tuft ? 1.7 : 2.8) || h > 4.0) continue;
        if (tuft) {                                  // undergrowth holds to the tops, where the light finds it
            float round_ = 0.25 * (kelpHeight(p + vec2(0.45, 0.0)) + kelpHeight(p - vec2(0.45, 0.0))
                                   + kelpHeight(p + vec2(0.0, 0.45)) + kelpHeight(p - vec2(0.0, 0.45)));
            if (h - round_ < 0.06 && tries < 18) continue;
        }
        float seed = kelpRandom(own, 46u), vary = kelpRandom(own, 47u);
        // Tall kelp reaches for the surface and bends under it; a tuft is leaves from the rock.
        float room = 8.5 - h;
        float tall = tuft ? mix(0.35, 1.15, vary * vary) : clamp(room * mix(0.62, 1.08, vary), 1.5, 15.0);
        if (young) tall = min(mix(3.4, 7.2, vary), max(-0.4 - h, 2.0));        // never into the lit middle
        if (tuft && seed < WIRY) tall *= 0.80;                  // wiry weed is a low tangle
        tall *= tuft ? mix(1.0, kelp_height, 0.5) : kelp_height;
        // Stands lean together, a little toward the light over the valley.
        vec2 lean = 0.10 * vec2(kelpRandom(uint(stand), 48u) - 0.5, kelpRandom(uint(stand), 49u) - 0.5)
                  + (tuft ? 0.10 : 0.26) * vec2(kelpRandom(own, 50u) - 0.5, kelpRandom(own, 51u) - 0.5) - vec2(0.010 * p.x, 0.0);
        rows[0] = vec4(p.x, h - 0.12, p.y, tall);
        rows[1] = vec4(lean, 6.2831853 * kelpRandom(own, 52u), seed);
        rows[2] = vec4(kelpRocks(p), tuft ? 0.0 : young ? 0.054 : mix(0.056, 0.104, pow(kelpRandom(own, 53u), 1.6)),
                       tuft ? tall * 1.25 : young ? clamp(tall * 0.52, 1.2, 3.2) : mix(1.9, 3.5, kelpRandom(own, 54u)), kelpRandom(uint(stand), 55u));
        break;
    }
    for (int r = 0; r < PLANT_ROWS; ++r) kelpPlants[i * PLANT_ROWS + r] = rows[r];
}
""")

_VIEW_GLSL = """
uniform mat3 uWorldToView;
uniform vec3 uEye;
uniform mat4 uProjection;
"""
_PLACE_GLSL = """
vec4 kelpClip(vec3 p) { return uProjection * vec4(uWorldToView * (p - uEye), 1.0); }
"""

# The ground as it is drawn (and what stands on it): no view starts inside a slope.
_GIVES_GLSL = SCENE3D_SKY_GLSL + """
// The bank gives way under the eye and along the eye's line to the middle of the scene: how high it may stand there.
float kelpAside(vec2 p) {
    vec2 a = uEye.xz;
    return length(p - a * (1.0 - clamp(dot(p - a, -a) / max(dot(a, a), 1e-3), 0.0, 1.0)));
}
float kelpCap(vec2 p) {
    vec2 a = uEye.xz;
    float t = clamp(dot(p - a, -a) / max(dot(a, a), 1e-3), 0.0, 1.0), aside = max(kelpAside(p) - 1.2, 0.0);
    return uEye.y - 4.1 - 4.2 * t + aside * (0.66 + 0.012 * aside);
}
const float KELP_CAP_SOFT = 0.8;
float kelpKept(float cap, float h) { return clamp(0.5 + 0.5 * (cap - h) / KELP_CAP_SOFT, 0.0, 1.0); }  // 1: as it lies
float kelpStands(float cap, float h, float kept) { return mix(cap, h, kept) - KELP_CAP_SOFT * kept * (1.0 - kept); }
// The boulders' share of their height there: lower right under the eye.
float kelpRocksKept(vec2 p) { return mix(0.45, 1.0, smoothstep(0.5, 3.0, kelpAside(p))); }
"""

# The plants' rest pose and its bend, for the stalk and the leaves alike.
_STEM_UNIFORMS_GLSL = """
uniform vec2 uKelpSway;      // the sway's phase, as a clock
uniform vec3 uKelpCurrent;   // how far the current leans the kelp, the sway's width, the flutter
uniform vec2 uKelpAlong;     // the current's way across the world (unit, x and z)
uniform float uKelpDensity;  // Kelp Density: the stands grow one after another, so moving it never pops one in
uniform float uKelpLeaf;     // Leaf Size
uniform float uKelpNear;     // Near Kelp: 0 it withers out of the eye's way, 1 it stands and the lens blurs it
"""
_STEM_GLSL = STEADY_ROUNDS_GLSL + f"""
layout(std430, binding = {PLANTS_BINDING}) readonly buffer EbKelpPlants {{ vec4 kelpPlants[]; }};
const int PLANT_ROWS = {PLANT_ROWS};
""" + """
struct KelpPlant { vec3 root; float height; vec2 lean; float yaw; float seed; float rocks; float radius; float leaf;
                   float stand; float sunk; };      // sunk: how far its foot follows the rock down, its crown staying
KelpPlant kelpPlant(int i) {
    vec4 a = kelpPlants[i * PLANT_ROWS], b = kelpPlants[i * PLANT_ROWS + 1], c = kelpPlants[i * PLANT_ROWS + 2];
    float stands = float(i < STEMS ? STEMS / STAND : TUFTS / TUFT_STAND);
    float grown = clamp(uKelpDensity * stands - float(i < STEMS ? i / STAND : (i - STEMS) / TUFT_STAND), 0.0, 1.0);
    return KelpPlant(a.xyz, a.w * grown, b.xy, b.z, b.w, c.x, c.y * grown, c.z * grown, c.w, 0.0);
}
// The stalked plant drawn at this place, from the nearest to the farthest (``kelpOrder``), so what a near leaf hides is
// never shaded.
int kelpNth(int place) { return int(kelpPlants[(STEMS + TUFTS) * PLANT_ROWS + place].x); }
// The stalk's point at s (0 its root, 1 its tip): a slow S at rest, leaned and swayed by the current, more toward the
// tip and later than at the root, its length kept; a tip that would break the surface lies along under it.
vec3 kelpStem(KelpPlant k, float s) {
    float phase = 6.2831853 * k.stand;                       // each stand's own; the sway runs on from it
    vec2 way = vec2(cos(k.yaw), sin(k.yaw)), across = vec2(-way.y, way.x);
    vec2 curve = way * (0.052 * sin(s * 4.6 + 6.28 * k.seed) * s + 0.085 * s * s)
               + across * (0.030 * sin(s * 7.4 + 17.0 * k.seed) * min(s * 3.0, 1.0) + 0.006 * sin(s * 27.0 + 40.0 * k.seed));
    float sway = sin(clockAngle(uKelpSway, 1.0) + phase - 2.3 * s + 0.9 * k.seed) + 0.35 * sin(clockAngle(uKelpSway, 1.7) + 1.7 * phase - 4.1 * s + 5.0 * k.seed);
    vec2 bent = uKelpAlong * (uKelpCurrent.x * s * s + uKelpCurrent.y * sway * pow(s, 1.4))
              + vec2(-uKelpAlong.y, uKelpAlong.x) * uKelpCurrent.y * 0.4 * sin(clockAngle(uKelpSway, 0.83) + 0.83 * phase - 1.9 * s + 9.0 * k.seed) * s;
    vec2 off = k.lean * s + curve + bent;
    float up = s - 0.5 * dot(off, off) / max(s, 0.15);
    vec3 p = k.root + k.height * vec3(off.x, up, off.y);
    p.y -= k.sunk * (1.0 - s) * (1.0 - s) * (1.0 - s);
    float over = max(p.y - 8.0, 0.0);
    p.y -= over - 0.45 * (1.0 - exp(-over / 0.45));
    p.xz += uKelpAlong * over * 0.7;
    return p;
}
"""

# A plant on the ground as it is drawn: it goes down with the rock that gives way, and withers before it stands in the
# eye's way; or only its foot goes down and it stands, for the lens to blur (``uKelpNear``).
_SEEN_GLSL = """
KelpPlant kelpSeen(int i) {
    KelpPlant k = kelpPlant(i);
    float cap = kelpCap(k.root.xz), bank = k.root.y - k.rocks;
    float left = max(smoothstep(1.4, 3.2, kelpAside(k.root.xz)), uKelpNear);
    float down = k.root.y - kelpStands(cap, bank, kelpKept(cap, bank)) - k.rocks * kelpRocksKept(k.root.xz);
    k.sunk = down * uKelpNear; k.root.y -= down - k.sunk; k.height *= left; k.leaf *= left; k.radius *= left;
    return k;
}
"""

# The stalk's half width: swollen a little where each leaf leaves it, thinner toward the tip, held to the rock by a foot.
_RADIUS_GLSL = """
float stemRadius(KelpPlant k, float s) {
    return k.radius * mix(1.15, 0.22, s) * (1.0 + 0.8 * exp(-s * k.height * 3.2))
         * (1.0 + 0.62 * pow(0.5 + 0.5 * cos(6.2831853 * s * float(STEM_LEAVES)), 9.0)
                + 0.30 * (1.0 - fract(s * float(STEM_LEAVES))) + 0.55 * (skyNoise2(vec2(s * k.height * 2.3, 31.0 * k.seed), 769u) - 0.5));
}
"""

# One leaf from the stalk's point it grows at.
_LEAF_GLSL = """
struct KelpLeaf { vec3 base; vec2 out_; float rise; float curl; float length_; float width; float roll; float seed; float wiry; };
// The leaf's point: its midrib leaves the stalk upward and nearly straight, then arches over more and more (its turning
// summed at three places, exact to the eye), its margins ruffle more toward their edge, the whole rolling a little
// along its length.
vec3 leafPoint(KelpLeaf l, float t, float v) {
    float a = l.rise - l.curl * t * sqrt(t);
    vec3 at = t * vec3(0.1127017, 0.5, 0.8872983), turned = l.rise - l.curl * at * sqrt(at);
    vec2 arc = t * l.length_ * vec2(dot(cos(turned), vec3(5.0, 8.0, 5.0)), dot(sin(turned), vec3(5.0, 8.0, 5.0))) / 18.0;
    vec3 outward = vec3(l.out_.x, 0.0, l.out_.y), side = vec3(-l.out_.y, 0.0, l.out_.x);
    vec3 along = outward * cos(a) + vec3(0.0, sin(a), 0.0), over = outward * -sin(a) + vec3(0.0, cos(a), 0.0);
    float roll = l.roll * (0.25 + t) + 0.75 * sin(t * 4.3 + 19.0 * l.seed) * t, phase = 17.0 * l.seed;
    vec3 across = side * cos(roll) + over * sin(roll), up = over * cos(roll) - side * sin(roll);
    // A ribbon: narrow where it leaves the stalk, long at its full width, drawn out to a fine tip.
    float width = l.width * 2.75 * pow(t + 0.004, 0.62) * pow(max(1.0 - t, 0.0), 0.95);
    float waves = l.length_ / l.width * 0.27;
    width *= 1.0 + 0.10 * v * v * sin(t * waves * 12.9 + 23.0 * l.seed + (v > 0.0 ? 0.0 : 1.7));
    float ruffle = v * v * 0.27 * (sin(t * waves * 6.2831853 + 31.0 * l.seed + (v > 0.0 ? 0.0 : 2.1) - phase * 0.5 - clockAngle(uKelpSway, 0.8))
                                   + 0.6 * sin(t * waves * 9.3 + 11.0 * l.seed + v));
    vec3 p = l.base + outward * arc.x + vec3(0.0, arc.y, 0.0) + across * v * width + up * width * (ruffle - 0.26 * v * v);
    // A thread of weed winds this way and that, more toward its end.
    float wind = 23.0 * l.seed + t * (7.0 + 5.0 * fract(l.seed * 5.3));
    p += l.wiry * l.length_ * t * (0.17 * side * sin(wind) + 0.13 * vec3(0.0, 1.0, 0.0) * cos(1.3 * wind + 2.0));
    // A slow wave runs down the leaf toward its tip; a hit shakes it.
    p += side * l.length_ * t * t * (0.10 * uKelpCurrent.y * 8.0 * sin(phase + clockAngle(uKelpSway, 1.6) - 3.0 * t)
                                     + 0.07 * uKelpCurrent.z * sin(phase * 5.0 + clockAngle(uKelpSway, 8.0) - 7.0 * t));
    return p;
}
// How much light a stalk's leaf takes in its stand, by its own chance.
float leafPlace(vec4 r) { return 0.50 + 0.60 * r.x * r.x + 1.4 * pow(r.x, 6.0); }
// Leaf number ``leaf`` of a plant: where it leaves its stalk, which way, how long and wide. ``r``: its own chance.
KelpLeaf kelpLeaf(KelpPlant k, int plant, int leaf, bool tuft, out vec4 r) {
    uint key = uint(plant) * 64u + uint(leaf);
    r = vec4(sceneRandom(key, 3u, 71u), sceneRandom(key, 5u, 73u), sceneRandom(key, 7u, 79u),
                  sceneRandom(key, 11u, 83u));
    float at = tuft ? 0.0 : 0.10 + 0.90 * (float(leaf) + 0.55 + 0.3 * r.x) / float(STEM_LEAVES);
    KelpLeaf l;
    l.base = kelpStem(k, at);
    // Leaves leave the stalk side by side, turning slowly round it, and trail with the current.
    float turn = tuft ? 6.2831853 * (float(leaf) + r.x) / float(TUFT_LEAVES)
                      : k.yaw + 3.1415927 * float(leaf & 1) + 0.33 * float(leaf) + 1.1 * (r.y - 0.5);
    vec2 way = vec2(cos(turn), sin(turn)) + uKelpAlong * (0.3 + 1.2 * uKelpCurrent.x);
    l.out_ = normalize(way + vec2(1e-4));
    float grown = tuft ? 1.0 : smoothstep(0.0, 0.16, at) * mix(1.0, 0.62, at * at) * (leaf % 4 == 3 ? 0.45 : 1.0);
    if (tuft && k.seed < WIRY) {                             // weed is a tangle: each thread from its own spot, its own way
        vec2 spot = 0.55 * k.height * sqrt(r.x) * vec2(cos(19.0 * r.w), sin(19.0 * r.w));
        l.base += vec3(spot.x, -0.10 * k.height, spot.y);
        l.out_ = vec2(cos(41.0 * r.y), sin(41.0 * r.y));
    }
    l.length_ = k.leaf * (tuft ? mix(0.55, 1.15, r.z) : mix(k.radius < 0.055 ? 0.55 : 0.18, 1.20, r.z)) * grown * uKelpLeaf;
    // Most tufts are fine wiry growth on the rock, the rest small kelp.
    l.width = (tuft ? (k.seed < WIRY ? 0.0095 : 0.050) : k.radius < 0.055 ? 0.058 : 0.070) * l.length_ * mix(0.75, 1.25, r.w);
    l.rise = (tuft ? mix(0.85, 1.75, r.y) : mix(0.85, 1.32, r.x)) - 0.25 * uKelpCurrent.x;
    l.curl = tuft ? mix(1.8, 5.6, r.z * r.y + 0.3 * r.w) : mix(1.5, 2.7, r.y);
    l.roll = (r.w - 0.5) * 1.3;
    l.seed = r.z;
    l.wiry = tuft && k.seed < WIRY ? 1.0 : 0.0;
    l.length_ *= mix(1.0, mix(0.55, 1.05, r.x * r.x), l.wiry);
    return l;
}
"""

ROCK_VERTEX = "#version 460 core\n" + _VIEW_GLSL + _GRID_GLSL + f"""
layout(std430, binding = {GROUND_BINDING}) readonly buffer EbKelpGround {{ vec4 kelpGround[]; }};
""" + _PLACE_GLSL + _GIVES_GLSL + """
out vec3 vWorld;
out vec3 vNormal;
out float vHollow;
void main() {
    // The rows from the eye's side on: a hill hides those behind it before they are shaded.
    int line = uEye.z > GROUND_MIDDLE.y ? GROUND_NODES.y - 2 - gl_InstanceID : gl_InstanceID;
    ivec2 node = ivec2(gl_VertexID >> 1, line + (gl_VertexID & 1));
    int at = GROUND_ROWS * (node.y * GROUND_NODES.x + node.x);
    vec4 g = kelpGround[at], rocks = kelpGround[at + 1];
    vec2 p = groundPlace(node);
    float cap = kelpCap(p), kept = kelpKept(cap, g.x), share = kelpRocksKept(p);
    vec2 capRise = vec2(kelpCap(p + vec2(0.05, 0.0)) - cap, kelpCap(p + vec2(0.0, 0.05)) - cap) / 0.05;
    vec2 rise = mix(capRise, g.yz, kept) + rocks.xy * share;
    vWorld = vec3(p.x, kelpStands(cap, g.x, kept) + g.w * share, p.y);
    vNormal = normalize(vec3(-rise.x, 1.0, -rise.y));
    vHollow = rocks.z;
    gl_Position = kelpClip(vWorld);
}
"""

STEM_VERTEX = "#version 460 core\n" + _VIEW_GLSL + _GRID_GLSL + _STEM_UNIFORMS_GLSL + _STEM_GLSL + f"""
const int STEM_RINGS = {STEM_RINGS};
""" + _PLACE_GLSL + _GIVES_GLSL + _SEEN_GLSL + _RADIUS_GLSL + """
out vec3 vWorld;
out vec3 vAcross;
out vec3 vToward;
out vec4 vStem;      // across (-1..1), along (0..1), seed, along (world units)
void main() {
    KelpPlant k = kelpSeen(gl_InstanceID);
    float s = float(gl_VertexID >> 1) / float(STEM_RINGS), side = float(gl_VertexID & 1) * 2.0 - 1.0;
    vec3 p = kelpStem(k, s);
    vec3 along = normalize(kelpStem(k, s + 0.012) - kelpStem(k, max(s - 0.012, 0.0)) + vec3(0.0, 1e-5, 0.0));
    vec3 sight = normalize(p - uEye);
    vec3 across = normalize(cross(along, sight) + vec3(1e-5, 0.0, 0.0));
    float radius = stemRadius(k, s);
    vWorld = p + across * side * radius;
    vAcross = across;
    vToward = normalize(cross(across, along));
    if (dot(vToward, sight) > 0.0) vToward = -vToward;
    vStem = vec4(side, s, k.seed, s * k.height);
    gl_Position = k.height > 0.0 ? kelpClip(vWorld) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""

LEAF_VERTEX = "#version 460 core\n" + SCENE3D_HASH_GLSL + _VIEW_GLSL + _GRID_GLSL + _STEM_UNIFORMS_GLSL + _STEM_GLSL + f"""
const int LEAF_ROWS = {LEAF_ROWS};
const int LEAF_COLUMNS = {LEAF_COLUMNS};
""" + """
uniform int uKelpStems;      // the stalked plants drawn; a tuft's leaves follow theirs
uniform vec2 uFrameSize;
""" + _PLACE_GLSL + _GIVES_GLSL + _SEEN_GLSL + """
out vec3 vWorld;
out vec3 vNormal;
out vec3 vAlong;
out vec4 vLeaf;      // along (0..1), across (-1..1), seed, how much light its place in the stand takes (below 0: wiry weed)
out float vStalked;  // 1 a stalk's leaf
""" + _LEAF_GLSL + """
void main() {
    int stemLeaves = uKelpStems * STEM_LEAVES, id = gl_InstanceID;
    bool tuft = id >= stemLeaves;
    const int BUNCH = TUFT_LEAVES / LEAF_COLUMNS;
    int plant = tuft ? STEMS + (id - stemLeaves) / BUNCH : kelpNth(id / STEM_LEAVES);
    KelpPlant k = kelpSeen(plant);
    vec4 r;
    // Where on the strip: the columns side by side, joined by repeated points.
    int column = gl_VertexID / (2 * (LEAF_ROWS + 1) + 2), within = gl_VertexID % (2 * (LEAF_ROWS + 1) + 2);
    if (within >= 2 * (LEAF_ROWS + 1)) {                        // the join: this column's last point, the next's first
        if (within == 2 * (LEAF_ROWS + 1)) within -= 1; else { ++column; within = 0; }
    }
    // A stalk's leaf is all the columns side by side; a tuft's are narrow, so each column is a leaf of its own.
    int leaf = tuft ? (id - stemLeaves) % BUNCH * LEAF_COLUMNS + column : id % STEM_LEAVES;
    float t = float(within >> 1) / float(LEAF_ROWS);
    float v = (tuft ? float(within & 1) : float(column + (within & 1)) / float(LEAF_COLUMNS)) * 2.0 - 1.0;
    KelpLeaf l = kelpLeaf(k, plant, leaf, tuft, r);
    // A far thread keeps the width of a pixel, and gives up its light instead.
    float thread = 1.5 * length(l.base - uEye) / (uProjection[1][1] * uFrameSize.y), kept = min(l.width / thread, 1.0);
    l.width = max(l.width, thread);
    vec3 p = leafPoint(l, t, v);
    float ahead = t < 0.5 ? 0.02 : -0.02, inner = clamp(t, 0.03, 0.97), over = v < 0.0 ? 0.06 : -0.06;
    vec3 dt = (leafPoint(l, t + ahead, v) - p) * sign(ahead);
    vec3 dv = (leafPoint(l, inner, v + over) - (inner == t ? p : leafPoint(l, inner, v))) * sign(over);
    vWorld = p;
    vAlong = normalize(dt + vec3(0.0, 1e-6, 0.0));
    vNormal = normalize(cross(dt, dv) + vec3(0.0, 1e-7, 0.0));
    vLeaf = vec4(t, v, l.seed, tuft ? (k.seed < WIRY ? -1.25 * (0.30 + 0.70 * kept) : 0.6) : leafPlace(r));
    vStalked = tuft ? 0.0 : 1.0;
    gl_Position = k.height > 0.0 ? kelpClip(p) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""

# The light grid (``SHADE_GRID_GLSL``), made again with each record: the first entry lays every bent leaf, stalk and tuft
# into the columns it stands in, as the share of a column's width it covers; the second runs down every column, takes
# away what each row holds (the ground holds it all) and leaves how much light arrives. Its members are the habitat's
# own, under the names the record gives them (``extruded_bubble_shaders.member_name``).
_SHADE_HEAD = "#version 460 core\n" + """%s
layout(std140, binding = """ + str(COMPUTE_BLOCK_BINDING) + """) uniform EbKelpShade {
    vec3 habitat_u_kelp_current;
    float habitat_u_kelp_density;
    vec2 habitat_u_kelp_along;
    vec2 habitat_u_kelp_sway;
    vec3 habitat_u_eye;
    float habitat_u_kelp_leaf;
    vec3 habitat_u_kelp_place;
    float habitat_u_kelp_near;
};
#define uKelpCurrent habitat_u_kelp_current
#define uKelpSway habitat_u_kelp_sway
#define uKelpAlong habitat_u_kelp_along
#define uKelpDensity habitat_u_kelp_density
#define uKelpLeaf habitat_u_kelp_leaf
#define uEye habitat_u_eye
#define uKelpPlace habitat_u_kelp_place
#define uKelpNear habitat_u_kelp_near
""" + SCENE3D_HASH_GLSL + SHADE_GRID_GLSL + _GRID_GLSL + _GIVES_GLSL
SHADE_COUNT_COMPUTE = (_SHADE_HEAD % "layout(local_size_x = 32) in;") + _STEM_GLSL.replace("readonly buffer", "buffer") + _SEEN_GLSL + _LEAF_GLSL + f"""
layout(std430, binding = {SHADE_COUNT_BINDING}) buffer EbKelpShadeCount {{ uint kelpCount[]; }};
""" + """
// Lay ``area`` (world units squared, as the light sees it) at a place, shared by the eight cells round it.
void shadeLay(vec3 p, float area) {
    vec3 at = shadeAt(p, uKelpPlace);
    if (any(lessThanEqual(at, vec3(0.0))) || any(greaterThanEqual(at, vec3(1.0)))) return;
    float below = uKelpPlace.y - p.y;
    vec2 lean = tan((at.xy * 2.0 - 1.0) * SHADE_TURN), cell = below * (1.0 + lean * lean) * 2.0 * SHADE_TURN / vec2(SHADE_SIZE.xy);
    float share = min(area / (cell.x * cell.y), 4.0) * 4096.0;
    vec3 q = at * vec3(SHADE_SIZE) - 0.5, f = fract(q);
    ivec3 base = ivec3(floor(q));
    for (int i = 0; i < 8; ++i) {
        ivec3 o = ivec3(i & 1, (i >> 1) & 1, i >> 2), c = base + o;
        if (any(lessThan(c, ivec3(0))) || any(greaterThanEqual(c, SHADE_SIZE))) continue;
        vec3 w = mix(1.0 - f, f, vec3(o));
        uint own = uint(share * w.x * w.y * w.z);
        if (own > 0u) atomicAdd(kelpCount[(c.z * SHADE_SIZE.y + c.y) * SHADE_SIZE.x + c.x], own);
    }
}
// How far a stalk stands from the eye (squared); one Density leaves out, from ``drawn`` on, stands behind every other.
float kelpAway(int i, int drawn) {
    vec4 root = kelpPlants[i * PLANT_ROWS];
    vec2 off = root.xz - uEye.xz;
    return root.w > 0.0 && i < drawn ? dot(off, off) : 1e6;
}
// Each stalk counts those before it and takes its place: the order has every one of them once.
void kelpOrder(int plant) {
    int drawn = int(ceil(uKelpDensity * float(STEMS / STAND))) * STAND, place = 0;
    float own = kelpAway(plant, drawn);
    for (int i = 0; i < STEMS; ++i) {
        float other = kelpAway(i, drawn);
        if (other < own || (other == own && i < plant)) ++place;
    }
    kelpPlants[(STEMS + TUFTS) * PLANT_ROWS + place] = vec4(float(plant), 0.0, 0.0, 0.0);
}
void main() {
    int plant = int(gl_GlobalInvocationID.x);
    if (plant >= STEMS + TUFTS) return;
    if (plant < STEMS) kelpOrder(plant);
    KelpPlant k = kelpSeen(plant);
    if (k.height <= 0.0) return;
    bool tuft = plant >= STEMS;
    const int along = 18, places = 6;
    if (!tuft) for (int i = 0; i < along; ++i) {
        float s = (float(i) + 0.5) / float(along);
        shadeLay(kelpStem(k, s), k.height / float(along) * 1.4 * k.radius * mix(1.15, 0.22, s));
    }
    int leaves = tuft ? TUFT_LEAVES : STEM_LEAVES;
    for (int leaf = 0; leaf < leaves; ++leaf) {
        vec4 r;
        KelpLeaf l = kelpLeaf(k, plant, leaf, tuft, r);
        if (l.length_ <= 0.0) continue;
        for (int i = 0; i < places; ++i) {
            float t = (float(i) + 0.5) / float(places);
            // Twice its half width, as wide as a lance is there, turned to the light on average two thirds.
            float wide = 5.5 * l.width * pow(t, 0.62) * pow(1.0 - t, 0.95);
            shadeLay(leafPoint(l, t, 0.0), l.length_ / float(places) * wide * 0.66);
        }
    }
}
"""
_GROUND_HERE_GLSL = f"""
layout(std430, binding = {GROUND_BINDING}) readonly buffer EbKelpGround {{ vec4 kelpGround[]; }};
""" + """
// The drawn ground's height at any place: the node grid's own widening undone (its one root, by four steps).
float groundHere(vec2 p) {
    vec2 a = (p - GROUND_MIDDLE) / GROUND_REACH, w = min(abs(a), vec2(1.0)), u = min(w / GROUND_SPREAD.x, vec2(1.0));
    for (int i = 0; i < 4; ++i) {
        vec2 q = u * u;
        u -= (u * (GROUND_SPREAD.x + GROUND_SPREAD.y * q * q) - w) / (GROUND_SPREAD.x + 5.0 * GROUND_SPREAD.y * q * q);
    }
    vec2 q = clamp((sign(a) * u * 0.5 + 0.5) * vec2(GROUND_NODES - 1), vec2(0.0), vec2(GROUND_NODES) - 1.001), f = fract(q);
    ivec2 n = ivec2(q);
    int at = GROUND_ROWS * (n.y * GROUND_NODES.x + n.x), down = GROUND_ROWS * GROUND_NODES.x;
    vec2 h = mix(mix(kelpGround[at].xw, kelpGround[at + GROUND_ROWS].xw, f.x),
                 mix(kelpGround[at + down].xw, kelpGround[at + down + GROUND_ROWS].xw, f.x), f.y);
    float cap = kelpCap(p);
    return kelpStands(cap, h.x, kelpKept(cap, h.x)) + h.y * kelpRocksKept(p);
}
"""
_GROUND_CAP = """    float cap = kelpCap(p);
    return kelpStands(cap, h.x, kelpKept(cap, h.x)) + h.y * kelpRocksKept(p);
"""
if _GROUND_HERE_GLSL.count(_GROUND_CAP) != 1:
    raise ValueError("the ground's height no longer ends as its reader without the kelp's block expects")
#: The same height for a reader without the habitat's block (Abyssal Lanterns' entry), its corridor not taken off: never
#: lower than what is drawn.
GROUND_ALONE_GLSL = _GRID_GLSL + _GROUND_HERE_GLSL.replace(_GROUND_CAP, "    return h.x + h.y;\n")
SHADE_SWEEP_COMPUTE = (_SHADE_HEAD % "layout(local_size_x = 8, local_size_y = 8) in;") + f"""
layout(std430, binding = {SHADE_COUNT_BINDING}) buffer EbKelpShadeCount {{ uint kelpCount[]; }};
layout(r16f, binding = {SHADE_IMAGE_BINDING}) uniform writeonly image3D uKelpShadeOut;
""" + """
""" + _GROUND_HERE_GLSL + """
void main() {
    ivec2 column = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(column, SHADE_SIZE.xy))) return;
    vec2 lean = tan(((vec2(column) + 0.5) / vec2(SHADE_SIZE.xy) * 2.0 - 1.0) * SHADE_TURN);
    float slant = sqrt(1.0 + dot(lean, lean)), taken = 0.0;
    for (int row = 0; row < SHADE_SIZE.z; ++row) {
        int at = (row * SHADE_SIZE.y + column.y) * SHADE_SIZE.x + column.x;
        float held = float(kelpCount[at]) / 4096.0;
        kelpCount[at] = 0u;                                                  // ready for the next record
        vec3 p = shadePlace(vec3((vec2(column) + 0.5) / vec2(SHADE_SIZE.xy), (float(row) + 0.5) / float(SHADE_SIZE.z)), uKelpPlace);
        taken += 0.5 * held * slant;
        taken += 3.0 * smoothstep(0.15, 0.9, groundHere(p.xz) - p.y);        // stone takes all of it, past its skin
        imageStore(uKelpShadeOut, ivec3(column, row), vec4(exp(-taken)));
        taken += 0.5 * held * slant;
    }
}
"""

# The light every surface of the habitat takes, and the water in front of it.
_LIGHT_GLSL = """
uniform vec3 uEye;
uniform vec3 uDeep;
uniform vec3 uWater;
uniform vec3 uShaftColour;
uniform float uShaftWhite;
uniform float uGlow;
uniform float uRays;
uniform float uRayCut;
uniform float uLightStrength;
uniform vec3 uSunBelow;
uniform vec3 uLightColour;
uniform vec3 uAbsorb;
uniform vec2 uSurfaceTravel;     // a clock (steady_clock)
uniform vec2 uFrameSize;
uniform vec2 u_target_px;
uniform vec2 uShaftContentPx;
uniform sampler2D uShafts;
uniform vec3 uKelpLight;         // the bright window in the surface over the valley (world)
uniform vec3 uKelpPlace;         // where its rays meet, above it
uniform vec3 uKelpLens;          // the bubbles' own lens: focus, aperture, its circle's scale in pixels
uniform sampler3D uKelpShade;    // how much of the light arrives (``SHADE_GRID_GLSL``)
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + SHADE_GRID_GLSL + """
float habitatArrives = 1.0;     // the share of the light nothing stands in, at the surface being lit
float habitatOpen = 1.0;        // the light there if nothing stood in it
float habitatShafts() {
    vec2 pixel = fragPixel(u_target_px) - shaftContentOrigin(u_target_px, uFrameSize);
    vec2 allocation = vec2(textureSize(uShafts, 0));
    float s = texture(uShafts, shaftSampleUv(pixel / uFrameSize, allocation, uShaftContentPx)).r;
    return uRays * (uRayCut > 0.0 ? s * smoothstep(uRayCut * 0.6, uRayCut * 1.6, s) * 1.2 + s * 0.3 : s * 1.4);
}
// The light reaching a place: from the window, weaker with the water it crossed, in slow patches as the moving surface
// gathers it (a few leaves catch it while their neighbours stay dark). ``gather``: how much of it is in the patches.
float habitatLight(vec3 p, float gather, out vec3 toward) {
    vec3 way = uKelpLight - p;
    float far = length(way);
    toward = way / max(far, 1e-4);
    vec2 crossing = p.xz + toward.xz / max(toward.y, 0.2) * max(uKelpLight.y - p.y, 0.0) * 0.5;
    float patches = skyFbm2(crossing * 0.55, vec2(0.05, -0.03), uSurfaceTravel, 3, 619u);
    float fine = skyNoise2(p.xz * 1.9 + p.y * vec2(0.7, 0.4), vec2(-0.11, 0.08), uSurfaceTravel, 631u);
    float aside = dot(way.xz, way.xz) / 700.0;
    // A little toward the light, out of the cell the surface itself stands in.
    habitatArrives = textureLod(uKelpShade, shadeAt(p + toward * 0.45, uKelpPlace), 0.0).r;
    habitatOpen = uLightStrength * exp(-max(way.y, 0.0) * 0.062) / (1.0 + aside)
         * mix(0.80, 0.18 + 1.9 * smoothstep(0.46, 0.72, patches * 0.75 + fine * 0.25), gather);
    return habitatArrives * habitatOpen;
}
// A surface's light through the water in front of it. ``behind``: the water the backdrop draws along this ray.
vec3 habitatSeen(vec3 colour, vec3 p, out vec3 behind) {
    vec3 sight = p - uEye;
    float far = length(sight);
    vec3 ray = sight / max(far, 1e-4);
    // That water, as far as the surface in the way lets it gather. The mist builds with
    // distance: what is near stands dark and clear, what is far goes into the lit water. It takes all colours nearly
    // alike, so a far leaf turns to a silhouette, never to pure green.
    behind = basinMedium(ray, habitatShafts());
    vec3 gathered = mix(basinMedium(ray, 0.0), behind, 1.0 - exp(-far * far * 0.0045));
    // Silt hangs over the floor: the water thickens low down, and under the opening the light stands in it.
    float low = smoothstep(-0.5, -6.0, p.y);
    vec2 under = p.xz - uKelpLight.xz;
    gathered += uShaftColour * uLightStrength * low * (0.010 + 0.030 * exp(-dot(under, under) * 0.012));
    vec3 absorb = mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65);
    return waterMedium(colour, far * (0.20 + far * far * 0.0029) * (1.0 + 0.45 * low), absorb, gathered);
}
"""
# A solid surface's way into the scene.
_SCENE_GLSL = """
layout(location=0) out vec4 FragColor;
layout(location=1) out vec4 Emission;
uniform float uKelpNear;
// 1 where the scene holds a stalk and its leaves, 0 where the lens blurs them (``NEAR_FRAGMENT``).
float kelpSharp(vec3 p) { return uKelpNear > 0.5 && distance(uEye, p) < uKelpLens.x ? 0.0 : 1.0; }
const float KELP_LENS_WIDEST = 32.0;      // pixels: what an alpha of nothing means
// How far the lens spreads a point this far away, in pixels.
float lensCircle(float far) { return min(uKelpLens.z * (uKelpLens.y / 3.0) * max(uKelpLens.x - far, 0.0) / max(far, 1.6), KELP_LENS_WIDEST); }
// A surface the lens will spread shows no detail finer than that: the spreading looks at it in few places, and a fleck
// between them would come out as a pattern of dots.
float lensSoft(vec3 p) { return 1.0 + 0.7 * lensCircle(distance(uEye, p)); }
// A surface without an edge of its own. It leaves the samples alone, so the depth test can turn a hidden one away early.
void habitatSolid(vec3 colour, vec3 p) {
    vec3 behind, seen = habitatSeen(colour, p, behind);
    FragColor = vec4(seen, 1.0 - lensCircle(distance(uEye, p)) / KELP_LENS_WIDEST);
    Emission = vec4(0.0, 0.0, 0.0, 0.0);
}
// ``cover``: how much of the pixel the surface fills (two samples a pixel).
void habitatWrite(vec3 colour, vec3 p, float cover) {
    vec3 behind, seen = habitatSeen(colour, p, behind);
    float far = distance(uEye, p);
    // Something dark stands behind as often as water does: an edge only ever fades to the darker of the two.
    gl_SampleMask[0] = cover > 0.75 ? 3 : cover > 0.25 ? 1 : 0;
    // How far the lens spreads it, kept where the scene's alpha stands at one; the pass that smooths the outlines reads
    // it there and puts the one back (``EDGES_FRAGMENT``).
    float circle = lensCircle(far);
    FragColor = vec4(mix(min(behind, seen), seen, smoothstep(0.0, 1.0, cover)), 1.0 - circle / KELP_LENS_WIDEST);
    Emission = vec4(0.0, 0.0, 0.0, 0.0);
}
"""
_WET_GLSL = """
// Wet skin mirrors the opening: how much of its light the skin's own small tilts send to the eye (GGX). ``rough``: the
// skin's roughness, with the opening's own width in it; ``uneven``: how much its slopes vary within the pixel.
float wetShine(vec3 n, vec3 eye, vec3 toward, float rough, float uneven) {
    vec3 halfway = normalize(toward + eye);
    float a = min(rough * rough + 0.5 * uneven, 0.6), nh = max(dot(n, halfway), 0.0), nl = max(dot(n, toward), 0.0);
    float d = a * a / (3.1415927 * pow(nh * nh * (a * a - 1.0) + 1.0, 2.0));
    float fresnel = 0.035 + 0.965 * pow(1.0 - clamp(dot(eye, halfway), 0.0, 1.0), 5.0), nv = max(dot(n, eye), 0.0);
    return d * fresnel * nl / (4.0 * mix(nl, 1.0, a) * mix(nv, 1.0, a) + 0.05);
}
// ... and the lit surface round it, wide and dim.
float wetSky(vec3 n, vec3 eye, vec3 p) {
    vec3 r = reflect(-eye, n);
    if (r.y <= 0.04) return 0.0;
    vec2 at = p.xz + r.xz * (max(uKelpLight.y - p.y, 0.0) / r.y) - uKelpLight.xz;
    return exp(-dot(at, at) / 90.0) * (0.035 + 0.65 * pow(1.0 - clamp(dot(n, eye), 0.0, 1.0), 5.0));
}
"""
_FRAGMENT_HEAD = "#version 460 core\n" + SCENE3D_WATER_GLSL + _LIGHT_GLSL + _SCENE_GLSL + _WET_GLSL

ROCK_FRAGMENT = _FRAGMENT_HEAD + STONE_GLSL + """
in vec3 vWorld;
in vec3 vNormal;
in float vHollow;
// The stone's relief from the three sides it is laid on from: how it rises there (world), how open it lies, its unevenness.
struct Stone { vec3 rise; float open_; float uneven; };
Stone stoneAt(vec3 p, vec3 n, float footprint) {
    vec3 w = pow(abs(n), vec3(5.0));
    w /= w.x + w.y + w.z;
    Stone s = Stone(vec3(0.0), 0.0, 0.0);
    if (w.x > 0.02) { vec4 r = stoneTile(p.zy + 1.7, footprint); s.rise += w.x * vec3(0.0, r.y, r.x); s.open_ += w.x * r.z; s.uneven += w.x * r.w; }
    if (w.y > 0.02) { vec4 r = stoneTile(p.xz, footprint); s.rise += w.y * vec3(r.x, 0.0, r.y); s.open_ += w.y * r.z; s.uneven += w.y * r.w; }
    if (w.z > 0.02) { vec4 r = stoneTile(p.xy + 0.9, footprint); s.rise += w.z * vec3(r.x, r.y, 0.0); s.open_ += w.z * r.z; s.uneven += w.z * r.w; }
    return s;
}
void main() {
    float wideX = length(dFdx(vWorld)), wideY = length(dFdy(vWorld)), footprint = mix(min(wideX, wideY), max(wideX, wideY), 0.25) * lensSoft(vWorld);
    vec3 lie = normalize(vNormal), eye = normalize(uEye - vWorld), toward;
    // The same rock at two sizes, turned against each other, so the tile never shows.
    Stone fine = stoneAt(vWorld, lie, footprint);
    vec3 turned = vec3(0.8 * vWorld.x - 0.6 * vWorld.z, vWorld.y, 0.6 * vWorld.x + 0.8 * vWorld.z) * 0.31 + 5.3;
    Stone broad = stoneAt(turned, normalize(vec3(0.8 * lie.x - 0.6 * lie.z, lie.y, 0.6 * lie.x + 0.8 * lie.z)), footprint * 0.31);
    vec3 wide = vec3(0.8 * broad.rise.x + 0.6 * broad.rise.z, broad.rise.y, -0.6 * broad.rise.x + 0.8 * broad.rise.z);
    vec3 rise = 1.45 * fine.rise + 1.0 * wide;
    vec3 n = normalize(lie - (rise - lie * dot(rise, lie)));
    float uneven = 1.2 * fine.uneven + 0.6 * broad.uneven;
    // What catches the light on wet stone is small: the points of its grain, gone where a pixel cannot hold them.
    // Two sizes of grain, the finer taking over as the eye comes near, so a point stays a few pixels wide.
    float grain = clamp(log2(0.24 / footprint), 3.0, 8.0), size = exp2(floor(grain));
    float beads = mix(smoothstep(0.66, 0.84, skyNoise3(vWorld * size, 701u)), smoothstep(0.66, 0.84, skyNoise3(vWorld * size * 2.0, 701u)), fract(grain));
    beads = mix(0.04 + 7.0 * beads, 0.50, smoothstep(0.025, 0.060, footprint));
    float light = habitatLight(vWorld, 0.45, toward);
    light += 0.30 * habitatOpen * (1.0 - habitatArrives);                 // what comes through the kelp and round it
    // Light rarely reaches into a hollow, of the stone's own or between stones.
    float open_ = 0.55 * fine.open_ + 0.45 * broad.open_, lies = min(vHollow, 1.0), crest = smoothstep(0.98, 1.32, vHollow);
    float growth = skyFbm2(vWorld.xz * 0.9 + vWorld.y * 0.3, 3, 653u), weed = smoothstep(0.46, 0.66, growth + 0.20 * (broad.open_ - 0.5)) * smoothstep(0.1, 0.7, lie.y);
    vec3 stone = mix(vec3(0.021, 0.030, 0.029), vec3(0.034, 0.033, 0.024), smoothstep(0.35, 0.65, skyNoise2(vWorld.xz * 2.3, 661u)));
    stone = mix(stone, vec3(0.034, 0.039, 0.015), 0.6 * weed) * (0.35 + 0.95 * open_);
    float face = max(dot(n, toward), 0.0);
    vec3 round_ = basinMedium(n, 0.0) * (0.9 + 1.7 * n.y) * mix(0.35, 1.0, habitatArrives);
    vec3 colour = stone * (uLightColour * light * face * 8.0 + round_ * 9.0) * lies * (0.30 + 0.70 * open_);
    // The wet skin: its light comes from its own tilts, so it breaks into points along every edge that turns to the
    // opening and leaves the faces black.
    // Wet in runs and patches; a broad face is dull with silt, an edge the water keeps clean shines.
    float clean = smoothstep(0.40, 0.72, skyNoise2(vWorld.xz * 1.7 + vWorld.y * 0.9, 677u) * 0.6 + 0.4 * broad.open_);
    // ... most where the rock turns away from the eye, toward the light behind it: a thin lit line along every back.
    float back = smoothstep(0.52, 0.94, 1.0 - max(dot(lie, eye), 0.0)), upward = smoothstep(0.05, 0.55, lie.y);
    float wet = lies * (0.15 + 0.85 * open_ * open_) * mix(0.02 + 0.22 * crest * upward, 1.0, back * upward) * (0.25 + 0.75 * clean) * mix(1.0, 0.45, weed);
    vec3 warm = mix(mix(uShaftColour, uLightColour, 0.65), vec3(1.0, 0.82, 0.42), 0.45 * weed);
    float shine = wet * beads * wetShine(n, eye, toward, 0.30, uneven) * 110.0;
    colour += warm * light * shine / (1.0 + 0.45 * shine)
            + uShaftColour * wet * habitatArrives * uLightStrength * wetSky(n, eye, vWorld) * 9.0;
    // Seen almost along it, wet stone mirrors the bright water beyond: a line on every back, broken into points by the
    // relief where it tips toward the light.
    float graze = pow(1.0 - clamp(dot(n, eye), 0.0, 1.0), 3.0) * back, tips = pow(max(dot(n, toward), 0.0), 2.0);
    float points = smoothstep(0.70, 1.02, dot(n, normalize(toward + 0.5 * eye)) + 0.75 * (fine.open_ - 0.5));
    colour += (uShaftColour * (0.3 + 0.7 * habitatArrives) * uLightStrength * 0.09 * tips + warm * light * 12.0 * beads * points * points * (0.3 + 0.7 * clean))
            * graze * lies * (0.25 + 0.75 * open_);
    habitatSolid(colour, vWorld);
}
"""

# A stalk's and a leaf's own light, for the draw that stands them in the scene and the one the lens blurs (``NEAR_FRAGMENT``).
# Neither takes a derivative: the caller says how wide a look at the surface takes in.
_COLOUR_GLSL = """
uniform vec3 uKelpColour;
"""
_STEM_LIGHT_GLSL = STONE_GLSL + """
// ``s``: along the stalk (0..1), ``along``: the same in world units, ``x``: across it (-1..1), ``n``: the way its round
// side faces there; ``fine``, ``span``: how much of the stone's relief, and of its own half width, one look takes in.
vec3 stemLight(vec3 p, vec3 across, vec3 front, vec3 eye, float s, float along, float seed, float x, float fine, float span) {
    vec3 n = normalize(across * x + front * sqrt(1.0 - x * x)), toward;
    float light = habitatLight(p, 1.0, toward);
    light += 0.22 * habitatOpen * (1.0 - habitatArrives);
    // Nearly black, rough and slick: what shows it is the light its ridges and nubs mirror.
    float knot = pow(0.5 + 0.5 * cos(6.2831853 * (s * 9.0 + seed)), 10.0), turn = asin(x);
    vec4 bark = stoneTile(vec2(turn * 0.16 + 3.0 * seed, along * 0.55 + 7.0 * seed), fine);
    vec3 up = normalize(cross(front, across));
    n = normalize(n - 0.55 * (bark.x * across + bark.y * up));
    float open_ = bark.z;
    vec3 skin = mix(uKelpColour * vec3(0.22, 0.26, 0.30), uKelpColour * vec3(0.60, 0.70, 0.50), 0.6 * s + 0.4 * knot) * (0.30 + 1.2 * open_);
    vec3 colour = skin * (uLightColour * light * (0.9 * max(dot(n, toward), 0.0) + 0.05) + basinMedium(n, 0.0) * 1.8 * mix(0.35, 1.0, habitatArrives));
    // At its edge a little light comes through the soft skin.
    float edge = pow(abs(x), 6.0) * smoothstep(-0.2, 0.8, dot(across * sign(x), toward));
    colour += uKelpColour * vec3(0.85, 1.0, 0.60) * uLightColour * light * edge * 0.9 * (0.2 + 1.2 * open_);
    // Gone where the stalk is thinner than its knots' light could show: never a row of dots.
    colour += uLightColour * light * (0.5 + 1.6 * knot * smoothstep(0.45, 0.15, span)) * wetShine(n, eye, toward, 0.32, bark.w + 0.6 * span * span) * 8.0;
    return colour;
}
"""
_LEAF_LIGHT_GLSL = BLADE_GLSL + """
uniform float uKelpGlow;         // Leaf Glow: the light that comes through a leaf
// The blade as it lies at a point of a leaf: its relief, the way it faces with it, its gathered margin, and where in the
// surface's net of light it stands.
struct LeafSkin { vec4 blade; vec3 n; float gather; vec2 drawn; };
LeafSkin leafSkin(vec3 p, float t, float v, float edge, float seed, vec3 n, vec3 along, float fine) {
    LeafSkin k;
    float side = v < 0.0 ? 0.0 : 1.0;
    // The blade's own relief, each leaf its own stretch of it, either way up.
    float pick = fract(seed * 7.31), up = pick < 0.5 ? 1.0 : -1.0;
    vec2 at = vec2(clamp(t * mix(0.86, 1.0, fract(seed * 13.7)) + 0.08 * fract(seed * 5.1), 0.0, 1.0), 0.5 + 0.5 * up * sign(v) * edge);
    k.blade = bladeTile(at, fine);
    vec3 outward = normalize(cross(n, along));
    // The margin is gathered into small waves of its own, finer than the blade's: their crests catch the light.
    k.gather = cos(t * 68.0 + 9.0 * skyNoise2(vec2(t * 7.0 + 31.0 * seed, side * 9.0), 743u) + 2.0 * side);
    k.n = normalize(n - (along * (k.blade.x + 0.85 * k.gather * edge * edge * edge) + outward * up * k.blade.y) * 1.25);
    vec3 toward = normalize(uKelpLight - p);
    k.drawn = (p.xz + p.y * toward.xz / max(toward.y, 0.3)) * 2.3 + 0.12 * p.y;
    k.drawn += 0.28 * vec2(sin(k.drawn.y * 2.1 + clockAngle(uSurfaceTravel, 0.50)), sin(k.drawn.x * 1.7 - clockAngle(uSurfaceTravel, 0.43) + 1.1));
    return k;
}
// How much one look at the leaf takes in: of the net, of the leaf's length, and how unevenly its skin lies in it.
struct LeafLook { float net; float along; float uneven; };
vec3 leafLight(vec3 p, vec3 eye, float t, float v, float edge, float seed, float place, LeafSkin k, LeafLook look) {
    float side = v < 0.0 ? 0.0 : 1.0;
    vec3 toward;
    // A leaf's neighbours let some of it through: in their shade it still glows, dimly.
    float light = habitatLight(p, 0.80, toward);
    light = (light + 0.20 * habitatOpen * (1.0 - habitatArrives)) * abs(place);
    // The moving surface gathers it into a net of fine bright lines that slides over the blades; between them it is dim.
    float strand = 1.0 - abs(2.0 * skyNoise2(k.drawn, vec2(0.10, -0.07), uSurfaceTravel, 761u) - 1.0), cross_ = 1.0 - abs(2.0 * skyNoise2(k.drawn * 1.7 + 13.0, vec2(-0.09), uSurfaceTravel, 769u) - 1.0);
    float net = pow(strand, 7.0) + 0.6 * pow(cross_, 9.0);
    light *= 0.36 + 2.1 * net * (1.0 - smoothstep(0.02, 0.10, look.net) * 0.8);
    float facing = dot(k.n, toward), lit = max(facing, 0.0);
    // Through it: green-gold where the blade is thin, all but nothing where it is not; older toward the tip.
    float broad = skyNoise2(vec2(t * 2.6 + 40.0 * seed, v * 1.1 + 9.0 * seed), 733u);
    float thin = clamp(mix(0.42, k.blade.z, 0.70) * (0.60 + 0.8 * broad) * (0.75 + 0.5 * t), 0.0, 1.4);
    vec3 deep = uKelpColour * vec3(0.12, 0.25, 0.36), gold = uKelpColour * mix(vec3(0.62, 0.84, 0.70), vec3(1.24, 1.06, 0.56), smoothstep(0.22, 0.95, thin));
    if (place < 0.0) thin = 0.95;
    if (place < 0.0) gold = mix(0.42, 1.0, smoothstep(3.0, 8.0, distance(uEye, p))) * uKelpColour * mix(vec3(0.62, 0.52, 0.34), vec3(1.75, 1.22, 0.62), t * t) * (0.70 + 3.6 * pow(skyNoise2(vec2(t * 9.0 + 60.0 * seed, 3.0 * seed), 787u), 2.5));
    float forward = 0.55 + 1.0 * pow(max(dot(-eye, toward), 0.0), 3.0), through = 0.22 + 0.78 * abs(facing);
    vec3 colour = uLightColour * light * (gold * thin * through * forward * 2.9 * uKelpGlow + deep * (0.14 + 0.9 * lit))
                + deep * basinMedium(k.n, 0.0) * (1.3 + 0.8 * k.n.y) * mix(0.35, 1.0, habitatArrives);
    // Slick skin: the opening and the lit surface mirrored in every fold.
    float slick = wetShine(k.n, eye, toward, 0.42, look.uneven);
    colour += uLightColour * light * slick * 4.5 * vec3(1.0, 1.0, 0.72) + uShaftColour * habitatArrives * uLightStrength * wetSky(k.n, eye, p) * 0.55 / (1.0 + 12.0 * look.uneven);
    // Beads of light on the crests of the gathered margin: one here, one there, as each turns to the opening.
    float crest = smoothstep(0.90, 1.0, k.gather) * smoothstep(0.88, 0.97, edge);
    if (crest > 0.0) crest *= smoothstep(0.46, 0.74, skyNoise2(vec2(t * 24.0 + 50.0 * seed, side * 11.0), vec2(0.0, 0.4), uSurfaceTravel, 773u));
    colour += uLightColour * mix(vec3(1.0), uKelpColour * 2.4, 0.62) * crest * light * 1.2 * (1.0 - smoothstep(0.010, 0.030, look.along)) * step(0.0, place);
    return colour;
}
"""

STEM_FRAGMENT = _FRAGMENT_HEAD + _COLOUR_GLSL + _STEM_LIGHT_GLSL + """
in vec3 vWorld;
in vec3 vAcross;
in vec3 vToward;
in vec4 vStem;
void main() {
    // Its outline is never a tube's: small nubs where leaves were, each side its own.
    float way = vStem.w * 5.5 + 40.0 * vStem.z, nub = skyNoise2(vec2(way, vStem.x < 0.0 ? 3.0 : 8.0), 773u);
    float limit = 1.0 - 0.22 * (1.0 - smoothstep(0.30, 0.75, nub)), x = vStem.x / limit, span = max(fwidth(x), 1e-4);
    float cover = clamp((1.0 - abs(x)) / span + 0.5, 0.0, 1.0) * kelpSharp(vWorld);
    vec3 colour = stemLight(vWorld, vAcross, vToward, normalize(uEye - vWorld), vStem.y, vStem.w, vStem.z, clamp(x, -1.0, 1.0),
                            0.5 * length(fwidth(vWorld)) * lensSoft(vWorld), span);
    habitatWrite(colour, vWorld, cover);
}
"""

LEAF_FRAGMENT = _FRAGMENT_HEAD + _COLOUR_GLSL + _LEAF_LIGHT_GLSL + """
in vec3 vWorld;
in vec3 vNormal;
in vec3 vAlong;
in vec4 vLeaf;
in float vStalked;               // 1: a stalk's leaf, 0: a tuft's, which stays on its rock whatever the lens does
void main() {
    vec3 eye = normalize(uEye - vWorld), n = normalize(vNormal), along = normalize(vAlong);
    if (dot(n, eye) < 0.0) n = -n;
    float soft = lensSoft(vWorld);
    float t = vLeaf.x, v = vLeaf.y, side = v < 0.0 ? 0.0 : 1.0, edge = abs(v), seed = vLeaf.z;
    // The margin: uneven scallops leaning toward the tip.
    float notch = t * 13.0 + 3.0 * seed + 1.7 * side + 1.6 * skyNoise2(vec2(t * 5.0, side * 5.0 + seed * 30.0), 727u);
    float tooth = fract(notch), deep_ = 0.02 + 0.08 * skyNoise2(vec2(floor(notch) * 3.7, side * 3.0 + seed * 17.0), 739u);
    deep_ *= 1.0 - smoothstep(0.04, 0.16, fwidth(edge));
    float limit = 0.985 - deep_ * (1.0 - sqrt(max(sin(3.1415927 * pow(tooth, 0.75)), 0.0)));
    float span = max(fwidth(edge), 1e-4), cover = clamp((limit - edge) / span + 0.5, 0.0, 1.0) * max(kelpSharp(vWorld), 1.0 - vStalked);
    edge = min(edge / limit, 1.0);
    LeafSkin skin = leafSkin(vWorld, t, v, edge, seed, n, along, max(fwidth(t), 0.25 * span) * soft);
    vec3 tilts = fwidth(skin.n);                                        // within a pixel: folded edges never sparkle
    LeafLook look = LeafLook(max(fwidth(skin.drawn.x), fwidth(skin.drawn.y)) * soft, fwidth(t) * soft, 1.5 * skin.blade.w + 0.5 * dot(tilts, tilts));
    habitatWrite(leafLight(vWorld, eye, t, v, edge, seed, vLeaf.w, skin, look), vWorld, cover);
}
"""

# Near Kelp, Blurs: the stalks and their leaves nearer than the lens is focused, drawn with the glass instead of in the
# scene, each spread by the lens over its own strip. Light that passes a thing nearer than the focus spreads, where the
# thing stands, over a disc as wide as the lens times its share of the way to the focus: what is thinner than the disc
# lets the scene through, so it need not go out of the eye's way. The few that would still fill much of the frame, standing
# at the lens, fade out by how much of it they cover (operator, 17 Dec) and are then not drawn at all.
KELP_LENS_WIDE = 0.16             # the lens's radius (world units) for each unit of Aperture as the lens takes it
NEAR_VERTEX = "#version 460 core\n" + SCENE3D_HASH_GLSL + _VIEW_GLSL + _GRID_GLSL + _STEM_UNIFORMS_GLSL + _STEM_GLSL + f"""
const int NEAR_ROWS = {NEAR_ROWS};
const float KELP_LENS_WIDE = {KELP_LENS_WIDE};
""" + _PLACE_GLSL + _GIVES_GLSL + _SEEN_GLSL + _RADIUS_GLSL + """
uniform vec3 uKelpLens;
out vec3 vWorld;
out vec3 vNormal;    // a leaf's: the way its face lies; a stalk's: toward the eye
out vec3 vAlong;
out vec3 vAcross;
out vec4 vLeaf;      // along (0..1); the side ``across`` is, by its sign; seed; a leaf's light, a stalk's way along
out vec4 vSoft;      // across from its middle, half its width, the lens's disc there (world units); how much of it there is, a stalk's from 1 up
""" + _LEAF_GLSL + """
void main() {
    int own = STEM_LEAVES + 1, plant = gl_InstanceID / own, leaf = gl_InstanceID % own;
    bool stalk = leaf == STEM_LEAVES;
    KelpPlant k = kelpSeen(plant);
    vWorld = vNormal = vAlong = vAcross = vec3(0.0);
    vLeaf = vSoft = vec4(0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    if (k.height <= 0.0) return;
    float s = float(gl_VertexID >> 1) / float(NEAR_ROWS), side = float(gl_VertexID & 1) * 2.0 - 1.0, focus = uKelpLens.x, seed = k.seed, wide, turned = 1.0, place, kept;
    vec3 p, along, across, front;
    // A plant standing at the lens is gone, all of it together.
    float stands = smoothstep(2.8, 5.0, distance(k.root.xz, uEye.xz));
    if (stands <= 0.0) return;
    if (stalk) {
        // The nearest it comes, from foot to crown: a tall one far off may lean this way.
        vec2 foot = k.root.xz - uEye.xz, lean = kelpStem(k, 1.0).xz - uEye.xz - foot;
        if (length(foot + lean * clamp(-dot(foot, lean) / max(dot(lean, lean), 1e-4), 0.0, 1.0)) > focus + 2.0) return;
        p = kelpStem(k, s);
        along = normalize(kelpStem(k, s + 0.012) - kelpStem(k, max(s - 0.012, 0.0)) + vec3(0.0, 1e-5, 0.0));
        across = normalize(cross(along, normalize(p - uEye)) + vec3(1e-5, 0.0, 0.0));
        wide = stemRadius(k, s);
        front = cross(across, along);
        place = s * k.height;
    } else {
        vec4 r;
        KelpLeaf l = kelpLeaf(k, plant, leaf, false, r);
        if (distance(l.base, uEye) - 1.1 * l.length_ > focus + 0.6) return;
        // How much of the frame it covers (of its height squared), its blur with it: over a twelfth it goes, whole.
        vec3 middle = leafPoint(l, 0.5, 0.0);
        float away = max(distance(middle, uEye), 0.3), tall = 0.5 * uProjection[1][1] / away;
        stands *= 1.0 - smoothstep(0.08, 0.24, l.length_ * tall * 2.0 * (1.3 * l.width + KELP_LENS_WIDE * uKelpLens.y * max(1.0 - away / focus, 0.0)) * tall);
        if (stands <= 0.0) return;
        float ahead = s < 0.5 ? 0.02 : -0.02;
        p = leafPoint(l, s, 0.0);
        along = normalize((leafPoint(l, s + ahead, 0.0) - p) * sign(ahead) + vec3(0.0, 1e-6, 0.0));
        vec3 one = leafPoint(l, s, -1.0), other = leafPoint(l, s, 1.0), half_ = 0.5 * (other - one);
        across = normalize(cross(along, normalize(p - uEye)) + vec3(1e-5, 0.0, 0.0));
        wide = max(abs(dot(half_, across)), 0.22 * length(half_));               // as wide as the eye sees it; its folds keep it from a line
        // Where it runs straight at the eye it has no side to spread to: it thins out there, never a fan of spikes.
        kept = stands - stands * smoothstep(0.80, 0.96, abs(dot(along, normalize(p - uEye))));
        turned = dot(half_, across) < 0.0 ? -1.0 : 1.0;
        p = mix(p, 0.5 * (one + other), 0.5);
        front = cross(along, half_) + vec3(0.0, 1e-7, 0.0);
        place = leafPlace(r);
        seed = l.seed;
    }
    if (stalk) kept = 1.0 + stands;
    float far = distance(p, uEye), disc = KELP_LENS_WIDE * uKelpLens.y * max(1.0 - far / max(focus, 0.1), 0.0);
    float reach = far < focus + 1.6 ? wide + max(disc, 0.004 * far) : 0.0;       // nothing to draw past the focus
    vWorld = p + across * side * reach;
    vAlong = along;
    vAcross = across;
    vNormal = normalize(front);
    if (stalk && dot(vNormal, p - uEye) > 0.0) vNormal = -vNormal;
    vLeaf = vec4(s, turned, seed, place);
    vSoft = vec4(side * reach, wide, disc, kept);
    gl_Position = kelpClip(vWorld);
}
"""
NEAR_FRAGMENT = "#version 460 core\n" + SCENE_OIT_GLSL + "layout(location=2) out vec4 Emission;\n" + SCENE3D_WATER_GLSL + _LIGHT_GLSL + _WET_GLSL + _COLOUR_GLSL + _STEM_LIGHT_GLSL + _LEAF_LIGHT_GLSL + """
in vec3 vWorld;
in vec3 vNormal;
in vec3 vAlong;
in vec3 vAcross;
in vec4 vLeaf;
in vec4 vSoft;
void main() {
    float far = distance(uEye, vWorld), pixel = 0.7 * length(fwidth(vWorld)), wide = max(vSoft.y, 1e-4), disc = max(vSoft.z, pixel);
    bool stalk = vSoft.w > 1.0;
    // The strip seen through the lens's disc: its two edges, each as soft as the disc is wide.
    float cover = smoothstep(-1.0, 1.0, (wide - vSoft.x) / disc) + smoothstep(-1.0, 1.0, (wide + vSoft.x) / disc) - 1.0;
    // The scene holds it where it is in focus; there the two draws pass it over without a seam. At the lens it is gone.
    cover *= (1.0 - smoothstep(uKelpLens.x, uKelpLens.x + 0.5, far)) * smoothstep(0.5, 3.0, far) * (stalk ? vSoft.w - 1.0 : vSoft.w);
    vec3 eye = normalize(uEye - vWorld), colour;
    // Across it, the light of its whole width runs out over the disc: its edges are nowhere but in the cover.
    float t = clamp(vLeaf.x, 0.0, 1.0), seed = vLeaf.z, soft = disc / wide, x = clamp(vSoft.x / (wide + disc), -1.0, 1.0) * mix(1.0, 0.75, min(soft, 1.0));
    if (stalk) colour = stemLight(vWorld, vAcross, normalize(vNormal), eye, t, vLeaf.w, seed, x, max(pixel, disc), soft);
    else {
        vec3 n = normalize(vNormal);
        if (dot(n, eye) < 0.0) n = -n;
        float v = x * sign(vLeaf.y), long_ = disc * 0.4;
        LeafSkin skin = leafSkin(vWorld, t, v, abs(v), seed, n, normalize(vAlong), max(long_, 0.12 * soft));
        // Its veins go before its colour does.
        float gone = min(1.6 * soft, 1.0);
        skin.n = normalize(mix(skin.n, n, gone)); skin.gather *= 1.0 - gone; skin.blade.z = mix(skin.blade.z, 0.55, gone);
        colour = leafLight(vWorld, eye, t, v, abs(v), seed, vLeaf.w, skin, LeafLook(2.3 * max(disc, pixel), long_, 1.5 * skin.blade.w + 0.2 * min(soft, 1.0)));
    }
    vec3 behind;
    sceneTransparent(habitatSeen(colour, vWorld, behind) * cover, cover, far);
    Emission = vec4(0.0);
}
"""

# The habitat's outlines are drawn at two samples a pixel: stairs on every long edge. This draw finds each edge in the
# scene as it stands (the captured copy), follows it both ways to its ends and shifts the pixel across it by how far along
# the step it lies; a speck thinner than a pixel is eased into what is round it. Where nothing steps it draws nothing.
EDGES_VERTEX = """#version 460 core
void main() { gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.0, 1.0); }
"""
EDGES_FRAGMENT = f"""#version 460 core
layout(location = 0) out vec4 FragColor;
layout(binding = {EB_SAMPLERS["uBackground"]}) uniform sampler2D uBackground;
""" + """
layout(std140, binding = 18) uniform EbKelpEdges { vec4 u_scene_item; } blk_EbKelpEdges;
// The scene stands in the first columns and the last rows of a target a little larger than it: never past its edge.
vec4 looked(vec2 at) {
    vec2 size = vec2(textureSize(uBackground, 0)), scene = blk_EbKelpEdges.u_scene_item.zw;
    return textureLod(uBackground, clamp(at, vec2(0.5, size.y - scene.y + 0.5) / size, vec2(scene.x - 0.5, size.y - 0.5) / size), 0.0);
}
float seen(vec2 at) {                       // as bright as the eye takes it: the scene's light is not yet shown
    float l = dot(looked(at).rgb, vec3(0.25, 0.65, 0.10));
    return sqrt(l / (1.0 + l));
}
const float KELP_LENS_WIDEST = 32.0;
// What stands too near the eye is spread by the lens, over what is behind it too. Each point of the disc counts as far
// as its own circle reaches this pixel, as light does; where nothing near stands this is a few looks and no more.
bool spread(vec2 at, vec2 px, vec4 mine) {
    float widest = 0.0085 / px.y, own = (1.0 - mine.a) * KELP_LENS_WIDEST, reach = own;
    const float turn = 2.39996323;
    for (int i = 0; i < 6; ++i) {
        float r = (float(i) + 0.6) / 6.0 * widest, a = turn * float(i);
        reach = max(reach, (1.0 - looked(at + vec2(cos(a), sin(a)) * r * px).a) * KELP_LENS_WIDEST);
    }
    if (reach < 0.6) return false;
    reach = min(reach, widest);
    vec4 near_ = vec4(0.0), behind = vec4(mine.rgb, 1.0) * step(own, 0.6);
    for (int i = 0; i < 20; ++i) {
        float r = sqrt((float(i) + 0.5) / 20.0) * reach, a = turn * float(i);
        vec4 c = looked(at + vec2(cos(a), sin(a)) * r * px);
        float circle = (1.0 - c.a) * KELP_LENS_WIDEST;
        if (circle < 0.6) { behind += vec4(c.rgb, 1.0) * 0.15; continue; }
        near_ += vec4(c.rgb, 1.0) * clamp(circle - r + 1.0, 0.0, 1.0) * reach * reach / (20.0 * circle * circle);
    }
    vec3 back = behind.a > 0.0 ? behind.rgb / behind.a : mine.rgb;
    FragColor = vec4(mix(back, near_.rgb / max(near_.a, 1e-4), min(near_.a, 1.0)), 1.0);
    return true;
}
void main() {
    vec2 px = 1.0 / vec2(textureSize(uBackground, 0)), at = gl_FragCoord.xy * px, x = vec2(px.x, 0.0), y = vec2(0.0, px.y);
    vec2 scene = blk_EbKelpEdges.u_scene_item.zw;
    if (gl_FragCoord.x >= scene.x || gl_FragCoord.y < float(textureSize(uBackground, 0).y) - scene.y) discard;
    vec4 mine = looked(at);
    if (spread(at, px, mine)) return;
    float m = seen(at), n = seen(at - y), s = seen(at + y), w = seen(at - x), e = seen(at + x);
    float high = max(m, max(max(n, s), max(w, e))), low = min(m, min(min(n, s), min(w, e))), range = high - low;
    if (range < max(0.022, 0.09 * high)) {
        if (mine.a > 0.9999) discard;
        FragColor = vec4(mine.rgb, 1.0);
        return;
    }
    float nw = seen(at - x - y), ne = seen(at + x - y), sw = seen(at - x + y), se = seen(at + x + y);
    bool level = abs(nw + sw - 2.0 * w) + 2.0 * abs(n + s - 2.0 * m) + abs(ne + se - 2.0 * e)
              >= abs(nw + ne - 2.0 * n) + 2.0 * abs(w + e - 2.0 * m) + abs(sw + se - 2.0 * s);
    vec2 along = level ? x : y, across = level ? y : x;
    float before = level ? n : w, after = level ? s : e, step_ = max(abs(before - m), abs(after - m)), other = after;
    if (abs(before - m) >= abs(after - m)) { across = -across; other = before; }
    float mean = 0.5 * (m + other);
    const float strides[7] = float[7](1.0, 1.5, 2.0, 2.0, 3.0, 4.0, 8.0);
    vec2 reach = vec2(0.0), end = vec2(0.0);
    for (int way = 0; way < 2; ++way) {
        float gone = 0.0, off = 0.0;
        for (int i = 0; i < 7; ++i) {
            gone += strides[i];
            off = seen(at + 0.5 * across + (way == 0 ? -along : along) * gone) - mean;
            if (abs(off) >= 0.25 * step_) break;
        }
        reach[way] = gone; end[way] = off;
    }
    float nearest = min(reach.x, reach.y), off = reach.x < reach.y ? end.x : end.y;
    float shift = (m < mean) != (off < 0.0) ? 0.5 - nearest / (reach.x + reach.y) : 0.0;
    float round_ = (2.0 * (n + s + w + e) + nw + ne + sw + se) / 12.0, speck = clamp(abs(round_ - m) / range, 0.0, 1.0);
    speck = speck * speck * (3.0 - 2.0 * speck);
    FragColor = vec4(looked(at + across * max(shift, 0.55 * speck * speck)).rgb, 1.0);
}
"""

#: Each stage as written, before its uniforms are one block (``extruded_bubble_shelf`` builds its own family of them).
HABITAT_SOURCES = AsWritten({"rock_vertex": ROCK_VERTEX, "stem_vertex": STEM_VERTEX, "leaf_vertex": LEAF_VERTEX,
                             "near_vertex": NEAR_VERTEX, "rock": ROCK_FRAGMENT, "stem": STEM_FRAGMENT,
                             "leaf": LEAF_FRAGMENT, "near": NEAR_FRAGMENT})
_FAMILY, HABITAT_BLOCK = portable_family(
    HABITAT_SOURCES,
    (("rock_vertex", ("rock",)), ("stem_vertex", ("stem",)), ("leaf_vertex", ("leaf",)), ("near_vertex", ("near",))),
    block="EbHabitat", samplers=EB_SAMPLERS)
# The module's own texts are the converted ones, as the program module's are.
ROCK_VERTEX, STEM_VERTEX, LEAF_VERTEX, NEAR_VERTEX, ROCK_FRAGMENT, STEM_FRAGMENT, LEAF_FRAGMENT, NEAR_FRAGMENT = (
    _FAMILY[key] for key in ("rock_vertex", "stem_vertex", "leaf_vertex", "near_vertex", "rock", "stem", "leaf", "near"))
#: Each draw's (vertex, fragment) text over the family's one block.
HABITAT_DRAWS = {name: (_FAMILY[f"{name}_vertex"], _FAMILY[name]) for name in ("rock", "stem", "leaf", "near")}
HABITAT_COMPUTE = {"ground": GROUND_COMPUTE, "plants": PLANTS_COMPUTE, "shade_count": SHADE_COUNT_COMPUTE,
                   "shade_sweep": SHADE_SWEEP_COMPUTE,
                   "relief": RELIEF_COMPUTE}

__all__ = ["EDGES_FRAGMENT", "EDGES_VERTEX", "GROUND", "GROUND_ALONE_GLSL", "GROUND_NODES", "HABITAT_BLOCK", "HABITAT_COMPUTE", "HABITAT_DRAWS", "HABITAT_SOURCES", "PLANTS", "SHADE", "SHADE_COUNT",
           "SHADE_GRID_GLSL", "SHADE_SIZE",
           "STEMS", "STEM_LEAVES", "TUFTS", "TUFT_LEAVES", "buffer_bytes", "ground_rows", "ground_vertices",
           "leaf_vertices", "near_strips", "near_vertices", "shade_groups", "stem_vertices", "tuft_strips"]
