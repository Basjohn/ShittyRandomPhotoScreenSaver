"""Settings' Window Motion fade (``Current_Plan.md`` step 7 rung 4; Spec.md "Window Motion").

With Fade on (``core.settings.window_motion``, read at each edge), Settings fades in over :data:`FADE_IN_MS` from its
first show and out over :data:`FADE_OUT_MS` before an interactive close, through the window's own opacity: Settings is
a layered window, so each step is one ``UpdateLayeredWindow`` blend constant (no repaint, no new bitmap). Windows' own
show transition is turned off before the first show while Fade or Slide is on, so it never stacks on ours; with both
off nothing changes.

The dialog owns this object (a child, holding the dialog weakly: R-270) and decides which closes are interactive; the
fade only runs them. Input is taken from the first frame of the fade-in; during the fade-out the window's input is
swallowed at its native window, so nothing starts on a dialog that is closing.
"""
from __future__ import annotations

import weakref
from typing import Callable

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QVariantAnimation

from core.logging.logger import get_logger

logger = get_logger(__name__)

FADE_IN_MS = 600
FADE_OUT_MS = 80

_INPUT_EVENTS = frozenset({
    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
    QEvent.Type.MouseMove, QEvent.Type.Wheel, QEvent.Type.KeyPress, QEvent.Type.KeyRelease,
    QEvent.Type.ShortcutOverride, QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd,
    QEvent.Type.TabletPress, QEvent.Type.TabletMove, QEvent.Type.TabletRelease, QEvent.Type.ContextMenu,
})


class SettingsWindowFade(QObject):
    """One dialog's fade in and fade out."""

    def __init__(self, dialog, settings) -> None:
        super().__init__(dialog)
        self._dialog = weakref.ref(dialog)
        self._settings = settings
        self._animation: QVariantAnimation | None = None
        self._swallowing = None           # the native window whose input is swallowed during the fade-out
        self.fading_in = False
        self.fading_out = False
        self.faded_out = False            # the fade-out ended: the close that follows finishes without fading again

    def _motion(self):
        from core.settings.window_motion import read_window_motion
        try:
            return read_window_motion(self._settings)
        except Exception:
            logger.debug("[SETTINGS_MOTION] Window Motion unreadable; no motion", exc_info=True)
            return None

    def prepare_first_show(self) -> None:
        """The first show's ``showEvent``, before the native show: Windows' transition off while Fade or Slide is on;
        with Fade, opacity 0 and the fade-in begins (input is taken at once)."""
        dialog = self._dialog()
        motion = self._motion()
        if dialog is None or motion is None or not (motion.fade or motion.slide):
            return
        from core.windows.dwm_cloak import disable_transitions
        try:
            disable_transitions(int(dialog.winId()))
        except Exception:
            logger.debug("[SETTINGS_MOTION] Transitions-off request failed", exc_info=True)
        if not motion.fade:
            return
        dialog.setWindowOpacity(0.0)
        self.fading_in = True
        self._animate(0.0, 1.0, FADE_IN_MS, self._faded_in)

    def _faded_in(self) -> None:
        self.fading_in = False
        self._animation = None

    def settle(self) -> None:
        """A fade-in still running ends now, at full opacity (the Studio conceals Settings only at a settled opacity:
        a Linux soft-hide saves and restores it). Nothing while fading out."""
        if not self.fading_in:
            return
        self._stop()
        self.fading_in = False
        dialog = self._dialog()
        if dialog is not None:
            dialog.setWindowOpacity(1.0)

    def fade_out_then_close(self) -> bool:
        """An interactive close whose prompts all passed: with Fade on and the dialog on screen, input is swallowed,
        the dialog fades out over ``FADE_OUT_MS`` and is closed again at its end (``faded_out``: that close finishes
        without its checks). True when the fade-out started (the caller ignores this close); False: close now."""
        dialog = self._dialog()
        motion = self._motion()
        if dialog is None or motion is None or not motion.fade or not dialog.isVisible() or dialog.isMinimized():
            return False
        self.fading_in = False
        self.fading_out = True
        self._swallow_input(dialog.windowHandle())

        self._animate(float(dialog.windowOpacity()), 0.0, FADE_OUT_MS, self._faded_out)
        return True

    def _faded_out(self) -> None:
        self._release_input()
        self.fading_out = False
        self.faded_out = True
        self._animation = None
        dialog = self._dialog()
        if dialog is not None:
            dialog.close()

    def reset_after_close(self) -> None:
        """The close past a fade-out finished: the hidden dialog is back at full opacity for a later show."""
        self.faded_out = False
        dialog = self._dialog()
        if dialog is not None:
            dialog.setWindowOpacity(1.0)

    def cut(self) -> None:
        """A programmatic close during the fade-out: the fade stops (its close never runs) and input is released; the
        caller closes now."""
        self._stop()
        self._release_input()
        self.fading_in = False
        self.fading_out = False

    def _animate(self, start: float, end: float, duration_ms: int, finished: Callable[[], None]) -> None:
        self._stop()
        animation = QVariantAnimation(self)
        animation.setStartValue(float(start))
        animation.setEndValue(float(end))
        animation.setDuration(int(duration_ms))
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.valueChanged.connect(self._step)
        animation.finished.connect(finished)
        self._animation = animation
        animation.start()

    def _step(self, value) -> None:
        dialog = self._dialog()
        if dialog is not None:
            dialog.setWindowOpacity(float(value))

    def _stop(self) -> None:
        animation, self._animation = self._animation, None
        if animation is not None:
            animation.stop()            # never emits finished: a stopped fade-out never closes
            animation.deleteLater()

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


__all__ = ["FADE_IN_MS", "FADE_OUT_MS", "SettingsWindowFade"]
