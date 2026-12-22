"""A plain visit to the Themes page writes no setting and changes no effective theme (plan, "Live settings: boundaries":
"Exercise a plain Theme-page visit through the real dialog"). The page is opened, left and the dialog closed (its
tabs' close-time saves included); the store's own change record may hold only the dialog's view state (``ui.*``: the
last tab, the tab state, the geometry), which has no runtime consumer, and both active themes stay unchanged.

The real SettingsDialog, never shown, over a test-owned store. Control: one click on the page is recorded.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest

from core.settings.settings_manager import SettingsManager

pytestmark = pytest.mark.qt


@pytest.fixture
def dialog(qt_app, tmp_path):
    from core.animation import AnimationManager
    from ui.settings_dialog import SettingsDialog

    manager = SettingsManager(application=f"theme_visit_{tmp_path.name}", storage_base_dir=tmp_path / "profile")
    manager.set("sources.folders", [str(tmp_path)])
    built = SettingsDialog(manager, AnimationManager())
    built.isVisible = lambda: False
    QCoreApplication.processEvents()
    QTest.qWait(200)
    written: list[str] = []
    remove = manager.observe_store_changes(lambda keys, _previous: written.extend(keys))
    assert remove is not None
    try:
        yield built, manager, written
    finally:
        remove()
        built._closing = True
        built.close()
        QCoreApplication.processEvents()
        built.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        assert manager.flush(timeout=5.0)


def _themes():
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.widget_theme_active import get_active_widget_theme

    return get_active_settings_theme(), get_active_widget_theme()


def _visit_themes(built):
    start = built.content_stack.currentIndex()
    built._switch_tab(built._tab_index_for_key("themes"), animate=False)
    QCoreApplication.processEvents()
    QTest.qWait(400)                                  # past the tabs' coalesced save
    built._switch_tab(start, animate=False)
    QCoreApplication.processEvents()
    QTest.qWait(400)


def test_a_plain_themes_page_visit_and_close_write_only_view_state_and_keep_the_themes(dialog):
    built, _manager, written = dialog
    themes = _themes()
    _visit_themes(built)
    built.close()                                     # the built tabs' close-time saves
    QCoreApplication.processEvents()
    from core.settings.session_changes import keys_needing_runtime_rebuild

    assert keys_needing_runtime_rebuild(written) == [], written
    assert all(key.startswith("ui.") for key in written), written
    assert _themes() == themes


def test_control_a_click_on_the_themes_page_is_recorded(dialog):
    from ui.tabs.themes_tab import ThemesTab

    built, _manager, written = dialog
    _visit_themes(built)
    (tab,) = built.findChildren(ThemesTab)
    tab.widget_borders_btn.click()
    QCoreApplication.processEvents()
    QTest.qWait(400)
    from core.settings.session_changes import keys_needing_runtime_rebuild

    assert keys_needing_runtime_rebuild(written) == ["widgets.global"], written
