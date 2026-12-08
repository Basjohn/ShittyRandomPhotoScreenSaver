"""Settings' Window Motion: its fade and its slide (``Current_Plan.md`` step 7 rungs 4-5; Spec.md "Window Motion").

The choices (``core.settings.window_motion``) are read at the first show and at each close. While Fade or Slide is
on, Windows' own show transition is turned off before the first show, so it never stacks on ours; with both off
nothing changes.

**Fade:** in over :data:`FADE_IN_MS` from the first show and out over :data:`FADE_OUT_MS` before an interactive close,
through the window's own opacity: Settings is a layered window, so each step is one ``UpdateLayeredWindow`` blend
constant (no repaint, no new bitmap). During the fade-out the window's input is swallowed at its native window, so
nothing starts on a dialog that is closing.

**Slide** (Windows only): from wholly past the chosen edge of the display holding the settled rect, onto it with the
overshoot, together with the fade-in; the path and the edge are pure (``ui/window_motion.py``). Each step is a
``move()``: DWM moves the retained bitmap, no repaint. A move the slide did not make while the user holds the left
button (a drag) ends it where the window is; any other move is overridden by the next step, so the slide always ends
on the settled rect.

The dialog owns this object (a child, holding the dialog weakly: R-270), decides which closes are interactive and runs
the open's popups at :attr:`settled`. Input is taken from the first frame of the open.
"""
from __future__ import annotations

import weakref
from typing import Callable

from PySide6.QtCore import QEasingCurve, QEvent, QObject, Qt, QVariantAnimation, Signal

from core import platform_paths
from core.logging.logger import get_logger
from ui.window_motion import SLIDE_MS, Rect, SlidePath, choose_edge, slide_path

logger = get_logger(__name__)

FADE_IN_MS = 600
FADE_OUT_MS = 80
#: A readback within this many logical px of the slide's own last move is that move (high-DPI rounding).
_OWN_MOVE_TOLERANCE_PX = 2

_INPUT_EVENTS = frozenset({
    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
    QEvent.Type.MouseMove, QEvent.Type.Wheel, QEvent.Type.KeyPress, QEvent.Type.KeyRelease,
    QEvent.Type.ShortcutOverride, QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd,
    QEvent.Type.TabletPress, QEvent.Type.TabletMove, QEvent.Type.TabletRelease, QEvent.Type.ContextMenu,
})


def _rect(qrect) -> Rect:
    return qrect.x(), qrect.y(), qrect.width(), qrect.height()


def _screen_layout(settled: Rect) -> tuple[Rect, list[Rect]] | None:
    """The display holding the settled rect and every screen's rect (by geometry, never ``.screen()``: R-278)."""
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QGuiApplication

    from ui.widget_screen import screen_for_rect
    screen = screen_for_rect(QRect(*settled))
    if screen is None:
        return None
    return _rect(screen.geometry()), [_rect(other.geometry()) for other in QGuiApplication.screens()]


def _user_dragging() -> bool:
    from PySide6.QtGui import QGuiApplication
    return bool(QGuiApplication.mouseButtons() & Qt.MouseButton.LeftButton)


