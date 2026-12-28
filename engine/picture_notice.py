"""What a ``DisplayManager``'s displays say while there is no wallpaper to show: one quiet line on each, gone with the first
picture. The engine tells it at the two edges it has, a start that waits for the online sources and a request that found
nothing (``say_why``); no timer asks. Local folders without a picture end a start with a message of their own
(``core.sources.readiness.no_pictures_text``). GUI thread only."""
from __future__ import annotations

import weakref
from typing import Any

from core.logging.logger import get_logger

logger = get_logger(__name__)

WAITING = "Waiting for the first picture"
NONE_FETCHED = "No pictures from your online sources yet. Trying again by itself."
NONE_READ = "None of the pictures in your folders could be read"
NONE_LEFT = "There is no picture left to show"
FAILED = "The pictures tried so far could not be read"


class PictureNotice:
    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self.text = ""

    def say_why(self, engine: Any) -> None:
        """``engine`` asked for a picture and has none to show."""
        self.say(WAITING if engine._rss_startup_image_pending()
                 else NONE_LEFT if engine.image_queue.total_images()
                 else NONE_READ if engine.rss_coordinator is None else NONE_FETCHED)

    def nothing_came(self, engine: Any) -> None:
        """The start's tries are over, or a load ended without a picture: the widgets come without one. A load that still
        runs ends in a picture or comes back here (``engine.image_pipeline``)."""
        manager = self._manager_ref()
        if (manager is None or manager._retired or engine._loading_in_progress or manager.has_presented_image()
                or manager.has_transition_work_pending()):       # a picture is fading in
            return
        if engine.image_queue.total_images() and self.text != NONE_LEFT:
            self.say(FAILED)
        else:
            self.say_why(engine)
        manager.startup_reveal.go_without_a_wallpaper()

    def say(self, text: str) -> None:
        """``text`` on every display, or nothing; a run that has shown a picture keeps it and says nothing."""
        manager = self._manager_ref()
        if manager is None or manager._retired or (text and manager.has_presented_image()) or text == self.text:
            return
        self.text = text
        if text:
            logger.info("[IMAGE] The displays say: %s", text)
        for unit in manager._live_quick_units():
            self.apply(unit)

    def apply(self, unit: Any) -> None:
        """One display's scene, which writes only a change; a display that comes while the others wait says it too."""
        try:
            unit.runtime.scene_controller.set_picture_notice(self.text)
        except Exception:
            logger.debug("[IMAGE] The picture notice failed screen=%s", unit.screen_index, exc_info=True)


__all__ = ["FAILED", "NONE_FETCHED", "NONE_LEFT", "NONE_READ", "PictureNotice", "WAITING"]
