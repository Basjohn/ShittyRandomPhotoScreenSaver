"""The Studio's preview through the native core (N5.8): the screensaver's own Visualizer route in the Studio's scene.

``NativeStudioViewport`` is the Studio's one viewport (``set_frame``, ``request_snapshot``, the extent and rotation,
the status and snapshot signals); each Studio frame is wrapped as the
render snapshot the screensaver's scene hands its route (``studio_snapshot``: the mode's frame and the live card's
presentation at the viewport's size, ``ui.studio.framed.presentation``) and published through a
``StudioVisualizerRoute``, the screensaver's ``native_route.NativeVisualizerRoute`` with three Studio rules:

* every Studio frame is one instant shown as it is: it is admitted as a present, current frame (the Studio has no
  stream to wait for);
* a first frame that came before the window's framebuffer is shown at once, never faded in
  (``late_first_frame_fades``): the Studio's fade is its shell's;
* a reflecting mode's wallpaper is introduced as already settled (``StudioReflection``): in the saver the photograph
  has been on screen a while, a Studio frame is one instant of a fixture.

Snapshots (the starting-point tiles, Copy Frame) are drawn by a second route of the same kind in the process's hidden
host (``rendering.quick.visualizer.native_capture``), one per window frame, so the live scene's held state is never
disturbed. Rows reach ``snapshotReady`` bottom-up (OpenGL's ``glReadPixels`` order, which the snapshot consumers read).

The viewport needs its window hosted on the native core (``bootstrap.window_hosted``); a window the core does not
host (the degraded display) opens no Studio (``ui.studio.surface.StudioShellHost``).
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QMetaObject, QRectF, Qt, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtQuick import QQuickItem, QQuickWindow, QSGNode, QSGSimpleRectNode

from core.logging.logger import get_logger
from rendering.native.extruded_spectrum_values import Reflection, backdrop_identity
from rendering.quick.visualizer.native_capture import CaptureIdentity, DrawWatch, NativeFrameCapture, capture_ratio
from rendering.quick.visualizer.native_route import (
    GENERIC_MODE_HELD, NativeVisualizerRoute, _content_kind, _extruded_spectrum_held)

logger = get_logger(__name__)

# What the scene composites onto: the same opaque backing for the live viewport and every snapshot, never a chrome
# colour. Production modes draw over their card (transparent backgrounds, translucent rims and glows), so whatever
# lies under the scene shows through; the Studio's scene must not follow the Settings theme.
SCENE_BACKING = (0.0, 0.0, 0.0, 1.0)


class StudioReflection(Reflection):
    """A reflecting mode's wallpaper environment in the Studio: a backdrop it has not introduced yet is stepped in as
    already faded in at the frame's logical time (stepped first a whole blend before it). The introduced identity
    outlives ``reset``: a released environment does not fade the same photograph in again."""

    __slots__ = ("settled",)

    def __init__(self) -> None:
        self.settled: str | None = None
        super().__init__()

    def step(self, backdrop: Any, now: float, blend_s: float | None = None) -> tuple[float, Any]:
        if backdrop is not None:
            identity = backdrop_identity(backdrop)
            if identity != self.settled:
                span = float(blend_s) if blend_s and blend_s > 0.0 else self.blend_default()
                super().step(backdrop, float(now) - span - 1.0, blend_s)
                self.settled = identity
        return super().step(backdrop, now, blend_s)


class StudioVisualizerRoute(NativeVisualizerRoute):
    """The screensaver's native Visualizer route with the Studio's two rules (module docstring)."""

    #: The reflecting modes' environments are the Studio's; any other held state is the screensaver's own.
    held_factories = {mode_id: StudioReflection if factory is _extruded_spectrum_held else factory
                      for mode_id, factory in GENERIC_MODE_HELD.items()}
    late_first_frame_fades = False

    def admission_flags(self, logical: Any) -> int:
        from core.visualizer_engine.packet_abi import FLAG_PRESENT_FRAME, FLAG_SOURCE_CURRENT

        return super().admission_flags(logical) | FLAG_PRESENT_FRAME | FLAG_SOURCE_CURRENT

    def window_pixels(self, mode_id: str) -> tuple[int, int] | None:
        """The pixels the route counts the card in: the window's framebuffer as ``mode_id``'s native item read it at its
        last synchronisation, at the edge of a resized window's frame those that frame will have. None before the
        item's first, or with no native item yet."""
        content = self._contents.get(_content_kind(str(mode_id)))
        if content is None:
            return None
        try:
            return self._window_metrics(None, str(mode_id))[1] if self._at_frame else content.composite.window_pixels()
        except Exception:
            return None


