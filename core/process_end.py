"""The process's last act, for one that must not unload its libraries (R-314).

A thread that never came back from the graphics driver cannot be joined, and a process that unloads the driver under it
ends with an access violation. Such a process has to end itself, but only once everything else is done: the last
settings write, the workers' end, the log. Python runs exit handlers last registered first, so this one is registered
before all of ours: ``core.logging.logger`` imports this module above its own handler, and nothing here imports ours.
"""
from __future__ import annotations

import atexit
import logging
import os
import sys
from contextlib import suppress

_end: tuple[str, int] | None = None


def end_without_unloading(why: str, exit_code: int) -> None:
    """After every other exit handler this process ends itself with ``exit_code``, its libraries still loaded. The first
    call stands. Whoever calls it writes ``why`` to the log: at the last act the log is closed."""
    global _end
    if exit_code < 2:                                # on Windows ``os.kill`` sends 0 and 1 to the console as Ctrl events
        raise ValueError(f"an exit code of {exit_code} does not say why a process ended itself")
    if _end is None:
        _end = (str(why), int(exit_code))


def reason() -> str:
    """Why this process will end itself; empty for one that ends as any other."""
    return "" if _end is None else _end[0]


def _last_act() -> None:
    if _end is None:
        return
    exit_code = _end[1]
    logging.shutdown()                               # Python's own handler, the one registered before this one
    for stream in (sys.stdout, sys.stderr):
        with suppress(Exception):                    # a windowed build has neither
            stream.flush()
    if sys.platform == "win32":
        os.kill(os.getpid(), exit_code)              # TerminateProcess: ``os._exit`` still unloads every library
    os._exit(exit_code)


atexit.register(_last_act)
