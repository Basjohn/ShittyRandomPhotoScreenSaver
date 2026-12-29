"""Somebody in the lit window of Concrete Rain (step 6f of ``Docs/Tasks/Design/Concrete_Rain.md``): only a shadow on the glass, drawn
every frame over the kept street. A street says where its window hangs (``atWindow``, ``WINDOW_HALF``, ``REVEAL``: how deep in the wall), where each figure
stands in it (``FIGURE``) and how much of the rock it takes there (``ROCKS``); a figure is one distance in its own metres, so a new one is a function here
(or only an outline, as the human is), a place in each street and a name."""
from __future__ import annotations

#: The setting's choices in the order of ``FIGURE``; the first draws nothing.
SILHOUETTES = ("None", "Human", "SBR")
#: Somebody seen from the street, from between the feet, metres right and up: the weight on the left leg, that hip out and its
#: shoulder low, the hand in the coat's pocket; the head turned a little to the right and down. Clockwise from the crown.
HUMAN = (
    (0.012, 1.786), (0.054, 1.774), (0.084, 1.742), (0.094, 1.698), (0.097, 1.668), (0.107, 1.641), (0.100, 1.628), (0.100, 1.602), (0.088, 1.574), (0.062, 1.556),
    (0.050, 1.534), (0.058, 1.506), (0.076, 1.482), (0.128, 1.458), (0.182, 1.430), (0.214, 1.388), (0.228, 1.310), (0.236, 1.210), (0.246, 1.110), (0.258, 1.010),
    (0.262, 0.930), (0.274, 0.876), (0.270, 0.820), (0.252, 0.786), (0.232, 0.792), (0.220, 0.846), (0.214, 0.920), (0.202, 1.020), (0.186, 1.120), (0.172, 1.200),
    (0.163, 1.120), (0.161, 1.040), (0.170, 0.930), (0.181, 0.830), (0.188, 0.740), (0.190, 0.685), (0.180, 0.668), (0.178, 0.560), (0.174, 0.430), (0.160, 0.300),
    (0.150, 0.170), (0.160, 0.075), (0.206, 0.030), (0.202, 0.000), (0.098, 0.000), (0.086, 0.070), (0.078, 0.190), (0.074, 0.330), (0.060, 0.480), (0.034, 0.630),
    (0.010, 0.630), (-0.008, 0.480), (-0.020, 0.320), (-0.030, 0.180), (-0.028, 0.060), (-0.034, 0.000), (-0.152, 0.000), (-0.152, 0.034), (-0.120, 0.080), (-0.120, 0.220),
    (-0.128, 0.360), (-0.140, 0.540), (-0.152, 0.660), (-0.176, 0.676), (-0.183, 0.740), (-0.183, 0.800), (-0.180, 0.868), (-0.220, 0.930), (-0.266, 1.000), (-0.290, 1.070),
    (-0.280, 1.150), (-0.256, 1.250), (-0.236, 1.322), (-0.200, 1.374), (-0.140, 1.410), (-0.082, 1.440), (-0.062, 1.468), (-0.046, 1.500), (-0.044, 1.540), (-0.066, 1.572),
    (-0.084, 1.616), (-0.093, 1.664), (-0.088, 1.716), (-0.062, 1.760), (-0.026, 1.781),
)
#: Where light comes through between the arm in the pocket and the coat.
HUMAN_GAP = ((-0.170, 1.180), (-0.214, 1.115), (-0.230, 1.062), (-0.204, 1.012), (-0.170, 0.972), (-0.156, 1.070))


def _rounded(points: tuple[tuple[float, float], ...], between: int) -> list[tuple[float, float]]:
    """The closed curve through ``points`` (Catmull and Rom's), ``between`` points a stretch."""
    out, many = [], len(points)
    for n in range(many):
        before, start, end, after = (points[(n + k) % many] for k in (-1, 0, 1, 2))
        for step in range(between):
            t = step / between
            out.append(tuple(0.5 * (2.0 * b + (c - a) * t + (2.0 * a - 5.0 * b + 4.0 * c - d) * t * t + (3.0 * b - a - 3.0 * c + d) * t ** 3)
                             for a, b, c, d in zip(before, start, end, after)))
    return out


def _outline(name: str, points: list[tuple[float, float]]) -> str:
    """A figure's distance as GLSL: metres outside its outline, negative within."""
    many = len(points)
    return (f"const vec2 {name}_AT[{many}] = vec2[{many}](" + ", ".join(f"vec2({x:.4f}, {y:.4f})" for x, y in points) + ");\n"
            f"float {name}_(vec2 p) {{ float d = 1e9, side = 1.0; vec2 b = {name}_AT[{many - 1}];\n"
            f"    for (int i = 0; i < {many}; ++i) {{ vec2 a = {name}_AT[i], e = b - a, w = p - a, q = w - e * clamp(dot(w, e) / dot(e, e), 0.0, 1.0); d = min(d, dot(q, q)); bvec3 c = bvec3(p.y >= a.y, p.y < b.y, e.x * w.y > e.y * w.x); if (all(c) || all(not(c))) side = -side; b = a; }}\n"
            "    return side * sqrt(d); }\n")


