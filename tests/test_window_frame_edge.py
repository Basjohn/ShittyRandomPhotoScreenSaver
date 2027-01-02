"""A window that is sized shows its picture at the new size in the first frame that has it (Spec.md, Visualizer native route).

The real Visualizer Studio in its own visible window on the tests' desktop, sized by Windows as a hand on its edge sizes
it, every frame read back from its swap chain. Beside it, by themselves, the pieces that carry it: which pixels the coming
frame will have, whose framebuffer a read one is, and a viewport moved in one.
"""
from __future__ import annotations

import math
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from rendering.native import composite
from tests._invisible_windows import keep_off_screen

RATIOS = (1.0, 1.25, 1.5, 1.75, 2.0)


def _window(width: int, height: int, ratio: float, *, visible: bool = True, asked: list | None = None):
    def win_id() -> int:
        if asked is not None:
            asked.append(1)
        return 77

    return SimpleNamespace(width=lambda: width, height=lambda: height, effectiveDevicePixelRatio=lambda: ratio,
                           devicePixelRatio=lambda: ratio, isVisible=lambda: visible, winId=win_id)


# ------------------------------------------------------------------------------------------------- the arithmetic

@pytest.mark.parametrize("ratio", RATIOS)
def test_the_studio_counts_in_the_framebuffer_that_was_read_at_every_size(ratio):
    # A window's own pixels are up to one off Qt's whole logical size times the ratio. Compared with "at most 1.0", a
    # rounding error alone refused the right one at 22 of these widths at 150 %: the preview failed and stayed black.
    from ui.studio.surface import _window_ratio

    refused = []
    for pixels in range(900, 3841):
        logical = math.floor(pixels / ratio + 0.5)
        if _window_ratio(_window(logical, logical, ratio), (pixels, pixels)) != (pixels / logical, pixels / logical):
            refused.append(pixels)
    assert refused == []
    # One read before a resize is another window's: then Qt's size counts.
    logical = math.floor(1500 / ratio + 0.5)
    reckoned = math.floor(logical * ratio + 0.5) / logical
    for stale in ((1500 - 3, 1500), (1500, 1500 + 3)):
        assert _window_ratio(_window(logical, logical, ratio), stale) == (reckoned, reckoned)


def test_the_pixels_of_the_coming_frame_are_asked_of_windows_and_believed_only_if_they_can_be_the_windows(monkeypatch):
    told = {"pixels": None}
    monkeypatch.setattr(composite, "client_pixels", lambda _hwnd: told["pixels"])
    coming = composite.coming_window_pixels
    told["pixels"] = (1201, 900)
    assert coming(_window(801, 600, 1.5)) == (1201, 900)              # Windows' own, a pixel off what Qt's size says
    told["pixels"] = None
    assert coming(_window(801, 600, 1.5)) == (1202, 900)              # nobody to ask: reckoned
    told["pixels"] = (237, 39)                                         # minimised: Qt keeps the size it had
    assert coming(_window(933, 600, 1.5)) is None
    told["pixels"] = (0, 0)
    assert coming(_window(933, 600, 1.5)) is None and coming(_window(0, 0, 1.5)) is None
    told["pixels"], asked = (1201, 900), []
    assert coming(_window(801, 600, 1.5, visible=False, asked=asked)) == (1202, 900)
    assert asked == []                                                 # asking would make it a native window


def test_a_viewport_is_moved_in_one():
    # Each side by itself is a place the route cannot draw at once the window's size changed with it.
    from ui.studio.native_viewport import NativeStudioViewport

    viewport = NativeStudioViewport("spectrum", object())
    synced = []
    viewport._sync = lambda: synced.append((viewport.x(), viewport.y(), viewport.width(), viewport.height()))
    viewport.place(3.0, 5.0, 640.0, 360.0)
    assert synced == [(3.0, 5.0, 640.0, 360.0)]
    viewport.setX(4.0)                                                 # by somebody else: heard as ever
    assert synced[1:] == [(4.0, 5.0, 640.0, 360.0)]
    viewport.detach()


# ------------------------------------------------------------------------------------------------ the real window

