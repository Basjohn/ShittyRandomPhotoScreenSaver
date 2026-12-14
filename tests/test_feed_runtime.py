from __future__ import annotations

from dataclasses import replace

import time
from types import SimpleNamespace

import pytest

from core.feeds.config import CUSTOM_FEED_WIDGET_IDS, CustomFeedConfig
from core.feeds.news import NewsFeedConfig
from core.feeds.models import (
    FeedDocument,
    FeedHealth,
    FeedItem,
    FeedRefreshResult,
    FeedSnapshot,
)
from core.task_control import ExpectedTaskCancellation
from widgets import feed_runtime
from widgets.feed_runtime import FeedRuntimeConfig, FeedRuntimeLease, NewsRuntimeConfig


@pytest.fixture(autouse=True)
def _no_real_artwork_io(monkeypatch, tmp_path):
    """The fake manager runs jobs inline: keep artwork passes off the network and the profile."""
    from core.feeds import artwork_transport
    from core.settings import storage_paths

    def refuse(*_args, **_kwargs):
        raise artwork_transport.ArtworkFetchError("network disabled in tests", retry_seconds=None)

    monkeypatch.setattr(storage_paths, "get_feed_cache_dir", lambda profile=None: tmp_path)
    monkeypatch.setattr(artwork_transport, "fetch_artwork_bytes", refuse)
    monkeypatch.setattr(artwork_transport, "fetch_article_head", refuse)


class _Manager:
    def __init__(self):
        self.submissions = 0

    def submit_io_task(self, work, *, callback, **_kwargs):
        self.submissions += 1
        try:
            result = work()
            callback(SimpleNamespace(success=True, result=result))
        except Exception as exc:
            callback(SimpleNamespace(success=False, result=None, error=exc))


class _Source:
    def __init__(self, result):
        self.result = result
        self.cache_calls = 0
        self.refresh_calls = 0

    def load_cached(self):
        self.cache_calls += 1
        return self.result

    def refresh(self, *, force=False):
        self.refresh_calls += 1
        return self.result


class _Consumer:
    def __init__(self, generation=7):
        self._runtime_generation = generation
        self.accepted = []
        self.alive = True

    def is_feed_consumer_alive(self):
        return self.alive

    def on_feed_runtime_result(self, result, *, from_cache):
        self.accepted.append((result, from_cache))


def _config(widget_id="feeds_custom_1"):
    return CustomFeedConfig.from_mapping(
        widget_id,
        {
            "enabled": True,
            "name": "Goblin",
            "feed_url": "https://example.test/feed.xml",
        },
    )


def _result(now=None):
    now = time.time() if now is None else float(now)
    snapshot = FeedSnapshot(
        FeedDocument(
            title="Goblin Feed",
            home_url="https://example.test/",
            format="rss",
            # Text-only and link-less: these tests count source/cache work, and a
            # linked story would add the (separately tested) artwork pass.
            items=(FeedItem("1", "One"),),
        ),
        fetched_at=now,
    )
    return FeedRefreshResult(
        "available",
        snapshot,
        FeedHealth(last_checked_at=now, last_success_at=now),
        changed=False,
    )




def test_custom_and_news_source_parse_caps_track_visible_capacity_not_historic_forty():
    custom_small = CustomFeedConfig.from_mapping(
        "feeds_custom_1",
        {
            "enabled": True,
            "name": "Small",
            "feed_url": "https://example.test/small.xml",
            "item_limit": 3,
        },
    )
    custom_large = CustomFeedConfig.from_mapping(
        "feeds_custom_1",
        {
            "enabled": True,
            "name": "Large",
            "feed_url": "https://example.test/large.xml",
            "item_limit": 20,
        },
    )
    assert custom_small.source_spec().max_items == 12
    assert custom_large.source_spec().max_items == 20

    news_small = NewsFeedConfig.from_mapping(
        "feeds_news_gaming",
        {"enabled": True, "item_limit": 3},
    )
    assert news_small.providers
    runtime_small = NewsRuntimeConfig.from_news(news_small, 5)
    assert runtime_small.provider_config(news_small.providers[0]).source_spec.max_items == 12

    news_large = NewsFeedConfig.from_mapping(
        "feeds_news_gaming",
        {"enabled": True, "item_limit": 24},
    )
    assert news_large.providers
    runtime_large = NewsRuntimeConfig.from_news(news_large, 5)
    assert runtime_large.provider_config(news_large.providers[0]).source_spec.max_items == 24


def setup_function():
    feed_runtime.reset_shared_feed_runtime_for_tests()


def teardown_function():
    feed_runtime.reset_shared_feed_runtime_for_tests()


