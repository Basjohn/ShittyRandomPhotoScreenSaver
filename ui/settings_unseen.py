"""What of Settings is not on the screen takes a theme when it is next shown (``Docs/Architecture/Settings_Theme_Architecture.md``,
"What nobody sees waits").

A theme change restyles every widget it reaches, and nine tenths of a Settings window whose pages were opened are hidden:
the other tabs, the other pages of a tab, closed folds. So whatever is hidden in a followed window is left at a change and
marked, topmost widget by topmost widget. Its show restyles it for the theme that is active then, in the show itself, before
it can be painted: nobody sees the old theme, and a second change meanwhile costs nothing. A window of its own (a drop-down's
list) is never left alone, since its size is worked out before it shows; it waits with what holds it.

Whoever restyles at a theme change takes its widgets from :func:`seen_widgets` or asks :func:`is_left`, and says with
:func:`restyle_when_shown` how one part is restyled later. This module subscribes to the theme first, because they import it
before they subscribe themselves.
"""
from __future__ import annotations

import weakref
from collections.abc import Callable, Iterator

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from ui.settings_theme_runtime import subscribe_settings_theme

_WINDOWS: "weakref.WeakSet[QWidget]" = weakref.WeakSet()
_LEFT: "weakref.WeakKeyDictionary[QWidget, _Waiting]" = weakref.WeakKeyDictionary()
_RESTYLERS: list[Callable[[QWidget], None]] = []


class _Waiting(QObject):
    """Sits on a left widget until it is shown."""

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Show and watched in _LEFT:
            _take_the_theme(watched)
        return False


def follow_window(window: QWidget) -> None:
    """From now on a theme change leaves what is hidden in ``window``."""
    _WINDOWS.add(window)


def restyle_when_shown(restyle: Callable[[QWidget], None]) -> None:
    """``restyle(part)`` gives a part that was left the active theme: ``part`` and what :func:`seen_widgets` has under it.
    They are called in the order in which they were given."""
    _RESTYLERS.append(restyle)


def leave(part: QWidget) -> None:
    """``part`` is hidden, or was taken out of its window: a theme change costs nothing for it until it is shown."""
    if part not in _LEFT:
        waiting = _LEFT[part] = _Waiting(part)
        part.installEventFilter(waiting)


def is_left(widget: QWidget) -> bool:
    """Whether ``widget`` lies in a part that takes the theme later."""
    if not _LEFT:
        return False
    while widget is not None:
        if widget in _LEFT:
            return True
        widget = widget.parentWidget()
    return False


def seen_widgets(scope: QWidget) -> list[QWidget]:
    """``scope`` and every widget under it, without the parts that were left."""
    if any(isValid(part) and scope.isAncestorOf(part) for part in tuple(_LEFT)):
        return list(_walk(scope))
    return [scope, *scope.findChildren(QWidget)]


def _children(widget: QWidget) -> list[QWidget]:
    return widget.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)


def _walk(widget: QWidget) -> Iterator[QWidget]:
    yield widget
    for child in _children(widget):
        if child not in _LEFT:
            yield from _walk(child)


def _leave_what_is_hidden(widget: QWidget) -> None:
    for child in _children(widget):
        if child.property("settingsShadowInternal"):
            continue
        # Only what somebody hid: in a window that was never shown everything is hidden, and nothing is left there.
        if child.isHidden() and child.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide) and not child.isWindow():
            leave(child)
        else:
            _leave_what_is_hidden(child)


def _take_the_theme(part: QWidget) -> None:
    for left in tuple(_LEFT):
        if left is part or isValid(left) and part.isAncestorOf(left):
            waiting = _LEFT.pop(left)
            left.removeEventFilter(waiting)
            waiting.deleteLater()
    _leave_what_is_hidden(part)
    for restyle in _RESTYLERS:
        restyle(part)


def _theme_changes(_theme) -> None:
    for window in tuple(_WINDOWS):
        if isValid(window):
            _leave_what_is_hidden(window)


_THEME_UNSUBSCRIBE = subscribe_settings_theme(_theme_changes)


__all__ = ["follow_window", "is_left", "leave", "restyle_when_shown", "seen_widgets"]
