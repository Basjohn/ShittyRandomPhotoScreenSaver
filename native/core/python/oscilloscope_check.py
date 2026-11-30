"""N5.1's proof of the Oscilloscope on the native core as generic mode content with its overlay target, its instanced
beam over a storage stream and N3.4's bloom and composite (D12, D14, D15, D17; Current_Plan.md, N5.1 Oscilloscope),
through ``rendering.native``: the item's contract, with the rounds of ``devcurve_check.py`` (the generic modes'
harness) and the Oscilloscope's own pieces, as ``bubble_check.py`` does.

The records are the product route's own (``delivered_records``: the Oscilloscope's span of the parity script on the
shipped clip, GPU-free, the deliveries ``native_record_identity.py`` writes; Glow above 0). The blocks, the drawn
pixels, Vulkan against OpenGL (rule (b), ``VULKAN_RULE_B`` under ``reference_mask`` / ``peer_frame_mask``) and the
cost are the stored baselines' and ``native_stream_player.py`` / ``native_stream_cost.py``'s; the Python renderer the
block, pixel, offset and turned rounds compared with is gone, and those rounds with it (the turned and offset
placements are ``owner_render_parity.py --native --placements``').

The Oscilloscope's pieces here serve ``native_stream_player.py`` as well: ``program_item``, ``configure_from_settings``
(Glow 0 or not from the delivered settings), the record controls ``widen_nudged``, ``alpha_dropped`` and
``bloom_dropped`` (``control_record``) and the program control ``beam_edge_narrowed`` (``program``), read from
``base.CONTROL``.

Rounds (``devcurve_check``'s):
  item    (each API) the item's contract (one record per accepted frame, nothing at rest, the drop edge, a refused
          frame, unbind, no Python thread state on the render thread); rule (g) with a Settings change on
          ``uGlowColour`` and a record change on ``u_widen``.

Negative control (``--control``, in its own Vulkan child against a finished run's kept records; it must end "FAILED AS
EXPECTED"): ``skipped_release`` (item).

``owner`` runs ``owner_render_parity.py --native`` with the route's registration process-local, every other argument
passed through:
  python native/core/python/oscilloscope_check.py owner --out <evidence> --module-dir release/native_module
      --recording <take> --seconds 60 --runs oscilloscope --placements display

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/oscilloscope_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\Temp\\Scratch\\SRPSS\\native_spike\\validation_layers\\extracted [--label n51_oscilloscope]
  python native/core/python/oscilloscope_check.py ... --label n51_oscilloscope --control skipped_release
Evidence: .artifacts/evidence/native_core/n5_1_oscilloscope/<date>_<label>/ (summary.json, summary_control_<name>.json).
Exit 0 whenever the harness ran; the verdict is the last printed line.
"""
from __future__ import annotations

