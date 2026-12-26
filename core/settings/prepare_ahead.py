"""The one choice about the prepared Visualizers: whether the app prepares them ahead at all while Settings is open
(``rendering/quick/shaders_ahead.py``). Only Settings reads it: a saver draws the same either way. Pause is of the run
and is not stored."""
from __future__ import annotations

PREPARE_AHEAD_KEY = "ui.prepare_visualizers"


def read_prepare_ahead(settings) -> bool:
    """As stored; anything but a yes or a no reads as the canonical default."""
    stored = settings.get(PREPARE_AHEAD_KEY)
    if isinstance(stored, bool):
        return stored
    from core.settings.default_contract import require_canonical_default

    return bool(require_canonical_default(PREPARE_AHEAD_KEY))


__all__ = ["PREPARE_AHEAD_KEY", "read_prepare_ahead"]
