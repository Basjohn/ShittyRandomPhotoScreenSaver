"""Ctrl+\\ in the Studio saves the whole display it is on, through the shell's own key handler, only where capture is
allowed (operator, 18 Dec)."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QKeyEvent

from rendering.quick import diagnostic_capture as captures
from tests.test_studio_content_rotation import studio  # noqa: F401  (the shared hidden Studio)

pytestmark = pytest.mark.usefixtures("native_core")


def _press(surface, modifiers, repeat=False):
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        QCoreApplication.sendEvent(surface.window, QKeyEvent(kind, Qt.Key.Key_Backslash, modifiers, "\x1c", repeat))
    QCoreApplication.processEvents()
    surface.pump()


def test_ctrl_backslash_in_the_studio_saves_the_screen_it_is_on(studio, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(captures, "capture_screen_of", lambda owner: asked.append(owner))
    controller, surface, _draws = studio("waveform_ribbon")
    surface.host.root.forceActiveFocus()
    if controller.bridge.screenCaptureAllowed:
        _press(surface, Qt.KeyboardModifier.ControlModifier)
        _press(surface, Qt.KeyboardModifier.ControlModifier, repeat=True)            # one edge, no repeat
        _press(surface, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)   # AltGr: not it
        assert asked == [surface.window]
    monkeypatch.setattr(captures, "capture_allowed", lambda: False)                    # a frozen release
    assert controller.bridge._screen_capture_allowed() is False
