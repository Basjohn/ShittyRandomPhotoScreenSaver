"""The shader text of smoke as moving sheets (N6.3; ``core/smoke_sheets.py`` holds its numbers and its clock).

``source_text``: where each wick is now, over the mode's own ``bool smokeWick(int wick, float u, inout vec4 ride, out
vec3 place, out vec3 light)`` (false where nothing smokes now: then only ``place.x`` counts; ``ride``: what it keeps of a wick from frame to frame in xy, its serial in w), beside where it was at the last step, and where each whirl was let go. ``carry_text``: every line of points one
frame on: born on its wick, or carried by the air. ``vertex_text`` and ``SHEET_GLSL``: the lines as sheets, each pixel
seeing the smoke a piece of sheet was born with over the area it covers now, so stretched smoke thins and a fold seen
edge-on burns, with no rule for either."""
from __future__ import annotations

from core.smoke_sheets import (
    COLUMNS, DIE_DOWN, EVERY, LIGHT_UP, MOST_DUE, ROUND, ROWS, SETTLE, STEPS_PER_SECOND, WHIRL_LIFE, WHIRL_RISE, WHIRLS, WICKS, EDDY_SHARE)

NUMBERS_GLSL = f"""
const int SMOKE_ROWS = {ROWS}, SMOKE_COLUMNS = {COLUMNS}, SMOKE_WICKS = {WICKS}, SMOKE_EVERY = {EVERY}, SMOKE_WHIRLS = {WHIRLS};
const int SMOKE_ROUND = {ROUND}, SMOKE_MOST_DUE = {MOST_DUE};
const float SMOKE_STEP = {1.0 / STEPS_PER_SECOND!r}, SMOKE_WHIRL_LIFE = {WHIRL_LIFE!r}, SMOKE_WHIRL_RISE = {WHIRL_RISE!r};
const float SMOKE_EDDY_SHARE = {EDDY_SHARE!r}, SMOKE_SETTLE = {SETTLE!r};
const float SMOKE_LIGHT_UP = {LIGHT_UP!r}, SMOKE_DIE_DOWN = {DIE_DOWN!r};
// A point: its place and how much smoke; how it moves and the step it was born; its colour. It takes
// nothing of its wick's own speed: that jumps with the music, and lines let go at different speeds pile up in bars.
struct SmokePoint {{ vec4 place; vec4 drift; vec4 colour; }};
struct SmokeWick {{ vec4 now; vec4 before; vec4 colour; vec4 ride; }};   // ride: what the mode keeps of it, its serial
int smokeAt(int wick, int row, int column) {{ return (wick * SMOKE_ROWS + row) * SMOKE_COLUMNS + column; }}
"""
_POINTS = "layout(std430, binding = 1) {} buffer SmokePoints {{ SmokePoint points[]; }};\n"
_WICKS = ("layout(std430, binding = 2) {} buffer SmokeSources {{ vec4 let_go[SMOKE_WHIRLS]; SmokeWick wicks[]; }};\n")
#: The bytes of the wicks' buffer (std430).
SOURCE_BYTES = 16 * WHIRLS + 64 * WICKS * COLUMNS

#: What the carry's block holds: the core's own counters; rise, wind, curl; life, how soon smoke leaves
#: its wick's shape (s), the share of the finest curl; where the air has moved to (x, y) and its time; the whirls.
CARRY_FIELDS = (("u_srpss_compute", "uvec4"), ("uSmokeAir", "vec4"), ("uSmokeLife", "vec4"), ("uSmokeMoved", "vec4"),
                ("uSmokeWhirls", f"vec4[{WHIRLS}]"))
SOURCE_FIELDS = (("u_srpss_compute", "uvec4"), ("uSmokeWhirls", f"vec4[{WHIRLS}]"), ("uSmokeAmounts", f"vec4[{(WICKS + 3) // 4}]"))


