"""The street of Concrete Rain (step 3b, ``Docs/Tasks/Design/Concrete_Rain.md``): one text that says how far the nearest thing
is and what it is made of, and the compute entries that march it into kept images.

``volume_text``: the distance held once in a volume, for every ray but the eye's. Which band of rows and which sample come
next is kept beside the images (``concrete_past.progress_text``), so a record that was never drawn loses nothing.
``rays_text``: where the eye's rays through that band of the view end, one more sample of each place. ``stuff_text``: what is there.
``street_text``: the light it gives, mixed into the street's (its alpha the share of ground whose mirror part the frame draws), into how
much of each lamp reaches a place and, at the first sample, the ground's normal, film and depth. ``rays_mirror_text`` and
``mirror_text``: the same place from under the road, half size, without the lamps' discs. All stop when their counter does."""
from __future__ import annotations

from core.settings.concrete_rain_streets import LAMPS
from rendering.gl_programs.concrete_past import LATE, PAST_GLSL, PAST_MIRROR_GLSL, SEEN_GLSL, SHINES_GLSL, STATE_GLSL, WORTH
from rendering.gl_programs.concrete_view import BLOCK, HASH_GLSL, LIVE_GLSL, LOCAL, MIRROR_WIDER, VERSION, VIEW_GLSL, VIEW_MEMBERS

