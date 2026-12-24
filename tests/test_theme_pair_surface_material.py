"""AC-17: a theme's card material has one owner, so a "[Glass]" theme gives Glass cards.

Operator (7 Nov 2026): "[Glass]" and "[Acrylic]" themes give Glass and Acrylic cards. A theme carries it as its
``card.material`` role; the runtime reads only that (Docs/Architecture/Card_Surface_Materials.md section 4). That a
shipped theme's cards and its window have one material is ``tests/test_ship_theme.py``.

What these bars protect:
- end to end on the binder: a shipped theme, made active, gives a card on Theme/Inherit its material; Style Overrides
  still beat it;
- a theme whose window and cards differ keeps a material for each.

Themes are authored content: expected materials are derived from each theme, never pinned.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
THEMES = ROOT / "themes"

def test_the_builtin_pair_stays_the_compiled_normal_fallback() -> None:
    """The compiled Default Dark Widget theme is the runtime fallback and the initial active
    theme; it names no material so the error path and every un-themed start stay Normal."""

    from ui.appearance_catalog import BUILTIN_APPEARANCE
    from ui.appearance_projection import project_appearance

    assert project_appearance(BUILTIN_APPEARANCE)[1].surface_material is None


def _clock_card_material(qt_app, widgets_config: dict) -> str:
    from core.settings.default_contract import require_canonical_default
    from rendering.quick.widgets.family_binder import ClockFamilyAdapter

    adapter = ClockFamilyAdapter()
    model = adapter.presentation_model(
        widget_id="clock", widgets_config=widgets_config,
        shadow_values=require_canonical_default("widgets.shadows"),
        display_identity="screen:a", runtime_generation=1701,
    )
    try:
        return adapter.presentation_card_style(model).surface_material
    finally:
        if hasattr(model, "retire"):
            model.retire()
        qt_app.processEvents()


def _shipped_documents():
    from tools.shipped_themes import shipped_themes

    return [shipped.document for shipped in shipped_themes(THEMES)]


@pytest.mark.parametrize("subject", ["canonical default", "glass", "acrylic"])
def test_a_theme_gives_the_card_its_material_through_the_binder(qt_app, subject) -> None:
    from core.settings.default_contract import require_canonical_default
    from ui.appearance_active import activate_appearance

    default_id = require_canonical_default("appearance.selected_id")
    theme = next((document for document in _shipped_documents()
                  if (document.theme_id == default_id if subject == "canonical default"
                      else document.settings.backdrop.mode == subject)), None)
    if theme is None:
        pytest.skip(f"the shipped catalogue has no {subject} theme")
    expected = theme.settings.backdrop.mode
    if expected == "off":
        pytest.skip(f"{theme.name} names no material")
    activate_appearance(theme)
    on_theme = {"global": {"surface_material": "theme"}, "clock": {"surface_material": "inherit"}}
    assert _clock_card_material(qt_app, on_theme) == expected
    # Style Overrides still win over the theme when not set to Theme.
    overrides = [material for material in ("normal", "smoked") if material != expected]
    assert _clock_card_material(qt_app, {"global": {"surface_material": overrides[0]},
                                         "clock": {"surface_material": "inherit"}}) == overrides[0]
    assert _clock_card_material(qt_app, {"global": {"surface_material": "theme"},
                                         "clock": {"surface_material": overrides[-1]}}) == overrides[-1]


@pytest.mark.parametrize("cards", ["glass", "smoked", None])
def test_a_theme_whose_window_and_cards_differ_keeps_a_material_for_each(cards) -> None:
    """A profile that had two themes apart gets a document with a window from the one and cards from the other; the
    filter finds it by either material."""
    from dataclasses import replace

    from rendering.quick.widgets.surface_material import SURFACE_MATERIAL_LABELS
    from ui.appearance_projection import appearance_from_projections, project_appearance
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, NativeBackdropStyle, Rgba
    from ui.theme_semantics import theme_filter_terms
    from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME

    window = replace(DEFAULT_DARK_SETTINGS_THEME, backdrop=NativeBackdropStyle("mica", Rgba(20, 30, 40, 216)))
    document = appearance_from_projections(window, replace(DEFAULT_DARK_WIDGET_THEME, surface_material=cards),
                                           theme_id="user:mixed", name="Mixed")
    assert document.settings.backdrop.mode == "mica"
    assert project_appearance(document)[1].surface_material == cards
    assert set(theme_filter_terms(document).materials) == {
        SURFACE_MATERIAL_LABELS[name] for name in ("mica", cards or "normal")}
