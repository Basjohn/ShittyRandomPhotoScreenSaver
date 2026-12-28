"""Settings slice 5: the third owner, ``terrain`` (the carved leaves), through real stores and the real ordered writer.

One test (or group) per row of the contract's "Third owner: terrain" section and its test-row table. Real
``JsonSettingsStore`` instances and the real writer on temporary bases; a "crash" is an exception at the real seam
(``_atomic_replace_durable`` / ``_write_durable_temp``). Leaf paths come from ``CARVED_LEAVES`` and every expectation is
derived from the store's own image and ``owner_of``; no preset, default or wording is pinned.
"""
from __future__ import annotations

import json
import os
import threading
from copy import deepcopy
from pathlib import Path

import pytest

import core.settings.persistence as persistence_module
from core.settings.change_set import (
    CARVED_LEAVES,
    MAIN_OWNER,
    TERRAIN_OWNER,
    VISUALIZER_OWNER,
    carved_leaf_values,
    owner_of,
)
from core.settings.json_store import JsonSettingsStore
from core.settings.stored_values import thaw
from core.settings.owner_files import (
    OWNERS,
    RecordEntry,
    build_record,
    join_snapshot,
    owner_paths,
    record_path,
    serialize_owner,
    serialize_record,
    sha256_hex,
    split_snapshot,
)
from core.settings.persistence import (
    OrderedSettingsPersistence,
    flush_and_close_settings_persistence,
    get_settings_persistence,
)

CUSTOM = "visualizer_custom_presets"
SECTION_LEAF, CACHE_LEAF = CARVED_LEAVES[0], CARVED_LEAVES[1]
SECTION_PATH = SECTION_LEAF[:-1]                       # ("widgets", "spotify_visualizer")
PROFILE = "TerrainOwner"


@pytest.fixture(autouse=True)
def _clean_process_persistence():
    flush_and_close_settings_persistence(timeout=2.0)
    yield
    flush_and_close_settings_persistence(timeout=2.0)


# ---------------------------------------------------------------------------------------------------------- helpers
def _main(base: Path) -> Path:
    return (base / "settings_v3.json").resolve()


def _store(base: Path) -> JsonSettingsStore:
    return JsonSettingsStore(storage_path=_main(base), profile=PROFILE)


def _paths(base: Path) -> dict[str, Path]:
    return owner_paths(_main(base))


def _bytes(base: Path) -> dict[str, bytes | None]:
    return {owner: (path.read_bytes() if path.exists() else None) for owner, path in _paths(base).items()}


def _record(base: Path) -> Path:
    return record_path(_main(base))


def _image(store: JsonSettingsStore) -> dict:
    return {key: store.value(key) for key in sorted(store.allKeys())}


def _set_path(store: JsonSettingsStore, path: tuple[str, ...], value) -> None:
    """Write ``value`` at the nested ``path`` by storing the whole root, as the callers do (section, Custom cache)."""
    root = thaw(store.value(path[0], {}))
    if not isinstance(root, dict):
        root = {}
    node = root
    for name in path[1:-1]:
        child = node.get(name)
        if not isinstance(child, dict):
            child = {}
            node[name] = child
        node = child
    node[path[-1]] = value
    store.setValue(path[0], root)


def _get_path(store: JsonSettingsStore, path: tuple[str, ...]):
    node = store.value(path[0])
    for name in path[1:]:
        node = node[name]
    return node


def _seed(base: Path) -> JsonSettingsStore:
    """Every owner file on disk: a main key, the section with another child, the Custom entry, both carved leaves."""
    store = _store(base)
    store.setValue("plain.value", 1)
    store.setValue("widgets", {"clock": {"enabled": True}})
    _set_path(store, SECTION_PATH + ("mode",), "a")
    _set_path(store, SECTION_LEAF, {"heights": [1, 2, 3]})
    _set_path(store, CACHE_LEAF[:-1] + ("other",), 1)
    _set_path(store, CACHE_LEAF, {"heights": [1, 2, 3]})
    assert store.sync(wait=True, timeout=5.0) is True
    assert all(path.exists() for path in _paths(base).values())
    return store


