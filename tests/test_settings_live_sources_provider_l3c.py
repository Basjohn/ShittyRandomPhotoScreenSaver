"""L3-c: a Settings session that changes the photo sources or the Media widget's provider keeps the running generation.

Sources: every ``sources`` key the engine's source initialisation reads is the ``SOURCES`` group, held while the dialog
is open (the engine's own source route defers while Settings is open) and applied at the kept close by ONE in-place
rebuild of the sources, the queue, the prefetcher and the background refresh
(``engine_handlers.reinitialize_sources_in_place``); a failed rebuild is the labelled rebuild with the change handed on.
Provider: ``widgets.media.provider`` is a family leaf of the Media instance; the binder's config move reaches the model's
``apply_config``, which hands the provider to its Media and app-volume runtime services.

Gates, each with a negative control:

* the close: a source edit keeps the generation and rebuilds the sources once, while parked, before the unpark; a
  dialog-only source key and a reverted edit rebuild nothing; a failed in-place rebuild takes the rebuild with the
  change handed on;
* the engine: what the in-place rebuild leaves running (folders, queue, ratio, coordinator settings, the cache's budget,
  prefetcher, refresh timer) equals what a fresh start's source initialisation configures from the same store, built by
  the REAL engine methods, a cache budget changed with the sources included; the old refresh timer is stopped and
  deleted, the old coordinator stopped once;
* the provider: on the REAL display manager (two offscreen displays), a session's provider edit leaves every display's
  Media model and both runtime services on the provider a fresh bind reads from the store, and keeps the generation.

Stored values are test-owned (temporary folders, a synthetic feed address that is never fetched: the coordinator is a
double); expectations come from the store and the fresh-start route, never pinned values.
"""
from __future__ import annotations

import types
from types import SimpleNamespace

import pytest

from tests._display_manager_doubles import settings_exit_at_once
from engine import engine_handlers as h
from engine import settings_live_apply as live
from tests.test_settings_live_apply_l2b import live_rig  # noqa: F401  (fixture)
from tests.test_settings_live_apply_l2b_manager import _two_displays
from tests.test_settings_live_edit_l2c import _deliver
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


# --- the classification ---------------------------------------------------------------------------------------------

def _stored_source_keys(settings) -> list[str]:
    """The flat ``sources`` keys this store holds (the store names the section's leaves flat, pools per leaf)."""
    section = settings.get("sources")
    keys = []
    for leaf, value in dict(section).items():
        if isinstance(value, dict):
            keys.extend(f"sources.{leaf}.{inner}" for inner in value)
        else:
            keys.append(f"sources.{leaf}")
    return keys


def test_every_stored_source_key_is_the_sources_group_or_dialog_read(settings_manager):
    keys = _stored_source_keys(settings_manager)
    assert keys
    for key in keys:
        assert live.FLAT_APPEARANCE_KEYS.get(key) in {live.SOURCES, live.DIALOG_READ}, key
        assert live.changes_image_sources(key) == (live.FLAT_APPEARANCE_KEYS[key] == live.SOURCES), key
    assert live.changes_image_sources("sources") and live.changes_image_sources("sources.synth_unknown")
    assert not live.changes_image_sources("widgets.media")


# --- the close ------------------------------------------------------------------------------------------------------

@pytest.fixture
def srig(live_rig, monkeypatch):  # noqa: F811
    """L2-b's ordering rig; the in-place source rebuild records its turn in the order and returns ``srig.rebuilds``."""
    rig_ = live_rig
    rig_.rebuilds = True
    monkeypatch.setattr(h, "reinitialize_sources_in_place", lambda engine: rig_.order.append("sources") or rig_.rebuilds)
    return rig_


def _source_session(rig_, tmp_path, *, key="sources.folders", value=None):
    rig_.open()
    rig_.manager.set(key, [str(tmp_path / "synth_photos")] if value is None else value)
    rig_.engine._sources_changed_during_settings = True       # what the engine's own source route does while open
    _deliver()
    assert "sources" not in rig_.order                         # held while open: nothing rebuilds per edit
    _close(rig_)


