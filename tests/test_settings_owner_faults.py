"""Settings persistence slice 4a, stage 4: the contract's fault tests, read back through a fresh store.

A "crash" is an exception raised at the real seam of the protocol (``_atomic_replace_durable``, the temp write or the
owner serialise) on the writer thread. What the disk then holds is read by a NEW store on the same path (the loader of
the next start), never by the store that crashed. Real stores, the real ordered writer and real managers on temporary
bases (never an operator profile). Expectations come from the store's own image and ``owner_of``; no preset, default or
wording is pinned.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import uuid
from pathlib import Path

import pytest

import core.settings.persistence as persistence_module
from core.settings import SettingsManager
from core.settings.change_set import MAIN_OWNER, TERRAIN_OWNER, VISUALIZER_OWNER
from core.settings.json_store import JsonSettingsStore
from core.settings.owner_files import (
    OWNERS,
    RecordEntry,
    build_record,
    owner_paths,
    record_path,
    serialize_record,
    sha256_hex,
)
from core.settings.persistence import flush_and_close_settings_persistence, get_settings_persistence
from core.settings.stored_values import thaw
from core.settings.render_backend import (
    RENDER_BACKEND_KEY,
    RENDER_BACKENDS,
    read_render_backend_setting,
    render_backend_default,
)

CUSTOM = "visualizer_custom_presets"
PROFILE = "OwnerFaults"


@pytest.fixture(autouse=True)
def _clean_process_persistence():
    flush_and_close_settings_persistence(timeout=2.0)
    yield
    flush_and_close_settings_persistence(timeout=2.0)


# --------------------------------------------------------------------------------------------------------- helpers
def _main(base: Path) -> Path:
    return (base / "settings_v3.json").resolve()


def _store(base: Path) -> JsonSettingsStore:
    return JsonSettingsStore(storage_path=_main(base), profile=PROFILE)


def _paths(base: Path) -> dict[str, Path]:
    return owner_paths(_main(base))


def _record(base: Path) -> Path:
    return record_path(_main(base))


def _bytes(base: Path) -> dict[str, bytes | None]:
    return {owner: (path.read_bytes() if path.exists() else None) for owner, path in _paths(base).items()}


def _image(store: JsonSettingsStore) -> dict:
    return {key: store.value(key) for key in sorted(store.allKeys())}


def _temps(base: Path) -> list[Path]:
    return sorted(base.glob(".*.tmp"))


def _seed(base: Path) -> JsonSettingsStore:
    """Every owner file on disk (one main key, one Visualizer section child, one Custom-cache entry, one carved leaf)."""
    store = _store(base)
    store.setValue("plain.value", 1)
    store.setValue("widgets", {"clock": {"enabled": True},
                               "spotify_visualizer": {"mode": "a", "shockwave_grid_terrain": {"h": [1]}}})
    store.setValue(CUSTOM, {"m": {"x": 1}})
    assert store.sync(wait=True, timeout=5.0) is True
    return store


def _change_both(store: JsonSettingsStore) -> None:
    with store.change_set():                                       # one revision across both owners
        store.setValue("plain.value", 2)
        store.setValue(CUSTOM, {"m": {"x": 3}})


class _Crash:
    """Raises at one named step of the protocol on one named file, whichever thread runs it."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.armed: tuple[str, Path | None] | None = None
        real_replace = persistence_module._atomic_replace_durable
        real_temp = persistence_module._write_durable_temp
        real_serialize = persistence_module.serialize_owner

        def replace(temp: Path, target: Path) -> None:
            self._maybe("replace", target)
            real_replace(temp, target)

        def temp_write(temp: Path, data: bytes) -> None:
            self._maybe("temp", temp.with_name(temp.name[1:].rsplit(f".{os.getpid()}.tmp", 1)[0]))
            real_temp(temp, data)

        def serialize(owner, *args, **kwargs):
            self._maybe("serialize", owner)                       # the owner whose payload is being serialised
            return real_serialize(owner, *args, **kwargs)

        monkeypatch.setattr(persistence_module, "_atomic_replace_durable", replace)
        monkeypatch.setattr(persistence_module, "_write_durable_temp", temp_write)
        monkeypatch.setattr(persistence_module, "serialize_owner", serialize)

    def arm(self, kind: str, target: Path | str) -> None:
        self.armed = (kind, target)

    def disarm(self) -> None:
        self.armed = None

    def _maybe(self, kind: str, target: Path | str) -> None:
        if self.armed is not None and self.armed[0] == kind and self.armed[1] == target:
            raise OSError(f"injected failure at {kind} of {getattr(target, 'name', target)}")


