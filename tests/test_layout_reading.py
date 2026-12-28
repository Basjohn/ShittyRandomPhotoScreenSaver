"""What stands in a layout is read from its widgets (``ui/layout_reading.py``): the same as Qt's own items say."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLayout, QStackedLayout, QVBoxLayout, QWidget

from ui.flow_layout import FlowContainer
from ui.layout_reading import LayoutReading, holder_of

pytestmark = pytest.mark.qt


def _page() -> tuple[QWidget, dict[str, QWidget]]:
    """Every kind of layout in each other, made in another order than they are read; one widget stands in none."""
    page, named = QWidget(), {name: QLabel(name) for name in "abcdefgh"}
    top, row, grid, stack = QVBoxLayout(page), QHBoxLayout(), QGridLayout(), QStackedLayout()
    row.addWidget(named["d"])
    row.addStretch()
    row.insertWidget(0, named["c"])
    grid.addWidget(named["f"], 1, 1)
    grid.addWidget(named["e"], 0, 0, 2, 1)
    stack.addWidget(named["g"])
    top.addSpacing(5)
    top.addWidget(named["b"])
    top.addLayout(row)
    top.addLayout(grid)
    top.addLayout(stack)
    top.insertWidget(0, named["a"])
    named["h"].setParent(page)
    return page, named


def _as_qt_says(layout: QLayout) -> list:
    items = [layout.itemAt(index) for index in range(layout.count())]
    return [item.widget() or item.layout() for item in items]


def test_every_place_of_every_layout_is_what_qt_says(qt_app):
    page, _named = _page()
    layouts = [page.layout(), *page.layout().findChildren(QLayout)]
    assert len(layouts) == 4
    for reading in (LayoutReading(), LayoutReading()):
        for layout in reversed(layouts):
            assert reading.members(layout) == _as_qt_says(layout) and len(reading.members(layout)) == layout.count()


def test_the_way_down_to_a_widget_and_a_widget_in_no_layout(qt_app):
    page, named = _page()
    top, reading = page.layout(), LayoutReading()
    row = holder_of(top, named["d"])
    assert reading.path(top, named["d"]) == [(top, row), (row, named["d"])]
    assert reading.path(top, named["a"]) == [(top, named["a"])]
    assert reading.path(top, named["h"]) == [] and holder_of(top, named["h"]) is None


def test_a_layout_of_our_own_and_one_that_is_on_no_widget_yet(qt_app):
    flow, pills = FlowContainer(), [QLabel(name) for name in "xyz"]
    for pill in pills:
        flow.addWidget(pill)
    outer, inner = QVBoxLayout(), QHBoxLayout()
    outer.addSpacing(3)
    outer.addLayout(inner)
    assert LayoutReading().members(flow.flow) == pills
    assert LayoutReading().members(outer) == [None, inner] and LayoutReading().members(inner) == []
