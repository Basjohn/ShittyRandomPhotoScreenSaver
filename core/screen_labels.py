"""What a ``QScreen``'s monitor is called: serial, manufacturer, model and name, for every identity and label taken from a
screen.

Qt gives a screen its labels when it creates it and never again. On Windows it finds an existing screen by its display
device (``\\\\.\\DISPLAY1``), and a monitor that leaves and comes back, as a TV does at a wake, can come back with the
other monitor's device: Qt then moves the old screen to the TV's place and keeps calling it by the other's name (R-300,
Qt 6.12 ``QWindowsScreen::handleChanges``). Saved layouts, widget routes and "is that display back?" all bind to these
labels, so the wrong ones lose them.

``follow_screens`` remembers the labels of each physical monitor when Qt reads them afresh (a screen's creation), and at
each screen edge gives a screen whose monitor changed the labels of the monitor it now shows. Nothing runs between
edges, and where Qt is right nothing is kept. On other platforms, and before it follows, Qt's own labels stand.
"""
from __future__ import annotations

import sys
from typing import Any, Callable, NamedTuple

from core.logging.logger import get_logger

logger = get_logger(__name__)


class ScreenLabels(NamedTuple):
    serial: str = ""
    manufacturer: str = ""
    model: str = ""
    name: str = ""


def _qt_labels(screen: Any) -> ScreenLabels:
    values = []
    for getter in ("serialNumber", "manufacturer", "model", "name"):
        try:
            values.append(str(getattr(screen, getter)() or ""))
        except Exception:
            values.append("")
    return ScreenLabels(*values)


def _key(screen: Any) -> int:
    """The C++ screen: PySide may hand out more than one wrapper for it."""
    from shiboken6 import getCppPointer

    return int(getCppPointer(screen)[0])


class ScreenLabelFollower:
    """``monitor_of(screen)`` names the physical monitor a screen shows on now, or None when it cannot say."""

    def __init__(self, app: Any, monitor_of: Callable[[Any], str | None], *, key: Callable[[Any], int] = _key) -> None:
        self._app = app
        self._monitor_of = monitor_of
        self._key = key
        self._created: set[int] = set()                     # screens whose own labels were read at their creation
        self._of_monitor: dict[str, ScreenLabels] = {}      # each physical monitor's labels, as Qt first read them
        self._moved: dict[int, ScreenLabels] = {}           # screens Qt still calls by another monitor's
        app.screenAdded.connect(self._on_added)
        app.screenRemoved.connect(self._on_removed)
        for screen in app.screens():
            self._on_added(screen)

    def labels(self, screen: Any) -> ScreenLabels | None:
        return self._moved.get(self._key(screen)) if self._moved else None

    def _on_added(self, screen: Any) -> None:
        try:
            screen.geometryChanged.connect(self.refresh)
            key = self._key(screen)
            self._created.add(key)
            self._moved.pop(key, None)
            monitor = self._monitor_of(screen)
            if monitor is not None:
                self._of_monitor[monitor] = _qt_labels(screen)
        except Exception:
            logger.exception("[SCREENS] A new screen's labels could not be read")
        self.refresh()

    def _on_removed(self, screen: Any) -> None:
        """Its labels stay for whoever still asks who left; another screen may get its address, and is then new."""
        self._created.discard(self._key(screen))

    def refresh(self, *_geometry: Any) -> None:
        """A screen edge: which monitor each screen shows on now."""
        try:
            for screen in self._app.screens():
                key = self._key(screen)
                if key not in self._created:
                    continue                                # its own added edge reads it
                monitor = self._monitor_of(screen)
                known = None if monitor is None else self._of_monitor.get(monitor)
                if known is None:
                    continue
                own = _qt_labels(screen)
                if known == own:
                    self._moved.pop(key, None)
                elif self._moved.get(key) != known:
                    self._moved[key] = known
                    logger.info("[SCREENS] Qt still calls this screen %s; Windows moved it to %s", own.name, known.name)
        except Exception:
            logger.exception("[SCREENS] The screens' monitors could not be read")


_follower: ScreenLabelFollower | None = None


def follow_screens(app: Any) -> None:
    """Once, as soon as the application exists: before any listener that asks at a screen edge. Windows only."""
    global _follower
    if sys.platform != "win32" or _follower is not None:
        return
    from core.windows.monitor_device import monitor_device

    _follower = ScreenLabelFollower(app, monitor_device)


def screen_labels(screen: Any) -> ScreenLabels:
    """The labels of the monitor ``screen`` shows on now; "" for what it does not report."""
    moved = None if _follower is None else _follower.labels(screen)
    return moved if moved is not None else _qt_labels(screen)


__all__ = ["ScreenLabelFollower", "ScreenLabels", "follow_screens", "screen_labels"]
