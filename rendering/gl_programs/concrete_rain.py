"""What falls in Concrete Rain and what it throws up (step 4, ``Docs/Tasks/Design/Concrete_Rain.md``): soft streaks in the air
before the eye and small splashes on whatever the picture shows there, both light added over the street.

A drop is seen by the lamps behind it: ``dropLight`` weighs each lamp by how nearly it stands behind the drop, so rain shows
round the lamps and over their columns and is lost in the dark, as it is at night. A splash asks the kept picture where the
ground is (``uSkin``), so it lands on road, paint, kerb, slab and iron alike. No two are alike: how strong, how wide, how
high, how many of its drops are seen and how long it stands all roll for themselves. Everything follows from the clock."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import LAMPS, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_water import PLACES_GLSL, STRIKES, WATER_MEMBERS

#: Streaks at the hardest rain; splashes at a time, and the parts of one (its veil of spray, then its drops). Each of the
#: music's strikes has some splashes of its own, the first ones.
STREAKS, SPLASHES, PARTS, STRIKE_SPLASHES = 44000, 2600, 9, 2
#: Instances of each draw (a strip of four vertices each).
#: The pour's own splashes come after the music's.
POUR_SPLASHES = 40
DRAWS = {"streaks": STREAKS, "splashes": (SPLASHES + POUR_SPLASHES + STRIKES * STRIKE_SPLASHES) * PARTS}
SAMPLERS = ("uSkin", "uStreet", "uReachA", "uReachB")
MEMBERS = "layout(std140, binding = 0) uniform ConcreteRain { mat4 uMatrix; vec2 u_resolution; " + VIEW_MEMBERS + " " + WATER_MEMBERS + " };\n"
BLOCK = (MEMBERS + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS)))
#: What every vertex stage of the falling water begins with.
VERTEX_HEAD = ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + BLOCK
           + f"const int PARTS = {PARTS}, STRIKES = {STRIKES}, STRIKE_SPLASHES = {STRIKE_SPLASHES}, POUR_SPLASHES = {POUR_SPLASHES};\nconst float STREAKS = {float(STREAKS)!r}, SPLASHES = {float(SPLASHES)!r};\n"
           + VIEW_GLSL + STREET_GLSL + PLACES_GLSL + """
