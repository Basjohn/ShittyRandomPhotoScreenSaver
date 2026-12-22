"""What falls in Concrete Rain and what it throws up (step 4, ``Docs/Tasks/Design/Concrete_Rain.md``): soft streaks in the air
before the eye and small splashes on whatever the picture shows there, both light added over the street.

A drop is seen by the lamps behind it: ``dropLight`` weighs each lamp by how nearly it stands behind the drop, so rain shows
round the lamps and over their columns and is lost in the dark, as it is at night. A splash asks the kept picture where the
ground is (``uSkin``), so it lands on road, paint, kerb, slab and iron alike. No two are alike: how strong, how wide, how
high, how many of its drops are seen and how long it stands all roll for themselves. Everything follows from the clock."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import LAMPS, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_water import BREATH_GLSL, PLACES_GLSL, STRIKES, WATER_MEMBERS

#: Streaks at the hardest rain; splashes at a time, and the parts of one (its veil of spray, then its drops). Each of the
#: music's strikes has some splashes of its own, the first ones.
STREAKS, SPLASHES, PARTS, STRIKE_SPLASHES = 7000, 2600, 9, 6
#: Instances of each draw (a strip of four vertices each).
#: The pour's own splashes come after the music's.
POUR_SPLASHES = 34
DRAWS = {"streaks": STREAKS, "splashes": (SPLASHES + POUR_SPLASHES + STRIKES * STRIKE_SPLASHES) * PARTS}
SAMPLERS = ("uSkin", "uStreet", "uReachA", "uReachB")
_BLOCK = ("layout(std140, binding = 0) uniform ConcreteRain { mat4 uMatrix; vec2 u_resolution; " + VIEW_MEMBERS + " " + WATER_MEMBERS + " };\n"
          + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS)))
_VERTEX = ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + _BLOCK
           + f"const int PARTS = {PARTS}, STRIKES = {STRIKES}, STRIKE_SPLASHES = {STRIKE_SPLASHES}, POUR_SPLASHES = {POUR_SPLASHES};\nconst float STREAKS = {float(STREAKS)!r}, SPLASHES = {float(SPLASHES)!r};\n"
           + VIEW_GLSL + STREET_GLSL + """
