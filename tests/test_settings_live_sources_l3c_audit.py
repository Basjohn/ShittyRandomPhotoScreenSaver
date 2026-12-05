"""L3-c audit (6 Dec): each finding's gate, with a negative control beside it.

* M1: a late job of the OLD RSS coordinator adds nothing to the NEW queue (a deterministic interleave: the callback has
  passed its own identity check, then the in-place source rebuild swaps coordinator and queue, then the merge runs).
* M2: a source change pending since before the session opened is served at this close, never cleared unserved.
* S1: the store-reload sentinel counts as a source change; a key the classifier does not name keeps the deferral.
* S2: a coordinator stopped mid-pass evicts no cache file, and still saves its state (atomic whole-file replace).
* S3: a failed queue build keeps the previous queue, retires what the attempt started and says so.
* S4: a Media event delivery queued for the provider an owner has just left is rejected (the provider generation).

Every value is synthetic and test-owned; the feed address is never fetched.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine import engine_handlers as h
from engine import engine_rss
from engine import settings_session as s
from tests.test_settings_live_sources_provider_l3c import (  # noqa: F401  (fixtures)
    _fresh_start, live_rig, sources_store, srig)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


# --- M1: the late old-coordinator callback ---------------------------------------------------------------------------

class _Queue:
    def __init__(self, name: str):
        self.name = name
        self.images: list = []
        self.history_size = 0

    def total_images(self):
        return len(self.images)

    def get_all_images(self):
        return list(self.images)

    def add_images(self, images):
        self.images.extend(images)
        return len(images)

    def remove_image(self, path):
        return False

    def get_history(self, _n):
        return []


class _LoadCoordinator:
    def __init__(self, name: str):
        self.name = name
        self.is_stopped = False
        self.on_images = None
        self.source_count = 1

    def request_stop(self):
        self.is_stopped = True

    def load_async(self, on_images=None, *, runtime_generation=None):
        self.on_images = on_images

    def get_cached_images(self):
        return []

    def take_retired_paths(self):
        return []


def _m1_engine():
    engine = SimpleNamespace(
        _shutting_down=False, rss_coordinator=_LoadCoordinator("old"), image_queue=_Queue("old"),
        thread_manager=SimpleNamespace(single_shot=lambda *_a, **_k: None), _runtime_generation=1,
        _rss_merge_lock=threading.Lock(), event_system=None, settings_manager=None, _running=False,
        _prefetcher=None, _image_cache=None, _rss_refresh_timer=None, folder_sources=[])

    def _initialize_sources():
        engine.rss_coordinator = _LoadCoordinator("new")
        return True

    def _build_image_queue():
        engine.image_queue = _Queue("new")
        return True

    engine._initialize_sources = _initialize_sources
    engine._build_image_queue = _build_image_queue
    engine._start_rss_background_refresh_if_needed = lambda: None
    engine._capture_runtime_identity = lambda: (1, None)
    return engine


def _late_image():
    from sources.base_provider import ImageMetadata, ImageSourceType
    return ImageMetadata(source_type=ImageSourceType.RSS, source_id="synth", image_id="late",
                         local_path=Path("synth_late.jpg"))


def _interleave(monkeypatch, engine, *, swap_at: str, route=None):
    """The old coordinator's callback runs after the swap: at ``merge`` (the callback has passed its own check, the
    merge has not started) or at ``cap`` (inside the merge, before its lock)."""
    real_merge = engine_rss.merge_rss_images_from_refresh
    swapped = []

    def swap():
        if not swapped:
            swapped.append(True)
            assert h.reinitialize_sources_in_place(engine) is True

    def cap(_engine):
        if swap_at == "cap":
            swap()
        return 10

    def merge(eng, images, **kwargs):
        if swap_at == "merge":
            swap()
        return (route or real_merge)(eng, images, **kwargs)

    monkeypatch.setattr(engine_rss, "get_rss_background_cap", cap)
    monkeypatch.setattr(engine_rss, "merge_rss_images_from_refresh", merge)
    engine_rss.load_rss_images_async(engine)
    old = engine.rss_coordinator
    old.on_images([_late_image()])
    assert swapped and engine.rss_coordinator is not old and old.is_stopped
    return engine.image_queue


@pytest.mark.parametrize("swap_at", ["merge", "cap"])
def test_audit_m1_a_late_old_coordinator_callback_adds_nothing_to_the_new_queue(monkeypatch, swap_at):
    engine = _m1_engine()
    old_queue = engine.image_queue
    new_queue = _interleave(monkeypatch, engine, swap_at=swap_at)
    assert new_queue.name == "new" and new_queue.images == []
    assert old_queue.images == []             # the retired job adds nothing anywhere


def test_negative_control_m1_the_pre_audit_merge_route_puts_the_late_image_in_the_new_queue(monkeypatch):
    """The route before the audit: no job identity, the engine's queue read at the point of adding."""
    real_merge = engine_rss.merge_rss_images_from_refresh

    def pre_audit(eng, images, **kwargs):
        kwargs.pop("coordinator", None)
        kwargs.pop("queue", None)
        return real_merge(eng, images, **kwargs)

    engine = _m1_engine()
    new_queue = _interleave(monkeypatch, engine, swap_at="merge", route=pre_audit)
    assert [m.image_id for m in new_queue.images] == ["late"]


