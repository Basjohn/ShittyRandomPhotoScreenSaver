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

AUTO-RESUME (decision 20, default OFF) is that manual resume made by the saver itself (``resume``), on either of two
edges and only while ``auto_*`` reasons alone hold the pause: never over a user, Settings or Minimize one.

* ``auto_resume_activity_enabled``: the next mouse or keyboard use anywhere on the PC, which the platform tells
  (``watch``, ``core.user_activity.watch_user_activity``), or movement over the saver. It is listened for exactly while
  such a pause holds, and nothing arrives while nobody is there, so a paused saver does no more than without it.
  ``input_taken`` hears it at once, before that input reaches a window: it does nothing but resume.
* ``auto_resume_display_enabled``: the displays' power coming back, or any lost display returning.

Nothing ends a pause in the dark or just after it: a wake, a return and the input that brought them are owed, and paid
once PAUSED has stayed a few seconds on the displays that came back (``settle``, then ``on_wake_settled``).

Settings are read from the store when evaluated, so an edit applies at once. Qt-free; the clock and the scheduler are
injectable.
"""
from __future__ import annotations

import time
from typing import Any, Callable

from core.logging.logger import get_logger
from engine.pause_owner import (
    AUTO_PAUSE_REASONS, PAUSE_AUTO_DISPLAY, PAUSE_AUTO_IDLE, PAUSE_AUTO_TIME, PAUSE_SETTINGS_SESSION, PauseOwner,
)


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

#: A pause's first moments count no activity: one that begins under a moving hand is seen before it ends.
ACTIVITY_RESUME_DELAY_S = 1.5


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
        watch: Callable[[Callable[[], bool]], Any] | None = None,
        input_taken: Callable[[], None] | None = None,
        settle: Callable[[], Any] | None = None,
    ) -> None:
        self._owner = owner
        self._read = read
        self._clock = clock
        self._schedule = schedule
        self._activity = activity       # seconds the PC has been idle, or None; asked at the idle deadline only
        self._present = present         # is the display with this screen key in the screen list? (decision 19)
        self._watch = watch             # tells the next input anywhere on the PC until it is taken (decision 20)
        self._input_taken = input_taken     # that input is spent on the resume (``runtime_input.note_auto_resume``)
        self._settle = settle           # begins the wake's settle on the live displays; ``on_wake_settled`` follows it
        self._unsettled = False         # the displays are dark, or just back: what ends a pause waits for the settle
        self._woke = False              # what it owes: the displays' wake,
        self._back: set[str] = set()    # the lost displays that returned,
        self._loss_over = False         # the last one's return, which ends the pause their loss began,
        self._used = False              # and input meanwhile, the hand that woke them
        self._listening = False         # an automatic pause waits for activity
        self._listen_from = 0.0
        self._watching: Any = None      # the platform's watch while listening; None where there is none
        self._activity_resume: Any = None       # the resume owed to the input just taken
        self._lost: set[str] = set()    # the displays a grace, a held auto_display or Auto-Resume waits for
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
        self._sync_listening()

    def _on_deadline(self) -> None:
        self._handle = None
        if not self._may_run():
            return
        self._fire_due()
        self.rearm()                    # an idle deadline that has moved on is re-armed to the new one

    def settle_before_wake(self) -> None:
        """The displays are about to return (the engine, before it tells the pause owner): a trigger that came due in the
        dark pauses now, so the wake is one edge, to a paused saver. Decided after it, everything resumed and was
        paused again about 1 ms later (C9). Where the platform has no idle time the return itself is the activity:
        somebody woke the displays. With Auto-Resume On Display Wake what came due in the dark never pauses, and a
        pause already held ends once the displays have settled (``on_wake_settled``)."""
        state = self._owner.state
        if (self._closed or state.display_power_on or PAUSE_SETTINGS_SESSION in state.reasons
                or not self._on("auto_enabled")):
            return
        if self._resumes_on("auto_resume_display_enabled"):
            if self._time_due(self._clock()):
                self._time_fired = True         # its one pause was this one
            self._stamp()
            self._woke = self._only_auto_holds()
            return
        self._fire_due(answer_missing=self._stamp)

    def _time_due(self, now: float) -> bool:
        return (not self._time_fired and self._on("auto_time_enabled")
                and now - self._started >= self._seconds("auto_time_minutes"))

    def _fire_due(self, answer_missing: Callable[[], None] | None = None) -> None:
        """Add the reason of every time trigger due now. ``answer_missing``: the PC's idle time is unknown."""
        now = self._clock()
        idle_pending = not self._idle_fired and self._on("auto_idle_enabled")
        if idle_pending and now - self._last_move >= self._seconds("auto_idle_minutes"):
            if not self._take_platform_activity(now) and answer_missing is not None:
                answer_missing()
        if self._time_due(now):
            self._time_fired = True
            logger.info("[AUTO_PAUSE] time trigger")
            self._owner.set_reason(PAUSE_AUTO_TIME, True)
        if idle_pending and now - self._last_move >= self._seconds("auto_idle_minutes"):
            self._idle_fired = True
            logger.info("[AUTO_PAUSE] idle trigger")
            self._owner.set_reason(PAUSE_AUTO_IDLE, True)

    # ------------------------------------------------------------------------------------------------ Auto-Resume
    def _resumes_on(self, key: str) -> bool:
        return self._on("auto_enabled") and self._on("auto_resume_enabled") and self._on(key)

    def _only_auto_holds(self) -> bool:
        reasons = self._owner.state.reasons
        return bool(reasons) and reasons <= AUTO_PAUSE_REASONS

    def _auto_resume(self, cause: str) -> bool:
        """The manual resume, made by the saver: only while nothing but AUTO-PAUSE holds the pause. Whether it ended
        one."""
        if self._closed or not self._only_auto_holds():
            return False
        logger.info("[AUTO_PAUSE] resume: %s", cause)
        return self._owner.manual_resume()

    def _sync_listening(self) -> None:
        """Listen for activity exactly while AUTO-PAUSE alone holds the pause and Resume On Activity is on."""
        wanted = (not self._closed and self._only_auto_holds() and self._resumes_on("auto_resume_activity_enabled"))
        if wanted == self._listening:
            return
        self._listening = wanted
        if wanted:
            self._listen_from = self._clock() + ACTIVITY_RESUME_DELAY_S
            try:
                self._watching = None if self._watch is None else self._watch(self._on_activity)
            except Exception:
                logger.exception("[AUTO_PAUSE] no PC-wide input notice: movement over the saver resumes")
            return
        owed, self._activity_resume = self._activity_resume, None
        watching, self._watching = self._watching, None
        for handle in (owed, watching):
            if handle is not None:
                try:
                    handle.cancel()
                except Exception:
                    logger.debug("[AUTO_PAUSE] activity watch did not end cleanly", exc_info=True)

    def _on_activity(self) -> bool:
        """Input somewhere on the PC while listening: whether it was taken (the platform's watch then hears no more).
        The resume follows from the event loop, never from inside the watch's own window procedure."""
        if self._activity_resume is not None:
            return True                 # already taken, its resume is on its way
        if not self._listening or self._clock() < self._listen_from:
            return False
        if self._unsettled:
            self._used = True           # it woke the displays: it resumes once they have settled
            return True
        self._activity_resume = None if self._schedule is None else self._schedule(0.0, self._resume_for_activity)
        if self._activity_resume is None:
            return False
        if self._input_taken is not None:
            self._input_taken()         # now: the same input may reach the saver's window before the resume runs
        return True

    def _resume_for_activity(self) -> None:
        self._activity_resume = None
        if self._listening:
            self._auto_resume("activity")

    # ------------------------------------------------------------------------------------------------ the wake's settle
    def _begin_settle(self) -> None:
        """The displays are back, by their power or one of them on its own. PAUSED stays while Windows settles them: it
        may still drop and return one, and each return or new display generation begins the settle again (decision 20).
        Nothing waits where no automatic pause holds alone, or where nothing could end it. Where no display can show it
        yet, the next generation's ready edge begins it."""
        self._unsettled = True
        owed = self._woke or self._back or self._loss_over or self._listening
        if self._settle is None or not owed or not self._only_auto_holds():
            self.on_wake_settled()
        else:
            self._settle()

    def on_wake_settled(self) -> None:
        """The settle ran its length on live displays: what it owes ends the pause now, by today's settings."""
        if self._closed or not self._unsettled or not self._owner.state.display_power_on:
            return
        self._unsettled = False
        wakes = self._resumes_on("auto_resume_display_enabled")
        cause = ("the displays' wake" if wakes and self._woke else "a display's return" if wakes and self._back
                 else "activity" if self._used and self._resumes_on("auto_resume_activity_enabled") else "")
        loss_over, self._loss_over = self._loss_over, False
        self._forget_owed()
        if cause:
            self._auto_resume(cause)
        if loss_over:
            self._owner.set_reason(PAUSE_AUTO_DISPLAY, False)
        self._sync_listening()

    def _forget_owed(self) -> None:
        self._woke = self._used = False
        self._back.clear()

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
        The idle reason clearing (a manual resume, or the trigger switched off) restarts the idle clock and re-arms.
        Every edge settles whether activity is listened for."""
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
                self._unsettled = True
            else:
                if self._lost:
                    self._arm_grace()
                self._begin_settle()
            self.rearm()
        if not self._only_auto_holds():
            self._forget_owed()         # resumed, or someone else's pause now: a settle still running ends nothing
        self._sync_listening()

    def note_move(self) -> None:
        """One input move over the saver: the idle stamp, and activity while an automatic pause listens for it. Without
        Auto-Resume an idle pause holds until a manual resume (decision 12, revised by the operator, 13 Dec)."""
        self._stamp()
        if self._listening:
            self._on_activity()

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
        if key == _PREFIX + "auto_display_enabled" or not self._follows_lost():
            self._forget_lost()         # a grace still pending ends too; an earlier loss never pauses afterwards
        self.rearm()
        self._sync_listening()

    def _follows_lost(self) -> bool:
        """Whether a lost display's return means anything: its loss pauses, or its return resumes."""
        return self._on("auto_enabled") and (
            self._on("auto_display_enabled") or self._resumes_on("auto_resume_display_enabled"))

    def on_display_lost(self, key: str) -> None:
        """A display SRPSS is shown on disconnected (its screen key; ``screenRemoved`` or a topology-loss reconcile).
        The first loss arms the one grace; a loss while the grace runs or the pause holds joins the displays waited
        for. Auto-Resume On Display Wake waits for its return whether or not the loss pauses. One lost while the
        displays settle begins that again now: its topology change is told only some 250 ms later."""
        if self._closed or not self._follows_lost():
            return
        self._lost.add(str(key))
        self._back.discard(str(key))    # back and gone again: no return
        self._loss_over = False
        if not self._owner.state.display_power_on:
            logger.info("[AUTO_PAUSE] display lost key=%s in the dark: its grace starts at the displays' return", key)
            return
        self._arm_grace()
        if self._unsettled:
            self._begin_settle()

    def _arm_grace(self) -> None:
        if (self._grace is not None or PAUSE_AUTO_DISPLAY in self._owner.state.reasons
                or not self._on("auto_display_enabled")):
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
        """A settled topology change or a generation's ready edge. A lost display back is no longer waited for, and
        begins the settle, after which, with Auto-Resume On Display Wake, the first one ends every automatic pause, as
        a wake does: one that never returns holds nothing up. Once every one is back a pending grace ends, and a held
        ``auto_display`` clears with the settle (the resume glow plays). A different display does nothing, but any
        change while the displays settle begins that again."""
        back = set() if self._closed else {key for key in self._lost if self._is_present(key)}
        if back:
            logger.info("[AUTO_PAUSE] display back keys=%s, still lost=%s", ",".join(sorted(back)),
                        ",".join(sorted(self._lost - back)) or "-")
            self._lost -= back
            self._back |= back
            if not self._lost:
                self._forget_lost()
                self._loss_over = True
        if (back or self._unsettled) and self._owner.state.display_power_on and not self._closed:
            self._begin_settle()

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


__all__ = ["ACTIVITY_RESUME_DELAY_S", "AutoPause", "DISPLAY_LOSS_GRACE_S"]
