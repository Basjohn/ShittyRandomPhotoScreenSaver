"""What a pause looks like: one owner for the PAUSED overlay on every display of one generation.

``DisplaysPause.apply_pause_state`` says when the displays pause and resume; the renewal's fades
(``engine.renewal_fades``) lift PAUSED at a Settings exit. This owner holds the rest, each as one eased scalar on the
start-up reveal's coordinator (``engine.generation_fade``) and nothing between them:

* the dim and PAUSED fade in and out (``fade_to``); a resume first waits for the Visualizer's renewed session;
* the glow pulses once after the fade in and once before the fade out (``start_glow_pulse``);
* against burn-in PAUSED moves to its next spot every ten minutes (``sync_move``);
* after a wake PAUSED stays on the displays while they settle (``begin_wake_settle``).

The decisions named here are those of ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``. GUI thread only."""
from __future__ import annotations

import math
import weakref
from collections.abc import Callable
from typing import Any

from core.logging.logger import get_logger
from engine.generation_fade import generation_fade
from rendering.quick.startup_reveal import QuickStartupRevealCoordinator

logger = get_logger(__name__)

#: The dim and PAUSED, in and out. At a Settings session's open the fade comes first (operator, 6 Dec: "The pause fade
#: can be first"): the session builds and shows its dialog once PAUSED is fully up (``fade_in``).
SETTINGS_PAUSED_FADE_MS = 600
#: The glow's one gentle pulse (decision 13): after the dim's fade in when pausing, before its fade out when resuming
#: (the resume's fade holds for it). The coordinator's easing, sin-shaped.
PAUSED_GLOW_PULSE_MS = 1100        # operator, 12 Dec: 300 ms gentler and slower than the first 800
#: The longest a resume holds PAUSED for the Visualizer's renewed session (decision 13): its helper takes about 1 s, and
#: the pulse covers that; past this the rest of the display is worth more than the wait.
RESUME_LIFT_DEADLINE_MS = 3000
#: How long PAUSED stays on displays that just came back, by a wake or a lost one's return, before the pause that ends
#: with it lifts (decision 20; operator, 17 Dec: "a ~5 second buffer ... wakes take time to settle in windows").
WAKE_SETTLE_MS = 5000
#: PAUSED moves (burn-in; decision 16; opt-in, ``accessibility.pause.move_enabled``): every 10 minutes while the overlay
#: is fully in and Float is off, one move dips PAUSED's own opacity out and back in, changing its spot at the bottom (the
#: dim stays). The spots (the centre, then the four quadrant centres) are the scene's (``DisplayScene.qml``,
#: ``pausedSpotOffset``).
PAUSED_MOVE_INTERVAL_MS = 600_000
PAUSED_MOVE_MS = 2400
PAUSED_SPOT_COUNT = 5


