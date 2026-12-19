"""A settings function that repairs or edits a value never changes its argument (settings proposal 3).

Stored values are frozen, so a ``normalize_*``, ``apply_*``, ``ensure_*``, ``repair_*`` or ``set_*_activated`` function
handed one that edited it in place raised at the first edit: choosing a transition in the saver's context menu did
nothing, and a legacy profile's transition preparation raised mid-saver (Auditor, 19 Dec). Each such function in
``core/settings`` works on its own copy and returns the result. Here every one of them is either exercised with a frozen
input that needs a repair or edit (it must not raise, and the input must be unchanged), or named as taking no
settings mapping, with the reason; a new function that is neither fails the completeness test.
"""
from __future__ import annotations

import importlib
import inspect
import pkgutil
import re
import uuid
from copy import deepcopy

import pytest

import core.settings as settings_package
from core.settings import capability_activation as ca
from core.settings.stored_values import StoredValueReadOnly, freeze, thaw

_EDIT_NAME = re.compile(r"^(normalize|apply|ensure|repair)_|^set_\w+_activated$")

# Functions that take no settings mapping: a scalar, an id or a preset file's own payload.
NOT_A_SETTINGS_MAPPING = {
    "bubble_gradient_semantics.normalize_bubble_gradient_direction": "a scalar",
    "bubble_gradient_semantics.normalize_bubble_specular_direction": "a scalar",
    "fullscreen_overlays.normalize_display_style": "a scalar",
    "layout_slots.normalize_layout_slot_id": "an id",
    "models._enums.normalize_widget_position": "a scalar",
    "models._spotify_visualizer.normalize_expanded_display_requested": "a scalar",
    "models._spotify_visualizer.normalize_key_local_visualizer_value": "a scalar",
    "normalization.normalize_bool": "a scalar",
    "normalization.normalize_display_mode": "a scalar",
    "normalization.normalize_float": "a scalar",
    "normalization.normalize_int": "a scalar",
    "normalization.normalize_string": "a scalar",
    "normalization.normalize_transition_type": "a scalar",
    "normalization.normalize_widget_position": "a scalar",
    "resample_filter_input_compat.normalize_resample_filter": "a scalar",
    "visualizer_settings_contract.normalize_spectrum_render_mode": "a scalar",
    "visualizer_settings_contract.normalize_sphere_finish": "a scalar",
    # The preset repair tool's patch of a preset file's own JSON payload (named in place on purpose): never a stored
    # settings value.
    "visualizer_preset_file.apply_cleaned_payload_in_place": "a preset file's payload",
    "visualizer_preset_file.apply_setting_changes_in_place": "a preset file's payload",
}


def _edit_functions() -> dict[str, object]:
    found = {}
    for info in pkgutil.walk_packages(settings_package.__path__, "core.settings."):
        module = importlib.import_module(info.name)
        for name, func in inspect.getmembers(module, inspect.isfunction):
            if func.__module__ == module.__name__ and _EDIT_NAME.match(name):
                found[f"{module.__name__.removeprefix('core.settings.')}.{name}"] = func
    return found


@pytest.fixture(scope="module")
def stored(tmp_path_factory):
    """A fresh temporary profile's stored values (frozen, as every reader receives them)."""
    from core.settings.settings_manager import SettingsManager
    manager = SettingsManager(organization="SRPSSFocusedTests", application=f"EditsFrozen_{uuid.uuid4().hex}",
                              storage_base_dir=tmp_path_factory.mktemp("edits_frozen"))
    yield manager
    manager.flush(timeout=5.0)


def _section(stored):
    return stored.get("widgets.spotify_visualizer")


def _mode(stored):
    return str(_section(stored)["mode"])


def _slot_widgets(stored):
    from core.settings.layout_slots import save_layout_slot
    widgets = thaw(stored.get("widgets"))
    assert save_layout_slot(widgets, "1")
    clock = widgets.get("clock", {})
    widgets["clock"] = {**clock, "enabled": not clock.get("enabled", False)}   # the slot then has something to restore
    return widgets


def _transitions_needing_repair(stored):
    transitions = thaw(stored.get("transitions"))
    transitions["type"] = "Random"                                  # legacy second Random authority
    transitions["retired_root_key"] = 1                              # pruned by the registry
    transitions["activation"] = {name: False for name in transitions.get("activation", {})}   # none activated
    transitions["random_choice"] = "Wipe"
    return transitions


def _flown_camera_section(stored, mode):
    """The section in a camera mode with its view flown away from home, so seeding the preset's home edits it."""
    from core.settings.visualizer_presets import get_visualizer_view_pose_keys
    section = {**thaw(_section(stored)), "mode": mode}
    for key in get_visualizer_view_pose_keys(mode):
        value = section.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            section[key] = value + 0.37
    return section


