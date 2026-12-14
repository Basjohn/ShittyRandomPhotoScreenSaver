"""Permanent contract against the rejected Sep 2026 card-material mechanisms.

The Sep 2026 Qt Quick Glass/Acrylic experiment (a captured/layered wallpaper,
per-card material Loader/mask trees, material state in Widget Theme files) stays
gone. Card surface materials returned on 6 Nov 2026 through a different design
(``Docs/Architecture/Card_Surface_Materials.md``): one per-display backdrop that
reads the already-drawn frame, owned by ``SurfaceBackdropOwner``; its own
contract lives in ``tests/test_surface_materials.py``. Settings-window
Glass/Acrylic remain a separate native QWidget theme concern.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_material_only_qml_components_are_gone() -> None:
    assert not (QML / "CardMaterialBackdrop.qml").exists()
    assert not (QML / "OverlayCardMaterialMask.qml").exists()


def test_display_background_is_direct_and_has_no_material_capture_layer() -> None:
    scene = _text(QML / "DisplayScene.qml")
    controller = _text(ROOT / "rendering" / "quick" / "scene_controller.py")
    presenter = _text(ROOT / "rendering" / "quick" / "display_presenter.py")
    frame_pacer = _text(ROOT / "rendering" / "quick" / "frame_pacer.py")

    for forbidden in (
        "cardMaterial",
        "CardMaterial",
        "materialBackdrop",
        "materialConsumer",
        "backgroundPresentationHost",
    ):
        assert forbidden not in scene
    # No capture of the background or the cards: the PAUSED Motion Trail's capture of its own art is the one admitted.
    from tests._display_scene_captures import scene_capture_violations

    assert scene_capture_violations(scene) == []
    assert "BackgroundRenderItem(\n            root," in controller
    assert "set_card_material_mode" not in controller
    assert "describe_card_material_state" not in controller
    assert "get_active_widget_material_mode" not in presenter
    assert "layered_background" not in frame_pacer


def test_card_shells_keep_the_plain_rgba_fill_for_normal() -> None:
    card = _text(QML / "OverlayCard.qml")
    widget = _text(QML / "OverlayWidget.qml")
    visualizer = _text(QML / "VisualizerPresentation.qml")
    context = _text(QML / "ContextMenu.qml")
    host = _text(ROOT / "rendering" / "quick" / "widgets" / "host.py")

    # Normal is today's RGBA fill; a material replaces only the fill, never the border.
    assert 'color: card.surfaceMaterialActive ? "transparent" : card.backgroundColor' in card
    assert "materialMode" not in card
    assert "cardMaterialMode" not in widget
    assert "cardMaterialMode" not in visualizer
    assert "materialSurfaceTint" not in context
    assert "material_mask" not in host
    assert "card_material" not in host


def test_widget_theme_schema_is_colour_only_v3() -> None:
    spec = _text(ROOT / "ui" / "widget_theme_spec.py")
    io = _text(ROOT / "ui" / "widget_theme_io.py")
    runtime = _text(ROOT / "ui" / "widget_theme_runtime.py")
    selection = _text(ROOT / "ui" / "widget_theme_selection.py")
    compatibility = _text(ROOT / "core" / "settings" / "widget_theme_input_compat.py")
    active = _text(ROOT / "ui" / "widget_theme_active.py")

    assert "WIDGET_THEME_SCHEMA_VERSION = 3" in spec
    for source in (spec, io, runtime, selection, active):
        assert "default_card_material_mode" not in source
        assert "card_material_override" not in source
        assert "effective_card_material_mode" not in source
    # Old material-bearing profile/SST/QSettings input remains a bounded
    # compatibility concern, but only at persisted-input boundaries. Current
    # Widget Theme selection/runtime/file I/O must not know those names.
    assert compatibility.count('"card_material_override"') == 1
    assert compatibility.count('"default_card_material_mode"') == 1
    assert "effective_card_material_mode" not in compatibility
    assert "get_active_widget_material_mode" not in active

def test_style_overrides_keep_colour_and_border_width_controls_but_no_surface_style() -> None:
    source = _text(ROOT / "ui" / "tabs" / "widgets_tab_defaults.py")
    # Control ownership is the contract. Human-facing row captions are free to change.
    assert "tab.widget_card_surface_btn = ColorSwatchButton(" in source
    assert "tab.widget_card_border_btn = ColorSwatchButton(" in source
    assert "tab.card_border_width_spin = QSpinBox()" in source
    assert "widget_surface_style_combo" not in source


def test_widget_mirrors_are_strict_colour_only_v3_with_clean_names_and_filenames() -> None:
    paths = tuple((ROOT / "themes" / "widgets").glob("*.srwtheme"))
    # Widget mirrors are optional and authored; validate any present, never a
    # required fixed correspondence/count to a mutable Settings-theme catalogue.
    for path in paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["schema_version"] == 3, path.name
        assert "default_card_material_mode" not in payload, path.name
        from ui.settings_theme_spec import strip_material_tag
        assert strip_material_tag(payload["name"]) == payload["name"].strip(), path.name
        assert strip_material_tag(path.stem) == path.stem, path.name


def test_only_preexisting_local_image_multieffects_remain() -> None:
    allowed = {
        "AbandonmentIssuesPresentation.qml",
        "AchievementPulsePresentation.qml",
        # 09265956: BrandedHeader's logo effect moved into the one shared
        # light-theme soft-shadow profile (Contracts: Shadow authority).
        "SoftShadowEffect.qml",
        "FriendPulsePresentation.qml",
        "MediaPresentation.qml",
        # ba2c11ef: story artwork adopted the same local rounded-mask
        # artwork-frame contract (static layers, enabled only while visible).
        "FeedPresentation.qml",
        "GamesYouFollowPresentation.qml",
        # Expanded Visualizer M3b: Now Playing's artwork takes the same local
        # rounded-mask artwork-frame contract (Contracts: rounded artwork frames).
        "ExpandedVisualizerOverlays.qml",
        # d36f0950a: the pause glow (Pause_Controls decision 13) blurs PAUSED's
        # own label and border in place; no backdrop, card or captured frame.
        "DisplayScene.qml",
    }
    found = set()
    for path in QML.glob("*.qml"):
        text = _text(path)
        if "MultiEffect" in text and not path.name in {"ShadowedText.qml", "Separator.qml"}:
            # Ignore explanatory comments in the two explicitly no-effect helpers.
            found.add(path.name)
    assert found == allowed
    for path in QML.glob("*.qml"):
        text = _text(path)
        code = re.sub(r"//.*?$", "", text, flags=re.MULTILINE)
        uses_qtquick_effect_type = "MultiEffect" in code or "RectangularShadow" in code
        has_effects_import = "import QtQuick.Effects" in code
        # QtQuick.Effects is still required by the accepted cached RectangularShadow
        # card/menu/header shadows. The rollback rejects backdrop/card MultiEffect,
        # not the module import needed by those pre-existing local shadow primitives.
        assert has_effects_import is uses_qtquick_effect_type, path.name


def test_settings_native_backdrops_remain_separate_and_supported() -> None:
    settings_spec = _text(ROOT / "ui" / "settings_theme_spec.py")
    settings_dialog = _text(ROOT / "ui" / "settings_dialog.py")
    from ui.settings_theme_spec import NATIVE_BACKDROP_MODES
    assert "NATIVE_BACKDROP_MODES = frozenset(" in settings_spec
    assert {"off", "acrylic", "glass"} <= NATIVE_BACKDROP_MODES
    assert "Acrylic" in settings_dialog
    assert "Glass" in settings_dialog
