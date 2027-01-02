"""Explicit native trace provenance. CPU fakes/source guards; native admitted/drawn proof is a separate gate."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.performance.frame_trace import FrameTraceEvent
from rendering.native.composite import CompositeItem, ContentTraceIdentity
from rendering.quick.visualizer.native_route import _NativeTracePublications

ROOT = Path(__file__).resolve().parents[1]


def _snapshot(revision):
    return SimpleNamespace(logical_revision=revision, logical=SimpleNamespace(logical_timestamp=revision / 100))


def _map():
    calls = []
    composite = SimpleNamespace(enable_trace_identity=calls.append,
                                content_status=lambda: SimpleNamespace(binds=7))
    identity = SimpleNamespace(runtime_generation=5, engine_generation=9, activation_id=3)
    mapping = _NativeTracePublications()
    mapping.prepare(composite, identity, 11)
    return mapping, composite, identity, calls


def _stamp(sequence, **changes):
    values = dict(draws=1, bind=7, valid=True, sequence=sequence, runtime_generation=5,
                  engine_generation=9, activation_id=3, mode_code=11)
    values.update(changes)
    return ContentTraceIdentity(**values)


def test_publications_resolve_the_drawn_packet_even_after_newer_publications():
    mapping, composite, identity, calls = _map()
    mapping.remember(2, _snapshot(10))
    mapping.remember(4, _snapshot(20))
    mapping.prepare(composite, identity, 11)
    assert calls == [True]  # one installation, no per-publication native status query
    assert mapping.resolve(composite, _stamp(2)).revision == 10
    assert mapping.resolve(composite, _stamp(4)).revision == 20
    assert mapping.resolve(composite, _stamp(2)).logical_timestamp_ns == 100_000_000


@pytest.mark.parametrize("change", [dict(valid=False), dict(bind=8), dict(runtime_generation=6),
                                    dict(engine_generation=10), dict(activation_id=4), dict(mode_code=12)])
def test_missing_or_foreign_draw_identity_is_unavailable(change):
    mapping, composite, _identity, _calls = _map()
    mapping.remember(2, _snapshot(10))
    assert mapping.resolve(composite, _stamp(2, **change)) is None
    assert mapping.resolve(object(), _stamp(2)) is None
    assert mapping.resolve(composite, _stamp(99)) is None


def test_ambiguous_and_evicted_sequences_never_borrow_the_latest_revision():
    mapping, composite, _identity, calls = _map()
    mapping.CAPACITY = 2
    mapping.remember(2, _snapshot(10))
    mapping.remember(2, _snapshot(11))
    mapping.remember(2, _snapshot(10))
    assert mapping.resolve(composite, _stamp(2)) is None
    mapping.remember(4, _snapshot(20))
    mapping.remember(6, _snapshot(30))
    assert len(mapping.entries) == 2 and mapping.resolve(composite, _stamp(2)) is None
    mapping.reset()
    assert calls == [True, False] and mapping.entries == {} and mapping.resolve(composite, _stamp(6)) is None


def test_rebinding_resets_provenance_and_policy_without_recovering_old_draws():
    mapping, composite, identity, calls = _map()
    mapping.remember(2, _snapshot(10))
    identity.activation_id += 1
    composite.content_status = lambda: SimpleNamespace(binds=8)
    mapping.prepare(composite, identity, 11)
    assert calls == [True, False, True]
    assert mapping.entries == {} and mapping.resolve(composite, _stamp(2)) is None


def test_unbound_source_refuses_tracking_and_rolls_back_policy():
    mapping = _NativeTracePublications()
    calls = []
    composite = SimpleNamespace(enable_trace_identity=calls.append,
                                content_status=lambda: SimpleNamespace(binds=0))
    with pytest.raises(RuntimeError, match="bound stream source"):
        mapping.prepare(composite, SimpleNamespace(runtime_generation=1, engine_generation=1, activation_id=1), 1)
    assert calls == [True, False] and mapping.composite is None and mapping.entries == {}


def test_failed_initial_status_query_rolls_back_tracking_and_propagates():
    mapping, composite, identity, calls = _map()
    mapping.reset()

    def failed_query():
        raise RuntimeError("status query failed")

    composite.content_status = failed_query
    with pytest.raises(RuntimeError, match="status query failed"):
        mapping.prepare(composite, identity, 11)
    assert calls == [True, False, True, False]
    assert mapping.composite is None and mapping.entries == {}


def test_wrapper_is_explicit_coherent_and_loud_when_new_api_is_missing():
    calls = []
    module = SimpleNamespace(composite_trace_identity_enable=lambda *args: calls.append(args),
                             composite_trace_identity=lambda handle: (12, 7, True, 2, 5, 9, 3, 11))
    composite = CompositeItem(module, 23)
    assert calls == []
    composite.enable_trace_identity(True)
    assert composite.trace_identity() == _stamp(2, draws=12)
    composite.enable_trace_identity(False)
    assert calls == [(23, True), (23, False)]
    module.composite_trace_identity = lambda _handle: None
    assert composite.trace_identity() is None
    composite._destroyed = True
    with pytest.raises(RuntimeError, match="destroyed"):
        composite.enable_trace_identity(True)
    with pytest.raises(AttributeError, match="composite_trace_identity_enable"):
        CompositeItem(SimpleNamespace(), 5).enable_trace_identity(True)


def _scene():
    from rendering.quick.scene_controller import QuickSceneController

    mapping, composite, _identity, _calls = _map()
    mapping.remember(2, _snapshot(10))
    mapping.remember(4, _snapshot(20))
    current = [_stamp(2, draws=10)]
    composite.trace_identity = lambda: current[0]
    composite.content_status = lambda: current[0]
    records = []
    scene = SimpleNamespace(_frame_trace=SimpleNamespace(record=lambda event, **fields: records.append((int(event), fields))),
                            _window=SimpleNamespace(screen_index=1, runtime_generation=5),
                            _frame_trace_render_cycle_sequence=0, _frame_trace_native_baseline=None,
                            _frame_trace_native_draw_cycle=0, _frame_trace_native_draw_identity=None,
                            _visualizer_surface=SimpleNamespace(native_route=SimpleNamespace(trace_composite=composite,
                                trace_draw_identity=lambda comp, stamp: mapping.resolve(comp, stamp))))
    for name in dir(QuickSceneController):
        if name.startswith("_trace_") and callable(getattr(QuickSceneController, name)):
            setattr(scene, name, getattr(QuickSceneController, name).__get__(scene))
    return scene, current, records


def test_draw_to_swap_latches_identity_and_does_not_read_the_latest_publication():
    scene, current, records = _scene()
    scene._trace_before_frame_begin()
    current[0] = _stamp(2, draws=11)
    scene._trace_after_rendering()
    current[0] = _stamp(4, draws=12)  # a later source/counter cannot rewrite this cycle's swap
    scene._trace_frame_swapped()
    scene._trace_frame_swapped()
    logical = [(event, fields) for event, fields in records if event in (86, 87)]
    assert [event for event, _fields in logical] == [86, 87]
    assert all(fields["revision"] == 10 for _event, fields in logical)
    for raw, companion in ((84, 86), (85, 87)):
        assert next(f["timestamp_ns"] for e, f in records if e == raw) == next(f["timestamp_ns"] for e, f in records if e == companion)


@pytest.mark.parametrize("delta,valid", [(0, True), (2, True), (1, False)])
def test_warming_refusal_multiple_draws_or_invalid_packet_cannot_claim_logical_identity(delta, valid):
    scene, current, records = _scene()
    scene._trace_before_frame_begin()
    current[0] = _stamp(2, draws=10 + delta, valid=valid)
    scene._trace_after_rendering()
    scene._trace_frame_swapped()
    assert not any(event in (86, 87) for event, _fields in records)
    assert sum(event == 84 for event, _fields in records) == bool(delta)


def test_a_later_unrelated_swap_cannot_consume_an_unswapped_draw():
    scene, current, records = _scene()
    scene._trace_before_frame_begin()
    current[0] = _stamp(2, draws=11)
    scene._trace_after_rendering()
    scene._trace_before_frame_begin()
    scene._trace_after_rendering()
    scene._trace_frame_swapped()
    assert sum(event == 86 for event, _fields in records) == 1
    assert not any(event in (85, 87) for event, _fields in records)


def test_a_replaced_composite_or_foreign_window_runtime_cannot_claim_a_logical_draw():
    scene, current, records = _scene()
    scene._trace_before_frame_begin()
    scene._visualizer_surface.native_route.trace_composite = object()
    current[0] = _stamp(2, draws=11)
    scene._trace_after_rendering()
    assert not any(event in (84, 86) for event, _fields in records)
    scene, current, records = _scene()
    scene._trace_before_frame_begin()
    scene._window.runtime_generation = 6
    current[0] = _stamp(2, draws=11)
    scene._trace_after_rendering()
    scene._trace_frame_swapped()
    assert any(event == 84 for event, _fields in records)
    assert not any(event in (86, 87) for event, _fields in records)


def test_unbound_fade_draws_keep_raw_cycles_when_tracking_is_disabled():
    scene, current, records = _scene()
    composite = scene._visualizer_surface.native_route.trace_composite
    composite.trace_identity = lambda: None  # policy disabled; native retained-frame fade can still draw
    scene._trace_before_frame_begin()
    current[0] = _stamp(2, draws=11)
    scene._trace_after_rendering()
    scene._trace_frame_swapped()
    assert [event for event, _fields in records if event in (84, 85, 86, 87)] == [84, 85]


def test_draw_resolution_cannot_borrow_a_later_native_counter():
    scene, current, records = _scene()
    composite = scene._visualizer_surface.native_route.trace_composite
    scene._trace_before_frame_begin()
    current[0] = _stamp(2, draws=11)
    composite.trace_identity = lambda: _stamp(4, draws=12)
    scene._trace_after_rendering()
    scene._trace_frame_swapped()
    assert [event for event, _fields in records if event in (84, 85, 86, 87)] == [84, 85]


def _body(source, signature):
    start = source.index(signature)
    return source[start:source.index("\n}\n", start) + 2]


def _admitted_head_contract(sync):
    accepted = sync[sync.index("} else if (read == ReadResult::Accepted && holds) {"):sync.index("} else if (m_hasFrame && !holds) {")]
    return (sync.count("m_frameTraceHead = head;") == 1 and "m_frameTraceHead = head;" in accepted
            and accepted.index("m_record.data()") < accepted.index("m_frameTraceHead = head;")
            and "if (tracePolicy & 1u)" in accepted)


def test_native_retains_only_the_admitted_head_and_latches_only_a_successful_draw():
    source = (ROOT / "native/core/src/stream_source.cpp").read_text()
    header = (ROOT / "native/core/src/stream_source.h").read_text()
    sync = _body(source, "bool StreamSource::syncStream(")
    drawn = _body(source, "void StreamSource::noteRecorded(")
    setter = _body(source, "void StreamSource::setTraceIdentityEnabled(")
    query = _body(source, "bool StreamSource::traceIdentity(")
    assert _admitted_head_contract(sync)
    assert not _admitted_head_contract(sync.replace("m_frameTraceHead = head;", ""))
    assert "m_traceIdentity.head = m_frameTraceHead;" in drawn[drawn.index("if (drawn) {"):]
    assert "m_frameTracePolicy == tracePolicy" in drawn
    assert "QAtomicInteger<quint64> m_traceIdentityPolicy { 0 }" in header
    assert "m_traceIdentityPolicy.storeRelease(policy + 1u);" in setter
    assert "m_traceIdentity = ContentTraceIdentity();" in setter
    assert "*out = m_traceIdentity;" in query and "out->draws = m_draws;" in query
    assert source.count("m_traceIdentityPolicy.loadAcquire()") == 3  # accept, drawn, explicit query; no idle polling
    for token in ("->update(", "requestFrame(", "readBack", "perf_counter", "steady_clock", "m_generation"):
        assert token not in setter + query


def test_trace_disabled_route_allocates_no_publication_map_or_native_policy():
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    route = NativeVisualizerRoute.__new__(NativeVisualizerRoute)
    route._trace_publications = None
    assert route.trace_draw_identity(object(), object()) is None
    source = (ROOT / "rendering/quick/visualizer/native_route.py").read_text()
    assert "_NativeTracePublications() if self._frame_trace is not None else None" in source
    assert "if provenance is not None:\n                    provenance.prepare(" in source
    assert "if provenance is not None:\n                    provenance.remember(" in source
