"""Rain on Neon Lake (N6.1, ``Docs/Tasks/Design/N6_1_Surface.md``): the struck water (``surface_field``) lying in the
lake, and what stands and falls over it. Only the variant with rain (``shockwave_grid_program``) holds any of this.

- ``field_sources``: the field's compute entries over the lake's own water, which is the smooth shoreline's
  (``neon_shore``); its place is fixed in the basin (``neon_struck_water``, which also
  holds how the lake's surface reads it).
- ``crown``, ``drops``, ``falling``: three draws over the surface. A crown is a sheet of water standing up from a strike and
  falling back, each one of a kind and a shape of its own: most strikes are a ring alone, some a low torn spatter, few a tall
  crown with a drop thrown up from its middle. Drops fly off its rim. The rain itself falls in thin streaks.

Splashes are soft on purpose (operator, 22 Dec 2026): thin water, seen through, never an outline, no two alike."""
from __future__ import annotations

import functools

from core.surface_field import KEPT_STEPS, SLOTS, STANDING, STEPS_PER_SECOND, STRIKES
from rendering.gl_programs import surface_field as field_text
from rendering.gl_programs.neon_celestial import NEON_SKY_MAP_GLSL
from rendering.gl_programs.neon_lake_basin_program import FAR_PLANE, NEON_SAMPLERS, SHOCKWAVE_DEPTH, WATER_PEAK, _POSE
from rendering.gl_programs.neon_struck_water import FIELD
from rendering.gl_programs.neon_swell import SWELL_GLSL
from rendering.gl_programs.portable import AsWritten, portable_program
from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_EVENTS, SHOCKWAVE_HALF_WIDTH, SHOCKWAVE_WAVE_GLSL
from rendering.gl_programs.steady_clock import STEADY_CLOCK_GLSL

#: Strikes a second over the basin at Rain 1, and how deep the deepest rolled one dents the water at Drop Size 1 (world).
RATE, DEEPEST = 95., .012
#: The most streaks in the air, a crown's segments and rows, the drops one throws.
STREAKS, FAR, CROWN_AROUND, CROWN_UP, THROWN = 900, 1400, 96, 9, 14

#: How much of a place is water, for the field: up to the smooth shoreline, thinning over its last cell.
_WATER = f"""
uniform_sampler
float fieldWater(vec2 xz) {{
    vec2 uv = vec2(xz.x / (2.0 * basin_u_half_width) + 0.5, -xz.y / {SHOCKWAVE_DEPTH:.6f});
    vec2 grid = clamp((uv + basin_u_terrain_grid.xy) * basin_u_terrain_grid.z, vec2(0.0), vec2(1.0));
    return smoothstep(0.0, 1.0, textureLod(uShoreMap, grid, 0.0).r);
}}
""".replace("uniform_sampler", f"layout(binding = {NEON_SAMPLERS['uShoreMap']}) uniform sampler2D uShoreMap;")
_MEMBERS = "vec3 basin_u_terrain_grid; float basin_u_half_width;"


def field_sources() -> dict[str, str]:
    """The field's entries by name."""
    return {"strike": field_text.strike_text(_WATER, _MEMBERS), "second": field_text.step_text(_WATER, None, _MEMBERS),
            "shape": field_text.shape_text(_MEMBERS),
            **{f"first_{slot}": field_text.step_text(_WATER, slot, _MEMBERS) for slot in range(SLOTS)}}


