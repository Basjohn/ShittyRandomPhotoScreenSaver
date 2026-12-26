"""Layer L of the fast long-clip proof (``Docs/Guides/Native_Parity_And_Timing_Proof.md``, section 1): per input, what
the native path receives, digested and judged against the stored reactivity baselines. CPU only, nothing is drawn.

    python tools/visualizer_replay/native_record_identity.py --mode bubble --recording <take> --layers L --store compare
        --out .artifacts/evidence/native_core/fast_proof/<YYYYMMDD>_<label>/
    python tools/visualizer_replay/native_record_identity.py --mode bubble --recording <take> --seconds 60
        --out <evidence dir> [--variant a|b] [--deliveries <folder>] [--control ulp@<input> | drop@<input>]

``--stored`` selects the full stored material and is an explicit end-of-pass gate, not an iteration default.

One production owner (``owner_worker_gate.identity_run``, in process, the parity script of ``owner_render_parity``) is
ticked once over the take. The native path is the product's own ``NativeVisualizerRoute``, attached to the owner's own
unshown ``VisualizerRenderItem`` as ``QuickSceneController`` attaches it, so every take, record, settings change and
card is the route's. Its core is a recording stand-in (no GPU): what reaches the core is the payload the route
publishes (the core admits it by the slot flags, ``native/core/src/stream_source.cpp``'s rule), the settings and card
it delivers and the target sizes it sends.

Per input, ``NativeDigests`` digests the record the core holds, the settings JSON it is given, the card with the target
sizes and the program variant, every pass's block the native module packs (GPU-free ``mode_blocks`` /
``spectrum_block``, the core's own packer) and the geometry arena's writes. ``--store compare`` judges them byte for
byte against the stored baselines (``reactivity_store``), stopping at the first input that differs; ``--store capture``
stores them (a lead decision, ``--reason``). The per-input comparison against the Python renderer's own draw, and its
cached reference, went with the Python renderer (the one renderer): the stored baselines are the reference.

Outside L (declared per mode, ``positional``): members that place the draw in its window or target. They are layer P's
(``--layers P``: the run's delivery stream played by ``native_stream_player.py``).

Standing controls (``--control``, ``tests/test_native_record_identity.py``): ``ulp`` (a record field one f64 ulp up),
``drop`` (a frame never reaching the core), ``setting`` (a delivered setting raised by 0.25) and ``block`` (a packed
native block member raised by 1.0), each at one input, each caught there by a compare against the unperturbed run.

Output (``--out``): ``native_record_identity.json`` (the inputs per half, digested drawn or undrawn), rewritten every
``PROGRESS_EVERY`` inputs, and ``progress.jsonl`` (a count line every ``PROGRESS_EVERY`` inputs), so a killed run keeps
what it had; with ``--store``, ``reactivity_baselines.json``. Exit 0 when every input of the shown span was digested
(with ``--store compare``: and every run is the store's), else 1.

A new mode adds itself to ``MODES`` (``LMode``): its passes' block layouts, its positional members and its ulp field.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import struct
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths  # noqa: E402

#: Inputs between two progress writes (the report rewritten, a count line appended).
PROGRESS_EVERY = 250
REPORT_NAME = "native_record_identity.json"
PROGRESS_NAME = "progress.jsonl"


# ------------------------------------------------------------------------------------------------ the declarations

@dataclass(frozen=True)
class LMode:
    """One native mode's layer L declaration.

    ``layouts``: () -> {pass name: its block layout} (where the block control finds a member). ``positional``: members
    and settings that place the draw in its window or target, with the reason (layer P's; the controls leave them
    alone). ``ulp_field``: the record field the one-ulp control perturbs (its first element). ``drawn``: (decoded native
    record) -> whether the native program draws any pass this frame (None: whenever shown). ``register``: () -> a
    context manager registering a mode the product's route does not draw yet, for the run only."""
    mode_id: str
    layouts: Callable[[], dict]
    positional: dict[str, str] = field(default_factory=dict)
    ulp_field: str = ""
    drawn: Callable[[dict], bool] | None = None
    register: Callable[[], Any] | None = None


_WINDOW = "places the draw in its window or target (layer P's pixels)"


def _spectrum_layouts() -> dict:
    from rendering.quick.visualizer.implementations.spectrum import SPECTRUM_BLOCK

    return {"spectrum": SPECTRUM_BLOCK}


def _devcurve_layouts() -> dict:
    from rendering.quick.visualizer.implementations.devcurve import DEVCURVE_BLOCK

    return {"devcurve": DEVCURVE_BLOCK}


def _bubble_layouts() -> dict:
    from rendering.quick.visualizer.implementations.bubble import (
        BUBBLE_AMBIENT_MASK_BLOCK, BUBBLE_AMBIENT_POINT_BLOCK, BUBBLE_BLOCK,
    )

    return {"bubble": BUBBLE_BLOCK, "bubble_ambient_points": BUBBLE_AMBIENT_POINT_BLOCK,
            "bubble_ambient_mask": BUBBLE_AMBIENT_MASK_BLOCK}


def _oscilloscope_layouts() -> dict:
    from rendering.quick.visualizer.implementations.oscilloscope import OSC_BEAM_BLOCK, OSC_GRATICULE_BLOCK

    return {"oscilloscope_graticule": OSC_GRATICULE_BLOCK, "oscilloscope_beam": OSC_BEAM_BLOCK}


@contextlib.contextmanager
def _oscilloscope_registered():
    """The route draws the Oscilloscope for this run only (``oscilloscope_check.owner``'s registration)."""
    from rendering.quick.visualizer import native_route as route

    saved = (route.GENERIC_MODE_SETTINGS, route.NATIVE_MODE_IDS)
    route.GENERIC_MODE_SETTINGS = {**saved[0], "oscilloscope": route.OSCILLOSCOPE_SETTINGS}
    route.NATIVE_MODE_IDS = saved[1] | {"oscilloscope"}
    try:
        yield
    finally:
        route.GENERIC_MODE_SETTINGS, route.NATIVE_MODE_IDS = saved


#: Waveform's native passes by their pack's layout (``PYTHON_PACK_ORDER``; the light draw packs as
#: ``ribbon``), and its stream rings' labels by the record's stream.
_WAVEFORM_PACKS = {"ribbon_light": "ribbon"}
def _waveform_layouts() -> dict:
    from rendering.quick.visualizer.implementations.waveform_ribbon import PYTHON_PACK_ORDER, pass_layout

    names = [{"ribbon": "ribbon_light"}.get(name, name) for name in PYTHON_PACK_ORDER]
    return {name: pass_layout(_WAVEFORM_PACKS.get(name, name)) for name in names}


#: Extruded Bubble's native passes by the Python program they draw (``extruded_bubble_values``): a program bound more
#: than once a frame takes its passes' names in bind order (the cube's faces, the blur's two directions).
def _eb_pass_names() -> dict[str, tuple[str, ...]]:
    from rendering.native.extruded_bubble_shaders import PROGRAMS
    from rendering.native.extruded_bubble_values import BLUR_PASSES, FACE_PASSES, PROXY_PASSES

    names = {program: (program,) for program in PROGRAMS}
    names.update({"probe_backdrop": FACE_PASSES, "proxies": PROXY_PASSES, "blur": BLUR_PASSES})
    return names


def _eb_layouts() -> dict:
    from rendering.native.extruded_bubble_shaders import block_layout

    return {name: block_layout(program) for program, passes in _eb_pass_names().items() for name in passes}


def _es_layouts() -> dict:
    """Every pass's block: the one program's, as the core packs it (``extruded_spectrum_shaders.native_block_layout``)."""
    from rendering.native.extruded_spectrum_shaders import PASSES, native_block_layout

    layout = native_block_layout()
    return {name: layout for name in PASSES}


def _sphere_layouts() -> dict:
    """Every draw pass's block: the one block of every pack, as the core packs it (``sphere_shaders``)."""
    from rendering.native.sphere_shaders import VERTEX_PACKS, native_block_layout

    layout = native_block_layout()
    return {name: layout for name in VERTEX_PACKS}


#: Neon Lake's passes with a block, by the Python program they draw (``shockwave_grid_shaders.PASSES``) and the shafts'
#: two gathers (``LightShafts.apply``; its downsample binds none).
def _neon_pass_names() -> tuple[str, ...]:
    from rendering.native.shockwave_grid_shaders import PASSES, pass_name

    return (*(pass_name(program, variant) for program, variants in PASSES.items() for variant in variants),
            "rays_wide", "rays_fine")


def _neon_native_layout(program: str, variant: str):
    """A Neon Lake pass's native block: the Python block without the flips (each pack's constants), a marks pass's
    with the core's target pixels after it (``shockwave_grid_shaders._MARKS_MEMBERS``)."""
    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.native.shockwave_grid_shaders import MARKS, pass_name
    from rendering.native.shockwave_grid_values import VARIANT_MEMBERS, block_layout

    layout = block_layout(program)
    fields = tuple(field for field in layout.fields if field[0] not in VARIANT_MEMBERS)
    if program == "basin" and variant in MARKS:
        fields += (("u_target_px", "vec2"),)
    return Scene3DBlockLayout.of(pass_name(program, variant), fields)


def _concrete_rain_layouts() -> dict:
    """Every pass's block, read from the text its pack is baked from (``concrete_rain_program.texts``): the members are
    declared there and nowhere else."""
    import re

    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.native.concrete_rain_program import texts

    layouts = {}
    for pack, text in texts().items():
        if "std140" not in text:
            continue                                        # a stage that reads only what the one before it hands over
        name, body = re.search(r"layout\(std140, binding = 0\) uniform (\w+) \{([^}]*)\}", text).groups()
        fields = tuple((member, kind + count) for kind, member, count in
                       re.findall(r"(\w+)\s+(\w+)\s*((?:\[\d+\])?)\s*;", body))
        layouts[pack.split(".")[0]] = Scene3DBlockLayout.of(name, fields)
    return layouts


def _neon_layouts() -> dict:
    from rendering.gl_programs.neon_growth_sites import NEON_GROWTH_BLOCK
    from rendering.gl_programs.neon_rays import NEON_RAYS_BLOCK
    from rendering.gl_programs.neon_shore import NEON_SHORE_BLOCK
    from rendering.gl_programs.neon_sky_map import NEON_SKY_MAP_BLOCK
    from rendering.native.shockwave_grid_shaders import PASSES, pass_name
    from rendering.gl_programs.scene3d_shafts import GATHER_BLOCK as _GATHER_BLOCK

    layouts = {pass_name(program, variant): _neon_native_layout(program, variant)
               for program, variants in PASSES.items() for variant in variants}
    layouts.update(rays_wide=_GATHER_BLOCK, rays_fine=NEON_RAYS_BLOCK)
    # The compute entries' blocks too: one without its members is digested whole, so a member added to it moved every
    # stored run (the sky map, 22 Dec).
    layouts.update(sky_map=NEON_SKY_MAP_BLOCK, growth_climb=NEON_GROWTH_BLOCK, growth_settle=NEON_GROWTH_BLOCK,
                   shore_level=NEON_SHORE_BLOCK, shore_edge=NEON_SHORE_BLOCK, shore_smooth=NEON_SHORE_BLOCK)
    return layouts


#: Neon Lake's coverage run's live edits, by seconds into the take (on the parity script's own inputs): a full-circle
#: orbit (6 s at turn rate 1.0, 2 degrees a step at 30 steps a second), the 3D Detail tier High to Balanced, a brush
#: stroke past the grid's far edge that grows it and paints one new cell (its overlay appears), and Water Reflection 0.
NEON_COVERAGE_AT = {"orbit": 5.0, "orbit_end": 11.0, "tier": 13.0, "stroke": 16.0, "reflection": 20.0}


