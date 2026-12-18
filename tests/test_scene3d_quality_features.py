"""The 3D quality features (core/settings/scene3d_quality_features.py; Scene3D_Quality_Architecture 3.2-3.5, 5).

A feature owns its choices and Auto policy, a mode's descriptor its membership, the canonical ``scene3d`` section its
value (``<mode>_<feature>``). VRS first (Small_Changes box 2.2): Auto On at every tier (operator, 18 Dec), the 3D
Quality page and the mode's own page show one row of the same key, a choice departing from the tier reads Custom, and
the activation hands the mode its resolved value (``scene3d_vrs``).
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from core.settings.scene3d_quality_features import (
    FEATURE_CHOICES,
    QUALITY_FEATURES,
    feature_departures,
    mode_quality_features,
    resolve_quality_feature,
    scene3d_feature_key,
)
from core.settings.settings_manager import SettingsManager
from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES


def _manager(tmp_path, name: str) -> SettingsManager:
    return SettingsManager(organization="Test", application=f"scene3d_features_{name}_{uuid.uuid4().hex}",
                           storage_base_dir=tmp_path / name)


def _members() -> list[tuple[str, str]]:
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS

    return [(mode, feature) for mode in VISUALIZER_MODE_IDS for feature, _recipe in mode_quality_features(mode)]


def test_every_membership_has_its_canonical_value_and_nothing_else_does():
    from core.settings.defaults import get_default_setting

    canonical = get_default_setting("scene3d")
    members = _members()
    assert ("waveform_ribbon", "vrs") in members
    for mode, feature in members:
        assert canonical[scene3d_feature_key(mode, feature)] == "Auto"
    feature_keys = {key for key in canonical for feature in QUALITY_FEATURES if key.endswith(f"_{feature}")}
    assert feature_keys == {scene3d_feature_key(mode, feature) for mode, feature in members}


@pytest.mark.parametrize("tier", SCENE3D_DETAIL_NAMES)
def test_vrs_auto_is_on_at_every_tier_and_a_choice_wins(tier):
    section = {"visualizers_detail": tier}
    assert resolve_quality_feature(section, "waveform_ribbon", "vrs") is True     # operator, 18 Dec: High included
    assert feature_departures(section, "waveform_ribbon") == ()
    for choice, on in (("Off", False), ("On", True)):
        chosen = {**section, scene3d_feature_key("waveform_ribbon", "vrs"): choice}
        assert resolve_quality_feature(chosen, "waveform_ribbon", "vrs") is on
        assert feature_departures(chosen, "waveform_ribbon") == (() if on else ("vrs",))
    # A malformed stored value means Auto; a mode that does not admit the feature never has it.
    assert resolve_quality_feature({**section, "waveform_ribbon_vrs": "Sometimes"}, "waveform_ribbon", "vrs") is True
    assert resolve_quality_feature({**section, "spectrum_vrs": "On"}, "spectrum", "vrs") is False


def test_an_activation_hands_the_mode_its_resolved_feature(tmp_path):
    from core.settings.models import SpotifyVisualizerSettings
    from engine.display_manager import DisplayManager
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs

    manager = _manager(tmp_path, "activation")
    display = SimpleNamespace(settings_manager=manager)
    model = SpotifyVisualizerSettings()
    assert DisplayManager._visualizer_presentation_kwargs(display, model, "waveform_ribbon")["scene3d_vrs"] is True
    assert "scene3d_vrs" not in DisplayManager._visualizer_presentation_kwargs(display, model, "spectrum")
    manager.set("scene3d.waveform_ribbon_vrs", "Off")
    kwargs = DisplayManager._visualizer_presentation_kwargs(display, model, "waveform_ribbon")
    assert kwargs["scene3d_vrs"] is False
    host = SimpleNamespace(_view_orbit_motion=None, runtime_controller=SimpleNamespace(mode_id="waveform_ribbon"))
    apply_presentation_vis_mode_kwargs(host, kwargs)
    assert host._scene3d_vrs is False


@pytest.mark.qt
def test_the_row_shows_what_resolves_and_the_tier_reads_custom_when_it_departs(qt_app, tmp_path):
    from ui.tabs.scene3d_tab import Scene3DTab, scene3d_quality_rows

    key = scene3d_feature_key("waveform_ribbon", "vrs")
    assert scene3d_quality_rows()[key][2] == FEATURE_CHOICES
    manager = _manager(tmp_path, "tab")
    manager.set("scene3d.visualizers_detail", "High")
    tab = Scene3DTab(manager)
    try:
        assert tab._now_labels[key].text() in {"Now: On", "Now: Off (OpenGL draws at full rate)"}
        assert tab._now_labels["visualizers_detail"].text() == "Now: High"
        combo = tab._combos[key]
        combo.setCurrentIndex(combo.findData("Off"))
        assert manager.get(f"scene3d.{key}") == "Off"
        assert tab._now_labels[key].text() == "Now: Off"
        assert tab._now_labels["visualizers_detail"].text() == "Now: Custom (High; Waveform Ribbon VRS Off)"
        combo.setCurrentIndex(combo.findData("Auto"))
        assert tab._now_labels["visualizers_detail"].text() == "Now: High"
    finally:
        tab.deleteLater()



def test_extruded_bubbles_vrs_shades_only_its_chosen_passes_and_leaves_the_full_rate_variant_as_it_was():
    """Box 2.3: Extruded Bubble's toggle reaches the frame's parameters and the variant only while on (off, both are
    today's exactly, so L never moves), and only its chosen passes ask for a rate, the glass never."""
    from types import SimpleNamespace as Frame

    from rendering.native import extruded_bubble_program as eb
    from tests._settings_context_stub import canonical_widget_defaults
    from ui.studio.extruded_bubble_adapter import render_parameters

    values = {k: v for k, v in canonical_widget_defaults()["spotify_visualizer"].items()
              if k.startswith("extruded_bubble_")}
    variants = {}
    for vrs in (False, True):
        parameters = render_parameters({**values, "scene3d_detail": "High", "scene3d_vrs": vrs})
        assert ("scene3d_vrs" in parameters) is vrs
        frame = Frame(logical=Frame(mode_state=Frame(parameters=parameters)))
        variants[vrs] = eb.variant_of(frame)
    assert len(variants[False]) == 3 and variants[True] == (*variants[False], True)
    assert not [p.name for p in eb.program(variants[False])["passes"] if getattr(p, "shading_rate", None)]
    asked = {p.name: p.shading_rate for p in eb.program(variants[True])["passes"] if getattr(p, "shading_rate", None)}
    assert asked == {name: rate for name, rate in eb.SHADING_RATES.items() if variants[True][1] or "kelp" not in name}
    assert "shells" not in asked
