layout(std140, binding = 16) uniform RibbonSmokeCarry {
    uvec4 u_srpss_compute;
    vec4 uSmokeAir;
    vec4 uSmokeLife;
    vec4 uSmokeMoved;
    vec4 uSmokeWhirls[4];
} blk_RibbonSmokeCarry;

const int SMOKE_ROWS = 384, SMOKE_COLUMNS = 64, SMOKE_WICKS = 4, SMOKE_EVERY = 2, SMOKE_WHIRLS = 4;
const int SMOKE_ROUND = 1048576, SMOKE_MOST_DUE = 120;
const float SMOKE_STEP = 0.016666666666666666, SMOKE_WHIRL_LIFE = 7.5, SMOKE_WHIRL_RISE = 0.7;
const float SMOKE_EDDY_SHARE = 0.8, SMOKE_SETTLE = 0.4;
const float SMOKE_LIGHT_UP = 0.3, SMOKE_DIE_DOWN = 0.35;
// A point: its place and how much smoke; how it moves and the step it was born; its colour. It takes
// nothing of its wick's own speed: that jumps with the music, and lines let go at different speeds pile up in bars.
struct SmokePoint { vec4 place; vec4 drift; vec4 colour; };
struct SmokeWick { vec4 now; vec4 before; vec4 colour; vec4 ride; };   // ride: what the mode keeps of it, its serial
int smokeAt(int wick, int row, int column) { return (wick * SMOKE_ROWS + row) * SMOKE_COLUMNS + column; }
layout(std430, binding = 1)  buffer SmokePoints { SmokePoint points[]; } blk_SmokePoints;
layout(std430, binding = 2) readonly buffer SmokeSources { vec4 let_go[SMOKE_WHIRLS]; SmokeWick wicks[]; } blk_SmokeSources;

vec3 smokeWay(ivec3 cell) {
    uvec3 v = uvec3(cell) * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return vec3(v >> 8u) / 8388608.0 - 1.0;
}
vec4 smokeNoise(vec3 p) {
    ivec3 cell = ivec3(floor(p));
    vec3 f = p - vec3(cell), s = f * f * f * (f * (f * 6.0 - 15.0) + 10.0), ds = 30.0 * f * f * (f * (f - 2.0) + 1.0);
    vec4 sum = vec4(0.0);
    for (int i = 0; i < 8; ++i) {
        ivec3 o = ivec3(i & 1, (i >> 1) & 1, i >> 2);
        vec3 d = f - vec3(o), way = smokeWay(cell + o), w = mix(1.0 - s, s, vec3(o)), dw = mix(-ds, ds, vec3(o));
        float value = dot(way, d), share = w.x * w.y * w.z;
        sum += vec4(way * share + value * vec3(dw.x * w.y * w.z, w.x * dw.y * w.z, w.x * w.y * dw.z), value * share);
    }
    return sum;
}

