"""The 3D quality features (core/settings/scene3d_quality_features.py; Scene3D_Quality_Architecture 3.2-3.5, 5).

A feature owns its kind and default, a mode's descriptor its membership, the canonical ``scene3d`` section its
value (``<mode>_<feature>``). VRS first (Native_Core_Vulkan_Performance_Research 6.2): On at every tier (operator, 18 Dec), the 3D Quality
page and the mode's own page draw one switch of the same key, a choice never changes the tier (Q-page: ``Custom`` and
``feature_departures`` are retired), and the activation hands the mode its resolved value (``scene3d_vrs``).
"""
from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest

from core.settings.scene3d_quality_features import (
    FEATURE_KINDS,
    QUALITY_FEATURES,
    QualityFeature,
    mode_quality_features,
    resolve_method_feature,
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
        method = QUALITY_FEATURES[feature].kind == "method"            # a method stored explicitly (no Auto, 8.2)
        assert canonical[scene3d_feature_key(mode, feature)] == (QUALITY_FEATURES[feature].choices[0] if method else "Auto")
    feature_keys = {key for key in canonical for feature in QUALITY_FEATURES if key.endswith(f"_{feature}")}
    assert feature_keys == {scene3d_feature_key(mode, feature) for mode, feature in members}


@pytest.mark.parametrize("tier", SCENE3D_DETAIL_NAMES)
def test_vrs_auto_is_on_at_every_tier_and_a_choice_wins(tier):
    section = {"visualizers_detail": tier}
    assert resolve_quality_feature(section, "waveform_ribbon", "vrs") is True     # operator, 18 Dec: High included
    for choice, on in (("Off", False), ("On", True)):
        chosen = {**section, scene3d_feature_key("waveform_ribbon", "vrs"): choice}
        assert resolve_quality_feature(chosen, "waveform_ribbon", "vrs") is on
    # A malformed stored value means Auto; a mode that does not admit the feature never has it.
    assert resolve_quality_feature({**section, "waveform_ribbon_vrs": "Sometimes"}, "waveform_ribbon", "vrs") is True
    assert resolve_quality_feature({**section, "spectrum_vrs": "On"}, "spectrum", "vrs") is False


def test_an_activation_hands_the_mode_its_resolved_feature(tmp_path):
    from core.settings.models import VisualizerSettings
    from engine.display_manager import DisplayManager
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs

    manager = _manager(tmp_path, "activation")
    display = SimpleNamespace(settings_manager=manager)
    model = VisualizerSettings.from_mapping({}, apply_preset_overlay=False)
    assert DisplayManager._visualizer_presentation_kwargs(display, model, "waveform_ribbon")["scene3d_vrs"] is True
    assert "scene3d_vrs" not in DisplayManager._visualizer_presentation_kwargs(display, model, "spectrum")
    manager.set("scene3d.waveform_ribbon_vrs", "Off")
    kwargs = DisplayManager._visualizer_presentation_kwargs(display, model, "waveform_ribbon")
    assert kwargs["scene3d_vrs"] is False
    host = SimpleNamespace(_view_orbit_motion=None, runtime_controller=SimpleNamespace(mode_id="waveform_ribbon"))
    apply_presentation_vis_mode_kwargs(host, kwargs)
    assert host._scene3d_vrs is False


def _coarse(mode: str, state) -> dict:
    """The passes shaded at a rate in the program the route builds for a frame of the mode (``state``), by name."""
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    choose, build = GENERIC_MODE_PROGRAM_VARIANTS[mode]
    made = build(choose(SimpleNamespace(logical=SimpleNamespace(mode_state=state))))
    return {one.name: one.shading_rate for one in made["passes"] if getattr(one, "shading_rate", None)}


def _methods(mode: str) -> tuple[str, ...]:
    """The Render Methods ``mode`` offers (one that offers none draws natively)."""
    return QUALITY_FEATURES["render_method"].choices if (mode, "render_method") in _members() else ("Native",)


def _store(manager, mode: str, method: str, vrs: str) -> None:
    manager.set(f"scene3d.{scene3d_feature_key(mode, 'vrs')}", vrs)
    if method != "Native":
        manager.set(f"scene3d.{scene3d_feature_key(mode, 'render_method')}", method)


def _drawn_live(mode: str, manager):
    """The mode's frame as the display gets it: the stored values resolved as an activation does, given to the presentation of
    a running controller, and one of the mode's own captures of it, at rest."""
    from core.settings.models import VisualizerSettings
    from engine.display_manager import DisplayManager
    from rendering.quick.visualizer.framed_view import resolve_framed_view
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from ui.studio.native_viewport import studio_presentation
    from ui.studio.replay_engine import offline_controller
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    from widgets.spotify_visualizer.feature_replay import ReplayBeatEngine, deterministic_clock
    from widgets.spotify_visualizer.logical_frame_capture import capture_visualizer_logical_frame

    settings = {**frozen_visualizer_settings(mode), "mode": mode}
    with deterministic_clock():
        controller = offline_controller(ReplayBeatEngine(32), mode, settings)
        try:
            model = VisualizerSettings.for_activation(settings)
            values = DisplayManager._visualizer_presentation_kwargs(SimpleNamespace(settings_manager=manager), model, mode)
            apply_presentation_vis_mode_kwargs(controller.presentation_state, values)
            controller.set_framed_view(resolve_framed_view(studio_presentation(mode, (640.0, 360.0), None, (), dpr=1.0)))
            controller.playing, controller.engine = False, None           # nothing plays, and no music was analysed
            for step in range(1, 9):
                frame = capture_visualizer_logical_frame(controller.logical_tick_state, now_ts=step / 90.0, changed=True, mode_reveal_ready=True)
        finally:
            controller.close_render_admission()
    assert frame is not None and frame.mode_id == mode
    return frame.mode_state


def _drawn_in_the_studio(mode: str, manager):
    """The mode's frame as its Studio draws it under the same stored values, before its music is analysed."""
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from ui.studio.registry import create_adapter
    from ui.studio.settings_link import VisualizerSettingsStore

    evaluator = create_adapter(mode).create_evaluator()
    if hasattr(evaluator, "_loader"):
        evaluator._loader = lambda *_args: None
    store = VisualizerSettingsStore(SimpleNamespace(_settings=manager), mode)
    try:
        frame = evaluator.evaluate(0.1, {**frozen_visualizer_settings(mode), "scene3d_detail": store._scene3d_detail(), **store._scene3d_features()})
        return getattr(frame, "mode_state", frame)              # some Studios hand on the mode's part alone
    finally:
        evaluator.release()


@pytest.mark.parametrize("drawn", (_drawn_live, _drawn_in_the_studio))
@pytest.mark.parametrize("mode, method", [(mode, method) for mode, feature in _members() if feature == "vrs" for method in _methods(mode)])
def test_a_mode_that_declares_vrs_draws_with_it_whatever_its_render_method_is(qt_app, tmp_path, monkeypatch, mode, method, drawn):
    """From the stored switch to the program that is drawn, on the display and in the Studio. Concrete Rain offered the switch
    and never drew with it: its captures left it behind, and its program dropped it under DLSS and FSR."""
    from core.settings import graphics_abilities
    from engine import display_manager

    monkeypatch.setattr(graphics_abilities, "ability_unmet_reason", lambda *_args, **_kwargs: "")     # this run's card has both upscalers
    monkeypatch.setattr(display_manager, "_prepare_upscalers", lambda _section: None)
    manager = _manager(tmp_path, "drawn")
    _store(manager, mode, method, "Off")
    off = drawn(mode, manager)
    assert _coarse(mode, off) == {}
    _store(manager, mode, method, "On")
    on = drawn(mode, manager)
    assert _coarse(mode, on)
    for state in (off, on):                              # and it is that method's program, not Native's three times
        assert str(state.parameters.get("scene3d_render_method", "Native")) == method


@pytest.mark.parametrize("mode, feature", _members())
def test_a_scene_that_is_drawing_follows_its_quality_features(qt_app, tmp_path, monkeypatch, mode, feature):
    """The route builds the mode's other program when what the scene chose of it changes, though no setting of the mode does. A
    mode it is not asked for keeps the old one until its next activation, as Concrete Rain and Extruded Bubble did."""
    from core.settings import graphics_abilities
    from rendering.quick.visualizer.native_route import GENERIC_MODE_SCENE_VARIANTS

    monkeypatch.setattr(graphics_abilities, "ability_unmet_reason", lambda *_args, **_kwargs: "")
    manager = _manager(tmp_path, "followed")
    chosen = {}
    if within := QUALITY_FEATURES[feature].within:                 # one that stands within another's choice needs that choice
        manager.set(f"scene3d.{scene3d_feature_key(mode, within[0])}", within[1])
    for value in QUALITY_FEATURES[feature].choices if QUALITY_FEATURES[feature].kind == "method" else ("Off", "On"):
        manager.set(f"scene3d.{scene3d_feature_key(mode, feature)}", value)
        snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=_drawn_in_the_studio(mode, manager)))
        chosen[value] = GENERIC_MODE_SCENE_VARIANTS.get(mode, lambda _snapshot: None)(snapshot)
    assert len(set(chosen.values())) == len(chosen), chosen


