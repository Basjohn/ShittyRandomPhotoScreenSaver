"""The frame of a window with a title bar of our own over Windows' real styles (``native/core/src/window_frame.h``).

The hook is the core's and calls no Python. What it cannot know is said here: which item is the maximise button, and
whether the edges size the window. Every call after the window's end does nothing and says so.
"""
from __future__ import annotations

from types import ModuleType
from typing import Any


class WindowFrame:
    """One window's frame. GUI thread only."""

    def __init__(self, module: ModuleType, handle: int) -> None:
        self._module, self._handle = module, int(handle)

    def set_maximise_button(self, item: Any | None) -> bool:
        """``item``: a Quick item in the window with the properties ``over`` and ``held`` and the signal ``clicked``.
        Over it Windows offers its snap choices and sends the pointer to nobody else, so the frame tells the item."""
        import shiboken6

        return bool(self._module.window_frame_button(self._handle, 0 if item is None else shiboken6.getCppPointer(item)[0]))

    def set_sizable(self, sizable: bool) -> bool:
        return bool(self._module.window_frame_sizable(self._handle, bool(sizable)))

    def detach(self) -> bool:
        """Windows answers for itself again. False when the window was gone before."""
        return bool(self._module.window_frame_detach(self._handle))


__all__ = ["WindowFrame"]
