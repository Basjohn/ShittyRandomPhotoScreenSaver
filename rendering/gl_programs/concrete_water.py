"""The water of Concrete Rain, drawn every frame over the kept street (``concrete_street``; step 3b of
``Docs/Tasks/Design/Concrete_Rain.md``): the mirror part of the wet ground, which the kept light leaves out. Each lamp is weighed by
itself over the water's slope, everything else read from the picture under the road where that slope looks. At rest it is
the marched street's own mirror."""
from __future__ import annotations

from core.settings.concrete_rain_streets import HEARD_SAMPLES, HEARD_STEP, STRIKE_LIFE, WAVE_LINES
from rendering.gl_programs.concrete_street import LAMPS, LIVE_GLSL, MIRROR_WIDER, NOISE_GLSL, NOISE_SAMPLERS, SHORE_GLSL, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_window import WINDOW_GLSL
from rendering.gl_programs.steady_clock import STEADY_CLOCK_GLSL

#: The music's heavy drops: world x and z, how strong (0 none), seconds old.
STRIKES = 32
SAMPLERS = ("uStreet", "uSkin", "uReachA", "uReachB", "uMirror", "uProgress", *NOISE_SAMPLERS)
#: Water: how wet the lit air is (never less than at rest, so rain that stops takes no light with it), how hard it rains, how
#: stirred it is at rest, how much light the haze holds.
#: Pour: how much the pipe gives, how much steam the grate, how much brighter the falling rain glitters, how much the haze dims.
#: Clock: real seconds and the falling streaks' own, each a steady clock's two numbers (``steady_clock``). Lamp light: each lamp's, and beside the first three how large the
#: Settings make a kick's and a snare's water and whether anything plays (0..1, ``PLAYS``); flare: its spark of the moment.
#: Heard: the last seconds of the music, newest first (``heardAt``). Waves: which line the wave that sets out now runs in
#: (``heardWave``), the age of the newest sample heard, and the
#: weather's clock (slow while nothing plays).
#: Windows: what is added to the light of the street's own lit window, and what the beat adds to every other one, as a share of it; how
#: much less than its own the first gives (``WINDOW_MOVED``). All 0 at rest and at a Window Brightness of 100%.
#: Leaves: of the most there can be, how many lie or float, and how many are in the air; who stands in the lit window
#: (``concrete_window``) and how far that one leans now, in radians.
WATER_MEMBERS = f"vec4 u_water; vec4 u_pour; vec4 u_lamp_light[{LAMPS}]; vec4 u_strikes[{STRIKES}]; vec4 u_leaves; vec4 u_clock; vec4 u_flare[2]; vec4 u_heard[{HEARD_SAMPLES}]; vec4 u_waves; vec4 u_windows;"
#: What reads a clock or one of these says it by name, after the block that holds ``WATER_MEMBERS``.
CLOCKS_GLSL = STEADY_CLOCK_GLSL + "#define SECONDS u_clock.xy\n#define FALLING u_clock.zw\n#define WEATHER u_waves.zw\n#define PAST_AGE u_waves.y\n#define HARD u_water.x\n"
#: Whether anything plays: 0 at rest, 1 in music.
PLAYS_GLSL = "#define PLAYS u_lamp_light[2].w\n"
#: A strike is where it lands, its size (a snare's below 0) and its age. Its size as the hit made it, before the Settings
#: made it larger or smaller, says how long its rings are seen and whether it stands up as a kick's crown.
STRIKE_GLSL = f"""const vec3 STRIKE_LIFE = vec3{STRIKE_LIFE};
float strikeOwn(vec4 one) {{ return abs(one.z) / max(one.z < 0.0 ? u_lamp_light[1].w : u_lamp_light[0].w, 0.001); }}
float strikeLife(vec4 one) {{ return STRIKE_LIFE.x + STRIKE_LIFE.y * min(strikeOwn(one), STRIKE_LIFE.z); }}
"""
PLACES_GLSL = """
// The pipe's water: where it leaves the lip and which way, where it lands, over the kerb, along the gutter, into the grate.
const vec3 LIP = vec3(-0.470, 0.45, 2.859), LIP_WAY = vec3(0.724, -0.545, -0.421), GRATE = vec3(1.359, -0.04, 2.756);
const vec2 RUN[4] = vec2[4](vec2(-0.29, 2.75), vec2(0.930, 2.690), vec2(1.080, 2.710), vec2(1.193, 2.734));
float pourSpeed(float much) { return 0.75 + 0.75 * sqrt(max(much, 0.0)); }
float pourFalls(float speed) { float down = 0.545 * speed; return (sqrt(down * down + 19.62 * (LIP.y - 0.035 - KERB_H)) - down) / 9.81; }      // seconds from the lip to the stone
vec2 pourFoot(float much) { float speed = pourSpeed(much); return LIP.xz + LIP_WAY.xz * speed * pourFalls(speed); }
// The pour's water over the slabs is one body: it leaves the foot, spreads to round fronts and comes to the kerb's lip, where
// ``concrete_liquid`` takes it over the edge at the same places. x: how far inside its edge (metres, outside below 0),
// y: how far down it, z: how far to its side (1 the edge), w: how far on its way (0 the foot, 1 the lip).
const vec2 STREAM_FROM = vec2(-0.25, 2.74), STREAM_TO = vec2(0.967, 2.90);
vec4 stream(vec2 p) {
    vec2 way = STREAM_TO - STREAM_FROM; float len = length(way); way /= len; vec2 q = p - STREAM_FROM; float down = dot(q, way), side = dot(q, vec2(-way.y, way.x)), t = clamp(down / len, 0.0, 1.0);
    float wide = mix(0.12, 0.40, sqrt(t) * (0.35 + 0.65 * t)), x = -1.0; float strong_ = smoothstep(0.05, 0.85, u_pour.x); const vec3 TONGUES[5] = vec3[5](vec3(-0.98, 0.034, 1.75), vec3(-0.50, 0.040, 0.78), vec3(-0.06, 0.096, 2.6), vec3(0.42, 0.026, 0.70), vec3(0.86, 0.052, 1.95));      // how far to the side it ends, how wide, how far it gets
    for (int i = 0; i < 5; ++i) { vec3 it = TONGUES[i]; float k = float(i), c = it.x * wide * smoothstep(0.08, 0.80, t) + 0.17 * t * (vnoise(vec2(down * 3.6, 9.0 * k + 4.0)) - 0.5), far_ = it.z * mix(0.42, 1.0, strong_), w = mix(0.112, it.y * (1.0 + 0.30 * smoothstep(0.86, 1.0, t)), smoothstep(0.06, 0.58, t)) * mix(0.42, 1.0, strong_) * (i == 2 ? mix(0.55, 1.45, vnoise(vec2(down * 7.5, 5.0 * k + 2.0))) : mix(0.25, 1.65, vnoise(vec2(down * 9.5, 5.0 * k + 2.0)))) * smoothstep(far_ + 0.04, far_ - 0.16, t); x = -smin(-x, abs(side - c) - w, 0.036); }
    float torn = 0.034 * (fbm(p * 13.0 + 3.0) - 0.5) + 0.012 * (vnoise(p * 61.0) - 0.5);      // stone is rough: no water's edge on it is a drawn line
    return vec4(x + torn - 0.12 * smoothstep(-0.05, -0.16, down), down, side / wide, t);
}
float brings(vec2 p) { return smoothstep(-0.020, 0.050, stream(p).x); }      // how much of it is here (0..1)
vec2 lipAt(float z) { return vec2(0.457 + 0.176 * z, z); }
"""
#: A dry, near place shaded as one of a pair says beside its light what colour the lamps' breath has there, and the pass that
#: gives each pixel its own light back lays that on in it: in white, what is gold got grey and red seams. The number after the
#: rain's light holds it: red and green in 174ths of the three together, as a half float's own bits.
TINT_GLSL = """
float keptTint(vec3 c) { vec2 part = clamp(c.rg / max(c.r + c.g + c.b, 1e-6), 0.0, 1.0); uvec2 n = uvec2(part * 174.0 + 0.5); return unpackHalf2x16(1024u + n.x * 175u + n.y).x; }
vec3 tintOf(float kept_) { uint n = packHalf2x16(vec2(kept_, 0.0)) - 1024u; vec2 part = vec2(n / 175u, n % 175u) / 58.0; return vec3(part, max(3.0 - part.x - part.y, 0.0)); }
"""
BREATH_GLSL = """
// The kept light holds every lamp at its full strength; this is what it becomes at the lamps' levels, each weighed by how
// much of the light here is its own. Light that came round a corner follows the lamps nearby.
vec3 breath(vec3 p, vec3 n, vec4 ra, vec4 rb) {
    vec3 full = vec3(1e-6), now = vec3(1e-6); float away = distance(p, u_street_eye.xyz), far_ = smoothstep(26.0, 34.0, away), even = STANDING > 0.0 ? smoothstep(9.0, 14.0, away) : far_; if (STANDING > 0.0) far_ = max(far_, smoothstep(24.0, 26.5, p.z) * smoothstep(4.4, 6.3, p.y));      // far off it is the night's own glow: a lamp there lights the air close by, never a whole roof, the horizon or the top of the alley's end wall; and no shadow's edge there comes and goes with one lamp (even)
    for (int i = 0; i < LAMPS; ++i) { vec3 to = LAMP[i].at - p; float d2 = dot(to, to); vec3 one = LAMP[i].light * (LAMP[i].size * LAMP[i].size / d2) * (mix(i < 4 ? ra[i] : rb[i - 4], 0.5, even) * max(dot(n, to) / sqrt(d2), 0.1) + 0.03); full += one; now += one * LEVEL(i); }
    return mix(now / full, vec3(1.0), 0.85 * far_);
}
"""
RINGS_GLSL = PLACES_GLSL + SHORE_GLSL + f"const int HEARD = {HEARD_SAMPLES}; const float HEARD_STEP = {HEARD_STEP!r}, WAVE_LINES = {WAVE_LINES!r};\n" + """
// The road is not flat: long low swells and dips under the water, which bend and break a column however far off it lies.
vec3 uneven(vec2 p, float px) {
    vec3 s = vec3(0.0); float len = 1.7, a = 0.015;
    for (int i = 0; i < 5; ++i) { vec2 q = p / len + float(i) * 17.3; float h = 0.12, o = vnoise(q); vec2 g = vec2(vnoise(q + vec2(h, 0.0)) - o, vnoise(q + vec2(0.0, h)) - o) / h; float seen = 1.0 - smoothstep(0.35, 0.9, px / len);
        s += vec3(g * a * seen, 0.10 * a * a * (1.0 - seen * seen)); len *= 0.52; a *= 1.12; }
    return s;
}
// Each gives the water's slope and, third, how much slope it holds that is finer than a pixel: that part roughens the mirror.
// A drop's rings: waves let go at one point, the short ones ahead; at q, `age` seconds after.
vec3 ring(vec2 q, float age, float size, float px) {
    { float most_ = (0.20 + 0.55 * size) * age + 0.021; if (dot(q, q) * 0.8463 > most_ * most_) return vec3(0.0); }      // past its front whichever way it is bent (0.92 of the way there, squared)
    float turn_ = atan(q.y, q.x), r = length(q) * (1.0 + 0.05 * sin(turn_ * 3.0 + size * 90.0) + 0.03 * sin(turn_ * 5.0 - size * 40.0)), speed = 0.20 + 0.55 * size, front = speed * age;
    float behind = front - r; if (behind < -0.02 || behind > 0.05 + front) return vec3(0.0);
    float len = 0.013 + 0.030 * size + 0.040 * r, k = 2.0 * PI / len;
    float seen = 1.0 - smoothstep(0.08, 0.24, px / len);
    float shape = smoothstep(-0.006, 0.006, behind) * exp(-behind / min(0.42 * front + 0.012, 1.5 * len));
    float high = size * 5.2 * exp(-age * 1.7) * smoothstep(0.0, 0.03, age) / sqrt(1.0 + r * 22.0);
    high = min(high, 0.42) * shape; return vec3(q / max(r, 1e-4) * cos(k * behind) * high * seen, 0.0);
}
vec3 crownRings(vec2 q, float age, float strong, float px) {      // round a crown: many fine ones, soon wide, each lap a little weaker
    float turn_ = atan(q.y, q.x), r = length(q) * (1.0 + 0.030 * sin(turn_ * 3.0 + strong * 90.0) + 0.018 * sin(turn_ * 7.0 - strong * 40.0)), front = (0.26 * (1.0 - exp(-age / 0.07)) + 0.42 * age) * mix(0.75, 1.15, min(strong, 1.0)), behind = front - r; if (behind < -0.02) return vec3(0.0);
    float own = fract(strong * 91.7 + 0.37), len = (0.026 + 0.055 * r) * mix(0.8, 1.5, own), k = 2.0 * PI / len, seen = 1.0 - smoothstep(0.10, 0.34, px / len), torn = vnoise(vec2(turn_ * 1.6 + 9.0 + 20.0 * own, r * 9.0 + strong * 50.0)), patch_ = STANDING > 0.0 ? 0.15 + 1.25 * smoothstep(0.25, 0.70, torn) : 0.06 + 1.10 * smoothstep(0.36, 0.86, torn);
    float high = 0.46 * sqrt(min(strong, 1.2)) * smoothstep(-0.010, 0.9 * len, behind) * exp(-behind / (mix(1.2, 2.6, own) * len)) * exp(-1.15 * age) * smoothstep(0.02, 0.07, r) / (1.0 + 2.4 * r) * patch_;
    float wave = cos(k * behind); return vec3(q / max(r, 1e-4) * (wave * abs(wave) * 0.45 + wave * 0.55) * high * seen, 0.02 * high * high * (1.0 - seen * seen));
}
vec3 rainSlope(vec2 p, float px) {
    vec3 s = vec3(0.0);
    for (int layer = 0; layer < 3; ++layer) {
        if (px > (layer == 0 ? 0.0100 : layer == 1 ? 0.0075 : 0.0060)) continue;      // so far off ``ring`` sees none of this layer's: 0.24 of its longest wave
        float cell = layer == 0 ? 0.36 : layer == 1 ? 0.21 : 0.13, period = layer == 0 ? 1.15 : layer == 1 ? 0.80 : 0.55; vec2 g = p / cell + float(layer) * 0.37; ivec2 c = ivec2(floor(g));
        for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) {
            ivec2 at = c + ivec2(x, y); vec3 h = h3(ivec3(at, 90 + layer)); float turn = clockTurns(WEATHER, 1.0 / period, h.z), n = floor(turn), age = (turn - n) * period;
            vec3 d = h3(ivec3(at, int(n) * 3 + 200 + layer)); float in_ = smoothstep(0.0, 0.25 * u_water.y + 1e-4, u_water.y - d.z); if (in_ <= 0.0) continue;
            s += in_ * ring((g - vec2(at) - 0.1 - 0.8 * d.xy) * cell, age, (layer == 0 ? 0.30 : layer == 1 ? 0.20 : 0.13) * (0.35 + 0.65 * fract(d.z * 61.0)), px);
        }
    }
    s.z += 0.0004 * u_water.y * smoothstep(0.004, 0.02, px); return s;      // the ones too fine to draw, all alike
}
// Every drop that lands and is too small to have a shape: a spark on the wet ground, gone in the same blink.
float sparks(vec2 at, float t, float rain, float small) {
    float sum = 0.0, scale = u_street_size.x / 2560.0;
    for (int i = 0; i < 2; ++i) {
        float cell = (i == 0 ? 9.0 : 17.0) * scale; vec2 g = at / cell; ivec2 c = ivec2(floor(g)); vec3 own = h3(ivec3(c, 700 + i)); float turn = clockTurns(SECONDS, i == 0 ? 11.0 : 8.0, own.z * 7.0), n = floor(turn); vec3 h = h3(ivec3(c, int(n) + 900 + 5000 * i));
        if (h.z > (i == 0 ? 0.085 : 0.14) * rain) continue;
        vec2 d = (fract(g) - 0.15 - 0.7 * h.xy) * cell; float wide = (i == 0 ? 0.75 : 1.15) * max(scale, 0.6) * mix(0.7, 1.3, own.x) * clamp(5.0 / t, 0.55, 1.5) * small; d.y *= 1.4; sum += exp(-dot(d, d) / (wide * wide)) * mix(0.25, 1.0, own.y * own.y) * (1.0 - fract(turn));
    }
    return sum;
}
// Where the pipe's water goes: down on the slabs, over the kerb, along the gutter into the grate. Waves that run with it.
vec3 runSlope(vec2 p, float px) {
    if (u_pour.x <= 0.0 || dot(p - RUN[0], p - RUN[0]) > 16.0) return vec3(0.0);
    vec3 s = vec3(0.0); float gone = 0.0;
    gone = length(RUN[1] - RUN[0]); for (int i = 1; i < 3; ++i) {      // over the slabs it is ``streamSlope``'s
        vec2 a = RUN[i], b = RUN[i + 1] - a; float far = length(b), t = clamp(dot(p - a, b) / (far * far), 0.0, 1.0); b /= far; vec2 off = p - a - b * t * far, side = vec2(-b.y, b.x);
        float wide = (i == 0 ? 0.13 : 0.10) * (0.6 + 0.7 * min(u_pour.x, 1.3)); if (dot(off, off) > 28.0 * wide * wide) { gone += far; continue; }      // under a millionth of a millionth of it
        float in_ = exp(-dot(off, off) / (wide * wide)) * smoothstep(0.02, 0.2, u_pour.x), along = gone + t * far, cross_ = dot(off, side);
        for (int k = 0; k < 3; ++k) {
            float len = k == 0 ? 0.085 : k == 1 ? 0.047 : 0.026, w = 2.0 * PI / len, seen = 1.0 - smoothstep(0.15, 0.4, px / len), lean = (float(k) - 1.0) * 0.55; vec2 d = normalize(b + side * lean);
            float high = in_ * (k == 0 ? 0.10 : 0.085) * (0.4 + 0.6 * vnoise(vec2(along * 9.0 - clockRuns(SECONDS, 4.0), cross_ * 14.0 + float(k) * 5.0)));
            s += vec3(d * high * seen * cos(w * (along + lean * cross_) - clockSwings(SECONDS, w * (0.34 + 0.1 * float(k))) + 4.0 * vnoise(p * 11.0 + float(k))), 0.25 * high * high * (1.0 - seen * seen));
        }
        gone += far;
    }
    { vec2 q = p - RUN[0]; float r = length(q), len = 0.030 + 0.05 * r, seen = 1.0 - smoothstep(0.12, 0.36, px / len); s += vec3(q / max(r, 1e-3) * cos(2.0 * PI * (r / len - clockRuns(SECONDS, 3.1)) + 2.2 * vnoise(p * 9.0)) * 0.20 * smoothstep(0.02, 0.4, u_pour.x) * smoothstep(0.08, 0.16, r) * exp(-r / 0.20) * seen * (0.5 + vnoise(p * 6.0 + 3.0)), 0.0); }      // the pour's own rings
    return s;
}
// How high its water stands here (metres): round at its edge as water is, strands drawn out down the slope, rolls that chase
// each other to the lip with their steep side ahead, a dip over every joint. `crest`: what of that is waves.
float streamHeight(vec2 p, float px, out float crest) {
    vec4 s = stream(p); crest = 0.0; if (s.x <= 0.0) return 0.0; float in_ = min(s.x / mix(0.024, 0.080, vnoise(p * 7.0 + 40.0)), 1.0), edge = sqrt(max(1.0 - (1.0 - in_) * (1.0 - in_), 0.0)), quick = 0.46;
    vec2 q = vec2(s.z * mix(0.12, 0.40, s.w), s.y); float strands = vnoise(vec2(s.z * 4.5 + 1.6 * vnoise(vec2(q.y * 6.0, clockRuns(WEATHER, 0.6))), q.y * 6.5 - clockRuns(WEATHER, 1.9)));
    float rolls = 0.0; for (int i = 0; i < 2; ++i) { float len = i == 0 ? 0.150 : 0.083, x = q.y / len - clockRuns(WEATHER, quick * (i == 0 ? 1.0 : 0.84) / len) + (i == 0 ? 0.75 : -0.35) * s.z * s.z + 1.3 * vnoise(vec2(s.z * 2.6 + 5.0 * float(i), q.y * 3.0 - clockRuns(WEATHER, 0.8))), f = fract(x), n = clockRound(floor(x)); rolls += (i == 0 ? 1.0 : 0.55) * f * f * smoothstep(1.0, 0.80, f) * smoothstep(0.25, 0.70, vnoise(vec2(s.z * 2.4 + 3.7 * n, 0.5 * n + 9.0 * float(i)))); }
    vec2 r = mat2(0.80, 0.60, -0.60, 0.80) * q, goes = mat2(0.80, 0.60, -0.60, 0.80) * vec2(0.0, -quick); r += 0.020 * vec2(vnoise(r * 14.0 + clockRuns(WEATHER, goes * 14.0 + vec2(0.0, 0.8))), vnoise(r * 14.0 + vec2(5.0, 0.0) + clockRuns(WEATHER, goes * 14.0 - vec2(0.0, 0.7)))); float small = vnoise3(vec3(r * vec2(25.0, 21.0) + clockRuns(WEATHER, goes * vec2(25.0, 21.0)), clockRuns(WEATHER, 1.9))), finer = vnoise3(vec3(mat2(0.28, -0.96, 0.96, 0.28) * r * vec2(56.0, 47.0) + 7.0 + clockRuns(WEATHER, mat2(0.28, -0.96, 0.96, 0.28) * goes * vec2(56.0, 47.0)), clockRuns(WEATHER, 3.2))); small = small * small * small + 0.42 * finer * finer * finer * (1.0 - smoothstep(0.25, 0.8, px * 52.0)); small *= 0.35 + 1.3 * smoothstep(0.30, 0.65, vnoise(vec2(s.z * 2.2 + 11.0, q.y * 3.4 - clockRuns(WEATHER, 1.1)))) + 0.8 * exp(-5.0 * max(s.y, 0.0));      // still water between a few steep crests: those are what a lamp shows in
    crest = 0.0010 * strands + 0.0017 * rolls + 0.0078 * small * mix(1.0, 0.8, s.w); vec2 at = settAt(p), je = (0.5 - abs(at - floor(at) - 0.5)) * SETT; float seam = min(min(je.x, je.y), abs(pavement(p).x + KERB_W)); crest *= edge;
    return mix(0.0070, 0.0050, s.w) * edge * mix(0.22, 1.0, smoothstep(0.0, 0.085, s.x)) + crest - 0.0034 * exp(-seam * seam / 0.00030) * edge;
}
vec3 streamSlope(vec2 p, float px, out float deep) {      // the body that runs from the pour to the lip: its slope, how much of a crest this is, and how deep it lies (0..1)
    deep = 0.0; if (u_pour.x <= 0.0 || dot(p - RUN[1], p - RUN[1]) > 4.0) return vec3(0.0); float at_ = pavement(p).x, much = smoothstep(0.02, 0.35, u_pour.x) * smoothstep(0.012, -0.004, at_), c0, c1, c2; if (much <= 0.0) return vec3(0.0);
    deep = much * brings(p); if (deep < 0.01) return vec3(0.0); float e = max(0.0016, 0.6 * px), o = streamHeight(p, px, c0); vec2 g = vec2(streamHeight(p + vec2(e, 0.0), px, c1) - o, streamHeight(p + vec2(0.0, e), px, c2) - o) / e; float steep = length(g); g *= min(1.0, 0.45 / max(steep, 1e-4)) * mix(0.25, 1.0, smoothstep(-0.004, 0.034, stream(p).x));
    return vec3(g * much + normalize(STREAM_TO - STREAM_FROM) * 0.34 * smoothstep(-0.085, -0.004, at_) * smoothstep(-0.085, -0.004, at_) * deep, clamp((c0 - 0.0010) / 0.0034, 0.0, 1.0));
}
// Rain keeps the water on the slabs in short steep crests with still water between: each breaks a lamp's light in two.
float patterHeight(vec2 p) { vec2 r = mat2(0.80, 0.60, -0.60, 0.80) * p; r += 0.018 * vec2(vnoise(r * 13.0 + vec2(0.0, clockRuns(WEATHER, 0.7))), vnoise(r * 13.0 + vec2(5.0, clockRuns(WEATHER, -0.6)))); float a = vnoise3(vec3(r * vec2(21.0, 26.0), clockRuns(WEATHER, 1.5))), b = vnoise3(vec3(mat2(0.28, -0.96, 0.96, 0.28) * r * 54.0 + 7.0, clockRuns(WEATHER, 2.9))); return 0.0072 * (a * a * a + 0.42 * b * b * b); }
vec2 patter(vec2 p, float px) { float e = max(0.0018, 0.6 * px), o = patterHeight(p); return vec2(patterHeight(p + vec2(e, 0.0)) - o, patterHeight(p + vec2(0.0, e)) - o) / e * smoothstep(0.020, 0.006, px); }
// What hangs over the street in any water that looks up: each lamp's glow in the wet air, and the paler sky between the roofs.
vec3 halos(vec3 p, vec3 w) {
    vec3 sum = vec3(0.150, 0.190, 0.220) * pow(clamp(dot(w, vec3(0.42, 0.66, 0.62)), 0.0, 1.0), 9.0);
    for (int i = 0; i < 7; ++i) { if (i == 5) continue; vec3 to = LAMP[i].at - p; float d = length(to), c = max(dot(to / d, w), 0.0); c *= c; c *= c; c *= c; sum += LIT(i) * PI * pow(LAMP[i].size / d, 2.0) * (0.006 * c + 0.8 * pow(c, 7.0)); }
    return sum;
}
vec3 strikeSlope(vec2 p, float px, out float own) {      // own: how much of this water is a hit's
    vec3 s = vec3(0.0); own = 0.0;
    for (int i = 0; i < STRIKES; ++i) { vec4 one = u_strikes[i]; if (one.z == 0.0 || dot(p - one.xy, p - one.xy) > 1.4) continue; float life = strikeLife(one), left = smoothstep(life, 0.45 * life, one.w); one.z = abs(one.z); if (left <= 0.0) continue; vec2 q = p - one.xy; float r2 = dot(q, q); float force = STANDING > 0.0 ? one.z : min(one.z, 0.52 + 0.08 * one.z); s += crownRings(q, one.w, force, px) * vec3(left, left, left * left); float far = 0.22 + 0.42 * one.w; own = max(own, left * min(2.0 * force, 1.0) * smoothstep(1.25 * far, 0.55 * far, sqrt(r2))); }
    return s;
}
// What is finer than a pixel still glints: each small patch of water, about a pixel's own, leans by as much as those waves
// would have it, now this way, now that. Patches keep their place on the road, so nothing swims.
vec2 glint(vec2 p, float px, float slope2) {
    float level = log2(max(px, 1e-4) * 1.5), o = floor(level), part = level - o; vec2 s = vec2(0.0), side = vec2(cos(u_street_aim.x), -sin(u_street_aim.x)), q = vec2(dot(p, side), dot(p, vec2(-side.y, side.x)));
    for (int i = 0; i < 2; ++i) {
        vec2 g = q / (exp2(o + float(i)) * vec2(0.45, 1.0)); g.y += 1.5 * vnoise(vec2(g.x * 0.31, floor(g.y * 0.25) + 40.0)); int row = int(floor(g.y)); g.x += 9.0 * h3(ivec3(row, 7, i)).x; vec3 h = h3(ivec3(int(floor(g.x)), row, 300 + int(o) + i));      // no two rows in step: a grid would show against the pixels'
        s += (h.xy - 0.5) * 3.4 * cos(6.2832 * h.z * 9.0 + clockSwings(WEATHER, 2.5 + 7.0 * h.z)) * sqrt(i == 0 ? 1.0 - part : part);
    }
    return s * sqrt(slope2);
}
// The road is a record of the music. What was heard runs from the lamps to the eye, slower the nearer it comes, and each
// place shows the moment that has just reached it: a beat is a front and a rounded back, a held bass one long swell, silence
// flat water, and between two crests lies the time between two beats.
const float RIDES = 16.0;      // how much a wave's steep side is rippled
const float HEARD_FROM = 14.0, HEARD_TAKES = 1.05;      // where it begins, metres before the eye; seconds until what is left of the way is a third (1/e) of it
const float SLANT = 0.42;      // how much earlier or later a front far off comes within a metre to the side, as a share of the way
const float HEARD_HIGH = 0.070, HEARD_WIDE = 0.055;      // how steep the road stands for how fast it rose; how far a full voice leans it to the side
const float ASIDE = 0.35, WAVE_FULL = 1.10;      // (a narrow wave leaves a part of the road alone: what every one stands higher for it)
float heardAge(vec2 p) {      // how long ago what this place shows was heard
    vec2 q = p - u_street_eye.xz, way = vec2(sin(u_street_aim.x), cos(u_street_aim.x)); float ahead = dot(q, way), side = dot(q, vec2(way.y, -way.x));
    float off_ = smoothstep(2.5, 9.0, ahead), far = max(ahead - 0.10 * side * side / (max(ahead, 0.0) + 1.0), 0.3) * (1.0 + mix(0.22, SLANT, off_) * (vnoise(vec2(0.95 * side, 0.12 * ahead) + 3.0) - 0.5) + mix(0.08, 0.13, off_) * (vnoise(vec2(2.7 * side, 0.30 * ahead) + 11.0) - 0.5));      // no front is a ruled line: it slants and bends, the more the farther, where the eye sees it flattest
    return HEARD_TAKES * log(HEARD_FROM / far);
}
void heardAt(float age, out vec3 is, out vec2 turns) {      // how high it stood, how far to the side it leaned, how stirred it was; and how fast the first two changed
    float at = (age - PAST_AGE) / HEARD_STEP, n = floor(at), f = at - n, g = 1.0 - f; is = vec3(0.0); turns = vec2(0.0);
    vec4 w = vec4(g * g * g, 4.0 + f * f * (3.0 * f - 6.0), 4.0 + g * g * (3.0 * g - 6.0), f * f * f) / 6.0, d = vec4(-g * g, f * (3.0 * f - 4.0), -g * (3.0 * g - 4.0), f * f) * 0.5;
    for (int i = 0; i < 4; ++i) { vec3 one = u_heard[clamp(int(n) - 1 + i, 0, HEARD - 1)].xyz; is += w[i] * one; turns += d[i] * one.xy; }
    float last = HEARD_STEP * float(HEARD - 3), shown = smoothstep(0.0, 0.20, age) * smoothstep(last, last - 0.3, age); is *= shown; turns *= shown / HEARD_STEP;
}
float steepAs(float rose) { float s = rose * HEARD_HIGH * (STANDING > 0.0 ? 2.2 : 1.0); return s / (1.0 + 1.8 * abs(s)) * (STANDING > 0.0 ? 0.72 : 1.0); }      // where one deep water stands a soft wave shows more, a loud one no more
// No two waves are alike. What was heard together runs together, in a line that follows from when that was and that it keeps on
// its way: bowed, slanting, some broken in two, some sooner and some later, one gaining on the next. A weak one takes a part of
// the street, a strong one all of it, thick here and torn there. Along the stone (``own`` 0) every one is what the kerb takes it for.
float ownLine(float side, float ahead, float off_, float born, vec4 how) {      // how far from straight across, as a share of the way
    float part = side / max(ahead, 1.0) - 0.9 * (how.w - 0.5), turns_ = how.z - 0.5;
    return clamp(1.0 + mix(0.20, 0.38, off_) * (vnoise3(vec3(0.80 * side, 0.10 * ahead, born)) - 0.5) + mix(0.08, 0.14, off_) * (vnoise3(vec3(2.7 * side + 7.0, 0.30 * ahead, 0.625 * born)) - 0.5)
        + 0.34 * (how.x - 0.5) * side / (1.0 + 0.40 * abs(side)) + 0.24 * (how.y - 0.5) * (side * side / (1.5 + side * side) - 0.4) + 0.19 * sign(turns_) * smoothstep(0.10, 0.26, abs(turns_)) * (smoothstep(-0.07, 0.07, part) - 0.5), 0.74, 1.32);
}
vec2 heardWave(vec2 p, float age, float lean_, float torn, float own) {      // how fast the road rises here, and that times how far it leans to the side
    vec2 q = p - u_street_eye.xz, way = vec2(sin(u_street_aim.x), cos(u_street_aim.x)), aside = vec2(way.y, -way.x), out_ = normalize(q + 1e-5), over = vec2(out_.y, -out_.x); float here = age, high = torn, leans = lean_;
    if (own > 0.0) {
        float ahead = dot(q, way), side = dot(q, aside), off_ = smoothstep(2.5, 9.0, ahead), straight = max(ahead - 0.10 * side * side / (max(ahead, 0.0) + 1.0), 0.3), came = HEARD_TAKES * log(HEARD_FROM / straight), born = u_waves.x - WAVE_LINES * came;
        vec4 how = vec4(vnoise(vec2(born, 3.5)), vnoise(vec2(0.625 * born, 9.5)), vnoise(vec2(0.875 * born, 21.5)), vnoise(vec2(0.75 * born, 33.5)));
        float line_ = ownLine(side, ahead, off_, born, how), next = ownLine(side + 0.06, ahead, off_, born, how);
        here = mix(age, came - HEARD_TAKES * log(line_) + 0.26 * (vnoise(vec2(0.75 * born, 45.5)) - 0.5) * (came - 0.8), own);
        leans = mix(lean_, (dot(way, over) + straight * (next - line_) / (0.06 * line_) * dot(aside, over)) / max(dot(way, out_), 0.25), own);
        float at = max(here - PAST_AGE, 0.0) / HEARD_STEP, n = min(floor(at), float(HEARD - 2)), strong = smoothstep(0.14, 0.72, mix(u_heard[int(n)].w, u_heard[int(n) + 1].w, min(at - n, 1.0))), wide = mix(0.17, 1.25, strong), mid = (vnoise(vec2(0.875 * born, 57.5)) - 0.5) * mix(1.40, 0.40, strong);
        high = mix(torn, smoothstep(wide + 0.17, wide - 0.05, abs(side / max(ahead, 1.0) - mid)) * WAVE_FULL * (0.30 + 1.40 * mix(vnoise3(vec3(1.15 * side + 29.0, 0.30 * ahead, 0.875 * born)), vnoise(p * vec2(2.7, 0.9) + 33.0), 0.40)), own);
    }
    vec3 is; vec2 turns; heardAt(here, is, turns); return -turns.x * high * vec2(1.0, leans / (1.0 + abs(leans)));
}
vec3 heardSlope(vec2 p) {      // the road's slope from it, and how stirred it is here
    float age = heardAge(p), torn = 0.45 + 1.10 * mix(vnoise(p * vec2(1.1, 1.5) + 21.0), vnoise(p * vec2(2.7, 0.45) + 33.0), 0.65 * smoothstep(3.0, 8.0, distance(p, u_street_eye.xz))), rim = 1.0; vec3 is, was; vec2 turns, then, way = normalize(p - u_street_eye.xz + 1e-5); heardAt(age, is, turns);
    if (STANDING <= 0.0) { vec2 pit = abs(TURN * p - vec2(0.86, 2.95)) - vec2(0.29, 0.40); rim = smoothstep(-0.02, 0.10, max(pit.x, pit.y)); }      // nothing runs over a grate
    float e_ = 0.05, lean_ = (heardAge(p + vec2(way.y, -way.x) * e_) - age) / min(heardAge(p + way * e_) - age, -0.1 * e_), rose, aside; vec3 shore = shoreAt(p);      // a slanting front leans the columns to the side too, never as far
    if (STANDING > 0.0) { rose = steepAs(-turns.x * torn); aside = rose * lean_ / (1.0 + abs(lean_)); }
    else { vec2 rise = heardWave(p, age, lean_, torn, smoothstep(0.25, 1.5, shore.x)); float most = HEARD_HIGH / (1.0 + 1.8 * HEARD_HIGH * abs(rise.x)); rose = rise.x * most; aside = rise.y * most; }
    vec2 s = way * rose + vec2(way.y, -way.x) * (is.y * HEARD_WIDE + ASIDE * aside);
    if (shore.x < 1.2) { heardAt(heardAge(p - shore.yz * shore.x) + max(shore.x, 0.0) / 0.9, was, then); s += shore.yz * steepAs(0.60 * then.x * torn) * exp(-max(shore.x, 0.0) / 0.32); }      // stone sends it back, lower
    return vec3(s * rim, is.z);
}
// The lit doorway at the alley's end and the lamps beside it stand low and far off: a wave that leans past them finds the
// dark and cut their columns into black slabs. So there a wave leans only as far as such a column can go with it: it bends,
// narrows and dims a little and stays whole. up: how steeply flat water would look up from here.
vec2 gentle(vec2 wave, vec2 look, vec2 across_, float up) {
    float low_ = smoothstep(0.17, 0.11, abs(look.x + 0.03)); if (low_ <= 0.0) return wave;
    vec2 g = vec2(dot(wave, look), dot(wave, across_)), most_ = vec2(0.6 * (sqrt(up * up + 0.024) - up), 0.06); g /= 1.0 + low_ * abs(g) / most_; return look * g.x + across_ * g.y;
}
// How far up the stone the road's water stands at its foot p, and how far it still is wet from the last time.
vec2 heardUp(vec2 p) {
    float age = heardAge(p), rough = 0.70 + 0.60 * vnoise(p * 7.0 + 5.0); vec3 is, was, older; vec2 t; heardAt(age, is, t); heardAt(age + 0.18, was, t); heardAt(age + 0.45, older, t);
    return vec2(is.x, max(is.x, max(0.92 * was.x, 0.75 * older.x))) * 0.050 * rough;
}
vec3 shiver(vec2 p, float px, float moves, float much) {     // the water's skin under wind and drizzle: waves of every length from every side, each in patches of its own; moves: 1, or 0 where it stands still
    vec3 s = vec3(0.0); float len = 1.05, a = 0.0125;
    for (int i = 0; i < 8; ++i) { float th = 1.5708 + u_street_aim.x + (i < 5 ? 0.75 : 2.2) * sin(float(i) * 2.399 + 0.6) + 1.0 * (vnoise(p * 0.7 / len + float(i) * 5.0) - 0.5); vec2 d = vec2(cos(th), sin(th)); float k = 2.0 * PI / len, w = sqrt(9.81 * k + 7.3e-5 * k * k * k), patch_ = smoothstep(0.25, 0.75, vnoise(p * 0.45 / len + float(i) * 3.7 + clockRuns(WEATHER, 0.1 * moves)));
        float seen = 1.0 - smoothstep(0.2, 0.5, px / len), high = a * patch_;
        s += vec3(d * high * seen * cos(dot(p, d) * k - clockSwings(WEATHER, w * 0.6 * moves) + float(i) * 1.7 + 5.0 * vnoise(p * 0.8 / len + float(i))), 0.5 * high * high * (1.0 - seen * seen)); len *= 0.66; a *= i < 3 ? 0.95 : 0.74; }
    return s * vec3(vec2(much), much * much);
}
// Rain drums on a thin film: it never lies still, and its small steep faces catch whatever lamp there is.
vec3 drummed(vec2 p, float px) {
    vec3 s = vec3(0.0); float len = 0.050, a = 0.17 * sqrt(u_water.y);
    for (int i = 0; i < 3; ++i) {
        float seen = 1.0 - smoothstep(0.25, 0.7, px / len), o = 0.0, right_ = 0.0, up_ = 0.0, h = 0.15;
        if (seen > 0.0) { vec3 q = vec3(p / len + float(i) * 13.1, clockRuns(WEATHER, 3.0 + 1.5 * float(i))); o = vnoise3(q); right_ = vnoise3(q + vec3(h, 0, 0)); up_ = vnoise3(q + vec3(0, h, 0)); } vec2 g = vec2(right_ - o, up_ - o) / h;
        s += vec3(g * a * seen, 0.12 * a * a * (1.0 - seen * seen)); len *= 0.48; a *= 0.85; }
    return s;
}
// What the lamps make of a drop or a bubble at p, seen along v.
vec3 lampsAt(vec3 p, vec3 v, vec4 ra, vec4 rb) {
    vec3 light = vec3(0.045, 0.050, 0.056);
    for (int i = 0; i < LAMPS; ++i) { vec3 to = LAMP[i].at - p; float d = length(to), c = max(dot(to / d, v), 0.0); c *= c; light += LIT(i) * PI * pow(LAMP[i].size / d, 2.0) * (0.03 + 0.9 * c * c) * max(i < 4 ? ra[i] : rb[i - 4], 0.15); }
    return light;
}
// Every drop that lands shows for a blink as a point of light; they gather where the gusts go, and lie thick far off.
float pricks(ivec2 at, vec2 p, float t) {
    float big = max(u_street_size.y / 1080.0, 1.0), sum = 0.0, far_ = smoothstep(9.0, 15.0, t), crowd = smoothstep(0.42, 0.72, 0.62 * vnoise(p * vec2(0.9, 0.7) + clockRuns(WEATHER, vec2(0.3, 0.2))) + 0.38 * vnoise(p * vec2(2.6, 2.0) + 7.0));
    for (int i = 0; i < 2; ++i) {
        float cell = (i == 0 ? 7.0 : 14.0) * big; vec2 u = vec2(at) / cell + 0.37 * float(i); ivec2 c = ivec2(floor(u)); float beat = clockTurns(SECONDS, i == 0 ? 7.0 : 5.0, 9.0 * h3(ivec3(c, 400 + i)).x), age = fract(beat); vec3 h = h3(ivec3(c, 410 + i + 2 * int(mod(floor(beat), 4096.0)))); if (h.z > (0.03 + 0.42 * max(crowd, 0.7 * far_)) * 1.2 * u_water.y) continue;
        float r = (i == 0 ? 0.90 : 1.45) * big * (0.8 + 0.5 * h.x); sum += smoothstep(r + 0.9 * big, 0.0, length((u - vec2(c) - 0.2 - 0.6 * h.xy) * cell * vec2(mix(0.50, 0.65, far_), mix(1.7, 1.0, far_)))) * (1.0 - age) * smoothstep(0.0, 0.1, age) * (0.22 + 1.6 * h.y * h.y * h.y); }
    return sum;
}
// Water standing deep: heavy drops send clean rings far over it, ring behind ring, each a true slope of the surface.
float gFlat = 1.0, gCrest = 0.0, gBar = 0.5, gRing = 0.0, gWave = 0.0;      // how much of a bright crest lies here; whether this wave leans to the lights or away
vec2 standing(vec2 p, float px) {
    vec2 sum = vec2(0.0), look = normalize(p - u_street_eye.xz); float short_ = px * pow(gFlat, 3.846);      // px: a pixel's length on the water, away from the eye; this: its width
    for (int layer = 0; layer < 2; ++layer) {
        float cell = layer == 0 ? 1.30 : 0.62, period = layer == 0 ? 2.1 : 1.3; vec2 g = p / cell + 0.41 * float(layer); ivec2 c = ivec2(floor(g));
        for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) {
            ivec2 at = c + ivec2(x, y); vec3 h = h3(ivec3(at, 140 + layer)); float turn = clockTurns(WEATHER, 1.0 / period, h.z), n = floor(turn), age = (turn - n) * period; vec3 d = h3(ivec3(at, int(n) * 3 + 260 + layer)); float most_ = (layer == 0 ? 0.58 : 0.80) * u_water.y, in_ = smoothstep(0.0, 0.25 * most_ + 1e-4, most_ - d.z); if (in_ <= 0.0) continue;
            vec2 q = (g - vec2(at) - 0.1 - 0.8 * d.xy) * cell; float r = length(q); r *= 1.0 + 0.10 * (vnoise(q / max(r, 1e-3) * 1.7 + 9.0 * d.xy) - 0.5); float front = (layer == 0 ? 0.33 : 0.30) * age, behind = front - r; if (behind < -0.05 || r < 1e-3) continue;
            float len = 0.050 + 0.050 * age; float high = in_ * (0.05 + 0.95 * d.x * d.x * d.x) * exp(-behind / (1.5 * len)) * smoothstep(-0.3 * len, 0.1 * len, behind) * smoothstep(0.92 * period, 0.18 * period, age) / (1.0 + 3.2 * r); float c_ = dot(q / r, look), wide_ = length(vec2(c_ * px, sqrt(max(1.0 - c_ * c_, 0.0)) * short_)); high *= 1.0 - smoothstep(0.16, 0.42, wide_ / len);
            { float thick = max(1.5 * wide_, 0.004 + 0.014 * front), kept = mix(0.35, 1.10, smoothstep(3.6, 6.5, distance(p, u_street_eye.xz))) * smoothstep(0.72 * period, 0.12 * period, age) * smoothstep(0.02, 0.10, age) * (0.10 + 0.90 * step(0.42, d.x)) * min(thick / (2.2 * wide_), 1.0), torn = smoothstep(0.40, 0.74, vnoise(q / r * 2.3 + 7.0 * d.xy + 1.5 * age));      // on its crest a soft light, here and gone there
              gRing += in_ * kept * torn * smoothstep(1.0, 3.0, 0.32 * front / px) * (smoothstep(1.0, 0.0, abs(r - 0.94 * front) / thick) + 0.45 * smoothstep(1.0, 0.0, abs(r - 0.60 * front) / thick)); }
            sum += q / r * cos(6.2832 * behind / len) * high * (0.35 + 1.0 * vnoise(q * 6.0 + float(n))) * (STANDING > 0.0 ? layer == 0 ? 1.7 : 1.3 : layer == 0 ? 0.95 : 0.75);
        }
    }
    {      // the wind's low chop: whatever the distance the eye finds waves it can just part, so each column of light breaks into thin bars; and here and there a crest that glitters by itself
        float chop_ = 1.0 + 0.80 * PLAYS * smoothstep(0.65, 0.25, u_water.y), l = log2(max(px, 0.0006) * 2.1 / 0.0125); float k = floor(l), f = l - k; vec2 slope = vec2(0.0); float part_ = 0.0;
        for (int i = 0; i < 3; ++i) { float len = 0.0125 * exp2(k + float(i)), much = i == 0 ? 1.0 - f : i == 1 ? 1.0 : f; vec2 q = vec2(p.x / (1.25 * len * gFlat) + 0.8 * vnoise(p / (3.0 * len)), p.y / len + 1.3 * vnoise(vec2(p.x / (4.5 * len * gFlat), p.y / (7.0 * len)))) + 17.0 * (k + float(i)), blows = vec2(0.13, -0.16 / sqrt(len)), still = q; q += clockRuns(WEATHER, blows); float o = vnoise(q);
            vec2 g = vec2(vnoise(q + vec2(0.2, 0.0)) - o, vnoise(q + vec2(0.0, 0.2)) - o) / 0.2; float line_ = abs(o - 0.70) * len / max(length(g) * px, 1e-5), away_ = smoothstep(4.5, 11.0, length(p - u_street_eye.xz));      // a crest is a thread of light, never a patch
            gCrest += much * smoothstep(0.62, 0.15, line_) * smoothstep(0.25, 0.7, abs(g.y)) * (0.02 * smoothstep(0.40, 0.60, vnoise(still * vec2(0.4, 0.3) + 15.0 + clockRuns(WEATHER, blows * vec2(0.4, 0.3)))) + mix(0.35, 1.9, away_) * smoothstep(0.64, 0.80, vnoise(still * vec2(0.55, 0.45) + 5.0 + clockRuns(WEATHER, blows * vec2(0.55, 0.45)))) * smoothstep(0.36, 0.72, vnoise(still * vec2(0.80, 0.5) + 25.0 + clockRuns(WEATHER, blows * vec2(0.80, 0.5)))));
            slope += chop_ * much * vec2(g.x * 0.25, g.y) * (i == 1 ? 1.0 : 0.8); if (i < 2) part_ += (i == 0 ? 1.0 - f : f) * vnoise(vec2(p.x / (2.6 * len * gFlat), p.y / (1.1 * len)) + clockRuns(WEATHER, 0.4)); }
        gBar = smoothstep(0.02, 0.62, slope.y + 1.6 * dot(sum, look) + 1.1 * max(gWave, 0.25 * gWave)) * (0.12 + 1.35 * smoothstep(0.38, 0.66, part_)); sum += slope * 0.090 * (0.5 + 0.8 * vnoise(p * vec2(0.9, 0.6) + clockRuns(WEATHER, 0.1))); }
    return sum;
}
// Water running down whatever stands in the rain: threads that wander, stop and let a bead go. n: where the wall looks, px: a pixel here.
float trickles(vec3 p, vec3 n, float px) {
    float along = abs(n.x) > abs(n.z) ? p.z : p.x, sum = 0.0;      // by the wall's own axis: its grain must not shake the thread
    for (int i = 0; i < 2; ++i) {
        float cell = i == 0 ? 0.052 : 0.135, u = along / cell + 0.7 * vnoise(vec2(along * 4.0, p.y * 2.6 + 9.0 * float(i))); int id = int(floor(u)); vec3 own = h3(ivec3(id, i, 311)); if (own.x > 0.46) continue;
        float wide = max(0.0016, 0.75 * px), line_ = smoothstep(wide, 0.25 * wide, abs(u - float(id) - 0.5 - 0.3 * (own.y - 0.5)) * cell) * min(0.0032 / wide, 1.0), y = p.y * (0.9 + own.z), down = mix(0.16, 0.55, own.y);
        sum += line_ * (0.10 + 0.70 * smoothstep(0.42, 0.74, vnoise(vec2(y * 2.3 + clockRuns(WEATHER, down * 2.3), 7.0 * float(id)))) + 1.8 * smoothstep(0.90, 0.985, fract(y * 0.8 + 7.0 * own.x + clockRuns(WEATHER, down * 0.8)))); }
    return sum;
}
// How much runs over the kerb here: everywhere a little, most of it before the grate and where the pipe's water comes.
float spill(vec2 p) { float in_ = stream(lipAt(p.y) - vec2(0.012, 0.0)).x; return clamp(u_pour.x, 0.0, 1.5) * (0.30 * smoothstep(0.46, 0.66, vnoise(p * 5.3 + 6.0)) + 1.5 * smoothstep(-0.03, 0.075, in_)); }
// White water: at the kerb's foot, at the grate's near rim, where the pipe lands. How much of p is bubbles.
float froth(vec2 p) {
    vec2 edge = pavement(p); float in_ = 0.0;
    if (edge.x > -0.02 && edge.x < 0.5) { float grate = pavement(GRATE.xz).y; in_ = spill(p); in_ *= exp(-pow((edge.x - 0.015) / mix(0.030, 0.085, min(in_, 1.0)), 2.0)); vec2 g = TURN * p - vec2(0.86, 2.95), rim = abs(g) - vec2(0.29, 0.40); float out_ = max(rim.x, rim.y); in_ = max(in_, 0.8 * min(u_pour.x, 1.3) * exp(-pow((out_ - 0.02) / 0.035, 2.0)) * smoothstep(0.35, -0.25, g.x)); }
    vec2 q = p - pourFoot(u_pour.x); q -= vec2(0.955, -0.05) * clamp(dot(q, vec2(0.955, -0.05)), 0.0, 0.45); in_ = max(in_, min(u_pour.x, 1.4) * exp(-dot(q, q) / 0.030)); if (in_ < 0.02) return 0.0;
    vec2 flow = p * 58.0, goes = vec2(-1.25, 4.5); float web = 1.0 - abs(2.0 * vnoise3(vec3(flow + clockRuns(SECONDS, goes), clockRuns(SECONDS, 3.0))) - 1.0), fine = 1.0 - abs(2.0 * vnoise3(vec3(flow * 2.3 + 9.0 + clockRuns(SECONDS, goes * 2.3), clockRuns(SECONDS, 5.0))) - 1.0);
    return smoothstep(1.16 - 0.40 * min(in_, 1.0), 1.34 - 0.24 * min(in_, 1.0), web * 0.70 + fine * 0.60) * (0.55 + 0.45 * vnoise(p * 160.0));
}
// Rain too far off to have a shape: fine falling threads, sheet behind sheet, seen where the air has light.
// Rain hangs lit under a lamp's hood: how much of that light a ray gathers on its way, and how much of it is shown.
const float CONES = 0.00260 * 1.9;
vec3 shafts(vec3 o, vec3 v, float far) {
    vec3 sum = vec3(0.0);
    for (int i = 0; i < LOOPED(7); ++i) { if (i == 5) continue; vec3 q = LAMP[i].at - o; float b = dot(q, v); if (b < 0.0 || b > far + 1.5) continue; vec3 e = v * b - q; float low = -e.y, wide = 0.55 + 0.62 * max(low, 0.0), off = length(e.xz);
        sum += LIT(i) * LAMP[i].size * LAMP[i].size * exp(-0.5 * off * off / (wide * wide)) / (0.5 + 0.55 * wide) * smoothstep(-0.7, 0.25, low) * exp(-0.30 * max(low, 0.0)) * (i == 3 || i == 6 ? 4.0 : 1.0) * smoothstep(80.0, 20.0, b); }
    return sum;
}
// Steam from the grate: a leaning plume marched where the eye crosses it, seen by the lamps behind it.
const float GLINTS = 0.20, FACET = 0.58;      // a spark in a lamp's column: as much light as this share of the column, in facets that look this much more straight at the lamp than the rest: broad patches of it, no needles
const float MIST = 0.46, SHEEN = 0.24, WAVE_KEEPS = 0.47, WAVE_LIFTS = 2.2;      // what a streak's place in the air holds on average; how much of a wet street's mirror many rings tilt; how much of a lamp's column stays on a wave's sides, and how many times more than flat water a wave may show of it
const float WISPS = 0.44;      // how thick a wisp of steam is where it leaves its slot
float swings(float x, float pace, float k) { return 0.6 * sin(x - clockSwings(WEATHER, pace) + 2.4 * k) + 0.4 * sin(1.63 * x - clockSwings(WEATHER, 1.63 * pace) + 4.1 * k + 1.0); }      // a way with no corner in it, never the same twice
float wisps(vec3 o, vec3 v, float far) {      // steam at rest: a few threads out of the slots, each curling and widening on its way up, soft to both sides, and thin where it begins and ends
    float sum = 0.0; vec2 side = normalize(vec2(v.z, -v.x)); const vec2 SLOT[5] = vec2[5](vec2(-0.20, -0.14), vec2(-0.02, 0.10), vec2(0.13, -0.20), vec2(0.20, 0.16), vec2(-0.10, 0.25));
    for (int i = 0; i < 5; ++i) {
        float k = float(i), here = dot(GRATE.xz + SLOT[i] - o.xz, v.xz) / max(dot(v.xz, v.xz), 1e-4); if (here < 0.05 || here > far + 0.05) continue; vec3 p = o + v * here; float h = p.y - GRATE.y; if (h < 0.0 || h > 1.1) continue;
        float off = dot(p.xz - GRATE.xz - SLOT[i], side) - 0.13 * h * h; if (abs(off) > 0.05 + h * (0.40 + 0.16 * h)) continue;
        float puff = smoothstep(0.22, 0.80, vnoise(vec2(2.6 * h - clockRuns(WEATHER, 0.90), 13.0 * k + 5.0))) * smoothstep(0.30, 0.58, vnoise(vec2(clockRuns(WEATHER, 0.16), 29.0 * k + 5.0))) * smoothstep(1.1, 0.4, h), wide = (0.011 + 0.045 * h) * mix(0.55, 1.0, puff);
        float u = (off - h * (0.16 + 0.18 * h) * swings(6.6 * h, 1.7, k) - 0.018 * smoothstep(0.0, 0.35, h) * swings(15.0 * h, 3.2, k + 2.0)) / wide; if (abs(u) > 2.6) continue;
        float body = exp(-u * u), f = u + 1.1 * (vnoise(vec2(0.8 * u + 17.0 * k, 7.0 * h - clockRuns(WEATHER, 1.9))) - 0.5), strand = mix(0.45, 1.0, smoothstep(0.25, 0.75, 0.65 * vnoise(vec2(1.4 * f + 9.0 * k + 3.0 * h, 6.0 * h - clockRuns(WEATHER, 1.4))) + 0.35 * vnoise(vec2(3.1 * f + 5.0 * k, 12.0 * h - clockRuns(WEATHER, 2.2)))));
        sum += body * mix(1.0, strand, body) * puff * smoothstep(0.0, 0.10, h) * exp(-2.0 * h) * (0.35 + 0.65 * min(0.020 / wide, 1.0));      // threads show in its middle; its edge is only soft
    }
    return sum * WISPS;
}
vec3 steam(vec3 o, vec3 v, float far, vec2 pixel) {
    if (u_pour.y <= 0.0) return vec3(0.0);
    float rests = PLAYS < 1.0 ? wisps(o, v, far) : 0.0;
    vec2 q = o.xz - GRATE.xz - vec2(0.12, 0.05); float a = max(dot(v.xz, v.xz), 1e-4), b = dot(q, v.xz), hit = b * b - a * (dot(q, q) - 0.55); if (hit <= 0.0 && rests <= 0.0) return vec3(0.0);
    hit = sqrt(max(hit, 0.0)); float t0 = max((-b - hit) / a, 0.05), t1 = min((-b + hit) / a, far); if (t1 <= t0 && rests <= 0.0) return vec3(0.0);
    float sum = 0.0, step_ = (t1 - t0) / 14.0, t = t0 + step_ * fract(52.9829189 * fract(dot(pixel, vec2(0.06711056, 0.00583715))));
    if (PLAYS > 0.0 && step_ > 0.0) for (int i = 0; i < 14; ++i, t += step_) {
        vec3 p = o + v * t - GRATE; float h = p.y; if (h < 0.0 || h > 1.7) continue;
        p.xz -= vec2(0.16, 0.06) * h * h + 0.09 * h * vec2(sin(3.0 * h - clockSwings(WEATHER, 1.1)), cos(2.3 * h - clockSwings(WEATHER, 0.9))); float wide = 0.17 + 0.20 * h, r = dot(p.xz, p.xz) / (wide * wide); if (r > 5.0) continue;
        vec3 n = vec3(p.x, h, p.z), up = vec3(0.0, 1.0, 0.0); float d = 0.6 * vnoise3(n * 4.0 - up * clockRuns(WEATHER, 1.68)) + 0.3 * vnoise3(n * 9.0 + 3.0 - up * clockRuns(WEATHER, 3.78)) + 0.1 * vnoise3(n * 21.0 - up * clockRuns(WEATHER, 8.82));
        sum += exp(-r) * smoothstep(0.50, 0.72, d) * smoothstep(0.0, 0.12, h) * exp(-1.5 * h) * step_;
    }
    vec3 light = vec3(0.004, 0.006, 0.010), p = GRATE + vec3(0.1, 0.4, 0.0);
    for (int i = 0; i < LAMPS; ++i) { vec3 to = LAMP[i].at - p; float d = length(to), c = max(dot(to / d, v), 0.0); light += LIT(i) * PI * pow(LAMP[i].size / d, 2.0) * (0.02 + 0.6 * pow(c, 8.0)); }
    return (light * sum * PLAYS + mix(light, dot(light, vec3(0.33)) * vec3(0.96, 1.0, 1.06), 0.6) * rests * (1.0 - PLAYS)) * u_pour.y * 1.6;
}
"""


