"""A running app compiles its lists itself, on the compile threads of one of its windows (``Pipelines.submit``), where they
give way to everything the app draws. A second process of its name could not (``holding.py``).

It hands over a small helping and the next one when that is over: one long entry, or a dozen short. So Pause, a Visualizer
that wakes and the end of the session take back what no thread has begun (``take_back``), and nobody waits: what is being
compiled ends by itself. The files are read when the work is arranged and written once a helping, since a window of the app
is in use meanwhile. No Qt in here and no clock: who runs it (``rendering/quick/shaders_ahead.py``) says when.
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
        self._begun: list[bytes] = []           # what the file says is being compiled here
        self._suspected: set[bytes] = set()
        self._outcomes = Outcomes(store, self._head)
        self._done, self._done_ms = 0, 0.0

    def arrange(self, order: Order) -> None:
        """What is still to do, in this order. A helping that is out is left alone, and is not in it."""
        index = self._index = self._index or self._index_of()
        entries = lists.drawable(lists.join(self._shipped(), self._store.noted()), index)
        ready = self._store.ready(self._head)
        out = {entry.key for entry in self._out}
        self._suspected = self._store.suspected(self._head) - set(self._begun)
        self._work = [] if ready.off else [entry for entry in order.arrange(entries)
                                           if entry.key not in out and not ready.settled(entry.key)]

    @property
    def progress(self) -> Progress:
        left = [*self._out, *self._work]
        return Progress(self._done, len(left), self._done_ms, sum(entry.ms for entry in left))

    @property
    def is_out(self) -> bool:
        return self._ticket is not None

    def hand_over(self, still_wanted: Callable[[], bool] = lambda: True) -> str:
        """The next helping, to whichever window takes it. "" where one is out or nothing is left, else why none took it.
        ``still_wanted`` is asked last of all: files are read and written before."""
        while self._ticket is None and self._work:
            if self._outcomes.broken:
                return "the driver refuses one after the other"
            helping = self._next()
            admitted = set(self._store.begin(self._head, [entry.key for entry in helping], after=self._begun))
            self._begun = [entry.key for entry in helping if entry.key in admitted]
            for entry in helping:
                if entry.key not in admitted:
                    self._outcomes.deadly(entry)
            helping = [entry for entry in helping if entry.key in admitted]
            if not helping:
                continue
            self._out = helping
            self._ticket, why = self._submit(helping, still_wanted)
            if self._ticket is None:
                self._out, self._work[:0] = [], helping
                return why
        return ""

    def stand(self) -> None:
        """Nothing is handed over for now: the files say all there is to say."""
        if self._ticket is None:
            self._outcomes.write(at_the_end=not self._work)
            self._forget_begun()

    def take_back(self) -> None:
        """What no thread has begun goes back to the front of the work. What one is at ends by itself and counts, unless
        others waited beside it: with them it leaves the window's list, and is a look-up the next time."""
        if self.over():
            return
        recipes = self._ticket.state()["recipes"]
        if all(recipe["state"] != "waiting" for recipe in recipes):
            return
        back = [entry for entry, recipe in zip(self._out, recipes) if not self._count(entry, recipe)]
        self._ticket.drop()
        self._ticket, self._out = None, []
        self._work[:0] = back

    def _forget_begun(self) -> None:
        begun, self._begun = self._begun, []
        if begun:
            self._store.over(self._head, begun)

    def _submit(self, helping: list[Entry], still_wanted: Callable[[], bool]) -> tuple[Any, str]:
        """(None, "") where it is not wanted any more."""
        from rendering.native.pipelines import Listed

        try:
            listed = [Listed(entry.key, entry.recipe, self._index.read(entry.shaders)) for entry in helping]
            if not still_wanted():
                return None, ""
            ticket, why = self._pipelines.submit(listed)
            return ticket, why if ticket is not None else why or "no window took it"
        except Exception as error:
            logger.warning("[SHADERS] A helping could not be handed over", exc_info=True)
            return None, str(error)

    def _next(self) -> list[Entry]:
        """Off the front of the work. What was being compiled when a process of this name ended goes alone, so that only
        the one that ends it is left out."""
        helping, ms = [self._work.pop(0)], 0.0
        while self._work and len(helping) < _MOST and not {helping[-1].key, self._work[0].key} & self._suspected:
            ms += helping[-1].ms
            if ms + self._work[0].ms > _MOST_MS:
                break
            helping.append(self._work.pop(0))
        return helping

    def over(self) -> bool:
        """Whether no helping is out any more; one that has ended is counted."""
        if self._ticket is None:
            return True
        recipes = self._ticket.state().get("recipes") or []
        if any(recipe["state"] in ("waiting", "running") for recipe in recipes):
            return False
        dropped: list[Entry] = []
        for number, entry in enumerate(self._out):
            if not self._count(entry, recipes[number] if number < len(recipes) else {"state": "dropped"}):
                dropped.append(entry)               # its window went; the next one gets it
        self._ticket.drop()                         # gives the ticket back
        self._ticket, self._out = None, []
        self._work[:0] = dropped
        self._outcomes.write_if_due()
        return True

    def _count(self, entry: Entry, recipe: Mapping[str, Any]) -> bool:
        """Whether it has ended, and then what that says."""
        if recipe["state"] in ("waiting", "running", "dropped"):
            return False
        self._outcomes.ended(entry, recipe["state"], float(recipe["ms"]), recipe["why"])
        self._done, self._done_ms = self._done + 1, self._done_ms + entry.ms
        return True

    def left_behind(self) -> None:
        """The app ends: a compile that runs is the driver's and waited for by nobody, and that is not held against it."""
        self._forget_begun()
