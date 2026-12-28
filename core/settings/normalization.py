"""How a stored value that should be a bool becomes one, or the caller's own fallback, with one line in the log."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_TRUE = frozenset({"true", "yes", "1", "on", "enabled"})
_FALSE = frozenset({"false", "no", "0", "off", "disabled"})


def normalize_bool(value: Any, fallback: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return fallback
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        word = value.strip().lower()
        if word in _TRUE:
            return True
        if word in _FALSE:
            return False
    logger.warning("[SETTINGS_NORM] Failed to normalize bool: value=%r, using fallback=%r", value, fallback)
    return fallback