def test_leases_share_one_generation_owner_and_cache_first_source(monkeypatch):
    manager = _Manager()
    result = _result()
    source = _Source(result)
    def source_for(_owner, state):
        state.source = source
        return source
    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    scheduled = []

    def schedule(delay_ms, callback):
        scheduled.append((delay_ms, callback))
        return lambda: None

    config = FeedRuntimeConfig.from_custom(_config(), 15)
    first = FeedRuntimeLease(config=config, generation=99, manager=manager, ui_dispatch=lambda fn: fn(), schedule=schedule, task_priority=0)
    second = FeedRuntimeLease(config=config, generation=99, manager=manager, ui_dispatch=lambda fn: fn(), schedule=schedule, task_priority=0)
    c1, c2 = _Consumer(99), _Consumer(99)
    first.attach_consumer(c1)
    second.attach_consumer(c2)

    assert first.start() is True
    assert second.start() is True
    assert feed_runtime.shared_feed_owner_count() == 1
    # First lease loads disk state; the second joins retained accepted state and
    # must not start a duplicate cache/network transaction.
    assert source.cache_calls == 1
    assert source.refresh_calls == 0
    assert manager.submissions == 1
    assert c1.accepted and c1.accepted[-1][1] is True
    assert c2.accepted and c2.accepted[-1][0] == result
    assert scheduled  # one shared earliest-due deadline, not one timer per lease

    first.retire()
    assert feed_runtime.shared_feed_owner_count() == 1
    second.retire()
    assert feed_runtime.shared_feed_owner_count() == 0




def test_stale_cache_bundle_stays_unsettled_until_immediate_remote_refresh(monkeypatch):
    manager = _Manager()
    now = time.time()
    cached = _result(now - 3600.0)
    fresh = _result(now)

    class StaleThenFresh(_Source):
        def load_cached(self):
            self.cache_calls += 1
            return cached

        def refresh(self, *, force=False):
            self.refresh_calls += 1
            return fresh

    source = StaleThenFresh(cached)

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 15),
        generation=88, manager=manager, ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None), task_priority=0,
    )
    consumer = _Consumer(88)
    lease.attach_consumer(consumer)
    assert lease.start() is True
    assert source.cache_calls == 1
    assert source.refresh_calls == 1
    assert len(consumer.accepted) >= 2
    assert consumer.accepted[0][0].presentation_settled is False
    assert consumer.accepted[0][0].initial_admission_complete is False
    assert consumer.accepted[-1][0].presentation_settled is True
    assert consumer.accepted[-1][0].initial_admission_complete is True
    assert lease.presentation_settled is True
    lease.retire()


def test_manual_refresh_is_generation_owned_and_bounded_to_one_inflight(monkeypatch):
    manager = _Manager()
    source = _Source(_result())
    def source_for(_owner, state):
        state.source = source
        return source
    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 15),
        generation=3,
        manager=manager,
        ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None),
        task_priority=0,
    )
    consumer = _Consumer(3)
    lease.attach_consumer(consumer)
    assert lease.start()
    assert lease.request_refresh() is True
    assert source.refresh_calls == 1
    lease.retire()
    assert lease.request_refresh() is False


def test_detach_consumer_severs_callback_without_becoming_second_lifetime_owner(monkeypatch):
    manager = _Manager()
    source = _Source(_result())
    def source_for(_owner, state):
        state.source = source
        return source
    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 15),
        generation=5,
        manager=manager,
        ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None),
        task_priority=0,
    )
    consumer = _Consumer(5)
    lease.attach_consumer(consumer)
    assert lease.start()
    lease.detach_consumer(consumer)
    assert lease.is_running() is True
    lease.retire()
    assert lease.is_retired() is True
    assert feed_runtime.shared_feed_owner_count() == 0


def test_empty_cache_immediately_performs_one_network_refresh(monkeypatch):
    manager = _Manager()
    fresh = _result()

    class EmptyThenFresh:
        def __init__(self):
            self.cache_calls = 0
            self.refresh_calls = 0
        def load_cached(self):
            self.cache_calls += 1
            return FeedRefreshResult("unavailable", None, FeedHealth(), failure="no_cache")
        def refresh(self, *, force=False):
            self.refresh_calls += 1
            return fresh

    source = EmptyThenFresh()
    def source_for(_owner, state):
        state.source = source
        return source
    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 15),
        generation=8,
        manager=manager,
        ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None),
        task_priority=0,
    )
    consumer = _Consumer(8)
    lease.attach_consumer(consumer)
    assert lease.start()
    assert source.cache_calls == 1
    assert source.refresh_calls == 1
    assert manager.submissions == 2
    assert consumer.accepted[-1][0] == fresh
    assert consumer.accepted[-1][1] is False
    lease.retire()


