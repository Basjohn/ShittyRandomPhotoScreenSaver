"""A Visualizer that stands still over its whole display while that display changes its resolution, turn or scaling.

A change of the monitors builds the displays anew, but while Settings is open that waits for its close, and until then
the parked picture stands on a display of another size. The REAL owner on the unshown rig, in process, its own scene
drawn by the hidden host of the native core: no window, no device, no real display's settings. The picture is held
against the one that a display opened at the new size draws of the same frame.
"""
from __future__ import annotations

import contextlib
from dataclasses import replace
from unittest import mock

import numpy as np
import pytest

from tests.test_visualizer_nothing_plays import _short_hold, _shown  # noqa: F401  (fixture)
from tests.test_visualizer_owner_engine_worker import _pump
from tests.test_visualizer_pause_session_renewal import (  # noqa: F401  (fixtures)
    _in_process_rig, _no_device_and_a_fresh_run, pcm)
from tools.visualizer_replay.virtual_display import VirtualDisplay
from widgets.spotify_visualizer.visualizer_park import PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION

pytestmark = pytest.mark.qt

#: Holds every display below; the scene lies in it at the display's own size, as in the product's larger window.
CANVAS = (1600, 1600)
SMALL, LARGE = ((1280, 720), 1.0), ((1600, 900), 1.0)
TURNED, SCALED = ((900, 1600), 1.0), ((1280, 720), 1.25)


class Shown:
    """One display of ``size`` (device pixels, ratio) with a Visualizer over all of it, its picture read back."""

    def __init__(self, pcm, mode: str, size, *, style: str = "default") -> None:  # noqa: F811
        from rendering.quick import bootstrap

        self.style = style
        self.stack = contextlib.ExitStack()
        try:
            self.rig, self.owner = _in_process_rig(pcm, mode)
            self.stack.callback(self.rig.close)
            self.runtime = self.owner.host
            self.scene = self.runtime.scene_controller
            if bootstrap.native_hidden_host_size() != (*CANVAS, 1.0):
                bootstrap.close_native_hidden_host()
            self.native = bootstrap.native_hidden_host(*CANVAS, dpr=1.0)
            self.native.set_content(self.scene.scene_root)
            self.stack.callback(self._let_go)
            self.change(size)
            self.owner.full_display.set_expanded_display_style(style)
            assert self.owner.full_display.set_expanded_display(True)
            _shown(self.rig, self.owner)
            for _ in range(40):
                _pump(self.rig, 0.02)
                self.native.frames(1)
            self.pictures = 0
            route = self.runtime.visualizer_item.native_route
            draw = route._sync

            def counted(**kwargs):
                sent = draw(**kwargs)
                self.pictures += bool(sent)
                return sent

            route._sync = counted
        except BaseException:
            self.stack.close()
            raise

    def _let_go(self) -> None:
        self.native.set_content(None)
        self.native.frames(1)
        self.native.set_device_pixel_ratio(1.0)

    def change(self, size) -> None:
        """The display has ``size`` from now on, told as the product's window tells it: the place, then what it is."""
        from PySide6.QtCore import QRectF

        pixels, ratio = size
        display = VirtualDisplay.from_descriptor({"display_pixels": list(pixels), "dpr": ratio, "style": self.style})
        self.native.set_device_pixel_ratio(ratio)
        rect = QRectF(0.0, 0.0, *display.visible)
        self.stack.enter_context(mock.patch.object(self.scene, "_published_scene_rect", return_value=rect))
        self.runtime.window.scene_rect_changed.emit(rect)
        self.runtime._on_display_identity_changed(replace(
            self.runtime.display_identity, geometry=(0, 0, *display.logical),
            available_geometry=(0, 0, *display.logical), device_pixel_ratio=ratio))

    def picture(self) -> np.ndarray:
        # A first frame that came late, on a busy machine, fades in: compared is what stands afterwards.
        composite = self.runtime.visualizer_item.native_route._content.composite
        _pump(self.rig, 5.0, until=lambda: self.native.frames(1) or not composite.state()["fading"])
        assert not composite.state()["fading"]
        for _ in range(12):
            _pump(self.rig, 0.02)
            self.native.frames(1)
        frame = self.native.read()
        rows = np.frombuffer(frame.rgba, dtype=np.uint8)[:frame.width * frame.height * 4]
        rows = rows.reshape(frame.height, frame.width, 4)
        rows = rows[::-1] if frame.y_up_in_framebuffer else rows
        return rows[..., :3].copy()

    def held(self):
        """The frame that stands on the screen."""
        recovery = self.owner._worker_recovery
        return recovery["held"] if recovery is not None else self.owner.controller.logical_mailbox.last_taken

    def draw(self, state) -> None:
        """Show ``state``, a frame of another display, in place of its own."""
        own = self.held()
        identity = self.owner.controller.render_identity
        state = replace(state, runtime_generation=identity.runtime_generation,
                        engine_generation=identity.engine_generation, activation_id=identity.activation_id)
        assert self.owner._present_held(replace(own, state=state), int(own.revision) + 1000)


