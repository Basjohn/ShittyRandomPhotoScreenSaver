"""Each provider-backed family's cadence under the widget work suspension edge (Current_Plan step 13.5;
``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` section 5), through the family's real runtime service.

For every family the suspension (``ProviderWorkSuspension``, the object each model's cover handler applies) is
driven the way the model drives it, and the family's own fetch or tick is counted:

* suspended: a deadline or timer that was pending when the edge came fetches or ticks nothing, however it is fired;
* resumed: one refresh runs when one fell due while suspended (the family's own activation rule), none when not.

Every test has its control in the same body: the same scenario with the family left unbound (the edge never applied)
fetches or ticks while nobody sees it, so each assertion fails without the binding. The runtime services run on the
doubles their own test files use: no network, no profile, no real ThreadManager.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from rendering.quick.widgets.work_suspension import ProviderWorkSuspension


@dataclass
class _Run:
    """What one scenario counted: ``suspended`` (while the edge was applied) and ``resumed`` (after it lifted)."""

    suspended: int
    resumed: int


class _Handle:
    """A cancellable deadline/timer handle."""

    def __init__(self) -> None:
        self.cancelled = False
        self._active = True

    def cancel(self) -> bool:
        self.cancelled, self._active = True, False
        return True

    def stop(self) -> None:
        self.cancelled, self._active = True, False

    def is_active(self) -> bool:
        return self._active


def _edge(bound: bool, suspension: ProviderWorkSuspension, service: Any, *, suspend: bool) -> None:
    """The model's edge, or nothing at all for the unbound control."""
    if bound:
        suspension.apply(suspend, service, active=True)


# ---------------------------------------------------------------------------------------------------- Weather
def _weather_run(monkeypatch, *, bound: bool, stale_at_resume: bool) -> _Run:
    import widgets.weather_runtime as weather_runtime
    from tests.test_weather_runtime import _service

    shots: list[tuple[int, Any, _Handle]] = []

    def single_shot(delay, callback):
        handle = _Handle()
        shots.append((delay, callback, handle))
        return handle

    monkeypatch.setattr(weather_runtime.ThreadManager, "single_shot", single_shot)
    monkeypatch.setattr(weather_runtime, "create_overlay_timer", lambda *a, **k: _Handle())
    monkeypatch.setattr(weather_runtime, "automatic_service_updates_enabled", lambda: True)
    monkeypatch.setattr("widgets.service_widget_runtime.automatic_service_updates_enabled", lambda: True)
    service, _consumer = _service()
    service.set_thread_manager(object())
    service._cached_data = {"temperature": 1}
    service._cache_time = datetime.now() - timedelta(hours=1)           # stale: the startup refresh is due
    fetches: list[bool] = []
    monkeypatch.setattr(service, "fetch_weather", lambda: fetches.append(True))
    suspension = ProviderWorkSuspension("Test")
    assert service.start() is True
    assert len(shots) == 1 and shots[0][0] == 30_000                    # the startup-refresh deadline

    _edge(bound, suspension, service, suspend=True)
    for _delay, callback, _handle in list(shots):
        callback()                                                      # the pending startup deadline fires
    service._on_periodic_refresh_timeout()                              # and so does the periodic tick
    suspended = len(fetches)
    if bound:
        assert shots[0][2].cancelled                                    # cancelled, not only fenced
    fetches.clear()

    if not stale_at_resume:
        service._cache_time = datetime.now()                            # a refresh landed meanwhile: nothing due
    _edge(bound, suspension, service, suspend=False)
    for _delay, callback, _handle in list(shots)[1 if bound else 0:]:
        callback()
    return _Run(suspended, len(fetches))


def test_weather_fetches_nothing_while_suspended_and_refreshes_once_at_resume(monkeypatch):
    run = _weather_run(monkeypatch, bound=True, stale_at_resume=True)
    assert run.suspended == 0
    assert run.resumed == 1                                             # its startup-refresh timer, once


def test_weather_resume_with_a_fresh_cache_refreshes_nothing(monkeypatch):
    run = _weather_run(monkeypatch, bound=True, stale_at_resume=False)
    assert (run.suspended, run.resumed) == (0, 0)


def test_negative_control_weather_unbound_fetches_while_suspended(monkeypatch):
    run = _weather_run(monkeypatch, bound=False, stale_at_resume=True)
    assert run.suspended == 2                                           # the startup deadline and the periodic tick


