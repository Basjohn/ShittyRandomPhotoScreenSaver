"""Widget Themes carry an optional card surface material (Card_Surface_Materials.md section 4).

What these bars protect:
- a ``.srwtheme`` may name one of the materials; it comes through the strict reader, and a
  theme that names none has none;
- Style Overrides' baseline defaults to ``theme``: the active theme's material, Normal when
  it names none; an explicit baseline, and a per-widget value, beat it;
- the Style Overrides combo offers Theme first and saves it.
What every shipped theme holds is ``tests/test_ship_theme.py``.
"""
from __future__ import annotations

from dataclasses import replace

import pytest


def _theme(material=None):
    from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME

    return replace(DEFAULT_DARK_WIDGET_THEME, theme_id="widget:test", name="Test", surface_material=material)


def test_a_theme_material_round_trips_and_a_theme_without_one_writes_no_key() -> None:
    from tests._older_theme_files import widget_theme_to_payload
    from ui.widget_theme_io import widget_theme_from_payload

    glass = _theme("Glass")
    assert glass.surface_material == "glass"
    payload = widget_theme_to_payload(glass)
    assert payload["surface_material"] == "glass"
    assert widget_theme_from_payload(payload) == glass
    plain = _theme()
    assert "surface_material" not in widget_theme_to_payload(plain)
    assert widget_theme_from_payload(widget_theme_to_payload(plain)).surface_material is None


@pytest.mark.parametrize("value", ["theme", "inherit", "chrome", 3])
def test_a_theme_file_rejects_anything_but_a_real_material(value) -> None:
    from tests._older_theme_files import widget_theme_to_payload
    from ui.widget_theme_io import WidgetThemeFileError, widget_theme_from_payload

    payload = widget_theme_to_payload(_theme())
    payload["surface_material"] = value
    with pytest.raises(WidgetThemeFileError):
        widget_theme_from_payload(payload)
    with pytest.raises(ValueError):
        _theme(value if isinstance(value, str) else "x")


def test_the_baseline_follows_the_active_theme_and_explicit_values_beat_it() -> None:
    from rendering.quick.widgets.surface_material import (
        resolve_global_surface_material, resolve_surface_material,
    )
    from ui.widget_theme_active import reset_active_widget_theme, set_active_widget_theme

    set_active_widget_theme(_theme("frosted"))
    try:
        assert resolve_global_surface_material({"global": {"surface_material": "theme"}}) == "frosted"
        assert resolve_global_surface_material({}) == "frosted"
        assert resolve_global_surface_material({"global": {"surface_material": "normal"}}) == "normal"
        assert resolve_global_surface_material({"global": {"surface_material": "smoked"}}) == "smoked"
        assert resolve_global_surface_material({"global": {"surface_material": "bogus"}}) == "normal"
        widgets = {"global": {"surface_material": "theme"}, "weather": {"surface_material": "inherit"},
                   "reddit": {"surface_material": "glass"}}
        assert resolve_surface_material(widgets, "weather") == "frosted"
        assert resolve_surface_material(widgets, "reddit") == "glass"
        set_active_widget_theme(_theme(None))
        assert resolve_surface_material(widgets, "weather") == "normal"
    finally:
        reset_active_widget_theme()


def test_style_overrides_offers_theme_first_and_shows_what_is_stored(qt_app, settings_manager) -> None:
    from core.settings.default_contract import require_canonical_default
    from ui.tabs.style_overrides import StyleOverrides

    page = StyleOverrides(settings_manager)
    try:
        assert page.materials["surface_material"].currentData() == require_canonical_default("widgets.global.surface_material")
        for key, combo in page.materials.items():
            assert combo.itemText(0) == "Theme", key
        combo = page.materials["surface_material"]
        for material in ("glass", "theme"):
            combo.setCurrentIndex(combo.findData(material))
            assert settings_manager.get("widgets")["global"]["surface_material"] == material
    finally:
        page.deleteLater()
        qt_app.processEvents()
