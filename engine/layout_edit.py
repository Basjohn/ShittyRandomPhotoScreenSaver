"""Edit as a ``DisplayManager`` runs it: its opening, Save and Cancel, the direct gestures on the Visualizer, and the
authored placement that rests while any of them is open.

What is edited and stored is ``QuickCustomLayoutOwner``'s, which holds the one session; what the expanded view makes of
an Edit is its coordinator's (``engine.edit_state`` asks both). Here is what has to happen around that session: whether
it may open now and on which displays, that the cards stay where they are meanwhile, and that the menus, the
Visualizer's frame, its wakefulness and the expanded view follow. GUI thread only."""
from __future__ import annotations

from collections.abc import Callable
import weakref
from typing import TYPE_CHECKING, Any

from core.logging.logger import get_logger
from engine.edit_state import (
    fullscreen_draft_pending,
    fullscreen_edit_open,
    keep_visualizer_awake_for_edit,
    takeover_blocks_layout,
    takeover_coordinator,
    takeover_edit_exited,
    visualizer_waking,
)

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit

logger = get_logger(__name__)
#: The second right-click's release belongs to the shortcut, not to the scene under the menu it closed.
_SHORTCUT_QUIET_MS = 700


class LayoutEdit:
    """One manager's Edit."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)

    @property
    def refused(self) -> bool:
        """No Edit and no direct gesture while paused, for any reason, or with the displays off (operator, 14 Dec;
        Pause_Controls_and_Hidden_Work.md, decision 2). The menus offer no Edit row then."""
        return self._manager_ref().pause.work_held

    # Opening ----------------------------------------------------------------------------------------------------------
    def start_from_shortcut(self, unit: QuickDisplayUnit) -> bool:
        """Close the first right-click's menu, then open Edit."""
        from rendering.runtime_input import suppress_runtime_pointer_input

        try:
            unit.runtime.context_menu_model.dismiss()
        except RuntimeError:
            pass
        suppress_runtime_pointer_input(_SHORTCUT_QUIET_MS, reason="double_right_edit")
        return self.start(unit)

    def start(self, unit: QuickDisplayUnit | None = None) -> bool:
        """Open Edit from ``unit``, the display it was asked on (None: the expanded view's).

        Edit edits the display it was entered on (operator, 11 Nov; plan 1B.1). With no expanded Visualizer that is
        every display, one global Edit. With a resting expanded view, Edit entered on its display is Fullscreen Edit
        (its overlays, M3c), and Edit entered on another one edits every display but the view's, which stays expanded
        and running outside the session. Asked on a display the open session does not edit, Edit moves there when the
        session holds nothing to lose; otherwise it waits for that session's own Save or Cancel, which nothing implies."""
        manager = self._manager_ref()
        if self.refused:
            logger.info("[CUSTOM_LAYOUT] Edit refused: %s",
                        "paused" if manager.pause.state.paused else "displays off")
            return False
        if manager.renewal_fades.is_fading_out:
            logger.info("[CUSTOM_LAYOUT] Edit refused: the layer is fading out to be renewed")
            return False
        layout = manager._quick_custom_layout_owner
        if layout.is_direct:
            manager.visualizer_view.finish()
            if layout.is_direct:
                return False                    # its Save is refused (a mode is on its way): there is no Edit to show
        if layout.is_active:
            if unit is None or layout.edits_display(unit):
                return True
            waits_for = ("the open Edit edits another display and has unsaved changes (Save or Cancel first)"
                         if layout.unsaved_changes else
                         "the Visualizer is waking" if visualizer_waking(manager) else "")
            if waits_for:
                logger.info("[CUSTOM_LAYOUT] Edit request from screen=%s waits: %s",
                            getattr(unit, "screen_index", None), waits_for)
                return False
            if not self.cancel() or layout.is_active:       # nothing to lose
                return False
        coordinator = takeover_coordinator(manager)
        if coordinator is not None and coordinator.display_move_pending:
            return False                        # until the Visualizer has settled on the display Edit is to capture
        excluded: tuple[QuickDisplayUnit, ...] = ()
        if coordinator is not None:
            shown_on = manager._quick_visualizer_unit
            coordinator.edit_entered(on_view_display=unit is None or unit is shown_on)
            if coordinator.fullscreen_edit:
                return self._open(lambda: self._start_fullscreen(shown_on), ordinary=False)
            if coordinator.edit_elsewhere and shown_on is not None:
                excluded = (shown_on,)
        self.rest_authored_layout()             # before the capture: what is visible now is what Edit starts from
        return self._open(lambda: layout.start(excluded_units=excluded) if excluded else layout.start(), ordinary=True)

    def _open(self, start: Callable[[], bool], *, ordinary: bool) -> bool:
        """Open the session. One that does not come about leaves the cards and the expanded view as they were."""
        manager = self._manager_ref()
        started = False
        try:
            started = bool(start())
        finally:
            if not started:
                if ordinary:
                    self.resume_authored_layout()
                takeover_edit_exited(manager, saved=False)
        if started:
            keep_visualizer_awake_for_edit(manager)
            if ordinary:
                manager.visualizer_edit_frame.refresh()
            manager.context_menus.refresh_all()
        return started

    def _start_fullscreen(self, unit: QuickDisplayUnit | None) -> bool:
        """Fullscreen Edit: the expanded display's overlays only. No card, Visualizer item or other display joins the
        session and nothing rests, so the ordinary layout stays exactly as it is."""
        from core.settings.fullscreen_overlays import normalize_fullscreen_overlays

        if unit is None or unit.is_retired:
            return False
        manager = self._manager_ref()
        committed = normalize_fullscreen_overlays(manager._visualizer_setting("fullscreen_overlays"))
        return manager._quick_custom_layout_owner.start_fullscreen(unit, committed)

    # Its end ----------------------------------------------------------------------------------------------------------
    def save(self) -> bool:
        """Save and close the session. Asked while the Visualizer wakes it is done once that runs: True."""
        manager = self._manager_ref()
        layout = manager._quick_custom_layout_owner
        if (layout.is_active and visualizer_waking(manager)
                and manager._quick_visualizer_owner.when_awake(self.save)):
            return True
        fullscreen = fullscreen_edit_open(manager)
        saved = layout.save()
        self._ended(saved, saved=True, fullscreen=fullscreen)
        return saved

    def cancel(self, *, closing: bool = False) -> bool:
        """End the session with nothing saved. ``closing``: a pause's (``QuickCustomLayoutOwner.cancel``). Asked while
        the Visualizer wakes it is done once that runs, or at once should anything else park it meanwhile: True."""
        manager = self._manager_ref()
        layout = manager._quick_custom_layout_owner
        if (not closing and layout.is_active and visualizer_waking(manager)
                and manager._quick_visualizer_owner.when_awake(
                    self.cancel, given_up=lambda: self.cancel(closing=True))):
            return True
        fullscreen = fullscreen_edit_open(manager)
        cancelled = layout.cancel(closing=closing)
        self._ended(cancelled, saved=False, fullscreen=fullscreen)
        return cancelled

    def _ended(self, done: bool, *, saved: bool, fullscreen: bool) -> None:
        """What follows the session's end, or, with ``done`` False, its refusal to end."""
        manager = self._manager_ref()
        keep_visualizer_awake_for_edit(manager)
        if not done:
            return
        if not saved and not fullscreen:        # saved, the stored Custom owns the places; Fullscreen Edit left them alone
            self.resume_authored_layout()
        manager.context_menus.refresh_all()
        manager.visualizer_edit_frame.refresh()
        takeover_edit_exited(manager, saved=saved)
        if fullscreen:
            manager.expanded_overlays.publish()        # the committed value: what was saved, or what was before

    def close_for(self, what: str) -> None:
        """A pause or the displays going off cancels an open Edit or gesture before the Visualizer parks (operator,
        14 Dec: "the pause cancelling edit"): nothing is saved, Fullscreen Edit's draft included, also during a
        Visualizer activation, which the park ends."""
        manager = self._manager_ref()
        if manager._retired or not manager._quick_custom_layout_owner.is_active:
            return
        if self.cancel(closing=True):
            logger.info("[CUSTOM_LAYOUT] Edit cancelled: %s", what)
        else:
            logger.warning("[CUSTOM_LAYOUT] Edit could not be cancelled: %s", what)

    # Fullscreen Edit's draft ------------------------------------------------------------------------------------------
    def holds_fullscreen_draft(self, what: str) -> bool:
        """Its unsaved draft is never discarded or saved implicitly: ``what`` waits for Save or Cancel."""
        if not fullscreen_draft_pending(self._manager_ref()):
            return False
        logger.info("[EXPANDED_VIS] %s refused: Fullscreen Edit has unsaved changes (Save or Cancel first)", what)
        return True

    def ends_for_settings(self) -> bool:
        """Settings takes the displays: an open session is cancelled. False: it holds a draft, or would not end."""
        return not self.holds_fullscreen_draft("Settings") and (
            not self._manager_ref()._quick_custom_layout_owner.is_active or self.cancel())

    def end_fullscreen(self) -> None:
        """Its view cannot stay expanded: Cancel, nothing saved."""
        if fullscreen_edit_open(self._manager_ref()):
            logger.warning("[EXPANDED_VIS] Fullscreen Edit cancelled with its view (the mode is no longer capable)")
            self.cancel()

    # Direct gestures on the Visualizer --------------------------------------------------------------------------------
    def begin_gesture(self) -> bool:
        """Open, or go on with, a direct gesture's session: never inside Edit, and with the authored placement at rest."""
        manager = self._manager_ref()
        layout = manager._quick_custom_layout_owner
        if layout.is_direct:
            return True
        if (layout.is_active or takeover_blocks_layout(manager) or self.refused     # its Save would wait for the pause's
                or manager.renewal_fades.is_fading_out):                            # end; this layer is to be replaced
            return False
        visualizer = manager._quick_visualizer_owner
        if visualizer is not None and visualizer.returning:
            return False                        # just woken (nothing played): the gesture's next step tries again
        self.rest_authored_layout()
        began = False
        try:
            began = layout.begin_direct_visualizer_gesture()
        finally:
            if not began:
                self.resume_authored_layout()
        if began:
            keep_visualizer_awake_for_edit(manager)
        return began

    def finish_gesture(self) -> None:
        """Save and release the direct session (a gesture's, or Rotate's outside Edit)."""
        manager = self._manager_ref()
        layout = manager._quick_custom_layout_owner
        if not layout.is_direct:
            return
        layout.finish_direct_visualizer_gesture()
        keep_visualizer_awake_for_edit(manager)
        self.resume_authored_layout()

    # The authored placement -------------------------------------------------------------------------------------------
    def rest_authored_layout(self) -> None:
        """Stacking and adjacency stop on every display, and every card stays where it is: for a session of this owner,
        and for a renewal's geometry stage. Whether the stored layout is Custom each presenter also asks by itself, when
        it is built."""
        for unit in tuple(self._manager_ref().displays):
            if not unit.is_retired:
                # At rest is at rest: the stronger relation to the Visualizer goes too, not only the packing.
                unit.presenter.set_layout_observer(None)
                unit.presenter.set_external_stack_obstacles(None, reflow=False)
                unit.presenter.set_authored_layout_enabled(False, reflow=False)

    def resume_authored_layout(self) -> None:
        """They go on where the stored layout is not Custom. The Visualizer's display moves its cards only once their
        relation to it is back."""
        if not self._authored_layout_stored():
            return
        manager = self._manager_ref()
        owner = manager._quick_visualizer_owner
        host = None if owner is None else owner.ordinary_host
        visualizer_unit = manager._quick_visualizer_unit if host is None else next(
            (unit for unit in manager._live_quick_units() if unit.runtime is host), None)
        for unit in tuple(manager.displays):
            if not unit.is_retired:
                unit.presenter.set_authored_layout_enabled(True, reflow=unit is not visualizer_unit)
        if owner is None or visualizer_unit is None or visualizer_unit.is_retired:
            return
        if not manager.visualizer_admission.binding.install_authored_layout(
                visualizer_unit, owner, install_observer=True):
            visualizer_unit.presenter.set_authored_layout_enabled(True, reflow=True)    # no relation to it applies here

    def _authored_layout_stored(self) -> bool:
        from rendering.widget_descriptors import is_global_custom_layout_mode_selected

        settings = self._manager_ref().settings_manager
        if settings is None:
            return True
        try:
            return not is_global_custom_layout_mode_selected(settings.get_widgets_map())
        except Exception:
            logger.warning("[CUSTOM_LAYOUT] Failed to inspect persisted layout mode", exc_info=True)
            return False


__all__ = ["LayoutEdit"]
