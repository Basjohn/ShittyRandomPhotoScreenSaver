"""Bounded advisory file locking (Linux flock has no timeout argument)."""
from __future__ import annotations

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
