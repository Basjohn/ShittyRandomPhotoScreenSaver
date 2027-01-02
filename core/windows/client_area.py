"""A window's client area as Windows has it now, in device pixels.

Qt keeps a window's size in whole logical pixels, and at a fractional scale several sizes share one: at 150 % a window of
1201 pixels and one of 1202 are both 801 wide. A swap chain is made for this area to the pixel, so whoever has to know a
window's pixels before its next frame asks here (``rendering.native.composite.coming_window_pixels``).

Elsewhere nothing is known and None comes back.
"""
from __future__ import annotations

import functools
import sys


@functools.cache
def _get_client_rect():
    import ctypes
    from ctypes import wintypes

    call = ctypes.WinDLL("user32").GetClientRect          # its own handle: nobody else's argument types
    call.argtypes, call.restype = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL
    return call, wintypes.RECT, ctypes.byref


def client_pixels(hwnd: int) -> tuple[int, int] | None:
    """(width, height), ``(0, 0)`` for a window without an inside; None for no window, or on another platform."""
    if sys.platform != "win32" or not hwnd:
        return None
    call, rect_type, byref = _get_client_rect()
    rect = rect_type()
    if not call(int(hwnd), byref(rect)):
        return None
    return int(rect.right), int(rect.bottom)


__all__ = ["client_pixels"]
