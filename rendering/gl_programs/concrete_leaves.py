"""The autumn leaves of Concrete Rain, as many as the Settings ask for: lying wet where the wind left them, floating down the
gutter to the grate, and coming down through the rain to lie there in their turn. At the corner the wind keeps every third of
those: it crosses the view and is gone.

Each is a small curled sheet lit by the street's lamps from either side. Three kinds: a maple's five points, an oak's round
lobes, a birch's saw-edged oval; no two of one size, colour or curl. Everything follows from the clock. On
standing water (the alley) they all float: gathered along the skip and round the pole, or drifting across."""
from __future__ import annotations

from rendering.gl_programs.concrete_rain import FRAGMENT_HEAD, VERTEX_HEAD

#: At the most: lying, floating to the grate, in the air. The cells of one leaf, across and along.
LYING, FLOATING, FLYING, HEAPED = 120, 12, 90, 14
CELLS = (4, 6)
#: Of those in the air at the corner, how many never land; and how many of these are left while nothing plays.
PASSES, PASSES_RESTS = 0.36, 0.45
LEAVES = LYING + FLOATING + FLYING
VERTICES = 6 * CELLS[0] * CELLS[1]


def vertex_text() -> str:
    return (VERTEX_HEAD + f"const int LYING = {LYING}, FLOATING = {FLOATING}, FLYING = {FLYING}, HEAPED = {HEAPED}; const ivec2 CELLS = ivec2{CELLS}; const float PASSES = {PASSES!r}, PASSES_RESTS = {PASSES_RESTS!r};\n" + """
layout(location = 4) out vec3 vAt;       // where in the street
layout(location = 5) out vec3 vUp;       // how the leaf lies here
layout(location = 6) flat out vec4 vOwn; // its kind and colour (three numbers), how wet it lies (0 in the air)
layout(location = 7) flat out float vShown;
vec3 curled(vec2 q, vec3 own, float wet) {      // the sheet: cupped along its rib, its tip and edges turned up
    float bow = mix(0.16, 0.62, own.x) * mix(1.0, 0.62, wet), roll_ = mix(-0.10, 0.60, own.y) * mix(1.0, 0.8, wet); return vec3(q.x * (1.0 - 0.12 * bow), bow * q.x * q.x * 0.55 + roll_ * max(q.y, 0.0) * q.y * 0.6 + 0.05 * sin(7.0 * q.y + 6.0 * own.z) * q.x, q.y);
}
mat3 turned(float yaw, float nod, float bank) { float a = cos(yaw), b = sin(yaw), c = cos(nod), d = sin(nod), e = cos(bank), f = sin(bank); return mat3(a, 0, -b, 0, 1, 0, b, 0, a) * mat3(1, 0, 0, 0, c, d, 0, -d, c) * mat3(e, f, 0, -f, e, 0, 0, 0, 1); }
float groundAt(vec2 p) { float edge = pavement(p).x; return edge < 0.0 ? KERB_H + 0.001 : roadHeight(p, edge) + 0.003; }
vec2 gutter(float z, float off) { return vec2(0.457 + 0.176 * z + off, z); }
vec2 skipside(float z, float off) { return vec2(-2.50 + 0.345 * (z - 4.35) + off, z); }      // along the skip's front, where the water brings them
vec2 landing(vec3 r, vec3 e) {      // where the wind leaves them: at the kerb, at the wall's foot, or anywhere
    if (STANDING > 0.0) {
        if (e.z < 0.26) return skipside(mix(4.2, 6.4, r.x), 0.05 + 0.75 * r.y * r.y);
        if (e.z < 0.40) { float th = 3.4 + 2.6 * r.x, out_ = 0.46 + 0.50 * r.y * r.y; return vec2(2.95, 7.60) + vec2(cos(th), sin(th)) * out_; }
        float away = mix(3.4, 13.0, pow(r.x, 1.4)); return vec2(u_street_eye.x + away * (mix(-0.62, 0.42, r.y) + sin(u_street_aim.x)), away);
    }
    if (e.z < 0.50) return gutter(mix(1.9, 6.5, r.x), 0.03 + 0.13 * r.y * r.y);
    if (e.z < 0.64) return vec2(mix(-1.15, -0.30, r.x), 3.02 - 0.20 * r.y * r.y);
    if (e.z < 0.78) return vec2(mix(-0.35, 0.95, r.x), mix(1.35, 3.0, r.y));
    float away = mix(1.7, 8.0, pow(r.x, 1.3)); return vec2(u_street_eye.x + (r.y - 0.5) * away * 1.5, away);
}
void main() {
    int n = gl_InstanceIndex, v_ = gl_VertexIndex % 6, cell = gl_VertexIndex / 6; vec2 q = (vec2(cell % CELLS.x, cell / CELLS.x) + vec2(v_ == 1 || v_ == 2 || v_ == 4 ? 1.0 : 0.0, v_ == 2 || v_ == 4 || v_ == 5 ? 1.0 : 0.0)) / vec2(CELLS) * 2.0 - 1.0;
    vPlace = vec3(q, 0.0); vLight = vec4(0.0); vPixel = vec2(0.0); vBody = 0.0; vAt = vUp = vec3(0.0); vOwn = vec4(0.0); vShown = 1.0; vec3 own = roll(n, 0, 120), way = roll(n, 1, 120), at; mat3 lie; float wet = 1.0, size = mix(0.038, 0.084, own.x * own.x);
    if (n < LYING) {
        if (float(n) >= u_leaves.x * float(LYING)) { hide(); return; }
        if (n < HEAPED) {      // the big ones first, one over another where the kerb stops them
            vec3 r = roll(n, 2, 120); bool far_ = n % 4 == 3; vec2 p = gutter(far_ ? mix(3.35, 3.95, r.x) : mix(2.02, 2.46, r.x), 0.045 + 0.15 * r.y * (far_ ? 0.6 : 1.0)); size = mix(0.058, 0.098, r.z); at = vec3(p.x, groundAt(p) + 0.004 + 0.011 * float(n / 4), p.y); lie = turned(6.2832 * way.x, 0.55 * (way.y - 0.5), 0.35 * way.z * step(r.y, 0.4) + 0.15); wet = 0.75;
            if (STANDING > 0.0) { p = skipside(mix(4.25, 5.9, r.x), 0.04 + 0.22 * r.y * r.y); at = vec3(p.x, 0.003 + 0.002 * float(n % 5), p.y); lie = turned(6.2832 * way.x, 0.10 * (way.y - 0.5), 0.10 * way.z); }
        } else { vec2 p = landing(roll(n, 2, 120), roll(n, 3, 120)); at = vec3(p.x, groundAt(p) + 0.002, p.y); lie = turned(6.2832 * way.x, 0.30 * (way.y - 0.5), 0.30 * (way.z - 0.5)); }
        if (STANDING > 0.0) { float ph = 6.2832 * own.y, slow = mix(0.10, 0.22, way.z); at.xz += vec2(sin(clockSwings(WEATHER, slow) + ph), cos(clockSwings(WEATHER, 0.8 * slow) + 2.0 * ph)) * (n < HEAPED ? 0.012 : 0.05); lie = turned(6.2832 * way.x + 0.35 * sin(clockSwings(WEATHER, 0.7 * slow) + ph), 0.09 * sin(clockSwings(WEATHER, 1.9) + ph) + 0.06 * (way.y - 0.5), 0.09 * cos(clockSwings(WEATHER, 1.6) + 2.0 * ph)); }      // afloat, it never lies quite still
    } else if (n < LYING + FLOATING) {
        float k = float(n - LYING); if (k >= u_leaves.x * float(FLOATING)) { hide(); return; }
        float every = 27.0, now = clockTurns(WEATHER, 1.0 / every, (k + 0.6 * own.y) / float(FLOATING)), age = fract(now) * every; vec3 r = roll(n, int(mod(floor(now), 65536.0)), 121); float ran = min(age, 21.0 + 1.5 * r.x), z = 6.6 - 0.155 * ran - 0.05 * sin(1.3 * ran + 6.0 * r.y); vec2 p = gutter(z, 0.09 + 0.05 * r.z + 0.025 * sin(0.9 * ran + 5.0 * r.x)); if (STANDING > 0.0) p = vec2(2.1 - 0.155 * ran + 0.05 * sin(0.7 * ran + 6.0 * r.y), mix(4.3, 7.4, r.z) + 0.10 * sin(0.5 * ran + 5.0 * r.x));      // across the flood
        vShown = smoothstep(0.0, 1.5, age) * smoothstep(every, every - 1.5, age); at = vec3(p.x, groundAt(p) + 0.004 + 0.002 * sin(clockSwings(WEATHER, 3.0) + 9.0 * r.x), p.y); lie = turned(6.2832 * r.x + 0.55 * ran * (r.y - 0.4), 0.10 * sin(clockSwings(WEATHER, 2.3) + 6.0 * r.z), 0.10 * cos(clockSwings(WEATHER, 1.9) + 6.0 * r.y)); wet = 0.8;
    } else {
        float k = float(n - LYING - FLOATING); if (k >= u_leaves.y * float(FLYING)) { hide(); return; }
        float every = mix(11.0, 17.0, own.y), now = clockTurns(WEATHER, 1.0 / every, own.z * 31.0), age = fract(now) * every; vec3 r = roll(n, int(mod(floor(now), 65536.0)), 122), e = roll(n, int(mod(floor(now), 65536.0)), 123); vec2 p = landing(r, e);
        vec3 f = roll(n, int(mod(floor(now), 65536.0)), 124); float farther = STANDING > 0.0 ? 1.0 : 1.35;      // the corner's fly a good way before they come down
        float high = 2.6 + 0.35 * p.y, falls = max(mix(0.32, 0.58, r.z), high / (every - 3.0)), down = high / falls, left = max(down - age, 0.0), in_ = smoothstep(0.0, 0.5, left), w = 1.7 + 1.5 * e.x, ph = 6.2832 * e.y;      // (one with far to fall comes quicker: it lies a while before it goes)
        float ground_ = groundAt(p) + 0.003;
        vec2 blown = vec2(-0.62, 0.16) * farther * left * (0.8 + 0.5 * e.x) + vec2(cos(ph), sin(ph)) * 0.16 * sin(w * age + ph) * in_ + vec2(0.05, 0.02) * sin(0.5 * age + ph) * left;
        at = vec3(p.x + blown.x, ground_ + left * falls + 0.05 * (1.0 - cos(2.0 * (w * age + ph))) * in_, p.y + blown.y); vShown = smoothstep(every, every - 2.0, age); wet = 1.0 - in_;
        lie = turned(6.2832 * e.z + (0.9 + 1.6 * e.x) * age * in_ + 0.9 * (1.0 - in_), (0.25 + 1.05 * sin(w * age + ph)) * in_ + 0.12 * (r.x - 0.5), 0.8 * cos(0.8 * w * age + ph) * in_);
        if (STANDING <= 0.0 && f.x < PASSES) {      // the wind keeps this one: in at one side, over and over, up and down with every gust, out at the other
            float deep = mix(2.3, 8.0, pow(f.y, 1.15)), wide = 1.75 * deep + 1.6, quick = max(mix(1.15, 2.3, e.x), wide / (every - 2.5)), ran = quick * age + 0.35 * sin(0.9 * age + ph) + 0.12 * sin(2.3 * age + 2.0 * ph); vec2 wind = normalize(vec2(-0.95, mix(-0.20, 0.42, r.x)));
            vec2 mid = u_street_eye.xz + vec2(sin(u_street_aim.x), cos(u_street_aim.x)) * deep, way_ = mid + wind * (ran - 0.5 * wide); float up = u_street_eye.y + deep * mix(-0.17, 0.27, f.z) + 0.22 * sin(1.05 * age + 2.0 * ph) + 0.09 * sin(2.9 * age + ph) - 0.10 * (age - 0.5 * wide / quick);
            at = vec3(way_.x, max(up, 0.45 + 0.05 * sin(2.1 * age)), way_.y); wet = 0.0; size = mix(0.040, 0.068, own.x); vShown = smoothstep(0.0, 0.5, ran) * smoothstep(wide, wide - 0.5, ran) * mix(step(e.z, PASSES_RESTS), 1.0, u_lamp_light[2].w);
            lie = turned(6.2832 * e.z + (0.7 + 1.5 * e.y) * age, 6.2832 * r.y + (1.6 + 2.0 * f.z) * age + 0.8 * sin(1.3 * age + ph), 0.9 * sin((1.2 + e.x) * age + ph));
        }
    }
    vec3 c = curled(q, way, wet), a = curled(q + vec2(0.02, 0.0), way, wet) - c, b = curled(q + vec2(0.0, 0.02), way, wet) - c; vAt = at + lie * c * size * vec3(1.0); if (wet > 0.5) vAt.y = max(vAt.y, at.y - 0.002); vUp = lie * normalize(cross(b, a)); vOwn = vec4(own.z, way.x, way.z, wet);
    vec3 to = vAt - u_street_eye.xyz; float far = length(to); if (far < 0.5 || vShown <= 0.0) { hide(); return; } vec3 ahead = viewRay(vec2(0.0)); if (dot(to, ahead) < 0.3) { hide(); return; }
    vec2 px = pixelOf(vAt); vPixel = px; vLight = vec4(0.0, 0.0, 0.0, far); gl_Position = uMatrix * vec4(px / u_street_size.xy * u_resolution, 0.0, 1.0);
}
""")


