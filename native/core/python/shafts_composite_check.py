"""N5.5's proof of the composite with light shafts (N5.5, the shafts box; ABI 48;
``native/core/shaders/composite_overlay_shafts.frag`` and ``composite_overlay_shafts_alone.frag``).

The rays themselves are ordinary passes (Extruded Bubble's port, N5.6, drew its own as passes on exact R16F targets;
no core shafts owner exists), so only the composite's term is the core's: the shaft level read at the glow's uv, times
``u_shaft_colour`` and the scene's coverage, added into the glow before the discard, the tone map and the dither test
(``rendering/quick/scene3d/target.py`` ``_with_shafts``). This harness judges the composite alone:

- the scene (``shafts_scene``): an overlay's RGBA8 colour (Neon Lake's: no HDR) with an empty card past ``u_ss_edge``,
  a translucent band and a soft-edged hole (coverage falling smoothly to 0), and, with bloom, an RGBA16F emission spot;
- the rays (``shafts_rays``): one ordinary pass onto an exact R16F target of half the scene's allocation, an exponential falloff from a source whose tail crosses the dither floor inside the card;
- the composite: bloom on (glow and shafts), bloom off (the shafts alone), rays off (the glow alone, the program
  without shafts), at every sample count of the tiers (1, 2, 4), and on an unaligned card (the allocation larger than
  the content: the glow and the shafts are read at the allocation's uv).

Judged: Vulkan's frame against OpenGL's (rule (b)), under ``FRAME_RULE``; the program's description names the
shafts form and binds ``uShafts`` linear.

The quarter turn is the turned-card anchoring box's (shared, not repeated): the shafts read at ``glowUv``, the line the
Oscilloscope's and Waveform's turned rounds proved for the glow; the tests pin that the shafts shaders keep every line
of ``composite_overlay_glow.frag`` that places the texel, the glow's uv and the dither key.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CARD = (640, 384)                  # bucket-aligned: the allocation is the content
UNALIGNED = (600, 350)             # the allocation (640 x 384) larger than the content
SAMPLES = (1, 2, 4)                # the tiers' overlay sample counts (scene3d.py: KAK/Performance 1, Balanced 2, High 4)
FORMS = ("bloom", "alone", "rays_off")
ASPECT = CARD[0] / CARD[1]
LUMA = "vec3(0.2126, 0.7152, 0.0722)"

VALUES = {"u_ss_colour": [0.85, 0.55, 0.3, 1.0], "u_ss_edge": 0.82, "u_ss_emission": 2.5,
          "u_sr_source": [0.7, 0.75, 6.0, 1.2],          # centre (vUv), falloff, gain: the tail crosses the floor
          "u_bloom_strength": 0.8, "u_hdr_exposure": 0.0, "u_shaft_colour": [0.9, 0.75, 0.5]}

#: The composite's judgement: exact outside the scene's translucent pixels (``translucent``: the band and the
#: hole's soft edge, where the premultiplied colour and the added light round once in each backend), one level on
#: them. Measured on the built module (ABI 48 from 69baa2d5, 29 Nov 2026, this machine's NVIDIA driver, Vulkan
#: validation on; evidence native_core/n3_4/20261129_n55_shafts): one opaque pixel one level off in the bloom
#: spot (green 195 against 194: the two drivers' compilers rounding a value within float error of a half level,
#: the bloom cases only), so that scatter is admitted at the measured worst x 1.5 (2 pixels, no tie).
FRAME_RULE_LEVEL = 1
FRAME_RULE_TIES = 0
FRAME_RULE_SCATTER = 2

# ------------------------------------------------------------------------------------------------------- the shaders

SCENE_TEXT = """#version 440
// N5.5's shafts harness, the scene: an overlay's colour (RGBA8, premultiplied, alpha the coverage) with an empty card
// past u_ss_edge, a translucent band and a soft-edged hole; with EMISSION an emitted spot for the bloom.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
#ifdef EMISSION
layout(location = 1) out vec4 emission;
#endif
layout(std140, binding = 18) uniform ShaftScene {
    vec4 u_ss_colour;
    float u_ss_edge;
    float u_ss_emission;
};
void main()
{
    if (vUv.x > u_ss_edge)
        discard;
    float cover = vUv.y > 0.8 ? 0.5 : 1.0;
    vec2 hole = (vUv - vec2(0.3, 0.45)) * vec2(%(aspect).6f, 1.0);
    cover *= smoothstep(0.08, 0.16, length(hole));
    vec3 rgb = u_ss_colour.rgb * (0.25 + 0.5 * vUv.x);
    colour = vec4(rgb * cover, cover);
#ifdef EMISSION
    vec2 spot = (vUv - vec2(0.55, 0.3)) * vec2(%(aspect).6f, 1.0);
    vec3 light = vec3(0.3, 0.8, 1.0) * (u_ss_emission * (1.0 - smoothstep(0.04, 0.08, length(spot))));
    emission = vec4(light, dot(light, %(luma)s));
#else
    colour.rgb += vec3(u_ss_emission * 0.0);
#endif
}
""" % {"aspect": ASPECT, "luma": LUMA}

RAYS_TEXT = """#version 440
// N5.5's shafts harness, the rays: an ordinary pass onto an exact R16F level of half the scene's allocation.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 light;
layout(std140, binding = 18) uniform ShaftRays {
    vec4 u_sr_source;    // the source (vUv), the falloff, the gain
};
void main()
{
    vec2 d = (vUv - u_sr_source.xy) * vec2(%(aspect).6f, 1.0);
    light = vec4(u_sr_source.w * exp(-u_sr_source.z * length(d)), 0.0, 0.0, 1.0);
}
""" % {"aspect": ASPECT}


def texts() -> dict[str, str]:
    emission = SCENE_TEXT.replace("#version 440\n", "#version 440\n#define EMISSION\n", 1)
    return {"shafts_scene": SCENE_TEXT, "shafts_scene_emission": emission, "shafts_rays": RAYS_TEXT}


def bake(folder: Path) -> dict[str, bytes]:
    import probe_rings

    return {name: probe_rings.bake(text, f"{name}.frag", folder) for name, text in texts().items()}


# ------------------------------------------------------------------------------------------------------- the cases


@dataclass(frozen=True)
class Case:
    form: str
    samples: int = 1
    card: tuple[int, int] = CARD

    @property
    def name(self) -> str:
        aligned = "" if self.card == CARD else "_unaligned"
        return f"{self.form}_{self.samples}x{aligned}"

    @property
    def bloom(self) -> bool:
        return self.form in ("bloom", "rays_off")

    @property
    def rays(self) -> bool:
        return self.form in ("bloom", "alone")


CASES = tuple(Case(form, samples) for samples in SAMPLES for form in FORMS) + (
    Case("bloom", 1, UNALIGNED), Case("alone", 1, UNALIGNED), Case("alone", 4, UNALIGNED))


def allocation(card) -> tuple[int, int]:
    from rendering.native.scene_targets import bucket_pixels

    return bucket_pixels(card[0]), bucket_pixels(card[1])


def rays_size(card) -> tuple[int, int]:
    """Half the scene's allocation."""
    aw, ah = allocation(card)
    return max(1, aw // 2), max(1, ah // 2)


def program(case: Case, packs: dict):
    """(passes, targets, settings) of ``case`` for the native core."""
    from rendering.native.mode import BloomStep, CompositeStep, ModePass, ModeTarget, TargetAttachment

    colour = (TargetAttachment("colour", "rgba8"),)
    if case.bloom:
        colour += (TargetAttachment("emission", "rgba16f"),)
    targets = [ModeTarget("scene", colour, samples=int(case.samples))]
    scene_pack = "shafts_scene_emission" if case.bloom else "shafts_scene"
    passes = [ModePass("draw", packs[scene_pack], "replace", target="scene")]
    if case.rays:
        targets.append(ModeTarget("rays", (TargetAttachment("light", "r16f"),), size=rays_size(case.card),
                                  allocation="exact"))
        passes.append(ModePass("rays", packs["shafts_rays"], "replace", target="rays"))
    if case.bloom:
        passes.append(BloomStep("bloom", "scene.emission"))
    passes.append(CompositeStep("show", "overlay_glow", "scene.colour", glow="bloom.glow" if case.bloom else None,
                                shafts="rays.light" if case.rays else None))
    return tuple(passes), tuple(targets), settings(case)


def settings(case: Case) -> dict:
    """The values the case's passes and core composite read (the core refuses a name nothing reads)."""
    names = {"u_ss_colour", "u_ss_edge", "u_ss_emission", "u_hdr_exposure"}
    if case.bloom:
        names.add("u_bloom_strength")
    if case.rays:
        names |= {"u_sr_source", "u_shaft_colour"}
    return {k: v for k, v in VALUES.items() if k in names}


# ------------------------------------------------------------------------------------------------------- judgement


def translucent(card):
    """The scene's translucent pixels (``SCENE_TEXT``'s coverage, rounded into RGBA8), per content row, top first."""
    import numpy as np

    w, h = card
    x, y = np.meshgrid((np.arange(w) + 0.5) / w, 1.0 - (np.arange(h) + 0.5) / h)
    t = np.clip((np.hypot((x - 0.3) * ASPECT, y - 0.45) - 0.08) / 0.08, 0.0, 1.0)
    cover = np.where(y > 0.8, 0.5, 1.0) * t * t * (3.0 - 2.0 * t) * (x <= VALUES["u_ss_edge"])
    alpha = np.rint(cover * 255.0)
    return (alpha > 0) & (alpha < 255)


def judge(candidate: dict, reference: dict, mask) -> dict:
    """``FRAME_RULE``: exact outside ``mask`` (``translucent``), one level on it. The colour channels alone: a native
    frame is the hidden host's opaque surface read back, its alpha 255 everywhere."""
    import numpy as np

    from tools import pixel_tolerance as pt

    rule = pt.Tolerance("n55 shafts composite", masked_level=FRAME_RULE_LEVEL, tie_pixels=FRAME_RULE_TIES,
                        scatter_pixels=FRAME_RULE_SCATTER)
    a, b = candidate["array"][..., :3], reference["array"][..., :3]
    result = pt.judge(a, b, rule, mask=mask)
    delta = np.abs(a.astype(np.int32) - b.astype(np.int32)).max(axis=2)
    result["differing_pixels"] = int((delta > 0).sum())
    result["max_level"] = int(delta.max()) if delta.size else 0
    return result


def frames_path(out: Path, name: str) -> Path:
    path = out / "work"
    path.mkdir(parents=True, exist_ok=True)
    return path / f"shafts_{name}.npz"


def _store(out: Path, name: str, frames: dict) -> None:
    import numpy as np

    arrays = {f"{case}|{key}": entry["array"] for case, entries in frames.items()
              for key, entry in entries.items() if isinstance(entry, dict) and "array" in entry}
    np.savez_compressed(frames_path(out, name), **arrays)


def _restore(out: Path, name: str) -> dict:
    import numpy as np

    path = frames_path(out, name)
    if not path.exists():
        return {}
    data = np.load(path)
    frames: dict = {}
    for key in data.files:
        case, entry = key.split("|")
        frames.setdefault(case, {})[entry] = {"array": data[key]}
    return frames


# ------------------------------------------------------------------------------------------------------- native


def round_native(core, engine, app, api: str, packs: dict, out: Path) -> dict:
    """Each case's native frame (each API), the program's description of its composite, nothing left failing."""
    import post_stage_check as psc
    import scene_target_check as stc

    frames, failed, described = {}, [], {}
    host = psc._host(core, (max(c.card[0] for c in CASES), max(c.card[1] for c in CASES)))
    try:
        for case in CASES:
            passes, targets, values = program(case, packs)
            scene = stc.Scene(core, engine, host, case.card, 1.0, packs, passes=passes, targets=targets,
                              settings=values)
            try:
                textures = scene.targets(app)
                frames[case.name] = {"native": psc._entry(psc._frame(host, case.card), case.card)}
                if "rays.light" in textures:
                    frames[case.name]["rays"] = textures["rays.light"]
                state = scene.mode.state()
            finally:
                psc._close(scene, host, app)
            if state.get("content_failing"):
                failed.append(f"{case.name}: {state.get('content_failure')}")
            show = next((p for p in (state.get("program") or {}).get("passes", ()) if p.get("name") == "show"), {})
            want = {"bloom": "with_glow", "alone": "alone", "rays_off": None}[case.form]
            shafts_sampler = [s for s in show.get("samplers", ()) if s.get("name") == "uShafts"]
            described[case.name] = {"shafts": show.get("shafts"), "samplers": show.get("samplers")}
            if show.get("shafts") != want or bool(shafts_sampler) != case.rays or any(
                    s.get("filter") != "linear" for s in shafts_sampler):
                failed.append(f"{case.name}: the composite is described as {described[case.name]}")
    finally:
        host.close()
    _store(out, api, frames)
    return {"pass": not failed, "failed": failed, "described": described}


def cross_compare(out: Path, apis) -> dict:
    """Rule (b): native Vulkan against native OpenGL."""
    opengl, vulkan = _restore(out, "opengl"), _restore(out, "vulkan")
    result: dict = {"rule_b": {}, "failed": []}
    for case in CASES if set(apis) == {"opengl", "vulkan"} else ():
        if case.name not in vulkan or case.name not in opengl:
            result["failed"].append(f"rule b: {case.name} missing")
            continue
        verdict = judge(vulkan[case.name]["native"], opengl[case.name]["native"], translucent(case.card))
        result["rule_b"][case.name] = {k: verdict.get(k) for k in ("pass", "differing_pixels", "max_level")}
        if not verdict["pass"]:
            result["failed"].append(f"rule b: {case.name} ({verdict['reasons']})")
    result["pass"] = not result["failed"]
    return result