def source_text(head: str, wick: str) -> str:
    """The wicks' entry: ``head`` declares the block (``SOURCE_FIELDS`` and the mode's own) and what ``wick`` reads."""
    return "#version 460 core\n" + head + NUMBERS_GLSL + _WICKS.format("") + wick + """
layout(local_size_x = SMOKE_COLUMNS_) in;
void main() {
    int column = int(gl_GlobalInvocationID.x), wick = int(gl_GlobalInvocationID.y), at = wick * SMOKE_COLUMNS + column;
    int now = int(u_srpss_compute.x), due = now - int(u_srpss_compute.y);
    bool afresh = u_srpss_compute.z != 0u || due < 0 || due > SMOKE_MOST_DUE;
    float u = (float(column) + 0.5) / float(SMOKE_COLUMNS);
    vec3 place, light;
    float amount = uSmokeAmounts[wick / 4][wick % 4];
    vec4 ride = afresh ? vec4(0.0) : wicks[at].ride, was = wicks[at].now;
    float rode = ride.w;
    // Where there is nothing under it now, it dies down at the height and in the colour it had.
    if (!smokeWick(wick, u, ride, place, light)) { place.yz = was.yz; light = wicks[at].colour.rgb; amount = 0.0; }
    // A wick on a new ride was nowhere before: no smoke between the two.
    bool jumped = afresh || ride.w != rode;
    // Nor was one the picture moved from under (a resize, a turned direction): it lets no line go until one is due that
    // is wholly of its new place, so no sheet is drawn from the old one to it.
    jumped = jumped || abs(place.x - was.x) > 0.5 + 12.0 * float(due) * SMOKE_STEP;
    ride.z = jumped ? float(SMOKE_EVERY) + 1.0 : max(ride.z - float(due), 0.0);
    float had = jumped || ride.z > 0.0 ? 0.0 : was.w;
    if (ride.z <= 0.0) amount = mix(had, amount, 1.0 - exp(-float(max(due, 0)) * SMOKE_STEP / (amount > had ? SMOKE_LIGHT_UP : SMOKE_DIE_DOWN)));
    if (ride.z > 0.0 || amount < 1e-3) amount = 0.0;
    if (!jumped) place.yz = mix(was.yz, place.yz, 1.0 - exp(-float(due) * SMOKE_STEP / SMOKE_SETTLE));
    wicks[at].ride = ride;
    wicks[at].before = jumped ? vec4(place, 0.0) : was;
    wicks[at].now = vec4(place, amount);
    wicks[at].colour = vec4(light, 0.0);
    // Each whirl once, by the wick's middle point: in the smoke itself, a little to the side it will wind it toward, so
    // what runs through its heart is wound up and what passes it is drawn round.
    if (column != SMOKE_COLUMNS / 2) return;
    for (int i = 0; i < SMOKE_WHIRLS; ++i) {
        vec4 whirl = uSmokeWhirls[i];
        int age = (now - int(whirl.x) + SMOKE_ROUND) % SMOKE_ROUND;
        if (whirl.w > 0.0 && int(whirl.y) == wick && (age < max(due, 1) || afresh))
            let_go[i] = vec4(place + whirl.w * vec3(0.25, whirl.z < 0.0 ? -0.3 : 0.4, 0.0), amount);
    }
}
""".replace("SMOKE_COLUMNS_", str(COLUMNS))


