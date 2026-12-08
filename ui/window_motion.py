"""Window Motion's slide, pure (Spec.md "Window Motion"; ``Current_Plan.md`` step 7 rung 5).

No Qt: rects are ``(x, y, width, height)`` in logical pixels, as Qt's top-level geometry is. The window driver
(``ui/settings_window_motion.py``) reads the screens, asks :func:`choose_edge` for the edge, builds a
:func:`slide_path` and moves the window to :meth:`SlidePath.position` at each step.

The path enters from fully past one edge of the display holding the settled rect: 450 ms ease-out (cubic) to
:data:`OVERSHOOT_PX` past the settled rect along the travel, then 150 ms ease-in-out back onto it. Explicit keyframes,
not an overshooting curve, so the overshoot never scales with the distance travelled. An edge whose start rect would
lie on another monitor is never used (the path would cross that monitor, and a DPI boundary with it); the overshoot
never leaves the display. Together, no part of the path is on any other monitor.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

Rect = tuple[int, int, int, int]

SLIDE_OUT_MS = 450
SLIDE_BACK_MS = 150
SLIDE_MS = SLIDE_OUT_MS + SLIDE_BACK_MS
OVERSHOOT_PX = 10

#: The direction of travel (unit step in x, y) when entering from each edge.
_TRAVEL = {"top": (0, 1), "bottom": (0, -1), "left": (1, 0), "right": (-1, 0)}
_OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
_PERPENDICULAR = {"top": ("left", "right"), "bottom": ("left", "right"),
                  "left": ("top", "bottom"), "right": ("top", "bottom")}


def _overlaps(a: Rect, b: Rect) -> bool:
    """A shared area (touching edges do not count)."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def start_rect(edge: str, settled: Rect, display: Rect) -> Rect:
    """The settled rect moved, along the travel only, until it lies wholly past ``edge`` of ``display``."""
    x, y, width, height = settled
    left, top, display_width, display_height = display
    if edge == "top":
        return x, top - height, width, height
    if edge == "bottom":
        return x, top + display_height, width, height
    if edge == "left":
        return left - width, y, width, height
    if edge == "right":
        return left + display_width, y, width, height
    raise ValueError(f"unknown edge {edge!r}")


def _distance_to_edge(edge: str, settled: Rect, display: Rect) -> float:
    x, y, width, height = settled
    left, top, display_width, display_height = display
    centre_x, centre_y = x + width / 2.0, y + height / 2.0
    return {"top": centre_y - top, "bottom": top + display_height - centre_y,
            "left": centre_x - left, "right": left + display_width - centre_x}[edge]


def edge_order(preferred: str, settled: Rect, display: Rect) -> tuple[str, ...]:
    """The chosen edge, then the opposite one, then the two perpendicular ones, nearer to the settled rect first."""
    if preferred not in _TRAVEL:
        raise ValueError(f"unknown edge {preferred!r}")
    first, second = _PERPENDICULAR[preferred]
    if _distance_to_edge(second, settled, display) < _distance_to_edge(first, settled, display):
        first, second = second, first
    return preferred, _OPPOSITE[preferred], first, second


def choose_edge(preferred: str, settled: Rect, display: Rect, screens: Iterable[Rect]) -> str | None:
    """The nearest free edge in :func:`edge_order`: the first whose start rect lies on no other screen. None: the
    display is enclosed for this rect, or the settled rect itself reaches onto another screen (no slide: its path
    could not stay on one display)."""
    others = [tuple(screen) for screen in screens if tuple(screen) != tuple(display)]
    if any(_overlaps(tuple(settled), other) for other in others):
        return None
    for edge in edge_order(preferred, settled, display):
        start = start_rect(edge, settled, display)
        if not any(_overlaps(start, other) for other in others):
            return edge
    return None


def _ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out_cubic(t: float) -> float:
    return 4.0 * t ** 3 if t < 0.5 else 1.0 - (-2.0 * t + 2.0) ** 3 / 2.0


def _between(a: tuple[int, int], b: tuple[int, int], f: float) -> tuple[int, int]:
    return round(a[0] + (b[0] - a[0]) * f), round(a[1] + (b[1] - a[1]) * f)


@dataclass(frozen=True)
class SlidePath:
    """Top-left positions: ``start`` (wholly past the edge), ``peak`` (the overshoot), ``end`` (the settled rect)."""

    edge: str
    start: tuple[int, int]
    peak: tuple[int, int]
    end: tuple[int, int]

    def position(self, elapsed_ms: float) -> tuple[int, int]:
        if elapsed_ms <= 0:
            return self.start
        if elapsed_ms < SLIDE_OUT_MS:
            return _between(self.start, self.peak, _ease_out_cubic(elapsed_ms / SLIDE_OUT_MS))
        if elapsed_ms < SLIDE_MS:
            return _between(self.peak, self.end, _ease_in_out_cubic((elapsed_ms - SLIDE_OUT_MS) / SLIDE_BACK_MS))
        return self.end


def slide_path(edge: str, settled: Rect, display: Rect) -> SlidePath:
    """The path onto ``settled`` from past ``edge``; the overshoot is :data:`OVERSHOOT_PX`, less only where the
    settled rect sits nearer than that to the display's far side (the overshoot stays on the display)."""
    x, y, width, height = settled
    left, top, display_width, display_height = display
    step_x, step_y = _TRAVEL[edge]
    room = {"top": top + display_height - (y + height), "bottom": y - top,
            "left": left + display_width - (x + width), "right": x - left}[edge]
    overshoot = max(0, min(OVERSHOOT_PX, room))
    start_x, start_y, _width, _height = start_rect(edge, settled, display)
    return SlidePath(edge, (start_x, start_y), (x + step_x * overshoot, y + step_y * overshoot), (x, y))


__all__ = ["OVERSHOOT_PX", "Rect", "SLIDE_BACK_MS", "SLIDE_MS", "SLIDE_OUT_MS", "SlidePath", "choose_edge",
           "edge_order", "slide_path", "start_rect"]
