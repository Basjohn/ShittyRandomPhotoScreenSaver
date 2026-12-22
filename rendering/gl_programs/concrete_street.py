"""The street of Concrete Rain (step 3b, ``Docs/Tasks/Design/Concrete_Rain.md``): one text that says how far the nearest thing
is and what it is made of, and the compute entries that march it into kept images.

``volume_text``: the distance held once in a volume, for every ray but the eye's. ``progress_text``: which band of rows and
which sample come next, kept beside the images, so a record that was never drawn loses nothing. ``street_text``: that band of
the view, one more sample mixed into the street's light (its alpha the share of ground whose mirror part the frame draws), into how
much of each lamp reaches a place and, at the first sample, the ground's normal, film and depth. ``mirror_text``: the same
place from under the road, half size, without the lamps' discs. All stop when their counter does."""
from __future__ import annotations

#: The volumes: a corner, their size in metres and their cells (5 cm near, 20 cm for the rest).
NEAR = ((-5.0, -0.5, -6.0), (14.0, 6.0, 16.0), (280, 120, 320))
FAR = ((-30.0, -1.0, -8.0), (72.0, 18.0, 66.0), (360, 90, 330))
LAMPS = 8
#: How much wider than the view the picture from under the road is.
MIRROR_WIDER = 1.15

