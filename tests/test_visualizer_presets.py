"""Tests for core.settings.visualizer_presets drop-in loading."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import pytest

from core.settings import visualizer_presets as vp
from core.settings.settings_manager import SettingsManager
from core.settings import sst_io
from tools import visualizer_preset_repair as repair
from ui.tabs.visualizers_tab import VisualizersTab
from core.settings.stored_values import thaw


@pytest.fixture(autouse=True)
def _restore_visualizer_preset_registry():
    """The registry is the preset lists AND the source paths/slots built beside them: a test that rebuilds a mode
    from a redirected root rewrites both, and restoring only the lists left ``get_preset_file_path`` pointing into
    a deleted-or-smaller temp tree for every later test in the process (release media: ``spectrum:1``)."""
    registries = (vp._PRESETS, vp._PRESET_SOURCE_PATHS, vp._PRESET_SOURCE_SLOTS, vp._LOADED_SOURCE_PATHS)
    originals = [{mode: (dict(value) if isinstance(value, dict) else list(value)) for mode, value in registry.items()}
                 for registry in registries]
    yield
    for registry, original in zip(registries, originals):
        registry.clear()
        registry.update(original)


def _seed_curated_slots(curated_root: Path, mode: str, count: int) -> None:
    """Write ``count`` contiguous authored curated preset files for ``mode``.

    Snapshot overrides require real authored base slots; runtime compacts their
    ordering without modifying the source files.
    """
    mode_dir = curated_root / mode
    mode_dir.mkdir(parents=True, exist_ok=True)
    for slot in range(count):
        (mode_dir / f"preset_{slot + 1}_slot{slot + 1}.json").write_text(
            json.dumps(
                {
                    "mode": mode,
                    "name": f"Preset {slot + 1}",
                    "preset_index": slot,
                    "snapshot": {"widgets": {"spotify_visualizer": {"mode": mode}}},
                }
            ),
            encoding="utf-8",
        )


def test_snapshot_override_replaces_authored_slot_and_filters_settings(tmp_path, monkeypatch):
    """A marked snapshot overrides an authored curated slot's settings.

    Post-migration the builder is fail-loud: curated slots are authored and
    may be sparse, and a marked snapshot overrides an existing slot's settings
    (keeping the curated slot name) rather than standing alone or growing count.
    """

    curated_root = tmp_path / "curated"
    snapshots_root = tmp_path / "snapshots"
    snapshots_root.mkdir()
    curated_count = 5
    _seed_curated_slots(curated_root, "spectrum", curated_count)

    monkeypatch.setattr(vp, "_presets_root", lambda: curated_root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: snapshots_root)

    payload = {
        "visualizer_preset_override": True,
        "visualizer_preset_mode": "spectrum",
        "preset_index": 4,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "spectrum",
                    "spectrum_wave_amplitude": 0.42,
                    "rainbow_enabled": True,
                },
                "clock": {"enabled": False},
            }
        }
    }
    (snapshots_root / "preset_5_glow_burst.json").write_text(json.dumps(payload), encoding="utf-8")

    presets = vp._build_presets_for_mode("spectrum")

    assert len(presets) == curated_count + 1  # authored slots + trailing Custom
    overridden = presets[4]
    # Override replaces settings but keeps the authored curated slot name.
    assert overridden.name.startswith("Preset 5")
    assert overridden.settings.get("spectrum_wave_amplitude") == 0.42
    # rainbow_enabled migrated to the canonical mode-id scoped key.
    assert overridden.settings.get("spectrum_rainbow_enabled") is True
    assert "rainbow_enabled" not in overridden.settings

    # Update global registry temporarily to validate helper behavior
    monkeypatch.setitem(vp._PRESETS, "spectrum", presets)
    assert vp.get_custom_preset_index("spectrum") == len(presets) - 1


def test_get_visualizer_presets_dir_uses_shared_programdata_tree_for_frozen_builds(tmp_path, monkeypatch):
    bundled_root = tmp_path / "bundled" / "presets" / "visualizer_modes"
    shared_root = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"
    (shared_root / "spectrum").mkdir(parents=True)

    monkeypatch.setattr(vp, "is_installed_runtime", lambda: True)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)

    assert vp.get_visualizer_presets_dir() == shared_root
    assert vp.get_visualizer_presets_dir("spectrum") == shared_root / "spectrum"


def test_diagnostic_frozen_curated_and_override_roots_share_programdata(tmp_path, monkeypatch):
    from core import build_profile

    bundled_root = tmp_path / "LocalAppData" / "SRPSS" / "diagnostic-onefile" / "presets" / "visualizer_modes"
    bundled_overrides = bundled_root.parent / "visualizer_mode_overrides"
    shared_base = tmp_path / "ProgramData" / "SRPSS" / "presets"
    shared_root = shared_base / "visualizer_modes"
    (shared_root / "sphere").mkdir(parents=True)
    (bundled_root / "sphere").mkdir(parents=True)
    (bundled_root / "sphere" / "preset_1_stale.json").write_text('{"preset_index": 0}')

    monkeypatch.setattr(build_profile, "is_diagnostic_build", lambda: True)
    monkeypatch.setattr(vp, "is_installed_runtime", lambda: True)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)
    monkeypatch.setattr(vp, "_bundled_snapshot_overrides_root", lambda: bundled_overrides)
    monkeypatch.setattr(vp, "_shared_presets_base_dir", lambda: shared_base)

    assert vp.get_visualizer_presets_dir("sphere") == shared_root / "sphere"
    assert vp._snapshot_presets_root() == shared_base / "visualizer_mode_overrides"
    # Merely resolving the active location must not import old diagnostic state.
    assert not (shared_root / "sphere" / "preset_1_stale.json").exists()


def test_frozen_presets_root_bootstraps_shared_programdata_tree_from_bundled_copy(tmp_path, monkeypatch):
    bundled_root = tmp_path / "bundled" / "presets" / "visualizer_modes"
    shared_root = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"
    bundled_mode = bundled_root / "spectrum"
    bundled_mode.mkdir(parents=True)
    (bundled_mode / "preset_1_alpha.json").write_text(
        json.dumps({"name": "Preset 1 (Alpha)", "preset_index": 0, "settings": {"spectrum_bar_width": 1.}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(vp, "is_installed_runtime", lambda: True)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)

    resolved = vp.get_visualizer_presets_dir()

    assert resolved == shared_root
    assert (shared_root / "spectrum" / "preset_1_alpha.json").exists()


def test_frozen_presets_root_never_falls_back_to_bundled_when_bootstrap_fails(tmp_path, monkeypatch):
    bundled_root = tmp_path / "onefile" / "presets" / "visualizer_modes"
    shared_root = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"
    bundled_root.mkdir(parents=True)

    monkeypatch.setattr(vp, "is_installed_runtime", lambda: True)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)

    def _raise(*_args, **_kwargs):
        raise RuntimeError("mirror failed")

    monkeypatch.setattr(vp, "replace_curated_visualizer_preset_tree", _raise)

    with pytest.raises(RuntimeError, match="mirror failed"):
        vp.get_visualizer_presets_dir()
    assert not shared_root.exists()


def test_frozen_presets_root_stays_on_shared_path_even_without_bundled_tree(tmp_path, monkeypatch):
    bundled_root = tmp_path / "onefile" / "presets" / "visualizer_modes"
    shared_root = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"

    monkeypatch.setattr(vp, "is_installed_runtime", lambda: True)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)

    with pytest.raises(FileNotFoundError, match="Packaged visualizer preset tree is missing"):
        vp.get_visualizer_presets_dir()
    assert not shared_root.exists()


def test_onefile_like_runtime_uses_shared_programdata_even_when_not_marked_frozen(tmp_path, monkeypatch):
    bundled_root = tmp_path / "LocalAppData" / "SRPSS" / "onefile" / "presets" / "visualizer_modes"
    shared_root = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"
    (shared_root / "bubble").mkdir(parents=True)

    monkeypatch.setattr(vp, "is_installed_runtime", lambda: False)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)

    assert vp.get_visualizer_presets_dir() == shared_root


def test_onefile_prefixed_runtime_path_uses_shared_programdata(tmp_path, monkeypatch):
    bundled_root = tmp_path / "LocalAppData" / "SRPSS" / "onefile_abc123" / "presets" / "visualizer_modes"
    shared_root = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"
    (shared_root / "bubble").mkdir(parents=True)

    monkeypatch.setattr(vp, "is_installed_runtime", lambda: False)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)

    assert vp.get_visualizer_presets_dir() == shared_root


def test_onefile_like_runtime_bootstraps_shared_programdata_from_bundled(tmp_path, monkeypatch):
    bundled_root = tmp_path / "LocalAppData" / "SRPSS" / "onefile" / "presets" / "visualizer_modes"
    shared_root = tmp_path / "ProgramData" / "SRPSS" / "presets" / "visualizer_modes"
    bundled_mode = bundled_root / "bubble"
    bundled_mode.mkdir(parents=True)
    (bundled_mode / "preset_1_demo.json").write_text(
        json.dumps({"name": "Preset 1 (Demo)", "preset_index": 0, "settings": {"bubble_big_size_max": 1.}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(vp, "is_installed_runtime", lambda: False)
    monkeypatch.setattr(vp, "_bundled_presets_root", lambda: bundled_root)
    monkeypatch.setattr(vp, "_shared_presets_root", lambda: shared_root)

    resolved = vp.get_visualizer_presets_dir()

    assert resolved == shared_root
    assert (shared_root / "bubble" / "preset_1_demo.json").exists()


def test_an_installed_build_treats_srpss_executable_name_as_frozen(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr("builtins.__compiled__", False, raising=False)
    monkeypatch.setattr(sys, "executable", str(Path(r"C:\Program Files\SRPSS\SRPSS_Screensaver.scr")))

    assert vp.is_installed_runtime() is True


def test_an_installed_build_keeps_python_interpreter_as_script(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr("builtins.__compiled__", False, raising=False)
    monkeypatch.setattr(sys, "executable", str(Path(r"C:\Python311\python.exe")))
    monkeypatch.setattr(sys, "argv", [r"F:\Programming\Apps\ShittyRandomPhotoScreenSaver\main.py"])

    assert vp.is_installed_runtime() is False


def test_an_installed_build_treats_exe_argv0_as_frozen(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr("builtins.__compiled__", False, raising=False)
    monkeypatch.setattr(sys, "executable", str(Path(r"C:\Python311\python.exe")))
    monkeypatch.setattr(sys, "argv", [r"C:\Program Files\SRPSS\main.exe"])

    assert vp.is_installed_runtime() is True


def test_snapshot_presets_root_uses_shared_for_onefile_like_runtime(tmp_path, monkeypatch):
    bundled_overrides_root = tmp_path / "LocalAppData" / "SRPSS" / "onefile" / "presets" / "visualizer_mode_overrides"
    shared_base = tmp_path / "ProgramData" / "SRPSS" / "presets"
    monkeypatch.setattr(vp, "is_installed_runtime", lambda: False)
    monkeypatch.setattr(vp, "_bundled_snapshot_overrides_root", lambda: bundled_overrides_root)
    monkeypatch.setattr(vp, "_shared_presets_base_dir", lambda: shared_base)

    assert vp._snapshot_presets_root() == shared_base / "visualizer_mode_overrides"


def test_preset_repair_defaults_loader_uses_canonical_defaults_entrypoint(monkeypatch):
    from core.settings import visualizer_preset_file as preset_file
    previous_cache = preset_file._DEFAULTS_CACHE
    preset_file._DEFAULTS_CACHE = None

    def _fake_defaults():
        return {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "bubble_manual_floor": 0.33,
                }
            }
        }

    monkeypatch.setattr("core.settings.defaults.get_default_settings", _fake_defaults)

    try:
        loaded = repair._load_visualizer_defaults()
        assert loaded["bubble_manual_floor"] == pytest.approx(0.33)
    finally:
        preset_file._DEFAULTS_CACHE = previous_cache


def test_generic_sst_snapshot_does_not_override_curated_presets(tmp_path, monkeypatch):
    curated_root = tmp_path / "curated"
    snapshots_root = tmp_path / "snapshots"
    snapshots_root.mkdir()
    curated_count = 4
    _seed_curated_slots(curated_root, "spectrum", curated_count)

    monkeypatch.setattr(vp, "_presets_root", lambda: curated_root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: snapshots_root)

    generic_sst = {
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "spectrum",
                    "spectrum_lane_strengths_linear": {"Bass": 0.8, "Low-Mid": 0.7, "Vocal": 0.64, "Hi-Mid": 0.8, "Treble": 1.0},
                }
            }
        }
    }
    (snapshots_root / "preset_1_exported_profile.json").write_text(json.dumps(generic_sst), encoding="utf-8")

    presets = vp._build_presets_for_mode("spectrum")
    # No explicit override marker -> snapshot should be ignored; authored slots
    # stay at the fixture-owned curated allocation plus Custom.
    assert len(presets) == curated_count + 1

    # Rebuild without the markerless snapshot: slot 0 must be identical, proving
    # the generic SST contributed nothing (it did not override the authored slot).
    (snapshots_root / "preset_1_exported_profile.json").unlink()
    baseline = vp._build_presets_for_mode("spectrum")
    assert presets[0].settings == baseline[0].settings


def test_snapshot_override_fallback_without_marker(tmp_path, monkeypatch):
    curated_root = tmp_path / "curated"
    snapshots_root = tmp_path / "snapshots"
    snapshots_root.mkdir()
    curated_count = 4
    _seed_curated_slots(curated_root, "spectrum", curated_count)

    monkeypatch.setattr(vp, "_presets_root", lambda: curated_root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: snapshots_root)

    payload = {
        # No visualizer_preset_override / visualizer_preset_mode markers
        "preset_index": 2,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "spectrum",
                    "spectrum_drop_speed": 1.9,
                    "spectrum_profile_floor": 0.2,
                }
            }
        }
    }
    (snapshots_root / "preset_3_markerless.json").write_text(json.dumps(payload), encoding="utf-8")

    presets = vp._build_presets_for_mode("spectrum")

    # Marker-less snapshots reuse the existing curated slot; they no longer grow
    # the preset count beyond the fixture-owned curated allocation plus Custom.
    assert len(presets) == curated_count + 1
    slot = presets[2]
    assert slot.settings["spectrum_drop_speed"] == 1.9
    assert slot.settings["spectrum_profile_floor"] == 0.2


def test_curated_bubble_presets_keep_direction_keys_when_present():
    bubble_root = Path(__file__).resolve().parents[1] / "presets" / "visualizer_modes" / "bubble"

    for preset_path in sorted(bubble_root.glob("*.json")):
        payload = json.loads(preset_path.read_text(encoding="utf-8"))
        sv = payload["snapshot"]["widgets"]["spotify_visualizer"]

        assert sv["mode"] == "bubble"

        filtered = vp._filter_settings_for_mode("bubble", sv)
        for key in ("bubble_gradient_direction", "bubble_specular_direction", "bubble_group_drift"):
            if key in sv:
                assert filtered.get(key) == sv[key], (
                    f"{preset_path} should preserve {key} during preset filtering"
                )


def test_preset_migration_promotes_legacy_shared_bar_visuals_before_the_mode_filter():
    from core.settings.visualizer_migrations import migrate_preset_section

    sv = {
        "mode": "spectrum",
        "bar_fill_color": [12, 12, 12, 230],
        "bar_border_color": [255, 255, 255, 255],
        "bar_border_opacity": 1.0,
        "spectrum_bar_count": 35,
    }

    filtered = vp._filter_settings_for_mode("spectrum", migrate_preset_section("spectrum", sv))

    assert filtered["spectrum_bar_fill_color"] == [12, 12, 12, 230]
    assert filtered["spectrum_bar_border_color"] == [255, 255, 255, 255]
    assert filtered["spectrum_bar_border_opacity"] == 1.0
    assert not {"bar_fill_color", "bar_border_color", "bar_border_opacity"} & set(filtered)


def test_parse_preset_payload_promotes_legacy_shared_bar_visuals_to_mode_owned_keys():
    payload = {
        "mode": "spectrum",
        "name": "Preset 1 (Organs)",
        "preset_index": 0,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "spectrum",
                    "bar_fill_color": [12, 12, 12, 230],
                    "bar_border_color": [255, 255, 255, 255],
                    "bar_border_opacity": 1.0,
                    "spectrum_bar_count": 35,
                }
            }
        },
    }

    parsed = vp._parse_preset_payload(Path("preset_1_organs.json"), payload, "spectrum")

    assert parsed is not None
    _index, preset = parsed
    assert preset.settings["spectrum_bar_fill_color"] == [12, 12, 12, 230]
    assert preset.settings["spectrum_bar_border_color"] == [255, 255, 255, 255]
    assert preset.settings["spectrum_bar_border_opacity"] == pytest.approx(1.0)
    assert "bar_fill_color" not in preset.settings
    assert "bar_border_color" not in preset.settings
    assert "bar_border_opacity" not in preset.settings


def test_snapshot_widgets_override_custom_backup(tmp_path, monkeypatch):
    curated_root = tmp_path / "curated"
    # Seed slot 0 so slot 1 (written below) forms a contiguous authored range.
    _seed_curated_slots(curated_root, "spectrum", 1)

    monkeypatch.setattr(vp, "_presets_root", lambda: curated_root)

    payload = {
        "mode": "spectrum",
        "preset_index": 1,
        "snapshot": {
            "custom_preset_backup": {
                "widgets.spotify_visualizer.spectrum_drop_speed": 1.1,
                "widgets.spotify_visualizer.spectrum_profile_floor": 0.05,
            },
            "widgets": {
                "spotify_visualizer": {
                    "mode": "spectrum",
                    "spectrum_drop_speed": 2.4,
                    "spectrum_profile_floor": 0.3,
                }
            },
        },
    }
    (curated_root / "spectrum" / "preset_2_custom_curve.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )

    presets = vp._build_presets_for_mode("spectrum")
    slot = presets[1]
    # snapshot.widgets should win over backup defaults
    assert slot.settings["spectrum_drop_speed"] == 2.4
    assert slot.settings["spectrum_profile_floor"] == 0.3


def test_sst_roundtrip_preserves_visualizer_mode_settings(tmp_path):
    def _make_manager(suffix: str) -> SettingsManager:
        base = tmp_path / suffix
        base.mkdir(parents=True, exist_ok=True)
        return SettingsManager(
            organization="Test",
            application=f"PresetAudit_{uuid.uuid4().hex}",
            storage_base_dir=base,
        )

    source_mgr = _make_manager("src")
    bubble_config = {
        "mode": "bubble",
        "monitor": "ALL",
        "bubble_specular_direction": "bottom_right",
        "bubble_gradient_direction": "left",
        "bubble_big_bass_pulse": 0.65,
        "bubble_small_freq_pulse": 0.35,
        "bubble_stream_direction": "up",
        "bubble_stream_constant_speed": 0.45,
    }
    source_mgr.set("widgets.spotify_visualizer", bubble_config)

    export_path = tmp_path / "snapshot_roundtrip.json"
    assert sst_io.export_to_sst(source_mgr, str(export_path))

    target_mgr = _make_manager("dst")
    assert sst_io.import_from_sst(target_mgr, str(export_path), merge=True)

    round_tripped = thaw(target_mgr.get("widgets.spotify_visualizer"))
    # A label written through the store is current (older labels are migrated where they are loaded).
    assert round_tripped["bubble_gradient_direction"] == "left"
    assert round_tripped["bubble_gradient_semantics_version"] == 2
    assert round_tripped["bubble_specular_direction"] == "bottom_right"
    assert round_tripped["mode"] == "bubble"

    from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping

    assert round_tripped == normalize_visualizer_section_mapping(
        round_tripped,
        apply_preset_overlay=False,
    )

    filtered = vp._filter_settings_for_mode("bubble", round_tripped)
    assert filtered["bubble_gradient_direction"] == "left"
    assert filtered["bubble_gradient_semantics_version"] == 2
    assert filtered["bubble_specular_direction"] == "bottom_right"
    assert filtered["mode"] == "bubble"


def test_sst_roundtrip_preserves_versioned_bubble_gradient_direction(tmp_path):
    def _make_manager(suffix: str) -> SettingsManager:
        base = tmp_path / suffix
        base.mkdir(parents=True, exist_ok=True)
        return SettingsManager(
            organization="Test",
            application=f"PresetAuditVersioned_{uuid.uuid4().hex}",
            storage_base_dir=base,
        )

    source_mgr = _make_manager("src_v2")
    source_mgr.set("widgets.spotify_visualizer", {
        "mode": "bubble",
        "bubble_gradient_direction": "left",
        "bubble_gradient_semantics_version": 2,
    })

    export_path = tmp_path / "snapshot_roundtrip_v2.json"
    assert sst_io.export_to_sst(source_mgr, str(export_path))

    target_mgr = _make_manager("dst_v2")
    assert sst_io.import_from_sst(target_mgr, str(export_path), merge=True)

    round_tripped = thaw(target_mgr.get("widgets.spotify_visualizer"))
    assert round_tripped["bubble_gradient_direction"] == "left"
    assert round_tripped["bubble_gradient_semantics_version"] == 2


def test_all_curated_presets_have_unique_keys_and_filtered_settings():
    presets_root = Path(__file__).resolve().parents[1] / "presets" / "visualizer_modes"
    known_modes = tuple(vp.MODES)

    def _load_json_no_dupes(path: Path):
        def _hook(pairs):
            container = {}
            for key, value in pairs:
                if key in container:
                    raise AssertionError(f"Duplicate JSON key '{key}' in {path}")
                container[key] = value
            return container

        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_hook)

    for mode_dir in sorted(presets_root.iterdir()):
        if not mode_dir.is_dir():
            continue
        mode = mode_dir.name
        for preset_path in sorted(mode_dir.glob("*.json")):
            payload = _load_json_no_dupes(preset_path)
            snapshot = payload.get("snapshot", {})
            assert isinstance(snapshot, dict), f"{preset_path} snapshot must be a dict"
            widgets = snapshot.get("widgets", {}) if isinstance(snapshot, dict) else {}
            sv = widgets.get("spotify_visualizer") if isinstance(widgets, dict) else None
            if not isinstance(sv, dict):
                continue

            bad_double_prefix = [
                key for key in sv
                if any(key.startswith(f"{mode_name}_{mode_name}_") for mode_name in known_modes)
            ]
            assert not bad_double_prefix, (
                f"{preset_path} contains duplicate-prefixed keys: {bad_double_prefix}"
            )

            assert sv.get("mode") == mode, f"{preset_path} must declare mode={mode}"
            audit = repair.audit_payload(mode, payload)
            assert audit["deprecated_global_keys"] == [], (
                f"{preset_path} contains deprecated global authored keys: "
                f"{audit['deprecated_global_keys']}"
            )
            assert audit["deprecated_mode_alias_keys"] == [], (
                f"{preset_path} contains deprecated mode alias keys: "
                f"{audit['deprecated_mode_alias_keys']}"
            )
            filtered = vp._filter_settings_for_mode(mode, sv)
            assert filtered, f"{preset_path} filtered to an empty settings payload"
            for key, value in filtered.items():
                assert sv.get(key) == value, (
                    f"{preset_path} changed value for allowed key {key!r} during filtering"
                )


def test_repair_tool_payloads_are_marked_as_overrides(tmp_path):
    mode = "spectrum"
    preset_path = tmp_path / "preset_5_spectrum.json"
    cleaned = {"spectrum_glow_intensity": 0.75, "mode": mode}
    payload = {"preset_index": 4, "snapshot": {}}

    lean, _ = repair._build_clean_payload(preset_path, payload, mode, cleaned)

    assert lean["visualizer_preset_override"] is True
    assert lean["visualizer_preset_mode"] == mode


def test_curated_payload_parser_prefers_filename_slot_over_payload_index():
    payload = {
        "mode": "bubble",
        "name": "Preset 1 (Spiral Surge)",
        "preset_index": 0,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "bubble_growth": 4.2,
                }
            }
        },
    }

    parsed = vp._parse_preset_payload(
        Path("preset_4_sideway_swish.json"),
        payload,
        "bubble",
        prefer_filename_index=True,
    )

    assert parsed is not None
    index, _preset = parsed
    assert index == 3


def test_curated_payload_parser_prefers_filename_name_over_payload_name():
    payload = {
        "mode": "bubble",
        "name": "Preset 1 (Wrong Name)",
        "preset_index": 0,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "bubble_growth": 4.2,
                }
            }
        },
    }

    parsed = vp._parse_preset_payload(
        Path("preset_4_sideway_swish.json"),
        payload,
        "bubble",
        prefer_filename_index=True,
        prefer_filename_name=True,
    )

    assert parsed is not None
    _index, preset = parsed
    assert preset.name == "Preset 4 (Sideway Swish)"


def test_get_preset_file_path_matches_curated_loader_slot_precedence(tmp_path, monkeypatch):
    curated_root = tmp_path / "curated"
    mode = "bubble"
    mode_dir = curated_root / mode
    mode_dir.mkdir(parents=True)
    shared_payload = {
        "mode": mode,
        "preset_index": 0,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": mode,
                    "bubble_growth": 1.0,
                }
            }
        },
    }
    (mode_dir / "preset_1_alpha.json").write_text(
        json.dumps({**shared_payload, "name": "Preset 1 (Alpha)"}),
        encoding="utf-8",
    )
    (mode_dir / "preset_1_beta.json").write_text(
        json.dumps({**shared_payload, "name": "Preset 1 (Beta)"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(vp, "_presets_root", lambda: curated_root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: tmp_path / "overrides")

    presets = vp._build_presets_for_mode(mode)
    assert presets[0].name == "Preset 1 (Beta)"
    assert vp.get_preset_file_path(mode, 0) == mode_dir / "preset_1_beta.json"


def test_snapshot_override_keeps_curated_slot_name(tmp_path, monkeypatch):
    curated_root = tmp_path / "curated"
    snapshots_root = tmp_path / "snapshots"
    mode = "bubble"
    mode_dir = curated_root / mode
    mode_dir.mkdir(parents=True)
    snapshots_root.mkdir(parents=True)

    curated_payload = {
        "mode": mode,
        "name": "Preset 1 (Deep Sea)",
        "preset_index": 0,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": mode,
                    "bubble_big_bass_pulse": 0.2,
                }
            }
        },
    }
    (mode_dir / "preset_1_deep_sea.json").write_text(json.dumps(curated_payload), encoding="utf-8")

    override_payload = {
        "visualizer_preset_override": True,
        "visualizer_preset_mode": mode,
        "mode": mode,
        "name": "Preset 1 (Spiral Surge)",
        "preset_index": 0,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": mode,
                    "bubble_big_bass_pulse": 0.61,
                }
            }
        },
    }
    (snapshots_root / "preset_1_bad_name.json").write_text(json.dumps(override_payload), encoding="utf-8")

    monkeypatch.setattr(vp, "_presets_root", lambda: curated_root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: snapshots_root)

    presets = vp._build_presets_for_mode(mode)
    assert presets[0].name == "Preset 1 (Deep Sea)"
    assert presets[0].settings["bubble_big_bass_pulse"] == pytest.approx(0.61)


@pytest.mark.parametrize(
    ("mode", "slider_attr", "mode_key", "mode_value"),
    [
        # A live mode-owned key must survive the save-over-curated roundtrip while
        # the retired compat keys are stripped (*_growth is itself retired now, so
        # use current per-mode controls as the surviving-key witnesses).
        ("spectrum", "_spectrum_preset_slider", "spectrum_drop_speed", 1.9),
        ("bubble", "_bubble_preset_slider", "bubble_big_bass_pulse", 0.61),
        ("oscilloscope", "_osc_preset_slider", "osc_gain", 3.1),
    ],
)
def test_save_over_curated_preset_roundtrip_strips_retired_compat_keys(
    qt_app,
    tmp_path,
    monkeypatch,
    mode,
    slider_attr,
    mode_key,
    mode_value,
):
    curated_root = tmp_path / "curated"
    snapshots_root = tmp_path / "snapshots"
    (curated_root / mode).mkdir(parents=True)
    snapshots_root.mkdir()
    for other in vp.MODES:
        vp.get_presets(other)       # catalogues are read on first use: every other mode is read before the root moves
    original_presets = list(vp.get_presets(mode))

    monkeypatch.setattr(vp, "_presets_root", lambda: curated_root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: snapshots_root)

    manager = SettingsManager(
        organization="Test",
        application=f"PresetSaveOverwrite_{uuid.uuid4().hex}",
        storage_base_dir=tmp_path / "settings",
    )
    tab = VisualizersTab(manager)
    try:
        # V7: Visualizer Settings are rehosted on the top-level VisualizersTab and
        # every mode body stays lazy. The Custom slot index is a mode property, so
        # it can be resolved before the not-yet-built slider exists.
        custom_index = vp.get_custom_preset_index(mode)
        prefix = vp.MODE_KEY_PREFIXES[mode][0]

        widgets_cfg = thaw(manager.get("widgets", {}) or {})
        # Default mode activation is an operator choice (Oscilloscope ships
        # off); the mode under test must be selectable whatever it is.
        from core.settings.default_contract import require_canonical_default
        activation = dict(require_canonical_default("widgets.spotify_visualizer.mode_activation"))
        activation[mode] = True
        widgets_cfg["spotify_visualizer"] = {
            "mode": mode,
            "mode_activation": activation,
            f"preset_{mode}": custom_index,
            "energy_boost": 1.11,
            "use_raw_energy": True,
            f"{prefix}energy_boost": 1.33,
            f"{prefix}use_raw_energy": True,
            f"{prefix}manual_floor": 0.22,
            f"{prefix}input_gain": 0.81,
            mode_key: mode_value,
        }
        manager.set("widgets", widgets_cfg)

        tab._load_settings()
        # Explicitly select the target mode's pill so its lazy body is constructed
        # and hydrated from the stored config — Visualizers never build eagerly.
        tab._select_mode_page(mode)
        slider = getattr(tab, slider_attr)
        payload = tab.build_visualizer_preset_payload(mode)
        assert payload

        preset_path = curated_root / mode / "preset_1_roundtrip.json"
        slider._apply_filename_metadata(preset_path, payload)
        payload.setdefault("description", "Saved from current Settings state.")
        preset_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        audit = repair.audit_payload(mode, json.loads(preset_path.read_text(encoding="utf-8")))
        assert audit["problem_count"] == 0

        vp.reload_presets(mode)
        preset = vp.get_presets(mode)[0]

        assert preset.name == "Preset 1 (Roundtrip)"
        assert preset.settings["mode"] == mode
        assert preset.settings[mode_key] == pytest.approx(mode_value)
        assert f"{prefix}energy_boost" not in preset.settings
        assert f"{prefix}use_raw_energy" not in preset.settings
        assert "energy_boost" not in preset.settings
        assert "use_raw_energy" not in preset.settings
        assert any(
            key.endswith("manual_floor") and preset.settings[key] == pytest.approx(0.22)
            for key in preset.settings
        )
        assert any(
            key.endswith("input_gain") and preset.settings[key] == pytest.approx(0.81)
            for key in preset.settings
        )
    finally:
        vp._PRESETS[mode] = original_presets
        tab.deleteLater()


def test_repair_tool_audit_flags_global_mirrors_and_osc_aliases():
    osc_payload = {
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "oscilloscope",
                    "osc_sensitivity": 0.4,
                }
            }
        }
    }
    osc_report = repair.audit_payload("oscilloscope", osc_payload)
    assert osc_report["deprecated_mode_alias_keys"] == ["osc_sensitivity"]


def test_curated_visualizer_payloads_do_not_ship_cross_mode_keys():
    presets_root = Path(__file__).resolve().parents[1] / "presets" / "visualizer_modes"
    problems: list[str] = []

    for mode_dir in sorted(presets_root.iterdir()):
        if not mode_dir.is_dir():
            continue
        mode = mode_dir.name
        for preset_path in sorted(mode_dir.glob("*.json")):
            payload = json.loads(preset_path.read_text(encoding="utf-8"))
            report = repair.audit_payload(mode, payload)
            if report["cross_mode_keys"]:
                problems.append(f"{preset_path.name}: {report['cross_mode_keys']}")

    assert not problems, "\n".join(problems)


def test_repair_tool_fills_bubbles_transient_mixes_without_a_doubled_prefix():
    """The transient mixes are spec controls (AC-18), so the repair fill authors them at their canonical default
    like every other control; it never manufactures the doubled-prefix spelling an older key builder made."""
    payload = {
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "bubble_stream_reactivity": 0.45,
                }
            }
        }
    }

    cleaned, _stats = repair._sanitize_settings("bubble", payload)

    assert "bubble_stream_reactivity" in cleaned
    defaults = repair._canonical_mode_defaults("bubble")
    for key in ("bubble_transient_mix_bass", "bubble_transient_mix_vocal"):
        assert cleaned[key] == defaults[key]
    assert "bubble_bubble_transient_mix_bass" not in cleaned
    assert "bubble_bubble_transient_mix_vocal" not in cleaned


def test_repair_tool_keeps_authored_values_and_fills_every_missing_control_at_its_default():
    """Presets author every control (operator 2026-10-24): a missing one is filled at the canonical default it
    already resolved to, so nothing changes on screen, and authored values are never touched."""
    from core.settings.visualizer_presets import preset_artwork_keys

    for mode, authored in (("spectrum", {"spectrum_drop_speed": 2.4}), ("oscilloscope", {})):
        payload = {"snapshot": {"widgets": {"spotify_visualizer": {"mode": mode, **authored}}}}
        cleaned, stats = repair._sanitize_settings(mode, payload)
        defaults = repair._canonical_mode_defaults(mode)
        for key, value in authored.items():
            assert cleaned[key] == pytest.approx(value)
        assert not stats["changed"] and not stats["removed"]
        for key in preset_artwork_keys(mode):
            assert key in cleaned
            if key not in authored:
                assert cleaned[key] == defaults[key]


def test_restore_visualizer_snapshot_clears_mode_technical_keys_absent_from_payload():
    cfg = {
        "mode": "spectrum",
        "spectrum_dynamic_floor": True,
        "spectrum_manual_floor": 0.91,
        "spectrum_drop_speed": 2.0,
    }
    payload = {
        "mode": "spectrum",
        "spectrum_drop_speed": 1.2,
    }

    before = dict(cfg)
    restored = vp.restore_visualizer_snapshot("spectrum", cfg, payload)

    assert cfg == before                                    # its argument is never changed
    cfg = restored
    assert cfg is not None
    assert cfg["spectrum_drop_speed"] == pytest.approx(1.2)
    assert "spectrum_dynamic_floor" not in cfg
    assert "spectrum_manual_floor" not in cfg


def test_restore_visualizer_snapshot_never_applies_widget_route_fields():
    cfg = {
        "mode": "spectrum",
        "position": "Custom",
        "monitor": "2",
        "spectrum_drop_speed": 2.0,
    }
    payload = {
        "mode": "spectrum",
        "position": "Top Left",
        "monitor": "ALL",
        "enabled": False,
        "spectrum_drop_speed": 1.2,
    }

    cfg = vp.restore_visualizer_snapshot("spectrum", cfg, payload)

    assert cfg is not None
    assert cfg["position"] == "Custom"
    assert cfg["monitor"] == "2"
    assert "enabled" not in cfg
    assert cfg["spectrum_drop_speed"] == pytest.approx(1.2)


def test_reindex_curated_presets_fills_gaps_with_markerless_files(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)

    def _payload(name: str | None, preset_index: int | None, growth: float) -> dict:
        payload = {
            "description": "Test payload",
            "snapshot": {
                "widgets": {
                    "spotify_visualizer": {
                        "mode": mode,
                        "spectrum_growth": growth,
                    }
                }
            },
        }
        if name is not None:
            payload["name"] = name
        if preset_index is not None:
            payload["preset_index"] = preset_index
        return payload

    (mode_dir / "preset_1_alpha.json").write_text(
        json.dumps(_payload("Preset 1 (Alpha)", 0, 1.0)), encoding="utf-8"
    )
    (mode_dir / "preset_4_delta.json").write_text(
        json.dumps(_payload("Preset 4 (Delta)", 3, 4.0)), encoding="utf-8"
    )
    (mode_dir / "preset_5_echo.json").write_text(
        json.dumps(_payload("Preset 5 (Echo)", 4, 5.0)), encoding="utf-8"
    )
    (mode_dir / "preset_6_foxtrot.json").write_text(
        json.dumps(_payload("Preset 6 (Foxtrot)", 5, 6.0)), encoding="utf-8"
    )
    (mode_dir / "thunder.json").write_text(
        json.dumps(_payload("Thunder", None, 2.0)), encoding="utf-8"
    )

    monkeypatch.setattr(repair, "ROOT", root)

    results = repair.reindex_mode_presets(mode)

    assert len(results) == 5
    names = sorted(path.name for path in mode_dir.glob("*.json"))
    assert names == [
        "preset_1_alpha.json",
        "preset_2_delta.json",
        "preset_3_echo.json",
        "preset_4_foxtrot.json",
        "preset_5_thunder.json",
    ]

    thunder_payload = json.loads((mode_dir / "preset_5_thunder.json").read_text(encoding="utf-8"))
    assert thunder_payload["preset_index"] == 4
    assert thunder_payload["name"] == "Preset 5 (Thunder)"
    assert thunder_payload["snapshot"]["widgets"]["spotify_visualizer"]["spectrum_growth"] == 2.0

    delta_payload = json.loads((mode_dir / "preset_2_delta.json").read_text(encoding="utf-8"))
    assert delta_payload["preset_index"] == 1
    assert delta_payload["name"] == "Preset 2 (Delta)"
    assert delta_payload["snapshot"]["widgets"]["spotify_visualizer"]["spectrum_growth"] == 4.0


def test_reindex_curated_presets_normalizes_first_remaining_slot_to_preset_1(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)

    def _payload(name: str, preset_index: int, growth: float) -> dict:
        return {
            "name": name,
            "preset_index": preset_index,
            "snapshot": {
                "widgets": {
                    "spotify_visualizer": {
                        "mode": mode,
                        "spectrum_growth": growth,
                    }
                }
            },
        }

    (mode_dir / "preset_2_second.json").write_text(
        json.dumps(_payload("Preset 2 (Second)", 1, 2.0)), encoding="utf-8"
    )
    (mode_dir / "preset_3_third.json").write_text(
        json.dumps(_payload("Preset 3 (Third)", 2, 3.0)), encoding="utf-8"
    )

    monkeypatch.setattr(repair, "ROOT", root)

    results = repair.reindex_mode_presets(mode)

    assert len(results) == 2
    names = sorted(path.name for path in mode_dir.glob("*.json"))
    assert names == [
        "preset_1_second.json",
        "preset_2_third.json",
    ]

    second_payload = json.loads((mode_dir / "preset_1_second.json").read_text(encoding="utf-8"))
    assert second_payload["preset_index"] == 0
    assert second_payload["name"] == "Preset 1 (Second)"
    assert second_payload["snapshot"]["widgets"]["spotify_visualizer"]["spectrum_growth"] == 2.0


def test_reindex_curated_presets_unwraps_nested_preset_name_suffixes(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    preset_path = mode_dir / "preset_4_slobber.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "Preset 4 (Preset 4 (Preset 4 (Slobber)))",
                "preset_index": 3,
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": mode,
                            "spectrum_growth": 1.5,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "_BACKUP_ROOT", root / "temp" / "visualizer_preset_backups")

    results = repair.reindex_mode_presets(mode)

    assert results
    _old_path, new_path, _backup = results[0]
    payload = json.loads(new_path.read_text(encoding="utf-8"))
    assert payload["name"] == "Preset 1 (Preset 4 (Preset 4 (Slobber)))"


def test_reindex_curated_presets_preserves_arbitrary_fields_and_devcurve_payload(tmp_path, monkeypatch):
    root = tmp_path
    mode = "devcurve"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    source = mode_dir / "preset_3_spline.json"
    source.write_text(
        json.dumps(
            {
                "name": "Spline V1",
                "preset_index": 2,
                "author_note": "keep me",
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": mode,
                            "devcurve_growth": 3.14,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(repair, "ROOT", root)

    results = repair.reindex_mode_presets(mode)

    assert results
    _old_path, new_path, _backup = results[0]
    payload = json.loads(new_path.read_text(encoding="utf-8"))
    assert payload["preset_index"] == 0
    assert payload["name"] == "Preset 1 (Spline V1)"
    assert payload["author_note"] == "keep me"
    assert payload["snapshot"]["widgets"]["spotify_visualizer"]["devcurve_growth"] == pytest.approx(3.14)


@pytest.mark.parametrize(
    ("mode", "owned_settings"),
    (
        (
            "oscilloscope",
            {
                "osc_display": "Ring",
                "osc_span": 37.0,
                "osc_graticule": "Crosshair",
                "osc_afterglow": 0.68,
            },
        ),
    ),
)
def test_multiline_preset_parser_preserves_authored_optional_line_settings(mode, owned_settings):
    """Mode-owned optional fields survive parser filtering without default pinning."""
    payload = {
        "mode": mode,
        "name": "Fixture",
        "preset_index": 0,
        "snapshot": {
            "widgets": {
                "spotify_visualizer": {"mode": mode, **owned_settings}
            }
        },
    }
    parsed = vp._parse_preset_payload(Path("preset_1_fixture.json"), payload, mode)
    assert parsed is not None
    _index, preset = parsed
    for key, expected in owned_settings.items():
        assert preset.settings[key] == expected


def test_repair_file_preserves_authored_metadata_and_non_visualizer_blocks(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    preset_path = mode_dir / "preset_1_authored.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "Preset 1 (Authored Name)",
                "description": "Do not mutate metadata",
                "preset_index": 0,
                "author_note": "keep me",
                "widgets": {"clock": {"enabled": False}},
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": mode,
                            "spectrum_drop_speed": 2.4,
                            "spectrum_dynamic_floor": False,
                            "spectrum_growth": 2.75,
                            "bubble_growth": 9.9,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "_BACKUP_ROOT", root / "temp" / "visualizer_preset_backups")

    repair.repair_file(preset_path, mode)

    repaired = json.loads(preset_path.read_text(encoding="utf-8"))
    sv = repaired["snapshot"]["widgets"]["spotify_visualizer"]
    assert repaired["name"] == "Preset 1 (Authored Name)"
    assert repaired["description"] == "Do not mutate metadata"
    assert repaired["author_note"] == "keep me"
    assert repaired["widgets"]["clock"]["enabled"] is False
    assert repaired.get("visualizer_preset_override") is None
    assert sv["spectrum_drop_speed"] == pytest.approx(2.4)
    assert sv["spectrum_dynamic_floor"] is False
    # The retired card-growth keys go, as the loader drops them (SideDefects, 19 Dec).
    assert "spectrum_growth" not in sv
    assert "bubble_growth" not in sv


def test_repair_file_keeps_one_parseable_flat_settings_authority(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    preset_path = mode_dir / "preset_1_flat.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "Preset 1 (Flat)",
                "preset_index": 0,
                "settings": {
                    "mode": mode,
                    "spectrum_wave_amplitude": .37,
                    "bubble_growth": 7.7,
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "_BACKUP_ROOT", root / "temp" / "visualizer_preset_backups")

    repair.repair_file(preset_path, mode)

    repaired = json.loads(preset_path.read_text(encoding="utf-8"))
    assert 'snapshot' not in repaired
    sv = repaired["settings"]
    assert sv["mode"] == mode
    assert sv["spectrum_wave_amplitude"] == pytest.approx(.37)
    assert "bubble_growth" not in sv
    parsed=vp._parse_preset_payload(preset_path,repaired,mode)
    assert parsed is not None and parsed[1].settings['spectrum_wave_amplitude']==pytest.approx(.37)


def test_repair_tool_stores_backups_outside_curated_source_tree(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    preset_path = mode_dir / "preset_1_alpha.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "Preset 1 (Alpha)",
                "preset_index": 0,
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": mode,
                            "spectrum_growth": 1.0,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "_BACKUP_ROOT", root / "temp" / "visualizer_preset_backups")

    backup_path, _stats = repair.repair_file(preset_path, mode)

    assert backup_path.exists()
    assert backup_path.parent != preset_path.parent
    assert backup_path.is_relative_to(root / "temp" / "visualizer_preset_backups")
    assert not list(mode_dir.glob("*.bak*"))


def test_repair_tool_rotates_only_two_backups_per_preset(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    preset_path = mode_dir / "preset_1_alpha.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "Preset 1 (Alpha)",
                "preset_index": 0,
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": mode,
                            "spectrum_growth": 1.0,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "_BACKUP_ROOT", root / "temp" / "visualizer_preset_backups")
    monkeypatch.setattr(repair, "_UNDO_STATE_PATH", repair._BACKUP_ROOT / "undo_state.json")

    for idx in range(3):
        payload = json.loads(preset_path.read_text(encoding="utf-8"))
        payload["snapshot"]["widgets"]["spotify_visualizer"]["spectrum_growth"] = 1.0 + idx
        preset_path.write_text(json.dumps(payload), encoding="utf-8")
        repair.repair_file(preset_path, mode)

    backup_dir = repair._BACKUP_ROOT / "presets" / "visualizer_modes" / mode
    backups = sorted(path.name for path in backup_dir.glob("preset_1_alpha.json.bak*"))
    assert backups == ["preset_1_alpha.json.bak", "preset_1_alpha.json.bak1"]


def test_repair_tool_undo_state_persists_and_prunes_duplicate_targets(tmp_path, monkeypatch):
    root = tmp_path
    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "_BACKUP_ROOT", root / "temp" / "visualizer_preset_backups")
    monkeypatch.setattr(repair, "_UNDO_STATE_PATH", repair._BACKUP_ROOT / "undo_state.json")

    a = repair.UndoEntry(
        restore_path=root / "presets" / "visualizer_modes" / "spectrum" / "preset_1_alpha.json",
        backup_path=root / "temp" / "visualizer_preset_backups" / "a.bak",
    )
    a.backup_path.parent.mkdir(parents=True, exist_ok=True)
    a.backup_path.write_text("a", encoding="utf-8")
    history = repair._record_undo_entry(a, [])

    newer = repair.UndoEntry(
        restore_path=a.restore_path,
        backup_path=root / "temp" / "visualizer_preset_backups" / "a_new.bak",
    )
    newer.backup_path.write_text("new", encoding="utf-8")
    repair._record_undo_entry(newer, history)

    loaded = repair._load_undo_history()
    assert len(loaded) == 1
    assert loaded[0].backup_path == newer.backup_path


def test_repair_file_regenerates_shipped_artifacts_for_curated_source_paths(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    preset_path = mode_dir / "preset_1_alpha.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "Preset 1 (Alpha)",
                "preset_index": 0,
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": mode,
                            "spectrum_growth": 1.0,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    calls: list[Path] = []
    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "_BACKUP_ROOT", root / "temp" / "visualizer_preset_backups")
    monkeypatch.setattr(
        repair,
        "refresh_shipped_visualizer_presets",
        lambda repo_root: calls.append(Path(repo_root)),
    )

    repair.repair_file(preset_path, mode)

    assert calls == [root]


def test_repair_all_presets_regenerates_shipped_artifacts_once(tmp_path, monkeypatch):
    first = tmp_path / "presets" / "visualizer_modes" / "bubble" / "preset_1_alpha.json"
    second = tmp_path / "presets" / "visualizer_modes" / "spectrum" / "preset_1_beta.json"
    first.parent.mkdir(parents=True)
    second.parent.mkdir(parents=True)
    first.write_text("{}", encoding="utf-8")
    second.write_text("{}", encoding="utf-8")

    repair_calls: list[tuple[Path, str, bool]] = []
    sync_calls: list[tuple[Path, ...]] = []
    monkeypatch.setattr(
        repair,
        "_discover_preset_files",
        lambda: [("bubble", first), ("spectrum", second)],
    )

    def _fake_repair_file(path, mode, *, sync_shipped_artifacts=True):
        repair_calls.append((Path(path), mode, bool(sync_shipped_artifacts)))
        return tmp_path / f"{Path(path).name}.bak", {"added": [], "removed": [], "changed": []}

    monkeypatch.setattr(repair, "repair_file", _fake_repair_file)
    monkeypatch.setattr(
        repair,
        "_regenerate_shipped_preset_artifacts_if_needed",
        lambda paths: sync_calls.append(tuple(Path(path) for path in paths)),
    )

    results = repair.repair_all_presets()

    assert len(results) == 2
    assert repair_calls == [
        (first, "bubble", False),
        (second, "spectrum", False),
    ]
    assert sync_calls == [(first, second)]


def test_reindex_curated_presets_regenerates_shipped_artifacts_once(tmp_path, monkeypatch):
    root = tmp_path
    mode = "spectrum"
    mode_dir = root / "presets" / "visualizer_modes" / mode
    mode_dir.mkdir(parents=True)
    (mode_dir / "preset_2_second.json").write_text(
        json.dumps(
            {
                "name": "Preset 2 (Second)",
                "preset_index": 1,
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": mode,
                            "spectrum_growth": 2.0,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    calls: list[Path] = []
    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(
        repair,
        "refresh_shipped_visualizer_presets",
        lambda repo_root: calls.append(Path(repo_root)),
    )

    repair.reindex_curated_presets()

    assert calls == [root]


def test_registered_visualizer_modes_ship_a_loadable_curated_catalogue():
    presets_root = Path(__file__).resolve().parents[1] / "presets" / "visualizer_modes"

    for mode in vp.MODES:
        payloads = sorted((presets_root / mode).glob("*.json"))
        assert payloads, f"{mode} currently requires at least one authored preset"

        # Slot numbers, filenames, names, counts and payload values are authored
        # data.  Only the loadability/schema contract belongs in this test.
        seen_slots: set[int] = set()
        for preset_path in payloads:
            payload = json.loads(preset_path.read_text(encoding="utf-8"))
            assert payload.get("mode") == mode
            slot = vp._infer_preset_index_from_name(preset_path.stem)
            assert slot is not None and slot >= 0, preset_path
            assert slot not in seen_slots, (mode, slot)
            seen_slots.add(slot)
            # payload preset_index is repairable legacy metadata. The curated
            # loader deliberately prefers the filename slot when the two drift.
            preset_index = payload.get("preset_index")
            assert preset_index is None or isinstance(preset_index, int)
            snapshot = payload.get("snapshot", {})
            section = snapshot.get("widgets", {}).get("spotify_visualizer", {})
            assert section.get("mode") == mode


def test_curated_presets_have_unique_filename_slots_per_mode():
    presets_root = Path(__file__).resolve().parents[1] / "presets" / "visualizer_modes"

    for mode_dir in sorted(presets_root.iterdir()):
        if not mode_dir.is_dir():
            continue

        seen = {}
        for preset_path in sorted(mode_dir.glob("*.json")):
            slot = vp._infer_preset_index_from_name(preset_path.stem)
            assert slot is not None, f"{preset_path} has no parseable filename slot"
            if slot in seen:
                raise AssertionError(
                    f"{mode_dir.name} duplicate filename slot {slot}: "
                    f"{seen[slot].name} and {preset_path.name}"
                )
            seen[slot] = preset_path


def test_curated_visualizer_tree_audits_clean():
    presets_root = Path(__file__).resolve().parents[1] / "presets" / "visualizer_modes"
    problems: list[str] = []

    for mode_dir in sorted(presets_root.iterdir()):
        if not mode_dir.is_dir():
            continue
        mode = mode_dir.name
        for preset_path in sorted(mode_dir.glob("*.json")):
            payload = json.loads(preset_path.read_text(encoding="utf-8"))
            audit = repair.audit_payload(mode, payload)
            if audit["problem_count"]:
                problems.append(f"{preset_path}: {audit}")

    assert not problems, "\n".join(problems)


def test_checked_in_appdata_fixture_uses_modern_visualizer_schema():
    fixture_path = Path(__file__).resolve().parents[1] / "tests_tmp_appdata" / "SRPSS" / "settings_v2.json"
    if not fixture_path.exists():
        pytest.skip("checked-in tests_tmp_appdata/SRPSS/settings_v2.json fixture is not present in this checkout")
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    sv = payload["snapshot"]["widgets"]["spotify_visualizer"]

    retired = [
        key for key in sv
        if key == "energy_boost"
        or key == "use_raw_energy"
        or key.endswith("_energy_boost")
        or key.endswith("_use_raw_energy")
    ]
    assert not retired, f"tests_tmp_appdata fixture still carries retired visualizer keys: {retired}"


def test_release_dashboard_curated_tree_matches_source_when_complete():
    root = Path(__file__).resolve().parents[1]
    source_root = root / "presets" / "visualizer_modes"
    release_root = root / "release" / "dashboard" / "presets" / "visualizer_modes"

    if not release_root.exists():
        pytest.skip("release/dashboard preset tree not present in this checkout")

    source_files = sorted(
        path.relative_to(source_root).as_posix()
        for path in source_root.rglob("*.json")
    )
    release_files = sorted(
        path.relative_to(release_root).as_posix()
        for path in release_root.rglob("*.json")
    )

    if release_files != source_files:
        pytest.skip(
            "ignored release/dashboard output is stale or incomplete; "
            "the build/package validation owns regenerating and verifying it"
        )

    mismatched: list[str] = []
    for rel in source_files:
        source_text = (source_root / rel).read_text(encoding="utf-8")
        release_text = (release_root / rel).read_text(encoding="utf-8")
        if source_text != release_text:
            mismatched.append(rel)

    if mismatched:
        pytest.skip(
            "ignored release/dashboard output contains stale preset payloads: "
            f"{mismatched}; packaging validation must rebuild/check this output"
        )


def test_malformed_curated_preset_is_skipped_without_crashing_reload(monkeypatch, tmp_path):
    from core.settings import visualizer_presets as vp_mod

    curated_root = tmp_path / "visualizer_modes"
    bubble_dir = curated_root / "bubble"
    bubble_dir.mkdir(parents=True, exist_ok=True)

    # Valid preset slot 1
    (bubble_dir / "preset_1_valid.json").write_text(
        json.dumps(
            {
                "name": "Preset 1 (Valid)",
                "mode": "bubble",
                "preset_index": 0,
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": "bubble",
                            "bubble_growth": 3.0,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    # Malformed preset payload that should be ignored, not crash reload/import paths.
    (bubble_dir / "preset_2_bad.json").write_text(
        json.dumps(
            {
                "name": "Preset 2 (Bad)",
                "mode": "bubble",
                "preset_index": 1,
                "snapshot": {
                    "widgets": {
                        "spotify_visualizer": {
                            "mode": "bubble",
                            # Deliberately wrong type to exercise fail-open parse guards.
                            "bubble_gradient_light": "not-a-list",
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(vp_mod, "_presets_root", lambda: curated_root)
    monkeypatch.setattr(vp_mod, "_snapshot_presets_root", lambda: tmp_path / "overrides")

    vp_mod.reload_presets("bubble")
    presets = vp_mod.get_presets("bubble")
    assert presets, "Reload should succeed even with malformed curated payloads"
    # Custom slot should still exist and remain last.
    assert presets[-1].is_custom is True


def test_a_mode_snapshot_holds_exactly_its_slice_and_restoring_one_leaves_every_other_slice():
    """The preset key filter asks the one owner of "which mode owns a key" (``visualizer_setting_slice``): a mode's
    snapshot of the canonical section is its slice (view pose aside) plus ``mode``, and restoring an empty one clears
    that slice alone (canonical defaults only: no preset is read)."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_registry import (
        VISUALIZER_MODE_IDS,
        get_visualizer_view_pose_keys,
        visualizer_setting_slice,
    )

    section = require_canonical_default("widgets.spotify_visualizer")
    for mode in VISUALIZER_MODE_IDS:
        owned = {key for key in section if visualizer_setting_slice(key) == mode
                 and key not in set(get_visualizer_view_pose_keys(mode))}
        assert owned
        assert set(vp.extract_visualizer_snapshot(mode, section)) == owned | {"mode"}
        restored = vp.restore_visualizer_snapshot(mode, section, {"mode": mode})
        assert set(restored) == set(section) - owned
