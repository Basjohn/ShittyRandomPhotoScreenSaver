"""AUTO-PAUSE (Current_Plan 13.6; ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decisions 9, 11 and 12): the
saver pauses itself, through the one pause owner (``engine.pause_owner``), on one of three triggers. Default OFF.

* ``auto_time``: N minutes after the saver started;
* ``auto_idle``: N minutes without activity on the PC (decision 18); it holds until a manual resume, which restarts
  the idle clock (decision 12, revised 13 Dec);
* ``auto_display``: a display SRPSS is shown on disconnecting, on the ``screenRemoved`` and reconcile topology-loss
  edges, after a grace that a power-on's drop and return never outlasts; it ends when every display it fired for
  is back (decision 19).

The two time triggers share ONE single-shot deadline (decision 9: the lead, 12 Dec, because the rotation interval reaches
3600 s): ``schedule(delay_seconds, callback)`` (the engine's ``ThreadManager.single_shot``, a single-shot ``QTimer``)
is armed at the nearest pending deadline, ``started + auto_time`` or ``last_move + auto_idle``, only while AUTO-PAUSE and
at least one time trigger are on, nothing pending has fired, the displays are on and Settings does not hold its pause.
A move only stamps (one float); when the timer fires it asks the platform for the PC's idle time (``activity``,
``core.user_activity.system_idle_seconds``; activity elsewhere, or an app holding the display on, moves the stamp) and
checks, and an idle deadline that has moved on is re-armed to the new one, so the cost is at most one wake per idle
period. It is disarmed when AUTO-PAUSE or the trigger is switched off,
at display power off (re-armed at on, what came due in the dark decided just before: ``settle_before_wake``), while Settings holds its pause (re-armed at its exit, with the idle stamp taken
there) and at ``close()``. Nothing is evaluated while off. Each reason is cleared by a manual resume
(``PauseOwner.manual_resume``); a time trigger fires once per run and an idle trigger re-arms at the resume.
Settings are read from the store when evaluated, so an edit applies at once. Qt-free; the clock and the scheduler are
injectable.
"""
from __future__ import annotations

import time
from typing import Any, Callable

from core.logging.logger import get_logger
from engine.pause_owner import PAUSE_AUTO_DISPLAY, PAUSE_AUTO_IDLE, PAUSE_AUTO_TIME, PAUSE_SETTINGS_SESSION, PauseOwner


def _truthy(value: Any) -> bool:
    """A stored boolean, as the store itself reads one: a historical string such as "false" is false."""
    from core.settings.settings_manager import SettingsManager

    return SettingsManager.to_bool(value)


logger = get_logger(__name__)

_MAX_DELAY_SECONDS = 2147483647 / 1000.0  # 2**31 - 1 ms, the longest interval a Qt single-shot accepts

_PREFIX = "accessibility.pause."

#: A selected display's removal waits this long before it pauses: the TV's power-on handshake removes and returns it
#: 3-6 s apart (decision 19).
DISPLAY_LOSS_GRACE_S = 15.0


