"""Propagation field: a per-run, renderer-owned geodesic arrival map over a cost field.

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

The build is split into bounded steps (``build_step``) so a consumer's gradual warm-up can run it
between runs, a few passes per already-rendered frame; ``texture`` finishes whatever is left in
the frame that needs it. Dormancy: nothing exists until warmed for a render size; ``release()`` (at
the consumer's ``park()``) drops every texture.
"""
from __future__ import annotations

import ctypes
import math
from collections.abc import Mapping

from rendering.lazy_gl import gl_module

from rendering.gl_programs.portable import pack_block, portable_program
from rendering.gl_programs.scene3d import Scene3DBlockLayout

from .compute import COMPUTE_BLOCK_BINDING, DispatchBlocks, bound_image, dispatch

gl = gl_module("OpenGL.GL", __name__, "gl")

PROPAGATION_SIZE = 256
PROPAGATION_PASSES = 192
PROPAGATION_PASSES_PER_STEP = 48
PROPAGATION_MAX_SOURCES = 8
_GROUP = 16
_REDUCE_GROUP = 256

PROPAGATION_GLSL = """
// Arrival (cost units) at uv, and the field's largest arrival.
float propagationArrival(sampler2D arrival, vec2 uv) { return texture(arrival, uv).r; }
float propagationExtent(sampler2D extent) { return texelFetch(extent, ivec2(0), 0).r; }
"""

# One dispatch block for the three stages (each reads its own members): the field size and aspect, and the seed's
# sources (x, y, head start; w unused), their count and the costliest rate. The consumer's cost uniforms are its own.
_DISPATCH_BLOCK = Scene3DBlockLayout.of("PropagationDispatch", (
    ("uSize", "ivec2"), ("uAspect", "float"), ("uSourceCount", "int"), ("uBound", "float"),
    ("uSources", f"vec4[{PROPAGATION_MAX_SOURCES}]")))