#: How far what is far off is seen beside its place through so much falling water, in the kept street's pixels: the place at
#: ``at`` shows what lies at ``at`` plus this.
SWIMS_GLSL = """
vec2 swims(vec2 at, vec4 skin) {
    float sc = u_street_size.x / 2560.0, far_ = smoothstep(BENDS, BENDS + 34.0, skin.w); vec2 a = at / sc;
    return vec2(0.7 * (vnoise(vec2(a.x / 26.0, clockRound(a.y / 90.0 - clockRuns(WEATHER, 2.6)))) - 0.5) + 1.1 * (vnoise(vec2(a.x / 64.0 + 5.0, clockRound(a.y / 190.0 - clockRuns(WEATHER, 1.7)))) - 0.5), 0.8 * (vnoise(vec2(a.x / 30.0 + 9.0, clockRound(a.y / 60.0 - clockRuns(WEATHER, 2.1)))) - 0.5)) * sc * 36.0 * far_ * (dot(skin.xy, skin.xy) < 0.25 ? 0.22 : 1.0) * min(1.4 * u_water.y, 1.0);
}
"""


#: The rain falling through the street, laid over it at the card's own size (``concrete_liquid``'s surface): a streak lives
#: a few frames where nothing was before, which an upscaler would smear. ``shown``: what a streak shows here, the water's
#: second picture. ``away``: how far the street is here.
FALL_GLSL = PLAYS_GLSL + """
const vec3 DRIZZLE = vec3(0.58, 1.55, 1.30);      // a streak at rest against one in music: how long (it falls slower then, and a slow drop draws a short line), how bright, how many: short ones must be seen too
float veil(vec2 at, float t, float rain) {      // near ones broad and faint, far ones short, fine and many
    float sum = 0.0, scale = u_street_size.x / 2560.0, long_ = mix(DRIZZLE.x, 1.0, PLAYS); rain *= mix(DRIZZLE.z, 1.0, PLAYS);
    for (int i = 0; i < 4; ++i) {
        float away = i == 0 ? 1.4 : 1.0 + 6.0 * float(i), wide = (i == 0 ? 5.5 : 2.5 - 0.42 * float(i)) * scale, tall = (i == 0 ? 165.0 : 112.0 - 21.0 * float(i)) * scale; if (t < away) break;
        float x = (at.x + (0.020 * (float(i) - 1.5) + 0.018) * at.y) / wide, c = floor(x); vec3 own = h3(ivec3(int(c), 5, 720 + i)); float y = at.y / (tall * mix(0.35, 1.7, own.x * own.x)) - clockRuns(FALLING, mix(9.0, 13.0, own.y) * (1.0 - 0.13 * float(i))) + own.z * 40.0, n = floor(y); vec3 h = h3(ivec3(int(c), int(clockRound(n)), 730 + i));
        if (h.x > (i == 0 ? 0.30 : 0.46 + 0.10 * float(i)) * rain) continue; float f = (y - n - 1.0 + long_) / long_, u = x - c - 0.5; if (f <= 0.0) continue; sum += mix(DRIZZLE.y, 1.0, PLAYS) * (1.0 - 4.0 * u * u) * smoothstep(0.0, 0.7, f) * smoothstep(1.0, 0.85, f) * mix(0.14, 0.95, pow(h.y, 4.0)) * (i == 0 ? 0.30 : 0.74) * (0.52 + 1.15 * pow(vnoise(at / (vec2(300.0, 520.0) * scale) + vec2(clockRuns(WEATHER, 0.7), float(i) * 9.0 - clockRuns(WEATHER, 0.9))), 1.7)); }
    return sum;
}
vec3 falls(ivec2 at, vec2 px, float away, vec4 shown) {
    vec3 c = veil(vec2(at), away, u_water.y) * (1.0 + 0.9 * smoothstep(0.35, 0.95, u_water.y)) * shown.rgb;
    {      // rain bursting on the stone round the pole's foot: grains of water that take the cool light from one side, the lamps from the other
        vec3 foot_ = vec3(-0.12, KERB_H, 4.5) - u_street_eye.xyz; vec2 mid_ = viewPlace(foot_); float metre = length(viewPlace(foot_ + vec3(0.1, 0.0, 0.0)) - mid_) * 10.0; vec2 q = (px - mid_) / metre;
        if (STANDING <= 0.0 && abs(q.x) < 0.30 && q.y > -0.10 && q.y < 0.16 && away > 4.2) { float thick = (0.10 + 0.90 * smoothstep(0.050, 0.075, abs(q.x))) * exp(-pow(max(abs(q.x) - 0.075, 0.0) / 0.085, 2.0)) * exp(-max(q.y, 0.0) / 0.020) * smoothstep(-0.10, -0.02, q.y) * smoothstep(0.30, 0.65, vnoise(q * 21.0 + floor(clockRuns(SECONDS, 4.0)))) * min(1.6 * u_water.y, 1.0);
            for (int i = 0; i < 2; ++i) { vec2 g = q / (i == 0 ? 0.0210 : 0.0150); ivec2 cell = ivec2(floor(g)); vec3 r = h3(ivec3(cell, int(clockRuns(SECONDS, 13.0)) * 2 + i)); float is_ = step(1.0 - 0.34 * thick, r.x) * smoothstep(0.42, 0.10, length(g - vec2(cell) - 0.3 - 0.4 * r.yz)); c += is_ * 0.55 * (0.25 + 1.2 * r.y * r.y) * (r.z < 0.5 - 1.6 * q.x ? vec3(0.26, 0.40, 0.56) : vec3(0.80, 0.36, 0.13)); } }
    }
    return c;
}
"""
#: Where a pixel of the water's picture looks, in shares of the kept street: under an upscaler that picture is smaller than
#: the street, and each frame a part of a pixel aside (the core's jitter: NDC, rows up; nothing without one). And the depth
#: of a place, from how far before the eye it is, as ``lens`` has it.
NEAREST, FARTHEST = 0.05, 200.0
SHOWN_GLSL = f"""vec2 shownAt(vec2 uv) {{ return clamp(uv - 0.5 * u_upscale_jitter * vec2(1.0, -1.0), vec2(0.0), vec2(0.99999)); }}
float depthOf(float z) {{ return clamp({FARTHEST!r} / ({FARTHEST!r} - {NEAREST!r}) * (1.0 - {NEAREST!r} / max(z, {NEAREST!r})), 0.0, 1.0); }}
"""