class _Owners:
    """The owner sets the writer was asked to write (the request of every write started)."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.seen: list = []
        real = persistence_module._write_snapshot
        monkeypatch.setattr(persistence_module, "_write_snapshot",
                            lambda request: (self.seen.append(request.owners), real(request)))


class _Seam:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.armed: tuple[str, str] | None = None
        real_replace = persistence_module._atomic_replace_durable
        real_temp = persistence_module._write_durable_temp

        def replace(temp: Path, target: Path) -> None:
            self._maybe("replace", target.name)
            real_replace(temp, target)

        def temp_write(temp: Path, data: bytes) -> None:
            self._maybe("temp", temp.name[1:].rsplit(f".{os.getpid()}.tmp", 1)[0])
            real_temp(temp, data)

        monkeypatch.setattr(persistence_module, "_atomic_replace_durable", replace)
        monkeypatch.setattr(persistence_module, "_write_durable_temp", temp_write)

    def _maybe(self, kind: str, name: str) -> None:
        if self.armed == (kind, name):
            raise OSError(f"injected failure at {kind} of {name}")


# ------------------------------------------------------------------------------------------------------------ carve
def _snapshot(*, section_leaf=True, cache_leaf=True) -> dict:
    section = {"mode": "m", "nested": {"a": [1, 2]}}
    cache_entry = {"other": 1}
    if section_leaf:
        section[SECTION_LEAF[-1]] = {"heights": [1, 2]}
    if cache_leaf:
        cache_entry[CACHE_LEAF[-1]] = {"heights": [3, 4]}
    return {"display": {"x": 1}, "widgets": {"clock": {"enabled": True}, SECTION_PATH[1]: section},
            CUSTOM: {CACHE_LEAF[1]: cache_entry, "other_mode": {"y": 2}}, "plain": 5}


@pytest.mark.parametrize(("section_leaf", "cache_leaf"), [(True, True), (True, False), (False, True), (False, False)])
def test_carve_lifts_only_the_carved_leaves_and_join_is_the_identity(section_leaf, cache_leaf):
    snapshot = _snapshot(section_leaf=section_leaf, cache_leaf=cache_leaf)
    before = deepcopy(snapshot)
    parts = split_snapshot(snapshot)
    assert set(parts) == set(OWNERS)
    assert join_snapshot(parts) == snapshot and snapshot == before            # nothing lost, input untouched
    expected = {path for path, present in ((SECTION_LEAF, section_leaf), (CACHE_LEAF, cache_leaf)) if present}
    assert set(carved_leaf_values(parts[TERRAIN_OWNER])) == expected          # the leaves are in the terrain payload
    assert not carved_leaf_values(parts[VISUALIZER_OWNER]) and not carved_leaf_values(parts[MAIN_OWNER])
    for path in expected:                                                    # values shared, not copied
        node = snapshot
        for name in path:
            node = node[name]
        assert carved_leaf_values(parts[TERRAIN_OWNER])[path] is node
    # The rest of the section and cache entry stay with the Visualizer, containers kept even when emptied.
    assert parts[VISUALIZER_OWNER]["widgets"][SECTION_PATH[1]]["mode"] == "m"
    assert CACHE_LEAF[1] in parts[VISUALIZER_OWNER][CUSTOM]


def test_carve_keeps_an_emptied_container_so_the_join_is_the_identity():
    only_leaf = {"widgets": {SECTION_PATH[1]: {SECTION_LEAF[-1]: {"h": [1]}}}, CUSTOM: {CACHE_LEAF[1]: {CACHE_LEAF[-1]: 1}}}
    parts = split_snapshot(only_leaf)
    assert parts[VISUALIZER_OWNER] == {"widgets": {SECTION_PATH[1]: {}}, CUSTOM: {CACHE_LEAF[1]: {}}}
    assert join_snapshot(parts) == only_leaf


def test_carve_ignores_a_leaf_whose_parents_are_not_mappings():
    odd = {"widgets": {SECTION_PATH[1]: "not a mapping"}, CUSTOM: {CACHE_LEAF[1]: [1, 2]}}
    parts = split_snapshot(odd)
    assert not parts[TERRAIN_OWNER] and join_snapshot(parts) == odd


def test_every_carved_key_is_placed_by_owner_of_and_the_keys_that_contain_one_stay_with_the_visualizer():
    for path in CARVED_LEAVES:
        key = ".".join(path)
        assert owner_of(key) == TERRAIN_OWNER and owner_of(key + ".child") == TERRAIN_OWNER
        assert owner_of(".".join(path[:-1])) == VISUALIZER_OWNER               # the section / the cache entry
        assert owner_of(path[0] if path[0] == CUSTOM else ".".join(path[:2])) == VISUALIZER_OWNER
    assert owner_of("plain.value") == MAIN_OWNER


def test_the_terrain_payload_wins_over_a_leaf_the_visualizer_payload_still_holds():
    old_visualizer = {"widgets": {SECTION_PATH[1]: {"mode": "m", SECTION_LEAF[-1]: "stale"}}}
    terrain = {"widgets": {SECTION_PATH[1]: {SECTION_LEAF[-1]: "fresh"}}}
    joined = join_snapshot({VISUALIZER_OWNER: old_visualizer, TERRAIN_OWNER: terrain})
    assert joined["widgets"][SECTION_PATH[1]] == {"mode": "m", SECTION_LEAF[-1]: "fresh"}
    assert old_visualizer["widgets"][SECTION_PATH[1]][SECTION_LEAF[-1]] == "stale"      # inputs untouched
    alone = join_snapshot({TERRAIN_OWNER: terrain})                                   # a Visualizer owner at defaults
    assert alone["widgets"][SECTION_PATH[1]] == {SECTION_LEAF[-1]: "fresh"}


# --------------------------------------------------------------------------------------------- dirty rule by value
def test_the_dirty_rule_is_by_value_whatever_key_the_caller_names(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    owners = _Owners(monkeypatch)

    def sync() -> None:
        assert store.sync(wait=True, timeout=5.0) is True

    _set_path(store, SECTION_PATH + ("mode",), "b")                  # a Visualizer key, the carved leaves untouched
    sync()
    _set_path(store, SECTION_LEAF, {"heights": [9, 9]})              # only the section's carved leaf
    sync()
    _set_path(store, CACHE_LEAF, {"heights": [8]})                   # only the cache's carved leaf, root written whole
    sync()
    _set_path(store, CACHE_LEAF[:-1] + ("other",), 2)                # the cache root written whole, leaves equal
    sync()
    with store.change_set():                                         # all of it in one revision
        _set_path(store, SECTION_PATH + ("mode",), "c")
        _set_path(store, CACHE_LEAF, {"heights": [7]})
    sync()
    assert owners.seen == [frozenset({VISUALIZER_OWNER}), frozenset({TERRAIN_OWNER}), frozenset({TERRAIN_OWNER}),
                           frozenset({VISUALIZER_OWNER}), frozenset({VISUALIZER_OWNER, TERRAIN_OWNER})]


def test_a_terrain_only_change_leaves_the_other_files_byte_identical_and_the_reverse(tmp_path):
    store = _seed(tmp_path)
    before = _bytes(tmp_path)
    _set_path(store, SECTION_LEAF, {"heights": [5, 5, 5]})
    assert store.sync(wait=True, timeout=5.0) is True
    after = _bytes(tmp_path)
    assert after[TERRAIN_OWNER] != before[TERRAIN_OWNER]
    assert after[MAIN_OWNER] == before[MAIN_OWNER] and after[VISUALIZER_OWNER] == before[VISUALIZER_OWNER]

    _set_path(store, SECTION_PATH + ("mode",), "z")
    assert store.sync(wait=True, timeout=5.0) is True
    final = _bytes(tmp_path)
    assert final[VISUALIZER_OWNER] != after[VISUALIZER_OWNER]
    assert final[TERRAIN_OWNER] == after[TERRAIN_OWNER] and final[MAIN_OWNER] == after[MAIN_OWNER]
    assert not _record(tmp_path).exists()
    assert _image(_store(tmp_path)) == _image(store)


def test_a_main_only_change_never_touches_the_terrain_file(tmp_path):
    store = _seed(tmp_path)
    before = _bytes(tmp_path)
    store.setValue("plain.value", 2)
    assert store.sync(wait=True, timeout=5.0) is True
    after = _bytes(tmp_path)
    assert after[TERRAIN_OWNER] == before[TERRAIN_OWNER] and after[VISUALIZER_OWNER] == before[VISUALIZER_OWNER]


def test_the_same_leaf_written_again_moves_no_revision_and_writes_nothing(tmp_path):
    store = _seed(tmp_path)
    metrics = get_settings_persistence().metrics_snapshot
    revision, started = store.state_revision, metrics()["writes_started"]
    _set_path(store, SECTION_LEAF, deepcopy(_get_path(store, SECTION_LEAF)))     # an equal copy, as a caller makes
    _set_path(store, CACHE_LEAF, deepcopy(_get_path(store, CACHE_LEAF)))
    assert store.sync(wait=True, timeout=5.0) is True
    assert store.state_revision == revision and metrics()["writes_started"] == started
    # a type flip is a change (strict equality), and is owed to the terrain owner only
    _set_path(store, SECTION_LEAF, {"heights": [1.0, 2, 3]})
    assert store.state_revision == revision + 1


def test_the_store_image_and_the_notice_keys_do_not_know_the_third_owner(tmp_path):
    store = _seed(tmp_path)
    _set_path(store, SECTION_LEAF, {"heights": [4]})
    change = store.last_change_set
    assert change is not None and change.keys == (SECTION_PATH[0] + "." + SECTION_PATH[1],)   # named by the child, as before
    assert _get_path(store, SECTION_LEAF) == {"heights": [4]}
    reloaded = _store(tmp_path)
    store.sync(wait=True, timeout=5.0)
    assert _image(_store(tmp_path)) == _image(store) and reloaded is not None


# ---------------------------------------------------------------------------------------------- three-owner commit
def test_one_change_set_across_all_three_owners_is_one_write_and_one_commit(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    owners = _Owners(monkeypatch)
    metrics = get_settings_persistence().metrics_snapshot
    started, revision, before = metrics()["writes_started"], store.state_revision, _bytes(tmp_path)
    with store.change_set():
        store.setValue("plain.value", 2)
        _set_path(store, SECTION_PATH + ("mode",), "b")
        _set_path(store, SECTION_LEAF, {"heights": [6]})
    assert store.state_revision == revision + 1
    assert store.sync(wait=True, timeout=5.0) is True
    after = _bytes(tmp_path)
    assert owners.seen == [frozenset(OWNERS)] and metrics()["writes_started"] == started + 1
    assert all(after[owner] != before[owner] for owner in OWNERS)
    assert not _record(tmp_path).exists()
    assert _image(_store(tmp_path)) == _image(store)


THREE_STEPS = [
    ("C2", "temp", "settings_v3.commit.json", "old"),
    ("C3", "replace", "settings_v3.commit.json", "old"),
    ("C4", "replace", "settings_v3.json", "new"),
    ("C5", "replace", "settings_v3.visualizer.json", "new"),
    ("C5-terrain", "replace", "settings_v3.terrain.json", "new"),
]


@pytest.mark.parametrize(("step", "kind", "target", "shows"), THREE_STEPS, ids=[row[0] for row in THREE_STEPS])
def test_a_three_owner_crash_reloads_all_old_before_the_record_and_all_new_from_it(
    tmp_path, monkeypatch, step, kind, target, shows,
):
    store = _seed(tmp_path)
    old_image, old_bytes = _image(store), _bytes(tmp_path)
    seam = _Seam(monkeypatch)
    with store.change_set():
        store.setValue("plain.value", 2)
        _set_path(store, SECTION_PATH + ("mode",), "b")
        _set_path(store, SECTION_LEAF, {"heights": [6]})
    new_image = _image(store)
    seam.armed = (kind, target)
    assert store.sync(wait=True, timeout=5.0) is False
    mid = _bytes(tmp_path)
    if shows == "old":
        assert mid == old_bytes and not _record(tmp_path).exists()
    else:
        assert _record(tmp_path).exists()
    if step == "C5-terrain":                                     # the last replace failed: two new files, terrain old
        assert mid[MAIN_OWNER] != old_bytes[MAIN_OWNER] and mid[VISUALIZER_OWNER] != old_bytes[VISUALIZER_OWNER]
        assert mid[TERRAIN_OWNER] == old_bytes[TERRAIN_OWNER]

    reloaded = _store(tmp_path)                                  # the next start
    assert _image(reloaded) == (old_image if shows == "old" else new_image)
    seam.armed = None
    assert reloaded.sync(wait=True, timeout=5.0) is True
    assert not _record(tmp_path).exists()
    assert _image(_store(tmp_path)) == _image(reloaded)


@pytest.mark.parametrize("kind", ["temp", "replace"])
def test_a_terrain_only_crash_leaves_the_other_owners_byte_identical_and_reloads_old(tmp_path, monkeypatch, kind):
    store = _seed(tmp_path)
    old_image, old_bytes = _image(store), _bytes(tmp_path)
    seam = _Seam(monkeypatch)
    _set_path(store, SECTION_LEAF, {"heights": [6]})
    seam.armed = (kind, "settings_v3.terrain.json")
    assert store.sync(wait=True, timeout=5.0) is False
    assert _bytes(tmp_path) == old_bytes and not _record(tmp_path).exists()
    reloaded = _store(tmp_path)
    assert _image(reloaded) == old_image and reloaded.persistence_snapshot()["dirty"] is False
    seam.armed = None
    assert store.sync(wait=True, timeout=5.0) is True                # the retry still owes exactly the terrain
    after = _bytes(tmp_path)
    assert after[TERRAIN_OWNER] != old_bytes[TERRAIN_OWNER]
    assert after[MAIN_OWNER] == old_bytes[MAIN_OWNER] and after[VISUALIZER_OWNER] == old_bytes[VISUALIZER_OWNER]


def test_pending_terrain_then_main_and_visualizer_coalesce_into_one_three_owner_commit(tmp_path, monkeypatch):
    controller = OrderedSettingsPersistence()
    path = (tmp_path / "direct.json").resolve()
    started, release = threading.Event(), threading.Event()
    written: list = []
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

    first = submit(1, frozenset({MAIN_OWNER}))
    assert started.wait(5.0)                                       # in flight, never merged into
    second = submit(2, frozenset({TERRAIN_OWNER}))
    third = submit(3, frozenset({MAIN_OWNER, VISUALIZER_OWNER}))
    release.set()
    assert first.wait(5.0) and second.wait(5.0) and third.wait(5.0)
    metrics = controller.metrics_snapshot()
    controller.close(timeout=5.0)
    assert written == [(1, frozenset({MAIN_OWNER})), (3, frozenset(OWNERS))]
    assert metrics["coalesced"] == 1 and metrics["writes_completed"] == 2
    assert all(p.exists() for p in owner_paths(path).values())


def test_c0_finishes_a_foreign_record_that_names_the_terrain_before_a_single_owner_commit(tmp_path):
    store = _seed(tmp_path)
    old = _bytes(tmp_path)
    foreign = serialize_owner(TERRAIN_OWNER, profile=PROFILE,
                              partition={"widgets": {SECTION_PATH[1]: {SECTION_LEAF[-1]: {"heights": ["foreign"]}}}})
    entry = RecordEntry(name=TERRAIN_OWNER, old_sha256=sha256_hex(old[TERRAIN_OWNER]),
                        new_sha256=sha256_hex(foreign), data=foreign)
    _record(tmp_path).write_bytes(serialize_record(build_record(os.getpid() + 1, [entry])))   # crashed after C3
    store.setValue("plain.value", 99)                                 # this process commits one owner: main
    assert store.sync(wait=True, timeout=5.0) is True
    after = _bytes(tmp_path)
    assert after[TERRAIN_OWNER] == foreign                            # finished first, not stranded
    assert after[VISUALIZER_OWNER] == old[VISUALIZER_OWNER] and not _record(tmp_path).exists()


def test_c0_leaves_a_terrain_file_a_later_commit_already_replaced(tmp_path):
    store = _seed(tmp_path)
    old = _bytes(tmp_path)
    foreign = serialize_owner(TERRAIN_OWNER, profile=PROFILE, partition={"foreign": 1})
    entry = RecordEntry(name=TERRAIN_OWNER, old_sha256=sha256_hex(old[TERRAIN_OWNER]),
                        new_sha256=sha256_hex(foreign), data=foreign)
    _record(tmp_path).write_bytes(serialize_record(build_record(os.getpid() + 1, [entry])))
    later = serialize_owner(TERRAIN_OWNER, profile=PROFILE, partition={"later": True})
    _paths(tmp_path)[TERRAIN_OWNER].write_bytes(later)               # neither old nor new
    store.setValue("plain.value", 5)
    assert store.sync(wait=True, timeout=5.0) is True
    assert _paths(tmp_path)[TERRAIN_OWNER].read_bytes() == later and not _record(tmp_path).exists()


def test_a_record_naming_the_terrain_is_replayed_in_memory_at_load_and_completed_by_the_next_write(tmp_path):
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    _seed(old_dir)
    newer = _seed(new_dir)
    _set_path(newer, SECTION_LEAF, {"heights": ["replayed"]})
    assert newer.sync(wait=True, timeout=5.0) is True
    old_b, new_b = _bytes(old_dir), _bytes(new_dir)
    entry = RecordEntry(name=TERRAIN_OWNER, old_sha256=sha256_hex(old_b[TERRAIN_OWNER]),
                        new_sha256=sha256_hex(new_b[TERRAIN_OWNER]), data=new_b[TERRAIN_OWNER])
    _record(old_dir).write_bytes(serialize_record(build_record(os.getpid() + 1, [entry])))
    store = _store(old_dir)
    assert _get_path(store, SECTION_LEAF) == {"heights": ["replayed"]}
    assert _bytes(old_dir) == old_b and store.persistence_snapshot()["dirty"] is True      # load wrote nothing
    assert store.sync(wait=True, timeout=5.0) is True
    assert _bytes(old_dir)[TERRAIN_OWNER] == new_b[TERRAIN_OWNER] and not _record(old_dir).exists()


# ---------------------------------------------------------------------------------------------------- the load table
def _backups(base: Path, kind: str) -> list[Path]:
    return sorted((base / "backups").glob(f"*.{kind}-*")) if (base / "backups").exists() else []


def test_a_missing_terrain_file_means_absent_leaves_and_nothing_is_owed(tmp_path):
    seeded = _seed(tmp_path)
    _paths(tmp_path)[TERRAIN_OWNER].unlink()
    held = {owner: path.read_bytes() for owner, path in _paths(tmp_path).items() if path.exists()}
    store = _store(tmp_path)
    assert not carved_leaf_values({key: store.value(key) for key in store.allKeys()})
    assert store.value("plain.value") == seeded.value("plain.value")
    assert _get_path(store, SECTION_PATH + ("mode",)) == "a" and store.had_load_failure() is False
    assert store.persistence_snapshot()["dirty"] is False
    assert {owner: path.read_bytes() for owner, path in _paths(tmp_path).items() if path.exists()} == held


@pytest.mark.parametrize("damage", ["truncated", "not_a_snapshot", "other_profile", "other_owner"])
def test_a_refused_terrain_file_resets_that_owner_only_and_keeps_the_bytes(tmp_path, damage):
    seeded = _seed(tmp_path)
    paths = _paths(tmp_path)
    good = json.loads(paths[TERRAIN_OWNER].read_text())
    if damage == "truncated":
        bad = paths[TERRAIN_OWNER].read_bytes()[:20]
    else:
        if damage == "not_a_snapshot":
            good["snapshot"] = [1]
        elif damage == "other_profile":
            good["profile"] = "SomeoneElse"
        else:
            good["owner"] = "visualizer"
        bad = json.dumps(good).encode()
    paths[TERRAIN_OWNER].write_bytes(bad)
    others = {owner: paths[owner].read_bytes() for owner in (MAIN_OWNER, VISUALIZER_OWNER)}

    store = _store(tmp_path)
    assert set(store.load_failure_owners()) == {TERRAIN_OWNER} and store.had_load_failure() is True
    assert store.value("plain.value") == seeded.value("plain.value")             # the other owners are untouched
    assert _get_path(store, SECTION_PATH + ("mode",)) == "a"
    assert not carved_leaf_values({key: store.value(key) for key in store.allKeys()})   # the leaves are at defaults
    assert store.persistence_snapshot()["dirty"] is True                          # defaults are owed to that owner
    assert store.sync(wait=True, timeout=5.0) is True
    assert {owner: paths[owner].read_bytes() for owner in others} == others       # main and visualizer not rewritten
    assert [p.read_bytes() for p in _backups(tmp_path, "corrupt")] == [bad]
    assert _store(tmp_path).had_load_failure() is False


def test_a_terrain_file_beside_no_readable_v3_main_is_an_orphan_never_read(tmp_path):
    _seed(tmp_path)
    _main(tmp_path).unlink()
    store = _store(tmp_path)
    assert store.exists() is False
    assert not carved_leaf_values({key: store.value(key) for key in store.allKeys()})   # the orphan was not read
    store.setValue("plain.value", 5)
    assert store.sync(wait=True, timeout=5.0) is True
    names = {p.name.split(".corrupt")[0].split(".orphan")[0] for p in _backups(tmp_path, "orphan")}
    assert {"settings_v3.terrain.json", "settings_v3.visualizer.json"} <= names
    assert not _paths(tmp_path)[TERRAIN_OWNER].exists()
    assert not carved_leaf_values({key: _store(tmp_path).value(key) for key in _store(tmp_path).allKeys()})


def test_another_profiles_older_format_main_refuses_main_only_and_the_terrain_file_is_read(tmp_path):
    seeded = _seed(tmp_path)
    foreign = json.dumps({"version": 2, "profile": "AnotherProfile", "snapshot": {"plain": {"value": "theirs"}}}).encode()
    _main(tmp_path).write_bytes(foreign)
    store = _store(tmp_path)
    assert dict(store.load_failure_owners()) == {MAIN_OWNER: "profile_mismatch"}
    assert _get_path(store, SECTION_LEAF) == _get_path(seeded, SECTION_LEAF)       # read, not set aside as an orphan
    assert _get_path(store, CACHE_LEAF) == _get_path(seeded, CACHE_LEAF)
    assert store.sync(wait=True, timeout=5.0) is True
    assert not _backups(tmp_path, "orphan")


def _legacy_visualizer_profile(base: Path) -> tuple[JsonSettingsStore, dict]:
    """A profile as written before the leaves were carved: the Visualizer file holds them, no terrain file."""
    store = _seed(base)
    image = _image(store)
    paths = _paths(base)
    parts = split_snapshot(_nested(image))
    # one Visualizer file that holds the leaves again, exactly the pre-slice shape
    visualizer = join_snapshot({VISUALIZER_OWNER: parts[VISUALIZER_OWNER], TERRAIN_OWNER: parts[TERRAIN_OWNER]})
    paths[VISUALIZER_OWNER].write_bytes(serialize_owner(VISUALIZER_OWNER, profile=PROFILE,
                                                        partition={k: visualizer[k] for k in ("widgets", CUSTOM)}))
    paths[TERRAIN_OWNER].unlink()
    return store, image


def _nested(image: dict) -> dict:
    from core.settings.persistence import _nested_snapshot
    return _nested_snapshot(image)


def test_a_visualizer_file_that_still_holds_the_leaves_is_read_and_the_next_flush_moves_them(tmp_path):
    seeded, image = _legacy_visualizer_profile(tmp_path)
    paths = _paths(tmp_path)
    main_before = paths[MAIN_OWNER].read_bytes()
    assert carved_leaf_values(json.loads(paths[VISUALIZER_OWNER].read_text())["snapshot"])

    store = _store(tmp_path)
    assert _image(store) == image                                              # read as is
    assert store.persistence_snapshot()["dirty"] is True and not paths[TERRAIN_OWNER].exists()   # load wrote nothing
    owners = []
    real = persistence_module._write_snapshot
    persistence_module._write_snapshot = lambda request: (owners.append(request.owners), real(request))
    try:
        assert store.sync(wait=True, timeout=5.0) is True
    finally:
        persistence_module._write_snapshot = real
    assert owners == [frozenset({VISUALIZER_OWNER, TERRAIN_OWNER})]           # one commit of the two owed files
    assert paths[MAIN_OWNER].read_bytes() == main_before
    assert not carved_leaf_values(json.loads(paths[VISUALIZER_OWNER].read_text())["snapshot"])
    assert set(carved_leaf_values(json.loads(paths[TERRAIN_OWNER].read_text())["snapshot"])) == {SECTION_LEAF, CACHE_LEAF}
    assert _image(_store(tmp_path)) == image and not _record(tmp_path).exists()


def test_where_both_files_hold_a_leaf_the_terrain_file_wins(tmp_path):
    store, image = _legacy_visualizer_profile(tmp_path)
    paths = _paths(tmp_path)
    fresh = {"widgets": {SECTION_PATH[1]: {SECTION_LEAF[-1]: {"heights": ["terrain file"]}}}}
    paths[TERRAIN_OWNER].write_bytes(serialize_owner(TERRAIN_OWNER, profile=PROFILE, partition=fresh))
    loaded = _store(tmp_path)
    assert _get_path(loaded, SECTION_LEAF) == {"heights": ["terrain file"]}
    assert _get_path(loaded, CACHE_LEAF) == _get_path(store, CACHE_LEAF)       # only the Visualizer file holds this one
    assert loaded.persistence_snapshot()["dirty"] is True


def test_the_terrain_file_wins_even_over_a_visualizer_leaf_written_after_it(tmp_path):
    """The rule, not a guess at which copy is later: a pre-slice build that sculpts after a newer build wrote the terrain
    file puts its leaf in the Visualizer file; the terrain file's leaf still wins and the next flush drops the other
    (the known limit of a downgrade, accepted)."""
    store, _ = _legacy_visualizer_profile(tmp_path)
    paths = _paths(tmp_path)
    terrain = {"widgets": {SECTION_PATH[1]: {SECTION_LEAF[-1]: {"heights": ["terrain file"]}}}}
    paths[TERRAIN_OWNER].write_bytes(serialize_owner(TERRAIN_OWNER, profile=PROFILE, partition=terrain))
    visualizer = json.loads(paths[VISUALIZER_OWNER].read_text())["snapshot"]
    visualizer["widgets"][SECTION_PATH[1]][SECTION_LEAF[-1]] = {"heights": ["sculpted later"]}
    paths[VISUALIZER_OWNER].write_bytes(serialize_owner(VISUALIZER_OWNER, profile=PROFILE, partition=visualizer))
    os.utime(paths[TERRAIN_OWNER], (1, 1))                                    # the terrain file is the older one
    loaded = _store(tmp_path)
    assert _get_path(loaded, SECTION_LEAF) == {"heights": ["terrain file"]}
    assert loaded.sync(wait=True, timeout=5.0) is True
    assert _get_path(_store(tmp_path), SECTION_LEAF) == {"heights": ["terrain file"]}
    assert not carved_leaf_values(json.loads(paths[VISUALIZER_OWNER].read_text())["snapshot"])


# ------------------------------------------------ the Custom cache leaf joins only into an existing mode entry (D1)
def test_join_places_the_cache_leaf_only_into_an_existing_entry_and_the_section_leaf_anywhere():
    terrain = split_snapshot({"widgets": {SECTION_PATH[1]: {SECTION_LEAF[-1]: 1}},
                              CUSTOM: {CACHE_LEAF[1]: {CACHE_LEAF[-1]: 2}}})[TERRAIN_OWNER]
    assert SECTION_LEAF.join_needs_parent is False and CACHE_LEAF.join_needs_parent is True
    for visualizer in ({}, {CUSTOM: {}}, {CUSTOM: {"other_mode": {"y": 1}}}, {CUSTOM: {CACHE_LEAF[1]: [1]}}):
        joined = join_snapshot({VISUALIZER_OWNER: visualizer, TERRAIN_OWNER: terrain})
        assert joined["widgets"][SECTION_PATH[1]] == {SECTION_LEAF[-1]: 1}         # the section is made, as before
        assert joined.get(CUSTOM) == visualizer.get(CUSTOM)                         # no entry made, none changed
    joined = join_snapshot({VISUALIZER_OWNER: {CUSTOM: {CACHE_LEAF[1]: {}}}, TERRAIN_OWNER: terrain})
    assert joined[CUSTOM] == {CACHE_LEAF[1]: {CACHE_LEAF[-1]: 2}}                  # an existing (even empty) entry


def _entry_absent(base: Path, how: str) -> None:
    paths = _paths(base)
    if how == "refused":
        paths[VISUALIZER_OWNER].write_bytes(b"{")
    elif how == "missing":
        paths[VISUALIZER_OWNER].unlink()
    else:
        visualizer = json.loads(paths[VISUALIZER_OWNER].read_text())["snapshot"]
        del visualizer[CUSTOM][CACHE_LEAF[1]]
        visualizer[CUSTOM]["other_mode"] = {"y": 2}
        paths[VISUALIZER_OWNER].write_bytes(serialize_owner(VISUALIZER_OWNER, profile=PROFILE, partition=visualizer))


@pytest.mark.parametrize("how", ["refused", "missing", "entry_absent"])
def test_a_cache_leaf_whose_entry_is_absent_is_not_joined_and_the_terrain_file_drops_it(tmp_path, monkeypatch, how):
    seeded = _seed(tmp_path)
    paths = _paths(tmp_path)
    _entry_absent(tmp_path, how)
    visualizer_before = paths[VISUALIZER_OWNER].read_bytes() if how == "entry_absent" else None
    main_before = paths[MAIN_OWNER].read_bytes()

    store = _store(tmp_path)
    cache = store.value(CUSTOM)
    assert not (isinstance(cache, dict) and CACHE_LEAF[1] in cache)                # no terrain-only entry is made
    assert _get_path(store, SECTION_LEAF) == _get_path(seeded, SECTION_LEAF)        # the section keeps the sculpt
    assert store.persistence_snapshot()["dirty"] is True                           # the terrain file is behind
    owners = _Owners(monkeypatch)
    assert store.sync(wait=True, timeout=5.0) is True
    assert TERRAIN_OWNER in owners.seen[0]
    assert set(carved_leaf_values(json.loads(paths[TERRAIN_OWNER].read_text())["snapshot"])) == {SECTION_LEAF}
    assert paths[MAIN_OWNER].read_bytes() == main_before
    if visualizer_before is not None:
        assert owners.seen == [frozenset({TERRAIN_OWNER})]
        assert paths[VISUALIZER_OWNER].read_bytes() == visualizer_before            # the Visualizer file untouched
    if paths[VISUALIZER_OWNER].exists():                                           # it never gains an empty entry
        assert CACHE_LEAF[1] not in (json.loads(paths[VISUALIZER_OWNER].read_text())["snapshot"].get(CUSTOM) or {})
    reloaded = _store(tmp_path)
    assert _image(reloaded) == _image(store) and reloaded.persistence_snapshot()["dirty"] is False
    store.setValue("plain.value", 99)                                              # a later write keeps it so
    assert store.sync(wait=True, timeout=5.0) is True
    if paths[VISUALIZER_OWNER].exists():
        assert CACHE_LEAF[1] not in (json.loads(paths[VISUALIZER_OWNER].read_text())["snapshot"].get(CUSTOM) or {})


def test_a_one_file_profile_with_a_heightmap_migrates_to_three_files_and_the_source_is_untouched(tmp_path):
    snapshot = _nested(_image(_seed(tmp_path / "source")))
    base = tmp_path / "profile"
    base.mkdir()
    source = json.dumps({"version": 2, "profile": PROFILE, "snapshot": snapshot, "metadata": {"m": 1}}, indent=2).encode()
    (base / "settings_v2.json").write_bytes(source)
    store = _store(base)
    assert set(carved_leaf_values(snapshot)) == {SECTION_LEAF, CACHE_LEAF}
    assert _get_path(store, SECTION_LEAF) == {"heights": [1, 2, 3]}
    assert store.persistence_snapshot()["dirty"] is True and not _main(base).exists()
    assert store.sync(wait=True, timeout=5.0) is True
    assert all(path.exists() for path in _paths(base).values()) and not _record(base).exists()
    assert (base / "settings_v2.json").read_bytes() == source
    assert set(carved_leaf_values(json.loads(_paths(base)[TERRAIN_OWNER].read_text())["snapshot"])) == {SECTION_LEAF, CACHE_LEAF}
    assert _image(_store(base)) == _image(store)


def test_a_one_file_profile_owes_all_three_owners(tmp_path, monkeypatch):
    snapshot = _nested(_image(_seed(tmp_path / "source")))
    base = tmp_path / "profile"
    base.mkdir()
    (base / "settings_v2.json").write_bytes(
        json.dumps({"version": 2, "profile": PROFILE, "snapshot": snapshot}).encode())
    owners = _Owners(monkeypatch)
    assert _store(base).sync(wait=True, timeout=5.0) is True
    assert owners.seen == [frozenset(OWNERS)]


# ----------------------------------------------------------------------------------------------------- the tab switch
def test_where_settings_was_is_one_change_set_one_revision_and_a_repeat_moves_nothing(tmp_path):
    from types import SimpleNamespace

    from core.settings import SettingsManager
    from ui.settings_dialog import SettingsDialog

    manager = SettingsManager(organization="Test", application=f"TabSwitch_{os.getpid()}", storage_base_dir=tmp_path)
    try:
        legacy = list(SettingsDialog._LEGACY_TAB_INDEX_KEYS)
        fake = SimpleNamespace(_settings=manager, _LEGACY_TAB_INDEX_KEYS=legacy, _page_to_remember=legacy[1],
                               _tab_state_cache={legacy[1]: {"view_state": {"a": 1}}})
        store = manager._settings
        manager.set("ui.last_tab_key", legacy[0])
        manager.set("ui.last_tab_index", 0)
        before = store.state_revision
        SettingsDialog._store_where_it_was(fake)
        assert store.state_revision == before + 1                      # all of it in one revision
        assert manager.get("ui.last_tab_key") == legacy[1] and manager.get("ui.last_tab_index") == 1
        assert set(store.last_change_set.keys) >= {"ui.last_tab_key", "ui.last_tab_index", "ui.tab_state"}
        SettingsDialog._store_where_it_was(fake)                       # the same place again
        assert store.state_revision == before + 1
    finally:
        manager.flush(timeout=5.0)
