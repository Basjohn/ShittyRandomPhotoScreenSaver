"""The sunlit shelf's broken front (N4.h, Canopy Cut): slabs of layered stone, each a whole body of its own.

A height field can hold no undercut and draws every upright face out into streaks, so the front is no part of the ground's
grid: each slab is a field in space (a many-sided block, its beds set back one from another, hollowed underneath, chipped
and pitted) that one compute entry finds the surface of when the habitat settles, by looking at it from outside along
rays round its edge and down on its top. The draws read the points it left. Vulkan only.
"""
from __future__ import annotations

from rendering.gl_programs import extruded_bubble_habitat as kelp

#: The buffer, its binding in the entry and in the draws, and a point's rows (place, how open it lies; its normal, the
#: ledge's height at its slab).
SLABS, SLABS_BINDING, SLAB_ROWS = "kelp_slabs", 8, 2
#: The points round a slab and from the middle of its top over its edge and down its side.
SLAB_AROUND, SLAB_RINGS = 288, 96
#: Each slab: its middle (world x and z), its half sizes, its turn; its top over the ledge, how that tips along x and z,
#: how high it stands. The front runs from the stand's crevice down to the near right.
SLAB_LIST = (
    # The ledge's own broken edge.
    ((-7.01, 2.84), (1.35, 1.25), -0.37, (0.03, 0.01, 0.040, 1.25)),
    ((-5.01, 4.79), (1.45, 1.20), -0.77, (0.05, -0.01, 0.050, 1.15)),
    ((-2.81, 6.75), (1.65, 1.25), -0.69, (0.03, -0.02, 0.045, 1.25)),
    ((-0.50, 8.90), (1.55, 1.30), -0.82, (0.04, 0.01, 0.040, 1.20)),
    ((-10.10, 2.10), (1.35, 1.15), 0.15, (-0.02, 0.02, 0.050, 1.30)),
    ((-12.60, 2.40), (1.40, 1.30), -0.20, (0.02, -0.02, 0.030, 1.30)),
    # The course under it, further out.
    ((-7.39, 4.75), (1.10, 0.85), -0.57, (-0.60, 0.04, 0.060, 1.30)),
    ((-5.11, 6.63), (1.40, 0.90), -0.89, (-0.72, 0.02, 0.060, 1.20)),
    ((-2.83, 8.72), (1.45, 0.95), -0.67, (-0.64, -0.03, 0.050, 1.20)),
    ((-11.40, 4.15), (1.20, 0.90), 0.30, (-0.52, -0.05, 0.090, 1.30)),
    # What has come loose and lies before the stand.
    ((-8.35, 5.65), (1.05, 0.80), 0.55, (-0.70, 0.05, 0.080, 1.10)),
    ((-7.13, 6.80), (0.85, 0.66), -0.52, (-1.06, -0.08, 0.110, 0.90)),
    ((-10.05, 5.35), (0.80, 0.66), 1.10, (-0.60, 0.10, -0.06, 1.00)),
    ((-4.94, 8.44), (0.85, 0.62), 0.53, (-1.22, 0.06, 0.080, 0.80)),
)


def _list() -> str:
    count = len(SLAB_LIST)
    where = ", ".join(f"vec4({a[0]:.2f}, {a[1]:.2f}, {b[0]:.2f}, {b[1]:.2f})" for a, b, _t, _l in SLAB_LIST)
    lies = ", ".join(f"vec4({a:.3f}, {b:.3f}, {c:.3f}, {d:.2f})" for _a, _b, _t, (a, b, c, d) in SLAB_LIST)
    turns = ", ".join(f"{t:.2f}" for _a, _b, t, _l in SLAB_LIST)
    return (f"const int SLABS = {count}, SLAB_AROUND = {SLAB_AROUND}, SLAB_RINGS = {SLAB_RINGS}, SLAB_ROWS = {SLAB_ROWS};\n"
            f"const vec4 SLAB_WHERE[SLABS] = vec4[SLABS]({where});\nconst vec4 SLAB_LIES[SLABS] = vec4[SLABS]({lies});\n"
            f"const float SLAB_TURN[SLABS] = float[SLABS]({turns});\n")


