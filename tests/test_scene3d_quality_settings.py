"""The 3D Detail tiers (H2): one resolver over General / family / entry levels, Auto by GPU class,
the retired ``transitions.detail_3d`` promoted once at the input seams, the 3D Settings tab writing
only its own level, and the transition request carrying the resolved tier."""
from __future__ import annotations

import json
import uuid

import pytest

from core.settings.scene3d_detail_input_compat import (
    LEGACY_TRANSITIONS_DETAIL_KEY,
    SCENE3D_TRANSITIONS_DETAIL_KEY,
)
from core.settings.scene3d_quality import (
    SCENE3D_ENTRY_CHOICES,
    SCENE3D_FAMILY_CHOICES,
    SCENE3D_GENERAL_CHOICES,
    classify_gpu,
    resolve_scene3d_tier,
    scene3d_auto_tier,
)
from core.settings.settings_manager import SettingsManager
from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES

DISCRETE = ("NVIDIA Corporation", "NVIDIA GeForce RTX 4090/PCIe/SSE2")


def test_each_level_follows_the_one_above_unless_it_sets_its_own():
    assert SCENE3D_GENERAL_CHOICES[0] == "Auto" and SCENE3D_FAMILY_CHOICES[0] == "General"
    assert SCENE3D_ENTRY_CHOICES[0] == "Auto"
    for general in SCENE3D_DETAIL_NAMES:
        for family in ("General", *SCENE3D_DETAIL_NAMES):
            for entry in ("Auto", *SCENE3D_DETAIL_NAMES):
                section = {"detail": general, "visualizers_detail": family, "shockwave_grid_detail": entry}
                expected = entry if entry != "Auto" else family if family != "General" else general
                assert resolve_scene3d_tier(section, "visualizers", "shockwave_grid", gpu=DISCRETE) == expected
    # Auto at the top resolves by the GPU; families stay independent of each other.
    section = {"detail": "Auto", "transitions_detail": "KAK", "visualizers_detail": "General"}
    assert resolve_scene3d_tier(section, "transitions") == "KAK"
    assert resolve_scene3d_tier(section, "visualizers", gpu=DISCRETE) == scene3d_auto_tier(DISCRETE)
    # A malformed stored value means what its default means: follow the level above.
    section = {"detail": "Ultra", "visualizers_detail": 3, "shockwave_grid_detail": None}
    assert resolve_scene3d_tier(section, "visualizers", "shockwave_grid", gpu=None) == scene3d_auto_tier(None)
    with pytest.raises(ValueError):
        resolve_scene3d_tier({}, "sounds")


@pytest.mark.parametrize(("vendor", "renderer", "kind"), [
    DISCRETE + ("discrete",),
    ("ATI Technologies Inc.", "AMD Radeon RX 7900 XTX", "discrete"),
    ("ATI Technologies Inc.", "AMD Radeon(TM) Graphics", "integrated"),
    ("Intel", "Intel(R) UHD Graphics 770", "integrated"),
    ("Intel", "Intel(R) Arc(TM) Graphics", "integrated"),
    ("Intel", "Intel(R) Arc(TM) A770 Graphics", "discrete"),
    ("Microsoft Corporation", "GDI Generic", "software"),
    ("Mesa", "llvmpipe (LLVM 15.0.7, 256 bits)", "software"),
])
def test_auto_follows_the_gpu_class(vendor, renderer, kind):
    assert classify_gpu(vendor, renderer) == kind
    tier = scene3d_auto_tier((vendor, renderer))
    assert tier in SCENE3D_DETAIL_NAMES
    order = list(SCENE3D_DETAIL_NAMES)
    if kind == "integrated":
        assert order.index(tier) > order.index(scene3d_auto_tier(DISCRETE))
    if kind == "software":
        assert order.index(tier) > order.index(scene3d_auto_tier(("Intel", "Intel(R) UHD Graphics 770")))


def _manager(tmp_path, name: str) -> SettingsManager:
    return SettingsManager(organization="Test", application=f"scene3d_{name}_{uuid.uuid4().hex}",
                           storage_base_dir=tmp_path / name)


