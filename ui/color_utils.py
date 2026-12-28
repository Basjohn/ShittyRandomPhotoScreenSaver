"""Centralized QColor ↔ list conversion utilities.

All UI and rendering code should use these functions instead of
inline conversion logic. Consolidates duplicated patterns from
widgets_tab_media.py and rendering/widget_setup.py.
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtGui import QColor

from core.logging.logger import get_logger

logger = get_logger(__name__)


def qcolor_to_list(color: Optional[QColor], fallback: Optional[List[int]] = None) -> List[int]:
    """Convert a QColor to an RGBA list [r, g, b, a].

    Args:
        color: QColor to convert (may be None or invalid)
        fallback: Default list if conversion fails. Defaults to [255, 255, 255, 255].

    Returns:
        List of [r, g, b, a] integers.
    """
    if fallback is None:
        fallback = [255, 255, 255, 255]
    if color is None:
        return list(fallback)
    try:
        if not color.isValid():
            return list(fallback)
        return [color.red(), color.green(), color.blue(), color.alpha()]
    except Exception:
        logger.debug("[COLOR_UTILS] qcolor_to_list failed, using fallback %s", fallback, exc_info=True)
        return list(fallback)