#: Gradient noise with its slope (value in w), on whole-number hashes: every part agrees to the bit.
NOISE_GLSL = """
vec3 smokeWay(ivec3 cell) {
    uvec3 v = uvec3(cell) * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return vec3(v >> 8u) / 8388608.0 - 1.0;
}
vec4 smokeNoise(vec3 p) {
    ivec3 cell = ivec3(floor(p));
    vec3 f = p - vec3(cell), s = f * f * f * (f * (f * 6.0 - 15.0) + 10.0), ds = 30.0 * f * f * (f * (f - 2.0) + 1.0);
    vec4 sum = vec4(0.0);
    for (int i = 0; i < 8; ++i) {
        ivec3 o = ivec3(i & 1, (i >> 1) & 1, i >> 2);
        vec3 d = f - vec3(o), way = smokeWay(cell + o), w = mix(1.0 - s, s, vec3(o)), dw = mix(-ds, ds, vec3(o));
        float value = dot(way, d), share = w.x * w.y * w.z;
        sum += vec4(way * share + value * vec3(dw.x * w.y * w.z, w.x * dw.y * w.z, w.x * w.y * dw.z), value * share);
    }
    return sum;
}
"""
AIR_GLSL = NOISE_GLSL + """
// The curl of a potential, so the air has no divergence: smoke thins by stretching and by nothing else. Most of it turns in
// the plane of the wind and the rise; the other two parts tip the sheets out of it.
vec3 smokeCurl(vec3 p, float time, float fine) {
    vec3 sum = vec3(0.0), moved = vec3(p.xy - uSmokeMoved.xy, p.z);
    const vec3 SCALE = vec3(0.21, 0.52, 1.25);
    vec3 strength = vec3(3.2, 0.7, 0.07 * fine), stir = vec3(0.09, 0.2, 0.45);
    for (int i = 0; i < 3; ++i) {
        vec3 q = moved * SCALE[i] + vec3(17.0 * float(i), 9.0 * float(i), stir[i] * time);
        float k = strength[i] * SCALE[i];
        vec3 z = smokeNoise(q).xyz * k;
        sum += vec3(z.y, -z.x, 0.0);
        if (i == 2) break;
        vec3 x = smokeNoise(q + 31.7).xyz * k * 0.5, y = smokeNoise(q + 88.3).xyz * k * 0.5;
        sum += vec3(-y.z, x.z, y.x - x.y);
    }
    return sum;
}
vec3 smokeAir(vec3 p, float age, int now) {
    // It slides off its wick the way the wind goes, still in the wick's own shape; the lift and the eddies take it over.
    float loose = 1.0 - exp(-age / uSmokeLife.y);
    loose *= loose;
    vec3 v = smokeCurl(p, uSmokeMoved.z, uSmokeLife.z) * uSmokeAir.z * loose;
    v.xy += vec2(uSmokeAir.y, uSmokeAir.x * (0.15 + 0.85 * loose));
    for (int i = 0; i < SMOKE_WHIRLS; ++i) {
        vec4 whirl = uSmokeWhirls[i];
        if (whirl.w <= 0.0) continue;
        float t = float((now - int(whirl.x) + SMOKE_ROUND) % SMOKE_ROUND) * SMOKE_STEP;
        if (t > SMOKE_WHIRL_LIFE) continue;
        // It goes where the smoke let go beside it goes: slowly up at first (the lift of ``loose``, summed over its age).
        float eased = t - 2.0 * uSmokeLife.y * (1.0 - exp(-t / uSmokeLife.y)) + 0.5 * uSmokeLife.y * (1.0 - exp(-2.0 * t / uSmokeLife.y));
        vec3 r = p - (let_go[i].xyz + vec3(uSmokeAir.y * t, uSmokeAir.x * (0.15 * t + 0.85 * eased), 0.0));
        float near = exp(-(dot(r.xy, r.xy) + 0.4 * r.z * r.z) / (2.0 * whirl.w * whirl.w));
        float turn = 2.2 * whirl.z * near * (1.0 - exp(-t / SMOKE_WHIRL_RISE)) * exp(-t / 4.0) * (1.0 - smoothstep(0.7, 1.0, t / SMOKE_WHIRL_LIFE));
        v += vec3(-r.y, r.x, 0.0) * turn;
    }
    return v;
}
"""


