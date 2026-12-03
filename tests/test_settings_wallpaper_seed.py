"""Settings seeds only committed sources and relinquishes the cache writer before close."""
import threading
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer, Qt
from PySide6.QtGui import QShowEvent

from core.animation import AnimationManager
from core.settings.settings_manager import SettingsManager
from core.threading.manager import ThreadManager
from sources.rss.coordinator import RSSCoordinator
from sources.rss.pools import WallpaperPoolSelection, write_pool_selection
from ui.settings_dialog import SettingsDialog
from ui.settings_wallpaper_seed import SEED_TOTAL_IMAGES


def _until(predicate, timeout=3):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(.005)
    assert predicate()


@pytest.fixture
def dialog(qt_app, tmp_path, monkeypatch):
    import ui.settings_wallpaper_seed as module
    settings = SettingsManager(application="SettingsSeed", storage_base_dir=tmp_path / "settings")
    settings.set("sources.folders", [str(tmp_path)])
    settings.set("sources.rss_feeds", [])
    write_pool_selection(settings, WallpaperPoolSelection(False, (), "latest"))
    previous = ThreadManager.get_app_shared()
    manager = ThreadManager.create_helper_manager()
    ThreadManager.set_app_shared(manager)
    original = RSSCoordinator
    coordinators = []
    def factory(**kwargs):
        coordinator = original(cache_dir=tmp_path / "rss", **kwargs)
        coordinators.append(coordinator)
        return coordinator
    monkeypatch.setattr(module, "RSSCoordinator", factory)
    monkeypatch.setattr(module, "wallpaper_required_size", lambda: (32, 24))
    instance = SettingsDialog(settings, AnimationManager(), runtime_generation="settings-seed-test")
    monkeypatch.setattr(instance, "_start_background_tab_hydration", lambda: None)
    monkeypatch.setattr(instance, "_apply_native_backdrop_theme", lambda *_: None)
    instance.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    instance.show()
    yield instance, settings, coordinators
    instance._wallpaper_seed._stop.set()
    _until(lambda: not instance._wallpaper_seed._running)
    instance.close()
    instance.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    manager.shutdown()
    ThreadManager.set_app_shared(previous)
    assert settings.flush(timeout=2)


@pytest.mark.parametrize("pools", [False, True])
def test_initial_show_seeds_custom_or_pool_only_once(dialog, monkeypatch, pools):
    instance, settings, coordinators = dialog
    calls = []
    monkeypatch.setattr(RSSCoordinator, "seed_sync", lambda self: calls.append(self))
    if pools:
        write_pool_selection(settings, WallpaperPoolSelection(True, ("wallhaven.nature",), "latest"))
    else:
        settings.set("sources.rss_feeds", ["https://custom.invalid/feed"])
    instance.showEvent(QShowEvent())
    _until(lambda: len(calls) == 1 and not instance._wallpaper_seed._running)
    instance._wallpaper_seed.schedule()
    QCoreApplication.processEvents()
    assert len(calls) == 1
    assert coordinators[0]._target_total_images == SEED_TOTAL_IMAGES
    assert coordinators[0].required_size == (32, 24)
    assert coordinators[0]._pool_selection.active_ids if pools else coordinators[0].feed_urls


def test_guided_draft_cancel_does_not_seed_but_finish_does(dialog, monkeypatch):
    instance, settings, _ = dialog
    calls = []
    monkeypatch.setattr(RSSCoordinator, "seed_sync", lambda self: calls.append(self.feed_urls))
    instance.run_guided_setup()
    panel = instance._guided_setup_panel
    panel.settings.set("sources.rss_feeds", ["https://draft.invalid/feed"])
    instance._wallpaper_seed.schedule()
    QCoreApplication.processEvents()
    assert calls == []
    panel.close_setup(False)
    QCoreApplication.processEvents()
    assert calls == [] and settings.get("sources.rss_feeds") == []
    instance.run_guided_setup()
    panel = instance._guided_setup_panel
    panel.settings.set("sources.rss_feeds", ["https://committed.invalid/feed"])
    panel.finish()
    _until(lambda: calls == [["https://committed.invalid/feed"]] and not instance._wallpaper_seed._running)


def test_close_waits_asynchronously_for_writer_and_preserves_finish_run(dialog, monkeypatch):
    instance, settings, _ = dialog
    entered, release, drained = threading.Event(), threading.Event(), threading.Event()
    def held(self):
        entered.set()
        assert release.wait(3)
        drained.set()  # pass finally/cache publication is complete before callback
    monkeypatch.setattr(RSSCoordinator, "seed_sync", held)
    settings.set("sources.rss_feeds", ["https://held.invalid/feed"])
    instance._wallpaper_seed.schedule()
    _until(entered.is_set)
    completed = []
    instance.finished.connect(lambda _: completed.append(drained.is_set()))
    instance.request_run_after_close()
    assert instance.run_requested and instance._wallpaper_seed.close_pending
    assert not instance.isEnabled()
    assert not completed and not drained.is_set()
    # UI remains responsive throughout the held network operation.
    loop = QEventLoop()
    QTimer.singleShot(0, lambda: (release.set(), loop.quit()))
    loop.exec()
    _until(lambda: not instance._wallpaper_seed._running)
    assert completed == [True] and instance.run_requested


@pytest.mark.parametrize("return_to_first", [False, True])
def test_source_change_retires_previous_writer_before_new_selection(dialog, monkeypatch, return_to_first):
    instance, settings, _ = dialog
    entered, release = threading.Event(), threading.Event()
    calls = []
    def held(self):
        calls.append(tuple(self.feed_urls))
        if len(calls) == 1:
            entered.set()
            assert release.wait(3)
    monkeypatch.setattr(RSSCoordinator, "seed_sync", held)
    settings.set("sources.rss_feeds", ["https://first.invalid/feed"])
    _until(entered.is_set)
    settings.set("sources.rss_feeds", ["https://second.invalid/feed"])
    QCoreApplication.processEvents()
    assert calls == [("https://first.invalid/feed",)]
    assert instance._wallpaper_seed._stop.is_set()
    if return_to_first:
        settings.set("sources.rss_feeds", ["https://first.invalid/feed"])
        QCoreApplication.processEvents()
    release.set()
    _until(lambda: len(calls) == 2 and not instance._wallpaper_seed._running)
    assert calls[-1] == (("https://first.invalid/feed",) if return_to_first else ("https://second.invalid/feed",))
