"""Settings slice 5 audit: the dirty-by-value rule where a carved leaf and the rest of its container change together.

Each test closes a mutation of ``core.settings.change_set`` / ``json_store._mark_changed_locked`` that the slice's own
tests let pass: the rule that spares ``visualizer`` a change "only the carved leaves account for" must still owe it
when something beside the leaf changed in the same revision, or the Visualizer file keeps the old value (under-write).
Real stores, the real ordered writer, temporary bases; the expected owners come from ``CARVED_LEAVES`` and the edit,
the expected image from the live store. No preset, default or wording is pinned.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

import core.settings.persistence as persistence_module
from core.settings.change_set import CARVED_LEAVES, TERRAIN_OWNER, VISUALIZER_OWNER
from core.settings.json_store import JsonSettingsStore
from core.settings.persistence import flush_and_close_settings_persistence
from core.settings.stored_values import thaw

CUSTOM = "visualizer_custom_presets"
SECTION_LEAF, CACHE_LEAF = CARVED_LEAVES[0], CARVED_LEAVES[1]
SECTION_PATH = SECTION_LEAF[:-1]
ENTRY_PATH = CACHE_LEAF[:-1]                          # (CUSTOM, <mode>): the Custom cache entry that holds a leaf
PROFILE = "Slice5Audit"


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


def _set_path(store: JsonSettingsStore, path: tuple[str, ...], value) -> None:
    root = thaw(store.value(path[0], {}))
    node = root
    for name in path[1:-1]:
        node = node.setdefault(name, {})
    node[path[-1]] = value
    store.setValue(path[0], root)


def _seed(base: Path) -> JsonSettingsStore:
    store = _store(base)
    store.setValue("plain.value", 1)
    _set_path(store, SECTION_PATH + ("mode",), "a")
    _set_path(store, SECTION_LEAF, {"heights": [1, 2, 3]})
    _set_path(store, ENTRY_PATH + ("other",), 1)
    _set_path(store, CACHE_LEAF, {"heights": [1, 2, 3]})
    assert store.sync(wait=True, timeout=5.0) is True
    return store


class _Owners:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.seen: list = []
        real = persistence_module._write_snapshot
        monkeypatch.setattr(persistence_module, "_write_snapshot",
                            lambda request: (self.seen.append(request.owners), real(request)))


def _commit_and_reload(base: Path, store: JsonSettingsStore) -> None:
    assert store.sync(wait=True, timeout=5.0) is True
    assert store.persistence_snapshot()["dirty"] is False
    assert _image(_store(base)) == _image(store)           # nothing the live store holds is missing from the files


def test_a_type_flip_of_a_carved_leaf_is_owed_to_the_terrain_and_survives_a_reload(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    owners = _Owners(monkeypatch)
    flipped = {"heights": [float(h) for h in store.value(SECTION_PATH[0])[SECTION_PATH[1]][SECTION_LEAF[-1]]["heights"]]}
    _set_path(store, SECTION_LEAF, flipped)                # equal by ``==``, a change by the strict rule
    _commit_and_reload(tmp_path, store)
    assert owners.seen == [frozenset({TERRAIN_OWNER})]
    reloaded = _store(tmp_path).value(SECTION_PATH[0])[SECTION_PATH[1]][SECTION_LEAF[-1]]["heights"]
    assert all(type(h) is float for h in reloaded)


def test_one_cache_write_that_changes_the_entry_beside_its_carved_leaf_owes_both(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    owners = _Owners(monkeypatch)
    cache = deepcopy(store.value(CUSTOM))                  # the Custom cache written whole, as the callers do
    entry = cache[ENTRY_PATH[1]]
    entry["other"] = 2
    entry[CACHE_LEAF[-1]] = {"heights": [7]}
    store.setValue(CUSTOM, cache)
    _commit_and_reload(tmp_path, store)
    assert owners.seen == [frozenset({VISUALIZER_OWNER, TERRAIN_OWNER})]


@pytest.mark.parametrize("edit", ["key_added_to_the_entry", "key_removed_from_the_entry", "mode_entry_added",
                                  "section_child_removed"])
def test_a_key_added_or_removed_beside_a_carved_leaf_change_owes_both(tmp_path, monkeypatch, edit):
    store = _seed(tmp_path)
    owners = _Owners(monkeypatch)
    if edit == "section_child_removed":
        widgets = thaw(store.value(SECTION_PATH[0]))
        section = widgets[SECTION_PATH[1]]
        del section["mode"]
        section[SECTION_LEAF[-1]] = {"heights": [7]}
        store.setValue(SECTION_PATH[0], widgets)
    else:
        cache = thaw(store.value(CUSTOM))
        entry = cache[ENTRY_PATH[1]]
        if edit == "key_added_to_the_entry":
            entry["added"] = 1
        elif edit == "key_removed_from_the_entry":
            del entry["other"]
        else:
            cache[ENTRY_PATH[1] + "_another_mode"] = {"x": 1}
        entry[CACHE_LEAF[-1]] = {"heights": [7]}
        store.setValue(CUSTOM, cache)
    _commit_and_reload(tmp_path, store)
    assert owners.seen == [frozenset({VISUALIZER_OWNER, TERRAIN_OWNER})]


def test_a_cache_entry_replaced_by_a_non_mapping_owes_both(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    owners = _Owners(monkeypatch)
    cache = thaw(store.value(CUSTOM))
    cache[ENTRY_PATH[1]] = [1, 2]                          # the entry, and with it the carved leaf, is gone
    store.setValue(CUSTOM, cache)
    _commit_and_reload(tmp_path, store)
    assert owners.seen == [frozenset({VISUALIZER_OWNER, TERRAIN_OWNER})]


@pytest.mark.parametrize("leaf", [SECTION_LEAF, CACHE_LEAF])
def test_a_terrain_only_change_inside_a_change_set_owes_the_terrain_only(tmp_path, monkeypatch, leaf):
    """``SettingsManager.set`` wraps every write in a change set: the value rule must hold on that path too."""
    store = _seed(tmp_path)
    before = {owner: path.read_bytes() for owner, path in persistence_module.owner_paths(_main(tmp_path)).items()}
    owners = _Owners(monkeypatch)
    with store.change_set():
        _set_path(store, leaf, {"heights": [9, 9]})
    _commit_and_reload(tmp_path, store)
    assert owners.seen == [frozenset({TERRAIN_OWNER})]
    after = {owner: path.read_bytes() for owner, path in persistence_module.owner_paths(_main(tmp_path)).items()}
    assert [owner for owner in after if after[owner] != before[owner]] == [TERRAIN_OWNER]


@pytest.mark.parametrize("leaf", [SECTION_LEAF, CACHE_LEAF])
def test_a_reload_resets_both_baselines_so_a_change_back_to_the_pre_reload_value_is_owed(tmp_path, monkeypatch, leaf):
    """Another store (the other process of the profile) writes between this store's own writes and its reload; this
    store then sets the Visualizer key and the carved leaf back to what it held before the reload, in one revision.
    Compared with the baselines of before the reload nothing changed; compared with the reloaded files both did."""
    store = _seed(tmp_path)
    ours = {"mode": store.value(SECTION_PATH[0])[SECTION_PATH[1]]["mode"], "leaf": deepcopy(_leaf(store, leaf))}
    other = _store(tmp_path)
    with other.change_set():
        _set_path(other, SECTION_PATH + ("mode",), ours["mode"] + "_theirs")
        _set_path(other, leaf, {"heights": ["theirs"]})
    assert other.sync(wait=True, timeout=5.0) is True
    store.load()
    assert _leaf(store, leaf) == {"heights": ["theirs"]}
    owners = _Owners(monkeypatch)
    with store.change_set():
        _set_path(store, SECTION_PATH + ("mode",), ours["mode"])
        _set_path(store, leaf, ours["leaf"])
    _commit_and_reload(tmp_path, store)
    assert owners.seen == [frozenset({VISUALIZER_OWNER, TERRAIN_OWNER})]


def _leaf(store: JsonSettingsStore, path: tuple[str, ...]):
    node = store.value(path[0])
    for name in path[1:]:
        node = node[name]
    return node


def test_a_strict_change_of_a_non_mapping_cache_entry_beside_a_terrain_change_owes_both(tmp_path, monkeypatch):
    store = _seed(tmp_path)
    cache = thaw(store.value(CUSTOM))
    cache[ENTRY_PATH[1]] = [1, 2]                          # an entry on a carved path that is not a mapping
    store.setValue(CUSTOM, cache)
    assert store.sync(wait=True, timeout=5.0) is True
    owners = _Owners(monkeypatch)
    with store.change_set():                               # one revision: the section's leaf and a type flip
        _set_path(store, SECTION_LEAF, {"heights": [7]})
        cache = thaw(store.value(CUSTOM))
        cache[ENTRY_PATH[1]] = [1.0, 2]                    # equal by ``==``, a change by the strict rule
        store.setValue(CUSTOM, cache)
    _commit_and_reload(tmp_path, store)
    assert owners.seen == [frozenset({VISUALIZER_OWNER, TERRAIN_OWNER})]
    assert type(_store(tmp_path).value(CUSTOM)[ENTRY_PATH[1]][0]) is float