# ---------------------------------------------------------------------------------------------------- System Stats
def _system_stats_run(*, bound: bool) -> _Run:
    from tests.test_system_stats_runtime import _Consumer, _Harness, _lease
    from widgets.system_stats_runtime import reset_shared_system_stats_runtime_for_tests

    reset_shared_system_stats_runtime_for_tests()
    try:
        harness, sources = _Harness(), []
        consumer = _Consumer(object())
        service = _lease(consumer, harness, sources)
        suspension = ProviderWorkSuspension("Test")
        assert service.start() is True
        harness.fire_next_timer()
        harness.finish_next()                                           # the warm sample, then the next deadline
        samples = lambda: sum(source.calls for source in sources)       # noqa: E731
        assert samples() == 1 and harness.scheduled

        _edge(bound, suspension, service, suspend=True)
        for _delay, callback in list(harness.scheduled):                # the pending cadence deadline fires
            callback()
        while harness.submissions:
            harness.finish_next()
        suspended = samples() - 1
        before = samples()
        _edge(bound, suspension, service, suspend=False)
        for _delay, callback in list(harness.scheduled):
            callback()
        while harness.submissions:
            harness.finish_next()
        return _Run(suspended, samples() - before)
    finally:
        reset_shared_system_stats_runtime_for_tests()


def test_system_stats_samples_nothing_while_suspended_and_one_warm_sample_at_resume():
    run = _system_stats_run(bound=True)
    assert run.suspended == 0
    assert run.resumed >= 1                                             # a fresh source's immediate warm sample


def test_negative_control_system_stats_unbound_samples_while_suspended():
    assert _system_stats_run(bound=False).suspended == 1


# ---------------------------------------------------------------------------------------------------- Friend Pulse
def _friend_pulse_run(*, bound: bool) -> _Run:
    from tests.test_friend_pulse_runtime import _Consumer, _Manager, _snapshot
    from widgets.friend_pulse_runtime import (
        FriendPulseRuntimeService,
        reset_shared_friend_pulse_runtime_for_tests,
    )

    reset_shared_friend_pulse_runtime_for_tests()
    try:
        manager, deadlines, refreshes = _Manager(), [], []

        def refresh_loader(**kwargs):
            refreshes.append(kwargs)
            return _snapshot()

        service = FriendPulseRuntimeService(
            runtime_generation=9,
            cache_loader=lambda **_kwargs: _snapshot(),
            refresh_loader=refresh_loader,
            credentials_loader=lambda: SimpleNamespace(profile_identifier="76561198000000000", api_key="k"),
            metadata_loader=lambda: SimpleNamespace(profile_cache_key="profile_safe"),
            ui_dispatch=lambda callback: callback(),
            scheduler=lambda delay, callback: deadlines.append((delay, callback)),
        )
        service.attach_consumer(_Consumer(9, manager))
        suspension = ProviderWorkSuspension("Test")

        def drain() -> None:
            while manager.tasks:
                worker, callback, _category, _priority = manager.tasks.pop(0)
                if callback is not None:
                    callback(SimpleNamespace(success=True, result=worker()))

        assert service.start() is True
        drain()                                                         # cache load, then its one forced refresh
        assert len(refreshes) == 1 and deadlines
        refreshes.clear()

        _edge(bound, suspension, service, suspend=True)
        for _delay, callback in list(deadlines):                        # the pending cadence deadline fires
            callback()
        drain()
        suspended = len(refreshes)
        refreshes.clear()
        deadlines.clear()
        _edge(bound, suspension, service, suspend=False)
        drain()
        return _Run(suspended, len(refreshes))
    finally:
        reset_shared_friend_pulse_runtime_for_tests()


def test_friend_pulse_fetches_nothing_while_suspended_and_refreshes_once_at_resume():
    run = _friend_pulse_run(bound=True)
    assert run.suspended == 0
    assert run.resumed == 1                                             # the activation rule's one forced refresh


def test_negative_control_friend_pulse_unbound_fetches_while_suspended():
    assert _friend_pulse_run(bound=False).suspended == 1


