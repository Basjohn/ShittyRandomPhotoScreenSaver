"""A running app compiles its lists itself, on the compile threads of one of its windows (``Pipelines.submit``), where they
give way to everything the app draws. A second process of its name could not (``holding.py``).

It hands over a small helping and the next one when that is over: one long entry, or a dozen short. So Pause, another order
and the end of the session take back what was not handed over yet, and nobody waits: a helping that is out ends by itself
and counts. No Qt in here and no clock: who runs it (``rendering/quick/shaders_ahead.py``) says when.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from core.logging.logger import get_logger
from core.shader_preparation import lists
from core.shader_preparation.lists import Entries, Entry, Store
from core.shader_preparation.order import Order
from core.shader_preparation.preparer import Outcomes, Progress
from core.shader_preparation.shader_index import ShaderIndex

logger = get_logger(__name__)

_MOST = 12
#: What the lists say a helping takes at most, unless its first entry alone takes longer.
_MOST_MS = 1000.0


class Helpings:
    """Called by one thread at a time, but for ``left_behind``."""

    def __init__(self, pipelines: Any, store: Store, device: Mapping[str, Any], index: Callable[[], ShaderIndex], *,
                 shipped: Callable[[], Entries] = lists.shipped) -> None:
        self._pipelines = pipelines
        self._store = store
        self._head = store.head(device)
        self._index_of = index
        self._shipped = shipped
        self._index: ShaderIndex | None = None
        self._work: list[Entry] = []
        self._out: list[Entry] = []             # the helping a window has
        self._ticket: Any = None
        self._outcomes = Outcomes(store, self._head)
        self._done, self._done_ms = 0, 0.0

    def arrange(self, order: Order) -> None:
        """What is still to do, in this order. A helping that is out is left alone, and is not in it."""
        index = self._index = self._index or self._index_of()
        entries = lists.drawable(lists.join(self._shipped(), self._store.noted()), index)
        ready = self._store.ready(self._head)
        out = {entry.key for entry in self._out}
        self._work = [] if ready.off else [entry for entry in order.arrange(entries)
                                           if entry.key not in out and not ready.settled(entry.key)]

    @property
    def progress(self) -> Progress:
        left = [*self._out, *self._work]
        return Progress(self._done, len(left), self._done_ms, sum(entry.ms for entry in left))

    @property
    def is_out(self) -> bool:
        return self._ticket is not None

    def hand_over(self) -> str:
        """The next helping, to whichever window takes it. "" where one is out or nothing is left, else why none took it."""
        while self._ticket is None and self._work:
            if self._outcomes.broken:
                return "the driver refuses one after the other"
            helping = self._next()
            admitted = set(self._store.begin(self._head, [entry.key for entry in helping]))
            for entry in helping:
                if entry.key not in admitted:
                    self._outcomes.deadly(entry)
            self._outcomes.write()
            helping = [entry for entry in helping if entry.key in admitted]
            if not helping:
                continue
            self._out = helping
            self._ticket, why = self._submit(helping)
            if self._ticket is None:
                self._take_back(helping)
                return why or "no window took it"
        return ""

    def _submit(self, helping: list[Entry]) -> tuple[Any, str]:
        from rendering.native.pipelines import Listed

        try:
            return self._pipelines.submit([Listed(entry.key, entry.recipe, self._index.read(entry.shaders))
                                           for entry in helping])
        except Exception as error:
            logger.warning("[SHADERS] A helping could not be handed over", exc_info=True)
            return None, str(error)

    def _next(self) -> list[Entry]:
        """Off the front of the work. What was being compiled when a process of this name ended goes alone, so that only
        the one that ends it is left out."""
        suspected = self._store.suspected(self._head)
        helping, ms = [self._work.pop(0)], 0.0
        while self._work and len(helping) < _MOST and not {helping[-1].key, self._work[0].key} & suspected:
            ms += helping[-1].ms
            if ms + self._work[0].ms > _MOST_MS:
                break
            helping.append(self._work.pop(0))
        return helping

    def over(self) -> bool:
        """Whether no helping is out any more; one that has ended is counted and written down."""
        if self._ticket is None:
            return True
        recipes = self._ticket.state().get("recipes") or []
        if any(recipe["state"] in ("waiting", "running") for recipe in recipes):
            return False
        dropped: list[Entry] = []
        for number, entry in enumerate(self._out):
            recipe = recipes[number] if number < len(recipes) else {"state": "dropped"}
            if recipe["state"] == "dropped":        # its window went; the next one gets it
                dropped.append(entry)
                continue
            self._outcomes.ended(entry, recipe["state"], float(recipe["ms"]), recipe["why"])
            self._done, self._done_ms = self._done + 1, self._done_ms + entry.ms
        self._store.over(self._head, [entry.key for entry in self._out])
        self._ticket.drop()                         # gives the ticket back
        self._ticket, self._out = None, []
        self._work[:0] = dropped
        self._outcomes.write(at_the_end=not self._work)
        return True

    def left_behind(self) -> None:
        """The app ends: a compile that runs is the driver's and waited for by nobody, and that is not held against it."""
        out = self._out
        if out:
            self._store.over(self._head, [entry.key for entry in out])

    def _take_back(self, helping: list[Entry]) -> None:
        self._store.over(self._head, [entry.key for entry in helping])
        self._out = []
        self._work[:0] = helping
