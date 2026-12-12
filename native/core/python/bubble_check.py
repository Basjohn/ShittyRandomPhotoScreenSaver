"""N5.1's proof of Bubble on the native core as generic mode content with its ambient target and streams (D12, D14,
D15; Current_Plan.md, N5.1 Bubble), through ``rendering.native``: the item's contract, with the rounds of
``devcurve_check.py`` (the generic modes' harness) and Bubble's own pieces.

The records are the product route's own (``delivered_records``: Bubble's span of the parity script on the shipped clip,
GPU-free, the deliveries ``native_record_identity.py`` writes). The block, the drawn pixels and Vulkan against OpenGL
(rule (b), ``VULKAN_RULE_B``) are judged by the stored baselines (``tools/visualizer_replay/reactivity_store.py``,
layers L and P, through ``native_stream_player.py``); the Python renderer they were once compared with is gone, and
the block and pixel rounds with it.

Bubble's pieces here serve ``native_stream_player.py`` and ``bubble_cost_matrix.py`` as well: ``program_item`` (the
route's program, targets, streams and sizes), the record controls ``position_nudged`` and ``big_class_bit``
(``control_record``) and the program controls ``sprite_y_up``, ``whole_allocation`` and ``mask_dropped``
(``program``), read from ``base.CONTROL``; ``_native_cost`` and the cost constants; ``STAGE_VARIANTS``.

Rounds (``devcurve_check``'s):
  item    (each API) the item's contract (one record per accepted frame, nothing at rest, the drop edge, a refused
          frame, unbind, no Python thread state on the render thread); rule (g) with a Settings change on
          ``u_outline_color`` and a record change on ``u_bubbles_pos``.

Negative control (``--control``, in its own Vulkan child against a finished run's kept records; it must end "FAILED AS
EXPECTED"): ``skipped_release`` (item).

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/bubble_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\Temp\\Scratch\\SRPSS\\native_spike\\validation_layers\\extracted [--label n51_bubble]
  python native/core/python/bubble_check.py ... --label n51_bubble --control skipped_release
Evidence: .artifacts/evidence/native_core/n5_1_bubble/<date>_<label>/ (summary.json, summary_control_<name>.json).
Exit 0 whenever the harness ran; the verdict is the last printed line.
"""
from __future__ import annotations

import importlib.util
import struct
import subprocess  # noqa: F401  (the harness's children run through it; tests stub it here)
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import pixel_tolerance as pt  # noqa: E402


