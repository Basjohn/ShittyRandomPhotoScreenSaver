"""The input an application-modal dialog keeps from every other window (``settings_session``: ``dialog.setModal(True)``),
kept from the displays while no dialog holds them: during PAUSED's fade in at the open and the exit's fade-out."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from PySide6.QtCore import QEvent, QObject

_HELD_INPUT = frozenset({
    QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride,
    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
    QEvent.Type.MouseMove, QEvent.Type.Wheel, QEvent.Type.ContextMenu, QEvent.Type.NativeGesture,
    QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd, QEvent.Type.TouchCancel,
    QEvent.Type.TabletPress, QEvent.Type.TabletMove, QEvent.Type.TabletRelease,
})


class SettingsInputHold(QObject):
    """Holds every display window's input while it lives. Without it an Escape or a click (and, in the saver, any mouse
    move) would exit the runtime or act under the opening session. On the windows alive at its start; released before the
    manager forgets it."""

    def __init__(self, windows: Iterable[Any]) -> None:
        super().__init__()
        self.held = 0
        self._windows = list(windows)
        for window in self._windows:
            window.installEventFilter(self)

    def eventFilter(self, _watched, event) -> bool:  # noqa: N802 (Qt override)
        if event.type() in _HELD_INPUT:
            self.held += 1
            return True
        return False

    def release(self) -> None:
        import shiboken6

        windows, self._windows = self._windows, []
        for window in windows:
            if shiboken6.isValid(window):
                window.removeEventFilter(self)


__all__ = ["SettingsInputHold"]
