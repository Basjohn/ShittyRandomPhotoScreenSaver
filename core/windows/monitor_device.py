"""Which physical monitor a ``QScreen`` shows on now: Windows' interface name of the monitor behind its display device.

``\\\\.\\DISPLAY1`` names an output, not a monitor, and Windows may hand it to another monitor (R-300). The monitor's
interface name stays with the monitor and its connector. Two user32 calls, read on demand.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Any

_EDD_GET_DEVICE_INTERFACE_NAME = 0x00000001
_DISPLAY_DEVICE_ACTIVE = 0x00000001


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32), ("DeviceString", wintypes.WCHAR * 128),
                ("StateFlags", wintypes.DWORD), ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]


def monitor_device(screen: Any) -> str | None:
    """The interface name of the monitor ``screen`` shows on now, or None when Windows does not say."""
    try:
        handle = int(screen.nativeInterface().handle())
    except Exception:
        return None
    if not handle:
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFOEXW)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    info = _MONITORINFOEXW(cbSize=ctypes.sizeof(_MONITORINFOEXW))
    if not user32.GetMonitorInfoW(handle, ctypes.byref(info)):
        return None
    user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_DISPLAY_DEVICEW),
                                           wintypes.DWORD]
    user32.EnumDisplayDevicesW.restype = wintypes.BOOL
    index = 0
    while True:
        device = _DISPLAY_DEVICEW(cb=ctypes.sizeof(_DISPLAY_DEVICEW))
        if not user32.EnumDisplayDevicesW(info.szDevice, index, ctypes.byref(device), _EDD_GET_DEVICE_INTERFACE_NAME):
            return None
        if device.StateFlags & _DISPLAY_DEVICE_ACTIVE and device.DeviceID:
            return str(device.DeviceID)
        index += 1


__all__ = ["monitor_device"]