def test_a_feature_within_anothers_choice_counts_only_there_and_keeps_its_own(monkeypatch):
    """DLSS's model stands within Render Method's DLSS: under another method it resolves to its default, whatever is stored, and
    the stored choice draws again when DLSS does."""
    from core.settings import graphics_abilities

    monkeypatch.setattr(graphics_abilities, "ability_unmet_reason", lambda *_args, **_kwargs: "")
    within = [(mode, feature) for mode, feature in _members() if QUALITY_FEATURES[feature].within]
    assert within
    for mode, feature in within:
        (parent, wanted), choices = QUALITY_FEATURES[feature].within, QUALITY_FEATURES[feature].choices
        assert (mode, parent) in _members() and wanted in QUALITY_FEATURES[parent].choices
        for other in QUALITY_FEATURES[parent].choices:
            section = {scene3d_feature_key(mode, parent): other, scene3d_feature_key(mode, feature): choices[-1]}
            assert resolve_method_feature(section, mode, feature) == (choices[-1] if other == wanted else choices[0])
        assert resolve_method_feature({scene3d_feature_key(mode, parent): wanted}, mode, feature) == choices[0]      # nothing stored yet


@pytest.mark.parametrize("drawn", (_drawn_live, _drawn_in_the_studio))
@pytest.mark.parametrize("mode", [mode for mode, feature in _members() if feature == "dlss_model"])
def test_the_stored_dlss_model_reaches_the_step_that_is_drawn_live(qt_app, tmp_path, monkeypatch, mode, drawn):
    from core.settings import graphics_abilities
    from core.settings.scene3d_quality_features import DLSS_MODEL_LETTERS
    from engine import display_manager
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    monkeypatch.setattr(graphics_abilities, "ability_unmet_reason", lambda *_args, **_kwargs: "")
    monkeypatch.setattr(display_manager, "_prepare_upscalers", lambda _section: None)
    manager, (choose, build) = _manager(tmp_path, "model"), GENERIC_MODE_PROGRAM_VARIANTS[mode]

    def step(method, model=None):
        manager.set(f"scene3d.{scene3d_feature_key(mode, 'render_method')}", method)
        if model:
            manager.set(f"scene3d.{scene3d_feature_key(mode, 'dlss_model')}", model)
        passes = build(choose(SimpleNamespace(logical=SimpleNamespace(mode_state=drawn(mode, manager)))))["passes"]
        return next((one.declaration() for one in passes if hasattr(one, "jitter_sign")), None)

    assert step("DLSS")["model"] == DLSS_MODEL_LETTERS[QUALITY_FEATURES["dlss_model"].choices[0]] != ""        # nobody chose one
    for model, letter in DLSS_MODEL_LETTERS.items():
        assert step("DLSS", model).get("model", "") == letter, model                                       # unnamed: the library's own
    assert step("FSR")["upscale"] == "fsr" and "model" not in step("FSR") and step("Native") is None


