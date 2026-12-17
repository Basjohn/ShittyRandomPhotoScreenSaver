"""The next mouse or keyboard use anywhere on the PC, told by Windows as it happens (Auto-Resume On Activity, decision
20 of ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``; its platform choice is ``core.user_activity``).

``RegisterRawInputDevices`` with ``RIDEV_INPUTSINK`` makes Windows post ``WM_INPUT`` to one message-only window for
every mouse and keyboard event of this desktop, whatever window has the focus. Nothing comes while nobody touches them,
so a watch over an idle PC costs nothing: no timer, no thread, no polling. It ends at the first input its owner takes,
so a moving mouse never streams into a running saver.

Only the arrival counts. The message's contents (``GetRawInputData``: the key, the movement) are never read. Windows
sends nothing while another desktop has the input (the lock screen) or an elevated window is in front.
"""
from __future__ import annotations

import ctypes
from collections.abc import Callable
from ctypes import wintypes

from core.logging.logger import get_logger
from core.windows.message_window import MessageOnlyWindow

logger = get_logger(__name__)

WM_INPUT = 0x00FF
RIDEV_REMOVE = 0x00000001
RIDEV_INPUTSINK = 0x00000100
_GENERIC_DESKTOP, _MOUSE, _KEYBOARD = 0x01, 0x02, 0x06

WINDOW_CLASS_PREFIX = "SRPSSInputActivity"


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


class WindowsInputActivityWatch:
    """``on_input()`` runs on the thread that started the watch, for each input, until it answers True (taken): the watch
    then hears no more. ``cancel`` ends it and closes its window; never call it from inside ``on_input``."""

    def __init__(self, on_input: Callable[[], bool]) -> None:
        self._on_input = on_input
        self._window = MessageOnlyWindow(WINDOW_CLASS_PREFIX, self._on_message, label="[INPUT_ACTIVITY]")
        self._listening = False

    @property
    def hwnd(self) -> int:
        return self._window.hwnd

    @property
    def listening(self) -> bool:
        return self._listening

    def start(self) -> bool:
        if not self._window.open():
            return False
        self._listening = self._register(RIDEV_INPUTSINK, self._window.hwnd)
        if not self._listening:
            logger.warning("[INPUT_ACTIVITY] RegisterRawInputDevices failed error=%s", ctypes.get_last_error())
            self._window.close()
        return self._listening

    def cancel(self) -> None:
        self._stop_listening()
        self._window.close()

    def _register(self, flags: int, target: int | None) -> bool:
        register = self._window.user32.RegisterRawInputDevices
        register.argtypes = [ctypes.POINTER(_RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
        register.restype = wintypes.BOOL
        devices = (_RAWINPUTDEVICE * 2)(*(_RAWINPUTDEVICE(_GENERIC_DESKTOP, usage, flags, target)
                                          for usage in (_MOUSE, _KEYBOARD)))
        return bool(register(devices, len(devices), ctypes.sizeof(_RAWINPUTDEVICE)))

    def _stop_listening(self) -> None:
        if not self._listening:
            return
        self._listening = False
        if not self._register(RIDEV_REMOVE, None):
            logger.warning("[INPUT_ACTIVITY] The raw input registration did not end error=%s", ctypes.get_last_error())

    def _on_message(self, message: int, _wparam: int, _lparam: int) -> None:
        if message == WM_INPUT and self._listening and self._on_input():
            self._stop_listening()      # what is still queued finds nobody listening
        return None                     # Windows' own procedure frees the input


__all__ = ["WINDOW_CLASS_PREFIX", "WM_INPUT", "WindowsInputActivityWatch"]
