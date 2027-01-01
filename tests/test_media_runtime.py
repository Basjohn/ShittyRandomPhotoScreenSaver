from __future__ import annotations

from dataclasses import dataclass, replace
import gc
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest
from PySide6.QtCore import QThread
from PySide6.QtGui import QImage

from core.media.media_controller import (
    MediaCommandResult,
    MediaPlaybackState,
    MediaTrackInfo,
    media_track_identity,
)
from core.threading.manager import ThreadManager
from widgets import media_runtime
from widgets.media_runtime import (
    MediaPlaybackLease,
    MediaRuntimeService,
    _SharedMediaRuntimeOwner,
    reset_shared_media_runtime_for_tests,
    shared_media_owner_count,
    wake_media_from_idle,
)


def test_registry_import_is_media_implementation_dormant_in_fresh_process() -> None:
    probe = r"""
import json
import sys
import rendering.widget_runtime_services  # noqa: F401

forbidden = {
    "widgets.media_runtime",
    "widgets.media_widget",
    "widgets.media.display_update",
    "core.media.media_controller",
}
print(json.dumps(sorted(forbidden & set(sys.modules))))
"""
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=Path.cwd(),
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1]) == []


@dataclass
class _TaskResult:
    success: bool
    result: Any = None


class _Timer:
    def __init__(self, interval: int, callback) -> None:
        self.interval = int(interval)
        self.callback = callback
        self.active = True
        self.stop_calls = 0
        self.delete_calls = 0

    def isActive(self) -> bool:
        return self.active

    def thread(self):
        # OverlayTimerHandle expects the ThreadManager timer surface to expose
        # Qt ownership. Keep the fake on the current test thread so stop() is
        # immediate rather than queued through QMetaObject.
        return QThread.currentThread()

    def setInterval(self, interval: int) -> None:
        self.interval = int(interval)

    def start(self) -> None:
        self.active = True

    def stop(self) -> None:
        self.stop_calls += 1
        self.active = False

    def deleteLater(self) -> None:
        self.delete_calls += 1


class _ThreadManager:
    def __init__(self) -> None:
        self.jobs: list[tuple[Any, Any, dict[str, Any]]] = []
        self.timers: list[_Timer] = []

    def schedule_recurring(self, interval, callback, **_kwargs):
        timer = _Timer(interval, callback)
        self.timers.append(timer)
        return timer

    def submit_io_task(self, worker, callback=None, **kwargs) -> None:
        self.jobs.append((worker, callback, dict(kwargs)))

    def complete(self, index: int = 0, *, success: bool = True) -> Any:
        worker, callback, _kwargs = self.jobs.pop(index)
        result = worker() if success else None
        if callback is not None:
            callback(_TaskResult(success=success, result=result))
        return result


class _Controller:
    def __init__(
        self,
        *,
        info: MediaTrackInfo | None,
        selected_provider: str | None,
    ) -> None:
        self.info = info
        self.selected_provider = selected_provider
        self.thread_manager = None
        self.query_calls: list[tuple[str, ...]] = []
        self.reuse_identities: list[tuple | None] = []
        self.artwork_asked: list[bool] = []
        self.thumbnail_reads = 0
        self.play_pause_calls = 0
        self.play_pause_states: list[MediaPlaybackState | None] = []
        self.next_calls = 0
        self.previous_calls = 0
        self.seek_calls: list[float] = []
        self.retire_calls = 0
        self.command_result_handler = None
        # Event observation surface.
        self.event_on_dirty = None
        self.event_on_established = None
        self.observation_started = 0
        self.observation_stopped = 0
        self.observation_active = False
        self.supports_observation = True

    def supports_event_observation(self) -> bool:
        return self.supports_observation

    def start_event_observation(self, on_dirty, on_established=None) -> bool:
        if not self.supports_observation:
            return False
        self.event_on_dirty = on_dirty
        self.event_on_established = on_established
        self.observation_started += 1
        self.observation_active = True
        if on_established is not None:
            on_established(True, "session")
        return True

    def stop_event_observation(self) -> None:
        self.observation_stopped += 1
        self.observation_active = False
        self.event_on_dirty = None
        self.event_on_established = None

    def is_event_observation_active(self) -> bool:
        return self.observation_active

    def fire_dirty(self, reason: str) -> None:
        cb = self.event_on_dirty
        assert cb is not None, "native observation is not started"
        cb(reason)

    def set_thread_manager(self, thread_manager) -> None:
        self.thread_manager = thread_manager

    def set_command_result_handler(self, handler) -> None:
        self.command_result_handler = handler

    def retire(self) -> None:
        self.retire_calls += 1

    def get_current_track_from_io_worker(self, fallback_providers=(), *, reuse_artwork_identity=None,
                                         read_artwork=True):
        self.query_calls.append(tuple(fallback_providers))
        self.reuse_identities.append(reuse_artwork_identity)
        self.artwork_asked.append(read_artwork)
        selected = self.selected_provider
        if selected is None and self.info is not None:
            selected = "spotify"
        info = self.info
        # Mirror the WinRT controller: a matching identity skips the thumbnail.
        if info is not None and (
            not read_artwork
            or (reuse_artwork_identity is not None and media_track_identity(info) == reuse_artwork_identity)
        ):
            return selected, replace(info, artwork=None)
        if info is not None and info.artwork is not None:
            self.thumbnail_reads += 1
        return selected, info

    def get_current_track(self):
        raise AssertionError("shared owner must use its existing I/O worker")

    def play_pause(self, desired_state=None) -> bool:
        self.play_pause_calls += 1
        self.play_pause_states.append(desired_state)
        return True

    def next(self) -> bool:
        self.next_calls += 1
        return True

    def previous(self) -> bool:
        self.previous_calls += 1
        return True

    def seek_fraction(self, fraction: float) -> bool:
        self.seek_calls.append(float(fraction))
        return True

    def complete_command(
        self,
        action: str,
        *,
        succeeded: bool,
        operation: str | None = None,
    ) -> None:
        assert self.command_result_handler is not None
        self.command_result_handler(
            MediaCommandResult(
                action=action,
                operation=operation or action,
                succeeded=succeeded,
                provider_result=succeeded,
            )
        )


class _ControllerFactory:
    def __init__(self, infos: dict[str, MediaTrackInfo | None]) -> None:
        self.infos = infos
        self.selected_providers: dict[str, str | None] = {}
        self.controllers: list[tuple[str, _Controller]] = []

    def __call__(self, *, thread_manager, app_filter):
        provider = str(app_filter)
        controller = _Controller(
            info=self.infos.get(provider),
            selected_provider=self.selected_providers.get(provider, provider),
        )
        controller.set_thread_manager(thread_manager)
        self.controllers.append((provider, controller))
        return controller


