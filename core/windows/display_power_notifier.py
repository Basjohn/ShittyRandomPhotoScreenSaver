"""Windows console display power notifications through one message-only window.

``RegisterPowerSettingNotification(GUID_CONSOLE_DISPLAY_STATE)`` makes Windows send
``WM_POWERBROADCAST`` / ``PBT_POWERSETTINGCHANGE`` to the registered window whenever the
console display turns off (0), on (1) or dims (2), and once immediately with the current
state. The window is message-only (``core.windows.message_window``) and does not depend on any
display runtime generation, so it lives as long as its process-scoped owner
(``core.display_power.DisplayPowerAuthority``).

The notification is delivered on the thread that created the window, through that
thread's ordinary message pump (Qt's GUI event loop). The notifier never polls, waits or runs a
timer; ``read_console_display_state`` (for tools) pumps one short wait for the state sent at registration. Windows exposes no per-monitor equivalent: this is the console (session) display
state, which follows the power plan's "turn off the display" and the monitor-power
broadcast. A monitor switched off at its own button usually disappears from the topology
instead (handled by the display reconciler through binding loss).

Windows-only: callers select it with ``sys.platform == "win32"``; this module still
imports elsewhere because ctypes Windows symbols are resolved only when started.
"""
from __future__ import annotations

import ctypes
import time
from collections.abc import Callable
from ctypes import wintypes

from core.logging.logger import get_logger
from core.windows.message_window import MessageOnlyWindow

logger = get_logger(__name__)

WM_POWERBROADCAST = 0x0218
PBT_POWERSETTINGCHANGE = 0x8013
DEVICE_NOTIFY_WINDOW_HANDLE = 0x0

CONSOLE_DISPLAY_OFF = 0
CONSOLE_DISPLAY_ON = 1
CONSOLE_DISPLAY_DIMMED = 2

# Class names carry this prefix so diagnostics (tools/visualizer_live_check.py --display-off)
# can find this process's window and inject the real message through the real procedure.
WINDOW_CLASS_PREFIX = "SRPSSDisplayPower"


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(data1: int, data2: int, data3: int, data4: tuple[int, ...]) -> GUID:
    return GUID(data1, data2, data3, (ctypes.c_ubyte * 8)(*data4))


# {6FE69556-704A-47A0-8F24-C28D936FDA47}
GUID_CONSOLE_DISPLAY_STATE = _guid(0x6FE69556, 0x704A, 0x47A0, (0x8F, 0x24, 0xC2, 0x8D, 0x93, 0x6F, 0xDA, 0x47))


# {5D3E9A59-E9D5-4B00-A6BD-FF34FF516548}: 0 the mains, 1 the battery, 2 a UPS (``core.power_source``)
GUID_ACDC_POWER_SOURCE = _guid(0x5D3E9A59, 0xE9D5, 0x4B00, (0xA6, 0xBD, 0xFF, 0x34, 0xFF, 0x51, 0x65, 0x48))


class POWERBROADCAST_SETTING(ctypes.Structure):
    """The fixed-size form of the payload Windows sends for a DWORD setting."""

    _fields_ = [
        ("PowerSetting", GUID),
        ("DataLength", wintypes.DWORD),
        ("Data", wintypes.DWORD),
    ]


def display_state_payload(state: int, *, setting: GUID | None = None) -> POWERBROADCAST_SETTING:
    """The exact ``lParam`` structure Windows sends for a console display state (tests and probes)."""

    return POWERBROADCAST_SETTING(setting or GUID_CONSOLE_DISPLAY_STATE, 4, int(state))


def parse_console_display_state(wparam: int, lparam: int, wanted: GUID = GUID_CONSOLE_DISPLAY_STATE) -> int | None:
    """Return the console display state (or ``wanted``'s) carried by one ``WM_POWERBROADCAST``, or None."""

    if int(wparam) != PBT_POWERSETTINGCHANGE or not lparam:
        return None
    setting = ctypes.cast(ctypes.c_void_p(int(lparam)), ctypes.POINTER(POWERBROADCAST_SETTING)).contents
    if bytes(setting.PowerSetting) != bytes(wanted) or setting.DataLength < 4:
        return None
    return int(setting.Data)