class _Studio:
    """The Visualizer Studio, paused, in its own window, with what ``Grabs`` of the probe needs to read its frames."""

    def __init__(self) -> None:
        from PySide6.QtCore import Qt

        from tests.test_studio_native_preview import _open
        from tools import player_window_probe
        from ui.studio.surface import StudioWindowSurface

        self.probe, self.swapped = player_window_probe, []

        def surface(controller, **_size):
            made = StudioWindowSurface(controller)
            keep_off_screen(made.window)                # of no harm to the windows of the tests beside this one
            return made

        self.controller, self.surface = _open("spectrum", surface)
        self.window, self.view = self.surface.window, self.surface.viewport
        self.hwnd = int(self.window.winId())
        self.window.frameSwapped.connect(self._swapped, Qt.ConnectionType.DirectConnection)
        self.wait(lambda: self.view.route.published and self.controller.state == "presented"
                  and not self.controller.bridge.previewBusy, 60.0)
        # What the opening still brings (its notes, the measured bars) is in the picture before anything is compared.
        before, same = self.standing(), 0
        for _ in range(40):
            now = self.standing()
            same = same + 1 if np.array_equal(now, before) else 0
            before = now
            if same == 3:
                break
        assert same == 3, "the opened Studio does not come to rest"
        # Its bars are reckoned anew for each size, by a pixel, some frames later: one moment of them from here on, so that
        # only the size can differ.
        self.surface.frameStarted.disconnect(self.controller.on_frame)

    def _swapped(self) -> None:
        self.swapped.append(1)

    def pump(self, seconds: float, until=None) -> None:
        from PySide6.QtCore import QCoreApplication

        end = time.perf_counter() + seconds
        while time.perf_counter() < end and not (until is not None and until()):
            QCoreApplication.processEvents()

    def wait(self, condition, seconds: float) -> None:
        self.pump(seconds, condition)
        assert condition(), (self.controller.state, self.view.route.published, self.view._error)

    def size(self, width: int, height: int) -> None:
        """Windows sizes the client area to these pixels, as a hand on the edge does."""
        outer, inner = self.probe.window_rect(self.hwnd), self.probe.client_rect(self.hwnd)
        self.probe.USER32.SetWindowPos(
            self.hwnd, None, 0, 0, width + outer[2] - outer[0] - (inner[2] - inner[0]),
            height + outer[3] - outer[1] - (inner[3] - inner[1]), self.probe.NO_MOVE | self.probe.NO_Z_NO_ACTIVATE)

    def frame_on_its_way(self) -> None:
        """A frame asked for before whatever comes next, as Qt's own (``QWindow.requestUpdate``) is once it is due: in a
        drag there is always one, and it is drawn ahead of Qt's word of the size."""
        from PySide6.QtCore import QCoreApplication, QEvent

        QCoreApplication.postEvent(self.window, QEvent(QEvent.Type.UpdateRequest))

    def card(self, picture: np.ndarray) -> np.ndarray:
        """The part of ``picture`` in which the scene lies now."""
        from PySide6.QtCore import QPointF

        corner = self.view.mapToScene(QPointF(0.0, 0.0))
        across, down = picture.shape[1] / self.window.width(), picture.shape[0] / self.window.height()
        left, top = round(corner.x() * across), round(corner.y() * down)
        return picture[top:top + round(self.view.height() * down), left:left + round(self.view.width() * across)]

    def standing(self) -> np.ndarray:
        """The picture that stands at this size."""
        self.pump(0.3)
        grabs = self.probe.Grabs(self)
        self.window.update()
        self.pump(5.0, grabs.count)
        return grabs.take()[-1]

    def close(self) -> None:
        from PySide6.QtCore import QCoreApplication, QEvent

        self.surface.frameStarted.connect(self.controller.on_frame)      # its own end disconnects it
        self.controller.close()
        self.pump(0.2)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def studio(native_core_loaded):
    opened = _Studio()
    yield opened
    opened.close()


@pytest.mark.skipif(sys.platform != "win32", reason="sized by Windows (elsewhere the size is reckoned)")
def test_a_sized_studio_is_whole_in_the_first_frame_of_its_new_size(studio):
    """Paused, so nothing but the size asks for a frame, and with a frame on its way when Windows sizes the window. The
    sizes: at 150 % the pixels of the odd ones are no whole number of Qt's own, and 2029 wide is one of those whose
    framebuffer a rounding error refused."""
    wrong = []
    for width, height in ((2031, 1201), (2029, 1202), (1801, 1103), (1999, 1000), (1700, 1211)):
        grabs = studio.probe.Grabs(studio)
        studio.frame_on_its_way()
        studio.size(width, height)
        studio.pump(0.25)
        frames = [frame for frame in grabs.take() if frame.shape[:2] == (height, width)]
        assert frames, "no frame of the new size came"
        rest = studio.standing()
        assert rest.shape[:2] == (height, width) and (studio.card(rest).max(axis=2) > 40).mean() > 0.005
        far = np.abs(studio.card(frames[0]).astype(np.int16) - studio.card(rest)).max()
        shell = (np.abs(frames[0].astype(np.int16) - rest).max(axis=2) > 24).mean()
        if far > 2 or shell > 0.02:
            wrong.append(((width, height), int(far), round(float(shell) * 100.0, 2)))
    route = studio.view.route
    assert wrong == [] and route.failures == 0 and not studio.view._error, (wrong, route.failures, studio.view._error)