def studio_snapshot(frame: Any, presentation: Any, revision: int) -> Any:
    """``frame`` (a Studio evaluator's: a whole ``VisualizerLogicalFrame``, or a mode's frame alone) as the render
    snapshot the screensaver's route draws: a mode frame alone is carried in a logical frame of one present, current
    instant (no bars of its own: the mode's frame holds what it draws). Extruded Bubble's drift families are carried
    source-free (``render_descriptor``), as the screensaver's logical capture carries them
    (``logical_frame_capture``): the CPU reference's arrays stay with the Studio's simulation. A Waveform frame built
    for no card yet (``framed_view`` empty) is given the Studio card's own view (``resolve_framed_view``), as the
    screensaver's capture is given its drawn card's: the record's camera, and the route's frame gate, read it."""
    import dataclasses

    from widgets.spotify_visualizer.render_state import (VisualizerCommonState, VisualizerLogicalFrame,
                                                         VisualizerRenderSnapshot)

    logical = frame
    state = frame.mode_state if isinstance(frame, VisualizerLogicalFrame) else getattr(frame, "mode_state", frame)
    carried = state
    families = getattr(state, "drift_families", ())
    if any(getattr(family, "source", ()) for family in families):
        state = dataclasses.replace(state, drift_families=tuple(family.render_descriptor for family in families))
    if hasattr(state, "framed_view") and not state.framed_view:
        from rendering.quick.visualizer.framed_view import resolve_framed_view

        view = resolve_framed_view(presentation)
        if view is not None:
            state = dataclasses.replace(state, framed_view=tuple(view))
    if state is not carried and isinstance(frame, VisualizerLogicalFrame):
        logical = dataclasses.replace(frame, mode_state=state)
    if not isinstance(logical, VisualizerLogicalFrame):
        logical = VisualizerLogicalFrame(
            runtime_generation=1, engine_generation=1, activation_id=1, source_generation=1, source_activation_id=1,
            mode_id=str(state.mode_id), playing=False, logical_timestamp=0.0, source_timestamp=None, changed=True,
            present_frame=True, mode_reveal_ready=True, common=VisualizerCommonState((), 0), mode_state=state)
    return VisualizerRenderSnapshot(logical_revision=max(1, int(revision)), logical=logical,
                                    presentation=presentation)


def studio_presentation(mode_id: str, logical_size: tuple[float, float], extent: Any, style: tuple, *, dpr: float,
                        content_rotation_quarters: int = 0) -> Any:
    from ui.studio.framed import presentation

    return presentation(mode_id, logical_size, extent, style, dpr=dpr,
                        content_rotation_quarters=content_rotation_quarters)


