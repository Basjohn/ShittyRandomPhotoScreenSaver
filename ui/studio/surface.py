"""Studio surfaces: the visible top-level window and the native core's hidden host.

``EditorWindowSurface`` and ``HiddenEditorSurface`` carry any Studio's QML shell (``EditorShellHost``); the
``Studio…`` ones build the Visualizer's (``qml/StudioShell.qml``) around its scene viewport. All expose the same small
signal contract to the controller:

* ``frameStarted``  - a Quick frame is starting (GUI thread); the controller evaluates.
* ``presented``     - the shell's first frame reached the screen/target.
* ``closeRequested``- the user closed the window (close button, Alt+F4, system menu).
* ``lost``          - the window was destroyed without a controller close.
* ``failed(str)``   - the scene graph reported an error.
"""
from __future__ import annotations

import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow

from core.logging.logger import get_logger
from rendering.native.composite import is_windows_framebuffer, reckoned_window_pixels, window_pixel_ratio
from rendering.quick.visualizer.frame_edge import FrameEdge
from ui.widget_screen import window_screen

logger = get_logger(__name__)

_WM_SIZE = 0x0005
QML_DIR = Path(__file__).resolve().parent / "qml"
# Studio surfaces fading out at an exit: the controller has let go of them, so they are held here until they retire.
_FADING_OUT: set[QObject] = set()


def cut_fading_out() -> None:
    """The application quits: every Studio window still fading out retires now (its fade stopped), so its queued hide,
    destruction and engine release run while the event loop still does, never at interpreter teardown."""
    for surface in tuple(_FADING_OUT):
        try:
            surface.retire()
        except Exception:
            logger.exception("[STUDIO] Retiring a fading Studio window at quit failed")
        _FADING_OUT.discard(surface)


_QUIT_HOOKED: list = []


def _cut_fading_out_at_quit() -> None:
    """Connect ``cut_fading_out`` to the application's ``aboutToQuit`` once (at the first fade-out)."""
    app = QGuiApplication.instance()
    if app is None or any(hooked is app for hooked in _QUIT_HOOKED):
        return
    app.aboutToQuit.connect(cut_fading_out)
    _QUIT_HOOKED.append(app)


def window_framebuffer_ratio(logical_size: tuple[float, float], dpr: float) -> tuple[float, float]:
    """The ratio the native route counts a window's device pixels with, per axis: its framebuffer over its logical
    size (``rendering.native.composite.window_pixel_ratio``), never the device pixel ratio itself, the framebuffer as
    Qt reckons it (``reckoned_window_pixels``): a window whose logical size times the ratio is not whole has a
    framebuffer ratio of its own: 805 logical rows at 150 % are 1208 pixels, 1208 / 805 = 1.50062 (the operator's
    Studio, 30 Nov)."""
    dpr = float(dpr) if dpr and dpr > 0.0 else 1.0
    pixels = reckoned_window_pixels(logical_size, dpr)
    return tuple(have / float(logical) if logical > 0.0 else dpr for have, logical in zip(pixels, logical_size))


def _window_ratio(window: QQuickWindow, framebuffer: tuple[int, int] | None = None) -> tuple[float, float]:
    """``window``'s framebuffer ratio per axis: from ``framebuffer`` (the native item's read of it) when that is the
    window as it is now (by the core's own rule: a read from before a resize is not), else from Qt's size."""
    dpr = float(window.effectiveDevicePixelRatio() or window.devicePixelRatio() or 1.0)
    size = (float(window.width()), float(window.height()))
    if framebuffer is not None and min(size) > 0.0 and is_windows_framebuffer(framebuffer, size, dpr):
        return window_pixel_ratio(size, framebuffer)
    return window_framebuffer_ratio(size, dpr)


def whole_pixel_frame(slot_origin: tuple[float, float], slot_size: tuple[float, float],
                      extent: tuple[float, float] | None,
                      ratio: float | tuple[float, float]) -> tuple[float, float, float, float]:
    """The scene viewport's rect in the slot (x, y, width, height): ``extent`` (the presented world's, None for the
    whole slot) letterboxed in the slot and centred, with its window position and size on whole device pixels.

    The native route draws the viewport into the window's pixels and accepts only a whole-pixel offset
    (``rendering.native.spectrum.compose_window_from_target``): a centred frame half a pixel off (a slot an odd number
    of pixels wider or taller than the frame) failed every Studio preview on both APIs ("the native route failed
    drawing"). ``slot_origin``: the slot's top-left in the window, logical; ``ratio``: the window's framebuffer ratio
    per axis (``window_framebuffer_ratio``; one number for both axes). Snapped at the device pixel ratio instead, a
    window whose logical size times it is not whole still failed: its pixels are not the ratio's."""
    width, height = float(slot_size[0]), float(slot_size[1])
    x = y = 0.0
    if extent is not None and width > 0 and height > 0 and extent[0] > 0 and extent[1] > 0:
        scale = min(width / extent[0], height / extent[1])
        w, h = extent[0] * scale, extent[1] * scale
        x, y = (width - w) / 2.0, (height - h) / 2.0
        width, height = w, h
    ratio_x, ratio_y = (ratio, ratio) if isinstance(ratio, (int, float)) else ratio
    ratio_x = float(ratio_x) if ratio_x and ratio_x > 0.0 else 1.0
    ratio_y = float(ratio_y) if ratio_y and ratio_y > 0.0 else 1.0
    snap_x = lambda v: round(v * ratio_x) / ratio_x                 # noqa: E731
    snap_y = lambda v: round(v * ratio_y) / ratio_y                 # noqa: E731
    left, top = snap_x(slot_origin[0] + x), snap_y(slot_origin[1] + y)
    width, height = max(0.0, snap_x(width)), max(0.0, snap_y(height))
    return left - slot_origin[0], top - slot_origin[1], width, height


