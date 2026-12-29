"""Work the native core never does for nothing (Docs/Historical_Work/Vulkan_Waste_Audit.md, 21 Dec): the wiring, read from the
core's sources, and the built core's own answers. The pictures (each saving against the same scene without it) are
``native/core/python/spared_work_check.py``'s, on a GPU."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from tests.native_core_sources import core_source, mode_source
from tests.test_defocus_rule import RULE, rule_of

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "native" / "core" / "src"
SHADERS = ROOT / "native" / "core" / "shaders"


def _body(text: str, start: str) -> str:
    """The function beginning at ``start``, to its closing brace in the first column."""
    text = text[text.index(start):]
    return text[:text.index("\n}\n")]


# ------------------------------------------------------------------------------------- values resolved once (finding 2)

_LOOKUPS = (r"\bmemberIndex\(", r"\bstreamReads\(", r"\bcoreMember\(", r"\bmodeCoreValues\(", r"\.members\(\)",
            r"\bblock\.member\(", r"\.setMemberBytes\(", r"\.memberBytes\(")


def _lookups(body: str) -> list[str]:
    return [pattern for pattern in _LOOKUPS if re.search(pattern, body)]


def test_a_frame_is_packed_without_looking_a_name_up():
    """Names are resolved once for a program and a record layout (``planFrame``); a frame only copies values."""
    cpp = mode_source()
    assert _lookups(_body(cpp, "bool ModeProgram::packFrame(")) == []
    assert _lookups(_body(cpp, "bool ModeProgram::planFrame("))              # the control: the plan is where they are
    pack = _body(cpp, "void ModeContent::pack(")
    planned = pack[pack.index("if (m_planProgram != program.generation"):]
    assert planned.index("planFrame(") < planned.index("m_planProgram = program.generation;")
    # The plan points into the record layout it was made for, which is held as long as the plan is.
    assert "m_planLayout = still ? QSharedPointer<const RuntimeSchema>() : source.drawnSchemaShared();" in planned


# ----------------------------------------------------------------------------------- a run with nothing to draw (finding 6)

def test_a_run_that_would_draw_nothing_is_not_opened_but_its_targets_first_run_always_is():
    record = mode_source()
    record = record[record.index("void ModeContent::recordPasses("):]
    skip = record.index("if (cleared[runTarget] && !depthClearPending[runTarget] && !t.decl.persistent && !t.decl.cube)")
    body = record[skip:record.index("// ABI 60 (8.W): a persistent target's run", skip)]
    assert "drawsNothing(k)" in body and "recordNearest(cb, runTarget, last, readback);" in body
    assert body.index("recordNearest(") < body.index("continue;")
    nothing = _body(mode_source(), "bool ModeContent::drawsNothing(")
    # A pass over the whole card, a missing mesh and a refused instance count all still reach drawPass.
    assert "if (!pass.ownVertex() || (p.meshBinding && !m_meshes.find(pass.mesh)))\n        return false;" in nothing
    assert "if (stream && instances != records)\n        return false;" in nothing
    assert "count" not in re.sub(r"resolveCount|drawCount|batchCount", "", nothing)     # it counts nothing itself


# ------------------------------------------------------------------------------------- the capture's depth (finding 10)

def test_a_captures_depth_is_made_for_the_pass_that_reads_it():
    """The copied depth stays the core's to give: a pass naming ``<target>.capture_depth`` is all it takes."""
    cpp = mode_source()
    sampler = _body(cpp, "bool checkTargetSampler(")
    assert 't.captureDepthRead = t.captureDepthRead || attachment == "capture_depth";' in sampler
    targets = core_source("scene_targets.cpp")
    assert "(!t.decl.captureDepthRead" in targets and "captureDepthRead != o.captureDepthRead" in targets
    assert "withDepth ? capture : captureColour" in cpp
    colour = (SHADERS / "scene_capture_colour.frag").read_text(encoding="utf-8")
    both = (SHADERS / "scene_capture.frag").read_text(encoding="utf-8")
    assert "location = 1" not in colour and "location = 1" in both


# ---------------------------------------------------------------------------------------- the gather's tiles (finding 3)

def _constant(text: str, name: str) -> int:
    return int(re.search(rf"\b{name}\s*=\s*(\d+)", text).group(1))


def test_the_gathers_tiles_are_one_size_everywhere_and_reach_past_every_tap():
    stages = core_source("post_stages.cpp")
    listed = (SHADERS / "defocus_tiles.comp").read_text(encoding="utf-8")
    drawn = (SHADERS / "defocus_tiles.vert").read_text(encoding="utf-8")
    tile = _constant(stages, "kGatherTile")
    assert tile == _constant(listed, "TILE") == int(float(re.search(r"TILE = ([\d.]+)", drawn).group(1)))
    assert _constant(stages, "kGatherGroup") == _constant(listed, "SIDE")
    assert _constant(listed, "SIDE") ** 2 == int(re.search(r"local_size_x = (\d+)", listed).group(1))
    # A tile is whole texels of the level it is judged at, and the layer whole tiles: that level is then exact means.
    assert tile % (1 << _constant(listed, "LEVEL")) == 0
    assert "layer.width() % kGatherTile || layer.height() % kGatherTile" in stages
    # The farthest a tap finds a circle, by the rule both shaders take: past every set's last tap and the filter there.
    assert "ceil(farthestRead(u_defocus_radius, u_defocus_level) / float(TILE))" in listed
    rule = rule_of(RULE)
    for widest in (0.6, 2.0, 5.0, 7.2, 12.0, 24.2, 36.4, 80.0):
        level = max(math.floor(math.log2(max(rule["tapSpacing"](widest), 1.0))), 0)
        reach = rule["farthestRead"](widest, level)
        middle = rule["middleRadius"](widest)
        for i in range(rule["MIDDLE_TAPS"]):
            tap = rule["tapAt"](i, rule["MIDDLE_TAPS"], middle, rule["MIDDLE_POWER"])
            assert tap.z + 1.5 * 2 ** math.ceil(rule["footprintLevel"](tap.w, middle)) < reach, (widest, i)
        assert widest + 1.5 * 2 ** level < reach and rule["fineRadius"](widest) + 1.5 < reach
    assert "bool lit = around > MARGIN;" in listed                          # past what is looked at: drawn