class NativeStudioViewport(QQuickItem):
    """The Studio's scene drawn by the native core."""

    rendered = Signal(int)          # serial of a frame the native item drew
    renderError = Signal(str)
    preparing = Signal()
    snapshotReady = Signal(str, int, int, bytes)     # key, width, height, RGBA rows bottom-up
    snapshotFailed = Signal(str, str)
    snapshotPending = Signal()
    extentChanged = Signal()
    framebufferChanged = Signal()   # the native item read a new framebuffer size: the shell refits on its pixels

    def __init__(self, mode_id: str, core: Any, parent: QQuickItem | None = None) -> None:
        self._mode_id = str(mode_id)
        self._frame: Any = None
        self._serial = 0
        self._revision = 0
        self._extent: tuple[float, float] | None = None
        self._base_extent: tuple[float, float] | None = None
        self._fill = False
        self._slot_size = (0.0, 0.0)
        self.content_rotation_quarters = 0
        self._style: tuple = ()
        self._bound_window: QQuickWindow | None = None
        self._snapshot_jobs: list = []
        self._snapshot_job: tuple | None = None
        self._capture: NativeFrameCapture | None = None
        self._offered: tuple | None = None
        self._presentation: Any = None
        self._published_serial = 0
        self._rendered_serial = 0
        self._drawn_at = 0
        self._watch = DrawWatch()
        self._seen_serial = 0           # the frame at the last window frame's end (``_finish_kept_picture``)
        self._confirmed = False
        self._error = ""
        self._detached = False
        self._placing = False           # inside ``place``: its parts are no place of their own
        self.reoffers = 0               # window frames that re-offered a published frame the core had not drawn yet
        #: The window's framebuffer as the native item last read it (None before): the shell puts the viewport on
        #: its whole pixels (``ui.studio.surface.whole_pixel_frame``).
        self.framebuffer: tuple[int, int] | None = None
        super().__init__(parent)
        from rendering.quick.visualizer.native_capture import _Frames

        self._frames = _Frames()
        self._identity = self._frames.identity(CaptureIdentity(self._mode_id))
        self._route = StudioVisualizerRoute(core, self)
        self._route.set_update_request(self._sync)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)     # the scene's backing, under the native item
        self.windowChanged.connect(self._bind_window)
        for signal in (self.widthChanged, self.heightChanged, self.xChanged, self.yChanged, self.visibleChanged):
            signal.connect(self._geometry_changed)
        # A finished snapshot starts the next queued one.
        self.snapshotReady.connect(self._next_snapshot, Qt.ConnectionType.QueuedConnection)
        self.snapshotFailed.connect(self._next_snapshot, Qt.ConnectionType.QueuedConnection)
        self._bind_window(self.window())       # constructed inside a window: windowChanged already fired

    @property
    def route(self) -> StudioVisualizerRoute:
        return self._route

    # ---------------------------------------------------------------------------------------- GUI thread API

    def set_content_rotation(self, quarters: int) -> None:
        if self.content_rotation_quarters != quarters:
            self.content_rotation_quarters = quarters
            self._sync()

    def set_frame(self, frame: Any) -> int:
        self._frame = frame
        self._serial += 1
        self._sync()
        return self._serial

    def request_snapshot(self, key: str, frame: Any, size: tuple[int, int], logical: tuple[float, float],
                         extent: tuple[float, float] | None, style: tuple = (), *,
                         content_rotation_quarters: int = 0) -> None:
        """Draw ``frame`` once into a ``size`` pixel image (``logical`` item size) through the native core; the result
        arrives as ``snapshotReady``. Requests are served in order, one step per window frame."""
        self._snapshot_jobs.append((key, frame, int(size[0]), int(size[1]), logical, extent, tuple(style),
                                    content_rotation_quarters))
        self._request_window_frame()

    @Slot()
    def _next_snapshot(self, *_args) -> None:
        if self._snapshot_jobs:
            self._request_window_frame()

    @property
    def snapshot_queue(self) -> int:
        return len(self._snapshot_jobs)

    @property
    def extent(self) -> tuple[float, float] | None:
        return self._extent

    def set_extent(self, extent: tuple[float, float] | None, style: tuple = (), *, fill: bool = False) -> None:
        """This world extent letterboxed inside the slot (None: fill it)."""
        base = None if extent is None else (float(extent[0]), float(extent[1]))
        if base == self._base_extent and bool(fill) == self._fill and tuple(style) == self._style:
            return
        self._base_extent, self._fill, self._style = base, bool(fill), tuple(style)
        self._extent = self._presented_extent()
        self.extentChanged.emit()
        self._sync()

    def _presented_extent(self) -> tuple[float, float] | None:
        base = self._base_extent
        width, height = self._slot_size
        if base is None or not self._fill or width <= 0.0 or height <= 0.0:
            return base
        from ui.studio.adapter import fill_extent
        return fill_extent(base, width / height)

    def place(self, x: float, y: float, width: float, height: float) -> None:
        """The viewport's rect in its slot, in one: synced once with all of it. Each part alone is a place the route
        cannot draw at when the window's size changed with it (the new pixels' ratio with the old position is no whole
        pixel), which counted as a failure and faded the scene."""
        self._placing = True
        try:
            self.setX(x)
            self.setY(y)
            self.setWidth(width)
            self.setHeight(height)
        finally:
            self._placing = False
        self._geometry_changed()

    def fit_slot(self, width: float, height: float) -> tuple[float, float] | None:
        self._slot_size = (float(width), float(height))
        extent = self._presented_extent()
        if extent != self._extent:
            self._extent = extent
            self._sync()
        QQuickItem.update(self)                # the backing covers the slot
        return self._extent

    def detach(self) -> None:
        """Stop accepting frames (GUI thread): the native items go before the window retires."""
        self._frame = None
        self._detached = True
        self._snapshot_jobs.clear()
        self._route.close()
        self._frames.close()
        capture, self._capture = self._capture, None
        if capture is not None:
            capture.close()

    # ------------------------------------------------------------------------------------------ the drawing

    def _window_ratio(self) -> float:
        window = self.window()
        try:
            return float(window.effectiveDevicePixelRatio()) if window is not None else 1.0
        except Exception:
            return 1.0

    def display_motion_span_px(self) -> float:
        """Resolve Spectrum motion at a Studio geometry edge, before evaluation.

        Uses the same presentation inputs/ratio rounding as _sync. This is not
        called on ordinary playback frames and never queries the native item.
        """
        from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
        window = self.window()
        if window is None:
            raise RuntimeError('Studio motion geometry requires its actual window')
        card = studio_presentation(self._mode_id, (float(self.width()), float(self.height())),
                                   self._extent, self._style, dpr=round(float(window.effectiveDevicePixelRatio()), 4),
                                   content_rotation_quarters=self.content_rotation_quarters)
        return resolve_spectrum_motion_span_px(card)

    @Slot()
    def _geometry_changed(self) -> None:
        if self._placing:
            return
        QQuickItem.update(self)
        self._sync()

    def _sync(self) -> None:
        """The current frame at the viewport's card offered to the route (once per change) and the route synced. A
        hidden viewport (an inspector-only Studio's) offers nothing: it draws no scene until it is shown."""
        if self._detached or self._route.closed:
            return
        pixels = self._route.window_pixels(self._mode_id)
        if pixels is not None and pixels != self.framebuffer:
            # The route counts the card in these pixels: a framebuffer the shell's fit did not predict (a window's own
            # pixels are no whole number of logical ones) is refitted first, and a viewport that moved for it is synced
            # by that move.
            self.framebuffer = pixels
            placed = (self.x(), self.y(), self.width(), self.height())
            self.framebufferChanged.emit()
            if (self.x(), self.y(), self.width(), self.height()) != placed:
                return
        frame, width, height = self._frame, float(self.width()), float(self.height())
        if frame is None or width <= 0.0 or height <= 0.0 or not self.isVisible() or self.window() is None:
            return
        key = (self._serial, width, height, self._extent, self._style, self.content_rotation_quarters,
               round(self._window_ratio(), 4))
        if key != self._offered:
            try:
                self._presentation = studio_presentation(
                    self._mode_id, (width, height), self._extent, self._style, dpr=key[-1],
                    content_rotation_quarters=self.content_rotation_quarters)
                self._revision += 1
                self._frames.offer(studio_snapshot(frame, self._presentation, self._revision))
            except Exception as exc:
                self._note_error(f"{type(exc).__name__}: {exc}")
                return
            self._offered = key
        before = self._route.published
        idle = self._published_serial <= self._rendered_serial
        if idle:
            # The draw count before this publish: a frame drawn after it is the publish's (never a placeholder that a
            # first count of 0 passes). Until the preview is confirmed live, the source's accepted frames are watched
            # too (``DrawWatch``: a retained older record also counts as a draw); a JSON read, so not every frame.
            composite = self._route.trace_composite
            status = composite.content_status() if composite is not None else None
            self._drawn_at = int(status.draws) if status is not None else 0
        if not self._confirmed and not self._watch.armed:
            self._watch.arm(self._route)
        self._route.sync(bridge=self._frames, identity=self._identity, presentation=self._presentation,
                         authority=True)
        if self._route.published != before:
            self._published_serial = self._serial
            self._request_window_frame()
        if self._route.failed:
            self._note_error(f"the native route failed drawing {self._mode_id}")
        elif self._error:
            self._error = ""

    def _note_error(self, signature: str) -> None:
        self._confirmed = False
        if signature != self._error:
            self._error = signature
            logger.error("[STUDIO] Native viewport: %s", signature)
        self.renderError.emit(signature)

    def _request_window_frame(self) -> None:
        window = self.window()
        if window is not None:
            window.update()

    @Slot(QQuickWindow)
    def _bind_window(self, window: QQuickWindow | None) -> None:
        if window is self._bound_window:
            return
        if self._bound_window is not None:
            try:
                self._bound_window.afterRendering.disconnect(self._after_rendering)
            except (RuntimeError, TypeError):
                pass
        self._bound_window = window
        self._confirmed = False                 # a new window's first frame is watched again
        self._watch.armed = False
        if window is not None:
            window.afterRendering.connect(self._after_rendering, Qt.ConnectionType.QueuedConnection)
            self._route.prepare()
            self._sync()

    @Slot()
    def _after_rendering(self) -> None:
        """A window frame ended (queued to the GUI thread): a published frame the native item drew is reported, and
        the next snapshot step runs."""
        if self._detached:
            return
        if self._published_serial > self._rendered_serial:
            if self._confirmed:
                composite = self._route.trace_composite
                status = composite.content_status() if composite is not None else None
                drew = status is not None and int(status.draws) > self._drawn_at
            else:
                try:
                    drew = self._watch.drew(self._route)
                except RuntimeError as exc:
                    drew = False
                    self._note_error(str(exc))
                self._confirmed = drew
            if drew:
                self._rendered_serial = self._published_serial
                self.rendered.emit(int(self._rendered_serial))
            else:
                # Not drawn yet: the core builds the mode's units a budget per record and draws once they are whole. A
                # paused Studio publishes one frame, and its frame says playing (the fixture's audio), so the core never
                # asks for the next record itself: each window frame re-offers the held frame (one more record of it)
                # until it is drawn, which ends it.
                self.reoffers += 1
                self._offered = None
                self._sync()
                self._request_window_frame()
        if self._published_serial <= self._rendered_serial:
            self._finish_kept_picture()
        self._seen_serial = self._serial
        self._snapshot_step()

    def _finish_kept_picture(self) -> None:
        """A mode whose picture is made over many records (Concrete Rain's street) is finished while the Studio is paused:
        the frame on screen is offered again until the picture is whole. While it plays, its frames bring it along."""
        if self._frame is None or not self._route.records_short:
            return
        if self._serial == self._seen_serial:
            self._offered = None
            self._sync()
        self._request_window_frame()

    # ----------------------------------------------------------------------------------------- the snapshots

    def _snapshot_step(self) -> None:
        if self._snapshot_job is None:
            if not self._snapshot_jobs:
                return
            self._snapshot_job = self._snapshot_jobs.pop(0)
            key, frame, width, height, logical, extent, style, quarters = self._snapshot_job
            try:
                if self._capture is None:
                    self._capture = NativeFrameCapture(StudioVisualizerRoute,
                                                       background=tuple(round(c * 255) for c in SCENE_BACKING[:3]))
                # Drawn at the ratio the hidden host draws at: a resident scene's (a hidden Studio surface's) is
                # never changed under it, so a snapshot asked at another ratio is drawn, and reported, at that one.
                ratio = capture_ratio(width / max(1e-6, float(logical[0])))
                width = max(1, round(float(logical[0]) * ratio))
                height = max(1, round(float(logical[1]) * ratio))
                self._snapshot_job = (key, frame, width, height, logical, extent, style, quarters)
                presentation = studio_presentation(self._mode_id, (float(logical[0]), float(logical[1])), extent,
                                                   style, dpr=ratio, content_rotation_quarters=quarters)
                self._revision += 1
                self._capture.begin(studio_snapshot(frame, presentation, self._revision), self._identity,
                                    (width, height), dpr=ratio)
            except Exception as exc:
                self._snapshot_failed(f"{type(exc).__name__}: {exc}")
                return
        key, _frame, width, height = self._snapshot_job[:4]
        try:
            rows = self._capture.step()
        except Exception as exc:
            self._snapshot_failed(f"{type(exc).__name__}: {exc}")
            return
        if rows is None:
            self.snapshotPending.emit()
            self._request_window_frame()
            return
        self._snapshot_job = None
        self.snapshotReady.emit(str(key), int(width), int(height), bytes(rows[::-1].tobytes()))

    def _snapshot_failed(self, signature: str) -> None:
        key = self._snapshot_job[0] if self._snapshot_job is not None else ""
        self._snapshot_job = None
        logger.error("[STUDIO] Snapshot failed: %s", signature)
        self.snapshotFailed.emit(str(key), signature)

    # ------------------------------------------------------------------------------------------ the backing

    def updatePaintNode(self, old_node: QSGNode | None, _data: QQuickItem.UpdatePaintNodeData) -> QSGNode:
        """The scene's backing (``SCENE_BACKING``) over the whole slot: nothing the chrome painted under the viewport
        composites into the scene."""
        node = old_node if isinstance(old_node, QSGSimpleRectNode) else QSGSimpleRectNode()
        slot = self.parentItem()
        if slot is not None:
            rect = QRectF(-self.x(), -self.y(), slot.width(), slot.height())
        else:
            rect = QRectF(0.0, 0.0, self.width(), self.height())
        node.setRect(rect)
        node.setColor(QColor.fromRgbF(*SCENE_BACKING))
        return node


__all__ = ["NativeStudioViewport", "SCENE_BACKING", "StudioReflection", "StudioVisualizerRoute", "studio_presentation", "studio_snapshot"]