# --- M2: a deferral set before the session opened --------------------------------------------------------------------

def _appearance_only_session(rig_):
    rig_.open()
    rig_.manager.set("widgets.global.widget_opacity_adjust",
                     round(float(rig_.manager.get("widgets.global.widget_opacity_adjust") or 0.0) + 0.05, 3))
    _close(rig_)


def test_audit_m2_a_deferral_set_before_the_open_is_served_at_an_appearance_only_close(srig, caplog):
    caplog.set_level(logging.INFO)
    srig.engine._sources_changed_during_settings = True        # behind the store before this session
    _appearance_only_session(srig)
    assert srig.stops == [] and "sources" in srig.order        # rebuilt in place at this close
    assert srig.engine._sources_changed_during_settings is False
    assert any("pending since before the session" in r.getMessage() for r in caplog.records)


def test_audit_m2_a_deferral_set_before_the_open_is_handed_on_by_a_failed_rebuild(srig):
    srig.rebuilds = False
    srig.engine._sources_changed_during_settings = True
    _appearance_only_session(srig)
    assert srig.stops == [{"exit_app": False, "reason": "settings"}]
    assert srig.engine._sources_changed_during_settings is True           # handed on, never cleared


def test_audit_m2_sources_waiting_for_their_first_initialisation_keep_the_flag(srig):
    srig.engine._image_sources_waiting_for_display = True
    srig.engine._sources_changed_during_settings = True
    _appearance_only_session(srig)
    assert "sources" not in srig.order
    assert srig.engine._sources_changed_during_settings is True           # the first initialisation consumes it


def test_negative_control_m2_without_the_open_record_the_flag_is_cleared_unserved(srig):
    srig.engine._sources_changed_during_settings = True
    srig.open()
    srig.engine._settings_session.sources_deferred_at_open = False         # the pre-audit session: no record
    srig.manager.set("widgets.global.widget_opacity_adjust",
                     round(float(srig.manager.get("widgets.global.widget_opacity_adjust") or 0.0) + 0.05, 3))
    _close(srig)
    assert "sources" not in srig.order and srig.engine._sources_changed_during_settings is False


# --- S1: the reload sentinel and unknown keys -------------------------------------------------------------------------

def _decide(net_keys, *, deferred, at_open=False):
    engine = SimpleNamespace(_sources_changed_during_settings=deferred)
    session = SimpleNamespace(observed=True, serial=1, sources_deferred_at_open=at_open)
    return s._image_sources_changed(engine, session, list(net_keys)), engine._sources_changed_during_settings


def test_audit_s1_the_store_reload_sentinel_is_a_source_change():
    assert _decide([s.STORE_RELOADED], deferred=False) == (True, False)
    assert _decide([s.STORE_RELOADED], deferred=True) == (True, True)


def test_audit_s1_a_key_the_classifier_does_not_name_keeps_the_deferral():
    assert _decide(["synth_section.synth_leaf"], deferred=True) == (True, True)


def test_negative_control_s1_a_named_appearance_key_settles_the_deferral_the_session_set():
    """The contrast that shows which branch holds: a key the table names lets the session settle its own deferral."""
    assert _decide(["widgets.global"], deferred=True) == (False, False)


# --- S2: a stopped coordinator's pass ---------------------------------------------------------------------------------

def _coordinator(tmp_path):
    from sources.rss.coordinator import RSSCoordinator
    coordinator = RSSCoordinator(feed_urls=["https://synthetic.invalid/audit.rss"], cache_dir=tmp_path / "synth_cache",
                                 target_total_images=2)
    calls = []
    coordinator._cache.cleanup = lambda *a, **k: calls.append("cleanup")
    coordinator._cache.save_state = lambda *a, **k: calls.append("save_state")
    return coordinator, calls


def test_audit_s2_a_coordinator_stopped_mid_pass_skips_cleanup_but_saves_its_state(tmp_path):
    coordinator, calls = _coordinator(tmp_path)

    def acquire_then_retired(_endpoints, _wanted, *, attempts=None):
        coordinator.request_stop()                 # a source rebuild, a teardown or a shutdown stops it mid-pass
        return iter(())

    coordinator._acquire = acquire_then_retired
    assert coordinator.refresh_next_sources() == []
    assert calls == ["save_state"]                 # no eviction under a successor; its index rows are kept