def test_a_features_default_lives_in_the_registry_and_no_tier_reads_custom():
    """Retired (Q-page): a feature never rewrites or relabels the tier, and a stored Auto reads as the default."""
    import core.settings.scene3d_quality_features as features

    assert not hasattr(features, "feature_departures")
    assert QUALITY_FEATURES["vrs"].default is True and QUALITY_FEATURES["vrs"].kind == "toggle"
    assert not hasattr(QUALITY_FEATURES["vrs"], "auto")
    key = scene3d_feature_key("waveform_ribbon", "vrs")
    for tier in SCENE3D_DETAIL_NAMES:
        for stored, on in (("Auto", True), ("Off", False), ("On", True), ("Custom", True), (None, True)):
            section = {"visualizers_detail": tier, key: stored}
            assert resolve_quality_feature(section, "waveform_ribbon", "vrs") is on
    # A stored Custom tier is no tier: the resolver reads it as Auto (the General tier, then the GPU's).
    from core.settings.scene3d_quality import resolve_scene3d_tier, resolve_visualizer_tier

    for entry in ("waveform_ribbon_detail", "visualizers_detail", "detail"):
        section = {"detail": "Balanced", "visualizers_detail": "General", "waveform_ribbon_detail": "Auto", entry: "Custom"}
        expected = "Balanced" if entry != "detail" else resolve_scene3d_tier({"detail": "Auto"}, "visualizers")
        assert resolve_visualizer_tier(section, "waveform_ribbon") == expected