def _generic_rounds():
    """The generic modes' harness (``devcurve_check.py``) as a module of this harness's own, so that Bubble's pieces
    never reach Spline Curve's harness in one process."""
    spec = importlib.util.spec_from_file_location("_bubble_check_rounds", HERE / "devcurve_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _generic_rounds()

MODE_ID = "bubble"
#: Rule (b), judged pixel by pixel by the shared tolerance (D12 "The pixel tolerance"), the reference's alpha as the
#: mask (Bubble's card is opaque: the mask is empty): outside it the two compilers' scatter (one pack, its SPIR-V
#: against its GLSL), spread, and isolated 2-level ties. Measured on the acceptance material, the four 60 s recorded
#: takes (21 Nov, every frame through native_stream_player.py, fast_proof/20261121_rule_b_60s_*; lead's decision of 21
#: Nov, the guide's rule that a bound is measured on the acceptance material): every differing pixel one level outside
#: the mask or an isolated (or on-edge) 2-level tie, nothing else; worst a frame 276 scatter (237, 193, 129, 276), a
#: joined group of 23 (11, 7, 23, 9), 17 in a 16 x 16 window (12, 13, 17, 17), 2 ties (2, 1, 1, 0), level 2. Bounds
#: times 1.5, rounded up. (The 5.5 s replay's 684 sampled frames, 17 Nov: at most 21 a frame, groups of 7, no tie.)
VULKAN_RULE_B = pt.Tolerance("bubble, Vulkan against OpenGL (rule b)", masked_level=1, scatter_pixels=414,
                             scatter_cluster_pixels=35, scatter_window_pixels=26, tie_pixels=3, tie_level=2)
#: The harness's negative control: the rounds its Vulkan child runs and what it breaks. (The record and program
#: controls below, ``position_nudged``, ``big_class_bit``, ``sprite_y_up``, ``whole_allocation`` and ``mask_dropped``,
#: are ``native_stream_player.py --control``'s: rule (b) on the delivered stream must FAIL under each.)
CONTROLS = {
    "skipped_release": {"rounds": ["item"], "breaks": "the content's release edge omitted (stream and item kept)"},
}
#: The control shaders' edits (one line each, found exactly once).
_SPRITE_LINE = "    vec2 p = 2.0 * (vSpriteCoord - vec2(0.5));\n"
_SPRITE_FLIPPED = "    vec2 p = 2.0 * (vec2(vSpriteCoord.x, 1.0 - vSpriteCoord.y) - vec2(0.5));\n"
_RATIO_LINE = "        vec2 ratio = u_ambient_px / allocation;\n"
_RATIO_WHOLE = "        vec2 ratio = vec2(1.0);\n"


def _schema():
    from core.visualizer_engine import bubble_native_schema

    return bubble_native_schema.SCHEMA


def _slot_bytes() -> int:
    from rendering.quick.visualizer.native_route import _slot_bytes

    return _slot_bytes(MODE_ID)


def _shader_text(filename: str) -> str:
    from widgets.spotify_visualizer import shaders

    return shaders.compose_shader_source(Path(shaders.__file__).resolve().parent / filename)


def _control_pack(filename: str, line: str, replacement: str, *more: tuple[str, str]) -> bytes:
    """``filename`` with ``line`` replaced (and each further ``(line, replacement)`` pair of ``more``, in turn), baked
    by the product's baker into the run's work folder."""
    import probe_rings

    text = _shader_text(filename)
    for old, new in ((line, replacement), *more):
        if text.count(old) != 1:
            raise RuntimeError(f"{filename}: the control's line is not found exactly once")
        text = text.replace(old, new)
    folder = base._work(Path(_OUT["dir"])) / "control_packs"
    return probe_rings.bake(text, filename, folder)


def use_control_pack(filename: str, baked: bytes) -> None:
    """The program draws ``baked`` for ``filename`` (``native_stream_player.py``'s shader controls): the card's pass
    (``bubble.frag``) through ``program_values.mode_fragment_pack``, any other pass (the tile pass's
    ``bubble_tiles.frag``, Current_Plan.md 8.2) through the route's ``_shader_pack``."""
    from rendering.native import program_values
    from rendering.quick.visualizer import native_route

    if filename == "bubble.frag":
        original = program_values.mode_fragment_pack
        program_values.mode_fragment_pack = lambda mode_id, _o=original: baked if mode_id == MODE_ID else _o(mode_id)
        return
    shader_pack = native_route._shader_pack
    native_route._shader_pack = lambda name, _o=shader_pack: baked if name == filename else _o(name)


#: The child's evidence folder (the control packs are baked under its work folder).
_OUT: dict = {"dir": "."}


#: The cost round's program variant (None: the route's program): ``no_mask``, ``no_points`` (a pass left out, its
#: cost the difference) or ``empty_twice`` (the two ambient passes drawn twice: with the ambience off, the difference is
#: the cost of the two empty passes).
_VARIANT: dict = {"name": None}
_AMBIENT_PASSES = ("bubble_ambient_points", "bubble_ambient_mask")
#: The cost matrix's stage variants of ``bubble.frag`` (``bubble_cost_matrix.py``): one stage of the ``bubble`` pass
#: left out, its cost the difference (name -> (the line, found exactly once, and its replacement)). ``no_wake``: the
#: ripple wake loop; ``no_ghost``: the ghost loop; ``no_heroes``: the hero loop (bodies, outlines, speculars, the big
#: heroes' coverage).
_HERO_LOOP = ("    for (int word = 0; word < 6; word++) "
              "for (uint bits = visit[word]; bits != 0u; bits &= bits - 1u) {\n"
              "        int i = word * 32 + findLSB(bits);\n        vec4 bpos = u_bubbles_pos[i];\n"
              "        vec2 bxy = bpos.xy;       // bubble center (normalised 0..1)\n")
STAGE_VARIANTS = {
    "no_wake": ("    if (u_trail_strength > 0.001 && u_tail_opacity > 0.001) {\n", "    if (false) {\n"),
    "no_ghost": ("    if (u_ghost_alpha > 0.001) {\n", "    if (false) {\n"),
    "no_heroes": (_HERO_LOOP, _HERO_LOOP.replace("bits = visit[word]", "bits = 0u")),
}
_STAGE_PACKS: dict = {}


def _stage_pack(name: str) -> bytes:
    if name not in _STAGE_PACKS:
        edit = STAGE_VARIANTS[name]
        pairs = edit if isinstance(edit[0], tuple) else (edit,)      # one (line, replacement) or several in turn
        _STAGE_PACKS[name] = _control_pack("bubble.frag", *pairs[0], *pairs[1:])
    return _STAGE_PACKS[name]
#: The settings only the ambient points' pass reads (``bubble_ambient_settings_values``).
_POINTS_ONLY_SETTINGS = frozenset({"uTexelScale", "uSpriteScale", "uGlowSpread", "uGlowBrightness", "uMicroColor", "uParticleColor"})


def program(sizes: dict, *, bright: bool = False) -> dict:
    """Bubble's program as the route builds it (``native_route.bubble_program``), with the active control's change
    (or the cost round's variant)."""
    import dataclasses

    from rendering.native.program_values import mode_fragment_pack
    from rendering.quick.visualizer import native_route

    pack = mode_fragment_pack(MODE_ID)
    if base.CONTROL == "whole_allocation":
        pack = _control_pack("bubble.frag", _RATIO_LINE, _RATIO_WHOLE)
    if _VARIANT["name"] in STAGE_VARIANTS:
        pack = _stage_pack(_VARIANT["name"])
    built = native_route.bubble_program(pack, sizes, bright=bright)
    passes = list(built["passes"])
    if base.CONTROL == "sprite_y_up":
        flipped = _control_pack("bubble_ambient_points_bright.frag" if bright else "bubble_ambient_points.frag",
                                _SPRITE_LINE, _SPRITE_FLIPPED)
        passes = [dataclasses.replace(p, pack=flipped) if p.name == "bubble_ambient_points" else p for p in passes]
    if base.CONTROL == "mask_dropped" or _VARIANT["name"] == "no_mask":
        passes = [p for p in passes if p.name != "bubble_ambient_mask"]
    if _VARIANT["name"] == "no_points":
        passes = [p for p in passes if p.name != "bubble_ambient_points"]
    if _VARIANT["name"] == "empty_twice":
        again = [dataclasses.replace(p, name=f"{p.name}_again") for p in passes if p.name in _AMBIENT_PASSES]
        first = [p.name for p in passes].index("bubble_ambient_points")
        passes = passes[:first + 2] + again + passes[first + 2:]
    return dict(built, passes=passes)


def _passes():
    return program({"ambient": (64, 64)})["passes"]


def sizes_at(entry: dict, dpr: float) -> dict:
    sizes = (entry.get("sizes_at") or {}).get(str(float(dpr)), entry["sizes"])
    return {name: tuple(int(v) for v in size) for name, size in sizes.items()}


def program_item(mode, entry: dict, dpr: float, first: bool) -> None:
    """The route's order: the program with its targets and streams and the first settings, then each explicit-size
    target's size (``NativeMode.target_size``); afterwards the settings and the sizes."""
    settings = base.settings_at(entry, dpr)
    if _VARIANT["name"] == "no_points":
        # Without its pass, the points' own block members have no reader (the core refuses an unknown name).
        settings = {k: v for k, v in settings.items() if k not in _POINTS_ONLY_SETTINGS}
    sizes = sizes_at(entry, dpr)
    if first:
        built = program(sizes, bright=entry.get("variant") is True)
        mode.program(built["passes"], settings, targets=built["targets"], streams=built["streams"])
    else:
        mode.settings(settings)
    for name, size in sizes.items():
        mode.target_size(name, size)


def _field(name: str):
    return _schema().layout.field(name)


def control_record(record: bytes) -> bytes:
    """The record controls: the first bubble's x nudged, or the first big-class word's lowest bit flipped."""
    out = bytearray(record)
    if base.CONTROL == "position_nudged":
        offset = _field("u_bubbles_pos").offset
        struct.pack_into("<d", out, offset, struct.unpack_from("<d", out, offset)[0] + 0.01)
    elif base.CONTROL == "big_class_bit":
        offset = _field("u_big_class_bits").offset
        struct.pack_into("<I", out, offset, struct.unpack_from("<I", out, offset)[0] ^ 1)
    return bytes(out)


def item_settings_change(settings: dict) -> dict:
    """Rule (g)'s Settings change: the outline colour."""
    return dict(settings, u_outline_color=[1.0, 0.1, 0.1, 1.0])


ITEM_RECORD_FIELD = "u_bubbles_pos"


def item_reshaped(record: bytes) -> bytes:
    """Rule (g)'s record change: the first bubble moved a tenth of the content."""
    out = bytearray(record)
    offset = _field(ITEM_RECORD_FIELD).offset
    struct.pack_into("<d", out, offset, struct.unpack_from("<d", out, offset)[0] + 0.1)
    return bytes(out)


# --------------------------------------------------------------------------------------------------------- cost

#: The cost measurement's pieces (``bubble_cost_matrix.py``, checklist 11): GPU time per pass of at least COST_SAMPLES
#: timed frames, the variants timed in turn COST_ROUNDS times over; a card at a 4K frame's pixel count
#: (COST_WIDE_PIXELS x 2160) within the hidden host's largest ratio (COST_MAX_HOST_DPR).
COST_WIDE_PIXELS = 3840
COST_MAX_HOST_DPR = 8.0
COST_ROUNDS = 3
COST_SAMPLES = 240
COST_MAX_FRAMES = 1200


def _gpu_state() -> dict:
    """``nvidia-smi``'s state and its process table (other GPU load present or not), taken beside each figure."""
    import shutil
    import subprocess as sp
    import time

    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"nvidia_smi": None}
    try:
        query = sp.run([smi, "--query-gpu=name,utilization.gpu,clocks.gr,clocks.mem,pstate,memory.used,display_active,"
                             "temperature.gpu,power.draw", "--format=csv,noheader"],
                       capture_output=True, text=True, timeout=20).stdout.strip()
        table = sp.run([smi], capture_output=True, text=True, timeout=20).stdout
    except Exception as exc:  # noqa: BLE001
        return {"nvidia_smi": f"error: {exc}"}
    processes = [line.strip() for line in table.splitlines() if line.strip().startswith("|") and (".exe" in line)]
    return {"at": time.strftime("%H:%M:%S"), "nvidia_smi": query, "processes": processes}


