"""A helper: one thread that reads, for the thread that decides. Nobody waits for it, not even the end of the process: a folder on
a drive that sleeps, or on a server that is gone, answers after half a minute, and nothing can take such a question back. So it
is no ``ThreadPoolExecutor``: Python waits for the threads of one before it ends.
"""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from threading import Condition, Thread, current_thread


class Helper:
    """One piece of work after the other, each under a name of its own. ``call`` catches its own errors."""

    def __init__(self, name: str) -> None:
        self._name, self._news = name, Condition()
        self._work: OrderedDict[object, Callable[[], None]] = OrderedDict()
        self._begin()

    def _begin(self) -> None:
        self._at: object = None                              # what the thread that counts is busy with
        self._thread = Thread(target=self._go, name=self._name, daemon=True)
        self._thread.start()

    def submit(self, which: object, call: Callable[[], None]) -> None:
        with self._news:
            self._work[which] = call
            self._news.notify()

    def leave(self, which: object) -> None:
        """Nobody wants this any more. If it has begun, its thread is left to it, ends with it, and another one does the rest."""
        with self._news:
            self._work.pop(which, None)
            if self._at is which:
                self._begin()

    def close(self) -> None:
        with self._news:
            self._work.clear()
            self._thread = None
            self._news.notify()

    def _go(self) -> None:
        me = current_thread()
        while True:
            with self._news:
                if self._thread is me:
                    self._at = None
                self._news.wait_for(lambda: self._work or self._thread is not me)
                if self._thread is not me:
                    return
                self._at, call = self._work.popitem(last=False)
            call()
