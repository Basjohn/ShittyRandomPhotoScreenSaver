"""Settings persistence slice 4b: the callers move to the owner-file design (temporary bases only)."""
from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest

from core.settings import SettingsManager
from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

SECTION = "widgets.spotify_visualizer"


@pytest.fixture
def manager(tmp_path):
    manager = SettingsManager(organization="Test", application=f"Callers4b_{uuid.uuid4().hex}", storage_base_dir=tmp_path)
    yield manager
    manager.flush(timeout=5.0)


# ----------------------------------------------------------------------------------------------- the reverse tool
def _image(store) -> dict:
    return {key: store.peek(key) for key in sorted(store.allKeys())}


def _migrated_profile(tmp_path):
    """A real profile written by the real manager: both owners and a metadata mark."""
    app = f"Reverse_{uuid.uuid4().hex}"
    manager = SettingsManager(organization="Test", application=app, storage_base_dir=tmp_path)
    manager.set(SECTION, {**dict(manager.get(SECTION) or {}), "reverse_marker": 7})
    manager.set("reverse.plain", 3)
    assert manager.flush(timeout=5.0)
    return app, manager


def test_reverse_split_writes_the_one_file_profile_and_removes_the_v3_set(tmp_path):
    from core.settings.json_store import JsonSettingsStore
    from core.settings.owner_files import owner_paths, record_path
    from tools.settings_reverse_split import reverse_split

    app, manager = _migrated_profile(tmp_path)
    main = manager._storage_path
    before = _image(manager._settings)
    assert owner_paths(main)["visualizer"].exists() and owner_paths(main)["terrain"].exists()
    result = reverse_split(app, base_dir=tmp_path)
    assert result["written"] == main.with_name("settings_v2.json")
    assert [p.exists() for p in (*owner_paths(main).values(), record_path(main))] == [False] * 4
    on_disk = json.loads(result["written"].read_text(encoding="utf-8"))
    assert on_disk["version"] == 2 and on_disk["profile"] == app and "owner" not in on_disk
    assert SECTION.split(".")[1] in on_disk["snapshot"]["widgets"]
    # The carved leaf comes back into the one-file profile's section (the join of the owner files).
    assert "shockwave_grid_terrain" in on_disk["snapshot"]["widgets"][SECTION.split(".")[1]]
    # The one-file profile loads to the image the v3 set held (a fresh store reads it as the older layout).
    assert _image(JsonSettingsStore(storage_path=main, profile=app)) == before


def test_reverse_split_removes_nothing_when_the_one_file_write_fails(tmp_path, monkeypatch):
    import core.settings.persistence as persistence
    from core.settings.owner_files import owner_paths
    from tools.settings_reverse_split import reverse_split

    app, manager = _migrated_profile(tmp_path)
    main = manager._storage_path
    held = {name: path.read_bytes() for name, path in owner_paths(main).items()}

    def refuse(temp_path, target_path):
        raise OSError("injected at the atomic replace")
    monkeypatch.setattr(persistence, "_atomic_replace_durable", refuse)
    with pytest.raises(OSError):
        reverse_split(app, base_dir=tmp_path)
    assert {name: path.read_bytes() for name, path in owner_paths(main).items()} == held
    assert not main.with_name("settings_v2.json").exists()


def test_reverse_split_refuses_a_profile_that_is_not_in_the_v3_layout(tmp_path):
    from tools.settings_reverse_split import ReverseSplitRefused, reverse_split
    with pytest.raises(ReverseSplitRefused):
        reverse_split(f"Absent_{uuid.uuid4().hex}", base_dir=tmp_path)
    assert not list(tmp_path.rglob("settings_v2.json"))


# ------------------------------------------------------------------------------------- the live-check profile copy
def test_live_check_edits_a_copied_v3_profile_through_the_store_and_the_source_is_untouched(tmp_path):
    from tools.visualizer_live_check import _prepare_profile, retire_profile_copy

    appdata = tmp_path / "appdata"
    for application in ("Screensaver", "Dashboard"):
        source = SettingsManager(organization="Test", application=application, storage_base_dir=appdata)
        assert source.flush(timeout=5.0)
    source_files = {p.relative_to(appdata): p.read_bytes() for p in appdata.rglob("settings_v3*.json")}
    assert source_files, "the source profile is the v3 owner files"
    mode = "shockwave_grid"
    root = _prepare_profile(tmp_path / "run", mode, 1, {}, appdata_root=appdata)
    copy = SettingsManager(organization="Test", application="Dashboard", storage_base_dir=root)
    assert copy.get(SECTION)["mode"] == mode and copy.get(SECTION)[f"preset_{mode}"] == 0
    assert {p.relative_to(appdata): p.read_bytes() for p in appdata.rglob("settings_v3*.json")} == source_files
    kept = {p.name for p in retire_profile_copy(tmp_path / "run")}
    assert {"run_settings_v3_dashboard.json", "run_settings_v3_dashboard.visualizer.json"} <= kept


def test_the_tools_copy_the_v3_set_and_never_the_redo_record(tmp_path):
    from tools.profile_copy import copy_profile_files

    real = tmp_path / "real"
    real.mkdir()
    for name in ("settings_v3.json", "settings_v3.visualizer.json", "settings_v3.terrain.json",
                 "settings_v3.commit.json", "settings_v2.json"):
        (real / name).write_bytes(name.encode())
    copied = copy_profile_files(real, tmp_path / "scratch")
    assert sorted(p.name for p in copied) == ["settings_v2.json", "settings_v3.json", "settings_v3.terrain.json",
                                              "settings_v3.visualizer.json"]
    assert all(p.read_bytes() == p.name.encode() for p in copied)
    only = copy_profile_files(real, tmp_path / "scratch2", only=real / "settings_v3.json")
    assert sorted(p.name for p in only) == ["settings_v3.json", "settings_v3.terrain.json", "settings_v3.visualizer.json"]
    assert {p.name: p.read_bytes() for p in real.iterdir()} == {p.name: p.name.encode() for p in real.iterdir()}


