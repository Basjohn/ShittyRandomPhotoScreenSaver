"""Concrete Rain's thick water: what the pipe pours, the mound it breaks into, what folds over the kerb and what a hit throws
up, each fed as drops on their own flights into one ``liquid_body``, then drawn as clear water over the lit street."""
from __future__ import annotations

from rendering.gl_programs import liquid_body as liquid
from rendering.gl_programs.concrete_rain import FRAGMENT_HEAD, HEAD, LIT_GLSL, VERTEX_HEAD
from rendering.gl_programs.concrete_water import FALL_GLSL, STRIKES

#: The pour's pieces, the mound's, the kerb's; a hit's wall (round it, up it), its drops and its column.
POUR, MOUND, KERB, ROUND, HIGH, BEADS, COLUMN = 1300, 760, 4200, 60, 6, 26, 8
#: And what boils in the gutter where the kerb's water meets the grate.
BOIL = 1500
EACH = ROUND * HIGH + BEADS + COLUMN
PIECES = POUR + MOUND + KERB + BOIL + STRIKES * EACH
#: The distance the field's own is counted from (the near water's middle).
REF = 3.2
_VERTEX = """
layout(location = 4) out vec3 vPiece;
layout(location = 5) flat out vec4 vOf;
void place(vec3 a, vec3 b, float reach, float flat_, float air, float much) {      // flat_: how deep it is for its reach (1: a ball, less: a skin)
    vec3 v = b - u_street_eye.xyz; float far = length(v), scale = u_street_eye.w * u_street_size.x / far; vec2 px = liquidQuad(pixelOf(a), pixelOf(b), reach * scale, gl_VertexIndex, vPiece);
    vOf = vec4(reach * flat_, far - REF, air, much); vPixel = px; gl_Position = uMatrix * vec4(px / u_street_size.xy * u_resolution, 0.0, 1.0);
}
float lobes(float th, float serial) { vec2 at = vec2(cos(th), sin(th)); return 0.62 * vnoise3(vec3(at * 2.0 + 5.0, serial)) + 0.38 * vnoise3(vec3(at * 5.2 + 5.0, serial + 9.0)); }
void main() {
    int n = gl_InstanceIndex; vPlace = vPiece = vec3(0.0); vLight = vOf = vec4(0.0); vBody = 0.0; vPixel = vec2(0.0); float amount = u_pour.x;
    if (n < POUR + MOUND + KERB + BOIL && amount <= 0.02) { hide(); return; }
    float much = sqrt(clamp(amount, 0.12, 1.5)), speed = pourSpeed(amount), lasts = pourFalls(speed); vec2 out_ = normalize(LIP_WAY.xz), side = vec2(out_.y, -out_.x), foot = pourFoot(amount); vec3 own = roll(n, 0, 120);
    if (n < POUR) {
        float early = 0.030 / speed, every = lasts + early, now = u_water.x / every + own.x, age = fract(now) * every - early, left = u_water.x - age, grow = clamp(age / lasts, 0.0, 1.0); vec3 r = roll(n, int(mod(floor(now), 65536.0)), 121), e = roll(n, int(mod(floor(now), 65536.0)), 122);
        float th = 6.2832 * r.x, near = sqrt(r.y); vec2 at = vec2(cos(th), sin(th)) * near;      // where in the bore
        float lump = vnoise3(vec3(at * 1.4 + 3.0, left * 15.0)), fine = vnoise3(vec3(at * 3.2 + 9.0, left * 34.0)); if (fine < 0.52 * grow * grow) { hide(); return; }      // it lets go of itself on the way
        at *= 1.0 + 1.5 * grow * (lump - 0.5); at += grow * 0.55 * (vec2(vnoise(vec2(left * 8.0, 3.0)), vnoise(vec2(left * 7.0, 9.0))) - 0.5);
        vec3 across_ = vec3(side.x, 0.0, side.y), way = normalize(LIP_WAY), over = cross(way, across_); vec3 from = vec3(LIP.x, LIP.y - 0.014, LIP.z) + across_ * at.x * mix(0.034, 0.042, grow) * min(much, 1.12) + over * at.y * 0.020 * min(much, 1.2);
        vec3 fly = LIP_WAY * speed * (1.0 + 0.10 * (lump - 0.5) + 0.05 * (e.x - 0.5)) + across_ * at.x * 0.030 * grow; float was = age - mix(0.006, 0.013, r.z); bool falls = age > 0.0;
        vec3 p = from + fly * age - vec3(0.0, falls ? 4.905 * age * age : 0.0, 0.0), q = from + fly * was - vec3(0.0, was > 0.0 ? 4.905 * was * was : 0.0, 0.0); p.y = max(p.y, KERB_H + 0.004); q.y = max(q.y, KERB_H + 0.004);
        place(q, p, mix(0.0095, 0.0225, e.y * e.y) * min(much, 1.1), 1.0, 0.30 * smoothstep(0.86, 1.0, grow) * e.z, 1.0); return;
    }
    n -= POUR;
    if (n < MOUND) {      // it breaks into itself: a low heap that boils and runs out
        float every = mix(0.14, 0.34, own.x), now = u_water.x / every + 17.0 * own.y, t = fract(now), age = t * every; int turn = int(mod(floor(now), 65536.0)); vec3 r = roll(n, turn, 123), e = roll(n, turn, 124); bool drop = n % 7 == 0; if (own.z > (drop ? 1.0 : 0.16 + 0.42 * min(amount, 1.0))) { hide(); return; }      // one in seven leaps clear as a drop
        float th = 6.2832 * r.x, near = drop ? 1.0 : pow(r.y, 0.7); vec2 to = vec2(cos(th), sin(th)), at = foot + (to * vec2(0.066) * near + out_ * (0.020 + 0.085 * e.z * e.z)) * much, way = normalize(to + out_ * 0.7); float fast = mix(0.10, 1.00, e.x * e.x) * much, hop = (drop ? mix(0.5, 1.5, e.y) : mix(0.03, 0.80, e.y * e.y * e.y) * (1.0 - 0.5 * near)) * much; if (drop) fast = mix(0.25, 0.95, e.x) * much; vec2 g = at + way * fast * age;
        vec3 p = vec3(g.x, KERB_H + 0.004 + max(hop * age - 4.9 * age * age, 0.0), g.y), q = p - vec3(way.x * fast, hop - 9.8 * age, way.y * fast) * 0.006; q.y = max(q.y, KERB_H + 0.003);
        if (drop && p.y < KERB_H + 0.006) { hide(); return; } if (drop) { place(p - vec3(way.x * fast, hop - 9.8 * age, way.y * fast) * 0.003, p, mix(0.0035, 0.0100, r.z * r.z * r.z), 1.0, 0.0, 1.0); return; }
        place(q, p, mix(0.0080, 0.0215, r.z * r.z) * mix(1.0, 0.42, near * near) * much, 0.85, mix(0.52, 0.10, near) * smoothstep(0.98, 0.70, near) * (0.35 + 0.65 * e.x), mix(0.92, 0.62, near) * smoothstep(0.0, 0.15, t) * smoothstep(1.0, 0.5, t)); return;
    }
    n -= MOUND;
    if (n < KERB) {      // the stream comes to the lip as a skin on the stone, folds over as one curtain, tears into fingers low down; beside it a few thin threads
        bool sheet = own.x < 0.90; float every = 0.36, now = u_water.x / every + own.y, age = fract(now) * every, left = u_water.x - age; int turn = int(mod(floor(now), 65536.0)); vec3 r = roll(n, turn, 125), e = roll(n, turn, 126);
        float z = sheet ? 2.38 + 1.12 * r.x : 1.98 + 1.7 * (floor(own.x * 990.0) - 891.0 + h3(ivec3(int(own.x * 990.0), 41, 9)).x) / 99.0, in_ = stream(lipAt(z) - vec2(0.012, 0.0)).x, full = smoothstep(0.0, 0.085, in_), here = smoothstep(-0.022, 0.030, in_) * min(amount, 1.3); if (here < 0.08) { hide(); return; }
        float runs = 0.13, a = max(age - runs, 0.0), before = max(runs - age, 0.0), fold = vnoise(vec2(z * 26.0, 1.3 * left)), thin = vnoise(vec2(z * 58.0 + 7.0, 2.6 * left)), low = smoothstep(0.05, 0.17, a); if (sheet && (r.y > (0.50 + 0.62 * here) * smoothstep(0.0, 0.75, amount) || thin < low * mix(0.52, 0.22, min(here, 1.0)))) { hide(); return; }
        z += sheet ? 0.030 * (vnoise(vec2(z * 26.0 + 0.5, 1.3 * left)) - vnoise(vec2(z * 26.0 - 0.5, 1.3 * left))) * low : 0.010 * (vnoise(vec2(own.x * 91.0, 9.0 * a + 0.6 * u_water.x)) - 0.5);
        vec2 way = vec2(0.985, -0.172); float go = sheet ? 0.085 + 0.075 * fold + 0.10 * step(0.94, e.x) : 0.03, y = KERB_H + 0.004 - 0.018 * smoothstep(0.03, 0.0, before) - (0.12 * a + 4.905 * a * a); go *= 0.35 + 0.95 * full; vec2 g = vec2(0.457 + 0.176 * z, z) + way * (0.016 * (vnoise(vec2(z * 11.0, 0.5 * left)) - 0.65) * smoothstep(0.10, 0.0, before) + go * a - 0.42 * before + 0.002); if (y < roadHeight(g, pavement(g).x) - 0.004) { hide(); return; }
        vec3 p = vec3(g.x, y, g.y), fly = vec3(way.x * (before > 0.0 ? 0.42 : go), before > 0.0 ? 0.0 : -0.12 - 9.81 * a, way.y * 0.1); place(p - fly * 0.014, p, sheet ? mix(0.0100, 0.0185, e.y * (0.35 + 0.65 * full)) * mix(1.0, 0.76, low) : 0.0060, sheet ? mix(0.34, 0.24 + 0.55 * fold, smoothstep(0.0, 0.05, a)) * mix(1.0, 0.30, smoothstep(0.0, 0.10, before)) : 0.8, 0.30 * low * e.z, (sheet ? mix(0.66, 0.50, low) * mix(0.80, 1.20, full) * mix(0.55, 1.0, smoothstep(0.1, 0.7, amount)) : 0.8) * smoothstep(0.0, 0.14, age - 0.03 * r.z) * smoothstep(-0.03, 0.03, y)); return;
    }
    n -= KERB;
    if (n < BOIL) {      // it breaks where it lands, runs out over the grate's bars and goes down between them
        float every = mix(0.22, 0.75, own.x), now = u_water.x / every + 17.0 * own.y, t = fract(now), age = t * every; int turn = int(mod(floor(now), 65536.0)); vec3 r = roll(n, turn, 127), e = roll(n, turn, 128); if (amount <= 0.02 || own.z > 0.25 + 0.75 * min(amount, 1.0)) { hide(); return; }
        bool away = n % 5 == 0; float z = away ? 2.30 + 1.60 * r.x : 2.40 + 1.08 * r.x, heap = smoothstep(-0.015, 0.085, stream(lipAt(z) - vec2(0.012, 0.0)).x); if (r.z > (away ? 0.13 : 0.015) + heap) { hide(); return; } bool crosses = e.x > 0.42; vec2 g = vec2(0.457 + 0.176 * z, z) + vec2(0.985, -0.172) * (-0.006 + mix(0.022, 0.115, heap) * r.y * r.y) + (crosses ? vec2(0.97, -0.12) * mix(0.16, 0.62, e.z) : vec2(0.35, -0.60) * 0.22 * e.z) * age; float hop = crosses ? 0.0 : mix(0.0, 0.42, e.y * e.y * e.y), edge_ = pavement(g).x, y = roadHeight(g, edge_) + 0.002 + max(hop * age - 4.9 * age * age, 0.0);
        vec2 pit = TURN * g - vec2(0.86, 2.95); if (max(abs(pit.x) - 0.29, abs(pit.y) - 0.40) < 0.0) { vec2 hole = abs(fract(pit / vec2(0.145, 0.128) + 0.5) - 0.5) * vec2(0.145, 0.128) - vec2(0.024, 0.026); float in_ = min(hole.x, hole.y); y = in_ > 0.0 ? -0.012 - 1.6 * in_ - 60.0 * in_ * in_ : -0.004; }      // over a bar or down beside it
        float near = smoothstep(0.075, 0.0, pavement(g).x); vec3 p = vec3(g.x, y, g.y); place(p - vec3(0.014, 0.0, -0.004), p, mix(0.0085, mix(0.0130, 0.0275, heap), e.z * e.z) * (crosses ? 0.85 : 1.0), crosses ? 0.20 : 0.34, (0.12 + 0.60 * near * e.y), mix(0.40, 0.62, near) * smoothstep(0.0, 0.12, t) * smoothstep(1.0, 0.6, t)); return;
    }
    n -= BOIL; int which = n / EACH; n -= which * EACH; vec4 one = u_strikes[which]; float age = one.w; if (one.z <= 0.0 || age > 0.42) { hide(); return; }
    float strong = heavyAs(one), grown = sqrt(strong), edge = pavement(one.xy).x, serial = floor(mod(abs(one.x * 7919.0) + abs(one.y * 104729.0), 8191.0)); own = h3(ivec3(int(serial), 5, 77)); float low = own.x < 0.40 ? (edge < 0.0 ? 1.12 : 0.80) : 1.0, fades = exp(-age / 0.30) * smoothstep(0.0, 0.012, age);
    vec2 it = abs(TURN * one.xy - vec2(0.86, 2.95)) - vec2(0.29, 0.40); if (max(it.x, it.y) < 0.0) { hide(); return; }      // over the grate there is nothing to throw up
    vec3 at3 = vec3(one.x, edge < 0.0 ? KERB_H : roadHeight(one.xy, edge) + 0.002, one.y); vec2 lean = vec2(cos(6.2832 * own.z), sin(6.2832 * own.z)) * 0.30 * fract(own.x * 5.7); float up_ = mix(1.05, 1.60, own.y) * grown * low, wide_ = mix(0.40, 0.78, fract(own.y * 7.3)) * grown / low, root = 0.026 * grown;
    vec3 r = h3(ivec3(n, int(serial), 611)), e = h3(ivec3(n, int(serial), 613));
    if (n < ROUND * HIGH) {      // the wall, thick where it stands; it tears from its rim down and its rim gathers into beads
        int k = n % ROUND, h = n / ROUND; float th = 6.2832 * (float(k) + 0.8 * (r.x - 0.5)) / float(ROUND), lobe = lobes(th, serial), b = (float(h) + 0.6 * r.y) / float(HIGH), sends = min(age, 0.055), a = age - sends * (1.0 - b); vec2 to = vec2(cos(th), sin(th)); float side_ = 1.0 + dot(to, lean), rise = up_ * (0.45 + 1.35 * pow(lobe, 1.6)) * side_, go = wide_ * (0.75 + 0.55 * lobe) * side_;
        float y = rise * mix(0.40, 1.0, b) * a - 4.905 * a * a; if (y < -0.002) { hide(); return; } if (vnoise3(vec3(to * 4.0, b * 2.0) + serial) < b * b * (0.10 + 2.6 * age)) { hide(); return; } if (vnoise(vec2(th * 1.6 + 6.0 * own.y, serial)) < 0.24 + 1.2 * max(age - 0.05, 0.0)) { hide(); return; }
        float rr = root + go * mix(0.60, 1.12, b * b) * age; vec3 p = at3 + vec3(to.x * rr, max(y, 0.001), to.y * rr), fly = vec3(to.x * go, rise * mix(0.40, 1.0, b) - 9.81 * a, to.y * go); place(p - fly * 0.008, p, (h == HIGH - 1 ? mix(0.0055, 0.0125, e.x * e.x) : mix(0.0150, 0.0105, b) * (0.62 + 0.62 * vnoise(vec2(th * 3.1, serial + 4.0)))) * grown, h == HIGH - 1 ? 1.0 : mix(0.80, 0.30, b), h == HIGH - 1 ? 0.03 : 0.14 * pow(vnoise3(vec3(to * 9.0, b * 1.5) + serial), 4.0), fades * (h == HIGH - 1 ? 0.75 : mix(0.60, 0.34, b))); return;
    }
    n -= ROUND * HIGH;
    if (n < BEADS) {
        float th = 6.2832 * (r.x + float(n) / float(BEADS)), lobe = lobes(th, serial); vec2 to = vec2(cos(th), sin(th)); float side_ = 1.0 + dot(to, lean), rise = up_ * (0.55 + 1.45 * lobe + 0.35 * e.x) * side_, go = wide_ * (0.75 + 1.1 * r.y * r.y) * side_; vec3 fly = vec3(to.x * go, rise, to.y * go), p = at3 + vec3(to.x * root, 0.0, to.y * root) + fly * age - vec3(0.0, 4.905 * age * age, 0.0); if (p.y < at3.y || e.z > 0.4 + 0.5 * strong) { hide(); return; }
        place(p - (fly - vec3(0.0, 9.81 * age, 0.0)) * 0.003, p, mix(0.0055, 0.0135, r.z * r.z) * grown, 1.0, 0.0, smoothstep(0.01, 0.04, age)); return;
    }
    n -= BEADS; float since = age - 0.075; if (own.x < 0.45 || since < 0.0) { hide(); return; }      // the middle leaps back
    float k = float(n) / float(COLUMN - 1), rise = mix(0.60, 1.20, own.y) * grown * mix(0.30, 1.0, k), y = rise * since - 4.905 * since * since; if (y <= 0.0) { hide(); return; }
    vec3 p = at3 + vec3(lean.x * 0.3 * y, y, lean.y * 0.3 * y); place(p - vec3(0.0, 0.004, 0.0), p, (n == COLUMN - 1 ? 0.0135 : mix(0.0165, 0.0075, k)) * grown, 1.0, 0.0, 1.0);
}
"""
_PIECE = """
layout(location = 2) in vec2 vPixel;
layout(location = 4) in vec3 vPiece;
layout(location = 5) flat in vec4 vOf;
layout(location = 0) out vec4 field;
void main() {
    vec4 adds = liquidPiece(vPiece, vOf); if (adds.x <= 0.0) discard;
    if (texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), ivec2(u_street_size.xy) - 1), 0).w < vOf.y + REF - 0.03) discard;      // something stands before it
    field = adds;
}
"""
_SURFACE = """
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
// Clear water over what is already lit: the picture behind it bent by its own shape, the lamps in its skin and through its
// thick places, and white where air is beaten into it.
void main() {
    ivec2 px = ivec2(gl_FragCoord.xy), seen = clamp(ivec2(v_uv * u_street_size.xy), ivec2(0), ivec2(u_street_size.xy) - 1), least = px - seen, most = least + ivec2(u_street_size.xy) - 1; vec4 under = texelFetch(uUnder, px, 0);      // a target may be larger than what it shows
    vec2 ray = (vec2(seen) + 0.5 - 0.5 * u_street_size.xy) / u_street_size.x; vec3 clear_ = under.rgb + falls(seen, ray, texelFetch(uSkin, seen, 0).w, textureSize(uRain, 0).x < textureSize(uUnder, 0).x ? textureLod(uRain, v_uv, 0.0) : texelFetch(uRain, px, 0));      // the rain's picture may be the smaller one; one as large lies as this one does
    colour = vec4(clear_, 1.0); if (texelFetch(uLiquid, px, 0).x < 0.02) return;
    vec3 v = viewRay(ray), across = normalize(cross(vec3(0, 1, 0), v)), up = cross(v, across); if (dot(across, viewRay(vec2(0.1, 0.0)) - viewRay(vec2(0.0))) < 0.0) across = -across; if (up.y < 0.0) up = -up; float focal = u_street_eye.w * u_street_size.x;
    Liquid it = liquidAt(uLiquid, px, v, across, up, focal, REF); if (it.cover <= 0.0) return;
    vec3 n = it.normal, p = u_street_eye.xyz + v * it.far, q = p * 150.0; float nv = max(dot(n, -v), 0.03), edge = (fresnel(0.02, nv) + 0.12 * pow(1.0 - nv, 2.0)) * mix(0.35, 1.0, smoothstep(0.003, 0.018, it.thick)), per = focal / it.far; vec2 turn_ = vec2(dot(n, across), -dot(n, up)), bend = -turn_ * (0.55 * it.thick + 0.006) * per; float longest = mix(0.10, 0.035, smoothstep(0.2, 0.6, p.x)) * u_street_size.y; bend *= min(1.0, longest / max(length(bend), 1e-3));
    vec3 behind = texelFetch(uUnder, clamp(px + ivec2(bend), least, most), 0).rgb * exp(-it.thick * vec3(9.0, 6.5, 5.5)), mirror_ = reflect(v, n), bent = normalize(v - 0.45 * n), got = vec3(0.0), all_ = vec3(0.0), sky = mix(vec3(0.010, 0.016, 0.022), vec3(0.115, 0.146, 0.170), smoothstep(-0.30, 0.80, mirror_.y));
    float over_ = smoothstep(0.2, 0.6, p.x) * smoothstep(1.25, 1.10, p.x); vec3 other = vec3(0.0); vec2 far_ = turn_ * vec2(0.26, 0.20) * u_street_size.x; for (int i = 0; i < 6; ++i) other += min(texelFetch(uUnder, clamp(px + ivec2(far_ + 0.010 * u_street_size.x * vec2(cos(2.4 * float(i)), sin(2.4 * float(i))) * mix(1.0, 3.0, over_) * sqrt(float(i) + 0.5)), least, most), 0).rgb, vec3(mix(1.0, 0.22, over_))) / 6.0; sky = mix(sky, other, 0.50); float broken = 0.35 + 1.3 * mix(vnoise3(p * 46.0 + vec3(0.0, 9.0 * u_water.x, 0.0)), pow(vnoise3(p * vec3(95.0, 7.0, 95.0) + vec3(0.0, 7.0 * u_water.x, 0.0)), 2.0) * 1.3, over_);      // the street in its skin
    for (int i = 0; i < LAMPS; ++i) { vec3 l = LAMP[i].at - p; float away = length(l); l /= away; vec3 light = LIT(i) * PI * pow(LAMP[i].size / away, 2.0); if (i == 2) light *= smoothstep(-0.10, 0.40, p.x);      // the wall stands before that one
        if (i == 5 || i == 7) light = mix(light, dot(light, vec3(0.33)) * vec3(0.90, 1.0, 1.08), 0.6); vec3 half_ = normalize(l - v); float nl = max(dot(n, l), 0.0);
        got += light * (min(ggx(max(dot(n, half_), 0.0), 0.13) * smith(nv, max(nl, 1e-3), 0.13), 70.0) * fresnel(0.02, max(dot(half_, l), 0.0)) * nl * min(broken * broken, 1.4) + 1.8 * broken * smoothstep(0.002, 0.016, it.thick) * smoothstep(0.12, 0.62, nv) * pow(max(dot(bent, l), 0.0), 30.0)); sky += light * 0.36 * broken * broken * pow(max(dot(mirror_, l), 0.0), 9.0); all_ += light * (0.07 + 0.62 * nl); }
    got *= mix(1.0, 0.62, over_); sky *= mix(1.0, 0.8, over_); float air = it.air * smoothstep(0.0, 0.010, it.thick), bubbles = 0.35 + 0.55 * vnoise3(q + vec3(0.0, -90.0 * u_water.x, 0.0)) + 0.75 * vnoise3(q * 0.36 + vec3(0.0, -30.0 * u_water.x, 0.0)); all_ = mix(all_, dot(all_, vec3(0.33)) * vec3(0.90, 1.0, 1.08), 0.45); vec3 white = (all_ * 0.44 + vec3(0.024, 0.031, 0.037)) * bubbles, c = behind * (1.0 - edge) + sky * edge * 1.9 + got * 1.9; c = mix(c, white + 0.5 * got, 0.70 * air);
    colour = vec4(mix(clear_, c * clear(it.far), it.cover), 1.0);
}
"""
_CONSTANTS = (f"const float REF = {REF!r};\nconst int POUR = {POUR}, MOUND = {MOUND}, KERB_ = {KERB}, BOIL = {BOIL}, ROUND = {ROUND}, HIGH = {HIGH}, BEADS = {BEADS}, "
              f"COLUMN = {COLUMN}, EACH = {EACH};\n")
#: What the surface reads: the lit street, the field, what falling rain shows, and how far the street is.
SURFACE_SAMPLERS = ("uUnder", "uLiquid", "uRain", "uSkin")


def vertex_text() -> str:
    """The vertex stage of every piece."""
    return VERTEX_HEAD + _CONSTANTS + liquid.VERTEX_GLSL + _VERTEX.replace("MOUND + KERB +", "MOUND + KERB_ +").replace("n < KERB)", "n < KERB_)").replace("n -= KERB;", "n -= KERB_;")


def piece_text() -> str:
    """The fragment that adds a piece to the field."""
    return FRAGMENT_HEAD + _CONSTANTS + liquid.PIECE_GLSL + _PIECE


def surface_text() -> str:
    """The water itself and the falling rain over the lit street (full frame: where there is no water it hands the street on)."""
    return HEAD + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SURFACE_SAMPLERS)) + LIT_GLSL + _CONSTANTS + liquid.SURFACE_GLSL + FALL_GLSL + _SURFACE


__all__ = ["PIECES", "REF", "SURFACE_SAMPLERS", "piece_text", "surface_text", "vertex_text"]