layout(location = 0) out vec3 vPlace;      // across, along (-1 .. 1), what it is: 0 a streak, .3 a thrown drop, 1 a veil of spray
layout(location = 1) flat out vec4 vLight;      // its light, how far away it is
layout(location = 2) out vec2 vPixel;      // where on the view
layout(location = 3) flat out float vBody;      // how much of what is behind it it hides
vec3 roll(int n, int turn, int which) { return vec3(mixed(uvec3(n, turn, which)) >> 8) / 16777215.0; }
vec3 dropLight(vec3 p, vec3 v, vec4 ra, vec4 rb) {
    vec3 sum = vec3(0.016, 0.018, 0.021);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 to = LAMP[i].at - p; float far = length(to), c = max(dot(to / far, v), 0.0), c2 = c * c, c4 = c2 * c2, c16 = c4 * c4 * c4 * c4;
        sum += LIT(i) * PI * pow(LAMP[i].size / far, 2.0) * (0.008 + 0.16 * c4 + 3.2 * c16 * c4) * (i == 3 || i == 6 ? 0.34 : 1.0) * (i < 4 ? ra[i] : rb[i - 4]);
    }
    return sum;
}
vec2 pixelOf(vec3 p) { return viewPlace(p - u_street_eye.xyz) * u_street_size.x + 0.5 * u_street_size.xy; }
// A hit as heavy as it has to be to read from here: far ones throw more water than near ones.
float heavyAs(vec4 one) { return min(one.z * clamp(pow(length(one.xy - u_street_eye.xz) / 3.4, 1.4), 1.0, 3.2), 2.4); }
// How far the rain is past an ordinary one: a loud passage's.
float downpour() { return smoothstep(0.35, 0.95, u_water.y); }
void hide() { vPixel = vec2(0.0); gl_Position = vec4(2.0, 2.0, 2.0, 1.0); }
// A soft stroke from a to b (pixels), so wide to each side; what is thinner than a pixel is drawn a pixel wide and fainter.
float stroke(vec2 a, vec2 b, float wide) {
    float shown = max(wide, RAIN.w); vec2 along = b - a; float far = length(along); along = far > 1e-3 ? along / far : vec2(0.0, 1.0);
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = mix(a, b, 0.5 + 0.5 * corner.y) + along * corner.y * shown + vec2(-along.y, along.x) * corner.x * shown;
    vPlace.xy = corner; vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); return wide / shown;
}
""")
#: And every fragment stage that lights something itself.
LIT_GLSL = VIEW_GLSL + STREET_GLSL
HEAD = "#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + MEMBERS
FRAGMENT_HEAD = HEAD + BLOCK[len(MEMBERS):] + LIT_GLSL
_STREAKS = """
void main() {
    int n = gl_InstanceIndex; vBody = 0.0; vPlace = vec3(0.0); vLight = vec4(0.0);
    float shown = clamp(pow(u_water.y, 0.65) * STREAKS - float(n), 0.0, 60.0) / 60.0; if (shown <= 0.0) { hide(); return; }
    vec3 own = roll(n, 0, 91), way_ = roll(n, 1, 91); float away = mix(0.9, 26.0, pow(own.x, 1.15)), tall = away * u_street_size.y / u_street_size.x / u_street_eye.w * 1.25 + 0.5, pace = mix(6.5, 9.0, own.y);
    float turn = u_water.x * pace / tall + 17.0 * own.z; vec3 r = roll(n, int(mod(floor(turn), 65536.0)), 92);
    float c = cos(u_street_aim.x), s = sin(u_street_aim.x); vec3 ahead = vec3(s, 0.0, c), side = vec3(c, 0.0, -s);
    vec3 p = u_street_eye.xyz + ahead * away + side * (r.x - 0.5) * away / u_street_eye.w * 1.2; p.y += -away * tan(u_street_aim.y) + tall * (0.5 - fract(turn));
    if (p.y < 0.02) { hide(); return; }
    vec2 gust = p.xz * 0.35 + vec2(0.5, 0.2) * u_water.x; float curtain = smoothstep(0.25, 0.75, 0.65 * vnoise(gust) + 0.35 * vnoise(gust * 2.7 + 9.0));      // rain comes in curtains
    float bold = mix(0.16, BOLD.y, pow(way_.x, BOLD.x)) * mix(BOLD.z, 1.0, smoothstep(3.0, 8.0, away)) * mix(0.46, 0.44, smoothstep(1.5, 6.0, away)) * mix(1.0, 0.30, smoothstep(7.0, 20.0, away)) * smoothstep(0.5, 6.0, away + 1.5) * mix(0.45, 1.25, curtain);
    vec3 way = normalize(vec3(0.012 + 0.03 * (curtain - 0.5) + 0.060 * (way_.y - 0.5), -1.0, 0.01 + 0.03 * (way_.z - 0.5))), q = p - way * pace * mix(0.014, 0.040, r.z * r.z) * RAIN.y * (1.0 + 0.4 * downpour()) * clamp(away / 5.0, 0.30, 1.6), v = p - u_street_eye.xyz; float far = length(v); v /= far; if (STANDING > 0.0) q = p - way * min(length(p - q), 0.038 * away);
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.00040, 0.00085, r.y) * RAIN.x * mix(3.2, 2.0, smoothstep(1.5, 6.0, away)) * (1.0 + 0.10 * far) / far * u_street_eye.w * u_street_size.x);
    vec3 light = dropLight(p, v, vec4(1.0), vec4(1.0)) + VEIL * vec3(0.0045, 0.0053, 0.0058) * (0.4 + 0.9 * way_.y); light = mix(light, dot(light, vec3(0.33)) * vec3(0.97, 1.0, 1.02), mix(0.95, 0.50, smoothstep(0.25, 0.90, light.r))) * min(1.0, mix(0.42, 0.75, STANDING) / max(light.r, 1e-4)); if (STANDING > 0.0) light *= smoothstep(1.8, 4.5, away); vLight = vec4(light * thin * shown * bold * RAIN.z * (1.0 + 1.2 * downpour()) * (0.75 + 1.5 * u_pour.z * step(0.6, way_.z)) * smoothstep(0.7, 1.8, away) * clear(far), far);
}
"""
_SPLASHES = """
void main() {
    int whole = gl_InstanceIndex / PARTS, part = gl_InstanceIndex - PARTS * whole, first = STRIKES * STRIKE_SPLASHES; vBody = 0.0; vPlace = vec3(0.0); vLight = vec4(0.0);
    vec2 at; float age, strong, shown = 1.0, lit = 1.0; int turn = 0;
    if (whole < first) {      // the music's
        vec4 one = u_strikes[whole / STRIKE_SPLASHES]; if (one.z <= 0.0) { hide(); return; }
        turn = int(mod(floor(abs(one.x * 7919.0) + abs(one.y * 104729.0)), 65536.0)); vec3 r = roll(whole, turn, 81);
        at = one.xy + (r.xy - 0.5) * (0.06 + 0.16 * one.z); age = one.w - 0.05 * r.z * r.x; strong = sqrt(heavyAs(one)) * mix(0.7, 2.6, r.z); lit = 4.0;      // a hit's water stands in more light than the drizzle's
    } else if (whole < first + POUR_SPLASHES) {
        vec3 own = roll(whole, 0, 85); shown = clamp(u_pour.x * float(POUR_SPLASHES) - float(whole - first), 0.0, 1.0); if (shown <= 0.0) { hide(); return; }
        float every = mix(0.16, 0.34, own.x), now = u_water.x / every + 13.0 * own.y; turn = int(mod(floor(now), 65536.0)); age = fract(now) * every;
        vec3 r = roll(whole, turn, 86); float th = 6.2832 * r.x, out_ = 0.17 * sqrt(r.y) * (0.5 + 0.5 * min(u_pour.x, 1.5)); at = pourFoot(u_pour.x) + vec2(cos(th), sin(th)) * out_ + LIP_WAY.xz * out_ * 0.6; if (whole % 5 < 2) { vec2 g = vec2(0.505 + 0.10 * r.x, 2.95 + 0.85 * (r.y - 0.5)); at = g * mat2(0.9848, 0.1736, -0.1736, 0.9848); }      // and where it falls over the kerb into the grate
        strong = mix(0.35, 1.7, r.z * r.z * r.z) * (0.6 + 0.4 * u_pour.x); lit = 1.5;
    } else {
        float n = float(whole - first - POUR_SPLASHES); shown = clamp(u_water.y * SPLASHES - n, 0.0, 12.0) / 12.0; if (shown <= 0.0) { hide(); return; }
        vec3 own = roll(whole, 0, 82); float every = mix(0.45, 1.1, own.x), now = u_water.x / every + 13.0 * own.y; turn = int(mod(floor(now), 65536.0)); age = fract(now) * every;
        vec3 r = roll(whole, turn, 83); float away = mix(1.0, 10.0, pow(r.x, 0.8)), c = cos(u_street_aim.x), s = sin(u_street_aim.x);
        at = u_street_eye.xz + vec2(s, c) * away + vec2(c, -s) * (r.y - 0.5) * away / u_street_eye.w * 1.15; strong = mix(0.25, 2.1, pow(r.z, 5.0)) * mix(1.2, 0.8, r.x) * (1.0 + 0.45 * downpour()) * SPLASH.w; lit = SPLASH.x;
    }
    vec4 on = whole >= first + POUR_SPLASHES ? perch(roll(whole, turn, 87)) : vec4(0.0); if (on.w > 0.0) { at = on.xz; strong *= 0.7; }      // some fall on what stands about
    float lasts = 0.09 + 0.17 * strong; if (age < 0.0 || age > 2.2 * lasts) { hide(); return; }
    ivec2 pixel = ivec2(pixelOf(vec3(at.x, on.w > 0.0 ? on.y + 0.02 : 0.05, at.y))); if (any(lessThan(pixel, ivec2(0))) || any(greaterThanEqual(pixel, ivec2(u_street_size.xy)))) { hide(); return; }
    vec4 skin = texelFetch(uSkin, pixel, 0); if (dot(skin.xy, skin.xy) > 0.30 && on.w <= 0.0 || skin.w > 16.0) { hide(); return; }
    vec3 v = viewRay((vec2(pixel) + 0.5 - 0.5 * u_street_size.xy) / u_street_size.x), foot = u_street_eye.xyz + v * skin.w; if (on.w > 0.0 ? distance(foot, on.xyz) > 0.25 : foot.y > mix(0.3, 0.05, STANDING)) { hide(); return; }
    vec4 street = texelFetch(uStreet, pixel, 0), ra = vec4(0.55), rb = vec4(0.55); if (street.a > 0.05) { ra = texelFetch(uReachA, pixel, 0); rb = texelFetch(uReachB, pixel, 0); }
    vec3 r = roll(whole * 16 + part, turn, 84), light = dropLight(foot + vec3(0.0, 0.03, 0.0), v, ra, rb) * clear(skin.w) * shown * lit; if (whole >= first && whole < first + POUR_SPLASHES) light = mix(light, dot(light, vec3(0.33)) * vec3(0.90, 1.0, 1.08), 0.7); float scale = u_street_eye.w * u_street_size.x / skin.w, t = age / lasts;
    if (part == 0 && whole < first + POUR_SPLASHES) { hide(); return; }      // the hits' crowns and the pipe's foam are ``concrete_thrown``'s
    if (SPLASH.z > 0.0 && part == 0) {      // on standing water: one crown, drawn whole by the fragment (2 + which + how far on)
        float big = smoothstep(0.70, 1.7, strong); if (r.z > (big > 0.0 ? 0.45 : 0.85)) { hide(); return; } float R = max(mix(0.022, 0.034 * strong, big) * mix(0.75, 1.3, r.x) * scale, 1.4); vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = pixelOf(foot) + vec2(corner.x * 1.7, -(corner.y + 0.6)) * R;
        vPlace = vec3(corner, 2.0 + floor(r.y * 40.0) + (big > 0.5 ? 40.0 : 0.0) + clamp(t / 2.2, 0.01, 0.99)); vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); vLight = vec4(light * mix(1.0, 1.9, big) * mix(0.5, 1.2, fract(r.x * 17.0)), skin.w - 0.12); return; }
    if (part == 0) {      // a low veil of spray, wider than it is high, gone first
        float up = mix(0.014, 0.042, r.x) * strong * sqrt(t) * (1.6 - 0.6 * t), wide = mix(0.014, 0.036, r.y) * strong * (0.6 + sqrt(t)); vec2 a = pixelOf(foot);
        float thin = stroke(a, a - vec2((r.z - 0.5) * wide * scale, up * scale), wide * scale); vPlace.z = 1.0;
        vLight = vec4(light * thin * 0.20 / max(lit * 0.7, 1.0) * max(1.0 - t, 0.0) * smoothstep(0.0, 0.15, t), skin.w); return;
    }
    if (r.z > 0.35 + 0.5 * strong) { hide(); return; }      // some throw many, some hardly any
    float round_ = 2.0 * PI * (r.x + float(part) / float(PARTS)), out_ = mix(0.15, 0.75, r.y) * sqrt(strong) * SPLASH.y, rise = mix(0.55, 1.75, r.z / (0.35 + 0.5 * strong)) * sqrt(strong) ;
    vec3 way = vec3(cos(round_) * out_, rise, sin(round_) * out_), p = foot + way * age - vec3(0.0, 4.9 * age * age, 0.0), q = p - (way - vec3(0.0, 9.8 * age, 0.0)) * mix(0.0015, 0.0060, r.y * r.y); if (p.y < foot.y) { hide(); return; }
    if (SPLASH.z > 0.0 && (strong < 0.9 || part > 5)) { hide(); return; }
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0009, 0.0034, r.x * r.y * r.y) * (0.75 + 0.45 * strong) * scale);
    vPlace.z = 0.3; vLight = vec4(light * thin * 1.5 * smoothstep(2.2, 1.2, t), skin.w - 0.05);
}
"""

def vertex_text(name: str) -> str:
    """The vertex stage of one of ``DRAWS``."""
    return VERTEX_HEAD + {"streaks": _STREAKS, "splashes": _SPLASHES}[name]


def light_text() -> str:
    """The fragment all falling water shares: soft light, hidden by what stands before it (.7: a column, .9: a bubble)."""
    return """#version 440
