"""A source change retires the old wallpaper coordinator; engine stop still retires the current one."""
from types import SimpleNamespace

from engine import engine_handlers
from engine.engine_lifecycle import teardown_display_runtime
from engine.engine_rss import load_rss_images_async


class CoordinatorDouble:
    """Stands in for RSSCoordinator where the network would be touched; stop route is the real shape."""

    def __init__(self):
        self.stop_calls = 0
        self._stopped = False
        self.on_images = None

    def request_stop(self):
        self.stop_calls += 1
        self._stopped = True

    @property
    def is_stopped(self):
        return self._stopped

    def load_async(self, on_images=None, *, runtime_generation=None):
        self.on_images = on_images


class QueueDouble:
    def __init__(self):
        self.admitted = []

    def total_images(self):
        return 1


class EngineDouble:
    _settings_dialog_active = False
    _sources_changed_during_settings = False
    _running = False
    _shutting_down = False
    _runtime_generation = 1
    _prefetcher = None
    _image_cache = None
    _rss_refresh_timer = None
    display_manager = None

    def __init__(self):
        self.folder_sources = []
        self.image_queue = QueueDouble()
        self.thread_manager = object()
        self.rss_coordinator = CoordinatorDouble()
        self.replacements = []

    @staticmethod
    def _is_state(*_states):
        return False

    def _initialize_sources(self):
        replacement = CoordinatorDouble()
        self.replacements.append(replacement)
        self.rss_coordinator = replacement
        return True

    def _build_image_queue(self):
        # L3-c audit S3: a failed build keeps the old queue and retires what it started; these tests need a success.
        self.image_queue = QueueDouble()
        return True

    @staticmethod
    def _start_rss_background_refresh_if_needed():
        pass


def test_source_change_stops_the_old_coordinator_exactly_once():
    engine = EngineDouble()
    old = engine.rss_coordinator
    engine_handlers.on_sources_changed(engine)
    assert old.stop_calls == 1 and old.is_stopped
    assert engine.rss_coordinator is engine.replacements[0]
    assert engine.rss_coordinator.stop_calls == 0 and not engine.rss_coordinator.is_stopped


def test_source_change_with_no_old_coordinator_is_fine():
    engine = EngineDouble()
    engine.rss_coordinator = None
    engine_handlers.on_sources_changed(engine)
    assert engine.rss_coordinator is engine.replacements[0]


def test_late_result_from_the_old_coordinator_is_ignored(monkeypatch):
    engine = EngineDouble()
    old = engine.rss_coordinator
    merged = []
    import engine.engine_rss as engine_rss
    monkeypatch.setattr(engine_rss, "merge_rss_images_from_refresh",
                        lambda eng, images, **kwargs: merged.append(list(images)))
    monkeypatch.setattr(engine_rss, "drop_retired_rss_images", lambda eng: 0)
    load_rss_images_async(engine)
    assert old.on_images is not None
    engine_handlers.on_sources_changed(engine)
    old.on_images([SimpleNamespace(local_path="late.png")])
    assert merged == []


def test_engine_stop_still_retires_the_current_coordinator():
    engine = EngineDouble()
    engine_handlers.on_sources_changed(engine)
    current = engine.rss_coordinator
    assert current.stop_calls == 0
    teardown_display_runtime(engine, reason="test")
    assert current.stop_calls == 1 and current.is_stopped