_HEAD = f"""#version 460 core
const float FAR_PLANE_DISTANCE = {FAR_PLANE:.6f};
const int KEPT = {KEPT_STEPS}, STRIKES = {STRIKES}, STANDING = {STANDING}, THROWN = {THROWN}, FIRST_STEP = {SLOTS};
const float STEPS = {float(STEPS_PER_SECOND)!r};
"""
_SCENE = STEADY_CLOCK_GLSL + """
uniform mat4 uMatrix;
uniform vec4 uField;
uniform vec3 uEye;
uniform vec3 uRight;
uniform vec3 uUp;
uniform vec3 uBack;
uniform vec2 uTan;
uniform vec2 uTime;                // a clock (steady_clock)
uniform vec4 rain_look;            // how much falls, how much stands up from it, (0), (0)
uniform vec2 u_target_px;
""" + _POSE + """
float pixelHere(float depth) { return 2.0 * depth * uTan.y / u_target_px.y; }      // a target pixel's width in the world
float noiseOf(float n) { return fract(sin(n * 127.1) * 43758.5453); }
// Where a splash's point is drawn: tested for depth a little nearer the eye, so the lake's own low waves never cut its foot.
vec4 overWater(vec3 p) {
    vec4 clip = basinClip(p), near_ = basinClip(p + 0.05 * normalize(uEye - p));
    clip.z = near_.z / near_.w * clip.w;
    return clip;
}
"""
#: How high the lake itself stands at a place, out on the open water (``basinSurface``): what meets it there stands on it.
_LAKE = SHOCKWAVE_EVENTS.glsl(3) + SHOCKWAVE_WAVE_GLSL + SWELL_GLSL + f"""
uniform float uWaterDetail;
float lakeAt(vec2 p) {{
    float wave = shockwaveHeight(p).x;
    if (uSwell.w > 0.0) wave = wave * (1.0 - uSwell.w) + basinSwellHeight(p, uWaterTime);
    return {WATER_PEAK:.6f} * tanh(wave / {WATER_PEAK:.6f}) + 0.0025 * uWaterDetail * sin(15.0 * p.x + 18.0 * p.y + clockSwings(uWaterTime, 0.4));
}}
"""
#: One standing strike and the shape it was dealt: its kind, its tallest, its life, its lean, its own numbers.
_SPLASH = """layout(std430, binding = 5) readonly buffer FieldStrikes { ivec4 due; int standing[STANDING]; FieldStrike struck[]; };
const vec4 NOWHERE = vec4(2.0, 2.0, 2.0, 1.0);
struct Splash { vec3 at; float size; float age; float life; float tall; float wide; vec2 lean; float seed; float kind; };
bool splashOf(int which, out Splash s) {
    int at = standing[which];
    if (at < 0) return false;
    FieldStrike one = struck[at];
    float seed = one.birth.y * 91.7 + 0.13;
    s.seed = seed;
    s.size = one.birth.z;
    // Out of ten rolled strikes about five are a ring alone, three spatter, two crown; a hit always stands up.
    float kind = noiseOf(seed + 1.7) + 0.55 * max(s.size - 0.45, 0.0);
    if (kind < 0.46) return false;
    s.kind = smoothstep(0.62, 1.0, kind);                          // 0 a torn low spatter, 1 a full crown
    s.life = (0.26 + 0.22 * min(s.size, 1.8)) * mix(0.75, 1.3, noiseOf(seed + 3.1));
    // How far the clock is past the newest step. The step's own number is taken off the clock's count of steps (``steps_due``
    // counts the same ones), so an age never hangs on which side of a step the two were rounded to.
    float now = clockRound(clockRuns(uTime, STEPS) - float((due.y - FIRST_STEP) & 1023));
    s.age = (float((due.y - at / STRIKES + 2 * KEPT) % KEPT) + now) / STEPS / s.life;
    if (s.age >= 1.0) return false;
    s.wide = one.place.z * mix(1.2, 1.8, noiseOf(seed + 5.9)) * mix(0.85, 1.35, s.kind);
    s.tall = one.place.z * mix(0.7, 3.3, s.kind) * mix(0.75, 1.45, noiseOf(seed + 7.3)) * sqrt(rain_look.y);
    float way = 6.2831853 * noiseOf(seed + 9.1);
    s.lean = vec2(cos(way), sin(way)) * 0.55 * noiseOf(seed + 11.3);
    s.at = vec3(one.place.x, lakeAt(one.place.xy), one.place.y);
    return rain_look.y > 0.0;
}
// Noise round a ring: the same where it closes.
float roundNoise(float turn, float many, float seed) {
    float x = turn * many, i = floor(x), f = x - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(noiseOf(mod(i, many) + seed), noiseOf(mod(i + 1.0, many) + seed), f);
}
// How far up its rim stands at a turn (0 to 1): a low wall of uneven lobes, some missing, that runs up into a few unlike
// fingers.
float rimOf(Splash s, float turn) {
    float many = 6.0 + floor(6.0 * noiseOf(s.seed + 13.7)), at = turn * many + 0.6 * (roundNoise(turn, 4.0, s.seed * 5.3) - 0.5);
    float which = mod(floor(at), many), off = abs(2.0 * fract(at) - 1.0);
    float finger = max(1.0 - 1.35 * off * off, 0.0) * noiseOf(which + s.seed * 3.1), lobe = roundNoise(turn, 3.0, s.seed * 7.7);
    return clamp(mix(0.42, 0.36, s.kind) * (0.45 + 1.1 * lobe) + finger * finger * (0.20 + 0.60 * lobe) * mix(0.25, 1.0, s.kind), 0.0, 1.0);
}
// The column its middle throws up once the hollow has closed: it narrows to a neck under a bulb, and sinks back.
vec3 columnAt(Splash s, float turn, float up) {
    float t = clamp((s.age - 0.34) / 0.66, 0.0, 1.0), rise = 4.0 * t * (1.0 - t), high = 1.15 * s.tall * rise;
    float bulb = up > 0.70 ? sqrt(max(1.0 - pow((up - 0.85) / 0.15, 2.0), 0.0)) : 0.0;
    float round_ = s.wide * (0.40 * pow(1.0 - up, 3.0) + 0.055 * (1.0 - smoothstep(0.80, 1.0, up)) + 0.075 * bulb) * (0.35 + 0.65 * rise);
    vec2 way = vec2(cos(6.2831853 * turn), sin(6.2831853 * turn));
    return s.at + vec3(way.x * round_ + s.lean.x * high * up, high * up, way.y * round_ + s.lean.y * high * up);
}
// Where the sheet stands at a turn, ``up`` 0 at the water to 1 at its rim: it opens as it rises and falls back wider.
vec3 sheetAt(Splash s, float turn, float up) {
    float t = s.age, rise = sin(3.1415927 * pow(t, 0.62)), rim = rimOf(s, turn) * s.tall * 1.25 * rise;
    vec2 way = vec2(cos(6.2831853 * turn), sin(6.2831853 * turn));
    float open_ = s.wide * (0.36 + 0.60 * sqrt(t) + (0.20 + 0.75 * t) * up * up * (0.45 + rimOf(s, turn)));
    vec2 out_ = way * open_ + s.lean * rim * up;
    return s.at + vec3(out_.x, rim * up * (1.0 - 0.16 * up), out_.y);
}
"""

