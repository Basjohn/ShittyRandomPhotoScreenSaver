"""Focused F5 gates for presentation-neutral Reddit runtime ownership."""
from __future__ import annotations

from types import SimpleNamespace
import time

import pytest
import requests

from core.reddit_post_provider import FallbackRedditPostProvider, RedditProviderHttpError, RedditProviderResult
from core.reddit_preparation import (
    RedditPost,
    read_reddit_post_cache,
    reddit_reservoir_path,
    write_reddit_post_cache,
)
from core.settings.widget_capacity_policy import LIST_WIDGET_MAX_CAPACITY
from widgets.reddit_runtime import (
    _REDDIT_PROVIDER_SORT,
    RedditRuntimeConfig,
    RedditRuntimeService,
)


class _Consumer:
    def __init__(self) -> None:
        self.alive = True
        self.posts = []
        self.refreshing = []
        self.errors = []

    def is_reddit_consumer_alive(self) -> bool:
        return self.alive

    def on_reddit_runtime_posts(self, posts, **metadata) -> None:
        self.posts.append((tuple(posts), dict(metadata)))

    def on_reddit_runtime_refreshing(self, refreshing: bool) -> None:
        self.refreshing.append(bool(refreshing))

    def on_reddit_runtime_error(self, error: str) -> None:
        self.errors.append(str(error))


class _ImmediateThreadManager:
    def submit_io_task(self, callback_fn, *args, callback=None, **_kwargs):
        try:
            result = callback_fn(*args)
        except Exception as exc:
            outcome = SimpleNamespace(success=False, result=None, error=str(exc))
        else:
            outcome = SimpleNamespace(success=True, result=result, error=None)
        if callback is not None:
            callback(outcome)
        return "task"


class _Provider:
    provider_id = "test"

    def __init__(self, results) -> None:
        self.results = list(results)
        self.requests = []

    def fetch_posts(self, request):
        self.requests.append(request)
        return self.results.pop(0)


@pytest.fixture(autouse=True)
def _runtime_state(monkeypatch):
    import widgets.reddit_runtime as runtime_module

    RedditRuntimeService.periodic_due_by_cache_key.clear()
    RedditRuntimeService.periodic_due_reason_by_cache_key.clear()
    RedditRuntimeService.manual_due_by_cache_key.clear()
    monkeypatch.setattr(
        runtime_module.ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback, *args: callback(*args)),
    )
    monkeypatch.setattr(
        runtime_module.ThreadManager,
        "single_shot",
        staticmethod(lambda _delay, _callback: None),
    )


def _service(provider, *, widget_id="reddit", subreddit="python"):
    return RedditRuntimeService(
        config=RedditRuntimeConfig(
            widget_id=widget_id,
            subreddit=subreddit,
            cache_key=widget_id,
            sort=_REDDIT_PROVIDER_SORT,
        ),
        provider=provider,
    )


def _rows(label: str):
    return [
        {
            "title": label,
            "url": f"https://example.com/{label.casefold()}",
            "score": 1,
            "created_utc": 100.0,
        }
    ]


def test_reddit_runtime_config_normalizes_member_identity_and_subreddit() -> None:
    config = RedditRuntimeConfig.from_mapping(
        {"subreddit": "https://www.reddit.com/r/Python/top", "sort": "new"},
        widget_id="reddit2",
    )
    assert config.widget_id == "reddit2"
    assert config.cache_key == "reddit2"
    assert config.subreddit == "Python"
    # sort is now a fixed internal provider request policy, not a persisted
    # product setting: from_mapping ignores any mapping "sort" and always uses
    # the provider constant.
    assert config.sort == _REDDIT_PROVIDER_SORT


def test_reddit_runtime_loads_startup_cache_without_provider_work(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    cached = RedditPost("Cached", "https://example.com/cached", 1, 100.0)
    assert write_reddit_post_cache(
        reddit_reservoir_path(tmp_path, "reddit", "python"), (cached,), "python"
    )
    provider = _Provider([])
    service = _service(provider)
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_ImmediateThreadManager())

    assert service.start() is True
    assert service.candidates == (cached,)
    assert consumer.posts == [
        (
            (cached,),
            {
                "from_cache": True,
                "source_id": None,
                "attempted_sources": (),
            },
        )
    ]
    assert provider.requests == []


