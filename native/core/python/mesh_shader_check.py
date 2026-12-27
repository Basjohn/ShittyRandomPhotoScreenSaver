"""Mesh shaders in the native core (N6.7, Docs/Tasks/Design/N6_7_Mesh.md; ABI 86 and 95, Vulkan): a pass drawn by its
mesh stage (and task stage) against the same pass drawn by a vertex form, pixel for pixel, in each way a pass may ask
for. The declarations are ``tests/test_native_core_mesh_shader.py``'s; this is the GPU's side.

Rounds:
  forms       sixty-four overlapping cells at mixed depths, their colours from a uniform block and a texture an earlier
              pass drew: the mesh form is the vertex form's picture exactly, at one and four samples, with either face
              culled, at 64, 37 and 0 cells; the pass after it draws as ever.
  task        a task stage that sends every other cell: what the vertex form draws of those alone.
  storage     the cells' heights written by a compute entry in the same record.
  alone       the same passes without a vertex pack: the same pictures, from no ordinary pipeline.
  textures    a mesh stage's and a task stage's own reads: of a texture an earlier pass drew, and of an image a compute
              entry writes in every record.
  triangles   one value for each triangle, against a vertex form that repeats it at the triangle's corners.
  depth_first the depth drawn alone and then what stood: the same pictures, alone and two passes in a row, at one and
              four samples, in less time where a shaded pixel is dear.
  parts       the time of a run told in parts: every pass by its own name, the depth-only first run apart; whole
              without.
  refusals    each program the core must not take, by its own reason; a workgroup count past the device's
              limit.
  absent      a device without mesh shaders draws the vertex form and makes nothing of the mesh stage; a pass that
              stands alone is refused with the reason.
  opengl      (OpenGL) the vertex form.
  counted     ``count_scene_passes`` counts a pass drawn by its mesh stage as the same one drawn by a vertex form, a pass
              of a row by itself, and the layer has nothing to say of it.
  repeated    what the barrier costs that stands before a mesh stage's read in every record, although nobody writes the
              texture, because a fragment stage samples it too: timed with it and without it in turns.
  unready     the control: no barrier before what a mesh stage reads. Passes only where the layer reports it.

Usage (repository venv, from the checkout holding the built module; needs shaderc, tools/mesh_shader_bake.py):
  python native/core/python/mesh_shader_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\SRPSS_Keep\\vulkan_validation_layers [--rounds forms task]
Evidence: .artifacts/evidence/native_core/mesh_shaders/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import contextlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import round_harness  # noqa: E402
from round_harness import Bench, Run, drawn_reason, forced, verdict  # noqa: E402

CELLS = 64

# ------------------------------------------------------------------------------------------------- the harness's shaders

BLOCK = """
layout(std140, binding = 18) uniform Cells { vec4 u_tint; vec4 u_reach; };
"""
#: Where a corner of a cell stands: a quad wider than its place, at a depth that shuffles which is in front.
PLACE = """
float cellDepth(int cell) { return 0.1 + 0.8 * float((cell * 37 + 40) %% 64) / 64.0%(height)s; }
vec4 cellCorner(int cell, int corner)
{
    vec2 side = vec2(float(corner & 1), float(corner >> 1)) - 0.5;
    vec2 at = vec2(float(cell %% 8), float(cell / 8)) + side * u_reach.x + 0.5;
    return vec4(at / 4.0 - 1.0, cellDepth(cell) + 0.02 * float(corner & 1), 1.0);
}
vec3 cellColour(int cell, int corner)
{
    return u_tint.rgb * vec3(float(cell) / 64.0, float(corner) / 3.0, 0.5)%(more)s;
}
vec3 triangleShade(int cell, int triangle)
{
    return vec3(float(triangle), float(cell) / 64.0, float(cell * 11 %% 64) / 64.0);
}
"""
HEIGHTS = """
layout(std430, binding = 5) readonly buffer Heights { float heights[]; };
"""
BEFORE = "layout(binding = 1) uniform sampler2D u_before;\n"
FIELD = "layout(binding = 3) uniform sampler2D u_field;\n"
#: The same picture again, for a vertex stage whose fragment reads the first: Qt makes a texture ready for one stage of
#: the two (targets.h, chainShaderReads), which the layer reports.
BESIDE = "layout(binding = 4) uniform sampler2D u_beside;\n"
VERT = """#version 440
layout(location = 0) out vec3 vColour;
%(block)s
void main()
{
    int cell = gl_InstanceIndex;
    gl_Position = %(kept)s ? cellCorner(cell, gl_VertexIndex) : vec4(2.0, 2.0, 2.0, 1.0);
    vColour = cellColour(cell, gl_VertexIndex);
}
"""
#: The same cells as separate triangles, each with a value of its own at all its corners.
SHADED_VERT = """#version 440
layout(location = 0) out vec3 vColour;
layout(location = 1) flat out vec3 vShade;
%(block)s
const int CORNERS[6] = int[6](0, 1, 2, 1, 3, 2);
void main()
{
    int cell = gl_InstanceIndex, corner = CORNERS[gl_VertexIndex];
    gl_Position = cellCorner(cell, corner);
    vColour = cellColour(cell, corner);
    vShade = triangleShade(cell, gl_VertexIndex / 3);
}
"""
MESH = """#version 460
#extension GL_EXT_mesh_shader : require
layout(local_size_x = 1) in;
layout(triangles, max_vertices = 4, max_primitives = 2) out;
%(position)s
layout(location = %(location)s) out vec3 vColour[];
%(block)s
%(payload)s
void main()
{
    int cell = %(cell)s;
    SetMeshOutputsEXT(4, 2);
    for (int corner = 0; corner < 4; ++corner) {
        gl_MeshVerticesEXT[corner].gl_Position = cellCorner(cell, corner);
        vColour[corner] = cellColour(cell, corner);
    }
    gl_PrimitiveTriangleIndicesEXT[0] = uvec3(0, 1, 2);
    gl_PrimitiveTriangleIndicesEXT[1] = uvec3(1, 3, 2);
%(triangles)s
}
"""
#: What makes two pipelines place one mesh stage's corners on the same bits.
INVARIANT = "out gl_MeshPerVertexEXT { invariant vec4 gl_Position; } gl_MeshVerticesEXT[];"
SHADES = "    vShade[0] = triangleShade(cell, 0);\n    vShade[1] = triangleShade(cell, 1);"
TASK = """#version 460
#extension GL_EXT_mesh_shader : require
layout(local_size_x = 1) in;
%(reads)s
struct Sent { int cell; };
taskPayloadSharedEXT Sent sent;
void main()
{
    sent.cell = int(gl_WorkGroupID.x);
    EmitMeshTasksEXT(%(kept)s ? 1 : 0, 1, 1);
}
"""
#: ``declares``: what a pass's mesh stages read and its fragment does not, where no vertex pack says it.
FRAG = """#version 440
%(modes)s
layout(location = 0) in vec3 vColour;
%(shade)s
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_before;
%(declares)s
void main()
{
    %(first)s
    colour = vec4(vColour + 0.25 * texelFetch(u_before, ivec2(gl_FragCoord.xy) / 4, 0).rgb%(more)s, 1.0);
}
"""
SHOW_FRAG = """#version 440
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
void main() { colour = vec4(vUv, 0.5, 1.0); }
"""
#: The cells' target copied, so that a multisampled one is read as the passes see it.
COPY_FRAG = """#version 440
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_cells;
void main() { colour = texelFetch(u_cells, ivec2(gl_FragCoord.xy), 0); }
"""
HEIGHTS_COMP = """#version 440
layout(local_size_x = 64) in;
layout(std430, binding = 5) writeonly buffer Heights { float heights[]; };
void main() { heights[gl_LocalInvocationIndex] = -0.9 * float((gl_LocalInvocationIndex * 37u) % 64u) / 64.0; }
"""
FIELD_COMP = """#version 440
layout(local_size_x = 64) in;
layout(rgba32f, binding = 3) uniform writeonly image2D uField;
void main()
{
    imageStore(uField, ivec2(int(gl_LocalInvocationIndex), 0),
               vec4(-0.9 * float((gl_LocalInvocationIndex * 37u) % 64u) / 64.0));
}
"""
STORED = " + heights[cell]"
FIELDED = " + texelFetch(u_field, ivec2(cell, 0), 0).r"
TINTED = " + 0.5 * texelFetch(u_before, ivec2(cell / 2, corner * 8), 0).rgb"
CHOSEN = "texelFetch(u_before, ivec2(%s / 2, 0), 0).r > 0.5"
#: A part of every cell is left out.
HOLES = "if (vColour.g > 0.3) discard;"
#: What makes a pixel dear without changing it. Its end asks a uniform: a driver that knows how far a sine goes would
#: drop the loop.
DEAR = ("vec3 worn = vColour; for (int k = 0; k < 4000; ++k) worn = sin(worn.yzx * 1.7 + 0.3); "
        "if (worn.x > 2.0 * u_tint.a) discard;")


def _place(height: str = "", more: str = "") -> str:
    return BLOCK + PLACE % {"height": height, "more": more}


def _vert(block: str, kept: str = "true") -> str:
    return VERT % {"block": block, "kept": kept}


def _mesh(**changes) -> str:
    fill = {"position": "", "location": 0, "block": _place(), "payload": "", "cell": "int(gl_WorkGroupID.x)",
            "triangles": ""}
    return MESH % {**fill, **changes}


def _sent(**changes) -> str:
    return _mesh(payload="struct Sent { int cell; };\ntaskPayloadSharedEXT Sent sent;", cell="sent.cell", **changes)


def _frag(**changes) -> str:
    return FRAG % {**{"modes": "", "shade": "", "declares": "", "first": "", "more": ""}, **changes}


def _shaded_frag(kind: str, declares: str = "") -> str:
    return _frag(shade=f"layout(location = 1) {kind} in vec3 vShade;", more=" + 0.5 * vShade", declares=declares)


def _patched(spirv: bytes, mode: int, value: int) -> bytes:
    """``spirv`` with an execution mode's number replaced: what a compiler with its own limits will not write."""
    words = list(struct.unpack(f"<{len(spirv) // 4}I", spirv))
    at = 5
    while at < len(words):
        if words[at] & 0xFFFF == 16 and words[at + 2] == mode:
            words[at + 3] = value
        at += words[at] >> 16
    return struct.pack(f"<{len(words)}I", *words)