class _Consumer:
    def __init__(self, thread_manager, generation: int = 41) -> None:
        self._thread_manager = thread_manager
        self._runtime_generation = generation
        self.alive = True
        self.snapshots = []
        self.provider_changes = []
        self.volume_targets = []

    def is_media_consumer_alive(self) -> bool:
        return self.alive

    def on_media_runtime_snapshot(self, snapshot) -> None:
        self.snapshots.append(snapshot)

    def on_media_runtime_provider_changed(self, old_provider, provider) -> None:
        self.provider_changes.append((old_provider, provider))

    def on_media_runtime_volume_target(self, provider, source_id) -> None:
        self.volume_targets.append((provider, source_id))


def _track(
    state: MediaPlaybackState = MediaPlaybackState.PLAYING,
    *,
    title: str = "Track",
    artwork: bytes | None = None,
    source_id: str = "Spotify.exe",
) -> MediaTrackInfo:
    return MediaTrackInfo(
        title=title,
        artist="Artist",
        album="Album",
        state=state,
        can_play_pause=True,
        can_next=True,
        can_previous=True,
        can_seek=True,
        artwork=artwork,
        source_app_user_model_id=source_id,
        position_ms=1200,
        duration_ms=9000,
    )


def _lease(
    consumer: _Consumer,
    factory: _ControllerFactory,
    *,
    provider: str = "spotify",
) -> MediaRuntimeService:
    service = MediaRuntimeService(
        provider=provider,
        controller_factory=factory,
    )
    service.set_thread_manager(consumer._thread_manager)
    service.attach_consumer(consumer)
    return service


@pytest.fixture(autouse=True)
def _isolated_shared_owner(monkeypatch):
    reset_shared_media_runtime_for_tests()
    confirmations = []
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback: callback()),
    )
    monkeypatch.setattr(
        ThreadManager,
        "single_shot",
        staticmethod(lambda delay_ms, callback, *_args, **_kwargs: confirmations.append((delay_ms, callback))),
    )
    yield confirmations
    reset_shared_media_runtime_for_tests()


def test_two_display_leases_share_one_controller_poll_and_query() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    first_consumer = _Consumer(tm)
    second_consumer = _Consumer(tm)
    first = _lease(first_consumer, factory)
    second = _lease(second_consumer, factory)

    assert first.shared_owner is second.shared_owner
    assert shared_media_owner_count() == 1
    assert first.start() is True
    assert second.start() is True

    owner = first.shared_owner
    assert owner is not None
    assert owner.active_consumer_count() == 2
    assert len(factory.controllers) == 1
    assert len(tm.timers) == 1
    assert len(tm.jobs) == 1
    assert tm.jobs[0][2]["task_id"].startswith("media_runtime_query_")

    tm.complete()
    assert [snapshot.info.title for snapshot in first_consumer.snapshots] == ["Track"]
    assert [snapshot.info.title for snapshot in second_consumer.snapshots] == ["Track"]


def test_healthy_event_runtime_arms_only_a_slow_reconcile_watchdog() -> None:
    """The retired 1000/2000/2500 ms active poll cadence must not exist.

    Under event-driven observation the only timer is the deep-idle-scale
    reconcile/liveness watchdog, and it never retunes to a fast poll stage when
    successful queries land (the pre-migration behaviour this replaces).
    """

    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]

    # Exactly one timer, at the deep-idle reconcile interval — never 1000/2000.
    assert len(tm.timers) == 1
    assert tm.timers[0].interval == owner._RECONCILE_INTERVAL_MS
    assert tm.timers[0].interval >= 30000
    assert controller.observation_started == 1
    assert owner.event_observation_active is True

    # Repeated successful queries must not create or retune any fast poll timer.
    tm.complete()
    assert service.refresh(bust_cache=True) is True
    tm.complete()
    assert len(tm.timers) == 1
    assert tm.timers[0].interval == owner._RECONCILE_INTERVAL_MS


def test_two_leases_start_event_observation_exactly_once() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    first_consumer = _Consumer(tm)
    second_consumer = _Consumer(tm)
    first = _lease(first_consumer, factory)
    second = _lease(second_consumer, factory)

    assert first.start() is True
    assert second.start() is True
    owner = first.shared_owner
    assert owner is not None
    assert len(factory.controllers) == 1
    controller = factory.controllers[0][1]
    # One shared owner => observation established once, not per lease.
    assert controller.observation_started == 1
    assert len(tm.timers) == 1


def test_dirty_edge_triggers_one_shared_refresh_and_reason_is_counted() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="Live")})
    first_consumer = _Consumer(tm)
    second_consumer = _Consumer(tm)
    first = _lease(first_consumer, factory)
    second = _lease(second_consumer, factory)
    first.start()
    second.start()
    owner = first.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    tm.complete()  # activation refresh
    first_consumer.snapshots.clear()
    second_consumer.snapshots.clear()

    controller.fire_dirty("playback")
    # Exactly one shared refresh job — no per-display fan-out.
    assert len(tm.jobs) == 1
    tm.complete()
    assert [s.info.title for s in first_consumer.snapshots] == ["Live"]
    assert [s.info.title for s in second_consumer.snapshots] == ["Live"]
    telemetry = owner.event_telemetry()
    assert telemetry["events"]["playback"] == 1
    assert telemetry["refreshes"]["event"] >= 1


def test_idle_activity_cannot_manufacture_refresh_only_real_events_do() -> None:
    """Idle application time must not manufacture a media_refresh submission.

    Soak evidence (2026-09-04, ``logs/evidence_chest/09_04_soak``): Media refresh
    submissions stayed completely flat across ~7 h of idle single-display runtime
    and resumed only on real later activity. This falsifies any hidden poll or
    generic-activity path that could turn idle into a refresh, while proving a
    real native dirty edge still triggers exactly one shared refresh. No timers
    or cadence exist here beyond the single bounded reconcile watchdog.
    """
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="Live")})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    assert service.start() is True
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]

    # Settle the one-time activation query so the runtime is quiescent.
    tm.complete()
    consumer.snapshots.clear()

    # No native dirty edge has fired: event-sourced refreshes are zero and the
    # work queue is empty.
    assert owner.event_telemetry()["refreshes"].get("event", 0) == 0
    assert len(tm.jobs) == 0

    # Idle application activity (time passing, repeated telemetry reads) must not
    # enqueue a refresh or arm any cadence beyond the single reconcile watchdog.
    for _ in range(5):
        owner.event_telemetry()
        assert len(tm.jobs) == 0
    assert len(tm.timers) == 1
    assert tm.timers[0].interval == owner._RECONCILE_INTERVAL_MS
    assert owner.event_telemetry()["refreshes"].get("event", 0) == 0

    # A real native media event still triggers exactly one shared refresh.
    controller.fire_dirty("playback")
    assert len(tm.jobs) == 1
    tm.complete()
    assert owner.event_telemetry()["refreshes"]["event"] >= 1
    assert [snapshot.info.title for snapshot in consumer.snapshots] == ["Live"]


