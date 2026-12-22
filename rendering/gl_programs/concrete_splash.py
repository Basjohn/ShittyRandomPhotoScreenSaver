"""Concrete Rain's splashes as clear water (``splashes.frag``): what stands up where a drop lands.

A splash is worked out per pixel, not meshed: how thick the water is there and how much of the pixel it covers. Its slope
gives the surface, and the surface does what water does: it bends the lit street behind it, takes the street's light in
its skin where it turns away, and glints where it looks to a lamp. It has no colour and no light of its own: water that is
only added to the picture as light reads as thin milk (operator, 23 Dec). Drawn premultiplied over the lit street, so it
covers; its ring and spray only add. ``concrete_rain``'s vertex stage places it and finds its two strongest lamps."""
from __future__ import annotations

#: What the fragment reads: how far the street is, and the lit street before anything falls.
SAMPLERS = ("uSkin", "uUnder")

#: What the vertex stage hands on beside its own: the two strongest lamps, as the viewer has them (across, up, toward).
VERTEX_GLSL = """
layout(location = 4) flat out vec4 vLampA;
layout(location = 5) flat out vec4 vLampB;
layout(location = 6) flat out vec3 vLitA;
layout(location = 7) flat out vec3 vLitB;
void lampsOf(vec3 p, vec3 v, vec4 ra, vec4 rb, float bright) {
    vec3 across = normalize(cross(vec3(0.0, 1.0, 0.0), v)), up = cross(v, across); float a = 0.0, b = 0.0; vec3 la = vec3(0.0), lb = vec3(0.0);
    for (int i = 0; i < LAMPS; ++i) {
        vec3 to = LAMP[i].at - p; float far = length(to); to /= far; vec3 light = LIT(i) * pow(LAMP[i].size / far, 2.0) * (0.25 + 0.75 * (i < 4 ? ra[i] : rb[i - 4])), seen = vec3(dot(to, across), dot(to, up), -dot(to, v)); float much = dot(light, vec3(0.33));
        if (much > a) { b = a; vLampB = vLampA; lb = la; a = much; vLampA = vec4(seen, 1.0); la = light; } else if (much > b) { b = much; vLampB = vec4(seen, 1.0); lb = light; }
    }
    float all_ = max(a + b, 1e-6); vLitA = la / max(max(la.x, max(la.y, la.z)), 1e-6) * bright * a / all_; vLitB = lb / max(max(lb.x, max(lb.y, lb.z)), 1e-6) * bright * b / all_;
}
"""

_HEAD = """#version 440
layout(location = 0) in vec3 vPlace;
layout(location = 1) flat in vec4 vLight;
layout(location = 2) in vec2 vPixel;
layout(location = 4) flat in vec4 vLampA;
layout(location = 5) flat in vec4 vLampB;
layout(location = 6) flat in vec3 vLitA;
layout(location = 7) flat in vec3 vLitB;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D uSkin;
layout(binding = 5) uniform sampler2D uUnder;      // after the four the vertex stage reads
float own(float a, float b) { precise float n = a * 127.1 + b * 311.7; return fract(sin(n) * 43758.5453); }      // exact: both sides of a cell must get one number, or what is woven of it is cut there
float waver(vec2 p) { vec2 c = floor(p), f = p - c; f *= f * (3.0 - 2.0 * f); return mix(mix(own(c.x, c.y), own(c.x + 1.0, c.y), f.x), mix(own(c.x, c.y + 1.0), own(c.x + 1.0, c.y + 1.0), f.x), f.y); }
float line_(float off, float thick, float px) { return smoothstep(1.0, 0.1, abs(off) / max(thick, px)) * min(thick / px, 1.0); }
// A drop: (how much of the pixel, how thick), in splash widths.
void drop(vec2 off, float size, float px, inout float cover, inout float thick) {
    float r = length(off) / max(size, px), in_ = smoothstep(1.0, 1.0 - min(2.0 * px / max(size, px), 1.0), r) * min(size * size / (px * px), 1.0); cover = max(cover, in_); thick = max(thick, 2.0 * size * sqrt(max(1.0 - r * r, 0.0)));
}
"""