# ------------------------------------------------------------------------------- the reflection's levels (finding 9)

@pytest.mark.parametrize("levels", [7, 8, 9])
def test_the_probes_levels_are_made_as_deep_as_the_glass_reads(levels):
    from rendering.gl_programs.extruded_bubble_shade_glsl import EB_CLEAR_WHOLE
    from rendering.native.extruded_bubble_values import probe_deepest

    # The clear look alone from EB_CLEAR_WHOLE (shadeBubble returns before the first): its skin and its specks.
    assert probe_deepest(levels, EB_CLEAR_WHOLE) == probe_deepest(levels, 1.0) == max(levels - 5, 3)
    # Below it the first look is still mixed in, and its cone widens to the last level.
    assert probe_deepest(levels, 0.0) == probe_deepest(levels, EB_CLEAR_WHOLE - 0.01) == levels - 1


def test_the_glass_reads_the_probe_at_no_other_level():
    """Each read of the probe in the glass, by name, so a new one is weighed against ``probe_deepest``."""
    from rendering.gl_programs import extruded_bubble_glass_glsl as glass, extruded_bubble_shade_glsl as shade

    text = Path(shade.__file__).read_text(encoding="utf-8") + Path(glass.__file__).read_text(encoding="utf-8")
    reads = re.findall(r"textureLod\(uProbe,.*|sceneProbe\(uProbe,.*", text)
    assert len(reads) == 3
    assert any("max(uProbeLevels - 5.0, 0.0)" in r for r in reads)
    assert any("min(uProbeLevels - 1.0, 3.0)" in r for r in reads)
    assert any("min(blur + 0.06 * float(i), 1.0), uProbeLevels)" in r for r in reads)   # the first look's: any level
    assert "float clear_ = smoothstep(0.0, kClearWhole, uAtmosphere);" in text and "if (clear_ >= 1.0) return clearLook;" in text


def test_the_prefilter_step_names_its_deepest_level():
    from rendering.native.mode import PrefilterStep

    assert PrefilterStep("f", "probe").declaration() == {"name": "f", "prefilter": "probe"}
    assert PrefilterStep("f", "probe", deepest="deep").declaration() == {"name": "f", "prefilter": "probe",
                                                                         "deepest": "deep"}


# --------------------------------------------------------------------------------- a resolve nobody reads (finding 11)

def test_a_run_resolves_what_is_read_before_the_targets_next_run_and_its_last_run_everything():
    cpp = mode_source()
    rule = _body(cpp, "quint32 ModeContent::resolvesRead(")
    scan = rule[rule.index("for (int j = last + 1;"):]
    # What a pass reads counts before its own run is taken for the next one, and a run left closed is no next run.
    assert scan.index("read |= later.colourReads[target];") < scan.index("!drawsNothing(j)") < scan.index("return read;")
    assert scan.index("return read;") < scan.index("return kEvery;")
    whole = rule[:rule.index("for (int j")]
    for kept_whole in ("t.samples <= 1", "t.decl.persistent", "t.decl.cube", "t.decl.resolveEachRun"):
        assert kept_whole in whole
    # Every run on a scene target asks: the passes' and the near blur's.
    record = cpp[cpp.index("void ModeContent::recordDefocus("):]
    assert "resolvesRead(pass.target, index)" in record and "resolvesRead(runTarget, last)" in record
    assert record.count("m_targets.targetResolving(rhi, ") == 2
    assert "beginPass(onto->renderTarget" not in record and ": t.renderTarget.get()" not in record


def test_a_reader_no_pass_names_keeps_every_resolve():
    parse = mode_source()
    parse = parse[parse.index("bool ModeProgram::fromJson("):]
    named = parse[parse.index("// ABI 82: which colour attachments each pass and step reads"):]
    named = named[:named.index("*out = program;")]
    assert "target.colour.at(a).read && !(named & (1u << a))" in named and "resolveEachRun" in named


# ------------------------------------------------------------------------------------------ welded meshes (finding 5)

def test_the_basin_is_sent_welded_and_a_weld_is_the_meshs_own_choice():
    from rendering.native.mode import MeshAttribute, NativeMode, RecordLayout

    sent = []

    class Module:
        def composite_mode_mesh(self, _handle, name, declaration, vertices, instances):
            sent.append((name, json.loads(declaration), len(vertices), instances))

    class Composite:
        def _live(self):
            return 1

    mode = NativeMode(Module(), Composite())
    layout = RecordLayout(8, (MeshAttribute("aUv", 2, 0),))
    mode.mesh("plain", bytes(48), layout)
    mode.mesh("welded", bytes(48), layout, weld=True)
    assert "weld" not in sent[0][1] and sent[1][1]["weld"] is True
