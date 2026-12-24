"""Propagation field: a per-run geodesic arrival map over a cost field.

A shared primitive for anything that spreads through a material along the cheapest way (Capillary
Bloom first: dye racing along paper fibres; burns, frost, cracks or roots could seed it with their
own cost). The consumer gives a GLSL ``float propagationCost(vec2 p)`` (``p`` in picture heights,
centred, y up; cost per picture height, positive) with whatever uniforms it reads (they become the seed's
std140 pass block, N1.6: the consumer gives their values by name), and up to
``PROPAGATION_MAX_SOURCES`` sources (position plus a head start in cost units). Compute stages at a
reduced size (``PROPAGATION_SIZE`` on the longer side, the render's aspect):

1. seed: each texel's cost, and its arrival bounded from above by the straight line to every source
   at the costliest rate (``bound``), so the field is valid from the start;
2. relax (repeated): ``arrival = min(arrival, neighbour + cost between them * step)`` over a 16-
   neighbour stencil (the 8 adjacent plus knight moves, for rounder fronts), Jacobi order: each pass
   reads one field and writes the other (ping-pong), so the result is the same on every run and
   every backend. Relaxing in place let a pass read texels other workgroups were writing, an
   undefined read whose outcome changed from run to run. Each pass carries improvements up to
   two texels further; ``PROPAGATION_PASSES`` passes cover paths across the whole field, by which an
   arrival front that raced along cheap channels has branched;
3. extent: one workgroup reduces the field to its largest arrival, in a 1x1 texture the consumer
   reads with ``texelFetch`` (no readback), to time the spread so the last point arrives on time.

This module holds the stages' texts, the field's size and its limits; the native core runs them as the recipe
``native_fields.py`` makes of them.
"""
from __future__ import annotations

from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING, Scene3DBlockLayout

PROPAGATION_SIZE = 256
PROPAGATION_PASSES = 192
PROPAGATION_MAX_SOURCES = 8
_GROUP = 16
_REDUCE_GROUP = 256

# One dispatch block for the three stages (each reads its own members): the field size and aspect, and the seed's
# sources (x, y, head start; w unused), their count and the costliest rate. The consumer's cost uniforms are its own.
_DISPATCH_BLOCK = Scene3DBlockLayout.of("PropagationDispatch", (
    ("uSize", "ivec2"), ("uAspect", "float"), ("uSourceCount", "int"), ("uBound", "float"),
    ("uSources", f"vec4[{PROPAGATION_MAX_SOURCES}]")))
_VERSION = "#version 460 core\n"

# The stages' shared head (a fragment, not a shader: each stage puts the version line before it).
_HEADER = (f"layout(local_size_x = {_GROUP}, local_size_y = {_GROUP}) in;\n"
           + _DISPATCH_BLOCK.glsl(SCENE3D_COMPUTE_BLOCK_BINDING)
           + "vec2 fieldPoint(ivec2 q) { vec2 uv = (vec2(q) + 0.5) / vec2(uSize);"
           " return vec2((uv.x - 0.5) * uAspect, 0.5 - uv.y); }\n")


def _seed_source(cost_glsl: str) -> str:
    return (_VERSION + _HEADER
            + "layout(r32f, binding = 0) writeonly uniform image2D uCost;\n"
            "layout(r32f, binding = 1) writeonly uniform image2D uArrival;\n" + cost_glsl + """
void main() {
    ivec2 q = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(q, uSize))) return;
    vec2 p = fieldPoint(q);
    float arrival = 1e30;
    for (int i = 0; i < uSourceCount; ++i)
        arrival = min(arrival, uSources[i].z + distance(p, uSources[i].xy) * uBound);
    imageStore(uCost, q, vec4(max(propagationCost(p), 1e-3), 0.0, 0.0, 0.0));
    imageStore(uArrival, q, vec4(arrival, 0.0, 0.0, 0.0));
}
""")


