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
    PLACE_RISE, PLACE_WIDTH, SHADE, SHADE_COUNT, SHADE_GRID_GLSL, SHADE_SIZE,
)
from rendering.gl_programs.portable import portable_family
from rendering.gl_programs.scene3d import SCENE3D_HASH_GLSL
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL

#: The ground's grid: nodes across (x) and along (z), its half reach and its middle (world units).
GROUND_NODES = (384, 320)
GROUND_REACH = (34.0, 42.0)
GROUND_MIDDLE = (0.0, 6.0)
#: The most plants of each kind, the leaves each carries, and how many plants make a stand.
STEMS, TUFTS = 180, 720
STEM_LEAVES, TUFT_LEAVES = 9, 7
STAND, TUFT_STAND = 3, 6
#: The strips: rings along a stalk, rows along a leaf.
STEM_RINGS, LEAF_ROWS, LEAF_COLUMNS = 30, 28, 4
#: A plant's record (vec4s).
PLANT_ROWS = 3
#: The storage the two entries write and the draws read (block bindings: the beads' drift and wakes, unused here).
GROUND, PLANTS = "kelp_ground", "kelp_plants"
GROUND_BINDING, PLANTS_BINDING = 6, 7
#: The light grid's counting buffer and its image as the two entries bind them (``extruded_bubble_light_grid``).
SHADE_COUNT_BINDING, SHADE_IMAGE_BINDING = 12, 13
#: The compute entries' own block.
COMPUTE_BLOCK_BINDING = 14
#: What the two entries work from: the settings' names, in their block's order.
LAYOUT_MEMBERS = ("kelp_seed", "kelp_slope", "kelp_boulders", "kelp_height")


def stem_vertices() -> int:
    return 2 * (STEM_RINGS + 1)


def leaf_vertices() -> int:
    """A leaf's columns as one strip, each joined to the next by two repeated points."""
    return LEAF_COLUMNS * 2 * (LEAF_ROWS + 1) + 2 * (LEAF_COLUMNS - 1)


def ground_vertices() -> int:
    return 2 * GROUND_NODES[0]


def ground_rows() -> int:
    return GROUND_NODES[1] - 1


def buffer_bytes() -> dict[str, int]:
    return {GROUND: 16 * GROUND_NODES[0] * GROUND_NODES[1], PLANTS: 16 * PLANT_ROWS * (STEMS + TUFTS),
            SHADE_COUNT: 4 * SHADE_SIZE[0] * SHADE_SIZE[1] * SHADE_SIZE[2]}