class WindowsDisplayPowerNotifier:
    """Own one message-only window registered for the console display state."""

    name = "windows_console_display_state"
    #: The one setting it is registered for (``core.power_source`` has another).
    setting, window_class, label = GUID_CONSOLE_DISPLAY_STATE, WINDOW_CLASS_PREFIX, "[DISPLAY_POWER]"

    def __init__(self, on_state: Callable[[int], None]) -> None:
        if not callable(on_state):
            raise TypeError("display power notifier needs a state callback")
        self._on_state = on_state
        self._window = MessageOnlyWindow(self.window_class, self._on_message, label=self.label)
        self._registration = None
        self.received = 0

    @property
    def hwnd(self) -> int:
        return self._window.hwnd

    @property
    def registered(self) -> bool:
        return bool(self._registration)

    def start(self) -> bool:
        if self._window.hwnd:
            return self.registered
        if not self._window.open():
            return False
        user32 = self._window.user32
        user32.RegisterPowerSettingNotification.argtypes = [wintypes.HANDLE, ctypes.POINTER(GUID), wintypes.DWORD]
        user32.RegisterPowerSettingNotification.restype = wintypes.HANDLE
        user32.UnregisterPowerSettingNotification.argtypes = [wintypes.HANDLE]
        registration = user32.RegisterPowerSettingNotification(
            self._window.hwnd, ctypes.byref(self.setting), DEVICE_NOTIFY_WINDOW_HANDLE)
        if not registration:
            logger.warning("%s RegisterPowerSettingNotification failed error=%s", self.label, ctypes.get_last_error())
            self.close()
            return False
        self._registration = registration
        logger.info("%s Registered for %s (hwnd=%#x)", self.label, self.name, self._window.hwnd)
        return True

    def close(self) -> None:
        registration, self._registration = self._registration, None
        if registration:
            if not self._window.user32.UnregisterPowerSettingNotification(registration):
                logger.warning("%s UnregisterPowerSettingNotification failed error=%s", self.label,
                               ctypes.get_last_error())
        hwnd = self._window.hwnd
        self._window.close()
        if hwnd:
            logger.info("%s Unregistered from %s (hwnd=%#x)", self.label, self.name, hwnd)

    def _on_message(self, message: int, wparam: int, lparam: int) -> int | None:
        if message != WM_POWERBROADCAST:
            return None
        state = parse_console_display_state(wparam, lparam, self.setting)
        if state is None:
            return None
        self.received += 1
        self._on_state(state)
        return 1


def read_console_display_state(timeout_s: float = 1.0) -> int | None:
    """The console display state now (``CONSOLE_DISPLAY_*``), or None when Windows sent none within ``timeout_s``.

    Windows sends the current state at registration, so this registers one notifier, pumps its messages until that
    first state arrives (a few milliseconds) and closes it."""
    states: list[int] = []
    notifier = WindowsDisplayPowerNotifier(states.append)
    if not notifier.start():
        return None
    try:
        user32, message = ctypes.WinDLL("user32"), wintypes.MSG()
        deadline = time.monotonic() + timeout_s
        while not states and time.monotonic() < deadline:
            while user32.PeekMessageW(ctypes.byref(message), wintypes.HWND(notifier.hwnd), 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
            if not states:
                time.sleep(0.005)
    finally:
        notifier.close()
    return states[-1] if states else None


__all__ = [
    "CONSOLE_DISPLAY_DIMMED",
    "CONSOLE_DISPLAY_OFF",
    "CONSOLE_DISPLAY_ON",
    "GUID_ACDC_POWER_SOURCE",
    "GUID_CONSOLE_DISPLAY_STATE",
    "PBT_POWERSETTINGCHANGE",
    "POWERBROADCAST_SETTING",
    "WINDOW_CLASS_PREFIX",
    "WM_POWERBROADCAST",
    "WindowsDisplayPowerNotifier",
    "display_state_payload",
    "parse_console_display_state",
    "read_console_display_state",
]
