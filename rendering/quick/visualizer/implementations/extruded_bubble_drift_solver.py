"""Extruded Bubble's free drift: the compute sources the native drift passes are built from, and the output layout.

The chains', snow's and specks' material history is integrated on the GPU from the logical tick's step log
(``widgets/spotify_visualizer/extruded_bubble_drift_log``), by the arithmetic of ``MaterialPaths`` /
``ProceduralOffsets`` (the CPU reference). The native route runs it (``rendering/native/extruded_bubble_drift.py``
builds its compute texts from ``CHAIN_COMPUTE``, ``CLOUD_COMPUTE`` and ``PAIR_CHECK_COMPUTE`` here); the output keeps
the layout the bead and speck shaders read (``ebMaterialDrift``: chain rows, then snow, then specks, ``drift_layout``).

No shader here uses a 64-bit float, on any backend (D4, ``Docs/Future_Work/Native_Core_P3_Decisions.md``). The
float64 work is done once on the logical side and published: each chain's knot decision per step (how many knots
its row moves, its shift and phase offset: the reference's own ``KnotClock``), the field's growing phase
arguments reduced mod 2 pi, and the clouds' travel as a float pair (each family rides its own layer's travel
and speed: the chains the microbubbles', snow and specks the particles'). The per-mote progress ``fract(seed + travel x carry /
span + phase offset)`` is rebuilt from pairs of floats (an exact two-product from Veltkamp halves, ``precise`` so
the compiler may not reorder or contract it; not ``fma``, which HLSL cannot keep fused): the quotient arrives as a
pair in the mote's geometry, the seed as a head the pair is rebuilt from, the phase offset is kept as a pair.
Positions and displacement are float32, as the draws read them.
"""
from __future__ import annotations

import math
import struct

import numpy as np

from core.constants.extruded_bubble_world import WORLD_UNIT
from widgets.spotify_visualizer import extruded_bubble_drift as drift
from widgets.spotify_visualizer.extruded_bubble_drift_log import KNOT_DECISION_BYTES, STEP_FLOATS, STEP_INDEX, float_pair
from widgets.spotify_visualizer.extruded_bubble_material_paths import PATH_NODES

# Storage bindings used only inside the solver's dispatches (each restored afterwards), and the uniform block's
# (apart from them: one binding namespace on Vulkan).
_STEPS, _GEOMETRY, _STATE, _AUX, _OUT, _OLD_GEOMETRY, _BLOCK = 8, 9, 10, 11, 12, 13, 14
# DriftDispatch in std140: eleven ints, a float, a vec2 at offset 48; 64 bytes.
_DISPATCH_BLOCK = struct.Struct("<11if2f8x")
_CLOUD_GROUP = 256
_R = STEP_INDEX
# The uploaded steps are float32 copies of the float64 records (every field the programs read is exactly a float32
# value or a small count); in the serial's place each carries where its knot decisions begin in the upload.
_KNOT_START = _R["serial"]
_KNOT_WORDS = KNOT_DECISION_BYTES // 4

_PAIRS_GLSL = """
// Error-free float32 transforms (precise: evaluated as written, never reordered or contracted).
vec2 twoSum(float a, float b) {
    precise float s = a + b;
    precise float v = s - a;
    precise float e = (a - (s - v)) + (b - v);
    return vec2(s, e);
}
vec2 fastTwoSum(float a, float b) {
    precise float s = a + b;
    precise float e = b - (s - a);
    return vec2(s, e);
}
// Dekker's exact product from Veltkamp halves (adds and multiplies only): fma is not one fused operation on every
// backend (HLSL has no float fma; qsb's HLSL turns it into mad, which may round twice).
vec2 split(float a) {
    precise float c = 4097.0 * a;
    precise float high = c - (c - a);
    precise float low = a - high;
    return vec2(high, low);
}
vec2 twoProd(float a, float b) {
    precise float p = a * b;
    vec2 x = split(a), y = split(b);
    precise float e = ((x.x * y.x - p) + x.x * y.y + x.y * y.x) + x.y * y.y;
    return vec2(p, e);
}
vec2 mulPair(vec2 x, vec2 y) {
    vec2 p = twoProd(x.x, y.x);
    precise float lo = p.y + (x.x * y.y + x.y * y.x);
    return fastTwoSum(p.x, lo);
}
// The fractional part of x + y + z as a pair: x of any size, y and z pairs within [0, 1].
vec2 fractSum(vec2 x, vec2 y, vec2 z) {
    precise float n = floor(x.x);
    precise float head = x.x - n;
    vec2 a = twoSum(head, y.x);
    vec2 b = twoSum(a.x, z.x);
    precise float lo = (((x.y + y.y) + z.y) + a.y) + b.y;
    vec2 s = twoSum(b.x, lo);
    precise float m = floor(s.x);
    if (s.x == m && s.y < 0.0) m -= 1.0;
    precise float h = s.x - m;
    return fastTwoSum(h, s.y);
}
"""

