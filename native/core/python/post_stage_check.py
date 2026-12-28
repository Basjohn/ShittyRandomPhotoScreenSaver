"""N3.4's proof of the native core's shared stages (N3.4; decision D17;
``native/core/src/post_stages.h``): transparency targets with the core's resolve, bloom chains, the composite step with
the HDR tone map, the defocus step and the device gate, through ``rendering.native`` on the harness-only scenes
``native/core/python/post_stages`` (stills: Extruded Bubble's shape, the Oscilloscope's, an opaque scene with glow, and
a one-attachment owner for the sorted fallback).

The module (``release/native_module``, built on GitHub) is loaded the product's way in one child process per graphics
API (OpenGL, then Vulkan on the module's own instance and devices with synchronisation validation and its
shader-access checks). No window is ever visible.

Rounds:
  defocus_boundaries  OpenGL boundary-only and timestamp-query comparisons at one and four samples.
  parity   (each API) every case's targets read back (the scene's colour and emission, the
           transparency target's accumulation and coverage, the near layer's every mip level) and its
           composited frame. Rule (b): native Vulkan against native OpenGL, under the shared pixel
           tolerance (tools/pixel_tolerance.py, D12): the frame's mask is the pixels its glow, its
           transparent layers and its defocus blended into (OpenGL's own, ``frame_mask``), a float texture
           in units of one float16 ulp with every texel in the mask; single-sampled cases gate,
           multisampled ones repeat exactly and are reported; the defocus layer's mips at every level (odd sizes
           included). Analytic: coverage stored inverted equals the textbook revealage; two draw orders of the discs
           agree within half-float rounding; light past 1 kept to the tone map; no glow without emission; the
           per-sample resolve against the first-sample control (wrong exactly in the partial-coverage bands).
  gate     (each API) the device gate's fallbacks by control: the blendable-format fact forced false (the one-attachment
           owner's sorted pack drawn, recorded once; Extruded Bubble's shape too, its emission borrowed by the sorted
           pack), the sample-shading fact forced false (4x falls back, 1x does not); a program without stages holds no
           stage object.
  rest     (each API) nothing recorded at rest (no record, bloom, defocus, generateMips or resolve); a setting records.
  steady   (each API) a minute of records: no stage object created; the process's private memory.
  retire   (each API) a destroy, a program without the stages, a mode switch, a destroy mid-resize and the scene
           graph's invalidation release to zero; the skipped-release control counted, then released.
  barriers (Vulkan) consecutive records with no readback between them, clean but for Qt's recorded defects; each
           negative control in its own phase, seen to fail: the depth prime skipped, the bloom upsample's prime
           skipped, the bloom chain as levels of one texture, a device without independentBlend with the gate
           bypassed. Then that device with the gate: the one-attachment owner falls back (recorded once), Extruded
           Bubble's shape is refused by N3.1's per-attachment check (the mode-level fallback).
  cost     (each API) the EB scene at 2560x1440 and 3840x2160, one and four samples, each stage's GPU time (the record
           with it less without it), median and p90 of 240 records; on Vulkan under the validation layer.
Run alone:
  accounting (each API) actual texture/target create failures (cold and resize), sampler/SRB/pipeline failures
           (cold and rebind), exact release to baseline and a fresh successful allocation/rebind/release. Partial
           skipped-release controls count the actual held wrappers and fail the same retirement predicate.
  defocus_cost (each API) the defocus step's GPU time at 4K split by variants (the near pass; generateMips with the
           clip; the gather's taps with the sprites' vertex stage; the sprites' raster, with and without the capture,
           and with the highlight's few sprites only).
  showcase (each API) the primitive's animated WebP.
  big_frames (each API) the EB scene's targets and frame at 4K with and without the sprites (the cost's diagnosis).
  gl_errors (OpenGL) every case without a control, one and four samples, on a debug context: the driver's debug log
           holds no error and no undefined-behaviour message over each case's first frames (N5.2h: Qt 6.12.0 set
           sampler state on the multisampled textures the resolves read, GL_INVALID_ENUM; gl_sampler_state.h).
  shafts   (each API) N5.5's composite with light shafts (shafts_composite_check.py): each API's frames and
           the program's description, Vulkan against OpenGL.
  declared_fade (each API) N5.3's overlay composite at "fade": "none" (n53_core_check.py): the declared, plain and
           doubled-fade (control) programs at 1, 2 and 4 samples and fades 1, 0.5, 0, judged analytically.
  depth_clear (each API) N5.3's depth-clear entry (n53_core_check.py): the clear, the frag-depth wipe and the clear
           left out (control) at 1, 2 and 4 samples, the frame and the other target's colour judged by quarters; then
           each form's GPU time at 4K.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/post_stage_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\SRPSS_Keep\\vulkan_validation_layers
  [--apis opengl vulkan] [--rounds parity gate rest steady retire barriers cost] [--label n34_post_stages]
Evidence: .artifacts/evidence/native_core/n3_4/<date>_<label>/ (summary.json; sheet_<case>.png). Exit 0 for PASS,
1 for FAIL; the verdict is the last printed line ("N34 VERDICT PASS" or "N34 VERDICT FAIL: ...").
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass, field, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import vk_validation  # noqa: E402  (native/core/python)
import host_check  # noqa: E402
import scene_target_check as stc  # noqa: E402
from tools import pixel_tolerance as pt  # noqa: E402

APIS = ("opengl", "vulkan")
ROUNDS = ("parity", "gate", "rest", "steady", "retire", "barriers", "cost")
ALONE_ROUNDS = ("defocus_cost", "showcase", "big_frames", "defocus_draws", "defocus_boundaries", "accounting",
                "gl_errors", "shafts", "declared_fade", "depth_clear")
GL_ERROR_FRAMES = 4                # a case's first frame (its textures' first binds), a record after a change, two more
CHILD_TIMEOUT_S = 2400
MARGIN = stc.MARGIN
CARD = (640, 384)                  # bucket-aligned
UNALIGNED = (600, 350)             # within one bucket: the near layer's allocation is larger than the card
BAND = 0.05                        # the first disc's partial-coverage bands (vUv: about 19 rows each)
HALF_ULP = stc.HALF_ULP
# Coverage stored inverted (c' = a + c(1 - a), clear 0) against the textbook revealage (r' = r(1 - a), clear 1): each
# blend rounds into float16 once, so after three layers the two differ by at most a few ulps of the larger value.
COVERAGE_ULPS = 3
FRAME_RULE_B = pt.Tolerance("post stages frame, rule (b)", masked_level=1)
# Rule (b) admits 36 texels a texture at up to 3 units (the edge class's level), isolated or on an edge: the two
# backends' fp32 sin() differ in the last bits, and on the Oscilloscope trace's steep edge that is up to 3 float16 ulps
# of its emission (measured: 17 texels at 2 and 7 at 3 of 827 differing, with the trace's vUv quantised to the pixel
# grid, which took the interpolation's share out: 5 ulps before). Measured worst 24, times 1.5.
TEXTURE_RULE_B = pt.Tolerance("post stages texture, rule (b)", masked_level=1, tie_pixels=36, tie_level=3,
                              edge_class=True)
# The defocus gather's unit on the texels it blends (in float16 ulps): its 96 bilinear taps land at mirrored subtexel
# positions in the core (rows top first) and the hardware's 8-bit subtexel weights round each apart; measured worst
# 4.84 ulps (OpenGL against Python, the highlight and the disc's edge).
DEFOCUS_ULPS = 5
FLOAT_FLOOR = 2.0 ** -8
REST_FRAMES = 4
STEADY_SECONDS = 60.0
BARRIER_RECORDS = 30
CONTROL_RECORDS = 12
COST_HOSTS = ((2560, 1440), (3840, 2160))
COST_FRAMES = 240
_ALLOWED_ENV: set[str] = set()

# The validation phases whose finding is expected (each control's own): how each is recognised (an id or a text in the
# message; none: any error), whether it is required (False: reported only, the layer cannot show it, see the bloom
# prime's note in D17's As built), and the text that places it (the transparency run's own depth load: EB's
# transparency target holds accumulation, coverage and the borrowed emission, so its depth is attachment 3).
CONTROL_PHASES = {
    "n34 control depth prime": {"expect": ("SYNC-HAZARD-READ-AFTER-WRITE",), "required": True,
                                "placed": "depth aspect of attachment 3"},
    "n34 control bloom prime": {"expect": ("SYNC-HAZARD-READ-AFTER-WRITE",), "required": False, "placed": None},
    "n34 control bloom same texture": {"expect": (), "required": True, "placed": None},
    # The defocus run reads the layer in its vertex (sprites) and fragment (gather) stages; without the core's chain
    # QRhi's next barrier on the layer (generateMips) leaves the fragment reads unordered (targets.h chainShaderReads).
    "n34 control read chain": {"expect": ("SYNC-HAZARD-WRITE-AFTER-READ",), "required": True, "placed": "near."},
    "n34 control no independent blend": {"expect": ("independentBlend", "00605"), "required": True, "placed": None},
}


def _ps():
    import post_stages

    return post_stages


# --------------------------------------------------------------------------------------------------- the cases

@dataclass(frozen=True)
class Case:
    name: str
    scene: str
    card: tuple[int, int] = CARD
    samples: int = 1
    order: tuple[int, ...] = (1, 2, 3)
    band: float = 0.0
    variant: str = "full"
    controls: tuple[str, ...] = ()
    changes: dict = field(default_factory=dict)
    capture: bool = True                # the EB scene's capture step (the cost split's no-capture variants drop it)


DARK = {"u_back_emission": 0.0, "u_l1_light": [0.0, 0.0, 0.0, 3.0], "u_l2_light": [0.0, 0.0, 0.0, 5.0]}

CASES = (
    Case("eb_1x", "eb"),
    Case("eb_4x", "eb", samples=4),
    Case("eb_reversed_1x", "eb", order=(3, 2, 1)),
    Case("eb_band_4x", "eb", samples=4, band=BAND),
    Case("eb_band_4x_first_sample", "eb", samples=4, band=BAND, controls=("transparency_first_sample",)),
    Case("eb_unaligned_1x", "eb", card=UNALIGNED),
    Case("eb_dark_1x", "eb", changes=DARK),
    Case("osc_1x", "osc", changes={"u_hdr_exposure": 0.0}),
    Case("tiles_1x", "tiles"),
    Case("tiles_4x", "tiles", samples=4),
    Case("solo_1x", "solo"),
    Case("solo_fallback_1x", "solo", controls=("blend_formats_missing",)),
)
CASE = {c.name: c for c in CASES}
#: A setting each scene changes to force a record (and back).
BUMP = {"eb": "u_back_gain", "osc": "u_bloom_strength", "tiles": "u_tile_glow", "solo": "u_solo_edge"}


def build(case: Case, packs: dict):
    ps = _ps()
    options = {}
    if case.scene == "eb":
        options = {"samples": case.samples, "variant": case.variant, "order": case.order, "capture": case.capture}
    elif case.scene in ("tiles", "solo"):
        options = {"samples": case.samples}
    passes, targets = ps.program(case.scene, packs, **options)
    changes = dict(case.changes)
    if case.band:
        changes["u_l1_band"] = float(case.band)
    return passes, targets, ps.values_for(passes, None, **changes)


# --------------------------------------------------------------------------------------------------- native scenes

def _host(core, card=CARD):
    return core.hidden_host(card[0] + 2 * MARGIN, card[1] + 2 * MARGIN)


def _frame(host, card):
    from dataclasses import asdict

    from composite_analysis import frame_rows

    rows = frame_rows(asdict(host.read()))
    return rows[MARGIN:MARGIN + card[1], MARGIN:MARGIN + card[0]].copy()


def _entry(array, card, fmt="rgba8"):
    return {"array": array, "content": tuple(card), "size": (array.shape[1], array.shape[0]), "samples": 1,
            "format": fmt}


def _controls(core, names, on: bool) -> None:
    for name in names:
        if not core.module.stage_control(name, bool(on)):
            raise RuntimeError(f"unknown stage control {name!r}")


def _close(scene, host, app) -> None:
    scene.close(app)
    host.frames(2)
    host_check._flush_deletes(app)


def _live(core) -> dict:
    return core.composite_live()


STAGE_KEYS = ("stage_bloom_chains", "stage_defocus_steps", "stage_textures", "stage_bytes", "stage_pipelines")
RECORD_KEYS = ("stage_bloom_records", "stage_defocus_records", "stage_transparency_resolves", "stage_generated_mips")


def run_case(core, engine, app, host, packs: dict, case: Case, *, repeat: bool = False) -> dict:
    """One case's targets and frame (and, ``repeat``, the same record drawn again after a change and back)."""
    _controls(core, case.controls, True)
    try:
        passes, targets, values = build(case, packs)
        scene = stc.Scene(core, engine, host, case.card, 1.0, packs, passes=passes, targets=targets, settings=values)
        try:
            textures = scene.targets(app)
            textures["frame"] = _entry(_frame(host, case.card), case.card)
            state = scene.mode.state()
            again = None
            if repeat:
                bump = BUMP[case.scene]
                scene.mode.settings(dict(values, **{bump: values[bump] * 0.9}))
                scene.targets(app)
                scene.mode.settings(values)
                again = scene.targets(app)
                again["frame"] = _entry(_frame(host, case.card), case.card)
        finally:
            _close(scene, host, app)
    finally:
        _controls(core, case.controls, False)
    return {"textures": textures, "state": state, "again": again}