layout(location = 0) out vec3 vPlace;      // across, along (-1 .. 1), what it is: 0 a drop, 1 a veil of spray
layout(location = 1) flat out vec4 vLight;      // its light, how far away it is
layout(location = 2) out vec2 vPixel;      // where on the view
vec3 roll(int n, int turn, int which) { return vec3(mixed(uvec3(n, turn, which)) >> 8) / 16777215.0; }
vec3 dropLight(vec3 p, vec3 v, vec4 ra, vec4 rb) {
    vec3 sum = vec3(0.004, 0.006, 0.010);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 to = LAMP[i].at - p; float far = length(to), c = max(dot(to / far, v), 0.0), c2 = c * c, c4 = c2 * c2, c16 = c4 * c4 * c4 * c4;
        sum += LIT(i) * PI * pow(LAMP[i].size / far, 2.0) * (0.012 + 0.22 * c4 + 2.2 * c16 * c4) * (i == 4 || i == 6 ? 0.3 : i == 3 ? 0.6 : 1.0) * (i < 4 ? ra[i] : rb[i - 4]);
    }
    return sum;
}
vec2 pixelOf(vec3 p) { return viewPlace(p - u_street_eye.xyz) * u_street_size.x + 0.5 * u_street_size.xy; }
void hide() { vPixel = vec2(0.0); gl_Position = vec4(2.0, 2.0, 2.0, 1.0); }
// A soft stroke from a to b (pixels), so wide to each side; what is thinner than a pixel is drawn a pixel wide and fainter.
float stroke(vec2 a, vec2 b, float wide) {
    float shown = max(wide, 1.1); vec2 along = b - a; float far = length(along); along = far > 1e-3 ? along / far : vec2(0.0, 1.0);
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = mix(a, b, 0.5 + 0.5 * corner.y) + along * corner.y * shown + vec2(-along.y, along.x) * corner.x * shown;
    vPlace.xy = corner; vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); return wide / shown;
}
""")
_STREAKS = """
void main() {
    int n = gl_InstanceIndex; vPlace = vec3(0.0); vLight = vec4(0.0);
    float shown = clamp(u_water.y * STREAKS - float(n), 0.0, 60.0) / 60.0; if (shown <= 0.0) { hide(); return; }
    vec3 own = roll(n, 0, 91), way_ = roll(n, 1, 91); float away = mix(0.8, 15.0, pow(own.x, 1.25)), tall = away * u_street_size.y / u_street_size.x / u_street_eye.w * 1.25 + 0.5, pace = mix(6.5, 9.0, own.y);
    float turn = u_water.x * pace / tall + 17.0 * own.z; vec3 r = roll(n, int(mod(floor(turn), 65536.0)), 92);
    float c = cos(u_street_aim.x), s = sin(u_street_aim.x); vec3 ahead = vec3(s, 0.0, c), side = vec3(c, 0.0, -s);
    vec3 p = u_street_eye.xyz + ahead * away + side * (r.x - 0.5) * away / u_street_eye.w * 1.2; p.y += -away * tan(u_street_aim.y) + tall * (0.5 - fract(turn));
    if (p.y < 0.02) { hide(); return; }
    vec2 gust = p.xz * 0.35 + vec2(0.5, 0.2) * u_water.x; float curtain = smoothstep(0.25, 0.75, 0.65 * vnoise(gust) + 0.35 * vnoise(gust * 2.7 + 9.0));      // rain comes in curtains
    float bold = mix(0.35, 2.3, pow(way_.x, 5.0)) * mix(0.35, 1.25, curtain);
    vec3 way = normalize(vec3(0.05 + 0.05 * (curtain - 0.5) + 0.07 * (way_.y - 0.5), -1.0, 0.02 + 0.06 * (way_.z - 0.5))), q = p - way * pace * mix(0.006, 0.026, r.z * r.z), v = p - u_street_eye.xyz; float far = length(v); v /= far;
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0007, 0.0014, r.y) / far * u_street_eye.w * u_street_size.x);
    vLight = vec4(dropLight(p, v, vec4(1.0), vec4(1.0)) * thin * shown * bold * (0.75 + 1.5 * u_pour.z * step(0.6, way_.z)) * smoothstep(0.7, 1.8, away) * clear(far), far);
}
"""
_SPLASHES = """
void main() {
    int whole = gl_InstanceIndex / PARTS, part = gl_InstanceIndex - PARTS * whole, first = STRIKES * STRIKE_SPLASHES; vPlace = vec3(0.0); vLight = vec4(0.0);
    vec2 at; float age, strong, shown = 1.0, lit = 1.0; int turn = 0;
    if (whole < first) {      // the music's
        vec4 one = u_strikes[whole / STRIKE_SPLASHES]; if (one.z <= 0.0) { hide(); return; }
        turn = int(mod(floor(abs(one.x * 7919.0) + abs(one.y * 104729.0)), 65536.0)); vec3 r = roll(whole, turn, 81);
        at = one.xy + (r.xy - 0.5) * (0.06 + 0.16 * one.z); age = one.w - 0.05 * r.z * r.x; strong = sqrt(one.z) * mix(0.7, 2.6, r.z); lit = 6.0;      // a hit's water stands in more light than the drizzle's
    } else if (whole < first + POUR_SPLASHES) {
        vec3 own = roll(whole, 0, 85); shown = clamp(u_pour.x * float(POUR_SPLASHES) - float(whole - first), 0.0, 1.0); if (shown <= 0.0) { hide(); return; }
        float every = mix(0.16, 0.34, own.x), now = u_water.x / every + 13.0 * own.y; turn = int(mod(floor(now), 65536.0)); age = fract(now) * every;
        vec3 r = roll(whole, turn, 86); at = vec2(-0.36, 2.80) + vec2(0.05, -0.04) * (min(u_pour.x, 1.5) - 0.7) + (r.xy - 0.5) * 0.13; strong = mix(0.5, 1.3, r.z * r.z) * (0.6 + 0.4 * u_pour.x);
    } else {
        float n = float(whole - first - POUR_SPLASHES); shown = clamp(u_water.y * SPLASHES - n, 0.0, 12.0) / 12.0; if (shown <= 0.0) { hide(); return; }
        vec3 own = roll(whole, 0, 82); float every = mix(0.45, 1.1, own.x), now = u_water.x / every + 13.0 * own.y; turn = int(mod(floor(now), 65536.0)); age = fract(now) * every;
        vec3 r = roll(whole, turn, 83); float away = mix(1.0, 10.0, pow(r.x, 0.8)), c = cos(u_street_aim.x), s = sin(u_street_aim.x);
        at = u_street_eye.xz + vec2(s, c) * away + vec2(c, -s) * (r.y - 0.5) * away / u_street_eye.w * 1.15; strong = mix(0.25, 2.1, pow(r.z, 5.0)) * mix(1.2, 0.8, r.x);
    }
    float lasts = 0.09 + 0.17 * strong; if (age < 0.0 || age > 2.2 * lasts) { hide(); return; }
    ivec2 pixel = ivec2(pixelOf(vec3(at.x, 0.05, at.y))); if (any(lessThan(pixel, ivec2(0))) || any(greaterThanEqual(pixel, ivec2(u_street_size.xy)))) { hide(); return; }
    vec4 skin = texelFetch(uSkin, pixel, 0); if (dot(skin.xy, skin.xy) > 0.30 || skin.w > 16.0) { hide(); return; }
    vec3 v = viewRay((vec2(pixel) + 0.5 - 0.5 * u_street_size.xy) / u_street_size.x), foot = u_street_eye.xyz + v * skin.w; if (foot.y > 0.3) { hide(); return; }
    vec4 street = texelFetch(uStreet, pixel, 0), ra = vec4(0.55), rb = vec4(0.55); if (street.a > 0.05) { ra = texelFetch(uReachA, pixel, 0); rb = texelFetch(uReachB, pixel, 0); }
    vec3 r = roll(whole * 16 + part, turn, 84), light = dropLight(foot + vec3(0.0, 0.03, 0.0), v, ra, rb) * clear(skin.w) * shown * lit; float scale = u_street_eye.w * u_street_size.x / skin.w, t = age / lasts;
    if (part == 0 && whole < first && whole % 3 > 0) { hide(); return; }      // two of three only throw drops
    if (part == 0 && whole < first) {      // a hit throws a crown: a thin cup of water that rises, opens and tears
        float up = strong * mix(0.040, 0.115, r.x) * max(1.0 - (1.0 - t) * (1.0 - t), 0.0), wide = (0.026 + 0.046 * min(t, 1.6)) * pow(strong, 0.7) * mix(0.75, 1.3, r.y); if (up <= 0.0) { hide(); return; }
        vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1), to = pixelOf(foot) + scale * vec2((corner.x * 2.0 - 1.0) * wide + (r.z - 0.5) * 0.5 * up * corner.y, (0.25 - 1.25 * corner.y) * up);
        vPlace = vec3(corner.x * 2.0 - 1.0, corner.y * 1.25 - 0.25, 2.0 + min(t, 2.0) / 2.001 + floor(r.z * 97.0)); vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0);
        vLight = vec4(light * smoothstep(1.55, 0.55, t), skin.w - 0.05); return;
    }
    if (part == 0) {      // a low veil of spray, wider than it is high, gone first
        float up = mix(0.014, 0.042, r.x) * strong * sqrt(t) * (1.6 - 0.6 * t), wide = mix(0.014, 0.036, r.y) * strong * (0.6 + sqrt(t)); vec2 a = pixelOf(foot);
        float thin = stroke(a, a - vec2((r.z - 0.5) * wide * scale, up * scale), wide * scale); vPlace.z = 1.0;
        vLight = vec4(light * thin * (whole < first + POUR_SPLASHES ? 2.4 : 0.45) * max(1.0 - t, 0.0) * smoothstep(0.0, 0.15, t), skin.w); return;
    }
    if (r.z > 0.35 + 0.5 * strong) { hide(); return; }      // some throw many, some hardly any
    float round_ = 2.0 * PI * (r.x + float(part) / float(PARTS)), out_ = mix(0.15, 0.75, r.y) * sqrt(strong), rise = mix(0.55, 1.75, r.z / (0.35 + 0.5 * strong)) * sqrt(strong);
    vec3 way = vec3(cos(round_) * out_, rise, sin(round_) * out_), p = foot + way * age - vec3(0.0, 4.9 * age * age, 0.0), q = p - (way - vec3(0.0, 9.8 * age, 0.0)) * mix(0.004, 0.016, r.y * r.y); if (p.y < foot.y) { hide(); return; }
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0008, 0.0030, r.x * r.y * r.y) * (0.7 + 0.35 * strong) * scale);
    vLight = vec4(light * thin * 2.2 * smoothstep(2.2, 1.2, t), skin.w - 0.05);
}
"""
#: The pipe's water: strands of a falling sheet, each a strip of so many vertices.
POUR_STRANDS, POUR_VERTICES = 4, 50
_POUR_BLOCK = _BLOCK.replace("ConcreteRain", "ConcretePour")
_POUR_VARYING = ("location = 0) %s vec3 vAcross;      // across (-1 .. 1), when it left the lip, how far it fell (0 .. 1)", "location = 1) %s vec3 vAt;", "location = 2) %s vec3 vSide;",
                 "location = 3) %s vec2 vPixel;")


def _varying(way: str) -> str:
    return "".join(f"layout({line % way}\n" for line in _POUR_VARYING)


def pour_vertex_text() -> str:
    """A strand: thrown from the lip, thinner as it speeds up, wavering with the water that left at the same moment."""
    return ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + _POUR_BLOCK + VIEW_GLSL + STREET_GLSL + PLACES_GLSL + _varying("out") + f"const float ROWS = {POUR_VERTICES // 2 - 1}.0;\n" + """