def carry_text(block: str) -> str:
    """The points' entry; ``block`` declares ``CARRY_FIELDS``."""
    return "#version 460 core\n" + block + NUMBERS_GLSL + _POINTS.format("") + _WICKS.format("readonly") + AIR_GLSL + """
layout(local_size_x = SMOKE_COLUMNS_) in;
void main() {
    int column = int(gl_GlobalInvocationID.x), row = int(gl_GlobalInvocationID.y), wick = int(gl_GlobalInvocationID.z);
    int at = smokeAt(wick, row, column), now = int(u_srpss_compute.x), last = int(u_srpss_compute.y), due = now - last;
    SmokePoint point = points[at];
    if (u_srpss_compute.z != 0u || due < 0 || due > SMOKE_MOST_DUE) { point.place.w = 0.0; point.drift.w = -1.0; due = 1; last = now - 1; }
    SmokeWick source = wicks[wick * SMOKE_COLUMNS + column];
    // The one step of these this line is born at, if any: the oldest is then written over.
    int first = 0;
    for (int k = 1; k <= due; ++k) {
        int step_ = last + k;
        if (step_ % SMOKE_EVERY != 0 || (step_ / SMOKE_EVERY) % SMOKE_ROWS != row) continue;
        first = k;
        float share = float(k) / float(due);
        bool there = source.now.w > 0.0 && source.before.w > 0.0;
        point.place = vec4(mix(source.before.xyz, source.now.xyz, share), there ? mix(source.before.w, source.now.w, share) : 0.0);
        point.colour = source.colour;
        point.drift = vec4(0.0, 0.0, 0.0, float(step_ % SMOKE_ROUND));
    }
    if (point.place.w > 0.0) {
        int born = int(point.drift.w);
        for (int k = first; k <= due; ++k) {
            int step_ = last + k;
            float age = float(((step_ % SMOKE_ROUND) - born + SMOKE_ROUND) % SMOKE_ROUND) * SMOKE_STEP;
            if (age > uSmokeLife.x) { point.place.w = 0.0; break; }
            vec3 v = smokeAir(point.place.xyz, age, step_);
            v.y = max(v.y, (0.05 - point.place.y) * 4.0);   // it rolls out over the floor, never through it
            if (k > first) point.place.xyz += v * SMOKE_STEP;
            point.drift.xyz = v;
        }
    }
    points[at] = point;
}
""".replace("SMOKE_COLUMNS_", str(COLUMNS))


#: A sheet's vertices for one wick.
VERTICES = (ROWS - 1) * (COLUMNS - 1) * 6
#: The draw's own members: side of the history axis (world x to the camera's), how far past its step the frame is
#: (seconds), the step, life; strands, how much it hides, light, how fast it cools; its cooled colour.
DRAW_UNIFORMS = """uniform vec4 uSmokeFrame;
uniform vec4 uSmokeLook;
uniform vec4 uSmokeColour;
uniform vec3 uEye;
"""


