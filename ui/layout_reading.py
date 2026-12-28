"""What stands in a layout and where, asked of the widgets, never of the layout's items.

``QLayout.itemAt`` gives a Python object for a Qt item, and PySide keeps it for as long as the layout lives. When its
widget goes, Qt frees the item and the object stays behind, still counted as good. Sooner or later Qt puts a new widget at
that address and PySide hands out the old object in its place: ``widget.layout()`` is then a call into nothing, and the
process dies (Settings, 28 Dec 2026: three times in the tests). ``QLayout.indexOf`` makes no such object and costs less.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLayout, QWidget

Member = QWidget | QLayout


def holder_of(top: QLayout, widget: QWidget) -> QLayout | None:
    """The layout in ``top``, or ``top`` itself, that holds ``widget`` directly."""
    return next((layout for layout in (top, *top.findChildren(QLayout)) if layout.indexOf(widget) >= 0), None)


class LayoutReading:
    """The layouts of some widgets as they stand now, those of one widget read together and once. For one pass: it does
    not hear of a change."""

    def __init__(self) -> None:
        self._members: dict[QWidget, dict[QLayout, list[Member | None]]] = {}

    def members(self, layout: QLayout) -> list[Member | None]:
        """What stands at each place of ``layout``: a widget, a layout, or None for mere room."""
        host = layout.parentWidget()
        if host is None:
            return self._read(None, layout).get(layout, [])
        if host not in self._members:
            self._members[host] = self._read(host, host.layout() or layout)
        return self._members[host].get(layout, [])

    def path(self, top: QLayout, widget: QWidget) -> list[tuple[QLayout, Member]]:
        """The layouts from ``top`` down to the one that holds ``widget``, each with what in it leads there; nothing where
        ``widget`` stands in no layout."""
        layout, member, path = holder_of(top, widget), widget, []
        while layout is not None:
            path.insert(0, (layout, member))
            if layout is top:
                return path
            layout, member = layout.parent(), layout
        return []

    @staticmethod
    def _read(host: QWidget | None, top: QLayout) -> dict[QLayout, list[Member | None]]:
        layouts = [top, *top.findChildren(QLayout)]
        members: dict[QLayout, list[Member | None]] = {layout: [None] * layout.count() for layout in layouts}
        for inner in layouts[1:]:
            above = inner.parent()
            members[above][above.indexOf(inner)] = inner
        widgets = [] if host is None else host.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
        # Widgets come in the order they were made, which is mostly that of the layouts: the search goes on from the last.
        at, many = 0, len(layouts)
        for widget in widgets:
            for step in range(many):
                layout = layouts[(at + step) % many]
                if (index := layout.indexOf(widget)) >= 0:
                    members[layout][index] = widget
                    at = (at + step) % many
                    break
        return members


__all__ = ["LayoutReading", "Member", "holder_of"]
