"""Shell frost (N6.8): rime that grows over Extruded Bubble's glass on the side turned from the light and draws back in quiet.

Pure text, the core's alone (no Python program draws it). Everything slow is worked out once, when the ice is switched on, a
part a frame (``FROST_WORK``), so that no frame comes late for it:

- **the growth** (``FROST_GROW``, five entries, coarse to fine): twigs in a buffer. Every twig springs from the nearest coarser
  one at a feather's angle and bends with a stream that runs outward from the frozen side; it freezes after the place it
  springs from, the farther along the later. Branches out of branches, so no part of the rime is a cut through a noise;
- **the map** (``FROST_COMPUTE``) of the cap those twigs cover, seen from the frozen side: *when* each place freezes as part
  of a twig, how high the rime stands there, when the closed mat behind the twigs reaches it (in the hollows long after the
  ridges, so the edge is fronds with water between them), how thick that is. How frozen a bubble is, is one number held against
  these times: more frost is the same twigs grown on. Its smaller copies lie in one image;
- **the gaps** (from the same entries): how far each place is from the ice that *stays* where a large ball's bowl opens. In glades most of
  the fine twigs are missing, whole ones with all that springs from them, so that an opening ends in the tips of twigs and never in a
  cut. Without it a bowl closes to a sheet, for every twig goes on widening behind the front;
- **the plates** that show faintly in the rime of the odd bubble: how far the nearest seam is, and which plate it is;
- **the light** (``FROST_PHOTONS``): what a rippled wall of ice throws on the glass across from it. Some 17 million rays are
  bent by the ripples and counted where they land, red, green and blue bent a little unlike: hair-thin threads, broad ones,
  knots where they fold, warm edges.

Every bubble lays the map on by a turn (and a mirror) of its own about the way it is turned from the light, which it keeps for
life, and holds it to a front of its own, so no two show the same rime; the half that faces the light stays clear at any level.
Where two shells have met the map is laid on once more, round the way to the other shell, so that branches grow out of the join
(``frostJoin``): what a join does only ever adds to what was frozen.

A program without frost runs the text it always ran: every piece here is put into a copy (``frosted_glass``), its members
at the end of the glass's own block in both stages.
"""
from __future__ import annotations

import math

from core.extruded_ice import FROST_STEPS
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL

