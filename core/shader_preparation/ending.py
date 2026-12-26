"""How a running preparer is told to end: whoever wants it gone connects once to the local socket it listens on.

The connection is the whole message, and its end the answer: it breaks when the process is gone. Its name goes by the folder of the lists, so there is one preparer for them at a time,
whichever program it prepares for, and a harness with a folder of its own talks to its own. The name goes with the process:
a killed preparer leaves nothing to clear.
"""
from __future__ import annotations

import hashlib
import os
import sys
from collections.abc import Callable
from pathlib import Path

from core.logging.logger import get_logger

logger = get_logger(__name__)

#: How long the preparer may take to be gone. It ends in the middle of whatever it does, so this is never used up.
GONE_WITHIN_S = 1.0
_FAMILY = "AF_PIPE" if sys.platform == "win32" else "AF_UNIX"


def address(folder: Path) -> str:
    where = os.path.normcase(os.path.abspath(folder)).encode("utf-8")
    name = f"srpss-prepare-shaders-{hashlib.blake2b(where, digest_size=16).hexdigest()}"
    return rf"\\.\pipe\{name}" if sys.platform == "win32" else f"\0{name}"


def listen(folder: Path, told: Callable[[], None]) -> bool:
    """``told`` is called on a thread of its own when somebody connects. False: another preparer listens already."""
    from multiprocessing.connection import Listener

    from core.threading.listener_threads import start_listener

    try:
        listener = Listener(address(folder), family=_FAMILY)
    except OSError:
        return False

    def wait() -> None:
        try:
            line = listener.accept()
        except (OSError, EOFError):                 # who connected is gone again
            line = None
        told()
        del line                                    # held until here: who told waits for its end

    start_listener(wait, name="SRPSS_prepare_shaders_end", category="shader_preparation")
    return True


def end_preparer(folder: Path) -> bool:
    """Tells the preparer to end and returns when it is gone; at once when nobody listens. Whether there was one."""
    from multiprocessing.connection import Client

    try:
        line = Client(address(folder), family=_FAMILY)
    except OSError as error:
        logger.debug("[SHADERS] No preparer to end: %s", error)
        return False
    with line:
        try:
            gone = line.poll(GONE_WITHIN_S)         # nothing is ever said on it: this waits for its end
        except OSError:
            gone = True
        if not gone:
            logger.warning("[SHADERS] The preparer is told to end and still runs after %g s", GONE_WITHIN_S)
    return True