def _reload(manager, tmp_path, name):
    return SettingsManager(organization=manager.get_organization_name(),
                           application=manager.get_application_name(), storage_base_dir=tmp_path / name)


@pytest.mark.parametrize(("legacy", "expected"), [
    ("Balanced", "Balanced"), ("Performance", "Performance"),
    ("High", None), ("Ultra", None),       # the old default, and nonsense: follow General
])
def test_a_profile_promotes_the_retired_transitions_tier_once(tmp_path, legacy, expected):
    manager = _manager(tmp_path, "profile")
    canonical = manager.get(SCENE3D_TRANSITIONS_DETAIL_KEY)
    with manager._lock:
        manager._settings.remove(SCENE3D_TRANSITIONS_DETAIL_KEY)
        manager._settings.setValue(LEGACY_TRANSITIONS_DETAIL_KEY, legacy)
        manager._settings.sync()
    reloaded = _reload(manager, tmp_path, "profile")
    assert reloaded.get(SCENE3D_TRANSITIONS_DETAIL_KEY) == (expected or canonical)
    assert reloaded._settings.contains(LEGACY_TRANSITIONS_DETAIL_KEY) is False
    with pytest.raises(KeyError, match="Retired setting key"):
        reloaded.get(LEGACY_TRANSITIONS_DETAIL_KEY)
    again = _reload(reloaded, tmp_path, "profile")                      # idempotent
    assert again.get(SCENE3D_TRANSITIONS_DETAIL_KEY) == (expected or canonical)


def test_a_current_family_tier_wins_over_the_retired_one(tmp_path):
    manager = _manager(tmp_path, "current")
    with manager._lock:
        manager._settings.setValue(SCENE3D_TRANSITIONS_DETAIL_KEY, "KAK")
        manager._settings.setValue(LEGACY_TRANSITIONS_DETAIL_KEY, "Balanced")
        manager._settings.sync()
    assert _reload(manager, tmp_path, "current").get(SCENE3D_TRANSITIONS_DETAIL_KEY) == "KAK"


def test_an_sst_import_promotes_the_retired_tier(tmp_path):
    from core.settings.sst_io import import_from_sst

    manager = _manager(tmp_path, "sst")
    snapshot = tmp_path / "old.sst"
    snapshot.write_text(json.dumps({"snapshot": {"transitions": {"detail_3d": "Performance"}}}), encoding="utf-8")
    assert import_from_sst(manager, str(snapshot), merge=True) is True
    assert manager.get(SCENE3D_TRANSITIONS_DETAIL_KEY) == "Performance"
    assert "detail_3d" not in manager.get("transitions")
    explicit = tmp_path / "both.sst"
    explicit.write_text(json.dumps({"snapshot": {"transitions": {"detail_3d": "Performance"},
                                                 "scene3d": {"transitions_detail": "High"}}}), encoding="utf-8")
    assert import_from_sst(manager, str(explicit), merge=True) is True
    assert manager.get(SCENE3D_TRANSITIONS_DETAIL_KEY) == "High"


def test_a_transition_request_carries_the_tier_resolved_from_the_3d_settings(tmp_path):
    from rendering.quick.transitions.request_resolution import resolve_quick_transition_spec

    manager = _manager(tmp_path, "request")
    transitions = dict(manager.get("transitions"))
    transitions.update({"type": "Exploding Tiles", "random_always": False,
                        "activation": {**dict(transitions.get("activation") or {}), "Exploding Tiles": True}})
    manager.set("transitions", transitions)
    for general, family, expected in (("Balanced", "General", "Balanced"), ("Balanced", "KAK", "KAK")):
        manager.set("scene3d.detail", general)
        manager.set("scene3d.transitions_detail", family)
        spec = resolve_quick_transition_spec(manager)
        assert spec is not None and spec.transition_id == "exploding_tiles"
        assert dict(spec.parameters)["detail"] == expected