#: Every small splash: three or four short jets over a torn low sheet, no two alike.
_BODY = """
float body(vec2 p, float which, float t, float px, float full) {      // the water itself, over its own foot: p in splash widths. Jets of unequal height leave a ring seen from the side and lean apart; a torn low sheet joins them; most splashes are three or four short ones
    bool tall = which > 121.5, hard = which > 81.5 && !tall; float up = max(t * (2.0 - t), 0.0), a = own(which, 3.0), b = own(which, 5.0), c = own(which, 7.0), sum = 0.0, ring = (full > 0.5 ? 0.17 + 0.10 * c : tall ? 0.05 + 0.03 * c : 0.05 + 0.09 * c) * (0.70 + 0.40 * min(t, 1.4)), power = hard ? 0.34 : tall ? 0.95 + 0.35 * b : full > 0.5 ? 0.30 + 0.55 * b * b : a < 0.45 ? 0.05 : a < 0.70 ? 0.16 + 0.12 * b : 0.34 + 0.60 * b * b; p.x -= (own(which, 9.0) - 0.5) * 0.50 * max(p.y, 0.0); int jets = hard ? 2 : tall ? 2 : full > 0.5 ? 4 + int(4.9 * c) : a < 0.45 ? 0 : a < 0.70 ? 2 : 1 + int(2.9 * c), drops = hard ? 7 : tall ? 4 : full > 0.5 ? 9 : a < 0.45 ? 2 : 5; if (!hard) sum += (a < 0.70 ? 0.34 : 0.20) * smoothstep(1.0, 0.15, length(vec2(p.x / (1.35 * ring + 0.02), p.y / ((a < 0.45 ? 0.05 : 0.11) * up + 0.02)))) * step(0.0, p.y) * (0.45 + 0.9 * waver(vec2(p.x * 19.0 + which, p.y * 11.0))) * smoothstep(1.7, 0.7, t);
    for (int i = 0; i < jets; ++i) {
        float e = own(float(i) + 11.0, which), f = own(float(i) + 23.0, which), g = own(float(i) + 37.0, which), round_ = 6.2832 * (float(i) + 0.9 * e) / float(jets), high = power * (tall ? 0.70 + 0.45 * f : 0.22 + 1.05 * f * f) * max(up - 0.35 * g * t, 0.0) + 1e-3; vec2 foot = ring * vec2(cos(round_), -0.24 * sin(round_)), way = vec2(cos(round_) * (0.02 + 0.22 * g) * high + 0.05 * (e - 0.5) * up, high), q = p - foot;
        float s_ = clamp(dot(q, way) / dot(way, way), 0.0, 1.0); float curl = cos(round_) * (0.10 + 0.50 * e) * high; q.x -= curl * s_ * s_; q.x += 0.04 * (waver(vec2(6.0 * s_ + which, float(i))) - 0.5) * s_; float thick = mix(tall ? 0.060 : 0.085, tall ? 0.012 : 0.017, pow(s_, 0.5)) * (0.85 + 0.75 * g), whole_ = mix(1.0, smoothstep(0.30, 0.62, waver(vec2(7.0 * s_ - 1.5 * t + 3.0 * which, 5.0 + float(i)))), smoothstep(0.25, 0.8, s_));      // it curls over, and near its tip it is already coming apart
        sum += (0.22 + 0.38 * g) * (0.70 + 0.30 * sin(round_)) * line_(length(q - way * s_), thick, px) * whole_ * smoothstep(0.0, 0.30, s_) * (1.0 - 0.40 * s_) * smoothstep(1.8, 0.8, t);
        float bead = 0.013 + 0.018 * g * f; sum += 0.55 * f * smoothstep(1.0, 0.1, length(p - foot - way * (1.04 + 0.45 * g * smoothstep(0.5, 1.6, t)) - vec2(curl, 0.0)) / max(bead, px)) * min(bead * bead / (px * px), 1.0); }
    float x = p.x / (1.06 * ring); if (abs(x) < 1.0) { float arc = sqrt(1.0 - x * x);
        for (int k = 0; k < 2; ++k) { float y = p.y + (k == 0 ? 0.24 : -0.24) * ring * arc, tall = power * up * (full > 0.5 ? 0.62 : 0.40) * smoothstep(0.25, 0.75, waver(vec2(3.1 * x + 9.0 * float(k) + which, 0.7 * t))) * (0.5 + 0.8 * waver(vec2(4.5 * x + which, 5.0 + float(k)))) + 1e-3; sum += (k == 0 ? 0.20 : 0.11) * smoothstep(0.0, 0.35 * tall, y) * smoothstep(tall + px, 0.35 * tall, y) * (0.35 + 1.0 * waver(vec2(4.0 * x + which, 9.0 * p.y))) * smoothstep(0.0, 0.35, arc) * smoothstep(1.5, 0.6, t); } }
    for (int i = 0; i < drops; ++i) {      // and a few fine drops over it, falling back
        float e = own(float(i) + 51.0, which), f = own(float(i) + 67.0, which), g = own(float(i) + 83.0, which), bead = 0.006 + 0.012 * g * g * g; vec2 at = vec2((e - 0.5) * (0.20 + (0.45 + 0.75 * g) * t), (0.05 + (0.9 * power + 0.25) * f) * up - 0.10 * t * t * g); sum += step(0.0, at.y) * (0.25 + 0.55 * g) * smoothstep(1.0, 0.1, length(p - at) / max(bead, px)) * min(bead * bead / (px * px), 1.0); }
    return sum;
}
"""

