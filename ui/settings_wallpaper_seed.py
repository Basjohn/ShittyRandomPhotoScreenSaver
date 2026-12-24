"""Settings' finite wallpaper opportunity, using the existing shared IO owner."""
import threading
import weakref
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from shiboken6 import isValid

from core.logging.logger import get_logger
from core.threading.manager import ThreadManager
from sources.rss.coordinator import RSSCoordinator
from sources.rss.display_size import wallpaper_required_size
from sources.rss.pools import read_online_order, read_pool_selection

logger = get_logger(__name__)
SEED_TOTAL_IMAGES = 5


class SettingsWallpaperSeed(QObject):
    _work_completed = Signal()

    def __init__(self, dialog):
        super().__init__(dialog)
        self._work_completed.connect(self._completed, Qt.ConnectionType.QueuedConnection)
        self._dialog = weakref.ref(dialog)
        self._scheduled = self._running = self.close_pending = False
        self._retiring = False
        self._attempted = None
        self._stop = threading.Event()
        dialog._settings.settings_changed.connect(self._changed)
        # No dialog references on the destruction edge or in worker work.
        dialog.destroyed.connect(lambda _obj=None, stop=self._stop: stop.set())

    def _changed(self, key, _value):
        if key == "sources.rss_feeds" or key.startswith("sources.wallpaper_pools"):
            self.schedule()

    def schedule(self):
        dialog = self._dialog()
        if self._retiring or self._scheduled or dialog is None or not dialog.isVisible():
            return
        self._scheduled = True
        dialog._schedule_runtime_single_shot(0, self._advance)

    def _advance(self):
        self._scheduled = False
        dialog = self._dialog()
        if self._retiring or dialog is None or dialog._closing or dialog._guided_setup_panel is not None:
            return
        feeds = tuple(dialog._settings.get("sources.rss_feeds") or ())
        pools = read_pool_selection(dialog._settings)
        signature = feeds, pools
        if signature == self._attempted:
            return
        if self._running:
            self._stop.set()
            self._attempted = None  # a canceled A must still be eligible after A -> B -> A
            return  # completion admits the latest committed selection, serially
        self._attempted = signature
        if not feeds and not pools.active_ids:
            return
        manager = ThreadManager.get_app_shared()
        if manager is None:
            raise RuntimeError("Settings wallpaper seed requires its shared IO owner")
        required = wallpaper_required_size()  # Qt access stays on the GUI thread.
        save_dir = dialog._settings.get("sources.rss_save_directory")
        save = bool(dialog._settings.get("sources.rss_save_to_disk") and save_dir)
        self._stop.clear()
        stop, owner = self._stop, weakref.ref(self)
        generation = dialog._runtime_generation
        order = read_online_order(dialog._settings)

        def task():
            coordinator = RSSCoordinator(feed_urls=list(feeds), pool_selection=pools, source_order=order,
                                         target_total_images=SEED_TOTAL_IMAGES, required_size=required,
                                         save_to_disk=save, save_directory=Path(save_dir) if save_dir else None,
                                         shutdown_check=lambda: not stop.is_set())
            coordinator.seed_sync()

        def complete(_result):
            current = owner()
            if current is not None and isValid(current):
                try:
                    current._work_completed.emit()
                except RuntimeError:
                    # Destruction can race the validity check. QObject retirement
                    # disconnects this sole GUI continuation; no writer remains.
                    logger.debug("[RSS_COORD] Settings retired before seed completion delivery")

        task._srpss_runtime_generation = generation
        self._running = True
        try:
            manager.submit_io_task(task, callback=complete, category="rss_settings_seed")
        except Exception:
            self._running = False
            logger.exception("[RSS_COORD] Settings seed submission failed")

    def _completed(self):
        self._running = False
        dialog = self._dialog()
        if self.close_pending and dialog is not None:
            self.close_pending = False
            dialog.setEnabled(True)
            dialog.close()
        elif not self._retiring:
            self.schedule()

    def retire_for_close(self):
        """Return True while the event loop must retain Settings' cache-writer lease."""
        self._retiring = True
        self._stop.set()
        self.close_pending = self._running
        if self.close_pending:
            dialog = self._dialog()
            if dialog is not None:
                dialog.setEnabled(False)
        return self.close_pending