def vertex_text(place: str) -> str:
    """The sheets' vertices over the mode's ``vec4 smokeClip(vec3 world)`` (in ``place``, with its uniforms)."""
    return DRAW_UNIFORMS + NUMBERS_GLSL + _POINTS.format("readonly") + place + """
out vec3 vWorld;
// Read inside its own triangle only: past a sliver's edge, at the pixel's middle, they would run on to anything.
centroid out vec4 vFace;      // dP/du x dP/dt: which way the sheet faces, as long as it is stretched; that length (it must not
                     // shrink between two that face apart)
out vec3 vColour;
centroid out vec4 vSheet;     // along the wick, age, smoke, when it was born (seconds)
out float vAlong;    // the first of these again, for its change from pixel to pixel
int smokeLine(int back) { return (int(uSmokeFrame.z) / SMOKE_EVERY - back); }
SmokePoint smokePoint(int wick, int back, int column) {
    return points[smokeAt(wick, (smokeLine(back) % SMOKE_ROWS + SMOKE_ROWS) % SMOKE_ROWS, clamp(column, 0, SMOKE_COLUMNS - 1))];
}
bool smokeStands(SmokePoint point, int back) {
    return point.place.w > 0.0 && int(point.drift.w) == (smokeLine(back) * SMOKE_EVERY) % SMOKE_ROUND;
}
vec3 smokePlace(SmokePoint point) {
    vec3 at = point.place.xyz + point.drift.xyz * uSmokeFrame.y;
    return vec3(at.x * uSmokeFrame.x, at.yz);
}
void main() {
    int quad = gl_VertexID / 6, corner = gl_VertexID % 6, wick = gl_InstanceID;
    ivec2 cell = ivec2(quad % (SMOKE_COLUMNS - 1), quad / (SMOKE_COLUMNS - 1));
    ivec2 step_ = corner == 0 ? ivec2(0) : corner == 1 || corner == 3 ? ivec2(1, 0) : corner == 2 || corner == 5 ? ivec2(0, 1) : ivec2(1);
    ivec2 at = cell + step_;
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vWorld = vColour = vec3(0.0); vFace = vSheet = vec4(0.0); vAlong = 0.0;
    // A piece of sheet stands on four points of two lines that are both there.
    if (!smokeStands(smokePoint(wick, cell.y, cell.x), cell.y) || !smokeStands(smokePoint(wick, cell.y + 1, cell.x), cell.y + 1)) return;
    SmokePoint here = smokePoint(wick, at.y, at.x);
    if (!smokeStands(here, at.y)) return;
    vec3 world = smokePlace(here);
    vec3 along = smokePlace(smokePoint(wick, at.y, at.x + 1)) - smokePlace(smokePoint(wick, at.y, at.x - 1));
    along *= float(SMOKE_COLUMNS) / (at.x == 0 || at.x == SMOKE_COLUMNS - 1 ? 1.0 : 2.0);
    SmokePoint newer = at.y > 0 ? smokePoint(wick, at.y - 1, at.x) : here, older = smokePoint(wick, at.y + 1, at.x);
    bool back = at.y < SMOKE_ROWS - 1 && smokeStands(older, at.y + 1);
    float lines = (at.y > 0 ? 1.0 : 0.0) + (back ? 1.0 : 0.0);
    vec3 run = (smokePlace(newer) - smokePlace(back ? older : here)) / (max(lines, 1.0) * float(SMOKE_EVERY) * SMOKE_STEP);
    vWorld = world;
    vFace.xyz = cross(along, run);
    vFace.w = length(vFace.xyz);
    vColour = here.colour.rgb;
    float age = float(at.y * SMOKE_EVERY + int(uSmokeFrame.z) % SMOKE_EVERY) * SMOKE_STEP + uSmokeFrame.y;
    vSheet = vec4((float(at.x) + 0.5) / float(SMOKE_COLUMNS), age, here.place.w, mod(here.drift.w * SMOKE_STEP, 1024.0) + 37.0 * float(wick));
    vAlong = vSheet.x;
    gl_Position = smokeClip(world);
}
"""