void main() {
    int k = gl_InstanceIndex, row = gl_VertexIndex >> 1; float amount = u_pour.x, along = float(row) / ROWS, side_ = float(gl_VertexIndex & 1) * 2.0 - 1.0;
    vAcross = vec3(0.0); vAt = vec3(0.0); vSide = vec3(0.0); vPixel = vec2(0.0); if (amount <= 0.01) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    vec3 h = vec3(mixed(uvec3(k, 3, 71)) >> 8) / 16777215.0; float v0 = (0.35 + 0.65 * sqrt(amount)) * mix(0.8, 1.12, h.x);
    float down = -LIP_WAY.y * v0, drop = LIP.y - 0.125, last = (sqrt(down * down + 19.62 * drop) - down) / 9.81, t = along * last, left = u_water.x - t;
    vec3 across = normalize(cross(LIP_WAY, vec3(0.0, 1.0, 0.0))), p = LIP + LIP_WAY * v0 * t - vec3(0.0, 4.905 * t * t, 0.0), way = LIP_WAY * v0 - vec3(0.0, 9.81 * t, 0.0);
    p += across * ((h.y - 0.5) * 0.070 * min(1.0, 0.4 + 0.6 * amount) + along * (0.022 * (vnoise(vec2(left * 13.0, float(k) * 7.0)) - 0.5) + 0.03 * (h.z - 0.5))) - vec3(0.0, 0.050 - 0.016 * float(k & 1), 0.0) * (1.0 - 0.3 * along);
    vec3 v = normalize(p - u_street_eye.xyz), side = normalize(cross(way, v)); float wide = 0.036 * sqrt(min(amount, 1.6)) * sqrt(v0 / length(way)) * mix(0.7, 1.25, h.z) * (0.8 + 0.5 * vnoise(vec2(left * 21.0, float(k) * 3.0 + 40.0)));
    vec3 to = p + side * side_ * wide; vec2 px = viewPlace(to - u_street_eye.xyz) * u_street_size.x + 0.5 * u_street_size.xy;
    vAcross = vec3(side_, left, along); vAt = p; vSide = side; vPixel = px; gl_Position = uMatrix * vec4(px / u_street_size.xy * u_resolution, 0.0, 1.0);
}
""")


def pour_text() -> str:
    """Clear water: what is behind it, bent; the lamps at its turned edges; holes where it tears."""
    return ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + _POUR_BLOCK + VIEW_GLSL + STREET_GLSL + BREATH_GLSL + _varying("in") + "layout(location = 0) out vec4 colour;\n" + """