#: Needs ``kelpBank``, ``kelpRandom`` and the noises.
SLAB_FIELD_GLSL = _list() + """
struct Slab { vec2 at; vec2 size; mat2 turn; vec4 lies; float ground; uint key; };
Slab slabOf(int i) {
    float turn = SLAB_TURN[i] + 0.25 * (kelpRandom(uint(i) * 7u + 1u, 851u) - 0.5);
    vec4 lies = SLAB_LIES[i];
    if (i >= 6) lies.x -= 2.6 * (1.0 - min(kelp_boulders, 1.0));
    return Slab(SLAB_WHERE[i].xy, SLAB_WHERE[i].zw, mat2(cos(turn), sin(turn), -sin(turn), cos(turn)), lies, kelpBank(SLAB_WHERE[i].xy), uint(i) * 977u + 13u);
}
float slabMost(float a, float b, float k) { float m = clamp(0.5 + 0.5 * (a - b) / k, 0.0, 1.0); return mix(b, a, m) + k * m * (1.0 - m); }
// How far a point (from the slab's top middle, world axes) lies outside its upright faces and over its top, before
// anything has worn them.
vec2 slabFaces(Slab s, vec3 q) {
    vec2 p = s.turn * q.xz;
    float side = -9.0;
    for (int i = 0; i < 6; ++i) {
        float a = (float(i) + 0.55 * (kelpRandom(s.key + uint(i), 853u) - 0.5)) * 1.0471976;
        vec2 way = vec2(cos(a), sin(a));
        side = slabMost(side, dot(p, way) - length(way * s.size) * mix(0.84, 1.06, kelpRandom(s.key + uint(i), 855u)), 0.10);
    }
    return vec2(side, q.y - dot(q.xz, s.lies.yz));
}
// Less than none inside the stone.
float slabField(Slab s, vec3 q) {
    vec2 faces = slabFaces(s, q);
    vec3 p = q + vec3(s.at.x, 0.0, s.at.y);
    float seed = 0.37 * float(s.key % 61u), under = clamp(-faces.y / s.lies.w, 0.0, 1.0);
    // Its beds: each its own thickness, standing out or worn back, a dark seam washed out between two.
    float down = -faces.y * 2.3 + 0.9 * (skyFbm2(p.xz * 0.55 + seed, 2, 857u) - 0.5) + seed, bed = floor(down), f = down - bed;
    float out0 = kelpRandom(s.key + uint(int(bed) + 64), 859u), out1 = kelpRandom(s.key + uint(int(bed) + 65), 859u);
    float beds = 0.20 * (mix(out0, out1, smoothstep(0.80, 1.0, f)) - 0.45) - 0.070 * (1.0 - smoothstep(0.0, 0.08, abs(f - 0.93))) * step(0.35, kelpRandom(s.key + uint(int(bed) + 64), 861u));
    float topped = smoothstep(0.02, 0.22, under * s.lies.w);
    // Hollowed below: the water takes the softer foot first.
    float hollow = 0.42 * smoothstep(0.30, 0.95, under) * (0.45 + 1.1 * skyFbm2(p.xz * 0.8 + seed, 2, 863u));
    // Great flakes gone from its faces, then smaller ones, then the grain.
    float flakes = 0.34 * (skyFbm3(p * vec3(1.1, 1.7, 1.1) + seed, 2, 865u) - 0.5), chips = abs(2.0 * skyNoise3(p * vec3(3.1, 4.6, 3.1) + seed, 867u) - 1.0);
    float grit = 0.050 * (skyFbm3(p * 5.5, 2, 869u) - 0.5);
    float side = faces.x - topped * beds + hollow + flakes + 0.10 * (0.5 - chips) * topped + grit;
    float top = faces.y + 0.085 * (skyFbm2(p.xz * 1.3 + seed, 3, 871u) - 0.5) + 0.6 * grit;
    float d = slabMost(side, top, 0.055 + 0.10 * skyNoise2(p.xz * 1.9 + seed, 873u));
    // Pits, in clusters.
    float many = smoothstep(0.46, 0.66, skyNoise3(p * 1.4 + seed, 875u));
    if (many > 0.0) {
        vec3 g = p * 5.5;
        ivec3 home = ivec3(floor(g));
        for (int i = 0; i < 27; ++i) {
            ivec3 c = home + ivec3(i % 3, (i / 3) % 3, i / 9) - 1;
            uint key = uint(c.x + 512) * 0x8da6b343u ^ uint(c.y + 512) * 0xd8163841u ^ uint(c.z + 512) * 0xcb1ab31fu;
            vec3 at = vec3(c) + 0.5 + 0.6 * (vec3(kelpRandom(key, 877u), kelpRandom(key, 879u), kelpRandom(key, 881u)) - 0.5);
            d = slabMost(d, (many * mix(0.18, 0.46, kelpRandom(key, 883u)) - length((g - at) * vec3(1.0, 1.35, 1.0))) / 5.5, 0.022);
        }
    }
    return d;
}
"""

