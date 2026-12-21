"""A Settings theme with backdrop mode ``off`` paints an opaque window body; the margin outside the edge stays clear.

Defect (operator, 5 Dec 2026, "Matte Graphite [Single]"): mode ``off`` asks for no blur, but the shell surface
(``window.dialog_glass``) is authored below full alpha, so the unblurred desktop showed through the window. The body now
has the shell surface's own colour at full alpha beneath everything; the see-through corners (alpha 1, hit-testing)
are unchanged and a theme with a material is untouched.

Read back from the real dialog (never shown) by rendering it onto a transparent image. The subjects are shipped
themes picked by their backdrop mode and surface alpha, never by name or value.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

pytestmark = pytest.mark.qt

ROOT = Path(__file__).resolve().parents[1]
THEMES = ROOT / "themes"


def _shipped(off: bool) -> Path:
    from ui.settings_theme_io import load_settings_theme_file

    for path in sorted(THEMES.glob("*.srtheme")):
        theme = load_settings_theme_file(path)
        if (theme.backdrop.mode == "off") == off and (not off or theme.window_surface().a < 255):
            return path
    pytest.skip("the shipped catalogue has no such theme for this check")


@pytest.fixture
def manager(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from core.settings.settings_manager import SettingsManager
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.styled_popup import StyledPopup
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", None))
    before = get_active_settings_theme()
    before_widget = get_active_widget_theme()
    manager = SettingsManager(application="off_mode_opaque_body", storage_base_dir=tmp_path)
    manager.set("sources.folders", [str(tmp_path)])
    yield manager
    assert manager.flush(timeout=5.0)
    set_active_widget_theme(before_widget)
    set_active_settings_theme(before)


def _grab(manager, path: Path, *, underlay: bool = True, monkeypatch=None):
    from core.animation import AnimationManager
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_catalog import activate_persisted_settings_theme

    if not underlay:
        monkeypatch.setattr(SettingsDialog, "_opaque_body_underlay", staticmethod(lambda theme: None))
    manager.set("ui.settings_theme_selection", f"file:{path.name}")
    resolution = activate_persisted_settings_theme(manager, THEMES).resolution
    assert not resolution.used_fallback
    dialog = SettingsDialog(manager, AnimationManager())
    try:
        dialog.resize(900, 640)
        QCoreApplication.processEvents()
        dialog._apply_native_backdrop_theme(resolution.entry.theme)  # what showEvent does
        image = dialog.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    finally:
        dialog.close()
        QCoreApplication.processEvents()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
    return resolution.entry.theme, image


def _body_points(image):
    w, h = image.width(), image.height()
    # Title bar, sidebar gap, content gap and the lower body: surfaces the dialog paints translucent.
    return ((w // 2, 6), (w // 2, h - 8), (w - 8, h // 2), (8, h // 2), (w // 2, h // 2))


def test_an_off_theme_body_is_opaque_and_its_corners_stay_see_through(manager, monkeypatch) -> None:
    monkeypatch.setattr('ui.settings_window_edge.system_rounds_corners', lambda: False)     # painted corners: the fallback
    from ui.settings_window_edge import CORNER_OUTSIDE_ALPHA

    theme, image = _grab(manager, _shipped(off=True))
    for x, y in _body_points(image):
        assert image.pixelColor(x, y).alpha() == 255, (x, y, image.pixelColor(x, y).getRgb())
    # The margin outside the rounded edge: the window is still see-through there (alpha 1, not opaque).
    for x, y in ((0, 0), (image.width() - 1, 0), (0, image.height() - 1), (image.width() - 1, image.height() - 1)):
        assert CORNER_OUTSIDE_ALPHA <= image.pixelColor(x, y).alpha() < 255, (x, y)


def test_without_the_opaque_body_the_same_off_theme_shows_the_desktop_through(manager, monkeypatch) -> None:
    """Negative control: the body is translucent exactly where the opaque base does its work."""
    theme, image = _grab(manager, _shipped(off=True), underlay=False, monkeypatch=monkeypatch)
    assert any(image.pixelColor(x, y).alpha() < 255 for x, y in _body_points(image))


def test_a_theme_with_a_material_gets_no_opaque_body() -> None:
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_io import load_settings_theme_file

    material = load_settings_theme_file(_shipped(off=False))
    assert SettingsDialog._opaque_body_underlay(material) is None
    matte = load_settings_theme_file(_shipped(off=True))
    colour = SettingsDialog._opaque_body_underlay(matte)
    surface = matte.window_surface()
    assert (colour.red(), colour.green(), colour.blue(), colour.alpha()) == (surface.r, surface.g, surface.b, 255)