def _neon_stroke(terrain) -> dict:
    """A Studio brush stroke just past the grid's far edge: the grid grown to fit it (``growth_cells``,
    ``grow_heightfield``), then one new cell at its far edge raised by 0.2 (the paint), so the grid is grown."""
    import numpy as np

    from rendering.gl_programs.heightfield import normalize_heightfield
    from rendering.gl_programs.neon_terrain_extent import grow_heightfield, growth_cells

    record = normalize_heightfield(terrain)
    cells = growth_cells(record, 0.5, 1.02, 0.03)
    if not cells or not any(cells):
        raise RuntimeError(f"the coverage stroke did not grow the grid ({cells})")
    grown = grow_heightfield(record, *cells)
    size = int(grown["size"])
    heights = np.asarray(grown["heights"], dtype=float).reshape(size, size).copy()
    heights[size - 1, size // 2] += 0.2
    return normalize_heightfield({**grown, "heights": heights.ravel().tolist()})


def neon_coverage_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script (``owner_render_parity.parity_script``, unchanged: it is in every P reference's key) with Neon
    Lake's coverage edits (``NEON_COVERAGE_AT``) inserted before the input at each time. The stroke paints the
    terrain the run's own activation resolves (the rig's Settings section with ``settings`` laid over it)."""
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    rig = gate.OwnerRig(mode, worker=False, settings=settings)
    terrain = gate.activation_inputs(rig.widgets, mode)["presentation_kwargs"]["shockwave_grid_terrain"]
    edits = {"orbit": ("orbit", (1.0, 0.0)), "orbit_end": ("orbit", None),
             "tier": ("present", {"scene3d_detail": "Balanced"}),
             "stroke": ("present", {"shockwave_grid_terrain": _neon_stroke(terrain)}),
             "reflection": ("present", {"shockwave_grid_water_reflection": 0.0})}
    return _with_edits(parity.parity_script(clip_frames, mode), NEON_COVERAGE_AT, edits)


def _with_edits(script: list, at: dict, edits: dict) -> list:
    """``script`` with each of ``edits`` (name -> step) inserted before the first input at or past its time in ``at``
    (name -> seconds from the take's first input). Refused when the take ends before an edit's time."""
    pending = sorted(at.items(), key=lambda item: item[1])
    start = next(value for kind, value in script if kind == "input").timestamp_us
    out: list = []
    for kind, value in script:
        if kind == "input":
            while pending and (value.timestamp_us - start) / 1e6 >= pending[0][1]:
                out.append(edits[pending.pop(0)[0]])
        out.append((kind, value))
    if pending:
        raise ValueError(f"the take is too short for the coverage edits at {[t for _n, t in pending]} s")
    return out


def _neon_setting(kind: str, value):
    """A held block value in the route's settings form (``shockwave_grid_values._plain``): numbers by the member's type,
    an array (std140 bytes or flat) as its flat numbers."""
    import numpy as np

    from rendering.native.shockwave_grid_values import _NUMBERS, _plain, member_type

    base, count = member_type(kind)
    width = _NUMBERS[base]
    integer = base in ("int", "uint", "bool")
    if value is None:
        value = 0 if integer else 0.0
        value = value if width * count == 1 else (value,) * (width * count)
    if "[" in kind:
        if isinstance(value, (bytes, bytearray)):
            value = np.frombuffer(bytes(value), dtype="<f4").reshape(count, 4)[:, :width].reshape(-1).tolist()
        flat = [v for item in value for v in (item if isinstance(item, (tuple, list)) else (item,))]
        value = tuple(float(v) for v in flat)
    elif width > 1:
        value = tuple(int(v) if integer else float(v) for v in value)
    else:
        value = int(value) if integer else float(value)
    return _plain(value)


MODES: dict[str, LMode] = {
    "spectrum": LMode(
        "spectrum", _spectrum_layouts,
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW, "u_item_from_frag": _WINDOW,
                    "u_item_from_frag_x": _WINDOW, "u_item_from_frag_y": _WINDOW,
                    "u_window_from_target_x": _WINDOW, "u_window_from_target_y": _WINDOW},
        ulp_field="bars"),
    "devcurve": LMode(
        "devcurve", _devcurve_layouts, positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW},
        ulp_field="u_devcurve_curve_bass"),
    "bubble": LMode(
        "bubble", _bubble_layouts, positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW}, ulp_field="u_bubbles_pos"),
    # The graticule's pass draws only when it shows; the scene target, bloom and composite are the core's own steps
    # (layer P's pixels).
    "oscilloscope": LMode(
        "oscilloscope", _oscilloscope_layouts, positional={"uMatrix": _WINDOW}, ulp_field="u_widen",
        drawn=lambda record: int(record["osc_segments"]) > 0, register=_oscilloscope_registered),
    # Every pass of the one program (its stages' passes draw nothing while off); its scene targets, bloom and composite
    # are the core's own steps (layer P's pixels).
    "waveform_ribbon": LMode(
        "waveform_ribbon", _waveform_layouts,
        positional={"u_target_px": "the core's target pixels: the scene's placement in its bucket (layer P)"},
        ulp_field="ribbon_u_mvp"),
    # Every drawn pass of the one program (``extruded_bubble_program``); its drift entries, probe prefilter, capture,
    # resolve, defocus, bloom and composite are the core's own steps (layer P's pixels).
    "extruded_bubble": LMode(
        "extruded_bubble", _eb_layouts,
        positional={"u_target_px": "the core's target pixels: the pass's placement in its target (layer P)"},
        ulp_field="backdrop_u_time"),
    # The bars' passes of the one program (``extruded_spectrum_program``: one bar pass by the fill, the reflection,
    # the ghost). The box mesh, the wallpaper textures, the scene target and the composite are layer P's.
    "extruded_spectrum": LMode(
        "extruded_spectrum", _es_layouts,
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW, "u_window_from_target_x": _WINDOW,
                    "u_window_from_target_y": _WINDOW, "bars_u_backdrop_map": _WINDOW},
        ulp_field="bars_u_hue_shift", drawn=lambda record: int(record["drawn"]) > 0),
    # Every pass with a block (the sky's three, the basin's five, the skyline, the shafts' two gathers). Its scene
    # target, shafts downsample, bloom and composite are the core's own steps (layer P's pixels).
    "shockwave_grid": LMode(
        "shockwave_grid", _neon_layouts,
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW,
                    "uLight": "the light in the scene target's uv (its allocation): layer P",
                    "rays_u_light": "the light in the scene target's uv (its allocation): layer P",
                    "uOutlineLiftNdc": "two pixels of the drawn target's clip: layer P",
                    "skyline_u_outline_lift_ndc": "two pixels of the drawn target's clip: layer P",
                    "uPointPx": "the marks' device pixels by the item transform's scale: layer P",
                    "basin_u_point_px": "the marks' device pixels by the item transform's scale: layer P"},
        ulp_field="basin_u_time", drawn=lambda record: int(record["drawn"]) > 0),
    # Every draw of the one block (``sphere_program``: the shadow's soft layer, the shadow, the hero, each with its
    # outtake draw). The voxel mesh, the wallpaper textures, the scene target and the composite are layer P's.
    "sphere": LMode(
        "sphere", _sphere_layouts,
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW,
                    "u_window_from_target_x": _WINDOW, "u_window_from_target_y": _WINDOW,
                    "sphere_u_backdrop_map": _WINDOW},
        ulp_field="sphere_u_rotation_phase", drawn=lambda record: int(record["drawn"]) > 0),
    # Its kept images, samplers, bloom and composite are layer P's; what is marched is in the record itself.
    "concrete_rain": LMode(
        "concrete_rain", _concrete_rain_layouts, positional={"uMatrix": _WINDOW, "u_resolution": _WINDOW},
        ulp_field="u_water"),
}


# ------------------------------------------------------------------------------------------- scripted runs

#: When a scripted wallpaper change lands, in seconds from the take's first input: after the parity script's pause
#: (1.5-2.5 s), park (3-3.5 s) and the first photograph's fade-in (2 s from its arrival), before the shipped 5.5 s
#: slice's mode switch (4.19 s).
WALLPAPER_AT = 3.6


def with_wallpaper_change(script: list, mode: str, at_s: float | None = None) -> list:
    """``script`` with the wallpaper changed to the rig's second photograph (``OwnerRig.reflect(2)``) before the first
    input at or after ``at_s`` seconds (``WALLPAPER_AT`` when None: read here, not bound as a default, so the scripted
    run's digest names it): Mirror Faces crossfades from the first. Refused for a mode that reflects no photograph, and
    for a change that would land at or after the mode switch (nothing of the mode shows it)."""
    from tools.visualizer_replay import owner_worker_gate as gate

    at_s = WALLPAPER_AT if at_s is None else float(at_s)
    if mode not in gate.REFLECTING_MODES:
        raise ValueError(f"{mode} reflects no photograph: a wallpaper change shows nothing")
    switch = next(i for i, (kind, _v) in enumerate(script) if kind == "mode")
    inputs = [(i, value) for i, (kind, value) in enumerate(script) if kind == "input"]
    t0 = inputs[0][1].timestamp_us
    at = next((i for i, value in inputs if (value.timestamp_us - t0) / 1e6 >= at_s), None)
    if at is None or at >= switch:
        raise ValueError(f"a wallpaper change at {at_s:g} s lands at or after the mode switch: nothing shows it")
    return script[:at] + [("reflect", 2)] + script[at:]


def wallpaper_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script with one wallpaper change (``with_wallpaper_change``)."""
    from tools.visualizer_replay import owner_render_parity as parity

    return with_wallpaper_change(parity.parity_script(clip_frames, mode), mode)


#: Extruded Spectrum's coverage run's live edits, by seconds into the take (on the parity script's own inputs, Mirror
#: Faces on from its first input): a wallpaper change (Mirror Faces crossfades), translucent bars (fill alpha 0.5:
#: ``bars_translucent``), edges only (fill alpha 0), nothing showing (no fill, no border: nothing drawn), the bars back,
#: then the turn and tilt at one extreme and the other.
ES_COVERAGE_AT = {"wallpaper": 4.0, "translucent": 8.0, "edges": 11.0, "nothing": 14.0, "back": 16.0,
                  "extreme": 18.0, "other_extreme": 22.0}


def es_coverage_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script (unchanged: it is in every P reference's key) with Extruded Spectrum's coverage edits
    (``ES_COVERAGE_AT``), each a live Settings edit of the presentation (``present``) or the rig's second photograph
    (``reflect``). The fill keeps the run's own colour (the rig's Settings with ``settings`` over it), its alpha moved."""
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    rig = gate.OwnerRig(mode, worker=False, settings=settings)
    kwargs = gate.activation_inputs(rig.widgets, mode)["presentation_kwargs"]
    fill = [int(v) for v in kwargs["bar_fill_color"]][:3]
    border = float(kwargs.get("bar_border_opacity", 1.0))
    edits = {"wallpaper": ("reflect", 2),
             "translucent": ("present", {"bar_fill_color": [*fill, 128]}),
             "edges": ("present", {"bar_fill_color": [*fill, 0]}),
             "nothing": ("present", {"bar_border_opacity": 0.0}),
             "back": ("present", {"bar_fill_color": [*fill, 255], "bar_border_opacity": border}),
             "extreme": ("present", {"extruded_spectrum_turn": -1.0, "extruded_spectrum_tilt": 1.0}),
             "other_extreme": ("present", {"extruded_spectrum_turn": 1.0, "extruded_spectrum_tilt": 0.0})}
    return _with_edits(parity.parity_script(clip_frames, mode), ES_COVERAGE_AT, edits)


#: Sphere's coverage run's live edits, by seconds into the take (on the parity script's own inputs, Mirror Cubes on from
#: its first input): a wallpaper change (Mirror Cubes crossfades), the hard shadow (Shadow Softness 0: no soft layer),
#: the shadow off (the hero alone), the shadow back, the turn and tilt at one extreme and the other, then Scene Overflow
#: off at that extreme. Shadow Softness, Drop Shadow and Scene Overflow are logical controls, so they are Settings
#: edits (``settings``: the same-mode re-activation); the wallpaper and the view are presentation edits.
SPHERE_COVERAGE_AT = {"wallpaper": 4.0, "hard": 7.0, "shadow_off": 10.0, "back": 13.0, "extreme": 15.0,
                      "other_extreme": 19.0, "overflow_off": 23.0}


def sphere_coverage_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script (unchanged: it is in every P reference's key) with Sphere's coverage edits
    (``SPHERE_COVERAGE_AT``). The shadow comes back with the run's own softness (``settings``, the base run's)."""
    from tools.visualizer_replay import owner_render_parity as parity

    edits = {"wallpaper": ("reflect", 2),
             "hard": ("settings", {"sphere_shadow_softness": 0.0}),
             "shadow_off": ("settings", {"sphere_shadow_enabled": False}),
             "back": ("settings", {"sphere_shadow_enabled": True,
                                   "sphere_shadow_softness": float(settings["sphere_shadow_softness"])}),
             "extreme": ("present", {"sphere_turn": -1.0, "sphere_tilt": 1.0}),
             "other_extreme": ("present", {"sphere_turn": 1.0, "sphere_tilt": 0.0}),
             "overflow_off": ("settings", {"sphere_allow_overflow": False})}
    return _with_edits(parity.parity_script(clip_frames, mode), SPHERE_COVERAGE_AT, edits)


def sphere_hard_shadow_script(clip_frames, mode: str, settings: dict) -> list:
    """Sphere's third program variant for a whole take: the parity script with Shadow Softness 0 from its first input
    (the shadow drawn without its soft layer; variant a draws every layer, variant b the hero alone)."""
    from tools.visualizer_replay import owner_render_parity as parity

    return _with_edits(parity.parity_script(clip_frames, mode), {"hard": 0.0},
                       {"hard": ("settings", {"sphere_shadow_softness": 0.0})})


#: Runs of a mode that change its script, not its Settings (a run name of their own, never ``parity_script``: it is
#: hashed into every P reference's key): run key -> (clip frames, mode, settings) -> script. Their Settings are the
#: base run's (variant a).
SCRIPTED_RUNS: dict[str, dict[str, Callable[..., list]]] = {
    "shockwave_grid": {":coverage": neon_coverage_script},
    "extruded_spectrum": {":wallpaper": wallpaper_script, ":coverage": es_coverage_script},
    "sphere": {":coverage": sphere_coverage_script, ":hard_shadow": sphere_hard_shadow_script},
}


# ------------------------------------------------------------------------------------------- the recording GL

# ---------------------------------------------------------------------------------------- the native stand-in

class _Composite:
    def __init__(self) -> None:
        self.visible = False

    def set(self, **kwargs) -> None:
        if "visible" in kwargs:
            self.visible = bool(kwargs["visible"])

    def place(self, geometry, origin, *, visible=True, fade_ms=0) -> None:
        self.visible = bool(visible)

    def update(self) -> None:
        pass

    def destroy(self) -> None:
        pass

    def content_status(self):
        return None

    def label(self, label) -> None:
        pass


class _Item:
    """What a native item was handed (the route's deliveries): its settings, card, target sizes and program."""

    def __init__(self, resource_sink=None, resource_owner=1) -> None:
        self.composite = _Composite()
        self.resource_sink = resource_sink
        self.resource_owner = resource_owner
        self.settings_values: dict | None = None
        self.card_values: dict | None = None
        self.sizes: dict = {}
        self.program_args: Any = None
        self.program_epoch = 0
        self.resources: dict = {}                            # meshes and textures sent, counted by name

    # Spectrum's item
    def program(self, *args, **kwargs) -> None:
        self.program_epoch += 1
        self.program_args = (args, kwargs)
        if len(args) >= 2:                                   # a generic program carries the first settings
            self.settings_values = dict(args[1])
            for target in kwargs.get("targets") or ():
                if getattr(target, "size", None) is not None:
                    self.sizes[target.name] = tuple(int(v) for v in target.size)

    def bind(self, *args, **kwargs) -> None:
        pass

    def unbind(self) -> None:
        pass

    def present_raw(self, card) -> None:
        self.card_values = dict(card)

    def card(self, card) -> None:
        self.card_values = dict(card)

    def settings(self, values) -> None:
        self.settings_values = dict(values)

    def target_size(self, name, size) -> None:
        self.sizes[name] = tuple(int(v) for v in size)

    def image_size(self, name, size) -> None:
        self.sizes[name] = tuple(int(v) for v in size)

    def mesh(self, name, vertices, layout, **kwargs) -> None:
        if self.resource_sink is not None:
            from tools.visualizer_replay.native_stream_resources import mesh

            self.resource_sink(mesh(self.resource_owner, name, vertices, layout, **kwargs))
        self.resources[f"mesh:{name}"] = self.resources.get(f"mesh:{name}", 0) + 1

    def texture(self, name, pixels, size, **kwargs) -> None:
        if self.resource_sink is not None:
            from tools.visualizer_replay.native_stream_resources import texture

            self.resource_sink(texture(self.resource_owner, name, pixels, size, **kwargs))
        self.resources[f"texture:{name}"] = self.resources.get(f"texture:{name}", 0) + 1

    # Checkpoint audit 13 F3: the route removes another mode's meshes and textures at a program change.
    def remove_mesh(self, name) -> None:
        if self.resource_sink is not None:
            self.resource_sink({"op": "remove_mesh", "owner": self.resource_owner, "name": str(name)})
        self.removed = getattr(self, "removed", []) + [f"mesh:{name}"]

    def remove_texture(self, name) -> None:
        if self.resource_sink is not None:
            self.resource_sink({"op": "remove_texture", "owner": self.resource_owner, "name": str(name)})
        self.removed = getattr(self, "removed", []) + [f"texture:{name}"]

    def on_textures_lost(self, _callback) -> None:
        pass

    def geometry_arena(self, name) -> None:              # N5.6 (D3): the stream's arena, told by its schema
        self.arena = str(name)

    def drop_retained_frame(self) -> None:
        pass

    def update(self) -> None:
        pass


class _Core:
    def __init__(self, resource_sink=None) -> None:
        self.items: list[_Item] = []
        self.resource_sink = resource_sink

    def _make(self, _host):
        item = _Item(self.resource_sink, len(self.items) + 1)
        self.items.append(item)
        return item

    spectrum = _make
    mode = _make


def _route_class():
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    class Route(NativeVisualizerRoute):
        """The product's route; only the window's metrics are given (no window exists) and its edges observed."""

        metrics: tuple = ((1920.0, 1080.0), (1920, 1080))
        observer: Any = None

        def _window_metrics(self, presentation, mode_id="spectrum"):
            return self.metrics

        def bind(self, identity):
            super().bind(identity)
            writer = self._writer
            publish = writer.publish

            def recording(payload, **kwargs):
                self._last_publication = (bytes(payload), int(kwargs.get("flags", 0)))
                return publish(payload, **kwargs)

            writer.publish = recording
            self.observer.bound(identity)

        def unbind(self):
            was = self._identity
            super().unbind()
            if was is not None and self.observer is not None:
                self.observer.bound(None)

        def drop(self):
            super().drop()
            self.observer.dropped()

        def _sync(self, **kwargs):
            before = self.published
            result = super()._sync(**kwargs)
            if self.published > before:
                payload, flags = self._last_publication
                self.observer.published(self._snapshot, payload, flags)
            return result

    return Route


# ------------------------------------------------------------------------------------------------ comparisons

def _std140_sizes(layout) -> dict[str, tuple[int, int, str]]:
    """member -> (offset, bytes, glsl type) of a block layout."""
    from rendering.gl_programs.scene3d import _std140_type

    scalar = {"float": 4, "int": 4, "uint": 4, "bool": 4, "vec2": 8, "ivec2": 8, "uvec2": 8, "vec3": 12, "ivec3": 12,
              "uvec3": 12, "vec4": 16, "ivec4": 16, "uvec4": 16, "mat4": 64}
    members = {}
    for (name, glsl_type), offset in zip(layout.fields, layout.offsets):
        _element, count, _alignment, stride = _std140_type(glsl_type)
        members[name] = (offset, count * stride if "[" in glsl_type else scalar.get(glsl_type, 4), glsl_type)
    return members


#: The std140 types ``_std140_sizes`` sizes exactly (arrays are sized by their stride).
_STD140_SIZED = frozenset(("float", "int", "uint", "bool", "vec2", "ivec2", "uvec2", "vec3", "ivec3", "uvec3", "vec4",
                           "ivec4", "uvec4", "mat4"))


def _member_spans(members: dict, length: int) -> dict[str, tuple[int, int]]:
    """member -> (offset, bytes) of a packed block: the layout's size where it is exact, else (a type it does not size,
    such as ``mat3`` or a struct) every byte up to the next member or the block's end, so no member is under-hashed."""
    ordered = sorted((offset, name) for name, (offset, _size, _t) in members.items())
    ends = {name: (ordered[i + 1][0] if i + 1 < len(ordered) else length) for i, (_o, name) in enumerate(ordered)}
    return {name: (offset, size if ("[" in glsl or glsl in _STD140_SIZED) else max(ends[name] - offset, size))
            for name, (offset, size, glsl) in members.items()}


class NativeBlocks:
    """The core's GPU-free packed blocks, by pass, and each pass's block layout (``LMode.layouts``).

    Generic modes retain one prepared schema/program entry, replacing it when the complete variant/size key changes.
    Source facts are requested until its first successful input; changing values always reach the native packer.
    """

    def __init__(self, declaration: LMode, core: Any) -> None:
        from core.visualizer_engine.native_schema import schema_for_mode

        self.declaration = declaration
        self.core = core
        self.schema = schema_for_mode(declaration.mode_id)
        self.layouts = {name: _std140_sizes(layout) for name, layout in declaration.layouts().items()}
        self._program_cache: dict = {}
        self._prepared_key: Any = None
        self._prepared_entry: dict | None = None

    def native_blocks(self, record: bytes, settings: dict, card: dict, sizes: dict,
                      variant: Any = None, *, settings_json: str | None = None,
                      card_json: str | None = None) -> tuple[dict, dict]:
        """pass name -> block bytes (None: the pass draws nothing), and member -> source. ``variant``: the program
        variant the route built (``GENERIC_MODE_PROGRAM_VARIANTS``; None for a mode with one program)."""
        if self.core is None:
            return {}, {}
        mode = self.declaration.mode_id
        if mode == "spectrum":
            from rendering.native.program_values import mode_fragment_pack
            from rendering.quick.visualizer.implementations.spectrum import SPECTRUM_FRAME_MEMBERS

            pack = self._program_cache.setdefault("pack", mode_fragment_pack(mode))
            bare = {k: v for k, v in card.items() if k != "settings"}
            block, _facts = self.core.spectrum_block(record, bare, pack, settings)
            sources = {name: ("record" if name in SPECTRUM_FRAME_MEMBERS else
                              "settings" if name in settings else "core") for name in self.layouts["spectrum"]}
            return {"spectrum": None if block is None else bytes(block)}, sources
        from rendering.native.mode import ModePass, _card, _settings, program_json, schema_table_entry
        from rendering.native.program_values import mode_fragment_pack
        from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS, GENERIC_MODE_PROGRAMS

        key = (tuple(sorted((k, tuple(v)) for k, v in sizes.items())), variant)
        cached = self._prepared_entry if key == self._prepared_key else None
        if cached is None:
            if not all(callable(getattr(self.core.module, name, None))
                       for name in ("mode_blocks_prepare", "mode_blocks_prepared")):
                raise RuntimeError("Layer L generic packing requires the prepared diagnostic native API (ABI 54). "
                                   "Build/deploy the matching native module before replay.")
            variants = GENERIC_MODE_PROGRAM_VARIANTS.get(mode)
            build = GENERIC_MODE_PROGRAMS.get(mode)
            if variants is not None:
                program = variants[1](variant)            # the route's own builder for the variant it built
            elif build is None:
                program = {"passes": [ModePass(mode, mode_fragment_pack(mode), "alpha")], "targets": [], "streams": []}
            else:
                program = build(mode_fragment_pack(mode), dict(sizes))
            declared, packs = program_json(program["passes"], program["targets"], program["streams"],
                                           program.get("buffers", ()), images=program.get("images", ()),
                                           unread=program.get("unread", ()))
            table = json.dumps(dict(schema_table_entry(self.schema)))
            capsule = self.core.module.mode_blocks_prepare(table, declared, packs)
            if mode == "bubble":
                # Diagnostic member offsets must follow the same selected ambient stage as the program. The
                # stock shape stays canonical at None; the opt-in shader fills its formerly unused padding.
                from rendering.quick.visualizer.implementation_values import shader_block

                stage = "bubble_ambient_points_bright.frag" if variant is True else "bubble_ambient_points.frag"
                self.layouts["bubble_ambient_points"] = _std140_sizes(shader_block(stage, "BubbleAmbientPoints"))
            record_names = {field.name for field in self.schema.layout.fields}
            predicate_names = set()
            for ps in program["passes"]:
                geometry = getattr(ps, "geometry", None)
                counts = [getattr(geometry, "vertices", None), getattr(geometry, "instances", None)]
                counts += list(getattr(ps, "groups", None) or ())
                stream_name = getattr(geometry, "instance_from", None)
                counts += [s.used for s in program["streams"] if s.name == stream_name]
                predicate_names.update(name for name in counts if isinstance(name, str) and name in record_names)
                when = getattr(ps, "when", None)
                if when:
                    predicate_names.add(when)
            cached = {"program": program, "capsule": capsule, "sources": None,
                      "predicate_names": tuple(sorted(predicate_names))}
            self._prepared_key, self._prepared_entry = key, cached
        program = cached["program"]
        target = tuple(int(v) for v in card.get("target_size") or (1, 1))
        need_sources = cached["sources"] is None
        found, facts = self.core.module.mode_blocks_prepared(
            cached["capsule"], _settings(settings) if settings_json is None else settings_json, bytes(record),
            _card(card) if card_json is None else card_json, target, None, need_sources)
        facts = json.loads(facts) if need_sources else None
        # The diagnostic packer checks byte size, not the schema header. Preserve the reference decoder's head
        # check; generic reference decoders otherwise only unpack fields. Only draw predicates need those values.
        from core.visualizer_engine.native_schema import validate_record_head
        validate_record_head(record, self.schema)
        decoded = self.schema.layout.unpack(record, names=cached["predicate_names"])
        blocks, sources = {}, {} if need_sources else dict(cached["sources"])
        for index, (ps, block) in enumerate(zip(program["passes"], found)):
            geometry = getattr(ps, "geometry", None)
            stream_name = getattr(geometry, "instance_from", None) if geometry is not None else None
            drawn = True
            stream = next((s for s in program["streams"] if s.name == stream_name), None) if stream_name else None
            if stream is not None:                    # else a mesh's own instances (Neon Lake's marks): always drawn
                drawn = int(decoded.get(stream.used, 0)) > 0
            counts = [getattr(geometry, "vertices", None), getattr(geometry, "instances", None)]
            counts += list(getattr(ps, "groups", None) or ())     # a compute entry's groups
            for count in counts:
                if isinstance(count, str) and count != "mesh":
                    # A count the record or the settings carry: 0 draws (or dispatches) nothing.
                    value = decoded[count] if count in decoded else settings.get(count, 0)
                    drawn = drawn and int(value) > 0
            when = getattr(ps, "when", None)
            if when:
                drawn = drawn and int(decoded[when]) > 0      # ABI 42: a record u32 at 0 skips the pass
            blocks[ps.name] = bytes(block) if drawn else None
            if need_sources:
                for member, source in (facts["passes"][index].get("sources") or {}).items():
                    sources.setdefault(member, source)
        if need_sources:
            cached["sources"] = dict(sources)
        return blocks, sources


# ------------------------------------------------------------------------------------- the delivery stream

def _jsonable(value):
    """``value`` as plain JSON data (mappings, sequences and numpy scalars resolved; floats kept exactly)."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    item = getattr(value, "item", None)
    if callable(item) and not isinstance(value, (str, bytes)):
        return _jsonable(item())
    return value


def _record_writes(writer: Any, *sinks: Any) -> None:
    """Every write ``writer`` (a ``GeometryArenaWriter``) makes is recorded with each of ``sinks`` (a
    ``DeliveryStream``, ``NativeDigests``: their ``write``) as it is made."""
    write = writer._write

    def recording(index, number, key, payload):
        done = write(index, number, key, payload)
        if done:
            for sink in sinks:
                sink.write(index, number, key, payload)
        return done

    writer._write = recording


class FirstDifference(Exception):
    """A native-only run compared as it goes (``run(expect=...)``) reached an input whose digest is not the stored
    run's: the run stops there."""

    def __init__(self, index: int, column: str) -> None:
        super().__init__(f"input {index} differs from the stored run ({column})")
        self.index, self.column = index, column


class NativeDigests:
    """A native-only layer L run's columns (``reactivity_store``): per input, the digests of the record the core holds,
    the settings JSON it is given, the card with the target sizes and the program variant, every pass's packed block
    (program order, the module's GPU-free packer) and the geometry arena writes made for the input's frame. An input
    the native path does not draw holds zeros (its arena writes are still digested: the banks follow the take).

    The producer of ``reactivity_store``'s digest record (side ``native``). ``mode`` names the run's mode: Spectrum's
    card is its own program's (``spectrum_presentation``), digested as its JSON, not as a generic mode's card."""

    #: The columns digested by name (Fast_Reactivity_Baselines.md 11.2); geometry stays whole.
    NAMED = ("record", "settings", "card", "blocks")

    def __init__(self, mode: str = "", *, names: Any = None, legacy: bool = False) -> None:
        """``names``: None, the unnamed digests a capture stored before names is judged by; "collect" (a capture), every
        column digested by name over every name the run delivers, the names kept for ``entry``; or a stored run's
        ``names`` (a compare), digested over exactly those: a stored name the run lacks moves its column, a name the run
        adds is left out (``left_out``), so a feature added after the capture moves nothing. ``legacy``: with names,
        the unnamed digests too (a conversion judges the old capture by them). ``record_layout``/``block_layouts`` are
        set by the mirror (the schema's record fields; each pass's block members)."""
        from tools.visualizer_replay import reactivity_store

        self._store = reactivity_store
        self.mode = mode
        self.columns: dict[str, list[str]] = {name: [] for name in reactivity_store.L_COLUMNS}
        self._writes: list[bytes] = []
        self.arena = False
        self.named = names is not None
        self.collect = names == "collect"
        self.names: dict[str, set] = {c: (set() if self.collect or not self.named else set(names.get(c) or ()))
                                      for c in self.NAMED}
        self.left_out: dict[str, set] = {c: set() for c in self.NAMED}
        self.legacy = {name: [] for name in reactivity_store.L_COLUMNS} if (self.named and legacy) else None
        self.record_layout: Any = None
        self.block_layouts: dict = {}
        self._cache: dict = {}

    def write(self, family: int, bank: int, key: tuple, payload: bytes) -> None:
        self._writes.append(struct.pack("<ii", int(family), int(bank)) + json.dumps([int(v) for v in key]).encode()
                            + bytes(payload))

    def add(self, native: dict) -> None:
        digest, zero = self._store.digest, self._store.ZERO
        writes, self._writes = self._writes, []
        geometry = digest(*writes) if writes else zero
        if not self.named:
            self._add_unnamed(native, self.columns, geometry)
            return
        if self.legacy is not None:
            self._add_unnamed(native, self.legacy, geometry)
        if not native["drawn"]:
            for name in self.NAMED:
                self.columns[name].append(zero)
        else:
            for name, items in (("record", self._record_items(native)), ("settings", self._settings_items(native)),
                                ("card", self._card_items(native)), ("blocks", self._block_items(native))):
                self.columns[name].append(self._named(name, items))
        self.columns["geometry"].append(geometry)

    def _named(self, column: str, items: dict) -> str:
        """``items`` (name -> exact bytes or text) digested by name over the column's names, in name order."""
        allowed = self.names[column]
        if self.collect:
            allowed.update(items)
            chosen = sorted(items)
        else:
            chosen = sorted(n for n in items if n in allowed)
            if len(chosen) != len(items):
                self.left_out[column].update(n for n in items if n not in allowed)
        parts: list = []
        for name in chosen:
            parts += [name, items[name]]
        return self._store.digest(*parts)

    def _memo(self, slot: str, key: str, build) -> dict:
        """The items built last time when ``key`` (the value's exact encoded text, immutable) is equal: settings and
        cards rarely change per input."""
        cached = self._cache.get(slot)
        if cached is not None and cached[0] == key:
            return cached[1]
        items = build()
        self._cache[slot] = (key, items)
        return items

    @staticmethod
    def _value(value: Any) -> str:
        return json.dumps(_jsonable(value), separators=(",", ":"), sort_keys=True)

    #: The record's header (``NativeLayout``'s reserved names): its schema id and byte count move whenever a field is
    #: added, so they are never digested by name; the fields themselves carry the state.
    RECORD_HEADER = frozenset(("payload_schema", "record_bytes"))

    def _record_items(self, native: dict) -> dict:
        record = bytes(native["record"])
        if self.record_layout is None:
            return {"*": record}
        return {f.name: record[f.offset:f.offset + f.size] for f in self.record_layout.fields
                if f.name not in self.RECORD_HEADER}

    def _settings_items(self, native: dict) -> dict:
        settings = dict(native.get("settings") or {})
        key = self._value(settings)            # the items' own encoding, so equal text means equal items
        return self._memo("settings", key, lambda: {str(k): self._value(v) for k, v in settings.items()})

    def _card_items(self, native: dict) -> dict:
        """The card as it reaches the core (Spectrum: its own program's card, its settings aside), its sizes and each
        program variant part by position (parts are only ever appended)."""
        from rendering.native.mode import MODE_CARD_KEYS, MODE_CARD_ORIENTED_KEYS

        card = dict(native.get("card") or {})
        if self.mode == "spectrum":
            card = {k: v for k, v in card.items() if k != "settings"}
        elif card:
            card = {k: card[k] for k in MODE_CARD_KEYS + MODE_CARD_ORIENTED_KEYS if k in card}
        sizes = dict(native.get("sizes") or {})
        variant = native.get("variant")
        key = "\x00".join((self._value(card), self._value(sizes), self._value(variant)))

        def build() -> dict:
            items = {f"card:{k}": self._value(v) for k, v in card.items()}
            items.update({f"size:{k}": self._value(v) for k, v in sizes.items()})
            if isinstance(variant, (list, tuple)):
                items.update({f"variant:{i}": self._value(part) for i, part in enumerate(variant)})
            elif variant is not None:
                items["variant"] = self._value(variant)
            return items

        return self._memo("card", key, build)

    def _block_items(self, native: dict) -> dict:
        """Each pass's block by member (``pass.member``: the member's own bytes); a pass without a known layout whole;
        a pass that packs no block marked absent."""
        items: dict = {}
        for name, block in (native.get("blocks") or {}).items():
            if block is None:
                items[str(name)] = b"\x00"
                continue
            data = bytes(block)
            members = self.block_layouts.get(name)
            if not members:
                items[str(name)] = b"\x01" + data
                continue
            cached = self._cache.get(("block", name))
            if cached is not None and cached[0] == data:
                items.update(cached[1])
                continue
            mine = {f"{name}.{member}": data[offset:offset + size]
                    for member, (offset, size) in _member_spans(members, len(data)).items()}
            self._cache[("block", name)] = (data, mine)
            items.update(mine)
        return items

    def _add_unnamed(self, native: dict, columns: dict, geometry: str) -> None:
        """The digests a capture stored before names (format 1): each column over its whole packed value."""
        from rendering.native.mode import _card
        from rendering.native.program_values import settings_json

        digest, zero = self._store.digest, self._store.ZERO
        self_columns, self.columns = self.columns, columns
        try:
            self._add_unnamed_columns(native, digest, zero, settings_json, _card)
        finally:
            self.columns = self_columns
        columns["geometry"].append(geometry)

    def _add_unnamed_columns(self, native, digest, zero, settings_json, _card) -> None:
        if not native["drawn"]:
            for name in ("record", "settings", "card", "blocks"):
                self.columns[name].append(zero)
        else:
            self.columns["record"].append(digest(native["record"]))
            encoded_settings = native.get("settings_json")
            self.columns["settings"].append(digest(settings_json(native["settings"]) if encoded_settings is None
                                                   else encoded_settings))
            card = native.get("card") or {}
            sizes = json.dumps(_jsonable(native.get("sizes") or {}), sort_keys=True)
            if not card:
                text = ""
            elif self.mode == "spectrum":
                text = json.dumps(_jsonable({k: v for k, v in card.items() if k != "settings"}), sort_keys=True)
            else:
                text = native.get("card_json")
                if text is None:
                    text = _card(card)
            self.columns["card"].append(digest(text, sizes,
                                               json.dumps(_jsonable(native.get("variant")))))
            parts: list[bytes | str] = []
            for name, block in (native.get("blocks") or {}).items():
                parts += [name, b"\x00" if block is None else b"\x01" + bytes(block)]
            self.columns["blocks"].append(digest(*parts))

    def entry(self) -> dict:
        """The run's stored columns (hex); ``geometry`` only for a mode with an arena. A named run adds ``names`` (a
        capture: every name it digested; a compare: the stored ones) and ``left_out`` (names the run delivered that the
        capture does not hold); with ``legacy``, ``legacy_columns`` (the unnamed digests)."""
        names = [n for n in self._store.L_COLUMNS if n != "geometry" or self.arena]
        out = {"inputs": len(self.columns["record"]),
               "columns": {name: "".join(self.columns[name]) for name in names}}
        if self.named:
            out["names"] = {c: sorted(self.names[c]) for c in self.NAMED}
            out["left_out"] = {c: sorted(v) for c, v in self.left_out.items() if v}
        if self.legacy is not None:
            out["legacy_columns"] = {name: "".join(self.legacy[name]) for name in names}
        return out


# ------------------------------------------------------------------------------- module closures

#: Classes the closure never follows (none now: the judge it skipped went with the cached Python reference).
_JUDGE: tuple[str, ...] = ()
_PLAIN = (str, int, float, bool, type(None))


def _plain_view(value) -> str | None:
    """A module value as a stable text (sets sorted), or None for anything but plain data (a path, a declaration,
    a module): those are not what a digest is made of."""
    if isinstance(value, _PLAIN):
        return repr(value)
    if isinstance(value, (tuple, list)):
        items = [_plain_view(item) for item in value]
        return None if None in items else "[" + ", ".join(items) + "]"
    if isinstance(value, (set, frozenset)):
        items = [_plain_view(item) for item in value]
        return None if None in items else "{" + ", ".join(sorted(items)) + "}"
    if isinstance(value, dict):
        items = [(_plain_view(k), _plain_view(v)) for k, v in value.items()]
        return None if any(None in pair for pair in items) else "{" + ", ".join(f"{k}: {v}" for k, v in items) + "}"
    return None


def _module_closure(pieces) -> list[tuple[str, str]]:
    """Each piece's source and, transitively, this module's globals it names: a function or class by its source, plain
    data by its value (``_plain_view``: ``NEON_COVERAGE_AT``). Another module's objects are not
    followed (``owner_render_parity`` keys its scripted runs' references on it), nor ``_JUDGE``."""
    import inspect
    import types

    namespace = sys.modules[__name__].__dict__

    def codes_of(obj) -> list:
        if isinstance(obj, types.FunctionType):
            return [obj.__code__]
        found = []
        for member in vars(obj).values():
            member = getattr(member, "__func__", None) or getattr(member, "fget", None) or member
            if isinstance(member, types.FunctionType):
                found.append(member.__code__)
        return found

    def names_of(code) -> set[str]:
        found = set(code.co_names)
        for const in code.co_consts:
            if isinstance(const, types.CodeType):
                found |= names_of(const)
        return found

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    todo = [(piece.__qualname__ + (f"#{index}" if piece.__name__ == "<lambda>" else ""), piece)
            for index, piece in enumerate(pieces)]
    while todo:
        name, obj = todo.pop(0)
        if name in seen:
            continue
        seen.add(name)
        out.append((name, inspect.getsource(obj)))
        referenced: set[str] = set()
        for code in codes_of(obj):
            referenced |= names_of(code)
        for other in sorted(referenced - seen):
            value = namespace.get(other)
            if isinstance(value, (types.FunctionType, type)):
                if value.__module__ == __name__ and other not in _JUDGE:
                    todo.append((other, value))
            elif other in namespace:
                text = _plain_view(value)
                if text is not None:
                    seen.add(other)
                    out.append((other, text))
    return out


class DeliveryStream:
    """What the product's route delivered to the native core, input by input (fast-proof part 2 step 4b): the record
    the core holds, the settings, the card and the target sizes, each written when it changes, and whether the native
    side draws. ``deliveries.jsonl`` holds one line per input; ``records.bin`` the records, each stored once per change
    (the line names its offset). A native-only player (``native_stream_player.py``) replays it on either API.

    Format 2 (a mode with a geometry arena, Extruded Bubble's drift, N5.6 D3): the header names the arena's layout and
    its writer's key namespace (``arena``: families, bank bytes, namespace), and a line's ``geometry`` lists the arena
    writes made for that input's frame before its record (``[family, bank, key words, offset, size]``, the payload at
    ``offset`` in ``geometry.bin``). A window's first line holds every bank live then. Format 3 adds ordered actual
    mesh/texture/removal calls and their validated byte spans in ``resources.bin``, also on undrawn inputs; this does
    not alter L's digests or the independent arena format."""

    def __init__(self, folder: Path, mode: str, keep: tuple[int, int] | None = None,
                 arena: dict | None = None, presentation: dict | None = None,
                 capture: dict | None = None) -> None:
        """``keep``: only the inputs in ``[start, end)`` are written (a window run), the first with its whole state.
        ``arena``: the geometry arena's layout and writer namespace (format 2; ``write`` records each write)."""
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lines = (self.folder / "deliveries.jsonl").open("w", encoding="utf-8")
        self._records = (self.folder / "records.bin").open("wb")
        from tools.visualizer_replay.native_stream_resources import ResourceWriter, VERSION

        self.resources = ResourceWriter(self.folder)
        self._geometry = (self.folder / "geometry.bin").open("wb") if arena is not None else None
        self._writes: list[tuple[int, int, tuple, bytes]] = []
        self._banks: dict[tuple[int, int], tuple[tuple, bytes]] = {}     # every bank's live key and payload
        self._started = False
        self._last: dict = {}
        self._keep = keep
        header: dict = {"mode": mode, "format": 3, "keep": keep,
                        "resources": {"version": VERSION, "file": "resources.bin"}}
        if presentation is not None:
            header["presentation"] = dict(presentation)
        if capture is not None:
            header["capture"] = dict(capture)
        if arena is not None:
            header["arena"] = dict(arena)
        self._lines.write(json.dumps(header) + "\n")

    def write(self, family: int, bank: int, key: tuple, payload: bytes) -> None:
        """One arena write of the coming input's frame (``GeometryArenaWriter._write``'s arguments)."""
        entry = (int(family), int(bank), tuple(int(v) for v in key), bytes(payload))
        self._writes.append(entry)
        self._banks[entry[:2]] = entry[2:]

    def _geometry_line(self) -> list:
        writes, self._writes = self._writes, []
        if not self._started:
            self._started = True
            writes = [(family, bank, key, payload) for (family, bank), (key, payload) in sorted(self._banks.items())]
        out = []
        for family, bank, key, payload in writes:
            out.append([family, bank, list(key), self._geometry.tell(), len(payload)])
            self._geometry.write(payload)
        return out

    def add(self, index: int, native: dict) -> None:
        if self._keep is not None and not self._keep[0] <= index < self._keep[1]:
            self.resources.skip()
            self._writes = []                    # the banks still follow every write (a window's first line)
            return
        line: dict = {"input": index, "drawn": bool(native["drawn"])}
        operations = self.resources.line(True)
        if operations:
            line["resources"] = operations
        if native.get("programs") != self._last.get("programs"):
            line["programs"] = self._last["programs"] = dict(native.get("programs") or {})
        if self._geometry is not None:
            geometry = self._geometry_line()
            if geometry:
                line["geometry"] = geometry
        if native["drawn"]:
            line["resource_owner"] = native.get("resource_owner")
            record = native["record"]
            if record is not self._last.get("record_object") and record != self._last.get("record"):
                line["record"] = [self._records.tell(), len(record)]
                self._records.write(record)
                self._last["record"] = record
            self._last["record_object"] = record
            for key in ("settings", "card", "sizes"):
                value = json.loads(json.dumps(_jsonable(native.get(key) or {})))
                if value != self._last.get(key):
                    line[key] = value
                    self._last[key] = value
            if native.get("variant") != self._last.get("variant"):
                line["variant"] = self._last["variant"] = _jsonable(native.get("variant"))
        self._lines.write(json.dumps(line) + "\n")

    def close(self) -> None:
        self._lines.close()
        self._records.close()
        self.resources.close()
        if self._geometry is not None:
            self._geometry.close()


# --------------------------------------------------------------------------------------------- the mirror

class IdentityMirror:
    """``owner_worker_gate.identity_run``'s scene mirror for layer L: attaches the product's route to the owner's own
    item, and at each input digests what reached the core (``NativeDigests``); with ``expect`` (a stored run's
    columns) it stops at the first input that differs (``FirstDifference``)."""

    def __init__(self, declaration: LMode, core: Any, *, switch_input: int, out: Path | None,
                 controls: tuple[tuple[str, int], ...] = (), window: tuple[int, int] | None = None,
                 delivery_only: bool = False, virtual_display: Any = None, response_only: bool = False,
                 digest_names: Any = None, legacy_digests: bool = False) -> None:
        self.declaration = declaration
        self.delivery_only = delivery_only
        self.response_only = response_only
        self.response = None
        self.virtual_display = virtual_display
        self.blocks = None if delivery_only or response_only else NativeBlocks(declaration, core)
        self.digests = None if delivery_only or response_only else NativeDigests(
            declaration.mode_id, names=digest_names, legacy=legacy_digests)
        if self.digests is not None and self.blocks is not None:
            self.digests.record_layout = self.blocks.schema.layout
            self.digests.block_layouts = self.blocks.layouts
        self.captured_inputs = 0
        self.resource_failures = 0
        self.runtime: Any = None
        self.expect: dict | None = None
        self.window = window
        self.selected_drawn = 0
        self.switch_input = int(switch_input)
        self.out = out
        self.controls = dict((kind, at) for kind, at in controls)
        self.applied: dict[str, int] = {}
        self.route: Any = None
        self.item: Any = None
        self.index = 0
        self._core_record: bytes | None = None
        self.counts = {name: {"expected": 0, "compared": 0, "both_undrawn": 0}
                       for name in ("first", "second", "switch")}
        self.started = time.perf_counter()
        self.route_failures = 0
        self.publications = 0
        self.refused_by_core = 0
        #: ``DeliveryStream``: what reached the native core per input, kept for a native-only replay (step 4b).
        self.deliveries: DeliveryStream | None = None

    # ---------------------------------------------------------------------------------- the route's edges
    def bound(self, identity) -> None:
        self._core_record = None

    def dropped(self) -> None:
        self._core_record = None

    def published(self, snapshot, payload: bytes, flags: int) -> None:
        from core.visualizer_engine import packet_abi

        self.publications += 1
        # The core's admission (stream_source.cpp): a present frame, and a playing one only from its current source.
        admitted = bool(flags & packet_abi.FLAG_PRESENT_FRAME) and (
            not flags & packet_abi.FLAG_PLAYING or bool(flags & packet_abi.FLAG_SOURCE_CURRENT))
        if not admitted:
            self.refused_by_core += 1
            return
        record = payload
        at = self.controls.get("ulp")
        if at is not None and "ulp" not in self.applied and self.index >= at:
            record = self._perturbed(record)
            self.applied["ulp"] = self.index
        at = self.controls.get("drop")
        if at is not None and "drop" not in self.applied and self.index >= at:
            self.applied["drop"] = self.index             # the core never receives this frame
        else:
            self._core_record = record

    def _perturbed(self, record: bytes) -> bytes:
        from core.visualizer_engine.native_schema import schema_for_mode

        f = schema_for_mode(self.declaration.mode_id).layout.field(self.declaration.ulp_field)
        out = bytearray(record)
        value = struct.unpack_from("<d", out, f.offset)[0]
        struct.pack_into("<d", out, f.offset, math.nextafter(value, math.inf))
        return bytes(out)

    # --------------------------------------------------------------------------------- identity_run's mirror
    def attach(self, runtime: Any) -> None:
        from tools.visualizer_replay.owner_render_parity import DISPLAY

        from tools.visualizer_replay import owner_render_parity

        scene = runtime.scene_controller
        with owner_render_parity.product_route_withheld():   # the item takes the recording route, not the product's
            self.item = scene._ensure_visualizer_items()
        self.runtime = runtime
        dpr = (float(runtime.window.devicePixelRatio()) if self.virtual_display is None
               else self.virtual_display.dpr)

        owner_render_parity._PLACED["dpr"] = dpr          # a half-pixel placement's grid (card_placement)
        Route = _route_class()
        self.route = Route(_Core(None if self.deliveries is None else self._record_resource),
                           self.item.parentItem())
        self.route.metrics = (
            ((float(DISPLAY[0]), float(DISPLAY[1])), (round(DISPLAY[0] * dpr), round(DISPLAY[1] * dpr)))
            if self.virtual_display is None else self.virtual_display.metrics)
        self.route.observer = self
        self.item.attach_native_route(self.route)
        self.route.prepare()

    def _record_resource(self, operation):
        try:
            self.deliveries.resources.record(operation)
        except Exception:
            self.resource_failures += 1
            raise

    def frame(self, index: int) -> dict:
        """One input: what reached the core digested (``NativeDigests.add``)."""
        if self.delivery_only:
            return self._capture_frame(index)
        if self.response_only:
            self.index = index
            selected = self.window is None or self.window[0] <= index < self.window[1]
            if selected:
                native = self._native(pack_blocks=False)
                self.response.add(index, native)
                self.selected_drawn += int(native['drawn'])
            self.index = index + 1
            return {"input": index, "response_observed": selected}
        self.index = index
        selected = self.window is None or self.window[0] <= index < self.window[1]
        # The native packer is stateless. Warm the entire owner, but do not pack blocks that neither L nor P uses.
        skip_blocks = not selected and self.deliveries is None and not self.controls
        native = self._native(pack_blocks=False) if skip_blocks else self._native()
        if self.deliveries is not None:
            self.deliveries.add(index, native)
        if selected:
            self.selected_drawn += int(bool(native['drawn']))
            self.digests.add(native)
            if self.response is not None:
                self.response.add(index, native)
        else:
            # Arena writes are per-input, including during warm-up; never carry them into the window.
            self.digests._writes.clear()
        if selected and self.expect is not None:
            # A compare against a stored run stops at its first differing input (a fail needs no more frames).
            for name, stored in self.expect.items():
                offset = index if self.window is None else index - self.window[0]
                if offset >= len(stored) or self.digests.columns[name][-1] != stored[offset]:
                    raise FirstDifference(index, name)
        part = ("first" if index < self.switch_input // 2 else "second") if index < self.switch_input else "switch"
        counts = self.counts[part]
        counts["expected"] += 1
        counts["compared" if native["drawn"] else "both_undrawn"] += 1
        self.index = index + 1
        if (index + 1) % PROGRESS_EVERY == 0:
            self._progress({"inputs": index + 1, "counts": self.counts,
                            "elapsed_s": round(time.perf_counter() - self.started, 1)})
            self.write_report({"partial": True})
        return {"input": index, "identical": True}

    def _capture_frame(self, index: int) -> dict:
        """Actual expanded route delivery, including undrawn prefix; no L packer/serializers/digests."""
        if index != self.captured_inputs or self.deliveries is None:
            raise RuntimeError("delivery-only capture requires a contiguous input-zero stream")
        self.virtual_display.check(self.runtime)
        self.index = index
        native = self._native(pack_blocks=False)
        self.deliveries.add(index, native)
        self.captured_inputs += 1
        self.selected_drawn += int(bool(native["drawn"]))
        self.index = index + 1
        if self.captured_inputs % PROGRESS_EVERY == 0:
            self._progress(self.summary())
            self.write_report({"partial": True})
        return {"input": index, "captured": True, "drawn": bool(native["drawn"])}

    def _native(self, *, pack_blocks: bool = True) -> dict:
        route = self.route
        diagnostic = {} if self.deliveries is None or route is None else {
            "programs": {str(item.resource_owner): item.program_epoch for item in route._core.items}}
        mode = self.declaration.mode_id
        bound = route is not None and route.identity is not None and str(route.identity.mode_id) == mode
        content = route._content if bound else None
        item = getattr(content, "item", None)
        shown = bool(item is not None and item.composite.visible and route._placed is not None)
        if not (bound and shown and self._core_record is not None and item.settings_values is not None
                and item.card_values is not None):
            return {"drawn": False, **diagnostic}
        if self.declaration.drawn is not None and not self.declaration.drawn(
                self._decode_record(self._core_record)):
            return {"drawn": False, **diagnostic}         # shown, but the program draws no pass this frame
        settings, card = item.settings_values, item.card_values
        sizes = dict(getattr(content, "_sizes", None) or {})
        at = self.controls.get("setting")
        if at is not None and "setting" not in self.applied and self.index >= at:
            # The settings control: the first numeric delivered setting (by name) raised by 0.25 for this frame.
            name = next(n for n in sorted(settings) if isinstance(settings[n], (int, float))
                        and not isinstance(settings[n], bool) and n not in self.declaration.positional)
            settings = dict(settings, **{name: float(settings[name]) + 0.25})
            self.applied["setting"] = self.index
            self.applied["setting_name"] = name
        encoded = {}
        if pack_blocks and self.blocks.core is not None and mode != "spectrum":
            from rendering.native.mode import _card, _settings
            encoded = {"settings_json": _settings(settings), "card_json": _card(card)}
        blocks, sources = (self.blocks.native_blocks(self._core_record, settings, card, sizes,
                           getattr(content, "_program_variant", None), **encoded) if pack_blocks else ({}, {}))
        at = self.controls.get("block")
        if at is not None and "block" not in self.applied and self.index >= at and blocks:
            # The block control: one packed member of the first drawn pass with a float member raised by 1.0 for this
            # frame (u_dpr where the pass has it, as audit 9 ran it; else its first float member).
            def floats(name):
                return [m for m, (_o, _s, t) in self.blocks.layouts[name].items()
                        if t == "float" and m not in self.declaration.positional]

            pass_name = next(n for n, b in blocks.items() if b is not None and n in self.blocks.layouts
                             and ("u_dpr" in self.blocks.layouts[n] or floats(n)))
            members = self.blocks.layouts[pass_name]
            member = "u_dpr" if "u_dpr" in members else floats(pass_name)[0]
            offset = members[member][0]
            data = bytearray(blocks[pass_name])
            struct.pack_into("<f", data, offset, struct.unpack_from("<f", data, offset)[0] + 1.0)
            blocks = dict(blocks, **{pass_name: bytes(data)})
            self.applied["block"] = self.index
            self.applied["block_member"] = f"{pass_name}.{member}"
        revision = getattr(route._snapshot, "logical_revision", None)
        variant = getattr(content, "_program_variant", None)
        return {"drawn": True, "record": self._core_record, "settings": settings, "card": card, "blocks": blocks,
                "resource_owner": item.resource_owner,
                "sources": sources, "revision": revision, "sizes": sizes,
                "variant": list(variant) if isinstance(variant, (tuple, list)) else variant, **encoded, **diagnostic}

    def _decode_record(self, record):
        if self.blocks is not None:
            return self.blocks.schema.decode(record)
        from core.visualizer_engine.native_schema import schema_for_mode

        return schema_for_mode(self.declaration.mode_id).decode(record)

    def close(self) -> None:
        if self.route is not None:
            self.route_failures = int(self.route.failures)

    # ------------------------------------------------------------------------------------------ output
    def _progress(self, line: dict) -> None:
        if self.out is None:
            return
        with (self.out / PROGRESS_NAME).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(line, default=str) + "\n")

    def summary(self) -> dict:
        if self.response_only:
            return {"selected_drawn": self.selected_drawn, "route_failures": self.route_failures,
                    "controls_applied": dict(self.applied),
                    "elapsed_s": round(time.perf_counter() - self.started, 1)}
        if self.delivery_only:
            return {"captured_inputs": self.captured_inputs, "drawn_inputs": self.selected_drawn,
                    "undrawn_inputs": self.captured_inputs - self.selected_drawn,
                    "publications": self.publications, "refused_by_core": self.refused_by_core,
                    "route_failures": self.route_failures, "resource_failures": self.resource_failures,
                    "elapsed_s": round(time.perf_counter() - self.started, 1)}
        halves = {}
        for name, counts in self.counts.items():
            judged = counts["compared"] + counts["both_undrawn"]
            halves[name] = {**counts, "judged": judged}
        return {"halves": halves, "selected_drawn": self.selected_drawn,
                "publications": self.publications, "refused_by_core": self.refused_by_core,
                "route_failures": self.route_failures, "controls_applied": dict(self.applied),
                "elapsed_s": round(time.perf_counter() - self.started, 1)}

    def selected_judgeable(self) -> bool:
        return self.selected_drawn > 0

    def write_report(self, extra: dict) -> None:
        if self.out is None:
            return
        report = {**getattr(self, "meta", {}), **self.summary(), **extra}
        (self.out / REPORT_NAME).write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")


# --------------------------------------------------------------------------------------------------- the run

from tools.visualizer_replay.reactivity_settings import (
    ADMITTED_SETTINGS_KEYS, acceptance_settings, acceptance_configuration, load_settings_fixture)


def normalize_delivery_presentation(mode: str, value: dict) -> dict:
    """Only actual expanded production-owner provenance; obsolete projected streams must be regenerated."""
    from tools.visualizer_replay.virtual_display import METHOD, normalize

    if mode not in MODES:
        raise ValueError("expanded delivery requires a declared native mode")
    if not isinstance(value, dict) or value.get("method") != METHOD:
        raise ValueError("obsolete or unknown expanded delivery method; regenerate with the expanded production owner")
    return normalize(value)


def with_preset_at(script: list, mode: str, seconds: float) -> list:
    """``script`` with the rig's same-mode preset re-activation (``("preset", mode)``, which arms Auto Rotate as the
    product's preset activation does) once, before the first input at or after ``seconds`` into the take. The script
    itself (the parity script, hashed into every P key) is not changed."""
    inputs = [(i, v) for i, (kind, v) in enumerate(script) if kind == "input"]
    if not inputs:
        raise ValueError("--preset-at needs a take with inputs")
    start = inputs[0][1].timestamp_us
    at = next((i for i, v in inputs if v.timestamp_us - start >= seconds * 1e6), None)
    if at is None:
        raise ValueError(f"--preset-at {seconds} s is past the end of the take")
    return script[:at] + [("preset", mode)] + script[at:]


def run(mode: str, *, recording: str | None = None, seconds: float = 60.0, variant: str = "a",
        out: Path | None = None, module_dir: Path | None = None,
        controls: tuple[tuple[str, int], ...] = (), deliveries: Path | None = None,
        window: tuple[int, int] | None = None, restart: bool = False, run_key: str | None = None,
        placement: str = "display", expect: dict | None = None, settings_file: Path | None = None,
        acceptance: bool = False, full_deliveries: bool = False,
        delivery_presentation: dict | None = None, delivery_only: bool = False,
        capture_end_input: int | None = None, collect_response: bool = False, response_only: bool = False,
        digest_names: Any = None, legacy_digests: bool = False, preset_at: float | None = None,
        scene3d: dict | None = None) -> dict:
    """Layer L of ``mode`` over a take (``recording``, its first ``seconds``; None: the shipped Studio clip, a smoke
    check only): each input's native digests (``NativeDigests``, the stored baselines' layer L) in the report's
    ``digests``, judged against a stored run by ``reactivity_store.compare_l`` (``baseline_runs``). ``module_dir``: the
    native module (its GPU-free block packer); None: no block digests. ``placement``: the owner's card
    (``owner_render_parity.card_placement``; "display" the rig's own). ``deliveries``: a folder the run's
    ``DeliveryStream`` is written to (for ``native_stream_player.py``). ``window`` hashes only inputs ``[start, end)``;
    the simulation starts at the take's first input. Deliveries are also restricted unless ``full_deliveries`` is set.
    ``acceptance`` uses the recording's original input sequence; the diagnostic default keeps the port script.
    ``restart``: the coverage proof's control, the simulation started cold at the window's first
    input (the script cut there; its inputs numbered from 0). ``run_key``: one run of the mode's widened set
    (``conventions_identity.mode_runs(mode, offers=True)``'s key suffix, e.g. ``:osc_display=0``, a Choice offer) instead
    of ``variant``. ``expect``: a stored run's columns (name -> per-input digests); the run stops at the first input
    that differs, and the report's ``stopped_at`` names it (None: every input matched)."""
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate
    from widgets.spotify_visualizer import engine_worker_link

    if mode not in MODES:
        raise ValueError(f"layer L declares {sorted(MODES)}, not {mode!r}")
    virtual_display = None
    store_run = bool(acceptance)       # the caller's acceptance (a store's run), before delivery-only takes the inputs as they are
    if response_only:
        if (not recording or module_dir is not None or deliveries is not None or delivery_only
                or delivery_presentation is not None or restart or placement != "display" or expect is not None
                or any(kind not in ('ulp', 'drop') for kind, _at in controls)
                or variant != "a" or not math.isfinite(seconds) or seconds <= 0):
            raise ValueError("response-only requires a real recording, positive duration and ordinary original inputs; "
                             "no module, deliveries, expansion, restart, placement, variant override or L expectation")
        acceptance = collect_response = True
    if collect_response and (delivery_only or not acceptance or expect is not None):
        raise ValueError("response capture requires original acceptance inputs without an L expectation or P delivery")
    if delivery_only:
        from tools.visualizer_replay.virtual_display import VirtualDisplay, normalize

        if (not recording or deliveries is None or delivery_presentation is None or module_dir is not None
                or controls or restart or placement != "display" or window is not None or expect is not None
                or variant != "a" or not math.isfinite(seconds) or seconds <= 0):
            raise ValueError("delivery-only requires a real recording, deliveries and explicit expanded display; "
                             "positive duration and no native block module, controls, restart, placement, input window, "
                             "variant override or L expectation (select a sentinel with run_key)")
        delivery_presentation = normalize(delivery_presentation)
        virtual_display = VirtualDisplay.from_descriptor(delivery_presentation)
        acceptance = True                  # immutable original input order, without parity-script events
        full_deliveries = True
    elif delivery_presentation is not None:
        raise ValueError("expanded production-owner presentation requires delivery-only capture")
    if capture_end_input is not None and (not delivery_only or type(capture_end_input) is not int or capture_end_input < 1):
        raise ValueError("capture_end_input requires delivery-only and a positive exclusive input end")
    if settings_file is not None and not acceptance and deliveries is None:
        raise ValueError("--settings-file is an acceptance run's fixture (--window/--run with --store) or a plain "
                         "delivery run's (--deliveries); any other plain run takes the code variant's settings "
                         "(--variant), and would ignore it")
    if preset_at is not None and (store_run or response_only or deliveries is None or run_key not in (None, "")
                                  or not math.isfinite(preset_at) or preset_at < 0):
        raise ValueError("--preset-at belongs to a plain --deliveries run or an expanded delivery-only capture (no "
                         "store, response-only or sentinel run) and takes a finite non-negative time")
    if scene3d is not None and (store_run or response_only or deliveries is None or run_key not in (None, "")):
        raise ValueError("--scene3d belongs to a plain --deliveries run or an expanded delivery-only capture (no "
                         "store, response-only or sentinel run): the stores were taken without a 3D section")
    fixture_settings = load_settings_fixture(settings_file, mode) if settings_file is not None else None
    core = None
    if module_dir is not None:
        from rendering.native import load

        core = load(Path(module_dir))
    clip = evidence.load_recording(recording, seconds) if recording else evidence.shipped_clip(seconds)
    if capture_end_input is not None:
        from dataclasses import replace

        if len(clip.frames) < capture_end_input:
            raise ValueError("recording prefix is shorter than the requested capture end")
        clip = replace(clip, frames=clip.frames[:capture_end_input])
    scripted = SCRIPTED_RUNS.get(mode, {}).get(run_key) if run_key is not None and not acceptance else None
    acceptance_config = None
    if acceptance:
        acceptance_config = acceptance_configuration(mode, run_key, fixture_settings)
        settings = acceptance_config.visualizer
    elif run_key is None or scripted is not None:
        settings = parity.section_settings(mode, variant if run_key is None else "a")
    else:
        from tools import conventions_identity

        runs = dict(conventions_identity.mode_runs(mode, True))
        if run_key not in runs:
            raise ValueError(f"{mode} has the runs {sorted(runs) + sorted(SCRIPTED_RUNS.get(mode, {}))}, "
                             f"not {run_key!r}")
        settings = runs[run_key]
    if fixture_settings is not None and not acceptance:
        if run_key not in (None, ""):
            raise ValueError("settings fixture with a sentinel run is not yet supported")
        from core.settings.visualizer_presets import get_custom_preset_index
        settings = fixture_settings
        settings[f"preset_{mode}"] = get_custom_preset_index(mode)
    script = ([("input", frame) for frame in clip.frames] if acceptance else
              scripted(clip.frames, mode, settings) if scripted is not None else parity.parity_script(clip.frames, mode))
    if preset_at is not None:
        script = with_preset_at(script, mode, preset_at)
    keep = None
    if window is not None:
        start, end = (int(v) for v in window)
        keep = (start, end)
        if acceptance:
            script = script[:end]
        if restart:
            # The control: everything before the window's first input dropped, so the owner starts cold there.
            positions = [i for i, (kind, _v) in enumerate(script) if kind == "input"]
            script = script[positions[start]:]
            keep = (0, end - start)
    switch_at = next((i for i, (kind, _v) in enumerate(script) if kind == "mode"), len(script))
    switch_input = sum(1 for kind, _value in script[:switch_at] if kind == "input")
    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        (out / PROGRESS_NAME).write_text("", encoding="utf-8")
    if keep is not None and not (0 <= keep[0] < keep[1]):
        raise ValueError(f"invalid input window {keep!r}")
    mirror = IdentityMirror(MODES[mode], core, switch_input=switch_input, out=out, controls=controls, window=keep,
                            delivery_only=delivery_only, virtual_display=virtual_display, response_only=response_only,
                            digest_names=digest_names, legacy_digests=legacy_digests)
    if collect_response:
        from tools.visualizer_replay.response_view import ResponseView

        start, end = keep if keep is not None else (0, len(clip.frames))
        if end > len(clip.frames):
            raise ValueError("response range extends past the original recording")
        mirror.response = ResponseView(mode, start, end)
    mirror.expect = expect
    stopped = None
    mirror.meta = {"mode": mode, "variant": variant, "clip": clip.name, "seconds": seconds,
                   "clip_frames": len(clip.frames), "switch_input": switch_input,
                   "half_inputs": {"first": [0, switch_input // 2], "second": [switch_input // 2, switch_input]},
                   "block_level": core is not None, "module": None if core is None else dict(core.info),
                   "positional": dict(MODES[mode].positional), "controls": [list(c) for c in controls]}
    if run_key is not None:
        mirror.meta["run"] = run_key
    if acceptance_config is not None:
        from dataclasses import asdict
        mirror.meta['presentation_settings'] = asdict(acceptance_config.presentation)
    if delivery_only:
        from widgets.spotify_visualizer.feature_replay import REPLAY_SEED
        from widgets.spotify_visualizer.feature_frame import canonical_json

        clip_hash = hashlib.sha256()
        for frame in clip.frames:           # the immutable consumed prefix, without retaining another full clip copy
            clip_hash.update(canonical_json(frame.to_dict()) + b"\n")
        mirror.meta = {"mode": mode, "purpose": "expanded_delivery_diagnostic", "clip": clip.name,
                       "seconds": seconds, "clip_frames": len(clip.frames), "run": run_key,
                       "presentation": delivery_presentation, "seed": REPLAY_SEED,
                       "input_clip_sha256": clip_hash.hexdigest(),
                       "settings_sha256": hashlib.sha256(json.dumps(acceptance_config.provenance(), sort_keys=True).encode()).hexdigest(),
                       "presentation_settings": asdict(acceptance_config.presentation)}
        if preset_at is not None:
            mirror.meta["preset_at"] = preset_at
        if scene3d is not None:
            mirror.meta["scene3d"] = dict(scene3d)
    engine_worker_link.reset_run_state_for_testing()
    register = MODES[mode].register
    try:
        with contextlib.ExitStack() as stack:
            if delivery_only:
                previous_dpr = parity._PLACED["dpr"]
                stack.callback(parity._PLACED.__setitem__, "dpr", previous_dpr)
            arena = None
            if mode == "extruded_bubble":
                # The worker's D3 side in process (the run has no worker): the drift families named as the product's
                # are, each write recorded with the deliveries (format 2) and the digests.
                arena = stack.enter_context(parity.in_process_drift_arena())
            if deliveries is not None:
                layout = None if arena is None else {"families": list(arena._names), "bank_bytes": arena._bank_bytes,
                                                     "namespace": arena.namespace}
                mirror.deliveries = DeliveryStream(Path(deliveries), mode, keep=None if full_deliveries else keep,
                                                   arena=layout, presentation=delivery_presentation,
                                                   **({"capture": mirror.meta} if delivery_only else {}))
            if arena is not None:
                if mirror.digests is not None:
                    mirror.digests.arena = True
                _record_writes(arena, *[s for s in (mirror.deliveries, mirror.digests) if s is not None])
            if register is not None:
                stack.enter_context(register())
            if placement != "display":
                # The owner's card at an extra placement (``owner_render_parity.EXTRA_PLACEMENTS``: an odd-sided card,
                # turned for "turnedN"): the deliveries carry that card for the stream player, which places the item
                # at its own margin (so "odd"'s half-pixel origin and overscan window are owner_render_parity's only).
                stack.enter_context(parity.card_placement(placement))
                mirror.meta["placement"] = placement
            try:
                options = ({"collect_logical": False} if delivery_only or response_only else {})
                if delivery_only:
                    options['virtual_display'] = virtual_display
                if acceptance_config is not None:
                    options['acceptance_presentation'] = acceptance_config.presentation
                if scene3d is not None:
                    options['scene3d_section'] = dict(scene3d)
                run_report = gate.identity_run(mode, script, worker=False, supervisor=None, namespace=None,
                                               settings=settings, scene_mirror=mirror, **options)
            except FirstDifference as difference:
                stopped = {"input": difference.index, "column": difference.column}
                run_report = {"inputs": difference.index + 1, "final_mode": None}
    finally:
        if mirror.deliveries is not None:
            mirror.deliveries.close()
    summary = mirror.summary()
    if response_only:
        view = mirror.response.entry()
        complete = mirror.selected_drawn > 0 and not mirror.route_failures and run_report['inputs'] == end
        report = {"mode": mode, "purpose": "response_diagnostic", **summary, "complete": complete,
                  "inputs": run_report['inputs'], "response_view": view}
        if out is not None:
            (Path(out) / REPORT_NAME).write_text(json.dumps(report, indent=1), encoding='utf-8')
        return report
    if delivery_only:
        complete = (summary["captured_inputs"] == run_report["inputs"] == len(clip.frames) > 0
                    and summary["drawn_inputs"] > 0 and not summary["route_failures"]
                    and not summary["resource_failures"])
        report = {**mirror.meta, **summary, "inputs": run_report["inputs"],
                  "final_mode": run_report["final_mode"], "complete": complete}
        if out is not None:
            mirror.write_report({"partial": False, "complete": complete, "inputs": run_report["inputs"],
                                 "final_mode": report["final_mode"]})
        return report
    halves = summary["halves"]
    # Expected: every input of the mode's shown span (the halves); judged: digested drawn or undrawn.
    complete = (sum(h["judged"] for h in halves.values()) == run_report["inputs"] and run_report["inputs"] > 0
                if acceptance else all(halves[name]["judged"] == halves[name]["expected"] > 0
                                       for name in ("first", "second")))
    if keep is not None:
        complete = complete and len(mirror.digests.columns["record"]) == keep[1] - keep[0]
    compared = sum(halves[name]["compared"] for name in ("first", "second"))
    report = {**mirror.meta, **summary, "inputs": run_report["inputs"], "final_mode": run_report["final_mode"],
              "complete": bool(complete and compared > 0 and mirror.selected_judgeable() and stopped is None),
              "digests": mirror.digests.entry(),
              "stopped_at": stopped}
    if mirror.response is not None:
        report['response_view'] = mirror.response.entry()
    if out is not None:
        mirror.write_report({"partial": False, "complete": report["complete"], "inputs": report["inputs"],
                             "final_mode": report["final_mode"], "stopped_at": stopped})
    return report


#: Where a stored-baseline run's delivery streams are written for layer P (each removed once its player ran).
SCRATCH = Path("D:/Temp/Scratch/SRPSS/reactivity_baselines")


def _reference_runtime_compatible(previous: dict, current: dict) -> bool:
    """Permit driver, ABI and Qt patch changes; retain device and other identity checks."""
    if previous == current and isinstance(previous, dict):
        return True
    if not isinstance(previous, dict) or not isinstance(current, dict):
        return False
    def qt_version(value):
        if not isinstance(value, str):
            return None
        parts = value.split('.')
        return tuple(int(part) for part in parts) if len(parts) == 3 and all(p.isascii() and p.isdigit() for p in parts) else None
    old_qt, new_qt = qt_version(previous.get('qt_runtime')), qt_version(current.get('qt_runtime'))
    if old_qt is None or new_qt is None or old_qt[:2] != new_qt[:2]:
        return False
    old_device, new_device = previous.get('device'), current.get('device')
    if not isinstance(old_device, dict) or not isinstance(new_device, dict):
        return False
    driver_fields = {'driver_version', 'pipeline_cache_uuid', 'api_version'}
    if old_device.keys() != new_device.keys() or not driver_fields <= old_device.keys():
        return False
    return ({k: v for k, v in previous.items() if k not in ('qt_runtime', 'device', 'module_abi')} ==
            {k: v for k, v in current.items() if k not in ('qt_runtime', 'device', 'module_abi')} and
            {k: v for k, v in old_device.items() if k not in driver_fields} ==
            {k: v for k, v in new_device.items() if k not in driver_fields})


def _probe_runtime(module_dir: Path, out: Path, abi: int) -> dict:
    """Ask the native player for its selected Vulkan device before replaying material."""
    import subprocess
    from tools.visualizer_replay import reactivity_store as rs

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    result_file = out / 'native_stream_player.json'
    result_file.unlink(missing_ok=True)
    command = [sys.executable, str(ROOT / 'tools/visualizer_replay/native_stream_player.py'),
               '--probe-runtime', '--module-dir', str(module_dir), '--out', str(out)]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, cwd=str(ROOT), timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise rs.Refused(f'runtime probe failed: {error}') from error
    (out / 'probe.log').write_text(proc.stdout + proc.stderr, encoding='utf-8')
    try:
        report = json.loads(result_file.read_text(encoding='utf-8'))
        identity = report['runtime_identity']
        device = identity['device']
        numbers = ('driver_version', 'vendor_id', 'device_id', 'api_version')
        uuid = device['pipeline_cache_uuid']
        valid = (proc.returncode == 0 and not report.get('error') and report.get('material_frames') == 0
                 and (report.get('teardown') or {}).get('ok') is True
                 and identity['backend'] == 'vulkan' and identity['module_abi'] == abi
                 and isinstance(identity['qt_runtime'], str) and bool(identity['qt_runtime'])
                 and isinstance(device['device_name'], str) and bool(device['device_name'])
                 and all(isinstance(device[k], int) and not isinstance(device[k], bool)
                         and 0 <= device[k] <= 0xffffffff for k in numbers)
                 and isinstance(uuid, str) and len(uuid) == 32 and all(c in '0123456789abcdef' for c in uuid))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        raise rs.Refused(f'runtime probe failed or returned incomplete identity: {error}') from error
    if not valid:
        raise rs.Refused(f'runtime probe failed or returned incomplete identity (exit {proc.returncode})')
    return identity


def _material_manifest_sha256(mode: str, item: dict, manifest: dict) -> str:
    """Bind this recording and mode's selected window, excluding unrelated corpus/window admissions.

    Corpus remains the admission/audio verification owner. Exact selected material is separately bound in
    provenance; canonical material has no window dependency, even when this recording gains new windows.
    """
    from tools import recording_corpus as corpus
    from widgets.spotify_visualizer.feature_frame import canonical_json

    recording = corpus.admitted(manifest)[item['recording']]
    selected = None
    if item['window'] is not None:
        window = corpus.window(item['recording'], item['window'], manifest)
        selected = {**window, 'modes': {mode: window['modes'][mode]}}
    scoped = {'manifest_format': manifest['format'], 'recording_name': item['recording'],
              'recording': {key: value for key, value in recording.items() if key != 'windows'},
              'window': selected}
    return hashlib.sha256(canonical_json(scoped)).hexdigest()


def covers_all_material(structured, material) -> bool:
    """Whether ``structured`` names every run of the mode's ``material`` (by key, not by count: a duplicate cannot stand
    for a missing run)."""
    from tools.visualizer_replay import reactivity_store as rs

    return {rs.material_key(item) for item in structured} == {rs.material_key(item) for item in material}


def whole_store_files(file_layers: dict, structured, material, *, convert: bool) -> dict:
    """Store file -> whether this capture re-draws it wholly, judged per file: an L file by a capture of every L run of
    the mode's ``material``, a P file by one of every P run, so a P-only re-baseline replaces the P files without
    re-taking L. A conversion re-draws nothing (it re-stores the runs it proves)."""
    whole = {}
    for file, (layer, _api) in file_layers.items():
        chosen = [item for item in structured if layer in item.get('layers', ())]
        declared = [item for item in material if layer in item.get('layers', ())]
        whole[file] = bool(declared) and not convert and covers_all_material(chosen, declared)
    return whole


def stage_store_files(files, staged: Path, out: Path, *, complete: "bool | dict", replace_backend: bool) -> dict:
    """Copy the existing store ``files`` into ``staged`` for a capture. A store drawn under another graphics API than
    this process's (``quick_backend_api``; one without ``drawn_on`` is OpenGL-made) is replaced only by a capture of the
    mode's whole material and only with ``replace_backend``: it is then not copied, but kept in ``out`` as
    ``*.before.json.xz``. Returns file name -> the API it was drawn under, for each one replaced. Otherwise it is copied
    and a scoped capture into it is refused by ``reactivity_store.check``. ``complete`` is one answer for every file or
    a mapping file -> whether the capture covers every run of the material that file holds (its layer's)."""
    import shutil
    from rendering.quick.bootstrap import quick_backend_api
    from tools.visualizer_replay import reactivity_store as rs

    replaced = {}
    for source in files:
        if not source.is_file():
            continue
        try:
            made = rs.load(source).get('drawn_on') or rs.OLD_DRAWN_ON
        except Exception:                                    # unreadable: copied as it is, the capture's own checks judge it
            made = quick_backend_api()
        whole = complete.get(source, False) if isinstance(complete, dict) else complete
        if whole and made != quick_backend_api():
            if not replace_backend:
                raise rs.BackendMismatch(
                    f"{source.name} was drawn under {made}, this run draws under {quick_backend_api()}: a capture of the "
                    f"whole material would replace it; add --replace-backend to do that (the old file is kept in --out "
                    f"as *.before.json.xz)")
            Path(out).mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, Path(out) / source.name.replace('.json.xz', '.before.json.xz'))
            replaced[source.name] = made
            continue
        shutil.copy2(source, staged / source.name)
    return replaced


def baseline_runs(mode: str, action: str, runs, *, out: Path, module_dir: Path, store: Path | None = None,
                  layers: tuple[str, ...] = ("L",), apis: tuple[str, ...] | None = None,
                  controls: tuple[tuple[str, int], ...] = (), shader_control: str | None = None,
                  reason: str | None = None, scratch: Path | None = None, full: bool = False,
                  milestone_reason: str | None = None, convert: bool = False, proof: Path | None = None,
                  replace_backend: bool = False) -> dict:
    """Compare references or publish a complete staged set with an interruption marker. ``convert`` (a capture of L
    only): each stored run is replayed once and re-stored with named digests under its own key, only when every column
    the old capture judges is identical at every input, or, where it judges none, ``proof`` (a comparison report) holds
    a passing P compare of the same material (Fast_Reactivity_Baselines.md 11.2); a run that cannot convert keeps its
    stored digests and is reported (``not_converted``); the old file is kept in ``out``."""
    import shutil
    import tempfile
    from rendering.quick.bootstrap import quick_backend_api
    from tools.visualizer_replay import reactivity_store as rs

    target = Path(store) if store is not None else rs.STORE
    marker = target / f'.{mode}.publication-incomplete.json'
    if marker.exists():
        raise rs.Refused(f'{marker}: prior publication was interrupted; inspect and recover the reference set before removing this marker')
    if action == 'capture' and (not reason or not reason.strip()):
        raise rs.Refused('capture requires a nonempty rebaseline reason')
    if action == 'capture' and (controls or shader_control):
        raise rs.Refused('negative controls are permitted only on comparison, never capture')
    if (convert or proof is not None) and (action != 'capture' or tuple(layers) != ('L',)):
        raise rs.Refused('--convert is a capture of layer L only (--store capture --layers L)')
    if proof is not None and not convert:
        raise rs.Refused('--proof goes with --convert')
    if convert:
        before_file = rs.path(mode, 'L', store=target)
        if not before_file.is_file():
            raise rs.Refused(f'{before_file}: no stored L to convert')
        Path(out).mkdir(parents=True, exist_ok=True)
        shutil.copy2(before_file, Path(out) / before_file.name.replace('.json.xz', '.before.json.xz'))
    apis = tuple(apis) if apis else rs.P_APIS.get(mode, ())
    runs = tuple(runs)
    if 'P' in layers:
        rs.refuse_unjudged(mode, action, (), apis, store)
        from tools.visualizer_replay import native_stream_player
        if mode not in native_stream_player.MODES:
            raise rs.Refused(f'{mode}: layer P has no native stream player adapter')
    kwargs = dict(out=out, module_dir=module_dir, layers=layers, apis=apis, controls=controls,
                  shader_control=shader_control, reason=reason, scratch=scratch, full=full,
                  milestone_reason=milestone_reason, convert=convert, proof=proof)
    files = []
    file_layers = {}
    if any(isinstance(item, dict) and 'L' in item.get('layers', ()) for item in runs) and 'L' in layers:
        file = rs.path(mode, 'L', store=target)
        files.append(file)
        file_layers[file] = ('L', None)
    if any(isinstance(item, dict) and 'P' in item.get('layers', ()) for item in runs) and 'P' in layers:
        for api in apis:
            file = rs.path(mode, 'P', api, target)
            files.append(file)
            file_layers[file] = ('P', api)
    from tools import recording_corpus as corpus
    def snapshot():
        return {file: corpus.sha256_of(file)[0] if file.is_file() else None for file in files}
    if action != 'capture':
        before = snapshot()
        report = _baseline_runs(mode, action, runs, store=store, **kwargs)
        if marker.exists() or snapshot() != before:
            error = 'reference set changed during comparison or publication was interrupted; compare again after recovery'
            report['pass'] = False
            report['error'] = error
            report_file = Path(out) / 'reactivity_baselines.json'
            if report_file.is_file():
                report_file.write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
            raise rs.Refused(error)
        return report
    target.mkdir(parents=True, exist_ok=True)
    def material_snapshot():
        manifest = corpus.load_manifest()
        material = rs.material(mode, manifest)
        signature = {rs.material_key(item): (_material_manifest_sha256(mode, item, manifest), item) for item in material}
        if len(signature) != len(material):
            raise rs.Refused(f'{mode}: duplicate material identities prevent capture publication')
        return material, signature

    frozen_material, frozen_signature = material_snapshot()
    structured = [item for item in runs if isinstance(item, dict)
                  and all(key in item for key in ('role', 'recording', 'window', 'run'))]
    if any(item not in frozen_material for item in structured):
        raise rs.Refused('selected material does not match the pre-capture declaration')
    before = snapshot()
    with tempfile.TemporaryDirectory(prefix='.reactivity-stage-', dir=target) as temporary:
        staged = Path(temporary)
        # A capture of the mode's whole material under another graphics API than the store was drawn under replaces the
        # store (every run is re-drawn); a scoped one keeps it and is refused by ``check`` (a mixed store means nothing).
        complete = whole_store_files(file_layers, structured, frozen_material, convert=bool(kwargs.get('convert')))
        replaced = stage_store_files(files, staged, Path(out), complete=complete, replace_backend=replace_backend)
        report = _baseline_runs(mode, action, runs, store=staged, **kwargs)
        if replaced:
            report['replaced_drawn_on'] = replaced
            report_file = Path(out) / 'reactivity_baselines.json'
            if report_file.is_file():
                report_file.write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
            print(f"[BASELINE] replaced stores drawn under another backend (kept as *.before.json.xz in {out}): "
                  + json.dumps(replaced), flush=True)
        if report.get('pass'):
            def refuse_staged(error):
                report['pass'] = False
                report['error'] = error
                report_file = Path(out) / 'reactivity_baselines.json'
                if report_file.is_file():
                    report_file.write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
                raise rs.Refused(error)

            if not files or any(not (staged / file.name).is_file() for file in files):
                refuse_staged('capture passed without every staged reference file; nothing was published')
            if material_snapshot()[1] != frozen_signature:
                refuse_staged('mode material changed during capture; no staged files were published, repeat the capture')
            retired = {}
            for source in files:
                layer, api = file_layers[source]
                file = staged / source.name
                document = rs.load(file)
                if (document.get('mode'), document.get('layer'), document.get('api')) != (mode, layer, api):
                    raise rs.Refused(f'{file}: staged reference identity does not match publication target')
                rs.check(document)
                for item in structured:
                    if layer not in item['layers']:
                        continue
                    key = rs.material_key(item)
                    if layer == 'L' and (((report.get('runs') or {}).get(key) or {}).get('L') or {}).get('not_converted'):
                        continue     # kept exactly as stored (a conversion that could not prove it): not re-declared
                    provenance = document.get('runs', {}).get(key, {}).get('provenance', {})
                    if (provenance.get('material') != item
                            or provenance.get('material_manifest_sha256') != frozen_signature[key][0]):
                        refuse_staged(f'{file}: selected capture provenance does not match the pre-capture declaration')
                admitted = {rs.material_key(item) for item in frozen_material if layer in item['layers']}
                removed = sorted(set(document['runs']) - admitted)
                if removed:
                    for key in removed:
                        del document['runs'][key]
                    rs.save(file, document)
                    retired[source.name] = removed
            try:
                with marker.open('x', encoding='utf-8') as stream:
                    json.dump({'mode': mode, 'files': [f.name for f in files], 'reason': reason}, stream)
            except FileExistsError as error:
                raise rs.Refused(f'{marker}: publication marker already exists; inspect and recover first') from error
            if snapshot() != before:
                marker.unlink()
                error = 'reference set changed during capture; no staged files were published, repeat the capture'
                report['pass'] = False
                report['error'] = error
                report_file = Path(out) / 'reactivity_baselines.json'
                if report_file.is_file():
                    report_file.write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
                raise rs.Refused(error)
            for source in files:
                (staged / source.name).replace(source)
            marker.unlink()
            report['retired_material_keys'] = retired
            for name, keys in retired.items():
                print(f'[BASELINE] {mode}: retired {len(keys)} obsolete keys from {name}: {keys}', flush=True)
            report['sizes'] = rs.sizes(target)
            for entry in report.get('runs', {}).values():
                for api, result in (entry.get('P', {}).get('results') or {}).items():
                    result['file'] = str(rs.path(mode, 'P', api, target))
            (Path(out) / 'reactivity_baselines.json').write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
        return report


def _validate_expanded_capture(folder: Path, mode: str, presentation: dict, result: dict,
                               expected_end: int | None) -> None:
    """Require the completed owner result AND exact persisted input-zero prefix before launching native work."""
    from tools.visualizer_replay import reactivity_store as rs

    expected = result.get('clip_frames') if expected_end is None else expected_end
    if (type(expected) is not int or expected < 1 or result.get('complete') is not True
            or any(result.get(key) != expected for key in ('captured_inputs', 'inputs', 'clip_frames'))
            or result.get('presentation') != presentation
            or result.get('route_failures') != 0 or result.get('resource_failures') != 0):
        raise rs.Refused('expanded delivery capture did not complete the exact expected prefix')
    try:
        with (Path(folder) / 'deliveries.jsonl').open(encoding='utf-8') as stream:
            header = json.loads(next(stream))
            if (header.get('mode') != mode or header.get('format') != 3 or header.get('keep') is not None
                    or header.get('presentation') != presentation):
                raise ValueError('mismatched expanded delivery header')
            count = drawn = 0
            for count, text in enumerate(stream, 1):
                row = json.loads(text)
                if type(row.get('input')) is not int or row['input'] != count - 1 or type(row.get('drawn')) is not bool:
                    raise ValueError('noncontiguous, duplicate or malformed delivery input')
                drawn += int(row['drawn'])
            if (count != expected or drawn < 1 or drawn != result.get('drawn_inputs')
                    or expected - drawn != result.get('undrawn_inputs')):
                raise ValueError('delivery prefix/counts do not match the completed owner result')
    except (OSError, ValueError, TypeError, StopIteration) as error:
        raise rs.Refused(f'expanded delivery capture refused before native playback: {error}') from error


def _response_failure(mode, accepted, *, recording, seconds, run_key, window, fixture, controls, out):
    """One ordinary current-response replay only after L failure; accepted data comes from the stored reference."""
    from tools.visualizer_replay.response_view import compare_views

    started = time.perf_counter()
    if accepted is None:
        return {'available': False, 'reason': 'accepted reference has no response view; no diagnostic replay'}
    try:
        compare_views(accepted, accepted)  # refuse malformed stored data before spending another replay
        current = run(mode, recording=recording, seconds=seconds, run_key=run_key, window=window,
                      settings_file=fixture, controls=tuple(c for c in controls if c[0] in ('ulp', 'drop')),
                      response_only=True, out=out)
        if not current['complete']:
            raise ValueError('current response replay did not complete the selected range')
        return {'available': True, **compare_views(accepted, current['response_view']),
                'wall_s': round(time.perf_counter() - started, 1),
                'excluded_packing_controls': [list(c) for c in controls if c[0] not in ('ulp', 'drop')]}
    except (OSError, ValueError, RuntimeError) as error:
        return {'available': False, 'refused': True, 'reason': str(error),
                'wall_s': round(time.perf_counter() - started, 1)}


def _conversion_problem(mode: str, key: str, old: dict | None, digests: dict, proof: Path | None) -> str | None:
    """Why a stored run cannot be converted to named digests from this replay (None: it can). The replay's unnamed
    digests must equal every column the old capture judges at every input; a capture judging none needs ``proof``,
    a comparison report holding a passing P compare of the same material key."""
    from tools.visualizer_replay import reactivity_store as rs

    if old is None:
        return f"the store holds no run {key!r} to convert"
    if old.get("names"):
        return "the stored run already names what it digested"
    legacy = digests.get("legacy_columns") or {}
    if int(digests["inputs"]) < 1 or int(old["inputs"]) != int(digests["inputs"]):
        return f"{digests['inputs']} inputs against the stored {old['inputs']}"
    judged = sorted(rs.judged_columns(old, mode) or ())
    for name in judged:
        stored, now = rs.split(old["columns"][name]), rs.split(legacy.get(name, ""))
        differing = [i for i, (a, b) in enumerate(zip(stored, now)) if a != b]
        if differing or len(stored) != len(now):
            first = differing[0] if differing else min(len(stored), len(now))
            return f"{name} differs from the stored run from input {first} ({len(differing)} inputs)"
    if judged:
        return None
    if proof is None:
        return "the stored run judges no column (11.2): converting it needs --proof, a passing P compare of it"
    try:
        report = json.loads(Path(proof).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return f"{proof}: unreadable ({error})"
    p_entry = ((report.get("runs") or {}).get(key) or {}).get("P") or {}
    if report.get("mode") != mode or report.get("action") != "compare" or p_entry.get("pass") is not True:
        return f"{proof}: holds no passing P compare of {key}"
    return None


def settings_sha256(mode: str, configuration, *, legacy: bool = False) -> str:
    """The settings identity of an acceptance configuration: its presentation and the Visualizer keys the mode reads (its
    own, its lenders' and the shared ones, ``visualizer_mode_registry.filter_mode_read_settings``), so another mode's
    key (a default added for it, or one a fixture predates) never moves it, and the keys of another slice its activation
    borrows (Spectrum's transient mix and analysis split). ``legacy``: the earlier definition, without the borrowed
    keys, which every store held from 19 to 20 Dec 2026 (a provenance re-admission rewrites it without a replay)."""
    from core.settings.visualizer_mode_registry import filter_mode_read_settings

    values = configuration.provenance()
    values = {**values, 'visualizer': filter_mode_read_settings(mode, values['visualizer'], borrowed=not legacy)}
    return hashlib.sha256(json.dumps(_jsonable(values), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def material_identities(mode: str, runs, manifest: dict, *, legacy: bool = False) -> dict:
    """Material key -> the provenance a stored run of ``runs`` carries (``legacy``: with the earlier settings identity)."""
    from tools import recording_corpus as corpus
    from tools.visualizer_replay import reactivity_store as rs

    fixture = rs.fixture(mode)
    fixture_id = rs.fixture_identity(mode)
    if fixture is None:
        fixture_id = {**fixture_id, 'sha256': corpus.sha256_of(ROOT / 'tools/visualizer_replay/owner_render_parity.py')[0]}
    entries = corpus.admitted(manifest)
    identities = {}
    for item in runs:
        values = acceptance_configuration(mode, item['run'], load_settings_fixture(fixture, mode) if fixture else None)
        identities[rs.material_key(item)] = {
            'material_manifest_sha256': _material_manifest_sha256(mode, item, manifest),
            'recording_sha256': entries[item['recording']]['sha256'], 'fixture': fixture_id,
            'settings_sha256': settings_sha256(mode, values, legacy=legacy), 'material': item}
    return identities


def _without_settings(provenance) -> dict:
    return {key: value for key, value in (provenance or {}).items() if key != 'settings_sha256'}


# ------------------------------------------------------------------- features newer than a capture (11.2)

#: The Visualizer keys each store's runs drew from before captures recorded their own (``settings_keys``): written
#: once, 20 Dec 2026, from the keys every mode read at that head (all stores were captured 19 Dec). Never rewritten;
#: a run re-captured records its own and stops reading it.
LEGACY_SETTINGS_KEYS = ADMITTED_SETTINGS_KEYS
_UNSET = object()


def run_settings(mode: str, configuration) -> dict:
    """The Visualizer values a run of ``configuration`` draws: its acceptance settings over the canonical defaults (a key
    the fixture predates takes its default, as the run's settings model does), only the keys the mode reads."""
    from core.settings.defaults import get_default_setting
    from core.settings.visualizer_mode_registry import filter_mode_read_settings

    section = get_default_setting('widgets.spotify_visualizer')
    return filter_mode_read_settings(mode, {**section, **configuration.visualizer})


def run_settings_keys(mode: str, run_key: str) -> list[str]:
    """What a capture of the run ``run_key`` records as ``settings_keys``: every Visualizer key it draws from."""
    from tools.visualizer_replay import reactivity_store as rs

    fixture = rs.fixture(mode)
    configuration = acceptance_configuration(mode, run_key, load_settings_fixture(fixture, mode) if fixture else None)
    return sorted(run_settings(mode, configuration))


def setting_off(key: str) -> Any:
    """A setting's off value (11.2): the ``off`` of its control's ``Needs``, else its canonical default (``_UNSET``:
    it has none)."""
    from core.settings.defaults import get_default_setting
    from core.settings.visualizer_mode_settings import spec_control

    needs = getattr(spec_control(key), 'needs', None)
    if needs is not None:
        return needs.off
    return get_default_setting(f'widgets.spotify_visualizer.{key}', missing=_UNSET)


def _same_setting(key: str, value: Any, other: Any) -> bool:
    """Whether two values of ``key`` are one setting: equal as its control admits them, else as plain data."""
    from core.settings.visualizer_mode_settings import spec_control

    control = spec_control(key)
    admit = getattr(control, 'admit', None)
    if admit is not None:
        try:
            return admit(value, other) == admit(other, other)
        except (TypeError, ValueError):
            pass
    return _jsonable(value) == _jsonable(other)


def newer_features(values: dict, captured) -> list[tuple[str, Any, Any]]:
    """``(key, value, off)`` of each setting of ``values`` (a run's, ``run_settings``) that ``captured`` (the keys its
    capture drew from) does not hold and that is not at its off value (``setting_off``): what the capture cannot judge."""
    known = set(captured)
    found = []
    for key in sorted(set(values) - known):
        off = setting_off(key)
        if off is _UNSET or not _same_setting(key, values[key], off):
            found.append((key, values[key], 'no canonical default' if off is _UNSET else off))
    return found


def captured_settings_keys(mode: str, stored: dict) -> list[str]:
    """The Visualizer keys a stored run's capture drew from: its own ``settings_keys``, else the record of 20 Dec 2026
    (``LEGACY_SETTINGS_KEYS``) for the captures made before runs recorded them."""
    from tools.visualizer_replay import reactivity_store as rs

    keys = stored.get('settings_keys')
    if keys is not None:
        return list(keys)
    try:
        keys = json.loads(LEGACY_SETTINGS_KEYS.read_text(encoding='utf-8'))['modes'][mode]
    except (OSError, ValueError, KeyError) as error:
        raise rs.Refused(f'{mode}: the stored run records no settings keys and {LEGACY_SETTINGS_KEYS.name} holds none '
                         f'for the mode ({error}); the newer features of a run cannot be named') from error
    return list(keys)


def refuse_newer_features(mode: str, runs, stored: dict) -> None:
    """Refuse (``Refused``), before any replay, every run of ``runs`` that sets a feature newer than its capture
    (``stored``: material key -> its stored run) to anything but off, naming the feature, its value and the capture's
    date (Fast_Reactivity_Baselines.md 11.2). A newer feature at off is left to the replay (its names ``left_out``)."""
    from tools.visualizer_replay import reactivity_store as rs

    fixture = rs.fixture(mode)
    fixture_settings = load_settings_fixture(fixture, mode) if fixture is not None else None
    problems = []
    for item in runs:
        key = rs.material_key(item)
        entry = stored.get(key)
        if entry is None:
            continue
        values = run_settings(mode, acceptance_configuration(
            mode, item['run'], None if fixture_settings is None else dict(fixture_settings)))
        for name, value, off in newer_features(values, captured_settings_keys(mode, entry)):
            problems.append(f'{key}: {name} = {json.dumps(_jsonable(value))} (off: {json.dumps(_jsonable(off))}) is '
                            f'newer than its capture of {entry.get("stored", "an unknown date")}')
    if problems:
        raise rs.Refused('a run sets a feature newer than its capture to anything but off; the capture cannot judge it '
                         '(Fast_Reactivity_Baselines.md 11.2: hold it off, or admit its own sentinel): '
                         + '; '.join(problems))


# ---------------------------------------------------------------------------- the conversion proof's identity

def proof_identity_problem(proof: Path, mode: str, module: dict, runtime: dict | None,
                           os_context: str | None) -> str | None:
    """Why ``proof`` (a comparison report, ``--proof``) cannot prove this conversion's replay (None: it can): its P
    compare must have run on this replay's module (ABI, commit, SHA-256), runtime identity (backend, device and driver,
    Qt, module ABI) and OS, as its ``module_context`` and ``runtime_context`` record them."""
    try:
        report = json.loads(Path(proof).read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        return f'--proof {proof}: unreadable ({error})'
    if report.get('mode') != mode or report.get('action') != 'compare':
        return f'--proof {proof}: not a compare of {mode}'
    recorded_module = (report.get('module_context') or {}).get('current')
    recorded_runtime = (report.get('runtime_context') or {}).get('current') or {}
    if not isinstance(recorded_module, dict) or not isinstance(recorded_runtime.get('runtime_identity'), dict):
        return f'--proof {proof}: records no module or runtime identity of its P compare'

    def differing(prefix: str, then, now) -> list[str]:
        if isinstance(then, dict) and isinstance(now, dict):
            return [name for k in sorted(set(then) | set(now))
                    for name in differing(f'{prefix}.{k}', then.get(k), now.get(k))]
        return [] if then == now else [f'{prefix} {json.dumps(then)} (this replay: {json.dumps(now)})']

    found = (differing('module', recorded_module, module)
             + differing('runtime', recorded_runtime['runtime_identity'], runtime)
             + differing('os', recorded_runtime.get('os'), os_context))
    if found:
        return (f'--proof {proof}: its P compare ran on another module or runtime than this replay: ' + '; '.join(found))
    return None


def readmit_provenance(mode: str, runs, *, out: Path, module_dir: Path, store: Path | None = None,
                       layers: tuple[str, ...] = ('L',), apis: tuple[str, ...] | None = None,
                       scratch: Path | None = None, full: bool = False, milestone_reason: str | None = None) -> dict:
    """Re-admit the stored runs of ``runs`` under the current settings identity, never re-capturing a value. Per stored
    run: already current (nothing); holding the earlier definition's identity of today's inputs (rewritten without a
    replay: its equality proves the inputs are what was stored); or differing in the settings identity alone (replayed
    through the ordinary compare, which must be IDENTICAL). Any other difference, or any differing digest, refuses the
    whole call and nothing is written. The rewrite touches only ``provenance`` inside the capture's staged publication and
    interruption marker."""
    import tempfile
    from rendering.quick.bootstrap import quick_backend_api
    from tools import recording_corpus as corpus
    from tools.visualizer_replay import reactivity_store as rs

    drawn_on = quick_backend_api()
    target = Path(store) if store is not None else rs.STORE
    marker = target / f'.{mode}.publication-incomplete.json'
    if marker.exists():
        raise rs.Refused(f'{marker}: prior publication was interrupted; inspect and recover the reference set before removing this marker')
    apis = tuple(apis) if apis else rs.P_APIS.get(mode, ())
    runs = tuple(runs)
    manifest = corpus.load_manifest()
    declared = rs.material(mode, manifest)
    if not runs or any(item not in declared for item in runs):
        raise rs.Refused('material provenance does not match the manifest')
    current = material_identities(mode, runs, manifest)
    earlier = material_identities(mode, runs, manifest, legacy=True)
    files: dict = {}
    outcome: dict = {}
    replay = {layer: [] for layer in ('L', 'P')}
    for item in runs:
        key = rs.material_key(item)
        for layer in set(layers) & set(item['layers']):
            for api in (apis if layer == 'P' else (None,)):
                file = rs.path(mode, layer, api, target)
                document = files.get(file)
                if document is None:
                    try:
                        document = files[file] = rs.check(rs.load(file), drawn_on=drawn_on)
                    except rs.BackendMismatch:
                        raise
                    except (OSError, ValueError) as error:
                        raise rs.Refused(f'{file}: unreadable store: {error}') from error
                stored = (document.get('runs') or {}).get(key)
                if stored is None:
                    raise rs.Refused(f'{file}: holds no run {key}')
                prov = stored.get('provenance')
                if prov == current[key]:
                    verdict = 'current'
                elif prov == earlier[key]:
                    verdict = 'rewritten without replay'
                elif _without_settings(prov) == _without_settings(current[key]):
                    verdict = 'replayed'
                    if item not in replay[layer]:
                        replay[layer].append(item)
                else:
                    different = sorted(name for name in set(prov or {}) | set(current[key]) if (prov or {}).get(name) != current[key].get(name))
                    raise rs.Refused(f'{file}: {key} differs in {different}, not in the settings identity alone')
                outcome.setdefault(file.name, {})[key] = verdict
    report: dict = {'mode': mode, 'stores': outcome, 'replays': {}}
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for layer, chosen in replay.items():
        if not chosen:
            continue
        sub = out / f'replay_{layer}'
        result = _baseline_runs(mode, 'compare', chosen, out=sub, module_dir=module_dir, store=store, layers=(layer,),
                                apis=apis, scratch=scratch, full=full, milestone_reason=milestone_reason,
                                settings_drift=frozenset(rs.material_key(item) for item in chosen))
        report['replays'][layer] = {'runs': len(chosen), 'pass': bool(result.get('pass')), 'elapsed_s': result.get('elapsed_s')}
        if not result.get('pass'):
            report['pass'] = False
            (out / 'readmit_provenance.json').write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
            raise rs.Refused(f'{mode} {layer}: a replayed run is not identical to its store; nothing was written (see {sub})')
    changed = {file for file in files if any(v != 'current' for v in outcome[file.name].values())}
    if changed:
        target.mkdir(parents=True, exist_ok=True)
        before = {file: corpus.sha256_of(file)[0] for file in changed}
        with tempfile.TemporaryDirectory(prefix='.reactivity-stage-', dir=target) as temporary:
            staged = Path(temporary)
            for file in sorted(changed):
                document = rs.load(file)
                rs.check(document, drawn_on=drawn_on)
                for item in runs:
                    key = rs.material_key(item)
                    if outcome[file.name].get(key, 'current') != 'current':
                        document['runs'][key]['provenance'] = current[key]
                rs.save(staged / file.name, document)
            try:
                with marker.open('x', encoding='utf-8') as stream:
                    json.dump({'mode': mode, 'files': sorted(f.name for f in changed), 'reason': 'readmit provenance'}, stream)
            except FileExistsError as error:
                raise rs.Refused(f'{marker}: publication marker already exists; inspect and recover first') from error
            if {file: corpus.sha256_of(file)[0] for file in changed} != before:
                marker.unlink()
                raise rs.Refused('reference set changed during re-admission; nothing was published, repeat it')
            for file in sorted(changed):
                (staged / file.name).replace(file)
            marker.unlink()
    report['pass'] = True
    (out / 'readmit_provenance.json').write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
    return report


def _baseline_runs(mode: str, action: str, runs, *, out: Path, module_dir: Path, store: Path | None = None,
                  layers: tuple[str, ...] = ("L",), apis: tuple[str, ...] | None = None,
                  controls: tuple[tuple[str, int], ...] = (), shader_control: str | None = None,
                  reason: str | None = None, scratch: Path | None = None, full: bool = False,
                  milestone_reason: str | None = None, convert: bool = False, proof: Path | None = None,
                  settings_drift: frozenset = frozenset()) -> dict:
    """The stored reactivity baselines (``reactivity_store``) of structured manifest material ``runs``, each native
    only: layer L's digests from ``run`` and, with ``"P" in layers``, its delivery stream played by
    ``native_stream_player.py --store`` per API. ``action``: ``capture`` stores them, ``compare`` judges them against
    the store (byte identity on L; P by ``reactivity_store.compare_p``). The report, rewritten after every run.

    Before anything runs, ``reactivity_store.guard`` prints the runs and their estimated minutes (the measured times
    stored with the baselines) and refuses (``Refused``) a run that cannot judge, or an invocation past ten minutes
    (or of unknown cost) without ``full``, naming the scoped command.

    Every capture records the graphics API its settings were drawn under (``drawn_on``, the process's
    ``quick_backend_api``) and every compare refuses a store drawn under the other one (``reactivity_store.check``)."""
    import shutil
    import subprocess
    from rendering.quick.bootstrap import quick_backend_api
    drawn_on = quick_backend_api()

    from tools.visualizer_replay import reactivity_store as rs
    from tools.visualizer_replay import native_stream_player as pixel_player
    from tools import recording_corpus as corpus

    # Each mode's judged backends are declared by reactivity_store.P_APIS.
    apis = tuple(apis) if apis else rs.P_APIS.get(mode, ())
    runs = tuple(runs)
    presentation = rs.P_PRESENTATIONS.get(mode)
    p_header = {"mode": mode}
    if presentation is not None:
        p_header["presentation"] = normalize_delivery_presentation(mode, presentation)
    p_scale = "card" if presentation is not None else "4k"
    if not runs or any(not isinstance(item, dict) for item in runs):
        if 'P' in layers:
            rs.refuse_unjudged(mode, action, (), apis, store)
        raise rs.Refused('material provenance requires structured manifest material, not legacy run tuples')
    manifest = corpus.load_manifest()
    declared = rs.material(mode, manifest)
    if any(item not in declared for item in runs):
        raise rs.Refused('material provenance does not match the manifest')
    for item in runs:
        rs.select_material(mode, recording=item['recording'], window=item['window'], role=item['role'],
                           run=item['run'], layers=layers, manifest=manifest)
    if action == 'capture':
        # A selected capture still creates accepted reference material. Require the
        # complete mode declaration and actual settings-to-program coverage here;
        # selected comparisons only judge their already-bound references.
        blockers = rs.material_problems(mode, manifest) + rs.uncovered_variants(mode)
        if blockers:
            raise rs.Refused('capture requires complete mode material/program coverage: ' + '; '.join(blockers))
    if 'P' in layers and any('P' in item['layers'] for item in runs) and presentation is None:
        raise rs.Refused(f'{mode}: acceptance P needs a verified expanded presentation policy; '
                         'target-allocation playback is diagnostic only')
    if controls and not ('L' in layers and any('L' in item['layers'] for item in runs)):
        raise rs.Refused('record/settings/block controls require selected ordinary L; use shader controls for P')
    fixture = rs.fixture(mode)
    if fixture is not None:
        load_settings_fixture(fixture, mode)
    try:
        from rendering.native import load
        module = rs.module_identity(dict(load(Path(module_dir)).info), module_dir)
        if not module.get('sha256') or not module.get('commit') or module.get('abi') is None:
            raise ValueError('module build identity is incomplete')
    except (OSError, ValueError) as error:
        raise rs.Refused(f'native module provenance: {error}') from error
    try:
        corpus.require_verified(corpus.working_folder(), {item['recording'] for item in runs}, manifest)
    except (corpus.CorpusError, OSError) as error:
        raise rs.Refused(str(error)) from error
    manifest_hash = corpus.manifest_digest()
    entries = corpus.admitted(manifest)
    identities = material_identities(mode, runs, manifest)
    prior_p_runtime = []
    prior_modules = []
    captured = {}                       # material key -> the stored run a replay of it is judged against (11.2)
    if action == 'compare':
        for item in runs:
            key = rs.material_key(item)
            for layer in sorted(set(layers) & set(item['layers'])):          # L first: its run names the capture
                for api in (apis if layer == 'P' else (None,)):
                    file = rs.path(mode, layer, api, store)
                    try:
                        old = rs.check(rs.load(file), drawn_on=drawn_on)['runs'][key]
                    except rs.BackendMismatch:
                        raise
                    except (OSError, ValueError, KeyError) as error:
                        raise rs.Refused(f'{file}: missing or stale material provenance for {key}') from error
                    prior_module = old.get('module') or {}
                    drifted = (key in settings_drift and _without_settings(old.get('provenance')) == _without_settings(identities[key]))
                    if ((old.get('provenance') != identities[key] and not drifted) or not prior_module.get('sha256')
                            or type(prior_module.get('abi')) is not int or prior_module['abi'] < 0):
                        raise rs.Refused(f'{file}: missing or stale material provenance for {key}')
                    prior_modules.append({'store': str(file), 'material_key': key, 'module': prior_module})
                    captured.setdefault(key, old)
                    if layer == 'P' and rs.vacuous(old):
                        raise rs.NoJudge(f'{file}: stored floor cannot judge {key}')
                    if layer == 'P':
                        if (not isinstance(old.get('runtime_identity'), dict) or
                                old['runtime_identity'].get('module_abi') != prior_module['abi']):
                            raise rs.Refused(f'{file}: inconsistent stored module ABI for {key}')
                        window = None if item['window'] is None else [item['start_input'], item['start_input'] + item['length']]
                        if old.get('render') != pixel_player.render_definition(p_scale, window, p_header):
                            raise rs.Refused(f'{file}: incompatible render scale/window for {key}')
                        prior_p_runtime.append((file, key, old.get('runtime_identity'), old.get('os_context')))
    l_file = rs.path(mode, "L", store=store)
    needs_l = 'L' in layers and any('L' in item['layers'] for item in runs)
    stored_l = rs.check(rs.load(l_file), drawn_on=drawn_on)["runs"] if (action == "compare" or convert) and needs_l else {}
    if convert:
        captured = stored_l
    if action == 'compare' or convert:
        refuse_newer_features(mode, runs, captured)
    timed = []
    for item in runs:
        spec = entries[item['recording']]
        if item['window'] is None:
            seconds = rs.CANONICAL_SECONDS
        else:
            end = item['start_input'] + item['length']
            seconds = corpus.input_seconds(corpus.working_folder() / spec['file'], [end - 1])[end - 1] + 0.1
        timed.append({**item, '_seconds': seconds})
    plan = rs.guard(mode, action, timed, layers, apis, store=store, full=full, milestone_reason=milestone_reason)
    needs_p = 'P' in layers and any('P' in item['layers'] for item in runs)
    # A conversion's --proof is bound to this replay's module and runtime, so its runtime is probed too.
    runtime = (_probe_runtime(module_dir, Path(out) / 'runtime_preflight', module['abi'])
               if needs_p or proof is not None else None)
    for file, key, previous, _ in prior_p_runtime:
        if not _reference_runtime_compatible(previous, runtime):
            raise rs.Refused(f'{file}: missing or changed selected-device runtime identity for {key}')
    os_context = None
    if needs_p or proof is not None:
        import platform
        os_context = platform.platform()
    if proof is not None:
        problem = proof_identity_problem(proof, mode, module, runtime, os_context)
        if problem is not None:
            raise rs.Refused(problem)
    print(rs.describe(plan), flush=True)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(scratch) if scratch is not None else SCRATCH
    report: dict = {"mode": mode, "action": action, "layers": list(layers), "apis": list(apis),
                    "manifest_sha256": manifest_hash,
                    "estimated_s": plan["total_s"],
                    "controls": [list(c) for c in controls], "shader_control": shader_control, "runs": {}}
    if action == 'compare':
        report['module_context'] = {'current': module, 'references': prior_modules}
    if action == 'compare' and needs_p:
        report['runtime_context'] = {
            'current': {'runtime_identity': runtime, 'os': os_context},
            'references': [{'store': str(file), 'material_key': key, 'runtime_identity': previous, 'os': os_name}
                           for file, key, previous, os_name in prior_p_runtime],
        }
    started = time.perf_counter()
    for item, timed_item in zip(runs, timed):
        take, run_key, seconds = item['recording'], item['run'], timed_item['_seconds']
        key = rs.material_key(item)
        active_layers = set(layers) & set(item['layers'])
        window = None if item['window'] is None else (item['start_input'], item['start_input'] + item['length'])
        entry: dict = {"take": take, "run": run_key, "seconds": seconds}
        report["runs"][key] = entry
        folder = scratch / f"{mode}_{rs.digest(key)}"
        if folder.exists():
            shutil.rmtree(folder)
        wants_p = "P" in active_layers
        if "L" in active_layers:
            old = stored_l.get(key)
            # Ordinary L has its own owner; no expanded settings/resources/card or delivery capture reaches it.
            judged = None if old is None else rs.judged_columns(old, mode)
            expect = None if old is None or action == "capture" else {name: rs.split(value)
                                                                      for name, value in old["columns"].items()
                                               if judged is None or name in judged}
            t0 = time.perf_counter()
            # A capture digests by name (11.2) and keeps the names; a compare against a capture that names what it
            # digested digests over exactly its names; one stored before names is judged by the unnamed digests.
            names = "collect" if action == "capture" else (old or {}).get("names")
            result = run(mode, recording=take, seconds=seconds, module_dir=module_dir, controls=controls,
                         run_key=run_key, expect=expect, window=window, settings_file=fixture, acceptance=True,
                         collect_response=action == 'capture', digest_names=names, legacy_digests=convert)
            digests = result["digests"]
            stopped = result.get("stopped_at")
            entry["L"] = {"wall_s": round(time.perf_counter() - t0, 1), "inputs": digests["inputs"],
                          "complete": result["complete"], "switch_input": result["switch_input"],
                          "stopped_at": stopped,
                          "halves": {name: {k: h[k] for k in ("expected", "compared", "both_undrawn")}
                                     for name, h in result["halves"].items()}}
            conversion = (_conversion_problem(mode, key, stored_l.get(key), digests, proof)
                          if convert and result["complete"] else None)
            digests = {k: v for k, v in digests.items() if k not in ("legacy_columns", "left_out")} \
                if action == "capture" else digests
            if digests.get("left_out"):
                entry["L"]["left_out"] = digests["left_out"]          # names delivered that the capture predates
            if action == "capture" and not result["complete"]:
                entry["L"]["error"] = "the run did not judge every input of its shown span: not stored"
            elif conversion is not None:
                # This run keeps its stored (unnamed) digests, judged as before; the others still convert.
                entry["L"]["not_converted"] = conversion
            elif action == "capture":
                from tools.visualizer_replay.response_view import compare_views

                view = result.get('response_view')
                try:
                    compare_views(view, view)
                except ValueError as error:
                    raise rs.Refused(f'captured response view refused: {error}') from error
                if (view['mode'] != mode or (view['start_input'], view['end_input'])
                        != (window if window is not None else (0, result['clip_frames']))):
                    raise rs.Refused('captured response view does not match the selected L material')
                stored = {**digests, "seconds": seconds, "switch_input": result["switch_input"],
                          "wall_s": entry["L"]["wall_s"],                # the measured time later plans estimate by
                          "clip_frames": result["clip_frames"],
                          "module": rs.module_identity(result["module"] or {}, module_dir),
                          "provenance": identities[key], "response_view": view,
                          "settings_keys": run_settings_keys(mode, run_key)}     # what a later run is newer than (11.2)
                if convert:
                    old = stored_l[key]
                    stored["converted_from"] = {"stored": old.get("stored"), "reason": old.get("reason"),
                                                "module": old.get("module"),
                                                "judged": sorted(rs.judged_columns(old, mode) or ()) or "P (--proof)"}
                entry["L"]["stored_bytes"] = rs.store_run(l_file, mode=mode, layer="L", api=None, key=key,
                                                          entry=stored, reason=reason,
                                                          drawn_on=drawn_on)
            else:
                if old is None:
                    entry["L"].update({"pass": False, "error": f"{l_file.name} holds no run {key!r}"})
                else:
                    columns = {name: rs.split(value) for name, value in digests["columns"].items()}
                    against = old
                    if stopped is not None:
                        # Judged over the inputs it ran: the first differing one and the count up to it.
                        width = 2 * rs.DIGEST_BYTES * digests["inputs"]
                        against = {"inputs": digests["inputs"],
                                   "columns": {name: value[:width] for name, value in old["columns"].items()}}
                    against = {**against, "response_view": old.get("response_view"), "names": old.get("names")}
                    entry["L"].update(rs.compare_l(against, columns, mode), stored_module=old.get("module"))
                    if window is not None and entry["L"].get("first_differing_input") is not None:
                        entry["L"]["first_differing_input"] += window[0]
                    entry["L"]["pass"] = entry["L"]["identical"] and stopped is None and result["complete"]
                    if not entry['L']['pass']:
                        diagnostic = _response_failure(mode, old.get('response_view'), recording=take, seconds=seconds,
                            run_key=run_key, window=window, fixture=fixture, controls=controls,
                            out=out / f'response_{rs.digest(key)}')
                        entry['L']['response_diagnostic'] = diagnostic
                        print(f"[RESPONSE DIAGNOSTIC] {mode} {key}: {json.dumps(diagnostic)}", flush=True)
            print(f"[BASELINE L] {mode} {key}: {digests['inputs']} inputs in {entry['L']['wall_s']} s; "
                  + (f"NOT CONVERTED (kept as stored): {conversion}" if conversion is not None else
                     f"stored ({entry['L'].get('stored_bytes')} bytes in {l_file.name})"
                     + (" converted to names" if convert else "") if action == "capture" else
                     f"first differing input {entry['L'].get('first_differing_input')}, "
                     f"{entry['L'].get('differing_inputs')} differing"
                     + (f" (stopped there, {stopped['column']})" if stopped else "")
                     + (f"; not judged: {', '.join(entry['L']['not_judged'])} (11.2: the capture predates them)"
                        if entry['L'].get('not_judged') else "")
                     + ": " + ("IDENTICAL" if entry['L'].get('pass') else
                               "NOTHING JUDGED" if entry['L'].get('nothing_judged') else "CHANGED")), flush=True)
        l_failed = ('L' in active_layers and not entry['L'].get('pass' if action == 'compare' else 'complete'))
        if wants_p and l_failed:
            reason_skip = "ordinary layer L failed; expanded owner was not started"
            entry["P"] = {"pass": False, "skipped": reason_skip, "results": None,
                          "errors": {}, "exit_code": None}
            print(f"[BASELINE P] {mode} {key}: not played ({entry['P']['skipped']})", flush=True)
            shutil.rmtree(folder, ignore_errors=True)
        elif wants_p:
            p_out = out / f"p_{rs.digest(key)}"
            meta = p_out / "meta.json"
            p_out.mkdir(parents=True, exist_ok=True)
            t0 = time.perf_counter()
            try:
                delivery = run(mode, recording=take, seconds=seconds, module_dir=None, run_key=run_key,
                               deliveries=folder, out=p_out / 'delivery_capture', settings_file=fixture,
                               delivery_only=True, delivery_presentation=presentation,
                               capture_end_input=None if window is None else window[1])
                delivery_wall_s = round(time.perf_counter() - t0, 1)
                _validate_expanded_capture(folder, mode, presentation, delivery, None if window is None else window[1])
            except (OSError, ValueError, RuntimeError) as error:
                entry['P'] = {'pass': False, 'exit_code': None, 'results': None, 'errors': {'delivery': str(error)},
                              'delivery_wall_s': round(time.perf_counter() - t0, 1)}
                print(f"[BASELINE P] {mode} {key}: capture refused ({error})", flush=True)
                shutil.rmtree(folder, ignore_errors=True)
                (out / 'reactivity_baselines.json').write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
                break
            meta.write_text(json.dumps({"seconds": seconds, "delivery_wall_s": delivery_wall_s,
                                       "module": module,
                                       "provenance": identities[key], "runtime_identity": runtime,
                                       "os_context": os_context,
                                       **({"settings_keys": run_settings_keys(mode, run_key)}
                                          if action == "capture" else {})}), encoding="utf-8")
            command = [sys.executable, str(ROOT / "tools" / "visualizer_replay" / "native_stream_player.py"),
                       "--deliveries", str(folder), "--out", str(p_out), "--apis", *apis, "--store", action,
                       "--key", key, "--module-dir", str(module_dir), "--meta", str(meta)]
            command += ["--scale", p_scale, "--drawn-on", drawn_on]
            if window is not None:
                command += ["--readback-start-input", str(window[0]), "--readback-end-input", str(window[1])]
            if store is not None:
                command += ["--store-dir", str(store)]
            if shader_control:
                command += ["--shader-control", shader_control]
            if reason:
                command += ["--reason", reason]
            player = p_out / "native_stream_player.json"
            player.unlink(missing_ok=True)       # an earlier successful report cannot certify this invocation
            t0 = time.perf_counter()
            proc = subprocess.run(command, capture_output=True, text=True, cwd=str(ROOT))
            (p_out / "player.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
            played = json.loads(player.read_text(encoding="utf-8")) if player.is_file() else {}
            entry["P"] = {"render_wall_s": round(time.perf_counter() - t0, 1), "delivery_wall_s": delivery_wall_s,
                          "delivery": {name: delivery[name] for name in ('captured_inputs', 'drawn_inputs',
                                       'undrawn_inputs', 'complete', 'route_failures', 'resource_failures')},
                          "exit_code": proc.returncode,
                          "results": played.get("results"),
                          "errors": {api: c.get("error") for api, c in (played.get("children") or {}).items()
                                     if c.get("error")}}
            results = played.get('results') or {}
            if (set(results) != set(apis) or any(r.get('pass') is not True for r in results.values())
                    or (action == 'capture' and any(type(r.get('stored_bytes')) is not int or r['stored_bytes'] < 1
                                                   for r in results.values()))):
                entry['P']['errors']['results'] = 'player did not successfully finish every requested API'
            if action == "compare":
                entry["P"]["pass"] = proc.returncode == 0 and not entry['P']['errors'] and bool(played.get("results")) and all(
                    r.get("pass") for r in played["results"].values())
            for api, r in (played.get("results") or {}).items():
                print(f"[BASELINE P] {mode} {key} {api}: {r.get('frames')} frames; "
                      + ((f"stored{' with floor ' + str(r['floor_frames']) if 'floor_frames' in r else ''}"
                          if r.get('stored_bytes') and r.get('pass') is not False else
                          f"rejected: {r.get('error', 'no stored result')}"
                          + (f" at input {r['first_difference_input']}" if 'first_difference_input' in r else ''))
                         if action == "capture" else
                         f"{r.get('rule')}: first differing frame {r.get('first_differing_frame')}, "
                         f"{r.get('differing_frames')} differing"
                         + (f", {r['outside_floor']} outside the floor (allowed {r['allowed']}"
                            + ("; the floor covers every frame: no judge" if r.get("vacuous") else "") + ")"
                            if "outside_floor" in r else "")
                         + f": {'PASS' if r.get('pass') else 'FAIL'}"), flush=True)
            if entry["P"]["errors"]:
                print(f"[BASELINE P] {mode} {key}: ERRORS {entry['P']['errors']}", flush=True)
            shutil.rmtree(folder, ignore_errors=True)
        (out / "reactivity_baselines.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
        if l_failed or (wants_p and (entry['P'].get('exit_code') != 0 or entry['P'].get('errors'))):
            break
    report["elapsed_s"] = round(time.perf_counter() - started, 1)
    if action == "compare":
        report["pass"] = len(report["runs"]) == len(runs) > 0 and all(
            entry.get(layer, {}).get("pass") for item, entry in zip(runs, report["runs"].values())
            for layer in set(layers) & set(item['layers']))
    else:
        # A capture stores only whole runs: every input judged, and every API's player drawn without an error.
        report["pass"] = len(report["runs"]) == len(runs) > 0 and all(
            ('L' not in (set(layers) & set(item['layers'])) or entry["L"]["complete"])
                and ('P' not in (set(layers) & set(item['layers']))
                or (entry["P"]["exit_code"] == 0 and entry["P"]["results"] and not entry["P"]["errors"]))
            for item, entry in zip(runs, report["runs"].values()))
    report["sizes"] = rs.sizes(store)
    (out / "reactivity_baselines.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    return report


def _control(value: str) -> tuple[str, int]:
    kind, _, at = value.partition("@")
    if kind not in ("ulp", "drop", "setting", "block") or not at.isdigit():
        raise argparse.ArgumentTypeError("a control is ulp@, drop@, setting@ or block@<input>")
    return kind, int(at)


def start_identity_backend(module_dir: Path, *, start=None) -> str:
    """Start the Vulkan backend through its owner with ``module_dir``'s native core, as the product and
    ``native_stream_cost`` do, so ``graphics_abilities`` reports Vulkan and ``visualizer_drawable.drawn_settings``
    draws the Vulkan-only controls at their stored values (without it they were drawn off in every run). Raises
    ``RuntimeError`` when the process does not run Vulkan on that core. Returns the API."""
    from rendering.native import load
    from rendering.quick import bootstrap

    core = load(Path(module_dir))
    from tools.tool_backend import start_tool_backend

    backend = (start or start_tool_backend)(load_core=lambda: core)
    if backend.api != "vulkan" or bootstrap.native_core() is not core:
        raise RuntimeError("the Vulkan backend did not start on the native module (use --backend opengl for the "
                           "OpenGL route, which draws the Vulkan-only controls off)")
    return backend.api


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", required=True, choices=sorted(MODES))
    parser.add_argument("--recording", default=None,
                        help="one of the operator's recorded takes (logs/visualizer_recordings/<name>.jsonl, read "
                             "only); without it the shipped Studio clip (a smoke check only)")
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--variant", default="a", choices=("a", "b"))
    parser.add_argument("--scene3d", action="append", default=None, metavar="KEY=VALUE",
                        help="plain --deliveries runs and --delivery-only captures: a 3D section entry resolved into the activation as the "
                             "product resolves it (e.g. extruded_bubble_upscale=On, the whole-scene upscale)")
    parser.add_argument("--preset-at", type=float, default=None, metavar="SECONDS",
                        help="plain --deliveries runs and --delivery-only captures: the rig's same-mode preset re-activation "
                             "(arms Auto Rotate) before the first input at or after SECONDS (of the clip's own input "
                             "times)")
    parser.add_argument("--settings-file", type=Path, help="frozen fixture JSON: an acceptance run's, or a plain --deliveries run's settings")
    parser.add_argument("--start-input", type=int, help="first input to hash, inclusive (logic still starts at zero)")
    parser.add_argument("--end-input", type=int, help="last input to hash, exclusive")
    parser.add_argument("--run", default=None,
                        help="one run of the mode's widened set instead of --variant: its key suffix in "
                             "tools/conventions_identity.mode_runs(mode, offers=True), e.g. ':osc_display=0', or a "
                             "scripted run of SCRIPTED_RUNS (live edits on the base Settings), e.g. "
                             "':coverage' (shockwave_grid) or ':wallpaper' (extruded_spectrum)")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    parser.add_argument("--module-dir", type=Path, default=Path("release/native_module"))
    parser.add_argument("--backend", choices=("vulkan", "opengl"), default="vulkan",
                        help="the process's graphics API (default vulkan: the backend owner starts it with the native "
                             "module, so the Vulkan-only controls are drawn at their stored values; opengl draws them "
                             "at their off values)")
    parser.add_argument("--no-blocks", action="store_true", help="skip the block level (no native module needed)")
    parser.add_argument("--control", type=_control, action="append", default=[],
                        help="a negative control: ulp@<input> (the record's ulp field one ulp up from that input's "
                             "frame) or drop@<input> (that frame never reaches the core)")
    parser.add_argument("--deliveries", type=Path, default=None,
                        help="a folder to write the run's delivery stream to (what reached the native core per input), "
                             "for tools/visualizer_replay/native_stream_player.py")
    parser.add_argument("--delivery-only", action="store_true",
                        help="CPU diagnostic: actual expanded production-owner deliveries from input zero; no L judgment")
    parser.add_argument("--response-only", action="store_true",
                        help="CPU diagnostic: pooled ordinary native response over original inputs; no L packing/judgment")
    parser.add_argument("--capture-end-input", type=int,
                        help="with --delivery-only: capture the exact original prefix [0, END), exclusive")
    parser.add_argument("--presentation", choices=("expanded",),
                        help="with --delivery-only: explicit production-owner expansion before the first seeded input")
    parser.add_argument("--display-pixels", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"),
                        help="with --delivery-only: virtual display's physical pixels")
    parser.add_argument("--dpr", type=float, help="with --delivery-only: explicit virtual display pixel ratio")
    parser.add_argument("--display-style", help="with --delivery-only: production expanded display style")
    parser.add_argument("--placement", default="display",
                        choices=("display", "odd", "turned1", "turned2", "turned3"),
                        help="the owner's card (owner_render_parity.EXTRA_PLACEMENTS): odd, an odd-sided card; "
                             "turned1-3, that card's content turned by that many quarters")
    parser.add_argument("--store", choices=("capture", "compare"), default=None,
                        help="the stored reactivity baselines (reactivity_store.py): capture stores this take's (or with --stored every accepted run's) digests, "
                             "compare judges them against the store")
    parser.add_argument("--convert", action="store_true",
                        help="with --store capture --layers L: re-store each stored run with named digests (11.2), only "
                             "where every column the old capture judges is identical at every input; the old file is "
                             "kept in --out")
    parser.add_argument("--readmit-provenance", action="store_true",
                        help="with --store compare: re-admit the selected stored runs under the current settings identity "
                             "(L and P stores; no value is re-captured): a run holding the earlier definition's identity is "
                             "rewritten without a replay, one differing in the settings identity alone is replayed and must "
                             "be IDENTICAL, anything else refuses the whole store and nothing is written")
    parser.add_argument("--replace-backend", action="store_true",
                        help="with --store capture of the mode's whole material: replace a store drawn under another "
                             "graphics API than this run's (the old file is kept in --out as *.before.json.xz)")
    parser.add_argument("--proof", type=Path, default=None,
                        help="with --convert: a comparison report (reactivity_baselines.json) whose passing P compare "
                             "proves a run whose old L judges no column; it must have run on this replay's module, "
                             "runtime and OS, else it is refused by name before the replay (11.2)")
    parser.add_argument("--stored", action="store_true",
                        help="with --store: all declared material for the requested layers; refuses unselected windows")
    parser.add_argument("--window", help="manifest window name for a scoped acceptance run")
    parser.add_argument("--role", help="material role for a scoped acceptance run")
    parser.add_argument("--layers", nargs="+", default=["L"], choices=("L", "P"),
                        help="with --store: L (the digests) and/or P (each run's delivery stream played by "
                             "native_stream_player.py --store on --apis)")
    parser.add_argument("--apis", nargs="+", default=None, choices=("opengl", "vulkan"),
                        help="with --store and P: the backends (default the mode's judged ones, reactivity_store.P_APIS)")
    parser.add_argument("--store-dir", type=Path, default=None,
                        help="with --store: the store's folder (default tools/baselines/reactivity)")
    parser.add_argument("--shader-control", default=None,
                        help="with --store and P: a shader control of native_stream_player.SHADER_CONTROLS drawn on "
                             "every API (ulp_ring for Bubble, ulp_water for Extruded Bubble)")
    parser.add_argument("--reason", default=None,
                        help="with --store capture: why the runs are (re-)baselined (a lead decision)")
    parser.add_argument("--full", action="store_true",
                        help="with --store: allow an invocation estimated past ten minutes (the full set, once, at the "
                             "end of an optimisation pass); without it the tool refuses and prints the scoped command")
    parser.add_argument("--milestone-reason", help="recorded decision for a run estimated over 15 minutes")
    parser.add_argument("--scratch", type=Path, default=None,
                        help=f"with --store and P: where the delivery streams are written (default {SCRATCH})")
    args = parser.parse_args(argv)
    if args.response_only and (args.store is not None or not args.recording or args.delivery_only
            or args.deliveries is not None or args.no_blocks or args.module_dir != parser.get_default('module_dir')
            or args.variant != 'a' or args.placement != 'display'
            or any(kind not in ('ulp', 'drop') for kind, _at in args.control)
            or not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error('--response-only needs a recording and positive duration; no store, delivery, module, block, '
                     'variant, placement or packing-control overrides')
    presentation = None
    if args.delivery_only:
        if (args.store is not None or not args.recording or args.deliveries is None
                or args.presentation != "expanded" or args.display_pixels is None or args.dpr is None
                or args.display_style is None or args.control or args.placement != "display"
                or args.start_input is not None or args.end_input is not None or args.variant != "a"
                or args.no_blocks or args.module_dir != parser.get_default("module_dir")):
            parser.error("--delivery-only needs one recording, --deliveries, --presentation expanded, --display-pixels, "
                         "--dpr and --display-style; no store, control, placement, input window, variant or block options")
        from tools.visualizer_replay.virtual_display import normalize

        try:
            presentation = normalize({"display_pixels": args.display_pixels, "dpr": args.dpr,
                                      "style": args.display_style})
            if not math.isfinite(args.seconds) or args.seconds <= 0:
                raise ValueError("delivery-only duration must be finite and positive")
            if args.capture_end_input is not None and args.capture_end_input < 1:
                raise ValueError("capture end input must be positive")
        except ValueError as error:
            parser.error(str(error))
    elif any(v is not None for v in (args.presentation, args.display_pixels, args.dpr, args.display_style,
                                   args.capture_end_input)):
        parser.error("presentation/display-pixels/dpr/display-style/capture-end-input require --delivery-only")
    if args.store is None and (args.stored or args.shader_control or args.reason or args.full):
        parser.error("--stored, --shader-control, --reason and --full need --store")
    if args.store is None and (args.window is not None or args.role is not None or args.apis is not None
                               or args.layers != ["L"] or args.store_dir is not None or args.scratch is not None
                               or args.milestone_reason is not None):
        parser.error("acceptance window/role/layers/APIs/store options need --store; "
                     "direct diagnostics use --start-input/--end-input and the separate native_stream_player")
    if args.store is not None and (args.seconds != parser.get_default("seconds") or args.placement != "display"
                                  or args.deliveries is not None or args.no_blocks):
        parser.error("--store uses admitted material duration/placement and complete native blocks; "
                     "do not combine it with diagnostic seconds/placement/deliveries/no-blocks options")
    if args.stored and (args.recording is not None or args.window is not None or args.role is not None
                        or bool(args.run) or args.variant != "a"):
        parser.error("--stored selects the full mode material; do not combine it with recording/window/role/run/variant selectors")
    if args.preset_at is not None and (args.store is not None or args.deliveries is None
                                       or args.response_only or bool(args.run)):
        parser.error("--preset-at belongs to a plain --deliveries run or a --delivery-only capture (no --store, "
                     "--response-only or --run)")
    if args.store is not None and args.settings_file is not None:
        parser.error("--settings-file with --store is not yet supported")
    if (args.start_input is None) != (args.end_input is None):
        parser.error("--start-input and --end-input must be supplied together")
    if args.store is not None and args.start_input is not None:
        parser.error("input windows with --store are not yet supported")
    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass
    from PySide6.QtWidgets import QApplication

    if QApplication.instance() is None:           # the run's graphics API, by name (Vulkan is the default)
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend=args.backend, reason="native-record-identity")
    app = QApplication.instance() or QApplication(["native-record-identity"])
    # The routes that draw nothing (no blocks, response-only) stay free of the native module (a delivery-only capture hosts the owner window, which needs the core); the process
    # is still configured for the backend, so the settings they derive are that backend's.
    if args.backend == "vulkan" and not (args.no_blocks or args.response_only):
        try:
            start_identity_backend(args.module_dir.resolve())
        except RuntimeError as error:
            print(f"[BACKEND] {error}", flush=True)
            del app
            return 2
    if args.store is not None:
        from tools.visualizer_replay import reactivity_store

        try:
            if not args.stored and args.recording is None:
                parser.error("--store needs --recording (a take) or --stored")
            runs = reactivity_store.select_material(args.mode, recording=args.recording, window=args.window,
                        role=args.role, run=args.run or ("" if args.variant == "a" else ":b"),
                        all_material=args.stored, layers=tuple(args.layers))
            if args.readmit_provenance:
                if args.store != "compare":
                    parser.error("--readmit-provenance goes with --store compare")
                report = readmit_provenance(args.mode, runs, out=args.out, module_dir=args.module_dir.resolve(),
                                            store=args.store_dir, layers=tuple(args.layers),
                                            apis=tuple(args.apis) if args.apis else None, scratch=args.scratch,
                                            full=args.full, milestone_reason=args.milestone_reason)
                print(f"[READMIT] {args.mode}: {json.dumps(report['stores'])}; replays {json.dumps(report['replays'])}", flush=True)
                del app
                return 0
            report = baseline_runs(args.mode, args.store, runs, out=args.out, module_dir=args.module_dir.resolve(),
                                   store=args.store_dir, layers=tuple(args.layers),
                                   apis=tuple(args.apis) if args.apis else None, controls=tuple(args.control),
                                   shader_control=args.shader_control, reason=args.reason, scratch=args.scratch,
                                   full=args.full, milestone_reason=args.milestone_reason,
                                   convert=args.convert, proof=args.proof,
                                   replace_backend=args.replace_backend)
        except reactivity_store.Refused as refused:
            print(refused, flush=True)
            del app
            return 2
        print(f"[BASELINE] {args.mode} {args.store}: {len(report['runs'])} runs in {report['elapsed_s']} s; "
              + (("stored " if report["pass"] else "INCOMPLETE (a run did not judge every input or a player "
                  "failed) ") + json.dumps(report["sizes"]) if args.store == "capture" else
                 ("SAME AS THE STORE" if report["pass"] else "NOT THE STORE")), flush=True)
        del app
        return 0 if report["pass"] else 1
    report = run(args.mode, recording=args.recording, seconds=args.seconds, variant=args.variant, out=args.out,
                 module_dir=None if args.no_blocks or args.delivery_only or args.response_only else args.module_dir.resolve(),
                 controls=tuple(args.control),
                 deliveries=args.deliveries, run_key=args.run, placement=args.placement, settings_file=args.settings_file,
                 window=None if args.start_input is None else (args.start_input, args.end_input),
                 delivery_only=args.delivery_only, delivery_presentation=presentation,
                 capture_end_input=args.capture_end_input, response_only=args.response_only,
                 preset_at=args.preset_at,
                 scene3d=None if not args.scene3d else dict(entry.split("=", 1) for entry in args.scene3d))
    if args.response_only:
        print(f"[RESPONSE DIAGNOSTIC] {args.mode}: {len(report['response_view']['buckets'])} aggregate buckets; "
              f"{'COMPLETE' if report['complete'] else 'INCOMPLETE'} in {report['elapsed_s']} s", flush=True)
        del app
        return 0 if report['complete'] else 1
    if args.delivery_only:
        print(f"[P DELIVERY DIAGNOSTIC] {args.mode}: captured {report['captured_inputs']} inputs from zero "
              f"({report['drawn_inputs']} drawn, {report['undrawn_inputs']} undrawn); "
              f"route/resource failures {report['route_failures']}/{report['resource_failures']}; "
              f"{'COMPLETE' if report['complete'] else 'INCOMPLETE'} in {report['elapsed_s']} s", flush=True)
        del app
        return 0 if report["complete"] else 1
    halves = report["halves"]
    for name in ("first", "second", "switch"):
        h = halves[name]
        print(f"[L] {args.mode} {name:6s}: digested {h['judged']} of {h['expected']} expected "
              f"(drawn {h['compared']}, undrawn {h['both_undrawn']})", flush=True)
    print(f"[L] {args.mode} {report['clip']}: {report['digests']['inputs']} inputs digested, "
          f"{'COMPLETE' if report['complete'] else 'INCOMPLETE'} ({report['elapsed_s']} s; judged by --store compare)",
          flush=True)
    del app
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
