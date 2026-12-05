"""Settings persistence slice 4a, stage 3: loading the v3 owner set, record replay and the one-file migration.

Real stores and managers on temporary bases (never an operator profile). Files are placed by hand where a hostile
state is needed; a fresh store on the same path is the loader under test. Nothing pins a preset, a default or wording.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

import pytest

import core.settings.persistence as persistence_module
from core.settings import SettingsManager
from core.settings.change_set import MAIN_OWNER, VISUALIZER_OWNER
from core.settings.json_store import JsonSettingsStore, determine_storage_path
from core.settings.owner_files import OWNERS, join_snapshot, owner_paths, record_path
from core.settings.persistence import flush_and_close_settings_persistence

CUSTOM = "visualizer_custom_presets"
PROFILE = "OwnerLoad"


@pytest.fixture(autouse=True)
def _clean_process_persistence():
    flush_and_close_settings_persistence(timeout=2.0)
    yield
    flush_and_close_settings_persistence(timeout=2.0)


def _main(base: Path) -> Path:
    return (base / "settings_v3.json").resolve()


def _store(base: Path) -> JsonSettingsStore:
    return JsonSettingsStore(storage_path=_main(base), profile=PROFILE)


def _write_v2(base: Path, snapshot: dict, *, profile: str = PROFILE) -> bytes:
    data = json.dumps({"version": 2, "profile": profile, "snapshot": snapshot, "metadata": {"m": 1}}, indent=2).encode()
    (base / "settings_v2.json").write_bytes(data)
    return data


def _one_file_snapshot() -> dict:
    return {
        "plain": {"value": 1},
        "widgets": {"clock": {"enabled": True}, "spotify_visualizer": {"mode": "a", "nested": {"k": [1, 2]}}},
        CUSTOM: {"m": {"x": 1}},
    }


def _image(store: JsonSettingsStore) -> dict:
    return {key: store.value(key) for key in sorted(store.allKeys())}


def _seed_v3(base: Path) -> JsonSettingsStore:
    store = _store(base)
    store.setValue("plain.value", 1)
    store.setValue("widgets", {"clock": {"enabled": True}, "spotify_visualizer": {"mode": "a"}})
    store.setValue(CUSTOM, {"m": {"x": 1}})
    assert store.sync(wait=True, timeout=5.0) is True
    return store


def _backups(base: Path, kind: str) -> list[Path]:
    return sorted((base / "backups").glob(f"*.{kind}-*")) if (base / "backups").exists() else []


# ----------------------------------------------------------------------------------------------- the v3 load table
def test_a_v3_set_round_trips_through_a_fresh_store(tmp_path):
    first = _seed_v3(tmp_path)
    second = _store(tmp_path)
    assert _image(second) == _image(first)
    assert second.persistence_snapshot()["dirty"] is False and second.had_load_failure() is False
    assert second.value("widgets")["spotify_visualizer"] == {"mode": "a"}


def test_main_missing_is_a_fresh_profile_and_a_visualizer_file_beside_it_is_an_orphan_never_read(tmp_path):
    _seed_v3(tmp_path)
    main = _main(tmp_path)
    main.unlink()                                                    # an installer reset removed only the main file
    store = _store(tmp_path)
    assert store.exists() is False
    assert store.value(CUSTOM) is None and store.value("widgets") is None        # the orphan was not read
    store.setValue("plain.value", 5)
    assert store.sync(wait=True, timeout=5.0) is True
    assert _backups(tmp_path, "orphan")                                           # moved by the writer, kept
    assert not owner_paths(main)[VISUALIZER_OWNER].exists() and _store(tmp_path).value(CUSTOM) is None


def test_a_missing_visualizer_file_is_that_owner_at_defaults_and_nothing_is_dirty(tmp_path):
    _seed_v3(tmp_path)
    owner_paths(_main(tmp_path))[VISUALIZER_OWNER].unlink()
    main_bytes = _main(tmp_path).read_bytes()
    store = _store(tmp_path)
    assert store.value("plain.value") == 1 and store.value(CUSTOM) is None
    assert "spotify_visualizer" not in (store.value("widgets") or {})
    assert store.persistence_snapshot()["dirty"] is False and store.had_load_failure() is False
    assert _main(tmp_path).read_bytes() == main_bytes


@pytest.mark.parametrize("damage", ["truncated", "not_a_snapshot", "other_profile", "other_owner"])
def test_a_refused_visualizer_file_resets_that_owner_only_and_keeps_the_bytes(tmp_path, damage):
    seeded = _seed_v3(tmp_path)
    paths = owner_paths(_main(tmp_path))
    good = json.loads(paths[VISUALIZER_OWNER].read_text())
    if damage == "truncated":
        bad = paths[VISUALIZER_OWNER].read_bytes()[:20]
    else:
        if damage == "not_a_snapshot":
            good["snapshot"] = [1]
        elif damage == "other_profile":
            good["profile"] = "SomeoneElse"
        else:
            good["owner"] = "main"
        bad = json.dumps(good).encode()
    paths[VISUALIZER_OWNER].write_bytes(bad)
    main_bytes = paths[MAIN_OWNER].read_bytes()

    store = _store(tmp_path)
    assert set(store.load_failure_owners()) == {VISUALIZER_OWNER}
    assert store.value("plain.value") == seeded.value("plain.value")             # the other owner is untouched
    assert store.value(CUSTOM) is None
    assert store.persistence_snapshot()["dirty"] is True                          # defaults are owed to that owner
    assert store.sync(wait=True, timeout=5.0) is True
    assert paths[MAIN_OWNER].read_bytes() == main_bytes                           # main was not rewritten
    kept = _backups(tmp_path, "corrupt")
    assert [p.read_bytes() for p in kept] == [bad]                                # the refused bytes are kept
    assert _store(tmp_path).had_load_failure() is False                           # and the next load is clean


def test_a_refused_main_file_resets_main_only_and_the_visualizer_keeps_its_values(tmp_path):
    seeded = _seed_v3(tmp_path)
    paths = owner_paths(_main(tmp_path))
    visualizer_bytes = paths[VISUALIZER_OWNER].read_bytes()
    paths[MAIN_OWNER].write_bytes(b"{ broken")

    store = _store(tmp_path)
    assert set(store.load_failure_owners()) == {MAIN_OWNER}
    assert store.value("plain.value") is None
    assert store.value(CUSTOM) == seeded.value(CUSTOM)
    assert store.value("widgets")["spotify_visualizer"] == {"mode": "a"}
    assert store.sync(wait=True, timeout=5.0) is True
    assert paths[VISUALIZER_OWNER].read_bytes() == visualizer_bytes             # the intact owner was not rewritten
    assert [p.read_bytes() for p in _backups(tmp_path, "corrupt")] == [b"{ broken"]


def test_an_unreadable_record_is_ignored_by_the_load_and_set_aside_by_the_next_write(tmp_path):
    store = _seed_v3(tmp_path)
    record = record_path(_main(tmp_path))
    record.write_bytes(b"{ not a record")
    fresh = _store(tmp_path)
    assert _image(fresh) == _image(store) and fresh.persistence_snapshot()["dirty"] is False

    fresh.setValue("plain.value", 2)
    assert fresh.sync(wait=True, timeout=5.0) is True
    assert not record.exists()
    assert [p.read_bytes() for p in _backups(tmp_path, "corrupt")] == [b"{ not a record"]


# -------------------------------------------------------------------------------------- one-file forward migration
def test_a_one_file_profile_loads_marks_both_owners_dirty_and_the_first_flush_writes_the_v3_set(tmp_path):
    v2_bytes = _write_v2(tmp_path, _one_file_snapshot())
    seen: list[object] = []
    store = _store(tmp_path)
    assert store.exists() is True and store.had_load_failure() is False
    assert store.value("plain.value") == 1 and store.value(CUSTOM) == {"m": {"x": 1}}
    assert store.value("widgets")["spotify_visualizer"]["mode"] == "a"
    assert store.persistence_snapshot()["dirty"] is True
    assert not _main(tmp_path).exists()                                            # the load wrote nothing

    real = persistence_module._write_snapshot
    persistence_module._write_snapshot = lambda request: (seen.append(request.owners), real(request))
    try:
        assert store.sync(wait=True, timeout=5.0) is True
    finally:
        persistence_module._write_snapshot = real
    assert seen == [frozenset(OWNERS)]                                            # one cross-owner commit
    assert all(path.exists() for path in owner_paths(_main(tmp_path)).values())
    assert not record_path(_main(tmp_path)).exists()
    assert (tmp_path / "settings_v2.json").read_bytes() == v2_bytes                # the older file is never modified
    assert not (tmp_path / "backups").exists()                                     # and there is no pre-split copy

    migrated = _store(tmp_path)
    assert _image(migrated) == _image(store) and migrated.persistence_snapshot()["dirty"] is False


def test_once_the_v3_main_exists_the_one_file_profile_is_ignored(tmp_path):
    _write_v2(tmp_path, _one_file_snapshot())
    store = _store(tmp_path)
    assert store.sync(wait=True, timeout=5.0) is True
    before = _image(store)
    _write_v2(tmp_path, {"plain": {"value": 999}})                                 # a later edit of the older file
    assert _image(_store(tmp_path)) == before


def test_an_unreadable_one_file_profile_starts_at_defaults_and_is_never_moved_or_rewritten(tmp_path):
    (tmp_path / "settings_v2.json").write_bytes(b"{ broken")
    store = _store(tmp_path)
    assert store.had_load_failure() is True and store.allKeys() == []
    assert store.sync(wait=True, timeout=5.0) is True
    assert (tmp_path / "settings_v2.json").read_bytes() == b"{ broken"
    assert not _backups(tmp_path, "corrupt")


def test_a_one_file_profile_of_another_profile_is_not_adopted_and_never_moved_or_rewritten(tmp_path):
    other = _write_v2(tmp_path, _one_file_snapshot(), profile="SomeOtherProfile")
    store = _store(tmp_path)
    assert store.had_load_failure() is True and store.allKeys() == []
    assert store.value(CUSTOM) is None and store.value("plain.value") is None
    assert store.sync(wait=True, timeout=5.0) is True
    assert (tmp_path / "settings_v2.json").read_bytes() == other
    assert not _backups(tmp_path, "corrupt")


def test_a_one_file_profile_of_the_same_profile_is_adopted(tmp_path):
    _write_v2(tmp_path, _one_file_snapshot(), profile=PROFILE)
    assert _store(tmp_path).value("plain.value") == 1


def test_the_dashboard_one_file_profile_written_under_its_earlier_name_is_adopted(tmp_path):
    """The operator's real Dashboard file says ``Screensaver_MC``: the same profile under its earlier name."""
    _write_v2(tmp_path, _one_file_snapshot(), profile="Screensaver_MC")
    adopted = JsonSettingsStore(storage_path=_main(tmp_path), profile="Dashboard")
    assert adopted.had_load_failure() is False and adopted.value("plain.value") == 1
    refused = JsonSettingsStore(storage_path=_main(tmp_path), profile="Screensaver")     # not an alias for another one
    assert refused.had_load_failure() is True and refused.value("plain.value") is None


