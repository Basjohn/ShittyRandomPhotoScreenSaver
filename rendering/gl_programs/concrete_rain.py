"""What falls in Concrete Rain and what it throws up (step 4, ``Docs/Tasks/Design/Concrete_Rain.md``): soft streaks in the air
before the eye and small splashes on whatever the picture shows there, both light added over the street.

A drop is seen by the lamps behind it: ``dropLight`` weighs each lamp by how nearly it stands behind the drop, so rain shows
round the lamps and over their columns and is lost in the dark, as it is at night. A splash asks the kept picture where the
ground is (``uSkin``), so it lands on road, paint, kerb, slab and iron alike. No two are alike: how strong, how wide, how
high, how many of its drops are seen and how long it stands all roll for themselves. Everything follows from the clock."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import LAMPS, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_water import STRIKES, WATER_MEMBERS

#: Streaks at the hardest rain; splashes at a time, and the parts of one (its veil of spray, then its drops). Each of the
#: music's strikes has some splashes of its own, the first ones.
STREAKS, SPLASHES, PARTS, STRIKE_SPLASHES = 7000, 2600, 9, 3
#: Instances of each draw (a strip of four vertices each).
DRAWS = {"streaks": STREAKS, "splashes": (SPLASHES + STRIKES * STRIKE_SPLASHES) * PARTS}
SAMPLERS = ("uSkin", "uStreet", "uReachA", "uReachB")
_BLOCK = ("layout(std140, binding = 0) uniform ConcreteRain { mat4 uMatrix; vec2 u_resolution; " + VIEW_MEMBERS + " " + WATER_MEMBERS + " };\n"
          + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS)))
_VERTEX = ("#version 440\n#define STREET_VOLUME\n" + _BLOCK
           + f"const int PARTS = {PARTS}, STRIKES = {STRIKES}, STRIKE_SPLASHES = {STRIKE_SPLASHES};\nconst float STREAKS = {float(STREAKS)!r}, SPLASHES = {float(SPLASHES)!r};\n"
           + VIEW_GLSL + STREET_GLSL + """