# ------------------------------------------------------------------------------- cross-owner crash, read by a reload
# step label, seam kind, which file (or owner, for the serialise), what a fresh store must show
CROSS_CRASHES = [
    ("C1", "serialize", VISUALIZER_OWNER, "old"),              # the second owner's payload fails to serialise
    ("C2", "temp", "record", "old"),
    ("C3", "replace", "record", "old"),
    ("C4-temp", "temp", MAIN_OWNER, "new"),
    ("C4", "replace", MAIN_OWNER, "new"),
    ("C5-temp", "temp", VISUALIZER_OWNER, "new"),
    ("C5", "replace", VISUALIZER_OWNER, "new"),
]


@pytest.mark.parametrize(("step", "kind", "which", "shows"), CROSS_CRASHES, ids=[row[0] for row in CROSS_CRASHES])
def test_a_cross_owner_crash_reloads_as_all_old_before_the_record_and_all_new_from_it(
    tmp_path, monkeypatch, step, kind, which, shows,
):
    store = _seed(tmp_path)
    old_image, old_bytes = _image(store), _bytes(tmp_path)
    crash = _Crash(monkeypatch)
    _change_both(store)
    new_image = _image(store)
    assert new_image != old_image

    if kind == "serialize":
        target = which
    else:
        target = _record(tmp_path) if which == "record" else _paths(tmp_path)[which]
    crash.arm(kind, target)
    assert store.sync(wait=True, timeout=5.0) is False              # the failure is visible to the caller

    mid = _bytes(tmp_path)                                          # what the crashed process left on disk
    if step in {"C1", "C2", "C3"}:
        assert mid == old_bytes and not _record(tmp_path).exists()  # nothing was committed: all-old on disk
    else:
        assert _record(tmp_path).exists()                           # the commit point was passed
    if step in {"C4", "C4-temp"}:
        assert mid == old_bytes                                     # both files still old, record durable
    if step in {"C5", "C5-temp"}:
        assert mid[MAIN_OWNER] != old_bytes[MAIN_OWNER] and mid[VISUALIZER_OWNER] == old_bytes[VISUALIZER_OWNER]

    reloaded = _store(tmp_path)                                     # the next start
    assert _image(reloaded) == (old_image if shows == "old" else new_image)
    assert reloaded.persistence_snapshot()["dirty"] is (shows == "new")   # a replayed owner is owed its file
    if shows == "old":
        assert _bytes(tmp_path) == old_bytes                        # the reload wrote nothing
    crash.disarm()
    assert reloaded.sync(wait=True, timeout=5.0) is True
    assert not _record(tmp_path).exists()
    assert _image(_store(tmp_path)) == _image(reloaded)


def test_a_lost_record_delete_reloads_as_all_new_and_nothing_owed(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    old_bytes = _bytes(tmp_path)
    record = _record(tmp_path)
    real_unlink = Path.unlink

    def unlink(self, *args, **kwargs):
        if self == record:
            raise PermissionError("injected: record is locked")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)
    _change_both(store)
    assert store.sync(wait=True, timeout=5.0) is True              # C6 is best effort
    monkeypatch.undo()
    assert record.exists()

    reloaded = _store(tmp_path)
    assert _image(reloaded) == _image(store)
    assert reloaded.persistence_snapshot()["dirty"] is False       # both digests already are new: replay keeps them
    assert all(_bytes(tmp_path)[owner] != old_bytes[owner] for owner in (MAIN_OWNER, VISUALIZER_OWNER))
    reloaded.setValue("plain.value", 9)
    assert reloaded.sync(wait=True, timeout=5.0) is True
    assert not record.exists()                                     # the next write removed the leftover record