def test_reddit_runtime_fetch_owns_accepted_state_and_preserves_it_on_empty(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    provider = _Provider(
        [
            RedditProviderResult.with_posts(
                _rows("Fresh"), source_id="test", attempted_sources=("test",)
            ),
            RedditProviderResult.with_posts(
                [], source_id="test", attempted_sources=("test",)
            ),
        ]
    )
    service = _service(provider)
    service._schedule_timer = lambda: None
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_ImmediateThreadManager())
    assert service.start()

    assert service.fetch()
    accepted = service.candidates
    assert accepted[0].title == "Fresh"
    assert consumer.posts[-1][1]["from_cache"] is False
    assert service.fetch()
    assert service.candidates == accepted
    assert consumer.errors == ["No posts available"]


def test_reddit_runtime_rejects_stale_fetch_after_subreddit_change(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    held = []

    class _HeldThreadManager:
        def submit_io_task(self, callback_fn, *args, callback=None, **_kwargs):
            held.append((callback_fn, args, callback))
            return "held"

    provider = _Provider(
        [RedditProviderResult.with_posts(_rows("Stale"), source_id="test")]
    )
    service = _service(provider)
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_HeldThreadManager())
    assert service.start()
    startup_task = held.pop(0)
    assert service.fetch()
    fetch_task = held.pop(0)

    assert service.set_subreddit("learnpython") is True
    assert held  # the new subreddit owns a fresh startup generation
    prepared = fetch_task[0](*fetch_task[1])
    fetch_task[2](SimpleNamespace(success=True, result=prepared, error=None))

    assert service.candidates == ()
    assert consumer.posts == []
    assert startup_task[2] is not None


def test_reddit_runtime_rejects_stale_startup_snapshot_after_live_acceptance(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    cached = RedditPost("Old cache", "https://example.com/old", 1, 50.0)
    assert write_reddit_post_cache(
        reddit_reservoir_path(tmp_path, "reddit", "python"), (cached,), "python"
    )
    held = []

    class _HeldThreadManager:
        def submit_io_task(self, callback_fn, *args, callback=None, **_kwargs):
            held.append((callback_fn, args, callback))
            return "held"

    provider = _Provider(
        [RedditProviderResult.with_posts(_rows("Fresh live"), source_id="test")]
    )
    service = _service(provider)
    service._schedule_timer = lambda: None
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_HeldThreadManager())

    assert service.start()
    startup_task = held.pop(0)
    old_snapshot = startup_task[0](*startup_task[1])
    assert service.fetch()
    fetch_task = held.pop(0)
    prepared = fetch_task[0](*fetch_task[1])
    fetch_task[2](SimpleNamespace(success=True, result=prepared, error=None))
    startup_task[2](SimpleNamespace(success=True, result=old_snapshot, error=None))

    assert service.candidates[0].title == "Fresh live"
    assert [posts[0].title for posts, _metadata in consumer.posts] == ["Fresh live"]


def test_reddit_runtime_manual_action_routes_once_and_reports_refreshing(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    provider = _Provider(
        [RedditProviderResult.with_posts(_rows("Manual"), source_id="test")]
    )
    service = _service(provider)
    service._schedule_timer = lambda: None
    service._manual_refresh_skip_reason = lambda: None
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_ImmediateThreadManager())
    assert service.start()

    assert service.request_refresh() is True
    assert len(provider.requests) == 1
    assert provider.requests[0].cache_key == "reddit"
    assert provider.requests[0].subreddit == "python"
    assert provider.requests[0].limit == LIST_WIDGET_MAX_CAPACITY
    assert consumer.refreshing == [True, False]
    assert service.accepted_revision == 1


