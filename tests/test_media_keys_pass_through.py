"""No window of ours acts on a media key or keeps it: it goes on to the system, which gives each press to one player
(``Docs/Future_Work/ShittyMusicPlayer/Reentry.md``, 2C). So any number of our programs may be open and a press counts
once, whichever of them is in front."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QMetaMethod, Qt
from PySide6.QtGui import QKeyEvent

from rendering.quick.input_controller import QuickInputController

KEYS = [Qt.Key.Key_MediaPlay, Qt.Key.Key_MediaPause, Qt.Key.Key_MediaTogglePlayPause, Qt.Key.Key_MediaNext,
        Qt.Key.Key_MediaPrevious, Qt.Key.Key_VolumeUp, Qt.Key.Key_VolumeDown, Qt.Key.Key_VolumeMute]


@pytest.mark.parametrize("admitted", [True, False])
@pytest.mark.parametrize("editing", [False, True])
@pytest.mark.parametrize("interactive", [False, True])
def test_a_media_key_is_let_through_and_does_nothing_here(qt_app, interactive, editing, admitted):
    owner = QuickInputController(screen_index=0, runtime_generation=1, interaction_mode_enabled=interactive,
                                 custom_layout_active_provider=lambda: editing)
    if not admitted:
        owner.close_input()
    heard = []
    about = owner.metaObject()
    for index in range(about.methodCount()):
        method = about.method(index)
        name = bytes(method.name()).decode()
        if method.methodType() == QMetaMethod.MethodType.Signal and name not in ("destroyed", "objectNameChanged"):
            getattr(owner, name).connect(lambda *_said, name=name: heard.append(name))
    for key in KEYS:
        assert owner.handle_key_press(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)) is False, key
    assert heard == []
