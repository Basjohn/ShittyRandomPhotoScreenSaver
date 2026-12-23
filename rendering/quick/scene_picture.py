"""A small picture of what a display's scene shows, read from the scene's own frame.

Never the screen: ``QScreen.grabWindow`` reads the real one (other windows, private content, the user's display even
from a hidden desktop). Never ``QQuickWindow.grabWindow`` either: it blocks the GUI thread, holding the GIL, until the
render thread renders, and the Python render nodes need the GIL there.

``ScenePictureRead`` records the read-back on the render thread, in ``afterRendering`` of frames the window renders
anyway, a few rows of the frame at a time: Qt copies a completed read-back in the render thread's next ``beginFrame``,
and a whole 4K frame there (33 MB) is most of a frame's time. The rows are read from the top down, so what slides in
from the top edge in the same moment is not in the picture yet. The picture is made (scaled) wherever the caller wants
it: ``SceneFrame.picture`` belongs on a worker.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QByteArray, QObject, QRect, QSize, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QRhiReadbackDescription, QRhiReadbackResult, QRhiTexture

from core.logging.logger import get_logger

logger = get_logger(__name__)

# The most rows of the frame one of its frames reads: about 4 MB of a 4K display.
ROWS_PER_FRAME = 272

_FORMATS = {QRhiTexture.Format.RGBA8: QImage.Format.Format_RGBX8888,
            QRhiTexture.Format.BGRA8: QImage.Format.Format_RGB32}      # BGRA bytes: 0xffRRGGBB little-endian

# Qt fills a QRhiReadbackResult when the frame that recorded it completes, in a later beginFrame on the render thread.
# Dropped before that, it is written into freed memory (R-282). So every result is kept here until Qt filled it (a
# non-empty pixelSize), whoever drops the read; pruned only on the render thread that recorded it.
_IN_FLIGHT: list[tuple[int, QRhiReadbackResult]] = []
_IN_FLIGHT_LOCK = threading.Lock()


def _keep_in_flight(result: QRhiReadbackResult | None = None) -> None:
    me = threading.get_ident()
    with _IN_FLIGHT_LOCK:
        _IN_FLIGHT[:] = [(ident, kept) for ident, kept in _IN_FLIGHT if ident != me or kept.pixelSize.isEmpty()]
        if result is not None:
            _IN_FLIGHT.append((me, result))


@dataclass(frozen=True, slots=True)
class SceneRows:
    """Rows of the frame as Qt handed them over: ``rows`` rows from the picture's row ``top``."""

    data: QByteArray = field(repr=False)     # megabytes
    width: int
    rows: int
    top: int                    # of the picture
    picture_rows: int


