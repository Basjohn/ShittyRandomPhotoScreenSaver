"""N5.3's C++ boxes (Extruded Spectrum, then Sphere; ABI 49), GPU-free (Current_Plan.md N5.3; ``native/core/src/abi.h``
49; the drawn proofs are ``post_stage_check.py --rounds declared_fade``, ``native/core/python/n53_core_check.py``).

The declared fade: an overlay or overlay_glow composite step's ``"fade": "none"`` draws at a constant ``u_fade`` of 1
(the program's own passes carry the content fade). The face's ``CompositeStep``, the core's parse, pack and
description, the forms that read ``u_fade``, and the harness's pure judgement. Each test holds its negative control.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "native" / "core" / "src"
SHADERS = ROOT / "native" / "core" / "shaders"
HARNESS = ROOT / "native" / "core" / "python"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))


def _source(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def _n53():
    import n53_core_check

    return n53_core_check


def _code(text: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


# ------------------------------------------------------------------------------------------------ the declared fade

def test_the_face_declares_fade_none_on_the_overlay_forms_only():
    from rendering.native.mode import CompositeStep

    plain = CompositeStep("show", "overlay", "scene.colour")
    assert "fade" not in plain.declaration()                     # control: every existing program declares as before
    assert CompositeStep("show", "overlay", "scene.colour", fade="none").declaration()["fade"] == "none"
    glow = CompositeStep("show", "overlay_glow", "scene.colour", glow="bloom.glow", fade="none")
    assert glow.declaration()["fade"] == "none" and glow.declaration()["glow"] == "bloom.glow"
    shafts = CompositeStep("show", "overlay_glow", "scene.colour", shafts="rays.light", fade="none")
    assert shafts.declaration()["fade"] == "none"
    for bad in (dict(form="opaque", fade="none"), dict(form="opaque_glow", glow="bloom.glow", fade="none"),
                dict(form="overlay", fade="card"), dict(form="overlay", fade="")):
        with pytest.raises(ValueError):
            CompositeStep("show", scene="scene.colour", **bad)


def test_only_the_overlay_forms_read_u_fade():
    reads = {name: "u_fade" in _code((SHADERS / name).read_text(encoding="utf-8"))
             for name in ("composite_overlay.frag", "composite_overlay_glow.frag", "composite_overlay_shafts.frag",
                          "composite_overlay_shafts_alone.frag", "composite_opaque.frag", "composite_opaque_glow.frag")}
    # The option is admitted exactly where the fade is applied (the opaque forms have nothing to declare away).
    assert reads == {"composite_overlay.frag": True, "composite_overlay_glow.frag": True,
                     "composite_overlay_shafts.frag": True, "composite_overlay_shafts_alone.frag": True,
                     "composite_opaque.frag": False, "composite_opaque_glow.frag": False}


def _fade_problems(cpp: str) -> list[str]:
    parse = cpp[cpp.index('const bool withFade = o.contains(QStringLiteral("fade"));'):]
    parse = parse[:parse.index("const char *blend =")]
    wanted = ("+ (withFade ? 1 : 0)",
              '(withFade && (fade != QJsonValue(QStringLiteral("none"))',
              "(form != CompositeForm::Overlay && form != CompositeForm::OverlayGlow)",
              "pass.compositeFadeNone = withFade;")
    problems = [w for w in wanted if w not in parse]
    pack = cpp[cpp.index("bool ModeProgram::packFrame("):]
    pack = pack[:pack.index("\n}\n")]
    if 'pass.compositeFadeNone && pass.stage == StageKind::Composite && member.name == "u_fade"' not in pack:
        problems.append("packFrame does not hold the declared composite's u_fade")
    elif "values[0] = 1.0;" not in pack:
        problems.append("packFrame does not write 1")
    if 'p.insert(QStringLiteral("fade"), QStringLiteral("none"));' not in cpp:
        problems.append("the description does not name the declared fade")
    return problems


def test_the_core_parses_packs_and_describes_the_declared_fade():
    cpp = _source("mode_content.cpp")
    assert _fade_problems(cpp) == []
    assert "bool compositeFadeNone = false;" in _source("mode_content.h")
    # Controls: the option admitted on an opaque form; packFrame filling every pass's u_fade with 1; no description.
    assert _fade_problems(cpp.replace("(form != CompositeForm::Overlay && form != CompositeForm::OverlayGlow)",
                                      "false"))
    assert _fade_problems(cpp.replace("pass.compositeFadeNone && pass.stage == StageKind::Composite && ", ""))
    assert _fade_problems(cpp.replace('p.insert(QStringLiteral("fade"), QStringLiteral("none"));', ""))


def _abi_49_entry(header: str) -> str:
    entry = header[header.index("// 49 (N5.3"):]
    end = entry.index("\n// 50 (") if "\n// 50 (" in entry else entry.index("#define SRPSS_NATIVE_CORE_ABI")
    return entry[:end]


def test_the_abi_49_entry_is_in_the_header_and_the_loader_speaks_it():
    header = _source("abi.h")
    defined = int(re.search(r"^#define SRPSS_NATIVE_CORE_ABI (\d+)$", header, re.M).group(1))
    assert defined >= 49 and defined == loader.EXPECTED_ABI
    entry = _abi_49_entry(header)
    for phrase in ('"fade": "none"', "overlay_glow", "refused", "Backward compatible"):
        assert phrase in entry
    assert "red_float" not in entry                               # control: the 48 entry's words are not counted


# ------------------------------------------------------------------------------------------------ the fade harness

def _fade_frame(form: str, fade: float, card=None):
    """A frame as the analytic rule names it (what the hidden host should read back)."""
    import numpy as np

    n53 = _n53()
    w, h = card or n53.CARD
    expected = n53.fade_expected(form, fade)
    frame = np.zeros((h, w, 4), np.uint8)
    frame[..., 3] = 255
    frame[:, :w // 2, :3] = expected["left"]
    frame[:, w // 2:, :3] = expected["right"]
    return frame


def test_the_fade_rule_holds_the_single_fade_and_catches_the_doubled_one():
    n53 = _n53()
    for fade in n53.FADES:
        assert n53.judge_fade(_fade_frame("declared", fade), "declared", fade)["pass"]
    # The plain and declared programs name the same frame; the doubled one at 0.5 leaves the bound.
    assert n53.fade_expected("plain", 0.5) == n53.fade_expected("declared", 0.5)
    doubled = _fade_frame("double", 0.5)
    assert n53.judge_fade(doubled, "double", 0.5)["pass"]
    assert not n53.judge_fade(doubled, "declared", 0.5)["pass"]
    # One level inside the bound passes; one past it fails.
    near = _fade_frame("declared", 0.5)
    near[10, 10, 0] += n53.FADE_LEVEL
    assert n53.judge_fade(near, "declared", 0.5)["pass"]
    near[10, 10, 0] += 1
    assert not n53.judge_fade(near, "declared", 0.5)["pass"]


def test_the_fade_verdict_needs_the_control_caught_and_the_description():
    n53 = _n53()
    frames = {(form, s, f): _fade_frame(form, f) for form in n53.FADE_FORMS for s in n53.SAMPLES for f in n53.FADES}
    described = {(form, s): ({"fade": "none"} if form == "declared" else {}) for form in n53.FADE_FORMS
                 for s in n53.SAMPLES}
    verdict = n53.fade_verdict(frames, described)
    assert verdict["pass"], verdict["failed"]
    assert len(verdict["control_caught"]) == len(n53.SAMPLES)
    assert len(verdict["plain_hashes"]) == len(n53.SAMPLES) * len(n53.FADES)
    # Controls: the doubled program drawing the single fade (the option ignored by the core) is caught twice (its own
    # rule, and the control no longer told apart); a declared composite described without its fade fails.
    ignored = dict(frames)
    for s in n53.SAMPLES:
        ignored[("double", s, 0.5)] = _fade_frame("declared", 0.5)
    assert not n53.fade_verdict(ignored, described)["pass"]
    undescribed = {**described, ("declared", 1): {}}
    assert not n53.fade_verdict(frames, undescribed)["pass"]
    # The declared composite drawing the composite's fade over the pass's (the box's negative control) fails.
    squared = {**frames, ("declared", 2, 0.5): _fade_frame("double", 0.5)}
    assert not n53.fade_verdict(squared, described)["pass"]


def test_the_fade_programs_declare_the_option_on_the_declared_composite_alone():
    n53 = _n53()
    packs = {name: b"pack" for name in n53.texts()}
    for form in n53.FADE_FORMS:
        passes, targets, values = n53.fade_program(form, 2, packs)
        show = passes[-1].declaration()
        assert show.get("fade") == ("none" if form == "declared" else None), form
        assert targets[0].samples == 2 and values["u_fs_own"] == (0.0 if form == "plain" else 1.0)
    with pytest.raises(ValueError):
        n53.fade_program("other", 1, packs)


def test_the_rounds_are_wired_into_post_stage_check():
    import post_stage_check

    n53 = _n53()
    for name in n53.ROUNDS:
        assert name in post_stage_check.ALONE_ROUNDS
    text = (HARNESS / "post_stage_check.py").read_text(encoding="utf-8")
    assert "packs.update(n53.bake(Path(scratch)))" in text
    assert '"declared_fade": lambda: n53.round_declared_fade(core, engine, app, args.api, packs)' in text


def test_the_harness_shaders_bake_for_every_shipped_target(tmp_path):
    n53 = _n53()
    packs = n53.bake(tmp_path)
    assert set(packs) == set(n53.texts()) and all(len(data) > 0 for data in packs.values())