def test_reddit2_stale_startup_is_paced_without_immediate_provider_call(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module

    delays = []
    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: True)
    monkeypatch.setattr(
        runtime_module.ThreadManager,
        "single_shot",
        staticmethod(lambda delay, _callback: delays.append(delay)),
    )
    provider = _Provider([])
    service = _service(provider, widget_id="reddit2")
    service.attach_consumer(_Consumer())
    service.set_thread_manager(_ImmediateThreadManager())

    assert service.start() is True
    assert provider.requests == []
    assert len(delays) == 1
    assert 29_000 <= delays[0] <= 30_000
    assert (
        RedditRuntimeService.periodic_due_reason_by_cache_key["reddit2"]
        == "startup_stale_paced_due"
    )


def test_reddit_positive_sub_millisecond_cooldown_defers_once_without_sync_reentry(
    monkeypatch,
) -> None:
    """A positive cooldown must never truncate to a synchronous recursive due callback."""

    import widgets.reddit_runtime as runtime_module
    from core.reddit_rate_limiter import RedditRateLimiter

    scheduled: list[tuple[int, object]] = []
    synchronous_due: list[bool] = []
    monkeypatch.setattr(runtime_module.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(
        RedditRateLimiter,
        "get_blocked_cooldown_remaining",
        staticmethod(lambda: 0.0004),
    )
    monkeypatch.setattr(
        runtime_module.ThreadManager,
        "single_shot",
        staticmethod(lambda delay, callback: scheduled.append((int(delay), callback))),
    )

    service = _service(_Provider([]))
    service.set_thread_manager(_ImmediateThreadManager())
    service._running = True
    service._on_periodic_due = lambda: synchronous_due.append(True)

    assert service.fetch() is True
    assert synchronous_due == []
    assert len(scheduled) == 1
    assert scheduled[0][0] >= 1
    assert service._due_pending is True
    assert RedditRuntimeService.periodic_due_reason_by_cache_key["reddit"] == "blocked_cooldown_due"

    # Delivery returns through the ordinary due-timeout seam exactly once; it is
    # deferred, not lost or replaced by a new cadence owner.
    scheduled[0][1]()
    assert synchronous_due == [True]
    assert service._due_pending is False


def test_reddit_preserved_positive_sub_millisecond_due_never_becomes_zero(
    monkeypatch,
) -> None:
    """Preserved monotonic deadlines retain a positive timer delay until actually due."""

    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module.time, "monotonic", lambda: 100.0)
    RedditRuntimeService.periodic_due_by_cache_key["reddit"] = 100.0004
    RedditRuntimeService.periodic_due_reason_by_cache_key["reddit"] = "preserved_sub_ms_due"

    delay, reason = _service(_Provider([]))._refresh_due_delay_ms(0)

    assert delay >= 1
    assert reason == "preserved_sub_ms_due"


def test_reddit_periodic_due_horizon_survives_runtime_rebuild() -> None:
    due = time.monotonic() + 45.0
    RedditRuntimeService.periodic_due_by_cache_key["reddit"] = due
    RedditRuntimeService.periodic_due_reason_by_cache_key["reddit"] = "preserved_test_due"
    first = _service(_Provider([]))
    second = _service(_Provider([]))

    first_delay, first_reason = first._refresh_due_delay_ms(0)
    second_delay, second_reason = second._refresh_due_delay_ms(0)

    assert 43_000 <= first_delay <= 45_000
    assert 43_000 <= second_delay <= first_delay
    assert first_reason == second_reason == "preserved_test_due"


def test_reddit_accepted_memory_outranks_older_startup_snapshot_on_reactivation(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    old = RedditPost("Old cache", "https://example.com/old", 1, 50.0)
    assert write_reddit_post_cache(
        reddit_reservoir_path(tmp_path, "reddit", "python"), (old,), "python"
    )
    provider = _Provider(
        [RedditProviderResult.with_posts(_rows("Fresh memory"), source_id="test")]
    )
    service = _service(provider)
    service._schedule_timer = lambda: None
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_ImmediateThreadManager())
    assert service.start()
    assert service.fetch()
    fresh = service.candidates
    service.stop()

    assert service.start()
    assert service.candidates == fresh
    assert service.candidates[0].title == "Fresh memory"


