"""What stops on a ``DisplayManager``'s displays while they are paused or switched off, and the presses that pause them
and resume them.

Why they are paused is ``engine.pause_owner``'s: it hands the whole state over at every change
(``apply_pause_state``). PAUSED itself is ``engine.paused_overlay``'s. The decisions named here are those of
``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``. GUI thread only."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any
import weakref

from core.logging.logger import get_logger
from engine.displays_look import OPEN_SETTINGS
from engine.pause_owner import (
    MANUAL_RESUME_REASONS, PAUSE_SAVER, PAUSE_SETTINGS_SESSION, PAUSE_USER, PauseOwner, PauseState,
)
from engine.settings_input_hold import SettingsInputHold

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit

logger = get_logger(__name__)

#: How long a press on PAUSED or a glyph opens nothing under it (a double click's second press).
_GUARD_MS = 700


class DisplaysPause:
    """One manager's pause and display power, as it last applied them: what is built later starts that way."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self.state = PauseState()
        self.owner: PauseOwner | None = None
        self.power_on, self._power_generation = True, 0
        # What the displays were last told about their glyphs (``glyphs_refused``).
        self._glyphs_held = False
        #: Keeps the displays' input while PAUSED fades in before Settings' dialog, which then holds it itself.
        self.input_hold: SettingsInputHold | None = None

    @property
    def work_held(self) -> bool:
        """Nobody can use what the widgets do now: paused, whatever for, or the displays off."""
        return self.state.paused or not self.power_on

    @property
    def under_settings(self) -> bool:
        """A Settings session holds the pause: only its close ends it."""
        return PAUSE_SETTINGS_SESSION in self.state.reasons

    # The presses ------------------------------------------------------------------------------------------------------
    @property
    def click_resumes(self) -> bool:
        """A click on PAUSED resumes: the user or AUTO-PAUSE paused, and Settings is not open (decision 17)."""
        return (not self._manager_ref()._retired and not self.under_settings
                and any(reason in self.state.reasons for reason in MANUAL_RESUME_REASONS))

    @property
    def glyphs_refused(self) -> bool:
        """The glyphs over the displays are held back where Pause could neither end the pause nor add to it: Settings'
        and, on the Dashboard, the Screensaver's. The menu still opens Settings and exits."""
        return bool(self.state.reasons & {PAUSE_SETTINGS_SESSION, PAUSE_SAVER})

    def menu_row(self) -> tuple[bool, bool]:
        """The menu's Pause row: whether it does anything, and whether it resumes. Never in Edit, whose draft a pause
        would throw away."""
        manager = self._manager_ref()
        if (self.owner is None or manager._retired or self.under_settings
                or manager._quick_custom_layout_owner.is_editing):
            return False, False
        return self.click_resumes or not self.state.paused, self.click_resumes

    def toggle(self, source: str) -> None:
        """Resumes what the user or AUTO-PAUSE paused, else pauses. Nothing where no hand ends the pause."""
        if self.owner is None:
            return
        if self.click_resumes and self.owner.manually_resumable:
            logger.info("[PAUSE] %s: manual resume", source)
            self.owner.manual_resume()
        elif not self.state.paused:
            logger.info("[PAUSE] %s: user pause", source)
            self.owner.set_reason(PAUSE_USER, True)

    def press_key(self) -> None:
        """P, on every product, whether it draws the glyph or not."""
        if not self._manager_ref()._retired and not self.under_settings:
            self.toggle("P pressed")

    def press_space(self, unit: QuickDisplayUnit) -> None:
        """Space resumes; where there is nothing to resume by hand it plays and pauses the music (decision 11). It never
        pauses the displays."""
        if self.owner is not None and self.owner.manually_resumable:
            self.owner.manual_resume()
        else:
            self._manager_ref().media_routes.press(unit, "play")

    def click_paused(self) -> None:
        if self.owner is not None and self.click_resumes and self.owner.manually_resumable:
            from rendering.runtime_input import suppress_runtime_pointer_input

            logger.info("[PAUSE] PAUSED clicked: manual resume")
            self.owner.manual_resume()
            suppress_runtime_pointer_input(_GUARD_MS, reason="paused_click")

    def press_glyph(self, unit: QuickDisplayUnit, control: str) -> None:
        """A glyph over ``unit`` (decision 7). Settings and Exit are the menu's own rows. Nothing for one the product
        does not draw, nor for a late click after Settings took over."""
        from rendering.quick.overlay_controls import EXIT, MINIMIZE, PAUSE, SETTINGS, controls_for_role

        manager = self._manager_ref()
        if (manager._retired or self.under_settings
                or control not in controls_for_role(manager._quick_window_policy().role)):
            return
        if control in (SETTINGS, EXIT):
            manager.context_menus.act(unit, control)
            return
        from rendering.runtime_input import suppress_runtime_pointer_input

        suppress_runtime_pointer_input(_GUARD_MS, reason="overlay_control")
        if control == MINIMIZE:
            logger.info("[PAUSE] Minimize glyph clicked")
            manager.minimize_requested.emit()
        elif control == PAUSE:
            self.toggle("Pause glyph clicked")

    # Applied ----------------------------------------------------------------------------------------------------------
    def attach_pause_owner(self, owner: PauseOwner) -> None:
        self.owner = owner

    def apply_pause_state(self, state: PauseState, previous: PauseState | None) -> bool:
        """The whole state, at every change of it. ``previous`` is what these displays last applied; None as they are
        bound, when they are brought to it at once. However many reasons there are, paused is one edge:

        * the Visualizer stands on its last frame (``_pause_visualizer``);
        * the widgets' work stops (``_tell_work_held``); nothing is hidden, and edits still show;
        * images change as the Crossfade from now on (``ImageBatch.crossfade_rule``);
        * PAUSED fades in. Where Settings opens, its session starts that fade and builds the dialog after it
          (``PausedOverlay.fade_in``). Resumed, PAUSED lifts, but at Settings' exit, whose reveal lifts it.

        Whether the Visualizer was parked or let go."""
        manager = self._manager_ref()
        overlay, row = manager.paused_overlay, self.menu_row()
        self.state = state
        if self.under_settings:             # what is stored there reaches the displays edit by edit, and at its close
            manager.look.hold(OPEN_SETTINGS)
        else:
            manager.look.release(OPEN_SETTINGS)
        overlay.project_click(self.click_resumes)
        self._tell_glyphs_held()
        manager.hover_edit_glyphs.refresh_held()
        power = (state.display_power_on, state.display_power_generation)
        if power != ((True, state.display_power_generation) if previous is None
                     else (previous.display_power_on, previous.display_power_generation)):
            self.set_display_power(state.display_power_on, generation=state.display_power_generation)
        paused = state.paused
        if paused == (previous is not None and previous.paused):
            # Only the displays' power, or another reason beside those there were: the menus' row may change, and
            # whether the Visualizer is kept warm.
            if not manager._retired and self.menu_row() != row:
                self._refresh_menus("reasons changed")
            return self._pause_visualizer()
        overlay.sync_move()             # no move against burn-in until PAUSED is fully in again
        lift = False
        if not manager._retired:
            overlay.project_shield(paused)
            if paused:
                manager.layout_edit.close_for("paused")         # before the Visualizer is parked
                manager.renewal_fades.displays_paused()         # Settings opened again during its exit's fades
                opening = previous is not None and PAUSE_SETTINGS_SESSION in state.reasons - previous.reasons
                overlay.fade_to(1.0, start=not opening)
            else:
                lift = not manager.renewal_fades.lifts_paused
            self._tell_work_held()
            self._refresh_menus(f"paused={paused}")             # no Edit while paused; Pause reads Resume
        logger.info("[PAUSE] Displays %s reasons=%s", "paused" if paused else "resumed",
                    ",".join(sorted(state.reasons)) or "-")
        changed = self._pause_visualizer()
        if lift:
            overlay.fade_to(0.0, start=True)        # once the Visualizer renews itself: on its first frame
        return changed

    def _pause_visualizer(self) -> bool:
        """Settings parks it warm, and its close renews it with everything else. Any other pause ends its session behind
        its last frame, and the resume fades a new one in (decision 2, 6B-1; ``VisualizerHostBinding.apply_paused``)."""
        manager = self._manager_ref()
        if manager.visualizer_admission.display is None or manager._retired:
            return False
        paused, under_settings = bool(self.state.reasons - {PAUSE_SETTINGS_SESSION}), self.under_settings
        try:
            return manager.visualizer_admission.binding.apply_paused(paused, settings_session=under_settings)
        except Exception:
            logger.exception("[PAUSE] Visualizer park edge failed paused=%s settings_session=%s", paused, under_settings)
            return False

    def set_display_power(self, on: bool, *, generation: int = 0) -> int:
        """The displays were switched off, or on again (``core.display_power``). Each snaps a running image change to
        its end and stops its frames, the Visualizer ends its session and the widgets' work stops, until they are back.
        No window is hidden, moved or built again: which displays there are is ``engine.monitor_watch``'s. How much
        changed."""
        manager, on, generation = self._manager_ref(), bool(on), int(generation)
        if generation < self._power_generation:
            logger.info("[DISPLAY_POWER] Stale edge ignored on=%s generation=%d applied=%d", on, generation,
                        self._power_generation)
            return 0
        self._power_generation, self.power_on = generation, on
        if manager._retired:
            return 0
        if not on:
            manager.layout_edit.close_for("displays off")       # before the Visualizer is parked, as a pause's
        manager.hover_edit_glyphs.refresh_held()
        changed = 0
        for unit in manager._live_quick_units():
            try:
                changed += bool(unit.runtime.set_display_power(on))
            except Exception:
                logger.exception("[DISPLAY_POWER] Display runtime power edge failed screen=%s", unit.screen_index)
        owner = manager.visualizer_admission.visualizer
        if owner is not None:
            try:
                changed += bool(owner.set_display_power(on))
            except Exception:
                logger.exception("[DISPLAY_POWER] Visualizer power edge failed")
        self._tell_work_held()                      # after the displays: a widget that catches up may start a fade
        manager.paused_overlay.sync_move()          # none while dark (decision 16)
        self._refresh_menus(f"displays on={on}")    # no Edit while dark
        logger.info("[DISPLAY_POWER] Displays %s applied generation=%d consumers_changed=%d", "ON" if on else "OFF",
                    generation, changed)
        return changed

    def _refresh_menus(self, why: str) -> None:
        try:
            self._manager_ref().context_menus.refresh_all()
        except Exception:
            logger.exception("[PAUSE] Context menu refresh failed: %s", why)

    def _tell_work_held(self) -> None:
        """The widgets stop what only draws and what asks for news, or catch up once (``QuickSceneController`` keeps the
        answer: the same one again does nothing)."""
        held = self.work_held
        for unit in self._manager_ref()._live_quick_units():
            try:
                unit.runtime.scene_controller.set_ordinary_widgets_held(held)
            except Exception:
                logger.exception("[PAUSE] Widget work edge failed screen=%s held=%s", unit.screen_index, held)

    def _tell_glyphs_held(self) -> None:
        held = self.glyphs_refused
        if held == self._glyphs_held:
            return
        self._glyphs_held = held
        for unit in self._manager_ref()._live_quick_units():
            try:
                unit.runtime.scene_controller.set_overlay_controls_held(held)
            except Exception:
                logger.debug("[PAUSE] Overlay glyph hold failed screen=%s", unit.screen_index, exc_info=True)

    def begin_wake_settle(self) -> bool:
        return self._manager_ref().paused_overlay.begin_wake_settle()

    # Before Settings' dialog ------------------------------------------------------------------------------------------
    def hold_input(self) -> None:
        self.release_input()
        windows = [unit.runtime.window for unit in self._manager_ref()._live_quick_units()]
        self.input_hold = SettingsInputHold(windows)
        logger.info("[SETTINGS_SESSION] Display input held while PAUSED fades in windows=%d", len(windows))

    def release_input(self) -> None:
        hold, self.input_hold = self.input_hold, None
        if hold is not None:
            hold.release()
            logger.info("[SETTINGS_SESSION] Display input released held_events=%d", hold.held)


__all__ = ["DisplaysPause"]