_VERSION = "#version 440\n"
_LOCAL = "layout(local_size_x = 8, local_size_y = 8) in;\n"
#: Size: the view's pixels. Plan: which view (a new number starts over), rows a band, how many samples. Eye: where, and the focal length in widths. Aim: yaw,
#: pitch (down). Ground: wetness.
VIEW_MEMBERS = "vec4 u_street_size; vec4 u_street_plan; vec4 u_street_eye; vec4 u_street_aim; vec4 u_street_ground;"
_BLOCK = "layout(std140, binding = 0) uniform ConcreteStreet { uvec4 u_srpss_compute; " + VIEW_MEMBERS + " };\n"
VIEW_GLSL = """
vec3 viewRay(vec2 px) {
    vec3 v = normalize(vec3(px.x, -px.y, u_street_eye.w)); float c = cos(u_street_aim.y), s = sin(u_street_aim.y);
    v.yz = vec2(v.y * c - v.z * s, v.z * c + v.y * s); c = cos(u_street_aim.x); s = sin(u_street_aim.x);
    return vec3(v.x * c + v.z * s, v.y, v.z * c - v.x * s);
}
vec2 viewPlace(vec3 v) {      // where on the view a direction lies, in widths from its middle
    float c = cos(u_street_aim.x), s = sin(u_street_aim.x); v = vec3(v.x * c - v.z * s, v.y, v.z * c + v.x * s);
    c = cos(u_street_aim.y); s = sin(u_street_aim.y); v.yz = vec2(v.y * c + v.z * s, v.z * c - v.y * s);
    return vec2(v.x, -v.y) / max(v.z, 1e-3) * u_street_eye.w;
}
"""
STREET_GLSL = """
const float PI = 3.14159265;
// ---- numbers
uint gSeed;
float rnd() { gSeed = gSeed * 747796405u + 2891336453u; uint v = ((gSeed >> ((gSeed >> 28u) + 4u)) ^ gSeed) * 277803737u; return float((v >> 22u) ^ v) / 4294967296.0; }
uvec3 mixed(uvec3 v) { v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return v; }
vec3 h3(ivec3 c) { return vec3(mixed(uvec3(c)) >> 8u) / 16777215.0; }
bool gCoarse = false;      // rays that are not the eye's see the street without its fine grain
float vnoise(vec2 p) { if (gCoarse) return 0.5; ivec2 c = ivec2(floor(p)); vec2 f = p - vec2(c); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(h3(ivec3(c, 7)).x, h3(ivec3(c + ivec2(1, 0), 7)).x, f.x), mix(h3(ivec3(c + ivec2(0, 1), 7)).x, h3(ivec3(c + ivec2(1), 7)).x, f.x), f.y); }
float vnoise3(vec3 p) { if (gCoarse) return 0.5; ivec3 c = ivec3(floor(p)); vec3 f = p - vec3(c); f = f * f * (3.0 - 2.0 * f); float r = 0.0;
    for (int i = 0; i < 8; ++i) { ivec3 o = ivec3(i & 1, (i >> 1) & 1, i >> 2); vec3 w = mix(1.0 - f, f, vec3(o)); r += w.x * w.y * w.z * h3(c + o).x; } return r; }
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
// ---- the place. x right, y up, z away; metres.
const float KERB_H = 0.13, CORNER = 1.7;
const mat2 TURN = mat2(0.9848, 0.1736, -0.1736, 0.9848);
const int ROAD = 1, SLAB = 2, KERB = 3, IRON = 4, ZINC = 5, WALL = 6, HOUSE = 7, GLOW = 8, POST = 9, LEAF = 10, FRAME = 11, CAR = 12;
const mat2 HOUSE_TURN = mat2(0.848, 0.530, -0.530, 0.848);
struct Lamp { vec3 at; float size; vec3 light; };   // light: power over the ball's own disc
const int LAMPS = 8;
const vec3 AMBER = vec3(1.0, 0.37, 0.065), COOL = vec3(0.22, 0.62, 1.0);
#ifndef LIT
#define LIT(i) LAMP[i].light      // a frame's own passes put the lamps' colours of the moment in here
#endif
const Lamp LAMP[LAMPS] = Lamp[LAMPS](
    Lamp(vec3(6.5, 4.6, 15.2), 0.13, AMBER * 3000.0),
    Lamp(vec3(16.2, 4.4, 31.0), 0.14, AMBER * 1900.0),
    Lamp(vec3(-3.15, 4.0, 17.2), 0.13, AMBER * 1000.0),
    Lamp(vec3(16.6, 3.9, 24.0), 0.13, COOL * 1500.0),
    Lamp(vec3(10.77, 0.78, 25.0), 0.055, vec3(1.0, 0.035, 0.015) * 1500.0),
    Lamp(vec3(4.4, 4.2, -2.6), 0.16, AMBER * 800.0),
    Lamp(vec3(12.03, 0.78, 25.0), 0.055, vec3(1.0, 0.035, 0.015) * 1500.0),
    Lamp(vec3(-0.15, 4.1, 1.5), 0.13, vec3(1.0, 0.50, 0.17) * 210.0));
// the pavement from above: how far outside its edge; and how far along it
vec2 pavement(vec2 p) {
    vec2 q = TURN * p - vec2(-19.55, -14.9), b = vec2(20.0, 20.0);         // its corner at (0, 5.4) of the turned street
    vec2 d = q - b + CORNER;
    float out_ = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - CORNER;
    float along = d.x > 0.0 && d.y > 0.0 ? atan(d.y, d.x) * CORNER : d.y <= 0.0 && d.x > d.y ? d.y : CORNER * PI / 2.0 - d.x;
    return vec2(out_, along);
}
const vec2 SETT = vec2(0.36, 0.54);
vec2 settAt(vec2 p) { vec2 q = TURN * p / SETT; q.y += 0.5 * mod(floor(q.x), 2.0) + 0.21 * h3(ivec3(int(floor(q.x)), 3, 77)).x; return q; }
float roadHeight(vec2 p, float edge) {
    float crown = 0.07 * (1.0 - exp(-max(edge, 0.0) * 0.5)) - 0.012;
    vec2 g = TURN * p - vec2(0.86, 2.36);
    float dip = 0.016 * exp(-dot(g * vec2(1.6, 1.0), g * vec2(1.6, 1.0)) * 2.2) + 0.010 * smoothstep(0.34, 0.26, edge);
    return crown + 0.018 * (fbm(p * 0.8) - 0.5) - dip;
}
float mapGround(vec3 p, out int id) {
    vec2 edge = pavement(p.xz);
    float d = gCoarse ? 1e3 : p.y - roadHeight(p.xz, edge.x);      // the coarse street has no road: seek() knows it as a plane
    id = ROAD;
    if (edge.x < 0.4 && p.y < 0.6) {
        // kerbstones
        float stone = edge.y / 0.92, k = floor(stone), seam = (0.5 - abs(stone - k - 0.5)) * 0.92;
        vec3 h = h3(ivec3(int(k), 5, 1));
        float chip = smoothstep(0.64, 0.78, fbm3(p * vec3(5.0, 7.0, 5.0) + 3.0)) * smoothstep(0.045, 0.0, abs(edge.x) + abs(KERB_H - p.y));
        float worn = 0.0016 * fbm3(p * 18.0) + 0.012 * chip;
        float groove = 0.034 * exp(-seam * seam / 0.00009) + 0.010 * smoothstep(0.035, 0.0, seam) * vnoise3(p * 31.0);
        vec2 w = vec2(max(edge.x + (h.x - 0.5) * 0.026, -0.16 - edge.x), p.y - KERB_H - (h.y - 0.5) * 0.024 - edge.x * (h.z - 0.5) * 0.06) + worn + groove + 0.012;
        float kerb = min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.012;
        vec2 front = vec2(edge.x + (h.x - 0.5) * 0.026, p.y - KERB_H - (h.y - 0.5) * 0.024); kerb = max(kerb, dot(front + vec2(0.016 + 0.012 * vnoise3(p * 3.1) + 0.006 * vnoise3(p * 13.0) + groove + 0.022 * chip, 0.0), normalize(vec2(1.0, 1.25))));
        if (gCoarse) kerb += 0.012;
        if (kerb < d) { d = kerb; id = KERB; }
        // slabs
        vec2 q = settAt(p.xz);
        ivec2 c = ivec2(floor(q)); vec2 f = (0.5 - abs(q - vec2(c) - 0.5)) * SETT;
        vec3 g = h3(ivec3(c, 11));
        float s = min(f.x, f.y), top = KERB_H - 0.004 + (g.x - 0.5) * 0.012 + dot(q - vec2(c) - 0.5, g.yz - 0.5) * 0.020;
        top -= 0.020 * exp(-s * s / 0.00005) + 0.0015 * (1.0 - smoothstep(0.0, 0.05, s)) + 0.005 * fbm(p.xz * 9.0) + 0.014 * smoothstep(0.66, 0.8, fbm(p.xz * 5.1 + 9.0)) * (1.0 - smoothstep(0.02, 0.09, s));
        // a crack across some
        float crack = abs(dot(q - vec2(c) - 0.5, normalize(g.xy - 0.5)) + 0.06 * (fbm(p.xz * 6.0) - 0.5));
        if (g.z > 0.86) top -= 0.0025 * exp(-crack * crack / 0.00008);
        float slab = max(p.y - top, edge.x + 0.165);
        if (gCoarse) slab += 0.014;
        if (slab < d) { d = slab; id = SLAB; }
    }
    // the grate: a pit in the gutter with iron bars over it
    vec3 r = p; r.xz = TURN * p.xz; r -= vec3(0.86, 0.0, 2.36);
    float pit = box(r - vec3(0, -0.2, 0), vec3(0.29, 0.26, 0.40), 0.01);
    if (pit < 0.3) {
        if (id == ROAD) d = max(d, -pit);
        float shell = max(abs(pit + 0.012) - 0.02, r.y + 0.008 + 0.004 * vnoise3(p * 7.0));
        vec3 a = r; a.z -= 0.105 * clamp(round(a.z / 0.105), -3.0, 3.0);
        float bars = box(a - vec3(0, -0.032 + 0.004 * vnoise3(p * 9.0), 0), vec3(0.28, 0.018, 0.014), 0.005);
        a = r; a.x -= 0.14 * clamp(round(a.x / 0.14), -1.0, 1.0);
        bars = min(bars, box(a - vec3(0, -0.034 + 0.004 * vnoise3(p * 9.0), 0), vec3(0.012, 0.016, 0.39), 0.005));
        bars = min(bars, shell) + 0.003 * vnoise3(p * 60.0);
        if (bars < d) { d = bars; id = IRON; }
    }
    return d;
}
const vec3 PARKED = vec3(11.4, 0.0, 27.2);      // the car whose tail lights are two of the lamps
const vec3 PIPE = vec3(-0.66, -0.09, 3.07);
float mapNear(vec3 p, inout int id, float d) {
    // the wall at the left with its plinth
    vec3 q = p - vec3(-2.46, 0.0, 3.95);
    float wall = box(q - vec3(0, 4.0, 0), vec3(2.0, 4.2, 0.75), 0.02);
    if (wall < 0.6) {
        float blocks = abs(fract(p.x / 0.9 + 0.3) - 0.5) * 0.9;
        float foot = box(q - vec3(0, 0.45, 0), vec3(2.08, 0.42, 0.83), 0.03) + 0.010 * exp(-pow(0.45 - blocks, 2.0) / 0.00003) + 0.012 * fbm3(p * 6.0);
        wall = min(wall + 0.010 * fbm3(p * 5.0), foot);
    }
    if (wall < d) { d = wall; id = WALL; }
    // the pipe
    vec3 a = p - PIPE;
    float near = length(a.xz) - 0.9;
    if (near > 0.3) { if (near < d) d = min(d, near); }
    else {
        const vec3 OUT = normalize(vec3(0.62, 0.0, -0.55));
        float t = capsule(a, vec3(0, 0.70, 0), vec3(0, 9.0, 0), 0.082);
        t = smin(t, capsule(a, vec3(0, 0.70, 0), OUT * 0.10 + vec3(0, 0.53, 0), 0.084), 0.025);
        vec3 lip = OUT * 0.30 + vec3(0, 0.40, 0), from = OUT * 0.10 + vec3(0, 0.53, 0), dir = normalize(lip - from);
        t = min(t, capsule(a, from, lip, 0.086)); t = min(t, max(length(a - from) - 0.104, abs(dot(a - from, normalize(dir + vec3(0.0, -1.0, 0.0)))) - 0.012));
        float beyond = dot(a - lip, dir);
        t = max(t, beyond);
        t = max(t, -(length(a - lip - dir * beyond) - 0.070 + max(-beyond - 0.12, 0.0)));
        t = min(t, max(abs(length(a - lip - dir * beyond) - 0.088) - 0.008, abs(beyond + 0.018) - 0.018));
        for (int i = 0; i < 2; ++i) { float y = i == 0 ? 0.80 : 1.42; t = min(t, tube(a - vec3(0, y, 0), 0.098, 0.030) - 0.006); }
        t = min(t, box(a - vec3(0, 1.42, 0.14), vec3(0.14, 0.018, 0.05), 0.005));
        t += 0.0010 * (vnoise3(p * vec3(9.0, 3.0, 9.0)) - 0.5);
        if (t < d) { d = t; id = ZINC; }
    }
    // the post
    float post = tube(p - vec3(-0.12, 2.0, 4.5), 0.047, 4.0) + 0.002 * vnoise3(p * 40.0);
    post = min(post, tube(p - vec3(-0.12, KERB_H + 0.03, 4.5), 0.075, 0.03) - 0.01);
    if (post < d) { d = post; id = POST; }
    return d;
}
// windows of a wall: (distance to the nearest frame hole's edge, which)
float mapFar(vec3 p, inout int id, float d) {
    // the corner house: its front at z = 15.2, its corner at x = 4.0
    vec3 q = p - vec3(3.35, 0.0, 15.6); q.xz = HOUSE_TURN * q.xz;
    float house = box(q - vec3(-3.2, 5.0, 5.0), vec3(3.2, 6.0, 5.0), 0.05);
    vec3 w = q - vec3(-1.65, 2.35, 0.0), e = q - vec3(0.0, 1.25, 1.55);
    if (house < 1.0) {
        house = min(house, box(q - vec3(-3.2, 0.35, 5.0), vec3(3.30, 0.45, 5.10), 0.04));
        house = min(house, box(q - vec3(-3.2, 4.15, 5.0), vec3(3.34, 0.12, 5.14), 0.03));
        float course = abs(fract(q.y / 0.46) - 0.5) * 0.46, corner = max(-q.x, q.z);
        float lay = mod(floor(q.y / 0.46), 2.0) * 0.22 + 0.42;
        if (corner < lay && q.y > 0.8 && q.y < 4.0) house = min(house, box(q - vec3(-3.2, 5.0, 5.0), vec3(3.225, 6.0, 5.025), 0.02));
        house += 0.012 * exp(-pow(0.23 - course, 2.0) / 0.00005) + 0.008 * fbm3(q * vec3(5.0, 5.0, 5.0));
        house = min(house, max(box(w - vec3(0, 0, 0.0), vec3(0.78, 1.04, 0.045), 0.012), -box(w, vec3(0.63, 0.89, 0.3), 0.01)));
        vec3 w2 = q - vec3(-4.9, 2.35, 0.0); house = min(house, max(box(w2, vec3(0.78, 1.04, 0.045), 0.012), -box(w2, vec3(0.63, 0.89, 0.3), 0.01)));
        house = min(house, tube(q - vec3(-2.95, 5.0, -0.07), 0.045, 5.0));
        house = max(house, -box(w, vec3(0.62, 0.88, 0.22), 0.01));
        house = max(house, -box(e, vec3(0.30, 1.35, 0.62), 0.01));
        house = max(house, -box(q - vec3(-4.9, 2.35, 0.0), vec3(0.62, 0.88, 0.2), 0.01));
        house = min(house, max(box(e - vec3(-0.25, 0.0, 0.0), vec3(0.03, 1.33, 0.60), 0.01), -box(vec3(e.x + 0.22, abs(e.y + 0.1) - 0.55, abs(e.z) - 0.29), vec3(0.02, 0.42, 0.20), 0.01)));
        house = min(house, max(box(e - vec3(0.02, 0.05, 0.0), vec3(0.05, 1.48, 0.76), 0.02), -box(e, vec3(0.3, 1.36, 0.63), 0.01)));
    }
    if (house < d) { d = house; id = HOUSE; }
    w.z -= 0.10;
    float pane = box(w - vec3(0, 0, 0.10), vec3(0.62, 0.88, 0.02), 0.0);
    if (pane < d) { d = pane; id = GLOW; }
    vec3 a = w; a.x = abs(a.x);
    float bars = min(box(a - vec3(0.59, 0, 0), vec3(0.05, 0.89, 0.05), 0.01), box(vec3(w.x, abs(w.y) - 0.85, w.z), vec3(0.62, 0.05, 0.05), 0.01));
    bars = min(bars, min(box(a - vec3(0.20, 0, 0), vec3(0.018, 0.88, 0.025), 0.004), box(w - vec3(0, 0.30, 0), vec3(0.62, 0.035, 0.035), 0.006)));
    a = w; a.y = abs(a.y + 0.30) - 0.0; bars = min(bars, box(a, vec3(0.62, 0.015, 0.022), 0.004));
    bars = min(bars, box(w - vec3(0, -0.96, -0.16), vec3(0.76, 0.05, 0.12), 0.01));
    if (bars < d) { d = bars; id = FRAME; }
    // dark houses behind and beside, all round the crossing
    float far = box(p - vec3(-13.0, 7.0, 37.0), vec3(12.0, 8.5, 5.0), 0.05);
    far = min(far, box(p - vec3(27.0, 8.0, 44.0), vec3(12.0, 10.0, 5.0), 0.05));
    far = min(far, box(p - vec3(12.0, 5.0, 52.0), vec3(9.0, 7.0, 5.0), 0.05));
    far = min(far, box(p - vec3(26.0, 6.0, 16.0), vec3(4.0, 8.0, 11.0), 0.05));
    if (far < d) { d = far; id = HOUSE; }
    vec3 car = p - PARKED; car.x = abs(car.x);
    float tuck = 1.0 + 0.55 * max(car.y - 0.9, 0.0);
    float hull = box(vec3(car.x, car.y - 0.66, car.z), vec3(0.87 - 0.10 * max(0.5 - car.y, 0.0), 0.29, 2.10), 0.13);
    float cabin = box(vec3(car.x * tuck, car.y - 1.12, car.z - 0.25 - 0.5 * (car.y - 0.9)), vec3(0.76, 0.33, 0.95), 0.14) * 0.7;
    float body = smin(hull, cabin, 0.06);
    vec3 tyre = vec3(car.x - 0.72, car.y - 0.32, abs(car.z) - 1.32);
    body = min(body, max(length(tyre.yz) - 0.32, abs(tyre.x) - 0.11) - 0.01);
    body = min(body, box(car - vec3(0, 0.36, -2.08), vec3(0.80, 0.09, 0.08), 0.04));
    if (body < d) { d = body; id = CAR; }
    // lamp posts and their arms
    for (int i = 0; i < 4; ++i) {
        vec3 l = LAMP[i].at; float side = i == 2 ? 1.0 : -1.0;
        vec3 foot = vec3(l.x + side * 0.75, 0.0, l.z);
        float post = min(capsule(p, foot, vec3(foot.x, l.y - 0.1, l.z), 0.055), capsule(p, vec3(foot.x, l.y - 0.12, l.z), l + vec3(side * 0.12, 0.14, 0), 0.035));
        post = min(post, tube(p - foot - vec3(0, 0.35, 0), 0.10, 0.35) - 0.01);
        post = min(post, max(length((p - l - vec3(0, 0.02, 0)) * vec3(1, 1.7, 1)) - 0.27, l.y - 0.01 - p.y) * 0.6);
        if (post < d) { d = post; id = POST; }
    }
    return d;
}
float map(vec3 p, out int id) {
    float d = mapGround(p, id);
    if (p.z < 8.5 && p.z > -3.0) d = mapNear(p, id, d);
    else d = min(d, abs(p.z - (p.z > 0.0 ? 7.5 : -2.0)));
    if (p.z > 9.0) d = mapFar(p, id, d);
    else d = min(d, 10.0 - p.z);
    return d;
}
float mapWhole(vec3 p) { gCoarse = true; int id; float d = mapGround(p, id); d = mapNear(p, id, d); return mapFar(p, id, d); }
const vec3 NEAR_AT = vec3(-5.0, -0.5, -6.0), NEAR_SIZE = vec3(14.0, 6.0, 16.0), FAR_AT = vec3(-30.0, -1.0, -8.0), FAR_SIZE = vec3(72.0, 18.0, 66.0);
#ifndef STREET_VOLUME
layout(binding = 6) uniform sampler3D uNear;
layout(binding = 7) uniform sampler3D uFar;
// Whether and where a ray that is not the eye's meets the street: exact for its first centimetres, then through the volumes.
float groundOn(vec3 o, vec3 v, out int id) {      // where a falling ray meets the pavement or the road
    id = SLAB; if (v.y > -1e-4) return 1e3;
    float t = (KERB_H - o.y) / v.y; if (t > 0.0 && pavement(o.xz + v.xz * t).x < 0.0) return t;
    id = ROAD; return max(-o.y / v.y, 0.0);
}
bool seek(vec3 o, vec3 v, float reach, out float t) {
    t = 0.004;
    bool close = all(greaterThan(o, NEAR_AT + 0.3)) && all(lessThan(o, NEAR_AT + NEAR_SIZE - 0.3)); float sure = close ? 0.10 : 0.60;      // as far as the volume here could be wrong
    for (int i = 0; i < 9 && t < sure; ++i) { int id; float d = map(o + v * t, id); if (d < 0.0005) return true; t += max(d * 0.9, close ? 0.006 : 0.02); }
    for (int i = 0; i < 90; ++i) {
        vec3 p = o + v * t, q = (p - NEAR_AT) / NEAR_SIZE; float d, e;
        if (all(greaterThan(q, vec3(0.01))) && all(lessThan(q, vec3(0.99)))) { d = textureLod(uNear, q, 0.0).x; e = 0.006; }
        else { q = (p - FAR_AT) / FAR_SIZE; if (any(lessThan(q, vec3(0.0))) || any(greaterThan(q, vec3(1.0)))) { t = reach + 1.0; return false; } d = textureLod(uFar, q, 0.0).x; e = 0.03; }
        if (d < e) return true;
        t += max(d, e); if (t > reach) return false;
    }
    return true;
}
#else
bool seek(vec3 o, vec3 v, float reach, out float t) { t = 0.0; return false; }
float groundOn(vec3 o, vec3 v, out int id) { id = 0; return 1e3; }
#endif
float gFrom = 0.001;      // where a march may start (the eye's ray knows from the sample before)
bool march(vec3 o, vec3 v, float reach, out float t, out int id) {
    t = gFrom;
    for (int i = 0; i < 260; ++i) {
        vec3 p = o + v * t;
        float d = map(p, id);
        if (d < 0.0004 + 0.00025 * t) return true;
        t += d * 0.82;
        if (t > reach || p.y > 16.0) return false;
    }
    return true;
}
// How the nearest thing lies at p, and which it is when that is not known yet (id below 0). One place in the text asks for the
// distance, in a loop no compiler can lay out flat: laid out, the whole street stood in this shader thirteen times (17 s).
vec3 normalAt(vec3 p, float e, inout int id) {
    vec3 n = vec3(0.0); int none = min(0, int(u_street_ground.x)), first = id < 0 ? -1 : 0;
    for (int i = first + none; i < 4; ++i) {
        vec3 k = i < 0 ? vec3(0.0) : vec3(float(((i + 3) >> 1) & 1), float((i >> 1) & 1), float(i & 1)) * 2.0 - 1.0; int which; float d = map(p + k * e, which);
        if (i < 0) id = which; else n += k * d;
    }
    return normalize(n);
}
// ---- what things are made of
struct Stuff { float soak; vec3 colour; float rough; float f0; vec3 normal; vec3 glow; float film; };   // film: how smooth the water on it lies
float grain(vec2 p) { if (gCoarse) return 0.2;     // how high a stone stands out of the tar here
    float r = 0.0, size = 26.0, high = 1.0, bare = 0.30 + 0.45 * vnoise(p * 2.1 + 40.0);
    for (int i = 0; i < 4; ++i) { vec3 c = cells(p * size + float(i) * 7.3 + 0.35 * vnoise(p * size * 0.6)); r = max(r, high * smoothstep(bare, bare + 0.25, c.z) * (0.3 + 0.7 * fract(c.z * 7.0)) * (1.0 - smoothstep(0.04, 0.46, c.x))); p = mat2(0.8, 0.6, -0.6, 0.8) * p; size *= 1.75; high *= 0.66; }
    return r + 0.06 * vnoise(p * 60.0);
}
Stuff stuffAt(vec3 p, inout int id, float t) {
    Stuff s; s.soak = 1.0; s.glow = vec3(0.0); s.f0 = 0.04; s.film = 0.0;
    s.normal = gCoarse && (id == ROAD || id == SLAB) ? vec3(0, 1, 0) : normalAt(p, gCoarse ? 0.004 : max(0.0012, 0.0006 * t), id);
    vec2 edge = pavement(p.xz);
    float dirt = fbm(p.xz * 1.7 + 4.0);
    if (id == ROAD) {
        float e = 0.0016 + 0.0006 * t, g = grain(p.xz), fade = 1.0 / (1.0 + t * t * 0.02);
        vec2 slope = vec2(grain(p.xz + vec2(e, 0)) - g, grain(p.xz + vec2(0, e)) - g) / e * 0.0021 * fade;
        // stripes of the crossing, worn
        vec2 q = mat2(0.945, 0.326, -0.326, 0.945) * (p.xz - vec2(1.75, 4.55)); float along = q.y / 1.30, bar = abs(fract(along) - 0.5) * 1.30;
        float paint = smoothstep(0.37, 0.355, bar + 0.02 * fbm(p.xz * 11.0)) * step(0.0, along) * step(along, 5.0) * smoothstep(0.0, 0.02, q.x + 0.42 * q.y) * step(q.x, 9.0);
        paint *= smoothstep(0.40, 0.62, fbm(p.xz * 2.6 + 3.0) + 0.42 * fbm(p.xz * 41.0) - 0.30 * g);
        s.colour = mix(vec3(0.036, 0.037, 0.040) * (0.6 + 1.1 * g) * (0.7 + 0.6 * dirt), vec3(0.78, 0.84, 0.90) * (0.7 + 0.5 * dirt), paint * 0.85);
        s.normal = normalize(s.normal - vec3(slope.x, 0.0, slope.y) * (1.0 - 0.6 * paint));
        s.rough = 0.62; s.soak = 1.0 - 0.75 * paint;
        if (edge.x < 0.30 && edge.x > 0.0) {
            vec2 u = vec2(edge.x / 0.10, edge.y / 0.21 + 0.5 * mod(floor(edge.x / 0.10), 2.0)); vec2 b = (0.5 - abs(fract(u) - 0.5)) * vec2(0.10, 0.21); vec3 hh = h3(ivec3(ivec2(floor(u)), 31));
            float seam = 1.0 - smoothstep(0.003, 0.012, min(b.x, b.y)); s.colour = vec3(0.075, 0.070, 0.066) * (0.5 + 0.9 * hh.x) * (1.0 - 0.85 * seam) * (0.6 + 0.8 * fbm(p.xz * 40.0));
            s.normal = normalize(vec3(0, 1, 0) + vec3(hh.y - 0.5, 0.0, hh.z - 0.5) * 0.09 + 0.5 * vec3(slope.x, 0.0, slope.y)); s.f0 *= 1.0 - 0.9 * seam;
        }
        // water: the low places are pools
        float low = fbm(p.xz * 0.9 + 21.0) + 0.10 * exp(-max(edge.x, 0.0) * 3.0) - 0.16 * g + 0.05;
        s.film = smoothstep(0.38, 0.60, low) * (1.0 - 0.45 * paint);
    } else if (id == SLAB || id == KERB) {
        float g = fbm(p.xz * 23.0), pores = smoothstep(0.55, 0.8, vnoise3(p * 160.0));
        vec2 q = settAt(p.xz); ivec2 c = ivec2(floor(q)); vec2 je = (0.5 - abs(q - vec2(c) - 0.5)) * SETT; float joint = id == SLAB ? 1.0 - smoothstep(0.007, 0.022, min(je.x, je.y)) : 0.0;
        vec3 h = h3(ivec3(c, 2));
        s.colour = mix(vec3(0.27, 0.225, 0.18), vec3(0.19, 0.185, 0.18), h.x) * (0.55 + 0.7 * g) * (0.7 + 0.5 * dirt) * (1.0 - 0.4 * pores);
        if (id == KERB) s.colour = vec3(0.24, 0.225, 0.21) * (0.45 + 0.6 * g + 0.5 * vnoise3(p * 210.0)) * (0.75 + 0.5 * h3(ivec3(int(floor(edge.y / 0.92)), 8, 8)).x);
        if (id == KERB) s.rough = mix(1.0, s.rough, smoothstep(0.86, 0.995, s.normal.y));
        s.colour *= 1.0 - 0.8 * joint; s.f0 *= 1.0 - 0.9 * joint;
        s.normal = normalize(s.normal + 0.16 * (vec3(vnoise3(p * 120.0), vnoise3(p * 120.0 + 31.0), vnoise3(p * 120.0 + 57.0)) - 0.5) / (1.0 + t * t * 0.05));
        s.rough = 0.7; s.rough = mix(s.rough, 1.0, joint); s.normal = normalize(mix(s.normal, vec3(0, 1, 0), 0.75 * joint)); s.film = (1.0 - joint) * 0.9 * smoothstep(0.42, 0.58, fbm(p.xz * 2.2 + 2.0)) * smoothstep(-0.0, 0.2, -edge.x);
        // moss in the seams at the back edge
        float moss = smoothstep(0.60, 0.75, fbm3(p * 7.0) + 0.25 * smoothstep(0.02, 0.0, s.normal.y - 0.9));
        s.colour = mix(s.colour, vec3(0.045, 0.055, 0.015), moss * 0.35);
    } else if (id == IRON) {
        float rust = fbm3(p * 22.0); s.colour = mix(vec3(0.05), vec3(0.11, 0.045, 0.02), smoothstep(0.4, 0.7, rust)); s.f0 = 0.35; s.rough = 0.36; s.film = 0.3;
    } else if (id == ZINC) {
        float st = fbm3(p * vec3(14, 3, 14)); float dull = smoothstep(0.35, 0.65, fbm3(p * vec3(9.0, 2.2, 9.0) + 5.0)); s.colour = vec3(0.12, 0.11, 0.10) * (0.5 + st); s.f0 = mix(0.40, 0.31, dull); s.rough = mix(0.46, 0.74, dull) + 0.1 * vnoise3(p * 50.0);
        s.normal = normalize(s.normal + 0.035 * (vec3(vnoise3(p * 33.0), vnoise3(p * 33.0 + 31.0), vnoise3(p * 33.0 + 57.0)) - 0.5)); s.film = 0.0;
    } else if (id == WALL) {
        float st = fbm3(p * vec3(3.5, 0.8, 3.5)), g = fbm3(p * 17.0);
        s.colour = vec3(0.17, 0.145, 0.12) * (0.35 + 0.9 * st) * (0.6 + 0.7 * g) * mix(0.55, 1.0, smoothstep(0.1, 1.3, p.y));
        s.colour = mix(s.colour, vec3(0.05, 0.055, 0.02), 0.5 * smoothstep(0.55, 0.75, fbm3(p * 4.0 + 8.0)) * smoothstep(1.1, 0.2, p.y));
        s.rough = 0.6; s.film = 0.0;
        s.normal = normalize(s.normal + 0.13 * (vec3(fbm3(p * 31.0), fbm3(p * 31.0 + 31.0), fbm3(p * 31.0 + 57.0)) - 0.47));
    } else if (id == HOUSE) {
        float st = fbm3(p * vec3(2.1, 0.5, 2.1)), row = floor(p.y / 0.42), brick = 0.0;
        s.colour = vec3(0.17, 0.142, 0.118) * (0.25 + 1.1 * st) * (0.7 + 0.6 * fbm3(p * 6.0)) * mix(0.45, 1.0, smoothstep(0.0, 1.6, p.y)) * (1.0 - 0.35 * smoothstep(0.46, 0.5, brick)); s.rough = 0.8;
        // small lit windows of the far houses
        if (p.z > 24.0 || p.x > 20.0) {
            s.colour *= 0.30;
            float which = p.z > 48.0 ? 3.0 : p.z > 38.0 && p.x > 10.0 ? 2.0 : p.x > 20.0 ? 1.0 : 0.0; vec2 grid = vec2(1.7 + 0.45 * which, 2.6 + 0.35 * fract(which * 1.7));
            vec2 q = (abs(s.normal.z) > 0.5 ? p.xy : p.zy) / grid; ivec2 c = ivec2(floor(q)); vec2 f = (q - vec2(c) - 0.5) * grid;
            vec3 h = h3(ivec3(c, int(which) + 40)), h2 = h3(ivec3(c, int(which) + 60)); vec2 half_ = vec2(0.30 + 0.16 * h3(ivec3(0, c.y, int(which) + 9)).x, 0.52 + 0.22 * h3(ivec3(0, c.y, int(which) + 19)).y);
            float in_ = smoothstep(0.0, 0.03, half_.x - abs(f.x)) * smoothstep(0.0, 0.03, half_.y - abs(f.y)) * smoothstep(0.015, 0.035, abs(f.x)) * smoothstep(0.015, 0.035, abs(f.y - 0.45 * half_.y));
            float blind = step(0.5, h2.x) * smoothstep(-0.02, 0.02, f.y - half_.y * (1.4 * h2.y - 0.7)), curtain = step(h2.x, 0.5) * smoothstep(0.35, 0.6, abs(f.x) / half_.x + 0.3 * h2.y);
            in_ *= mix(1.0, 0.22, max(blind, curtain)) * (0.35 + 0.9 * exp(-dot(f - vec2(h2.z - 0.5, 0.2), f - vec2(h2.z - 0.5, 0.2)) * 3.0));
            // storeys, sills and dark panes, so that a wall without light is still a house
            float storey = abs(fract(p.y / grid.y + 0.02) - 0.02) * grid.y, sill = smoothstep(0.02, 0.0, abs(f.y + half_.y + 0.06) - 0.05) * smoothstep(0.02, 0.0, abs(f.x) - half_.x - 0.1);
            float dark_ = smoothstep(0.0, 0.04, half_.x - abs(f.x)) * smoothstep(0.0, 0.04, half_.y - abs(f.y));
            if (abs(s.normal.y) < 0.5) { s.colour *= (1.0 + 1.6 * smoothstep(0.10, 0.06, storey) + 1.5 * sill) * (1.0 - 0.75 * dark_); if (dark_ > 0.5) { s.rough = 0.22; s.f0 = 0.05; } }
            // one shop still has its light on
            vec2 shop = vec2(abs(p.x - 19.3), p.y - 1.62); bool open_ = which == 2.0 && shop.x < 2.6 && p.y < 3.2;
            if (open_ && s.normal.z < -0.5) {
                float glass = smoothstep(0.0, 0.05, 1.9 - shop.x) * smoothstep(0.0, 0.05, 0.98 - abs(shop.y)) * smoothstep(0.03, 0.06, abs(abs(p.x - 19.3) - 0.63));
                s.colour *= 0.6; s.glow = AMBER * vec3(1.0, 1.45, 2.6) * glass * (0.30 + 0.9 * exp(-1.4 * shop.y * shop.y - 0.25 * shop.x * shop.x)) * (0.55 + 0.6 * vnoise(p.xy * vec2(3.1, 2.3))) * smoothstep(-0.95, -0.35, shop.y + 0.3 * vnoise(vec2(p.x * 3.7, 1.0)));
                float shelf = smoothstep(0.03, 0.0, abs(fract(shop.y / 0.42) - 0.5) * 0.42 - 0.025) * step(0.7, shop.x), wares = step(0.45, h3(ivec3(int(floor(p.x * 7.0)), int(floor(shop.y / 0.42 + 0.5)), 77)).x) * smoothstep(0.10, 0.25, fract(shop.y / 0.42 + 0.5)) * step(0.7, shop.x);
                vec2 who = vec2(p.x - 19.15, p.y - 0.75); float someone = max(smoothstep(0.03, 0.0, length((who - vec2(0.0, 0.62)) * vec2(1.0, 0.85)) - 0.11), smoothstep(0.03, 0.0, length(max(abs(who - vec2(0.0, 0.1)) - vec2(0.10, 0.30), 0.0)) - 0.09));
                s.glow *= (1.0 - 0.6 * shelf) * (1.0 - 0.55 * wares) * (1.0 - 0.85 * someone);
                s.glow += COOL * vec3(0.4, 0.8, 1.0) * 0.9 * smoothstep(0.05, 0.0, abs(p.y - 2.86) - 0.07) * smoothstep(0.1, 0.0, shop.x - 1.5) * step(0.32, fract(p.x * 1.9 + 0.7 * vnoise(vec2(p.x * 6.0, 3.0))));      // its sign, too far to read
            }
            if (!open_ && h.x > 0.76 && p.y > 1.2 && abs(s.normal.y) < 0.5) s.glow = in_ * mix(AMBER * vec3(1.0, 1.25, 1.8), COOL, step(0.62, h.y)) * (0.25 + 1.3 * h.z * h.z);
        }
    } else if (id == GLOW) {
        vec3 w = p - vec3(3.35, 0.0, 15.6); w.xz = HOUSE_TURN * w.xz; w -= vec3(-1.65, 2.35, 0.10);
        float fold = 0.5 + 0.5 * sin(w.x * 38.0 + 3.0 * vnoise(w.xy * vec2(2.0, 0.8))), drawn_ = smoothstep(0.30, 0.42, abs(w.x) + 0.10 * (w.y - 0.2));
        float room = mix(0.55 + 0.6 * vnoise(w.xy * vec2(2.6, 1.7) + 5.0), 0.42 + 0.35 * fold, drawn_);
        room *= 0.5 + 0.7 * exp(-dot(w.xy - vec2(0.12, 0.05), w.xy - vec2(0.12, 0.05)) * 2.2);
        room *= 1.0 - 0.7 * smoothstep(0.02, -0.02, length((w.xy - vec2(-0.16, -0.74)) * vec2(1.0, 0.7)) - 0.13);
        s.colour = vec3(0.1); s.rough = 0.4; s.glow = AMBER * vec3(1.0, 1.25, 1.7) * 4.2 * room;
    } else if (id == FRAME) { s.colour = vec3(0.10, 0.075, 0.05); s.rough = 0.5; }
    else if (id == CAR) {
        vec3 c = p - PARKED; float x = abs(c.x); s.colour = vec3(0.012, 0.016, 0.022); s.f0 = 0.05; s.rough = 0.24;
        if (c.y < 0.36 || (c.y < 0.64 && x > 0.60 && abs(abs(c.z) - 1.32) < 0.34)) { s.colour = vec3(0.012); s.rough = 0.85; }      // tyres and sill
        else if (c.y > 0.97 && c.y < 1.33) { s.rough = 0.10; s.f0 = 0.06; s.colour = vec3(0.004); }      // glass
        if (c.z < -1.9) {
            float lens = smoothstep(0.02, 0.0, max(abs(x - 0.63) - 0.17, abs(c.y - 0.78) - 0.065)); s.glow = vec3(1.0, 0.035, 0.015) * 1.5 * lens;
            float plate = smoothstep(0.01, 0.0, max(x - 0.25, abs(c.y - 0.60) - 0.055)); s.colour = mix(s.colour, vec3(0.5), plate); s.glow += vec3(0.9, 0.85, 0.7) * 0.16 * plate * (0.5 + 0.5 * vnoise(vec2(c.x * 40.0, 2.0)));
            if (abs(c.y - 0.47) < 0.03) s.colour = vec3(0.10);      // the bumper's edge
        }
    } else { s.colour = vec3(0.045, 0.042, 0.04) * (0.6 + 0.8 * fbm3(p * 9.0)); s.f0 = 0.06; s.rough = p.z > 20.0 ? 0.6 : 0.40; }
    return s;
}
// ---- light
vec3 sky(vec3 v) { float up = max(v.y, 0.0); return mix(vec3(0.010, 0.013, 0.022), vec3(0.003, 0.005, 0.011), smoothstep(0.0, 0.45, up)) * 2.2; }
// What the wet air between here and there holds of each lamp: the light along the ray, in closed form.
vec3 air(vec3 o, vec3 v, float t) {
    vec3 sum = vec3(0.0);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 q = LAMP[i].at - o; float b = dot(q, v), h = sqrt(max(dot(q, q) - b * b, 0.02));
        sum += LIT(i) * LAMP[i].size * LAMP[i].size * PI * (atan((t - b) / h) + atan(b / h)) / h;
    }
    return sum * 0.00016 + vec3(0.0006, 0.0010, 0.0019) * min(t, 45.0) * 0.45;
}
vec3 clear(float t) { return vec3(exp(-0.020 * t)); }
float ggx(float nh, float a) { float a2 = a * a, d = nh * nh * (a2 - 1.0) + 1.0; return a2 / (PI * d * d); }
float smith(float nv, float nl, float a) { float a2 = a * a; return 0.5 / (nl * sqrt(nv * nv * (1.0 - a2) + a2) + nv * sqrt(nl * nl * (1.0 - a2) + a2)); }
float fresnel(float f0, float c) { return f0 + (1.0 - f0) * pow(1.0 - c, 5.0); }
mat3 frame(vec3 n) { vec3 a = abs(n.y) < 0.9 ? vec3(0, 1, 0) : vec3(1, 0, 0), x = normalize(cross(a, n)); return mat3(x, cross(n, x), n); }
vec3 bend(vec3 n, vec3 v, float a) { float r1 = rnd(), r2 = rnd(), c = sqrt((1.0 - r1) / (1.0 + (a * a - 1.0) * r1)), s = sqrt(1.0 - c * c); return frame(n) * vec3(s * cos(2.0 * PI * r2), s * sin(2.0 * PI * r2), c); }

int seenLamp(vec3 o, vec3 v, float t) {
    int k = -1;
    for (int i = 0; i < LAMPS; ++i) { vec3 q = LAMP[i].at - o; float b = dot(q, v); if (b > 0.0 && b < t && dot(q, q) - b * b < LAMP[i].size * LAMP[i].size) { t = b; k = i; } }
    return k;
}
float coneOf(int k, vec3 p) { vec3 q = LAMP[k].at - p; float s2 = LAMP[k].size * LAMP[k].size / dot(q, q); return s2 / (1.0 + sqrt(1.0 - s2)); }   // 1 - cos
vec3 tame(vec3 c, float most) { return c * min(1.0, most / max(max(c.x, max(c.y, c.z)), 1e-6)); }      // a rare bright ray held down, its colour kept
struct Skin { vec3 n; vec3 body; float a, f0, mirror, gloss; };
float gLive, gReach[LAMPS]; bool gNoLamps = false; vec4 gSkin;
vec3 skinLight(Skin k, vec3 v, vec3 w, out float pdf) {       // what goes from w to the eye, times the cosine
    float nl = dot(k.n, w), nv = max(dot(k.n, -v), 0.02); pdf = 0.0; if (nl <= 0.0) return vec3(0.0);
    vec3 h = normalize(w - v); float nh = max(dot(k.n, h), 1e-4), vh = max(dot(-v, h), 1e-4), d = ggx(nh, k.a);
    pdf = k.mirror * d * nh / (4.0 * vh) + (1.0 - k.mirror) * nl / PI;
    return (k.body / PI * (1.0 - fresnel(k.f0, nv)) + k.gloss * d * smith(nv, nl, k.a) * fresnel(k.f0, vh)) * nl;
}
const int HOPS = 3;
float gFar; int gTurn;
vec3 trace(vec3 o, vec3 v) {
    for (int i = 0; i < LAMPS; ++i) gReach[i] = 0.0; gLive = 0.0;
    gSkin = vec4(0.0, 0.0, 0.0, 80.0); vec3 sum = vec3(0.0), through = vec3(1.0); float from = 0.0;     // the pdf of the way here (0: the eye's own ray)
    for (int hop = 0; hop < HOPS; ++hop) {
        float t; int id; bool met; if (hop == 0) { gCoarse = false; met = march(o, v, 80.0, t, id); gFar = met ? t : 80.0; } else { int gid; float tg = groundOn(o, v, gid); met = seek(o, v, min(80.0, tg), t); if (met) id = -1; else if (tg < 80.0) { met = true; t = tg; id = gid; } } if (!met) t = 80.0;
        vec3 got = air(o, v, t) * (hop == 0 ? 1.0 : 0.8);
        int k = seenLamp(o, v, t + 0.3);
        if (k >= 0 && !(gNoLamps && hop == 0)) { float pl = 1.0 / (2.0 * PI * coneOf(k, o)); got += LAMP[k].light * clear(length(LAMP[k].at - o)) * (hop == 0 ? min(1.0, 40.0 / max(LAMP[k].light.x, LAMP[k].light.z)) : from / (from + pl)); }
        if (!met && k < 0) got += sky(v);
        Stuff s; vec3 p = o + v * t;
        if (met) { s = stuffAt(p, id, t); got += s.glow * clear(t); if (hop == 0) gSkin = vec4(s.normal.xz, s.film, t); }
        got *= through; if (hop > 0) got = tame(got, 3.0);
        sum += got;
        if (!met || k >= 0 || hop == HOPS - 1) break;
        through *= clear(t);
        vec3 n = s.normal;
        float up = smoothstep(0.1, 0.8, n.y), wet = u_street_ground.x * mix(0.45, 1.0, up);
        s.colour *= mix(1.0, 0.5, wet * s.soak);
        n = normalize(mix(n, vec3(0, 1, 0), 0.86 * s.film * u_street_ground.x * up));
        if (dot(n, v) > -0.02) n = normalize(n - v * (dot(n, v) + 0.02));
        Skin q; q.n = n; bool metal = s.f0 > 0.3;
        q.a = mix(s.rough, mix(0.19, 0.095, s.film), wet); q.a = max(q.a * q.a, 0.006);
        q.f0 = max(s.f0, 0.03 * wet * s.f0 / 0.04); q.body = metal ? vec3(0.0) : s.colour;
        q.mirror = metal ? 1.0 : clamp(fresnel(q.f0, max(dot(n, -v), 0.02)) * 1.5 + 0.10, 0.1, 0.9);
        q.gloss = 1.0;
#ifndef STREET_MIRROR
        if (hop == 0 && (id == ROAD || id == SLAB || id == KERB)) { gLive = smoothstep(0.55, 0.85, s.normal.y); q.gloss = 1.0 - gLive; }
#endif
        p += n * 0.002; gCoarse = true;
        // lamps: every one from what the eye meets, one of them after
        int first = hop == 0 ? gTurn : int(rnd() * float(LAMPS)), some = hop == 0 ? 2 : 1;
        for (int j = 0; j < some; ++j) { int i = (first + j * 4) % LAMPS;
            vec3 to = LAMP[i].at - p; float far = length(to), c1 = coneOf(i, p), c = 1.0 - rnd() * c1, e = sqrt(max(1.0 - c * c, 0.0)), r = rnd() * 2.0 * PI;
            vec3 w = frame(to / far) * vec3(e * cos(r), e * sin(r), c); float pb, pl = 1.0 / (2.0 * PI * c1);
            vec3 f = skinLight(q, v, w, pb); if (max(f.x, max(f.y, f.z)) <= 0.0 && !(hop == 0 && gLive > 0.0)) continue;
            float t2, past = hop == 0 && id == WALL && p.z > 3.5 ? 1.2 : 0.0; if (seek(p + w * past, w, far - 0.45 - past, t2) && t2 < far - 0.5 - past) continue;      // the near post draws no ruled line on the pier
            if (hop == 0) gReach[i] = 4.0;
            vec3 add = through * f * LAMP[i].light * clear(far) / (pl + pb) * (hop == 0 ? 4.0 : float(LAMPS));
            sum += tame(add, hop == 0 ? 400.0 : 3.0);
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
layout(rgba16f, binding = %d) uniform image2D %s;
"""
_PLAN = """
layout(rgba32f, binding = %d) readonly uniform image2D uProgress;
// The band to march now: its first row, which sample it is; false once every row has them all.
bool due(out int first, out int turn) {
    int count = int(imageLoad(uProgress, ivec2(0)).y), rows = int(u_street_plan.y), bands = (int(u_street_size.y) + rows - 1) / rows;
    first = (count - bands * (count / bands)) * rows; turn = count / bands; return turn < int(u_street_plan.z);
}
"""


