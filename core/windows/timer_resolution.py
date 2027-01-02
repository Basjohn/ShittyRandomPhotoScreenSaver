"""Windows' timer resolution for a program of ours that draws: 1 ms from ``hold`` to ``release``.

The default is about 15.6 ms, which makes timers fall together and frames come unevenly.

Windows 11 may stop honouring the request while it deems the process invisible or inaudible (documented for
timeBeginPeriod; observed 12 Dec: hidden runs went over to 15.6 ms ticks and stayed there, so Qt Quick's 5 ms
update-request timer fired on those ticks: ~50 frames a second, a quarter of them 31 ms late). The process opts out
of that power throttling, so the request is always honoured: ProcessPowerThrottling with
PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION controlled and cleared. It keeps the app's own 1 ms request in force;
it changes no cadence, pacing or presentation.
"""
from __future__ import annotations

import ctypes
import sys

from core.logging.logger import get_logger

logger = get_logger(__name__)

_winmm = None                                    # set while the request stands
_PROCESS_POWER_THROTTLING = 4                    # PROCESS_INFORMATION_CLASS.ProcessPowerThrottling
_POWER_THROTTLING_CURRENT_VERSION = 1
_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION = 0x4


class _PowerThrottlingState(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_uint32), ("ControlMask", ctypes.c_uint32), ("StateMask", ctypes.c_uint32)]


def _keep_when_invisible() -> bool:
    """Opt this process out of Windows 11's timer-resolution throttling (see above). True when Windows accepted it;
    earlier Windows refuses the flag and keeps honouring the request anyway."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)   # its own prototypes, not windll's shared ones
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    set_information = kernel32.SetProcessInformation
    set_information.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    set_information.restype = ctypes.c_int
    state = _PowerThrottlingState(_POWER_THROTTLING_CURRENT_VERSION, _POWER_THROTTLING_IGNORE_TIMER_RESOLUTION, 0)
    return bool(set_information(kernel32.GetCurrentProcess(), _PROCESS_POWER_THROTTLING, ctypes.byref(state),
                                ctypes.sizeof(state)))


def hold(resolution_ms: int = 1) -> bool:
    """Ask for it. True: it is granted (or was before); elsewhere than on Windows there is nothing to ask."""
    global _winmm
    if sys.platform != "win32":
        return False
    if _winmm is not None:
        return True
    try:
        winmm = ctypes.windll.winmm
        if winmm.timeBeginPeriod(resolution_ms) != 0:           # TIMERR_NOERROR
            return False
    except Exception as exc:
        logger.debug("[TIMER] The timer resolution could not be asked for: %s", exc)
        return False
    _winmm = winmm
    try:
        kept = _keep_when_invisible()
    except Exception as exc:
        kept = False
        logger.debug("[TIMER] The opt-out from timer throttling failed: %s", exc)
    logger.info("[TIMER] Timer resolution kept while the app is invisible: %s", kept)
    return True


def release(resolution_ms: int = 1) -> bool:
    """Give back what ``hold`` was granted. True: there was something to give back, and it is."""
    global _winmm
    if _winmm is None:
        return False
    try:
        _winmm.timeEndPeriod(resolution_ms)
    except Exception as exc:
        logger.debug("[TIMER] The timer resolution could not be given back: %s", exc)
        return False
    _winmm = None
    return True
