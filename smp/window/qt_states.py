"""The states of the player's window where Qt and the window manager keep them: Linux. The same questions and the same
orders as on Windows (``windows_states.py``), so the window itself knows no system.

There the window has no frame of its own either (GNOME gives no decorations on Wayland, and the look is one everywhere):
the bar asks the window manager to move it, the edges to size it. Every change of state goes through Qt's own slots from
the event loop, never by a direct call, which would hold Python's lock while the window waits for the render thread. Full
screen is the window manager's: what Windows does with a window that covers its monitor exactly is Windows' alone.
"""
from __future__ import annotations

from PySide6.QtCore import QMetaObject, QObject, QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

from smp.window.place import FULL_SCREEN, MAXIMISED, MINIMISED, NORMAL, Ground, Rect


def _rect(rect: QRect) -> Rect:
    return rect.x(), rect.y(), rect.x() + rect.width(), rect.y() + rect.height()


class QtStates:
    def __init__(self, window: QQuickWindow) -> None:
        self._window = window
        self._normal = _rect(window.geometry())                 # where it stood when it was last in no other state
        self._before = NORMAL                                   # the state it was in before full screen
        self._beneath_it = NORMAL                               # and before the taskbar: Qt then says minimised alone

    def set_maximise_button(self, _button: QObject | None) -> None:
        """The button hears the pointer itself."""

    def minimised(self) -> bool:
        return bool(self._window.windowStates() & Qt.WindowState.WindowMinimized)

    def state(self) -> str:
        return MINIMISED if self.minimised() else self._beneath()

    def _beneath(self) -> str:
        states = self._window.windowStates()
        if states & Qt.WindowState.WindowMinimized:
            return self._beneath_it
        if states & Qt.WindowState.WindowFullScreen:
            return FULL_SCREEN
        return MAXIMISED if states & Qt.WindowState.WindowMaximized else NORMAL

    def standing(self) -> tuple[Rect, str, Rect]:
        self.settle()
        return self._normal, self._beneath(), _rect(self._window.geometry())

    def grounds(self) -> list[Ground]:
        from rendering.custom_layout_contract import get_screen_signature

        return [Ground(get_screen_signature(screen), _rect(screen.geometry()), _rect(screen.availableGeometry()), 1.0)
                for screen in QGuiApplication.screens()]

    def hold_minimum(self, size: tuple[int, int]) -> None:
        """A window manager does not hold a maximised window to it."""
        self._window.setMinimumSize(QSize(*size))

    def _ask(self, slot: str) -> None:
        QMetaObject.invokeMethod(self._window, slot, Qt.ConnectionType.QueuedConnection)

    def before_the_show(self, rect: Rect, state: str) -> None:
        """Nothing is cloaked here: it is shown in its state."""
        self._sit(rect)
        self._window.setWindowStates({NORMAL: Qt.WindowState.WindowNoState, MAXIMISED: Qt.WindowState.WindowMaximized,
                                      FULL_SCREEN: Qt.WindowState.WindowFullScreen}[state])

    def shown(self, rect: Rect, state: str) -> None:
        """It came up as it was told to."""

    def stand(self, rect: Rect, state: str) -> None:
        self._sit(rect)
        self._ask({NORMAL: "showNormal", MAXIMISED: "showMaximized", FULL_SCREEN: "showFullScreen"}[state])

    def _sit(self, rect: Rect) -> None:
        self._normal = rect
        self._window.setGeometry(QRect(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]))

    def minimise(self) -> None:
        self._ask("showMinimized")

    def toggle_maximised(self) -> None:
        self._ask("showNormal" if self._beneath() == MAXIMISED else "showMaximized")

    def toggle_full_screen(self) -> None:
        if self.state() == FULL_SCREEN:
            self._ask("showMaximized" if self._before == MAXIMISED else "showNormal")
        else:
            self._before = self._beneath()
            self._ask("showFullScreen")

    def come_forward(self) -> None:
        if self.minimised():
            self._ask({NORMAL: "showNormal", MAXIMISED: "showMaximized", FULL_SCREEN: "showFullScreen"}[self._beneath()])
        self._ask("raise")
        self._window.requestActivate()

    def settle(self) -> None:
        self._beneath_it = self._beneath()
        if self.state() == NORMAL:
            self._normal = _rect(self._window.geometry())

    def dress(self, _state: str) -> None:
        """The corners are the picture's own."""


__all__ = ["QtStates"]