_VERSION = "#version 460 core\n"
# The stages' shared head (a fragment, not a shader: each stage puts the version line before it).
_HEADER = (f"layout(local_size_x = {_GROUP}, local_size_y = {_GROUP}) in;\n"
           + _DISPATCH_BLOCK.glsl(COMPUTE_BLOCK_BINDING)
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
{_DISPATCH_BLOCK.glsl(COMPUTE_BLOCK_BINDING)}layout(r32f, binding = 0) readonly uniform image2D uArrival;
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


def propagation_programs(name: str, cost_glsl: str) -> list[tuple[str, str]]:
    """(key, compute source) of a consumer's field programs; ``name`` keys its seed variant."""
    return [(f"propagation_seed_{name}", _portable_seed(cost_glsl)[0]),
            ("propagation_relax_forward", _RELAX_FORWARD_COMPUTE), ("propagation_relax_back", _RELAX_BACK_COMPUTE),
            ("propagation_extent", _EXTENT_COMPUTE)]


class PropagationField:
    """One run's arrival field over a consumer's cost, built in bounded steps."""

    # "arrival" always names the newest field; "relaxed" is the other half of relax's ping-pong (the two names swap
    # after each pass, so either texture may end as the arrival a consumer samples: both filter linearly).
    # Formats by GL name, read at allocation (the import loads no PyOpenGL: ``rendering.lazy_gl``).
    _ROLES = (("cost", "GL_R32F", False), ("arrival", "GL_R32F", True), ("relaxed", "GL_R32F", True),
              ("extent", "GL_R32F", False))

    def __init__(self, label: str, name: str, cost_glsl: str) -> None:
        self.label = label
        self._programs = propagation_programs(name, cost_glsl)
        self._cost_block = _portable_seed(cost_glsl)[1]
        self._textures: dict[str, int] = {}
        self._size: tuple[int, int] | None = None
        self._key: tuple | None = None
        self._passes = -1          # -1: not seeded; then passes done; None once complete
        self._blocks = DispatchBlocks(f"{label} propagation")
        self.builds = 0

    @property
    def has_resources(self) -> bool:
        return bool(self._textures) or self._blocks.has_resources

    @property
    def programs(self) -> list[tuple[str, str]]:
        return list(self._programs)

    def warm(self, pixel_size: tuple[int, int]) -> bool:
        """Allocate for a render of ``pixel_size`` if not yet (the textures and the dispatch blocks); True if it
        already was."""
        size = propagation_size(pixel_size)
        if self._size == size and len(self._textures) == len(self._ROLES):
            return self._blocks.warm()
        self.release()
        try:
            for role, internal, linear in self._ROLES:
                self._allocate(size if role != "extent" else (1, 1), getattr(gl, internal), linear, role)
            self._blocks.warm()   # part of the same allocation
        except Exception:
            self.release()
            raise
        self._size = size
        return False

    def build_step(self, resources, pixel_size: tuple[int, int], key: tuple, sources, bound: float,
                   cost_values: Mapping[str, object], passes: int = PROPAGATION_PASSES_PER_STEP) -> bool:
        """Advance the build for ``key`` by at most ``passes`` relaxation passes; True once complete.

        ``sources``: (x, y, head start) per source; ``bound``: the costliest rate (for the seed's upper
        bound); ``cost_values``: the cost function's own uniforms by name (its pass block, bound from
        ``resources.pass_blocks`` for the seed; a member not given is zero)."""
        self.warm(pixel_size)
        if self._key != key:
            self._key, self._passes = key, -1
        if self._passes is None:
            return True
        width, height = self._size
        groups = (-(-width // _GROUP), -(-height // _GROUP), 1)
        t = self._textures
        count = min(len(sources), PROPAGATION_MAX_SOURCES)
        packed = [(*source[:3], 0.0) for source in sources[:count]]
        block = _DISPATCH_BLOCK.pack({
            "uSize": (width, height), "uAspect": width / height, "uSourceCount": count, "uBound": float(bound),
            "uSources": packed + [(0.0, 0.0, 0.0, 0.0)] * (PROPAGATION_MAX_SOURCES - count)})
        with self._blocks.bound(block):
            if self._passes == -1:
                seed_key, seed_source = self._programs[0]
                gl.glUseProgram(resources.compute_program(seed_key, seed_source))
                with resources.pass_blocks.bound(pack_block(self._cost_block, cost_values)), \
                        bound_image(0, t["cost"], gl.GL_WRITE_ONLY, gl.GL_R32F), \
                        bound_image(1, t["arrival"], gl.GL_WRITE_ONLY, gl.GL_R32F):
                    dispatch(groups, gl.GL_SHADER_IMAGE_ACCESS_BARRIER_BIT)
                self._passes = 0
                return False
            # Image units 1 and 2 hold the two fields for the step's passes (and are handed back after): the forward
            # program reads 1 and writes 2, the back program the reverse. After each pass the names swap, so
            # "arrival" always names the newest field and the next pass reads it.
            directions = [resources.compute_program(key, source) for key, source in self._programs[1:3]]
            todo = min(passes, PROPAGATION_PASSES - self._passes)
            with bound_image(0, t["cost"], gl.GL_READ_ONLY, gl.GL_R32F), \
                    bound_image(1, t["arrival"], gl.GL_READ_WRITE, gl.GL_R32F), \
                    bound_image(2, t["relaxed"], gl.GL_READ_WRITE, gl.GL_R32F):
                for index in range(todo):
                    gl.glUseProgram(directions[index % 2])
                    dispatch(groups, gl.GL_SHADER_IMAGE_ACCESS_BARRIER_BIT)
                    t["arrival"], t["relaxed"] = t["relaxed"], t["arrival"]
            self._passes += todo
            if self._passes < PROPAGATION_PASSES:
                return False
            extent_key, extent_source = self._programs[3]
            gl.glUseProgram(resources.compute_program(extent_key, extent_source))
            with bound_image(0, t["arrival"], gl.GL_READ_ONLY, gl.GL_R32F), \
                    bound_image(1, t["extent"], gl.GL_WRITE_ONLY, gl.GL_R32F):
                dispatch((1, 1, 1), gl.GL_TEXTURE_FETCH_BARRIER_BIT)
        self._passes = None
        self.builds += 1
        return True

    def textures(self, resources, pixel_size: tuple[int, int], key: tuple, sources, bound: float,
                 cost_values: Mapping[str, object]) -> tuple[int, int]:
        """(arrival, extent) for ``key``, finishing in this frame whatever the warm-up left."""
        while not self.build_step(resources, pixel_size, key, sources, bound, cost_values,
                                  passes=PROPAGATION_PASSES):
            pass
        return self._textures["arrival"], self._textures["extent"]

    def _allocate(self, size: tuple[int, int], internal: int, linear: bool, role: str) -> None:
        name = (ctypes.c_uint * 1)()
        gl.glCreateTextures(gl.GL_TEXTURE_2D, 1, name)
        texture = int(name[0])
        if not texture:
            raise RuntimeError(f"{self.label} propagation {role} texture allocation failed")
        self._textures[role] = texture
        mode = gl.GL_LINEAR if linear else gl.GL_NEAREST
        for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
            gl.glTextureParameteri(texture, parameter, mode)
        for wrap in (gl.GL_TEXTURE_WRAP_S, gl.GL_TEXTURE_WRAP_T):
            gl.glTextureParameteri(texture, wrap, gl.GL_CLAMP_TO_EDGE)
        gl.glTextureStorage2D(texture, 1, internal, *size)

    def release(self) -> None:
        errors: list[str] = []
        kept: dict[str, int] = {}
        for role, texture in self._textures.items():
            try:
                gl.glDeleteTextures([texture])
            except Exception as exc:
                errors.append(str(exc))
                kept[role] = texture
        self._textures = kept
        self._size = None
        self._key = None
        self._passes = -1
        try:
            self._blocks.release()
        except Exception as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError(f"{self.label} propagation cleanup incomplete: {' | '.join(errors)}")


def propagation_reference(cost, sources, bound: float, passes: int = PROPAGATION_PASSES):
    """CPU mirror (numpy, Jacobi order) of seed + relax on a ``cost`` grid (rows, columns), picture
    heights per texel 1 / rows; ``sources`` (x, y, head start) in picture heights, centred, y up."""
    import numpy as np

    rows, columns = cost.shape
    aspect = columns / rows
    xs = ((np.arange(columns) + 0.5) / columns - 0.5) * aspect
    ys = 0.5 - (np.arange(rows) + 0.5) / rows
    px, py = np.meshgrid(xs, ys)
    arrival = np.full(cost.shape, 1e30)
    for x, y, head in sources:
        arrival = np.minimum(arrival, head + np.hypot(px - x, py - y) * bound)
    texel = 1.0 / rows
    steps = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1),
             (2, 1), (-2, 1), (2, -1), (-2, -1), (1, 2), (-1, 2), (1, -2), (-1, -2)]
    for _ in range(passes):
        best = arrival.copy()
        for dx, dy in steps:
            shifted = np.full(cost.shape, np.inf)
            shifted_cost = np.ones(cost.shape)
            ys0, ys1 = max(0, -dy), rows - max(0, dy)
            xs0, xs1 = max(0, -dx), columns - max(0, dx)
            shifted[ys0:ys1, xs0:xs1] = arrival[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx]
            shifted_cost[ys0:ys1, xs0:xs1] = cost[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx]
            best = np.minimum(best, shifted + math.hypot(dx, dy) * texel * 0.5 * (cost + shifted_cost))
        if np.array_equal(best, arrival):
            break
        arrival = best
    return arrival
