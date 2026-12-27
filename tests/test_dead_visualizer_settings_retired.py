"""Visualizer settings that steered nothing are gone, and what still holds them loads without a word.

A saved profile, a settings file (.sst), a Custom preset and a preset file that hold a retired key load without a
warning and without the quarantine's notice, keep the setting beside it, and no longer hold the key once saved again.
Values and presets here are the test's own.
"""
from __future__ import annotations

import json
import logging

import pytest

from core.settings.visualizer_migrations import LegacyVisualizerInput, find_legacy_visualizer_input

_PREFIX = "widgets.spotify_visualizer"
# mode -> (what went, with a value an older version stored; a setting that stays, with a value of its own)
RETIRED = {
    "bubble": ({"bubble_bar_fill_color": [1, 2, 3, 4], "bubble_bar_border_color": [5, 6, 7, 8],
                "bubble_bar_border_opacity": 0.31},
               ("bubble_manual_floor", 0.27)),
    "devcurve": ({"devcurve_ghosting_enabled": True, "devcurve_ghost_alpha": 0.61, "devcurve_ghost_decay": 0.42,
                  "devcurve_active_layer": "mids", "devcurve_bar_fill_color": [1, 2, 3, 4],
                  "devcurve_bar_border_color": [5, 6, 7, 8], "devcurve_bar_border_opacity": 0.31},
                 ("devcurve_motion_power", 1.37)),
}
MODES = sorted(RETIRED)


def _manager(folder, org="DeadVisualizerSettings"):
    from core.settings.settings_manager import SettingsManager
    return SettingsManager(organization=org, application="isolated", storage_base_dir=folder)


def _old(mode):
    gone, (stays, value) = RETIRED[mode]
    return {**gone, stays: value}


def _assert_clean(mode, held):
    gone, (stays, value) = RETIRED[mode]
    assert not set(gone) & set(held)
    assert held[stays] == pytest.approx(value)


@pytest.fixture
def quiet(caplog):
    """Nothing is said to the user while the block runs: no warning in the log, no quarantine record."""
    caplog.set_level(logging.WARNING)

    def check(manager=None):
        said = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
        assert said == []
        if manager is not None:
            assert manager.visualizer_quarantine() == []
    return check


@pytest.mark.parametrize("mode", MODES)
def test_no_owner_knows_them(mode):
    from core.settings.default_contract import require_canonical_default
    from core.settings.models import VisualizerSettings
    from core.settings.visualizer_mode_settings import require_mode_settings
    from ui.studio.registry import create_adapter

    gone, (stays, _value) = RETIRED[mode]
    spec = require_mode_settings(mode)
    named = {control.key for control in spec.controls} | {key for entry in spec.entries
                                                         for key in getattr(entry, "keys", ())}
    schema = create_adapter(mode).schema()
    assert stays in named and stays in schema.keys
    assert not set(gone) & (named | set(schema.keys) | set(require_canonical_default(_PREFIX)))
    for key, value in gone.items():
        assert find_legacy_visualizer_input({key: value}) == [key]
        with pytest.raises(LegacyVisualizerInput):              # dropped where input is loaded, refused after
            VisualizerSettings.from_mapping({key: value}, apply_preset_overlay=False)


@pytest.mark.parametrize("mode", MODES)
def test_a_saved_profile_loads_without_them(qt_app, tmp_path, quiet, mode):
    first = _manager(tmp_path)
    section = {**first.get(_PREFIX), **_old(mode)}
    first._settings.setValue("widgets", {**first.get("widgets"), "spotify_visualizer": section})     # as an older build
    assert first.flush(timeout=5.0)
    assert set(RETIRED[mode][0]) <= set(first._settings.value("widgets")["spotify_visualizer"])

    again = _manager(tmp_path)
    _assert_clean(mode, again.get(_PREFIX))
    quiet(again)
    again.set(f"{_PREFIX}.spectrum_mirrored", not again.get(f"{_PREFIX}.spectrum_mirrored"))
    assert again.flush(timeout=5.0)
    _assert_clean(mode, _manager(tmp_path)._settings.value("widgets")["spotify_visualizer"])


