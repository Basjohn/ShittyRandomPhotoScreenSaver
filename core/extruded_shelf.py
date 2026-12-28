"""Extruded Bubble's sunlit shelf as the bubbles meet it: whether a scene stands on it, the ground they rise from and the water
over it. What the shelf is drawn with is ``rendering.native.extruded_bubble_shelf``'s, its texts
``rendering.gl_programs.extruded_bubble_shelf``'s; both take these numbers from here."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

#: The ledge's height.
SHELF_HEIGHT = -2.8
#: How it rises along x and z, and the most its swells and stones stand over that: under it nothing is seen of a bubble.
SHELF_RISE, SHELF_SWELL = (0.010, -0.080), 0.25
#: The most of the picture's height a bubble covers, however near it drifts.
WIDEST_SEEN = 0.21
#: The water over the ledge that bubbles rise in, as the home view sees it (``OpenWater``'s numbers, in order).
WATER_SEEN = (15.0, 6.5, 32.0, 1.08, 17.0, (-1.5, 12.5))


def shelf_shadow(parameters: Mapping[str, Any]) -> str | None:
    """The shadow the shelf's packs are built with (``extruded_bubble_shelf.SHADOWS``); None for a scene off the shelf."""
    if (not parameters["extruded_bubble_kelp"] or parameters["extruded_bubble_kelp_ground"] != "Shelf"
            or parameters["extruded_bubble_light_type"] != "Sunlit Surface"):
        return None
    return "map" if float(parameters["extruded_bubble_shelf_shadow"]) > 0.0 else "none"


def on_shelf(parameters: Mapping[str, Any]) -> bool:
    return shelf_shadow(parameters) is not None


def ledge(parameters: Mapping[str, Any]) -> tuple[float, float, float] | None:
    """The ground the bubbles rise from: its height at the world's middle, over its swells, and its rise along x and z;
    None off the shelf, whose bubbles rise out of the deep."""
    return (SHELF_HEIGHT - 5.0 * SHELF_RISE[1] + SHELF_SWELL, *SHELF_RISE) if on_shelf(parameters) else None


def open_water(parameters: Mapping[str, Any]):
    """The water over that ground, which bubbles rise from all of; None off the shelf."""
    from widgets.spotify_visualizer.extruded_bubble_geometry import OpenWater

    return OpenWater(*WATER_SEEN) if on_shelf(parameters) else None


__all__ = ["SHELF_HEIGHT", "SHELF_RISE", "SHELF_SWELL", "WATER_SEEN", "WIDEST_SEEN", "ledge", "on_shelf", "open_water", "shelf_shadow"]