def _state_facts(state: dict) -> dict:
    targets = state.get("scene_targets") or {}
    return {"error": state.get("content_failure") if state.get("content_failing") else "",
            "refusal": state.get("last_refusal") or "", "fallbacks": targets.get("transparency_fallbacks"),
            "records": state.get("records")}


def _effective_sample_counts(state: dict) -> dict:
    # A deliberately refused program has already released its targets. Gate checks below still require
    # the expected owner count; unrelated refusal cases can report the empty allocation honestly.
    return {t["name"]: t["effective_samples"] for t in (state.get("scene_targets") or {}).get("targets", ())}


# --------------------------------------------------------------------------------------------------- comparisons

def _rgb(entry):
    return entry["array"][..., :3]


def judge_texture(candidate: dict, reference: dict, tolerance, unit=None) -> dict:
    """``stc.judged`` (RGBA8 in levels with the reference's translucent texels as the mask; a float texture in float16
    ulps, every texel in the mask), with the largest float difference beside it. ``unit`` (a float texture only): each
    texel's unit in ulps (``DEFOCUS_ULPS`` on the reference's defocus-blended texels, 1 elsewhere)."""
    import numpy as np

    if candidate["format"] == "rgba8" or candidate["array"].shape != reference["array"].shape:
        return stc.judged(candidate, reference, tolerance)
    fx = np.asarray(candidate["array"], dtype=np.float64)
    fy = np.asarray(reference["array"], dtype=np.float64)
    invalid = {"candidate": int((~np.isfinite(fx)).sum()), "reference": int((~np.isfinite(fy)).sum())}
    shape = fx.shape[:2] if fx.ndim == 3 else fx.shape
    if not any(invalid.values()):
        units = float_units(fx, fy)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            delta = np.ceil(units / (1.0 if unit is None else unit))
        invalid["delta"] = int((~np.isfinite(delta)).sum())
    else:
        invalid["delta"] = 0
    if any(invalid.values()):
        result = pt.judge_delta(np.zeros(shape, dtype=np.int64), tolerance, mask=np.ones(shape, bool))
        result["pass"] = False
        result["reasons"].append(f"nonfinite float comparison: {invalid}")
        result.update(invalid_counts=invalid, max_abs=None, max_ulps=None)
        return result
    # Saturate only values beyond any meaningful tolerance before integer conversion.
    delta = np.clip(delta, -float(2**62), float(2**62)).astype(np.int64)
    limit = np.finfo(np.float64).max
    edges = pt.content_edges(np.clip(fy, -limit / 1024.0, limit / 1024.0) * 255.0, tolerance.edge_contrast)
    result = pt.judge_delta(delta, tolerance, mask=np.ones(delta.shape, bool), edges=edges)
    with np.errstate(over="ignore"):
        diff = np.minimum(np.abs(fx - fy), limit)
    result["invalid_counts"] = invalid
    result["max_abs"] = float(diff.max()) if diff.size else 0.0
    result["max_ulps"] = round(float(units.max()), 3) if units.size else 0.0
    return result


def float_units(a, b):
    """Per texel (largest channel), the difference in float16 ulps of the larger value, the value floored at
    ``FLOAT_FLOOR``: light under 1/256 of a unit is below one 8-bit output step at any gain up to 1, and there the
    harness fragments' smoothstep tails cancel catastrophically in fp32, differently per compiler and backend."""
    import numpy as np

    fx, fy = np.asarray(a, np.float64), np.asarray(b, np.float64)
    scale = np.maximum(np.maximum(np.abs(fx), np.abs(fy)), FLOAT_FLOOR)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        difference = np.abs(fx - fy)
        units = np.where(np.isfinite(difference), difference / (scale * HALF_ULP),
                         np.abs(fx / scale - fy / scale) / HALF_ULP)
    return units.max(axis=2) if units.ndim == 3 else units


def _allocation_mask(content_mask, entry: dict):
    """A content-sized mask placed where the content lies in ``entry``'s allocation (image rows [H-h, H), columns
    [0, w): D14 point 2)."""
    import numpy as np

    rows, cols = entry["array"].shape[:2]
    full = np.zeros((rows, cols), bool)
    h, w = content_mask.shape
    full[rows - h:, :w] = content_mask
    return full


def judge_frame(candidate: dict, reference: dict, mask, tolerance) -> dict:
    return pt.judge(_rgb(candidate), _rgb(reference), tolerance, mask=mask)


def _grid(card):
    import numpy as np

    width, height = card
    vx = (np.arange(width) + 0.5) / width
    vy = 1.0 - (np.arange(height) + 0.5) / height                 # vUv.y per content row (top first)
    return np.meshgrid(vx, vy)


def _layer_geometry(card, values: dict, n: int):
    """Disc ``n``'s pixels (inside), its visibility against the backdrop's depth, and a guard band round its edges."""
    import numpy as np

    ps = _ps()
    vx, vy = _grid(card)
    cx, cy, radius, depth = values[f"u_l{n}_disc"]
    distance = np.hypot((vx - cx) * ps.ASPECT, vy - cy)
    inside = distance <= radius
    backdrop = np.where(vx <= values["u_back_edge"],
                        values["u_back_near"] + (values["u_back_far"] - values["u_back_near"]) * vx, 1.0)
    visible = inside & (depth < backdrop)
    pixel = 1.0 / card[1]
    guard = (np.abs(distance - radius) > 1.5 * pixel) & (np.abs(backdrop - depth) > 2e-3) & (
        np.abs(vx - values["u_back_edge"]) > 1.5 / card[0])
    return inside, visible, guard


def coverage_analytic(native: dict, values: dict, card) -> dict:
    """D17 choice B: the stored coverage (c' = a + c(1 - a) from 0) is the textbook revealage's complement
    (1 - prod(1 - a)) over the visible discs, within ``COVERAGE_ULPS`` float16 ulps of the larger value."""
    import numpy as np

    keep = np.ones(card[::-1], bool)
    reveal = np.ones(card[::-1])
    for n in (1, 2, 3):
        _inside, visible, guard = _layer_geometry(card, values, n)
        keep &= guard
        reveal = np.where(visible, reveal * (1.0 - values[f"u_l{n}_colour"][3]), reveal)
    expected = 1.0 - reveal
    got = stc._content(native["glass.coverage"]).astype(np.float64)
    bound = np.maximum(np.abs(got), np.abs(expected)) * (COVERAGE_ULPS * HALF_ULP) + 1e-6
    error = np.abs(got - expected)
    facts = {"max_error": float(error[keep].max()), "pixels_judged": int(keep.sum()),
             "pixels_covered": int((expected > 0)[keep].sum()), "past_bound": int((error > bound)[keep].sum()),
             "layers_max": float(expected.max())}
    ok = facts["past_bound"] == 0 and facts["pixels_covered"] > 0
    return {"pass": bool(ok), "bound_ulps": COVERAGE_ULPS, **facts}


def band_masks(card, values: dict, band: float):
    """The first disc's two partial-coverage bands where it is visible (the per-sample proof's pixels), and the rows
    and pixels judged (one row from each band edge and the disc's guard band left out)."""
    import numpy as np

    _inside, visible, guard = _layer_geometry(card, values, 1)
    vx, vy = _grid(card)
    below = values["u_l1_disc"][1] - vy
    first = visible & (below > 0.0) & (below <= band)
    second = visible & (below > band) & (below <= 2.0 * band)
    pixel = 1.0 / card[1]
    for edge in (0.0, band, 2.0 * band):
        guard &= np.abs(below - edge) > 1.5 * pixel
    return first, second, guard


def per_sample_analytic(native: dict, control: dict, values: dict, card) -> dict:
    """D17 choice C: the control of the per-sample resolve (every sample reads sample 0) is wrong exactly in the bands: differing from the per-sample frame in them and nowhere
    else."""
    import numpy as np

    first, second, guard = band_masks(card, values, BAND)
    bands = (first | second) & guard
    colour = stc._content(native["scene.colour"]).astype(np.float64)[..., :3]
    wrong = np.abs(stc._content(control["scene.colour"]).astype(np.float64)[..., :3] - colour).max(axis=2) > 1e-3
    facts = {"band_pixels": int(bands.sum()), "control_wrong_in_bands": int((wrong & bands).sum()),
             "control_wrong_elsewhere": int((wrong & ~(first | second) & guard).sum())}
    ok = facts["band_pixels"] > 0 and facts["control_wrong_in_bands"] == facts["band_pixels"] and \
        facts["control_wrong_elsewhere"] == 0
    return {"pass": bool(ok), **facts}


def order_analytic(forward: dict, reversed_: dict) -> dict:
    """Two draw orders of the discs: the accumulation and coverage within half-float rounding (2 ulps), the frame
    within one level."""
    import numpy as np

    facts = {}
    ok = True
    for key in ("glass.accum", "glass.coverage", "scene.colour"):
        a, b = forward[key]["array"].astype(np.float64), reversed_[key]["array"].astype(np.float64)
        units = np.abs(a - b) / (np.maximum(np.abs(a), np.abs(b)) * HALF_ULP + 1e-7)
        facts[key] = {"max_ulps": float(units.max()), "differing": int((np.abs(a - b) > 0).sum())}
        ok = ok and facts[key]["max_ulps"] <= 2.0
    diff = pt.levels(_rgb(forward["frame"]), _rgb(reversed_["frame"]))
    facts["frame"] = {"max_level": int(diff.max()), "differing": int((diff > 0).sum())}
    ok = ok and facts["frame"]["max_level"] <= 1
    return {"pass": bool(ok), **facts}


def hdr_and_glow_analytic(eb: dict, dark: dict) -> dict:
    """Light past 1 kept until the tone map (the scene's colour); no glow without emission (with every emission at
    0 the emission holds 0 and the frame is 0 wherever the scene is empty: no glow, no dither)."""
    import numpy as np

    colour = stc._content(eb["scene.colour"]).astype(np.float64)
    emission = stc._content(dark["scene.emission"]).astype(np.float64)
    empty = stc._content(dark["scene.colour"]).astype(np.float64)[..., 3] == 0.0
    frame = dark["frame"]["array"][..., :3]
    facts = {"scene_colour_max": float(colour[..., :3].max()), "dark_emission_max": float(np.abs(emission).max()),
             "dark_empty_pixels": int(empty.sum()), "dark_empty_lit": int((frame.max(axis=2) > 0)[empty].sum())}
    ok = (facts["scene_colour_max"] > 1.5 and facts["dark_emission_max"] == 0.0 and facts["dark_empty_pixels"] > 0
          and facts["dark_empty_lit"] == 0)
    return {"pass": bool(ok), **facts}


