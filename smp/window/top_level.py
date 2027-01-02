"""What Windows is asked about an ordinary window, and told of it. Device pixels throughout, right and bottom exclusive.

Every call goes through ``ctypes``, which gives Python's lock up while Windows works: a call of Qt's own that sizes a
window may wait for the render thread, and that one for the lock. What changes the window's state is posted, as the
taskbar, Win and an arrow, and the window's menu do it; so every way to a state is the same one.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import NamedTuple

Rect = tuple[int, int, int, int]

#: The styles Windows lists, snaps, maximises and minimises a window by: caption, menu, sizing frame and both buttons.
REAL_STYLES = 0x00C00000 | 0x00080000 | 0x00040000 | 0x00020000 | 0x00010000
_STYLE, _WS_MAXIMIZE = -16, 0x01000000
_NO_Z_NO_ACTIVATE, _NO_MOVE_NO_SIZE, _FRAME_CHANGED = 0x0004 | 0x0010, 0x0001 | 0x0002, 0x0020
_WM_SYSCOMMAND = 0x0112
MINIMISE, MAXIMISE, RESTORE = 0xF020, 0xF030, 0xF120
_SHOW_MAXIMISED, _SHOW_WITHOUT_ACTIVATING, _RESTORES_TO_MAXIMISED = 3, 4, 0x0002
_NEAREST = 2


class _Placement(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT), ("rcNormalPosition", wintypes.RECT)]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


class Monitor(NamedTuple):
    """A monitor as Windows places things on it."""
    whole: Rect
    work: Rect


def _library():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    hwnd, rect = wintypes.HWND, ctypes.POINTER(wintypes.RECT)
    for name, result, arguments in (
            ("GetWindowLongPtrW", ctypes.c_ssize_t, [hwnd, ctypes.c_int]),
            ("SetWindowLongPtrW", ctypes.c_ssize_t, [hwnd, ctypes.c_int, ctypes.c_ssize_t]),
            ("SetWindowPos", wintypes.BOOL, [hwnd, hwnd, *[ctypes.c_int] * 4, wintypes.UINT]),
            ("PostMessageW", wintypes.BOOL, [hwnd, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]),
            ("SendMessageW", ctypes.c_ssize_t, [hwnd, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]),
            ("GetWindowRect", wintypes.BOOL, [hwnd, rect]), ("IsZoomed", wintypes.BOOL, [hwnd]),
            ("IsIconic", wintypes.BOOL, [hwnd]), ("SetForegroundWindow", wintypes.BOOL, [hwnd]),
            ("GetWindowPlacement", wintypes.BOOL, [hwnd, ctypes.POINTER(_Placement)]),
            ("SetWindowPlacement", wintypes.BOOL, [hwnd, ctypes.POINTER(_Placement)]),
            ("MonitorFromRect", wintypes.HANDLE, [rect, wintypes.DWORD]),
            ("GetMonitorInfoW", wintypes.BOOL, [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]),
            ("GetDpiForWindow", wintypes.UINT, [hwnd]), ("GetSystemMetrics", ctypes.c_int, [ctypes.c_int])):
        function = getattr(user32, name)
        function.restype, function.argtypes = result, arguments
    return user32


_user32 = None


def user32():
    global _user32
    _user32 = _user32 or _library()
    return _user32


def _tuple(rect: wintypes.RECT) -> Rect:
    return rect.left, rect.top, rect.right, rect.bottom


def give_real_styles(hwnd: int) -> None:
    """Before the first show. Windows asks for the client area anew with the next placing (``place``)."""
    user32().SetWindowLongPtrW(hwnd, _STYLE, user32().GetWindowLongPtrW(hwnd, _STYLE) | REAL_STYLES)


def styles(hwnd: int) -> int:
    return user32().GetWindowLongPtrW(hwnd, _STYLE) & 0xFFFFFFFF


def place(hwnd: int, rect: Rect) -> None:
    user32().SetWindowPos(hwnd, None, rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1],
                          _NO_Z_NO_ACTIVATE | _FRAME_CHANGED)


def window_rect(hwnd: int) -> Rect:
    rect = wintypes.RECT()
    user32().GetWindowRect(hwnd, ctypes.byref(rect))
    return _tuple(rect)


def is_maximised(hwnd: int) -> bool:
    return bool(user32().IsZoomed(hwnd))


def is_minimised(hwnd: int) -> bool:
    return bool(user32().IsIconic(hwnd))


def scale(hwnd: int) -> float:
    """The window's own, which is its monitor's once Windows has moved it over."""
    return (user32().GetDpiForWindow(hwnd) or 96) / 96.0


def command(hwnd: int, what: int, *, now: bool = False) -> None:
    """``MINIMISE``, ``MAXIMISE`` or ``RESTORE``. ``now``: done when this returns, for what has to come after it."""
    (user32().SendMessageW if now else user32().PostMessageW)(hwnd, _WM_SYSCOMMAND, what, 0)


def bring_forward(hwnd: int) -> None:
    user32().SetForegroundWindow(hwnd)


def monitor_at(rect: Rect) -> Monitor:
    """The monitor with the largest part of ``rect``, or the nearest one."""
    info = _MonitorInfo(ctypes.sizeof(_MonitorInfo))
    handle = user32().MonitorFromRect(ctypes.byref(wintypes.RECT(*rect)), _NEAREST)
    user32().GetMonitorInfoW(handle, ctypes.byref(info))
    return Monitor(_tuple(info.rcMonitor), _tuple(info.rcWork))


def desktop() -> Rect:
    """All monitors together."""
    left, top, width, height = (user32().GetSystemMetrics(index) for index in (76, 77, 78, 79))
    return left, top, left + width, top + height


class Placement(NamedTuple):
    """Where a window stands when it is neither maximised nor minimised, and whether it is maximised (or will be when it
    is no longer minimised): Windows' own record of it, which it keeps through both."""
    normal: Rect
    maximised: bool