def _unit(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _end(coordinator: QuickStartupRevealCoordinator | None) -> None:
    if coordinator is not None:
        coordinator.cancel()            # nothing to one that has completed
        coordinator.deleteLater()


class PausedOverlay:
    """One manager's PAUSED overlay: at most one fade, one pulse, one move and one settle at a time."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self.opacity = 0.0              # the dim's and PAUSED's, as last projected on every display
        self._fade: QuickStartupRevealCoordinator | None = None
        self._on_faded: Callable[[], None] | None = None
        self._lift_wait = 0             # the resume's wait for the Visualizer: its serial, moved on when it ends
        self._lift_deadline: Any = None
        self._pulse: QuickStartupRevealCoordinator | None = None
        self._settle: QuickStartupRevealCoordinator | None = None
        self._move: QuickStartupRevealCoordinator | None = None
        self._move_deadline: Any = None
        self._spot = 0                  # 0 the centre, 1-4 the quadrant centres
        self._own_opacity = 1.0         # PAUSED's own: below 1 only inside a move's dip
        self._resumable = False         # what the displays were last told about a click on PAUSED

    # The displays -------------------------------------------------------------------------------------------------------
    def _live_manager(self) -> Any | None:
        manager = self._manager_ref()
        return None if manager is None or manager._retired else manager

    def _shown_manager(self) -> Any | None:
        """The live manager while it has a display to show anything on."""
        manager = self._live_manager()
        return manager if manager is not None and manager._live_quick_units() else None

    def _tell(self, setter: str, *values: object, failed: Callable[..., None] = logger.debug) -> None:
        """One value for every display's scene, which writes only a change."""
        manager = self._manager_ref()
        for unit in manager._live_quick_units() if manager is not None else ():
            try:
                getattr(unit.runtime.scene_controller, setter)(*values)
            except Exception:
                failed("[PAUSE] %s failed screen=%s", setter, unit.screen_index, exc_info=True)

    def _look(self) -> Any | None:
        manager = self._live_manager()
        if manager is None or manager.settings_manager is None:
            return None
        from rendering.quick.paused_look import resolve_paused_look

        try:
            return resolve_paused_look(manager.settings_manager.get)
        except Exception:
            logger.debug("[PAUSE] The PAUSED look is unreadable: no glow and no move", exc_info=True)
            return None

    def _deadline(self, manager: Any, delay_ms: int, due: Callable[["PausedOverlay"], None]) -> Any:
        """``due(overlay)`` once after ``delay_ms``, unless this generation has ended by then."""
        overlay_ref = weakref.ref(self)

        def _due() -> None:
            overlay = overlay_ref()
            if overlay is not None and overlay._live_manager() is not None:
                due(overlay)

        _due._srpss_runtime_generation = manager._runtime_generation
        from core.threading.manager import ThreadManager

        return (manager._thread_manager or ThreadManager).single_shot(delay_ms, _due)

    def apply_look(self, unit: Any) -> list[bool]:
        """PAUSED's look (Accessibility, PAUSE; the active Widget Theme's ``overlay.paused.*`` roles) on one display, from
        the store. Re-callable; a value no setter refuses changes nothing."""
        manager = self._manager_ref()
        if manager is None or manager.settings_manager is None:
            return []
        from rendering.quick.display_look import apply_paused_look

        scene = unit.runtime.scene_controller
        applied = [apply_paused_look(scene, manager.settings_manager)]
        # A display built mid-pause joins the spot; one mid-move keeps the dip (a look edit never pops PAUSED in).
        scene.set_paused_spot(self._spot, self._own_opacity)
        scene.set_paused_resumable(manager.pause.click_resumes)
        self.sync_move()                # Float on or off decides the moves
        return applied

    def project_click(self, resumes: bool) -> None:
        """Whether a click on PAUSED resumes, when that changes (a display built later reads it in ``apply_look``)."""
        if resumes != self._resumable:
            self._resumable = resumes
            self._tell("set_paused_resumable", resumes)

    def project_shield(self, paused: bool) -> None:
        """No click or wheel passes through PAUSED while any pause reason holds (decision 17); it ends with the pause, not
        with the overlay's fade."""
        self._tell("set_paused_shield", paused, failed=logger.error)

    def set_opacity(self, opacity: float) -> None:
        self.opacity = _unit(opacity)
        if self.opacity <= 0.0 and (self._spot != 0 or self._move is not None):
            self._disarm_move()         # faded out: the next pause starts at the centre
            self._cancel_move()
            self._set_spot(0, 1.0)
        self._tell("set_settings_paused_opacity", self.opacity)

    # The dim and PAUSED, in and out ---------------------------------------------------------------------------------------
    def settle(self) -> None:
        """Bring PAUSED to where the pause state says: a further renewal took over the reveal that was to lift it
        (``RenewalFades.start_fade_out``)."""
        manager = self._live_manager()
        if manager is not None:
            self.fade_to(1.0 if manager.pause.state.paused else 0.0, start=True)

    def fade_to(self, target: float, *, start: bool) -> None:
        """Fade PAUSED to ``target`` on every live display, from where it stands. Without ``start`` it waits for the
        Settings session, which starts it (``fade_in``)."""
        self.cancel_fade()
        manager, origin, target = self._live_manager(), self.opacity, _unit(target)
        if manager is None or origin == target:
            return
        lifts = target < origin and start
        # Resuming from a full PAUSED: the glow's pulse plays first and the dim's fade out holds for it (decision 13).
        hold_ms = self.start_glow_pulse() if lifts and origin >= 1.0 else 0
        if lifts and self._waits_for_the_visualizer(manager):
            return
        self._run_fade(manager, target, delay_ms=hold_ms, start=start)

    def _waits_for_the_visualizer(self, manager: Any) -> bool:
        """The resume's one sequence (decision 13): PAUSED lifts once the pulse has settled and the Visualizer's renewed
        session has brought a frame, so it never leaves an old, frozen picture behind; after ``RESUME_LIFT_DEADLINE_MS``
        it lifts all the same. False when no renewal is waiting (no Visualizer, the Settings session's warm park, dark
        displays): the fade runs at once."""
        wait = getattr(manager.visualizer_admission.visualizer, "call_when_renewed", None)
        if not callable(wait):
            return False
        serial, overlay_ref = self._lift_wait, weakref.ref(self)

        def shown() -> None:
            overlay = overlay_ref()
            if overlay is not None:
                overlay._lift(serial, "the Visualizer's first frame")

        if not wait(shown):
            return False
        self._lift_deadline = self._deadline(manager, RESUME_LIFT_DEADLINE_MS,
                                             lambda overlay: overlay._lift(serial, "the deadline"))
        return True

    def _drop_lift_wait(self) -> None:
        self._lift_wait += 1
        deadline, self._lift_deadline = self._lift_deadline, None
        if deadline is not None:
            deadline.cancel()

    def _lift(self, serial: int, cause: str) -> None:
        manager = self._live_manager()
        if serial != self._lift_wait or manager is None or manager.pause.state.paused:
            return                      # already lifted, or paused again: that edge owns the overlay
        self._drop_lift_wait()
        delay_ms = int(self._pulse.remaining_ms) if self._pulse is not None else 0
        logger.info("[PAUSE] PAUSED lifts: %s, in %d ms", cause, delay_ms)
        self._run_fade(manager, 0.0, delay_ms=delay_ms, start=True)

    def _run_fade(self, manager: Any, target: float, *, delay_ms: int, start: bool) -> None:
        origin = self.opacity
        self._fade = generation_fade(
            manager, lambda _manager, value: self.set_opacity(origin + (target - origin) * value),
            SETTINGS_PAUSED_FADE_MS, delay_ms, self._fade_finished)
        if start:
            self._fade.start()

    def fade_in(self, on_faded: Callable[[], None]) -> bool:
        """The open session's fade, readied by its pause, runs now and ``on_faded`` once PAUSED is fully up (the session
        builds and shows its dialog then, so nothing else shares the GUI thread with the fade). False when there is
        nothing to fade (no live display, PAUSED already up, a retired manager): the caller goes on at once. A cancelled
        fade (an abandoned or aborted open) never calls ``on_faded``."""
        manager = self._shown_manager()
        if manager is None or self._fade is None or self._fade.is_started:
            return False
        self._on_faded = on_faded
        manager.pause.hold_input()
        self._fade.start()
        return True

    def _fade_finished(self, _generation: int) -> None:
        fade, self._fade = self._fade, None
        on_faded, self._on_faded = self._on_faded, None
        _end(fade)
        manager = self._manager_ref()
        # Pausing: the dim and PAUSED are fully in, so the glow's pulse plays now (decision 13), before the session's
        # dialog is built (its modal loop keeps the pulse's animation running).
        if self.opacity >= 1.0 and manager is not None and manager.pause.state.paused:
            self.start_glow_pulse()
        self.sync_move()
        try:
            if on_faded is not None:
                on_faded()              # the session builds and shows its modal dialog: it holds the displays from here
        finally:
            if manager is not None:
                manager.pause.release_input()

    def cancel_fade(self) -> None:
        self._drop_lift_wait()          # a lift still waiting for the Visualizer goes with it
        fade, self._fade = self._fade, None
        self._on_faded = None
        manager = self._manager_ref()
        if manager is not None:
            manager.pause.release_input()
        _end(fade)

    # The glow ---------------------------------------------------------------------------------------------------------------
    def start_glow_pulse(self, *, delay_ms: int = 0) -> int:
        """One gentle pulse of PAUSED's glow on every live display (decision 13), after ``delay_ms``, shaped sin(pi * v)
        so it swells and settles to 0. Returns the milliseconds until it has settled, which a resume's fade holds for. A
        pulse already running is never cut or restarted (that would snap the glow): its remaining time is returned. 0
        (nothing started) when the glow is off, the manager is retired or no display shows."""
        if self._pulse is not None and self._pulse.remaining_ms > 0:
            return int(self._pulse.remaining_ms)
        self._cancel_pulse()
        manager, look = self._shown_manager(), self._look()
        if manager is None or look is None or look.resume_glow <= 0.0:
            return 0
        delay_ms = max(0, int(delay_ms))
        self._pulse = generation_fade(
            manager, lambda _manager, value: self._tell("set_paused_glow_factor", math.sin(math.pi * value)),
            PAUSED_GLOW_PULSE_MS, delay_ms, self._cancel_pulse)
        self._pulse.start()
        return delay_ms + PAUSED_GLOW_PULSE_MS

    def _cancel_pulse(self, _generation: int = 0) -> None:
        """At its own end or before it."""
        pulse, self._pulse = self._pulse, None
        if pulse is not None:
            _end(pulse)
            self._tell("set_paused_glow_factor", 0.0)

    # After a wake -----------------------------------------------------------------------------------------------------------
    def begin_wake_settle(self) -> bool:
        """The displays just came back to an automatic pause: the manager's ``wake_settled`` follows once PAUSED has
        stayed ``WAKE_SETTLE_MS`` on them (decision 20). A coordinator holding its gate and nothing more: one finite
        pause, so no timer, poll or tick. Begun again it starts over; it ends with this generation, and False (no live
        display yet) leaves it to the next one's ready edge."""
        self._cancel_settle()
        manager = self._shown_manager()
        if manager is None:
            return False
        self._settle = generation_fade(manager, lambda _manager, _value: 0, 0, WAKE_SETTLE_MS, self._settled)
        self._settle.start()
        logger.info("[PAUSE] The displays are back: PAUSED stays %d ms while they settle", WAKE_SETTLE_MS)
        return True

    def _settled(self, _generation: int) -> None:
        self._cancel_settle()
        manager = self._manager_ref()
        if manager is not None:
            manager.wake_settled.emit()

    def _cancel_settle(self) -> None:
        settle, self._settle = self._settle, None
        _end(settle)

    # The moves against burn-in ----------------------------------------------------------------------------------------------
    def _moves_wanted(self) -> bool:
        """Move Every 10 Minutes is on (opt-in) and Float, which moves PAUSED already, is off, both as the look reads
        them, so the moves and the scene's Float never disagree."""
        look = self._look()
        return look is not None and look.move_enabled and not look.float_enabled

    def _fully_shown_manager(self) -> Any | None:
        """The live manager while PAUSED is fully in on lit displays: the only time the moves run."""
        manager = self._shown_manager()
        state = None if manager is None else manager.pause.state
        return manager if state is not None and state.display_power_on and state.paused and self.opacity >= 1.0 else None

    def sync_move(self) -> None:
        """The burn-in moves (decision 16) follow the overlay, the display power, their setting and Float. Fully in on lit
        displays, the move on and Float off: the next move's deadline is armed (a running move arms it when it ends). The
        move off or Float on: no deadline, and PAUSED away from the centre makes one move home (Float's tick waits for
        the centre). Not fully in: no deadline; the spot returns to the centre once the overlay has faded out
        (``set_opacity``). Dark: no deadline, and a running move ends with PAUSED whole at the spot it reached; the
        power-on edge arms a fresh deadline."""
        manager = self._fully_shown_manager()
        if manager is None:
            self._disarm_move()
            dark = self._manager_ref()
            if self._move is not None and dark is not None and not dark.pause.state.display_power_on:
                self._cancel_move()
                self._set_spot(self._spot, 1.0)
        elif self._move is not None:
            return
        elif not self._moves_wanted():
            self._disarm_move()
            if self._spot != 0:
                self._start_move(manager, 0)
        elif self._move_deadline is None or not self._move_deadline.active:
            self._move_deadline = self._deadline(manager, PAUSED_MOVE_INTERVAL_MS, PausedOverlay._move_due)

    def _disarm_move(self) -> None:
        deadline, self._move_deadline = self._move_deadline, None
        if deadline is not None:
            deadline.cancel()

    def _move_due(self) -> None:
        self._move_deadline = None
        manager = self._fully_shown_manager()
        if manager is None or self._move is not None or not self._moves_wanted():
            self.sync_move()
        else:
            self._start_move(manager, (self._spot + 1) % PAUSED_SPOT_COUNT)

    def _start_move(self, manager: Any, spot: int) -> None:
        """One move to ``spot``: PAUSED's own opacity goes ``(1 + cos 2 pi v) / 2``, out and back in, over
        ``PAUSED_MOVE_MS``, and the spot changes at the bottom of the dip."""
        logger.info("[PAUSE] PAUSED moves spot=%d->%d", self._spot, spot)
        self._move = generation_fade(
            manager, lambda _manager, value: self._set_spot(spot if value >= 0.5 else self._spot,
                                                            0.5 * (1.0 + math.cos(2.0 * math.pi * value))),
            PAUSED_MOVE_MS, 0, self._move_finished)
        self._move.start()

    def _move_finished(self, _generation: int) -> None:
        self._cancel_move()
        self._set_spot(self._spot, 1.0)
        self.sync_move()

    def _cancel_move(self) -> None:
        move, self._move = self._move, None
        _end(move)

    def _set_spot(self, spot: int, opacity: float) -> None:
        self._spot, self._own_opacity = int(spot), _unit(opacity)
        self._tell("set_paused_spot", self._spot, self._own_opacity)

    # The end ----------------------------------------------------------------------------------------------------------------
    def end(self) -> None:
        """The generation ends: everything that runs ends with it, without its continuation."""
        self.cancel_fade()
        self._cancel_pulse()
        self._cancel_settle()
        self._disarm_move()
        self._cancel_move()
        self._spot, self._resumable = 0, False


__all__ = ["PausedOverlay"]
