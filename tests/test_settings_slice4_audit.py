"""Settings persistence slice 4 audit: the durability steps a crash simulation cannot see.

A crash test raises at a seam and reloads; it cannot tell whether bytes reached the disk before the rename that
publishes them. These tests watch the real calls instead: every temp file is fsynced before it replaces its target,
the Windows replace asks for write-through, and the POSIX replace flushes the directory entry. Temporary bases only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import core.settings.persistence as persistence_module
from core.settings.json_store import JsonSettingsStore
from core.settings.owner_files import owner_paths, record_path
from core.settings.persistence import flush_and_close_settings_persistence

pytestmark = pytest.mark.real_fsync

CUSTOM = "visualizer_custom_presets"


@pytest.fixture(autouse=True)
def _clean_process_persistence():
    flush_and_close_settings_persistence(timeout=2.0)
    yield
    flush_and_close_settings_persistence(timeout=2.0)


def _store(base: Path) -> JsonSettingsStore:
    return JsonSettingsStore(storage_path=(base / "settings.json").resolve(), profile="Slice4Audit")


def test_every_owner_file_and_the_record_are_fsynced_before_they_replace_their_target(tmp_path, monkeypatch):
    store = _store(tmp_path)
    store.setValue("plain.value", 1)
    store.setValue(CUSTOM, {"m": {"x": 1}})
    assert store.sync(wait=True, timeout=5.0)

    events: list[str] = []
    real_fsync = os.fsync
    real_replace = persistence_module._atomic_replace_durable

    def fsync(fd):
        events.append("fsync")
        return real_fsync(fd)

    def replace(temp_path, target_path):
        events.append(f"replace {Path(target_path).name}")
        real_replace(temp_path, target_path)
        events.append("replaced")

    monkeypatch.setattr(persistence_module.os, "fsync", fsync)
    monkeypatch.setattr(persistence_module, "_atomic_replace_durable", replace)
    store.setValue("plain.value", 2)
    store.setValue(CUSTOM, {"m": {"x": 2}})                 # both owners: record, then each owner file
    assert store.sync(wait=True, timeout=5.0)
    store.setValue("plain.value", 3)                        # one owner: its file only
    assert store.sync(wait=True, timeout=5.0)

    replaces = [i for i, e in enumerate(events) if e.startswith("replace ")]
    assert [events[i].split(" ", 1)[1] for i in replaces] == [
        "settings.commit.json", "settings.json", "settings.visualizer.json", "settings.json"]
    previous_end = -1
    for index in replaces:
        # The temp file's own fsync happens after the previous replace returned and before this one starts.
        assert "fsync" in events[previous_end + 1:index], events
        previous_end = events.index("replaced", index)


def test_an_unreadable_record_that_cannot_be_set_aside_does_not_block_every_later_save(tmp_path):
    """C0 sets an unreadable record aside like any refused file: best effort, never a reason to refuse every save."""
    store = _store(tmp_path)
    store.setValue("plain.value", 1)
    store.setValue(CUSTOM, {"m": {"x": 1}})
    assert store.sync(wait=True, timeout=5.0)
    flush_and_close_settings_persistence(timeout=2.0)
    main = Path(store.fileName())
    record_path(main).write_bytes(b"{ broken")
    (tmp_path / "backups").write_bytes(b"a file, so the backups folder cannot be made")

    store = _store(tmp_path)
    store.setValue("plain.value", 42)                                   # one owner
    assert store.sync(wait=True, timeout=5.0) is True, "an unreadable record that cannot be moved blocks every save"
    flush_and_close_settings_persistence(timeout=2.0)
    store = _store(tmp_path)                                            # the load never reads the unreadable record
    assert store.value("plain.value") == 42 and store.value(CUSTOM) == {"m": {"x": 1}}
    store.setValue("plain.value", 43)
    store.setValue(CUSTOM, {"m": {"x": 43}})                            # both owners: its own record replaces it
    assert store.sync(wait=True, timeout=5.0) is True
    flush_and_close_settings_persistence(timeout=2.0)
    reloaded = _store(tmp_path)
    assert reloaded.value("plain.value") == 43 and reloaded.value(CUSTOM) == {"m": {"x": 43}}
    assert not record_path(main).exists()


def _seed_both(base: Path) -> tuple[Path, dict]:
    store = _store(base)
    store.setValue("plain.value", 1)
    store.setValue(CUSTOM, {"m": {"x": 1}})
    assert store.sync(wait=True, timeout=5.0)
    flush_and_close_settings_persistence(timeout=2.0)
    main = Path(store.fileName())
    return main, {owner: path.read_bytes() for owner, path in owner_paths(main).items() if path.exists()}


@pytest.mark.parametrize("owner", ["main", "visualizer"])
def test_a_v3_owner_file_of_another_profile_is_refused_for_that_owner_only(tmp_path, owner):
    main, held = _seed_both(tmp_path)
    path = owner_paths(main)[owner]
    payload = json.loads(held[owner])
    payload["profile"] = "AnotherProfile"
    foreign = json.dumps(payload).encode()
    path.write_bytes(foreign)
    store = _store(tmp_path)
    assert dict(store.load_failure_owners()) == {owner: "profile_mismatch"}
    if owner == "main":
        assert store.value("plain.value") is None and store.value(CUSTOM) == {"m": {"x": 1}}
    else:
        assert store.value(CUSTOM) is None and store.value("plain.value") == 1
    assert store.sync(wait=True, timeout=5.0)
    flush_and_close_settings_persistence(timeout=2.0)
    other = "visualizer" if owner == "main" else "main"
    assert owner_paths(main)[other].read_bytes() == held[other]          # the other owner's file is never touched
    assert [p.read_bytes() for p in (tmp_path / "backups").glob(f"{path.name}.corrupt-*")] == [foreign]


def test_a_one_file_main_of_another_profile_at_the_v3_path_is_never_adopted_and_its_bytes_survive(tmp_path):
    main, _ = _seed_both(tmp_path)
    foreign = json.dumps({"version": 2, "profile": "AnotherProfile", "snapshot": {"plain": {"value": "theirs"}}}).encode()
    main.write_bytes(foreign)
    store = _store(tmp_path)
    assert dict(store.load_failure_owners()) == {"main": "profile_mismatch"}
    assert store.value("plain.value") is None
    assert store.sync(wait=True, timeout=5.0)
    flush_and_close_settings_persistence(timeout=2.0)
    assert [p.read_bytes() for p in (tmp_path / "backups").glob(f"{main.name}.corrupt-*")] == [foreign]
    assert _store(tmp_path).value("plain.value") is None


class _FakeMoveFileEx:
    def __init__(self, calls):
        self.calls = calls
        self.argtypes = None
        self.restype = None

    def __call__(self, source, target, flags):
        self.calls.append(int(flags))
        os.replace(source, target)
        return 1


@pytest.mark.skipif(os.name != "nt", reason="the Windows replace path")
def test_the_windows_replace_is_one_move_file_ex_with_replace_existing_and_write_through(tmp_path, monkeypatch):
    import ctypes

    calls: list[int] = []

    class _Kernel32:
        MoveFileExW = _FakeMoveFileEx(calls)

    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: _Kernel32())
    target = tmp_path / "settings.json"
    target.write_bytes(b"old")
    temp = tmp_path / ".settings.json.tmp"
    temp.write_bytes(b"new")
    persistence_module._atomic_replace_durable(temp, target)
    assert target.read_bytes() == b"new" and not temp.exists()
    assert len(calls) == 1
    assert calls[0] & 0x1 and calls[0] & 0x8                # MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH


def test_the_posix_replace_flushes_the_directory_entry_after_the_rename(tmp_path, monkeypatch):
    target = tmp_path / "settings.json"
    target.write_bytes(b"old")
    temp = tmp_path / ".settings.json.tmp"
    temp.write_bytes(b"new")
    events: list[tuple] = []
    directory_fd = 987654

    def fake_open(path, flags, *args, **kwargs):
        assert os.path.normcase(str(path)) == os.path.normcase(str(tmp_path))
        events.append(("open", str(path)))
        return directory_fd

    monkeypatch.setattr(persistence_module.os, "open", fake_open)
    monkeypatch.setattr(persistence_module.os, "fsync", lambda fd: events.append(("fsync", fd)))
    monkeypatch.setattr(persistence_module.os, "close", lambda fd: events.append(("close", fd)))
    monkeypatch.setattr(persistence_module.os, "name", "posix")
    persistence_module._atomic_replace_durable(temp, target)
    monkeypatch.undo()
    assert target.read_bytes() == b"new"
    assert ("fsync", directory_fd) in events and events.index(("fsync", directory_fd)) < events.index(("close", directory_fd))