MASKS = ("frame", "frame_mask", "defocus_mask")


def _textures_judged(a: dict, b: dict, tolerance, *, defocus=None) -> dict:
    """Each texture both sets hold, judged; ``defocus`` (content-sized): the defocus-blended texels, judged in units of
    ``DEFOCUS_ULPS`` on the scene's colour."""
    import numpy as np

    out = {}
    for key, entry in a.items():
        if key in MASKS or key not in b or key.endswith(("capture_colour", "capture_depth")):
            continue
        reference = b[key]
        unit = None
        if defocus is not None and key == "scene.colour" and entry["format"] != "rgba8":
            unit = np.where(_allocation_mask(defocus, entry), float(DEFOCUS_ULPS), 1.0)
        out[key] = judge_texture(entry, reference, tolerance, unit)
    return out


def _odd_source(frames: dict, key: str) -> bool:
    """Whether the mip level ``key`` ("<target>.<attachment>@<level>") descends from a level with an odd side (it, or
    a level it was made from, halved an odd-sized one)."""
    base_key = key.split("@")[0]
    level = int(key.split("@")[1]) if "@" in key else 0
    if level == 0 or base_key not in frames:
        return False
    width, height = frames[base_key]["size"]
    return any(side > 1 and side % 2 == 1 for k in range(level)
               for side in (max(1, width >> k), max(1, height >> k)))


def cross_compare(out: Path) -> dict:
    """Rule (b) (Vulkan against OpenGL) and the analytic checks on each API's frames."""
    gl, vk = stc._load(out, "post_opengl"), stc._load(out, "post_vulkan")
    result: dict = {"rule_b": {}, "analytic": {}}
    # Rule (b).
    if gl and vk:
        ok = True
        for case in CASES:
            if case.name not in gl or case.name not in vk:
                continue
            a, b = vk[case.name], gl[case.name]
            mask = b["frame_mask"]["array"].astype(bool)
            defocus = b["defocus_mask"]["array"].astype(bool) if "defocus_mask" in b else None
            frame = judge_frame(a["frame"], b["frame"], mask, FRAME_RULE_B)
            textures = _textures_judged(a, b, TEXTURE_RULE_B, defocus=defocus)
            # Choice G: QRhi's generateMips is a linear blit on Vulkan and the driver's own filter on OpenGL; they
            # agree wherever a level halves an even-sized one (the 64 px bucket makes levels 1 to 6 such), while a
            # level made from an odd-sized one is implementation-defined (GL 4.6 section 8.14.4): reported apart.
            odd = {k: textures.pop(k) for k in list(textures) if k.startswith("near.") and _odd_source(a, k)}
            if odd:
                odd["pass"] = True
                textures["odd_source_levels_reported"] = odd
            judged = {"frame": frame, **textures}
            gated = case.samples == 1
            case_ok = all(v.get("pass") for v in judged.values()) if gated else True
            mips = {k: {"pass": v.get("pass"), "max_level": v.get("max_level"), "differing": v.get("differing"),
                        "size": list(a[k]["size"])} for k, v in textures.items() if k.startswith("near.")}
            result["rule_b"][case.name] = {"pass": case_ok, "gated": gated, "judged": judged, "mips": mips}
            ok = ok and case_ok
        result["rule_b"]["pass"] = ok
        result["rule_b"]["bounds"] = {"frame": FRAME_RULE_B.bound(), "texture": TEXTURE_RULE_B.bound()}
    else:
        result["rule_b"] = {"pass": False, "error": "a frame set is missing"}
    # Analytic, per API.
    eb_values = _ps().values_for(build(CASE["eb_1x"], {k: b"" for k in _ps().texts()})[0])
    for api, frames in (("opengl", gl), ("vulkan", vk)):
        if not frames:
            continue
        checks = {}
        try:
            checks["coverage_inverted_is_the_textbook_revealage"] = coverage_analytic(
                frames["eb_1x"], eb_values, CARD)
            checks["two_orders_agree"] = order_analytic(frames["eb_1x"], frames["eb_reversed_1x"])
            checks["hdr_kept_and_no_glow_without_emission"] = hdr_and_glow_analytic(frames["eb_1x"],
                                                                                   frames["eb_dark_1x"])
            band_values = dict(eb_values, u_l1_band=BAND)
            checks["per_sample_resolve"] = per_sample_analytic(
                frames["eb_band_4x"], frames["eb_band_4x_first_sample"], band_values, CARD)
        except Exception:
            checks["error"] = {"pass": False, "error": traceback.format_exc()}
        result["analytic"][api] = {"pass": all(v.get("pass") for v in checks.values()), "checks": checks}
    result["analytic"]["pass"] = bool(result["analytic"]) and all(
        v.get("pass") for k, v in result["analytic"].items() if k != "pass")
    return result


# --------------------------------------------------------------------------------------------------- native rounds

def _masks(core, engine, app, host, packs: dict, case: Case, textures: dict) -> dict:
    """Where the case's frame is blended, from the case itself: its translucent pixels, its transparent layers, and what
    its glow and its defocus step change (the same case drawn without each), widened by a pixel. Everywhere else the
    two backends must agree exactly."""
    import numpy as np

    def widened(changed):
        return pt._neighbourhood(changed.astype(np.uint8), np.maximum).astype(bool)

    def without(key: str, **drop):
        plain = run_case(core, engine, app, host, packs, replace(case, **drop))["textures"]
        there, here = plain[key], textures[key]
        cut = stc._content if key != "frame" else (lambda entry: entry["array"][..., :3])
        return widened((cut(there) != cut(here)).any(axis=2))

    colour = "solo.colour" if case.scene == "solo" else "scene.colour"
    alpha = stc._content(textures[colour])[..., 3]
    mask = (alpha > 0) & (alpha < (255 if textures[colour]["format"] == "rgba8" else 1.0))
    for key in ("glass.coverage", "solo_glass.coverage"):
        if key in textures:
            mask |= widened(stc._content(textures[key]) > 1.0 / 1024.0)
    if case.scene != "solo":
        mask |= without("frame", changes=dict(case.changes, u_bloom_strength=0.0))
    masks = {}
    if case.scene == "eb":
        defocus = without("scene.colour", variant="no_defocus")
        masks["defocus_mask"] = _entry(defocus.astype(np.uint8), case.card, "mask")
        mask |= defocus
    masks["frame_mask"] = _entry(mask.astype(np.uint8), case.card, "mask")
    return masks