def lens(focal: float, aspect: float) -> tuple[float, ...]:
    """The view as a projection (columns, OpenGL's depth), ``focal`` in widths: what FSR reads near, far and field from."""
    span = FARTHEST - NEAREST
    return (2.0 * focal, 0.0, 0.0, 0.0, 0.0, 2.0 * focal * aspect, 0.0, 0.0,
            0.0, 0.0, -(FARTHEST + NEAREST) / span, -1.0, 0.0, 0.0, -2.0 * FARTHEST * NEAREST / span, 0.0)


#: What an upscaler's picture reads otherwise: no pixel of it is one of a pair of the card's, and only where it is shaded two
#: wide does its last number say so: 2, or for what is dry how much of its own light is not in it.
_SMALL = (("bool pair_ = dFdx(v_uv.x) * size.x > 1.5;", "bool pair_ = false, wide_ = dFdx(v_uv.x) * size.x > 2.25;"),
          ("float whole_own = pair_ && ", "float whole_own = wide_ && "),
          ("colour = vec4(c * in_, 1.0 - whole_own * in_);", "colour = vec4(c * in_, wide_ && whole_own <= 0.0 ? 2.0 : 1.0 - whole_own * in_);"))
#: Light as it will be seen, and back: what lies between two pixels is found there, or one glint spreads over its neighbours.
_SEEN = """
vec3 seen(vec3 c) { c = max(c, vec3(0.0)); return c / (0.4 + max(c.r, max(c.g, c.b))); }
vec3 unseen(vec3 c) { return c * 0.4 / max(1.0 - max(c.r, max(c.g, c.b)), 1e-4); }
"""


