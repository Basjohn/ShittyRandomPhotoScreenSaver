"""Spin box columns in Settings: never narrower than their own hint, one right edge per stacked column.

One owner, run by the shared Settings style pass (``ui.widgets.control_shadow._style_scope``, which the typography
adapter already shares): no tab names a spin box width. A spin box's *column* is read from the real layout it sits
in: the nearest vertical box layout above it is the form column, each item of that layout is a row, and the Nth
spin box of a row belongs to column N. Both halves of a pair (``shared_styles.add_pair_row``) count from the first
place, so the boxes of a pair are as wide as each other and as the boxes above and below. Every spin box of a column
gets the widest hint among them as its minimum width, so a column ends at one right edge and no box is ever squeezed
below its own hint (value and suffix intact).

It runs when a scope is first styled and again for scopes that are built or shown later (the pass's existing
one-shot lazy hook); it holds no state, timer, poll or per-frame filter.
"""
from __future__ import annotations

from PySide6.QtWidgets import QAbstractSpinBox, QBoxLayout, QLayout, QLayoutItem, QWidget

_QWIDGETSIZE_MAX = 16777215
_APPLIED = "settingsSpinColumnMinimum"


def _is_half(layout: QLayout | None) -> bool:
    """Whether ``layout`` is one half of a pair: part of a row, never a form column of its own."""
    return layout is not None and bool(layout.property("settingsPairHalf"))


def _by_place(item: QLayoutItem) -> list[list[QAbstractSpinBox]]:
    """The spin boxes of one row item by their place in the row, in layout order (a row widget's layout, or a nested
    one). Either half of a pair counts from the first place, so its two boxes share one."""
    widget = item.widget()
    if isinstance(widget, QAbstractSpinBox):
        return [[widget]]
    inner = widget.layout() if widget is not None else item.layout()
    places: list[list[QAbstractSpinBox]] = []
    for index in range(inner.count() if inner is not None else 0):
        below = _by_place(inner.itemAt(index))
        if not _is_half(inner.itemAt(index).layout()):
            places.extend(below)
            continue
        for place, boxes in enumerate(below):
            if place < len(places):
                places[place].extend(boxes)
            else:
                places.append(boxes)
    return places


def _chain_to(layout: QLayout, target: QWidget) -> list[tuple[QLayout, int]] | None:
    """Path of (layout, item index) from ``layout`` down to the item holding ``target`` (through nested layouts
    and through child widgets' own layouts)."""
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item.widget() is target:
            return [(layout, index)]
        inner = item.layout()
        if inner is None and item.widget() is not None and item.widget() is not target:
            inner = item.widget().layout()
        if inner is not None:
            tail = _chain_to(inner, target)
            if tail is not None:
                return [(layout, index)] + tail
    return None


def spin_column(spin: QAbstractSpinBox) -> list[QAbstractSpinBox]:
    """Every spin box stacked in the same form column as ``spin`` (``spin`` included), or just ``spin``."""
    held = spin
    while True:
        parent = held.parentWidget()
        if parent is None:
            return [spin]
        top = parent.layout()
        chain = _chain_to(top, held) if top is not None else None
        if chain is not None:
            # The nearest vertical box layout above the spin (a pair's half is part of a row, not a column) is the form
            # column; the item below it is its row.
            for layout, row_index in reversed(chain):
                if isinstance(layout, QBoxLayout) and not _is_half(layout) and layout.direction() in (
                        QBoxLayout.Direction.TopToBottom, QBoxLayout.Direction.BottomToTop):
                    column = next((place for place, boxes in enumerate(_by_place(layout.itemAt(row_index)))
                                   if spin in boxes), None)
                    if column is None:
                        return [spin]
                    rows = [_by_place(layout.itemAt(other)) for other in range(layout.count())]
                    return [box for row in rows if column < len(row) for box in row[column]]
        if parent.isWindow():
            return [spin]
        held = parent                                # no vertical layout at this level: climb to the row's host


def _is_pinned(spin: QAbstractSpinBox) -> bool:
    """A box someone fixed or capped is theirs; the guard test names such boxes instead of this rule fighting them."""
    return spin.maximumWidth() < _QWIDGETSIZE_MAX or (
        spin.minimumWidth() > 0 and spin.property(_APPLIED) != spin.minimumWidth())


def equalise_spin_columns(scope: QWidget) -> None:
    """Give every spin box under ``scope`` its column's widest hint as a minimum width."""
    spins = [scope] if isinstance(scope, QAbstractSpinBox) else []
    spins.extend(scope.findChildren(QAbstractSpinBox))
    done: set[int] = set()
    for spin in spins:
        if id(spin) in done:
            continue
        column = [member for member in spin_column(spin) if not _is_pinned(member)]
        done.update(id(member) for member in column)
        for member in column:
            if member.property(_APPLIED) is not None:
                member.setMinimumWidth(0)            # measure the box's own hint, not the previous pass's floor
        if not column:
            continue
        for member in column:
            member.ensurePolished()
        target = max(member.sizeHint().width() for member in column)
        for member in column:
            member.setMinimumWidth(target)
            member.setProperty(_APPLIED, target)
