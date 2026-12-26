"""Focused shared-owner/cardinality contracts for the CPU/RAM sampler lease."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.system_stats.source import CpuRamSample
from widgets.system_stats_runtime import (
    SAMPLE_INTERVAL_MS,
    SECOND_SAMPLE_MS,
    MIN_SAMPLE_INTERVAL_SECONDS,
    SystemStatsRuntimeService,
    reset_shared_system_stats_runtime_for_tests,
    shared_system_stats_owner_count,
)


class _Source:
    def __init__(self) -> None:
        self.calls = 0
        self.closed = 0

    def sample(self) -> CpuRamSample:
        self.calls += 1
        return CpuRamSample(
            "warming" if self.calls == 1 else "ok",
            None if self.calls == 1 else 25.0,
            "ok",
            4,
            8,
        )

    def close(self) -> None:
        self.closed += 1


class _Harness:
    def __init__(self) -> None:
        self.scheduled: list[tuple[int, object]] = []
        self.submissions: list[tuple[object, object, str]] = []

    def schedule(self, delay, callback):
        self.scheduled.append((delay, callback))

    def submit_factory(self, _manager):
        def submit(work, complete, task_id):
            self.submissions.append((work, complete, task_id))
            return task_id

        return submit

    @staticmethod
    def ui_dispatch(callback):
        callback()
        return True

    def fire_next_timer(self):
        _delay, callback = self.scheduled.pop(0)
        callback()

    def fire_timer(self, delay):
        index = next(index for index, (candidate, _callback) in enumerate(self.scheduled) if candidate == delay)
        _delay, callback = self.scheduled.pop(index)
        callback()

    def finish_next(self):
        work, complete, _task_id = self.submissions.pop(0)
        complete(SimpleNamespace(success=True, result=work()))


class _Consumer:
    def __init__(self, manager, generation=9) -> None:
        self._thread_manager = manager
        self._runtime_generation = generation
        self.alive = True
        self.snapshots = []

    def is_system_stats_consumer_alive(self):
        return self.alive

    def on_system_stats_runtime_snapshot(self, snapshot):
        self.snapshots.append(snapshot)


@pytest.fixture(autouse=True)
def _reset():
    reset_shared_system_stats_runtime_for_tests()
    yield
    reset_shared_system_stats_runtime_for_tests()


def _lease(consumer, harness, sources):
    service = SystemStatsRuntimeService(
        source_factory=lambda: sources.append(_Source()) or sources[-1],
        schedule=harness.schedule,
        submit_factory=harness.submit_factory,
        ui_dispatch=harness.ui_dispatch,
    )
    service.set_thread_manager(consumer._thread_manager)
    service.attach_consumer(consumer)
    return service


def test_dormant_until_first_lease_then_one_source_and_immediate_warm_sample():
    harness, sources = _Harness(), []
    consumer = _Consumer(object())
    service = _lease(consumer, harness, sources)
    owner = service.shared_owner
    assert sources == [] and harness.scheduled == [] and harness.submissions == []
    assert service.start() is True
    assert len(sources) == 1
    assert [delay for delay, _ in harness.scheduled] == [0]
    harness.fire_next_timer()
    assert len(harness.submissions) == 1
    harness.finish_next()
    assert consumer.snapshots[-1].sample.cpu_status == "warming"
    # A rate needs a second reading: it comes soon, once, and then the pulse is the user's.
    assert [delay for delay, _ in harness.scheduled] == [SECOND_SAMPLE_MS] and SECOND_SAMPLE_MS < SAMPLE_INTERVAL_MS
    assert owner.cardinality()["in_flight"] is False
    for _ in range(3):
        harness.fire_next_timer()
        harness.finish_next()
        assert consumer.snapshots[-1].sample.cpu_status == "ok"
        assert [delay for delay, _ in harness.scheduled] == [SAMPLE_INTERVAL_MS]


def test_a_source_that_goes_on_warming_never_quickens_the_pulse():
    harness, sources = _Harness(), []
    service = _lease(_Consumer(object(), 10), harness, sources)
    service.start()
    sources[0].sample = lambda: CpuRamSample("warming", None, "ok", 4, 8)
    for expected in (SECOND_SAMPLE_MS, SAMPLE_INTERVAL_MS, SAMPLE_INTERVAL_MS):
        harness.fire_next_timer()
        harness.finish_next()
        assert [delay for delay, _ in harness.scheduled] == [expected]


def test_sample_interval_is_configurable_upward_but_never_below_ten_seconds():
    harness, sources = _Harness(), []
    consumer = _Consumer(object())
    service = SystemStatsRuntimeService(
        source_factory=lambda: sources.append(_Source()) or sources[-1],
        schedule=harness.schedule,
        submit_factory=harness.submit_factory,
        ui_dispatch=harness.ui_dispatch,
        sample_interval_seconds=25,
    )
    service.set_thread_manager(consumer._thread_manager)
    service.attach_consumer(consumer)
    assert service.sample_interval_ms == 25_000
    service.start()
    for _ in range(2):
        harness.fire_next_timer()
        harness.finish_next()
    assert [delay for delay, _ in harness.scheduled] == [25_000]

    service.retire()
    clamped = SystemStatsRuntimeService(sample_interval_seconds=1)
    assert clamped.sample_interval_ms == MIN_SAMPLE_INTERVAL_SECONDS * 1_000



def test_two_display_leases_share_one_owner_source_timer_and_snapshot():
    harness, sources = _Harness(), []
    first, second = _Consumer(object(), 12), _Consumer(None, 12)
    second._thread_manager = first._thread_manager
    a, b = _lease(first, harness, sources), _lease(second, harness, sources)
    assert a.shared_owner is b.shared_owner
    assert shared_system_stats_owner_count() == 1
    assert a.start() and b.start()
    assert len(sources) == 1 and len(harness.scheduled) == 1
    harness.fire_next_timer()
    harness.finish_next()
    assert len(first.snapshots) == len(second.snapshots) == 1
    assert first.snapshots[0] is second.snapshots[0]
    assert a.shared_owner.active_consumer_count() == 2


def test_one_in_flight_skips_extra_edge_without_queue_growth():
    harness, sources = _Harness(), []
    service = _lease(_Consumer(object()), harness, sources)
    service.start()
    harness.fire_next_timer()
    owner = service.shared_owner
    owner._sample_edge(owner._owner_generation, owner._token)
    assert len(harness.submissions) == 1
    assert owner.skipped_edges == 1


def test_last_lease_stops_source_and_rejects_stale_completion_then_restart_is_fresh():
    harness, sources = _Harness(), []
    consumer = _Consumer(object(), 20)
    service = _lease(consumer, harness, sources)
    service.start()
    harness.fire_next_timer()
    owner = service.shared_owner
    assert len(harness.submissions) == 1
    service.stop()
    assert sources[0].closed == 1
    assert owner.cardinality()["source_live"] is False
    harness.finish_next()
    assert consumer.snapshots == []
    service.start()
    assert len(sources) == 2
    harness.fire_next_timer()
    harness.finish_next()
    assert len(consumer.snapshots) == 1


def test_final_release_clears_snapshot_before_restart_but_keeps_revision_monotonic():
    harness, sources = _Harness(), []
    consumer = _Consumer(object(), 22)
    service = _lease(consumer, harness, sources)
    service.start()
    harness.fire_next_timer()
    harness.finish_next()
    first = consumer.snapshots[-1]
    service.stop()
    assert service.current_snapshot() is None
    service.start()
    assert consumer.snapshots == [first]
    harness.fire_timer(0)
    harness.finish_next()
    assert consumer.snapshots[-1].revision > first.revision
    assert consumer.snapshots[-1].sample.cpu_status == "warming"


def test_old_completion_cannot_clear_newly_restarted_in_flight_request():
    harness, sources = _Harness(), []
    consumer = _Consumer(object(), 21)
    service = _lease(consumer, harness, sources)
    service.start()
    harness.fire_next_timer()
    owner = service.shared_owner
    assert len(harness.submissions) == 1 and owner.cardinality()["in_flight"] is True
    service.stop()
    assert owner.cardinality()["in_flight"] is False
    service.start()
    harness.fire_next_timer()
    assert len(harness.submissions) == 2 and owner.cardinality()["in_flight"] is True
    old_work, old_complete, _old_id = harness.submissions.pop(0)
    assert _old_id != harness.submissions[0][2]
    old_complete(SimpleNamespace(success=True, result=old_work()))
    assert owner.cardinality()["in_flight"] is True
    harness.finish_next()
    assert owner.cardinality()["in_flight"] is False
    assert len(consumer.snapshots) == 1


def test_final_retire_drops_registry_and_no_queued_timer_can_restart_work():
    harness, sources = _Harness(), []
    consumer = _Consumer(object(), 33)
    service = _lease(consumer, harness, sources)
    service.start()
    assert shared_system_stats_owner_count() == 1
    service.retire()
    assert shared_system_stats_owner_count() == 0
    assert sources[0].closed == 1
    harness.fire_next_timer()
    assert harness.submissions == []


def test_old_generation_completion_cannot_publish_into_recreated_generation():
    harness, sources = _Harness(), []
    old_consumer = _Consumer(object(), 40)
    old_service = _lease(old_consumer, harness, sources)
    old_service.start()
    harness.fire_next_timer()
    assert len(harness.submissions) == 1
    old_service.retire()

    new_consumer = _Consumer(old_consumer._thread_manager, 41)
    new_service = _lease(new_consumer, harness, sources)
    new_service.start()
    # Deliver the old worker after a distinct runtime-generation owner exists.
    harness.finish_next()
    assert old_consumer.snapshots == []
    assert new_consumer.snapshots == []
    harness.fire_next_timer()
    harness.finish_next()
    assert len(new_consumer.snapshots) == 1


@pytest.mark.parametrize("dispatch", [lambda _callback: False, lambda _callback: (_ for _ in ()).throw(RuntimeError("ui unavailable"))])
def test_rejected_or_failed_ui_delivery_fails_closed_without_wedging_in_flight(dispatch):
    harness, sources = _Harness(), []
    consumer = _Consumer(object(), 50)
    service = SystemStatsRuntimeService(
        source_factory=lambda: sources.append(_Source()) or sources[-1],
        schedule=harness.schedule,
        submit_factory=harness.submit_factory,
        ui_dispatch=dispatch,
    )
    service.set_thread_manager(consumer._thread_manager)
    service.attach_consumer(consumer)
    service.start()
    owner = service.shared_owner
    harness.fire_next_timer()
    harness.finish_next()
    assert owner.cardinality()["in_flight"] is False
    assert owner.cardinality()["source_live"] is False
    assert owner.is_running() is False
    assert service.is_running() is False
    assert sources[0].closed == 1
    assert consumer.snapshots == []
    assert harness.scheduled == []


def test_a_card_that_fails_does_not_end_the_sampling_for_the_others():
    harness, sources, queued, told = _Harness(), [], [], []
    harness.ui_dispatch = queued.append
    manager = object()

    def fails(snapshot):
        told.append(snapshot)
        raise RuntimeError("card failed")

    consumers = [_Consumer(manager, 60), _Consumer(manager, 60)]
    services = [_lease(consumer, harness, sources) for consumer in consumers]
    for consumer in consumers:
        consumer.on_system_stats_runtime_snapshot = fails
    assert all(service.start() for service in services)
    harness.fire_next_timer()
    harness.finish_next()
    queued.pop()()

    assert len(told) == 2
    assert len(harness.scheduled) == 1
    assert all(service.is_running() for service in services)


def test_after_a_refused_delivery_the_last_display_that_shows_it_still_ends_the_sampling():
    harness, sources, accepts = _Harness(), [], [False]
    harness.ui_dispatch = lambda callback: accepts[0] and harness_dispatch(callback)
    harness_dispatch = _Harness.ui_dispatch
    manager = object()
    consumers = [_Consumer(manager, 61), _Consumer(manager, 61)]
    covered, shown = (_lease(consumer, harness, sources) for consumer in consumers)
    assert covered.start()
    harness.fire_next_timer()
    harness.finish_next()
    assert not covered.is_running()

    accepts[0] = True
    covered.stop()
    assert shown.start() and shown.is_running()
    shown.stop()

    assert not shown.shared_owner.is_running()
    assert [source.closed for source in sources] == [1, 1]


class _GpuSource(_Source):
    """A source whose GPU is admitted by the first card that shows, and closed by whoever is given that work."""

    def __init__(self) -> None:
        super().__init__()
        self.admitted, self.opened = False, False

    def admit_gpu(self) -> bool:
        first, self.admitted = not self.admitted, True
        return first

    def holds_gpu(self) -> bool:
        return self.opened

    def sample(self) -> CpuRamSample:
        self.opened = self.opened or self.admitted
        return super().sample()


def _gpu_lease(harness, sources, consumer):
    service = SystemStatsRuntimeService(
        source_factory=lambda: sources.append(_GpuSource()) or sources[-1], schedule=harness.schedule,
        submit_factory=harness.submit_factory, ui_dispatch=harness.ui_dispatch)
    service.set_thread_manager(consumer._thread_manager)
    service.attach_consumer(consumer)
    return service


def _live_delays(harness) -> int:
    """Fire every pending one-shot that is due at once; how many of them asked for a sample."""
    due, harness.scheduled = harness.scheduled, []
    before = len(harness.submissions)
    for _delay, callback in due:
        callback()
    return len(harness.submissions) - before


def test_no_driver_is_opened_before_a_card_shows_and_then_the_reading_comes_at_once():
    harness, sources = _Harness(), []
    service = _gpu_lease(harness, sources, _Consumer(object(), 70))
    service.start()
    harness.fire_next_timer()
    harness.finish_next()
    assert sources[0].opened is False                       # bound behind the first picture: nothing loaded yet

    service.card_shown()
    assert harness.scheduled[-1][0] == 0                    # now, not at the next pulse
    assert _live_delays(harness) == 1                       # the pulse it replaces stands down: one sample, not two
    harness.finish_next()
    assert sources[0].opened is True
    pending = len(harness.scheduled)
    service.card_shown()                                    # another display's card: nothing more
    assert len(harness.scheduled) == pending == 1


@pytest.mark.parametrize("while_it_runs", (False, True))
def test_a_card_that_shows_before_the_second_reading_still_gets_it_soon(while_it_runs):
    """The sample taken as it shows comes too soon to make a rate of: the one that does must not wait for the pulse."""
    harness, sources = _Harness(), []
    service = _gpu_lease(harness, sources, _Consumer(object(), 74))
    service.start()
    sources[0].sample = lambda: CpuRamSample("warming", None, "ok", 4, 8)
    harness.fire_next_timer()
    if while_it_runs:
        service.card_shown()
    harness.finish_next()
    if not while_it_runs:
        service.card_shown()
    assert _live_delays(harness) == 1
    harness.finish_next()
    assert [delay for delay, _ in harness.scheduled] == [SECOND_SAMPLE_MS]
    harness.fire_next_timer()
    harness.finish_next()
    assert [delay for delay, _ in harness.scheduled] == [SAMPLE_INTERVAL_MS]


def test_a_card_that_shows_while_a_sample_runs_is_read_right_after_it():
    harness, sources = _Harness(), []
    service = _gpu_lease(harness, sources, _Consumer(object(), 71))
    service.start()
    harness.fire_next_timer()
    service.card_shown()
    assert len(harness.submissions) == 1
    harness.finish_next()
    assert [delay for delay, _ in harness.scheduled] == [0]


def test_the_driver_is_given_back_by_a_worker_and_opened_again_only_for_the_next_card():
    harness, sources = _Harness(), []
    service = _gpu_lease(harness, sources, _Consumer(object(), 72))
    service.start()
    service.card_shown()
    assert _live_delays(harness) == 1
    harness.finish_next()
    assert sources[0].opened is True

    service.stop()                                          # covered, or the last card gone
    assert sources[0].closed == 0 and len(harness.submissions) == 1
    work, complete, _task = harness.submissions.pop(0)
    work()
    complete(SimpleNamespace(success=True, result=None))
    assert sources[0].closed == 1
    assert _live_delays(harness) == 0                       # dormant: nothing reads any more

    service.start()                                         # uncovered: the card shows already, so it is read at once
    assert sources[1].admitted is True


def test_a_worker_that_takes_nothing_more_does_not_keep_the_driver():
    harness, sources = _Harness(), []
    service = _gpu_lease(harness, sources, _Consumer(object(), 73))
    service.start()
    sources[0].opened = True
    service.shared_owner._submit = lambda *_args: (_ for _ in ()).throw(RuntimeError("shut down"))
    service.stop()
    assert sources[0].closed == 1