def _far_places() -> str:
    """The places round a far one that its light is gathered from: to which side of it, how far up or down, how much each weighs.
    A loop that stays a loop has nothing worked out before it runs, so these are worked out here, in the steps in which a card's
    compiler works them out where the loop is written out: every bit of what comes of them is the same."""
    from math import cos, sin, sqrt
    from struct import pack, unpack

    def f(x: float) -> float:
        return unpack("f", pack("f", x))[0]

    rows = []
    for i in range(20):
        r, turn = f(sqrt(f((i + 0.5) * f(1.0 / 20.0)))), f(f(2.39996) * i)
        rows.append((f(r * f(cos(turn))), f(r * f(f(1.45) * f(sin(turn)))), f(1.0 - f(f(0.6) * f(r * r)))))
    return "const vec3 AROUND[20] = vec3[20](" + ", ".join(f"vec3({', '.join(map(repr, row))})" for row in rows) + ");\n"


def water_text(small: bool = False) -> str:
    """The fragment of the one full pass: the scene's light in linear HDR. ``small``: drawn for an upscaler, each pixel three
    halves of the kept street's wide, or three where it is shaded two wide: the place in its middle is read either way, and the
    pass after it (``motion_text``) gives each pixel its own."""
    text = ("#version 440\n#define STREET_VOLUME\n#define SPRAY(pace) clockRuns(WEATHER, pace)\n#define LOOPED(n) (u_street_size.x > 0.0 ? (n) : 0)      // a loop whose end the driver cannot know stays a loop: a long body written out for every turn made the whole program slower\nfloat gThrown = 0.0;      // what a voice adds to the light the lit window throws, where that is a lamp of its own (the alley's third)\n#define LEVEL(i) (u_lamp_light[i].xyz * ((i) == 2 ? 1.0 + gThrown : 1.0))\n#define LIT(i) (LAMP[i].light * LEVEL(i))\n#define FLARED(i) (1.0 + gGlint * u_flare[(i) / 4][(i) % 4])\nlayout(location = 0) in vec2 v_uv;\nlayout(location = 0) out vec4 colour;\nlayout(location = 1) out vec4 rain;\n"
            "layout(std140, binding = 0) uniform ConcreteWater { " + VIEW_MEMBERS + " " + WATER_MEMBERS + " vec2 u_upscale_jitter; };\n" + CLOCKS_GLSL + "float gGlint = 0.0;      // where water stands deep a lamp's light in it is spread: a spark brightens some of its places\n" + SHOWN_GLSL
            + "".join(f"layout(binding = {n + 1}) uniform sampler{3 if name == NOISE_SAMPLERS[1] else 2}D {name};\n" for n, name in enumerate(SAMPLERS)) + NOISE_GLSL
            + f"const int STRIKES = {STRIKES};\nconst float WIDER = {MIRROR_WIDER!r};\n" + STRIKE_GLSL + PLAYS_GLSL + VIEW_GLSL + LIVE_GLSL + STREET_GLSL + TINT_GLSL + BREATH_GLSL + RINGS_GLSL + WINDOW_GLSL + SWIMS_GLSL + """
// What the water and what stands about take of the voice's light in the street's own window: more than its glass can show.
const float COLUMN = 0.55, COLUMN_GLOW = STANDING > 0.0 ? 6.0 : 1.4, THROWS = 12.0;
float panes(vec4 skin) { return 1.0 + u_windows.y * max(-skin.z, 0.0); }      // a lit window other than the street's own, and how much of the voice it takes: the street says it where it keeps the ground's film
""" + _far_places() + """// The kept light of a place; while it has few samples, shared with neighbours on the same thing.
void kept(ivec2 at, vec4 skin, out vec4 street, out vec4 ra, out vec4 rb) {
    street = texelFetch(uStreet, at, 0); ra = texelFetch(uReachA, at, 0); rb = texelFetch(uReachB, at, 0); float young = 1.0 - smoothstep(4.0, FULL, worthOf(street.a)); street.a = liveOf(street.a);
    if (young <= 0.0) return;
    float all = 1.0; ivec2 most = ivec2(u_street_size.xy) - 1;
    for (int y = -2; y <= 2; ++y) for (int x = -2; x <= 2; ++x) {
        if (x == 0 && y == 0) continue;
        ivec2 to = clamp(at + ivec2(x, y) * 2, ivec2(0), most); vec4 other = texelFetch(uSkin, to, 0);
        float w = young * exp(-0.22 * float(x * x + y * y)) * max(1.0 - 40.0 * abs(other.w - skin.w) / skin.w, 0.0) * max(1.0 - 6.0 * length(other.xy - skin.xy), 0.0);
        vec4 one = texelFetch(uStreet, to, 0); one.a = liveOf(one.a); street += w * one; ra += w * texelFetch(uReachA, to, 0); rb += w * texelFetch(uReachB, to, 0); all += w;
    }
    street /= all; ra /= all; rb /= all;
}
const float EDGE_MOST = 0.5;      // the most light a wet edge gives
// How much of a wet edge a pixel takes, and the edge's own pixel. An edge is the line of pixels that have something farther off
// or turned away right above them: yes or no. Gathered from the eight round it as well, so that a slanting one climbs without steps
// (shaded two pixels wide: from those two, those above and those below).
float rimNear(ivec2 at, int one_, bool pair_, out ivec2 where) {
    float all = 0.0, most = 0.0; ivec2 end = ivec2(u_street_size.xy) - 1; where = at;
    for (int y = -1; y <= 1; ++y) for (int x = pair_ ? 0 : -1; x <= 1; ++x) {
        ivec2 to = clamp(at + ivec2(x, y), ivec2(0), end); vec4 here = texelFetch(uSkin, to, 0), over = texelFetch(uSkin, max(to - ivec2(0, one_), ivec2(0)), 0); if (here.w > 30.0) continue;
        float top_ = smoothstep(0.03, 0.10, over.w / here.w - 1.0), fold = smoothstep(0.10, 0.45, length(over.xy - here.xy)) * smoothstep(0.25, 0.70, sqrt(max(1.0 - dot(here.xy, here.xy), 0.0))); if (max(top_, fold) <= 0.0) continue;
        vec2 takes = edgesAt(u_street_eye.xyz + viewRay((vec2(to) + 0.5 - 0.5 * u_street_size.xy) / u_street_size.x) * here.w);
        float rim = max(takes.x * top_, takes.y * fold) * (pair_ || x == 0 ? 0.5 : 0.25) * (y == 0 ? 0.5 : 0.25); all += rim; if (rim > most) { most = rim; where = to; }
    }
    return 1.6 * all;
}
void main() {
    vec2 size = u_street_size.xy, uv = shownAt(v_uv); bool pair_ = dFdx(v_uv.x) * size.x > 1.5;      // shaded two pixels wide: the left one's place is read, and the pass after it gives the right one its own light (concrete_liquid)
    ivec2 at = ivec2(uv * size - vec2(pair_ ? 0.25 : 0.0, 0.0)); vec2 px = (uv * size - 0.5 * size) / size.x, shape = vec2(1.0, size.x / size.y);
    vec4 skin = texelFetch(uSkin, at, 0), street, reachA, reachB; ivec2 from = at; float between = 0.0;
    if (skin.w > 10.0) {      // so much falling water between: what is far bends and swims behind it
        vec2 bend = swims(vec2(at), skin);
        between = fract(bend.x); ivec2 to = at + ivec2(floor(bend.x), round(bend.y)), most = ivec2(size) - 1; vec4 other = texelFetch(uSkin, clamp(to, ivec2(0), most), 0); float beside = min(texelFetch(uSkin, clamp(to + ivec2(3, 0), ivec2(0), most), 0).w, texelFetch(uSkin, clamp(to - ivec2(3, 0), ivec2(0), most), 0).w);
        if (min(other.w, beside) > 10.0) { from = clamp(to, ivec2(0), most - 1); skin = other; } else between = 0.0;
    }
    vec4 done = texelFetch(uProgress, ivec2(0), 0); kept(from, skin, street, reachA, reachB); street.rgb *= panes(skin);
    float whole_own = pair_ && street.a <= 0.0 && skin.w < 16.0 ? panes(skin) * smoothstep(4.0, FULL, worthOf(texelFetch(uStreet, at, 0).a)) : 0.0; vec3 tint_ = vec3(1.0);      // how much of a dry place's own light ends in the picture, and in what colour
    if (skin.w > 16.0) {      // wet air smears what is far, the more the farther, drawn down as the rain falls; only a lamp's own core comes through
        float sc = size.x / 2560.0, wide = sc * SMEAR * (3.9 * smoothstep(15.0, 23.0, skin.w) + 3.0 * smoothstep(30.0, 50.0, skin.w) + 8.0 * smoothstep(42.0, 90.0, skin.w)); float all = 1.0, few = 1.0, still_ = skin.w > 58.0 ? 57.0 : 0.93 * skin.w; ivec2 most = ivec2(size) - 1;
        #define NEAR(to) min(least(textureGather(uSkin, vec2(to) / whole_, 3)), least(textureGather(uSkin, (vec2(to) + 1.0) / whole_, 3)))
        #define least(v) min(min((v).x, (v).y), min((v).z, (v).w))
        vec2 whole_ = vec2(textureSize(uSkin, 0));
        #define SOFT(c) ((c) * min(1.0, 0.28 / max(max((c).r, max((c).g, (c).b)), 0.0001)))
        vec3 sum = SOFT(street.rgb), core = fma(street.rgb, vec3(min(1.0, 12.0 / max(max(street.r, max(street.g, street.b)), 0.0001))), -sum);
        for (int row = 0; row < LOOPED(5); ++row) for (int i = 4 * row; i < 4 * row + 4; ++i) { vec3 it = AROUND[i]; ivec2 to = clamp(from + ivec2(round(wide * it.xy)), ivec2(0), most); if (NEAR(to) < still_) continue; vec3 o_ = min(texelFetch(uStreet, to, 0).rgb, vec3(12.0)); if (u_windows.y > 0.0) o_ *= panes(texelFetch(uSkin, to, 0)); sum += o_ * (it.z * min(1.0, 0.28 / max(max(o_.r, max(o_.g, o_.b)), 0.0001))); all += it.z; }
        for (int i = 0; i < 9; ++i) { float th = 2.39996 * float(i); ivec2 to = clamp(from + ivec2(round(min(0.60 * wide, 7.0 * sc) * sqrt((float(i) + 0.5) / 9.0) * vec2(cos(th), sin(th)))), ivec2(0), most); if (NEAR(to) < still_) continue; vec3 o_ = min(texelFetch(uStreet, to, 0).rgb, vec3(12.0)); if (u_windows.y > 0.0) o_ *= panes(texelFetch(uSkin, to, 0)); core += o_ - SOFT(o_); few += 1.0; }
        street.rgb = sum / all + core / few; }
    if (between > 0.0 && skin.w < 16.0) street.rgb = mix(street.rgb, texelFetch(uStreet, from + ivec2(1, 0), 0).rgb * panes(texelFetch(uSkin, from + ivec2(1, 0), 0)), between); vec3 c = street.rgb;
    float throws_ = STANDING > 0.0 ? THROWS * u_windows.x : 0.0, glass_ = 0.0, wall_ = 0.0; if (WINDOW_MOVED) wall_ = windowShare(u_street_eye.xyz, viewRay(px), skin.w, skin.w / size.x / u_street_eye.w / WINDOW_SIZE * (0.7 + 2.4 * SMEAR * size.x / 2560.0 * smoothstep(15.0, 23.0, skin.w)), 0.05, glass_); gThrown = throws_ * (1.0 - glass_) - STANDING * glass_ * u_windows.z / (1.0 + u_windows.z); float own_glass_ = glass_;      // the street's own lit window: its lamp lights the wall, never its own glass
#ifdef AIR_OWN      // the air before a thing breathes with the lamps that light the air, whatever shadow falls on the thing
    vec3 aired = vec3(0.0), airs = vec3(0.0); { vec3 v_ = viewRay(px); float held_ = airHeld(v_, skin.w); for (int i = 0; i < 5; ++i) { vec3 one = LAMP[i].light * airOf(i, u_street_eye.xyz, v_, skin.w) * held_ * AIR_TINT; aired += one; airs += one * LEVEL(i); } }
    vec3 share = min(aired, c) / max(aired, vec3(1e-9)); c -= share * aired;
#endif
    if (skin.w < 119.0) { vec3 breath_ = breath(u_street_eye.xyz + viewRay(px) * skin.w, vec3(skin.x, sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)), skin.y), reachA, reachB); c *= breath_; tint_ = breath_; whole_own *= dot(breath_, vec3(1.0 / 3.0)) * (u_windows.y > 0.0 ? 1.0 - own_glass_ : 1.0 + u_windows.z * own_glass_); }
#ifdef AIR_OWN
    c += share * airs;
#endif
    gThrown = throws_; if (WINDOW_MOVED) c = sung(c, own_glass_, wall_) + u_windows.x * (1.0 + u_windows.z) * windowGlow(u_street_eye.xyz, viewRay(px), skin.w, 0.70); float who_ = figureThere(u_street_eye.xyz, viewRay(px), skin.w); c = behindGlass(c, who_); whole_own *= 1.0 - who_;      // it hides the pane's finer drawing too, or that shows through it in stripes
    if (street.a > 0.0 && skin.w < 119.0) {
        vec4 ra = reachA, rb = reachB; float t = skin.w;
        vec3 v = viewRay(px), eye = u_street_eye.xyz, p = eye + v * t;
        if (dot(skin.xy, skin.xy) < 0.25 && v.y < -0.01) { float lies_ = pavement(p.xz).x < 0.0 ? KERB_H : roadHeight(p.xz, pavement(p.xz).x), t2 = (lies_ - eye.y) / v.y; if (abs(t2 - t) < 0.04 * t) p = eye + v * t2; }      // the kept depth is a half float: too coarse to place a small wave by
        float foot = t / size.x / u_street_eye.w, fine = mix(foot, foot / max(-v.y, 0.03), 0.8), film = max(skin.z, 0.0);
        float deep = mix(0.25, 1.0, film); bool paved = pavement(p.xz).x < 0.0; vec2 look = normalize(p.xz - eye.xz), across_ = vec2(look.y, -look.x); float own_ = 0.0; vec3 hits_ = paved ? vec3(0.0) : strikeSlope(p.xz, fine, own_), wave_ = paved ? vec3(0.0) : heardSlope(p.xz); wave_.xy *= (1.0 - 0.75 * own_) * (STANDING > 0.0 ? 1.6 : 1.0); if (STANDING > 0.0) wave_.xy = gentle(wave_.xy, look, across_, -v.y); gWave = dot(wave_.xy, look); float stir_ = u_water.z + wave_.z;      // the road's waves end at its stone; the slabs have a thin film of their own
        vec3 drum = drummed(p.xz, fine) * (paved ? vec3(0.62, 0.62, 0.7) : vec3(vec2(0.32), 0.12)), lies = shiver(p.xz, fine, paved ? 0.0 : 1.0, stir_ + (STANDING > 0.0 ? 0.0 : RIDES * abs(gWave) / (1.0 + 4.0 * abs(gWave)))) + drum; float rides_ = dot(lies.xy, look); lies += uneven(p.xz, fine) * vec3(vec2(0.75 + 0.45 * stir_), 1.0); lies.xy -= across_ * dot(lies.xy, across_) * (paved ? 0.25 : 0.70); if (STANDING > 0.0) lies *= vec3(0.30, 0.30, 0.10);
        float runs; vec3 run_ = streamSlope(p.xz, fine, runs); film = max(film, smoothstep(0.02, 0.30, runs)); deep = mix(deep, 1.0, smoothstep(0.02, 0.30, runs)); lies.xy *= 1.0 - 0.7 * runs; lies.z *= 1.0 - 0.9 * runs; if (paved && u_pour.x > 0.0) c *= mix(1.0, 0.50, smoothstep(-0.110, 0.02, stream(p.xz).x + 0.05 * (vnoise(p.xz * 15.0) - 0.5)) * smoothstep(0.02, 0.35, u_pour.x));
        if (runs > 0.0) { vec2 off = vec2(dot(run_.xy, across_), dot(run_.xy, look)) * vec2(-34.0, 22.0) * size.x / 2560.0; vec3 stone = texelFetch(uStreet, clamp(at + ivec2(off), ivec2(0), ivec2(size) - 1), 0).rgb; c *= mix(vec3(1.0), clamp(stone / max(street.rgb, vec3(1e-4)), 0.4, 2.2), runs) * mix(1.0, 0.50 + 1.5 * run_.z * run_.z, runs); c += vec3(0.0022, 0.0020, 0.0018) * runs * smoothstep(0.004, 0.0, dot(c, vec3(0.33))); }      // the stone bent through it, bright under its crests
        float pool_ = paved ? smoothstep(0.46, 0.62, fbm(p.xz * 3.1 + 70.0) + 0.10 * (vnoise(p.xz * 23.0) - 0.5)) * film * (1.0 - runs) : 0.0; if (paved) pool_ = max(pool_, smoothstep(0.66, 0.40, length((p.xz - vec2(-0.12, 4.36)) * vec2(1.0, 0.80)) + 0.42 * (fbm(p.xz * 5.0 + 3.0) - 0.45)) * (1.0 - runs)); float wet_ = paved ? smoothstep(0.34, 0.56, fbm(p.xz * 2.3 + 40.0) + 0.12 * (vnoise(p.xz * 19.0) - 0.5) + 0.30 * pool_) * film * (1.0 - runs) : 0.0; c *= (1.0 - 0.30 * pool_) * (1.0 - 0.46 * wet_); lies.xy *= 1.0 - 0.45 * pool_; lies.z *= 1.0 - 0.75 * pool_; lies *= 1.0 - 0.40 * wet_;      // where the slabs are hollow it stands, dark and clear
        vec3 drops_ = rainSlope(p.xz, fine) * (paved ? 0.30 + 0.75 * pool_ : 1.0), water = (drops_ * RIPPLES + vec3(run_.xy, 0.0) + runSlope(p.xz, fine) * 1.6 * (1.0 - 0.7 * runs) * smoothstep(0.02, 0.09, abs(pavement(p.xz).x)) + hits_ + vec3(wave_.xy, 0.0) + lies) * vec3(vec2(deep), deep * deep); if (paved) { vec2 f_ = p.xz - vec2(-0.12, 4.5); float r_ = length(f_); if (r_ < 0.42) water.xy += f_ / max(r_, 0.02) * 0.30 * sin(6.2832 * (r_ / 0.066 - clockRuns(WEATHER, 1.6)) + 1.2 * vnoise(p.xz * 9.0)) * exp(-pow((r_ - 0.09) / 0.13, 2.0)) * smoothstep(0.02, 0.10, 0.066 / max(fine, 1e-4) * 0.02) * min(1.6 * u_water.y, 1.0); } if (wet_ > 0.01) water.xy += patter(p.xz, fine) * wet_ * (0.34 + 1.5 * smoothstep(0.40, 0.64, vnoise(p.xz * 2.3 + 31.0))) * (0.35 + 0.65 * HARD); { float open_ = mix(0.62, 1.0, film) - deep; if (!paved) water.xy += (drops_.xy + hits_.xy + wave_.xy) * max(open_, 0.0); }      // a drop rings on wet tar too
        if (STANDING > 0.0) { water.z *= 0.12; water.xy *= vec2(0.75); gFlat = pow(foot / fine, 0.26); water.xy += standing(p.xz, fine); } water.z += 0.0001 * deep * deep * smoothstep(0.004, 0.03, fine); float whole_ = water.z, glints = paved ? 0.40 : min(BROKEN * mix(0.65, 0.55, smoothstep(0.015, 0.07, fine)), 0.96); vec2 calm = water.xy - 0.7 * drum.xy * deep; { vec2 g = glint(p.xz, fine, 1.15 * glints * water.z); g -= across_ * dot(g, across_) * 0.40; water.xy += g; calm += FACETS * g; } water.z *= 1.0 - glints;
        vec3 n0 = vec3(skin.x, sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)), skin.y), n = normalize(mix(n0, vec3(0, 1, 0), 0.86 * film) - vec3(water.x, 0.0, water.y));
        if (dot(n, v) > -0.02) n = normalize(n - v * (dot(n, v) + 0.02));
        // The lamps are seen in the glints (a), everything else in what the glints add up to (b).
        float a = mix(0.15, 0.085, film) * (STANDING > 0.0 ? 0.45 : 1.0); if (paved) a = mix(0.55 + 0.25 * vnoise(p.xz * 70.0), a, smoothstep(0.80, 0.965, n0.y)); float b = sqrt(max(a * a * a * a, 0.000036) + 2.0 * mix(whole_, water.z, FACETS)); a = sqrt(max(a * a * a * a, 0.000036) + 2.0 * water.z); float nv = max(dot(n, -v), 0.02);
        if (STANDING > 0.0) gGlint = 1.25 * smoothstep(0.38, 0.78, vnoise(vec2(at) * vec2(1.0, 1.7) / (0.0042 * size.y) + 17.0));
        vec3 got = vec3(0.0); float sheen_ = SHEEN * max(0.25 + 0.75 * min(HARD, 0.30) - u_water.y, 0.0) * (STANDING > 0.0 ? 0.35 : 1.0);      // what the rings of many drops would throw wide lies still round each lamp's own column
        float leans_ = gWave * max(deep, mix(0.62, 1.0, film)) * (STANDING > 0.0 ? 0.75 : 1.0), keeps_ = WAVE_KEEPS * smoothstep(0.0, 0.012, abs(leans_)); vec3 flat_ = normalize(n + vec3(look.x, 0.0, look.y) * leans_); float nvf = max(dot(flat_, -v), 0.02); calm -= look * (STANDING > 0.0 ? WAVE_KEEPS : 0.55) * leans_;      // a wave leans a column's light away, to the lamps or from them: this much of what the road shows without it stays; and the lit door's picture, standing in deep water, leans so much less
        for (int i = 0; i < LAMPS; ++i) {
            float reach = i < 4 ? ra[i] : rb[i - 4]; vec4 seen_ = glintAt(i); vec3 to = seen_.xyz - p; float far = length(to); to /= far;
            float nl = dot(n, to); if (nl <= 0.0 || reach <= 0.0) continue;
            float wide = min(a + 0.5 * LAMP[i].size / far, 1.0); vec3 h = normalize(to - v); if (!paved) { vec3 s_ = vec3(across_.x, 0.0, across_.y); h = normalize(h + s_ * dot(h - n, s_) * (STANDING > 0.0 ? 0.86 : 0.95)); }
            float own = ggx(max(dot(n, h), 0.0), wide) * smith(nv, nl, a);
            if (keeps_ > 0.0) { vec3 s_ = vec3(across_.x, 0.0, across_.y), hf = normalize(to - v); hf = normalize(hf + s_ * dot(hf - flat_, s_) * (STANDING > 0.0 ? 0.86 : 0.95)); float nlf = max(dot(flat_, to), 0.0); float still_ = ggx(max(dot(flat_, hf), 0.0), wide) * smith(nvf, nlf, a) * nlf / nl; own = max(own, keeps_ * still_); if (STANDING <= 0.0 && own > still_) { float over_ = own - still_, most_ = WAVE_LIFTS * still_ + 1e-6; own = still_ + over_ * mix(1.0, most_ / (over_ + most_), keeps_ / WAVE_KEEPS); } }
            float flare_ = u_flare[i / 4][i % 4]; if (STANDING > 0.0) own *= FLARED(i); else if (flare_ > 0.004) own += GLINTS * flare_ * ggx(max(dot(n, h), 0.0), max(FACET * wide, 0.02)) * smith(nv, nl, a);      // the few brightest of the water's own glints, never the whole column: that would beat with the light of a third of the picture
            got += LIT(i) * PI * pow(LAMP[i].size / far, 2.0) * clear(far) * (own + sheen_ * ggx(max(dot(n, h), 0.0), 0.24) * smith(nv, nl, 0.24))
                 * fresnel(0.04, max(dot(h, to), 0.0)) * nl * reach * seen_.w * mix(0.40, 1.0, film) * (paved ? smoothstep(0.76, 0.95, n0.y) : 1.0);
        }
        n = normalize(mix(n0, vec3(0, 1, 0), 0.86 * film) - vec3(calm.x, 0.0, calm.y)); if (dot(n, v) > -0.02) n = normalize(n - v * (dot(n, v) + 0.02)); nv = max(dot(n, -v), 0.02);
        vec3 w = reflect(v, n); w.y = paved ? sqrt(w.y * w.y + 0.0020) : abs(w.y);      // everything else: the picture under the road, where this slope looks
        float far = textureLod(uMirror, px / WIDER * shape + 0.5, 0.0).a; vec3 seen = p + w * far - eye * vec3(1.0, -1.0, 1.0); seen.y = -seen.y;
        vec2 to = viewPlace(seen) / WIDER * shape + 0.5; vec3 m = vec3(0.0);
        float lit_ = 0.0; for (int i = -2; i <= 2; ++i) for (int j = -1; j <= 1; ++j) {
            vec2 place_ = to + vec2(0.30 * (float(j) + (abs(i) == 1 ? 0.5 * float(i) : 0.0)), 0.62 * float(i)) * max(b, 0.018); vec4 one = textureLod(uMirror, place_, 0.0);
            if (WINDOW_MOVED) { vec3 v_ = viewRay((place_ - 0.5) / shape * WIDER) * vec3(1.0, -1.0, 1.0); vec3 from_ = eye * vec3(1.0, -1.0, 1.0); float far_ = one.a + eye.y / max(v_.y, 1e-3); if (from_.y + v_.y * far_ < 0.3) far_ = atWindow(from_, v_, 0.0).z; float wall2_ = windowShare(from_, v_, far_, 0.40, 0.10, glass_); one.rgb = one.rgb * dimmed(glass_, wall2_) * (1.0 + COLUMN * u_windows.x * max(vec3(glass_), 0.45 * WALL_TAKES * wall2_)) + COLUMN_GLOW * u_windows.x * (1.0 + u_windows.z) * windowGlow(from_, v_, far_, 0.45); lit_ += glass_ * (i == 0 ? 0.30 : abs(i) == 1 ? 0.22 : 0.13) * (j == 0 ? 0.5 : 0.25); }      // the window's picture there; far off the road shows itself first, and mirrors on
            m += one.rgb * (i == 0 ? 0.30 : abs(i) == 1 ? 0.22 : 0.13) * (j == 0 ? 0.5 : 0.25);
        }
        gThrown = throws_ * (1.0 - lit_);
        if (STANDING <= 0.0 && !paved) m *= clamp(1.0 + 11.0 * rides_ * smoothstep(0.0, 0.06, abs(gWave)), 0.30, 2.0);      // on a wave's side its small ripples show the street now higher, now lower: no flat sheet
        { vec2 own_grey = water.xy - (STANDING > 0.0 ? 0.0 : 0.80) * look * leans_; float broken = clamp(fresnel(0.02, max(dot(normalize(vec3(0, 1, 0) - 1.7 * vec3(own_grey.x, 0.0, own_grey.y)), -v), 0.02)), 0.0, 1.0); got += (vec3(0.120, 0.140, 0.152) + (dot(hits_.xy, look) + (STANDING > 0.0 ? 0.0 : dot(drops_.xy, look)) > 0.02 ? min(halos(p, w), vec3(0.5)) * 0.9 : vec3(0.0))) * CRESTS * ((STANDING > 0.0 ? (0.26 * smoothstep(0.030, 0.150, mix(length(hits_.xy), dot(hits_.xy, look), 0.15)) + 0.13 * max(gWave, 0.0) + 0.03 * max(-gWave, 0.0)) * (0.14 + 0.86 * smoothstep(0.30, 0.72, vnoise(p.xz * vec2(9.0, 15.0) + 2.0))) * mix(0.35, 1.45, smoothstep(0.34, 0.66, vnoise(p.xz * vec2(36.0, 78.0) + 5.0))) : max(dot(hits_.xy, look), 0.0) + (0.62 * max(gWave, 0.0) + 0.17 * max(-gWave, 0.0)) * (0.15 + 0.85 * smoothstep(0.30, 0.70, vnoise(p.xz * vec2(11.0, 19.0) + 2.0))) * mix(0.30, 1.60, smoothstep(0.32, 0.66, vnoise(p.xz * vec2(41.0, 83.0) + 5.0)))) + max(dot(drops_.xy, look), 0.0) * (STANDING > 0.0 ? 0.0 : 1.15)) * max(deep, paved ? 0.0 : 0.62); got += (paved ? vec3(0.052, 0.053, 0.053) * (0.45 + 1.1 * h3(ivec3(ivec2(floor(settAt(p.xz))), 71)).x) * (0.45 + 1.5 * pow(vnoise(p.xz * 52.0), 2.0)) * (1.0 - 0.72 * wet_) : GREY * vec3(0.036, 0.041, 0.045) * mix(1.0, 0.16, smoothstep(3.5, 13.0, t))) * broken * mix(0.30, 1.0, film); }      // the night's own grey light, broken small: by the water's small waves, a long one's smooth side would hold it as a flat sheet
        if (STANDING > 0.0) { { float loose_ = 0.35 + 1.3 * vnoise(p.xz * vec2(3.0, 7.0) + clockRuns(WEATHER, vec2(0.1, 0.35))); got += STANDING * litRain(p, w) * fresnel(0.03, nv) * (0.42 * loose_ * mix(1.0, 0.12, smoothstep(9.0, 16.0, t)) + 2.95 * mix(gBar, 0.36, 0.30 * smoothstep(8.0, 11.0, t) * smoothstep(17.0, 12.0, t)) * (0.55 + 0.45 * loose_)); } m *= 0.42 + 1.25 * gBar; { gWide = 7.0; vec3 light = litRain(p, reflect(v, vec3(0.0, 1.0, 0.0))) * 0.34 + lampsAt(p, v, ra, rb) * 0.40; float near_ = smoothstep(0.40, 0.68, vnoise(p.xz * vec2(1.1, 0.8) + 3.0)); got += min(light * (0.15 + 1.5 * near_) + vec3(0.064, 0.086, 0.100) * near_ * near_, vec3(0.80)) * 1.7 * gCrest * (0.4 + 0.8 * HARD); { float ring_ = min(gRing, 1.0); got *= 1.0 + 1.3 * ring_; m *= 1.0 + 1.6 * ring_; } float calm_ = mix(smoothstep(0.32, 0.64, vnoise(p.xz * vec2(1.9, 1.3) + vec2(7.0, clockRuns(WEATHER, 0.05)))), 1.0, smoothstep(6.0, 11.0, t)); got *= mix(0.72, 1.18, calm_); got += max(min(light * 1.25, vec3(0.20)) * 1.1 - 0.010, vec3(0.0)) * min(gRing, 1.0) * (0.25 + 1.2 * gBar) * (0.4 + 0.8 * HARD); got += min(light * 0.7 + vec3(0.058, 0.077, 0.088) * smoothstep(6.0, 13.0, t), vec3(0.30)) * pricks(at, p.xz, t) * (0.25 + 0.85 * calm_); }
            got += vec3(0.0150, 0.0210, 0.0245) * smoothstep(0.40, 0.85, vnoise(vec2(px.x * 150.0, clockRuns(WEATHER, 0.25)))) * smoothstep(0.30, 0.75, vnoise(vec2(px.x * 70.0 + 4.0, px.y * 14.0))) * (0.20 + 1.3 * gBar); }      // every slope finds the lit rain round some lamp, or the dark beside it
        float shade_ = 0.0; if (paved && p.z < 4.56) {      // the pole seen again in the water at its foot: dark, one edge cold, one warm
            vec2 f_ = vec2(-0.12, 4.5) - p.xz, go_ = normalize(w.xz + 1e-5); float al = dot(f_, go_), sd = go_.x * f_.y - go_.y * f_.x, soft_ = 0.008 + 0.035 * max(al, 0.0); if (al > 0.0) { shade_ = smoothstep(0.068 + soft_, 0.068 - soft_, abs(sd)) * smoothstep(2.1, 1.1, al); float torn_ = smoothstep(0.35, 0.65, vnoise(p.xz * vec2(30.0, 75.0) + vec2(0.0, clockRuns(WEATHER, 0.7)))); got += 3.2 * (0.25 + pool_) * torn_ * exp(-al * 1.6) * (vec3(0.42, 0.150, 0.030) * exp(-pow((sd - 0.060) / (0.6 * soft_ + 0.006), 2.0)) + vec3(0.050, 0.100, 0.150) * exp(-pow((sd + 0.062) / (0.6 * soft_ + 0.006), 2.0))); }
            c *= (1.0 - 0.72 * shade_ * (0.45 + 0.55 * pool_)) * (1.0 - 0.80 * exp(-dot(f_, f_) / 0.0150)); m *= 1.0 - 0.92 * shade_; { float near_ = 1.0 - 0.82 * exp(-dot(f_, f_) / 0.060); m *= near_; got *= mix(near_, 1.0, 0.45); } }
        if (paved) got += (1.0 - 0.92 * shade_) * halos(p, w) * fresnel(0.022, nv) * mix(1.5 * film + 2.6 * wet_ + 4.0 * pool_, 2.4, smoothstep(0.02, 0.4, runs)) * smoothstep(0.55, 0.93, n0.y);
        if (STANDING > 0.0) far = mix(far, 40.0, smoothstep(12.0, 20.0, far));      // what is far off in the water keeps to one level of the lamps, as the wall itself does (``breath``): a sliver of it by a lamp stood out as an upright strip
        c += (got + m * breath(p + w * min(far, 40.0), -w, vec4(1.0), vec4(1.0)) * fresnel(0.04, nv) * (paved ? (5.6 + 5.0 * wet_ + 4.0 * pool_) * mix(1.0, 0.42, smoothstep(3.6, 5.2, t)) : SHOWS + 0.9 * smoothstep(8.0, 18.0, t)) * (1.0 - 0.6 * b)) * clear(t) * street.a; gThrown = throws_;
    }
    if (street.a <= 0.0 && skin.w < 12.0 && dot(skin.xy, skin.xy) > 0.25) {      // stone in the road: its water goes up the face a little, leaves it wet and sinks back
        vec3 v = viewRay(px), p = u_street_eye.xyz + v * skin.w; vec3 shore = shoreAt(p.xz); if (p.y < 0.14 && abs(shore.x) < 0.10) {
            float base = STANDING > 0.0 ? 0.0 : roadHeight(p.xz + shore.yz * (0.03 - shore.x), 0.03), soft = 0.7 * skin.w / size.x / u_street_eye.w; vec2 up = heardUp(p.xz); float line_ = base + up.x * (0.55 + 0.9 * vnoise(vec2(dot(p.xz, vec2(17.0, 13.0)), 3.0 + clockRuns(WEATHER, 0.5)))), under = smoothstep(soft, -soft, p.y - line_) * smoothstep(0.0, 0.004, up.x), damp = smoothstep(0.010, -0.004, p.y - base - up.y) * smoothstep(0.0, 0.006, up.y);
            vec3 n = normalize(vec3(shore.y, 1.6, shore.z)), w = reflect(v, n), lit = min(halos(p, w), vec3(0.09)); c *= 1.0 - 0.45 * damp; c = mix(c, 0.50 * c + lit * fresnel(0.04, max(dot(n, -v), 0.05)) * (0.15 + 1.1 * vnoise(vec2(dot(p.xz, vec2(21.0, 17.0)), 70.0 * (p.y - line_) + clockRuns(WEATHER, 1.5)))), under);
            float bead = smoothstep(0.35, 0.75, vnoise(p.xz * 31.0 + clockRuns(WEATHER, 0.4))); c += (lit * 0.45 + vec3(0.010, 0.012, 0.013)) * exp(-pow((p.y - line_) / max(0.0035, soft), 2.0)) * (0.06 + 0.94 * bead) * smoothstep(0.002, 0.012, up.x) * (STANDING > 0.0 ? 0.25 : 1.0) * smoothstep(0.0, 1.5 * soft, up.x); }
    }
    if (RIMS > 0.0 && skin.w < 30.0) {      // wet edges: only an upper one, only where it looks to a lamp, and in beads; and the bright line of rain breaking where a thing stands in the water
        int one_ = max(1, int(round(size.y / 1080.0))); vec3 v = viewRay(px), p = u_street_eye.xyz + v * skin.w;
        if (street.a <= 0.0) {
            float ny = sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)); vec2 takes = edgesAt(p); ivec2 where; float rim = rimNear(at, one_, pair_, where);
            if (rim > 0.0) { vec4 edge_ = texelFetch(uSkin, where, 0), reachA = texelFetch(uReachA, where, 0); vec3 v = viewRay(px + vec2(where - at) / size.x), p = u_street_eye.xyz + v * edge_.w;
                vec3 n = normalize(vec3(edge_.x, sqrt(max(1.0 - dot(edge_.xy, edge_.xy), 0.0)) + 0.7, edge_.y)), sum = vec3(0.024, 0.033, 0.039);
                for (int i = 0; i < 4; ++i) { vec3 to = LAMP[i].at - p; float d = length(to); to /= d; sum += LIT(i) * PI * pow(LAMP[i].size / d, 2.0) * pow(max(dot(n, normalize(to - v)), 0.0), 3.0) * max(dot(n, to), 0.0) * max(reachA[i], 0.10); }
                vec3 q = beadsAlong(p) * mix(46.0, 20.0, smoothstep(5.0, 20.0, skin.w)); float many = smoothstep(0.42, 0.66, vnoise3(p * 2.9 + 7.0)), bead = pow(vnoise3(q + vec3(0.0, clockRuns(WEATHER, 0.3), 0.0)), 5.0) * 9.0 * many + 1.15 * pow(vnoise3(q * 1.5 + vec3(0.0, clockRuns(SECONDS, 2.6), 0.0)), 5.0) * u_water.y;
                vec3 shines = RIMS * bead * min(sum, vec3(0.40)); shines *= min(1.0, EDGE_MOST / max(max(shines.r, max(shines.g, shines.b)), 1e-4)); c += rim * shines * smoothstep(26.0, 10.0, edge_.w); }      // held near white: past it a slanting line has no greys left to climb by
            if (STANDING > 0.0 && ny < 0.5 && skin.w < 24.0 && p.x > -4.12 && length(p.xz - vec2(2.79, 7.42)) > 0.30) c += (min(lampsAt(p, v, reachA, reachB), vec3(0.22)) + vec3(0.010, 0.016, 0.019)) * (abs(p.x + 4.1) < 0.12 && skin.w < 12.0 && abs(v.x) > 0.02 ? 0.18 : 0.0) * trickles(u_street_eye.xyz + v * ((-4.1 - u_street_eye.x) / min(v.x, -0.02)), vec3(skin.x, ny, skin.y), skin.w / size.x / u_street_eye.w) * (0.35 + 0.65 * HARD) * smoothstep(24.0, 9.0, skin.w);
            if (ny > 0.75 && skin.w < 16.0 && p.y > 0.3 && takes.x > 0.05) { float bursts_ = sparks(vec2(at), skin.w, u_water.y, 1.0); if (bursts_ > 0.0) c += min(lampsAt(p, v, reachA, reachB), vec3(0.5)) * bursts_ * 1.1; }      // rain bursting on every flat top
        } else {
            float foot = 0.0; for (int i = 1; i <= 7; ++i) { ivec2 to = max(at - ivec2(0, i * one_), ivec2(0)); if (liveOf(texelFetch(uStreet, to, 0).a) <= 0.0 && texelFetch(uSkin, to, 0).w < skin.w * 1.10) { foot = float(i); break; } }
            if (foot > 0.0) {      // rain breaking where a thing stands in the water: a torn line, high here and gone there
                float x_ = skin.w < 6.5 ? 5.0 * px.x : dot(p.xz, vec2(0.83, 0.56)), clump = smoothstep(0.38, 0.72, vnoise(vec2(x_ * 5.1, 9.0 + clockRuns(WEATHER, 0.4)))), near_ = smoothstep(4.0, 7.5, skin.w), high = 0.5 + 4.5 * mix(0.20, 1.0, near_) * clump * pow(vnoise(vec2(x_ * 23.0, clockRuns(WEATHER, 1.7))), 2.0) * clamp(6.0 / skin.w, 0.4, 1.3), spark = smoothstep(0.42, 0.82, 0.6 * vnoise(vec2(x_ * 131.0, 0.5 * foot + clockRuns(WEATHER, 3.0))) + 0.4 * vnoise(vec2(x_ * 47.0, 0.35 * foot - clockRuns(WEATHER, 2.0))));
                c += (min(lampsAt(p, v, reachA, reachB), vec3(0.12)) + vec3(0.040, 0.053, 0.060)) * smoothstep(high + 1.2, high - 1.2, foot) * (0.02 + 1.2 * spark) * (mix(0.45, 0.05, near_) + mix(0.55, 0.95, near_) * clump) * mix(0.13 * (0.15 + 1.7 * pow(vnoise(vec2(x_ * 71.0, 3.0)), 2.0)), 1.0, near_) * smoothstep(26.0, 9.0, skin.w) * 1.2 * u_water.y; }
        }
    }
    if (skin.w < 40.0) {
        vec3 v = viewRay(px), p = u_street_eye.xyz + v * skin.w; vec2 edge = pavement(p.xz); float upright = dot(skin.xy, skin.xy);
        if (edge.x < 0.06 && edge.x > -1.9 && p.y > 0.02 && p.y < 0.20 && skin.w < 7.0) {      // every worn edge of the stone holds water, broken into beads that take the lamps and the sky
            float ny = sqrt(max(1.0 - upright, 0.0)), arris = smoothstep(0.985, 0.93, ny) * smoothstep(0.28, 0.55, ny); if (arris > 0.0) { vec3 q = p * vec3(74.0, 90.0, 74.0) * (edge.x < -0.08 ? 2.1 : 1.0); float bead = vnoise3(q + vec3(0.0, clockRuns(WEATHER, 0.25), 0.0)), many = smoothstep(0.40, 0.66, 0.65 * vnoise3(p * 4.3 + 4.0) + 0.35 * vnoise3(p * 13.0)); bead = pow(bead, 3.0) * 1.8 + 0.30 * pow(vnoise3(q * 2.3 + vec3(0.0, clockRuns(WEATHER, 0.575), 0.0)), 4.0);
                vec3 n = normalize(vec3(skin.x, ny, skin.y) + 0.55 * (vec3(vnoise3(q * 0.8 + 9.0), vnoise3(q * 0.8 + 19.0), vnoise3(q * 0.8 + 29.0)) - 0.5)), w = reflect(v, n); c += (halos(p, w) * 0.9 + vec3(0.050, 0.066, 0.078) * smoothstep(-0.1, 0.6, w.y)) * (fresnel(0.04, max(dot(n, -v), 0.02)) * 2.0 + 0.10) * bead * mix(mix(0.05, 0.62, smoothstep(0.46, 0.68, vnoise3(p * 6.0 + 14.0))), mix(0.05, 1.15, many), smoothstep(-0.10, -0.05, edge.x)) * arris * 2.6; } }
        if (upright < 0.55 && (STANDING <= 0.0 ? !throughWindow(u_street_eye.xyz, v, skin.w) : street.a > 0.0 || edgesAt(p).x > 0.05)) {      // the lamps are asked only where there is a spark or froth to light
            float spark_ = sparks(vec2(at), skin.w, u_water.y, edge.x < 0.0 ? 0.56 : 1.0), white_ = skin.w < 7.0 && p.y < 0.2 ? froth(p.xz) : 0.0; if (spark_ > 0.0 || white_ > 0.0) { vec3 light = lampsAt(p, v, reachA, reachB); if (spark_ > 0.0) c += light * spark_ * smoothstep(40.0, 14.0, skin.w) * (STANDING > 0.0 && street.a > 0.0 ? 0.5 * smoothstep(8.0, 14.0, skin.w) : 1.0) * (edge.x < 0.0 ? 2.6 * smoothstep(0.40, 0.66, vnoise(p.xz * 5.0 + 3.0)) + 16.0 * smoothstep(0.46, 0.10, length(p.xz - vec2(-0.12, 4.5))) : 1.6); if (white_ > 0.0) c = mix(c, mix(light, dot(light, vec3(0.33)) * vec3(0.9, 1.02, 1.1), 0.6) * 0.42, 0.55 * white_); } }
    }
    float away = min(skin.w, 60.0), haze = u_water.w; vec3 hangs = air(u_street_eye.xyz, viewRay(px), away);      // rain in the air: what is far pales, and every lamp has its glow in it
    if (haze > 0.0) {
        float thins = exp(-0.010 * u_pour.w * away); whole_own *= thins; c = c * thins + hangs * 0.75 * haze * vec3(1.0, 1.0, 0.9);
    }
    { vec3 v = viewRay(px), o = u_street_eye.xyz, gathered = shafts(o, v, skin.w), cones = gathered * CONES, lit = hangs * 0.26 * VEIL + cones; float grey = dot(lit, vec3(0.33)), cone_ = smoothstep(0.30, 0.72, dot(gathered, vec3(1.0)) * CONES / max(dot(lit, vec3(1.0)), 1e-5)) * smoothstep(0.012, 0.060, grey);
        rain = vec4(1.05 * mix(lit * vec3(1.0, 1.12, 1.5), grey * vec3(0.93, 1.0, 1.07), mix(0.97, 0.22, cone_)) + VEIL * (vec3(0.0006, 0.0007, 0.0008) + vec3(0.0024, 0.0025, 0.0025) * smoothstep(9.0, 3.0, skin.w)) + min(c, vec3(0.6)) * 0.30 + (STANDING > 0.0 ? vec3(0.0070, 0.0093, 0.0108) * smoothstep(34.0, 60.0, skin.w) : vec3(0.0)), 1.0);      // what a falling streak shows here (FALL_GLSL)
        c += rain.rgb * MIST * smoothstep(4.0, 19.0, skin.w) * max(min(HARD, 0.30) - u_water.y, 0.0);      // few drops leave as much light in the air as many do: what the streaks would have held hangs still
        // spray off the stones drifts through the near street too: low, in slow banks
        float t = min(skin.w, 9.0); vec3 p = o + v * t; vec2 q = p.xz * 0.55, blows = vec2(0.10, 0.03); float bank = smoothstep(0.30, 0.75, 0.6 * vnoise3(vec3(q + clockRuns(WEATHER, blows), clockRuns(WEATHER, 0.10) + p.y * 0.8)) + 0.4 * vnoise3(vec3(q * 2.6 + 7.0 + clockRuns(WEATHER, blows * 2.6), clockRuns(WEATHER, 0.17) + p.y * 1.9)));
        c += GREY * mix(vec3(0.0110, 0.0108, 0.0100), vec3(0.0085, 0.0135, 0.0170), smoothstep(-0.25, 0.35, px.x)) * (0.12 + 0.95 * bank) * exp(-1.1 * max(p.y, 0.0)) * (1.0 - exp(-0.22 * t)) * (0.35 + 0.65 * HARD) * smoothstep(0.0, 0.3, haze + 0.15) * smoothstep(60.0, 9.0, skin.w); }
    c += steam(u_street_eye.xyz, viewRay(px), min(skin.w, 60.0), vec2(at));
    float in_ = smoothstep(0.0, 1.0, done.w); colour = vec4(c * in_, 1.0 - whole_own * in_); rain = vec4(rain.rgb * in_, whole_own > 0.0 ? keptTint(tint_) : 1.0);      // the first picture of all fades in; no other ever goes
DEPTH}
""").replace("DEPTH}", "    colour.rgb = max(colour.rgb, vec3(0.0)); { float top = max(colour.r, max(colour.g, colour.b)); colour.rgb *= min(1.0, 60.0 / max(top, 60.0)); }      // a glint past what the image holds is no number to an upscaler: a black speck\n}" if small else "}")
    for old, new in _SMALL if small else ():
        if text.count(old) != 1:
            raise ValueError(f"the water's text has {old!r} {text.count(old)} times")
        text = text.replace(old, new)
    return text