class AutoPause:
    def __init__(
        self,
        owner: PauseOwner,
        read: Callable[[str], Any],
        *,
        clock: Callable[[], float] = time.monotonic,
        schedule: Callable[[float, Callable[[], None]], Any] | None = None,
        activity: Callable[[], float | None] | None = None,
        present: Callable[[str], bool] | None = None,
    ) -> None:
        self._owner = owner
        self._read = read
        self._clock = clock
        self._schedule = schedule
        self._activity = activity       # seconds the PC has been idle, or None; asked at the idle deadline only
        self._present = present         # is the display with this screen key in the screen list? (decision 19)
        self._lost: set[str] = set()    # the displays a pending grace or a held auto_display waits for
        self._grace: Any = None
        self._started = clock()
        self._begun = False
        self._last_move = self._started
        self._time_fired = False
        self._idle_fired = False
        self._handle: Any = None
        self._closed = False
        owner.observe(self._on_reason_edge)

    # ------------------------------------------------------------------------------------------------ reading
    def _on(self, key: str) -> bool:
        try:
            return _truthy(self._read(_PREFIX + key))
        except Exception:
            return False

    def _seconds(self, key: str) -> float:
        try:
            return max(1, int(self._read(_PREFIX + key))) * 60.0
        except Exception:
            return float("inf")

    # ------------------------------------------------------------------------------------------------ the deadline
    def _may_run(self) -> bool:
        state = self._owner.state
        return (not self._closed and state.display_power_on and PAUSE_SETTINGS_SESSION not in state.reasons
                and self._on("auto_enabled"))

    def _deadline(self) -> float | None:
        """The nearest pending time-trigger deadline (monotonic seconds), or None when nothing is pending."""
        deadlines = []
        if not self._time_fired and self._on("auto_time_enabled"):
            deadlines.append(self._started + self._seconds("auto_time_minutes"))
        if not self._idle_fired and self._on("auto_idle_enabled"):
            deadlines.append(self._last_move + self._seconds("auto_idle_minutes"))
        finite = [value for value in deadlines if value != float("inf")]
        return min(finite) if finite else None

    def _cancel(self) -> None:
        handle, self._handle = self._handle, None
        if handle is not None:
            try:
                handle.cancel()
            except Exception:
                pass

    def rearm(self) -> None:
        """Arm the one deadline for the current state, or disarm it. Reads nothing while AUTO-PAUSE is off."""
        self._cancel()
        if self._schedule is None or not self._may_run():
            return
        deadline = self._deadline()
        if deadline is None:
            return
        # Qt's single-shot interval is a signed 32-bit millisecond count: clamp the delay below its ceiling.
        delay = min(max(0.0, deadline - self._clock()), _MAX_DELAY_SECONDS)
        self._handle = self._schedule(delay, self._on_deadline)

    def begin_run(self) -> None:
        """The engine's run starts (first call only fixes the start time): arm for the current state."""
        if not self._begun:
            self._begun = True
            self._started = self._last_move = self._clock()
        self.rearm()

    def close(self) -> None:
        """Cleanup: the timers stop and nothing arms again."""
        self._closed = True
        self._cancel()
        self._forget_lost()

    def _on_deadline(self) -> None:
        self._handle = None
        if not self._may_run():
            return
        self._fire_due()
        self.rearm()                    # an idle deadline that has moved on is re-armed to the new one

    def settle_before_wake(self) -> None:
        """The displays are about to return (the engine, before it tells the pause owner): a trigger that came due in the
        dark pauses now, so the wake is one edge, to a paused saver. Decided after it, everything resumed and was paused
        again about 1 ms later (C9). Where the platform has no idle time the return itself is the activity: somebody woke
        the displays."""
        state = self._owner.state
        if (self._closed or state.display_power_on or PAUSE_SETTINGS_SESSION in state.reasons
                or not self._on("auto_enabled")):
            return
        self._fire_due(answer_missing=self._stamp)

    def _fire_due(self, answer_missing: Callable[[], None] | None = None) -> None:
        """Add the reason of every time trigger due now. ``answer_missing``: the PC's idle time is unknown."""
        now = self._clock()
        idle_pending = not self._idle_fired and self._on("auto_idle_enabled")
        if idle_pending and now - self._last_move >= self._seconds("auto_idle_minutes"):
            if not self._take_platform_activity(now) and answer_missing is not None:
                answer_missing()
        if not self._time_fired and self._on("auto_time_enabled") and now - self._started >= self._seconds("auto_time_minutes"):
            self._time_fired = True
            logger.info("[AUTO_PAUSE] time trigger")
            self._owner.set_reason(PAUSE_AUTO_TIME, True)
        if idle_pending and now - self._last_move >= self._seconds("auto_idle_minutes"):
            self._idle_fired = True
            logger.info("[AUTO_PAUSE] idle trigger")
            self._owner.set_reason(PAUSE_AUTO_IDLE, True)

    # ------------------------------------------------------------------------------------------------ edges
    def _stamp(self) -> None:
        self._last_move = self._clock()

    def _take_platform_activity(self, now: float) -> bool:
        """At a due idle deadline only: activity elsewhere on the PC (or an app holding the display on) that is newer
        than the saver's own stamp moves it. No answer, or a failed probe, keeps the stamp. Whether it answered."""
        if self._activity is None:
            return False
        try:
            idle = self._activity()
        except Exception:
            logger.debug("[AUTO_PAUSE] activity probe failed", exc_info=True)
            return False
        if idle is None:
            return False
        self._last_move = max(self._last_move, now - max(0.0, float(idle)))
        return True

    def _on_reason_edge(self, reason: str, active: bool) -> None:
        """The owner's edges: Settings' pause holding disarms the deadline; its clearing stamps the idle clock (input
        inside the dialog never reached the saver) and re-arms; the displays' power does the same without the stamp.
        The idle reason clearing (a manual resume, or the trigger switched off) restarts the idle clock and re-arms."""
        if reason == PAUSE_AUTO_DISPLAY:
            if not active:
                self._forget_lost()     # a manual resume, the switch-off, or the display's return
        elif reason == PAUSE_AUTO_IDLE:
            if not active and self._idle_fired:
                self._idle_fired = False
                self._stamp()
                self.rearm()
        elif reason == PAUSE_SETTINGS_SESSION:
            if not active:
                self._stamp()
            self.rearm()
        elif reason == "display_power":
            if not active:
                self._cancel_grace()    # sleeping monitors leave the screen list: judged once they are awake (C10)
            elif self._lost:
                self._arm_grace()
            self.rearm()

    def note_move(self) -> None:
        """One input move: the idle stamp, nothing else. An idle pause holds until a manual resume (decision 12, revised
        by the operator, 13 Dec)."""
        self._stamp()

    _OFF_CLEARS = {
        "auto_enabled": (PAUSE_AUTO_TIME, PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY),
        "auto_time_enabled": (PAUSE_AUTO_TIME,),
        "auto_idle_enabled": (PAUSE_AUTO_IDLE,),
        "auto_display_enabled": (PAUSE_AUTO_DISPLAY,),
    }

    def on_setting_changed(self, key: str, value: Any) -> None:
        """A store edit of an AUTO-PAUSE key: switching AUTO-PAUSE, or one trigger, off clears the auto reason it already
        holds, live (a user pause stays); every edit re-arms the deadline (minutes, switches)."""
        key = str(key)
        if not key.startswith(_PREFIX + "auto_"):
            return
        if not _truthy(value) and key[len(_PREFIX):] in self._OFF_CLEARS:
            for reason in self._OFF_CLEARS[key[len(_PREFIX):]]:
                self._owner.set_reason(reason, False)
            if PAUSE_AUTO_DISPLAY in self._OFF_CLEARS[key[len(_PREFIX):]]:
                self._forget_lost()     # a grace still pending ends too
        self.rearm()

    def on_display_lost(self, key: str) -> None:
        """A display SRPSS is shown on disconnected (its screen key; ``screenRemoved`` or a topology-loss reconcile).
        The first loss arms the one grace; a loss while the grace runs or the pause holds joins the displays waited
        for."""
        if self._closed or not (self._on("auto_enabled") and self._on("auto_display_enabled")):
            return
        self._lost.add(str(key))
        if not self._owner.state.display_power_on:
            logger.info("[AUTO_PAUSE] display lost key=%s in the dark: its grace starts at the displays' return", key)
            return
        self._arm_grace()

    def _arm_grace(self) -> None:
        if self._grace is not None or PAUSE_AUTO_DISPLAY in self._owner.state.reasons:
            return
        logger.info("[AUTO_PAUSE] display lost keys=%s: %.0f s grace", ",".join(sorted(self._lost)),
                    DISPLAY_LOSS_GRACE_S)
        self._grace = None if self._schedule is None else self._schedule(DISPLAY_LOSS_GRACE_S, self._on_display_grace)
        if self._grace is None:
            self._on_display_grace()    # no scheduler (teardown): decide now

    def _cancel_grace(self) -> None:
        grace, self._grace = self._grace, None
        if grace is not None:
            try:
                grace.cancel()
            except Exception:
                pass

    def _on_display_grace(self) -> None:
        """The grace's end: one look at the screen list. A display back gives no pause; one still gone pauses."""
        self._grace = None
        if self._closed:
            return
        self._lost = {key for key in self._lost if not self._is_present(key)}
        if not self._lost:
            logger.info("[AUTO_PAUSE] display back within the grace: no pause")
        elif PAUSE_SETTINGS_SESSION in self._owner.state.reasons:
            logger.info("[AUTO_PAUSE] display still gone, Settings holds the pause: its close resumes")
            self._lost.clear()
        elif self._on("auto_enabled") and self._on("auto_display_enabled"):
            logger.info("[AUTO_PAUSE] display trigger keys=%s", ",".join(sorted(self._lost)))
            self._owner.set_reason(PAUSE_AUTO_DISPLAY, True)
        else:
            self._lost.clear()

    def on_displays_changed(self) -> None:
        """A settled topology change or a generation's ready edge: when every display waited for is back, a pending
        grace ends and a held ``auto_display`` clears (the resume glow plays); a different display does nothing."""
        if self._closed or not self._lost or not all(self._is_present(key) for key in self._lost):
            return
        held = PAUSE_AUTO_DISPLAY in self._owner.state.reasons
        logger.info("[AUTO_PAUSE] display back keys=%s%s", ",".join(sorted(self._lost)), ": resume" if held else "")
        self._forget_lost()
        if held:
            self._owner.set_reason(PAUSE_AUTO_DISPLAY, False)

    def _is_present(self, key: str) -> bool:
        if self._present is None:
            return False                # no screen list: a loss holds until a manual resume
        try:
            return bool(self._present(key))
        except Exception:
            logger.debug("[AUTO_PAUSE] screen list read failed", exc_info=True)
            return False

    def _forget_lost(self) -> None:
        self._lost.clear()
        self._cancel_grace()


__all__ = ["AutoPause", "DISPLAY_LOSS_GRACE_S"]
