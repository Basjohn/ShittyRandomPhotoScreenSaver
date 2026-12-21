"""N5.4's proof of Waveform Ribbon (mode id ``waveform_ribbon``) on the native core as generic mode content: its
compute entries (the yielding floor, the world field, both fog volumes), the planar reflection with its box chain, the
scene with the floor's maps and pre-pass, the ribbon body through the transparency target, the light, strays and event
sparks added, the bloom and the oriented overlay composite (D12 to D17; Current_Plan.md N5.4), through
``rendering.native``: the item's contract, with the rounds of ``devcurve_check.py`` (the generic modes' harness) and
Waveform's own pieces, as ``oscilloscope_check.py`` does.

The records are the product route's own (``delivered_records``: Waveform's span of the parity script on the shipped
clip, GPU-free, the deliveries ``native_record_identity.py`` writes, each with its program variant and sizes). The
blocks, the drawn pixels, Vulkan against OpenGL (rule (b), ``VULKAN_RULE_B``) and the cost are the stored baselines'
and ``native_stream_player.py`` / ``native_stream_cost.py``'s; the Python renderer the block and pixel rounds compared
with is gone, and those rounds with it, as are the cost and readback rounds, whose frames were the Python capture's.

Waveform's pieces here serve ``native_stream_player.py`` as well: ``Scene`` (it waits for the floor maps after a new
program), ``program_item`` (the route's order: meshes and floor maps once, the variant's program, the sizes),
``configure_from_settings`` and the record controls ``mvp_nudged`` and ``bloom_dropped`` (``control_record``), read
from ``base.CONTROL``.

Rounds (``devcurve_check``'s):
  item    (each API) the item's contract (one record per accepted frame, nothing at rest, the drop edge, a refused
          frame, unbind, no Python thread state on the render thread); rule (g) with a Settings change (the floor's
          viewport) and a record change (the ribbon's camera).

Negative control (``--control``, in its own Vulkan child against a finished run's kept records; it must end "FAILED AS
EXPECTED"): ``skipped_release`` (item).

``owner`` runs ``owner_render_parity.py --native`` for Waveform, every other argument passed through:
  python native/core/python/waveform_check.py owner --out <evidence> --module-dir release/native_module
      --recording <take> --seconds 60 --runs waveform_ribbon --placements display

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/waveform_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\Temp\\Scratch\\SRPSS\\native_spike\\validation_layers\\extracted [--label n54_waveform]
Evidence: .artifacts/evidence/native_core/n5_4_waveform/<date>_<label>/ (summary.json, summary_control_<name>.json).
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
    """The generic modes' harness (``devcurve_check.py``) as a module of this harness's own."""
    spec = importlib.util.spec_from_file_location("_waveform_check_rounds", HERE / "devcurve_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _generic_rounds()

MODE_ID = "waveform_ribbon"
#: Rule (b) (D12 "The pixel tolerance"): the product's 4x scene, Vulkan against OpenGL. Rule (a)'s statistical form
#: (``pixel_tolerance`` "Statistics"; ``owner_render_parity.RULE_A_STATISTICS``), at rule (a)'s provisional bound until
#: the long takes' measurement and the lead's decision set it: the two backends' 4x sample coverage differs along
#: every edge (the standard run, 176 frames: worst mean 0.049 levels, signed 0.022, 0.75 % of pixels 2-3 levels off,
#: 0.032 % past 3, max 16; class counts up to 19,438 ties a frame), which pixel counts cannot bound.
VULKAN_RULE_B = pt.Tolerance("waveform ribbon, Vulkan against OpenGL (rule b, statistical)", masked_level=1,
                             scatter_pixels=10 ** 9, tie_pixels=10 ** 9, flip_pixels=10 ** 9,
                             statistics=pt.FrameStatistics(0.16, 0.10, 0.030, 0.006))
#: Rule (b)'s known exceptions (lead, 22 Nov): rasterisation ties, not defects, and never a wider bound. Ragdoll take,
#: Frozen Past, inputs 1076 and 4823 (1.31 % and 1.22 % of pixels past 3 levels, max 19 and 10): every compute and
#: storage resource agrees; at 1076 one reflection texel (row 3, column 289) is covered by the mirrored ribbon light on
#: Vulkan only (31.75 against 0.06), a fill tie under the flipped rows, which the floor blurs. Evidence:
#: .artifacts/evidence/native_core/n5_4/20261122_b_fp_1076_raster (per pass), 20261122_b4_ragdoll_fp (the run). The plan's
#: one row-order convention re-baselines rule (b) native-only and removes the flipped rows behind them.
RULE_B_KNOWN_EXCEPTIONS = {("ragdoll_quiet_intro_loud_end1", "waveform_ribbon"): (1076, 4823)}
#: The harness's negative control (the record controls ``mvp_nudged`` and ``bloom_dropped`` are
#: ``native_stream_player.py --control``'s).
CONTROLS = {
    "skipped_release": {"rounds": ["item"], "breaks": "the content's release edge omitted (stream and item kept)"},
}
#: Frames a new program may take before its floor maps are resident (the texture upload, a job on Vulkan).
TEXTURE_WAIT_FRAMES = 240
#: The textures the floor reads (``waveform_plan.floor_images``).
FLOOR_TEXTURES = 3


def _schema():
    from core.visualizer_engine import waveform_native_schema

    return waveform_native_schema.SCHEMA


def _slot_bytes() -> int:
    from core.visualizer_engine.packet_abi import SLOT_OVERHEAD

    needed = _schema().layout.size + SLOT_OVERHEAD
    return max(4096, -(-needed // 4096) * 4096)


def _field(name: str):
    return _schema().layout.field(name)


#: The child's evidence folder.
_OUT: dict = {"dir": "."}


# --------------------------------------------------------------------------------------------------------- program

def program(variant: tuple) -> dict:
    """Waveform's program for ``variant`` as the route builds it (``native_route.waveform_program``)."""
    from rendering.quick.visualizer import native_route

    return native_route.waveform_program(tuple(variant))