_VELOCITY_GLSL = f"""
const float TAU = {2.0 * math.pi!r};
float stepValue(int step, int field) {{ return uintBitsToFloat(steps[step * {STEP_FLOATS} + field]); }}
vec3 stepVec(int step, int field) {{
    return vec3(stepValue(step, field), stepValue(step, field + 1), stepValue(step, field + 2));
}}
// sin's argument brought into [-pi, pi) first: both terms are bounded (the phase argument arrives reduced).
float sinBounded(float x) {{ return sin(x - TAU * floor(x / TAU + 0.5)); }}
// extruded_bubble_drift.velocity: the canonical drift field, kinds in DRIFT_DIRECTIONS order.
vec3 driftVelocity(int kind, vec3 world, float phase, int step, vec3 direction, vec3 across, vec3 depthAxis,
                   vec3 origin, float amount) {{
    float meander = kind == 0 ? 1.0 : {drift._STEERED_WANDER};
    float wander = meander * amount * 0.05 * (sinBounded(stepValue(step, {_R['angle_wander']}) + phase)
                                              + 0.6 * sinBounded(stepValue(step, {_R['angle_wander_2']}) + 2.1 * phase));
    float deep = meander * amount * 0.015 * sinBounded(stepValue(step, {_R['angle_deep']}) + 1.7 * phase);
    vec3 directed = vec3(0.0);
    if (kind == 1) directed = amount * (-{drift._STEER_SPEED} * across);
    else if (kind == 2) directed = amount * ({drift._STEER_SPEED} * across);
    else if (kind == 3) directed = amount * ({drift._STEER_SPEED} * sqrt(0.5) * (across + depthAxis));
    else if (kind == 6) directed = amount * ({drift._RANDOM_SPEED} * (cos(phase) * across + sin(phase) * depthAxis));
    else if (kind == 4 || kind == 5) {{
        float sway = {drift._SWISH_SPEED} * sinBounded(stepValue(step, {_R['angle_swish']}) - 0.35 * sin(phase));
        directed = amount * sway * (kind == 4 ? across : depthAxis);
    }} else if (kind == 7 || kind == 8) {{
        vec3 r = world - origin;
        vec3 radial = r - dot(r, direction) * direction;
        float distance = length(radial);
        radial = distance < {1e-3 * WORLD_UNIT} ? cos(phase) * across + sin(phase) * depthAxis : radial / distance;
        vec3 tangent = cross(direction, radial);
        float sign = kind == 8 ? 1.0 : -1.0;
        directed = amount * (sign * {drift._SWIRL_SPEED} * tangent + {drift._SWIRL_WIDEN} * radial);
    }}
    return across * wander + depthAxis * deep + directed;
}}
"""

_COMMON = f"""#version 460 core
layout(std430, binding = {_STEPS}) readonly buffer DriftSteps {{ uint steps[]; }};
// One block for every dispatch value (Vulkan GLSL has no loose uniforms); _dispatch_block packs it.
layout(std140, binding = {_BLOCK}) uniform DriftDispatch {{
    int uFirstStep;
    int uStepCount;
    int uFresh;            // 1: the history starts here (zero state)
    int uRebase;           // 1: a geometry edit; continue the old history onto the new geometry first
    int uOutOffset;        // first vec4 of this family in the shaders' ebMaterialDrift
    int uOldRows;          // chains: paths that already have history (rows past it start fresh)
    int uKnotBase;         // chains: first word of the uploaded knot decisions
    int uCapacity;         // clouds: motes in the geometry
    int uOldCount;         // clouds: motes alive before this dispatch's first step
    int uCountField;       // clouds: the step field holding this family's mote count
    int uAmountField;      // clouds: the step field holding this family's signed amount
    float uCarry;          // clouds: the family's stream carry
    vec2 uLastTravel;      // clouds: travel of the last step applied before this dispatch, as a pair
}};
"""

