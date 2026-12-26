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
from core.shader_preparation.lists import JUDGED_MS, SEVERAL, Entry, Ready, Store
from core.shader_preparation.shader_index import ShaderIndex

logger = get_logger(__name__)

#: The app's own executable with this first is the preparer; from source ``main.py`` takes it as well.
FLAG = "--prepare-shaders"
#: The first line it prints says under this where it can be told to end (``ending``): the folder of its lists. Whoever
#: started it may have loaded no core to ask for that.
LISTENS = "listens"
#: With this it says how much is left, once, and compiles nothing.
COUNT = "--count"
#: So many short ones are written down together. A kill costs them, which is a look-up each.
_TOGETHER = 32


class Outcomes:
    """What the ends of a run's compiles say about what is ready, until ``write`` puts it down.

    A failure can be the driver's passing trouble, a lost device or no memory. So it is put down only when a compile after
    it was made or the run came to its end, and its recipe is left out when two runs have (``Ready.refused``). Several in
    a row are the driver's: ``broken``, the run is over, and nothing is held against any of them."""

    def __init__(self, store: Store, head: dict) -> None:
        self._store = store
        self._head = head
        self._changes: list[Callable[[Ready], None]] = []
        self._doubted: list[Callable[[Ready], None]] = []
        self._long = False

    @property
    def broken(self) -> bool:
        return len(self._doubted) >= SEVERAL

    def ended(self, entry: Entry, state: str, ms: float, why: str) -> None:
        if state == "made":
            now = time.time()
            self._believe()
            self._long = self._long or ms >= JUDGED_MS
            self._changes.append(lambda ready: ready.made(entry.key, ms, now, listed=entry.ms))
            return
        logger.info("[SHADERS] %s was %s: %s", entry.key.hex()[:12], state, why)
        if state == "failed":
            self._doubted.append(lambda ready: ready.refused(entry.key, f"{state}: {why}"))
        else:
            self._changes.append(lambda ready: ready.leave_out(entry.key, f"{state}: {why}"))

    def deadly(self, entry: Entry) -> None:
        why = "its compile ended the process, twice"
        logger.warning("[SHADERS] %s is left out: %s", entry.key.hex()[:12], why)
        self._changes.append(lambda ready: ready.leave_out(entry.key, why))

    def _believe(self) -> None:
        self._changes += self._doubted
        self._doubted.clear()

    def write_if_due(self) -> None:
        """A long one is worth the write; short ones wait for each other."""
        if self._long or len(self._changes) >= _TOGETHER or self.broken:
            self.write()

    def write(self, *, at_the_end: bool = False) -> None:
        if at_the_end and not self.broken:
            self._believe()
        if not self._changes:
            return

        def change(ready: Ready) -> None:
            for each in self._changes:
                each(ready)

        self._store.change_ready(self._head, change)
        self._changes.clear()
        self._long = False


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
        self._outcomes = Outcomes(store, self._head)
        self._running = b""
        self._ending = threading.Lock()

    def told_to_end(self) -> None:
        """On any thread: the compile that runs is not held against its recipe, and no other begins. It may have to wait
        for a lock or a disk: who calls it waits for it no longer than it wants to."""
        self._ending.acquire()                          # never given back
        if self._running:
            self._store.over(self._head, [self._running])

    def run(self, entries: Iterable[Entry], *, only_count: bool = False) -> dict[str, int]:
        """``entries`` in this order, but for what is ready. How many ended how; RuntimeError where the driver refuses
        one after the other. ``only_count``: what is left is said, and that is all."""
        self._store.clear_left_behind()
        ready = self._store.ready(self._head)
        counts = {"made": 0, "skipped": 0, "failed": 0}
        if ready.off:
            logger.info("[SHADERS] This driver has not kept what was prepared, twice: nothing is prepared for it")
            return counts
        work = [entry for entry in entries if not ready.settled(entry.key)]
        left, done_ms = sum(entry.ms for entry in work), 0.0
        self._say(Progress(0, len(work), 0.0, left))
        if only_count:
            return counts
        for number, entry in enumerate(work, start=1):
            self._one(entry, counts)
            left, done_ms = left - entry.ms, done_ms + entry.ms
            broken = self._outcomes.broken
            if number == len(work):
                self._outcomes.write(at_the_end=True)
            else:
                self._outcomes.write_if_due()
            if broken:
                self._store.over(self._head, [self._running])
                raise RuntimeError(f"the driver refused {SEVERAL} in a row")
            self._say(Progress(number, len(work) - number, done_ms, max(0.0, left)))
        if self._running:
            self._store.over(self._head, [self._running])
        return counts

    def _one(self, entry: Entry, counts: dict[str, int]) -> None:
        from rendering.native.pipelines import Listed

        with self._ending:
            begun = self._store.begin(self._head, [entry.key], after=[self._running])
            self._running = entry.key if begun else b""
        if not begun:
            counts["failed"] += 1
            self._outcomes.deadly(entry)
            return
        outcome = self._compiler.prepare(Listed(entry.key, entry.recipe, self._index.read(entry.shaders)))
        counts[outcome.state] = counts.get(outcome.state, 0) + 1
        self._outcomes.ended(entry, outcome.state, outcome.ms, outcome.why)