void main() {
    ivec2 at = ivec2(vPixel), most = ivec2(u_street_size.xy) - 1; float far = distance(vAt, u_street_eye.xyz); if (texelFetch(uSkin, clamp(at, ivec2(0), most), 0).w < far) discard;
    vec3 v = normalize(vAt - u_street_eye.xyz), toward = -v; vec2 q = vec2(vAcross.x * 1.7, vAcross.y * 26.0); float o = vnoise(q) + 0.5 * vnoise(q * 2.7 + 5.0), ox = vnoise(q + vec2(0.2, 0.0)) + 0.5 * vnoise((q + vec2(0.2, 0.0)) * 2.7 + 5.0), oy = vnoise(q + vec2(0.0, 0.2)) + 0.5 * vnoise((q + vec2(0.0, 0.2)) * 2.7 + 5.0);
    float u = clamp(vAcross.x + 0.9 * (ox - o), -1.0, 1.0); vec3 n = normalize(vSide * u + toward * sqrt(max(1.0 - u * u, 0.02)) + vec3(0.0, 1.6 * (oy - o), 0.0));
    float torn = vAcross.z * vAcross.z * 0.62 + 0.35 * (1.0 - min(u_pour.x, 1.0)), cover = smoothstep(torn - 0.10, torn + 0.14, o / 1.5 + 0.12) * smoothstep(1.0, 0.72, abs(vAcross.x));
    if (cover <= 0.004) discard;
    vec3 got = texelFetch(uStreet, clamp(at + ivec2(n.xy * vec2(26.0, -26.0) * u_street_size.x / 2560.0), ivec2(0), most), 0).rgb * 0.65 * breath(vAt, vec3(0.0, 1.0, 0.0), texelFetch(uReachA, clamp(at, ivec2(0), most), 0), texelFetch(uReachB, clamp(at, ivec2(0), most), 0)); float nv = max(dot(n, toward), 0.03), edge = fresnel(0.02, nv);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 to = LAMP[i].at - vAt; float d = length(to); to /= d; vec3 light = LIT(i) * PI * pow(LAMP[i].size / d, 2.0), h = normalize(to + toward); float nl = max(dot(n, to), 0.0);
        vec3 through = normalize(v - n * 0.42); got += light * 2.2 * (ggx(max(dot(n, h), 0.0), 0.16) * smith(nv, max(nl, 1e-3), 0.16) * fresnel(0.02, max(dot(h, to), 0.0)) * nl + 0.35 * pow(max(dot(through, to), 0.0), 22.0) + 0.006);
    }
    got += vec3(0.010, 0.014, 0.022) * edge; colour = vec4(got * clear(far) * cover, cover);
}
""")


def vertex_text(name: str) -> str:
    """The vertex stage of one of ``DRAWS``."""
    return _VERTEX + {"streaks": _STREAKS, "splashes": _SPLASHES}[name]


def light_text() -> str:
    """The fragment both share: soft light, hidden by what stands before it."""
    return """#version 440
