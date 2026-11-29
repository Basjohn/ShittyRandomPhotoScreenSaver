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

``depth_clear``: the depth-clear entry (``DepthClearStep``, Sphere's silhouette masks). Two targets with depth: ``scene``
(at each sample count, composited) and ``other`` (single-sampled, its colour read back). Passes in order, each a flat
colour at a constant ``gl_FragDepth`` over a band of the content's columns (quarters Q1 to Q4), depth test less, writes
on: ``other_near`` blue over Q1-Q2 at 0.2; ``shadow`` red over Q1-Q2 at 0.2; the clear; ``hero`` green over Q2-Q3 at
0.5; ``other_far`` yellow over Q1-Q4 at 0.5; the overlay composite of ``scene.colour``. Three forms:

- ``clear`` (the box): the frame Q1 red (the clear kept the shadow's colour), Q2-Q3 green (the hero not occluded by the
  shadow's depth), Q4 black; ``other`` Q1-Q2 blue, Q3-Q4 yellow (its depth untouched by the scene's clear);
- ``wipe`` (the frag-depth alternative in its place: a pass with colour writes off, depth test always and write on,
  ``gl_FragDepth = 1``): the same frames;
- ``none`` (the negative control, the clear left out): Q2 stays red (the hero loses the pixels the shadow's depth
  covers), so its frame leaves the ``clear`` rule.

The clear writing colour (Q1 black) and a clear reaching the other target (``other`` all yellow) are the judge's
GPU-free controls (tests/test_native_n53_core.py). Then the cost: each form's surface GPU time at 4K (3840 x 2160) and
each sample count; the entry's added time (against ``none``) beside the wipe's.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

#: The rounds post_stage_check.py runs from here (each alone in each API's child).
ROUNDS = ("declared_fade", "depth_clear")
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


#: The depth-clear round's forms, its colours (levels) and its cost host.
CLEAR_FORMS = ("clear", "wipe", "none")
BLUE, RED, GREEN, YELLOW, BLACK = (0, 0, 255), (255, 0, 0), (0, 255, 0), (255, 255, 0), (0, 0, 0)
#: (shader, colour, depth, first quarter, last quarter) of each flat pass.
CLEAR_PASSES = {"other_near": ("n53_dc_other_near", BLUE, 0.2, 0, 1),
                "shadow": ("n53_dc_shadow", RED, 0.2, 0, 1),
                "hero": ("n53_dc_hero", GREEN, 0.5, 1, 2),
                "other_far": ("n53_dc_other_far", YELLOW, 0.5, 0, 3)}
CLEAR_LEVEL = 1                    # flat colours at alpha 1: exact but for one rounding
COST_CARD = (3840, 2160)
COST_FRAMES = 120
#: The entry's added time may exceed the wipe's by this much (two near-zero figures on a shared GPU).
COST_SLACK_MS = 0.02

FLAT_TEXT = """#version 440
// N5.3's depth-clear round (native/core/python/n53_core_check.py): a flat colour at a constant depth over the content's
// quarters %(first)d to %(last)d. u_dc_tick only forces records (the cost's alternating setting); it never discards.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
layout(std140, binding = 18) uniform DepthClearScene {
    float u_dc_tick;
};
void main()
{
    float quarter = floor(vUv.x * 4.0);
    if (quarter < %(first)d.0 || quarter > %(last)d.0 || u_dc_tick < -1.0)
        discard;
    colour = vec4(%(r)s, %(g)s, %(b)s, 1.0);
    gl_FragDepth = %(depth)s;
}
"""

WIPE_TEXT = """#version 440
// N5.3's depth-clear round: the frag-depth alternative (colour writes off, depth test always, write on): depth 1.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
void main()
{
    colour = vec4(0.0);
    gl_FragDepth = 1.0;
}
"""


def flat_text(colour, depth: float, first: int, last: int) -> str:
    r, g, b = (f"{c / 255.0:.6f}" for c in colour)
    return FLAT_TEXT % {"first": first, "last": last, "r": r, "g": g, "b": b, "depth": f"{depth:.6f}"}


def texts() -> dict[str, str]:
    out = {"n53_fade_scene": FADE_TEXT, "n53_dc_wipe": WIPE_TEXT}
    for shader, colour, depth, first, last in CLEAR_PASSES.values():
        out[shader] = flat_text(colour, depth, first, last)
    return out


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


# --------------------------------------------------------------------------------------------- the depth clear


def clear_program(form: str, samples: int, packs: dict):
    """(passes, targets, settings) of a depth-clear program."""
    from rendering.native.mode import CompositeStep, DepthClearStep, ModePass, ModeTarget, PassOutput, TargetAttachment

    if form not in CLEAR_FORMS:
        raise ValueError(f"unknown depth-clear form {form!r}")
    targets = (ModeTarget("scene", (TargetAttachment("colour", "rgba8"),), depth=True, samples=int(samples)),
               ModeTarget("other", (TargetAttachment("colour", "rgba8"),), depth=True))

    def flat(name: str, target: str):
        return ModePass(name, packs[CLEAR_PASSES[name][0]], "replace", target=target, depth_test="less",
                        depth_write=True)

    between = {"clear": (DepthClearStep("clear", "scene"),),
               "wipe": (ModePass("wipe", packs["n53_dc_wipe"], "replace", target="scene",
                                 outputs=(PassOutput(write=False),), depth_test="always", depth_write=True),),
               "none": ()}[form]
    passes = (flat("other_near", "other"), flat("shadow", "scene"), *between, flat("hero", "scene"),
              flat("other_far", "other"), CompositeStep("show", "overlay", "scene.colour"))
    return passes, targets, {"u_dc_tick": 0.0}


def clear_expected(form: str) -> dict:
    """Each quarter's colour (levels): the composited frame over the opaque black surface, and ``other.colour``."""
    hero_over_shadow = RED if form == "none" else GREEN
    return {"frame": (RED, hero_over_shadow, GREEN, BLACK), "other": (BLUE, BLUE, YELLOW, YELLOW)}


def _quarters(card) -> list:
    w, h = card
    rows = slice(INSET, h - INSET)
    return [(rows, slice(q * w // 4 + INSET, (q + 1) * w // 4 - INSET)) for q in range(4)]


def judge_clear(frame, other, form: str, card=CARD) -> dict:
    """The frame's and ``other``'s quarters against ``clear_expected`` (every interior pixel within CLEAR_LEVEL)."""
    import numpy as np

    expected = clear_expected(form)
    result = {"frame": [], "other": [], "pass": True}
    for key, image in (("frame", frame), ("other", other)):
        for q, (rows, cols) in enumerate(_quarters(card)):
            rgb = image[rows, cols, :3].astype(np.int32) if image is not None else np.zeros((0, 0, 3), np.int32)
            worst = int(np.abs(rgb - np.array(expected[key][q], np.int32)).max()) if rgb.size else 255
            result[key].append({"expected": expected[key][q], "worst_level": worst})
            result["pass"] = result["pass"] and rgb.size > 0 and worst <= CLEAR_LEVEL
    return result


def clear_described(state: dict) -> dict:
    """What the program's description says of the clear: the passes declaring ``clear_depth`` and each target's
    ``depth_clear``."""
    program = state.get("program") or {}
    return {"clear_passes": sorted(p.get("name") for p in program.get("passes", ()) if p.get("clear_depth")),
            "targets": {t.get("name"): bool(t.get("depth_clear")) for t in program.get("targets", ())}}


def clear_verdict(frames: dict, others: dict, described: dict) -> dict:
    """``frames`` and ``others``: {(form, samples): image}; ``described``: {(form, samples): clear_described}."""
    failed, judged, caught = [], {}, []
    for (form, samples), frame in frames.items():
        key = f"{form}_{samples}x"
        judged[key] = judge_clear(frame, others.get((form, samples)), form)
        if not judged[key]["pass"]:
            failed.append(f"{key}: {judged[key]}")
        if form == "none":
            # The control: the clear left out, the hero loses Q2 to the shadow's depth.
            if not judge_clear(frame, others.get((form, samples)), "clear")["pass"]:
                caught.append(key)
            else:
                failed.append(f"{key}: the clear left out is not told from the clear")
    for (form, samples), said in described.items():
        want = {"clear_passes": ["clear"] if form == "clear" else [],
                "targets": {"scene": form == "clear", "other": False}}
        if said != want:
            failed.append(f"{form}_{samples}x: described {said}, not {want}")
    if any(form == "none" for form, _s in frames) and not caught:
        failed.append("the left-out clear was never caught")
    return {"pass": not failed, "failed": failed, "judged": judged, "control_caught": caught}


def cost_verdict(costs: dict) -> dict:
    """``costs``: {(form, samples): _timed summary}: each sample count's added median (against ``none``) of the entry
    and of the wipe; the entry's at most the wipe's (plus COST_SLACK_MS)."""
    failed, added = [], {}
    for samples in sorted({s for _f, s in costs}):
        base = (costs.get(("none", samples)) or {}).get("median_ms")
        row = {}
        for form in ("clear", "wipe"):
            median = (costs.get((form, samples)) or {}).get("median_ms")
            row[form] = None if median is None or base is None else round(median - base, 4)
        added[f"{samples}x"] = row
        if row["clear"] is None or row["wipe"] is None:
            failed.append(f"{samples}x: no GPU time")
        elif row["clear"] > row["wipe"] + COST_SLACK_MS:
            failed.append(f"{samples}x: the entry adds {row['clear']} ms against the wipe's {row['wipe']} ms")
    return {"pass": not failed, "failed": failed, "added_median_ms": added,
            "timed": {f"{form}_{samples}x": summary for (form, samples), summary in costs.items()}}


def round_depth_clear(core, engine, app, api: str, packs: dict) -> dict:
    """Every depth-clear form at every sample count, judged; then each form's GPU time at 4K."""
    import post_stage_check as psc
    import scene_target_check as stc

    frames, others, described, errors = {}, {}, {}, []
    host = psc._host(core, CARD)
    try:
        for form in CLEAR_FORMS:
            for samples in SAMPLES:
                passes, targets, values = clear_program(form, samples, packs)
                scene = stc.Scene(core, engine, host, CARD, 1.0, packs, passes=passes, targets=targets,
                                  settings=values)
                try:
                    read = scene.targets(app)
                    frames[(form, samples)] = psc._frame(host, CARD)
                    other = read.get("other.colour")
                    if other is not None:
                        cw, ch = other["content"]
                        others[(form, samples)] = other["array"][:ch, :cw]
                    state = scene.mode.state()
                finally:
                    psc._close(scene, host, app)
                if state.get("content_failing"):
                    errors.append(f"{form}_{samples}x: {state.get('content_failure')}")
                described[(form, samples)] = clear_described(state)
    finally:
        host.close()
    verdict = clear_verdict(frames, others, described)
    costs = {}
    host = psc._host(core, COST_CARD)
    try:
        for form in CLEAR_FORMS:
            for samples in SAMPLES:
                passes, targets, values = clear_program(form, samples, packs)
                scene = stc.Scene(core, engine, host, COST_CARD, 1.0, packs, passes=passes, targets=targets,
                                  settings=values)
                try:
                    costs[(form, samples)] = stc._timed(host, scene, values, COST_FRAMES, member="u_dc_tick")
                finally:
                    psc._close(scene, host, app)
    finally:
        host.close()
    return clear_round_verdict(verdict, cost_verdict(costs), errors)


def clear_round_verdict(verdict: dict, cost: dict, errors: list) -> dict:
    """The round's verdict: the frames' (``clear_verdict``), the cost's and the content errors, every failure of the
    three listed in ``failed`` (the summary's outer verdict reads that list)."""
    verdict = dict(verdict, cost=cost)
    verdict["failed"] = list(errors) + list(verdict["failed"]) + [f"cost: {line}" for line in cost["failed"]]
    verdict["pass"] = verdict["pass"] and cost["pass"] and not errors
    return verdict