def _passes():
    return program(_DEFAULT_VARIANT["variant"])["passes"]


def _defaults() -> tuple:
    """(the program variant, the floor's map paths) of the recipe's own Environment and Floor: a delivered input (the
    stream player's) carries neither, and production never changes them (the backdrop and floor are constants)."""
    from core.waveform_ribbon_scene import Environment, Floor

    floor = Floor()
    return ((tuple(float(c) for c in Environment().backdrop), False, False),   # the backdrop, at full rate, no shadow
            (str(floor.albedo), str(floor.roughness), str(floor.height)))


_DEFAULT_VARIANT: dict = {"variant": _defaults()[0]}


def delivered_variant(variant) -> tuple:
    """A delivered Waveform variant as the program reads it: (backdrop, VRS, whether the ribbons cast a shadow). A
    delivery recorded before the 3D Quality VRS toggle (ABI 66) carries the backdrop alone and drew at full rate; one
    before the key light (N4.h) cast none."""
    backdrop, vrs, casts = (*tuple(variant or _defaults()[0]), False, False)[:3]
    return tuple(float(c) for c in backdrop), bool(vrs), bool(casts)


def _variant_key(entry: dict) -> tuple:
    return delivered_variant(entry.get("variant"))


def _floor_key(entry: dict) -> tuple:
    return tuple(entry.get("floor") or _defaults()[1])


#: The program each scene item holds: id(mode) -> (variant, floor key, sizes sent).
_HELD: dict = {}


def _sizes_at(entry: dict, dpr: float) -> dict:
    return {name: tuple(size) for name, size in ((entry.get("sizes_at") or {}).get(str(float(dpr)), entry["sizes"])
                                                 .items())}


def program_item(mode, entry: dict, dpr: float, first: bool) -> None:
    """The route's order (``_ModeContent._program``): the meshes and floor maps once, the variant's program with the
    settings when the variant changes, then every size that changed (storage images and explicit targets); else the
    settings."""
    from rendering.quick.visualizer import native_route

    settings = base.settings_at(entry, dpr)
    variant = _variant_key(entry)
    held = _HELD.get(id(mode))
    if first or held is None or held[0] != variant:
        built = program(variant)
        if held is None or held[1] != _floor_key(entry):
            _key, send = native_route.waveform_resources(_FloorSnapshot(_floor_key(entry)))
            send(mode)
        unread = {"unread": built["unread"]} if built.get("unread") else {}
        mode.program(built["passes"], settings, targets=built["targets"], streams=built["streams"],
                     images=built["images"], **unread)
        images = {image.name for image in built["images"]}
        held = (variant, _floor_key(entry), {}, images)
    else:
        mode.settings(settings)
    sizes = _sizes_at(entry, dpr)
    for name, size in sizes.items():
        if held[2].get(name) != size:
            (mode.image_size if name in held[3] else mode.target_size)(name, size)
    _HELD[id(mode)] = (held[0], held[1], sizes, held[3])