_GREAT = """
// A heavy drop's crown: a wall of water round its foot, higher here and lower there, that draws out into fingers with a thick
// rounded edge; each lets a bead go, and at the end the middle leaps. (spray's light, how much it covers, how thick it is)
vec3 great(vec2 p, float which, float t, float px) {
    float up = max(t * (2.1 - t), 0.0) / 1.10, a = own(which, 3.0), many = 7.0 + floor(4.9 * own(which, 7.0)), r0 = 0.23 + 0.07 * a + 0.06 * t, tone = own(which, 5.0), high = (which > 241.5 ? 0.56 + 0.14 * tone : 0.36 + 0.18 * tone) * up + 1e-3, light = 0.0, cover = 0.0, thick = 0.0;
    p.x -= (own(which, 9.0) - 0.5) * 0.34 * max(p.y, 0.0); p.x += 0.020 * (waver(vec2(p.y * 9.0, which)) - 0.5);
    float s_ = clamp(p.y / (1.5 * high), 0.0, 1.0), wide = r0 * (0.76 + 0.25 * smoothstep(0.12, -0.06, p.y) + (0.44 + 0.27 * t) * pow(s_, 1.3)), x = p.x / wide, arc = sqrt(max(1.0 - x * x, 0.0)), side_ = smoothstep(1.0, 1.0 - 2.5 * px / wide, abs(x));
    for (int k = 1; k >= 0; --k) {      // its far wall, then its near one
        float side = k == 0 ? -1.0 : 1.0, y = p.y - side * 0.22 * wide * arc, n_ = atan(side * arc, clamp(x, -1.0, 1.0)) / 6.2832 * many + a, jig = 0.62 * (waver(vec2(1.3 * n_, which)) - 0.5), cell = floor(n_ + jig), f = abs(fract(n_ + jig) * 2.0 - 1.0), h_ = own(cell + 3.0, which); h_ *= 0.35 + 0.65 * smoothstep(0.15, 0.75, waver(vec2(0.45 * n_, which + 6.0)));
        float keen = own(cell + 9.0, which), of_f = f / mix(0.20, 0.46, keen), tall = (0.05 + 0.47 * h_ * h_) * exp(-pow(of_f, mix(1.25, 2.4, keen))), top = high * (k == 1 ? 0.74 : 1.0) * (0.40 + 0.14 * waver(vec2(0.6 * n_ + which, 2.0)) + 0.12 * waver(vec2(2.6 * n_ + which, 5.0 + t)) + tall), leans = high * tall * sqrt(of_f) * of_f * 1.7 * many / (wide * max(arc, 0.25)), v = clamp(y / top, 0.0, 1.0), in_from = (top - y) / sqrt(1.0 + leans * leans);
        float torn = mix(1.0, smoothstep(0.30, 0.66, waver(vec2(3.0 * n_ + which, 4.0 * v + 2.0 * t))), smoothstep(1.25, 2.0, t)) * smoothstep(2.15, 1.50, t + 0.22 * v), here = side_ * smoothstep(-px, px, in_from) * smoothstep(-0.02, (k == 1 ? 0.12 : 0.03) + 0.07 * waver(vec2(3.1 * n_ + which, 7.0)), y) * torn;      // its foot runs into the water, no line where it ends
        float deep = 0.020 + 0.050 * waver(vec2(0.9 * n_ + which, 1.1 * v + 4.0)) + 0.080 * exp(-of_f * of_f) * mix(0.6, 1.2, h_) * (1.0 - 0.4 * v) ;
        float knots = waver(vec2(6.0 * n_ + which, 7.0 * v + 2.0)); deep = deep * mix(0.35, 1.0, smoothstep(0.0, 0.040, in_from)) + 0.046 * mix(0.55, 1.0, smoothstep(0.20, 0.75, knots)) * exp(-pow((in_from - 0.018) / 0.014, 2.0));      // drawn round and thick along its edge
        thick = mix(thick, 0.45 * thick + deep * mix(1.5, 1.0, smoothstep(0.0, 0.6, arc)), here); cover = 1.0 - (1.0 - cover) * (1.0 - here * (k == 0 ? 1.0 : 0.8)); float slim = waver(vec2(4.6 * n_ + 0.5 * v + which, 0.8 * v + 0.4 * t)); light += here * (k == 0 ? 1.0 : 0.45) * (0.012 + 0.034 * exp(-3.5 * v)) * (0.25 + 1.5 * waver(vec2(1.4 * n_ - which, 2.0 * v + 0.5 * t))); light += here * (k == 0 ? 0.17 : 0.06) * pow(smoothstep(0.50, 0.95, slim), 1.6) * smoothstep(0.0, 0.12, v) * smoothstep(1.05, 0.5, v); }
    for (int i = 0; i < int(many); ++i) {      // each finger's bead, and one that has left it
        float e = own(float(i) + 11.0, which), f = own(float(i) + 23.0, which), h_ = own(float(i) + 3.0, which), th = 6.2832 * (float(i) + 0.5 - a) / many, tip = high * (0.60 + 0.44 * h_ * h_), out_ = r0 * (1.20 + 0.30 * t); vec2 at = vec2(cos(th) * out_, tip + 0.22 * out_ * sin(th));
        if (t > 0.3) drop((p - at) * vec2(1.0, 0.80), (0.012 + 0.024 * e * e) * smoothstep(0.3, 0.6, t), px, cover, thick);
        at = vec2(cos(th) * (out_ + 0.22 * f * t), tip * (1.12 + 0.75 * f * min(t, 1.2)) - 0.10 * t * t); if (e > 0.25 && at.y > 0.0 && t > 0.35) drop(p - at, (0.008 + 0.014 * f * f) * smoothstep(0.35, 0.7, t), px, cover, thick); }
    for (int i = 0; i < 9; ++i) {      // fine drops thrown clear of it, each on its own way up and over
        float e = own(float(i) + 51.0, which), f = own(float(i) + 67.0, which), g = own(float(i) + 83.0, which), side = (e - 0.5) * 2.0; vec2 at = vec2(side * (0.5 * r0 + (0.10 + 0.42 * g) * t), high * (0.75 + 0.85 * f) * min(1.6 * t, 1.0) + (0.22 * f - 0.17 * t) * t);
        if (at.y > 0.0) drop(p - at, (0.005 + 0.012 * g * g) * smoothstep(0.10, 0.30, t), px, cover, thick); }
    float late = clamp(t - 0.95, 0.0, 1.0), jet = (0.50 + 0.5 * own(which, 13.0)) * late * (2.0 - late); if (jet > 0.0 && p.y > 0.0 && p.y < jet) { float v = p.y / jet, r = mix(0.034, 0.012, sqrt(v)), off = abs(p.x - 0.012 * sin(5.0 * v + which)) / max(r, px), in_ = smoothstep(1.0, 1.0 - min(2.0 * px / r, 1.0), off) * smoothstep(0.0, 0.25, late); cover = max(cover, in_); thick = max(thick, in_ * 2.0 * r * sqrt(max(1.0 - off * off, 0.0))); }
    if (jet > 0.0) drop(p - vec2(0.0, jet * 1.05), 0.020 * smoothstep(0.0, 0.25, late), px, cover, thick);
    return vec3(light, cover, thick);
}
// One splash on standing water: what stands up, the ring round its foot, and the small ones again in the water under them.
vec3 crown(vec2 p, float which, float t, float px) {
    float full = which > 41.5 && which < 81.5 ? 1.0 : 0.0, wet = which < 81.5 || which > 121.5 ? 1.0 : 0.0, gone = smoothstep(2.1, 0.9, t); vec3 made;
    if (which > 161.5) made = great(p, which, t, px); else { float sum = body(p, which, t, px, full); made = vec3(0.10 * sum, smoothstep(0.03, 0.20, sum), 0.20 * min(sum, 0.7)); }
    made *= vec3(gone, gone, 1.0); float light = made.x;
    if (p.y < 0.02 && wet > 0.5 && which < 161.5) light += 0.16 * gone * body(vec2(p.x + 0.05 * (waver(vec2(which, p.y * 22.0)) - 0.5), -p.y * 1.4), which, t, 1.6 * px, full) * smoothstep(0.30, 0.62, waver(vec2(p.x * 2.0 + which, p.y * 26.0)));
    vec2 e = vec2(p.x, p.y / 0.24); float r = length(e), turn = atan(e.y, e.x); vec2 way_ = e / max(r, 1e-3); r *= 1.0 + 0.10 * (waver(way_ * 1.3 + which) - 0.5);      // by the way it looks, not its angle: that jumps at the left
    float near_ = abs(r - (which > 121.5 && which < 161.5 ? 0.18 + 0.30 * t : 0.32 + 0.56 * t)) * mix(which > 201.5 ? 0.60 : 0.24, 1.0, abs(e.x) / max(r, 1e-3)), torn = smoothstep(0.48, 0.80, waver(vec2(turn * 1.9 + 5.0 * which, 1.5 * t))) * smoothstep(1.7, 0.3, t); if (which > 201.5) { float loose = waver(way_ * 2.3 + which), fine_ = waver(way_ * 7.0 + 3.0 * which + 0.8 * t); r += 0.050 * (loose - 0.5) + 0.022 * (fine_ - 0.5); float at_ = r - (0.30 + 0.52 * t), lies_ = mix(0.60, 1.0, abs(way_.x)); near_ = min(abs(at_) * lies_, abs(at_ + 0.075 + 0.03 * loose) * lies_ + 0.022 * smoothstep(0.75, 0.35, fine_) + 0.008); torn = (0.18 + 0.82 * smoothstep(0.22, 0.74, loose) * (0.45 + 0.75 * fine_)) * smoothstep(1.9, 0.5, t) * (0.30 + 1.55 * smoothstep(0.36, 0.70, waver(p * vec2(13.0, 58.0) + vec2(which, 1.2 * t)))); }      // the music's own crown stands in a whole ring and a fainter lap inside it, strong here and all but gone there, broken into the water's own glints
    light += wet * (which > 201.5 ? 0.11 : 0.20) * smoothstep(1.9 * px + 0.03 * t, 0.0, near_) * (0.02 + 0.98 * torn) * gone + 0.16 * smoothstep(0.42, 0.10, r) * smoothstep(0.52, 0.80, waver(p * vec2(26.0, 70.0) + which)) * smoothstep(1.2, 0.2, t);
    return vec3(1.7 * light, made.yz);
}
"""