def test_event_storm_coalesces_to_one_inflight_and_one_pending() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    tm.complete()  # activation refresh settles

    # First edge launches one refresh (now in flight).
    controller.fire_dirty("playback")
    assert owner.refresh_in_flight is True
    assert len(tm.jobs) == 1

    # A storm while one refresh is in flight collapses to a single pending edge.
    for _ in range(10):
        controller.fire_dirty("media_properties")
    assert len(tm.jobs) == 1
    assert owner._event_refresh_pending is True
    assert owner.event_telemetry()["coalesced"] >= 9

    # Completing the in-flight refresh launches exactly one more (the pending).
    tm.complete()
    assert len(tm.jobs) == 1
    assert owner._event_refresh_pending is False
    tm.complete()
    assert len(tm.jobs) == 0


def test_chatty_timeline_edges_are_bounded_by_the_coalescing_floor(
    _isolated_shared_owner, monkeypatch
) -> None:
    confirmations = _isolated_shared_owner
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    tm.complete()  # activation settles; nothing in flight

    clock = [1000.0]
    monkeypatch.setattr(media_runtime.time, "monotonic", lambda: clock[0])

    # First timeline edge refreshes promptly and stamps the timeline clock.
    controller.fire_dirty("timeline")
    assert len(tm.jobs) == 1
    tm.complete()
    assert len(tm.jobs) == 0

    # A second timeline edge within the floor must NOT spin a second query; it
    # is deferred to one event-armed single-shot flush (never a poll cadence).
    clock[0] += 0.2  # 200 ms < the 1000 ms floor
    before = len(confirmations)
    controller.fire_dirty("timeline")
    assert len(tm.jobs) == 0
    assert len(confirmations) == before + 1
    delay_ms, flush = confirmations[-1]
    assert 0 < delay_ms <= owner._TIMELINE_COALESCE_MS

    # Firing the flush at the boundary launches exactly one refresh.
    clock[0] += delay_ms / 1000.0
    flush()
    assert len(tm.jobs) == 1


def test_stale_generation_dirty_edge_is_rejected_after_stop() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    captured_on_dirty = controller.event_on_dirty
    tm.complete()

    # A stop bumps the owner generation and detaches observation.
    service.stop()
    assert controller.observation_stopped >= 1
    jobs_before = len(tm.jobs)
    # A late native callback captured before stop must not publish or query.
    if captured_on_dirty is not None:
        captured_on_dirty("timeline")
    assert len(tm.jobs) == jobs_before


def test_routine_success_does_not_reopen_activation_grace(monkeypatch) -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    owner = service.shared_owner
    assert owner is not None
    owner._activation_time = 123.0
    monkeypatch.setattr(media_runtime.time, "monotonic", lambda: 500.0)

    owner._accept_info(_track())
    assert owner._activation_time == 123.0

    owner._consecutive_none_count = 1
    owner._accept_info(_track())
    assert owner._activation_time == 500.0


def test_activation_failure_rolls_back_owner_and_lease_for_retry() -> None:
    class _FailingTimerManager(_ThreadManager):
        fail_timer = True

        def schedule_recurring(self, interval, callback, **kwargs):
            if self.fail_timer:
                raise RuntimeError("timer setup failed")
            return super().schedule_recurring(interval, callback, **kwargs)

    tm = _FailingTimerManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    owner = service.shared_owner
    assert owner is not None

    assert service.start() is False
    assert service.is_running() is False
    assert owner.is_running() is False
    assert owner.active_consumer_count() == 0
    assert owner.reconcile_timer_handle is None

    tm.fail_timer = False
    assert service.start() is True
    assert service.is_running() is True
    assert owner.active_consumer_count() == 1
    assert len(factory.controllers) == 1
    assert len(tm.timers) == 1
    assert len(tm.jobs) == 1


def test_lease_start_rolls_back_if_owner_activation_raises(monkeypatch) -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    owner = service.shared_owner
    assert owner is not None
    monkeypatch.setattr(owner, "activate", lambda _lease: (_ for _ in ()).throw(RuntimeError("boom")))

    assert service.start() is False
    assert service.is_running() is False


def test_first_and_last_consumer_lifetime_preserves_remaining_display() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    first_consumer = _Consumer(tm)
    second_consumer = _Consumer(tm)
    first = _lease(first_consumer, factory)
    second = _lease(second_consumer, factory)
    first.start()
    second.start()
    owner = first.shared_owner
    assert owner is not None

    first.retire()
    assert owner.is_running() is True
    assert owner.active_consumer_count() == 1
    assert owner.attached_consumer_count() == 1
    tm.complete()
    assert first_consumer.snapshots == []
    assert len(second_consumer.snapshots) == 1
    assert tm.timers[0].active is True

    second.stop()
    assert owner.is_running() is False
    assert tm.timers[0].active is False
    second.retire()
    assert owner.is_retired() is True
    assert shared_media_owner_count() == 0
    assert factory.controllers[0][1].retire_calls == 1


def test_one_source_decode_is_replayed_to_all_presenters(monkeypatch, qt_app) -> None:
    tm = _ThreadManager()
    payload = b"one-artwork-payload"
    factory = _ControllerFactory({"spotify": _track(artwork=payload)})
    consumers = [_Consumer(tm), _Consumer(tm)]
    services = [_lease(consumer, factory) for consumer in consumers]
    decoded = QImage(32, 24, QImage.Format.Format_ARGB32)
    decode_calls = []
    monkeypatch.setattr(
        media_runtime,
        "decode_media_artwork",
        lambda candidate: decode_calls.append(candidate) or decoded,
    )

    services[0].start()
    services[1].start()
    tm.complete()
    assert decode_calls == [payload]
    assert consumers[0].snapshots[-1].artwork.image is decoded
    assert consumers[1].snapshots[-1].artwork.image is decoded

    third_consumer = _Consumer(tm)
    third = _lease(third_consumer, factory)
    third.start()
    assert third_consumer.snapshots[-1].artwork.image is decoded
    assert len(tm.jobs) == 0

    assert services[0].refresh(bust_cache=True) is True
    tm.complete()
    assert decode_calls == [payload]