#: The volumes: a corner, their size in metres and their cells (5 cm near, 32 cm for the rest). Each holds the street twice, one
#: behind the other: as every later ray sees it, and with all that the eye's own can meet but the road (``clearOf``).
NEAR = ((-5.0, -0.5, -6.0), (14.0, 6.0, 16.0), (280, 120, 320))
FAR = ((-45.0, -1.0, -8.0), (115.0, 28.0, 124.0), (360, 90, 384))
#: What every place is told in: numbers and noise, shapes; how a ray finds it; how light falls. A place itself (what stands where, of
#: what, its lamps and its air) is ``CORNER_*`` here and ``concrete_alley``.
NUMBERS_GLSL = """
const float PI = 3.14159265;
// ---- numbers
uint gSeed;
float rnd() { gSeed = gSeed * 747796405u + 2891336453u; uint v = ((gSeed >> ((gSeed >> 28u) + 4u)) ^ gSeed) * 277803737u; return float((v >> 22u) ^ v) / 4294967296.0; }
""" + HASH_GLSL + """bool gCoarse = false, gRoadless = false; float gPane = 0.0;      // rays that are not the eye's see the street without its fine grain; how much of a voice what was just met takes: a lit window, not the street's own (``stuffAt``)
// How far the nearest thing can be at most, where a volume has said so: what is farther than that is not asked for (``map``).
float gNear = 1e3;
// The street asks for some things only from near by. The volume the eye's rays run through may not: they would run past them.
#ifdef STREET_VOLUME
#define ALL_OF_IT gRoadless
#else
#define ALL_OF_IT false
#endif
#ifdef NOISE_KEPT      // what every frame draws reads the noise's corners from tables (``noise_text``), four to a texel
float vnoise(vec2 p) { if (gCoarse) return 0.5; ivec2 c = ivec2(floor(p)); vec2 f = p - vec2(c); f = f * f * (3.0 - 2.0 * f); vec4 h = texelFetch(uNoise, (c + NOISE_FLAT / 2) & (NOISE_FLAT - 1), 0);
    h.xy = mix(h.xz, h.yw, f.x); return mix(h.x, h.y, f.y); }
float vnoise3(vec3 p) { if (gCoarse) return 0.5; ivec3 c = ivec3(floor(p)); vec3 f = p - vec3(c); f = f * f * (3.0 - 2.0 * f); c += NOISE_DEEP / 2;
    vec4 h = mix(texelFetch(uNoiseDeep, c & (NOISE_DEEP - 1), 0), texelFetch(uNoiseDeep, (c + ivec3(0, 0, 1)) & (NOISE_DEEP - 1), 0), f.z); h.xy = mix(h.xz, h.yw, f.x); return mix(h.x, h.y, f.y); }
#else
float vnoise(vec2 p) { if (gCoarse) return 0.5; ivec2 c = ivec2(floor(p)); vec2 f = p - vec2(c); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(h3(ivec3(c, 7)).x, h3(ivec3(c + ivec2(1, 0), 7)).x, f.x), mix(h3(ivec3(c + ivec2(0, 1), 7)).x, h3(ivec3(c + ivec2(1), 7)).x, f.x), f.y); }
float vnoise3(vec3 p) { if (gCoarse) return 0.5; ivec3 c = ivec3(floor(p)); vec3 f = p - vec3(c); f = f * f * (3.0 - 2.0 * f); float r = 0.0;
    for (int i = 0; i < 8; ++i) { ivec3 o = ivec3(i & 1, (i >> 1) & 1, i >> 2); vec3 w = mix(1.0 - f, f, vec3(o)); r += w.x * w.y * w.z * h3(c + o).x; } return r; }
#endif
float fbm(vec2 p) { if (gCoarse) return 0.48; float s = 0.0, a = 0.5; for (int i = 0; i < 5; ++i) { s += a * vnoise(p); p = mat2(0.8, 0.6, -0.6, 0.8) * p * 2.03 + 17.3; a *= 0.5; } return s; }
float fbm3(vec3 p) { if (gCoarse) return 0.47; float s = 0.0, a = 0.5; for (int i = 0; i < 4; ++i) { s += a * vnoise3(p); p = p * 2.03 + 11.7; a *= 0.5; } return s; }
// nearest two of scattered points: (first, second, id)
vec3 cells(vec2 p) { ivec2 c = ivec2(floor(p)); vec2 f = p - vec2(c); vec3 r = vec3(9.0, 9.0, 0.0);
    for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) { vec3 h = h3(ivec3(c + ivec2(x, y), 3)); float d = length(vec2(x, y) + 0.15 + 0.7 * h.xy - f);
        if (d < r.x) r = vec3(d, r.x, h.z); else if (d < r.y) r.y = d; } return r; }
float smin(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
float box(vec3 p, vec3 b, float r) { vec3 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r; }
float capsule(vec3 p, vec3 a, vec3 b, float r) { vec3 q = p - a, d = b - a; return length(q - d * clamp(dot(q, d) / dot(d, d), 0.0, 1.0)) - r; }
float tube(vec3 p, float r, float h) { vec2 d = vec2(length(p.xz) - r, abs(p.y) - h); return min(max(d.x, d.y), 0.0) + length(max(d, 0.0)); }
"""
#: Where the stone stands in the road's water: the water's own question, so it is no part of ``STREET_GLSL``, whose packs take
#: a driver half a minute to compile. Another street has its own (``concrete_alley``).
SHORE_GLSL = """
vec3 shoreAt(vec2 p) {      // how far the stone stands from this water, and which way it looks
    vec2 d = TURN * p - vec2(0.45, 5.1) + CORNER, o = max(d, 0.0); float far = length(o);
    return vec3(far + min(max(d.x, d.y), 0.0) - CORNER, (far > 1e-4 ? o / far : d.x > d.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0)) * TURN);
}
"""
#: A place's lamps and the glow that hangs round them, pieces of its text that ``concrete_past`` also reads alone. Another
#: street has its own.
LAMPS_GLSL = """
struct Lamp { vec3 at; float size; vec3 light; };   // light: power over the ball's own disc
const int LAMPS = 8;
const vec3 AMBER = vec3(1.0, 0.27, 0.036), COOL = vec3(0.07, 0.46, 1.0);
#ifndef SPRAY
#define SPRAY(pace) ((pace) * 0.0)
#endif
#ifndef LIT
#define LIT(i) LAMP[i].light      // a frame's own passes put the lamps' colours of the moment in here
#endif
const Lamp LAMP[LAMPS] = Lamp[LAMPS](      // the street lamp, two down the road, one down the side street; two cool ones; the light behind the eye and over the wall
    Lamp(vec3(8.9, 6.3, 22.8), 0.19, AMBER * 3600.0),
    Lamp(vec3(25.0, 6.4, 48.0), 0.21, AMBER * 1800.0),
    Lamp(vec3(-9.4, 4.65, 30.0), 0.145, AMBER * 1100.0),
    Lamp(vec3(25.0, 4.4, 36.0), 0.17, COOL * 420.0),
    Lamp(vec3(42.0, 4.9, 74.0), 0.24, AMBER * 1900.0),
    Lamp(vec3(3.6, 4.4, -2.4), 0.16, vec3(1.0, 0.50, 0.21) * 1500.0),
    Lamp(vec3(27.6, 5.0, 66.0), 0.16, COOL * 260.0),
    Lamp(vec3(-0.35, 4.3, 0.9), 0.13, vec3(1.0, 0.50, 0.21) * 620.0));
"""
HUNG_GLSL = """
bool seen(int i) { return true; }      // whether an eye may meet the lamp itself
vec3 hung(vec3 o, vec3 v, float t) {      // the glow of the lamps in the air from o to t along v, in closed form
    vec3 sum = vec3(0.0);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 q = LAMP[i].at - o; float b = dot(q, v), h = sqrt(max(dot(q, q) - b * b, 0.02));
        sum += (i == 3 || i == 6 ? 5.5 : 1.0) * (i == 1 || i == 4 || i == 6 ? 1.15 : i == 0 ? 0.62 : 0.85) * LIT(i) * LAMP[i].size * LAMP[i].size * PI * (atan((t - b) / h) + atan(b / h)) / h * (0.45 + 3.2 * exp(-2.6 * h * h)) / (1.0 + 0.30 * h * h);
    }
    return sum * 0.000045;
}
vec3 clear(float t) { return vec3(exp(-0.005 * t - 0.012 * max(t - 25.0, 0.0))); }
// Lamps, signals, signs and the lights of a car or two, too far to be anything but discs in the mist: where, how large, what colour.
const int FAR_LIGHTS = 11;
const vec4 FAR_LIGHT[FAR_LIGHTS] = vec4[FAR_LIGHTS](vec4(33.6, 5.0, 66.0, 0.13), vec4(33.0, 5.0, 98.0, 0.10), vec4(27.0, 5.0, 112.0, 0.08), vec4(20.5, 4.9, 84.0, 0.11), vec4(-19.0, 5.1, 68.0, 0.13), vec4(-1.0, 5.0, 78.0, 0.12),
    vec4(35.9, 0.75, 96.0, 0.07), vec4(37.1, 0.75, 96.0, 0.07), vec4(29.6, 0.70, 104.0, 0.09), vec4(30.9, 0.70, 104.0, 0.09), vec4(35.8, 3.4, 65.0, 0.10));
const vec3 FAR_GLOW[FAR_LIGHTS] = vec3[FAR_LIGHTS](AMBER * 22.0, AMBER * 24.0, AMBER * 20.0, AMBER * 16.0, AMBER * 18.0, AMBER * 16.0,
    vec3(1.0, 0.045, 0.012) * 7.0, vec3(1.0, 0.045, 0.012) * 7.0, vec3(1.0, 0.60, 0.26) * 9.0, vec3(1.0, 0.60, 0.26) * 9.0, COOL * 9.0);
vec3 farLights(vec3 o, vec3 v, float t) {
    vec3 sum = vec3(0.0); for (int i = 0; i < FAR_LIGHTS; ++i) { vec4 l = FAR_LIGHT[i]; vec3 q = l.xyz - o; float b = dot(q, v); if (b < 0.0 || b > t + 1.0) continue; float d2 = dot(q, q) - b * b; if (d2 < l.w * l.w) sum += FAR_GLOW[i] * clear(b); sum += FAR_GLOW[i] * l.w * l.w * 0.200 / (d2 + 0.30) / (1.0 + 0.25 * d2) * clear(b); }
    return sum;
}
bool farDisc(vec3 o, vec3 v, float t) {      // whether one of the far lights itself is seen there
    for (int i = 0; i < FAR_LIGHTS; ++i) { vec3 q = FAR_LIGHT[i].xyz - o; float b = dot(q, v), wide = FAR_LIGHT[i].w + 0.010 * b; if (b > 0.0 && b < t && dot(q, q) - b * b < wide * wide) return true; }
    return false;
}
"""
CORNER_GLSL = """
// ---- the place. x right, y up, z away; metres.
const float ROOF = 16.0;      // nothing stands higher
const float SMEAR = 1.0, RIMS = 0.0, GREY = 1.0, CRESTS = 1.0, RIPPLES = 1.0, BROKEN = 1.0, FACETS = 0.0, STANDING = 0.0, SHOWS = 1.0, VEIL = 1.0, HELD = 1.0, LENS = 1.0, BENDS = 36.0; const vec4 RAIN = vec4(1.0, 1.0, 1.0, 1.1); const vec3 BOLD = vec3(6.0, 1.30, 1.0); const vec4 SPLASH = vec4(1.0, 1.0, 0.0, 1.0);      // how far wet air smears what is far; what light wet edges take; the night's grey in the water and in a ring's crest; how high the rain's rings stand; how finely the water breaks a light, and the picture in it; how much shows on water standing deep; how clearly the street stands in it; the rain's light where no lamp gives any; the rain's splashes: their light, how far out they go, how many are jets still joined to the water, how heavy
const float KERB_H = 0.16, KERB_W = 0.30, CORNER = 1.7;
const mat2 TURN = mat2(0.9848, 0.1736, -0.1736, 0.9848);
const int ROAD = 1, SLAB = 2, KERB = 3, IRON = 4, ZINC = 5, WALL = 6, HOUSE = 7, GLOW = 8, POST = 9, FRAME = 11, PAVE = 12, GRASS = 13;
const mat2 HOUSE_TURN = mat2(0.8387, 0.5446, -0.5446, 0.8387);
""" + LAMPS_GLSL + """// the pavement from above: how far outside its edge; and how far along it
vec2 pavement(vec2 p) {
    vec2 q = TURN * p - vec2(-19.55, -14.9), b = vec2(20.0, 20.0);         // its corner at (0, 5.4) of the turned street
    vec2 d = q - b + CORNER;
    float out_ = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - CORNER;
    float along = d.x > 0.0 && d.y > 0.0 ? atan(d.y, d.x) * CORNER : d.y <= 0.0 && d.x > d.y ? d.y : CORNER * PI / 2.0 - d.x;
    return vec2(out_, along);
}
const vec2 SETT = vec2(0.62, 0.88);
vec2 settAt(vec2 p) { vec2 q = TURN * p / SETT; q.y += 0.5 * mod(floor(q.x), 2.0) + 0.21 * h3(ivec3(int(floor(q.x)), 3, 77)).x; return q; }
float roadHeight(vec2 p, float edge) {
    float crown = 0.07 * (1.0 - exp(-max(edge, 0.0) * 0.5)) - 0.012;
    vec2 g = TURN * p - vec2(0.86, 2.95);
    float dip = 0.016 * exp(-dot(g * vec2(1.6, 1.0), g * vec2(1.6, 1.0)) * 2.2) + 0.010 * smoothstep(0.34, 0.26, edge);
    return crown + 0.010 * (fbm(p * 0.8) - 0.5) - dip;
}
const vec3 PIT_AT = vec3(0.86, -0.2, 2.95), PIT = vec3(0.29, 0.26, 0.40);      // the grate's
// How far a ray goes to the road, just above it as a march would end (1e3: never); down the grate to the road's cut side. One that
// rises meets it only if it starts under its crown, as the picture from under the road does: there the water shows the road itself.
float roadAlong(vec3 o, vec3 v, float from) {
    vec3 r; float t = from;
    if (v.y > -1e-4) {
        for (int i = 0; i < 40; ++i) { r = o + v * t; if (r.y > 0.07) break; float high = r.y - roadHeight(r.xz, pavement(r.xz).x); r.xz = TURN * r.xz; high = max(high, -box(r - PIT_AT, PIT, 0.01)); if (high < 0.0004 + 0.00025 * t) return t; if (v.y > 0.09) break; t += high / (0.10 - v.y); }      // the road rises less than one in ten
        return 1e3;
    }
    t = max((0.05 - o.y) / v.y, 0.0); float over = 1.0 + 0.5 * max(v.y, -1.0);
    for (int i = 0; i < 4; ++i) { vec2 at = o.xz + v.xz * t; t = max((roadHeight(at, pavement(at).x) + over * (0.0004 + 0.00025 * t) - o.y) / v.y, 0.0); }
    r = o + v * t; r.xz = TURN * r.xz; r -= PIT_AT; if (box(r, PIT, 0.01) >= 0.0) return t;
    vec3 w = v; w.xz = TURN * w.xz; w = (sign(w) * PIT - r) / (w + vec3(lessThan(abs(w), vec3(1e-6))) * 1e-6); return t + max(min(w.x, min(w.y, w.z)) - 0.0004 - 0.00025 * t, 0.0);
}
float mapGround(vec3 p, out int id) {
    vec2 edge = pavement(p.xz);
    float d = gCoarse || gRoadless ? 1e3 : p.y - roadHeight(p.xz, edge.x);      // the coarse street has no road: seek() knows it as a plane, march() goes to it by itself
    id = ROAD;
    if (ALL_OF_IT || edge.x < 0.4 && p.y < 0.6 && max(edge.x - 0.03, p.y - 0.20) < gNear) {
        // kerbstones
        float stone = edge.y / 0.92, k = floor(stone), seam = (0.5 - abs(stone - k - 0.5)) * 0.92;
        vec3 h = h3(ivec3(int(k), 5, 1));
        float chip = smoothstep(0.64, 0.78, fbm3(p * vec3(5.0, 7.0, 5.0) + 3.0)) * smoothstep(0.045, 0.0, abs(edge.x) + abs(KERB_H - p.y));
        float worn = 0.0050 * fbm3(p * 7.0) + 0.0022 * fbm3(p * 26.0) + 0.012 * chip;
        float groove = 0.022 * exp(-seam * seam / 0.00012) + 0.018 * smoothstep(0.045, 0.0, seam) * vnoise3(p * 31.0);
        vec2 w = vec2(max(edge.x + (h.x - 0.5) * 0.026, -KERB_W - 0.020 - edge.x), p.y - KERB_H - (h.y - 0.5) * 0.024 - edge.x * (h.z - 0.5) * 0.06) + worn + groove + 0.030;
        float kerb = min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.030;
        vec2 front = vec2(edge.x + (h.x - 0.5) * 0.026, p.y - KERB_H - (h.y - 0.5) * 0.024); kerb = max(kerb, dot(front + vec2(0.020 + 0.014 * vnoise3(p * 3.1) + 0.003 * vnoise3(p * 11.0) + groove + 0.022 * chip, 0.0), normalize(vec2(1.0, 1.25))));
        if (gCoarse) kerb += 0.012;
        if (kerb < d) { d = kerb; id = KERB; }
        // slabs
        vec2 q = settAt(p.xz);
        ivec2 c = ivec2(floor(q)); vec2 f = (0.5 - abs(q - vec2(c) - 0.5)) * SETT;
        vec3 g = h3(ivec3(c, 11));
        float s = min(f.x, f.y), top = KERB_H - 0.004 + (g.x - 0.5) * 0.013 + dot(q - vec2(c) - 0.5, g.yz - 0.5) * 0.030;
        top -= 0.0075 * exp(-s * s / 0.000050) + 0.0048 * pow(1.0 - smoothstep(0.0, 0.034, s), 2.0) + 0.007 * fbm(p.xz * 9.0) + 0.0022 * fbm(p.xz * 47.0) + 0.018 * smoothstep(0.66, 0.8, fbm(p.xz * 5.1 + 9.0)) * (1.0 - smoothstep(0.02, 0.09, s));
        // a crack across some
        float crack = abs(dot(q - vec2(c) - 0.5, normalize(g.xy - 0.5)) + 0.06 * (fbm(p.xz * 6.0) - 0.5));
        if (g.z > 0.86) top -= 0.0025 * exp(-crack * crack / 0.00008);
        float slab = max(p.y - top, edge.x + KERB_W + 0.005);
        if (gCoarse) slab += 0.014;
        if (slab < d) { d = slab; id = SLAB; }
    }
    // the grate: a pit in the gutter with iron bars over it
    vec3 r = p; r.xz = TURN * p.xz; r -= vec3(PIT_AT.x, 0.0, PIT_AT.z);
    float pit = box(r - vec3(0, PIT_AT.y, 0), PIT, 0.01);
    if (ALL_OF_IT || pit < 0.3 && pit - 0.02 < gNear) {
        if (id == ROAD) d = max(d, -pit);
        float shell = max(abs(pit + 0.012) - 0.02, r.y + 0.008 + 0.004 * vnoise3(p * 7.0));
        vec3 a = r; a.z -= 0.128 * clamp(round(a.z / 0.128), -3.0, 3.0);
        float bars = box(a - vec3(0, -0.032 + 0.004 * vnoise3(p * 9.0), 0), vec3(0.28, 0.022, 0.024), 0.008);
        a = r; a.x -= 0.145 * clamp(round(a.x / 0.145), -1.0, 1.0);
        bars = min(bars, box(a - vec3(0, -0.034 + 0.004 * vnoise3(p * 9.0), 0), vec3(0.022, 0.020, 0.39), 0.008));
        bars = min(bars, shell) + 0.003 * vnoise3(p * 60.0);
        if (bars < d) { d = bars; id = IRON; }
    }
    return d;
}
const vec3 PIPE = vec3(-0.66, 0.03, 2.97); const float PIPE_LIGHT = 0.56;      // of what the pipe was built with: a fifth darker as the picture shows it
// The pier's skin: sand and small stones bared by the weather, pits, places where it has come away.
const mat3 ASKEW = mat3(0.36, 0.48, -0.80, -0.80, 0.60, 0.0, 0.48, 0.64, 0.60);      // each size of grain turned from the last, so none shows the noise's own grid
float bare(vec3 p) { return smoothstep(0.525, 0.56, fbm3(ASKEW * p * vec3(3.4, 3.0, 3.4) + 11.0) + 0.07 * (fbm3(p * 37.0) - 0.5)); }
float spalls(vec3 p) {      // where a hand's breadth of it has come off: how deep (0..1)
    const vec4 AT[5] = vec4[5](vec4(-0.40, 1.62, 0.085, 1.5), vec4(-0.97, 1.36, 0.070, 1.0), vec4(-0.335, 0.60, 0.060, 1.7), vec4(-0.52, 2.42, 0.075, 0.8), vec4(-1.02, 0.50, 0.050, 1.2)); float deep = 0.0;
    for (int i = 0; i < 5; ++i) { vec2 d = (p.xy - AT[i].xy) * vec2(AT[i].w, 1.0); float r = length(d); if (r > 2.0 * AT[i].z) continue; deep = max(deep, smoothstep(0.06, -0.10, r / AT[i].z - 1.0 + 1.5 * (fbm3(p * 15.0 + float(i) * 7.0) - 0.5) + 0.35 * (vnoise3(p * 60.0) - 0.5))); }
    return deep;
}
float pits(vec3 p) {      // small round holes the air left in it
    float deep = 0.0; for (int k = 0; k < 2; ++k) { vec3 q = ASKEW * p * (k == 0 ? 34.0 : 71.0) + 3.7 * float(k); ivec3 c = ivec3(floor(q)); vec3 h = h3(c + 19 * k), g = h3(c + 190); if (h.z < 0.96 - 0.52 * smoothstep(0.42, 0.66, vnoise3(p * 5.5 + 7.0))) continue; float r = mix(0.07, 0.42, pow(h.x, 4.0) + 0.15 * h.y); deep = max(deep, smoothstep(1.0, 0.55, length(q - vec3(c) - mix(vec3(0.34), vec3(0.66), g)) / r)); } return deep;
}
float grit(vec3 p, float bare_) {
    vec3 a = ASKEW * p, b = ASKEW * a, c = ASKEW * b; float lumps = fbm3(a * 19.0), stones = vnoise3(b * 135.0), sand = vnoise3(c * 290.0);
    return 0.75 * lumps + mix(0.26, 0.62, bare_) * stones * (0.5 + stones) + mix(0.20, 0.30, bare_) * sand - 0.9 * pits(p) - 1.5 * bare_;
}
// A far wall's stone: courses with each block its own tone, soaked runs under every ledge, grain with a lit side; about 1 on the whole.
float stonework(vec3 q, float u, float size) {
    float row = q.y / (0.40 * size), k = floor(row), along = u / (0.86 * size) + 0.5 * mod(k, 2.0), own = h3(ivec3(int(floor(along)), int(k), 44)).x; vec2 f = 0.5 - abs(fract(vec2(along, row)) - 0.5); float joint = smoothstep(0.055, 0.0, min(f.x * 2.1, f.y)) * (0.35 + 0.9 * vnoise3(q * 3.0));
    vec3 a = ASKEW * q / size, d = ASKEW * vec3(0.035, 0.028, -0.012); float g = 0.8 * fbm3(a * 17.0) + 0.5 * vnoise3(a * 58.0), h = 0.8 * fbm3((a + 0.5 * d) * 17.0) + 0.5 * vnoise3((a + 0.5 * d) * 58.0);
    float runs = smoothstep(0.42, 0.68, fbm3(vec3(u * 3.4 / size, q.y * 0.22 / size, 3.0))) * (0.4 + 0.6 * smoothstep(0.35, 0.60, fbm3(q * 0.7 / size + 5.0)));
    return (0.74 + 0.56 * own) * (1.0 - 0.58 * joint) * clamp(1.0 + 1.5 * (g - h), 0.45, 1.6) * (1.0 - 0.60 * runs) * 1.02;
}
float beads(vec3 a) {      // drops standing on the steel: how high here (0..1)
    vec2 u = vec2(atan(a.z, a.x) * 0.064, a.y) / 0.0085; u.x += 2.6 * vnoise(vec2(a.y * 19.0, 3.0)) + 1.1 * vnoise(vec2(a.y * 47.0, 9.0)); u.y += 9.0 * h3(ivec3(int(floor(u.x)), 4, 62)).x; ivec2 c = ivec2(floor(u)); vec3 h = h3(ivec3(c, 61)); if (h.z < 0.80) return 0.0;
    float r = mix(0.12, 0.34, h.x * h.x); vec2 d = (u - vec2(c) - mix(vec2(r), vec2(1.0 - r), h.yx)) * vec2(1.0, 0.82); float k = max(1.0 - dot(d, d) / (r * r), 0.0); return k * (2.0 - k) * r / 0.34;
}
float flaked(vec3 p) { return -0.045 + fbm3(ASKEW * p * vec3(15.0, 9.0, 15.0) + 5.0) + 0.16 * (vnoise3(p * 90.0) - 0.5) + 0.10 * smoothstep(0.75, 0.15, p.y - KERB_H); }      // where the post's paint has come off (over .53)
float mapNear(vec3 p, inout int id, float d) {
    // the wall at the left with its plinth
    vec3 q = p - vec3(-2.36, 0.0, 3.95); q.x += 0.52 * (p.z - 3.2);
    float wall = box(q - vec3(0, 4.0, 0), vec3(2.0, 4.2, 0.75), 0.02) * 0.88;
    if (ALL_OF_IT || wall < 0.5 && wall - 0.20 < gNear) {
        float blocks = abs(fract(p.x / 0.9 + 0.3) - 0.5) * 0.9;
        float chips = smoothstep(0.60, 0.74, fbm3(p * vec3(4.0, 5.0, 4.0) + 7.0)) * smoothstep(0.10, 0.0, abs(p.y - 0.87));
        float pits = 0.0010 * smoothstep(0.82, 0.94, vnoise3(p * 110.0)) + 0.0016 * smoothstep(0.93, 0.98, vnoise3(p * 40.0 + 5.0));
        float foot = box(q - vec3(0, 0.45, 0), vec3(2.11, 0.42, 0.93), 0.035) * 0.88 + 0.012 * exp(-pow(0.45 - blocks, 2.0) / 0.00004) + 0.012 * fbm3(p * 6.0) + 0.030 * chips + pits;
        { float b_ = 0.0040 * bare(p) + (gCoarse ? 0.0 : (0.0150 + 0.006 * vnoise3(p * 45.0)) * spalls(p)); foot += b_; wall += b_; }
        wall = min(wall + 0.008 * fbm3(p * 5.0) + 0.0015 * smoothstep(0.010, 0.0, abs(fract(p.y / 1.55 + 0.33) - 0.5) * 1.55) + pits, foot);
    }
    if (wall < d) { d = wall; id = WALL; }
    // the pipe
    vec3 a = p - PIPE;
    float near = length(a.xz) - 0.9;
    if (near > 0.3) { if (near < d) d = min(d, near); }
    else if (near + 0.5 < gNear) {
        const vec3 OUT = vec3(0.864, 0.0, -0.503);
        float t = capsule(a, vec3(0, 0.70, 0), vec3(0, 9.0, 0), 0.064);
        vec3 lip = OUT * 0.22 + vec3(0, 0.42, 0), dir = normalize(OUT * 0.20 - vec3(0, 0.13, 0)), start = vec3(0, 0.64, 0), turn_ = lip - dir * 0.19, was = start;
        for (int i = 1; i <= 5; ++i) { float k = float(i) / 5.0; vec3 at = mix(mix(start, turn_, k), mix(turn_, lip, k), k); t = smin(t, capsule(a, was, at, 0.0615), 0.008); if (i == 3) { vec3 way = normalize(at - was); t = min(t, max(length(a - at) - 0.0655, abs(dot(a - at, way)) - 0.0028)); } was = at; }
        float beyond = dot(a - lip, dir);
        t = max(t, beyond);
        t = max(t, -(length(a - lip - dir * beyond) - 0.0525 + max(-beyond - 0.12, 0.0)));
        t = min(t, max(abs(length(a - lip - dir * beyond) - 0.0592) - 0.0050, abs(beyond + 0.006) - 0.006));
        for (int i = 0; i < 2; ++i) { float y = i == 0 ? 0.72 : 1.30; t = min(t, tube(a - vec3(0, y, 0), i == 0 ? 0.0690 : 0.0715, i == 0 ? 0.011 : 0.018) - 0.003); }
        t += 0.0045 * (vnoise3(p * vec3(7.0, 4.0, 7.0)) - 0.5) - 0.0013 * beads(a);
        if (t < d) { d = t; id = ZINC; }
    }
    // the post
    vec3 o_ = p - vec3(-0.12, KERB_H, 4.5); float post = (length(o_.xz) - mix(0.072, 0.061, clamp(o_.y / 1.9, 0.0, 1.0))) * 0.98;
    if (post < 0.10) post += 0.0012 * fbm3(p * 9.0) - 0.0014 * smoothstep(0.44, 0.60, fbm3(ASKEW * p * vec3(13.0, 9.0, 13.0) + 5.0)) - 0.0005 * beads(o_) - 0.006 * vnoise(normalize(o_.xz + 1e-5) * 4.0 + 7.0) * exp(-max(o_.y - 0.002, 0.0) / 0.012);
    if (post < d) { d = post; id = POST; }
    if (gCoarse) return d;
    for (int i = 0; i < min(4, int(u_street_ground.y)); ++i) {      // grass where nobody treads: at the wall's foot and in the seams
        const vec4 TUFTS[4] = vec4[4](vec4(-0.33, 0.150, 3.02, 0.135), vec4(-1.02, 0.155, 2.72, 0.13), vec4(-0.27, 0.155, 3.06, 0.11), vec4(0.62, 0.150, 3.62, 0.06));
        vec4 l = TUFTS[i]; vec3 u = p - l.xyz; float far = length(u - vec3(0.0, 0.4 * l.w, 0.0)) - 1.05 * l.w; if (far > min(0.05, gNear)) { d = min(d, far); continue; }
        for (int k = 0; k < 26; ++k) {
            vec3 h = h3(ivec3(i, k, 55)), g = h3(ivec3(i, k, 56)); float th = 6.283 * h.x, tall = l.w * mix(0.45, 1.0, h.y), y = clamp(u.y / tall, 0.0, 1.0);
            vec2 at = vec2(cos(6.283 * g.x), sin(6.283 * g.x)) * 0.022 * sqrt(g.y) + vec2(cos(th), sin(th)) * tall * (0.10 * y + mix(0.12, 0.55, h.z) * y * y);
            float blade = (length(vec3(u.xz - at, u.y - y * tall)) - 0.0019 * (1.02 - y * y)) * 0.55; if (blade < d) { d = blade; id = GRASS; }
        }
    }
    return d;
}
// ---- the far street. The house at the corner is written small and stands OFF times as large and as far.
const float OFF = 1.5;
vec3 houseSpace(vec3 p) { vec3 q = vec3((p.x - 1.1) / OFF - 2.25, p.y / OFF, p.z / OFF - 15.6); q.xz = HOUSE_TURN * q.xz; return q; }
// Its windows stand 2.9 apart in two rows; w: from the middle of the nearest one, which: how far along the front, and its row.
vec3 windowAt(vec3 q, out ivec2 which) { which = ivec2(int(clamp(round(-(q.x + 1.95) / 2.9), 0.0, 6.0)), q.y > 4.12 ? 1 : 0); return q - vec3(-1.95 - 2.9 * float(which.x) + (which == ivec2(1, 0) ? 40.0 : 0.0), which.y == 1 ? 5.55 : 2.72, 0.0); }      // the second stands walled up
float litAt(ivec2 which) { return which == ivec2(0, 0) ? 1.0 : which == ivec2(2, 0) ? 0.40 : which == ivec2(2, 1) ? 0.34 : which == ivec2(4, 1) ? 0.26 : which == ivec2(4, 0) ? 0.07 : 0.0; }
const float REVEAL = 0.18, ROCKS = 1.0, WINDOW_SIZE = OFF; const vec3 WALL_TAKES = vec3(0.60, 0.37, 0.12); const vec2 WINDOW_HALF = vec2(0.60, 0.86); const vec4 FIGURE[2] = vec4[2](vec4(-0.12, -1.06, 0.94, 0.030), vec4(-0.13, 0.02, 1.08, 0.026));      // the lit window's glass; each figure's place in it, its size, how soft its edge; how large its measure is, how much of the light on the wall round it is its own
vec3 atWindow(vec3 eye, vec3 v, float behind) { vec3 o = houseSpace(eye), w = houseSpace(eye + v) - o; float t = (0.18 + behind - o.z) / w.z; vec3 q = o + w * t; return vec3(q.xy - vec2(-1.95, 2.72), t); }      // right and up from its middle, and how far
const vec3 LIT_WINDOW = vec3(-1.95, 2.72, 0.0), DOOR = vec3(0.0, 1.72, 2.95);
// The blocks round the crossing: middle x and z, half width, height, half depth; their storeys and windows are cut, not painted.
const int TOWERS = 5;
const vec2 TOWER_AT[TOWERS] = vec2[TOWERS](vec2(40.0, 43.5), vec2(19.5, 88.0), vec2(37.0, 99.0), vec2(43.0, 73.0), vec2(55.0, 92.0));
const vec3 TOWER_SIZE[TOWERS] = vec3[TOWERS](vec3(12.5, 21.0, 2.5), vec3(6.5, 14.5, 5.0), vec3(9.5, 14.0, 5.0), vec3(7.0, 16.0, 7.0), vec3(8.0, 22.0, 6.0));
void towerWindow(int which, vec2 at, out vec2 grid, out ivec2 cell, out vec2 f, out vec2 half_) {
    float w = float(which); grid = vec2(2.1 + 0.35 * fract(w * 0.618), 3.1 + 0.4 * fract(w * 0.37)); vec2 q = at / grid; cell = ivec2(floor(q)); f = (q - vec2(cell) - 0.5) * grid;
    half_ = vec2(0.44 + 0.14 * h3(ivec3(3, which, 9)).x, 0.72 + 0.20 * h3(ivec3(cell.y, which, 19)).y); if (cell.y == 0) half_ = vec2(0.40 * grid.x, 1.05);      // the ground floor has shops
}
float tower(vec3 q, vec3 b, int which) {
    float d = box(q - vec3(0, 0.5 * b.y, 0), vec3(b.x, 0.5 * b.y, b.z), 0.04); float over_ = 5.0 * step(b.y - 0.5, q.y); if (gCoarse || !ALL_OF_IT && (d > 0.8 + over_ || d - 0.55 - 1.2 * over_ > gNear)) return d;
    vec2 over = abs(q.xz) - b.xz, grid, f, half_; ivec2 cell; float wall = d, u = over.y > over.x ? q.x : q.z; towerWindow(which, vec2(u, q.y), grid, cell, f, half_);
    d = max(d, -max(max(abs(f.x) - half_.x, abs(f.y) - half_.y), -wall - 0.24));
    float bar = min(max(abs(f.x) - 0.035, abs(f.y) - half_.y), max(abs(f.x) - half_.x, abs(f.y - 0.35 * half_.y) - 0.035)); d = min(d, max(bar, abs(wall + 0.17) - 0.035));
    d = min(d, max(max(abs(f.x) - half_.x - 0.12, abs(f.y + half_.y + 0.07) - 0.06), abs(wall - 0.03) - 0.09));
    float storey = abs(q.y - grid.y * round(q.y / grid.y)); d = min(d, max(storey - (q.y < 1.5 * grid.y ? 0.16 : 0.07), wall - 0.08));
    d = min(d, box(q - vec3(0, b.y, 0), vec3(b.x + 0.35, 0.20, b.z + 0.35), 0.03));
    d = min(d, tube(q - vec3(-0.62 * b.x, 0.5 * b.y, -b.z - 0.10), 0.06, 0.5 * b.y));
    if (ALL_OF_IT || q.y > b.y - 1.0) {      // roofs: a slope, chimneys, a tank
        float w = float(which); d = min(d, max(dot(vec2(abs(q.z) - b.z, q.y - b.y), vec2(0.707)), max(abs(q.x) - b.x, b.y - q.y)));
        vec3 c = q - vec3(b.x * (0.25 + 0.4 * fract(w * 0.71)), b.y + 1.6, 0.0); c.x += 0.9 * b.x * step(c.x, -0.45 * b.x); d = min(d, box(c, vec3(0.42, 1.7, 0.55), 0.03)); vec3 e = q - vec3(b.x * (0.55 - 0.9 * fract(w * 0.39)), b.y + 1.0, -0.4 * b.z); d = min(d, box(e, vec3(0.26 * b.x, 1.0 + 0.9 * fract(w * 0.83), 0.45 * b.z), 0.03)); d = min(d, tube(e - vec3(0.12 * b.x, 2.6, 0.0), 0.06, 2.4));      // a stair head with its mast
    }
    return d;
}
float mapFar(vec3 p, inout int id, float d) {
    vec3 q = houseSpace(p);
    float house = box(q - vec3(-10.0, 5.0, 3.3), vec3(10.0, 6.0, 3.3), 0.05);
    ivec2 which_; vec3 ww = windowAt(q, which_), e = q - DOOR;
    if (ALL_OF_IT || house < 0.7 && (house - 0.25) * OFF < gNear) {
        float wall = house, corner = max(-q.x, q.z);
        house = min(house, box(q - vec3(-10.0, 0.34, 3.3), vec3(10.07, 0.36, 3.37), 0.03));
        house = min(house, box(q - vec3(-10.0, 4.30, 3.3), vec3(10.10, 0.07, 3.40), 0.02)); house = min(house, box(q - vec3(-10.0, 4.42, 3.3), vec3(10.17, 0.05, 3.47), 0.015));
        house = min(house, max(wall - 0.055, max(corner - 0.34, abs(q.y - 2.45) - 1.80)) ); house = min(house, max(wall - 0.075, max(corner - 0.40, abs(abs(q.y - 2.45) - 1.72) - 0.08)));
        if (corner < 0.34 && q.y > 0.7 && q.y < 4.2) house = min(house, max(wall - 0.070, 0.008 - abs(fract(q.y / 0.52) - 0.5) * 0.52));
        house = min(house, tube(q - vec3(0.105, 2.15, 0.30), 0.085, 2.12)); house = min(house, tube(q - vec3(0.105, 3.55, 0.30), 0.112, 0.045)); house = min(house, tube(q - vec3(0.105, 1.25, 0.30), 0.112, 0.045));
        house += 0.002 * fbm3(q * 14.0);
        if (box(ww, vec3(0.90, 1.15, 0.30), 0.0) * OFF < gNear) {
        house = min(house, max(box(ww, vec3(0.74, 1.00, 0.035), 0.010), -box(ww, vec3(0.63, 0.89, 0.3), 0.01)));
        house = min(house, box(ww - vec3(0, -1.03, -0.05), vec3(0.82, 0.045, 0.12), 0.01));
        house = max(house, -box(ww, vec3(0.62, 0.88, 0.22), 0.01));
        }
        if (box(e, vec3(0.45, 2.15, 1.20), 0.0) * OFF < gNear) {
        house = max(house, -box(e, vec3(0.34, 1.82, 0.86), 0.01));
        house = min(house, max(box(e - vec3(0.03, 0.08, 0.0), vec3(0.08, 2.02, 1.10), 0.02), -box(e, vec3(0.34, 1.83, 0.87), 0.01)));
        house = min(house, max(box(e - vec3(-0.27, -0.28, 0.0), vec3(0.03, 1.52, 0.86), 0.01), -box(vec3(e.x + 0.24, abs(e.y + 0.32) - 0.62, abs(e.z) - 0.43), vec3(0.03, 0.48, 0.30), 0.01)));
        house = min(house, box(e - vec3(0.14, -1.72, 0.0), vec3(0.26, 0.09, 1.04), 0.01));
        }
        house = min(house, tube(q - vec3(-3.05, 5.0, -0.07), 0.042, 5.0)); house = min(house, tube(q - vec3(-3.05, 1.7, -0.07), 0.058, 0.03)); house = min(house, tube(q - vec3(-3.05, 3.4, -0.07), 0.058, 0.03));
    }
    if (house < d / OFF) { d = house * OFF; id = HOUSE; }
    float pave = box(q - vec3(-9.35, 0.0, 3.3), vec3(10.75, 0.090, 4.7), 0.02) * OFF; if (pave < d) { d = pave; id = PAVE; }
    if (box(ww, vec3(0.75, 1.00, 0.35), 0.0) * OFF < gNear) {
    vec3 g = ww; g.z -= 0.10;
    float pane = box(g - vec3(0, 0, 0.10), vec3(0.62, 0.88, 0.02), 0.0) * OFF;
    if (pane < d) { d = pane; id = GLOW; }
    vec3 a = g; a.x = abs(a.x);
    float bars = min(box(a - vec3(0.59, 0, 0), vec3(0.05, 0.89, 0.05), 0.01), box(vec3(g.x, abs(g.y) - 0.85, g.z), vec3(0.62, 0.05, 0.05), 0.01));
    bars = min(bars, min(box(a - vec3(0.20, 0, 0), vec3(0.018, 0.88, 0.025), 0.004), box(g - vec3(0, 0.30, 0), vec3(0.62, 0.035, 0.035), 0.006)));
    a = g; a.y = abs(a.y + 0.30); bars = min(bars, box(a, vec3(0.62, 0.015, 0.022), 0.004));
    if (bars * OFF < d) { d = bars * OFF; id = FRAME; }
    }
    // what stands about: bollards at the corner, two bins by the door
    if (box(q - vec3(0.7, 0.4, 2.3), vec3(0.9, 0.6, 3.9), 0.0) * OFF < gNear) {
    vec3 b = q - vec3(0.85, 0.36, -1.0); float one_ = clamp(round(b.z / 2.3), 0.0, 1.0); b.z -= 2.3 * one_; b.x += (one_ - 0.35) * 0.10 * (b.y + 0.36); b.y += 0.07 * one_; float thing = tube(b, 0.045, 0.30) - 0.01; thing = min(thing, tube(b - vec3(0, 0.20, 0), 0.058, 0.02));
    b = q - vec3(0.34, 0.42, 5.2); b.z -= 0.52 * clamp(round(b.z / 0.52), 0.0, 1.0); thing = min(thing, box(b, vec3(0.20 + 0.05 * b.y, 0.36, 0.20 + 0.05 * b.y), 0.03)); thing = min(thing, box(b - vec3(0.02, 0.38, 0), vec3(0.26, 0.025, 0.24), 0.02));
    if (thing * OFF < d) { d = thing * OFF; id = POST; }
    }
    for (int i = 0; i < TOWERS; ++i) { float far = tower(p - vec3(TOWER_AT[i].x, 0.0, TOWER_AT[i].y), TOWER_SIZE[i], i); if (far < d) { d = far; id = HOUSE; } }
    if (!gCoarse && p.z + gNear > 64.0) { const vec2 FAR_POST[6] = vec2[6](vec2(33.6, 66.0), vec2(35.6, 84.0), vec2(43.5, 90.0), vec2(-19.0, 68.0), vec2(28.5, 66.2), vec2(36.7, 65.2)); for (int i = 0; i < 6; ++i) { vec2 at = FAR_POST[i] + vec2(-0.9, 0.0); if (length(p.xz - at) - 1.2 > gNear) continue; float far = tube(p - vec3(at.x, 2.5, at.y), 0.15, 2.6); far = min(far, capsule(p, vec3(at.x, 5.1, at.y), vec3(FAR_POST[i].x, 5.2, at.y), 0.045)); if (i < 3) far = min(far, length(p - vec3(FAR_POST[i].x, 5.10, at.y)) - 0.17); if (far < d) { d = far; id = POST; } } }
    // lamp posts with their arms and hoods; the signal's mast
    for (int i = 0; i < 5; ++i) {
        vec3 l = LAMP[i].at; if (length(p.xz - l.xz) - 1.7 > gNear) continue; bool signal = i == 3; float side = i == 2 ? 1.0 : -1.0;
        vec3 foot = vec3(l.x + (signal ? 0.0 : side * 1.35), 0.0, l.z + (signal ? 0.28 : 0.0)); float post;
        if (signal) { post = capsule(p, foot, vec3(foot.x, l.y + 0.7, foot.z), 0.075); post = min(post, box(p - vec3(l.x, l.y + 0.32, l.z + 0.16), vec3(0.24, 0.68, 0.14), 0.04)); }
        else {
            const float BEND = 1.0; float top_ = l.y + 0.21; vec3 g = vec3((foot.x - p.x) * side, p.y - (top_ - BEND), p.z - l.z);
            post = capsule(p, foot, vec3(foot.x, top_ - BEND, l.z), 0.070); if (g.y > 0.0 && g.x < BEND) post = min(post, length(vec2(length(g.xy - vec2(BEND, 0.0)) - BEND, g.z)) - 0.050); post = min(post, capsule(p, vec3(foot.x - side * BEND, top_, l.z), vec3(l.x, top_ - 0.05, l.z), 0.046));
            float head_ = i == 0 ? 0.74 : i == 2 ? 0.52 : 0.66; vec3 h_ = (p - l - vec3(0.0, 0.03, 0.0)) / head_;
            post = min(post, max(length((h_ - vec3(-0.06 * side, 0.03, 0.0)) * vec3(0.66, 1.30, 0.80)) - 0.27, 0.01 - h_.y) * head_ * 0.6);
            if (!gCoarse) post = min(post, (length((h_ - vec3(0.0, -0.01, 0.0)) * vec3(0.80, 1.15, 0.80)) - 0.212) * head_ * 0.8); post = min(post, box(p - vec3(foot.x, 3.3, l.z - 0.09), vec3(0.17, 0.25, 0.015), 0.01));
        }
        post = min(post, tube(p - foot - vec3(0, 0.45, 0), 0.12, 0.45) - 0.02);
        if (post < d) { d = post; id = POST; }
    }
    return d;
}
float map(vec3 p, out int id) {
    float d = mapGround(p, id);
    if (p.z < 8.5 && p.z > -3.0) d = mapNear(p, id, d);
    else d = min(d, abs(p.z - (p.z > 0.0 ? 7.5 : -2.0)));
    if (p.z > 15.0) d = mapFar(p, id, d);
    else d = min(d, 16.0 - p.z);
    return min(d, gNear);
}
float mapWhole(vec3 p) { int id; float d = mapGround(p, id); d = mapNear(p, id, d); return mapFar(p, id, d); }
"""
MARCH_GLSL = """
const vec3 NEAR_AT = vec3(-5.0, -0.5, -6.0), NEAR_SIZE = vec3(14.0, 6.0, 16.0), FAR_AT = vec3(-45.0, -1.0, -8.0), FAR_SIZE = vec3(115.0, 28.0, 124.0);
#ifndef STREET_VOLUME
layout(binding = 6) uniform sampler3D uNear;
layout(binding = 7) uniform sampler3D uFar;
// How far from p nothing of the street can be, the road apart (gCoarse: as the later rays see it), and in ``gNear`` where the
// nearest thing is at the latest: what a volume says there, less and more what lies between its cells' corners (half a cell's
// diagonal, and the grain's own depth: ``gOff``). Outside the volumes nothing stands.
float gOff = 0.065;
float clearOf(vec3 p) {
    vec3 q = (p - NEAR_AT) / NEAR_SIZE; float d; gOff = 0.065; bool fine = !gCoarse;
    if (all(greaterThan(q, vec3(0.01))) && all(lessThan(q, vec3(0.99)))) d = textureLod(uNear, vec3(q.xy, 0.5 * (q.z + float(fine))), 0.0).x;
    else { q = (p - FAR_AT) / FAR_SIZE; if (any(lessThan(q, vec3(0.002))) || any(greaterThan(q, vec3(0.998)))) { gNear = 1e3; return 1e3; } d = textureLod(uFar, vec3(q.xy, 0.5 * (q.z + float(fine))), 0.0).x; gOff = 0.34; }
    gNear = max(d, 0.0) + gOff + 0.05; return d - gOff;
}
// Whether and where a ray that is not the eye's meets the street: exact for its first centimetres, then through the volumes.
float groundOn(vec3 o, vec3 v, out int id) {      // where a falling ray meets the pavement or the road
    id = SLAB; if (v.y > -1e-4) return 1e3;
    float t = (KERB_H - o.y) / v.y; if (t > 0.0 && pavement(o.xz + v.xz * t).x < 0.0) return t;
    id = ROAD; return max(-o.y / v.y, 0.0);
}
bool seek(vec3 o, vec3 v, float reach, out float t) {
    t = 0.004;
    bool close = all(greaterThan(o, NEAR_AT + 0.3)) && all(lessThan(o, NEAR_AT + NEAR_SIZE - 0.3)); float sure = close ? 0.10 : 0.60;      // as far as the volume here could be wrong
    clearOf(o); float around = gNear;
    for (int i = 0; i < 9 && t < sure; ++i) { int id; gNear = around + t; float d = map(o + v * t, id); if (d < 0.0005) { gNear = 1e3; return true; } t += max(d * 0.9, close ? 0.006 : 0.02); }
    gNear = 1e3;
    for (int i = 0; i < 90; ++i) {
        vec3 p = o + v * t, q = (p - NEAR_AT) / NEAR_SIZE; float d, e;
        if (all(greaterThan(q, vec3(0.01))) && all(lessThan(q, vec3(0.99)))) { d = textureLod(uNear, vec3(q.xy, 0.5 * q.z), 0.0).x; e = 0.006; }
        else { q = (p - FAR_AT) / FAR_SIZE; if (any(lessThan(q, vec3(0.0))) || any(greaterThan(q, vec3(1.0)))) { t = reach + 1.0; return false; } d = textureLod(uFar, vec3(q.xy, 0.5 * min(q.z, 0.998)), 0.0).x; e = 0.03; }
        if (d < e) return true;
        t += max(d, e); if (t > reach) return false;
    }
    return true;
}
#else
float gOff = 0.0;
float clearOf(vec3 p) { return 0.0; }
bool seek(vec3 o, vec3 v, float reach, out float t) { t = 0.0; return false; }
float groundOn(vec3 o, vec3 v, out int id) { id = 0; return 1e3; }
#endif
float gFrom = 0.001;      // where a march may start (the eye's ray knows from the sample before)
const float CLOSE = 0.02;      // nearer than this to what the volumes keep free, the street itself is asked
int gMost = 16; const int SMALL_LOOKS = 72; float gLeft = 0.0;      // how often a march may ask it; where one stands that had to stop there (0: it ended). Below 0: so often, and then the volume decides
float gOnPlane = 0.0, gBack = 0.0;      // above 0: the march starts on the plane its place lies in, met as steeply as this; and where it starts if that is not so
float gTry = 0.0;      // above 0: where the ray most likely ends; the march asks there first, and starts as ever if it does not
// How far an eye's ray may run before anything of the street can be near it, and whether it is on the road by then.
float runs(vec3 o, vec3 v, float reach, out bool road) {
    float along = roadAlong(o, v, gFrom), last = min(reach, along), t = gFrom;
    for (int i = 0; i < 80; ++i) { float d = clearOf(o + v * t); if (d < CLOSE) { road = false; return t; } t += d; if (t > last) break; }
    road = along <= reach; return min(t, last);
}
// By the volumes while nothing can be near, by the street itself for the last centimetres; to the road in one step. A ray that
// brushes past an edge would creep: each step is as long as the free space here and that expected at its end reach together
// (``grows``: by how much it grows along the ray); where they do not meet, something may stand between, and it is taken back.
// All that a record marches waits for its longest ray, so none asks the street more than ``gMost`` times; a small picture's ends
// there if it would soon have met something, else it goes on by the volume alone, which knows a face it brushes along from one it meets.
bool march(vec3 o, vec3 v, float reach, out float t, out int id) {
    float road = roadAlong(o, v, gFrom), last = min(reach, road), held = 0.0, went = 0.0, grows = -1.0; vec2 then = vec2(0.0, -1.0); t = gTry > 0.0 ? gTry : gFrom; id = -1; gRoadless = true; gLeft = 0.0; bool met = true; int i = 0, asked = 0, looks = 0;
    for (; i < 160; ++i) {
        vec3 p = o + v * t; float d = clearOf(p), met_ = 0.0004 + 0.00025 * t; bool here = false;
        if (gTry > 0.0 && d >= CLOSE) { gTry = 0.0; t = gFrom; continue; }
        if (d < CLOSE) {
            if (asked++ < abs(gMost)) {
                if (asked == abs(gMost) - 8) then = vec2(t - went, held);
                d = map(p, id);
                if (gTry > 0.0) { gTry = 0.0; if (abs(d) < 0.002 + 0.0009 * t) break; t = gFrom; continue; }
                if (gOnPlane > 0.0 && d < 0.3 * met_) { t += (d - met_) / gOnPlane; if (++looks == 3 || d < -8.0 * met_) { t = gBack; gOnPlane = 0.0; } continue; }
                here = d < met_; d *= 0.82;
            } else if (gMost > 0) { i = 160; break; }
            else if (then.y >= 0.0 && (then.y - held) * (0.02 + 0.015 * t) > held * (t - went - then.x)) { t += held - went; went = held; i = 160; break; }      // nearer with every look, and soon there: a surface seen flat
            else { then.y = -1.0; d += gOff; here = d < -0.08 * gOff; id = -1; d = max(d, 0.15 * gOff + 0.003 * t); }
        }
        gOnPlane = 0.0;
        if (went > held + max(d, 0.0)) { t += held - went; went = held; grows = -1.0; continue; }
        if (here) break;
        if (t >= last || p.y > ROOF) { met = false; break; }
        if (went > 0.0) grows = mix(grows, clamp((d - held) / went, -1.0, 0.9), 0.6);
        went = min(d * max(1.9 / (1.0 - grows), 1.0), max(last - t, 0.0) + 1e-4); held = d; t += went;
    }
    gRoadless = false; gNear = 1e3; if (i >= 160) { t -= max(went - held, 0.0); if (gMost > 0) gLeft = max(t, 0.001); }
    if (!met && road <= reach) { t = road; id = ROAD; met = true; }
    return met;
}
// How the nearest thing lies at p, and which it is when that is not known yet (id below 0). One place in the text asks for the
// distance, in a loop no compiler can lay out flat: laid out, the whole street stood in this shader thirteen times (17 s).
vec3 normalAt(vec3 p, float e, inout int id) {
    vec3 n = vec3(0.0); int none = min(0, int(u_street_ground.x)), first = id < 0 ? -1 : 0; clearOf(p); gNear += 2.0 * e;
    for (int i = first + none; i < 4; ++i) {
        vec3 k = i < 0 ? vec3(0.0) : vec3(float(((i + 3) >> 1) & 1), float((i >> 1) & 1), float(i & 1)) * 2.0 - 1.0; int which; float d = map(p + k * e, which);
        if (i < 0) id = which; else n += k * d;
    }
    gNear = 1e3; return dot(n, n) > 0.0 ? normalize(n) : vec3(0, 1, 0);      // a ray out of looks can end in mid-air, all looks alike: one place that holds no number is a black square in the bloom
}
// ---- what things are made of
struct Stuff { float soak; vec3 colour; float rough; float f0; vec3 normal; vec3 glow; float film; };   // film: how smooth the water on it lies
"""
CORNER_STUFF_GLSL = """
float grain(vec2 p) { if (gCoarse) return 0.2;     // how high a stone stands out of the tar here
    float r = 0.0, size = 26.0, high = 1.0, bare = 0.30 + 0.45 * vnoise(p * 2.1 + 40.0);
    for (int i = 0; i < 4; ++i) { vec3 c = cells(p * size + float(i) * 7.3 + 0.35 * vnoise(p * size * 0.6)); r = max(r, high * smoothstep(bare, bare + 0.25, c.z) * (0.3 + 0.7 * fract(c.z * 7.0)) * (1.0 - smoothstep(0.04, 0.46, c.x))); p = mat2(0.8, 0.6, -0.6, 0.8) * p; size *= 1.75; high *= 0.66; }
    return r + 0.06 * vnoise(p * 60.0);
}
float o_up(vec3 p) { return p.y - KERB_H; }
Stuff stuffAt(vec3 p, inout int id, float t) {
    Stuff s; s.soak = 1.0; s.glow = vec3(0.0); s.f0 = 0.04; s.film = 0.0;
    s.normal = gCoarse && (id == ROAD || id == SLAB) ? vec3(0, 1, 0) : normalAt(p, gCoarse ? 0.004 : max(0.0012, 0.0006 * t), id);
    vec2 edge = pavement(p.xz);
    float dirt = fbm(p.xz * 1.7 + 4.0);
    if (id == ROAD) {
        float e = 0.0016 + 0.0006 * t, g = grain(p.xz), fade = 1.0 / (1.0 + t * t * 0.02);
        vec2 slope = vec2(grain(p.xz + vec2(e, 0)) - g, grain(p.xz + vec2(0, e)) - g) / e * 0.0034 * fade;
        // stripes of the crossing, worn
        vec2 q = p.xz - vec2(-0.35, 6.30); q = vec2(dot(q, vec2(0.896, -0.444)), dot(q, vec2(0.444, 0.896))); q.x += 0.262 * q.y; float along = (q.y + 0.525) / 1.65, bar = abs(fract(along) - 0.5) * 1.65;      // bars as the front lies, the walk straight over
        float paint = smoothstep(0.43, 0.41, bar + 0.02 * fbm(p.xz * 11.0)) * step(0.0, along) * step(along, 7.0) * smoothstep(2.15, 2.06, abs(q.x) + (q.x > 0.0 ? 0.42 : 0.10) * fbm(p.xz * 5.0) + 0.05 * fbm(p.xz * 23.0));
        { float right_ = smoothstep(-0.6, 2.1, q.x); paint *= smoothstep(0.42, 0.70, fbm(p.xz * 2.6 + 3.0) + 0.20 * (fbm(p.xz * 7.0 + 9.0) - 0.5) + 0.46 * fbm(p.xz * 41.0) - 0.32 * g + 0.005 - 0.17 * right_ * (0.35 + 1.1 * vnoise(p.xz * 1.9 + 17.0))) * mix(0.96, 0.78, right_); }
        s.colour = mix(vec3(0.040, 0.041, 0.043) * (0.45 + 1.7 * g) * (0.6 + 0.8 * dirt), vec3(0.80, 0.78, 0.74) * (0.40 + 0.8 * dirt) * (0.75 + 0.5 * vnoise(p.xz * 90.0)), paint * 0.85);
        s.normal = normalize(s.normal - vec3(slope.x, 0.0, slope.y) * (1.0 - 0.6 * paint));
        s.rough = 0.62; s.soak = 1.0 - 0.75 * paint;
        if (edge.x < 0.30 && edge.x > 0.0) {
            vec2 u = vec2(edge.x / 0.10, edge.y / 0.21 + 0.5 * mod(floor(edge.x / 0.10), 2.0)); vec2 b = (0.5 - abs(fract(u) - 0.5)) * vec2(0.10, 0.21); vec3 hh = h3(ivec3(ivec2(floor(u)), 31));
            float seam = 1.0 - smoothstep(0.003, 0.012, min(b.x, b.y)); s.colour = vec3(0.046, 0.045, 0.044) * (0.45 + 1.0 * hh.x) * (1.0 - 0.75 * seam) * (0.6 + 0.8 * fbm(p.xz * 40.0));
            s.normal = normalize(vec3(0, 1, 0) + vec3(hh.y - 0.5, 0.0, hh.z - 0.5) * 0.09 + 0.5 * vec3(slope.x, 0.0, slope.y)); s.f0 *= 1.0 - 0.9 * seam;
        }
        s.glow = s.colour * vec3(0.10, 0.13, 0.155) * (1.0 - 0.8 * paint) * exp(-0.12 * t);
        // water: the low places are pools
        float low = fbm(p.xz * 0.9 + 21.0) + 0.10 * exp(-max(edge.x, 0.0) * 3.0) - 0.16 * g + 0.05;
        s.film = smoothstep(0.42, 0.62, low - 0.22 * (g - 0.35)) * (1.0 - 0.45 * paint);
    } else if (id == SLAB || id == KERB) {
        float g = fbm(p.xz * 23.0), pores = smoothstep(0.55, 0.8, vnoise3(p * 240.0));
        vec2 q = settAt(p.xz); ivec2 c = ivec2(floor(q)); vec2 je = (0.5 - abs(q - vec2(c) - 0.5)) * SETT; float joint = id == SLAB ? 1.0 - smoothstep(0.0045, 0.0125, min(je.x, je.y) + 0.004 * (vnoise(p.xz * 34.0) - 0.5)) : 0.0;
        vec3 h = h3(ivec3(c, 2));
        s.colour = mix(vec3(0.135, 0.104, 0.078), vec3(0.070, 0.060, 0.051), h.x) * (0.72 + 0.35 * g) * (0.7 + 0.5 * dirt) * (0.40 + 1.20 * vnoise3(p * 270.0)) * (0.75 + 0.5 * vnoise3(p * 95.0)) * (1.0 - 0.45 * pores);
        if (id == KERB) s.colour = vec3(0.105, 0.083, 0.064) * (0.45 + 0.6 * g + 0.5 * vnoise3(p * 210.0)) * (0.75 + 0.5 * h3(ivec3(int(floor(edge.y / 0.92)), 8, 8)).x);
        float dry_ = 0.0; if (id == KERB) { s.rough = mix(1.0, s.rough, smoothstep(0.86, 0.995, s.normal.y)); float arris = smoothstep(0.97, 0.88, s.normal.y) * smoothstep(-0.10, -0.03, edge.x), worn_ = 0.10 + 1.5 * pow(vnoise3(p * vec3(37.0, 60.0, 37.0)), 2.0) * (0.4 + vnoise3(p * 140.0)); s.colour *= mix(1.0, worn_, arris); s.f0 *= mix(1.0, worn_, arris); dry_ = arris * (1.0 - 0.5 * smoothstep(0.55, 0.75, vnoise3(p * vec3(37.0, 60.0, 37.0)))); }
        s.colour *= 1.0 - 0.9 * joint; s.f0 *= 1.0 - 0.9 * joint;
        s.normal = normalize(s.normal + 0.16 * (vec3(vnoise3(p * 120.0), vnoise3(p * 120.0 + 31.0), vnoise3(p * 120.0 + 57.0)) - 0.5) / (1.0 + t * t * 0.05));
        s.rough = 0.7; s.rough = s.rough; s.normal = normalize(mix(s.normal, vec3(0, 1, 0), 0.6 * joint)); float low_ = min(je.x, je.y); s.film = (1.0 - 0.92 * joint) * mix(0.10 + 0.70 * smoothstep(0.45, 0.70, vnoise(p.xz * 9.0 + 3.0)), 1.0, smoothstep(0.014, 0.05, low_)) * mix(0.52, 1.0, smoothstep(0.40, 0.56, fbm(p.xz * 2.2 + 2.0))) * smoothstep(-0.0, 0.12, -edge.x) * (1.0 - dry_);
        s.glow = s.colour * (id == SLAB ? vec3(0.074, 0.069, 0.064) : vec3(0.092, 0.090, 0.086)) * (0.4 + 0.6 * s.normal.y) * exp(-0.10 * t);
        if (id == SLAB) { float at_ = min(je.x, je.y), lip_ = smoothstep(0.008, 0.013, at_) * smoothstep(0.027, 0.016, at_) * smoothstep(0.42, 0.72, vnoise(p.xz * 13.0 + 5.0)) * (0.2 + 1.4 * vnoise(p.xz * 60.0)) * 1.25; s.glow += (vec3(0.0160, 0.0172, 0.0180) + AMBER * vec3(0.010, 0.012, 0.016)) * lip_; }      // a wet edge
        // moss in the seams at the back edge
        float moss = smoothstep(0.60, 0.75, fbm3(p * 7.0) + 0.25 * smoothstep(0.02, 0.0, s.normal.y - 0.9));
        s.colour = mix(s.colour, vec3(0.040, 0.052, 0.012), moss * 0.45);
        float green = joint * smoothstep(0.46, 0.62, fbm(p.xz * 3.1 + 60.0)) * smoothstep(0.35, 0.6, vnoise(p.xz * 60.0)); if (id == SLAB) green = max(green, smoothstep(0.030, 0.006, abs(edge.x + KERB_W + 0.008)) * smoothstep(0.46, 0.60, fbm(p.xz * 5.0 + 9.0)) * smoothstep(0.3, 0.6, vnoise(p.xz * 60.0)));
        s.colour = mix(s.colour, vec3(0.055, 0.075, 0.016) * (0.4 + 1.2 * vnoise(p.xz * 170.0)), green); s.film *= 1.0 - green; s.rough = mix(s.rough, 1.0, green);
    } else if (id == IRON) {
        float rust = fbm3(p * 22.0); s.colour = mix(vec3(0.030), vec3(0.066, 0.027, 0.012), smoothstep(0.4, 0.7, rust)); s.f0 = 0.20; s.rough = 0.42; s.film = 0.3; s.glow = (vec3(0.0105, 0.0135, 0.0160) + AMBER * 0.0070) * (0.25 + 1.1 * rust) * (0.6 + 0.8 * vnoise3(p * 70.0)) * smoothstep(0.55, 0.95, s.normal.y) * smoothstep(-0.10, -0.03, p.y);
    } else if (id == ZINC) {
        vec3 a = p - PIPE; vec2 rim = normalize(a.xz + 1e-5); float run = fbm3(vec3(rim * 4.0, p.y * 0.7) + 3.0), streak = fbm3(vec3(rim * 15.0, p.y * 1.1)), fine = vnoise3(vec3(rim * 24.0, p.y * 1.4));
        float collar = min(abs(p.y - PIPE.y - 0.72), abs(p.y - PIPE.y - 1.30)), rust = smoothstep(0.58, 0.74, fbm3(p * vec3(19.0, 8.0, 19.0) + 2.0) + 0.20 * smoothstep(0.075, 0.030, collar) + 0.10 * smoothstep(0.55, 0.36, a.y));
        s.glow = (vec3(0.90, 0.30, 0.060) * 0.34 * smoothstep(0.78, 0.95, s.normal.x) * smoothstep(-0.05, 0.10, s.normal.y + 0.06) * smoothstep(1.0, 0.95, s.normal.x) + vec3(0.010, 0.017, 0.022) * smoothstep(-0.2, -0.95, s.normal.x) + vec3(0.036, 0.045, 0.056) * exp(-pow((s.normal.x - 0.05) / 0.40, 2.0)) + vec3(0.050, 0.030, 0.018) * exp(-pow((s.normal.x - 0.62) / 0.20, 2.0))) * (0.35 + 0.9 * streak) * (0.6 + 0.6 * fine) * (1.0 - 0.6 * rust); s.film = 0.0; s.soak = 0.5;
        float bead = smoothstep(0.0, 0.25, beads(a));
        s.colour = mix(vec3(0.020), vec3(0.075, 0.034, 0.016) * (0.5 + 0.9 * vnoise3(p * 60.0)), rust); s.f0 = mix(0.30, 0.07, 0.85 * rust) * (0.45 + 0.60 * smoothstep(0.32, 0.62, streak)) * (0.80 + 0.35 * fine) * (1.0 - 0.35 * smoothstep(0.50, 0.66, run)) + 0.03;
        s.rough = mix(0.58, 0.80, smoothstep(0.35, 0.62, streak)) + 0.15 * rust; s.rough = mix(s.rough, 0.22, bead); 
        s.normal = normalize(s.normal + 0.05 * (vec3(vnoise3(p * 7.0), 0.5, vnoise3(p * 7.0 + 31.0)) - 0.5) + 0.07 * vec3(rim.y, 0.0, -rim.x) * (fine - 0.5) + 0.14 * (vec3(vnoise3(p * 23.0), 0.5, vnoise3(p * 23.0 + 31.0)) - 0.5));
        s.colour *= PIPE_LIGHT; s.glow *= PIPE_LIGHT;
    } else if (id == WALL) {
        float g = fbm3(p * 17.0), fine = vnoise3(p * 130.0), pit = 0.28 * smoothstep(0.84, 0.95, vnoise3(p * 110.0)), cloud = fbm3(p * vec3(2.6, 1.5, 2.6) + 3.0);
        float stain = smoothstep(0.56, 0.72, fbm3(vec3(p.x * 24.0, p.y * 0.8, p.z * 24.0) + 6.0)) * smoothstep(0.40, 0.62, fbm3(vec3(p.x * 6.0, p.y * 1.3, p.z * 6.0) + 21.0));
        float beside = exp(-pow((p.x - PIPE.x + 0.150) / 0.090, 2.0)) * smoothstep(0.42, 0.62, p.y), ledge = smoothstep(0.84, 0.90, p.y) * smoothstep(1.02, 0.91, p.y), foot = smoothstep(0.34, 0.14, p.y);
        float off_ = spalls(p), bare_ = max(bare(p), off_), rake = clamp(1.0 + 2.5 * (grit(p, bare_) - grit(p + vec3(0.0026, 0.0017, -0.0009), bare_)), 0.18, 2.4);      // lit from the street, so every grain has a bright side and a dark one
        float soaked = smoothstep(0.44, 0.56, fbm3(vec3(p.x * 3.2, p.y * 1.15, p.z * 3.2) + 31.0) + 0.17 * (fbm3(p * 13.0) - 0.5));      // where the rain has got into it: dark, and it shines
        float runs = 0.0; for (int i = 0; i < 5; ++i) { const vec4 RUNS[5] = vec4[5](vec4(-1.06, 0.88, 0.030, 0.80), vec4(-0.44, 0.88, 0.021, 0.62), vec4(-0.33, 0.88, 0.011, 0.40), vec4(-0.45, 4.0, 0.036, 3.1), vec4(-0.98, 4.0, 0.040, 3.1)); vec4 o = RUNS[i]; float x = (p.x - o.x - 0.030 * (fbm(vec2(p.y * 2.6, float(i) * 7.0)) - 0.5)) / (o.z * (0.6 + 0.9 * vnoise(vec2(p.y * 5.0, float(i) * 3.0 + 2.0)))); runs = max(runs, exp(-x * x) * step(p.y, o.y) * (i < 3 ? 1.0 : step(0.88, p.y)) * smoothstep(o.w, 0.3 * o.w, o.y - p.y)); }
        s.colour = vec3(0.092, 0.080, 0.072) * (0.50 + 0.95 * cloud) * (0.72 + 0.50 * g) * (0.74 + 0.52 * fine) * mix(0.62 + 0.76 * vnoise3(ASKEW * p * 150.0), 0.35 + 1.2 * vnoise3(ASKEW * p * 105.0), bare_) * (1.0 - 0.84 * runs) * (1.0 - pit) * (1.0 - 0.50 * stain) * mix(1.16, 0.52, soaked) * (1.0 - 0.30 * off_) * mix(0.72, 1.0, smoothstep(0.10, 1.00, p.y)) * (1.0 - 0.78 * beside);
        float moss = smoothstep(0.38, 0.50, fbm3(p * vec3(11.0, 9.0, 11.0) + 8.0) + 0.10 * max(ledge, foot)) * max(max(ledge, 0.8 * foot), 0.55 * runs) * smoothstep(0.30, 0.55, 0.6 * vnoise3(p * 70.0) + 0.4 * vnoise3(p * 170.0));
        s.colour = mix(s.colour, mix(vec3(0.060, 0.056, 0.018), vec3(0.046, 0.058, 0.016), vnoise3(p * 23.0)) * (0.10 + 1.7 * vnoise3(p * 190.0) * vnoise3(p * 61.0) * 2.0), 0.85 * moss);
        vec2 to_ = (p.xy - vec2(-0.40, 2.05)) * vec2(1.7, 0.85); float gleam = 1.05 * pow(max(rake - 1.20, 0.0), 1.5) * (0.25 + 1.9 * max(soaked, 0.8 * runs)), lamp_ = exp(-max(-0.24 - p.x, 0.0) / 0.40) * mix(0.42, 1.0, smoothstep(0.1, 1.7, p.y)), wet_ = 0.12 + 2.6 * pow(vnoise3(p * vec3(58.0, 70.0, 58.0)), 2.6);
        { float long_ = 0.0; for (int i = 0; i < 2; ++i) { float x_ = p.x * (i == 0 ? 31.0 : 57.0) + 1.3 * vnoise(vec2(p.y * 1.7, float(i) * 9.0)); long_ = max(long_, smoothstep(0.66, 0.90, vnoise(vec2(x_, 0.55 * p.y + 7.0 * float(i)))) * smoothstep(0.48, 0.70, vnoise(vec2(p.x * 7.0 + 3.0, 0.8 * p.y + 5.0 * float(i))))); } s.colour *= 1.0 - 0.42 * long_; gleam += 0.70 * long_ * smoothstep(0.35, 0.8, vnoise3(p * vec3(90.0, 14.0, 90.0))); rake = mix(rake, 1.0, 0.22); }
        vec2 warm_ = (p.xy - vec2(-0.36, 1.62)) * vec2(2.6, 1.15);
        s.glow = s.colour * rake * (vec3(0.165, 0.166, 0.168) + AMBER * vec3(1.0, 1.45, 3.9) * 0.72 * exp(-dot(warm_, warm_)) + AMBER * vec3(0.80, 1.16, 3.0) * (1.45 * lamp_ + 0.90 * smoothstep(0.55, 0.95, s.normal.x))) + (AMBER * vec3(0.200, 0.235, 0.380) * lamp_ + vec3(0.0040, 0.0050, 0.0058)) * gleam * (1.0 - 0.8 * beside)
               + (vec3(0.026, 0.032, 0.037) + AMBER * vec3(0.30, 0.38, 0.75) * lamp_) * (0.35 * smoothstep(0.75, 0.95, s.normal.y) + smoothstep(0.22, 0.45, s.normal.y) * smoothstep(0.92, 0.70, s.normal.y)) * smoothstep(0.70, 0.80, p.y) * (1.0 - 0.9 * step(0.001, off_)) * wet_ * (1.0 - moss) + vec3(0.0058, 0.0072, 0.0082) * exp(-2.4 * p.y);      // spray hangs before its foot
        s.rough = mix(mix(0.62, 0.30, stain), 0.95, moss); s.f0 = mix(0.04, 0.065, stain); s.film = 0.0;
        s.normal = normalize(s.normal + 0.17 * (vec3(fbm3(p * 60.0), fbm3(p * 60.0 + 31.0), fbm3(p * 60.0 + 57.0)) - 0.47));
    } else if (id == HOUSE) {
        vec3 q = houseSpace(p); s.rough = 0.8;
        if (box(q - vec3(-10.0, 5.0, 3.3), vec3(10.3, 6.5, 3.7), 0.0) < 0.0) {      // the corner house: plaster, rain-streaked under every ledge, bare where it came away
            bool side_ = q.x > -0.06 && q.z > 0.02; float under = smoothstep(3.4, 0.0, 4.25 - q.y) * step(q.y, 4.25), along_ = side_ ? q.z : q.x;
            vec3 g_ = q * 0.95 + 5.0; float bare_ = 0.30, grain_ = 0.35 * fbm3(g_ * 5.0) + 0.65 * vnoise3(ASKEW * g_ * 21.0), fine_ = vnoise3(ASKEW * g_ * 47.0), cloud_ = fbm3(q * vec3(0.50, 0.22, 0.50) + 3.0);
            vec2 at_ = vec2(along_ / 1.18 + 0.5 * mod(floor(q.y / 0.53), 2.0), q.y / 0.53), cut_ = 0.5 - abs(fract(at_) - 0.5); vec3 own_ = h3(ivec3(ivec2(floor(at_)), side_ ? 47 : 46)); float gap_ = smoothstep(0.075, 0.015, min(cut_.x * 2.2, cut_.y) + 0.03 * (grain_ - 0.5)), lip_ = smoothstep(0.03, 0.09, fract(at_.y)) * smoothstep(0.20, 0.09, fract(at_.y));
            float rake_ = clamp(1.0 + (side_ ? 1.6 : 2.6) * (grit(g_, bare_) - grit(g_ + (side_ ? vec3(-0.0030, 0.0056, -0.0076) : vec3(0.0076, 0.0056, -0.0030)), bare_)), 0.05, 3.2);
            float soaked_ = smoothstep(0.42, 0.58, fbm3(vec3(along_ * 1.50, q.y * 0.13, 31.0))), chip_ = 0.0, run_ = smoothstep(0.52, 0.66, fbm3(vec3(along_ * 5.6 + 0.5 * cloud_, q.y * 0.11, 5.0))) * smoothstep(0.30, 0.56, fbm3(vec3(along_ * 1.3, q.y * 0.20, 21.0))) * (0.45 + 0.55 * under);
            s.colour = (side_ ? vec3(0.092, 0.080, 0.070) : vec3(0.078, 0.078, 0.080)) * (side_ ? 0.86 + 0.20 * cloud_ : 0.80 + 0.30 * cloud_) * (0.74 + 0.50 * own_.x) * (1.0 - 0.72 * gap_) * (0.50 + 0.95 * grain_) * mix(0.70 + 0.60 * fine_, 0.40 + 1.15 * vnoise3(ASKEW * g_ * 44.0), bare_) * mix(side_ ? 1.02 : 1.12, side_ ? 0.88 : 0.66, soaked_) * (1.0 - (side_ ? 0.50 : 0.80) * run_) * (1.0 - (side_ ? 0.15 : 0.35) * chip_) * mix(0.55, 1.0, smoothstep(0.0, 1.6, q.y + 0.9 * (cloud_ - 0.5))) * (1.0 - 0.72 * smoothstep(0.42, 0.04, 4.22 - q.y) * step(q.y, 4.22)) * (1.0 + 0.9 * smoothstep(0.07, 0.0, abs(q.y - 4.42)));      // the ledge: its own top wet, its shadow under it
            s.rough = mix(0.90, 0.74, soaked_);
            vec2 lit_ = max(abs(q.xy - LIT_WINDOW.xy) - vec2(0.60, 0.88), 0.0); float d2_ = dot((q.zy - vec2(0.95, 3.30)) * vec2(1.0, 1.1), (q.zy - vec2(0.95, 3.30)) * vec2(1.0, 1.1));
            s.glow = s.colour * rake_ * ((side_ ? vec3(0.060, 0.056, 0.052) : vec3(0.172, 0.182, 0.192) + (q.z < 0.1 ? vec3(0.95, 0.33, 0.070) * (0.34 * exp(-3.4 * length(lit_)) + 0.10 * exp(-1.1 * length(lit_))) : vec3(0.0))) * (0.6 + 0.6 * smoothstep(5.0, 0.0, q.y)) * (1.0 + 0.5 * s.normal.y) + (side_ ? (AMBER * vec3(1.0, 1.25, 2.4) * 4.6 * exp(-2.1 * d2_) + vec3(1.0, 0.36, 0.150) * 1.7 / (1.0 + 0.26 * d2_)) * mix(1.0, 0.5, smoothstep(4.1, 4.5, q.y)) : vec3(0.0))) + vec3(0.0038, 0.0048, 0.0056) * pow(max(rake_ - 1.15, 0.0), 1.4) * (0.2 + 1.6 * max(soaked_, run_)) + (side_ ? AMBER * vec3(0.045, 0.060, 0.120) : vec3(0.0042, 0.0056, 0.0066)) * lip_ * smoothstep(0.35, 0.75, vnoise(vec2(along_ * 3.1, floor(at_.y) * 7.0))) * (0.4 + 1.2 * own_.y); s.normal = normalize(s.normal + 0.10 * (vec3(vnoise3(q * 41.0), vnoise3(q * 41.0 + 31.0), vnoise3(q * 41.0 + 57.0)) - 0.5));
            { float hang_ = smoothstep(0.25, 0.72, fbm(vec2((q.x + q.z) * 0.62 + 3.0, 0.6 * q.y))), high_ = mix(0.30, 1.05, hang_); s.glow = mix(s.glow, vec3(0.0190, 0.0186, 0.0190), 0.95 * exp(-q.y / high_)); s.colour *= 1.0 - 0.8 * exp(-q.y / high_); }
            if (length(q.xz - vec2(0.105, 0.30)) < 0.135 && q.y < 4.2) { s.colour = vec3(0.020, 0.018, 0.016); s.rough = 0.5; s.glow = AMBER * vec3(0.045, 0.060, 0.11) * smoothstep(0.10, 0.75, dot(normalize(q.xz - vec2(0.105, 0.30)), vec2(0.45, 0.89))) * smoothstep(0.6, 3.6, q.y) * (0.5 + vnoise(vec2(q.y * 9.0, 2.0))); }
            if (q.x < -0.10 && q.x > -0.45 && q.z > 1.0) { s.colour = vec3(0.045, 0.028, 0.018); s.rough = 0.45; s.glow = AMBER * vec3(1.0, 1.3, 2.2) * 0.012 * (0.35 + 0.9 * smoothstep(0.0, 3.4, q.y)); }      // the door
            else if (side_ && abs(q.z - DOOR.z) < 1.12 && abs(q.z - DOOR.z) > 0.84 && q.y < 3.85) s.glow *= q.z < DOOR.z ? 0.45 : 1.35;      // its frame: one side in shadow, one in the lamp
        } else {
            int which = 0; float near = 1e9; for (int i = 0; i < TOWERS; ++i) { float d = box(p - vec3(TOWER_AT[i].x, 0.5 * TOWER_SIZE[i].y, TOWER_AT[i].y), vec3(TOWER_SIZE[i].x, 0.5 * TOWER_SIZE[i].y, TOWER_SIZE[i].z), 0.0); if (d < near) { near = d; which = i; } }
            vec3 u = p - vec3(TOWER_AT[which].x, 0.0, TOWER_AT[which].y), h; vec2 over = abs(u.xz) - TOWER_SIZE[which].xz, grid, f, half_; ivec2 c; float x = over.y > over.x ? u.x : u.z; towerWindow(which, vec2(x, u.y), grid, c, f, half_); h = h3(ivec3(c, which + 40));
            s.colour = mix(vec3(0.150, 0.138, 0.125), vec3(0.150, 0.095, 0.070), h3(ivec3(which, 2, 88)).x) * (0.4 + 1.0 * fbm3(vec3(u.x * 1.2, u.y * 0.25, u.z * 1.2))) * (0.7 + 0.6 * fbm3(u * 5.0)) * pow(stonework(u, x, 1.9), 1.7) * (0.55 + 0.9 * h3(ivec3(int(floor(u.y / grid.y)), which, 91)).x);
            s.glow = s.colour * (vec3(0.050, 0.030, 0.018) * exp(-u.y * 0.30) + vec3(0.012, 0.032, 0.043)) * (0.55 + 0.45 * s.normal.y + 0.35 * max(-s.normal.z, 0.0));      // what the lamps nobody sees throw up from the street
            const vec3 PANE_AT[5] = vec3[5](vec3(34.40, 5.30, 94.0), vec3(35.60, 5.30, 94.0), vec3(41.00, 6.15, 94.0), vec3(43.55, 8.45, 94.0), vec3(28.17, 9.55, 41.0)); const vec2 PANE[5] = vec2[5](vec2(0.0), vec2(0.0), vec2(0.42, 0.72), vec2(0.72, 1.15), vec2(0.32, 0.52));
            vec3 panes_ = vec3(0.0); for (int i = 0; i < 5; ++i) { if (abs(p.z - PANE_AT[i].z) > 0.8) continue; vec2 e_ = p.xy - PANE_AT[i].xy; if (abs(e_.x) < PANE[i].x && abs(e_.y) < PANE[i].y) panes_ = (i == 3 ? vec3(0.95, 0.33, 0.12) * 3.0 * smoothstep(-0.9, 0.5, e_.y / PANE[i].y) : i == 4 ? vec3(0.17, 0.50, 0.68) * 1.0 : vec3(0.26, 0.56, 0.74) * 3.6 * smoothstep(-1.1, 0.2, e_.y / PANE[i].y)) * (0.75 + 0.5 * vnoise(e_ * 5.0)) * smoothstep(0.02, 0.05, abs(e_.x)) * (i == 4 ? 0.62 * smoothstep(1.0, 0.45, abs(e_.x) / PANE[i].x) * smoothstep(1.0, 0.55, abs(e_.y) / PANE[i].y) : 1.0); }
            if (near < -0.19 && abs(s.normal.y) < 0.5) {      // glass: dark, or somebody is in
                vec3 h2 = h3(ivec3(c, which + 60)); s.colour = vec3(0.012); s.rough = 0.15; s.f0 = 0.05; s.glow *= 0.12;
                float blind = step(0.45, h2.x) * smoothstep(-0.02, 0.02, f.y - half_.y * (1.4 * h2.y - 0.7)), curtain = step(h2.x, 0.45) * smoothstep(0.35, 0.6, abs(f.x) / half_.x + 0.3 * h2.y);
                float room = mix(1.0, 0.20, max(blind, curtain)) * (0.30 + 0.9 * exp(-dot(f - vec2(h2.z - 0.5, 0.2), f - vec2(h2.z - 0.5, 0.2)) * 3.0)) * (0.6 + 0.8 * vnoise(f * vec2(4.0, 3.0) + 9.0 * h.xy));
                bool lit = h.x > (c.y == 0 ? 0.985 : 0.94); gPane = float(h.x > 0.80); if (!lit && h.x > 0.80) s.glow = room * mix(vec3(0.92, 0.40, 0.115), COOL * vec3(1.0, 0.9, 0.8), step(0.80, h.y)) * mix(0.05, 0.45, smoothstep(45.0, 85.0, t)); if (lit) s.glow = room * mix(vec3(0.92, 0.40, 0.115), COOL * vec3(1.6, 1.1, 0.8), step(0.80, h.y)) * (0.30 + 1.5 * h.z * h.z) * (h.y > 0.80 ? 0.9 : 0.8) * mix(1.0, 2.6, smoothstep(45.0, 90.0, t)) * (c.y == 0 ? 1.4 : 1.0);
            }
            s.glow += panes_; if (panes_.x > 0.0) gPane = p.z < 50.0 ? 0.70 : 1.0;      // (the near one is dim: of its light the picture's curve takes nothing)
        }
    } else if (id == GLOW) {
        ivec2 which_; vec3 w = windowAt(houseSpace(p), which_); float much_ = litAt(which_); bool dark_ = which_ != ivec2(0, 0); gPane = float(dark_ && much_ > 0.0);
        float fold = 0.5 + 0.5 * sin(w.x * 38.0 + 3.0 * vnoise(w.xy * vec2(2.0, 0.8))), drawn_ = smoothstep(0.30, 0.42, abs(w.x) + 0.10 * (w.y - 0.2));
        float room = mix(0.55 + 0.6 * vnoise(w.xy * vec2(2.6, 1.7) + 5.0), 0.42 + 0.35 * fold, drawn_);
        room *= 0.30 + 0.9 * exp(-dot(w.xy - vec2(0.12, 0.05), w.xy - vec2(0.12, 0.05)) * 2.6);
        room *= 1.0 - 0.7 * smoothstep(0.02, -0.02, length((w.xy - vec2(-0.16, -0.74)) * vec2(1.0, 0.7)) - 0.13);
        s.colour = vec3(0.02); s.rough = 0.16; float pane = h3(ivec3(ivec2(floor(vec2(w.x / 0.40 + 0.5, (w.y + 0.88) / 0.44))), 21)).x; room = clamp(room * mix(0.55, 1.25, pane) + 0.06, 0.0, 1.6); room *= smoothstep(-1.15, -0.2, w.y) * 0.6 + 0.4;
        room *= 0.75 + 0.5 * fbm(w.xy * vec2(7.0, 5.0) + 3.0); s.glow = dark_ ? vec3(0.0030, 0.0038, 0.0045) + vec3(1.00, 0.355, 0.105) * 0.80 * much_ * (0.10 + 1.15 * room * mix(1.0, 0.02, (which_.y == 0 ? 1.0 : 0.55) * smoothstep(0.02, -0.10, w.y))) : mix(vec3(0.62, 0.16, 0.020) * room, vec3(3.0, 1.06, 0.215) * room * room, smoothstep(0.25, 0.95, room)) * 1.22;
    } else if (id == FRAME) { s.colour = vec3(0.060, 0.042, 0.028); s.rough = 0.5; }
    else if (id == PAVE) {
        vec2 q = abs(fract(p.xz * mat2(0.934, -0.358, 0.358, 0.934) / vec2(0.9, 0.6)) - 0.5); s.colour = vec3(0.10, 0.098, 0.095) * (0.5 + 0.8 * fbm(p.xz * 6.0)) * (1.0 - 0.7 * smoothstep(0.47, 0.5, max(q.x, q.y))); s.rough = 0.7; s.film = 0.55 * smoothstep(0.42, 0.58, fbm(p.xz * 1.6)) * smoothstep(0.90, 0.99, s.normal.y); s.soak = smoothstep(0.90, 0.99, s.normal.y); float hang_ = 0.35 + 1.1 * smoothstep(0.30, 0.70, fbm(p.xz * 0.9 + 5.0)); s.glow += vec3(0.0050, 0.0051, 0.0053) * hang_; s.colour *= 0.55 * mix(0.25, 1.0, smoothstep(0.5, 0.95, s.normal.y)); s.glow = s.colour * vec3(0.110, 0.104, 0.098);
    } else if (id == GRASS) { s.colour = vec3(0.050, 0.070, 0.018) * (0.5 + 1.0 * vnoise3(p * 40.0)); s.rough = 0.55; s.soak = 0.3;
    } else { float wear = fbm3(p * vec3(16.0, 7.0, 16.0)); s.colour = mix(vec3(0.050, 0.048, 0.046), vec3(0.095, 0.042, 0.020), smoothstep(0.52, 0.66, wear)) * (0.5 + 0.9 * fbm3(p * 9.0));
        if (p.z < 8.0) {      // nearly black, what was pasted round it worn to pale bands; cold light down one edge, the lamps in broken drops down the other
            vec3 a = p - vec3(-0.12, KERB_H, 4.5); vec2 rim = normalize(a.xz + 1e-5); float u_ = dot(rim, vec2(0.965, 0.26)), dirt_ = fbm3(vec3(rim * 2.6, p.y * 3.2)), runs_ = fbm3(vec3(rim * 8.0, p.y * 0.55 + 3.0)), fine_ = vnoise3(p * 130.0), band = 0.0;
            const vec3 BAND[5] = vec3[5](vec3(1.79, 0.062, 0.95), vec3(1.43, 0.105, 1.0), vec3(1.625, 0.030, 0.35), vec3(0.83, 0.085, 0.42), vec3(2.12, 0.040, 0.30)); for (int i = 0; i < 5; ++i) band = max(band, BAND[i].z * smoothstep(0.010, -0.006, abs(p.y - BAND[i].x + 0.012 * u_) - BAND[i].y + 0.036 * (fbm3(vec3(rim * 2.6, p.y * 8.0) + 7.0 * float(i)) - 0.5) + 0.014 * (vnoise3(p * 85.0) - 0.5)));
            float worn_ = smoothstep(0.30, 0.62, dirt_ + 0.25 * (fbm3(p * 31.0) - 0.5)), ink = smoothstep(0.56, 0.64, vnoise3(vec3(rim * 5.0, p.y * 34.0) + 2.0)) * smoothstep(0.42, 0.55, vnoise3(vec3(rim * 2.0, p.y * 7.0) + 9.0)); band *= mix(0.55, 1.0, worn_) * (1.0 - 0.75 * ink) * (1.0 - 0.35 * smoothstep(0.52, 0.66, runs_));
            float crust_ = smoothstep(0.44, 0.60, fbm3(ASKEW * p * vec3(13.0, 9.0, 13.0) + 5.0) + 0.16 * (vnoise3(p * 74.0) - 0.5)), mud_ = smoothstep(0.62, 0.0, p.y - KERB_H - 0.30 * fbm3(vec3(rim * 3.0, 4.0)) ) * smoothstep(0.30, 0.58, vnoise3(p * 46.0) * 0.5 + 0.5 * fbm3(p * 17.0)), rust_ = smoothstep(0.55, 0.66, fbm3(vec3(rim * 4.0, p.y * 2.4) + 13.0));
            { float line_ = smoothstep(0.30, 0.55, vnoise(vec2(u_ * 21.0, floor(p.y * 88.0) * 3.0))) * smoothstep(0.62, 0.38, abs(fract(p.y * 88.0) - 0.5) * 2.0); band *= 1.0 - 0.55 * line_ * smoothstep(0.35, 0.55, vnoise(vec2(p.y * 11.0, 6.0))); } band *= (1.0 - 0.72 * crust_) * mix(1.0, 0.40, rust_) * (0.45 + 0.75 * dirt_); s.colour = mix(vec3(0.024, 0.020, 0.013) * (0.35 + 1.5 * dirt_), vec3(0.176, 0.178, 0.180) * mix(vec3(1.0), vec3(0.78, 0.58, 0.38), smoothstep(0.36, 0.62, dirt_)), band); s.colour = mix(s.colour, mix(vec3(0.098, 0.074, 0.036), vec3(0.060, 0.060, 0.030), vnoise3(p * 19.0)), 0.62 * crust_ * (1.0 - 0.6 * band)); s.colour = mix(s.colour, vec3(0.120, 0.050, 0.018), 0.55 * rust_ * (1.0 - band)); s.colour = mix(s.colour, vec3(0.105, 0.084, 0.056), 0.80 * mud_); s.colour *= (0.70 + 0.6 * fine_) * (1.0 - 0.45 * smoothstep(0.50, 0.64, runs_)); s.rough = 0.72; s.f0 = 0.018; s.soak = 0.25;
            float body_ = 0.35 + 0.65 * sqrt(max(1.0 - u_ * u_, 0.0)), wet_ = (0.45 + 0.9 * smoothstep(0.38, 0.62, runs_)) * (0.6 + 0.8 * fine_), drop_ = smoothstep(0.42, 0.74, 0.62 * vnoise3(vec3(rim * 6.0, p.y * 21.0) + 4.0) + 0.38 * vnoise3(vec3(rim * 9.0, p.y * 63.0))), cold_ = 0.45 + 0.75 * smoothstep(0.30, 0.65, vnoise(vec2(p.y * 6.5, 2.0))) + 0.25 * vnoise(vec2(p.y * 40.0, 5.0));
            s.glow = s.colour * (vec3(0.185, 0.214, 0.238) * body_ + AMBER * vec3(0.55, 0.80, 1.6) * smoothstep(0.30, 0.95, u_)) + vec3(0.0011, 0.0013, 0.0014) * wet_ * body_
                   + vec3(0.090, 0.175, 0.255) * cold_ * smoothstep(0.46, 0.66, 0.72 * vnoise(vec2(p.y * 5.5, 11.0)) + 0.28 * vnoise(vec2(p.y * 31.0, 3.0))) * smoothstep(-0.80, -0.985, u_) + vec3(0.0070, 0.0125, 0.0170) * wet_ * smoothstep(-0.55, -0.95, u_)
                   + AMBER * vec3(0.44, 0.66, 1.9) * (0.05 + 1.9 * drop_ * drop_ * drop_) * smoothstep(0.86, 0.955, u_) + AMBER * vec3(0.085, 0.105, 0.190) * wet_ * smoothstep(0.52, 0.96, u_) + AMBER * vec3(0.10, 0.13, 0.26) * smoothstep(0.52, 0.66, vnoise3(p * 15.0)) * smoothstep(0.0, 0.5, beads(a)) * smoothstep(-0.2, 0.8, u_); { float up_ = o_up(p), line_ = 0.010 + 0.016 * vnoise(rim * 5.0 + 3.0) + 0.006 * vnoise(rim * 17.0); s.glow *= mix(0.30, 1.0, smoothstep(0.0, 0.10, up_)); s.glow += (vec3(0.030, 0.048, 0.062) * smoothstep(0.5, -0.9, u_) + AMBER * vec3(0.16, 0.20, 0.36) * smoothstep(-0.3, 0.9, u_)) * smoothstep(0.007, 0.0, abs(up_ - line_)) * (0.25 + 1.3 * pow(vnoise(rim * 11.0 + 5.0), 2.0)); } return s; }
        if (p.z < 8.0) { float paper = smoothstep(0.0, 0.01, abs(p.y - 1.62) * -1.0 + 0.10 + 0.012 * vnoise3(p * 30.0)) + smoothstep(0.0, 0.01, abs(p.y - 0.98) * -1.0 + 0.055 + 0.02 * vnoise3(p * 21.0)); s.colour = mix(s.colour, vec3(0.070, 0.060, 0.050) * (0.35 + 0.9 * vnoise3(p * vec3(60.0, 90.0, 60.0))), clamp(paper, 0.0, 1.0) * smoothstep(0.30, 0.46, fbm3(p * 11.0 + 5.0))); }
        if (p.z > 12.0) for (int i = 0; i < 5; ++i) { if (i == 3) continue; vec3 a = p - LAMP[i].at; float head_ = i == 0 ? 0.74 : i == 2 ? 0.52 : 0.66; if (length(a.xz) < 0.62 && a.y < 0.028 * head_ && a.y > -0.30) s.glow = mix(vec3(2.0, 0.60, 0.085), vec3(12.0, 7.0, 2.6), smoothstep(0.32, 0.08, length(a.xz) / head_) * smoothstep(0.05, -0.12, a.y / head_)); }
        { const vec3 SMALL[3] = vec3[3](vec3(33.6, 5.10, 66.0), vec3(35.6, 5.10, 84.0), vec3(43.5, 5.10, 90.0)); for (int i = 0; i < 3; ++i) if (dot(p - SMALL[i], p - SMALL[i]) < 0.16) s.glow = AMBER * vec3(1.0, 1.2, 1.6) * (i == 0 ? 9.0 : 16.0); }
        if (p.z > 30.0) for (int i = 1; i < 7; ++i) { if (i == 5) continue; vec3 to = LAMP[i].at - p; float d2 = dot(to, to); s.glow += (i == 3 || i == 6 ? vec3(0.004, 0.024, 0.048) : AMBER * 0.45) * exp(-0.55 * sqrt(d2)); }
        if (p.z < 8.0) s.colour *= 0.40; s.f0 = p.z < 8.0 ? 0.035 : 0.06; if (p.z > 12.0) s.soak = 0.15; s.rough = p.z > 12.0 ? 0.75 : mix(0.42, 0.8, smoothstep(0.46, 0.62, wear)); if (p.z < 8.0) s.normal = normalize(s.normal + 0.20 * (vec3(vnoise3(p * 34.0), 0.5, vnoise3(p * 34.0 + 31.0)) - 0.5)); }
    return s;
}
// ---- light
float cool(vec3 o, vec3 v) { return smoothstep(0.885, 0.998, dot(v, normalize(LAMP[3].at - o))); }
vec3 night(vec3 v) { return mix(vec3(0.0030, 0.0031, 0.0034), vec3(0.0056, 0.0050, 0.0048), smoothstep(0.05, 0.5, v.y)) + 0.25 * mix(vec3(0.0060, 0.0064, 0.0066), vec3(0.0085, 0.0155, 0.0200), cool(vec3(0.6, 1.5, 0.0), v)) * exp(-5.5 * max(v.y, 0.0)); }      // what the eye sees over the roofs; the road's water keeps the paler one
vec3 sky(vec3 v) { float up = max(v.y, 0.0); return mix(vec3(0.0120, 0.0165, 0.0200), vec3(0.0160, 0.0185, 0.0215), smoothstep(0.0, 0.35, up)) * 1.5; }
// What the wet air between here and there holds of each lamp: the light along the ray, in closed form.
vec3 mist(vec3 o, vec3 v, float t) {      // nothing near; far down the street it swallows the houses
    float far = max(min(t, 110.0) - 9.0, 0.0), near = min(t, 9.0), low = exp(-max(o.y + v.y * min(t, 60.0) * 0.6, 0.0) * 0.10); return mix(vec3(0.0120, 0.0128, 0.0132), vec3(0.0066, 0.0235, 0.0345), cool(o, v)) * (1.0 - exp(-0.024 * far - 0.016 * near - 0.00016 * far * far)) * mix(0.24, 1.32, low);
}
vec3 ground(vec3 o, vec3 v, float t) {      // rain breaks to spray on the road and hangs there: every house stands in it to its knees
    float far = min(t, 90.0), a = 7.0; if (far <= a) return vec3(0.0); float y0 = o.y + v.y * a, k = 0.55 * v.y, run = far - a, thick = abs(k) < 1e-4 ? run : (1.0 - exp(-clamp(k * run, -20.0, 20.0))) / k; thick *= exp(-0.55 * max(y0, 0.0));
    return mix(vec3(0.0165, 0.0160, 0.0165), vec3(0.0120, 0.0265, 0.0360), cool(o, v)) * (1.0 - exp(-0.034 * max(thick, 0.0)));
}
// The spray that stands on the road far off, thick to a man's height, lit by each lamp over it and drifting in banks.
vec3 spray(vec3 o, vec3 v, float t) {
    float far = min(t, 95.0); if (far < 12.0) return vec3(0.0); vec3 sum = vec3(0.0); float dt = (far - 12.0) / 5.0;
    for (int i = 0; i < 5; ++i) { vec3 p = o + v * (12.0 + dt * (float(i) + 0.75)); float high = max(p.y, 0.0), thick = exp(-0.95 * high) + 0.10 * exp(-0.16 * high); if (thick < 0.02) continue;
        vec2 q = p.xz * 0.16, blows = vec2(0.05, 0.02); thick *= 0.25 + 1.6 * smoothstep(0.25, 0.80, 0.62 * vnoise3(vec3(q + SPRAY(blows), 0.35 * high + SPRAY(0.05))) + 0.38 * vnoise3(vec3(q * 2.7 + 5.0 + SPRAY(blows * 2.7), 0.8 * high)));
        vec3 light = mix(vec3(0.0110, 0.0112, 0.0118), vec3(0.0085, 0.0200, 0.0275), cool(o, v)); for (int k = 0; k < 7; ++k) { if (k == 5) continue; vec3 to = LAMP[k].at - p; float d2 = dot(to, to) + 6.0; light += LIT(k) * LAMP[k].size * LAMP[k].size * (k == 3 || k == 6 ? 0.055 : k == 0 ? 0.0085 : 0.0135) / d2; }
        sum += light * thick * (1.0 - exp(-0.060 * dt)) * exp(-0.010 * float(i) * dt); }
    return sum;
}
vec3 banks(vec3 o, vec3 v, float t) {
    const float ROW[4] = float[4](27.0, 41.0, 57.0, 78.0); vec3 sum = vec3(0.0); if (v.z < 0.05) return sum;
    for (int i = 0; i < 4; ++i) { float d = ROW[i] / v.z; if (d > t) break; vec3 p = o + v * d; float high = max(p.y, 0.0); vec2 q = vec2(p.x * 0.085 + 9.0 * float(i), p.y * 0.17), blows = vec2(0.022 * float(i + 1), 0.0); float thick = smoothstep(0.22, 0.78, 0.62 * vnoise(q + SPRAY(blows)) + 0.38 * vnoise(q * 2.7 + 4.0 + SPRAY(blows * 2.7))) * (exp(-0.13 * high) + 0.55 * exp(-0.55 * high));
        vec3 light = mix(vec3(0.0058, 0.0064, 0.0072), vec3(0.0030, 0.0078, 0.0112), cool(o, v)); for (int k = 0; k < 7; ++k) { if (k == 5) continue; vec3 to = LAMP[k].at - p; float d2 = dot(to, to); light += LIT(k) * LAMP[k].size * LAMP[k].size * (k == 3 || k == 6 ? 0.020 : 0.0032) / (d2 + 9.0); } sum += light * thick; }
    return sum;
}
""" + HUNG_GLSL + """vec3 air(vec3 o, vec3 v, float t) {
    float c_ = cool(o, v); return hung(o, v, t) + (mist(o, v, t) + ground(o, v, t) + 0.74 * spray(o, v, t) + (gCoarse ? vec3(0.0) : banks(o, v, t))) * mix(vec3(0.88, 0.96, 1.08), vec3(0.56, 0.51, 0.49), c_);
}
// ---- how each lamp serves each thing here
float shade(float up);
bool hooded(int i) { return i != 3 && i != 6; }
vec2 edgesAt(vec3 p) { return vec2(1.0); }      // how much of the wet edges' light a thing's ends and its folds take here
vec4 perch(vec3 r) { return vec4(0.0); }
float gWide = 1.0;      // how much wider than a mirror's a column is looked at: what glitters beside it
vec3 litRain(vec3 p, vec3 w) { return vec3(0.0); }      // the rain alight, as standing water finds it that way
vec3 beadsAlong(vec3 p) { return p; }      // the place as the beads have it: drawn long where water runs along
vec4 glintAt(int i) { return vec4(LAMP[i].at, 1.0); }      // where the water's glints have it, and how much of it
bool isGround(int id) { return id == ROAD || id == SLAB || id == KERB || id == PAVE; }
float liveWater(int id, vec3 n) { return id == PAVE ? 0.0 : smoothstep(0.78, 0.93, n.y); }
float wetHere(int id, vec3 p, vec3 n) {      // a kerbstone's worn edge shines in places only
    return id == KERB ? 1.0 - smoothstep(0.35, 0.60, n.y) * smoothstep(0.97, 0.88, n.y) * (0.97 - 0.75 * smoothstep(0.52, 0.78, vnoise3(p * vec3(46.0, 70.0, 46.0)))) : 1.0;
}
float glossOf(int id) { return id == HOUSE ? 0.22 : 1.0; }      // plaster drinks its water: no lacquer on the wall under the lamp
float softAt(vec3 p) { return 0.0; }      // how far past its own edges a pixel gathers there (concrete_alley)
float throwsAt(int i, int id, vec3 w) { return i == 5 || i == 7 ? 1.0 : i == 0 && id == HOUSE ? 0.16 * smoothstep(-0.30, 0.24, w.y) * mix(1.0, 0.30, smoothstep(0.35, 0.80, w.y)) : shade(w.y); }
float startsPast(int id, vec3 p) { return id == WALL && p.z > 3.5 ? 1.2 : 0.0; }      // the near post draws no ruled line on the pier
vec3 lampOn(int i, int id, vec3 p, float far, vec3 add) {
    if (i == 2 && id == HOUSE) add *= 0.30; if (id == POST && p.z < 8.0 && i != 5 && i != 7) add *= 0.22; if (id == POST && p.z > 15.0) { float a_ = max(add.r, max(add.g, add.b)); add *= (0.30 + 0.9 * vnoise3(p * vec3(9.0, 3.0, 9.0))) * 0.80 / (1.0 + 2.2 * a_) * (1.0 + 2.2 * exp(-0.8 * far)); } if (id == HOUSE && p.z > 38.0) add *= 0.25; if (i == 0 && id == HOUSE) add = mix(add, dot(add, vec3(0.33)) * vec3(1.75, 0.92, 0.40), 0.55) * 0.62;
            if ((i == 5 || i == 7)) { if (id == ZINC) add *= 0.20; else if (id == POST) add *= 0.10; else if (id == WALL) add *= 0.16; else if (id == SLAB || id == KERB) add = mix(add, dot(add, vec3(0.33)) * vec3(0.92, 1.0, 1.08), 0.45) * 0.72; }
    return add;
}
"""
LIGHT_GLSL = """
// Street lamps look down: a wall as high as the lamp gets little of it, the road under it all.
float shade(float up) { return mix(0.03, 0.8, smoothstep(0.05, 0.85, up)); }
float ggx(float nh, float a) { float a2 = a * a, d = nh * nh * (a2 - 1.0) + 1.0; return a2 / (PI * d * d); }
float smith(float nv, float nl, float a) { float a2 = a * a; return 0.5 / (nl * sqrt(nv * nv * (1.0 - a2) + a2) + nv * sqrt(nl * nl * (1.0 - a2) + a2)); }
float fresnel(float f0, float c) { return f0 + (1.0 - f0) * pow(1.0 - c, 5.0); }
"""
STREET_GLSL = NUMBERS_GLSL + CORNER_GLSL + MARCH_GLSL + CORNER_STUFF_GLSL + LIGHT_GLSL
#: What the eye's ray of every place of a step has met, handed from the entry that marches it (``rays_text``, ``rays_mirror_text``) to the
#: one that asks what is there (``stuff_text``) and on to the light (``street_text``, ``mirror_text``): one entry with all of it
#: took a driver 20 s to compile, and the longest of these takes a quarter of that. One layer below the other: where the ray starts and
#: how far it runs; which way, and the thing it met; then the thing's ``Stuff``; last the sample it is and its lot (``gSeed``). In each the
#: picture from under the road lies below the street's band. In numbers of 32 bits: nothing is lost on the way.
HITS, HITS_LAYERS = "hits", 6
HITS_GLSL = """
layout(rgba32f, binding = %d) %s uniform image2D uHits;
const int DONE = 0, UNKNOWN = -1, NOTHING = -2, SKY = -3, DARK = -4, SHOWN = -5;      // instead of a thing: no more to do here; which one is not known; none met; from under the road only: it comes above it past everything, it never does, the copy has it
ivec2 hit(int layer) {
    int rows = int(u_street_plan.y), from = layer * (rows + rows / 2);
#ifdef STREET_MIRROR
    from += rows;
#endif
    return ivec2(gl_GlobalInvocationID.xy) + ivec2(0, from);
}
"""
HELD_GLSL = """
Stuff held() {      // what the eye's ray met, as ``stuff_text`` found it
    vec4 a = imageLoad(uHits, hit(2)), b = imageLoad(uHits, hit(3)), c = imageLoad(uHits, hit(4)), d = imageLoad(uHits, hit(5));
    Stuff s; s.colour = a.rgb; s.rough = a.w; s.normal = b.xyz; s.f0 = b.w; s.glow = c.rgb; s.film = c.w; s.soak = d.x; gPane = d.y; return s;
}
int sampled() { vec4 d = imageLoad(uHits, hit(5)); uint high = uint(d.z); gSeed = (high << 16) + uint(d.w); return int(high >> 16); }      // which sample of its place it is; its lot goes on where the ray's ended
"""
#: Both entries that march an eye's ray end like this: where it ended, for the next one. ``ended``: the ray, and the thing it met.
_ENDED = """
void main() {
    vec3 o = vec3(0.0), v = vec3(0.0); float t = 0.0; int turn = 0, id = ended(o, v, t, turn); imageStore(uHits, hit(1), vec4(v, float(id))); if (id == DONE) return;
    imageStore(uHits, hit(0), vec4(o, t)); imageStore(uHits, hit(5), vec4(0.0, 0.0, float((uint(turn) << 16) + (gSeed >> 16)), float(gSeed & 0xffffu)));
}
"""
#: How light falls: from what the eye's ray met on, by two more hops. Those see the street coarse, and the text says so where it asks
#: for it: a compiler that cannot tell keeps all the fine grain in here too, and takes 12 to 19 s instead of 2 to 4.
TRACE_GLSL = HELD_GLSL + """
mat3 frame(vec3 n) { vec3 a = abs(n.y) < 0.9 ? vec3(0, 1, 0) : vec3(1, 0, 0), x = normalize(cross(a, n)); return mat3(x, cross(n, x), n); }
vec3 bend(vec3 n, vec3 v, float a) { float r1 = rnd(), r2 = rnd(), c = sqrt((1.0 - r1) / (1.0 + (a * a - 1.0) * r1)), s = sqrt(1.0 - c * c); return frame(n) * vec3(s * cos(2.0 * PI * r2), s * sin(2.0 * PI * r2), c); }
int seenLamp(vec3 o, vec3 v, float t) {
    int k = -1;
    for (int i = 0; i < LAMPS; ++i) { if (!seen(i)) continue; vec3 q = LAMP[i].at - o; float b = dot(q, v); vec3 e = q - v * b; if (!gCoarse && hooded(i)) e.y *= e.y < 0.0 ? 3.0 : 1.7; if (b > 0.0 && b < t && dot(e, e) < LAMP[i].size * LAMP[i].size) { t = b; k = i; } }
    return k;
}
float coneOf(int k, vec3 p) { vec3 q = LAMP[k].at - p; float s2 = LAMP[k].size * LAMP[k].size / dot(q, q); return s2 / (1.0 + sqrt(1.0 - s2)); }   // 1 - cos
vec3 tame(vec3 c, float most) { return c * min(1.0, most / max(max(c.x, max(c.y, c.z)), 1e-6)); }      // a rare bright ray held down, its colour kept
struct Skin { vec3 n; vec3 body; float a, f0, mirror, gloss; };
float gLive, gReach[LAMPS]; bool gNoLamps = false; vec4 gSkin;
float gShade = 1.0;
vec3 skinLight(Skin k, vec3 v, vec3 w, out float pdf) {       // what goes from w to the eye, times the cosine
    float nl = dot(k.n, w), nv = max(dot(k.n, -v), 0.02); pdf = 0.0; if (nl <= 0.0) return vec3(0.0);
    vec3 h = normalize(w - v); float nh = max(dot(k.n, h), 1e-4), vh = max(dot(-v, h), 1e-4), d = ggx(nh, k.a);
    pdf = k.mirror * d * nh / (4.0 * vh) + (1.0 - k.mirror) * nl / PI;
    return (k.body / PI * gShade * (1.0 - fresnel(k.f0, nv)) + k.gloss * d * smith(nv, nl, k.a) * fresnel(k.f0, vh)) * nl;
}
const int HOPS = 3;
float gFar; int gTurn;
// What comes along a ray of the eye that ended t away on the thing id (``HITS_GLSL``), and so on from there.
vec3 trace(vec3 o, vec3 v, float t, int id) {
    for (int i = 0; i < LAMPS; ++i) gReach[i] = 0.0; gLive = 0.0;
    gSkin = vec4(0.0, 0.0, 0.0, 120.0); vec3 sum = vec3(0.0), through = vec3(1.0); float from = 0.0;     // the pdf of the way here (0: the eye's own ray)
    for (int hop = 0; hop < HOPS; ++hop) {
        bool met;
        if (hop == 0) { met = id != NOTHING; gFar = met ? t : 120.0; } else { gCoarse = true; int gid; float tg = groundOn(o, v, gid); met = seek(o, v, min(120.0, tg), t); if (met) id = -1; else if (tg < 120.0) { met = true; t = tg; id = gid; } } if (!met) t = 120.0;
        vec3 got = air(o, v, t) * (hop == 0 ? 1.0 : 0.8);
        int k = seenLamp(o, v, t + 0.3);
        if (k >= 0 && !(gNoLamps && hop == 0)) { float pl = 1.0 / (2.0 * PI * coneOf(k, o)); got += LAMP[k].light * clear(length(LAMP[k].at - o)) * (hop == 0 ? min(1.0, 26.0 / max(LAMP[k].light.x, LAMP[k].light.z)) : from / (from + pl)); }
        if (!met && k < 0) {
#ifdef STREET_MIRROR
            got += sky(v);
#else
            got += hop == 0 ? night(v) : sky(v);
#endif
        }
        if (v.z > 0.0) got += farLights(o, v, t);
        Stuff s; vec3 p = o + v * t;
        if (met) { if (hop == 0) s = held(); else { gCoarse = true; s = stuffAt(p, id, t); } got += s.glow * clear(t); if (hop == 0) gSkin = vec4(s.normal.xz, gPane > 0.0 ? -gPane : s.film, t); }
        got *= through; if (hop > 0) got = tame(got, 1.6 * HELD);
        sum += got;
        if (!met || k >= 0 || hop == HOPS - 1) break;
        through *= clear(t);
        vec3 n = s.normal;
        float up = smoothstep(0.1, 0.8, n.y), wet = u_street_ground.x * mix(0.45, 1.0, up);
        wet *= wetHere(id, p, n);
        s.colour *= mix(1.0, 0.5, wet * s.soak);
        n = normalize(mix(n, vec3(0, 1, 0), 0.86 * s.film * u_street_ground.x * up));
        if (dot(n, v) > -0.02) n = normalize(n - v * (dot(n, v) + 0.02));
        Skin q; q.n = n; bool metal = s.f0 > 0.12;
        q.a = mix(s.rough, mix(0.19, 0.095, s.film), wet); q.a = max(q.a * q.a, 0.006);
        q.f0 = max(s.f0, 0.03 * wet * s.f0 / 0.04); q.body = metal ? vec3(0.0) : s.colour;
        q.mirror = metal ? 1.0 : clamp(fresnel(q.f0, max(dot(n, -v), 0.02)) * 1.5 + 0.10, 0.1, 0.9);
        q.gloss = hop == 0 ? glossOf(id) : 1.0;
#ifndef STREET_MIRROR
        if (hop == 0 && isGround(id)) { gLive = liveWater(id, s.normal); q.gloss = 1.0 - gLive; }
#endif
        p += n * 0.002; gCoarse = true;
        // lamps: every one from what the eye meets, one of them after
        int first = hop == 0 ? gTurn : int(rnd() * float(LAMPS)), some = hop == 0 ? 2 : 1;
        for (int j = 0; j < some; ++j) { int i = (first + j * 4) % LAMPS;
            vec3 to = LAMP[i].at - p; float far = length(to), c1 = coneOf(i, p), c = 1.0 - rnd() * c1, e = sqrt(max(1.0 - c * c, 0.0)), r = rnd() * 2.0 * PI;
            vec3 w = frame(to / far) * vec3(e * cos(r), e * sin(r), c); float pb, pl = 1.0 / (2.0 * PI * c1);
            gShade = throwsAt(i, id, w); vec3 f = skinLight(q, v, w, pb); gShade = 1.0; if (max(f.x, max(f.y, f.z)) <= 0.0 && !(hop == 0 && gLive > 0.0)) continue;
            float t2, past = hop == 0 ? startsPast(id, p) : 0.0; if (seek(p + w * past, w, far - 0.45 - past, t2) && t2 < far - 0.5 - past) continue;
            if (hop == 0) gReach[i] = 4.0;
            vec3 add = through * f * LAMP[i].light * clear(far) / (pl + pb) * (hop == 0 ? 4.0 : float(LAMPS));
            if (hop == 0) add = lampOn(i, id, p, far, add); sum += tame(add, hop > 0 ? 1.4 * HELD : gFar > 30.0 ? 1.5 : 400.0);
        }
        vec3 w;
        if (rnd() < q.mirror) w = reflect(v, bend(n, v, q.a));
        else { float r1 = rnd(), r2 = rnd() * 2.0 * PI; w = frame(n) * vec3(sqrt(r1) * cos(r2), sqrt(r1) * sin(r2), sqrt(1.0 - r1)); }
        vec3 f = skinLight(q, v, w, from); if (from <= 0.0) break;
        through *= f / from; v = w; o = p;
        float keep = min(max(through.x, max(through.y, through.z)) * 4.0, 1.0); if (rnd() > keep) break; through /= keep;
    }
    return sum;
}
"""
_MIX = """
layout(rgba16f, binding = %d) %s uniform image2D %s;
"""
_PLAN = """
layout(rgba32f, binding = %d) readonly uniform image2D uProgress;
""" + STATE_GLSL + """
// The band to march now: its first row, which sample it is; false while the view is drawn small, and once every row has them all.
bool due(out int first, out int turn) {
    vec4 is = state(0); int count = int(is.y - is.z), rows = int(u_street_plan.y), bands = (int(u_street_size.y) + rows - 1) / rows;
    first = (count - bands * (count / bands)) * rows; turn = count / bands; return count >= 0 && turn < int(u_street_plan.z) * @LATE@;
}
const float WORTH = @WORTH@;
// What a new sample weighs in what is there, itself worth so many: no view starts from one raw sample (concrete_past).
float shareOf(int turn, float worth) { return 1.0 / max(min(worth + 1.0, WORTH), float(turn + 1)); }
""".replace("@WORTH@", f"{WORTH}.0").replace("@LATE@", f"{LATE[0]} / {LATE[1]}")
_OWN = """
// Every place has a count of its own: which sample it is at, and where that one's ray stands if it had to stop (``march``) and how
// often it has; the eighth time it ends as in a small picture. In bits: seven, three, and nineteen for the way, a quarter of a
// millimetre each; the exponent they reach into is always an ordinary number's.
int gStops = 0;
int ownOf(inout float left, int turn) {
    uint is = turn == 0 ? 0u : floatBitsToUint(left) - (64u << 23); gStops = int((is >> 19) & 7u); left = float(is & 0x7ffffu) / 4096.0;
    if (gStops == 7) gMost = -gMost; if (left > 0.0) gFrom = max(left - 0.0005, 0.001); return int(is >> 22);
}
float leftOf(int own, float t) { return uintBitsToFloat((64u << 23) + (uint(own) << 22) + (t > 0.0 ? (uint(gStops + 1) << 19) + uint(clamp(t, 0.001, 127.9) * 4096.0) : 0u)); }
"""


