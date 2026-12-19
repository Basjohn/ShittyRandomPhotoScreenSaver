"""Narrow native key/capture gate; no build, runtime or environment mutation."""
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QImage, QKeyEvent

from rendering.quick.input_controller import QuickInputController
from rendering.quick import diagnostic_capture as captures


def test_backslash_is_one_edge_and_never_repeats(qt_app, monkeypatch):
    # Source/diagnostic only. A compiled release must not intercept this key.
    monkeypatch.setattr(captures, 'capture_allowed', lambda: True)
    ctrl = QuickInputController(screen_index=0, runtime_generation=11)
    edges = []
    ctrl.diagnostic_capture_requested.connect(lambda: edges.append(True))
    event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backslash,
                      Qt.KeyboardModifier.NoModifier, '\\')
    repeat = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backslash,
                       Qt.KeyboardModifier.NoModifier, '\\', True, 2)
    try:
        assert ctrl.handle_key_press(event)
        assert ctrl.handle_key_press(repeat)
        assert len(edges) == 1
        monkeypatch.setattr(captures, 'capture_allowed', lambda: False)
        # Interaction mode means the release-build backslash is ordinary input.
        ctrl.set_interaction_mode_enabled(True)
        assert not ctrl.handle_key_press(event)
        assert len(edges) == 1
        ctrl.close_input()
        assert ctrl.handle_key_press(event)
        assert len(edges) == 1
    finally:
        ctrl.deleteLater()


def test_one_shot_widget_region_and_full_display_fallback(qt_app, tmp_path, monkeypatch):
    fake_frame = QImage(1800, 900, QImage.Format.Format_ARGB32)
    fake_frame.fill(Qt.GlobalColor.blue)
    output = []
    monkeypatch.setattr(captures, 'capture_allowed', lambda: True)
    monkeypatch.setattr(captures, 'capture_directory', lambda: tmp_path/'captures')
    monkeypatch.setattr(captures, 'capture_cursor_position', lambda: QPoint(1100, 100))

    class Screen:
        def geometry(self): return QRect(1000, 0, 1200, 600)
        def grabWindow(self, window_id):
            assert window_id == 0
            from PySide6.QtGui import QPixmap
            return QPixmap.fromImage(fake_frame)

    class Window:
        def isVisible(self): return True
        @property
        def bound_screen(self): return Screen()
        def mapFromGlobal(self, point): return QPoint(point.x()-1000, point.y())

    class Scene:
        def diagnostic_capture_target_at(self, point):
            return ('media', (1050, 30, 100, 100))

    class InstantThread:
        def __init__(self, *, target, args, **kwargs): self.target, self.args = target, args
        def start(self):
            image, destination = self.args
            output.append((image.width(), image.height(), destination))
            self.target(*self.args)

    monkeypatch.setattr(captures, 'Thread', InstantThread)
    monkeypatch.setattr(captures, '_save_detached', lambda image, destination: None)
    candidate = captures.capture_key_edge(window=Window(), scene=Scene(), screen_index=1)
    assert output[0][0:2] == (150, 150)
    assert candidate.parent == tmp_path/'captures'
    assert candidate.name.endswith('.png')
    output.clear()
    class EmptyScene:
        def diagnostic_capture_target_at(self, point): return None
    captures.capture_key_edge(window=Window(), scene=EmptyScene(), screen_index=1)
    assert output[0][0:2] == (1800, 900)


def test_ctrl_backslash_asks_for_the_whole_screen_and_backslash_alone_for_the_widget(qt_app, monkeypatch):
    monkeypatch.setattr(captures, 'capture_allowed', lambda: True)
    ctrl = QuickInputController(screen_index=0, runtime_generation=12)
    widget, screen = [], []
    ctrl.diagnostic_capture_requested.connect(lambda: widget.append(True))
    ctrl.screen_capture_requested.connect(lambda: screen.append(True))
    held = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backslash, Qt.KeyboardModifier.ControlModifier, '\x1c')
    repeat = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backslash, Qt.KeyboardModifier.ControlModifier, '\x1c',
                       True, 2)
    plain = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backslash, Qt.KeyboardModifier.NoModifier, '\\')
    try:
        assert ctrl.handle_key_press(held) and ctrl.handle_key_press(repeat) and ctrl.handle_key_press(plain)
        assert (len(screen), len(widget)) == (1, 1)                       # one edge each, no repeat
        monkeypatch.setattr(captures, 'capture_allowed', lambda: False)  # a frozen release: ordinary input
        ctrl.set_interaction_mode_enabled(True)
        assert not ctrl.handle_key_press(held) and len(screen) == 1
    finally:
        ctrl.deleteLater()


