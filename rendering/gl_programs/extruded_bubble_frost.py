"""Shell frost (N6.8): rime that grows over Extruded Bubble's glass from the side it faces and draws back in quiet.

Pure text, the core's alone (no Python program draws it). Everything slow is worked out once, when the ice is switched on, a
part a frame (``FROST_WORK``), so that no frame comes late for it:

- **the growth** (``FROST_GROW``, five entries, coarse to fine): twigs in a buffer. Every twig springs from the nearest coarser
  one at a feather's angle and bends with a stream that runs outward from the frozen side; it freezes after the place it
  springs from, the farther along the later. Branches out of branches, so no part of the rime is a cut through a noise;
- **the map** (``FROST_COMPUTE``) of the cap those twigs cover, seen from the frozen side: *when* each place freezes as part
  of a twig, how high its fibres stand, when the closed mat behind the twigs reaches it, how dense that is. The mat's time
  only ever rises outward, so its edge is one line with tongues along the stems, never a hole or an island. How frozen a
  bubble is, is one number held against these times: more frost is the same twigs grown on. Its smaller copies lie in one image;
- **the plates** of the odd bubble that is iced all round: how far the nearest seam is, and which plate it is;
- **the light** (``FROST_PHOTONS``): what a rippled wall of ice throws on the glass across from it. Some 17 million rays are
  bent by the ripples and counted where they land, red, green and blue bent a little unlike: hair-thin threads, broad ones,
  knots where they fold, warm edges.

Every bubble lays the map on by a turn (and a mirror) of its own and holds it to a front of its own, so no two show the same
rime. A program without frost runs the text it always ran: every piece here is put into a copy (``frosted_glass``), its members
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
FROST_BUFFERS = {"frost_twigs": TWIG_BYTES * sum(n * n for n in LEVELS), "frost_photons": 12 * LIGHT_SIDE * LIGHT_SIDE + 4}
FROST_IMAGES = {"frost_map": ((MAP_SIDE, MAP_SIDE), "rgba16f"), "frost_small": ((1536, 1024), "rgba16f"),
                "frost_plates": ((PLATES_SIDE, PLATES_SIDE), "rgba16f"), "frost_light": ((LIGHT_SIDE, LIGHT_SIDE), "rgba16f"),
                "frost_light_mid": ((LIGHT_SIDE // 4, LIGHT_SIDE // 4), "rgba16f")}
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
const float NEVER = 90.0, ORIGIN = {-LEVEL_STEP * LEVELS[0] / 2.0};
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
                if (cost < best) { best = cost; a = p; sprung = way; starts = mix(ways.z, ways.w, t); }
            }
        }
    }
    if (best > 1e8) return;
    vec2 v = b - a;
    float d = length(v), few = chance2(cell, LEVEL, 5u);
    // The farther along the later; a few run on ahead of the rest.
    ends = starts + d * (few > 0.86 ? 0.55 : mix(0.95, 1.7, few));
    v /= d;
    from = normalize(mix(sprung, v, 0.72));
    to = normalize(v + 0.50 * stream + 0.55 * (chance2(cell, LEVEL, 6u) - 0.5) * vec2(-v.y, v.x));
""") + """
    twigs[at] = vec4(a, b);
    twigs[at + 1] = vec4(atan(from.y, from.x), atan(to.y, to.x), starts, max(ends, starts + 0.01));
}
"""


#: The entries that grow the twigs, in order.
FROST_GROW = tuple(_grow(level) for level in range(len(LEVELS)))