layout(location = 0) in vec3 vPlace;
layout(location = 1) flat in vec4 vLight;
layout(location = 2) in vec2 vPixel;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D uSkin;
float rnd1(float n) { return fract(sin(n * 12.9898) * 43758.547); }
float wave(float x) { float n = floor(x), f = x - n; return mix(rnd1(n), rnd1(n + 1.0), f * f * (3.0 - 2.0 * f)); }
// One wall of a crown: jets of uneven height with a rounded lip, thin between them, torn as it ages.
float wall(float x, float y, float t, float own) {
    float high = 0.30 + 0.35 * wave(x * 2.3 + own) + 0.65 * t * pow(wave(x * 5.0 + own * 1.7), 3.0); if (y > high + 0.05) return 0.0;
    float jet = 0.35 + 0.65 * wave(x * 7.0 + own * 2.3), torn = smoothstep(0.75 * t - 0.25, 0.75 * t + 0.15, 0.5 * wave(x * 9.0 + own * 3.1) + 0.5 * wave(y * 5.0 + x * 4.0 + own));
    return (0.16 * jet * jet * smoothstep(high, 0.3 * high, y) + 0.75 * exp(-pow((y - high) / 0.05, 2.0)) * jet) * torn;
}
void main() {
    if (vPlace.z >= 2.0) {
        float own = floor(vPlace.z), t = fract(vPlace.z) * 2.0, x = vPlace.x / (0.42 + 0.58 * sqrt(clamp(vPlace.y + 0.2, 0.0, 1.0))); if (abs(x) >= 1.0) discard;      // a cup: narrow at its foot, open at its lip, its far wall a little higher on the view
        float round_ = sqrt(1.0 - x * x), a = asin(x) * 0.8, near_ = vPlace.y + 0.20 * round_ - 0.06, far_ = vPlace.y - 0.14 * round_ - 0.06;
        float sum = wall(a, near_, t, own * 3.7) * smoothstep(0.0, 0.22, near_) + 0.5 * wall(a + 9.0, far_, t, own * 5.3) * smoothstep(0.0, 0.22, far_); sum *= smoothstep(1.0, 0.7, abs(x)); if (sum <= 0.0) discard;
        if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), textureSize(uSkin, 0) - 1), 0).w < vLight.w) discard;
        colour = vec4(vLight.rgb * sum, 0.0); return;
    }
    vec2 q = vPlace.xy; float soft = vPlace.z > 0.5 ? exp(-4.5 * dot(q, q)) * smoothstep(1.0, 0.5, length(q)) : (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * (1.0 - q.y * q.y);
    if (soft <= 0.0) discard;
    if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), textureSize(uSkin, 0) - 1), 0).w < vLight.w) discard;
    colour = vec4(vLight.rgb * soft, 0.0);
}
"""


__all__ = ["DRAWS", "PARTS", "POUR_STRANDS", "POUR_VERTICES", "SAMPLERS", "SPLASHES", "STREAKS", "light_text", "pour_text",
           "pour_vertex_text", "vertex_text"]
