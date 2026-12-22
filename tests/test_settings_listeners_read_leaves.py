"""The Settings listeners of the widgets store read the leaves they show, and only for a notice that can change them
(camera save stall, ruling C).

With Settings open, every ``widgets.*`` leaf notice (one per saved camera value) made three listeners read the whole
``widgets`` root, a 4 ms deep copy each (``SettingsDialog._on_settings_capability_changed`` and its eligibility check,
``ThemesTab._on_store_changed``). The real SettingsDialog is built the way the settings tests build it (never shown).
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from core.settings.notice_keys import notice_touches
from core.settings.settings_manager import SettingsManager

VIEW_NOTICE = "widgets.spotify_visualizer.shockwave_grid_turn"


def test_notice_touches_the_leaf_its_sections_and_everything():
    leaf = "widgets.global.borders"
    for key in (leaf, "widgets.global", "widgets", "*"):
        assert notice_touches(key, leaf), key
    for key in (VIEW_NOTICE, "widgets.global.borders_x", "widgets.globalx", "ui", "", None):
        assert not notice_touches(key, leaf), key


@pytest.fixture
def dialog(qt_app, tmp_path):
    from core.animation import AnimationManager
    from ui.settings_dialog import SettingsDialog
    manager = SettingsManager(storage_base_dir=tmp_path / "profile")
    built = SettingsDialog(manager, AnimationManager())
    built.isVisible = lambda: False
    QCoreApplication.processEvents()
    built._switch_tab(built._tab_index_for_key("themes"), animate=False)
    QCoreApplication.processEvents()
    yield built, manager
    built.close()
    QCoreApplication.processEvents()
    built.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()
    manager.flush(timeout=5.)


def _themes_tab(dialog):
    from ui.tabs.themes_tab import ThemesTab
    tabs = dialog.findChildren(ThemesTab)
    assert tabs, "the Themes tab was not built"
    return tabs[0]


def _record_reads(manager, monkeypatch):
    reads = []
    original = manager.get

    def get(key, *args, **kwargs):
        reads.append(key)
        return original(key, *args, **kwargs)
    monkeypatch.setattr(manager, "get", get)
    return reads


def test_a_visualizer_leaf_notice_reads_no_widgets_root_and_nothing_else(dialog, monkeypatch):
    built, manager = dialog
    reads = _record_reads(manager, monkeypatch)
    manager.settings_changed.emit(VIEW_NOTICE, 0.25)
    assert reads == []
    # The real write (a saved camera value) is the same.
    manager.set(VIEW_NOTICE, 0.3)
    assert "widgets" not in reads, reads
    assert reads == []


def test_a_notice_they_care_about_still_updates_them(dialog, monkeypatch):
    built, manager = dialog
    tab = _themes_tab(built)
    reads = _record_reads(manager, monkeypatch)

    manager.set("widgets.global.borders", "borderless")
    assert tab.widget_borders_btn.isChecked() is True
    assert "widgets" not in reads, reads
    manager.set("widgets.global.borders", "theme")
    assert tab.widget_borders_btn.isChecked() is False

    manager.set("widgets.family_activation.visualizers", False)
    assert built.visualizers_tab_btn.isEnabled() is False
    assert built._visualizers_tab_eligibility()[0] is False
    manager.set("widgets.family_activation.visualizers", True)
    assert built.visualizers_tab_btn.isEnabled() is True

    seen = []
    from ui import settings_theme_runtime
    monkeypatch.setattr(settings_theme_runtime, "apply_settings_opacity_adjust", seen.append)
    manager.set("widgets.global.settings_opacity_adjust", 0.2)
    assert seen and seen[-1] == pytest.approx(0.2)
    assert "widgets" not in reads, reads
