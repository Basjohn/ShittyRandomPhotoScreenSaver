"""A settings function never changes its argument (settings proposal 3).

Stored values are frozen, so a function handed one that edited it in place raised at the first edit: choosing a
transition in the saver's context menu did nothing, and a legacy profile's transition preparation raised mid-saver
(Auditor, 19 Dec). Every function in ``core/settings`` that edits works on its own copy and returns the result.

The guard finds those functions by what their code does, whatever their names (``tests/_settings_argument_writes.py``
reads each source): every public function with a parameter that can take a settings value (a mapping, a list, or an
unannotated, ``Any`` or ``object`` parameter) is followed through its body and the settings functions it calls.

- None of them writes into such an argument.
- Each that edits its own copy of one (an editor) is also exercised with a frozen input that needs the edit (it must
  not raise, and the input must be unchanged).
- A parameter never handed a stored value although its annotation allows one (changed in place by contract, on a
  value its caller owns) is named in ``NOT_A_STORED_VALUE``, with the reason.

A new editor, ``sync_``, ``migrate_`` or ``prune_`` alike, therefore fails until it has a frozen case, and a new
function that writes into its argument fails outright.

Scope: module-level functions only. Class methods are not walked yet (about 80 public methods of 28 ``core/settings``
classes, 19 Dec: ``SettingsManager``'s and ``JsonSettingsStore``'s, the spec controls' ``admit``/``coerce``, the
models' ``from_mapping``). A stored value one of them changed in place would raise at that line, since every reader is
handed the frozen value (``test_settings_stored_values_frozen.py``), and the frozen-store tests of the seams that call
them run several; but nothing reads their sources.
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
from tests._settings_argument_writes import SettingsSources

# A parameter annotated as one of these (or not annotated) can be handed a stored settings value.
_VALUE_ANNOTATION = re.compile(r"Mapping|dict|Dict|list|List|Sequence|Iterable|Collection|Any|object")

# "module.function:parameter" -> why that parameter is never handed a stored value although its annotation allows one.
# Each is one the guard would otherwise flag: it is changed in place by contract, on a value its caller owns.
NOT_A_STORED_VALUE = {
    "store_write_back.write_back_store_values:manager": "the settings manager: a store, not a value",
    "visualizer_migrations.migrate_visualizer_custom_cache:failures": "a list the caller passes to collect failures",
    "visualizer_migrations.migrate_visualizer_custom_cache:invalid_entries":
        "a list the caller passes to collect refused entries",
    "visualizer_migrations.migrate_visualizer_section:failures": "a list the caller passes to collect failures",
    # The preset repair tool patches a preset file's own JSON payload in place on purpose.
    "visualizer_preset_file.apply_cleaned_payload_in_place:payload": "a preset file's payload",
    "visualizer_preset_file.apply_setting_changes_in_place:payload": "a preset file's payload",
}

_SOURCES = SettingsSources()


def _public_functions() -> dict[str, tuple[str, str, object]]:
    """``short name -> (module, name, function)`` for every public module-level function of ``core.settings``."""
    found = {}
    for info in pkgutil.walk_packages(settings_package.__path__, "core.settings."):
        module = importlib.import_module(info.name)
        for name, func in inspect.getmembers(module, inspect.isfunction):
            if func.__module__ == module.__name__ and not name.startswith("_"):
                found[f"{module.__name__.removeprefix('core.settings.')}.{name}"] = (module.__name__, name, func)
    return found


def _value_parameters(short: str, func) -> list[str]:
    names = []
    for parameter in inspect.signature(func).parameters.values():
        if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            continue
        annotation = parameter.annotation
        text = "" if annotation is parameter.empty else (
            annotation if isinstance(annotation, str) else inspect.formatannotation(annotation))
        if (not text or _VALUE_ANNOTATION.search(text)) and f"{short}:{parameter.name}" not in NOT_A_STORED_VALUE:
            names.append(parameter.name)
    return names


def _settings_functions() -> dict[str, tuple[list[str], object]]:
    """``short name -> (its settings-value parameters, its summary)`` for every public function that takes one."""
    found = {}
    for short, (module_name, name, func) in _public_functions().items():
        params = _value_parameters(short, func)
        if params:
            found[short] = (params, _SOURCES.summary(module_name, name))
    return found


def _edit_functions() -> set[str]:
    """The editors: public functions that change their own copy of a settings-value argument."""
    return {short for short, (params, summary) in _settings_functions().items() if summary.edits & set(params)}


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


def _edited(result):
    """An editor's result where the case gives it something to change (None means it changed nothing)."""
    assert result is not None
    return result