CHAIN_COMPUTE = _COMMON + f"""
layout(local_size_x = {PATH_NODES}) in;
layout(std430, binding = {_GEOMETRY}) readonly buffer Geometry {{ vec4 geometry[]; }};
layout(std430, binding = {_OLD_GEOMETRY}) readonly buffer OldGeometry {{ vec4 oldGeometry[]; }};
layout(std430, binding = {_STATE}) buffer Knots {{ vec4 knots[]; }};
layout(std430, binding = {_AUX}) buffer Paths {{ vec4 paths[]; }};      // (shift, phase offset) after the last step
layout(std430, binding = {_OUT}) writeonly buffer Out {{ vec4 outDrift[]; }};
shared vec3 sDisplacement[{PATH_NODES}];
{_VELOCITY_GLSL}
void main() {{
    int path = int(gl_WorkGroupID.x), knot = int(gl_LocalInvocationID.x), node = path * {PATH_NODES} + knot;
    bool existing = uFresh == 0 && path < uOldRows;
    vec3 displacement = existing ? knots[node].xyz : vec3(0.0);
    vec2 clock = existing ? paths[path].xy : vec2(0.0);
    float shift = clock.x, phaseOffset = clock.y;
    vec4 g0 = geometry[path * 3], g1 = geometry[path * 3 + 1];
    vec3 start = g0.xyz, end = g1.xyz;
    float span = g0.w, carry = g1.w, phase = geometry[path * 3 + 2].x;
    float progress = float(knot - 1) / float({PATH_NODES - 3});
    if (existing && uRebase == 1) {{
        // MaterialPaths: preserve the world centreline at a path edit (its phase offset is a published decision).
        vec4 o0 = oldGeometry[path * 3], o1 = oldGeometry[path * 3 + 1];
        float q = progress + shift;
        displacement += (o0.xyz + (o1.xyz - o0.xyz) * q) - (start + (end - start) * q);
    }}
    for (int s = uFirstStep; s < uFirstStep + uStepCount; ++s) {{
        if (path >= int(stepValue(s, {_R['chain_rows']}))) {{
            // The step holds fewer rows: this one has no history (uniform across the workgroup).
            displacement = vec3(0.0); shift = 0.0; phaseOffset = 0.0;
            continue;
        }}
        int k = uKnotBase + {_KNOT_WORDS} * (int(stepValue(s, {_KNOT_START})) + path);
        shift = uintBitsToFloat(steps[k]);
        phaseOffset = uintBitsToFloat(steps[k + 1]);
        int moved = int(steps[k + 2]);
        sDisplacement[knot] = displacement;
        barrier();
        if (moved > 0)
            displacement = knot - moved >= 0 ? sDisplacement[knot - moved] : vec3(0.0);
        barrier();
        float q = progress + shift;
        vec3 world = start + (end - start) * q + displacement;
        vec3 field = driftVelocity(int(stepValue(s, {_R['kind']})), world, phase, s,
                                   stepVec(s, {_R['direction_x']}), stepVec(s, {_R['across_x']}),
                                   stepVec(s, {_R['depth_x']}), stepVec(s, {_R['origin_x']}),
                                   stepValue(s, {_R['amount_chains']}));
        float rate = stepValue(s, {_R['chain_speed']}) * carry / span;
        float available = max(0.0, min(stepValue(s, {_R['dt']}), q / max(rate, 1e-12)));
        displacement += field * available;
        if (q <= 0.0) displacement = vec3(0.0);
    }}
    knots[node] = vec4(displacement, 0.0);
    if (knot == 0) paths[path] = vec4(shift, phaseOffset, 0.0, 0.0);
    outDrift[uOutOffset + node] = vec4(displacement, knot == 0 ? shift : knot == 1 ? phaseOffset : 0.0);
}}
"""