def test_a_feature_has_a_known_kind_and_a_method_names_its_choices():
    assert FEATURE_KINDS == ("toggle", "method")
    assert {feature.kind for feature in QUALITY_FEATURES.values()} <= set(FEATURE_KINDS)
    assert QUALITY_FEATURES["render_method"].kind == "method"            # Render Method: Native or DLSS
    with pytest.raises(ValueError):
        QualityFeature("x", "X", "X", "", True, kind="slider")
    with pytest.raises(ValueError):
        QualityFeature("x", "X", "X", "", True, kind="method")
    method = QualityFeature("render_method", "Render Method", "Method", "", True, kind="method",
                            choices=("Native", "DLSS", "FSR"))
    assert method.choices == ("Native", "DLSS", "FSR")


def _dialog(tmp_path, name):
    from ui.settings_dialog import SettingsDialog

    manager = SettingsManager(organization="Test", application=f"scene3d_features_{name}_{uuid.uuid4().hex}",
                              storage_base_dir=tmp_path / name)
    dialog = SettingsDialog(manager)
    dialog.isVisible = lambda: False        # never shown
    return manager, dialog


def _close(dialog):
    from PySide6.QtCore import QCoreApplication, QEvent

    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _texts(root) -> list[str]:
    """Every text the page draws: labels, a switch's label and each segmented row's segments."""
    from PySide6.QtWidgets import QLabel

    from ui.widgets.segmented_choice import SegmentedChoice
    from ui.widgets.toggle_switch import ToggleSwitch

    texts = [label.text() for label in root.findChildren(QLabel)]
    texts += [switch.text() for switch in root.findChildren(ToggleSwitch)]
    for row in root.findChildren(SegmentedChoice):
        texts += list(row.labels())
    return [text for text in texts if text]


@pytest.mark.qt
def test_the_vrs_switch_shows_its_own_value_and_never_touches_the_tier(qt_app, tmp_path):
    from PySide6.QtWidgets import QComboBox

    key = scene3d_feature_key("extruded_bubble", "vrs")
    manager, dialog = _dialog(tmp_path, "tab")
    try:
        tab = dialog._get_tab_instance("scene3d")
        card = tab.mode_card("extruded_bubble")
        card.tier_choice._choose(card.tier_choice.values().index("Balanced"))
        switch = card._feature_controls[key]
        assert switch.is_on() is True                       # the registry's default, from a stored Auto
        shown_before, stored_before = card.tier_choice.value(), manager.get("scene3d.extruded_bubble_detail")
        family_before = tab._cards[2].tier_choice.value()
        for choice, on in (("Off", False), ("On", True)):
            switch.click()
            assert manager.get(f"scene3d.{key}") == choice and switch.is_on() is on
            # The old page relabelled the tier Custom while a choice departed from Auto: neither the displayed tier
            # nor the stored one may move now, and no text on the page says Custom.
            assert card.tier_choice.value() == shown_before == "Balanced"
            assert manager.get("scene3d.extruded_bubble_detail") == stored_before == "Balanced"
            assert tab._cards[2].tier_choice.value() == family_before
            assert not [t for t in _texts(tab) if "Custom" in t or "Now:" in t]
        assert "Balanced" in _texts(card) and "Variable Rate Shading:" in _texts(card)
        # A reload from the store moves the switch without a write.
        manager.set(f"scene3d.{key}", "Off")
        assert switch.is_on() is False
        manager.set(f"scene3d.{key}", "Auto")
        assert switch.is_on() is True
        # Negative control: no combobox draws the feature or any tier on the page.
        assert not tab.findChildren(QComboBox)
        # Waveform Ribbon has no quality of its own: its card is the switch alone.
        assert tab.mode_card("waveform_ribbon").tier_choice is None
    finally:
        _close(dialog)


