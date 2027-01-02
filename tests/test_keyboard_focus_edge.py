"""The edge that says on which push button of Settings the keyboard stands (``ui/widgets/keyboard_focus.py``): it comes with a
key and with nothing else."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ui.widgets.keyboard_focus import _Edge, show_keyboard_focus

pytestmark = pytest.mark.qt
THEMES = Path(__file__).resolve().parents[1] / "themes"


def _marked(window: QWidget) -> list[QWidget]:
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return [edge.parentWidget() for edge in window.findChildren(_Edge) if edge.isVisible()]


def _tab(window: QWidget) -> None:
    QTest.keyClick(window.windowHandle(), Qt.Key.Key_Tab)


def _click(window: QWidget, at: QWidget) -> None:
    QTest.mouseClick(window.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     at.mapTo(window, QPoint(6, 6)))


@pytest.fixture
def window(qt_app):
    window = QDialog()
    lines = QVBoxLayout(window)
    window.field, window.buttons = QLineEdit(), [QPushButton(str(number)) for number in range(4)]
    for part in (window.field, *window.buttons):
        lines.addWidget(part)
    show_keyboard_focus(window)
    window.show()
    window.activateWindow()
    QTest.qWait(50)
    assert window.isActiveWindow()
    yield window
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_the_edge_goes_with_the_key(window):
    field, buttons = window.field, window.buttons
    assert window.focusWidget() is field and not _marked(window)
    for button in buttons[:2]:
        _tab(window)
        assert window.focusWidget() is button and _marked(window) == [button]
    buttons[1].resize(buttons[1].width() + 30, buttons[1].height() + 9)
    assert window.findChild(_Edge).size() == buttons[1].size()
    for _ in range(3):
        _tab(window)
    assert window.focusWidget() is field and not _marked(window)                # a field shows it in its own way


def test_a_click_shows_none_takes_one_away_and_still_ends_the_typing(window):
    field, buttons = window.field, window.buttons
    ended = []
    field.editingFinished.connect(lambda: ended.append(True))
    QTest.keyClicks(field, "word")
    _click(window, buttons[2])
    assert ended and window.focusWidget() is buttons[2] and not _marked(window)
    _tab(window)
    assert _marked(window) == [buttons[3]]
    _click(window, buttons[3])
    assert window.focusWidget() is buttons[3] and not _marked(window)


@pytest.mark.parametrize("gone", [lambda button: button.setEnabled(False), lambda button: button.hide()])
def test_where_qt_passes_the_focus_on_after_a_click_there_is_none(window, gone):
    """Qt says Tab there too: a button that its own click switches off would mark its neighbour."""
    _tab(window)
    _click(window, window.buttons[0])
    gone(window.buttons[0])
    assert window.focusWidget() is window.buttons[1] and not _marked(window)


@pytest.mark.parametrize("gone", [lambda button: button.setEnabled(False), lambda button: button.hide()])
def test_a_button_that_is_hidden_or_off_has_none(window, gone):
    _tab(window)
    gone(window.buttons[0])
    assert _marked(window) == [window.buttons[1]] == [window.focusWidget()]
    window.field.setEnabled(False)
    for button in window.buttons[1:]:
        gone(button)
    assert not _marked(window)


@pytest.mark.parametrize("key", [Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta])
def test_a_key_that_only_holds_another_is_no_use_of_the_keyboard(window, key):
    _tab(window)
    _click(window, window.buttons[0])
    QTest.keyClick(window.windowHandle(), key)
    window.buttons[0].setEnabled(False)
    assert window.focusWidget() is window.buttons[1] and not _marked(window)


def test_a_folding_head_has_the_edge_and_a_slider_the_look_of_the_one_moved_last(window):
    from PySide6.QtWidgets import QSlider

    from ui.widgets.continuous_border import BucketToggle
    head, slider = BucketToggle(), QSlider(Qt.Orientation.Horizontal)
    for part in (head, slider):
        window.layout().addWidget(part)
    head.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    QCoreApplication.processEvents()                                            # it shows them only then
    QWidget.setTabOrder(window.buttons[-1], head)
    QWidget.setTabOrder(head, slider)
    window.buttons[-1].setFocus()
    _tab(window)
    assert window.focusWidget() is head and _marked(window) == [head]
    _tab(window)
    assert window.focusWidget() is slider and not _marked(window) and slider.property("lastMoved")


def test_a_swatch_is_reached_and_opened_by_key_and_marked_in_its_own_shape(window, monkeypatch):
    from ui.styled_popup import ColorSwatchButton, StyledColorPicker
    asked, told, new = [], [], QColor(1, 2, 3)
    monkeypatch.setattr(StyledColorPicker, "get_color", lambda *said: asked.append(said) or new)
    swatch = ColorSwatchButton(QColor(200, 30, 30))
    swatch.color_changed.connect(told.append)
    window.layout().addWidget(swatch)
    QCoreApplication.processEvents()
    QWidget.setTabOrder(window.buttons[-1], swatch)
    _click(window, swatch)
    assert len(asked) == 1 and not _marked(window)                              # the pointer leaves no mark
    window.buttons[-1].setFocus()
    _tab(window)
    assert window.focusWidget() is swatch and _marked(window) == [swatch]
    QTest.keyClick(window.windowHandle(), Qt.Key.Key_Space)
    QTest.keyClick(window.windowHandle(), Qt.Key.Key_Return)
    assert len(asked) == 3 and told[-1] == new == swatch.color()


@pytest.mark.parametrize("fill", ("edge", "black", "white"))
def test_the_mark_on_a_swatch_is_seen_on_any_colour(window, fill):
    """Also on its own: there the shadow around it says where it is."""
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.styled_popup import ColorSwatchButton
    edge = QColor(*get_active_settings_theme().focus_edge("swatch", False)[0].as_tuple()[:3])
    swatch = ColorSwatchButton(edge if fill == "edge" else QColor(fill))
    window.layout().addWidget(swatch)
    QCoreApplication.processEvents()
    QWidget.setTabOrder(window.buttons[-1], swatch)
    window.buttons[-1].setFocus()
    rest = _drawn(swatch)
    _tab(window)
    changed = np.abs(_drawn(swatch) - rest).reshape(rest.shape[0], -1, 3).max(axis=2)
    middle = changed[:, changed.shape[1] // 2]
    assert middle[:middle.size // 2].max() > 60 and middle[middle.size // 2:].max() > 60


def _drawn(button) -> np.ndarray:
    QCoreApplication.processEvents()
    image = button.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width() * 3].astype(int)


@pytest.mark.parametrize("chosen", (False, True))
def test_the_edge_is_one_line_inside_the_button_and_the_only_thing_that_changes(window, chosen):
    """28 Dec: Qt still drew its own box around the words, so a button had three lines."""
    from ui.settings_theme import _build_settings_root_stylesheet
    from ui.settings_theme_runtime import get_active_settings_theme
    theme = get_active_settings_theme()
    window.setStyleSheet(_build_settings_root_stylesheet(theme))
    button = window.buttons[0]
    button.setCheckable(True)
    button.setChecked(chosen)
    button.setText("")                                                          # its words are not what is asked
    button.setFixedSize(160, 60)
    rest = _drawn(button)
    _tab(window)
    changed = np.abs(_drawn(button) - rest).reshape(rest.shape[0], -1, 3).max(axis=2) > 12
    middle = changed[:, changed.shape[1] // 2]
    lines = np.flatnonzero(np.diff(np.concatenate(([0], middle.astype(int), [0]))) == 1)
    assert len(lines) == 2 and lines[0] >= 4                                    # one above, one below, clear of the border
    assert not changed[lines[0] + 4:lines[1] - 1, 20:-20].any()                 # and nothing between them
    ours = tuple(theme.focus_edge("button", chosen)[0].as_tuple()[:3])
    seen = _drawn(button).reshape(rest.shape[0], -1, 3)[lines[0] + 1, changed.shape[1] // 2]
    assert max(abs(int(a) - b) for a, b in zip(seen, ours)) < 40


def test_a_window_that_opens_has_none_and_one_that_comes_back_has_its_own_again(window):
    _tab(window)
    over = QDialog(window)
    first = QPushButton("first", over)
    show_keyboard_focus(over)
    over.show()
    over.activateWindow()
    QTest.qWait(50)
    assert over.focusWidget() is first and not _marked(over)
    over.close()
    window.activateWindow()
    QTest.qWait(50)
    assert _marked(window) == [window.buttons[0]]
    _click(window, window.buttons[2])
    QTest.keyClick(window.windowHandle(), Qt.Key.Key_Alt)                       # as Alt+Tab begins
    over.show()
    over.activateWindow()
    QTest.qWait(50)
    over.close()
    window.activateWindow()
    QTest.qWait(50)
    assert window.focusWidget() is window.buttons[2] and not _marked(window)
    over.deleteLater()


def test_the_real_settings_and_its_popups_show_it(tmp_path, qt_app):
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog
    from ui.styled_popup import StyledPopup
    from ui.widgets.window_button import WindowButton

    manager = SettingsManager(application="keyboard_focus", storage_base_dir=tmp_path)
    manager.set("sources.folders", [str(tmp_path)])
    dialog = SettingsDialog(manager)
    popup = StyledPopup(dialog, "Title", "Words", buttons=[("Yes", "yes"), ("No", "no")])
    try:
        dialog.show()
        dialog.activateWindow()
        QTest.qWait(50)
        assert not _marked(dialog)
        seen = set()
        for _ in range(12):
            _tab(dialog)
            at = dialog.focusWidget()
            wanted = isinstance(at, QPushButton) and not isinstance(at, WindowButton)       # those draw their own
            assert _marked(dialog) == ([at] if wanted else [])
            seen.add(type(at))
        assert {WindowButton, type(dialog.tab_buttons[0])} <= seen
        _click(dialog, dialog.tab_buttons[1])
        assert not _marked(dialog)
        popup.show()
        popup.activateWindow()
        QTest.qWait(50)
        assert not _marked(popup)
        _tab(popup)
        assert _marked(popup) == [popup.focusWidget()]
    finally:
        popup.close()
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert manager.flush(timeout=5.0)


def test_the_edge_is_seen_on_every_fill_in_every_shipped_theme():
    """At WCAG's least for things that are not text: on the fill itself, or on the tight shadow that carries it there."""
    from tools.shipped_themes import shipped_themes
    from ui.settings_surface_composition import FOCUS_GROUNDS, TITLEBAR_STROKE_FLOOR, _surface
    from ui.settings_theme_spec import Rgba
    from ui.theme_semantics import composite_over, contrast_ratio

    def painted(theme, role):
        """A popup's body is painted solid; every other fill lets through what it says."""
        color = theme.derived_color(role[1:]) if role.startswith("@") else theme.color(role)
        return Rgba(*color.as_tuple()[:3]) if role in ("popup.container.surface", "color_picker.window") else color

    carried = set()
    for entry in shipped_themes(THEMES, builtin=True):
        theme = entry.theme
        for (kind, chosen), (_ink, stacks) in FOCUS_GROUNDS.items():
            edge, halo = theme.focus_edge(kind, chosen)
            carried.add(bool(halo.a))
            grounds = [Rgba(halo.r, halo.g, halo.b)] if halo.a else [
                _surface(theme.material_tint(), {name: painted(theme, name) for name in stack}, stack, desktop)
                for stack in stacks for desktop in (0, 255)]
            assert min(contrast_ratio(composite_over(edge, ground), ground) for ground in grounds) >= (
                TITLEBAR_STROKE_FLOOR - .05), (entry.name, kind, chosen)
    assert carried == {True, False}