CLOUD_COMPUTE = _COMMON + f"""
layout(local_size_x = {_CLOUD_GROUP}) in;
layout(std430, binding = {_GEOMETRY}) readonly buffer Geometry {{ vec4 geometry[]; }};
layout(std430, binding = {_OLD_GEOMETRY}) readonly buffer OldGeometry {{ vec4 oldGeometry[]; }};
layout(std430, binding = {_STATE}) buffer Motes {{ vec4 motes[]; }};   // (displacement, phase offset high)
layout(std430, binding = {_AUX}) buffer Bases {{ vec4 bases[]; }};     // (previous base, phase offset low)
layout(std430, binding = {_OUT}) writeonly buffer Out {{ vec4 outDrift[]; }};
{_PAIRS_GLSL}
{_VELOCITY_GLSL}
void main() {{
    int id = int(gl_GlobalInvocationID.x);
    if (id >= uCapacity) return;
    bool alive = uFresh == 0 && id < uOldCount;
    vec4 mote = alive ? motes[id] : vec4(0.0), held = alive ? bases[id] : vec4(0.0);
    vec3 displacement = mote.xyz, previousBase = held.xyz;
    vec2 phaseOffset = vec2(mote.w, held.w), lastTravel = uLastTravel;
    vec4 g0 = geometry[id * 2], g1 = geometry[id * 2 + 1];
    vec3 start = g0.xyz;
    float span = g0.w, phase = g1.y;
    // seed = k / (2^24 - 1) = head + head / 2^24 to within 2^-48 (head = k / 2^24, exact in float32).
    vec2 seed = vec2(g1.x, g1.x * {2.0 ** -24!r}), ratio = g1.zw;
    if (alive && uRebase == 1) {{
        // ProceduralOffsets: an edited geometry keeps every mote where it was.
        vec2 before = mulPair(lastTravel, oldGeometry[id * 2 + 1].zw), after = mulPair(lastTravel, ratio);
        vec2 d = twoSum(before.x, -after.x);
        phaseOffset = fractSum(vec2(d.x, d.y + (before.y - after.y)), phaseOffset, vec2(0.0));
        float previousQ = fractSum(after, seed, phaseOffset).x;
        vec3 direction = stepVec(uFirstStep, {_R['direction_x']});
        displacement += previousBase - (start + direction * (previousQ * span));
    }}
    float packedProgress = 0.0;
    bool first = uFresh == 1;
    for (int s = uFirstStep; s < uFirstStep + uStepCount; ++s) {{
        int count = int(stepValue(s, uCountField));
        vec2 travel = vec2(stepValue(s, {_R['cloud_travel_high']}), stepValue(s, {_R['cloud_travel_low']}));
        if (id >= count) {{ alive = false; displacement = vec3(0.0); phaseOffset = vec2(0.0); first = false;
                            lastTravel = travel; continue; }}
        if (!alive) {{ displacement = vec3(0.0); phaseOffset = vec2(0.0); alive = true; }}
        float dt = stepValue(s, {_R['dt']}), speed = stepValue(s, {_R['cloud_speed']});
        float previousQ = fractSum(mulPair(lastTravel, ratio), seed, phaseOffset).x;
        float progress = fractSum(mulPair(travel, ratio), seed, phaseOffset).x;
        float carried = (travel.x - lastTravel.x) + (travel.y - lastTravel.y);
        bool recycled = !first && (progress < previousQ - 1e-10 || carried * ratio.x >= 1.0);
        if (recycled) displacement = vec3(0.0);
        vec3 direction = stepVec(s, {_R['direction_x']});
        vec3 base = start + direction * (progress * span);
        vec3 field = driftVelocity(int(stepValue(s, {_R['kind']})), base + displacement, phase, s, direction,
                                   stepVec(s, {_R['across_x']}), stepVec(s, {_R['depth_x']}),
                                   stepVec(s, {_R['origin_x']}), stepValue(s, uAmountField));
        float available = recycled ? min(dt, progress * span / max(speed * uCarry, 1e-12)) : dt;
        displacement += field * available;
        previousBase = base;
        lastTravel = travel;
        packedProgress = progress - (recycled ? 1.0 : 0.0);
        first = false;
    }}
    motes[id] = vec4(displacement, phaseOffset.x);
    bases[id] = vec4(previousBase, phaseOffset.y);
    outDrift[uOutOffset + id] = vec4(displacement, packedProgress);
}}
"""

