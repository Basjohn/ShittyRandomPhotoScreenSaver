"""Saver runs use the one frozen settings set, never the operator's profile (operator, 12 Dec).

``visualizer_live_check._prepare_profile`` (every live check driver and ``tools/d1_run.py``) copies
``tests/fixtures/saver_frozen_profile`` unless a profile root is named, and writes the mode's frozen Visualizer set
(the reactivity proofs' fixtures) as its Custom snapshot. No preset or canonical default value is pinned here.
"""
import json
from pathlib import Path

import pytest

from core.settings import SettingsManager
from tools import freeze_saver_profile
from tools import visualizer_live_check as live

MODE = "waveform_ribbon"


@pytest.fixture
def operator_profile(tmp_path, monkeypatch):
    """A stand-in for the operator's AppData whose Waveform differs from every frozen value; the run must not read it."""
    appdata = tmp_path / "operator_appdata"
    for application, folder in freeze_saver_profile.APPLICATIONS:
        manager = SettingsManager(application=application, storage_base_dir=appdata)
        manager.set("sources.folders", ["C:/operator/photos"])
        assert manager.flush(timeout=10.0)
    monkeypatch.setenv("APPDATA", str(appdata))
    wallpaper = tmp_path / "wallpaper"
    wallpaper.mkdir()
    monkeypatch.setattr(freeze_saver_profile, "WALLPAPER_FOLDER", str(wallpaper))
    return appdata


def _visualizer(root: Path) -> SettingsManager:
    return SettingsManager(application="Dashboard", storage_base_dir=root)


def test_a_run_with_no_named_profile_copies_the_frozen_set_and_never_the_operators(tmp_path, operator_profile):
    root = live._prepare_profile(tmp_path / "run", MODE, None, {})
    manager = _visualizer(root)
    assert manager.get("sources.folders") != ["C:/operator/photos"]
    fixture = json.loads((live.FROZEN_PROFILE / "SRPSS_Dashboard/settings_v3.json").read_text(encoding="utf-8"))
    assert manager.get("sources.folders") == fixture["snapshot"]["sources"]["folders"]


def test_the_modes_frozen_visualizer_set_is_its_custom_snapshot_with_overrides_on_top(tmp_path, operator_profile,
                                                                                     monkeypatch):
    """The frozen set reaches the run, not a curated slot that happens to match it: one frozen flag is forced to each
    value in turn (one of the two differs from whatever a preset holds), and a ``--set`` key wins over the set."""
    import tests._visualizer_frozen_settings as frozen_owner
    from core.settings.visualizer_presets import (
        VISUALIZER_CUSTOM_STORAGE_KEY, get_custom_preset_index, resolve_visualizer_activation_payload,
    )

    real = frozen_owner.frozen_visualizer_settings
    flags = [k for k, v in sorted(live.frozen_profile_overrides(MODE).items()) if isinstance(v, bool)]
    forced, overridden = flags[0], flags[1]
    for value in (True, False):
        monkeypatch.setattr(frozen_owner, "frozen_visualizer_settings",
                            lambda mode, value=value: {**real(mode), forced: value})
        frozen = live.frozen_profile_overrides(MODE)
        root = live._prepare_profile(tmp_path / f"run_{value}", MODE, None, {overridden: not frozen[overridden]})
        manager = _visualizer(root)
        section = manager.get("widgets.spotify_visualizer")
        assert section[f"preset_{MODE}"] == get_custom_preset_index(MODE)
        resolved = resolve_visualizer_activation_payload(section, mode=MODE).resolved_config
        assert resolved[forced] is value
        assert resolved[overridden] == (not frozen[overridden])
        differing = {k for k, v in frozen.items() if k != overridden and resolved.get(k) != v}
        assert not differing, sorted(differing)[:10]
        assert (manager.get(VISUALIZER_CUSTOM_STORAGE_KEY) or {})[MODE][forced] is value


def test_an_explicit_preset_takes_the_curated_slot_without_the_frozen_overlay(tmp_path, operator_profile):
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

    root = live._prepare_profile(tmp_path / "run", MODE, 1, {})
    manager = _visualizer(root)
    assert manager.get("widgets.spotify_visualizer")[f"preset_{MODE}"] == 0
    assert MODE not in (manager.get(VISUALIZER_CUSTOM_STORAGE_KEY) or {})


def test_a_named_root_is_used_as_it_is(tmp_path, operator_profile):
    root = live._prepare_profile(tmp_path / "run", None, None, {}, appdata_root=operator_profile)
    assert _visualizer(root).get("sources.folders") == ["C:/operator/photos"]


def test_a_missing_wallpaper_folder_refuses_the_run_before_anything_is_copied(tmp_path, operator_profile, monkeypatch):
    monkeypatch.setattr(freeze_saver_profile, "WALLPAPER_FOLDER", str(tmp_path / "absent"))
    with pytest.raises(FileNotFoundError):
        live._prepare_profile(tmp_path / "run", MODE, None, {})
    assert not (tmp_path / "run" / "profile").exists()


def test_the_fixture_holds_both_profiles_with_the_fixed_run_sources():
    for _application, folder in freeze_saver_profile.APPLICATIONS:
        snapshot = json.loads((live.FROZEN_PROFILE / folder / "settings_v3.json").read_text(encoding="utf-8"))["snapshot"]
        assert snapshot["sources"]["folders"] == ["D:/Temp/Scratch/SRPSS/wallpaper_usu"]
        assert snapshot["sources"]["rss_feeds"] == []
        assert snapshot["sources"]["wallpaper_pools.enabled"] is False
        assert (live.FROZEN_PROFILE / folder / "settings_v3.visualizer.json").is_file()
