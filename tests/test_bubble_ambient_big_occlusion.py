"""Accuracy of decorative bubble masking, without extra full-screen work."""
from types import SimpleNamespace

import pytest

from widgets.spotify_visualizer.bubble_ambient_geometry import select_ambient_occluders


def test_occlusion_uses_all_visible_bubbles_with_the_exact_rendered_radii():
    bubbles = [SimpleNamespace(is_big=False), SimpleNamespace(is_big=True),
               SimpleNamespace(is_big=True), SimpleNamespace(is_big=False)]
    positions = (0.1, 0.2, 0.009, 1.0,
                 0.3, 0.4, 0.084, 1.0,
                 0.5, 0.6, 0.075, 0.0,
                 0.7, 0.8, 0.008, 1.0)
    assert select_ambient_occluders(bubbles, positions) == (
        0.1, 0.2, 0.009, 1.0,
        0.3, 0.4, 0.084, 1.0,
        0.7, 0.8, 0.008, 1.0,
    )


def test_empty_ambient_mask_and_invalid_contracts():
    assert select_ambient_occluders((), ()) == ()
    with pytest.raises(ValueError):
        select_ambient_occluders([SimpleNamespace(is_big=True)], ())


def test_immutable_bubble_frame_requires_complete_bounded_occlusion_records():
    from widgets.spotify_visualizer.render_state import BubbleFrame
    points = (0.5, 0.5, 3.0, 0.7, 1.0, 1.0)
    frame = BubbleFrame(ambient_points=points,
                        ambient_occluders=(0.45, 0.6, 0.07, 0.9))
    assert frame.ambient_occluders == (0.45, 0.6, 0.07, 0.9)
    with pytest.raises(ValueError):
        BubbleFrame(ambient_occluders=(0.45, 0.6, 0.07, 0.9))
    with pytest.raises(ValueError):
        BubbleFrame(ambient_points=points, ambient_occluders=(0.4, 0.6))
    with pytest.raises(ValueError):
        BubbleFrame(ambient_points=points, ambient_occluders=(0.4, 0.6, float("nan"), 0.7))


# ------------------------------------------------------------------------------------------- the mask on the GPU


