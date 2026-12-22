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
const float ROOF = 27.0, KERB_H = 0.0, KERB_W = 0.0;
const mat2 TURN = mat2(1.0, 0.0, 0.0, 1.0);
const int ROAD = 1, SLAB = 2, KERB = 3, IRON = 4, STEEL = 5, BRICK = 6, HOUSE = 7, GLASS = 8, SKIP = 9, BAG = 10, DOOR = 11, STONE = 12;
struct Lamp { vec3 at; float size; vec3 light; };   // light: power over the ball's own disc
const int LAMPS = 8;
const vec3 WHITE = vec3(0.86, 0.95, 1.0), WARM = vec3(1.0, 0.56, 0.21), COOL = vec3(0.42, 0.72, 1.0);
#ifndef SPRAY_CLOCK
#define SPRAY_CLOCK 0.0
#endif
#ifndef LIT
#define LIT(i) LAMP[i].light
#endif
const Lamp LAMP[LAMPS] = Lamp[LAMPS](      // the lamp on the post, the one at the end; the window; the doorway; the glow behind the houses; fills
    Lamp(vec3(1.57, 4.16, 7.0), 0.13, WHITE * 620.0),
    Lamp(vec3(-1.10, 4.72, 21.6), 0.13, WHITE * 900.0),
    Lamp(vec3(-3.55, 3.1, 6.1), 0.30, WARM * 5.0),
    Lamp(vec3(-0.05, 3.05, 23.9), 0.11, COOL * 150.0),
    Lamp(vec3(3.0, 15.0, 34.0), 0.50, WHITE * 60.0),
    Lamp(vec3(1.4, 5.2, -3.2), 0.30, WHITE * 26.0),
    Lamp(vec3(1.02, 2.75, 23.9), 0.07, COOL * 60.0),
    Lamp(vec3(-1.0, 6.5, 1.5), 0.30, WHITE * 10.0));