def volume_text(near: bool) -> str:
    """The distance to the coarse street in every cell of one volume, and behind it to all its grain but the road; made once,
    so with all the grass there can be (what is met is asked of the street itself, with the grass the Settings want)."""
    at, size, _cells = NEAR if near else FAR
    return (VERSION + "#define STREET_VOLUME\nlayout(local_size_x = 4, local_size_y = 4, local_size_z = 4) in;\nconst vec4 u_street_ground = vec4(1.0, 4.0, 1.0, 1.0);\n" + STREET_GLSL
            + "layout(r16f, binding = 1) writeonly uniform image3D uVolume;\nvoid main() {\n"
              "    ivec3 at = ivec3(gl_GlobalInvocationID), n = imageSize(uVolume); if (any(greaterThanEqual(at, n))) return;\n"
              "    n.z /= 2; gRoadless = at.z >= n.z; gCoarse = !gRoadless;\n"
              f"    imageStore(uVolume, at, vec4(mapWhole(vec3{at} + (vec3(at.xy, at.z % n.z) + 0.5) / vec3(n) * vec3{size})));\n}}\n")


#: The noise's tables: how many corners a side before it repeats (a power of two), and the samplers that read them.
NOISE_FLAT, NOISE_DEEP = 1024, 128
NOISE_SAMPLERS = ("uNoise", "uNoiseDeep")
NOISE_GLSL = f"#define NOISE_KEPT\nconst int NOISE_FLAT = {NOISE_FLAT}, NOISE_DEEP = {NOISE_DEEP};\n"