def texts() -> tuple[dict[str, str], dict[str, str]]:
    """The harness's shaders by name: those ``qsb`` bakes, and the mesh and task stages."""
    stored, fielded = HEIGHTS + _place(STORED), FIELD + _place(FIELDED)
    packs = {
        "cells.vert": _vert(_place()), "even.vert": _vert(_place(), "(cell & 1) == 0"), "stored.vert": _vert(stored),
        "tinted.vert": _vert(BEFORE + _place(more=TINTED)),
        "apart.vert": _vert(BESIDE + _place(more=TINTED.replace("u_before", "u_beside"))),
        "chosen.vert": _vert(BESIDE + _place(), CHOSEN.replace("u_before", "u_beside") % "cell"),
        "fielded.vert": _vert(fielded), "shaded.vert": SHADED_VERT % {"block": _place()},
        "cells.frag": _frag(), "alone.frag": _frag(declares=BLOCK), "stored.frag": _frag(declares=BLOCK + HEIGHTS),
        "fielded.frag": _frag(declares=BLOCK + FIELD), "shaded.frag": _shaded_frag("flat"),
        "triangles.frag": _shaded_frag("PER_TRIANGLE flat", BLOCK), "corners.frag": _shaded_frag("flat", BLOCK),
        "holes.frag": _frag(declares=BLOCK, first=HOLES),
        "early.frag": _frag(modes="layout(early_fragment_tests) in;", declares=BLOCK, first=HOLES),
        "dear.frag": _frag(modes="layout(early_fragment_tests) in;", declares=BLOCK, first=DEAR),
        "show.frag": SHOW_FRAG, "copy.frag": COPY_FRAG, "heights.comp": HEIGHTS_COMP, "field.comp": FIELD_COMP}
    shades = {"payload": "layout(location = 1) perprimitiveEXT out vec3 vShade[];", "triangles": SHADES}
    stages = {
        "cells.mesh": _mesh(), "sent.mesh": _sent(), "stored.mesh": _mesh(block=stored),
        "tinted.mesh": _mesh(block=BEFORE + _place(more=TINTED)), "fielded.mesh": _mesh(block=fielded),
        "still.mesh": _mesh(position=INVARIANT),
        "nearer.mesh": _mesh(position=INVARIANT, block=_place(" - 0.046", " + vec3(0.0, 0.25, 0.25)")),
        "still_sent.mesh": _sent(position=INVARIANT),
        "triangles.mesh": _mesh(**shades), "still_triangles.mesh": _mesh(position=INVARIANT, **shades),
        "corners.mesh": _mesh(payload="layout(location = 1) out vec3 vShade[];",
                              triangles="    for (int i = 0; i < 4; ++i) vShade[i] = triangleShade(cell, 0);"),
        "every.task": TASK % {"reads": "", "kept": "(sent.cell & 1) == 0"},
        "chosen.task": TASK % {"reads": BEFORE, "kept": CHOSEN % "sent.cell"},
        "elsewhere.mesh": _mesh(location=3),
        "foreign.mesh": _mesh(block=_place().replace("18", "9")),
        "solid.mesh": _mesh(block="layout(binding = 1) uniform sampler3D u_before;\n" + _place(
            more=TINTED.replace("ivec2(cell / 2, corner * 8)", "ivec3(cell / 2, corner * 8, 0)"))),
        "image.mesh": _mesh(block="layout(binding = 1, rgba8) uniform readonly image2D u_before;\n"
                            + _place(more=" + imageLoad(u_before, ivec2(cell / 2, 0)).rgb")),
    }
    return packs, stages