def test_the_whole_screen_is_saved_uncropped_and_one_at_a_time(qt_app, tmp_path, monkeypatch):
    fake_frame = QImage(1800, 900, QImage.Format.Format_ARGB32)
    fake_frame.fill(Qt.GlobalColor.blue)
    output, held = [], []
    monkeypatch.setattr(captures, 'capture_allowed', lambda: True)
    monkeypatch.setattr(captures, 'capture_directory', lambda: tmp_path/'captures')

    class Screen:
        def grabWindow(self, window_id):
            assert window_id == 0
            from PySide6.QtGui import QPixmap
            return QPixmap.fromImage(fake_frame)

    class HeldThread:                         # the writer has not finished: a second press finds the lock taken
        def __init__(self, *, target, args, **kwargs): self.target, self.args = target, args
        def start(self):
            output.append((self.args[0].width(), self.args[0].height(), self.args[1]))
            held.append(self)

    monkeypatch.setattr(captures, 'Thread', HeldThread)
    monkeypatch.setattr(captures, '_save_detached', lambda image, destination: None)
    first = captures.capture_whole_screen(screen=Screen(), screen_index=2)
    assert output[0][0:2] == (1800, 900) and first.parent == tmp_path/'captures'
    assert '_display2_screen_' in first.name
    assert captures.capture_whole_screen(screen=Screen(), screen_index=2) is None and len(output) == 1
    held[0].target(*held[0].args)             # the writer finishes and releases
    assert captures.capture_whole_screen(screen=Screen(), screen_index=2) is not None
    held[-1].target(*held[-1].args)
    monkeypatch.setattr(captures, 'capture_allowed', lambda: False)
    assert captures.capture_whole_screen(screen=Screen(), screen_index=2) is None


def test_a_failed_grab_releases_the_lock(qt_app, tmp_path, monkeypatch):
    from PySide6.QtGui import QPixmap
    monkeypatch.setattr(captures, 'capture_allowed', lambda: True)
    monkeypatch.setattr(captures, 'capture_directory', lambda: tmp_path/'captures')

    class Empty:
        def grabWindow(self, window_id): return QPixmap()

    class Broken:
        def grabWindow(self, window_id): raise RuntimeError('no screen')

    assert captures.capture_whole_screen(screen=Empty(), screen_index=0) is None
    assert captures.capture_whole_screen(screen=Broken(), screen_index=0) is None
    assert captures._capture_busy.acquire(blocking=False)                # nothing left it held
    captures._capture_busy.release()


def test_ctrl_alt_backslash_is_the_widget_capture_for_altgr_layouts(qt_app, monkeypatch):
    monkeypatch.setattr(captures, 'capture_allowed', lambda: True)
    ctrl = QuickInputController(screen_index=0, runtime_generation=13)
    widget, screen, exits = [], [], []
    ctrl.diagnostic_capture_requested.connect(lambda: widget.append(True))
    ctrl.screen_capture_requested.connect(lambda: screen.append(True))
    for name in ('exit_requested', 'exit_screensaver_requested'):
        if hasattr(ctrl, name):
            getattr(ctrl, name).connect(lambda *a: exits.append(True))
    altgr = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backslash,
                      Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier, '\\')
    held = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backslash, Qt.KeyboardModifier.ControlModifier, '\x1c')
    try:
        assert ctrl.handle_key_press(altgr) and ctrl.handle_key_press(held)
        assert (len(widget), len(screen), len(exits)) == (1, 1, 0)
    finally:
        ctrl.deleteLater()


def test_settings_and_studio_get_the_shortcut_only_where_capture_is_allowed(qt_app, monkeypatch):
    from PySide6.QtGui import QShortcut
    from PySide6.QtWidgets import QWidget
    owner = QWidget()
    try:
        monkeypatch.setattr(captures, 'capture_allowed', lambda: False)
        assert captures.attach_screen_capture_shortcut(owner) is None and not owner.findChildren(QShortcut)
        monkeypatch.setattr(captures, 'capture_allowed', lambda: True)
        shortcut = captures.attach_screen_capture_shortcut(owner)
        assert shortcut.key().toString() == 'Ctrl+\\' and not shortcut.autoRepeat()
        asked = []
        monkeypatch.setattr(captures, 'capture_whole_screen', lambda **kw: asked.append(kw))
        shortcut.activated.emit()
        from ui.widget_screen import widget_screen
        assert asked and asked[0]['screen'] is widget_screen(owner)
        import gc
        import weakref
        held = weakref.ref(owner)
        shortcut.setParent(None)                               # the shortcut alone must not keep its owner
        del owner
        gc.collect()
        assert held() is None
        owner = QWidget()
    finally:
        owner.deleteLater()