def _relax_source(read: int, write: int) -> str:
    """One relax pass reading the field at image binding ``read`` and writing the one at ``write``."""
    return (_VERSION + _HEADER + "layout(r32f, binding = 0) readonly uniform image2D uCost;\n"
            f"layout(r32f, binding = {read}) readonly uniform image2D uArrival;\n"
            f"layout(r32f, binding = {write}) writeonly uniform image2D uRelaxed;\n" + _RELAX_BODY)


_RELAX_BODY = """const ivec2 STEPS[16] = ivec2[](ivec2(1, 0), ivec2(-1, 0), ivec2(0, 1), ivec2(0, -1),
                                ivec2(1, 1), ivec2(-1, 1), ivec2(1, -1), ivec2(-1, -1),
                                ivec2(2, 1), ivec2(-2, 1), ivec2(2, -1), ivec2(-2, -1),
                                ivec2(1, 2), ivec2(-1, 2), ivec2(1, -2), ivec2(-1, -2));
void main() {
    ivec2 q = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(q, uSize))) return;
    float texel = 1.0 / float(uSize.y);          // picture heights per texel
    float here = imageLoad(uCost, q).r;
    float best = imageLoad(uArrival, q).r;
    for (int i = 0; i < 16; ++i) {
        ivec2 n = q + STEPS[i];
        if (any(lessThan(n, ivec2(0))) || any(greaterThanEqual(n, uSize))) continue;
        float step = length(vec2(STEPS[i])) * texel * 0.5 * (here + imageLoad(uCost, n).r);
        best = min(best, imageLoad(uArrival, n).r + step);
    }
    imageStore(uRelaxed, q, vec4(best, 0.0, 0.0, 0.0));
}
"""

# The ping-pong's two directions as two programs over the same two image bindings (1 and 2, each bound once for a
# step's passes). Switching programs between passes costs less GPU time than rebinding both image units every pass
# (192 passes at 1920x1080, paired against the in-place original on one NVIDIA context: +0.7 ms switching programs,
# +1.8 ms rebinding units).
_RELAX_FORWARD_COMPUTE = _relax_source(1, 2)
_RELAX_BACK_COMPUTE = _relax_source(2, 1)

_EXTENT_COMPUTE = _VERSION + f"""layout(local_size_x = {_REDUCE_GROUP}) in;
{_DISPATCH_BLOCK.glsl(SCENE3D_COMPUTE_BLOCK_BINDING)}layout(r32f, binding = 0) readonly uniform image2D uArrival;
layout(r32f, binding = 1) writeonly uniform image2D uExtent;
shared float partial[{_REDUCE_GROUP}];
void main() {{
    uint i = gl_LocalInvocationID.x;
    float largest = 0.0;
    for (int index = int(i); index < uSize.x * uSize.y; index += {_REDUCE_GROUP})
        largest = max(largest, imageLoad(uArrival, ivec2(index % uSize.x, index / uSize.x)).r);
    partial[i] = largest;
    barrier();
    for (uint stride = {_REDUCE_GROUP // 2}u; stride > 0u; stride >>= 1u) {{
        if (i < stride) partial[i] = max(partial[i], partial[i + stride]);
        barrier();
    }}
    if (i == 0u) imageStore(uExtent, ivec2(0), vec4(partial[0], 0.0, 0.0, 0.0));
}}
"""


def propagation_size(pixel_size: tuple[int, int]) -> tuple[int, int]:
    """The field's size for a render of ``pixel_size``: its aspect, ``PROPAGATION_SIZE`` on the longer side."""
    width, height = max(1, int(pixel_size[0])), max(1, int(pixel_size[1]))
    scale = PROPAGATION_SIZE / max(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def _portable_seed(cost_glsl: str):
    """(seed source, its cost block): the consumer's cost uniforms as one std140 pass block (N1.6,
    ``portable_program``) beside the dispatch block; the consumer packs it from the values it gives."""
    _, (source,), block = portable_program(None, (_seed_source(cost_glsl),), block="PropagationCost", samplers={})
    return source, block