def fragment_text() -> str:
    """The leaf's outline, its veins and colours, and the lamps on both its sides (premultiplied)."""
    return FRAGMENT_HEAD + """
layout(location = 0) in vec3 vPlace;
layout(location = 2) in vec2 vPixel;
layout(location = 4) in vec3 vAt;
layout(location = 5) in vec3 vUp;
layout(location = 6) flat in vec4 vOwn;
layout(location = 7) flat in float vShown;
layout(location = 0) out vec4 colour;
float kite(vec2 q, vec2 way, float tall, float wide, float at) { float a = dot(q, way), s = abs(q.x * way.y - q.y * way.x); return min(wide * min(a / at, (tall - a) / (tall - at)), 0.4) - s; }
float saw(float x) { x = fract(x); return min(x * 1.4, (1.0 - x) * 3.5); }
// How far inside the leaf q lies (its tip at +y), and how near a vein.
float outline(vec2 q, float kind, out float vein) {
    float x = abs(q.x), d, y = q.y; vein = smoothstep(0.035, 0.005, x) * smoothstep(0.95, 0.6, y);
    if (kind < 0.56) {      // maple
        vec2 s = vec2(x, y + 0.30); d = -1.0; vein = 0.0;
        const vec4 WAYS[4] = vec4[4](vec4(0.0, 1.0, 1.22, 0.30), vec4(0.70, 0.714, 1.06, 0.26), vec4(0.970, 0.243, 0.86, 0.21), vec4(0.80, -0.60, 0.44, 0.14));
        for (int i = 0; i < 4; ++i) { vec4 w = WAYS[i]; float a = dot(s, w.xy), c = abs(s.x * w.y - s.y * w.x); d = max(d, kite(s, w.xy, w.z, w.w * (0.80 + 0.35 * saw(a * 4.6 + 0.3)), 0.50 * w.z)); vein = max(vein, smoothstep(0.030, 0.004, c - 0.004) * step(0.0, a) * step(a, w.z * 0.9)); vein = max(vein, 0.6 * smoothstep(0.016, 0.003, abs(fract((a - c * 0.8) * 5.0) - 0.5) * 0.2) * step(c, 0.22) * step(0.05, a)); }
    } else if (kind < 0.82) {      // oak
        float u = clamp((y + 0.80) / 1.75, 0.0, 1.0); d = (0.52 * pow(sin(3.1416 * pow(u, 0.80)), 0.75) * (0.70 + 0.30 * cos(6.2832 * (u * 3.9 - 0.42 * x)))) * step(0.001, u) - x; vein = max(vein, 0.7 * smoothstep(0.018, 0.003, abs(fract((y - 0.75 * x) * 2.23 + 0.32) - 0.5) * 0.448) * step(x, 0.5));
    } else {      // birch
        float u = clamp((y + 0.78) / 1.72, 0.0, 1.0); d = 0.43 * pow(sin(3.1416 * pow(u, 0.72)), 0.85) * (0.94 + 0.10 * saw(u * 17.0)) - x; vein = max(vein, 0.7 * smoothstep(0.014, 0.003, abs(fract((y - 0.60 * x) * 3.6) - 0.5) * 0.278) * step(x, 0.6));
    }
    float stem = min(0.020 + 0.012 * smoothstep(-0.8, -1.0, y) - abs(q.x + 0.05 * sin(5.0 * y)), min(y + 0.98, -0.30 - y)); return max(d, stem);
}
void main() {
    vec2 q = vPlace.xy; float vein, d = outline(q, vOwn.x, vein), px = max(length(vec2(dFdx(q.x), dFdy(q.x))) , length(vec2(dFdx(q.y), dFdy(q.y)))), inside = smoothstep(-0.6 * px, 0.6 * px, d), wet = vOwn.w; vec3 to = vAt - u_street_eye.xyz; float far = length(to); vec3 v = to / far;
    float under = (1.0 - inside) * wet * 0.45 * smoothstep(-0.20, 0.02, d) * smoothstep(1.0, 0.85, max(abs(q.x), abs(q.y))); if (inside + under <= 0.003) discard;
    ivec2 at = clamp(ivec2(vPixel), ivec2(0), ivec2(u_street_size.xy) - 1); if (texelFetch(uSkin, at, 0).w < far - 0.012 - 0.05 * wet) discard;
    // yellow by the veins, redder and browner to the edge, spotted; what lies longest is brown
    float age = vOwn.y, n0 = fbm(q * 2.6 + vOwn.z * 40.0), n1 = vnoise(q * 17.0 + vOwn.z * 90.0), rim = smoothstep(0.30, 0.0, d); vec3 gold = vec3(0.62, 0.345, 0.055), rust = vec3(0.42, 0.135, 0.024), wine = vec3(0.23, 0.040, 0.016), husk = vec3(0.110, 0.060, 0.030);
    vec3 base = age < 0.40 ? mix(gold, rust, smoothstep(0.42, 0.74, n0 + 0.35 * rim)) : age < 0.66 ? mix(rust, wine, smoothstep(0.32, 0.66, n0 + 0.30 * rim)) : mix(rust * 0.75, husk, smoothstep(0.22, 0.52, n0 + 0.25 * rim)); base = mix(base, husk, 0.75 * smoothstep(0.56, 0.72, n1) * smoothstep(0.35, 0.6, n0) + 0.45 * rim * rim); base = mix(base, base * 1.5 + vec3(0.05, 0.03, 0.004), 0.55 * vein); base *= (0.72 + 0.5 * n1) * mix(1.15, 0.80, wet);
    vec3 n = normalize(vUp); n = normalize(n + 0.30 * vec3(vnoise(q * 9.0 + 3.0) - 0.5, 0.0, vnoise(q * 9.0 + 31.0) - 0.5) * (1.0 + vein)); if (dot(n, v) > 0.0) n = -n; vec4 ra = vec4(1.0), rb = vec4(1.0); if (wet > 0.5) { ra = max(texelFetch(uReachA, at, 0), 0.12); rb = max(texelFetch(uReachB, at, 0), 0.12); if (liveOf(texelFetch(uStreet, at, 0).a) < 0.05) { ra = vec4(0.5); rb = vec4(0.5); } }
    vec3 c = base * vec3(0.090, 0.082, 0.070); float nv = max(dot(n, -v), 0.05), rough = mix(0.30, 0.13, wet);
    for (int i = 0; i < LAMPS; ++i) { vec3 l = LAMP[i].at - vAt; float away = length(l); l /= away; vec3 light = LIT(i) * PI * pow(LAMP[i].size / away, 2.0) * (i < 4 ? ra[i] : rb[i - 4]) * (i == 5 || i == 7 ? 0.42 : 1.0), h = normalize(l - v); float nl = dot(n, l); c += light * (base / PI * (max(nl, 0.0) + 1.1 * max(-nl, 0.0) * (1.0 - 0.7 * vein)) + ggx(max(dot(n, h), 0.0), rough) * smith(nv, max(nl, 1e-3), rough) * fresnel(0.04, max(dot(h, l), 0.0)) * max(nl, 0.0)); }
    { vec3 m = reflect(v, n); float shine = smoothstep(0.35, 0.95, vnoise(m.xz * 3.0 + q * 2.5) * (0.6 + 0.6 * n1)); c += vec3(0.052, 0.050, 0.046) * (fresnel(0.04, nv) * 1.1 + 0.22 * shine) * wet; } c = c * clear(far) + mist(u_street_eye.xyz, v, far); inside *= vShown; under *= vShown; colour = vec4(c * inside, inside + under * (1.0 - inside));
}
"""

__all__ = ["LEAVES", "VERTICES", "fragment_text", "vertex_text"]
