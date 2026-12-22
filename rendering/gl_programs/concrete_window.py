"""Somebody in the lit window of Concrete Rain (step 6f of ``Docs/Tasks/Design/Concrete_Rain.md``): only a shadow on the glass, drawn
every frame over the kept street. A street says where its window hangs (``atWindow``, ``WINDOW_HALF``, ``REVEAL``: how deep in the wall) and where each figure stands
in it (``FIGURE``); a figure is one distance in its own metres, so a new one is a function here, a place in each street and a name."""
from __future__ import annotations

#: The setting's choices in the order of ``FIGURE``; the first draws nothing.
SILHOUETTES = ("None", "Human", "SBR")
WINDOW_GLSL = """
vec2 leant(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(c * p.x + s * p.y, c * p.y - s * p.x); }
float plate(vec2 p, vec2 half_, float r) { vec2 q = abs(p) - half_ + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }
float limb(vec2 p, vec2 a, vec2 b, float r) { vec2 q = p - a, w = b - a; return length(q - w * clamp(dot(q, w) / dot(w, w), 0.0, 1.0)) - r; }
float melt(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - 0.25 * k * h * h; }
float person(vec2 p, float lean) {      // from between the feet: somebody in a long coat, the weight on one leg, the head a little down and turned
    p = leant(p, 0.30 * lean); p.x -= 0.012 * sin(2.6 * p.y); vec2 up = leant(p - vec2(0.0, 1.44), 0.35 * lean - 0.07), m = vec2(abs(p.x), p.y);
    float d = min(length((up - vec2(0.004, 0.155)) * vec2(1.0, 0.80)) - 0.084, length(up - vec2(-0.008, 0.196)) - 0.092);      // face, hair
    d = melt(d, limb(up, vec2(0.0, -0.04), vec2(0.0, 0.07), 0.056), 0.045);
    float coat = mix(0.178, 0.156, smoothstep(0.35, 1.05, p.y)) + 0.034 * smoothstep(1.05, 1.32, p.y) + 0.006 * sin(9.0 * p.y), body = plate(p - vec2(0.0, 0.88), vec2(coat, 0.53), 0.08);
    body = melt(body, limb(m, vec2(0.035, 1.435), vec2(0.172, 1.350), 0.052), 0.08); d = melt(d, body, 0.05);      // shoulders fall away from the neck
    float side = p.x < 0.0 ? 0.0 : 1.0, arm = melt(limb(m, vec2(0.186, 1.330), vec2(0.222, 1.060), 0.052), limb(m, vec2(0.222, 1.050), mix(vec2(0.160, 0.870), vec2(0.208, 0.800), side), 0.043), 0.05);      // one hand in the pocket
    d = melt(d, arm, 0.03); d = melt(d, min(limb(p, vec2(-0.080, 0.60), vec2(-0.092, 0.06), 0.062), limb(p, vec2(0.078, 0.60), vec2(0.118, 0.06), 0.060)), 0.05);
    return d;
}
float boxOnRope(vec2 p, float lean) {      // from the middle of the box; it swings from where the rope is tied, limbs a little behind it
    const vec2 TIED = vec2(0.0, 1.30); vec2 q = leant(p - TIED, lean) + TIED; float side = q.x < 0.0 ? -1.0 : 1.0;
    float d = plate(q, vec2(mix(0.198, 0.232, clamp(2.1 * q.y + 0.5, 0.0, 1.0)), 0.250), 0.014);
    d = min(d, plate(q - vec2(0.0, -0.088 + 0.012 * q.x), vec2(0.231, 0.0165), 0.012));
    if (q.y > 0.0) d = min(d, abs(q.x - 0.0012 * sin(q.y * 95.0)) - 0.0140 - 0.0008 * sin(q.y * 190.0 + 1.0));
    vec2 a = leant(q - vec2(0.222 * side, -0.045), -0.8 * lean); a.x *= side;
    d = min(d, min(limb(a, vec2(0.0), vec2(0.052, -0.082), 0.0125), limb(a, vec2(0.052, -0.082), vec2(0.046, -0.150), 0.0115)));
    d = min(d, min(length((a - vec2(0.046, -0.183)) * vec2(1.0, 0.84)) - 0.0335, limb(a, vec2(0.040, -0.165), vec2(0.014, -0.182), 0.0095)));
    vec2 l = leant(q - vec2(0.084 * side, -0.240), -0.6 * lean); l.x *= side;
    d = min(d, min(limb(l, vec2(0.0), vec2(0.004, -0.150), 0.0130), length((l - vec2(0.010, -0.178)) * vec2(0.92, 1.0)) - 0.0430));
    return d;
}
// Light through the pane, less what stands before the lamp in the room; glints on bars and drops are lit from outside and stay.
vec3 behindGlass(vec3 c, vec3 eye, vec3 v, float t) {
    if (u_leaves.z < 0.5) return c;
    vec3 pane = atWindow(eye, v, 0.0); vec2 inside = WINDOW_HALF - max(abs(pane.xy), abs(atWindow(eye, v, -REVEAL).xy)); if (min(inside.x, inside.y) < 0.0 || abs(t - pane.z) > 0.03 * t) return c;      // seen through the hole in the wall as well as through the pane
    bool who = u_leaves.z < 1.5; vec4 f = FIGURE[who ? 0 : 1]; vec2 p = (atWindow(eye, v, 0.20).xy - f.xy) / f.z;
    float d = who ? person(p, u_leaves.w) : boxOnRope(p, u_leaves.w), hid = smoothstep(f.w, -f.w, d * f.z) * smoothstep(0.0, f.w, min(inside.x, inside.y)) * smoothstep(1.10, 1.70, c.r / max(c.b, 1e-5));
    return mix(c, min(c * vec3(0.060, 0.070, 0.085), vec3(0.016, 0.0085, 0.0050)), hid);
}
"""

__all__ = ["SILHOUETTES", "WINDOW_GLSL"]