layout(location = 0) in vec3 vPlace;
layout(location = 1) flat in vec4 vLight;
layout(location = 2) in vec2 vPixel;
layout(location = 3) flat in float vBody;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D uSkin;
float own(float a, float b) { return fract(sin(a * 127.1 + b * 311.7) * 43758.5453); }
// A drop's crown on standing water: a torn ring round a low wall of water, jets of every height with a bead at each tip.
float crown(vec2 q, float which, float t) {
    vec2 p = vec2(q.x * 1.7, q.y + 0.6); float px = max(fwidth(p.x), 1e-4), up = max(t * (2.0 - t), 0.0), gone = smoothstep(2.1, 0.9, t), sum = 0.0, full = which > 41.5 ? 1.0 : 0.0;      // most only break the skin: a torn rim and a drop or two
    vec2 e = vec2(p.x, p.y / 0.22); float r = length(e), front = 0.40 + 0.75 * t, turn = atan(e.y, e.x); sum += 0.40 * smoothstep(1.3 * px / 0.55, 0.0, abs(r - front) * mix(0.22, 1.0, abs(e.x) / max(r, 1e-3))) * (0.05 + 0.95 * smoothstep(0.50, 0.85, 0.5 + 0.5 * sin(turn * 3.0 + which * 7.0 + 2.0 * sin(turn * 2.0 + which)))) * gone;
    float own_ = own(which, 3.0), lip = (0.07 + 0.10 * own_ + 0.16 * full) * up * (0.55 + 0.5 * sin(p.x * 13.0 + which * 5.0) * sin(p.x * 7.0 + which) + 0.3 * sin(p.x * 31.0 + which)); lip = max(lip * sqrt(max(1.0 - p.x * p.x / 0.25, 0.0)), 0.01);      // a low wall of water, its edge ragged and bright
    sum += smoothstep(0.48, 0.20, abs(p.x)) * smoothstep(-0.09, -0.02, p.y) * (0.05 * smoothstep(lip, 0.4 * lip, p.y) + 0.42 * smoothstep(max(0.030, 1.2 * px), 0.0, abs(p.y - lip)) * (0.35 + 0.65 * step(0.0, sin(p.x * 17.0 + which * 3.0)))) * gone;
    for (int i = 0; i < 9; ++i) {      // what leaves it: loose drops, each its own way; a few still hang on a thread
        float a = own(float(i), which), b = own(float(i) + 9.0, which), c = own(float(i) + 21.0, which), from_ = (a - 0.5) * 0.70, high = (0.16 + 0.62 * b * b * (0.45 + 0.75 * full)) * max(up - 0.25 * c, 0.0); vec2 at = vec2(from_ + (a - 0.5) * (0.35 + 0.8 * c) * t, high);
        if (i < 3 && b > 0.35) { float s_ = clamp(p.y / max(high, 1e-3), 0.0, 1.0), mid_ = mix(from_, at.x, s_ * s_), thick = mix(0.050, 0.010, sqrt(s_)); sum += 0.40 * step(0.0, p.y + 0.01) * step(p.y, high) * smoothstep(1.0, 0.0, abs(p.x - mid_) / max(thick, 0.7 * px)) * min(thick / (0.7 * px), 1.0) * mix(0.9, 0.35, s_) * smoothstep(1.5, 0.6, t) * gone; }
        float bead = 0.010 + 0.034 * c * c * c; sum += 1.0 * step(0.25, fract(a * 7.0 + b)) * smoothstep(1.0, 0.3, length((p - at) * vec2(1.0, 0.75)) / max(bead, 0.8 * px)) * min(bead / (0.8 * px), 1.0) * gone; }
    return min(sum, 1.4);
}
void main() {
    vec2 q = vPlace.xy; float soft = vPlace.z > 1.5 ? crown(q, floor(vPlace.z), 2.2 * fract(vPlace.z)) : vPlace.z > 0.6 && vPlace.z < 0.8 ? (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * smoothstep(-1.0, -0.7, q.y) * smoothstep(1.0, 0.86, q.y) * (0.45 + 0.75 * smoothstep(0.1, 0.9, q.y)) : vPlace.z > 0.8 && vPlace.z < 0.95 ? smoothstep(1.0, 0.55, length(q)) * (0.45 + 0.75 * smoothstep(0.25, 0.85, length(q)) * smoothstep(0.7, -0.9, q.y)) : vPlace.z > 0.4 ? exp(-4.5 * dot(q, q)) * smoothstep(1.0, 0.5, length(q)) : vPlace.z > 0.2 ? smoothstep(1.0, 0.35, dot(q, q)) : (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * (1.0 - q.y * q.y);
    if (soft <= 0.0) discard;
    if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), textureSize(uSkin, 0) - 1), 0).w < vLight.w) discard;
    colour = vec4(vLight.rgb * soft, vBody * soft);
}
"""


__all__ = ["DRAWS", "PARTS", "SAMPLERS", "SPLASHES", "STREAKS", "light_text", "vertex_text"]