@pytest.mark.qt
def test_the_tab_writes_only_its_own_level_and_shows_what_it_stores(qt_app, tmp_path):
    from ui.tabs.scene3d_tab import PAGES, Scene3DTab, scene3d_visualizer_entries

    manager = _manager(tmp_path, "tab")
    tab = Scene3DTab(manager)
    try:
        assert [key for key, _label in PAGES] == ["general", "transitions", "visualizers"]
        entries = dict(scene3d_visualizer_entries())
        assert {"extruded_spectrum", "shockwave_grid"} <= set(entries)
        general, transitions, visualizers = tab._cards[:3]
        assert [card.tier_choice.labels()[0] for card in (general, transitions, visualizers)] == [
            "Auto", "Same as General", "Same as General"]
        assert general.tier_choice.values() == ("Auto", *SCENE3D_DETAIL_NAMES)
        keys = ("detail", "transitions_detail", "visualizers_detail", *(f"{m}_detail" for m in entries))
        before = {key: manager.get(f"scene3d.{key}") for key in keys}
        visualizers.tier_choice._choose(visualizers.tier_choice.values().index("Performance"))
        after = {key: manager.get(f"scene3d.{key}") for key in keys}
        assert after == {**before, "visualizers_detail": "Performance"}      # only its own level is written
        lake = tab.mode_card("shockwave_grid")
        assert lake.tier_choice.value() == "Auto"                              # follows All 3D Visualizers
        lake.tier_choice._choose(lake.tier_choice.values().index("High"))
        assert manager.get("scene3d.shockwave_grid_detail") == "High"
        assert manager.get("scene3d.visualizers_detail") == "Performance"
        tab.show_page("visualizers")
        assert tab._pages["visualizers"].isVisibleTo(tab) and not tab._pages["general"].isVisibleTo(tab)
        # A reload shows what is stored.
        manager.set("scene3d.detail", "KAK")
        tab.load_from_settings()
        assert general.tier_choice.value() == "KAK"
    finally:
        tab.deleteLater()


