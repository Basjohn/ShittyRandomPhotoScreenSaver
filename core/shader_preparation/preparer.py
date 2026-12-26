"""What the preparer does with the lists: one compile after the other, each written down before and after it.

No graphics in here: the device is ``compiler`` (``rendering.native.pipelines.Preparer``), and the process around it is
``rendering/native/prepare_shaders.py``. It may be killed at any moment: what it compiled is the driver's, and what it
compiles next follows from the files.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from core.logging.logger import get_logger
from core.shader_preparation.lists import JUDGED_MS, Entry, Ready, Store
from core.shader_preparation.shader_index import ShaderIndex

logger = get_logger(__name__)

#: The app's own executable with this first is the preparer; from source ``main.py`` takes it as well.
FLAG = "--prepare-shaders"
#: So many short ones are written down together. A kill costs them, which is a look-up each.
_TOGETHER = 32


class Compiler(Protocol):
    head: dict

    def prepare(self, listed: Any) -> Any: ...


@dataclass(frozen=True)
class Progress:
    """By time and not by number, so that a bar does not stand still at the heavy ones; the times are the lists'."""

    done: int
    left: int
    done_ms: float
    left_ms: float


class Preparation:
    def __init__(self, compiler: Compiler, store: Store, index: ShaderIndex, *,
                 say: Callable[[Progress], None] = lambda _progress: None) -> None:
        self._compiler = compiler
        self._store = store
        self._head = store.head(compiler.head)
        self._index = index
        self._say = say
        self._running = b""
        self._long = False
        self._ending = threading.Lock()

    def told_to_end(self) -> None:
        """On any thread: the compile that runs is not held against its recipe, and no other begins."""
        self._ending.acquire()                          # never given back
        if self._running:
            self._store.over(self._head, self._running)

    def run(self, entries: Iterable[Entry]) -> dict[str, int]:
        """``entries`` in this order, but for what is ready. How many ended how."""
        self._store.clear_left_behind()
        ready = self._store.ready(self._head)
        counts = {"made": 0, "skipped": 0, "failed": 0}
        if ready.off:
            logger.info("[SHADERS] This driver has not kept what was prepared, twice: nothing is prepared for it")
            return counts
        work = [entry for entry in entries if not ready.settled(entry.key)]
        left, done_ms = sum(entry.ms for entry in work), 0.0
        self._say(Progress(0, len(work), 0.0, left))
        unwritten: list[Callable[[Ready], None]] = []
        for number, entry in enumerate(work, start=1):
            unwritten.append(self._one(entry, counts))
            left, done_ms = left - entry.ms, done_ms + entry.ms
            if self._long or len(unwritten) >= _TOGETHER or number == len(work):
                self._write(unwritten)
            self._say(Progress(number, len(work) - number, done_ms, max(0.0, left)))
        if self._running:
            self._store.over(self._head, self._running)
        return counts

    def _write(self, unwritten: list[Callable[[Ready], None]]) -> None:
        def change(ready: Ready) -> None:
            for each in unwritten:
                each(ready)

        self._store.change_ready(self._head, change)
        unwritten.clear()

    def _one(self, entry: Entry, counts: dict[str, int]) -> Callable[[Ready], None]:
        """Compiles it. What that says about what is ready."""
        from rendering.native.pipelines import Listed

        self._long = False
        with self._ending:
            begun = self._store.begin(self._head, entry.key, after=self._running)
            self._running = entry.key if begun else b""
        if not begun:
            counts["failed"] += 1
            why = "its compile ended the process, twice"
            logger.warning("[SHADERS] %s is left out: %s", entry.key.hex()[:12], why)
            return lambda ready: ready.leave_out(entry.key, why)
        outcome = self._compiler.prepare(Listed(entry.key, entry.recipe, self._index.read(entry.shaders)))
        self._long = outcome.ms >= JUDGED_MS
        counts[outcome.state] = counts.get(outcome.state, 0) + 1
        if outcome.state != "made":
            logger.info("[SHADERS] %s was %s: %s", entry.key.hex()[:12], outcome.state, outcome.why)
            return lambda ready: ready.leave_out(entry.key, f"{outcome.state}: {outcome.why}")
        # The list's time where the driver had it already: this one says nothing of what a compile takes.
        ms, now = max(outcome.ms, entry.ms), time.time()
        return lambda ready: ready.made(entry.key, ms, now)