def round_parity(core, engine, app, api: str, packs: dict, out: Path) -> dict:
    checks, facts, frames = {}, {}, {}
    host = _host(core)
    try:
        for case in CASES:
            run = run_case(core, engine, app, host, packs, case, repeat=case.samples > 1)
            frames[case.name] = run["textures"]
            facts[case.name] = _state_facts(run["state"])
            checks[f"{case.name}_drew"] = not facts[case.name]["error"] and \
                int(run["textures"]["frame"]["array"][..., :3].max()) > 0
            if run["again"] is not None:
                same = {k: bool((run["again"][k]["array"] == v["array"]).all()) for k, v in run["textures"].items()
                        if k in run["again"]}
                facts[case.name]["repeat_exact"] = same
                checks[f"{case.name}_repeats_exactly"] = all(same.values())
            if case.name == "solo_fallback_1x":
                checks["solo_fallback_recorded"] = len(facts[case.name]["fallbacks"] or []) == 1
            elif case.scene in ("eb", "solo"):
                checks[f"{case.name}_admitted"] = not facts[case.name]["fallbacks"]
            if api == "opengl":        # rule (b) judges Vulkan against it
                frames[case.name].update(_masks(core, engine, app, host, packs, case, run["textures"]))
    finally:
        host.close()
        host_check._flush_deletes(app)
    stc._save(out, f"post_{api}", frames)
    _sheets(out, api, frames)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_gate(core, engine, app, api: str, packs: dict) -> dict:
    """The gate's fallbacks by control, each recorded once over several records; a program without stages holds no
    stage object."""
    checks, facts = {}, {}
    host = _host(core)

    def records(case: Case, count: int = 6) -> dict:
        _controls(core, case.controls, True)
        try:
            passes, targets, values = build(case, packs)
            before = _live(core)
            scene = stc.Scene(core, engine, host, case.card, 1.0, packs, passes=passes, targets=targets,
                              settings=values)
            try:
                try:
                    textures = scene.targets(app)
                except RuntimeError:
                    textures = {}             # a refused program draws nothing: no readback (its state says why)
                bump = BUMP[case.scene]
                for i in range(count):
                    scene.mode.settings(dict(values, **{bump: values[bump] * (0.9 if i % 2 == 0 else 1.0)}))
                    host.frames(1)
                state = scene.mode.state()
                held = _live(core)
                frame = _frame(host, case.card)
            finally:
                _close(scene, host, app)
        finally:
            _controls(core, case.controls, False)
        return {"state": _state_facts(state), "names": sorted(textures),
                "effective_samples": _effective_sample_counts(state),
                "supported_samples": (state.get("scene_targets") or {}).get("supported_samples", []),
                "fallbacks_counted": held["stage_fallbacks"] - before["stage_fallbacks"],
                "stage_textures": held["stage_textures"], "frame_max": int(frame[..., :3].max())}

    try:
        solo = records(Case("solo_formats", "solo", controls=("blend_formats_missing",)))
        facts["solo_formats_missing"] = solo
        checks["formats_missing_one_attachment_owner_falls_back_once"] = (
            len(solo["state"]["fallbacks"] or []) == 1 and "COLOR_ATTACHMENT_BLEND" in solo["state"]["fallbacks"][0]
            and solo["fallbacks_counted"] == 1 and not solo["state"]["error"] and solo["frame_max"] > 0
            and not any(n.startswith("solo_glass.") for n in solo["names"]))
        eb = records(Case("eb_formats", "eb", controls=("blend_formats_missing",)))
        facts["eb_formats_missing"] = eb
        checks["formats_missing_eb_shape_falls_back_once"] = (
            len(eb["state"]["fallbacks"] or []) == 1 and eb["fallbacks_counted"] == 1 and not eb["state"]["error"]
            and eb["frame_max"] > 0 and not any(n.startswith("glass.") for n in eb["names"]))
        shading = records(Case("solo_shading_4x", "solo", samples=4, controls=("sample_shading_missing",)))
        facts["sample_shading_missing_4x"] = shading
        checks["sample_shading_missing_falls_back_at_4x"] = (
            len(shading["state"]["fallbacks"] or []) == 1 and "sampleRateShading" in shading["state"]["fallbacks"][0]
            and shading["fallbacks_counted"] == 1 and not shading["state"]["error"]
            and shading["effective_samples"].get("solo") == 4)
        single = records(Case("solo_shading_1x", "solo", controls=("sample_shading_missing",)))
        facts["sample_shading_missing_1x"] = single
        checks["sample_shading_missing_admits_1x"] = not single["state"]["fallbacks"] and single["fallbacks_counted"] == 0
        admitted = records(Case("solo_admitted", "solo"))
        facts["solo_admitted"] = admitted
        checks["admitted_records_no_fallback"] = not admitted["state"]["fallbacks"] and admitted["fallbacks_counted"] == 0
        # The gate follows the same device clamp as allocation, including its generation when a control changes.
        _controls(core, ("sample_shading_missing",), True)
        try:
            passes, targets, values = build(Case("solo_shading_clamp_changes", "solo", samples=4), packs)
            scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
            try:
                # Same item/program and stage controls: only the canonical sample-count generation changes.
                removed = [n for n in admitted["supported_samples"] if n > 1]
                for phase, excluded, expected in (("before", [], 4), ("clamped", removed, 1), ("restored", [], 4)):
                    core.scene_sample_counts_control(excluded)
                    scene.targets(app)
                    state = scene.mode.state()
                    gate = _state_facts(state)
                    counts = _effective_sample_counts(state)
                    facts[f"sample_shading_missing_clamp_{phase}"] = {"state": gate, "effective_samples": counts}
                    checks[f"sample_shading_missing_clamp_{phase}"] = (
                        not gate["error"] and counts.get("solo") == expected
                        and (bool(gate["fallbacks"]) if expected > 1 else not gate["fallbacks"])
                        and (expected > 1 or counts.get("solo_glass") == 1))
            finally:
                _close(scene, host, app)
        finally:
            core.scene_sample_counts_control([])
            _controls(core, ("sample_shading_missing",), False)
        # The defocus read level's cap (the lead, 15 Nov): at the cap drawn, one past it refused with its reason.
        from rendering.native.scene_targets import bucket_pixels

        cap = _ps().read_level_cap((bucket_pixels(CARD[0]), bucket_pixels(CARD[1])))
        at_cap = records(Case("eb_level_cap", "eb", changes={"u_defocus_level": cap}), 2)
        past_cap = records(Case("eb_level_past_cap", "eb", changes={"u_defocus_level": cap + 1}), 2)
        facts["defocus_read_level_cap"] = {"cap": cap, "at_cap": at_cap["state"], "past_cap": past_cap["state"]}
        checks["defocus_read_level_at_the_cap_drawn"] = not at_cap["state"]["error"] and at_cap["frame_max"] > 0
        checks["defocus_read_level_past_the_cap_refused"] = f"read level {cap + 1} is outside 0 to {cap}" in str(
            past_cap["state"]["error"])
        # A program without stages (an owner pass and a plain capture-free surface pass of N3.1's harness scene).
        st = stc._scene_module()
        with tempfile.TemporaryDirectory(prefix="srpss_n34_plain_") as scratch:
            plain = st.bake_all(Path(scratch))
            scene = stc.Scene(core, engine, host, CARD, 1.0, plain)
            try:
                scene.targets(app)
                live = _live(core)
            finally:
                _close(scene, host, app)
        facts["without_stages"] = {k: live.get(k) for k in STAGE_KEYS}
        checks["a_program_without_stages_holds_no_stage_object"] = all(live.get(k) == 0 for k in STAGE_KEYS)
    finally:
        host.close()
        host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_rest(core, engine, app, api: str, packs: dict) -> dict:
    host = _host(core)
    checks, facts = {}, {}
    try:
        passes, targets, values = build(CASE["eb_1x"], packs)
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        try:
            scene.targets(app)
            host.frames(2)
            before, live_before = scene.mode.state(), _live(core)
            host.frames(REST_FRAMES)
            scene.mode.update()
            host.frames(REST_FRAMES)
            after, live_after = scene.mode.state(), _live(core)
            scene.mode.settings(dict(values, u_back_gain=values["u_back_gain"] * 0.9))
            host.frames(2)
            control, live_control = scene.mode.state(), _live(core)
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    rest = {k: live_after[k] - live_before[k] for k in RECORD_KEYS}
    changed = {k: live_control[k] - live_after[k] for k in RECORD_KEYS}
    facts = {"records": [before.get("records"), after.get("records"), control.get("records")],
             "stage_records_at_rest": rest, "stage_records_after_a_change": changed,
             "objects_created_at_rest": live_after["stage_objects_created"] - live_before["stage_objects_created"]}
    checks["nothing_recorded_at_rest"] = after.get("records") == before.get("records") and all(
        v == 0 for v in rest.values()) and facts["objects_created_at_rest"] == 0
    checks["control_a_setting_change_records_every_stage"] = (control.get("records", 0) > after.get("records", 0)
                                                              and all(v > 0 for v in changed.values()))
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_steady(core, engine, app, api: str, packs: dict) -> dict:
    """A minute of records (a setting alternating each frame): no stage object created after the first records, and
    the process's private memory over the minute."""
    host = _host(core)
    checks, facts = {}, {}
    try:
        passes, targets, values = build(CASE["eb_4x"], packs)
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        try:
            scene.targets(app)
            for i in range(30):
                scene.mode.settings(dict(values, u_back_gain=values["u_back_gain"] + (0.01 if i % 2 else 0.0)))
                host.frames(1)
            before, counters_before = _live(core), core.process_counters()
            state_before = scene.mode.state()
            deadline = time.monotonic() + STEADY_SECONDS
            samples, i = [], 0
            while time.monotonic() < deadline:
                scene.mode.settings(dict(values, u_back_gain=values["u_back_gain"] + (0.01 if i % 2 else 0.0)))
                host.frames(1)
                i += 1
                if i % 200 == 0:
                    if sys.platform == "linux":
                        samples.append(core.process_counters())
                    else:
                        samples.append(round(core.process_counters().get("private_mib", 0.0), 2))
            after, counters_after = _live(core), core.process_counters()
            state_after = scene.mode.state()
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    facts = {"frames": i, "records": [state_before.get("records"), state_after.get("records")],
             "objects_created": after["stage_objects_created"] - before["stage_objects_created"],
             "stage_records": {k: after[k] - before[k] for k in RECORD_KEYS},
             # The render thread's record time of a program with stages (EB's shape at 4x, the card's size).
             "record_us_mean": (round((after["stage_record_ns"] - before["stage_record_ns"]) / 1e3
                                      / max(1, after["stage_records_timed"] - before["stage_records_timed"]), 2)
                                if "stage_record_ns" in after else None)}
    if sys.platform == "linux":
        measurements = host_check.process_measurements([counters_before, *samples, counters_after])
        facts["process_measurements"] = measurements
        checks["process_measurements_available"] = measurements["valid"]
    else:
        facts.update({"private_mib": [round(counters_before.get("private_mib", 0.0), 2),
                                     round(counters_after.get("private_mib", 0.0), 2)],
                      "private_mib_samples": samples})
        facts["private_mib_growth"] = round(facts["private_mib"][1] - facts["private_mib"][0], 2)
    checks["no_stage_object_created_over_the_minute"] = facts["objects_created"] == 0 and \
        facts["stage_records"]["stage_bloom_records"] > 0
    checks["no_python_thread_state_on_the_render_thread"] = bool(
        state_after.get("syncs_probed") and state_after.get("syncs_with_python_thread_state") == 0)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


ZERO_KEYS = STAGE_KEYS + ("scene_targets", "scene_target_textures", "scene_target_bytes")


def round_retire(core, engine, app, api: str, packs: dict) -> dict:
    checks, facts = {}, {}

    def snapshot() -> dict:
        live = _live(core)
        return {k: live.get(k) for k in ZERO_KEYS + ("stage_left_behind",)}

    def zero(s: dict) -> bool:
        return all(s.get(k) == 0 for k in ZERO_KEYS)

    host = _host(core)
    try:
        passes, targets, values = build(CASE["eb_1x"], packs)
        # Held, then a program without the stages on the live item, then a mode switch, then the destroy.
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        try:
            scene.targets(app)
            facts["held"] = snapshot()
            plain_passes, plain_targets, plain_values = build(Case("plain", "solo"), packs)
            plain_passes = (plain_passes[0], plain_passes[-1])
            plain_targets = (plain_targets[0],)
            scene.mode.program(plain_passes, _ps().values_for(plain_passes), targets=plain_targets)
            host.frames(3)
            facts["without_stages"] = snapshot()
            osc_passes, osc_targets, osc_values = build(CASE["osc_1x"], packs)
            scene.mode.program(osc_passes, osc_values, targets=osc_targets)
            host.frames(3)
            facts["switched_to_osc"] = snapshot()
        finally:
            _close(scene, host, app)
        facts["destroyed"] = snapshot()
        checks["held_while_drawn"] = (facts["held"]["stage_bloom_chains"] == 1 and facts["held"]["stage_defocus_steps"]
                                      == 1 and facts["held"]["stage_textures"] > 0
                                      and facts["held"]["scene_targets"] == 3)
        checks["a_program_without_stages_releases_them"] = all(
            facts["without_stages"][k] == 0 for k in STAGE_KEYS) and facts["without_stages"]["scene_targets"] == 1
        checks["a_mode_switch_keeps_only_what_the_new_program_declares"] = (
            facts["switched_to_osc"]["stage_bloom_chains"] == 1 and facts["switched_to_osc"]["stage_defocus_steps"] == 0
            and facts["switched_to_osc"]["scene_targets"] == 1)
        checks["destroy_leaves_nothing"] = zero(facts["destroyed"])
        # Destroyed mid-resize: the card changed, the item gone before a frame.
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        scene.targets(app)
        scene.resize(UNALIGNED)
        _close(scene, host, app)
        facts["destroyed_mid_resize"] = snapshot()
        checks["destroyed_mid_resize_leaves_nothing"] = zero(facts["destroyed_mid_resize"])
        # The skipped-release control: left behind and counted, then released at the next stage sync.
        _controls(core, ("skip_stage_release",), True)
        try:
            scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
            scene.targets(app)
            _close(scene, host, app)
            facts["control_skipped_release"] = snapshot()
        finally:
            _controls(core, ("skip_stage_release",), False)
        checks["control_skipped_release_is_counted"] = facts["control_skipped_release"]["stage_left_behind"] > 0
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        scene.targets(app)
        _close(scene, host, app)
        facts["after_the_control"] = snapshot()
        checks["the_control_leaves_nothing_after_it"] = zero(facts["after_the_control"]) and \
            facts["after_the_control"]["stage_left_behind"] == 0
    finally:
        host.close()
        host_check._flush_deletes(app)
    # The scene graph's invalidation: the host closed with the item alive.
    host = _host(core)
    scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
    try:
        scene.targets(app)
        host.close()
        host_check._flush_deletes(app)
        facts["host_closed"] = snapshot()
        checks["invalidation_releases_the_stages"] = zero(facts["host_closed"])
    finally:
        scene.mode.composite.destroy()
        host_check._drop_item(app, scene.root)
        host_check._flush_deletes(app)
    facts["end"] = snapshot()
    checks["nothing_left"] = zero(facts["end"])
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


ACCOUNTING_KEYS = STAGE_KEYS + ("stage_left_behind", "stage_environments")


def stage_accounting_verdict(actual: dict, baseline: dict, expected: dict) -> dict:
    """Exact ownership deltas; negative, missing or nonfinite counts never establish a baseline."""
    checks = {}
    for key in ACCOUNTING_KEYS:
        values = (actual.get(key), baseline.get(key), expected.get(key))
        valid = all(isinstance(value, (int, float)) and not isinstance(value, bool)
                    and math.isfinite(value) and value >= 0 and value == int(value) for value in values)
        checks[key] = valid and actual[key] == baseline[key] + expected[key]
    return {"pass": all(checks.values()), "checks": checks,
            "actual": {key: actual.get(key) for key in ACCOUNTING_KEYS},
            "baseline": {key: baseline.get(key) for key in ACCOUNTING_KEYS}, "expected_delta": expected}


def _stage_accounting_expected(stage: str, state: dict, values: dict, *, vulkan: bool = False) -> dict:
    from rendering.native.mode import BLOOM_LEVELS

    expected = dict.fromkeys(ACCOUNTING_KEYS, 0)
    name = "scene" if stage == "bloom" else "near"
    source = next(target for target in state["scene_targets"]["targets"] if target["name"] == name)
    width, height = source["allocation"]
    if stage == "bloom":
        expected.update(stage_bloom_chains=1, stage_textures=BLOOM_LEVELS,
                        stage_pipelines=1 + (2 * BLOOM_LEVELS - 1) + 3,
                        stage_bytes=sum(max(1, width >> level) * max(1, height >> level) * 8
                                        for level in range(1, BLOOM_LEVELS + 1)))
    else:
        level = int(values["u_defocus_level"])
        # Two samplers, three binding sets, three pipelines; on Vulkan the sprites' cull (a set and a pipeline) and the
        # gather's tiles (two of each) too, since this card's layer is whole tiles.
        expected.update(stage_defocus_steps=1, stage_textures=1,
                        stage_pipelines=2 + 3 + 3 + ((2 + 4) if vulkan else 0),
                        stage_bytes=max(1, width >> level) * max(1, height >> level) * 8)
    return expected


