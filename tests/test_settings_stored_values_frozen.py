"""Stored settings values are frozen, store-wide (Settings_Architecture_For_Growth, proposal 3).

A reader receives the stored object itself, with no copy, and a mutation of anything it receives raises
``StoredValueReadOnly``. A fresh temporary profile only; no operator settings, no preset content.
"""
from __future__ import annotations

import copy
import json
import pickle
import uuid
from collections.abc import Mapping

import pytest

from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import (
    FrozenDict,
    FrozenList,
    StoredValueReadOnly,
    freeze,
    same_stored_value,
    share_unchanged,
    thaw,
)


def _manager(tmp_path) -> SettingsManager:
    return SettingsManager(organization="FrozenStore", application=f"Frozen_{uuid.uuid4().hex}",
                           storage_base_dir=tmp_path)


def _containers(value, path="value"):
    """Every container reachable in ``value``, with where it was found."""
    if isinstance(value, Mapping):
        yield path, value
        for key, item in value.items():
            yield from _containers(item, f"{path}[{key!r}]")
    elif isinstance(value, (list, tuple)):
        if isinstance(value, list):
            yield path, value
        for index, item in enumerate(value):
            yield from _containers(item, f"{path}[{index}]")


def _mutations(container):
    if isinstance(container, Mapping):
        return (lambda c: c.__setitem__("x", 1), lambda c: c.update(x=1), lambda c: c.pop("x", None),
                lambda c: c.setdefault("x", 1), lambda c: c.clear())
    return (lambda c: c.append(1), lambda c: c.__setitem__(slice(0, 0), [1]), lambda c: c.extend([1]),
            lambda c: c.sort(), lambda c: c.clear())


def _assert_read_only(value, where):
    seen = 0
    for path, container in _containers(value, where):
        for mutate in _mutations(container):
            before = thaw(container)
            with pytest.raises(StoredValueReadOnly):
                mutate(container)
            assert container == before, path
        seen += 1
    return seen


def test_every_value_a_reader_receives_is_read_only_store_wide(tmp_path):
    manager = _manager(tmp_path)
    store = manager._settings
    containers = 0
    for key in store.allKeys():
        containers += _assert_read_only(manager.get(key), f"get({key!r})")
        containers += _assert_read_only(store.value(key), f"value({key!r})")
        assert store.value(key) is store.peek(key)                     # no copy
    for root in ("widgets", "display", "transitions"):
        for child, value in (store.peek(root) or {}).items():
            containers += _assert_read_only(manager.get(f"{root}.{child}"), f"get({root}.{child})")
    for name, value in store.metadata().items():
        containers += _assert_read_only(value, f"metadata[{name!r}]")
    assert containers > 100                                              # the walk reached the real profile
    assert manager.flush(timeout=5.0)


def test_a_reader_gets_the_stored_object_itself_and_a_write_replaces_it(tmp_path):
    manager = _manager(tmp_path)
    first = manager.get("widgets.spotify_visualizer")
    assert manager.get("widgets.spotify_visualizer") is first          # no copy per read
    edited = thaw(first)
    edited["enabled"] = not first["enabled"]
    manager.set("widgets.spotify_visualizer", edited)
    again = manager.get("widgets.spotify_visualizer")
    assert again is not first and again["enabled"] is edited["enabled"]
    assert first["enabled"] is not edited["enabled"]                   # what a reader holds never changes
    _assert_read_only(again, "after a write")
    assert manager.flush(timeout=5.0)


def test_listeners_receive_frozen_values(tmp_path):
    manager = _manager(tmp_path)
    received = []
    manager.settings_changed.connect(lambda key, value: received.append((key, value)))
    widgets = thaw(manager.get("widgets"))
    widgets["clock"]["enabled"] = not widgets["clock"].get("enabled", True)
    manager.set("widgets", widgets)
    assert received
    for key, value in received:
        _assert_read_only(value, f"signal {key}")
    assert manager.flush(timeout=5.0)


def test_the_frozen_types_behave_as_plain_values_everywhere_else():
    plain = {"a": [1, {"b": [2.5, "c"]}], "d": None, "e": (1, [2])}
    frozen = freeze(plain)
    assert type(frozen) is FrozenDict and type(frozen["a"]) is FrozenList and type(frozen["e"][1]) is FrozenList
    assert frozen == plain and same_stored_value(frozen, plain) and same_stored_value(plain, frozen)
    assert not same_stored_value(freeze({"a": 1}), {"a": 1.0})        # still strict about types
    assert json.loads(json.dumps(frozen)) == json.loads(json.dumps(plain))
    assert pickle.loads(pickle.dumps(frozen)) == plain
    assert type(pickle.loads(pickle.dumps(frozen))) is FrozenDict
    thawed = thaw(frozen)
    assert thawed == plain and type(thawed) is dict and type(thawed["a"]) is list
    thawed["a"][1]["b"].append(3)                                     # a thaw is the caller's own
    assert frozen["a"][1]["b"] == [2.5, "c"]
    deep = copy.deepcopy(frozen)
    assert type(deep) is dict and type(deep["a"][1]) is dict
    shallow = copy.copy(frozen)
    shallow["new"] = 1                                                # a shallow copy's top is the caller's
    assert "new" not in frozen and type(shallow["a"]) is FrozenList
    assert dict(frozen) == plain and list(frozen["a"]) == plain["a"]
    assert freeze(frozen) is frozen


def test_a_write_shares_unchanged_parts_and_freezes_the_rest():
    old = freeze({"keep": {"deep": [1, 2]}, "change": {"x": 1}})
    new = {"keep": {"deep": [1, 2]}, "change": {"x": 2}, "added": [{"y": 1}]}
    stored = share_unchanged(old, new)
    assert stored["keep"] is old["keep"]                              # unchanged part shared
    assert stored == new and type(stored["added"][0]) is FrozenDict
    new["added"][0]["y"] = 9                                          # the caller's containers are not kept
    assert stored["added"][0]["y"] == 1
    assert share_unchanged(old, thaw(old)) is old                      # nothing changed: the stored value itself


def test_the_control_without_freezing_a_reader_could_change_the_store(tmp_path, monkeypatch):
    """Negative control: a store that keeps plain values hands out containers a reader changes in place."""
    from core.settings import json_store
    monkeypatch.setattr(json_store, "freeze", lambda value: thaw(value))
    monkeypatch.setattr(json_store, "share_unchanged", lambda old, new: thaw(new))
    monkeypatch.setattr(json_store, "slice_stored", lambda key, old, new: new)     # a sliced section is frozen too
    manager = _manager(tmp_path)
    section = manager._settings.value("widgets")
    section["clock"] = {"changed": True}                               # no error: the store itself changed
    assert manager._settings.peek("widgets")["clock"] == {"changed": True}
