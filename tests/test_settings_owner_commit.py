"""Settings persistence slice 4a: the owner-file commit protocol and its faults.

Real ``JsonSettingsStore`` instances and the real ordered writer on temporary bases (never an operator profile). A
"crash" is an exception raised at the real seam of the protocol (``_atomic_replace_durable`` or the temp write) on the
writer thread; the result is then read from the files, or loaded by a fresh store on the same path. Expectations are
derived from the store and ``owner_of``; no preset, default or wording is pinned.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

import core.settings.persistence as persistence_module
from core.settings.change_set import MAIN_OWNER, VISUALIZER_OWNER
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
from core.settings.persistence import (
    OrderedSettingsPersistence,
    flush_and_close_settings_persistence,
    get_settings_persistence,
)

CUSTOM = "visualizer_custom_presets"


@pytest.fixture(autouse=True)
def _clean_process_persistence():
    flush_and_close_settings_persistence(timeout=2.0)
    yield
    flush_and_close_settings_persistence(timeout=2.0)


def _store(base: Path, profile: str = "OwnerCommit", name: str = "settings.json") -> JsonSettingsStore:
    return JsonSettingsStore(storage_path=(base / name).resolve(), profile=profile)


def _paths(store: JsonSettingsStore) -> dict[str, Path]:
    return owner_paths(Path(store.fileName()))


def _bytes(store: JsonSettingsStore) -> dict[str, bytes | None]:
    return {owner: (path.read_bytes() if path.exists() else None) for owner, path in _paths(store).items()}


def _record(store: JsonSettingsStore) -> Path:
    return record_path(Path(store.fileName()))


def _seed(store: JsonSettingsStore) -> None:
    """Both owner files on disk: one main key, one Visualizer section child, one Custom-cache entry."""
    store.setValue("plain.value", 1)
    store.setValue("widgets", {"clock": {"enabled": True},
                               "spotify_visualizer": {"mode": "a", "shockwave_grid_terrain": {"h": [1]}}})
    store.setValue(CUSTOM, {"m": {"x": 1}})
    assert store.sync(wait=True, timeout=5.0) is True


def _set_main(store, value) -> None:
    store.setValue("plain.value", value)


def _set_visualizer(store, value) -> None:
    store.setValue(CUSTOM, {"m": {"x": value}})


class _Seam:
    """Raises at the n-th call of one named step of the protocol, on whatever thread runs it."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls: list[tuple[str, str]] = []
        self.fail_on: tuple[str, str] | None = None
        real_replace = persistence_module._atomic_replace_durable
        real_temp = persistence_module._write_durable_temp

        def replace(temp: Path, target: Path) -> None:
            self.calls.append(("replace", target.name))
            self._maybe_raise("replace", target.name)
            real_replace(temp, target)

        def temp_write(temp: Path, data: bytes) -> None:
            target = temp.name[1:].rsplit(f".{os.getpid()}.tmp", 1)[0]
            self.calls.append(("temp", target))
            self._maybe_raise("temp", target)
            real_temp(temp, data)

        monkeypatch.setattr(persistence_module, "_atomic_replace_durable", replace)
        monkeypatch.setattr(persistence_module, "_write_durable_temp", temp_write)

    def arm(self, kind: str, target: str) -> None:
        self.fail_on = (kind, target)

    def disarm(self) -> None:
        self.fail_on = None

    def _maybe_raise(self, kind: str, target: str) -> None:
        if self.fail_on == (kind, target):
            raise OSError(f"injected failure at {kind} of {target}")


