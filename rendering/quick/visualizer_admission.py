"""Which display shows the one Visualizer: asked by the saver (``engine.visualizer_admission``) and by Arrange.

The display its route names has it while that takes part; one that is away or has lost its monitor suppresses it until
it is back (Docs/Historical_Bugs/R-26_Visualizer_Custom_Display_Participation.md). ALL is the first one."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from core.logging.logger import get_logger

logger = get_logger(__name__)
ANY_DISPLAY = -1


def requested_visualizer_screen_index(monitor: object) -> int:
    """A stored route, "ALL" or a number from 1, as a display's index from 0; ``ANY_DISPLAY`` for ALL."""
    route = str(monitor or "ALL").strip().upper()
    if route.isdecimal() and int(route) >= 1:
        return int(route) - 1
    if route != "ALL":
        logger.warning("[SPOTIFY_VIS] Invalid Quick monitor route %r; using first participant", monitor)
    return ANY_DISPLAY


def unit_for_visualizer(requested: int, participants: Iterable[Any]) -> Any | None:
    """Of the displays that take part, by their ``screen_index``: the requested one, or the first for ANY_DISPLAY."""
    units = sorted(participants, key=lambda unit: unit.screen_index)
    return next((unit for unit in units if requested < 0 or unit.screen_index == requested), None)


__all__ = ["ANY_DISPLAY", "requested_visualizer_screen_index", "unit_for_visualizer"]
