"""The one Visualizer's display among those that take part (``rendering.quick.visualizer_admission``)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from rendering.quick.visualizer_admission import ANY_DISPLAY, requested_visualizer_screen_index, unit_for_visualizer


def _units(*indices):
    return [SimpleNamespace(screen_index=index) for index in indices]


def test_the_display_its_route_names_has_it() -> None:
    units = _units(2, 0, 1)
    assert unit_for_visualizer(1, units) is units[2]


def test_no_other_display_stands_in_for_one_that_is_away() -> None:
    assert unit_for_visualizer(5, _units(3, 1)) is None and unit_for_visualizer(0, []) is None
    away, here = _units(1, 0)
    assert unit_for_visualizer(1, [here]) is None and unit_for_visualizer(1, [here, away]) is away      # back again


def test_all_is_the_first_display_that_takes_part() -> None:
    units = _units(3, 1)
    assert unit_for_visualizer(ANY_DISPLAY, units) is units[1] and unit_for_visualizer(ANY_DISPLAY, []) is None


@pytest.mark.parametrize("route, index", [("ALL", ANY_DISPLAY), (None, ANY_DISPLAY), ("", ANY_DISPLAY), (2, 1), ("1", 0),
                                          (" 3 ", 2), ("0", ANY_DISPLAY), ("-1", ANY_DISPLAY), ("two", ANY_DISPLAY)])
def test_a_stored_route_counts_from_one(route, index) -> None:
    assert requested_visualizer_screen_index(route) == index