def bake(folder: Path, _rounds: tuple[str, ...]) -> dict:
    import probe_rings
    from tools.mesh_shader_bake import compile_stage

    shaders, stages = texts()
    packs = {name: probe_rings.bake(text, f"mesh_{name}", folder) for name, text in shaders.items()}
    packs |= {name: compile_stage(text, name) for name, text in stages.items()}
    packs["huge.mesh"] = _patched(packs["cells.mesh"], 26, 100000)              # OutputVertices
    return packs


# ---------------------------------------------------------------------------------------------------------- the pieces

SETTINGS = {"u_tint": [1.0, 0.5, 0.75, 1.0], "u_reach": [1.6, 0.0, 0.0, 0.0], "cells": CELLS}


def _pass(bench: Bench, frag: str, geometry, *, name: str = "cells", samplers=(), **fields):
    from rendering.native.mode import ModePass, PassSampler

    state = {"target": "cells", "depth_test": "less", "depth_write": True, **fields}
    return ModePass(name, bench.packs[frag], state.pop("blend", "replace"),
                    samplers=(PassSampler("u_before", "before.colour", "nearest"), *samplers), geometry=geometry,
                    **state)


def _stages(bench: Bench, mesh: str, task: str | None = None, groups=("cells", 1, 1), **asked):
    from rendering.native.mode import MeshShader

    return MeshShader(bench.packs[mesh], groups, bench.packs[task] if task else b"", **asked)


def _cells(bench: Bench, *, mesh: str | None = "cells.mesh", task: str | None = None, vertex: str = "cells.vert",
           frag: str = "cells.frag", groups=("cells", 1, 1), storage=(), samplers=(), depth_first: bool = False,
           corners: int = 4, **geometry):
    """The cells drawn by a vertex pack, with a mesh stage in its place where ``mesh`` names one."""
    from rendering.native.mode import PassGeometry

    stages = _stages(bench, mesh, task, groups, depth_first=depth_first) if mesh else None
    drawn = PassGeometry(bench.packs[vertex], topology="triangle_strip" if corners == 4 else "triangles",
                         vertices=corners, instances="cells", storage=storage, mesh_shader=stages, **geometry)
    return _pass(bench, frag, drawn, samplers=samplers)


def _alone(bench: Bench, mesh: str = "cells.mesh", task: str | None = None, *, frag: str = "alone.frag", storage=(),
           cull: str = "none", name: str = "cells", samplers=(), depth_first: bool = False, per_triangle=(), **fields):
    """The cells drawn by their mesh stage and nothing else."""
    from rendering.native.mode import PassGeometry

    stages = _stages(bench, mesh, task, depth_first=depth_first, per_triangle=per_triangle)
    drawn = PassGeometry(mesh_shader=stages, storage=storage, cull=cull)
    return _pass(bench, frag, drawn, name=name, samplers=samplers, **fields)


def _show(bench: Bench, name: str = "show", target: str | None = None):
    from rendering.native.mode import ModePass

    return ModePass(name, bench.packs["show.frag"], "replace", target=target)