def noise_text(deep: bool) -> str:
    """One of the noise's tables, made once: at each corner its own number and those of the next to the right, below and
    both, so that a place reads its four at once. The numbers are ``vnoise``'s own (``h3``), so the water looks the same."""
    cells = NOISE_DEEP if deep else NOISE_FLAT
    at = "ivec3(((c + ivec3(x, y, 0)) & (N - 1)) - N / 2)" if deep else "ivec3(((c.xy + ivec2(x, y)) & (N - 1)) - N / 2, 7)"
    return (VERSION + ("layout(local_size_x = 4, local_size_y = 4, local_size_z = 4) in;\n" if deep else "layout(local_size_x = 8, local_size_y = 8) in;\n")
            + f"layout(rgba8, binding = 1) writeonly uniform image{'3D' if deep else '2D'} uVolume;\nconst int N = {cells};\n" + HASH_GLSL
            + f"float corner(ivec3 c, int x, int y) {{ return h3({at}).x; }}\n"
              "void main() { ivec3 c = ivec3(gl_GlobalInvocationID); "
              f"imageStore(uVolume, {'c' if deep else 'c.xy'}, vec4(corner(c, 0, 0), corner(c, 1, 0), corner(c, 0, 1), corner(c, 1, 1))); }}\n")


_SMALL = """
layout(rgba16f, binding = %d) uniform image3D uSmall;
"""
_LEFT = """
layout(r32f, binding = %d) uniform image2D uLeft;
"""
#: Which place of the picture an invocation is, which round its band is in, and the small picture's size and layers; false where there is none to march.
_PLACED = """
bool gSmall = false;
bool placed(out ivec2 at, out int turn, out vec2 low, out int layer) {
    int first = 0; turn = layer = 0; at = ivec2(gl_GlobalInvocationID.xy); gSmall = state(9).x > 0.5; if (!gSmall && !due(first, turn)) return false;
    ivec2 size = ivec2(u_street_size.xy); low = vec2(size); if (!gSmall) { at.y += first; return all(lessThan(at, size)); }
    low = state(5).xy; ivec2 grid = ivec2(low) / 8; int group = int(gl_WorkGroupID.y) * ((size.x + 7) / 8) + int(gl_WorkGroupID.x);      // a band's groups, laid out as the small picture
    at = ivec2(group % grid.x, group / grid.x) * 8 + ivec2(gl_LocalInvocationID.xy); layer = 4 * int(state(4).w + 0.5); return group < grid.x * grid.y;
}
"""
_PLACED_MIRROR = """
bool gSmall = false;
bool placed(out ivec2 at, out int turn, out vec2 low, out int layer) {      // as the street's, half as many a side
    int first = 0; turn = layer = 0; at = ivec2(gl_GlobalInvocationID.xy); gSmall = state(9).x > 0.5; if (!gSmall && !due(first, turn)) return false;
    ivec2 size = max(ivec2(u_street_size.xy) / 2, ivec2(8)); low = vec2(size); if (!gSmall) { at.y += first / 2; return all(lessThan(at, size)); }
    low = lowOf(state(5).xy); ivec2 grid = ivec2(low) / 8; int group = int(gl_WorkGroupID.y) * ((int(u_street_size.x) + 15) / 16) + int(gl_WorkGroupID.x);
    at = ivec2(group % grid.x, group / grid.x) * 8 + ivec2(gl_LocalInvocationID.xy); layer = 8 + int(state(4).w + 0.5); return group < grid.x * grid.y;
}
"""


