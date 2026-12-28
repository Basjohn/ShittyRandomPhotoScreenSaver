"""The next transition prepared while every display is idle, so that its first frame compiles and builds nothing.

``prepare`` reserves the next batch's seed (``ImageBatch.next_seed``) and goes over the displays one after the other, one
small unit at a time, ``STEP_SPACING_MS`` apart: geometry is made on COMPUTE, the rest at a frame the display's window
renders anyway (``BackgroundRenderItem.schedule_warm_step``). Nothing here asks for a frame. A new batch, a new
reservation and the manager's end cancel it; a unit that runs already ends by itself and its word is ignored.

``DisplayManager`` holds the owner. It is a ``QObject`` under the manager, so its timer belongs to that generation
(``ThreadManager.single_shot`` asks the callback's owner) and its signal reaches the GUI thread from any other."""
from __future__ import annotations

import random
import weakref
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal, Slot

from core.logging.logger import get_logger
from rendering.quick.transitions.request_resolution import RandomTransitionSelection, ResolvedQuickTransitionSpec

logger = get_logger(__name__)

STEP_SPACING_MS = 200
MAX_STEPS_PER_DISPLAY = 96


class TransitionWarmup(QObject):
    """One manager's warm-up. Never two displays at once."""

    #: A display's unit is over: (ticket, nothing is left for this display).
    finished = Signal(int, bool)

    def __init__(self, manager: Any) -> None:
        super().__init__(manager)
        self._manager_ref = weakref.ref(manager)
        self._shot: Any = None
        self._serial = 0                            # every cancel and every unit has a number of its own
        self._forget()
        self.finished.connect(self._step_finished, Qt.ConnectionType.QueuedConnection)

    def _forget(self) -> None:
        self._ticket = -1
        self.seed: int | None = None                # the reservation this warm-up is for; None: nothing is prepared
        self._spec: ResolvedQuickTransitionSpec | None = None
        self._order: tuple[Any, ...] = ()
        self._index = 0
        self._steps = 0

    def prepare(self, selection: RandomTransitionSelection | None) -> None:
        """Reserve the next batch's transition and prepare it, only while the whole batch is idle."""
        manager = self._manager_ref()
        batch = manager.image_batch
        if batch.is_open or not manager.startup_reveal.first_frames_shown:
            return
        if batch.next_seed is None:
            batch.next_seed = random.getrandbits(64)
        try:
            spec = batch.resolve_spec(selection, batch.next_seed)
        except Exception:
            logger.debug("[TRANSITION] Next transition not resolved for warm-up", exc_info=True)
            return
        order = tuple(manager.displays)
        if spec is None or (self.seed, self._spec, self._order) == (batch.next_seed, spec, order):
            return
        # The first display's geometry here, each next one's when its turn comes: never more than one set at a time.
        batch.prepare_geometry(spec, batch.next_seed, order[:1])
        self.cancel()
        self.seed, self._spec, self._order = batch.next_seed, spec, order
        self._arm()

    def cancel(self) -> None:
        """Drop the reservation and the timer. A unit that runs is not touched."""
        shot, self._shot = self._shot, None
        if shot is not None:
            shot.cancel()
        for display in self._order:
            try:
                display.cancel_transition_warm_up()
            except (RuntimeError, AttributeError):
                pass                                # a retired unit has invalidated its node already
        self._serial += 1
        self._forget()

    def _is_current(self, serial: int) -> bool:
        manager = self._manager_ref()
        return bool(manager is not None and not manager._retired and serial == self._serial and self._order
                    and self.seed is not None and self.seed == manager.image_batch.next_seed
                    and not manager.image_batch.is_open
                    and all(display in manager.displays for display in self._order))

    def _arm(self) -> None:
        threads = self._manager_ref()._thread_manager
        try:
            self._shot = threads.single_shot(STEP_SPACING_MS, self._take_step, self._serial) if threads is not None else None
        except Exception:
            logger.exception("[TRANSITION] Idle preparation could not be scheduled")
        if self._shot is None or not self._shot.active:
            self.cancel()

    @Slot(int)
    def _take_step(self, serial: int) -> None:
        """Ask the display whose turn it is for one unit."""
        self._shot = None
        if not self._is_current(serial):
            return
        display = self._order[self._index]
        self._serial += 1
        self._ticket = ticket = self._serial
        try:
            # Its own run, with its own seeds and geometry; a covered display warms the Crossfade it will run.
            own = self._manager_ref().image_batch.spec_for(display, self._spec, self.seed)
            admitted = display.schedule_transition_warm_step(own, self, ticket)
        except Exception:
            logger.debug("[TRANSITION] Idle warm-up step not admitted", exc_info=True)
            admitted = False
        if not admitted:
            self._step_finished(ticket, True)

    @Slot(int, bool)
    def _step_finished(self, ticket: int, done: bool) -> None:
        """GUI thread: only now may the next unit, of this display or the next, be asked for."""
        if ticket != self._ticket or not self._is_current(ticket):
            return
        self._steps += 1
        if done or self._steps >= MAX_STEPS_PER_DISPLAY:
            self._index, self._steps = self._index + 1, 0
            if self._index == len(self._order):
                logger.debug("[TRANSITION] Idle preparation completed for all displays")
                self.cancel()
                return
            self._manager_ref().image_batch.prepare_geometry(
                self._spec, self.seed, self._order[self._index:self._index + 1])
        self._arm()
