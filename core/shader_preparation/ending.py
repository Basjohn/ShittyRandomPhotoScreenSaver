"""How a running preparer is told to end: whoever wants it gone connects once to the local socket it listens on.

The connection is the whole message. Its name goes by the folder of the lists, so there is one preparer for them at a time,
whichever program it prepares for, and a harness with a folder of its own talks to its own. The name goes with the process:
a killed preparer leaves nothing to clear.
"""
from __future__ import annotations

import hashlib
import os
import sys
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from core.logging.logger import get_logger

logger = get_logger(__name__)


def address(folder: Path) -> str:
    where = os.path.normcase(os.path.abspath(folder)).encode("utf-8")
    name = f"srpss-prepare-shaders-{hashlib.blake2b(where, digest_size=16).hexdigest()}"
    return rf"\\.\pipe\{name}" if sys.platform == "win32" else f"\0{name}"


def listen(folder: Path, told: Callable[[], None]) -> bool:
    """``told`` is called on a thread of its own when somebody connects. False: another preparer listens already."""
    from multiprocessing.connection import Listener

    from core.threading.listener_threads import start_listener

    try:
        listener = Listener(address(folder), family="AF_PIPE" if sys.platform == "win32" else "AF_UNIX")
    except OSError:
        return False

    def wait() -> None:
        with suppress(OSError, EOFError):           # who connects goes again at once
            listener.accept()
        told()

    start_listener(wait, name="SRPSS_prepare_shaders_end", category="shader_preparation")
    return True


def end_preparer(folder: Path) -> bool:
    """One attempt, answered at once, also when nobody listens. Whether a preparer was told; it is gone in a moment, and
    nobody waits for that."""
    where = address(folder)
    try:
        if sys.platform == "win32":
            os.close(os.open(where, os.O_RDWR))
        else:
            import socket

            with socket.socket(socket.AF_UNIX) as line:
                line.setblocking(False)
                line.connect(where)
    except FileNotFoundError:
        return False
    except OSError as error:                        # nobody there (Linux), or somebody else is telling it now
        logger.debug("[SHADERS] No preparer was told to end: %s", error)
        return False
    return True