FROST_COMPUTE = """#version 460 core
layout(local_size_x = 8, local_size_y = 8) in;
layout(std430, binding = 9) readonly buffer FrostTwigs { vec4 twigs[]; };
layout(rgba16f, binding = 10) uniform writeonly image2D uFrostMapOut;
""" + _work("frost_map") + _TWIG_GLSL + """
// Half a twig's width where it springs (radians of the glass), how high it stands, how finely its bend is walked.
const float WIDE[LEVELS] = float[LEVELS](0.0028, 0.0024, 0.0021, 0.0019, 0.0018), HIGH[LEVELS] = float[LEVELS](0.60, 0.60, 0.58, 0.54, 0.46);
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
// Long fine fibres that lie along the stream: a fine noise drawn out along it.
float silk(vec2 p, vec2 way, float fine, uint salt) {
    float sum = 0.0, all_ = 0.0;
    for (int k = -7; k <= 7; ++k) {
        float weight = 1.0 - abs(float(k)) / 8.0;
        sum += weight * skyNoise2((p + way * float(k) * 0.0085) * fine + 300.0, salt);
        all_ += weight;
    }
    return smoothstep(0.40, 0.64, sum / all_);
}
void place(ivec2 texel) {
    vec2 p = ((vec2(texel) + 0.5) / vec2(imageSize(uFrostMapOut)) * 2.0 - 1.0) * CAP_FLAT;
    float far = length(p);
    if (far > 1.02 * CAP_FLAT) { imageStore(uFrostMapOut, texel, vec4(9.0, 0.0, 9.0, 0.5)); return; }
    // The plane draws the ball longer round it and shorter outward: distances are taken on the ball.
    float draws = sqrt(max(1.0 - 0.25 * far * far, 0.05));
    vec2 out_ = p / max(far, 1e-4), round_ = vec2(-out_.y, out_.x);
    vec3 n = capWay(p);
    // Nothing that grew is quite smooth.
    vec2 w = p + 0.0060 * (vec2(skyNoise3(n * 34.0, 411u), skyNoise3(n * 34.0, 413u)) - 0.5) + 0.0018 * (vec2(skyNoise3(n * 120.0, 415u), skyNoise3(n * 120.0, 417u)) - 0.5);
    float when = 9.0, bare = 1.0, gap = 1.0;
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
                float d = length(vec2(dot(off, out_) / draws, dot(off, round_) * draws)), wide = WIDE[l] * mix(1.0, 0.42, along), across = d / wide;
                // Its middle first, its sides after: a young twig is thin.
                when = min(when, mix(ways.z, ways.w, along) + 0.170 * across * across);
                high = max(high, 1.0 - across * across / 2.6);
                if (l <= 2) gap = min(gap, d);
                before = next;
            }
            bare *= 1.0 - HIGH[l] * high;
        }
    }
    vec2 stream = streamAt(p);
    float turns = 0.45 + 0.5 * (skyNoise3(n * 7.0, 425u) - 0.5), one = silk(w, mat2(cos(turns), sin(turns), -sin(turns), cos(turns)) * stream, 68.0, 427u),
          two = silk(w, mat2(cos(turns), -sin(turns), sin(turns), cos(turns)) * stream, 150.0, 429u);
    bare *= (1.0 - 0.24 * one) * (1.0 - 0.20 * two);
    // Its fibres end a little unevenly at the edge: a fringe.
    float front = frontAt(p), mat_ = front + 0.170 + 0.90 * min(gap, 0.11) - 0.030 * one - 0.015 * two, runs = atan(stream.y, stream.x);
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
        when = min(when, frontAt(at) + 0.250 + 0.55 * star.y + 0.05 * (1.0 - star.x));
    }
    mat_ -= 0.060 * (1.0 - bare);
    float dense = smoothstep(0.26, 0.72, 0.62 * skyNoise3(n * 3.0 + 41.0, 421u) + 0.38 * skyNoise3(n * 8.0 + 43.0, 423u));
    imageStore(uFrostMapOut, texel, vec4(min(when, mat_), 1.0 - bare, mat_, dense));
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
""" + _work("frost_copies") + f"const ivec3 COPIES[{len(SMALL_COPIES)}] = ivec3[]({', '.join(f'ivec3({x}, {y}, {side})' for x, y, side in SMALL_COPIES)});\n" + """
void main() {
    ivec2 texel = ivec2(gl_GlobalInvocationID.xy), due = dueParts();
    if (due.x >= due.y) return;
    vec4 sum = vec4(9.0, 0.0, 9.0, 0.5);
    for (int i = 0; i < COPIES.length(); ++i) {
        ivec2 own = texel - COPIES[i].xy;
        if (any(lessThan(own, ivec2(0))) || any(greaterThanEqual(own, ivec2(COPIES[i].z)))) continue;
        int each = 2 << i;
        sum = vec4(0.0);
        for (int y = 0; y < each; ++y) for (int x = 0; x < each; ++x) sum += imageLoad(uFrostMapIn, own * each + ivec2(x, y));
        sum /= float(each * each);
    }
    imageStore(uFrostSmallOut, texel, sum);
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
#: loud the highs are, how far the sparkle has run) and how far the frost has come into sight since it came on; how much of the glass is frozen in quiet and when loud, how unlike the bubbles
#: are; the side it comes from (world) and how much it sparkles; its colour.
FROST_MEMBERS = ("vec4 ice_now;", "vec4 frost_share;", "vec4 frost_side;", "vec4 frost_colour;")

#: From this radius in pixels on, iced glass shows nothing of the smooth glass's own lights.
ICE_WHOLE = 12.0

FROST_GLSL = (_PLACE_GLSL + f"const float ICE_WHOLE = {ICE_WHOLE:.1f};\n" + "".join(f"layout(binding = {binding}) uniform sampler2D {sampler};\n" for sampler, binding in FROST_SAMPLERS.values())
              + f"const float FROST_TEXELS = {MAP_SIDE / (2.0 * CAP_FLAT):.1f}, SMALL_WIDE = 1536.0, SMALL_HIGH = 1024.0;      // the finest map's texels in a radian of glass\n"
              + f"const vec3 SMALL[{len(SMALL_COPIES)}] = vec3[]({', '.join(f'vec3({x}.0, {y}.0, {side}.0)' for x, y, side in SMALL_COPIES)});\n" + """