def test_a_settings_manager_on_a_one_file_profile_migrates_it_without_the_first_run_import(tmp_path):
    app = f"Migrate_{uuid.uuid4().hex}"
    source = _manager_profile(tmp_path / "source", app)            # a real profile, written by the real manager
    source_manager, source_main = source
    source_manager.set("ui.last_tab_index", 4)
    assert source_manager.flush(timeout=5.0) is True
    one_file = join_snapshot({owner: json.loads(path.read_text())["snapshot"]
                              for owner, path in owner_paths(source_main).items()})

    target_main = determine_storage_path(app, base_dir=tmp_path / "target")
    target_main.parent.mkdir(parents=True)
    v2_bytes = _write_v2(target_main.parent, one_file, profile=app)
    manager = SettingsManager(organization="Test", application=app, storage_base_dir=tmp_path / "target")
    assert manager.get("ui.last_tab_index") == 4                    # read from the one-file profile, no first-run import
    assert manager.get("widgets")["spotify_visualizer"] == source_manager.get("widgets")["spotify_visualizer"]
    assert manager.flush(timeout=5.0) is True
    assert all(path.exists() for path in owner_paths(target_main).values())
    assert (target_main.parent / "settings_v2.json").read_bytes() == v2_bytes
    second = JsonSettingsStore(storage_path=target_main, profile=app)
    assert second.value("ui")["last_tab_index"] == 4 and second.value(CUSTOM) == manager._settings.value(CUSTOM)


