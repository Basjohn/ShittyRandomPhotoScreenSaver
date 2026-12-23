"""The shader text of smoke carried by a flow (N6.3; ``core/smoke_flow.py`` holds its numbers and its clock).

Two grids in the plane of whatever smokes: the air (its velocity) and the smoke. A frame runs, over the time that has
passed: ``line_text`` (where each path smokes and what the music says now), ``AIR`` (the air carries itself, warm smoke
lifts it, the path pushes it, whirls turn it), ``PARTING`` and ``PRESSING`` (the pressure that keeps it from piling up,
in place, red cells then black), ``SETTLING`` (that pressure taken off), ``CARRYING`` (the smoke carried on, new smoke
let go) and ``KEEPING``.

The smoke's grid holds smooth numbers only: how much there is, and with it where along the path it was let go, how long
ago and how warm it is. ``SMOKE_GLSL`` draws the threads and what the music wrote from those for each pixel."""
from __future__ import annotations

from core.smoke_flow import (
    AIR_CELLS, FINE, GAP, LONGEST_STEP, RIBBONS, ROUND, SAID_PER_SECOND, SAID_SECONDS, SMOKE_CELLS, TICKS_PER_SECOND,
    TIME_ROUND, WHIRLS)

#: Groups a grid takes, 8 x 8 cells each, and the columns of the paths, 64 a group.
AIR_GROUPS = (AIR_CELLS[0] // 8, AIR_CELLS[1] // 8)
SMOKE_GROUPS = (SMOKE_CELLS[0] // 8, SMOKE_CELLS[1] // 8)
LINE_GROUPS = SMOKE_CELLS[0] // 64
#: Rounds of the pressure solve, two dispatches each. It starts from the last frame's pressure, so few are enough.
ROUNDS = 8

NUMBERS_GLSL = f"""
const ivec2 AIR_CELLS = ivec2({AIR_CELLS[0]}, {AIR_CELLS[1]}), SMOKE_CELLS = ivec2({SMOKE_CELLS[0]}, {SMOKE_CELLS[1]});
const int SMOKE_FINE = {FINE}, SMOKE_RIBBONS = {RIBBONS}, SMOKE_WHIRLS = {WHIRLS}, SMOKE_SAID = {SAID_PER_SECOND * SAID_SECONDS};
const float SMOKE_SAID_RATE = {float(SAID_PER_SECOND)!r}, SMOKE_TIME_ROUND = {float(TIME_ROUND)!r};
"""
_SOURCES = """
// A path's smoke at one of the grid's columns: height, depth (z), how fast it moves against its own travel, whether it is
// there; its light and what share it lets go.
struct SmokeLine { vec4 at; vec4 light; };
layout(std430, binding = 1) ACCESS buffer SmokeSources {
    vec2 said[SMOKE_SAID];                                        // what the music said: a hit's line, the voice
    SmokeLine lines[SMOKE_RIBBONS * SMOKE_CELLS_X];
    vec4 before[SMOKE_RIBBONS * SMOKE_CELLS_X];                   // ``at`` the frame before
};
""".replace("SMOKE_CELLS_X", str(SMOKE_CELLS[0]))
#: The bytes of that buffer (std430).
SOURCE_BYTES = 8 * SAID_PER_SECOND * SAID_SECONDS + 48 * RIBBONS * SMOKE_CELLS[0]
#: The bytes of the pressure's buffer: a cell's pressure and how much the air parts there.
PRESSURE_BYTES = 8 * AIR_CELLS[0] * AIR_CELLS[1]

#: What every step's block holds: the core's own counters; the grids' left edge, foot, width and height; the time, a hit's
#: line now, the voice, how much is let go; rise, drift across, curl, how much warm smoke lifts; the source's place,
#: length and depth, how fast its warmth is spent; the whirls.
FLOW_FIELDS = (("u_srpss_compute", "uvec4"), ("uSmokeSpan", "vec4"), ("uSmokeNow", "vec4"), ("uSmokeAir", "vec4"),
               ("uSmokeSource", "vec4"), ("uSmokeWhirls", f"vec4[{WHIRLS}]"))
_STEP = f"""
// Seconds since the last step, or below 0 when the smoke starts afresh.
float smokeStep() {{
    uint due = (u_srpss_compute.x - u_srpss_compute.y) & {ROUND - 1}u;
    float dt = float(due) * {1.0 / TICKS_PER_SECOND!r};
    return u_srpss_compute.z != 0u || dt > {GAP!r} ? -1.0 : min(dt, {LONGEST_STEP!r});
}}
"""

READ_GLSL = """
// A grid between its cells, as sharp as it holds it (Catmull-Rom), never past what its four nearest cells hold: carried
// on with this every frame a thread of smoke keeps its edges; read plainly it would be a haze within a second.
vec4 smokeSharp(sampler2D grid, vec2 uv) {
    ivec2 cells = textureSize(grid, 0);
    vec2 p = uv * vec2(cells) - 0.5, f = p - floor(p);
    ivec2 at = ivec2(floor(p));
    vec4 x = vec4(f.x * (-0.5 + f.x * (1.0 - 0.5 * f.x)), 1.0 + f.x * f.x * (1.5 * f.x - 2.5),
                  f.x * (0.5 + f.x * (2.0 - 1.5 * f.x)), f.x * f.x * (0.5 * f.x - 0.5));
    vec4 y = vec4(f.y * (-0.5 + f.y * (1.0 - 0.5 * f.y)), 1.0 + f.y * f.y * (1.5 * f.y - 2.5),
                  f.y * (0.5 + f.y * (2.0 - 1.5 * f.y)), f.y * f.y * (0.5 * f.y - 0.5));
    vec4 sum = vec4(0.0), low = vec4(1e9), high = vec4(-1e9);
    for (int j = 0; j < 4; ++j)
        for (int i = 0; i < 4; ++i) {
            vec4 value = texelFetch(grid, clamp(at + ivec2(i - 1, j - 1), ivec2(0), cells - 1), 0);
            sum += x[i] * y[j] * value;
            if ((i == 1 || i == 2) && (j == 1 || j == 2)) { low = min(low, value); high = max(high, value); }
        }
    return clamp(sum, low, high);
}
"""
SMOOTH_GLSL = """
// A grid between its cells, smooth to the second change (cubic B-spline, four filtered reads): no cell is ever seen.
vec4 smokeSmooth(sampler2D grid, vec2 uv) {
    vec2 cells = vec2(textureSize(grid, 0)), p = uv * cells - 0.5, f = p - floor(p), at = floor(p);
    vec2 a = (1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0, b = 2.0 / 3.0 + f * f * (0.5 * f - 1.0), d = f * f * f / 6.0;
    vec2 near = a + b, far = 1.0 - near;
    vec2 low = (at - 0.5 + b / near) / cells, high = (at + 1.5 + d / far) / cells;
    return near.y * (near.x * textureLod(grid, vec2(low.x, low.y), 0.0) + far.x * textureLod(grid, vec2(high.x, low.y), 0.0))
           + far.y * (near.x * textureLod(grid, vec2(low.x, high.y), 0.0) + far.x * textureLod(grid, vec2(high.x, high.y), 0.0));
}
"""


def sources(access: str) -> str:
    return _SOURCES.replace("ACCESS", access)


def line_text(head: str, path: str) -> str:
    """Where each path smokes: ``head`` declares the block (``FLOW_FIELDS`` and the mode's own); ``path`` the mode's
    ``bool smokePath(int ribbon, float x, out vec2 place, out vec4 light)``: its height and depth there, its light and
    what share of the smoke it lets go; false where it is not there."""
    return "#version 460 core\n" + head + NUMBERS_GLSL + _STEP + sources("") + path + """
layout(local_size_x = 64) in;
void main() {
    int column = int(gl_GlobalInvocationID.x);
    float dt = smokeStep(), cell = uSmokeSpan.z / float(SMOKE_CELLS.x);
    if (column == 0) {
        // What the music says, written for the time since the last frame; one ahead, for what is let go right now.
        int now = int(floor(uSmokeNow.x * SMOKE_SAID_RATE)), back = dt < 0.0 ? SMOKE_SAID - 2 : int(ceil(dt * SMOKE_SAID_RATE));
        vec2 says = uSmokeNow.yz, was = dt < 0.0 ? vec2(0.0) : said[(now - back) & (SMOKE_SAID - 1)];
        for (int k = 0; k < back; ++k) said[(now - k) & (SMOKE_SAID - 1)] = mix(says, was, float(k) / float(max(back, 1)));
        said[(now + 1) & (SMOKE_SAID - 1)] = says;
    }
    float x = uSmokeSpan.x + (float(column) + 0.5) * cell;
    for (int ribbon = 0; ribbon < SMOKE_RIBBONS; ++ribbon) {
        int row = ribbon * SMOKE_CELLS.x, at = row + column;
        vec2 place = vec2(0.0);
        vec4 light = vec4(0.0);
        bool there = smokePath(ribbon, x, place, light);
        // Where the piece of it that is here now stood a frame ago: only what the music does to it moves the air.
        float from = clamp(float(column) - uSmokeAir.y * dt / cell, 0.0, float(SMOKE_CELLS.x - 1));
        vec4 one = before[row + int(from)], two = before[row + min(int(from) + 1, SMOKE_CELLS.x - 1)];
        float push = dt > 0.0 && there && one.w > 0.0 && two.w > 0.0
            ? clamp((place.x - mix(one.x, two.x, fract(from))) / dt, -2.5, 2.5) : 0.0;
        lines[at].at = vec4(place, push, there ? 1.0 : 0.0);
        lines[at].light = there ? light : vec4(0.0);
    }
}
"""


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


def air_text(block: str) -> str:
    """The air one step on. ``uAir``: the last step's velocity (world units a second) beside its even drift and rise."""
    return "#version 460 core\n" + block + NUMBERS_GLSL + _STEP + sources("readonly") + READ_GLSL + NOISE_GLSL + """
layout(binding = 2, rgba16f) uniform writeonly image2D uAirNext;
layout(binding = 3) uniform sampler2D uAir;
layout(binding = 4) uniform sampler2D uSmoke;
layout(local_size_x = 8, local_size_y = 8) in;
vec2 stood(vec2 uv) { return textureLod(uAir, uv, 0.0).xy + vec2(uSmokeAir.y, uSmokeAir.x); }
float turning(ivec2 at) {
    ivec2 most = AIR_CELLS - 1;
    return texelFetch(uAir, clamp(at + ivec2(1, 0), ivec2(0), most), 0).y - texelFetch(uAir, clamp(at - ivec2(1, 0), ivec2(0), most), 0).y
         - texelFetch(uAir, clamp(at + ivec2(0, 1), ivec2(0), most), 0).x + texelFetch(uAir, clamp(at - ivec2(0, 1), ivec2(0), most), 0).x;
}
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    float dt = smokeStep(), cell = uSmokeSpan.z / float(AIR_CELLS.x);
    if (dt < 0.0) { imageStore(uAirNext, at, vec4(0.0)); return; }
    vec2 uv = (vec2(at) + 0.5) / vec2(AIR_CELLS), world = uSmokeSpan.xy + uv * uSmokeSpan.zw;
    vec2 half_ = uv - 0.5 * dt * stood(uv) / uSmokeSpan.zw;
    vec2 v = smokeSharp(uAir, uv - dt * stood(half_) / uSmokeSpan.zw).xy;
    vec4 smoke = textureLod(uSmoke, uv, 0.0);
    float there = min(smoke.x, 1.0), age = smoke.z / max(smoke.x, 1e-3);
    // Young smoke keeps the shape it was let go in; what stirs it takes it over as it ages.
    float loose = smoothstep(0.4, 3.0, age) * smoothstep(0.02, 0.3, smoke.x);
    v.y += dt * uSmokeAir.w * smoke.w;
    vec3 gust = vec3(world.x - uSmokeAir.y * uSmokeNow.x, world.y - 0.6 * uSmokeAir.x * uSmokeNow.x, 0.0);
    vec3 wide = smokeNoise(vec3(gust.xy * 0.33, 0.11 * uSmokeNow.x)).xyz, close = smokeNoise(vec3(gust.xy * 0.85 + 17.0, 0.23 * uSmokeNow.x)).xyz;
    vec2 blows = 1.1 * vec2(wide.y, -wide.x) + 0.55 * vec2(close.y, -close.x);
    v += (blows * uSmokeAir.z - v) * (1.0 - exp(-dt * 0.9 * loose * min(uSmokeAir.z, 1.0)));
    // The eddies the grid would smooth away are given back, so a curl goes on winding.
    float here = turning(at);
    vec2 hill = vec2(abs(turning(at + ivec2(1, 0))) - abs(turning(at - ivec2(1, 0))), abs(turning(at + ivec2(0, 1))) - abs(turning(at - ivec2(0, 1))));
    hill /= length(hill) + 1e-3;
    v += dt * 1.6 * uSmokeAir.z * loose * vec2(hill.y, -hill.x) * here;
    for (int i = 0; i < SMOKE_WHIRLS; ++i) {
        vec4 whirl = uSmokeWhirls[i];
        if (whirl.w <= 0.0) continue;
        vec2 r = world - whirl.xy;
        float near = exp(-dot(r, r) / (2.0 * whirl.w * whirl.w));
        v += (vec2(-r.y, r.x) * whirl.z - v) * (1.0 - exp(-dt * 3.0 * near * min(abs(whirl.z), 1.0)));
    }
    int column = clamp(at.x * SMOKE_FINE + SMOKE_FINE / 2, 0, SMOKE_CELLS.x - 1);
    for (int ribbon = 0; ribbon < SMOKE_RIBBONS; ++ribbon) {
        SmokeLine line = lines[ribbon * SMOKE_CELLS.x + column];
        float off = (world.y - line.at.x) / 0.3;
        v.y += (line.at.z - v.y) * (1.0 - exp(-dt * 9.0 * exp(-off * off))) * line.at.w * line.light.a;
    }
    v *= exp(-dt * 0.35);
    vec2 inside = min(uv, 1.0 - uv) * vec2(AIR_CELLS) / 6.0;
    v.x *= clamp(inside.x, 0.0, 1.0);
    if (uv.y < 0.5) v.y *= clamp(inside.y, 0.0, 1.0);
    imageStore(uAirNext, at, vec4(clamp(v, vec2(-12.0), vec2(12.0)), 0.0, 0.0));
}
"""


_PRESSURE = "layout(std430, binding = 5) {} buffer SmokePressure {{ vec2 pressure[]; }};   // it, and how much the air parts\n"
_CELL = """
int pressed(ivec2 at) { return clamp(at.y, 0, AIR_CELLS.y - 1) * AIR_CELLS.x + clamp(at.x, 0, AIR_CELLS.x - 1); }
"""


def parting_text(block: str) -> str:
    """How much the air parts at each cell, for the pressure to undo."""
    return "#version 460 core\n" + block + NUMBERS_GLSL + _STEP + _PRESSURE.format("") + _CELL + """
layout(binding = 2, rgba16f) uniform readonly image2D uAirNext;
layout(local_size_x = 8, local_size_y = 8) in;
vec2 air(ivec2 at) { return imageLoad(uAirNext, clamp(at, ivec2(0), AIR_CELLS - 1)).xy; }
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    float parts = 0.5 * (air(at + ivec2(1, 0)).x - air(at - ivec2(1, 0)).x + air(at + ivec2(0, 1)).y - air(at - ivec2(0, 1)).y);
    int here = pressed(at);
    pressure[here] = vec2(smokeStep() < 0.0 ? 0.0 : pressure[here].x, parts);
}
"""


def pressing_text(block: str) -> str:
    """Half a round of the pressure solve, in place: the red cells, or the black (``SMOKE_BLACK``), over-relaxed."""
    return "#version 460 core\n" + block + NUMBERS_GLSL + _PRESSURE.format("") + _CELL + """
layout(local_size_x = 8, local_size_y = 8) in;
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
#ifdef SMOKE_BLACK
    if (((at.x + at.y) & 1) == 0) return;
#else
    if (((at.x + at.y) & 1) == 1) return;
#endif
    int here = pressed(at);
    vec2 is = pressure[here];
    // The top is open; the sides and the floor are not.
    float above = at.y == AIR_CELLS.y - 1 ? 0.0 : pressure[pressed(at + ivec2(0, 1))].x;
    float round_ = pressure[pressed(at + ivec2(1, 0))].x + pressure[pressed(at - ivec2(1, 0))].x + above + pressure[pressed(at - ivec2(0, 1))].x;
    pressure[here].x = is.x + 1.72 * (0.25 * (round_ - is.y) - is.x);
}
"""


def settling_text(block: str) -> str:
    """The air with that pressure taken off: it parts and piles up nowhere."""
    return "#version 460 core\n" + block + NUMBERS_GLSL + _PRESSURE.format("readonly") + _CELL + """
layout(binding = 2, rgba16f) uniform readonly image2D uAirNext;
layout(binding = 3, rgba16f) uniform writeonly image2D uAirKept;
layout(local_size_x = 8, local_size_y = 8) in;
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    float above = at.y == AIR_CELLS.y - 1 ? 0.0 : pressure[pressed(at + ivec2(0, 1))].x;
    vec2 slope = 0.5 * vec2(pressure[pressed(at + ivec2(1, 0))].x - pressure[pressed(at - ivec2(1, 0))].x,
                            above - pressure[pressed(at - ivec2(0, 1))].x);
    imageStore(uAirKept, at, vec4(imageLoad(uAirNext, at).xy - slope, 0.0, 0.0));
}
"""


def carrying_text(block: str) -> str:
    """The smoke one step on: carried, and let go anew along each path."""
    return "#version 460 core\n" + block + NUMBERS_GLSL + _STEP + sources("readonly") + READ_GLSL + SMOOTH_GLSL + """
layout(binding = 2, rgba32f) uniform writeonly image2D uSmokeNext;
layout(binding = 3, rgba16f) uniform writeonly image2D uTintNext;
layout(binding = 4) uniform sampler2D uAir;
layout(binding = 6) uniform sampler2D uSmoke;
layout(binding = 7) uniform sampler2D uTint;
layout(local_size_x = 8, local_size_y = 8) in;
vec2 blows(vec2 uv) { return (smokeSmooth(uAir, uv).xy + vec2(uSmokeAir.y, uSmokeAir.x)) / uSmokeSpan.zw; }
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    float dt = smokeStep();
    vec2 uv = (vec2(at) + 0.5) / vec2(SMOKE_CELLS), world = uSmokeSpan.xy + uv * uSmokeSpan.zw;
    vec4 smoke = vec4(0.0), tint = vec4(0.0);
    if (dt >= 0.0) {
        vec2 from = uv - dt * blows(uv - 0.5 * dt * blows(uv));
        smoke = smokeSharp(uSmoke, from);
        tint = smokeSharp(uTint, from);
        // The piece of the path that let it go has gone on too; it is older and cooler.
        smoke.yz += smoke.x * vec2(uSmokeAir.y * dt, dt);
        smoke.w *= exp(-dt * uSmokeSource.w);
        // What nears the grid's sides is let out before it gets there.
        vec2 inside = min(uv, 1.0 - uv) * vec2(SMOKE_CELLS) / 40.0;
        float keeps = exp(-dt * (6.0 * (1.0 - clamp(min(inside.x, uv.y > 0.5 ? inside.y : 1.0), 0.0, 1.0))));
        smoke *= keeps; tint *= keeps;
    }
    float span = 0.5 * uSmokeSource.y, off = abs(world.x - uSmokeSource.x), lets = 1.0 - smoothstep(0.6 * span, span, off);
    for (int ribbon = 0; ribbon < SMOKE_RIBBONS && lets > 0.0; ++ribbon) {
        SmokeLine line = lines[ribbon * SMOKE_CELLS.x + at.x];
        if (line.at.w <= 0.0) continue;
        float far = (world.y - line.at.x) / uSmokeSource.z, amount = uSmokeNow.w * line.light.a * lets;
        float share = exp(-far * far) * (1.0 - exp(-max(dt, 0.0) * 14.0)) * min(amount * 4.0, 1.0);
        smoke = mix(smoke, amount * vec4(1.0, world.x, 0.0, 1.0 + 2.0 * uSmokeNow.y), share);
        tint = mix(tint, amount * vec4(line.light.rgb, 1.0), share);
    }
    imageStore(uSmokeNext, at, smoke);
    imageStore(uTintNext, at, tint);
}
"""


def keeping_text(block: str) -> str:
    """The step's result kept for the next one and the draw."""
    return "#version 460 core\n" + block + NUMBERS_GLSL + sources("") + """
layout(binding = 2, rgba32f) uniform readonly image2D uSmokeNext;
layout(binding = 3, rgba16f) uniform readonly image2D uTintNext;
layout(binding = 4, rgba32f) uniform writeonly image2D uSmokeKept;
layout(binding = 6, rgba16f) uniform writeonly image2D uTintKept;
layout(local_size_x = 8, local_size_y = 8) in;
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    imageStore(uSmokeKept, at, imageLoad(uSmokeNext, at));
    imageStore(uTintKept, at, imageLoad(uTintNext, at));
    if (at.y == 0) for (int ribbon = 0; ribbon < SMOKE_RIBBONS; ++ribbon)
        before[ribbon * SMOKE_CELLS.x + at.x] = lines[ribbon * SMOKE_CELLS.x + at.x].at;
}
"""


#: The draw's own members: the grids' place; the time, how far the wave has travelled, side of the history axis, life;
#: strands, how much it hides, light, how fast it cools; its cooled colour.
DRAW_UNIFORMS = """uniform vec4 uSmokeSpan;
uniform vec4 uSmokeFrame;
uniform vec4 uSmokeLook;
uniform vec4 uSmokeColour;
"""
#: The columns of a sheet, and how many sheets stand one behind the other.
COLUMNS, SHEETS = 64, 1
VERTICES = 6 * COLUMNS

SMOKE_GLSL = DRAW_UNIFORMS + NUMBERS_GLSL + sources("readonly") + SMOOTH_GLSL + """
uniform sampler2D uSmoke;
uniform sampler2D uTint;
float smokeUnit(ivec2 cell) {
    uvec2 v = uvec2(cell) * uvec2(1597334673u, 3812015801u);
    uint h = (v.x ^ v.y) * 1597334673u;
    return float((h ^ (h >> 15u)) >> 8u) / 16777215.0;
}
// Smooth noise that comes round after ``round_`` cells (powers of two) along x.
float smokeGrain(vec2 p, int round_) {
    ivec2 cell = ivec2(floor(p));
    vec2 f = p - vec2(cell);
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    int one = cell.x & (round_ - 1), two = (cell.x + 1) & (round_ - 1);
    return mix(mix(smokeUnit(ivec2(one, cell.y)), smokeUnit(ivec2(two, cell.y)), f.x),
               mix(smokeUnit(ivec2(one, cell.y + 1)), smokeUnit(ivec2(two, cell.y + 1)), f.x), f.y);
}
vec2 smokeSaid(float born) {
    float at = born * SMOKE_SAID_RATE - 0.5, part = fract(at);
    int slot = int(floor(at));
    vec2 a = said[slot & (SMOKE_SAID - 1)], b = said[(slot + 1) & (SMOKE_SAID - 1)];
    return mix(a, b, part * part * (3.0 - 2.0 * part));
}
// The smoke's light at a place of its plane, and how much it hides.
vec4 smokeSeen(vec2 world) {
    vec2 uv = (world - uSmokeSpan.xy) / uSmokeSpan.zw;
    vec4 smoke = smokeSmooth(uSmoke, uv), tint = smokeSmooth(uTint, uv);
    float there = max(smoke.x, 1e-4), age = smoke.z / there, piece = smoke.y / there + uSmokeFrame.y;
    float born = uSmokeFrame.x - age, wide = max(fwidth(age), 1e-5);
    if (smoke.x < 2e-3) return vec4(0.0);
    // Threads: the wave's own strands, let go one after the other, so they run along it and wind up with the smoke.
    float wander = 0.16 * smokeGrain(vec2(piece * 0.5, born * 0.5), 512) + 0.05 * smokeGrain(vec2(piece * 2.0, born), 2048);
    float threads = 0.0, pace = 2.0, share = 0.5;
    for (int i = 0; i < 4; ++i) {
        float grain = smokeGrain(vec2(piece * 0.25 + 7.0 * float(i), (born + wander) * pace), 256);
        float line = 1.0 - abs(2.0 * grain - 1.0), seen = 1.0 - smoothstep(0.15, 0.6, wide * pace);
        threads += share * (mix(0.3, line * line * line, seen) - 0.3);
        pace *= 2.0; share *= 0.8;
    }
    vec2 says = smokeSaid(born);
    float veil = 0.35 + 0.65 * says.y;
    float full = smoke.x * veil * exp(uSmokeLook.x * 1.8 * threads) * (1.0 + 2.6 * says.x);
    float gone = clamp(age / uSmokeFrame.w, 0.0, 1.0);
    full *= (1.0 - smoothstep(0.3, 1.0, gone)) * smoothstep(0.0, 0.2, age);
    float seen = 1.0 - exp(-0.9 * full), hot = exp(-age / uSmokeLook.w);
    vec3 light = mix(uSmokeColour.rgb, tint.rgb / max(tint.a, 1e-4), hot);
    light = mix(light, vec3(max(light.r, max(light.g, light.b))), 0.03 + 0.6 * hot * (1.0 - hot)) * uSmokeLook.z;
    return vec4(light * seen, seen * uSmokeLook.y);
}
"""


def smoke_storage() -> tuple:
    """The program's buffers: the paths with what the music said, and the pressure."""
    from rendering.native.mode import StorageBuffer

    return StorageBuffer("smoke_sources", "smoke_source_bytes"), StorageBuffer("smoke_pressure", "smoke_pressure_bytes")


#: The stored images: the air, the smoke and its tint, each twice (this step's and the last), their formats.
IMAGES = (("smoke_air", AIR_CELLS, "rgba16f"), ("smoke_air_next", AIR_CELLS, "rgba16f"),
          ("smoke_field", SMOKE_CELLS, "rgba32f"), ("smoke_field_next", SMOKE_CELLS, "rgba32f"),
          ("smoke_tint", SMOKE_CELLS, "rgba16f"), ("smoke_tint_next", SMOKE_CELLS, "rgba16f"))