@pytest.mark.qt
def test_an_old_stores_custom_and_auto_read_back_unchanged(qt_app, tmp_path):
    key = scene3d_feature_key("extruded_bubble", "vrs")
    manager, dialog = _dialog(tmp_path, "old_store")
    old = {"scene3d.detail": "Custom", "scene3d.visualizers_detail": "Custom", "scene3d.extruded_bubble_detail": "Custom",
           f"scene3d.{key}": "Auto"}
    try:
        for stored_key, value in old.items():
            manager.set(stored_key, value)
        tab = dialog._get_tab_instance("scene3d")
        tab.load_from_settings()
        card = tab.mode_card("extruded_bubble")
        assert card.tier_choice.value() == "Auto" and card._feature_controls[key].is_on() is True
        assert tab._cards[0].tier_choice.value() == "Auto"            # General reads Custom as Auto
        assert tab._cards[2].tier_choice.value() == "General"         # the visualizers family reads it as General
        assert {k: manager.get(k) for k in old} == old                # nothing rewritten by reading
    finally:
        _close(dialog)
    assert {k: manager.get(k) for k in old} == old                    # nor by closing the page


def _enable_bubble(manager) -> None:
    from copy import deepcopy

    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation

    config = deepcopy(manager.get("widgets.spotify_visualizer"))
    config.update(mode="extruded_bubble", enabled=True, visualizers_enabled=True,
                  mode_activation=build_visualizer_mode_activation(["extruded_bubble"]))
    manager.set("widgets.spotify_visualizer", config)


@pytest.mark.qt
def test_a_mode_section_keeps_one_card_through_reselection_and_one_handler_call_per_change(qt_app, tmp_path):
    from ui.tabs.scene3d_quality_card import Scene3DQualityCard

    manager, dialog = _dialog(tmp_path, "lifecycle")
    try:
        _enable_bubble(manager)
        visualizers = dialog._get_tab_instance("visualizers")
        visualizers._select_mode_page("extruded_bubble")
        card = visualizers._extruded_bubble_quality_controls
        calls = []
        original = card.load_from_settings
        card.load_from_settings = lambda: (calls.append(1), original())[1]       # looked up at each store change
        for _round in range(2):
            calls.clear()
            manager.set("scene3d.detail", "Balanced" if _round == 0 else "Performance")
            assert calls == [1]                                      # one change, one handler call
            visualizers._select_setup_page()
            visualizers._select_mode_page("extruded_bubble")         # reselect: the body is reused, never rebuilt
            assert visualizers._extruded_bubble_quality_controls is card
            assert len(visualizers.findChildren(Scene3DQualityCard)) == 1
    finally:
        _close(dialog)


@pytest.mark.qt
def test_a_deleted_card_leaves_nothing_connected(qt_app, tmp_path):
    import shiboken6
    from PySide6.QtCore import SIGNAL

    from ui.tabs.scene3d_quality_card import mode_card

    manager = _manager(tmp_path, "deleted")
    signal = SIGNAL("settings_changed(QString,PyObject)")
    before = manager.receivers(signal)
    card = mode_card(manager, "extruded_bubble")
    assert manager.receivers(signal) == before + 1
    shiboken6.delete(card)
    assert manager.receivers(signal) == before
    manager.set("scene3d.detail", "Balanced")                 # nothing reaches the deleted card: no error
    manager.set("scene3d.extruded_bubble_vrs", "Off")


def test_a_features_backend_note_lives_in_the_registry_not_the_card():
    vrs = QUALITY_FEATURES["vrs"]
    assert vrs.backend == "vulkan" and "OpenGL" in vrs.note
    assert not QUALITY_FEATURES["render_method"].note
    import inspect

    from ui.tabs import scene3d_quality_card

    assert '"vrs"' not in inspect.getsource(scene3d_quality_card)          # the card has no per-feature code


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


