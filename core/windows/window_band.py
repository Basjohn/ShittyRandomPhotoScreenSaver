"""A native window's z-order band on Windows: the topmost band or the normal one (R-279).

Windows orders top-level windows in two bands: topmost windows (``WS_EX_TOPMOST``) above every other one. The saver's
display windows are topmost; while a live Settings session is open they move to the normal band, so Settings, the Studio
and the windows they open in other programs (a browser for Gmail's Authorize, Explorer) can come over them, and at the
close they return. The move is native and reversible: no Qt flag changes (the window's Qt hint stays its home state), no
window is re-created, moved, resized or activated.

Elsewhere these report False and change nothing.
"""
from __future__ import annotations

import sys

_GWL_EXSTYLE = -20
_WS_EX_TOPMOST = 0x00000008
_HWND_TOPMOST = -1
_HWND_NOTOPMOST = -2
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_TRIES = 5


def _user32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    return user32


def is_topmost(hwnd: int) -> bool:
    """Whether the native window lies in the topmost band."""
    if sys.platform != "win32" or not hwnd:
        return False
    return bool(_user32().GetWindowLongPtrW(int(hwnd), _GWL_EXSTYLE) & _WS_EX_TOPMOST)


def set_topmost(hwnd: int, topmost: bool) -> bool:
    """Move the native window into the topmost band (at its top) or out of it (to the top of the normal band), with its
    owned windows, as Windows moves them; never moved, resized or activated. True when it is in that band afterwards.

    Windows says yes and leaves the window where it was in about 6 of 100 requests while several programs order their
    windows at once (28 Dec 2026); waiting does not bring the change, asking again does."""
    if sys.platform != "win32" or not hwnd:
        return False
    after = _HWND_TOPMOST if topmost else _HWND_NOTOPMOST
    user32 = _user32()
    for _ in range(_TRIES):
        if not user32.SetWindowPos(int(hwnd), after, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE):
            return False
        if is_topmost(hwnd) == topmost:
            return True
    return False
