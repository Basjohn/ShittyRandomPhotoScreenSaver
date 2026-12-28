"""What Edit and the expanded view are doing, asked of a ``DisplayManager``: which of the two holds the layout now, on
which display, and with what unsaved.

Edit's one session is ``QuickCustomLayoutOwner``'s. The expanded view is its coordinator's
(``ExpandedDisplayCoordinator``), which exists once a mode can be expanded. Nothing is kept here. Every question can be
asked of a manager that has neither yet."""
from __future__ import annotations

from typing import Any


def _layout(manager: Any) -> Any | None:
    return getattr(manager, "_quick_custom_layout_owner", None)


# The expanded view ----------------------------------------------------------------------------------------------------
def takeover_coordinator(manager: Any) -> Any | None:
    return getattr(manager, "_expanded_display_coordinator", None)


def takeover_blocks_layout(manager: Any) -> bool:
    """An expanded (or changing) view: ordinary layout gestures, edit glyphs and transfers wait."""
    coordinator = takeover_coordinator(manager)
    return coordinator is not None and coordinator.blocks_ordinary_layout


def takeover_owner_retired(manager: Any) -> None:
    coordinator = takeover_coordinator(manager)
    if coordinator is not None:
        coordinator.owner_retired()


def takeover_edit_exited(manager: Any, *, saved: bool) -> None:
    coordinator = takeover_coordinator(manager)
    if coordinator is not None and not manager._quick_custom_layout_owner.is_active:
        coordinator.edit_exited(saved=saved)


# Edit -----------------------------------------------------------------------------------------------------------------
def fullscreen_edit_open(manager: Any) -> bool:
    """Fullscreen Edit is open: the session edits the expanded display's overlays only."""
    return getattr(_layout(manager), "is_fullscreen", False) is True


def fullscreen_draft_pending(manager: Any) -> bool:
    """Fullscreen Edit holds an unsaved draft (Save or Cancel first)."""
    return getattr(_layout(manager), "fullscreen_draft_pending", False) is True


def edit_open_on(manager: Any, unit: Any) -> bool:
    """Edit is open and its session edits ``unit``'s display: in Fullscreen Edit only the expanded one, in an Edit
    beside it every other one, else all."""
    layout = _layout(manager)
    if layout is None or not layout.is_editing:
        return False
    edits_display = getattr(layout, "edits_display", None)
    return True if edits_display is None else bool(edits_display(unit))


def edit_holds_visualizer(manager: Any) -> bool:
    """The open Edit works on the Visualizer's ordinary card: never Fullscreen Edit, which works on the overlays, nor an
    Edit beside the expanded view, whose session leaves the view's display out."""
    return not fullscreen_edit_open(manager) and edit_open_on(manager, getattr(manager, "_quick_visualizer_unit", None))


# The Visualizer under it ----------------------------------------------------------------------------------------------
def keep_visualizer_awake_for_edit(manager: Any) -> None:
    """An open Edit, or a direct gesture's session, works on a running Visualizer, whatever plays
    (``VisualizerPark.keep_awake``)."""
    owner = manager._quick_visualizer_owner
    if owner is not None and not owner.is_retired:
        owner.keep_awake("edit", manager._quick_custom_layout_owner.is_active)


def visualizer_waking(manager: Any) -> bool:
    """It was woken from standing still and is not fully shown yet: Save and Cancel wait for that."""
    owner = manager._quick_visualizer_owner
    return owner is not None and not owner.is_retired and owner.returning
