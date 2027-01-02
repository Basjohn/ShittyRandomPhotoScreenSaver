"""Ordinary (non-CUSTOM) Visualizer placement relative to the Media card.

One pure rule shared by the saver (``DisplayManager``) and Settings Arrange, so
the Settings canvas shows the Visualizer exactly where the saver docks it.
Coordinates are display-local; no Qt object, timer or settings access.
"""
from __future__ import annotations

from typing import Sequence

VISUALIZER_MEDIA_GAP = 20.0


def resolve_visualizer_media_origin(
    media_rect: Sequence[float],
    visualizer_size: Sequence[float],
    display_size: Sequence[float],
    *,
    gap: float = VISUALIZER_MEDIA_GAP,
) -> tuple[float, float, bool]:
    """Return ``(x, y, overfull)`` for a Visualizer docked to Media.

    Prefers the vertical side with more usable space (top Media -> below,
    bottom Media -> above). Horizontal adjacency is only a fallback when
    neither vertical side fits. A side with room for the card but not for the
    whole gap is taken with the gap that is left, before the card would cover
    Media. ``overfull`` reports a pair that fits on no side; the result is then
    clamped on the larger vertical side.
    """

    media_x, media_y, media_width, media_height = (float(value) for value in media_rect)
    vis_width, vis_height = (float(value) for value in visualizer_size)
    width, height = (float(value) for value in display_size)
    below_space = height - (media_y + media_height)
    above_space = media_y
    right_space = width - (media_x + media_width)
    left_space = media_x
    x = max(0.0, min(media_x, width - vis_width))
    y = max(0.0, min(media_y, height - vis_height))

    for least in (gap, 0.0):
        below, above = below_space - vis_height, above_space - vis_height      # what each side has left beside the card
        if max(below, above) >= least:
            if below >= least and (above < least or below_space >= above_space):
                return x, media_y + media_height + min(gap, below), False
            return x, above_space - vis_height - min(gap, above), False
        # Exceptional very-tall pair: keep adjacency by trying horizontal free
        # space before conceding that the display is genuinely overfull.
        right, left = right_space - vis_width, left_space - vis_width
        if max(right, left) >= least:
            if right >= least and (left < least or right_space >= left_space):
                return media_x + media_width + min(gap, right), y, False
            return left_space - vis_width - min(gap, left), y, False
    y = (
        max(0.0, min(media_y + media_height + gap, height - vis_height))
        if below_space >= above_space
        else max(0.0, min(media_y - gap - vis_height, height - vis_height))
    )
    return x, y, True


__all__ = ["VISUALIZER_MEDIA_GAP", "resolve_visualizer_media_origin"]
