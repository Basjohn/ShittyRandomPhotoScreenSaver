"""Visualizer migrations run where input is loaded, and only there (Settings_Architecture, proposal 5).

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
from core.settings.models import VisualizerSettings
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
        VisualizerSettings.from_mapping(data, apply_preset_overlay=False)
    with pytest.raises(LegacyVisualizerInput):
        normalize_visualizer_section_mapping(data, apply_preset_overlay=False)


def test_the_refusal_control_a_hot_path_without_it_migrates_or_drops_quietly(monkeypatch):
    """Negative control: with the refusal removed, the same legacy inputs pass the hot path without an error."""
    from core.settings import visualizer_migrations

    monkeypatch.setattr(visualizer_migrations, "refuse_legacy_visualizer_input", lambda *a, **k: None)
    for data in _legacy_inputs():
        try:
            VisualizerSettings.from_mapping(data, apply_preset_overlay=False)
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


def test_concrete_rains_older_rows_are_split_or_dropped_and_lend_their_value_to_nothing_else(qt_app, tmp_path):
    """One size of splash became a kick's and a snare's; what moved the lamps is gone, and the lamps' sparks, the road's waves
    and the beat in the windows, which are other things, start from their own defaults: in the profile, a Custom entry and
    a preset file."""
    canonical = _canonical()
    fresh = ("concrete_rain_kick_size", "concrete_rain_snare_size", "concrete_rain_flares", "concrete_rain_waves", "concrete_rain_window_beat")
    gone = {f"concrete_rain_{name}_light": 0.123 for name in ("hit", "voice", "kick", "snare")}
    old = {**{key: value for key, value in canonical.items() if key not in fresh}, "concrete_rain_strike_size": 0.456, **gone}

    org = "ConcreteRainOlderRows"
    manager = _manager(tmp_path, org)
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": old})
    manager._settings.setValue("visualizer_custom_presets", {"concrete_rain": {k: v for k, v in old.items() if k.startswith("concrete_rain_")}})
    assert manager.flush(timeout=5.0)
    reloaded = _manager(tmp_path, org)
    section, custom = reloaded.get("widgets.spotify_visualizer"), reloaded.get("visualizer_custom_presets")["concrete_rain"]
    preset = migrate_preset_section("concrete_rain", {k: v for k, v in old.items() if k.startswith("concrete_rain_")})
    for held in (section, custom, preset):
        assert not {*gone, "concrete_rain_strike_size"} & set(held)
        assert held["concrete_rain_kick_size"] == held["concrete_rain_snare_size"] == 0.456
        assert 0.123 not in [value for value in held.values() if type(value) is float]
    for key in fresh[2:]:
        assert section[key] == canonical[key]
    # The windows followed the voice for a day: what that row was set to is how far they follow the drums.
    renamed = migrate_preset_section("concrete_rain", {"mode": "concrete_rain", "concrete_rain_window_voice": 0.37})
    assert renamed["concrete_rain_window_beat"] == 0.37 and "concrete_rain_window_voice" not in renamed
    assert reloaded.visualizer_quarantine() == []
    assert reloaded.flush(timeout=5.0)


def test_a_custom_cache_entry_keeps_only_its_mode_and_its_camera():
    cache = {"bubble": {"bubble_big_bass_pulse": 0.5, "monitor": "2", "starting_view": {"x": 1}}}
    migrated = migrate_visualizer_custom_cache(deepcopy(cache))
    entry = migrated["bubble"]
    assert entry["bubble_big_bass_pulse"] == 0.5 and entry["starting_view"] == {"x": 1}
    assert "monitor" not in entry
    assert all(key.startswith("bubble_") for key in set(entry) - {"starting_view"})
    assert migrate_visualizer_custom_cache(migrated) == migrated
    assert set(migrate_visualizer_custom_cache({mode: {} for mode in VISUALIZER_MODE_IDS})) == set(VISUALIZER_MODE_IDS)


# --- The owner never changes its input (the profile seam reads the stored values without copying them) -----------

def _frozen_sections():
    from pathlib import Path
    root = Path(__file__).resolve().parent / "fixtures" / "visualizer_frozen_settings"
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(root.glob("*.json"))]


@pytest.mark.parametrize("data", [*_frozen_sections(), _old_section(), *_legacy_inputs()], ids=lambda data: "input")
def test_the_owner_never_changes_what_it_is_given(data):
    given = deepcopy(data)
    migrate_visualizer_section(data, schema_version=0)
    migrate_visualizer_custom_cache({"bubble": data, "spectrum.spectrum_drop_speed": 2.4}, raw_profile_source=data,
                                    schema_version=0)
    assert data == given


# --- What no migration consumes is quarantined, never left to stick the profile ----------------------------------

_UNMIGRATABLE = "zz_unmigratable_legacy_key"
_UNMIGRATABLE_OWNED = "bubble_zz_unmigratable_legacy_key"   # a Custom entry keeps only its mode's keys


@pytest.fixture
def unmigratable(monkeypatch):
    """A legacy key the refusal knows and no migration consumes: what a failed or missing migration leaves behind."""
    from core.settings import visualizer_migrations
    monkeypatch.setattr(visualizer_migrations, "LEGACY_VISUALIZER_KEYS",
                        visualizer_migrations.LEGACY_VISUALIZER_KEYS | {_UNMIGRATABLE, _UNMIGRATABLE_OWNED})
    return _UNMIGRATABLE


def _store_stuck_profile(tmp_path, org):
    manager = _manager(tmp_path, org)
    section = {**manager.get("widgets")["spotify_visualizer"], _UNMIGRATABLE: [1, 2], "sphere_material": "Chrome"}
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    manager._settings.setValue("visualizer_custom_presets",
                               {"bubble": {"bubble_big_bass_pulse": 0.5, _UNMIGRATABLE_OWNED: "kept"}})
    assert manager.flush(timeout=5.0)


def test_what_no_migration_consumes_is_quarantined_and_the_rest_loads(qt_app, tmp_path, unmigratable):
    org = "VisualizerQuarantine"
    _store_stuck_profile(tmp_path, org)
    reloaded = _manager(tmp_path, org)
    section = reloaded.get("widgets.spotify_visualizer")
    assert unmigratable not in section
    assert "sphere_material" not in section                                         # migrated, not set aside
    normalize_visualizer_section_mapping(section, apply_preset_overlay=False)       # not stuck: nothing refused
    assert _UNMIGRATABLE_OWNED not in reloaded.get("visualizer_custom_presets")["bubble"]
    [record] = reloaded.visualizer_quarantine()
    assert record["section"] == {unmigratable: [1, 2]}       # kept value for value; the migratable key is not here
    assert record["custom_cache"] == {"bubble": {_UNMIGRATABLE_OWNED: "kept"}}
    # Told once: the first Settings open takes the notice, the next finds none.
    notice = reloaded.take_visualizer_quarantine_notice()
    assert notice and "set aside" in notice
    assert reloaded.take_visualizer_quarantine_notice() is None
    assert reloaded.flush(timeout=5.0)
    again = _manager(tmp_path, org)
    assert again.take_visualizer_quarantine_notice() is None
    assert again.visualizer_quarantine() == [record]                               # on disk, not grown by a reload
    assert again.flush(timeout=5.0)


def test_the_quarantine_control_without_it_the_profile_is_stuck(qt_app, tmp_path, unmigratable, monkeypatch):
    """Negative control: with nothing set aside, the stored section keeps the key and every normalisation refuses."""
    from core.settings import visualizer_migrations
    monkeypatch.setattr(visualizer_migrations, "quarantine_unmigrated_visualizer_input", lambda data: (dict(data), {}))
    org = "VisualizerQuarantineControl"
    _store_stuck_profile(tmp_path, org)
    reloaded = _manager(tmp_path, org)
    section = reloaded.get("widgets.spotify_visualizer")
    assert unmigratable in section
    with pytest.raises(LegacyVisualizerInput):
        normalize_visualizer_section_mapping(section, apply_preset_overlay=False)
    assert reloaded.take_visualizer_quarantine_notice() is None
    assert reloaded.flush(timeout=5.0)


def test_only_a_malformed_custom_entry_is_set_aside_and_the_rest_of_the_cache_loads(qt_app, tmp_path):
    org = "VisualizerQuarantineMalformedEntry"
    manager = _manager(tmp_path, org)
    manager._settings.setValue("visualizer_custom_presets",
                               {"not-a-mode": {"x": 1}, "bubble": {"bubble_big_bass_pulse": 0.5}})
    assert manager.flush(timeout=5.0)
    reloaded = _manager(tmp_path, org)
    assert reloaded.get("visualizer_custom_presets")["bubble"]["bubble_big_bass_pulse"] == 0.5
    [record] = reloaded.visualizer_quarantine()
    assert record["custom_cache"] == {"not-a-mode": {"x": 1}} and record["section"] == {}
    assert reloaded.flush(timeout=5.0)


def _store_old_rays(tmp_path, org):
    manager = _manager(tmp_path, org)
    section = {**manager.get("widgets")["spotify_visualizer"], "extruded_bubble_ray_flicker": 0.72, "bar_count": 48}
    section.pop("extruded_bubble_ray_shimmer")
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    assert manager.flush(timeout=5.0)


def test_a_step_refusing_its_data_sets_aside_only_the_keys_it_owns(qt_app, tmp_path, monkeypatch):
    from core.settings import visualizer_migrations

    def refuse(data, **_kwargs):
        raise ValueError("a malformed Flicker")
    org = "VisualizerQuarantineStep"
    _store_old_rays(tmp_path, org)
    monkeypatch.setattr(visualizer_migrations, "migrate_extruded_bubble_ray_controls", refuse)
    reloaded = _manager(tmp_path, org)
    section = reloaded.get("widgets.spotify_visualizer")
    assert "extruded_bubble_ray_flicker" not in section
    assert "bar_count" not in section                       # another step's key still migrates, not set aside
    [record] = reloaded.visualizer_quarantine()
    assert record["section"] == {"extruded_bubble_ray_flicker": 0.72}
    assert record["failed_steps"] == ["Extruded Bubble rays: ValueError: a malformed Flicker"]
    assert reloaded.flush(timeout=5.0)


def _session_is_normal(manager):
    """What a session needs of a migrated section: it normalises, any widget's Save writes, the saver's activation
    resolves."""
    from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
    section = manager.get("widgets.spotify_visualizer")
    normalize_visualizer_section_mapping(section, apply_preset_overlay=False)
    widgets = manager.get("widgets")
    clock = dict(widgets["clock"])
    clock["enabled"] = not clock.get("enabled", True)
    manager.set("widgets", {**widgets, "clock": clock})                     # a non-Visualizer widget's Save
    assert manager.get("widgets")["clock"]["enabled"] is clock["enabled"]
    resolve_visualizer_mode_activation(section, section["mode"])


def test_a_step_failing_once_for_no_fault_of_the_data_is_retried_in_process(qt_app, tmp_path, monkeypatch):
    from core.settings import visualizer_migrations
    calls = []
    original = visualizer_migrations.migrate_extruded_bubble_ray_controls

    def once_not_ready(data, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("the catalogue is not ready")
        return original(data, **kwargs)
    org = "VisualizerRetryOnce"
    _store_old_rays(tmp_path, org)
    monkeypatch.setattr(visualizer_migrations, "migrate_extruded_bubble_ray_controls", once_not_ready)
    loaded = _manager(tmp_path, org)
    section = loaded.get("widgets.spotify_visualizer")
    assert section["extruded_bubble_ray_shimmer"] == 0.72 and "extruded_bubble_ray_flicker" not in section
    assert loaded.visualizer_quarantine() == [] and loaded.take_visualizer_quarantine_notice() is None
    _session_is_normal(loaded)
    assert loaded.flush(timeout=5.0)


def test_a_step_failing_twice_sets_its_keys_aside_and_the_session_runs_migrated(qt_app, tmp_path, monkeypatch):
    from core.settings import visualizer_migrations

    def not_ready(data, **_kwargs):
        raise RuntimeError("the catalogue is not ready")
    org = "VisualizerRetryTwice"
    _store_old_rays(tmp_path, org)
    monkeypatch.setattr(visualizer_migrations, "migrate_extruded_bubble_ray_controls", not_ready)
    loaded = _manager(tmp_path, org)
    section = loaded.get("widgets.spotify_visualizer")
    assert "extruded_bubble_ray_flicker" not in section and "bar_count" not in section
    [record] = loaded.visualizer_quarantine()
    assert record["section"] == {"extruded_bubble_ray_flicker": 0.72}      # kept there, nothing lost
    assert "failed again after one retry" in record["failed_steps"][0]
    assert loaded.take_visualizer_quarantine_notice()
    _session_is_normal(loaded)
    assert loaded.flush(timeout=5.0)


def test_the_control_without_setting_aside_a_session_on_unmigrated_data_cannot_save(qt_app, tmp_path, monkeypatch):
    """Negative control: with the failing step's keys left live, any widget's Save refuses the whole section."""
    from core.settings import visualizer_migrations

    def not_ready(data, **_kwargs):
        raise RuntimeError("the catalogue is not ready")
    org = "VisualizerRetryTwiceControl"
    _store_old_rays(tmp_path, org)
    monkeypatch.setattr(visualizer_migrations, "migrate_extruded_bubble_ray_controls", not_ready)
    monkeypatch.setattr(visualizer_migrations, "quarantine_unmigrated_visualizer_input", lambda data: (dict(data), {}))
    loaded = _manager(tmp_path, org)
    with pytest.raises(LegacyVisualizerInput):
        _session_is_normal(loaded)
    assert loaded.flush(timeout=5.0)


def _store_borrowed_profile(tmp_path, org):
    """A profile from before Sphere owned its response profile: no Sphere technical keys, Spectrum's own values
    differing from Sphere's defaults (what the lender promotion carries over), an older schema."""
    from core.settings.settings_manager import SettingsManager
    manager = _manager(tmp_path, org)
    section = dict(manager.get("widgets")["spotify_visualizer"])
    for key in [key for key in section if key.startswith("sphere_") and key.endswith(("_sensitivity", "_bar_count"))]:
        section.pop(key)
    borrowed = {"spectrum_sensitivity": 0.37, "spectrum_bar_count": 41}
    section.update(borrowed)
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    older = SettingsManager._VISUALIZER_SCHEMA_VERSION - 1
    manager._settings.update_metadata(visualizer_schema_version=older)
    assert manager.flush(timeout=5.0)
    return borrowed, older


