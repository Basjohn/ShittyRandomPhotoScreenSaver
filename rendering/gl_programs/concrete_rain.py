"""What falls in Concrete Rain and what it throws up (step 4, ``Docs/Tasks/Design/Concrete_Rain.md``): soft streaks in the air
before the eye and small splashes on whatever the picture shows there, both light added over the street.

A drop is seen by the lamps behind it: ``dropLight`` weighs each lamp by how nearly it stands behind the drop, so rain shows
round the lamps and over their columns and is lost in the dark, as it is at night. A splash asks the kept picture where the
ground is (``uSkin``), so it lands on road, paint, kerb, slab and iron alike. No two are alike: how strong, how wide, how
high, how many of its drops are seen and how long it stands all roll for themselves. Everything follows from the clock."""
from __future__ import annotations

from rendering.gl_programs import concrete_splash as splash
from rendering.gl_programs.concrete_street import LAMPS, LIVE_GLSL, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_water import CLOCKS_GLSL, PLACES_GLSL, STRIKE_GLSL, STRIKES, WATER_MEMBERS

#: Streaks at the hardest rain; splashes at a time, and the parts of one (its veil of spray, then its drops). Each of the
#: music's strikes has a splash of its own, the first ones: a heavy drop's crown.
STREAKS, SPLASHES, PARTS, STRIKE_SPLASHES = 44000, 2600, 9, 9
#: Instances of each draw (a strip of four vertices each).
#: The pour's own splashes come after the music's.
POUR_SPLASHES = 40
#: How many of the splashes on standing water are a heavy drop's crown, near and large.
GREAT = 9
#: A strike that throws more than this is a kick: its crown stands tall and is open at once. No snare's drop reaches it.
KICK_LEAST = 0.77
DRAWS = {"streaks": STREAKS, "splashes": (SPLASHES + POUR_SPLASHES + STRIKES * STRIKE_SPLASHES) * PARTS}
SAMPLERS = ("uSkin", "uStreet", "uReachA", "uReachB")
MEMBERS = "layout(std140, binding = 0) uniform ConcreteRain { mat4 uMatrix; vec2 u_resolution; " + VIEW_MEMBERS + " " + WATER_MEMBERS + " };\n" + CLOCKS_GLSL
BLOCK = (MEMBERS + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS)))
#: The street's noise worked out, gone round where the kept table goes round (``clockRuns``): the same numbers within 512 of 0.
#: ``BORN``: where something that ran with the clock was when what is now ``age`` old began.
ROUND_NOISE_GLSL = """
#define BORN(pace) (clockRuns(SECONDS, pace) - (pace) * age)
int roundCell(int c) { return ((c + 512) & 1023) - 512; }
float roundNoise(vec2 p) { ivec2 c = ivec2(floor(p)); vec2 f = p - vec2(c); f = f * f * (3.0 - 2.0 * f); float r = 0.0;
    for (int i = 0; i < 4; ++i) { ivec2 o = ivec2(i & 1, i >> 1); vec2 w = mix(1.0 - f, f, vec2(o)); r += w.x * w.y * h3(ivec3(roundCell(c.x + o.x), roundCell(c.y + o.y), 7)).x; } return r; }
float roundNoise3(vec3 p) { ivec3 c = ivec3(floor(p)); vec3 f = p - vec3(c); f = f * f * (3.0 - 2.0 * f); float r = 0.0;
    for (int i = 0; i < 8; ++i) { ivec3 o = ivec3(i & 1, (i >> 1) & 1, i >> 2), at = c + o; vec3 w = mix(1.0 - f, f, vec3(o)); r += w.x * w.y * w.z * h3(ivec3(roundCell(at.x), roundCell(at.y), roundCell(at.z))).x; } return r; }
"""
#: What every vertex stage of the falling water begins with.
VERTEX_HEAD = ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + BLOCK
           + f"const int PARTS = {PARTS}, STRIKES = {STRIKES}, STRIKE_SPLASHES = {STRIKE_SPLASHES}, POUR_SPLASHES = {POUR_SPLASHES}, GREAT = {GREAT};\nconst float KICK_LEAST = {KICK_LEAST!r}, STREAKS = {float(STREAKS)!r}, SPLASHES = {float(SPLASHES)!r};\n" + STRIKE_GLSL
           + VIEW_GLSL + LIVE_GLSL + STREET_GLSL + ROUND_NOISE_GLSL + PLACES_GLSL + """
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
// And how far it is a drizzle: fine short threads that fall evenly, none much bolder than the next, and no heavy drop among them.
float drizzle() { return smoothstep(0.36, 0.16, HARD); }
void hide() { vPixel = vec2(0.0); gl_Position = vec4(2.0, 2.0, 2.0, 1.0); }
// A soft stroke from a to b (pixels), so wide to each side; what is thinner than a pixel is drawn a pixel wide and fainter.
float stroke(vec2 a, vec2 b, float wide) {
    float shown = max(wide, RAIN.w); vec2 along = b - a; float far = length(along); along = far > 1e-3 ? along / far : vec2(0.0, 1.0);
    vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = mix(a, b, 0.5 + 0.5 * corner.y) + along * corner.y * shown + vec2(-along.y, along.x) * corner.x * shown;
    vPlace.xy = corner; vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); return wide / shown;
}
""")
#: And every fragment stage that lights something itself.
LIT_GLSL = VIEW_GLSL + LIVE_GLSL + STREET_GLSL + ROUND_NOISE_GLSL
HEAD = "#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n" + MEMBERS
FRAGMENT_HEAD = HEAD + BLOCK[len(MEMBERS):] + LIT_GLSL
_STREAKS = """
void main() {
    int n = gl_InstanceIndex; vBody = 0.0; vPlace = vec3(0.0); vLight = vec4(0.0);
    float shown = clamp(pow(u_water.y, 0.85) * STREAKS - float(n), 0.0, 60.0) / 60.0; if (shown <= 0.0) { hide(); return; }
    vec3 own = roll(n, 0, 91), way_ = roll(n, 1, 91); float away = mix(0.9, 26.0, pow(own.x, 1.15)), tall = away * u_street_size.y / u_street_size.x / u_street_eye.w * 1.25 + 0.5, pace = mix(6.5, 9.0, own.y);
    float turn = clockTurns(FALLING, pace / tall, 17.0 * own.z); vec3 r = roll(n, int(mod(floor(turn), 65536.0)), 92);
    float c = cos(u_street_aim.x), s = sin(u_street_aim.x); vec3 ahead = vec3(s, 0.0, c), side = vec3(c, 0.0, -s);
    vec3 p = u_street_eye.xyz + ahead * away + side * (r.x - 0.5) * away / u_street_eye.w * 1.2; p.y += -away * tan(u_street_aim.y) + tall * (0.5 - fract(turn));
    if (p.y < 0.02) { hide(); return; }
    vec2 gust = p.xz * 0.35, blows = vec2(0.5, 0.2); float curtain = mix(smoothstep(0.25, 0.75, 0.65 * roundNoise(gust + clockRuns(WEATHER, blows)) + 0.35 * roundNoise(gust * 2.7 + 9.0 + clockRuns(WEATHER, blows * 2.7))), 0.6, drizzle());      // rain comes in curtains
    float bold = mix(0.16, BOLD.y, pow(way_.x, mix(BOLD.x, 3.0, drizzle()))) * mix(BOLD.z, 1.0, smoothstep(3.0, 8.0, away)) * mix(0.46, 0.44, smoothstep(1.5, 6.0, away)) * mix(1.0, 0.30, smoothstep(7.0, 20.0, away)) * smoothstep(0.5, 6.0, away + 1.5) * mix(0.45, 1.25, curtain);
    vec3 way = normalize(vec3(0.012 + 0.03 * (curtain - 0.5) + 0.060 * (way_.y - 0.5), -1.0, 0.01 + 0.03 * (way_.z - 0.5))), q = p - way * pace * mix(0.014, 0.040, r.z * r.z) * RAIN.y * (1.0 + 0.4 * downpour() - 0.3 * drizzle()) * clamp(away / 5.0, 0.30, 1.6), v = p - u_street_eye.xyz; float far = length(v); v /= far; if (STANDING > 0.0) q = p - way * min(length(p - q), 0.052 * away);
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.00040, 0.00085, r.y) * RAIN.x * mix(3.2, 2.0, smoothstep(1.5, 6.0, away)) * (1.0 + 0.10 * far) / far * u_street_eye.w * u_street_size.x);
    vec3 light = dropLight(p, v, vec4(1.0), vec4(1.0)) + VEIL * vec3(0.0045, 0.0053, 0.0058) * (0.4 + 0.9 * way_.y); light = mix(light, dot(light, vec3(0.33)) * vec3(0.97, 1.0, 1.02), mix(0.95, 0.50, smoothstep(0.25, 0.90, light.r))) * min(1.0, mix(0.42, 0.75, STANDING) / max(light.r, 1e-4)); if (STANDING > 0.0) light *= smoothstep(1.8, 4.5, away); vLight = vec4(light * thin * shown * bold * RAIN.z * (1.0 + 1.2 * downpour() + 0.8 * drizzle()) * (0.75 + 1.5 * u_pour.z * step(0.6, way_.z)) * smoothstep(mix(0.7, 2.0, drizzle()), mix(1.8, 5.0, drizzle()), away) * clear(far), far);
}
"""
_SPLASHES = splash.VERTEX_GLSL + """
void main() {
    int whole = gl_InstanceIndex / PARTS, part = gl_InstanceIndex - PARTS * whole, first = STRIKES * STRIKE_SPLASHES; vBody = 0.0; vPlace = vec3(0.0); vLight = vLampA = vLampB = vec4(0.0); vLitA = vLitB = vec3(0.0);
    vec2 at; float age, strong, shown = 1.0, lit = 1.0; int turn = 0, by = 0;
    if (whole < first) {      // the music's
        vec4 one = u_strikes[whole / STRIKE_SPLASHES]; if (one.z == 0.0) { hide(); return; } one.z = abs(one.z);
        turn = int(mod(floor(abs(one.x * 7919.0) + abs(one.y * 104729.0)), 65536.0)); at = one.xy; age = one.w; strong = heavyAs(one); lit = 4.0; by = whole % STRIKE_SPLASHES;
        if (by > 0) {      // what it throws comes down round it, a moment later: a hard hit is many splashes, never one huge one
            bool kick = u_strikes[whole / STRIKE_SPLASHES].z > 0.0 && strikeOwn(one) > KICK_LEAST; vec3 o = roll(whole, turn, 88); if (float(by) > (kick ? 3.0 + 4.0 * strong : 2.0)) { hide(); return; }
            float th = 6.2832 * (0.6 * o.x + float(by) * 0.382), off = (kick ? mix(0.10, 0.50, o.y) : mix(0.06, 0.20, o.y)) * (0.6 + 0.4 * strong); at += off * vec2(cos(th), sin(th)); age -= 0.22 * off; strong *= mix(0.30, 0.70, o.z * o.z); }
        if (STANDING <= 0.0) { vec2 pit = abs(TURN * at - vec2(0.86, 2.95)) - vec2(0.29, 0.40); if (max(pit.x, pit.y) < 0.0) { hide(); return; } }      // over the grate there is nothing to throw up
             // a hit's water stands in more light than the drizzle's
    } else if (whole < first + POUR_SPLASHES) {
        vec3 own = roll(whole, 0, 85); shown = clamp(u_pour.x * float(POUR_SPLASHES) - float(whole - first), 0.0, 1.0); if (shown <= 0.0) { hide(); return; }
        float every = mix(0.16, 0.34, own.x), now = clockTurns(SECONDS, 1.0 / every, 13.0 * own.y); turn = int(mod(floor(now), 65536.0)); age = fract(now) * every;
        vec3 r = roll(whole, turn, 86); float th = 6.2832 * r.x, out_ = 0.17 * sqrt(r.y) * (0.5 + 0.5 * min(u_pour.x, 1.5)); at = pourFoot(u_pour.x) + vec2(cos(th), sin(th)) * out_ + LIP_WAY.xz * out_ * 0.6; if (whole % 5 < 2) { vec2 g = vec2(0.505 + 0.10 * r.x, 2.95 + 0.85 * (r.y - 0.5)); at = g * mat2(0.9848, 0.1736, -0.1736, 0.9848); }      // and where it falls over the kerb into the grate
        strong = mix(0.35, 1.7, r.z * r.z * r.z) * (0.6 + 0.4 * u_pour.x); lit = 1.5;
    } else {
        float n = float(whole - first - POUR_SPLASHES); shown = clamp(u_water.y * SPLASHES - n, 0.0, 12.0) / 12.0; if (shown <= 0.0) { hide(); return; }
        vec3 own = roll(whole, 0, 82); float every = mix(0.45, 1.1, own.x), now = clockTurns(SECONDS, 1.0 / every, 13.0 * own.y); turn = int(mod(floor(now), 65536.0)); age = fract(now) * every;
        vec3 r = roll(whole, turn, 83); float away = mix(1.0, 10.0, pow(r.x, 0.8)), c = cos(u_street_aim.x), s = sin(u_street_aim.x);
        at = u_street_eye.xz + vec2(s, c) * away + vec2(c, -s) * (r.y - 0.5) * away / u_street_eye.w * 1.15; strong = mix(0.25, 2.1, pow(r.z, 5.0)) * mix(1.2, 0.8, r.x) * (1.0 + 0.45 * downpour()) * SPLASH.w; strong = min(strong, mix(9.0, 0.55, drizzle())); lit = SPLASH.x;
    }
    bool great = SPLASH.z > 0.0 && whole >= first + POUR_SPLASHES && whole < first + POUR_SPLASHES + GREAT; if (great) shown = clamp(1.6 * u_water.y * (1.0 - drizzle()) * float(GREAT) - float(whole - first - POUR_SPLASHES), 0.0, 1.0); if (shown <= 0.0) { hide(); return; } if (great) { vec3 r = roll(whole, turn, 83); float away = mix(2.9, 6.4, r.x), c = cos(u_street_aim.x), s = sin(u_street_aim.x); at = u_street_eye.xz + vec2(s, c) * away + vec2(c, -s) * (r.y - 0.5) * away / u_street_eye.w * 0.95; strong = mix(1.1, 2.0, r.z); }      // a few heavy drops fall near
    float grows = whole < first + POUR_SPLASHES ? 1.0 : u_lamp_light[3].w; if (grows <= 0.0) { hide(); return; } shown *= min(1.0, 4.0 * grows);      // how large the rain's own are (Rain Splashes); the smallest fade out
    vec4 on = !great && whole >= first + POUR_SPLASHES ? perch(roll(whole, turn, 87)) : vec4(0.0); if (on.w > 0.0) { at = on.xz; strong *= 0.7; }      // some fall on what stands about
    float lasts = whole < first ? 0.17 + 0.10 * strong : 0.09 + 0.17 * strong + (great ? 0.06 : 0.0); if (age < 0.0 || age > 2.2 * lasts) { hide(); return; }
    ivec2 pixel = ivec2(pixelOf(vec3(at.x, on.w > 0.0 ? on.y + 0.02 : 0.05, at.y))); if (any(lessThan(pixel, ivec2(0))) || any(greaterThanEqual(pixel, ivec2(u_street_size.xy)))) { hide(); return; }
    vec4 skin = texelFetch(uSkin, pixel, 0); if (dot(skin.xy, skin.xy) > 0.30 && on.w <= 0.0 || skin.w > 16.0) { hide(); return; }
    vec3 v = viewRay((vec2(pixel) + 0.5 - 0.5 * u_street_size.xy) / u_street_size.x), foot = u_street_eye.xyz + v * skin.w; if (on.w > 0.0 ? distance(foot, on.xyz) > 0.25 : foot.y > mix(0.3, 0.05, STANDING)) { hide(); return; }
    vec4 street = texelFetch(uStreet, pixel, 0), ra = vec4(0.55), rb = vec4(0.55); if (liveOf(street.a) > 0.05) { ra = texelFetch(uReachA, pixel, 0); rb = texelFetch(uReachB, pixel, 0); }
    vec3 r = roll(whole * 16 + part, turn, 84), light = dropLight(foot + vec3(0.0, 0.03, 0.0), v, ra, rb) * clear(skin.w) * shown * lit; if (whole >= first && whole < first + POUR_SPLASHES) light = mix(light, dot(light, vec3(0.33)) * vec3(0.90, 1.0, 1.08), 0.7); float scale = u_street_eye.w * u_street_size.x / skin.w, t = age / lasts;
    if (part == 0 && whole >= first && whole < first + POUR_SPLASHES) { hide(); return; }      // the pipe's foam is ``concrete_thrown``'s
    if (part == 0 && whole < first) {      // the music's crown: at once there, soon at its height, slow to fall
        vec4 hit_ = u_strikes[whole / STRIKE_SPLASHES]; bool kick = hit_.z > 0.0 && strikeOwn(hit_) > KICK_LEAST; t = 2.2 * pow(t / 2.2, by == 0 && kick ? 0.46 : 0.66); float wide = (by > 0 ? 0.050 + 0.070 * strong : (kick ? 0.080 + 0.096 * strong : 0.056 + 0.078 * strong) * (STANDING > 0.0 ? 1.15 : 1.18)) * mix(0.88, 1.15, r.x), R = max(wide * scale, 2.0); vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = pixelOf(foot) + vec2(corner.x * 1.7, -(corner.y * 1.15 + 0.55)) * R; float cool = dot(light, vec3(0.30, 0.45, 0.25));
        vPlace = vec3(corner, (by > 0 ? (r.z > 0.4 ? 42.0 : 2.0) : kick ? 242.0 : 202.0) + floor(fract(r.y + 0.382 * float(whole)) * 40.0) + clamp(t / 2.2, 0.01, 0.99)); vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); vec3 has_ = mix(light, (STANDING > 0.0 ? vec3(0.88, 1.10, 1.24) : vec3(1.0, 0.92, 0.52)) * cool, STANDING > 0.0 ? 0.90 : 0.10) + vec3(0.030, 0.038, 0.044); if (STANDING <= 0.0) has_ *= vec3(1.0, 0.70, 0.55); vLight = vec4(STANDING > 0.0 ? vec3(min(1.9 * has_.y, 0.74)) : has_ * min(2.0, 0.86 / max(has_.x, max(has_.y, has_.z))), skin.w - 0.12 - 2.0 * wide); lampsOf(foot, v, ra, rb, max(vLight.x, max(vLight.y, vLight.z))); if (STANDING <= 0.0) { vLitA.yz = min(vLitA.yz, vLitA.x < vLitA.z ? vLitA.yz : vLitA.xx * vec2(0.43, 0.11)); vLitB.yz = min(vLitB.yz, vLitB.x < vLitB.z ? vLitB.yz : vLitB.xx * vec2(0.43, 0.11)); } return; }      // on the street it keeps its lamp's colour however bright it is, in deep water it is grey however dim
    if (SPLASH.z > 0.0 && part == 0) {      // on standing water: one crown, drawn whole by the fragment (2 + which + how far on)
        float big = smoothstep(0.70, 1.7, strong); bool hard = on.w > 0.0 && on.y > 0.3, tall = on.w <= 0.0 && big <= 0.0 && fract(r.x * 29.0) > 0.86; if (great ? r.z > 0.8 : r.z > (hard ? 0.55 : big > 0.0 ? 0.45 : 0.85)) { hide(); return; } float wide = (hard ? 0.078 : tall ? 0.105 : mix(0.024 + 0.034 * r.y * r.y, 0.044 * strong, big)) * mix(0.75, 1.3, r.x); if (great) wide = 0.070 * strong * mix(0.85, 1.15, r.x); wide *= grows; float R = max(wide * scale, 1.4); vec2 corner = vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0, to = pixelOf(foot) + vec2(corner.x * 1.7, -(corner.y * 1.15 + 0.55)) * R;
        vPlace = vec3(corner, 2.0 + floor(r.y * 40.0) + (great ? 160.0 : hard ? 80.0 : tall ? 120.0 : big > 0.5 ? 40.0 : 0.0) + clamp(t / 2.2, 0.01, 0.99)); vPixel = to; gl_Position = uMatrix * vec4(to / u_street_size.xy * u_resolution, 0.0, 1.0); float pours = STANDING > 0.0 ? 1.0 - drizzle() : 0.0; vLight = vec4(min(light * (1.0 + 0.6 * pours) * (hard ? 1.7 : tall ? 1.3 : mix(1.0, 1.4, big)), vec3(0.30 + 0.12 * pours)) * (great ? vec3(0.92, 1.12, 1.24) : vec3(mix(0.45, 1.15, fract(r.x * 17.0)))), skin.w - 0.12 - 2.0 * wide); lampsOf(foot, v, ra, rb, max(vLight.x, max(vLight.y, vLight.z))); return; }
    if (part == 0) {      // a low veil of spray, wider than it is high, gone first
        float up = mix(0.014, 0.042, r.x) * strong * sqrt(t) * (1.6 - 0.6 * t) * grows, wide = mix(0.014, 0.036, r.y) * strong * (0.6 + sqrt(t)) * grows; vec2 a = pixelOf(foot);
        float thin = stroke(a, a - vec2((r.z - 0.5) * wide * scale, up * scale), wide * scale); vPlace.z = 1.0;
        vLight = vec4(light * thin * 0.20 / max(lit * 0.7, 1.0) * max(1.0 - t, 0.0) * smoothstep(0.0, 0.15, t), skin.w); return;
    }
    if (r.z > 0.35 + 0.5 * strong) { hide(); return; }      // some throw many, some hardly any
    float round_ = 2.0 * PI * (r.x + float(part) / float(PARTS)), out_ = mix(0.15, 0.75, r.y) * sqrt(strong) * SPLASH.y * grows, rise = mix(0.55, 1.75, r.z / (0.35 + 0.5 * strong)) * sqrt(strong) * grows;
    vec3 way = vec3(cos(round_) * out_, rise, sin(round_) * out_), p = foot + way * age - vec3(0.0, 4.9 * grows * age * age, 0.0), q = p - (way - vec3(0.0, 9.8 * grows * age, 0.0)) * mix(0.0015, 0.0060, r.y * r.y); if (p.y < foot.y) { hide(); return; }
    if (SPLASH.z > 0.0 && whole >= first && (great || strong < 0.9 || part > 5)) { hide(); return; }
    float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0009, SPLASH.z > 0.0 ? 0.0017 : 0.0034, r.x * r.y * r.y) * (0.75 + 0.45 * strong) * grows * scale);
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
void main() {
    vec2 q = vPlace.xy; float soft = vPlace.z > 0.6 && vPlace.z < 0.8 ? (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * smoothstep(-1.0, -0.7, q.y) * smoothstep(1.0, 0.86, q.y) * (0.45 + 0.75 * smoothstep(0.1, 0.9, q.y)) : vPlace.z > 0.8 && vPlace.z < 0.95 ? smoothstep(1.0, 0.55, length(q)) * (0.45 + 0.75 * smoothstep(0.25, 0.85, length(q)) * smoothstep(0.7, -0.9, q.y)) : vPlace.z > 0.4 ? exp(-4.5 * dot(q, q)) * smoothstep(1.0, 0.5, length(q)) : vPlace.z > 0.2 ? smoothstep(1.0, 0.35, dot(q, q)) : (1.0 - q.x * q.x) * (1.0 - q.x * q.x) * (1.0 - q.y * q.y);
    if (soft <= 0.0) discard;
    if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), textureSize(uSkin, 0) - 1), 0).w < vLight.w) discard;
    colour = vec4(vLight.rgb * soft, vBody * soft);
}
"""


__all__ = ["DRAWS", "KICK_LEAST", "PARTS", "SAMPLERS", "SPLASHES", "STREAKS", "light_text", "vertex_text"]
