"""A damaged stored value never stops a card and never leaves its range: it becomes the default or the nearest end."""
from __future__ import annotations

import pytest
from PySide6.QtGui import QColor

from rendering.quick.widgets.card_values import as_bool, bounded_float, bounded_int, rgba, with_alpha

DEFAULT = (1, 2, 3, 4)


@pytest.mark.parametrize("stored, expected", (
    (12, 12), ("12", 12), (12.9, 12), (99, 20), (-5, 8), ("x", 10), (None, 10), ([], 10), (True, 8),
))
def test_a_number_stays_in_its_range(stored, expected):
    assert bounded_int(stored, 10, 8, 20) == expected


@pytest.mark.parametrize("stored, expected", ((0.5, 0.5), ("0.5", 0.5), (3, 1.0), (-3, 0.0), ("x", 0.25), (None, 0.25)))
def test_a_fraction_stays_in_its_range(stored, expected):
    assert bounded_float(stored, 0.25, 0.0, 1.0) == expected


@pytest.mark.parametrize("default", (True, False))
def test_a_switch_reads_the_words_people_store(default):
    assert all(as_bool(word, default) for word in (True, "true", " ON ", "yes", "1", 1, "perhaps"))
    assert not any(as_bool(word, default) for word in (False, "false", " Off ", "no", "0", 0))
    assert as_bool(None, default) is default


def test_a_colour_is_read_from_every_spelling_the_settings_hold(qt_app):
    assert rgba([10, 20, 30], DEFAULT) == (10, 20, 30, 255)
    assert rgba((10, 20, 30, 400), DEFAULT) == (10, 20, 30, 255)
    assert rgba(QColor(5, 6, 7, 8), DEFAULT) == (5, 6, 7, 8)
    for damaged in (None, [1, 2], ["x", 2, 3], "nonsense", {}):
        assert rgba(damaged, DEFAULT) == DEFAULT
    assert rgba("#80aabbcc", DEFAULT) == (0xAA, 0xBB, 0xCC, 0x80)


def test_an_opacity_scales_the_colours_own(qt_app):
    assert with_alpha((9, 8, 7, 200), 0.5).getRgb() == (9, 8, 7, 100)
    assert with_alpha((9, 8, 7, 200), 5.0).alpha() == 255 and with_alpha((9, 8, 7, 200), -1.0).alpha() == 0