def test_a_step_owning_no_stored_key_is_skipped_for_the_session_and_reruns_unpreempted(qt_app, tmp_path,
                                                                                       monkeypatch):
    from core.settings import visualizer_migrations
    from core.settings.default_contract import require_canonical_default
    from core.settings.settings_manager import SettingsManager

    def not_ready(data, **_kwargs):
        raise RuntimeError("the catalogue is not ready")
    org = "VisualizerNoKeyStep"
    borrowed, older = _store_borrowed_profile(tmp_path, org)
    for key, value in borrowed.items():
        assert require_canonical_default(f"{_PREFIX}.{key.replace('spectrum_', 'sphere_')}") != value
    with monkeypatch.context() as patch:
        patch.setattr(visualizer_migrations, "migrate_profile_lender_owned_settings", not_ready)
        skipped = _manager(tmp_path, org)
        assert skipped.visualizer_quarantine() == []                       # nothing of the user's to set aside
        _session_is_normal(skipped)
        assert skipped._visualizer_schema_version() == older                # not stamped: the step runs again
        assert skipped.flush(timeout=5.0)
    rerun = _manager(tmp_path, org)
    section = rerun.get("widgets.spotify_visualizer")
    # The merge filled Sphere's keys with defaults for the skipped session; the rerun still promotes the borrowed values.
    assert section["sphere_sensitivity"] == borrowed["spectrum_sensitivity"]
    assert section["sphere_bar_count"] == borrowed["spectrum_bar_count"]
    assert rerun._visualizer_schema_version() == SettingsManager._VISUALIZER_SCHEMA_VERSION
    assert rerun._settings.metadata().get("visualizer_migration_pending") is None
    assert rerun.flush(timeout=5.0)


