"""Scoped diagnostic warm policy: wrapper/API and source guards, CPU only; native draw proof remains separate."""
from __future__ import annotations

from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from rendering.native.mode import NativeMode

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "native" / "core" / "src"


def _body(source, signature):
    start = source.index(signature)
    end = source.index("\n}\n", start)
    return source[start:end + 2]


def test_policy_calls_only_the_selected_live_mode_and_can_be_disabled():
    calls = []
    module = SimpleNamespace(composite_mode_diagnostic_warm_all=lambda *args: calls.append(args))
    first = NativeMode(module, SimpleNamespace(_live=lambda: 17))
    second = NativeMode(module, SimpleNamespace(_live=lambda: 23))
    assert calls == []  # Ordinary wrapper construction opts into no diagnostic policy.
    first.diagnostic_warm_all(True)
    second.diagnostic_warm_all(True)
    first.diagnostic_warm_all(False)
    assert calls == [(17, True), (23, True), (17, False)]


def test_retired_composite_refuses_before_policy_is_changed():
    calls = []

    def retired():
        raise RuntimeError("composite is retired")

    mode = NativeMode(SimpleNamespace(composite_mode_diagnostic_warm_all=lambda *args: calls.append(args)),
                      SimpleNamespace(_live=retired))
    with pytest.raises(RuntimeError, match="retired"):
        mode.diagnostic_warm_all(True)
    assert calls == []


def _no_frame_or_readback_requests(body):
    return all(token not in body for token in ("->update(", "requestFrame(", "askWarmRecord(", "requestTargetRead(",
                                               "requestStorageRead(", "readBackTexture(", "m_generation"))


def test_policy_api_is_source_owned_default_off_and_never_requests_a_frame_or_readback():
    header = (SRC / "mode_content.h").read_text(encoding="utf-8")
    module = (SRC / "module.cpp").read_text(encoding="utf-8")
    setter = re.search(r"void setDiagnosticWarmAll\(bool enabled\) \{([^}]+)\}", header).group(1)
    api = _body(module, "PyObject *composite_mode_diagnostic_warm_all(")
    assert "QAtomicInteger<int> m_diagnosticWarmAll { 0 }" in header
    assert "m_diagnosticWarmAll.storeRelease(enabled ? 1 : 0);" in setter
    assert "m_diagnosticWarmAll.loadAcquire() != 0" in header
    assert "modeOf(handle)" in api and "source->setDiagnosticWarmAll(enabled != 0);" in api
    assert _no_frame_or_readback_requests(api + setter)
    assert not _no_frame_or_readback_requests(api + "source->requestTargetRead();")
    assert not _no_frame_or_readback_requests(api + "compositeOf(handle)->update();")


def _flag_only_while_warming(step):
    return (step.count("m_source->diagnosticWarmAll()") == 1
            and step.index("return Warm::Idle;") < step.index("m_source->diagnosticWarmAll()")
            < step.index("if (m_post.pipelineReleases()")
            and "all = all || m_source->diagnosticWarmAll();" in step
            and "bool &all" in step)


def test_policy_is_sampled_only_with_queued_work_and_shared_with_the_draw_decision():
    cpp = (SRC / "mode_content.cpp").read_text(encoding="utf-8")
    step = _body(cpp, "ModeContent::Warm ModeContent::warmStep(")
    record = _body(cpp, "bool ModeContent::record(")
    assert _flag_only_while_warming(step)
    assert "bool warmAll = readbackAsked;" in record
    assert "m_source->diagnosticWarmAll()" not in record
    assert "m_warmNext < m_warmUnits.size() || (warm == Warm::Ran && !warmAll)" in record
    assert "draw = m_draw && withPasses && !warming" in record
    # Moving the load ahead of the idle guard restores the per-record atomic cost this contract forbids.
    early = step.replace("all = all || m_source->diagnosticWarmAll();", "")
    early = early.replace("{", "{\n    all = all || m_source->diagnosticWarmAll();", 1)
    assert not _flag_only_while_warming(early)
    assert not _flag_only_while_warming(step.replace("bool &all", "bool all"))


def _stale_warm_all_is_bounded_and_refuses_partial_draw(record):
    stale = record[record.index("if (warm == Warm::Stale) {"):record.index("if (warm == Warm::Failed) {")]
    retry = stale.find("warm = warmAll ? warmStep(rhi, target, warmAll, error) : Warm::Ran;")
    refusal = stale.find('diagnostic warm-all pipelines became stale again after their rebuild')
    return (retry >= 0 and stale.count("warmStep(") == 1 and retry < refusal < stale.find("return false;", refusal)
            and "if (warm == Warm::Stale) {" in stale[retry:] and "while (" not in stale)


def test_stale_diagnostic_preparation_rebuilds_once_and_refuses_a_second_stale_result():
    cpp = (SRC / "mode_content.cpp").read_text(encoding="utf-8")
    record = _body(cpp, "bool ModeContent::record(")
    assert _stale_warm_all_is_bounded_and_refuses_partial_draw(record)
    assert not _stale_warm_all_is_bounded_and_refuses_partial_draw(record.replace(
        "warm = warmAll ? warmStep(rhi, target, warmAll, error) : Warm::Ran;", "warm = Warm::Ran;"))
    assert not _stale_warm_all_is_bounded_and_refuses_partial_draw(record.replace(
        'diagnostic warm-all pipelines became stale again after their rebuild', 'silently keep going'))
    # Pending units always suppress drawing, even when diagnostic warm-all was selected.
    expression = re.search(r"const bool warming = (.*);", record).group(1)
    expression = expression.replace("m_warmNext < m_warmUnits.size()", "pending")
    expression = expression.replace("warm == Warm::Ran", "ran").replace("!warmAll", "not all_units")
    expression = expression.replace("||", "or").replace("&&", "and")
    predicate = compile(expression, "native warming rule", "eval")
    for ran in (False, True):
        for all_units in (False, True):
            assert eval(predicate, {"__builtins__": {}}, {"pending": True, "ran": ran, "all_units": all_units})
    assert not eval(predicate, {"__builtins__": {}}, {"pending": False, "ran": True, "all_units": True})
    assert eval(predicate, {"__builtins__": {}}, {"pending": False, "ran": True, "all_units": False})
