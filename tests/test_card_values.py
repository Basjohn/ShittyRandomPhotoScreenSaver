"""A colour with an opacity of its own on top."""
from __future__ import annotations

from rendering.quick.widgets.card_values import with_alpha


def test_an_opacity_scales_the_colours_own(qt_app):
    assert with_alpha((9, 8, 7, 200), 0.5).getRgb() == (9, 8, 7, 100)
    assert with_alpha((9, 8, 7, 200), 5.0).alpha() == 255 and with_alpha((9, 8, 7, 200), -1.0).alpha() == 0
