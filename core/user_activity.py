"""The user's activity anywhere on the PC, for AUTO-PAUSE (``engine.auto_pause``): how long they have been idle
(decision 18 of ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``) and, while an automatic pause holds, their next
input (``watch_user_activity``; decision 20, ``core.windows.input_activity``).

The idle time is asked once per idle deadline, never between deadlines, and the next input is told, never asked for: no
timer, no thread, no polling here.

* **Windows:** the session's last keyboard or mouse input (``GetLastInputInfo``, against ``GetTickCount``; both wrap
  every 49.7 days, so their difference is taken modulo 2**32), or 0 while any app holds the display on (the
  ``ES_DISPLAY_REQUIRED`` flag of ``CallNtPowerInformation(SystemExecutionState)``; games and video players hold it,
  which covers controller play). SRPSS itself never holds a display request (``tests/test_auto_pause.py`` guards it).
* **Other platforms:** the explicit inert path, ``None``: the idle pause keeps the saver-window movement stamp until a
  platform gets its own probe (Current_Plan, Linux compatibility).
"""
from __future__ import annotations

import ctypes
import os
from typing import Callable

from core.logging.logger import get_logger

logger = get_logger(__name__)

ES_DISPLAY_REQUIRED = 0x00000002
SYSTEM_EXECUTION_STATE = 16            # POWER_INFORMATION_LEVEL.SystemExecutionState

_probe: Callable[[], float | None] | None = None


def _windows_probe() -> Callable[[], float | None]:
    """Bind the three calls once; the returned probe makes two of them (about 10 us)."""
    from ctypes import wintypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    powrprof = ctypes.WinDLL("powrprof")
    get_last_input_info = user32.GetLastInputInfo
    get_last_input_info.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    get_last_input_info.restype = wintypes.BOOL
    get_tick_count = kernel32.GetTickCount
    get_tick_count.argtypes = []
    get_tick_count.restype = wintypes.DWORD
    power_information = powrprof.CallNtPowerInformation
    power_information.argtypes = [ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG]
    power_information.restype = ctypes.c_long
    info = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    state = wintypes.ULONG(0)

    def probe() -> float | None:
        state.value = 0
        if power_information(SYSTEM_EXECUTION_STATE, None, 0, ctypes.byref(state), ctypes.sizeof(state)) == 0 and (
                state.value & ES_DISPLAY_REQUIRED):
            return 0.0                  # an app keeps the display on: a game, a video, controller play
        if not get_last_input_info(ctypes.byref(info)):
            return None
        return ((int(get_tick_count()) - int(info.dwTime)) & 0xFFFFFFFF) / 1000.0

    return probe


def _inert_probe() -> None:
    return None


def system_idle_seconds() -> float | None:
    """Seconds since the user's last activity anywhere on the PC (0 while an app holds the display on), or ``None``
    when the platform cannot say (any platform but Windows, or a failed call)."""
    global _probe
    if _probe is None:
        _probe = _inert_probe
        if os.name == "nt":
            try:
                _probe = _windows_probe()
            except Exception:
                logger.warning("[PLATFORM] The PC's idle time is unavailable: the idle pause counts the saver's own "
                               "input only", exc_info=True)
        else:
            logger.info("[PLATFORM] No PC-wide idle probe on %s: the idle pause counts the saver's own input only",
                        os.name)
    try:
        return _probe()
    except Exception:
        logger.debug("[PLATFORM] The idle probe failed", exc_info=True)
        return None


def can_watch_user_activity() -> bool:
    """Whether this platform tells the next input anywhere on the PC (Windows so far)."""
    return os.name == "nt"


def watch_user_activity(on_input: Callable[[], bool]):
    """Tell ``on_input`` each mouse or keyboard use anywhere on the PC, on this thread, until it answers True (taken);
    the returned watch's ``cancel`` ends it. None when the platform cannot say, or refused."""
    if not can_watch_user_activity():
        logger.info("[PLATFORM] No PC-wide input notice on %s: Auto-Resume On Activity does nothing", os.name)
        return None
    from core.windows.input_activity import WindowsInputActivityWatch

    watch = WindowsInputActivityWatch(on_input)
    return watch if watch.start() else None


__all__ = ["ES_DISPLAY_REQUIRED", "can_watch_user_activity", "system_idle_seconds", "watch_user_activity"]