def progress_text() -> str:
    """One texel: the view being marched (0 none) and the bands made of it so far."""
    return (_VERSION + "layout(local_size_x = 1) in;\n" + _BLOCK + "layout(rgba32f, binding = 1) uniform image2D uProgress;\nvoid main() {\n"
            "    vec4 was = imageLoad(uProgress, ivec2(0)); float view = u_street_plan.x + 1.0;\n"
            "    imageStore(uProgress, ivec2(0), vec4(view, was.x == view ? was.y + 1.0 : 0.0, 0.0, 0.0));\n}\n")


def volume_text(near: bool) -> str:
    """The distance to the coarse street in every cell of one volume, made once."""
    at, size, _cells = NEAR if near else FAR
    return (_VERSION + "#define STREET_VOLUME\nlayout(local_size_x = 4, local_size_y = 4, local_size_z = 4) in;\nconst vec4 u_street_ground = vec4(1.0);\n" + STREET_GLSL
            + "layout(r16f, binding = 1) writeonly uniform image3D uVolume;\nvoid main() {\n"
              "    ivec3 at = ivec3(gl_GlobalInvocationID), n = imageSize(uVolume); if (any(greaterThanEqual(at, n))) return;\n"
              f"    imageStore(uVolume, at, vec4(mapWhole(vec3{at} + (vec3(at) + 0.5) / vec3(n) * vec3{size})));\n}}\n")