_SHEET_VERTEX = _HEAD + _SCENE + _LAKE + field_text.STRIKE_GLSL + _SPLASH + f"""
const int AROUND = {CROWN_AROUND}, UP = {CROWN_UP};
""" + """
out vec3 vWorld;
out vec3 vNormal;
out vec4 vSheet;               // turn, up, age, the rim's height here (0 to 1)
out vec3 vOwn;                 // seed, how much of it shows, its kind
void main() {
    Splash s;
    vWorld = vNormal = vec3(0.0); vSheet = vec4(0.0); vOwn = vec3(0.0);
    bool column = gl_InstanceID >= STANDING;
    if (!splashOf(gl_InstanceID % STANDING, s) || (column && (s.kind < 0.35 || s.age < 0.35))) { gl_Position = NOWHERE; return; }
    const vec2 CORNER[6] = vec2[6](vec2(0, 0), vec2(1, 0), vec2(0, 1), vec2(0, 1), vec2(1, 0), vec2(1, 1));
    int cell = gl_VertexID / 6;
    vec2 at = (vec2(cell % AROUND, cell / AROUND) + CORNER[gl_VertexID % 6]) / vec2(AROUND, UP);
    vec3 p, a, b;
    if (column) { p = columnAt(s, at.x, at.y); a = columnAt(s, at.x + 0.02, at.y) - p; b = columnAt(s, at.x, min(at.y + 0.03, 1.0)) - p; }
    else { p = sheetAt(s, at.x, at.y); a = sheetAt(s, at.x + 0.006, at.y) - p; b = sheetAt(s, at.x, at.y + 0.05) - p; }
    vNormal = cross(b, a) + vec3(0.0, 1e-9, 0.0);
    vWorld = p;
    vSheet = vec4(at, s.age, column ? -1.0 : rimOf(s, at.x));
    vec4 clip = overWater(p);
    // One no taller than a couple of pixels is the ring's own light.
    vOwn = vec3(s.seed, smoothstep(1.0, 5.0, s.tall / pixelHere(clip.w)), s.kind);
    gl_Position = clip;
}
"""
#: What thin water shows: the lake's own sky in it, more the more it is seen along, and the water's colour through it.
_LIT = NEON_SKY_MAP_GLSL + """
uniform sampler2D uSkyMap;
uniform vec4 uWaterColor;
uniform vec4 uCrestColor;
uniform vec4 uLineColor;
uniform float uGlow;
vec3 thinWater(vec3 n, vec3 view, out float edge) {
    edge = pow(1.0 - clamp(abs(dot(n, view)), 0.0, 1.0), 1.6);
    vec3 seen = textureLod(uSkyMap, basinSkyMapUv(reflect(-view, n)), 0.0).rgb;
    vec3 pearl = mix(uCrestColor.rgb, vec3(1.0), 0.55);
    return seen * (0.7 + 0.7 * edge) + uWaterColor.rgb * (1.9 - 0.9 * edge) + pearl * (0.24 + 0.55 * edge);
}
"""
_SHEET_FRAGMENT = _HEAD + "layout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n" + """
in vec3 vWorld;
in vec3 vNormal;
in vec4 vSheet;
in vec3 vOwn;
uniform vec3 uEye;
float noiseOf(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float smoothNoise(vec2 p) {
    vec2 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(noiseOf(i), noiseOf(i + vec2(1, 0)), f.x), mix(noiseOf(i + vec2(0, 1)), noiseOf(i + vec2(1, 1)), f.x), f.y);
}
""" + _LIT + """
void main() {
    vec3 view = normalize(uEye - vWorld), n = normalize(vNormal);
    float edge, up = vSheet.y, t = vSheet.z;
    vec3 colour = thinWater(n, view, edge);
    float cover;
    if (vSheet.w < 0.0) {                                          // the column: a solid rod of water, its foot the lake's own
        cover = (0.30 + 0.55 * edge) * smoothstep(0.02, 0.30, up) * smoothstep(0.35, 0.45, t) * (1.0 - smoothstep(0.85, 1.0, t)) * vOwn.y;
    } else {
        // A film clear but for where it is seen along and where thicker water runs in its rim; it tears as it ages, from
        // the rim down, and its foot is the lake's own.
        float round_ = 6.2831853 * vSheet.x;
        vec2 ring = vec2(cos(round_), sin(round_)) * 2.6 + vOwn.x;
        float torn = 0.6 * smoothNoise(ring + vec2(0.0, up * 2.2)) + 0.4 * smoothNoise(ring * 2.3 + up * 4.1);
        float whole = smoothstep(-0.16, 0.22, torn + 0.55 - 0.95 * t - 0.42 * up * (0.4 + t));
        float bead = smoothstep(0.50, 0.84, up) * (1.0 - 0.6 * t), thick = smoothNoise(ring * 1.7 + up);
        cover = (0.07 + 0.62 * edge + 0.22 * thick * up + 0.34 * bead) * whole * smoothstep(0.0, 0.16, up) * (1.0 - smoothstep(0.70, 1.0, up)) * smoothstep(0.01, 0.12, vSheet.w);
        cover *= smoothstep(0.0, 0.08, t) * (1.0 - smoothstep(0.55, 1.0, t)) * vOwn.y;
        // A low one is a swelling of the water, soft all over; only a full crown has a rim to catch the light.
        cover *= mix(0.42, 1.0, vOwn.z) * mix(smoothstep(0.0, 0.6, 1.0 - up), 1.0, vOwn.z);
    }
    // Where it turns edge-on it ends within a pixel or two, not at a stair.
    float seen = abs(dot(n, view));
    cover *= mix(0.45, 1.0, smoothstep(0.0, 1.0, seen / max(2.0 * fwidth(seen), 1e-3)));
    if (cover < 0.003) discard;
    FragColor = vec4(min(colour, vec3(1.0)), cover);
    Emission = vec4(colour * cover * uGlow * 0.30, 0.0);
}
"""

