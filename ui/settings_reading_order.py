"""Settings as they are read: what a field is called, and where Tab goes next.

One owner, run by the shared Settings style pass beside the columns (``ui/settings_control_columns.py``): once for what a
turn of the event loop built or showed, with no state, timer or filter of its own. No tab names a field or orders its Tab
stops by hand.

*Names.* A screen reader says a box, a list or a slider by its kind alone where the words stand beside it in a label. A
field without a name of its own is called by the words that begin its line: its label, or the switch it belongs to.

*Tab.* Qt goes through a page in the order in which its widgets were built, and a page builds the headers of all its folds
before it fills the first. Here Tab follows the layouts, line by line and each line from the left: from a fold's header
into its own body.

*What goes by what.* A page that hides or greys a control by another one says so where it wires it (``goes_by``), for the
search box (``ui/settings_search_index.py``): it leads to the switch instead, and names it.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSlider, QAbstractSpinBox, QBoxLayout, QComboBox, QGridLayout, QLabel, QLayout, QLineEdit,
    QScrollArea, QWidget,
)

from ui.layout_reading import LayoutReading, Member
from ui.widgets.bucket_tree import BucketTreeBody
from ui.widgets.continuous_border import BucketToggle

_FIELDS = (QAbstractSpinBox, QComboBox, QAbstractSlider, QLineEdit)
_CALLED = "settingsCalledByItsLine"


def _lines(layout: QLayout, page: LayoutReading) -> Iterator[list[Member | None]]:
    """What stands in ``layout``, line by line."""
    members = page.members(layout)
    if isinstance(layout, QGridLayout):
        rows: dict[int, list[tuple[int, Member | None]]] = {}
        for index, member in enumerate(members):
            row, column = layout.getItemPosition(index)[:2]
            rows.setdefault(row, []).append((column, member))
        yield from ([member for _column, member in sorted(rows[row], key=lambda at: at[0])] for row in sorted(rows))
    elif isinstance(layout, QBoxLayout) and layout.direction() == QBoxLayout.Direction.LeftToRight:
        yield members
    else:
        yield from ([member] for member in members)


def _said_by(label: QLabel) -> str:
    text = label.text().strip()
    return "" if "<" in text else text


def _read(layout: QLayout, words: str, stops: list[QWidget], page: LayoutReading, *,
          pointer_only: bool = False) -> tuple[str, bool]:
    """Add the Tab stops of ``layout`` to ``stops`` (``pointer_only``: and the buttons Tab passes by) and call its fields by
    their words. The words that hold after it, and whether something has them already."""
    taken = False
    for number, line in enumerate(_lines(layout, page)):
        if number and (taken or not words.endswith(":")):       # a label on a line of its own speaks for the next one
            words, taken = "", False
        for member in line:
            widget, inner = (member, None) if isinstance(member, QWidget) else (None, member)
            if isinstance(widget, QScrollArea):
                widget = widget.widget()
            if isinstance(widget, QLabel):
                said = _said_by(widget)
                if said.endswith(":") or not words:             # what follows a field without a colon is its value
                    words, taken = said, False
            elif widget is not None and (widget.focusPolicy() & Qt.FocusPolicy.TabFocus or isinstance(widget, _FIELDS)
                                         or pointer_only and isinstance(widget, QAbstractButton)):
                stops.append(widget)
                if isinstance(widget, QAbstractButton) and (said := widget.text().strip()):
                    words = words or said
                elif words and (not widget.accessibleName() or widget.property(_CALLED)):
                    widget.setAccessibleName(words.rstrip(":"))
                    widget.setProperty(_CALLED, True)
                taken = True
            else:
                inner = inner if widget is None else widget.layout()
                if inner is not None:
                    words, below = _read(inner, words, stops, page, pointer_only=pointer_only)
                    taken = taken or below
    return words, taken


def _start_of(scope: QWidget) -> tuple[QWidget | None, QWidget]:
    """Where the reading of ``scope`` begins: the outermost fold it lies in, with that fold's header; else ``scope``, or
    what holds it where it is a field itself."""
    fold, above = None, scope
    while above is not None and not above.isWindow():
        if isinstance(above, BucketTreeBody):
            fold = above
        above = above.parentWidget()
    if fold is None:
        parent = scope.parentWidget()
        return None, parent if scope.layout() is None and parent is not None else scope
    return fold_header(fold), fold


def fold_header(body: BucketTreeBody) -> BucketToggle | None:
    """The header that opens and closes ``body``."""
    beside = body.parentWidget().findChildren(BucketToggle, options=Qt.FindChildOption.FindDirectChildrenOnly)
    return next((header for header in beside if getattr(header, "_srpss_bucket_body", None) is body), None)


def stops_of(scope: QWidget) -> list[QWidget]:
    """Every control of ``scope`` in the order it is read, in sight or not, its fields called by their lines."""
    stops: list[QWidget] = []
    if (layout := scope.layout()) is not None:
        _read(layout, "", stops, LayoutReading(), pointer_only=True)
    return stops


def goes_by(controls: QWidget | Iterable[QWidget], switch: QWidget, *accepted: object) -> None:
    """Say that each of ``controls`` (or what holds it) is hidden or greyed unless ``switch`` is on, or says one of
    ``accepted``. It only tells; the page does the hiding."""
    for control in (controls,) if isinstance(controls, QWidget) else controls:
        control._settings_goes_by = (switch, accepted or (True,))


def governor_of(control: QWidget) -> tuple[QWidget, tuple[object, ...]] | None:
    """What ``control`` goes by, and what that has to say (``goes_by``)."""
    return getattr(control, "_settings_goes_by", None)


def follow_the_page(scopes: list[QWidget]) -> None:
    """Call the fields under ``scopes`` by their lines and let Tab follow the page, as the module says."""
    page = LayoutReading()
    for header, start in dict.fromkeys(_start_of(scope) for scope in scopes):
        if (layout := start.layout()) is None:
            continue
        stops = [] if header is None else [header]
        _read(layout, "", stops, page)
        for before, after in zip(stops, stops[1:]):
            QWidget.setTabOrder(before, after)
