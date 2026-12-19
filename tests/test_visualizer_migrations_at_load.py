"""Visualizer migrations run where input is loaded, and only there (Settings_Architecture_For_Growth, proposal 5).

One owner (``core.settings.visualizer_migrations``) migrates a stored profile at every load (before the defaults
merge), an SST import and a preset file. The hot path migrates nothing: a whole normalisation refuses input that
still holds anything a migration reads. Inputs here are synthetic old shapes (no curated preset, no operator profile);
expected values come from the bridges themselves and the canonical defaults, never pinned.
"""
from __future__ import annotations

import json
import logging
from copy import deepcopy

import pytest

from core.settings.bubble_gradient_semantics import (
    CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION,
    migrate_legacy_bubble_gradient_direction,
)
from core.settings.models import SpotifyVisualizerSettings
from core.settings.visualizer_migrations import (
    LEGACY_VISUALIZER_KEYS,
    LegacyVisualizerInput,
    find_legacy_visualizer_input,
    migrate_preset_section,
    migrate_visualizer_custom_cache,
    migrate_visualizer_section,
)
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
from core.settings.visualizer_retired_modes import RETIRED_VISUALIZER_PREFIXES
from core.settings.visualizer_settings_contract import (
    RETIRED_NEON_SURFACE_STYLES,
    SPHERE_FINISH_VALUES,
    migrate_legacy_sphere_finish_keys,
)
from core.settings.visualizer_settings_snapshot import (
    forget_canonical_visualizer_sections,
    normalize_visualizer_section_mapping,
)

_PREFIX = "widgets.spotify_visualizer"


def _canonical() -> dict:
    from core.settings.defaults import get_default_settings
    return normalize_visualizer_section_mapping(get_default_settings()["widgets"]["spotify_visualizer"],
                                                apply_preset_overlay=False)


def _old_section() -> dict:
    """A profile section from before several renames: the old Sphere material, Flicker, a shared technical key, a
    retired key, the old enabled-id list, Bubble labels in the old semantics."""
    section = _canonical()
    for key in ("sphere_finish", "extruded_bubble_ray_shimmer", "mode_activation", "bubble_gradient_semantics_version"):
        section.pop(key)
    section.update({
        "sphere_material": "Chrome",
        "extruded_bubble_ray_flicker": 0.72,
        "bar_count": 48,
        "spectrum_link_fill_border": True,
        "enabled_modes": ["spectrum", "bubble"],
        "bubble_gradient_direction": "top",
    })
    return section


@pytest.fixture(autouse=True)
def _fresh_memo():
    forget_canonical_visualizer_sections()
    yield
    forget_canonical_visualizer_sections()


def _assert_migrated(section: dict) -> None:
    assert find_legacy_visualizer_input(section) == []
    assert section["sphere_finish"] == migrate_legacy_sphere_finish_keys({"sphere_material": "Chrome"})["sphere_finish"]
    assert section["extruded_bubble_ray_shimmer"] == 0.72
    assert {mode for mode, on in section["mode_activation"].items() if on} == {"spectrum", "bubble"}
    assert section["bubble_gradient_direction"] == migrate_legacy_bubble_gradient_direction("top")
    assert section["bubble_gradient_semantics_version"] == CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION


# --- The owner ---------------------------------------------------------------------------------------------------

def test_the_section_migration_leaves_nothing_the_refusal_knows_and_is_idempotent():
    once = migrate_visualizer_section(_old_section())
    _assert_migrated(once)
    assert migrate_visualizer_section(once) == once
    assert normalize_visualizer_section_mapping(once, apply_preset_overlay=False)["sphere_finish"] == once["sphere_finish"]


@pytest.mark.parametrize("key", sorted(LEGACY_VISUALIZER_KEYS))
def test_every_key_the_refusal_knows_is_consumed_by_the_owner(key):
    value = {"enabled_modes": ["spectrum"], "sphere_material": "Chrome"}.get(key, 1)
    for scoped in (key, f"{_PREFIX}.{key}"):
        migrated = migrate_visualizer_section({**_canonical(), scoped: value})
        assert find_legacy_visualizer_input(migrated) == [], scoped


