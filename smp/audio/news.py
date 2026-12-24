"""Sleeping until the player's engine has something to say. Its ``event()`` is one of the system's own: set while ``state()``
has anything it has not said yet, and cleared by asking for the state. While a song simply plays, or stands, it stays quiet.

    while wait(engine.event()):
        state = engine.state()

In a Qt program ``QWinEventNotifier`` (Windows) or ``QSocketNotifier`` for reading (Linux) does the same with the number,
and is to be deleted before the engine is closed: the event goes with it.
"""
from __future__ import annotations

import sys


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