def test_shared_source_cadence_recomputes_when_faster_lease_retires(monkeypatch):
    manager = _Manager()
    result = _result()
    source = _Source(result)

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    schedule = lambda _ms, _fn: (lambda: None)

    slower = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 30),
        generation=21, manager=manager, ui_dispatch=lambda fn: fn(),
        schedule=schedule, task_priority=0,
    )
    faster = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 5),
        generation=21, manager=manager, ui_dispatch=lambda fn: fn(),
        schedule=schedule, task_priority=0,
    )
    slower.attach_consumer(_Consumer(21))
    faster.attach_consumer(_Consumer(21))

    assert slower.start()
    assert faster.start()
    owner = slower._owner
    assert owner is faster._owner
    state = next(iter(owner._states.values()))
    assert state.refresh_minutes == 5
    fast_due = state.due_at

    faster.retire()
    assert state.refresh_minutes == 30
    assert state.due_at > fast_due

    slower.retire()


def test_inactive_last_consumer_releases_http_source_without_waiting_for_generation_teardown(monkeypatch):
    manager = _Manager()
    result = _result()

    class Transport:
        def __init__(self):
            self.closed = 0
        def close(self):
            self.closed += 1

    source = _Source(result)
    source.transport = Transport()

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 15),
        generation=31, manager=manager, ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None), task_priority=0,
    )
    consumer = _Consumer(31)
    lease.attach_consumer(consumer)
    assert lease.start()
    owner = lease._owner
    state = next(iter(owner._states.values()))
    assert state.source is source

    lease.stop()
    assert state.source is None
    assert source.transport.closed == 1

    lease.retire()


def test_same_endpoint_different_custom_slots_share_one_source_state(monkeypatch):
    manager = _Manager()
    result = _result()
    source = _Source(result)

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    schedule = lambda _ms, _fn: (lambda: None)
    one = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(CustomFeedConfig.from_mapping(
            "feeds_custom_1", {"enabled": True, "name": "One", "feed_url": "https://example.test/feed.xml"}
        ), 15), generation=44, manager=manager, ui_dispatch=lambda fn: fn(), schedule=schedule, task_priority=0,
    )
    two = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(CustomFeedConfig.from_mapping(
            "feeds_custom_2", {"enabled": True, "name": "Two", "feed_url": "https://example.test/feed.xml"}
        ), 30), generation=44, manager=manager, ui_dispatch=lambda fn: fn(), schedule=schedule, task_priority=0,
    )
    one.attach_consumer(_Consumer(44))
    two.attach_consumer(_Consumer(44))
    assert one.start() and two.start()
    owner = one._owner
    assert owner is two._owner
    assert len(owner._states) == 1
    assert manager.submissions == 1
    one.retire(); two.retire()


def test_cache_only_source_does_not_construct_http_transport():
    """Fresh-cache admission must not wake requests/session machinery."""
    from core.feeds.models import FeedCacheRecord
    from core.feeds.normalization import endpoint_fingerprint
    from core.feeds.source import FeedSource

    class Cache:
        def read(self, _key):
            return record
        def write(self, _key, _record):
            raise AssertionError("cache-only load must not write")

    made = []
    spec = _config().source_spec()
    # Match the synthetic record to the real spec identity.
    record = FeedCacheRecord(
        source_id=spec.source_id,
        endpoint_fingerprint=endpoint_fingerprint(spec.url),
        snapshot=_result().snapshot,
        health=_result().health,
    )
    source = FeedSource(
        spec,
        cache=Cache(),
        transport_factory=lambda: made.append(object()) or (_ for _ in ()).throw(AssertionError("transport constructed")),
    )
    result = source.load_cached()
    assert result.snapshot is not None
    assert source.transport is None
    assert made == []


def test_feed_config_import_is_http_and_parser_neutral_in_clean_process():
    """Schema/config discovery must not wake requests or feedparser."""
    import subprocess
    import sys

    script = (
        "import sys; import core.feeds.config; import core.feeds.source; "
        "assert 'requests' not in sys.modules; "
        "assert 'feedparser' not in sys.modules"
    )
    completed = subprocess.run(
        [sys.executable, "-S", "-c", script],
        cwd=str(__import__('pathlib').Path(__import__('core').__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout


def test_reactivation_reuses_retained_result_without_reloading_cache(monkeypatch):
    manager = _Manager()
    result = _result()
    source = _Source(result)

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 15),
        generation=52, manager=manager, ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None), task_priority=0,
    )
    consumer = _Consumer(52)
    lease.attach_consumer(consumer)
    assert lease.start()
    assert source.cache_calls == 1
    assert manager.submissions == 1

    lease.stop()
    owner = lease._owner
    state = next(iter(owner._states.values()))
    # The source/HTTP state is gone while the immutable accepted result stays.
    assert state.source is None
    assert state.last_result == result

    assert lease.start()
    assert source.cache_calls == 1
    assert manager.submissions == 1
    assert consumer.accepted[-1][0] == result
    lease.retire()


