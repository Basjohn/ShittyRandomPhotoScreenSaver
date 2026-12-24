"""A compacted GPU population: the live members of a large deterministic pool, found, evaluated and
counted on the GPU each frame, then drawn with one indirect draw (S16/S18).

A consumer describes its pool with two GLSL hooks over a member id (``0 <= id < population``):

    bool populationActive(uint id);   // is the member live at this frame?
    vec4 populationState(uint id);    // its state for the draw (evaluated once per live member)

plus whatever uniforms the hooks read. Every frame runs three dispatches:

1. count: each workgroup of ``POPULATION_GROUP`` members counts its live members;
2. scan: one workgroup turns the counts into each group's first slot and writes the indirect
   command (vertices per member, live count) itself, so the count never comes back to the CPU;
3. scatter: each live member writes its id and its state to its slot, in id order (a
   workgroup prefix sum, not an atomic append), so the draw order, and with it any
   order-dependent blending, is the same every frame and on every GPU: no shimmer when
   membership changes.

The draw reads ``populationIds[gl_InstanceID]`` and ``populationStates[gl_InstanceID]``
(``POPULATION_DRAW_GLSL``). This module holds the texts; the native core allocates, dispatches and draws
(``rendering/quick/transitions/native_scene.py``).
"""
from __future__ import annotations

from functools import lru_cache

from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING, Scene3DBlockLayout

POPULATION_GROUP = 256
_SCAN_INVOCATIONS = 1024

# The population's storage binding points.
POPULATION_FIRST_BINDING = 3
_COUNTS, _OFFSETS, _COMMAND, _IDS, _STATES = range(POPULATION_FIRST_BINDING, POPULATION_FIRST_BINDING + 5)

# The population's own values, one block for its three dispatches (the hooks' uniforms belong to the consumer).
_DISPATCH_BLOCK = Scene3DBlockLayout.of("PopulationDispatch", (("uPopulation", "uint"), ("uGroups", "uint"),
                                                               ("uVertices", "uint")))

_BUFFERS_GLSL = f"""
layout(std430, binding = {_COUNTS}) buffer PopulationCounts {{ uint populationCounts[]; }};
layout(std430, binding = {_OFFSETS}) buffer PopulationOffsets {{ uint populationOffsets[]; }};
layout(std430, binding = {_COMMAND}) buffer PopulationCommand {{ uint populationCommand[4]; }};
layout(std430, binding = {_IDS}) buffer PopulationIds {{ uint populationIds[]; }};
layout(std430, binding = {_STATES}) buffer PopulationStates {{ vec4 populationStates[]; }};
""" + _DISPATCH_BLOCK.glsl(SCENE3D_COMPUTE_BLOCK_BINDING)

# For the consumer's draw: the live members in id order.
POPULATION_DRAW_GLSL = f"""
layout(std430, binding = {_IDS}) readonly buffer PopulationIds {{ uint populationIds[]; }};
layout(std430, binding = {_STATES}) readonly buffer PopulationStates {{ vec4 populationStates[]; }};
"""


@lru_cache(maxsize=16)
def population_count_source(hooks: str) -> str:
    return (f"#version 460 core\nlayout(local_size_x = {POPULATION_GROUP}) in;\n" + _BUFFERS_GLSL
            + hooks + """
shared uint groupLive;
void main() {
    if (gl_LocalInvocationIndex == 0u) groupLive = 0u;
    barrier();
    uint id = gl_GlobalInvocationID.x;
    if (id < uPopulation && populationActive(id)) atomicAdd(groupLive, 1u);
    barrier();
    if (gl_LocalInvocationIndex == 0u) populationCounts[gl_WorkGroupID.x] = groupLive;
}
""")


POPULATION_SCAN_SOURCE = (
    f"#version 460 core\nlayout(local_size_x = {_SCAN_INVOCATIONS}) in;\n" + _BUFFERS_GLSL
    + f"""shared uint sums[{_SCAN_INVOCATIONS}];
void main() {{
    uint i = gl_LocalInvocationIndex;
    uint per = (uGroups + {_SCAN_INVOCATIONS - 1}u) / {_SCAN_INVOCATIONS}u;
    uint begin = min(i * per, uGroups), end = min(begin + per, uGroups);
    uint local = 0u;
    for (uint g = begin; g < end; ++g) local += populationCounts[g];
    sums[i] = local;
    barrier();
    for (uint step = 1u; step < {_SCAN_INVOCATIONS}u; step <<= 1u) {{
        uint value = i >= step ? sums[i - step] : 0u;
        barrier();
        sums[i] += value;
        barrier();
    }}
    uint running = sums[i] - local;
    for (uint g = begin; g < end; ++g) {{
        populationOffsets[g] = running;
        running += populationCounts[g];
    }}
    if (i == {_SCAN_INVOCATIONS - 1}u) {{
        populationCommand[0] = uVertices;
        populationCommand[1] = sums[i];
        populationCommand[2] = 0u;
        populationCommand[3] = 0u;
    }}
}}
"""
)


@lru_cache(maxsize=16)
def population_scatter_source(hooks: str) -> str:
    return (f"#version 460 core\nlayout(local_size_x = {POPULATION_GROUP}) in;\n" + _BUFFERS_GLSL
            + hooks + f"""
shared uint before[{POPULATION_GROUP}];
void main() {{
    uint i = gl_LocalInvocationIndex;
    uint id = gl_GlobalInvocationID.x;
    bool live = id < uPopulation && populationActive(id);
    before[i] = live ? 1u : 0u;
    barrier();
    for (uint step = 1u; step < {POPULATION_GROUP}u; step <<= 1u) {{
        uint value = i >= step ? before[i - step] : 0u;
        barrier();
        before[i] += value;
        barrier();
    }}
    if (live) {{
        uint slot = populationOffsets[gl_WorkGroupID.x] + before[i] - 1u;
        populationIds[slot] = id;
        populationStates[slot] = populationState(id);
    }}
}}
""")