def _allocation_fault_case(core, engine, app, host, packs: dict, stage: str, control: str, attempt: int,
                           *, vulkan: bool, resize: bool = False, skipped_release: bool = False) -> dict:
    """Fail the real owner, close to baseline, then allocate/rebind/release successfully on the same QRhi."""
    zero = dict.fromkeys(ACCOUNTING_KEYS, 0)
    baseline = _live(core)
    checks = {"baseline_clear": stage_accounting_verdict(baseline, zero, zero)["pass"]}
    facts = {}
    case = Case("accounting", "tiles") if stage == "bloom" else Case("accounting", "eb", variant="no_bloom")
    passes, targets, values = build(case, packs)
    scene = None

    def fault(name, ordinal):
        if not core.module.stage_control(name, ordinal):
            raise RuntimeError(f"unknown stage fault control {name!r}")

    try:
        fault("fail_allocation", 0)
        fault("fail_build", 0)
        _controls(core, ("skip_stage_release",), False)
        if not resize:
            fault(control, attempt)
            _controls(core, ("skip_stage_release",), skipped_release)
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        if resize:
            scene.targets(app)
            populated = _stage_accounting_expected(stage, scene.mode.state(), values, vulkan=vulkan)
            checks["populated_before_resize"] = stage_accounting_verdict(_live(core), baseline, populated)["pass"]
            fault(control, attempt)
            scene.resize((768, 512))
        host.frames(3)                  # no readback is requested from a deliberately failed frame
        if control == "fail_build":     # a pipeline's create is a warm-up unit of a later record (ABI 53, 59)
            host_check.settle_build(app, host, scene.mode.composite)
        state, failed = scene.mode.state(), _live(core)
        facts["failure"] = {**_state_facts(state), "live": {key: failed.get(key) for key in ACCOUNTING_KEYS},
                            "build_failures": failed.get("stage_build_failures"),
                            "rebind_failures": failed.get("stage_rebind_failures")}
        checks["intended_create_failed_loudly"] = f"[harness {control}={attempt}]" in facts["failure"]["error"]
        if control == "fail_build":
            checks["actual_build_failure_reached"] = (
                failed["stage_build_failures"] - baseline["stage_build_failures"] == 1)
            checks["actual_rebind_failure_reached"] = (
                failed["stage_rebind_failures"] - baseline["stage_rebind_failures"] == int(resize))
        if skipped_release:
            level = (attempt - 1) // 2
            held = 3 * level + (1 if attempt % 2 else 3) if stage == "bloom" else (1 if attempt == 1 else 3)
            expected = {**zero, "stage_left_behind": held}
            facts["partial_skipped_release"] = stage_accounting_verdict(failed, baseline, expected)
            checks["partial_skipped_release_count_exact"] = facts["partial_skipped_release"]["pass"]
            checks["positive_retirement_rejects_partial_skipped_release"] = not stage_accounting_verdict(
                failed, baseline, zero)["pass"]
        _close(scene, host, app)
        scene = None
        fault("fail_allocation", 0)
        fault("fail_build", 0)
        _controls(core, ("skip_stage_release",), False)
        if not skipped_release:
            facts["released_after_failure"] = stage_accounting_verdict(_live(core), baseline, zero)
            checks["failure_releases_exactly_to_baseline"] = facts["released_after_failure"]["pass"]
        # A new content clears the skipped-release control's real held objects on this same QRhi, then allocates.
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        scene.targets(app)
        facts["successful_allocation"] = stage_accounting_verdict(
            _live(core), baseline, _stage_accounting_expected(stage, scene.mode.state(), values, vulkan=vulkan))
        checks["successful_allocation_accounts_all_owned_objects"] = facts["successful_allocation"]["pass"]
        before_resize = _live(core)
        before_state = scene.mode.state()
        scene.resize((768, 512))
        scene.targets(app)
        after_resize = _live(core)
        facts["resize_ownership_edges"] = {
            "before_created": before_resize["stage_objects_created"],
            "after_created": after_resize["stage_objects_created"],
            "before_rebinds": before_state.get("texture_jobs", {}).get("rebinds"),
            "after_rebinds": scene.mode.state().get("texture_jobs", {}).get("rebinds")}
        facts["successful_rebind"] = stage_accounting_verdict(
            after_resize, baseline, _stage_accounting_expected(stage, scene.mode.state(), values, vulkan=vulkan))
        checks["successful_rebind_accounts_all_owned_objects"] = facts["successful_rebind"]["pass"]
        checks["successful_resize_reuses_bindings_without_churn"] = (
            after_resize["stage_objects_created"] == before_resize["stage_objects_created"]
            and scene.mode.state().get("texture_jobs", {}).get("rebinds", -1)
            > before_state.get("texture_jobs", {}).get("rebinds", -1))
        _close(scene, host, app)
        scene = None
        facts["released_after_success"] = stage_accounting_verdict(_live(core), baseline, zero)
        checks["success_releases_exactly_to_baseline"] = facts["released_after_success"]["pass"]
    finally:
        fault("fail_allocation", 0)
        fault("fail_build", 0)
        _controls(core, ("skip_stage_release",), False)
        if scene is not None:
            _close(scene, host, app)
        if skipped_release and _live(core).get("stage_left_behind", 0) > baseline.get("stage_left_behind", 0):
            # Even an interrupted negative must reclaim its held wrappers while this QRhi is still alive.
            reclaim = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
            try:
                host.frames(3)
            finally:
                _close(reclaim, host, app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


#: N5.2c audit: an environment step's fail_allocation ordinals (no bloom or defocus step before it in a Cube Turn
#: run): its texture, its chain's bindings, its render target.
ENVIRONMENT_ATTEMPTS = (1, 2, 3)
#: An environment's build objects (stage_pipelines): its sampler, block, bindings and pipeline.
ENVIRONMENT_PIPELINES = 4


def _environment_expected(size) -> dict:
    """One environment held: its mipped RGBA8 texture (every level) and its four build objects."""
    expected = dict.fromkeys(ACCOUNTING_KEYS, 0)
    width, height, total = int(size[0]), int(size[1]), 0
    while True:
        total += width * height * 4
        if width == 1 and height == 1:
            break
        width, height = max(1, width // 2), max(1, height // 2)
    expected.update(stage_environments=1, stage_textures=1, stage_bytes=total, stage_pipelines=ENVIRONMENT_PIPELINES)
    return expected


def _environment_fault_case(core, engine, app, attempt: int) -> dict:
    """N5.2c audit: an environment step's create or bind failing in a real Cube Turn run on the background layer (the
    same fault count as the sync's), loudly, released to the baseline at the close; then the same run allocating every
    owned object and releasing them exactly."""
    import background_layer_check as blc
    import transition_route_check as trc
    from rendering.quick.scene3d.environment import environment_size

    zero = dict.fromkeys(ACCOUNTING_KEYS, 0)
    baseline = _live(core)
    checks = {"baseline_clear": stage_accounting_verdict(baseline, zero, zero)["pass"]}
    facts: dict = {}
    photos = [blc.processed(path, "fill", blc.DISPLAY) for path in trc.PHOTOS]
    run = trc.production_run("cube_turn_options", [image for image, _rows in photos], 1)

    def drawn(fail: int):
        if not core.module.stage_control("fail_allocation", fail):
            raise RuntimeError("unknown stage fault control 'fail_allocation'")
        host = blc._host(core, blc.WINDOW, 1.0)
        scene = blc.Scene(core, engine, host, 1.0, blc.DISPLAY, kind="layer")
        clock = trc.Clock()
        scene.layer._clock_ns = clock
        scene.present(photos[0][0])
        scene.settle()
        clock.at(run, 0.5)
        scene.layer.transition(run)
        scene.frames(3)
        return host, scene

    def closed(host, scene):
        scene.close(app)
        host.frames(2)
        host_check._flush_deletes(app)
        blc._close_host(app, host)

    host = scene = None
    try:
        host, scene = drawn(attempt)
        state = scene.mode_state()
        facts["failure"] = {**_state_facts(state), "live": {key: _live(core).get(key) for key in ACCOUNTING_KEYS}}
        checks["intended_create_failed_loudly"] = f"[harness fail_allocation={attempt}]" in facts["failure"]["error"]
        checks["environment_named"] = "environment step" in facts["failure"]["error"]
        closed(host, scene)
        host = scene = None
        core.module.stage_control("fail_allocation", 0)
        facts["released_after_failure"] = stage_accounting_verdict(_live(core), baseline, zero)
        checks["failure_releases_exactly_to_baseline"] = facts["released_after_failure"]["pass"]
        host, scene = drawn(0)
        scene.settle()
        expected = _environment_expected(environment_size(blc.DISPLAY))
        facts["successful_allocation"] = stage_accounting_verdict(_live(core), baseline, expected)
        checks["successful_allocation_accounts_all_owned_objects"] = facts["successful_allocation"]["pass"]
        closed(host, scene)
        host = scene = None
        facts["released_after_success"] = stage_accounting_verdict(_live(core), baseline, zero)
        checks["success_releases_exactly_to_baseline"] = facts["released_after_success"]["pass"]
    finally:
        core.module.stage_control("fail_allocation", 0)
        if scene is not None:
            closed(host, scene)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_accounting(core, engine, app, api: str, packs: dict) -> dict:
    """Allocation/binding faults use real owner paths; no synthetic counter mutation or pixel verdict."""
    cases = []
    for stage, attempts in (("bloom", (1, 2, 5, 6)), ("defocus", (1, 2))):
        for resize in (False, True):
            cases.extend((stage, "fail_allocation", attempt, resize, False) for attempt in attempts)
    for stage, attempts in (("bloom", (1, 4, 10)), ("defocus", (1, 4, 7))):
        cases.extend((stage, "fail_build", attempt, False, False) for attempt in attempts)
    cases.extend((stage, "fail_build", attempt, True, False)
                 for stage, attempts in (("bloom", (1, 4)), ("defocus", (1, 2))) for attempt in attempts)
    cases.extend((stage, "fail_allocation", attempt, False, True)
                 for stage, attempts in (("bloom", (1, 2, 5)), ("defocus", (1, 2))) for attempt in attempts)
    host = _host(core, (768, 512))
    results = {}
    try:
        for stage, control, attempt, resize, skipped in cases:
            label = f"{stage}_{control}_{attempt}_{'resize' if resize else 'cold'}{'_skip_release' if skipped else ''}"
            if api == "vulkan":
                core.set_vulkan_phase(f"n34 accounting {label}")
            results[label] = _allocation_fault_case(core, engine, app, host, packs, stage, control, attempt,
                                                    vulkan=api == "vulkan", resize=resize, skipped_release=skipped)
    finally:
        host.close()
        host_check._flush_deletes(app)
    for attempt in ENVIRONMENT_ATTEMPTS:          # N5.2c audit: the environment step's creates and bind
        label = f"environment_fail_allocation_{attempt}_cold"
        if api == "vulkan":
            core.set_vulkan_phase(f"n34 accounting {label}")
        try:
            results[label] = _environment_fault_case(core, engine, app, attempt)
        except Exception:
            results[label] = {"pass": False, "checks": {"ran": False}, "error": traceback.format_exc()}
    checks = {name: result["pass"] for name, result in results.items()}
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "cases": results}


def _records(core, engine, app, host, packs: dict, case: Case, count: int) -> dict:
    """``count`` consecutive records with no readback between them (a setting alternating)."""
    _controls(core, case.controls, True)
    try:
        passes, targets, values = build(case, packs)
        scene = stc.Scene(core, engine, host, case.card, 1.0, packs, passes=passes, targets=targets, settings=values)
        try:
            host.frames(2)
            bump = BUMP[case.scene]
            for i in range(count):
                scene.mode.settings(dict(values, **{bump: values[bump] * (0.9 if i % 2 == 0 else 1.0)}))
                host.frames(1)
            state = scene.mode.state()
        finally:
            _close(scene, host, app)
    finally:
        _controls(core, case.controls, False)
    return _state_facts(state)


def round_barriers(core, engine, app, api: str, packs: dict) -> dict:
    checks, facts = {}, {}
    vulkan = api == "vulkan"

    def phase(name: str) -> None:
        if vulkan:
            core.set_vulkan_phase(name)

    host = _host(core)
    try:
        phase("n34 barriers")
        for case in (CASE["eb_1x"], CASE["eb_4x"], CASE["osc_1x"], CASE["tiles_4x"], CASE["solo_1x"],
                     CASE["solo_fallback_1x"], Case("eb_band", "eb", samples=4, band=BAND)):
            facts[f"records_{case.name}"] = _records(core, engine, app, host, packs, case, BARRIER_RECORDS)
        if vulkan:
            # The depth prime: the scene drawn first with it (its depth created and settled), then records without it.
            # Within a record the only depth load after a sampled read is then the transparency run's (the capture
            # samples the owner's depth just before it, for the pass that reads its copy), so the phase's first finding
            # is that run's (the messenger keeps the first message of each id).
            passes, targets, values = build(CASE["eb_1x"], packs)
            with tempfile.TemporaryDirectory(prefix="srpss_look_depth_") as folder:
                look, small = stc._scene_module().depth_reader(Path(folder))
            after = next(i for i, p in enumerate(passes) if p.name == "capture") + 1
            passes, targets = (*passes[:after], look, *passes[after:]), (*targets, small)
            scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
            try:
                for i in range(3):
                    scene.mode.settings(dict(values, u_back_gain=values["u_back_gain"] * (0.9 if i % 2 else 1.0)))
                    host.frames(1)
                host_check.settle_build(app, host, scene.mode.composite)    # ABI 59: the build is made before the control's records
                phase("n34 control depth prime")
                core.scene_depth_prime_control(True)
                try:
                    for i in range(CONTROL_RECORDS):
                        scene.mode.settings(dict(values, u_back_gain=values["u_back_gain"] * (0.9 if i % 2 else 1.0)))
                        host.frames(1)
                finally:
                    core.scene_depth_prime_control(False)
                phase("n34 after controls")
                host.frames(2)
            finally:
                _close(scene, host, app)
            phase("n34 control bloom prime")
            facts["control_bloom_prime"] = _records(core, engine, app, host, packs,
                                                    Case("eb", "eb", controls=("skip_bloom_prime",)), CONTROL_RECORDS)
            phase("n34 control bloom same texture")
            facts["control_bloom_same_texture"] = _records(core, engine, app, host, packs,
                                                           Case("osc", "osc", controls=("bloom_same_texture",),
                                                                changes={"u_hdr_exposure": 0.0}), CONTROL_RECORDS)
            # The read chain: records each read back (the readback's transition of the layer is the barrier whose first
            # scope leaves the gather's reads out without the chain; generateMips' own transition does not show it).
            phase("n34 control read chain")
            _controls(core, ("skip_read_chain",), True)
            try:
                passes, targets, values = build(CASE["eb_1x"], packs)
                scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets,
                                  settings=values)
                try:
                    for i in range(4):
                        scene.mode.settings(dict(values, u_back_gain=values["u_back_gain"] * (0.9 if i % 2 else 1.0)))
                        scene.targets(app)
                finally:
                    _close(scene, host, app)
            finally:
                _controls(core, ("skip_read_chain",), False)
            phase("n34 after controls")
    finally:
        host.close()
        host_check._flush_deletes(app)
    if vulkan:
        # A device without independentBlend: the gate bypassed (the layer's finding), then with the gate.
        _controls(core, ("device_without_independent_blend",), True)
        try:
            phase("n34 control no independent blend")
            host = _host(core)
            try:
                _controls(core, ("skip_blend_gate",), True)
                try:
                    facts["control_no_independent_blend_solo"] = _records(core, engine, app, host, packs,
                                                                          CASE["solo_1x"], 4)
                    facts["control_no_independent_blend_eb"] = _records(core, engine, app, host, packs, CASE["eb_1x"], 4)
                finally:
                    _controls(core, ("skip_blend_gate",), False)
            finally:
                host.close()
                host_check._flush_deletes(app)
            phase("n34 gate no independent blend")
            host = _host(core)
            try:
                before = _live(core)
                solo = run_case(core, engine, app, host, packs, CASE["solo_1x"])
                after = _live(core)
                eb = _records(core, engine, app, host, packs, CASE["eb_1x"], 4)
            finally:
                host.close()
                host_check._flush_deletes(app)
        finally:
            _controls(core, ("device_without_independent_blend",), False)
            phase("n34 after the device control")
        solo_facts = _state_facts(solo["state"])
        facts["gate_no_independent_blend"] = {"solo": solo_facts, "solo_fallbacks_counted":
                                              after["stage_fallbacks"] - before["stage_fallbacks"], "eb": eb}
        checks["no_independent_blend_one_attachment_owner_falls_back_once"] = (
            len(solo_facts["fallbacks"] or []) == 1 and "independentBlend" in solo_facts["fallbacks"][0]
            and not solo_facts["error"] and int(solo["textures"]["frame"]["array"][..., :3].max()) > 0)
        checks["no_independent_blend_eb_shape_refused_by_the_per_attachment_check"] = (
            "per-attachment blending" in str(eb["error"]) and "independentBlend" in str(eb["error"]))
        facts["gate_no_independent_blend_solo_colour"] = {"max": int(solo["textures"]["solo.colour"]["array"].max())}
    checks["barrier_records_ran"] = True
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def split_validation(messages: dict) -> dict:
    """The validation summary outside the control phases (must be clean) and, per control phase, whether its expected
    finding was reported."""
    entries = messages.get("entries", [])
    rest_entries = [e for e in entries if (e.get("phase") or "") not in CONTROL_PHASES]
    rest = dict(messages, entries=rest_entries,
                errors=sum(int(e.get("count", 1)) for e in rest_entries if e.get("severity") == "error"),
                warnings=sum(int(e.get("count", 1)) for e in rest_entries if e.get("severity") == "warning"))
    summary = vk_validation.validation_summary(rest)
    controls = {}
    for phase, rule in CONTROL_PHASES.items():
        expected = rule["expect"]
        found = [e for e in entries if e.get("phase") == phase and e.get("severity") == "error"]
        ids = sorted({str(e.get("id")) for e in found})
        if expected:
            matching = [e for e in found
                        if any(x in str(e.get("id")) or x in str(e.get("message", "")) for x in expected)]
        else:
            matching = found
        placed = [e for e in matching if rule["placed"] is None or rule["placed"] in str(e.get("message", ""))]
        controls[phase] = {"expected": list(expected) or "any error", "required": rule["required"],
                           "placed_by": rule["placed"], "found": ids, "reported": bool(placed),
                           "count": sum(int(e.get("count", 1)) for e in found),
                           "placed_count": sum(int(e.get("count", 1)) for e in placed),
                           "first_message": (placed[0].get("message", "")[:600] if placed else
                                             found[0].get("message", "")[:600] if found else "")}
    return {"outside_controls": {k: v for k, v in summary.items() if k != "groups"},
            "attribution": summary["groups"], "controls": controls}