_DROP_VERTEX = _HEAD + _SCENE + _LAKE + field_text.STRIKE_GLSL + _SPLASH + """
out vec3 vDrop;                // over the drop (x, y), how much of it shows
void main() {
    Splash s;
    vDrop = vec3(0.0);
    int which = gl_InstanceID % THROWN;
    if (!splashOf(gl_InstanceID / THROWN, s)) { gl_Position = NOWHERE; return; }
    float a = noiseOf(s.seed + 17.0 * float(which) + 0.7), b = noiseOf(s.seed + 23.0 * float(which) + 1.9), c = noiseOf(s.seed + 31.0 * float(which) + 4.3);
    float turn = (float(which) + 0.8 * a) / float(THROWN), t = s.age, size = s.wide * mix(0.018, 0.075, c * c * c * c), fall = 0.0;
    vec3 p, to;
    if (which == 0) {
        // The drop its middle throws back up, late, out of a full crown only.
        float own = clamp((t - 0.42) / 0.58, 0.0, 1.0);
        if (s.kind < 0.55 || own <= 0.0) { gl_Position = NOWHERE; return; }
        float high = 1.5 * s.tall * 4.0 * own * (1.0 - own);
        p = s.at + vec3(s.lean.x * high, high, s.lean.y * high);
        to = vec3(0.0, 1.0 - 2.0 * own, 0.0);
        size = s.wide * 0.085;
    } else {
        // The rest leave the rim, each at its own time, and fall as water falls.
        float left = 0.10 + 0.30 * b, own = (t - left) / (1.0 - left);
        float rim = rimOf(s, turn);
        if (own <= 0.0 || rim < 0.25) { gl_Position = NOWHERE; return; }
        Splash then = s;
        then.age = left;
        vec3 from = sheetAt(then, turn, 1.0);
        vec2 way = vec2(cos(6.2831853 * turn), sin(6.2831853 * turn));
        float up = s.tall * mix(0.9, 2.6, a) * (0.5 + rim), out_ = s.wide * mix(0.35, 1.5, b);
        p = from + vec3(way.x * out_ * own, up * own - (up + from.y) * own * own, way.y * out_ * own);
        to = vec3(way.x * out_, up - 2.0 * (up + from.y) * own, way.y * out_);
    }
    vec4 clip = basinClip(p);
    float pixel = pixelHere(clip.w), drawn = max(size, 0.75 * pixel);
    // Drawn out a little along its way.
    vec2 along = vec2(dot(to, uRight), dot(to, uUp));
    float fast = length(along);
    along = fast > 1e-6 ? along / fast : vec2(0.0, 1.0);
    vec2 corner = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.0 - 1.0;
    vec2 off = (corner.x * vec2(-along.y, along.x) + corner.y * along * (1.0 + min(3.0 * fast, 0.8))) * drawn;
    vDrop = vec3(corner, (size * size) / (drawn * drawn) * smoothstep(0.0, 0.1, t) * (1.0 - smoothstep(0.8, 1.0, t)) * smoothstep(0.6, 1.6, size / pixel + 0.7));
    gl_Position = overWater(p + off.x * uRight + off.y * uUp);
}
"""
_DROP_FRAGMENT = _HEAD + "layout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n" + """
in vec3 vDrop;
uniform vec3 uRight;
uniform vec3 uUp;
uniform vec3 uBack;
""" + _LIT + """
void main() {
    float r = dot(vDrop.xy, vDrop.xy);
    float cover = 1.0 - smoothstep(0.45, 1.0, r);
    if (cover * vDrop.z < 0.003) discard;
    vec3 n = normalize(vDrop.x * uRight + vDrop.y * uUp + sqrt(max(1.0 - r, 0.02)) * uBack);
    float edge;
    vec3 colour = thinWater(n, uBack, edge) + vec3(0.35) * smoothstep(0.70, 1.0, dot(n, normalize(uUp * 0.8 + uBack * 0.7 - uRight * 0.3)));
    cover *= vDrop.z * (0.45 + 0.20 * edge);
    FragColor = vec4(min(colour, vec3(1.0)), cover);
    Emission = vec4(colour * cover * uGlow * 0.35, 0.0);
}
"""

