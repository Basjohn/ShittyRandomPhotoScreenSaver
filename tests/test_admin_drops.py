"""``tools/admin_drops.py``: the older way of a drop, as Windows sends it to a program run as administrator. The test posts the
message itself, on the hidden desktop: nothing here has an administrator's rights, and nothing is dragged."""
from __future__ import annotations

import ctypes
import struct
import sys

import pytest

from tools import admin_drops

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows' rights")


def _post(hwnd: int, names: list[str], x: int, y: int) -> None:
    """What Explorer posts: DROPFILES (offset, point, not in the frame, wide), then the names."""
    kernel, user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
    kernel.GlobalAlloc.restype = kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    data = struct.pack("<IiiII", 20, x, y, 0, 1) + ("\0".join(names) + "\0\0").encode("utf-16-le")
    drop = kernel.GlobalAlloc(0x42, len(data))
    ctypes.memmove(kernel.GlobalLock(drop), data, len(data))
    kernel.GlobalUnlock(drop)
    assert user.PostMessageW(hwnd, admin_drops.WM_DROPFILES, drop, None)


@pytest.fixture
def window(qt_app):
    from PySide6.QtWidgets import QLabel, QListWidget, QWidget

    class Window(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.got: list = []
            self.setAcceptDrops(True)
            self.resize(300, 200)
            QLabel("no place of its own", self).setGeometry(0, 0, 100, 100)
            self.list = QListWidget(self)
            self.list.setGeometry(150, 0, 150, 200)
            self.list.setAcceptDrops(True)
            self.list.dragEnterEvent = self.dragEnterEvent
            self.list.dropEvent = lambda event: self._take("list", event)

        def dragEnterEvent(self, event) -> None:
            event.accept()

        def dropEvent(self, event) -> None:
            self._take("window", event)

        def _take(self, where: str, event) -> None:
            event.accept()
            self.got.append((where, [url.toLocalFile() for url in event.mimeData().urls()]))

    made = Window()
    made.show()
    qt_app.processEvents()
    yield made
    made.close()


def test_a_run_without_an_administrators_rights_is_left_as_it_is(window, monkeypatch):
    monkeypatch.setattr(admin_drops, "is_admin", lambda: False)
    assert admin_drops.let_files_in(window) is False and not hasattr(window, "_admin_drops")


def test_the_older_message_arrives_as_a_drop_where_it_fell(window, monkeypatch, qt_app):
    monkeypatch.setattr(admin_drops, "is_admin", lambda: True)
    assert admin_drops.let_files_in(window) is True
    scale, hwnd = window.devicePixelRatioF(), int(window.winId())
    _post(hwnd, ["C:/music/ä song.flac", "C:/music/two.mp3"], round(20 * scale), round(20 * scale))
    qt_app.processEvents()
    _post(hwnd, ["C:/music/three.wav"], round(200 * scale), round(50 * scale))
    qt_app.processEvents()
    assert window.got == [("window", ["C:/music/ä song.flac", "C:/music/two.mp3"]), ("list", ["C:/music/three.wav"])]
