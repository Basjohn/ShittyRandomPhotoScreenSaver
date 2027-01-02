"""What state the player's window is in on Windows, and how it comes into another. Windows is asked each time and nothing is
remembered in its place: the window is moved, snapped, maximised and minimised by Windows' own ways as well as by ours.

**Full screen is the one state Windows does not know.** The window is then an ordinary one that stands on the displays' own
rectangle (``compat_native_rect``), never on the monitor exactly, which Windows would answer with black flashes (R-63); it
keeps its styles for the way back. So it is in full screen as long as it stands there, and ``settle`` finds out why it does
not any more: its monitor is another one now (unplugged, another resolution or scale, Win+Shift and an arrow), and it
covers that one; or the listener took it out by a way of Windows' own, and it is what Windows made of it.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QSize
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

from smp.window import top_level
from smp.window.place import FULL_SCREEN, MAXIMISED, MINIMISED, NORMAL, Ground, Rect
from smp.window.top_level import Placement


class WindowsStates:
    def __init__(self, window: QQuickWindow, core: Any, *, grip: float, corner: float) -> None:
        """Before the first show: the window has its real styles and its frame from here on."""
        self._window = window
        self._hwnd = int(window.winId())
        self._frame = core.window_frame(window, grip=grip, corner=corner)
        top_level.give_real_styles(self._hwnd)
        self._covers: Rect | None = None                        # where it stands in full screen
        self._covered: tuple[Rect, float] | None = None         # the monitor that is, and the scale it was reckoned with
        self._back: Placement | None = None                     # where it comes back to
        self._minimum = (0, 0)

    def set_maximise_button(self, button: QObject | None) -> None:
        self._frame.set_maximise_button(button)

    # ------------------------------------------------------------------------------------------------- asked

    def minimised(self) -> bool:
        return top_level.is_minimised(self._hwnd)

    def state(self) -> str:
        if self.minimised():
            return MINIMISED
        if top_level.is_maximised(self._hwnd):
            return MAXIMISED
        return FULL_SCREEN if self._covers and top_level.window_rect(self._hwnd) == self._covers else NORMAL

    def standing(self) -> tuple[Rect, str, Rect]:
        """Its rectangle when it is neither maximised nor in full screen, the state it is in or comes back to from the
        taskbar, and a rectangle on the monitor it is seen on."""
        state, here = self.state(), top_level.placement(self._hwnd)
        if state == FULL_SCREEN or (state == MINIMISED and self._covers and here.normal == self._covers):
            return self._back.normal, FULL_SCREEN, self._covers
        if here.maximised:
            return here.normal, MAXIMISED, here.normal if state == MINIMISED else top_level.window_rect(self._hwnd)
        rect = here.normal if state == MINIMISED else top_level.window_rect(self._hwnd)
        return rect, NORMAL, rect

    def grounds(self) -> list[Ground]:
        from rendering.custom_layout_contract import get_screen_signature

        found = []
        for screen in QGuiApplication.screens():
            corner = screen.geometry().topLeft()                # Qt leaves a monitor's corner in Windows' own pixels
            monitor = top_level.monitor_at((corner.x(), corner.y(), corner.x() + 1, corner.y() + 1))
            found.append(Ground(get_screen_signature(screen), *monitor, float(screen.devicePixelRatio())))
        return found

    # ------------------------------------------------------------------------------------------------- told

    def hold_minimum(self, size: tuple[int, int]) -> None:
        """Its least size in logical pixels, for as long as its monitor has room for it."""
        self._minimum = size
        self._bound_minimum(top_level.window_rect(self._hwnd))

    def _bound_minimum(self, rect: Rect) -> None:
        """Windows holds to it in every state: on a monitor with less room a maximised window would hang over the edge with
        its buttons, and a window in full screen would not be as large as its monitor and so not in full screen."""
        (left, top, right, bottom), scale = top_level.monitor_at(rect).work, top_level.scale(self._hwnd)
        size = QSize(min(self._minimum[0], int((right - left) / scale)), min(self._minimum[1], int((bottom - top) / scale)))
        if self._window.minimumSize() != size:
            self._window.setMinimumSize(size)

    def stand(self, rect: Rect, state: str) -> None:
        """At ``rect`` in ``state``, whatever it was: as it opens, and when Small and Full change places."""
        self._leave_cover()
        if state == FULL_SCREEN:
            self._cover(Placement(rect, False), rect)
        else:
            self._bound_minimum(rect)
            top_level.put(self._hwnd, Placement(rect, state == MAXIMISED))

    def shown(self, rect: Rect, state: str) -> None:
        """The first show is made, cloaked: Windows has no state for a window that was never shown."""
        if state != NORMAL:
            self.stand(rect, state)

    def before_the_show(self, rect: Rect, _state: str) -> None:
        self._bound_minimum(rect)
        top_level.place(self._hwnd, rect)
        if top_level.window_rect(self._hwnd) != rect:            # it came to a monitor of another scale
            top_level.place(self._hwnd, rect)

    def minimise(self) -> None:
        top_level.command(self._hwnd, top_level.MINIMISE)

    def toggle_maximised(self) -> None:
        """Out of full screen it is maximised: that is what the button shows there."""
        if self.state() == FULL_SCREEN:
            back = self._back
            self._leave_cover()
            top_level.put(self._hwnd, Placement(back.normal, True))
        else:
            top_level.command(self._hwnd, top_level.RESTORE if top_level.is_maximised(self._hwnd) else top_level.MAXIMISE)

    def toggle_full_screen(self) -> None:
        if self.minimised():
            top_level.command(self._hwnd, top_level.RESTORE, now=True)
        if self.state() == FULL_SCREEN:
            self._go_back()
        else:
            normal, state, seen = self.standing()
            self._cover(Placement(normal, state == MAXIMISED), seen)

    def come_forward(self) -> None:
        if self.minimised():
            top_level.command(self._hwnd, top_level.RESTORE, now=True)
        top_level.bring_forward(self._hwnd)

    def settle(self) -> None:
        """Something of the window or of the monitors changed."""
        if self.minimised():
            return
        here = top_level.window_rect(self._hwnd)
        self._bound_minimum(here)
        if not self._covers:
            return
        if top_level.is_maximised(self._hwnd):
            # Win+Up: Windows would bring it back to the cover it had, as if that were a place of its own.
            back = self._back
            self._leave_cover()
            top_level.put(self._hwnd, Placement(back.normal, True))
        elif self._ground_of(here) != self._covered:
            self._cover(self._back, here)
        elif here != self._covers:
            self._leave_cover()

    def dress(self, state: str) -> None:
        """Round corners but in full screen. Windows squares a maximised or snapped window by itself."""
        from core.windows.dwm_corners import round_window

        round_window(self._hwnd, state != FULL_SCREEN)

    # ------------------------------------------------------------------------------------------- full screen

    def _ground_of(self, rect: Rect) -> tuple[Rect, float]:
        return top_level.monitor_at(rect).whole, top_level.scale(self._hwnd)

    def _cover(self, back: Placement, where: Rect) -> None:
        """The monitor ``where`` is on. What it goes back to is ``back``."""
        from rendering.quick.device_geometry import compat_native_rect

        self._back = back
        self._frame.set_sizable(False)
        top_level.no_longer_maximised(self._hwnd)
        # Twice where the window comes to a monitor of another scale: only there does Windows give it that one.
        for _ in range(2):
            self._covered = monitor, scale = self._ground_of(where)
            self._covers = compat_native_rect(monitor, top_level.desktop(), scale)
            self._bound_minimum(where)
            top_level.place(self._hwnd, self._covers)
            if self._ground_of(self._covers) == self._covered:
                break

    def _go_back(self) -> None:
        """To where it came from, and if its monitor is another one by now, to the same place on that."""
        from smp.window.place import ground_under, place_on, rect_on

        back, seen = self._back, self._covers
        self._leave_cover()
        grounds = self.grounds()
        old, new = ground_under(back.normal, grounds), ground_under(seen, grounds)
        if old is not None and new is not None and old != new:
            back = Placement(rect_on(new, place_on(old, back.normal, NORMAL), (1, 1)), back.maximised)
        top_level.put(self._hwnd, back)

    def _leave_cover(self) -> None:
        if self._covers is not None:
            self._covers = self._covered = self._back = None
            self._frame.set_sizable(True)


__all__ = ["WindowsStates"]