_FALLING_VERTEX = _HEAD + _SCENE + """
out vec3 vStreak;              // across, along, how much of it shows
void main() {
    float n = float(gl_InstanceID);
    vStreak = vec3(0.0);
    float a = noiseOf(n + 0.3), b = noiseOf(n + 5.1), c = noiseOf(n + 11.9), d = noiseOf(n + 17.3);
    if (a > rain_look.x) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    // In a slab of air before the eye, nearer ones faster over the picture; each falls again somewhere else.
    float pace = mix(2.0, 2.8, c), high = 1.1, turn = clockTurns(uTime, pace / high, 7.0 * d), own = floor(turn), t = fract(turn);
    float across = noiseOf(n + 3.0 * mod(own, 512.0) + 0.7) * 2.0 - 1.0, away = mix(0.35, 3.2, noiseOf(n + 7.0 * mod(own, 512.0) + 2.9));
    vec3 ahead = normalize(vec3(-uBack.x, 0.0, -uBack.z) + vec3(1e-5, 0.0, 0.0)), side = vec3(-ahead.z, 0.0, ahead.x);
    vec3 p = vec3(uEye.x, 0.0, uEye.z) + ahead * away + side * across * away * uTan.x * 1.15;
    p.y = max(uEye.y, 0.0) + high * (0.55 - t);
    float long_ = mix(0.035, 0.085, b), pixel = pixelHere(away), wide = 0.55 * max(pixel, 0.0006);
    if (p.y < 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    vec2 corner = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.0 - 1.0;
    p += side * (corner.x * 1.5 * wide + 0.05 * long_ * corner.y) + vec3(0.0, 0.5 * long_ * corner.y, 0.0);
    vStreak = vec3(corner, mix(0.35, 1.0, d) * smoothstep(0.35, 0.7, away) * (1.0 - smoothstep(2.0, 3.2, away)));
    gl_Position = basinClip(p);
}
"""
_FALLING_FRAGMENT = _HEAD + "layout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n" + """
in vec3 vStreak;
uniform vec4 uCrestColor;
uniform vec4 uHorizonColor;
void main() {
    float cover = (1.0 - vStreak.x * vStreak.x) * smoothstep(-1.0, 0.5, -vStreak.y) * (1.0 - smoothstep(0.6, 1.0, -vStreak.y)) * vStreak.z * 0.20;
    if (cover < 0.002) discard;
    FragColor = vec4(mix(mix(uHorizonColor.rgb, uCrestColor.rgb, 0.4), vec3(1.0), 0.45), cover);
    Emission = vec4(0.0);
}
"""

