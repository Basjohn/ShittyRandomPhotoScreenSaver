"""The core's upscale step (ABI 70, Docs/Guides/Upscalers_DLSS_FSR.md P2.1), GPU-free: Extruded Bubble's on variant parses
with its step, the out's attachment derived load/store and the scene's depth sampled; each malformed step is refused."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests import native_core_sources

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
    {"model": "K"},                                   # DLSS's model by its small letter (ABI 97)
    {"model": "light"},
    {"model": ""},                                    # the library's own choice is not named at all
    {"upscale": "fsr", "camera": "scene_motion.shells_u_projection", "model": "e"},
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


def test_a_model_is_named_by_its_letter_and_another_one_is_made_at_once(core, on_variant):
    """Any letter is admitted: whether the library still has that model is its own matter, and one it lacks refuses nothing. A
    change of it waits for no settling, as a resize's does: the card's size is what it was."""
    from rendering.native.mode import DLSS_MODEL

    declared, packs = on_variant
    assert _step(declared)["model"] == DLSS_MODEL                              # every program names the one the app draws with
    for letter in ("", "a", "e", "k", "z"):
        copy = json.loads(json.dumps(declared))
        _step(copy).pop("model")
        _step(copy).update({"model": letter} if letter else {})
        layout = _layout(core, copy, packs)
        assert next(p for p in layout["passes"] if p["name"] == "scene_dlss")["upscale"]["model"] == letter
    steps = _steps(core, [_record(11 * k, model=1 if k < 20 else 11) for k in range(40)])
    assert [k for k, step in enumerate(steps) if step["makes"]] == [0, 20], steps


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


@pytest.mark.parametrize("change, admitted", [
    ({}, True),
    ({"depth": True}, False),                             # the step writes no depth
    ({"mips": True}, False),                              # nor any level under the first
    ({"colour": "two"}, False),                           # nor a second attachment
])
def test_a_step_may_be_the_first_to_write_its_out_only_where_it_writes_all_of_it(core, change, admitted):
    """ABI 96: Concrete Rain's upscaled picture has no pass before the step (the core clears it all the same)."""
    from core.settings.concrete_rain_streets import NAMES
    from rendering.native.concrete_rain_values import program
    from rendering.native.mode import program_json

    built = program((NAMES[0], "dlss", True))
    text, packs = program_json(built["passes"], built["targets"], images=built["images"])
    declared = json.loads(text)
    step = _step(declared)
    name = step["out"].partition(".")[0]
    assert not any(p.get("target") == name for p in declared["passes"][:declared["passes"].index(step)])
    out = next(t for t in declared["targets"] if t["name"] == name)
    if "colour" in change:
        change = {"colour": [*out["colour"], dict(out["colour"][0], name="more")]}
    out.update(change)
    if admitted:
        assert _layout(core, declared, packs)["passes"]
    else:
        with pytest.raises(Exception, match="before any pass drew"):
            _layout(core, declared, packs)


def test_the_upscale_state_and_its_harness_controls(core):
    """ABI 74 (P3): NGX initialises off the frame; upscale_state reports each device's hold and the lifted and evaluated
    frames, and the two harness controls (a take waits for DLSS; DLSS treated as unavailable) are the module's."""
    module = core.module
    state = json.loads(module.upscale_state())
    assert {"devices", "lifted", "evaluated", "made", "refusals", "refused", "wait_ready", "lift_only"} <= set(state)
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


# ABI 94: NVIDIA's driver stood still for good where a device was made while NGX started on another one.
#: The calls into NGX that take the driver's two locks as a device's making does. A frame's evaluate is none of them.
NGX_CALLS = ("b.deviceExtensions(reinterpret_cast", "b.facts(instance", "b.requirements(reinterpret_cast",
             "b.init(reinterpret_cast", "b.init(vkInstance", "bridge().shutdown(", "bridge().release(feature")


def _device_calls_are_alone(text: str) -> bool:
    return all(text.count(call) == 1
               and re.search(r"const UpscaleDriverScope \w+;[^\n]*\n[^\n{}]*" + re.escape(call), text)
               for call in ("createDevice(physDev", "destroyDevice(device"))


def _ngx_waits_its_turn(text: str) -> bool:
    scope = re.escape("UpscaleCallScope calls(UpscaleMethod::Dlss, false);")
    return all(text.count(call) == 1 and re.search(scope + r"(?:[^\n]*\n){1,4}[^\n]*" + re.escape(call), text)
               for call in NGX_CALLS)


