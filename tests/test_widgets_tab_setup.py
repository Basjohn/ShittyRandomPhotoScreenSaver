"""Widgets SETUP subtab: application-level family capability activation (Phase E2).

Proves the SETUP page lists families, toggles application-level *activation*
(distinct from per-instance ``enabled``), persists it, hides/shows the family's
settings pill live, and preserves stored configuration across deactivation.
"""
from __future__ import annotations
from tests._invisible_windows import keep_off_screen  # real but never on screen

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.capability_activation import is_widget_family_activated
from rendering.widget_descriptors import (
    get_widget_family_descriptor,
    get_widget_family_descriptors,
    get_widget_settings_section_descriptor,
    get_widget_settings_section_descriptors,
)
from ui.tabs.widgets_tab import WidgetsTab
from core.settings.stored_values import thaw


def _make_tab(settings_manager, **kw):
    return WidgetsTab(settings_manager, lazy_sections=True, **kw)


def _family_pill(tab, family):
    descriptor = get_widget_settings_section_descriptor(
        family.settings_section_id, get_widget_settings_section_descriptors()
    )
    return getattr(tab, descriptor.button_attr_name, None)


def test_setup_module_grid_is_responsive(qt_app, settings_manager):
    tab = _make_tab(settings_manager)
    try:
        tab.resize(1000, 700)
        keep_off_screen(tab)
        tab.show()
        qt_app.processEvents()
        cbs = list(tab._family_activation_checkboxes.values())
        # Every module row is actually laid out (not clipped to an empty frame).
        assert all(c.width() > 0 and c.height() > 0 for c in cbs)
        # At a wide width, at least two modules share the first row (>=2 columns).
        first_row_y = min(c.y() for c in cbs)
        first_row = [c for c in cbs if c.y() == first_row_y]
        assert len(first_row) >= 2
        assert not tab._setup_container.isHidden()
    finally:
        tab.hide()
        tab.deleteLater()


def test_setup_is_default_landing_and_lists_families(qt_app, settings_manager):
    tab = _make_tab(settings_manager)
    try:
        # SETUP is the default landing page and is built.
        assert tab._widget_section_index("setup") == 0
        assert hasattr(tab, "_setup_container")
        # One activation checkbox per available family, with tooltips.
        families = get_widget_family_descriptors()
        assert set(tab._family_activation_checkboxes) == {f.family_id for f in families}
        widgets_cfg = settings_manager.get("widgets", {})
        for family in families:
            cb = tab._family_activation_checkboxes[family.family_id]
            assert cb.isChecked() is is_widget_family_activated(
                widgets_cfg, family.family_id
            )
            if family.description:
                assert cb.toolTip() == family.description
    finally:
        tab.deleteLater()


def test_system_stats_is_activated_and_has_a_visible_pill_while_member_is_off(
    qt_app,
    settings_manager,
):
    tab = _make_tab(settings_manager)
    try:
        family = get_widget_family_descriptor("system_stats")
        assert family is not None
        widgets_cfg = settings_manager.get("widgets", {})
        assert tab._family_activation_checkboxes["system_stats"].isChecked() is (
            is_widget_family_activated(widgets_cfg, "system_stats")
        )
        pill = _family_pill(tab, family)
        assert pill is not None and pill.isHidden() is False

        # System Stats member enablement is a mutable product default; the test
        # follows canonical authority rather than freezing today's OFF policy.
        assert settings_manager.get("widgets.system_stats.enabled") is bool(
            require_canonical_default("widgets.system_stats.enabled")
        )
        assert not hasattr(tab, "system_stats_enabled")
    finally:
        tab.deleteLater()


def test_formerly_hidden_system_stats_profile_migrates_to_visible_pill(
    qt_app,
    settings_manager,
):
    widgets = thaw(settings_manager.get("widgets", {}))
    widgets["family_activation"]["system_stats"] = False
    widgets["system_stats"]["enabled"] = False
    settings_manager.set("widgets", widgets)
    settings_manager._settings.update_metadata(widget_capability_schema_version=0)

    settings_manager._run_persisted_widget_capability_schema_migrations()
    tab = _make_tab(settings_manager)
    try:
        family = get_widget_family_descriptor("system_stats")
        assert family is not None
        # EXACT-VALUE INVARIANT: widget capability schema v1 repairs the old
        # launch-gated System Stats false bit to True exactly once. This is a
        # persisted-profile migration signature, not the fresh-user default.
        assert tab._family_activation_checkboxes["system_stats"].isChecked() is True
        pill = _family_pill(tab, family)
        assert pill is not None and pill.isHidden() is False
        # TEST INPUT, NOT A DEFAULT GOLDEN: this migration fixture explicitly
        # seeded the member disabled above; migration must preserve member state.
        assert settings_manager.get("widgets.system_stats.enabled") is False
    finally:
        tab.deleteLater()