def _workspace(rect: Rect) -> tuple[int, int]:
    """Windows counts the one rectangle of a placement from the corner of the work area, not of the monitor."""
    monitor = monitor_at(rect)
    return monitor.work[0] - monitor.whole[0], monitor.work[1] - monitor.whole[1]


def placement(hwnd: int) -> Placement:
    held = _Placement(ctypes.sizeof(_Placement))
    user32().GetWindowPlacement(hwnd, ctypes.byref(held))
    rect = _tuple(held.rcNormalPosition)
    x, y = _workspace(rect)
    maximised = held.showCmd == _SHOW_MAXIMISED or bool(is_minimised(hwnd) and held.flags & _RESTORES_TO_MAXIMISED)
    return Placement((rect[0] + x, rect[1] + y, rect[2] + x, rect[3] + y), maximised)


def put(hwnd: int, where: Placement) -> None:
    """That place and that state in one step, from whatever state it is in. Maximising activates a window; the other does
    not. A window that comes to a monitor of another scale is sized by Windows for that scale, so its size is set again."""
    x, y = _workspace(where.normal)
    left, top, right, bottom = where.normal
    held = _Placement(ctypes.sizeof(_Placement), 0, _SHOW_MAXIMISED if where.maximised else _SHOW_WITHOUT_ACTIVATING,
                      wintypes.POINT(-1, -1), wintypes.POINT(-1, -1),
                      wintypes.RECT(left - x, top - y, right - x, bottom - y))
    user32().SetWindowPlacement(hwnd, ctypes.byref(held))
    if not where.maximised and window_rect(hwnd) != where.normal:
        place(hwnd, where.normal)


def no_longer_maximised(hwnd: int) -> None:
    """Without a step in between that would be seen: the next ``place`` decides where it stands."""
    user32().SetWindowLongPtrW(hwnd, _STYLE, user32().GetWindowLongPtrW(hwnd, _STYLE) & ~_WS_MAXIMIZE)


__all__ = ["MAXIMISE", "MINIMISE", "Monitor", "Placement", "REAL_STYLES", "RESTORE", "Rect", "bring_forward", "command",
           "desktop", "give_real_styles", "is_maximised", "is_minimised", "monitor_at", "no_longer_maximised", "place",
           "placement", "put", "scale", "styles", "user32", "window_rect"]
