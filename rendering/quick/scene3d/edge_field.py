"""Edge field: a per-run map of a photograph's contours and the distance to them.

A shared primitive for reveals that grow out of a picture's structure (Edge Bloom Reveal first;
organic fills such as Capillary Bloom or Surface Tension Merge can seed it differently later).
Built once per run and photograph from the presentation texture by
five compute stages at a reduced size (``EDGE_FIELD_SIZE`` on the longer side, the render's aspect):

1. luma: a box-filtered luma copy of the photograph (16 taps over each field texel's footprint);
2. blur: a 5x5 binomial blur applied twice (9x9 in effect), so texture and grain stop
   reading as edges;
3. edges: Sobel gradient magnitude thinned to its ridges (non-maximum suppression across the
   gradient, as Canny does) and mapped to a 0-1 strength by ``low``/``high``: the picture's
   structural contours, one texel wide. Texels from ``EDGE_FIELD_SEED`` strength seed the flood at
   their sub-texel ridge position (a parabola through the magnitudes across the ridge), so lines
   drawn from the distance do not stair-step on the texel grid;
4. jump flooding (one dispatch per step, N/2 ... 1 plus a final 1) on 32-bit seed positions: every
   texel finds its nearest seed;
5. resolve: the field texture holds, per texel, the distance to the nearest contour (picture
   heights) and that contour's strength. It is sampled with linear filtering at the photograph's
   uv; a consumer draws smooth lines of any width from the distance.

``EDGE_FIELD_GLSL`` gives consumers ``edgeFieldSample``.

This module holds the stages' texts, the field's size and the flood's steps; the native core runs them as the
recipe ``native_fields.py`` makes of them, a handful of dispatches once a run.
"""
from __future__ import annotations

import math

from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING, Scene3DBlockLayout

EDGE_FIELD_SIZE = 768
EDGE_FIELD_NONE = 4.0          # distance reported where a picture has no contour at all (picture heights)
EDGE_FIELD_SEED = 0.25         # strength from which a texel seeds the flood
_GROUP = 16
_LUMA = (0.299, 0.587, 0.114)

# Sobel magnitude of luma, normalised so a hard black-white step reads about 1.
_SOBEL_SCALE = 0.25

EDGE_FIELD_GLSL = """
// (distance to the nearest contour in picture heights, that contour's strength 0-1)
vec2 edgeFieldSample(sampler2D field, vec2 uv) {
    return texture(field, uv).rg;
}
"""

# One dispatch block for every stage (each reads its own members): the field size, the luma stage's quarter texel in
# uv, the edges stage's thresholds and the flood step's jump.
_DISPATCH_BLOCK = Scene3DBlockLayout.of("EdgeFieldDispatch", (
    ("uSize", "ivec2"), ("uStep", "vec2"), ("uLow", "float"), ("uHigh", "float"), ("uJump", "int")))

# The stages' shared head (a fragment, not a shader: each stage puts the version line before it).
_HEADER = (f"layout(local_size_x = {_GROUP}, local_size_y = {_GROUP}) in;\n"
           + _DISPATCH_BLOCK.glsl(SCENE3D_COMPUTE_BLOCK_BINDING))
_VERSION = "#version 460 core\n"

_LUMA_COMPUTE = _VERSION + _HEADER + f"""
layout(binding = 0) uniform sampler2D uPhoto;
layout(r16f, binding = 1) writeonly uniform image2D uLuma;
void main() {{
    ivec2 p = ivec2(gl_GlobalInvocationID.xy);
    if (p.x >= uSize.x || p.y >= uSize.y) return;
    vec2 uv = (vec2(p) + 0.5) / vec2(uSize);
    vec3 sum = vec3(0.0);
    for (int y = 0; y < 4; ++y)
        for (int x = 0; x < 4; ++x)
            sum += texture(uPhoto, uv + (vec2(x, y) - 1.5) * uStep).rgb;
    imageStore(uLuma, p, vec4(dot(sum / 16.0, vec3({_LUMA[0]}, {_LUMA[1]}, {_LUMA[2]})), 0.0, 0.0, 0.0));
}}
"""

_BLUR_COMPUTE = _VERSION + _HEADER + """
layout(r16f, binding = 0) readonly uniform image2D uLuma;
layout(r16f, binding = 1) writeonly uniform image2D uBlur;
const float W[5] = float[5](1.0, 4.0, 6.0, 4.0, 1.0);
void main() {
    ivec2 p = ivec2(gl_GlobalInvocationID.xy);
    if (p.x >= uSize.x || p.y >= uSize.y) return;
    float sum = 0.0;
    for (int y = -2; y <= 2; ++y)
        for (int x = -2; x <= 2; ++x)
            sum += W[x + 2] * W[y + 2] * imageLoad(uLuma, clamp(p + ivec2(x, y), ivec2(0), uSize - 1)).r;
    imageStore(uBlur, p, vec4(sum / 256.0, 0.0, 0.0, 0.0));
}
"""

