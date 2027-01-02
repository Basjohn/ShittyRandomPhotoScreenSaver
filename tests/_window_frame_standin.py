"""The core's window frame (``native/core/src/window_frame.cpp``) in Python, until a core that has it is built.

Only tests use it, and it goes with the build of ABI 104: from then on ``frame_core`` hands out the core itself. It has the
module's own entries, so what runs on it runs on the core without a change.
"""
from __future__ import annotations

import ctypes
import math
import sys
import weakref
from types import SimpleNamespace

WM_SIZE, WM_NCDESTROY, WM_NCCALCSIZE, WM_NCHITTEST = 0x0005, 0x0082, 0x0083, 0x0084
WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCLBUTTONDBLCLK = 0x00A0, 0x00A1, 0x00A2, 0x00A3
WM_MOUSEMOVE, WM_NCMOUSELEAVE, HTMAXBUTTON = 0x0200, 0x02A2, 9
LEFT, TOP, RIGHT, BOTTOM = 1, 2, 4, 8


def frame_core():
    """The loaded core, with this in the place of the entries it does not have yet."""
    from rendering.native.loader import NativeCore
    from rendering.quick import bootstrap

    core = bootstrap.native_core()
    if core is None or hasattr(core.module, "window_frame_attach"):
        return core
    return NativeCore(MODULE, core.info)


def whole_overhang(length: int, ratio: float) -> int:
    for step in range(1, 4 * math.ceil(ratio) + 1):
        logical = (length + step) / ratio
        if abs(logical - round(logical)) < 1e-6:
            return step
    return 1


def window_frame_client(window, work, monitor, desktop, bars: int, ratio: float):
    left, top = max(window[0], work[0]), max(window[1], work[1])
    right, bottom = min(window[2], work[2]), min(window[3], work[3])
    if right <= left or bottom <= top:
        return window
    if (left, top, right, bottom) != tuple(monitor):
        return left, top, right, bottom
    if bars:
        return (left + 2 * bool(bars & LEFT), top + 2 * bool(bars & TOP), right - 2 * bool(bars & RIGHT),
                bottom - 2 * bool(bars & BOTTOM))
    down, across = whole_overhang(bottom - top, ratio), whole_overhang(right - left, ratio)
    if top <= desktop[1] and window[1] < top:
        return left, max(window[1], top - down), right, bottom
    if bottom >= desktop[3] and window[3] > bottom:
        return left, top, right, min(window[3], bottom + down)
    if left <= desktop[0] and window[0] < left:
        return max(window[0], left - across), top, right, bottom
    if right >= desktop[2] and window[2] > right:
        return left, top, min(window[2], right + across), bottom
    return left, top - down, right, bottom


def window_frame_hit(client, button, grip: int, corner: int, sizable: bool, x: int, y: int) -> int:
    if sizable:
        edge = (x < client[0] + grip, y < client[1] + grip, x >= client[2] - grip, y >= client[3] - grip)
        near = (x < client[0] + corner, y < client[1] + corner, x >= client[2] - corner, y >= client[3] - corner)
        for side, level, code in ((0, 1, 13), (2, 1, 14), (0, 3, 16), (2, 3, 17)):
            if (edge[level] and near[side]) or (edge[side] and near[level]):
                return code
        for at, code in ((0, 10), (2, 11), (1, 12), (3, 15)):
            if edge[at]:
                return code
    inside = button[0] <= x < button[2] and button[1] <= y < button[3]
    return HTMAXBUTTON if inside else 1


class _Frame:
    def __init__(self, hwnd: int, window, grip: float, corner: float) -> None:
        self.hwnd, self.window, self.grip, self.corner = hwnd, weakref.ref(window), grip, corner
        self.button, self.sizable, self.over, self.held = None, True, False, False


_frames: dict[int, _Frame] = {}
_next = [1]


def _windows():
    from tools import player_window_probe as probe

    return probe


def _valid(held):
    import shiboken6

    found = held() if held is not None else None
    return found if found is not None and shiboken6.isValid(found) else None


def _item(frame: _Frame):
    import shiboken6

    return frame.button if frame.button is not None and shiboken6.isValid(frame.button) else None


