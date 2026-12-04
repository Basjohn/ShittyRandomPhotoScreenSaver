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
    assert owner_paths(main)["visualizer"].exists()
    result = reverse_split(app, base_dir=tmp_path)
    assert result["written"] == main.with_name("settings_v2.json")
    assert [p.exists() for p in (*owner_paths(main).values(), record_path(main))] == [False, False, False]
    on_disk = json.loads(result["written"].read_text(encoding="utf-8"))
    assert on_disk["version"] == 2 and on_disk["profile"] == app and "owner" not in on_disk
    assert SECTION.split(".")[1] in on_disk["snapshot"]["widgets"]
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

    def merge(widgets, _section, *, hydrated):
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