def test_feed_product_action_rejects_non_http_schemes_before_opener():
    from core.widget_product_actions import dispatch_feed_url_product_action

    opened = []
    exited = []
    for target in (
        "magnet:?xt=urn:btih:abc",
        "file:///tmp/feed",
        "javascript:alert(1)",
        "https:///missing-host",
    ):
        assert dispatch_feed_url_product_action(
            target,
            opener=lambda url: opened.append(url) or True,
            request_saver_exit=lambda: exited.append(True),
            interactive_build=False,
        ) is False
    assert opened == []
    assert exited == []

    assert dispatch_feed_url_product_action(
        "https://example.test/item",
        opener=lambda url: opened.append(url) or True,
        request_saver_exit=lambda: exited.append(True),
        interactive_build=False,
    ) is True
    assert opened == ["https://example.test/item"]
    assert exited == [True]

class _DeferredManager:
    """Deterministic worker admission; a specific endpoint may retire in flight."""

    def __init__(self):
        self.tasks = []

    def submit_io_task(self, work, *, callback, **_kwargs):
        self.tasks.append((work, callback))

    def finish(self, index):
        work, callback = self.tasks[index]
        try:
            callback(SimpleNamespace(success=True, result=work()))
        except Exception as exc:
            callback(SimpleNamespace(success=False, error=exc))


def _fetched(consumer) -> int:
    """Publications of fetched results, not counting the family startup barrier's metadata-only
    republish (the same result with ``initial_admission_complete`` turned True, 5.0.6), which
    must close the barrier exactly once after them."""
    results = [result for result, _from_cache in consumer.accepted]
    barrier = [index for index, result in enumerate(results) if index and result.initial_admission_complete
               and not results[index - 1].initial_admission_complete
               and replace(results[index - 1], initial_admission_complete=True) == result]
    assert len(barrier) <= 1 and (not results or results[-1].initial_admission_complete)
    return len(results) - len(barrier)


def _lease_for_url(manager, *, slot, url, generation=81):
    config = CustomFeedConfig.from_mapping(slot, {
        "enabled": True, "name": "Probe", "feed_url": url,
        "refresh_minutes": 15,
    })
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(config, 15), generation=generation,
        manager=manager, ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None), task_priority=0,
    )
    consumer = _Consumer(generation)
    lease.attach_consumer(consumer)
    return lease, consumer


def test_retiring_one_endpoint_cancels_only_its_queued_work_and_prunes_state(monkeypatch):
    manager = _DeferredManager()
    sources = {}

    def source_for(_owner, state):
        source = sources.setdefault(state.spec.cache_key, _Source(_result()))
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    first, abandoned = _lease_for_url(
        manager, slot="feeds_custom_1", url="https://example.test/one.xml")
    second, retained = _lease_for_url(
        manager, slot="feeds_custom_2", url="https://example.test/two.xml")
    assert first.start() and second.start()
    owner = first._owner
    first_key, second_key = first.config.source_spec.cache_key, second.config.source_spec.cache_key
    assert owner is second._owner and len(manager.tasks) == 2
    first.retire()
    assert first_key in owner._states and second_key in owner._states
    assert owner._states[first_key].work_cancel.is_set()
    assert not owner._states[second_key].work_cancel.is_set()
    manager.finish(0)
    assert first_key not in owner._states
    assert not abandoned.accepted
    manager.finish(1)
    assert _fetched(retained) == 1
    assert sources[second_key].cache_calls == 1
    assert feed_runtime.shared_feed_owner_count() == 1
    second.retire()
    assert feed_runtime.shared_feed_owner_count() == 0


def test_shared_endpoint_is_cancelled_only_after_its_last_active_lease(monkeypatch):
    manager = _DeferredManager()
    source = _Source(_result())

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    first, first_consumer = _lease_for_url(
        manager, slot="feeds_custom_1", url="https://example.test/shared.xml")
    second, second_consumer = _lease_for_url(
        manager, slot="feeds_custom_2", url="https://example.test/shared.xml")
    assert first.start() and second.start() and len(manager.tasks) == 1
    state = next(iter(first._owner._states.values()))
    first.stop()
    assert not state.work_cancel.is_set()
    manager.finish(0)
    assert not first_consumer.accepted and _fetched(second_consumer) == 1
    assert source.cache_calls == 1
    first.retire()
    second.retire()


def test_cancelled_inflight_source_never_publishes_on_reactivation(monkeypatch):
    manager = _DeferredManager()
    source = _Source(_result())

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease, consumer = _lease_for_url(
        manager, slot="feeds_custom_1", url="https://example.test/reuse.xml")
    assert lease.start() and len(manager.tasks) == 1
    lease.stop()
    assert lease.start()
    # The old work was canceled; reattachment must wait for its completion,
    # then issue a new cache-first admission, not publish the abandoned result.
    assert len(manager.tasks) == 1
    manager.finish(0)
    assert len(manager.tasks) == 2 and not consumer.accepted
    manager.finish(1)
    assert source.cache_calls == 1 and _fetched(consumer) == 1
    lease.retire()


class _FreshOnRefresh(_Source):
    """Cached result first; every network refresh succeeds now."""

    def refresh(self, *, force=False):
        self.refresh_calls += 1
        return _result()