def test_a_canonical_section_passes_the_owner_unchanged():
    canonical = _canonical()
    assert migrate_visualizer_section(canonical) == canonical
    assert find_legacy_visualizer_input(canonical) == []


# --- The refusal -------------------------------------------------------------------------------------------------

def _legacy_inputs():
    canonical = _canonical()
    keys = [{key: 1} for key in sorted(LEGACY_VISUALIZER_KEYS)]
    keys += [{f"{_PREFIX}.{key}": 1} for key in sorted(LEGACY_VISUALIZER_KEYS)[:3]]
    keys += [{f"{prefix}x": 1} for prefix in RETIRED_VISUALIZER_PREFIXES]
    values = [
        {"mode": "sine_wave"},
        {"mode_activation": {**canonical["mode_activation"], "sine_wave": True}},
        {"shockwave_grid_wire_display": sorted(RETIRED_NEON_SURFACE_STYLES)[0]},
        {"sphere_finish": "Chrome"},
        {"bubble_gradient_semantics_version": CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION - 1},
    ]
    return [{**canonical, **change} for change in keys + values]


@pytest.mark.parametrize("data", _legacy_inputs(), ids=lambda data: "legacy")
def test_the_hot_path_refuses_what_a_migration_reads(data):
    with pytest.raises(LegacyVisualizerInput):
        SpotifyVisualizerSettings.from_mapping(data, apply_preset_overlay=False)
    with pytest.raises(LegacyVisualizerInput):
        normalize_visualizer_section_mapping(data, apply_preset_overlay=False)


def test_the_refusal_control_a_hot_path_without_it_migrates_or_drops_quietly(monkeypatch):
    """Negative control: with the refusal removed, the same legacy inputs pass the hot path without an error."""
    from core.settings import visualizer_migrations

    monkeypatch.setattr(visualizer_migrations, "refuse_legacy_visualizer_input", lambda *a, **k: None)
    for data in _legacy_inputs():
        try:
            SpotifyVisualizerSettings.from_mapping(data, apply_preset_overlay=False)
        except LegacyVisualizerInput:
            pytest.fail("refused without the refusal")
        except (TypeError, ValueError):
            pass                                        # a value its own coercion rejects (an old Sphere material)


def test_a_current_section_and_an_unknown_key_are_not_refused():
    canonical = _canonical()
    assert normalize_visualizer_section_mapping({**canonical, "never_a_setting": 1},
                                                apply_preset_overlay=False) == canonical
    assert set(SPHERE_FINISH_VALUES) and find_legacy_visualizer_input(
        {**canonical, "sphere_finish": sorted(SPHERE_FINISH_VALUES)[0]}) == []


# --- The seams ---------------------------------------------------------------------------------------------------

def _manager(tmp_path, org):
    from core.settings.settings_manager import SettingsManager
    return SettingsManager(organization=org, application="isolated", storage_base_dir=tmp_path)


def _store_old_profile(tmp_path, org, *, cache=None):
    from core.settings.settings_manager import SettingsManager
    manager = _manager(tmp_path, org)
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": _old_section()})
    if cache is not None:
        manager._settings.setValue("visualizer_custom_presets", cache)
    # The current schema: the load migration is not gated on an advancing schema.
    manager._settings.update_metadata(visualizer_schema_version=SettingsManager._VISUALIZER_SCHEMA_VERSION)
    assert manager.flush(timeout=5.0)