def test_deactivating_family_persists_and_hides_pill(qt_app, settings_manager):
    widgets_cfg = thaw(settings_manager.get("widgets", {}))
    activation = dict(widgets_cfg.get("family_activation", {}))
    activation.update({"clocks": True, "weather": True})
    widgets_cfg["family_activation"] = activation
    settings_manager.set("widgets", widgets_cfg)
    tab = _make_tab(settings_manager)
    try:
        clocks = next(f for f in get_widget_family_descriptors() if f.family_id == "clocks")
        pill = _family_pill(tab, clocks)
        assert pill is not None
        assert pill.isHidden() is False  # shown while activated

        tab._family_activation_checkboxes["clocks"].setChecked(False)
        tab._save_settings_now()

        widgets_cfg = settings_manager.get("widgets", {})
        assert is_widget_family_activated(widgets_cfg, "clocks") is False
        # Pill hidden live; other families unaffected.
        assert pill.isHidden() is True
        weather_pill = _family_pill(
            tab, next(f for f in get_widget_family_descriptors() if f.family_id == "weather")
        )
        assert weather_pill.isHidden() is False
    finally:
        tab.deleteLater()


def test_deactivating_current_family_returns_to_setup(qt_app, settings_manager):
    tab = _make_tab(settings_manager, initial_view_state={"subtab_id": "weather"})
    try:
        assert tab._current_subtab == tab._widget_section_index("weather")
        tab._family_activation_checkboxes["weather"].setChecked(False)
        # Selection fell back to SETUP rather than a hidden dead page.
        assert tab._current_subtab == tab._widget_section_index("setup")
    finally:
        tab.deleteLater()


def test_disable_all_then_enable_all_affects_activation_only(qt_app, settings_manager):
    settings_manager.set("widgets", {
        "clock": {"enabled": True, "position": "Top Right"},
        "weather": {"enabled": True, "location": "Berlin"},
    })
    tab = _make_tab(settings_manager)
    try:
        tab._set_all_family_activation(False)
        tab._save_settings_now()
        widgets_cfg = settings_manager.get("widgets", {})
        for family in get_widget_family_descriptors():
            assert is_widget_family_activated(widgets_cfg, family.family_id) is False
        # Per-instance enabled values are NOT touched by activation.
        assert widgets_cfg.get("clock", {}).get("enabled") is True
        assert widgets_cfg.get("weather", {}).get("enabled") is True

        tab._set_all_family_activation(True)
        tab._save_settings_now()
        widgets_cfg = settings_manager.get("widgets", {})
        for family in get_widget_family_descriptors():
            assert is_widget_family_activated(widgets_cfg, family.family_id) is True
        # Stored per-instance config survived the activation round-trip.
        assert widgets_cfg.get("clock", {}).get("enabled") is True
        assert widgets_cfg.get("weather", {}).get("location") == "Berlin"
    finally:
        tab.deleteLater()


def test_deactivated_family_is_not_lazily_built_or_hydrated(qt_app, settings_manager):
    # Persist Weather deactivated with a saved config, then restore navigation
    # onto the weather subtab. Admission must land on SETUP and never build or
    # hydrate the deactivated Weather page.
    settings_manager.set("widgets", {
        "weather": {"enabled": True, "location": "Testville", "font_size": 22},
        "shadows": {"enabled": True, "text_enabled": True, "header_enabled": True},
        "global": {"card_border_width_px": 3},
        "family_activation": {"weather": False},
    })
    tab = _make_tab(settings_manager, initial_view_state={"subtab_id": "weather"})
    try:
        setup_idx = tab._widget_section_index("setup")
        weather_idx = tab._widget_section_index("weather")
        weather = next(f for f in get_widget_family_descriptors() if f.family_id == "weather")

        # Landed on SETUP, not the hidden Weather page.
        assert tab._current_subtab == setup_idx
        assert _family_pill(tab, weather).isHidden() is True

        # Weather page was never built or hydrated, and its controls do not exist.
        assert weather_idx not in tab._subtab_content_built
        assert "weather" not in tab._hydrated_widget_sections
        assert not hasattr(tab, "weather_enabled")

        # Saved Weather config is untouched.
        cfg = thaw(settings_manager.get("widgets", {}))
        assert cfg["weather"]["location"] == "Testville"
        assert cfg["weather"]["font_size"] == 22

        # Reactivate and select Weather -> it now builds AND hydrates preserved config.
        tab._family_activation_checkboxes["weather"].setChecked(True)
        tab._on_subtab_changed(weather_idx)
        qt_app.processEvents()

        assert tab._current_subtab == weather_idx
        assert weather_idx in tab._subtab_content_built
        assert "weather" in tab._hydrated_widget_sections
        assert hasattr(tab, "weather_enabled")
        assert tab.weather_enabled.isChecked() is True
    finally:
        tab.deleteLater()