#: The map's side in texels; how far from the frozen side's middle it reaches (radians), and that in its own plane (equal areas).
MAP_SIDE = 2048
CAP = 2.0
CAP_FLAT = 2.0 * math.sin(CAP / 2.0)
#: The map's smaller copies, one image: (left, top, side) of each, every one half the one before.
SMALL_COPIES = ((0, 0, 1024), (1024, 0, 512), (1024, 512, 256), (1024, 768, 128), (1152, 768, 64))
PLATES_SIDE = 768
LIGHT_SIDE = 1024
#: Rays a side of the square that falls on the ripples.
PHOTONS = 4096
#: The twigs' levels: cells a side of each level's square, the first cells' width in the map's plane.
LEVELS = (16, 32, 64, 128, 256)
LEVEL_STEP = 0.26
TWIG_BYTES = 32
#: Farther than this from the ice that stays in an open bowl (radians) is as far as any.
GAP_MOST = 0.02
FROST_BUFFERS = {"frost_twigs": TWIG_BYTES * sum(n * n for n in LEVELS), "frost_photons": 12 * LIGHT_SIDE * LIGHT_SIDE + 4}
FROST_IMAGES = {"frost_map": ((MAP_SIDE, MAP_SIDE), "rgba16f"), "frost_small": ((1536, 1024), "rgba16f"),
                "frost_plates": ((PLATES_SIDE, PLATES_SIDE), "rgba16f"), "frost_light": ((LIGHT_SIDE, LIGHT_SIDE), "rgba16f"),
                "frost_light_mid": ((LIGHT_SIDE // 4, LIGHT_SIDE // 4), "rgba16f"),
                "frost_gaps": ((MAP_SIDE, MAP_SIDE), "r16f"), "frost_gaps_small": ((1536, 1024), "r16f")}
#: The samplers of the glass's packs that read them, and their bindings (free of the glass's, the lanterns' and the core's).
FROST_SAMPLERS = {name: ("uF" + "".join(part.capitalize() for part in name.split("_"))[1:], 21 + i) for i, name in enumerate(FROST_IMAGES)}
#: The light repeats without a seam; the rest ends where it ends.
FROST_REPEATS = ("frost_light", "frost_light_mid")

#: What is made when: each entry's first step and how many parts it is made in, a part a step (the record's ``frost_step``).
FROST_WORK = {**{f"frost_grow_{level}": (1 if level < 4 else 2, 1) for level in range(len(LEVELS))}, "frost_map": (3, 32), "frost_copies": (35, 1),
              "frost_plates": (36, 2), "frost_photons": (38, 4), "frost_light": (42, 1), "frost_light_copy": (42, 1)}
if max(first + parts - 1 for first, parts in FROST_WORK.values()) != FROST_STEPS:
    raise ValueError("the ice's clock counts the steps of ``FROST_WORK``")


def _work(name: str) -> str:
    """The parts of an entry that are due (from, to): a step that was never drawn is made up for by the next, and storage made
    anew gets everything at once."""
    first, parts = FROST_WORK[name]
    side = {"frost_map": MAP_SIDE, "frost_plates": PLATES_SIDE, "frost_photons": PHOTONS}.get(name, parts)
    return f"""
const int BAND = {side // parts};         // rows a part
layout(std140, binding = 0) uniform FrostWork {{ uvec4 u_srpss_compute; }};
ivec2 dueParts() {{
    ivec2 steps = ivec2(u_srpss_compute.z != 0u ? 0 : int(u_srpss_compute.y), int(u_srpss_compute.x));
    return clamp(steps - {first - 1}, 0, {parts});
}}
"""


_PLACE_GLSL = f"""
const float CAP = {CAP}, CAP_FLAT = {CAP_FLAT:.6f};
""" + """
// The cap round +z laid flat, equal areas, and back.
vec2 capPlace(vec3 m) { return m.xy * sqrt(2.0 / max(1.0 + m.z, 1e-3)); }
vec3 capWay(vec2 p) {
    float far = min(dot(p, p), 3.99);
    return vec3(p * sqrt(1.0 - 0.25 * far), 1.0 - 0.5 * far);
}
// Half a sphere (z from 0 up) laid flat on a square, and back.
vec2 frostPlace(vec3 n) {
    vec2 p = n.xy / (abs(n.x) + abs(n.y) + abs(n.z));
    return vec2(p.x + p.y, p.x - p.y) * 0.5 + 0.5;
}
vec3 frostWay(vec2 uv) {
    vec2 q = uv * 2.0 - 1.0, p = 0.5 * vec2(q.x + q.y, q.x - q.y);
    return normalize(vec3(p, 1.0 - abs(p.x) - abs(p.y)));
}
// Two ways along the glass at n, turning nowhere abruptly where the map lies.
void frostAxes(vec3 n, out vec3 one, out vec3 two) {
    float a = 1.0 / (1.0 + n.z), b = -n.x * n.y * a;
    one = vec3(1.0 - n.x * n.x * a, b, -n.x);
    two = vec3(b, 1.0 - n.y * n.y * a, -n.y);
}
"""

_offsets = [sum(n * n for n in LEVELS[:i]) for i in range(len(LEVELS))]
_TWIG_GLSL = SCENE3D_SKY_GLSL + _PLACE_GLSL + f"""
const int LEVELS = {len(LEVELS)};
const int CELLS[LEVELS] = int[LEVELS]({', '.join(str(n) for n in LEVELS)});
const int FIRST[LEVELS] = int[LEVELS]({', '.join(str(n) for n in _offsets)});
const float NEVER = 90.0, GAP_MOST = {GAP_MOST}, FRAIL = {8.0 * math.pi:.7f}, ORIGIN = {-LEVEL_STEP * LEVELS[0] / 2.0};
float stepOf(int level) {{ return {LEVEL_STEP} / float(1 << level); }}
""" + """
float chance2(ivec2 c, int level, uint salt) { return skyLattice2(c + 512 * level, 4100u + salt); }
vec2 nodeAt(int level, ivec2 cell) {
    return ORIGIN + (vec2(cell) + 0.12 + 0.76 * vec2(chance2(cell, level, 1u), chance2(cell, level, 2u))) * stepOf(level);
}
// How far the frozen side's middle is, as the front sees it: uneven, yet always rising outward.
float frontAt(vec2 p) {
    vec3 n = capWay(p);
    return 2.0 * asin(min(0.5 * length(p), 1.0)) + 0.20 * (skyNoise3(n * 2.3 + 5.0, 401u) - 0.5) + 0.07 * (skyNoise3(n * 5.7 + 9.0, 403u) - 0.5);
}
// The way the rime runs at a place: outward, leaning round the ball now one way, now the other.
vec2 streamAt(vec2 p) {
    float lean = 4.6 * (skyNoise3(capWay(p) * 1.7 + 17.0, 405u) - 0.5) + 1.6 * (skyNoise3(capWay(p) * 5.0 + 23.0, 407u) - 0.5);
    vec2 out_ = p / max(length(p), 1e-3);
    lean = clamp(lean, -1.30, 1.30);
    return mat2(cos(lean), sin(lean), -sin(lean), cos(lean)) * out_;
}
vec2 wayOf(float a) { return vec2(cos(a), sin(a)); }
// Where a large ball's ice opens: glades of unlike size. A twig that is missing there carries FRAIL (four whole turns, so the way is the
// same) on the way it leaves by, one that stands among many outside them on the way it arrives by.
bool inGlade(vec2 p) {
    vec3 n = capWay(p);
    return 0.62 * skyNoise3(n * 9.0 + 51.0, 463u) + 0.38 * skyNoise3(n * 23.0 + 57.0, 465u) < 0.42;
}
// A twig's bend: from a to b, leaving and arriving the given ways.
vec2 bendAt(vec2 a, vec2 b, vec2 from, vec2 to, float t) {
    float t2 = t * t, t3 = t2 * t;
    return a * (2.0 * t3 - 3.0 * t2 + 1.0) + from * (t3 - 2.0 * t2 + t) + b * (3.0 * t2 - 2.0 * t3) + to * (t3 - t2);
}
vec2 bendWay(vec2 a, vec2 b, vec2 from, vec2 to, float t) {
    float t2 = t * t;
    vec2 w = (a - b) * (6.0 * t2 - 6.0 * t) + from * (3.0 * t2 - 4.0 * t + 1.0) + to * (3.0 * t2 - 2.0 * t);
    return w / max(length(w), 1e-5);
}
"""


def _grow(level: int) -> str:
    """One level's twigs. The coarsest are the stems, each from the neighbour the stream comes by; a finer one springs from
    whichever coarser twig lies best for it. A twig: (from, to), (the way it leaves, the way it arrives, when each freezes)."""
    head = ("#version 460 core\nlayout(local_size_x = 8, local_size_y = 8) in;\nlayout(std430, binding = 9) buffer FrostTwigs { vec4 twigs[]; };\n"
            f"const int LEVEL = {level};\n" + _work(f"frost_grow_{level}") + _TWIG_GLSL)
    return head + """
void main() {
    ivec2 cell = ivec2(gl_GlobalInvocationID.xy);
    int cells = CELLS[LEVEL], at = 2 * (FIRST[LEVEL] + cell.y * cells + cell.x);
    ivec2 due = dueParts();
    if (due.x >= due.y || any(greaterThanEqual(cell, ivec2(cells)))) return;
    float wide = stepOf(LEVEL), best = 1e9, starts = 0.0, ends = 0.0;
    vec2 b = nodeAt(LEVEL, cell), a = b, from = vec2(1.0, 0.0), to = from;
    twigs[at] = vec4(b, b);
    twigs[at + 1] = vec4(0.0, 0.0, NEVER, NEVER);
    if (length(b) > CAP_FLAT) return;
    vec2 stream = streamAt(b);
    bool frail = false, thick = false;
""" + ("""
    float front = frontAt(b);
    ends = front;
    for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        vec2 q = nodeAt(0, cell + ivec2(i, j)), v = b - q;
        float d = length(v), before = frontAt(q);
        if (d < 0.35 * wide || d > 2.3 * wide || before > front - 0.15 * d) continue;
        float cost = 0.30 * d / wide + 1.0 - dot(v / d, stream);
        if (cost < best) { best = cost; a = q; starts = before; }
    }
    if (best > 1e8) return;
    from = streamAt(a);
    to = stream;
""" if level == 0 else """
    if (chance2(cell, LEVEL, 3u) < 0.16 * skyNoise3(capWay(b) * 4.0 + 31.0, 409u)) return;
    float pick = chance2(cell, LEVEL, 4u);
    vec2 sprung = vec2(1.0, 0.0);
    bool other_ = false;
    for (int l = 0; l < LEVEL; ++l) {
        ivec2 home = ivec2(floor((b - ORIGIN) / stepOf(l)));
        for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
            ivec2 c = home + ivec2(i, j);
            if (any(lessThan(c, ivec2(0))) || any(greaterThanEqual(c, ivec2(CELLS[l])))) continue;
            int other = 2 * (FIRST[l] + c.y * CELLS[l] + c.x);
            vec4 ends_ = twigs[other], ways = twigs[other + 1];
            if (ways.w >= NEVER) continue;
            float len = distance(ends_.xy, ends_.zw);
            if (distance(b, 0.5 * (ends_.xy + ends_.zw)) > 0.65 * len + 2.3 * wide) continue;
            vec2 leaves = wayOf(ways.x) * len, arrives = wayOf(ways.y) * len;
            for (int k = 1; k <= 8; ++k) {
                float t = (float(k) - 0.35) / 8.0;
                vec2 p = bendAt(ends_.xy, ends_.zw, leaves, arrives, t), v = b - p, way = bendWay(ends_.xy, ends_.zw, leaves, arrives, t);
                float d = length(v), leans = dot(v / max(d, 1e-5), way);
                if (d < 0.22 * wide || d > 2.2 * wide || leans < 0.30) continue;
                // A feather's barbs stand off its stem at about fifty degrees.
                float cost = d / wide + 1.5 * abs(leans - mix(0.52, 0.80, pick));
                if (cost < best) { best = cost; a = p; sprung = way; starts = mix(ways.z, ways.w, t); other_ = ways.x > 0.5 * FRAIL; }
            }
        }
    }
    if (best > 1e8) return;
    vec2 v = b - a;
    float d = length(v), few = chance2(cell, LEVEL, 5u);
    // In a glade the finer ones are missing where the ice opens, but for a few barbs, and with a twig all that springs from it.
    bool glade = inGlade(b);
    thick = LEVEL >= 3 && !glade;
    frail = other_ || LEVEL >= 2 && glade && chance2(cell, LEVEL, 7u) < (LEVEL == 2 ? 0.25 : 0.68);
    // The farther along the later; a few run on ahead of the rest.
    ends = starts + d * (few > 0.86 ? 0.55 : mix(0.95, 1.7, few));
    v /= d;
    from = normalize(mix(sprung, v, 0.72));
    to = normalize(v + 0.50 * stream + 0.55 * (chance2(cell, LEVEL, 6u) - 0.5) * vec2(-v.y, v.x));
""") + """
    twigs[at] = vec4(a, b);
    twigs[at + 1] = vec4(atan(from.y, from.x) + (frail ? FRAIL : 0.0), atan(to.y, to.x) + (thick ? FRAIL : 0.0), starts, max(ends, starts + 0.01));
}
"""


#: The entries that grow the twigs, in order.
FROST_GROW = tuple(_grow(level) for level in range(len(LEVELS)))

FROST_COMPUTE = """#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(std430, binding = 9) readonly buffer FrostTwigs { vec4 twigs[]; };
layout(rgba16f, binding = 10) uniform writeonly image2D uFrostMapOut;
layout(r16f, binding = 11) uniform writeonly image2D uFrostGapsOut;
""" + _work("frost_map") + _TWIG_GLSL + """
// Half a twig's width where it springs (radians of the glass), how high it stands, how finely its bend is walked.
const float WIDE[LEVELS] = float[LEVELS](0.0095, 0.0075, 0.0052, 0.0032, 0.0022), HIGH[LEVELS] = float[LEVELS](0.86, 0.80, 0.70, 0.58, 0.48);
const int WALK[LEVELS] = int[LEVELS](7, 6, 5, 4, 3);
// How near a place is to a hair that lies at a cell's own spot: long, thin, bent, mostly along the stream; and which hair.
// (1 on it, 0 a hair's width off), (when it freezes after the front), in the nearest ones of a grid.
vec2 hairs(vec2 p, float along, float cell, float share, uint salt) {
    vec2 found = vec2(0.0, 1.0);
    ivec2 home = ivec2(floor(p / cell));
    for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        ivec2 c = home + ivec2(i, j);
        if (skyLattice2(c, salt) > share) continue;
        float a = skyLattice2(c, salt + 1u), b = skyLattice2(c, salt + 2u), e = skyLattice2(c, salt + 3u), f = skyLattice2(c, salt + 4u);
        float turn = along + 2.4 * (a - 0.5) * (0.35 + 1.3 * abs(a - 0.5)) * 1.6, len = cell * mix(0.75, 1.95, b * b);
        vec2 v = p - (vec2(c) + vec2(e, f)) * cell, way = wayOf(turn);
        float x = dot(v, way), y = dot(v, vec2(-way.y, way.x)) - (f - 0.5) * 1.5 * x * x / len - 0.10 * len * sin(x / len * 5.0 + 9.0 * e);
        float t = abs(x) / len;
        if (t >= 1.0) continue;
        float across = y / (0.0023 * (1.0 - 0.22 * t)), on = max(1.0 - across * across / 2.4, 0.0) * mix(0.35, 1.0, e * e);
        if (on > found.x) found = vec2(on, 0.10 * f);
    }
    return found;
}
// A six-armed star that grew on the rime: how high at a place (its middle at 0) and how far along its growth.
vec2 starAt(vec2 v, float big, float turn, ivec2 who) {
    float r = length(v);
    if (r >= big) return vec2(0.0, 9.0);
    float sixth = 1.0471976, a = atan(v.y, v.x) + turn, arm = floor(a / sixth + 0.5), leans = a - arm * sixth;
    float len = big * mix(0.45, 1.0, skyLattice2(who * 7 + ivec2(int(mod(arm, 6.0)), 3), 455u));
    vec2 q = vec2(r * cos(leans), abs(r * sin(leans)));
    float d = q.x < len ? q.y / mix(1.0, 0.45, q.x / len) : 9.0;
    for (int k = 0; k < 4; ++k) {
        float from = len * (0.20 + 0.19 * float(k)), barb = 0.40 * (len - from) * (0.7 + 0.3 * float(k & 1));
        vec2 off = q - vec2(from, 0.0), way = vec2(0.5, 0.8660254);
        float s = clamp(dot(off, way), 0.0, barb);
        d = min(d, length(off - s * way) * 1.70);
    }
    float across = d / 0.0023;
    return vec2(max(1.0 - across * across / 2.6, 0.0), r);
}
// Clumps and fibres that lie along the stream: a noise drawn out along it, ``long_`` a step.
float silk(vec2 p, vec2 way, float fine, float long_, uint salt) {
    float sum = 0.0, all_ = 0.0;
    for (int k = -7; k <= 7; ++k) {
        float weight = 1.0 - abs(float(k)) / 8.0;
        sum += weight * skyNoise2((p + way * float(k) * long_) * fine + 300.0, salt);
        all_ += weight;
    }
    return smoothstep(0.38, 0.64, sum / all_);
}
vec2 leaning(vec2 way, float a) { return mat2(cos(a), sin(a), -sin(a), cos(a)) * way; }
void place(ivec2 texel) {
    vec2 p = ((vec2(texel) + 0.5) / vec2(imageSize(uFrostMapOut)) * 2.0 - 1.0) * CAP_FLAT;
    float far = length(p);
    if (far > 1.02 * CAP_FLAT) { imageStore(uFrostMapOut, texel, vec4(9.0, 0.0, 9.0, 0.0)); imageStore(uFrostGapsOut, texel, vec4(GAP_MOST)); return; }
    // The plane draws the ball longer round it and shorter outward: distances are taken on the ball.
    float draws = sqrt(max(1.0 - 0.25 * far * far, 0.05));
    vec2 out_ = p / max(far, 1e-4), round_ = vec2(-out_.y, out_.x);
    vec3 n = capWay(p);
    // Nothing that grew is quite smooth.
    vec2 w = p + 0.0060 * (vec2(skyNoise3(n * 34.0, 411u), skyNoise3(n * 34.0, 413u)) - 0.5) + 0.0018 * (vec2(skyNoise3(n * 120.0, 415u), skyNoise3(n * 120.0, 417u)) - 0.5);
    float when = 9.0, bare = 1.0, gap = 1.0, clear_ = GAP_MOST;
    // A frond is thick here and thin there, and stands up only a piece at a time: no vein runs from the rim to the edge.
    float thick = mix(0.30, 1.75, smoothstep(0.26, 0.74, skyNoise3(n * 15.0, 435u))), piece = smoothstep(0.36, 0.60, 0.6 * skyNoise3(n * 7.5 + 40.0, 437u) + 0.4 * skyNoise3(n * 19.0 + 60.0, 439u)), grainy = mix(0.20, 0.86, smoothstep(0.34, 0.62, skyNoise3(n * 5.2 + 80.0, 453u)));
    for (int l = 0; l < LEVELS; ++l) {
        ivec2 home = ivec2(floor((w - ORIGIN) / stepOf(l)));
        for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
            ivec2 c = home + ivec2(i, j);
            if (any(lessThan(c, ivec2(0))) || any(greaterThanEqual(c, ivec2(CELLS[l])))) continue;
            int at = 2 * (FIRST[l] + c.y * CELLS[l] + c.x);
            vec4 ends = twigs[at], ways = twigs[at + 1];
            if (ways.w >= NEVER) continue;
            float len = distance(ends.xy, ends.zw);
            if (distance(w, 0.5 * (ends.xy + ends.zw)) > 0.65 * len + (l <= 2 ? 0.13 : 0.02)) continue;
            vec2 leaves = wayOf(ways.x) * len, arrives = wayOf(ways.y) * len, before = ends.xy;
            float high = 0.0;
            for (int k = 1; k <= WALK[l]; ++k) {
                vec2 next = bendAt(ends.xy, ends.zw, leaves, arrives, float(k) / float(WALK[l])), v = next - before;
                float s = clamp(dot(w - before, v) / max(dot(v, v), 1e-9), 0.0, 1.0), along = (float(k - 1) + s) / float(WALK[l]);
                vec2 off = w - before - s * v;
                float d = length(vec2(dot(off, out_) / draws, dot(off, round_) * draws)), wide = WIDE[l] * mix(1.0, 0.42, along) * (l <= 2 ? thick : 1.0), across = d / wide;
                // Its middle first, its sides after: a young twig is thin.
                when = min(when, mix(ways.z, ways.w, along) + 0.110 * across * across);
                high = max(high, 1.0 - across * across / 2.6);
                if (l <= 2) gap = min(gap, d);
                if (ways.x < 0.5 * FRAIL) clear_ = min(clear_, d - wide - (ways.y > 0.5 * FRAIL ? 0.0014 : 0.0));
                before = next;
            }
            bare *= 1.0 - HIGH[l] * high * (l <= 1 ? mix(0.34, 1.0, piece) : l == 2 ? mix(0.50, 1.0, piece) : grainy);
        }
    }
    vec2 stream = streamAt(p);
    float turns = 0.45 + 0.5 * (skyNoise3(n * 7.0, 425u) - 0.5), broad = silk(w, stream, 11.0, 0.0170, 443u), middle = silk(w, leaning(stream, 0.8 * turns), 27.0, 0.0090, 447u),
          one = silk(w, leaning(stream, turns), 68.0, 0.0085, 427u), two = silk(w, leaning(stream, -turns), 150.0, 0.0085, 429u);
    bare *= (1.0 - 0.36 * broad) * (1.0 - 0.30 * middle) * (1.0 - 0.20 * grainy * one) * (1.0 - 0.18 * grainy * two);
    // It closes from the ridges into the hollows: far behind the edge there is still water between them.
    float front = frontAt(p), solid = smoothstep(0.10, 0.85, 0.60 * broad + 0.40 * middle), mat_ = front + 0.060 + 0.90 * min(gap, 0.11) + 0.34 * (1.0 - solid) - 0.030 * one - 0.015 * two, runs = atan(stream.y, stream.x);
    vec2 long_ = hairs(w, runs, 0.052, 0.46, 441u), short_ = hairs(w + 3.0, runs + 0.5, 0.024, 0.36, 446u), fine = hairs(w + 5.0, runs - 0.4, 0.013, 0.30, 461u);
    bare *= (1.0 - 0.80 * long_.x) * (1.0 - 0.66 * short_.x) * (1.0 - 0.46 * fine.x);
    if (long_.x > 0.0) when = min(when, mat_ - 0.030 + 0.3 * long_.y + 0.05 * (1.0 - long_.x));
    if (short_.x > 0.0) when = min(when, mat_ - 0.015 + 0.3 * short_.y + 0.05 * (1.0 - short_.x));
    // Stars: each starts on the rime and outruns the front by half, so they stand at its edge until it takes them in.
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 c = ivec2(floor(p / 0.20)) + ivec2(i, j);
        float is = skyLattice2(c, 451u);
        if (is > 0.72) continue;
        vec2 at = (vec2(c) + 0.15 + 0.70 * vec2(skyLattice2(c, 452u), skyLattice2(c, 453u))) * 0.20, off = w - at;
        float big = mix(0.055, 0.150, is * is / 0.52);
        if (dot(off, off) > 1.8 * big * big) continue;
        vec2 star = starAt(vec2(dot(off, out_) / draws, dot(off, round_) * draws), big, 6.2831853 * skyLattice2(c, 454u), c);
        if (star.x <= 0.0) continue;
        bare *= 1.0 - (0.95 - 0.40 * skyLattice2(c, 457u)) * star.x;
        clear_ = min(clear_, 0.0023 * (sqrt(2.6 * (1.0 - star.x)) - 1.0));
        when = min(when, frontAt(at) + 0.250 + 0.55 * star.y + 0.05 * (1.0 - star.x));
    }
    mat_ -= 0.110 * (1.0 - bare);
    imageStore(uFrostGapsOut, texel, vec4(clear_));
    imageStore(uFrostMapOut, texel, vec4(min(when, mat_), 1.0 - bare, mat_, 0.35 * solid + 0.65 * smoothstep(0.30, 0.68, skyNoise3(n * 3.1 + 71.0, 449u))));
}
void main() {
    ivec2 due = dueParts();
    for (int part = due.x; part < due.y; ++part) place(ivec2(gl_GlobalInvocationID.xy) + ivec2(0, part * BAND));
}
"""

#: The smaller copies, each texel the mean of all it stands for.
FROST_COPY_COMPUTE = """#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform readonly image2D uFrostMapIn;
layout(rgba16f, binding = 10) uniform writeonly image2D uFrostSmallOut;
layout(r16f, binding = 11) uniform readonly image2D uFrostGapsIn;
layout(r16f, binding = 12) uniform writeonly image2D uFrostGapsSmallOut;
""" + _work("frost_copies") + f"const ivec3 COPIES[{len(SMALL_COPIES)}] = ivec3[]({', '.join(f'ivec3({x}, {y}, {side})' for x, y, side in SMALL_COPIES)});\nconst float GAP_MOST = {GAP_MOST};\n" + """
void main() {
    ivec2 texel = ivec2(gl_GlobalInvocationID.xy), due = dueParts();
    if (due.x >= due.y) return;
    vec4 sum = vec4(9.0, 0.0, 9.0, 0.0);
    float gaps = GAP_MOST;
    for (int i = 0; i < COPIES.length(); ++i) {
        ivec2 own = texel - COPIES[i].xy;
        if (any(lessThan(own, ivec2(0))) || any(greaterThanEqual(own, ivec2(COPIES[i].z)))) continue;
        int each = 2 << i;
        sum = vec4(0.0);
        gaps = 0.0;
        for (int y = 0; y < each; ++y) for (int x = 0; x < each; ++x) {
            sum += imageLoad(uFrostMapIn, own * each + ivec2(x, y));
            gaps += imageLoad(uFrostGapsIn, own * each + ivec2(x, y)).r;
        }
        sum /= float(each * each);
        gaps /= float(each * each);
    }
    imageStore(uFrostSmallOut, texel, sum);
    imageStore(uFrostGapsSmallOut, texel, vec4(gaps));
}
"""

#: The plates' map, over half a sphere (the other half the same, opposite): how far the nearest seam is, whose plate this is.
FROST_PLATES_COMPUTE = """#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform writeonly image2D uFrostPlatesOut;
""" + _work("frost_plates") + SCENE3D_SKY_GLSL + _PLACE_GLSL + """
const float SIDE = 0.37, ROUND = 0.0045;
float chance(ivec3 c, uint salt) { return skyLattice3(c, 4100u + salt); }
// The one point of a cell of space that lies near the sphere, brought onto it. A cell and the one opposite hold opposite points.
bool pointOf(ivec3 cell, out vec3 at, out ivec3 key) {
    float turned = cell.z >= 0 ? 1.0 : -1.0;
    key = cell.z >= 0 ? cell : -cell - 1;
    vec3 p = (vec3(key) + vec3(chance(key, 120u), chance(key, 121u), chance(key, 122u))) * SIDE;
    float r = length(p);
    at = p / max(r, 1e-4) * turned;
    return abs(r - 1.0) < 0.5 * SIDE;
}
void place(ivec2 texel) {
    vec3 n = frostWay((vec2(texel) + 0.5) / vec2(imageSize(uFrostPlatesOut)));
    float free_ = smoothstep(0.0, 0.25, n.z);       // nothing sways where the half sphere meets itself
    n = normalize(n + 0.05 * free_ * (vec3(skyNoise3(n * 5.0, 261u), skyNoise3(n * 5.0, 263u), skyNoise3(n * 5.0, 265u)) - 0.5));
    ivec3 home = ivec3(floor(n / SIDE)), key, whose = ivec3(0);
    vec3 own = vec3(0.0), at;
    float first = 9.0, sum = 0.0;
    for (int k = -2; k <= 2; ++k) for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        if (!pointOf(home + ivec3(i, j, k), at, key)) continue;
        float away = distance(at, n);
        if (away < first) { first = away; own = at; whose = key; }
    }
    for (int k = -2; k <= 2; ++k) for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        if (!pointOf(home + ivec3(i, j, k), at, key)) continue;
        vec3 way = at - own;
        float apart = length(way);
        if (apart > 1e-3) sum += exp(-dot(0.5 * (at + own) - n, way / apart) / ROUND);
    }
    imageStore(uFrostPlatesOut, texel, vec4(-ROUND * log(max(sum, 1e-9)), chance(whose, 130u), chance(whose, 131u), chance(whose, 132u)));
}
void main() {
    ivec2 due = dueParts();
    for (int part = due.x; part < due.y; ++part) place(ivec2(gl_GlobalInvocationID.xy) + ivec2(0, part * BAND));
}
"""

#: The rays through the rippled ice, counted where they land; then the counts as light, and its smaller copy.
def _ripples() -> tuple[str, int]:
    """Twenty-two ripples of the ice, whole waves over the square so that it repeats: (waves across, down, phase, how far each
    bends a ray), as strong together as gathers the light into thin lines and no farther (past that a line opens into a band)."""
    import random

    chance, waves = random.Random(5), []
    while len(waves) < 22:
        x, y = chance.randint(-9, 9), chance.randint(-9, 9)
        size = math.hypot(x, y)
        if 2.0 <= size <= 9.0:
            waves.append((x, y, chance.random() * math.tau, (0.7 + 0.6 * chance.random()) * size ** -1.7))
    pressed = math.sqrt(sum(0.5 * (a * (x * x + y * y) * math.tau) ** 2 for x, y, _phase, a in waves))
    return ", ".join(f"vec4({x}.0, {y}.0, {phase:.5f}, {0.76 * a / pressed:.8f})" for x, y, phase, a in waves), len(waves)


_RIPPLES, _RIPPLE_COUNT = _ripples()
FROST_PHOTONS = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(std430, binding = 9) buffer FrostPhotons {{ uint landed[]; }};
""" + _work("frost_photons") + SCENE3D_SKY_GLSL + f"""
const int SIDE = {LIGHT_SIDE}, RAYS = {PHOTONS}, WAVES = {_RIPPLE_COUNT};
const vec4 WAVE[WAVES] = vec4[]({_RIPPLES});
""" + """
void fall(ivec2 ray) {
    vec2 from = (vec2(ray) + 0.4 * vec2(skyLattice2(ray, 431u), skyLattice2(ray, 433u))) / float(RAYS), bent = vec2(0.0);
    for (int i = 0; i < WAVES; ++i) bent += WAVE[i].xy * WAVE[i].w * cos(6.2831853 * dot(WAVE[i].xy, from) + WAVE[i].z);
    for (int c = 0; c < 3; ++c) {
        ivec2 at = ivec2(fract(from + bent * (0.890 + 0.11 * float(c))) * float(SIDE)) % SIDE;
        atomicAdd(landed[3 * (at.y * SIDE + at.x) + c], 1u);
    }
}
void main() {
    ivec2 due = dueParts();
    for (int part = due.x; part < due.y; ++part) {
        fall(ivec2(gl_GlobalInvocationID.xy) + ivec2(0, part * BAND));
        // The last count: the parts that have fallen, for the light's level (``FROST_LIGHT_COMPUTE``).
        if (gl_GlobalInvocationID.xy == uvec2(0u)) atomicAdd(landed[3 * SIDE * SIDE], 1u);
    }
}
"""
FROST_LIGHT_COMPUTE = f"""#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(std430, binding = 9) readonly buffer FrostPhotons {{ uint landed[]; }};
layout(rgba16f, binding = 10) uniform writeonly image2D uFrostLightOut;
const int SIDE = {LIGHT_SIDE};
const float EACH = {(PHOTONS / LIGHT_SIDE) ** 2 / FROST_WORK["frost_photons"][1]:.4f};      // the rays a texel of one part
""" + _work("frost_light") + """
void main() {
    ivec2 texel = ivec2(gl_GlobalInvocationID.xy), due = dueParts();
    if (due.x >= due.y) return;
    vec3 sum = vec3(0.0);
    const float FIVE[5] = float[5](1.0, 4.0, 6.0, 4.0, 1.0);
    for (int j = 0; j < 5; ++j) for (int i = 0; i < 5; ++i) {
        ivec2 at = (texel + ivec2(i - 2, j - 2) + SIDE) % SIDE;
        int k = 3 * (at.y * SIDE + at.x);
        sum += vec3(landed[k], landed[k + 1], landed[k + 2]) * FIVE[i] * FIVE[j];
    }
    imageStore(uFrostLightOut, texel, vec4(sum / (256.0 * EACH * float(max(landed[3 * SIDE * SIDE], 1u))), 1.0));
}
"""
FROST_LIGHT_COPY_COMPUTE = """#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 9) uniform readonly image2D uFrostLightIn;
layout(rgba16f, binding = 10) uniform writeonly image2D uFrostLightMidOut;
""" + _work("frost_light_copy") + """
void main() {
    ivec2 texel = ivec2(gl_GlobalInvocationID.xy), due = dueParts();
    if (due.x >= due.y) return;
    vec4 sum = vec4(0.0);
    for (int j = 0; j < 4; ++j) for (int i = 0; i < 4; ++i) sum += imageLoad(uFrostLightIn, texel * 4 + ivec2(i, j));
    // Its fourth: the glow round the threads, the same light spread wide.
    float glow = 0.0, all_ = 0.0;
    ivec2 side = imageSize(uFrostLightIn);
    for (int j = -7; j <= 7; ++j) for (int i = -7; i <= 7; ++i) {
        float weight = exp(-float(i * i + j * j) / 18.0);
        glow += weight * imageLoad(uFrostLightIn, (texel * 4 + 6 * ivec2(i, j) + side) % side).g;
        all_ += weight;
    }
    imageStore(uFrostLightMidOut, texel, vec4(sum.rgb / 16.0, glow / all_));
}
"""

#: What the glass's block is given in a program with frost, in both stages: what the music does (how far the passage opens it, how
#: loud the highs are, how far the sparkle has run) and how far the frost has come into sight since it came on; how much of the
#: glass is frozen in quiet and when loud, how unlike the bubbles are, how much it sparkles; its colour.
FROST_MEMBERS = ("vec4 ice_now;", "vec4 frost_share;", "vec4 frost_colour;")

#: From this radius in pixels on, iced glass shows nothing of the smooth glass's own lights.
ICE_WHOLE = 12.0

#: The whole surface lights a bubble from above, and its brightest spot, the sun, from its side: so the ice lies over the bottom and
#: climbs from there to the side opposite the sun, whose middle is no farther from the bottom than this (radians).
FROST_LEAN = 1.05

#: Who a shell is to its frost and how far inside its cap a place lies: the vertex stage asks it for the grooves, the fragment for
#: every place.
FROST_OWN_GLSL = f"const float FROST_LEAN = {FROST_LEAN:.3f};\n" + """
float frostChance(float seed, float n) { return skyLattice2(ivec2(int(seed * 8192.0 + 0.5), int(n)), 347u); }
// What a bubble's frost is its own in: how the map lies on it; the bowl's middle, at the bottom of the ball (``low``), and how far
// it climbs, the way turned from the sun (``away``); the middle of the two (``side``); how far its front has come
// (radians from there), and whether it is one of the few that froze in plates.
struct FrostOwn { mat3 turn; vec3 side; vec3 low; vec3 away; float front; float salt; float plates; };
// ``away``: the way it is turned from the light, and how much of its frost it has by now (0 where it set out, 1 all).
FrostOwn frostSettle(float who, vec4 turned) {
    vec3 away = turned.xyz;
    float seed = fract((who + 0.5) / 256.0 * 17.31);
    FrostOwn own;
    own.salt = 40.0 * frostChance(seed, 9.0);
    // Turned from the light, and leaning up to five degrees its own way.
    vec3 u = normalize(cross(away, abs(away.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0))), v = cross(away, u);
    float leans = 6.2831853 * frostChance(seed, 5.0);
    own.away = normalize(away + 0.09 * sqrt(frostChance(seed, 4.0)) * (cos(leans) * u + sin(leans) * v));
    // From there down to the bottom, as far as the sun can lean it: nothing for a light that shines from below.
    vec3 down = vec3(0.0, -1.0, 0.0) + own.away * own.away.y;
    float back = min(acos(clamp(-own.away.y, -1.0, 1.0)), FROST_LEAN) * (1.0 - smoothstep(0.0, 0.6, own.away.y));
    own.low = normalize(own.away * cos(back) + down / max(length(down), 1e-3) * sin(back));
    own.side = normalize(own.low + own.away);
    u = normalize(cross(own.side, abs(own.side.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0))); v = cross(own.side, u);
    float a = 6.2831853 * frostChance(seed, 1.0), mirror = frostChance(seed, 2.0) < 0.5 ? -1.0 : 1.0;
    own.turn = transpose(mat3(u * cos(a) + v * sin(a), (v * cos(a) - u * sin(a)) * mirror, own.side));
    // None at 0; with any at all every bubble has its bowl (none stands bare beside the others); from the middle on a good
    // part of its half.
    float level = clamp(mix(frost_share.x, frost_share.y, ice_now.x), 0.0, 1.0), unlike = frost_share.z * (frostChance(seed, 7.0) - 0.5) * 2.0 * level * (1.0 - level);
    float frozen = clamp(level + unlike, 0.0, 1.0);
    own.front = mix(-0.60, mix(-0.60, max(-0.36 + (4.30 - 2.30 * frozen) * frozen, 0.70 + 0.68 * frozen), smoothstep(0.0, 0.04, level)), ice_now.w);
    // On its way the front itself comes on, from the middle out: the same twigs grown on, never a bowl that comes at once.
    if (turned.w < 1.0) own.front = mix(-0.60, own.front, turned.w);
    own.plates = step(0.90, frostChance(seed, 8.0));
    return own;
}
// The least and the most of two, rounded where they meet.
float frostLeast(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - 0.25 * k * h * h; }
float frostMost(float a, float b, float k) { return -frostLeast(-a, -b, k); }
// Broad, slow swells over the ball, 0 to 1 about a half: no two bubbles' alike.
vec2 frostSwells(vec3 world, float salt) {
    vec3 q = 2.7 * world.yzx + vec3(1.7, 2.3, 3.1) * salt, one = sin(q + 1.1 * sin(1.3 * world.zxy + 0.7 * salt)), two = sin(2.35 * q.zxy + 1.4 * one + 0.9 * salt);
    return 0.5 + 0.155 * vec2(one.x + one.y + one.z, two.x + two.y + two.z);
}
// How far inside its cap a place lies (radians, under 0 outside it): a bowl over the bottom that climbs the side turned from the
// sun; bays and tongues, every bubble's its own, but none through the bowl itself; and never past the middle, so that what faces
// the light stays clear.
float frostReach(FrostOwn own, vec3 world) {
    float low = dot(world, own.low), high = dot(world, own.away);
    float even = own.front - acos(clamp(max(low, high), -1.0, 1.0)), half_ = asin(clamp(max(low, high), -1.0, 1.0)) - 0.20;
    // Between the two the bowl goes over into its climb without a waist.
    vec3 across = cross(own.low, own.away);
    float wide = length(across), way = dot(cross(own.low, world), across), ahead = dot(cross(world, own.away), across);
    if (wide > 0.02 && way > 0.0 && ahead > 0.0) {
        float beside = asin(clamp(abs(dot(world, across)) / wide, 0.0, 1.0));
        even = own.front - beside; half_ = 1.3708 - beside;
    }
    // What looks up at the surface is lit wherever the sun stands.
    half_ = min(half_, asin(clamp(low, -1.0, 1.0)) + 0.30);
    float inside = even, least = min(inside + 0.62, half_);
    if (least < -0.40) return least;
    vec2 swells = frostSwells(world, own.salt) - 0.5;
    inside += 0.56 * swells.x + 0.30 * swells.y;
    if (abs(inside) < 0.60) inside += 0.11 * (skyNoise3(world * 8.5 + own.salt, 305u) - 0.5) * (1.0 - smoothstep(0.40, 0.60, abs(inside)));
    inside = frostMost(inside, even - 0.22 * clamp(own.front, 0.0, 1.0), 0.16);
    return frostLeast(inside, half_, 0.24);
}
"""

FROST_GLSL = (_PLACE_GLSL + FROST_OWN_GLSL + f"const float ICE_WHOLE = {ICE_WHOLE:.1f};\n" + "".join(f"layout(binding = {binding}) uniform sampler2D {sampler};\n" for sampler, binding in FROST_SAMPLERS.values())
              + f"const float FROST_TEXELS = {MAP_SIDE / (2.0 * CAP_FLAT):.1f}, SMALL_WIDE = 1536.0, SMALL_HIGH = 1024.0;      // the finest map's texels in a radian of glass\n"
              + f"const vec3 SMALL[{len(SMALL_COPIES)}] = vec3[]({', '.join(f'vec3({x}.0, {y}.0, {side}.0)' for x, y, side in SMALL_COPIES)});\n" + """
// Rime from its hollows to its ridges, and the light that gathers in ice.
const vec3 RIME_DEEP = vec3(0.140, 0.240, 0.320), RIME_MID = vec3(0.680, 0.820, 0.930), RIME_PALE = vec3(1.780, 1.890, 1.980);
const vec3 RIME_CYAN = vec3(0.13, 0.64, 0.90), RIME_TEAL = vec3(0.13, 0.70, 0.86), RIME_WARM = vec3(1.0, 0.955, 0.885);
// A shell as its ice sees it: who it is (a 256th of its seed); the way it is turned from the light (world), which it keeps for
// life, and how much of its frost it has by now; the way from its middle to this place (view) and how many pixels that is; and up to two joins with other shells: the way
// to the other (world) and how far round this shell the groove runs from there (radians), how far the ice has grown out of it
// (0 none, 1 whole), how wide a collar it makes and how far it is from there to the cap (radians).
struct FrostShell { float who; vec4 away; vec3 from; float span; vec4 join[2]; vec3 grown[2]; };
const vec4 NO_JOIN = vec4(0.0);
// This place's shell, and near a groove the shell beyond it: ``frostShare`` is how much of the place is the first one's.
FrostShell frostMine, frostNext;
float frostShare = 1.0;
// 1 in the groove between two shells, where the surface turns many times faster than a ball's and the glass's own lines would
// be finer than a pixel.
float frostGroove = 0.0;
// The same for what has grown out of a join: a collar round the groove, wide here and narrow there, and out of it a tongue to the
// cap where that lies near, round the side turned from the light.
float frostJoin(FrostOwn own, vec3 world, vec4 join, vec3 grown) {
    float past = acos(clamp(dot(world, join.xyz), -1.0, 1.0)) - join.w;
    if (past > 1.9) return -9.0;
    float grows = min(grown.x / 0.80, 1.0), reach = -9.0;
    if (past < 0.75) reach = mix(-0.16, 0.16 + grown.y * mix(0.40, 1.60, smoothstep(0.28, 0.72, frostSwells(world * 1.15, own.salt + 3.0).y)) * mix(0.60, 1.0, smoothstep(-0.55, 0.15, dot(world, own.away))), 1.0 - (1.0 - grows) * (1.0 - grows)) - past;
    vec3 to = own.side - join.xyz * dot(own.side, join.xyz);
    float aside = dot(world, cross(join.xyz, own.side)) / max(0.42 * length(to), 1e-3);
    if (grown.z < 1.75 && aside * aside < 1.0 && dot(world, to) > 0.0)
        reach = frostMost(reach, mix(-0.30, max(grown.z, 0.0) + 0.62, smoothstep(0.08, 1.0, grown.x)) - 1.6 * smoothstep(1.05, 1.75, grown.z) - 1.3 * aside * aside - past, 0.16);
    return reach;
}
// How the map lies on this place and the level it is held to there: the cap's, then the joins'.
int frostLays = 0;
mat3 frostTurn[3];
float frostLevels[3];
void frostLay(mat3 turn, float reach, vec3 world, vec3 middle) {
    frostTurn[frostLays] = turn;
    frostLevels[frostLays++] = reach + acos(clamp(dot(world, middle), -1.0, 1.0));
}
vec2 smallAt(vec2 flat_, int i) { vec3 at = SMALL[i]; return (at.xy + clamp(flat_ * at.z, vec2(0.5), vec2(at.z - 0.5))) / vec2(SMALL_WIDE, SMALL_HIGH); }
vec4 smallCopy(vec2 flat_, int i) { return textureLod(uFrostSmall, smallAt(flat_, i), 0.0); }
// The map at a place: (when it freezes, how high it stands, when the mat reaches it, how thick that is).
vec4 frostMap(vec3 m, float level) {
    vec2 flat_ = capPlace(m) / (2.0 * CAP_FLAT) + 0.5;
    int i = int(level);
    float part = fract(level);
    vec4 finer = i == 0 ? textureLod(uFrostMap, flat_, 0.0) : smallCopy(flat_, min(i - 1, 4));
    return part > 0.0 ? mix(finer, smallCopy(flat_, min(i, 4)), part) : finer;
}
// How far a place is from the ice that stays in a large ball's open bowl (radians, under 0 on it).
float frostGap(vec3 m, float level) {
    vec2 flat_ = capPlace(m) / (2.0 * CAP_FLAT) + 0.5;
    int i = int(level);
    float part = fract(level), finer = i == 0 ? textureLod(uFrostGaps, flat_, 0.0).r : textureLod(uFrostGapsSmall, smallAt(flat_, min(i - 1, 4)), 0.0).r;
    return part > 0.0 ? mix(finer, textureLod(uFrostGapsSmall, smallAt(flat_, min(i, 4)), 0.0).r, part) : finer;
}
// How far a bowl opens into its twigs: a large ball's alone, by its share of the picture's height, and behind its edge, whose own
// twigs stand apart already.
float frostOpens(float pixels, float deep) { return smoothstep(0.050, 0.120, pixels / uFrameSize.y) * smoothstep(0.08, 0.30, deep); }
// Whether there is ice at a place of an open bowl: on its twigs, which are the thicker the longer they have grown.
float frostStays(vec3 m, float level, float foot, float deep, float broader) {
    float thick = mix(0.0012, 0.0044, smoothstep(0.10, 1.0, deep)) + broader + 0.20 * foot;
    return 1.0 - smoothstep(-0.75 * foot, 0.75 * foot, frostGap(m, level) - thick);
}
float frostLevel(float foot) { return clamp(log2(max(foot * FROST_TEXELS, 1.0)) + 0.05, 0.0, 4.99); }
// The ice at a place from all that has grown there: how long since a twig reached it, how high it stands, how long since the mat
// closed over it (radians the front has gone on since), how thick that is. A smaller copy is a mean of heights: its ridges and
// hollows are drawn apart again.
vec4 frostHere(vec3 world, float level) {
    vec4 here = vec4(-9.0, 0.0, -9.0, 0.0);
    for (int i = 0; i < frostLays; ++i) {
        vec3 m = frostTurn[i] * world;
        if (m.z <= cos(CAP)) continue;
        vec4 map_ = frostMap(m, level), own = vec4(frostLevels[i] - map_.x, clamp(0.52 + (map_.y - 0.52) * (1.0 + 0.14 * level), 0.0, 1.0), frostLevels[i] - map_.z, map_.w);
        if (here.x < -8.0) { here = own; continue; }
        // One piece of ice: what is frozen by either is frozen, and either's fibres stand on it.
        float a = smoothstep(0.0, 0.10, here.x), b = smoothstep(0.0, 0.10, own.x);
        here = vec4(max(here.x, own.x), max(here.y * max(a, 1.0 - b), own.y * max(b, 1.0 - a)), max(here.z, own.z), max(here.w * max(a, 1.0 - b), own.w * max(b, 1.0 - a)));
    }
    return here;
}
// How high the rime stands: its ridges and hollows, from where it has grown.
float frostHigh(vec4 here, float edge) { return max(smoothstep(0.0, edge, here.z), 0.8 * smoothstep(0.0, edge, here.x)) * (0.16 + here.y); }
// The light the ice throws on the glass (``FROST_PHOTONS``), 1 on the whole.
vec3 frostLight(vec2 at, float level) {
    return level <= 0.0 ? textureLod(uFrostLight, at, 0.0).rgb
         : level >= 1.0 ? textureLod(uFrostLightMid, at, 0.0).rgb : mix(textureLod(uFrostLight, at, 0.0).rgb, textureLod(uFrostLightMid, at, 0.0).rgb, level);
}
// The threads of light on the far wall: a patch low on the side away from the light, a smaller one under the glint. Two sheets
// of the thrown light drift across each other, so a thread runs from bright to nothing and never closes a ring.
// ``past``: how far toward that side the clear glass goes, where the cap begins (radii from the middle).
vec3 iceThreads(FrostOwn own, vec2 at, float r, vec2 lead, vec2 sunny, vec3 power, vec3 water, float pixels, float past) {
    float fits = smoothstep(9.0, 26.0, pixels) * ice_now.w, net = smoothstep(42.0, 96.0, pixels);
    if (fits <= 0.0 || r > 0.975) return vec3(0.0);
    vec2 low = vec2(dot(at, lead), dot(at, vec2(-lead.y, lead.x))), high = vec2(dot(at, sunny), dot(at, vec2(-sunny.y, sunny.x)));
    // It lies in the clear glass just before the cap.
    vec2 lies_ = low + vec2(0.62 - clamp(past - 0.24, -0.20, 0.62), 0.0);
    float bend = atan(lies_.y, lies_.x + 0.12), over = atan(high.y, high.x);
    float one = exp(-pow((length(lies_) - 0.62) / 0.255, 2.0)) * exp(-pow(bend / 0.78, 2.0)), two = 0.70 * exp(-pow((r - 0.70) / 0.115, 2.0)) * exp(-pow((over + 0.10) / 0.36, 2.0));
    float lies = (one + two) * smoothstep(0.975, 0.90, r);
    if (lies < 0.01) return vec3(0.0);
    // The wall bends away toward the outline: the net is drawn finer there. A small bubble shows fewer, broader threads.
    float scale = mix(0.38, 0.62, smoothstep(60.0, 620.0, pixels)), slow = 0.010 * ice_now.z, level = 0.26 + 0.5 * log2(max(scale * 1024.0 / pixels, 1.0));
    vec2 q = at * (1.0 + 0.95 * r * r * r) * scale + own.salt * vec2(0.37, 0.61) + slow * vec2(0.8, 0.5);
    float wide = textureLod(uFrostLightMid, q, 0.0).a, glow = max(wide - 0.62, 0.0), breaks = smoothstep(0.74, 1.24, textureLod(uFrostLightMid, q.yx * 0.63 + vec2(0.43, 0.17) - slow * vec2(1.3, 1.9), 0.0).a);
    // The light that hangs in the glass between the threads, and all there is of them in a bubble too small to show a thread.
    vec3 soft = RIME_TEAL * smoothstep(0.0, 0.8, lies) * (0.070 + (0.36 - 0.28 * net) * glow) * mix(0.45, 1.25, breaks);
    vec3 light = vec3(0.0);
    if (net > 0.0) {
        // Fine lines with a small hot knot where they cross; a finer net inside the broad one, dim and whole.
        vec3 falls = max(frostLight(q, level) - 1.0, vec3(0.0));
        falls = falls * falls / (falls + 1.4) + 0.10 * max(frostLight(q.yx * 1.9 + 0.31, level + 0.5) - 0.80, vec3(0.0));
        falls = falls / (1.0 + 0.20 * falls);
        float most = falls.g;
        light = RIME_CYAN * 0.62 * most + vec3(1.0, 0.985, 0.95) * (0.010 * most * most + 0.95 * smoothstep(1.9, 3.7, most))
              + vec3(1.0, 0.40, 0.07) * max(falls.r - falls.b, 0.0) * 1.7 + vec3(0.10, 0.35, 1.0) * max(falls.b - falls.r, 0.0) * 0.20;
        light *= net * smoothstep(0.02, 0.75, lies) * mix(0.28, 1.25, breaks);
    }
    return fits * power * (light + soft);
}
// What the glass itself shows, over the rime too: its outline, broken streaks along its wall, strongest low on the side away from
// the light, and one small glint.
// ``grain``: how much of the glare the place throws back, 1 on glass, uneven on rime, which breaks it up.
vec3 iceGlass(vec2 at, float r, vec2 lead, vec2 sunny, vec3 power, float pixels, float seed, float grain) {
    float angle = atan(at.y, at.x), edge = (1.0 - r) * pixels, fine = clamp(0.0042 * pixels, 0.60, 2.4), broken = edge < 0.13 * pixels + 8.0 ? glassAround(vec2(angle * 3.8197186 + 40.0, seed * 37.0), angle, 24.0, 113u) : 0.5, small = 1.0 - smoothstep(60.0, 220.0, pixels);
    float leads = 0.5 + 0.5 * cos(angle - atan(lead.y, lead.x)), suns = 0.5 + 0.5 * cos(angle - atan(sunny.y, sunny.x)), soft = (0.75 + glassSoft) / max(pixels, 1.0);
    float low = leads * leads * leads, high = suns * suns * suns * suns, line = exp(-pow((edge - 1.1 * fine) / fine, 2.0));
    vec3 light = vec3(0.80, 0.93, 1.0) * line * (0.15 + 0.30 * small + 0.60 * broken * broken + 0.75 * low * smoothstep(0.25, 0.75, broken) + 0.55 * high) * (1.0 + 0.80 * small * (low + high));
    // The wall's inner side: pieces of a second, softer line a little way in, as thick glass shows it, never a whole ring.
    light += vec3(0.52, 0.78, 1.0) * exp(-pow((edge - 0.055 * pixels - fine) / (min(0.016 * pixels, 5.0) + 0.7), 2.0)) * smoothstep(9.0, 20.0, pixels) * (1.0 - 0.55 * smoothstep(200.0, 600.0, pixels)) * (0.05 + 0.10 * small + 0.34 * low + 0.24 * high) * 0.2 * smoothstep(0.40, 0.80, broken);
    if (r > 0.76 && pixels > 9.0) {
        // The wall's streaks: light drawn long round the glass, many and thin, broken, gathering low on the side away from the light.
        float sways = 0.030 * (glassAround(vec2(angle * 0.6366198 + 40.0, seed * 53.0), angle, 4.0, 115u) - 0.5), across = r + sways, many = min(96.0, 0.20 * pixels), where_ = (0.07 + 1.10 * low + 0.50 * high) * mix(0.35, 1.0, smoothstep(0.84, 0.96, r));
        float band = smoothstep(0.76, 0.90, r) * smoothstep(0.0, 2.5 * soft + 0.006, 1.0 - r);
        float one = glassAround(vec2(angle * 2.5464791 + 40.0, across * many + seed * 71.0), angle, 16.0, 117u), two = glassAround(vec2(angle * 5.4112681 + 40.0, across * many * 1.7 + seed * 29.0), angle, 34.0, 119u);
        float tint = glassAround(vec2(angle * 2.2281692 + 40.0, across * 21.0 + seed * 11.0), angle, 14.0, 121u);
        one = smoothstep(0.58, 0.88, 0.66 * one + 0.34 * two); two = smoothstep(0.66, 0.95, two);
        vec3 hue = mix(mix(vec3(0.50, 0.62, 1.0), vec3(0.42, 0.84, 1.0), smoothstep(0.30, 0.48, tint)), vec3(1.0, 0.90, 0.70), 0.6 * smoothstep(0.66, 0.80, tint));
        float streak = 1.25 * (1.7 * one * one + 1.4 * two * two);
        light += band * where_ * (hue * streak + vec3(1.0) * 1.3 * one * one * one * one * low) + band * vec3(0.30, 0.62, 0.92) * 0.35 * (0.035 + 0.13 * low + 0.07 * high);
    }
    // Where they all meet, low on the far side: one broken blaze.
    float round_ = atan(at.x * lead.y - at.y * lead.x, dot(at, lead));
    float blaze = length(vec2((r - 0.948 + 0.05 * round_ * round_) / (0.017 + soft), (round_ + 0.10) / 0.42));
    if (blaze < 4.2) {
        float uneven_ = skyNoise2(vec2(round_ * 7.0 + seed * 90.0, r * min(110.0, 0.30 * pixels) + 2.0 * round_), 125u);
        light += smoothstep(8.0, 20.0, pixels) * (1.0 + 0.5 * small) * (vec3(1.0, 0.985, 0.95) * 1.9 * exp(-blaze * blaze) * smoothstep(0.30, 0.72, uneven_) + vec3(0.50, 0.80, 1.0) * 0.20 * exp(-0.45 * blaze * blaze));
    }
    // The light itself in the wall: a hot heart drawn along it in fine streaks, warm where it fades, in a wide, soft, pale glare.
    vec2 q = vec2(dot(at, sunny), dot(at, vec2(-sunny.y, sunny.x)));
    float along = atan(q.y, q.x) - 0.03, out_ = r - 0.895 + 0.03 * along * along, streaks = min(64.0, 0.22 * pixels);
    float core = length(vec2(out_ / (0.02 + soft), along / (0.34 + 1.2 * soft))), warm = length(vec2(out_ / 0.070, along / (0.34 + 0.14))), far_ = length(vec2(out_ / 0.20, along / 0.66));
    if (far_ < 2.8) {
        float ragged = core < 3.4 ? 0.6 * skyNoise2(vec2(along * 7.0 + seed * 50.0, r * streaks + 3.0 * along), 123u) + 0.4 * skyNoise2(vec2(along * 17.0 + seed * 90.0, r * streaks * 2.1 + 5.0 * along), 127u) : 0.5;
        core = max(core + 1.8 * (0.5 - ragged), 0.0);
        light += min(uSparkle, 1.5) * smoothstep(5.0, 14.0, pixels) * grain * (1.0 + 0.90 * small) * (vec3(1.0, 0.975, 0.93) * 4.2 * exp(-1.5 * core * core)
               + vec3(1.0, 0.86, 0.66) * 0.62 * exp(-warm * warm) + vec3(0.66, 0.89, 1.0) * 0.20 * exp(-far_ * far_));
    }
    // Small glints round the rim, most toward the light and across from it; the highs wake them a little. A small bubble keeps
    // only the stronger ones: nine alike would stand round it as a row of beads.
    if (r > 0.80 && pixels > 12.0) for (int i = 0; i < 9; ++i) {
        float n = float(i), where_ = 6.2831853 * fract(seed * 31.7 + n * 0.618034 + 0.13 * n * n), size = fract(seed * 83.0 + n * 0.754877), at_ = 0.905 + 0.070 * fract(seed * 47.0 + n * 0.569840);
        vec2 to = vec2(cos(where_), sin(where_)), v = vec2(dot(at, to) - at_, dot(at, vec2(-to.y, to.x)));
        float likes = 0.16 + 0.84 * max(pow(0.5 + 0.5 * dot(to, sunny), 2.0), pow(0.5 + 0.5 * dot(to, lead), 3.0)), wakes = 0.5 + 0.5 * sin(6.2831853 * (size * 5.0 + ice_now.z * (0.4 + size)));
        float dot_ = length(v / vec2(0.0055 + 0.55 / pixels, mix(0.010, 0.034, size * size) + 0.65 / pixels)), ring_ = length(v) / (0.030 + 1.2 / pixels);
        light += mix(RIME_WARM, vec3(0.80, 0.93, 1.0), step(0.6, fract(n * 0.38 + seed * 9.0))) * likes * min(uSparkle, 1.5) * (0.35 + 0.65 * size) * (0.72 + 0.45 * wakes * ice_now.y)
               * (1.0 + 0.6 * small) * (1.0 - small * (1.0 - smoothstep(0.35, 0.90, size))) * (3.2 * exp(-dot_ * dot_) + 0.24 * exp(-ring_ * ring_));
    }
    return light * power;
}
const vec3 LIGHT_OF = vec3(0.30, 0.50, 0.20);
const vec2 FAR_RIME = vec2(0.86, 0.80);                     // the far wall's ice: how light it is beside the near wall's, and how much of it shows
// The water straight behind this place, soft: its level, never a speck in it (what is far brighter hardly counts).
vec3 iceBehind(float pixels) {
    vec2 px = fragUv(uFrameSize) * uFrameSize;
    vec4 sum = vec4(0.0);
    float wide = clamp(0.45 * pixels, 2.0, 70.0);
    for (int i = 0; i < 12; ++i) {
        float r_ = sqrt((float(i) + 0.5) / 12.0) * wide, a = float(i) * 2.39996323;
        vec3 c = textureLod(uBackground, clamp(px + vec2(cos(a), sin(a)) * r_, vec2(0.5), uFrameSize - 0.5) / uTargetSize, 0.0).rgb;
        float over = max(dot(c, vec3(0.3333)) - 0.35, 0.0);
        sum += vec4(c, 1.0) / (1.0 + 2.0 * dot(c, vec3(0.3333)) + 30.0 * over * over);
    }
    return sum.rgb / sum.w;
}
// The ice of one shell at this place: its colour, how much of the glass it covers, how it breaks the glare up. ``light``: how
// strong the light is, and where from (view); ``foot``: a pixel's width in radians of the glass; ``there``: how light the water is.
void frostRime(FrostShell shell, FrostOwn own, float level, float foot, float facing, float r, float pixels, vec3 rayView, vec3 normalView,
               vec3 toLight, vec3 light, vec3 power, float there, float behind, out vec3 body, out float cover, out float grain) {
    vec3 world = uViewToWorld * shell.from;
    float round_ = dot(normalView, toLight), reach = frostReach(own, world), collar = -9.0;
    // It hangs on the side turned from the light, which comes to it through the clear glass: it glows from within, lightest up
    // where the light arrives, falling from the rim across the whole cap to a middling blue, and is nowhere darker than that.
    float glow = 0.56 + 0.34 * smoothstep(-1.0, 0.10, round_) + 0.92 * r * r * smoothstep(0.30, 1.0, r) + 0.42 * smoothstep(0.10, 0.42, there);
    vec3 lights = toLight - normalView * round_;
    lights /= length(lights) + 0.10;
    body = vec3(0.0); cover = 0.0; grain = 1.0;
    frostLays = 0;
    vec2 joins = vec2(-9.0);
    for (int i = 0; i < 2; ++i) if (shell.grown[i].x > 0.0) joins[i] = frostJoin(own, world, shell.join[i], shell.grown[i]);
    collar = max(joins.x, joins.y);
    // Where two of them come near each other the glass between them freezes as well.
    float more = collar > -0.6 ? frostMost(reach, collar, 0.36) - max(reach, collar) : 0.0;
    if (reach + more > -0.35) frostLay(own.turn, reach + more, world, own.side);
    // Out of a join it rises steeply, so that its uneven times cut no piece of it loose.
    for (int i = 0; i < 2; ++i) if (joins[i] + more > -0.20) {
        vec3 one, two, to = shell.join[i].xyz;
        frostAxes(to.z > -0.9 ? to : -to, one, two);
        frostLay(transpose(mat3(one, two, to)), 2.1 * (joins[i] + more) - 0.09, world, to);
    }
    if (frostLays == 0) return;
    vec4 here = frostHere(world, level);
    if (here.x < -0.02) return;
    float step_ = max(1.40 * foot, 1.0 / FROST_TEXELS), a_pixel = foot / step_, edge = max(0.060, 1.9 * foot);
    vec3 one, two;
    frostAxes(shell.from, one, two);
    vec4 beside = frostHere(uViewToWorld * normalize(shell.from + one * step_), level), above = frostHere(uViewToWorld * normalize(shell.from + two * step_), level);
    // A join closes soon: what it reaches across is a ribbon of ice and not a line.
    float welds = smoothstep(-0.10, 0.14, collar);
    here.z += 0.26 * welds; beside.z += 0.26 * welds; above.z += 0.26 * welds;
    // A branch is a thin, faint needle at its tip and thickens behind it. Seen from farther off, where one is finer than a
    // pixel, the same place fades in over as long a way as its branches are uneven.
    float soft = clamp(1.10 * a_pixel * length(vec2(beside.x, above.x) - here.x), 0.010, 0.30) + 0.012 * level * level;
    float young = here.x, old = here.z, twig = smoothstep(0.0, 2.0 * soft, young) * smoothstep(0.08, 0.50, here.y);
    float mat_ = smoothstep(0.0, max(0.045, 2.4 * a_pixel * length(vec2(beside.z, above.z) - here.z)), old), aged = smoothstep(0.02, 0.62, old), verge = exp(-max(old, 0.0) / 0.13);
    // Its relief: a ridge stands up from the hollow beside it and is lit on the side the light comes from.
    float high = frostHigh(here, edge);
    // The body of the rime: a pale film, thickest where it froze first and out at the rim, where the ridges all but drown in it,
    // thinner toward the front, where the water shows through and the ridges stand out.
    float deep = max(reach, 1.6 * collar) + more, film = max(smoothstep(0.12, 0.80, deep), 0.85 * smoothstep(0.66, 0.97, r) * smoothstep(0.02, 0.34, deep));
    mat_ = max(mat_, smoothstep(0.34, 0.60, deep));
    // A large ball's bowl opens: water shows between its twigs all the way down, but for what has grown out of a join.
    float opens = frostOpens(pixels, reach) * (1.0 - smoothstep(-0.30, 0.0, collar)), smooth_ = film * (1.0 - 0.7 * opens);
    here.y = mix(here.y, 0.60, 0.50 * smooth_);
    // Where it ends a thin line of it stands up, broken; the twigs leave from there.
    float ends = old / max(a_pixel * length(vec2(beside.z, above.z) - here.z), 0.004) - 0.9;
    ends = exp(-ends * ends * 1.4) * smoothstep(0.52, 0.28, deep) * smoothstep(0.30, 0.55, here.w);
    vec3 slope = (one * (frostHigh(beside, edge) - high) + two * (frostHigh(above, edge) - high)) * (0.0170 * (1.0 + 0.30 * level) * (1.0 - 0.75 * frostGroove) * (1.0 - 0.50 * smooth_) / step_), pattern = vec3(0.0);
    float seams = 0.0;
    if (own.plates > 0.0) {
        // The odd one froze in plates: their seams and the way each leans show faintly through its rime.
        vec3 m = own.turn * world, bends = normalize(m + 0.110 * (vec3(skyNoise3(m * 4.0 + own.salt, 317u), skyNoise3(m * 4.0 + own.salt, 319u), skyNoise3(m * 4.0 + own.salt, 321u)) - 0.5));
        vec4 plate = textureLod(uFrostPlates, frostPlace(bends.z < 0.0 ? -bends : bends), 0.0);
        float seam = abs(plate.x), thin = max(0.0040, 0.75 * foot);
        pattern = 0.80 * aged * smoothstep(0.0, 0.004 + 2.0 * foot, seam) * ((plate.yzw - 0.5) * own.turn) * uViewToWorld;
        seams = aged * exp(-seam * seam / (thin * thin)) * smoothstep(0.35, 0.65, skyNoise3(m * 3.6 + own.salt, 315u));
    }
    vec3 rough = normalize(normalView - slope + pattern), key = normalize(lights + 0.42 * normalView);
    float day = max(dot(rough, key), 0.0), ridge = smoothstep(0.56, 0.96, here.y), sinks = smoothstep(0.10, 0.70, here.y);
    // From the water's own blue in its hollows to white along a ridge that meets the light.
    float tone = 1.0 - exp(-1.15 * glow * (0.08 + (0.46 + 0.22 * here.w) * here.y * here.y + 0.20 * here.w * here.w + 0.26 * film + 0.22 * verge * sinks + 0.42 * ends + 0.26 * seams + 0.10 * welds) * (0.36 + 1.55 * day));
    body = (tone < 0.5 ? mix(RIME_DEEP, RIME_MID, tone * 2.0) : mix(RIME_MID, RIME_PALE, tone * 2.0 - 1.0)) * light;
    float gloss = pow(max(dot(rough, normalize(toLight - rayView)), 0.0), 30.0);
    body += power * (0.95 * ridge * smoothstep(0.42, 0.95, day) * mix(0.55, 1.0, here.w) * glow + 0.22 * gloss * sinks) * vec3(0.93, 0.98, 1.0);
    // Grains that catch the light, a few at a time; the highs wake more of them.
    vec2 cell = capPlace(frostTurn[0] * world) * FROST_TEXELS * 0.62;
    float speck_ = skyLattice2(ivec2(floor(cell)), 331u), own_ = skyLattice2(ivec2(floor(cell)), 337u);
    vec2 off = fract(cell) - 0.5;
    float wakes = 0.5 + 0.5 * sin(6.2831853 * (own_ * 7.0 + ice_now.z * (0.5 + own_)));
    body += power * step(0.988, speck_) * exp(-dot(off, off) * 14.0) * here.y * (1.0 - smoothstep(0.0, 1.2, level)) * frost_share.w * wakes * wakes * (0.25 + 1.4 * ice_now.y);
    // Its hollows let the water through, the more the younger they are; out at the rim it is thick.
    float dense = clamp(mix(0.20 + 0.46 * aged, 0.96, sinks) * mix(0.70, 1.0, here.w) + 0.42 * film + 0.55 * ends + 0.20 * welds + 0.30 * seams, 0.0, 0.97);
    float covers = 1.0 - (1.0 - mix(0.30, 0.92, smoothstep(0.0, 0.26, young)) * twig) * (1.0 - mat_ * dense);
    if (opens > 0.0) covers *= mix(1.0, frostStays(own.turn * world, level, foot, reach, 0.0038 * (1.0 - behind)), opens);
    cover = 1.0 - pow(1.0 - min(covers, 0.995), 1.0 / max(facing, 0.60));
    grain = mix(1.0, 0.22 + 1.25 * here.y, cover);
}
float frostDulls = 0.0;          // how much of Lit Glass's own rim and points the ice takes: ``frostOver`` says it
// The ice over the glass: darker clear glass, the light in it, the rime over that, and the glass's own lights over all. ``glow`` and
// ``spark`` are what the clear glass would have shown; iced glass has its own.
void frostOver(inout vec3 colour, inout float alpha, inout vec3 glow, inout vec3 spark, vec3 rayView, vec3 normalView, vec3 pointView, vec3 toLight,
               float pixels) {
    float seed = fract((frostMine.who + 0.5) / 256.0 * 17.31);
    FrostOwn own = frostSettle(frostMine.who, frostMine.away);
    float facing = clamp(dot(normalView, -rayView), 0.0, 1.0), r = sqrt(max(1.0 - facing * facing, 0.0)), foot = 1.0 / (max(frostMine.span, 1.0) * mix(0.16, 1.0, sqrt(facing)));
    float level = frostLevel(foot), reaches = mix(0.45, 1.0, glassLight), whole = smoothstep(5.0, ICE_WHOLE, pixels);
    vec3 across = normalize(cross(vec3(0.0, 1.0, 0.0), -rayView)), upward = cross(-rayView, across);
    vec2 at = vec2(dot(normalView, across), dot(normalView, upward)), sunny = vec2(dot(toLight, across), dot(toLight, upward));
    sunny /= max(length(sunny), 1e-3);
    float turned = 1.0 + 0.5 * (frostChance(seed, 10.0) - 0.5);
    vec2 lead = mat2(cos(turned), sin(turned), -sin(turned), cos(turned)) * -sunny;
    vec3 sun = mix(uLightColour, vec3(1.0), 0.45 * glassPale(uLightColour)) * uLightStrength * reaches;
    vec3 water = mix(uSkyTint, uShaftColour, 0.75) * reaches, white = frost_colour.rgb;
    float lit = dot(sun + 0.55 * water, vec3(0.30, 0.50, 0.20));
    vec3 power = mix(vec3(1.0), sun / max(dot(sun, vec3(0.30, 0.50, 0.20)), 1e-3), 0.5) * lit;
    // Iced glass is full of scattered light: as light as the water it floats in and of its colour, never a hole in it. The bent
    // view (which sweeps down into the deep) only shades it.
    vec3 there = iceBehind(pixels);
    float ring = exp(-pow((r - 0.875) / 0.070, 2.0)), wants = dot(there, LIGHT_OF) * (0.98 - 0.16 * ring);
    vec3 teal = mix(there, water * (wants / max(dot(water, LIGHT_OF), 1e-4)), 0.12);
    teal *= wants / max(dot(teal, LIGHT_OF), 1e-4);
    colour = mix(colour, mix(teal, colour * clamp(wants / max(dot(colour, LIGHT_OF), 1e-4), 0.85, 6.0), 0.35), whole);
    // The far wall's rime, seen through the glass: the same ice as the near wall's, white on its ridges and thin in its hollows, a
    // little dimmed. As a mere tint it was a dark stain in the glass.
    vec3 across_ = normalize(frostMine.from + 2.0 * max(dot(frostMine.from, -rayView), 0.0) * rayView), world = uViewToWorld * across_, m = own.turn * world;
    float beyond = 0.0, behind = 0.0;
    if (m.z > cos(CAP)) {
        float coarse = min(level + 0.5, 4.99), deep = frostReach(own, world), at_ = deep + acos(clamp(dot(world, own.side), -1.0, 1.0));
        behind = smoothstep(0.0, 0.30, deep);
        vec4 far_ = frostMap(m, coarse);
        far_ = vec4(at_ - far_.x, clamp(0.52 + (far_.y - 0.52) * (1.0 + 0.14 * coarse), 0.0, 1.0), at_ - far_.z, far_.w);
        if (far_.x > -0.02) {
            float step_ = max(1.40 * foot, 2.0 / FROST_TEXELS), edge = max(0.060, 1.9 * foot), sunlit = dot(across_, toLight);
            vec4 beside = frostMap(own.turn * (uViewToWorld * normalize(across_ + step_ * normalize(toLight - across_ * sunlit + 1e-4))), coarse);
            beside = vec4(at_ - beside.x, beside.y, at_ - beside.z, beside.w);
            float slope = 0.0170 * (1.0 + 0.30 * coarse) * (frostHigh(beside, edge) - frostHigh(far_, edge)) / step_, day = max(0.42 - slope, 0.0) / (1.085 * sqrt(1.0 + slope * slope));
            float aged = smoothstep(0.02, 0.62, far_.z), sinks = smoothstep(0.10, 0.70, far_.y), film = smoothstep(0.12, 0.80, deep);
            float glows = 0.62 + 0.34 * smoothstep(-1.0, 0.10, sunlit) + 0.42 * smoothstep(0.10, 0.42, dot(there, LIGHT_OF));
            float tone = 1.0 - exp(-1.15 * glows * (0.08 + (0.46 + 0.22 * far_.w) * far_.y * far_.y + 0.20 * far_.w * far_.w + 0.26 * film) * (0.36 + 1.55 * day));
            vec3 ice = glassHaze((tone < 0.5 ? mix(RIME_DEEP, RIME_MID, tone * 2.0) : mix(RIME_MID, RIME_PALE, tone * 2.0 - 1.0)) * white * lit * FAR_RIME.x, pointView);
            float twig = smoothstep(0.0, 0.06 + 2.0 * foot, far_.x) * smoothstep(0.08, 0.50, far_.y);
            float dense = clamp(mix(0.20 + 0.46 * aged, 0.96, sinks) * mix(0.70, 1.0, far_.w) + 0.42 * film, 0.0, 0.97);
            beyond = (1.0 - (1.0 - mix(0.30, 0.92, smoothstep(0.0, 0.26, far_.x)) * twig) * (1.0 - smoothstep(0.0, 0.06 + 2.5 * foot, far_.z) * dense)) * FAR_RIME.y * whole * smoothstep(0.02, 0.35, facing);
            float opens = frostOpens(pixels, deep);
            // Behind the near wall's ice it stands in its shade, so that the near twigs are seen before it.
            if (opens > 0.0) ice *= 1.0 - 0.34 * opens * smoothstep(0.0, 0.35, frostReach(own, uViewToWorld * frostMine.from));
            if (opens > 0.0) beyond *= mix(1.0, frostStays(m, coarse, foot, deep, 0.0058), opens);
            float kept_ = (1.0 - beyond) * alpha;
            colour = (colour * kept_ + ice * beyond) / max(kept_ + beyond, 1e-3);
            alpha = kept_ + beyond;
        }
    }
    colour = mix(colour, 1.05 * there, 1.5 * (1.0 - frostShare) * whole);
    // Where the cap begins, seen from here: as far as the clear glass goes toward the side turned from the light.
    float past = sin(clamp(acos(clamp(dot(own.side * uViewToWorld, -rayView), -1.0, 1.0)) - max(own.front, 0.0), -1.5, 1.5));
    vec3 ours = iceThreads(own, at, r, lead, sunny, power, water, pixels, past), body;
    float cover, grain;
    frostRime(frostMine, own, level, foot, facing, r, pixels, rayView, normalView, toLight, white * lit, power, dot(there, LIGHT_OF), behind, body, cover, grain);
    if (frostShare < 1.0) {
        // Across a groove the one shell's ice passes into the other's.
        vec3 body_;
        float cover_, grain_;
        frostRime(frostNext, frostSettle(frostNext.who, frostNext.away), level, foot, facing, r, pixels, rayView, normalView, toLight, white * lit, power, dot(there, LIGHT_OF), behind, body_, cover_, grain_);
        float all_ = mix(cover_, cover, frostShare);
        body = mix(body_ * cover_, body * cover, frostShare) / max(all_, 1e-3);
        cover = all_;
        grain = mix(grain_, grain, frostShare);
    }
    // The outline itself is glass still: a hair of it runs on over the frozen side.
    cover *= whole * (1.0 - 0.45 * smoothstep(0.978, 0.996, r) * (1.0 - frostGroove));
    body = glassHaze(body, pointView);
    float kept = (1.0 - cover) * alpha, all_ = kept + cover;
    colour = (colour * kept + body * cover) / max(all_, 1e-3);
    alpha = all_;
    // Under the rime the threads are gone; the glass's outline, its streaks and its glint lie over it, but none in a groove.
    ours = ours * pow(1.0 - cover, 3.0) * (1.0 - 0.7 * beyond) + iceGlass(at, r, lead, sunny, power, pixels, seed, grain) * mix(1.0, 0.72, cover);
    ours *= 1.0 - frostGroove;
    glow = mix(glow, vec3(0.0), whole);
    spark = mix(spark, ours, whole);
    frostDulls = whole;
}
""")


def _put(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the frost goes in once at: {old!r}, found {text.count(old)}")
    return text.replace(old, new)


#: What a formation tells its frost: which shell this place is on and, near a groove, which lies beyond it; each keeps its own rime
#: for life. For every pair that has met, where the groove runs round this shell and how far the ice has grown out of it.
_FUSED_SHELL = """// Shell ``i`` of a formation as its frost sees it, from ``point``.
FrostShell frostOf(int i, vec4 s[4], vec3 point, float depth_) {
    FrostShell shell = FrostShell(float(int(vInfo.w) >> 8 * i & 255), vAway[i], normalize(point - s[i].xyz), s[i].w / depth_, vec4[2](NO_JOIN, NO_JOIN), vec3[2](vec3(0.0), vec3(0.0)));
    // Where there is no frost at all there is none in a join either; with little there is little.
    float much = smoothstep(0.0, 0.30, mix(frost_share.x, frost_share.y, ice_now.x)) * ice_now.w;
    for (int j = 0, n = 0; j < 3; ++j) {
        if (j == i || j >= int(vInfo.x)) continue;
        vec3 to = s[j].xyz - s[i].xyz;
        float far = max(length(to), 1e-4), meets = far / (s[i].w + s[j].w), grew = vJoins[i + j - 1] * much * min(vAway[i].w, vAway[j].w) * smoothstep(1.03, 0.97, meets);
        shell.join[n] = vec4(uViewToWorld * (to / far), acos(clamp((far * far + s[i].w * s[i].w - s[j].w * s[j].w) / (2.0 * far * s[i].w), -1.0, 1.0)));
        shell.grown[n] = vec3(grew, 0.22 * min(s[i].w, s[j].w) / s[i].w, vGaps[n][i]);
        ++n;
    }
    return shell;
}
"""
_FUSED = """    int shell = 0, beyond = 1;
    float gapA = 1e9, gapB = 1e9, depth_ = uPixelSize * framedPixelDepth(max(-point.z, 0.1));
    for (int i = 0; i < 3; ++i) {
        if (i >= int(vInfo.x)) break;
        float gap = length(point - s[i].xyz) - s[i].w;
        if (gap < gapA) { gapB = gapA; beyond = shell; gapA = gap; shell = i; } else if (gap < gapB) { gapB = gap; beyond = i; }
    }
    frostMine = frostOf(shell, s, point, depth_);
    if (gapB - gapA < vInfo.y) {
        frostShare = 0.5 + 0.5 * smoothstep(0.0, 0.6, (gapB - gapA) / vInfo.y);
        if (frostShare < 1.0) frostNext = frostOf(beyond, s, point, depth_);
        float plane = min(dot(normal, point), -0.04 * length(point));
        vec3 rx = normalize(ray + vec3(uPixelSize, 0.0, 0.0) * -ray.z), ry = normalize(ray + vec3(0.0, uPixelSize, 0.0) * -ray.z);
        vec3 middle = clusterNormal(point, s);
        float turns = max(length(clusterNormal(rx * (plane / min(dot(normal, rx), -0.04)), s) - middle), length(clusterNormal(ry * (plane / min(dot(normal, ry), -0.04)), s) - middle));
        frostGroove = smoothstep(1.7, 3.6, turns * localPixels * max(dot(normal, -ray), 0.12));
    }
"""


#: For each shell of a formation, from the place of a groove that is nearest its cap: how far it is from there to the cap.
_GROOVES = """
void frostGrooves() {
    vec4 s[3] = vec4[3](aS0, aS1, aS2);
    float gaps[6] = float[6](9.0, 9.0, 9.0, 9.0, 9.0, 9.0);
    for (int i = 0; i < int(aInfo.x); ++i) {
        FrostOwn own = frostSettle(float(int(aInfo.w) >> 8 * i & 255), vAway[i]);
        for (int j = 0, n = 0; j < int(aInfo.x); ++j) {
            if (j == i) continue;
            vec3 to = s[j].xyz - s[i].xyz;
            float far = max(length(to), 1e-4), round_ = acos(clamp((far * far + s[i].w * s[i].w - s[j].w * s[j].w) / (2.0 * far * s[i].w), -1.0, 1.0));
            to /= far;
            vec3 toward = own.side - to * dot(own.side, to), nearest = to * cos(round_) + toward / max(length(toward), 1e-3) * sin(round_);
            // From the half that faces the light no tongue reaches down.
            gaps[3 * n++ + i] = -frostReach(own, nearest) + 2.0 * smoothstep(0.05, -0.50, dot(nearest, own.away));
        }
    }
    vGaps[0] = vec3(gaps[0], gaps[1], gaps[2]);
    vGaps[1] = vec3(gaps[3], gaps[4], gaps[5]);
}
"""


#: Where frosted glass that dissolves at the surface goes first: at its top, as clear glass does (operator, 27 Dec), a little sooner
#: on the side of it that looks at the sun, where it is least frozen; the bowl after that, and of the ice what lies deepest in it last.
_THAWS = """float frostLast(FrostShell shell, float down) {
    FrostOwn own = frostSettle(shell.who, shell.away);
    vec3 world = uViewToWorld * shell.from;
    float side = clamp(mix(down, 0.5 + 0.5 * frostMost(dot(world, own.low), dot(world, own.away), 0.30), 0.25), 0.0, 1.0);
    // Most of a frozen ball lies in its bowl: drawn apart, so that it goes over the whole time and not all at its end.
    float ice = smoothstep(-0.30, 0.50, own.front);
    ice *= ice * ice;                          // one that froze little is glass, and has the whole time too
    return pow(mix(side, 0.72 * side + 0.28 * smoothstep(0.0, 0.50, frostReach(own, world)), ice), 1.0 + 2.2 * ice);
}
float dissolveLast(vec3 world, float down) { return frostShare < 1.0 ? mix(frostLast(frostNext, down), frostLast(frostMine, down), frostShare) : frostLast(frostMine, down); }
"""


def frosted_vertex(vertex: str) -> str:
    """A clear bubble's own vertex stage that hands on what its row says of its ice: the way each shell is turned from the light,
    a formation's joins too."""
    alone, among = "layout(location=3) in float aLensRadius;", "layout(location=4) in vec3 aAlphas;"
    if alone in vertex:
        vertex = _put(vertex, alone, "layout(location=4) in vec4 aAway;\nflat out vec4 vAway;\n" + alone)
        return _put(vertex, "void main() {\n", "void main() {\n    vAway = aAway;\n")
    vertex = _put(vertex, among, "layout(location=6) in vec4 aAway0;\nlayout(location=7) in vec4 aAway1;\nlayout(location=8) in vec4 aAway2;\nlayout(location=9) in vec3 aJoins;\n"
                  "flat out vec4 vAway[3];\nflat out vec3 vJoins;\nflat out vec3 vGaps[2];\n" + among)
    return _put(vertex, "void main() {\n", SCENE3D_SKY_GLSL + FROST_OWN_GLSL + _GROOVES + "void main() {\n    vAway[0] = aAway0;\n    vAway[1] = aAway1;\n    vAway[2] = aAway2;\n    vJoins = aJoins;\n    frostGrooves();\n")


def frosted_glass(fragment: str) -> str:
    """A clear bubble's own fragment (a shell's or a formation's) with frost on it: its functions before the clear glass, laid
    over what shows through just before the rim's light goes on top."""
    fragment = _put(fragment, "vec4 clearGlass(vec3 rayView,", FROST_GLSL + "vec4 clearGlass(vec3 rayView,")
    # Lit Glass lays its rim and points on after the shading; on beads and specks, which take no frost, it stays as it is.
    for lit in ("litGlassLight(normalize(front - vSphere.xyz), ray, front, pixels, vExtra.x, litBlur) * coverage * vOpacity\n",
                "litGlassLight(normal, ray, point, localPixels, vInfo.z, litBlur) * coverage * opacity;\n"):
        if lit in fragment:
            fragment = _put(fragment, lit, "frostDulls >= 1.0 ? vec3(0.0) : " + lit.replace("litBlur) * ", "litBlur) * (1.0 - frostDulls) * "))
    # The smooth glass's own lights are gone from ICE_WHOLE pixels of radius on: not worked out there.
    skin = "    // Its skin, where it mirrors: what stands beside it in the frame"
    fragment = _put(fragment, skin, f"    vec3 glow = vec3(0.0), spark = vec3(0.0);\n    if (pixels < {ICE_WHOLE:.1f}) {{\n" + skin)
    fragment = _put(fragment, "    vec3 glow = edgeLight * ", "    glow = edgeLight * ")
    fragment = _put(fragment, "    vec3 spark = mix(", "    spark = mix(")
    # What lies behind the glass counts for a third under the ice, so it is read at fewer points; and a speck far brighter
    # than the water hardly counts, for the points stand far apart and it would print once under each.
    fragment = _put(fragment, "for (int i = 0; i < 48; ++i) {\n        float r_ = sqrt((float(i) + 0.5) / 48.0) * blur", "for (int i = 0; i < 20; ++i) {\n        float r_ = sqrt((float(i) + 0.5) / 20.0) * blur")
    fragment = _put(fragment, "(kept.rgb - beyond * kept.w) / 32.0", "(kept.rgb - beyond * kept.w) / 13.333")
    fragment = _put(fragment, "/ (1.0 + 2.0 * dot(c, vec3(0.3333)));\n", "/ (1.0 + 2.0 * dot(c, vec3(0.3333)) + 14.0 * pow(max(dot(c, vec3(0.3333)) - 0.6, 0.0), 2.0));\n")
    size = "    float localPixels = r / (uPixelSize * framedPixelDepth(max(-point.z, 0.1)));\n"
    if size in fragment:
        fragment = _put(fragment, size, size + _FUSED)
        formation = "vec3 clusterNormal(vec3 p, vec4 s[4]) {\n"
        fragment = _put(fragment, formation, "flat in vec4 vAway[3];\nflat in vec3 vJoins;\nflat in vec3 vGaps[2];\n" + _FUSED_SHELL + formation)
    else:
        alone = "    glassStandsAt(vSphere.xyz, vExtra.x);\n"
        fragment = _put(fragment, alone, alone + "    vec3 place_ = normalize(front - vSphere.xyz);\n    frostMine = FrostShell(floor(vExtra.x * 256.0), vAway, place_, pixels, "
                        "vec4[2](NO_JOIN, NO_JOIN), vec3[2](vec3(0.0), vec3(0.0)));\n")
        fragment = _put(fragment, "flat in vec3 vExtra;\n", "flat in vec3 vExtra;\nflat in vec4 vAway;\n")
    fragment = _put(fragment, "float dissolveLast(vec3 world, float down) { return down; }\n", _THAWS)
    if "(1.0 - frostDulls) * coverage" not in fragment:
        raise ValueError("Lit Glass is held back where the glass is iced")
    line = "    glow = glow * mix(0.6, 1.0, sqrt(glassLight)) + spark * (0.30 + 0.70 * glassLight);\n"
    return _put(fragment, line, "    }\n    frostOver(colour, alpha, glow, spark, rayView, normalView, pointView, toLight, pixels);\n" + line)


__all__ = ["FROST_BUFFERS", "FROST_COMPUTE", "FROST_COPY_COMPUTE", "FROST_GROW", "FROST_IMAGES", "FROST_LIGHT_COMPUTE", "FROST_LIGHT_COPY_COMPUTE",
           "FROST_MEMBERS", "FROST_OWN_GLSL", "FROST_PHOTONS", "FROST_PLATES_COMPUTE", "FROST_REPEATS", "FROST_SAMPLERS", "FROST_WORK", "LEVELS", "MAP_SIDE", "PHOTONS",
           "frosted_glass", "frosted_vertex"]
