"""The water of Concrete Rain that has a body: what the pipe pours with its foam, and what a hit throws up. Marched every
frame over the water (``concrete_water``), each inside a small ball of its own, so a pixel that sees none pays a few tests.

A hit's splash is a bowl of water that opens, leans, tears and sinks, no two of one shape: some stay low, some throw one
side, some send up a column from the middle; its rim is round and carries drops (operator, 22 Dec: varied, not spiky)."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_water import BREATH_GLSL, PLACES_GLSL, STRIKES, WATER_MEMBERS

SAMPLERS = ("uSkin", "uStreet", "uReachA", "uReachB")

_BODIES = """
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
float gAmount, gSpeed, gLast, gLeft, gSide, gWhite; vec2 gOut, gFoot; bool gFoam;
// The jet: ropes of water thrown from the lip, each winding round the others, thinning and parting as they fall; all of it
// moves with the water that left together.
float jet(vec3 p) {
    vec2 q = p.xz - LIP.xz; float a = dot(q, gOut) + 0.03, side = q.x * gOut.y - q.y * gOut.x, flat_ = 0.838 * gSpeed, t = clamp((a - 0.03) / flat_, 0.0, gLast + 0.03), down = 0.545 * gSpeed + 9.81 * t, fast = length(vec2(flat_, down));
    float low = p.y - (LIP.y - 0.035 - 0.545 * gSpeed * t - 4.905 * t * t) - 0.65 * min(a - 0.03, 0.0) * -1.0, off = low * flat_ / fast, left = u_water.x - t, grow = clamp(t / gLast, 0.0, 1.0), much = sqrt(clamp(gAmount, 0.15, 1.5)); gLeft = left; gSide = side;
    float wide = mix(0.050, 0.078, grow) * much, thick = mix(0.030, 0.012, grow) * much, d = (length(vec2(side / wide, off / thick)) - 1.0) * thick * 0.7;
    for (int k = 0; k < 6; ++k) {
        float own = float(k), turn_ = own * 2.1 + left * 19.0 + 1.5 * vnoise(vec2(left * 9.0, own * 7.0)), swell = vnoise(vec2(left * 23.0, own * 5.0 + 3.0));
        vec2 c = vec2((fract(own * 0.618) - 0.5) * 1.7 * wide + sin(turn_) * mix(0.004, 0.022, grow), cos(turn_ * 1.3) * mix(0.012, 0.018, grow)) * vec2(1.0, much); d = smin(d, length(vec2(side, off) - c) - mix(0.017, 0.0085, grow) * mix(0.55, 1.35, swell) * much, 0.010); }
    float torn = smoothstep(0.45, 1.0, grow) * smoothstep(0.52, 0.74, vnoise(vec2(side * 60.0, left * 15.0))); d += 0.012 * torn + 0.0035 * (vnoise(vec2(side * 210.0, left * 13.0)) - 0.5) * smoothstep(0.0, 0.3, grow);
    return max(d * 0.75, -a);
}
// Where it lands: a low sheet of churned white water, always running outward and always new. How high it stands at q.
float churn(vec2 q) {
    float along = clamp(dot(q, gOut), 0.0, 0.11 * min(gAmount, 1.4)); vec2 far = q - gOut * along; float r2 = dot(far, far), much = sqrt(clamp(gAmount, 0.1, 1.5)), h = 0.0; gWhite = 0.0; if (r2 > 0.075) return -0.02;
    for (int i = 0; i < 2; ++i) {
        float now = u_water.x * 2.6 + 0.5 * float(i), n = floor(now), f = now - n, w = 1.0 - abs(2.0 * f - 1.0); vec2 u = q / (0.55 + 0.75 * f) + 3.7 * h3(ivec3(int(n), i, 61)).xy;
        float lump = vnoise(u * 19.0) * 0.6 + 0.4 * vnoise(u * 43.0 + 7.0); vec3 c = cells(u * 95.0); float size = mix(1.2, 4.2, c.z), dome = sqrt(max(1.0 - c.x * c.x * size * size, 0.0)), rim_ = smoothstep(0.45, 0.95, c.x * size) * step(c.x * size, 1.0), web = smoothstep(0.75, 1.0, 1.0 - abs(2.0 * vnoise(u * 60.0 + 3.0) - 1.0));
        h += w * (lump * lump * 0.105 * exp(-r2 / (0.0075 * much)) + (0.35 * lump + 0.0 + 0.45 * dome) * 0.0105 * exp(-r2 / (0.020 * much)) * smoothstep(0.30, 0.62, lump + 0.35 * exp(-r2 / 0.012))); gWhite += w * clamp(0.75 * rim_ + 0.80 * web * lump + 0.9 * smoothstep(0.45, 0.8, lump) + 0.10 * dome, 0.0, 1.0); }
    return h * much - 0.0025;
}
float pour(vec3 p) { float a = jet(p), b = (p.y - KERB_H - churn(p.xz - gFoot)) * 0.5; gFoam = b < a; return smin(a, b, 0.010); }
// A hit's splash, `t` its life (0 .. 1), `own` its character.
float splash(vec3 q, float t, float strong, vec3 own, float serial) {
    float grown = sqrt(strong), d = 1e3, lean = 6.283 * own.z; vec2 way = vec2(cos(lean), sin(lean));
    if (own.x < 0.62) {      // a collar: thin, flared, its rim torn into lobes of every height, gone in holes as it falls back
        float up = sin(3.1416 * pow(t, 0.50)), high = grown * mix(0.045, 0.105, own.x * 1.6) * up, wide = grown * mix(0.050, 0.088, own.y) * (0.40 + 0.95 * sqrt(t)), r = length(q.xz - way * q.y * 0.35), th = atan(q.z, q.x);
        vec2 ring_ = vec2(cos(th), sin(th)); float lobes = pow(vnoise3(vec3(ring_ * 2.6, serial)), 1.6) * 1.35 + 0.35 * vnoise3(vec3(ring_ * 6.5, serial + 9.0)), rim = max(high * (0.18 + 1.05 * lobes), 1e-4), y = clamp(q.y / rim, 0.0, 1.2), at = wide * (0.74 + 0.20 * y + 0.16 * y * y * lobes);
        float torn = vnoise3(vec3(ring_ * 5.0, q.y * 45.0 + serial)) - 1.10 + 0.95 * t; d = max(max(abs(r - at) - mix(0.0040, 0.0015, min(y, 1.0)), q.y - rim), torn * 0.02);
        d = smin(d, length(vec2(r - wide * (0.94 + 0.16 * lobes), q.y - rim)) - 0.0050 * (1.0 - 0.6 * t) * smoothstep(0.25, 0.75, lobes), 0.006);
    }
    if (own.x > 0.40 && t > 0.22) {      // the middle leaps back: a column that necks and lets a drop go
        float s = (t - 0.22) / 0.78, tall = grown * mix(0.09, 0.19, own.y) * sin(3.1416 * min(s * 1.05, 1.0)); vec3 top = vec3(way.x * 0.10 * tall, tall, way.y * 0.10 * tall); float y = clamp(q.y / max(tall, 1e-3), 0.0, 1.0);
        d = smin(d, capsule(q, vec3(0.0), top, mix(0.0085, 0.0018, sqrt(y)) * (0.92 + 0.16 * sin(y * 9.0 + serial))), 0.010); d = smin(d, length(q - top) - 0.0038, 0.004); d = min(d, length(q - top * (1.18 + 0.35 * s)) - 0.0036 * smoothstep(0.2, 0.5, s)); }
    if (own.x > 0.62) for (int k = 0; k < 5; ++k) {      // spurts to every side
        vec3 h = h3(ivec3(k, int(serial), 512)); float a = 6.283 * (h.x + float(k) / 5.0), s = t * mix(0.16, 0.30, h.y), out_ = mix(0.18, 0.55, h.z) * grown, rise = mix(0.55, 1.25, h.y) * grown; vec3 to = vec3(cos(a) * out_ * s, rise * s - 4.9 * s * s, sin(a) * out_ * s), tail = to - vec3(cos(a) * out_, rise - 9.8 * s, sin(a) * out_) * min(s, 0.028 * (1.0 - 0.6 * t)); if (to.y < -0.004) continue;
        d = smin(d, capsule(q, max(tail, vec3(-1.0, 0.0, -1.0)), to, 0.0024 * (1.0 - 0.5 * t)), 0.006); d = min(d, length(q - to) - 0.0040 * mix(0.6, 1.1, h.x)); }
    for (int k = 0; k < 9; ++k) {      // what the rim lets go
        vec3 h = h3(ivec3(k, int(serial), 511)); float a = 6.283 * (h.x + float(k) / 9.0), born = 0.06 + 0.25 * h.y, s = max(t - born, 0.0) * 0.30; if (h.z > 0.45 + 0.5 * strong) continue;
        vec3 to = vec3(cos(a), 0.0, sin(a)) * (0.045 * grown + s * mix(0.15, 0.75, h.z)); to.y = 0.03 * grown + s * mix(0.35, 1.30, h.y) * grown - 4.9 * s * s; if (to.y < 0.0) continue;
        d = min(d, length(q - to) - mix(0.0014, 0.0046, h.y * h.y) * smoothstep(0.0, 0.03, t - born)); }
    return d * 0.6;
}
vec3 lampsOn(vec3 p, vec3 n, vec3 v, float rough, float milk, float shine) {      // milk: how much of it is bubbles
    vec3 sum = vec3(0.022, 0.031, 0.039) * milk * (0.6 + 0.4 * n.y); float nv = max(dot(n, -v), 0.05);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 to = LAMP[i].at - p; float far = length(to); to /= far; vec3 light = LIT(i) * PI * pow(LAMP[i].size / far, 2.0) * (i == 5 || i == 7 ? 0.42 : 1.0), h = normalize(to - v); float nl = dot(n, to); if (i == 5 || i == 7) light = mix(light, dot(light, vec3(0.33)) * vec3(0.88, 1.0, 1.10), 0.70);
        sum += light * (milk * (0.26 * max(nl, 0.0) + 0.08 * max(0.4 - nl, 0.0)) + shine * (ggx(max(dot(n, h), 0.0), rough) * smith(nv, max(nl, 1e-3), rough) * fresnel(0.02, max(dot(h, to), 0.0)) * max(nl, 0.0) + 0.55 * pow(max(dot(normalize(v - n * 0.45), to), 0.0), 26.0)));
    }
    return sum;
}
// A film of water in the air: clear where it is seen through, bright where it is seen along, and brightest against a lamp.
vec4 filmOn(vec3 p, vec3 n, vec3 v) {
    float nv = clamp(abs(dot(n, v)), 0.02, 1.0), edge = pow(1.0 - nv, 2.4); vec3 rim = vec3(0.050, 0.062, 0.076), spark = vec3(0.0);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 to = LAMP[i].at - p; float far = length(to), c; to /= far; vec3 light = LIT(i) * PI * pow(LAMP[i].size / far, 2.0), h = normalize(to - v); c = max(dot(v, to), 0.0); c *= c;
        rim += light * (0.10 + 1.10 * c * c); spark += light * (0.9 * ggx(abs(dot(n, h)), 0.16) * 0.03 + 0.30 * pow(max(dot(normalize(v - n * 0.45), to), 0.0), 60.0)); }
    vec3 c = rim * edge + spark; return vec4(c, clamp(0.05 + 0.65 * edge, 0.0, 1.0));
}
bool ball(vec3 o, vec3 v, vec3 c, float r, inout float t0, inout float t1) { vec3 q = o - c; float b = dot(q, v), h = b * b - dot(q, q) + r * r; if (h <= 0.0) return false; h = sqrt(h); t0 = max(-b - h, 0.02); t1 = min(-b + h, t1); return t1 > t0; }
void main() {
    vec2 size = u_street_size.xy; ivec2 at = ivec2(v_uv * size), most = ivec2(size) - 1; vec3 o = u_street_eye.xyz, v = viewRay((vec2(at) + 0.5 - 0.5 * size) / size.x); float far = texelFetch(uSkin, at, 0).w, foot = 1.0 / size.x / u_street_eye.w;
    vec4 sum = vec4(0.0); float t0, t1 = far;
    gAmount = u_pour.x; gSpeed = pourSpeed(gAmount); gOut = normalize(LIP_WAY.xz); gLast = pourFalls(gSpeed); gFoot = pourFoot(gAmount);
    if (gAmount > 0.02 && ball(o, v, vec3(0.5 * (LIP.x + gFoot.x) + 0.04, 0.25, 0.5 * (LIP.z + gFoot.y) - 0.02), 0.37, t0, t1)) {
        float t = t0; bool met = false; for (int i = 0; i < 72 && t < t1; ++i) { float d = pour(o + v * t); if (d < foot * t * 0.7) { met = true; break; } t += max(d * 0.75, foot * t * 0.7); }
        if (met && o.y + v.y * t > KERB_H - 0.004) {
            vec3 p = o + v * t; pour(p); bool white = gFoam; float bubbles = gWhite, left = gLeft, across = gSide; float e = max(0.0016, foot * t); vec3 n = vec3(0.0); for (int i = 0; i < 4; ++i) { vec3 k = vec3(float(((i + 3) >> 1) & 1), float((i >> 1) & 1), float(i & 1)) * 2.0 - 1.0; n += k * pour(p + k * e); } n = normalize(n);
            float fell = clamp((LIP.y - p.y) / 0.27, 0.0, 1.0), thread = pow(1.0 - abs(2.0 * vnoise(vec2(across * 95.0 + 2.0 * vnoise(vec2(left * 21.0, across * 30.0)), left * 8.0)) - 1.0), 6.0), milk = white ? 0.03 + 0.95 * bubbles * smoothstep(0.0, 0.007, p.y - KERB_H) : 0.02 + (0.20 + 0.65 * fell) * thread + 0.20 * fell * fell * vnoise(vec2(across * 40.0, left * 17.0)); vec3 side = normalize(cross(vec3(0, 1, 0), v)); vec2 turn_ = vec2(dot(n, side), dot(n, cross(v, side)));
            vec3 behind = texelFetch(uStreet, clamp(at + ivec2(turn_ * vec2(-46.0, 46.0) * size.x / 2560.0), ivec2(0), most), 0).rgb; float edge = fresnel(0.02, max(dot(n, -v), 0.03));
            vec3 c = behind * 0.62 * (1.0 - milk) + lampsOn(p, n, v, white ? 0.17 : 0.10, milk, white ? 0.9 : 2.2) + vec3(0.110, 0.140, 0.170) * edge; sum = vec4(c * clear(t), 1.0) * (white ? smoothstep(-0.001, 0.006, p.y - KERB_H) * clamp(0.30 + 0.9 * bubbles + 14.0 * (p.y - KERB_H), 0.0, 1.0) : 1.0); far = min(far, t);
        }
    }
    for (int i = 0; i < STRIKES; ++i) {
        vec4 one = u_strikes[i]; float strong = min(one.z, 2.0), lasts = 0.20 + 0.20 * strong, life = one.w / lasts; if (one.z <= 0.0 || life >= 1.0) continue;
        float edge = pavement(one.xy).x; vec3 c = vec3(one.x, edge < 0.0 ? KERB_H : roadHeight(one.xy, edge) + 0.004, one.y); t1 = far + 0.10; if (!ball(o, v, c + vec3(0, 0.08, 0) * sqrt(strong), 0.23 * max(sqrt(strong), 0.6), t0, t1)) continue;
        float serial = floor(mod(abs(one.x * 7919.0) + abs(one.y * 104729.0), 8191.0)); vec3 own = h3(ivec3(int(serial), 5, 77)); float t = t0; bool met = false;
        for (int k = 0; k < 40 && t < t1; ++k) { float d = splash(o + v * t - c, life, strong, own, serial); if (d < foot * t * 0.5) { met = true; break; } t += max(d, foot * t * 0.6); }
        vec3 p = o + v * t; if (!met || p.y < c.y - 0.002) continue;
        float e = max(0.0011, foot * t * 0.8); vec3 n = vec3(0.0); for (int k = 0; k < 4; ++k) { vec3 s = vec3(float(((k + 3) >> 1) & 1), float((k >> 1) & 1), float(k & 1)) * 2.0 - 1.0; n += s * splash(p + s * e - c, life, strong, own, serial); } n = normalize(n);
        vec4 film = filmOn(p, n, v) * smoothstep(1.0, 0.65, life); film.rgb *= clear(t); sum = vec4(film.rgb + sum.rgb * (1.0 - film.a), film.a + sum.a * (1.0 - film.a));
    }
    if (sum.a <= 0.002) discard; colour = sum;
}
"""


def bodies_text() -> str:
    """The fragment of the pass over the whole view (premultiplied)."""
    return ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n"
            "layout(std140, binding = 0) uniform ConcreteBodies { " + VIEW_MEMBERS + " " + WATER_MEMBERS + " };\n"
            + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS))
            + f"const int STRIKES = {STRIKES};\n" + VIEW_GLSL + STREET_GLSL + BREATH_GLSL + PLACES_GLSL + _BODIES)


__all__ = ["SAMPLERS", "bodies_text"]