def test_visualizers_row_present_and_depends_on_media(qt_app, settings_manager):
    tab = _make_tab(settings_manager)
    try:
        assert "visualizers" in tab._family_activation_checkboxes
        vis_cb = tab._family_activation_checkboxes["visualizers"]
        media_cb = tab._family_activation_checkboxes["media"]
        # Media active -> Visualizers toggleable.
        assert media_cb.isChecked() is True
        assert vis_cb.isEnabled() is True

        # Deactivate Media -> Visualizers forced off, disabled.
        media_cb.setChecked(False)
        tab._save_settings_now()
        assert vis_cb.isChecked() is False
        assert vis_cb.isEnabled() is False
        cfg = settings_manager.get("widgets", {})
        assert is_widget_family_activated(cfg, "visualizers") is False
        assert is_widget_family_activated(cfg, "media") is False
        # V7: Visualizers is a top-level Settings tab, not a WidgetsTab settings
        # pill, so there is no WidgetsTab pill to hide here. The family activation
        # + media-dependency invariant above remains the current contract.

        # Reactivate Media -> Visualizers row enabled again but NOT auto-on.
        media_cb.setChecked(True)
        tab._save_settings_now()
        assert vis_cb.isEnabled() is True
        assert vis_cb.isChecked() is False
        assert is_widget_family_activated(settings_manager.get("widgets", {}), "visualizers") is False
    finally:
        tab.deleteLater()


def test_enable_all_and_disable_all_respect_media_visualizers_dependency(qt_app, settings_manager):
    tab = _make_tab(settings_manager)
    try:
        tab._set_all_family_activation(True)
        tab._save_settings_now()
        cfg = settings_manager.get("widgets", {})
        assert is_widget_family_activated(cfg, "media") is True
        assert is_widget_family_activated(cfg, "visualizers") is True

        tab._set_all_family_activation(False)
        tab._save_settings_now()
        cfg = settings_manager.get("widgets", {})
        assert is_widget_family_activated(cfg, "media") is False
        assert is_widget_family_activated(cfg, "visualizers") is False
    finally:
        tab.deleteLater()


def test_generic_family_page_retires_and_rebuilds(qt_app, settings_manager):
    # Representative non-visualizer family (Weather): built -> deactivate retires
    # -> reactivate keeps it unbuilt -> select rebuilds + hydrates preserved config.
    settings_manager.set("widgets", {
        "weather": {"enabled": True, "location": "Testville", "font_size": 22},
        "shadows": {"enabled": True, "text_enabled": True, "header_enabled": True},
        "global": {"card_border_width_px": 3},
    })
    tab = _make_tab(settings_manager, initial_view_state={"subtab_id": "weather"})
    try:
        weather_idx = tab._widget_section_index("weather")
        assert hasattr(tab, "weather_enabled")  # built on initial selection
        assert "weather" in tab._hydrated_widget_sections

        # Deactivate -> SETUP, pill hidden, page retired.
        tab._family_activation_checkboxes["weather"].setChecked(False)
        assert tab._current_subtab == tab._widget_section_index("setup")
        assert not hasattr(tab, "weather_enabled")
        assert weather_idx not in tab._subtab_content_built
        assert "weather" not in tab._hydrated_widget_sections
        # Persisted detail untouched.
        assert settings_manager.get("widgets", {})["weather"]["location"] == "Testville"

        # Reactivate -> pill returns, page still unbuilt.
        tab._family_activation_checkboxes["weather"].setChecked(True)
        weather = get_widget_family_descriptor("weather")
        assert _family_pill(tab, weather).isHidden() is False
        assert not hasattr(tab, "weather_enabled")

        # Select -> rebuild + hydrate preserved values.
        tab._on_subtab_changed(weather_idx)
        qt_app.processEvents()
        assert hasattr(tab, "weather_enabled")
        assert "weather" in tab._hydrated_widget_sections
    finally:
        tab.deleteLater()


def test_reactivation_restores_pill_and_reads_persisted_state(qt_app, settings_manager):
    # A previously deactivated family reads back deactivated, then reactivates.
    settings_manager.set("widgets", {"family_activation": {"gmail": False}})
    tab = _make_tab(settings_manager)
    try:
        gmail = next(f for f in get_widget_family_descriptors() if f.family_id == "gmail")
        assert tab._family_activation_checkboxes["gmail"].isChecked() is False
        assert _family_pill(tab, gmail).isHidden() is True

        tab._family_activation_checkboxes["gmail"].setChecked(True)
        tab._save_settings_now()
        assert _family_pill(tab, gmail).isHidden() is False
        widgets_cfg = settings_manager.get("widgets", {})
        assert is_widget_family_activated(widgets_cfg, "gmail") is True
    finally:
        tab.deleteLater()