class SettingsWindowMotion(QObject):
    """One dialog's fade and slide."""

    #: The open's motion ended (the fade-in and the slide, run out or settled); never at a close.
    settled = Signal()

    def __init__(self, dialog, settings) -> None:
        super().__init__(dialog)
        self._dialog = weakref.ref(dialog)
        self._settings = settings
        self._fade_animation: QVariantAnimation | None = None
        self._slide_animation: QVariantAnimation | None = None
        self._path: SlidePath | None = None
        self._settled_rect: Rect | None = None   # while sliding: where the window settles
        self._placed: tuple[int, int] | None = None
        self._swallowing = None                  # the native window whose input is swallowed during the fade-out
        self._opacity_changed = False
        self._open_pending = False               # an open's motion runs: ``settled`` follows at its end
        self.prepared = False                    # the motion of this show was set up (until the close resets it)
        self.fading_in = False
        self.fading_out = False
        self.faded_out = False                   # the fade-out ended: the close that follows finishes without fading

    # ------------------------------------------------------------------------------------------------------ state

    @property
    def sliding(self) -> bool:
        return self._slide_animation is not None

    @property
    def opening(self) -> bool:
        """The open's motion (a fade-in or a slide) is still running."""
        return self.fading_in or self.sliding

    def settled_rect(self) -> Rect | None:
        """While sliding, the rect the window settles on (what a close saves and the Studio anchors on)."""
        return self._settled_rect

    def _motion(self):
        from core.settings.window_motion import read_window_motion
        try:
            return read_window_motion(self._settings)
        except Exception:
            logger.debug("[SETTINGS_MOTION] Window Motion unreadable; no motion", exc_info=True)
            return None

    # ------------------------------------------------------------------------------------------------------- open

    def prepare_show(self, *, slide_allowed: bool = True) -> None:
        """A show's ``showEvent``, before the native show, once until a close resets it: Windows' transition off while
        Fade or Slide is on; with Fade, opacity 0 and the fade-in begins; with Slide (Windows, ``slide_allowed``, a
        free edge), the window moves past that edge and the slide begins. Input is taken at once."""
        if self.prepared:
            return
        self.prepared = True
        dialog = self._dialog()
        motion = self._motion()
        if dialog is None or motion is None or not (motion.fade or motion.slide):
            return
        from core.windows.dwm_cloak import disable_transitions
        try:
            disable_transitions(int(dialog.winId()))
        except Exception:
            logger.debug("[SETTINGS_MOTION] Transitions-off request failed", exc_info=True)
        if motion.fade:
            self._set_opacity(dialog, 0.0)
            self.fading_in = True
            self._fade_animation = self._animate(0.0, 1.0, FADE_IN_MS, QEasingCurve.Type.OutCubic,
                                                 self._step_opacity, self._faded_in)
        if motion.slide and slide_allowed and platform_paths.IS_WINDOWS:
            self._start_slide(dialog, motion.slide_from)
        self._open_pending = self.opening

    def _start_slide(self, dialog, preferred: str) -> None:
        settled = _rect(dialog.geometry())
        try:
            layout = _screen_layout(settled)
        except Exception:
            logger.debug("[SETTINGS_MOTION] Screens unreadable; no slide", exc_info=True)
            layout = None
        if layout is None:
            return
        display, screens = layout
        edge = choose_edge(preferred, settled, display, screens)
        if edge is None:
            logger.debug("[SETTINGS_MOTION] Display enclosed for %s; no slide", settled)
            return
        if edge != preferred:
            logger.debug("[SETTINGS_MOTION] Slide edge %s shared with another monitor; from %s", preferred, edge)
        self._path = slide_path(edge, settled, display)
        self._settled_rect = settled
        self._place(dialog, self._path.start)
        self._slide_animation = self._animate(0.0, float(SLIDE_MS), SLIDE_MS, QEasingCurve.Type.Linear,
                                              self._step_slide, self._slid)

    def _faded_in(self) -> None:
        self.fading_in = False
        self._fade_animation = self._retire(self._fade_animation)
        self._maybe_settled()

    def _slid(self) -> None:
        dialog, path = self._dialog(), self._path
        if dialog is not None and path is not None and not self._moved_by_user(dialog):
            self._place(dialog, path.end)
        self._clear_slide()
        self._maybe_settled()

    def _maybe_settled(self) -> None:
        if self._open_pending and not self.opening:
            self._open_pending = False
            self.settled.emit()

    def settle(self) -> None:
        """The open's motion ends now: full opacity, the settled rect (the Studio conceals Settings only once settled:
        a Linux soft-hide saves and restores geometry and opacity). Nothing while fading out."""
        dialog = self._dialog()
        if self.fading_in:
            self._fade_animation = self._stop(self._fade_animation)
            self.fading_in = False
            if dialog is not None:
                self._set_opacity(dialog, 1.0)
        if self.sliding:
            self._slide_animation = self._stop(self._slide_animation)
            if dialog is not None and self._path is not None:
                self._place(dialog, self._path.end)
            self._clear_slide()
        self._maybe_settled()

    # ------------------------------------------------------------------------------------------------------ close

    def fade_out_then_close(self) -> bool:
        """An interactive close whose prompts all passed: with Fade on and the dialog on screen, the open's motion stops
        where it is, input is swallowed, the dialog fades out over ``FADE_OUT_MS`` and is closed again at its end
        (``faded_out``: that close finishes without its checks). True when the fade-out started (the caller ignores
        this close); False: close now."""
        dialog = self._dialog()
        motion = self._motion()
        if dialog is None or motion is None or not motion.fade or not dialog.isVisible() or dialog.isMinimized():
            return False
        self._stop_open()
        self.fading_out = True
        self._swallow_input(dialog.windowHandle())
        self._fade_animation = self._animate(float(dialog.windowOpacity()), 0.0, FADE_OUT_MS,
                                             QEasingCurve.Type.OutCubic, self._step_opacity, self._faded_out)
        return True

    def _faded_out(self) -> None:
        self._release_input()
        self.fading_out = False
        self.faded_out = True
        self._fade_animation = self._retire(self._fade_animation)
        dialog = self._dialog()
        if dialog is not None:
            dialog.close()

    def cut(self) -> None:
        """A programmatic close during the fade-out: the fade stops (its close never runs) and input is released; the
        caller closes now."""
        self._fade_animation = self._stop(self._fade_animation)
        self._release_input()
        self.fading_out = False

    def reset_after_close(self) -> None:
        """The dialog closed, however: every motion stops, input is released, the hidden dialog is back at full opacity
        and on its settled rect, and a later show runs its motion again."""
        dialog = self._dialog()
        path = self._path
        self._stop_open()
        if path is not None and dialog is not None:
            self._place(dialog, path.end)
        self.cut()
        self.faded_out = False
        self.prepared = False
        if self._opacity_changed and dialog is not None:
            dialog.setWindowOpacity(1.0)
        self._opacity_changed = False

    def _stop_open(self) -> None:
        """The open's motion stops where it is, without ``settled`` (a close follows)."""
        self._fade_animation = self._stop(self._fade_animation)
        self.fading_in = False
        self._slide_animation = self._stop(self._slide_animation)
        self._clear_slide()
        self._open_pending = False

    # ---------------------------------------------------------------------------------------------------- steps

    def _set_opacity(self, dialog, value: float) -> None:
        self._opacity_changed = True
        dialog.setWindowOpacity(float(value))

    def _step_opacity(self, value) -> None:
        dialog = self._dialog()
        if dialog is not None:
            self._set_opacity(dialog, float(value))

    def _place(self, dialog, position: tuple[int, int]) -> None:
        dialog.move(int(position[0]), int(position[1]))
        self._placed = (int(position[0]), int(position[1]))

    def _moved_by_user(self, dialog) -> bool:
        placed = self._placed
        if placed is None:
            return False
        moved = (abs(dialog.x() - placed[0]) > _OWN_MOVE_TOLERANCE_PX
                 or abs(dialog.y() - placed[1]) > _OWN_MOVE_TOLERANCE_PX)
        return moved and _user_dragging()

    def _step_slide(self, value) -> None:
        dialog, path = self._dialog(), self._path
        if dialog is None or path is None:
            return
        if self._moved_by_user(dialog):
            # A drag took the window: the slide ends where it is (the drag's release settles the placement).
            self._slide_animation = self._stop(self._slide_animation)
            self._clear_slide()
            self._maybe_settled()
            return
        self._place(dialog, path.position(float(value)))

    def _clear_slide(self) -> None:
        self._path = None
        self._settled_rect = None
        self._placed = None
        self._slide_animation = self._retire(self._slide_animation)

    def _animate(self, start: float, end: float, duration_ms: int, easing, step: Callable,
                 finished: Callable[[], None]) -> QVariantAnimation:
        animation = QVariantAnimation(self)
        animation.setStartValue(float(start))
        animation.setEndValue(float(end))
        animation.setDuration(int(duration_ms))
        animation.setEasingCurve(easing)
        animation.valueChanged.connect(step)
        animation.finished.connect(finished)
        animation.start()
        return animation

    @staticmethod
    def _stop(animation: QVariantAnimation | None) -> None:
        if animation is not None:
            animation.stop()            # never emits finished: a stopped fade-out never closes
            animation.deleteLater()
        return None

    @staticmethod
    def _retire(animation: QVariantAnimation | None) -> None:
        if animation is not None:
            animation.deleteLater()
        return None

    # ---------------------------------------------------------------------------------------------------- input

    def _swallow_input(self, window) -> None:
        self._release_input()
        if window is not None:
            window.installEventFilter(self)
            self._swallowing = window

    def _release_input(self) -> None:
        window, self._swallowing = self._swallowing, None
        if window is not None:
            try:
                window.removeEventFilter(self)
            except RuntimeError:
                pass

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt)
        # Installed only on the swallowed window, only while fading out.
        return self._swallowing is not None and event.type() in _INPUT_EVENTS


__all__ = ["FADE_IN_MS", "FADE_OUT_MS", "SettingsWindowMotion"]
