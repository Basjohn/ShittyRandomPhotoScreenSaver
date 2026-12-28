"""Standalone top-level window owner for one physical Qt Quick display."""

from __future__ import annotations

from collections.abc import Callable
import logging
import sys
from typing import Any

from PySide6.QtCore import QEvent, QMetaObject, QObject, QPointF, QRect, QRectF, Signal, SIGNAL, Slot, Qt
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent, QPointingDevice, QScreen
from PySide6.QtQuick import QQuickWindow

from core.diagnostics.experiment_flags import overscan_disabled
from core.screen_labels import screen_labels

from .bootstrap import (
    active_quick_backend,
    host_or_quit_quick_window,
    host_quick_window,
    validate_or_quit_current_opengl_context,
)
from .state import (
    QuickDisplayBindingLoss,
    QuickDisplayIdentity,
    QuickWindowPolicy,
    capture_display_identity,
)
from .cursor_controller import QuickCursorController
from .device_geometry import Rect, compat_native_rect, visible_rect_in_window
from .input_controller import QuickInputController


logger = logging.getLogger(__name__)


def display_native_rect(monitor: Rect, virtual: Rect, dpr: float) -> Rect:
    """Where a display's window goes, in device pixels: the R-63 rect, or the monitor itself under ``--no-overscan``."""
    return monitor if overscan_disabled() else compat_native_rect(monitor, virtual, dpr)


