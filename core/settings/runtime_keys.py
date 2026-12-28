"""Every key that does something while the saver runs: the one table of them, for whoever tells the user.

Settings' About page lists it (``ui/settings_about_tab.py``) and the context menu's rows name their keys from it
(``core/settings/context_menu_rows.py``). What a key does is decided in ``rendering/runtime_input.py`` and
``rendering/quick/input_controller.py``; ``tests/test_runtime_keys.py`` presses every key Qt knows there and holds this
table to the answer, so a new key is listed or the test fails. Left out: ``\\``, which saves a picture of the screen in
development and diagnostic builds only, and the keyboard's own media keys, which are Windows'. Qt-free.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RuntimeKey:
    """``keys``: as the page names them. ``chords``: what is pressed, in Qt's names (``Shift+W``); none for the mouse and
    for "any other key". ``editing``: only while the widgets' layout is edited."""

    key_id: str
    keys: tuple[str, ...]
    does: str
    chords: tuple[str, ...] = ()
    editing: bool = False

    @property
    def shown(self) -> str:
        return " / ".join(self.keys)

    @property
    def said(self) -> str:
        """The keys inside a sentence."""
        return " and ".join(self.keys)


@dataclass(frozen=True, slots=True)
class RuntimeKeyGroup:
    title: str
    rows: tuple[RuntimeKey, ...]


_DIGITS = tuple("1234567890")

RUNTIME_KEY_GROUPS: tuple[RuntimeKeyGroup, ...] = (
    RuntimeKeyGroup("Pictures", (
        RuntimeKey("image", ("Z", "X"), "Previous / next", ("Z", "X")),
        RuntimeKey("transition", ("C",), "Next transition", ("C",)),
    )),
    RuntimeKeyGroup("Leaving", (
        RuntimeKey("exit", ("Esc",), "Exit screensaver", ("Escape",)),
        RuntimeKey("other", ("Other keys*",), "Exit"),
        RuntimeKey("mouse", ("Mouse*",), "Exit"),
    )),
    RuntimeKeyGroup("Music", (
        RuntimeKey("play", ("Space",), "Play / pause, resume", ("Space",)),
        RuntimeKey("track", ("←", "→"), "Previous / next", ("Left", "Right")),
        RuntimeKey("player_volume", ("↑", "↓"), "Player volume", ("Up", "Down")),
        RuntimeKey("system_volume", ("PgUp", "PgDn"), "System volume", ("PageUp", "PageDown")),
        RuntimeKey("mute", ("End",), "Mute the system", ("End",)),
        RuntimeKey("play_while_paused", ("Home",), "Play / pause only", ("Home",)),
    )),
    RuntimeKeyGroup("Visualizer", (
        RuntimeKey("fullscreen", ("V",), "Fullscreen", ("V",)),
        RuntimeKey("camera_move", ("W A S D",), "Move in 3D", ("W", "A", "S", "D")),
        RuntimeKey("camera_look", ("Shift + W A S D",), "Look around", ("Shift+W", "Shift+A", "Shift+S", "Shift+D")),
        RuntimeKey("camera_turn", ("Q", "E"), "Look left / right", ("Q", "E")),
        RuntimeKey("camera_home", ("R",), "Reset the view", ("R",)),
        RuntimeKey("auto_rotate", ("O",), "Turning on / off", ("O",)),
        RuntimeKey("camera_drag", ("Ctrl + drag",), "Left turns, right pans"),
    )),
    RuntimeKeyGroup("Displays", (
        RuntimeKey("pause", ("P",), "Pause / resume", ("P",)),
        RuntimeKey("interaction", ("Ctrl (hold)",), "Click widgets", ("Control",)),
        RuntimeKey("menu", ("Ctrl + right-click",), "Context menu"),
        RuntimeKey("slot_load", ("0–9",), "Show, then load a layout", _DIGITS),
        RuntimeKey("slot_save", ("Shift + 0–9",), "Save the layout", tuple(f"Shift+{digit}" for digit in _DIGITS)),
        RuntimeKey("edit_step", ("Ctrl + Z", "L"), "Editing: undo / lock parts", ("Ctrl+Z", "L"), editing=True),
        RuntimeKey("edit_end", ("Enter", "Esc"), "Editing: save / cancel", ("Return", "Escape"), editing=True),
    )),
)

#: What the starred rows leave out.
RUNTIME_KEYS_NOTE = "* not in Interaction Mode"

_BY_ID = {row.key_id: row for group in RUNTIME_KEY_GROUPS for row in group.rows}


def runtime_key(key_id: str) -> RuntimeKey:
    return _BY_ID[key_id]


__all__ = ["RUNTIME_KEYS_NOTE", "RUNTIME_KEY_GROUPS", "RuntimeKey", "RuntimeKeyGroup", "runtime_key"]