class _ClockedRefresh(_Source):
    """Cached result first; every network refresh succeeds at the test's clock."""

    def __init__(self, result, clock):
        super().__init__(result)
        self._clock = clock

    def refresh(self, *, force=False):
        self.refresh_calls += 1
        return _result(self._clock())


def _batch_owner(monkeypatch, ages_s, *, backoff=None, clock=None, consumers=None):
    """One owner over cached sources last refreshed ``ages_s`` ago (refreshes stamped by ``clock`` when given).

    A lease holds its consumer weakly: pass ``consumers`` (a list) to keep them, and their results, alive.
    """
    now = time.time()
    sources = {}

    def source_for(_owner, state):
        host = state.spec.url.split("/")[2]
        state.source = sources[host]
        return state.source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    manager = _Manager()
    leases = []
    for index, age in enumerate(ages_s):
        host = f"s{index}.example"
        cached = _result(now - age)
        if backoff and index in backoff:
            cached = FeedRefreshResult(
                cached.status, cached.snapshot,
                FeedHealth(last_checked_at=now - age, last_success_at=now - age,
                           backoff_until=now + backoff[index]),
                changed=False,
            )
        sources[host] = _FreshOnRefresh(cached) if clock is None else _ClockedRefresh(cached, clock)
        config = CustomFeedConfig.from_mapping(
            f"feeds_custom_{index % len(CUSTOM_FEED_WIDGET_IDS) + 1}",   # slots repeat; the endpoint is the key
            {"enabled": True, "name": host, "feed_url": f"https://{host}/feed.xml"},
        )
        lease = FeedRuntimeLease(
            config=FeedRuntimeConfig.from_custom(config, 15), generation=77, manager=manager,
            ui_dispatch=lambda fn: fn(), schedule=lambda _ms, _fn: (lambda: None), task_priority=0,
        )
        consumer = _Consumer(77)
        lease.attach_consumer(consumer)
        if consumers is not None:
            consumers.append(consumer)
        leases.append(lease)
    for lease in leases:
        assert lease.start()
    owner = leases[0]._owner
    assert all(lease._owner is owner for lease in leases)
    return owner, leases, sources, now


def test_sources_due_close_together_are_not_pulled_into_one_burst(monkeypatch):
    # 15 min cadence, three sources on their own slots (300 s apart). When the first falls due, only that source is
    # admitted; the old 25%-of-interval batch window would have pulled the next one early and made their HTTP/parse
    # work collide every cycle.
    clock = [time.time()]
    owner, leases, sources, now = _batch_owner(monkeypatch, (600, 420, 100), clock=lambda: clock[0])
    assert all(source.refresh_calls == 0 for source in sources.values())
    owner._now = lambda: clock[0]                  # a refresh succeeds at the owner's own time
    order = sorted(owner._states.values(), key=lambda state: state.due_at)
    dues = [state.due_at for state in order]
    hosts = [state.spec.url.split("/")[2] for state in order]
    calls = lambda: [sources[host].refresh_calls for host in hosts]
    clock[0] = dues[0]
    owner._admit_due_work()
    assert calls() == [1, 0, 0]

    # The small family cooldown is event-driven through the existing
    # single-shot deadline. It must not turn into an early-admission window.
    clock[0] = dues[0] + feed_runtime._REMOTE_SOURCE_STAGGER_S
    owner._admit_due_work()
    assert calls() == [1, 0, 0]

    clock[0] = dues[1]
    owner._admit_due_work()
    assert calls() == [1, 1, 0]
    for lease in leases:
        lease.retire()


def test_fourteen_sources_take_evenly_spread_slots_at_startup(monkeypatch):
    # Soak 13 Dec: the last success plus the interval kept 14 sources in a 45-second train every 15 minutes. Cards bind
    # one by one, and each activation re-spreads the slots, so a 5-minute-old cache lands every source on its own slot.
    owner, leases, sources, now = _batch_owner(monkeypatch, (300.0,) * 14)
    assert all(source.refresh_calls == 0 for source in sources.values())   # none due yet
    spacing = 900.0 / 14
    dues = sorted(state.due_at for state in owner._states.values())
    assert all(abs((later - earlier) - spacing) < 1e-4 for earlier, later in zip(dues, dues[1:]))
    floor = now - 300.0 + 900.0 - spacing          # never sooner than one spacing before a full interval
    assert floor - 1e-4 <= dues[0] and dues[-1] < floor + 900.0
    for lease in leases:
        lease.retire()