def _slot_widgets(stored):
    from core.settings.layout_slots import save_layout_slot
    widgets = _edited(save_layout_slot(stored.get("widgets"), "1"))
    clock = widgets.get("clock", {})
    widgets["clock"] = {**clock, "enabled": not clock.get("enabled", False)}   # the slot then has something to restore
    return widgets


def _snapshot_lacking_a_mode_key(stored):
    """The section's own mode snapshot without one of its mode's keys: restoring it clears that key (R-06)."""
    mode = _mode(stored)
    snapshot = _fn("visualizer_presets.extract_visualizer_snapshot")(mode, thaw(_section(stored)))
    owned = [key for key in snapshot if key.startswith(f"{mode}_")]
    assert owned, mode
    return {key: value for key, value in snapshot.items() if key != owned[-1]}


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


def _fn(short: str):
    """``core.settings.<module>.<name>``, imported when a case runs."""
    module, _, name = short.rpartition(".")
    return getattr(importlib.import_module(f"core.settings.{module}"), name)


def _other_preset_index(section) -> int:
    """A preset of the section's mode other than the selected one (Custom, or the first curated one on Custom)."""
    mode = str(section["mode"])
    custom = _fn("visualizer_presets.get_custom_preset_index")(mode)
    return 0 if _fn("visualizer_presets.resolve_preset_index_from_mapping")(mode, section) == custom else custom


