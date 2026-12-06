"""Settings slice 4a, independent audit: hazards the implementer's own tests do not cover.

Real stores, managers and the real ordered writer on temporary bases. A crash is an exception at the real seam
(``_atomic_replace_durable`` or ``_write_durable_temp``); the disk is read back by a fresh store. Expectations are
derived from the store's own image; nothing pins a preset, a default or wording.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import uuid
from pathlib import Path

import pytest

import core.settings.persistence as persistence_module
from core.settings import SettingsManager
from core.settings.change_set import MAIN_OWNER, VISUALIZER_OWNER
from core.settings.json_store import JsonSettingsStore, determine_storage_path
from core.settings.owner_files import (
    OWNERS,
    RecordEntry,
    build_record,
    owner_paths,
    record_path,
    serialize_owner,
    serialize_record,
    sha256_hex,
    split_snapshot,
)
from core.settings.persistence import _nested_snapshot, flush_and_close_settings_persistence

CUSTOM = "visualizer_custom_presets"
PROFILE = "OwnerAudit"


@pytest.fixture(autouse=True)
def _clean_process_persistence():
    flush_and_close_settings_persistence(timeout=2.0)
    yield
    flush_and_close_settings_persistence(timeout=2.0)


def _main(base: Path) -> Path:
    return (base / "settings_v3.json").resolve()


def _store(base: Path) -> JsonSettingsStore:
    return JsonSettingsStore(storage_path=_main(base), profile=PROFILE)


def _image(store: JsonSettingsStore) -> dict:
    return {key: store.value(key) for key in sorted(store.allKeys())}


def _bytes(base: Path) -> dict:
    return {o: (p.read_bytes() if p.exists() else None) for o, p in owner_paths(_main(base)).items()}


def _seed(base: Path) -> JsonSettingsStore:
    store = _store(base)
    store.setValue("plain.value", 1)
    # A carved leaf (the terrain owner's) so all three owner files exist.
    store.setValue("widgets", {"clock": {"enabled": True},
                               "spotify_visualizer": {"mode": "a", "shockwave_grid_terrain": {"h": [1]}}})
    store.setValue(CUSTOM, {"m": {"x": 1}})
    assert store.sync(wait=True, timeout=5.0) is True
    return store


def _disk_image(base: Path, tmp: Path) -> dict:
    """What a fresh store reads from the owner files of ``base`` with the record IGNORED (a copy without it)."""
    copy = tmp / f"copy_{uuid.uuid4().hex}"
    copy.mkdir()
    for owner, path in owner_paths(_main(base)).items():
        if path.exists():
            shutil.copy2(path, owner_paths(_main(copy))[owner])
    profile = PROFILE
    main_file = _main(base)
    if main_file.exists():
        profile = json.loads(main_file.read_text(encoding="utf-8")).get("profile", PROFILE)
    return _image(JsonSettingsStore(storage_path=_main(copy), profile=profile))


class _Seam:
    def __init__(self, monkeypatch):
        self.fail_on = None
        real_replace = persistence_module._atomic_replace_durable
        real_temp = persistence_module._write_durable_temp

        def replace(temp, target):
            if self.fail_on == ("replace", target.name):
                raise OSError(f"injected at replace of {target.name}")
            real_replace(temp, target)

        def temp_write(temp, data):
            name = temp.name[1:].rsplit(f".{os.getpid()}.tmp", 1)[0]
            if self.fail_on == ("temp", name):
                raise OSError(f"injected at temp of {name}")
            real_temp(temp, data)

        monkeypatch.setattr(persistence_module, "_atomic_replace_durable", replace)
        monkeypatch.setattr(persistence_module, "_write_durable_temp", temp_write)


class _RecordRemovalSpy:
    """Records, at every deletion of the redo record, whether the disk then is all-new (equal to the live image)."""

    def __init__(self, monkeypatch, store, base, tmp):
        self.verdicts = []
        real = persistence_module._remove_record

        def spy(main_path):
            self.verdicts.append(_disk_image(base, tmp) == _image(store))
            real(main_path)

        monkeypatch.setattr(persistence_module, "_remove_record", spy)


# ----------------------------------------------------------------------------------- 2a own leftover + single owner
def test_a_single_owner_retry_after_a_failed_cross_owner_commit_never_deletes_the_record_over_a_mixed_pair(
    tmp_path, monkeypatch,
):
    store = _seed(tmp_path)
    seam = _Seam(monkeypatch)
    spy = _RecordRemovalSpy(monkeypatch, store, tmp_path, tmp_path)

    # R1 = single {main} held in flight; a Visualizer change then makes R2 = {main, visualizer} (R1 not yet acknowledged).
    started, release = threading.Event(), threading.Event()
    real = persistence_module._write_snapshot
    calls = []

    def gated(request):
        calls.append(request.owners)
        if len(calls) == 1:
            started.set()
            assert release.wait(5.0)
        real(request)

    monkeypatch.setattr(persistence_module, "_write_snapshot", gated)
    store.setValue("plain.value", 2)
    store.sync()
    assert started.wait(5.0)
    store.setValue(CUSTOM, {"m": {"x": 9}})
    store.sync()                                             # pending R2, owners = {main (R1 unacknowledged), visualizer}
    seam.fail_on = ("replace", owner_paths(_main(tmp_path))[VISUALIZER_OWNER].name)   # C5 of R2 fails: main new, vis old
    release.set()
    assert store.sync(wait=True, timeout=5.0) is False
    mid = _bytes(tmp_path)
    assert record_path(_main(tmp_path)).exists()
    assert store._dirty_owners, "the failed commit must leave the store owing something"

    # Whatever the store now owes, the retry must end with the visualizer new before the record goes.
    seam.fail_on = None
    assert store.sync(wait=True, timeout=5.0) is True
    assert _disk_image(tmp_path, tmp_path) == _image(store)
    assert spy.verdicts and all(spy.verdicts), "the record was deleted while the disk was not all-new"
    assert _bytes(tmp_path) != mid


def test_a_crash_inside_the_retry_of_a_failed_cross_owner_commit_reloads_all_new(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    seam = _Seam(monkeypatch)
    with store.change_set():
        store.setValue("plain.value", 2)
        store.setValue(CUSTOM, {"m": {"x": 9}})
    vis_name = owner_paths(_main(tmp_path))[VISUALIZER_OWNER].name
    seam.fail_on = ("replace", vis_name)
    assert store.sync(wait=True, timeout=5.0) is False
    store.setValue("plain.value", 3)                          # a later main-only change; the retry still owes the vis
    assert store.sync(wait=True, timeout=5.0) is False        # fails again at the same seam
    fresh = _store(tmp_path)                                  # the next start replays the record
    assert _image(fresh) == _image(store)


# ------------------------------------------------------------------------------------------ 2b pid as identity
def _stale_same_pid_record(base: Path, new_bytes: dict, old_bytes: dict) -> None:
    entries = [RecordEntry(name=o, old_sha256=None if old_bytes[o] is None else sha256_hex(old_bytes[o]),
                           new_sha256=sha256_hex(new_bytes[o]), data=new_bytes[o]) for o in OWNERS
               if new_bytes[o] is not None]
    record_path(_main(base)).write_bytes(serialize_record(build_record(os.getpid(), entries)))   # SAME pid as this process


@pytest.mark.parametrize("already_new", [(), (MAIN_OWNER,), (VISUALIZER_OWNER,), OWNERS])
def test_a_leftover_record_with_this_processes_pid_replays_at_load_and_the_next_write_leaves_disk_all_new(
    tmp_path, monkeypatch, already_new,
):
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    _seed(old_dir)
    newer = _store(new_dir)
    newer.setValue("plain.value", 2)
    newer.setValue("widgets", {"clock": {"enabled": True},
                               "spotify_visualizer": {"mode": "b", "shockwave_grid_terrain": {"h": [2]}}})
    newer.setValue(CUSTOM, {"m": {"x": 2}})
    assert newer.sync(wait=True, timeout=5.0) is True
    old_b, new_b = _bytes(old_dir), _bytes(new_dir)
    for owner in already_new:                                # a crash at C4 or C5 (or after both)
        owner_paths(_main(old_dir))[owner].write_bytes(new_b[owner])
    _stale_same_pid_record(old_dir, new_b, old_b)

    store = _store(old_dir)
    assert _image(store) == _image(newer)                      # replayed in memory
    spy = _RecordRemovalSpy(monkeypatch, store, old_dir, tmp_path)
    for change in (None, "main", "visualizer"):                # whatever the first write's owner set
        if change == "main":
            store.setValue("extra.main", 5)
        elif change == "visualizer":
            store.setValue(CUSTOM, {"m": {"x": 7}})
        assert store.sync(wait=True, timeout=5.0) is True
        assert _disk_image(old_dir, tmp_path) == _image(store)
    assert all(spy.verdicts)
    # and a first write that is ONLY a main change when only the visualizer was owed (and vice versa)
    assert not record_path(_main(old_dir)).exists() or already_new == OWNERS


def test_a_same_pid_leftover_with_one_owner_owed_then_a_write_of_the_other_owner_only_does_not_strand_it(tmp_path, monkeypatch):
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    _seed(old_dir)
    newer = _store(new_dir)
    newer.setValue("plain.value", 2)
    newer.setValue(CUSTOM, {"m": {"x": 2}})
    assert newer.sync(wait=True, timeout=5.0) is True
    old_b, new_b = _bytes(old_dir), _bytes(new_dir)
    owner_paths(_main(old_dir))[VISUALIZER_OWNER].write_bytes(new_b[VISUALIZER_OWNER])   # vis already new, main still old
    _stale_same_pid_record(old_dir, new_b, old_b)
    store = _store(old_dir)
    assert store.contains("plain.value") and store.value("plain.value") == 2
    store.setValue(CUSTOM, {"m": {"x": 11}})                  # a Visualizer-only user change; main is owed by the replay
    assert store.sync(wait=True, timeout=5.0) is True
    assert _disk_image(old_dir, tmp_path) == _image(store)
    assert json.loads(owner_paths(_main(old_dir))[MAIN_OWNER].read_text())["snapshot"]["plain"]["value"] == 2


# ----------------------------------------------------------------------------- 2c dirty owner set from real calls
def _under_marked(store: JsonSettingsStore) -> set:
    """Owners whose live serialisation differs from their file on disk although the store does not owe them."""
    with store._lock:
        data, meta = dict(store._data), dict(store._meta)
        owed = set(store._dirty_owners)
    parts = split_snapshot(_nested_snapshot(data))
    out = set()
    for owner, path in owner_paths(Path(store.fileName())).items():
        mine = serialize_owner(owner, profile=store._profile, partition=parts[owner], metadata=meta,
                               version=persistence_module.__dict__.get("SNAPSHOT_VERSION", 3))
        disk = path.read_bytes() if path.exists() else None
        if disk != mine and owner not in owed:
            out.add(owner)
    return out


def _manager(base: Path):
    app = f"Audit_{uuid.uuid4().hex}"
    manager = SettingsManager(organization="Test", application=app, storage_base_dir=base)
    assert manager.flush(timeout=5.0) is True
    return manager, determine_storage_path(app, base_dir=base)


def _widgets_visualizer_only(m):
    w = m.get_widgets_map_to_write()
    section = dict(w.get("spotify_visualizer") or {})
    section["audit_probe"] = uuid.uuid4().hex
    w["spotify_visualizer"] = section
    m.set_widgets_map(w)


def _widgets_other_only(m):
    w = m.get_widgets_map_to_write()
    clock = dict(w.get("clock") or {})
    clock["audit_probe"] = uuid.uuid4().hex
    w["clock"] = clock
    m.set_widgets_map(w)


def _widgets_both(m):
    _widgets_visualizer_only(m)
    w = m.get_widgets_map_to_write()
    clock = dict(w.get("clock") or {})
    clock["audit_probe"] = uuid.uuid4().hex
    w["clock"] = clock
    w["spotify_visualizer"] = {**w["spotify_visualizer"], "audit_probe2": 1}
    m.set_widgets_map(w)


def _set_widgets_whole(m):
    w = json.loads(json.dumps(m.get("widgets")))
    w.setdefault("spotify_visualizer", {})["audit_probe"] = uuid.uuid4().hex
    w.setdefault("clock", {})["audit_probe"] = 1
    m.set("widgets", w)


def _custom_presets(m):
    m._settings.setValue(CUSTOM, {"audit": {"v": uuid.uuid4().hex}})


def _runtime_preset_state(m):
    section = dict(m.get("widgets").get("spotify_visualizer") or {})
    section["audit_probe"] = uuid.uuid4().hex
    m.replace_visualizer_runtime_preset_state(section, m._settings.value(CUSTOM) or {})


def _metadata(m):
    m._settings.update_metadata(audit_probe=uuid.uuid4().hex)


def _replace_all(m):
    state = {k: m._settings.value(k) for k in m._settings.allKeys()}
    state["plain.audit"] = uuid.uuid4().hex
    state[CUSTOM] = {"audit": uuid.uuid4().hex}
    m._settings.replace_all(state)


def _replace_all_visualizer_only(m):
    state = {k: m._settings.value(k) for k in m._settings.allKeys()}
    state[CUSTOM] = {"audit": uuid.uuid4().hex}
    m._settings.replace_all(state)


def _reset(m):
    m.set("ui.last_tab_index", 3)
    m.flush(timeout=5.0)
    m.reset_to_defaults()


def _set_many(m):
    m.set_many({"audit.a": 1, "audit.b": 2})


def _remove_key(m):
    m._settings.setValue("audit.gone", 1)
    m.flush(timeout=5.0)
    m._settings.remove("audit.gone")


def _clear_store(m):
    m._settings.setValue(CUSTOM, {"a": 1})
    m.flush(timeout=5.0)
    m._settings.remove(CUSTOM)


def _sst_import(m):
    path = m._audit_sst
    assert m.import_from_sst(str(path), merge=False)


def _sst_import_merge(m):
    assert m.import_from_sst(str(m._audit_sst), merge=True)


CALLS = [
    ("widgets_visualizer_only", _widgets_visualizer_only), ("widgets_other_only", _widgets_other_only),
    ("widgets_both", _widgets_both), ("set_widgets_whole", _set_widgets_whole), ("custom_presets", _custom_presets),
    ("runtime_preset_state", _runtime_preset_state), ("update_metadata", _metadata), ("replace_all", _replace_all),
    ("replace_all_vis_only", _replace_all_visualizer_only), ("reset", _reset), ("set_many", _set_many),
    ("remove_key", _remove_key), ("remove_custom_root", _clear_store),
    ("sst_import_replace", _sst_import), ("sst_import_merge", _sst_import_merge),
]


@pytest.mark.parametrize(("name", "call"), CALLS, ids=[c[0] for c in CALLS])
def test_no_manager_call_changes_an_owner_without_marking_it_owed_and_the_reload_equals_the_live_image(
    tmp_path, name, call,
):
    manager, main = _manager(tmp_path / "live")
    donor, _ = _manager(tmp_path / "donor")                    # an SST made from a different profile of the same code
    donor.set("ui.last_tab_index", 5)
    w = donor.get_widgets_map_to_write()
    w["spotify_visualizer"] = {**(w.get("spotify_visualizer") or {}), "donor_probe": 1}
    donor.set_widgets_map(w)
    sst = tmp_path / "donor.sst"
    assert donor.export_to_sst(str(sst))
    manager._audit_sst = sst

    call(manager)
    assert _under_marked(manager._settings) == set(), f"{name} under-marked an owner"
    assert manager.flush(timeout=5.0) is True
    assert _disk_image(main.parent, tmp_path) == _image(manager._settings)


# --------------------------------------------------------------------------------------- 2d queued moves
def test_a_process_that_never_writes_leaves_a_refused_file_exactly_where_it_was(tmp_path):
    _seed(tmp_path)
    flush_and_close_settings_persistence(timeout=2.0)
    vis = owner_paths(_main(tmp_path))[VISUALIZER_OWNER]
    vis.write_bytes(b"{ broken")
    before = _bytes(tmp_path)
    store = _store(tmp_path)
    assert store.had_load_failure()
    assert _bytes(tmp_path) == before and not (tmp_path / "backups").exists()


def test_a_queued_move_is_dropped_when_another_process_replaced_the_refused_file_with_a_good_one(tmp_path):
    _seed(tmp_path)
    vis = owner_paths(_main(tmp_path))[VISUALIZER_OWNER]
    good = vis.read_bytes()
    vis.write_bytes(b"{ broken")
    store = _store(tmp_path)
    vis.write_bytes(good)                                       # another process repaired it after our load
    store.setValue("plain.value", 77)
    assert store.sync(wait=True, timeout=5.0) is True
    assert not list((tmp_path / "backups").glob("*")) if (tmp_path / "backups").exists() else True
    # visualizer is owed by the refusal, so this process rewrites it from its defaults-image: document the outcome
    assert vis.exists()


def test_a_queued_move_never_touches_the_older_one_file_profile(tmp_path):
    v2 = tmp_path / "settings_v2.json"
    v2.write_bytes(b"{ broken")
    before = v2.read_bytes()
    store = _store(tmp_path)
    store.setValue("plain.value", 1)
    assert store.sync(wait=True, timeout=5.0) is True
    assert v2.read_bytes() == before
    assert not (tmp_path / "backups").exists()


@pytest.mark.parametrize("owner", OWNERS)
@pytest.mark.parametrize("failure", ["directory", "write", "replace"])
def test_failed_quarantine_preserves_owner_bytes_and_retries_without_a_new_edit(tmp_path, monkeypatch, caplog,
                                                                             owner, failure):
    _seed(tmp_path)
    flush_and_close_settings_persistence(timeout=2.0)
    refused = owner_paths(_main(tmp_path))[owner]
    damaged = b"{ broken but potentially recoverable authored settings"
    refused.write_bytes(damaged)
    before = _bytes(tmp_path)
    backups = tmp_path / "backups"
    if failure == "directory":
        backups.write_bytes(b"a file prevents creating the backup directory")
    else:
        seam_name = "_write_durable_temp" if failure == "write" else "_atomic_replace_durable"
        real = getattr(persistence_module, seam_name)

        def fail_backup(first, second):
            if first.parent == backups:
                raise OSError("injected quarantine failure")
            return real(first, second)

        monkeypatch.setattr(persistence_module, seam_name, fail_backup)
    store = _store(tmp_path)
    assert store.had_load_failure()
    store.setValue("plain.value", 42)
    expected = _image(store)
    assert store.sync(wait=True, timeout=5.0) is False
    assert _bytes(tmp_path) == before, "no owner may be replaced before refused bytes are safe"
    assert not record_path(_main(tmp_path)).exists(), "no commit point precedes quarantine"
    assert "quarantine" in caplog.text.lower()
    if failure == "directory":
        backups.unlink()
    monkeypatch.undo()
    # No new edit: the failed write must retain its dirty owners and queued quarantine.
    assert store.sync(wait=True, timeout=5.0) is True
    assert _image(_store(tmp_path)) == expected
    copies = list(backups.glob(f"{refused.name}.corrupt-*"))
    assert len(copies) == 1 and copies[0].read_bytes() == damaged


@pytest.mark.parametrize("failure", ["backup", "retirement"])
def test_second_orphan_failure_keeps_recoverable_bytes_and_retries(tmp_path, monkeypatch, failure):
    _seed(tmp_path)
    flush_and_close_settings_persistence(timeout=2.0)
    paths = owner_paths(_main(tmp_path))
    paths[MAIN_OWNER].unlink()
    before = _bytes(tmp_path)
    orphans = [path for path in paths.values() if path.exists()]
    assert len(orphans) > 1
    store = _store(tmp_path)
    store.setValue("plain.value", 42)
    real = persistence_module._write_durable_temp
    seen = []

    def fail_second_backup(temp, data):
        if temp.parent == tmp_path / "backups":
            seen.append(temp)
            if len(seen) == 2:
                raise OSError("second orphan backup refused")
        return real(temp, data)

    if failure == "backup":
        monkeypatch.setattr(persistence_module, "_write_durable_temp", fail_second_backup)
    else:
        real_unlink = Path.unlink

        def fail_second_retirement(path, *args, **kwargs):
            if path == orphans[1]:
                raise OSError("second orphan retirement refused")
            return real_unlink(path, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", fail_second_retirement)
    assert store.sync(wait=True, timeout=5.0) is False
    if failure == "backup":
        assert len(seen) == 2
        assert _bytes(tmp_path) == before
    else:
        assert not orphans[0].exists() and orphans[1].read_bytes() == before[next(
            owner for owner, path in paths.items() if path == orphans[1])]
        for owner, path in paths.items():
            if path in orphans:
                assert any(copy.read_bytes() == before[owner]
                           for copy in (tmp_path / "backups").glob(f"{path.name}.orphan-*"))
        assert not _image(_store(tmp_path)), "interrupted retirement must not adopt an orphan"
    assert not record_path(_main(tmp_path)).exists()
    monkeypatch.undo()
    assert store.sync(wait=True, timeout=5.0) is True
    assert _store(tmp_path).value("plain.value") == 42
    for owner, path in paths.items():
        if path in orphans:
            assert not path.exists(), "unadopted orphan must not become part of the new profile"
            assert any(copy.read_bytes() == before[owner]
                       for copy in (tmp_path / "backups").glob(f"{path.name}.orphan-*"))


def test_a_refused_main_is_never_moved_away_before_its_replacement_is_durable(tmp_path, monkeypatch):
    """A crash between the quarantine move of a refused main and its replace must not orphan the intact Visualizer."""
    seeded_section = _seed(tmp_path).value("widgets")["spotify_visualizer"]
    flush_and_close_settings_persistence(timeout=2.0)
    paths = owner_paths(_main(tmp_path))
    vis_before = paths[VISUALIZER_OWNER].read_bytes()
    paths[MAIN_OWNER].write_bytes(b"{ broken")
    store = _store(tmp_path)
    seam = _Seam(monkeypatch)
    store.setValue("plain.value", 5)
    seam.fail_on = ("replace", paths[MAIN_OWNER].name)         # the crash after the move, at main's replace
    assert store.sync(wait=True, timeout=5.0) is False
    reloaded = _store(tmp_path)                                 # the next start
    assert paths[VISUALIZER_OWNER].read_bytes() == vis_before
    assert reloaded.value("widgets")["spotify_visualizer"] == seeded_section, "the Visualizer owner was orphaned"


# ----------------------------------------------------------------------------- 2e/2f the older one-file profile
def _v2_bytes(base: Path, snapshot: dict) -> bytes:
    data = json.dumps({"version": 2, "profile": PROFILE, "snapshot": snapshot, "metadata": {}}, indent=2).encode()
    (base / "settings_v2.json").write_bytes(data)
    return data


def test_a_version_2_main_beside_a_store_named_settings_v2_is_the_only_way_to_modify_that_file(tmp_path):
    """Names the one path where 'main below version 3 is migrated in place' touches a settings_v2.json."""
    path = (tmp_path / "settings_v2.json").resolve()
    original = _v2_bytes(tmp_path, {"plain": {"value": 1}})
    store = JsonSettingsStore(storage_path=path, profile=PROFILE)
    assert store.value("plain.value") == 1
    assert store.sync(wait=True, timeout=5.0) is True
    modified = path.read_bytes() != original
    # product code only builds settings_v3.json (determine_storage_path); this records what a settings_v2 path would do
    assert modified is True


def test_v3_wins_over_a_different_v2_and_the_v2_stays_byte_identical(tmp_path):
    seeded = _seed(tmp_path)
    v2 = _v2_bytes(tmp_path, {"plain": {"value": 999}, CUSTOM: {"zzz": 1}})
    flush_and_close_settings_persistence(timeout=2.0)
    store = _store(tmp_path)
    assert _image(store) == _image(seeded)
    store.setValue("plain.value", 3)
    assert store.sync(wait=True, timeout=5.0) is True
    assert (tmp_path / "settings_v2.json").read_bytes() == v2


@pytest.mark.parametrize("damage", [b"", b"{", b'{"version": 2, "snapshot": [1]}', b"\xff\xfe\x00bad", b'{"version": 2'])
def test_an_unreadable_or_half_written_v2_never_changes_and_the_profile_starts_clean(tmp_path, damage):
    (tmp_path / "settings_v2.json").write_bytes(damage)
    store = _store(tmp_path)
    store.setValue("plain.value", 1)
    assert store.sync(wait=True, timeout=5.0) is True
    assert (tmp_path / "settings_v2.json").read_bytes() == damage
    assert not (tmp_path / "backups").exists()
    assert _image(_store(tmp_path))["plain.value"] == 1


def test_a_v2_with_a_non_dict_or_hostile_shape_does_not_crash_the_load(tmp_path):
    (tmp_path / "settings_v2.json").write_bytes(b'{"version": 2, "profile": "x", "snapshot": {"widgets": 5, "visualizer_custom_presets": [1]}}')
    store = _store(tmp_path)
    store.setValue("plain.value", 1)
    assert store.sync(wait=True, timeout=5.0) is True
    assert _image(_store(tmp_path)) == _image(store)


def test_a_v2_whose_profile_differs_is_refused_and_left_untouched(tmp_path):
    """Slice 4b closed the note this test first recorded: another profile's one-file profile is never adopted."""
    _v2_bytes(tmp_path, {"plain": {"value": 1}})
    data = json.loads((tmp_path / "settings_v2.json").read_text())
    data["profile"] = "SomeoneElse"
    (tmp_path / "settings_v2.json").write_text(json.dumps(data))
    before = (tmp_path / "settings_v2.json").read_bytes()
    store = _store(tmp_path)
    assert store.value("plain.value") is None and store.had_load_failure()
    assert (tmp_path / "settings_v2.json").read_bytes() == before


def test_another_profiles_older_main_refuses_main_only_and_keeps_this_profiles_visualizer_file(tmp_path):
    """Slice 4 audit, R1: an older-format main of another profile at the v3 path was refused together with this
    profile's intact Visualizer file (queued as an orphan). Only the file that was not adopted is refused."""
    from core.settings.owner_files import load_profile_files
    paths = owner_paths(tmp_path / "settings_v3.json")
    paths[MAIN_OWNER].write_bytes(serialize_owner(MAIN_OWNER, profile="SomeoneElse", partition={"plain": {"value": 1}},
                                                  version=2))
    kept = serialize_owner(VISUALIZER_OWNER, profile=PROFILE, partition={CUSTOM: {"mine": {"value": 7}}})
    paths[VISUALIZER_OWNER].write_bytes(kept)
    loaded = load_profile_files(paths[MAIN_OWNER], PROFILE)
    assert loaded.failures == {MAIN_OWNER: "profile_mismatch"}
    assert [move.path for move in loaded.moves] == [paths[MAIN_OWNER]]
    assert loaded.dirty_owners == {MAIN_OWNER}
    assert loaded.snapshot == {CUSTOM: {"mine": {"value": 7}}}
    assert paths[VISUALIZER_OWNER].read_bytes() == kept
