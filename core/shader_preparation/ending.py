"""How a running preparer is told to end: whoever wants it gone connects once to the local socket it listens on.

The connection is the whole message, and its end the answer: it breaks when the process is gone. Its name goes by the
folder of the lists, so there is one preparer for them at a time, whichever program it prepares for, and a harness with a
folder of its own talks to its own. The name goes with the process: a killed preparer leaves nothing to clear.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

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
        while True:
            try:
                line = listener.accept()
            except (OSError, EOFError):             # who connected is gone again
                line = None
            if line is None or _caller_is_ours(line):
                break
            line.close()
        told()
        del line                                    # held until here: who told waits for its end

    start_listener(wait, name="SRPSS_prepare_shaders_end", category="shader_preparation")
    return True


def _call(folder: Path, until: float) -> Any:
    """The connection that tells it to end; None when nobody of this user's listens, at once, or when whoever stands there
    does not answer ``until`` then (``time.monotonic``)."""
    try:
        return (_pipe if sys.platform == "win32" else _socket)(address(folder), until)
    except OSError as error:                        # TimeoutError is one
        logger.debug("[SHADERS] No preparer to end: %s", error)
        return None


def _pipe(name: str, until: float) -> Any:
    """``multiprocessing``'s own client asks a pipe that is taken again for 20 seconds."""
    import _winapi
    from multiprocessing.connection import PipeConnection

    while True:
        try:
            handle = _winapi.CreateFile(name, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL,
                                        _winapi.OPEN_EXISTING, _winapi.FILE_FLAG_OVERLAPPED, _winapi.NULL)
        except OSError as error:
            left_ms = int((until - time.monotonic()) * 1000)
            if error.winerror != _winapi.ERROR_PIPE_BUSY or left_ms <= 0:
                raise
            _winapi.WaitNamedPipe(name, left_ms)    # until it is free, or an error at the end of that time
            continue
        _winapi.SetNamedPipeHandleState(handle, _winapi.PIPE_READMODE_MESSAGE, None, None)
        return PipeConnection(handle)


def _socket(name: str, until: float) -> Any:
    import socket
    from multiprocessing.connection import Connection

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
        line.settimeout(max(0.01, until - time.monotonic()))
        line.connect(name)
        if not _is_ours(line):
            raise PermissionError("another user's process stands there")
        line.settimeout(None)
        return Connection(line.detach())


def _is_ours(line: Any) -> bool:
    """An abstract socket has no owner and no mode: anybody of this machine may take the name, or call. Linux."""
    import socket
    import struct

    _pid, user, _group = struct.unpack("3i", line.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    return user == os.getuid()


def _caller_is_ours(line: Any) -> bool:
    if sys.platform == "win32":
        return True                                 # a pipe of ours lets no other user write to it, which a call does
    import socket

    with socket.socket(fileno=os.dup(line.fileno())) as same:
        return _is_ours(same)


def tell(folder: Path) -> bool:
    """Tells the preparer to end and waits for nothing: whoever started it hears of its end. Whether there was one."""
    line = _call(folder, time.monotonic())
    if line is not None:
        line.close()
    return line is not None


def end_preparer(folder: Path) -> bool:
    """Tells the preparer to end and returns when it is gone; at once when nobody listens, and after ``GONE_WITHIN_S``
    whatever stands there. Whether there was one."""
    until = time.monotonic() + GONE_WITHIN_S
    line = _call(folder, until)
    if line is None:
        return False
    with line:
        try:
            gone = line.poll(max(0.0, until - time.monotonic()))         # nothing is ever said on it: this waits for its end
        except OSError:
            gone = True
        if not gone:
            logger.warning("[SHADERS] The preparer is told to end and still runs after %g s", GONE_WITHIN_S)
    return True