def _unwritten_preset_save(value):
    """A save of no change into the mode's first curated preset file, with every file write refused."""
    from unittest import mock
    mode = str(value["mode"])
    if _fn("visualizer_presets.get_preset_file_path")(mode, 0) is None:
        pytest.skip(f"{mode} preset 1 has no file this run")
    with mock.patch("core.utils.atomic_files.atomic_write_bytes", side_effect=AssertionError("wrote a preset file")):
        return _fn("visualizer_preset_file.save_changes_to_preset")(mode, 0, value["changes"])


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
    "capability_activation.set_widget_switched_on": (
        lambda s: {**thaw(s.get("widgets")), "steam": {"enabled": False}, "friend_pulse": {"enabled": True}},
        lambda value: ca.set_widget_switched_on(value, "steam_progress", True)),
    "default_contract.merge_default_overrides": (
        lambda s: {"base": {"a": {"b": 1}, "k": [1]}, "overrides": {"a": {"c": 2}, "k": [2]}},
        lambda value: _fn("default_contract.merge_default_overrides")(value["base"], value["overrides"])),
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
    "fullscreen_overlays.place_overlay_at_corner": (
        lambda s: {"corner": "top_left", "offset_x": 0.2, "offset_y": 0.1, "scale": 1.0},
        lambda value: _fn("fullscreen_overlays.place_overlay_at_corner")(value, "bottom_right")),
    "fullscreen_overlays.rebase_offset_for_corner": (
        lambda s: {"corner": "top_left", "offset_x": 0.2, "offset_y": 0.1, "scale": 1.0},
        lambda value: _fn("fullscreen_overlays.rebase_offset_for_corner")(value, "bottom_right")),
    "fullscreen_overlays.restore_custom_position": (
        lambda s: {"corner": "top_left", "offset_x": 0.0, "offset_y": 0.0,
                   "custom_position": {"corner": "bottom_right", "offset_x": -0.1, "offset_y": -0.1}},
        lambda value: _fn("fullscreen_overlays.restore_custom_position")(value)),
    "layout_slots.apply_layout_slot": (
        _slot_widgets, lambda value: importlib.import_module("core.settings.layout_slots").apply_layout_slot(
            value, "1")),
    "layout_slots.capture_layout_slot": (
        lambda s: thaw(s.get("widgets")), lambda value: _fn("layout_slots.capture_layout_slot")(value)),
    "layout_slots.layout_slots_like": (
        _slot_widgets, lambda value: [_fn("layout_slots.layout_slots_like")(value, "1")]),
    "layout_slots.load_layout_slots_map": (
        _slot_widgets, lambda value: _fn("layout_slots.load_layout_slots_map")(value)),
    "layout_slots.save_layout_slot": (
        _slot_widgets, lambda value: _edited(_fn("layout_slots.save_layout_slot")(value, "2"))),
    "layout_slots.write_layout_slots_map": (   # both the widgets map and the slots map frozen
        lambda s: {"widgets": thaw(s.get("widgets")),
                   "slots": _fn("layout_slots.load_layout_slots_map")(_slot_widgets(s))},
        lambda value: _fn("layout_slots.write_layout_slots_map")(value["widgets"], value["slots"])),
    "legacy_setting_aliases.fold_paused_opacity_in_section": (   # the nested pause is copied, as the top level
        lambda s: {"pause": {"opacity": 0.5, "text_opacity": 80}, "dimming": {"enabled": True}},
        lambda value: _edited(_fn("legacy_setting_aliases.fold_paused_opacity_in_section")(value))),
    "legacy_setting_aliases.promote_dashboard_section": (
        lambda s: {"mc": {"enabled": True, "x": [1]}, "dashboard": {"y": 1}},
        lambda value: _fn("legacy_setting_aliases.promote_dashboard_section")(value, nested=True)),
    "legacy_setting_aliases.promote_legacy_section_aliases": (
        lambda s: {"hard_exit": True, "other": {"a": 1}},
        lambda value: _fn("legacy_setting_aliases.promote_legacy_section_aliases")("input", value)),
    "resample_filter_input_compat.promote_legacy_display_resample_filter": (
        lambda s: {"use_lanczos": True, "other": [1]},
        lambda value: _fn("resample_filter_input_compat.promote_legacy_display_resample_filter")(value)),
    "scene3d_detail_input_compat.promote_legacy_transitions_detail": (
        lambda s: {"transitions": {**thaw(s.get("transitions")), "detail_3d": "high"}, "scene3d": {"a": {"b": 1}}},
        lambda value: _fn("scene3d_detail_input_compat.promote_legacy_transitions_detail")(
            value["transitions"], value["scene3d"])),
    "sphere_analysis_contract.normalize_sphere_analysis_notches": (
        lambda s: [[0.9, "x"], [0.0, "Bass"], [0.3, "y"], [1.0, "End"], [0.6, "z"]],   # unsorted, extra splits
        lambda value: importlib.import_module(
            "core.settings.sphere_analysis_contract").normalize_sphere_analysis_notches(value)),
    "sst_io.normalize_sst_snapshot": (
        # A nested section before a dotted key into it (the dotted key lands in the section), and the retired
        # overall Paused Opacity (folded).
        lambda s: {"accessibility": {"pause": {"opacity": 0.5}}, "accessibility.dimming.enabled": True,
                   "widgets": {"clock": {"position": "Top Left"}}, "widgets.clock.enabled": True,
                   "transitions": {"type": "Random"}},
        lambda value: importlib.import_module("core.settings.sst_io").normalize_sst_snapshot(value)),
    "stored_values.share_unchanged": (
        lambda s: {"old": {"a": {"b": 1}, "c": [1]}, "new": {"a": {"b": 2}, "c": [1], "d": {"e": [2]}}},
        lambda value: _fn("stored_values.share_unchanged")(value["old"], value["new"])),
    "structured_input_compat.normalize_legacy_structured_mapping_shape": (
        lambda s: {"clock.enabled": True, "clock": {"position": "Top Left"}},
        lambda value: importlib.import_module(
            "core.settings.structured_input_compat").normalize_legacy_structured_mapping_shape(value)),
    "structured_input_compat.promote_legacy_structured_store_shape": (
        lambda s: {"ui.dialog_geometry.width": 1389, "ui": {"dialog_geometry.height": 900, "other": {"a": 1}}},
        lambda value: _fn("structured_input_compat.promote_legacy_structured_store_shape")(value)),
    "structured_roots.merge_missing_structured_defaults": (
        lambda s: {"existing": {"a": {"b": 1}}, "defaults": {"a": {"b": 2, "c": 3}, "d": {"e": 1}}},
        lambda value: _fn("structured_roots.merge_missing_structured_defaults")(value["existing"], value["defaults"])),
    "structured_roots.project_structured_defaults_for_persistence": (
        lambda s: {"widget_bucket_states": {"a": False}, "geometry": {"w": 1}},
        lambda value: _fn("structured_roots.project_structured_defaults_for_persistence")("ui", value)),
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
    "ui_bucket_state.set_active_widget_bucket_path": (
        lambda s: {"clock:a": True, "clock:b": False, "media:a": False},
        lambda value: importlib.import_module("core.settings.ui_bucket_state").set_active_widget_bucket_path(
            value, "media:a", True)),
    "ui_bucket_state.set_single_open_bucket_state": (
        lambda s: {"a": True, "b": False},
        lambda value: importlib.import_module("core.settings.ui_bucket_state").set_single_open_bucket_state(
            value, "b", True, scope_for_key=lambda key: "one")),
    "visualizer_drawable.with_drawable_preset": (
        lambda s: thaw(_section(s)),
        lambda value: _fn("visualizer_drawable.with_drawable_preset")(str(value["mode"]), value)),
    "visualizer_migrations.migrate_bubble_gradient_semantics": (   # no version stamp: the label is migrated
        lambda s: {"bubble_gradient_direction": _section(s)["bubble_gradient_direction"], "other": [1]},
        lambda value: _fn("visualizer_migrations.migrate_bubble_gradient_semantics")(value)),
    "visualizer_migrations.migrate_legacy_visualizer_mode_activation_schema": (
        lambda s: {"enabled_modes": [_mode(s)]},
        lambda value: _fn("visualizer_migrations.migrate_legacy_visualizer_mode_activation_schema")(value)),
    "visualizer_migrations.migrate_layout_slots_to_one_switch": (      # the second switch was off: every layout's goes off
        lambda s: {"spotify_visualizer": {"enabled": True, "visualizers_enabled": False}, "layout_slots": {
            "version": 1, "slots": {"1": {"widgets": {"spotify_visualizer": {"enabled": True, "mode": "bubble"}}}}}},
        lambda value: _fn("visualizer_migrations.migrate_layout_slots_to_one_switch")(value)),
    "visualizer_migrations.migrate_preset_own_shapes": (
        lambda s: {"sphere_material": "Chrome", "sphere_deformation": 1.2, "rainbow_enabled": True},
        lambda value: _fn("visualizer_migrations.migrate_preset_own_shapes")("sphere", value)),
    "visualizer_migrations.name_unnamed_custom_choices": (     # a slot with no name, and Custom's values playing
        lambda s: {"section": {"preset_bubble": 0, "bubble_bar_count": 21, "preset_references": {"sphere": {}}},
                   "cache": {"bubble": {"bubble_bar_count": 21}}},
        lambda value: _fn("visualizer_migrations.name_unnamed_custom_choices")(value["section"], value["cache"])),
    "visualizer_migrations.migrate_visualizer_custom_cache": (
        lambda s: {"cache": {"sphere": {"sphere_material": "Chrome", "sphere_deformation": 1.2}},
                   "raw": {"mode": "sphere"}},
        lambda value: _fn("visualizer_migrations.migrate_visualizer_custom_cache")(
            value["cache"], raw_profile_source=value["raw"])),
    "visualizer_mode_activation.resolve_visualizer_mode_activation": (
        lambda s: thaw(_section(s)),
        lambda value: _fn("visualizer_mode_activation.resolve_visualizer_mode_activation")(value, str(value["mode"]))),
    "visualizer_mode_registry.apply_visualizer_mode_disable": (
        lambda s: ["spectrum", "bubble", "spectrum"],
        lambda value: importlib.import_module("core.settings.visualizer_mode_registry").apply_visualizer_mode_disable(
            value, "bubble")),
    "visualizer_mode_registry.normalize_visualizer_mode_activation": (
        lambda s: {**thaw(s.get("widgets.spotify_visualizer.mode_activation")), "bogus_mode": True},
        lambda value: importlib.import_module(
            "core.settings.visualizer_mode_registry").normalize_visualizer_mode_activation(value)),
    "visualizer_preset_file.merge_section": (
        lambda s: {"original": {"spectrum_bar_count": 3, "notes": ["x"]},
                   "cleaned": {"spectrum_bar_count": 4, "spectrum_ghost_alpha": 0.5}},
        lambda value: _fn("visualizer_preset_file.merge_section")("spectrum", value["original"], value["cleaned"])),
    "visualizer_preset_file.save_changes_to_preset": (   # no change: nothing is written (and a write would raise)
        lambda s: {"mode": _mode(s), "changes": {}},
        lambda value: _unwritten_preset_save(value)),
    "visualizer_preset_indices.normalize_preset_references": (
        lambda s: {"bogus_mode": {"0": "x"}, "spectrum": {"bad": 3}},
        lambda value: importlib.import_module("core.settings.visualizer_preset_indices").normalize_preset_references(
            value)),
    "visualizer_preset_indices.with_section_edits": (
        lambda s: {"section": thaw(_section(s)),
                   "edits": {"preset_bubble": 1, "preset_references": {"bubble": {"preset": "x", "catalogue": "y"}}}},
        lambda value: importlib.import_module("core.settings.visualizer_preset_indices").with_section_edits(
            value["section"], value["edits"])),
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
    "visualizer_presets.extract_visualizer_snapshot": (
        lambda s: thaw(_section(s)),
        lambda value: _fn("visualizer_presets.extract_visualizer_snapshot")(str(value["mode"]), value)),
    "visualizer_presets.normalize_visualizer_custom_snapshot_cache": (
        lambda s: {"spectrum": {"spectrum_bar_count": "bad", "monitor": "2", "not_a_setting": 1}},
        lambda value: importlib.import_module(
            "core.settings.visualizer_presets").normalize_visualizer_custom_snapshot_cache(value)),
    "visualizer_presets.restore_visualizer_snapshot": (   # section and snapshot frozen; the snapshot lacks a key
        lambda s: {"section": thaw(_section(s)), "payload": _snapshot_lacking_a_mode_key(s)},
        lambda value: _edited(_fn("visualizer_presets.restore_visualizer_snapshot")(
            str(value["section"]["mode"]), value["section"], value["payload"]))),
    "visualizer_presets.select_visualizer_preset": (
        lambda s: thaw(_section(s)),
        lambda value: _fn("visualizer_presets.select_visualizer_preset")(
            str(value["mode"]), _other_preset_index(value), value,
            source_index=_fn("visualizer_presets.resolve_preset_index_from_mapping")(str(value["mode"]), value))),
    "visualizer_runtime_preset_cycle.resolve_visualizer_runtime_preset": (
        lambda s: {"section": thaw(_section(s)), "custom": thaw(s.get("visualizer_custom_presets") or {})},
        lambda value: _fn("visualizer_runtime_preset_cycle.resolve_visualizer_runtime_preset")(
            value["section"], value["custom"], mode=str(value["section"]["mode"]),
            index=_other_preset_index(value["section"]))),
    "visualizer_settings_contract.migrate_extruded_bubble_ray_controls": (
        lambda s: {"extruded_bubble_ray_flicker": 0.3},
        lambda value: _fn("visualizer_settings_contract.migrate_extruded_bubble_ray_controls")(value)),
    "visualizer_settings_contract.migrate_legacy_global_visual_keys": (
        lambda s: {"bar_fill_color": [1, 2, 3, 255], "ghosting_enabled": True},
        lambda value: _fn("visualizer_settings_contract.migrate_legacy_global_visual_keys")(value)),
    "visualizer_settings_contract.migrate_legacy_sphere_control_keys": (
        lambda s: {"sphere_deformation": 1.2, "sphere_bump_reactivity": 0.5},
        lambda value: _fn("visualizer_settings_contract.migrate_legacy_sphere_control_keys")(value)),
    "visualizer_settings_contract.migrate_legacy_sphere_finish_keys": (
        lambda s: {"sphere_material": "Chrome", "sphere_material_fx": 1},
        lambda value: _fn("visualizer_settings_contract.migrate_legacy_sphere_finish_keys")(value)),
    "visualizer_settings_contract.migrate_neon_experimental_catalog_selection": (
        lambda s: {"preset_shockwave_grid": 1},
        lambda value: _fn("visualizer_settings_contract.migrate_neon_experimental_catalog_selection")(
            value, schema_version=11)),
    "visualizer_settings_contract.migrate_profile_lender_owned_settings": (
        lambda s: thaw(_section(s)),
        lambda value: _fn("visualizer_settings_contract.migrate_profile_lender_owned_settings")(value)),
    "visualizer_settings_contract.migrate_retired_neon_surface_style": (
        lambda s: {"shockwave_grid_wire_display": "Edges"},
        lambda value: _fn("visualizer_settings_contract.migrate_retired_neon_surface_style")(value)),
    "visualizer_settings_contract.repair_schema10_extruded_owned_profile": (
        lambda s: {**thaw(_section(s)), **thaw(importlib.import_module(
            "core.settings.visualizer_settings_contract")._SCHEMA10_EXTRUDED_PROFILE)},
        lambda value: importlib.import_module(
            "core.settings.visualizer_settings_contract").repair_schema10_extruded_owned_profile(value)),
    "visualizer_settings_contract.strip_legacy_global_technical_keys": (
        lambda s: {**{key: 1 for key in _fn("visualizer_settings_contract.LEGACY_GLOBAL_TECHNICAL_KEYS")}, "x": [1]},
        lambda value: _fn("visualizer_settings_contract.strip_legacy_global_technical_keys")(value)),
    "visualizer_settings_snapshot.normalize_visualizer_mode_payload": (
        lambda s: thaw(_section(s)),
        lambda value: importlib.import_module(
            "core.settings.visualizer_settings_snapshot").normalize_visualizer_mode_payload(str(value["mode"]), value)),
    "visualizer_settings_snapshot.normalize_visualizer_section_mapping": (
        lambda s: {key: v for key, v in thaw(_section(s)).items() if not key.startswith("spectrum_")},   # to fill
        lambda value: importlib.import_module(
            "core.settings.visualizer_settings_snapshot").normalize_visualizer_section_mapping(value)),
    "visualizer_view_orbit.resolve_visualizer_view_orbit": (
        lambda s: _flown_camera_section(s, "sphere"),
        lambda value: _fn("visualizer_view_orbit.resolve_visualizer_view_orbit")(value, {}, mode="sphere", values={
            key: value[key] for key in _fn("visualizer_view_orbit.get_visualizer_view_pose_keys")("sphere")
            if key in value})),
    "border_choice_input_compat.bridge_border_choices": (
        lambda s: {"ui": {"settings_borderless": True, "other": [1]}, "widgets": {"global": {"borderless": True}}},
        lambda value: _fn("border_choice_input_compat.bridge_border_choices")(value)),
    "widget_opacity_base_input_compat.bridge_widget_opacity_base": (
        lambda s: {"widget_opacity_adjust": 0.2, "other": [1]},
        lambda value: _fn("widget_opacity_base_input_compat.bridge_widget_opacity_base")(value)),
    "steam_switch_input_compat.bridge_steam_switch": (
        lambda s: {"steam": {"enabled": False}, "steam_progress": {"enabled": True}, "friend_pulse": {"enabled": True},
                   "layout_slots": {"version": 1, "slots": {"1": {"widgets": {"achievement_pulse": {"enabled": True}}}}}},
        lambda value: _fn("steam_switch_input_compat.bridge_steam_switch")(value)),
    "widget_theme_input_compat.promote_legacy_widget_theme_state": (
        lambda s: {"card_material_override": "x", "custom": {"schema_version": 2, "default_card_material_mode": "y"}},
        lambda value: _fn("widget_theme_input_compat.promote_legacy_widget_theme_state")(value)),
}