# ---------------------------------------------------------------------------------------------------- Games You Follow
def _games_run(*, bound: bool) -> _Run:
    from core.steam.games_followed_source import FollowedNewsSnapshot, FollowedNewsStory
    from widgets.steam_followed_runtime import (
        FollowedRuntimeConfig,
        FollowedRuntimeLease,
        reset_shared_followed_runtime_for_tests,
    )

    reset_shared_followed_runtime_for_tests()
    try:
        jobs: list[tuple[Any, Any]] = []
        deadlines: list[tuple[int, Any]] = []
        refreshes: list[int] = []
        source = SimpleNamespace(retire=lambda: None)

        def snapshot(index: int) -> FollowedNewsSnapshot:
            return FollowedNewsSnapshot(
                "available",
                (FollowedNewsStory(10, str(100 + index), f"A{index}", 1700000000, "News", False),),
                followed_count=1,
            )

        class _Manager:
            def submit_io_task(self, worker, *, callback, category, priority):
                jobs.append((worker, callback))
                return str(len(jobs))

        class _Consumer:
            def on_games_followed_runtime_snapshot(self, _snapshot): ...

            def on_games_followed_runtime_refreshing(self, _refreshing): ...

        consumer = _Consumer()
        queue: list[Any] = []

        def refresh(src):
            refreshes.append(1)
            return src, snapshot(len(refreshes))

        lease = FollowedRuntimeLease(
            generation=27, manager=_Manager(), config=FollowedRuntimeConfig(6),
            load=lambda: (source, snapshot(0)), refresh=refresh,
            ui_dispatch=lambda cb: queue.append(cb) or True,
            schedule=lambda ms, cb: deadlines.append((ms, cb)),
        )
        lease.attach_consumer(consumer)
        suspension = ProviderWorkSuspension("Test")

        def drain() -> None:
            while jobs or queue:
                if jobs:
                    worker, callback = jobs.pop(0)
                    callback(SimpleNamespace(success=True, result=worker()))
                if queue:
                    queue.pop(0)()

        assert lease.start() is True
        drain()                                                         # cache-first, then the source refresh
        assert len(refreshes) == 1 and deadlines
        refreshes.clear()

        _edge(bound, suspension, lease, suspend=True)
        for _delay, callback in list(deadlines):                        # the pending cadence deadline fires
            callback()
        drain()
        suspended = len(refreshes)
        refreshes.clear()
        _edge(bound, suspension, lease, suspend=False)
        drain()
        return _Run(suspended, len(refreshes))
    finally:
        reset_shared_followed_runtime_for_tests()


def test_games_you_follow_fetches_nothing_while_suspended_and_refreshes_once_at_resume():
    run = _games_run(bound=True)
    assert run.suspended == 0
    assert run.resumed == 1


def test_negative_control_games_you_follow_unbound_fetches_while_suspended():
    assert _games_run(bound=False).suspended == 1


# ---------------------------------------------------------------------------------------------------- Reddit
def _reddit_run(monkeypatch, tmp_path, *, bound: bool) -> _Run:
    import widgets.reddit_runtime as runtime_module
    from tests.test_reddit_runtime import (
        _Consumer,
        _ImmediateThreadManager,
        _Provider,
        _rows,
        _service,
    )
    from core.reddit_post_provider import RedditProviderResult

    runtime_module.RedditRuntimeService.periodic_due_by_cache_key.clear()
    runtime_module.RedditRuntimeService.periodic_due_reason_by_cache_key.clear()
    runtime_module.RedditRuntimeService.manual_due_by_cache_key.clear()
    shots: list[tuple[int, Any, _Handle]] = []

    def single_shot(delay, callback):
        handle = _Handle()
        shots.append((delay, callback, handle))
        return handle

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: True)
    monkeypatch.setattr(runtime_module.ThreadManager, "single_shot", staticmethod(single_shot))
    monkeypatch.setattr(runtime_module.ThreadManager, "run_on_ui_thread", staticmethod(lambda cb, *a: cb(*a)))
    result = RedditProviderResult.with_posts(_rows("A"), source_id="test", attempted_sources=("test",))
    provider = _Provider([result] * 4)
    service = _service(provider, widget_id="reddit2")                   # a stale startup is paced by one due timer
    service.attach_consumer(_Consumer())
    service.set_thread_manager(_ImmediateThreadManager())
    suspension = ProviderWorkSuspension("Test")
    assert service.start() is True
    assert provider.requests == [] and len(shots) == 1

    _edge(bound, suspension, service, suspend=True)
    for _delay, callback, _handle in list(shots):                       # the pending due timer fires
        callback()
    suspended = len(provider.requests)
    if bound:
        assert shots[0][2].cancelled
    provider.requests.clear()
    _edge(bound, suspension, service, suspend=False)
    for _delay, callback, _handle in list(shots)[1 if bound else 0:]:
        callback()
    return _Run(suspended, len(provider.requests))


