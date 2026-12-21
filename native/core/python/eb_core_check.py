"""N5.6's built proofs of Extruded Bubble's core boxes (``Current_Plan.md`` N5.6), through ``rendering.native``,
on harness scenes of their own: the module (``release/native_module``, built on GitHub) loaded the product's way in one
child process per graphics API (OpenGL, then Vulkan on the module's own instance and device under validation). No window
is ever visible (hidden hosts only).

The ABI 42 keys the product's face does not speak yet (the port's) are sent as raw declarations (``Raw``) through the
face's own ``program_json``.

Rounds (each with its control):
  limits    a 48-pass, 6-target program admitted and drawn (its last pass's fill read back), nothing recorded at
            rest; 49 passes and 7 targets refused with their reasons; six surface-sized RGBA16F targets' bytes at
            3840x2160.
  compute_bindings  the product's drift shaders admitted together with the 12-buffer graph; a program with 16 buffers
            and 8 bindings in one entry drawn and resized, every clear and prefix copy recorded, nothing at rest;
            17 declarations and 9 bindings refused with their reasons.
  skip      a pass's "when" (a record u32): at 0 it draws nothing (the frame equals the program without it), at 1 it
            draws; mode_entries_skipped counts each skipped record. The defocus step and its near layer skipped at 0:
            the frame equals the program without the layer, stage_defocus_records flat. Control: the program-only form
            (no "when") still draws at 0.
  persistent  ABI 60 (8.W): a persistent target keyed by a record u32 (two passes): kept whole at one key (its pixels
            over records, mode_persistent_runs_kept each, and across a settings change its passes read), drawn whole
            at a new key, and redrawn whole after a resize within its bucket (the content) and past it (a new
            allocation; mode_persistent_runs_redrawn). Control: the same program undeclared draws every record.
  readback  D4's pair-check kernel as a "once" entry with a "readback": read once (check_readbacks +1, about 2 KB), its
            report in the state ("check") exact as DriftSolver.check judges it, taken at a later record (records go on),
            flat over a steady run, the harness readback never used. Control: the kernel without its error terms is
            reported inexact.
  geometry  D3 on a harness writer of geometry_arena.h's layout: one upload a key, the same revision under another
            namespace drawing its own bytes, "@previous" at the swap, a capacity growth, an invalid bank failed once
            with the old drawn, zero residencies after a mode switch and teardown.
  geometry_projection  the native drift projector's D3 keys and canonical family geometry through that same writer.
            Repeat, capacity growth, rebase with the previous geometry, and stale activation isolation.
  geometry_hold  ABI 46: a compute entry whose geometry key is not resident (bank unwritten, then torn) is held at
            each such record with its trigger kept, and dispatched from that trigger once the bank is whole; nothing
            held at rest. Control: an entry of the same trigger without geometry dispatches through the hold.
  probe     a cube drawn face by face (through v_uv and through uMatrix), its prefilter, every face and level read back
            against a CPU twin of probe.py's chain, lookups at levels 0, 2 and 3 and across face edges. Controls:
            swapped faces, a per-face box chain, a clamped (non-seamless) read.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/eb_core_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\Temp\\Scratch\\SRPSS\\native_spike\\validation_layers\\extracted [--rounds limits skip readback]
Evidence: .artifacts/evidence/native_core/n5_6/<date>_<label>/summary.json. The verdict is the last printed line
("N56 VERDICT PASS" or "N56 VERDICT FAIL: ..."). The command exits nonzero on failure.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import vk_validation  # noqa: E402
import host_check  # noqa: E402

APIS = ("opengl", "vulkan")
ROUNDS = ("limits", "skip", "readback", "geometry", "probe", "compute_bindings", "geometry_projection",
          "geometry_hold", "persistent")
CHILD_TIMEOUT_S = 1800
_ALLOWED_ENV: set[str] = set()
OUT: Path | None = None     # the child's evidence folder (set by child)
API = [""]
CARD = (64, 64)
FILL = [0.25, 0.5, 0.75, 1.0]
EXTRA = [0.5, 0.25, 0.0, 0.0]
CODES = {"skip": 210, "skip_plain": 211, "defocus": 212, "defocus_plain": 213, "geometry": 214,
         "geometry_none": 215, "geometry_hold": 216, "persistent": 217, "persistent_plain": 218,
         "persistent_depth": 219}

FILL_FRAG = """#version 440
layout(std140, binding = 18) uniform Fill { vec4 u_fill; };
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
void main() { colour = u_fill; }
"""
EXTRA_FRAG = """#version 440
layout(std140, binding = 18) uniform Extra { vec4 u_extra; };
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
void main() { colour = u_extra; }
"""
GEOMETRY_COMP = """#version 440
layout(local_size_x = 64) in;
layout(std430, binding = 1) readonly buffer Current { vec4 cur[]; };
layout(std430, binding = 2) readonly buffer Previous { vec4 prev[]; };
layout(std430, binding = 3) writeonly buffer Result { vec4 result[]; };
void main() {
    uint i = gl_GlobalInvocationID.x;
    result[i] = cur[i];
    result[64u + i] = prev[i];
}
"""
#: ABI 46's held entry: key B's rows and, in row 64, u_srpss_compute (trigger, last trigger, fresh, dispatches).
HOLD_COMP = """#version 440
layout(local_size_x = 64) in;
layout(std140, binding = 0) uniform HoldDispatch { uvec4 u_srpss_compute; };
layout(std430, binding = 1) readonly buffer Current { vec4 cur[]; };
layout(std430, binding = 2) writeonly buffer Result { vec4 result[]; };
void main() {
    uint i = gl_GlobalInvocationID.x;
    result[i] = cur[i];
    if (i == 0u)
        result[64u] = vec4(u_srpss_compute);
}
"""
#: Its control: the same trigger, no geometry.
HOLD_FREE_COMP = """#version 440
layout(local_size_x = 1) in;
layout(std140, binding = 0) uniform FreeDispatch { uvec4 u_srpss_compute; };
layout(std430, binding = 1) writeonly buffer FreeResult { vec4 free_rows[]; };
void main() {
    free_rows[0] = vec4(u_srpss_compute);
}
"""
PROBE_SIDE = 32
PROBE_LEVELS = (0, 2, 3)          # the lookups' levels (3: a 4x4 face, the cone's blur past a box's)
LOOK_SIZE = (128, 64)


def face_frag(face: int) -> str:
    """A face pass drawing the world direction of its pixel (probe.py's rotation for ``face``), encoded d * 0.5 + 0.5.
    v_uv is y down (render_contract.py), as in a face framebuffer Python draws: OpenGL's NDC y is 1 - 2 v_uv.y."""
    from rendering.quick.scene3d.probe import scene3d_probe_face_rotation

    r = scene3d_probe_face_rotation(face)
    vec = lambda v: "vec3(%r, %r, %r)" % tuple(float(x) for x in v)  # noqa: E731
    return f"""#version 440
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 colour;
void main() {{
    vec2 ndc = vec2(v_uv.x * 2.0 - 1.0, 1.0 - v_uv.y * 2.0);
    vec3 d = normalize({vec(r[0:3])} * ndc.x + {vec(r[3:6])} * ndc.y - {vec(r[6:9])});
    colour = vec4(d * 0.5 + 0.5, 1.0);
}}
"""


FACE_MATRIX_VERT = """#version 440
layout(std140, binding = 18) uniform FaceDraw { mat4 uMatrix; };
layout(location = 0) out vec2 vNdc;
void main() {
    vec2 p = vec2(gl_VertexIndex == 1 ? 3.0 : -1.0, gl_VertexIndex == 2 ? 3.0 : -1.0);
    vNdc = p;
    // uMatrix maps item pixels (y down, one a face texel) to the face's clip space: OpenGL's NDC as item pixels.
    gl_Position = uMatrix * vec4((p.x * 0.5 + 0.5) * 32.0, (0.5 - p.y * 0.5) * 32.0, 0.0, 1.0);
}
"""


def face_matrix_frag(face: int) -> str:
    """The face drawn as probe.py draws it: OpenGL's clip space (NDC from the vertex) through the core's uMatrix."""
    return face_frag(face).replace("layout(location = 0) in vec2 v_uv;", "layout(location = 0) in vec2 vNdc;").replace(
        "vec2 ndc = vec2(v_uv.x * 2.0 - 1.0, 1.0 - v_uv.y * 2.0);", "vec2 ndc = vNdc;").replace(
        "#version 440\n", "#version 440\nlayout(std140, binding = 18) uniform FaceDraw { mat4 uMatrix; };\n")


LOOK_FRAG = """#version 440
layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 l0;
layout(location = 1) out vec4 l2;
layout(location = 2) out vec4 l3;
layout(location = 3) out vec4 dir;
layout(binding = 1) uniform samplerCube uCube;
void main() {
    float lon = (v_uv.x * 2.0 - 1.0) * 3.14159265;
    float lat = (v_uv.y - 0.5) * 3.14159265 * 0.98;
    vec3 d = vec3(cos(lat) * sin(lon), sin(lat), -cos(lat) * cos(lon));
    l0 = vec4(textureLod(uCube, d, 0.0).rgb, 1.0);
    l2 = vec4(textureLod(uCube, d, 2.0).rgb, 1.0);
    l3 = vec4(textureLod(uCube, d, 3.0).rgb, 1.0);
    dir = vec4(d * 0.5 + 0.5, 1.0);
}
"""
SHADERS = {"fill.frag": FILL_FRAG, "extra.frag": EXTRA_FRAG, "geometry.comp": GEOMETRY_COMP, "look.frag": LOOK_FRAG,
           "hold.comp": HOLD_COMP, "hold_free.comp": HOLD_FREE_COMP,
           **{f"face{f}.frag": face_frag(f) for f in range(6)},
           **{f"face_matrix{f}.frag": face_matrix_frag(f) for f in range(6)}, "face_matrix.vert": FACE_MATRIX_VERT}


class Raw:
    """A declaration the face does not speak yet (ABI 42's keys), with its pack, for ``program_json``."""

    def __init__(self, declaration: dict, pack: bytes = b"") -> None:
        self._declaration = declaration
        self.pack = pack

    def declaration(self) -> dict:
        return dict(self._declaration)


def _with(entry, **keys):
    """``entry`` with ABI 42 keys added to its declaration, its class kept (``program_json`` still finds its packs)."""
    import copy

    base = type(entry)
    cls = type(f"With{base.__name__}", (base,), {"declaration": lambda self: dict(base.declaration(self), **keys)})
    made = copy.copy(entry)
    object.__setattr__(made, "__class__", cls)
    return made


# --------------------------------------------------------------------------------------------------- the packs

def _work(out: Path) -> Path:
    path = out / "work"
    path.mkdir(parents=True, exist_ok=True)
    return path


def bake_packs(out: Path) -> None:
    import compute_passes as cp
    import post_stages as ps
    import probe_rings

    folder = _work(out) / "packs"
    src = folder / "src"
    packs = {name: probe_rings.bake(text, name, src) for name, text in SHADERS.items()}
    source, broken = cp.pair_check_sources()
    packs["pair_check.comp"] = probe_rings.bake(source, "pair_check.comp", src)
    packs["pair_check_broken.comp"] = probe_rings.bake(broken, "pair_check_broken.comp", src)
    packs.update({name: probe_rings.bake(text, name, src) for name, text in compute_binding_shaders().items()})
    packs.update({f"post_{k}": v for k, v in ps.bake_all(src).items()})
    for name, data in packs.items():
        (folder / f"{name}.qsb").write_bytes(data)


def load_packs(out: Path) -> dict:
    return {p.name[:-4]: p.read_bytes() for p in (_work(out) / "packs").glob("*.qsb")}


# --------------------------------------------------------------------------------------------------- helpers

def _live(core) -> dict:
    return core.composite_live()


def _delta(after: dict, before: dict, key: str) -> float:
    return (after.get(key) or 0) - (before.get(key) or 0)


def _refusal(call) -> str:
    try:
        call()
    except ValueError as exc:
        return f"refused: {exc}"
    return "admitted"


def _targets(scene, timeout_s: float = 10.0, publish: dict | None = None) -> dict:
    """Every readable target texture after the next record (a streamed scene publishes ``publish`` first)."""
    import scene_target_check as stc

    if publish is not None:
        # The record drawn first (a readback asked with it rides on the record already held), then read as it left it.
        scene.publish(**publish)
        scene.mode.update()
        scene.host.frames(2)
    scene.mode.read_targets()
    scene.mode.update()
    deadline = time.monotonic() + timeout_s
    pixels = None
    while pixels is None and time.monotonic() < deadline:
        scene.host.frames(1)
        pixels = scene.mode.target_pixels()
    if pixels is None:
        raise RuntimeError(f"the target readback did not complete ({scene.mode.state().get('last_reason')})")
    out = {}
    for p in pixels:
        array = stc._array(p)["array"]
        cw, ch = p["content"]
        out[p["name"]] = array[array.shape[0] - ch:, :cw].copy()
    return out


def _streamed(core, engine, host, name, passes, targets, settings, entries, record, *, buffers=(), streams=(),
              unread=()):
    """A streamed scene (compute_pass_check's host) with raw ABI 42 entries; ``unread``: record fields its program reads
    nowhere (a control's program without the "when" that reads them)."""
    import compute_pass_check as cpc
    import compute_passes as cp
    import mesh_buffers
    from rendering.native import mode as face

    schema = mesh_buffers.schema(name, entries, code=CODES[name])
    spec = cp.SceneSpec(name, tuple(passes), tuple(targets), tuple(streams), settings, schema, record,
                        buffers=tuple(buffers))
    if not unread:
        return cpc.Scene(core, engine, host, spec)
    real = face.NativeMode.program

    def program(self, passes, settings=None, **kw):
        kw.setdefault("unread", tuple(unread))
        return real(self, passes, settings, **kw)

    face.NativeMode.program = program          # compute_pass_check's scene sends its program through the face
    try:
        return cpc.Scene(core, engine, host, spec)
    finally:
        face.NativeMode.program = real


def _close(scene, host, app) -> None:
    import mesh_buffer_check as mbc

    mbc._close(scene, host, app)


def _still(core, engine, host, card, packs, passes, targets, settings):
    import scene_target_check as stc

    return stc.Scene(core, engine, host, card, 1.0, packs, passes=passes, targets=targets, settings=settings)


def _host(core, card):
    import mesh_buffer_check as mbc

    return core.hidden_host(card[0] + 2 * mbc.MARGIN, card[1] + 2 * mbc.MARGIN)


# --------------------------------------------------------------------------------------------------- limits

def round_limits(core, engine, app, api: str, packs: dict) -> dict:
    import numpy as np
    from rendering.native.mode import MAX_PASSES, MAX_TARGETS, ModePass, ModeTarget, TargetAttachment

    checks, facts = {}, {}

    def program(passes_n: int, targets_n: int, *, surface: bool = False, fmt: str = "rgba8"):
        size = None if surface else (16, 16)
        targets = [ModeTarget("scene" if t == 0 else f"t{t}", (TargetAttachment("colour", fmt),),
                              size=size if (surface or t == 0) else (8, 8)) for t in range(targets_n)]
        passes = [ModePass(f"p{i}", packs["fill.frag"], "replace",
                           target=targets[(i % (targets_n - 1)) + 1 if i < passes_n - 1 and targets_n > 1 else 0].name)
                  for i in range(passes_n)]
        return passes, targets

    host = _host(core, CARD)
    try:
        passes, targets = program(MAX_PASSES, MAX_TARGETS)
        facts["admitted"] = {"passes": len(passes), "targets": len(targets)}
        scene = _still(core, engine, host, CARD, packs, passes, targets, {"u_fill": FILL})
        try:
            got = _targets(scene)
            state = scene.mode.state()
            want = np.array(FILL) * 255.0
            pixel = got.get("scene.colour")
            facts["scene_pixel"] = pixel[0, 0].tolist() if pixel is not None else None
            facts["last_reason"] = state.get("last_reason")
            checks["the_limit_program_is_admitted_and_draws"] = bool(
                pixel is not None and (np.abs(pixel.astype(np.float64) - want) <= 1.0).all()
                and not state.get("content_failing"))
            facts["scene_targets"] = len((state.get("scene_targets") or {}).get("targets", ()))
            checks["every_target_made"] = facts["scene_targets"] == MAX_TARGETS
            records = state.get("records")
            before = _live(core)
            host.frames(8)
            after_state, after = scene.mode.state(), _live(core)
            checks["nothing_recorded_at_rest"] = after_state.get("records") == records
            checks["nothing_made_at_rest"] = after.get("mode_resources") == before.get("mode_resources")
            # One past each limit, refused with its reason; the drawn program kept.
            p49, t6 = program(MAX_PASSES + 1, MAX_TARGETS)
            facts["one_pass_past"] = _refusal(lambda: scene.mode.program(p49, {"u_fill": FILL}, targets=t6))
            p48, t7 = program(MAX_PASSES, MAX_TARGETS + 1)
            facts["one_target_past"] = _refusal(lambda: scene.mode.program(p48, {"u_fill": FILL}, targets=t7))
            checks["one_pass_past_refused_with_its_reason"] = f"1 to {MAX_PASSES} passes" in facts["one_pass_past"]
            checks["one_target_past_refused_with_its_reason"] = (
                f"at most {MAX_TARGETS} targets" in facts["one_target_past"])
            host.frames(2)
            checks["the_drawn_program_kept"] = not scene.mode.state().get("content_failing")
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    # Six surface-sized RGBA16F targets at 3840x2160 (D14's buckets): their bytes as SceneTargetCounts holds them.
    big = (3840, 2160)
    host = _host(core, big)
    try:
        passes, targets = program(MAX_TARGETS, MAX_TARGETS, surface=True, fmt="rgba16f")
        before = _live(core)
        scene = _still(core, engine, host, big, packs, passes, targets, {"u_fill": FILL})
        try:
            scene.mode.update()
            host.frames(3)
            live = _live(core)
            facts["bytes_at_4k"] = {"scene_target_bytes": _delta(live, before, "scene_target_bytes"),
                                    "scene_target_textures": _delta(live, before, "scene_target_textures"),
                                    "state": scene.mode.state().get("scene_targets")}
            floor = MAX_TARGETS * big[0] * big[1] * 8
            checks["six_4k_targets_made"] = (not scene.mode.state().get("content_failing")
                                             and facts["bytes_at_4k"]["scene_target_bytes"] >= floor)
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# ----------------------------------------------------------------------------------------- compute bindings

def compute_binding_shaders() -> dict[str, str]:
    from rendering.native.mode import MAX_COMPUTE_BINDINGS
    from rendering.quick.visualizer.implementations.extruded_bubble_drift_solver import PROGRAMS

    shaders = {f"{name}.comp": source for name, source in PROGRAMS}
    for count in (MAX_COMPUTE_BINDINGS, MAX_COMPUTE_BINDINGS + 1):
        blocks = [f"layout(std430, binding = {i}) buffer Row{i} {{ uint row{i}[]; }};" for i in range(count)]
        stores = [f"row{i}[0] += 1u;" for i in range(count)]
        shaders[f"bindings_{count}.comp"] = "\n".join(
            ["#version 440", "layout(local_size_x = 1) in;", *blocks, "void main() {", *stores, "}"])
    return shaders


def drift_compute_program(packs: dict):
    """The three drift families bind the product's own packs, including each previous geometry key."""
    from compute_passes import pair_check_record
    from rendering.native.mode import ComputeBinding, ComputePass, ModeStream, StorageBuffer

    passes = []
    buffers = []
    for family_id, family in enumerate(("chains", "snow", "specks")):
        geometry, state, aux = (f"{family}_{role}" for role in ("geometry", "state", "aux"))
        buffers.extend((Raw({"name": geometry, "geometry": {"family": family_id, "key": f"{family}_key"}}),
                        StorageBuffer(state, f"{family}_state_bytes"), StorageBuffer(aux, f"{family}_aux_bytes")))
        block_names = ("Knots", "Paths") if family == "chains" else ("Motes", "Bases")
        bindings = (
            ComputeBinding("DriftSteps", "drift_steps", "stream"),
            ComputeBinding("Geometry", geometry),
            ComputeBinding("OldGeometry", f"{geometry}@previous"),
            ComputeBinding(block_names[0], state, access="read_write"),
            ComputeBinding(block_names[1], aux, access="read_write"),
            ComputeBinding("Out", "drift_out", access="write"),
        )
        shader = "drift_chains.comp" if family == "chains" else "drift_clouds.comp"
        passes.append(ComputePass(f"drift_{family}", packs[shader], groups=(f"{family}_groups", 1, 1),
                                  bindings=bindings))
    case_bytes = len(pair_check_record()["case_rows"])
    buffers.extend((StorageBuffer("drift_out", "drift_out_bytes"), StorageBuffer("check_cases", case_bytes),
                    StorageBuffer("check_results", case_bytes // 2)))
    check = ComputePass("drift_pair_check", packs["drift_pair_check.comp"], groups=(1, 1, 1),
                        bindings=(ComputeBinding("CheckCases", "check_cases"),
                                  ComputeBinding("CheckResults", "check_results", access="write")))
    passes.append(_with(check, trigger="once", readback="check_results"))
    return passes, buffers, (ModeStream("drift_steps", "drift_step_words", used="drift_word_count"),)


def binding_limit_pass(packs: dict, count: int):
    from rendering.native.mode import ComputeBinding, ComputePass, MAX_COMPUTE_BINDINGS

    bindings = tuple(ComputeBinding(f"Row{i}", f"row_{i}", access="read_write") for i in range(count))
    pack = packs[f"bindings_{count}.comp"]
    entry = ComputePass("binding_limit", pack, groups=(1, 1, 1), bindings=bindings[:MAX_COMPUTE_BINDINGS],
                        trigger="draw")
    # Use the raw form for the ninth binding so the test reaches native admission.
    if count > MAX_COMPUTE_BINDINGS:
        return Raw(dict(entry.declaration(), bindings=[binding.declaration() for binding in bindings]), pack)
    return entry


def round_compute_bindings(core, engine, app, api: str, packs: dict) -> dict:
    from rendering.native.mode import MAX_COMPUTE_BINDINGS, MAX_STORAGE_BUFFERS, ModePass, StorageBuffer, program_json

    checks, facts = {}, {}
    passes, resources, streams = drift_compute_program(packs)
    declared, shaders = program_json(passes, streams=streams, buffers=resources)
    drift = json.loads(core.module.mode_program_layout(declared, shaders))
    facts["drift_buffers"] = [b["name"] for b in drift["buffers"]]
    facts["drift_bindings"] = {p["name"]: len(p["compute"]["bindings"]) for p in drift["passes"]}
    checks["the_product_drift_graph_is_admitted"] = (
        len(facts["drift_buffers"]) == 12 and list(facts["drift_bindings"].values()) == [6, 6, 6, 2])

    host = _host(core, CARD)
    fill = ModePass("fill", packs["fill.frag"], "replace")
    settings = {"u_fill": FILL, "row_bytes": 16}
    counters = ("compute_clears", "compute_copies", "compute_dispatches", "compute_objects_created")
    buffers = tuple(StorageBuffer(f"row_{i}", "row_bytes") for i in range(MAX_STORAGE_BUFFERS))
    try:
        scene = _still(core, engine, host, CARD, packs, (fill,), (), {"u_fill": FILL})
        try:
            passes = (binding_limit_pass(packs, MAX_COMPUTE_BINDINGS), fill)
            before = _live(core)
            scene.mode.program(passes, settings, buffers=buffers)
            scene.mode.update()
            host.frames(3)
            host_check.settle_build(app, host, scene.mode.composite)    # ABI 59: the build's units are primed first
            after = _live(core)
            facts["cold"] = {k: _delta(after, before, k) for k in (*counters, "compute_buffers")}
            checks["the_boundary_program_allocates_all_buffers_and_dispatches"] = (
                facts["cold"]["compute_buffers"] == facts["cold"]["compute_clears"] == MAX_STORAGE_BUFFERS
                and facts["cold"]["compute_dispatches"] == 1)

            scene.mode.settings(dict(settings, row_bytes=32))
            host.frames(3)
            resized = _live(core)
            facts["resize"] = {k: _delta(resized, after, k) for k in counters}
            checks["the_resize_records_every_clear_and_copy"] = (
                facts["resize"]["compute_clears"] == facts["resize"]["compute_copies"] == MAX_STORAGE_BUFFERS)
            records = scene.mode.state().get("records")
            host.frames(8)
            rest = _live(core)
            facts["rest"] = {k: _delta(rest, resized, k) for k in counters}
            checks["nothing_records_or_allocates_at_rest"] = (
                bool(records) and scene.mode.state().get("records") == records
                and all(v == 0 for v in facts["rest"].values()))

            nine = binding_limit_pass(packs, MAX_COMPUTE_BINDINGS + 1)
            facts["one_binding_past"] = _refusal(
                lambda: scene.mode.program((nine, fill), buffers=buffers))
            facts["one_buffer_past"] = _refusal(lambda: scene.mode.program(
                passes, buffers=(*buffers, StorageBuffer("overflow", 16))))
            checks["one_binding_past_refused_with_its_reason"] = (
                f"compute entry 'binding_limit': at most {MAX_COMPUTE_BINDINGS} storage bindings per entry "
                f"(got {MAX_COMPUTE_BINDINGS + 1})" in facts["one_binding_past"])
            checks["one_buffer_past_refused_with_its_reason"] = (
                f"at most {MAX_STORAGE_BUFFERS} storage buffers" in facts["one_buffer_past"])
            state = scene.mode.state()
            checks["the_drawn_program_is_kept"] = (
                len(state["program"]["buffers"]) == MAX_STORAGE_BUFFERS and not state.get("content_failing"))
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    checks["the_boundary_buffers_are_released"] = _live(core).get("compute_buffers") == before.get("compute_buffers")
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# --------------------------------------------------------------------------------------------------- skip

def round_skip(core, engine, app, api: str, packs: dict) -> dict:
    import numpy as np
    from rendering.native.mode import ModePass, ModeTarget, TargetAttachment

    checks, facts = {}, {}
    target = ModeTarget("scene", (TargetAttachment("colour", "rgba8"),), size=(16, 16))
    base = ModePass("base", packs["fill.frag"], "replace", target="scene")
    extra = ModePass("extra", packs["extra.frag"], "additive", target="scene")
    settings = {"u_fill": FILL, "u_extra": EXTRA}
    entries = (("w", "u32", 1),)
    to8 = lambda v: np.round(np.clip(np.array(v), 0, 1) * 255).astype(np.uint8)  # noqa: E731
    both = to8(np.array(FILL) + np.array(EXTRA))
    alone = to8(FILL)
    host = _host(core, CARD)
    try:
        scene = _streamed(core, engine, host, "skip", (base, _with(extra, when="w")), (target,), settings,
                                  entries, {"w": 1})
        try:
            on = _targets(scene, publish={"w": 1})["scene.colour"]
            before = _live(core)
            off = _targets(scene, publish={"w": 0})["scene.colour"]
            for _ in range(9):
                scene.draw(1, w=0)
            after = _live(core)
            again = _targets(scene, publish={"w": 1})["scene.colour"]
            facts["skipped"] = _delta(after, before, "mode_entries_skipped")
            facts["pixels"] = {"on": on[0, 0].tolist(), "off": off[0, 0].tolist(), "again": again[0, 0].tolist(),
                               "want_both": both.tolist(), "want_alone": alone.tolist()}
            near = lambda a, b: bool((np.abs(a.astype(np.int16) - b.astype(np.int16)) <= 1).all())  # noqa: E731
            checks["drawn_at_1"] = near(on, both) and near(again, both)
            checks["skipped_at_0"] = near(off, alone)
            checks["each_record_at_0_counted"] = facts["skipped"] >= 10
            checks["no_failure"] = not scene.mode.state().get("content_failing")
        finally:
            _close(scene, host, app)
        # Control: the program-only form (no "when") still draws at 0.
        scene = _streamed(core, engine, host, "skip_plain", (base, extra), (target,), settings, entries, {"w": 1},
                          unread=("w",))
        try:
            plain = _targets(scene, publish={"w": 0})["scene.colour"]
            checks["control_program_only_form_still_draws_at_0"] = near(plain, both)
        finally:
            _close(scene, host, app)
        facts["defocus"] = _defocus_skip(core, engine, app, host, packs, checks)
    finally:
        host.close()
        host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_persistent(core, engine, app, api: str, packs: dict) -> dict:
    import numpy as np
    from rendering.native.mode import ModePass, ModeTarget, TargetAttachment

    checks, facts = {}, {}
    colour = (TargetAttachment("colour", "rgba8"),)
    base = ModePass("base", packs["fill.frag"], "replace", target="cache")
    extra = ModePass("extra", packs["extra.frag"], "additive", target="cache")
    other = [0.5, 0.0, 0.25, 1.0]
    settings = {"u_fill": FILL, "u_extra": EXTRA}
    entries = (("k", "u32", 1),)
    to8 = lambda v: np.round(np.clip(np.array(v), 0, 1) * 255).astype(np.uint8)  # noqa: E731
    first = to8(np.array(FILL) + np.array(EXTRA))
    second = to8(np.array(other) + np.array(EXTRA))
    near = lambda a, b: bool((np.abs(a.astype(np.int16) - b.astype(np.int16)) <= 1).all())  # noqa: E731
    host = _host(core, CARD)
    try:
        scene = _streamed(core, engine, host, "persistent", (base, extra),
                          (ModeTarget("cache", colour, size=(16, 16), persistent="k"),), settings, entries, {"k": 1})
        try:
            drawn = _targets(scene, publish={"k": 1})["cache.colour"]
            before = _live(core)
            for _ in range(9):
                scene.draw(1, k=1)
            held = _targets(scene, publish={"k": 1})["cache.colour"]
            after = _live(core)
            facts["kept"] = _delta(after, before, "mode_persistent_runs_kept")
            facts["redrawn_while_held"] = _delta(after, before, "mode_persistent_runs_redrawn")
            # What its passes read changes at one key: kept (the program owns the key); at a new key: drawn whole.
            scene.mode.settings(dict(settings, u_fill=other))
            one_key = _targets(scene, publish={"k": 1})["cache.colour"]
            new_key = _targets(scene, publish={"k": 2})["cache.colour"]
            resized = {}
            for label, size in (("within_bucket", (24, 24)), ("new_allocation", (100, 100))):
                scene.mode.target_size("cache", size)
                before = _live(core)
                pixels = _targets(scene, publish={"k": 2})["cache.colour"]
                after = _live(core)
                resized[label] = {"shape": list(pixels.shape[:2]), "want": [size[1], size[0]],
                                  "redrawn": _delta(after, before, "mode_persistent_runs_redrawn"),
                                  "pixel": pixels[0, 0].tolist(), "whole": near(pixels, second)}
            facts["resized"] = resized
            facts["pixels"] = {"drawn": drawn[0, 0].tolist(), "held": held[0, 0].tolist(),
                               "one_key": one_key[0, 0].tolist(), "new_key": new_key[0, 0].tolist(),
                               "first": first.tolist(), "second": second.tolist()}
            checks["drawn_at_its_first_key"] = near(drawn, first)
            checks["kept_whole_over_records_at_one_key"] = (near(held, first) and facts["kept"] >= 10
                                                            and facts["redrawn_while_held"] == 0)
            checks["kept_across_a_settings_change_at_one_key"] = near(one_key, first)
            checks["drawn_whole_at_a_new_key"] = near(new_key, second)
            checks["redrawn_whole_at_a_resize"] = all(
                r["shape"] == r["want"] and r["whole"] and r["redrawn"] >= 1 for r in resized.values())
            checks["no_failure"] = not scene.mode.state().get("content_failing")
        finally:
            _close(scene, host, app)
        # Control: the same program undeclared draws every record (a settings change shows at once, none kept).
        scene = _streamed(core, engine, host, "persistent_plain", (base, extra),
                          (ModeTarget("cache", colour, size=(16, 16)),), settings, entries, {"k": 1},
                          unread=("k",))
        try:
            _targets(scene, publish={"k": 1})
            before = _live(core)
            scene.mode.settings(dict(settings, u_fill=other))
            plain = _targets(scene, publish={"k": 1})["cache.colour"]
            after = _live(core)
            facts["control_pixel"] = plain[0, 0].tolist()
            checks["control_undeclared_draws_every_record"] = (near(plain, second)
                                                               and _delta(after, before, "mode_persistent_runs_kept") == 0)
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def _defocus_skip(core, engine, app, host, packs, checks) -> dict:
    """The near layer and its defocus step under "when": at 0 the frame equals the program without them, and no
    defocus record is made; at 1 the layer shows."""
    import numpy as np
    import post_stages as ps
    from rendering.native.mode import DefocusStep, ModePass

    stage_packs = {k[len("post_"):]: v for k, v in packs.items() if k.startswith("post_")}
    passes, targets = ps.eb_program(stage_packs, variant="no_transparency", capture=False)
    settings = ps.values_for(passes)
    gated = tuple(_with(p, when="w") if (isinstance(p, ModePass) and p.name == "near") or isinstance(p, DefocusStep)
                  else p for p in passes)
    # The reference: the same program without the near layer, its target and its defocus step.
    plain_passes = tuple(p for p in passes
                         if not ((isinstance(p, ModePass) and p.name == "near") or isinstance(p, DefocusStep)))
    plain_targets = tuple(t for t in targets if t.name != "near")
    plain_settings = ps.values_for(plain_passes)
    entries = (("w", "u32", 1),)
    facts = {}
    card = (128, 96)
    small = _host(core, card)
    try:
        import compute_passes as cp
        cp_card = cp.CARD
        cp.CARD = card                       # the streamed host's card (compute_pass_check reads it at the scene)
        try:
            scene = _streamed(core, engine, small, "defocus", gated, targets, settings, entries, {"w": 1})
        finally:
            cp.CARD = cp_card
        try:
            shown = _targets(scene, publish={"w": 1})["scene.colour"]
            before = _live(core)
            hidden = _targets(scene, publish={"w": 0})["scene.colour"]
            for _ in range(4):
                scene.draw(1, w=0)
            after = _live(core)
            facts["defocus_records_at_0"] = _delta(after, before, "stage_defocus_records")
            facts["skipped_at_0"] = _delta(after, before, "mode_entries_skipped")
            after_on = _live(core)
            _targets(scene, publish={"w": 1})
            facts["defocus_records_at_1"] = _delta(_live(core), after_on, "stage_defocus_records")
        finally:
            _close(scene, small, app)
        cp.CARD = card
        try:
            scene = _streamed(core, engine, small, "defocus_plain", plain_passes, plain_targets, plain_settings,
                          entries, {"w": 0}, unread=("w",))
        finally:
            cp.CARD = cp_card
        try:
            reference = _targets(scene, publish={"w": 0})["scene.colour"]
        finally:
            _close(scene, small, app)
    finally:
        small.close()
        host_check._flush_deletes(app)
    facts["max_difference_skipped_vs_no_layer"] = float(np.abs(hidden.astype(np.float32)
                                                               - reference.astype(np.float32)).max())
    facts["max_difference_shown_vs_no_layer"] = float(np.abs(shown.astype(np.float32)
                                                             - reference.astype(np.float32)).max())
    if OUT is not None:
        np.savez_compressed(OUT / f"defocus_skip_{API[0]}.npz", shown=shown, hidden=hidden, reference=reference)
    diff = np.abs(hidden.astype(np.float32) - reference.astype(np.float32))
    facts["skipped_vs_no_layer_at"] = [int(v) for v in np.unravel_index(int(diff.argmax()), diff.shape)]
    facts["pixels_differing_skipped_vs_no_layer"] = int((diff.max(axis=-1) > 0).sum())
    facts["max_difference_skipped_vs_shown"] = float(np.abs(hidden.astype(np.float32) - shown.astype(np.float32)).max())
    facts["shape"] = list(hidden.shape)
    checks["defocus_skipped_frame_equals_the_program_without_the_layer"] = (
        facts["max_difference_skipped_vs_no_layer"] == 0.0)
    checks["defocus_shown_at_1_differs"] = facts["max_difference_shown_vs_no_layer"] > 0.0
    checks["no_defocus_record_at_0"] = facts["defocus_records_at_0"] == 0
    checks["a_defocus_record_at_1"] = facts["defocus_records_at_1"] >= 1
    return facts


# --------------------------------------------------------------------------------------------------- readback

def round_readback(core, engine, app, api: str, packs: dict) -> dict:
    import compute_passes as cp

    checks, facts = {}, {}
    host = _host(core, CARD)
    try:
        for name in ("pair_check", "pair_check_broken"):
            spec = cp.scene("pair_check", {"pair_check.comp": packs[f"{name}.comp"]})
            spec.passes = tuple(_with(p, trigger="once", readback="results") for p in spec.passes)
            import compute_pass_check as cpc

            before = _live(core)
            scene = cpc.Scene(core, engine, host, spec)
            try:
                report, records, waited = None, 0, 0
                for i in range(60):
                    scene.draw(1)
                    records += 1
                    report = scene.mode.state().get("check")
                    if report:
                        waited = i + 1
                        break
                mid = _live(core)
                for _ in range(300):        # a steady run: no second readback, no report again
                    scene.draw(1)
                state = scene.mode.state()
                after = _live(core)
            finally:
                _close(scene, host, app)
            judged = cp.pair_check_report(bytes.fromhex(report["hex"])) if report else {"exact": None}
            facts[name] = {"report_entry": report and report.get("entry"), "bytes": report and report.get("bytes"),
                           "records_until_report": waited, "judged": judged,
                           "check_readbacks": _delta(after, before, "check_readbacks"),
                           "check_readback_bytes": _delta(after, before, "check_readback_bytes"),
                           "check_reports": _delta(after, before, "check_reports"),
                           "readbacks_in_steady_run": _delta(after, mid, "check_readbacks"),
                           "harness_readbacks": after.get("compute_readbacks"),
                           "records": state.get("records"), "last_reason": state.get("last_reason")}
        good, broken = facts["pair_check"], facts["pair_check_broken"]
        checks["the_check_is_read_once"] = good["check_readbacks"] == 1 and good["check_reports"] == 1
        checks["about_2kb_read"] = 0 < good["check_readback_bytes"] <= 4096
        checks["the_report_is_exact"] = bool(good["judged"].get("exact"))
        checks["taken_at_a_later_record"] = good["records_until_report"] >= 2
        checks["flat_over_the_steady_run"] = good["readbacks_in_steady_run"] == 0
        checks["records_go_on"] = (good["records"] or 0) >= good["records_until_report"] + 300
        checks["the_harness_readback_unused"] = not good["harness_readbacks"]
        checks["control_the_broken_kernel_is_reported_inexact"] = (broken["judged"].get("exact") is False
                                                                  and broken["check_reports"] == 1)
    finally:
        host.close()
        host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# --------------------------------------------------------------------------------------------------- geometry

GEO_ROWS = 64                     # the vec4 rows the copy entry reads of each key


class Arena:
    """The main process's geometry arena (geometry_arena.h's layout; this harness is its writer): two banks a family,
    each written whole under its sequence (odd while written) before a record names its key."""

    HEADER = 64
    BANK_HEADER = 64

    def __init__(self, families: int = 1, bank_bytes: int = 4096) -> None:
        import struct
        from multiprocessing import shared_memory

        self.families, self.bank_bytes = families, bank_bytes
        self.memory = shared_memory.SharedMemory(create=True, size=self._offset(families, 0))
        self.buf = self.memory.buf
        struct.pack_into("<IIIIQII", self.buf, 0, 0x41475253, 1, families, 2, bank_bytes, self.HEADER,
                         self.BANK_HEADER)

    def _offset(self, family: int, bank: int) -> int:
        return self.HEADER + (family * 2 + bank) * (self.BANK_HEADER + self.bank_bytes)

    @property
    def name(self) -> str:
        return self.memory.name

    def write(self, bank: int, key: tuple, payload: bytes, *, declared_bytes: int | None = None) -> None:
        import struct

        ns, engine, activation, family, capacity, revision = key
        at = self._offset(family, bank)
        sequence = struct.unpack_from("<I", self.buf, at)[0]
        struct.pack_into("<I", self.buf, at, sequence + 1)          # odd: being written
        self.buf[at + self.BANK_HEADER:at + self.BANK_HEADER + len(payload)] = payload
        struct.pack_into("<IQIIIIQ", self.buf, at + 4, len(payload) if declared_bytes is None else declared_bytes,
                         ns, engine, activation, family, capacity, revision)
        struct.pack_into("<I", self.buf, at, sequence + 2)          # even and advanced: whole

    def write_words(self, bank: int, key_words: tuple[int, ...], payload: bytes) -> None:
        import struct

        ns, engine, activation, family, revision, capacity = struct.unpack("<QIIIQI", struct.pack("<8I", *key_words))
        self.write(bank, (ns, engine, activation, family, capacity, revision), payload)

    def close(self) -> None:
        self.buf = None
        self.memory.close()
        self.memory.unlink()


def _key_words(key: tuple) -> tuple:
    ns, engine, activation, family, capacity, revision = key
    return (ns & 0xFFFFFFFF, ns >> 32, engine, activation, family, revision & 0xFFFFFFFF, revision >> 32, capacity)


def _rows(tag: float, rows: int) -> bytes:
    import numpy as np

    data = np.zeros((rows, 4), np.float32)
    data[:, 0] = tag
    data[:, 1] = np.arange(rows)
    return data.tobytes()


def round_geometry(core, engine, app, api: str, packs: dict) -> dict:
    """D3's tests on the built module: one revision under two namespaces draws each its own geometry; one upload a key
    (the record carries 8 words whatever the capacity); the old key bound as "@previous" at the swap's record and
    retired after it; a capacity growth as a new key; a key whose bank is invalid failed once, logged, the old drawn;
    zero residencies after a mode switch and after teardown (the item destroyed, the host closed)."""
    import numpy as np
    from rendering.native.mode import ComputeBinding, ComputePass, StorageBuffer

    checks, facts = {}, {}
    copy = ComputePass("copy", packs["geometry.comp"], groups=(1, 1, 1),
                       bindings=(ComputeBinding("Current", "geo", "buffer", "read"),
                                 ComputeBinding("Previous", "geo@previous", "buffer", "read"),
                                 ComputeBinding("Result", "result", "buffer", "write")))
    geo = Raw({"name": "geo", "geometry": {"family": 0, "key": "geo_key"}})
    result = StorageBuffer("result", 2 * GEO_ROWS * 16)
    entries = (("geo_key", "u32", 8),)
    ns_a, ns_b = (7 << 32) | 1, (8 << 32) | 1
    key_a = (ns_a, 2, 9, 0, 64, 5)
    key_b = (ns_b, 2, 9, 0, 64, 5)          # the same revision under another worker's namespace
    key_c = (ns_b, 2, 9, 0, 128, 6)         # a capacity growth: a new key
    key_d = (ns_b, 2, 9, 0, 128, 7)         # its bank invalid (a size past the bank): failed
    arena = Arena(bank_bytes=4096)
    host = _host(core, CARD)

    def result_rows(scene):
        got = scene.storage(app)["result"][3]
        rows = np.frombuffer(got, np.float32).reshape(-1, 4)
        return rows[:GEO_ROWS], rows[GEO_ROWS:2 * GEO_ROWS]

    def tag(rows) -> float:
        values = set(rows[:, 0].tolist())
        return values.pop() if len(values) == 1 else float("nan")

    try:
        arena.write(0, key_a, _rows(1.0, 64))
        arena.write(1, key_b, _rows(2.0, 64))
        base = _live(core)
        scene = _streamed(core, engine, host, "geometry", (copy,), (), {}, entries,
                                  {"geo_key": _key_words(key_a)}, buffers=(geo, result))
        try:
            scene.mode._module.composite_mode_geometry_arena(scene.mode._handle(), arena.name)
            for _ in range(50):
                scene.draw(1, geo_key=_key_words(key_a))
            cur, prev = result_rows(scene)
            live = _live(core)
            facts["a"] = {"tag": tag(cur), "previous_tag": tag(prev), "uploads": _delta(live, base, "geometry_uploads"),
                          "resident": live.get("geometry_resident"), "arenas": live.get("geometry_arenas"),
                          "state": scene.mode.state().get("last_reason")}
            checks["key_a_drawn"] = facts["a"]["tag"] == 1.0
            checks["one_upload_for_fifty_records"] = facts["a"]["uploads"] == 1
            checks["one_residency_at_rest"] = facts["a"]["resident"] == 1
            # Key B: the same revision, another namespace (D3 test 1): its own bytes, the old bound as previous at the
            # swap's record, retired after it.
            scene.draw(1, geo_key=_key_words(key_b))
            cur, prev = result_rows(scene)
            facts["b_swap"] = {"tag": tag(cur), "previous_tag": tag(prev)}
            scene.draw(1, geo_key=_key_words(key_b))
            scene.draw(1, geo_key=_key_words(key_b))
            cur, prev = result_rows(scene)
            live = _live(core)
            facts["b_after"] = {"tag": tag(cur), "previous_tag": tag(prev), "resident": live.get("geometry_resident"),
                                "uploads": _delta(live, base, "geometry_uploads"),
                                "released": _delta(live, base, "geometry_released")}
            checks["same_revision_other_namespace_draws_its_own_geometry"] = facts["b_swap"]["tag"] == 2.0
            checks["old_key_bound_as_previous_at_the_swap"] = facts["b_swap"]["previous_tag"] == 1.0
            checks["old_key_retired_after_a_drawn_record"] = (facts["b_after"]["previous_tag"] == 2.0
                                                              and facts["b_after"]["resident"] == 1
                                                              and facts["b_after"]["released"] >= 1)
            # Key C: a capacity growth (a bank of 128 rows), a new key; the record is the same 8 words.
            arena.write(0, key_c, _rows(3.0, 128))
            for _ in range(3):
                scene.draw(1, geo_key=_key_words(key_c))
            cur, _prev = result_rows(scene)
            live = _live(core)
            facts["c"] = {"tag": tag(cur), "uploads": _delta(live, base, "geometry_uploads"),
                          "resident": live.get("geometry_resident")}
            checks["capacity_growth_is_a_new_key"] = facts["c"]["tag"] == 3.0 and facts["c"]["uploads"] == 3
            # Key D: its bank's size past the bank (invalid): failed once, logged, never retried; C still drawn.
            arena.write(1, key_d, _rows(4.0, 16), declared_bytes=8192)
            failed_before = _live(core).get("geometry_failed") or 0
            for _ in range(20):
                scene.draw(1, geo_key=_key_words(key_d))
            cur, _prev = result_rows(scene)
            live = _live(core)
            facts["d"] = {"tag": tag(cur), "failed": (live.get("geometry_failed") or 0) - failed_before,
                          "resident": live.get("geometry_resident"), "content_failing":
                          scene.mode.state().get("content_failing")}
            checks["failed_key_once_old_drawn"] = (facts["d"]["failed"] == 1 and facts["d"]["tag"] == 3.0
                                                   and not facts["d"]["content_failing"])
            # A mode switch: a program without geometry; every residency goes.
            plain = ComputePass("plain", packs["geometry.comp"], groups=(1, 1, 1),
                                bindings=(ComputeBinding("Current", "result", "buffer", "read"),
                                          ComputeBinding("Previous", "result", "buffer", "read"),
                                          ComputeBinding("Result", "other", "buffer", "write")))
            facts["switch_refusal"] = _refusal(lambda: scene.mode.program(
                (plain,), {}, buffers=(result, StorageBuffer("other", 2 * GEO_ROWS * 16)),
                unread=("geo_key",)))
            for _ in range(3):
                scene.draw(1, geo_key=_key_words(key_c))
            facts["after_switch"] = {"resident": _live(core).get("geometry_resident")}
            checks["zero_residencies_after_a_mode_switch"] = facts["after_switch"]["resident"] == 0
        finally:
            _close(scene, host, app)
        # A second item: resident again, then torn down with its host (window destruction).
        scene = _streamed(core, engine, host, "geometry", (copy,), (), {}, entries,
                              {"geo_key": _key_words(key_c)}, buffers=(geo, result))
        try:
            scene.mode._module.composite_mode_geometry_arena(scene.mode._handle(), arena.name)
            for _ in range(5):
                scene.draw(1, geo_key=_key_words(key_c))
            facts["second_item_resident"] = _live(core).get("geometry_resident")
        finally:
            _close(scene, host, app)
        if sys.platform == "linux":
            # An otherwise whole arena with an unaligned second bank must be refused before its atomic sequence
            # load. The ordinary arena above is the aligned positive control through this same native owner.
            malformed = Arena(bank_bytes=arena.bank_bytes + 1)
            try:
                malformed.write(1, key_c, _rows(4.0, 128))
                before = _live(core)
                scene = _streamed(core, engine, host, "geometry", (copy,), (), {}, entries,
                                  {"geo_key": _key_words(key_c)}, buffers=(geo, result))
                try:
                    scene.mode._module.composite_mode_geometry_arena(scene.mode._handle(), malformed.name)
                    for _ in range(5):
                        scene.draw(1, geo_key=_key_words(key_c))
                    live = _live(core)
                    facts["unaligned_bank_header"] = {
                        "arenas": live.get("geometry_arenas"), "resident": live.get("geometry_resident"),
                        "uploads": _delta(live, before, "geometry_uploads"),
                        "reads_found": _delta(live, before, "geometry_reads_found")}
                    checks["unaligned_bank_header_refused_before_read"] = (
                        facts["unaligned_bank_header"] == {"arenas": 0, "resident": 0, "uploads": 0, "reads_found": 0})
                finally:
                    _close(scene, host, app)
            finally:
                malformed.close()
    finally:
        host.close()
        host_check._flush_deletes(app)
        arena.close()
    live = _live(core)
    facts["after_teardown"] = {k: live.get(k) for k in ("geometry_resident", "geometry_arenas", "geometry_uploads",
                                                        "geometry_released", "geometry_failed", "geometry_waits",
                                                        "geometry_reads_found", "geometry_reads_torn")}
    checks["second_item_resident"] = facts["second_item_resident"] == 1
    checks["zero_residencies_and_arenas_after_teardown"] = (live.get("geometry_resident") == 0
                                                            and live.get("geometry_arenas") == 0)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# ------------------------------------------------------------------------------- projected D3 geometry publication

def round_geometry_projection(core, engine, app, api: str, packs: dict) -> dict:
    """Drive the existing D3 arena fixture with the projected keys and each family's production byte layout."""
    import hashlib
    import numpy as np
    from core.visualizer_engine.extruded_bubble_native_schema import DriftRecordProjector
    from rendering.native.mode import ComputeBinding, ComputePass, StorageBuffer
    from widgets.spotify_visualizer.extruded_bubble_drift_log import DriftFamily, FAMILIES, STEP_FLOATS, STEP_INDEX, pack_geometry
    from widgets.spotify_visualizer.extruded_bubble_material_paths import seeded_random
    from widgets.spotify_visualizer.render_state import ExtrudedBubbleFrame

    def frame(serial, revision, prev, born, capacity, tag):
        row = np.arange(capacity, dtype=np.float64)
        origin = np.stack((row, row * .125 + tag, row * .25), axis=1)
        span, phase = row * .0625 + 1., row * .015625
        ends = origin + np.array((0., 1., 0.))
        chains = (np.stack((origin, ends), axis=1), span, np.full_like(row, .5), phase)
        seeds = seeded_random(np.arange(capacity), 11)
        source = {"chains": chains, "snow": (origin, span, seeds, .5, phase),
                  "specks": (origin + 4., span, seeds, .5, phase)}
        families = tuple(DriftFamily(name, revision, prev, born, capacity, pack_geometry(name, source[name]))
                         for name in FAMILIES)
        steps = np.zeros((1, STEP_FLOATS), dtype="<f8")
        steps[0, STEP_INDEX["serial"]] = serial
        return ExtrudedBubbleFrame(drift_families=families, drift_steps=steps.tobytes())

    passes, buffers = [], []
    size = GEO_ROWS * 16
    for i, name in enumerate(FAMILIES):
        geometry, result = f"{name}_geometry", f"{name}_rows"
        buffers.extend((Raw({"name": geometry, "geometry": {"family": i, "key": f"{name}_geometry_key"}}),
                        StorageBuffer(result, 2 * size)))
        bindings = (ComputeBinding("Current", geometry),
                    ComputeBinding("Previous", f"{geometry}@previous"),
                    ComputeBinding("Result", result, access="write"))
        passes.append(ComputePass(name, packs["geometry.comp"], groups=(1, 1, 1), bindings=bindings))

    entries = tuple((f"{name}_geometry_key", "u32", 8) for name in FAMILIES)
    projector = DriftRecordProjector(0x12345678ABCDEF01, 4, 7)
    replacement = DriftRecordProjector(0x12345678ABCDEF01, 4, 8)
    rev = 0x1ABCDEF000000001
    initial = frame(1, rev, 0, 1, GEO_ROWS, .25)
    grown = frame(2, rev, 0, 1, 2 * GEO_ROWS, .25)
    edited = frame(3, rev + 1, rev, 3, 2 * GEO_ROWS, 8.)
    newer = frame(1, rev + 1, 0, 1, 2 * GEO_ROWS, 16.)
    bank_bytes = max(len(family.geometry) for family in grown.drift_families)
    arena, host = Arena(len(FAMILIES), bank_bytes), _host(core, CARD)
    checks, facts = {}, {}

    def publish(bank, logical, projection):
        fields, _ = projection.project(logical)
        keys = {name: fields[name] for name, _, _ in entries}
        for i, family in enumerate(logical.drift_families):
            arena.write_words(bank, keys[f"{family.family}_geometry_key"], family.geometry)
            payload_at = arena._offset(i, bank) + arena.BANK_HEADER
            assert bytes(arena.buf[payload_at:payload_at + len(family.geometry)]) == family.geometry
        return keys, fields

    def make_scene(keys):
        scene = _streamed(core, engine, host, "geometry", passes, (), {}, entries, keys, buffers=buffers)
        scene.mode._module.composite_mode_geometry_arena(scene.mode._handle(), arena.name)
        return scene

    def verify(scene, keys, current, previous):
        scene.draw(1, **keys)
        readback = scene.storage(app)
        expected = {f"{a.family}_rows": a.geometry[:size] + b.geometry[:size]
                    for a, b in zip(current.drift_families, previous.drift_families, strict=True)}
        return {name: hashlib.sha256(data).hexdigest() for name, data in expected.items()
                if readback[name][3] == data}

    try:
        start = _live(core)
        keys, original = publish(0, initial, projector)
        scene = make_scene(keys)
        try:
            facts["initial_sha256"] = verify(scene, keys, initial, initial)
            after_initial = _live(core)
            for _ in range(4):
                scene.draw(1, **keys)
            repeat = _live(core)
            observed = ("geometry_uploads", "geometry_reads_found")
            facts["initial"] = {name: _delta(after_initial, start, name) for name in observed}
            facts["repeat"] = {name: _delta(repeat, after_initial, name) for name in observed}
            checks["initial_keys_read_and_uploaded_once"] = (
                len(facts["initial_sha256"]) == len(FAMILIES) and all(v == len(FAMILIES) for v in facts["initial"].values()))
            checks["repeat_does_not_admit_again"] = all(v == 0 for v in facts["repeat"].values())

            keys, growth = publish(1, grown, projector)
            facts["growth_sha256"] = verify(scene, keys, grown, initial)
            checks["resize_keeps_epoch_and_changes_key"] = (
                len(facts["growth_sha256"]) == len(FAMILIES) and all(
                    growth[f"{family}_epoch"] == original[f"{family}_epoch"]
                    and growth[f"{family}_geometry_key"] != original[f"{family}_geometry_key"] for family in FAMILIES))
            for _ in range(3):
                scene.draw(1, **keys)  # all readers now reference bank 1; bank 0 can be reused in this fixture
            facts["growth_old_residencies_released"] = _delta(_live(core), repeat, "geometry_released")
            checks["growth_predecessor_releases_after_the_new_record"] = (
                facts["growth_old_residencies_released"] == len(FAMILIES))
            keys, rebase = publish(0, edited, projector)
            facts["rebase_sha256"] = verify(scene, keys, edited, grown)
            checks["rebase_uses_the_projected_predecessor"] = (
                len(facts["rebase_sha256"]) == len(FAMILIES) and all(
                    rebase[f"{family}_rebase_from_epoch"] == growth[f"{family}_epoch"] != rebase[f"{family}_epoch"]
                    for family in FAMILIES))
            facts["rebase_settled_sha256"] = verify(scene, keys, edited, edited)
            checks["previous_retires_after_the_swap"] = len(facts["rebase_settled_sha256"]) == len(FAMILIES)
            facts["uploads_through_rebase"] = _delta(_live(core), start, "geometry_uploads")
            checks["growth_and_rebase_each_upload_one_key_a_family"] = facts["uploads_through_rebase"] == 3 * len(FAMILIES)
        finally:
            _close(scene, host, app)

        fresh, _ = publish(0, newer, replacement)
        stale = make_scene(keys)  # retired activation's full keys; its bank now has the same revision in activation 8
        try:
            before = _live(core)
            for _ in range(3):
                stale.draw(1, **keys)
            facts["retired"] = {name: _delta(_live(core), before, name) for name in (
                "geometry_uploads", "geometry_reads_found", "geometry_waits")}
            checks["retired_keys_cannot_read_the_replacement_bank"] = (
                facts["retired"]["geometry_uploads"] == 0 and facts["retired"]["geometry_reads_found"] == 0
                and facts["retired"]["geometry_waits"] > 0)
        finally:
            _close(stale, host, app)
        current = make_scene(fresh)
        try:
            facts["replacement_sha256"] = verify(current, fresh, newer, newer)
            checks["replacement_activation_reads_its_own_payload"] = len(facts["replacement_sha256"]) == len(FAMILIES)
        finally:
            _close(current, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
        arena.close()
    checks["nothing_resident_after_teardown"] = (_live(core)["geometry_resident"] == start["geometry_resident"])
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# ------------------------------------------------------------------------------------- ABI 46: the geometry hold

def round_geometry_hold(core, engine, app, api: str, packs: dict) -> dict:
    """ABI 46 (N5.6 "Native record and route"): a compute entry binding a geometry buffer is held at a record whose key
    is not resident (its bank unwritten, then torn), its trigger kept: the record that finally holds the key dispatches
    it with the last trigger it dispatched at (the drift window's suffix from there), never the held records' work over
    the previous key's geometry. Control: an entry of the same trigger binding no geometry dispatches at every held
    record (its last trigger the record before), so the hold is the geometry entry's alone. At rest (a repeated record)
    nothing is held."""
    import struct

    import numpy as np
    from rendering.native.mode import ComputeBinding, ComputePass, StorageBuffer

    checks, facts = {}, {}
    held = ComputePass("held", packs["hold.comp"], groups=(1, 1, 1), trigger="trig",
                       bindings=(ComputeBinding("Current", "geo", "buffer", "read"),
                                 ComputeBinding("Result", "held_rows", "buffer", "write")))
    free = ComputePass("free", packs["hold_free.comp"], groups=(1, 1, 1), trigger="trig",
                       bindings=(ComputeBinding("FreeResult", "free_rows", "buffer", "write"),))
    geo = Raw({"name": "geo", "geometry": {"family": 0, "key": "geo_key"}})
    buffers = (geo, StorageBuffer("held_rows", (GEO_ROWS + 1) * 16), StorageBuffer("free_rows", 16))
    entries = (("geo_key", "u32", 8), ("trig", "u32", 1))
    ns = (9 << 32) | 1
    key_a, key_b, key_c = (ns, 2, 9, 0, 64, 5), (ns, 2, 9, 0, 64, 6), (ns, 2, 9, 0, 64, 7)
    arena = Arena(bank_bytes=4096)
    host = _host(core, CARD)

    def read(scene):
        got = scene.storage(app)
        rows = np.frombuffer(got["held_rows"][3], np.float32).reshape(-1, 4)
        tags = set(rows[:GEO_ROWS, 0].tolist())
        return {"tag": tags.pop() if len(tags) == 1 else float("nan"),
                "held_compute": [int(v) for v in rows[GEO_ROWS]],
                "free_compute": [int(v) for v in np.frombuffer(got["free_rows"][3], np.float32)[:4]]}

    def holds() -> float:
        return _live(core).get("compute_geometry_holds") or 0

    def bank_sequence(bank: int) -> int:
        return struct.unpack_from("<I", arena.buf, arena._offset(0, bank))[0]

    try:
        arena.write(0, key_a, _rows(1.0, 64))
        scene = _streamed(core, engine, host, "geometry_hold", (held, free), (), {}, entries,
                          {"geo_key": _key_words(key_a), "trig": 1}, buffers=buffers)
        try:
            scene.mode._module.composite_mode_geometry_arena(scene.mode._handle(), arena.name)
            for _ in range(3):
                scene.draw(1, geo_key=_key_words(key_a), trig=1)
            base = holds()
            facts["a"] = read(scene)
            for _ in range(5):
                scene.draw(1, geo_key=_key_words(key_a), trig=1)
            facts["at_rest_holds"] = holds() - base
            checks["key_a_dispatched_first"] = facts["a"]["tag"] == 1.0 and facts["a"]["held_compute"][:3] == [1, 0, 1]
            checks["nothing_held_at_rest"] = facts["at_rest_holds"] == 0
            # Key B named before its bank is written: three records held, the free entry dispatched at each.
            before = holds()
            for trig in (2, 3, 4):
                scene.draw(1, geo_key=_key_words(key_b), trig=trig)
            facts["b_unwritten"] = {"holds": holds() - before, **read(scene),
                                    "content_failing": scene.mode.state().get("content_failing")}
            checks["unwritten_key_held_each_record"] = facts["b_unwritten"]["holds"] == 3
            checks["held_entry_kept_its_geometry_and_trigger"] = (facts["b_unwritten"]["tag"] == 1.0
                                                                   and facts["b_unwritten"]["held_compute"][0] == 1)
            checks["control_free_entry_dispatched_through_the_hold"] = facts["b_unwritten"]["free_compute"][:2] == [4, 3]
            checks["a_hold_is_not_a_failure"] = not facts["b_unwritten"]["content_failing"]
            # The bank written: the next record dispatches over key B from the last dispatched trigger (1).
            arena.write(1, key_b, _rows(2.0, 64))
            before = holds()
            scene.draw(1, geo_key=_key_words(key_b), trig=5)
            facts["b_written"] = {"holds": holds() - before, **read(scene)}
            checks["written_key_dispatched_from_the_kept_trigger"] = (
                facts["b_written"]["holds"] == 0 and facts["b_written"]["tag"] == 2.0
                and facts["b_written"]["held_compute"][:3] == [5, 1, 0])
            # Key C's bank torn (its sequence odd, as while the worker writes it): held; mended: dispatched from 5.
            arena.write(0, key_c, _rows(3.0, 64))
            torn_at = arena._offset(0, 0)
            sequence = bank_sequence(0)
            struct.pack_into("<I", arena.buf, torn_at, sequence + 1)
            before = holds()
            for trig in (6, 7):
                scene.draw(1, geo_key=_key_words(key_c), trig=trig)
            facts["c_torn"] = {"holds": holds() - before, **read(scene),
                               "reads_torn": _live(core).get("geometry_reads_torn")}
            struct.pack_into("<I", arena.buf, torn_at, sequence + 2)
            before = holds()
            scene.draw(1, geo_key=_key_words(key_c), trig=8)
            facts["c_mended"] = {"holds": holds() - before, **read(scene)}
            checks["torn_bank_held"] = facts["c_torn"]["holds"] == 2 and facts["c_torn"]["tag"] == 2.0
            checks["mended_bank_dispatched_from_the_kept_trigger"] = (
                facts["c_mended"]["holds"] == 0 and facts["c_mended"]["tag"] == 3.0
                and facts["c_mended"]["held_compute"][:3] == [8, 5, 0])
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
        arena.close()
    facts["after_teardown"] = {k: _live(core).get(k) for k in ("geometry_resident", "geometry_arenas",
                                                                "compute_geometry_holds")}
    checks["zero_residencies_after_teardown"] = (facts["after_teardown"]["geometry_resident"] == 0
                                                 and facts["after_teardown"]["geometry_arenas"] == 0)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# --------------------------------------------------------------------------------------------------- the probe
# A CPU twin of probe.py's chain on the same scene (each texel the direction it faces): OpenGL's cube-map faces (the
# major-axis table, row 0 at t = 0), bilinear reads clamped at a face's edge, each level probe.py's 32-tap cone over
# the level above. Its control twin: per-face 2x2 box mips (what generateMips gives).

def _face_dir(face, sc, tc):
    import numpy as np

    one = np.ones_like(sc)
    table = {0: (one, -tc, -sc), 1: (-one, -tc, sc), 2: (sc, one, tc), 3: (sc, -one, -tc), 4: (sc, -tc, one),
             5: (-sc, -tc, -one)}
    d = np.stack(table[face], axis=-1)
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def _texel_dirs(n):
    import numpy as np

    c = (np.arange(n) + 0.5) / n * 2.0 - 1.0
    tc, sc = np.meshgrid(c, c, indexing="ij")          # [row, column]: row t, column s
    return np.stack([_face_dir(f, sc, tc) for f in range(6)])


def _cube_sample(level, d):
    """Bilinear read of ``level`` (6, n, n, 3) along directions ``d`` (..., 3), clamped at the face's edge."""
    import numpy as np

    n = level.shape[1]
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    ax, ay, az = np.abs(x), np.abs(y), np.abs(z)
    face = np.where((ax >= ay) & (ax >= az), np.where(x > 0, 0, 1),
                    np.where(ay >= az, np.where(y > 0, 2, 3), np.where(z > 0, 4, 5)))
    sc = np.select([face == 0, face == 1, face == 2, face == 3, face == 4, face == 5], [-z, z, x, x, x, -x])
    tc = np.select([face == 0, face == 1, face == 2, face == 3, face == 4, face == 5], [-y, -y, z, -z, -y, -y])
    ma = np.select([face < 2, face < 4], [ax, ay], az)
    s = (sc / ma + 1.0) * 0.5 * n - 0.5
    t = (tc / ma + 1.0) * 0.5 * n - 0.5
    s0, t0 = np.floor(s), np.floor(t)
    fs, ft = (s - s0)[..., None], (t - t0)[..., None]
    s0, t0 = s0.astype(int), t0.astype(int)
    c = lambda v: np.clip(v, 0, n - 1)  # noqa: E731
    v00, v01 = level[face, c(t0), c(s0)], level[face, c(t0), c(s0 + 1)]
    v10, v11 = level[face, c(t0 + 1), c(s0)], level[face, c(t0 + 1), c(s0 + 1)]
    return (v00 * (1 - fs) + v01 * fs) * (1 - ft) + (v10 * (1 - fs) + v11 * fs) * ft


def _cone(source, axis, cone):
    import numpy as np

    helper = np.where(np.abs(axis[..., 1:2]) < 0.99, np.array([0.0, 1.0, 0.0]), np.array([1.0, 0.0, 0.0]))
    u = np.cross(helper, axis)
    u /= np.linalg.norm(u, axis=-1, keepdims=True)
    v = np.cross(axis, u)
    sigma = max(cone * 0.5, 1e-4)
    total, weights = 0.0, 0.0
    for i in range(32):
        cos_t = 1.0 - (i + 0.5) / 32.0 * (1.0 - np.cos(cone))
        theta = np.arccos(cos_t)
        phi = i * 2.39996323
        d = axis * cos_t + (u * np.cos(phi) + v * np.sin(phi)) * np.sin(theta)
        w = np.exp(-theta * theta / (2.0 * sigma * sigma))
        total = total + _cube_sample(source, d) * w
        weights += w
    return total / weights


def probe_models(side: int, levels: int):
    """(cone chain, box chain): each a list of (6, n, n, 3) levels."""
    import math

    import numpy as np

    base = _texel_dirs(side) * 0.5 + 0.5
    cone, box = [base], [base]
    for level in range(1, levels):
        n = max(side >> level, 1)
        cone.append(_cone(cone[-1], _texel_dirs(n), min(2.2 * (math.pi / 2.0) / n, math.pi / 2.0)))
        prev = box[-1]
        box.append(0.25 * (prev[:, 0::2, 0::2] + prev[:, 1::2, 0::2] + prev[:, 0::2, 1::2] + prev[:, 1::2, 1::2]))
    return cone, box


def _probe_program(packs, *, swap: bool = False, mips: str = "linear", matrix: bool = False):
    from rendering.native.mode import ModePass, ModeTarget, PassOutput, PassSampler, TargetAttachment

    cube = Raw({"name": "probe", "size": [PROBE_SIDE, PROBE_SIDE], "colour": [{"name": "colour", "format": "rgba16f"}],
                "cube": True, "allocation": "exact"})
    look = ModeTarget("look", tuple(TargetAttachment(n, "rgba16f") for n in ("l0", "l2", "l3", "dir")),
                      size=LOOK_SIZE, allocation="exact")
    passes = []
    for f in range(6):
        drawn = {0: 1, 1: 0}.get(f, f) if swap else f
        if matrix:
            from rendering.native.mode import PassGeometry

            entry = ModePass(f"face{f}", packs[f"face_matrix{f}.frag"], "replace", target="probe",
                             geometry=PassGeometry(packs["face_matrix.vert"], vertices=3))
        else:
            entry = ModePass(f"face{f}", packs[f"face{f}.frag"], "replace", target="probe")
        passes.append(_with(entry, face=drawn))
    passes.append(Raw({"name": "filter", "prefilter": "probe"}))
    passes.append(ModePass("look", packs["look.frag"], "replace", target="look",
                           outputs=tuple(PassOutput(True, "replace") for _ in range(4)),
                           samplers=(PassSampler("uCube", "probe.colour", "linear", "clamp", mips),)))
    return passes, (cube, look)


def _edge_band(d, n, texels=1.0):
    """Lookups within ``texels`` of a face's edge at a face size ``n``."""
    import numpy as np

    a = np.sort(np.abs(d), axis=-1)
    minor = a[..., 1] / a[..., 2]                       # the larger of the two minor coordinates over the major
    return minor > 1.0 - 2.0 * texels / n


def round_probe(core, engine, app, api: str, packs: dict) -> dict:
    import math

    import numpy as np

    checks, facts = {}, {}
    levels = int(math.log2(PROBE_SIDE)) + 1
    cone, box = probe_models(PROBE_SIDE, levels)
    host = _host(core, CARD)
    got = {}
    try:
        for label, swap, matrix in (("probe", False, False), ("swapped", True, False), ("matrix", False, True)):
            passes, targets = _probe_program(packs, swap=swap, matrix=matrix)
            before = _live(core)
            scene = _still(core, engine, host, CARD, packs, passes, targets, {})
            try:
                got[label] = _targets(scene)
                state = scene.mode.state()
                live = _live(core)
                facts[f"{label}_counts"] = {k: _delta(live, before, k) for k in
                                            ("scene_cube_face_runs", "scene_cube_prefilters",
                                             "scene_cube_level_copies")}
                facts[f"{label}_reason"] = state.get("last_reason")
                facts[f"{label}_failing"] = state.get("content_failing")
            finally:
                _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    live = _live(core)
    facts["after_teardown"] = {k: live.get(k) for k in ("scene_targets", "scene_target_textures", "mode_resources")}
    checks["retired_to_zero"] = all(not v for v in facts["after_teardown"].values())
    look = got["probe"]
    facts["readback_keys"] = sorted(look)
    if OUT is not None:
        for label, images in got.items():
            stem = "probe" if label == "probe" else f"probe_{label}"
            named = {k.replace(".", "_").replace("#", "_f").replace("@", "_l"): v for k, v in images.items()}
            np.savez_compressed(OUT / f"{stem}_{api}.npz", **named)
    d = look["look.dir"][..., :3].astype(np.float64) * 2.0 - 1.0
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    errors = {}
    for level in PROBE_LEVELS:
        native = look[f"look.l{level}"][..., :3].astype(np.float64)
        for name, model in (("cone", cone), ("box", box)):
            expected = _cube_sample(model[level], d)
            diff = np.abs(native - expected).max(axis=-1)
            band = _edge_band(d, PROBE_SIDE >> level)
            errors[f"l{level}_{name}"] = {"interior_max": float(diff[~band].max()), "edge_max": float(diff[band].max()),
                                         "mean": float(diff.mean())}
    facts["lookup_errors"] = errors
    # Seams: the largest step between neighbouring lookups (along longitude) at level 3, across face edges against
    # inside faces; the CPU twin reads each face alone (clamped): its ratio is the non-seamless control.
    def steps(values):
        return np.abs(np.diff(values, axis=1)).max(axis=-1)

    band = _edge_band(d, PROBE_SIDE >> 3, texels=0.5)[:, 1:]
    native_steps = steps(look["look.l3"][..., :3].astype(np.float64))
    clamped_steps = steps(_cube_sample(cone[3], d))
    facts["seam"] = {"native_edge_over_interior": float(native_steps[band].max() / native_steps[~band].max()),
                     "clamped_edge_over_interior": float(clamped_steps[band].max() / clamped_steps[~band].max())}
    # The cube's own texels, read back: each face and level against the twin (OpenGL's rows), mirrored rows reported.
    faces = {}
    for f in range(6):
        for level in range(levels):
            key = f"probe.colour#{f}" + (f"@{level}" if level else "")      # level 0 read as the face itself
            if key not in look:
                faces[key] = None
                continue
            native = look[key][..., :3].astype(np.float64)
            model = cone[level][f]
            faces[key] = {"as_is": float(np.abs(native - model).max()),
                          "rows_flipped": float(np.abs(native[::-1] - model).max())}
    facts["faces"] = faces
    read = [v for v in faces.values() if v]
    facts["faces_read"] = len(read)
    orientation = "as_is" if all(v["as_is"] <= v["rows_flipped"] for v in read[:6]) else "rows_flipped"
    facts["readback_rows"] = orientation
    facts["face_texel_max_error"] = max(v[orientation] for v in read) if read else None
    swapped = got["swapped"]["look.l0"][..., :3].astype(np.float64)
    matrix_l0 = got["matrix"]["look.l0"][..., :3].astype(np.float64)
    facts["matrix_l0_max_error"] = float(np.abs(matrix_l0 - _cube_sample(cone[0], d)).max())
    checks["faces_drawn_through_umatrix_match_the_twin"] = facts["matrix_l0_max_error"] <= 0.01
    facts["swapped_l0_max_error"] = float(np.abs(swapped - _cube_sample(cone[0], d)).max())
    tol = {0: 0.01, 2: 0.03, 3: 0.05}
    checks["drawn_with_no_failure"] = not facts["probe_failing"] and not facts["probe_reason"]
    checks["six_face_runs_and_a_prefilter"] = (facts["probe_counts"]["scene_cube_face_runs"] >= 6
                                               and facts["probe_counts"]["scene_cube_prefilters"] >= 1)
    checks["every_face_and_level_read_back"] = facts["faces_read"] == 6 * levels
    checks["every_face_and_level_matches_the_twin"] = (facts["face_texel_max_error"] or 1.0) <= 0.03
    e = errors["l0_cone"]
    checks["level_0_lookups_match_the_cone_twin"] = max(e["interior_max"], e["edge_max"]) <= tol[0]
    # The face readback's levels against both twins: the cone's within the bound, the box chain's past it (level 3).
    def texels(f, level):
        native = look[f"probe.colour#{f}" + (f"@{level}" if level else "")][..., :3].astype(np.float64)
        return native[::-1] if orientation == "rows_flipped" else native

    box_error = max(float(np.abs(texels(f, 3) - box[3][f]).max()) for f in range(6)) if read else 0.0
    facts["face_level_3_box_twin_error"] = box_error
    checks["control_box_mips_leave_the_bound_at_level_3_texels"] = box_error > 0.03
    for level in PROBE_LEVELS[1:]:
        e = errors[f"l{level}_cone"]
        checks[f"level_{level}_lookups_match_the_cone_twin"] = max(e["interior_max"], e["edge_max"]) <= tol[level]
    checks["control_box_mips_leave_the_bound_at_level_3"] = errors["l3_box"]["interior_max"] > tol[3]
    checks["no_seam_at_level_3"] = facts["seam"]["native_edge_over_interior"] < 2.0
    checks["control_a_clamped_read_shows_the_seam"] = (facts["seam"]["clamped_edge_over_interior"]
                                                       > facts["seam"]["native_edge_over_interior"])
    checks["control_swapped_faces_leave_the_bound"] = facts["swapped_l0_max_error"] > 0.2
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# --------------------------------------------------------------------------------------------------- the children

def child(args) -> dict:
    root = host_check._root(args.repo)
    out = Path(args.out_dir)
    record: dict = {"api": args.api, "rounds": list(args.rounds), "module_loaded": False, "instance_created": False}
    global OUT
    OUT = out
    API[0] = args.api
    if args.api == "opengl":
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason="eb-core-check")
        from PySide6.QtWidgets import QApplication

        app = QApplication([sys.argv[0]])
    else:
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication([sys.argv[0]])
    from PySide6.QtQml import QQmlEngine
    from rendering.native import NativeCoreUnavailable, load

    try:
        core = load((root / args.module_dir) if not Path(args.module_dir).is_absolute() else Path(args.module_dir))
    except NativeCoreUnavailable as exc:
        record["error"] = f"the module did not load: {exc.reason}"
        return record
    record["module_loaded"] = True
    record["runtime"] = dict(core.info)
    vulkan = args.api == "vulkan"
    if vulkan:
        instance = core.vulkan_instance(validation=True)
        record["instance"] = instance
        if not instance.get("ok"):
            record["error"] = f"the Vulkan instance failed: {instance.get('instance', {}).get('error')}"
            return record
        record["instance_created"] = True
    engine = QQmlEngine()
    packs = load_packs(out)
    rounds = {"limits": round_limits, "skip": round_skip, "readback": round_readback, "geometry": round_geometry,
              "probe": round_probe, "compute_bindings": round_compute_bindings,
              "geometry_projection": round_geometry_projection, "geometry_hold": round_geometry_hold,
              "persistent": round_persistent}
    try:
        for name in args.rounds:
            if vulkan:
                core.set_vulkan_phase(f"n56 {name}")
            try:
                record[name] = rounds[name](core, engine, app, args.api, packs)
            except Exception:
                record[name] = {"pass": False, "error": traceback.format_exc()}
    finally:
        host_check._flush_deletes(app)
        record["live_hosts_at_end"] = core.live_hosts()
        record["composites_at_end"] = core.composite_live()
        if vulkan:
            teardown = core.destroy_vulkan_instance()
            messages = teardown.pop("messages", {}) if isinstance(teardown, dict) else {}
            summary = vk_validation.validation_summary(messages)
            record["instance_teardown"] = teardown
            record["validation"] = {"layer_loaded": bool(record["instance"].get("validation_layer_loaded")),
                                    "per_phase": messages.get("per_phase"),
                                    **{k: v for k, v in summary.items() if k != "groups"},
                                    "attribution": summary["groups"]}
        del engine
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--apis", nargs="+", default=list(APIS), choices=APIS)
    parser.add_argument("--rounds", nargs="+", default=list(ROUNDS), choices=ROUNDS)
    parser.add_argument("--label", default="n56_core")
    parser.add_argument("--layer-path", type=Path, default=None)
    parser.add_argument("--require-validation", action="store_true")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--api", choices=APIS, help=argparse.SUPPRESS)
    parser.add_argument("--out-dir", help=argparse.SUPPRESS)
    parser.add_argument("--child-json", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.child:
        try:
            record = child(args)
        except Exception:
            text = traceback.format_exc()
            record = {"api": args.api, "error": text.strip().splitlines()[-1], "traceback": text}
        args.child_json.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        return 0

    vk_validation.use_layer_path(args.layer_path, _ALLOWED_ENV)
    root = host_check._root(args.repo)
    from tools import artifact_paths

    out = artifact_paths.evidence_dir("native_core", "n5_6", args.label)
    out.mkdir(parents=True, exist_ok=True)
    environment = vk_validation.environment_record(_ALLOWED_ENV)
    bake_packs(out)
    results: dict = {}
    for api in [a for a in APIS if a in args.apis]:
        child_json = out / f"child_{api}.json"
        child_json.unlink(missing_ok=True)
        command = [sys.executable, str(Path(__file__).resolve()), "--child", "--api", api, "--repo", str(root),
                   "--module-dir", args.module_dir, "--out-dir", str(out), "--child-json", str(child_json),
                   "--rounds", *args.rounds]
        started = time.monotonic()
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=CHILD_TIMEOUT_S, cwd=str(root))
            exit_code, stderr = proc.returncode, proc.stderr
        except subprocess.TimeoutExpired as exc:
            exit_code, stderr = "timeout", str(exc.stderr or "")
        record = json.loads(child_json.read_text(encoding="utf-8")) if child_json.exists() else {
            "api": api, "rounds": list(args.rounds), "error": f"the child process ended without a record ({exit_code})"}
        child_json.unlink(missing_ok=True)
        record["exit_code"] = exit_code
        record["seconds"] = round(time.monotonic() - started, 1)
        record["stderr_tail"] = (stderr or "")[-4000:]
        results[api] = record
    verdicts = {api: host_check.api_verdict(api, record, args.require_validation) for api, record in results.items()}
    failed = [reason for _ok, reasons in verdicts.values() for reason in reasons]
    if not environment["clean"]:
        failed.append(f"environment: {', '.join(environment['contaminating_set'])} set")
    summary = {"apis": args.apis, "rounds": args.rounds, "environment": environment,
               "verdicts": {api: {"pass": ok, "failed": reasons} for api, (ok, reasons) in verdicts.items()},
               "results": results, "pass": not failed}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    for api, (ok, reasons) in verdicts.items():
        print(f"{api}: {'PASS' if ok else 'FAIL'}" + ("" if ok else " (" + "; ".join(reasons)[:2000] + ")"))
    print(f"evidence: {out / 'summary.json'}")
    print("N56 VERDICT " + ("PASS" if not failed else "FAIL: " + "; ".join(failed)[:4000]))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