class _FloorSnapshot:
    """The snapshot shape ``waveform_resources`` reads (the floor's three map paths)."""

    def __init__(self, paths) -> None:
        from types import SimpleNamespace

        albedo, roughness, height = paths
        floor = SimpleNamespace(albedo=albedo, roughness=roughness, height=height)
        self.logical = SimpleNamespace(mode_state=SimpleNamespace(scene=SimpleNamespace(floor=floor)))


class Scene(base.Scene):
    """The generic scene, which waits for the floor maps after a new program (their upload, a job on Vulkan)."""

    def __init__(self, core, engine, host) -> None:
        super().__init__(core, engine, host)
        self.waiting = True

    def place(self, entry: dict, dpr: float, stream=None, margins=None) -> dict:
        held = _HELD.get(id(self.mode))
        if held is not None and held[0] != _variant_key(entry):
            self.waiting = True
        return super().place(entry, dpr, stream, margins)

    def read(self, card: dict):
        if self.waiting:
            for _ in range(TEXTURE_WAIT_FRAMES):
                state = self.mode.state()
                if (int(state.get("textures_resident") or 0) >= FLOOR_TEXTURES
                        and not (state.get("texture_jobs") or {}).get("pending")):
                    break
                self.mode.update()
                self.host.frames(1)
            self.mode.update()
            self.waiting = False
        return super().read(card)

    def close(self, app) -> None:
        _HELD.pop(id(self.mode), None)
        super().close(app)


def configure_from_settings(settings: dict) -> None:
    """Nothing to configure: the program is the recipe's backdrop's (``_defaults``)."""


def control_record(record: bytes) -> bytes:
    """The record controls: the ribbon's camera matrix scaled, or the bloom strength 0."""
    out = bytearray(record)
    if base.CONTROL == "mvp_nudged":
        offset = _field("ribbon_u_mvp").offset
        struct.pack_into("<d", out, offset, struct.unpack_from("<d", out, offset)[0] * 1.05)
    elif base.CONTROL == "bloom_dropped":
        struct.pack_into("<d", out, _field("u_bloom_strength").offset, 0.0)
    return bytes(out)


def item_settings_change(settings: dict) -> dict:
    """Rule (g)'s Settings change: the floor drawn at a quarter of its viewport (a card-decided member)."""
    width, height = (float(v) for v in settings["floor_u_viewport"])
    return dict(settings, floor_u_viewport=[width * 0.25, height * 0.25])


ITEM_RECORD_FIELD = "ribbon_u_mvp"


def item_reshaped(record: bytes) -> bytes:
    """Rule (g)'s record change: the ribbons' camera matrix scaled (its first element)."""
    out = bytearray(record)
    offset = _field(ITEM_RECORD_FIELD).offset
    struct.pack_into("<d", out, offset, struct.unpack_from("<d", out, offset)[0] * 1.25)
    return bytes(out)


# --------------------------------------------------------------------------------------------------------- the child

_child = base.child


def child(args) -> dict:
    _OUT["dir"] = args.out_dir
    base.use_mode(SLOT_BYTES=_slot_bytes())
    return _child(args)


base.use_mode(MODE_ID=MODE_ID, _schema=_schema, _passes=_passes, Scene=Scene,
              program_item=program_item, control_record=control_record, item_settings_change=item_settings_change,
              ITEM_RECORD_FIELD=ITEM_RECORD_FIELD, item_reshaped=item_reshaped, VULKAN_RULE_B=VULKAN_RULE_B,
              SCRIPT=Path(__file__).resolve(), EVIDENCE_TOPIC="n5_4_waveform", DEFAULT_LABEL="n54_waveform",
              CONTROLS=CONTROLS, child=child)
api_verdict = base.api_verdict


def owner(argv: list[str]) -> int:
    """``owner_render_parity.py`` with the route drawing Waveform; every argument passed through (``--native --mode
    waveform_ribbon`` added)."""
    from tools.visualizer_replay import owner_render_parity as parity

    return parity.main(["--native", "--mode", MODE_ID, *argv])


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["owner"]:
        return owner(argv[1:])
    return base.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
