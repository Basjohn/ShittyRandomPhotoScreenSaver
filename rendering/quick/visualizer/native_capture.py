"""One Visualizer frame drawn by the native core and read back (N5.8): the Studio's snapshots and the media tools.

A ``NativeFrameCapture`` draws a snapshot through a native Visualizer route (``native_route.NativeVisualizerRoute``,
or a host's own subclass: the Studio's) whose content host is an item in the process's hidden host
(``bootstrap.native_hidden_host``), over a plain backing, and reads the frame back at its end. Nothing is shown; the
hidden host is the process's one, kept. The capture's scene lies above whatever else the host shows (an offscreen
Studio shell resident in it, ``claim_hidden_host``), so a capture never takes the host from its resident.

``step`` is one hidden frame (a frame-paced owner, the Studio, calls it at its window's frame edges: no timer, no
wait); ``capture`` runs the steps to the end and may wait for the core's jobs (a harness's call, never the product's).
"""
from __future__ import annotations

import time
import weakref
from typing import Any, Callable, NamedTuple

from core.logging.logger import get_logger

logger = get_logger(__name__)

#: The capture's backing scene (its colour set per capture).
_SCENE_QML = b"""import QtQuick
Rectangle {
    color: "#000000"
}
"""
#: The same scene with a picture behind the capture, one picture pixel to one frame pixel.
_PICTURE_SCENE_QML = b"""import QtQuick
Rectangle {
    id: stage
    color: "#000000"
    property url picture
    readonly property bool pictureReady: shown.status === Image.Ready
    Image { id: shown; anchors.fill: parent; source: stage.picture; cache: false; smooth: false }
}
"""
#: Above any resident scene of the hidden host.
_OVERLAY_Z = 1.0e6
#: The hidden frames a capture is given at most for its record to draw, beside those the core spends on a program's
#: first build: a driver new to a program compiles it for as long as it takes (Concrete Rain's street 32 s).
CAPTURE_FRAMES = 600
#: The longest a harness's ``capture`` runs before it fails.
CAPTURE_SECONDS = 30.0


class CaptureIdentity(NamedTuple):
    """The stream identity a capture's route binds (the route compares identities by value)."""

    mode_id: str
    runtime_generation: int = 1
    engine_generation: int = 1
    activation_id: int = 1


class _Frames:
    """The capture's bridge: the offered snapshot, handed to the route's take once (the route's own edges then find
    nothing new and rest). Extruded Bubble's frames are made a stream of their own (``PreviewDriftStream``: the core
    solves their drift from an arena); the route must bind ``identity``'s stream, which names it."""

    def __init__(self) -> None:
        self.pending: Any = None
        self._drift: Any = None

    def _drift_stream(self) -> Any:
        if self._drift is None:
            from core.visualizer_engine.extruded_bubble_native_schema import PreviewDriftStream

            self._drift = PreviewDriftStream()
            weakref.finalize(self, self._drift.close)
        return self._drift

    def identity(self, identity: Any) -> Any:
        """``identity`` as the route binds it for this bridge's frames."""
        if identity.mode_id != "extruded_bubble":
            return identity
        return CaptureIdentity(identity.mode_id, self._drift_stream().namespace)

    def offer(self, snapshot: Any) -> None:
        if hasattr(getattr(snapshot.logical, "mode_state", None), "drift_families"):
            snapshot = self._drift_stream().admit(snapshot)
        self.pending = snapshot

    def close(self) -> None:
        drift, self._drift = self._drift, None
        self.pending = None
        if drift is not None:
            drift.close()

    def admit_at_sync(self) -> None:
        return None

    def take_for_render(self, **_kwargs: Any) -> Any:
        snapshot, self.pending = self.pending, None
        if snapshot is not None and self._drift is not None:
            self._drift.taken()
        return snapshot


# ------------------------------------------------------------------------------------------- the hidden host

class _Resident(NamedTuple):
    owner: Any
    host: Any
    dpr: float


_resident: _Resident | None = None
_windows: dict[int, Any] = {}
#: The live captures: their scenes are dropped before any close of the host (never destroyed in a dead window).
_captures: "weakref.WeakSet[NativeFrameCapture]" = weakref.WeakSet()
#: The kept host's current device pixel ratio as a capture set it (the host reports none of its own).
_ratios: dict[int, tuple] = {}            # id(host) -> (its weakref: a recycled id is not it, ratio)