def test_reddit_runtime_retirement_fences_work_and_clears_consumer() -> None:
    service = _service(_Provider([]))
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_ImmediateThreadManager())
    service.retire()

    assert service.is_retired() is True
    assert service.is_running() is False
    assert service.request_refresh() is False
    with pytest.raises(RuntimeError, match="retired"):
        service.attach_consumer(consumer)


def test_expected_reddit_provider_unavailability_is_not_a_failed_thread_task(
    monkeypatch, tmp_path
) -> None:
    import widgets.reddit_runtime as runtime_module
    from core.reddit_post_provider import RedditProviderUnavailableError

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)

    class _UnavailableProvider:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            raise RedditProviderUnavailableError(
                "Reddit public sources returned HTTP 429/403",
                attempted_sources=("rss", "html_old", "html_www"),
                blocked=True,
            )

    class _RecordingThreadManager(_ImmediateThreadManager):
        def __init__(self) -> None:
            self.categories = []
            self.failed_outcomes = 0

        def submit_io_task(self, callback_fn, *args, callback=None, **kwargs):
            self.categories.append(kwargs.get("category"))
            try:
                result = callback_fn(*args)
            except Exception as exc:
                self.failed_outcomes += 1
                outcome = SimpleNamespace(success=False, result=None, error=str(exc))
            else:
                outcome = SimpleNamespace(success=True, result=result, error=None)
            if callback is not None:
                callback(outcome)
            return "task"

    service = _service(_UnavailableProvider())
    service._schedule_timer = lambda: None
    consumer = _Consumer()
    threads = _RecordingThreadManager()
    service.attach_consumer(consumer)
    service.set_thread_manager(threads)
    assert service.start()

    assert service.fetch() is True
    assert threads.failed_outcomes == 0
    assert "reddit_fetch" in threads.categories
    assert "reddit_service_gate" in threads.categories
    assert consumer.errors == ["Reddit is refusing requests for now"]
    assert service._fetch_in_progress is False


def test_an_arctic_shift_http_error_is_not_a_failed_thread_task(monkeypatch, tmp_path) -> None:
    """The operator's run (7 Dec): Arctic Shift's HTTP 422 escaped the fetch task and ThreadManager logged a CORE
    THREADING error. The standalone provider's remote failure ends as the expected outcome (reservoir kept)."""
    import widgets.reddit_runtime as runtime_module
    from core.reddit_post_provider import ArcticShiftProvider

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    monkeypatch.setattr("core.reddit_post_provider._reddit_get",
                        lambda url, **kwargs: SimpleNamespace(status_code=422, json=lambda: {}))
    failed = []

    class _Threads(_ImmediateThreadManager):
        def submit_io_task(self, callback_fn, *args, callback=None, **kwargs):
            try:
                outcome = SimpleNamespace(success=True, result=callback_fn(*args), error=None)
            except Exception as exc:
                failed.append(exc)
                outcome = SimpleNamespace(success=False, result=None, error=str(exc))
            if callback is not None:
                callback(outcome)
            return "task"

    service = _service(ArcticShiftProvider())
    service._schedule_timer = lambda: None
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_Threads())
    assert service.start()
    assert service.fetch() is True
    assert failed == []
    assert consumer.errors == ["Reddit cannot be reached"]
    assert service._fetch_in_progress is False