def test_ngx_is_prepared_once_and_only_when_a_mode_draws_dlss(monkeypatch):
    """P3: the first activation with any mode on DLSS asks the core to start NGX on its devices, once a process."""
    from core.settings import graphics_abilities
    from engine import display_manager
    from rendering.quick import bootstrap

    asked = []
    owner = bootstrap._BackendOwner()
    owner.core = type("Core", (), {"module": type("Module", (), {"upscale_prepare": staticmethod(asked.append)})})()
    monkeypatch.setattr(bootstrap, "_owner", owner)
    monkeypatch.setattr(graphics_abilities, "_run_abilities",
                        lambda: frozenset((graphics_abilities.VULKAN, graphics_abilities.DLSS)))
    display_manager._prepare_upscalers({"extruded_bubble_render_method": "Native"})
    assert asked == []                                                     # nothing on DLSS: NGX never starts
    display_manager._prepare_upscalers({"extruded_bubble_render_method": "DLSS"})
    display_manager._prepare_upscalers({"extruded_bubble_render_method": "DLSS"})
    assert asked == ["dlss"]                                               # once a process
    display_manager._prepare_upscalers({"extruded_bubble_render_method": "FSR"})   # the run has no FSR: Native
    assert asked == ["dlss"]
    monkeypatch.setattr(graphics_abilities, "_run_abilities",
                        lambda: frozenset((graphics_abilities.VULKAN, graphics_abilities.FSR)))
    display_manager._prepare_upscalers({"extruded_bubble_render_method": "FSR"})
    assert asked == ["dlss", "fsr"]                                        # each method once
    owner.upscalers_prepared = set()
    monkeypatch.setattr(graphics_abilities, "_run_abilities", lambda: frozenset((graphics_abilities.VULKAN,)))
    display_manager._prepare_upscalers({"extruded_bubble_render_method": "DLSS"})
    assert asked == ["dlss", "fsr"]                                        # control: a run without DLSS draws Native


def test_an_upscaler_that_does_not_start_is_said_and_its_mode_draws_native(monkeypatch, caplog):
    """A supported GPU can still refuse the start (the probe asks support only): without this the mode stays at its
    two-thirds-size frame enlarged plainly, and nothing says so."""
    from core.settings.graphics_abilities import DLSS
    from engine import display_manager
    from rendering.quick import bootstrap

    state = {"devices": [], "lifted": 0, "evaluated": 0}
    owner = bootstrap._BackendOwner()
    owner.missing_abilities = frozenset()
    owner.core = type("Core", (), {"module": type("Module", (), {
        "upscale_prepare": staticmethod(lambda method: None), "upscale_state": staticmethod(lambda: json.dumps(state))})})()   # JSON text, as the core's
    monkeypatch.setattr(bootstrap, "_owner", owner)
    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")
    section = {"extruded_bubble_render_method": "DLSS"}

    def said():
        lines = [(r.levelname, r.getMessage()) for r in caplog.records if "[UPSCALER]" in r.getMessage()]
        caplog.clear()
        return lines

    caplog.set_level("INFO")
    display_manager._prepare_upscalers(section)
    state["devices"] = [{"method": "dlss", "state": "ready", "why": ""}, {"method": "dlss", "state": "pending", "why": ""}]
    bootstrap.report_upscalers()
    assert said() == []                                     # one display's device is still starting
    state["devices"][1]["state"] = "ready"
    bootstrap.report_upscalers()
    bootstrap.report_upscalers()
    assert [level for level, _ in said()] == ["INFO"]       # once, not at every look
    assert DLSS in bootstrap.quick_backend_abilities()

    state["devices"][1].update(state="failed", why="NGX refused the device (0xbad)")
    display_manager._prepare_upscalers(section)
    (level, line), = said()
    assert level == "WARNING" and "NGX refused the device (0xbad)" in line
    assert DLSS not in bootstrap.quick_backend_abilities()
    assert resolve_method_feature(section, "extruded_bubble", "render_method") == "Native"

    state.update(evaluated=900, lifted=7)
    bootstrap.report_upscalers(frames=True)
    (_, line), = said()
    assert "900" in line and "7" in line

    owner.missing_abilities = frozenset()
    state["refused"] = [{"method": "dlss", "render": [20, 12], "card": [30, 18], "why": "NGX 0xbad00005"}]
    bootstrap.report_upscalers()
    bootstrap.report_upscalers()
    (level, line), = said()                                 # one size, once, and DLSS stays for the other cards
    assert level == "WARNING" and "30 x 18" in line and "NGX 0xbad00005" in line
    assert DLSS in bootstrap.quick_backend_abilities()

    owner.core.module.upscale_state = staticmethod(lambda: "not JSON")
    bootstrap.report_upscalers(frames=True)                 # a teardown's report: said, never raised
    (level, _), = said()
    assert level == "WARNING"