def rays_text() -> str:
    """The eye's ray through every place of a band of the view, one more sample of each; or, while the view moves, through all of it
    small (``concrete_past``). What the copy shows of a small picture's place is that place's own light, and ends here."""
    return VERSION + LOCAL + BLOCK + VIEW_GLSL + _PLAN % 5 + SEEN_GLSL + "layout(binding = 9) uniform sampler3D uPast;\n" + PAST_GLSL + STREET_GLSL + _OWN + SHINES_GLSL + _PLACED + (
        HITS_GLSL % (1, "writeonly")) + _MIX % (2, "readonly", "uSkin") + _SMALL % 8 + _LEFT % 10 + """
// What the first sample met at a pixel, from the eye.
vec3 shown(ivec2 at, ivec2 size) { at = clamp(at, ivec2(0), size - 1); return viewRay((vec2(at) + 0.5 - 0.5 * vec2(size)) / float(size.x)) * imageLoad(uSkin, at).w; }
bool gKnown = false; vec4 gOld[4];
int known(ivec2 at, int layer) { gOld[0].a = valued(liveOf(gOld[0].a), 8.0); for (int i = 0; i < 4; ++i) imageStore(uSmall, ivec3(at, layer + i), gOld[i]); return DONE; }
int ended(out vec3 eye, out vec3 v, out float t, out int turn) {
    ivec2 at, size = ivec2(u_street_size.xy); vec2 low; int layer, nth; if (!placed(at, turn, low, layer)) return DONE;
    float left = 0.0; if (gSmall) { gMost = -SMALL_LOOKS; nth = 4096 + int(state(9).z); } else { left = imageLoad(uLeft, at).x; nth = turn = ownOf(left, turn); if (turn >= int(u_street_plan.z)) return DONE; }
    gSeed = mixed(uvec3(at, nth)).x;
    vec2 in_ = vec2(rnd(), rnd()); if (turn == 0) in_ = vec2(0.5);      // the first sample is the pixel's middle: what the water lies on
    else if (!gSmall) {      // a bright line as thin as a pixel climbs in steps while each pixel gathers inside its own edges only
        float soft = softAt(u_street_eye.xyz + viewRay((vec2(at) + 0.5 - 0.5 * vec2(size)) / float(size.x)) * imageLoad(uSkin, at).w); if (soft > 0.0) in_ = 0.5 + soft * (in_ + vec2(rnd(), rnd()) - 1.0);
    }
    vec2 px = gSmall ? ((vec2(at) + 0.5) / low - 0.5) * vec2(1.0, float(size.y) / float(size.x)) : (vec2(at) + in_ - 0.5 * vec2(size)) / float(size.x);
    v = viewRay(px); vec3 side = normalize(cross(vec3(0, 1, 0), v)), over = cross(v, side);
    vec3 own = h3(ivec3(at, 17)); float r = turn == 0 ? 0.0 : sqrt(fract(own.x + float(turn) * 0.7548777)) * 0.0035, q = fract(own.y + float(turn) * 0.5698403) * 2.0 * PI; vec3 off = side * r * cos(q) + over * r * sin(q);      // the lens, sharp at the kerb
    float deep = turn == 0 ? 1.0 : imageLoad(uSkin, at).w; off *= 1.0 + 2.3 * smoothstep(11.0, 22.0, deep) + 3.8 * smoothstep(26.0, 48.0, deep) + 8.5 * smoothstep(52.0, 92.0, deep); off *= deep > 20.0 && LENS == 1.0 ? pow(length(off) / max(0.0035 * (1.0 + 2.3 * smoothstep(11.0, 22.0, deep) + 3.8 * smoothstep(26.0, 48.0, deep) + 8.5 * smoothstep(52.0, 92.0, deep)), 1e-6), 0.6) : 1.0;
    if (LENS != 1.0) off = (side * cos(q) + over * sin(q)) * r * (1.0 + LENS * smoothstep(11.0, 40.0, deep));
    vec3 aim = v * (clamp(deep, 1.0, 6.0) / max(dot(v, viewRay(vec2(0.0))), 0.1)); eye = u_street_eye.xyz + off; v = normalize(aim - off);
    if (left <= 0.0 && turn > 0) {      // the eye's ray starts where the nearest thing round this pixel was
        float near = 1e9; vec3 of[9]; for (int i = 0; i < 9; ++i) { of[i] = shown(at + ivec2(i % 3 - 1, i / 3 - 1), size); near = min(near, length(of[i])); }
        gFrom = max(0.001, near * 0.985 - 0.03);
        vec3 n = normalize(cross(of[5] - of[3], of[7] - of[1])); float down = dot(n, v), t = dot(of[4] - off, n) / down, most = 0.0005 + 0.0006 * t; bool plane = near < 100.0 && abs(down) > 0.01 && abs(down) < 0.25 && t > 0.0;
        for (int i = 0; i < 9 && plane; ++i) plane = abs(dot(of[i] - of[4], n)) < most;      // seen flat, a march to it would be the longest of all: where all round it lies in one plane, the ray starts there
        vec2 away = viewPlace(off + v * t) * float(size.x) + 0.5 * vec2(size) - vec2(at) - 0.5;      // where the lens has it meet that plane, and what lies on the way there
        if (dot(away, away) > 1.0) for (int i = 0; i < 8 && plane; ++i) { vec2 to = vec2(at) + 0.5 + (i < 4 ? away * float(i + 1) * 0.25 : away + vec2(float(i & 1), float((i >> 1) & 1)) * 3.0 - 1.5); plane = abs(dot(shown(ivec2(floor(to)), size) - of[4], n)) < most; }
        if (plane) { gBack = gFrom; gOnPlane = abs(down); gFrom = max(t - max(max(most, 0.02) * clamp(6.0 * gOnPlane - 0.3, 0.0, 1.0) / gOnPlane, 0.03 + 0.005 * t), gBack); }      // above whatever may stand out of it, unless it is seen so flat that this would be far
    }
    int id;
    if (gSmall) {      // what the copy shows there needs no march to it and no light of its own. The sky has it at once, and the copy's has a lamp's edge in it.
        bool road; gFrom = runs(eye, v, 120.0, road); float there = gFrom;
        if (gFrom < 120.0 && (road || pastAlong(eye, v, gFrom, gFrom < 9.0 ? 0.3 : 1.5, there))) { gKnown = remembered(eye + v * there, gOld[0], gOld[1], gOld[2], gOld[3]); gOld[1].w = there; if (gKnown && road) return known(at, layer); if (gKnown && (gThere || gSure > 0.9)) gTry = there; }
    }
    bool met = march(eye, v, 120.0, t, id);
    if (gSmall) { if (met) { gKnown = remembered(eye + v * t, gOld[0], gOld[1], gOld[2], gOld[3]); gOld[1].w = t; } if (gKnown) return known(at, layer); }
    else { imageStore(uLeft, at, vec4(leftOf(gLeft > 0.0 ? turn : turn + 1, gLeft))); if (gLeft > 0.0) return DONE; }
    return met ? id : NOTHING;
}
""" + _ENDED