def test_reddit_fetch_waits_for_transition_and_claims_through_gui_delivery(monkeypatch, tmp_path):
    """No network request starts under transition; completion owns UI publish."""
    from core.threading.refresh_transition_gate import RefreshTransitionGate, install_gate
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    ui_deliveries = []
    monkeypatch.setattr(runtime_module.ThreadManager, "run_on_ui_thread",
                        staticmethod(lambda fn: ui_deliveries.append(fn) or True))
    gate = RefreshTransitionGate(79)
    install_gate(gate)
    class QueuedManager:
        def __init__(self):
            self.work = []
        def submit_io_task(self, fn, *, callback, **kwargs):
            self.work.append((fn, callback))
    manager = QueuedManager()
    provider = _Provider([RedditProviderResult.with_posts(_rows("Live"), source_id="test")])
    service = RedditRuntimeService(
        config=RedditRuntimeConfig("reddit", "python", "reddit", _REDDIT_PROVIDER_SORT),
        provider=provider, runtime_generation=79,
    )
    service._running = True
    service.set_thread_manager(manager)
    try:
        assert gate.begin_transition() == "started"
        assert service.fetch() is True
        assert manager.work == [] and provider.requests == []
        gate.end_transition()
        assert len(manager.work) == 1
        assert gate.snapshot[1] == 1
        assert gate.begin_transition(lambda: None) == "deferred"
        work, callback = manager.work.pop()
        callback(SimpleNamespace(success=True, result=work(), error=None))
        assert gate.snapshot[0] is False
        assert gate.snapshot[1] == 1  # completion is not GUI publication
        assert len(ui_deliveries) == 1
        ui_deliveries.pop()()
        assert service.candidates and service.candidates[0].title == "Live"
        assert gate.snapshot[0] is True
    finally:
        service.stop()
        gate.close()
        install_gate(None)


def test_reddit_dormant_owner_drops_deferred_fetch(monkeypatch):
    from core.threading.refresh_transition_gate import RefreshTransitionGate, install_gate
    gate = RefreshTransitionGate(83)
    install_gate(gate)
    service = RedditRuntimeService(
        config=RedditRuntimeConfig("reddit", "python", "reddit", _REDDIT_PROVIDER_SORT),
        provider=_Provider([]), runtime_generation=83,
    )
    service._running = True
    service.set_thread_manager(_ImmediateThreadManager())
    try:
        assert gate.begin_transition() == "started"
        assert service.fetch() is True
        assert gate.snapshot[2] == 1
        service.stop()
        assert gate.snapshot[2] == 0
        gate.end_transition()
        assert gate.snapshot == (False, 0, 0, False)
    finally:
        gate.close()
        install_gate(None)


def _batch(label: str, count: int, *, newest: float):
    return [
        {
            "title": f"{label} {index}",
            "url": f"https://example.com/{label.casefold()}/{index}",
            "score": 1,
            "created_utc": newest - index,
        }
        for index in range(count)
    ]