def motion_text() -> str:
    """What an upscaler reads of the small picture, pixel by pixel whatever rate that was shaded at. How far each place of the
    kept street moved since the last frame, in the small picture's pixels, rows down (the street stands still: it is the view's
    own motion, and none while nobody turns it); its depth; and its light. Of a pair shaded as one, what is dry and near gets
    its own light for that of the place in their middle, as ``concrete_liquid`` does it at the card's size, so that a thin
    bright line keeps its slant; a pixel beyond an edge that runs through its pair takes the next pair's; and all else lies on
    the curve between the pairs, or their sides stood in columns."""
    before = VIEW_GLSL.replace("u_street_", "prev_u_street_")
    for name in ("viewTip", "viewRay", "viewPlace"):
        before = before.replace(name, f"{name}Before")
    return ("#version 440\nlayout(location = 0) in vec2 v_uv;\nlayout(location = 0) out vec4 moved;\nlayout(location = 1) out vec4 lit;\n"
            "layout(std140, binding = 0) uniform ConcreteMotion { " + VIEW_MEMBERS + " vec4 prev_u_street_eye; vec4 prev_u_street_aim; mat4 u_street_lens; vec2 u_target_px; vec2 u_upscale_jitter; };\n"
            "layout(binding = 1) uniform sampler2D uSkin;\nlayout(binding = 2) uniform sampler2D uWet;\nlayout(binding = 3) uniform sampler2D uStreet;\nlayout(binding = 4) uniform sampler2D uRain;\n" + SHOWN_GLSL + LIVE_GLSL + TINT_GLSL + _SEEN + VIEW_GLSL + before + """
// Water on flat ground never shows the same glint twice: what an upscaler kept of it washed the rings out and dulled the
// sparkle. So it is said to come from outside the picture, and each frame's is its own. Not beside an edge, which is smoothed
// over frames from both its sides.
bool openWater(ivec2 at) {
    int steep = 0;      // an edge is a line and meets many of these; a stone in the road meets a few, and is the water's
    for (int i = 0; i < 25; ++i) {      // seven pixels to each side: FSR takes the motion of what is beside a pixel for its own
        ivec2 to = clamp(at + (ivec2(i % 5, i / 5) - 2) * 7 / 2, ivec2(0), ivec2(u_street_size.xy) - 1); vec4 skin = texelFetch(uSkin, to, 0);
        if (dot(skin.xy, skin.xy) > 0.10 || skin.w > 30.0) ++steep;
    }
    return steep < 4;
}
// ``its``: the light of the pair the pixel ``to`` belongs to; ``wide``: a pixel's share of the picture's width.
vec3 apart(ivec2 to, ivec2 own_, float far_, vec4 its, float wide) {
    int side = (to.x & 1) == 0 ? -1 : 1, last = int(u_target_px.x) - 1; ivec2 at = to, end_ = ivec2(u_street_size.xy) - 1;
    ivec2 place = clamp(ivec2(shownAt(v_uv - vec2(0.5 * float(side) * wide, 0.0)) * u_street_size.xy), ivec2(0), end_), beside = clamp(ivec2(shownAt(v_uv + vec2(1.5 * float(side) * wide, 0.0)) * u_street_size.xy), ivec2(0), end_);
    vec4 next = texelFetch(uWet, ivec2(clamp(to.x + side, 0, last), to.y), 0); float same = 0.04 * far_; bool here = abs(texelFetch(uSkin, place, 0).w - far_) < same, there = abs(texelFetch(uSkin, beside, 0).w - far_) < same;
    if (!here && there) { its = next; place = beside; at.x = clamp(to.x + side, 0, last); }
    if (its.a < 1.0 && far_ < 16.0) { vec4 mine = texelFetch(uStreet, own_, 0); if (liveOf(mine.a) <= 0.0) return max(its.rgb + (1.0 - its.a) * tintOf(texelFetch(uRain, at, 0).a) * (mine.rgb - texelFetch(uStreet, place, 0).rgb), vec3(0.0)); }
    if (!here || !there) return its.rgb;
    vec3 a = seen(texelFetch(uWet, ivec2(clamp(to.x - 2 * side, 0, last), to.y), 0).rgb), b = seen(its.rgb), c = seen(next.rgb), d = seen(texelFetch(uWet, ivec2(clamp(to.x + 3 * side, 0, last), to.y), 0).rgb);
    return unseen(clamp(-0.0703 * a + 0.8672 * b + 0.2266 * c - 0.0235 * d, min(b, c), max(b, c)));      // a quarter of the way from this pair's middle to the next one's
}
void main() {
    vec2 size = u_street_size.xy, uv = shownAt(v_uv), px = (uv * size - 0.5 * size) / size.x; ivec2 to = ivec2(gl_FragCoord.xy), own_ = ivec2(uv * size); vec4 skin = texelFetch(uSkin, own_, 0);
    lit = texelFetch(uWet, to, 0); gl_FragDepth = depthOf(skin.w * dot(viewRay(px), viewRay(vec2(0.0)))); float wide = dFdx(v_uv.x);
    if (lit.a != 1.0) lit = vec4(apart(to, own_, skin.w, lit, wide), 1.0);
    if (openWater(own_)) { moved = vec4(4.0 * u_target_px, 0.0, u_street_lens[3][3]); return; }
    vec3 at = u_street_eye.xyz + viewRay(px) * skin.w - prev_u_street_eye.xyz;
    moved = vec4((viewPlaceBefore(at) * size.x / size + 0.5 - uv) * u_target_px, 0.0, u_street_lens[3][3]);      // its last number is 0: the lens is read by the core
}
""")