layout(location = 0) out vec3 vPlace;      // across, along (-1 .. 1), what it is: 0 a drop, 1 a veil of spray
layout(location = 1) flat out vec4 vLight;      // its light, how far away it is
layout(location = 2) out vec2 vPixel;      // where on the view
vec3 roll(int n, int turn, int which) { return vec3(mixed(uvec3(n, turn, which)) >> 8) / 16777215.0; }
vec3 dropLight(vec3 p, vec3 v, vec4 ra, vec4 rb) {
    vec3 sum = vec3(0.010, 0.014, 0.022);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 to = LAMP[i].at - p; float far = length(to), c = max(dot(to / far, v), 0.0), c2 = c * c, c4 = c2 * c2, c16 = c4 * c4 * c4 * c4;
        sum += LAMP[i].light * u_lamp_levels[i >> 2][i & 3] * PI * pow(LAMP[i].size / far, 2.0) * (0.022 + 0.30 * c4 + 1.5 * c16 * c4) * (i < 4 ? ra[i] : rb[i - 4]);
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
    vec3 own = roll(n, 0, 91); float away = mix(0.8, 15.0, pow(own.x, 1.25)), tall = away * u_street_size.y / u_street_size.x / u_street_eye.w * 1.25 + 0.5, pace = mix(6.5, 9.0, own.y);
    float turn = u_water.x * pace / tall + 17.0 * own.z; vec3 r = roll(n, int(mod(floor(turn), 65536.0)), 92);
    float c = cos(u_street_aim.x), s = sin(u_street_aim.x); vec3 ahead = vec3(s, 0.0, c), side = vec3(c, 0.0, -s);
    vec3 p = u_street_eye.xyz + ahead * away + side * (r.x - 0.5) * away / u_street_eye.w * 1.2; p.y += -away * tan(u_street_aim.y) + tall * (0.5 - fract(turn));
    if (p.y < 0.02) { hide(); return; }
    vec3 way = normalize(vec3(0.045 + 0.03 * (r.y - 0.5), -1.0, 0.02)), q = p - way * pace * mix(0.010, 0.022, r.z), v = p - u_street_eye.xyz; float far = length(v); v /= far;
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0007, 0.0014, r.y) / far * u_street_eye.w * u_street_size.x);
    vLight = vec4(dropLight(p, v, vec4(1.0), vec4(1.0)) * thin * shown * 0.55 * smoothstep(0.7, 1.8, away) * clear(far), far);
}
"""
_SPLASHES = """
void main() {
    int whole = gl_InstanceIndex / PARTS, part = gl_InstanceIndex - PARTS * whole, first = STRIKES * STRIKE_SPLASHES; vPlace = vec3(0.0); vLight = vec4(0.0);
    vec2 at; float age, strong, shown = 1.0; int turn = 0;
    if (whole < first) {      // the music's
        vec4 one = u_strikes[whole / STRIKE_SPLASHES]; if (one.z <= 0.0) { hide(); return; }
        turn = int(mod(floor(abs(one.x * 7919.0) + abs(one.y * 104729.0)), 65536.0)); vec3 r = roll(whole, turn, 81);
        at = one.xy + (r.xy - 0.5) * 0.07; age = one.w - 0.03 * r.z; strong = one.z * mix(0.9, 1.5, r.z);
    } else {
        float n = float(whole - first); shown = clamp(u_water.y * SPLASHES - n, 0.0, 12.0) / 12.0; if (shown <= 0.0) { hide(); return; }
        vec3 own = roll(whole, 0, 82); float every = mix(0.45, 1.1, own.x), now = u_water.x / every + 13.0 * own.y; turn = int(mod(floor(now), 65536.0)); age = fract(now) * every;
        vec3 r = roll(whole, turn, 83); float away = mix(1.0, 10.0, pow(r.x, 0.8)), c = cos(u_street_aim.x), s = sin(u_street_aim.x);
        at = u_street_eye.xz + vec2(s, c) * away + vec2(c, -s) * (r.y - 0.5) * away / u_street_eye.w * 1.15; strong = mix(0.30, 1.25, r.z * r.z * r.z);
    }
    float lasts = 0.09 + 0.17 * strong; if (age < 0.0 || age > 2.2 * lasts) { hide(); return; }
    ivec2 pixel = ivec2(pixelOf(vec3(at.x, 0.05, at.y))); if (any(lessThan(pixel, ivec2(0))) || any(greaterThanEqual(pixel, ivec2(u_street_size.xy)))) { hide(); return; }
    vec4 skin = texelFetch(uSkin, pixel, 0); if (dot(skin.xy, skin.xy) > 0.30 || skin.w > 16.0) { hide(); return; }
    vec3 v = viewRay((vec2(pixel) + 0.5 - 0.5 * u_street_size.xy) / u_street_size.x), foot = u_street_eye.xyz + v * skin.w; if (foot.y > 0.3) { hide(); return; }
    vec4 street = texelFetch(uStreet, pixel, 0), ra = vec4(0.55), rb = vec4(0.55); if (street.a > 0.05) { ra = texelFetch(uReachA, pixel, 0) / street.a; rb = texelFetch(uReachB, pixel, 0) / street.a; }
    vec3 r = roll(whole * 16 + part, turn, 84), light = dropLight(foot + vec3(0.0, 0.03, 0.0), v, ra, rb) * clear(skin.w) * shown; float scale = u_street_eye.w * u_street_size.x / skin.w, t = age / lasts;
    if (part == 0) {      // a low veil of spray, wider than it is high, gone first
        float up = mix(0.014, 0.042, r.x) * strong * sqrt(t) * (1.6 - 0.6 * t), wide = mix(0.014, 0.036, r.y) * strong * (0.6 + sqrt(t)); vec2 a = pixelOf(foot);
        float thin = stroke(a, a - vec2((r.z - 0.5) * wide * scale, up * scale), wide * scale); vPlace.z = 1.0;
        vLight = vec4(light * thin * 0.60 * max(1.0 - t, 0.0) * smoothstep(0.0, 0.15, t), skin.w); return;
    }
    if (r.z > 0.35 + 0.5 * strong) { hide(); return; }      // some throw many, some hardly any
    float round_ = 2.0 * PI * (r.x + float(part) / float(PARTS)), out_ = mix(0.15, 0.75, r.y) * sqrt(strong), rise = mix(0.55, 1.75, r.z / (0.35 + 0.5 * strong)) * sqrt(strong);
    vec3 way = vec3(cos(round_) * out_, rise, sin(round_) * out_), p = foot + way * age - vec3(0.0, 4.9 * age * age, 0.0), q = p - (way - vec3(0.0, 9.8 * age, 0.0)) * 0.009; if (p.y < foot.y) { hide(); return; }
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0009, 0.0030, r.x * r.y) * (0.7 + 0.5 * strong) * scale);
    vLight = vec4(light * thin * 1.3 * smoothstep(2.2, 1.2, t), skin.w - 0.05);
}
"""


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
void main() {
    vec2 q = vPlace.xy; float soft = vPlace.z > 0.5 ? exp(-4.5 * dot(q, q)) * smoothstep(1.0, 0.5, length(q)) : (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * (1.0 - q.y * q.y);
    if (soft <= 0.0) discard;
    if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), textureSize(uSkin, 0) - 1), 0).w < vLight.w) discard;
    colour = vec4(vLight.rgb * soft, 0.0);
}
"""


__all__ = ["DRAWS", "PARTS", "SAMPLERS", "SPLASHES", "STREAKS", "light_text", "vertex_text"]