def _started_service(provider, tmp_path, monkeypatch, *, subreddit="python"):
    import widgets.reddit_runtime as runtime_module

    monkeypatch.setattr(runtime_module, "_REDDIT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(runtime_module, "automatic_service_updates_enabled", lambda: False)
    service = _service(provider, subreddit=subreddit)
    service._schedule_timer = lambda: None
    consumer = _Consumer()
    service.attach_consumer(consumer)
    service.set_thread_manager(_ImmediateThreadManager())
    assert service.start()
    return service, consumer


def test_reddit_subreddit_change_never_shows_the_previous_subreddit_reservoir(
    monkeypatch, tmp_path
) -> None:
    provider = _Provider(
        [RedditProviderResult.with_posts(_batch("Python", 3, newest=100.0), source_id="rss")]
    )
    service, consumer = _started_service(provider, tmp_path, monkeypatch)
    assert service.fetch()
    python_window = service.candidates
    assert len(python_window) == 3

    assert service.set_subreddit("pics") is True
    assert service.candidates == ()
    assert all(
        not any(post in python_window for post in posts) for posts, _ in consumer.posts[1:]
    )

    assert service.set_subreddit("Python") is True
    assert service.candidates == python_window
    assert consumer.posts[-1][1]["from_cache"] is True


def test_reddit_small_batches_accumulate_across_restart(monkeypatch, tmp_path) -> None:
    first = _Provider(
        [RedditProviderResult.with_posts(_batch("First", 3, newest=100.0), source_id="rss")]
    )
    service, _consumer = _started_service(first, tmp_path, monkeypatch)
    assert service.fetch()
    service.retire()

    second = _Provider(
        [RedditProviderResult.with_posts(_batch("Second", 3, newest=200.0), source_id="html_old")]
    )
    restarted, consumer = _started_service(second, tmp_path, monkeypatch)
    assert consumer.posts[0][1]["from_cache"] is True
    assert len(restarted.candidates) == 3
    assert restarted.fetch()

    titles = [post.title for post in restarted.candidates]
    assert titles == [f"Second {i}" for i in range(3)] + [f"First {i}" for i in range(3)]


def test_reddit_blocked_and_empty_fetches_retain_the_full_reservoir(
    monkeypatch, tmp_path
) -> None:
    from core.reddit_post_provider import RedditProviderUnavailableError

    full = _batch("Full", LIST_WIDGET_MAX_CAPACITY, newest=1_000.0)

    class _Sequence(_Provider):
        def fetch_posts(self, request):
            outcome = self.results.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    provider = _Sequence(
        [
            RedditProviderResult.with_posts(full, source_id="rss"),
            RedditProviderUnavailableError(
                "Reddit public sources returned HTTP 429/403",
                attempted_sources=("rss", "html_old", "html_www"),
                blocked=True,
            ),
            RedditProviderResult.with_posts([], source_id="rss"),
        ]
    )
    service, consumer = _started_service(provider, tmp_path, monkeypatch)
    assert service.fetch()
    accepted = service.candidates
    assert len(accepted) == LIST_WIDGET_MAX_CAPACITY

    assert service.fetch()
    assert service.fetch()

    assert service.candidates == accepted
    assert len(consumer.errors) == 2
    path = reddit_reservoir_path(tmp_path, "reddit", "python")
    assert read_reddit_post_cache(path, "python") == accepted


def test_reddit_stop_cancels_its_pending_due_timer_so_restarts_never_stack_them(monkeypatch) -> None:
    """6 Dec census: each Settings exit stopped and restarted the service inside its display generation (whose cancel
    edge never runs). The due timer was only fenced by token, so each exit left one more pending (a QTimer under the
    application) until it expired. Stop and retire cancel it now."""
    import widgets.reddit_runtime as runtime_module

    handles = []

    def schedule(_delay, _callback):
        handle = SimpleNamespace(cancelled=False)
        handle.cancel = lambda: setattr(handle, "cancelled", True)
        handles.append(handle)
        return handle

    monkeypatch.setattr(runtime_module.ThreadManager, "single_shot", staticmethod(schedule))
    service = _service(_Provider([]))
    service.set_thread_manager(_ImmediateThreadManager())
    service._running = True
    service._schedule_timer()
    assert [h.cancelled for h in handles] == [False]
    service.stop()
    assert [h.cancelled for h in handles] == [True]
    service._running = True
    service._schedule_timer()
    assert [h.cancelled for h in handles] == [True, False]
    service.retire()
    assert all(h.cancelled for h in handles)


@pytest.mark.parametrize("failure, words", [
    (requests.ConnectionError("HTTPSConnectionPool(host='www.reddit.com', port=443): Max retries exceeded"), "Reddit cannot be reached"),
    (requests.exceptions.ProxyError("Cannot connect to proxy."), "Reddit cannot be reached"),
    (RedditProviderHttpError("rss", "python", 429, "https://www.reddit.com/r/python"), "Reddit is refusing requests for now"),
    (RedditProviderHttpError("rss", "pyhton", 404, "https://www.reddit.com/r/pyhton"), "Reddit has no subreddit of this name"),
    (KeyError("children"), "Reddit cannot be reached"),
])
def test_a_card_without_a_post_says_in_plain_words_why(monkeypatch, tmp_path, failure, words) -> None:
    """The network library's own message, address and all, stood on the card until 28 Dec."""
    def refuse(_self, _request, _source_id):
        raise failure

    monkeypatch.setattr(FallbackRedditPostProvider, "_fetch_source", refuse)
    monkeypatch.setattr("core.reddit_post_provider._record_reddit_blocked_response", lambda _reason: None)
    service, consumer = _started_service(FallbackRedditPostProvider(_Provider([])), tmp_path, monkeypatch)
    assert service.fetch()
    assert consumer.errors == [words]