def open_text() -> str:
    """Open water at the card's size, laid over what an upscaler made of it. It has no history there (``motion_text``), so
    both only enlarge, and their filters turn a glint of one bright pixel into a round bead (FSR) or a dim one (DLSS). Here
    the small picture is enlarged as it will be seen, not as light, and never past the pixels it lies between. It replaces,
    not blends: FSR leaves a pixel here and there that is no number, which a blend keeps. Round the card, where its target
    goes on to a whole step and no upscaler writes, it lays the picture's edge: the glow reads there, and with nothing in
    it the first rows of the picture lost some of theirs."""
    return """#version 440
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
layout(std140, binding = 0) uniform ConcreteOpen { vec2 u_target_px; vec2 u_upscale_jitter; };
layout(binding = 1) uniform sampler2D uWet;
layout(binding = 2) uniform sampler2D uMotion;
""" + SHOWN_GLSL + _SEEN + """
vec4 cubic(float t) { float u = t * t, v = u * t; return vec4(-0.5 * v + u - 0.5 * t, 1.5 * v - 2.5 * u + 1.0, -1.5 * v + 2.0 * u + 0.5 * t, 0.5 * v - 0.5 * u); }
void main() {
    vec2 small = vec2(textureSize(uWet, 0));
    if (textureLod(uMotion, v_uv, 0.0).x < 2.0 * u_target_px.x) {
        if (v_uv == clamp(v_uv, vec2(0.0), vec2(1.0))) discard;      // the upscaler's own
        colour = textureLod(uWet, v_uv, 0.0); return;
    }
    vec2 at = (2.0 * v_uv - shownAt(v_uv)) * small - 0.5, part = fract(at); ivec2 from = ivec2(floor(at)), last = ivec2(small) - 1;
    vec4 across = cubic(part.x), down = cubic(part.y); vec3 sum = vec3(0.0), low = vec3(1e9), high = vec3(0.0);
    for (int y = 0; y < 4; ++y) for (int x = 0; x < 4; ++x) {
        vec3 c = seen(texelFetch(uWet, clamp(from + ivec2(x, y) - 1, ivec2(0), last), 0).rgb); sum += c * across[x] * down[y];
        if ((x == 1 || x == 2) && (y == 1 || y == 2)) { low = min(low, c); high = max(high, c); }
    }
    colour = vec4(unseen(clamp(sum, low, high)), 1.0);
}
"""


