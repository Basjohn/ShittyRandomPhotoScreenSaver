"""Mesh shaders in the native core (N6.7, Docs/Tasks/Design/N6_7_Mesh.md; ABI 86, Vulkan): a geometry pass drawn by its
mesh stage (and task stage) against the same pass drawn by its vertex form, pixel for pixel. The declarations are
``tests/test_native_core_mesh_shader.py``'s; this is the GPU's side.

Rounds:
  forms       sixty-four overlapping cells at mixed depths, their colours from a uniform block and a texture an earlier
              pass drew: the mesh form is the vertex form's picture exactly, at one and four samples, with either face
              culled, at 64, 37 and 0 cells; the pass after it draws as ever.
  task        a task stage that sends every other cell: what the vertex form draws of those alone.
  storage     the cells' heights written by a compute entry in the same record.
  refusals    each program the core must not take, by its own reason; a workgroup count past the device's limit.
  absent      a device without mesh shaders draws the vertex form and makes nothing of the mesh stage.
  opengl      (OpenGL) the vertex form.

Usage (repository venv, from the checkout holding the built module; needs shaderc, tools/mesh_shader_bake.py):
  python native/core/python/mesh_shader_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\Temp\\Scratch\\SRPSS\\native_spike\\validation_layers\\extracted [--rounds forms task]
Evidence: .artifacts/evidence/native_core/mesh_shaders/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import round_harness  # noqa: E402
from round_harness import Bench, Run, drawn_reason, forced, verdict  # noqa: E402

SIDE, CELLS = 8, 64

# ------------------------------------------------------------------------------------------------- the harness's shaders

BLOCK = """
layout(std140, binding = 18) uniform Cells { vec4 u_tint; vec4 u_reach; };
"""
#: Where a corner of a cell stands: a quad wider than its place, at a depth that shuffles which is in front.
PLACE = """
float cellDepth(int cell) { return 0.1 + 0.8 * float((cell * 37) %% 64) / 64.0%(height)s; }
vec4 cellCorner(int cell, int corner)
{
    vec2 at = vec2(float(cell %% 8), float(cell / 8)) + (vec2(float(corner & 1), float(corner >> 1)) - 0.5) * u_reach.x + 0.5;
    return vec4(at / 4.0 - 1.0, cellDepth(cell) + 0.02 * float(corner & 1), 1.0);
}
vec3 cellColour(int cell, int corner) { return u_tint.rgb * vec3(float(cell) / 64.0, float(corner) / 3.0, 0.5); }
"""
HEIGHTS = """
layout(std430, binding = 5) readonly buffer Heights { float heights[]; };
"""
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
MESH = """#version 460
#extension GL_EXT_mesh_shader : require
layout(local_size_x = 1) in;
layout(triangles, max_vertices = 4, max_primitives = 2) out;
layout(location = %(location)s) out vec3 vColour[];
%(block)s
%(payload)s
void main()
{
    int cell = %(cell)s;
    SetMeshOutputsEXT(4, 2);
    for (int corner = 0; corner < 4; ++corner) {
        gl_MeshVerticesEXT[corner].gl_Position = cellCorner(cell, corner);
        vColour[corner] = cellColour(cell, corner)%(more)s;
    }
    gl_PrimitiveTriangleIndicesEXT[0] = uvec3(0, 1, 2);
    gl_PrimitiveTriangleIndicesEXT[1] = uvec3(1, 3, 2);
}
"""
TASK = """#version 460
#extension GL_EXT_mesh_shader : require
layout(local_size_x = 1) in;
struct Sent { int cell; };
taskPayloadSharedEXT Sent sent;
void main()
{
    sent.cell = int(gl_WorkGroupID.x);
    EmitMeshTasksEXT((sent.cell & 1) == 0 ? 1 : 0, 1, 1);
}
"""
FRAG = """#version 440
layout(location = 0) in vec3 vColour;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_before;
void main() { colour = vec4(vColour + 0.25 * texelFetch(u_before, ivec2(gl_FragCoord.xy) / 4, 0).rgb, 1.0); }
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


def _mesh(**changes) -> str:
    place = {"height": changes.pop("height", "")}
    fill = {"location": 0, "block": BLOCK + PLACE % place, "payload": "", "cell": "int(gl_WorkGroupID.x)", "more": ""}
    return MESH % {**fill, **changes}


