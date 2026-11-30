"""ABI 54 (Docs/Future_Work/Native_Core_Vulkan_Audit.md finding 3a): a run of passes on a multisampled scene target
ends without QRhi's average resolves when a later run on the same target follows that record with nothing reading the
resolves in between; that run's endPass resolves what both drew, so every read and every frame is unchanged.

The C++ is read as text (the module is built on GitHub, never here); each rule is checked by a function that a mutated
copy of the source fails, the negative control of every test. The drawn proofs are ``native_stream_player --against``
(identical hashes before and after, both APIs) and the paced A/B with the control ``scene_resolve_every_run``."""

from __future__ import annotations

import re
from pathlib import Path

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "native" / "core" / "src"


def _source(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def _function(source: str, signature: str) -> str:
    """The body of the function whose definition starts with ``signature`` (to its closing brace at column 0)."""
    start = source.index(signature)
    end = source.index("\n}\n", start)
    return source[start:end + 2]


def _between(source: str, start: str, end: str) -> str:
    begin = source.index(start)
    return source[begin:source.index(end, begin)]


# ------------------------------------------------------------------------------------- the resolveless render target

def _resolveless_target_problems(targets: str, header: str) -> list[str]:
    problems = []
    made = _between(targets, "// ABI 54 (audit 3a): a multisampled target with an average resolve", "++m_layoutGeneration;")
    guard = "if (averaged && t.samples > 1 && !t.decl.cube && !t.decl.transparency()) {"
    if guard not in made:
        problems.append("the resolveless target is not limited to a multisampled, non-cube, non-transparency target")
    if "averaged = averaged || attachments.at(i).resolveTexture() != nullptr;" not in made:
        problems.append("the resolveless target is made for a target without an average resolve")
    if "plain.append(QRhiColorAttachment(t.colourTexture(i)));" not in made or "setResolveTexture" in made:
        problems.append("the resolveless target's attachments carry a resolve")
    if "resolveless.setDepthTexture(t.depthTexture());" not in made:
        problems.append("the resolveless target drops the depth")
    # The same flags as renderTarget (every colour and the depth loaded and stored): without them OpenGL's pass clears.
    if "t.resolvelessTarget.reset(rhi->newTextureRenderTarget(resolveless, flags));" not in made:
        problems.append("the resolveless target is not made with the render target's preserving flags")
    if "t.renderTarget.reset(rhi->newTextureRenderTarget(description, flags));" not in targets:
        problems.append("the render target's flags are not the ones the resolveless target takes")
    if "t.resolvelessRenderPass.reset(t.resolvelessTarget->newCompatibleRenderPassDescriptor());" not in made:
        problems.append("the resolveless target has no descriptor of its own")
    # Released with the target, dropped at a new layout, dropped when its create fails.
    if targets.count("t.resolvelessTarget.reset();") != 3 or targets.count("t.resolvelessRenderPass.reset();") != 3:
        problems.append("the resolveless target is not released with the objects it names")
    if "if (t.resolvelessTarget && !t.resolvelessTarget->create()) {" not in targets:
        problems.append("the resolveless target is not created again with the render target")
    for field in ("RhiOwned<QRhiRenderPassDescriptor> resolvelessRenderPass;",
                  "RhiOwned<QRhiTextureRenderTarget> resolvelessTarget;"):
        if field not in header:
            problems.append(f"the target struct lacks {field}")
    return problems


def test_a_multisampled_target_with_an_average_resolve_has_a_resolveless_render_target():
    targets, header = _source("scene_targets.cpp"), _source("scene_targets.h")
    assert _resolveless_target_problems(targets, header) == []
    # Negative controls: a resolve set on its attachments; the preserving flags dropped (OpenGL would clear the run);
    # a transparency target admitted; its release dropped; its re-create at a new size dropped.
    resolved = targets.replace("plain.append(QRhiColorAttachment(t.colourTexture(i)));",
                               "plain.append(attachments.at(i));\n                    plain.last().setResolveTexture("
                               "t.resolve[i].get());")
    assert resolved != targets and _resolveless_target_problems(resolved, header)
    cleared = targets.replace("newTextureRenderTarget(resolveless, flags)", "newTextureRenderTarget(resolveless)")
    assert cleared != targets and _resolveless_target_problems(cleared, header)
    glass = targets.replace(" && !t.decl.transparency()) {\n                QList<QRhiColorAttachment> plain;",
                            ") {\n                QList<QRhiColorAttachment> plain;")
    assert glass != targets and _resolveless_target_problems(glass, header)
    kept = targets.replace("    t.resolvelessTarget.reset();              // ABI 54: likewise\n", "", 1)
    assert kept != targets and _resolveless_target_problems(kept, header)
    stale = targets.replace("if (t.resolvelessTarget && !t.resolvelessTarget->create()) {", "if (false) {")
    assert stale != targets and _resolveless_target_problems(stale, header)


# ------------------------------------------------------------------------------------- the run's begin

def _begin_problems(cpp: str) -> list[str]:
    problems = []
    passes = _function(cpp, "void ModeContent::recordPasses(")
    decided = passes[passes.index("const bool resolveless = "):]
    decided = decided[:decided.index(";")]
    for wanted in ("!passClears", "!depthClears", "!cube", "t.resolvelessTarget", "!sceneResolveEveryRun()",
                   "resolvesWaitForLaterRun(runTarget, last)"):
        if wanted not in decided:
            problems.append(f"the resolveless run's decision lacks {wanted}")
    # The resolves this run writes are primed (audit 2, H1); a run that writes none primes none. One prime, before
    # the begin, after the decision.
    prime = "if (!resolveless && !skipResolvePrime())\n                countResolvePrimes(primeResolvesForPass("
    if passes.count("primeResolvesForPass(") != 1 or prime not in passes:
        problems.append("the run's resolve prime is not the decided run's")
    elif not (passes.index("const bool resolveless = ") < passes.index(prime)
              < passes.index("cb->beginPass(t.resolvelessTarget.get()")):
        problems.append("the resolve prime is not between the decision and the begin")
    if "else if (resolveless)\n                cb->beginPass(t.resolvelessTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, pending);" \
            not in passes:
        problems.append("a resolveless run does not begin on the resolveless target")
    if "if (resolveless)\n                g_sceneResolvelessRuns.fetchAndAddRelaxed(1);" not in passes:
        problems.append("a resolveless run is not counted")
    # The cube's face target and the plain render target stay the run's otherwise.
    if "cube ? t.faceRenderTarget(pass.face) : t.renderTarget.get()" not in passes:
        problems.append("the plain run's target changed")
    return problems


def test_a_run_begins_on_the_resolveless_target_only_when_its_resolves_wait():
    cpp = _source("mode_content.cpp")
    assert _begin_problems(cpp) == []
    # Negative controls: every run resolveless (the later run not looked for); the control ignored; a depth-clearing
    # run taken; the prime recorded for resolves the run does not write... and dropped for those it does.
    always = cpp.replace("&& !sceneResolveEveryRun() && resolvesWaitForLaterRun(runTarget, last);",
                         "&& !sceneResolveEveryRun();")
    assert always != cpp and _begin_problems(always)
    deaf = cpp.replace("&& !sceneResolveEveryRun() && resolvesWaitForLaterRun", "&& resolvesWaitForLaterRun")
    assert deaf != cpp and _begin_problems(deaf)
    depth = cpp.replace("const bool resolveless = !passClears && !depthClears && !cube",
                        "const bool resolveless = !passClears && !cube")
    assert depth != cpp and _begin_problems(depth)
    primed = cpp.replace("if (!resolveless && !skipResolvePrime())", "if (!skipResolvePrime())")
    assert primed != cpp and _begin_problems(primed)


# ------------------------------------------------------------------------------------- the look ahead

def _wait_problems(cpp: str) -> list[str]:
    problems = []
    scan = _function(cpp, "bool ModeContent::resolvesWaitForLaterRun(int target, int last) const")
    if "if (!t || t->samples <= 1)\n        return false;" not in scan:
        problems.append("a single-sampled target is looked at")
    if "for (int j = last + 1; j < count; ++j) {" not in scan:
        problems.append("the look ahead does not start after the run")
    if "if (later.compute)\n            return false;" not in scan:
        problems.append("a compute entry is not taken as a reader")
    capture = _between(scan, "if (later.capture) {", "continue;")
    if "if (later.target == target)\n                return false;" not in capture:
        problems.append("a capture of the target does not stop the wait")
    bloom = _between(scan, "if (later.stage == StageKind::Bloom) {", "continue;")
    if "if (later.stageSource == target)\n                return false;" not in bloom:
        problems.append("a bloom from the target does not stop the wait")
    defocus = scan[scan.index("if (later.stage == StageKind::Defocus) {"):]
    defocus = defocus[:defocus.index("        // A pass")]
    if "if (entryWhenZero(j) || !defocusRecords(j))\n                continue;" not in defocus:
        problems.append("a defocus step without its run this record counts as the later run")
    if "if (later.target == target)\n                return true;" not in defocus:
        problems.append("a defocus step onto the target is not a later run")
    if "entrySkipped(" in scan:
        problems.append("the look ahead counts an entry as skipped")
    sampled = "for (const PassSampler &s : later.samplers) {"
    reads = ("if (attachment == QByteArrayView(t->decl.colour.at(c).name) && t->resolve[c]\n"
             "                    && !t->decl.colour.at(c).nearest)\n                    return false;")
    later_run = "if (effectiveTarget(j) == target)\n            return true;"
    if sampled not in scan or reads not in scan:
        problems.append("a sampler of an averaged attachment does not stop the wait")
    elif later_run not in scan or scan.index(sampled) > scan.index(later_run):
        problems.append("a later run is taken before its samplers are read")
    if not scan.rstrip().endswith("return false;                             // the target's last run this record: "
                                  "what follows reads its resolves\n}"):
        problems.append("the target's last run does not resolve")
    return problems


def test_the_look_ahead_finds_the_later_run_and_every_reader_before_it():
    cpp = _source("mode_content.cpp")
    assert _wait_problems(cpp) == []
    # Negative controls, each a lost read or a run that is not there: the capture, the bloom and the sampler ignored;
    # a skipped defocus step taken as the run; the last run left unresolved.
    capture = cpp.replace("            if (later.target == target)\n                return false;                 "
                          "// the capture", "            if (false)\n                return false;                 "
                          "// the capture")
    assert capture != cpp and _wait_problems(capture)
    bloom = cpp.replace("return false;                 // the chain's first level", "continue;")
    assert bloom != cpp and _wait_problems(bloom)
    sampler = cpp.replace("&& !t->decl.colour.at(c).nearest)\n                    return false;",
                          "&& !t->decl.colour.at(c).nearest)\n                    continue;")
    assert sampler != cpp and _wait_problems(sampler)
    skipped = cpp.replace("if (entryWhenZero(j) || !defocusRecords(j))", "if (!defocusRecords(j))")
    assert skipped != cpp and _wait_problems(skipped)
    last = cpp.replace("    return false;                             // the target's last run this record",
                       "    return true;                              // the target's last run this record")
    assert last != cpp and _wait_problems(last)


def _defocus_rule_problems(cpp: str) -> list[str]:
    """recordDefocus records its run under the same rule the look ahead reads, and "when" is read without a count."""
    problems = []
    record = _function(cpp, "void ModeContent::recordDefocus(")
    if "if (!defocusRecords(index))\n        return;" not in record:
        problems.append("recordDefocus does not record under defocusRecords")
    rule = _function(cpp, "bool ModeContent::defocusRecords(int index) const")
    if ("m_post.hasDefocus(index) && layer && onto && layer->colour[0] && layer->colour[1] && onto->renderTarget"
            not in rule):
        problems.append("defocusRecords is not recordDefocus's old guard")
    skipped = _function(cpp, "bool ModeContent::entrySkipped(int index) const")
    zero = _function(cpp, "bool ModeContent::entryWhenZero(int index) const")
    if "if (!entryWhenZero(index))\n        return false;\n    countEntrySkipped();" not in skipped:
        problems.append("entrySkipped no longer counts what it skips")
    if "countEntrySkipped" in zero:
        problems.append("the look ahead's rule counts")
    return problems


def test_the_defocus_run_and_its_look_ahead_share_one_rule():
    cpp = _source("mode_content.cpp")
    assert _defocus_rule_problems(cpp) == []
    counted = cpp.replace("    if (recordU32At(m_source->frameRecord(), field->offset) != 0)\n        return false;\n"
                          "    return true;",
                          "    if (recordU32At(m_source->frameRecord(), field->offset) != 0)\n        return false;\n"
                          "    countEntrySkipped();\n    return true;")
    assert counted != cpp and _defocus_rule_problems(counted)
    apart = cpp.replace("    if (!defocusRecords(index))\n        return;",
                        "    if (!m_post.hasDefocus(index) || !layer || !onto)\n        return;")
    assert apart != cpp and _defocus_rule_problems(apart)


# ------------------------------------------------------------------------------------- the control, the count, the ABI

def _face_problems(module: str, stages_h: str, stages_cpp: str) -> list[str]:
    problems = []
    if ('else if (control == "scene_resolve_every_run")' not in module
            or "srpss_core::setSceneResolveEveryRun(value);" not in module):
        problems.append("stage_control does not take scene_resolve_every_run")
    if 'o.insert(QStringLiteral("mode_scene_resolveless_runs"), double(textures.sceneResolvelessRuns));' not in module:
        problems.append("composite_live does not carry the resolveless runs")
    if "void setSceneResolveEveryRun(bool every);" not in stages_h or "bool sceneResolveEveryRun();" not in stages_h:
        problems.append("the control is not declared")
    if "bool sceneResolveEveryRun() { return g_sceneResolveEveryRun.loadAcquire() != 0; }" not in stages_cpp:
        problems.append("the control is not read")
    return problems


def test_the_control_and_the_count_are_the_harness_face():
    module, stages_h, stages_cpp = _source("module.cpp"), _source("post_stages.h"), _source("post_stages.cpp")
    assert _face_problems(module, stages_h, stages_cpp) == []
    assert _face_problems(module.replace('"scene_resolve_every_run"', '"scene_resolve_every"'), stages_h, stages_cpp)
    assert _face_problems(module.replace('"mode_scene_resolveless_runs"', '"mode_scene_runs"'), stages_h, stages_cpp)


def _abi_54_entry(header: str) -> str:
    entry = header[header.index("// 54 (Docs/Future_Work/Native_Core_Vulkan_Audit.md"):]
    return entry[:entry.index("#define SRPSS_NATIVE_CORE_ABI")]


def test_the_abi_54_entry_is_in_the_header_and_the_loader_speaks_it():
    header = _source("abi.h")
    defined = int(re.search(r"^#define SRPSS_NATIVE_CORE_ABI (\d+)$", header, re.M).group(1))
    assert defined >= 54 and defined == loader.EXPECTED_ABI
    entry = _abi_54_entry(header)
    for phrase in ("resolveless render target", "scene_resolve_every_run", "mode_scene_resolveless_runs",
                   "The last run of a record always resolves", "Backward compatible"):
        assert phrase in entry
    assert "warm unit" not in entry                               # control: the 53 entry's words are not counted
    assert "The native core's ABI is 54." in (ROOT / "Spec.md").read_text(encoding="utf-8")