# ----------------------------------------------------------------------------------------- dirty owners and bytes
def test_a_single_owner_change_writes_one_owner_and_leaves_the_other_byte_identical(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    before = _bytes(store)

    _set_main(store, 2)
    assert store.sync(wait=True, timeout=5.0) is True
    after = _bytes(store)
    assert after[MAIN_OWNER] != before[MAIN_OWNER]
    assert after[VISUALIZER_OWNER] == before[VISUALIZER_OWNER]

    _set_visualizer(store, 9)
    assert store.sync(wait=True, timeout=5.0) is True
    final = _bytes(store)
    assert final[VISUALIZER_OWNER] != after[VISUALIZER_OWNER]
    assert final[MAIN_OWNER] == after[MAIN_OWNER]
    assert not _record(store).exists()


def test_requests_name_exactly_the_owners_that_changed_and_an_unchanged_write_makes_none(tmp_path, monkeypatch):
    store = _store(tmp_path)
    _seed(store)
    seen: list[object] = []
    real = persistence_module._write_snapshot
    monkeypatch.setattr(persistence_module, "_write_snapshot",
                        lambda request: (seen.append(request.owners), real(request)))
    metrics = get_settings_persistence().metrics_snapshot

    started = metrics()["writes_started"]
    _set_main(store, 1)                      # strictly equal to the stored value: nothing changes, nothing is written
    assert store.sync(wait=True, timeout=5.0) is True
    assert metrics()["writes_started"] == started and seen == []

    _set_main(store, 3)
    assert store.sync(wait=True, timeout=5.0) is True
    _set_visualizer(store, 4)
    assert store.sync(wait=True, timeout=5.0) is True
    with store.change_set():
        _set_main(store, 5)
        _set_visualizer(store, 6)
    assert store.sync(wait=True, timeout=5.0) is True
    assert seen == [frozenset({MAIN_OWNER}), frozenset({VISUALIZER_OWNER}), frozenset({MAIN_OWNER, VISUALIZER_OWNER})]


def test_one_change_set_across_both_owners_is_one_write_and_one_commit(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    metrics = get_settings_persistence().metrics_snapshot
    started, revision = metrics()["writes_started"], store.state_revision
    before = _bytes(store)

    with store.change_set():
        _set_main(store, 7)
        _set_visualizer(store, 8)
    assert store.state_revision == revision + 1
    assert store.sync(wait=True, timeout=5.0) is True

    after = _bytes(store)
    assert metrics()["writes_started"] == started + 1
    assert after[MAIN_OWNER] != before[MAIN_OWNER] and after[VISUALIZER_OWNER] != before[VISUALIZER_OWNER]
    assert not _record(store).exists()                     # C6 ran: the record is gone after a finished commit


# ----------------------------------------------------------------------------------------------- crash at each step
SINGLE_STEPS = [("temp", "settings.json"), ("replace", "settings.json")]
CROSS_STEPS = [
    ("temp", "settings.commit.json"),          # C2
    ("replace", "settings.commit.json"),       # C3
    ("replace", "settings.json"),              # C4 (first owner)
    ("replace", "settings.visualizer.json"),   # C5 (second owner)
]


@pytest.mark.parametrize(("kind", "target"), SINGLE_STEPS)
def test_a_single_owner_write_that_fails_changes_no_file_stays_dirty_and_retries(tmp_path, monkeypatch, kind, target):
    store = _store(tmp_path)
    _seed(store)
    before = _bytes(store)
    seam = _Seam(monkeypatch)

    _set_main(store, 2)
    seam.arm(kind, target)
    assert store.sync(wait=True, timeout=5.0) is False
    snapshot = store.persistence_snapshot()
    assert snapshot["dirty"] is True and "injected failure" in str(snapshot["last_error"])
    assert _bytes(store) == before and not _record(store).exists()
    assert not list(tmp_path.glob("*.tmp"))                # the failed write removed its temp file

    seam.disarm()
    assert store.sync(wait=True, timeout=5.0) is True
    retried = _bytes(store)
    assert retried[MAIN_OWNER] != before[MAIN_OWNER] and retried[VISUALIZER_OWNER] == before[VISUALIZER_OWNER]


@pytest.mark.parametrize(("kind", "target"), CROSS_STEPS)
def test_a_cross_owner_write_that_fails_is_visible_keeps_its_owners_and_the_retry_finishes_it(
    tmp_path, monkeypatch, kind, target,
):
    store = _store(tmp_path)
    _seed(store)
    before = _bytes(store)
    seam = _Seam(monkeypatch)

    with store.change_set():
        _set_main(store, 2)
        _set_visualizer(store, 3)
    seam.arm(kind, target)
    assert store.sync(wait=True, timeout=5.0) is False
    assert store.persistence_snapshot()["dirty"] is True
    assert "injected failure" in str(store.persistence_snapshot()["last_error"])

    mid = _bytes(store)
    committed = kind == "replace" and target != "settings.commit.json"          # C3 happened: the record is durable
    assert _record(store).exists() is committed
    if not committed:
        assert mid == before                                    # before C3 no owner file moved: all-old
    elif target == "settings.json":
        assert mid == before                                    # C4 failed: files still old, record durable
    else:
        assert mid[MAIN_OWNER] != before[MAIN_OWNER] and mid[VISUALIZER_OWNER] == before[VISUALIZER_OWNER]  # C5 failed

    seam.disarm()
    assert store.sync(wait=True, timeout=5.0) is True           # the retained owner set is rewritten as one commit
    final = _bytes(store)
    assert final[MAIN_OWNER] != before[MAIN_OWNER] and final[VISUALIZER_OWNER] != before[VISUALIZER_OWNER]
    assert not _record(store).exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_a_lost_record_delete_after_both_files_are_new_is_not_a_failed_write(tmp_path, monkeypatch):
    store = _store(tmp_path)
    _seed(store)
    before = _bytes(store)
    record = _record(store)
    real_unlink = Path.unlink

    def unlink(self, *args, **kwargs):
        if self == record:
            raise PermissionError("injected: record is locked")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)
    with store.change_set():
        _set_main(store, 2)
        _set_visualizer(store, 3)
    assert store.sync(wait=True, timeout=5.0) is True            # C5 completed the commit; C6 is best effort
    assert record.exists()
    assert all(_bytes(store)[owner] != before[owner] for owner in (MAIN_OWNER, VISUALIZER_OWNER))


# ------------------------------------------------------------------------------------------------ C0, foreign record
def _foreign_record(store: JsonSettingsStore, new: dict[str, bytes], old: dict[str, bytes | None]) -> None:
    entries = [RecordEntry(name=owner, old_sha256=None if old[owner] is None else sha256_hex(old[owner]),
                           new_sha256=sha256_hex(new[owner]), data=new[owner]) for owner in new]
    _record(store).write_bytes(serialize_record(build_record(os.getpid() + 1, entries)))


def test_c0_finishes_a_foreign_record_before_a_single_owner_commit(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    old = _bytes(store)
    new = {MAIN_OWNER: b'{"version": 3, "profile": "OwnerCommit", "snapshot": {"foreign": 1}, "metadata": {}}',
           VISUALIZER_OWNER: b'{"owner": "visualizer", "version": 3, "profile": "OwnerCommit", "snapshot": {"foreign": 2}}'}
    _foreign_record(store, new, old)                 # another process crashed after C3: files old, record durable

    _set_main(store, 99)                             # this process now commits ONE owner (main)
    assert store.sync(wait=True, timeout=5.0) is True

    after = _bytes(store)
    assert after[VISUALIZER_OWNER] == new[VISUALIZER_OWNER]       # the foreign pair was finished first, not stranded
    assert after[MAIN_OWNER] != new[MAIN_OWNER] and b'"foreign"' not in after[MAIN_OWNER]  # then our commit replaced main
    assert not _record(store).exists()


def test_c0_leaves_an_owner_a_later_commit_already_replaced(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    old = _bytes(store)
    new = {MAIN_OWNER: b'{"snapshot": {"foreign": 1}}', VISUALIZER_OWNER: b'{"snapshot": {"foreign": 2}}'}
    _foreign_record(store, new, old)
    later = b'{"version": 3, "profile": "OwnerCommit", "snapshot": {"later": true}, "metadata": {}}'
    _paths(store)[MAIN_OWNER].write_bytes(later)               # neither old nor new: a later commit superseded it

    _set_visualizer(store, 5)
    assert store.sync(wait=True, timeout=5.0) is True
    after = _bytes(store)
    assert after[MAIN_OWNER] == later                          # untouched: not old, not new, not ours to write
    assert not _record(store).exists()


# ------------------------------------------------------------------------------------------------------ coalescing
def test_pending_requests_coalesce_with_the_union_of_their_owner_sets(tmp_path, monkeypatch):
    controller = OrderedSettingsPersistence()
    path = (tmp_path / "direct.json").resolve()
    started, release = threading.Event(), threading.Event()
    written: list[tuple[int, object]] = []
    real = persistence_module._write_snapshot

    def gated(request) -> None:
        written.append((request.state_revision, request.owners))
        if len(written) == 1:
            started.set()
            assert release.wait(5.0)
        real(request)

    monkeypatch.setattr(persistence_module, "_write_snapshot", gated)

    def submit(revision: int, owners):
        return controller.submit(owner_key=1, path=path, profile="Direct", snapshot_version=3, state_revision=revision,
                                 data={"plain.value": revision}, metadata={}, callback=lambda *_a: None, owners=owners)

    first = submit(1, frozenset(OWNERS))
    assert started.wait(5.0)                                   # request 1 is in flight and is never merged into
    second = submit(2, frozenset({VISUALIZER_OWNER}))
    third = submit(3, frozenset({MAIN_OWNER}))                 # supersedes the second: owed owners are the union
    release.set()
    assert first.wait(5.0) and second.wait(5.0) and third.wait(5.0)
    metrics = controller.metrics_snapshot()
    controller.close(timeout=5.0)

    assert written == [(1, frozenset(OWNERS)), (3, frozenset({MAIN_OWNER, VISUALIZER_OWNER}))]
    assert metrics["coalesced"] == 1 and metrics["writes_completed"] == 2
    assert second.success is True and third.success is True    # shared acknowledgement
    assert all(p.exists() for p in owner_paths(path).values())