def _patched(spirv: bytes, mode: int, value: int) -> bytes:
    """``spirv`` with an execution mode's number replaced: what a compiler with its own limits will not write."""
    words = list(struct.unpack(f"<{len(spirv) // 4}I", spirv))
    at = 5
    while at < len(words):
        if words[at] & 0xFFFF == 16 and words[at + 2] == mode:
            words[at + 3] = value
        at += words[at] >> 16
    return struct.pack(f"<{len(words)}I", *words)


def bake(folder: Path, _rounds: tuple[str, ...]) -> dict:
    import probe_rings
    from tools.mesh_shader_bake import compile_stage

    stored = HEIGHTS + BLOCK + PLACE % {"height": " + heights[cell]"}
    plain = BLOCK + PLACE % {"height": ""}
    texts = {"cells.vert": VERT % {"block": plain, "kept": "true"}, "cells.frag": FRAG, "show.frag": SHOW_FRAG,
             "copy.frag": COPY_FRAG,
             "even.vert": VERT % {"block": plain, "kept": "(cell & 1) == 0"},
             "stored.vert": VERT % {"block": stored, "kept": "true"}, "heights.comp": HEIGHTS_COMP}
    packs = {name: probe_rings.bake(text, f"mesh_{name}", folder) for name, text in texts.items()}
    stages = {
        "cells.mesh": _mesh(), "stored.mesh": _mesh(block=stored), "every.task": TASK,
        "sent.mesh": _mesh(payload="struct Sent { int cell; };\ntaskPayloadSharedEXT Sent sent;", cell="sent.cell"),
        "elsewhere.mesh": _mesh(location=3),
        "foreign.mesh": _mesh(block=BLOCK.replace("18", "9") + PLACE % {"height": ""}),
        "samples.mesh": _mesh(payload="layout(binding = 1) uniform sampler2D u_before;",
                              more=" + texelFetch(u_before, ivec2(0), 0).rgb"),
    }
    packs |= {name: compile_stage(text, name) for name, text in stages.items()}
    packs["huge.mesh"] = _patched(packs["cells.mesh"], 26, 100000)              # OutputVertices
    return packs


# ---------------------------------------------------------------------------------------------------------- the pieces

SETTINGS = {"u_tint": [1.0, 0.5, 0.75, 1.0], "u_reach": [1.6, 0.0, 0.0, 0.0], "cells": CELLS}


def _cells(bench: Bench, *, mesh: str | None = "cells.mesh", task: str | None = None, vertex: str = "cells.vert",
           groups=("cells", 1, 1), storage=(), **geometry):
    from rendering.native.mode import MeshShader, ModePass, PassGeometry, PassSampler

    stages = MeshShader(bench.packs[mesh], groups, bench.packs[task] if task else b"") if mesh else None
    return ModePass("cells", bench.packs["cells.frag"], "replace", target="cells", depth_test="less", depth_write=True,
                    samplers=(PassSampler("u_before", "before.colour", "nearest"),),
                    geometry=PassGeometry(bench.packs[vertex], topology="triangle_strip", vertices=4, instances="cells",
                                          storage=storage, mesh_shader=stages, **geometry))


def _show(bench: Bench, name: str = "show", target: str | None = None):
    from rendering.native.mode import ModePass

    return ModePass(name, bench.packs["show.frag"], "replace", target=target)


def _targets(samples: int = 1):
    from rendering.native.mode import ModeTarget, TargetAttachment

    colour = (TargetAttachment("colour", "rgba8"),)
    return (ModeTarget("before", colour, size=(32, 32), allocation="exact"),
            ModeTarget("cells", colour, size=(128, 128), depth=True, samples=samples, allocation="exact"),
            ModeTarget("after", colour, size=(32, 32), allocation="exact"),
            ModeTarget("seen", colour, size=(128, 128), allocation="exact"))


def _passes(bench: Bench, cells, first=()):
    from rendering.native.mode import ModePass, PassSampler

    copied = ModePass("seen", bench.packs["copy.frag"], "replace", target="seen",
                      samplers=(PassSampler("u_cells", "cells.colour", "nearest"),))
    return (*first, _show(bench, "before", "before"), cells, _show(bench, "after", "after"), copied, _show(bench))


def _counts(bench: Bench) -> dict:
    return json.loads(bench.core.module.mesh_shader_counts())


