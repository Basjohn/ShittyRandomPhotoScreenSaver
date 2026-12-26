"""Conceal and reveal the originating Settings window without ending its lifetime.

Settings may run in the engine's asynchronous session or the legacy
``QDialog.exec()`` route. ``QDialog.hide()`` (any ``setVisible(False)``) exits that
legacy modal loop and so *closes* Settings. The window
is therefore concealed natively (``ShowWindow(SW_HIDE)``): Qt keeps the same
dialog object, page, scroll, preset slider and modal loop untouched, and
``reveal`` shows exactly that window again.

Off Windows there is no native hide that keeps Qt's modal loop (hiding the
QWindow also ends ``exec()``), so the window stays shown but invisible: zero
window opacity (every Wayland compositor and composited X11) plus a move off
screen (non-composited X11). ``reveal`` restores opacity and geometry.

Leaving a Studio is one transition: Settings is shown again *beneath* the Studio window, without activation, and is
painted there while still covered; it comes forward only once the Studio window is gone (``bring_forward``). Showing,
raising and activating Settings while the application-modal Studio window was still on screen was the exit's double
flicker (operator, 8 Nov): Settings jumped above the Studio, Qt handed the blocked Settings' activation straight back
to the modal Studio (``QWindowsContext::handleFocusEvent``), which jumped back above it, and the Studio's queued hide
then revealed Settings a second time. The field log shows it: right after a reveal that ran ``SetForegroundWindow`` on
Settings, the native foreground and active window was still the Studio.

A native show must also be followed by a native *re-expose*. Settings is a frameless translucent window, which Qt
presents as a layered window; a layered window never receives ``WM_PAINT``, and Qt announces its exposure only from
a show it initiated. Qt does see the native hide (the QWindow becomes not exposed) but not the native show, so without
the re-expose the QWindow stays unexposed, every ``update()`` is dropped and the window accepts input while its picture
never changes ("frozen and unclickable", 6 Nov). ``RedrawWindow(RDW_INVALIDATE | RDW_UPDATENOW)`` makes Windows send
the ``WM_PAINT`` that a layered window otherwise never gets, and Qt turns it into the missing expose and a full repaint.
"""
from __future__ import annotations

import sys
import weakref
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QEvent, QObject

from core.logging.logger import get_logger

logger = get_logger(__name__)

_SW_HIDE = 0
_SW_SHOWNOACTIVATE = 4
_SW_SHOW = 5
_OFF_SCREEN = -30000
_RDW_INVALIDATE = 0x0001
_RDW_ALLCHILDREN = 0x0080
_RDW_UPDATENOW = 0x0100
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010


def _native_show(widget, command: int) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    hwnd = int(widget.winId())
    if not hwnd:
        return False
    ctypes.windll.user32.ShowWindow(hwnd, command)
    return True


def _native_restore(widget) -> tuple[bool, bool]:
    """Show, re-enable and bring the window forward natively; (visible, enabled) as Windows reports them.

    Re-enabling matters: Qt disables other top-level windows while an application-modal window is shown,
    and a modal window torn down out of order must never leave Settings disabled underneath."""
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = int(widget.winId())
    if not hwnd:
        return False, False
    user32.ShowWindow(hwnd, _SW_SHOW)
    if not user32.IsWindowEnabled(hwnd) and widget.isEnabled():
        user32.EnableWindow(hwnd, True)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    return bool(user32.IsWindowVisible(hwnd)), bool(user32.IsWindowEnabled(hwnd))


