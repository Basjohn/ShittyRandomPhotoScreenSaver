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
const float ROOF = 27.0, KERB_H = 0.0, KERB_W = 0.0, SMEAR = 0.10, RIMS = 2.6, GREY = 0.22, CRESTS = 5.0, RIPPLES = 2.6, BROKEN = 1.6, FACETS = 1.0, STANDING = 1.0, SHOWS = 1.7, VEIL = 0.45; const vec4 SPLASH = vec4(2.4, 0.40, 0.45, 0.80);
const mat2 TURN = mat2(1.0, 0.0, 0.0, 1.0);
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
const float LEFT = -4.1, LEFT_FAR = -2.0, STEP = 19.4, RIGHT_FAR = 1.46, STEP_R = 19.9, RIGHT = 3.95, END = 27.0;
// Bricks in stretcher bond: how far in the mortar lies here (0..1), and which brick.
vec2 bond(vec2 q, out ivec2 which) { vec2 u = q / vec2(0.27, 0.090); float row = floor(u.y); u.x += 0.5 * mod(row, 2.0) + 0.06 * (h3(ivec3(int(row), 4, 61)).x - 0.5); which = ivec2(int(floor(u.x)), int(row)); return (0.5 - abs(fract(u) - 0.5)) * vec2(0.27, 0.090); }
float bricks(vec2 q) {      // how far this wall stands back from its plane
    if (gCoarse) return 0.024; ivec2 which; vec2 b = bond(q + 0.004 * (vec2(vnoise(q * 19.0), vnoise(q * 19.0 + 40.0)) - 0.5), which); vec3 own = h3(ivec3(which, 62)); float edge = min(b.x, b.y);
    return 0.013 * smoothstep(0.0100, 0.0040, edge + 0.005 * (vnoise(q * 40.0) - 0.5)) + 0.009 * own.x * own.x + 0.0016 * vnoise(q * 60.0) + 0.007 * smoothstep(0.62, 0.78, vnoise(q * 3.1 + 9.0) * 0.6 + 0.4 * own.y);
}
// The skip: along its front, up, and from its front to the wall behind.
const vec2 SKIP_AT = vec2(-2.44, 4.24), SKIP_WAY = vec2(0.257, 0.966);
vec3 skipSpace(vec3 p) { vec2 q = p.xz - SKIP_AT; return vec3(dot(q, SKIP_WAY), p.y, dot(q, vec2(-SKIP_WAY.y, SKIP_WAY.x))); }
float lidAt(float back) { return 1.08 + 0.42 * back; }
float skip(vec3 p, out bool lid) {
    vec3 q = skipSpace(p) - vec3(0.74, 0.0, 0.825); lid = false; float round_ = length(max(abs(q.xz) - vec2(0.92, 1.02), 0.0)); if (round_ > 0.6) return round_ - 0.1;
    float top = lidAt(q.z + 0.825), slope = 0.925; vec2 side = abs(q.xz) - vec2(0.74, 0.825); float dent = gCoarse ? 0.020 : 0.012 * vnoise3(p * 2.7);
    float body = max(max(side.x, side.y) + dent, max((q.y - top + 0.03) * slope, 0.10 - q.y));
    float rail = max(abs(q.y - 0.86) - 0.028, max(side.x, side.y) - 0.035); rail = min(rail, max(abs(q.y - 0.14) - 0.035, max(side.x, side.y) - 0.022)); body = min(body, max(rail, -0.02 - max(side.x, side.y)));
    if (!gCoarse) body = min(body, max(abs(abs(q.x) - 0.68) - 0.030, max(max(side.x, side.y) - 0.026, max(0.14 - q.y, (q.y - top + 0.04) * slope))));
    float along = abs(fract(q.x / 0.125) - 0.5) * 0.125, rib = gCoarse ? -0.03 : 0.030 * smoothstep(0.040, 0.022, along);
    float cover = max(max(abs(q.x) - 0.79, abs(q.z) - 0.875), abs((q.y - top - 0.010) * slope - 0.5 * rib) - 0.014 - 0.5 * rib);
    if (cover < body) { lid = true; return cover; } return body;
}
float egg(vec3 q, vec3 r) { float a = length(q / r); return a * (a - 1.0) / max(length(q / (r * r)), 1e-3); }
const vec3 NECK = vec3(-0.06, 0.62, 0.02);      // where a bag is tied, for one half a metre wide
float bag(vec3 p, vec3 at, float wide, float high, float serial) {      // slumped plastic, tied at the neck; its folds run from there
    float big = wide / 0.52; vec3 q = (p - at) / big; float near = length(q - vec3(0.0, 0.3, 0.0)) - 0.75; if (near > 0.3) return near * big; float turn = serial * 1.7, c = cos(turn), s = sin(turn); q.xz = mat2(c, s, -s, c) * q.xz;
    float d = smin(egg(q - vec3(0.0, 0.20, 0.0), vec3(0.43, 0.34, 0.40)), egg(q - vec3(0.17, 0.09, -0.10), vec3(0.40, 0.24, 0.36)), 0.10); d = smin(d, egg(q - vec3(-0.06, 0.34, 0.03), vec3(0.24, 0.24, 0.24)), 0.12); if (gCoarse) return (d + 0.03) * big;
    d = smin(d, capsule(q, NECK - vec3(0.0, 0.10, 0.0), NECK + vec3(0.0, 0.05, 0.0), 0.040), 0.11); d = min(d, smin(capsule(q, NECK + vec3(0.0, 0.05, 0.0), NECK + vec3(-0.10, 0.12, 0.03), 0.026), capsule(q, NECK + vec3(0.0, 0.05, 0.0), NECK + vec3(0.09, 0.10, -0.02), 0.024), 0.02));
    vec3 k = q - NECK; float th = atan(k.z, k.x), away = length(k); float fold = abs(2.0 * vnoise(vec2(th * 3.4 + 1.6 * vnoise(vec2(away * 4.0, serial)), serial + 0.5 * away)) - 1.0), fine = abs(2.0 * vnoise3(q * vec3(5.0, 3.4, 5.0) + serial + 0.7 * vnoise3(q * 9.0)) - 1.0);
    return (d + 0.045 * sqrt(fold) * smoothstep(0.02, 0.16, away) * smoothstep(0.80, 0.30, away) + 0.034 * sqrt(fine) + 0.010 * vnoise3(q * 17.0) - 0.02) * 0.62 * big;
}
// The fire escape on the left wall: an open landing with its rail, a small one below, the stairs between, what carries them.
float grid(vec3 p, vec3 lo, vec3 hi) {      // bars across, a frame round them
    vec3 m = 0.5 * (lo + hi), b = 0.5 * (hi - lo), q = p - m; float plate = box(q, b, 0.0); if (gCoarse || plate > 0.2) return plate;
    vec2 rim = b.xz - abs(q.xz); float bars = min(abs(fract(q.z / 0.15) - 0.5) * 0.15 - 0.020, abs(fract(q.x / 0.475 + 0.5) - 0.5) * 0.475 - 0.032); bars = min(bars, min(rim.x, rim.y) - 0.075); return max(plate, bars);
}
float rail(vec3 p, vec3 lo, vec3 hi, float high) {      // along the outer side and both ends
    vec2 m = 0.5 * (lo.xz + hi.xz), b = 0.5 * (hi.xz - lo.xz), q = p.xz - m; float up = p.y - hi.y; vec2 e = vec2(q.x - b.x, abs(q.y) - b.y);
    float edge = min(max(abs(e.x), e.y), max(abs(e.y), abs(q.x) - b.x)); float d = min(length(vec2(edge, up - high)) - 0.030, length(vec2(edge, up - 0.5 * high)) - 0.020); if (gCoarse) return d;
    float every = min(length(vec2(e.x, (fract(q.y / 0.40 + 0.5) - 0.5) * 0.40)), length(vec2(e.y, (fract(q.x / 0.40 + 0.5) - 0.5) * 0.40))); return min(d, max(every - 0.015, max(abs(up - 0.5 * high) - 0.5 * high, max(abs(q.x) - b.x - 0.02, abs(q.y) - b.y - 0.02))));
}
float escape(vec3 p) {
    float near = box(p - vec3(LEFT + 0.95, 7.0, 11.8), vec3(1.0, 4.0, 3.4), 0.0); if (near > 0.5) return near;
    vec3 a0 = vec3(LEFT, 5.80, 9.2), a1 = vec3(LEFT + 1.9, 5.90, 14.0), b0 = vec3(LEFT, 4.03, 9.35), b1 = vec3(LEFT + 1.05, 4.13, 10.5);
    float d = min(grid(p, a0, a1), rail(p, a0, a1, 1.05)); d = min(d, min(grid(p, b0, b1), rail(p, b0, b1, 0.95))); { vec3 up = vec3(0.0, 3.0, 0.0); d = min(d, min(grid(p, a0 + up, a1 + up), rail(p, a0 + up, a1 + up, 1.05))); }
    for (int k = 0; k < 2; ++k) { float z = k == 0 ? 9.35 : 13.7; d = min(d, capsule(p, vec3(LEFT + 1.75, 5.80, z), vec3(LEFT, 4.45, z), 0.050)); d = min(d, box(p - vec3(LEFT + 0.95, 5.76, z), vec3(0.95, 0.075, 0.045), 0.0)); d = min(d, box(p - vec3(LEFT + 1.86, 7.4, k == 0 ? 9.24 : 13.96), vec3(0.045, 1.6, 0.045), 0.0)); }
    vec2 s = p.zy - vec2(10.5, 4.10), way = normalize(vec2(2.5, 1.78)); float along = dot(s, way), over = dot(s, vec2(-way.y, way.x)), whole = 3.07, ends = max(-along, along - whole);      // stairs
    for (int k = 0; k < 2; ++k) { float x = LEFT + (k == 0 ? 0.12 : 0.90); d = min(d, max(max(abs(p.x - x) - 0.016, abs(over) - 0.085), ends)); d = min(d, max(length(vec2(p.x - x, over - 0.80)) - 0.018, ends)); }
    float tread = (fract(along / 0.28) - 0.5) * 0.28; d = min(d, max(max(abs(p.x - LEFT - 0.51) - 0.38, abs(tread * way.y + over * way.x) - 0.016), max(abs(tread * way.x - over * way.y) - 0.10, ends)));
    return d;
}
const vec3 PANE = vec3(LEFT, 3.13, 5.66); const vec2 PANE_HALF = vec2(0.90, 1.15), PANE_CELL = vec2(0.297, 0.40);      // the barred window: its middle, half its width and height
float cable(vec3 p, vec3 a, vec3 b, float sag, float r) { float t = clamp((p.x - a.x) / (b.x - a.x), 0.0, 1.0); vec3 q = mix(a, b, t); q.y -= 4.0 * sag * t * (1.0 - t); vec3 way = (b - a) / (b.x - a.x); return length(p - q) / length(vec3(way)) - r; }
float mapAlley(vec3 p, out int id) {
    id = ROAD; float d = p.y, one;
    if (p.x < LEFT + 0.4 && p.z < STEP + 0.3) {      // the left wall, its window, a door further on, a downpipe
        one = p.x - LEFT + bricks(p.zy); vec2 w = abs(p.zy - PANE.zy) - PANE_HALF; float hole = max(max(w.x, w.y), LEFT - 0.17 - p.x);
        float frame = max(max(w.x, w.y) - 0.001, LEFT - 0.17 - p.x);
        vec2 door_ = abs(p.zy - vec2(12.8, 1.95)) - vec2(0.95, 2.0); one = max(one, -max(max(w.x, w.y), LEFT - 0.30 - p.x)); one = max(one, -max(max(door_.x, door_.y), LEFT - 0.24 - p.x)); one = max(one, p.z - STEP);
        if (one < d) { d = one; id = BRICK; }
        one = max(max(w.x, w.y), abs(p.x - LEFT + 0.21) - 0.02); if (one < d) { d = one; id = GLASS; }
        { vec2 q = p.zy - PANE.zy; vec2 cell = PANE_CELL, g = (abs(fract(q / cell + 0.5) - 0.5)) * cell; float grid = min(g.x, g.y) - 0.011; grid = min(grid, min(abs(q.x) - 0.034, abs(q.y - 0.02) - 0.042)); grid = min(grid, -max(w.x, w.y) - 0.05); float ring_ = max(max(max(w.x, w.y) - 0.035, -max(w.x, w.y) - 0.040), abs(p.x - LEFT + 0.07) - 0.13); if (ring_ < d) { d = ring_; id = IRON; } one = max(max(grid, max(w.x, w.y)), abs(p.x - LEFT + 0.175) - 0.022); if (one < d) { d = one; id = IRON; }
            one = max(length(vec2(p.x - LEFT + 0.045, (fract(q.x / 0.225) - 0.5) * 0.225)) - 0.0125, w.y); one = min(one, max(length(vec2(p.x - LEFT + 0.045, (fract(q.y / 1.15) - 0.5) * 1.15)) - 0.015, w.x)); if (one < d) { d = one; id = IRON; } }
        one = box(p - vec3(LEFT + 0.06, PANE.y - PANE_HALF.y - 0.05, PANE.z), vec3(0.16, 0.05, PANE_HALF.x + 0.10), 0.01) + (gCoarse ? 0.0 : 0.010 * vnoise3(p * 17.0)); if (one < d) { d = one; id = STONE; }
        one = box(p - vec3(LEFT + 0.01, PANE.y + PANE_HALF.y + 0.11, PANE.z), vec3(0.05, 0.11, PANE_HALF.x + 0.16), 0.01); if (one < d) { d = one; id = STONE; }
        one = max(door_.x, door_.y); one = max(one, abs(p.x - LEFT + 0.25) - 0.03); if (one < d) { d = one; id = DOOR; }
        one = length(p.xz - vec2(LEFT + 0.15, 15.05)) - 0.115 - (gCoarse ? 0.0 : 0.02 * step(abs(fract(p.y / 2.1) - 0.5), 0.02)); if (one < d) { d = one * 0.9; id = STEEL; }
        one = box(p - vec3(LEFT + 0.05, 4.25, 18.3), vec3(0.14, 0.10, 2.4), 0.01); if (one < d) { d = one; id = STONE; } for (int k = 0; k < 3; ++k) { one = box(p - vec3(LEFT + 0.03, 2.0, 16.1 + 2.1 * float(k)), vec3(0.12, 2.15, 0.13), 0.01); if (one < d) { d = one; id = BRICK; } }
    } else d = min(d, max(p.x - LEFT, p.z < STEP ? 0.05 : 0.0) + (p.z < STEP ? 0.0 : 1e3));
    if (p.z > STEP - 0.6) { one = max(p.x - LEFT_FAR + bricks(p.zy), STEP - p.z + bricks(p.xy)); one = max(one, p.y - 5.7); { vec2 g = vec2(fract((p.z - 19.9) / 2.7) - 0.5, fract((p.y - 1.5) / 3.1) - 0.5) * vec2(2.7, 3.1); one = max(one, -max(max(abs(g.x) - 0.55, abs(g.y) - 0.85), LEFT_FAR - 0.16 - p.x)); } if (one < d) { d = one; id = BRICK; } }
    else d = min(d, max(STEP - p.z, 0.05));
    {      // the right wall: a shuttered bay, a lintel
        one = RIGHT - p.x + bricks(p.zy); vec2 bay = abs(p.zy - vec2(15.0, 1.9)) - vec2(3.7, 1.9); one = max(one, -max(max(bay.x, bay.y), p.x - RIGHT - 0.28)); one = max(one, p.y - 19.0);
        if (one < d) { d = one; id = BRICK; } if (p.z > 9.0 && p.z < 21.0 && p.x > 3.0) { one = max(max(bay.x, bay.y), RIGHT + 0.20 - p.x - 0.020 * smoothstep(0.10, 0.02, abs(fract(p.z / 0.92) - 0.5)) + 0.004 * vnoise(p.zy * vec2(30.0, 3.0))); if (one < d) { d = one; id = DOOR; } one = box(p - vec3(RIGHT, 3.92, 15.0), vec3(0.13, 0.12, 3.9), 0.01); if (one < d) { d = one; id = STONE; } }
    }
    if (p.z > STEP_R - 0.6) {      // the right side steps in: a dark back door, ledges, a pipe
        one = max(RIGHT_FAR - p.x + bricks(p.zy), STEP_R - p.z + bricks(p.xy)); one = max(one, p.y - 8.6); { vec2 g = abs(vec2(p.x - 2.5, p.y - 1.5)) - vec2(0.55, 1.5); one = max(one, -max(max(g.x, g.y), p.z - STEP_R - 0.3)); } if (one < d) { d = one; id = BRICK; } one = max(abs(p.x - 2.5) - 0.55, max(p.y - 3.0, STEP_R + 0.25 - p.z)); if (one < d) { d = one; id = DOOR; }
        for (int k = 0; k < 2; ++k) { one = box(p - vec3(2.7, 3.3 + 3.2 * float(k), STEP_R + 0.02), vec3(1.30, 0.08, 0.16), 0.01); if (one < d) { d = one; id = STONE; } } one = length(p.xz - vec2(RIGHT_FAR + 0.22, STEP_R - 0.10)) - 0.07; if (one < d) { d = one; id = STEEL; }
    } else d = min(d, max(STEP_R - p.z, 0.05));
    bool lid; one = skip(p, lid); if (one < d) { d = one; id = SKIP; }
    one = bag(p, vec3(-3.02, 0.0, 3.62), 0.50, 0.60, 3.0); if (p.z > 7.0) { one = min(one, bag(p, vec3(-2.95, 0.0, 9.6), 0.44, 0.52, 11.0)); one = min(one, bag(p, vec3(-2.45, 0.0, 10.3), 0.32, 0.30, 17.0)); } if (one < d) { d = one; id = BAG; }
    {      // the post, its bands, its arm and the hood
        vec2 q = p.xz - vec2(2.70, 7.0); float r = length(q); if (r < 1.9) { float wide = gCoarse ? 0.200 : 0.212; const float BAND[7] = float[7](0.61, 1.49, 1.69, 3.02, 4.10, 4.56, 6.30); for (int i = 0; i < 7; ++i) wide += 0.026 * smoothstep(0.045, 0.030, abs(p.y - BAND[i])); one = (r - wide) * 0.8; if (!gCoarse) one += 0.004 * vnoise3(p * vec3(48.0, 30.0, 48.0)) + 0.004 * vnoise3(p * 13.0);
            one = min(one, capsule(p, vec3(2.80, 3.98, 7.0), vec3(2.42, 4.30, 7.14), 0.030)); one = min(one, capsule(p, vec3(2.42, 4.30, 7.14), vec3(2.02, 4.50, 7.32), 0.028)); one = min(one, capsule(p, vec3(2.02, 4.50, 7.32), vec3(1.66, 4.51, 7.48), 0.028)); vec3 h = p - vec3(1.64, 4.32, 7.5); float hood = max(length(h * vec3(1.0, 1.75, 1.0)) - 0.27, -h.y); hood = min(hood * 0.6, max(length(h * vec3(1.0, 3.6, 1.0)) - 0.190, h.y) * 0.5); one = min(one, hood); one = min(one, capsule(p, vec3(1.64, 4.46, 7.5), vec3(1.64, 4.55, 7.5), 0.035)); if (one < d) { d = one; id = STEEL; } } else { one = r - 1.8; d = min(d, max(one, 0.05)); }
    }
    if (p.x < LEFT + 2.8 && p.z > 8.0 && p.z < 15.6 && p.y > 2.6) { one = escape(p); if (one < d) { d = one; id = IRON; } } else d = min(d, max(max(max(p.x - LEFT - 2.3, 8.5 - p.z), max(p.z - 15.1, 3.1 - p.y)), 0.05));
    if (p.y > 3.4 && p.y < 7.2 && p.z > 12.0 && p.z < 21.0) { one = cable(p, vec3(-2.3, 5.55, 14.0), vec3(3.95, 6.80, 14.7), 1.16, 0.024); one = min(one, cable(p, vec3(-2.3, 5.35, 14.0), vec3(3.95, 6.55, 14.5), 1.28, 0.019)); one = min(one, cable(p, vec3(-2.0, 6.6, 20.4), vec3(3.95, 6.1, 17.0), 0.5, 0.012)); one = min(one, min(capsule(p, vec3(3.95, 6.0, 15.3), vec3(3.62, 6.05, 15.3), 0.03), max(length((p - vec3(3.62, 5.90, 15.3)) * vec3(1.0, 0.8, 1.0)) - 0.13, 5.80 - p.y))); if (one < d) { d = one * 0.9; id = IRON; } }
    if (p.z > 19.0) {      // the end: a wall, the way in, a lamp on its bracket, a bin; a tall house behind
        vec3 q = p - vec3(0.40, 0.0, END); one = box(vec3(abs(q.x) - 1.06, q.y - 1.7, q.z + 0.04), vec3(0.09, 1.75, 0.12), 0.01); if (one < d) { d = one; id = STONE; } one = -q.z + bricks(p.xy); vec2 in_ = abs(vec2(q.x, q.y - 1.7)) - vec2(0.98, 1.74); one = max(one, -max(max(in_.x, in_.y), q.z - 0.7)); one = max(one, p.y - 6.4); if (one < d) { d = one; id = BRICK; }
        one = max(max(in_.x, in_.y), 0.55 - q.z + (abs(q.x) < 0.02 ? 0.03 : 0.0)); if (one < d && one > -0.4) { d = one; id = DOOR; } one = box(q - vec3(0.0, 3.55, -0.12), vec3(1.15, 0.12, 0.30), 0.01); if (one < d) { d = one; id = STONE; }
        one = capsule(p, vec3(LEFT_FAR - 0.1, 4.62, 21.6), vec3(-1.12, 4.97, 21.6), 0.03); vec3 h = p - vec3(-1.07, 4.79, 21.6); one = min(one, min(max(length(h * vec3(1.0, 1.7, 1.0)) - 0.27, -h.y) * 0.6, max(length(h * vec3(1.0, 3.6, 1.0)) - 0.245, h.y) * 0.5)); if (one < d) { d = one; id = STEEL; }
        one = box(p - vec3(-1.55, 0.42, 20.3), vec3(0.34, 0.42, 0.30), 0.09); if (one < d) { d = one; id = SKIP; }
        if (p.z > 30.0) { q = p - vec3(-2.0, 0.0, 40.0); one = max(-q.z, q.y - (q.x > 0.6 ? 17.9 : 19.0) - (abs(q.x + 3.2) < 0.7 ? 1.3 : 0.0)); one = max(one, abs(q.x) - 13.0); if (one < d) { d = one; id = HOUSE; } } else d = min(d, 40.0 - p.z);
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
    vec2 a = (q - vec2(0.10, 0.52)) / vec2(0.36, 0.40), b = (q - vec2(0.54, 0.52)) / vec2(0.36, 0.40); float ink = 0.0;
    if (all(greaterThan(a, vec2(0.0))) && all(lessThan(a, vec2(1.0)))) ink = max(step(0.32, a.x) * step(a.x, 0.72), max(step(a.y, 0.16), step(abs(a.x - 0.20) + abs(a.y - 0.80), 0.20)));
    if (all(greaterThan(b, vec2(0.0))) && all(lessThan(b, vec2(1.0)))) ink = max(step(0.82, b.y), step(abs(b.x - 0.28 - 0.52 * b.y), 0.17));
    if (q.y < 0.46 && q.y > 0.40 && q.x > 0.12 && q.x < 0.88) ink = step(0.42, vnoise(vec2(q.x * 46.0, 3.0))); if (q.y < 0.34 && q.y > 0.06 && q.x > 0.12 && q.x < 0.88) ink = 0.8 * smoothstep(0.35, 0.65, fbm(q * vec2(9.0, 7.0) + 5.0));
    return ink;
}
Stuff stuffAt(vec3 p, inout int id, float t) {
    Stuff s; s.soak = 1.0; s.glow = vec3(0.0); s.f0 = 0.04; s.film = 0.0; s.colour = vec3(0.03); s.rough = 0.6;
    s.normal = gCoarse && id == ROAD ? vec3(0, 1, 0) : normalAt(p, gCoarse ? 0.004 : max(0.0011, 0.00055 * t), id);
    if (id == ROAD) {      // black water over broken tar: here and there the tar comes near the top
        float high = fbm(p.xz * 0.8 + 3.0) + 0.25 * fbm(p.xz * 5.0); s.normal = vec3(0, 1, 0); s.colour = vec3(0.010, 0.0105, 0.011) * (0.5 + 1.2 * fbm(p.xz * 14.0)); s.rough = 0.5; s.film = 1.0 - 0.45 * smoothstep(0.62, 0.80, high);
    } else if (id == BRICK) {
        bool end = p.z > END - 0.1 || abs(p.z - STEP) < 0.06 && p.x < LEFT_FAR; vec2 q = end ? p.xy : p.zy; ivec2 which; vec2 b = bond(q, which); vec3 own = h3(ivec3(which, 63)); float mortar = smoothstep(0.0100, 0.0050, min(b.x, b.y)), soot = fbm(q * vec2(0.9, 0.5) + 4.0), run_ = fbm(vec2(q.x * 7.0, q.y * 0.45) + 11.0);
        s.colour = mix(vec3(0.036, 0.036, 0.036), vec3(0.056, 0.050, 0.047), own.x) * (0.22 + 1.35 * own.y * own.y) * (0.75 + 0.5 * vnoise(q * 26.0)); s.colour = mix(s.colour, vec3(0.011), 0.85 * mortar); s.colour *= mix(1.20, 0.55, smoothstep(0.33, 0.64, soot)) * mix(1.0, 0.6, smoothstep(0.48, 0.62, run_));
        s.rough = mix(0.55, 0.36, smoothstep(0.42, 0.62, run_)); s.f0 = 0.045; s.soak = 0.8; if (p.x < 0.0 && !end) s.glow = s.colour * vec3(0.16, 0.22, 0.26) * (0.25 + 0.75 * smoothstep(5.5, 12.0, p.z)) * (0.5 + 0.7 * fbm(q * 0.7 + 21.0)) * (0.35 + 0.65 * run_ / 0.5);      // what the sky over the roofs leaves on it
        if (p.x > 0.0 && !end && p.z > 6.55 && p.z < 8.40 && p.y > 1.12 && p.y < 3.05) {      // the bill on the right wall
            vec2 u = vec2((8.35 - p.z) / 1.72, (p.y - 1.16) / 1.80); float torn = smoothstep(0.0, 0.05, min(min(u.x, 1.0 - u.x), min(u.y, 1.0 - u.y)) - 0.05 * fbm(q * 9.0)); float worn = smoothstep(0.40, 0.58, fbm(q * 4.6 + 8.0) + 0.24 * (vnoise(q * 42.0) - 0.5) - 0.20 * mortar); float rim = step(min(min(u.x, 1.0 - u.x), min(u.y, 1.0 - u.y)), 0.075), ink = stencil(u);
            s.colour = mix(s.colour, mix(vec3(0.014, 0.016, 0.017), vec3(0.62, 0.65, 0.66), max(ink, 0.55 * smoothstep(0.012, 0.020, min(min(u.x, 1.0 - u.x), min(u.y, 1.0 - u.y))) * rim) * mix(0.22, 1.0, worn)) * (0.45 + 0.8 * fbm(q * 13.0)), torn); s.glow = s.colour * torn * vec3(0.060, 0.078, 0.088); s.colour *= mix(1.0, 0.25, torn); s.normal = normalize(mix(s.normal, vec3(-1.0, 0.0, 0.0) + 0.10 * (vec3(0.0, fbm(q * 7.0), fbm(q * 7.0 + 9.0)) - vec3(0.0, 0.47, 0.47)), 0.85 * torn)); }
        if (p.x < 0.0 && !end && p.z > 7.3 && p.z < 10.6 && p.y > 1.0 && p.y < 3.4) { vec2 g_ = vec2((q.x - 7.35) / 1.02, (q.y - 1.50) / 1.55); float n_ = floor(g_.x); g_.x = (fract(g_.x) - 0.5) / 0.40; float wash = (abs(g_.x) < 1.0 && g_.y > 0.0 && g_.y < 1.0 ? max(step(0.42, abs(g_.x)), n_ == 0.0 ? step(0.32, abs(g_.y - 0.5)) : n_ == 1.0 ? step(g_.y, 0.18) : step(abs(g_.x * 0.45 + g_.y - 0.5), 0.16)) : 0.0) * smoothstep(0.26, 0.36, fbm(vec2(q.x * 5.0, q.y * 2.4) + 30.0)) * smoothstep(7.3, 7.5, p.z) * smoothstep(10.6, 10.0, p.z) * smoothstep(3.4, 2.9, p.y + 0.5 * fbm(vec2(q.x * 6.0, 1.0))) * smoothstep(0.8, 1.6, p.y) * smoothstep(0.30, 0.42, fbm(q * vec2(15.0, 9.0))); s.colour = mix(s.colour, vec3(0.21, 0.22, 0.22), 0.8 * wash * (1.0 - 0.6 * mortar)); s.glow = mix(s.glow, s.colour * vec3(0.13, 0.165, 0.185), wash); s.colour *= mix(1.0, 0.35, wash); }
        s.normal = normalize(s.normal + 0.015 * (vec3(vnoise3(p * 85.0), vnoise3(p * 85.0 + 31.0), vnoise3(p * 85.0 + 67.0)) - 0.5));
    } else if (id == GLASS) {      // a lit room behind wet panes: warm below, drawn blinds, rain running over
        vec2 q = p.zy - PANE.zy; vec2 cell = floor(q / PANE_CELL + 0.5); float own = h3(ivec3(ivec2(cell), 41)).x, run_ = 0.6 * vnoise(vec2(q.x * 24.0 + 3.0 * vnoise(q * 5.0), q.y * 2.6)) + 0.4 * vnoise(vec2(q.x * 61.0 + 4.0 * vnoise(q * 9.0), q.y * 7.0)), bead = pow(vnoise(q * 75.0), 3.0), room = 1.9 * exp(-5.4 * length((q - vec2(-0.66, 0.26)) * vec2(1.25, 0.80))) + 0.03 * exp(-pow((q.x + 0.50) / 0.35, 2.0)) + 0.42 * exp(-6.2 * length((q - vec2(0.46, -0.06)) * vec2(1.6, 0.85))) + 0.006;
        float shapes = 0.45 + 0.9 * fbm(q * vec2(2.2, 1.3) + 6.0); s.colour = vec3(0.01); s.rough = 0.2; s.glow = vec3(1.0, 0.68, 0.37) * 1.5 * room * shapes * (0.55 + 0.6 * own) * (0.20 + 1.5 * run_ * run_) * (1.0 + 4.0 * bead); s.soak = 0.0;
    } else if (id == SKIP) {
        bool lid; skip(p, lid); vec3 q = skipSpace(p); float wear = fbm3(p * vec3(5.0, 3.0, 5.0)); s.colour = mix(vec3(0.022, 0.027, 0.029), vec3(0.042, 0.033, 0.026), smoothstep(0.52, 0.66, wear)) * (0.6 + 0.8 * vnoise3(p * 38.0)); s.rough = mix(0.20, 0.38, smoothstep(0.45, 0.60, wear)); s.f0 = lid ? 0.09 : 0.055; s.soak = 0.4; if (!lid) s.glow = s.colour * vec3(0.040, 0.050, 0.056) * (0.4 + 1.2 * smoothstep(0.45, 0.62, vnoise(vec2((q.x - q.z) * 23.0, q.y * 1.3))));
        if (!lid && p.z < 9.0) { bool front = q.z < 0.03; vec2 u = front ? q.xy : vec2(q.z, q.y); vec2 bend_ = u + 0.05 * (vec2(vnoise(u * 4.0), vnoise(u * 4.0 + 9.0)) - 0.5); float line_ = 1.0;
            for (int i = 0; i < 6; ++i) { vec3 r = h3(ivec3(i, front ? 1 : 2, 87)), e = h3(ivec3(i, front ? 3 : 4, 87)); float x0_ = front ? 0.22 : 0.62, dx_ = front ? 0.095 : 0.115; vec2 a = vec2(x0_ + dx_ * (float(i) + 0.4 * r.x), i % 2 == 0 ? (front ? 0.24 : 0.62) + 0.10 * r.y : (front ? 0.62 : 1.06) + 0.10 * r.y), b = vec2(x0_ + dx_ * (float(i + 1) + 0.4 * h3(ivec3(i + 1, front ? 1 : 2, 87)).x), i % 2 == 1 ? (front ? 0.24 : 0.62) + 0.10 * h3(ivec3(i + 1, front ? 1 : 2, 87)).y : (front ? 0.62 : 1.06) + 0.10 * h3(ivec3(i + 1, front ? 1 : 2, 87)).y), c = b - a; line_ = min(line_, length(bend_ - a - c * clamp(dot(bend_ - a, c) / dot(c, c), 0.0, 1.0))); }
            float paint = smoothstep(0.016, 0.010, line_) * smoothstep(0.30, 0.52, fbm(u * 13.0)); s.colour = mix(s.colour, front ? vec3(0.17, 0.018, 0.016) : vec3(0.15, 0.16, 0.16), 0.75 * paint); if (front) s.colour = mix(s.colour, vec3(0.15, 0.155, 0.155), 0.7 * smoothstep(0.075, 0.06, abs(u.x - 1.14)) * smoothstep(0.38, 0.52, fbm(u * vec2(9.0, 16.0)))); s.glow += s.colour * vec3(0.16, 0.19, 0.20) * paint; }
        s.normal = normalize(s.normal + (lid ? 0.04 : 0.08) * (vec3(vnoise3(p * 60.0), vnoise3(p * 60.0 + 31.0), vnoise3(p * 60.0 + 67.0)) - 0.5));
    } else if (id == BAG) { s.colour = vec3(0.0085, 0.009, 0.010); s.rough = 0.13; s.f0 = 0.06; s.soak = 0.0; vec3 g_ = vec3(0.0); for (int i = 0; i < 3; ++i) { float f = i == 0 ? 7.0 : i == 1 ? 15.0 : 31.0, h_ = 0.12 / f; vec3 q = p * f + 0.8 * vnoise3(p * f * 0.5); float o = abs(2.0 * vnoise3(q) - 1.0); g_ += (vec3(abs(2.0 * vnoise3(q + vec3(0.12, 0.0, 0.0)) - 1.0), abs(2.0 * vnoise3(q + vec3(0.0, 0.12, 0.0)) - 1.0), abs(2.0 * vnoise3(q + vec3(0.0, 0.0, 0.12)) - 1.0)) - o) / 0.12 * (i == 0 ? 0.30 : i == 1 ? 0.22 : 0.10); } s.normal = normalize(s.normal - g_ * 1.1);
    } else if (id == IRON) { float wear = fbm3(p * 9.0); s.colour = mix(vec3(0.014), vec3(0.040, 0.022, 0.013), smoothstep(0.50, 0.65, wear)); s.rough = 0.34; s.f0 = 0.07; s.soak = 0.3;
    } else if (id == STEEL) { vec3 a = p - vec3(2.70, 0.0, 7.0); vec2 rim = normalize(a.xz + 1e-5); float wear = fbm3(vec3(rim * 2.4, p.y * 1.7)), run_ = fbm3(vec3(rim * 9.0, p.y * 0.5 + 3.0)); s.colour = mix(vec3(0.007, 0.0075, 0.008), vec3(0.020, 0.013, 0.009), smoothstep(0.50, 0.64, wear)) * (0.5 + 1.0 * vnoise3(p * 46.0)); s.rough = mix(0.15, 0.27, smoothstep(0.42, 0.60, run_)); s.f0 = 0.055; s.soak = 0.4; s.normal = normalize(s.normal + 0.30 * (vec3(vnoise3(p * vec3(70.0, 24.0, 70.0)), 0.5, vnoise3(p * vec3(70.0, 24.0, 70.0) + 31.0)) - 0.5));
        if (p.x < 0.0 && p.z < 20.0) s.colour *= 0.6; vec3 h = p - LAMP[0].at, e = p - LAMP[1].at; if (length(h.xz) < 0.25 && h.y < 0.028) s.glow = vec3(1.0, 0.94, 0.84) * (2.2 + 34.0 * exp(-dot(h.xz, h.xz) / 0.0075)); if (length(e.xz) < 0.25 && e.y < 0.028) s.glow = WHITE * 16.0;
    } else if (id == DOOR) {
        s.colour = vec3(0.030, 0.032, 0.033) * (0.5 + 0.9 * fbm(p.zy * vec2(3.0, 9.0))); s.rough = 0.42; s.f0 = 0.05;
        if (p.z > END) { vec2 q = p.xy - vec2(0.40, 0.0); float left_ = smoothstep(0.03, -0.03, q.x), up_ = smoothstep(0.0, 3.3, q.y); s.colour = vec3(0.10, 0.12, 0.13); s.glow = vec3(0.045, 0.066, 0.078) * mix(0.16, 1.0, left_) * (0.35 + 0.9 * up_) * (0.8 + 0.4 * fbm(q * 5.0)); vec2 w = abs(q - vec2(0.78, 2.70)) - vec2(0.12, 0.20); s.glow += vec3(0.90, 0.62, 0.32) * smoothstep(0.01, -0.01, max(w.x, w.y)); }
    } else if (id == STONE) { s.colour = vec3(0.060, 0.061, 0.062) * (0.4 + 0.9 * fbm3(p * 11.0)); s.rough = 0.45;
    } else {      // the tall house in the rain: a few small windows with somebody still up
        const vec2 LIT_[9] = vec2[9](vec2(-5.50, 17.4), vec2(-2.11, 15.3), vec2(-0.32, 17.0), vec2(-2.11, 12.7), vec2(-0.32, 10.3), vec2(1.27, 14.8), vec2(-5.43, 13.7), vec2(-2.18, 10.4), vec2(-0.32, 7.3)); const float HOW[9] = float[9](1.0, 1.0, 0.8, 0.9, 0.45, 0.20, 0.10, 0.16, 0.40);
        s.colour = vec3(0.020, 0.021, 0.023); s.rough = 0.8; s.glow = vec3(0.0010, 0.0013, 0.0016); for (int i = 0; i < 9; ++i) { vec2 f = p.xy - LIT_[i], w = abs(f) - vec2(0.31, 0.42); s.glow += vec3(1.0, 0.78, 0.50) * 1.1 * HOW[i] * smoothstep(0.03, -0.03, max(w.x, w.y)) * (1.0 - 0.8 * smoothstep(0.07, 0.04, min(abs(f.x), abs(f.y - 0.08)))) * (0.6 + 0.6 * vnoise(f * 5.0 + float(i))); }
    }
    return s;
}
// ---- the air: colourless, nearly black, and white only under a lamp
float cool(vec3 o, vec3 v) { return 0.0; }
vec3 night(vec3 v) { float up = max(v.y, 0.0); vec2 q = v.xy / max(v.z, 0.1) - vec2(0.052, 0.475); return vec3(0.020, 0.032, 0.044) * exp(-dot(q * vec2(6.5, 9.0), q * vec2(6.5, 9.0))) * (0.25 + 1.3 * fbm(q * 16.0 + 3.0)) + mix(vec3(0.0062, 0.0078, 0.0092), vec3(0.0012, 0.0015, 0.0018), smoothstep(0.02, 0.50, up)); }
vec3 sky(vec3 v) { float up = max(v.y, 0.0); return mix(vec3(0.0085, 0.0105, 0.0122), vec3(0.0050, 0.0062, 0.0072), smoothstep(0.0, 0.35, up)); }
vec3 mist(vec3 o, vec3 v, float t) { float far = max(min(t, 90.0) - 5.0, 0.0); return vec3(0.0062, 0.0082, 0.0098) * (1.0 - exp(-0.020 * far - 0.00030 * far * far)); }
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
    for (int i = 0; i < 7; ++i) { if (i == 5) continue; vec3 q = LAMP[i].at - o; float b = dot(q, v), h = sqrt(max(dot(q, q) - b * b, 0.02) + (i == 4 ? 7.0 : 0.0)), low = smoothstep(-0.10, 0.45, LAMP[i].at.y - (o.y + v.y * b)); sum += LIT(i) * LAMP[i].size * LAMP[i].size * PI * (atan((t - b) / h) + atan(b / h)) / h * (0.35 + 2.2 * exp(-2.0 * h * h)) / (1.0 + 0.22 * h * h) * (i == 0 ? mix(0.15, 0.6, low) : i == 1 ? mix(0.30, 1.0, low) : 0.8); }
    return sum * 0.00020 * vec3(0.93, 0.99, 1.03) + (0.75 * mist(o, v, t) + 0.52 * spray(o, v, t)) * vec3(0.72, 0.96, 1.08);
}
vec3 clear(float t) { return vec3(exp(-0.012 * t - 0.014 * max(t - 20.0, 0.0))); }
vec3 farLights(vec3 o, vec3 v, float t) { return vec3(0.0); }
// ---- how each lamp serves each thing here
float shade(float up);
bool hooded(int i) { return i == 0 || i == 1; }
vec2 edgesAt(vec3 p) {      // stone, iron and the skip; bricks only where the wall runs with water
    if (p.x < LEFT + 0.02 || p.x > RIGHT - 0.02 || p.z > STEP - 0.2) return vec2(0.3, 0.10 * smoothstep(0.54, 0.72, vnoise(p.zy * 0.9 + 3.0))); if (p.x < LEFT + 2.3 && p.z > 9.0 && p.y > 3.0) return vec2(p.z < 9.6 ? 1.0 : 0.25, 0.0); if (p.y > 3.5 && p.z > 12.0) return vec2(0.45, 0.0); return vec2(1.0);
}
vec3 litRain(vec3 p, vec3 w) {      // low, at the alley's end; and under each lamp, a shaft from its hood to the ground
    float up = max(w.y, 0.0); vec2 way = w.xz / max(length(w.xz), 1e-3); vec3 sum = vec3(0.052, 0.074, 0.088) * exp(-up * up / 0.014) * exp(-pow((way.x + 0.02) / 0.42, 2.0)) * step(0.0, way.y);
    for (int i = 0; i < 4; ++i) { if (i == 2) continue; vec3 to = LAMP[i].at - p; float far = length(to.xz), off = way.x * to.z - way.y * to.x, ahead = dot(way, to.xz); if (ahead < 0.5) continue;
        float high = p.y + up / max(length(w.xz), 1e-3) * ahead, top = LAMP[i].at.y, wide = 0.20 + 0.10 * max(top - high, 0.0); sum += LIT(i) * LAMP[i].size * LAMP[i].size * (i == 0 ? 0.022 : i == 1 ? 0.045 : 0.30) * exp(-off * off / (wide * wide)) * smoothstep(top + 0.5, top - 1.5, high) * exp(-0.35 * max(top - high, 0.0)); }
    return sum;
}
vec3 beadsAlong(vec3 p) { if (p.x < -1.7 && p.z > 3.8 && p.z < 6.4 && p.y > 1.02) { vec3 q = skipSpace(p); return vec3(0.42 * q.x, 0.0, 0.16 * q.z); } return p; }      // down the lid's ribs
bool seen(int i) { return i == 3; }
vec4 glintAt(int i) { return i == 0 ? vec4(1.64, 0.7, 7.5, 0.17) : i == 1 ? vec4(-0.95, 2.4, 21.6, 0.40) : vec4(LAMP[i].at, 1.0); }      // under the hoods the rain itself is alight, down to the ground
bool isGround(int id) { return id == ROAD; }
float liveWater(int id, vec3 n) { return smoothstep(0.78, 0.93, n.y); }
float wetHere(int id, vec3 p, vec3 n) { return 1.0; }
float glossOf(int id) { return 1.0; }
float throwsAt(int i, int id, vec3 w) { return i == 0 || i == 1 ? mix(0.10, 1.0, smoothstep(-0.05, 0.40, w.y)) : 1.0; }
float startsPast(int id, vec3 p) { return 0.0; }
vec3 lampOn(int i, int id, vec3 p, float far, vec3 add) { if (i == 2 && id == GLASS || i == 4) return vec3(0.0); if (i == 0) add *= vec3(0.70, 0.90, 1.08); if (id == STEEL) add *= i == 0 ? vec3(0.80, 0.70, 0.58) : vec3(0.4); if (id == BRICK) add *= (i == 0 ? 0.34 : 0.5) * (p.x > 0.0 ? 0.45 : 0.42); if (id == DOOR) add *= 0.12; if (id == BAG) add *= i == 0 ? 1.6 : i == 1 ? 1.0 : 0.16; return add / (1.0 + 0.9 * max(add.x, max(add.y, add.z))); }
"""

ALLEY_GLSL = NUMBERS_GLSL + _PLACE + MARCH_GLSL + _STUFF + LIGHT_GLSL


def of_alley(text: str) -> str:
    """One of the program's texts, told of the alley instead of the corner; one that knows no place stays as it is."""
    return text.replace(STREET_GLSL, ALLEY_GLSL)


__all__ = ["AIM", "ALLEY_GLSL", "EYE", "of_alley"]
