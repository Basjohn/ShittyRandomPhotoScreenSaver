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
    user.GetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN]
    user.GetWindowRgn.restype = ctypes.c_int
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


def region_of(hwnd: int) -> tuple[int, int]:
    """What Windows says of a window's region, and its error: 1 empty, 2 or 3 some of it shows, 0 it has none. Windows
    says 0 too when the question itself failed, so that answer counts only when it comes twice: a region that is gone
    stays gone."""
    user, gdi = _apis()
    answer = error = 0
    for _ in range(2):
        region = gdi.CreateRectRgn(0, 0, 0, 0)
        ctypes.set_last_error(0)
        answer = int(user.GetWindowRgn(hwnd, region))
        error = ctypes.get_last_error()
        if region:
            gdi.DeleteObject(region)
        if answer:
            break
    return answer, error
