// The live half: water over the kept street. uStreet rgb + live share, uSkin normal.xz film t, uReachA/B, uMirror rgb + far (mipped)
layout(binding=0) uniform sampler2D uStreet; layout(binding=1) uniform sampler2D uSkin; layout(binding=2) uniform sampler2D uReachA; layout(binding=3) uniform sampler2D uReachB; layout(binding=4) uniform sampler2D uMirror;
uniform float uTime; uniform float uRain; uniform float uStir;
vec2 project(vec3 v) { v.yz = vec2(v.y * cos(PITCH) + v.z * sin(PITCH), v.z * cos(PITCH) - v.y * sin(PITCH)); return vec2(v.x, -v.y) / max(v.z, 1e-3) * FOCAL; }
// A drop's rings: waves let go at one point, the short ones ahead; its slope at q, `age` seconds after.
vec2 ring(vec2 q, float age, float size, float px) {
    float turn_ = atan(q.y, q.x), r = length(q) * (1.0 + 0.05 * sin(turn_ * 3.0 + size * 90.0) + 0.03 * sin(turn_ * 5.0 - size * 40.0)), speed = 0.26 + 0.6 * size, front = speed * age, wide = 0.012 + 0.10 * front;
    float behind = front - r; if (behind < -0.02 || behind > 0.05 + 0.75 * front) return vec2(0.0);
    float len = 0.020 + 0.050 * size + 0.030 * front, k = 2.0 * PI / len;
    float seen = 1.0 - smoothstep(0.12, 0.28, px / len);
    float shape = smoothstep(-0.006, 0.006, behind) * exp(-behind / (0.22 * front + 0.010));
    float high = size * 1.35 * exp(-age * 2.4) * smoothstep(0.0, 0.03, age) / sqrt(1.0 + r * 22.0);
    return q / max(r, 1e-4) * cos(k * behind) * shape * high * seen;
}
vec2 rainSlope(vec2 p, float px) {
    vec2 s = vec2(0.0);
    for (int layer = 0; layer < 3; ++layer) {
        float cell = layer == 0 ? 0.36 : layer == 1 ? 0.21 : 0.13, period = layer == 0 ? 1.15 : layer == 1 ? 0.80 : 0.55; vec2 g = p / cell + float(layer) * 0.37; ivec2 c = ivec2(floor(g));
        for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) {
            ivec2 at = c + ivec2(x, y); vec3 h = h3(ivec3(at, 90 + layer)); float turn = uTime / period + h.z, n = floor(turn), age = (turn - n) * period;
            vec3 d = h3(ivec3(at, int(n) * 3 + 200 + layer)); if (d.z > uRain) continue;
            s += ring((g - vec2(at) - 0.1 - 0.8 * d.xy) * cell, age, (layer == 0 ? 0.30 : layer == 1 ? 0.20 : 0.13) * (0.35 + 0.65 * d.z / max(uRain, 1e-3)), px);
        }
    }
    return s;
}
vec2 shiver(vec2 p, float px) {     // the water's skin under wind and drizzle: waves of every length from every side, each in patches of its own
    vec2 s = vec2(0.0); float len = 0.55, a = 0.0085;
    for (int i = 0; i < 8; ++i) { float th = float(i) * 2.399 + 0.6 + 1.1 * (vnoise(p * 0.7 / len + float(i) * 5.0) - 0.5); vec2 d = vec2(cos(th), sin(th)); float k = 2.0 * PI / len, w = sqrt(9.81 * k + 7.3e-5 * k * k * k), patch_ = smoothstep(0.25, 0.75, vnoise(p * 0.45 / len + float(i) * 3.7 + 0.1 * uTime));
        s += d * a * patch_ * cos(dot(p, d) * k - w * uTime * 0.6 + float(i) * 1.7 + 5.0 * vnoise(p * 0.8 / len + float(i))) * (1.0 - smoothstep(0.2, 0.5, px / len)); len *= 0.66; a *= 1.02; }
    return s * uStir;
}
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy) + uAt; if (any(greaterThanEqual(at, uSize))) return;
    vec2 px = (vec2(at) + 0.5 - 0.5 * vec2(uSize)) / float(uSize.x);
    vec4 street = texelFetch(uStreet, at, 0), skin = texelFetch(uSkin, at, 0), ra = texelFetch(uReachA, at, 0), rb = texelFetch(uReachB, at, 0);
    vec3 c = street.rgb;
    if (street.a > 0.0 && skin.w < 79.0) {
        vec3 v = viewRay(px), p = EYE + v * skin.w; float t = skin.w, reach[LAMPS];
        float n_ = max(street.a, 1e-3); reach[6] = rb.z; reach[7] = rb.w; reach[0] = ra.x; reach[1] = ra.y; reach[2] = ra.z; reach[3] = ra.w; reach[4] = rb.x; reach[5] = rb.y;
        float foot = t / float(uSize.x) / FOCAL, away = foot / max(-v.y, 0.03);
        float film = skin.z, wet = mix(0.25, 1.0, film);
        vec2 water = (rainSlope(p.xz, mix(foot, away, 0.8)) + shiver(p.xz, mix(foot, away, 0.8))) * wet;
        vec3 n0 = vec3(skin.x, sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)), skin.y);
        vec3 n = normalize(mix(n0, vec3(0, 1, 0), 0.86 * film) - vec3(water.x, 0.0, water.y));
        if (dot(n, v) > -0.02) n = normalize(n - v * (dot(n, v) + 0.02));
        float a = mix(0.19, 0.095, film); a = max(a * a, 0.006); float nv = max(dot(n, -v), 0.02);
        vec3 got = vec3(0.0);
        for (int i = 0; i < LAMPS; ++i) {
            vec3 to = LAMP[i].at - p; float far = length(to); to /= far; float nl = dot(n, to); if (nl <= 0.0 || reach[i] <= 0.0) continue;
            float wide = min(a + 0.5 * LAMP[i].size / far, 1.0); vec3 h = normalize(to - v);
            got += LAMP[i].light * PI * pow(LAMP[i].size / far, 2.0) * clear(far) * (ggx(max(dot(n, h), 0.0), wide) * smith(nv, nl, a) * fresnel(0.04, max(dot(h, to), 0.0)) * nl * reach[i] / n_);
        }
        // everything else: the mirrored picture, read where this slope looks
        vec3 w = reflect(v, n); w.y = abs(w.y);
        vec2 uv = px / 1.15 * vec2(1.0, float(uSize.x) / float(uSize.y)) + 0.5;
        float far = textureLod(uMirror, uv, 3.0).a; vec3 X = p + w * far - vec3(EYE.x, -EYE.y, EYE.z); X.y = -X.y;
        vec2 to = project(X) / 1.15 * vec2(1.0, float(uSize.x) / float(uSize.y)) + 0.5;
        float lod = log2(max(a * 1.1 * float(textureSize(uMirror, 0).x) * FOCAL * 0.5, 1.0));
        // wide in the direction the eye looks along the ground, so a few reads down the column
        vec3 m = vec3(0.0); for (int i = -2; i <= 2; ++i) m += textureLod(uMirror, to + vec2(0.0, float(i) * a * 0.55), lod).rgb * (i == 0 ? 0.3 : abs(i) == 1 ? 0.22 : 0.13);
        got += m * (fresnel(0.04, nv) * (1.0 - 0.6 * a));
        c += got * clear(t) * street.a;
    }
    imageStore(uOut, at, vec4(c, 1.0));
}
