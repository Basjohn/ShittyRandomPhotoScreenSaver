"""The fine part of Concrete Rain's thrown water: churn and spray where the pour lands, beads over the kerb,
each a stroke from where it was to where it is on its own flight. What holds together is ``concrete_liquid``'s.
Everything follows from the clock."""
from __future__ import annotations

from rendering.gl_programs.concrete_rain import VERTEX_HEAD

#: The pour's low white water, its spray and the haze over it, the beads over the kerb.
CHURNING, SPRAYING, HAZE, SPILLING = 520, 420, 34, 110
DRAWS = {"pour": CHURNING + SPRAYING + HAZE + SPILLING}
_COUNTS = (f"const int CHURNING = {CHURNING}, SPRAYING = {SPRAYING}, HAZE = {HAZE}, SPILLING = {SPILLING};\n")
_AROUND = """
// What thrown water shows of the lamps: a little of each from every side, and more of one that stands behind it.
vec3 around(vec3 p, vec3 v, vec4 ra, vec4 rb, float cool) {
    vec3 sum = vec3(0.050, 0.066, 0.080);
    for (int i = 0; i < LAMPS; ++i) { vec3 to = LAMP[i].at - p; float far = length(to), c = max(dot(to / far, v), 0.0); c *= c; sum += LIT(i) * PI * pow(LAMP[i].size / far, 2.0) * (0.07 + 0.55 * c * c) * (i < 4 ? ra[i] : rb[i - 4]); }
    return mix(sum, dot(sum, vec3(0.33)) * vec3(0.86, 1.02, 1.16), cool);
}
"""
_POUR = """
void main() {
    int n = gl_InstanceIndex; vPlace = vec3(0.0); vLight = vec4(0.0); vBody = 0.0; float amount = u_pour.x; if (amount <= 0.02) { hide(); return; }
    float much = sqrt(clamp(amount, 0.12, 1.5)), speed = pourSpeed(amount), lasts = pourFalls(speed); vec3 own = roll(n, 0, 95), eye = u_street_eye.xyz;
    vec2 out_ = normalize(LIP_WAY.xz), side = vec2(out_.y, -out_.x), foot = pourFoot(amount); float focal = u_street_eye.w * u_street_size.x;
    vec4 ra = vec4(0.8), rb = vec4(0.8);
    if (n < CHURNING) {      // it breaks and runs out: lumps and threads, low, most of them the way it came
        float every = mix(0.16, 0.42, own.x), now = clockTurns(SECONDS, 1.0 / every, 17.0 * own.y), t = fract(now), age = t * every; int turn = int(mod(floor(now), 65536.0)); vec3 r = roll(n, turn, 98), e = roll(n, turn, 99);
        if (e.z > 0.35 + 0.65 * min(amount, 1.0)) { hide(); return; }
        float th = 6.2832 * r.x, near = sqrt(r.y); vec2 way = normalize(vec2(cos(th), sin(th)) + out_ * 0.75), at = foot + (vec2(cos(th), sin(th)) * vec2(0.072) * near + out_ * 0.13 * r.z * r.z) * much; float fast = mix(0.20, 1.25, e.x * e.x) * (0.6 + 0.6 * dot(way, out_)) * much; bool lump = n % 5 != 0;
        float slow = age / (1.0 + 1.6 * age); vec2 g = at + way * fast * slow; float hop = lump ? mix(0.10, 0.75, e.y * e.y) * much : mix(0.0, 0.25, e.y * e.y), y = max(hop * age - 4.9 * age * age, 0.0) + 0.002; vec3 p = vec3(g.x, KERB_H + y, g.y), v = p - eye; float far = length(v); v /= far;
        vec3 light = around(p, v, ra, rb, 0.72); float fade = smoothstep(0.0, 0.12, t) * (1.0 - t) * smoothstep(0.55, 0.05, length(g - foot)); vPlace.z = lump ? 0.0 : 0.0;
        if (lump) { float wide = mix(0.0025, 0.0125, r.z * r.z) * much; vec3 q = p + vec3(way.x, 0.0, way.y) * wide * 1.4; p.y += wide * 0.9; stroke(pixelOf(p), pixelOf(q), wide * focal / far); vPlace.z = 0.9; vBody = 0.16 * fade; vLight = vec4(light * mix(0.34, 0.12, r.z) * fade, far - 0.05); }
        else { vec2 turn_ = way * cos(1.2 * (r.z - 0.5)) + vec2(-way.y, way.x) * sin(2.2 * (r.z - 0.5)); vec3 q = p - vec3(turn_.x, -0.10, turn_.y) * mix(0.003, 0.012, e.y); float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0006, 0.0019, r.z * r.z) * focal / far); vLight = vec4(light * thin * fade * (0.30 + 2.6 * pow(e.x, 6.0)), far - 0.05); }
        return;
    }
    n -= CHURNING;
    if (n < SPRAYING) {      // drops thrown clear, a few of them far
        float every = mix(0.22, 0.50, own.x), now = clockTurns(SECONDS, 1.0 / every, 19.0 * own.y), age = fract(now) * every; int turn = int(mod(floor(now), 65536.0)); vec3 r = roll(n, turn, 100), e = roll(n, turn, 101);
        if (e.z > 0.25 + 0.75 * min(amount, 1.0)) { hide(); return; }
        float th = 6.2832 * r.x, go = mix(0.12, 1.55, pow(r.y, 2.2)) * much, rise = mix(0.25, 1.75, pow(r.z, 1.8)) * much; vec2 way = vec2(cos(th), sin(th)) + out_ * 0.45, at = foot + vec2(cos(th), sin(th)) * 0.05 * e.x * much; vec3 fly = vec3(way.x * go, rise, way.y * go);
        vec3 p = vec3(at.x, KERB_H, at.y) + fly * age - vec3(0.0, 4.9 * age * age, 0.0), q = p - (fly - vec3(0.0, 9.8 * age, 0.0)) * mix(0.001, 0.005, e.y * e.y), v = p - eye; float far = length(v); v /= far; if (p.y < KERB_H) { hide(); return; }
        float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0006, 0.0021, pow(e.x, 3.0)) * focal / far); vPlace.z = 0.3; vLight = vec4(around(p, v, ra, rb, own.z < 0.4 ? 0.1 : 0.75) * thin * mix(0.22, 2.4, pow(e.y, 5.0)), far - 0.02); return;
    }
    n -= SPRAYING;
    if (n < SPILLING) {      // over the kerb it hangs in threads and beads, most of it before the grate
        float every = mix(0.20, 0.30, own.x), now = clockTurns(SECONDS, 1.0 / every, 23.0 * own.y), age = fract(now) * every; int turn = int(mod(floor(now), 65536.0)); vec3 r = roll(n, turn, 104), e = roll(n, turn, 105); float line = floor(own.z * 74.0), z = 2.05 + 2.6 * (line + 0.35 * (r.x - 0.5) + 0.8 * h3(ivec3(int(line), 9, 9)).x) / 74.0, much_ = 0.16 + 1.0 * exp(-pow((z - 2.86) / 0.42, 2.0));
        if (roundNoise(vec2(BORN(5.0), line * 3.7)) > 0.25 + 0.62 * much_ * min(amount, 1.2)) { hide(); return; }
        vec2 way = vec2(0.985, -0.172), at = vec2(0.457 + 0.176 * z - 0.030, z); float go = mix(0.16, 0.34, e.x) * (0.6 + 0.5 * much_), was = max(age - mix(0.012, 0.045, r.y), 0.0); vec3 lip = vec3(at.x, KERB_H - 0.004, at.y), fly = vec3(way.x * go, -0.10, way.y * go), p = lip + fly * age - vec3(0.0, 4.905 * age * age, 0.0), q = lip + fly * was - vec3(0.0, 4.905 * was * was, 0.0), v = p - eye; float far = length(v); v /= far; if (p.y < 0.0) { hide(); return; }
        float thin = stroke(pixelOf(q), pixelOf(p), mix(0.0006, 0.0022, r.z * r.z) * focal / far); vLight = vec4(around(p, v, ra, rb, 0.55) * thin * (0.10 + 2.2 * pow(e.y, 6.0)) * (0.5 + 0.8 * much_), far - 0.05); return;
    }
    n -= SPILLING;      // and the finest hangs over it
    float every = mix(0.9, 1.6, own.x), now = clockTurns(SECONDS, 1.0 / every, 7.0 * own.y), t = fract(now); vec3 r = roll(n, int(mod(floor(now), 65536.0)), 102); vec3 p = vec3(foot.x, KERB_H + 0.03, foot.y) + vec3(out_.x, 0.0, out_.y) * (0.05 + 0.22 * t * r.x) + vec3(r.x - 0.5, 0.10 * r.y + 0.10 * t, r.z - 0.5) * vec3(0.30, 1.0, 0.20), v = p - eye; float far = length(v); v /= far;
    stroke(pixelOf(p), pixelOf(p) + vec2(0.5, 0.0), mix(0.05, 0.12, r.y) * focal / far); vPlace.z = 1.0; vLight = vec4(around(p, v, ra, rb, 0.7) * 0.010 * much * sin(3.1416 * t), far - 0.10);
}
"""

def vertex_text(name: str) -> str:
    """The vertex stage of one of ``DRAWS`` (the fragment is the rain's, ``concrete_rain.light_text``)."""
    return VERTEX_HEAD + _COUNTS + _AROUND + {"pour": _POUR}[name]


__all__ = ["DRAWS", "vertex_text"]