def _quarantine_again(tmp_path, org, value):
    """A build beside this one writes an old key again; this build's next load sets it aside."""
    manager = _manager(tmp_path, org)
    section = {**manager.get("widgets")["spotify_visualizer"], _UNMIGRATABLE: value}
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    assert manager.flush(timeout=5.0)
    loaded = _manager(tmp_path, org)
    assert loaded.flush(timeout=5.0)
    return loaded


def test_the_same_input_set_aside_again_is_kept_once_and_new_input_is_told_again(qt_app, tmp_path, unmigratable):
    org = "VisualizerQuarantineRepeat"
    first = _quarantine_again(tmp_path, org, "a")
    assert first.take_visualizer_quarantine_notice()
    assert first.flush(timeout=5.0)
    repeat = _quarantine_again(tmp_path, org, "a")
    assert [record["section"] for record in repeat.visualizer_quarantine()] == [{unmigratable: "a"}]
    assert repeat.take_visualizer_quarantine_notice() is None          # the same input: not told twice
    second = _quarantine_again(tmp_path, org, "b")
    assert second.take_visualizer_quarantine_notice()                  # new input: told again
    assert [record["section"] for record in second.visualizer_quarantine()] == [{unmigratable: "a"},
                                                                               {unmigratable: "b"}]
    assert second.flush(timeout=5.0)


