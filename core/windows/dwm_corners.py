"""Windows 11's own rounded window corners, for our frameless Settings and Studio windows.

Their blur (``dwm_blur``, AccentPolicy) fills the window's whole rectangle: no region, mask or painting of ours clips
it, so a corner we only paint round shows square blur outside the curve. The compositor's own rounding does clip it,
with everything else in the window, and smooths the edge. Microsoft's guidance excludes layered windows from it; ours
are layered and are rounded all the same (measured 22 Dec 2026, ``Docs/Architecture/Settings_Theme_Architecture.md``).
The radius is Windows' and cannot be chosen. Windows squares a maximised or snapped window itself.
"""
from __future__ import annotations

import ctypes
import sys

from core.logging.logger import get_logger

logger = get_logger(__name__)

SYSTEM_CORNER_RADIUS = 8.0      # logical px (DWMWCP_ROUND)

_FIRST_BUILD = 22000            # Windows 11
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_BORDER_COLOR = 34
_DWMWCP_DONOTROUND = 1
_DWMWCP_ROUND = 2
_DWMWA_COLOR_NONE = 0xFFFFFFFE  # no line of Windows' own round the window: the edge is ours


def system_rounds_corners() -> bool:
    """Whether this system clips a window's corners itself (Windows 11 and later)."""
    return sys.platform == "win32" and sys.getwindowsversion().build >= _FIRST_BUILD


def round_window(hwnd: int, rounded: bool = True) -> bool:
    """Have Windows round ``hwnd`` (or keep it square, for our own manual maximise). True when it took the request."""
    if not system_rounds_corners():
        return False
    try:
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        set_attribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        set_attribute.restype = ctypes.c_long
        for attribute, value in ((_DWMWA_WINDOW_CORNER_PREFERENCE, _DWMWCP_ROUND if rounded else _DWMWCP_DONOTROUND),
                                 (_DWMWA_BORDER_COLOR, _DWMWA_COLOR_NONE)):
            result = set_attribute(int(hwnd), attribute, ctypes.byref(ctypes.c_uint(value)), 4)
            if result:
                logger.warning("Window corners not rounded by Windows (attribute %d: 0x%08x)", attribute,
                               result & 0xFFFFFFFF)
                return False
        return True
    except Exception:
        logger.debug("Window corner request failed", exc_info=True)
        return False


__all__ = ["SYSTEM_CORNER_RADIUS", "round_window", "system_rounds_corners"]
