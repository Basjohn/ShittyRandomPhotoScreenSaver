"""One change of the wallpaper over all displays (``engine.image_batch``): what opens it, what holds it open, and in which
order its end is told."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtGui import QColor, QImage

from engine.pause_owner import PauseState
from rendering.quick.display_image_route import presentation_image_from_processed_qimage
from rendering.quick.transitions.request_resolution import ResolvedQuickTransitionSpec
from tests._display_manager_doubles import bare_display_manager

pytestmark = pytest.mark.qt

SPEC = ResolvedQuickTransitionSpec(transition_id="crossfade", requested_name="Crossfade", selected_from_random=False,
                                   duration_ms=1000, direction=None, parameters=())


def _image(name: str):
    image = QImage(4, 4, QImage.Format.Format_ARGB32)
    image.fill(QColor("#334455"))
    return presentation_image_from_processed_qimage(image, image_path=name)


class _Display:
    """A display that shows what it is given and holds a transition until the test ends it."""

    def __init__(self, manager, screen: int, shown=None) -> None:
        self.manager, self.screen_index, self.shown, self.request = manager, screen, shown, None

    def current_image(self):
        return self.shown

    def present_captured_image(self, image) -> None:
        self.shown = image

    def has_running_transition(self) -> bool:
        return self.request is not None

    def start_transition(self, request) -> None:
        self.request = request

    def end(self, *, installs: bool = True) -> None:
        request, self.request = self.request, None
        if installs:
            self.shown = request.destination_image
        self.manager.image_batch.finalized(self, SimpleNamespace(
            destination_image_identity=request.destination_image_identity))


@pytest.fixture
def two(qt_app):
    """A bare manager over two displays, and the order in which it tells what happened."""
    manager, told = bare_display_manager(_pause_state=PauseState(), _thread_manager=None, _runtime_generation=1), []
    manager.displays = [_Display(manager, 0), _Display(manager, 1)]
    manager.image_batch.resolve_spec = lambda selection, seed: SPEC
    manager._on_image_displayed = lambda screen, path: (
        manager.current_images.__setitem__(screen, path), told.append(("displayed", screen, manager.image_batch.is_open)))
    manager.transition_completed.connect(lambda screen: told.append(("ended", screen, manager.image_batch.is_open)))
    manager.transition_batch_idle.connect(lambda: told.append(("idle",)))
    return manager, told


def _show(manager, screen: int, name: str) -> str:
    return manager.image_batch.present(manager.displays[screen], _image(name), name)


def test_the_first_pictures_need_no_transition_and_the_last_one_finds_the_batch_idle(two):
    manager, told = two
    manager.image_batch.resolve_spec = lambda selection, seed: None
    manager.set_transition_work_pending(True)
    assert manager.has_admissible_transition_for_open_batch()
    assert [_show(manager, screen, "first") for screen in (0, 1)] == ["base_published"] * 2
    assert told == [("displayed", 0, True), ("idle",), ("displayed", 1, False)]


def test_a_picture_counts_as_displayed_when_its_transition_has_ended_and_the_batch_ends_with_the_last(two):
    manager, told = two
    for screen in (0, 1):
        _show(manager, screen, "first")
    told.clear()
    manager.set_transition_work_pending(True)
    assert [_show(manager, screen, "second") for screen in (0, 1)] == ["transition_started"] * 2
    assert manager.current_images == {0: "first", 1: "first"} and not told
    manager.displays[1].end()
    assert manager.has_transition_work_pending()
    manager.displays[0].end()
    assert told == [("displayed", 1, True), ("ended", 1, True), ("displayed", 0, True), ("idle",), ("ended", 0, False)]
    assert manager.current_images == {0: "second", 1: "second"}


def test_a_running_transition_is_never_cut_short_by_a_newer_picture(two):
    manager, _told = two
    manager.displays[0].shown = _image("old")
    _show(manager, 0, "second")
    running = manager.displays[0].request
    with pytest.raises(RuntimeError):
        _show(manager, 0, "third")
    manager.image_batch.is_open = False                 # as if the batch had been lost
    with pytest.raises(RuntimeError):
        manager.set_transition_work_pending(True)
    assert manager.displays[0].request is running


def test_a_batch_that_is_open_waits_for_the_screens_it_is_told_of_later(two):
    manager, _told = two
    manager.set_transition_work_pending(True, screen_index=0)
    manager.set_transition_work_pending(True, screen_index=1)
    _show(manager, 0, "first")
    assert manager.has_transition_work_pending()
    _show(manager, 1, "first")
    assert not manager.has_transition_work_pending()


def test_cleared_displays_take_a_new_picture(two):
    manager, _told = two
    for display in manager.displays:
        display.clear = lambda display=display: setattr(display, "shown", None)
    manager.set_transition_work_pending(True)
    _show(manager, 0, "first")
    manager.clear_all()
    assert not manager.has_transition_work_pending() and not manager.has_presented_image()
    manager.set_transition_work_pending(True)
    assert [_show(manager, screen, "second") for screen in (0, 1)] == ["base_published"] * 2


def test_without_a_transition_the_shown_picture_stays(two):
    manager, told = two
    old = manager.displays[0].shown = _image("old")
    manager.current_images[0] = "old"
    manager.image_batch.resolve_spec = lambda selection, seed: None
    manager.set_transition_work_pending(True)
    assert not manager.has_admissible_transition_for_open_batch()
    with pytest.raises(RuntimeError):
        _show(manager, 0, "new")
    assert manager.displays[0].shown is old and not told


@pytest.mark.parametrize("screen", (1, None), ids=("that_screen", "nothing_more_comes"))
def test_a_display_that_got_no_picture_does_not_hold_the_batch_open(two, screen):
    manager, told = two
    manager.set_transition_work_pending(True)
    _show(manager, 0, "first")
    assert manager.has_transition_work_pending()
    manager.set_transition_work_pending(False, screen_index=screen)
    assert not manager.has_transition_work_pending() and told[-1] == ("idle",)


def test_a_transition_that_ends_on_another_picture_is_told_and_not_counted(two):
    manager, told = two
    manager.displays[0].shown = _image("old")
    _show(manager, 0, "new")
    manager.displays[0].end(installs=False)
    assert 0 not in manager.current_images and told == [("idle",), ("ended", 0, False)]