def test_the_quarantine_keeps_only_the_newest_records(qt_app, tmp_path, unmigratable):
    from core.settings.settings_manager import SettingsManager
    org = "VisualizerQuarantineLimit"
    limit = SettingsManager.VISUALIZER_QUARANTINE_LIMIT
    for index in range(limit + 2):
        loaded = _quarantine_again(tmp_path, org, index)
    assert [record["section"][unmigratable] for record in loaded.visualizer_quarantine()] == list(range(2, limit + 2))


def test_the_settings_window_shows_the_quarantine_notice_once(monkeypatch):
    from types import SimpleNamespace
    from ui import settings_dialog
    shown = []
    monkeypatch.setattr(settings_dialog.StyledPopup, "show_warning",
                        staticmethod(lambda parent, title, message, *a, **k: shown.append((title, message))))
    notices = iter(["Some old Visualizer settings could not be carried over.", None])
    owner = SimpleNamespace(_settings=SimpleNamespace(take_visualizer_quarantine_notice=lambda: next(notices)))
    settings_dialog.SettingsDialog._show_visualizer_quarantine_notice(owner)
    settings_dialog.SettingsDialog._show_visualizer_quarantine_notice(owner)
    assert shown == [("Old Visualizer Settings Set Aside", "Some old Visualizer settings could not be carried over.")]