def test_artwork_decode_runs_in_io_job_and_delivery_crosses_ui_boundary(
    monkeypatch,
) -> None:
    tm = _ThreadManager()
    payload = b"thread-boundary-artwork"
    factory = _ControllerFactory({"spotify": _track(artwork=payload)})
    callback_threads = []

    class _ThreadRecordingConsumer(_Consumer):
        def on_media_runtime_snapshot(self, snapshot) -> None:
            callback_threads.append(threading.get_ident())
            super().on_media_runtime_snapshot(snapshot)

    consumer = _ThreadRecordingConsumer(tm)
    service = _lease(consumer, factory)
    decode_threads = []
    ui_callbacks = []
    image = QImage(16, 12, QImage.Format.Format_ARGB32)
    monkeypatch.setattr(
        media_runtime,
        "decode_media_artwork",
        lambda candidate: decode_threads.append(threading.get_ident()) or image,
    )
    monkeypatch.setattr(
        ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback: ui_callbacks.append(callback)),
    )

    service.start()
    # Activation also hops the (no-op here) observation-established callback to
    # the UI thread; this test measures only the artwork snapshot delivery, so
    # drain that unrelated hop first.
    ui_callbacks.clear()
    worker, callback, _kwargs = tm.jobs.pop()

    def _run_worker() -> None:
        callback(_TaskResult(success=True, result=worker()))

    thread = threading.Thread(target=_run_worker)
    thread.start()
    thread.join()

    assert decode_threads and decode_threads[0] != threading.get_ident()
    assert consumer.snapshots == []
    assert len(ui_callbacks) == 1
    ui_callbacks.pop()()
    assert callback_threads == [threading.get_ident()]
    assert consumer.snapshots[-1].artwork.image is image


def test_inflight_query_is_coalesced_and_stale_stop_restart_result_is_rejected() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="Fresh")})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    assert service.refresh(bust_cache=True) is False
    wake_media_from_idle()
    assert len(tm.jobs) == 1

    service.stop()
    service.start()
    assert len(tm.jobs) == 2
    tm.complete(0)
    assert consumer.snapshots == []
    owner = service.shared_owner
    assert owner is not None and owner.refresh_in_flight is True

    tm.complete(0)
    assert [snapshot.info.title for snapshot in consumer.snapshots] == ["Fresh"]
    assert owner.refresh_in_flight is False


def test_stop_restart_waits_for_fresh_snapshot_instead_of_replaying_old_state() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="Accepted before stop")})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    tm.complete()
    controller = factory.controllers[0][1]
    consumer.snapshots.clear()

    service.stop()
    controller.info = _track(title="Fresh after restart")
    assert service.start() is True

    assert consumer.snapshots == []
    assert len(tm.jobs) == 1
    tm.complete()
    assert [snapshot.info.title for snapshot in consumer.snapshots] == [
        "Fresh after restart"
    ]


def test_missing_session_retains_accepted_snapshot_without_idle_poll() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="Retained")})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    tm.complete()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    controller.info = None
    owner._activation_time = time.monotonic() - 10.0
    consumer.snapshots.clear()

    assert service.refresh(bust_cache=True) is True
    tm.complete()

    retained = consumer.snapshots[-1].info
    assert retained is not None
    assert retained.title == "Retained"
    assert retained.state is MediaPlaybackState.PAUSED
    # A missing session must NOT spin up any idle poll cadence: the only timer
    # remains the deep-idle reconcile watchdog at its fixed interval.
    assert len(tm.timers) == 1
    assert tm.timers[0].interval == owner._RECONCILE_INTERVAL_MS


def test_provider_generation_rejects_old_result_and_retires_old_controller() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory(
        {
            "spotify": _track(title="Old"),
            "musicbee": _track(title="New", source_id="MusicBee.exe"),
        }
    )
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    old_controller = factory.controllers[0][1]

    assert service.set_provider_runtime("musicbee") is True
    assert old_controller.retire_calls == 1
    assert len(factory.controllers) == 2
    assert len(tm.jobs) == 2
    tm.complete(0)
    assert consumer.snapshots == []
    tm.complete(0)
    assert consumer.snapshots[-1].provider == "musicbee"
    assert consumer.snapshots[-1].info.title == "New"


def test_retired_last_lease_rejects_late_query_and_drops_shared_owner() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="Too Late")})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    assert len(tm.jobs) == 1

    service.retire()
    assert owner.is_retired() is True
    assert shared_media_owner_count() == 0
    tm.complete()

    assert consumer.snapshots == []
    assert factory.controllers[0][1].retire_calls == 1


def test_optimistic_playback_epoch_is_shared_and_pins_contradictory_result(
    _isolated_shared_owner,
) -> None:
    confirmations = _isolated_shared_owner
    tm = _ThreadManager()
    controller_info = _track(MediaPlaybackState.PLAYING)
    factory = _ControllerFactory({"spotify": controller_info})
    first_consumer = _Consumer(tm)
    second_consumer = _Consumer(tm)
    first = _lease(first_consumer, factory)
    second = _lease(second_consumer, factory)
    first.start()
    second.start()
    tm.complete()
    first_consumer.snapshots.clear()
    second_consumer.snapshots.clear()

    assert first.play_pause() is True
    owner = first.shared_owner
    assert owner is not None
    assert owner.playback_epoch == 1
    assert owner.expected_playback_state == MediaPlaybackState.PAUSED
    assert [s.info.state for s in first_consumer.snapshots] == [MediaPlaybackState.PAUSED]
    assert [s.info.state for s in second_consumer.snapshots] == [MediaPlaybackState.PAUSED]
    assert factory.controllers[0][1].play_pause_calls == 1
    assert factory.controllers[0][1].play_pause_states == [
        MediaPlaybackState.PAUSED
    ]
    assert confirmations[0][0] == 300

    first_consumer.snapshots.clear()
    second_consumer.snapshots.clear()
    assert first.refresh(bust_cache=True) is True
    tm.complete()
    assert first_consumer.snapshots[-1].info.state == MediaPlaybackState.PAUSED
    assert owner.expected_playback_state == MediaPlaybackState.PAUSED

    owner._playback_confirmation_deadline_monotonic = time.monotonic() - 1.0
    assert first.refresh(bust_cache=True) is True
    tm.complete()
    assert first_consumer.snapshots[-1].info.state == MediaPlaybackState.PLAYING
    assert second_consumer.snapshots[-1].info.state == MediaPlaybackState.PLAYING
    assert owner.expected_playback_state is None


