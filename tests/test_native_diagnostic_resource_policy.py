"""CPU source seams for diagnostic preparation v2; actual QRhi readiness/failure proof follows a built ABI57 module."""
from __future__ import annotations

from pathlib import Path

import pytest

from tools.visualizer_replay.native_stream_adapters import warm_policy
from tests.test_native_diagnostic_warm_all import _body, _no_frame_or_readback_requests

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "native/core/src/mode_content.cpp"


def _condition(body, prefix):
    line = next(line.strip() for line in body.splitlines() if line.strip().startswith(prefix))
    return line[len("if ("):-len(") {")]


def _predicate(condition):
    expression = condition.replace("m_source->diagnosticWarmAll()", "policy")
    expression = expression.replace("drawn.inFrame", "explicit").replace("first.inFrame", "explicit")
    expression = expression.replace("recipe->input.isEmpty()", "no_input").replace("pixels", "has_pixels")
    expression = expression.replace("&&", "and").replace("||", "or").replace("!", "not ")
    return compile(expression, "actual native resource submission predicate", "eval")


@pytest.mark.parametrize("resource", ["texture", "field"])
@pytest.mark.parametrize("service", [False, True])
@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("policy", [False, True])
def test_new_resource_policy_selects_canonical_in_frame_without_changing_default_or_explicit_path(
        resource, service, explicit, policy):
    cpp = CPP.read_text(encoding="utf-8")
    texture = _body(cpp, "QString ModeContent::advanceTextures(")
    field = _body(cpp, "bool ModeContent::startField(")
    condition = _condition(texture, "if (service && !drawn.inFrame") if resource == "texture" else _condition(
        field, "if (service && !first.inFrame")
    predicate = _predicate(condition)
    for no_input, has_pixels in ((False, False), (False, True), (True, False), (True, True)):
        actual = bool(eval(predicate, {"__builtins__": {}}, dict(service=service, explicit=explicit, policy=policy,
                                                               no_input=no_input, has_pixels=has_pixels)))
        available = resource == "texture" or no_input or has_pixels
        assert actual == (service and not explicit and not policy and available)


def _new_edges_only(cpp):
    texture = _body(cpp, "QString ModeContent::advanceTextures(")
    field = _body(cpp, "bool ModeContent::startField(")
    texture_load = texture.index("m_source->diagnosticWarmAll()")
    return (texture.count("m_source->diagnosticWarmAll()") == 1
            and field.count("m_source->diagnosticWarmAll()") == 1
            and texture.index("if (gpu && gpu->texture && gpu->generation == drawn.generation)") < texture_load
            and texture.index("if (gpu && gpu->candidate == drawn.generation)") < texture_load
            and texture.index("if (!image)") < texture_load < texture.index("gpu->pixels = image;")
            and "m_source->diagnosticWarmAll()" not in _body(cpp, "bool ModeContent::record(")
            and "m_source->diagnosticWarmAll()" not in _body(cpp, "void ModeContent::fieldDeadlines("))


def test_policy_has_no_resting_or_inflight_load_and_keeps_recorded_flags_and_payloads():
    cpp = CPP.read_text(encoding="utf-8")
    assert _new_edges_only(cpp)
    texture = _body(cpp, "QString ModeContent::advanceTextures(")
    moved = cpp.replace(texture, texture.replace("if (!image)", "if (!image || m_source->diagnosticWarmAll())", 1))
    assert not _new_edges_only(moved)
    for signature in ("bool ModeSource::setTexture(", "bool ModeSource::setField("):
        setter = _body(cpp, signature)
        assert "slot->inFrame = inFrame;" in setter and "diagnosticWarmAll" not in setter
        assert _no_frame_or_readback_requests(setter.replace("++m_generation;", ""))
    texture = _body(cpp, "QString ModeContent::advanceTextures(")
    field = _body(cpp, "bool ModeContent::startField(")
    assert "gpu->pixels = image;" in texture
    assert "gpu->job = job;" in field and "gpu->field = recipe;" in field
    assert "gpu->fieldInFrame = false;" in field  # Only canonical commit/recording sets the actual in-frame work.


def _failures_remain_visible(cpp):
    upload = _body(cpp, "bool ModeContent::uploadInFrame(")
    field = _body(cpp, "void ModeContent::recordFieldsInFrame(")
    advance = _body(cpp, "QString ModeContent::advanceTextures(")
    imported = advance[advance.index("if (importFailed) {"):advance.index("// 2b.")]
    return (upload.count("if (!gpu.texture->create()) {") == 2
            and upload.count("m_textureFailures.append(failure);") == 2
            and upload.count("return false;") >= 2
            and "++m_report.fieldFailures;" in field
            and "m_textureFailures.append(" in field and "m_fieldFailed.insert(gpu.name, generation);" in field
            and "releaseFront(gpu);" in field
            and "m_textureFailures.append(" in imported and "gpu.candidate = 0;" in imported
            and "diagnosticWarmAll" not in upload + field + imported)


def test_existing_allocation_field_and_import_failures_are_neither_bypassed_nor_upgraded_by_policy():
    cpp = CPP.read_text(encoding="utf-8")
    assert _failures_remain_visible(cpp)
    assert not _failures_remain_visible(cpp.replace("m_fieldFailed.insert(gpu.name, generation);", ""))
    assert not _failures_remain_visible(cpp.replace("m_textureFailures.append(failure);", ""))


def test_resource_and_field_preparation_precede_readiness_and_pipeline_warming_in_the_same_record():
    record = _body(CPP.read_text(encoding="utf-8"), "bool ModeContent::record(")
    assert (record.index("advanceTextures(") < record.index("recordFieldsInFrame(")
            < record.index("const bool withPasses = texturesReady()") < record.index("Warm warm = warmStep("))
    assert warm_policy("extruded_spectrum") == "diagnostic_warm_all_v2"
    assert warm_policy("spectrum") == "spectrum_record_v1"
