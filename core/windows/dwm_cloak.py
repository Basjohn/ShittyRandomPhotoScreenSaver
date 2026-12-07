"""DWM cloaking of one top-level window (the Studio's content-ready reveal, ``Docs/Reference/Visualizer_Studio.md``).

A cloaked window is shown, laid out and rendered as usual, but DWM composes nothing of it: not its content, not its
backdrop. Uncloaking puts its latest presented picture on screen at once. Windows 8 and later; elsewhere (or when the
call is refused) nothing is cloaked and the caller shows the window as before.
"""
from __future__ import annotations

import sys

from core.logging.logger import get_logger

logger = get_logger(__name__)

_DWMWA_CLOAK = 13


def set_cloaked(hwnd: int, cloaked: bool) -> bool:
    """Cloak (or uncloak) ``hwnd``. True only when DWM accepted the request."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        import ctypes
        import ctypes.wintypes

        value = ctypes.c_int(1 if cloaked else 0)
        result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.wintypes.HWND(int(hwnd)), ctypes.wintypes.DWORD(_DWMWA_CLOAK), ctypes.byref(value),
            ctypes.wintypes.DWORD(ctypes.sizeof(value)))
    except Exception:
        logger.debug("[DWM] Cloak request failed", exc_info=True)
        return False
    if int(result) != 0:
        logger.debug("[DWM] Cloak request refused hr=0x%08x", int(result) & 0xFFFFFFFF)
        return False
    return True


__all__ = ["set_cloaked"]