def _targets(samples: int = 1, beside: bool = False):
    from rendering.native.mode import ModeTarget, TargetAttachment

    colour = (TargetAttachment("colour", "rgba8"),)
    return (ModeTarget("before", colour, size=(32, 32), allocation="exact"),
            ModeTarget("cells", colour, size=(128, 128), depth=True, samples=samples, allocation="exact"),
            ModeTarget("after", colour, size=(32, 32), allocation="exact"),
            ModeTarget("seen", colour, size=(128, 128), allocation="exact"),
            *((ModeTarget("beside", colour, size=(32, 32), allocation="exact"),) if beside else ()))


def _passes(bench: Bench, cells, first=()):
    """``cells``: the pass on the cells' target, or a row of them."""
    from rendering.native.mode import ModePass, PassSampler

    copied = ModePass("seen", bench.packs["copy.frag"], "replace", target="seen",
                      samplers=(PassSampler("u_cells", "cells.colour", "nearest"),))
    row = cells if isinstance(cells, tuple) else (cells,)
    return (*first, _show(bench, "before", "before"), *row, _show(bench, "after", "after"), copied, _show(bench))


def _counts(bench: Bench) -> dict:
    return json.loads(bench.core.module.mesh_shader_counts())


def _drawn(bench: Bench, cells, *, samples: int = 1, settings=(None,), first=(), beside: bool = False,
           **resources) -> tuple[list, dict]:
    """The cells' target at each of ``settings`` (changes to SETTINGS), and what the core counted. ``beside``: with
    ``BESIDE``'s picture."""
    before = _counts(bench)
    first = (*first, *((_show(bench, "beside", "beside"),) if beside else ()))
    with Run(bench, _passes(bench, cells, first), _targets(samples, beside), SETTINGS, **resources) as run:
        got = []
        for change in settings:
            read = run.read(dict(SETTINGS, **(change or {})))
            got.append((read["seen.colour"]["array"].copy(), read["after.colour"]["array"].copy()))
    after = _counts(bench)
    return got, {key: after[key] - before[key] for key in after}


def _compare(checks: dict, facts: dict, name: str, mesh, vertex, counted: dict, expected_draws: bool = True,
             pipelines: int = 1) -> None:
    import numpy as np

    for index, ((a, after_a), (b, after_b)) in enumerate(zip(mesh, vertex)):
        off = int(np.abs(a.astype(int) - b.astype(int)).max(axis=-1).astype(bool).sum())
        facts[f"{name}_{index}"] = {"pixels_apart": off, "covered": int((a[..., 3] > 0).sum())}
        checks[f"{name}_{index}_is_the_vertex_form"] = off == 0
        checks[f"{name}_{index}_the_next_pass_draws"] = bool((after_a == after_b).all() and after_a.any())
    facts[f"{name}_counts"] = counted
    checks[f"{name}_drew_by_its_mesh_stage"] = (
        counted["draws"] > 0 and counted["pipelines"] == pipelines) is expected_draws


# ---------------------------------------------------------------------------------------------------------- the rounds

def round_forms(bench: Bench) -> dict:
    checks, facts = {}, {}
    counts = (None, {"cells": 37}, {"cells": 0}, None)
    for name, samples, fields, settings in (("plain", 1, {}, counts), ("four_samples", 4, {}, (None,)),
                                            ("back_culled", 1, {"cull": "back"}, (None,)),
                                            ("front_culled", 1, {"cull": "front"}, (None,)),
                                            ("back_culled_cw", 1, {"cull": "back", "front_face": "cw"}, (None,))):
        mesh, counted = _drawn(bench, _cells(bench, **fields), samples=samples, settings=settings)
        vertex, _none = _drawn(bench, _cells(bench, mesh=None, **fields), samples=samples, settings=settings)
        _compare(checks, facts, name, mesh, vertex, counted)
    covered = [facts[f"plain_{i}"]["covered"] for i in range(4)]
    checks["fewer_cells_cover_less_and_none_nothing"] = covered[0] == covered[3] > covered[1] > covered[2] == 0
    culled = {facts[f"{name}_0"]["covered"] > 0 for name in ("back_culled", "front_culled")}
    checks["one_face_is_seen_and_the_other_is_not"] = culled == {True, False}
    return verdict(checks, facts)


def round_task(bench: Bench) -> dict:
    checks, facts = {}, {}
    mesh, counted = _drawn(bench, _cells(bench, mesh="sent.mesh", task="every.task"))
    vertex, _none = _drawn(bench, _cells(bench, mesh=None, vertex="even.vert"))
    _compare(checks, facts, "every_other", mesh, vertex, counted)
    checks["half_of_them"] = 0 < facts["every_other_0"]["covered"] < 128 * 128
    return verdict(checks, facts)


def _written_heights(bench: Bench) -> dict:
    """What makes the cells' heights in a storage buffer, in every record."""
    from rendering.native.mode import ComputeBinding, ComputePass, StorageBuffer

    return {"first": (ComputePass("heights", bench.packs["heights.comp"], trigger="draw", groups=(1, 1, 1),
                                  bindings=(ComputeBinding("Heights", "heights", "buffer", "write"),)),),
            "buffers": (StorageBuffer("heights", 4 * CELLS),)}


def round_storage(bench: Bench) -> dict:
    checks, facts = {}, {}
    fields, storage = _written_heights(bench), (("Heights", "heights"),)
    mesh, counted = _drawn(bench, _cells(bench, mesh="stored.mesh", vertex="stored.vert", storage=storage), **fields)
    vertex, _none = _drawn(bench, _cells(bench, mesh=None, vertex="stored.vert", storage=storage), **fields)
    _compare(checks, facts, "heights", mesh, vertex, counted)
    flat, _none = _drawn(bench, _cells(bench, mesh=None))
    checks["the_heights_are_what_is_seen"] = bool((flat[0][0] != vertex[0][0]).any())
    return verdict(checks, facts)


