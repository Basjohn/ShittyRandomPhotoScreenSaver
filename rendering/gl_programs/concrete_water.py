"""The water of Concrete Rain, drawn every frame over the kept street (``concrete_street``; step 3b of
``Docs/Tasks/Design/Concrete_Rain.md``): the mirror part of the wet ground, which the kept light leaves out. Each lamp is weighed by
itself over the water's slope, everything else read from the picture under the road where that slope looks. At rest it is
the marched street's own mirror."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import LAMPS, MIRROR_WIDER, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS

#: The music's heavy drops: world x and z, how strong (0 none), seconds old.
STRIKES = 32
#: The voice's waves: seconds old, how strong (0 none), a number of its own, 0.
WAVES = 8
SAMPLERS = ("uStreet", "uSkin", "uReachA", "uReachB", "uMirror", "uProgress")
#: Water: the clock, how hard it rains, how stirred it is, how much haze hangs in the street. Pour: how much the pipe gives, how much steam
#: the grate, how much brighter the falling rain glitters. Levels: each lamp's.
WATER_MEMBERS = f"vec4 u_water; vec4 u_pour; vec4 u_lamp_light[{LAMPS}]; vec4 u_strikes[{STRIKES}]; vec4 u_waves[{WAVES}];"
PLACES_GLSL = """
// The pipe's water: where it leaves the lip and which way, where it lands, over the kerb, along the gutter, into the grate.
const vec3 LIP = vec3(-0.436, 0.31, 2.871), LIP_WAY = vec3(0.627, -0.545, -0.556), GRATE = vec3(1.257, -0.04, 2.175);
const vec2 RUN[4] = vec2[4](vec2(-0.36, 2.80), vec2(0.865, 2.488), vec2(1.053, 2.404), vec2(1.12, 2.22));
"""
BREATH_GLSL = """
// The kept light holds every lamp at its full strength; this is what it becomes at the lamps' levels, each weighed by how
// much of the light here is its own. Light that came round a corner follows the lamps nearby.
vec3 breath(vec3 p, vec3 n, vec4 ra, vec4 rb) {
    vec3 full = vec3(1e-6), now = vec3(1e-6);
    for (int i = 0; i < LAMPS; ++i) { vec3 to = LAMP[i].at - p; float d2 = dot(to, to); vec3 one = LAMP[i].light * (LAMP[i].size * LAMP[i].size / d2) * ((i < 4 ? ra[i] : rb[i - 4]) * max(dot(n, to) / sqrt(d2), 0.1) + 0.03); full += one; now += one * u_lamp_light[i].xyz; }
    return now / full;
}
"""
RINGS_GLSL = PLACES_GLSL + """
// The road is not flat: long low swells and dips under the water, which bend and break a column however far off it lies.
vec3 uneven(vec2 p, float px) {
    vec3 s = vec3(0.0); float len = 1.7, a = 0.016;
    for (int i = 0; i < 5; ++i) { vec2 q = p / len + float(i) * 17.3; float h = 0.12, o = vnoise(q); vec2 g = vec2(vnoise(q + vec2(h, 0.0)) - o, vnoise(q + vec2(0.0, h)) - o) / h; float seen = 1.0 - smoothstep(0.35, 0.9, px / len);
        s += vec3(g * a * seen, 0.10 * a * a * (1.0 - seen * seen)); len *= 0.52; a *= 1.12; }
    return s;
}
// Each gives the water's slope and, third, how much slope it holds that is finer than a pixel: that part roughens the mirror.
// A drop's rings: waves let go at one point, the short ones ahead; at q, `age` seconds after.
vec3 ring(vec2 q, float age, float size, float px) {
    float turn_ = atan(q.y, q.x), r = length(q) * (1.0 + 0.05 * sin(turn_ * 3.0 + size * 90.0) + 0.03 * sin(turn_ * 5.0 - size * 40.0)), speed = 0.26 + 0.6 * size, front = speed * age, wide = 0.012 + 0.10 * front;
    float behind = front - r; if (behind < -0.02 || behind > 0.05 + 0.75 * front) return vec3(0.0);
    float len = 0.020 + 0.050 * size + 0.030 * front, k = 2.0 * PI / len;
    float seen = 1.0 - smoothstep(0.08, 0.24, px / len);
    float shape = smoothstep(-0.006, 0.006, behind) * exp(-behind / (0.22 * front + 0.010));
    float high = size * 1.35 * exp(-age * 2.4) * smoothstep(0.0, 0.03, age) / sqrt(1.0 + r * 22.0);
    high *= shape; return vec3(q / max(r, 1e-4) * cos(k * behind) * high * seen, 0.0);
}
vec3 rainSlope(vec2 p, float px) {
    vec3 s = vec3(0.0);
    for (int layer = 0; layer < 3; ++layer) {
        float cell = layer == 0 ? 0.36 : layer == 1 ? 0.21 : 0.13, period = layer == 0 ? 1.15 : layer == 1 ? 0.80 : 0.55; vec2 g = p / cell + float(layer) * 0.37; ivec2 c = ivec2(floor(g));
        for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) {
            ivec2 at = c + ivec2(x, y); vec3 h = h3(ivec3(at, 90 + layer)); float turn = u_water.x / period + h.z, n = floor(turn), age = (turn - n) * period;
            vec3 d = h3(ivec3(at, int(n) * 3 + 200 + layer)); if (d.z > u_water.y) continue;
            s += ring((g - vec2(at) - 0.1 - 0.8 * d.xy) * cell, age, (layer == 0 ? 0.30 : layer == 1 ? 0.20 : 0.13) * (0.35 + 0.65 * d.z / max(u_water.y, 1e-3)), px);
        }
    }
    s.z += 0.0011 * u_water.y * smoothstep(0.004, 0.02, px); return s;      // the ones too fine to draw, all alike
}
// Where the pipe's water goes: down on the slabs, over the kerb, along the gutter into the grate. Waves that run with it.
vec3 runSlope(vec2 p, float px) {
    if (u_pour.x <= 0.0 || dot(p - RUN[0], p - RUN[0]) > 16.0) return vec3(0.0);
    vec3 s = vec3(0.0); float gone = 0.0;
    for (int i = 0; i < 3; ++i) {
        vec2 a = RUN[i], b = RUN[i + 1] - a; float far = length(b), t = clamp(dot(p - a, b) / (far * far), 0.0, 1.0); b /= far; vec2 off = p - a - b * t * far, side = vec2(-b.y, b.x);
        float wide = (i == 0 ? 0.13 : 0.10) * (0.6 + 0.7 * min(u_pour.x, 1.3)), in_ = exp(-dot(off, off) / (wide * wide)) * smoothstep(0.02, 0.2, u_pour.x), along = gone + t * far, cross_ = dot(off, side);
        for (int k = 0; k < 3; ++k) {
            float len = k == 0 ? 0.085 : k == 1 ? 0.047 : 0.026, w = 2.0 * PI / len, seen = 1.0 - smoothstep(0.15, 0.4, px / len), lean = (float(k) - 1.0) * 0.55; vec2 d = normalize(b + side * lean);
            float high = in_ * (k == 0 ? 0.10 : 0.085) * (0.4 + 0.6 * vnoise(vec2(along * 9.0 - u_water.x * 4.0, cross_ * 14.0 + float(k) * 5.0)));
            s += vec3(d * high * seen * cos(w * (along + lean * cross_ - u_water.x * (0.34 + 0.1 * float(k))) + 4.0 * vnoise(p * 11.0 + float(k))), 0.25 * high * high * (1.0 - seen * seen));
        }
        gone += far;
    }
    return s;
}
vec3 strikeSlope(vec2 p, float px) {
    vec3 s = vec3(0.0);
    for (int i = 0; i < STRIKES; ++i) { vec4 one = u_strikes[i]; if (one.z <= 0.0) continue; vec2 q = p - one.xy; float r2 = dot(q, q); if (r2 < 1.4) s += ring(q, one.w, 0.45 * one.z, px);
        // A heavy one also sends a swell over the whole road, which no eye has to look for.
        float heavy = smoothstep(0.35, 1.0, one.z), r = sqrt(r2) * (1.0 + 0.10 * (vnoise(p * 0.9 + one.xy) - 0.5)), front = 0.10 + 5.2 * one.w / (1.0 + 0.9 * one.w), wide = 0.07 + 0.075 * front, x = (r - front) / wide; if (heavy <= 0.0 || abs(x) > 3.5) continue;
        float high = heavy * 0.17 * smoothstep(0.0, 0.03, one.w) * exp(-2.3 * one.w) * exp(-0.6 * x * x), seen = 1.0 - smoothstep(0.3, 1.2, px / wide);
        s += vec3(q / max(r, 1e-3) * high * cos(2.4 * x) * seen, 0.25 * high * high * (1.0 - seen * seen)); }
    return s;
}
// What is finer than a pixel still glints: each small patch of water, about a pixel's own, leans by as much as those waves
// would have it, now this way, now that. Patches keep their place on the road, so nothing swims.
vec2 glint(vec2 p, float px, float slope2) {
    float level = log2(max(px, 1e-4) * 1.5), o = floor(level), part = level - o; vec2 s = vec2(0.0), side = vec2(cos(u_street_aim.x), -sin(u_street_aim.x)), q = vec2(dot(p, side), dot(p, vec2(-side.y, side.x)));
    for (int i = 0; i < 2; ++i) {
        vec2 g = q / (exp2(o + float(i)) * vec2(0.45, 1.0)); g.y += 1.5 * vnoise(vec2(g.x * 0.31, floor(g.y * 0.25) + 40.0)); int row = int(floor(g.y)); g.x += 9.0 * h3(ivec3(row, 7, i)).x; vec3 h = h3(ivec3(int(floor(g.x)), row, 300 + int(o) + i));      // no two rows in step: a grid would show against the pixels'
        s += (h.xy - 0.5) * 3.4 * cos(6.2832 * h.z * 9.0 + u_water.x * (2.5 + 7.0 * h.z)) * sqrt(i == 0 ? 1.0 - part : part);
    }
    return s * sqrt(slope2);
}
// The voice: a wave a syllable, born among the far columns and running to the eye, so that every column bends as it passes.
vec3 voiceSlope(vec2 p, float px) {
    vec3 s = vec3(0.0); vec2 q = p - u_street_eye.xz; float far = length(q); q /= max(far, 1e-3);
    for (int i = 0; i < WAVES; ++i) {
        vec4 one = u_waves[i]; if (one.y <= 0.0) continue;
        float front = (0.8 + 7.6 * exp(-1.7 * one.x)) * (1.0 + 0.16 * (vnoise(p * 0.55 + one.z * 7.0) - 0.5)), wide = 0.08 + 0.105 * front, x = (far - front) / wide; if (abs(x) > 3.2) continue;
        float high = one.y * 0.21 * smoothstep(1.7, 0.9, one.x) * smoothstep(0.0, 0.03, one.x) * exp(-0.5 * x * x), seen = 1.0 - smoothstep(0.3, 1.2, px / wide);
        s += vec3(q * high * cos(4.2 * x) * seen, 0.25 * high * high * (1.0 - seen * seen));
    }
    return s;
}
vec3 shiver(vec2 p, float px) {     // the water's skin under wind and drizzle: waves of every length from every side, each in patches of its own
    vec3 s = vec3(0.0); float len = 0.55, a = 0.0085;
    for (int i = 0; i < 8; ++i) { float th = float(i) * 2.399 + 0.6 + 1.1 * (vnoise(p * 0.7 / len + float(i) * 5.0) - 0.5); vec2 d = vec2(cos(th), sin(th)); float k = 2.0 * PI / len, w = sqrt(9.81 * k + 7.3e-5 * k * k * k), patch_ = smoothstep(0.25, 0.75, vnoise(p * 0.45 / len + float(i) * 3.7 + 0.1 * u_water.x));
        float seen = 1.0 - smoothstep(0.2, 0.5, px / len), high = a * patch_;
        s += vec3(d * high * seen * cos(dot(p, d) * k - w * u_water.x * 0.6 + float(i) * 1.7 + 5.0 * vnoise(p * 0.8 / len + float(i))), 0.5 * high * high * (1.0 - seen * seen)); len *= 0.66; a *= i < 4 ? 1.02 : 0.84; }
    return s * vec3(vec2(u_water.z), u_water.z * u_water.z);
}
// Steam from the grate: a leaning plume marched where the eye crosses it, seen by the lamps behind it.
vec3 steam(vec3 o, vec3 v, float far, vec2 pixel) {
    if (u_pour.y <= 0.0) return vec3(0.0);
    vec2 q = o.xz - GRATE.xz - vec2(0.12, 0.05); float a = max(dot(v.xz, v.xz), 1e-4), b = dot(q, v.xz), hit = b * b - a * (dot(q, q) - 0.55); if (hit <= 0.0) return vec3(0.0);
    hit = sqrt(hit); float t0 = max((-b - hit) / a, 0.05), t1 = min((-b + hit) / a, far); if (t1 <= t0) return vec3(0.0);
    float sum = 0.0, step_ = (t1 - t0) / 14.0, t = t0 + step_ * fract(52.9829189 * fract(dot(pixel, vec2(0.06711056, 0.00583715))));
    for (int i = 0; i < 14; ++i, t += step_) {
        vec3 p = o + v * t - GRATE; float h = p.y; if (h < 0.0 || h > 1.7) continue;
        p.xz -= vec2(0.16, 0.06) * h * h + 0.09 * h * vec2(sin(3.0 * h - 1.1 * u_water.x), cos(2.3 * h - 0.9 * u_water.x)); float wide = 0.17 + 0.20 * h, r = dot(p.xz, p.xz) / (wide * wide); if (r > 5.0) continue;
        vec3 n = vec3(p.x, h - 0.42 * u_water.x, p.z); float d = 0.6 * vnoise3(n * 4.0) + 0.3 * vnoise3(n * 9.0 + 3.0) + 0.1 * vnoise3(n * 21.0);
        sum += exp(-r) * smoothstep(0.50, 0.72, d) * smoothstep(0.0, 0.12, h) * exp(-1.5 * h) * step_;
    }
    vec3 light = vec3(0.004, 0.006, 0.010), p = GRATE + vec3(0.1, 0.4, 0.0);
    for (int i = 0; i < LAMPS; ++i) { vec3 to = LAMP[i].at - p; float d = length(to), c = max(dot(to / d, v), 0.0); light += LIT(i) * PI * pow(LAMP[i].size / d, 2.0) * (0.02 + 0.6 * pow(c, 8.0)); }
    return light * sum * u_pour.y * 1.6;
}
"""


def water_text() -> str:
    """The fragment of the one full pass: the scene's light in linear HDR."""
    return ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\nlayout(location = 0) in vec2 v_uv;\nlayout(location = 0) out vec4 colour;\n"
            "layout(std140, binding = 0) uniform ConcreteWater { " + VIEW_MEMBERS + " " + WATER_MEMBERS + " };\n"
            + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS))
            + f"const int STRIKES = {STRIKES}, WAVES = {WAVES};\nconst float WIDER = {MIRROR_WIDER!r};\n" + VIEW_GLSL + STREET_GLSL + BREATH_GLSL + RINGS_GLSL + """
// The kept light of a place; while it has few samples, shared with neighbours on the same thing.
void kept(ivec2 at, vec4 skin, float young, out vec4 street, out vec4 ra, out vec4 rb) {
    street = texelFetch(uStreet, at, 0); ra = texelFetch(uReachA, at, 0); rb = texelFetch(uReachB, at, 0);
    if (young <= 0.0) return;
    float all = 1.0; ivec2 most = ivec2(u_street_size.xy) - 1;
    for (int y = -2; y <= 2; ++y) for (int x = -2; x <= 2; ++x) {
        if (x == 0 && y == 0) continue;
        ivec2 to = clamp(at + ivec2(x, y) * 2, ivec2(0), most); vec4 other = texelFetch(uSkin, to, 0);
        float w = young * exp(-0.22 * float(x * x + y * y)) * max(1.0 - 40.0 * abs(other.w - skin.w) / skin.w, 0.0) * max(1.0 - 6.0 * length(other.xy - skin.xy), 0.0);
        street += w * texelFetch(uStreet, to, 0); ra += w * texelFetch(uReachA, to, 0); rb += w * texelFetch(uReachB, to, 0); all += w;
    }
    street /= all; ra /= all; rb /= all;
}
void main() {
    vec2 size = u_street_size.xy; ivec2 at = ivec2(v_uv * size); vec2 px = (v_uv * size - 0.5 * size) / size.x, shape = vec2(1.0, size.x / size.y);
    vec4 skin = texelFetch(uSkin, at, 0), street, reachA, reachB;
    int rows = int(u_street_plan.y), bands = (int(size.y) + rows - 1) / rows; float turns = texelFetch(uProgress, ivec2(0), 0).y / float(bands);
    kept(at, skin, 1.0 - smoothstep(16.0, 48.0, turns), street, reachA, reachB); vec3 c = street.rgb;
    if (skin.w < 79.0) c *= breath(u_street_eye.xyz + viewRay(px) * skin.w, vec3(skin.x, sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)), skin.y), reachA, reachB);
    if (street.a > 0.0 && skin.w < 79.0) {
        vec4 ra = reachA, rb = reachB; float t = skin.w;
        vec3 v = viewRay(px), eye = u_street_eye.xyz, p = eye + v * t;
        float foot = t / size.x / u_street_eye.w, fine = mix(foot, foot / max(-v.y, 0.03), 0.8), film = skin.z;
        float deep = mix(0.25, 1.0, film); vec3 water = (rainSlope(p.xz, fine) + runSlope(p.xz, fine) + strikeSlope(p.xz, fine) + voiceSlope(p.xz, fine) + shiver(p.xz, fine) + uneven(p.xz, fine) * vec3(0.75 + 0.45 * u_water.zz, 1.0)) * vec3(vec2(deep), deep * deep);
        water.z += 0.0003 * deep * deep * smoothstep(0.004, 0.03, fine); float whole_ = water.z, glints = mix(0.65, 0.30, smoothstep(0.015, 0.07, fine)); vec2 calm = water.xy; water.xy += glint(p.xz, fine, 1.15 * glints * water.z); water.z *= 1.0 - glints;
        vec3 n0 = vec3(skin.x, sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)), skin.y), n = normalize(mix(n0, vec3(0, 1, 0), 0.86 * film) - vec3(water.x, 0.0, water.y));
        if (dot(n, v) > -0.02) n = normalize(n - v * (dot(n, v) + 0.02));
        // The lamps are seen in the glints (a), everything else in what the glints add up to (b).
        float a = mix(0.19, 0.095, film); float b = sqrt(max(a * a * a * a, 0.000036) + 2.0 * whole_); a = sqrt(max(a * a * a * a, 0.000036) + 2.0 * water.z); float nv = max(dot(n, -v), 0.02);
        vec3 got = vec3(0.0);
        for (int i = 0; i < LAMPS; ++i) {
            float reach = i < 4 ? ra[i] : rb[i - 4]; vec3 to = LAMP[i].at - p; float far = length(to); to /= far;
            float nl = dot(n, to); if (nl <= 0.0 || reach <= 0.0) continue;
            float wide = min(a + 0.5 * LAMP[i].size / far, 1.0); vec3 h = normalize(to - v);
            got += LIT(i) * PI * pow(LAMP[i].size / far, 2.0) * clear(far) * ggx(max(dot(n, h), 0.0), wide) * smith(nv, nl, a)
                 * fresnel(0.04, max(dot(h, to), 0.0)) * nl * reach;
        }
        n = normalize(mix(n0, vec3(0, 1, 0), 0.86 * film) - vec3(calm.x, 0.0, calm.y)); if (dot(n, v) > -0.02) n = normalize(n - v * (dot(n, v) + 0.02)); nv = max(dot(n, -v), 0.02);
        vec3 w = reflect(v, n); w.y = abs(w.y);      // everything else: the picture under the road, where this slope looks
        float far = textureLod(uMirror, px / WIDER * shape + 0.5, 0.0).a; vec3 seen = p + w * far - eye * vec3(1.0, -1.0, 1.0); seen.y = -seen.y;
        vec2 to = viewPlace(seen) / WIDER * shape + 0.5; vec3 m = vec3(0.0);
        for (int i = -2; i <= 2; ++i) for (int j = -1; j <= 1; ++j) m += textureLod(uMirror, to + vec2(0.30 * float(j), 0.62 * float(i)) * b, 0.0).rgb * (i == 0 ? 0.30 : abs(i) == 1 ? 0.22 : 0.13) * (j == 0 ? 0.5 : 0.25);
        c += (got + m * breath(p + w * min(far, 40.0), -w, vec4(1.0), vec4(1.0)) * fresnel(0.04, nv) * (1.0 - 0.6 * b)) * clear(t) * street.a;
    }
    float away = min(skin.w, 60.0), haze = u_water.w;      // rain in the air: what is far pales, and every lamp has its glow in it
    if (haze > 0.0) {
        vec3 v = viewRay(px); c = c * exp(-0.010 * haze * away) + air(u_street_eye.xyz, v, away) * 0.75 * haze * vec3(1.0, 1.0, 0.9);
    }
    c += steam(u_street_eye.xyz, viewRay(px), min(skin.w, 60.0), vec2(at));
    colour = vec4(c * smoothstep(1.0, 4.0, turns), 1.0);
}
""")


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
    float top = max(max(x.r, max(x.g, x.b)), 1e-6); vec3 kept = x / top * curve(vec3(top)).x;
    kept += (1.0 - kept) * pow(clamp((top - 2.2) / 14.0, 0.0, 1.0), 0.7); x = mix(kept, curve(x), 0.35);
    x = mix(1.055 * pow(max(x, 0.0), vec3(1.0 / 2.4)) - 0.055, x * 12.92, vec3(lessThan(x, vec3(0.0031308))));
    float grain = fract(52.9829189 * fract(dot(vec2(at) + 0.5, vec2(0.06711056, 0.00583715))));
    colour = vec4(x + (grain - 0.5) / 255.0, 1.0);
}
"""


__all__ = ["BREATH_GLSL", "PLACES_GLSL", "RINGS_GLSL", "SAMPLERS", "STRIKES", "WATER_MEMBERS", "show_text", "water_text"]