def test_duplicate_play_pause_edge_in_same_input_burst_is_coalesced(
    _isolated_shared_owner,
) -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(MediaPlaybackState.PAUSED)})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    tm.complete()

    controller = factory.controllers[0][1]
    assert service.play_pause() is True
    assert controller.play_pause_calls == 1
    assert controller.play_pause_states == [MediaPlaybackState.PLAYING]

    # One physical tap must not become a second provider toggle merely because
    # the first async command completed quickly enough for another semantic edge
    # to reach the shared owner in the same native input burst.
    assert service.play_pause() is True
    assert controller.play_pause_calls == 1
    assert consumer.snapshots[-1].info.state == MediaPlaybackState.PLAYING

    owner = service.shared_owner
    owner._last_play_pause_edge_monotonic -= (
        owner._PLAY_PAUSE_DUPLICATE_EDGE_WINDOW_SEC + 0.01
    )
    assert service.play_pause() is True
    assert controller.play_pause_calls == 2
    assert controller.play_pause_states[-1] == MediaPlaybackState.PAUSED


def test_seek_routes_clamped_fraction_without_optimistic_timeline_authority() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    tm.complete()
    accepted_position = consumer.snapshots[-1].info.position_ms

    assert service.seek_fraction(1.5) is True
    assert factory.controllers[0][1].seek_calls == [1.0]
    assert consumer.snapshots[-1].info.position_ms == accepted_position
    assert service.refresh(bust_cache=True) is True
    assert len(tm.jobs) == 1
    factory.controllers[0][1].complete_command("seek", succeeded=True)
    assert len(tm.jobs) == 1
    assert service.shared_owner._command_refresh_pending is True
    tm.complete()
    assert len(tm.jobs) == 1
    assert service.shared_owner._command_refresh_pending is False
    assert service.seek_fraction(float("nan")) is False
    assert factory.controllers[0][1].seek_calls == [1.0]

    service.shared_owner._current_info = replace(
        service.shared_owner._current_info,
        can_seek=False,
    )
    assert service.seek_fraction(0.25) is False
    assert factory.controllers[0][1].seek_calls == [1.0]


def test_rejected_play_pause_completion_clears_optimism_and_reconciles() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(MediaPlaybackState.PLAYING)})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    tm.complete()

    assert service.play_pause() is True
    owner = service.shared_owner
    controller = factory.controllers[0][1]
    assert owner.expected_playback_state == MediaPlaybackState.PAUSED
    assert consumer.snapshots[-1].info.state == MediaPlaybackState.PAUSED
    assert len(tm.jobs) == 0

    controller.complete_command(
        "play_pause",
        succeeded=False,
        operation="pause",
    )

    assert owner.expected_playback_state is None
    assert len(tm.jobs) == 1
    tm.complete()
    assert consumer.snapshots[-1].info.state == MediaPlaybackState.PLAYING


def test_failover_tells_every_display_and_syncs_its_volume_target() -> None:
    tm = _ThreadManager()
    accepted = _track(title="Browser", source_id="firefox.exe")
    factory = _ControllerFactory(
        {"spotify": accepted, "spotify_browser": accepted}
    )
    factory.selected_providers["spotify"] = "spotify_browser"
    consumers = [_Consumer(tm), _Consumer(tm)]
    services = [_lease(consumer, factory) for consumer in consumers]
    services[0].start()
    services[1].start()

    tm.complete()

    assert all(consumer.provider_changes == [("spotify", "spotify_browser")] for consumer in consumers)
    assert all(
        consumer.volume_targets == [("spotify_browser", "firefox.exe")]
        for consumer in consumers
    )
    assert all(consumer.snapshots[-1].provider == "spotify_browser" for consumer in consumers)


class _Visualizer:
    """What the playback lease asks of the Visualizer's owner."""

    def __init__(self, thread_manager, generation: int = 41) -> None:
        self._thread_manager = thread_manager
        self._runtime_generation = generation
        self.alive = True
        self.heard: list[bool] = []

    def is_media_consumer_alive(self) -> bool:
        return self.alive

    def set_playing(self, playing: bool, *, observed_ts: float) -> None:
        assert observed_ts > 0.0
        self.heard.append(playing)


def _playback(visualizer: _Visualizer, factory: _ControllerFactory) -> MediaPlaybackLease:
    lease = MediaPlaybackLease(provider="spotify", controller_factory=factory)
    lease.attach_consumer(visualizer)
    return lease


def test_the_visualizer_hears_the_state_itself_and_only_playing_is_playing() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": None})
    visualizer = _Visualizer(tm)
    lease = _playback(visualizer, factory)
    assert lease.start() is True                        # no card: the lease alone keeps the runtime
    player = factory.controllers[0][1]
    tm.complete()
    assert visualizer.heard == [False]                  # no session
    for state in MediaPlaybackState:
        visualizer.heard.clear()
        player.info = _track(state)
        assert lease.shared_owner.refresh(bust_cache=True) is True
        tm.complete()
        assert visualizer.heard == [state is MediaPlaybackState.PLAYING]

    visualizer.alive = False                            # on its way out
    visualizer.heard.clear()
    lease.shared_owner.refresh(bust_cache=True)
    tm.complete()
    assert visualizer.heard == []
    lease.retire()
    assert shared_media_owner_count() == 0


def test_a_failed_delivery_names_the_visualizer(caplog) -> None:
    tm = _ThreadManager()
    visualizer = _Visualizer(tm)
    lease = _playback(visualizer, _ControllerFactory({"spotify": _track()}))
    visualizer.set_playing = lambda *_args, **_when: 1 / 0
    assert lease.start()
    tm.complete()
    (record,) = [record for record in caplog.records if record.levelname == "ERROR"]
    assert "Visualizer" in record.getMessage() and "card" not in record.getMessage()


def test_a_new_player_is_silent_until_it_says_otherwise() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(), "musicbee": _track()})
    visualizer, card = _Visualizer(tm), _Consumer(tm)
    lease, service = _playback(visualizer, factory), _lease(card, factory)
    assert service.start() and lease.start()                # as the displays do it: the cards first
    tm.complete()
    assert visualizer.heard == [True]
    assert service.set_provider_runtime("musicbee") is True
    assert visualizer.heard == [True, False]
    tm.complete()
    assert visualizer.heard == [True, False, True]