def test_no_settings_function_writes_into_an_argument():
    writes = sorted(f"{short}({param}) at line {line} ({level})"
                    for short, (params, summary) in _settings_functions().items()
                    for param, lines in summary.writes.items() if param in params
                    for line, level in lines.items())
    assert not writes, f"edit a thaw() of the argument and return it: {writes}"


def test_every_editor_is_exercised_frozen():
    unaccounted = sorted(_edit_functions() - set(CASES))
    assert not unaccounted, f"add a frozen case for: {unaccounted}"
    stale = sorted(set(CASES) - set(_public_functions()))
    assert not stale, f"no longer in core/settings: {stale}"


def test_each_named_parameter_exists_and_is_written_into():
    public = _public_functions()
    for entry in NOT_A_STORED_VALUE:
        short, _, param = entry.partition(":")
        assert short in public, f"{entry}: no such public function"
        module_name, name, _func = public[short]
        summary = _SOURCES.summary(module_name, name)
        assert param in summary.params, f"{entry}: no such parameter"
        assert param in summary.writes, f"{entry}: nothing writes into it now, so it needs no naming"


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


_CONTROL_MODULE = "core.settings._guard_control"
_CONTROL_SOURCE = '''
def _set_mode(section):
    section["mode"] = "spectrum"


def sync_mode_mirrors(section):
    section["rainbow_enabled"] = section.get("spectrum_rainbow_enabled")
    return section


def prune_retired_keys(section):
    pruned = dict(section)
    pruned.pop("retired", None)
    return pruned


def migrate_overlays(section):
    migrated = dict(section)
    migrated["fullscreen_overlays"]["corner"] = "top_left"
    return migrated


def apply_through_helper(section):
    _set_mode(section)
    return section


def thawed_edit(section):
    from core.settings.stored_values import thaw
    section = thaw(section)
    section["mode"] = "bubble"
    return section


def read_mode(section):
    return section.get("mode")


def fold_dotted(snapshot):
    folded = {}

    def assign(section, subkey, value):
        container = folded.get(section)
        if container is None:
            container = folded[section] = {}
        container[subkey] = value

    for key, value in snapshot.items():
        if "." in key:
            section, _, subkey = key.partition(".")
            assign(section, subkey, value)
        else:
            folded[key] = value
    return folded


def fold_dotted_into_copies(snapshot):
    folded = {}
    built = {}

    def assign(section, subkey, value):
        container = built.get(section)
        if container is None:
            current = folded.get(section)
            container = built[section] = dict(current) if current is not None else {}
            folded[section] = container
        container[subkey] = value

    for key, value in snapshot.items():
        if "." in key:
            section, _, subkey = key.partition(".")
            assign(section, subkey, value)
        else:
            folded[key] = value
    return folded


def stamp_every_mode(section):
    list(map(lambda mode: mode.update(stamped=True), section["modes"].values()))
    return section


def stamp_through_a_named_lambda(section):
    stamp = lambda mode: mode.setdefault("stamped", True)
    for mode in section["modes"].values():
        stamp(mode)
    return section


def add_monitor(section):
    monitors = section["monitors"]
    monitors += ["2"]
    return section


def merge_extra(section):
    section |= {"extra": True}
    return section


def count_modes(section):
    total = 0
    for _mode in section:
        total += 1
    return total
'''


