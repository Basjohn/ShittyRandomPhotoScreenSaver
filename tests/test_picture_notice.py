"""While no wallpaper is there the displays say why: one line after a moment, gone with the first picture
(``engine/picture_notice.py``, ``rendering/quick/qml/PictureNotice.qml``)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QElapsedTimer
from PySide6.QtQuick import QQuickItem

from engine import engine_rss
from engine.picture_notice import NONE_FETCHED, NONE_LEFT, NONE_READ, WAITING, PictureNotice
from sources.rss.coordinator import RSSState

WIDTH, HEIGHT = 960, 540


class _Manager:
    """Displays that hold what they were told."""

    def __init__(self, screens=(0, 1)) -> None:
        self._retired, self.shown = False, False
        self.said = {screen: "" for screen in screens}
        self.units = [SimpleNamespace(screen_index=screen, runtime=SimpleNamespace(scene_controller=SimpleNamespace(
            set_picture_notice=lambda text, screen=screen: self.said.__setitem__(screen, text)))) for screen in screens]
        self.picture_notice = PictureNotice(self)

    def _live_quick_units(self):
        return tuple(self.units)

    def has_presented_image(self) -> bool:
        return self.shown


def _engine(manager, *, state=RSSState.LOADING, pictures=0):
    engine = SimpleNamespace(
        display_manager=manager, image_queue=SimpleNamespace(total_images=lambda: pictures),
        rss_coordinator=SimpleNamespace(is_stopped=False, state=state))
    engine._rss_startup_image_pending = lambda: engine_rss.startup_image_pending(engine)
    return engine


@pytest.mark.parametrize("state, pictures, words", (
    (RSSState.LOADING, 0, WAITING), (RSSState.LOADED, 0, NONE_FETCHED), (RSSState.LOADED, 3, NONE_LEFT)))
def test_every_display_says_what_is_the_case(state, pictures, words):
    manager = _Manager()
    manager.picture_notice.say_why(_engine(manager, state=state, pictures=pictures))
    assert manager.said == {0: words, 1: words}
    manager.picture_notice.say("")
    assert manager.said == {0: "", 1: ""}


def test_with_folders_alone_the_line_does_not_speak_of_online_sources():
    manager = _Manager()
    engine = _engine(manager)
    engine.rss_coordinator, engine._rss_startup_image_pending = None, lambda: False
    manager.picture_notice.say_why(engine)
    assert manager.said == {0: NONE_READ, 1: NONE_READ}


def test_a_run_that_has_shown_a_picture_says_nothing_later():
    manager = _Manager()
    manager.shown = True
    manager.picture_notice.say_why(_engine(manager, state=RSSState.LOADED))
    assert manager.said == {0: "", 1: ""}


def test_the_first_picture_takes_the_line_away_before_it_is_handed_on():
    from engine.display_manager import DisplayManager

    manager = _Manager()
    manager.picture_notice.say(WAITING)
    seen = []
    stand_in = SimpleNamespace(picture_notice=manager.picture_notice, _display_for_screen_index=lambda _screen: "a display",
                               image_batch=SimpleNamespace(present=lambda *_a: seen.append(dict(manager.said)) or "shown"))
    assert DisplayManager.present_processed_presentation_image(stand_in, 0, object(), "a.jpg") == "shown"
    assert seen == [{0: "", 1: ""}]


# --------------------------------------------------------------------------------------------- the sources answer later

class _Queue:
    def __init__(self) -> None:
        self.images: list = []

    def total_images(self) -> int:
        return len(self.images)

    def get_all_images(self) -> list:
        return list(self.images)


@pytest.fixture
def online(monkeypatch):
    """An engine whose only source is online; ``asked`` are its requests for a picture."""
    queue, asked, jobs = _Queue(), [], []
    monkeypatch.setattr(engine_rss, "get_rss_background_cap", lambda _engine: 30)
    monkeypatch.setattr(engine_rss, "drop_retired_rss_images", lambda *_a: 0)
    monkeypatch.setattr(engine_rss, "merge_rss_images_from_refresh",
                        lambda _engine, images, **_kw: queue.images.extend(images))
    manager = SimpleNamespace(has_presented_image=lambda: bool(asked) and asked[-1] == "shown")
    engine = SimpleNamespace(
        _running=True, _shutting_down=False, _loading_in_progress=False, _rss_refresh_due=False, _runtime_generation=1,
        _replacement_watchdog_label=None, image_queue=queue, display_manager=manager,
        pause_owner=SimpleNamespace(state=SimpleNamespace(work_held=False)),
        rss_coordinator=SimpleNamespace(is_stopped=False, source_count=1, has_replacements_due=False, fetched=[],
                                        get_cached_images=list,
                                        load_async=lambda on_images, runtime_generation: jobs.append(on_images)),
        thread_manager=SimpleNamespace(submit_io_task=lambda task, category: task(), single_shot=lambda _ms, call: call()),
        _display_selection_suspended=lambda: False, _capture_runtime_identity=lambda: (1, manager),
        _is_runtime_identity_current=lambda *_a: True, is_running=lambda: True,
        _show_next_image=lambda origin: asked.append(origin) or bool(queue.images),
        _schedule_startup_first_image_retry=lambda: asked.append("retry"))
    engine.rss_coordinator.refresh_next_sources = lambda: engine.rss_coordinator.fetched
    return SimpleNamespace(engine=engine, queue=queue, asked=asked, jobs=jobs)


def test_a_fetch_that_brought_nothing_is_said_through_the_same_request(online):
    engine_rss.load_rss_images_async(online.engine)
    online.jobs[0]([])
    assert online.asked == ["rss_startup_completion", "retry"]


def test_the_first_pictures_of_a_later_refresh_are_shown_at_once(online):
    """Not only at the next change of the wallpaper, which may be an hour away."""
    engine_rss.background_refresh_rss(online.engine)
    assert online.asked == []                                   # still nothing: no request, the line stays
    online.engine.rss_coordinator.fetched = ["a.jpg"]
    engine_rss.background_refresh_rss(online.engine)
    assert online.asked == ["rss_startup_completion"]
    engine_rss.background_refresh_rss(online.engine)            # the queue has some: nothing out of turn
    assert online.asked == ["rss_startup_completion"]


# ------------------------------------------------------------------------------------------------------------ the scene

@pytest.fixture
def display(qt_app):
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    host = HiddenDisplayHost(WIDTH, HEIGHT, dpr=1.0)
    try:
        yield host
    finally:
        host.close()


def _run(display, notice, reached, milliseconds: int = 6000) -> list[tuple[int, float]]:
    clock, seen = QElapsedTimer(), []
    clock.start()
    while clock.elapsed() < milliseconds:
        display.render()
        seen.append((clock.elapsed(), float(notice.property("presence"))))
        if reached(seen[-1][1]):
            return seen
    raise AssertionError(f"the line stands at {seen[-1]}")


@pytest.mark.qt
def test_the_line_waits_a_moment_every_time_and_leaves_nothing_behind(display):
    notice = display.scene._scene_root.findChild(QQuickItem, "pictureNotice")
    notice.setProperty("waitMs", 400)
    for words in (WAITING, NONE_FETCHED):
        assert display.scene.set_picture_notice(words) and not display.scene.set_picture_notice(words)
        way = _run(display, notice, lambda value: value >= 1.0)
        assert next(at for at, value in way if value > 0.0) >= 350
        assert [value for _at, value in way] == sorted(value for _at, value in way)
        card = notice.findChild(QQuickItem, "pictureNoticeCard")
        placed = card.mapRectToItem(notice, card.boundingRect())
        assert card.findChild(QQuickItem, "pictureNoticeText").property("text") == words
        assert abs(placed.center().x() - WIDTH / 2) <= 1 and placed.bottom() < HEIGHT and not notice.isEnabled()
        display.scene.set_picture_notice("")
        _run(display, notice, lambda value: value <= 0.0)
        display.render()
        assert notice.findChild(QQuickItem, "pictureNoticeCard") is None


@pytest.mark.qt
def test_a_picture_that_is_a_moment_away_brings_no_words(display):
    notice = display.scene._scene_root.findChild(QQuickItem, "pictureNotice")
    notice.setProperty("waitMs", 300)
    display.scene.set_picture_notice(WAITING)
    display.render()
    display.scene.set_picture_notice("")
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 700:
        display.render()
        assert notice.property("presence") == 0.0