def test_the_visualizer_is_told_of_a_failover_before_every_card() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    factory.selected_providers["spotify"] = "spotify_browser"
    order: list[object] = []
    cards = [_Consumer(tm) for _ in range(4)]
    services = [_lease(card, factory) for card in cards]
    visualizer = _Visualizer(tm)
    lease = _playback(visualizer, factory)
    for each in (*services, lease):                     # the cards were there first
        assert each.start() is True
    for card in cards:
        card.on_media_runtime_snapshot = lambda _snapshot, card=card: order.append(card)
    visualizer.set_playing = lambda playing, **_when: order.append(playing)
    tm.complete()
    assert order[:2] == [False, True] and set(order[2:]) == set(cards)          # the new player, then what it plays
    assert all(card.provider_changes == [("spotify", "spotify_browser")] for card in cards)


def test_shared_lease_requires_a_real_runtime_scope() -> None:
    service = MediaRuntimeService()
    consumer = _Consumer(None)
    consumer._runtime_generation = None

    with pytest.raises(RuntimeError, match="runtime generation or ThreadManager"):
        service.attach_consumer(consumer)


def test_one_lease_cannot_be_rebound_to_a_second_consumer() -> None:
    tm = _ThreadManager()
    service = MediaRuntimeService()
    first = _Consumer(tm)
    second = _Consumer(tm)
    service.set_thread_manager(tm)
    service.attach_consumer(first)

    with pytest.raises(RuntimeError, match="another consumer"):
        service.attach_consumer(second)


@pytest.fixture
def real_ui_thread(monkeypatch, qt_app):
    """Callbacks go through the real ThreadManager, which throws away what belongs to displays that have gone."""
    monkeypatch.undo()
    return qt_app


def _the_displays_go(generation: int, *cards: MediaRuntimeService) -> None:
    """As ``teardown_display_runtime`` does it: first their callbacks are refused, then their cards end."""
    ThreadManager.cancel_scheduled_single_shots(generation)
    ThreadManager.cancel_queued_ui_callbacks(generation)
    for card in cards:
        card.retire()


def test_the_visualizer_hears_on_while_every_display_is_replaced(real_ui_thread) -> None:
    """Into the player's window and back: the displays and their cards go while a song plays, the Visualizer stays."""
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    visualizer, old, new = _Visualizer(tm, 7101), _Consumer(tm, 7101), _Consumer(tm, 7102)
    lease, card = _playback(visualizer, factory), _lease(old, factory)
    assert card.start() and lease.start()
    tm.complete()
    assert visualizer.heard == [True] and len(old.snapshots) == 1
    owner, player = lease.shared_owner, factory.controllers[0][1]

    player.fire_dirty("playback")                       # asked before the displays go, answered after
    _the_displays_go(7101, card)
    tm.complete()
    player.fire_dirty("media_properties")               # the observation that began under them speaks on
    tm.complete()
    card = _lease(new, factory)
    assert card.start()
    while tm.jobs:
        tm.complete()

    assert card.shared_owner is owner and shared_media_owner_count() == 1
    assert visualizer.heard[1:] and all(visualizer.heard)           # told again, and never that it stopped
    assert new.snapshots[-1].info.title == "Track" and len(old.snapshots) == 1
    assert len(factory.controllers) == 1 and (player.observation_started, player.observation_stopped) == (1, 0)
    card.retire()
    assert owner.is_running()
    lease.retire()
    assert owner.is_retired() and shared_media_owner_count() == 0


def test_a_press_just_before_the_displays_go_is_still_confirmed(real_ui_thread, qtbot, monkeypatch) -> None:
    monkeypatch.setattr(_SharedMediaRuntimeOwner, "_PLAYBACK_CONFIRMATION_REFRESH_DELAY_MS", 1)
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    visualizer = _Visualizer(tm, 7103)
    lease, card = _playback(visualizer, factory), _lease(_Consumer(tm, 7103), factory)
    assert card.start() and lease.start()
    tm.complete()
    assert card.play_pause() and visualizer.heard == [True, False]
    _the_displays_go(7103, card)
    qtbot.waitUntil(lambda: bool(tm.jobs), timeout=2000)            # it asks whether the player did it
    factory.controllers[0][1].info = _track(MediaPlaybackState.PAUSED)
    tm.complete()
    assert lease.shared_owner.expected_playback_state is None and visualizer.heard[-1] is False
    lease.retire()


class _Lanes(_ThreadManager):
    """Lanes whose last question hangs: their names stay taken, as in the real registry."""

    def __init__(self) -> None:
        super().__init__()
        self.names: list[str] = []
        self.asked = 0

    def create_affinity_lane(self, *, lane_id: str, **_kwargs):
        if lane_id in self.names:
            raise RuntimeError(f"Affinity lane {lane_id} is already registered")
        self.names.append(lane_id)

        def submit(_work) -> bool:
            self.asked += 1
            return True

        return SimpleNamespace(is_stopped=False, submit=submit, stop=lambda **_kwargs: True)


def test_a_new_owner_hears_while_the_lanes_of_those_before_it_still_hang(_isolated_shared_owner) -> None:
    """Python gives a new owner the address of one that has gone; a lane named after it was refused as taken."""
    tm = _Lanes()
    for turn in range(1, 21):
        lease = _lease(_Consumer(tm, turn), _ControllerFactory({"spotify": _track()}))
        assert lease.start()
        assert tm.asked == turn
        lease.retire()
        del lease
        for kept in (tm.timers, tm.jobs, _isolated_shared_owner):       # nothing of the test's own holds the old owner
            kept.clear()
        gc.collect()
    assert len(set(tm.names)) == 20


def test_a_controllers_lane_is_never_named_like_one_that_has_gone() -> None:
    from core.media.media_controller import BaseMediaController

    names = {BaseMediaController()._task_owner_id for _ in range(20)}
    assert len(names) == 20


def test_a_card_that_joins_with_the_stored_player_leaves_a_failover_alone() -> None:
    """Nothing but a card's own new choice changes the player that runs (``set_provider_runtime``)."""
    tm = _ThreadManager()
    browser = _track(title="Browser", source_id="firefox.exe")
    factory = _ControllerFactory({"spotify": browser, "spotify_browser": browser, "musicbee": _track(title="Bee")})
    factory.selected_providers["spotify"] = "spotify_browser"
    first = _lease(_Consumer(tm, 7104), factory)
    assert first.start()
    tm.complete()
    assert first.provider == "spotify_browser"
    joins = _lease(_Consumer(tm, 7105), factory, provider="spotify")
    assert joins.start() and joins.provider == first.provider == "spotify_browser"
    assert joins.set_provider_runtime("musicbee") and first.provider == "musicbee"