#: The single drawing capture; waiting begins hold no host ownership. Weak so tracking never extends lifetime.
_active_capture: weakref.ReferenceType | None = None


def _active() -> Any:
    return _active_capture() if _active_capture is not None else None


def _require_idle_host() -> None:
    if _active() is not None:
        raise RuntimeError("the hidden host has an active capture; finish it before tool host changes")


def product_capture_extent() -> tuple[int, int]:
    """The largest frame, in device pixels, the Studio asks a capture for: its copied frame is its viewport at the
    window's ratio, so never more than the biggest screen at that screen's ratio (a preview tile is far smaller).
    Rechecked only when a requested frame exceeds the retained host."""
    import math

    from PySide6.QtGui import QGuiApplication

    width = height = 1
    for screen in QGuiApplication.screens():
        geometry, ratio = screen.geometry(), float(screen.devicePixelRatio())
        width = max(width, math.ceil(geometry.width() * ratio))
        height = max(height, math.ceil(geometry.height() * ratio))
    return width, height


def _close_host() -> None:
    """Retire the kept host: every live capture's scene is dropped first (its composites destroyed while
    the window lives, their nodes released by one more frame), then the host closed."""
    from rendering.quick import bootstrap

    _require_idle_host()
    held = bootstrap._owner.hidden_host
    for capture in list(_captures):
        capture._drop_scene()
    if held is not None and not held.closed:
        held.frames(1)
    _forget_windows()
    _ratios.clear()
    bootstrap.close_native_hidden_host()


def claim_hidden_host(owner: Any, width: int, height: int, *, dpr: float = 1.0, timestamps: bool = False) -> Any:
    """The hidden host for ``owner``'s resident scene (an offscreen Studio shell): made at this size (closed and made
    again when the kept one has another; a tool's choice, never the product's) and never resized while it is claimed.
    ``timestamps``: a tool's ``--cost`` host, whose QRhi times whole frames."""
    global _resident
    from rendering.quick import bootstrap

    _require_idle_host()
    if _resident is not None and _resident.owner is not owner:
        raise RuntimeError("the hidden host already holds another resident scene")
    try:
        host = bootstrap.native_hidden_host(int(width), int(height), dpr=float(dpr), timestamps=timestamps)
    except ValueError:
        _close_host()
        host = bootstrap.native_hidden_host(int(width), int(height), dpr=float(dpr), timestamps=timestamps)
    _resident = _Resident(owner, host, float(dpr))
    return host


def reserve_hidden_host(width: int, height: int) -> Any:
    """A tool's host of at least ``width`` x ``height`` device pixels before its captures (closed and made again when
    the kept one is smaller: a tool's choice, never the product's)."""
    from rendering.quick import bootstrap

    global _resident
    _require_idle_host()
    if _resident is not None and _resident.host.closed:
        _resident = None                    # its host is gone: nothing is held
    if _resident is not None:
        raise RuntimeError("the hidden host holds a resident scene")
    size = bootstrap.native_hidden_host_size()
    if size is not None and size[0] >= width and size[1] >= height and size[2] == 1.0 and len(size) == 3:
        return bootstrap.native_hidden_host(*size[:2])
    if size is not None:
        _close_host()
    return bootstrap.native_hidden_host(int(width), int(height))


def capture_ratio(requested: float) -> float:
    """The pixel ratio a capture of ``requested`` draws at: the resident's when the hidden host holds one (its ratio is
    never changed under it, ``NativeFrameCapture.begin``), else the requested one."""
    resident = _resident
    if resident is not None and not resident.host.closed:
        return float(resident.dpr)
    return float(requested)


def release_hidden_host(owner: Any) -> None:
    """``owner``'s resident scene is gone: captures may resize the host again, and the kept window forgets the pointer
    the scene was given (``_forget_pointer``)."""
    global _resident
    if _resident is not None and _resident.owner is owner:
        _forget_pointer(_resident.host)
        _resident = None