def test_a_catch_up_train_lands_each_source_on_its_own_slot(monkeypatch):
    # After a resume every source is overdue: the catch-up still runs at once (serialized, one source per cooldown),
    # and each refresh's own success puts that source on its slot, so the next cycle has no train.
    clock = [time.time()]
    owner, leases, sources, _ = _batch_owner(monkeypatch, (3 * 3600.0,) * 14, clock=lambda: clock[0])
    owner._now = lambda: clock[0]
    for _step in range(20):
        if all(source.refresh_calls for source in sources.values()):
            break
        clock[0] += 3.0                            # each catch-up refresh is admitted once the cooldown passes
        owner._admit_due_work()
    assert all(source.refresh_calls == 1 for source in sources.values())
    states = list(owner._states.values())
    successes = sorted(state.last_result.health.last_success_at for state in states)
    assert successes[-1] - successes[0] < 60.0     # the catch-up itself was one train
    spacing = 900.0 / 14
    dues = sorted(state.due_at for state in states)
    assert all(later - earlier >= spacing - 1e-4 for earlier, later in zip(dues, dues[1:]))
    for state in states:
        success = state.last_result.health.last_success_at
        assert success + 900.0 - spacing - 1e-4 <= state.due_at < success + 2 * 900.0
    for lease in leases:
        lease.retire()


def test_a_catch_up_after_a_resume_commits_each_card_once(monkeypatch):
    # Soak 13 Dec: after a resume, 36 refreshes at 14:02-14:03 each committed on its own. A catch-up reopens the family
    # barrier: no card receives a complete result during the train, and each receives exactly one when it settles.
    clock = [time.time()]
    consumers = []
    owner, leases, sources, _ = _batch_owner(
        monkeypatch, (60.0,) * 4, clock=lambda: clock[0], consumers=consumers)
    owner._now = lambda: clock[0]
    assert owner._initial_admission_complete             # startup settled on the fresh cache
    for consumer in consumers:
        consumer.accepted.clear()
    complete = lambda consumer: [result for result, _cached in consumer.accepted if result.initial_admission_complete]
    clock[0] += 3 * 3600.0                               # the resume: every source overdue
    for _step in range(20):
        owner._admit_due_work()
        if all(source.refresh_calls for source in sources.values()):
            break
        assert not any(complete(consumer) for consumer in consumers)   # nothing commits mid-train
        clock[0] += 3.0                                  # the next source enters once the cooldown passes
    assert all(source.refresh_calls == 1 for source in sources.values())
    assert owner._initial_admission_complete
    for consumer in consumers:
        assert len(complete(consumer)) == 1
        result = consumer.accepted[-1][0]
        assert result is complete(consumer)[0] and result.presentation_settled
    for lease in leases:
        lease.retire()


def test_a_manual_refresh_of_many_publishers_is_not_a_catch_up(monkeypatch, caplog):
    # Audit, 14 Dec: a manual NEWS refresh makes every publisher of the card due at once, which read as a catch-up and
    # reopened the whole family's barrier, holding every other card's commits until it settled.
    import logging

    clock = [time.time()]
    owner, leases, sources, _ = _batch_owner(monkeypatch, (60.0,) * 4, clock=lambda: clock[0])
    owner._now = lambda: clock[0]
    assert owner._initial_admission_complete
    with caplog.at_level(logging.INFO):
        for lease in leases:                             # how NewsRuntimeService stages a manual refresh
            assert lease.request_refresh(defer_admission=True)
        owner._admit_due_work()
    assert owner._initial_admission_complete
    assert not [record for record in caplog.records if "Catch-up" in record.getMessage()]
    for lease in leases:
        lease.retire()


def test_each_network_refresh_logs_one_line_naming_its_source_and_new_stories(monkeypatch, caplog):
    # Soak 13 Dec: a refresh left only anonymous [REFRESH_GATE] lines. Now one INFO line names the source (its CUSTOM
    # slot, never its URL) and counts the stories the last accepted result did not have.
    import logging

    stale = _result(time.time() - 3 * 3600.0)        # one story, long overdue: refreshed at start

    class _TwoStories(_Source):
        def refresh(self, *, force=False):
            self.refresh_calls += 1
            now = time.time()
            document = FeedDocument(title="Goblin Feed", home_url="https://example.test/", format="rss",
                                    items=(FeedItem("1", "One"), FeedItem("2", "Two")))
            return FeedRefreshResult("available", FeedSnapshot(document, fetched_at=now),
                                     FeedHealth(last_checked_at=now, last_success_at=now), changed=True)

    source = _TwoStories(stale)

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    consumer = _Consumer(31)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config("feeds_custom_2"), 15), generation=31, manager=_Manager(),
        ui_dispatch=lambda fn: fn(), schedule=lambda _ms, _fn: (lambda: None), task_priority=0,
    )
    lease.attach_consumer(consumer)
    with caplog.at_level(logging.INFO):
        assert lease.start()
    assert source.refresh_calls == 1
    lines = [record.getMessage() for record in caplog.records if "[FEEDS] Refresh " in record.getMessage()]
    assert len(lines) == 1
    assert "source=feeds_custom_2 status=available new=1 stories=2 publish_ms=" in lines[0]
    assert "example.test" not in lines[0] and "custom:endpoint" not in lines[0]
    lease.retire()