def test_command_result_and_native_event_share_one_coalescing_owner() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(MediaPlaybackState.PLAYING)})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    tm.complete()

    # A command result while a refresh is in flight sets the command-pending
    # edge; a native event arriving in the same window collapses into the same
    # single-in-flight coalescing owner rather than fanning out a second query.
    assert service.refresh(bust_cache=True) is True
    assert owner.refresh_in_flight is True
    controller.complete_command("play_pause", succeeded=True, operation="toggle_play_pause")
    controller.fire_dirty("playback")
    assert owner._command_refresh_pending is True
    assert len(tm.jobs) == 1  # still just the in-flight refresh

    tm.complete()
    # Exactly one follow-up refresh launches for the pending edge (command wins).
    assert len(tm.jobs) == 1
    sources = owner.event_telemetry()["refreshes"]
    assert sources.get("command", 0) >= 1


def test_reconcile_watchdog_flags_missed_event_on_untracked_change() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="First")})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    tm.complete()  # accept "First"
    assert owner.event_telemetry()["missed"] == 0

    # The track changed but (hypothetically) no native event delivered it: the
    # reconcile heartbeat discovers the non-position change and flags it.
    controller.info = _track(title="Second changed without event")
    owner._reconcile()
    tm.complete()
    telemetry = owner.event_telemetry()
    assert telemetry["missed"] == 1
    assert telemetry["refreshes"].get("reconcile", 0) >= 1

    # A pure position advance on the same track is NOT counted as a missed event.
    controller.info = replace(
        _track(title="Second changed without event"),
        position_ms=5000,
    )
    owner._reconcile()
    tm.complete()
    assert owner.event_telemetry()["missed"] == 1


def test_unsupported_observation_is_degraded_and_never_fast_polls() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    factory.selected_providers["spotify"] = "spotify"
    consumer = _Consumer(tm)
    service = MediaRuntimeService(
        provider="spotify", controller_factory=factory
    )
    service.set_thread_manager(tm)
    service.attach_consumer(consumer)
    owner = service.shared_owner
    assert owner is not None
    # Force the controller to report no native observation support.
    service.start()
    owner._stop_event_observation()
    controller = factory.controllers[0][1]
    controller.supports_observation = False
    owner._start_event_observation()

    assert owner.event_observation_active is False
    assert owner.event_observation_degraded is True
    # Degraded must NOT reactivate a fast poll: the only timer is the slow
    # reconcile watchdog, still at its deep-idle interval.
    assert len(tm.timers) == 1
    assert tm.timers[0].interval == owner._RECONCILE_INTERVAL_MS


def test_retire_stops_observation_exactly_once_and_blocks_late_publish() -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track()})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    late_dirty = controller.event_on_dirty
    tm.complete()
    consumer.snapshots.clear()

    service.retire()
    assert owner.is_retired() is True
    # Observation detached (owner.stop + controller.retire both request it, but
    # the fake counts each stop_event_observation call).
    assert controller.observation_stopped >= 1
    assert controller.retire_calls == 1

    # A callback captured before retirement cannot publish afterwards.
    if late_dirty is not None:
        late_dirty("media_properties")
    assert consumer.snapshots == []
    assert shared_media_owner_count() == 0


def _artwork_owner(monkeypatch):
    tm = _ThreadManager()
    art = b"\x89PNG" + b"a" * 5000
    factory = _ControllerFactory({"spotify": _track(title="Held", artwork=art)})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    assert owner is not None
    controller = factory.controllers[0][1]
    decodes: list[int] = []
    monkeypatch.setattr(
        media_runtime,
        "decode_media_artwork",
        lambda payload: decodes.append(len(payload or b"")) or None,
    )
    tm.complete()  # activation: full read + one decode
    assert controller.reuse_identities == [None]
    assert controller.thumbnail_reads == 1
    # Keep the lease alive for the caller: the owner only refreshes for live leases.
    consumer.lease = service
    return tm, consumer, owner, controller, art, decodes


def test_timeline_only_edge_reuses_held_artwork_without_thumbnail_read(monkeypatch) -> None:
    """PW-01: position edges keep the refresh but skip the WinRT thumbnail stream."""

    tm, consumer, owner, controller, art, decodes = _artwork_owner(monkeypatch)
    key_before = owner._artwork.key
    consumer.snapshots.clear()

    controller.fire_dirty("timeline")
    assert len(tm.jobs) == 1
    tm.complete()

    assert controller.reuse_identities[-1] == media_track_identity(controller.info)
    assert controller.thumbnail_reads == 1
    assert decodes == [len(art)]
    assert owner._artwork.key == key_before
    assert owner._current_info.artwork == art
    assert consumer.snapshots and consumer.snapshots[-1].artwork.key == key_before
    assert owner.event_telemetry()["artwork_reused"] == 1
    assert owner.event_telemetry()["refreshes"]["event"] == 1


@pytest.mark.parametrize("reason", ["media_properties", "playback"])
def test_non_timeline_edges_always_read_artwork(monkeypatch, reason) -> None:
    tm, _consumer, owner, controller, _art, _decodes = _artwork_owner(monkeypatch)

    controller.fire_dirty(reason)
    tm.complete()

    assert controller.reuse_identities[-1] is None
    assert controller.thumbnail_reads == 2
    assert owner.event_telemetry()["artwork_reused"] == 0


def test_timeline_edge_on_a_new_track_reads_and_accepts_new_artwork(monkeypatch) -> None:
    tm, _consumer, owner, controller, art, decodes = _artwork_owner(monkeypatch)
    new_art = b"\xff\xd8" + b"b" * 7000
    controller.info = _track(title="Next", artwork=new_art)

    controller.fire_dirty("timeline")
    tm.complete()

    assert controller.thumbnail_reads == 2
    assert owner._current_info.artwork == new_art
    assert decodes == [len(art), len(new_art)]
    assert owner.event_telemetry()["artwork_reused"] == 0


def test_timeline_edge_without_held_artwork_keeps_reading(monkeypatch) -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="Lazy", artwork=None)})
    consumer = _Consumer(tm)
    service = _lease(consumer, factory)
    service.start()
    owner = service.shared_owner
    controller = factory.controllers[0][1]
    monkeypatch.setattr(media_runtime, "decode_media_artwork", lambda payload: None)
    tm.complete()

    # The thumbnail is published lazily after the properties edge.
    controller.info = _track(title="Lazy", artwork=b"\x89PNG" + b"c" * 3000)
    controller.fire_dirty("timeline")
    tm.complete()

    assert controller.reuse_identities[-1] is None
    assert owner._current_info.artwork is not None


