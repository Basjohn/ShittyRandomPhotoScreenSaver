"""What a running app asked the driver for goes into the user's list, and what it had to wait for judges what was called
ready.

One ``NoteKeeper`` a process, made by whoever hosts its first window (``rendering/quick/shader_notes.py``). The app calls
``quiet_moment`` at moments of its own when nothing it draws is in the making: a Visualizer's first drawn frame, a
transition's end, the end of the run. The call only hands the work to a pool thread, so neither the drawing thread nor the
interface waits for a file.

What is ready is judged and marked by the one process that has the program's store (``holding.py``). What such an app
compiled for itself is ready for its next start like anything a list compiled, and is marked with it.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from core.logging.logger import get_logger
from core.shader_preparation import lists
from core.shader_preparation.lists import Entries, Entry, Ready, Store
from core.shader_preparation.shader_index import ShaderIndex

logger = get_logger(__name__)


class PipelineSource(Protocol):
    """What it needs of ``rendering.native.pipelines.Pipelines``."""

    def take_notes(self) -> Any: ...
    def facts(self, recipe: bytes) -> dict: ...


def process_started() -> float:
    """When this process began (epoch seconds): it saw what the driver had stored until then, and nothing later."""
    import psutil

    return psutil.Process().create_time()


class NoteKeeper:
    """``holds``: this process has the program's store. ``submit`` hands a call to a pool thread; it may refuse with an exception, and the notes wait for the next moment.
    ``index``, ``shipped`` and ``started`` are asked on that thread, once each is needed."""

    def __init__(self, pipelines: PipelineSource, store: Store, head: Mapping[str, Any],
                 index: Callable[[], ShaderIndex], *, holds: bool,
                 submit: Callable[[Callable[[], None]], Any], shipped: Callable[[], Entries] = lists.shipped,
                 started: Callable[[], float] = process_started) -> None:
        self._pipelines = pipelines
        self._store = store
        self._head = store.head(head)
        self._index = index
        self._holds = holds
        self._warned = False
        self._submit = submit
        self._shipped = shipped
        self._started = started
        self._asked = False
        self._asking = threading.Lock()
        self._keeping = threading.Lock()        # two pool threads never keep at once
        self._card_told = False
        self._shipped_entries: Entries | None = None
        self._found: ShaderIndex | None = None
        self._known: Entries = {}               # every recipe this process was told, for the labels that come later
        self._unwritten: Entries = {}

    def draws_on_two_cards(self) -> None:
        """From now on a note may be of another card than the head's, and no note says of which: nothing is judged or
        marked any more."""
        self._holds = False

    def quiet_moment(self) -> None:
        with self._asking:
            if self._asked:
                return                          # what has not begun yet takes these notes too
            self._asked = True
        try:
            self._submit(self._keep)
        except Exception as error:
            self._asked = False
            logger.debug("[SHADERS] The notes wait for the next quiet moment: %s", error)

    def _keep(self) -> None:
        self._asked = False
        with self._keeping:
            try:
                self.keep()
            except Exception as error:
                if self._warned:                    # a read-only folder: it is said once
                    logger.debug("[SHADERS] Not written again: %s", error)
                else:
                    logger.warning("[SHADERS] What the driver was asked for could not be written; it is tried again at "
                                   "each quiet moment", exc_info=True)
                self._warned = True

    def keep(self) -> None:
        """Takes the notes and writes what is new: on a start that asks for nothing new, nothing. The card is
        looked at once a process: the preparer may find another in a machine with two."""
        notes = self._pipelines.take_notes()
        took: dict[bytes, float] = {}
        for note in notes.pipelines:
            if note.asker != "list":            # what a list compiled was waited for by nobody
                took[note.key] = max(note.ms, took.get(note.key, 0.0))
            self._remember(note)
        for use in notes.uses:
            entry = self._known.get(use.key)
            if entry is not None and use.label:
                self._known[use.key] = self._unwritten[use.key] = entry.with_((use.label,), 0.0)
        new = {key: entry for key, entry in self._unwritten.items() if not self._ships(entry)}
        if new or not self._card_told:
            began = time.perf_counter()
            index = self._found = self._found or self._index()
            if self._store.note(new, lambda entries: self._of_use(entries, index), self._head):
                logger.info("[SHADERS] The list of what this app draws with was written (%d new to it, %.0f ms)", len(new),
                            (time.perf_counter() - began) * 1000.0)
            if self._holds and not self._card_told:
                self._store.change_ready(self._head,
                                         lambda ready: ready.only({*(self._shipped_entries or {}), *self._store.noted()}))
            self._card_told = True
        self._unwritten.clear()
        if took and self._holds:
            self._settle(took)

    def _remember(self, note: Any) -> None:
        entry = self._known.get(note.key)
        if entry is None:
            shaders = tuple(shader["code"] for shader in self._pipelines.facts(note.recipe)["shaders"])
            entry = Entry(note.key, note.recipe, shaders)
        self._known[note.key] = self._unwritten[note.key] = entry.with_((), note.ms)

    def _of_use(self, entries: Entries, index: ShaderIndex) -> Entries:
        """Without what this build has no shader for, and what this core reads no more."""
        kept = lists.drawable(entries, index)
        for key in kept.keys() - self._known.keys():
            try:
                self._pipelines.facts(kept[key].recipe)
            except ValueError:
                del kept[key]
        return kept

    def _ships(self, entry: Entry) -> bool:
        """Whether the app's own list says all of it that matters: the recipe, and everyone who asked."""
        if self._shipped_entries is None:
            self._shipped_entries = self._shipped()
        shipped = self._shipped_entries.get(entry.key)
        return shipped is not None and set(entry.labels) <= set(shipped.labels)

    def _settle(self, took: Mapping[bytes, float]) -> None:
        shipped = self._shipped_entries or {}
        wrong: list[str] = []

        def change(ready: Ready) -> None:
            wrong.extend(ready.judge(took, self._started()))
            now = time.time()
            for key, ms in took.items():
                if not ready.settled(key):
                    ready.made(key, ms, now, listed=max(entry.ms for entry in (self._known[key], shipped.get(key)) if entry))

        ready = self._store.change_ready(self._head, change)
        if wrong:
            logger.warning("[SHADERS] %d pipelines called ready had to be compiled again; %s", len(wrong),
                           "this driver keeps nothing, so nothing is prepared for it any more" if ready.off else
                           "they are prepared once more")


__all__ = ["NoteKeeper", "PipelineSource", "process_started"]