@dataclass(frozen=True, slots=True)
class SceneFrame:
    """One frame's rows, not yet a picture."""

    parts: tuple[SceneRows, ...]
    picture_size: QSize
    image_format: QImage.Format
    y_up: bool                  # rows run bottom-up (OpenGL)

    def picture(self) -> QImage:
        """The picture (a worker's work: each part is scaled by itself, so nothing is held for long)."""
        picture = QImage(self.picture_size, QImage.Format.Format_RGB32)
        painter = QPainter(picture)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        for part in self.parts:
            time.sleep(0)       # hand the GIL to a waiting GUI or render thread between parts
            rows = QImage(part.data, part.width, part.rows, part.width * 4, self.image_format)
            if self.y_up:
                rows = rows.flipped(Qt.Orientation.Vertical)
            painter.drawImage(0, part.top, rows.scaled(
                self.picture_size.width(), part.picture_rows, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        painter.end()
        return picture


class ScenePictureRead(QObject):
    """One frame of ``window`` (its ``region``, in device pixels), as a ``SceneFrame`` for a ``picture_size`` picture.

    ``finished`` (GUI thread) carries the frame, or None when it could not be read or the read was cancelled. The
    frame's rows come from consecutive frames of the window (``ROWS_PER_FRAME``)."""

    finished = Signal(object)
    _read = Signal(object)      # render thread -> GUI thread
    _next = Signal()            # render thread -> GUI thread: one more frame

    def __init__(self, window: Any, region: QRect, picture_size: QSize, *, rows_per_frame: int = ROWS_PER_FRAME,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._window = window
        self._region = QRect(region)
        self._picture_size = QSize(picture_size)
        self._parts = self._divide(rows_per_frame)
        self._results: list[QRhiReadbackResult] = []
        self._y_up = False
        self._over = False
        self._read.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self._next.connect(window.update, Qt.ConnectionType.QueuedConnection)
        window.afterRendering.connect(self._after_rendering, Qt.ConnectionType.DirectConnection)
        window.update()

    def _divide(self, rows_per_frame: int) -> tuple[tuple[int, int, int, int], ...]:
        """``(row, rows, picture row, picture rows)`` from the top down: whole picture rows, so parts meet exactly."""
        height, picture_height = self._region.height(), self._picture_size.height()
        scale = height / picture_height
        step = max(1, int(rows_per_frame / scale))
        parts = []
        for top in range(0, picture_height, step):
            end = min(picture_height, top + step)
            first, last = round(top * scale), round(end * scale)
            parts.append((first, last - first, top, end - top))
        return tuple(parts)

    def cancel(self) -> None:
        """Nothing more is read; ``finished`` carries None."""
        if not self._over:
            self._read.emit(None)
        self._over = True

    def _after_rendering(self) -> None:                # render thread
        if self._over:
            return
        try:
            if len(self._results) < len(self._parts):
                self._record(self._parts[len(self._results)])
            elif not self._results[-1].pixelSize.isEmpty():
                self._over = True
                self._read.emit(self._frame())
                return
        except Exception as exc:
            self._over = True
            logger.warning("[QUICK] The scene's frame could not be read for a picture: %s", exc)
            self._read.emit(None)
            return
        self._next.emit()

    def _record(self, part: tuple[int, int, int, int]) -> None:
        rhi, swap_chain = self._window.rhi(), self._window.swapChain()
        if rhi is None or swap_chain is None:
            raise RuntimeError("the window has no QRhi swap chain in afterRendering")
        batch = rhi.nextResourceUpdateBatch()
        if batch is None:
            raise RuntimeError("QRhi has no free resource update batch")
        self._y_up = rhi.isYUpInFramebuffer()
        top, rows = self._region.y() + part[0], part[1]
        if self._y_up:
            top = swap_chain.currentPixelSize().height() - top - rows
        description = QRhiReadbackDescription()        # no texture: the swap chain's current back buffer
        description.setRect(QRect(self._region.x(), top, self._region.width(), rows))
        result = QRhiReadbackResult()
        batch.readBackTexture(description, result)
        # After the scene's pass, on the frame's own command buffer. No QRhi.finish: in a frame that is presented it
        # splits the submission (Docs/Research/QRhi_Swapchain_Readback_2026-11-14.md).
        swap_chain.currentFrameCommandBuffer().resourceUpdate(batch)
        _keep_in_flight(result)
        self._results.append(result)

    def _frame(self) -> SceneFrame:
        image_format = _FORMATS.get(self._results[0].format)
        if image_format is None:
            raise RuntimeError(f"no picture format for the swap chain's {self._results[0].format}")
        parts = []
        for (_first, _rows, top, picture_rows), result in zip(self._parts, self._results, strict=True):
            size = result.pixelSize
            # ``data`` wraps the result's member: a QByteArray made from it shares the bytes and outlives the result.
            parts.append(SceneRows(QByteArray(result.data), size.width(), size.height(), top, picture_rows))
        _keep_in_flight()
        return SceneFrame(tuple(parts), self._picture_size, image_format, self._y_up)

    def _deliver(self, frame: SceneFrame | None) -> None:      # GUI thread
        try:
            self._window.afterRendering.disconnect(self._after_rendering)
        except (RuntimeError, TypeError):
            pass                                       # the window went first
        self.finished.emit(frame)


def read_scene_picture(window: Any, region: QRect, picture_width: int,
                       on_frame: Callable[[SceneFrame | None], None]) -> ScenePictureRead:
    """Read ``region`` of ``window``'s scene for a picture ``picture_width`` wide; ``on_frame`` on the GUI thread."""
    height = max(1, round(region.height() * picture_width / region.width()))
    read = ScenePictureRead(window, region, QSize(picture_width, height))
    read.finished.connect(on_frame)
    return read


__all__ = ["ROWS_PER_FRAME", "SceneFrame", "ScenePictureRead", "SceneRows", "read_scene_picture"]