@pytest.mark.parametrize(("kind", "step"), [("temp", "S2"), ("replace", "S3")])
@pytest.mark.parametrize("changed", OWNERS)
def test_a_single_owner_crash_reloads_old_and_leaves_the_other_owner_byte_identical(tmp_path, monkeypatch, kind, step, changed):
    store = _seed(tmp_path)
    old_image, old_bytes = _image(store), _bytes(tmp_path)
    crash = _Crash(monkeypatch)
    if changed == MAIN_OWNER:
        store.setValue("plain.value", 2)
    elif changed == VISUALIZER_OWNER:
        store.setValue(CUSTOM, {"m": {"x": 3}})
    else:
        widgets = thaw(store.value("widgets"))
        widgets["spotify_visualizer"]["shockwave_grid_terrain"] = {"h": [3]}
        store.setValue("widgets", widgets)                         # only the carved leaf changes
    crash.arm(kind, _paths(tmp_path)[changed])
    assert store.sync(wait=True, timeout=5.0) is False
    assert _bytes(tmp_path) == old_bytes and not _record(tmp_path).exists()
    reloaded = _store(tmp_path)
    assert _image(reloaded) == old_image and reloaded.persistence_snapshot()["dirty"] is False
    crash.disarm()
    assert store.sync(wait=True, timeout=5.0) is True              # the crashed store retries the same owner
    after = _bytes(tmp_path)
    assert after[changed] != old_bytes[changed]
    assert all(after[other] == old_bytes[other] for other in OWNERS if other != changed)


def test_a_single_owner_write_that_completed_reloads_new_with_the_other_owner_byte_identical(tmp_path):
    store = _seed(tmp_path)
    old_bytes = _bytes(tmp_path)
    store.setValue("plain.value", 2)
    assert store.sync(wait=True, timeout=5.0) is True              # S3 done
    reloaded = _store(tmp_path)
    assert _image(reloaded) == _image(store) and reloaded.persistence_snapshot()["dirty"] is False
    assert _bytes(tmp_path)[VISUALIZER_OWNER] == old_bytes[VISUALIZER_OWNER]


def test_a_stray_temp_file_of_a_crashed_write_is_ignored_by_the_load_and_replaced_by_the_next_write(tmp_path):
    store = _seed(tmp_path)
    paths = _paths(tmp_path)
    strays = [paths[MAIN_OWNER].with_name(f".{paths[MAIN_OWNER].name}.{os.getpid()}.tmp"),
              _record(tmp_path).with_name(f".{_record(tmp_path).name}.{os.getpid()}.tmp")]
    for stray in strays:
        stray.write_bytes(b'{"half": ')                            # a temp whose write never finished
    reloaded = _store(tmp_path)
    assert _image(reloaded) == _image(store) and reloaded.persistence_snapshot()["dirty"] is False
    _change_both(reloaded)
    assert reloaded.sync(wait=True, timeout=5.0) is True
    assert _image(_store(tmp_path)) == _image(reloaded)
    assert not _record(tmp_path).exists()


# --------------------------------------------------------------------------------------- failed flush is visible
@pytest.mark.parametrize(("kind", "which"), [("temp", "record"), ("replace", MAIN_OWNER), ("replace", VISUALIZER_OWNER)])
def test_a_failed_flush_is_reported_logged_keeps_the_owner_set_and_the_retry_is_all_new(
    tmp_path, monkeypatch, caplog, kind, which,
):
    store = _seed(tmp_path)
    crash = _Crash(monkeypatch)
    _change_both(store)
    crash.arm(kind, _record(tmp_path) if which == "record" else _paths(tmp_path)[which])
    with caplog.at_level(logging.WARNING):
        assert store.sync(wait=True, timeout=5.0) is False
    state = store.persistence_snapshot()
    assert state["dirty"] is True and state["last_ticket_success"] is False and "injected failure" in str(state["last_error"])
    assert "[SETTINGS_PERSIST] Write failed" in caplog.text

    seen: list[object] = []
    real = persistence_module._write_snapshot
    monkeypatch.setattr(persistence_module, "_write_snapshot", lambda request: (seen.append(request.owners), real(request)))
    crash.disarm()
    assert store.sync(wait=True, timeout=5.0) is True
    assert seen == [frozenset({MAIN_OWNER, VISUALIZER_OWNER})]      # the retry carries the retained owner set, as one commit
    assert _image(_store(tmp_path)) == _image(store)
    assert not _record(tmp_path).exists() and not _temps(tmp_path)