def round_cost(core, engine, app, api: str, packs: dict) -> dict:
    """Each stage's GPU time: the EB scene's record with every stage less the record without that stage (median and
    p10 of each), at 2560x1440 and 4K, one and four samples."""
    ps = _ps()
    checks, facts = {}, {}
    for size in COST_HOSTS:
        label = f"{size[0]}x{size[1]}"
        facts[label] = {}
        host = core.hidden_host(size[0] + 2 * MARGIN, size[1] + 2 * MARGIN)
        try:
            for samples in (1, 4):
                timings = {}
                for variant in ps.EB_VARIANTS:
                    case = Case(f"cost_{variant}", "eb", card=size, samples=samples, variant=variant)
                    passes, targets, values = build(case, packs)
                    scene = stc.Scene(core, engine, host, size, 1.0, packs, passes=passes, targets=targets,
                                      settings=values)
                    try:
                        host.frames(4)
                        started = time.perf_counter()
                        live = _live(core)
                        timings[variant] = stc._timed(host, scene, values, COST_FRAMES, member="u_back_gain",
                                                      step=0.001)
                        timings[variant]["wall_s"] = round(time.perf_counter() - started, 2)
                        state, after = scene.mode.state(), _live(core)
                        timings[variant]["error"] = _state_facts(state)["error"]
                        # The render thread's record time (CPU), mean over the timed records of a program with stages.
                        timed = after.get("stage_records_timed", 0) - live.get("stage_records_timed", 0)
                        timings[variant]["record_us_mean"] = (round((after["stage_record_ns"] - live["stage_record_ns"])
                                                                    / 1e3 / timed, 2) if timed else None)
                    finally:
                        _close(scene, host, app)
                full = timings["full"]
                stages = {}
                for variant, stage in (("no_transparency", "transparency"), ("no_bloom", "bloom_and_glow_composite"),
                                       ("no_defocus", "defocus")):
                    a, b = full.get("median_ms"), timings[variant].get("median_ms")
                    a10, b10 = full.get("p10_ms"), timings[variant].get("p10_ms")
                    stages[stage] = {"median_ms": None if a is None or b is None else round(a - b, 4),
                                     "p10_ms": None if a10 is None or b10 is None else round(a10 - b10, 4)}
                facts[label][f"x{samples}"] = {"timings": timings, "stages": stages}
                checks[f"{label}_x{samples}_timed"] = all(t.get("samples", 0) >= stc.COST_MIN_SAMPLES
                                                          for t in timings.values())
        finally:
            host.close()
            host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


#: The defocus cost split (the lead, 15 Nov: native OpenGL's defocus at 4K against Python's): variants of the EB
#: scene whose differences are the steps. (label, eb variant, setting changes.)
DEFOCUS_SPLIT = (
    ("no_defocus", "no_defocus", {}),
    ("near_only", "near_only", {}),                       # + the near pass into the mipped layer
    ("radius_0", "full", {"u_defocus_radius": 0.4}),      # + generateMips, the clip, a gather that returns its own texel
    ("no_sprites", "full", {"u_defocus_highlight": 1e6}),  # + the gather's 96 taps, the sprites' vertex stage (culled)
    ("full", "full", {}),                                 # + the sprites' raster
    # The same two without the capture step (which samples the scene's colour earlier in the record): whether the
    # sprites' raster depends on what else read the target it draws into.
    ("no_sprites_no_capture", "full", {"u_defocus_highlight": 1e6, "capture": False}),
    ("full_no_capture", "full", {"capture": False}),
    # Only the highlight spot's texels above the threshold (a few dozen sprites, against the disc's edge's many).
    ("few_sprites", "full", {"u_defocus_highlight": 2.0}),
)
DEFOCUS_STEPS = (("near_pass", "near_only", "no_defocus"), ("mips_clip_trivial_gather", "radius_0", "near_only"),
                 ("gather_taps_and_sprite_vertices", "no_sprites", "radius_0"), ("sprite_raster", "full", "no_sprites"),
                 ("sprite_raster_no_capture", "full_no_capture", "no_sprites_no_capture"),
                 ("few_sprites_raster", "few_sprites", "no_sprites"))


def _split_steps(timings: dict) -> dict:
    steps = {}
    for step, more, less in DEFOCUS_STEPS:
        a, b = timings[more].get("median_ms"), timings[less].get("median_ms")
        a10, b10 = timings[more].get("p10_ms"), timings[less].get("p10_ms")
        steps[step] = {"median_ms": None if a is None or b is None else round(a - b, 4),
                       "p10_ms": None if a10 is None or b10 is None else round(a10 - b10, 4)}
    return steps


