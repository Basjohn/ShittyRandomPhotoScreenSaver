"""How a Qt Quick window of ours comes up and how it ends: the Studio's and the player's.

**It comes up once and whole.** ``FirstShow`` shows it cloaked and without activation, where Windows can cloak one
(``core/windows/dwm_cloak.py``): it is laid out and drawn as usual and nobody sees it. Asked to reveal it, it waits for the
second frame swapped after that, because the first may be one from before, and then it stands there with its picture,
raised and active. Where nothing can be cloaked it is shown as any window is, and a reveal has nothing to wait for.

**It ends from the event loop** (``end_window``). Never ``window.hide()`` or ``close()`` from Python: PySide holds the GIL
through that call, and Qt's threaded render loop waits inside it for the render thread, which must run Python to let go of
what it drew: a deadlock that froze the app. A window that ends before it was revealed ends cloaked, and is never seen.
"""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QMetaObject, Qt
from PySide6.QtQuick import QQuickWindow

from core.logging.logger import get_logger

logger = get_logger(__name__)


class FirstShow:
    """One window's first show. ``on_screen()``: it stands there now, at once where nothing was cloaked. ``refused()``:
    Windows does not let it be seen, so its owner has to end it; an invisible window is never left behind."""

    #: Swapped frames between the request and the picture: the first may be one that was asked for before it.
    AFTER_SWAPS = 2

    def __init__(self, window: QQuickWindow, *, on_screen: Callable[[], None], refused: Callable[[], None]) -> None:
        self._window = window
        self._on_screen = on_screen
        self._refused = refused
        self.cloaked = False
        self._swaps = 0

    @property
    def pending(self) -> bool:
        """A reveal was asked for and its frames are still to come."""
        return self._swaps > 0

    def cloak(self, *, own_motion: bool = False) -> bool:
        """Before ``window.show()``. ``own_motion``: a movement of ours opens it, so Windows' own is switched off."""
        from core import platform_paths

        if not platform_paths.IS_WINDOWS:
            return False
        from core.windows.dwm_cloak import disable_transitions, set_cloaked

        window = self._window
        handle = int(window.winId())
        if own_motion and not disable_transitions(handle):
            logger.info("[WINDOW] Windows' show transition could not be turned off for %s", window.title())
        self.cloaked = set_cloaked(handle, True)
        # Qt reads this property at the show: whoever is active stays so until the reveal.
        window.setProperty("_q_showWithoutActivating", self.cloaked)
        if not self.cloaked:
            logger.info("[WINDOW] %s could not be cloaked: it is shown at its first frame", window.title())
        return self.cloaked

    def reveal(self, *, now: bool = False) -> None:
        """``now``: without waiting for a frame, for one whose frames do not come (late, never invisible)."""
        if not self.cloaked:
            self._on_screen()
        elif now:
            self._uncloak()
        else:
            self._swaps = self._swaps or self.AFTER_SWAPS
            self._window.update()

    def swapped(self) -> None:
        """A frame of the window was swapped (``frameSwapped``, queued to the GUI thread)."""
        if self._swaps <= 0:
            return
        self._swaps -= 1
        if self._swaps == 0:
            self._uncloak()
        else:
            self._window.update()

    def give_up(self) -> None:
        """The window ends: a reveal that waits is not made any more."""
        self._swaps = 0

    def _uncloak(self) -> None:
        from core.windows.dwm_cloak import set_cloaked

        self._swaps = 0
        window = self._window
        if not set_cloaked(int(window.winId()), False):
            logger.warning("[WINDOW] DWM refused to uncloak %s", window.title())
            self._refused()
            return
        self.cloaked = False
        window.setProperty("_q_showWithoutActivating", False)
        window.raise_()
        window.requestActivate()
        self._on_screen()


def end_window(window: QQuickWindow, shell: Any) -> None:
    """Hide and destroy ``window`` and the ``shell`` in it (``ui.quick_shell.QuickShellHost``) from the event loop, which
    runs both in C++ with the GIL given up; the shell's engine goes after the window whose items its bindings are."""
    shell.retire()
    QMetaObject.invokeMethod(window, "hide", Qt.ConnectionType.QueuedConnection)
    window.deleteLater()
    shell.release_engine()


__all__ = ["FirstShow", "end_window"]
