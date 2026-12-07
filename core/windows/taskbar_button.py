"""A taskbar button for an owned window on Windows (``WS_EX_APPWINDOW``).

The shell gives a window a taskbar button (and an Alt+Tab entry) when it is shown, if it is unowned and not a tool
window, or if it carries ``WS_EX_APPWINDOW``. Settings and the Studios are owned by a display window during a live
session (``ui/settings_owner``), so without the style they have no button: with the displays out of the topmost band
while paused, a Settings or Studio window lost behind another program could not be reached again (operator, 7 Dec).
The display windows are tool windows and never take the style: the saver itself never has a taskbar presence.

Qt never sets the style and rewrites a window's extended style whenever one of its flags changes, so the owner sets it
again at every show (``ui/settings_owner``). Elsewhere these report False and change nothing.
"""
from __future__ import annotations

import sys

_GWL_EXSTYLE = -20
_WS_EX_APPWINDOW = 0x00040000
_WS_EX_TOOLWINDOW = 0x00000080


def _user32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    return user32


def has_taskbar_button_style(hwnd: int) -> bool:
    """Whether the native window carries ``WS_EX_APPWINDOW``."""
    if sys.platform != "win32" or not hwnd:
        return False
    return bool(_user32().GetWindowLongPtrW(int(hwnd), _GWL_EXSTYLE) & _WS_EX_APPWINDOW)


def give_taskbar_button(hwnd: int) -> bool:
    """Add ``WS_EX_APPWINDOW`` to the native window (nothing else of its style changes). Takes effect at its next show,
    as the shell reads it then. A tool window (``WS_EX_TOOLWINDOW``: the display windows, a test's off-screen window)
    never takes it. True when the window carries it afterwards."""
    if sys.platform != "win32" or not hwnd:
        return False
    user32 = _user32()
    style = user32.GetWindowLongPtrW(int(hwnd), _GWL_EXSTYLE)
    if style & _WS_EX_TOOLWINDOW:
        return False
    if not style & _WS_EX_APPWINDOW:
        user32.SetWindowLongPtrW(int(hwnd), _GWL_EXSTYLE, style | _WS_EX_APPWINDOW)
    return has_taskbar_button_style(hwnd)
