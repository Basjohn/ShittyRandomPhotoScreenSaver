"""What falls in Concrete Rain and what it throws up (step 4, ``Docs/Tasks/Design/Concrete_Rain.md``): soft streaks in the air
before the eye and small splashes on whatever the picture shows there, both light added over the street.

A drop is seen by the lamps behind it: ``dropLight`` weighs each lamp by how nearly it stands behind the drop, so rain shows
round the lamps and over their columns and is lost in the dark, as it is at night. A splash asks the kept picture where the
ground is (``uSkin``), so it lands on road, paint, kerb, slab and iron alike. No two are alike: how strong, how wide, how
high, how many of its drops are seen and how long it stands all roll for themselves. Everything follows from the clock."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import LAMPS, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_water import PLACES_GLSL, STRIKE_GLSL, STRIKES, WATER_MEMBERS

#: Streaks at the hardest rain; splashes at a time, and the parts of one (its veil of spray, then its drops). Each of the
#: music's strikes has a splash of its own, the first ones: a heavy drop's crown.
STREAKS, SPLASHES, PARTS, STRIKE_SPLASHES = 44000, 2600, 9, 1
#: Instances of each draw (a strip of four vertices each).
#: The pour's own splashes come after the music's.
POUR_SPLASHES = 40
#: How many of the splashes on standing water are a heavy drop's crown, near and large.
GREAT = 9
#: A strike that throws more than this is a kick: its crown stands tall and is open at once. No snare's drop reaches it.
KICK_LEAST = 0.77
DRAWS = {"streaks": STREAKS, "splashes": (SPLASHES + POUR_SPLASHES + STRIKES * STRIKE_SPLASHES) * PARTS}
SAMPLERS = ("uSkin", "uStreet", "uReachA", "uReachB")
MEMBERS = "layout(std140, binding = 0) uniform ConcreteRain { mat4 uMatrix; vec2 u_resolution; " + VIEW_MEMBERS + " " + WATER_MEMBERS + " };\n"
BLOCK = (MEMBERS + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS)))
#: What every vertex stage of the falling water begins with.
VERTEX_HEAD = ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + BLOCK
           + f"const int PARTS = {PARTS}, STRIKES = {STRIKES}, STRIKE_SPLASHES = {STRIKE_SPLASHES}, POUR_SPLASHES = {POUR_SPLASHES}, GREAT = {GREAT};\nconst float KICK_LEAST = {KICK_LEAST!r}, STREAKS = {float(STREAKS)!r}, SPLASHES = {float(SPLASHES)!r};\n" + STRIKE_GLSL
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
    vec3 way = normalize(vec3(0.012 + 0.03 * (curtain - 0.5) + 0.060 * (way_.y - 0.5), -1.0, 0.01 + 0.03 * (way_.z - 0.5))), q = p - way * pace * mix(0.014, 0.040, r.z * r.z) * RAIN.y * (1.0 + 0.4 * downpour()) * clamp(away / 5.0, 0.30, 1.6), v = p - u_street_eye.xyz; float far = length(v); v /= far; if (STANDING > 0.0) q = p - way * min(length(p - q), 0.052 * away);
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.00040, 0.00085, r.y) * RAIN.x * mix(3.2, 2.0, smoothstep(1.5, 6.0, away)) * (1.0 + 0.10 * far) / far * u_street_eye.w * u_street_size.x);
    vec3 light = dropLight(p, v, vec4(1.0), vec4(1.0)) + VEIL * vec3(0.0045, 0.0053, 0.0058) * (0.4 + 0.9 * way_.y); light = mix(light, dot(light, vec3(0.33)) * vec3(0.97, 1.0, 1.02), mix(0.95, 0.50, smoothstep(0.25, 0.90, light.r))) * min(1.0, mix(0.42, 0.75, STANDING) / max(light.r, 1e-4)); if (STANDING > 0.0) light *= smoothstep(1.8, 4.5, away); vLight = vec4(light * thin * shown * bold * RAIN.z * (1.0 + 1.2 * downpour()) * (0.75 + 1.5 * u_pour.z * step(0.6, way_.z)) * smoothstep(0.7, 1.8, away) * clear(far), far);
}
"""
_SPLASHES = """
void main() {
    int whole = gl_InstanceIndex / PARTS, part = gl_InstanceIndex - PARTS * whole, first = STRIKES * STRIKE_SPLASHES; vBody = 0.0; vPlace = vec3(0.0); vLight = vec4(0.0);
    vec2 at; float age, strong, shown = 1.0, lit = 1.0; int turn = 0;
    if (whole < first) {      // the music's
        vec4 one = u_strikes[whole / STRIKE_SPLASHES]; if (one.z == 0.0) { hide(); return; } one.z = abs(one.z);
        turn = int(mod(floor(abs(one.x * 7919.0) + abs(one.y * 104729.0)), 65536.0)); at = one.xy; age = one.w; strong = heavyAs(one); lit = 4.0; if (STANDING <= 0.0) { vec2 pit = abs(TURN * at - vec2(0.86, 2.95)) - vec2(0.29, 0.40); if (max(pit.x, pit.y) < 0.0) { hide(); return; } }      // over the grate there is nothing to throw up
             // a hit's water stands in more light than the drizzle's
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
    bool great = SPLASH.z > 0.0 && whole >= first + POUR_SPLASHES && whole < first + POUR_SPLASHES + GREAT; if (great) { vec3 r = roll(whole, turn, 83); float away = mix(2.9, 6.4, r.x), c = cos(u_street_aim.x), s = sin(u_street_aim.x); at = u_street_eye.xz + vec2(s, c) * away + vec2(c, -s) * (r.y - 0.5) * away / u_street_eye.w * 0.95; strong = mix(1.1, 2.0, r.z); }      // a few heavy drops fall near
    vec4 on = !great && whole >= first + POUR_SPLASHES ? perch(roll(whole, turn, 87)) : vec4(0.0); if (on.w > 0.0) { at = on.xz; strong *= 0.7; }      // some fall on what stands about
    float lasts = whole < first ? 0.17 + 0.10 * strong : 0.09 + 0.17 * strong + (great ? 0.06 : 0.0); if (age < 0.0 || age > 2.2 * lasts) { hide(); return; }
    ivec2 pixel = ivec2(pixelOf(vec3(at.x, on.w > 0.0 ? on.y + 0.02 : 0.05, at.y))); if (any(lessThan(pixel, ivec2(0))) || any(greaterThanEqual(pixel, ivec2(u_street_size.xy)))) { hide(); return; }
    vec4 skin = texelFetch(uSkin, pixel, 0); if (dot(skin.xy, skin.xy) > 0.30 && on.w <= 0.0 || skin.w > 16.0) { hide(); return; }
    vec3 v = viewRay((vec2(pixel) + 0.5 - 0.5 * u_street_size.xy) / u_street_size.x), foot = u_street_eye.xyz + v * skin.w; if (on.w > 0.0 ? distance(foot, on.xyz) > 0.25 : foot.y > mix(0.3, 0.05, STANDING)) { hide(); return; }
    vec4 street = texelFetch(uStreet, pixel, 0), ra = vec4(0.55), rb = vec4(0.55); if (street.a > 0.05) { ra = texelFetch(uReachA, pixel, 0); rb = texelFetch(uReachB, pixel, 0); }
    vec3 r = roll(whole * 16 + part, turn, 84), light = dropLight(foot + vec3(0.0, 0.03, 0.0), v, ra, rb) * clear(skin.w) * shown * lit; if (whole >= first && whole < first + POUR_SPLASHES) light = mix(light, dot(light, vec3(0.33)) * vec3(0.90, 1.0, 1.08), 0.7); float scale = u_street_eye.w * u_street_size.x / skin.w, t = age / lasts;
    if (part == 0 && whole >= first && whole < first + POUR_SPLASHES) { hide(); return; }      // the pipe's foam is ``concrete_thrown``'s
    if (part == 0 && whole < first) {      // the music's crown: at once there, soon at its height, slow to fall
        vec4 hit_ = u_strikes[whole / STRIKE_SPLASHES]; bool kick = hit_.z > 0.0 && strikeOwn(hit_) > KICK_LEAST; t = 2.2 * pow(t / 2.2, kick ? 0.46 : 0.66); float wide = (0.080 + 0.200 * strong) * mix(0.88, 1.15, r.x), R = max(wide * scale, 2.0); vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = pixelOf(foot) + vec2(corner.x * 1.7, -(corner.y * 1.15 + 0.55)) * R; float cool = dot(light, vec3(0.30, 0.45, 0.25));
        vPlace = vec3(corner, (kick ? 242.0 : 202.0) + floor(r.y * 40.0) + clamp(t / 2.2, 0.01, 0.99)); vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); vec3 has_ = mix(light, vec3(0.88, 1.10, 1.24) * cool, STANDING > 0.0 ? 0.90 : 0.36) + vec3(0.030, 0.038, 0.044); vLight = vec4(STANDING > 0.0 ? min(has_, vec3(0.34)) : has_ * min(1.0, 0.46 / max(has_.x, max(has_.y, has_.z))), skin.w - 0.12 - 2.0 * wide); return; }      // on the street it keeps its lamp's colour however bright it is
    if (SPLASH.z > 0.0 && part == 0) {      // on standing water: one crown, drawn whole by the fragment (2 + which + how far on)
        float big = smoothstep(0.70, 1.7, strong); bool hard = on.w > 0.0 && on.y > 0.3, tall = on.w <= 0.0 && big <= 0.0 && fract(r.x * 29.0) > 0.86; if (great ? r.z > 0.8 : r.z > (hard ? 0.55 : big > 0.0 ? 0.45 : 0.85)) { hide(); return; } float wide = (hard ? 0.078 : tall ? 0.105 : mix(0.024 + 0.034 * r.y * r.y, 0.044 * strong, big)) * mix(0.75, 1.3, r.x); if (great) wide = 0.112 * strong * mix(0.85, 1.15, r.x); float R = max(wide * scale, 1.4); vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = pixelOf(foot) + vec2(corner.x * 1.7, -(corner.y * 1.15 + 0.55)) * R;
        vPlace = vec3(corner, 2.0 + floor(r.y * 40.0) + (great ? 160.0 : hard ? 80.0 : tall ? 120.0 : big > 0.5 ? 40.0 : 0.0) + clamp(t / 2.2, 0.01, 0.99)); vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); vLight = vec4(min(light * (hard ? 1.7 : tall ? 1.3 : mix(1.0, 1.4, big)), vec3(0.30)) * (great ? vec3(0.92, 1.12, 1.24) : vec3(mix(0.45, 1.15, fract(r.x * 17.0)))), skin.w - 0.12 - 2.0 * wide); return; }
    if (part == 0) {      // a low veil of spray, wider than it is high, gone first
        float up = mix(0.014, 0.042, r.x) * strong * sqrt(t) * (1.6 - 0.6 * t), wide = mix(0.014, 0.036, r.y) * strong * (0.6 + sqrt(t)); vec2 a = pixelOf(foot);
        float thin = stroke(a, a - vec2((r.z - 0.5) * wide * scale, up * scale), wide * scale); vPlace.z = 1.0;
        vLight = vec4(light * thin * 0.20 / max(lit * 0.7, 1.0) * max(1.0 - t, 0.0) * smoothstep(0.0, 0.15, t), skin.w); return;
    }
    if (r.z > 0.35 + 0.5 * strong) { hide(); return; }      // some throw many, some hardly any
    float round_ = 2.0 * PI * (r.x + float(part) / float(PARTS)), out_ = mix(0.15, 0.75, r.y) * sqrt(strong) * SPLASH.y, rise = mix(0.55, 1.75, r.z / (0.35 + 0.5 * strong)) * sqrt(strong) ;
    vec3 way = vec3(cos(round_) * out_, rise, sin(round_) * out_), p = foot + way * age - vec3(0.0, 4.9 * age * age, 0.0), q = p - (way - vec3(0.0, 9.8 * age, 0.0)) * mix(0.0015, 0.0060, r.y * r.y); if (p.y < foot.y) { hide(); return; }
    if (SPLASH.z > 0.0 && whole >= first && (great || strong < 0.9 || part > 5)) { hide(); return; }
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0009, SPLASH.z > 0.0 ? 0.0017 : 0.0034, r.x * r.y * r.y) * (0.75 + 0.45 * strong) * scale);
    vPlace.z = 0.3; vLight = vec4((SPLASH.z > 0.0 ? min(light, vec3(0.20)) : light) * thin * 1.5 * smoothstep(2.2, 1.2, t), skin.w - 0.05);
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
float own(float a, float b) { precise float n = a * 127.1 + b * 311.7; return fract(sin(n) * 43758.5453); }      // exact: both sides of a cell must get one number, or what is woven of it is cut there
float waver(vec2 p) { vec2 c = floor(p), f = p - c; f *= f * (3.0 - 2.0 * f); return mix(mix(own(c.x, c.y), own(c.x + 1.0, c.y), f.x), mix(own(c.x, c.y + 1.0), own(c.x + 1.0, c.y + 1.0), f.x), f.y); }
float line_(float off, float thick, float px) { return smoothstep(1.0, 0.1, abs(off) / max(thick, px)) * min(thick / px, 1.0); }
float body(vec2 p, float which, float t, float px, float full) {      // the water itself, over its own foot: p in splash widths. Jets of unequal height leave a ring seen from the side and lean apart; a torn low sheet joins them; most splashes are three or four short ones
    bool tall = which > 121.5, hard = which > 81.5 && !tall; float up = max(t * (2.0 - t), 0.0), a = own(which, 3.0), b = own(which, 5.0), c = own(which, 7.0), sum = 0.0, ring = (full > 0.5 ? 0.17 + 0.10 * c : tall ? 0.05 + 0.03 * c : 0.05 + 0.09 * c) * (0.70 + 0.40 * min(t, 1.4)), power = hard ? 0.34 : tall ? 0.95 + 0.35 * b : full > 0.5 ? 0.30 + 0.55 * b * b : a < 0.45 ? 0.05 : a < 0.70 ? 0.16 + 0.12 * b : 0.34 + 0.60 * b * b; p.x -= (own(which, 9.0) - 0.5) * 0.50 * max(p.y, 0.0); int jets = hard ? 2 : tall ? 2 : full > 0.5 ? 4 + int(4.9 * c) : a < 0.45 ? 0 : a < 0.70 ? 2 : 1 + int(2.9 * c), drops = hard ? 7 : tall ? 4 : full > 0.5 ? 9 : a < 0.45 ? 2 : 5; if (!hard) sum += (a < 0.70 ? 0.34 : 0.20) * smoothstep(1.0, 0.15, length(vec2(p.x / (1.35 * ring + 0.02), p.y / ((a < 0.45 ? 0.05 : 0.11) * up + 0.02)))) * step(0.0, p.y) * (0.45 + 0.9 * waver(vec2(p.x * 19.0 + which, p.y * 11.0))) * smoothstep(1.7, 0.7, t);
    for (int i = 0; i < jets; ++i) {
        float e = own(float(i) + 11.0, which), f = own(float(i) + 23.0, which), g = own(float(i) + 37.0, which), round_ = 6.2832 * (float(i) + 0.9 * e) / float(jets), high = power * (tall ? 0.70 + 0.45 * f : 0.22 + 1.05 * f * f) * max(up - 0.35 * g * t, 0.0) + 1e-3; vec2 foot = ring * vec2(cos(round_), -0.24 * sin(round_)), way = vec2(cos(round_) * (0.02 + 0.22 * g) * high + 0.05 * (e - 0.5) * up, high), q = p - foot;
        float s_ = clamp(dot(q, way) / dot(way, way), 0.0, 1.0); float curl = cos(round_) * (0.10 + 0.50 * e) * high; q.x -= curl * s_ * s_; q.x += 0.04 * (waver(vec2(6.0 * s_ + which, float(i))) - 0.5) * s_; float thick = mix(tall ? 0.060 : 0.085, tall ? 0.012 : 0.017, pow(s_, 0.5)) * (0.6 + 0.6 * g), whole_ = mix(1.0, smoothstep(0.30, 0.62, waver(vec2(7.0 * s_ - 1.5 * t + 3.0 * which, 5.0 + float(i)))), smoothstep(0.25, 0.8, s_));      // it curls over, and near its tip it is already coming apart
        sum += (0.16 + 0.34 * g) * (0.70 + 0.30 * sin(round_)) * line_(length(q - way * s_), thick, px) * whole_ * smoothstep(0.0, 0.30, s_) * (1.0 - 0.40 * s_) * smoothstep(1.8, 0.8, t);
        float bead = 0.010 + 0.015 * g * f; sum += 0.55 * f * smoothstep(1.0, 0.1, length(p - foot - way * (1.04 + 0.45 * g * smoothstep(0.5, 1.6, t)) - vec2(curl, 0.0)) / max(bead, px)) * min(bead * bead / (px * px), 1.0); }
    float x = p.x / (1.06 * ring); if (abs(x) < 1.0) { float arc = sqrt(1.0 - x * x);
        for (int k = 0; k < 2; ++k) { float y = p.y + (k == 0 ? 0.24 : -0.24) * ring * arc, tall = power * up * (full > 0.5 ? 0.62 : 0.40) * smoothstep(0.25, 0.75, waver(vec2(3.1 * x + 9.0 * float(k) + which, 0.7 * t))) * (0.5 + 0.8 * waver(vec2(4.5 * x + which, 5.0 + float(k)))) + 1e-3; sum += (k == 0 ? 0.20 : 0.11) * smoothstep(0.0, 0.35 * tall, y) * smoothstep(tall + px, 0.35 * tall, y) * (0.35 + 1.0 * waver(vec2(4.0 * x + which, 9.0 * p.y))) * smoothstep(0.0, 0.35, arc) * smoothstep(1.5, 0.6, t); } }
    for (int i = 0; i < drops; ++i) {      // and a few fine drops over it, falling back
        float e = own(float(i) + 51.0, which), f = own(float(i) + 67.0, which), g = own(float(i) + 83.0, which), bead = 0.006 + 0.012 * g * g * g; vec2 at = vec2((e - 0.5) * (0.20 + (0.45 + 0.75 * g) * t), (0.05 + (0.9 * power + 0.25) * f) * up - 0.10 * t * t * g); sum += step(0.0, at.y) * (0.25 + 0.55 * g) * smoothstep(1.0, 0.1, length(p - at) / max(bead, px)) * min(bead * bead / (px * px), 1.0); }
    return sum;
}
float great(vec2 p, float which, float t, float px) {      // a heavy drop's crown: a thin wall of water round its foot, higher here and lower there, that draws out into fingers; each lets a bead go, and at the end the middle leaps
    float up = max(t * (2.1 - t), 0.0) / 1.10, a = own(which, 3.0), many = 6.0 + floor(4.9 * own(which, 7.0)), r0 = 0.22 + 0.09 * a + 0.05 * t, high = (which > 241.5 ? 0.54 + 0.12 * own(which, 5.0) : which > 201.5 ? 0.34 + 0.12 * own(which, 5.0) : 0.34 + 0.30 * own(which, 5.0)) * up + 1e-3, sum = 0.0; p.x -= (own(which, 9.0) - 0.5) * 0.40 * max(p.y, 0.0); p.x += 0.020 * (waver(vec2(p.y * 9.0, which)) - 0.5);
    float s_ = clamp(p.y / (1.5 * high), 0.0, 1.0), wide = r0 * (0.72 + 0.16 * smoothstep(0.08, -0.05, p.y) + (0.56 + 0.34 * t) * pow(s_, 1.6)), x = p.x / wide, arc = sqrt(max(1.0 - x * x, 0.0)), in_ = smoothstep(1.0, 0.96, abs(x)) * step(-0.12, p.y);
    for (int k = 0; k < 2; ++k) { float side = k == 0 ? -1.0 : 1.0, y = p.y - side * 0.22 * wide * arc, th = atan(side * arc, clamp(x, -1.0, 1.0)), n_ = th / 6.2832 * many + a, jig = 0.34 * (waver(vec2(1.3 * n_, which)) - 0.5), f = abs(fract(n_ + jig) - 0.5) * 2.0, h_ = own(floor(n_ + jig) + 3.0, which); if (which > 241.5) h_ = 0.40 + 0.60 * h_; float top = high * (0.24 + 0.56 * waver(vec2(1.7 * n_ + which, 2.0)) + (0.16 + 0.80 * h_ * h_) * pow(1.0 - f, mix(1.8, 4.0, own(floor(n_ + jig) + 9.0, which)))), v = y / top, of_ = clamp(px / top * (1.0 + 0.16 * high * many / (wide * max(arc, 0.25))), 0.02, 0.7);
        float film = smoothstep(-0.02, 0.40, v + 0.12 * (waver(vec2(4.0 * n_ + which, 9.0)) - 0.5)) * smoothstep(1.0 + of_, 0.92 - 0.5 * of_, v), veins = pow(waver(vec2(6.5 * n_ + which, 1.1 * v)), 2.0) * (0.25 + 1.5 * waver(vec2(2.2 * n_ + 4.0, 2.4 * v + which))), lip = exp(-pow((v - 0.92) / (0.07 + of_), 2.0)) * 0.12 / (0.07 + of_);
        sum += in_ * (k == 0 ? 1.0 : 0.50) * film * (0.018 + 0.46 * veins * (0.45 + 0.55 * (1.0 - arc)) * smoothstep(0.02, 0.30, arc) + 0.15 * lip * pow(waver(vec2(3.1 * n_ + 7.0, which + 2.0 * v)), 2.0) * 2.2) * mix(1.0, smoothstep(0.34, 0.60, waver(vec2(3.0 * n_ + which, 4.0 * v + 2.0 * t))), smoothstep(0.5, 1.6, t)); }
    for (int i = 0; i < int(many); ++i) {      // each finger's bead, and one that has left it
        float e = own(float(i) + 11.0, which), f = own(float(i) + 23.0, which), h_ = own(float(i) + 3.0, which), th = 6.2832 * (float(i) + 0.5 - a) / many, tip = high * (0.62 + 0.80 * h_ * h_), out_ = r0 * (1.24 + 0.34 * t); vec2 at = vec2(cos(th) * out_, tip + 0.22 * out_ * sin(th));
        float bead = 0.010 + 0.012 * e; sum += 0.50 * smoothstep(1.0, 0.15, length((p - at) * vec2(1.0, 0.75)) / max(bead, px)) * min(bead * bead / (px * px), 1.0) * smoothstep(0.15, 0.5, t);
        at = vec2(cos(th) * (out_ + 0.22 * f * t), tip * (1.12 + 0.75 * f * min(t, 1.2)) - 0.10 * t * t); bead = 0.006 + 0.011 * f * f; sum += step(0.0, at.y) * step(0.25, e) * 0.60 * smoothstep(1.0, 0.1, length(p - at) / max(bead, px)) * min(bead * bead / (px * px), 1.0) * smoothstep(0.35, 0.8, t); }
    float late = clamp(t - 0.95, 0.0, 1.0), jet = (0.50 + 0.5 * own(which, 13.0)) * late * (2.0 - late); if (jet > 0.0 && p.y > 0.0) { float v = p.y / jet; sum += smoothstep(0.0, 0.25, late) * (0.36 * line_(p.x - 0.012 * sin(5.0 * v + which), mix(0.036, 0.010, sqrt(clamp(v, 0.0, 1.0))), px) * smoothstep(1.0, 0.92, v) * smoothstep(0.0, 0.2, v) + 0.50 * smoothstep(1.0, 0.2, length(p - vec2(0.0, jet * 1.05)) / max(0.018, px))); }
    return sum * (which > 201.5 ? 1.0 : smoothstep(0.0, 0.12, t));
}
float crown(vec2 q, float which, float t, float across) {      // one splash on standing water: what stands up, the torn ring round its foot, and both again in the water under it
    vec2 p = vec2(q.x * 1.7, q.y * 1.15 + 0.55); float px = max(across, 1e-4), full = which > 41.5 && which < 81.5 ? 1.0 : 0.0, wet = which < 81.5 || which > 121.5 ? 1.0 : 0.0, gone = smoothstep(2.1, 0.9, t), sum = (which > 161.5 ? great(p, which, t, px) : body(p, which, t, px, full)) * gone;
    if (p.y < 0.02 && wet > 0.5) sum += 0.30 * gone * body(vec2(p.x + 0.05 * (waver(vec2(which, p.y * 22.0)) - 0.5), -p.y * 1.4), which, t, 1.6 * px, full) * (which > 161.5 ? 0.0 : 1.0) * smoothstep(0.30, 0.62, waver(vec2(p.x * 2.0 + which, p.y * 26.0)));
    vec2 e = vec2(p.x, p.y / 0.24); float r = length(e), turn = atan(e.y, e.x); r *= 1.0 + 0.10 * (waver(vec2(turn * 1.3 + which, 4.0)) - 0.5); float near_ = abs(r - (which > 121.5 ? 0.18 + 0.30 * t : 0.32 + 0.56 * t)) * mix(which > 201.5 ? 0.60 : 0.24, 1.0, abs(e.x) / max(r, 1e-3)), torn = smoothstep(0.48, 0.80, waver(vec2(turn * 1.9 + 5.0 * which, 1.5 * t))) * smoothstep(1.7, 0.3, t); if (which > 201.5) { vec2 way_ = e / max(r, 1e-3); float loose = waver(way_ * 2.3 + which), fine_ = waver(way_ * 7.0 + 3.0 * which + 0.8 * t); r += 0.050 * (loose - 0.5) + 0.022 * (fine_ - 0.5); float at_ = r - (0.18 + 0.30 * t), lies_ = mix(0.60, 1.0, abs(way_.x)); near_ = min(abs(at_) * lies_, abs(at_ + 0.075 + 0.03 * loose) * lies_ + 0.022 * smoothstep(0.75, 0.35, fine_) + 0.008); torn = (0.18 + 0.82 * smoothstep(0.22, 0.74, loose) * (0.45 + 0.75 * fine_)) * smoothstep(1.9, 0.5, t); }      // the music's own crown stands in a whole ring and a fainter lap inside it, strong here and all but gone there
    sum += wet * 0.30 * smoothstep(1.9 * px + 0.03 * t, 0.0, near_) * (0.02 + 0.98 * torn) * gone + 0.30 * smoothstep(0.42, 0.10, r) * smoothstep(0.52, 0.80, waver(p * vec2(26.0, 70.0) + which)) * smoothstep(1.2, 0.2, t);
    return min(1.7 * sum, 0.95);
}
void main() {
    vec2 q = vPlace.xy; float across = 2.89 * fwidth(q.x);      // a pixel in splash widths, taken before any branch
    float soft = vPlace.z > 1.5 ? crown(q, floor(vPlace.z), 2.2 * fract(vPlace.z), across) : vPlace.z > 0.6 && vPlace.z < 0.8 ? (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * smoothstep(-1.0, -0.7, q.y) * smoothstep(1.0, 0.86, q.y) * (0.45 + 0.75 * smoothstep(0.1, 0.9, q.y)) : vPlace.z > 0.8 && vPlace.z < 0.95 ? smoothstep(1.0, 0.55, length(q)) * (0.45 + 0.75 * smoothstep(0.25, 0.85, length(q)) * smoothstep(0.7, -0.9, q.y)) : vPlace.z > 0.4 ? exp(-4.5 * dot(q, q)) * smoothstep(1.0, 0.5, length(q)) : vPlace.z > 0.2 ? smoothstep(1.0, 0.35, dot(q, q)) : (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * (1.0 - q.y * q.y);
    if (soft <= 0.0) discard;
    if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), textureSize(uSkin, 0) - 1), 0).w < vLight.w) discard;
    colour = vec4(vLight.rgb * soft, vBody * soft);
}
"""


__all__ = ["DRAWS", "KICK_LEAST", "PARTS", "SAMPLERS", "SPLASHES", "STREAKS", "light_text", "vertex_text"]