_CHECK_CASES = 64
# The pair arithmetic on known inputs, run once at warm-up (``DriftSolver.check``): a compiler that ignores ``precise``
# (reorders, contracts or reassociates) shows here, not as silent drift. Inputs come from a buffer, never constants
# the compiler could fold.
PAIR_CHECK_COMPUTE = f"""#version 460 core
layout(local_size_x = {_CHECK_CASES}) in;
layout(std430, binding = {_STEPS}) readonly buffer CheckCases {{ vec4 cases[]; }};  // (travel, ratio), (seed head, a, b, 0)
layout(std430, binding = {_OUT}) writeonly buffer CheckResults {{ vec4 results[]; }};
{_PAIRS_GLSL}
void main() {{
    int i = int(gl_GlobalInvocationID.x);
    vec4 quotient = cases[i * 2], extra = cases[i * 2 + 1];
    float fraction = fractSum(mulPair(quotient.xy, quotient.zw), vec2(extra.x, extra.x * {2.0 ** -24!r}), vec2(0.0)).x;
    results[i] = vec4(fraction, twoProd(extra.y, extra.z).y, twoSum(extra.y, extra.z).y, 0.0);
}}
"""

PROGRAMS = (("drift_chains", CHAIN_COMPUTE), ("drift_clouds", CLOUD_COMPUTE), ("drift_pair_check", PAIR_CHECK_COMPUTE))
_CLOUD_FIELDS = {"snow": (_R["count_snow"], _R["amount_snow"]), "specks": (_R["count_specks"], _R["amount_specks"])}


def pair_check_cases() -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """The check's inputs (an hour to a day of travel at any carry and span, seed heads, products and sums whose
    rounding error is nonzero) and what exact arithmetic gives for them."""
    rng = np.random.default_rng(20261112)
    travel_high, travel_low = float_pair(rng.uniform(1e3, 8e5, _CHECK_CASES))
    ratio_high, ratio_low = float_pair(rng.uniform(1e-3, .45, _CHECK_CASES))
    head = (rng.integers(0, 1 << 24, _CHECK_CASES) * 2.0 ** -24).astype(np.float32)
    a = rng.uniform(1., 3e5, _CHECK_CASES).astype(np.float32)
    b = rng.uniform(1e-3, 300., _CHECK_CASES).astype(np.float32)
    a[0], b[0] = 1., 2.0 ** -30                  # a sum whose whole low part a reassociating compiler drops
    cases = np.zeros((_CHECK_CASES, 2, 4), dtype=np.float32)
    cases[:, 0] = np.stack((travel_high, travel_low, ratio_high, ratio_low), axis=-1)
    cases[:, 1, :3] = np.stack((head, a, b), axis=-1)
    wide = lambda values: values.astype(np.float64)
    quotient = (wide(travel_high) + wide(travel_low)) * (wide(ratio_high) + wide(ratio_low))
    expected = {
        "fraction": np.mod(quotient + wide(head) * (1. + 2.0 ** -24), 1.),
        "product": (wide(a) * wide(b) - wide(a * b)).astype(np.float32),
        "sum": ((wide(a) + wide(b)) - wide(a + b)).astype(np.float32),
    }
    return cases, expected



def drift_rows(family) -> int:
    """The output rows (vec4s) ``family`` occupies."""
    return family.capacity * (PATH_NODES if family.family == "chains" else 1)


def drift_layout(families) -> dict[str, int]:
    """Each live family's first vec4 in the output (chain rows, then snow, then specks), and the total."""
    offsets, cursor = {}, 0
    for family in families:
        offsets[family.family] = cursor
        cursor += drift_rows(family)
    offsets["_total"] = cursor
    return offsets


__all__ = ["CHAIN_COMPUTE", "CLOUD_COMPUTE", "PAIR_CHECK_COMPUTE", "PROGRAMS", "drift_layout", "drift_rows",
           "pair_check_cases"]
