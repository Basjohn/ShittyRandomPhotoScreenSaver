"""Freeform 3D overflow and the framed Neon Basin retain distinct clip contracts."""
from __future__ import annotations


import pytest

pytest.importorskip("OpenGL")

W, H = 480, 270                     # the item
WW, WH = 3 * W, 3 * H               # the window it sits in the middle of


# Item pixels -> clip space with the item in the middle third of the window.
_MATRIX = (2 / WW, 0, 0, 0, 0, -2 / WH, 0, 0, 0, 0, 1, 0, -1 / 3, 1 / 3, 0, 1)


def test_the_reach_grows_in_steps_and_never_past_the_window():
    from types import SimpleNamespace

    from rendering.quick.scene3d.frame import REACH_STEP, item_pixel_rect, reach_item_frame

    frame = SimpleNamespace(viewport=(0, 0, WW, WH), logical_size=(float(W), float(H)), matrix_values=_MATRIX,
                            quad_vao=0)
    small = reach_item_frame(frame, (-1.0, -1.0, W + 1.0, H + 1.0))
    assert small.logical_size == pytest.approx((W + 2 * REACH_STEP * H, H + 2 * REACH_STEP * H))
    assert reach_item_frame(frame, (-2.0, -2.0, W + 2.0, H + 2.0)).logical_size == small.logical_size
    assert reach_item_frame(frame, (0.0, 0.0, W, H)).logical_size == (W, H)
    huge = reach_item_frame(frame, (-1e6, -1e6, 1e6, 1e6))
    assert item_pixel_rect(huge) == (0, 0, WW, WH)