def round_alone(bench: Bench) -> dict:
    checks, facts = {}, {}
    storage = (("Heights", "heights"),)
    for name, alone, beside, fields in (
            ("plain", _alone(bench), _cells(bench, mesh=None), {"settings": (None, {"cells": 0}, None)}),
            ("four_samples", _alone(bench), _cells(bench, mesh=None), {"samples": 4}),
            ("culled", _alone(bench, cull="back"), _cells(bench, mesh=None, cull="back"), {}),
            ("task", _alone(bench, "sent.mesh", "every.task"), _cells(bench, mesh=None, vertex="even.vert"), {}),
            ("stored", _alone(bench, "stored.mesh", frag="stored.frag", storage=storage),
             _cells(bench, mesh=None, vertex="stored.vert", storage=storage), _written_heights(bench))):
        mesh, counted = _drawn(bench, alone, **fields)
        vertex, _none = _drawn(bench, beside, **fields)
        _compare(checks, facts, name, mesh, vertex, counted)
        checks[f"{name}_has_no_vertex_form"] = counted["vertex_forms"] == 0
    return verdict(checks, facts)


def round_textures(bench: Bench) -> dict:
    from rendering.native.mode import ComputeBinding, ComputePass, PassSampler, StorageImage

    checks, facts = {}, {}
    field = {"samplers": (PassSampler("u_field", "field", "nearest"),)}
    written = {"first": (ComputePass("field", bench.packs["field.comp"], trigger="draw", groups=(1, 1, 1),
                                     bindings=(ComputeBinding("uField", "field", "image", "write"),)),),
               "images": (StorageImage("field", (CELLS, 1), "rgba32f"),)}
    records, own = (None, {"cells": 37}, None), {"samplers": (PassSampler("u_beside", "beside.colour", "nearest"),)}
    for name, mesh, vertex, beside, fields in (
            ("in_the_mesh_stage", _alone(bench, "tinted.mesh"),
             _cells(bench, mesh=None, vertex="apart.vert", **own), True, {}),
            ("in_the_task_stage", _alone(bench, "sent.mesh", "chosen.task"),
             _cells(bench, mesh=None, vertex="chosen.vert", **own), True, {}),
            ("an_image_written_each_record", _alone(bench, "fielded.mesh", frag="fielded.frag", **field),
             _cells(bench, mesh=None, vertex="fielded.vert", **field), False, written)):
        drawn, counted = _drawn(bench, mesh, settings=records, **fields)
        ordinary, _none = _drawn(bench, vertex, settings=records, beside=beside, **fields)
        _compare(checks, facts, name, drawn, ordinary, counted)
    beside, counted = _drawn(bench, _cells(bench, mesh="tinted.mesh", vertex="tinted.vert"), settings=records)
    ordinary, _none = _drawn(bench, _cells(bench, mesh=None, vertex="apart.vert", **own), settings=records, beside=True)
    _compare(checks, facts, "beside_a_vertex_form", beside, ordinary, counted)
    plain, _none = _drawn(bench, _cells(bench, mesh=None))
    for name in ("in_the_mesh_stage", "in_the_task_stage", "an_image_written_each_record"):
        checks[f"{name}_is_seen"] = facts[f"{name}_0"]["covered"] > 0
    checks["the_texture_is_what_is_seen"] = bool((plain[0][0] != ordinary[0][0]).any())
    return verdict(checks, facts)


def round_triangles(bench: Bench) -> dict:
    checks, facts = {}, {}
    shade = {"frag": "triangles.frag", "per_triangle": ("vShade",)}
    vertex, _none = _drawn(bench, _cells(bench, mesh=None, vertex="shaded.vert", frag="shaded.frag", corners=6))
    for name, cells, pipelines in (
            ("one_run", _alone(bench, "triangles.mesh", **shade), 1),
            ("depth_first", _alone(bench, "still_triangles.mesh", depth_first=True, **shade), 2)):
        mesh, counted = _drawn(bench, cells)
        _compare(checks, facts, name, mesh, vertex, counted, pipelines=pipelines)
    plain, _none = _drawn(bench, _cells(bench, mesh=None))
    checks["the_triangles_differ"] = bool((plain[0][0] != vertex[0][0]).any())
    return verdict(checks, facts)


@contextlib.contextmanager
def _timed(bench: Bench, run: Run, *controls: str):
    """The host's timer on with these controls; what is given takes the units' samples of a few records."""
    run.read()
    run.host.set_gpu_timer(True)
    for name in ("time_scene_passes", *controls):
        if not bench.core.module.stage_control(name, True):
            raise RuntimeError(f"this module has no {name}")

    def taken() -> list:
        run.host.frames(2)
        run.host.gpu_samples()
        for _ in range(8):
            run.read()
        run.host.frames(4)
        return [s for s in run.host.gpu_samples() if s.kind == 5]

    try:
        yield taken
    finally:
        for name in ("time_scene_passes", *controls):
            bench.core.module.stage_control(name, False)
        run.host.set_gpu_timer(False)


#: The cells' pass among ``_passes`` without a compute entry before it.
CELLS_PASS = 1