// The curl of a potential, so the air has no divergence: smoke thins by stretching and by nothing else. Most of it turns in
// the plane of the wind and the rise; the other two parts tip the sheets out of it.
vec3 smokeCurl(vec3 p, float time, float fine) {
    vec3 sum = vec3(0.0), moved = vec3(p.xy - blk_RibbonSmokeCarry.uSmokeMoved.xy, p.z);
    const vec3 SCALE = vec3(0.21, 0.52, 1.25);
    vec3 strength = vec3(3.2, 0.7, 0.07 * fine), stir = vec3(0.09, 0.2, 0.45);
    for (int i = 0; i < 3; ++i) {
        vec3 q = moved * SCALE[i] + vec3(17.0 * float(i), 9.0 * float(i), stir[i] * time);
        float k = strength[i] * SCALE[i];
        vec3 z = smokeNoise(q).xyz * k;
        sum += vec3(z.y, -z.x, 0.0);
        if (i == 2) break;
        vec3 x = smokeNoise(q + 31.7).xyz * k * 0.5, y = smokeNoise(q + 88.3).xyz * k * 0.5;
        sum += vec3(-y.z, x.z, y.x - x.y);
    }
    return sum;
}
vec3 smokeAir(vec3 p, float age, int now) {
    // It slides off its wick the way the wind goes, still in the wick's own shape; the lift and the eddies take it over.
    float loose = 1.0 - exp(-age / blk_RibbonSmokeCarry.uSmokeLife.y);
    loose *= loose;
    vec3 v = smokeCurl(p, blk_RibbonSmokeCarry.uSmokeMoved.z, blk_RibbonSmokeCarry.uSmokeLife.z) * blk_RibbonSmokeCarry.uSmokeAir.z * loose;
    v.xy += vec2(blk_RibbonSmokeCarry.uSmokeAir.y, blk_RibbonSmokeCarry.uSmokeAir.x * (0.15 + 0.85 * loose));
    for (int i = 0; i < SMOKE_WHIRLS; ++i) {
        vec4 whirl = blk_RibbonSmokeCarry.uSmokeWhirls[i];
        if (whirl.w <= 0.0) continue;
        float t = float((now - int(whirl.x) + SMOKE_ROUND) % SMOKE_ROUND) * SMOKE_STEP;
        if (t > SMOKE_WHIRL_LIFE) continue;
        // It goes where the smoke let go beside it goes: slowly up at first (the lift of ``loose``, summed over its age).
        float eased = t - 2.0 * blk_RibbonSmokeCarry.uSmokeLife.y * (1.0 - exp(-t / blk_RibbonSmokeCarry.uSmokeLife.y)) + 0.5 * blk_RibbonSmokeCarry.uSmokeLife.y * (1.0 - exp(-2.0 * t / blk_RibbonSmokeCarry.uSmokeLife.y));
        vec3 r = p - (blk_SmokeSources.let_go[i].xyz + vec3(blk_RibbonSmokeCarry.uSmokeAir.y * t, blk_RibbonSmokeCarry.uSmokeAir.x * (0.15 * t + 0.85 * eased), 0.0));
        float near = exp(-(dot(r.xy, r.xy) + 0.4 * r.z * r.z) / (2.0 * whirl.w * whirl.w));
        float turn = 2.2 * whirl.z * near * (1.0 - exp(-t / SMOKE_WHIRL_RISE)) * exp(-t / 4.0) * (1.0 - smoothstep(0.7, 1.0, t / SMOKE_WHIRL_LIFE));
        v += vec3(-r.y, r.x, 0.0) * turn;
    }
    return v;
}

layout(local_size_x = 64) in;
void main() {
    int column = int(gl_GlobalInvocationID.x), row = int(gl_GlobalInvocationID.y), wick = int(gl_GlobalInvocationID.z);
    int at = smokeAt(wick, row, column), now = int(blk_RibbonSmokeCarry.u_srpss_compute.x), last = int(blk_RibbonSmokeCarry.u_srpss_compute.y), due = now - last;
    SmokePoint point = blk_SmokePoints.points[at];
    if (blk_RibbonSmokeCarry.u_srpss_compute.z != 0u || due < 0 || due > SMOKE_MOST_DUE) { point.place.w = 0.0; point.drift.w = -1.0; due = 1; last = now - 1; }
    SmokeWick source = blk_SmokeSources.wicks[wick * SMOKE_COLUMNS + column];
    // The one step of these this line is born at, if any: the oldest is then written over.
    int first = 0;
    for (int k = 1; k <= due; ++k) {
        int step_ = last + k;
        if (step_ % SMOKE_EVERY != 0 || (step_ / SMOKE_EVERY) % SMOKE_ROWS != row) continue;
        first = k;
        float share = float(k) / float(due);
        bool there = source.now.w > 0.0 && source.before.w > 0.0;
        point.place = vec4(mix(source.before.xyz, source.now.xyz, share), there ? mix(source.before.w, source.now.w, share) : 0.0);
        point.colour = source.colour;
        point.drift = vec4(0.0, 0.0, 0.0, float(step_ % SMOKE_ROUND));
    }
    if (point.place.w > 0.0) {
        int born = int(point.drift.w);
        for (int k = first; k <= due; ++k) {
            int step_ = last + k;
            float age = float(((step_ % SMOKE_ROUND) - born + SMOKE_ROUND) % SMOKE_ROUND) * SMOKE_STEP;
            if (age > blk_RibbonSmokeCarry.uSmokeLife.x) { point.place.w = 0.0; break; }
            vec3 v = smokeAir(point.place.xyz, age, step_);
            v.y = max(v.y, (0.05 - point.place.y) * 4.0);   // it rolls out over the floor, never through it
            if (k > first) point.place.xyz += v * SMOKE_STEP;
            point.drift.xyz = v;
        }
    }
    blk_SmokePoints.points[at] = point;
}
