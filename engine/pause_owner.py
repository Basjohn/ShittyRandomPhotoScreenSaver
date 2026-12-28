"""The one pause owner (design ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` section 3).

One engine-scoped owner holds every reason the saver is paused, and the console display power, as one composed
state. Every trigger enters and leaves through ``set_reason`` (display power through ``set_display_power``); no
trigger writes an effect itself. The owner's one sink, the live display generation (``engine.displays_pause``), applies the
composed state as a whole (``apply_pause_state``), so clearing one reason never undoes another: the saver stays
paused while any reason remains, and the display-power park survives every pause reason's end.

GUI thread only, and lock-free on purpose: every caller is an engine signal slot or Settings session code. A trigger
from another thread posts to the GUI thread first.

Pause reasons (any present: paused):

* ``settings_session``: a Settings session is open over the running displays (``engine.settings_session``). It takes
  an earlier pause over (design decision 11): the user and AUTO-PAUSE reasons end at its edge and none is added while it
  holds, so its close is the resume.
* ``user``: the overlay Pause glyph (step 11) or the P key.
* ``auto_time``, ``auto_idle``, ``auto_display``: AUTO-PAUSE's triggers (step 11).
* ``minimized``: the overlay Minimize glyph (step 11).

What paused means is the sink's (the Visualizer parked, every image transition a Crossfade, draw-only widget work
and provider cadences suspended through the widget hosts' suspension edge, the PAUSED overlay shown). Display power
keeps its own stronger effects (rotation stopped by the engine, transitions snapped, the Visualizer parked); the
Expanded Visualizer's per-display cover keeps its own fact (the takeover coordinator's covered unit) and the same
suspension edge, and meets the pause in ``PauseState.crossfade_screens``.

The owner outlives display generations: a generation binds at construction (and is brought to the current state at
once, as a generation built while the displays are off always was) and unbinds at its retirement. Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Iterable, Protocol

from core.logging.logger import get_logger

logger = get_logger(__name__)

PAUSE_SETTINGS_SESSION = "settings_session"
PAUSE_USER = "user"
PAUSE_AUTO_TIME = "auto_time"
PAUSE_AUTO_IDLE = "auto_idle"
PAUSE_AUTO_DISPLAY = "auto_display"
PAUSE_MINIMIZED = "minimized"
#: The Dashboard's: our Screensaver is on the screen (``core.running_apps``). One Visualizer and one listener at a time
#: (operator, 23 Dec); only the saver's end clears it.
PAUSE_SAVER = "screensaver"
#: The reasons a manual resume (Space, P or the overlay Pause glyph) clears (design decision 11):
#: the user's own pause and every AUTO-PAUSE reason. Never ``settings_session`` (only the session's close), ``minimized``,
#: ``screensaver`` or the console display power.
MANUAL_RESUME_REASONS = ("user", "auto_time", "auto_idle", "auto_display")
#: The reasons AUTO-PAUSE alone adds: a pause held by nothing else is what Auto-Resume may end (decision 20).
AUTO_PAUSE_REASONS = frozenset((PAUSE_AUTO_TIME, PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY))
PAUSE_REASONS = (PAUSE_SETTINGS_SESSION, PAUSE_USER, PAUSE_AUTO_TIME, PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY,
                 PAUSE_MINIMIZED, PAUSE_SAVER)


@dataclass(frozen=True)
class PauseState:
    """The composed state the sink applies; immutable, compared edge to edge."""

    reasons: frozenset[str] = field(default_factory=frozenset)
    display_power_on: bool = True
    display_power_generation: int = 0

    @property
    def paused(self) -> bool:
        return bool(self.reasons)

    @property
    def work_held(self) -> bool:
        """Work nobody can use is held: paused for any reason, or the displays off (design decision 2, "One rule for
        hidden work"). The widget providers (``engine.displays_pause``), the RSS refresh and
        Media's reconcile (``ScreensaverEngine._apply_work_held``) follow it and catch up once when it ends."""
        return self.paused or not self.display_power_on

    def crossfade_screens(self, selected: Iterable[int], covered: Iterable[int] = ()) -> frozenset[int]:
        """The screens whose image transitions run as the Crossfade: every selected screen while paused, else the
        selected screens the Expanded Visualizer covers."""
        selected = frozenset(int(screen) for screen in selected)
        if self.paused:
            return selected
        return selected & frozenset(int(screen) for screen in covered)


class PauseSink(Protocol):
    def apply_pause_state(self, state: PauseState, previous: PauseState | None) -> bool:
        """Apply ``state`` (``previous`` is what the sink last applied, None right after it is bound); whether the
        Visualizer's park changed. One with displays has ``attach_pause_owner`` too, to be told who owns the pause, and
        ``begin_wake_settle``, to keep PAUSED while they settle after a wake."""


class PauseOwner:
    """The composed pause reasons and display power; one bound sink applies them."""

    def __init__(self) -> None:
        self._state = PauseState()
        self._sink: PauseSink | None = None
        self._applied: PauseState | None = None      # what the bound sink has applied (None: nothing yet)
        self._observers: list = []                   # callbacks (reason, active) after a reason edge

    def observe(self, callback) -> None:
        """Register ``callback(reason, active)``, called after every reason edge ``set_reason`` or ``manual_resume``
        makes (AUTO-PAUSE restarts its idle clock at Settings' exit and at a manual resume this way). The owner outlives
        generations; so do its observers."""
        if callback not in self._observers:
            self._observers.append(callback)

    @property
    def state(self) -> PauseState:
        return self._state

    @property
    def paused(self) -> bool:
        return self._state.paused

    @property
    def reasons(self) -> frozenset[str]:
        return self._state.reasons

    @property
    def sink(self) -> PauseSink | None:
        return self._sink

    def bind(self, sink: PauseSink) -> bool:
        """Bind the live display generation and bring it to the current state at once (a generation built while
        paused or while the displays are off starts that way). Replaces any previously bound sink."""
        self._sink = sink
        self._applied = None
        attach = getattr(sink, "attach_pause_owner", None)
        if callable(attach):
            attach(self)
        return self._apply()

    def unbind(self, sink: PauseSink) -> None:
        """The generation retires: it no longer receives edges (the state itself is kept for the next one)."""
        if self._sink is sink:
            self._sink = None
            self._applied = None

    def set_reason(self, reason: str, active: bool) -> bool:
        """Add or clear one pause reason. Adding a present reason or clearing an absent one changes nothing; an
        unknown reason is refused (``ValueError``). ``settings_session`` takes the user and AUTO-PAUSE reasons over in
        its own edge, and none of them is added while it holds. Returns whether the bound sink's Visualizer park
        changed."""
        if reason not in PAUSE_REASONS:
            raise ValueError(f"unknown pause reason {reason!r}; known: {PAUSE_REASONS}")
        reasons = set(self._state.reasons)
        if active and reason in MANUAL_RESUME_REASONS and PAUSE_SETTINGS_SESSION in reasons:
            logger.info("[PAUSE] %s not added: Settings holds the pause", reason)
            return False
        taken_over = sorted(reasons & set(MANUAL_RESUME_REASONS)) if active and reason == PAUSE_SETTINGS_SESSION else []
        reasons.difference_update(taken_over)
        reasons.add(reason) if active else reasons.discard(reason)
        if frozenset(reasons) == self._state.reasons:
            return False
        self._state = replace(self._state, reasons=frozenset(reasons))
        logger.info("[PAUSE] %s %s%s reasons=%s", reason, "added" if active else "cleared",
                    f" taking over {','.join(taken_over)}" if taken_over else "", ",".join(sorted(reasons)) or "-")
        for ended in taken_over:            # one edge for the sink; each ended reason for the observers
            for callback in tuple(self._observers):
                self._notify(callback, ended, False)
        for callback in tuple(self._observers):
            self._notify(callback, reason, bool(active))
        return self._apply()

    @staticmethod
    def _notify(callback, reason: str, active: bool) -> None:
        """One observer's failure never stops the others or the state's application (``_apply`` always runs)."""
        try:
            callback(reason, active)
        except Exception:
            logger.exception("[PAUSE] observer failed for %s", reason)

    @property
    def manually_resumable(self) -> bool:
        """Whether a manual resume would clear anything: a user or AUTO-PAUSE reason holds."""
        return any(reason in self._state.reasons for reason in MANUAL_RESUME_REASONS)

    def manual_resume(self) -> bool:
        """The one manual unpausing call (design decision 11): clear ``user`` and every ``auto_*`` reason in one edge.
        ``settings_session``, ``minimized``, ``screensaver`` and the display power stay (a resume while Settings holds leaves the
        display paused for the session). Returns whether a reason was cleared. It never starts a pause."""
        held = self._state.reasons & frozenset(MANUAL_RESUME_REASONS)
        if not held:
            return False
        self._state = replace(self._state, reasons=self._state.reasons - held)
        logger.info("[PAUSE] manual resume cleared=%s reasons=%s", ",".join(sorted(held)),
                    ",".join(sorted(self._state.reasons)) or "-")
        for reason in sorted(held):         # one edge for the sink; each cleared reason for the observers
            for callback in tuple(self._observers):
                self._notify(callback, reason, False)
        self._apply()
        return True

    def set_display_power(self, on: bool, *, generation: int = 0) -> bool:
        """The console display power edge (``core.display_power`` through the engine): registered here and applied by
        the sink with its own effects. Returns whether the bound sink's Visualizer park changed."""
        state = replace(self._state, display_power_on=bool(on), display_power_generation=int(generation))
        if state == self._state:
            return False
        changed_power = state.display_power_on != self._state.display_power_on
        self._state = state
        if changed_power:
            for callback in tuple(self._observers):
                self._notify(callback, "display_power", bool(on))
        return self._apply()

    def _apply(self) -> bool:
        sink = self._sink
        if sink is None or self._state == self._applied:
            return False
        previous, self._applied = self._applied, self._state
        return bool(sink.apply_pause_state(self._state, previous))


__all__ = [
    "AUTO_PAUSE_REASONS",
    "MANUAL_RESUME_REASONS",
    "PAUSE_AUTO_DISPLAY",
    "PAUSE_AUTO_IDLE",
    "PAUSE_AUTO_TIME",
    "PAUSE_MINIMIZED",
    "PAUSE_REASONS",
    "PAUSE_SAVER",
    "PAUSE_SETTINGS_SESSION",
    "PAUSE_USER",
    "PauseOwner",
    "PauseSink",
    "PauseState",
]