def test_a_circle_tick_has_the_edge_for_the_keyboard_and_not_after_a_click(window):
    from PySide6.QtWidgets import QCheckBox

    ring, plain = QCheckBox("ring"), QCheckBox("plain")
    ring.setProperty("circleIndicator", True)
    for part in (ring, plain):
        window.layout().addWidget(part)
    QCoreApplication.processEvents()                                            # it shows them only then
    QWidget.setTabOrder(window.buttons[-1], ring)
    QWidget.setTabOrder(ring, plain)
    window.buttons[-1].setFocus()
    _tab(window)
    assert window.focusWidget() is ring and _marked(window) == [ring]
    _tab(window)
    assert window.focusWidget() is plain and not _marked(window)
    _click(window, ring)
    assert window.focusWidget() is ring and not _marked(window)


@pytest.mark.parametrize("make", ["popup", "colour dialog"])
def test_a_popups_main_button_is_marked_as_a_chosen_main_button(qt_app, monkeypatch, make):
    """Its fill is the chosen one, so the marker is the edge held for it (the colour dialog's OK is Qt's own button)."""
    from PySide6.QtWidgets import QDialogButtonBox
    import ui.settings_theme_spec as spec
    from ui.styled_popup import StyledPopup, _ColorPickerDialog
    from ui.widgets.outlined_button import OutlinedButton

    if make == "popup":
        popup = StyledPopup(None, "Title", "Words", buttons=[("No", "no"), ("Yes", "yes")], default_button_index=1)
        main = next(button for button in popup.findChildren(OutlinedButton) if button.main)
    else:
        popup = _ColorPickerDialog(QColor("red"), None, "Colour", True)
        main = popup.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    asked, real = [], spec.SettingsThemeSpec.focus_edge
    try:
        popup.show()
        popup.activateWindow()
        QTest.qWait(50)
        for _ in range(80):
            if popup.focusWidget() is main and _marked(popup) == [main]:
                break
            _tab(popup)
        assert popup.focusWidget() is main
        monkeypatch.setattr(spec.SettingsThemeSpec, "focus_edge",
                            lambda self, kind, chosen: asked.append((kind, chosen)) or real(self, kind, chosen))
        popup.grab()
        assert ("main", True) in asked
    finally:
        popup.close()
        popup.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