@pytest.mark.parametrize("mode", MODES)
def test_a_custom_preset_loads_without_them(qt_app, tmp_path, quiet, mode):
    first = _manager(tmp_path)
    first._settings.setValue("visualizer_custom_presets", {mode: _old(mode)})
    assert first.flush(timeout=5.0)

    again = _manager(tmp_path)
    _assert_clean(mode, again.get("visualizer_custom_presets")[mode])
    quiet(again)
    assert again.flush(timeout=5.0)
    _assert_clean(mode, _manager(tmp_path)._settings.value("visualizer_custom_presets")[mode])


@pytest.mark.parametrize("mode", MODES)
def test_a_settings_file_loads_without_them(qt_app, tmp_path, quiet, mode):
    from core.settings import sst_io

    manager = _manager(tmp_path / "profile")
    old, new = tmp_path / "old.sst", tmp_path / "new.sst"
    assert sst_io.export_to_sst(manager, str(old))
    root = json.loads(old.read_text(encoding="utf-8"))
    root["snapshot"]["widgets"]["spotify_visualizer"].update(_old(mode))
    root["snapshot"]["visualizer_custom_presets"] = {mode: _old(mode)}
    old.write_text(json.dumps(root), encoding="utf-8")

    assert sst_io.import_from_sst(manager, str(old), merge=True)
    _assert_clean(mode, manager.get(_PREFIX))
    _assert_clean(mode, manager.get("visualizer_custom_presets")[mode])
    quiet(manager)
    assert sst_io.export_to_sst(manager, str(new))
    text = new.read_text(encoding="utf-8")
    assert f'"{RETIRED[mode][1][0]}"' in text and not [key for key in RETIRED[mode][0] if f'"{key}"' in text]
    assert manager.flush(timeout=5.0)


@pytest.mark.parametrize("mode", MODES)
def test_a_preset_file_loads_without_them_and_the_repair_takes_only_them_out(tmp_path, monkeypatch, quiet, mode):
    from core.settings import visualizer_presets as vp
    from tools import visualizer_preset_repair as repair

    path = tmp_path / "presets" / mode / "preset_1_made_here.json"
    path.parent.mkdir(parents=True)
    whole, _stats = repair._sanitize_settings(mode, {"settings": {"mode": mode, **_old(mode)}})      # every key a preset has
    path.write_text(json.dumps({"name": "Preset 1 (Made Here)", "preset_index": 0, "mode": mode,
                                "settings": {**whole, **RETIRED[mode][0]}}, indent=4), encoding="utf-8")
    monkeypatch.setattr(vp, "_presets_root", lambda: tmp_path / "presets")
    monkeypatch.setattr(repair, "_BACKUP_ROOT", tmp_path / "backups")
    (preset,) = vp._load_mode_presets_from_disk(mode).values()
    _assert_clean(mode, preset.settings)
    quiet()
    repair.repair_file(path, mode, sync_shipped_artifacts=False)
    kept = json.loads(path.read_text(encoding="utf-8"))["settings"]
    assert kept == whole
    key, value = RETIRED[mode][1]
    assert kept[key] == value                                # a living setting of the mode came through both


@pytest.mark.parametrize("mode", MODES)
def test_an_old_shared_bar_colour_does_not_come_back_as_the_modes_own(mode):
    """The repair hands a preset's old shared keys on to its mode: not to a key the mode has no more."""
    from tools import visualizer_preset_repair as repair

    repaired, _stats = repair._sanitize_settings(mode, {"settings": {
        "mode": mode, "bar_fill_color": [1, 2, 3, 255], "bar_border_color": [4, 5, 6, 255], "bar_border_opacity": 0.5}})
    assert not [key for key in repaired if "bar_fill" in key or "bar_border" in key]