def test_a_source_edit_keeps_the_generation_and_rebuilds_the_sources_once_while_parked(srig, tmp_path):
    _source_session(srig, tmp_path)
    assert srig.stops == []
    assert srig.order == ["park", "sources", "snapshot", "renew", "unpark", "finish"]
    assert srig.engine._sources_changed_during_settings is False
    assert srig.engine._settings_session is None and srig.engine._settings_dialog_active is False


def test_a_source_edit_beside_an_appearance_edit_applies_both_in_place(srig, tmp_path):
    srig.open()
    srig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    srig.manager.set("sources.local_ratio", int(srig.manager.get("sources.local_ratio")) % 100 + 1)
    srig.engine._sources_changed_during_settings = True
    _close(srig)
    assert srig.stops == [] and srig.order[:3] == ["park", "sources", "snapshot"] and "unpark" in srig.order


def test_negative_control_without_the_sources_entry_a_source_edit_rebuilds(srig, tmp_path, monkeypatch):
    monkeypatch.setattr(live, "FLAT_APPEARANCE_KEYS",
                        {k: v for k, v in live.FLAT_APPEARANCE_KEYS.items() if k != "sources.folders"})
    _source_session(srig, tmp_path)
    assert srig.stops == [{"exit_app": False, "reason": "settings"}] and srig.order == ["park"]


def test_a_failed_in_place_rebuild_is_the_labelled_rebuild_with_the_change_handed_on(srig, tmp_path, caplog):
    srig.rebuilds = False
    _source_session(srig, tmp_path)
    assert srig.stops == [{"exit_app": False, "reason": "settings"}] and srig.order == ["park", "sources"]
    (restart,) = srig.continued()
    assert restart.args[-1] is True and srig.engine._sources_changed_during_settings is True
    assert any("Sources not reinitialized in place" in r.getMessage() for r in caplog.records)


def test_appearance_failure_after_source_success_does_not_request_another_source_rebuild(srig, tmp_path, monkeypatch):
    monkeypatch.setattr(live, "apply_live_appearance", lambda *_args, **_kw: "synthetic appearance refusal")
    _source_session(srig, tmp_path)
    assert srig.stops == [{"exit_app": False, "reason": "settings"}]
    assert srig.order.count("sources") == 1
    (restart,) = srig.continued()
    assert restart.args[-1] is False
    assert srig.engine._sources_changed_during_settings is False


def test_refusal_before_source_stage_preserves_journaled_change_without_event_flag(srig, tmp_path, monkeypatch):
    from engine import settings_session as session_module

    apply = session_module._apply_appearance_in_place

    def refuse_changed_manager(engine, session):
        session.manager_identity = 0
        return apply(engine, session)

    monkeypatch.setattr(session_module, "_apply_appearance_in_place", refuse_changed_manager)
    srig.open()
    srig.manager.set("sources.folders", [str(tmp_path / "new_sources")], emit_change=False)
    assert not srig.engine._sources_changed_during_settings
    _close(srig)
    assert "sources" not in srig.order
    (restart,) = srig.continued()
    assert restart.args[-1] is True


@pytest.mark.parametrize("waiting_for_first_sources", [False, True])
def test_stopped_session_preserves_or_serves_the_source_flag_set_before_open(srig, waiting_for_first_sources):
    srig.engine._running = False
    srig.engine._image_sources_waiting_for_display = waiting_for_first_sources
    srig.engine._sources_changed_during_settings = True
    srig.open()
    assert srig.engine._settings_session.sources_deferred_at_open
    _close(srig)
    assert srig.stops == []
    assert srig.engine._running is False
    assert srig.order.count("sources") == (0 if waiting_for_first_sources else 1)
    assert srig.engine._sources_changed_during_settings is waiting_for_first_sources


def test_a_dialog_only_source_key_settles_the_deferral_and_rebuilds_nothing(srig, tmp_path):
    _source_session(srig, tmp_path, key="sources.mode", value=f"{srig.manager.get('sources.mode')}_synth")
    assert srig.stops == [] and "sources" not in srig.order
    assert srig.engine._sources_changed_during_settings is False   # the running sources are what the store names