SHEET_IN = """
in vec3 vWorld;
centroid in vec4 vFace;
in vec3 vColour;
centroid in vec4 vSheet;
in float vAlong;
"""
SHEET_GLSL = DRAW_UNIFORMS + SHEET_IN + """
float smokeUnit(ivec2 cell) {
    uvec2 v = uvec2(cell) * uvec2(1597334673u, 3812015801u);
    uint h = (v.x ^ v.y) * 1597334673u;
    return float((h ^ (h >> 15u)) >> 8u) / 16777215.0;
}
float smokeGrain(vec2 p) {
    ivec2 cell = ivec2(floor(p));
    vec2 f = p - vec2(cell);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(smokeUnit(cell), smokeUnit(cell + ivec2(1, 0)), f.x), mix(smokeUnit(cell + ivec2(0, 1)), smokeUnit(cell + ivec2(1, 1)), f.x), f.y);
}
// Its light and how much it hides. Threads are smoke that left one place of the wick, so they run where it ran; those finer
// than a pixel are the even sheet they would average to, and age blurs them.
vec4 smokeSheet() {
    float u = vSheet.x, age = vSheet.y, born = vSheet.w;
    float across = fwidth(vAlong);
    vec3 view = normalize(vWorld - uEye);
    float wander = u + 0.035 * sin(born * 0.9 + u * 7.0);
    float threads = 0.0, reach = 6.0, share = 0.42;
    for (int i = 0; i < 4; ++i) {
        float seen = (1.0 - smoothstep(i == 0 ? 0.25 : 0.1, i == 0 ? 0.8 : 0.5, across * reach)) * exp(-age * reach / 500.0);
        float grain = smokeGrain(vec2(wander * reach, born * (0.35 + 0.25 * float(i)) + 13.0 * float(i)));
        float line = 1.0 - abs(2.0 * grain - 1.0);            // a thin bright line wherever the grain crosses its middle
        threads += share * seen * (i == 0 ? grain - 0.5 : line * line * line - 0.25);
        reach *= 2.3; share *= 0.95;
    }
    // Its sides, and where it starts and stops, are eaten away unevenly: no sheet ends in a line.
    float torn = 0.6 * smokeGrain(vec2(wander * 5.0, born * 0.9)) + 0.4 * smokeGrain(vec2(wander * 13.0, born * 0.5 + 40.0));
    float whole = smoothstep(0.0, 0.4, u) * smoothstep(0.0, 0.4, 1.0 - u) * smoothstep(0.0, 0.35, vSheet.z);
    float edge = smoothstep(0.0, 0.55, whole - 0.45 * torn * (1.0 - whole));
    float smoke = vSheet.z * exp(uSmokeLook.x * 5.0 * threads);
    float gone = clamp(age / uSmokeFrame.w, 0.0, 1.0);
    smoke *= edge * smoothstep(0.0, 0.9, age) * (1.0 - smoothstep(0.35, 1.0, gone));
    // What this pixel sees of it: the smoke of a piece of sheet over the area it covers, no thinner than the sheet is thick.
    float size = vFace.w, facing = dot(vFace.xyz, view), thick = (0.03 + 0.05 * sqrt(age)) * size;
    float covered = sqrt(facing * facing + thick * thick);
    // Where it turns its edge to the eye it is thinner than a pixel: it burns up to there and goes out softly.
    smoke *= smoothstep(0.0, 0.85, abs(facing) / max(size, 1e-6));
    // Not all the way: smoke this thin would be gone from sight long before it is spent.
    // A sheet crushed along its flow spreads sideways instead: only one seen edge-on burns.
    covered *= max(size, 0.6) / max(size, 1e-6);
    float depth = 0.25 * smoke * pow(max(covered, 0.05) * 0.25, -0.7);
    float seen = 1.0 - exp(-depth);
    float hot = 1.0 - smoothstep(0.25, 1.75, age / uSmokeLook.w);
    vec3 light = mix(uSmokeColour.rgb, vColour * (1.0 + 1.5 * hot), hot);
    // Between the ribbon's colour and its own it is paler than either, as lit smoke is: coral goes over peach.
    light = mix(light, vec3(max(light.r, max(light.g, light.b))), 0.03 + 0.8 * hot * (1.0 - hot)) * uSmokeLook.z;
    return vec4(light * seen, seen * uSmokeLook.y);
}
"""


def smoke_storage() -> tuple:
    """The program's buffers: every point (its size the setting ``smoke_bytes``: ``POINT_BYTES`` each), and the wicks."""
    from rendering.native.mode import StorageBuffer

    return (StorageBuffer("smoke_points", "smoke_bytes"), StorageBuffer("smoke_sources", SOURCE_BYTES))


__all__ = ["CARRY_FIELDS", "SHEET_GLSL", "SOURCE_BYTES", "SOURCE_FIELDS", "VERTICES", "carry_text", "smoke_storage", "source_text", "vertex_text"]