_EDGES_COMPUTE = _VERSION + _HEADER + f"""
layout(r16f, binding = 0) readonly uniform image2D uLuma;
layout(r16f, binding = 1) writeonly uniform image2D uEdge;
layout(rgba32f, binding = 2) writeonly uniform image2D uSeed;
float lumaAt(ivec2 q) {{
    return imageLoad(uLuma, clamp(q, ivec2(0), uSize - 1)).r;
}}
vec2 gradientAt(ivec2 p) {{
    float a = lumaAt(p + ivec2(-1, -1)), b = lumaAt(p + ivec2(0, -1)), c = lumaAt(p + ivec2(1, -1));
    float d = lumaAt(p + ivec2(-1, 0)), f = lumaAt(p + ivec2(1, 0));
    float g = lumaAt(p + ivec2(-1, 1)), h = lumaAt(p + ivec2(0, 1)), i = lumaAt(p + ivec2(1, 1));
    return vec2(c + 2.0 * f + i - a - 2.0 * d - g, g + 2.0 * h + i - a - 2.0 * b - c) * {_SOBEL_SCALE};
}}
void main() {{
    ivec2 p = ivec2(gl_GlobalInvocationID.xy);
    if (p.x >= uSize.x || p.y >= uSize.y) return;
    vec2 gradient = gradientAt(p);
    float magnitude = length(gradient);
    vec2 seed = vec2(p);
    // Thin to the ridge: keep a texel only if it is the strongest across the gradient, and place it
    // where a parabola through the three magnitudes across the ridge peaks.
    if (magnitude > 0.0) {{
        ivec2 o = ivec2(floor(gradient / magnitude + 0.5));
        ivec2 ahead = clamp(p + o, ivec2(0), uSize - 1), behind = clamp(p - o, ivec2(0), uSize - 1);
        float forward = length(gradientAt(ahead)), backward = length(gradientAt(behind));
        if (magnitude < forward || magnitude <= backward) {{
            magnitude = 0.0;
        }} else {{
            float curve = backward - 2.0 * magnitude + forward;
            float shift = curve < -1e-6 ? clamp(0.5 * (backward - forward) / curve, -0.49, 0.49) : 0.0;
            seed += shift * vec2(o);
        }}
    }}
    float strength = smoothstep(uLow, uHigh, magnitude);
    imageStore(uEdge, p, vec4(strength, 0.0, 0.0, 0.0));
    imageStore(uSeed, p, strength >= {EDGE_FIELD_SEED} ? vec4(seed, 0.0, 0.0) : vec4(-1.0, -1.0, 0.0, 0.0));
}}
"""

_FLOOD_COMPUTE = _VERSION + _HEADER + """
layout(rgba32f, binding = 0) readonly uniform image2D uSeedIn;
layout(rgba32f, binding = 1) writeonly uniform image2D uSeedOut;
void main() {
    ivec2 p = ivec2(gl_GlobalInvocationID.xy);
    if (p.x >= uSize.x || p.y >= uSize.y) return;
    vec2 best = vec2(-1.0);
    float bestDistance = 1e20;
    for (int y = -1; y <= 1; ++y) {
        for (int x = -1; x <= 1; ++x) {
            ivec2 q = p + ivec2(x, y) * uJump;
            if (q.x < 0 || q.y < 0 || q.x >= uSize.x || q.y >= uSize.y) continue;
            vec2 seed = imageLoad(uSeedIn, q).rg;
            if (seed.x < 0.0) continue;
            vec2 delta = seed - vec2(p);
            float distance = dot(delta, delta);
            if (distance < bestDistance) {
                bestDistance = distance;
                best = seed;
            }
        }
    }
    imageStore(uSeedOut, p, vec4(best, 0.0, 0.0));
}
"""

_RESOLVE_COMPUTE = _VERSION + _HEADER + f"""
layout(rgba32f, binding = 0) readonly uniform image2D uSeed;
layout(r16f, binding = 1) readonly uniform image2D uEdge;
layout(rgba16f, binding = 2) writeonly uniform image2D uField;
void main() {{
    ivec2 p = ivec2(gl_GlobalInvocationID.xy);
    if (p.x >= uSize.x || p.y >= uSize.y) return;
    vec2 seed = imageLoad(uSeed, p).rg;
    vec2 value = vec2({EDGE_FIELD_NONE:.1f}, 0.0);
    if (seed.x >= 0.0) {{
        value = vec2(length(seed - vec2(p)) / float(uSize.y), imageLoad(uEdge, ivec2(floor(seed + 0.5))).r);
    }}
    imageStore(uField, p, vec4(value, 0.0, 0.0));
}}
"""

EDGE_FIELD_PROGRAMS = (("edge_field_luma", _LUMA_COMPUTE), ("edge_field_blur", _BLUR_COMPUTE),
                       ("edge_field_edges", _EDGES_COMPUTE), ("edge_field_flood", _FLOOD_COMPUTE),
                       ("edge_field_resolve", _RESOLVE_COMPUTE))


def edge_field_size(pixel_size: tuple[int, int]) -> tuple[int, int]:
    """The field's size for a render of ``pixel_size``: its aspect, ``EDGE_FIELD_SIZE`` on the longer side."""
    width, height = max(1, int(pixel_size[0])), max(1, int(pixel_size[1]))
    scale = min(1.0, EDGE_FIELD_SIZE / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def edge_field_jumps(size: tuple[int, int]) -> tuple[int, ...]:
    """Jump-flood step lengths for ``size``: N/2 ... 1, then 1 again (the 1+JFA refinement)."""
    n = 1 << max(1, math.ceil(math.log2(max(size))))
    jumps = []
    step = n // 2
    while step >= 1:
        jumps.append(step)
        step //= 2
    return (*jumps, 1)
