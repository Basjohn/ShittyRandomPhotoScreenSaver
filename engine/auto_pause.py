"""AUTO-PAUSE (Current_Plan 13.6; ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decision 9): the saver pauses
itself, through the one pause owner (``engine.pause_owner``), on one of three triggers. Default OFF.

* ``auto_time``: N minutes after the saver started, evaluated on the engine's existing rotation tick;
* ``auto_idle``: N minutes without input movement; movement clears it again (decision 12). The stamp is taken per move
  (one float), the check rides the same rotation tick;
* ``auto_display``: a display disconnecting, on the reconcile's ``screenRemoved`` and topology-loss edges.

There is no timer here and nothing is evaluated while ``accessibility.pause.auto_enabled`` is off (a move still stamps,
which costs one store). Each reason is cleared by a manual resume (``PauseOwner.manual_resume``, decision 11); a time
trigger fires once per run, an idle trigger re-arms at the next movement, and no trigger re-pauses on the tick right
after a resume. The settings are read from the store when evaluated, so a Settings edit applies at once. Qt-free; the
clock is injectable.
"""
from __future__ import annotations

import time
from typing import Any, Callable

from core.logging.logger import get_logger
from engine.pause_owner import PAUSE_AUTO_DISPLAY, PAUSE_AUTO_IDLE, PAUSE_AUTO_TIME, PauseOwner

logger = get_logger(__name__)

_PREFIX = "accessibility.pause."


class AutoPause:
    def __init__(self, owner: PauseOwner, read: Callable[[str], Any], *, clock: Callable[[], float] = time.monotonic) -> None:
        self._owner = owner
        self._read = read
        self._clock = clock
        self._started = clock()
        self._last_move = self._started
        self._time_fired = False
        self._idle_fired = False

    def _on(self, key: str) -> bool:
        try:
            return bool(self._read(_PREFIX + key))
        except Exception:
            return False

    def _seconds(self, key: str) -> float:
        try:
            return max(1, int(self._read(_PREFIX + key))) * 60.0
        except (TypeError, ValueError):
            return float("inf")
        except Exception:
            return float("inf")

    def note_move(self) -> None:
        """One input move: the idle stamp. Movement ends the idle condition (decision 12): an idle pause clears through
        the owner and the trigger re-arms. Nothing else is touched (``auto_time`` and ``auto_display`` stay)."""
        self._last_move = self._clock()
        if self._idle_fired:
            self._idle_fired = False
            self._owner.set_reason(PAUSE_AUTO_IDLE, False)

    def on_rotation_tick(self) -> None:
        """The existing rotation tick: the two time-based checks. Nothing is read when AUTO-PAUSE is off."""
        if not self._on("auto_enabled"):
            return
        now = self._clock()
        if not self._time_fired and self._on("auto_time_enabled") and now - self._started >= self._seconds("auto_time_minutes"):
            self._time_fired = True
            logger.info("[AUTO_PAUSE] time trigger")
            self._owner.set_reason(PAUSE_AUTO_TIME, True)
        if not self._idle_fired and self._on("auto_idle_enabled") and now - self._last_move >= self._seconds("auto_idle_minutes"):
            self._idle_fired = True
            logger.info("[AUTO_PAUSE] idle trigger")
            self._owner.set_reason(PAUSE_AUTO_IDLE, True)

    def on_display_lost(self) -> None:
        """A display disconnected (``screenRemoved`` or a topology-loss reconcile)."""
        if self._on("auto_enabled") and self._on("auto_display_enabled"):
            logger.info("[AUTO_PAUSE] display trigger")
            self._owner.set_reason(PAUSE_AUTO_DISPLAY, True)


__all__ = ["AutoPause"]