class EditorShellHost:
    """QML engine + shell root inside one QQuickWindow: any Studio's shell (``qml``, a file of ``qml/``)."""

    qml = ""

    @classmethod
    def build(cls, *args, **kwargs):
        """The shell, or nothing of it: one that fails half built ends the engine it made (R-318)."""
        host = cls.__new__(cls)
        try:
            host.__init__(*args, **kwargs)
        except BaseException:
            host._abandon()
            raise
        return host

    def _abandon(self) -> None:
        import shiboken6
        root, engine = getattr(self, "root", None), getattr(self, "engine", None)
        if root is not None:
            EditorShellHost.retire(self)
            if shiboken6.isValid(root):
                root.setParentItem(None)
                root.deleteLater()                  # before its engine
        if engine is not None:
            self.release_engine()

    def __init__(self, window: QQuickWindow, bridge: QObject) -> None:
        from ui.studio.chrome import register_chrome_types
        register_chrome_types()
        self.window = window
        # The shell's ``studio``: set before the component loads, and held here for as long as the engine whose
        # bindings read it (see ``release_engine``). The context does not own it.
        self.bridge = bridge
        self.engine = QQmlEngine()
        self.engine.addImportPath(str(QML_DIR))
        self.engine.rootContext().setContextProperty("studio", bridge)
        self._engine_made(self.engine)
        component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(QML_DIR / self.qml)), self.engine)
        if component.status() != QQmlComponent.Status.Ready:
            errors = "; ".join(error.toString() for error in component.errors())
            raise RuntimeError(f"{self.qml} failed to load: {errors}")
        root = component.create(self.engine.rootContext())
        if not isinstance(root, QQuickItem):
            errors = "; ".join(error.toString() for error in component.errors())
            raise RuntimeError(f"{self.qml} did not create a Quick item: {errors}")
        self._component = component
        content = window.contentItem()
        root.setParent(content)
        root.setParentItem(content)
        self.root = root
        # Follow the window, not its content item: an unshown render-control window never resizes the latter.
        # Every connection this shell makes is recorded and undone in ``retire``: Qt keeps a connected Python slot
        # alive past its sender, where the garbage collector cannot see it, so a slot that reaches the shell kept the
        # whole closed session (shell, bridge, controller, edit session, surface) for the life of the process.
        links: list[tuple[QObject, str, object]] = []
        self._links = links                 # the slots below reach this list, never the shell itself

        def link(sender, signal: str, slot_function) -> None:
            getattr(sender, signal).connect(slot_function)
            links.append((sender, signal, slot_function))

        self._link = link
        self._fit = lambda *_args: (root.setWidth(window.width()), root.setHeight(window.height()))
        link(window, "widthChanged", self._fit)
        link(window, "heightChanged", self._fit)
        self._fit()

    def _engine_made(self, engine: QQmlEngine) -> None:
        """What a Studio's own shell needs in the engine before it loads."""

    def _follow_pixels(self, slot: QQuickItem, fit) -> None:
        """Call ``fit`` now, and again whenever ``slot``'s place among the window's device pixels may have changed: its
        size, the window's size or screen, or the position of the slot or any item above it (the shell's layout moves
        an ancestor after the first fit: the slot went from scene y 41 to 149 with its own y unchanged)."""
        link, window = self._link, self.window
        link(slot, "widthChanged", fit)
        link(slot, "heightChanged", fit)
        watched: set[int] = set()

        def watch_ancestors(*_args) -> None:
            import shiboken6
            item = slot
            while item is not None and shiboken6.isValid(item):
                key = shiboken6.getCppPointer(item)[0]
                if key not in watched:
                    watched.add(key)
                    link(item, "xChanged", fit)
                    link(item, "yChanged", fit)
                    link(item, "parentChanged", watch_ancestors)      # by its own name: never through the shell
                item = item.parentItem()
            fit()

        self._watch_ancestors = watch_ancestors
        link(window, "screenChanged", fit)           # a new device pixel ratio moves the pixel grid
        link(window, "widthChanged", fit)            # and so does a new size: the framebuffer's ratio
        link(window, "heightChanged", fit)           # is its pixels over its logical size
        watch_ancestors()                            # connects the chain and fits once

    def retire(self) -> None:
        """Stop presenting frames. Call ``release_engine`` after the window's deferred deletion is queued."""
        import shiboken6
        links = list(self._links)
        self._links.clear()
        for sender, signal, slot_function in links:
            if shiboken6.isValid(sender):
                getattr(sender, signal).disconnect(slot_function)

    def release_engine(self) -> None:
        """Queue the engine's destruction after the window's. The shell's ``studio`` lives until the engine is gone:
        a mode switch replaces the controller's bridge while this window and engine still wait for the event loop,
        and a bridge deleted under them re-evaluated every binding of the retiring shell with ``studio`` null. So the
        bridge becomes the engine's child: Qt destroys it after every context and binding of the engine is gone."""
        import shiboken6
        engine, bridge = self.engine, self.bridge
        self.bridge = None                  # from here the engine's lifetime alone holds it
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.setParent(engine)
        engine.deleteLater()


