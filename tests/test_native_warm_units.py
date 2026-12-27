"""Step 6 (N3.6 Lifetime, the 3D swap fade; ABI 53): a mode's build queues its pipelines' creates as warm units, run
at the records after it, and the content draws nothing while one is still queued; the core reports the drawn edge
(the bind whose frame the last drawn record drew) that the prepared reveal's fade starts on.

The C++ is read as text (the module is built on GitHub, never here); each rule is checked by a function that a
mutated copy of the source (the pre-step-6 form) fails, the negative control of every test."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

from tests.native_core_sources import mode_header, mode_source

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

#: A resource's own create, and the door's of a pipeline (ABI 92, pipeline_door.h).
_CREATE = re.compile(r"(?:([\w.>\-]+)->create\(\)|createPipeline\(([\w.>\-]+?)(?:\.get\(\))?\))")


def _created(text: str) -> list[str]:
    return [own or doors for own, doors in _CREATE.findall(text)]


def _immediate_pipeline_creates(source: str) -> list[str]:
    """Every pipeline create in ``source`` that runs where it is written (not inside a queued warm unit)."""
    found = []
    for line in source.splitlines():
        if "m_warmUnits.push_back" in line or "warm->push_back" in line:
            continue                                  # the unit's own lambda: run by warmStep, never by the build
        for receiver in _created(line):
            if "ipeline" in receiver or receiver in ("queued", "clip", "gather", "sprites"):
                found.append(receiver)
    return found


def _builds_queue_their_pipelines(mode_content: str, post_stages: str) -> bool:
    # The content's own: only the surface's clear pipeline is made in the build (a target cleared while it warms).
    if _immediate_pipeline_creates(mode_content) != ["res->clearPipeline"]:
        return False
    # Each pipeline a stage makes goes through createOrQueue, and the content hands the stages its queue.
    made = post_stages.count("doorGraphicsPipeline(rhi)") + post_stages.count("doorComputePipeline(rhi)")
    if made == 0 or post_stages.count("createOrQueue(") != made:
        return False
    if any("ipeline" in receiver for receiver in _created(post_stages)):
        return False
    return "&m_warmUnits); // ABI 53" in mode_content


def test_a_builds_pipelines_are_queued_as_warm_units_not_created_in_the_build():
    mode_content, post_stages = mode_source(), _source("post_stages.cpp")
    assert _builds_queue_their_pipelines(mode_content, post_stages)
    # Negative controls: a pass pipeline created in the build again (the all-or-nothing build), and a stage's.
    eager = mode_content.replace("created(queued(p.pipeline.get(), QStringLiteral(\"pass '%1'",
                                 "created(createPipeline(p.pipeline.get()) && queued(p.pipeline.get(), "
                                 "QStringLiteral(\"pass '%1'", 1)
    assert eager != mode_content and not _builds_queue_their_pipelines(eager, post_stages)
    stage = post_stages.replace("created(createOrQueue(d.clip.get(), warm, label + QByteArrayLiteral(\" clip\")))",
                                "created(createBuildResource(d.clip.get()))", 1)
    assert stage != post_stages and not _builds_queue_their_pipelines(mode_content, stage)


def _record_never_draws_while_warming(record: str) -> bool:
    step = record.find("warmStep(rhi, target, warmAll, error)")
    decided = record.find("const bool draw = m_draw && withPasses && !warming;")
    pending = "const bool warming = m_warmNext < m_warmUnits.size() || (warm == Warm::Ran && !warmAll);"
    noted = record.find("m_source->noteRecorded(draw, m_reason, m_facts);")
    kept = record.find("if (m_draw && warming && holdsFrame(target) && m_drawnFrameBind == m_source->frameBind()) {")
    return (0 <= step < decided < noted and pending in record and "bool warmAll = readbackAsked;" in record
            and decided < kept < noted)


def test_a_record_runs_the_warm_units_before_it_decides_to_draw_and_never_draws_with_one_left():
    record = _function(mode_source(),
                       "bool ModeContent::record(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QString *error)")
    assert _record_never_draws_while_warming(record)
    # Negative control: the pre-step-6 draw decision (a record that drew with pipelines still to make).
    assert not _record_never_draws_while_warming(
        record.replace("const bool draw = m_draw && withPasses && !warming;", "const bool draw = m_draw && withPasses;"))


_RECORD = "bool ModeContent::record(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QString *error)"
_ASK = "constexpr bool warmAsksNextRecord(bool still, bool freshFrame, bool playing)"
_RULE = "return still || !freshFrame || !playing;"


def _ask_rule(cpp: str):
    """``warmAsksNextRecord`` as a Python predicate (its one return expression, translated)."""
    body = cpp[cpp.index(_ASK):]
    expression = body[body.index("return ") + len("return "):body.index(";")]
    python = re.sub(r"!\s*(\w+)", r"not \1", expression).replace("||", " or ").replace("&&", " and ")
    python = python.replace("true", "True").replace("false", "False")
    if not re.fullmatch(r"[\w\s()]+", python):
        raise ValueError(expression)
    code = compile(python, "warmAsksNextRecord", "eval")
    return lambda still, freshFrame, playing: bool(eval(code, {"__builtins__": {}},  # noqa: S307 - our own C++
                                                        {"still": still, "freshFrame": freshFrame,
                                                         "playing": playing}))


def _warm_up(asks, *, units: int, publications, playing: bool = True, first_fresh: bool = False,
             still: bool = False, slots: int = 200) -> dict:
    """A warming build over display slots, in the worst case for the ask (each record runs one unit, a cold
    compile over the 2 ms budget, and an asked record renders at the next slot, before any publication).

    A record happens at slot 0 (the build's) and then at a slot with a publication (its update()) or after an ask
    (askWarmRecord's). ``first_fresh``: the build's record brings a frame accepted since the previous record (a
    bind's). Returns every ask, the asks made while a publication was coming anyway, the records, whether it drew."""
    left, pending, fresh, records, asked, beside, drew = units, False, first_fresh, 0, 0, 0, False
    for slot in range(slots):
        published = slot in publications and slot > 0
        if not (slot == 0 or published or pending):
            continue
        fresh = fresh or published
        pending, records = False, records + 1
        ran = left > 0
        left -= 1 if ran else 0
        if not (left > 0 or ran):              # the record after the last unit draws
            drew = True
            break
        if asks(still, fresh, playing):
            pending, asked = True, asked + 1
            beside += 1 if (slot + 1) in publications else 0
        fresh = False
    return {"asks": asked, "asks_beside_publications": beside, "records": records, "drew": drew}


def _rule_keeps_cadence_and_drains_at_rest(asks) -> bool:
    music = _warm_up(asks, units=12, publications=set(range(1000)), first_fresh=True)
    # At rest: a rebuild under a held frame (a settings edit, a relayout, a device change), nothing published.
    rest = _warm_up(asks, units=12, publications=set())
    # A paused bind: its one frame (not a playing one), then nothing.
    paused = _warm_up(asks, units=12, publications=set(), playing=False, first_fresh=True)
    still = _warm_up(asks, units=12, publications=set(), still=True)
    return (music == {"asks": 0, "asks_beside_publications": 0, "records": 13, "drew": True}
            and rest == {"asks": 12, "asks_beside_publications": 0, "records": 13, "drew": True}
            and paused["drew"] and paused["asks"] == 12 and still["drew"] and still["asks"] == 12)


def test_a_warming_stream_asks_for_its_next_record_only_when_no_frame_is_coming():
    # Audit H1: a stream at rest (no publication) must drain its warm units, and a playing stream (a fresh frame every
    # record) must ask for nothing: its records come with its publications (the CORE RULE: the cadence is its own).
    # A still (the background's photo, an Edit still) has no next frame: it asks at each warming record (ruling L1).
    cpp = mode_source()
    assert _rule_keeps_cadence_and_drains_at_rest(_ask_rule(cpp))
    # Negative controls: an ask at every warming record (twelve requests beside the music's publications), and the
    # pre-H1 rule (a still only: a stream at rest never drains, so its fade never starts).
    always, still_only = cpp.replace(_RULE, "return true;", 1), cpp.replace(_RULE, "return still;", 1)
    assert always != cpp and still_only != cpp
    assert not _rule_keeps_cadence_and_drains_at_rest(_ask_rule(always))
    assert _warm_up(_ask_rule(always), units=12, publications=set(range(1000)),
                    first_fresh=True)["asks_beside_publications"] == 12
    assert not _rule_keeps_cadence_and_drains_at_rest(_ask_rule(still_only))
    assert not _warm_up(_ask_rule(still_only), units=12, publications=set())["drew"]


# The two places a record may ask for its next one, each behind the cadence's rule: a warm-up with units left, and an
# upscaled card whose method has not drawn its whole picture yet (ABI 89; a record that warms never draws, so never both).
_CADENCE = "warmAsksNextRecord(m_source->drawnStill(), freshFrame, m_source->framePlaying())) {"
_ASKERS = (f"if (warming && warm != Warm::Waiting\n        && {_CADENCE}",
           f"if (draw && !m_upscaleRender.isEmpty() && m_upscale.asksRecord()\n        && {_CADENCE}")


def _every_ask_is_behind_the_cadences_rule(record: str) -> bool:
    bodies = [record[record.find(asker) + len(asker):] for asker in _ASKERS if record.count(asker) == 1]
    return (len(bodies) == len(_ASKERS) == record.count("askWarmRecord()")
            and all("m_source->askWarmRecord();" in body[:body.find("}")] for body in bodies))


def _record_asks_through_the_source(record: str, header: str, sync: str, stream: str) -> bool:
    serial = record.find("const quint64 frameSerial = m_source->frameSerial();")
    kept = record.find("m_recordedSerial = frameSerial;")
    rule = record.find("if (warming && warm != Warm::Waiting\n        && warmAsksNextRecord(m_source->drawnStill(), "
                       "freshFrame, m_source->framePlaying())) {")
    asked = record[rule:] if rule >= 0 else ""
    # Defined in mode_content.cpp (ItemNotifier is only forward-declared in the header).
    ask = header[header.find("void ModeSource::askWarmRecord()"):]
    ask = ask[:ask.find("}")] if "void ModeSource::askWarmRecord()" in header else ""
    taken = sync.find("if (m_warmRecordAsked) {")
    return (0 <= serial < kept < rule and "m_source->askWarmRecord();" in asked[:asked.find("}")]
            and _every_ask_is_behind_the_cadences_rule(record) and "requestFrame()" not in record
            and "m_warmRecordAsked = true;" in ask and "m_notifier->requestFrame();" in ask
            and taken >= 0 and "m_warmRecordAsked = false;\n        changed = true;" in sync[taken:]
            and "m_framePlaying = (head.flags & fa::kFlagPlaying) != 0;" in stream)


def test_a_warming_records_ask_is_a_coalesced_update_that_its_sync_records():
    # The ask is ItemNotifier::requestFrame (the item's coalesced update(), the wake a publication makes) plus a flag
    # the next sync takes: without it the surface's dirty gate drops the update (nothing else changed) and the
    # warm-up's next record never comes (the pre-H1 still request's latent fault).
    cpp, header, stream = mode_source(), mode_header(), _source("stream_source.cpp")
    record, sync = _function(cpp, _RECORD), _function(cpp, "bool ModeSource::sync()")
    assert "    void askWarmRecord();" in header  # declared only: the body needs item_notifier.h
    header = cpp  # the ask's body
    assert _record_asks_through_the_source(record, header, sync, stream)
    # Negative controls: a sync that ignores the ask, a bare requestFrame, a serial never kept (every record fresh).
    ignored = sync.replace("    if (m_warmRecordAsked) {\n        m_warmRecordAsked = false;\n        changed = true;\n"
                           "    }\n", "")
    assert ignored != sync and not _record_asks_through_the_source(record, header, ignored, stream)
    bare = record.replace("m_source->askWarmRecord();", "m_source->notifier()->requestFrame();")
    assert bare != record and not _record_asks_through_the_source(bare, header, sync, stream)
    unkept = record.replace("m_recordedSerial = frameSerial;", "")
    assert unkept != record and not _record_asks_through_the_source(unkept, header, sync, stream)
    # The upscaler's ask beside a playing stream's publications, and an ask nobody named here.
    ungated = record.replace(_ASKERS[1], "if (draw && !m_upscaleRender.isEmpty() && m_upscale.asksRecord()) {")
    assert ungated != record and not _record_asks_through_the_source(ungated, header, sync, stream)
    third = record + "\n    m_source->askWarmRecord();\n"
    assert not _record_asks_through_the_source(third, header, sync, stream)


def _warm_step_is_bounded_and_latches(step: str, cpp: str) -> bool:
    budget = re.search(r"constexpr qint64 kWarmRecordBudgetNs = (\d+);", cpp)
    loop = ("} while (m_warmNext < m_warmUnits.size() && (all || spent.nsecsElapsed() < kWarmRecordBudgetNs)\n"
            "             && (all || !primeHolds(m_warmNext)));")
    failed = step[step.find("if (!ok) {"):step.find("return Warm::Failed;")]
    return (budget is not None and 0 < int(budget.group(1)) <= 4_000_000 and loop in step and "do {" in step
            and all(call in failed for call in ("releasePipelines();", "m_latch.failed(latchKey(rhi, target), *error)",
                                                "m_source->noteFailure(*error, failures);")))


def test_a_warm_step_runs_one_unit_at_least_within_its_budget_and_a_failed_create_is_the_builds_failure():
    cpp = mode_source()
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
    cpp, post = mode_source(), _source("post_stages.cpp")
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


_BUILD_RESETS = ("m_warm.buildUnits = 0;", "m_warm.records = 0;", "m_warm.created = 0;", "m_warm.createNs = 0;",
                 "m_warm.maxCreateNs = 0;", "m_warm.fast = 0;")


def _warm_reading_is_per_build(build: str, step: str) -> bool:
    begun = build.find("++m_warm.builds;")
    resets = build[begun:build.find("const auto queued")]
    queued = build.rfind("m_warm.buildUnits = qint64(m_warmUnits.size());")
    counted = step.find("++m_warm.records;")
    return (begun >= 0 and all(reset in resets for reset in _BUILD_RESETS)
            and "totalCreated" not in build and "totalCreateNs" not in build and "m_warm.done" not in build
            and begun < queued < build.rfind("return finish(ok);") and 0 <= counted < step.find("do {")
            and all(add in step for add in ("++m_warm.created;", "m_warm.createNs += ns;", "++m_warm.totalCreated;",
                                            "m_warm.totalCreateNs += ns;")))


def test_the_warm_creates_are_the_current_builds_and_the_totals_the_contents():
    # Audit M2: a mode's reading names its own build (the units it queued, the records it spent, its creates), never
    # the sum over every rebuild; the lifetime totals are kept beside it.
    cpp = mode_source()
    build = _function(cpp, "bool ModeContent::build(QRhi *rhi, ColorTarget &target, bool withPasses, QString *error)")
    step = _function(cpp, "ModeContent::Warm ModeContent::warmStep(")
    assert _warm_reading_is_per_build(build, step)
    # Negative controls: cumulative creates (no reset), a reset that clears the lifetime totals too, uncounted records.
    cumulative = build.replace("    m_warm.created = 0;\n", "", 1)
    lifetime = build.replace("    m_warm.fast = 0;\n", "    m_warm.fast = 0;\n    m_warm.totalCreated = 0;\n", 1)
    uncounted = step.replace("++m_warm.records;", "", 1)
    assert cumulative != build and lifetime != build and uncounted != step
    assert not _warm_reading_is_per_build(cumulative, step)
    assert not _warm_reading_is_per_build(lifetime, step)
    assert not _warm_reading_is_per_build(build, uncounted)


_STATUS_ORDER = ("binds", "drawnBind", "warmDone", "warmPending", "pipelinesCreated", "createNs", "maxCreateNs",
                 "fastCreates", "warmBuilds", "buildUnits", "warmRecords", "totalCreated", "totalCreateNs", "primed",
                 "primeNs", "primeWaits", "primeFallbacks", "primeSkipped", "primeEdges", "primeUnfinished")


def test_content_status_reads_the_cores_values_in_order():
    from rendering.native.composite import CompositeItem, ContentStatus

    module = _source("module.cpp")
    assert 'Py_BuildValue("(LLLOLLLLLLLLLLLLLLLLLLLLO)"' in module         # ABI 98: twenty-five values
    values = (5, 1, 0, False, 3, 2, 14, 6, 13, 90_000_000, 40_000_000, 9, 4, 13, 7, 30, 250_000_000,
              11, 3_000_000_000, 2, 1, 1, 23, 1, True)
    core = SimpleNamespace(composite_content_status=lambda handle: values)
    status = CompositeItem(core, 7).content_status()
    assert status == ContentStatus(draws=5, failures=1, refused_run=0, failing=False, binds=3, drawn_bind=2,
                                   warm_done=14, warm_pending=6, pipelines_created=13, create_ns=90_000_000,
                                   max_create_ns=40_000_000, fast_creates=9, warm_build=4, build_units=13,
                                   warm_records=7, total_created=30, total_create_ns=250_000_000, primed=11,
                                   prime_ns=3_000_000_000, prime_waits=2, prime_fallbacks=1, prime_skipped=1,
                                   prime_edges=23, prime_unfinished=1, program_drawn=True)
    # A module before ABI 59 (seventeen values): the prime fields read 0; before M2 (twelve): the build fields too.
    m2 = CompositeItem(SimpleNamespace(composite_content_status=lambda handle: values[:17]), 7).content_status()
    assert m2 == status._replace(primed=0, prime_ns=0, prime_waits=0, prime_fallbacks=0, prime_skipped=0,
                                 prime_edges=0, prime_unfinished=0, program_drawn=False)
    old = CompositeItem(SimpleNamespace(composite_content_status=lambda handle: values[:12]), 7).content_status()
    assert old == m2._replace(warm_build=0, build_units=0, warm_records=0, total_created=0, total_create_ns=0)
    # The order the module builds: binds and the drawn bind first, the build's timings, M2's fields, ABI 59's, then
    # whether the newest program was drawn.
    order = re.search(r",\s*".join(rf"\(long long\)s\.{name}" for name in _STATUS_ORDER)
                      + r", programDrawn \? Py_True : Py_False\)", module)
    assert order is not None
    assert CompositeItem(SimpleNamespace(composite_content_status=lambda handle: None), 7).content_status() is None


# ------------------------------------------------------------------------------------------- ABI 59: the primes


def _warm_step_waits_for_primes(step: str, record: str) -> bool:
    hold = step.find("if (!all && primeHolds(m_warmNext))\n        return Warm::Waiting;")
    first_unit = step.find("unit.create()")
    stale = step.find("return Warm::Stale;")
    counted = step.find("++m_warm.records;")
    return (0 <= stale < hold < counted < first_unit and "&& (all || !primeHolds(m_warmNext)));" in step
            and "if (warming && warm != Warm::Waiting" in record)


def test_a_unit_still_priming_holds_the_warm_step_and_its_record_asks_for_no_frame():
    # Step 6 (ABI 59): a unit is created only once its prime on the job thread ended (or in-frame after the wait's
    # bound); explicit warm-all creates it in-frame. A record held on the first unit ran nothing (Waiting: no record
    # counted, no draw) and asks for no next record: the prime's end asks for it (the notifier), never a frame loop.
    cpp = mode_source()
    step, record = _function(cpp, "ModeContent::Warm ModeContent::warmStep("), _function(cpp, _RECORD)
    assert _warm_step_waits_for_primes(step, record)
    # Negative controls: a step that creates a priming unit, and a waiting record that asks for frames.
    assert not _warm_step_waits_for_primes(step.replace("if (!all && primeHolds(m_warmNext))", "if (false)"), record)
    assert not _warm_step_waits_for_primes(step, record.replace("if (warming && warm != Warm::Waiting", "if (warming"))


def _primes_go_with_their_build(cpp: str, prime: str) -> bool:
    release = _function(cpp, "void ModeContent::releasePipelines()")
    holds = _function(cpp, "bool ModeContent::primeHolds(qsizetype unit)")
    finish = _function(prime, "void PrimeBatch::finish(")
    return (0 <= release.find("dropPrimes();") < release.find("m_warmUnits.clear();")
            and "    if (ok)\n        queuePrimes(rhi);" in cpp
            and "dropPrimes();                             // ABI 59: a previous build's" in cpp
            and "idlePrimeNs(m_primeWaitSinceNs, now) >= kPrimeWaitNs\n        && m_prime->claim(unit)) {" in holds
            and 0 <= holds.find("m_prime->await(unit);") < holds.find("m_prime->stateAfterAwait(unit)")
            and 0 <= finish.find("m_states[unit].fetchAndStoreOrdered(")
            < finish.find("m_awaited.testAndSetOrdered(int(unit), -1)"))


def test_a_builds_primes_go_with_it_and_a_waited_unit_is_never_lost():
    # The batch is released with the build (its units name the build's pipelines), queued only for a build that
    # succeeded, and a unit the warm step waits on is bounded (kPrimeWaitNs in which the job thread compiled nothing,
    # then in-frame if it was still pending: a slow compile is never begun again). The wake is never lost:
    # the render thread names the unit before its last look at the state, the job thread sets the state before it
    # takes the name (every one an ordered read-modify-write: QAtomicInteger has no ordered plain load or store).
    cpp, prime = mode_source(), _source("pipeline_prime.cpp")
    assert _primes_go_with_their_build(cpp, prime)
    # Negative controls: a release that keeps the batch, and a name read before the state is set.
    release = _function(cpp, "void ModeContent::releasePipelines()")
    kept = cpp.replace(release, release.replace("    dropPrimes();", "", 1))
    assert not _primes_go_with_their_build(kept, prime)
    finish = _function(prime, "void PrimeBatch::finish(")
    racy = finish.replace("    m_states[unit].fetchAndStoreOrdered(int(state));\n", "")
    racy = racy.replace("        m_notifier->jobFinished();", "        m_notifier->jobFinished();\n"
                        "    m_states[unit].fetchAndStoreOrdered(int(state));")
    assert not _primes_go_with_their_build(cpp, prime.replace(finish, racy))