def test_the_control_a_new_writer_or_editor_is_found_whatever_its_name():
    """Negative control for the discovery: names no pattern ever listed. A write into the argument (directly, into a
    value inside a shallow copy, through a private helper, a nested function, a lambda or an augmented assignment) is
    a write; an edit of the function's own copy is an editor (so it needs a frozen case); a read is neither."""
    sources = SettingsSources()
    sources.add_source(_CONTROL_MODULE, _CONTROL_SOURCE)

    def found(name):
        summary = sources.summary(_CONTROL_MODULE, name)
        return set(summary.writes), summary.edits

    assert found("sync_mode_mirrors") == ({"section"}, set())
    assert found("migrate_overlays") == ({"section"}, set())
    assert found("apply_through_helper") == ({"section"}, set())
    assert found("prune_retired_keys") == (set(), {"section"})
    assert found("thawed_edit") == (set(), {"section"})
    assert found("read_mode") == (set(), set())
    # A closure writing into a section the argument holds (normalize_sst_snapshot's old ``assign``), and the same shape
    # writing only into the copies it built.
    assert found("fold_dotted") == ({"snapshot"}, set())
    assert found("fold_dotted_into_copies") == (set(), {"snapshot"})          # an editor of its copies
    # A lambda writing into the argument's values: handed to ``map``, and bound to a name and called.
    assert found("stamp_every_mode") == ({"section"}, set())
    assert found("stamp_through_a_named_lambda") == ({"section"}, set())
    # Augmented assignment: a list's ``+=`` on a value inside the argument and a dict's ``|=`` on the argument change
    # them in place; a counter's ``+=`` is neither.
    assert found("add_monitor") == ({"section"}, set())
    assert found("merge_extra") == ({"section"}, set())
    assert found("count_modes") == (set(), set())
