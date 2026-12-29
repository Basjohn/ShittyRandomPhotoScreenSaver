"""A start that fell back to OpenGL says so at the top of Settings and leads to its row (``ui/settings_opengl_note.py``)."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from core.settings.settings_manager import SettingsManager
from rendering.quick import bootstrap
from ui.settings_opengl_note import OpenGLNote

pytestmark = pytest.mark.qt
REASON = "TEST INPUT: the driver was busy"
FELL_BACK = bootstrap.QuickBackend("opengl", "vulkan", REASON, "setting")


@pytest.fixture
def opened(qt_app, tmp_path, monkeypatch):
    """Opens Settings in a run on the backend it is given."""
    from ui.settings_dialog import SettingsDialog

    manager = SettingsManager(application="opengl_note", storage_base_dir=tmp_path)
    manager.set("sources.folders", [str(tmp_path)])
    dialogs = []

    def open_on(backend):
        monkeypatch.setattr(bootstrap._owner, "backend", backend)
        dialog = SettingsDialog(manager)
        dialogs.append(dialog)
        dialog.resize(dialog.minimumSize())
        dialog.show()
        dialog.activateWindow()
        QTest.qWait(50)
        return dialog

    yield open_on
    for dialog in dialogs:
        dialog.close()
        dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert manager.flush(timeout=5.0)


def _notes(dialog) -> list[OpenGLNote]:
    return dialog.findChildren(OpenGLNote)


def test_a_start_that_fell_back_says_so_and_why_and_a_click_leads_to_the_row(opened):
    dialog = opened(FELL_BACK)
    note, = _notes(dialog)
    assert note.isVisible() and "OpenGL" in note.text() and REASON in note.toolTip()
    row = dialog.display_tab.render_backend_combo if "display_tab" in dialog.__dict__ else None
    assert row is None or not row.isVisible()
    QTest.mouseClick(note, Qt.MouseButton.LeftButton)
    row = dialog.display_tab.render_backend_combo
    assert row.isVisible() and dialog.search_box._mark._control is row
    assert note.isVisible()                                         # as long as the window is open
    dialog.close()
    assert _notes(opened(FELL_BACK))                                # and again the next time


@pytest.mark.parametrize("backend", (bootstrap.QuickBackend("opengl", "opengl", "", "setting"),
                                     bootstrap.QuickBackend("vulkan", "vulkan", "", "setting")))
def test_ones_own_choice_and_a_run_on_vulkan_say_nothing(opened, backend):
    assert not _notes(opened(backend))


def test_enter_held_down_leads_there_and_does_not_close_settings(opened):
    dialog = opened(FELL_BACK)
    note, = _notes(dialog)
    note.setFocus()
    window = dialog.windowHandle()
    QTest.keyPress(window, Qt.Key.Key_Return)
    row = dialog.display_tab.render_backend_combo
    assert dialog.focusWidget() is row
    from PySide6.QtGui import QKeyEvent
    QCoreApplication.sendEvent(row, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\r", True))
    assert dialog.isVisible() and not dialog._closing


def test_it_stands_between_the_title_and_the_windows_buttons_beside_the_strip(opened):
    from ui.settings_preparation import _ALL, _BUTTONS
    from ui.widgets.shader_strip import ShaderStrip

    dialog = opened(FELL_BACK)
    bar, (note,) = dialog.title_bar, _notes(dialog)
    before = note.geometry()
    strip = ShaderStrip(bar, _ALL, _BUTTONS)
    bar.add_status(strip)
    strip.setVisible(True)
    bar.layout().activate()
    assert note.geometry() == before                                # it does not move when the strip comes
    parts = [bar.title_label.geometry(), strip.geometry(), note.geometry(), bar.minimize_btn.geometry()]
    assert all(one.right() < other.left() for one, other in zip(parts, parts[1:]))
    assert note.width() >= note.sizeHint().width()                  # every word fits
    button = bar.minimize_btn.geometry()
    taken = QWidget()                                               # something as wide as leaves too little for it
    taken.setFixedSize(bar.width() - strip.width() - 480, 10)
    bar.add_status(taken)
    taken.show()
    bar.layout().activate()
    assert note.width() < note.sizeHint().width() and bar.minimize_btn.geometry() == button


def test_while_guided_setup_stands_in_place_of_the_pages_it_leads_nowhere(opened):
    dialog = opened(FELL_BACK)
    note, = _notes(dialog)
    dialog.run_guided_setup()
    assert note.isVisible() and not note.isEnabled()
    dialog._shell_stack.setCurrentWidget(dialog._shell_content)
    assert note.isEnabled()


def test_beside_its_plate_is_the_bar(opened):
    note, = _notes(opened(FELL_BACK))
    assert note.hitButton(note.rect().center()) and not note.hitButton(QPoint(1, 1))