def rays_mirror_text() -> str:
    """The same from under the road, the eye mirrored in it: half size."""
    return VERSION + "#define STREET_MIRROR\n" + LOCAL + BLOCK + VIEW_GLSL + _PLAN % 2 + SEEN_GLSL + "layout(binding = 8) uniform sampler2D uPastMirror;\n" + PAST_MIRROR_GLSL + STREET_GLSL + _OWN + _PLACED_MIRROR + (
        HITS_GLSL % (1, "writeonly")) + _LEFT % 4 + """
int ended(out vec3 o, out vec3 v, out float t, out int turn) {
    ivec2 at; vec2 low; int layer, nth, id; if (!placed(at, turn, low, layer)) return DONE;
    if (gSmall) { gMost = -12; nth = 8192 + int(state(9).z); }      // half as many places a side, and water over them
    else { float left = imageLoad(uLeft, at).x; turn = ownOf(left, turn); if (turn >= int(u_street_plan.z)) return DONE; nth = turn + 4096; }
    gSeed = mixed(uvec3(at, nth)).x; vec2 in_ = vec2(rnd(), rnd()), size = max(floor(u_street_size.xy / 2.0), vec2(8.0)); if (gSmall) in_ = vec2(0.5);
    v = viewRay(((vec2(at) + in_) / low - 0.5) * vec2(1.0, size.y / size.x) * WIDER); v.y = -v.y;
    if (v.y > -0.02) {
        float t0 = v.y > 1e-3 ? (u_street_eye.y + 0.02) / v.y : 60.0; o = u_street_eye.xyz * vec3(1.0, -1.0, 1.0) + v * max(t0, 0.0); id = SKY;
        if (t0 < 60.0) { bool met = march(o, v, 120.0, t, id); vec3 light; if (!met) id = NOTHING; else if (gSmall && pastMirror(o + v * t, light) > 0.999) id = SHOWN; }      // the copy's own will stand here (``concrete_past.carry_mirror_text``)
    } else id = DARK;
    if (!gSmall) { imageStore(uLeft, at, vec4(leftOf(gLeft > 0.0 ? turn : turn + 1, gLeft))); if (gLeft > 0.0) return DONE; }
    return id;
}
""" + _ENDED


