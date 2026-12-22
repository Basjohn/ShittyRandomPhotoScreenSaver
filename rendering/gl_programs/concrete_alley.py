"""Concrete Rain's second place, the alley (step 6c, ``Docs/Tasks/Design/Concrete_Rain.md``; plate
``Plates/Concrete_Rain_Alley.webp``): what stands where, of what, its lamps and its air. How a ray finds it and how light
falls is every place's (``concrete_street``); so is the water. The lamps keep the street's roles: 3 and 6 are the small cool
ones the snare moves, 5 and 7 fill from where no eye looks.

There is no pavement: ``pavement`` says so, and the whole ground is one road under water."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import LIGHT_GLSL, MARCH_GLSL, NUMBERS_GLSL, STREET_GLSL

#: The home view: the eye and its focal length in widths, and where it looks (yaw, pitch down).
EYE, AIM = (0.0, 0.9, 0.0, 0.62), (-0.114, -0.136)

_PLACE = """
// ---- the place. x right, y up, z away; metres.
const float ROOF = 27.0, KERB_H = 0.0, KERB_W = 0.0, SMEAR = 0.05, RIMS = 1.5, GREY = 0.22, CRESTS = 5.0, RIPPLES = 2.6, BROKEN = 0.7, FACETS = 1.0, STANDING = 1.0, SHOWS = 4.4, VEIL = 1.15, HELD = 0.10, LENS = 0.22, BENDS = 32.0; const vec4 SPLASH = vec4(3.4, 0.80, 1.0, 1.3), RAIN = vec4(0.52, 4.2, 1.45, 0.80); const vec3 BOLD = vec3(5.0, 1.05, 0.62);
const mat2 TURN = mat2(1.0, 0.0, 0.0, 1.0);
const vec2 TAG[14] = vec2[14](vec2(1.397, 0.876), vec2(1.362, 1.344), vec2(1.296, 1.343), vec2(1.276, 0.889), vec2(1.218, 1.243), vec2(1.133, 0.968), vec2(1.067, 1.268), vec2(1.053, 0.863), vec2(0.954, 1.189), vec2(0.973, 1.006), vec2(1.024, 0.915), vec2(0.776, 0.993), vec2(0.996, 0.915), vec2(0.877, 0.674));
const int ROAD = 1, SLAB = 2, KERB = 3, IRON = 4, STEEL = 5, BRICK = 6, HOUSE = 7, GLASS = 8, SKIP = 9, BAG = 10, DOOR = 11, STONE = 12;
struct Lamp { vec3 at; float size; vec3 light; };   // light: power over the ball's own disc
const int LAMPS = 8;
const vec3 WHITE = vec3(0.80, 0.94, 1.0), WARM = vec3(1.0, 0.56, 0.21), COOL = vec3(0.62, 0.84, 1.0);
#ifndef SPRAY_CLOCK
#define SPRAY_CLOCK 0.0
#endif
#ifndef LIT
#define LIT(i) LAMP[i].light
#endif
const Lamp LAMP[LAMPS] = Lamp[LAMPS](      // the lamp on the post, the one at the end; the window; the doorway; the glow behind the houses; fills
    Lamp(vec3(1.64, 4.29, 7.5), 0.13, vec3(1.0, 0.95, 0.86) * 1300.0),
    Lamp(vec3(-1.07, 4.76, 21.6), 0.13, WHITE * 900.0),
    Lamp(vec3(-3.60, 3.1, 5.4), 0.30, WARM * 0.25),
    Lamp(vec3(-0.13, 3.07, 26.3), 0.04, COOL * 990.0),
    Lamp(vec3(3.0, 27.0, 62.0), 0.50, COOL * 60.0),
    Lamp(vec3(0.8, 6.0, -3.0), 0.30, WHITE * 44.0),
    Lamp(vec3(3.72, 5.75, 15.3), 0.05, COOL * 60.0),
    Lamp(vec3(-0.6, 7.5, 1.0), 0.30, WHITE * 40.0));