def round_defocus_cost(core, engine, app, api: str, packs: dict) -> dict:
    """The defocus step's GPU time split by variants at 3840 x 2160, one and four samples (median and p10 of 240
    records each); the steps are the variants' differences (``DEFOCUS_STEPS``)."""
    size = COST_HOSTS[-1]
    facts, checks = {}, {}
    host = core.hidden_host(size[0] + 2 * MARGIN, size[1] + 2 * MARGIN)
    try:
        for samples in (1, 4):
            timings = {}
            for label, variant, changes in DEFOCUS_SPLIT:
                changes = dict(changes)
                capture = bool(changes.pop("capture", True))
                case = Case(f"split_{label}", "eb", card=size, samples=samples, variant=variant, changes=changes,
                            capture=capture)
                passes, targets, values = build(case, packs)
                scene = stc.Scene(core, engine, host, size, 1.0, packs, passes=passes, targets=targets,
                                  settings=values)
                try:
                    host.frames(4)
                    timings[label] = stc._timed(host, scene, values, COST_FRAMES, member="u_back_gain", step=0.001)
                    timings[label]["error"] = _state_facts(scene.mode.state())["error"]
                finally:
                    _close(scene, host, app)
            facts[f"x{samples}"] = {"timings": timings, "steps": _split_steps(timings)}
            checks[f"x{samples}_timed"] = all(t.get("samples", 0) >= stc.COST_MIN_SAMPLES and not t.get("error")
                                              for t in timings.values())
    finally:
        host.close()
        host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


DEFOCUS_DIAGNOSTIC_CONTROLS = ("time_defocus_draws", "flush_defocus_draws", "declare_defocus_external",
                               "disable_defocus_compute_tracking")


def gl_errors_verdict(record: dict) -> dict:
    """The gl_errors round's judgement: a proof only on a debug context with the logger reading its log; then no
    error or undefined-behaviour message in any case."""
    checks = {"debug_context": bool(record.get("debug_context")), "logger_initialised": bool(record.get("logger")),
              "cases_drawn": bool(record.get("cases")) and all(c.get("frames") for c in record["cases"].values()),
              "no_gl_errors": all(not c.get("messages") for c in (record.get("cases") or {}).values())}
    return {**record, "checks": checks, "pass": all(checks.values())}


def round_gl_errors(core, engine, app, api: str, packs: dict) -> dict:
    """OpenGL with a debug context (the child sets it before the application): every control-free case's first frames
    on a host rendering on this thread, the driver's message log read after each frame."""
    if api != "opengl":
        return {"pass": True, "skipped": "OpenGL only"}
    from PySide6.QtGui import QOpenGLContext, QSurfaceFormat
    from PySide6.QtOpenGL import QOpenGLDebugLogger, QOpenGLDebugMessage

    bad = (QOpenGLDebugMessage.Type.ErrorType, QOpenGLDebugMessage.Type.UndefinedBehaviorType)
    record: dict = {"cases": {}}
    host = core.hidden_host(CARD[0] + 2 * MARGIN, CARD[1] + 2 * MARGIN, threaded=False)
    try:
        host.frames(1)
        context = QOpenGLContext.currentContext()
        record["debug_context"] = bool(context and context.format().testOption(
            QSurfaceFormat.FormatOption.DebugContext))
        logger = QOpenGLDebugLogger()
        record["logger"] = bool(context) and logger.initialize()
        if not record["logger"]:
            return gl_errors_verdict(record)
        logger.loggedMessages()                # the host's own first frame: drained
        for case in CASES:
            if case.controls or case.card != CARD:
                continue
            passes, targets, values = build(case, packs)
            scene = stc.Scene(core, engine, host, case.card, 1.0, packs, passes=passes, targets=targets, settings=values)
            entry = {"samples": case.samples, "frames": 0, "messages": []}
            try:
                bump = BUMP[case.scene]
                for frame in range(GL_ERROR_FRAMES):
                    if frame == 1:
                        scene.mode.settings(dict(values, **{bump: values[bump] * 0.9}))
                    host.frames(1)
                    app.processEvents()
                    entry["frames"] += 1
                    for message in logger.loggedMessages():
                        if message.type() in bad and len(entry["messages"]) < 8:
                            entry["messages"].append(f"frame {frame}: id {message.id()}: {message.message()}")
                entry["records"] = scene.mode.state().get("records")
            finally:
                _close(scene, host, app)
            record["cases"][case.name] = entry
    finally:
        host.close()
        host_check._flush_deletes(app)
    return gl_errors_verdict(record)


def _compute_free_program(passes) -> bool:
    """The tracking-disabled precondition covers the whole canonical pass list, including dormant entries."""
    return bool(passes) and all("compute" not in entry.declaration() for entry in passes)


def round_defocus_boundaries(core, engine, app, api: str, packs: dict) -> dict:
    """Isolate pass declarations, tracking, boundaries and queries, each bracketed by the normal path."""
    import math

    if api != "opengl":
        return {"pass": True, "skipped": "OpenGL only"}
    size = COST_HOSTS[-1]
    facts, checks = {}, {}
    host = core.hidden_host(size[0] + 2 * MARGIN, size[1] + 2 * MARGIN)
    try:
        for samples in (1, 4):
            baseline = {}
            for phase, control, expected in (("off_before", None, 0), ("boundaries", "flush_defocus_draws", 3),
                                              ("before_gather", "flush_defocus_before_gather", 1),
                                              ("between_draws", "flush_defocus_between_draws", 1),
                                              ("after_sprites", "flush_defocus_after_sprites", 1),
                                              ("declarations_only", "declare_defocus_external", 0),
                                              ("tracking_disabled", "disable_defocus_compute_tracking", 0),
                                              ("queries", "time_defocus_draws", 0), ("off_after", None, 0)):
                _controls(core, DEFOCUS_DIAGNOSTIC_CONTROLS, False)
                if control and phase != "tracking_disabled":
                    _controls(core, (control,), True)
                timings = {}
                for label, changes in (("full", {}), ("no_sprites", {"u_defocus_highlight": 1e6})):
                    case = Case(f"boundaries_{label}", "eb", card=size, samples=samples, changes=changes)
                    passes, targets, values = build(case, packs)
                    if phase == "tracking_disabled":
                        _controls(core, (control,), False)
                        if not _compute_free_program(passes):
                            raise ValueError("tracking_disabled requires no compute pass anywhere in the program")
                        _controls(core, (control,), True)
                    scene = stc.Scene(core, engine, host, size, 1.0, packs, passes=passes, targets=targets,
                                      settings=values)
                    try:
                        host.frames(4)
                        before = _live(core)
                        timed = stc._timed(host, scene, values, COST_FRAMES, member="u_back_gain", step=0.001)
                        host.frames(4)
                        after = _live(core)
                        state = scene.mode.state()
                        scene.mode.settings(values)
                        host.frames(4)
                        frame = _frame(host, size)
                    finally:
                        _close(scene, host, app)
                    n = after["stage_defocus_timed"] - before["stage_defocus_timed"]
                    skipped = after["stage_defocus_time_skipped"] - before["stage_defocus_time_skipped"]
                    records = after["stage_defocus_records"] - before["stage_defocus_records"]
                    flushes = after["stage_defocus_flushes"] - before["stage_defocus_flushes"]
                    declared = after["stage_defocus_external_passes"] - before["stage_defocus_external_passes"]
                    untracked = after["stage_defocus_untracked_passes"] - before["stage_defocus_untracked_passes"]
                    actual_samples = _effective_sample_counts(state)
                    native_passes = (state.get("program") or {}).get("passes") or []
                    compute_free = bool(native_passes) and all("compute" not in entry for entry in native_passes)
                    timings[label] = {"timing": timed, "draws_timed": n, "skipped": skipped, "state": state,
                                      "defocus_records": records, "boundary_flushes": flushes,
                                      "external_passes": declared, "untracked_passes": untracked,
                                      "actual_samples": actual_samples, "compute_free_program": compute_free}
                    metrics = (timed.get("median_ms"), timed.get("p10_ms"), timed.get("p90_ms"))
                    checks[f"x{samples}_{phase}_{label}"] = (
                        timed.get("samples", 0) >= stc.COST_MIN_SAMPLES and not state.get("content_failing")
                        and not state.get("error") and not timed.get("error")
                        and all(isinstance(v, (int, float)) and math.isfinite(v) for v in metrics)
                        and timed.get("records") == COST_FRAMES and records == COST_FRAMES - 1
                        and actual_samples.get("scene") == samples and flushes == expected * records
                        and declared == (records if control and phase != "tracking_disabled" else 0)
                        and untracked == (records if phase == "tracking_disabled" else 0)
                        and (phase != "tracking_disabled" or compute_free)
                        and (n >= stc.COST_MIN_SAMPLES and skipped == 0 if phase == "queries"
                             else n == 0 and skipped == 0))
                    if phase == "off_before":
                        baseline[label] = frame
                    checks[f"x{samples}_{phase}_{label}_pixels"] = bool((frame == baseline[label]).all())
                full, none = (timings[k]["timing"].get("median_ms") for k in ("full", "no_sprites"))
                delta = full - none if all(isinstance(v, (int, float)) and math.isfinite(v)
                                           for v in (full, none)) else None
                facts[f"x{samples}_{phase}"] = {**timings, "full_minus_no_sprites_median_ms": delta}
    finally:
        try:
            _controls(core, DEFOCUS_DIAGNOSTIC_CONTROLS, False)
        finally:
            host.close()
            host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_defocus_draws(core, engine, app, api: str, packs: dict) -> dict:
    """The defocus cost's diagnosis on OpenGL (the lead, 15 Nov): the gather's and the sprites' own GPU time from the
    core's GL timestamps around them (``time_defocus_draws``, read back latched), at 4K, one and four samples, with the
    sprites (``full``), with the highlight's few, and with none, beside the whole record's time."""
    if api != "opengl":
        return {"pass": True, "skipped": "OpenGL only (the timestamps are GL queries)"}
    size = COST_HOSTS[-1]
    facts, checks = {}, {}
    host = core.hidden_host(size[0] + 2 * MARGIN, size[1] + 2 * MARGIN)
    _controls(core, ("time_defocus_draws",), True)
    try:
        for samples in (1, 4):
            for label, changes in (("full", {}), ("few_sprites", {"u_defocus_highlight": 2.0}),
                                   ("no_sprites", {"u_defocus_highlight": 1e6})):
                case = Case(f"draws_{label}", "eb", card=size, samples=samples, changes=changes)
                passes, targets, values = build(case, packs)
                scene = stc.Scene(core, engine, host, size, 1.0, packs, passes=passes, targets=targets,
                                  settings=values)
                try:
                    host.frames(4)
                    before = _live(core)
                    timed = stc._timed(host, scene, values, COST_FRAMES, member="u_back_gain", step=0.001)
                    host.frames(4)
                    after = _live(core)
                finally:
                    _close(scene, host, app)
                n = after["stage_defocus_timed"] - before["stage_defocus_timed"]
                facts[f"x{samples}_{label}"] = {
                    "draws_timed": n, "skipped": after["stage_defocus_time_skipped"] - before["stage_defocus_time_skipped"],
                    "gather_ms": round((after["stage_gather_gpu_ns"] - before["stage_gather_gpu_ns"]) / 1e6 / n, 4) if n else None,
                    "sprites_ms": round((after["stage_sprites_gpu_ns"] - before["stage_sprites_gpu_ns"]) / 1e6 / n, 4) if n else None,
                    "record_median_ms": timed.get("median_ms"), "record_p10_ms": timed.get("p10_ms")}
                checks[f"x{samples}_{label}_timed"] = n >= stc.COST_MIN_SAMPLES
    finally:
        _controls(core, ("time_defocus_draws",), False)
        host.close()
        host_check._flush_deletes(app)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_big_frames(core, engine, app, api: str, packs: dict, out: Path) -> dict:
    """The EB scene's targets and frame at 3840 x 2160, one sample, with the sprites and without (their highlight past
    any light), saved per API for the defocus cost's diagnosis (``post_big_<api>``)."""
    size = COST_HOSTS[-1]
    host = core.hidden_host(size[0] + 2 * MARGIN, size[1] + 2 * MARGIN)
    frames = {}
    try:
        for label, changes in (("full", {}), ("no_sprites", {"u_defocus_highlight": 1e6})):
            run = run_case(core, engine, app, host, packs, Case(f"big_{label}", "eb", card=size, changes=changes))
            frames[label] = {k: v for k, v in run["textures"].items() if k in ("frame", "scene.colour")
                             or k.startswith("near.colour")}
    finally:
        host.close()
        host_check._flush_deletes(app)
    stc._save(out, f"post_big_{api}", frames)
    return {"pass": True, "cases": sorted(frames)}


