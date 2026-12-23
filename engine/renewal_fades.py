"""The fades around a presentation renewal: one owner for the Settings exit and a layout load.

A renewal (``DisplayManager.renew_live_presentation``) replaces the widgets and the Visualizer of the kept display
generation; the windows, the wallpaper and its transitions stay. Around it, on the start-up reveal's own coordinator
(``QuickStartupRevealCoordinator``: one eased scalar for every display's reveal gate, no other timer):

* the old layer fades out (``start_fade_out``: the gates 1 -> 0, or from where a reveal it takes over left them);
* the gates close before the first retirement (``close_gates``), so everything admitted starts hidden;
* once the new layer is in, a short hold, then the gates open together (``start_reveal``);
* where PAUSED covers the renewal (the Settings exit), PAUSED and the dim lift only after that.

``RenewalFade`` names the lengths; who renews picks one. ``call_after_reveal`` runs what must wait for the end (the
garbage collector's freeze, a slot's picture)."""
from __future__ import annotations

import weakref
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from core.logging.logger import get_logger
from rendering.quick.startup_reveal import (
    QUICK_STARTUP_REVEAL_DELAY_MS,
    QUICK_STARTUP_REVEAL_DURATION_MS,
    QuickStartupRevealCoordinator,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class RenewalFade:
    """One user's lengths. ``paused_lift_ms``: PAUSED covers this renewal and lifts, this long, once the gates are open;
    None: PAUSED is not part of it, and the pause's own edges move PAUSED whatever this fade does. ``holds_input``: the
    displays take no input while the old layer fades out (nothing else holds them once the dialog is gone)."""

    name: str
    fade_out_ms: int
    hold_ms: int
    fade_in_ms: int
    paused_lift_ms: int | None = None
    holds_input: bool = False


#: The Settings exit. Its reveal is the start-up's (operator, 6 Dec: "co-ordinated like our co-ordinator does our start
#: ups, nice and very gentle"), behind the held PAUSED dim. Before it, once the dialog is gone, the old layer fades out
#: (operator, 6 Dec: "Fade out before the dim fades out? Gently."), 800 ms (operator, 7 Dec: 200 ms gentler than the
#: first 600). Only once the gates are open do PAUSED and the dim lift (operator, 7 Dec: "the PAUSED+DIM should ideally
#: last until the refade in is complete behind it"); lifting the dim brightens the whole screen, so it is gentler than
#: the open's fade in.
SETTINGS_EXIT = RenewalFade("settings exit", fade_out_ms=800, hold_ms=QUICK_STARTUP_REVEAL_DELAY_MS,
                            fade_in_ms=QUICK_STARTUP_REVEAL_DURATION_MS, paused_lift_ms=1500, holds_input=True)
#: A layout load: one key among several in a row, with no dim over it, so it answers at once and never waits. A further
#: load during either fade goes on from where the gates stand.
LAYOUT_LOAD = RenewalFade("layout load", fade_out_ms=350, hold_ms=60, fade_in_ms=600)


class RenewalFades:
    """One manager's renewal fades: at most one fade-out or one reveal at a time (GUI thread)."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self._fade = SETTINGS_EXIT                  # the renewal the gates are held for
        self._fade_out: QuickStartupRevealCoordinator | None = None
        self._on_faded: Callable[[], None] | None = None
        self._pending = False                       # from the gates' close until the reveal starts
        self._reveal: QuickStartupRevealCoordinator | None = None      # opening the gates, then lifting PAUSED
        self._opens_gates = True                    # False: a start-up reveal still waits for its displays and opens them
        self._completes_startup = False             # a start-up reveal taken over: this reveal's end is its completion
        self._after_reveal: tuple[Callable[[], None], ...] = ()

    # What runs ----------------------------------------------------------------------------------------------------------
    @property
    def is_fading_out(self) -> bool:
        return self._fade_out is not None

    @property
    def is_revealing(self) -> bool:
        """From the gates' close until the reveal's end, PAUSED's lift included."""
        return self._pending or self._reveal is not None

    @property
    def lifts_paused(self) -> bool:
        """The renewal in progress lifts PAUSED at its end, so a pause's end starts no lift of its own."""
        return self.is_revealing and self._fade.paused_lift_ms is not None

    def _live_manager(self) -> Any | None:
        manager = self._manager_ref()
        return None if manager is None or manager._retired else manager

    def _coordinator(self, manager: Any, sink: Callable[[Any, float], int], duration_ms: int, delay_ms: int,
                     completed: Callable[[int], None]) -> QuickStartupRevealCoordinator:
        """The start-up's coordinator over ``sink(manager, value)``, which runs only for this live generation."""
        generation = int(manager._runtime_generation or 0)
        manager_ref = self._manager_ref

        def _opacity_sink(value: float) -> int:
            owner = manager_ref()
            if owner is None or owner._retired or int(owner._runtime_generation or 0) != generation:
                return 0
            return sink(owner, value)

        coordinator = QuickStartupRevealCoordinator(runtime_generation=generation, opacity_sink=_opacity_sink,
                                                    duration_ms=duration_ms, delay_ms=max(0, int(delay_ms)),
                                                    parent=manager)
        coordinator.completed.connect(completed)
        return coordinator

    # The old layer goes ---------------------------------------------------------------------------------------------------
    def start_fade_out(self, fade: RenewalFade, on_faded: Callable[[], None]) -> bool:
        """Fade the widgets and the Visualizer out on every display and run ``on_faded`` once they are gone: the caller
        renews then, behind the closed gates. A start-up reveal or an earlier renewal's reveal still opening the gates is
        taken over, from where they stand and with what waits for its end. False when nothing is visible to fade (a
        retired manager, no live display, a fade-out already running, gates that are closed): the caller goes on at
        once. A cancelled fade-out never calls ``on_faded``."""

        manager = self._live_manager()
        if manager is None or self._fade_out is not None:
            return False
        gates = {int(unit.screen_index): float(unit.presenter.startup_reveal_opacity)
                 for unit in manager._live_quick_units()}
        start = max(gates.values(), default=0.0)
        if start <= 0.0 or not self._take_the_gates(manager):
            return False
        self._leave_the_reveal(manager, fade)
        even = len(set(gates.values())) == 1

        def sink(owner: Any, value: float) -> int:
            if even:
                return owner._apply_quick_startup_reveal_opacity(start * (1.0 - value))
            return sum(owner._apply_quick_startup_reveal_opacity(gate * (1.0 - value), screens=frozenset({screen}))
                       for screen, gate in gates.items())

        duration_ms = round(fade.fade_out_ms * start)
        self._fade, self._on_faded = fade, on_faded
        self._fade_out = self._coordinator(manager, sink, duration_ms, 0, self._fade_out_finished)
        if fade.holds_input:
            manager._hold_settings_input()
        logger.info("[RENEWAL] %s: fade-out started generation=%s from=%.2f fade_ms=%d", fade.name,
                    manager._runtime_generation, start, duration_ms)
        self._fade_out.start()
        return True

    def _fade_out_finished(self, generation: int) -> None:
        coordinator, self._fade_out = self._fade_out, None
        on_faded, self._on_faded = self._on_faded, None
        if coordinator is not None:
            coordinator.deleteLater()
        logger.info("[RENEWAL] %s: fade-out complete generation=%s", self._fade.name, generation)
        manager = self._manager_ref()
        held = self._fade.holds_input
        try:
            if on_faded is not None:
                on_faded()          # the renewal, behind the closed gates, and the reveal
        finally:
            if held and manager is not None:
                manager._release_settings_input_hold()

    def cancel_fade_out(self, *, restore: bool) -> None:
        """End a running fade-out without its continuation; ``restore`` reopens the gates it was closing."""

        coordinator, self._fade_out = self._fade_out, None
        self._on_faded = None
        if coordinator is None:
            return
        manager = self._manager_ref()
        if manager is not None and self._fade.holds_input:
            manager._release_settings_input_hold()
        coordinator.cancel()
        coordinator.deleteLater()
        logger.info("[RENEWAL] %s: fade-out cancelled restore=%s", self._fade.name, restore)
        if restore:
            self.reopen()
        else:
            self._run_after_reveal()

    def reopen(self) -> None:
        """Open every gate at once: nothing will be renewed behind them after all."""

        manager = self._live_manager()
        if manager is not None:
            manager._apply_quick_startup_reveal_opacity(1.0)
            self._publish_startup_completion(manager)
        self._run_after_reveal()

    # The gates --------------------------------------------------------------------------------------------------------------
    def _take_the_gates(self, manager: Any) -> bool:
        """Take the gates over from a start-up reveal that runs: this renewal's end is then its completion. False for one
        still waiting for its displays (no first wallpaper yet): it keeps the gates and opens them when they are ready."""

        startup = manager._quick_startup_reveal
        waiting = startup is not None and not startup.is_started
        if (startup is not None and startup.is_started and not startup.is_completed) or manager._late_startup_reveals:
            self._completes_startup = not manager._startup_reveal_emitted
            manager._cancel_quick_startup_reveal()
        return not waiting

    def _leave_the_reveal(self, manager: Any, fade: RenewalFade) -> None:
        """End the running reveal for ``fade``, which goes on from there. A Settings exit's reveal ends in PAUSED's lift: where
        ``fade`` has none, the pause's own fade takes PAUSED away, else it would stay over the running saver."""

        lift_is_left = self.lifts_paused and fade.paused_lift_ms is None
        self._stop_reveal()
        if lift_is_left:
            manager.settle_paused_overlay()

    def close_gates(self, fade: RenewalFade) -> None:
        """Close the reveal gate on every display before the renewal's retirements: each display's host and Visualizer
        controller store it for roots created later, so everything the renewal admits starts closed."""

        manager = self._manager_ref()
        self._leave_the_reveal(manager, fade)         # what waits for its end waits for this renewal's
        self._fade = fade
        self._opens_gates = self._take_the_gates(manager)
        manager._apply_quick_startup_reveal_opacity(0.0)
        self._pending = True

    # The new layer comes ------------------------------------------------------------------------------------------------------
    def start_reveal(self) -> None:
        """Once the renewal is admitted (and the Visualizer unparked): a hold, then one shared scalar opens every
        display's gate, so the widgets and the Visualizer come back together and nothing fades while the renewal still
        works. Then PAUSED lifts, where it covers this renewal. No-op unless a renewal closed the gates."""

        manager = self._live_manager()
        if manager is None or not self._pending:
            return
        self._pending = False
        fade, generation = self._fade, int(manager._runtime_generation or 0)
        if fade.paused_lift_ms is not None:
            manager._cancel_settings_paused_fade()
        if not self._opens_gates:
            logger.info("[RENEWAL] %s: reveal started generation=%s hold_ms=%d gates=start-up's", fade.name, generation,
                        fade.hold_ms)
            if fade.paused_lift_ms is not None:
                self.start_paused_lift(delay_ms=fade.hold_ms)
            else:
                self._run_after_reveal()
            return
        self._reveal = self._coordinator(
            manager, lambda owner, value: owner._apply_quick_startup_reveal_opacity(value), fade.fade_in_ms,
            fade.hold_ms, self._gates_opened)
        logger.info("[RENEWAL] %s: reveal started generation=%s hold_ms=%d fade_ms=%d lift_ms=%s", fade.name, generation,
                    fade.hold_ms, fade.fade_in_ms, fade.paused_lift_ms)
        self._reveal.start()

    def _gates_opened(self, generation: int) -> None:
        manager = self._live_manager()
        if self._fade.paused_lift_ms is None or manager is None or int(manager._runtime_generation or 0) != int(generation):
            self._reveal_finished(generation)       # nothing waits on a lift that never runs
            return
        self._drop_reveal()
        logger.info("[RENEWAL] %s: gates open, PAUSED lifting generation=%s", self._fade.name, generation)
        self.start_paused_lift(delay_ms=0)

    def start_paused_lift(self, *, delay_ms: int) -> None:
        """The reveal's second phase: PAUSED and the dim lift from where they stand (1 unless the session closed before
        its fade in ended), eased; its completion ends the reveal. It is the reveal while it runs, so a session reopened
        during it cancels it and fades PAUSED back from where it stands."""

        manager = self._live_manager()
        if manager is None:
            return
        # The lift lifts PAUSED only while nothing else pauses the saver (plan 13.6, the pause audit of 12 Dec): another
        # reason holding at Settings close (a user or AUTO-PAUSE pause) keeps it at full, and the end follows the state
        # as it changes during the lift (rebased from where the overlay stands, never a jump).
        base = {"opacity": manager._settings_paused_opacity, "value": 0.0, "end": None}
        previous_value = [0.0]

        def sink(owner: Any, value: float) -> int:
            end = 1.0 if owner._pause_state.paused else 0.0
            if base["end"] is not None and end != base["end"]:
                base["opacity"], base["value"] = owner._settings_paused_opacity, previous_value[0]
            base["end"] = end
            previous_value[0] = value
            span = max(1e-6, 1.0 - base["value"])
            progress = min(1.0, max(0.0, (value - base["value"]) / span))
            owner._project_settings_paused_opacity(base["opacity"] + (end - base["opacity"]) * progress)
            return 1

        # Resuming from a full PAUSED: the glow's pulse plays where the lift would start and the lift holds for it
        # (decision 13). A reason still holding keeps PAUSED at full: no resume, no pulse.
        if not manager._pause_state.paused and manager._settings_paused_opacity >= 1.0:
            delay_ms = max(int(delay_ms), manager._start_paused_glow_pulse(delay_ms=delay_ms))
        self._reveal = self._coordinator(manager, sink, int(self._fade.paused_lift_ms or 0), delay_ms,
                                         self._reveal_finished)
        self._reveal.start()

    def _reveal_finished(self, generation: int) -> None:
        self._drop_reveal()
        logger.info("[RENEWAL] %s: reveal complete generation=%s", self._fade.name, generation)
        manager = self._live_manager()
        if manager is not None:
            self._publish_startup_completion(manager)
        self._run_after_reveal()

    def cancel_reveal(self, *, open_gates: bool) -> None:
        """End a pending or running reveal (a session reopened during it, a renewal again, the generation's end):
        ``open_gates`` snaps every gate open, so no widget stays part-faded behind the session's overlay. Only a reveal
        that had started opens the gates: one still pending (a refusal re-parking for the fallback rebuild) keeps the
        renewal's half-built layer hidden until the rebuild replaces it."""

        if not self.is_revealing:
            return
        started = self._stop_reveal()
        manager = self._live_manager()
        if started and open_gates and self._opens_gates and manager is not None:
            manager._apply_quick_startup_reveal_opacity(1.0)
            self._publish_startup_completion(manager)
        logger.info("[RENEWAL] %s: reveal cancelled started=%s open_gates=%s", self._fade.name, started, open_gates)
        self._run_after_reveal()

    def displays_paused(self) -> None:
        """The displays pause (Settings opens, or the user pauses). A renewal PAUSED covers ends with its gates open, for
        PAUSED now comes back over it; one it does not cover goes on beneath."""

        if self._fade.paused_lift_ms is None:
            return
        self.cancel_fade_out(restore=True)
        self.cancel_reveal(open_gates=True)

    def end(self) -> None:
        """The generation ends: drop whatever runs, without its continuation."""

        self.cancel_fade_out(restore=False)
        self.cancel_reveal(open_gates=False)

    def _drop_reveal(self) -> None:
        reveal, self._reveal = self._reveal, None
        if reveal is not None:
            reveal.deleteLater()

    def _stop_reveal(self) -> bool:
        """Drop a pending or running reveal where the gates stand; whether one was running."""

        self._pending = False
        reveal = self._reveal
        if reveal is None:
            return False
        reveal.cancel()
        self._drop_reveal()
        return True

    # What waits for the end -----------------------------------------------------------------------------------------------
    def call_after_reveal(self, callback: Callable[[], None]) -> bool:
        """Run ``callback`` once the reveal has ended (or was cancelled); a further renewal that takes it over passes it
        on. False when no reveal is pending or running (the caller runs it itself)."""

        if not self.is_revealing:
            return False
        if callback not in self._after_reveal:
            self._after_reveal = (*self._after_reveal, callback)
        return True

    def _publish_startup_completion(self, manager: Any) -> None:
        if self._completes_startup:
            self._completes_startup = False
            manager._on_quick_startup_reveal_finished(int(manager._runtime_generation or 0))

    def _run_after_reveal(self) -> None:
        callbacks, self._after_reveal = self._after_reveal, ()
        for callback in callbacks:
            try:
                callback()
            except Exception:
                logger.debug("[RENEWAL] A callback after the reveal failed", exc_info=True)


__all__ = ["LAYOUT_LOAD", "SETTINGS_EXIT", "RenewalFade", "RenewalFades"]