def test_negative_control_s2_a_pass_that_is_not_stopped_cleans_up_and_saves(tmp_path):
    coordinator, calls = _coordinator(tmp_path)
    coordinator._acquire = lambda _endpoints, _wanted, *, attempts=None: iter(())
    assert coordinator.refresh_next_sources() == []
    assert calls == ["cleanup", "save_state"]


# --- S3: a failed queue build ----------------------------------------------------------------------------------------

def test_audit_s3_a_failed_queue_build_keeps_the_previous_queue_and_says_so(sources_store, caplog):
    settings, _folders, tmp_path = sources_store
    engine = _fresh_start(settings)
    old_queue = engine.image_queue
    old_images = sorted(str(m.local_path) for m in old_queue.get_all_images())
    empty = tmp_path / "synth_empty"
    empty.mkdir()
    settings.set("sources.folders", [str(empty)])                   # a valid folder with no image: the build fails
    assert h.reinitialize_sources_in_place(engine) is False
    assert engine.image_queue is old_queue
    assert sorted(str(m.local_path) for m in engine.image_queue.get_all_images()) == old_images
    assert any("Source change not applied" in r.getMessage() and r.levelno == logging.ERROR for r in caplog.records)


def test_audit_s3_a_failed_queue_build_retires_the_coordinator_it_started(sources_store, monkeypatch):
    settings, _folders, _tmp = sources_store
    engine = _fresh_start(settings)
    old_queue = engine.image_queue
    settings.set("sources.rss_feeds", ["https://synthetic.invalid/audit.rss"])
    real_build = engine._build_image_queue

    def build_then_fail():
        real_build()                                                 # installs its queue, then fails
        return False

    engine._build_image_queue = build_then_fail
    started = []
    real_init = engine._initialize_sources

    def init_and_record():
        ok = real_init()
        started.append(engine.rss_coordinator)
        return ok

    engine._initialize_sources = init_and_record
    assert h.reinitialize_sources_in_place(engine) is False
    (coordinator,) = started
    assert coordinator is not None and coordinator.stop_calls == 1
    assert engine.rss_coordinator is None and engine.image_queue is old_queue


# --- S4: the provider-generation fence on queued Media event deliveries ----------------------------------------------

class _ObservingController:
    def __init__(self):
        self.on_dirty = None
        self.on_established = None
        self.retired = 0

    def supports_event_observation(self):
        return True

    def start_event_observation(self, on_dirty, on_established):
        self.on_dirty, self.on_established = on_dirty, on_established
        return True

    def stop_event_observation(self):
        self.on_dirty = self.on_established = None

    def retire(self):
        self.retired += 1
        self.stop_event_observation()


@pytest.fixture
def observing_owner(monkeypatch):
    import widgets.media_runtime as media_runtime
    from core.media.provider_registry import MEDIA_PROVIDER_REGISTRY

    posted = []
    monkeypatch.setattr(media_runtime.ThreadManager, "run_on_ui_thread", staticmethod(posted.append))
    start, other = list(MEDIA_PROVIDER_REGISTRY)[:2]
    owner = media_runtime._SharedMediaRuntimeOwner(provider=start, thread_manager=None, runtime_generation=None)
    refreshes = []
    monkeypatch.setattr(owner, "_launch_dirty_refresh", lambda **kwargs: refreshes.append(kwargs))
    controller = _ObservingController()
    owner._controller = controller
    owner._running = True
    owner._start_event_observation()
    on_dirty, on_established = controller.on_dirty, controller.on_established
    on_dirty("track")                          # posted to the UI thread before the switch, delivered after it
    on_established(True, "synth")
    owner._running = False                     # the switch itself, without starting a real controller
    assert owner.set_provider(other, source="synth_audit") is True
    owner._running = True
    yield SimpleNamespace(owner=owner, controller=controller, posted=posted, refreshes=refreshes)
    owner._running = False
    owner._controller = None


def test_audit_s4_a_queued_event_for_the_left_provider_is_rejected(observing_owner):
    rig_ = observing_owner
    assert rig_.controller.retired == 1 and rig_.controller.on_dirty is None     # retire() unsubscribed at once
    for deliver in rig_.posted:
        deliver()
    owner = rig_.owner
    assert owner._stale_event_rejections == 2
    assert owner._event_counts == {} and rig_.refreshes == [] and owner._event_observation_active is False


def test_negative_control_s4_the_owner_generation_alone_passes_the_left_provider_event(observing_owner):
    """The pre-audit delivery shape (no provider generation): the same late edge drives a refresh for the new one."""
    owner = observing_owner.owner
    owner._handle_dirty_edge("track", owner._owner_generation)
    assert owner._event_counts == {"track": 1} and observing_owner.refreshes != []