_MAIN = """
vec3 held(vec3 c, float most) { return c * min(1.0, most / max(max(c.x, max(c.y, c.z)), 1e-4)); }      // never brighter than that, and never another colour for it
// What a lamp does in the water: its light in the skin, and what the body gathers of a lamp behind it.
vec3 lampIn(vec3 n, vec3 bent, vec4 lamp, vec3 light, float thick) {
    return light * (2.0 * smoothstep(0.03, 0.22, 1.0 - n.z) * pow(max(dot(n, normalize(lamp.xyz + vec3(0.0, 0.0, 1.0))), 0.0), 60.0) + 0.9 * smoothstep(0.01, 0.06, thick) * smoothstep(0.10, 0.45, 1.0 - n.z) * pow(max(dot(bent, lamp.xyz), 0.0), 34.0));
}
void main() {
    vec2 q = vPlace.xy; float across = 2.89 * fwidth(q.x), over = dFdy(q.y) > 0.0 ? 1.0 : -1.0, px = max(across, 1e-4), which = floor(vPlace.z), t = 2.2 * fract(vPlace.z); bool stands = vPlace.z > 1.5; vec2 p = vec2(q.x * 1.7, q.y * 1.15 + 0.55);      // a pixel in splash widths, taken before any branch
    vec3 made = stands ? crown(p, which, t, px) : vec3(0.0);
    float loose = stands ? made.x : vPlace.z > 0.4 ? exp(-4.5 * dot(q, q)) * smoothstep(1.0, 0.5, length(q)) : smoothstep(1.0, 0.35, dot(q, q));
    if (loose <= 0.0 && made.y <= 0.0) discard;
    if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), textureSize(uSkin, 0) - 1), 0).w < vLight.w) discard;
    colour = vec4(vLight.rgb * loose, 0.0); if (made.y <= 0.0) return;
    // Its slope, from the water a step to the side and a step up: a pixel's own neighbours would give it in pairs, and glitter.
    float step_ = max(1.6 * px, 0.016); vec2 steep = 0.5 * (vec2(crown(p + vec2(step_, 0.0), which, t, px).z, crown(p + vec2(0.0, step_), which, t, px).z) - made.z) / step_; steep *= 1.0 / sqrt(1.0 + 0.30 * dot(steep, steep));
    vec3 n = normalize(vec3(-steep, 1.0)), bent = normalize(vec3(-0.45 * n.xy, -1.0 - 0.45 * n.z)), behind = vec3(0.0), skin = vec3(0.0); vec2 turn_ = vec2(n.x, n.y * over), wide = vec2(textureSize(uUnder, 0)), at = gl_FragCoord.xy; float view = float(textureSize(uSkin, 0).x), spread = 0.0034 * view;
    for (int i = 0; i < 6; ++i) {      // the street through it and in its skin, each a little out of focus: water is no lens
        vec2 round_ = vec2(cos(2.4 * float(i)), sin(2.4 * float(i))) * sqrt(float(i) + 0.3);
        behind += held(textureLod(uUnder, clamp((at - turn_ * 0.016 * view + round_ * spread) / wide, vec2(0.0), vec2(1.0)), 0.0).rgb, 0.45) / 6.0;
        skin += held(textureLod(uUnder, clamp((at + turn_ * 0.090 * view + round_ * spread * 2.0) / wide, vec2(0.0), vec2(1.0)), 0.0).rgb, 0.8) / 6.0; }
    float turned = 1.0 - n.z, edge = 0.02 + 0.55 * turned * turned, rim = smoothstep(0.20, 0.66, turned) * (0.66 + 0.90 * smoothstep(0.30, 0.74, waver(vec2(p.x * 11.0 + which, p.y * 8.0 + 0.7 * t)))) + smoothstep(0.16, 0.40, turned) * 2.0 * smoothstep(0.58, 0.82, waver(vec2(p.x * 23.0 - which, p.y * 17.0 + 1.3 * t)));      // and here and there as bright as the street's own glints
    vec3 water = behind * exp(-7.0 * made.z) * (1.0 - edge) + skin * edge + vLight.rgb * rim * (0.30 + 0.70 * smoothstep(0.02, 0.24, p.y)) * (0.50 + 0.65 * smoothstep(-0.5, 0.8, dot(n.xy, normalize(vLampA.xy + 1e-4)))) + lampIn(n, bent, vLampA, vLitA, made.z) + lampIn(n, bent, vLampB, vLitB, made.z);
    float most = max(water.r, max(water.g, water.b)); water = mix(water, most * vec3(1.0, 0.91, 0.82), 0.50 * smoothstep(0.35, 1.1, most) * step(water.b, water.r)); colour += vec4(water * made.y, made.y);
}
"""


def fragment_text() -> str:
    """The splashes' fragment stage."""
    return _HEAD + _BODY + _GREAT + _MAIN


__all__ = ["SAMPLERS", "VERTEX_GLSL", "fragment_text"]