class StudioShellHost(EditorShellHost):
    """The Visualizer Studio's shell with its scene viewport.

    ``native_core``: the core that hosts ``window`` (N5.8): the scene is the screensaver's own native route
    (``ui.studio.native_viewport.NativeStudioViewport``, drawing ``mode_id``), the one renderer the Visualizer has. A
    window the core does not host (the degraded display) has no scene, so no Studio opens there: the host refuses it
    and the controller's open fails cleanly."""

    qml = "StudioShell.qml"

    def __init__(self, window: QQuickWindow, bridge: QObject, *, native_core: Any, mode_id: str) -> None:
        if native_core is None:
            raise RuntimeError("the Studio's scene is drawn by the native core, and this window has none (the "
                               "degraded display)")
        super().__init__(window, bridge)
        root, link = self.root, self._link
        slot = root.findChild(QQuickItem, "viewportSlot")
        if slot is None:
            raise RuntimeError("StudioShell.qml has no viewportSlot")
        from ui.studio.native_viewport import NativeStudioViewport
        viewport = NativeStudioViewport(str(mode_id), native_core, slot)
        self.native = True
        viewport.setZ(-1.0)       # QML status/overlay children of the slot draw above the scene
        def fit_viewport(*_args) -> None:
            # Letterbox the presented world extent (the live card's aspect) inside the slot, on whole device pixels.
            import shiboken6
            if not (shiboken6.isValid(slot) and shiboken6.isValid(viewport)):
                return                      # teardown: the slot's size signals outlive its items
            from PySide6.QtCore import QPointF
            origin = slot.mapToScene(QPointF(0.0, 0.0))
            x, y, width, height = whole_pixel_frame((origin.x(), origin.y()), (slot.width(), slot.height()),
                                                    viewport.fit_slot(slot.width(), slot.height()),
                                                    _window_ratio(window, viewport.framebuffer))
            viewport.place(x, y, width, height)
            slot.setProperty("frameX", x)
            slot.setProperty("frameY", y)
            slot.setProperty("frameWidth", width)
            slot.setProperty("frameHeight", height)

        self._fit_viewport = fit_viewport
        link(viewport, "extentChanged", fit_viewport)
        link(viewport, "framebufferChanged", fit_viewport)
        self._follow_pixels(slot, fit_viewport)
        self.viewport = viewport
        self.slot = slot

    def retire(self) -> None:
        self.viewport.detach()
        super().retire()


class _StudioQuickWindow(QQuickWindow):
    closeRequested = Signal()

    #: Set by the surface when an exit fades this window out: Qt 6 destroys the platform window on an accepted Close,
    #: so a native close (Alt+F4, the taskbar's or the system menu's Close) is then ignored and the fade's own
    #: retirement destroys the window. Without a fade the close is accepted, as always.
    fading_out = False

    def __init__(self) -> None:
        super().__init__()
        self._edge = FrameEdge(self.contentItem())

    def nativeEvent(self, _kind, message):  # noqa: N802 - Qt override
        """Windows has sized the window. A frame asked for before comes ahead of Qt's own word of the size in the event
        queue (in a drag there always is one, also in a paused Studio: each size asks for more than one), with the
        whole shell laid out for the size before. So that frame's edge is asked for here, and nothing more is done
        inside the message."""
        if sys.platform == "win32" and wintypes.MSG.from_address(int(message)).message == _WM_SIZE:
            self._edge.polish()
        return False, 0                     # as QuickDisplayWindow's: Qt goes on with it

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        event.accept()
        self.closeRequested.emit()
        if self.fading_out:
            event.ignore()


def material_mode(theme) -> str:
    """The Settings theme's native backdrop mode the Studio window carries: ``off`` (Normal) or its material."""
    from ui.settings_theme_spec import NATIVE_BACKDROP_MODES
    mode = str(getattr(getattr(theme, "backdrop", None), "mode", "off"))
    return mode if mode in NATIVE_BACKDROP_MODES else "off"