def test_a_reverted_source_edit_settles_the_deferral_and_rebuilds_nothing(srig, tmp_path):
    start = srig.manager.get("sources.folders")
    srig.open()
    srig.manager.set("sources.folders", [str(tmp_path / "synth_photos")])
    srig.manager.set("sources.folders", start)
    srig.engine._sources_changed_during_settings = True
    _close(srig)
    assert srig.stops == [] and "sources" not in srig.order
    assert srig.engine._sources_changed_during_settings is False


def test_negative_control_the_deferral_alone_decides_and_a_reverted_edit_rebuilds(srig, tmp_path, monkeypatch):
    """Before L3-c the deferral flag alone decided: the same reverted edit took the full rebuild."""
    from engine import settings_session as s
    monkeypatch.setattr(s, "_image_sources_changed",
                        lambda engine, session, net_keys: bool(engine._sources_changed_during_settings))
    start = srig.manager.get("sources.folders")
    srig.open()
    srig.manager.set("sources.folders", [str(tmp_path / "synth_photos")])
    srig.manager.set("sources.folders", start)
    srig.engine._sources_changed_during_settings = True
    _close(srig)
    assert "sources" in srig.order          # a source rebuild for a store that names the running sources


# --- the engine: the in-place rebuild equals a fresh start's source initialisation ----------------------------------

class _Coordinator:
    """The RSS coordinator where the network would be touched: its settings and its stop route."""

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.stop_calls = 0
        self.is_stopped = False
        self.state = None
        self.source_count = len(kwargs.get("feed_urls") or ())

    def request_stop(self):
        self.stop_calls += 1
        self.is_stopped = True

    def warm_cache(self):
        return 0

    def get_cached_images(self):
        return []

    def settings(self):
        k = self.kwargs
        return (tuple(k["feed_urls"] or ()), k["pool_selection"], k["save_to_disk"], k["save_directory"],
                k["target_total_images"])


class _Threads:
    """The thread manager's scheduling surface: recurring timers are real (never started windows), recorded."""

    def __init__(self):
        self.timers = []

    def schedule_recurring(self, interval_ms, callback):
        from PySide6.QtCore import QTimer
        timer = QTimer()
        timer.setInterval(int(interval_ms))
        timer.timeout.connect(callback)
        timer.start()
        self.timers.append(timer)
        return timer

    def single_shot(self, *_a, **_k):
        pass


class _EngineStandIn(SimpleNamespace):
    """Weak-referenceable (the prefetcher holds its engine weakly)."""

    __slots__ = ("__weakref__",)


def _engine(settings):
    """An engine stand-in whose source methods are the REAL ``ScreensaverEngine`` ones."""
    from engine.screensaver_engine import ScreensaverEngine as E

    engine = _EngineStandIn(
        settings_manager=settings, thread_manager=_Threads(), resource_manager=None, display_manager=None,
        folder_sources=[], image_queue=None, rss_coordinator=None, _image_cache=None, _prefetcher=None,
        _rss_refresh_timer=None, _sources_changed_during_settings=False, _image_sources_waiting_for_display=True,
        _image_ban_store=None, _running=True, _shutting_down=False, _prefetch_ahead=2, _runtime_generation=1,
        states=[], rss_loads=0)
    for name in ("_initialize_image_sources", "_initialize_rss_source", "_initialize_sources", "_build_image_queue",
                 "_initialize_cache_prefetcher", "_start_rss_background_refresh_if_needed"):
        setattr(engine, name, types.MethodType(getattr(E, name), engine))
    engine._wallpaper_required_size = lambda: (1920, 1080)
    engine._display_selection_suspended = lambda: False
    engine._background_refresh_rss = lambda: None
    engine._load_rss_images_async = lambda: setattr(engine, "rss_loads", engine.rss_loads + 1)
    engine._transition_state = lambda state: engine.states.append(state.name)
    engine._is_state = lambda *_s: False
    return engine


def _fresh_start(settings):
    """A fresh start's source initialisation (``start``: the image sources, then the background refresh)."""
    engine = _engine(settings)
    engine._sources_changed_during_settings = True
    assert engine._initialize_image_sources()
    engine._start_rss_background_refresh_if_needed()
    return engine