# --- A label written through the store is current ------------------------------------------------------------------

def test_an_unstamped_bubble_label_written_through_the_store_is_current(qt_app, tmp_path):
    """The SST round trip relies on it: the store writes labels in the current semantics, so a later load never
    migrates them again. Negative control beside it: the old semantics would have moved this label."""
    org = "VisualizerBubbleLabelCurrent"
    label = "left"
    assert migrate_legacy_bubble_gradient_direction(label) != label
    manager = _manager(tmp_path, org)
    section = {**manager.get("widgets")["spotify_visualizer"], "bubble_gradient_direction": label}
    section.pop("bubble_gradient_semantics_version", None)
    manager.set("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    stored = manager.get("widgets.spotify_visualizer")
    assert stored["bubble_gradient_direction"] == label
    assert stored["bubble_gradient_semantics_version"] == CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION
    assert manager.flush(timeout=5.0)
    assert _manager(tmp_path, org).get("widgets.spotify_visualizer")["bubble_gradient_direction"] == label


# --- The flat dotted SST form is migrated like the nested one -------------------------------------------------------

def test_the_flat_dotted_sst_form_is_migrated_like_the_nested_one():
    from core.settings.sst_io import normalize_sst_snapshot
    flat = {f"widgets.spotify_visualizer.{key}": value for key, value in _old_section().items()}
    flat["widgets.clock.enabled"] = False
    normalized = normalize_sst_snapshot(flat)
    widgets = normalized["widgets"]
    assert not [key for key in widgets if "." in key]
    _assert_migrated(widgets["spotify_visualizer"])
    assert widgets["clock"] == {"enabled": False}
    nested = normalize_sst_snapshot({"widgets": {"spotify_visualizer": _old_section()}})
    assert widgets["spotify_visualizer"] == nested["widgets"]["spotify_visualizer"]


def test_a_load_where_the_skipped_step_fails_again_writes_nothing(qt_app, tmp_path, monkeypatch):
    """Every saver launch is a load: while a no-key step keeps failing, a load that changes nothing must not write."""
    from core.settings import visualizer_migrations
    from core.settings.json_store import JsonSettingsStore

    def not_ready(data, **_kwargs):
        raise RuntimeError("the catalogue is not ready")
    org = "VisualizerNoKeyStepQuiet"
    _store_borrowed_profile(tmp_path, org)
    monkeypatch.setattr(visualizer_migrations, "migrate_profile_lender_owned_settings", not_ready)
    first = _manager(tmp_path, org)
    assert first.flush(timeout=5.0)
    writes = []
    set_value, update_metadata = JsonSettingsStore.setValue, JsonSettingsStore.update_metadata

    def counting_set(self, key, value):
        changed = set_value(self, key, value)
        if changed and key in ("widgets", "visualizer_custom_presets"):
            writes.append(key)
        return changed

    def counting_meta(self, **entries):
        before = dict(self.metadata())
        update_metadata(self, **entries)
        writes.extend(name for name in entries if self.metadata().get(name) != before.get(name))
    monkeypatch.setattr(JsonSettingsStore, "setValue", counting_set)
    monkeypatch.setattr(JsonSettingsStore, "update_metadata", counting_meta)
    again = _manager(tmp_path, org)
    assert writes == []
    assert again._settings.metadata()["visualizer_migration_pending"]          # still owed to the next load
    assert again.flush(timeout=5.0)


def test_a_custom_entry_whose_lender_step_was_skipped_is_promoted_at_the_rerun(qt_app, tmp_path, monkeypatch):
    """A Custom write in the held session fills the entry's missing keys from the defaults; they are recorded, so the
    next load's promotion still writes them. The promotion is a stand-in (presets are authored content)."""
    from core.settings import visualizer_migrations
    from core.settings.visualizer_presets import normalize_visualizer_custom_snapshot_cache

    def not_ready(data, **_kwargs):
        raise RuntimeError("the catalogue is not ready")

    def promote(data, **_kwargs):
        promoted = dict(data)
        promoted.setdefault("extruded_spectrum_sensitivity", 0.123)
        return promoted
    org = "VisualizerNoKeyStepCustom"
    manager = _manager(tmp_path, org)
    manager._settings.setValue("visualizer_custom_presets",
                               {"extruded_spectrum": {"extruded_spectrum_bar_count": 30}})
    assert manager.flush(timeout=5.0)
    with monkeypatch.context() as patch:
        patch.setattr(visualizer_migrations, "migrate_profile_lender_owned_settings", not_ready)
        held = _manager(tmp_path, org)
        cache = held.get("visualizer_custom_presets")
        assert "extruded_spectrum_sensitivity" not in cache["extruded_spectrum"]
        held.set("visualizer_custom_presets", normalize_visualizer_custom_snapshot_cache(cache))   # a Custom write
        assert "extruded_spectrum_sensitivity" in held.get("visualizer_custom_presets")["extruded_spectrum"]
        assert held.flush(timeout=5.0)
    with monkeypatch.context() as patch:
        patch.setattr(visualizer_migrations, "migrate_profile_lender_owned_settings", promote)
        rerun = _manager(tmp_path, org)
        entry = rerun.get("visualizer_custom_presets")["extruded_spectrum"]
        assert entry["extruded_spectrum_sensitivity"] == 0.123
        assert entry["extruded_spectrum_bar_count"] == 30
        assert rerun.flush(timeout=5.0)