def test_a_stored_profile_is_migrated_at_every_load_before_the_defaults_merge(qt_app, tmp_path, caplog):
    org = "VisualizerMigrationsAtLoad"
    old_bubble = {"bubble_gradient_direction": "top", "bubble_big_bass_pulse": 0.5}
    cache = {"bubble": dict(old_bubble), "sine_wave": {"sine_speed": 0.9},
             "spectrum.spectrum_drop_speed": 2.4}
    _store_old_profile(tmp_path, org, cache=cache)

    with caplog.at_level(logging.INFO):
        reloaded = _manager(tmp_path, org)
    section = reloaded.get("widgets.spotify_visualizer")
    # The stored old Sphere material survives: before, the defaults merge filled the current key first (SideDefects).
    _assert_migrated(section)
    stored_cache = reloaded.get("visualizer_custom_presets")
    assert set(stored_cache) == {"bubble", "spectrum"}
    assert stored_cache["bubble"]["bubble_gradient_direction"] == migrate_legacy_bubble_gradient_direction("top")
    assert stored_cache["spectrum"]["spectrum_drop_speed"] == 2.4
    assert "[VIS_MIGRATION]" in caplog.text
    assert reloaded.flush(timeout=5.0)

    caplog.clear()
    with caplog.at_level(logging.INFO):
        again = _manager(tmp_path, org)
    assert again.get("widgets.spotify_visualizer") == section
    assert "[VIS_MIGRATION]" not in caplog.text           # idempotent: a current profile is not written again
    assert again.flush(timeout=5.0)


def test_the_profile_seam_control_without_it_the_first_normalisation_refuses(qt_app, tmp_path, monkeypatch):
    """Negative control: a load without the owner's call leaves the old keys stored, and they are refused, not
    migrated, by the next whole pass."""
    from core.settings.settings_manager import SettingsManager

    org = "VisualizerMigrationsSeamControl"
    _store_old_profile(tmp_path, org)
    monkeypatch.setattr(SettingsManager, "_migrate_visualizer_inputs_before_defaults", lambda self: None)
    reloaded = _manager(tmp_path, org)
    stored = reloaded.get("widgets.spotify_visualizer")
    assert "sphere_material" in stored
    with pytest.raises(LegacyVisualizerInput):
        normalize_visualizer_section_mapping(stored, apply_preset_overlay=False)
    assert reloaded.flush(timeout=5.0)


def test_an_sst_import_is_migrated_where_it_is_read(qt_app, tmp_path):
    from core.settings import sst_io

    path = tmp_path / "old.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": {
        "widgets": {"spotify_visualizer": _old_section()},
        "visualizer_custom_presets": {"sine_wave": {"sine_speed": 0.9}, "bubble.bubble_big_bass_pulse": 0.5},
    }}), encoding="utf-8")
    manager = _manager(tmp_path / "profile", "VisualizerMigrationsSst")
    assert sst_io.import_from_sst(manager, str(path), merge=True)
    _assert_migrated(manager.get("widgets.spotify_visualizer"))
    assert set(manager.get("visualizer_custom_presets")) >= {"bubble"}
    assert "sine_wave" not in manager.get("visualizer_custom_presets")
    assert manager.flush(timeout=5.0)


def test_a_preset_file_is_migrated_where_it_is_read():
    from core.settings.visualizer_presets import resolve_preset_payload_settings

    payload = {"name": "Preset 1 (Old)", "preset_index": 0, "snapshot": {"widgets": {"spotify_visualizer": {
        "mode": "extruded_bubble", "extruded_bubble_ray_flicker": 0.72, "rainbow_enabled": True}}}}
    resolved = resolve_preset_payload_settings("extruded_bubble", payload)
    assert resolved["extruded_bubble_ray_shimmer"] == 0.72
    assert find_legacy_visualizer_input(resolved) == []
    # The preset's own older shapes run first: the same section, migrated by the owner alone, resolves the same.
    assert migrate_preset_section("extruded_bubble", payload["snapshot"]["widgets"]["spotify_visualizer"])[
        "extruded_bubble_ray_shimmer"] == 0.72


def test_a_custom_cache_entry_keeps_only_its_mode_and_its_camera():
    cache = {"bubble": {"bubble_big_bass_pulse": 0.5, "monitor": "2", "starting_view": {"x": 1}}}
    migrated = migrate_visualizer_custom_cache(deepcopy(cache))
    entry = migrated["bubble"]
    assert entry["bubble_big_bass_pulse"] == 0.5 and entry["starting_view"] == {"x": 1}
    assert "monitor" not in entry
    assert all(key.startswith("bubble_") for key in set(entry) - {"starting_view"})
    assert migrate_visualizer_custom_cache(migrated) == migrated
    assert set(migrate_visualizer_custom_cache({mode: {} for mode in VISUALIZER_MODE_IDS})) == set(VISUALIZER_MODE_IDS)
