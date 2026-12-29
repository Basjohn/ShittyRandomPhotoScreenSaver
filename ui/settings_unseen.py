"""A page of Settings that is not on the screen takes a theme just before it is next shown
(``Docs/Architecture/Settings_Theme_Architecture.md``, "A page nobody sees waits").

A theme change restyles every widget it reaches, and nine tenths of a Settings window whose pages were opened are hidden:
the other tabs, and the other pages of a tab. A page says that it is one (:func:`waits_unseen`, :func:`show_page`); from
then on a change leaves it while it is hidden and marks it. Whoever shows it brings it up to date first, so it is laid out
and painted in the theme that is active then, and a second change meanwhile costs nothing. While nobody touches the PC the
window brings its left pages up to date by itself, one at a time (:func:`catch_up_soon`).

Whoever restyles at a theme change takes its widgets from :func:`seen_widgets` or asks :func:`is_left`, and says with
:func:`restyle_when_shown` how one page is restyled later. This module subscribes to the theme first, because they import it
before they subscribe themselves.
"""
from __future__ import annotations

import weakref
from collections.abc import Callable, Iterator

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from core.user_activity import system_idle_seconds
from ui.settings_theme_runtime import subscribe_settings_theme

_PAGES: "weakref.WeakSet[QWidget]" = weakref.WeakSet()
_LEFT: "weakref.WeakSet[QWidget]" = weakref.WeakSet()
_RESTYLERS: list[Callable[[QWidget], None]] = []
#: How long after a change or a new page the first left page is taken up, how long the PC must have been left alone by then,
#: and the pause between two pages, in which a click is heard.
_BEGIN_MS, _ALONE_S, _BETWEEN_MS = 1000, 0.5, 24


class _ShownAnyhow(QObject):
    """A page that is shown past :func:`bring_up_to_date` (by whoever does not know that it is one) is in the active theme
    all the same; only its first layout may have been the older theme's."""

    def eventFilter(self, page, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Show:
            bring_up_to_date(page)
        return False


def waits_unseen(page: QWidget) -> None:
    """``page`` is shown and hidden as a whole: hidden, it takes a theme later."""
    if page not in _PAGES:
        _PAGES.add(page)
        page.installEventFilter(_ShownAnyhow(page))


def show_page(page: QWidget, shown: bool) -> None:
    """Show or hide one of the pages that stand in one place."""
    waits_unseen(page)
    if shown:
        bring_up_to_date(page)
    page.setVisible(shown)


def restyle_when_shown(restyle: Callable[[QWidget], None]) -> None:
    """``restyle(page)`` gives a page that was left the active theme: ``page`` and what :func:`seen_widgets` has under it.
    They are called in the order in which they were given."""
    _RESTYLERS.append(restyle)


def is_left(widget: QWidget | None) -> bool:
    """Whether ``widget`` lies in a page that takes the theme later."""
    if not _LEFT:
        return False
    while widget is not None:
        if widget in _LEFT:
            return True
        widget = widget.parentWidget()
    return False


def seen_widgets(scope: QWidget) -> list[QWidget]:
    """``scope`` and every widget under it, without the pages that were left."""
    if any(isValid(page) and scope.isAncestorOf(page) for page in tuple(_LEFT)):
        return list(_walk(scope))
    return [scope, *scope.findChildren(QWidget)]


def _walk(widget: QWidget) -> Iterator[QWidget]:
    yield widget
    for child in widget.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
        if child not in _LEFT:
            yield from _walk(child)


def bring_up_to_date(page: QWidget) -> None:
    """``page`` is about to be shown: give it the active theme if a change left it. The hidden pages in it go on waiting."""
    if page not in _LEFT:
        return
    _LEFT.discard(page)
    if is_left(page):                       # it lies in one that is left itself, and comes with that
        return
    for restyle in _RESTYLERS:
        restyle(page)


def _next_left(window: QWidget) -> QWidget | None:
    return next((page for page in tuple(_LEFT)
                 if isValid(page) and window.isAncestorOf(page) and not is_left(page.parentWidget())), None)


def catch_up_soon(dialog) -> None:
    """After a theme change or a new page: bring the left pages of ``dialog`` up to date, one a turn. It ends at the user's
    first move, and where the platform cannot say that they rest; the next change or page begins it anew."""
    if not dialog.isVisible() or _next_left(dialog) is None:
        return
    turn = dialog._catch_up_turn = getattr(dialog, "_catch_up_turn", 0) + 1

    def step() -> None:
        if not isValid(dialog) or dialog._closing or turn != dialog._catch_up_turn:
            return
        alone = system_idle_seconds()
        if alone is None or alone < _ALONE_S or (page := _next_left(dialog)) is None:
            return
        bring_up_to_date(page)
        dialog._schedule_runtime_single_shot(_BETWEEN_MS, step)

    dialog._schedule_runtime_single_shot(_BEGIN_MS, step)


def _theme_changes(_theme) -> None:
    for page in tuple(_PAGES):
        # One that was taken out of its window is hidden too (the Theme Studio's preview does that).
        if isValid(page) and page.isHidden():
            _LEFT.add(page)


_THEME_UNSUBSCRIBE = subscribe_settings_theme(_theme_changes)


__all__ = ["bring_up_to_date", "catch_up_soon", "is_left", "restyle_when_shown", "seen_widgets", "show_page", "waits_unseen"]