def _native_show_beneath(widget, above) -> tuple[bool, bool]:
    """Show and re-enable the window natively WITHOUT activating it, directly beneath the window ``above`` (the Studio,
    still on screen) in z-order; (visible, enabled) as Windows reports them. No activation moves and nothing comes
    forward: ``above`` keeps covering it until it goes (see the module note)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    hwnd = int(widget.winId())
    if not hwnd:
        return False, False
    user32.ShowWindow(hwnd, _SW_SHOWNOACTIVATE)
    if not user32.IsWindowEnabled(hwnd) and widget.isEnabled():
        user32.EnableWindow(hwnd, True)
    anchor = int(above.winId()) if above is not None else 0
    if anchor:
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, wintypes.UINT]
        user32.SetWindowPos.restype = wintypes.BOOL
        user32.SetWindowPos(hwnd, anchor, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE)
    return bool(user32.IsWindowVisible(hwnd)), bool(user32.IsWindowEnabled(hwnd))


def _native_front(widget) -> None:
    """Bring the window forward and make it the foreground window natively (the Studio window is gone by then)."""
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = int(widget.winId())
    if hwnd:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)


def _native_reexpose(widget) -> None:
    """Make Qt expose (and so repaint) a window that was shown natively: see the module note on layered windows."""
    import ctypes
    from ctypes import wintypes
    hwnd = int(widget.winId())
    if not hwnd:
        return
    user32 = ctypes.windll.user32
    user32.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    user32.RedrawWindow.restype = wintypes.BOOL
    user32.RedrawWindow(hwnd, None, None, _RDW_INVALIDATE | _RDW_ALLCHILDREN | _RDW_UPDATENOW)


_WM_ACTIVATE = 0x0006
_WM_MOUSEACTIVATE = 0x0021
_WM_KEYDOWN = 0x0100
_WM_LBUTTONDOWN = 0x0201
_WM_RBUTTONDOWN = 0x0204
_WM_NCLBUTTONDOWN = 0x00A1
_WATCHED_MESSAGES = {_WM_ACTIVATE: "WM_ACTIVATE", _WM_MOUSEACTIVATE: "WM_MOUSEACTIVATE", _WM_KEYDOWN: "WM_KEYDOWN",
                     _WM_LBUTTONDOWN: "WM_LBUTTONDOWN", _WM_RBUTTONDOWN: "WM_RBUTTONDOWN",
                     _WM_NCLBUTTONDOWN: "WM_NCLBUTTONDOWN"}
_GWL_STYLE = -16
_WS_DISABLED = 0x08000000


def window_state(widget) -> str:
    """Qt's and Windows' view of ``widget``'s window: modality, activation, focus, enable and capture (one line)."""
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication, QWidget

    def name(window) -> str:
        if window is None:
            return "none"
        if widget is not None and window in (widget, widget.windowHandle()):
            return "settings"
        return type(window).__name__
    handle = widget.windowHandle() if widget is not None else None
    parts = [f"qt_exposed={handle.isExposed() if handle is not None else None}",
             f"qt_modal={name(QGuiApplication.modalWindow())}", f"qt_focus={name(QGuiApplication.focusWindow())}",
             f"qt_active={name(QApplication.activeWindow())}", f"qt_active_modal={name(QApplication.activeModalWidget())}",
             f"qt_popup={name(QApplication.activePopupWidget())}", f"qt_mouse_grab={name(QWidget.mouseGrabber())}",
             f"qt_override_cursor={QGuiApplication.overrideCursor() is not None}"]
    if sys.platform == "win32" and widget is not None:
        import ctypes
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.restype = ctypes.c_long
        hwnd = int(widget.winId())

        def native(handle) -> str:
            return "none" if not handle else ("settings" if int(handle) == hwnd else f"0x{int(handle):x}")
        parts += [f"native_foreground={native(user32.GetForegroundWindow())}",
                  f"native_active={native(user32.GetActiveWindow())}", f"native_focus={native(user32.GetFocus())}",
                  f"native_capture={native(user32.GetCapture())}",
                  f"native_visible={bool(user32.IsWindowVisible(hwnd))}",
                  f"native_disabled={bool(user32.GetWindowLongW(hwnd, _GWL_STYLE) & _WS_DISABLED)}"]
    return " ".join(parts)


class _WatchFilter(QObject):
    """What Qt delivers to Settings, told to a ``RevealWatch`` that is armed. One class for every watch (a class made
    per watch stays for good, with the watch in its closure), and Settings its parent (R-318). It holds the watch until
    that disarms: the Studio that made it is gone by then, and nobody else does."""

    INPUTS = frozenset({QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress})
    SURFACE = {QEvent.Type.Expose: "Expose", QEvent.Type.UpdateRequest: "UpdateRequest", QEvent.Type.Paint: "Paint"}
    ENDINGS = frozenset({QEvent.Type.Hide, QEvent.Type.Close})

    def __init__(self, watch: "RevealWatch", settings) -> None:
        super().__init__(settings)
        self.watch: RevealWatch | None = watch

    def eventFilter(self, obj, event):  # noqa: N802 - Qt override
        watch = getattr(self, "watch", None)
        if watch is not None and watch.active:
            kind = event.type()
            if kind in self.INPUTS:
                watch._guarded(watch._qt_input, obj, event)
            elif kind in self.SURFACE:
                watch._guarded(watch._surface, self.SURFACE[kind])
            elif kind in self.ENDINGS and obj is watch._widget:
                watch._guarded(watch._settings_left, kind.name)
        return False


