"""The shared thick liquid (``rendering.gl_programs.liquid_body``): what its field promises, on the CPU mirrors."""
from __future__ import annotations

import math

import pytest

from rendering.gl_programs import liquid_body as liquid


def test_a_lone_piece_is_a_ball():
    for step in range(20):
        q = step / 20.0
        ball = math.sqrt(max(liquid.VISIBLE ** 2 - q * q, 0.0))
        assert liquid.half_depth(liquid.piece(q, 0.0, 0.0), 1.0) == pytest.approx(ball, abs=1e-6)


def test_a_piece_drawn_out_keeps_its_width():
    assert liquid.piece(0.4, 1.7, 2.0) == pytest.approx(liquid.piece(0.4, 0.0, 0.0))
    assert liquid.piece(0.0, 3.0, 2.0) == 0.0


def test_pieces_near_one_another_join_and_pulled_apart_they_part():
    def middle(apart: float) -> float:
        return liquid.half_depth(2.0 * liquid.piece(apart / 2.0, 0.0, 0.0), 1.0)

    touching = 2.0 * liquid.VISIBLE                         # where two hard balls would only just meet
    assert middle(touching) > 0.0                           # these have already joined
    assert middle(touching * 0.8) > middle(touching) > middle(touching * 1.1)
    assert middle(1.8) == 0.0                               # and further off they are two again


def test_more_liquid_is_thicker_and_faded_liquid_is_gone():
    assert liquid.half_depth(8.0, 0.02) > liquid.half_depth(2.0, 0.02) > 0.0
    assert liquid.half_depth(8.0, 0.02) == pytest.approx(2.0 * liquid.half_depth(8.0, 0.01))
    assert liquid.half_depth(liquid.piece(0.0, 0.0, 0.0, weight=0.3), 1.0) == 0.0