def _forget_pointer(host: Any) -> None:
    """The kept host's window outlives each resident scene, and with it the pointer position and hover its last scene
    was sent: the next scene's hover handlers would find themselves under that position at their first frame (a Show
    On Hover reveal held open by a pointer that left with the previous test). A Leave clears both, as the pointer
    leaving a real window does."""
    import shiboken6
    from PySide6.QtCore import QCoreApplication, QEvent

    held = _windows.get(id(host))
    if held is None or held[2]() is not host or host.closed or not shiboken6.isValid(held[0]):
        return                              # the window was never handed out: no scene was sent a pointer
    QCoreApplication.sendEvent(held[0], QEvent(QEvent.Type.Leave))


def _forget_windows() -> None:
    _windows.clear()


def hidden_window(host: Any) -> Any:
    """The hidden host's ``QQuickWindow`` (found once per host through a probe item: the host never hands it out)."""
    import shiboken6

    held = _windows.get(id(host))
    # Keyed by id: a host closed elsewhere (``bootstrap.close_native_hidden_host``) and a new one at a recycled id must
    # not get the old entry, so the entry names its host and is used only for that host, still open.
    if (held is not None and held[2]() is host and not host.closed and shiboken6.isValid(held[0])):
        return held[0]
    from PySide6.QtQuick import QQuickItem

    probe = QQuickItem()
    host.set_content(probe)
    window = probe.window()
    host.set_content(None)
    probe.setParentItem(None)
    if window is None:
        raise RuntimeError("the hidden host has no window")
    _windows.clear()                        # one host at a time: an older one is closed
    # The probe is kept with the window: PySide ties the ``window()`` wrapper to the item it came from, and the
    # wrapper is invalidated (never the window) when that item goes.
    _windows[id(host)] = (window, probe, weakref.ref(host))
    return window


class NativeRouteFailed(RuntimeError):
    """The core's route for a mode failed while a capture drew it (a mode the process's API cannot draw, for one)."""


class _HostBusy(RuntimeError):
    """A capture must wait for the drawing owner to release the host."""


def _canvas_host(width: int, height: int) -> tuple[Any, float]:
    """The retained host and its base ratio. Only a size miss rechecks current screen bounds; supported growth
    retires all old scenes at idle. Resident scenes and active capture jobs keep their host."""
    from rendering.quick import bootstrap

    resident = _resident
    size = bootstrap.native_hidden_host_size()
    if resident is not None:
        if resident.host.closed:
            raise RuntimeError("the resident hidden host is closed; its owner must release it before capture")
        if size is not None and (size[0] < width or size[1] < height):
            raise RuntimeError(f"the resident hidden host ({size[0]}x{size[1]}) is smaller than the capture "
                               f"({width}x{height})")
        if _active() is not None:
            raise _HostBusy("the hidden host has an active capture")
        return resident.host, resident.dpr
    if size is None:
        if _active() is not None:
            raise _HostBusy("the hidden host has an active capture")
        extent = product_capture_extent()
        made = time.perf_counter()
        host = bootstrap.native_hidden_host(max(int(width), extent[0]), max(int(height), extent[1]))
        logger.info("[CAPTURE] hidden host made at the first capture: %dx%d in %.0f ms on the GUI thread",
                    max(int(width), extent[0]), max(int(height), extent[1]), (time.perf_counter() - made) * 1000.0)
        return host, 1.0
    if size[0] < width or size[1] < height:
        extent = product_capture_extent()
        if width > extent[0] or height > extent[1]:
            raise RuntimeError(f"the hidden host ({size[0]}x{size[1]}) is smaller than the capture ({width}x{height}); "
                               f"current screen bounds ({extent[0]}x{extent[1]}) do not support the request")
        # GUI-thread begin/step: no other job can start between this check and retirement. Waiting requests
        # have no active scene/job and survive _drop_scene, so two waiters cannot deadlock one another.
        if _active() is not None:
            raise _HostBusy("hidden host growth is waiting for an active capture")
        target = (max(size[0], extent[0]), max(size[1], extent[1]))
        made = time.perf_counter()
        _close_host()
        host = bootstrap.native_hidden_host(*target)
        logger.info("[CAPTURE] hidden host grew from %dx%d to %dx%d in %.0f ms on the GUI thread",
                    size[0], size[1], *target, (time.perf_counter() - made) * 1000.0)
        return host, 1.0
    if _active() is not None:
        raise _HostBusy("the hidden host has an active capture")
    return bootstrap.native_hidden_host(*size[:2], dpr=size[2], timestamps=len(size) > 3), float(size[2])


