"""N5.3's proofs of its C++ boxes (Current_Plan.md item N5.3, Extruded Spectrum then Sphere; ABI 49), run by
``post_stage_check.py --rounds declared_fade`` on the hidden host, each API.

``declared_fade``: an overlay composite step's ``"fade": "none"`` (``rendering/native/mode.py`` ``CompositeStep``).
One scene pass writes a premultiplied colour (full coverage on the content's left half, half on its right); its
``u_fs_own`` setting multiplies the card's content fade in (Sphere's per-fragment fade over its shells) or leaves it to
the composite. Three programs, each at every sample count of the tiers (1, 2, 4) and at a content fade of 1, 0.5 and 0:

- ``declared``: the pass's own fade, the composite at ``"fade": "none"`` (the box): the frame is the colour times the
  coverage times the fade once;
- ``plain``: no own fade, the composite's (every existing overlay program): the same frame, within the shared level;
- ``double`` (the negative control, the composite's fade over the pass's): the fade squared, so at 0.5 its frame
  leaves the bound the other two hold.

Judged analytically (each region's interior against the colour the rule names, over the hidden host's opaque black
surface), ``declared`` against ``plain`` over the whole frame, and the program's description (``"fade": "none"`` on
the declared composite alone). ``plain_hashes`` record the existing program's frames (the loader refuses an older
module, so a before-and-after identity is the hashes of a later rerun against these, never of ABI 48's frames; the
analytic rule is what holds the existing form unchanged here).

Sphere's own frames against Python's (the box's full proof) need Sphere's program: the port's, never this round's.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

#: The rounds post_stage_check.py runs from here (each alone in each API's child).
ROUNDS = ("declared_fade",)
CARD = (384, 192)                  # bucket-aligned: the allocation is the content
SAMPLES = (1, 2, 4)                # the tiers' overlay sample counts (scene3d.py: KAK/Performance 1, Balanced 2, High 4)
FADES = (1.0, 0.5, 0.0)
FADE_FORMS = ("declared", "plain", "double")
FADE_COLOUR = (0.8, 0.6, 0.4, 1.0)
#: The frame's level against the analytic colour: the scene's RGBA8 premultiplied colour rounds once, the composite's
#: straight colour (``rgb / a``) and the surface's blend once more.
FADE_LEVEL = 2
#: Pixels kept off each region's edges (the half-coverage edge at the content's middle column, the item's border).
INSET = 4

FADE_TEXT = """#version 440
// N5.3's declared-fade round (native/core/python/n53_core_check.py), the scene: a premultiplied colour, full coverage on
// the content's left half and half on its right; u_fs_own 1 multiplies the content fade in (Sphere's per-fragment fade),
// 0 leaves it to the composite.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
layout(std140, binding = 18) uniform FadeScene {
    vec4 u_fs_colour;
    float u_fs_own;
    float u_fade;        // the core's: the card's content fade
};
void main()
{
    float cover = vUv.x < 0.5 ? 1.0 : 0.5;
    float a = cover * mix(1.0, u_fade, u_fs_own);
    colour = vec4(u_fs_colour.rgb * a, a);
}
"""


def texts() -> dict[str, str]:
    return {"n53_fade_scene": FADE_TEXT}


def bake(folder: Path) -> dict[str, bytes]:
    import probe_rings

    return {name: probe_rings.bake(text, f"{name}.frag", folder) for name, text in texts().items()}


# --------------------------------------------------------------------------------------------- the declared fade


def fade_program(form: str, samples: int, packs: dict):
    """(passes, targets, settings) of a declared-fade program."""
    from rendering.native.mode import CompositeStep, ModePass, ModeTarget, TargetAttachment

    if form not in FADE_FORMS:
        raise ValueError(f"unknown fade form {form!r}")
    targets = (ModeTarget("scene", (TargetAttachment("colour", "rgba8"),), samples=int(samples)),)
    passes = (ModePass("draw", packs["n53_fade_scene"], "replace", target="scene"),
              CompositeStep("show", "overlay", "scene.colour", fade="none" if form == "declared" else None))
    values = {"u_fs_colour": list(FADE_COLOUR), "u_fs_own": 0.0 if form == "plain" else 1.0}
    return passes, targets, values


def fade_expected(form: str, fade: float) -> dict[str, tuple[int, int, int]]:
    """Each region's analytic colour (levels) over the opaque black surface: the straight colour times the coverage
    times the fade, once (``declared``, ``plain``) or squared (``double``)."""
    applied = fade * fade if form == "double" else fade
    out = {}
    for region, cover in (("left", 1.0), ("right", 0.5)):
        out[region] = tuple(int(round(255.0 * c * cover * applied)) for c in FADE_COLOUR[:3])
    return out


def _regions(card) -> dict:
    w, h = card
    rows = slice(INSET, h - INSET)
    return {"left": (rows, slice(INSET, w // 2 - INSET)), "right": (rows, slice(w // 2 + INSET, w - INSET))}


def judge_fade(frame, form: str, fade: float, card=CARD) -> dict:
    """The frame's regions against ``fade_expected`` (every pixel of each interior within ``FADE_LEVEL``)."""
    import numpy as np

    expected = fade_expected(form, fade)
    result = {"regions": {}, "pass": True}
    for region, (rows, cols) in _regions(card).items():
        rgb = frame[rows, cols, :3].astype(np.int32)
        worst = int(np.abs(rgb - np.array(expected[region], np.int32)).max()) if rgb.size else 255
        result["regions"][region] = {"expected": expected[region], "worst_level": worst}
        result["pass"] = result["pass"] and rgb.size > 0 and worst <= FADE_LEVEL
    return result


