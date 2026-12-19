"""Building Settings never shows a widget as a window of its own (R-18's family).

A widget made visible while it has no parent becomes a top-level window for as long as it stays unparented: on Windows
that is a real window with a taskbar button, so a Settings open flashed small windows in the taskbar (R-18, the preset
slider's edit button; the 3D Quality page's card titles and reason lines, 19 Dec, R-310). The catcher records every
top-level widget's Show while the real dialog is built with every tab, never shown; the control proves it records one.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from tests._invisible_windows import keep_off_screen

pytestmark = pytest.mark.qt


class _TopLevelShows(QObject):
    """Every Show of a widget that is its own window, while installed on the application."""

    def __init__(self) -> None:
        super().__init__()
        self.shown: list[str] = []

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt override)
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            text = obj.text() if isinstance(obj, QLabel) else ""
            self.shown.append(f"{type(obj).__name__} {obj.objectName()!r} {text!r}")
        return False


@pytest.fixture
def top_level_shows(qt_app):
    catcher = _TopLevelShows()
    qt_app.installEventFilter(catcher)
    try:
        yield catcher
    finally:
        qt_app.removeEventFilter(catcher)


def test_the_catcher_records_an_unparented_widget_made_visible(top_level_shows):
    label = QLabel("control")
    keep_off_screen(label)
    label.setVisible(True)
    try:
        QApplication.processEvents()
        assert any("'control'" in entry for entry in top_level_shows.shown)
    finally:
        label.hide()
        label.deleteLater()


def test_building_every_settings_tab_shows_no_window_of_its_own(top_level_shows, tmp_path):
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    settings = SettingsManager(application="test_transient_windows", storage_base_dir=tmp_path)
    animations = AnimationManager()
    dialog = SettingsDialog(settings, animations)
    try:
        for index in range(len(dialog._tab_keys)):
            dialog._ensure_tab_built(index)
        QApplication.processEvents()
        assert top_level_shows.shown == []
    finally:
        dialog.close()
        dialog.deleteLater()
        animations.stop()
        QApplication.processEvents()