def test_a_second_sync_at_the_same_revision_adds_no_write_and_a_failed_one_is_resubmitted(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    metrics = get_settings_persistence().metrics_snapshot
    crash = _Crash(monkeypatch)
    started = metrics()["writes_started"]
    store.setValue("plain.value", 2)
    assert store.sync(wait=True, timeout=5.0) is True
    assert store.sync(wait=True, timeout=5.0) is True              # nothing changed since: the same ticket, no write
    assert metrics()["writes_started"] == started + 1

    store.setValue("plain.value", 3)
    crash.arm("replace", _paths(tmp_path)[MAIN_OWNER])
    assert store.sync(wait=True, timeout=5.0) is False
    assert store.sync(wait=True, timeout=5.0) is False             # same revision, previous ticket failed: submitted again
    assert metrics()["writes_started"] == started + 3
    crash.disarm()
    assert store.sync(wait=True, timeout=5.0) is True


def test_a_sync_while_the_same_revision_is_in_flight_reuses_that_ticket_and_submits_nothing_new(tmp_path, monkeypatch):
    import threading

    store = _seed(tmp_path)
    metrics = get_settings_persistence().metrics_snapshot
    entered, release = threading.Event(), threading.Event()
    real = persistence_module._write_snapshot

    def gated(request) -> None:
        entered.set()
        assert release.wait(timeout=10.0)
        real(request)

    monkeypatch.setattr(persistence_module, "_write_snapshot", gated)
    enqueued = metrics()["enqueued"]
    store.setValue("plain.value", 2)
    assert store.sync() is True                                    # admitted; the writer is now blocked inside it
    assert entered.wait(timeout=5.0)
    first_ticket = store.persistence_snapshot()["last_ticket_revision"]
    assert store.sync() is True and store.sync() is True           # same revision, ticket neither done nor failed
    assert store.persistence_snapshot()["last_ticket_revision"] == first_ticket
    assert metrics()["enqueued"] == enqueued + 1                   # nothing else was admitted
    release.set()
    assert store.sync(wait=True, timeout=5.0) is True
    assert metrics()["enqueued"] == enqueued + 1
    assert _image(_store(tmp_path)) == _image(store)


# ------------------------------------------------------------------------------------------ foreign record at C0
def _foreign_record(base: Path, new: dict, old: dict) -> None:
    entries = [RecordEntry(name=owner, old_sha256=None if old[owner] is None else sha256_hex(old[owner]),
                           new_sha256=sha256_hex(new[owner]), data=new[owner]) for owner in OWNERS]
    _record(base).write_bytes(serialize_record(build_record(os.getpid() + 1, entries)))


def test_c0_over_files_that_already_are_new_removes_the_record_and_touches_neither_file(tmp_path):
    store = _seed(tmp_path)
    new = _bytes(tmp_path)
    _foreign_record(tmp_path, new, {owner: b"old" for owner in OWNERS})   # another process finished C5 and died before C6
    store.setValue("plain.value", 2)
    assert store.sync(wait=True, timeout=5.0) is True
    assert not _record(tmp_path).exists()
    assert _bytes(tmp_path)[VISUALIZER_OWNER] == new[VISUALIZER_OWNER]     # the untouched owner stayed byte-identical


# --------------------------------------------------------------------------------- forward migration interrupted
def _one_file_profile(base: Path) -> bytes:
    base.mkdir(parents=True, exist_ok=True)
    snapshot = {"plain": {"value": 1},
                "widgets": {"clock": {"enabled": True},
                            "spotify_visualizer": {"mode": "a", "shockwave_grid_terrain": {"h": [1]}}},
                CUSTOM: {"m": {"x": 1}}}
    data = json.dumps({"version": 2, "profile": PROFILE, "snapshot": snapshot, "metadata": {"m": 1}}, indent=2).encode()
    (base / "settings_v2.json").write_bytes(data)
    return data


def _migrated_reference(tmp_path: Path) -> tuple[dict, dict]:
    base = tmp_path / "reference"
    _one_file_profile(base)
    store = _store(base)
    assert store.sync(wait=True, timeout=5.0) is True
    return _bytes(base), _image(store)


@pytest.mark.parametrize(("step", "kind", "which", "committed", "owner_files_exist"), [
    ("C2", "temp", "record", False, False),
    ("before-C3", "replace", "record", False, False),
    ("after-C3", "replace", MAIN_OWNER, True, False),
    ("after-C4", "replace", VISUALIZER_OWNER, True, True),
    ("after-C5", "replace", TERRAIN_OWNER, True, True),         # the third owner's file is the last replace
])
def test_a_migration_interrupted_before_or_after_the_record_ends_in_the_same_layout_and_never_touches_the_older_file(
    tmp_path, monkeypatch, step, kind, which, committed, owner_files_exist,
):
    reference_bytes, reference_image = _migrated_reference(tmp_path)
    base = tmp_path / "crashed"
    source = _one_file_profile(base)
    store = _store(base)
    crash = _Crash(monkeypatch)
    crash.arm(kind, _record(base) if which == "record" else _paths(base)[which])
    assert store.sync(wait=True, timeout=5.0) is False
    assert (base / "settings_v2.json").read_bytes() == source
    assert _record(base).exists() is committed
    assert _paths(base)[MAIN_OWNER].exists() is owner_files_exist

    reloaded = _store(base)                                         # the next start: replay, or migrate again
    assert _image(reloaded) == reference_image
    assert reloaded.persistence_snapshot()["dirty"] is True        # either way the v3 set is still owed
    crash.disarm()
    assert reloaded.sync(wait=True, timeout=5.0) is True
    assert _bytes(base) == reference_bytes                          # the final layout is identical in every case
    assert not _record(base).exists() and not _temps(base)
    assert (base / "settings_v2.json").read_bytes() == source       # never modified
    assert not (base / "backups").exists()                          # no pre-split copy, nothing moved


# ------------------------------------------------------------------------------------------------ profile isolation
def test_a_crash_in_one_profile_leaves_the_other_profiles_files_and_record_untouched(tmp_path, monkeypatch):
    first, second = tmp_path / "Screensaver", tmp_path / "Dashboard"
    store_a, store_b = _seed(first), _seed(second)
    b_before = _bytes(second)
    crash = _Crash(monkeypatch)

    _change_both(store_a)
    crash.arm("replace", _paths(first)[VISUALIZER_OWNER])          # profile A dies between C4 and C5
    assert store_a.sync(wait=True, timeout=5.0) is False
    assert _record(first).exists()
    a_record = _record(first).read_bytes()
    assert _bytes(second) == b_before and not _record(second).exists()

    _change_both(store_b)                                           # profile B commits across both owners meanwhile
    assert store_b.sync(wait=True, timeout=5.0) is True
    assert _record(first).read_bytes() == a_record                  # B's C0 never looked at A's record
    assert _image(_store(second)) == _image(store_b) and not _record(second).exists()
    assert _image(_store(first)) == _image(store_a)                 # A replays its own commit, not B's


# -------------------------------------------------------------------------------------------------------------- R1
def test_r1_the_render_backend_read_replays_a_record_over_old_files(tmp_path):
    chosen = next(backend for backend in RENDER_BACKENDS if backend != render_backend_default())
    old_base, new_base = tmp_path / "old", tmp_path / "new"
    old = SettingsManager(organization="Test", application="Screensaver", storage_base_dir=old_base)
    assert old.get(RENDER_BACKEND_KEY) == render_backend_default()
    assert old.flush(timeout=5.0) is True
    newer = SettingsManager(organization="Test", application="Screensaver", storage_base_dir=new_base)
    newer.set(RENDER_BACKEND_KEY, chosen)
    assert newer.flush(timeout=5.0) is True

    crashed = tmp_path / "crashed"                                   # files old, the commit that chose the backend recorded
    shutil.copytree(old_base, crashed)
    main = old.get_storage_path().relative_to(old_base)
    crashed_main = (crashed / main).resolve()
    new_paths, crashed_paths = owner_paths(newer.get_storage_path()), owner_paths(crashed_main)
    new = {owner: path.read_bytes() for owner, path in new_paths.items()}
    old_files = {owner: (path.read_bytes() if path.exists() else None) for owner, path in crashed_paths.items()}
    entries = [RecordEntry(name=owner, old_sha256=None if old_files[owner] is None else sha256_hex(old_files[owner]),
                           new_sha256=sha256_hex(new[owner]), data=new[owner]) for owner in OWNERS]
    record_path(crashed_main).write_bytes(serialize_record(build_record(os.getpid() + 1, entries)))
    assert old_files[MAIN_OWNER] != new[MAIN_OWNER]

    assert read_render_backend_setting(storage_base_dir=crashed) == chosen      # the replayed value, not the old file's
    assert {owner: (path.read_bytes() if path.exists() else None) for owner, path in crashed_paths.items()} == old_files
