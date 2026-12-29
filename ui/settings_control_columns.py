"""Columns of boxes in Settings: no box narrower than its own hint, one right edge per stacked column.

One owner, run by the shared Settings style pass (``ui.widgets.control_shadow._style_scope``, which the typography
adapter already shares): no tab names a width. A box's *column* is read from the real layout it sits in: the nearest
vertical box layout above it is the form column, each item of that layout is a row, and the Nth box of a row (spin box
or drop-down) belongs to column N. Both halves of a pair (``shared_styles.add_pair_row``) count from the first place, so
the boxes of a pair end like each other and like the boxes above and below.

Spin boxes of a column all get the widest hint among them as their minimum width (value and suffix intact), except one
that is wider than the pairs of the column have room for (a ten-digit number): it stands by itself. Drop-downs
whose own width comes near an edge end at it too; one that is much shorter on purpose ("1", "NW") stays short. A font box
always reaches the edge, because its own width is only that of the family it shows, and so does a text field that asks for
it (``shared_styles.end_with_column``).

It runs when a scope is first styled and again for scopes that are built or shown later (the pass's existing
one-shot lazy hook, which hands over everything that came in one turn of the event loop, so that a column is worked out
once and not once for each of its members); it holds no state, timer, poll or per-frame filter.
"""
from __future__ import annotations

from PySide6.QtWidgets import QAbstractSpinBox, QBoxLayout, QComboBox, QFontComboBox, QLayout, QLineEdit, QWidget

from ui.layout_reading import LayoutReading, Member
from ui.settings_unseen import is_left
from ui.tabs.shared_styles import PAIR_FIELD_WIDTH, NotedRow

_QWIDGETSIZE_MAX = 16777215
_APPLIED = "settingsSpinColumnMinimum"
#: A drop-down takes an edge when it is at least this part of the way there by itself.
NEAR = 0.7


def _is_box(widget: QWidget | None) -> bool:
    return (isinstance(widget, QAbstractSpinBox) or hasattr(type(widget), "end_with_column")
            or isinstance(widget, QLineEdit) and bool(widget.property("settingsEndsWithColumn")))


def _is_half(member: Member | None) -> bool:
    """Whether this is one half of a pair, or a row with its note: part of a row, never a form column of its own."""
    return isinstance(member, QLayout) and (bool(member.property("settingsPairHalf")) or isinstance(member, NotedRow))


def _by_place(member: Member | None, page: LayoutReading) -> list[list[QWidget]]:
    """The boxes of one row by their place in the row, in layout order (a row widget's layout, or a nested one). Either
    half of a pair counts from the first place, so its two boxes share one."""
    if isinstance(member, QWidget):
        if _is_box(member):
            return [[member]]
        member = member.layout()
    places: list[list[QWidget]] = []
    for part in page.members(member) if member is not None else ():
        below = _by_place(part, page)
        if not _is_half(part):
            places.extend(below)
            continue
        for place, boxes in enumerate(below):
            if place < len(places):
                places[place].extend(boxes)
            else:
                places.append(boxes)
    return places


def _holds_pairs(form: QLayout, page: LayoutReading) -> bool:
    """Whether one of the rows of a form column is a pair."""
    rows = [row for row in page.members(form) if isinstance(row, QLayout)]
    return any(_is_half(part) for row in rows for part in page.members(row)) or any(
        isinstance(row, NotedRow) and _holds_pairs(row, page) for row in rows)


def box_column(box: QWidget, page: LayoutReading) -> tuple[list[QWidget], bool]:
    """Every box stacked in the same form column as ``box`` (``box`` included), or just ``box``; and whether the column has
    pairs, whose first halves hold no more than ``PAIR_FIELD_WIDTH``."""
    held = box
    while (parent := held.parentWidget()) is not None:
        top = parent.layout()
        # The nearest vertical box layout above it (a pair's half is part of a row, not a column) is the form column; what
        # leads down from there is its row.
        for layout, row in reversed(page.path(top, held)) if top is not None else ():
            if isinstance(layout, QBoxLayout) and not _is_half(layout) and layout.direction() in (
                    QBoxLayout.Direction.TopToBottom, QBoxLayout.Direction.BottomToTop):
                column = next((place for place, boxes in enumerate(_by_place(row, page)) if box in boxes), None)
                if column is None:
                    return [box], False
                rows = [_by_place(other, page) for other in page.members(layout)]
                return ([member for row in rows if column < len(row) for member in row[column]],
                        _holds_pairs(layout, page))
        if parent.isWindow():
            break
        held = parent                                # no vertical layout at this level: climb to the row's host
    return [box], False


