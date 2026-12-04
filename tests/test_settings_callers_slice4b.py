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