def test_reddit_fetches_nothing_while_suspended_and_one_fetch_is_due_at_resume(monkeypatch, tmp_path):
    run = _reddit_run(monkeypatch, tmp_path, bound=True)
    assert run.suspended == 0
    assert run.resumed == 1


def test_negative_control_reddit_unbound_fetches_while_suspended(monkeypatch, tmp_path):
    assert _reddit_run(monkeypatch, tmp_path, bound=False).suspended == 1


# ---------------------------------------------------------------------------------------------------- Gmail
def _gmail_run(monkeypatch, *, bound: bool, stale_at_resume: bool) -> _Run:
    from core.gmail.gmail_preparation import PreparedGmailStartup
    from core.threading.manager import ThreadManager
    from tests.test_gmail_runtime import (
        _Backend,
        _Client,
        _Consumer,
        _QueuedIoManager,
        _email,
        _lease,
        _run_task,
    )
    from widgets import gmail_runtime
    from widgets.gmail_runtime import reset_shared_gmail_runtime_for_tests

    reset_shared_gmail_runtime_for_tests()
    try:
        backend = _Backend(_Client([_email("live")]))
        monkeypatch.setattr(gmail_runtime.GmailBackend, "instance", classmethod(lambda _cls: backend))
        age = {"hours": 3}
        monkeypatch.setattr(
            gmail_runtime, "load_gmail_startup_snapshot",
            lambda *_a, **_k: PreparedGmailStartup(
                (_email("cached"),), datetime.now() - timedelta(hours=age["hours"]), "fresh"))
        monkeypatch.setattr(gmail_runtime, "automatic_service_updates_enabled", lambda: True)
        monkeypatch.setattr("widgets.service_widget_runtime.automatic_service_updates_enabled", lambda: True)
        monkeypatch.setattr(ThreadManager, "run_on_ui_thread",
                            staticmethod(lambda callback, *a, **k: callback(*a, **k)))
        manager = _QueuedIoManager()
        service = _lease(_Consumer(manager))
        suspension = ProviderWorkSuspension("Test")

        def drain() -> None:
            while manager.tasks:
                _run_task(manager.tasks.pop(0))

        assert service.start() is True
        drain()                                                         # startup cache, then its stale refresh
        timer = manager.timers[0]
        tick = timer.callback
        backend.client.list_calls.clear()

        _edge(bound, suspension, service, suspend=True)
        tick()                                                          # the pending poll tick fires
        drain()
        suspended = len(backend.client.list_calls)
        if bound:
            assert not timer.active
        backend.client.list_calls.clear()
        age["hours"] = 3 if stale_at_resume else 0
        _edge(bound, suspension, service, suspend=False)
        drain()
        return _Run(suspended, len(backend.client.list_calls))
    finally:
        reset_shared_gmail_runtime_for_tests()


def test_gmail_fetches_nothing_while_suspended_and_refreshes_once_at_resume(monkeypatch):
    run = _gmail_run(monkeypatch, bound=True, stale_at_resume=True)
    assert run.suspended == 0
    assert run.resumed == 1


def test_gmail_resume_with_a_fresh_cache_refreshes_nothing(monkeypatch):
    run = _gmail_run(monkeypatch, bound=True, stale_at_resume=False)
    assert (run.suspended, run.resumed) == (0, 0)


def test_negative_control_gmail_unbound_fetches_while_suspended(monkeypatch):
    assert _gmail_run(monkeypatch, bound=False, stale_at_resume=True).suspended == 1


# ---------------------------------------------------------------------------------------------------- Steam cards
# Abandonment Issues and Achievement Pulse (step 13.5): their start() without the activation fade is the resume, and
# it re-arms the cadence the fade's completion arms (the rotation timer, the one activation refresh) by itself.
class _Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