def test_a_failed_refresh_keeps_its_hold_when_another_source_joins(monkeypatch):
    # Audit, 14 Dec: a failed refresh holds its source for a minute, but an activation edge (another source joining)
    # re-derived every settled source's slot and dropped the hold, so the failed source was due again at once.
    class _Failing(_Source):
        def refresh(self, *, force=False):
            self.refresh_calls += 1
            raise RuntimeError("worker crashed")

    now = time.time()
    failing, fresh = _Failing(_result(now - 3 * 3600.0)), _Source(_result(now))
    sources = {"failing.example": failing, "fresh.example": fresh}

    def source_for(_owner, state):
        state.source = sources[state.spec.url.split("/")[2]]
        return state.source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    manager, leases = _Manager(), []
    for slot, host in (("feeds_custom_1", "failing.example"), ("feeds_custom_2", "fresh.example")):
        config = CustomFeedConfig.from_mapping(slot, {"enabled": True, "name": host,
                                                      "feed_url": f"https://{host}/feed.xml"})
        lease = FeedRuntimeLease(
            config=FeedRuntimeConfig.from_custom(config, 15), generation=51, manager=manager,
            ui_dispatch=lambda fn: fn(), schedule=lambda _ms, _fn: (lambda: None), task_priority=0,
        )
        lease.attach_consumer(_Consumer(51))
        leases.append(lease)
    assert leases[0].start()
    owner = leases[0]._owner
    state = next(iter(owner._states.values()))
    assert failing.refresh_calls == 1 and state.last_result.failure == "worker_failed"
    held = state.due_at
    assert held >= now + 59.0
    assert leases[1].start()                           # the activation edge: the family's sources change
    assert leases[1]._owner is owner and len(owner._slot_keys) == 2
    assert state.due_at == held and failing.refresh_calls == 1
    for lease in leases:
        lease.retire()


def test_the_refresh_gate_logs_its_waits_and_resumes_only_at_debug(caplog):
    import logging

    from core.threading.refresh_transition_gate import RefreshTransitionGate

    gate = RefreshTransitionGate(generation=41)
    resumed = []
    name = "core.threading.refresh_transition_gate"
    with caplog.at_level(logging.DEBUG, logger=name):
        token = gate.begin_refresh((1, "a"), lambda: resumed.append("a"))
        assert token is not None
        assert gate.begin_transition(lambda: resumed.append("transition")) == "deferred"   # transition_waits
        assert gate.begin_refresh((1, "b"), lambda: resumed.append("b")) is None          # refresh_waits
        gate.finish_refresh(token)                    # refresh_finished, then transition_resumes
        gate.end_transition()                         # refresh_resumes
    assert resumed == ["transition", "b"]
    gate_records = [record for record in caplog.records if record.name == name]
    kinds = {record.getMessage().split()[1] for record in gate_records}
    assert kinds == {"transition_waits", "refresh_waits", "refresh_finished", "transition_resumes",
                     "refresh_resumes"}
    assert all(record.levelno == logging.DEBUG for record in gate_records)


def test_no_refresh_gate_line_is_logged_at_info_anywhere():
    # Audit, 14 Dec: after the gate's own five lines went to DEBUG, the engine's transition_deferred was still INFO.
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    product = [path for folder in ("core", "engine", "rendering", "widgets", "ui")
               for path in (root / folder).rglob("*.py")]
    found = [str(path.relative_to(root)) for path in product
             if re.search(r'\.info\(\s*"\[REFRESH_GATE\]', path.read_text(encoding="utf-8", errors="replace"))]
    assert found == []


def test_a_backing_off_source_is_never_pulled_early_into_a_wake_up(monkeypatch):
    owner, leases, sources, now = _batch_owner(
        monkeypatch, (15 * 60, 15 * 60), backoff={1: 60.0})
    assert sources["s0.example"].refresh_calls == 1  # due at start
    assert sources["s1.example"].refresh_calls == 0
    owner._now = lambda: now + 30.0  # persisted backoff still has 30 s remaining
    owner._admit_due_work()
    assert sources["s1.example"].refresh_calls == 0
    owner._now = lambda: now + 60.0
    owner._admit_due_work()
    assert sources["s1.example"].refresh_calls == 1
    for lease in leases:
        lease.retire()


def test_linked_text_only_story_gets_one_artwork_pass_that_reads_its_page(monkeypatch) -> None:
    from core.feeds import artwork_transport

    pages = []
    monkeypatch.setattr(artwork_transport, "fetch_article_head",
                        lambda url, **_kwargs: pages.append(url) or b"<head></head>")
    result = _result()
    linked = FeedItem("1", "One", "https://example.test/one")
    result = FeedRefreshResult(
        result.status,
        FeedSnapshot(FeedDocument("Goblin Feed", "https://example.test/", "rss", (linked,)),
                     fetched_at=result.snapshot.fetched_at),
        result.health,
        changed=False,
    )
    manager = _Manager()
    source = _Source(result)

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(config=FeedRuntimeConfig.from_custom(_config(), 15), generation=5, manager=manager,
                             ui_dispatch=lambda fn: fn(), schedule=lambda delay, callback: (lambda: None),
                             task_priority=0)
    lease.attach_consumer(_Consumer(5))
    try:
        assert lease.start() is True
        assert manager.submissions == 2  # cache load, then one artwork follow-on
        assert pages == ["https://example.test/one"]
    finally:
        lease.retire()