// Rime from its hollows to its ridges, and the light that gathers in ice.
const vec3 RIME_DEEP = vec3(0.090, 0.190, 0.275), RIME_MID = vec3(0.680, 0.820, 0.930), RIME_PALE = vec3(1.780, 1.890, 1.980);
const vec3 RIME_CYAN = vec3(0.13, 0.64, 0.90), RIME_TEAL = vec3(0.13, 0.70, 0.86), RIME_WARM = vec3(1.0, 0.955, 0.885);
float frostChance(float seed, float n) { return skyLattice2(ivec2(int(seed * 8192.0 + 0.5), int(n)), 347u); }
// What a bubble's frost is its own in: how the map lies on it, the side it grows from, how far its front has come (radians from
// that side's middle), and whether it is one of the few iced all round in plates.
// Who the bubble is (a 256th of its seed), and how much of what is its own shows: two bubbles that meet each wear their own rime,
// which draws back as they draw together, and then one sheet grows over both (``frostShell``: which of them this is, for the light
// in it).
float frostWho = 0.0, frostShows = 1.0, frostShell = 0.0;
// On a fused formation: the way from its middle to this place (view) and how far that is in pixels, so that the sheet runs over
// all its shells (none on a single ball: its normal); the way its shells lie (world); and 1 in the groove between two of them,
// where the surface turns many times faster than a ball's and the glass's own lines would be finer than a pixel.
vec3 frostFrom = vec3(0.0), frostAlong = vec3(0.0);
float frostSpan = 0.0, frostGroove = 0.0;
struct FrostOwn { mat3 turn; vec3 side; float front; float salt; float plates; };
FrostOwn frostSettle(float seed) {
    FrostOwn own;
    own.salt = 40.0 * frostChance(seed, 9.0);
    vec3 lean = vec3(frostChance(seed, 4.0), frostChance(seed, 5.0), frostChance(seed, 6.0)) - 0.5;
    // Mostly to its side, and rather toward where the scene is looked at from: a cap is seldom turned away.
    lean.z = 0.5 * lean.z + 0.20;
    own.side = frost_side.xyz + 1.05 * lean;
    // The sheet comes over a formation from its side, across the joins, never down to one of them.
    if (dot(frostAlong, frostAlong) > 0.0) {
        vec3 beside = frost_side.xyz - dot(frost_side.xyz, frostAlong) * frostAlong + 0.10 * normalize(cross(frostAlong, vec3(0.31, 0.27, 0.91)));
        lean.z -= 0.30;
        own.side = normalize(beside) + 0.60 * (lean - dot(lean, frostAlong) * frostAlong);
    }
    own.side = normalize(own.side);
    vec3 u = normalize(cross(own.side, abs(own.side.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0))), v = cross(own.side, u);
    float a = 6.2831853 * frostChance(seed, 1.0), mirror = frostChance(seed, 2.0) < 0.5 ? -1.0 : 1.0;
    own.turn = transpose(mat3(u * cos(a) + v * sin(a), (v * cos(a) - u * sin(a)) * mirror, own.side));
    // None at 0; a cap of a quarter to two fifths of the ball from the middle on; at 1 it nears the ball's middle, never closed.
    float level = clamp(mix(frost_share.x, frost_share.y, ice_now.x), 0.0, 1.0), unlike = frost_share.z * (frostChance(seed, 7.0) - 0.5) * 2.0 * level * (1.0 - level);
    float frozen = clamp(level + unlike, 0.0, 1.0);
    own.front = mix(-0.60, -0.36 + (4.30 - 2.30 * frozen) * frozen, ice_now.w * frostShows);
    own.plates = step(0.90, frostChance(seed, 8.0));
    return own;
}
float frostFront(FrostOwn own, vec3 world) {
    // Bays and tongues, every bubble's its own.
    return own.front + 0.95 * (skyNoise3(world * 1.5 + own.salt, 301u) - 0.5) + 0.32 * (skyNoise3(world * 3.4 + own.salt, 303u) - 0.5)
                     + 0.07 * (skyNoise3(world * 8.5 + own.salt, 305u) - 0.5);
}
vec4 smallCopy(vec2 flat_, int i) {
    vec3 at = SMALL[i];
    return textureLod(uFrostSmall, (at.xy + clamp(flat_ * at.z, vec2(0.5), vec2(at.z - 0.5))) / vec2(SMALL_WIDE, SMALL_HIGH), 0.0);
}
// The map at a place: (when it freezes, how high its fibres stand, when the mat reaches it, how dense that is).
vec4 frostMap(vec3 m, float level) {
    vec2 flat_ = capPlace(m) / (2.0 * CAP_FLAT) + 0.5;
    int i = int(level);
    float part = fract(level);
    vec4 finer = i == 0 ? textureLod(uFrostMap, flat_, 0.0) : smallCopy(flat_, min(i - 1, 4));
    return part > 0.0 ? mix(finer, smallCopy(flat_, min(i, 4)), part) : finer;
}
float frostLevel(float foot) { return clamp(log2(max(foot * FROST_TEXELS, 1.0)) + 0.05, 0.0, 4.99); }
// How high the rime stands where the front has come to ``front``: the mat with a raised edge, its fibres on it.
float frostHigh(vec4 map_, float front) {
    float old = front - map_.z, mat_ = smoothstep(0.0, 0.05, old), lip = (old - 0.035) / 0.050;
    return mat_ * (0.22 + 0.30 * exp(-lip * lip)) + smoothstep(0.0, 0.05, front - map_.x) * 0.42 * map_.y;
}
// The light the ice throws on the glass (``FROST_PHOTONS``), 1 on the whole.
vec3 frostLight(vec2 at, float level) {
    return level <= 0.0 ? textureLod(uFrostLight, at, 0.0).rgb
         : level >= 1.0 ? textureLod(uFrostLightMid, at, 0.0).rgb : mix(textureLod(uFrostLight, at, 0.0).rgb, textureLod(uFrostLightMid, at, 0.0).rgb, level);
}
// The threads of light on the far wall: a patch low on the side away from the light, a smaller one under the glint. Two sheets
// of the thrown light drift across each other, so a thread runs from bright to nothing and never closes a ring.
vec3 iceThreads(FrostOwn own, vec2 at, float r, vec2 lead, vec2 sunny, vec3 power, vec3 water, float pixels) {
    float fits = smoothstep(9.0, 26.0, pixels) * ice_now.w, net = smoothstep(42.0, 96.0, pixels);
    if (fits <= 0.0 || r > 0.975) return vec3(0.0);
    vec2 low = vec2(dot(at, lead), dot(at, vec2(-lead.y, lead.x))), high = vec2(dot(at, sunny), dot(at, vec2(-sunny.y, sunny.x)));
    float bend = atan(low.y, low.x + 0.12), over = atan(high.y, high.x);
    float one = exp(-pow((r - 0.62) / 0.255, 2.0)) * exp(-pow(bend / 0.78, 2.0)), two = 0.70 * exp(-pow((r - 0.70) / 0.115, 2.0)) * exp(-pow((over + 0.10) / 0.36, 2.0));
    float lies = (one + two) * smoothstep(0.975, 0.90, r);
    if (lies < 0.01) return vec3(0.0);
    // The wall bends away toward the outline: the net is drawn finer there. A small bubble shows fewer, broader threads.
    float scale = mix(0.38, 0.62, smoothstep(60.0, 620.0, pixels)), slow = 0.010 * ice_now.z, level = 0.26 + 0.5 * log2(max(scale * 1024.0 / pixels, 1.0));
    vec2 q = at * (1.0 + 0.95 * r * r * r) * scale + own.salt * vec2(0.37, 0.61) + frostShell * vec2(0.43, 0.29) + slow * vec2(0.8, 0.5);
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
    float angle = atan(at.y, at.x), edge = (1.0 - r) * pixels, fine = clamp(0.0042 * pixels, 0.60, 2.4), broken = edge < 0.13 * pixels + 8.0 ? mix(0.5, glassAround(vec2(angle * 3.8197186 + 40.0, seed * 37.0), angle, 24.0, 113u), frostShows) : 0.5, small = 1.0 - smoothstep(60.0, 220.0, pixels);
    float leads = 0.5 + 0.5 * cos(angle - atan(lead.y, lead.x)), suns = 0.5 + 0.5 * cos(angle - atan(sunny.y, sunny.x)), soft = (0.75 + glassSoft) / max(pixels, 1.0);
    float low = leads * leads * leads, high = suns * suns * suns * suns, line = exp(-pow((edge - 1.1 * fine) / fine, 2.0));
    vec3 light = vec3(0.80, 0.93, 1.0) * line * (0.15 + 0.30 * small + 0.60 * broken * broken + 0.75 * low * smoothstep(0.25, 0.75, broken) + 0.55 * high) * (1.0 + 0.80 * small * (low + high));
    // The wall's inner side: pieces of a second, softer line a little way in, as thick glass shows it, never a whole ring.
    light += vec3(0.52, 0.78, 1.0) * exp(-pow((edge - 0.055 * pixels - fine) / (min(0.016 * pixels, 5.0) + 0.7), 2.0)) * smoothstep(9.0, 20.0, pixels) * (1.0 - 0.55 * smoothstep(200.0, 600.0, pixels)) * (0.05 + 0.10 * small + 0.34 * low + 0.24 * high) * 0.2 * smoothstep(0.40, 0.80, broken);
    if (r > 0.76 && pixels > 9.0) {
        // The wall's streaks: light drawn long round the glass, many and thin, broken, gathering low on the side away from the light.
        float sways = 0.030 * (glassAround(vec2(angle * 0.6366198 + 40.0, seed * 53.0), angle, 4.0, 115u) - 0.5), across = r + sways, many = min(96.0, 0.20 * pixels), where_ = (0.07 + 1.10 * low + 0.50 * high) * mix(0.35, 1.0, smoothstep(0.84, 0.96, r)) * frostShows;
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
        light += smoothstep(8.0, 20.0, pixels) * (1.0 + 0.5 * small) * (vec3(1.0, 0.985, 0.95) * 1.9 * exp(-blaze * blaze) * mix(0.5, smoothstep(0.30, 0.72, uneven_), frostShows) + vec3(0.50, 0.80, 1.0) * 0.20 * exp(-0.45 * blaze * blaze));
    }
    // The light itself in the wall: a hot heart drawn along it in fine streaks, warm where it fades, in a wide, soft, pale glare.
    vec2 q = vec2(dot(at, sunny), dot(at, vec2(-sunny.y, sunny.x)));
    float along = atan(q.y, q.x) - 0.03, out_ = r - 0.895 + 0.03 * along * along, streaks = min(64.0, 0.22 * pixels);
    float core = length(vec2(out_ / (0.02 + soft), along / (0.34 + 1.2 * soft))), warm = length(vec2(out_ / 0.070, along / (0.34 + 0.14))), far_ = length(vec2(out_ / 0.20, along / 0.66));
    if (far_ < 2.8) {
        float ragged = core < 3.4 ? mix(0.5, 0.6 * skyNoise2(vec2(along * 7.0 + seed * 50.0, r * streaks + 3.0 * along), 123u) + 0.4 * skyNoise2(vec2(along * 17.0 + seed * 90.0, r * streaks * 2.1 + 5.0 * along), 127u), frostShows) : 0.5;
        core = max(core + 1.8 * (0.5 - ragged), 0.0);
        light += min(uSparkle, 1.5) * smoothstep(5.0, 14.0, pixels) * grain * (1.0 + 0.90 * small) * (vec3(1.0, 0.975, 0.93) * 4.2 * exp(-1.5 * core * core)
               + vec3(1.0, 0.86, 0.66) * 0.62 * exp(-warm * warm) + vec3(0.66, 0.89, 1.0) * 0.20 * exp(-far_ * far_));
    }
    // Small glints round the rim, most toward the light and across from it; the highs wake them a little. A small bubble keeps
    // only the stronger ones: nine alike would stand round it as a row of beads.
    if (r > 0.80 && pixels > 12.0 && frostShows > 0.0) for (int i = 0; i < 9; ++i) {
        float n = float(i), where_ = 6.2831853 * fract(seed * 31.7 + n * 0.618034 + 0.13 * n * n), size = fract(seed * 83.0 + n * 0.754877), at_ = 0.905 + 0.070 * fract(seed * 47.0 + n * 0.569840);
        vec2 to = vec2(cos(where_), sin(where_)), v = vec2(dot(at, to) - at_, dot(at, vec2(-to.y, to.x)));
        float likes = 0.16 + 0.84 * max(pow(0.5 + 0.5 * dot(to, sunny), 2.0), pow(0.5 + 0.5 * dot(to, lead), 3.0)), wakes = 0.5 + 0.5 * sin(6.2831853 * (size * 5.0 + ice_now.z * (0.4 + size)));
        float dot_ = length(v / vec2(0.0055 + 0.55 / pixels, mix(0.010, 0.034, size * size) + 0.65 / pixels)), ring_ = length(v) / (0.030 + 1.2 / pixels);
        light += mix(RIME_WARM, vec3(0.80, 0.93, 1.0), step(0.6, fract(n * 0.38 + seed * 9.0))) * likes * frostShows * min(uSparkle, 1.5) * (0.35 + 0.65 * size) * (0.72 + 0.45 * wakes * ice_now.y)
               * (1.0 + 0.6 * small) * (1.0 - small * (1.0 - smoothstep(0.35, 0.90, size))) * (3.2 * exp(-dot_ * dot_) + 0.24 * exp(-ring_ * ring_));
    }
    return light * power;
}
const vec3 LIGHT_OF = vec3(0.30, 0.50, 0.20);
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
float frostDulls = 0.0;          // how much of Lit Glass's own rim and points the ice takes: ``frostOver`` says it
// The ice over the glass: darker clear glass, the light in it, the rime over that, and the glass's own lights over all. ``glow`` and
// ``spark`` are what the clear glass would have shown; iced glass has its own.
void frostOver(inout vec3 colour, inout float alpha, inout vec3 glow, inout vec3 spark, vec3 rayView, vec3 normalView, vec3 pointView, vec3 toLight,
               float pixels) {
    float seed = fract((frostWho + 0.5) / 256.0 * 17.31);
    FrostOwn own = frostSettle(seed);
    float facing = clamp(dot(normalView, -rayView), 0.0, 1.0), r = sqrt(max(1.0 - facing * facing, 0.0)), foot = 1.0 / (max(frostSpan > 0.0 ? frostSpan : pixels, 1.0) * mix(0.16, 1.0, sqrt(facing)));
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
    vec3 from = frostSpan > 0.0 ? frostFrom : normalView, across_ = normalize(from + 2.0 * max(dot(from, -rayView), 0.0) * rayView), world = uViewToWorld * across_, m = own.turn * world;
    // The far wall's rime, seen through the glass: paler than the water behind it, as whatever scatters light is.
    if (own.plates < 1.0 && m.z > cos(CAP)) {
        vec4 far_ = frostMap(m, min(level + 0.9, 4.99));
        float front = frostFront(own, world), there_ = smoothstep(0.0, 0.40, front - far_.x) * (0.40 + 0.60 * far_.y);
        vec3 pale = glassHaze(mix(RIME_DEEP, RIME_MID, 0.45 + 0.45 * far_.y) * white * lit, pointView);
        colour += 0.24 * there_ * whole * smoothstep(0.10, 0.5, facing) * max(pale - colour, 0.22 * colour);
    }
    vec3 ours = iceThreads(own, at, r, lead, sunny, power, water, pixels) * frostShows, body = vec3(0.0);
    float cover = 0.0;
    float grain = 1.0;
    world = uViewToWorld * from; m = own.turn * world;
    float round_ = dot(normalView, toLight);
    if (own.plates > 0.0) {
        // Clear ice in plates: nearly clear in the middle, clouded here and there, white and thick toward the outline; its seams come
        // and go, each plate leans its own way and one or two of them flash.
        vec3 bends = normalize(m + 0.110 * (vec3(skyNoise3(m * 4.0 + own.salt, 317u), skyNoise3(m * 4.0 + own.salt, 319u), skyNoise3(m * 4.0 + own.salt, 321u)) - 0.5));
        vec4 plate = textureLod(uFrostPlates, frostPlace(bends.z < 0.0 ? -bends : bends), 0.0);
        float grown = smoothstep(0.05, 1.5, own.front + 0.35 - 0.45 * plate.y), seam = abs(plate.x), thin = max(0.0026, 0.62 * foot), rim = 1.0 - facing;
        // Where three plates meet the ice is thick: a few of those corners shine.
        float comes = skyNoise3(m * 3.6 + own.salt, 315u), corner = smoothstep(-0.0008, -0.0026, plate.x) * smoothstep(0.52, 0.70, comes);
        plate.yzw = mix(vec3(0.5), plate.yzw, smoothstep(0.0, 0.004 + 2.0 * foot, seam));
        vec3 tilt = normalize(normalView + 0.85 * ((plate.yzw - 0.5) * own.turn) * uViewToWorld);
        float here_ = smoothstep(-0.36, 0.20, m.z);
        vec4 fur = here_ >= 1.0 ? frostMap(m, level) : here_ <= 0.0 ? frostMap(-m, level) : mix(frostMap(-m, level), frostMap(m, level), here_);
        // Cloudy facets beside clear ones, each cloud thickest at one side of its plate.
        float cloud = 0.60 * skyNoise3(m * 2.3 + own.salt, 311u) + 0.34 * skyNoise3(m * 6.5 + own.salt, 313u) + 0.10 * (plate.z - 0.5) + 0.12 * dot(tilt - normalView, vec3(-0.5, 0.7, 0.2)) + 0.16 * fur.w + 0.12 * fur.y;
        // A seam shows from one side only, comes and goes, and is never drawn all round a plate.
        float line = exp(-seam * seam / (thin * thin)) * smoothstep(0.48, 0.72, comes) * smoothstep(0.36, 0.70, skyNoise3(m * 5.0 + own.salt, 323u)) * (1.0 - 0.85 * frostGroove), near_ = exp(-seam / 0.060) * (0.30 + 0.70 * fur.y) * smoothstep(0.35, 0.65, plate.w) * smoothstep(0.30, 0.65, comes);
        cloud = smoothstep(0.36, 1.00, cloud);
        float day = 0.5 + 0.5 * dot(tilt, toLight), flash = pow(max(dot(tilt, normalize(toLight - rayView)), 0.0), 40.0);
        float needle = smoothstep(0.44, 1.06, fur.y), crest = smoothstep(0.86 - 0.09 * level, 1.02 - 0.09 * level, fur.y);
        float tone = 0.05 + 0.24 * day * day * (0.85 + 0.30 * plate.z) + 0.24 * cloud + 0.42 * needle * (0.4 + 0.6 * cloud) + 0.42 * crest * (0.3 + 0.7 * cloud)
                   + 0.20 * near_ + 0.34 * line + 0.62 * rim * rim;
        tone = clamp(tone * (0.55 + 0.60 * smoothstep(-0.8, 0.8, round_)), 0.0, 1.0);
        body = (tone < 0.5 ? mix(RIME_DEEP, RIME_MID, tone * 2.0) : mix(RIME_MID, RIME_PALE, tone * 2.0 - 1.0)) * white * lit + power * (0.16 * flash * (0.4 + fur.y) + 2.2 * corner);
        cover = grown * clamp(0.10 + 0.07 * plate.z * day + 0.62 * cloud + 0.26 * near_ + 0.36 * line + 0.76 * rim * sqrt(rim) + 0.12 * flash + corner, 0.0, 0.92);
        grain = mix(1.0, 0.45 + 0.9 * plate.z, cover);
    } else if (m.z > cos(CAP)) {
        vec4 here = frostMap(m, level);
        float front = frostFront(own, world), step_ = max(1.05 * foot, 1.0 / FROST_TEXELS);
        if (front > here.x - 0.02) {
            vec3 one, two;
            frostAxes(m, one, two);
            vec4 beside = frostMap(normalize(m + one * step_), level), above = frostMap(normalize(m + two * step_), level);
            // A branch is a thin, faint needle at its tip and thickens behind it. Seen from farther off, where one is finer than a
            // pixel, the same place fades in over as long a way as its branches are uneven.
            float a_pixel = foot / step_, soft = clamp(1.10 * a_pixel * length(vec2(beside.x, above.x) - here.x), 0.010, 0.30) + 0.022 * level * level;
            float young = front - here.x, old = front - here.z, twig = smoothstep(0.0, 2.0 * soft, young), reaches = smoothstep(0.0, 0.30, young);
            // The mat closes soon behind them, so that the twigs stand free at the edge alone; here and there it is thin.
            float mat_ = smoothstep(0.0, 0.15 + 0.03 * level, old), thin_ = smoothstep(0.24, 0.66, skyNoise3(world * mix(1.8, 3.8, frostChance(seed, 11.0)) + own.salt + 7.0, 307u));
            float high = frostHigh(here, front);
            vec3 slope = ((one * (frostHigh(beside, front) - high) + two * (frostHigh(above, front) - high)) * own.turn) * uViewToWorld * (0.0100 / step_);
            vec3 rough = normalize(normalView - slope);
            // Lit from the light's side.
            float day = 0.5 + 0.5 * dot(rough, toLight), bright = (0.52 + 1.00 * smoothstep(-0.35, 0.85, round_)) * (0.62 + 0.62 * day * day);
            // Ice first: a smooth ground in the water's blue, cloudy and thinner in places. On it stand few needles, white along
            // their crests, brightest where the rime is young: at its edge. Small bubbles show no needle, so their ground is paler.
            float cloud = smoothstep(0.10, 0.90, 0.62 * here.w + 0.38 * thin_), verge = exp(-max(old, 0.0) / 0.17), aged = smoothstep(0.08, 0.60, old);
            float fibre = smoothstep(0.56 - 0.06 * level, 1.1 - 0.09 * level, here.y), crest = smoothstep(0.86 - 0.09 * level, 1.02 - 0.09 * level, here.y);
            float mats = 0.14 + 0.52 * cloud + 0.10 * here.y + fibre * (0.34 + 0.50 * cloud + 0.6 * verge) + 3.2 * crest * (0.35 + 0.65 * max(verge, cloud))
                       + 0.15 * (0.4 + 0.6 * cloud) * (1.0 - smoothstep(60.0, 260.0, pixels));
            float tone = 1.0 - exp(-1.16 * mix(0.30 + 0.62 * here.y, mats, smoothstep(0.0, 0.5, mat_)) * bright);
            body = (tone < 0.5 ? mix(RIME_DEEP, RIME_MID, tone * 2.0) : mix(RIME_MID, RIME_PALE, tone * 2.0 - 1.0)) * white * lit * (1.12 - 0.12 * smoothstep(60.0, 260.0, pixels));
            float gloss = pow(max(dot(rough, normalize(toLight - rayView)), 0.0), 34.0);
            body += power * gloss * 0.16 * (0.3 + here.y);
            // Grains that catch the light, a few at a time; the highs wake more of them.
            vec2 cell = capPlace(m) * FROST_TEXELS * 0.62;
            float speck_ = skyLattice2(ivec2(floor(cell)), 331u), own_ = skyLattice2(ivec2(floor(cell)), 337u);
            vec2 off = fract(cell) - 0.5;
            float wakes = 0.5 + 0.5 * sin(6.2831853 * (own_ * 7.0 + ice_now.z * (0.5 + own_)));
            body += power * step(0.988, speck_) * exp(-dot(off, off) * 14.0) * here.y * (1.0 - smoothstep(0.0, 1.2, level)) * frost_side.w * wakes * wakes * (0.25 + 1.4 * ice_now.y);
            float dense = clamp((0.6 + 0.14 * aged + 0.20 * cloud + 0.42 * fibre) * mix(0.60, 1.0, thin_), 0.0, 0.95);
            cover = 1.0 - (1.0 - mix(0.18, 0.86, reaches) * mix(0.62, 1.0, thin_) * twig * smoothstep(0.22, 0.22 + 0.45, here.y)) * (1.0 - mat_ * dense);
            cover = 1.0 - pow(1.0 - min(cover, 0.995), 1.0 / max(facing, 0.55));
            grain = mix(1.0, 0.22 + 1.25 * here.y, cover);
        }
    }
    // Seen edge on the wall is clear glass before it is rime: a thin rim of it runs on over the frozen side.
    cover *= whole * (1.0 - 0.72 * smoothstep(0.962, 0.990, r) * (1.0 - frostGroove));
    body = glassHaze(body, pointView);
    float kept = (1.0 - cover) * alpha, all_ = kept + cover;
    colour = (colour * kept + body * cover) / max(all_, 1e-3);
    alpha = all_;
    // Under the rime the threads are gone; the glass's outline, its streaks and its glint lie over it, but none in a groove.
    ours = ours * (1.0 - cover) * (1.0 - cover) + iceGlass(at, r, lead, sunny, power, pixels, seed, grain) * mix(1.0, 0.90, cover);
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


#: What a formation tells its frost: whose rime the shell at this place wears (its own until the shells have drawn together,
#: which the simulation does in about a second, then the formation's), and where two of its shells run into each other.
_FUSED = """    int shell = 0;
    float gapA = 1e9, gapB = 1e9, tie = 9.0, widest = 0.0;
    for (int i = 0; i < 3; ++i) {
        if (i >= int(vInfo.x)) break;
        float gap = length(point - s[i].xyz) - s[i].w;
        if (gap < gapA) { gapB = gapA; gapA = gap; shell = i; } else gapB = min(gapB, gap);
    }
    for (int i = 0; i < 3; ++i) {
        if (i >= int(vInfo.x)) break;
        for (int j = 0; j < i; ++j) {
            vec3 apart = s[i].xyz - s[j].xyz;
            float long_ = length(apart);
            if (i == shell || j == shell) tie = min(tie, long_ / max(s[i].w + s[j].w, 1e-4));
            if (long_ > widest) { widest = long_; frostAlong = uViewToWorld * (apart / max(long_, 1e-4)); }
        }
    }
    // They draw together fast at first and slower as they close: how long that has gone on, 0 to 1, from how near they are.
    float joined = log(1.0 - 0.887 * clamp((0.985 - tie) / 0.235, 0.0, 1.0)) / -2.18, depth_ = uPixelSize * framedPixelDepth(max(-point.z, 0.1));
    frostShows = min(abs(2.0 * joined - 1.0), 1.0);
    if (joined < 0.5) {
        frostFrom = normalize(point - s[shell].xyz);
        frostSpan = s[shell].w / depth_;
        frostAlong = vec3(0.0);
    } else {
        frostFrom = normalize(point - bound.xyz);
        frostSpan = length(point - bound.xyz) / depth_;
        frostShell = float(shell);
        shell = 0;
    }
    frostWho = float(int(vInfo.w) >> 8 * shell & 255);      // a byte a member (``cluster_instances``)
    if (gapB - gapA < vInfo.y) {
        float plane = min(dot(normal, point), -0.04 * length(point));
        vec3 rx = normalize(ray + vec3(uPixelSize, 0.0, 0.0) * -ray.z), ry = normalize(ray + vec3(0.0, uPixelSize, 0.0) * -ray.z);
        vec3 middle = clusterNormal(point, s);
        float turns = max(length(clusterNormal(rx * (plane / min(dot(normal, rx), -0.04)), s) - middle), length(clusterNormal(ry * (plane / min(dot(normal, ry), -0.04)), s) - middle));
        frostGroove = smoothstep(1.7, 3.6, turns * localPixels * max(dot(normal, -ray), 0.12));
    }
"""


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
    else:
        alone = "    glassStandsAt(vSphere.xyz, vExtra.x);\n"
        fragment = _put(fragment, alone, alone + "    frostWho = floor(vExtra.x * 256.0);\n")
    if "(1.0 - frostDulls) * coverage" not in fragment:
        raise ValueError("Lit Glass is held back where the glass is iced")
    line = "    glow = glow * mix(0.6, 1.0, sqrt(glassLight)) + spark * (0.30 + 0.70 * glassLight);\n"
    return _put(fragment, line, "    }\n    frostOver(colour, alpha, glow, spark, rayView, normalView, pointView, toLight, pixels);\n" + line)


__all__ = ["FROST_BUFFERS", "FROST_COMPUTE", "FROST_COPY_COMPUTE", "FROST_GROW", "FROST_IMAGES", "FROST_LIGHT_COMPUTE", "FROST_LIGHT_COPY_COMPUTE",
           "FROST_MEMBERS", "FROST_PHOTONS", "FROST_PLATES_COMPUTE", "FROST_REPEATS", "FROST_SAMPLERS", "FROST_WORK", "LEVELS", "MAP_SIDE", "PHOTONS",
           "frosted_glass"]
