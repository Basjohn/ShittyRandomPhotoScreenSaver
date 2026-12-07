"""R-278: a ``.screen()`` call gives the shared ``QScreen`` wrapper to the object it was called on, so Settings-side
owners find their screen by geometry (``ui.widget_screen``). Hidden widgets and windows only; nothing is shown."""
from __future__ import annotations

import os
import subprocess
import sys

import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent, QRect
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtWidgets import QWidget

from ui.widget_screen import screen_for_rect, widget_screen, window_screen


def _delete(obj) -> None:
    obj.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _on_first_screen(rect_size: int = 100) -> QRect:
    geometry = QGuiApplication.screens()[0].geometry()
    return QRect(geometry.x() + 10, geometry.y() + 10, rect_size, rect_size)


_PIN = '''
import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication([])
held = QGuiApplication.screens()[0]
widget = QWidget()
shared = widget.screen() is held
widget.deleteLater()
QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
print("PIN", shared, shiboken6.isValid(held))
'''


def test_pin_a_screen_call_gives_the_shared_wrapper_to_its_caller() -> None:
    """The PySide behaviour the rule exists for: the display manager's wrapper, taken first from the application's
    list, dies with a short-lived widget that only asked for its screen. In a child process (it kills the process's
    shared wrapper for every holder). If PySide stops doing this, the rule can go."""
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    done = subprocess.run([sys.executable, "-c", _PIN], env=env, capture_output=True, text=True, timeout=60)
    lines = [line for line in done.stdout.splitlines() if line.startswith("PIN ")]
    assert lines, done.stdout + done.stderr
    assert lines[-1] == "PIN True False"                 # one shared wrapper, invalid after the widget's deletion


def test_widget_screen_finds_the_screen_and_takes_nothing(qt_app) -> None:
    held = QGuiApplication.screens()[0]
    widget = QWidget()
    widget.setGeometry(_on_first_screen())
    assert widget_screen(widget) is held
    _delete(widget)
    assert shiboken6.isValid(held) and held.geometry().isValid()


def test_window_screen_finds_the_screen_and_takes_nothing(qt_app) -> None:
    held = QGuiApplication.screens()[0]
    window = QWindow()
    window.setGeometry(_on_first_screen())
    assert window_screen(window) is held
    _delete(window)
    assert shiboken6.isValid(held) and held.geometry().isValid()


def test_a_rect_on_no_screen_falls_back_to_the_primary_screen(qt_app) -> None:
    union = QRect()
    for screen in QGuiApplication.screens():
        union = union.united(screen.geometry())
    beyond = QRect(union.right() + 5000, union.bottom() + 5000, 50, 50)
    assert screen_for_rect(beyond) is QGuiApplication.primaryScreen()
