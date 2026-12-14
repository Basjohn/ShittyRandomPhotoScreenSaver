"""The screen a Settings-side widget or window is on, found without taking the screen's Python wrapper (R-278).

PySide gives the ``QScreen`` wrapper that ``QWidget.screen()`` or ``QWindow.screen()`` returns to the object it was
called on (its return-value parent heuristic), and every Python reference to one screen shares that one wrapper, even
one taken earlier from ``QGuiApplication.screens()``. When that object is deleted, the wrapper dies with it: every
other holder then raises "already deleted". Since the Settings exit renews in place (7 Dec), the display windows (their
bound screen) and the display manager (its monitor list) outlive Settings, its popups and the Studio, so a ``.screen()``
call on any of those short-lived owners would kill the long-lived holders' screens at its close.

Settings, its popups and the Studio therefore never call ``.screen()``: they find the screen by geometry in the
application's own list, which parents nothing. A retired generation's display windows are deleted after the next
generation has bound the same wrapper (14 Dec), so the display windows' callers read the window's ``bound_screen``
instead; ``tests/test_lifecycle_hygiene_guards.py`` keeps ``.screen()`` out of every product folder.
"""
from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QScreen


def screen_for_rect(rect: QRect) -> QScreen | None:
    """The screen holding the largest part of ``rect`` (global coordinates), then the one holding its centre; the
    primary screen when none overlaps it, ``None`` when there is no screen."""
    screens = QGuiApplication.screens()
    if not screens:
        return None

    def overlap(screen: QScreen) -> tuple[int, int]:
        shared = rect.intersected(screen.geometry())
        return (max(0, shared.width()) * max(0, shared.height()), int(screen.geometry().contains(rect.center())))

    best = max(screens, key=overlap)
    if overlap(best) == (0, 0):
        return QGuiApplication.primaryScreen() or best
    return best


def widget_screen(widget) -> QScreen | None:
    """The screen of ``widget``'s top-level window (a dialog, a popup's container), by its frame geometry."""
    return screen_for_rect(widget.window().frameGeometry())


def window_screen(window) -> QScreen | None:
    """The screen of a ``QWindow`` (the Studio's), by its frame geometry."""
    return screen_for_rect(window.frameGeometry())