def show_text() -> str:
    """The light as a picture: its glow in, one curve for all three colours (a curve a colour turns bright amber green),
    dithered, because most of a night is dark."""
    return """#version 440
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
layout(std140, binding = 0) uniform ConcreteShow { vec4 u_show; };      // exposure, glow
layout(binding = 1) uniform sampler2D uLight;
layout(binding = 2) uniform sampler2D uGlow;
vec3 curve(vec3 v) { return clamp((v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14), 0.0, 1.0); }
void main() {
    ivec2 at = ivec2(gl_FragCoord.xy);      // the light's own texel: a target may be larger than what it shows
    vec3 x = (max(texelFetch(uLight, at, 0).rgb, 0.0) + textureLod(uGlow, gl_FragCoord.xy / vec2(textureSize(uLight, 0)), 0.0).rgb * u_show.y) * u_show.x;
    float deep = max(max(x.r, max(x.g, x.b)), 1e-6); x *= deep / (deep + 0.0052);      // a toe: what is nearly dark is dark, its colour kept
    { float grey = dot(x, vec3(0.30, 0.55, 0.15)); x = max(grey + (x - grey) * mix(1.34, 1.02, smoothstep(0.06, 0.55, grey)), 0.0); }      // wet air greys what it hangs before; the lamps' own colour back
    float top = max(max(x.r, max(x.g, x.b)), 1e-6); vec3 kept = x / top * curve(vec3(top)).x;
    kept += (1.0 - kept) * pow(clamp((top - 2.2) / 14.0, 0.0, 1.0), 0.7); x = mix(kept, curve(x), 0.18);
    x = mix(1.055 * pow(max(x, 0.0), vec3(1.0 / 2.4)) - 0.055, x * 12.92, vec3(lessThan(x, vec3(0.0031308))));
    float grain = fract(52.9829189 * fract(dot(vec2(at) + 0.5, vec2(0.06711056, 0.00583715))));
    colour = vec4(x + (grain - 0.5) / 255.0, 1.0);
}
"""


__all__ = ["BREATH_GLSL", "CLOCKS_GLSL", "FALL_GLSL", "PLACES_GLSL", "RINGS_GLSL", "SAMPLERS", "STRIKES", "TINT_GLSL", "WATER_MEMBERS", "lens", "motion_text",
           "open_text", "show_text", "water_text"]