def _run_us(bench: Bench, cells, samples: int) -> float:
    """The GPU's time for the run on the cells' target, each cell as wide as the target."""
    with Run(bench, _passes(bench, cells), _targets(samples), dict(SETTINGS, u_reach=[16.0, 0.0, 0.0, 0.0])) as run, \
            _timed(bench, run) as taken:
        times = sorted(s.nanoseconds for s in taken() if s.pass_index == CELLS_PASS and s.part_name == "unit")
    return times[len(times) // 2] / 1e3 if times else 0.0


def round_depth_first(bench: Bench) -> dict:
    checks, facts = {}, {}
    records = (None, {"cells": 37}, {"cells": 0}, None)

    def row(depth_first: bool, mesh: str = "still.mesh", task: str | None = None, frag: str = "alone.frag"):
        # Both before the first one's colour: what the nearer of them hides of the other is not shaded either.
        return (_alone(bench, mesh, task, frag=frag, depth_first=depth_first),
                _alone(bench, "nearer.mesh", frag=frag, name="nearer", depth_first=depth_first))

    for samples in (1, 4):
        ordinary, _none = _drawn(bench, _cells(bench, mesh=None), samples=samples, settings=records)
        for name, cells in (("alone", _alone(bench, "still.mesh", depth_first=True)),
                            ("beside_a_vertex_form", _cells(bench, mesh="still.mesh", depth_first=True))):
            mesh, counted = _drawn(bench, cells, samples=samples, settings=records)
            _compare(checks, facts, f"{name}_{samples}x", mesh, ordinary, counted, pipelines=2)
        for name, stages in (("a_row", ("still.mesh",)),
                             ("a_row_with_a_task_stage", ("still_sent.mesh", "every.task"))):
            plain, _none = _drawn(bench, row(False, *stages), samples=samples, settings=records)
            mesh, counted = _drawn(bench, row(True, *stages), samples=samples, settings=records)
            _compare(checks, facts, f"{name}_{samples}x", mesh, plain, counted, pipelines=4)
        # 128 sheets over each other in no order: as they come a pixel is shaded several times, behind their depth once.
        took = [_run_us(bench, row(first, frag="dear.frag"), samples) for first in (False, True)]
        facts[f"dear_pixels_{samples}x_us"] = {"as_they_come": took[0], "depth_first": took[1]}
        checks[f"what_is_hidden_is_not_shaded_{samples}x"] = 0.0 < took[1] < 0.6 * took[0]
    # A fragment that leaves holes is taken where it tests before it runs: its depth is the whole triangle's either way.
    plain, _none = _drawn(bench, _alone(bench, "still.mesh", frag="early.frag"))
    mesh, counted = _drawn(bench, _alone(bench, "still.mesh", frag="early.frag", depth_first=True))
    _compare(checks, facts, "holes_tested_early", mesh, plain, counted, pipelines=2)
    whole, _none = _drawn(bench, _alone(bench, "still.mesh"))
    checks["the_holes_are_seen"] = bool((plain[0][0] != whole[0][0]).any())
    return verdict(checks, facts)


def round_parts(bench: Bench) -> dict:
    checks, facts = {}, {}
    first, second = CELLS_PASS, CELLS_PASS + 1
    row = (_alone(bench), _alone(bench, "nearer.mesh", name="nearer", depth_first=True))
    with Run(bench, _passes(bench, row), _targets(4), SETTINGS) as run:
        for name, controls in (("whole", ()), ("parts", ("time_scene_run_parts",))):
            with _timed(bench, run, *controls) as taken:
                samples = [s for s in taken() if s.pass_index in (first, second)]
                timer = (run.host.state().get("driver") or {}).get("gpu_timer") or {}
            told: dict = {}
            for s in samples:
                told.setdefault((s.pass_index, s.part_name), []).append(s.nanoseconds)
            facts[name] = {f"{index}:{part}": {"times": len(ns), "median_us": sorted(ns)[len(ns) // 2] / 1e3}
                           for (index, part), ns in sorted(told.items())}
            checks[f"{name}_times_are_times"] = bool(samples) and all(0 <= s.nanoseconds < 10**9 for s in samples)
            checks[f"{name}_says_no_error"] = timer.get("error") == "" and timer.get("over_capacity") == 0
            told_parts = {key for key in told if key[1] not in ("nearest", "self_mips")}
            wanted = ({(first, "unit")} if name == "whole" else
                      {(first, "run_open"), (first, "run_draw"), (second, "run_depth"), (second, "run_draw"),
                       (first, "run_resolve")})
            facts[f"{name}_parts"] = sorted(f"{index}:{part}" for index, part in told_parts)
            checks[f"{name}_names_each_part"] = told_parts == wanted
    return verdict(checks, facts)


def _pass_counts(bench: Bench, cells, samples: int = 1, count: int = CELLS) -> list:
    """What each pass on the cells' target worked on (``count_scene_passes``), each pass a run of its own."""
    row = cells if isinstance(cells, tuple) else (cells,)
    with Run(bench, _passes(bench, row), _targets(samples), dict(SETTINGS, cells=count)) as run, \
            _timed(bench, run, "count_scene_passes", "split_scene_runs") as taken:
        told = {s.pass_index: s.counts for s in taken() if s.part_name == "unit" and s.counts is not None}
    return [told.get(CELLS_PASS + index) for index in range(len(row))]


def round_counted(bench: Bench) -> dict:
    """A pass drawn by its mesh stage is counted like one drawn by a vertex pack, and the layer has nothing to say."""
    checks, facts = {}, {}
    for name, samples, mesh, vertex in (
            ("one_draw", 1, _alone(bench), _cells(bench, mesh=None)),
            ("four_samples", 4, _alone(bench), _cells(bench, mesh=None)),
            ("beside_a_vertex_form", 1, _cells(bench), _cells(bench, mesh=None)),
            ("depth_first", 1, _alone(bench, "still.mesh", depth_first=True), None),
            ("a_row", 1, (_alone(bench), _alone(bench, "nearer.mesh", name="nearer")), None)):
        got = _pass_counts(bench, mesh, samples)
        facts[name] = [None if c is None else dict(vars(c)) for c in got]
        checks[f"{name}_is_counted"] = all(c is not None and c.fragments > 0 and c.samples_passed > 0 for c in got)
        if vertex is not None and checks[f"{name}_is_counted"]:
            ordinary = _pass_counts(bench, vertex, samples)[0]
            facts[f"{name}_by_vertices"] = dict(vars(ordinary))
            # A multisampled target is cleared by a draw over all of it, which is no mesh draw's.
            cleared = 128 * 128 if samples > 1 else 0
            checks[f"{name}_as_the_vertex_form"] = ((got[0].fragments + cleared, got[0].samples_passed + samples * cleared)
                                                    == (ordinary.fragments, ordinary.samples_passed))
    few = _pass_counts(bench, _alone(bench), count=37)[0]
    checks["fewer_cells_count_less"] = few is not None and 0 < few.fragments < facts["one_draw"][0]["fragments"]
    return verdict(checks, facts)


def round_unready(bench: Bench) -> dict:
    """The control: a mesh stage reads what the record has just written without the barrier before it. The layer must
    see it (``HARNESS`` names the round among those it reports on), or the other rounds' silence says nothing."""
    checks, facts = {}, {}
    checks["the_control_is_there"] = bool(bench.core.module.stage_control("skip_mesh_reads_ready", True))
    try:
        for name, cells, fields in (("buffer", _alone(bench, "stored.mesh", frag="stored.frag",
                                                      storage=(("Heights", "heights"),)), _written_heights(bench)),
                                    ("texture", _alone(bench, "tinted.mesh"), {})):
            _got, counted = _drawn(bench, cells, **fields)
            facts[name] = counted
            checks[f"{name}_was_read_by_a_mesh_stage"] = counted["draws"] > 0
    finally:
        bench.core.module.stage_control("skip_mesh_reads_ready", False)
    return verdict(checks, facts)


#: How often ``round_repeated`` times each form, in turns.
TURNS = 40


def round_repeated(bench: Bench) -> dict:
    """The record's time with the barrier that stands before a mesh stage's read in every record, although nobody writes
    the texture, because a fragment stage samples it too; and without it. The pass before is as dear as passes get, so a
    mesh pass that need not wait for it could begin a good deal earlier."""
    from rendering.native.mode import ModeTarget, PassSampler, TargetAttachment

    checks, facts, times, pictures = {}, {}, {True: [], False: []}, {}
    still = (PassSampler("u_before", "still", "nearest"),)
    ordinary = forced(_cells(bench, mesh=None, frag="dear.frag"), target="first", name="ordinary", samplers=still)
    mesh = forced(_alone(bench, "tinted.mesh"), samplers=still)
    first = ModeTarget("first", (TargetAttachment("colour", "rgba8"),), size=(512, 512), depth=True, allocation="exact")
    control = lambda skip: bench.core.module.stage_control("skip_mesh_reads_ready", skip)
    with Run(bench, _passes(bench, (ordinary, mesh)), (*_targets(), first), SETTINGS) as run:
        run.scene.mode.texture("still", bytes(range(256)) * 16, (32, 32))
        run.read()
        run.host.set_gpu_timer(True)
        try:
            for turn in range(TURNS):
                for skip in ((False, True) if turn % 2 else (True, False)):
                    control(skip)
                    run.host.frames(2)
                    run.host.gpu_samples()
                    for _ in range(4):
                        pictures[skip] = run.read()["seen.colour"]["array"].copy()
                    run.host.frames(3)
                    took = sorted(s.nanoseconds / 1e3 for s in run.host.gpu_samples() if s.kind_name == "surface")
                    times[skip].append(took[len(took) // 2] if took else 0.0)
        finally:
            control(False)
            run.host.set_gpu_timer(False)
    apart = sorted(1.0 - without / with_it for with_it, without in zip(times[False], times[True]) if with_it)
    for name, skip in (("with_the_barrier", False), ("without", True)):
        ordered = sorted(times[skip])
        facts[name] = {"median_us": ordered[TURNS // 2], "quarters_us": [ordered[TURNS // 4], ordered[3 * TURNS // 4]]}
    checks["every_turn_was_timed"] = len(apart) == TURNS and all(times[True])
    if apart:
        facts["the_barrier_s_share"] = {"median": apart[len(apart) // 2], "dearer_in": sum(a > 0 for a in apart),
                                        "of": len(apart)}
    checks["the_picture_is_the_same"] = bool((pictures[False] == pictures[True]).all())
    return verdict(checks, facts)


def round_refusals(bench: Bench) -> dict:
    checks, facts = {}, {}
    good, still = _cells(bench), "still.mesh"

    def shaped(**fields):
        return forced(good, geometry=forced(good.geometry, **fields))

    def staged(mesh: bytes, task: bytes = b"", groups=("cells", 1, 1), **asked):
        return shaped(mesh_shader=forced(good.geometry.mesh_shader, mesh=mesh, task=task, groups=groups, **asked))

    def shades(mesh: str, frag: str, *names: str):
        return _alone(bench, mesh, frag=frag, per_triangle=names)

    packs = bench.packs
    cases = {
        "nothing_wrong": (good, ""),
        "nothing_wrong_alone": (_alone(bench), ""),
        "nothing_wrong_depth_first": (_alone(bench, still, depth_first=True), ""),
        "no_spirv": (staged(b"not a shader"), "its mesh stage is no SPIR-V"),
        "cut_short": (staged(packs["cells.mesh"][:24]), "cut short"),
        "a_task_stage_as_the_mesh": (staged(packs["every.task"]), "is not one mesh stage named main"),
        "a_mesh_stage_as_the_task": (staged(packs["cells.mesh"], packs["cells.mesh"]), "is not one task stage named main"),
        "a_block_its_packs_lack": (staged(packs["foreign.mesh"]), "a uniform block at binding 9"),
        "storage_its_packs_lack": (staged(packs["stored.mesh"]), "reads storage at binding 5"),
        "an_input_left_unwritten": (staged(packs["elsewhere.mesh"]), "its mesh stage does not write"),
        "into_the_card": (forced(good, target=None, depth_test=None, depth_write=False), "\"mesh_shader\" is"),
        "two_counts": (staged(packs["cells.mesh"], groups=("cells", 1)), "\"mesh_shader\" is"),
        # Textures.
        "a_texture_its_packs_lack": (staged(packs["fielded.mesh"]), "reads a texture at binding 3"),
        "a_texture_of_another_kind": (staged(packs["solid.mesh"]), "reads the sampler 'u_before' as another kind"),
        "a_storage_image": (staged(packs["image.mesh"]), "at binding 1 that is no sampler2D"),
        # A pass that stands alone.
        "alone_with_vertices": (forced(_alone(bench), geometry=forced(good.geometry, vertex_pack=b"")),
                                "declares geometry without its own vertex stage"),
        # Values for each triangle.
        "a_name_its_fragment_lacks": (shades("cells.mesh", "alone.frag", "vNothing"),
                                      "which its fragment does not read"),
        "a_value_its_mesh_has_for_each_corner": (shades("corners.mesh", "triangles.frag", "vShade"),
                                                 "its mesh stage has it for each vertex"),
        "a_value_its_fragment_has_for_each_corner": (shades("triangles.mesh", "corners.frag", "vShade"),
                                                     "its fragment stage has it for each vertex"),
        "a_value_nobody_named": (shades("triangles.mesh", "triangles.frag"), "\"per_triangle\" does not name it"),
        "a_value_beside_a_vertex_form": (staged(packs["cells.mesh"], per_triangle=("vColour",)),
                                         "has no value for a triangle"),
        # Depth first.
        "a_depth_not_written": (_alone(bench, still, depth_first=True, depth_write=False),
                                "less or less_equal that writes"),
        "a_blend": (_alone(bench, still, depth_first=True, blend="alpha"), "replaced, not blended"),
        "positions_free_to_differ": (_alone(bench, "cells.mesh", depth_first=True), "gl_Position is invariant"),
        "holes_tested_late": (_alone(bench, still, frag="holes.frag", depth_first=True), "leaves the depth alone"),
    }
    for name, (cells, reason) in cases.items():
        try:
            bench.core.mode_program_layout(_passes(bench, cells), _targets())
            found = ""
        except ValueError as exc:
            found = str(exc)
        facts[name] = found
        checks[name] = (found == "") if not reason else reason in found
    # The device's own limits: a stage past them is not built, a count past them is not drawn, each by its reason.
    facts["huge"] = drawn_reason(bench, _passes(bench, staged(packs["huge.mesh"])), _targets(), SETTINGS)
    checks["a_stage_past_the_device"] = "its mesh's vertices is 100000 and the device's limit" in facts["huge"]
    with Run(bench, _passes(bench, good), _targets(), dict(SETTINGS, cells=60_000_000)) as run:
        run.read()
        facts["groups"] = (run.state.get("mesh_buffers") or {}).get("draws_refused")
    checks["groups_past_the_device"] = "mesh workgroup(s), past the device's" in str(facts["groups"])
    facts["after"] = drawn_reason(bench, _passes(bench, good), _targets(), SETTINGS)
    checks["a_good_one_draws_after_them"] = facts["after"] == ""
    return verdict(checks, facts)


def _vertex_form_alone(bench: Bench, checks: dict, facts: dict) -> None:
    mesh, counted = _drawn(bench, _cells(bench))
    vertex, _none = _drawn(bench, _cells(bench, mesh=None))
    _compare(checks, facts, "alone", mesh, vertex, counted, expected_draws=False)
    checks["nothing_was_made_of_the_mesh_stage"] = counted["pipelines"] == counted["draws"] == 0
    checks["and_it_was_counted"] = counted["vertex_forms"] >= 1


def round_absent(bench: Bench) -> dict:
    checks, facts = {}, {}
    checks["the_control_is_there"] = bool(bench.core.module.stage_control("device_without_mesh_shader", True))
    try:
        _vertex_form_alone(bench, checks, facts)
        facts["huge"] = drawn_reason(bench, _passes(bench, _cells(bench, mesh="huge.mesh")), _targets(), SETTINGS)
        checks["not_even_one_past_the_limits"] = facts["huge"] == ""
        facts["alone"] = drawn_reason(bench, _passes(bench, _alone(bench)), _targets(), SETTINGS)
        checks["one_that_stands_alone_says_why"] = (
            "pass 'cells' is drawn by its mesh stage alone: VK_EXT_mesh_shader" in facts["alone"])
    finally:
        bench.core.module.stage_control("device_without_mesh_shader", False)
    return verdict(checks, facts)


def round_opengl(bench: Bench) -> dict:
    checks, facts = {}, {}
    _vertex_form_alone(bench, checks, facts)
    return verdict(checks, facts)


# ------------------------------------------------------------------------------------------------------------- the run

VULKAN = ("vulkan",)
HARNESS = round_harness.Harness(
    script=Path(__file__).resolve(), doc=__doc__, title="MESH SHADERS", evidence="mesh_shaders", bake=bake,
    rounds={"forms": (round_forms, VULKAN), "task": (round_task, VULKAN), "storage": (round_storage, VULKAN),
            "alone": (round_alone, VULKAN), "textures": (round_textures, VULKAN),
            "triangles": (round_triangles, VULKAN), "depth_first": (round_depth_first, VULKAN),
            "parts": (round_parts, VULKAN), "refusals": (round_refusals, VULKAN), "absent": (round_absent, VULKAN),
            "opengl": (round_opengl, ("opengl",)), "counted": (round_counted, VULKAN),
            "repeated": (round_repeated, VULKAN), "unready": (round_unready, VULKAN)},
    reported={"unready": "M"})


def main(argv: list[str] | None = None) -> int:
    return round_harness.main(HARNESS, argv)


if __name__ == "__main__":
    raise SystemExit(main())
