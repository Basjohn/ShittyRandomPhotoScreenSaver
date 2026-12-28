"""The Visualizer over a whole display, as a ``DisplayManager`` runs it: who may ask for it, and on which display.

What it does step by step is its coordinator's (``ExpandedDisplayCoordinator``), which is made only once a mode can be
expanded or the user has left the view expanded, so that nothing of it is imported or built before. The manager keeps the
coordinator on record (``engine.edit_state.takeover_coordinator`` reads it). What is drawn over the view is
``engine.expanded_overlays``. GUI thread only."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any
import weakref

from core.logging.logger import get_logger
from engine.edit_state import takeover_coordinator

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit

logger = get_logger(__name__)


def takes_a_press(unit: QuickDisplayUnit) -> bool:
    """A press on this display counts: it is live, its input is open and no menu lies over it."""
    if unit.is_retired:
        return False
    state = unit.runtime.input_controller.input_state
    return bool(state.admission_open and not state.context_menu_active)


class ExpandedView:
    """One manager's expanded Visualizer."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)

    # What is stored ---------------------------------------------------------------------------------------------------
    def is_capable(self, mode_id: object) -> bool:
        from core.settings.visualizer_mode_registry import resolve_expanded_display_capable

        return bool(resolve_expanded_display_capable(
            mode_id, self._manager_ref()._visualizer_setting("mode_activation")))

    def is_wanted(self) -> bool:
        """The user left the view expanded."""
        from core.settings.models import normalize_expanded_display_requested

        return normalize_expanded_display_requested(
            self._manager_ref()._visualizer_setting("expanded_display_requested", False))

    def _store_wanted(self, wanted: bool) -> None:
        manager = self._manager_ref()
        settings = manager.settings_manager
        if settings is None:
            return
        settings.set("widgets.spotify_visualizer.expanded_display_requested", bool(wanted))
        settings.save()
        section = manager._widgets_config_snapshot.get("spotify_visualizer")
        if isinstance(section, dict):
            section["expanded_display_requested"] = bool(wanted)
        logger.info("[EXPANDED_VIS] Persisted expanded_display_requested=%s", bool(wanted))

    # Its coordinator --------------------------------------------------------------------------------------------------
    def make_coordinator(self) -> Any | None:
        """The generation's one coordinator, made at the first call; None in a retired manager that has none."""
        manager = self._manager_ref()
        coordinator = takeover_coordinator(manager)
        if coordinator is not None or manager._retired:
            return coordinator
        from widgets.spotify_visualizer.expanded_display_coordinator import (
            ExpandedDisplayCoordinator,
            ExpandedDisplayServices,
        )

        def while_there(call: Any, otherwise: Any = None) -> Any:
            """``call(manager, ...)`` while there is a manager: the coordinator's timers and fades can end after it."""
            def service(*args: Any) -> Any:
                live = self._manager_ref()
                return otherwise if live is None else call(live, *args)
            return service

        coordinator = manager._expanded_display_coordinator = ExpandedDisplayCoordinator(ExpandedDisplayServices(
            admitted_owner=while_there(lambda live: live.visualizer_admission.visualizer),
            admitted_unit=while_there(lambda live: live.visualizer_admission.display),
            requested=while_there(lambda _live: self.is_wanted(), False),
            persist_requested=while_there(lambda _live, wanted: self._store_wanted(wanted)),
            mode_capable=while_there(lambda _live, mode_id: self.is_capable(mode_id), False),
            edit_active=while_there(lambda live: bool(live._quick_custom_layout_owner.is_active), False),
            publish_glyph=while_there(lambda _live, unit, available, expanded: self._show_glyph(
                unit, available, expanded)),
            cover_widgets=lambda unit, covered, fade_s: unit.runtime.scene_controller.set_ordinary_widgets_covered(
                covered, fade_s=fade_s),
            end_fullscreen_edit=while_there(lambda live: live.layout_edit.end_fullscreen()),
            move_to_display=while_there(lambda _live, display: self._move_to(display), False),
            display_unit=while_there(lambda _live, display: self._unit_of(display)),
        ))
        manager.expanded_overlays.publish()     # they have inputs only where a view can draw them
        return coordinator

    def visualizer_ready(self) -> None:
        """A Visualizer has been admitted, perhaps on another display than the last: the view the user left is restored."""
        manager = self._manager_ref()
        owner = manager.visualizer_admission.visualizer
        if owner is None or owner.is_retired:
            return
        coordinator = takeover_coordinator(manager)
        if coordinator is not None:
            manager.expanded_overlays.publish()         # before the restore, which draws them
        elif self.is_capable(owner.controller.mode_id) or self.is_wanted():
            coordinator = self.make_coordinator()
        if coordinator is not None:
            coordinator.generation_ready()

    # Asked for --------------------------------------------------------------------------------------------------------
    def press_glyph(self, unit: QuickDisplayUnit, expand: bool) -> bool:
        manager = self._manager_ref()
        coordinator = takeover_coordinator(manager)
        if coordinator is None or unit is not manager.visualizer_admission.display or not takes_a_press(unit):
            return False
        return coordinator.glyph_pressed(unit, bool(expand))

    def press_side(self, unit: QuickDisplayUnit, side: int) -> bool:
        """A side glyph of the card on ``unit``: the whole display to its left (-1) or right (+1). Which display that is
        is asked now, by the rule the glyph was offered by; from there it is one move of the view's coordinator."""
        manager = self._manager_ref()
        coordinator = takeover_coordinator(manager)
        if (coordinator is None or side not in (-1, 1) or unit is not manager.visualizer_admission.display
                or not takes_a_press(unit)):
            return False
        left, right = self._neighbours(unit)
        target = left if side < 0 else right
        return target is not None and coordinator.expand_on_display(unit, target)

    def press_key(self, source: QuickDisplayUnit) -> bool:
        """The V key on ``source`` is a press of the Visualizer's glyph, in the direction it shows, with all its rules."""
        manager = self._manager_ref()
        unit = manager.visualizer_admission.display
        if manager._retired or not takes_a_press(source) or unit is None or unit.is_retired:
            return False
        _available, expanded = unit.runtime.scene_controller.visualizer_expand_glyph
        return self.press_glyph(unit, not expanded)

    # On which display -------------------------------------------------------------------------------------------------
    def _neighbours(self, unit: QuickDisplayUnit) -> tuple[QuickDisplayUnit | None, QuickDisplayUnit | None]:
        """The live displays to the left and right of ``unit``'s by where they stand on the desktop, never by number
        (plan 1B.12; ``core.display_neighbours``)."""
        from core.display_neighbours import side_neighbours

        others = {int(other.screen_index): other for other in self._manager_ref()._live_quick_units()
                  if other is not unit}
        left, right = side_neighbours(_place(unit), {index: _place(other) for index, other in others.items()})
        return others.get(left), others.get(right)

    def _show_glyph(self, unit: QuickDisplayUnit, available: bool, expanded: bool) -> None:
        left, right = self._neighbours(unit)
        unit.runtime.scene_controller.set_visualizer_expand_glyph(
            available, expanded, sides=(left is not None, right is not None))

    def _unit_of(self, display: str) -> QuickDisplayUnit | None:
        """The live display of a coordinator's display key."""
        from widgets.spotify_visualizer.expanded_display_coordinator import display_key

        return next((unit for unit in self._manager_ref()._live_quick_units() if display_key(unit) == display), None)

    def _move_to(self, display: str) -> bool:
        """The view's own move to another display, by Edit's transfer, which leaves the stored places alone."""
        manager, unit = self._manager_ref(), self._unit_of(display)
        if unit is None or not manager._quick_custom_layout_owner.transfer_visualizer_presentation_to(unit):
            return False
        manager.context_menus.refresh_all()
        return True


def _place(unit: QuickDisplayUnit) -> tuple[float, float, float, float]:
    x, y, width, height = unit.runtime.display_identity.geometry
    return float(x), float(y), float(width), float(height)


__all__ = ["ExpandedView", "takes_a_press"]
