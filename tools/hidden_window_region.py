"""Checked empty-region ownership for Windows tools; nothing creates or shows a window here."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from functools import lru_cache


@lru_cache(maxsize=1)
def _apis():
    if sys.platform != "win32":
        raise RuntimeError("hidden window regions require Windows; refusing an unguarded show")
    user = ctypes.WinDLL("user32", use_last_error=True)
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)
    gdi.CreateRectRgn.argtypes = [ctypes.c_int] * 4
    gdi.CreateRectRgn.restype = wintypes.HRGN
    user.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    user.SetWindowRgn.restype = ctypes.c_int
    gdi.DeleteObject.argtypes = [wintypes.HANDLE]
    gdi.DeleteObject.restype = wintypes.BOOL
    return user, gdi


def set_empty_region(hwnd: int) -> None:
    """Clip every pixel before show. Windows owns an assigned region; failures retain caller ownership.

    Raises on creation, assignment or cleanup failure so callers cannot proceed to show/queue a window.
    An interrupted native call has ambiguous ownership: preserve its exception and leave reclamation to Windows
    or child-process exit, rather than risk deleting a region already assigned to the window.
    """
    if not hwnd:
        raise RuntimeError("cannot guard a hidden window without a native handle")
    user, gdi = _apis()
    region = gdi.CreateRectRgn(0, 0, 0, 0)
    if not region:
        raise OSError(ctypes.get_last_error(), "CreateRectRgn failed; refusing hidden window show")
    assigned = user.SetWindowRgn(hwnd, region, False)
    if not assigned:
        error = ctypes.get_last_error()
        if not gdi.DeleteObject(region):
            raise OSError(error, "SetWindowRgn failed and DeleteObject failed; refusing hidden window show")
        raise OSError(error, "SetWindowRgn failed; refusing hidden window show")
