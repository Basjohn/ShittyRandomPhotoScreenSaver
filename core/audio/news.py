"""Sleeping until an engine of the audio core has something to say. Its ``event()`` is one of the system's own: set while ``state()``
has anything it has not said yet, and cleared by asking for the state. While a song simply plays, or stands, it stays quiet.

    while wait(engine.event()):
        state = engine.state()

In a Qt program ``notifier(engine.event(), told)`` calls ``told`` instead.
"""
from __future__ import annotations

import sys
from collections.abc import Callable


def wait(event: int, seconds: float | None = None) -> bool:
    """True: there is something to ask for. False: the time was over first. Without a time it sleeps until there is."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        sleep = ctypes.WinDLL("kernel32", use_last_error=True).WaitForSingleObject
        sleep.argtypes, sleep.restype = (wintypes.HANDLE, wintypes.DWORD), wintypes.DWORD
        answer = sleep(event, 0xFFFFFFFF if seconds is None else round(seconds * 1000))
        if answer == 0xFFFFFFFF:
            raise OSError(ctypes.get_last_error(), "this is no event, or its engine is closed")
        return answer == 0

    import select

    waiting = select.poll()
    waiting.register(event, select.POLLIN)
    found = waiting.poll(None if seconds is None else round(seconds * 1000))
    if found and not found[0][1] & select.POLLIN:
        raise OSError("this is no event, or its engine is closed")
    return bool(found)


def notifier(event: int, told: Callable[[], object], parent=None):
    """Qt's own object that calls ``told`` in this thread's event loop while there is something to ask for: again and again
    until the state has been asked for. Keep it, and delete it before the engine is closed: the event goes with that."""
    if sys.platform == "win32":
        from PySide6.QtCore import QWinEventNotifier
        from shiboken6 import VoidPtr

        found = QWinEventNotifier(VoidPtr(event), parent)
    else:
        from PySide6.QtCore import QSocketNotifier

        found = QSocketNotifier(event, QSocketNotifier.Type.Read, parent)
    found.activated.connect(lambda: told())     # without what the signal brings: PySide cannot hand over an event of Windows
    return found
