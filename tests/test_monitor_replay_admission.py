"""Replacement first image: one admission owner, never a replay + retry pair.

The 2026-09-25 double-wake evidence showed every monitor rebuild submitting two
foreground image batches into the fresh generation: the current-image replay
(unclaimed) and, 180 ms later, the startup first-image retry, which saw no
loading work, advanced the queue twice and claimed a second batch.

These bars drive the real ``ScreensaverEngine`` admission code with the real Qt
timer loop. The display owner and the image submission are recording stand-ins:
they prove the engine's admission contract, not native Windows hotplug.
"""

from __future__ import annotations

import itertools
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.picture_notice import FAILED
from engine.screensaver_engine import EngineState, ScreensaverEngine
from sources.base_provider import ImageMetadata, ImageSourceType


class _DisplayOwner:
    """Batch owner with the DisplayManager admission contract."""

    def __init__(self) -> None:
        self.pending = False
        self.presented = False
        self.pending_edges: list[bool] = []

    def has_transition_work_pending(self) -> bool:
        return self.pending

    def set_transition_work_pending(self, pending: bool, *, screen_index=None) -> None:
        self.pending_edges.append(bool(pending))
        if screen_index is None:
            self.pending = bool(pending)

    def has_presented_image(self) -> bool:
        return self.presented

    def has_admissible_transition_for_open_batch(self) -> bool:
        return True


class _Queue:
    def __init__(self) -> None:
        self.next_calls = 0

    def next(self):
        self.next_calls += 1
        return _meta(f"queued_{self.next_calls}.jpg")

    def total_images(self) -> int:
        # ImageQueue surface read by engine_rss.startup_image_pending (a202ba75);
        # this fake always has a next image, so it is never empty.
        return 1


class _Supervisor:
    def is_running(self, _worker_type) -> bool:
        return True


def _meta(name: str) -> ImageMetadata:
    return ImageMetadata(
        source_type=ImageSourceType.FOLDER,
        source_id="test",
        image_id=name,
        local_path=Path(name),
    )


# Each engine takes a generation no earlier test in this process retired:
# ThreadManager rejects delayed callbacks of any cancelled generation.
_GENERATIONS = itertools.count(7001)


@pytest.fixture
def replacement_engine(qt_app, monkeypatch):
    engine = ScreensaverEngine()
    engine._runtime_generation = next(_GENERATIONS)
    owner = _DisplayOwner()
    queue = _Queue()
    submissions: list[str] = []

    def _submit(image_meta, retry_count=0, *, perf_trace=None):
        submissions.append(str(image_meta.local_path))
        return True

    engine.display_manager = owner
    engine.image_queue = queue
    engine.thread_manager = object()
    engine._process_supervisor = _Supervisor()
    engine._state = EngineState.STOPPED
    monkeypatch.setattr(engine, "_load_and_display_image_async", _submit)
    monkeypatch.setattr(engine, "_prepare_random_transition_if_needed", lambda: None)
    yield engine, owner, queue, submissions
    engine._state = EngineState.SHUTTING_DOWN


def test_topology_replay_is_the_only_first_image_admission(replacement_engine, qtbot):
    engine, owner, queue, submissions = replacement_engine
    engine._pending_monitor_replay_image = _meta("current.jpg")

    assert engine.start(show_first_image=False) is True
    engine._on_displays_ready(1, owner, engine._runtime_generation)

    # Longer than the 180 ms startup retry: a scheduled retry would have fired
    # while the replay is still processing (nothing presented yet).
    qtbot.wait(450)

    assert submissions == ["current.jpg"]
    assert queue.next_calls == 0
    assert engine._loading_in_progress is True
    assert owner.pending is True

    # The rotation timer coalesces behind the claimed replay instead of
    # admitting a parallel batch into the fresh generation.
    engine._on_rotation_timer()
    assert submissions == ["current.jpg"]
    assert queue.next_calls == 0


def test_a_start_that_waits_for_the_online_sources_says_so_and_asks_for_no_picture(replacement_engine, monkeypatch):
    engine, owner, queue, submissions = replacement_engine
    owner.said = []
    owner.picture_notice = SimpleNamespace(say_why=owner.said.append)
    monkeypatch.setattr(queue, "total_images", lambda: 0)
    monkeypatch.setattr(engine, "_rss_startup_image_pending", lambda: True)

    assert engine.start() is True
    assert owner.said == [engine] and queue.next_calls == 0 and submissions == []