def _drawn(bench: Bench, cells, *, samples: int = 1, settings=(None,), first=(), buffers=()) -> tuple[list, dict]:
    """The cells' target at each of ``settings`` (changes to SETTINGS), and what the core counted."""
    before = _counts(bench)
    with Run(bench, _passes(bench, cells, first), _targets(samples), SETTINGS, buffers=buffers) as run:
        got = []
        for change in settings:
            read = run.read(dict(SETTINGS, **(change or {})))
            got.append((read["seen.colour"]["array"].copy(), read["after.colour"]["array"].copy()))
    after = _counts(bench)
    return got, {key: after[key] - before[key] for key in after}


def _compare(checks: dict, facts: dict, name: str, mesh, vertex, counted: dict, expected_draws: bool = True) -> None:
    import numpy as np

    for index, ((a, after_a), (b, after_b)) in enumerate(zip(mesh, vertex)):
        off = int(np.abs(a.astype(int) - b.astype(int)).max(axis=-1).astype(bool).sum())
        facts[f"{name}_{index}"] = {"pixels_apart": off, "covered": int((a[..., 3] > 0).sum())}
        checks[f"{name}_{index}_is_the_vertex_form"] = off == 0
        checks[f"{name}_{index}_the_next_pass_draws"] = bool((after_a == after_b).all() and after_a.any())
    facts[f"{name}_counts"] = counted
    checks[f"{name}_drew_by_its_mesh_stage"] = (counted["draws"] > 0 and counted["pipelines"] == 1) is expected_draws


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


def round_storage(bench: Bench) -> dict:
    from rendering.native.mode import ComputeBinding, ComputePass, StorageBuffer

    checks, facts = {}, {}
    fields = {"first": (ComputePass("heights", bench.packs["heights.comp"], trigger="draw", groups=(1, 1, 1),
                                    bindings=(ComputeBinding("Heights", "heights", "buffer", "write"),)),),
              "buffers": (StorageBuffer("heights", 4 * CELLS),)}
    storage = (("Heights", "heights"),)
    mesh, counted = _drawn(bench, _cells(bench, mesh="stored.mesh", vertex="stored.vert", storage=storage), **fields)
    vertex, _none = _drawn(bench, _cells(bench, mesh=None, vertex="stored.vert", storage=storage), **fields)
    _compare(checks, facts, "heights", mesh, vertex, counted)
    flat, _none = _drawn(bench, _cells(bench, mesh=None))
    checks["the_heights_are_what_is_seen"] = bool((flat[0][0] != vertex[0][0]).any())
    return verdict(checks, facts)


def round_refusals(bench: Bench) -> dict:
    checks, facts = {}, {}
    good = _cells(bench)

    def shaped(**fields):
        return forced(good, geometry=forced(good.geometry, **fields))

    def staged(mesh: bytes, task: bytes = b"", groups=("cells", 1, 1)):
        return shaped(mesh_shader=forced(good.geometry.mesh_shader, mesh=mesh, task=task, groups=groups))

    packs = bench.packs
    cases = {
        "nothing_wrong": (good, ""),
        "no_spirv": (staged(b"not a shader"), "its mesh stage is no SPIR-V"),
        "cut_short": (staged(packs["cells.mesh"][:24]), "cut short"),
        "a_task_stage_as_the_mesh": (staged(packs["every.task"]), "is not one mesh stage named main"),
        "a_mesh_stage_as_the_task": (staged(packs["cells.mesh"], packs["cells.mesh"]), "is not one task stage named main"),
        "a_block_its_packs_lack": (staged(packs["foreign.mesh"]), "a uniform block at binding 9"),
        "storage_its_packs_lack": (staged(packs["stored.mesh"]), "reads storage at binding 5"),
        "a_texture_read": (staged(packs["samples.mesh"]), "reads a texture"),
        "an_input_left_unwritten": (staged(packs["elsewhere.mesh"]), "its mesh stage does not write"),
        "into_the_card": (forced(good, target=None, depth_test=None, depth_write=False), "\"mesh_shader\" is"),
        "two_counts": (staged(packs["cells.mesh"], groups=("cells", 1)), "\"mesh_shader\" is"),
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
            "refusals": (round_refusals, VULKAN), "absent": (round_absent, VULKAN),
            "opengl": (round_opengl, ("opengl",))})


def main(argv: list[str] | None = None) -> int:
    return round_harness.main(HARNESS, argv)


if __name__ == "__main__":
    raise SystemExit(main())