def test_the_model_dlss_draws_with_is_said_once_and_a_missing_one_by_name(monkeypatch, caplog):
    from rendering.quick import bootstrap

    state = {"devices": []}
    owner = bootstrap._BackendOwner()
    owner.upscalers_prepared = {"dlss"}
    owner.core = type("Core", (), {"module": type("Module", (), {"upscale_state": staticmethod(lambda: json.dumps(state))})})()
    monkeypatch.setattr(bootstrap, "_owner", owner)
    caplog.set_level("INFO")

    def said(asked, runs):
        state["dlss_model"] = {"asked": asked, "runs": runs}
        caplog.clear()
        bootstrap.report_upscalers()
        bootstrap.report_upscalers()
        return [(r.levelname, r.getMessage()) for r in caplog.records if "model" in r.getMessage()]

    assert said("", "") == []                                     # no feature made yet
    (level, line), = said("e", "e")
    assert level == "INFO" and "model E" in line
    (level, line), = said("", "k")                                # the library's own choice
    assert level == "INFO" and "model K" in line
    (level, line), = said("e", "k")                               # one it no longer has
    assert level == "WARNING" and "model K" in line and "model E" in line


@pytest.mark.parametrize("mode", [mode for mode, feature in _members() if feature == "dlss_model"])
def test_the_card_shows_dlss_model_while_dlss_draws_and_keeps_the_choice(qt_app, tmp_path, monkeypatch, mode):
    from core.settings import graphics_abilities
    from ui.tabs.scene3d_quality_card import mode_card

    monkeypatch.setattr(graphics_abilities, "_run_abilities",
                        lambda: frozenset((graphics_abilities.VULKAN, *graphics_abilities.UPSCALERS)))
    manager = _manager(tmp_path, "model_card")
    card = mode_card(manager, mode)
    method, model = (scene3d_feature_key(mode, feature) for feature in ("render_method", "dlss_model"))
    row, methods = card._feature_controls[model], card._feature_controls[method]
    label = card._feature_rows[model][0]

    def shown():
        assert row.isHidden() is label.isHidden()
        return not row.isHidden()

    try:
        assert label.text() == "DLSS Model:" and row.labels() == QUALITY_FEATURES["dlss_model"].choices
        assert not shown()                                          # Native
        methods._choose(methods.values().index("DLSS"))
        assert shown() and row.value() == "Light"
        row._choose(row.values().index("Transformer"))
        assert manager.get(f"scene3d.{model}") == "Transformer"
        methods._choose(methods.values().index("FSR"))
        assert not shown() and manager.get(f"scene3d.{model}") == "Transformer"
        methods._choose(methods.values().index("DLSS"))
        assert shown() and row.value() == "Transformer"
        monkeypatch.setattr(graphics_abilities, "_run_abilities", lambda: frozenset((graphics_abilities.VULKAN,)))
        card.load_from_settings()
        assert not shown()                                          # a run that draws Native in DLSS's place
    finally:
        card.deleteLater()


def test_the_card_disables_dlss_with_its_reason_where_the_run_lacks_it(qt_app, tmp_path, monkeypatch):
    from core.settings import graphics_abilities
    from ui.tabs.scene3d_quality_card import mode_card

    monkeypatch.setattr(graphics_abilities, "_run_abilities", lambda: frozenset((graphics_abilities.VULKAN,)))
    manager = _manager(tmp_path, "dlss_card")
    manager.set("scene3d.extruded_bubble_render_method", "DLSS")
    card = mode_card(manager, "extruded_bubble")
    try:
        control = card._feature_controls["extruded_bubble_render_method"]
        assert control.value() == "DLSS" and not control.is_item_enabled("DLSS")
        assert "DLSS" in control.item_tip("DLSS")
        note = card._feature_notes["extruded_bubble_render_method"]
        assert not note.isHidden() and note.text().startswith("Draws Native here")
        monkeypatch.setattr(graphics_abilities, "_run_abilities",
                            lambda: frozenset((graphics_abilities.VULKAN, graphics_abilities.DLSS)))
        card.load_from_settings()                                         # control: a run with DLSS offers it
        assert control.is_item_enabled("DLSS") and note.isHidden()
    finally:
        card.deleteLater()