class QuickDisplayWindow(QQuickWindow):
    """QWindow-only owner for a selected display's single accelerated surface."""

    display_identity_changed = Signal(object)
    binding_lost = Signal(object)
    close_queued = Signal()
    orbit_cleanup_completed = Signal()
    # The window's on-desktop rectangle (for the R-63 window, exactly its
    # monitor) in logical coordinates; the scene root is laid out on it.
    scene_rect_changed = Signal(object)

    _SCREEN_SIGNAL_NAMES = (
        "geometryChanged",
        "availableGeometryChanged",
        "logicalDotsPerInchChanged",
        "physicalDotsPerInchChanged",
        "refreshRateChanged",
    )

    def __init__(
        self,
        *,
        screen_index: int,
        runtime_generation: int | None,
        screen: QScreen,
        policy: QuickWindowPolicy,
    ) -> None:
        super().__init__()
        if screen is None:
            raise ValueError("QuickDisplayWindow requires an exact QScreen")

        self._screen_index = int(screen_index)
        if self._screen_index < 0:
            raise ValueError("screen_index must be non-negative")
        self._runtime_generation = (
            None if runtime_generation is None else int(runtime_generation)
        )
        self._policy = policy
        self._bound_screen: QScreen | None = None
        # The screen Qt has this window on: its own setScreen, then each ``screenChanged`` (a signal's argument is
        # never parented). Never ``self.screen()``: PySide parents the one shared wrapper to this window, and its
        # deletion would kill it for the next generation's windows, which bind the same wrapper (R-278).
        self._qt_screen: QScreen | None = None
        self._display_identity: QuickDisplayIdentity | None = None
        self._binding_loss: QuickDisplayBindingLoss | None = None
        self._input_controller: QuickInputController | None = None
        self._cursor_controller: QuickCursorController | None = None
        self._semantic_double_click_hit_test: Callable[[QPointF], bool] | None = None
        self._semantic_middle_click_hit_test: Callable[[QPointF], bool] | None = None
        self._paused_shield = False         # the saver is paused: nothing passes through PAUSED (set_paused_shield)
        self._shield_scene: Callable[[], None] | None = None    # keeps the event at hand from the scene
        self._custom_layout_input_blocked = False
        self._plain_orbit_target = None
        self._plain_orbit_grabber_blocks = None
        self._plain_orbit_pending = None
        self._plain_orbit_press_device = None
        self._plain_orbit_capture = None
        self._plain_orbit_card = None
        self._plain_orbit_releasing = False
        self._plain_orbit_acquiring = False
        self._plain_orbit_acquire_cancel = None
        self._pointer_handover_pending = False
        # The held gesture's kind (plan 1B.13): 'orbit' (held left) or 'pan' (held right over a pan-capable card).
        # One pending -> capture machine, one capture owner, one cursor fade, one cancel for both.
        self._plain_orbit_kind = 'orbit'
        self._framed_scene_filter_installed = False
        self._desired_visible = False
        self._close_queued = False
        # Set on the first real show: only a window that was on screen can have given Windows a cursor.
        self._native_window_shown = False
        self._scene_rect: QRectF | None = None
        # Logical rects this window's own R-63 placement produced. The native
        # device-pixel correction applies only while the window still has one
        # of them; a window placed by anything else is left alone.
        self._compat_logical_rects: set[tuple[int, int, int, int]] = set()

        generation_label = (
            "none" if self._runtime_generation is None else str(self._runtime_generation)
        )
        self.setObjectName(
            f"srpss-quick-display-{self._screen_index}-generation-{generation_label}"
        )
        self.setColor(QColor("#000000"))
        self.setPersistentGraphics(False)
        self.setPersistentSceneGraph(False)
        self.setFlags(policy.flags())
        if policy.blank_cursor:
            self.setCursor(Qt.CursorShape.BlankCursor)

        # Screen selection is deliberately complete before the first show.
        self.setScreen(screen)
        self._qt_screen = screen
        self._bind_screen(screen, apply_geometry=False)
        self.screenChanged.connect(self._on_window_screen_changed)
        self.visibleChanged.connect(self._on_window_visibility_changed)
        self.activeChanged.connect(self._cancel_orbit_on_deactivation)
        if sys.platform == "linux":
            # Linux Vulkan admission creates the platform window immediately.
            # Give that creation the selected monitor's geometry, rather than
            # the default origin on another monitor. Keep displacement fencing
            # active throughout; a real screen change still retires this binding.
            self._apply_screen_geometry(screen)
        if active_quick_backend().api == "vulkan":
            # The rehearsal path (D10): the native core's device, given to the
            # window before its first show (D6); a failure quits, as the OpenGL
            # validation below does, and the next start runs on OpenGL.
            host_or_quit_quick_window(
                self,
                reason=(
                    f"quick-display-screen-{self._screen_index}-"
                    f"generation-{generation_label}"
                ),
            )
        else:
            # N5.2h: OpenGL windows are hosted too (the background layer's frame
            # driver); a failure leaves the degraded display, never a quit.
            host_quick_window(self)
            # This is the first actual context boundary even when the retained
            # background has no image/node yet. Direct delivery keeps the scene
            # graph context current for the one startup validation query.
            self.sceneGraphInitialized.connect(
                self._validate_scene_graph_opengl,
                Qt.ConnectionType.DirectConnection,
            )
        # Geometry edges are rare (show, screen changes, resume); each re-derives
        # whether the scene sits on the monitor or fills the window.
        for changed in (self.xChanged, self.yChanged, self.widthChanged, self.heightChanged):
            changed.connect(self._refresh_scene_rect)
        # A filter returns to C++ before normal window/render event delivery.
        # Overriding event() and forwarding to QQuickWindow can hold the GIL
        # across its blocking scene-graph startup synchronization.
        self.installEventFilter(self)

    @property
    def screen_index(self) -> int:
        return self._screen_index

    @property
    def runtime_generation(self) -> int | None:
        return self._runtime_generation

    @property
    def policy(self) -> QuickWindowPolicy:
        return self._policy

    def set_settings_session_lowered(self, lowered: bool) -> bool:
        """While a live Settings session is open, a window its stays-on-top hint keeps on top leaves the topmost band,
        and returns at the close (R-279, ``core.windows.window_band``): Settings and the windows it opens in other
        programs come over it. Native only (the Qt hint stays, nothing is re-created, moved or activated); a window
        without the hint (its home band is the normal one, the return never raises it) or another platform changes
        nothing. The open lowers a visible window only; the close returns exactly the windows the open lowered, hidden
        since or not (Qt's show never restores the band: 8 Dec audit). True when the window is in its new band."""
        if not self.flags() & Qt.WindowType.WindowStaysOnTopHint:
            return False
        if lowered and not self.isVisible():
            return False
        if not lowered and not getattr(self, "_settings_session_band_lowered", False):
            return False
        from core.windows.window_band import set_topmost

        moved = set_topmost(int(self.winId()), not lowered)
        if moved:                                       # a return that failed is still owed
            self._settings_session_band_lowered = lowered
        return moved

    @property
    def display_identity(self) -> QuickDisplayIdentity:
        identity = self._display_identity
        if identity is None:
            raise RuntimeError("Quick display identity is unavailable")
        return identity

    @property
    def binding_loss(self) -> QuickDisplayBindingLoss | None:
        return self._binding_loss

    @property
    def desired_visible(self) -> bool:
        """Return whether product state currently wants this window visible."""

        return bool(self._desired_visible)

    def bind_input_controller(self, controller: QuickInputController) -> None:
        """Bind the exact generation-scoped event owner before first show."""

        if self._input_controller is not None:
            raise RuntimeError("Quick display input controller is already bound")
        if (
            controller.screen_index != self._screen_index
            or controller.runtime_generation != self._runtime_generation
        ):
            raise ValueError("Quick input identity does not match its display window")
        self._input_controller = controller
        controller.scene_transform_admission_changed.connect(self._refresh_framed_scene_input_filter)
        controller.plain_orbit_cancel_requested.connect(self.cancel_plain_orbit)
        controller.input_state_changed.connect(self._cancel_orbit_on_input_state)
        self._refresh_framed_scene_input_filter()

    def _validate_scene_graph_opengl(self) -> None:
        """Enforce the one graphics contract at actual scene-graph startup."""

        generation_label = (
            "none"
            if self._runtime_generation is None
            else str(self._runtime_generation)
        )
        validate_or_quit_current_opengl_context(
            reason=(
                f"quick-display-scene-graph-screen-{self._screen_index}-"
                f"generation-{generation_label}"
            )
        )

    def bind_cursor_controller(self, controller: QuickCursorController) -> None:
        """Bind the native cursor owner; it never participates in scene geometry."""

        if self._cursor_controller is not None:
            raise RuntimeError("Quick display cursor controller is already bound")
        self._cursor_controller = controller

    def set_paused_shield(self, up: bool) -> None:
        """While the saver is paused this window's own gestures stand down (a link's middle click, the camera's drag and
        pan, the Alt gestures, the click glow, the double click's next image) and Qt Quick alone has the event: its
        stacking order gives it to the context menu, the corner glyphs, PAUSED or the shield under it
        (``DisplayScene.qml`` ``pausedShield``). A plain right click still opens the context menu."""
        self._paused_shield = bool(up)

    def _paused_shield_takes(self) -> bool:
        """The shield is up and a click would reach the scene: one that exits the saver is never taken."""
        controller = self._input_controller
        return self._paused_shield and controller is not None and controller.clicks_reach_scene()

    def bind_semantic_double_click_hit_test(
        self,
        hit_test: Callable[[QPointF], bool] | None,
    ) -> None:
        self._semantic_double_click_hit_test = hit_test

    def bind_semantic_middle_click_hit_test(
        self,
        hit_test: Callable[[QPointF], bool] | None,
    ) -> None:
        self._semantic_middle_click_hit_test = hit_test

    def bind_taken_input_shield(self, shield_scene: Callable[[], None] | None) -> None:
        """``shield_scene()`` makes the scene drop the press or wheel this window is handling (``takenInputShield``)."""
        self._shield_scene = shield_scene

    def set_custom_layout_input_blocked(self, blocked: bool) -> None:
        """Let CUSTOM Edit own pointer delivery without runtime semantic leakage.

        The window still forwards pointer events to QQuickWindow/QML so the
        editor overlay can drag/resize normally. While blocked, native runtime
        semantics (next-image double click, visualizer middle click, exit
        gestures) are deliberately bypassed. Right-click remains routed to the
        editor/global context-menu authority rather than leaking into family QML.
        """

        if blocked:
            self._finish_pointer_handover()
            if self.orbit_cleanup_pending:
                raise RuntimeError('cannot enter Custom Layout while native orbit cleanup is pending')
        self._custom_layout_input_blocked = bool(blocked)
        self._refresh_framed_scene_input_filter()

    def bind_plain_orbit_target(self, target, *, grabber_blocks=None) -> None:
        """Retained scene supplies actual card ownership, not a second hit map."""
        self.cancel_plain_orbit()
        self._plain_orbit_target = target
        self._plain_orbit_grabber_blocks = grabber_blocks

    def watch_plain_orbit_card(self, card) -> None:
        for name in ('visibleChanged', 'enabledChanged', 'xChanged', 'yChanged', 'widthChanged', 'heightChanged'):
            getattr(card, name).connect(self._cancel_plain_orbit_card)
        card.destroyed.connect(self._cancel_plain_orbit_card)
        # QML-declared property notification is not a Python attribute on every
        # PySide-created root; use its real Qt signal, once at root creation.
        self.connect(card, SIGNAL('cardShellEnabledChanged()'), self._cancel_plain_orbit_card)
        self.connect(card, SIGNAL('presentationActiveChanged()'), self._cancel_plain_orbit_card)

    def _cancel_plain_orbit_card(self, *_args) -> None:
        if self._plain_orbit_pending is None and self._plain_orbit_capture is None:
            return
        card = self.sender()
        if self._plain_orbit_card is card or (self._plain_orbit_pending is not None
                                            and self._plain_orbit_pending[1] is card):
            self.cancel_plain_orbit()

    def _cancel_orbit_on_input_state(self, _state) -> None:
        if not self._input_controller.plain_orbit_admitted:
            self.cancel_plain_orbit()

    def _cancel_orbit_on_deactivation(self) -> None:
        if not self.isActive():
            self._finish_pointer_handover()

    def _finish_pointer_handover(self, *reason) -> None:
        busy = self._plain_orbit_releasing or self._plain_orbit_acquiring
        if busy and reason != ('UngrabMouse',):
            self._pointer_handover_pending = True
        self.cancel_plain_orbit(*reason)
        if not busy and self._input_controller is not None:
            self._input_controller.finish_pointer_gestures()

    def _flush_pointer_handover(self) -> None:
        if self._pointer_handover_pending and not (self._plain_orbit_acquiring or self._plain_orbit_releasing):
            self._pointer_handover_pending = False
            if self._input_controller is not None:
                self._input_controller.finish_pointer_gestures()

    def cancel_plain_orbit(self, *_args) -> None:
        """One idempotent unwind for pending press, native resources and orbit."""
        if self._plain_orbit_pending is not None or self._plain_orbit_card is not None or self._plain_orbit_acquiring:
            logger.debug('[ORBIT_CAPTURE] Cancel reason=%r acquiring=%s', _args, self._plain_orbit_acquiring)
        if self._plain_orbit_acquiring:
            # Native calls can synchronously deliver cancellation. Let their
            # atomic acquisition return, then unwind its actual resource state.
            self._plain_orbit_acquire_cancel = _args or ('cancel',)
            return
        active = self._plain_orbit_card is not None
        kind = self._plain_orbit_kind
        self._clear_plain_orbit_pending()
        self._plain_orbit_card = None
        capture = self._plain_orbit_capture
        if capture is None or self._plain_orbit_releasing:
            if capture is None:
                self._plain_orbit_kind = 'orbit'
            return
        self._plain_orbit_releasing = True
        try:
            capture.release()
        except Exception:
            logger.exception('[ORBIT_CAPTURE] Native release failed; cleanup retained until next cancel/close')
        else:
            self._plain_orbit_capture = None
        finally:
            self._plain_orbit_releasing = False
            if active:
                if self._cursor_controller is not None:
                    self._cursor_controller.end_orbit_fade()
                if self._input_controller is not None:
                    if kind == 'pan':
                        # The live view pose's own save at the gesture's end (a camera reset already dropped it).
                        self._input_controller.finish_plain_pan()
                    else:
                        self._input_controller.finish_plain_orbit(settle=not (_args and _args[0] == 'reset'))
            if self._plain_orbit_capture is None:
                self._plain_orbit_kind = 'orbit'
            self._flush_pointer_handover()
        if self._plain_orbit_capture is None and not active:
            self.orbit_cleanup_completed.emit()

    def _plain_gesture_button(self):
        return Qt.MouseButton.RightButton if self._plain_orbit_kind == 'pan' else Qt.MouseButton.LeftButton

    @property
    def orbit_cleanup_pending(self) -> bool:
        return self._plain_orbit_capture is not None

    def _new_plain_orbit_capture(self):
        from .pointer_capture import new_orbit_capture
        return new_orbit_capture(self)

    def _clear_plain_orbit_pending(self):
        self._plain_orbit_pending = None
        device, self._plain_orbit_press_device = self._plain_orbit_press_device, None
        if device is not None:
            device.grabChanged.disconnect(self._plain_orbit_retained_grab)

    @Slot(QObject, QPointingDevice.GrabTransition)
    def _plain_orbit_retained_grab(self, grabber, transition):
        # PySide exposes grabChanged but not QPointerEvent.passiveGrabbers.
        # Observe real passive/exclusive first refusal during this press only;
        # never retain the transient native event or point objects.
        if (self._plain_orbit_pending is not None and grabber is not None
                and transition in (QPointingDevice.GrabTransition.GrabPassive,
                                   QPointingDevice.GrabTransition.GrabExclusive)):
            # Any exclusive grab owns the press and its release. Only passive
            # grabs (which orbit may clear) use the retained stacking policy.
            if (transition == QPointingDevice.GrabTransition.GrabPassive
                    and not self._plain_orbit_grab_blocks(grabber)):
                return
            logger.debug('[ORBIT_CAPTURE] Retained press owned by %s name=%r transition=%s',
                         grabber.metaObject().className(), grabber.objectName(), transition)
            self._clear_plain_orbit_pending()

    def _plain_orbit_grab_blocks(self, grabber):
        if grabber is None:
            return False
        policy = self._plain_orbit_grabber_blocks
        return policy is None or policy(grabber, self._plain_orbit_pending[1])

    def _promote_plain_orbit(self, event) -> bool:
        pending = self._plain_orbit_pending
        if pending is None:
            return False
        if not event.buttons() & self._plain_gesture_button():
            self.cancel_plain_orbit()
            return False
        origin, card, threshold, global_origin = pending
        if (event.position() - origin).manhattanLength() < threshold:
            return False
        controller = self._input_controller
        target = self._plain_orbit_target
        pan = self._plain_orbit_kind == 'pan'
        admitted = controller is not None and (controller.plain_pan_admitted if pan
                                               else controller.plain_orbit_admitted)
        # An existing exclusive grab declines orbit wherever it sits in the
        # stack: promotion clears passive grabs only, so taking the gesture
        # would consume that control's release and leave it pressed.
        if (not admitted or target is None
                or self.mouseGrabberItem() is not None
                or event.exclusiveGrabber(event.point(0)) is not None
                or target(origin) is not card):
            self.cancel_plain_orbit()
            return False
        cursor = self._cursor_controller
        if cursor is None or not cursor.begin_orbit_fade():
            self.cancel_plain_orbit()
            return False
        capture = None
        # Only lower retained branches can still hold passive grabs here; all
        # card/above-card controls have already declined this gesture.
        event.clearPassiveGrabbers(event.point(0))
        self._clear_plain_orbit_pending()
        try:
            self._plain_orbit_acquiring = True
            try:
                capture = self._new_plain_orbit_capture()
                # Own acquisition before it can partially succeed. Native acquire
                # makes its one immediate unwind attempt; failed cleanup stays here.
                self._plain_orbit_capture = capture
                rect = card.mapRectToScene(QRectF(0., 0., card.width(), card.height()))
                capture.acquire(rect)
            finally:
                self._plain_orbit_acquiring = False
            if self._plain_orbit_acquire_cancel is not None:
                reason, self._plain_orbit_acquire_cancel = self._plain_orbit_acquire_cancel, None
                self.cancel_plain_orbit(*reason)
                cursor.end_orbit_fade()
                return False
            self._plain_orbit_card = card
            self._plain_orbit_pending = None
            began = (controller.begin_plain_pan(global_origin.toPoint()) if pan
                     else controller.begin_plain_orbit(origin))
            if not began:
                self.cancel_plain_orbit()
                return False
        except Exception:
            logger.exception('[ORBIT_CAPTURE] Held-left orbit declined: capture/confinement failed')
            self._plain_orbit_pending = None
            self._plain_orbit_card = None
            self._plain_orbit_acquire_cancel = None
            if capture is None or not capture.cleanup_pending:
                self._plain_orbit_capture = None
                self._plain_orbit_kind = 'orbit'
            self._flush_pointer_handover()
            cursor.end_orbit_fade()
            return False
        return True

    def eventFilter(self, watched, event):
        if watched is not self:
            return False
        kind = event.type()
        if getattr(self, '_close_queued', False) and self._retiring_pointer_event(kind):
            return True
        if kind == QEvent.Type.MouseMove:
            if (self._plain_orbit_pending is not None or self._plain_orbit_card is not None):
                if not event.buttons() & self._plain_gesture_button():
                    self.cancel_plain_orbit()
                else:
                    if self._plain_orbit_pending is not None:
                        self._promote_plain_orbit(event)
                    if self._plain_orbit_card is not None:
                        # The window now owns this gesture. Retained hover
                        # cursors (e.g. a glyph's pointing hand) must not override
                        # its fading/hidden native cursor while crossing them.
                        self.mouseMoveEvent(event)
                        return True
        if (kind == QEvent.Type.MouseButtonRelease and self._plain_orbit_kind == 'pan'
                and event.button() == Qt.MouseButton.RightButton):
            # Held-right over a pan-capable card (plan 1B.13): a pan ends here (no menu for its press); a press
            # released without the drag distance is a click, whose retained menu opens at the release point.
            clicked = self._plain_orbit_pending is not None and self._plain_orbit_card is None
            self.cancel_plain_orbit()
            controller = self._input_controller
            if clicked and controller is not None:
                controller.request_context_menu_at(event.globalPosition().toPoint())
            event.accept()
            return True
        if (kind == QEvent.Type.MouseButtonRelease and self._plain_orbit_kind == 'orbit'
                and event.button() == Qt.MouseButton.LeftButton):
            if self._plain_orbit_card is not None:
                self.mouseReleaseEvent(event)
                return True
            self.cancel_plain_orbit()
        if kind in (QEvent.Type.MouseButtonDblClick, QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate,
                            QEvent.Type.Hide, QEvent.Type.Close, QEvent.Type.DeferredDelete,
                            QEvent.Type.PlatformSurface):
            if hasattr(self, '_plain_orbit_pending'):
                if kind in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate, QEvent.Type.Hide, QEvent.Type.Close,
                            QEvent.Type.DeferredDelete, QEvent.Type.PlatformSurface):
                    self._finish_pointer_handover(kind.name)
                else:
                    self.cancel_plain_orbit(kind.name)
        return False

    def nativeEvent(self, event_type, message):
        # Qt does not promise an UngrabMouse event for a native capture stolen
        # by another HWND; observe only this discrete cancellation edge.
        if getattr(self, '_plain_orbit_capture', None) is not None and not self._plain_orbit_releasing:
            import ctypes
            from ctypes import wintypes
            native = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if native.message in (0x0215, 0x001F, 0x0002):  # CAPTURECHANGED / CANCELMODE / DESTROY
                self.cancel_plain_orbit(f'native-{native.message:x}')
        # Leave native delivery unhandled, as QWindow's default does. Calling
        # the protected PySide wrapper rejects otherwise-valid MSG pointers on
        # the current binding; no native default work is needed here.
        return False, 0

    def _refresh_framed_scene_input_filter(self, _enabled=None) -> None:
        controller = self._input_controller
        admitted = bool(self._custom_layout_input_blocked and controller is not None
                        and controller.scene_transform_enabled)
        if admitted == self._framed_scene_filter_installed:
            return
        if admitted:
            self.installEventFilter(controller)
        elif controller is not None:
            self.removeEventFilter(controller)
        self._framed_scene_filter_installed = admitted

    def show_on_screen(self) -> None:
        """Commit exact physical-screen placement before making the window visible."""

        if self._close_queued:
            raise RuntimeError("cannot show a retiring Quick display window")
        if self._binding_loss is not None:
            raise RuntimeError("cannot show a topology-displaced Quick display window")
        screen = self._bound_screen
        if screen is None:
            raise RuntimeError("Quick display window has no bound screen")
        if self._qt_screen is not screen:
            self.setScreen(screen)
        self._apply_screen_geometry(screen)
        self._desired_visible = True
        # Wayland compositors own ordinary top-level positioning. Request the
        # selected output through the fullscreen protocol instead of hoping a
        # borderless normal window's global coordinates will be honoured.
        method = (
            "showFullScreen"
            if self._uses_wayland_fullscreen()
            else "show"
        )
        self._queue_meta_call(method)

    @staticmethod
    def _uses_wayland_fullscreen() -> bool:
        return sys.platform == "linux" and QGuiApplication.platformName().startswith("wayland")

    def queue_hide(self) -> None:
        """Hide through Qt's event loop so Python never waits on the render thread."""

        self._finish_pointer_handover()
        self._desired_visible = False
        self._queue_meta_call("hide")

    def queue_close(self) -> None:
        """Queue render-safe scene invalidation and native-window retirement once."""

        self._finish_pointer_handover()
        if self._close_queued:
            return
        self._close_queued = True
        self._desired_visible = False
        self._relinquish_pointer()
        try:
            for method in ("hide", "releaseResources", "close"):
                self._queue_meta_call(method)
        except Exception:
            self._close_queued = False
            raise
        self.close_queued.emit()

    def _relinquish_pointer(self) -> None:
        """Give up every pointer fact this retiring window still holds, synchronously.

        A left press that requests exit arrives while Qt's Windows platform holds its
        implicit press capture (``SetCapture``) on this HWND; while any window holds
        capture Windows sends no ``WM_SETCURSOR`` to the window under the pointer.
        Releasing the window grab drops that capture too. The window then ends on the
        arrow, and ``_retiring_pointer_event`` keeps it there until the HWND is gone.

        ``setCursor`` is only a Qt property unless Qt believes the pointer is over this window, and
        Windows never re-queries a still pointer after the window hides or the process ends (R-183), so
        on Windows the arrow is also given to Windows itself, here, while the HWND exists.
        """
        self.setMouseGrabEnabled(False)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if sys.platform == "win32" and self._native_window_shown:
            from .pointer_capture import show_native_arrow_for_retiring_window

            try:
                show_native_arrow_for_retiring_window(int(self.winId()))
            except Exception:
                logger.exception("[CURSOR] Native arrow for the retiring window failed")

    def _retiring_pointer_event(self, kind: QEvent.Type) -> bool:
        """Fence a retiring window: no hover delivery, and the arrow is the only cursor.

        Input admission is already closed, yet ``mouseMoveEvent`` still forwards motion
        to Qt Quick, whose hover tracking re-installs a hovered link's pointing hand on
        the window (natively applied while the pointer is over it). That shape then
        outlived the saver on screen until the next click.
        """
        if kind == QEvent.Type.MouseMove:
            return True
        if (kind == QEvent.Type.CursorChange
                and self.cursor().shape() != Qt.CursorShape.ArrowCursor):
            # Any other path (item destruction, leave handling) is reverted in the
            # same delivery; the re-entrant CursorChange already carries the arrow.
            self.setCursor(Qt.CursorShape.ArrowCursor)
        return False

    def refresh_display_identity(self) -> QuickDisplayIdentity:
        """Refresh primitive display facts after a QScreen metric change."""

        if self._binding_loss is not None:
            return self.display_identity
        screen = self._bound_screen
        if screen is None:
            raise RuntimeError("Quick display window has no bound screen")
        identity = capture_display_identity(
            screen_index=self._screen_index,
            runtime_generation=self._runtime_generation,
            screen=screen,
        )
        if identity != self._display_identity:
            self._display_identity = identity
            self.display_identity_changed.emit(identity)
        return identity

    def revalidate_bound_screen_geometry(self) -> QuickDisplayIdentity:
        """Reapply authoritative screen geometry after a suspend/resume edge.

        This is intentionally not a topology-rebinding API.  If Qt has rebound
        the native window to another ``QScreen``, the existing ``screenChanged``
        path owns binding loss and generation replacement.  When the same screen
        remains authoritative, reapplying its geometry repairs a native window
        that Windows displaced while the displays/system were asleep.
        """

        if self._binding_loss is not None or self._close_queued:
            return self.display_identity
        screen = self._bound_screen
        if screen is None:
            raise RuntimeError("Quick display window has no bound screen")
        if self._qt_screen is not screen:
            self._on_window_screen_changed(self._qt_screen)
            return self.display_identity
        self._apply_screen_geometry(screen)
        return self.refresh_display_identity()

    def describe_window_state(self) -> dict[str, Any]:
        rect = self.geometry()
        return {
            "object_name": self.objectName(),
            "screen_index": self._screen_index,
            "runtime_generation": self._runtime_generation,
            "visible": bool(self.isVisible()),
            "active": bool(self.isActive()),
            "desired_visible": self._desired_visible,
            "close_queued": self._close_queued,
            "binding_loss": (
                None if self._binding_loss is None else self._binding_loss.as_dict()
            ),
            "input_controller_bound": self._input_controller is not None,
            "cursor_controller_bound": self._cursor_controller is not None,
            "orbit_cleanup_pending": self.orbit_cleanup_pending,
            "geometry": [rect.x(), rect.y(), rect.width(), rect.height()],
            "display_identity": self.display_identity.as_dict(),
        }

    def keyPressEvent(self, event: QKeyEvent) -> None:
        controller = self._input_controller
        if controller is not None and controller.handle_key_press(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        controller = self._input_controller
        if controller is not None and controller.handle_key_release(event):
            event.accept()
            return
        super().keyReleaseEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._plain_orbit_pending is not None or self._plain_orbit_capture is not None:
            self.cancel_plain_orbit()
        # CUSTOM is an explicit pointer owner. The short-lived runtime-recreation
        # guard suppresses product actions, not editor chrome; checking it first
        # can swallow a resize-handle press before QML receives it.
        if self._custom_layout_input_blocked:
            controller = self._input_controller
            if (
                event.button() == Qt.MouseButton.RightButton
                and not event.modifiers() & Qt.KeyboardModifier.AltModifier
                and controller is not None
                and controller.handle_custom_layout_context_press(event)
            ):
                event.accept()
                return
            super().mousePressEvent(event)
            return
        if self._runtime_discrete_pointer_event_is_suppressed("mousePressEvent"):
            event.accept()
            return
        shielded = self._paused_shield_takes()
        if shielded and (event.button() != Qt.MouseButton.RightButton
                         or event.modifiers() & Qt.KeyboardModifier.AltModifier):
            super().mousePressEvent(event)
            event.accept()
            return
        if event.button() == Qt.MouseButton.MiddleButton:
            hit_test = self._semantic_middle_click_hit_test
            if hit_test is not None and hit_test(event.position()):
                event.accept()
                return
        controller = self._input_controller
        plain = (not shielded
                 and self._plain_orbit_capture is None and controller is not None and self._plain_orbit_target is not None
                 and event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier))
        if plain and event.button() == Qt.MouseButton.RightButton and controller.plain_pan_admitted:
            # Held-right pan (plan 1B.13), the platform's convention scoped to the one place a drag means something
            # else: over a pan-capable card a right press opens nothing and arms a pending pan; the release opens
            # the menu when it did not travel. Everywhere else the menu opens on press, below, exactly as before.
            card = self._plain_orbit_target(event.position())
            if card is not None:
                self._plain_orbit_kind = 'pan'
                self._plain_orbit_pending = (QPointF(event.position()), card,
                                             QGuiApplication.styleHints().startDragDistance(),
                                             QPointF(event.globalPosition()))
                event.accept()
                return
        candidate = None
        if (plain and controller.plain_orbit_admitted and event.button() == Qt.MouseButton.LeftButton):
            candidate = self._plain_orbit_target(event.position())
        if controller is not None and controller.handle_mouse_press(event):
            event.accept()
            return
        super().mousePressEvent(event)
        # Retained controls get first refusal. Their exclusive grab, including
        # PointerHandler grabs, must never be stolen by camera orbit.
        if candidate is not None:
            self._plain_orbit_kind = 'orbit'
            self._plain_orbit_pending = (QPointF(event.position()), candidate,
                                         QGuiApplication.styleHints().startDragDistance(),
                                         QPointF(event.globalPosition()))
            self._plain_orbit_press_device = event.pointingDevice()
            self._plain_orbit_press_device.grabChanged.connect(self._plain_orbit_retained_grab)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._plain_orbit_card is not None and not event.buttons() & self._plain_gesture_button():
            self.cancel_plain_orbit()
        # Halo motion is a native-cursor timestamp only.  In interaction/Ctrl
        # mode the input controller is deliberately bypassed, so passive mouse
        # movement does not query Settings/providers or publish semantic state.
        cursor = self._cursor_controller
        if cursor is not None and cursor.tracks_pointer_motion:
            cursor.note_pointer_motion()

        if self._custom_layout_input_blocked:
            super().mouseMoveEvent(event)
            return

        controller = self._input_controller
        if (
            controller is not None
            and controller.passive_mouse_move_requires_routing
            and controller.handle_mouse_move(event)
        ):
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == self._plain_gesture_button():
            active = self._plain_orbit_card is not None
            self.cancel_plain_orbit()
            if active:
                event.accept()
                return
        if self._custom_layout_input_blocked:
            # Ordinary right-click opened the retained context menu. Alt-right
            # may instead be grabbed by Edit's move area; finish that same QML
            # grab even when Alt was released before the mouse button.
            if (
                event.button() == Qt.MouseButton.RightButton
                and self.mouseGrabberItem() is None
            ):
                event.accept()
                return
            super().mouseReleaseEvent(event)
            return
        if self._runtime_discrete_pointer_event_is_suppressed("mouseReleaseEvent"):
            event.accept()
            return
        controller = self._input_controller
        if controller is not None and controller.handle_mouse_release(event):
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        # Alt + wheel over a shown 3D Visualizer resizes it outside Edit; the input owner
        # declines every other wheel, which goes on to QML (volume and Edit wheels) unchanged.
        if not self._custom_layout_input_blocked:
            if self._waking_pointer_event("wheelEvent"):
                event.accept()
                return
            controller = self._input_controller
            if controller is not None and not self._paused_shield_takes() and controller.handle_wheel(event):
                event.accept()
                return
        super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self.cancel_plain_orbit()
        if self._custom_layout_input_blocked:
            super().mouseDoubleClickEvent(event)
            return
        if self._runtime_discrete_pointer_event_is_suppressed("mouseDoubleClickEvent"):
            event.accept()
            return
        controller = self._input_controller
        if (
            event.button() == Qt.MouseButton.RightButton
            and not event.modifiers() & Qt.KeyboardModifier.AltModifier
            and controller is not None
            and controller.handle_mouse_double_click(event)
        ):
            event.accept()
            return
        # Retained Quick hit regions own family-specific double-click semantics
        # (Clock mode, Media refresh). Let QML admit those first; the neutral
        # runtime input owner remains the unhandled-display fallback.
        event.ignore()
        super().mouseDoubleClickEvent(event)
        if self._paused_shield_takes() or self._double_click_owned_by_control():
            event.accept()
            return
        hit_test = self._semantic_double_click_hit_test
        if hit_test is not None and hit_test(event.position()):
            event.accept()
            return
        controller = self._input_controller
        if controller is not None and controller.handle_mouse_double_click(event):
            event.accept()

    def _double_click_owned_by_control(self) -> bool:
        """An in-card control (Reset Camera, the preset steps, the hover edit glyphs)
        consumes its own presses, a double-click's second press included: its
        MouseArea holds the exclusive grab from that press and declares
        ``consumesDoubleClick``. Such a double-click is the control's alone, never
        a semantic double-click (the Visualizer mode cycle) or next-image. Qt Quick
        does not report a MouseArea's double-click acceptance back on the window's
        event, so the grab is the evidence."""
        grabber = self.mouseGrabberItem()
        return grabber is not None and bool(grabber.property("consumesDoubleClick"))

    def _runtime_discrete_pointer_event_is_suppressed(self, source: str) -> bool:
        # Keep the R6 passive-move hot path untouched. This helper is reached
        # only for discrete pointer gestures that could otherwise leak through a
        # retained overlay/replacement boundary into QML semantic actions.
        from rendering.runtime_input import runtime_pointer_input_is_suppressed

        if self._waking_pointer_event(source):
            return True
        taken = runtime_pointer_input_is_suppressed(source, screen_index=self._screen_index)
        if taken:
            self._keep_from_scene(source)
        return taken

    def _keep_from_scene(self, source: str) -> None:
        """Qt delivers an event to the scene after this window's handler whether or not the handler accepted it (R-299),
        so the scene is told to drop the one this window took. A release always reaches it: it ends whatever holds its
        press."""
        if source != "mouseReleaseEvent" and self._shield_scene is not None:
            self._shield_scene()

    def _waking_pointer_event(self, source: str) -> bool:
        """The click or wheel that wakes the displays, or only ended a pause, reaches nothing
        (``runtime_input.waking_input``). Where a click exits the saver it still does."""
        from rendering.runtime_input import waking_input

        controller = self._input_controller
        taken = (controller is not None and controller.clicks_reach_scene()
                 and waking_input(source, screen_index=self._screen_index))
        if taken:
            self._keep_from_scene(source)
        return taken

    @property
    def qt_screen(self) -> QScreen | None:
        """The screen Qt has this window on (its setScreen, then each ``screenChanged``), for checks that compare it
        with the bound screen; read instead of ``window.screen()``, which parents the shared wrapper (R-278)."""
        return self._qt_screen

    @property
    def bound_screen(self) -> QScreen | None:
        """The screen this display is bound to, from the application's own list: what every caller reads instead of
        ``window.screen()``, whose returned wrapper PySide parents to the window (R-278)."""
        return self._bound_screen

    def _bind_screen(self, screen: QScreen, *, apply_geometry: bool) -> None:
        if screen is self._bound_screen:
            if apply_geometry:
                self._apply_screen_geometry(screen)
            self.refresh_display_identity()
            return

        self._disconnect_screen_signals()
        self._bound_screen = screen
        for name in self._SCREEN_SIGNAL_NAMES:
            getattr(screen, name).connect(self._on_screen_metrics_changed)
        if apply_geometry:
            self._apply_screen_geometry(screen)
        self.refresh_display_identity()

    def _disconnect_screen_signals(self) -> None:
        screen = self._bound_screen
        if screen is None:
            return
        for name in self._SCREEN_SIGNAL_NAMES:
            try:
                getattr(screen, name).disconnect(self._on_screen_metrics_changed)
            except (RuntimeError, TypeError):
                pass

    def _on_window_screen_changed(self, screen: QScreen | None) -> None:
        self._qt_screen = screen
        self.cancel_plain_orbit()
        if (
            screen is self._bound_screen
            or self._close_queued
            or self._binding_loss is not None
        ):
            return

        observed_screen_key: str | None = None
        observed_screen_name: str | None = None
        if screen is not None:
            try:
                observed = capture_display_identity(
                    screen_index=self._screen_index,
                    runtime_generation=self._runtime_generation,
                    screen=screen,
                )
                observed_screen_key = observed.screen_key
                observed_screen_name = observed.name
            except (RuntimeError, TypeError):
                # Topology loss must still quiesce the old generation even if
                # Qt is already invalidating the replacement QScreen wrapper.
                try:
                    observed_screen_name = screen_labels(screen).name
                except RuntimeError:
                    pass

        loss = QuickDisplayBindingLoss(
            screen_index=self._screen_index,
            runtime_generation=self._runtime_generation,
            expected_screen_key=self.display_identity.screen_key,
            observed_screen_key=observed_screen_key,
            observed_screen_name=observed_screen_name,
        )
        logger.info(        # handled: the generation rebuilds (Logging_Guide.md)
            "[QUICK_SCREEN_BINDING_LOST] screen=%d generation=%s visible=%s "
            "desired_visible=%s geometry=%s expected=%s observed=%s",
            self._screen_index, self._runtime_generation, self.isVisible(),
            self._desired_visible, self.geometry().getRect(),
            loss.expected_screen_key, loss.observed_screen_key,
        )
        self._binding_loss = loss
        self._disconnect_screen_signals()
        # Never rebind a live generation. Queueing the hide keeps Python out
        # of blocking threaded-render-loop window teardown paths.
        self.queue_hide()
        self.binding_lost.emit(loss)

    @property
    def scene_rect(self) -> QRectF | None:
        """The window's on-desktop rectangle (its monitor), once the native window exists."""

        return self._scene_rect

    def scene_pixels(self) -> QRect:
        """The display's part of a frame of this window, in its device pixels from the top (the window is a few rows
        larger than its display). Empty before the window has a size."""
        ratio = float(self.devicePixelRatio())
        frame = QRect(0, 0, round(self.width() * ratio), round(self.height() * ratio))
        scene = self._scene_rect
        if scene is None:
            return frame
        return QRect(round(scene.x() * ratio), round(scene.y() * ratio), round(scene.width() * ratio),
                     round(scene.height() * ratio)).intersected(frame)

    def _native_rects(self):
        """``(hwnd, window, monitor, virtual)`` device rects from Win32, or ``None``."""

        import sys

        if sys.platform != "win32":
            return None
        import ctypes
        from ctypes import wintypes

        class _Rect(ctypes.Structure):
            _fields_ = [
                ("left", wintypes.LONG),
                ("top", wintypes.LONG),
                ("right", wintypes.LONG),
                ("bottom", wintypes.LONG),
            ]

        class _MonitorInfo(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", _Rect),
                ("rcWork", _Rect),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = ctypes.windll.user32
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(_Rect)]
        user32.GetWindowRect.restype = wintypes.BOOL
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        user32.GetSystemMetrics.restype = ctypes.c_int

        hwnd = wintypes.HWND(int(self.winId()))
        rect = _Rect()
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(_MonitorInfo)
        handle = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if (
            not user32.GetWindowRect(hwnd, ctypes.byref(rect))
            or not handle
            or not user32.GetMonitorInfoW(handle, ctypes.byref(info))
        ):
            return None
        mr = info.rcMonitor
        v_left = user32.GetSystemMetrics(76)   # SM_XVIRTUALSCREEN
        v_top = user32.GetSystemMetrics(77)    # SM_YVIRTUALSCREEN
        virtual = (
            v_left,
            v_top,
            v_left + user32.GetSystemMetrics(78),  # SM_CXVIRTUALSCREEN
            v_top + user32.GetSystemMetrics(79),   # SM_CYVIRTUALSCREEN
        )
        return (
            hwnd,
            (rect.left, rect.top, rect.right, rect.bottom),
            (mr.left, mr.top, mr.right, mr.bottom),
            virtual,
        )

    def _apply_native_compat_geometry(self) -> None:
        """Place the window on device pixels, then publish the monitor's rect inside it.

        Qt's logical R-63 overscan (``_fullscreen_compat_geometry``) keeps the
        window from being exact cover, but at a fractional DPR it rounds a pixel
        onto the shared edge too: Display 0 at 150% was 2561 device pixels wide
        against its 2560-pixel monitor, overdrawing Display 1. Once the native
        window exists its rectangle is re-set in device pixels from the real
        monitor and virtual-desktop rectangles (``compat_native_rect``: the
        monitor plus overscan on one exterior edge only). Runs on show and
        screen-geometry edges only; never on render or pointer paths.
        """

        if self.geometry().getRect() not in self._compat_logical_rects:
            # Placed by something other than the R-63 screen geometry.
            self._refresh_scene_rect()
            return
        rects = self._native_rects()
        if rects is None:
            if self._native_rects_expected():
                logger.warning(
                    "[QUICK_NATIVE_GEOMETRY] native rects unavailable screen=%d; keeping Qt geometry",
                    self._screen_index,
                )
            return
        hwnd, current, monitor, virtual = rects
        dpr = float(self.effectiveDevicePixelRatio())
        desired = display_native_rect(monitor, virtual, dpr)
        if current != desired:
            import ctypes
            from ctypes import wintypes

            set_window_pos = ctypes.windll.user32.SetWindowPos
            set_window_pos.argtypes = [
                wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_int, wintypes.UINT,
            ]
            set_window_pos.restype = wintypes.BOOL
            # SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOOWNERZORDER
            if not set_window_pos(
                hwnd, None, desired[0], desired[1],
                desired[2] - desired[0], desired[3] - desired[1], 0x0004 | 0x0010 | 0x0200,
            ):
                logger.warning(
                    "[QUICK_NATIVE_GEOMETRY] SetWindowPos failed screen=%d; keeping Qt geometry",
                    self._screen_index,
                )
            rects = self._native_rects() or rects
            _hwnd, current, monitor, _virtual = rects
            # Qt's logical view of the corrected native rect is ours too.
            self._compat_logical_rects.add(self.geometry().getRect())
        wl, wt, wr, wb = current
        logger.info(
            "[QUICK_NATIVE_GEOMETRY] screen=%d generation=%s "
            "window_device=(%d,%d,%d,%d) monitor_device=(%d,%d,%d,%d) "
            "overscan_device=(left=%d,top=%d,right=%d,bottom=%d) dpr=%.3f",
            self._screen_index,
            self._runtime_generation,
            wl, wt, wr - wl, wb - wt,
            monitor[0], monitor[1], monitor[2] - monitor[0], monitor[3] - monitor[1],
            monitor[0] - wl, monitor[1] - wt, wr - monitor[2], wb - monitor[3],
            dpr,
        )
        self._refresh_scene_rect()

    @staticmethod
    def _native_rects_expected() -> bool:
        import sys

        return sys.platform == "win32"

    def _refresh_scene_rect(self, *_args: object) -> None:
        self.cancel_plain_orbit()
        """Publish the window's on-desktop rect: exactly the monitor for the R-63 window.

        The R-63 overscan lies off the virtual desktop and is never visible, so
        the scene is not laid out on it. ``None`` (fill the window, as before)
        until the native window exists.
        """

        rects = self._native_rects() if self.isVisible() else None
        scene: QRectF | None = None
        if rects is not None:
            _hwnd, window, _monitor, virtual = rects
            visible = visible_rect_in_window(
                window, virtual, float(self.effectiveDevicePixelRatio())
            )
            if visible is not None:
                scene = QRectF(*visible)
        if scene != self._scene_rect:
            self._scene_rect = scene
            self.scene_rect_changed.emit(scene)

    def _on_screen_metrics_changed(self, *_args: object) -> None:
        self.cancel_plain_orbit()
        screen = self._bound_screen
        if screen is None or self._close_queued or self._binding_loss is not None:
            return
        self._apply_screen_geometry(screen)
        self.refresh_display_identity()

    def _on_window_visibility_changed(self, visible: bool) -> None:
        if visible:
            self._native_window_shown = True
        if not visible or not self._desired_visible or self._close_queued:
            return
        self._apply_native_compat_geometry()
        self.raise_()
        # The window's own flags decide, not the policy: the live-run tools add WindowDoesNotAcceptFocus after the
        # policy built its flags, and Qt logs a warning for every activation request on such a window.
        if self._policy.accepts_focus and not (self.flags() & Qt.WindowType.WindowDoesNotAcceptFocus):
            self.requestActivate()

    @staticmethod
    def _fullscreen_compat_geometry(
        geometry: QRect,
        virtual_geometry: QRect | None = None,
    ) -> QRect:
        """Return a coverage-preserving non-exact-cover screen rectangle.

        R-63 is binding: an exact-cover borderless top-level window can be
        promoted by Windows into ``Hardware: Legacy Flip``, and the measured
        composition <-> flip transitions caused recurring black/stale frames.
        The compatibility geometry must therefore remain *larger* than the exact
        screen rectangle.

        The first R-63 implementation overscanned all four edges.  On mixed-DPR
        side-by-side displays that also perturbs the shared seam, where one
        logical pixel can round to a fractional device-pixel boundary.  Prefer a
        single virtual-desktop *exterior* edge instead: it is still non-exact
        cover, loses no visible pixel, and leaves every shared edge bit-for-bit at
        the screen geometry.  If topology exposes no exterior edge (for example a
        fully surrounded monitor), use top-only overscan as the narrowest safe
        compatibility fallback rather than returning exact cover.
        """

        adjusted = QRect(geometry)
        virtual = QRect(virtual_geometry) if virtual_geometry is not None else QRect()
        if virtual.isValid() and virtual.width() > 0 and virtual.height() > 0:
            if geometry.top() == virtual.top():
                adjusted.adjust(0, -1, 0, 0)
                return adjusted
            if geometry.bottom() == virtual.bottom():
                adjusted.adjust(0, 0, 0, 1)
                return adjusted
            if geometry.left() == virtual.left():
                adjusted.adjust(-1, 0, 0, 0)
                return adjusted
            if geometry.right() == virtual.right():
                adjusted.adjust(0, 0, 1, 0)
                return adjusted

        # Never return exact-cover geometry: preserving R-63 is more important
        # than guessing a shared-edge topology for an interior display.
        adjusted.adjust(0, -1, 0, 0)
        return adjusted

    def _apply_screen_geometry(self, screen: QScreen) -> None:
        geometry = screen.geometry()
        if not geometry.isValid() or geometry.width() <= 0 or geometry.height() <= 0:
            raise RuntimeError(
                f"screen {self._screen_index} has invalid geometry: {geometry.getRect()}"
            )
        try:
            virtual_geometry = screen.virtualGeometry()
        except Exception:
            virtual_geometry = QRect()
        # Wayland fullscreen buffers must match the compositor's output size.
        # Windows' borderless flip-avoidance overscan is not legal there.
        adjusted = (
            QRect(geometry) if self._uses_wayland_fullscreen() or overscan_disabled()
            else self._fullscreen_compat_geometry(geometry, virtual_geometry)
        )
        if self._placement_is_current(adjusted):
            # Every application activation (a click into the saver) revalidates through here. A placed window
            # is left alone: Qt's logical setGeometry rounds the device-exact rect differently at a fractional
            # DPR (2163 -> 2162 device rows at 150%), so re-applying it resized the native window twice
            # (Qt's rect, then the device-exact one) and the swap chain showed a black frame on each click.
            return
        self.setGeometry(adjusted)
        self._compat_logical_rects = {adjusted.getRect(), self.geometry().getRect()}

        # Bounded surface-geometry evidence for the intermittent seam falsifier.
        # Size projections are useful across DPR without pretending Qt's virtual
        # desktop origins share one device-pixel coordinate scale.
        try:
            dpr = float(screen.devicePixelRatio())
        except Exception:
            dpr = 1.0
        logger.info(
            "[QUICK_GEOMETRY] screen=%d generation=%s dpr=%.3f "
            "screen_logical=%s window_logical=%s virtual_logical=%s "
            "screen_device_size=%dx%d window_device_size=%dx%d",
            self._screen_index,
            self._runtime_generation,
            dpr,
            geometry.getRect(),
            adjusted.getRect(),
            virtual_geometry.getRect() if virtual_geometry.isValid() else None,
            int(round(geometry.width() * dpr)),
            int(round(geometry.height() * dpr)),
            int(round(adjusted.width() * dpr)),
            int(round(adjusted.height() * dpr)),
        )
        if self.isVisible():
            # Qt just re-set the logical geometry; restore the device-exact rect.
            self._apply_native_compat_geometry()

    def _placement_is_current(self, adjusted: QRect) -> bool:
        """True when the shown window already sits where ``adjusted`` would place it, natively too.

        Placed means: ``adjusted`` is the rect this window was last placed for, Qt's geometry is one of
        that placement's logical rects, and (on Windows) the native rect is the device-exact one
        ``_apply_native_compat_geometry`` sets. A displaced window (a resume edge, Windows moving it)
        fails one of these and is placed again; a hidden window is always placed (show path).
        """

        if not self.isVisible() or self._close_queued:
            return False
        placement = self._compat_logical_rects
        if adjusted.getRect() not in placement or self.geometry().getRect() not in placement:
            return False
        rects = self._native_rects()
        if rects is None:
            return not self._native_rects_expected()
        _hwnd, current, monitor, virtual = rects
        return current == display_native_rect(monitor, virtual, float(self.effectiveDevicePixelRatio()))

    def _queue_meta_call(self, method: str) -> None:
        if not QMetaObject.invokeMethod(
            self,
            method,
            Qt.ConnectionType.QueuedConnection,
        ):
            raise RuntimeError(f"could not queue QQuickWindow.{method}()")
