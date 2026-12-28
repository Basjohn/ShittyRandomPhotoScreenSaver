"""What the pointer shows over a card's parts, read off the loaded scene: no window, no pointer."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt


def assert_clickable_parts_show_the_hand(root) -> None:
    """Every part of the card that takes a tap and knows the pointer is over it shows the pointing hand."""
    without, found, stack = [], 0, [root]
    while stack:
        item = stack.pop()
        stack.extend(item.childItems())
        handlers = {child.metaObject().className().split("_QML")[0]: child for child in item.children()
                    if isinstance(child, QObject)}
        hover = handlers.get("QQuickHoverHandler")
        if hover is None or "QQuickTapHandler" not in handlers:
            continue
        found += 1
        if hover.property("cursorShape") != Qt.CursorShape.PointingHandCursor:
            without.append(item.objectName() or str(item))
    assert found, "the card has no part to click"
    assert not without, without