def initial_geometry(anchor: QRect | None) -> QRect:
    """Inherit the originating window's screen and centre; desktop-sized within its screen."""
    screen = None
    if anchor is not None and anchor.isValid():
        screen = QGuiApplication.screenAt(anchor.center())
    screen = screen or QGuiApplication.primaryScreen()
    available = screen.availableGeometry()
    width = min(int(available.width() * 0.9), max(1280, anchor.width() if anchor is not None else 0, 1500))
    height = min(int(available.height() * 0.9), max(800, int(width * 0.58)))
    centre = anchor.center() if anchor is not None and anchor.isValid() else available.center()
    rect = QRect(0, 0, width, height)
    rect.moveCenter(centre)
    rect.moveLeft(max(available.left(), min(rect.left(), available.right() - width)))
    rect.moveTop(max(available.top(), min(rect.top(), available.bottom() - height)))
    return rect


class _SwallowInput(QObject):
    """Installed on a held (outgoing) Studio window during a mode switch: its shell takes no input, so nothing in it
    acts or re-evaluates against the next mode's controller. A close still reaches the window."""

    _TYPES = frozenset({
        QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
        QEvent.Type.MouseMove, QEvent.Type.Wheel, QEvent.Type.KeyPress, QEvent.Type.KeyRelease,
        QEvent.Type.ShortcutOverride, QEvent.Type.HoverEnter, QEvent.Type.HoverMove, QEvent.Type.HoverLeave,
        QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd,
        QEvent.Type.TabletPress, QEvent.Type.TabletMove, QEvent.Type.TabletRelease, QEvent.Type.ContextMenu,
    })

    def eventFilter(self, _obj, event) -> bool:  # noqa: N802 - Qt override
        return event.type() in self._TYPES