def test_retired_feed_worker_signals_expected_cancellation_not_runtime_failure(monkeypatch):
    manager = _DeferredManager()
    source = _Source(_result())

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease, _consumer = _lease_for_url(
        manager, slot="feeds_custom_1", url="https://example.test/cancel.xml"
    )
    assert lease.start() and len(manager.tasks) == 1
    lease.stop()
    work, _callback = manager.tasks[0]
    with pytest.raises(ExpectedTaskCancellation, match="feed source no longer active"):
        work()
    lease.retire()


def test_initial_admission_barrier_holds_across_eight_staggered_sources(monkeypatch):
    """Eight startup completions still produce one family-wide admission edge.

    This is the deterministic reproduction of the 5-20 fade procession seen
    when serialized startup sources settled one after another. No source may
    advertise initial admission complete until the final active source settles.
    """
    manager = _DeferredManager()
    sources = {}

    def source_for(_owner, state):
        source = sources.setdefault(state.spec.cache_key, _Source(_result()))
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    leases = []
    consumers = []
    for index in range(8):
        spec = feed_runtime.FeedSourceSpec(
            source_id=f"startup_probe_{index}",
            url=f"https://s{index}.example/feed.xml",
            cache_key=f"startup-probe-{index}",
            display_name=f"Probe {index}",
        )
        lease = FeedRuntimeLease(
            config=FeedRuntimeConfig(
                widget_id=f"startup_probe_{index}",
                source_spec=spec,
                refresh_minutes=15,
                show_images=False,
                view_mode="list",
                item_limit=3,
            ),
            generation=812,
            manager=manager,
            ui_dispatch=lambda fn: fn(),
            schedule=lambda _ms, _fn: (lambda: None),
            task_priority=0,
        )
        consumer = _Consumer(812)
        lease.attach_consumer(consumer)
        leases.append(lease)
        consumers.append(consumer)
        assert lease.start() is True

    assert len(manager.tasks) == 8
    owner = leases[0]._owner
    assert all(lease._owner is owner for lease in leases)

    for index in range(7):
        manager.finish(index)
        assert owner._initial_admission_complete is False
        assert consumers[index].accepted
        assert all(
            not accepted.initial_admission_complete
            for consumer in consumers
            for accepted, _from_cache in consumer.accepted
        )

    manager.finish(7)
    assert owner._initial_admission_complete is True
    assert all(consumer.accepted for consumer in consumers)
    assert all(
        consumer.accepted[-1][0].initial_admission_complete is True
        for consumer in consumers
    )

    for lease in leases:
        lease.retire()


def test_initial_admission_barrier_waits_for_every_active_source(monkeypatch):
    """Staggered startup is one family admission, never one fade per source."""
    manager = _DeferredManager()
    sources = {}

    def source_for(_owner, state):
        source = sources.setdefault(state.spec.cache_key, _Source(_result()))
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    first, first_consumer = _lease_for_url(
        manager, slot="feeds_custom_1", url="https://example.test/one.xml"
    )
    second, second_consumer = _lease_for_url(
        manager, slot="feeds_custom_2", url="https://example.test/two.xml"
    )
    assert first.start() and second.start()
    assert len(manager.tasks) == 2

    manager.finish(0)
    assert first_consumer.accepted
    assert first_consumer.accepted[-1][0].initial_admission_complete is False
    assert not second_consumer.accepted

    manager.finish(1)
    assert second_consumer.accepted
    assert first_consumer.accepted[-1][0].initial_admission_complete is True
    assert second_consumer.accepted[-1][0].initial_admission_complete is True
    assert first._owner._initial_admission_complete is True

    first.retire()
    second.retire()


def test_last_active_feed_lease_closes_lazy_parse_process(monkeypatch):
    """Dormant FEEDS owns no resident parser process."""
    manager = _Manager()
    source = _Source(_result())

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    lease = FeedRuntimeLease(
        config=FeedRuntimeConfig.from_custom(_config(), 15),
        generation=909,
        manager=manager,
        ui_dispatch=lambda fn: fn(),
        schedule=lambda _ms, _fn: (lambda: None),
        task_priority=0,
    )
    lease.attach_consumer(_Consumer(909))
    assert lease.start()
    owner = lease._owner

    class Parser:
        def __init__(self):
            self.closed = 0
        def close(self):
            self.closed += 1

    parser = Parser()
    owner._parse_process = parser
    lease.stop()
    assert parser.closed == 1
    assert owner._parse_process is None
    lease.retire()