def _running(engine):
    queue, coordinator, prefetcher, timer = (engine.image_queue, engine.rss_coordinator, engine._prefetcher,
                                             engine._rss_refresh_timer)
    return {
        "folders": [str(source.folder_path) for source in engine.folder_sources],
        "queue": sorted(str(meta.local_path) for meta in queue.get_all_images()),
        "local_ratio": queue._local_ratio,
        "coordinator": None if coordinator is None else coordinator.settings(),
        "rss_loads": engine.rss_loads,
        "cache": None if engine._image_cache is None else (engine._image_cache.max_items,
                                                            engine._image_cache.max_memory_bytes),
        "prefetcher": None if prefetcher is None else (
            prefetcher._cache is engine._image_cache, prefetcher._max_pending_requests,
            prefetcher._max_pending_scaled_bytes),
        "timer": None if timer is None else (timer.isActive(), timer.interval()),
    }


@pytest.fixture
def sources_store(qt_app, settings_manager, tmp_path, monkeypatch):
    """A test-owned source configuration: two photo folders, no feed and no pool to start with."""
    import engine.engine_rss as engine_rss
    import engine.screensaver_engine as screensaver_engine

    monkeypatch.setattr(screensaver_engine, "RSSCoordinator", _Coordinator)
    monkeypatch.setattr(engine_rss, "random", SimpleNamespace(randint=lambda _a, _b: 0))   # the refresh jitter
    folders = []
    for name in ("synth_a", "synth_b"):
        folder = tmp_path / name
        folder.mkdir()
        for index in range(2):
            (folder / f"{name}_{index}.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        folders.append(str(folder))
    settings_manager.set("sources.folders", [folders[0]])
    settings_manager.set("sources.rss_feeds", [])
    settings_manager.set("sources.wallpaper_pools.enabled", False)
    settings_manager.set("sources.rss_save_to_disk", False)
    yield settings_manager, folders, tmp_path
    qt_app.processEvents()


def _add_a_feed(settings, folders, tmp_path):
    settings.set("sources.folders", [folders[1]])
    settings.set("sources.rss_feeds", ["https://synthetic.invalid/l3c.rss"])
    settings.set("sources.rss_refresh_minutes", int(settings.get("sources.rss_refresh_minutes")) + 3)
    settings.set("sources.local_ratio", int(settings.get("sources.local_ratio")) % 100 + 1)
    settings.set("sources.rss_save_to_disk", True)
    settings.set("sources.rss_save_directory", str(tmp_path / "synth_saved"))


def test_the_in_place_rebuild_equals_a_fresh_start_and_arms_the_refresh_it_configures(sources_store):
    settings, folders, tmp_path = sources_store
    engine = _fresh_start(settings)
    assert engine.rss_coordinator is None and engine._rss_refresh_timer is None
    _add_a_feed(settings, folders, tmp_path)
    assert h.reinitialize_sources_in_place(engine) is True
    fresh = _fresh_start(settings)
    assert _running(engine) == _running(fresh)
    assert _running(engine)["timer"] is not None and _running(engine)["timer"][0]       # armed by the change
    assert _running(engine)["prefetcher"] is not None and _running(engine)["coordinator"] is not None
    assert engine.states == ["REINITIALIZING", "RUNNING"]


@pytest.mark.parametrize("shown", (False, True))
def test_new_sources_bring_displays_without_a_picture_their_first_one_at_once(sources_store, shown):
    """A saver that found none, and then a folder in Settings: not only at the next change of the wallpaper."""
    settings, folders, tmp_path = sources_store
    engine = _fresh_start(settings)
    asked: list = []
    engine.display_manager = SimpleNamespace(has_presented_image=lambda: shown)
    engine._capture_runtime_identity = lambda: (1, engine.display_manager)
    engine._is_runtime_identity_current = lambda *_a: True
    engine.is_running, engine._loading_in_progress, engine._replacement_watchdog_label = (lambda: True), False, None
    engine.thread_manager.single_shot = lambda _ms, call: call()
    engine._show_next_image = lambda *, origin: asked.append(engine.image_queue.total_images()) or True
    assert h.reinitialize_sources_in_place(engine) is True
    assert (asked == []) if shown else (len(asked) == 1 and asked[0] > 0)


def test_the_in_place_rebuild_stops_the_old_timer_and_coordinator_and_drops_the_refresh_with_the_feed(
        sources_store, qt_app):
    from PySide6.QtCore import QCoreApplication, QEvent
    settings, folders, tmp_path = sources_store
    _add_a_feed(settings, folders, tmp_path)
    engine = _fresh_start(settings)
    old_timer, old_coordinator, old_prefetcher = engine._rss_refresh_timer, engine.rss_coordinator, engine._prefetcher
    assert old_timer is not None and old_timer.isActive()
    destroyed = []
    old_timer.destroyed.connect(lambda *_a: destroyed.append(True))
    settings.set("sources.rss_feeds", [])
    settings.set("sources.folders", [folders[0]])
    engine.rss_loads = 0                                           # count the loads this rebuild starts
    assert h.reinitialize_sources_in_place(engine) is True
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert destroyed == [True]                                     # ``stop_qtimer_safe``: stopped, then deleteLater
    assert old_coordinator.stop_calls == 1 and engine.rss_coordinator is None
    assert old_prefetcher is not None and engine._prefetcher is not None and engine._prefetcher is not old_prefetcher
    assert _running(engine) == _running(_fresh_start(settings))    # no feed: no refresh timer, as a fresh start


def test_negative_control_a_rebuild_that_leaves_the_timer_keeps_a_dead_refresh(sources_store, monkeypatch):
    """The pre-L3-c route: the timer neither stopped nor re-armed (simulated by restoring the old field on return)."""
    settings, folders, tmp_path = sources_store
    _add_a_feed(settings, folders, tmp_path)
    engine = _fresh_start(settings)
    old_timer = engine._rss_refresh_timer
    real = h.reinitialize_sources_in_place

    def without_the_timer(engine_):
        import engine.engine_lifecycle as lifecycle
        monkeypatch.setattr(lifecycle, "stop_qtimer_safe", lambda *_a, **_k: None)
        engine_._start_rss_background_refresh_if_needed = lambda: None
        try:
            return real(engine_)
        finally:
            engine_._rss_refresh_timer = old_timer
    settings.set("sources.rss_feeds", [])
    assert without_the_timer(engine) is True
    assert old_timer.isActive() and engine.rss_coordinator is None                  # a refresh with no feed behind it
    assert _running(engine) != _running(_fresh_start(settings))


def _change_the_cache_budget(settings) -> None:
    """Another stored cache budget and concurrency inside the clamps a fresh start applies (``_initialize_cache_prefetcher``),
    so the start runs them as stored; derived from the stored values, never pinned."""
    items, memory, concurrent = (int(settings.get(key)) for key in
                                 ("cache.max_items", "cache.max_memory_mb", "cache.max_concurrent"))
    settings.set("cache.max_items", items + 1 if items < 32 else items - 1)
    settings.set("cache.max_memory_mb", memory + 32 if memory <= 224 else memory - 32)
    settings.set("cache.max_concurrent", concurrent % 4 + 1)


def test_a_cache_budget_changed_with_the_sources_is_what_the_in_place_rebuild_runs(sources_store):
    settings, folders, _tmp_path = sources_store
    engine = _fresh_start(settings)
    before = _running(engine)
    settings.set("sources.folders", [folders[1]])
    _change_the_cache_budget(settings)
    assert h.reinitialize_sources_in_place(engine) is True
    assert _running(engine) == _running(_fresh_start(settings))
    assert _running(engine)["cache"] != before["cache"] and _running(engine)["prefetcher"] != before["prefetcher"]


def test_negative_control_a_rebuild_over_the_old_cache_keeps_the_starts_budget(sources_store):
    """The route before 7 Dec: only the prefetcher replaced, over the cleared old cache."""
    import engine.image_pipeline as pipeline

    settings, folders, _tmp_path = sources_store
    engine = _fresh_start(settings)
    engine._initialize_cache_prefetcher = lambda: setattr(engine, "_prefetcher", pipeline.build_image_prefetcher(engine))
    settings.set("sources.folders", [folders[1]])
    _change_the_cache_budget(settings)
    assert h.reinitialize_sources_in_place(engine) is True
    assert _running(engine)["cache"] != _running(_fresh_start(settings))["cache"]


def test_no_valid_source_fails_the_in_place_rebuild(sources_store):
    settings, _folders, tmp_path = sources_store
    engine = _fresh_start(settings)
    settings.set("sources.folders", [])
    assert h.reinitialize_sources_in_place(engine) is False
    assert engine.states == ["REINITIALIZING", "RUNNING"]


@pytest.mark.parametrize("stage", ["prefetch invalidation", "cache clear", "prefetch replacement"])
def test_a_source_owner_failure_refuses_success_and_names_the_stage(sources_store, monkeypatch, caplog, stage):
    import engine.image_pipeline as pipeline

    settings, folders, _tmp_path = sources_store
    engine = _fresh_start(settings)
    old_prefetcher, old_queue = engine._prefetcher, engine.image_queue
    assert old_prefetcher is not None
    settings.set("sources.folders", [folders[1]])

    def fail(*_args, **_kwargs):
        raise OSError("injected source owner failure")

    if stage == "prefetch invalidation":
        monkeypatch.setattr(old_prefetcher, "clear_inflight", fail)
    elif stage == "cache clear":
        monkeypatch.setattr(engine._image_cache, "clear", fail)
    else:
        monkeypatch.setattr(pipeline, "build_image_prefetcher", fail)
    with pytest.raises(OSError, match="injected source owner failure"):
        h.reinitialize_sources_in_place(engine)
    assert stage in caplog.text and "[SOURCES]" in caplog.text
    assert engine.states == ["REINITIALIZING", "RUNNING"]
    if stage == "prefetch invalidation":
        # A failed invalidation retains the owner reference; this does not claim cancellation succeeded.
        assert engine._prefetcher is old_prefetcher and engine.image_queue is old_queue
    else:
        assert engine._prefetcher is None, "an invalidated old prefetcher must not survive as the installed owner"


def test_a_real_prefetch_replacement_failure_takes_the_labelled_settings_rebuild(
        sources_store, live_rig, monkeypatch, caplog):
    import engine.image_pipeline as pipeline

    settings, folders, _tmp_path = sources_store
    source_engine = _fresh_start(settings)
    rebuild = h.reinitialize_sources_in_place

    def fail(*_args, **_kwargs):
        raise OSError("injected replacement failure")

    monkeypatch.setattr(pipeline, "build_image_prefetcher", fail)
    # Drive the actual source method from the actual session close; only the display lifecycle is the existing rig.
    monkeypatch.setattr(h, "reinitialize_sources_in_place", lambda _engine: rebuild(source_engine))
    live_rig.open()
    settings.set("sources.folders", [folders[1]])
    _deliver()
    _close(live_rig)
    assert live_rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert source_engine._prefetcher is None
    assert live_rig.engine._sources_changed_during_settings is True
    (restart,) = live_rig.continued()
    assert restart.args[-1] is True
    assert "prefetch replacement" in caplog.text and "full rebuild" in caplog.text


@pytest.mark.parametrize("failure", ["prefetch invalidation", "cache clear", "prefetch replacement", "empty queue"])
def test_direct_source_event_failure_queues_existing_reconstruction_once(
        sources_store, monkeypatch, caplog, failure):
    import engine.image_pipeline as pipeline
    from core.events.event_system import EventSystem
    from engine.screensaver_engine import ScreensaverEngine

    settings, folders, tmp_path = sources_store
    engine = _fresh_start(settings)
    engine.display_manager = SimpleNamespace(_runtime_generation=1)
    engine._display_initialized = True
    engine._settings_dialog_active = False
    engine._pending_runtime_destruction_barrier = None
    engine._pending_custom_layout_reload_intent = None
    engine._terminal_shutdown_requested = False
    engine._on_sources_changed = types.MethodType(ScreensaverEngine._on_sources_changed, engine)
    scheduled = []
    stopped = []
    continuations = []
    engine.stop = lambda **kwargs: stopped.append(kwargs)
    monkeypatch.setattr(h.ThreadManager, "single_shot", staticmethod(lambda _ms, cb: scheduled.append(cb)))
    monkeypatch.setattr(h, "log_lifecycle_resource_snapshot", lambda *_a, **_k: None)
    monkeypatch.setattr("engine.runtime_destruction.continue_after_runtime_destruction",
                        lambda _engine, callback: continuations.append(callback))

    def fail(*_args, **_kwargs):
        raise OSError("injected direct source failure")

    if failure == "prefetch invalidation":
        monkeypatch.setattr(engine._prefetcher, "clear_inflight", fail)
    elif failure == "cache clear":
        monkeypatch.setattr(engine._image_cache, "clear", fail)
    elif failure == "prefetch replacement":
        monkeypatch.setattr(pipeline, "build_image_prefetcher", fail)
    if failure == "empty queue":
        empty = tmp_path / "synth_empty_direct"
        empty.mkdir()
        settings.set("sources.folders", [str(empty)])
    else:
        settings.set("sources.folders", [folders[1]])
    events = EventSystem()
    events.subscribe("settings.changed", types.MethodType(ScreensaverEngine._on_settings_changed, engine))
    events.publish("settings.changed", {"key": "sources.folders"})
    assert len(scheduled) == 1 and not stopped, "never reconstruct inside the Settings event callback"
    assert scheduled[0].func is h._admit_custom_layout_reload
    assert engine._pending_custom_layout_reload_intent.request_kind == "sources_reconfiguration_failed"
    assert engine._sources_changed_during_settings is True
    assert "[SOURCES]" in caplog.text and "reconstruction" in caplog.text
    # Another change cannot retry partial work while the same recovery is queued.
    monkeypatch.setattr(h, "reinitialize_sources_in_place", lambda _engine: pytest.fail("repeated source rebuild"))
    events.publish("settings.changed", {"key": "sources.local_ratio"})
    assert len(scheduled) == 1
    scheduled[0]()
    assert stopped == [{"exit_app": False, "reason": "custom_edit"}]
    assert len(continuations) == 1 and continuations[0].func is h._restart_after_custom_runtime_destroyed


@pytest.mark.parametrize("replacement", [False, True])
def test_persistent_prefetch_failure_cannot_be_hidden_by_bootstrap(sources_store, monkeypatch, caplog, replacement):
    import engine.image_pipeline as pipeline

    settings, folders, _tmp_path = sources_store
    engine = _fresh_start(settings) if replacement else _engine(settings)
    if replacement:
        settings.set("sources.folders", [folders[1]])
        engine._sources_changed_during_settings = True

    def fail(*_args, **_kwargs):
        raise OSError("persistent prefetch failure")

    monkeypatch.setattr(pipeline, "build_image_prefetcher", fail)
    if replacement:
        with pytest.raises(OSError, match="persistent prefetch failure"):
            h.reinitialize_sources_in_place(engine)
        assert engine._prefetcher is None
    # The real bootstrap seam is used by both initial initialization and replacement display construction.
    with pytest.raises(OSError, match="persistent prefetch failure"):
        engine._initialize_image_sources()
    assert "[CACHE] Cache/prefetch initialization failed" in caplog.text
    assert engine._prefetcher is None
    if replacement:
        assert engine._sources_changed_during_settings is True, "failure must not acknowledge the source change"


# --- the Media provider ---------------------------------------------------------------------------------------------

@pytest.fixture
def media_displays(rig, qt_app, settings_manager, monkeypatch, qtbot):  # noqa: F811
    """The journal rig over the REAL display manager (two offscreen displays) with the Media widget bound."""
    from engine import paused_overlay

    # PAUSED, the exit's fade-out and its reveal complete at once (as in the l2c real_rig); their timings are proven,
    # stepped, in tests/test_settings_exit_renewal.py and tests/test_settings_paused_overlay.py.
    settings_exit_at_once(monkeypatch)
    for name in ("SETTINGS_PAUSED_FADE_MS", "PAUSED_GLOW_PULSE_MS"):
        monkeypatch.setattr(paused_overlay, name, 0)
    settings_manager.set("widgets.media.enabled", True)
    generator = _two_displays(qt_app, settings_manager, monkeypatch, qtbot, unentried=False)
    manager = next(generator)
    rig.engine.display_manager = manager
    rig.engine.pause_owner.bind(manager.pause)               # the engine binds its live generation to the pause owner
    try:
        yield rig, manager
    finally:
        _deliver()
        next(generator, None)


def _other_provider(current: str) -> str:
    from core.media.provider_registry import MEDIA_PROVIDER_REGISTRY
    return next(provider for provider in MEDIA_PROVIDER_REGISTRY if provider != current)


def _media_models(manager):
    models = [unit.presenter.presentation_for_widget_id("media") for unit in manager.displays]
    assert all(models), "the Media widget is bound on every display"
    return [presentation.model for presentation in models]


def _store_provider(settings) -> str:
    from core.media.provider_registry import preserve_provider_setting
    return preserve_provider_setting(settings.get_widgets_map()["media"]["provider"])


def _providers(manager):
    return [(m.config.provider, m._runtime_service.provider, m._volume_runtime_service.configured_provider)
            for m in _media_models(manager)]


def _provider_session(rig_, manager):
    start = _store_provider(rig_.manager)
    assert {p for row in _providers(manager) for p in row} == {start}
    rig_.open()
    target = _other_provider(start)
    rig_.manager.set("widgets.media.provider", target)
    _deliver()
    _close(rig_)
    return start, target


def test_a_provider_edit_reaches_the_media_runtime_on_every_display_and_keeps_the_generation(media_displays):
    rig_, manager = media_displays
    _start, target = _provider_session(rig_, manager)
    assert rig_.stops == [] and rig_.engine.display_manager is manager
    fresh = _store_provider(rig_.manager)               # what a fresh bind's services and model read
    assert fresh == target
    assert _providers(manager) == [(fresh, fresh, fresh)] * len(manager.displays)
    assert rig_.manager.get("widgets.media.provider") == target                     # never written back


def test_negative_control_without_the_provider_leaf_the_edit_rebuilds(media_displays, monkeypatch):
    rig_, manager = media_displays
    monkeypatch.setitem(live.APPEARANCE_TABLE, "widgets.media",
                        {k: v for k, v in live.APPEARANCE_TABLE["widgets.media"].items() if k != "provider"})
    _provider_session(rig_, manager)
    assert rig_.stops == [{"exit_app": False, "reason": "settings"}]


def _retire_the_shared_owner(manager, monkeypatch, start: str) -> None:
    """Each Media lease's shared owner as a retired one: ``set_provider`` refuses (``_SharedMediaRuntimeOwner`` returns
    False when ``_retired``), so ``set_provider_runtime`` puts the owner's old provider back on the lease."""
    retired = SimpleNamespace(provider=start, set_provider=lambda *_a, **_k: False)
    for model in _media_models(manager):
        monkeypatch.setattr(model._runtime_service, "_owner", retired)


def test_audit_s4_a_retired_owner_that_keeps_the_old_provider_fails_the_apply_into_the_rebuild(
        media_displays, monkeypatch, caplog):
    rig_, manager = media_displays
    _retire_the_shared_owner(manager, monkeypatch, _store_provider(rig_.manager))
    _start, target = _provider_session(rig_, manager)
    assert rig_.stops == [{"exit_app": False, "reason": "settings"}]                # the labelled rebuild
    assert any("the Media runtime kept provider" in r.getMessage() for r in caplog.records)
    assert rig_.manager.get("widgets.media.provider") == target                     # the store is not healed back


def test_without_the_divergence_check_the_closes_renewal_still_ends_on_the_stores_provider(
        media_displays, monkeypatch):
    from rendering.quick.widgets.media import MediaPresentationModel
    rig_, manager = media_displays
    start = _store_provider(rig_.manager)
    _retire_the_shared_owner(manager, monkeypatch, start)
    monkeypatch.setattr(MediaPresentationModel, "live_apply_divergence", lambda self: None)
    _start, target = _provider_session(rig_, manager)
    # Superseded negative control: the close renews every Media model from the store, so a retired owner the per-edit
    # check no longer catches cannot leave the runtime behind the store (the divergence check still guards the open
    # session's per-edit apply: the audit S4 test above).
    assert rig_.stops == []
    assert {row[1] for row in _providers(manager)} == {target} != {start}