def _abandonment(monkeypatch, *, bound: bool, stopped_seconds: float, after_activation=None) -> SimpleNamespace:
    import widgets.steam_abandonment_runtime as runtime
    from core.threading.manager import TaskResult
    from tests.test_steam_abandonment_runtime import _Consumer, _TimerHandle, _config, _prepared
    from widgets.steam_abandonment_runtime import AbandonmentRuntimeService

    clock = _Clock()
    monkeypatch.setattr(runtime, "_monotonic", clock)
    monkeypatch.setattr(runtime, "automatic_service_updates_enabled", lambda: True)
    monkeypatch.setattr(runtime.ThreadManager, "run_on_ui_thread",
                        staticmethod(lambda func, *a, **k: func(*a, **k)))
    timers: list[tuple[int, Any, _TimerHandle]] = []

    def create(_owner, interval_ms, callback, *, description):
        handle = _TimerHandle()
        timers.append((interval_ms, callback, handle))
        return handle

    monkeypatch.setattr(runtime, "create_overlay_timer", create)
    tasks: list[SimpleNamespace] = []

    class _Manager:
        def submit_io_task(self, func, *, task_id, callback, **kwargs):
            tasks.append(SimpleNamespace(func=func, callback=callback, task_id=task_id, kwargs=kwargs))
            return task_id

    service, consumer = AbandonmentRuntimeService(config=_config()), _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_Manager())
    suspension = ProviderWorkSuspension("Abandonment Issues")
    assert service.start(start_fade_after_load=True)
    load = tasks.pop(0)
    snapshot = SimpleNamespace(cache_age_seconds=30.0, rotation_due_seconds=75.0)
    load.callback(TaskResult(success=True, result=(object(), snapshot, _prepared("cached")), task_id=load.task_id))
    assert consumer.fade_requests == 1
    service.on_presentation_fade_complete()                                  # the activation fade completes
    assert [t[0] for t in timers] == [75_000] and tasks == []               # rotation armed, cache fresh: no refresh
    if after_activation is not None:
        after_activation()

    clock.now += 40
    _edge(bound, suspension, service, suspend=True)
    for _interval, callback, _handle in list(timers):                       # the pending rotation timer fires
        callback()
    suspended = SimpleNamespace(rotations=consumer.rotation_requests, tasks=len(tasks))
    clock.now += stopped_seconds
    _edge(bound, suspension, service, suspend=False)
    return SimpleNamespace(service=service, consumer=consumer, timers=timers, tasks=tasks, suspended=suspended,
                           handle=timers[0][2])


def test_abandonment_rotates_nothing_while_suspended_and_resume_rearms_without_the_fade(monkeypatch):
    run = _abandonment(monkeypatch, bound=True, stopped_seconds=360)
    assert run.suspended.rotations == 0 and run.suspended.tasks == 0
    assert run.handle.active is False                                       # the pending timer was stopped
    assert run.consumer.fade_requests == 1                                  # no second activation fade at resume
    assert [t[0] for t in run.timers] == [75_000, 35_000]                   # the 75 s phase's remainder, not a replay
    refreshes = [t for t in run.tasks if t.kwargs["category"] == "steam_abandonment_refresh"]
    assert len(refreshes) == 1                                              # 30 s + 400 s old: due, once
    assert [animate for _p, animate in run.consumer.presentations] == [False, False]   # the replay never pops


def test_abandonment_resume_refreshes_nothing_while_the_cache_is_still_fresh(monkeypatch):
    run = _abandonment(monkeypatch, bound=True, stopped_seconds=60)
    assert [t[0] for t in run.timers] == [75_000, 35_000]                   # rotation re-armed all the same
    assert run.tasks == []                                                  # 30 s + 100 s old: not due


def test_negative_control_abandonment_unbound_rotates_while_suspended(monkeypatch):
    run = _abandonment(monkeypatch, bound=False, stopped_seconds=360)
    assert run.suspended.rotations == 1


def test_abandonment_resume_arms_nothing_without_the_resume_path(monkeypatch):
    """Negative control for the runtime half: the fade completion is the only arming a bare ``stop``/``start`` pair
    had, so a resume that does not arm leaves no rotation timer. Disabling ``_arm_cadence`` shows it."""
    import widgets.steam_abandonment_runtime as runtime

    run = _abandonment(
        monkeypatch, bound=True, stopped_seconds=360,
        after_activation=lambda: monkeypatch.setattr(
            runtime.AbandonmentRuntimeService, "_arm_cadence", lambda self: None))
    assert [t[0] for t in run.timers] == [75_000]                           # nothing re-armed
    assert run.tasks == []