def stuff_text() -> str:
    """What is there, in all its grain, where the eye's rays of both have ended."""
    return VERSION + LOCAL + BLOCK + STREET_GLSL + HITS_GLSL % (1, "") + """
void main() {
    vec4 way = imageLoad(uHits, hit(1)); int id = int(way.w); if (id == DONE || id < UNKNOWN) return;
    vec4 from = imageLoad(uHits, hit(0)), last = imageLoad(uHits, hit(5)); Stuff s = stuffAt(from.xyz + way.xyz * from.w, id, from.w);
    imageStore(uHits, hit(1), vec4(way.xyz, float(id))); imageStore(uHits, hit(2), vec4(s.colour, s.rough)); imageStore(uHits, hit(3), vec4(s.normal, s.f0)); imageStore(uHits, hit(4), vec4(s.glow, s.film)); imageStore(uHits, hit(5), vec4(s.soak, gPane, last.zw));
}
"""


def street_text() -> str:
    """The light at every place of the band (or of the small picture), mixed into what is there."""
    return VERSION + LOCAL + BLOCK + VIEW_GLSL + _PLAN % 5 + SEEN_GLSL + "layout(binding = 9) uniform sampler3D uPast;\n" + PAST_GLSL + STREET_GLSL + HITS_GLSL % (10, "readonly") + TRACE_GLSL + SHINES_GLSL + _PLACED + "".join(
        _MIX % pair for pair in ((1, "", "uStreet"), (2, "", "uSkin"), (3, "", "uReachA"), (4, "", "uReachB"))) + _SMALL % 8 + """
void main() {
    vec4 way = imageLoad(uHits, hit(1)), from; int id = int(way.w), turn, layer; if (id == DONE) return;
    ivec2 at; vec2 low; placed(at, turn, low, layer); turn = sampled(); from = imageLoad(uHits, hit(0)); vec3 eye = from.xyz, v = way.xyz;
    gTurn = ((gSmall ? 4096 + int(state(9).z) : turn) + int(mixed(uvec3(at, 5)).x & 3u)) & 3;
    vec3 c = trace(eye, v, from.w, id); if (any(isnan(c)) || any(isinf(c))) c = vec3(0.0);
    vec4 light = vec4(c, gLive), a = vec4(gReach[0], gReach[1], gReach[2], gReach[3]), b = vec4(gReach[4], gReach[5], gReach[6], gReach[7]), was, wasSkin, wasA, wasB;
    vec3 there = eye + v * (gSkin.w < 100.0 ? gSkin.w : 1000.0);
    if (gSmall) {
        float many = 1.0; gEye = state(6); gAim = state(7); vec2 uv, old = state(8).xy; float far;      // with what the small pictures before this one gathered here; not the sky: it needs no gathering
        if (gSkin.w < 100.0 && gEye.w > 0.0 && placeOf(there, gAim.z, 1.0, uv, far)) {
            ivec2 to = min(ivec2(uv * old), ivec2(old) - 1); int from = 4 * int(gAim.w + 0.5);
            if (sameAs(imageLoad(uSmall, ivec3(to, from + 1)), rayOf(to, old, gAim.z), there, far) > 0.3) {
                was = imageLoad(uSmall, ivec3(to, from)); many = min(worthOf(was.a) + 1.0, FULL); was.a = liveOf(was.a); if (!aired(there, was.rgb)) many = 1.0;
                light = mix(was, light, 1.0 / many); a = mix(imageLoad(uSmall, ivec3(to, from + 2)), a, 1.0 / many); b = mix(imageLoad(uSmall, ivec3(to, from + 3)), b, 1.0 / many);
            }
        }
        light.a = valued(light.a, many); imageStore(uSmall, ivec3(at, layer), light); imageStore(uSmall, ivec3(at, layer + 1), gSkin); imageStore(uSmall, ivec3(at, layer + 2), a); imageStore(uSmall, ivec3(at, layer + 3), b); return;
    }
    was = imageLoad(uStreet, at); wasA = imageLoad(uReachA, at); wasB = imageLoad(uReachB, at); float share = shareOf(turn, worthOf(was.a)), lights = share;
    if (turn == 0) {      // what the copy shows of this very place; else what was carried here from the small picture, if it is of this place at all: soon left behind
        float carried = imageLoad(uSkin, at).w; vec4 light_, a_, b_; imageStore(uSkin, at, gSkin);
        if (remembered(there, light_, wasSkin, a_, b_)) { was = light_; wasA = a_; wasB = b_; share = lights = shareOf(0, worthOf(was.a)); } else if (abs(carried - gSkin.w) < 0.03 * gSkin.w) { was.a = liveOf(was.a); share = 1.0 / WORTH; lights = 0.6; } else { was.a = 0.0; share = lights = 1.0; }
    }
    float worth = worthOf(was.a); if (turn == 0) worth = min(worth, 2.0 * WORTH - 1.0); was.a = liveOf(was.a);
    light = mix(was, light, lights); light.a = valued(light.a, worth + 1.0); a = mix(wasA, a, share); b = mix(wasB, b, share);
    imageStore(uStreet, at, light); imageStore(uReachA, at, a); imageStore(uReachB, at, b);
}
"""