def _unshown_artwork(monkeypatch):
    """The Visualizer alone, during a song that has a cover."""
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="One", artwork=b"\x89PNG" + b"a" * 5000)})
    visualizer = _Visualizer(tm)
    visualizer.lease = _playback(visualizer, factory)
    decodes: list[int] = []
    monkeypatch.setattr(media_runtime, "decode_media_artwork", lambda payload: decodes.append(len(payload or b"")))
    assert visualizer.lease.start()
    return tm, factory, visualizer, factory.controllers[0][1], decodes


def test_a_cover_nobody_shows_is_neither_read_nor_decoded(monkeypatch) -> None:
    tm, _factory, visualizer, controller, decodes = _unshown_artwork(monkeypatch)
    tm.complete()
    for number, reason in enumerate(("media_properties", "timeline", "playback")):
        controller.info = _track(title=f"Song {number}", artwork=b"\x89PNG" + bytes([number]) * 5000)
        visualizer.lease.shared_owner._last_timeline_refresh_monotonic = 0.0
        controller.fire_dirty(reason)
        tm.complete()
    assert controller.artwork_asked == [False] * 4 and controller.thumbnail_reads == 0 and decodes == []
    assert visualizer.lease.current_snapshot().info.artwork is None
    assert visualizer.heard[-1] is True and tm.jobs == []


def test_a_held_answer_of_the_player_brings_no_cover_either(monkeypatch) -> None:
    """A controller answers from what it holds when the player does not speak in time."""
    tm, _factory, visualizer, controller, decodes = _unshown_artwork(monkeypatch)
    controller.get_current_track_from_io_worker = lambda _fallbacks=(), **_scope: ("spotify", controller.info)
    tm.complete()
    assert visualizer.lease.current_snapshot().info.artwork is None and decodes == []


@pytest.mark.parametrize("while_a_query_runs", [False, True])
def test_the_first_card_that_comes_during_a_song_gets_its_cover_at_once(monkeypatch, while_a_query_runs) -> None:
    tm, factory, _visualizer, controller, decodes = _unshown_artwork(monkeypatch)
    if not while_a_query_runs:
        tm.complete()
    first, second = _Consumer(tm), _Consumer(tm)
    services = [_lease(first, factory)]
    assert services[0].start()
    if while_a_query_runs:
        assert len(tm.jobs) == 1                    # one query at a time
        tm.complete()
    assert len(tm.jobs) == 1                        # no event of the player was needed
    tm.complete()
    assert controller.artwork_asked == [False, True] and decodes == [len(controller.info.artwork)]
    assert first.snapshots[-1].info.artwork == controller.info.artwork
    assert first.snapshots[-1].artwork.key == media_runtime.compute_media_artwork_key(controller.info.artwork)

    services.append(_lease(second, factory))
    assert services[1].start()
    assert tm.jobs == []                            # the second card takes the cover that is there
    assert second.snapshots[-1].info.artwork == controller.info.artwork


def test_a_card_that_comes_while_the_query_finds_another_player_gets_its_cover_at_once(monkeypatch) -> None:
    tm, factory, _visualizer, controller, _decodes = _unshown_artwork(monkeypatch)
    factory.infos["spotify_browser"] = controller.info
    controller.selected_provider = "spotify_browser"
    card = _Consumer(tm)
    service = _lease(card, factory)
    assert service.start()
    tm.complete()
    assert service.provider == "spotify_browser" and card.snapshots[-1].info.artwork is None
    assert len(tm.jobs) == 1                        # no event of the player was needed
    tm.complete()
    assert card.snapshots[-1].info.artwork == controller.info.artwork


def test_a_wake_starts_the_runtime_that_could_not_start_for_the_visualizer_alone(monkeypatch) -> None:
    tm = _ThreadManager()
    factory = _ControllerFactory({"spotify": _track(title="One")})
    visualizer = _Visualizer(tm)
    visualizer.lease = _playback(visualizer, factory)

    def refuse(*_args, **_how):
        raise RuntimeError("timer setup failed")

    with monkeypatch.context() as broken:
        broken.setattr(tm, "schedule_recurring", refuse)
        assert not visualizer.lease.start()
        wake_media_from_idle()
        assert not visualizer.lease.is_running()    # it still cannot, and that is no error
    wake_media_from_idle()
    assert visualizer.lease.is_running()
    tm.complete()
    assert visualizer.heard[-1] is True


def test_when_the_last_card_goes_the_covers_end_and_no_event_counts_as_missed(monkeypatch) -> None:
    tm, factory, visualizer, controller, decodes = _unshown_artwork(monkeypatch)
    card = _Consumer(tm)
    service = _lease(card, factory)
    assert service.start()
    tm.complete()
    tm.complete()
    owner = visualizer.lease.shared_owner
    assert decodes == [len(controller.info.artwork)] and controller.thumbnail_reads == 1

    service.retire()
    owner._reconcile()
    tm.complete()
    assert controller.thumbnail_reads == 1 and owner.current_info().artwork is None
    assert owner.event_telemetry()["missed"] == 0

    again = _lease(card, factory)
    assert again.start()
    tm.complete()                                   # for the cover
    owner._reconcile()
    tm.complete()
    assert controller.thumbnail_reads == 3 and owner.event_telemetry()["missed"] == 0
    controller.info = _track(title="Unannounced", artwork=controller.info.artwork)
    owner._reconcile()
    tm.complete()
    assert owner.event_telemetry()["missed"] == 1            # the watchdog still sees one


def test_a_query_for_the_cover_that_fails_is_not_repeated_by_itself(monkeypatch) -> None:
    tm, factory, _visualizer, _controller, _decodes = _unshown_artwork(monkeypatch)
    tm.complete()
    card = _Consumer(tm)
    service = _lease(card, factory)
    assert service.start()
    tm.complete(success=False)
    assert tm.jobs == []


def test_collapsed_pending_edge_is_full_when_any_non_timeline_edge_joined(monkeypatch) -> None:
    tm, _consumer, owner, controller, _art, _decodes = _artwork_owner(monkeypatch)

    controller.fire_dirty("playback")  # in flight (full)
    controller.fire_dirty("media_properties")  # pending: full
    tm.complete()
    tm.complete()
    assert controller.reuse_identities[-2:] == [None, None]

    controller.fire_dirty("playback")  # in flight (full)
    owner._last_timeline_refresh_monotonic = 0.0
    controller.fire_dirty("timeline")  # pending: timeline only
    tm.complete()
    tm.complete()
    assert controller.reuse_identities[-1] == media_track_identity(controller.info)