def test_abandonment_a_dropped_cache_load_runs_again_and_lands_as_a_transition(monkeypatch):
    import widgets.steam_abandonment_runtime as runtime
    from core.threading.manager import TaskResult
    from tests.test_steam_abandonment_runtime import _Consumer, _config, _prepared
    from widgets.steam_abandonment_runtime import AbandonmentRuntimeService

    monkeypatch.setattr(runtime, "automatic_service_updates_enabled", lambda: True)
    monkeypatch.setattr(runtime.ThreadManager, "run_on_ui_thread",
                        staticmethod(lambda func, *a, **k: func(*a, **k)))
    monkeypatch.setattr(runtime, "create_overlay_timer", lambda *a, **k: SimpleNamespace(
        is_active=lambda: True, stop=lambda: None))
    tasks: list[SimpleNamespace] = []

    class _Manager:
        def submit_io_task(self, func, *, task_id, callback, **kwargs):
            tasks.append(SimpleNamespace(callback=callback, task_id=task_id, kwargs=kwargs))
            return task_id

    service, consumer = AbandonmentRuntimeService(config=_config()), _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_Manager())
    suspension = ProviderWorkSuspension("Abandonment Issues")
    snapshot = SimpleNamespace(cache_age_seconds=30.0, rotation_due_seconds=75.0)

    def land(index: int, name: str) -> None:
        tasks[index].callback(TaskResult(success=True, result=(object(), snapshot, _prepared(name)),
                                         task_id=tasks[index].task_id))

    # The edge arrives while the activation's cache load is still in flight: the load is dropped, the fade is owed.
    assert service.start(start_fade_after_load=True)
    suspension.apply(True, service, active=True)
    land(0, "late")
    assert consumer.presentations == [] and consumer.fade_requests == 0
    suspension.apply(False, service, active=True)
    assert len(tasks) == 2
    land(1, "again")
    assert consumer.fade_requests == 1                                      # the owed activation fade runs at resume
    assert [animate for _p, animate in consumer.presentations] == [False]   # hidden under that fade

    # The same drop after the activation fade already ran: the content lands as a transition, never a bare swap.
    service2, consumer2 = AbandonmentRuntimeService(config=_config()), _Consumer()
    service2.attach_consumer(consumer2)
    service2.set_thread_manager(_Manager())
    service2._fade_owed = False
    service2._running = False
    assert service2.start()                                                 # a resume with nothing accepted yet
    land(2, "resumed")
    assert [animate for _p, animate in consumer2.presentations] == [True]
    assert consumer2.fade_requests == 0


def _achievement(monkeypatch, *, bound: bool, stopped_seconds: float, after_activation=None) -> SimpleNamespace:
    import widgets.steam_achievement_runtime as runtime
    from core.threading.manager import TaskResult
    from tests.test_steam_achievement_runtime import _Consumer, _config, _model
    from widgets.steam_achievement_runtime import AchievementPulseRuntimeService

    clock = _Clock()
    monkeypatch.setattr(runtime, "_monotonic", clock)
    monkeypatch.setattr(runtime, "automatic_service_updates_enabled", lambda: True)
    monkeypatch.setattr(runtime.ThreadManager, "run_on_ui_thread",
                        staticmethod(lambda func, *a, **k: func(*a, **k)))
    tasks: list[SimpleNamespace] = []

    class _Manager:
        def submit_io_task(self, func, *, task_id, callback, **kwargs):
            tasks.append(SimpleNamespace(func=func, callback=callback, task_id=task_id, kwargs=kwargs))
            return task_id

    service, consumer = AchievementPulseRuntimeService(config=_config()), _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_Manager())
    suspension = ProviderWorkSuspension("Achievement Pulse")
    assert service.start(start_fade_after_load=True)
    load = tasks.pop(0)
    load.callback(TaskResult(
        success=True,
        result=(SimpleNamespace(profile_cache_key="profile"), SimpleNamespace(cache_age_seconds=30.0), _model()),
        task_id=load.task_id))
    assert consumer.fade_requests == 1
    service.on_presentation_fade_complete()                                 # the activation fade completes
    assert tasks == []                                                      # a 30 s cache: nothing due
    if after_activation is not None:
        after_activation()

    clock.now += 40
    _edge(bound, suspension, service, suspend=True)
    # The activation refresh a resume would otherwise owe is armed once per start; a stopped service starts none.
    service.on_presentation_fade_complete()
    suspended = len(tasks)
    clock.now += stopped_seconds
    _edge(bound, suspension, service, suspend=False)
    return SimpleNamespace(service=service, consumer=consumer, tasks=tasks, suspended=suspended)


def test_achievement_pulse_refreshes_nothing_while_suspended_and_once_at_resume_when_due(monkeypatch):
    run = _achievement(monkeypatch, bound=True, stopped_seconds=360)
    assert run.suspended == 0
    assert run.consumer.fade_requests == 1                                  # resumed without a second activation fade
    assert [t.kwargs["category"] for t in run.tasks if t.kwargs["category"] == "steam_achievement_refresh"] == [
        "steam_achievement_refresh"]                                        # 30 s + 400 s old: due, once


