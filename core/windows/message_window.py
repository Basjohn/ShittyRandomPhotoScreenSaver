"""A window with a Python window procedure that nobody sees (Windows): one that hears messages and nothing else, and one that
hears what Windows tells every program.

Windows delivers some notices only to a window: the console display's state (``display_power_notifier``), input anywhere
on the PC (``input_activity``). A message-only window (``HWND_MESSAGE``) has no pixels, takes no input of its own, sits
on no desktop and depends on no display runtime, so it lives exactly as long as its owner. Its messages arrive on the
thread that opened it, through that thread's ordinary message pump (Qt's GUI event loop): no polling, no waiting, no
timer.

It hears nothing that Windows tells all programs: that the session ends, that the PC goes to sleep, that an installer wants the
program closed. For those a window has to stand among the others: ``HiddenTopLevelWindow`` does and is never shown.

Windows-only; it still imports elsewhere, since the ctypes symbols are resolved only at ``open``.
"""
from __future__ import annotations

import ctypes
import itertools
import os
import sys
from collections.abc import Callable
from ctypes import wintypes

from core.logging.logger import get_logger

logger = get_logger(__name__)

HWND_MESSAGE = -3

_instance_serial = itertools.count(1)

if sys.platform == "win32":
    _LRESULT = ctypes.c_ssize_t
    _WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class _WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", _WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]


def _user32():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = _LRESULT
    user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    user32.RegisterClassW.restype = wintypes.ATOM
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    return user32


class MessageOnlyWindow:
    """``on_message(message, wparam, lparam)`` answers the messages it knows with a number and every other with None,
    which Windows' own procedure then handles. ``user32`` is the owner's to declare further calls on (while open).
    Never ``close`` it from inside ``on_message``: the window's procedure is still running."""

    _PARENT, _STYLE = HWND_MESSAGE, 0

    def __init__(self, class_prefix: str, on_message: Callable[[int, int, int], int | None], *, label: str) -> None:
        self._on_message = on_message
        self._label = label
        self._class_name = f"{class_prefix}_{os.getpid()}_{next(_instance_serial)}"
        self._hwnd = None
        self._instance = None
        self._wndproc = None          # the ctypes thunk must outlive the window
        self.user32 = None

    @property
    def hwnd(self) -> int:
        return int(self._hwnd or 0)

    def open(self) -> bool:
        if self._hwnd:
            return True
        user32 = self.user32 = _user32()
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        self._instance = kernel32.GetModuleHandleW(None)
        self._wndproc = _WNDPROC(self._procedure)
        window_class = _WNDCLASSW()
        window_class.lpfnWndProc = self._wndproc
        window_class.hInstance = self._instance
        window_class.lpszClassName = self._class_name
        if not user32.RegisterClassW(ctypes.byref(window_class)):
            logger.warning("%s RegisterClassW failed error=%s", self._label, ctypes.get_last_error())
            self._wndproc = self.user32 = None
            return False
        hwnd = user32.CreateWindowExW(0, self._class_name, self._class_name, self._STYLE, 0, 0, 0, 0,
                                      wintypes.HWND(self._PARENT), None, self._instance, None)
        if not hwnd:
            logger.warning("%s Message window creation failed error=%s", self._label, ctypes.get_last_error())
            user32.UnregisterClassW(self._class_name, self._instance)
            self._wndproc = self.user32 = None
            return False
        self._hwnd = hwnd
        return True

    def close(self) -> None:
        hwnd, self._hwnd = self._hwnd, None
        if hwnd:
            self.user32.DestroyWindow(hwnd)
            self.user32.UnregisterClassW(self._class_name, self._instance)
        self._wndproc = self.user32 = None

    def _procedure(self, hwnd, message, wparam, lparam):
        try:
            answer = self._on_message(int(message), int(wparam or 0), int(lparam or 0))
        except Exception:
            # A window procedure must never raise into the native pump.
            logger.exception("%s Message handling failed", self._label)
            answer = None
        if answer is not None:
            return int(answer)
        return self.user32.DefWindowProcW(hwnd, message, wparam, lparam)


class HiddenTopLevelWindow(MessageOnlyWindow):
    """The same among the other programs' windows, without size and never shown: no taskbar button, no place in Alt+Tab. Windows
    tells it what it tells every program."""

    _PARENT, _STYLE = 0, 0x80000000          # WS_POPUP: no frame either


__all__ = ["HWND_MESSAGE", "HiddenTopLevelWindow", "MessageOnlyWindow"]
