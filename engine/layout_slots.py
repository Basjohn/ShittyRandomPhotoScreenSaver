"""The layout slots of a ``DisplayManager``: a number key or the menu saves the layout on the displays to one, or brings one
back. What a slot holds is ``core.settings.layout_slots``'; what a key shows before it does either is
``engine.layout_slot_previews``'. Neither runs in Fullscreen Edit: a slot holds the ordinary layout, which that does not
edit, and its draft would be saved or lost on the way."""
from __future__ import annotations

from typing import Any
import weakref

from core.logging.logger import get_logger
from core.settings.layout_slots import apply_layout_slot, save_layout_slot
from engine.displays_look import LAYOUT_WRITE
from engine.edit_state import fullscreen_edit_open, keep_visualizer_awake_for_edit
from engine.layout_slot_previews import LayoutSlotPreviews

logger = get_logger(__name__)


class LayoutSlots:
    """One manager's slots."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self.previews = LayoutSlotPreviews(manager)

    def _refused(self, manager: Any, what: str, slot_id: str) -> bool:
        if manager.settings_manager is None:
            return True
        if fullscreen_edit_open(manager):
            logger.info("[LAYOUT_SLOT] Slot %s refused during Fullscreen Edit: %s", what, slot_id)
            return True
        return False

    def save(self, slot_id: str) -> bool:
        """The layout on the displays to a slot. An open Edit is saved first and stays open; where that moved a widget
        to another display, the displays follow after the slot is stored."""
        manager = self._manager_ref()
        if self._refused(manager, "save", slot_id):
            return False
        settings, edit, saved_edit = manager.settings_manager, manager._quick_custom_layout_owner, False
        try:
            if edit.is_active:
                if not edit.save(defer_topology_reconciliation=True):
                    return False
                saved_edit = True
            widgets = save_layout_slot(settings.peek_store_key("widgets"), slot_id)     # which changes none of it
            if widgets is None:
                logger.info("[LAYOUT_SLOT] Ignored invalid Quick layout slot save: %s", slot_id)
                return False
            settings.set_widgets_map(widgets, emit_change=False)
            settings.save()
            logger.info("[LAYOUT_SLOT] Saved Quick layout slot %s", slot_id)
            return True
        except Exception:
            logger.error("[LAYOUT_SLOT] Quick layout slot save failed: %s", slot_id, exc_info=True)
            return False
        finally:
            if saved_edit:
                keep_visualizer_awake_for_edit(manager)
                reason = edit.take_deferred_topology_reconciliation()
                if reason is not None:
                    logger.info("[LAYOUT_SLOT] Reconcile persisted CUSTOM topology after slot attempt reason=%s",
                                reason)
                    manager._request_custom_layout_runtime_reload("save_continue")

    def load(self, slot_id: str) -> bool:
        """A slot's layout to the store, and asked for on the displays (``engine.layout_load``), which keep their cards
        until those have faded out."""
        manager = self._manager_ref()
        if self._refused(manager, "load", slot_id):
            return False
        settings = manager.settings_manager
        try:
            widgets = apply_layout_slot(settings.peek_store_key("widgets"), slot_id)     # which changes none of it
            if widgets is None:
                logger.info("[LAYOUT_SLOT] Empty or invalid Quick layout slot load: %s", slot_id)
                return False
            if manager._quick_custom_layout_owner.is_active:
                manager.layout_edit.cancel()
            manager.look.hold(LAYOUT_WRITE)
            settings.set_widgets_map(widgets, emit_change=False)
            settings.save()
            logger.info("[LAYOUT_SLOT] Loaded Quick layout slot %s", slot_id)
            self.previews.loaded(slot_id, widgets)
            manager._request_custom_layout_runtime_reload("slot_load")
            return True
        except Exception:
            logger.error("[LAYOUT_SLOT] Quick layout slot load failed: %s", slot_id, exc_info=True)
            return False
        finally:
            manager.look.release(LAYOUT_WRITE)          # one that was asked for waits for its load instead


__all__ = ["LayoutSlots"]