#: The most light a pane shows while somebody sings, in the scene's own measure: more and the picture's curve makes it white.
PANE_MOST = 5.5
WINDOW_GLSL = _outline("human", _rounded(HUMAN, 1)) + _outline("gap", _rounded(HUMAN_GAP, 2)) + f"const float PANE_MOST = {PANE_MOST!r};" + """
vec2 leant(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(c * p.x + s * p.y, c * p.y - s * p.x); }
float plate(vec2 p, vec2 half_, float r) { vec2 q = abs(p) - half_ + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }
float limb(vec2 p, vec2 a, vec2 b, float r) { vec2 q = p - a, w = b - a; return length(q - w * clamp(dot(q, w) / dot(w, w), 0.0, 1.0)) - r; }
float melt(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - 0.25 * k * h * h; }
float person(vec2 p, float lean) {      // the feet stay; what is higher sways further, the head a little after
    p.x -= lean * (0.55 * p.y * smoothstep(0.0, 1.0, p.y) + 0.10 * smoothstep(1.40, 1.75, p.y)); if (abs(p.x) > 0.5 || p.y > 2.0) return 0.2;
    return max(human_(p), -gap_(p));
}
float boxOnRope(vec2 p, float lean) {      // from the middle of the box; it swings from where the rope is tied, limbs a little behind it
    const vec2 TIED = vec2(0.0, 1.30); vec2 q = leant(p - TIED, lean) + TIED; if (abs(q.x) > 0.5 || q.y < -0.6) return 0.2;
    float side = q.x < 0.0 ? -1.0 : 1.0, d = plate(q, vec2(mix(0.196, 0.232, clamp(2.0 * q.y + 0.5, 0.0, 1.0)), 0.245), 0.026);
    d = melt(d, plate(q - vec2(0.0, -0.062 + 0.020 * q.x), vec2(0.258, 0.029), 0.027), 0.006);      // the rope round its waist, a turn and a half
    if (q.y > 0.20) d = melt(d, abs(q.x) - 0.0260 - 0.0016 * sin(q.y * 190.0 + 1.6 * side), 0.020);
    vec2 a = leant(q - vec2(0.226 * side, -0.066), -0.8 * lean); a.x *= side;
    float arm = min(min(limb(a, vec2(-0.010, 0.0), vec2(0.030, -0.030), 0.0235), limb(a, vec2(0.030, -0.030), vec2(0.050, -0.076), 0.0228)), min(limb(a, vec2(0.050, -0.076), vec2(0.053, -0.122), 0.0220), limb(a, vec2(0.053, -0.122), vec2(0.044, -0.165), 0.0215)));      // it hangs in a bow, a mitten at its end
    d = min(d, melt(arm, melt(length((a - vec2(0.040, -0.203)) * vec2(1.0, 0.82)) - 0.0370, limb(a, vec2(0.022, -0.186), vec2(0.002, -0.202), 0.0155), 0.020), 0.020));
    vec2 l = leant(q - vec2(0.098 * side, -0.235), -0.6 * lean); l.x *= side;
    return min(d, melt(limb(l, vec2(0.0), vec2(0.002, -0.120), 0.0215), length((l - vec2(0.006, -0.158)) * vec2(0.92, 1.0)) - 0.0480, 0.012));
}
bool throughWindow(vec3 eye, vec3 v, float t) {      // seen through the hole in the wall as well as through the pane
    vec3 pane = atWindow(eye, v, 0.0); vec2 in_ = WINDOW_HALF - max(abs(pane.xy), abs(atWindow(eye, v, -REVEAL).xy)); return min(in_.x, in_.y) > 0.0 && abs(t - pane.z) < 0.03 * t;
}
// How much of what is seen there is the window's own light: all of it through the glass (``glass``), and of the wall round it, returned,
// this share of ``WALL_TAKES``, less the farther off. soft: how wide the look is there, in the window's own measure; near_: how exact ``t`` is.
float windowShare(vec3 eye, vec3 v, float t, float soft, float near_, out float glass) {
    glass = 0.0; vec3 pane = atWindow(eye, v, 0.0); if (!(pane.z > 0.0) || abs(t - pane.z) > near_ * t + 0.2) return 0.0;
    vec2 wall = abs(atWindow(eye, v, -REVEAL).xy) - WINDOW_HALF, in_ = max(abs(pane.xy) - WINDOW_HALF, wall); glass = smoothstep(soft, -soft, max(in_.x, in_.y));
    float off = length(max(wall, 0.0)); return 0.77 * exp(-3.4 * off) + 0.23 * exp(-1.1 * off);
}
// Whether the window gives other light than the kept street has of it: a beat, or Window Brightness off its middle. Above that middle
// it is as a beat that stays (``u_windows.x``), below it a share less of all it gives (``u_windows.z``, 0 to -1).
#define WINDOW_MOVED (u_windows.x > 0.0 || u_windows.z < 0.0)
vec3 dimmed(float glass, float wall) { return 1.0 + u_windows.z * max(vec3(glass), WALL_TAKES * wall); }
// What is seen in the window, ``c``, with a beat's light in it (``more``: how much of its own): warm however strong, and a pane near
// what the picture can show without turning white rises little, a dim one the most. Bars, frame and drops are lit from outside and
// stay: they are grey where a pane is amber.
vec3 sung(vec3 c, float glass, float wall) {
    bool near_ = STANDING > 0.0; float warm = c.r / max(c.b, 1e-5), lit_ = smoothstep(0.9, 1.5, warm), more = u_windows.x * glass; more *= near_ ? lit_ : smoothstep(1.5, 7.0, warm);
    c *= dimmed(glass * lit_, wall);      // a pane's soft edge goes down with it, or it stands as a bright line round a dim one
    vec3 lit = c * (1.0 + more * (near_ ? vec3(1.0, 0.90, 0.62) : vec3(1.0, 0.97, 0.75))); float was = max(c.r, max(c.g, c.b)), top = max(lit.r, max(lit.g, lit.b)), room = max(PANE_MOST - was, 0.12 * was);
    return top > was + 1e-5 ? lit * (was + room * (1.0 - exp(-(top - was) / room))) / top : lit;
}
// The alley's window sits a brick deep in its wall: what the glass throws on that brick is strongest beside it and nearly gone at the
// wall's own face, and its courses show. 1 anywhere else. before: how far before the glass the look ends, in metres.
float recess(vec3 eye, vec3 v, float t, float before, vec2 out_) {
    if (!(STANDING > 0.0) || max(out_.x, out_.y) < 0.0 || before > 0.15 || before < 0.0) return 1.0;
    vec2 past = abs(atWindow(eye, v, -before).xy) - WINDOW_HALF; if (max(past.x, past.y) > 0.012) return 1.0;      // a brick of the wall itself that stands back
    vec3 p = eye + v * t; float along = out_.x > out_.y ? p.y / 0.075 : p.z / 0.11, course = abs(fract(along) - 0.5);
    return mix(1.0, (0.16 + 1.25 * exp(-22.0 * before)) * (1.0 - 0.60 * smoothstep(0.38, 0.47, course)) * (0.80 + 0.40 * fract(sin(floor(along) * 12.9898) * 43758.5453)), smoothstep(0.15, 0.142, before));
}
// And what of it hangs in the wet air round the window, along a look that goes t far: soft, at its most by the glass, and hardly any before
// the glass itself, whose bars and figure stay dark. What stands nearer than ``near_`` of the way there has none before it. From a slant
// the wall's face hides a strip of the opening: it is wall where the look ends (``ends``), though the look would cross the hole behind it.
vec3 windowGlow(vec3 eye, vec3 v, float t, float near_) {
    vec3 pane = atWindow(eye, v, -REVEAL); if (!(pane.z > 0.0)) return vec3(0.0);
    const float ROUND = 0.9 * min(WINDOW_HALF.x, WINDOW_HALF.y); vec2 out_ = abs(pane.xy) - WINDOW_HALF; float glass = atWindow(eye, v, 0.0).z, before = REVEAL * (glass - t) / (glass - pane.z); vec2 ends = STANDING > 0.0 && before > REVEAL ? abs(atWindow(eye, v, -before).xy) - WINDOW_HALF : out_; float off = max(length(max(out_ + ROUND, 0.0)) - ROUND, 0.0), far_ = t / pane.z;
    return (STANDING > 0.0 ? vec3(0.019, 0.0135, 0.0076) : vec3(0.027, 0.0112, 0.0026)) * (0.60 * exp(-4.0 * off) + 0.40 * exp(-1.2 * off)) * smoothstep(near_, 1.0, far_) * mix(1.0, 0.25, smoothstep(0.02, -0.06, max(max(out_.x, out_.y), max(ends.x, ends.y))) * smoothstep(0.93, 0.97, far_)) * recess(eye, v, t, before, out_);
}
// How much of the look through the pane is taken by what stands before the lamp in the room.
float figureThere(vec3 eye, vec3 v, float t) {
    if (u_leaves.z < 0.5 || !throughWindow(eye, v, t)) return 0.0;
    vec2 inside = WINDOW_HALF - max(abs(atWindow(eye, v, 0.0).xy), abs(atWindow(eye, v, -REVEAL).xy)); bool who = u_leaves.z < 1.5; vec4 f = FIGURE[who ? 0 : 1]; vec2 p = (atWindow(eye, v, 0.20).xy - f.xy) / f.z;
    float d = who ? person(p, u_leaves.w * ROCKS) : boxOnRope(p, u_leaves.w * ROCKS); return smoothstep(f.w, -f.w, d * f.z) * smoothstep(0.0, f.w, min(inside.x, inside.y));
}
// Light through the pane, less that; glints on bars and drops are lit from outside and stay.
vec3 behindGlass(vec3 c, float figure) {
    return mix(c, min(c * vec3(0.060, 0.070, 0.085), vec3(0.016, 0.0085, 0.0050)), figure * smoothstep(1.10, 1.70, c.r / max(c.b, 1e-5)));
}
"""

__all__ = ["HUMAN", "HUMAN_GAP", "PANE_MOST", "SILHOUETTES", "WINDOW_GLSL"]