def _pointer_at(frame: _Frame, over: bool, held: bool) -> None:
    from PySide6.QtCore import QTimer

    if (frame.over, frame.held) == (over, held):
        return
    frame.over, frame.held = over, held
    if (item := _item(frame)) is not None:
        QTimer.singleShot(0, item, lambda: (item.setProperty("over", over), item.setProperty("held", held)))


def _on_the_button(frame: _Frame, message: int, where: int) -> bool:
    from PySide6.QtCore import QMetaObject, Qt

    there = where == HTMAXBUTTON and _item(frame) is not None
    if message == WM_NCMOUSEMOVE:
        _pointer_at(frame, there, there and frame.held)
        return False
    if message in (WM_NCLBUTTONDOWN, WM_NCLBUTTONDBLCLK):
        if there:
            _pointer_at(frame, True, True)
        return there
    if message == WM_NCLBUTTONUP:
        if there:
            if frame.held:
                QMetaObject.invokeMethod(_item(frame), "clicked", Qt.ConnectionType.QueuedConnection)
            _pointer_at(frame, True, False)
        return there
    _pointer_at(frame, False, False)
    return False


def _client(probe, hwnd: int, rect) -> None:
    monitor, work = probe.monitor_rects(hwnd)
    metric = probe.USER32.GetSystemMetrics
    desktop = (metric(76), metric(77), metric(76) + metric(78), metric(77) + metric(79))
    rect.left, rect.top, rect.right, rect.bottom = window_frame_client(
        (rect.left, rect.top, rect.right, rect.bottom), work, monitor, desktop, 0, probe.USER32.GetDpiForWindow(hwnd) / 96.0)


def _hit(probe, frame: _Frame, where: int) -> int:
    from PySide6.QtCore import QRectF

    client, scale = probe.client_rect(frame.hwnd), probe.USER32.GetDpiForWindow(frame.hwnd) / 96.0
    x, y = ctypes.c_short(where & 0xFFFF).value, ctypes.c_short((where >> 16) & 0xFFFF).value
    item, window, button = _item(frame), _valid(frame.window), (0, 0, 0, 0)
    if item is not None and window is not None and item.isVisible() and item.isEnabled():
        place, ratio = item.mapRectToScene(QRectF(0, 0, item.width(), item.height())), window.devicePixelRatio()
        button = (client[0] + math.floor(place.left() * ratio), client[1] + math.floor(place.top() * ratio),
                  client[0] + math.ceil(place.right() * ratio), client[1] + math.ceil(place.bottom() * ratio))
    return window_frame_hit(client, button, round(frame.grip * scale), round(frame.corner * scale),
                            frame.sizable and not probe.USER32.IsZoomed(frame.hwnd), x, y)


_telling = [False]
#: sizeof(QWindowSystemInterfacePrivate::GeometryChangeEvent) of Qt 6.12: its table, type, flags, accepted, the window's
#: QPointer and two rectangles.
_SIZE_EVENT = 8 + 4 + 4 + 8 + 16 + 16 + 16


def _tell_sizes() -> None:
    if _telling[0]:
        return
    _telling[0] = True
    try:
        for _count in range(16):
            if not (waiting := _QT.peek(2)):            # GeometryChange
                return
            size = ctypes.create_string_buffer(ctypes.string_at(waiting, _SIZE_EVENT), _SIZE_EVENT)
            _QT.remove(waiting)                         # Qt deletes it there
            _QT.process(size)
    finally:
        _telling[0] = False


def _answer(hwnd, message, wparam, lparam, _id, _data):
    probe = _windows()
    frame = next((held for held in _frames.values() if held.hwnd == hwnd), None)
    if frame is None:
        return _QT.next(hwnd, message, wparam, lparam)
    if message == WM_NCCALCSIZE and wparam:
        if probe.USER32.IsZoomed(hwnd):
            _client(probe, hwnd, ctypes.cast(lparam, ctypes.POINTER(ctypes.wintypes.RECT)).contents)
        return 0
    if message == WM_NCHITTEST:
        return _hit(probe, frame, lparam)
    if message in (WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCLBUTTONDBLCLK, WM_NCMOUSELEAVE, WM_MOUSEMOVE):
        if _on_the_button(frame, message, wparam):
            return 0
    if message == WM_SIZE:
        said = _QT.next(hwnd, message, wparam, lparam)
        window = _valid(frame.window)
        if window is not None and window.isVisible():
            _tell_sizes()
        return said
    if message == WM_NCDESTROY:
        _QT.take_off(hwnd, _QT.procedure, 1)
        for handle, held in list(_frames.items()):
            if held is frame:
                del _frames[handle]
    return _QT.next(hwnd, message, wparam, lparam)