def _host_ratio(host: Any, base: float) -> float:
    held = _ratios.get(id(host))
    return held[1] if held is not None and held[0]() is host else base


def _set_host_ratio(host: Any, ratio: float, base: float) -> None:
    if host is None or host.closed or _host_ratio(host, base) == ratio:
        return
    host.set_device_pixel_ratio(float(ratio))
    _ratios[id(host)] = (weakref.ref(host), float(ratio))


# ------------------------------------------------------------------------------------------- the drawn record

def _source_facts(composite: Any) -> tuple[int, int, int]:
    """(frames accepted, frames the admission rule rejected, texture upload jobs in flight) of the composite's stream
    source: its state report, a JSON read (milliseconds for a mode with large facts), so read at a capture's edges,
    never per frame."""
    state = composite.state()
    source = state.get("mode") if isinstance(state.get("mode"), dict) else state.get("spectrum")
    if not isinstance(source, dict):
        return 0, 0, 0
    jobs = source.get("texture_jobs")
    pending = int(jobs.get("pending", 0)) if isinstance(jobs, dict) else 0
    return int(source.get("accepted", 0)), int(source.get("admission_rejected", 0)), pending


def _source_counts(composite: Any) -> tuple[int, int]:
    """(frames accepted, frames the admission rule rejected) of the composite's stream source (``_source_facts``)."""
    return _source_facts(composite)[:2]


class DrawWatch:
    """Whether the core drew the record of a frame published after :meth:`arm`. The core's draw count
    (``content_status().draws``) rises at every drawn record of the source's current record, and that is a retained
    older frame when the surface is dirtied (a card, settings or texture) before the new frame is accepted, or when
    the admission rule rejected it. So a draw counts only when it rose over a frame at whose end the source had
    accepted a frame since the arm (a frame's record follows its sync, where the accept happens). Observed once per
    frame by its owner.

    ``settled`` (a capture's watch): the draw counts only once the content has no texture upload job in flight. On
    Vulkan a texture the frame sends (Mirror Faces' wallpapers) uploads on the core's job queue while the record draws
    with the front it holds (the 1x1 placeholder before a first wallpaper), so a capture read at the first draw showed
    another reflection than every later draw of the same frame (20 Dec); the record after the commit draws it whole. A
    live view (the Studio's viewport) shows the product's frames as they come and does not wait."""

    def __init__(self, *, settled: bool = False) -> None:
        self._composite: Any = None
        self._draws = self._accepted = self._rejected = 0
        self.armed = False
        self.settled = bool(settled)

    def arm(self, route: Any) -> None:
        """Before the publish: the composite's counts as they are (zero for a composite not made yet)."""
        composite = route.trace_composite
        status = composite.content_status() if composite is not None else None
        self._composite = composite
        self._draws = int(status.draws) if status is not None else 0
        self._accepted, self._rejected = _source_counts(composite) if composite is not None else (0, 0)
        self.armed = True

    def drew(self, route: Any) -> bool:
        """True once a frame drew the record of a frame accepted since the arm; raises when the admission rule
        rejected it (it never draws)."""
        if not self.armed:
            return False
        composite = route.trace_composite
        if composite is None:
            return False
        if composite is not self._composite:            # made since the arm: everything it drew is new
            self._composite, self._draws, self._accepted, self._rejected = composite, 0, 0, 0
        status = composite.content_status()
        if status is None or int(status.draws) <= self._draws:
            return False
        accepted, rejected, pending = _source_facts(composite)
        if accepted > self._accepted:
            if self.settled and pending > 0:
                self._draws = int(status.draws)          # drawn over a texture still uploading: wait for its commit
                return False
            self.armed = False
            return True
        self._draws = int(status.draws)                  # a retained older record drew: wait for the new one
        if rejected > self._rejected:
            self.armed = False
            raise RuntimeError("the core's admission rule rejected the published frame")
        return False


