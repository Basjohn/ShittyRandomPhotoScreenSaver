"""File locking: one lock a file among this process's threads, and a bounded advisory lock against other processes
(Linux flock has no timeout argument)."""
from __future__ import annotations

import os
import threading
import time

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