def _summary(times: list[int]) -> dict:
    ordered = sorted(times)
    if not ordered:
        return {"samples": 0, "median_ms": None, "p90_ms": None}
    return {"samples": len(ordered), "median_ms": round(ordered[len(ordered) // 2] / 1e6, 4),
            "p90_ms": round(ordered[int(len(ordered) * 0.9)] / 1e6, 4),
            "p10_ms": round(ordered[int(len(ordered) * 0.1)] / 1e6, 4)}


def _native_cost(core, engine, app, host, entry: dict, variant: str | None, dpr: float) -> dict:
    """The item's surface GPU time (the timer's kind 2: every pass of the content) for ``entry`` at ``dpr``,
    re-published each frame (a new sequence, so each frame records), under ``variant``; then nothing at rest."""
    _VARIANT["name"] = variant
    scene = None
    stream = base.Stream()
    try:
        try:
            scene = base.Scene(core, engine, host)
            scene.place(entry, dpr, stream)
        except ValueError as exc:                       # one variant refused: reported, the others still timed
            return {"samples": 0, "median_ms": None, "p90_ms": None, "p10_ms": None, "timed_at_rest": 0,
                    "error": str(exc)}
        state = scene.mode.state()
        host.set_gpu_timer(True)
        for step in range(4):
            stream.publish(entry["record"], float(step))
            scene.mode.update()
            host.frames(1)
        host.gpu_samples()
        times: list[int] = []
        frames = 0
        while frames < COST_MAX_FRAMES and len(times) < COST_SAMPLES:
            stream.publish(entry["record"], float(frames + 4))
            scene.mode.update()
            host.frames(1)
            frames += 1
            times.extend(s.nanoseconds for s in host.gpu_samples() if s.kind == 2)
        host.frames(4)
        times.extend(s.nanoseconds for s in host.gpu_samples() if s.kind == 2)
        # At rest: frames with no new publication time nothing.
        host.frames(8)
        rest = [s for s in host.gpu_samples() if s.kind == 2]
        host.set_gpu_timer(False)
        after = scene.mode.state()
        result = _summary(times)
        result.update(records=frames, passes=[p["name"] if isinstance(p, dict) else p
                                              for p in (state.get("program") or {}).get("passes", [])][:8],
                      timed_at_rest=len(rest), error=after.get("error") or after.get("failure"))
        return result
    finally:
        _VARIANT["name"] = None
        stream.close()
        if scene is not None:
            scene.close(app)
        host.frames(2)
        base.host_check._flush_deletes(app)


# --------------------------------------------------------------------------------------------------------- the child

_child = base.child


def child(args) -> dict:
    _OUT["dir"] = args.out_dir
    base.use_mode(SLOT_BYTES=_slot_bytes())          # the route's slot for Bubble's record (whole 4096-byte steps)
    return _child(args)


base.use_mode(MODE_ID=MODE_ID, _schema=_schema, _passes=_passes,
              program_item=program_item,
              control_record=control_record, item_settings_change=item_settings_change,
              ITEM_RECORD_FIELD=ITEM_RECORD_FIELD, item_reshaped=item_reshaped, VULKAN_RULE_B=VULKAN_RULE_B,
              SCRIPT=Path(__file__).resolve(), EVIDENCE_TOPIC="n5_1_bubble", DEFAULT_LABEL="n51_bubble",
              CONTROLS=CONTROLS, child=child)
api_verdict = base.api_verdict


def main(argv: list[str] | None = None) -> int:
    return base.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