vec2 pavement(vec2 p) { return vec2(9.0, 0.0); }      // nothing but road
const vec2 SETT = vec2(0.62, 0.88);
vec2 settAt(vec2 p) { return p / SETT; }
float roadHeight(vec2 p, float edge) { return 0.0; }
const float LEFT = -4.1, LEFT_FAR = -2.2, STEP = 16.0, RIGHT = 3.95, END = 24.5;
// Bricks in stretcher bond: how far in the mortar lies here (0..1), and which brick.
vec2 bond(vec2 q, out ivec2 which) { vec2 u = q / vec2(0.225, 0.075); float row = floor(u.y); u.x += 0.5 * mod(row, 2.0) + 0.06 * (h3(ivec3(int(row), 4, 61)).x - 0.5); which = ivec2(int(floor(u.x)), int(row)); return (0.5 - abs(fract(u) - 0.5)) * vec2(0.225, 0.075); }
float bricks(vec2 q) {      // how far this wall stands back from its plane
    if (gCoarse) return 0.004; ivec2 which; vec2 b = bond(q + 0.004 * (vec2(vnoise(q * 19.0), vnoise(q * 19.0 + 40.0)) - 0.5), which); vec3 own = h3(ivec3(which, 62)); float edge = min(b.x, b.y);
    return 0.011 * smoothstep(0.0085, 0.0030, edge + 0.004 * (vnoise(q * 70.0) - 0.5)) + 0.006 * own.x * own.x + 0.0045 * vnoise(q * 95.0) + 0.020 * smoothstep(0.62, 0.78, vnoise(q * 3.1 + 9.0) * 0.6 + 0.4 * own.y);
}
// The skip: along its front, up, and from its front to the wall behind.
const vec2 SKIP_AT = vec2(-2.53, 4.60), SKIP_WAY = vec2(0.469, 0.883);
vec3 skipSpace(vec3 p) { vec2 q = p.xz - SKIP_AT; return vec3(dot(q, SKIP_WAY), p.y, dot(q, vec2(-SKIP_WAY.y, SKIP_WAY.x))); }
float lidAt(float back) { return 1.06 + 0.41 * back; }
float skip(vec3 p, out bool lid) {
    vec3 q = skipSpace(p) - vec3(0.72, 0.0, 0.86); lid = false; float round_ = length(max(abs(q.xz) - vec2(0.90, 1.05), 0.0)); if (round_ > 0.6) return round_ - 0.1;
    float top = lidAt(q.z + 0.86), slope = 0.925; vec2 side = abs(q.xz) - vec2(0.72, 0.86); float dent = gCoarse ? 0.0 : 0.012 * vnoise3(p * 2.7);
    float body = max(max(side.x, side.y) + dent, max((q.y - top + 0.03) * slope, 0.10 - q.y));
    float rail = max(abs(q.y - 0.86) - 0.028, max(side.x, side.y) - 0.035); rail = min(rail, max(abs(q.y - 0.14) - 0.035, max(side.x, side.y) - 0.022)); body = min(body, max(rail, -0.02 - max(side.x, side.y)));
    if (!gCoarse) body = min(body, max(abs(abs(q.x) - 0.66) - 0.030, max(max(side.x, side.y) - 0.026, max(0.14 - q.y, (q.y - top + 0.04) * slope))));
    float along = abs(fract(q.x / 0.105) - 0.5) * 0.105, rib = gCoarse ? 0.010 : 0.022 * smoothstep(0.036, 0.018, along);
    float cover = max(max(abs(q.x) - 0.77, abs(q.z) - 0.91), abs((q.y - top - 0.010) * slope - 0.5 * rib) - 0.014 - 0.5 * rib);
    if (cover < body) { lid = true; return cover; } return body;
}
float bag(vec3 p, vec3 at, float wide, float high, float serial) {      // plastic drawn together at a knot, creased from there down
    vec3 q = p - at; float near = length(q) - 1.6 * wide; if (near > 0.3) return near; float up = clamp(q.y / high, 0.0, 1.3), th = atan(q.z, q.x);
    float girth = wide * (up < 1.0 ? sqrt(max(1.0 - pow(up, 2.6), 0.0)) * mix(1.0, 0.86, up) : 0.0); girth = max(girth, 0.055 * smoothstep(1.22, 1.02, up));
    if (!gCoarse) girth *= 1.0 + mix(0.05, 0.22, up) * (vnoise(vec2(th * 3.8, serial + 1.4 * up)) - 0.5) + 0.10 * (vnoise(vec2(th * 9.0 + 3.0 * up, serial + 4.0 * up)) - 0.5) + 0.12 * (vnoise3(q * 5.0 / wide + serial) - 0.5);
    return max((length(q.xz) - girth) * 0.55, q.y - 1.22 * high) ;
}
float bar(vec2 p, float r) { return length(p) - r; }
// The fire escape on the left wall: two landings of open grating with rails, the stairs between, what carries them.
float escape(vec3 p) {
    vec3 c = p - vec3(-3.28, 6.3, 12.4); float near = box(c, vec3(1.05, 3.6, 3.4), 0.0); if (near > 0.5) return near;
    float d = 1e3, out_ = p.x - LEFT;      // from the wall outwards, 0 .. 1.65
    for (int i = 0; i < 2; ++i) {
        float high = i == 0 ? 6.10 : 3.95, z0 = 9.7, z1 = i == 0 ? 15.0 : 12.0; vec3 q = vec3(p.x - LEFT - 0.82, p.y - high, p.z - 0.5 * (z0 + z1)), b = vec3(0.82, 0.05, 0.5 * (z1 - z0));
        float plate = box(q, b, 0.0); if (!gCoarse) { float hole = max(0.013 - abs(fract(q.x / 0.075) - 0.5) * 0.075, 0.016 - abs(fract(q.z / 0.24) - 0.5) * 0.24); vec2 rim = b.xz - abs(q.xz) - 0.05; plate = max(plate, min(-max(0.026 - abs(fract(q.x / 0.075) - 0.5) * 0.075, 0.0) + 0.013, min(rim.x, rim.y) > 0.0 && plate < 0.02 ? 0.012 - abs(abs(fract(q.x / 0.075) - 0.5) * 0.075 - 0.0375) : -1.0)); }
        d = min(d, plate);
        vec2 r = vec2(abs(q.z) - b.z + 0.02, q.x - b.x + 0.02); float edge = min(max(abs(r.y), abs(q.z) - b.z), max(abs(r.x), max(q.x - b.x, -q.x - b.x)));      // where the rail runs, seen from above
        float up = q.y; float rails = min(length(vec2(edge, up - 1.02)) - 0.022, length(vec2(edge, up - 0.52)) - 0.014);
        float every = min(length(vec2(r.y, (fract(q.z / 0.145 + 0.5) - 0.5) * 0.145)), length(vec2(r.x, (fract(q.x / 0.145 + 0.5) - 0.5) * 0.145))); float post = max(every - 0.0085, max(abs(up - 0.52) - 0.52, max(abs(q.x) - b.x - 0.02, abs(q.z) - b.z - 0.02))); rails = min(rails, post);
        d = min(d, max(rails, -up));
        for (int k = 0; k < 2; ++k) { float z = k == 0 ? z0 + 0.25 : z1 - 0.25; d = min(d, capsule(p, vec3(LEFT + 1.55, high - 0.06, z), vec3(LEFT, high - 1.15, z), 0.028)); d = min(d, capsule(p, vec3(LEFT, high - 0.09, z), vec3(LEFT + 1.62, high - 0.09, z), 0.034)); }
    }
    vec3 a = vec3(0.0, 3.95, 11.7), e = vec3(0.0, 6.10, 14.3); vec2 way = normalize(e.zy - a.zy), s = p.zy - a.zy; float along = dot(s, way), over = dot(s, vec2(-way.y, way.x)), whole = length(e.zy - a.zy);      // stairs
    for (int k = 0; k < 2; ++k) { float x = LEFT + (k == 0 ? 0.62 : 1.40); d = min(d, max(max(abs(p.x - x) - 0.014, abs(over) - 0.085), max(-along, along - whole))); d = min(d, max(length(vec2(p.x - x, over - 0.80)) - 0.018, max(-along, along - whole))); }
    float tread = (fract(along / 0.30) - 0.5) * 0.30; d = min(d, max(max(abs(p.x - LEFT - 1.01) - 0.38, abs(tread * way.y + over * way.x) - 0.014), max(abs(tread * way.x - over * way.y) - 0.10, max(-along, along - whole))));
    for (int k = 0; k < 2; ++k) d = min(d, max(length(vec2(p.x - LEFT - (k == 0 ? 0.55 : 1.0), p.z - 14.75)) - 0.022, abs(p.y - 8.0) - 1.9)); d = min(d, max(length(vec2(p.z - 14.75, (fract(p.y / 0.30) - 0.5) * 0.30)) - 0.014, max(abs(p.x - LEFT - 0.775) - 0.225, abs(p.y - 8.0) - 1.9)));
    return d;
}
const vec3 PANE = vec3(LEFT, 3.32, 6.12); const vec2 PANE_HALF = vec2(0.98, 1.34);      // the barred window: its middle, half its width and height
float cable(vec3 p, vec3 a, vec3 b, float sag, float r) { float t = clamp((p.x - a.x) / (b.x - a.x), 0.0, 1.0); vec3 q = mix(a, b, t); q.y -= 4.0 * sag * t * (1.0 - t); vec3 way = (b - a) / (b.x - a.x); return length(p - q) / length(vec3(way)) - r; }
float mapAlley(vec3 p, out int id) {
    id = ROAD; float d = p.y, one;
    if (p.x < LEFT + 0.4 && p.z < STEP + 0.3) {      // the left wall, its window, a door further on, a downpipe
        one = p.x - LEFT + bricks(p.zy); vec2 w = abs(p.zy - PANE.zy) - PANE_HALF; float hole = max(max(w.x, w.y), LEFT - 0.17 - p.x);
        float frame = max(max(w.x, w.y) - 0.001, LEFT - 0.17 - p.x);
        vec2 door_ = abs(p.zy - vec2(13.6, 1.30)) - vec2(0.62, 1.32); one = max(one, -max(max(w.x, w.y), LEFT - 0.30 - p.x)); one = max(one, -max(max(door_.x, door_.y), LEFT - 0.24 - p.x)); one = max(one, p.z - STEP);
        if (one < d) { d = one; id = BRICK; }
        one = max(max(w.x, w.y), abs(p.x - LEFT + 0.21) - 0.02); if (one < d) { d = one; id = GLASS; }
        { vec2 q = p.zy - PANE.zy; vec2 cell = vec2(0.2178, 0.268), g = (abs(fract(q / cell + 0.5) - 0.5)) * cell; float grid = min(g.x, g.y) - 0.011; grid = min(grid, min(abs(q.x) - 0.034, abs(q.y - 0.02) - 0.042)); grid = min(grid, -max(w.x, w.y) - 0.05); one = max(max(grid, max(w.x, w.y)), abs(p.x - LEFT + 0.175) - 0.022); if (one < d) { d = one; id = IRON; }
            one = max(length(vec2(p.x - LEFT + 0.045, (fract(q.x / 0.163) - 0.5) * 0.163)) - 0.0105, w.y); one = min(one, max(length(vec2(p.x - LEFT + 0.045, (fract(q.y / 0.67 + 0.5) - 0.5) * 0.67)) - 0.015, w.x)); if (one < d) { d = one; id = IRON; } }
        one = box(p - vec3(LEFT + 0.03, PANE.y - PANE_HALF.y - 0.05, PANE.z), vec3(0.09, 0.05, PANE_HALF.x + 0.10), 0.01) + (gCoarse ? 0.0 : 0.010 * vnoise3(p * 17.0)); if (one < d) { d = one; id = STONE; }
        one = box(p - vec3(LEFT + 0.01, PANE.y + PANE_HALF.y + 0.11, PANE.z), vec3(0.05, 0.11, PANE_HALF.x + 0.16), 0.01); if (one < d) { d = one; id = STONE; }
        one = max(door_.x, door_.y); one = max(one, abs(p.x - LEFT + 0.25) - 0.03); if (one < d) { d = one; id = DOOR; }
    } else d = min(d, max(p.x - LEFT, p.z < STEP ? 0.05 : 0.0) + (p.z < STEP ? 0.0 : 1e3));
    if (p.z > STEP - 0.6) { one = max(p.x - LEFT_FAR + bricks(p.zy), STEP - p.z + bricks(p.xy)); one = max(one, p.y - 19.0); { vec2 g = vec2(fract((p.z - 16.4) / 2.7) - 0.5, fract((p.y - 1.5) / 3.1) - 0.5) * vec2(2.7, 3.1); one = max(one, -max(max(abs(g.x) - 0.55, abs(g.y) - 0.85), LEFT_FAR - 0.16 - p.x)); } if (one < d) { d = one; id = BRICK; } }
    else d = min(d, max(STEP - p.z, 0.05));
    {      // the right wall: a shuttered bay, a lintel
        one = RIGHT - p.x + bricks(p.zy); vec2 bay = abs(p.zy - vec2(12.6, 1.5)) - vec2(1.7, 1.7); one = max(one, -max(max(bay.x, bay.y), p.x - RIGHT - 0.28)); one = max(one, p.y - (p.z > 14.8 ? 7.5 : 19.0)); if (p.z > 14.0 && p.z < 15.5) one *= 0.7;
        if (one < d) { d = one; id = BRICK; } if (p.z > 9.0 && p.z < 16.0 && p.x > 3.0) { one = max(max(bay.x, bay.y), RIGHT + 0.20 - p.x - 0.012 * abs(sin(p.y * 34.0))); if (one < d) { d = one; id = DOOR; } one = box(p - vec3(RIGHT, 3.32, 12.6), vec3(0.10, 0.12, 1.95), 0.01); if (one < d) { d = one; id = STONE; } }
    }
    bool lid; one = skip(p, lid); if (one < d) { d = one; id = SKIP; }
    one = bag(p, vec3(-2.62, 0.0, 3.86), 0.50, 0.60, 3.0); if (p.z > 9.0) { one = min(one, bag(p, vec3(-3.2, 0.0, 11.4), 0.55, 0.62, 11.0)); one = min(one, bag(p, vec3(-2.75, 0.0, 12.1), 0.42, 0.46, 17.0)); } if (one < d) { d = one; id = BAG; }
    {      // the post, its bands, its arm and the hood
        vec2 q = p.xz - vec2(2.80, 7.0); float r = length(q); if (r < 1.9) { float wide = 0.232; const float BAND[7] = float[7](0.61, 1.49, 1.69, 3.02, 4.10, 4.56, 6.30); for (int i = 0; i < 7; ++i) wide += 0.026 * smoothstep(0.045, 0.030, abs(p.y - BAND[i])); wide += 0.05 * smoothstep(0.26, 0.02, p.y); one = (r - wide) * 0.8; if (!gCoarse) one += 0.003 * vnoise3(p * 26.0);
            one = min(one, capsule(p, vec3(2.80, 4.10, 7.0), vec3(2.35, 4.42, 7.0), 0.026)); one = min(one, capsule(p, vec3(2.35, 4.42, 7.0), vec3(1.62, 4.36, 7.0), 0.026)); vec3 h = p - vec3(1.57, 4.19, 7.0); float hood = max(length(h * vec3(1.0, 1.75, 1.0)) - 0.27, -h.y); hood = max(hood * 0.6, -(length((h + vec3(0.0, 0.03, 0.0)) * vec3(1.0, 1.9, 1.0)) - 0.24) * 0.6); one = min(one, hood); one = min(one, capsule(p, vec3(1.57, 4.33, 7.0), vec3(1.57, 4.41, 7.0), 0.035)); if (one < d) { d = one; id = STEEL; } } else { one = r - 1.8; d = min(d, max(one, 0.05)); }
    }
    if (p.x < LEFT + 2.6 && p.z > 8.0 && p.z < 17.0 && p.y > 2.0) { one = escape(p); if (one < d) { d = one; id = IRON; } } else d = min(d, max(max(max(p.x - LEFT - 2.0, 8.6 - p.z), max(p.z - 16.4, 2.6 - p.y)), 0.05));
    if (p.y > 2.4 && p.y < 6.5 && p.z > 6.0 && p.z < 16.0) { one = cable(p, vec3(-2.5, 5.3, 14.6), vec3(2.7, 4.75, 7.2), 1.15, 0.017); one = min(one, cable(p, vec3(-2.5, 5.05, 14.6), vec3(2.7, 4.60, 7.2), 1.25, 0.013)); one = min(one, cable(p, vec3(-4.0, 6.4, 15.4), vec3(3.9, 5.2, 13.0), 0.85, 0.013)); if (one < d) { d = one * 0.9; id = IRON; } }
    if (p.z > 19.0) {      // the end: a wall, the way in, a lamp on its bracket, a bin; a tall house behind
        vec3 q = p - vec3(0.35, 0.0, END); one = -q.z + bricks(p.xy); vec2 in_ = abs(vec2(q.x, q.y - 1.7)) - vec2(0.95, 1.72); one = max(one, -max(max(in_.x, in_.y), q.z - 0.7)); one = max(one, p.y - 6.4); if (one < d) { d = one; id = BRICK; }
        one = max(max(in_.x, in_.y), 0.55 - q.z + (abs(q.x) < 0.02 ? 0.03 : 0.0)); if (one < d && one > -0.4) { d = one; id = DOOR; } one = box(q - vec3(0.0, 3.55, -0.12), vec3(1.15, 0.12, 0.30), 0.01); if (one < d) { d = one; id = STONE; }
        one = capsule(p, vec3(LEFT_FAR, 4.95, 21.6), vec3(-1.15, 4.90, 21.6), 0.03); vec3 h = p - vec3(-1.10, 4.75, 21.6); one = min(one, max(length(h * vec3(1.0, 1.7, 1.0)) - 0.27, -h.y) * 0.6); if (one < d) { d = one; id = STEEL; }
        one = box(p - vec3(-1.65, 0.55, 20.2), vec3(0.32, 0.55, 0.32), 0.05); if (one < d) { d = one; id = SKIP; }
        if (p.z > 30.0) { q = p - vec3(-2.0, 0.0, 44.0); one = max(-q.z, q.y - 24.0); one = max(one, abs(q.x) - 13.0); if (one < d) { d = one; id = HOUSE; } } else d = min(d, 44.0 - p.z);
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
        bool end = p.z > END - 0.1 || abs(p.z - STEP) < 0.06 && p.x < LEFT_FAR; vec2 q = end ? p.xy : p.zy; ivec2 which; vec2 b = bond(q, which); vec3 own = h3(ivec3(which, 63)); float mortar = smoothstep(0.0085, 0.0040, min(b.x, b.y)), soot = fbm(q * vec2(0.9, 0.5) + 4.0), run_ = fbm(vec2(q.x * 7.0, q.y * 0.45) + 11.0);
        s.colour = mix(vec3(0.040, 0.034, 0.031), vec3(0.062, 0.047, 0.040), own.x) * (0.45 + 0.9 * own.y) * (0.5 + 0.9 * vnoise(q * 60.0)); s.colour = mix(s.colour, vec3(0.052, 0.053, 0.053), 0.75 * mortar); s.colour *= mix(1.15, 0.40, smoothstep(0.35, 0.62, soot)) * mix(1.0, 0.6, smoothstep(0.48, 0.62, run_));
        s.rough = mix(0.55, 0.36, smoothstep(0.42, 0.62, run_)); s.f0 = 0.045; s.soak = 0.8;
        if (p.x > 0.0 && !end && p.z > 6.15 && p.z < 7.95 && p.y > 1.12 && p.y < 2.95) {      // the bill on the right wall
            vec2 u = vec2((7.90 - p.z) / 1.70, (p.y - 1.15) / 1.76); float torn = smoothstep(0.0, 0.05, min(min(u.x, 1.0 - u.x), min(u.y, 1.0 - u.y)) - 0.05 * fbm(q * 9.0)); float worn = smoothstep(0.40, 0.58, fbm(q * 4.6 + 8.0) + 0.24 * (vnoise(q * 42.0) - 0.5) - 0.20 * mortar); float rim = step(min(min(u.x, 1.0 - u.x), min(u.y, 1.0 - u.y)), 0.075), ink = stencil(u);
            s.colour = mix(s.colour, mix(vec3(0.030, 0.031, 0.032), vec3(0.30, 0.31, 0.31), max(ink, 0.8 * rim)) * (0.55 + 0.6 * fbm(q * 13.0)), torn * mix(0.35, 1.0, worn)); }
        if (p.x < 0.0 && !end && p.z > 7.6 && p.z < 9.6 && p.y > 0.8 && p.y < 3.4) { float wash = smoothstep(0.50, 0.60, fbm(vec2(q.x * 3.1, q.y * 1.1) + 30.0)) * smoothstep(7.6, 7.9, p.z) * smoothstep(9.6, 9.2, p.z) * smoothstep(3.4, 2.9, p.y + 0.5 * fbm(vec2(q.x * 6.0, 1.0))) * smoothstep(0.8, 1.6, p.y) * smoothstep(0.36, 0.60, fbm(q * vec2(17.0, 6.0))); s.colour = mix(s.colour, vec3(0.21, 0.22, 0.22), 0.8 * wash * (1.0 - 0.6 * mortar)); }
        s.normal = normalize(s.normal + 0.10 * (vec3(vnoise3(p * 85.0), vnoise3(p * 85.0 + 31.0), vnoise3(p * 85.0 + 67.0)) - 0.5));
    } else if (id == GLASS) {      // a lit room behind wet panes: warm below, drawn blinds, rain running over
        vec2 q = p.zy - PANE.zy; vec2 cell = floor(q / vec2(0.2178, 0.268) + 0.5); float own = h3(ivec3(ivec2(cell), 41)).x, run_ = vnoise(vec2(q.x * 60.0 + 2.0 * vnoise(q * 9.0), q.y * 5.0)), bead = pow(vnoise(q * 75.0), 3.0), room = smoothstep(1.0, -0.9, q.x + 0.25 * sin(q.y * 2.0)) * (0.35 + 0.65 * smoothstep(1.35, -0.3, q.y)) + 0.10;
        float shapes = 0.45 + 0.9 * fbm(q * vec2(2.2, 1.3) + 6.0); s.colour = vec3(0.01); s.rough = 0.2; s.glow = vec3(1.0, 0.60, 0.24) * 0.50 * room * shapes * (0.55 + 0.6 * own) * (0.55 + 0.9 * run_) * (1.0 + 2.4 * bead); s.soak = 0.0;
    } else if (id == SKIP) {
        bool lid; skip(p, lid); vec3 q = skipSpace(p); float wear = fbm3(p * vec3(5.0, 3.0, 5.0)); s.colour = mix(vec3(0.016, 0.020, 0.021), vec3(0.045, 0.030, 0.020), smoothstep(0.52, 0.66, wear)) * (0.6 + 0.8 * vnoise3(p * 38.0)); s.rough = mix(0.26, 0.45, smoothstep(0.45, 0.60, wear)); s.f0 = lid ? 0.09 : 0.055; s.soak = 0.4;
        if (!lid && p.z < 9.0) { bool front = q.z < 0.03; vec2 u = front ? q.xy : vec2(q.z, q.y); vec2 bend_ = u + 0.05 * (vec2(vnoise(u * 4.0), vnoise(u * 4.0 + 9.0)) - 0.5); float line_ = 1.0;
            for (int i = 0; i < 6; ++i) { vec3 r = h3(ivec3(i, front ? 1 : 2, 87)), e = h3(ivec3(i, front ? 3 : 4, 87)); vec2 a = vec2(front ? 0.20 + 0.12 * float(i) : 0.40 + 0.13 * float(i), 0.40 + 0.35 * r.x), b = a + vec2(0.10 * (r.y - 0.2), (i % 2 == 0 ? 0.26 : -0.26) * (0.6 + 0.6 * r.z)), c = b - a; line_ = min(line_, length(bend_ - a - c * clamp(dot(bend_ - a, c) / dot(c, c), 0.0, 1.0))); }
            float paint = smoothstep(0.016, 0.010, line_) * smoothstep(0.30, 0.52, fbm(u * 13.0)); s.colour = mix(s.colour, front ? vec3(0.17, 0.018, 0.016) : vec3(0.15, 0.16, 0.16), 0.75 * paint); }
        s.normal = normalize(s.normal + (lid ? 0.16 : 0.08) * (vec3(vnoise3(p * 60.0), vnoise3(p * 60.0 + 31.0), vnoise3(p * 60.0 + 67.0)) - 0.5));
    } else if (id == BAG) { s.colour = vec3(0.0085, 0.009, 0.010); s.rough = 0.22; s.f0 = 0.06; s.soak = 0.0; s.normal = normalize(s.normal + 0.22 * (vec3(vnoise3(p * 21.0), vnoise3(p * 21.0 + 31.0), vnoise3(p * 21.0 + 67.0)) - 0.5));
    } else if (id == IRON) { float wear = fbm3(p * 9.0); s.colour = mix(vec3(0.014), vec3(0.040, 0.022, 0.013), smoothstep(0.50, 0.65, wear)); s.rough = 0.34; s.f0 = 0.07; s.soak = 0.3;
    } else if (id == STEEL) { vec3 a = p - vec3(2.80, 0.0, 7.0); vec2 rim = normalize(a.xz + 1e-5); float wear = fbm3(vec3(rim * 2.4, p.y * 1.7)), run_ = fbm3(vec3(rim * 9.0, p.y * 0.5 + 3.0)); s.colour = mix(vec3(0.030, 0.031, 0.031), vec3(0.052, 0.036, 0.025), smoothstep(0.50, 0.64, wear)) * (0.5 + 1.0 * vnoise3(p * 46.0)); s.rough = mix(0.30, 0.46, smoothstep(0.42, 0.60, run_)); s.f0 = 0.07; s.soak = 0.4; s.normal = normalize(s.normal + 0.22 * (vec3(vnoise3(p * vec3(70.0, 24.0, 70.0)), 0.5, vnoise3(p * vec3(70.0, 24.0, 70.0) + 31.0)) - 0.5));
        vec3 h = p - LAMP[0].at, e = p - LAMP[1].at; if (length(h.xz) < 0.24 && h.y < 0.06 || length(e.xz) < 0.25 && e.y < 0.05) s.glow = WHITE * 3.0;
    } else if (id == DOOR) {
        s.colour = vec3(0.030, 0.032, 0.033) * (0.5 + 0.9 * fbm(p.zy * vec2(3.0, 9.0))); s.rough = 0.42; s.f0 = 0.05;
        if (p.z > END) { vec2 q = p.xy - vec2(0.35, 0.0); float left_ = smoothstep(0.03, -0.03, q.x), up_ = smoothstep(0.0, 3.3, q.y); s.colour = vec3(0.10, 0.12, 0.13); s.glow = vec3(0.045, 0.066, 0.078) * mix(0.16, 1.0, left_) * (0.35 + 0.9 * up_) * (0.8 + 0.4 * fbm(q * 5.0)); vec2 w = abs(q - vec2(0.70, 2.55)) - vec2(0.09, 0.17); s.glow += vec3(0.90, 0.62, 0.32) * smoothstep(0.01, -0.01, max(w.x, w.y)); }
    } else if (id == STONE) { s.colour = vec3(0.060, 0.061, 0.062) * (0.4 + 0.9 * fbm3(p * 11.0)); s.rough = 0.45;
    } else {      // the tall house in the rain: a few small windows with somebody still up
        vec2 u = vec2(p.x + 1.0, p.y - 1.2) / vec2(2.1, 2.75), f = (fract(u) - 0.5) * vec2(2.1, 2.75); ivec2 c = ivec2(floor(u)); vec3 own = h3(ivec3(c, 53)); vec2 w = abs(f) - vec2(0.36, 0.52); float pane = smoothstep(0.03, -0.03, max(w.x, w.y)) * (1.0 - smoothstep(0.05, 0.03, min(abs(f.x), abs(f.y - 0.1))));
        s.colour = vec3(0.020, 0.021, 0.023); s.rough = 0.8; if (own.x < 0.30) s.glow = mix(vec3(1.0, 0.66, 0.34), vec3(0.85, 0.80, 0.66), own.y) * (0.35 + 1.0 * own.z) * pane; s.glow += vec3(0.0010, 0.0013, 0.0016);
    }
    return s;
}
// ---- the air: colourless, nearly black, and white only under a lamp
float cool(vec3 o, vec3 v) { return 0.0; }
vec3 night(vec3 v) { float up = max(v.y, 0.0); return mix(vec3(0.0062, 0.0078, 0.0092), vec3(0.0012, 0.0015, 0.0018), smoothstep(0.02, 0.50, up)); }
vec3 sky(vec3 v) { float up = max(v.y, 0.0); return mix(vec3(0.0085, 0.0105, 0.0122), vec3(0.0050, 0.0062, 0.0072), smoothstep(0.0, 0.35, up)); }
vec3 mist(vec3 o, vec3 v, float t) { float far = max(min(t, 90.0) - 5.0, 0.0); return vec3(0.0062, 0.0082, 0.0098) * (1.0 - exp(-0.020 * far - 0.00030 * far * far)); }
vec3 ground(vec3 o, vec3 v, float t) { return vec3(0.0); }
vec3 spray(vec3 o, vec3 v, float t) {      // the far half of the alley stands in lit spray
    float far = min(t, 45.0); if (far < 7.0) return vec3(0.0); vec3 sum = vec3(0.0); float dt = (far - 7.0) / 5.0;
    for (int i = 0; i < 5; ++i) { vec3 p = o + v * (7.0 + dt * (float(i) + 0.6)); float high = max(p.y, 0.0), thick = 0.25 + exp(-0.45 * high); vec2 q = p.xz * 0.21 + vec2(0.05, 0.03) * SPRAY_CLOCK; thick *= 0.35 + 1.3 * smoothstep(0.25, 0.80, 0.62 * vnoise3(vec3(q, 0.30 * high + 0.05 * SPRAY_CLOCK)) + 0.38 * vnoise3(vec3(q * 2.7 + 5.0, 0.8 * high)));
        vec3 light = vec3(0.0024, 0.0032, 0.0038); for (int k = 0; k < 5; ++k) { if (k == 2) continue; vec3 to = LAMP[k].at - p; float d2 = dot(to, to) + 2.0; light += LIT(k) * LAMP[k].size * LAMP[k].size * 0.040 / d2; } sum += light * thick * (1.0 - exp(-0.075 * dt)); }
    return sum;
}
vec3 banks(vec3 o, vec3 v, float t) { return vec3(0.0); }
vec3 air(vec3 o, vec3 v, float t) {
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 7; ++i) { if (i == 5) continue; vec3 q = LAMP[i].at - o; float b = dot(q, v), h = sqrt(max(dot(q, q) - b * b, 0.02)), low = smoothstep(-0.10, 0.45, LAMP[i].at.y - (o.y + v.y * b)); sum += LIT(i) * LAMP[i].size * LAMP[i].size * PI * (atan((t - b) / h) + atan(b / h)) / h * (0.35 + 2.2 * exp(-2.0 * h * h)) / (1.0 + 0.22 * h * h) * (i == 0 || i == 1 ? mix(0.30, 1.0, low) : 0.8); }
    return sum * 0.00030 + mist(o, v, t) + spray(o, v, t);
}
vec3 clear(float t) { return vec3(exp(-0.012 * t - 0.014 * max(t - 20.0, 0.0))); }
vec3 farLights(vec3 o, vec3 v, float t) { return vec3(0.0); }
// ---- how each lamp serves each thing here
float shade(float up);
bool hooded(int i) { return i == 0 || i == 1; }
bool isGround(int id) { return id == ROAD; }
float liveWater(int id, vec3 n) { return smoothstep(0.78, 0.93, n.y); }
float wetHere(int id, vec3 p, vec3 n) { return 1.0; }
float glossOf(int id) { return 1.0; }
float throwsAt(int i, int id, vec3 w) { return i == 0 || i == 1 ? mix(0.10, 1.0, smoothstep(-0.05, 0.40, w.y)) : 1.0; }
float startsPast(int id, vec3 p) { return 0.0; }
vec3 lampOn(int i, int id, vec3 p, float far, vec3 add) { return i == 2 && id == GLASS ? vec3(0.0) : add; }
"""

ALLEY_GLSL = NUMBERS_GLSL + _PLACE + MARCH_GLSL + _STUFF + LIGHT_GLSL


def of_alley(text: str) -> str:
    """One of the program's texts, told of the alley instead of the corner; one that knows no place stays as it is."""
    return text.replace(STREET_GLSL, ALLEY_GLSL)


__all__ = ["AIM", "ALLEY_GLSL", "EYE", "of_alley"]
