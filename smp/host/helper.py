"""A helper: one thread that reads, for the thread that decides. Nobody waits for it, not even the end of the process: a folder on
a drive that sleeps, or on a server that is gone, answers after half a minute, and nothing can take such a question back. So it
is no ``ThreadPoolExecutor``: Python waits for the threads of one before it ends.
"""
from __future__ import annotations

from collections.abc import Callable
from queue import SimpleQueue
from threading import Thread


class Helper:
    def __init__(self, name: str) -> None:
        self._work: SimpleQueue = SimpleQueue()
        self._over = False
        Thread(target=self._go, name=name, daemon=True).start()

    def submit(self, call: Callable[..., None], *args: object) -> None:
        """In its turn, one after the other. ``call`` catches its own errors."""
        self._work.put((call, args))

    def close(self) -> None:
        """What has not begun is not begun any more. Whoever can stop what runs does that beside this."""
        self._over = True
        self._work.put(None)

    def _go(self) -> None:
        while (work := self._work.get()) is not None and not self._over:
            call, args = work
            call(*args)