def test_achievement_pulse_resume_refreshes_nothing_while_the_cache_is_still_fresh(monkeypatch):
    run = _achievement(monkeypatch, bound=True, stopped_seconds=60)
    assert [t for t in run.tasks if t.kwargs["category"] == "steam_achievement_refresh"] == []


def test_negative_control_achievement_pulse_unbound_never_stops(monkeypatch):
    run = _achievement(monkeypatch, bound=False, stopped_seconds=360)
    assert run.service.is_running() is True                                 # the family keeps running under the cover


def test_achievement_pulse_resume_arms_nothing_without_the_resume_path(monkeypatch):
    import widgets.steam_achievement_runtime as runtime

    run = _achievement(
        monkeypatch, bound=True, stopped_seconds=360,
        after_activation=lambda: monkeypatch.setattr(
            runtime.AchievementPulseRuntimeService, "_arm_cadence", lambda self: None))
    assert [t for t in run.tasks if t.kwargs["category"] == "steam_achievement_refresh"] == []


# ---------------------------------------------------------------------------------------------------- admission
class _Signal:
    def __init__(self) -> None:
        self.slots: list[Any] = []

    def connect(self, slot) -> None:
        self.slots.append(slot)

    def disconnect(self, slot) -> None:
        self.slots.remove(slot)

    def emit(self) -> None:
        for slot in list(self.slots):
            slot()


class _Counting:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def stop(self) -> None:
        self.calls.append("stop")

    def start(self) -> bool:
        self.calls.append("start")
        return True


class _QueuedStop:
    def __init__(self, callback) -> None:
        self.callback, self.cancelled = callback, False

    def cancel(self) -> bool:
        self.cancelled = True
        return True


_QUEUED: list[_QueuedStop] = []


@pytest.fixture(autouse=True)
def _queued_stops(monkeypatch):
    """The admission's stop is queued past the delivery that settled the model: tests flush the queue by hand."""
    import rendering.quick.widgets.work_suspension as module

    _QUEUED.clear()
    monkeypatch.setattr(module, "_defer_call", lambda callback: _QUEUED.append(_QueuedStop(callback)) or _QUEUED[-1])
    yield
    _QUEUED.clear()


def _flush() -> None:
    for handle in list(_QUEUED):
        if not handle.cancelled:
            handle.callback()
    _QUEUED.clear()


class _Model:
    """A model's states as the families name them: ``loading`` (initial), ``refreshing`` (a flag over whatever is
    shown), then a loaded state (``ready``, ``empty``, ``error``)."""

    LOADED = ("ready", "empty", "error")

    def __init__(self) -> None:
        self.state, self.refreshing, self.signal, self.active = "loading", False, _Signal(), True

    def settled(self) -> bool:
        return self.state in self.LOADED

    def set(self, state: str | None = None, *, refreshing: bool | None = None) -> None:
        self.state = state or self.state
        self.refreshing = self.refreshing if refreshing is None else refreshing
        self.signal.emit()


def _admit(model: _Model, service: _Counting, *, settled=None) -> ProviderWorkSuspension:
    suspension = ProviderWorkSuspension("Test")
    suspension.apply(True, service, active=False)                           # bound onto a suspended display
    suspension.admitted(service, model.signal, active=lambda: model.active,
                        settled=settled or model.settled)
    return suspension


@pytest.mark.parametrize("loaded", _Model.LOADED)
def test_a_family_admitted_while_suspended_stops_only_after_its_loaded_state_and_starts_at_the_lift(loaded):
    service, model = _Counting(), _Model()
    suspension = _admit(model, service)
    assert service.calls == []                                              # it renders: the admission runs it
    model.set(refreshing=True)                                              # a refreshing flag over loading
    model.set("loading", refreshing=False)                                  # a loading state again
    assert service.calls == [] and model.signal.slots                       # neither counts: still running
    model.set(loaded)                                                       # the content-bearing state
    assert service.calls == [] and model.signal.slots == []                 # queued past the delivery, not inside it
    _flush()
    assert service.calls == ["stop"]
    model.set(loaded, refreshing=True)
    _flush()
    assert service.calls == ["stop"]                                        # once
    suspension.apply(False, service, active=True)
    assert service.calls == ["stop", "start"]


