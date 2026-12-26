"""N5.3's C++ boxes (Extruded Spectrum, then Sphere; ABI 49), GPU-free (Current_Plan.md N5.3; ``native/core/src/abi.h``
49; the drawn proofs are ``post_stage_check.py --rounds declared_fade``, ``native/core/python/n53_core_check.py``).

The declared fade: an overlay or overlay_glow composite step's ``"fade": "none"`` draws at a constant ``u_fade`` of 1
(the program's own passes carry the content fade). The face's ``CompositeStep``, the core's parse, pack and
description, the forms that read ``u_fade``, and the harness's pure judgement. Each test holds its negative control.

The depth clear: a ``{"name", "clear_depth": <target>}`` entry (``DepthClearStep``) clears a scene target's depth with
its colour kept, the target's next run begun on its depth-clearing render target. The face, the core's parse, record
and description (source shapes with mutation controls; the drawn proof is ``--rounds depth_clear``), the harness rule
with its controls (the clear left out, the clear writing colour, the clear reaching another target) and the cost rule.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from rendering.native import loader
from tests.native_core_sources import mode_header, mode_source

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
    plan = cpp[cpp.index("bool ModeProgram::planFrame("):]
    plan = plan[:plan.index("\n}\n")]
    pack = cpp[cpp.index("bool ModeProgram::packFrame("):]
    pack = pack[:pack.index("\n}\n")]
    if 'pass.compositeFadeNone && pass.stage == StageKind::Composite && member.name == "u_fade"' not in plan:
        problems.append("planFrame does not hold the declared composite's u_fade")
    elif "values[0] = 1.0;" not in pack:
        problems.append("packFrame does not write 1")
    if 'p.insert(QStringLiteral("fade"), QStringLiteral("none"));' not in cpp:
        problems.append("the description does not name the declared fade")
    return problems


def test_the_core_parses_packs_and_describes_the_declared_fade():
    cpp = mode_source()
    assert _fade_problems(cpp) == []
    assert "bool compositeFadeNone = false;" in mode_header()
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
    assert set(n53.ROUNDS) == {"declared_fade", "depth_clear"}
    for name in n53.ROUNDS:
        assert name in post_stage_check.ALONE_ROUNDS
    text = (HARNESS / "post_stage_check.py").read_text(encoding="utf-8")
    assert "packs.update(n53.bake(Path(scratch)))" in text
    assert '"declared_fade": lambda: n53.round_declared_fade(core, engine, app, args.api, packs)' in text
    assert '"depth_clear": lambda: n53.round_depth_clear(core, engine, app, args.api, packs)' in text


# ------------------------------------------------------------------------------------------------ the depth clear

def test_the_face_declares_the_depth_clear_step_without_a_pack():
    from rendering.native.mode import DepthClearStep, ModePass, program_json

    step = DepthClearStep("clear", "scene")
    assert step.declaration() == {"name": "clear", "clear_depth": "scene"}
    declared, packs = program_json((ModePass("draw", b"frag", "replace", target="scene"), step))
    assert packs == [b"frag", b""]                               # control: the draw keeps its pack, the step has none
    assert '"clear_depth": "scene"' in declared


def _block(text: str, start: str, end: str) -> str:
    body = text[text.index(start):]
    return body[:body.index(end)]


def _plain(text: str, token: str) -> bool:
    """``token`` is in ``text`` and never negated there (no ``!`` before any occurrence): a substring check that an
    inversion breaks."""
    return token in text and re.search(r"!\s*" + re.escape(token), text) is None


def _clear_problems(cpp: str, header: str, targets: str) -> list[str]:
    problems = []
    parse = _block(cpp, 'o.contains(QStringLiteral("clear_depth"))', 'o.contains(QStringLiteral("prefilter"))')
    for wanted in ("pass.depthClear = true;", "!fragmentPack.isEmpty()", "|| !program.targets.at(pass.target).depth ||",
                   "if (!drawn[pass.target])", "program.targets[pass.target].depthClear = true;"):
        if wanted not in parse:
            problems.append(f"parse: {wanted}")
    for refused in ("program.targets.at(pass.target).cube", "program.targets.at(pass.target).transparency()"):
        if not _plain(parse, refused):
            problems.append(f"parse: {refused} (not negated)")
    for refusal in ("if (o.size() != 2", "if (!drawn[pass.target]) {"):
        if refusal not in parse or "return false;" not in _block(parse, refusal, "\n            }"):
            problems.append(f"parse: the refusal {refusal!r} does not return")
    if "!pass.prefilter && !pass.depthClear" not in cpp:
        problems.append("a depth clear loads a fragment")
    when = _block(cpp, "if (!pass.when.isEmpty() && (", "*error")
    if "pass.depthClear" not in when:
        problems.append("a depth clear takes \"when\"")
    follows = _block(cpp, "if (!pass.depthClear)\n            continue;", "return false;")
    if "next->target != pass.target" not in follows or "next->stepOfItsOwn()" not in follows:
        problems.append("the entry after a clear is not held to a draw on its target")
    if "(pass.depthClear && pass.target == target.owner)" not in _block(cpp, "bool checkTransparencyOrder(", "\n}\n"):
        problems.append("a clear of a transparency owner is admitted before its resolve")
    if 'p.insert(QStringLiteral("clear_depth"), true);' not in cpp:
        problems.append("the description does not name the clear")
    record = _block(cpp, "if (pass.depthClear) {\n            // ABI 49", "continue;")
    if "depthClearPending[pass.target] = true;" not in record or not _plain(record, "cleared[pass.target]"):
        problems.append("the entry does not mark its target's next run")
    begin = _block(cpp, "const bool depthClears = ", "else\n")
    for wanted in ("!passClears", "depthClearPending[runTarget] = false;", "beginPassCounted(cb, t.depthClearTarget.get()"):
        if wanted not in begin:
            problems.append(f"record: {wanted}")
    for wanted in ("cleared[runTarget]", "depthClearPending[runTarget]"):
        if not _plain(begin.split(";", 1)[0], wanted):
            problems.append(f"record: {wanted} (not negated)")
    own = _block(header, "bool stepOfItsOwn() const", "}")
    if "depthClear" not in own:
        problems.append("a depth clear joins a run")
    made = re.search(r"t\.depthClearTarget\.reset\(rhi->newTextureRenderTarget\(description,\s*"
                     r"QRhiTextureRenderTarget::([A-Za-z|: ]+)\)", targets)
    if not made or made.group(1).strip() != "PreserveColorContents":
        problems.append("the depth-clearing target does not keep colour alone")
    if "t.decl.depthClear && t.depthTexture()" not in targets:
        problems.append("the depth-clearing target is not made for a cleared target with depth")
    if "|| depthClear != o.depthClear" not in targets:
        problems.append("a new clear does not make new objects")
    return problems


def test_the_core_parses_records_and_describes_the_depth_clear():
    cpp, header, targets = mode_source(), mode_header(), _source("scene_targets.cpp")
    assert _clear_problems(cpp, header, targets) == []
    # Controls: the clear admitted on a transparency target, its pending mark dropped, its run begun on the plain render
    # target, the clearing target made with the depth preserved (no clear), the step joining a run.
    assert _clear_problems(cpp.replace("|| program.targets.at(pass.target).transparency()) {", ") {"), header, targets)
    assert _clear_problems(cpp.replace("depthClearPending[pass.target] = true;", ";"), header, targets)
    assert _clear_problems(cpp.replace("beginPassCounted(cb, t.depthClearTarget.get()", "beginPassCounted(cb, t.renderTarget.get()"),
                           header, targets)
    assert _clear_problems(cpp, header, targets.replace(
        "QRhiTextureRenderTarget::PreserveColorContents))",
        "QRhiTextureRenderTarget::PreserveColorContents | QRhiTextureRenderTarget::PreserveDepthStencilContents))"))
    assert _clear_problems(cpp, header.replace("return depthClear ", "return false "), targets)


def test_the_audits_four_mutations_are_caught():
    """The N5.3 audit's mutations (each in memory, on the source text): the record's two ``cleared`` guards inverted,
    the return after the undrawn-target refusal dropped, the cube refusal inverted."""
    cpp, header, targets = mode_source(), mode_header(), _source("scene_targets.cpp")
    mutations = {
        "the entry's guard": ("&& cleared[pass.target])", "&& !cleared[pass.target])"),
        "the begin's guard": ("&& cleared[runTarget] && depthClearPending", "&& !cleared[runTarget] && depthClearPending"),
        "the undrawn refusal's return": (
            "(its first run \"\n                                        \"clears it)\")\n"
            "                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(program.targets.at("
            "pass.target).name));\n                return false;\n",
            "(its first run \"\n                                        \"clears it)\")\n"
            "                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(program.targets.at("
            "pass.target).name));\n"),
        "the cube refusal": ("|| program.targets.at(pass.target).cube\n", "|| !program.targets.at(pass.target).cube\n"),
    }
    for name, (before, after) in mutations.items():
        assert cpp.count(before) == 1, name
        assert _clear_problems(cpp.replace(before, after), header, targets), name


@pytest.fixture(scope="module")
def core():
    from rendering import native

    if not (ROOT / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd").is_file():
        pytest.skip("the native core is not built in this checkout")
    loaded = native.load(ROOT / "release" / "native_module")
    if loaded.abi < 49:
        pytest.skip(f"the built module speaks ABI {loaded.abi}; the depth clear and declared fade are ABI 49")
    return loaded


@pytest.fixture(scope="module")
def baked(tmp_path_factory):
    import post_stages

    return {**_n53().bake(tmp_path_factory.mktemp("n53")), **post_stages.bake_all(tmp_path_factory.mktemp("stages"))}


def _layout(core, passes, targets, patch=None):
    """The core's admission of the program (GPU-free); ``patch(entries)`` edits the declared passes first (what the
    Python face cannot declare)."""
    import json

    from rendering.native.mode import program_json

    declared, packs = program_json(passes, targets)
    if patch is not None:
        program = json.loads(declared)
        patch(program["passes"])
        declared = json.dumps(program)
    return json.loads(core.module.mode_program_layout(declared, packs))


def _refused_with(core, fragment, passes, targets, patch=None):
    with pytest.raises(ValueError) as caught:
        _layout(core, passes, targets, patch)
    assert fragment in str(caught.value), str(caught.value)


def _clear_case(baked, *, depth=True, clear_at=1, after="hero"):
    """A scene target drawn, cleared and drawn again (``after`` "other": a draw on a second target follows the clear
    instead), then composited."""
    from rendering.native.mode import CompositeStep, DepthClearStep, ModePass, ModeTarget, TargetAttachment

    fade = baked["n53_fade_scene"]

    def draw(name, target):
        state = dict(depth_test="less", depth_write=True) if depth else {}
        return ModePass(name, fade, "replace", target=target, **state)

    targets = [ModeTarget("scene", (TargetAttachment("colour", "rgba8"),), depth=depth)]
    passes = [draw("shadow", "scene"), draw("hero", "scene")]
    if after == "other":
        targets.append(ModeTarget("other", (TargetAttachment("colour", "rgba8"),), depth=True))
        passes.insert(1, draw("other_far", "other"))
    passes.insert(clear_at, DepthClearStep("clear", "scene"))
    passes.append(CompositeStep("show", "overlay", "scene.colour"))
    return tuple(passes), tuple(targets)


def _probe_case(baked, cube: bool):
    """The clear on a probe target with depth between two of its draws: a cube (its faces) or, the control, the same
    target plain."""
    from rendering.native.mode import CUBE_FACES, CompositeStep, DepthClearStep, ModePass, ModeTarget, TargetAttachment

    fade = baked["n53_fade_scene"]
    probe = ModeTarget("probe", (TargetAttachment("colour", "rgba16f"),), size=(64, 64), allocation="exact",
                       depth=True, cube=cube)
    scene = ModeTarget("scene", (TargetAttachment("colour", "rgba8"),), depth=True)
    faces = range(CUBE_FACES) if cube else (None,)

    def draw(name, face):
        return ModePass(name if face is None else f"{name}_f{face}", fade, "replace", target="probe", face=face,
                        depth_test="less", depth_write=True)

    passes = [draw("probe", f) for f in faces] + [DepthClearStep("clear", "probe")]
    passes += [draw("probe_again", f) for f in faces]
    passes += [ModePass("scene", fade, "replace", target="scene"), CompositeStep("show", "overlay", "scene.colour")]
    return tuple(passes), (probe, scene)


def _glass_case(baked, clear_on: str, between: bool):
    """Extruded Bubble's transparency shape (post_stages' solo program): the owner drawn, the clear and a second owner
    draw before the glass layers (or, ``between``, after the first layer), the layers, the resolve, the composite."""
    from rendering.native.mode import (CompositeStep, DepthClearStep, ModePass, ModeTarget, TargetAttachment,
                                       TransparencyResolve, TransparencyTarget)

    owner = ModeTarget("solo", (TargetAttachment("colour", "rgba8"),), depth=True)
    back = [ModePass("solo_back", baked["solo_back"], "replace", target="solo", depth_test="always", depth_write=True)]
    again = [DepthClearStep("clear", clear_on),
             ModePass("solo_again", baked["solo_back"], "replace", target="solo", depth_test="always", depth_write=True)]
    layers = [ModePass(f"solo_layer{n}", baked[f"solo_layer{n}"], "replace", target="solo_glass",
                       sorted_pack=baked[f"solo_layer{n}_sorted"]) for n in (1, 2, 3)]
    ordered = back + (layers[:1] + again + layers[1:] if between else again + layers)
    passes = (*ordered, TransparencyResolve("resolve", "solo_glass"), CompositeStep("show", "overlay", "solo.colour"))
    return passes, (owner, TransparencyTarget("solo_glass", "solo"))


@pytest.mark.qt
def test_the_built_core_admits_the_depth_clear_where_it_applies(core, baked, qt_app):
    n53 = _n53()
    for samples in n53.SAMPLES:
        layout = _layout(core, *n53.clear_program("clear", samples, baked)[:2])
        assert [p.get("clear_depth") for p in layout["passes"] if p["name"] == "clear"] == [True]
    _layout(core, *_clear_case(baked))                                       # every refusal's shared control
    _layout(core, *_probe_case(baked, cube=False))                           # the cube's control: the target plain
    _layout(core, *_glass_case(baked, "solo", between=False))                # the transparency controls


ENTRY = "depth-clear entry"


@pytest.mark.qt
def test_the_built_core_refuses_each_misplaced_depth_clear(core, baked, qt_app):
    # Each beside its admitted control (the test above): the one thing changed.
    _refused_with(core, ENTRY, *_clear_case(baked, depth=False))                         # a target without depth
    _refused_with(core, ENTRY, *_probe_case(baked, cube=True))                           # a cube
    _refused_with(core, ENTRY, *_glass_case(baked, "solo_glass", between=False))         # a transparency target
    _refused_with(core, "before any pass drew into it", *_clear_case(baked, clear_at=0))  # before any draw

    def when(entries):
        next(e for e in entries if e.get("clear_depth"))["when"] = "u_dc_gate"

    _refused_with(core, '"when" is a draw pass', *_clear_case(baked), patch=when)        # "when"
    _refused_with(core, "the entry after it is a draw pass", *_clear_case(baked, after="other"))
    _refused_with(core, "between its transparency target's first pass",
                  *_glass_case(baked, "solo", between=True))


@pytest.mark.qt
def test_the_built_core_refuses_the_declared_fade_on_an_opaque_form(core, baked, qt_app):
    n53 = _n53()
    passes, targets, _values = n53.fade_program("declared", 1, baked)
    layout = _layout(core, passes, targets)                                  # control: the overlay form admits it
    assert [p.get("fade") for p in layout["passes"] if p["name"] == "show"] == ["none"]

    def opaque(entries):
        entries[-1]["composite"] = "opaque"

    _layout(core, *n53.fade_program("plain", 1, baked)[:2], patch=opaque)    # control: opaque without the option
    _refused_with(core, '"fade"?: "none" (overlay and overlay_glow only)', passes, targets, patch=opaque)


def _clear_prime_problems(cpp: str, targets: str) -> list[str]:
    """Vulkan's defect B on the depth-clearing target: its depth begins from UNDEFINED with no external dependency, so
    the run's begin must follow an always-recorded ALL_COMMANDS barrier (the depth_clear round's WRITE_AFTER_WRITE)."""
    problems = []
    prime = _block(targets, "bool primeDepthForClear(", "\n}\n")
    if "depthBarrier(rhi, cb, depth, true, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT," not in prime:
        problems.append("the clear's barrier is not recorded every time into every later stage")
    if "VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT" not in prime:
        problems.append("the clear's barrier does not make the depth visible to every later access")
    if "if (!always && native.layout == VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL)" not in targets:
        problems.append("the barrier is skipped when the depth is already in its attachment layout")
    begin = _block(cpp, "const bool depthClears = ", "else\n")
    call = "if ((depthClears || depthBegun) && !skipDepthPrime() && primeDepthForClear(rhi, cb, t.depthTexture()))"
    if call not in begin:
        problems.append("the run on the depth-clearing target is not primed")
    elif begin.index(call) > begin.index("beginPassCounted(cb, t.depthClearTarget.get()"):
        problems.append("the prime comes after the pass's begin")
    return problems


def test_the_depth_clearing_run_is_primed_against_defect_b():
    cpp, targets = mode_source(), _source("targets.cpp")
    assert _clear_prime_problems(cpp, targets) == []
    # Controls: the barrier only when the layout differs (the old primeDepthForLoad's rule), into the fragment tests
    # alone, the call dropped, the call moved after the begin.
    assert _clear_prime_problems(cpp, targets.replace("depthBarrier(rhi, cb, depth, true,", "depthBarrier(rhi, cb, depth, false,"))
    assert _clear_prime_problems(cpp, targets.replace(
        "true, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,", "true, VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT,"))
    assert _clear_prime_problems(cpp.replace("primeDepthForClear(rhi, cb, t.depthTexture())", "false"), targets)
    call = ("            if ((depthClears || depthBegun) && !skipDepthPrime() && primeDepthForClear(rhi, cb, t.depthTexture()))\n"
            "                countDepthPrime();\n")
    assert call in cpp
    moved = cpp.replace(call, "").replace(
        "beginPassCounted(cb, t.depthClearTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, pending);",
        "beginPassCounted(cb, t.depthClearTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, pending);\n" + call)
    assert _clear_prime_problems(moved, targets)


def test_the_round_lists_every_failure_its_verdict_counts():
    n53 = _n53()
    frames = {"pass": True, "failed": [], "judged": {}, "control_caught": ["none_1x"]}
    dear = {"pass": False, "failed": ["2x: the entry adds 0.03 ms against the wipe's 0.009 ms"]}
    verdict = n53.clear_round_verdict(frames, dear, [])
    assert not verdict["pass"]
    assert verdict["failed"] == ["cost: 2x: the entry adds 0.03 ms against the wipe's 0.009 ms"]
    assert verdict["cost"] is dear and frames["failed"] == []      # the frames' verdict is not changed in place
    both = n53.clear_round_verdict({**frames, "pass": False, "failed": ["clear_1x: q"]}, dear, ["none_2x: lost"])
    assert both["failed"] == ["none_2x: lost", "clear_1x: q", f"cost: {dear['failed'][0]}"] and not both["pass"]
    # Control: every part passing passes, with nothing listed.
    fine = n53.clear_round_verdict(frames, {"pass": True, "failed": []}, [])
    assert fine["pass"] and fine["failed"] == []


def test_the_abi_49_entry_names_the_depth_clear():
    entry = _abi_49_entry(_source("abi.h"))
    for phrase in ('"clear_depth"', "PreserveColorContents", "never a cube or transparency target", "never \"when\""):
        assert phrase in entry
    assert "depth_clear" in entry and "Backward compatible: a program without one" in entry


def _clear_images(form: str, card=None):
    """The frame and ``other`` as the rule names them (what the hidden host should read back)."""
    import numpy as np

    n53 = _n53()
    w, h = card or n53.CARD
    expected = n53.clear_expected(form)
    images = []
    for key in ("frame", "other"):
        image = np.zeros((h, w, 4), np.uint8)
        image[..., 3] = 255
        for q in range(4):
            image[:, q * w // 4:(q + 1) * w // 4, :3] = expected[key][q]
        images.append(image)
    return images


def test_the_clear_rule_holds_the_clear_and_catches_each_control():
    n53 = _n53()
    frame, other = _clear_images("clear")
    assert n53.judge_clear(frame, other, "clear")["pass"]
    assert n53.clear_expected("wipe") == n53.clear_expected("clear")
    # The clear left out: the hero loses Q2 to the shadow's depth.
    left_out, _ = _clear_images("none")
    assert n53.judge_clear(left_out, other, "none")["pass"]
    assert not n53.judge_clear(left_out, other, "clear")["pass"]
    # The clear writing colour: the shadow's own quarter (Q1) cleared to black.
    painted = frame.copy()
    painted[:, :n53.CARD[0] // 4, :3] = n53.BLACK
    assert not n53.judge_clear(painted, other, "clear")["pass"]
    # The clear reaching the other target: its far pass wins everywhere.
    reached = other.copy()
    reached[..., :3] = n53.YELLOW
    assert not n53.judge_clear(frame, reached, "clear")["pass"]
    # No other target read: never a pass.
    assert not n53.judge_clear(frame, None, "clear")["pass"]


def test_the_clear_verdict_needs_the_control_caught_and_the_description():
    n53 = _n53()
    frames, others, described = {}, {}, {}
    for form in n53.CLEAR_FORMS:
        for s in n53.SAMPLES:
            frames[(form, s)], others[(form, s)] = _clear_images(form)
            described[(form, s)] = {"clear_passes": ["clear"] if form == "clear" else [],
                                    "targets": {"scene": form == "clear", "other": False}}
    verdict = n53.clear_verdict(frames, others, described)
    assert verdict["pass"], verdict["failed"]
    assert len(verdict["control_caught"]) == len(n53.SAMPLES)
    # Controls: the left-out program drawing as the clear (the clear never needed) fails; a clear undescribed fails.
    unneeded = {**frames, ("none", 4): _clear_images("clear")[0]}
    assert not n53.clear_verdict(unneeded, others, described)["pass"]
    undescribed = {**described, ("clear", 2): {"clear_passes": [], "targets": {"scene": False, "other": False}}}
    assert not n53.clear_verdict(frames, others, undescribed)["pass"]
    assert not n53.clear_verdict({**frames, ("clear", 1): _clear_images("none")[0]}, others, described)["pass"]


def test_the_cost_verdict_holds_the_entry_to_the_wipes_time():
    n53 = _n53()
    costs = {(form, s): {"median_ms": base} for s in n53.SAMPLES
             for form, base in (("none", 1.0), ("clear", 1.01), ("wipe", 1.2))}
    verdict = n53.cost_verdict(costs)
    assert verdict["pass"], verdict["failed"]
    assert verdict["added_median_ms"]["4x"] == {"clear": 0.01, "wipe": 0.2}
    assert not n53.cost_verdict({**costs, ("clear", 2): {"median_ms": 1.3}})["pass"]   # control: dearer than the wipe
    assert not n53.cost_verdict({**costs, ("wipe", 1): {"median_ms": None}})["pass"]   # control: no time read


def test_the_clear_programs_place_the_clear_between_the_shadow_and_the_hero():
    from rendering.native.mode import DepthClearStep, ModePass, program_json

    n53 = _n53()
    packs = {name: b"pack" for name in n53.texts()}
    for form in n53.CLEAR_FORMS:
        passes, targets, values = n53.clear_program(form, 4, packs)
        names = [p.name for p in passes]
        between = names[names.index("shadow") + 1:names.index("hero")]
        assert between == {"clear": ["clear"], "wipe": ["wipe"], "none": []}[form], form
        assert [t.name for t in targets] == ["scene", "other"] and targets[0].samples == 4 and targets[1].samples == 1
        assert all(t.depth for t in targets) and "u_dc_tick" in values
        if form == "clear":
            assert isinstance(passes[names.index("clear")], DepthClearStep)
        if form == "wipe":
            wipe = passes[names.index("wipe")]
            assert isinstance(wipe, ModePass) and wipe.depth_test == "always" and wipe.depth_write
            assert [o.write for o in wipe.outputs] == [False]
        program_json(passes, targets)
    with pytest.raises(ValueError):
        n53.clear_program("other", 1, packs)


def test_the_harness_shaders_bake_for_every_shipped_target(tmp_path):
    n53 = _n53()
    packs = n53.bake(tmp_path)
    assert set(packs) == set(n53.texts()) and all(len(data) > 0 for data in packs.values())