@pytest.mark.parametrize("folder", ["SRPSS", "SRPSS_Dashboard"])
def test_a_copied_profile_brings_the_users_own_themes(tmp_path, monkeypatch, folder):
    """Its settings may name one: read by a manager on the copy, or by a product started with the copy as AppData."""
    from core.settings import storage_paths
    from tools.profile_copy import copy_profile_files

    real, copy = tmp_path / "real", tmp_path / "copy"
    (real / folder).mkdir(parents=True)
    (real / "SRPSS" / "themes").mkdir(parents=True)
    (real / folder / "settings_v3.json").write_bytes(b"{}")
    (real / "SRPSS" / "themes" / "mine.srappearance").write_bytes(b"mine")
    copied = copy_profile_files(real / folder, copy / folder)
    monkeypatch.setattr(storage_paths, "_appdata_root", lambda: copy)
    storage_paths.reset_module_cache()
    for profile in (storage_paths.StorageRoot(copy / folder), "Dashboard"):
        found = storage_paths.get_user_themes_dir(profile) / "mine.srappearance"
        assert found.read_bytes() == b"mine" and found in copied
    assert sorted(p.name for p in real.rglob("*") if p.is_file()) == ["mine.srappearance", "settings_v3.json"]


def test_a_tool_reads_the_operators_settings_through_a_scratch_copy_and_never_changes_the_real_files(tmp_path, monkeypatch):
    from tools.profile_copy import copied_settings_manager

    appdata = tmp_path / "appdata"
    real = SettingsManager(organization="Test", application="Screensaver", storage_base_dir=appdata)
    real.set(SECTION, {**dict(real.get(SECTION) or {}), "mode": "shockwave_grid"})
    assert real.flush(timeout=5.0)
    def files():
        return {p.relative_to(appdata).as_posix(): p.read_bytes() for p in appdata.rglob("*") if p.is_file()}

    real_files = files()
    # The platform's roaming root (``%APPDATA%`` on Windows, ``$XDG_CONFIG_HOME`` on Linux) is the seam the tool reads.
    monkeypatch.setattr("core.platform_paths.user_roaming_root", lambda: appdata)
    with copied_settings_manager("callers_slice4b_probe") as copy:
        assert copy.get(SECTION)["mode"] == "shockwave_grid"
        copy.set(SECTION, {**copy.get(SECTION), "mode": "bubble"})              # what a tool's manager may do
        assert copy.flush(timeout=5.0)
        assert copy._storage_path.parent != (appdata / "SRPSS")
    assert files() == real_files


def test_backup_settings_is_gone(manager):
    assert not hasattr(manager, "backup_settings")


def test_migration_backup_goes_through_the_atomic_helper_and_leaves_no_partial_file(manager, monkeypatch):
    import core.settings.persistence as persistence
    backups = manager._storage_path.parent / "backups"
    manager._write_migration_backup({"a": 1})
    (written,) = backups.glob("qsettings_snapshot_*.json")
    assert json.loads(written.read_text(encoding="utf-8"))["data"] == {"a": 1}
    assert not list(backups.glob("*.tmp")) and not list(backups.glob(".*.tmp"))
    written.unlink()

    def refuse(temp_path, target_path):
        raise OSError("injected at the atomic replace")
    monkeypatch.setattr(persistence, "_atomic_replace_durable", refuse)
    manager._write_migration_backup({"a": 2})                       # best effort: logged, never raised
    assert not list(backups.glob("qsettings_snapshot_*.json")), "a failed replace must leave no backup file"
    assert not list(backups.glob(".*.tmp"))


def test_studio_draft_config_writes_the_custom_cache_inside_one_change_set(manager, monkeypatch):
    """``_draft_config`` reads the section saving would store; the merge it calls also writes the Custom cache. Every
    write the merge makes is one store revision and one notice (the draft is not a stream of revisions)."""
    import ui.tabs.widgets_tab_media as media
    from ui.studio.settings_link import VisualizerSettingsStore

    mode = "shockwave_grid"
    seen_revisions = []

    def merge(widgets, _section, *, hydrated, prepare_for_write=True):
        assert prepare_for_write is False                    # a draft is read, never prepared for a write
        manager.set(VISUALIZER_CUSTOM_STORAGE_KEY, {mode: {"marker": 1}})
        manager.set(SECTION, {"mode": mode, "marker": 2})
        return {"mode": mode}, mode, 0

    tab = SimpleNamespace(_settings=manager, _merge_visualizer_section_save=merge,
                          _vis_body_host=SimpleNamespace(enabled_modes=[mode]))
    monkeypatch.setattr(media, "save_visualizer_settings", lambda _tab: {})
    link = object.__new__(VisualizerSettingsStore)
    link._tab, link._mode = tab, mode
    published = []
    manager.settings_changed.connect(lambda key, value: published.append(key))
    store = manager._settings
    before = store.state_revision
    link._draft_config()
    seen_revisions.append(store.state_revision - before)
    assert seen_revisions == [1], "the two writes of the merge must be one revision"
    assert any(key.startswith(VISUALIZER_CUSTOM_STORAGE_KEY) for key in store.last_change_set.keys)
    assert SECTION in store.last_change_set.keys