import dataclasses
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
    """The generic modes' harness (``devcurve_check.py``) as a module of this harness's own, so that the Oscilloscope's
    pieces never reach Spline Curve's harness in one process."""
    spec = importlib.util.spec_from_file_location("_oscilloscope_check_rounds", HERE / "devcurve_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _generic_rounds()

MODE_ID = "oscilloscope"
#: Rule (b), judged pixel by pixel by the shared tolerance (D12 "The pixel tolerance") under ``reference_mask`` (the
#: reference's translucent pixels and, with Glow, every pixel its glow lights). Measured over the 5.5 s replay's 126
#: sampled frames (dpr 1 and 1.5; 20 Nov, n5_1_oscilloscope/20261120_n51_oscilloscope/): every differing pixel on the
#: mask, at most 103 a frame, at one level but for ties at two levels (the bloom's float16 chain rounded by two
#: compilers), at most 2 a frame; no scatter, no flip. The bound, the measured worst times 1.5 (the lead's decision, 21
#: Nov; D12 "As built: Oscilloscope"): 3 ties a frame at 2 levels, no scatter.
VULKAN_RULE_B = pt.Tolerance("oscilloscope, Vulkan against OpenGL (rule b)", masked_level=1, scatter_pixels=0,
                             tie_pixels=3, tie_level=2)
#: The harness's negative control: the rounds its Vulkan child runs and what it breaks. (The record and program
#: controls, ``widen_nudged``, ``alpha_dropped``, ``bloom_dropped`` and ``beam_edge_narrowed``, are
#: ``native_stream_player.py --control``'s.)
CONTROLS = {
    "skipped_release": {"rounds": ["item"], "breaks": "the content's release edge omitted (stream and item kept)"},
}
#: Glow 0 (``configure_from_settings``): the plain program, which leaves the record's bloom strength unread (ABI 26).
GLOW_OFF: dict = {"on": False}
_EDGE_LINE = "    float core = 1.0 - smoothstep(vCore - uPixel, vCore + uPixel, dist);\n"
_EDGE_NARROW = "    float core = 1.0 - smoothstep(vCore - 2.0 * uPixel, vCore, dist);\n"


def _schema():
    from core.visualizer_engine import oscilloscope_native_schema

    return oscilloscope_native_schema.SCHEMA


def _slot_bytes() -> int:
    from rendering.quick.visualizer.native_route import _slot_bytes

    return _slot_bytes(MODE_ID)


#: The child's evidence folder (the control packs are baked under its work folder).
_OUT: dict = {"dir": "."}


def _control_beam_pack(plain: bool) -> bytes:
    """The beam's fragment with its anti-aliased edge narrowed, baked by the product's baker into the work folder."""
    import probe_rings
    from widgets.spotify_visualizer import shaders

    folder = Path(shaders.__file__).resolve().parent
    body = (folder / "oscilloscope_beam_body.glsl").read_text(encoding="utf-8")
    block = (folder / "oscilloscope_beam_block.glsl").read_text(encoding="utf-8")
    if body.count(_EDGE_LINE) != 1:
        raise RuntimeError("oscilloscope_beam_body.glsl: the control's line is not found exactly once")
    text = ("#version 460 core\n" + ("#define OSC_PLAIN\n" if plain else "")
            + body.replace('#include "oscilloscope_beam_block.glsl"\n', block).replace(_EDGE_LINE, _EDGE_NARROW))
    return probe_rings.bake(text, "oscilloscope_beam_control.frag", base._work(Path(_OUT["dir"])) / "control_packs")


def program(glow: bool) -> dict:
    """The Oscilloscope's program as the route builds it (``native_route.oscilloscope_program``), with the active
    control's change."""
    from rendering.quick.visualizer import native_route

    built = native_route.oscilloscope_program(glow)
    passes = list(built["passes"])
    if base.CONTROL == "beam_edge_narrowed":
        pack = _control_beam_pack(not glow)
        passes = [dataclasses.replace(p, pack=pack) if p.name == "oscilloscope_beam" else p for p in passes]
    return dict(built, passes=passes)


def _passes():
    return program(not GLOW_OFF["on"])["passes"]


def configure_from_settings(settings: dict) -> None:
    """Glow 0 or not from a delivered settings dict (``native_stream_player``'s delivery stream):
    ``oscilloscope_settings_values`` carries the glow composite's ``u_hdr_exposure`` exactly when Glow is above 0."""
    GLOW_OFF["on"] = "u_hdr_exposure" not in settings


def program_item(mode, entry: dict, dpr: float, first: bool) -> None:
    """The route's order: the program with its target and stream and the first settings, afterwards the settings."""
    settings = base.settings_at(entry, dpr)
    if first:
        built = program(not GLOW_OFF["on"])
        unread = {"unread": built["unread"]} if built.get("unread") else {}
        mode.program(built["passes"], settings, targets=built["targets"], streams=built["streams"], **unread)
    else:
        mode.settings(settings)


def _field(name: str):
    return _schema().layout.field(name)


def control_record(record: bytes) -> bytes:
    """The record controls: the flare's widening raised, the live trace's alpha dropped, or the bloom strength 0."""
    out = bytearray(record)
    if base.CONTROL == "widen_nudged":
        offset = _field("u_widen").offset
        struct.pack_into("<d", out, offset, struct.unpack_from("<d", out, offset)[0] + 0.5)
    elif base.CONTROL == "alpha_dropped":
        offset = _field("u_alpha").offset
        count = sum(1 for i in range(16) if struct.unpack_from("<d", out, offset + 8 * i)[0] > 0.0)
        if count:
            struct.pack_into("<d", out, offset + 8 * (count - 1), 0.0)
    elif base.CONTROL == "bloom_dropped":
        struct.pack_into("<d", out, _field("u_bloom_strength").offset, 0.0)
    return bytes(out)


def reference_mask(reference):
    """The one-level class's mask: the reference's translucent pixels and, with Glow, every pixel it lights. The glow is
    light the composite adds over the card (premultiplied, alpha untouched), so a pixel it reaches outside the beam
    keeps alpha 0 and a beam pixel at alpha 255 still takes its sum: the pixels a blended layer sums into (D12 "The
    pixel tolerance", point 2; ``mesh_buffer_check``'s "above 0 in an additive scene"). Glow 0 has no such layer."""
    import numpy as np

    translucent = pt.translucent_by_alpha(reference)
    if GLOW_OFF["on"]:
        return translucent
    return translucent | (np.asarray(reference)[..., :4].max(axis=-1) > 0)


def peer_frame_mask(frame):
    """Rule (b)'s side of ``reference_mask`` in one native frame (opaque over black): with Glow, every pixel it lights,
    so a fringe pixel one backend lights and the other's discard cut leaves dark is in the class (checkpoint audit 10
    L1; the lead, 21 Nov: rule (b)'s mask is the union over both peers). Glow 0's class is translucency alone, which an
    opaque readback cannot show: None."""
    return None if GLOW_OFF["on"] else pt.lit(frame)


def item_settings_change(settings: dict) -> dict:
    """Rule (g)'s Settings change: the beam's glow colour (and so its light) and the analog dimming; at Glow 0, where
    the glow colour lights nothing, the beam's base half width doubled as well."""
    changed = dict(settings, uGlowColour=[1.0, 0.1, 0.1, 1.0], uAnalog=1.0 - float(settings["uAnalog"]))
    if GLOW_OFF["on"]:
        changed["uCoreBase"] = 2.0 * float(settings["uCoreBase"])
    return changed


ITEM_RECORD_FIELD = "u_widen"


def item_reshaped(record: bytes) -> bytes:
    """Rule (g)'s record change: the beam widened."""
    out = bytearray(record)
    offset = _field(ITEM_RECORD_FIELD).offset
    struct.pack_into("<d", out, offset, struct.unpack_from("<d", out, offset)[0] + 1.0)
    return bytes(out)


# --------------------------------------------------------------------------------------------------------- the child

_child = base.child


def child(args) -> dict:
    _OUT["dir"] = args.out_dir
    base.use_mode(SLOT_BYTES=_slot_bytes())          # the route's slot for the record (whole 4096-byte steps)
    return _child(args)


base.use_mode(MODE_ID=MODE_ID, _schema=_schema, _passes=_passes,
              program_item=program_item,
              control_record=control_record, item_settings_change=item_settings_change, reference_mask=reference_mask,
              peer_frame_mask=peer_frame_mask,
              ITEM_RECORD_FIELD=ITEM_RECORD_FIELD, item_reshaped=item_reshaped, VULKAN_RULE_B=VULKAN_RULE_B,
              SCRIPT=Path(__file__).resolve(), EVIDENCE_TOPIC="n5_1_oscilloscope", DEFAULT_LABEL="n51_oscilloscope",
              CONTROLS=CONTROLS, child=child)
api_verdict = base.api_verdict


def owner(argv: list[str]) -> int:
    """``owner_render_parity.py`` with the route drawing the Oscilloscope, registered for this process only (its
    production registration is the port's last step); every argument passed through (``--native --mode oscilloscope``
    added)."""
    from rendering.quick.visualizer import native_route as route
    from tools.visualizer_replay import owner_render_parity as parity

    saved = (route.GENERIC_MODE_SETTINGS, route.NATIVE_MODE_IDS)
    route.GENERIC_MODE_SETTINGS = {**saved[0], MODE_ID: route.OSCILLOSCOPE_SETTINGS}
    route.NATIVE_MODE_IDS = saved[1] | {MODE_ID}
    try:
        return parity.main(["--native", "--mode", MODE_ID, *argv])
    finally:
        route.GENERIC_MODE_SETTINGS, route.NATIVE_MODE_IDS = saved


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["owner"]:
        return owner(argv[1:])
    return base.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
