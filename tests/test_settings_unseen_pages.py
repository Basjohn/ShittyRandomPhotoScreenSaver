"""A theme change leaves the pages of Settings that nobody sees; each is in the last theme before its first frame.

The real dialog, shown (on the tests' own desktop), on a test-owned profile; the themes are Default Dark in other inks.
"""
from __future__ import annotations

import gc
import weakref
from dataclasses import replace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QToolTip, QWidget

from core.settings.settings_manager import SettingsManager
from ui import settings_unseen
from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba

pytestmark = pytest.mark.qt
RED, GREEN = Rgba(231, 24, 24, 255), Rgba(24, 201, 24, 255)


def _in_ink(ink: Rgba):
    """Default Dark with every word in ``ink``."""
    words = {role: ink for role in DEFAULT_DARK_SETTINGS_THEME.colors if role.startswith("text.")}
    return replace(DEFAULT_DARK_SETTINGS_THEME, name=f"Ink {ink}",
                   colors={**DEFAULT_DARK_SETTINGS_THEME.colors, **words})


def _ink(label: QLabel) -> tuple[int, int, int]:
    return label.palette().color(label.foregroundRole()).getRgb()[:3]


def _change_to(ink: Rgba) -> tuple[int, int, int]:
    """The ink of words from now on (the theme keeps them readable on its panels)."""
    set_active_settings_theme(_in_ink(ink))
    return get_active_settings_theme().color("text.primary").as_tuple()[:3]


@pytest.fixture
def dialog(tmp_path):
    QApplication.instance() or QApplication([])
    from ui.settings_dialog import SettingsDialog
    before, tips = get_active_settings_theme(), QToolTip.font()
    manager = SettingsManager(application="unseen_pages", storage_base_dir=tmp_path)
    manager.set("sources.folders", [str(tmp_path)])
    manager.set("ui.window_motion.fade", False)
    manager.set("ui.window_motion.slide", False)
    window = SettingsDialog(manager)
    window._start_background_tab_hydration = lambda: None
    window.show()
    for key in ("themes", "display", "accessibility"):
        window._switch_tab(window._tab_index_for_key(key))
        QCoreApplication.processEvents()
    held = [window]
    del window
    yield held
    for window in held:
        window.close()
        window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert manager.flush(timeout=5.0)
    set_active_settings_theme(before)
    QToolTip.setFont(tips)


def _title(page) -> QLabel:
    return next(label for label in page.findChildren(QLabel) if label.text())


def _inks_painted(label: QLabel, show) -> list[tuple[int, int, int]]:
    """The ink of ``label`` at each of its frames from ``show()`` on."""
    inks = []

    class Frames(QObject):
        def eventFilter(self, _watched, event) -> bool:  # noqa: N802
            if event.type() == QEvent.Type.Paint:
                inks.append(_ink(label))
            return False

    frames = Frames()
    label.installEventFilter(frames)
    show()
    for _ in range(5):
        QCoreApplication.processEvents()
    label.removeEventFilter(frames)
    return inks


def test_a_hidden_page_takes_the_last_of_two_themes_before_its_first_frame(dialog):
    window = dialog[0]
    tab = window.display_tab
    seen, hidden = _title(window.accessibility_tab), _title(tab)
    red = _change_to(RED)
    assert _ink(seen) == red, "the open page changes at once"
    assert _ink(hidden) != red, "nobody sees this page, and it was restyled all the same"
    green = _change_to(GREEN)
    painted = _inks_painted(hidden, lambda: window._switch_tab(window._tab_index_for_key("display")))
    assert painted and set(painted) == {green}

    section = next(page for page in tab._section_pages if page.isHidden())
    words = _title(section)
    painted = _inks_painted(words, lambda: tab._on_section_changed(tab._section_pages.index(section)))
    assert painted and set(painted) == {green}, "a page inside the page"


def test_a_page_shown_by_somebody_who_does_not_know_it_waited_is_in_the_theme_too(dialog):
    window = dialog[0]
    section = next(page for page in window.accessibility_tab._section_pages if page.isHidden())
    red = _change_to(RED)
    painted = _inks_painted(_title(section), lambda: section.setVisible(True))
    assert painted and set(painted) == {red}


def test_a_dialog_closed_with_pages_still_left_goes_and_a_later_change_is_quiet(dialog):
    window = dialog.pop()
    _change_to(RED)
    assert settings_unseen.is_left(window.display_tab)
    page, gone = weakref.ref(window.display_tab), []
    window.destroyed.connect(lambda: gone.append(True))
    window.close()
    window.deleteLater()
    del window
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()
    gc.collect()
    assert gone and page() is None
    _change_to(GREEN)


def _light():
    """Default Dark turned round: dark words on light panels, whose words are bolder and whose fields are wider."""
    colors = {role: Rgba(20, 25, 30, 255) if role.startswith("text.") else color
              for role, color in DEFAULT_DARK_SETTINGS_THEME.colors.items()}
    return replace(DEFAULT_DARK_SETTINGS_THEME, name="Light", colors={**colors, "panel.group.surface": Rgba(240, 245, 250, 255)})


@pytest.mark.parametrize("key", ("display", "about"))
def test_a_page_that_comes_back_is_drawn_as_one_that_was_open_all_the_while(dialog, key):
    """Shadows, fonts, widths and pictures: whatever a theme gives an open page."""
    window = dialog[0]
    index = window._tab_index_for_key(key)
    window._switch_tab(index)
    QCoreApplication.processEvents()
    page = window.content_stack.widget(index)
    old = page.grab().toImage()
    window._switch_tab(window._tab_index_for_key("accessibility"))
    set_active_settings_theme(_light())
    window._switch_tab(index)

    def fonts():
        return [widget.font().toString() for widget in page.findChildren(QWidget) if widget.isVisible()]
    at_once = fonts()                       # a moment later the shadows' watcher would mend them, a frame too late

    def drawn():
        for _ in range(5):
            QCoreApplication.processEvents()
        return page.grab().toImage()
    back = drawn()
    assert at_once == fonts()
    set_active_settings_theme(_light(), force_refresh=True)
    assert back != old and back == drawn()


def test_what_is_born_after_a_change_still_gets_its_shadow(dialog):
    window = dialog[0]
    _change_to(RED)
    window._switch_tab(window._tab_index_for_key("display"))
    button = QPushButton("New", window.display_tab)
    button.show()
    QCoreApplication.processEvents()
    assert button.property("settingsShadowWatcherInstalled")
