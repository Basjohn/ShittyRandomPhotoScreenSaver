"""The rows of the saver's right-click menu a user can turn off (Settings, Layout, Context Menu).

``CONTEXT_MENU_SECTIONS`` is the one list of rows and their one order: the menu is composed from it
(``rendering/quick/context_menu.py``) and the Settings page shows it. A separator stands between two sections that both
show something.

What is stored (``input.context_menu_hidden_rows``) is the rows turned *off*, by id. A list of the rows turned on would
hide every row a later version adds from whoever had touched the page, and a position would come to mean another row.
An id is therefore never renamed or reused. Qt-free.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from core.settings.runtime_keys import runtime_key

HIDDEN_ROWS_KEY = "input.context_menu_hidden_rows"


@dataclass(frozen=True, slots=True)
class ContextMenuRow:
    """One row that can be turned off: its stored id, its name in Settings, what it does (Guided Setup's last page lists
    that) and what else there is to know. ``needs``: what the menu leaves the row out without."""

    row_id: str
    label: str
    does: str
    more: str = ""
    needs: str = ""

    @property
    def tip(self) -> str:
        return f"{self.does} {self.more}".rstrip()


CONTEXT_MENU_SECTIONS: tuple[tuple[ContextMenuRow, ...], ...] = (
    (
        ContextMenuRow("images", "Images",
                       "Previous and next image, save the one on screen, or ban it.",
                       f"{runtime_key('image').said} still change the image."),
    ),
    (
        ContextMenuRow("transition", "Change Transition",
                       "Pick one transition or Random.", f"{runtime_key('transition').said} still goes through them."),
        ContextMenuRow("visualizer", "Change Visualizer",
                       "Switch the Visualizer's mode.", needs="a Visualizer"),
        ContextMenuRow("preset", "Select Preset",
                       "Switch the running Visualizer's preset.", needs="a Visualizer mode with presets"),
        ContextMenuRow("layout_slot", "Select Layout Slot",
                       "Load a saved widget layout.", f"The keys {runtime_key('slot_load').said} still load slots.",
                       needs="a saved slot"),
    ),
    (
        ContextMenuRow("card_settings", "Card Settings (over a card)",
                       "Open the settings of the card you right-clicked.",
                       "It stands right above Settings, with the card's name, and only over a card."),
        ContextMenuRow("settings", "Settings", "Open Settings over the saver."),
        ContextMenuRow("layout", "Edit Widget Layout",
                       "Move and resize widgets on the saver.", "While editing, this is Save, Cancel and Reset instead."),
        ContextMenuRow("pause", "Pause / Resume", "Pause the saver, or resume a paused one.",
                       f"{runtime_key('pause').said} does the same."),
    ),
    (
        ContextMenuRow("dimming", "Background Dimming", "Darken the picture behind your widgets."),
        ContextMenuRow("interaction", "Interaction Mode", "Keep widgets clickable without holding Ctrl."),
    ),
    (
        ContextMenuRow("exit", "Exit Screensaver", "Close the saver.", f"{runtime_key('exit').said} still does."),
    ),
)

CONTEXT_MENU_ROW_IDS: tuple[str, ...] = tuple(row.row_id for section in CONTEXT_MENU_SECTIONS for row in section)


def _stored_ids(stored: Any) -> tuple[str, ...]:
    if isinstance(stored, (str, bytes)) or not isinstance(stored, Iterable):
        return ()
    return tuple(dict.fromkeys(str(row_id) for row_id in stored))


def hidden_context_menu_rows(stored: Any) -> frozenset[str]:
    """The rows ``stored`` (the value under ``HIDDEN_ROWS_KEY``) turns off; an id this version does not know is none."""
    return frozenset(_stored_ids(stored)) & frozenset(CONTEXT_MENU_ROW_IDS)


def with_context_menu_row(stored: Any, row_id: str, shown: bool) -> list[str]:
    """The value to store once ``row_id`` is turned on or off: the menu's own order, then what a newer version stored
    (kept, so going back to it loses nothing)."""
    if row_id not in CONTEXT_MENU_ROW_IDS:
        raise ValueError(f"unknown context menu row {row_id!r}")
    hidden = set(_stored_ids(stored))
    hidden.discard(row_id) if shown else hidden.add(row_id)
    return [*(known for known in CONTEXT_MENU_ROW_IDS if known in hidden),
            *(other for other in _stored_ids(stored) if other in hidden and other not in CONTEXT_MENU_ROW_IDS)]


__all__ = ["CONTEXT_MENU_ROW_IDS", "CONTEXT_MENU_SECTIONS", "ContextMenuRow", "HIDDEN_ROWS_KEY",
           "hidden_context_menu_rows", "with_context_menu_row"]
