"""The right-click menus of a ``DisplayManager``'s displays: what their rows say now, and what a chosen row does.

Every display keeps one menu (``rendering.quick.context_menu``), and one of them is open at a time. What the settings
say comes from ``context_menu_facts``, which the preview in Settings reads too; what only this run knows is added here.
A row does nothing itself: it asks the owner of what it names. GUI thread only."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any
import weakref

from PySide6.QtCore import QPoint

from core.logging.logger import get_logger
from core.settings.capability_activation import apply_transition_menu_selection
from core.settings.default_contract import require_canonical_default
from core.settings.widget_family_catalog import get_widget_member_label, given_widget_names
from engine.edit_state import (
    edit_open_on, fullscreen_draft_pending, fullscreen_edit_open, keep_visualizer_awake_for_edit,
)
from rendering.quick import context_menu as rows


if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit

logger = get_logger(__name__)

#: How long the tap that chose a row opens nothing: the card under the menu sees the same tap.
_GUARD_MS = 700
_SWITCHED = {"true": True, "false": False}


class ContextMenus:
    """One manager's menus."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        # Both are built again only when what they are made from changed: a menu is refreshed at every opening.
        self._preset_rows, self._slot_rows = rows.QuickPresetMenuRows(), rows.QuickLayoutSlotMenuRows()

    def _running_visualizer(self) -> Any | None:
        owner = self._manager_ref()._quick_visualizer_owner
        return owner if owner is not None and owner.is_started and not owner.is_retired else None

    @staticmethod
    def _modes(visualizer: Any) -> tuple[tuple[str, str], ...]:
        from rendering.quick.context_menu_facts import visualizer_menu_modes

        model = visualizer.controller.settings_model
        return visualizer_menu_modes(None if model is None else model.mode_activation)

    # What they say ----------------------------------------------------------------------------------------------------
    def refresh_all(self) -> None:
        manager = self._manager_ref()
        manager.hover_edit_glyphs.refresh_arrows()
        for unit in manager._live_quick_units():
            self.refresh(unit)

    def refresh(self, unit: QuickDisplayUnit, opens_at: QPoint | None = None) -> None:
        """``opens_at``: the desktop point it is about to open at, whose card gets a Settings row of its own; an open
        menu keeps its card."""
        from core.settings.visualizer_presets import get_active_preset_index
        from rendering.quick.context_menu_facts import stored_menu_facts

        manager = self._manager_ref()
        settings, edit = manager.settings_manager, manager._quick_custom_layout_owner
        visualizer, mode, modes, presets = self._running_visualizer(), "spectrum", (), ()
        if visualizer is not None:
            mode, modes = str(visualizer.controller.mode_id), self._modes(visualizer)
            if settings is not None:
                presets = self._preset_rows.rows(mode, get_active_preset_index(settings, mode))
        names = {} if settings is None else given_widget_names(settings.get("widgets"))
        on_overlays = fullscreen_edit_open(manager)     # Fullscreen Edit, which has no authored layout and loads no slot
        may_pause, resumes = manager.pause.menu_row()
        unit.configure_context_menu(
            rows.build_quick_context_menu_entries(
                **stored_menu_facts(settings),
                visualizer_modes=modes, current_visualizer=mode, visualizer_available=visualizer is not None,
                preset_entries=presets,
                # A display the open Edit leaves out offers Edit, never the other's Save and Cancel (plan 1B.1).
                edit_mode_active=edit_open_on(manager, unit),
                layout_actions_available=edit.can_start() and not manager.layout_edit.refused,
                layout_reset_available=not on_overlays,
                layout_slot_entries=self._slot_rows.rows(
                    require_canonical_default("widgets.layout_slots") if settings is None
                    else settings.get("widgets.layout_slots"), names=names, enabled=not on_overlays),
                settings_available=not fullscreen_draft_pending(manager),
                pause_available=may_pause, pause_resumes=resumes,
                card_row=not edit.is_editing),          # opening Settings throws a draft away, another display's too
            action_handler=lambda action, payload: self.act(unit, action, payload))
        model = unit.runtime.context_menu_model
        if opens_at is not None or model.menuVisible:
            card = unit.card_at(opens_at) if opens_at is not None else model.card_id
            # A feed or a subreddit by the name on its header; the player's page is Media's, whatever plays.
            name = names.get(card) if card != "media" else None
            model.set_card(card, f"{name or get_widget_member_label(card)} Settings" if self._page_of(card) else "")

    def _page_of(self, card: str) -> str:
        """The Settings page of a card now, "" without one. The Visualizer's is the running mode's."""
        from ui.settings_launch_targets import card_settings_target

        settings, visualizer = self._manager_ref().settings_manager, self._running_visualizer()
        mode = ""
        if card == "spotify_visualizer" and visualizer is not None:
            running = str(visualizer.controller.mode_id)
            mode = running if running in dict(self._modes(visualizer)) else ""
        families = None if settings is None else settings.get("widgets.family_activation")
        return card_settings_target(card, {"family_activation": families}, mode)

    def keep_one_open(self, opened: QuickDisplayUnit) -> None:
        """``opened``'s menu has opened: another display's closes."""
        units = self._manager_ref()._live_quick_units()
        if opened in units:
            rows.enforce_single_visible_context_menu(
                [unit.runtime.context_menu_model for unit in units], opened.runtime.context_menu_model)

    # What they do -----------------------------------------------------------------------------------------------------
    def act(self, unit: QuickDisplayUnit, action: str, payload: str = "") -> bool:
        """A row of ``unit``'s menu was chosen, or the Settings or Exit glyph over it was pressed. Whether it did
        anything."""
        from rendering.runtime_input import suppress_runtime_pointer_input

        # Handlers of a tap in Qt Quick do not exclude each other: the post or mail under the menu would open as well.
        suppress_runtime_pointer_input(_GUARD_MS, reason="context_menu_action")
        try:
            return bool(self._act(self._manager_ref(), unit, action, payload))
        except Exception:
            logger.error("[CONTEXT_MENU] Quick action failed action=%s screen=%s", action, unit.screen_index,
                         exc_info=True)
            return False

    def _act(self, manager: Any, unit: QuickDisplayUnit, action: str, payload: str) -> bool:
        settings, edit = manager.settings_manager, manager._quick_custom_layout_owner
        match action:
            case "previous":
                manager.previous_requested.emit()
            case "next":
                manager.next_requested.emit()
            case "save_image":
                manager.save_image_requested.emit(int(unit.screen_index))
            case "ban_image":
                manager.ban_image_requested.emit(int(unit.screen_index))
            case "clear_image_bans":
                manager.clear_image_bans_requested.emit()
            case "exit":
                manager._on_exit_requested()
            case "settings":
                if manager.layout_edit.holds_fullscreen_draft("Settings") or (
                        edit.is_active and not manager.layout_edit.cancel()):
                    return False
                manager.settings_requested.emit()
            case rows.CARD_SETTINGS_ACTION:     # asked again: the mode may have changed under the menu, or an Edit begun
                return not edit.is_editing and manager._open_settings_at(self._page_of(payload))
            case "transition":
                transitions = apply_transition_menu_selection(settings.get("transitions"), payload)
                if transitions is None:
                    return False
                self._store("transitions", transitions)
                logger.info("Context menu: transition selection=%s screen=%s", payload, unit.screen_index)
                self.refresh_all()
            case "visualizer":
                return manager.visualizer_change.request_mode(payload)
            case rows.SELECT_PRESET_ACTION:
                return manager.visualizer_change.select_preset(payload)
            case rows.SELECT_LAYOUT_SLOT_ACTION:
                return manager.layout_slots.load(payload)
            case rows.PAUSE_ACTION:
                may_pause, _resumes = manager.pause.menu_row()
                if may_pause:
                    manager.pause.toggle("Context menu")
                return may_pause
            case "edit_layout":
                return manager.layout_edit.start(unit)
            case "save_layout":
                return manager.layout_edit.save()
            case "cancel_layout":
                return manager.layout_edit.cancel()
            case "reset_layout":
                reset = edit.reset_to_authored()
                keep_visualizer_awake_for_edit(manager)
                if reset:
                    self.refresh_all()
                return reset
            case "toggle_dimming" if payload in _SWITCHED:
                self._store("accessibility.dimming.enabled", _SWITCHED[payload])
                manager.apply_live_dimming()
                self.refresh_all()
            case "toggle_interaction" if payload in _SWITCHED:
                from core.product import effective_interaction_mode

                self._store("input.interaction_mode", effective_interaction_mode(_SWITCHED[payload]))
                manager.apply_live_interaction_mode()
            case _:
                return False
        return True

    def _store(self, key: str, value: Any) -> None:
        settings = self._manager_ref().settings_manager
        settings.set(key, value)
        settings.save()


__all__ = ["ContextMenus"]