def test_a_refresh_after_content_does_not_stop_a_second_time_nor_before_the_content():
    service, model = _Counting(), _Model()
    _admit(model, service)
    model.set("ready")
    model.set("ready", refreshing=True)
    model.set("ready", refreshing=False)
    _flush()
    assert service.calls == ["stop"]


def test_negative_control_the_first_state_change_rule_stops_at_the_refreshing_flag():
    """The superseded rule (stop at the first change) stops a family still showing its loading placeholder: the
    widget would keep it until the lift. Same scenario, every state counted as settled."""
    service, model = _Counting(), _Model()
    _admit(model, service, settled=lambda: True)
    model.set(refreshing=True)                                              # refreshing first
    _flush()
    assert service.calls == ["stop"] and model.state == "loading"           # stopped with no content shown


def test_admission_on_an_unsuspended_display_waits_for_nothing():
    suspension, service, model = ProviderWorkSuspension("Test"), _Counting(), _Model()
    assert suspension.admitted(service, model.signal, active=lambda: True, settled=model.settled) is False
    assert model.signal.slots == []


def test_a_lift_or_a_retirement_before_the_loaded_state_cancels_the_stop():
    service, model = _Counting(), _Model()
    suspension = _admit(model, service)
    suspension.apply(False, service, active=True)                           # lifted first: the family just runs
    assert model.signal.slots == [] and service.calls == []
    model.set("ready")
    _flush()
    assert service.calls == []
    model.state = "loading"
    suspension.apply(True, service, active=False)
    suspension.admitted(service, model.signal, active=lambda: model.active, settled=model.settled)
    model.active = False                                                    # retired before its content
    model.set("ready")
    _flush()
    assert service.calls == []


def test_a_lift_between_the_settling_delivery_and_the_queued_stop_cancels_the_stop():
    service, model = _Counting(), _Model()
    suspension = _admit(model, service)
    model.set("ready")                                                      # settled: the stop is queued
    suspension.apply(False, service, active=True)                           # the lift arrives first
    _flush()
    assert service.calls == []


def test_retire_cancels_the_wait_and_the_queued_stop_at_once():
    service, model = _Counting(), _Model()
    suspension = _admit(model, service)
    assert model.signal.slots
    suspension.retire()
    assert model.signal.slots == []                                         # the wait is dropped
    model.set("ready")
    _flush()
    assert service.calls == []
    suspension2 = _admit(model, service)
    model.set("ready")                                                      # queued ...
    suspension2.retire()                                                    # ... and retired before it runs
    _flush()
    assert service.calls == []


def test_negative_control_without_the_admission_a_suspended_family_keeps_running():
    suspension, service, model = ProviderWorkSuspension("Test"), _Counting(), _Model()
    suspension.apply(True, service, active=False)                           # the cover edge arrives before activation
    model.set("ready")                                                      # content arrives; nothing stops it
    suspension.apply(False, service, active=True)
    assert service.calls == []                                              # it was never stopped: ran until the edge


@pytest.mark.parametrize("family, attr, signal", [
    ("weather", "_runtime_service", "stateChanged"), ("gmail", "_runtime_service", "stateChanged"),
    ("feeds", "_runtime_service", "stateChanged"), ("reddit", "_runtime_service", "stateChanged"),
    ("games_you_follow", "_runtime_service", "displayChanged"),
    ("friend_pulse", "_runtime_service", "stateChanged"), ("system_stats", "_runtime_service", "sampleChanged"),
    ("abandonment_issues", "_runtime_service", "stateChanged"),
    ("achievement_pulse", "_achievement_runtime_service", "stateChanged"),
])
def test_each_model_hands_its_service_signal_and_loaded_state_to_the_admission(family, attr, signal):
    """Every family's activation reports its start to the suspension with its own change signal and its own loaded
    state predicate; the signal must be one the model really declares."""
    import ast

    root = Path(__file__).resolve().parents[1]
    source = (root / "rendering" / "quick" / "widgets" / f"{family}.py").read_text(encoding="utf-8")
    calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)
             and getattr(node.func, "attr", "") == "admitted"]
    assert len(calls) == 1
    assert ast.unparse(calls[0].args[0]) == f"self.{attr}"
    assert ast.unparse(calls[0].args[1]) == f"self.{signal}"
    assert {k.arg: ast.unparse(k.value) for k in calls[0].keywords}["settled"] == "self._admission_settled"
    assert f"{signal} = Signal()" in source
    assert "def _admission_settled(self) -> bool:" in source
