"""File locking: one lock a file among this process's threads, and a bounded advisory lock against other processes
(Linux flock has no timeout argument)."""
from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

#: Longest a credential operation waits for another saver/Dashboard/worker.
#: Kept well inside the 5 s Secret Service budget; never used on the GUI thread.
LOCK_WAIT_SECONDS = 3.0
_RETRY_SECONDS = 0.02


def flock_exclusive(fd: int, wait: float = LOCK_WAIT_SECONDS) -> None:
    """Take an exclusive flock, retrying a non-blocking attempt until a deadline.

    ``flock`` offers no timeout, so this is the smallest bounded retry: one short
    sleep between attempts, and ``TimeoutError`` once ``wait`` seconds have passed.
    ``wait=0`` makes exactly one attempt.
    """
    import fcntl  # Linux only

    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise TimeoutError("file lock is busy") from None
            time.sleep(_RETRY_SECONDS)


_PATH_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.RLock] = {}


def path_key(path: str | os.PathLike[str]) -> str:
    """One spelling for a file, however it was named."""
    return os.path.normcase(os.path.abspath(str(path)))


def path_lock(path: str | os.PathLike[str]) -> threading.RLock:
    """The one lock of a file in this process: who reads, merges and writes it holds it meanwhile."""
    with _PATH_LOCKS_GUARD:
        return _PATH_LOCKS.setdefault(path_key(path), threading.RLock())


@contextmanager
def system_lock(path: str | os.PathLike[str], wait: float = LOCK_WAIT_SECONDS) -> Iterator[None]:
    """Hold ``path`` against every other thread and process, on both systems. The system drops it with the process, so
    one that was killed holds nothing; the empty file stays. ``TimeoutError`` once ``wait`` seconds have passed: never
    call it on a thread somebody waits for."""
    deadline = time.monotonic() + wait
    if not path_lock(path).acquire(timeout=max(0.0, wait)):
        raise TimeoutError("file lock is busy")
    try:
        with open(path, "a+b") as file:
            if sys.platform != "win32":
                flock_exclusive(file.fileno(), max(0.0, deadline - time.monotonic()))
                yield
                return
            import msvcrt

            while True:
                try:
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("file lock is busy") from None
                    time.sleep(_RETRY_SECONDS)
            try:
                yield
            finally:
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        path_lock(path).release()