@pytest.fixture
def shown(pcm):  # noqa: F811
    from widgets.spotify_visualizer import engine_worker_link

    made = []

    def build(*args, **kwargs) -> Shown:
        made.append(Shown(pcm, *args, **kwargs))
        return made[-1]

    def end() -> None:
        while made:
            made.pop().stack.close()

    build.end = end
    with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):
        yield build
        end()


def _opened_there(shown, mode, size, state) -> np.ndarray:
    """``state`` on a display that had ``size`` from the start."""
    shown.end()
    fresh = shown(mode, size)
    fresh.owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
    fresh.draw(state)
    return fresh.picture()


@pytest.mark.parametrize("mode, reason, before, after", (
    ("spectrum", PARK_REASON_SETTINGS_SESSION, LARGE, SMALL), ("spectrum", PARK_REASON_PAUSED, SMALL, TURNED),
    ("sphere", PARK_REASON_SETTINGS_SESSION, SMALL, SCALED), ("shockwave_grid", PARK_REASON_PAUSED, SMALL, LARGE)),
    ids=("smaller", "turned", "scaled", "larger"))
def test_a_still_picture_is_drawn_once_at_the_displays_new_size(shown, mode, reason, before, after):
    display = shown(mode, before)
    display.owner.set_park_reason(reason, True)
    display.picture()
    display.pictures = 0
    display.change(after)
    changed = display.picture()
    assert display.pictures == 1
    display.picture()
    assert display.pictures == 1                                    # and nothing more while it stands there
    opened = _opened_there(shown, mode, after, display.held().state)
    assert np.ptp(opened) > 60                                      # there is a picture to compare
    # The other two are equal to the bit; Neon Lake differs by up to two levels at some hundred pixels.
    assert np.abs(changed.astype(int) - opened).max() <= 2


def test_two_changes_at_once_are_one_picture_and_the_music_goes_on_from_it(shown):
    display = shown("spectrum", SMALL)
    display.owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
    display.picture()
    display.pictures = 0
    display.change(TURNED)
    display.change(LARGE)
    display.picture()
    _x, _y, width, height = display.runtime.visualizer_item.presentation.outer_rect
    assert display.pictures == 1 and LARGE[0][0] * 0.9 < width < LARGE[0][0] and height < LARGE[0][1]
    display.owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False)
    display.picture()
    assert display.pictures > 5


def test_a_fade_that_stands_still_is_drawn_at_the_new_size_and_ends_only_when_it_runs_again(shown):
    display, done = shown("spectrum", SMALL), []
    owner, item = display.owner, display.runtime.visualizer_item
    assert owner.full_display.set_expanded_display(False, animate=True, on_complete=lambda: done.append(True))
    _pump(display.rig, 5.0, until=lambda: 0.05 < item.presentation.scene_fade < 0.95)
    owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
    faded = item.presentation.scene_fade
    assert 0.0 < faded < 1.0 and owner.full_display.drawn
    owner._transition_clock.skip(60.0)                              # Settings stays open long past the fade's end
    display.pictures = 0
    display.change(LARGE)
    display.picture()
    assert display.pictures == 1 and item.presentation.outer_rect[2] > SMALL[0][0]
    assert item.presentation.scene_fade == faded and owner.full_display.fading and not done
    owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False)
    _pump(display.rig, 5.0, until=lambda: bool(done))
    assert done and not owner.full_display.expanded_display and item.presentation.outer_rect[2] < SMALL[0][0]
