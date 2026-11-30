"""Trace-only packet provenance at the production route/writer seam, with a fake native core."""
from types import SimpleNamespace

from rendering.native.composite import ContentTraceIdentity
from tests.test_native_visualizer_route import route_world, _Bridge, _identity, _snapshot, _sync  # noqa: F401


def test_route_records_committed_sequences_and_clears_them_on_unbind(route_world, monkeypatch):
    from rendering.quick.visualizer import native_route

    monkeypatch.setattr(native_route, "current_frame_trace", lambda: SimpleNamespace(record=lambda *_a, **_k: None))
    route, core = route_world.make()
    identity, bridge = _identity("spectrum"), _Bridge()
    route.bind(identity)
    composite = core.made[0].composite
    policies = []
    composite.enable_trace_identity = policies.append
    composite.status = composite.status._replace(binds=1)
    for revision in (10, 20):
        snapshot = _snapshot(route_world.presentation, revision)
        snapshot.logical_revision = revision
        bridge.snapshots = [snapshot]
        assert _sync(route, bridge, identity, route_world.presentation)
    entries = list(route._trace_publications.entries.values())
    assert len(entries) == 2 and entries[1].sequence > entries[0].sequence
    first = entries[0]
    stamp = ContentTraceIdentity(1, first.bind, True, first.sequence, first.runtime_generation,
                                 first.engine_generation, first.activation_id, first.mode_code)
    assert route.trace_draw_identity(composite, stamp).revision == 10
    assert policies == [True]
    route.unbind()
    assert policies == [True, False] and route.trace_draw_identity(composite, stamp) is None


def test_untraced_route_never_calls_the_new_native_api(route_world):
    route, core = route_world.make()
    bridge = _Bridge()
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    assert _sync(route, bridge, _identity("spectrum"), route_world.presentation)
    # The pre-existing fake intentionally exposes no new diagnostic methods.
    assert not hasattr(core.made[0].composite, "enable_trace_identity")
    assert route._trace_publications is None
