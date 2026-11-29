"""Step 6 (N3.6 Lifetime, the 3D swap fade; ABI 53): a mode's build queues its pipelines' creates as warm units, run
at the records after it, and the content draws nothing while one is still queued; the core reports the drawn edge
(the bind whose frame the last drawn record drew) that the prepared reveal's fade starts on.

The C++ is read as text (the module is built on GitHub, never here); each rule is checked by a function that a
mutated copy of the source (the pre-step-6 form) fails, the negative control of every test."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "native" / "core" / "src"


def _source(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def _function(source: str, signature: str) -> str:
    """The body of the function whose definition starts with ``signature`` (to its closing brace at column 0)."""
    start = source.index(signature)
    end = source.index("\n}\n", start)
    return source[start:end + 2]


# ------------------------------------------------------------------------------------------- the warm units

_PIPELINE_CREATE = re.compile(r"([\w.>\-]+)->create\(\)")


def _immediate_pipeline_creates(source: str) -> list[str]:
    """Every pipeline create in ``source`` that runs where it is written (not inside a queued warm unit)."""
    found = []
    for line in source.splitlines():
        if "m_warmUnits.push_back" in line or "warm->push_back" in line:
            continue                                  # the unit's own lambda: run by warmStep, never by the build
        for receiver in _PIPELINE_CREATE.findall(line):
            if "ipeline" in receiver or receiver in ("queued", "clip", "gather", "sprites"):
                found.append(receiver)
    return found


def _builds_queue_their_pipelines(mode_content: str, post_stages: str) -> bool:
    # The content's own: only the surface's clear pipeline is made in the build (a target cleared while it warms).
    if _immediate_pipeline_creates(mode_content) != ["res->clearPipeline"]:
        return False
    # Each pipeline a stage makes goes through createOrQueue, and the content hands the stages its queue.
    made = post_stages.count("rhi->newGraphicsPipeline()") + post_stages.count("rhi->newComputePipeline()")
    if made == 0 or post_stages.count("createOrQueue(") != made:
        return False
    if any("ipeline" in receiver for receiver in _PIPELINE_CREATE.findall(post_stages)):
        return False
    return "&m_warmUnits); // ABI 53" in mode_content


def test_a_builds_pipelines_are_queued_as_warm_units_not_created_in_the_build():
    mode_content, post_stages = _source("mode_content.cpp"), _source("post_stages.cpp")
    assert _builds_queue_their_pipelines(mode_content, post_stages)
    # Negative controls: a pass pipeline created in the build again (the all-or-nothing build), and a stage's.
    eager = mode_content.replace("created(queued(p.pipeline.get(), QStringLiteral(\"pass '%1'",
                                 "created(p.pipeline->create() && queued(p.pipeline.get(), QStringLiteral(\"pass '%1'", 1)
    assert eager != mode_content and not _builds_queue_their_pipelines(eager, post_stages)
    stage = post_stages.replace("created(createOrQueue(d.clip.get(), warm, label + QByteArrayLiteral(\" clip\")))",
                                "created(createBuildResource(d.clip.get()))", 1)
    assert stage != post_stages and not _builds_queue_their_pipelines(mode_content, stage)


def _record_never_draws_while_warming(record: str) -> bool:
    step = record.find("warmStep(rhi, target, readbackAsked, error)")
    decided = record.find("const bool draw = m_draw && withPasses && !warming;")
    pending = "const bool warming = m_warmNext < m_warmUnits.size() || (warm == Warm::Ran && !readbackAsked);"
    noted = record.find("m_source->noteRecorded(draw, m_reason, m_facts);")
    kept = record.find("if (m_draw && warming && holdsFrame(target)) {")
    return 0 <= step < decided < noted and pending in record and decided < kept < noted


def test_a_record_runs_the_warm_units_before_it_decides_to_draw_and_never_draws_with_one_left():
    record = _function(_source("mode_content.cpp"),
                       "bool ModeContent::record(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QString *error)")
    assert _record_never_draws_while_warming(record)
    # Negative control: the pre-step-6 draw decision (a record that drew with pipelines still to make).
    assert not _record_never_draws_while_warming(
        record.replace("const bool draw = m_draw && withPasses && !warming;", "const bool draw = m_draw && withPasses;"))


def _a_warming_still_asks_for_its_next_record(record: str) -> bool:
    asked = record[record.find("if (warming && m_source->drawnStill()) {"):]
    return asked != record and "m_source->notifier()->requestFrame();" in asked[:asked.find("}")]


def test_a_warming_still_asks_for_its_next_record_and_a_stream_never_does():
    # A still (the background's photo, an Edit still) has no next frame to bring the warm-up's next record; a stream's
    # records come with its frames, so the Visualizer's cadence is untouched (the CORE RULE).
    record = _function(_source("mode_content.cpp"),
                       "bool ModeContent::record(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QString *error)")
    assert _a_warming_still_asks_for_its_next_record(record)
    assert record.count("requestFrame()") == 1
    # Negative control: the request for every warming content (a stream's too).
    assert not _a_warming_still_asks_for_its_next_record(
        record.replace("if (warming && m_source->drawnStill()) {", "if (warming) {"))


def _warm_step_is_bounded_and_latches(step: str, cpp: str) -> bool:
    budget = re.search(r"constexpr qint64 kWarmRecordBudgetNs = (\d+);", cpp)
    loop = "} while (m_warmNext < m_warmUnits.size() && (all || spent.nsecsElapsed() < kWarmRecordBudgetNs));"
    failed = step[step.find("if (!ok) {"):step.find("return Warm::Failed;")]
    return (budget is not None and 0 < int(budget.group(1)) <= 4_000_000 and loop in step and "do {" in step
            and all(call in failed for call in ("releasePipelines();", "m_latch.failed(latchKey(rhi, target), *error)",
                                                "m_source->noteFailure(*error, failures);")))


def test_a_warm_step_runs_one_unit_at_least_within_its_budget_and_a_failed_create_is_the_builds_failure():
    cpp = _source("mode_content.cpp")
    step = _function(cpp, "ModeContent::Warm ModeContent::warmStep(")
    assert _warm_step_is_bounded_and_latches(step, cpp)
    # Negative controls: a step that runs every unit in one record (the 3.9 s first record), and an unlatched failure.
    assert not _warm_step_is_bounded_and_latches(step.replace(" && (all || spent.nsecsElapsed() < kWarmRecordBudgetNs)",
                                                              ""), cpp)
    assert not _warm_step_is_bounded_and_latches(step.replace("m_latch.failed(latchKey(rhi, target), *error)", "0"), cpp)


def _queue_goes_with_its_pipelines(cpp: str, post: str) -> bool:
    release = _function(cpp, "void ModeContent::releasePipelines()")
    step = _function(cpp, "ModeContent::Warm ModeContent::warmStep(")
    stale = step.find("if (m_post.pipelineReleases() != m_warmPostReleases) {")
    first_unit = step.find("unit.create()")
    releases = [_function(post, f"void PostStages::{name}(") for name in
                ("releaseBloomPipelines", "releaseDefocusPipelines", "releaseEnvironmentPipelines")]
    return (release.find("m_warmUnits.clear();") < release.find("m_post.releasePipelines();")
            and "m_warmUnits.clear();" in release and 0 <= stale < first_unit
            and all("++m_pipelineReleases;" in body for body in releases))


def test_an_inactive_or_released_content_holds_no_queued_create():
    # The inactive-holds-nothing contract: a released build (an unbind's, a device's, a failure's) leaves no unit that
    # names its pipelines, and a stage made again under a warming build makes the build go (never a freed pipeline).
    cpp, post = _source("mode_content.cpp"), _source("post_stages.cpp")
    assert _queue_goes_with_its_pipelines(cpp, post)
    # Negative controls: a release that keeps the queue, and a stage release the warm step cannot see.
    assert not _queue_goes_with_its_pipelines(cpp.replace("    m_warmUnits.clear();\n    m_warmNext = 0;\n    if (warming)",
                                                          "    m_warmNext = 0;\n    if (warming)", 1), post)
    assert not _queue_goes_with_its_pipelines(cpp, post.replace("++m_pipelineReleases;", "", 1))


# ---------------------------------------------------------------------------------------------- the drawn edge

def _drawn_edge_follows_the_drawn_frame(stream: str) -> bool:
    noted = _function(stream, "void StreamSource::noteRecorded(")
    status = _function(stream, "ContentStatus StreamSource::status() const")
    drawn = noted[noted.find("if (drawn) {"):]
    return ("m_drawnBind = m_frameBind;" in drawn and "m_drawnBind" not in noted[:noted.find("if (drawn) {")]
            and "s.binds = m_binds;" in status and "s.drawnBind = m_drawnBind;" in status)


def test_the_drawn_edge_is_the_bind_of_the_frame_a_drawn_record_drew():
    stream = _source("stream_source.cpp")
    assert _drawn_edge_follows_the_drawn_frame(stream)
    # Negative control: an edge set at every record (a warming record that drew nothing would start the fade).
    moved = stream.replace("    m_failing = false;      // the content built and recorded (M4)",
                           "    m_failing = false;      // the content built and recorded (M4)\n    m_drawnBind = m_frameBind;",
                           1)
    assert moved != stream and not _drawn_edge_follows_the_drawn_frame(moved)


def test_content_status_reads_the_cores_twelve_values_in_order():
    from rendering.native.composite import CompositeItem, ContentStatus

    module = _source("module.cpp")
    assert 'Py_BuildValue("(LLLOLLLLLLLL)"' in module
    values = (5, 1, 0, False, 3, 2, 14, 6, 13, 90_000_000, 40_000_000, 9)
    core = SimpleNamespace(composite_content_status=lambda handle: values)
    status = CompositeItem(core, 7).content_status()
    assert status == ContentStatus(draws=5, failures=1, refused_run=0, failing=False, binds=3, drawn_bind=2,
                                   warm_done=14, warm_pending=6, pipelines_created=13, create_ns=90_000_000,
                                   max_create_ns=40_000_000, fast_creates=9)
    # The order the module builds: binds and the drawn bind first, the timings last.
    order = re.search(r"\(long long\)s\.binds, \(long long\)s\.drawnBind,\s*\(long long\)s\.warmDone, "
                      r"\(long long\)s\.warmPending, \(long long\)s\.pipelinesCreated,\s*\(long long\)s\.createNs, "
                      r"\(long long\)s\.maxCreateNs, \(long long\)s\.fastCreates\)", module)
    assert order is not None
    assert CompositeItem(SimpleNamespace(composite_content_status=lambda handle: None), 7).content_status() is None
