"""The core's upscale step (ABI 70, Docs/Guides/Upscalers_DLSS_FSR.md P2.1), GPU-free: Extruded Bubble's on variant parses
with its step, the out's attachment derived load/store and the scene's depth sampled; each malformed step is refused."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import MODULE_DIR  # noqa: E402


@pytest.fixture(scope="module")
def core():
    from rendering import native

    return native.load(MODULE_DIR)


@pytest.fixture(scope="module")
def on_variant():
    from rendering.native.extruded_bubble_program import program
    from rendering.native.mode import program_json

    built = program((4, True, False, "upscale"))
    declared, packs = program_json(built["passes"], built["targets"], built["streams"], built["buffers"],
                                   built["images"], unread=built["unread"])
    return json.loads(declared), packs


def _layout(core, declared, packs):
    return json.loads(core.module.mode_program_layout(json.dumps(declared), packs))


def _step(declared):
    return next(p for p in declared["passes"] if p.get("upscale"))


def test_the_on_variant_parses_with_its_step(core, on_variant):
    declared, packs = on_variant
    layout = _layout(core, declared, packs)
    step = next(p for p in layout["passes"] if p["name"] == "scene_dlss")["upscale"]
    assert (step["colour"], step["depth"], step["motion"], step["out"]) == (
        "scene.colour", "scene.depth", "motion.colour", "upscaled.colour")
    assert len(step["jitter"]) == len(_step(declared)["jitter"]) and step["jitter_sign"] == [1, 1]
    assert step["quality"] == "quality"                       # DLSS Quality unless the step names Balanced (ABI 75)
    assert step["method"] == "dlss" and step["camera"] is None
    targets = {t["name"]: t for t in layout["targets"]}
    colours = {c["name"]: c for c in targets["upscaled"]["colour"]}
    assert colours["colour"].get("load_store") is True and not colours["emission"].get("load_store")
    assert targets["scene"]["depth_sampled"] is True
    # ABI 85: what an upscaler reads fills its image (DLSS broke on inputs that start 21 or 32 rows in).
    assert targets["scene"]["allocation"] == targets["motion"]["allocation"] == "exact"
    assert targets["upscaled"]["allocation"] == "bucket"


@pytest.mark.parametrize("edit", [
    {"out": "scene.colour"},                          # the out is an unscaled target's
    {"colour": "upscaled.colour"},                    # the colour a scaled target's
    {"depth": "near.depth"},                          # the depth the colour's own target's
    {"motion": "upscaled.colour"},                    # the motion a scaled target's
    {"upscale": "xess"},                              # DLSS or FSR (ABI 79)
    {"upscale": "fsr"},                               # FSR names its camera
    {"upscale": "fsr", "camera": "scene_motion.no_such_member"},
    {"upscale": "fsr", "camera": "no_such_pass.shells_u_projection"},
    {"camera": "scene_motion.u_target_px"},           # a mat4, not a vec2
    {"jitter": [["beads_u_projection", 8, 9, 2]]},    # a sign is 1 or -1
    {"jitter": [["beads_u_projection", 8, 8, 1]]},    # two floats apart
    {"jitter_sign": [1, 0]},
    {"ngx_jitter_sign": [1, 1]},                      # renamed jitter_sign (ABI 79)
    {"quality": "performance"},                       # Quality or Balanced (ABI 75)
    {"surprise": 1},                                  # an unknown key
])
def test_a_malformed_step_is_refused(core, on_variant, edit):
    declared, packs = on_variant
    copy = json.loads(json.dumps(declared))
    _step(copy).update(edit)
    with pytest.raises(Exception):
        _layout(core, copy, packs)


def test_the_fsr_variant_parses_with_its_camera(core):
    """ABI 79 (P4): FSR's variant is DLSS's program with FSR's step, reading the motion pass's projection each frame."""
    from rendering.native.extruded_bubble_program import program
    from rendering.native.mode import program_json

    built = program((4, True, False, "upscale", "fsr"))
    declared, packs = program_json(built["passes"], built["targets"], built["streams"], built["buffers"],
                                   built["images"], unread=built["unread"])
    step = next(p for p in _layout(core, json.loads(declared), packs)["passes"] if p["name"] == "scene_fsr")["upscale"]
    assert step["method"] == "fsr" and step["camera"] == "scene_motion.shells_u_projection"
    assert step["jitter_sign"] == [1, 1]                  # the camera's offset in render pixels, rows down, as DLSS's
    assert (step["colour"], step["depth"], step["motion"], step["out"]) == (
        "scene.colour", "scene.depth", "motion.colour", "upscaled.colour")


def test_balanced_is_the_steps_own_choice(core, on_variant):
    declared, packs = on_variant
    copy = json.loads(json.dumps(declared))
    _step(copy)["quality"] = "balanced"
    step = next(p for p in _layout(core, copy, packs)["passes"] if p["name"] == "scene_dlss")["upscale"]
    assert step["quality"] == "balanced"


def test_a_second_step_and_a_step_before_its_inputs_are_refused(core, on_variant):
    """A step consumes one empty pack: a copy at the end is a second step; a copy first reads the scene before any pass
    drew it (each refusal its own message)."""
    declared, packs = on_variant
    twice = json.loads(json.dumps(declared))
    twice["passes"].append(dict(_step(declared), name="scene_dlss_again"))
    with pytest.raises(Exception, match="one upscale step"):
        _layout(core, twice, packs + [b""])
    early = json.loads(json.dumps(declared))
    early["passes"].insert(0, dict(_step(declared), name="scene_dlss_early"))
    with pytest.raises(Exception, match="before any pass drew"):
        _layout(core, early, [b""] + packs)


def test_the_upscale_state_and_its_harness_controls(core):
    """ABI 74 (P3): NGX initialises off the frame; upscale_state reports each device's hold and the lifted and evaluated
    frames, and the two harness controls (a take waits for DLSS; DLSS treated as unavailable) are the module's."""
    module = core.module
    state = json.loads(module.upscale_state())
    assert {"devices", "lifted", "evaluated", "wait_ready", "lift_only"} <= set(state)
    assert callable(module.upscale_prepare)    # ABI 75, 79: a method on every core device, Python's call when in use
    with pytest.raises(ValueError):
        module.upscale_prepare("xess")
    try:
        for control in ("upscale_wait_ready", "upscale_lift_only"):
            assert module.stage_control(control, True)
        state = json.loads(module.upscale_state())
        assert state["wait_ready"] is True and state["lift_only"] is True
    finally:
        for control in ("upscale_wait_ready", "upscale_lift_only"):
            module.stage_control(control, False)
    state = json.loads(module.upscale_state())
    assert state["wait_ready"] is False and state["lift_only"] is False
    assert not module.stage_control("upscale_no_such_control", True)      # an unknown control is refused