class EditorWindowSurface(QObject):
    """The real, visible window of a Studio (production). A subclass names it and builds its shell.

    Content-ready reveal (``Docs/Reference/Visualizer_Studio.md`` section 4): ``show`` shows the window cloaked and
    without activation where DWM can cloak it (``awaits_content``); ``reveal`` uncloaks it at the second swapped frame
    after the request (so the composed picture is a frame drawn after the preview was), raises and activates it, and
    emits ``revealed``. A window that could not be cloaked was shown as before and reveals at once.

    Fades (section 4, Studio fades; the controller's ``motion``): with Fade on the shell root fades in over
    ``FADE_IN_MS`` from the reveal (``faded`` at its end) and out over ``FADE_OUT_MS`` at an exit
    (``fade_out_and_retire``); with Fade or Slide on, Windows' own show transition is off."""

    frameStarted = Signal()
    presented = Signal()
    revealed = Signal()
    faded = Signal()
    closeRequested = Signal()
    lost = Signal()
    failed = Signal(str)

    #: Swapped frames between the reveal request and the uncloak (the first may be a frame queued before the request).
    REVEAL_AFTER_SWAPS = 2
    FADE_IN_MS = 600
    FADE_OUT_MS = 150             # the exit (operator, 8 Dec: "a slightly longer fade 150ms")

    def _title(self, controller) -> str:
        """What the window is called (its taskbar and Alt+Tab name)."""
        raise NotImplementedError

    def _build_host(self, controller, core) -> EditorShellHost:
        """The shell in ``self.window``. ``core``: the native core that hosts the window, None when none does."""
        raise NotImplementedError

    def _without_core(self) -> str:
        """What a window no native core hosts means for this Studio, for the log."""
        raise NotImplementedError

    def __init__(self, controller, *, anchor: QRect | None = None, theme=None) -> None:
        super().__init__()
        from rendering.quick import bootstrap

        bootstrap.start_app_backend()               # Settings by itself has none until here; a saver's runs already
        window = _StudioQuickWindow()
        window.setTitle(self._title(controller) or "Studio")
        # The QML titlebar's icon is artwork, not the native HWND/taskbar icon: this standalone window carries the
        # application icon from its one owner (ui/app_icon.py).
        from ui.app_icon import apply_application_icon
        if not apply_application_icon(window):
            logger.warning("[STUDIO] No application icon: the taskbar shows the default icon")
        # Settings' chrome: frameless, with the shell's custom title bar and forged rounded edge. Under a Glass or
        # Acrylic Settings theme the window carries the same native material as Settings (an alpha surface the
        # theme's translucent roles let it through); Normal stays an opaque window with no backdrop at all.
        from ui.settings_theme_runtime import get_active_settings_theme
        self.theme = theme or get_active_settings_theme()
        self.material = material_mode(self.theme)
        window.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        # A live Settings notification can enable a material later on this same
        # native window. Reserve alpha before creation; Normal still paints opaque.
        surface_format = window.requestedFormat()
        surface_format.setAlphaBufferSize(8)
        window.setFormat(surface_format)
        if self.material != "off":
            window.setColor(Qt.GlobalColor.transparent)
        else:
            window.setColor(Qt.GlobalColor.black)
        self.backdrop_applied = False
        self._applied_backdrop_request = None
        self.maximized = False
        self._normal_geometry: QRect | None = None
        # Settings may be in a modal exec(); the Studio must not be blocked by it, and it is the sole
        # authoring surface while open.
        window.setModality(Qt.WindowModality.ApplicationModal)
        # Under a live Settings session the Studio is owned by the same display window as Settings (not by Settings,
        # which it conceals), so it stays above the displays and hides with them; empty outside a session.
        from ui.settings_owner import own_window
        own_window(window)
        window.setMinimumSize(QSize(960, 600))
        # Closing must not stall the Settings window it returns to: with non-persistent graphics the
        # scene graph, the Studio's GL resources and its context are released inside hide(), i.e.
        # before Settings is revealed, instead of in a later deferred window destruction that would
        # block the Settings event loop right after it reappears.
        window.setPersistentSceneGraph(False)
        window.setPersistentGraphics(False)
        self.window = window
        self._anchor = anchor
        self._presented = False
        self._retired = False
        self.awaits_content = False        # shown cloaked: the controller reveals it once its preview has drawn
        self._cloaked = False
        self._reveal_swaps = 0             # swapped frames still to wait before the uncloak (0: no reveal pending)
        self._placement: tuple[QRect, bool, QRect | None] | None = None
        self._input_swallower: _SwallowInput | None = None
        motion = getattr(controller, "motion", None)
        self.fades = bool(getattr(motion, "fade", False))
        self._motion_on = self.fades or bool(getattr(motion, "slide", False))
        self.fading_in = False
        self._fade_prepared = False          # the root is at opacity 0 for a fade-in not yet started
        self._fade = None                    # the running opacity animation (owned here, stopped at retirement)
        # The window is handed to the native core before its first show (N5.8), as every product window: what the core
        # draws in it is then drawn by the screensaver's own route. A window the core refuses (or a process without a
        # core: the degraded display) has none of that.
        self._controller_title = self._title(controller)
        hosted = bootstrap.host_or_quit_quick_window(window, reason="studio_window", degraded=self._without_core())
        loaded = bootstrap.native_core()
        core = loaded if hosted is not None else None
        if loaded is None:                     # a window the core refused was logged by the host, naming ``degraded``
            logger.error("[STUDIO] Degraded display (no native core for this window): %s", self._without_core())
        try:
            self.host = self._build_host(controller, core)
        except BaseException:
            window.deleteLater()
            self.deleteLater()
            raise
        self.viewport = getattr(self.host, "viewport", None)
        window.afterAnimating.connect(self.frameStarted.emit)
        window.frameSwapped.connect(self._on_swapped, Qt.ConnectionType.QueuedConnection)
        window.closeRequested.connect(self.closeRequested.emit)
        window.sceneGraphError.connect(self._on_scene_graph_error)
        window.destroyed.connect(self._on_destroyed)

    def inherit_placement(self, previous) -> None:
        """Open where ``previous`` (the Studio window a mode switch replaces) is: its geometry and maximised state."""
        window = getattr(previous, "window", None)
        if window is None:
            return
        try:
            self._placement = (QRect(window.geometry()), bool(getattr(previous, "maximized", False)),
                               QRect(previous._normal_geometry) if getattr(previous, "_normal_geometry", None) else None)
        except RuntimeError:
            self._placement = None          # its native window is already gone: open at the anchor

    def show(self) -> None:
        window = self.window
        if self._placement is not None:
            geometry, self.maximized, self._normal_geometry = self._placement
            window.setGeometry(geometry)
        else:
            window.setGeometry(initial_geometry(self._anchor))
        from core import platform_paths
        if platform_paths.IS_WINDOWS:
            from core.windows.dwm_cloak import disable_transitions, set_cloaked
            self._round_corners()
            if self._motion_on and not disable_transitions(int(window.winId())):
                logger.info("[STUDIO] Windows' show transition could not be turned off for the Studio window")
            # Shown without activation: Settings keeps its look until the reveal (Qt reads this property at the show).
            window.setProperty("_q_showWithoutActivating", True)
            self._cloaked = set_cloaked(int(window.winId()), True)
            if not self._cloaked:
                window.setProperty("_q_showWithoutActivating", False)
                logger.info("[STUDIO] The window could not be cloaked: it is shown at its first frame")
        self.awaits_content = self._cloaked
        if self.fades and not self._cloaked:
            self._prepare_fade_in()          # shown at once: it fades in from its first frame
        window.show()
        from ui.app_icon import native_window_has_icon
        if native_window_has_icon(window) is False:
            logger.warning("[STUDIO] The native window has no icon: the taskbar shows the default icon")
        self.apply_backdrop()
        if not self._cloaked:
            window.requestActivate()

    def reveal(self, *, force: bool = False) -> None:
        """Put the window on screen: at once when it is not cloaked, else at the second frame swapped after this
        request. ``force`` (the controller's bound and ceiling) uncloaks now, without waiting for any swap."""
        if self._retired:
            return
        if not self._cloaked:
            if self._fade_prepared:
                self._start_fade_in()
            self.revealed.emit()
            return
        if force:
            # The swaps did not come: shown as it is, at full opacity, without a fade (late, never invisible).
            self._reveal_swaps = 0
            self._cancel_fade_in()
            self._uncloak()
            return
        if self.fades and self._reveal_swaps == 0:
            self._prepare_fade_in()          # the frames swapped before the uncloak are at opacity 0
        if self._reveal_swaps == 0:
            self._reveal_swaps = self.REVEAL_AFTER_SWAPS
        self.window.update()

    # ------------------------------------------------------------------ fades (section 4, Studio fades)
    def _restore_colour(self) -> None:
        self.window.setColor(Qt.GlobalColor.transparent if self.material != "off" else Qt.GlobalColor.black)

    def _prepare_fade_in(self) -> None:
        self.host.root.setOpacity(0.0)
        self.window.setColor(Qt.GlobalColor.transparent)     # under Normal too: the fade shows what lies beneath
        self._fade_prepared = True

    def _cancel_fade_in(self) -> None:
        if self._fade_prepared:
            self._fade_prepared = False
            self.host.root.setOpacity(1.0)
            self._restore_colour()

    def _animate_opacity(self, to: float, duration_ms: int, finished) -> None:
        from PySide6.QtCore import QEasingCurve, QPropertyAnimation
        if self._fade is not None:
            self._fade.stop()
        animation = QPropertyAnimation(self.host.root, b"opacity", self)
        animation.setStartValue(float(self.host.root.opacity()))
        animation.setEndValue(float(to))
        animation.setDuration(int(duration_ms))
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(finished)
        self._fade = animation
        animation.start()

    def _start_fade_in(self) -> None:
        self._fade_prepared = False
        self.fading_in = True
        self._animate_opacity(1.0, self.FADE_IN_MS, self._on_faded_in)

    def _on_faded_in(self) -> None:
        if self._retired or not self.fading_in:
            return
        self.fading_in = False
        self._fade = None
        self._restore_colour()
        self.faded.emit()

    def fade_out_and_retire(self) -> None:
        """An exit with Fade on: no input, the shell fades out over ``FADE_OUT_MS``, then the window retires (its
        queued hide and destruction). A window not on screen, or without Fade, retires at once."""
        if self._retired:
            return
        if not self.fades or self._cloaked or not self.window.isVisible():
            self.retire()
            return
        self.hold()
        self.fading_in = False
        self._fade_prepared = False
        self.window.fading_out = True           # a native close arriving now is ignored (the retirement destroys)
        self.window.setColor(Qt.GlobalColor.transparent)
        _FADING_OUT.add(self)
        _cut_fading_out_at_quit()
        self._animate_opacity(0.0, self.FADE_OUT_MS, self.retire)

    def _uncloak(self) -> None:
        from core.windows.dwm_cloak import set_cloaked
        window = self.window
        if not set_cloaked(int(window.winId()), False):
            # Never leave an invisible modal window: the failure path retires it and reveals Settings.
            logger.warning("[STUDIO] DWM refused to uncloak the Studio window: it is closed")
            self.failed.emit("the Studio window could not be uncloaked")
            return
        self._cloaked = False
        window.setProperty("_q_showWithoutActivating", False)
        window.raise_()
        window.requestActivate()
        if self._fade_prepared:
            self._start_fade_in()
        self.revealed.emit()

    def hold(self) -> None:
        """A mode switch keeps this window on screen until the next one is revealed: it takes no input meanwhile."""
        if self._retired or self._input_swallower is not None:
            return
        self._input_swallower = _SwallowInput(self.window)
        self.window.installEventFilter(self._input_swallower)

    def apply_backdrop(self) -> bool:
        """Apply a changed semantic material request through the existing native owner."""
        request = self.theme.native_backdrop_request()
        if request == self._applied_backdrop_request:
            return self.backdrop_applied
        if self.material == "off" and self._applied_backdrop_request is None:
            return False
        from core import platform_paths
        if not platform_paths.IS_WINDOWS:
            return False
        try:
            from core.windows.dwm_blur import apply_backdrop
            applied = bool(apply_backdrop(int(self.window.winId()), *request))
            # apply_backdrop reports whether a material is ON; a completed Off
            # request deliberately returns False after disabling AccentPolicy.
            if applied or self.material == "off":
                self._applied_backdrop_request = request
            self.backdrop_applied = applied and self.material != "off"
        except Exception:
            logger.debug("[STUDIO] Native backdrop not available", exc_info=True)
        return self.backdrop_applied

    def apply_settings_theme(self, theme) -> None:
        """Reconcile chrome and native tint at the existing theme notification edge."""
        self.theme = theme
        self.material = material_mode(theme)
        self.window.setColor(Qt.GlobalColor.transparent if self.material != "off" else Qt.GlobalColor.black)
        if self.window.isVisible() or self._applied_backdrop_request is not None:
            self.apply_backdrop()

    # Window chrome (the shell's title bar and edges) ---------------------------------
    def start_move(self) -> None:
        """Title bar drag: the system move (Windows snap and Aero snap). From maximised, restore under the pointer
        first, as Settings does."""
        if self.maximized:
            from PySide6.QtGui import QCursor
            cursor = QCursor.pos()
            ratio = 0.5
            if self.window.width() > 0:
                ratio = max(0.05, min(0.95, (cursor.x() - self.window.x()) / self.window.width()))
            self.toggle_maximize()
            self.window.setPosition(int(cursor.x() - self.window.width() * ratio), int(cursor.y() - 20))
        self.window.startSystemMove()

    def start_resize(self, edges: int) -> None:
        if not self.maximized:
            self.window.startSystemResize(Qt.Edge(int(edges)))

    def _round_corners(self) -> None:
        """Windows 11 rounds the window itself, square while maximised: only it can clip the blur behind it."""
        from core.windows.dwm_corners import round_window
        round_window(int(self.window.winId()), not self.maximized)

    def toggle_maximize(self) -> None:
        """Maximise to the screen's work area, or restore (manual, as Settings: a frameless window)."""
        if self.maximized:
            self.maximized = False
            self._round_corners()
            if self._normal_geometry is not None:
                self.window.setGeometry(self._normal_geometry)
            return
        self._normal_geometry = self.window.geometry()
        # Never self.window.screen(): the Studio window would own the shared wrapper and kill it at its close (R-278).
        screen = window_screen(self.window) or QGuiApplication.primaryScreen()
        self.maximized = True
        self._round_corners()
        self.window.setGeometry(screen.availableGeometry())

    def minimize(self) -> None:
        self.window.showMinimized()

    def raise_(self) -> None:
        if self._cloaked:
            return                  # not on screen yet: activating it would only take Settings' activation away
        self.window.raise_()
        self.window.requestActivate()

    def covering_window(self):
        """The Studio's top-level window while it is on screen, else None. At an exit Settings is revealed beneath it
        and comes forward once it is gone (``WindowPresence.reveal``)."""
        window = self.window
        return window if not self._retired and not self._cloaked and window.isVisible() else None

    def request_frame(self) -> None:
        if not self._retired:
            self.window.update()

    def _on_swapped(self) -> None:
        if self._retired:
            return
        armed = self._reveal_swaps > 0           # a reveal requested inside ``presented`` counts from the next swap
        if not self._presented:
            self._presented = True
            self.presented.emit()
        if armed and self._reveal_swaps > 0 and not self._retired:
            self._reveal_swaps -= 1
            if self._reveal_swaps == 0:
                self._uncloak()
            else:
                self.window.update()

    def _on_scene_graph_error(self, _error, message: str) -> None:
        if not self._retired:
            self.failed.emit(f"Scene graph error: {message}")

    def _on_destroyed(self, *_args) -> None:
        if not self._retired:
            self._retired = True
            self._stop_fade()                   # lost mid-fade: no finished will come
            self.lost.emit()                    # Settings is back before anything here can fail
            try:
                self.host.retire()              # the items went with the window; the route's stream and edges did not
            except Exception:
                logger.exception("[STUDIO] Retiring the shell of a lost window failed")
            self.host.release_engine()          # the shell went with its window; its engine is Python's
            self.deleteLater()

    def _stop_fade(self) -> None:
        self.fading_in = False
        fade, self._fade = self._fade, None
        if fade is not None:
            fade.stop()
        _FADING_OUT.discard(self)

    def retire(self) -> None:
        """Hide, then destroy: Quick invalidates the scene graph on its render thread (GL released there)."""
        if self._retired:
            return
        self._retired = True
        self._reveal_swaps = 0                  # a cloaked window is hidden and destroyed cloaked: never seen
        self._stop_fade()
        window = self.window
        for signal, slot in ((window.afterAnimating, self.frameStarted.emit),
                             (window.closeRequested, self.closeRequested.emit),
                             (window.destroyed, self._on_destroyed)):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        import time
        from PySide6.QtCore import QMetaObject
        self.host.retire()
        # Never ``window.hide()`` from Python: PySide holds the GIL through that call, and Qt's threaded
        # render loop waits inside it for the render thread, which must run this viewport's Python (the render
        # node's release, ``sceneGraphInvalidated``) to invalidate the scene graph: a deadlock that froze the
        # app with Settings still concealed. The event loop runs the hide and the destruction in C++ with the
        # GIL released (Settings is already revealed by then).
        QMetaObject.invokeMethod(window, "hide", Qt.ConnectionType.QueuedConnection)
        window.destroyed.connect(lambda *_a, t=time.perf_counter(): logger.info(
            "[STUDIO] window destroyed %.1f ms after retirement", (time.perf_counter() - t) * 1000.0))
        window.deleteLater()
        self.host.release_engine()
        self.deleteLater()                      # after its window and its engine
        logger.info("[STUDIO] window hide and destruction queued to the event loop")