# name -> (build the plain input from the stored values, call the function with the frozen input)
CASES = {
    "capability_activation.apply_transition_menu_selection": (
        lambda s: {**thaw(s.get("transitions")), "random_choice": "Wipe", "last_random_choice": "Wipe"},
        lambda value: ca.apply_transition_menu_selection(value, "Random")),
    "capability_activation.ensure_recovery_transition_activated": (
        lambda s: {**thaw(s.get("transitions")), "activation": {"Crossfade": False}},
        ca.ensure_recovery_transition_activated),
    "capability_activation.normalize_transition_capability_state": (
        _transitions_needing_repair, ca.normalize_transition_capability_state),
    "capability_activation.normalize_widget_capability_state": (
        lambda s: {**thaw(s.get("widgets")), "family_activation": {
            **thaw(s.get("widgets.family_activation")), "media": False, "visualizers": True}},
        ca.normalize_widget_capability_state),
    "capability_activation.set_transition_activated": (
        lambda s: thaw(s.get("transitions")), lambda value: ca.set_transition_activated(value, "Wipe", False)),
    "capability_activation.set_widget_family_activated": (
        lambda s: thaw(s.get("widgets")), lambda value: ca.set_widget_family_activated(value, "clocks", False)),
    "display_selection.normalize_selection": (
        lambda s: ["2", "1", "1"], lambda value: importlib.import_module(
            "core.settings.display_selection").normalize_selection(value)),
    "fullscreen_overlays.normalize_custom_position": (
        lambda s: {"corner": "nowhere", "offset_x": "x", "offset_y": None, "junk": 1},
        lambda value: importlib.import_module("core.settings.fullscreen_overlays").normalize_custom_position(value)),
    "fullscreen_overlays.normalize_fullscreen_overlays": (
        lambda s: {**thaw(s.get("widgets.spotify_visualizer.fullscreen_overlays")), "junk": {"a": [1]}},
        lambda value: importlib.import_module("core.settings.fullscreen_overlays").normalize_fullscreen_overlays(
            value)),
    "fullscreen_overlays.normalize_now_playing_children": (
        lambda s: {"unknown_role": {"x": 1}, "title": {"x": "bad", "y": [1]}},
        lambda value: importlib.import_module("core.settings.fullscreen_overlays").normalize_now_playing_children(
            value)),
    "layout_slots.apply_layout_slot": (
        _slot_widgets, lambda value: importlib.import_module("core.settings.layout_slots").apply_layout_slot(
            value, "1")),
    "sphere_analysis_contract.normalize_sphere_analysis_notches": (
        lambda s: [[0.9, "x"], [0.0, "Bass"], [0.3, "y"], [1.0, "End"], [0.6, "z"]],   # unsorted, extra splits
        lambda value: importlib.import_module(
            "core.settings.sphere_analysis_contract").normalize_sphere_analysis_notches(value)),
    "sst_io.normalize_sst_snapshot": (
        lambda s: {"widgets.clock.enabled": True, "widgets": {"clock": {"position": "Top Left"}},
                   "transitions": {"type": "Random"}},
        lambda value: importlib.import_module("core.settings.sst_io").normalize_sst_snapshot(value)),
    "structured_input_compat.normalize_legacy_structured_mapping_shape": (
        lambda s: {"clock.enabled": True, "clock": {"position": "Top Left"}},
        lambda value: importlib.import_module(
            "core.settings.structured_input_compat").normalize_legacy_structured_mapping_shape(value)),
    "ui_bucket_state.normalize_active_visualizer_leaf_path": (
        lambda s: {"a": True, "b": True, "unknown": True},
        lambda value: importlib.import_module("core.settings.ui_bucket_state").normalize_active_visualizer_leaf_path(
            ("a", "b"), value, "spectrum")),
    "ui_bucket_state.normalize_active_widget_bucket_path": (
        lambda s: {"clock:a": True, "clock:b": True, "clock:unknown": True},
        lambda value: importlib.import_module("core.settings.ui_bucket_state").normalize_active_widget_bucket_path(
            ("clock:a", "clock:b"), value, "clock")),
    "ui_bucket_state.normalize_single_open_bucket_states": (
        lambda s: {"a": True, "b": True, "unknown": True},
        lambda value: importlib.import_module("core.settings.ui_bucket_state").normalize_single_open_bucket_states(
            ("a", "b"), value, scope_for_key=lambda key: "one")),
    "ui_bucket_state.normalize_widget_bucket_states": (
        lambda s: {"clock:a": True, "clock:b": True, "clock:unknown": True},
        lambda value: importlib.import_module("core.settings.ui_bucket_state").normalize_widget_bucket_states(
            ("clock:a", "clock:b"), value)),
    "visualizer_mode_registry.apply_visualizer_mode_disable": (
        lambda s: ["spectrum", "bubble", "spectrum"],
        lambda value: importlib.import_module("core.settings.visualizer_mode_registry").apply_visualizer_mode_disable(
            value, "bubble")),
    "visualizer_mode_registry.normalize_visualizer_mode_activation": (
        lambda s: {**thaw(s.get("widgets.spotify_visualizer.mode_activation")), "bogus_mode": True},
        lambda value: importlib.import_module(
            "core.settings.visualizer_mode_registry").normalize_visualizer_mode_activation(value)),
    "visualizer_preset_indices.normalize_preset_references": (
        lambda s: {"bogus_mode": {"0": "x"}, "spectrum": {"bad": 3}},
        lambda value: importlib.import_module("core.settings.visualizer_preset_indices").normalize_preset_references(
            value)),
    "visualizer_preset_indices.repair_preset_references": (
        lambda s: {**thaw(_section(s)), "preset_references": {"bogus_mode": {}}},
        lambda value: importlib.import_module("core.settings.visualizer_preset_indices").repair_preset_references(
            value)),
    # No mode borrows from a lender today, so this passes through; the frozen call still covers it when one does.
    "visualizer_presets.apply_lender_presets_to_config": (
        lambda s: thaw(_section(s)),
        lambda value: importlib.import_module("core.settings.visualizer_presets").apply_lender_presets_to_config(
            "sphere", value)),
    "visualizer_presets.apply_preset_starting_view": (
        lambda s: _flown_camera_section(s, "sphere"),
        lambda value: importlib.import_module("core.settings.visualizer_presets").apply_preset_starting_view(
            str(value["mode"]), 0, value)),
    "visualizer_presets.apply_preset_to_config": (
        lambda s: thaw(_section(s)),
        lambda value: importlib.import_module("core.settings.visualizer_presets").apply_preset_to_config(
            str(value["mode"]), 0, value)),
    "visualizer_presets.normalize_visualizer_custom_snapshot_cache": (
        lambda s: {"spectrum": {"spectrum_bar_count": "bad", "monitor": "2", "not_a_setting": 1}},
        lambda value: importlib.import_module(
            "core.settings.visualizer_presets").normalize_visualizer_custom_snapshot_cache(value)),
    "visualizer_settings_contract.repair_schema10_extruded_owned_profile": (
        lambda s: {**thaw(_section(s)), **thaw(importlib.import_module(
            "core.settings.visualizer_settings_contract")._SCHEMA10_EXTRUDED_PROFILE)},
        lambda value: importlib.import_module(
            "core.settings.visualizer_settings_contract").repair_schema10_extruded_owned_profile(value)),
    "visualizer_settings_snapshot.normalize_visualizer_mode_payload": (
        lambda s: thaw(_section(s)),
        lambda value: importlib.import_module(
            "core.settings.visualizer_settings_snapshot").normalize_visualizer_mode_payload(str(value["mode"]), value)),
    "visualizer_settings_snapshot.normalize_visualizer_section_from_canonical": (
        lambda s: {"base": thaw(_section(s)), "incoming": {**thaw(_section(s)), "monitor": "ALL"}},
        lambda value: importlib.import_module(
            "core.settings.visualizer_settings_snapshot").normalize_visualizer_section_from_canonical(
                value["base"], value["base"], value["incoming"])),
    "visualizer_settings_snapshot.normalize_visualizer_section_mapping": (
        lambda s: {key: v for key, v in thaw(_section(s)).items() if not key.startswith("spectrum_")},   # to fill
        lambda value: importlib.import_module(
            "core.settings.visualizer_settings_snapshot").normalize_visualizer_section_mapping(value)),
}


def test_every_edit_function_is_exercised_frozen_or_named_as_taking_no_settings_mapping():
    found = set(_edit_functions())
    unaccounted = sorted(found - set(CASES) - set(NOT_A_SETTINGS_MAPPING))
    assert not unaccounted, f"add a frozen case (or a reason it takes no settings mapping) for: {unaccounted}"
    stale = sorted((set(CASES) | set(NOT_A_SETTINGS_MAPPING)) - found)
    assert not stale, f"no longer in core/settings: {stale}"


@pytest.mark.parametrize("name", sorted(CASES))
def test_an_edit_of_a_frozen_value_works_on_its_own_copy(stored, name):
    build, call = CASES[name]
    frozen = freeze(build(stored))
    before = deepcopy(frozen)
    call(frozen)                                           # raises StoredValueReadOnly if it edits its argument
    assert frozen == before


def test_the_control_an_edit_in_place_raises_on_a_frozen_value(stored, monkeypatch):
    """Negative control: the transition normaliser editing its argument (its own copy taken away) raises here."""
    monkeypatch.setattr(ca, "thaw", lambda value: value)
    build, call = CASES["capability_activation.normalize_transition_capability_state"]
    with pytest.raises(StoredValueReadOnly):
        call(freeze(build(stored)))
