"""The shared sentences Settings controls carry when what they do is not what the store shows now.

Outside the store: Revert Changes returns settings values only; it cannot undo a cache clear, an account sign-in or
sign-out, or a file written by Export or Save Preset As. Each such control says so at the control itself (its tooltip or
its confirmation), with ``OUTSIDE_EFFECT_NOTE``, so the wording is the same everywhere. It promises no rollback.

At the next start (L7-c): the keys read only at the process's or the engine's start
(``core.settings.session_changes.NEXT_START_KEYS``) are stored at once but run from the next start; the Settings exit
keeps the generation for them. The one control that writes such a key, the Graphics Backend row, carries
``NEXT_START_NOTE`` beside it; Import Settings, which can change any of them, adds ``NEXT_START_IMPORT_NOTE`` to its
result when it did (``next_start_values`` before and after). Reset To Defaults says nothing more: the backend row shows
its own note, and no control shows the other keys.
"""
from __future__ import annotations

from typing import Any

OUTSIDE_EFFECT_NOTE = "Takes effect at once and is not undone by Revert Changes."
NEXT_START_NOTE = "Applies At Next Start"
NEXT_START_IMPORT_NOTE = "Graphics, worker, cache and queue settings from this file apply at the next start."


def next_start_values(settings: Any) -> dict[str, Any]:
    """The stored value of every key read only at the start, from the set the Settings exit classifies by (read through
    the module, so one set decides both)."""
    from core.settings import session_changes

    return {key: settings.get(key) for key in sorted(session_changes.NEXT_START_KEYS)}


def with_outside_effect_note(text: str, *, separator: str = " ") -> str:
    """``text`` followed by the shared sentence (once)."""
    if OUTSIDE_EFFECT_NOTE in text:
        return text
    return f"{text}{separator}{OUTSIDE_EFFECT_NOTE}" if text else OUTSIDE_EFFECT_NOTE