def frames_agree(a, b, level: int = FADE_LEVEL) -> dict:
    import numpy as np

    delta = np.abs(a[..., :3].astype(np.int32) - b[..., :3].astype(np.int32))
    worst = int(delta.max()) if delta.size else 0
    return {"pass": worst <= level, "worst_level": worst, "differing_pixels": int((delta.max(axis=2) > 0).sum())}


def frame_hash(frame) -> str:
    return hashlib.sha256(frame[..., :3].tobytes()).hexdigest()[:16]


def fade_verdict(frames: dict, described: dict) -> dict:
    """``frames``: {(form, samples, fade): frame}; ``described``: {(form, samples): the composite's description}."""
    failed, judged, agreement, caught = [], {}, {}, []
    for (form, samples, fade), frame in frames.items():
        key = f"{form}_{samples}x_{fade:g}"
        judged[key] = judge_fade(frame, form, fade)
        if not judged[key]["pass"]:
            failed.append(f"{key}: {judged[key]['regions']}")
        if form == "double" and fade == 0.5:
            # The control: the composite's fade over the pass's leaves the bound the declared form holds.
            if not judge_fade(frame, "declared", fade)["pass"]:
                caught.append(key)
            else:
                failed.append(f"{key}: the doubled fade is not told from the single one")
        if form == "declared" and ("plain", samples, fade) in frames:
            agreement[key] = frames_agree(frame, frames[("plain", samples, fade)])
            if not agreement[key]["pass"]:
                failed.append(f"{key}: the declared frame differs from the plain one ({agreement[key]})")
    for (form, samples), show in described.items():
        if show.get("fade") != ("none" if form == "declared" else None):
            failed.append(f"{form}_{samples}x: the composite is described with fade {show.get('fade')!r}")
    if any(form == "double" for form, _s, _f in frames) and not caught:
        failed.append("the doubled-fade control was never caught")
    plain = {f"{samples}x_{fade:g}": frame_hash(frame) for (form, samples, fade), frame in frames.items()
             if form == "plain"}
    return {"pass": not failed, "failed": failed, "judged": judged, "declared_against_plain": agreement,
            "control_caught": caught, "plain_hashes": plain}


def round_declared_fade(core, engine, app, api: str, packs: dict) -> dict:
    """Every fade program at every sample count and fade, judged."""
    import post_stage_check as psc
    import probe_rings
    import scene_target_check as stc

    frames, described, errors = {}, {}, []
    host = psc._host(core, CARD)
    try:
        for form in FADE_FORMS:
            for samples in SAMPLES:
                passes, targets, values = fade_program(form, samples, packs)
                scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets,
                                  settings=values)
                try:
                    for fade in FADES:
                        scene.mode.card(probe_rings.harness_card(CARD, 1.0, fade=fade))
                        scene.targets(app)
                        frames[(form, samples, fade)] = psc._frame(host, CARD)
                    state = scene.mode.state()
                finally:
                    psc._close(scene, host, app)
                if state.get("content_failing"):
                    errors.append(f"{form}_{samples}x: {state.get('content_failure')}")
                show = next((p for p in (state.get("program") or {}).get("passes", ()) if p.get("name") == "show"),
                            {})
                described[(form, samples)] = show
    finally:
        host.close()
    verdict = fade_verdict(frames, described)
    if errors:
        verdict["failed"] = errors + verdict["failed"]
        verdict["pass"] = False
    return verdict
