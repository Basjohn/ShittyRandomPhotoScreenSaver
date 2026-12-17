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
from rendering.gl_programs.portable import portable_family
from rendering.gl_programs.scene3d import SCENE3D_HASH_GLSL
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL

#: The ground's grid: nodes across (x) and along (z), its half reach and its middle (world units).
GROUND_NODES = (384, 320)
GROUND_REACH = (34.0, 42.0)
GROUND_MIDDLE = (0.0, 6.0)
#: The most plants of each kind, the leaves each carries, and how many plants make a stand.
STEMS, TUFTS = 180, 420
STEM_LEAVES, TUFT_LEAVES = 11, 7
STAND, TUFT_STAND = 5, 4
#: The strips: rings along a stalk, rows along a leaf.
STEM_RINGS, LEAF_ROWS, LEAF_COLUMNS = 30, 28, 4
#: A plant's record (vec4s).
PLANT_ROWS = 3
#: The storage the two entries write and the draws read (block bindings: the beads' drift and wakes, unused here).
GROUND, PLANTS = "kelp_ground", "kelp_plants"
GROUND_BINDING, PLANTS_BINDING = 6, 7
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
    return {GROUND: 16 * GROUND_NODES[0] * GROUND_NODES[1], PLANTS: 16 * PLANT_ROWS * (STEMS + TUFTS)}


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
    float across = w.x - 1.1 * sin(p.y * 0.16 + 1.3), out_ = max(abs(across) - 2.6, 0.0);
    float climb = kelp_slope * (0.50 * out_ + 0.050 * out_ * out_);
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
        vec2 p = tuft ? vec2((u.x * 2.0 - 1.0) * 14.0, 15.0 - 30.0 * u.y)
               : young ? vec2(side * (0.8 + 5.5 * u.x), 5.0 - 20.0 * u.y)
                       : vec2(side * (kelpOpen(vec2(0.0, 13.0 - 30.0 * u.y)) + 11.0 * pow(u.x, 1.5)), 13.0 - 30.0 * u.y);
        float turn = 6.2831853 * kelpRandom(own, 44u), reach = (tuft ? 0.75 : 2.1) * sqrt(kelpRandom(own, 45u));
        p += reach * vec2(cos(turn), sin(turn));
        float h = kelpHeight(p);
        vec2 slope = vec2(kelpHeight(p + vec2(0.15, 0.0)) - h, kelpHeight(p + vec2(0.0, 0.15)) - h) / 0.15;
        bool open = abs(p.x) < (tuft || young ? 0.0 : kelpOpen(p) - 0.6);
        bool eye = length(p - vec2(0.0, 15.0)) < (tuft ? 2.2 : 3.4);     // never in the home camera's face
        if (open || eye || length(slope) > (tuft ? 1.5 : 1.9) || h > 4.0) continue;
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
        rows[2] = vec4(tuft ? 1.0 : 0.0, tuft ? 0.0 : young ? 0.026 : mix(0.034, 0.062, kelpRandom(own, 53u)),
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
    return 1.15 * abs(2.0 * skyNoise2(p * 0.42, 701u) - 1.0) + 0.40 * abs(2.0 * skyNoise2(p * 1.05 + 3.7, 709u) - 1.0)
         + 0.14 * abs(2.0 * skyNoise2(p * 2.7 + 8.1, 719u) - 1.0);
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
    return uEye.y - 3.3 - 0.4 * t + aside * (0.40 + 0.018 * aside) + stones * min(0.4 + 0.4 * aside, 1.25);
}
const float KELP_CAP_SOFT = 0.8;
float kelpKept(float cap, float h) { return clamp(0.5 + 0.5 * (cap - h) / KELP_CAP_SOFT, 0.0, 1.0); }  // 1: as it lies
float kelpStands(float cap, float h, float kept) { return mix(cap, h, kept) - KELP_CAP_SOFT * kept * (1.0 - kept); }
"""

# The plants' rest pose and its bend, for the stalk and the leaves alike.
_STEM_GLSL = f"""
layout(std430, binding = {PLANTS_BINDING}) readonly buffer EbKelpPlants {{ vec4 kelpPlants[]; }};
const int PLANT_ROWS = {PLANT_ROWS};
""" + """
uniform vec4 uKelpCurrent;   // the sway's phase, how far the current leans the kelp, the sway's width, the flutter
uniform vec2 uKelpAlong;     // the current's way across the world (unit, x and z)
uniform float uKelpDensity;  // Kelp Density: the stands grow one after another, so moving it never pops one in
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
    vHollow = mix(0.75 + 0.42 * smoothstep(0.55, 1.15, kelpStonesHere(p)), g.w, kept);
    gl_Position = kelpClip(vWorld);
}
"""

STEM_VERTEX = "#version 460 core\n" + _VIEW_GLSL + _GRID_GLSL + _STEM_GLSL + f"""
const int STEM_RINGS = {STEM_RINGS};
""" + _PLACE_GLSL + _GIVES_GLSL + _SEEN_GLSL + """
out vec3 vWorld;
out vec3 vAcross;
out vec3 vToward;
out vec3 vStem;      // across (-1..1), along (0..1), seed
void main() {
    KelpPlant k = kelpSeen(gl_InstanceID);
    float s = float(gl_VertexID >> 1) / float(STEM_RINGS), side = float(gl_VertexID & 1) * 2.0 - 1.0;
    vec3 p = kelpStem(k, s);
    vec3 along = normalize(kelpStem(k, s + 0.012) - kelpStem(k, max(s - 0.012, 0.0)) + vec3(0.0, 1e-5, 0.0));
    vec3 sight = normalize(p - uEye);
    vec3 across = normalize(cross(along, sight) + vec3(1e-5, 0.0, 0.0));
    // Swollen a little where each leaf leaves it, thinner toward the tip, held to the rock by a spread foot.
    float radius = k.radius * mix(1.0, 0.34, s) * (1.0 + 1.6 * exp(-s * k.height * 3.2))
                 * (1.0 + 0.16 * pow(0.5 + 0.5 * cos(6.2831853 * s * float(STEM_LEAVES)), 6.0));
    vWorld = p + across * side * radius;
    vAcross = across;
    vToward = normalize(cross(across, along));
    if (dot(vToward, sight) > 0.0) vToward = -vToward;
    vStem = vec3(side, s, k.seed);
    gl_Position = k.height > 0.0 ? kelpClip(vWorld) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""

LEAF_VERTEX = "#version 460 core\n" + SCENE3D_HASH_GLSL + _VIEW_GLSL + _GRID_GLSL + _STEM_GLSL + f"""
const int LEAF_ROWS = {LEAF_ROWS};
const int LEAF_COLUMNS = {LEAF_COLUMNS};
""" + """
uniform int uKelpStems;      // the stalked plants drawn; a tuft's leaves follow theirs
uniform float uKelpLeaf;     // Leaf Size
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
    uint key = uint(plant) * 64u + uint(leaf);
    vec4 r = vec4(sceneRandom(key, 3u, 71u), sceneRandom(key, 5u, 73u), sceneRandom(key, 7u, 79u),
                  sceneRandom(key, 11u, 83u));
    // Where on the strip: the columns side by side, joined by repeated points.
    int column = gl_VertexID / (2 * (LEAF_ROWS + 1) + 2), within = gl_VertexID % (2 * (LEAF_ROWS + 1) + 2);
    if (within >= 2 * (LEAF_ROWS + 1)) {                        // the join: this column's last point, the next's first
        if (within == 2 * (LEAF_ROWS + 1)) within -= 1; else { ++column; within = 0; }
    }
    float t = float(within >> 1) / float(LEAF_ROWS), v = float(column + (within & 1)) / float(LEAF_COLUMNS) * 2.0 - 1.0;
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
    l.width = (tuft ? (k.seed < 0.5 ? 0.011 : 0.042) : 0.047) * l.length_ * mix(0.75, 1.25, r.w);
    l.rise = (tuft ? mix(1.15, 1.5, r.y) : mix(0.75, 1.30, r.x)) - 0.25 * uKelpCurrent.y;
    l.curl = tuft ? mix(0.7, 2.6, r.z) : mix(1.7, 3.1, r.y);
    l.roll = (r.w - 0.5) * 1.3;
    l.seed = r.z;
    vec3 p = leafPoint(l, t, v);
    vec3 dt = leafPoint(l, min(t + 0.02, 1.0), v) - leafPoint(l, max(t - 0.02, 0.0), v);
    vec3 dv = leafPoint(l, clamp(t, 0.03, 0.97), v + 0.05) - leafPoint(l, clamp(t, 0.03, 0.97), v - 0.05);
    vWorld = p;
    vAlong = normalize(dt + vec3(0.0, 1e-6, 0.0));
    vNormal = normalize(cross(dt, dv) + vec3(0.0, 1e-7, 0.0));
    vLeaf = vec4(t, v, l.seed, tuft && k.seed < 0.5 ? 2.2 : mix(0.45, 2.2, r.x * r.x));
    gl_Position = k.height > 0.0 ? kelpClip(p) : vec4(2.0, 2.0, 2.0, 1.0);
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
layout(location=0) out vec4 FragColor;
layout(location=1) out vec4 Emission;
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + """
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
    return uLightStrength * exp(-max(way.y, 0.0) * 0.062) / (1.0 + aside)
         * mix(0.80, 0.14 + 2.3 * smoothstep(0.46, 0.72, patches * 0.75 + fine * 0.25), gather);
}
void habitatWrite(vec3 colour, vec3 p) {
    vec3 sight = p - uEye;
    float far = length(sight);
    vec3 ray = sight / max(far, 1e-4);
    // The water the backdrop draws along this ray, as far as the surface in the way lets it gather. The mist builds with
    // distance: what is near stands dark and clear, what is far goes into the lit water.
    vec3 behind = basinMedium(ray, habitatShafts() * (1.0 - exp(-far * far * 0.0045)));
    FragColor = vec4(waterMedium(colour, far * far * 0.085, uAbsorb, behind), 1.0);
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
// Single bright grains, one to a cell at most, each its own brightness.
float rockSpark(vec3 p, float f) {
    vec3 q = p * f + 11.0, cell = floor(q);
    ivec3 c = ivec3(cell);
    float pick = skyLattice3(c, 739u);
    if (pick < 0.55) return 0.0;
    vec3 at = 0.30 + 0.40 * vec3(skyLattice3(c, 743u), skyLattice3(c, 751u), skyLattice3(c, 757u));
    float bright = (pick - 0.55) / 0.45;
    return smoothstep(0.30, 0.08, length(q - cell - at)) * (0.25 + 1.6 * bright * bright * bright);
}
void main() {
    float footprint = length(fwidth(vWorld));
    vec4 grain = rockGrain(vWorld, footprint);
    vec3 n = normalize(vNormal);
    vec3 lie = n;                                            // the stone's own shape, before its grain
    float h = 0.42 * grain.w;
    vec3 across = grain.xyz - n * dot(grain.xyz, n), skin = normalize(n - 0.50 * across);   // the wet skin is rougher
    n = normalize(n - 0.38 * across);
    vec3 toward, eye = normalize(uEye - vWorld);
    float light = habitatLight(vWorld, 0.45, toward);
    float face = max(dot(n, toward), 0.0);
    float growth = skyFbm2(vWorld.xz * 0.9 + vWorld.y * 0.3, 3, 653u);
    vec3 stone = mix(vec3(0.020, 0.024, 0.026), vec3(0.027, 0.033, 0.022), smoothstep(0.45, 0.7, growth));
    stone *= 0.55 + 0.9 * h * 2.0;
    float lies = min(vHollow, 1.0), crest = smoothstep(1.06, 1.34, vHollow);
    vec3 colour = stone * (uLightColour * light * face * 3.0 + basinMedium(n, 0.0) * (1.4 + 2.2 * n.y)) * lies * lies;
    // Weed on the tops: short dark strands, green-gold where the light finds them.
    float strand = abs(2.0 * rockNoise(vWorld * vec3(7.0, 2.4, 7.0) + 2.0 * across, 683u).w - 1.0);
    float weed = (1.0 - smoothstep(0.03, 0.20 + 2.0 * footprint, strand)) * smoothstep(0.42, 0.62, growth)
               * smoothstep(0.15, 0.6, lie.y) * (1.0 - smoothstep(0.05, 0.16, footprint));
    colour += weed * vec3(0.075, 0.070, 0.014) * uLightColour * light * (0.25 + face) * 2.6 * lies;
    // Wet stone: the opening mirrored along its lips. A faint cool sheen shows the stone's shape; in it stand fine
    // points of light where single grains face the opening, a few pixels across from wherever they are seen, dense on
    // the crests and gone on the faces, which stay near black.
    vec3 halfway = normalize(toward + eye);
    float on = max(dot(lie, halfway), 0.0), lip = smoothstep(0.74, 0.985, on) * smoothstep(0.05, 0.45, lie.y) * (0.16 + 0.84 * crest);
    float level = log2(0.20 / max(footprint, 1e-4)), whole = floor(level), part = level - whole;
    float points = mix(rockSpark(vWorld, exp2(whole)), rockSpark(vWorld, exp2(whole + 1.0)), part);
    float gild = smoothstep(0.50, 0.72, growth), rough = 0.35 + 0.65 * max(dot(skin, halfway), 0.0);
    vec3 wetLight = mix(mix(uShaftColour, uLightColour, 0.5), vec3(1.0, 0.80, 0.40), 0.60 * gild);
    colour += wetLight * light * uRockWet * lies * (points * (0.25 + lip) * lip * 5.5 + lip * rough * (0.05 + 0.75 * h * h));
    // The net of light the surface throws: where the folds of two drifting noises meet.
    vec2 q = vWorld.xz * 1.15 + 0.35 * grain.w, drift = uSurfaceTravel * vec2(0.16, 0.11);
    float folds = abs(2.0 * skyNoise2(q + drift, 661u) - 1.0) + abs(2.0 * skyNoise2(q * 1.31 + 9.0 - drift.yx, 673u) - 1.0);
    float net = max(1.0 - 1.15 * folds, 0.0);
    colour += stone * uLightColour * light * net * net * 7.0 * max(n.y, 0.0) * vHollow;
    habitatWrite(colour, vWorld);
}
"""

STEM_FRAGMENT = _FRAGMENT_HEAD + """
in vec3 vWorld;
in vec3 vAcross;
in vec3 vToward;
in vec3 vStem;
uniform vec3 uKelpColour;
void main() {
    float x = clamp(vStem.x, -1.0, 1.0);
    vec3 n = normalize(vAcross * x + vToward * sqrt(1.0 - x * x)), toward, eye = normalize(uEye - vWorld);
    float light = habitatLight(vWorld, 1.0, toward);
    // A ribbed stalk: long furrows, a knot where each leaf leaves it, its lit side green, its edge catching the light.
    float furrow = 0.70 + 0.30 * cos(x * 9.0 + 5.0 * vStem.z), knot = pow(0.5 + 0.5 * cos(6.2831853 * (vStem.y * 11.0 + vStem.z)), 10.0);
    vec3 skin = mix(uKelpColour * vec3(0.50, 0.58, 0.40), uKelpColour * vec3(0.85, 0.95, 0.60), vStem.y) * furrow * (1.0 + 0.8 * knot);
    float rim = pow(1.0 - max(dot(n, eye), 0.0), 2.5) * max(dot(-eye, toward) * 0.5 + 0.5, 0.0);
    vec3 colour = skin * (uLightColour * light * (0.95 * max(dot(n, toward), 0.0) + 0.9 * rim + 0.10)
                          + basinMedium(n, 0.0) * 0.9);
    colour += uLightColour * light * (0.14 + 0.5 * knot) * pow(max(dot(n, normalize(toward + eye)), 0.0), 40.0);
    habitatWrite(colour, vWorld);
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
// How much of the pixel the leaf covers, as the samples that hold it (one sample: covered by half or not at all).
int leafSamples(float cover) {
    const float order[8] = float[8](0.5, 0.25, 0.75, 0.125, 0.875, 0.375, 0.625, 0.0625);
    int mask = 0;
    for (int i = 0; i < 8; ++i) if (cover > order[i]) mask |= 1 << i;
    return mask;
}
void main() {
    vec3 eye = normalize(uEye - vWorld), n = normalize(vNormal), along = normalize(vAlong);
    if (dot(n, eye) < 0.0) n = -n;
    float t = vLeaf.x, v = vLeaf.y, side = v < 0.0 ? 0.0 : 1.0, edge = abs(v), seed = vLeaf.z;
    // The margin: small scallops leaning toward the tip, each its own size.
    float notch = t * 17.0 + 3.0 * seed + 1.7 * side + 0.8 * skyNoise2(vec2(t * 6.0, side * 5.0 + seed * 30.0), 727u);
    float tooth = fract(notch), limit = 0.985 - 0.085 * (1.0 - sqrt(max(sin(3.1415927 * pow(tooth, 0.75)), 0.0)));
    float span = max(fwidth(edge), 1e-4), cover = clamp((limit - edge) / span + 0.5, 0.0, 1.0);
    if (cover <= 0.0625) discard;
    gl_SampleMask[0] = leafSamples(cover);
    edge = min(edge / limit, 1.0);
    // Veins leave the midrib and sweep forward to the margin; the blade swells between them.
    float way = t * 15.0 - edge * 1.9 + 0.9 * skyNoise2(vec2(t * 4.0, edge * 1.6 + side * 7.0 + seed * 40.0), 701u) + seed * 9.0;
    float fade = 1.0 - smoothstep(0.15, 0.55, fwidth(way)), comb = abs(fract(way) * 2.0 - 1.0);
    float vein = smoothstep(0.80, 1.0, comb) * fade * smoothstep(1.0, 0.75, edge), slope = (fract(way) - 0.5) * 2.0 * fade;
    float fine = skyNoise2(vec2(way * 3.1, edge * 3.0 + side * 11.0 + seed * 60.0), 709u);
    float broad = skyNoise2(vec2(way * 0.42, edge * 1.2 + side * 9.0 + seed * 50.0), 733u);
    vec3 outward = normalize(cross(n, along)) * (side * 2.0 - 1.0);
    vec3 bumped = normalize(n + (along * slope * 0.42 - outward * 0.22 * smoothstep(0.0, 0.25, edge)) * uKelpLeafGrain);
    vec3 toward;
    float light = habitatLight(vWorld, 0.80, toward) * vLeaf.w;
    float facing = dot(bumped, toward), lit = max(facing, 0.0);
    float rib = 1.0 - smoothstep(0.018, 0.050 + span, edge);
    // Thin between the veins and toward the tip: there the light comes through green-gold; elsewhere deep green.
    float clear_ = smoothstep(0.44, 0.84, 0.64 * broad + 0.30 * fine + 0.40 * (t - 0.35) + 0.10 * (1.0 - comb));
    vec3 deep = uKelpColour * vec3(0.16, 0.42, 0.34), gold = uKelpColour * vec3(1.42, 1.22, 0.36);
    float forward = 0.60 + 0.9 * pow(max(dot(-eye, toward), 0.0), 3.0), through = 0.30 + 0.70 * abs(facing);
    vec3 blade = mix(deep, gold, clear_) * (1.0 - 0.32 * vein) * (1.0 - 0.80 * rib) * (0.72 + 0.56 * fine);
    vec3 colour = uLightColour * light * blade * (through * forward * 1.75 * uKelpGlow + 0.45 * lit)
                + deep * basinMedium(bumped, 0.0) * (2.6 + 1.2 * bumped.y);
    // The lit margin: a hair-thin pale line, and a wet sheen along the swells.
    float hem = smoothstep(0.90, 0.985, edge) * (1.0 - smoothstep(0.02, 0.10, span) * 0.7);
    float shine = pow(max(dot(bumped, normalize(toward + eye)), 0.0), 26.0) * (0.35 + 1.3 * fine * fine);
    colour += uLightColour * light * (hem * (0.06 + 0.9 * broad * broad * fine * 2.0) * vec3(0.90, 1.0, 0.55) + 0.34 * shine * vec3(0.90, 1.0, 0.80));
    habitatWrite(colour, vWorld);
}
"""

_FAMILY, HABITAT_BLOCK = portable_family(
    {"rock_vertex": ROCK_VERTEX, "stem_vertex": STEM_VERTEX, "leaf_vertex": LEAF_VERTEX,
     "rock": ROCK_FRAGMENT, "stem": STEM_FRAGMENT, "leaf": LEAF_FRAGMENT},
    (("rock_vertex", ("rock",)), ("stem_vertex", ("stem",)), ("leaf_vertex", ("leaf",))),
    block="EbHabitat", samplers=EB_SAMPLERS)
#: Each draw's (vertex, fragment) text over the family's one block.
HABITAT_DRAWS = {name: (_FAMILY[f"{name}_vertex"], _FAMILY[name]) for name in ("rock", "stem", "leaf")}
HABITAT_COMPUTE = {"ground": GROUND_COMPUTE, "plants": PLANTS_COMPUTE}

__all__ = ["GROUND", "GROUND_NODES", "HABITAT_BLOCK", "HABITAT_COMPUTE", "HABITAT_DRAWS", "LAYOUT_MEMBERS", "PLANTS",
           "STEMS", "STEM_LEAVES", "TUFTS", "TUFT_LEAVES", "buffer_bytes", "ground_rows", "ground_vertices",
           "leaf_vertices", "stem_vertices"]