def _manager_profile(base: Path, app: str):
    manager = SettingsManager(organization="Test", application=app, storage_base_dir=base)
    return manager, manager.get_storage_path()


def test_a_refused_main_owner_resets_main_defaults_but_the_manager_keeps_the_visualizer_values(tmp_path):
    app = f"ScopedReset_{uuid.uuid4().hex}"
    manager, main = _manager_profile(tmp_path / "source", app)
    original_tab = manager.get("ui.last_tab_index")
    manager.set("ui.last_tab_index", int(original_tab or 0) + 3)             # a main-owner value the reset must lose
    section = manager.get("widgets")["spotify_visualizer"]
    custom = manager._settings.value(CUSTOM)
    assert manager.flush(timeout=5.0) is True

    copy = tmp_path / "copy"                                                   # a fresh store on a copy of the files
    shutil.copytree(tmp_path / "source", copy)
    broken_main = determine_storage_path(app, base_dir=copy)
    broken_main.write_bytes(b"{ broken")
    rebuilt = SettingsManager(organization="Test", application=app, storage_base_dir=copy)
    assert rebuilt.get("ui.last_tab_index") == original_tab                    # main went back to its defaults
    assert rebuilt.get("widgets")["spotify_visualizer"] == section             # the Visualizer owner kept its values
    assert rebuilt._settings.value(CUSTOM) == custom
    assert rebuilt.flush(timeout=5.0) is True
    assert [p.read_bytes() for p in _backups(broken_main.parent, "corrupt")] == [b"{ broken"]