def street_text() -> str:
    """A band of the view, one more sample."""
    return _VERSION + _LOCAL + _BLOCK + VIEW_GLSL + STREET_GLSL + "".join(
        _MIX % pair for pair in ((1, "uStreet"), (2, "uSkin"), (3, "uReachA"), (4, "uReachB"))) + _PLAN % 5 + """
void main() {
    int first, turn; if (!due(first, turn)) return;
    ivec2 size = ivec2(u_street_size.xy), at = ivec2(gl_GlobalInvocationID.xy) + ivec2(0, first);
    if (at.y >= first + int(u_street_plan.y) || any(greaterThanEqual(at, size))) return;
    gSeed = mixed(uvec3(at, turn)).x; gTurn = (turn + int(mixed(uvec3(at, 5)).x & 3u)) & 3;
    vec2 in_ = vec2(rnd(), rnd()); if (turn == 0) in_ = vec2(0.5);      // the first sample is the pixel's middle: what the water lies on
    vec2 px = (vec2(at) + in_ - 0.5 * vec2(size)) / float(size.x);
    vec3 v = viewRay(px), side = normalize(cross(vec3(0, 1, 0), v)), over = cross(v, side);
    float r = turn == 0 ? 0.0 : sqrt(rnd()) * 0.010, q = rnd() * 2.0 * PI; vec3 off = side * r * cos(q) + over * r * sin(q);      // the lens, sharp at the kerb
    vec3 aim = v * (3.6 / max(dot(v, viewRay(vec2(0.0))), 0.1)), eye = u_street_eye.xyz + off; v = normalize(aim - off);
    if (turn > 0) {      // the eye's ray starts where the nearest thing round this pixel was
        float near = 1e9; for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) near = min(near, imageLoad(uSkin, clamp(at + ivec2(x, y), ivec2(0), size - 1)).w);
        gFrom = max(0.001, near * 0.985 - 0.03);
    }
    vec3 c = trace(eye, v); if (any(isnan(c)) || any(isinf(c))) c = vec3(0.0);
    if (turn == 0) imageStore(uSkin, at, gSkin);
    float share = 1.0 / float(turn + 1);
    vec4 light = vec4(c, gLive), a = vec4(gReach[0], gReach[1], gReach[2], gReach[3]), b = vec4(gReach[4], gReach[5], gReach[6], gReach[7]);
    if (turn > 0) { light = mix(imageLoad(uStreet, at), light, share); a = mix(imageLoad(uReachA, at), a, share); b = mix(imageLoad(uReachB, at), b, share); }
    imageStore(uStreet, at, light); imageStore(uReachA, at, a); imageStore(uReachB, at, b);
}
"""