def test_a_device_is_never_made_or_ended_beside_ngxs_own_calls():
    """One lock over both, and one order of the two locks a caller holds. What the driver does with it is
    ``native/core/python/device_start_check.py``'s, on an RTX card."""
    context = (native_core_sources.SRC / "vulkan_context.cpp").read_text(encoding="utf-8")
    upscalers = (native_core_sources.SRC / "upscalers.cpp").read_text(encoding="utf-8")
    assert _device_calls_are_alone(context) and _ngx_waits_its_turn(upscalers)
    others = [path.name for path in native_core_sources.SRC.glob("*.cpp")
              if re.search(r"PFN_vk(?:Create|Destroy)Device\b", path.read_text(encoding="utf-8"))]
    assert others == ["vulkan_context.cpp"]
    taken = native_core_sources.body("UpscaleCallScope::UpscaleCallScope(")
    assert 0 < taken.index("g_driverTurn.lock();") < taken.index("calls.lock();")
    # The controls: a call that lost its scope, on either side.
    assert not _device_calls_are_alone(re.sub(r"const UpscaleDriverScope alone;", "", context, count=1))
    assert not _ngx_waits_its_turn(upscalers.replace("UpscaleCallScope calls(UpscaleMethod::Dlss, false);", "", 1))


# ABI 89: when a feature is made, and how the method takes over (scene_upscale.h UpscaleRule, no GPU).
CARD, SMALLER = (1200, 900), (1170, 878)


def _record(ms, card=CARD, **more):
    return {"ms": ms, "card": list(card), "render": [round(card[0] * 2 / 3), round(card[1] * 2 / 3)], **more}


def _steps(core, records):
    return json.loads(core.module.upscale_steps(json.dumps(records)))


def _rest(after, card, count=40, **more):
    return [_record(after + 11 * n, card, **more) for n in range(1, count + 1)]


@pytest.mark.parametrize("every, count", [(16, 40), (120, 8), (200, 8)], ids=["drag", "wheel", "slow wheel"])
def test_a_resize_makes_one_feature_and_only_once_it_has_stopped(core, every, count):
    """A feature costs about 32 ms of the frame that makes it: 40 steps of a drag made 40. The scene is lifted meanwhile."""
    before = [_record(0), _record(11)]
    sizes = [(1200 + 12 * n, 900 + 9 * n) for n in range(1, count + 1)]
    moving = [_record(11 + every * n, size) for n, size in enumerate(sizes, 1)]
    steps = _steps(core, before + moving + _rest(moving[-1]["ms"], sizes[-1]))
    assert steps[0]["makes"] and steps[0]["share"] == 1                 # the first size is no change: made at once
    during, after = steps[2:2 + count], steps[2 + count:]
    assert not any(s["makes"] or s["draws"] for s in during) and all(s["asks"] for s in during)
    assert sum(s["makes"] for s in after) == 1
    assert sum(not s["draws"] for s in after) * 11 < 300                # the settling itself is short


def test_a_drag_back_to_its_first_size_needs_no_new_feature(core):
    steps = _steps(core, [_record(0), _record(16, SMALLER), _record(32), *_rest(32, CARD)])
    assert sum(s["makes"] for s in steps) == 1 and not steps[2]["draws"] and steps[-1]["draws"]


def test_a_refused_size_is_asked_for_once(core):
    """A card too small for DLSS asked NGX for a feature in every frame. Another size is a new question."""
    steps = _steps(core, [_record(11 * n, refuse=True) for n in range(30)])
    assert [s["refused"] for s in steps] == [True] + [False] * 29
    assert {s["step"] for s in steps} == {"lift"} and not any(s["asks"] for s in steps)
    steps = _steps(core, [_record(0, refuse=True), _record(11, SMALLER), *_rest(11, SMALLER)])
    assert sum(s["makes"] for s in steps) == 1


def test_the_method_takes_over_in_small_steps(core):
    """From the lifted scene, after a resize as after its own start: its share only grows, and in small steps."""
    for lifted in ([_record(0), _record(16, SMALLER), *_rest(16, SMALLER, 60)],
                   [*_rest(0, CARD, 5, hold="pending"), *_rest(55, CARD, 40)]):
        steps = _steps(core, lifted)
        last = max(n for n, s in enumerate(steps) if not s["draws"])
        shares = [0.0, *(s["share"] for s in steps[last + 1:])]
        grown = [b - a for a, b in zip(shares, shares[1:])]
        assert shares[-1] == 1 and min(grown) >= 0 and max(grown) < 0.1
    # Another thread's hold on the lock lifts one frame of a card at rest; the method is back whole, as before.
    steps = _steps(core, [*_rest(0, CARD), _record(500, busy=True), _record(511)])
    assert not steps[-2]["draws"] and steps[-1]["share"] == 1


def test_a_resting_card_records_until_it_is_sharp_and_then_stops(core):
    """A paused card brings no frame of its own: its last resize step would stay lifted, and one record of the method
    has rough edges. A start that failed asks for nothing."""
    steps = _steps(core, [_record(0), _record(16, SMALLER), *_rest(16, SMALLER, 120)])
    asking = [s["asks"] for s in steps]
    whole = next(n for n, s in enumerate(steps) if n > 2 and s["share"] == 1)
    assert all(asking[:whole + 8]) and not any(asking[-20:])
    assert not any(s["asks"] or s["draws"] for s in _steps(core, _rest(0, CARD, hold="failed")))
    takes = _steps(core, [_record(11 * n, (1200 + n, 900), wait_ready=True) for n in range(5)])
    assert all(s["makes"] and s["share"] == 1 for s in takes)            # a take's frames are the method's at every size
