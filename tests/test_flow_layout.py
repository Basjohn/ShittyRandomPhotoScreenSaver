"""Responsive FlowLayout invariants (Phase E2 §7).

Deterministic, width-driven assertions (no exact pixel overfitting): the layout
wraps to more rows as width shrinks, packs more columns as width grows, preserves
child order, and lets hidden children collapse so remaining items reflow.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QRect, QSize
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from ui.flow_layout import FlowLayout


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _host(n: int, *, item_width: int = 100, item_height: int = 30):
    host = QWidget()
    flow = FlowLayout(host, h_spacing=10, v_spacing=10)
    buttons = []
    for i in range(n):
        b = QPushButton(f"b{i}")
        b.setFixedSize(item_width, item_height)
        flow.addWidget(b)
        buttons.append(b)
    return host, flow, buttons


def test_narrow_wraps_taller_than_wide(qapp):
    _host_w, flow, _b = _host(8)
    wide = flow.heightForWidth(2000)
    narrow = flow.heightForWidth(120)
    assert narrow > wide  # fewer columns when narrow -> more rows -> taller


def test_wide_fits_single_row(qapp):
    _host_w, flow, _b = _host(6, item_height=30)
    # Very wide: all six fit on one row (height ~ one item + margins).
    assert flow.heightForWidth(5000) <= 30 + 12  # one row, small slack


def test_more_columns_when_wider(qapp):
    # A width fitting ~2 columns is taller than one fitting ~4 columns.
    _host_w, flow, _b = _host(8, item_width=100)
    two_col = flow.heightForWidth(230)   # ~2 per row
    four_col = flow.heightForWidth(450)  # ~4 per row
    assert two_col > four_col


def test_hidden_items_collapse(qapp):
    host, flow, buttons = _host(8, item_width=100)
    before = flow.heightForWidth(230)
    for b in buttons[4:]:
        b.setVisible(False)
    after = flow.heightForWidth(230)
    assert after <= before  # hidden items free rows


def test_child_order_preserved(qapp):
    _host_w, flow, buttons = _host(5)
    ordered = [flow.itemAt(i).widget() for i in range(flow.count())]
    assert ordered == buttons


def test_uniform_cells_keep_columns_aligned_despite_one_wide_item(qapp):
    """A long label (e.g. "Directional Pixel Accretion") must not shift its row."""
    from PySide6.QtCore import QRect

    host = QWidget()
    flow = FlowLayout(host, h_spacing=10, v_spacing=10, uniform_cells=True)
    widths = [100, 100, 100, 160, 100, 100]
    buttons = []
    for i, width in enumerate(widths):
        b = QPushButton(f"b{i}")
        b.setFixedSize(width, 30)
        flow.addWidget(b)
        buttons.append(b)
    flow.setGeometry(QRect(0, 0, 3 * 160 + 2 * 10, 200))

    xs = [b.geometry().x() for b in buttons]
    assert xs[:3] == xs[3:]  # row 2 columns line up with row 1
    assert buttons[3].geometry().y() > buttons[0].geometry().y()


def _columns(widths, room):
    host = QWidget()
    flow = FlowLayout(host, h_spacing=8, v_spacing=8, columns=True)
    pills = [QPushButton(host) for _ in widths]
    for pill, width in zip(pills, widths):
        pill.sizeHint = lambda width=width: QSize(width, 30)
        pill.minimumSizeHint = pill.sizeHint
        flow.addWidget(pill)
    flow.setGeometry(QRect(0, 0, room, 200))
    return host, flow, [pill.geometry() for pill in pills]


def test_a_row_of_tabs_stands_in_columns_and_loses_no_name(qapp):
    widths = [70, 80, 90, 100, 70, 130, 80, 90, 260, 100, 70]
    for room in range(280, 1400, 37):
        host, flow, places = _columns(widths, room)
        rows = sorted({place.y() for place in places})
        assert all(place.width() >= width for place, width in zip(places, widths)), room
        assert max(place.x() + place.width() for place in places) <= room
        assert places == sorted(places, key=lambda place: (place.y(), place.x()))           # in their order
        assert all(b.x() - a.x() - a.width() == 8 for a, b in zip(places, places[1:]) if a.y() == b.y()), room
        assert flow.heightForWidth(room) == rows[-1] + 30
        if len(rows) > 1:
            starts = {place.x() for place in places if place.y() == rows[0]}
            ends = {place.x() + place.width() for place in places if place.y() == rows[0]}
            assert max(ends) == room, room                                                   # a full row ends at the edge
            assert all(place.x() in starts or place.x() - 8 in ends or any(p.x() < place.x() < p.x() + p.width() for p in places
                       if p.y() == rows[0]) for place in places), room


def test_a_tab_that_is_hidden_has_no_column_and_no_room_is_no_fault(qapp):
    host, flow, _places = _columns([90] * 8, 400)
    pills = [flow.itemAt(index).widget() for index in range(flow.count())]
    pills[1].hide()
    flow.setGeometry(QRect(0, 0, 400, 200))
    shown = [pill.geometry() for pill in pills if pill is not pills[1]]
    assert [place.x() for place in shown[:4]] == [0, 102, 204, 306] and shown[1].width() == 94
    assert flow.heightForWidth(0) > 0 and flow.heightForWidth(-20) > 0


def test_tabs_on_one_row_are_all_as_wide_as_the_widest(qapp):
    _host_w, _flow, places = _columns([70, 120, 90], 900)
    assert {place.width() for place in places} == {120} and {place.y() for place in places} == {0}
    _host_w, _flow, places = _columns([], 900)
    assert places == []