def _is_pinned(spin: QAbstractSpinBox) -> bool:
    """A box someone fixed or capped is theirs; the guard test names such boxes instead of this rule fighting them."""
    return spin.maximumWidth() < _QWIDGETSIZE_MAX or (
        spin.minimumWidth() > 0 and spin.property(_APPLIED) != spin.minimumWidth())


def _own_spin_width(spin: QAbstractSpinBox) -> int:
    if spin.property(_APPLIED) is not None:
        spin.setMinimumWidth(0)                      # the box's own hint, not the previous pass's floor
    spin.ensurePolished()
    return spin.sizeHint().width()


def _shared_edges(widths: list[int], limit: int) -> list[int]:
    """The few edges a column's boxes end at, widest first: each is the widest box that comes near no wider one. A box
    wider than ``limit`` never widens one that is not."""
    edges: list[int] = []
    for width in sorted(set(widths), reverse=True):
        near = edges and width >= NEAR * edges[-1] and (edges[-1] <= limit or width > limit)
        if not near:
            edges.append(width)
    return edges


def outermost(scopes: tuple[QWidget, ...]) -> list[QWidget]:
    """The scopes that lie in no other one."""
    known, outermost = set(scopes), []
    for scope in dict.fromkeys(scopes):
        above = scope.parentWidget()
        while above is not None and above not in known:
            above = above.parentWidget()
        if above is None:
            outermost.append(scope)
    return outermost


def equalise_columns(*scopes: QWidget) -> None:
    """End the boxes of every column under ``scopes`` at one edge, as the module says."""
    boxes: list[QWidget] = []
    for scope in outermost(scopes):
        boxes.extend([scope] if _is_box(scope) else [])
        boxes.extend(box for kind in (QAbstractSpinBox, QComboBox, QLineEdit) for box in scope.findChildren(kind)
                     if _is_box(box) and not is_left(box))
    done: set[int] = set()
    page = LayoutReading()
    for box in boxes:
        if id(box) in done:
            continue
        column, paired = box_column(box, page)
        limit = PAIR_FIELD_WIDTH if paired else _QWIDGETSIZE_MAX       # what every box of the column has room for
        done.update(id(member) for member in column)
        spins = {member: _own_spin_width(member) for member in column
                 if isinstance(member, QAbstractSpinBox) and not _is_pinned(member)}
        texts = [member for member in column if isinstance(member, QLineEdit)]
        lists = [member for member in column if isinstance(member, QComboBox)]
        for member in lists:
            member.ensurePolished()
        fonts = [member for member in lists if isinstance(member, QFontComboBox)]
        plain = {member: member.own_width() for member in lists if member not in fonts}
        # Spin boxes share one edge however short they are.
        common = max((width for width in spins.values() if width <= limit), default=0)
        spins = {member: max(width, common) for member, width in spins.items()}
        edges = _shared_edges([*plain.values(), *spins.values()], limit)

        def edge_of(width: int) -> int:
            return min(edge for edge in edges if edge >= width)

        for member, width in spins.items():
            member.setMinimumWidth(edge_of(width))
            member.setProperty(_APPLIED, edge_of(width))
        for member, width in plain.items():
            member.end_with_column(edge_of(width))
        main = min(edge_of(common) if common else next((edge for edge in edges if edge <= limit), 0), PAIR_FIELD_WIDTH)
        for member in fonts:
            member.end_with_column(main)
        for member in texts:
            member.setFixedWidth(main or PAIR_FIELD_WIDTH)