SHOWCASE_FRAMES = 72


def round_showcase(core, engine, app, api: str, packs: dict, out: Path) -> dict:
    """The primitive's showcase WebP: the EB scene at 4x, its three transparent discs
    drifting through one another, the near disc's circle of confusion swelling and easing back, the glow on; frames read
    from the hidden host, one animated WebP at 24 fps."""
    import math

    from PIL import Image

    from tools import evidence_media

    passes, targets, values = build(Case("showcase", "eb", samples=4), packs)
    host = _host(core)
    frames = []
    try:
        scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets, settings=values)
        try:
            for i in range(SHOWCASE_FRAMES):
                t = i / SHOWCASE_FRAMES
                changes = {}
                for n, phase in ((1, 0.0), (2, 2.1), (3, 4.2)):
                    disc = list(values[f"u_l{n}_disc"])
                    disc[0] += 0.06 * math.sin(2 * math.pi * t + phase)
                    disc[1] += 0.05 * math.cos(2 * math.pi * t + phase)
                    changes[f"u_l{n}_disc"] = disc
                near = list(values["u_near_disc"])
                near[3] = 2.0 + 10.0 * (0.5 - 0.5 * math.cos(2 * math.pi * t))
                changes["u_near_disc"] = near
                changes["u_defocus_radius"] = max(near[3] + 2.0, 0.5)
                scene.mode.settings(dict(values, **changes))
                host.frames(2)
                frames.append(Image.fromarray(_frame(host, CARD)[..., :3].copy()))
        finally:
            _close(scene, host, app)
    finally:
        host.close()
        host_check._flush_deletes(app)
    receipt = evidence_media.animated_webp(frames, out / f"showcase_post_stages_{api}.webp")
    return {"pass": True, "receipt": receipt}


def _sheets(out: Path, api: str, frames: dict) -> None:
    """One look sheet per API: each case's frame (and its mask), 320 px wide."""
    import numpy as np
    from PIL import Image

    tiles = []
    for case, textures in frames.items():
        if "frame" not in textures:
            continue
        rgb = textures["frame"]["array"][..., :3]
        tile = Image.fromarray(np.ascontiguousarray(rgb)).resize((320, 192))
        tiles.append(tile)
        if "frame_mask" in textures:
            m = (textures["frame_mask"]["array"] > 0).astype(np.uint8) * 255
            tiles.append(Image.fromarray(np.ascontiguousarray(np.repeat(m[..., None], 3, axis=2))).resize((320, 192)))
    if not tiles:
        return
    columns = 4
    rows = (len(tiles) + columns - 1) // columns
    sheet = Image.new("RGB", (320 * columns, 192 * rows))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, (320 * (index % columns), 192 * (index // columns)))
    sheet.save(out / f"sheet_{api}.png")


# --------------------------------------------------------------------------------------------------- the child

def child(args) -> dict:
    root = host_check._root(args.repo)
    out = Path(args.out_dir)
    record: dict = {"api": args.api, "rounds": list(args.rounds), "module_loaded": False, "instance_created": False}
    if args.api == "opengl":
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason="post-stage-check")
        if "gl_errors" in args.rounds:
            from PySide6.QtGui import QSurfaceFormat

            debug = QSurfaceFormat.defaultFormat()     # the round's driver message log (QRhi takes the default)
            debug.setOption(QSurfaceFormat.FormatOption.DebugContext)
            QSurfaceFormat.setDefaultFormat(debug)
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
        instance = core.vulkan_instance(validation=True, shader_accesses=True)
        record["instance"] = instance
        if not instance.get("ok"):
            record["error"] = f"the Vulkan instance failed: {instance.get('instance', {}).get('error')}"
            return record
        if not (instance.get("instance") or {}).get("synchronisation_shader_accesses"):
            record["error"] = ("the layer's shader-access hazard checks did not load: "
                               f"{(instance.get('instance') or {}).get('synchronisation_shader_accesses_note')}")
            return record
        record["instance_created"] = True
    engine = QQmlEngine()
    with tempfile.TemporaryDirectory(prefix="srpss_n34_") as scratch:
        packs = _ps().bake_all(Path(scratch))
        if "shafts" in args.rounds:
            import shafts_composite_check as sc

            packs.update(sc.bake(Path(scratch)))
        import n53_core_check as n53

        if set(n53.ROUNDS) & set(args.rounds):
            packs.update(n53.bake(Path(scratch)))
        try:
            rounds = {"parity": lambda: round_parity(core, engine, app, args.api, packs, out),
                      "gate": lambda: round_gate(core, engine, app, args.api, packs),
                      "rest": lambda: round_rest(core, engine, app, args.api, packs),
                      "steady": lambda: round_steady(core, engine, app, args.api, packs),
                      "retire": lambda: round_retire(core, engine, app, args.api, packs),
                      "accounting": lambda: round_accounting(core, engine, app, args.api, packs),
                      "barriers": lambda: round_barriers(core, engine, app, args.api, packs),
                      "cost": lambda: round_cost(core, engine, app, args.api, packs),
                      "defocus_cost": lambda: round_defocus_cost(core, engine, app, args.api, packs),
                      "showcase": lambda: round_showcase(core, engine, app, args.api, packs, out),
                      "big_frames": lambda: round_big_frames(core, engine, app, args.api, packs, out),
                      "defocus_draws": lambda: round_defocus_draws(core, engine, app, args.api, packs),
                      "defocus_boundaries": lambda: round_defocus_boundaries(core, engine, app, args.api, packs),
                      "gl_errors": lambda: round_gl_errors(core, engine, app, args.api, packs),
                      "shafts": lambda: sc.round_native(core, engine, app, args.api, packs, out),
                      "declared_fade": lambda: n53.round_declared_fade(core, engine, app, args.api, packs),
                      "depth_clear": lambda: n53.round_depth_clear(core, engine, app, args.api, packs)}
            for name in args.rounds:
                if vulkan:
                    core.set_vulkan_phase(f"n34 {name}")
                try:
                    record[name] = rounds[name]()
                except Exception:
                    record[name] = {"pass": False, "error": traceback.format_exc()}
        finally:
            host_check._flush_deletes(app)
            record["live_hosts_at_end"] = core.live_hosts()
            record["composites_at_end"] = core.composite_live()
            if vulkan:
                teardown = core.destroy_vulkan_instance()
                messages = teardown.pop("messages", {}) if isinstance(teardown, dict) else {}
                split = split_validation(messages)
                record["instance_teardown"] = teardown
                record["validation"] = {"layer_loaded": bool(record["instance"].get("validation_layer_loaded")),
                                        "per_phase": messages.get("per_phase"), **split["outside_controls"],
                                        "controls": split["controls"], "attribution": split["attribution"]}
            del engine
    return record


def api_verdict(api: str, record: dict, require_validation: bool, rounds) -> tuple[bool, list[str]]:
    ok, failed = host_check.api_verdict(api, record, require_validation)
    if api == "vulkan" and "barriers" in rounds and record.get("instance_created"):
        for phase, c in ((record.get("validation") or {}).get("controls") or {}).items():
            if c.get("required") and not c.get("reported"):
                failed.append(f"vulkan: the control phase '{phase}' reported no {c.get('expected')} ({c.get('found')})")
    if record.get("module_loaded") and (api != "vulkan" or record.get("instance_created")):
        live = record.get("composites_at_end") or {}
        left = {k: live.get(k) for k in ("items", "mode_sources", "mode_resources", *ZERO_KEYS, "stage_left_behind")
                if live.get(k)}
        if left:
            failed.append(f"{api}: left at the end ({left})")
    return not failed, failed


def _machine_state() -> dict:
    """The GPU's load and the displays (nvidia-smi), and any other SRPSS process (the figures' conditions)."""
    state = {}
    for key, command in (("nvidia_smi", ["nvidia-smi", "--query-gpu=name,driver_version,pstate,utilization.gpu,"
                                         "memory.used,display_active,display_mode,clocks.gr",
                                         "--format=csv,noheader"]),
                         ("srpss_processes", ["tasklist", "/FI", "IMAGENAME eq SRPSS.exe", "/FO", "CSV", "/NH"])):
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=30)
            state[key] = proc.stdout.strip()
        except Exception as exc:
            state[key] = f"unavailable: {exc}"
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--repo", default=".", help="the repository root (default: the current directory)")
    parser.add_argument("--apis", nargs="+", default=list(APIS), choices=APIS)
    parser.add_argument("--rounds", nargs="+", default=list(ROUNDS), choices=(*ROUNDS, *ALONE_ROUNDS))
    parser.add_argument("--label", default="n34_post_stages")
    parser.add_argument("--layer-path", type=Path, default=None,
                        help="the folder holding VkLayer_khronos_validation.json (VK_ADD_LAYER_PATH for this run only)")
    parser.add_argument("--require-validation", action="store_true",
                        help="a Vulkan run whose validation layer did not load is a FAIL, never a pass")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--api", choices=APIS, help=argparse.SUPPRESS)
    parser.add_argument("--out-dir", help=argparse.SUPPRESS)
    parser.add_argument("--child-json", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    for alone in ("accounting", "gl_errors"):
        if alone in args.rounds and len(args.rounds) != 1:
            parser.error(f"{alone} runs alone in its own child process")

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

    out = artifact_paths.evidence_dir("native_core", "n3_4", args.label)
    out.mkdir(parents=True, exist_ok=True)
    environment = vk_validation.environment_record(_ALLOWED_ENV)
    machine = {"before": _machine_state()}
    results: dict = {}
    for api in args.apis:
        child_json = out / f"child_{api}.json"
        child_json.unlink(missing_ok=True)  # discard any earlier child record before launch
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
            "api": api, "rounds": args.rounds, "error": f"the child process ended without a record ({exit_code})"}
        child_json.unlink(missing_ok=True)
        record["exit_code"] = exit_code
        record["seconds"] = round(time.monotonic() - started, 1)
        if exit_code != 0 or record.get("error"):
            record["stderr_tail"] = (stderr or "")[-4000:]
        results[api] = record
    machine["after"] = _machine_state()

    verdicts = {api: api_verdict(api, record, args.require_validation, args.rounds) for api, record in results.items()}
    failed = [reason for _ok, reasons in verdicts.values() for reason in reasons]
    cross = None
    if "parity" in args.rounds:
        cross = cross_compare(out)
        needs = {"rule_b": "vulkan" in args.apis and "opengl" in args.apis, "analytic": True}
        for rule, needed in needs.items():
            if needed and not cross[rule].get("pass"):
                failing = {k: v for k, v in cross[rule].items() if isinstance(v, dict) and v.get("pass") is False}
                failed.append(f"{rule}: " + json.dumps(failing, default=str)[:2500])
    if "shafts" in args.rounds:
        import shafts_composite_check as sc

        cross = dict(cross or {}, shafts=sc.cross_compare(out, args.apis))
        if not cross["shafts"]["pass"]:
            failed.append("shafts: " + json.dumps(cross["shafts"]["failed"], default=str)[:2500])
    if not environment["clean"]:
        failed.append(f"environment: {', '.join(environment['contaminating_set'])} set")
    summary = {"apis": args.apis, "rounds": args.rounds, "environment": environment, "machine": machine,
               "require_validation": args.require_validation, "cross": cross,
               "verdicts": {api: {"pass": ok, "failed": reasons} for api, (ok, reasons) in verdicts.items()},
               "results": results, "pass": not failed}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    for api, (ok, reasons) in verdicts.items():
        print(f"{api}: {'PASS' if ok else 'FAIL'}" + ("" if ok else " (" + "; ".join(reasons)[:2000] + ")"))
    if cross is not None:
        print("cross: " + json.dumps({rule: v.get("pass") for rule, v in cross.items()}))
    print(f"evidence: {out / 'summary.json'} (the work folder holds the frames: delete it once judged)")
    print("N34 VERDICT " + ("PASS" if not failed else "FAIL: " + "; ".join(failed)[:4000]))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