def mirror_text() -> str:
    """What flat water would show, a little wider than the view; alpha how far away it is."""
    return _VERSION + "#define STREET_MIRROR\n" + _LOCAL + _BLOCK + VIEW_GLSL + STREET_GLSL + _MIX % (1, "uMirror") + _PLAN % 2 + f"""
void main() {{
    int first, turn; if (!due(first, turn)) return;
    ivec2 size = imageSize(uMirror), at = ivec2(gl_GlobalInvocationID.xy) + ivec2(0, first / 2);
    if (at.y >= (first + int(u_street_plan.y)) / 2 || any(greaterThanEqual(at, size))) return;
    gSeed = mixed(uvec3(at, turn + 4096)).x; gTurn = (turn + int(mixed(uvec3(at, 6)).x & 3u)) & 3; gNoLamps = true;
    vec3 v = viewRay((vec2(at) + vec2(rnd(), rnd()) - 0.5 * vec2(size)) / float(size.x) * {MIRROR_WIDER!r}); v.y = -v.y;
    vec3 eye = u_street_eye.xyz * vec3(1.0, -1.0, 1.0), c = vec3(0.0); float away = 80.0;
    if (v.y > -0.02) {{
        float t0 = v.y > 1e-3 ? (u_street_eye.y + 0.02) / v.y : 60.0; vec3 o = eye + v * max(t0, 0.0);
        if (t0 < 60.0) {{ c = trace(o, v); away = gSkin.w; }} else c = sky(v);
    }}
    if (any(isnan(c)) || any(isinf(c))) c = vec3(0.0);
    // Held down: a lamp's own hood would lie on the road as one smooth blob.
    vec4 light = vec4(tame(c, 1.1), away);
    if (turn > 0) light = mix(imageLoad(uMirror, at), light, 1.0 / float(turn + 1));
    imageStore(uMirror, at, light);
}}
"""


__all__ = ["FAR", "LAMPS", "MIRROR_WIDER", "NEAR", "STREET_GLSL", "VIEW_GLSL", "VIEW_MEMBERS", "mirror_text", "progress_text", "street_text", "volume_text"]