# Farther off than the field's rings can be told apart, every strike is a flick of light over a ring a few pixels wide: half
# of the instances stand up, half lie on the water, two and two of the same strike. Land hides those that fall on it.
_FAR_VERTEX = _HEAD + _SCENE + _LAKE + f"""
const float HALF_WIDE = {SHOCKWAVE_HALF_WIDTH!r}, DEEP = {SHOCKWAVE_DEPTH!r};
""" + """
out vec4 vFar;                 // across, along, 1 a ring or 0 a flick, how much of it shows
void main() {
    float n = float(gl_InstanceID / 2);
    bool ring = (gl_InstanceID & 1) == 1;
    vFar = vec4(0.0);
    if (noiseOf(n + 0.7) > rain_look.x) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    float turn = clockTurns(uTime, 1.0 / mix(0.55, 1.0, noiseOf(n + 3.3)), 9.0 * noiseOf(n + 8.1)), own = mod(floor(turn), 512.0), t = fract(turn);
    float size = noiseOf(n + 5.0 * own + 1.3);
    vec3 at = vec3((2.0 * noiseOf(n + 11.0 * own + 0.4) - 1.0) * HALF_WIDE, 0.0, -DEEP * noiseOf(n + 13.0 * own + 6.7));
    at.y = lakeAt(at.xz) + 0.004;
    float away = length(at - uEye), pixel = pixelHere(away), here = smoothstep(1.0, 1.8, away);
    vec2 corner = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.0 - 1.0;
    if (here <= 0.0 || (!ring && t > 0.35)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    if (ring) {
        float reach = mix(0.03, 0.085, size) * (0.25 + 0.75 * sqrt(t));
        at += vec3(corner.x, 0.0, corner.y) * (reach + 1.5 * pixel);
        vFar = vec4(corner * (1.0 + 1.5 * pixel / reach), 1.0 + reach / pixel, here * (1.0 - t) * (1.0 - t) * mix(0.35, 0.9, size));
    } else {
        float up = t / 0.35, high = max(mix(0.004, 0.024, size * size * size) * sin(3.1415927 * up), 1.2 * pixel), wide = max(mix(0.45, 1.5, noiseOf(n + 2.0 * own + 9.4)) * high, 1.1 * pixel);
        at += uRight * corner.x * wide + vec3(0.0, high * (0.5 + 0.5 * corner.y), 0.0);
        vFar = vec4(corner, 0.0, here * (1.0 - up * up) * mix(0.35, 1.0, size));
    }
    gl_Position = basinClip(at);
}
"""
_FAR_FRAGMENT = _HEAD + "layout(location=0) out vec4 FragColor;\nlayout(location=1) out vec4 Emission;\n" + """
in vec4 vFar;
uniform vec4 uCrestColor;
uniform float uGlow;
void main() {
    float cover;
    if (vFar.z > 0.5) {
        float r = length(vFar.xy), wide = 1.1 / (vFar.z - 1.0) + 0.05, off = (r - 0.92) / wide;
        cover = 0.55 * exp(-off * off) * (0.45 + 0.55 * abs(vFar.y) / max(r, 0.01));
    } else {
        vec2 at = vec2(vFar.x, 0.5 + 0.5 * vFar.y);                // a puff, wide at the water and ragged above
        cover = 0.75 * exp(-4.0 * at.x * at.x * (1.0 + 1.5 * at.y)) * (1.0 - at.y) * (1.0 - at.y) * smoothstep(0.0, 0.2, at.y) * (1.0 - at.x * at.x);
    }
    cover *= vFar.w;
    if (cover < 0.004) discard;
    vec3 colour = mix(uCrestColor.rgb, vec3(1.0), 0.45);
    FragColor = vec4(colour, cover);
    Emission = vec4(colour * cover * uGlow * 0.25, 0.0);
}
"""

