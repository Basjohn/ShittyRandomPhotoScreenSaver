"""The edge that says on which push button of Settings the keyboard stands (``ui/widgets/keyboard_focus.py``): it comes with a
key and with nothing else."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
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
    assert not _marked(window) and not window.findChildren(_Edge)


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

    carried = set()
    for entry in shipped_themes(THEMES, builtin=True):
        theme = entry.theme
        for (kind, chosen), (_ink, stacks) in FOCUS_GROUNDS.items():
            edge, halo = theme.focus_edge(kind, chosen)
            carried.add(bool(halo.a))
            grounds = [Rgba(halo.r, halo.g, halo.b)] if halo.a else [
                _surface(theme.material_tint(), {name: theme.color(name) for name in stack}, stack, desktop)
                for stack in stacks for desktop in (0, 255)]
            assert min(contrast_ratio(composite_over(edge, ground), ground) for ground in grounds) >= (
                TITLEBAR_STROKE_FLOOR - .05), (entry.name, kind, chosen)
    assert carried == {True, False}