vec2 pavement(vec2 p) { return vec2(9.0, 0.0); }      // nothing but road
const vec2 SETT = vec2(0.62, 0.88);
vec2 settAt(vec2 p) { return p / SETT; }
float roadHeight(vec2 p, float edge) { return 0.0; }
const float LEFT = -4.1, LEFT_FAR = -2.0, STEP = 39.5, RIGHT_FAR = 1.46, STEP_R = 19.9, RIGHT = 3.95, END = 27.0;
// Bricks in stretcher bond: how far in the mortar lies here (0..1), and which brick.
vec2 bond(vec2 q, vec2 brick, out ivec2 which) { vec2 u = q / brick; float row = floor(u.y); u.x += 0.5 * mod(row, 2.0) + 0.16 * (h3(ivec3(int(row), 4, 61)).x - 0.5); which = ivec2(int(floor(u.x)), int(row)); return (0.5 - abs(fract(u) - 0.5)) * brick; }
const vec2 SMALL = vec2(0.150, 0.056), LARGE = vec2(0.170, 0.079), ROUGH = vec2(0.150, 0.146), NEARBY = vec2(0.098, 0.077);
vec2 brickAt(vec3 p) { return p.x < LEFT + 0.2 ? p.z > 6.8 ? ROUGH : NEARBY : p.x > 2.6 && p.z < 27.0 ? LARGE : SMALL; }
float bricks(vec2 q, vec2 brick) {      // how far this wall stands back from its plane: worn faces, some sunk, some proud, their arrises rounded
    if (gCoarse) return 0.022; ivec2 which; vec2 b = bond(q + 0.005 * (vec2(vnoise(q * 17.0), vnoise(q * 17.0 + 40.0)) - 0.5), brick, which); vec3 own = h3(ivec3(which, 62)); float edge = min(1.8 * b.x, b.y) + 0.006 * (vnoise(q * 34.0) - 0.5);
    return (brick.y > 0.078 && brick.y < 0.11 ? 0.007 : brick.y > 0.11 ? 0.004 : 0.012) * smoothstep(0.17, 0.05, edge / brick.y) + (brick.y > 0.11 ? 0.003 : 0.010) * own.x * own.x + 0.004 * vnoise(q * 21.0 + own.yz * 9.0) + (brick.y > 0.11 ? 0.004 : 0.012) * smoothstep(0.66, 0.80, vnoise(q * 4.1 + 9.0) * 0.6 + 0.4 * own.y);
}
float bricks(vec2 q) { return bricks(q, SMALL); }
// The near wall on the right does not run with the alley: it turns towards the eye (measured in the plate: its courses lie level only so).
const vec2 TURN_AT = vec2(3.23, 6.94), TURN_WAY = vec2(0.537, -0.843);
float turned(vec2 p) { return dot(p - TURN_AT, TURN_WAY); }
// The skip: along its front, up, and from its front to the wall behind.
const vec2 SKIP_AT = vec2(-2.52, 4.35), SKIP_WAY = vec2(0.328, 0.945);      // its near side runs straight to the wall, its front along the alley
vec3 skipSpace(vec3 p) { vec2 q = p.xz - SKIP_AT; float a = q.y / SKIP_WAY.y; return vec3(a, p.y, a * SKIP_WAY.x - q.x); }
float lidAt(float back) { return 1.08 + 0.42 * back; }
float skip(vec3 p, out bool lid) {
    vec3 q = skipSpace(p) - vec3(0.75, 0.0, 0.79); lid = false; float round_ = length(max(abs(q.xz) - vec2(0.92, 0.98), 0.0)); if (round_ > 0.6) return round_ * 0.8 - 0.1;
    float top = lidAt(q.z + 0.79), slope = 0.925; vec2 side = (abs(q.xz) - vec2(0.75, 0.79)) * 0.945; float dent = gCoarse ? 0.020 : 0.014 * vnoise3(p * 2.7) + 0.004 * vnoise3(p * vec3(9.0, 2.0, 9.0));
    float body = max(max(side.x, side.y) + dent, max((q.y - top + 0.03) * slope, -0.02 - q.y));
    float rail = max(abs(q.y - 0.84) - 0.030, max(side.x, side.y) - 0.045); rail = min(rail, max(abs(q.y - top + 0.075) - 0.035, max(side.x, side.y) - 0.040)); rail = max(rail, q.z + 0.74); rail = min(rail, max(abs(q.y - top + 0.045) - 0.020, max(side.x, side.y) - 0.030)); body = min(body, max(rail, -0.02 - max(side.x, side.y)));
    float along = abs(fract(q.x / 0.19) - 0.5) * 0.19, rib = gCoarse ? -0.03 : 0.026 * smoothstep(0.085, 0.035, along);
    float cover = max(max(abs(q.x) - 0.82, abs(q.z) - 0.86) * 0.945, abs((q.y - top - 0.010) * slope - 0.5 * rib) - 0.014 - 0.5 * rib);
    if (cover < body) { lid = true; return cover; } return body;
}
float egg(vec3 q, vec3 r) { float a = length(q / r); return a * (a - 1.0) / max(length(q / (r * r)), 1e-3); }
const vec4 FOLD[29] = vec4[29](vec4(0.020, -0.020, 0.200, -0.180), vec4(0.200, -0.180, 0.295, -0.284), vec4(0.070, -0.060, 0.220, -0.165), vec4(0.220, -0.165, 0.310, -0.250), vec4(0.035, -0.012, 0.390, -0.154), vec4(0.390, -0.154, 0.470, -0.190), vec4(0.000, 0.000, 0.001, 0.000), vec4(0.000, 0.000, 0.001, 0.000), vec4(0.000, 0.000, 0.001, 0.000), vec4(0.000, 0.000, 0.001, 0.000), vec4(0.024, 0.000, 0.177, -0.012), vec4(0.177, -0.012, 0.390, -0.095), vec4(-0.024, -0.012, -0.154, -0.047), vec4(-0.154, -0.047, -0.343, -0.165), vec4(-0.343, -0.165, -0.378, -0.225), vec4(-0.035, -0.024, -0.200, -0.154), vec4(-0.200, -0.154, -0.260, -0.225), vec4(-0.012, -0.035, -0.060, -0.270), vec4(-0.060, -0.270, -0.130, -0.510), vec4(0.002, -0.035, 0.017, -0.106), vec4(0.295, -0.083, 0.414, -0.190), vec4(0.414, -0.190, 0.437, -0.270), vec4(0.030, -0.040, 0.210, -0.170), vec4(0.210, -0.170, 0.385, -0.300), vec4(0.043, -0.030, 0.270, -0.130), vec4(0.270, -0.130, 0.370, -0.210), vec4(0.370, -0.210, 0.400, -0.310), vec4(0.030, -0.070, 0.157, -0.210), vec4(0.157, -0.210, 0.240, -0.256));      // as the eye sees them from the knot: the near bag's, then the far heap's
const float FOLD_HOW[29] = float[29](1.00, 1.00, 0.45, 0.45, 0.45, 0.45, 0.85, 0.85, 0.85, 0.85, 0.30, 0.30, 0.30, 0.30, 0.30, 0.35, 0.35, 0.08, 0.08, 0.25, 0.35, 0.35, 1.00, 1.00, 0.70, 0.70, 0.70, 0.35, 0.35);
const vec4 NEAR_BAG = vec4(-3.24, -0.05, 3.93, 1.06), FAR_BAG = vec4(-2.44, -0.04, 9.00, 1.18);
const vec3 NECK = vec3(-0.12, 0.52, 0.02);      // where a bag is tied, for one a metre wide
float loop_(vec2 k) { vec2 q = mat2(0.97, 0.24, -0.24, 0.97) * (k - vec2(-0.066, 0.052)); return (length(q * vec2(0.80, 2.7)) - 0.068 - 0.012 * sin(3.0 * atan(q.y, q.x) + 1.0)) * 0.7; }      // the knot's own loop, flopped over
float bag(vec3 p, vec3 at, float big, float serial) {      // a full bag slumped to one side, its plastic drawn taut from the knot
    vec3 q = (p - at) / big; float near = length(q - vec3(0.05, 0.2, 0.0)) - 0.80; if (near > 0.3) return near * big;
    float d = smin(egg(q - vec3(-0.08, 0.05, 0.0), vec3(0.46, 0.50, 0.34)), egg(q - vec3(0.18, 0.03, -0.02), vec3(0.38, 0.40, 0.29)), 0.32) + 0.02; if (gCoarse) return (d + 0.05) * big; d += 0.075 * (vnoise3(q * 2.6 + serial) - 0.45) * smoothstep(0.42, 0.20, q.y) + 0.03 * smoothstep(-0.05, -0.40, q.x) * q.y;
    vec3 k = q - NECK; { float s1 = dot(k, vec3(0.42, 0.907, 0.0)), s2 = dot(k, vec3(-0.30, 0.950, -0.09)), s3 = dot(k, vec3(0.10, 0.80, -0.59)), tent = -smin(-smin(-s1, -s2, 0.03), -s3, 0.03); tent = max(max(s1, s2), s3) - 0.015; d = -smin(-d, -tent, 0.05); } float th = atan(k.z, k.x), away = length(k); d = smin(d, capsule(q, NECK - vec3(0.0, 0.09, 0.0), NECK + vec3(0.0, 0.03, 0.0), 0.035), 0.13); d = min(d, smin(capsule(q, NECK + vec3(0.0, 0.03, 0.0), NECK + vec3(-0.075, 0.07, 0.03), 0.022), capsule(q, NECK + vec3(0.0, 0.03, 0.0), NECK + vec3(0.07, 0.045, -0.03), 0.020), 0.03)); d = min(d, 0.5 * (length(vec2(loop_(k.xy), k.z)) - 0.010));
    float pull = 0.0; for (int i = 0; i < 1; ++i) { float u = th * (i == 0 ? 2.4 : 5.2) + serial * (i == 0 ? 1.0 : 2.3) + 0.35 * vnoise(vec2(away * 5.0, th * 2.0 + serial)); float cell = floor(u), own = h3(ivec3(int(cell), int(serial), 66 + i)).x; float line_ = abs(fract(u) - 0.3 - 0.4 * own); pull += (i == 0 ? 1.0 : 0.55) * exp(-line_ * (i == 0 ? 9.0 : 7.0)) * smoothstep(0.65 + 0.35 * own, 0.10, away); }      // creases from the knot, each dying out where it will
    float slack = abs(2.0 * vnoise3(q * vec3(5.0, 3.0, 5.0) + serial + 0.9 * vnoise3(q * 6.0)) - 1.0), fine = abs(2.0 * vnoise3(q * vec3(12.0, 7.0, 12.0) + serial + vnoise3(q * 11.0)) - 1.0);
    return (d - 0.022 * pull * smoothstep(0.03, 0.12, away) - 0.004 * exp(-5.0 * fine) + 0.012) * 0.60 * big;
}
// The fire escape on the left wall: an open landing with its rail, a small one below, the stairs between, what carries them.
float grid(vec3 p, vec3 lo, vec3 hi) {      // bars across, a frame round them
    vec3 m = 0.5 * (lo + hi), b = 0.5 * (hi - lo), q = p - m; float plate = box(q, b, 0.0); if (gCoarse || plate > 0.2) return plate; float thin = max(plate, abs(q.y + b.y - 0.02) - 0.008);
    vec2 rim = b.xz - abs(q.xz); float bars = min(abs(fract(q.z / 0.24) - 0.5) * 0.24 - 0.016, abs(fract(q.x / 0.475 + 0.5) - 0.5) * 0.475 - 0.045); return min(max(thin, bars), max(plate, min(rim.x, rim.y) - 0.06));
}
float rail(vec3 p, vec3 lo, vec3 hi, float high) {      // along the outer side and both ends
    vec2 m = 0.5 * (lo.xz + hi.xz), b = 0.5 * (hi.xz - lo.xz), q = p.xz - m; float up = p.y - hi.y; vec2 e = vec2(q.x - b.x, abs(q.y) - b.y);
    float edge = min(max(abs(e.x), e.y), max(abs(e.y), abs(q.x) - b.x)); float d = min(length(vec2(edge, up - high)) - 0.038, length(vec2(edge, up - 0.5 * high)) - 0.020); if (gCoarse) return d;
    float every = min(length(vec2(e.x, (fract(q.y / 0.40 + 0.5) - 0.5) * 0.40)), length(vec2(e.y, (fract(q.x / 0.40 + 0.5) - 0.5) * 0.40))); return min(d, max(every - 0.019, max(abs(up - 0.5 * high) - 0.5 * high, max(abs(q.x) - b.x - 0.02, abs(q.y) - b.y - 0.02))));
}
float escape(vec3 p) {
    float near = box(p - vec3(LEFT + 0.95, 5.0, 11.8), vec3(1.0, 6.0, 3.4), 0.0); if (near > 0.5) return near;
    vec3 a0 = vec3(LEFT, 5.74, 9.2), a1 = vec3(LEFT + 1.9, 5.90, 14.0), b0 = vec3(LEFT, 3.98, 9.35), b1 = vec3(LEFT + 1.05, 4.13, 10.5);
    float d = min(grid(p, a0, a1), rail(p, a0, a1, 1.05)); d = min(d, min(grid(p, b0, b1), 1e3)); { vec3 up = vec3(0.0, 3.0, 0.0); d = min(d, min(grid(p, a0 + up, a1 + up), rail(p, a0 + up, a1 + up, 1.05))); }
    for (int k = 0; k < 2; ++k) { float z = k == 0 ? 9.35 : 13.7; d = min(d, box(p - vec3(LEFT + 0.95, 5.76, z), vec3(0.95, 0.085, 0.050), 0.0)); d = min(d, box(p - vec3(LEFT + 1.86, 7.4, k == 0 ? 9.24 : 13.96), vec3(0.060, 1.6, 0.060), 0.0)); d = min(d, box(p - vec3(k == 0 ? -4.00 : -3.05, 4.95, 9.36), vec3(0.055, 0.90, 0.055), 0.0)); d = min(d, box(p - vec3(-3.52, k == 0 ? 4.39 : 4.79, 9.36), vec3(0.47, 0.040, 0.035), 0.0)); }
    d = min(d, box(p - vec3(-3.05, 2.80, 11.0), vec3(0.095, 2.95, 0.095), 0.01)); d = min(d, capsule(p, vec3(-3.05, 4.14, 11.05), vec3(-2.22, 5.66, 12.70), 0.075)); d = min(d, box(p - vec3(LEFT + 0.95, 5.74, 11.0), vec3(0.95, 0.075, 0.050), 0.0));
    return d;
}
const vec3 PANE = vec3(LEFT, 2.88, 5.72); const vec2 PANE_HALF = vec2(0.97, 1.42);
const float BARS[10] = float[10](4.755, 5.12, 5.32, 5.49, 5.65, 5.81, 5.95, 6.13, 6.31, 6.52), THICK[10] = float[10](0.012, 0.009, 0.010, 0.026, 0.034, 0.010, 0.012, 0.009, 0.013, 0.011), ACROSS[6] = float[6](3.60, 3.28, 2.93, 2.62, 2.38, 2.05), DEEP[6] = float[6](0.013, 0.016, 0.055, 0.013, 0.016, 0.014);      // the barred window: its middle, half its width and height
float cable(vec3 p, vec3 a, vec3 b, float sag, float r) { float t = clamp((p.x - a.x) / (b.x - a.x), 0.0, 1.0); vec3 q = mix(a, b, t); q.y -= 4.0 * sag * t * (1.0 - t); vec3 way = (b - a) / (b.x - a.x); return length(p - q) / length(vec3(way)) - r; }
const float BAND[7] = float[7](0.594, 1.457, 1.655, 2.985, 4.44, 4.55, 6.30);      // the post's collars
float mapAlley(vec3 p, out int id) {
    id = ROAD; float d = p.y, one;
    if (p.x < LEFT + 0.4 && p.z < STEP + 0.3) {      // the left wall, its window, a door further on, a downpipe
        vec2 w = abs(p.zy - PANE.zy) - PANE_HALF; one = max(p.x - LEFT + mix(0.004, bricks(p.zy, brickAt(p)), smoothstep(0.0, 0.05, max(w.x, w.y))), p.y - 9.0); float hole = max(max(w.x, w.y), LEFT - 0.12 - p.x);
        vec2 door_ = abs(p.zy - vec2(12.8, 1.95)) - vec2(0.95, 2.0); one = max(one, -max(max(w.x, w.y), LEFT - 0.26 - p.x)); one = max(one, -max(max(door_.x, door_.y), LEFT - 0.24 - p.x)); one = max(one, p.z - STEP);
        if (one < d) { d = one; id = BRICK; }
        one = max(max(w.x, w.y), abs(p.x - LEFT + 0.17) - 0.02); if (one < d) { d = one; id = GLASS; }
        if (max(w.x, w.y) < 0.3) { float b = 1e3, c = 1e3; for (int i = 0; i < 10; ++i) b = min(b, length(vec2(p.x - LEFT + 0.10, p.z - BARS[i])) - THICK[i]); for (int i = 0; i < 6; ++i) c = min(c, max(abs((p.y - 0.9) * 1.026 + 0.9 - ACROSS[i]) - DEEP[i], abs(p.x - LEFT + 0.13) - 0.025)); one = min(max(b, w.y), max(c, w.x)); if (one < d) { d = one; id = IRON; } }
        one = box(p - vec3(LEFT - 0.135, 2.045, PANE.z), vec3(0.035, 0.025, PANE_HALF.x), 0.004); if (one < d) { d = one; id = STONE; }
        one = max(door_.x, door_.y); one = max(one, abs(p.x - LEFT + 0.25) - 0.03); if (one < d) { d = one; id = DOOR; }
        one = length(p.xz - vec2(LEFT + 0.15, 15.05)) - 0.115 - (gCoarse ? 0.0 : 0.02 * step(abs(fract(p.y / 2.1) - 0.5), 0.02)); if (one < d) { d = one * 0.9; id = STEEL; }
        one = min(box(p - vec3(LEFT + 0.05, 4.20, 22.7), vec3(0.14, 0.040, 7.0), 0.01), box(p - vec3(LEFT + 0.03, 5.45, 32.0), vec3(0.12, 0.045, 6.9), 0.01)); one = min(one, min(box(p - vec3(LEFT + 0.25, 4.02, 27.0), vec3(0.36, 0.060, 2.7), 0.01), box(p - vec3(LEFT + 0.04, 1.16, 16.4), vec3(0.15, 0.050, 0.72), 0.01))); if (one < d) { d = one; id = IRON; } for (int k = 0; k < 4; ++k) { one = k == 3 ? length(p.xz - vec2(LEFT + 0.16, 35.6)) - 0.10 : box(p - vec3(LEFT + 0.03, 2.0, k == 0 ? 16.1 : k == 1 ? 19.4 : 29.6), vec3(0.12, 2.15, 0.16), 0.01); if (one < d) { d = one; id = STEEL; } }
    } else d = min(d, max(p.x - LEFT, p.z < STEP ? 0.05 : 0.0) + (p.z < STEP ? 0.0 : 1e3));
    if (p.z > STEP - 0.6) { one = max(p.x - LEFT_FAR + bricks(p.zy), STEP - p.z + bricks(p.xy)); one = max(one, p.y - 5.7); { vec2 g = vec2(fract((p.z - 19.9) / 2.7) - 0.5, fract((p.y - 1.5) / 3.1) - 0.5) * vec2(2.7, 3.1); one = max(one, -max(max(abs(g.x) - 0.55, abs(g.y) - 0.85), LEFT_FAR - 0.16 - p.x)); } if (one < d) { d = one; id = BRICK; } }
    else d = min(d, max(STEP - p.z, 0.05));
    {      // on the right: the near wall, turned; a dark gap; a pier with the post before it; then the far wall, shuttered from half way
        float s_ = turned(p.xz), out_ = dot(p.xz - TURN_AT, vec2(-0.843, -0.537)); if (s_ > -0.6) { one = max(max(out_ + bricks(vec2(s_, p.y), LARGE), -s_), p.y - 7.0); if (one < d) { d = one; id = BRICK; } } else d = min(d, max(-s_ - 0.1, 0.05));
        one = max(max(abs(p.x - 3.12) - 0.14, abs(p.z - 8.0) - 0.30) + bricks(abs(p.z - 7.7) < 0.03 ? p.xy : p.zy), p.y - 8.0); if (one < d) { d = one; id = BRICK; }
        one = RIGHT - p.x + (p.z < 13.0 ? bricks(p.zy) : 0.02); vec2 bay = abs(p.zy - vec2(14.5, 1.9)) - vec2(3.1, 1.9); one = max(one, -max(max(bay.x, bay.y), p.x - RIGHT - 0.28)); one = max(max(one, p.y - 7.5 - 0.6 * step(17.0, p.z)), 7.4 - p.z);
        if (one < d) { d = one; id = BRICK; } if (p.z > 11.0 && p.z < 26.0 && p.x > 3.0) { one = max(max(bay.x, bay.y), RIGHT + 0.20 - p.x - 0.020 * smoothstep(0.10, 0.02, abs(fract(p.z / 0.92) - 0.5)) + 0.004 * vnoise(p.zy * vec2(30.0, 3.0))); if (one < d) { d = one; id = DOOR; } one = min(box(p - vec3(RIGHT, 3.84, 15.9), vec3(0.10, 0.035, 4.4), 0.01), box(p - vec3(RIGHT, 5.35, 18.5), vec3(0.06, 0.035, 7.0), 0.01)); if (one < d) { d = one; id = IRON; } one = box(p - vec3(RIGHT, 4.22, 22.4), vec3(0.14, 0.42, 0.34), 0.01); if (one < d) { d = one; id = STONE; } one = min(min(length(p.xz - vec2(RIGHT - 0.06, 12.2)), length(p.xz - vec2(RIGHT - 0.06, 17.45))), length(p.xz - vec2(RIGHT - 0.06, 23.5))) - 0.055; if (one < d) { d = one; id = STEEL; } }
    }
    bool lid; one = skip(p, lid); if (one < d) { d = one; id = SKIP; }
    one = min(bag(p, NEAR_BAG.xyz, NEAR_BAG.w, 3.0), bag(p, vec3(-3.86, -0.05, 4.02), 0.90, 9.0));      // heaps: one against the skip and the wall, one on the wall by the escape's leg, one round the bin
    if (p.z > 7.0) { one = min(one, bag(p, FAR_BAG.xyz, FAR_BAG.w, 11.0)); one = min(one, bag(p, vec3(-1.84, -0.16, 8.80), 0.58, 17.0)); one = min(one, bag(p, vec3(-3.55, -0.04, 9.15), 1.20, 23.0)); one = min(one, bag(p, vec3(-2.24, 0.0, 20.15), 0.85, 5.0)); one = min(one, bag(p, vec3(-1.04, -0.04, 20.35), 0.66, 8.0)); } if (one < d) { d = one; id = BAG; }
    {      // the post, its bands, its arm and the hood
        vec2 q = p.xz - vec2(2.79, 7.42); float r = length(q); if (r < 1.9) { float wide = gCoarse ? 0.200 : 0.216; for (int i = 0; i < 7; ++i) wide += 0.018 * smoothstep(0.036, 0.030, abs(p.y - BAND[i])); one = (r - wide) * 0.8; if (!gCoarse) one += 0.0014 * vnoise3(p * vec3(60.0, 34.0, 60.0)) + 0.002 * smoothstep(0.55, 0.70, vnoise3(p * vec3(11.0, 5.0, 11.0)));
            one = min(one, capsule(p, vec3(2.70, 4.30, 7.42), vec3(2.20, 4.43, 7.45), 0.032)); one = min(one, capsule(p, vec3(2.20, 4.43, 7.45), vec3(1.68, 4.49, 7.5), 0.030)); vec3 h = p - vec3(1.64, 4.32, 7.5); h.y -= 0.13 * h.z + 0.10 * h.x; float hood = max(length(h * vec3(1.0, 1.75, 1.0)) - 0.27, -h.y); hood = min(hood * 0.6, max(length(h * vec3(1.0, 3.6, 1.0)) - 0.170, h.y) * 0.5); one = min(one, hood); one = min(one, capsule(p, vec3(1.64, 4.46, 7.5), vec3(1.64, 4.55, 7.5), 0.035)); if (one < d) { d = one; id = STEEL; } } else { one = r - 1.8; d = min(d, max(one, 0.05)); }
    }
    if (p.x < LEFT + 2.8 && p.z > 8.0 && p.z < 15.6) { one = escape(p); if (one < d) { d = one; id = IRON; } } else d = min(d, max(max(p.x - LEFT - 2.3, 8.5 - p.z), max(p.z - 15.1, 0.05)));
    if (p.y > 3.4 && p.y < 7.2 && p.z > 8.0 && p.z < 21.0) { one = cable(p, vec3(-2.34, 5.26, 14.00), vec3(2.95, 4.85, 8.60), 0.78, 0.015); one = min(one, cable(p, vec3(-2.34, 5.03, 14.00), vec3(2.95, 4.79, 8.60), 0.98, 0.014)); one = min(one, cable(p, vec3(-2.0, 6.6, 20.4), vec3(3.95, 6.1, 17.0), 0.5, 0.012)); one = min(one, min(capsule(p, vec3(3.95, 6.0, 15.3), vec3(3.62, 6.05, 15.3), 0.03), max(length((p - vec3(3.62, 5.90, 15.3)) * vec3(1.0, 0.8, 1.0)) - 0.13, 5.80 - p.y))); if (one < d) { d = one * 0.9; id = IRON; } }
    if (p.z > 19.0) {      // the end: a wall, the way in, a lamp on its bracket, a bin; a tall house behind
        vec3 q = p - vec3(0.40, 0.0, END); one = box(vec3(abs(q.x) - 1.06, q.y - 1.7, q.z + 0.04), vec3(0.09, 1.75, 0.12), 0.01); if (one < d) { d = one; id = STONE; } one = -q.z + 0.02; vec2 in_ = abs(vec2(q.x, q.y - 1.7)) - vec2(0.98, 1.74); one = max(one, -max(max(in_.x, in_.y), q.z - 0.7)); one = max(max(one, p.y - 6.4), -2.30 - p.x); if (one < d) { d = one; id = BRICK; }
        one = max(max(in_.x, in_.y), 0.55 - q.z + (abs(q.x) < 0.02 ? 0.03 : 0.0)); if (one < d && one > -0.4) { d = one; id = DOOR; } one = box(q - vec3(0.0, 3.55, -0.12), vec3(1.03, 0.12, 0.30), 0.01); if (one < d) { d = one; id = STONE; }
        one = min(capsule(p, vec3(-1.95, 4.62, 21.6), vec3(-1.12, 4.97, 21.6), 0.03), max(length(p.xz - vec2(-1.86, 20.95)) - 0.055, p.y - 6.5)); vec3 h = p - vec3(-1.07, 4.79, 21.6); one = min(one, min(max(length(h * vec3(1.0, 1.7, 1.0)) - 0.27, -h.y) * 0.6, max(length(h * vec3(1.0, 3.6, 1.0)) - 0.245, h.y) * 0.5)); if (one < d) { d = one; id = STEEL; }
        one = box(p - vec3(-1.62, 0.56, 20.4), vec3(0.32, 0.56, 0.30), 0.05); one = min(one, 0.5 * max(length((p - vec3(-1.62, 1.07, 20.4)) * vec3(1.0, 1.9, 1.0)) - 0.41, 1.07 - p.y)); if (one < d) { d = one; id = SKIP; }
        if (p.z > 30.0) { q = p - vec3(-2.0, 0.0, 40.0); one = max(-q.z, q.y - (q.x > 5.4 ? 15.6 : q.x > 3.4 ? 17.7 : q.x < -1.6 ? 19.6 : 18.9) - (abs(q.x - 0.6) < 0.7 ? 1.1 : 0.0)); one = max(one, abs(q.x) - 13.0); if (one < d) { d = one; id = HOUSE; } } else d = min(d, 40.0 - p.z);
    } else d = min(d, 19.4 - p.z);
    return d;
}
float map(vec3 p, out int id) { return mapAlley(p, id); }
float mapWhole(vec3 p) { gCoarse = true; int id; return mapAlley(p, id); }
"""

_STUFF = """
float o_up(vec3 p) { return p.y; }
float grain(vec2 p) { return 0.2; }
float stencil(vec2 q) {      // a number in heavy figures, and lines of small type under it (0..1); q in 0..1
    vec2 a = (q - vec2(0.10, 0.515)) / vec2(0.245, 0.385), b = (q - vec2(0.41, 0.515)) / vec2(0.165, 0.385), c = (q - vec2(0.635, 0.515)) / vec2(0.255, 0.385); float ink = 0.0;      // tall narrow figures: their curves are an oval's, squeezed
    if (all(greaterThan(a, vec2(0.0))) && all(lessThan(a, vec2(1.0)))) { vec2 e = vec2(max(a.x - 0.45, 0.0) / 0.55, max(abs(a.y - 0.5) - 0.32, 0.0) / 0.18), f = vec2(max(a.x - 0.50, 0.0) / 0.16, max(abs(a.y - 0.5) - 0.30, 0.0) / 0.06); ink = step(length(e), 1.0) * (1.0 - step(0.36, a.x) * step(length(f), 1.0)); }
    if (all(greaterThan(b, vec2(0.0))) && all(lessThan(b, vec2(1.0)))) ink = max(step(0.42, b.x), step(0.76, b.y) * step(b.y - 0.55 * b.x, 0.80));
    if (all(greaterThan(c, vec2(0.0))) && all(lessThan(c, vec2(1.0)))) { vec2 g = vec2((c.x - 0.5) / 0.5, max(c.y - 0.80, 0.0) / 0.20), h = vec2((c.x - 0.5) / 0.15, max(c.y - 0.80, 0.0) / 0.06); float round_ = step(length(g), 1.0) * (1.0 - step(length(h), 1.0)), foot = 0.02 + 0.96 * smoothstep(0.12, 0.62, c.y); ink = max(step(c.y, 0.135), max(step(0.56, c.y) * round_ * max(step(0.5, c.x), step(0.70, c.y)), step(c.y, 0.56) * step(abs(c.x - mix(0.18, 0.80, smoothstep(0.08, 0.58, c.y))), 0.19))); }
    if (q.y < 0.46 && q.y > 0.39 && q.x > 0.34 && q.x < 0.80) ink = step(0.36, vnoise(vec2(q.x * 60.0, 3.0))); if (q.y < 0.34 && q.y > 0.04 && q.x > 0.30 && q.x < 0.96) ink = 1.3 * smoothstep(0.36, 0.56, fbm(q * vec2(13.0, 11.0) + 5.0));
    return ink;
}
const vec4 RED[47] = vec4[47](vec4(0.128, 0.548, 0.163, 0.568), vec4(0.163, 0.568, 0.198, 0.543), vec4(0.198, 0.543, 0.215, 0.486), vec4(0.215, 0.486, 0.186, 0.432), vec4(0.186, 0.432, 0.140, 0.474), vec4(0.140, 0.474, 0.128, 0.548), vec4(0.146, 0.455, 0.174, 0.343), vec4(0.174, 0.343, 0.198, 0.377), vec4(0.198, 0.377, 0.204, 0.450), vec4(0.186, 0.268, 0.251, 0.316), vec4(0.348, 0.623, 0.299, 0.499), vec4(0.299, 0.499, 0.269, 0.351), vec4(0.269, 0.351, 0.257, 0.232), vec4(0.257, 0.232, 0.287, 0.115), vec4(0.287, 0.115, 0.330, 0.147), vec4(0.330, 0.147, 0.336, 0.241), vec4(0.336, 0.241, 0.311, 0.357), vec4(0.311, 0.357, 0.287, 0.378), vec4(0.348, 0.623, 0.367, 0.541), vec4(0.367, 0.541, 0.379, 0.388), vec4(0.379, 0.388, 0.367, 0.275), vec4(0.367, 0.275, 0.388, 0.234), vec4(0.379, 0.416, 0.388, 0.273), vec4(0.388, 0.273, 0.379, 0.197), vec4(0.379, 0.197, 0.411, 0.155), vec4(0.411, 0.155, 0.449, 0.174), vec4(0.449, 0.174, 0.462, 0.264), vec4(0.392, 0.396, 0.449, 0.357), vec4(0.449, 0.357, 0.477, 0.447), vec4(0.494, 0.523, 0.527, 0.560), vec4(0.527, 0.560, 0.553, 0.519), vec4(0.553, 0.519, 0.540, 0.442), vec4(0.540, 0.442, 0.520, 0.355), vec4(0.520, 0.355, 0.481, 0.262), vec4(0.481, 0.262, 0.487, 0.164), vec4(0.487, 0.164, 0.527, 0.139), vec4(0.527, 0.139, 0.553, 0.214), vec4(0.553, 0.214, 0.540, 0.334), vec4(0.593, 0.368, 0.580, 0.300), vec4(0.580, 0.300, 0.614, 0.316), vec4(0.614, 0.316, 0.629, 0.365), vec4(0.732, 0.304, 0.725, 0.376), vec4(0.725, 0.376, 0.690, 0.409), vec4(0.690, 0.409, 0.658, 0.362), vec4(0.658, 0.362, 0.648, 0.203), vec4(0.648, 0.203, 0.683, 0.158), vec4(0.683, 0.158, 0.704, 0.237));      // the red scrawl on the skip's front
const vec4 WASH[45] = vec4[45](vec4(7.510, 3.040, 7.490, 2.660), vec4(7.490, 2.660, 7.500, 2.070), vec4(7.500, 2.070, 7.600, 1.970), vec4(7.600, 1.970, 7.690, 2.070), vec4(7.690, 2.070, 7.670, 2.560), vec4(7.670, 2.560, 7.580, 2.740), vec4(7.580, 2.740, 7.510, 2.670), vec4(7.500, 3.100, 7.710, 3.140), vec4(7.710, 3.140, 7.910, 3.100), vec4(7.910, 3.100, 8.050, 2.960), vec4(7.810, 2.540, 7.740, 2.110), vec4(7.740, 2.110, 7.830, 1.980), vec4(7.830, 1.980, 7.940, 2.110), vec4(7.940, 2.110, 7.970, 2.310), vec4(7.970, 2.310, 7.820, 2.370), vec4(8.300, 3.030, 8.400, 3.130), vec4(8.400, 3.130, 8.560, 3.110), vec4(8.560, 3.110, 8.600, 2.810), vec4(8.600, 2.810, 8.440, 2.730), vec4(8.440, 2.730, 8.330, 2.740), vec4(8.330, 2.740, 8.300, 3.030), vec4(8.150, 2.550, 8.080, 2.220), vec4(8.080, 2.220, 8.200, 1.990), vec4(8.200, 1.990, 8.370, 2.010), vec4(8.370, 2.010, 8.400, 2.290), vec4(8.400, 2.290, 8.390, 2.620), vec4(8.390, 2.620, 8.530, 2.550), vec4(8.760, 3.050, 8.870, 3.160), vec4(8.870, 3.160, 8.980, 3.020), vec4(8.980, 3.020, 8.960, 2.720), vec4(8.960, 2.720, 8.920, 2.550), vec4(8.920, 2.550, 8.800, 2.370), vec4(8.800, 2.370, 8.800, 1.950), vec4(9.050, 2.720, 9.060, 2.040), vec4(9.060, 2.040, 9.170, 2.020), vec4(9.170, 2.020, 9.220, 2.390), vec4(9.220, 2.390, 9.250, 2.720), vec4(9.810, 2.360, 9.700, 2.150), vec4(9.700, 2.150, 9.800, 1.990), vec4(10.330, 2.890, 10.240, 2.470), vec4(10.240, 2.470, 10.410, 2.280), vec4(10.410, 2.280, 10.350, 1.830), vec4(10.350, 1.830, 10.470, 1.620), vec4(9.280, 2.000, 9.250, 1.700), vec4(10.030, 2.230, 10.090, 1.670));      // the whitewashed letters on the left wall: along it, up
const vec4 SHREDS[23] = vec4[23](vec4(7.84, 2.57, 1.99, 0.080), vec4(8.19, 2.59, 2.00, 0.125), vec4(8.38, 2.70, 2.06, 0.065), vec4(8.33, 3.10, 2.73, 0.050), vec4(8.56, 3.18, 2.79, 0.055), vec4(8.93, 3.17, 2.76, 0.065), vec4(8.78, 2.42, 1.95, 0.055), vec4(9.12, 2.88, 2.48, 0.095), vec4(9.20, 2.55, 2.07, 0.080), vec4(9.79, 2.38, 2.07, 0.080), vec4(10.34, 2.89, 2.35, 0.075), vec4(10.08, 2.24, 1.67, 0.115), vec4(10.39, 2.43, 1.77, 0.095), vec4(9.34, 2.12, 1.62, 0.090), vec4(8.51, 2.22, 2.01, 0.040), vec4(9.51, 2.78, 2.51, 0.045), vec4(10.99, 2.94, 2.40, 0.065), vec4(10.58, 2.01, 1.52, 0.080), vec4(8.04, 3.28, 3.02, 0.030), vec4(7.76, 3.22, 2.86, 0.035), vec4(7.14, 2.23, 1.87, 0.050), vec4(7.57, 3.20, 2.41, 0.090), vec4(7.58, 2.58, 1.97, 0.095));      // what else is left of it: slivers of paint, each where it lies along the wall, its top, its foot, half its width
float stroke_(vec2 u, vec4 s) { vec2 a = u - s.xy, c = s.zw - s.xy; return length(a - c * clamp(dot(a, c) / dot(c, c), 0.0, 1.0)); }
float beads_(vec2 u, float share, float size) { vec2 c = floor(u); vec3 h = h3(ivec3(ivec2(c), 91)); return step(h.z, share) * smoothstep(size, 0.45 * size, length(u - c - 0.5 - 0.55 * (h.xy - 0.5))) * (0.25 + 0.75 * fract(h.z * 977.0)); }      // single drops: one here and there in a net of cells
float drops_(float along, float up) { return 5.0 * pow(vnoise(vec2(along, up)), 5.0) * smoothstep(0.30, 0.62, vnoise(vec2(0.13 * along, 7.0))) + 0.05; }      // water standing in beads along an edge
Stuff stuffAt(vec3 p, inout int id, float t) {
    Stuff s; s.soak = 1.0; s.glow = vec3(0.0); s.f0 = 0.04; s.film = 0.0; s.colour = vec3(0.03); s.rough = 0.6;
    s.normal = gCoarse && id == ROAD ? vec3(0, 1, 0) : normalAt(p, gCoarse ? 0.004 : max(0.0011, 0.00055 * t), id);
    if (id == ROAD) {      // black water over broken tar: here and there the tar comes near the top
        float high = fbm(p.xz * 0.8 + 3.0) + 0.25 * fbm(p.xz * 5.0); s.normal = vec3(0, 1, 0); s.colour = vec3(0.010, 0.0105, 0.011) * (0.5 + 1.2 * fbm(p.xz * 14.0)); s.rough = 0.5; s.film = 1.0 - 0.45 * smoothstep(0.62, 0.80, high);
    } else if (id == BRICK) {
        bool near_ = p.x > 3.0 && p.z < 7.2, end = p.z > END - 0.1 || abs(p.z - STEP) < 0.06 && p.x < LEFT_FAR || abs(p.z - 7.7) < 0.03 && p.x > 2.7; vec2 q = near_ ? vec2(turned(p.xz), p.y) : end ? p.xy : p.zy, brick = near_ || end && p.z < 9.0 ? LARGE : end ? SMALL : brickAt(p); ivec2 which; vec2 b = bond(q, brick, which); vec3 own = h3(ivec3(which, 63)); float mortar = p.x < LEFT + 0.2 ? p.z > 6.6 ? smoothstep(0.0190, 0.0040, min((p.z > 14.0 ? 9.0 : 0.55) * b.x, b.y / max(p.z / 11.0, 1.0))) : smoothstep(0.0075, 0.0030, min(b.x, b.y)) * (0.35 + 0.65 * smoothstep(0.35, 0.60, vnoise(q * vec2(9.0, 7.0)))) : smoothstep(0.15, 0.07, min(1.4 * b.x, b.y) / brick.y), soot = fbm(q * vec2(0.9, 0.5) + 4.0), run_ = fbm(vec2(q.x * 7.0, q.y * 0.45) + 11.0);
        float stain = smoothstep(0.35, 0.65, fbm(vec2(q.x * 3.1 + 5.0, q.y * 0.55))), drip = smoothstep(0.46, 0.64, vnoise(vec2(q.x * 26.0, q.y * 1.1 + 3.0)) * 0.6 + 0.4 * run_);
        s.colour = mix(vec3(0.052, 0.056, 0.058), vec3(0.082, 0.070, 0.062), own.x * own.x) * (0.22 + 1.45 * own.y * own.y) * (0.45 + 1.1 * vnoise(q * 31.0)); s.colour = mix(s.colour, vec3(0.006, 0.007, 0.008), 0.92 * mortar) * mix(1.25, 0.45, stain) * mix(1.0, 0.62, drip) * mix(1.15, 0.6, smoothstep(0.35, 0.62, soot)); if (near_) s.colour *= vec3(1.6, 2.0, 2.3); if (p.x < 0.0) s.colour *= p.z > 7.0 && !end ? mix(1.9, 1.3, smoothstep(8.5, 11.0, p.z)) : 2.6;  if (gCoarse) s.colour = vec3(0.045); if (p.x < LEFT - 0.05 && p.z < STEP || p.x > 3.3 && p.z > 7.3 && p.z < 10.5) s.colour = vec3(0.003);
        s.rough = mix(0.50, 0.24, drip); s.f0 = p.x < 0.0 && (p.z > 9.0 || p.x < LEFT - 0.05) ? 0.006 : 0.045; s.soak = 0.5; if (p.x < 0.0 && p.z > 9.0) s.rough = 0.7; if (p.x > 2.6 && p.z < 26.0) { float up_n = smoothstep(0.05, 0.35, s.normal.y); s.colour *= 1.0 - 0.8 * up_n; s.f0 = mix(0.012, 0.0, up_n); s.rough = 0.7; s.normal = normalize(vec3(s.normal.x, min(s.normal.y, 0.12), s.normal.z)); } if (p.x > 2.6 && p.x < 3.4 && p.z > 7.3 && p.z < 8.5) { s.colour *= 0.35; s.glow += vec3(0.62, 0.78, 0.88) * (1.0 - mortar) * 0.0085 * (0.15 + own.y) * (0.4 + 1.1 * vnoise(q * vec2(60.0, 9.0))); }
        if (!gCoarse && p.x > 2.6 && p.z > 10.5 && p.z < 27.0) { float s_ = 170.0 / p.z, lit_ = smoothstep(0.38, 0.66, 0.65 * vnoise(vec2(1.6 * s_, 0.25 * q.y + 2.0)) + 0.35 * vnoise(vec2(6.0 * s_, 0.8 * q.y))), up_ = b.y / max(p.z / 13.0, 1.0), pier_ = smoothstep(17.3, 17.6, p.z) * smoothstep(23.0, 22.6, p.z) * step(p.y, 3.8); vec2 k_ = q * vec2(1100.0 / (p.z * p.z), 230.0 / p.z); s.glow += vec3(0.68, 0.86, 1.0) * (smoothstep(0.006, 0.016, up_) * 0.0125 * (0.15 + 0.85 * max(lit_, 0.8 * pier_)) * (0.3 + 1.2 * own.y * own.y) * (0.35 + 1.4 * vnoise(k_)) + 0.07 * lit_ * beads_(k_, 0.05, 0.34) + 0.030 * smoothstep(0.72, 0.90, vnoise(vec2(13.0 * s_, 0.6 * q.y))) * lit_); }
        if (!gCoarse && !end && (near_ || p.x < 0.0 && p.x > LEFT - 0.03)) {      // wet arrises: on the right every course a dim even line; on the left light runs down the faces in columns, with points along the edge over the window
            float up_ = (1.0 - fract(q.y / brick.y)) * brick.y, tops = p.x < 0.0 && p.z > 6.6 ? smoothstep(0.030, 0.012, up_) * smoothstep(0.000, 0.010, up_) : smoothstep(0.017, 0.012, up_) * smoothstep(0.004, 0.008, up_), ends = smoothstep(0.006, 0.010, b.x) * smoothstep(0.019, 0.013, b.x);
            if (near_) s.glow += vec3(0.62, 0.81, 0.92) * ((1.0 - mortar) * 0.0086 * (0.20 + 1.4 * own.y) * (0.4 + 1.2 * vnoise(q * vec2(33.0, 9.0))) + tops * (0.0050 + 0.0160 * own.z * own.z) * (0.2 + 1.6 * vnoise(q * vec2(14.0, 40.0))) + ends * (0.0040 + 0.0150 * own.x * own.x) * (0.3 + 1.4 * vnoise(q * vec2(40.0, 19.0))) + 0.10 * (tops + ends) * pow(vnoise(q * 120.0), 8.0)) * (0.60 + 0.9 * smoothstep(0.35, 0.65, vnoise(q * vec2(1.3, 0.9) + 3.0))) * mix(0.45, 1.0, smoothstep(0.7, 2.6, p.y)) * smoothstep(0.015, 0.05, q.x);
            else {      // each brick its own dark tone, blotched; thin black joints; light only as short dashes along top edges and down one end, thick in some bands, gone in others (the bands: measured)
                bool mid_ = p.z > 6.6; vec2 k_ = mid_ ? vec2(12.0, 21.0) : vec2(27.0, 25.0), at_ = q * k_ + 9.0 * own.xy; float lean_ = q.x + 0.14 * (vnoise(vec2(q.x * 4.0, q.y * 1.1)) - 0.5), patch_ = vnoise(at_), fine_ = vnoise(at_ * 2.3 + 5.0), loose_ = vnoise(vec2(170.0 / max(q.x, 4.0) + 3.0, q.y * 0.30 + 5.0)); if (p.z > 14.0) { k_ = vec2(90.0 / p.z, 190.0 / p.z); at_ = q * k_ + 3.0 * own.y; patch_ = vnoise(at_); fine_ = vnoise(at_ * 2.3 + 5.0); }
                float band_ = !mid_ ? 0.12 + 0.88 * smoothstep(0.40, 0.66, 0.6 * vnoise(q * vec2(2.6, 1.7) + 2.0) + 0.4 * vnoise(q * vec2(9.0, 6.0))) : p.z < 9.15 ? 1.0 - 0.90 * smoothstep(7.50, 7.70, lean_) * smoothstep(8.28, 8.16, lean_) : (0.08 + 0.55 * smoothstep(0.42, 0.62, loose_)) * mix(1.0, 1.5, smoothstep(4.6, 3.6, q.y)) + 0.45 * smoothstep(10.8, 11.0, lean_) * smoothstep(11.75, 11.6, lean_), dim_ = p.y > 4.30 ? 1.0 : mid_ ? smoothstep(6.700, 6.725, p.z) : smoothstep(4.750, 4.735, p.z); if (p.z > 7.65) band_ *= mix(1.0, 0.45, smoothstep(3.75, 3.25, q.y));
                ivec2 other; float right_ = step(bond(q + vec2(0.004, 0.0), brick, other).x, b.x), over_w = smoothstep(0.34, 0.02, p.y - 4.32) * step(4.30, p.y) * smoothstep(1.75, 1.1, abs(p.z - 5.6)), beside_ = smoothstep(0.40, 0.02, p.z - 6.71) * step(6.715, p.z) * smoothstep(1.7, 2.1, p.y);
                float tone_ = min((0.35 + 1.2 * own.y * own.y) * (0.40 + 1.6 * patch_ * patch_) * (0.40 + 1.2 * fine_), 1.5), dash_ = smoothstep(0.56, 0.68, vnoise(vec2(q.x * (mid_ ? 4.5 : 11.0) + 7.0 * own.z, 3.0 * float(which.y)))), end_ = right_ * smoothstep(mid_ ? 0.010 : 0.004, mid_ ? 0.030 : 0.010, b.x) * smoothstep(mid_ ? 0.062 : 0.022, mid_ ? 0.034 : 0.012, b.x) * step(0.018, up_) * smoothstep(0.42, 0.60, vnoise(vec2(float(which.x) * 3.7, q.y * (mid_ ? 8.0 : 18.0) + 5.0 * own.x)));
                vec3 wall_ = vec3(0.70, 0.86, 1.0) * band_ * ((1.0 - mortar) * tone_ * (mid_ ? 0.0270 : 0.0210) + (tops * dash_ * (0.02 + 0.15 * own.z * own.z) + end_ * (0.008 + 0.11 * own.x * own.x * own.x)) * (0.15 + 1.7 * fine_ * fine_)) + vec3(0.72, 0.86, 1.0) * (tops * dash_ + 0.6 * end_ + 0.10 * smoothstep(0.60, 0.72, patch_)) * (0.34 * over_w + 0.11 * beside_) * (0.15 + 2.4 * fine_ * fine_);
                wall_ += vec3(0.76, 0.88, 1.0) * (0.12 + band_ + 0.8 * over_w) * 0.13 * beads_(q * (p.z > 14.0 ? vec2(1300.0 / (p.z * p.z), 230.0 / p.z) : mid_ ? vec2(15.0, 27.0) : vec2(52.0, 50.0)), 0.035 + 0.10 * tops * dash_ + 0.10 * over_w, 0.34);
                s.glow += wall_ * dim_ * mix(1.0, 0.80, smoothstep(13.0, 24.0, p.z)); s.colour *= mix(1.0, 0.35 + 0.65 * band_, 0.85); s.f0 = min(s.f0, 0.008); s.rough = 0.6;
                if (p.z > 4.3 && p.z < 6.1) { float over_ = p.y - lidAt(skipSpace(vec3(LEFT, 0.0, p.z)).z) - 0.10; s.glow += vec3(0.70, 0.84, 1.0) * 0.24 * smoothstep(0.014, 0.003, abs(over_)) * drops_(p.z * 64.0, 3.0) * smoothstep(0.35, 0.55, vnoise(vec2(p.z * 7.0, 2.0))); } } }
        if (p.z > END - 0.1) { vec2 f = p.xy - vec2(-0.20, 5.18), w = abs(f) - vec2(0.19, 0.42); s.glow += vec3(1.0, 0.80, 0.55) * smoothstep(0.02, -0.02, max(w.x, w.y)) * (1.0 - 0.9 * smoothstep(0.045, 0.025, min(abs(f.x), abs(f.y - 0.05)))) * (0.07 + 0.9 * exp(-dot(f - vec2(-0.10, 0.16), f - vec2(-0.10, 0.16)) / 0.006)); }
        if (near_ && q.x > 0.0 && q.x < 0.9 && p.y > 1.05 && p.y < 2.8) {      // the bill: a dark sheet in a worn white border
            vec2 u = vec2(q.x - 0.040 - 0.06 * (2.70 - p.y) / 1.55, p.y - 1.125) / vec2(0.755, 1.575); float m_ = min(min(u.x, 1.0 - u.x) * 0.755, min(u.y, 1.0 - u.y) * 1.575), torn = step(0.0, m_ - 0.010 * smoothstep(0.55, 0.75, vnoise(q * 13.0)) * vnoise(q * 60.0));
            float worn = 0.16 + 1.40 * h3(ivec3(ivec2(floor(mat2(0.86, 0.5, -0.5, 0.86) * q * vec2(41.0, 27.0) + 2.6 * vec2(vnoise(q * 23.0), vnoise(q * 23.0 + 9.0)))), 77)).x * smoothstep(0.20, 0.42, vnoise(q * 55.0)), rim = step(m_, 0.046), ink = max(stencil(u), rim * (0.35 + 0.65 * smoothstep(0.25, 0.45, vnoise(q * 27.0 + 40.0)))), crease = max(smoothstep(0.004, 0.001, abs(u.x - 0.52)) * step(u.y, 0.33), smoothstep(0.003, 0.001, abs(u.y - 0.18)));
            vec3 sheet = mix(vec3(0.020, 0.023, 0.025), vec3(0.80, 0.86, 0.90), ink * worn) * (0.25 + 1.5 * fbm(q * 4.0)) * (1.0 - 0.7 * crease); s.colour = mix(s.colour, sheet, torn); s.glow *= 1.0 - torn; s.rough = mix(s.rough, 0.42, torn); s.glow += sheet * torn * vec3(0.040, 0.047, 0.050); s.normal = normalize(mix(s.normal, vec3(-0.843, 0.0, -0.537) + 0.10 * (vec3(0.0, fbm(q * 7.0), fbm(q * 7.0 + 9.0)) - vec3(0.0, 0.47, 0.47)), 0.9 * torn)); }
        if (p.x < 0.0 && !end && p.z > 7.0 && p.z < 11.4 && p.y > 0.8 && p.y < 3.8) {      // letters in whitewash, run and flaked until nobody can read them
            vec2 g = q + vec2(0.030, 0.012) * (vec2(vnoise(q * vec2(9.0, 7.0)), vnoise(q * 11.0 + 9.0)) - 0.5); float in_ = 0.0, wide_ = 0.040 * mix(0.35, 1.25, vnoise(vec2(g.x * 7.0, g.y * 3.7) + 2.0));
            for (int i = 0; i < WASH.length(); ++i) in_ = max(in_, 1.0 - stroke_(g, WASH[i]) / wide_);
            for (int i = 0; i < SHREDS.length(); ++i) { vec4 e = SHREDS[i]; float a = (g.y - e.z) / (e.y - e.z); if (a > 0.0 && a < 1.0) { float w = 0.62 * e.w * pow(4.0 * a * (1.0 - a), 0.55) * mix(0.65, 1.2, vnoise(vec2(float(i) * 3.1, g.y * 9.0))), x = abs(g.x - e.x - 0.03 * sin(5.0 * a + float(i))); in_ = max(in_, 1.0 - x / max(w, 1e-3)); } }
            float rough_ = vnoise(q * vec2(16.0, 21.0) + 5.0), fine_ = vnoise(q * vec2(29.0, 52.0)), lost = smoothstep(0.30, 0.46, 0.65 * vnoise(q * vec2(7.0, 9.0) + 3.0) + 0.10 * own.x + 0.25 * fine_), wash = smoothstep(0.0, 0.16, in_) * lost * (1.0 - 0.38 * mortar) * smoothstep(11.6, 10.6, p.z);
            float body_ = (0.22 + 1.25 * rough_ * rough_) * (0.5 + 1.0 * fine_) * (0.80 + 0.35 * own.y) + 0.60 * smoothstep(0.40, 0.10, in_) * smoothstep(0.40, 0.62, vnoise(q * vec2(11.0, 15.0) + 21.0)); vec3 paint = mix(vec3(0.80, 0.93, 1.0), vec3(1.0, 0.72, 0.46), 0.8 * smoothstep(0.60, 0.74, vnoise(q * vec2(5.0, 6.0) + 41.0)) * smoothstep(8.8, 9.6, p.z));
            s.colour = mix(s.colour, vec3(0.62, 0.70, 0.74) * (0.3 + rough_), 0.8 * wash); s.glow = mix(s.glow, paint * 0.100 * body_, 0.92 * wash); s.rough = mix(s.rough, 0.55, wash); }
        s.normal = normalize(s.normal + 0.015 * (vec3(vnoise3(p * 85.0), vnoise3(p * 85.0 + 31.0), vnoise3(p * 85.0 + 67.0)) - 0.5));
    } else if (id == GLASS) {      // a lit room behind wet panes: warm below, drawn blinds, rain running over
        vec2 q = vec2(0.0, 0.9) + (p.zy - vec2(0.0, 0.9)) / 1.041; float streak = 0.55 * vnoise(vec2(q.x * 52.0 + 2.0 * vnoise(q * 5.0), q.y * 1.7)) + 0.45 * vnoise(vec2(q.x * 83.0, q.y * 6.0)), mottle = fbm(q * vec2(9.0, 5.0)), bead = 6.0 * pow(vnoise(q * 95.0), 7.0) * step(0.45, vnoise(q * 31.0 + 5.0));
        vec2 a = (q - vec2(4.93, 3.14)) / vec2(0.19, 0.34), c = (q - vec2(6.10, 3.06)) / vec2(0.13, 0.24); float room = 0.27 * exp(-0.9 * dot(a, a)) + 0.11 * exp(-0.60 * length(a)) + 0.15 * exp(-0.9 * dot(c, c)) + 0.05 * exp(-0.55 * length(c)) + 0.010 + 0.010 * smoothstep(1.7, 2.6, q.y); room *= smoothstep(4.06, 3.98, p.y) * (0.14 + 0.86 * smoothstep(2.25, 2.95, q.y));
        s.colour = vec3(0.01); s.rough = 0.16; s.soak = 0.0; s.glow = mix(vec3(1.0, 0.63, 0.34), vec3(1.0, 0.82, 0.55), smoothstep(0.1, 1.2, room)) * room * (0.70 + 0.5 * smoothstep(0.30, 0.72, streak)) * (0.45 + 1.0 * smoothstep(0.30, 0.70, mottle)) * (0.40 + 1.2 * smoothstep(0.30, 0.75, 0.60 * vnoise(vec2(q.x * 46.0 + 1.5 * vnoise(q * 9.0), q.y * 7.0)) + 0.40 * vnoise(q * vec2(88.0, 47.0)))) + vec3(1.0, 0.78, 0.50) * bead * (0.008 + 0.6 * room) * step(p.y, 4.0) + vec3(1.0, 0.80, 0.62) * smoothstep(3.6, 2.7, p.y) * (0.0065 + 0.010 * smoothstep(0.45, 0.75, streak)) * (0.4 + 1.2 * mottle) * (p.y < 2.03 ? 0.55 : 1.0);
    } else if (id == SKIP) {
        bool lid; skip(p, lid); vec3 q = skipSpace(p); float wear = fbm3(p * vec3(5.0, 3.0, 5.0)), grime = vnoise(vec2((q.x - q.z) * 21.0, q.y * 1.3)); bool front = q.z < 0.03;
        s.colour = mix(vec3(0.045, 0.052, 0.055), vec3(0.070, 0.050, 0.036), smoothstep(0.54, 0.68, wear)) * (0.42 + 0.62 * pow(smoothstep(0.30, 0.72, (0.55 * vnoise(vec2((q.x - q.z) * 39.0 + 0.8 * vnoise(vec2(q.y * 4.0, (q.x - q.z) * 6.0)), q.y * 2.1)) + 0.45 * vnoise(vec2((q.x - q.z) * 97.0, q.y * 7.0)))), 2.0)) * (0.7 + 0.6 * vnoise3(p * 38.0)) * (front ? 1.15 : 0.95); s.rough = mix(0.22, 0.40, smoothstep(0.45, 0.60, wear)); s.f0 = 0.055; s.soak = 0.4; { float w_ = q.x - q.z, thread_ = smoothstep(0.80, 0.93, vnoise(vec2(w_ * 74.0 + 0.6 * vnoise(vec2(q.y * 5.0, w_ * 9.0)), q.y * 0.9))) * smoothstep(0.35, 0.65, vnoise(vec2(w_ * 31.0, q.y * 3.7 + 2.0))); s.glow += vec3(0.62, 0.80, 0.92) * 0.012 * thread_ * (0.3 + 1.2 * vnoise(vec2(w_ * 80.0, q.y * 26.0))); }
        if (lid) { s.colour = vec3(0.012, 0.014, 0.016); s.f0 = 0.045; s.rough = 0.22; float rib = abs(fract(q.x / 0.19) - 0.5) * 2.0, n_ = floor(q.x / 0.19), wet = smoothstep(0.35, 0.75, 0.6 * vnoise(vec2(q.z * 4.0, 3.7 * n_)) + 0.4 * vnoise(vec2(q.z * 2.0, q.x * 2.0))), side_ = 0.03 * (vnoise(vec2(q.z * 9.0, 5.0 * n_)) - 0.5), thread = smoothstep(0.075, 0.015, abs(rib - 0.05 + side_)) , run = 0.42 + 0.58 * smoothstep(0.42, 0.72, 0.6 * vnoise(vec2(q.z * 13.0 + 3.0 * vnoise(q.xz * 5.0), 7.3 * n_)) + 0.4 * vnoise(vec2(q.z * 41.0, 3.1 * n_))), spark = 9.0 * pow(vnoise(q.xz * vec2(150.0, 110.0)), 9.0) * smoothstep(0.4, 0.7, vnoise(q.xz * 9.0)); s.glow = step(0.5, s.normal.y) * mix(vec3(0.70, 0.84, 1.0), vec3(0.42, 0.62, 1.0), wet) * (thread * (0.008 + 4.6 * pow(vnoise(vec2(q.z * 74.0, 7.3 * n_)), 4.0) + 0.035 * run * run) + 0.02 * spark + 0.001) * (0.12 + 1.5 * wet) * exp(-dot(q.xz - vec2(0.55, 0.45), q.xz - vec2(0.55, 0.45)) * 0.5); }
        if (!lid && p.z < 9.0) { vec2 u = front ? q.xy : vec2(q.z, q.y); u += (front ? 0.008 : 0.018) * (vec2(vnoise(u * 9.0), vnoise(u * 9.0 + 9.0)) - 0.5); float line_ = 1.0;
            if (front) for (int i = 0; i < RED.length(); ++i) line_ = min(line_, stroke_(u, RED[i]));
            else for (int i = 0; i < TAG.length() - 1; ++i) { vec2 a = TAG[i], c = TAG[i + 1] - a; line_ = min(line_, length(u - a - c * clamp(dot(u - a, c) / dot(c, c), 0.0, 1.0))); }
            float paint = (front ? smoothstep(0.021, 0.011, line_) : smoothstep(0.022, 0.015, line_)) * (0.35 + 0.65 * smoothstep(0.36, 0.56, vnoise(u * 34.0) * 0.6 + 0.4 * grime)); s.colour = mix(s.colour, front ? vec3(0.150, 0.034, 0.034) : vec3(0.16, 0.18, 0.19), 0.85 * paint); if (!front) s.glow += vec3(0.0105, 0.0132, 0.0142) * paint;
            if (front) { float ragged = 0.60 * vnoise(u * vec2(58.0, 4.2)) + 0.40 * vnoise(u * vec2(100.0, 27.0)), upper = step(0.365, u.y); s.colour = mix(s.colour, vec3(0.60, 0.66, 0.70) * mix(0.42, 1.0, upper), 0.9 * smoothstep(0.103, 0.089, abs(u.x - 1.068) + 0.020 * (vnoise(u.yy * vec2(31.0, 9.0)) - 0.5)) * smoothstep(0.014, 0.022, abs(u.y - 0.335) + 0.02 * vnoise(u * 40.0)) * smoothstep(0.455, 0.525, ragged));  } if (front) { { float under_ = smoothstep(0.075, 0.095, q.y); s.colour *= under_; s.glow *= under_; s.f0 *= under_; } float lip_ = min(abs(q.y - 0.866), abs(q.y - lidAt(q.z) + 0.030)); s.glow += vec3(0.72, 0.84, 0.96) * 0.32 * smoothstep(0.0075, 0.0025, lip_) * min(drops_(q.x * 88.0, q.y * 9.0), 1.6) * step(0.02, q.x); } }
        s.normal = normalize(s.normal + (lid ? 0.04 : 0.08) * (vec3(vnoise3(p * 60.0), vnoise3(p * 60.0 + 31.0), vnoise3(p * 60.0 + 67.0)) - 0.5));
    } else if (id == BAG) { s.colour = vec3(0.016, 0.018, 0.020); s.rough = 0.34; s.f0 = 0.022; s.soak = 0.0; vec3 g_ = vec3(0.0); if (p.z < 6.0 ? p.x > -3.78 : p.z < 11.0 && length(p.xz - FAR_BAG.xz) < 0.72) { bool one_ = p.z < 6.0; vec2 k = (vec2(0.0, 0.9) + (p.xy - vec2(0.0, 0.9)) * (one_ ? NEAR_BAG.z : FAR_BAG.z) / p.z - (one_ ? NEAR_BAG.xy : FAR_BAG.xy)) / (one_ ? NEAR_BAG.w : FAR_BAG.w) - NECK.xy; float lit_ = 0.0, w_ = one_ ? 0.0060 : 0.0085, bead = 0.10 + 8.0 * pow(vnoise3(p * (one_ ? 105.0 : 42.0)), 5.0) * smoothstep(0.28, 0.60, vnoise3(p * (one_ ? 23.0 : 9.0)));
            for (int i = one_ ? 0 : 22; i < (one_ ? 22 : 29); ++i) { float near_ = stroke_(k + 0.014 * (vec2(vnoise(k * 19.0 + float(i)), vnoise(k * 19.0 + 9.0 + float(i))) - 0.5), FOLD[i]); lit_ += FOLD_HOW[i] * smoothstep(w_, 0.2 * w_, near_) * bead; }
            if (one_) { lit_ += 0.9 * smoothstep(0.020, 0.006, stroke_(k, vec4(0.21, -0.185, 0.29, -0.268))) * smoothstep(0.46, 0.66, vnoise3(p * vec3(50.0, 80.0, 50.0))) + 0.30 * smoothstep(0.013, 0.005, abs(loop_(k))) * step(0.015, k.y) * (0.05 + bead); }
        s.glow = vec3(0.60, 0.78, 1.0) * 0.44 * lit_;
            { vec3 c_ = p * (one_ ? 9.0 : 5.0) + 1.3 * vnoise3(p * 5.0); float fa = vnoise3(c_), fb = vnoise3(c_ * 1.7 + 9.0), crease_ = max(smoothstep(0.045, 0.0, abs(fa - 0.5)), 0.7 * smoothstep(0.05, 0.0, abs(fb - 0.5))); s.glow += vec3(0.60, 0.78, 0.95) * (one_ ? 1.0 : 0.6) * (0.020 * crease_ * smoothstep(0.35, 0.65, vnoise3(p * 4.1 + 3.0)) * (0.2 + 1.6 * vnoise3(p * 55.0)) + 0.0062 * smoothstep(0.5, 0.75, fb) * smoothstep(0.4, 0.7, fa)); }
            float turn_ = abs(dot(s.normal, normalize(p - vec3(0.0, 0.9, 0.0)))), side_ = smoothstep(0.55, 0.10, turn_) * smoothstep(0.10, 0.40, k.x), veil_ = smoothstep(0.035, 0.0, abs(fract(atan(k.x, -k.y) * 2.6 + 0.35 * vnoise(k * 7.0) + 0.2) - 0.5)) * smoothstep(0.75, 0.15, length(k)) * step(k.y, 0.0);      // the side to the lamp glitters down to the water; faint creases run down from the knot
            s.glow += vec3(0.70, 0.82, 1.0) * ((one_ ? 1.1 * smoothstep(0.34, 0.12, turn_) : 0.05) * side_ * pow(vnoise3(p * vec3(88.0, 74.0, 88.0)), 7.0) * 16.0 * smoothstep(0.40, 0.62, vnoise3(p * 15.0)) + 0.012 * veil_ * (0.3 + vnoise3(p * 40.0))); } for (int i = 0; i < 2; ++i) { float f = i == 0 ? 6.0 : 17.0; vec3 q = p * f + 1.6 * vnoise3(p * f * 0.5); float o = vnoise3(q); g_ += (p.z < 6.0 ? 1.8 : 1.0) * (vec3(vnoise3(q + vec3(0.12, 0.0, 0.0)), vnoise3(q + vec3(0.0, 0.12, 0.0)), vnoise3(q + vec3(0.0, 0.0, 0.12))) - o) / 0.12 * (i == 0 ? 0.16 : 0.10); } s.normal = normalize(s.normal - g_ * (p.z < 6.0 ? 1.0 : 0.35));
    } else if (id == IRON && (p.x < LEFT + 0.30 && p.z > 15.5 || p.x > 3.6 && p.z > 11.0)) { s.colour = vec3(0.012, 0.013, 0.014); { float under_ = p.x > 0.0 ? p.y > 5.0 ? 5.315 : 3.805 : p.y > 5.0 ? 5.405 : p.y < 2.0 ? 1.11 : p.x > LEFT + 0.21 ? 3.96 : 4.16, line_ = smoothstep(0.028, 0.040, p.y - under_), z_ = 2300.0 / max(p.z, 8.0); s.glow = vec3(0.70, 0.86, 0.98) * (0.0055 * vnoise(vec2(z_, p.y * 20.0)) + line_ * (0.018 + 0.13 * drops_(z_, p.y < 5.0 ? 4.0 : 9.0)) * (0.10 + 1.0 * smoothstep(0.36, 0.60, vnoise(vec2(0.09 * z_, 3.0)))) * (p.y > 5.0 && p.x > 0.0 ? 0.35 : 1.0)); }
    } else if (id == IRON) { float wear = fbm3(p * 9.0); s.colour = mix(vec3(0.010, 0.011, 0.012), vec3(0.036, 0.022, 0.015), smoothstep(0.50, 0.65, wear)); s.colour *= 0.6; s.rough = 0.45 + 0.25 * vnoise3(p * 31.0); s.f0 = mix(0.004, 0.018, smoothstep(0.2, 0.6, abs(s.normal.y))); s.soak = 0.3; if (p.x < LEFT && p.z < 7.0) s.glow += vec3(0.74, 0.86, 1.0) * (0.14 * beads_(p.zy * vec2(26.0, 34.0) + 0.5, 0.10, 0.30) + 0.0030 * smoothstep(0.55, 0.75, vnoise(p.zy * vec2(40.0, 2.0))));      // rain on the window's bars
    } else if (id == STEEL) { vec3 a = p - vec3(2.78, 0.0, 7.42); vec2 rim = normalize(a.xz + 1e-5); float wear = fbm3(vec3(rim * 2.4, p.y * 1.7)), run_ = fbm3(vec3(rim * 9.0, p.y * 0.5 + 3.0)); s.colour = mix(vec3(0.007, 0.008, 0.009), vec3(0.024, 0.013, 0.008), smoothstep(0.54, 0.68, wear)) * (0.5 + 1.0 * vnoise3(p * 46.0)); s.rough = mix(0.10, 0.26, smoothstep(0.40, 0.62, 0.5 * run_ + 0.5 * vnoise3(p * vec3(40.0, 18.0, 40.0)))); s.f0 = 0.07; s.soak = 0.4; s.normal = normalize(s.normal + 0.12 * (vec3(vnoise3(p * vec3(70.0, 24.0, 70.0)), 0.5, vnoise3(p * vec3(70.0, 24.0, 70.0) + 31.0)) - 0.5));
        if (length(a.xz) < 0.26) {      // seen from the eye: a thread of light down its very edge, a pitted strip beside it, warm below the arm, and each collar's two lips
            float e = dot(rim, vec2(-0.936, 0.352)), bd = 9.0; for (int i = 0; i < 7; ++i) bd = min(bd, abs(p.y - BAND[i])); float thread = smoothstep(0.935, 0.972, e), strip = smoothstep(0.66, 0.88, e), pits = smoothstep(0.43, 0.60, 0.42 * vnoise3(p * vec3(150.0, 90.0, 150.0)) + 0.36 * vnoise3(p * vec3(64.0, 38.0, 64.0)) + 0.22 * vnoise3(p * vec3(20.0, 11.0, 20.0))), lips = smoothstep(0.009, 0.003, abs(bd - 0.027)), warm = pow(smoothstep(-0.3, 3.9, p.y), 2.2) * step(p.y, 4.24);
            s.normal = normalize(mix(s.normal, vec3(rim.x, 0.0, rim.y), 0.75)); s.rough = 0.8; s.f0 = 0.0; s.glow = vec3(1.0, 0.95, 0.87) * (0.95 * thread * (0.12 + 0.88 * pits) + 0.34 * strip * pits * pits) * warm + vec3(0.72, 0.86, 1.0) * ((p.y > 4.24 ? 0.55 : 0.12) * thread * (0.25 + 0.75 * pits) + (p.y > 4.24 ? 0.16 : 0.03) * strip * pits * pits + lips * (0.40 * pow(smoothstep(0.10, 0.98, e), 2.0) + 0.012) * (0.25 + 1.1 * vnoise3(p * 45.0))); }
        if (p.x < 0.0 && p.z < 20.0) { s.colour *= 0.3; s.rough = 0.6; s.f0 = 0.02; } if (p.x < -3.0) { s.colour *= 0.1; s.rough = 0.8; s.f0 = 0.0; } vec3 h = p - LAMP[0].at, e = p - LAMP[1].at; h.y -= 0.13 * h.z + 0.10 * h.x; if (length(h.xz) < 0.25 && h.y < 0.028) s.glow = length(h.xz) > 0.228 ? vec3(0.05, 0.048, 0.045) : vec3(1.0, 0.95, 0.88) * (2.6 + 13.0 * exp(-dot(h.xz, h.xz) / 0.016)); if (length(e.xz) < 0.25 && e.y < 0.028) s.glow = WHITE * 6.5; if (abs(p.x) > 3.7 && p.z > 11.0) { float lit_ = smoothstep(0.35, 0.65, vnoise(vec2(p.y * 1.3, p.z))); s.glow = vec3(0.68, 0.85, 1.0) * smoothstep(0.1, 0.8, p.x < 0.0 ? s.normal.x : -s.normal.x) * (0.007 + 0.022 * lit_ + 0.25 * beads_(vec2(2.0 * p.z, p.y * 230.0 / p.z), 0.07, 0.3)) * (p.x < 0.0 && p.z < 15.3 ? 0.5 : 1.0); }
    } else if (id == DOOR) {
        s.colour = vec3(0.030, 0.032, 0.033) * (0.5 + 0.9 * fbm(p.zy * vec2(3.0, 9.0))) * (p.z > END ? 1.0 : 0.14); s.rough = 0.62; s.f0 = 0.02;
        if (p.z > END) { vec2 q = p.xy; float in_ = smoothstep(0.26, 0.22, q.x) * step(1.29, q.y), lamp_ = length((q - vec2(-0.13, 3.05)) * vec2(1.0, 1.3)); s.colour = vec3(0.09, 0.11, 0.12) * (0.7 + 0.6 * fbm(q * 4.0)); s.glow = vec3(0.105, 0.155, 0.185) * in_ * step(-0.56, q.x) * (0.45 + 1.4 * exp(-1.1 * lamp_)) * (0.8 + 0.4 * fbm(q * vec2(9.0, 3.0))) + vec3(0.010, 0.0145, 0.017) * (1.0 - in_) * (q.x < 0.22 ? 1.5 : 1.0) + COOL * 3.0 * smoothstep(1.0, 0.7, length((q - vec2(-0.13, 3.22)) / vec2(0.10, 0.05))); vec2 w = abs(q - vec2(1.30, 2.82)) - vec2(0.105, 0.19); s.glow += vec3(1.0, 0.76, 0.46) * smoothstep(0.012, -0.004, max(w.x, w.y)) * (0.7 + 0.7 * vnoise(q * 14.0)); }
    } else if (id == STONE && p.x < 0.0 && p.z < 9.0) { s.colour = vec3(0.012, 0.013, 0.014); s.rough = 0.5; s.glow = vec3(0.70, 0.84, 1.0) * 0.36 * smoothstep(2.046, 2.062, p.y) * drops_(p.z * 60.0, 5.0) * (0.15 + 0.95 * smoothstep(0.38, 0.60, vnoise(vec2(p.z * 4.0, 8.0))));
    } else if (id == STONE) { s.colour = vec3(0.060, 0.061, 0.062) * (0.4 + 0.9 * fbm3(p * 11.0)) * (p.z < 9.0 ? 0.22 : p.y < 3.4 ? 0.25 : 1.0); s.rough = 0.45; if (p.x > 3.5) s.glow = vec3(0.034, 0.047, 0.054) * (0.25 + 1.3 * pow(vnoise(p.zy * vec2(23.0, 9.0)), 2.0)); if (p.z > 26.0 && p.y > 3.4) s.glow = vec3(0.075, 0.110, 0.130) * pow(h3(ivec3(int(floor(p.x * 5.2)), 3, 9)).x, 2.0) * step(0.03, abs(fract(p.x * 2.6) - 0.5));
    } else {      // the tall house in the rain: a few small windows with somebody still up
        const vec2 LIT_[9] = vec2[9](vec2(-5.43, 17.2), vec2(-2.06, 15.2), vec2(-0.25, 16.9), vec2(-2.06, 12.54), vec2(-0.25, 10.26), vec2(1.30, 14.63), vec2(-5.39, 13.64), vec2(-2.0, 10.21), vec2(-0.25, 7.04)); const float HOW[9] = float[9](1.0, 1.0, 0.9, 0.85, 0.42, 0.22, 0.20, 0.12, 0.38);
        vec2 bay = vec2(fract(p.x / 1.78 + 0.655), fract(p.y / 2.36 + 0.21)) - 0.5; float dark_ = smoothstep(0.02, -0.02, max(abs(bay.x) - 0.17, abs(bay.y) - 0.17)), ledge = smoothstep(0.05, 0.02, abs(bay.y + 0.30));      // rows of blind windows, a ledge under each
        s.colour = vec3(0.030, 0.034, 0.037); s.rough = 0.8; s.glow = vec3(0.0030, 0.0043, 0.0051) * (0.35 + 1.1 * fbm(vec2(p.x * 0.5, p.y * 0.16) + 2.0)) * (0.7 + 0.6 * vnoise(vec2(p.x * 5.0, p.y * 0.5))) * (1.0 - 0.75 * dark_ + 0.8 * ledge);
        for (int i = 0; i < 9; ++i) { vec2 f = p.xy - LIT_[i], w = abs(f) - vec2(0.33, 0.38), n_ = floor(f / 0.35); float own = h3(ivec3(ivec2(n_), i + 90)).x, spot = exp(-dot(f - vec2(0.08, -0.12), f - vec2(0.08, -0.12)) / 0.012) + exp(-dot(f - vec2(-0.17, 0.16), f - vec2(-0.17, 0.16)) / 0.008); s.glow += mix(vec3(1.0, 0.82, 0.58), vec3(0.75, 0.86, 1.0), i == 5 || i == 6 ? 0.8 : 0.0) * HOW[i] * smoothstep(0.015, -0.015, max(w.x, w.y)) * (1.0 - 0.92 * smoothstep(0.050, 0.030, min(abs(f.x), abs(f.y - 0.03)))) * (0.12 + 0.75 * own * own + 1.7 * spot); }
    }
    if (!gCoarse && id != ROAD && id != GLASS && p.z < 25.0) { float along = abs(s.normal.x) > abs(s.normal.z) ? p.z : p.x, wet = vnoise(vec2(along * 21.0, p.y * 2.2)); s.glow += vec3(0.00105, 0.00165, 0.00200) * (id == BAG ? 0.45 : id == SKIP ? 0.22 : id == BRICK && p.x < 0.0 ? 0.0 : 1.0) * (0.25 + 0.7 * vnoise(vec2(along * 2.7, p.y * 0.7 + 5.0)) + 1.6 * wet * wet * wet) * smoothstep(-0.7, 0.3, s.normal.y + 0.35); }      // cool, and brighter where water runs
    return s;
}
// ---- the air: colourless, nearly black, and white only under a lamp
float cool(vec3 o, vec3 v) { return 0.0; }
vec3 night(vec3 v) {      // no sky: low cloud, torn, with the town's light in one rag of it behind the tall house
    vec2 q = v.xy / max(v.z, 0.1) - vec2(0.031, 0.484); float a = fbm(q * vec2(13.0, 11.0) + 3.0), b = fbm(q * vec2(31.0, 26.0) + 1.7 * a), rag = smoothstep(0.30, 0.78, 0.62 * a + 0.38 * b + 0.12), wide = exp(-dot(q * vec2(3.4, 5.0), q * vec2(3.4, 5.0)));
    return vec3(0.0060, 0.0076, 0.0084) * (0.45 + 0.9 * rag) + vec3(0.004, 0.0065, 0.0085) * wide * rag * rag + vec3(0.050, 0.069, 0.085) * exp(-dot(q * vec2(33.0, 27.0), q * vec2(33.0, 27.0))) * rag;
}
vec3 sky(vec3 v) { float up = max(v.y, 0.0);      // what lights the alley where no lamp does: the wet air itself, over the roofs and at the end
#ifdef STREET_MIRROR
    return mix(vec3(0.0085, 0.0105, 0.0122), vec3(0.0050, 0.0062, 0.0072), smoothstep(0.0, 0.35, up));
#else
    return vec3(0.110, 0.160, 0.190) * (0.35 + 0.65 * up) + vec3(0.070, 0.104, 0.122) * max(v.z, 0.0) * (1.0 - up);
#endif
}
vec3 mist(vec3 o, vec3 v, float t) {      // it hangs everywhere, and thickens and brightens towards the lights at the end; banks of it drift
    float far = max(min(t, 90.0) - 6.0, 0.0), flat_ = max(length(v.xz), 1e-3), side = v.x / max(v.z, 0.05) - 0.03, up = v.y / flat_; if (v.z <= 0.0) return vec3(0.0);
    vec2 q = vec2(v.x / max(v.z, 0.05), up); float torn = fbm(q * vec2(7.0, 4.5) + vec2(0.020 * SPRAY_CLOCK, 3.0 - 0.010 * SPRAY_CLOCK)) + 0.5 * fbm(q * vec2(19.0, 8.0) + vec2(-0.03 * SPRAY_CLOCK, 9.0)), bank = 0.30 + 1.30 * smoothstep(0.42, 1.05, torn);
    float here = exp(-(side + 0.02) * (side + 0.02) / 0.020) * (0.30 + 0.70 * exp(-max(up - 0.05, 0.0) * 2.6)), hang = 1.0 - exp(-far * 0.022 - far * far * 0.0022), deep = smoothstep(12.0, 21.0, far);      // it hangs at the end, behind the bin
    return vec3(0.0032, 0.0047, 0.0056) * (0.5 + 0.7 * bank) * hang * mix(0.75, 1.0, smoothstep(14.0, 22.0, far)) + vec3(0.0100, 0.0162, 0.0196) * here * bank * deep;
}
vec3 ground(vec3 o, vec3 v, float t) { return vec3(0.0); }
vec3 spray(vec3 o, vec3 v, float t) {      // the far half of the alley stands in lit spray
    float far = min(t, 45.0); if (far < 7.0) return vec3(0.0); vec3 sum = vec3(0.0); float dt = (far - 7.0) / 5.0;
    for (int i = 0; i < 5; ++i) { vec3 p = o + v * (7.0 + dt * (float(i) + 0.6)); float high = max(p.y, 0.0), thick = 0.25 + exp(-0.45 * high); vec2 q = p.xz * 0.21 + vec2(0.05, 0.03) * SPRAY_CLOCK; thick *= 0.35 + 1.3 * smoothstep(0.25, 0.80, 0.62 * vnoise3(vec3(q, 0.30 * high + 0.05 * SPRAY_CLOCK)) + 0.38 * vnoise3(vec3(q * 2.7 + 5.0, 0.8 * high)));
        vec3 light = vec3(0.0024, 0.0032, 0.0038); for (int k = 0; k < 5; ++k) { if (k == 2) continue; vec3 to = LAMP[k].at - p; float d2 = dot(to, to) + 2.0; light += LIT(k) * LAMP[k].size * LAMP[k].size * (k == 0 ? 0.022 : 0.040) / d2; } sum += light * thick * (1.0 - exp(-0.075 * dt)); }
    return sum;
}
vec3 banks(vec3 o, vec3 v, float t) { return vec3(0.0); }
vec3 air(vec3 o, vec3 v, float t) {
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 5; ++i) { vec3 q = LAMP[i].at - o; float b = dot(q, v), h = sqrt(max(dot(q, q) - b * b, 0.02) + (i == 4 ? 7.0 : 0.0)), low = smoothstep(-0.10, 0.45, LAMP[i].at.y - (o.y + v.y * b)); sum += LIT(i) * LAMP[i].size * LAMP[i].size * PI * (atan((t - b) / h) + atan(b / h)) / h * (0.35 + 1.8 * exp(-2.0 * h * h) + (i == 0 ? 4.0 : 3.2) * exp(-(i == 0 ? 26.0 : 15.0) * h * h)) / (1.0 + (i == 0 ? 0.09 : 0.22) * h * h) * (i == 4 ? 0.25 : i == 1 ? 1.5 : 1.0) * (i == 1 || i == 3 ? mix(0.35, 1.0, smoothstep(20.0, 25.0, t)) : 1.0) * (i == 0 ? mix(0.15, 0.6, low) : i == 1 ? mix(0.30, 1.0, low) : 0.8); }
    { vec3 p = o + v * t; float lay = 0.11 / max(abs(v.y), 0.022) * exp(-max(p.y, 0.0) / 0.11) * smoothstep(6.0, 12.0, t); vec3 light = vec3(0.0); if (lay > 0.001) { for (int k = 0; k < 4; ++k) { if (k == 2) continue; vec3 to = LAMP[k].at - p; light += LIT(k) * LAMP[k].size * LAMP[k].size / (dot(to, to) + 3.0); }
        sum += light * lay * 55.0 * (0.25 + 1.5 * smoothstep(0.35, 0.75, 0.6 * vnoise(p.xz * vec2(1.6, 0.9) + vec2(0.3, 0.1) * SPRAY_CLOCK) + 0.4 * vnoise(p.xz * vec2(5.0, 2.0) - 0.5 * SPRAY_CLOCK))); } }
    float flat_ = max(length(v.xz), 1e-3), held = mix(1.0, mix(0.40, 1.0, smoothstep(-0.128, -0.088, v.x / flat_)) * mix(1.0, 0.62, smoothstep(0.08, 0.16, v.x / flat_)), smoothstep(-0.050, -0.012, v.y) * smoothstep(0.38, 0.28, v.y / flat_) * smoothstep(9.0, 13.0, t));      // the walls keep the light at the end from the air before them
    return held * sum * 0.00020 * vec3(0.93, 0.99, 1.03) + held * (0.95 * mist(o, v, t) + 0.36 * mix(0.55, 1.0, smoothstep(19.0, 26.0, t)) * spray(o, v, t)) * vec3(0.78, 0.97, 1.06);
}
vec3 clear(float t) { return vec3(exp(-0.012 * t - 0.014 * max(t - 20.0, 0.0))); }
vec3 farLights(vec3 o, vec3 v, float t) { return vec3(0.0); }
// ---- how each lamp serves each thing here
float shade(float up);
bool hooded(int i) { return i == 0 || i == 1; }
vec2 edgesAt(vec3 p) {      // where water stands on an edge and shows it: which ends, which folds
    if (p.y < 0.13 || length(p.xz - vec2(2.79, 7.42)) < 0.30 || turned(p.xz) > 0.0 && p.x > 3.0) return vec2(0.0);      // the post's and the bricks' are their own light
    if (p.z < 4.36 && p.x < -2.6 && p.y < 0.80) return vec2(p.x > -3.16 ? 1.8 : 0.8, 0.6);      // the near bags
    if (p.x < LEFT + 0.03) return vec2(0.0, 0.35);
    if (p.x < LEFT + 0.30 && p.z < 7.0) return p.y < 2.1 ? vec2(0.0) : vec2(0.8);      // the bars
    if (p.x < LEFT + 0.30 && p.z > 15.5) return vec2(0.0);
    if (p.x > 3.6 && p.z > 11.0 || turned(p.xz) > -0.25 && p.x > 3.0 && p.z < 7.6) return vec2(0.0);
    if (p.z > 20.7 && p.x < -1.9) return vec2(0.0); if (p.z > 19.0 && p.y < 1.5 && p.x < -0.6) return p.y > 1.12 ? vec2(4.0, 0.6) : p.y < 0.6 && abs(p.x + 1.62) > 0.36 ? vec2(1.8, 0.2) : vec2(0.25, 0.0);
    if (p.x > 3.8 || p.z > 24.8) return vec2(0.0); if (p.z > 7.65 && p.x > 2.6 && p.x < 3.4) return vec2(0.0);
    if (p.z > 8.0 && p.z < 10.4 && p.y < 0.95 && p.x < -1.2) return vec2(1.6, 0.10);      // the far heap
    if (p.x < LEFT + 2.3 && p.z > 9.0 && p.y > 1.0) return vec2(p.y > 5.6 ? (p.z < 9.45 ? 6.0 : p.x > LEFT + 1.87 ? 1.6 : 0.30) : p.z < 9.45 ? 0.35 : p.x > -3.1 && p.y > 4.0 && p.z < 10.6 ? 1.6 : 0.0, 0.0);
    if (p.y > 3.5 && p.z > 8.5) return vec2(0.8 + 3.5 * smoothstep(0.5, 3.0, p.x), 0.0);
    if (p.x < -1.7 && p.z > 3.8 && p.z < 6.4) { vec3 q = skipSpace(p); if (q.y > lidAt(q.z) - 0.02) return vec2(q.x < 0.0 ? 0.4 : 1.6, 0.10); if (q.z > 0.03) return vec2(0.12, 0.0); return vec2(abs(q.y - 0.865) < 0.014 || abs(q.y - lidAt(q.z) + 0.035) < 0.018 ? 3.2 : 0.05, 0.0); } return vec2(1.0);
}
vec4 perch(vec3 r) {      // drops burst on the lid and the near bag too
    if (r.x > 0.40) return vec4(0.0);
    if (r.x > 0.13) {      // and where things stand in the water: the walls' feet, the post, the skip, the heaps
        vec2 q = r.y < 0.36 ? vec2(3.78 - 0.25 * r.x, mix(8.6, 20.0, r.z * r.z)) : r.y < 0.56 ? TURN_AT + TURN_WAY * mix(0.0, 1.5, r.z) - vec2(0.843, 0.537) * (0.05 + 0.4 * r.x) : r.y < 0.66 ? vec2(2.79, 7.42) + (0.27 + 0.3 * r.x) * vec2(sin(4.4 * r.z - 2.9), -cos(4.4 * r.z - 2.9)) : r.y < 0.80 ? SKIP_AT + SKIP_WAY * (1.6 * r.z) + vec2(0.945, -0.328) * (0.04 + 0.3 * r.x) : r.y < 0.93 ? mix(vec2(-2.81, 8.20), vec2(-1.45, 9.15), r.z) : vec2(mix(-2.7, -0.9, r.z), 19.8);
        return vec4(q.x, 0.0, q.y, 1.0); }
    float a = r.y * 1.55 - 0.02, b = r.x > 0.09 ? 1.50 + 0.10 * r.z : r.z * 1.60 - 0.05; vec2 q = SKIP_AT + vec2(a * SKIP_WAY.x - b, a * SKIP_WAY.y); return vec4(q.x, lidAt(b) + 0.04, q.y, 1.0);
}
float gWide = 1.0;
float holds_(float side) { return mix(0.40, 1.0, smoothstep(-0.128, -0.088, side)) * mix(1.0, 0.62, smoothstep(0.08, 0.16, side)); }      // the walls keep the light at the end from the air before them
vec3 litRain(vec3 p, vec3 w) {      // low, at the alley's end; and under each lamp, a shaft from its hood to the ground
    float up = max(w.y, 0.0); vec2 way = w.xz / max(length(w.xz), 1e-3); vec3 sum = vec3(0.028, 0.041, 0.049) * exp(-up * up / 0.030) * exp(-pow((way.x + 0.02) / 0.42, 2.0)) * step(0.0, way.y) * mix(holds_(way.x), 1.0, 0.25);
    for (int i = 0; i < 4; ++i) { if (i == 2) continue; vec3 to = (i == 0 ? vec3(2.20, 4.29, 10.1) : LAMP[i].at) - p; float far = length(to.xz), off = way.x * to.z - way.y * to.x + (i == 0 ? 0.22 * (vnoise(vec2(p.z * 2.3, 0.3 * SPRAY_CLOCK)) - 0.5) + 0.12 * (vnoise(p.xz * vec2(3.0, 9.0) + 0.4 * SPRAY_CLOCK) - 0.5) : 0.0), ahead = dot(way, to.xz); if (ahead < 0.3) continue;
        float high = p.y + up / max(length(w.xz), 1e-3) * ahead, top = LAMP[i].at.y, wide = i == 0 ? 0.030 + 0.006 * far + 0.012 * max(top - high, 0.0) : 0.13 + 0.05 * max(top - high, 0.0); sum += LIT(i) * LAMP[i].size * LAMP[i].size * (i == 0 ? 0.30 * smoothstep(0.3, 4.0, ahead) * mix(0.45, 1.25, vnoise(p.xz * vec2(2.0, 1.6) + 4.0)) : i == 1 ? 0.034 : 0.30) * exp(-off * off / (wide * wide * gWide * gWide)) * smoothstep(top + 0.5, top - 1.5, high) * exp(-0.35 * max(top - high, 0.0)); }
    for (int i = 0; i < 3; ++i) { float off = (way.x - (i == 0 ? -0.1298 : i == 1 ? 0.0480 : -0.0060)) / (i == 2 ? 0.0130 : 0.0065); sum += (i == 2 ? vec3(0.62, 0.84, 1.0) * 1.15 : vec3(1.0, 0.74, 0.48) * (i == 0 ? 0.32 : 0.17)) * exp(-off * off) * exp(-up * up / 0.05) * step(0.0, way.y) * smoothstep(3.6, 5.5, length(p.xz)); }      // the lit windows of the tall house, the lit doorway
    { vec2 e = vec2(2.585, 7.36) - p.xz; float al = dot(way, e), of = way.x * e.y - way.y * e.x, high = p.y + up / max(length(w.xz), 1e-3) * al; if (al > 0.15) sum += mix(vec3(0.62, 0.76, 0.90) * 0.16, vec3(1.0, 0.95, 0.87) * 0.42, smoothstep(0.6, 3.2, high)) * smoothstep(4.5, 4.1, high) * exp(-of * of / (0.0012 + 0.0010 * al)); }      // the post's lit edge
    return sum;
}
vec3 beadsAlong(vec3 p) { if (p.x < -1.7 && p.z > 3.8 && p.z < 6.4 && p.y > 1.02 && p.x > LEFT + 0.05) { vec3 q = skipSpace(p); return vec3(0.42 * q.x, 0.0, 0.16 * q.z); } return p; }      // down the lid's ribs
bool seen(int i) { return i == 3; }
vec4 glintAt(int i) { return i == 0 ? vec4(1.64, 0.7, 7.5, 0.0) : i == 1 ? vec4(-0.95, 2.4, 21.6, 0.012) : i == 3 ? vec4(0.05, 2.4, 26.0, 0.25) : vec4(LAMP[i].at, 1.0); }      // under the hoods the rain itself is alight, down to the ground
bool isGround(int id) { return id == ROAD; }
float liveWater(int id, vec3 n) { return smoothstep(0.78, 0.93, n.y); }
float wetHere(int id, vec3 p, vec3 n) { return 1.0; }
float glossOf(int id) { return id == BAG ? 0.80 : 1.0; }
float throwsAt(int i, int id, vec3 w) { return i == 0 || i == 1 ? mix(0.10, 1.0, smoothstep(-0.05, 0.40, w.y)) : 1.0; }
float startsPast(int id, vec3 p) { return 0.0; }
vec3 lampOn(int i, int id, vec3 p, float far, vec3 add) { if (i == 2 && id == GLASS || i == 4) return vec3(0.0); if (i == 0) add *= vec3(0.70, 0.90, 1.08); if (id == STEEL) add *= p.x < -3.0 ? 0.004 : p.x > 2.5 && p.z < 9.0 ? 0.0015 : i == 0 ? 0.010 : 0.35; if (id == BRICK) add *= (p.z > 7.3 && p.z < 10.5 && p.x > 2.6 ? 0.02 : p.x < 0.0 && p.z < 20.0 ? mix(1.0, 0.05, smoothstep(8.0, 10.0, p.z)) : 1.0) * (i == 0 ? 0.34 : 0.5) * (i == 6 ? 0.05 : p.x > 0.0 ? (p.z > 17.6 ? 0.45 : p.z > 7.3 ? 0.16 : i > 4 ? 0.06 : i == 0 ? 0.012 : 0.04) : i > 4 && p.z < 4.7 ? 0.08 : 0.30); if (id == DOOR) add *= p.x < 0.0 ? 0.006 : p.z > END ? 0.12 : 0.006; if (id == SKIP && p.y > 1.02) { vec3 q = skipSpace(p); add *= vec3(0.80, 0.95, 1.12) * (0.03 + 0.25 * smoothstep(0.50, 0.75, vnoise(vec2(q.z * 9.0, 5.0 * floor(q.x / 0.095))))); } if (id == IRON) add *= i == 0 ? 0.025 : 0.10; if (id == SKIP && i == 2) add *= 0.1; if (id == SKIP && i > 4) add *= vec3(0.75, 0.95, 1.15); if (id == BAG) add *= i == 0 ? 0.35 : i == 1 ? 0.8 : 0.05; return add / (1.0 + 0.9 * max(add.x, max(add.y, add.z))); }
"""

ALLEY_GLSL = NUMBERS_GLSL + _PLACE + MARCH_GLSL + _STUFF + LIGHT_GLSL


def of_alley(text: str) -> str:
    """One of the program's texts, told of the alley instead of the corner; one that knows no place stays as it is."""
    return text.replace(STREET_GLSL, ALLEY_GLSL)


__all__ = ["AIM", "ALLEY_GLSL", "EYE", "of_alley"]