@pytest.mark.qt
def test_the_page_is_cards_in_a_grid_that_is_two_columns_wide_and_one_narrow(qt_app, tmp_path):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QResizeEvent
    from PySide6.QtWidgets import QApplication

    from ui.tabs.scene3d_tab import SCROLLBAR_BAND, CardGrid, Scene3DTab, scene3d_card_modes

    tab = Scene3DTab(_manager(tmp_path, "grid"))
    try:
        grid = tab._mode_grid
        assert isinstance(grid, CardGrid)
        assert [card.objectName() for card in grid.cards()] == [f"scene3d_card_{m}" for m in scene3d_card_modes()]
        least = grid._card_least_width()
        assert grid.columns_for(2 * least + 16) == 2 and grid.columns_for(2 * least + 15) == 1
        assert grid.columns_for(10) == 1 and grid.columns_for(10_000) == 2
        def resized(width):
            grid.resize(width, 10)          # never shown: the resize event is sent by hand
            QApplication.sendEvent(grid, QResizeEvent(grid.size(), QSize()))
            return grid.columns()

        threshold = 2 * least + 16
        assert resized(threshold + 40) == 2 and resized(least + 40) == 1
        # A scrollbar that appears (or goes) moves the width by less than the band: the columns never flip on it.
        assert resized(threshold) == 2
        assert resized(threshold - SCROLLBAR_BAND // 2) == 2        # the bar appears with two columns: stays two
        assert resized(threshold - SCROLLBAR_BAND - 8) == 1         # clearly too narrow: one
        assert resized(threshold - SCROLLBAR_BAND // 2) == 1        # the bar goes: still one (needs the full width)
        assert resized(threshold) == 2
    finally:
        tab.deleteLater()


def test_an_activation_carries_each_modes_tier_from_the_3d_settings(tmp_path):
    from types import SimpleNamespace

    from core.settings.models import VisualizerSettings
    from engine.display_manager import DisplayManager
    from widgets.spotify_visualizer.config_applier import (
        apply_presentation_vis_mode_kwargs,
        extruded_spectrum_parameters,
        shockwave_grid_parameters,
    )

    manager = _manager(tmp_path, "activation")
    manager.set("scene3d.detail", "Balanced")
    manager.set("scene3d.visualizers_detail", "Performance")
    manager.set("scene3d.shockwave_grid_detail", "KAK")
    display = SimpleNamespace(settings_manager=manager)
    model = VisualizerSettings.from_mapping({}, apply_preset_overlay=False)
    kwargs = {mode: DisplayManager._visualizer_presentation_kwargs(display, model, mode)
              for mode in ("extruded_spectrum", "shockwave_grid", "spectrum")}
    assert kwargs["extruded_spectrum"]["scene3d_detail"] == "Performance"      # follows its family
    assert kwargs["shockwave_grid"]["scene3d_detail"] == "KAK"                 # its own entry
    assert kwargs["spectrum"]["scene3d_detail"] == "Performance"
    for mode, parameters in (("extruded_spectrum", extruded_spectrum_parameters),
                             ("shockwave_grid", shockwave_grid_parameters)):
        # Production installs the mode on the presentation runtime controller
        # before admitting its mode-owned terrain. The isolated fake must obey
        # that same admission contract rather than bypassing the guard.
        host = SimpleNamespace(_view_orbit_motion=None,
                               runtime_controller=SimpleNamespace(mode_id=mode))
        apply_presentation_vis_mode_kwargs(host, kwargs[mode])
        assert parameters(host)["scene3d_detail"] == kwargs[mode]["scene3d_detail"]


@pytest.mark.qt
@pytest.mark.parametrize("mode", ["extruded_bubble", "extruded_spectrum", "shockwave_grid"])
def test_visualizer_quality_views_share_3d_tab_keys_without_changing_art(qt_app, tmp_path, mode):
    from copy import deepcopy
    from PySide6.QtCore import QCoreApplication, QEvent
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from ui.tabs.scene3d_tab import Scene3DTab
    from ui.tabs.visualizers_tab import VisualizersTab

    manager = _manager(tmp_path, "shared_views")
    config = deepcopy(manager.get("widgets.spotify_visualizer"))
    config.update(mode=mode, enabled=True, visualizers_enabled=True,
                  mode_activation=build_visualizer_mode_activation([mode]))
    manager.set("widgets.spotify_visualizer", config)
    page = Scene3DTab(manager)
    visualizers = VisualizersTab(manager)
    visualizers._select_mode_page(mode)
    controls = getattr(visualizers, f"_{mode}_quality_controls")
    own_key = f"{mode}_detail"
    # Measure the quality edits after the existing preset activation/hydration.
    before_art = deepcopy(manager.get("widgets.spotify_visualizer"))
    before_custom = deepcopy(manager.get("visualizer_custom_presets"))
    try:
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
        features = getattr(get_visualizer_mode_descriptor(mode), "quality_features", ()) or ()
        from core.settings.scene3d_quality_features import QUALITY_FEATURES
        shown = [feature for feature, _ in features if QUALITY_FEATURES[feature].shown]  # a hidden one has no control yet
        assert set(controls._feature_controls) == {f"{mode}_{feature}" for feature in shown}
        assert not controls.title_label.isVisibleTo(controls)          # the section already names the mode
        general = page._cards[0].tier_choice
        general._choose(general.values().index("KAK"))
        own = controls.tier_choice
        own.set_value("Balanced")
        own._choose(own.values().index("Auto"))
        assert controls.tier_choice.value() == "Auto" and manager.get(f"scene3d.{own_key}") == "Auto"
        own._choose(own.values().index("Balanced"))
        assert page.mode_card(mode).tier_choice.value() == "Balanced"      # the page's card is a view of the same key
        assert manager.get(f"scene3d.{own_key}") == "Balanced"
        manager.set("scene3d.detail", "High")
        assert controls.tier_choice.value() == "Balanced"
        own._choose(own.values().index("Auto"))
        assert page.mode_card(mode).tier_choice.value() == "Auto"
        assert manager.get("widgets.spotify_visualizer") == before_art
        assert manager.get("visualizer_custom_presets") == before_custom
    finally:
        page.deleteLater()
        visualizers.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    # Change edges after lazy-body retirement must not reach destroyed views.
    manager.set("scene3d.detail", "Balanced")