class StudioWindowSurface(EditorWindowSurface):
    """The Visualizer Studio's window: its scene is drawn by the native core alone, so without one it does not open
    (``StudioShellHost``)."""

    def _title(self, controller) -> str:
        return controller.adapter.title or controller.adapter.mode_id

    def _without_core(self) -> str:
        return (f"the {self._controller_title} Studio does not open: it has no scene there, its scene is drawn by the "
                "native core alone")

    def _build_host(self, controller, core) -> EditorShellHost:
        return StudioShellHost.build(self.window, controller.bridge, native_core=core, mode_id=controller.adapter.mode_id)


class HiddenEditorSurface(QObject):
    """The same shell in the native core's hidden host (N5.8), its scene drawn by the screensaver's own route as the
    visible window's is: tests, evidence and the capture tools. Nothing is ever shown; frames render only when
    :meth:`pump` is called. The hidden host is the process's one, held at this size while the surface lives
    (``native_capture.claim_hidden_host``); the process needs the Quick graphics bootstrap before its application
    (``tools.native_transition_capture.ensure_application``)."""

    frameStarted = Signal()
    presented = Signal()
    revealed = Signal()
    closeRequested = Signal()
    lost = Signal()
    failed = Signal(str)

    def _build_host(self, controller, core) -> EditorShellHost:
        raise NotImplementedError

    def __init__(self, controller, *, size: tuple[int, int] = (1600, 900), dpr: float = 1.0,
                 present_on_show: bool = True, transparent: bool = False, await_content: bool = False) -> None:
        """``await_content``: the controller reveals this surface once its preview has drawn, as the production
        window's (``StudioWindowSurface.awaits_content``); default False, revealed at its first frame (nothing of the
        hidden host is ever on screen)."""
        super().__init__()
        self.awaits_content = bool(await_content)
        from rendering.quick import bootstrap
        from rendering.quick.visualizer.native_capture import claim_hidden_host, hidden_window, release_hidden_host

        self.size = size
        self.dpr = float(dpr)
        self.pixel_size = (round(size[0] * self.dpr), round(size[1] * self.dpr))
        # The host's window belongs to the native core: PySide's one wrapper for it is tied to whichever item last
        # handed it out (``item.window()``), and goes when that item's wrapper is collected. A previous surface's
        # items are collected here first, so the wrapper taken next outlives this shell's construction.
        import gc
        gc.collect()
        self.native_host = claim_hidden_host(self, *self.pixel_size, dpr=self.dpr)
        try:
            self.window = hidden_window(self.native_host)
            self.window.setColor(Qt.GlobalColor.transparent if transparent else Qt.GlobalColor.black)
            self.host = self._build_host(controller, bootstrap.native_core())
        except BaseException:
            release_hidden_host(self)          # a surface that never built holds no claim on the process's one host
            self.deleteLater()
            raise
        self.viewport = getattr(self.host, "viewport", None)
        self._presented = False
        self._retired = False
        self._present_on_show = present_on_show
        self.frame_requests = 0

    def show(self) -> None:
        if self._present_on_show:
            self.pump()

    def raise_(self) -> None:
        return None

    def reveal(self, *, force: bool = False) -> None:
        """Nothing to put on screen: revealed at once (``force`` changes nothing)."""
        if not self._retired:
            self.revealed.emit()

    def inherit_placement(self, _previous) -> None:
        return None

    def covering_window(self):
        """Nothing of this surface is ever on screen."""
        return None

    @property
    def retired(self) -> bool:
        return self._retired

    def request_frame(self) -> None:
        if not self._retired:
            self.frame_requests += 1

    def pump(self, frames: int = 1) -> None:
        app = QGuiApplication.instance()
        for _ in range(frames):
            if self._retired:
                return
            app.processEvents()
            self.frame_requests = 0
            self.frameStarted.emit()
            self.native_host.frames(1)
            app.processEvents()
            if not self._presented:
                self._presented = True
                self.presented.emit()

    def grab(self):
        """The current frame (one more rendered) as a top-down RGBA numpy array."""
        import numpy
        frame = self.native_host.read()
        rows = numpy.frombuffer(frame.rgba, dtype=numpy.uint8).reshape(frame.height, frame.width, 4)
        return (rows[::-1] if frame.y_up_in_framebuffer else rows).copy()

    def retire(self) -> None:
        if self._retired:
            return
        self._retired = True
        import shiboken6
        from rendering.quick.visualizer.native_capture import release_hidden_host
        self.host.retire()
        root = self.host.root
        if shiboken6.isValid(root):
            root.setParentItem(None)            # out of the window: its nodes go at the host's next sync
            root.deleteLater()
        self.host.release_engine()
        # The root and engine go when the event loop runs, as the production window's do (``release_engine``), never
        # forced here: an exit is a QML call into this engine (Escape, the close button), and a destruction sent from
        # inside it freed the engine under the QML call still running, which then wrote into it (20 Dec, glibc's
        # heap aborts on Linux; valgrind: QObjectMethod::callInternal writing to a freed QJSEnginePrivate).
        if not self.native_host.closed:
            self.native_host.frames(1)          # the native items' nodes go at the host's next sync
        release_hidden_host(self)
        self.deleteLater()


class HiddenStudioSurface(HiddenEditorSurface):
    """The Visualizer Studio's shell and scene in the hidden host."""

    def _build_host(self, controller, core) -> EditorShellHost:
        return StudioShellHost.build(self.window, controller.bridge, native_core=core, mode_id=controller.adapter.mode_id)


__all__ = ["EditorShellHost", "EditorWindowSurface", "HiddenEditorSurface", "HiddenStudioSurface", "StudioShellHost",
           "StudioWindowSurface", "initial_geometry", "material_mode"]