class _Qt:
    """The calls of comctl32 and Qt6Gui, made once."""

    def __init__(self) -> None:
        from ctypes import wintypes

        import PySide6

        comctl32 = ctypes.WinDLL("comctl32")
        asked = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        self.next = comctl32.DefSubclassProc
        self.next.restype, self.next.argtypes = ctypes.c_ssize_t, asked
        kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, *asked, ctypes.c_size_t, ctypes.c_size_t)
        self.procedure = kind(_answer)
        self.put_on, self.take_off = comctl32.SetWindowSubclass, comctl32.RemoveWindowSubclass
        self.put_on.argtypes, self.take_off.argtypes = [wintypes.HWND, kind, ctypes.c_size_t, ctypes.c_size_t], [
            wintypes.HWND, kind, ctypes.c_size_t]
        gui = ctypes.WinDLL(str(__import__("pathlib").Path(PySide6.__file__).parent / "Qt6Gui.dll"))
        private = "QWindowSystemInterfacePrivate@@"
        self.peek = gui[f"?peekWindowSystemEvent@{private}SAPEAVWindowSystemEvent@1@W4EventType@1@@Z"]
        self.remove = gui[f"?removeWindowSystemEvent@{private}SAXPEAVWindowSystemEvent@1@@Z"]
        self.process = gui[f"?processWindowSystemEvent@QGuiApplicationPrivate@@SAXPEAVWindowSystemEvent@{private}@Z"]
        self.handle = gui["?handle@QWindow@@QEBAPEAVQPlatformWindow@@XZ"]
        self.handle.restype, self.handle.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
        self.peek.restype, self.peek.argtypes = ctypes.c_void_p, [ctypes.c_int]
        self.remove.restype = self.process.restype = None
        self.remove.argtypes = self.process.argtypes = [ctypes.c_void_p]


_QT: _Qt | None = None


def window_frame_attach(address: int, grip: float, corner: float) -> int:
    global _QT

    import shiboken6
    from PySide6.QtGui import QWindow

    if sys.platform != "win32":
        raise RuntimeError("only a window of Windows' has such a frame")
    _QT = _QT or _Qt()
    window = shiboken6.wrapInstance(address, QWindow)
    if not _QT.handle(address):
        raise RuntimeError("the window has no native window yet: ask for its winId() first")
    hwnd = int(window.winId())
    if any(held.hwnd == hwnd for held in _frames.values()):
        raise RuntimeError("the window has its frame already")
    handle, _next[0] = _next[0], _next[0] + 1
    _frames[handle] = _Frame(hwnd, window, grip, corner)
    _QT.put_on(hwnd, _QT.procedure, 1, 0)
    return handle


def window_frame_button(handle: int, address: int) -> bool:
    import shiboken6
    from PySide6.QtQuick import QQuickItem

    if (frame := _frames.get(handle)) is None:
        return False
    _pointer_at(frame, False, False)
    frame.button = shiboken6.wrapInstance(address, QQuickItem) if address else None
    return True


def window_frame_sizable(handle: int, sizable: bool) -> bool:
    if (frame := _frames.get(handle)) is not None:
        frame.sizable = bool(sizable)
    return frame is not None


def window_frame_detach(handle: int) -> bool:
    if (frame := _frames.pop(handle, None)) is None:
        return False
    _QT.take_off(frame.hwnd, _QT.procedure, 1)
    return True


MODULE = SimpleNamespace(
    window_frame_attach=window_frame_attach, window_frame_button=window_frame_button,
    window_frame_sizable=window_frame_sizable, window_frame_detach=window_frame_detach,
    window_frames_live=lambda: len(_frames), window_frame_client=window_frame_client, window_frame_hit=window_frame_hit)