class _WatchNativeFilter(QAbstractNativeEventFilter):
    """The native messages of the thread, for the same watch. Not a ``QObject``: Python ends it with the watch."""

    def __init__(self, watch: "RevealWatch") -> None:
        super().__init__()
        self._watch = weakref.ref(watch)

    def nativeEventFilter(self, event_type, message):  # noqa: N802 - Qt override
        watch = self._watch()
        if watch is not None and watch.active:
            watch._guarded(watch._native, event_type, message)
        return False, 0


class RevealWatch:
    """One-shot record of what happens to input after a reveal (the 6 Nov 21:56 "frozen after closing the Studio",
    which recovered by itself after ~18 s while the process was idle).

    Armed on the reveal edge only and gone after the first input Qt delivers to Settings (or after ``limit_s``, checked
    on the next event), when Settings is hidden or closed, or when Settings is concealed for the next Studio: nothing
    runs at rest, and a Settings that can no longer receive input never leaves a watch behind to expire later in
    unrelated work (12 Nov: each closed Studio left one, and its expiry line landed in a later session's drag). While
    armed, it logs the first native button/key/activation messages (which window Windows sent them to, and Settings' native and Qt state at that moment) and the first input Qt
    delivers, with its delay since the reveal."""

    MAX_NATIVE_LINES = 12

    def __init__(self, widget, *, limit_s: float = 60.0) -> None:
        import time
        from PySide6.QtWidgets import QApplication
        self._widget = widget
        self._armed_at = time.perf_counter()
        self._limit_s = float(limit_s)
        self._native_lines = 0
        self.records: list[str] = []
        self.active = True
        # Repaint since the reveal (the 6 Nov re-expose fix was proven only on a bare window): the first Expose,
        # UpdateRequest and Paint Settings receives are logged, and the first-input line reports their counts, so a
        # click into a Settings that never repainted is named outright.
        self._surface_counts: dict[str, int] = {}
        self._input_at_ms: float | None = None
        self._app = QApplication.instance()
        self._qt_filter = _WatchFilter(self, widget)
        self._native_filter = _WatchNativeFilter(self)
        # On Settings' own window only, never the application: every input to Settings reaches its QWindow first,
        # and an application-wide Python filter is handed every Qt Quick item an event visits (wrapping items PySide
        # had not wrapped yet deleted a live Studio item in a later test, 7 Nov).
        self._window = widget.windowHandle()
        if self._window is not None:
            self._window.installEventFilter(self._qt_filter)
        widget.installEventFilter(self._qt_filter)       # Settings' own top level: its Paint and posted UpdateRequests
        if sys.platform == "win32":
            self._app.installNativeEventFilter(self._native_filter)
        widget.destroyed.connect(self.disarm)          # Settings gone: nothing left to watch
        self._log(f"armed {window_state(widget)}")

    def _guarded(self, action, *args) -> None:
        """A diagnostic never raises into Qt's event loop: any failure (Settings deleted mid-watch) disarms it."""
        try:
            import shiboken6
            if not shiboken6.isValid(self._widget):
                self.disarm()
                return
            action(*args)
        except Exception:
            self.disarm()

    def _elapsed_ms(self) -> float:
        import time
        return (time.perf_counter() - self._armed_at) * 1000.0

    def _log(self, text: str) -> None:
        line = f"[STUDIO] after reveal +{self._elapsed_ms():.0f} ms {text}"
        self.records.append(line)
        logger.info(line)

    def _expired(self) -> bool:
        if self._elapsed_ms() / 1000.0 <= self._limit_s:
            return False
        self._log("watch expired without input reaching Settings" if self._input_at_ms is None
                  else "watch expired: Settings never painted after the first input")
        self.disarm()
        return True

    def _settings_left(self, how: str) -> None:
        """Settings was hidden or closed: no input can reach it any more, so the record ends here."""
        if self._expired():
            return
        self._log(f"record ended: Settings {how} before {'painting after ' if self._input_at_ms is not None else ''}"
                  "the first input")
        self.disarm()

    def _surface(self, name: str) -> None:
        if self._expired():
            return
        count = self._surface_counts.get(name, 0) + 1
        self._surface_counts[name] = count
        if count == 1:
            self._log(f"first {name} on Settings since the reveal")
        if name == "Paint" and self._input_at_ms is not None:
            # The 7 Nov field log: a click reached a Settings that never repainted. This line is how long the
            # picture stayed stale after the user's first click; the record ends here.
            self._log(f"first Paint after the first input (+{self._elapsed_ms() - self._input_at_ms:.0f} ms after it)"
                      f" {window_state(self._widget)}")
            self.disarm()

    def _qt_input(self, obj, event) -> None:
        if self._expired() or self._input_at_ms is not None:
            return
        repaint = ", ".join(f"{name} x{count}" for name, count in sorted(self._surface_counts.items())) or "none"
        self._log(f"first input delivered to Settings: {event.type().name} (repaint since reveal: {repaint})")
        self._input_at_ms = self._elapsed_ms()          # armed until Settings paints after it (or the limit)

    def _native(self, event_type, message) -> None:
        if self._expired() or self._native_lines >= self.MAX_NATIVE_LINES:
            return
        if bytes(event_type) not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return
        import ctypes
        from ctypes import wintypes
        msg = wintypes.MSG.from_address(int(message))
        name = _WATCHED_MESSAGES.get(int(msg.message))
        if name is None:
            return
        self._native_lines += 1
        hwnd = int(msg.hWnd or 0)
        target = "settings" if self._widget is not None and hwnd == int(self._widget.winId()) else f"0x{hwnd:x}"
        self._log(f"native {name} to {target} {window_state(self._widget)}")

    def note(self, text: str) -> None:
        """A teardown edge after the reveal (the Studio window's destruction): log the state there, while armed."""
        if self.active:
            self._guarded(lambda: self._expired() or self._log(f"{text} {window_state(self._widget)}"))

    def disarm(self, *_args) -> None:
        if not self.active:
            return
        self.active = False
        self._qt_filter.watch = None
        try:
            import shiboken6
            if self._window is not None and shiboken6.isValid(self._window):
                self._window.removeEventFilter(self._qt_filter)
            if self._widget is not None and shiboken6.isValid(self._widget):
                self._widget.removeEventFilter(self._qt_filter)
            if sys.platform == "win32":
                self._app.removeNativeEventFilter(self._native_filter)
            if shiboken6.isValid(self._qt_filter):
                self._qt_filter.deleteLater()        # never now: this may be its own event
        except RuntimeError:
            pass


