"""The process's last act, for one that must not unload its libraries (R-314).

A thread that never came back from the graphics driver cannot be joined, and a process that unloads the driver under it
ends with an access violation. Such a process has to end itself, but only once everything else is done: the last
settings write, the workers' end, the log. Python runs exit handlers last registered first, so this one is registered
before all of ours: ``core.logging.logger`` imports this module above its own handler, and nothing here imports ours.
But after Qt's, which destroys the application with its threads still at work: every start loads Qt before our logs
(``engine/app_start.py``, ``_open_logs``).
"""
from __future__ import annotations

import atexit
import logging
import os
import sys
from contextlib import suppress
from typing import NoReturn

_end: tuple[str, int] | None = None


def end_without_unloading(why: str, exit_code: int) -> None:
    """After every other exit handler this process ends itself with ``exit_code``, its libraries still loaded. The first
    call stands. Whoever calls it writes ``why`` to the log: at the last act the log is closed."""
    global _end
    if _end is None:
        _end = (str(why), int(exit_code))


def reason() -> str:
    """Why this process will end itself; empty for one that ends as any other."""
    return "" if _end is None else _end[0]


def end_now(exit_code: int) -> NoReturn:
    """This process is gone, whatever its threads are at, and no library is unloaded under them. No exit handler runs."""
    if sys.platform == "win32":
        import _winapi

        # Not ``os._exit``, which still unloads every library, nor ``os.kill``, which makes a Ctrl event of a code of 0 or 1.
        _winapi.TerminateProcess(_winapi.GetCurrentProcess(), exit_code)
    os._exit(exit_code)


def _last_act() -> None:
    if _end is None:
        return
    logging.shutdown()                               # Python's own handler, the one registered before this one
    for stream in (sys.stdout, sys.stderr):
        with suppress(Exception):                    # a windowed build has neither
            stream.flush()
    end_now(_end[1])


atexit.register(_last_act)