# --------------------------------------------------------------------------------------- redo record replay at load
def _record_for(base: Path, old: dict, new: dict) -> Path:
    from core.settings.owner_files import RecordEntry, build_record, serialize_record, sha256_hex
    entries = [RecordEntry(name=owner, old_sha256=None if old[owner] is None else sha256_hex(old[owner]),
                           new_sha256=sha256_hex(new[owner]), data=new[owner])
               for owner in OWNERS if new[owner] is not None]
    path = record_path(_main(base))
    path.write_bytes(serialize_record(build_record(os.getpid() + 1, entries)))      # another process wrote it
    return path


def _owner_bytes(base: Path) -> dict:
    return {owner: (path.read_bytes() if path.exists() else None) for owner, path in owner_paths(_main(base)).items()}


def _newer_set(base: Path) -> dict:
    """A second real profile with different values: its two owner files are 'what the interrupted commit meant to write'."""
    newer = _store(base)
    newer.setValue("plain.value", 2)
    newer.setValue("widgets", {"clock": {"enabled": True}, "spotify_visualizer": {"mode": "b"}})
    newer.setValue(CUSTOM, {"m": {"x": 2}})
    assert newer.sync(wait=True, timeout=5.0) is True
    return _owner_bytes(base)


def test_a_record_over_old_files_is_replayed_in_memory_the_load_writes_nothing_and_the_next_write_completes_it(tmp_path):
    _seed_v3(tmp_path / "old")
    new = _newer_set(tmp_path / "new")
    base = tmp_path / "crashed"
    shutil.copytree(tmp_path / "old", base)                        # the crash left the OLD files with a durable record
    old = _owner_bytes(base)
    record = _record_for(base, old, new)

    store = _store(base)
    assert store.value("plain.value") == 2 and store.value(CUSTOM) == {"m": {"x": 2}}   # the new image, from the record
    assert store.value("widgets")["spotify_visualizer"]["mode"] == "b"
    assert _owner_bytes(base) == old and record.exists()                                  # reading wrote nothing
    assert store.persistence_snapshot()["dirty"] is True

    assert store.sync(wait=True, timeout=5.0) is True
    assert not record.exists()
    rewritten = _owner_bytes(base)
    assert all(rewritten[owner] != old[owner] for owner in (MAIN_OWNER, VISUALIZER_OWNER))  # both owner files were rewritten from the replayed image
    assert _image(_store(base)) == _image(store)


def test_a_record_over_files_that_already_are_new_is_kept_and_leaves_nothing_dirty(tmp_path):
    _seed_v3(tmp_path / "old")
    new = _newer_set(tmp_path / "new")
    base = tmp_path / "finished"
    shutil.copytree(tmp_path / "new", base)                        # C4 and C5 both completed; only C6 was lost
    record = _record_for(base, _owner_bytes(tmp_path / "old"), new)
    store = _store(base)
    assert store.value("plain.value") == 2
    assert store.persistence_snapshot()["dirty"] is False and record.exists()


def test_a_record_over_files_a_later_commit_replaced_is_superseded_not_applied(tmp_path):
    _seed_v3(tmp_path / "old")
    new = _newer_set(tmp_path / "new")
    base = tmp_path / "later"
    shutil.copytree(tmp_path / "old", base)
    old = _owner_bytes(base)
    _record_for(base, old, new)
    later = _store(tmp_path / "scratch")
    later.setValue("plain.value", 3)
    assert later.sync(wait=True, timeout=5.0) is True
    main = owner_paths(_main(base))[MAIN_OWNER]
    main.write_bytes(owner_paths(_main(tmp_path / "scratch"))[MAIN_OWNER].read_bytes())  # neither old nor new
    store = _store(base)
    assert store.value("plain.value") == 3                          # the later write wins; the record's new bytes are not adopted
    assert store.value(CUSTOM) == {"m": {"x": 2}}                  # the other owner still was old, so it did adopt