SLABS_MAIN = f"""
layout(std430, binding = {SLABS_BINDING}) writeonly buffer EbKelpSlabs {{ vec4 kelpSlabs[]; }};
""" + SLAB_FIELD_GLSL + """
void main() {
    int point = int(gl_GlobalInvocationID.x), ring = int(gl_GlobalInvocationID.y), which = int(gl_GlobalInvocationID.z);
    if (point >= SLAB_AROUND || ring >= SLAB_RINGS || which >= SLABS) return;
    Slab s = slabOf(which);
    float turn = 6.2831853 * float(point) / float(SLAB_AROUND);
    vec2 way = vec2(cos(turn), sin(turn));
    // Where the block's outline lies that way, then a ray to it: down on its top, turning over its lip, in at its side.
    float reach = length(s.size) * 1.5;
    for (int i = 0; i < 24; ++i) reach -= slabFaces(s, vec3(way.x * reach, -0.5, way.y * reach)).x;
    const float LIP = 0.42;
    const int TOP = 20, OVER = 30;
    float inner = max(reach - LIP, 0.2 * reach);
    float from = 1.5;
    vec3 pivot, ray;
    if (ring < TOP) {
        float r = float(ring) / float(TOP);
        pivot = vec3(way.x * inner * r, -LIP, way.y * inner * r); ray = vec3(0.0, 1.0, 0.0);
    } else {
        float over = clamp(float(ring - TOP) / float(OVER), 0.0, 1.0) * 1.5707963, fall = max(float(ring - TOP - OVER), 0.0) / float(SLAB_RINGS - 1 - TOP - OVER);
        // Under the lip the foot is hollowed far in: looked for from as deep as that.
        float deep = mix(inner, 0.25 * reach, smoothstep(0.0, 0.18, fall));
        from += inner - deep;
        pivot = vec3(way.x * deep, -LIP - (s.lies.w - LIP) * fall, way.y * deep); ray = vec3(way.x * sin(over), cos(over), way.y * sin(over));
    }
    pivot.y += dot(pivot.xz, s.lies.yz);
    float far = from, step_ = 0.0;
    vec3 q = pivot + ray * far;
    for (int i = 0; i < 110 && far > 0.0; ++i) {
        step_ = slabField(s, q);
        if (step_ < 0.0015) break;
        far -= max(0.55 * step_, 0.002);
        q = pivot + ray * max(far, 0.0);
    }
    const vec2 E = vec2(0.011, -0.011);
    vec3 n = normalize(E.xyy * slabField(s, q + E.xyy) + E.yyx * slabField(s, q + E.yyx) + E.yxy * slabField(s, q + E.yxy) + E.xxx * slabField(s, q + E.xxx) + 1e-6);
    // How open it lies: the stone's own hollows near, the other slabs and the ledge's front further out.
    float shut = 0.0;
    vec3 world = q + vec3(s.at.x, s.ground + s.lies.x, s.at.y);
    for (int i = 0; i < 6; ++i) {
        float off = 0.05 * exp2(0.62 * float(i));
        vec3 there = world + n * off;
        float room = slabField(s, q + n * off);
        for (int j = 0; j < SLABS; ++j) {
            if (j == which) continue;
            Slab o = slabOf(j);
            vec2 faces = slabFaces(o, there - vec3(o.at.x, o.ground + o.lies.x, o.at.y));
            room = min(room, max(faces.x + 0.10, max(faces.y, -faces.y - o.lies.w)));
        }
        shut += clamp(1.0 - room / off, 0.0, 1.3) * (0.30 - 0.030 * float(i));
    }
    int at = SLAB_ROWS * ((which * SLAB_RINGS + ring) * SLAB_AROUND + point);
    kelpSlabs[at] = vec4(world, clamp(1.15 - 0.80 * shut, 0.14, 1.2));
    kelpSlabs[at + 1] = vec4(n, s.ground);
}
"""

#: A draw's point: one strip a ring, closed on itself.
SLAB_POINT_GLSL = f"""
layout(std430, binding = {kelp.GROUND_BINDING}) readonly buffer EbKelpSlabs {{ vec4 kelpSlabs[]; }};
const int SLAB_AROUND = {SLAB_AROUND}, SLAB_RINGS = {SLAB_RINGS}, SLAB_ROWS = {SLAB_ROWS};
""" + """
int slabPoint(int vertex, int instance) {
    int which = instance / (SLAB_RINGS - 1), ring = instance % (SLAB_RINGS - 1) + (vertex & 1);
    return SLAB_ROWS * ((which * SLAB_RINGS + ring) * SLAB_AROUND + (vertex >> 1) % SLAB_AROUND);
}
"""


def slab_vertices() -> int:
    return 2 * (SLAB_AROUND + 1)


def slab_instances() -> int:
    return len(SLAB_LIST) * (SLAB_RINGS - 1)


def slab_bytes() -> int:
    return 16 * SLAB_ROWS * len(SLAB_LIST) * SLAB_RINGS * SLAB_AROUND


def slab_groups() -> tuple[int, int, int]:
    return -(-SLAB_AROUND // 8), -(-SLAB_RINGS // 8), len(SLAB_LIST)


__all__ = ["SLABS", "SLABS_BINDING", "SLABS_MAIN", "SLAB_POINT_GLSL", "slab_bytes", "slab_groups", "slab_instances", "slab_vertices"]