def _with_a_line(owner, went_without) -> None:
    """The displays' real line and its rule, over a reveal that is only told."""
    from engine.picture_notice import PictureNotice

    owner._retired, owner._live_quick_units = False, lambda: ()
    owner.startup_reveal = SimpleNamespace(go_without_a_wallpaper=went_without)
    owner.picture_notice = PictureNotice(owner)


def test_a_first_picture_that_takes_longer_than_the_tries_is_waited_for(replacement_engine, qtbot):
    """A slow disk: the tries end after 0.7 s, the load goes on. Its display neither goes dark nor says anything."""
    engine, owner, _queue, submissions = replacement_engine
    told: list[bool] = []
    _with_a_line(owner, lambda: told.append(True))
    assert engine.start() is True and submissions == ["queued_1.jpg"]
    engine._schedule_startup_first_image_retry()
    qtbot.wait(1100)
    assert engine._loading_in_progress is True and told == [] and owner.picture_notice.text == ""
    engine._clear_unaccepted_image_change_work()                # and when that load ends with nothing, they are told
    owner.picture_notice.nothing_came(engine)
    assert told == [True] and owner.picture_notice.text == FAILED


def test_a_picture_asked_for_while_a_fade_runs_is_asked_for_again_at_its_end(replacement_engine, monkeypatch, qtbot):
    """The fade to dark, or the first picture's own while its sources change: longer than the four tries together."""
    engine, owner, _queue, submissions = replacement_engine
    told: list[bool] = []
    _with_a_line(owner, lambda: told.append(True))
    engine._state = EngineState.RUNNING
    owner.pending = True
    engine._schedule_startup_first_image_retry()
    qtbot.wait(1100)
    assert submissions == [] and told == []
    owner.pending = False
    qtbot.waitUntil(lambda: submissions == ["queued_1.jpg"], timeout=1500)
    assert told == []


def test_a_start_that_never_gets_a_picture_lets_the_widgets_come_without_one(replacement_engine, monkeypatch, qtbot):
    engine, owner, _queue, submissions = replacement_engine
    told: list[int] = []
    asked: list[str] = []
    _with_a_line(owner, lambda: told.append(len(asked)))
    monkeypatch.setattr(engine, "_show_next_image", lambda *, origin: asked.append(origin) or False)

    assert engine.start() is True
    qtbot.waitUntil(lambda: bool(told), timeout=3000)
    assert told == [5] and submissions == []                    # after the start's own request and its four retries


def test_rejected_replay_admission_hands_first_image_to_bounded_retry(
    replacement_engine,
    qtbot,
    monkeypatch,
):
    engine, owner, queue, submissions = replacement_engine
    engine._pending_monitor_replay_image = _meta("current.jpg")
    attempts: list[str] = []

    def _reject_first(image_meta, retry_count=0, *, perf_trace=None):
        attempts.append(str(image_meta.local_path))
        if len(attempts) == 1:
            return False
        submissions.append(str(image_meta.local_path))
        return True

    monkeypatch.setattr(engine, "_load_and_display_image_async", _reject_first)

    assert engine.start(show_first_image=False) is True
    engine._on_displays_ready(1, owner, engine._runtime_generation)

    # The rejected replay released its claim; the retry then admits exactly one
    # queue image through the ordinary owner.
    assert engine._loading_in_progress is False
    qtbot.waitUntil(lambda: bool(submissions), timeout=2000)
    qtbot.wait(450)
    assert attempts[0] == "current.jpg"
    assert submissions == ["queued_1.jpg"]
    assert engine._loading_in_progress is True


def test_replay_is_rejected_while_another_batch_owns_the_generation(
    replacement_engine,
    qtbot,
):
    engine, owner, queue, submissions = replacement_engine
    engine._pending_monitor_replay_image = _meta("current.jpg")
    owner.pending = True  # a batch already owns the destination

    assert engine._admit_monitor_replay_image(_meta("current.jpg")) is False
    assert submissions == []
    assert queue.next_calls == 0
    assert engine._loading_in_progress is False
