"""Unrelated hydrated-page edits preserve supported, unexposed authored styling."""
import pytest

from ui.tabs.widgets_tab import WidgetsTab


@pytest.fixture
def settings_manager(qt_app, tmp_path):
    from core.settings.settings_manager import SettingsManager

    manager = SettingsManager(organization="SRPSSFocusedTests", application="HiddenWidgetStyle",
                              storage_base_dir=tmp_path / "profile")
    yield manager
    assert manager.flush(timeout=5.)


@pytest.mark.parametrize("page,section,field,value", [
    ("feeds", "feeds_custom_1", "feeds_custom_1_item_limit", 9),
    ("steam", "steam_progress", "steam_progress_font_size", 19),
    ("system_stats", "system_stats", "system_stats_sample_interval_seconds", 25),
])
def test_page_save_preserves_hidden_style_until_explicit_theme_reset(qt_app, settings_manager, page, section, field, value):
    from ui.tabs.style_overrides import reset_widget_colours

    authored = {"color": [23, 45, 67, 210], "bg_color": [67, 45, 23, 170], "border_color": [90, 80, 70, 220]}
    defaults = settings_manager.get_widget_defaults(section)
    assert authored.keys() <= defaults.keys()
    settings_manager.set(f"widgets.{section}", {**defaults, **authored, "retired_probe_field": "kept"})
    settings_manager.set(f"widgets.family_activation.{page}", True)
    tab = None
    try:
        tab = WidgetsTab(settings_manager, lazy_sections=True, initial_view_state={"subtab_id": page})
        getattr(tab, field).setValue(value)
        tab._save_settings_now()
        saved = settings_manager.get(f"widgets.{section}")
        assert {key: saved[key] for key in authored} == authored
        assert saved["retired_probe_field"] == "kept"         # what a page does not know is not its to remove
        # The explicit reset remains authoritative; later saves cannot resurrect
        # the former local colours from cached/unexposed state.
        reset_widget_colours(settings_manager)
        tab.load_from_settings()                          # as the dialog does for a reset
        tab._save_settings_now()
        saved = settings_manager.get(f"widgets.{section}")
        assert {key: saved[key] for key in authored} == {key: defaults[key] for key in authored}
    finally:
        if tab is not None:
            tab.deleteLater()
            qt_app.processEvents()