def shade_groups() -> dict[str, tuple[int, int, int]]:
    """The light grid's two entries' groups: every plant, every column."""
    return {"count": (-(-(STEMS + TUFTS) // 32), 1, 1), "sweep": (-(-SHADE_SIZE[0] // 8), -(-SHADE_SIZE[1] // 8), 1)}


_GRID_GLSL = f"""
const ivec3 SHADE_SIZE = ivec3({SHADE_SIZE[0]}, {SHADE_SIZE[1]}, {SHADE_SIZE[2]});
const float SHADE_RISE = {PLACE_RISE:.2f};
""" + """
const float SHADE_DEEP = 17.5;      // the deepest row, under the surface
const float SHADE_TURN = 1.22;      // the widest way the columns lean (radians)
vec3 shadeAt(vec3 p, vec3 place) {
    float below = max(place.y - p.y, 0.25);
    vec2 turn = atan((p.xz - place.xz) / below) / SHADE_TURN;
    return vec3(turn * 0.5 + 0.5, (below - SHADE_RISE) / SHADE_DEEP);
}
vec3 shadePlace(vec3 at, vec3 place) {
    float below = SHADE_RISE + at.z * SHADE_DEEP;
    return place + vec3(tan((at.x * 2.0 - 1.0) * SHADE_TURN) * below, -below, tan((at.y * 2.0 - 1.0) * SHADE_TURN) * below);
}
"""


_GRID_GLSL = f"""
const ivec2 GROUND_NODES = ivec2({GROUND_NODES[0]}, {GROUND_NODES[1]});
const vec2 GROUND_REACH = vec2({GROUND_REACH[0]:.1f}, {GROUND_REACH[1]:.1f});
const vec2 GROUND_MIDDLE = vec2({GROUND_MIDDLE[0]:.1f}, {GROUND_MIDDLE[1]:.1f});
const int STEMS = {STEMS};
const int TUFTS = {TUFTS};
const int STEM_LEAVES = {STEM_LEAVES};
const int TUFT_LEAVES = {TUFT_LEAVES};
const int STAND = {STAND};
const int TUFT_STAND = {TUFT_STAND};
""" + """
vec2 groundPlace(ivec2 node) {
    // Fine in the middle, wide at the rim: never a step between two densities.
    vec2 u = vec2(node) / vec2(GROUND_NODES - 1) * 2.0 - 1.0, a = abs(u);
    return GROUND_MIDDLE + GROUND_REACH * sign(u) * a * (0.36 + 0.64 * a * a);
}
"""

# The height of the ground at any place (the entries alone call it: the draws read the grid).
_HEIGHT_GLSL = """
float kelpRandom(uint key, uint salt) { return sceneRandom(key, salt, 977u + kelp_seed); }
// Rounded stones packed in warped cells: the highest dome over a place, 0 between them.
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
        vec2 d = q - (vec2(at) + 0.2 + 0.6 * r.xy);
        float turn = 6.2831853 * r.z;                           // longer one way than the other, each its own way
        d = mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * d * vec2(0.8, 1.25);
        float size = 0.34 + 0.34 * r.z, away = length(d) / size;
        top = max(top, size * (0.55 + 0.6 * r.x) * sqrt(max(1.0 - away * away * away, 0.0)));
    }
    return top * cell;
}
float kelpHeight(vec2 p) {
    uint s = 401u + kelp_seed * 31u;
    vec2 warp = vec2(skyFbm2(p * 0.12, 3, s), skyFbm2(p * 0.12 + 7.3, 3, s + 7u)) - 0.5;
    vec2 w = p + 4.0 * warp;
    // The valley wanders along the view; past its floor the ground climbs at both sides, never through the surface.
    float across = w.x - 1.1 * sin(p.y * 0.16 + 1.3), out_ = max(abs(across) - 2.4, 0.0);
    float climb = kelp_slope * (0.80 * out_ + 0.070 * out_ * out_);
    climb = 12.5 * (1.0 - exp(-climb / 12.5));
    float h = -7.2 + climb + 0.9 * (skyFbm2(p * 0.21 + 3.1, 3, s + 13u) - 0.5) * (1.0 + 0.35 * out_);
    // Ledges: the slope steps where the rock is layered.
    float step_ = 1.35, layer = h / step_ + 0.9 * skyFbm2(p * 0.17, 2, s + 19u);
    float tread = floor(layer) + smoothstep(0.50, 0.98, fract(layer));
    h += (tread - layer) * step_ * 0.55 * smoothstep(0.0, 1.6, out_) * kelp_boulders;
    vec2 grit = p + 0.5 * (vec2(skyFbm2(p * 0.8, 3, s + 23u), skyFbm2(p * 0.8 + 5.1, 3, s + 29u)) - 0.5);
    h += kelp_boulders * (1.15 * kelpStones(grit, 3.6, 0.62, 11u) + 0.72 * kelpStones(grit, 1.55, 0.75, 17u)
                          + 0.50 * kelpStones(grit, 0.62, 0.75, 23u));
    h += kelp_boulders * 0.28 * (skyFbm2(p * 1.9, 4, s + 37u) - 0.5);
    // A clear bowl round the home view, whatever the layout: the eye never starts inside a rock.
    float bowl = -6.5 + 0.85 * max(length((p - vec2(0.0, 15.0)) * vec2(1.0, 0.8)) - 1.6, 0.0), k = 0.9;
    float m = clamp(0.5 + 0.5 * (bowl - h) / k, 0.0, 1.0);
    return mix(bowl, h, m) - k * m * (1.0 - m);
}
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
    float h = kelpHeight(p);
    float left = kelpHeight(p - vec2(e.x, 0.0)), right = kelpHeight(p + vec2(e.x, 0.0));
    float near = kelpHeight(p - vec2(0.0, e.y)), far = kelpHeight(p + vec2(0.0, e.y));
    vec3 n = normalize(vec3((left - right) / (2.0 * e.x), 1.0, (near - far) / (2.0 * e.y)));
    // How hollow it lies: the ground round it against its own height, near and a little further out. Above 1 it is a
    // crest: the ground falls away from it all round.
    float hollow = 0.0;
    for (int i = 0; i < 12; ++i) {
        float turn = 2.3999632 * float(i), reach = 0.25 + 0.14 * float(i);
        hollow += clamp((kelpHeight(p + reach * vec2(cos(turn), sin(turn))) - h) / reach, -0.8, 1.2) / 12.0;
    }
    kelpGround[node.y * GROUND_NODES.x + node.x] = vec4(h, n.x, n.z, clamp(1.0 - 1.15 * hollow, 0.08, 1.4));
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
    bool young = !tuft && stand % 4 == 1;         // one stand in four is low and keeps to the valley, out of the light
    vec4 rows[3] = vec4[3](vec4(0.0), vec4(0.0), vec4(0.0));
    for (int tries = 0; tries < 24; ++tries) {
        // A stand picks its place, then its plants theirs round it.
        uint group = uint(stand) * 131u + uint(tries), own = uint(i) * 197u + uint(tries) * 7u + 3u;
        vec2 u = vec2(kelpRandom(group, 41u), kelpRandom(group, 42u));
        float side = kelpRandom(uint(stand), 43u) < 0.5 ? -1.0 : 1.0;
        vec2 p = tuft ? vec2((u.x * 2.0 - 1.0) * 11.0, 13.0 - 22.0 * u.y)
               : young ? vec2(side * (0.8 + 5.5 * u.x), 5.0 - 20.0 * u.y)
                       : vec2(side * (kelpOpen(vec2(0.0, 13.0 - 30.0 * u.y)) + 11.0 * pow(u.x, 1.5)), 13.0 - 30.0 * u.y);
        float turn = 6.2831853 * kelpRandom(own, 44u), reach = (tuft ? 0.75 : 2.1) * sqrt(kelpRandom(own, 45u));
        p += reach * vec2(cos(turn), sin(turn));
        float h = kelpHeight(p);
        vec2 slope = vec2(kelpHeight(p + vec2(0.15, 0.0)) - h, kelpHeight(p + vec2(0.0, 0.15)) - h) / 0.15;
        bool open = abs(p.x) < (tuft || young ? 0.0 : kelpOpen(p) - 0.6);
        bool eye = length(p - vec2(0.0, 15.0)) < (tuft ? 2.2 : 3.4);     // never in the home camera's face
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
        if (young) tall = min(mix(2.2, 5.2, vary), room);
        tall *= tuft ? mix(1.0, kelp_height, 0.5) : kelp_height;
        // Stands lean together, a little toward the light over the valley.
        vec2 lean = 0.10 * vec2(kelpRandom(uint(stand), 48u) - 0.5, kelpRandom(uint(stand), 49u) - 0.5)
                  + 0.10 * vec2(kelpRandom(own, 50u) - 0.5, kelpRandom(own, 51u) - 0.5) - vec2(0.010 * p.x, 0.0);
        rows[0] = vec4(p.x, h - 0.12, p.y, tall);
        rows[1] = vec4(lean, 6.2831853 * kelpRandom(own, 52u), seed);
        rows[2] = vec4(tuft ? 1.0 : 0.0, tuft ? 0.0 : young ? 0.026 : mix(0.040, 0.088, pow(kelpRandom(own, 53u), 1.6)),
                       tuft ? tall * 1.25 : young ? tall * 0.55 : mix(2.3, 4.4, kelpRandom(own, 54u)), kelpRandom(uint(stand), 55u));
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
// The rock gives way under the eye and along the eye's line to the middle of the scene: how high it may stand there.
float kelpStonesHere(vec2 p) {
    // Rounded stones there too, never a smooth bank.
    vec2 w = p + 0.8 * vec2(skyNoise2(p * 0.7, 761u), skyNoise2(p * 0.7 + 5.3, 769u));
    float big = abs(2.0 * skyNoise2(w * 0.46, 701u) - 1.0), mid = abs(2.0 * skyNoise2(w * 1.15 + 3.7, 709u) - 1.0);
    return 1.55 * sqrt(big + 0.02) + 0.55 * sqrt(mid + 0.02) + 0.12 * abs(2.0 * skyNoise2(p * 2.9 + 8.1, 719u) - 1.0);
}
float kelpAside(vec2 p) {
    vec2 a = uEye.xz;
    return length(p - a * (1.0 - clamp(dot(p - a, -a) / max(dot(a, a), 1e-3), 0.0, 1.0)));
}
float kelpCap(vec2 p) {
    vec2 a = uEye.xz;
    float t = clamp(dot(p - a, -a) / max(dot(a, a), 1e-3), 0.0, 1.0);
    float aside = max(length(p - a * (1.0 - t)) - 1.2, 0.0);
    float stones = kelpStonesHere(p);
    return uEye.y - 4.6 - 1.6 * t + aside * (0.40 + 0.018 * aside) + stones * min(0.4 + 0.4 * aside, 1.25);
}
const float KELP_CAP_SOFT = 0.8;
float kelpKept(float cap, float h) { return clamp(0.5 + 0.5 * (cap - h) / KELP_CAP_SOFT, 0.0, 1.0); }  // 1: as it lies
float kelpStands(float cap, float h, float kept) { return mix(cap, h, kept) - KELP_CAP_SOFT * kept * (1.0 - kept); }
"""

# The plants' rest pose and its bend, for the stalk and the leaves alike.
_STEM_UNIFORMS_GLSL = """
uniform vec4 uKelpCurrent;   // the sway's phase, how far the current leans the kelp, the sway's width, the flutter
uniform vec2 uKelpAlong;     // the current's way across the world (unit, x and z)
uniform float uKelpDensity;  // Kelp Density: the stands grow one after another, so moving it never pops one in
uniform float uKelpLeaf;     // Leaf Size
"""
_STEM_GLSL = f"""
layout(std430, binding = {PLANTS_BINDING}) readonly buffer EbKelpPlants {{ vec4 kelpPlants[]; }};
const int PLANT_ROWS = {PLANT_ROWS};
""" + """
struct KelpPlant { vec3 root; float height; vec2 lean; float yaw; float seed; float tuft; float radius; float leaf;
                   float stand; };
KelpPlant kelpPlant(int i) {
    vec4 a = kelpPlants[i * PLANT_ROWS], b = kelpPlants[i * PLANT_ROWS + 1], c = kelpPlants[i * PLANT_ROWS + 2];
    float stands = float(i < STEMS ? STEMS / STAND : TUFTS / TUFT_STAND);
    float grown = clamp(uKelpDensity * stands - float(i < STEMS ? i / STAND : (i - STEMS) / TUFT_STAND), 0.0, 1.0);
    return KelpPlant(a.xyz, a.w * grown, b.xy, b.z, b.w, c.x, c.y * grown, c.z * grown, c.w);
}
// The stalk's point at s (0 its root, 1 its tip): a slow S at rest, leaned and swayed by the current, more toward the
// tip and later than at the root, its length kept; a tip that would break the surface lies along under it.
vec3 kelpStem(KelpPlant k, float s) {
    float phase = uKelpCurrent.x + 6.2831853 * k.stand;
    vec2 way = vec2(cos(k.yaw), sin(k.yaw)), across = vec2(-way.y, way.x);
    vec2 curve = way * (0.030 * sin(s * 4.6 + 6.28 * k.seed) * s + 0.085 * s * s)
               + across * (0.016 * sin(s * 7.4 + 17.0 * k.seed) * min(s * 3.0, 1.0) + 0.003 * sin(s * 31.0 + 40.0 * k.seed));
    float sway = sin(phase - 2.3 * s + 0.9 * k.seed) + 0.35 * sin(1.7 * phase - 4.1 * s + 5.0 * k.seed);
    vec2 bent = uKelpAlong * (uKelpCurrent.y * s * s + uKelpCurrent.z * sway * pow(s, 1.4))
              + vec2(-uKelpAlong.y, uKelpAlong.x) * uKelpCurrent.z * 0.4 * sin(0.83 * phase - 1.9 * s + 9.0 * k.seed) * s;
    vec2 off = k.lean * s + curve + bent;
    float up = s - 0.5 * dot(off, off) / max(s, 0.15);
    vec3 p = k.root + k.height * vec3(off.x, up, off.y);
    float over = max(p.y - 8.0, 0.0);
    p.y -= over - 0.45 * (1.0 - exp(-over / 0.45));
    p.xz += uKelpAlong * over * 0.7;
    return p;
}
"""

# A plant on the ground as it is drawn: it goes down with the rock that gives way, and is gone before it stands in the way.
_SEEN_GLSL = """
KelpPlant kelpSeen(int i) {
    KelpPlant k = kelpPlant(i);
    float cap = kelpCap(k.root.xz), given = k.root.y - kelpStands(cap, k.root.y, kelpKept(cap, k.root.y));
    float left = smoothstep(1.4, 3.2, kelpAside(k.root.xz));
    k.root.y -= given; k.height *= left; k.leaf *= left; k.radius *= left;
    return k;
}
"""

# One leaf from the stalk's point it grows at.
_LEAF_GLSL = """
struct KelpLeaf { vec3 base; vec2 out_; float rise; float curl; float length_; float width; float roll; float seed; };
// The leaf's point: its midrib leaves the stalk upward, arches over and hangs (an arc in closed form), its margins
// ruffle more toward their edge, the whole rolling a little along its length.
vec3 leafPoint(KelpLeaf l, float t, float v) {
    float c = l.curl, a = l.rise - c * t;
    vec2 arc = vec2(sin(l.rise) - sin(a), cos(a) - cos(l.rise)) / c * l.length_;
    vec3 outward = vec3(l.out_.x, 0.0, l.out_.y), side = vec3(-l.out_.y, 0.0, l.out_.x);
    vec3 along = outward * cos(a) + vec3(0.0, sin(a), 0.0), over = outward * -sin(a) + vec3(0.0, cos(a), 0.0);
    float roll = l.roll * (0.25 + t), phase = uKelpCurrent.x * 1.6 + 17.0 * l.seed;
    vec3 across = side * cos(roll) + over * sin(roll), up = over * cos(roll) - side * sin(roll);
    // A lance: narrow where it leaves the stalk, widest a third along, drawn out to a long fine tip.
    float width = l.width * 4.0 * pow(t + 0.004, 0.72) * pow(max(1.0 - t, 0.0), 1.35);
    float waves = l.length_ / l.width * 0.27;
    width *= 1.0 + 0.04 * v * v * sin(t * waves * 12.9 + 23.0 * l.seed + (v > 0.0 ? 0.0 : 1.7));
    float ruffle = v * v * 0.13 * (sin(t * waves * 6.2831853 + 31.0 * l.seed + (v > 0.0 ? 0.0 : 2.1) - phase * 0.5)
                                   + 0.6 * sin(t * waves * 9.3 + 11.0 * l.seed + v));
    vec3 p = l.base + outward * arc.x + vec3(0.0, arc.y, 0.0) + across * v * width + up * width * (ruffle - 0.26 * v * v);
    // A slow wave runs down the leaf toward its tip; a hit shakes it.
    p += side * l.length_ * t * t * (0.10 * uKelpCurrent.z * 8.0 * sin(phase - 3.0 * t)
                                     + 0.07 * uKelpCurrent.w * sin(phase * 5.0 - 7.0 * t));
    return p;
}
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
    vec2 way = vec2(cos(turn), sin(turn)) + uKelpAlong * (0.3 + 1.2 * uKelpCurrent.y);
    l.out_ = normalize(way + vec2(1e-4));
    float grown = tuft ? 1.0 : smoothstep(0.0, 0.16, at) * mix(1.0, 0.62, at * at) * (leaf % 4 == 3 ? 0.45 : 1.0);
    l.length_ = k.leaf * mix(0.55, 1.15, r.z) * grown * uKelpLeaf;
    // Half the tufts are fine wiry growth on the rock, the rest small kelp.
    l.width = (tuft ? (k.seed < 0.6 ? 0.013 : 0.050) : 0.072) * l.length_ * mix(0.75, 1.25, r.w);
    l.rise = (tuft ? mix(1.15, 1.5, r.y) : mix(0.75, 1.30, r.x)) - 0.25 * uKelpCurrent.y;
    l.curl = tuft ? mix(0.7, 2.6, r.z) : mix(1.7, 3.1, r.y);
    l.roll = (r.w - 0.5) * 1.3;
    l.seed = r.z;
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
    ivec2 node = ivec2(gl_VertexID >> 1, gl_InstanceID + (gl_VertexID & 1));
    vec4 g = kelpGround[node.y * GROUND_NODES.x + node.x];
    vec2 p = groundPlace(node);
    float cap = kelpCap(p), kept = kelpKept(cap, g.x);
    vec2 rise = -g.yz / sqrt(max(1.0 - dot(g.yz, g.yz), 1e-3));
    vec2 capRise = vec2(kelpCap(p + vec2(0.05, 0.0)) - cap, kelpCap(p + vec2(0.0, 0.05)) - cap) / 0.05;
    rise = mix(capRise, rise, kept);
    vWorld = vec3(p.x, kelpStands(cap, g.x, kept), p.y);
    vNormal = normalize(vec3(-rise.x, 1.0, -rise.y));
    vHollow = mix(0.55 + 0.85 * smoothstep(0.80, 1.85, kelpStonesHere(p)), g.w, kept);
    gl_Position = kelpClip(vWorld);
}
"""

STEM_VERTEX = "#version 460 core\n" + _VIEW_GLSL + _GRID_GLSL + _STEM_UNIFORMS_GLSL + _STEM_GLSL + f"""
const int STEM_RINGS = {STEM_RINGS};
""" + _PLACE_GLSL + _GIVES_GLSL + _SEEN_GLSL + """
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
    // Swollen a little where each leaf leaves it, thinner toward the tip, held to the rock by a spread foot.
    float radius = k.radius * mix(1.0, 0.34, s) * (1.0 + 1.6 * exp(-s * k.height * 3.2))
                 * (1.0 + 0.20 * pow(0.5 + 0.5 * cos(6.2831853 * s * float(STEM_LEAVES)), 6.0)
                        + 0.26 * (skyNoise2(vec2(s * k.height * 2.3, 31.0 * k.seed), 769u) - 0.5));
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
""" + _PLACE_GLSL + _GIVES_GLSL + _SEEN_GLSL + """
out vec3 vWorld;
out vec3 vNormal;
out vec3 vAlong;
out vec4 vLeaf;      // along (0..1), across (-1..1), seed, how much light its place in the stand takes
""" + _LEAF_GLSL + """
void main() {
    int stemLeaves = uKelpStems * STEM_LEAVES, id = gl_InstanceID;
    bool tuft = id >= stemLeaves;
    int plant = tuft ? STEMS + (id - stemLeaves) / TUFT_LEAVES : id / STEM_LEAVES;
    int leaf = tuft ? (id - stemLeaves) % TUFT_LEAVES : id % STEM_LEAVES;
    KelpPlant k = kelpSeen(plant);
    vec4 r;
    // Where on the strip: the columns side by side, joined by repeated points.
    int column = gl_VertexID / (2 * (LEAF_ROWS + 1) + 2), within = gl_VertexID % (2 * (LEAF_ROWS + 1) + 2);
    if (within >= 2 * (LEAF_ROWS + 1)) {                        // the join: this column's last point, the next's first
        if (within == 2 * (LEAF_ROWS + 1)) within -= 1; else { ++column; within = 0; }
    }
    float t = float(within >> 1) / float(LEAF_ROWS), v = float(column + (within & 1)) / float(LEAF_COLUMNS) * 2.0 - 1.0;
    KelpLeaf l = kelpLeaf(k, plant, leaf, tuft, r);
    vec3 p = leafPoint(l, t, v);
    vec3 dt = leafPoint(l, min(t + 0.02, 1.0), v) - leafPoint(l, max(t - 0.02, 0.0), v);
    vec3 dv = leafPoint(l, clamp(t, 0.03, 0.97), v + 0.05) - leafPoint(l, clamp(t, 0.03, 0.97), v - 0.05);
    vWorld = p;
    vAlong = normalize(dt + vec3(0.0, 1e-6, 0.0));
    vNormal = normalize(cross(dt, dv) + vec3(0.0, 1e-7, 0.0));
    vLeaf = vec4(t, v, l.seed, tuft && k.seed < 0.6 ? 3.0 : mix(0.45, 2.2, r.x * r.x));
    gl_Position = k.height > 0.0 ? kelpClip(p) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""

# The light grid (``SHADE_GRID_GLSL``), made again with each record: the first entry lays every bent leaf, stalk and tuft
# into the columns it stands in, as the share of a column's width it covers; the second runs down every column, takes
# away what each row holds (the ground holds it all) and leaves how much light arrives. Its members are the habitat's
# own, under the names the record gives them (``extruded_bubble_shaders.member_name``).
_SHADE_HEAD = "#version 460 core\n" + """%s
layout(std140, binding = """ + str(COMPUTE_BLOCK_BINDING) + """) uniform EbKelpShade {
    vec4 habitat_u_kelp_current;
    vec2 habitat_u_kelp_along;
    float habitat_u_kelp_density;
    float habitat_u_kelp_leaf;
    vec3 habitat_u_eye;
    vec3 habitat_u_kelp_place;
};
#define uKelpCurrent habitat_u_kelp_current
#define uKelpAlong habitat_u_kelp_along
#define uKelpDensity habitat_u_kelp_density
#define uKelpLeaf habitat_u_kelp_leaf
#define uEye habitat_u_eye
#define uKelpPlace habitat_u_kelp_place
""" + SCENE3D_HASH_GLSL + SHADE_GRID_GLSL + _GRID_GLSL + _GIVES_GLSL
SHADE_COUNT_COMPUTE = (_SHADE_HEAD % "layout(local_size_x = 32) in;") + _STEM_GLSL + _SEEN_GLSL + _LEAF_GLSL + f"""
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
void main() {
    int plant = int(gl_GlobalInvocationID.x);
    if (plant >= STEMS + TUFTS) return;
    KelpPlant k = kelpSeen(plant);
    if (k.height <= 0.0) return;
    bool tuft = plant >= STEMS;
    const int along = 18, places = 6;
    if (!tuft) for (int i = 0; i < along; ++i) {
        float s = (float(i) + 0.5) / float(along);
        shadeLay(kelpStem(k, s), k.height / float(along) * 1.4 * k.radius * mix(1.0, 0.34, s));
    }
    int leaves = tuft ? TUFT_LEAVES : STEM_LEAVES;
    for (int leaf = 0; leaf < leaves; ++leaf) {
        vec4 r;
        KelpLeaf l = kelpLeaf(k, plant, leaf, tuft, r);
        if (l.length_ <= 0.0) continue;
        for (int i = 0; i < places; ++i) {
            float t = (float(i) + 0.5) / float(places);
            // Twice its half width, as wide as a lance is there, turned to the light on average two thirds.
            float wide = 8.0 * l.width * pow(t, 0.72) * pow(1.0 - t, 1.35);
            shadeLay(leafPoint(l, t, 0.0), l.length_ / float(places) * wide * 0.66);
        }
    }
}
"""
SHADE_SWEEP_COMPUTE = (_SHADE_HEAD % "layout(local_size_x = 8, local_size_y = 8) in;") + f"""
layout(std430, binding = {SHADE_COUNT_BINDING}) buffer EbKelpShadeCount {{ uint kelpCount[]; }};
layout(std430, binding = {GROUND_BINDING}) readonly buffer EbKelpGround {{ vec4 kelpGround[]; }};
layout(r16f, binding = {SHADE_IMAGE_BINDING}) uniform writeonly image3D uKelpShadeOut;
""" + """
// The drawn ground's height at any place: the node grid's own widening undone (its one root, by three steps).
float groundHere(vec2 p) {
    vec2 a = (p - GROUND_MIDDLE) / GROUND_REACH, w = min(abs(a), vec2(1.0)), u = min(w / 0.36, pow(w / 0.64 + 1e-6, vec2(1.0 / 3.0)));
    for (int i = 0; i < 3; ++i) u -= (u * (0.36 + 0.64 * u * u) - w) / (0.36 + 1.92 * u * u);
    vec2 q = clamp((sign(a) * u * 0.5 + 0.5) * vec2(GROUND_NODES - 1), vec2(0.0), vec2(GROUND_NODES) - 1.001), f = fract(q);
    ivec2 n = ivec2(q);
    int at = n.y * GROUND_NODES.x + n.x;
    float h = mix(mix(kelpGround[at].x, kelpGround[at + 1].x, f.x),
                  mix(kelpGround[at + GROUND_NODES.x].x, kelpGround[at + GROUND_NODES.x + 1].x, f.x), f.y);
    float cap = kelpCap(p);
    return kelpStands(cap, h, kelpKept(cap, h));
}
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
uniform float uSurfaceTravel;
uniform vec2 uFrameSize;
uniform vec2 u_target_px;
uniform vec2 uShaftContentPx;
uniform sampler2D uShafts;
uniform vec3 uKelpLight;         // the bright window in the surface over the valley (world)
uniform vec3 uKelpPlace;         // where its rays meet, above it
uniform sampler3D uKelpShade;    // how much of the light arrives (``SHADE_GRID_GLSL``)
layout(location=0) out vec4 FragColor;
layout(location=1) out vec4 Emission;
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + SHADE_GRID_GLSL + """
float habitatArrives = 1.0;     // the share of the light nothing stands in, at the surface being lit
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
    float patches = skyFbm2(crossing * 0.55 + vec2(uSurfaceTravel * 0.05, -uSurfaceTravel * 0.03), 3, 619u);
    float fine = skyNoise2(p.xz * 1.9 + p.y * vec2(0.7, 0.4) + vec2(-uSurfaceTravel * 0.11, uSurfaceTravel * 0.08), 631u);
    float aside = dot(way.xz, way.xz) / 700.0;
    // A little toward the light, out of the cell the surface itself stands in.
    habitatArrives = textureLod(uKelpShade, shadeAt(p + toward * 0.45, uKelpPlace), 0.0).r;
    return habitatArrives * uLightStrength * exp(-max(way.y, 0.0) * 0.062) / (1.0 + aside)
         * mix(0.80, 0.14 + 2.3 * smoothstep(0.46, 0.72, patches * 0.75 + fine * 0.25), gather);
}
// ``cover``: how much of the pixel the surface fills (two samples a pixel).
void habitatWrite(vec3 colour, vec3 p, float cover) {
    vec3 sight = p - uEye;
    float far = length(sight);
    vec3 ray = sight / max(far, 1e-4);
    // The water the backdrop draws along this ray, as far as the surface in the way lets it gather. The mist builds with
    // distance: what is near stands dark and clear, what is far goes into the lit water. It takes all colours nearly
    // alike, so a far leaf turns to a silhouette, never to pure green.
    vec3 behind = basinMedium(ray, habitatShafts());
    vec3 gathered = mix(basinMedium(ray, 0.0), behind, 1.0 - exp(-far * far * 0.0045));
    vec3 absorb = mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65);
    vec3 seen = waterMedium(colour, far * far * 0.075, absorb, gathered);
    // Something dark stands behind as often as water does: an edge only ever fades to the darker of the two.
    gl_SampleMask[0] = cover > 0.75 ? 3 : cover > 0.25 ? 1 : 0;
    FragColor = vec4(mix(min(behind, seen), seen, smoothstep(0.0, 1.0, cover)), 1.0);
    Emission = vec4(0.0, 0.0, 0.0, 0.0);
}
"""
_FRAGMENT_HEAD = "#version 460 core\n" + SCENE3D_WATER_GLSL + _LIGHT_GLSL

ROCK_FRAGMENT = _FRAGMENT_HEAD + """
in vec3 vWorld;
in vec3 vNormal;
in float vHollow;
uniform float uRockWet;
// Lattice noise in space and the way it rises: (slope, value).
vec4 rockNoise(vec3 p, uint seed) {
    vec3 cell = floor(p), f = p - cell, u = f * f * (3.0 - 2.0 * f), du = 6.0 * f * (1.0 - f);
    ivec3 c = ivec3(cell);
    float v000 = skyLattice3(c, seed), v100 = skyLattice3(c + ivec3(1, 0, 0), seed);
    float v010 = skyLattice3(c + ivec3(0, 1, 0), seed), v110 = skyLattice3(c + ivec3(1, 1, 0), seed);
    float v001 = skyLattice3(c + ivec3(0, 0, 1), seed), v101 = skyLattice3(c + ivec3(1, 0, 1), seed);
    float v011 = skyLattice3(c + ivec3(0, 1, 1), seed), v111 = skyLattice3(c + ivec3(1, 1, 1), seed);
    float x00 = mix(v000, v100, u.x), x10 = mix(v010, v110, u.x), x01 = mix(v001, v101, u.x), x11 = mix(v011, v111, u.x);
    float y0 = mix(x00, x10, u.y), y1 = mix(x01, x11, u.y);
    vec3 rise = vec3(mix(mix(v100 - v000, v110 - v010, u.y), mix(v101 - v001, v111 - v011, u.y), u.z),
                     mix(x10 - x00, x11 - x01, u.z), y1 - y0);
    return vec4(rise * du, mix(y0, y1, u.z));
}
// The stone's grain: cracked ridges at up to six scales, each gone before it nears a pixel. (slope, height)
vec4 rockGrain(vec3 p, float footprint) {
    vec4 sum = vec4(0.0);
    float a = 0.42, f = 1.9;
    for (int i = 0; i < 6 && footprint * f < 0.9; ++i) {
        vec4 n = rockNoise(p * f + 3.7 * float(i), 641u + uint(i));
        float way = 2.0 * n.w - 1.0, keep = a * (1.0 - smoothstep(0.3, 0.9, footprint * f));
        sum += keep * vec4(-2.0 * sign(way) * n.xyz * smoothstep(0.0, 0.12, abs(way)), (1.0 - abs(way)));
        a *= 0.78; f *= 2.07;
    }
    return sum;
}
void main() {
    float footprint = length(fwidth(vWorld));
    vec4 grain = rockGrain(vWorld, footprint);
    vec3 n = normalize(vNormal);
    vec3 lie = n;                                            // the stone's own shape, before its grain
    float h = 0.42 * grain.w;
    vec3 across = grain.xyz - n * dot(grain.xyz, n), skin = normalize(n - 0.50 * across);   // the wet skin is rougher
    n = normalize(n - 0.55 * across);
    vec3 toward, eye = normalize(uEye - vWorld);
    float light = habitatLight(vWorld, 0.45, toward);
    float face = max(dot(n, toward), 0.0);
    float growth = skyFbm2(vWorld.xz * 0.9 + vWorld.y * 0.3, 3, 653u);
    vec3 stone = mix(vec3(0.020, 0.024, 0.026), vec3(0.027, 0.033, 0.022), smoothstep(0.45, 0.7, growth));
    stone *= 0.55 + 0.9 * h * 2.0;
    float lies = min(vHollow, 1.0), crest = smoothstep(1.06, 1.34, vHollow);
    vec3 colour = stone * (uLightColour * light * face * 3.0 + basinMedium(n, 0.0) * (3.0 + 5.0 * n.y) * (0.4 + 2.2 * h)) * lies * lies;
    // Where the stone turns over toward the light.
    vec3 halfway = normalize(toward + eye);
    float on = max(dot(lie, halfway), 0.0), lip = smoothstep(0.50, 0.97, on) * (0.08 + 0.92 * crest);
    // Weed on the tops: short dark strands, green-gold where the light finds them.
    float strand = abs(2.0 * rockNoise(vWorld * vec3(8.0, 2.0, 8.0) + 1.2 * rockNoise(vWorld * 2.1, 691u).xyz, 683u).w - 1.0);
    float hair = max(0.09, 20.0 * footprint);
    float weed = (1.0 - smoothstep(0.0, hair, strand)) * 0.09 / hair * smoothstep(0.46, 0.64, growth)
               * smoothstep(0.15, 0.6, lie.y) * (1.0 - smoothstep(0.02, 0.05, footprint));
    colour += weed * vec3(0.155, 0.135, 0.020) * uLightColour * light * (0.25 + face) * (0.6 + 4.0 * lip) * lies;
    // Wet stone: the opening mirrored where the stone turns over, in fine broken lines that follow its own edges and
    // cracks, thick along the crests, single glints down the faces; the faces themselves stay near black.
    vec3 q3 = vWorld + 0.22 * (rockNoise(vWorld * 1.3, 743u).xyz) + 0.05 * rockNoise(vWorld * 5.0, 751u).xyz;
    float lines = 0.0, f3 = 1.6, a3 = 1.0;
    for (int i = 0; i < 5; ++i) {
        // A fold of the noise is a line; as wide as the stone's edge is, or as a pixel, whichever is more.
        float px = 2.6 * footprint * f3, thin = max(0.028, 0.9 * px);
        float off_ = abs(2.0 * rockNoise(q3 * f3 + 5.1 * float(i), 739u + uint(i)).w - 1.0);
        lines += a3 * (1.0 - smoothstep(0.0, thin, off_)) * 0.028 / thin * (1.0 - smoothstep(0.25, 0.60, px));
        f3 *= 1.75; a3 *= 0.92;
    }
    // Broken along their length: most of a line is faint, short stretches of it catch the light.
    float run_ = rockNoise(vWorld * 6.0, 757u).w, broken = smoothstep(0.50, 0.86, mix(run_, 0.66, smoothstep(0.04, 0.12, footprint)));
    float sheen = pow(max(dot(skin, halfway), 0.0), 14.0), gild = smoothstep(0.50, 0.66, growth);
    vec3 wetLight = mix(mix(uShaftColour, uLightColour, 0.6), vec3(1.0, 0.78, 0.34), 0.70 * gild);
    colour += wetLight * light * uRockWet * lies * (lip * lines * (0.14 + 2.6 * broken) * 3.4 + lines * (0.02 + 0.22 * broken)
                                                   + lip * sheen * (0.012 + 0.07 * h));
    // The net of light the surface throws: where the folds of two drifting noises meet.
    vec2 q = vWorld.xz * 1.15 + 0.35 * grain.w, drift = uSurfaceTravel * vec2(0.16, 0.11);
    float folds = abs(2.0 * skyNoise2(q + drift, 661u) - 1.0) + abs(2.0 * skyNoise2(q * 1.31 + 9.0 - drift.yx, 673u) - 1.0);
    float net = max(1.0 - 1.15 * folds, 0.0);
    colour += stone * uLightColour * light * net * net * 7.0 * max(n.y, 0.0) * vHollow;
    habitatWrite(colour, vWorld, 1.0);
}
"""

STEM_FRAGMENT = _FRAGMENT_HEAD + """
in vec3 vWorld;
in vec3 vAcross;
in vec3 vToward;
in vec4 vStem;
uniform vec3 uKelpColour;
void main() {
    // Its outline is never a tube's: small nubs where leaves were, each side its own.
    float way = vStem.w * 5.5 + 40.0 * vStem.z, nub = skyNoise2(vec2(way, vStem.x < 0.0 ? 3.0 : 8.0), 773u);
    float limit = 1.0 - 0.22 * (1.0 - smoothstep(0.30, 0.75, nub)), x = vStem.x / limit, span = max(fwidth(x), 1e-4);
    float cover = clamp((1.0 - abs(x)) / span + 0.5, 0.0, 1.0);
    if (cover <= 0.25) discard;
    x = clamp(x, -1.0, 1.0);
    vec3 n = normalize(vAcross * x + vToward * sqrt(1.0 - x * x)), toward, eye = normalize(uEye - vWorld);
    float light = habitatLight(vWorld, 1.0, toward);
    // Nearly black: what shows it is its lit edge, a wet glint on the nubs, and a little of the water round it.
    float knot = pow(0.5 + 0.5 * cos(6.2831853 * (vStem.y * 9.0 + vStem.z)), 10.0), skinny = skyNoise2(vec2(way * 1.7, x * 2.2 + 9.0 * vStem.z), 787u);
    vec3 skin = mix(uKelpColour * vec3(0.20, 0.27, 0.22), uKelpColour * vec3(0.42, 0.52, 0.34), vStem.y) * (0.45 + 1.1 * skinny);
    float edge = pow(1.0 - max(dot(n, eye), 0.0), 2.2) * smoothstep(-0.35, 0.75, dot(n, toward));
    vec3 colour = skin * (uLightColour * light * (0.55 * max(dot(n, toward), 0.0) + 0.06) + basinMedium(n, 0.0) * 0.8)
                + uKelpColour * vec3(0.95, 1.05, 0.55) * uLightColour * light * edge * (0.18 + 0.9 * skinny * skinny + 0.5 * knot);
    float wet = pow(max(dot(normalize(n + 0.5 * (skinny - 0.5) * vAcross), normalize(toward + eye)), 0.0), 60.0);
    colour += uLightColour * light * wet * (0.10 + 0.9 * skinny * skinny * skinny + 0.5 * knot);
    habitatWrite(colour, vWorld, cover);
}
"""

LEAF_FRAGMENT = _FRAGMENT_HEAD + """
in vec3 vWorld;
in vec3 vNormal;
in vec3 vAlong;
in vec4 vLeaf;
uniform vec3 uKelpColour;
uniform float uKelpGlow;         // Leaf Glow: the light that comes through a leaf
uniform float uKelpLeafGrain;    // the veins' relief
void main() {
    vec3 eye = normalize(uEye - vWorld), n = normalize(vNormal), along = normalize(vAlong);
    if (dot(n, eye) < 0.0) n = -n;
    float t = vLeaf.x, v = vLeaf.y, side = v < 0.0 ? 0.0 : 1.0, edge = abs(v), seed = vLeaf.z;
    // The margin: uneven scallops leaning toward the tip.
    float notch = t * 13.0 + 3.0 * seed + 1.7 * side + 1.6 * skyNoise2(vec2(t * 5.0, side * 5.0 + seed * 30.0), 727u);
    float tooth = fract(notch), deep_ = 0.04 + 0.11 * skyNoise2(vec2(floor(notch) * 3.7, side * 3.0 + seed * 17.0), 739u);
    float limit = 0.985 - deep_ * (1.0 - sqrt(max(sin(3.1415927 * pow(tooth, 0.75)), 0.0)));
    float span = max(fwidth(edge), 1e-4), cover = clamp((limit - edge) / span + 0.5, 0.0, 1.0);
    if (cover <= 0.25) discard;
    edge = min(edge / limit, 1.0);
    // The blade between its veins swells and sinks in soft, uneven folds that sweep forward from the midrib to the
    // margin, deeper toward it; finer creases run with them.
    float warp = skyNoise2(vec2(t * 3.5, edge * 1.4 + side * 7.0 + seed * 40.0), 701u);
    float way = t * 8.5 - edge * 1.15 + 1.5 * warp + seed * 9.0 + 0.4 * side;
    float fade = 1.0 - smoothstep(0.15, 0.55, fwidth(way)), turn = 6.2831853 * way;
    float fold = (0.5 + 0.5 * sin(turn)) * fade + 0.5 * (1.0 - fade), slope = cos(turn) * fade * (0.35 + 0.65 * edge);
    float crease = skyNoise2(vec2(way * 5.0, edge * 2.2 + side * 11.0 + seed * 60.0), 709u);
    float patch_ = skyNoise2(vec2(way * 0.75 + 3.0, edge * 2.1 + side * 9.0 + seed * 50.0), 733u);
    float spots = skyNoise2(vec2(way * 2.1, edge * 4.5 + side * 13.0 + seed * 70.0), 743u);
    vec3 outward = normalize(cross(n, along)) * (side * 2.0 - 1.0);
    vec3 bumped = normalize(n + (along * (slope * 0.55 + (crease - 0.5) * 0.5) - outward * 0.20 * smoothstep(0.0, 0.25, edge)) * uKelpLeafGrain);
    vec3 toward;
    float light = habitatLight(vWorld, 0.85, toward) * vLeaf.w;
    float facing = dot(bumped, toward), lit = max(facing, 0.0);
    float rib = 1.0 - smoothstep(0.012, 0.045 + span, edge);
    // Thin in places: there the light comes through green-gold, more toward the tip; the rest is deep and dark.
    float clear_ = smoothstep(0.50, 0.80, 0.50 * patch_ + 0.28 * spots + 0.22 * fold + 0.30 * (t - 0.40));
    vec3 deep = uKelpColour * vec3(0.10, 0.20, 0.13), gold = uKelpColour * vec3(1.15, 1.12, 0.42);
    float forward = 0.60 + 0.9 * pow(max(dot(-eye, toward), 0.0), 3.0), through = 0.30 + 0.70 * abs(facing);
    vec3 blade = mix(deep, gold, clear_ * (0.35 + 0.65 * fold)) * (1.0 - 0.65 * rib) * (0.60 + 0.80 * crease);
    vec3 colour = uLightColour * light * blade * (through * forward * 1.45 * uKelpGlow + 0.40 * lit)
                + deep * basinMedium(bumped, 0.0) * (3.2 + 1.6 * bumped.y);
    // The lit margin: a hair-thin pale line, broken into glints, and a wet sheen along the folds.
    float hem = smoothstep(1.0 - 2.2 * span, 1.0 - 1.0 * span, edge) * smoothstep(0.30, 0.02, span);
    float bright = spots * spots * patch_, shine = pow(max(dot(bumped, normalize(toward + eye)), 0.0), 32.0) * (0.20 + 2.4 * spots * spots * spots);
    colour += uLightColour * light * (hem * (0.03 + 1.7 * bright) * vec3(0.90, 1.0, 0.52) + 0.40 * shine * vec3(0.92, 1.0, 0.78));
    habitatWrite(colour, vWorld, cover);
}
"""

_FAMILY, HABITAT_BLOCK = portable_family(
    {"rock_vertex": ROCK_VERTEX, "stem_vertex": STEM_VERTEX, "leaf_vertex": LEAF_VERTEX,
     "rock": ROCK_FRAGMENT, "stem": STEM_FRAGMENT, "leaf": LEAF_FRAGMENT},
    (("rock_vertex", ("rock",)), ("stem_vertex", ("stem",)), ("leaf_vertex", ("leaf",))),
    block="EbHabitat", samplers=EB_SAMPLERS)
#: Each draw's (vertex, fragment) text over the family's one block.
HABITAT_DRAWS = {name: (_FAMILY[f"{name}_vertex"], _FAMILY[name]) for name in ("rock", "stem", "leaf")}
HABITAT_COMPUTE = {"ground": GROUND_COMPUTE, "plants": PLANTS_COMPUTE, "shade_count": SHADE_COUNT_COMPUTE,
                   "shade_sweep": SHADE_SWEEP_COMPUTE}

__all__ = ["GROUND", "GROUND_NODES", "HABITAT_BLOCK", "HABITAT_COMPUTE", "HABITAT_DRAWS", "LAYOUT_MEMBERS", "PLACE_RISE", "PLACE_WIDTH", "PLANTS", "SHADE", "SHADE_COUNT",
           "SHADE_GRID_GLSL", "SHADE_SIZE",
           "STEMS", "STEM_LEAVES", "TUFTS", "TUFT_LEAVES", "buffer_bytes", "ground_rows", "ground_vertices",
           "leaf_vertices", "shade_groups", "stem_vertices"]