class WindowPresence:
    """One concealment of one top-level widget, restored to the same instance."""

    def __init__(self, widget, *, capture_view: Callable[[], object] | None = None,
                 restore_view: Callable[[object], None] | None = None,
                 refresh: Callable[[], None] | None = None) -> None:
        self._widget = widget
        self._capture_view = capture_view
        self._restore_view = restore_view
        self._refresh = refresh
        self.concealed = False
        self._natively_hidden = False
        self._soft_hidden_opacity: float | None = None
        self._geometry = None
        self._view = None
        self.reveal_count = 0
        self.watch: RevealWatch | None = None     # the one-shot input record of the last reveal
        self._forward_pending = False             # revealed beneath a Studio window: comes forward once it is gone

    @property
    def widget(self):
        return self._widget

    def conceal(self) -> None:
        if self.concealed:
            return
        # The last reveal's input record ends here: a concealed Settings receives no input until the next reveal,
        # which arms its own.
        self._end_watch()
        widget = self._widget
        # Window Motion: Settings' open motion still running (a fade-in, a slide) ends first, at full opacity on the
        # settled rect, so the geometry and opacity a soft-hide saves (and its reveal restores) are the final ones and
        # nothing moves or fades while concealed (Spec.md "Window Motion").
        settle = getattr(widget, "settle_window_motion", None)
        if callable(settle):
            try:
                settle()
            except Exception:
                logger.debug("[STUDIO] Settings' window motion could not settle before the conceal", exc_info=True)
        self._geometry = widget.geometry()
        self._view = self._capture_view() if self._capture_view is not None else None
        self._natively_hidden = bool(widget.isVisible()) and _native_show(widget, _SW_HIDE)
        if widget.isVisible() and not self._natively_hidden and sys.platform != "win32":
            self._soft_hidden_opacity = float(widget.windowOpacity())
            widget.setWindowOpacity(0.0)
            widget.move(_OFF_SCREEN, _OFF_SCREEN)
        self.concealed = True
        logger.info("[STUDIO] Settings concealed (native=%s)", self._natively_hidden)

    def reveal(self, *, beneath=None) -> None:
        """Show the same window again, refreshed from canonical state, at its prior place and view.

        ``beneath``: the Studio's window, still on screen (it goes after the reveal). Settings is then shown without
        activation directly beneath it and painted there, and comes forward only in ``bring_forward``, once that
        window is gone: one transition out (see the module note). Without it, Settings comes forward at once.

        Idempotent; every step after the native show is best-effort, so a failing refresh or view restore
        can never keep Settings hidden."""
        if not self.concealed:
            return
        self.concealed = False
        self._forward_pending = beneath is not None
        widget = self._widget
        try:
            import shiboken6
            if not shiboken6.isValid(widget):
                logger.info("[STUDIO] Settings is gone; nothing to reveal")
                return
        except ImportError:
            pass
        try:
            if self._refresh is not None:
                self._refresh()
        except Exception:
            logger.exception("[STUDIO] Settings refresh after the Studio failed")
        native = None
        if self._natively_hidden:
            self._natively_hidden = False
            try:
                native = _native_restore(widget) if beneath is None else _native_show_beneath(widget, beneath)
            except Exception:
                logger.exception("[STUDIO] Native Settings restore failed; falling back to ShowWindow")
                _native_show(widget, _SW_SHOW if beneath is None else _SW_SHOWNOACTIVATE)
            try:
                _native_reexpose(widget)
            except Exception:
                logger.exception("[STUDIO] Settings re-expose after the native show failed")
        if self._soft_hidden_opacity is not None:
            widget.setWindowOpacity(self._soft_hidden_opacity)
            self._soft_hidden_opacity = None
        if self._geometry is not None and widget.geometry() != self._geometry:
            widget.setGeometry(self._geometry)
        if self._restore_view is not None:
            try:
                self._restore_view(self._view)
            except Exception:
                logger.exception("[STUDIO] Settings view restore failed")
        if not widget.isEnabled():
            widget.setEnabled(True)
        if beneath is None and widget.isVisible():
            widget.raise_()
            widget.activateWindow()
        self.reveal_count += 1
        window = widget.windowHandle()
        logger.info("[STUDIO] Settings revealed (qt visible=%s enabled=%s exposed=%s native=%s %s)",
                    widget.isVisible(), widget.isEnabled(), window.isExposed() if window is not None else None, native,
                    "beneath the Studio window" if beneath is not None else "in front")
        self._end_watch()
        if widget.isVisible():                            # a Settings that is not shown can receive no input
            try:
                self.watch = RevealWatch(widget)          # armed first, so it sees the reveal's own repaint
            except Exception:
                logger.exception("[STUDIO] Reveal input watch unavailable")
        self.repaint_revealed()

    @property
    def forward_pending(self) -> bool:
        """Settings waits for a Studio window to go before it comes forward."""
        return self._forward_pending

    def forward_after_covering(self) -> None:
        """A Studio closed before it was revealed: Settings was never concealed (``reveal`` is a no-op), but a Studio
        window on screen covers it, so it still comes forward once that window is gone (``bring_forward``)."""
        if not self.concealed:
            self._forward_pending = True

    def _end_watch(self) -> None:
        watch, self.watch = self.watch, None
        if watch is not None:
            watch.disarm()

    def bring_forward(self) -> None:
        """The Studio window is gone: a Settings revealed beneath it comes to the front, active, and repaints once more
        (``repaint_revealed``). After a reveal that already brought it forward, only the repaint; never while
        concealed (a mode switch keeps Settings concealed for the next Studio)."""
        if self.concealed:
            return
        widget = self._widget
        try:
            import shiboken6
            if widget is None or not shiboken6.isValid(widget):
                return
        except ImportError:
            pass
        if self._forward_pending:
            self._forward_pending = False
            try:
                if widget.isVisible():
                    if sys.platform == "win32":
                        _native_front(widget)
                    widget.raise_()
                    widget.activateWindow()
                logger.info("[STUDIO] Settings brought forward after the Studio window")
            except Exception:
                logger.exception("[STUDIO] Bringing Settings forward failed")
        self.repaint_revealed()

    def repaint_revealed(self) -> None:
        """Repaint the revealed window NOW (synchronously). The native show puts back Settings' last layered picture,
        from before the Studio; a layered window never receives WM_PAINT, and an asynchronous ``update()`` can be
        dropped after the native hide/show (7 Nov field logs: a click 853 ms and 1577 ms after a reveal with no Expose,
        UpdateRequest or Paint since, even with ``update()`` requested). Until something repainted, Settings showed the
        stale picture (the "freeze"); a late repaint swapped it for the current one (a visible jump). ``repaint()``
        paints and flushes the current state inside the reveal. Called at the reveal and when the Studio window is
        gone."""
        widget = self._widget
        try:
            import shiboken6
            if widget is not None and shiboken6.isValid(widget) and widget.isVisible():
                widget.repaint()
        except Exception:
            logger.exception("[STUDIO] Settings repaint failed")


__all__ = ["WindowPresence"]