#: The draws of the field's own strikes, and all that stand on the lake as its waves move it.
OF_FIELD, ON_LAKE = ("crown", "drops"), ("crown", "drops", "far")
#: Each draw: (its vertices an instance, its instances, the topology).
DRAWS = {"crown": (6*CROWN_AROUND*CROWN_UP, 2*STANDING, "triangles"), "drops": (4, STANDING*THROWN, "triangle_strip"),
         "falling": (4, STREAKS, "triangle_strip"), "far": (4, FAR, "triangle_strip")}
_TEXTS = AsWritten({"crown_vertex": _SHEET_VERTEX, "crown": _SHEET_FRAGMENT, "drops_vertex": _DROP_VERTEX, "drops": _DROP_FRAGMENT,
                    "falling_vertex": _FALLING_VERTEX, "falling": _FALLING_FRAGMENT, "far_vertex": _FAR_VERTEX, "far": _FAR_FRAGMENT})


@functools.cache
def draw_sources(name: str) -> tuple[str, str]:
    """A draw's converted stages, their one block holding the basin's members under the basin's names."""
    vertex, (fragment,), _layout = portable_program(_TEXTS[f"{name}_vertex"], (_TEXTS[name],), block=f"Neon{name.title()}", samplers=NEON_SAMPLERS)
    return vertex, fragment


def rain_values(amount: float, drop: float, drive: float) -> tuple[float, float]:
    """Strikes a second and how deep the deepest rolled one dents, for Rain, Drop Size and the music's drive (0 to 1):
    loud passages rain harder, more than they rain larger."""
    return (RATE*amount*(.35+.65*amount)*(1.+1.4*drive), DEEPEST*(.35+.95*drop)*(1.+.35*drive))


assert SHOCKWAVE_HALF_WIDTH*2. <= FIELD.cells[0]*FIELD.cell and SHOCKWAVE_DEPTH <= FIELD.cells[1]*FIELD.cell

__all__ = ["DRAWS", "OF_FIELD", "ON_LAKE", "STREAKS", "draw_sources", "field_sources", "rain_values"]
