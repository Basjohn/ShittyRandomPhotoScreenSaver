"""The one sentence Settings controls with an effect outside the settings store carry.

Revert Changes returns settings values only; it cannot undo a cache clear, an account sign-in or sign-out, or a file
written by Export or Save Preset As. Each such control says so at the control itself (its tooltip or its
confirmation), with this sentence, so the wording is the same everywhere. It promises no rollback.
"""
from __future__ import annotations

OUTSIDE_EFFECT_NOTE = "Takes effect at once and is not undone by Revert Changes."


def with_outside_effect_note(text: str, *, separator: str = " ") -> str:
    """``text`` followed by the shared sentence (once)."""
    if OUTSIDE_EFFECT_NOTE in text:
        return text
    return f"{text}{separator}{OUTSIDE_EFFECT_NOTE}" if text else OUTSIDE_EFFECT_NOTE
