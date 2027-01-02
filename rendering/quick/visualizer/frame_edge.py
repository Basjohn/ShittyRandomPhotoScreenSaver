"""The moment before a window's next frame, on the GUI thread: Qt's polish.

Qt polishes the items that asked for it right before it hands the scene to the render thread. By then whatever moves in
this turn has moved, several steps of a window's edge are one, and what is changed here is in that very frame: Qt asks
for no further one. Where a layout moves something later in the same polish, a request made by that is still answered in
it.
"""
from __future__ import annotations

import weakref
from typing import Any, Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QResizeEvent
from PySide6.QtQuick import QQuickItem


class FrameEdge(QQuickItem):
    """``begins`` (a bound method, held weakly) called before the next frame of ``host``'s window, once for each time it
    was asked for (``polish``). It lies in ``host`` and ends with it, draws nothing and takes no part in other frames."""

    def __init__(self, host: QQuickItem, begins: Callable[[], Any]) -> None:
        super().__init__(host)
        self._begins = weakref.WeakMethod(begins)

    def updatePolish(self) -> None:  # noqa: N802 - Qt override
        begins = self._begins()
        if begins is None:
            return
        # Windows sizes a window at once, Qt tells its scene and its hosts of it from its event queue: a frame that was
        # asked for before may come first, with everything in the window still laid out for the old size. It is told
        # here then; Qt's own word follows and changes nothing. (The hidden host's window is never shown, and its
        # scene is sized by the core.)
        window = self.window()
        size, laid_out = window.size(), window.contentItem().size().toSize()
        if size != laid_out and window.isVisible():
            QCoreApplication.sendEvent(window, QResizeEvent(size, laid_out))
            window.widthChanged.emit(size.width())
            window.heightChanged.emit(size.height())
        begins()


__all__ = ["FrameEdge"]