# ------------------------------------------------------------------------------------------------ the capture

_CAPTURE_ROUTE: list = []


def capture_route_type() -> type:
    """The screensaver's route as a capture draws it: a captured frame is shown as it is, never faded in because the
    hidden window's framebuffer came after it (``late_first_frame_fades``). A capture waits for one snapshot rather than
    a live stream, so what a build still has to make is made in one record; but only once the core's own threads have
    compiled it (24 Dec). Asked for from the first record on, a driver new to a heavy mode compiled all of it inside
    that one hidden frame, past the frame's deadline."""
    if not _CAPTURE_ROUTE:
        from rendering.quick.visualizer.native_route import NativeVisualizerRoute

        class CaptureRoute(NativeVisualizerRoute):
            late_first_frame_fades = False
            _in_one_record = False

            def sync(self, **kwargs: Any) -> bool:
                published = super().sync(**kwargs)
                composite = self.trace_composite
                status = None if composite is None else composite.content_status()
                compiled = status is not None and status.warm_pending > 0 and status.prime_unfinished == 0
                if status is not None and compiled != self._in_one_record:   # off again for the next build's compiles
                    self._content.item.diagnostic_warm_all(compiled)
                    self._in_one_record = compiled
                return published

        _CAPTURE_ROUTE.append(CaptureRoute)
    return _CAPTURE_ROUTE[0]