def mirror_text() -> str:
    """What flat water would show, a little wider than the view; alpha how far away it is."""
    return VERSION + "#define STREET_MIRROR\n" + LOCAL + BLOCK + VIEW_GLSL + _PLAN % 2 + SEEN_GLSL + "layout(binding = 8) uniform sampler2D uPastMirror;\n" + PAST_MIRROR_GLSL + STREET_GLSL + HITS_GLSL % (4, "readonly") + TRACE_GLSL + _PLACED_MIRROR + (
        _MIX % (1, "", "uMirror")) + _SMALL % 3 + """
void main() {
    vec4 way = imageLoad(uHits, hit(1)), from; int id = int(way.w), turn, layer; if (id == DONE) return;
    ivec2 at; vec2 low; placed(at, turn, low, layer); turn = sampled(); from = imageLoad(uHits, hit(0)); vec3 v = way.xyz, eye = u_street_eye.xyz * vec3(1.0, -1.0, 1.0), c = vec3(0.0); float away = 120.0;
    gTurn = ((gSmall ? 8192 + int(state(9).z) : turn + 4096) + int(mixed(uvec3(at, 6)).x & 3u)) & 3; gNoLamps = true;
    if (id == SKY) c = sky(v); else if (id == SHOWN) { pastMirror(from.xyz + v * from.w, c); away = from.w; } else if (id != DARK) { c = trace(from.xyz, v, from.w, id); away = gSkin.w; }
    if (any(isnan(c)) || any(isinf(c))) c = vec3(0.0);
    // Held down: a lamp's own hood would lie on the road as one smooth blob.
    vec4 light = vec4(tame(c, 1.1), away);
    if (gSmall) {      // with what the one before it showed there, or the copy if its eye stood nearer: where the road shows itself, that is another thing to each eye
        gEye = state(6); gAim = state(7); bool copy = state(1).w > 0.0 && distance(state(1).xyz, u_street_eye.xyz) <= distance(gEye.xyz, u_street_eye.xyz); if (copy) { gEye = state(1); gAim = state(2); }
        vec2 uv; float far, run = fromOf(v, u_street_eye.y) + min(away, 100.0); bool road = eye.y + v.y * run < 0.3;      // the far road shows what stands behind it, about so far off: that is what stays in its place
        vec3 p = (eye + v * (road ? max(run, 26.0) : run)) * vec3(1.0, -1.0, 1.0);
        if (gEye.w > 0.0 && placeOf(p, gAim.z, WIDER, uv, far)) {
            vec4 was = copy ? textureLod(uPastMirror, uv, 0.0) : imageLoad(uSmall, ivec3(ivec2(uv * lowOf(state(8).xy)), 8 + int(gAim.w + 0.5))); vec3 to = normalize(p - gEye.xyz);
            if (road ? abs(was.a - away) < 0.3 * run : abs(fromOf(-to, gEye.y) + min(was.a, 100.0) - far) < 0.15 * far) light.rgb = mix(was.rgb, light.rgb, 0.12);
        }
        imageStore(uSmall, ivec3(at, layer), light); return;
    }
    imageStore(uMirror, at, mix(imageLoad(uMirror, at), light, shareOf(turn, 3.0)));
}
"""


__all__ = ["FAR", "HASH_GLSL", "HITS", "HITS_LAYERS", "HUNG_GLSL", "LAMPS", "LAMPS_GLSL", "LIGHT_GLSL", "LIVE_GLSL", "MARCH_GLSL", "MIRROR_WIDER", "NEAR", "NOISE_DEEP", "NOISE_FLAT", "NOISE_GLSL", "NOISE_SAMPLERS", "NUMBERS_GLSL", "STREET_GLSL", "VIEW_GLSL", "VIEW_MEMBERS", "mirror_text", "noise_text", "rays_mirror_text", "rays_text", "street_text", "stuff_text", "volume_text"]
