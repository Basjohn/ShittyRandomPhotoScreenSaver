"""Every multiprocessing worker ends when the process that started it dies (R-91, R-284).

``daemon=True`` reaps children only on the parent's normal exit. After an access violation or a kill nothing sends
SHUTDOWN, so each worker watches its parent itself, through the one handle ``multiprocessing`` already gives it:
``multiprocessing.parent_process().sentinel`` (Windows: the parent's process handle; POSIX: a pipe whose write end only
the parent holds, so it reads EOF when the parent dies). Both platforms, every start method.

Two shapes, one sentinel, no timer and no polling:

* ``ParentWatch.wait_for(connection)``: a loop we own blocks on its request connection *and* the sentinel
  (``multiprocessing.connection.wait``). ``BaseWorker`` (IMAGE, IMAGE_PREFETCH, VISUALIZER) uses it.
* ``exit_with_parent``: a loop we do not own (the stdlib ``ProcessPoolExecutor`` child that parses FEEDS documents
  blocks in its call queue's ``get`` with no hook) runs it as the pool's ``initializer``. One daemon thread blocks on
  the sentinel and ends the process with ``os._exit(0)``: the child holds no file, shared memory or state of its own.

Outside a multiprocessing child (no parent process) the watch is inert.
"""
from __future__ import annotations

import multiprocessing
import os
import threading
from multiprocessing.connection import wait as _wait
from typing import Any, Optional


def parent_sentinel() -> Optional[Any]:
    """The waitable that signals when this process's multiprocessing parent dies, or None outside a child."""
    parent = multiprocessing.parent_process()
    return None if parent is None else parent.sentinel


class ParentWatch:
    """One worker loop's wait: its request connection or its parent's death, whichever comes first."""

    def __init__(self) -> None:
        self._sentinel = parent_sentinel()

    @property
    def parent_pid(self) -> Optional[int]:
        parent = multiprocessing.parent_process()
        return None if parent is None else parent.pid

    def wait_for(self, connection: Any) -> bool:
        """Block until ``connection`` has data (True) or the parent has died (False). The parent's death wins a tie:
        a request from a dead parent has no one to answer."""
        if self._sentinel is None:
            _wait([connection])
            return True
        ready = _wait([connection, self._sentinel])
        return self._sentinel not in ready


def _exit_when_parent_dies(sentinel: Any) -> None:
    _wait([sentinel])
    os._exit(0)


def exit_with_parent() -> None:
    """``initializer`` for a stdlib pool child: end this process when its parent dies (inert outside a child)."""
    sentinel = parent_sentinel()
    if sentinel is None:
        return
    threading.Thread(target=_exit_when_parent_dies, args=(sentinel,), name="SRPSS_parent_exit_watch",
                     daemon=True).start()