def capture_stage(engine: Any, background: tuple[int, int, int], picture: str | None) -> tuple[Any, Any]:
    """The capture's scene, as ``(component, root)``: one colour, or the file ``picture`` over it."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QColor
    from PySide6.QtQml import QQmlComponent

    component = QQmlComponent(engine)
    component.setData(_SCENE_QML if picture is None else _PICTURE_SCENE_QML, QUrl())
    root = component.create()
    if root is None:
        raise RuntimeError(f"the capture's scene did not load: {component.errorString()}")
    root.setProperty("color", QColor(*background))
    if picture is not None:
        root.setProperty("picture", QUrl.fromLocalFile(picture))
        if not root.property("pictureReady"):
            raise RuntimeError(f"the picture behind the capture did not load: {picture}")
    return component, root


class NativeFrameCapture:
    """Snapshots drawn by one native route kept across captures (its held state, a mode's program, as a renderer
    instance keeps them), each read back as top-down RGBA rows."""

    def __init__(self, route_type: Callable[[Any, Any], Any] | None = None, *,
                 background: tuple[int, int, int] = (0, 0, 0), picture: str | None = None) -> None:
        self._route_type = capture_route_type() if route_type is None else route_type
        self._background = tuple(int(c) for c in background)
        self._picture = picture                  # a file drawn behind the capture, made at the frame's size
        self._host: Any = None
        self._base_ratio = 1.0                   # the ratio the host renders at between captures
        self._ratio_owned = False
        self._window: Any = None
        self._engine: Any = None
        self._root: Any = None
        self._content: Any = None
        self._route: Any = None
        self._frames = _Frames()
        self._watch = DrawWatch(settled=True)
        self._pending_begin: tuple | None = None
        self._pending_steps = 0
        self._job: tuple | None = None
        self._short: int | None = None           # after the first draw: records its kept picture still wants
        self._building = 0
        self.closed = False
        _captures.add(self)

    @property
    def route(self) -> Any:
        return self._route

    # --------------------------------------------------------------------------------------------- the scene

    def _scene(self, width: int, height: int) -> float:
        """The capture's scene in a host of at least ``width`` x ``height`` device pixels; returns the host's ratio."""
        host, dpr = _canvas_host(width, height)
        self._base_ratio = float(dpr)
        if host is not self._host or self._root is None:
            self._drop_scene()
            from PySide6.QtQml import QQmlEngine
            from PySide6.QtQuick import QQuickItem

            from rendering.quick import bootstrap

            window = hidden_window(host)
            engine = QQmlEngine()
            component, root = capture_stage(engine, self._background, self._picture)
            root.setParentItem(window.contentItem())
            root.setZ(_OVERLAY_Z)
            root.setVisible(False)
            content = QQuickItem(root)
            self._host, self._window, self._engine, self._root, self._content = host, window, engine, root, content
            self._component = component
            self._route = self._route_type(bootstrap.native_core(), content)
            self._route.prepare()
        return dpr

    def _drop_scene(self) -> None:
        """The scene's route (its composites) and items go, while the host still lives (``_close_host`` drops every
        live capture's scene before it closes the host)."""
        import shiboken6

        # Pending begins hold no render resources and must survive an idle growth by another requester.
        self._job = None
        self._restore_ratio()
        route, self._route = self._route, None
        if route is not None:
            route.close()
        root, self._root = self._root, None
        self._content = None
        if root is not None and shiboken6.isValid(root):
            root.setParentItem(None)
            root.deleteLater()
        engine, self._engine = self._engine, None
        if engine is not None:
            engine.deleteLater()
        self._host = self._window = None

    def _restore_ratio(self) -> None:
        """Restore only a ratio acquired by this capture; an idle retained scene cannot reset another job's ratio."""
        if self._ratio_owned:
            self._ratio_owned = False
            if _resident is None and self._host is not None:
                _set_host_ratio(self._host, self._base_ratio, self._base_ratio)

    # ------------------------------------------------------------------------------------------- the frames

    def begin(self, snapshot: Any, identity: Any, size: tuple[int, int], *, item_rect: tuple | None = None,
              dpr: float | None = None, authority: bool = True) -> None:
        """Start drawing ``snapshot`` (its presentation the card's) into ``size`` device pixels. ``item_rect``: the
        content host's logical rect in the frame (the whole frame when None); ``dpr``: the frame's pixel ratio (the
        host's own when it holds a resident scene). A request waits in ``step`` when another capture is
        active; the pending snapshot stays busy until it starts, ends or reaches the capture-frame bound."""
        if self.closed:
            raise RuntimeError("the capture is closed")
        global _active_capture
        # A replacement releases its own visible scene and DPR before admission of the new request.
        self._end()
        width, height = int(size[0]), int(size[1])
        try:
            host_dpr = self._scene(width, height)
        except _HostBusy:
            self._end()
            self._pending_begin = (snapshot, identity, (width, height), item_rect, dpr, authority)
            logger.info("[CAPTURE] capture deferred until the active capture finishes: %dx%d", width, height)
            return
        ratio = host_dpr if _resident is not None or dpr is None else float(dpr)
        logical = (width / ratio, height / ratio)
        x, y, w, h = item_rect if item_rect is not None else (0.0, 0.0, *logical)
        self._root.setWidth(logical[0])
        self._root.setHeight(logical[1])
        self._content.setX(float(x))
        self._content.setY(float(y))
        self._content.setWidth(float(w))
        self._content.setHeight(float(h))
        if _resident is None:
            _set_host_ratio(self._host, ratio, self._base_ratio)
            self._ratio_owned = True
        self._root.setVisible(True)
        self._job = (snapshot, identity, width, height, authority, self._route.published, False, 0)
        self._short = None
        self._building = 0
        _active_capture = weakref.ref(self)

    @property
    def busy(self) -> bool:
        return self._job is not None or self._pending_begin is not None

    def step(self) -> Any:
        """One hidden frame of the started capture: the frame's top-down RGBA rows once the record of its own frame
        drew (``DrawWatch``), else None. Raises when the route fails or the record never draws; the host's ratio is
        restored on every way out."""
        pending = self._pending_begin
        if pending is not None:
            snapshot, identity, size, item_rect, dpr, authority = pending
            self._pending_steps += 1
            if self._pending_steps > CAPTURE_FRAMES:
                self._end()
                raise RuntimeError(f"hidden host capture remained busy for {CAPTURE_FRAMES} frames")
            if _active() is not None:
                return None
            try:
                self.begin(snapshot, identity, size, item_rect=item_rect, dpr=dpr, authority=authority)
            except BaseException:
                self._end()
                raise
            if self._pending_begin is not None:
                return None
        job = self._job
        if job is None:
            raise RuntimeError("no capture started")
        snapshot, identity, width, height, authority, published, offered, frames = job
        route, named = self._route, identity
        identity = self._frames.identity(identity)
        try:
            if not offered:
                if route.published == published:
                    self._watch.arm(route)                # before the publish: the counts its draw is judged by
                    self._frames.offer(snapshot)          # offered until the route publishes it
                    route.sync(bridge=self._frames, identity=identity, presentation=snapshot.presentation,
                               authority=authority)
                offered = route.published != published
            elif self._short is None and self._watch.drew(route):
                # The records it took to draw at all marched nothing of a kept picture (the core was building).
                short = getattr(route, "records_short", 0)
                if not short:
                    return self._finish(width, height)
                self._short, self._building, frames = short + frames, 0, 0
                return None
            elif self._short == 0:
                return self._finish(width, height)
            else:
                # Published but not drawn yet: the core builds a mode's units a budget per record and records only
                # on a published packet, so the same frame is offered again until its record draws (the Studio's
                # live viewport does the same for a paused frame).
                self._frames.offer(snapshot)
                route.sync(bridge=self._frames, identity=identity, presentation=snapshot.presentation,
                           authority=authority)
                if self._short is not None:
                    self._short, frames = self._short - 1, 0
            if route.failed:
                raise NativeRouteFailed(f"the native route failed drawing {identity.mode_id}")
            frames += 1
            if route.renderer_preparation_running(identity):
                self._building += 1
            if frames - self._building > CAPTURE_FRAMES:
                raise RuntimeError(f"{identity.mode_id}: the native record did not draw within {CAPTURE_FRAMES} "
                                   f"frames")
            self._job = (snapshot, named, width, height, authority, published, offered, frames)
            self._host.frames(1)
        except BaseException:
            self._end()
            raise
        return None

    @property
    def building(self) -> bool:
        """Whether the core is still making the captured program (a driver's first compile of it)."""
        job = self._job
        return job is not None and bool(self._route.renderer_preparation_running(self._frames.identity(job[1])))

    def _finish(self, width: int, height: int) -> Any:
        import numpy

        frame = self._host.read()
        rows = numpy.frombuffer(frame.rgba, dtype=numpy.uint8).reshape(frame.height, frame.width, 4)
        if frame.y_up_in_framebuffer:
            rows = rows[::-1]
        self._end()
        return numpy.ascontiguousarray(rows[:height, :width])

    def _end(self) -> None:
        global _active_capture
        if _active() is self:
            _active_capture = None
        self._pending_begin = None
        self._pending_steps = 0
        self._job = None
        self._watch.armed = False
        if self._root is not None:
            self._root.setVisible(False)                  # a resident scene shows again at its next frame
        self._restore_ratio()

    def capture(self, snapshot: Any, identity: Any, size: tuple[int, int], **kwargs: Any) -> Any:
        """A harness's whole capture (it waits for the core's jobs between frames; never the product's)."""
        from rendering.quick import bootstrap

        self.begin(snapshot, identity, size, **kwargs)
        if self._pending_begin is not None:
            self._end()
            raise RuntimeError("hidden host is busy; finish the active capture before synchronous capture")
        deadline = time.monotonic() + CAPTURE_SECONDS
        core = bootstrap.native_core()
        while True:
            rows = self.step()
            if rows is not None:
                return rows
            core.wait_jobs_idle(2000)
            # The kept picture advances by itself: its count is the bound. A build ends by itself, made or failed.
            if self._short or self.building:
                deadline = time.monotonic() + CAPTURE_SECONDS
            if time.monotonic() > deadline:
                self._end()
                raise RuntimeError(f"{identity.mode_id}: the capture did not finish within {CAPTURE_SECONDS} s")

    def close(self) -> None:
        """The capture ends: a pending capture's ratio restored, its scene dropped, and one host frame run so the
        snapshot's native nodes (their textures and meshes) are released now, not at the next capture (as
        ``HiddenStudioSurface.retire`` does)."""
        if self.closed:
            return
        self.closed = True
        _captures.discard(self)
        host = self._host
        self._end()
        self._drop_scene()
        self._frames.close()
        if host is not None and not host.closed:
            host.frames(1)


__all__ = ["CAPTURE_FRAMES", "CaptureIdentity", "DrawWatch", "NativeFrameCapture", "capture_ratio", "claim_hidden_host",
           "hidden_window", "product_capture_extent", "release_hidden_host", "reserve_hidden_host"]
