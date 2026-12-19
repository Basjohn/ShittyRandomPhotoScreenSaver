"""The Visualizer section as shared keys plus one slice per mode (Settings_Architecture_For_Growth, proposals 1 and 4,
step 1: the root declaration, the partition and the ``SlicedSection`` in the store).

- The partition: the Visualizer root's key-to-slice function puts every key where the mode's own authorities (its
  Settings spec, its owned setting families, its view pose) put it, and the selection and the active-mode mirrors in
  the shared slice; no key starts with two modes' prefixes. Its control: a declaration that mis-assigns one key fails.
- Split and join are exact inverses on every frozen Visualizer fixture, the canonical section and the frozen saver
  profile's stored section.
- The store holds a ``SlicedSection`` after a load, a write and a replace; a write that changes one mode's key keeps
  every other slice (and the shared one) the very same object, an unchanged write keeps the section itself.
- The saved files are the same bytes with slicing on and off (the disk image stays flat).
- The mechanism is generic: a root that is not the Visualizer is sliced by the same store, and ``sliced_roots`` imports
  nothing but the frozen types.
"""
from __future__ import annotations

import ast
import copy
import dataclasses
import json
import pickle
import shutil
import uuid
from collections import defaultdict
from pathlib import Path

import pytest

from core.settings import sliced_roots
from core.settings.default_contract import require_canonical_default
from core.settings.json_store import JsonSettingsStore
from core.settings.settings_manager import SettingsManager
from core.settings.sliced_roots import SHARED_SLICE, SlicedRoot, slice_stored, split_section
from core.settings.stored_values import (
    FrozenDict, SlicedSection, StoredValueReadOnly, freeze, same_stored_value, share_unchanged, thaw,
)
from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    VISUALIZER_SLICED_ROOT,
    get_owned_mode_setting_keys,
    get_preset_key,
    get_visualizer_view_pose_keys,
    iter_all_visualizer_mode_descriptors,
)
from core.settings.visualizer_mode_settings import mode_settings
from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY
from tests._visualizer_frozen_settings import frozen_visualizer_settings

ROOT = VISUALIZER_SLICED_ROOT
SECTION = "widgets.spotify_visualizer"
FROZEN_PROFILE = Path(__file__).resolve().parent / "fixtures" / "saver_frozen_profile"
# Shared by what they are: the selection and the mirrors of the active mode's Rainbow.
SELECTION_AND_MIRRORS = ("mode", PRESET_REFERENCES_KEY, "rainbow_enabled", "rainbow_speed")


def _all_keys() -> set[str]:
    keys = set(require_canonical_default(SECTION))
    for mode in VISUALIZER_MODE_IDS:
        keys |= set(frozen_visualizer_settings(mode))
    return keys


def _partition_errors(root: SlicedRoot) -> list[str]:
    """Every key the root puts somewhere its modes' own authorities (their Settings specs, owned families, view poses
    and the registry's setting prefixes) do not."""
    claims: dict[str, set[str]] = defaultdict(set)
    for mode in VISUALIZER_MODE_IDS:
        spec = mode_settings(mode)
        for key in (spec.keys() if spec is not None else ()):
            claims[key].add(mode)
        for family in ("technical", "rainbow", "shared_bar"):
            for key in get_owned_mode_setting_keys(mode, family).values():
                claims[key].add(mode)
        for key in get_visualizer_view_pose_keys(mode):
            claims[key].add(mode)
    shared = {*(get_preset_key(mode) for mode in VISUALIZER_MODE_IDS), *SELECTION_AND_MIRRORS}
    errors = []
    for key, modes in sorted(claims.items()):
        if len(modes) != 1:
            errors.append(f"{key}: claimed by {sorted(modes)}")
        elif root.slice_of_key(key) != next(iter(modes)):
            errors.append(f"{key}: in {root.slice_of_key(key)!r}, owned by {next(iter(modes))!r}")
    for key in sorted(shared):
        if root.slice_of_key(key) is not None:
            errors.append(f"{key}: shared, in {root.slice_of_key(key)!r}")
    descriptors = iter_all_visualizer_mode_descriptors()
    for key in sorted(_all_keys()):
        owners = [d.mode_id for d in descriptors if key.startswith(d.setting_prefixes)]
        if len(owners) > 1:
            errors.append(f"{key}: under the prefixes of {owners}")
        elif root.slice_of_key(key) != (owners[0] if owners else None):
            errors.append(f"{key}: in {root.slice_of_key(key)!r}, under the prefix of {owners or 'no mode'}")
        if root.slice_of_key(key) not in (None, *root.slice_ids):
            errors.append(f"{key}: in an undeclared slice {root.slice_of_key(key)!r}")
    return errors


# --- the declaration and the partition ------------------------------------------------------------------------------

def test_the_visualizer_root_is_declared_as_data_in_a_structured_root():
    assert ROOT in sliced_roots.sliced_roots()
    assert ROOT.path == ("widgets", "spotify_visualizer") and ROOT.path[0] in STRUCTURED_SETTINGS_ROOTS
    assert ROOT.slice_ids == VISUALIZER_MODE_IDS


def test_the_partition_puts_every_key_where_its_modes_authorities_put_it():
    assert _partition_errors(ROOT) == []


@pytest.mark.parametrize("wrong", ("a mode key in another mode", "a shared key in a mode"))
def test_the_control_a_declaration_that_mis_assigns_one_key_fails_the_partition(wrong):
    first, second = VISUALIZER_MODE_IDS[:2]
    if wrong == "a shared key in a mode":
        victim, into = get_preset_key(second), first
    else:
        victim, into = next(key for key in require_canonical_default(SECTION)
                            if ROOT.slice_of_key(key) == second), first
    broken = dataclasses.replace(ROOT, slice_of_key=lambda key: into if key == victim else ROOT.slice_of_key(key))
    errors = _partition_errors(broken)
    assert errors and all(victim in error for error in errors), errors


# --- split and join ---------------------------------------------------------------------------------------------------

def _frozen_profile_section(tmp_path) -> dict:
    shutil.copytree(FROZEN_PROFILE / "SRPSS", tmp_path / "SRPSS")
    manager = SettingsManager(application="Screensaver", storage_base_dir=tmp_path)
    try:
        section = manager.get("widgets")["spotify_visualizer"]
        assert isinstance(section, SlicedSection)
        return thaw(section)
    finally:
        manager.flush(timeout=5.0)


SOURCES = (*VISUALIZER_MODE_IDS, "canonical", "frozen saver profile")


@pytest.mark.parametrize("source", SOURCES)
def test_split_and_join_are_exact_inverses(source, tmp_path):
    if source == "canonical":
        flat = freeze(require_canonical_default(SECTION))
    elif source == "frozen saver profile":
        flat = freeze(_frozen_profile_section(tmp_path))
    else:
        flat = freeze(frozen_visualizer_settings(source))
    section = split_section(ROOT, flat)
    assert list(section) == list(flat) and section == flat                        # the flat view, in its order
    assert set(section.slices) == {SHARED_SLICE, *ROOT.slice_ids}
    joined = {}
    for slice_id, members in section.slices.items():
        assert isinstance(members, FrozenDict)
        for key, value in members.items():
            assert key not in joined and value is flat[key]                       # disjoint, the same objects
            assert (ROOT.slice_of_key(key) or SHARED_SLICE) == slice_id
            joined[key] = value
    assert joined == flat


# --- the store --------------------------------------------------------------------------------------------------------

@pytest.fixture
def manager(tmp_path):
    manager = SettingsManager(organization="SRPSSFocusedTests", application=f"Sliced_{uuid.uuid4().hex}",
                              storage_base_dir=tmp_path)
    yield manager
    manager.flush(timeout=5.0)


def _stored(manager) -> SlicedSection:
    section = manager._settings.peek("widgets")["spotify_visualizer"]
    assert isinstance(section, SlicedSection)
    assert section.slices == split_section(ROOT, section).slices                 # the slices agree with the view
    return section


def _write_section(manager, **changes) -> None:
    widgets = dict(manager._settings.peek("widgets"))
    widgets["spotify_visualizer"] = {**widgets["spotify_visualizer"], **changes}
    manager._settings.setValue("widgets", widgets)


def _mode_key(section: SlicedSection, mode: str) -> tuple[str, object]:
    """A key of ``mode``'s slice and a different value of the same type."""
    for key, value in section.slices[mode].items():
        if isinstance(value, bool):
            return key, not value
        if isinstance(value, (int, float)):
            return key, value + 1
    pytest.skip(f"{mode}'s slice holds no plain value to change")


def test_the_store_holds_a_sliced_section_after_a_load_a_write_and_a_replace(manager):
    _stored(manager)
    _write_section(manager, monitor="ALL" if _stored(manager)["monitor"] != "ALL" else "1")
    _stored(manager)
    manager._settings.load()
    _stored(manager)
    state = {key: manager._settings.peek(key) for key in manager._settings.allKeys()}
    widgets = thaw(state["widgets"])
    widgets["spotify_visualizer"]["enabled"] = not widgets["spotify_visualizer"]["enabled"]
    manager._settings.replace_all({**state, "widgets": widgets})
    assert _stored(manager)["enabled"] is widgets["spotify_visualizer"]["enabled"]


@pytest.mark.parametrize("mode", VISUALIZER_MODE_IDS)
def test_a_write_of_one_modes_key_keeps_every_other_slice(manager, mode):
    before = _stored(manager)
    key, value = _mode_key(before, mode)
    _write_section(manager, **{key: value})
    after = _stored(manager)
    assert after is not before and after[key] == value
    assert after.slices[mode] is not before.slices[mode]
    assert all(after.slices[other] is before.slices[other] for other in after.slices if other != mode)
    assert all(after[k] is before[k] for k in before if k != key)                # values shared, not copied


def test_a_write_of_a_shared_key_keeps_every_mode_slice(manager):
    before = _stored(manager)
    _write_section(manager, enabled=not before["enabled"])
    after = _stored(manager)
    assert after.slices[SHARED_SLICE] is not before.slices[SHARED_SLICE]
    assert all(after.slices[mode] is before.slices[mode] for mode in VISUALIZER_MODE_IDS)


def test_an_unchanged_write_or_replace_keeps_the_section_itself(manager):
    before = _stored(manager)
    widgets = thaw(manager._settings.peek("widgets"))
    widgets["clock"] = {**widgets.get("clock", {}), "enabled": not widgets.get("clock", {}).get("enabled", False)}
    manager._settings.setValue("widgets", widgets)                                  # another child changed
    assert _stored(manager) is before
    state = {key: thaw(manager._settings.peek(key)) for key in manager._settings.allKeys()}
    manager._settings.replace_all(state)                                            # a plain copy of the state
    assert _stored(manager) is before


def test_a_replace_that_changes_one_mode_keeps_every_other_slice(manager):
    before = _stored(manager)
    mode = VISUALIZER_MODE_IDS[-1]
    key, value = _mode_key(before, mode)
    state = {key_: thaw(manager._settings.peek(key_)) for key_ in manager._settings.allKeys()}
    state["widgets"]["spotify_visualizer"][key] = value
    manager._settings.replace_all(state)
    after = _stored(manager)
    assert after.slices[mode] is not before.slices[mode]
    assert all(after.slices[other] is before.slices[other] for other in after.slices if other != mode)


def test_a_settings_manager_edit_of_one_mode_keeps_the_other_slices(manager):
    """The real write path (the normaliser between the edit and the store) keeps the identities too."""
    before = _stored(manager)
    mode = next(m for m in VISUALIZER_MODE_IDS if m != before["mode"])
    key, value = _mode_key(before, mode)
    manager.set(f"{SECTION}.{key}", value)
    after = _stored(manager)
    assert after[key] == value
    assert all(after.slices[other] is before.slices[other] for other in VISUALIZER_MODE_IDS if other != mode)


def test_the_saved_files_are_the_same_bytes_with_slicing_on_and_off(tmp_path, monkeypatch):
    """The disk image stays flat: the frozen saver profile's state, saved by a store that slices and by one that does
    not, gives every owner file the same bytes."""
    from core.settings import json_store
    shutil.copytree(FROZEN_PROFILE / "SRPSS", tmp_path / "source" / "SRPSS")
    source = JsonSettingsStore(storage_path=tmp_path / "source" / "SRPSS" / "settings_v3.json", profile="Screensaver")
    state = {key: thaw(source.peek(key)) for key in source.allKeys()}

    def saved(folder: str, sliced: bool) -> dict[str, bytes]:
        if not sliced:
            monkeypatch.setattr(json_store, "slice_stored", lambda key, old, new: new)
        store = JsonSettingsStore(storage_path=tmp_path / folder / "settings_v3.json", profile="Screensaver")
        store.replace_all(state)
        assert store.flush(timeout=10.0)
        assert isinstance(store.peek("widgets")["spotify_visualizer"], SlicedSection) is sliced
        return {path.name: path.read_bytes() for path in sorted((tmp_path / folder).iterdir()) if path.is_file()}

    with_slices, without = saved("sliced", True), saved("flat", False)
    assert len(with_slices) > 1 and any("visualizer" in name for name in with_slices)    # every owner file written
    assert with_slices == without


# --- the frozen type --------------------------------------------------------------------------------------------------

def test_a_sliced_section_is_frozen_and_behaves_as_its_flat_section_elsewhere(manager):
    section = _stored(manager)
    for mutate in (lambda: section.__setitem__("mode", "x"), lambda: section.pop("mode"), section.clear,
                   lambda: section.update(mode="x"), lambda: setattr(section, "slices", FrozenDict()),
                   lambda: section.slices[SHARED_SLICE].__setitem__("mode", "x"),
                   lambda: section.slices.pop(SHARED_SLICE)):
        with pytest.raises(StoredValueReadOnly):
            mutate()
    plain = thaw(section)
    assert type(plain) is dict and plain == section and same_stored_value(section, plain)
    assert share_unchanged(section, plain) is section and freeze(section) is section
    assert type(copy.copy(section)) is dict and type(copy.deepcopy(section)) is dict
    assert json.dumps(section, sort_keys=True) == json.dumps(plain, sort_keys=True)
    restored = pickle.loads(pickle.dumps(section))
    assert type(restored) is FrozenDict and restored == section                   # pickles as the flat section


# --- the mechanism is generic -----------------------------------------------------------------------------------------

class _ThingShared:
    """The shared slice's model: its keys as they are, plus the sum of the member slices it declares it reads."""

    @staticmethod
    def normalize_slice(values, members, *, scale=1):
        return {**values, "total": scale * sum(v for members_of in (members["a"], members["b"])
                                               for v in members_of.values())}


class _ThingMember:
    """A member slice's model: its numbers doubled, plus the shared total it reads."""

    @staticmethod
    def normalize_slice(values, shared):
        return {key: 2 * value + shared["total"] for key, value in values.items()}


_THING = SlicedRoot(path=("widgets", "thing"), slice_ids=("a", "b"),
                    slice_of_key=lambda key: key.partition("_")[0] if key.partition("_")[0] in ("a", "b") else None,
                    slice_model=lambda slice_id: _ThingShared if slice_id == SHARED_SLICE else _ThingMember)


def test_a_root_that_is_not_the_visualizer_is_normalised_slice_by_slice_through_its_models():
    """The mechanism knows no slice: the shared model normalises first (reading the members it declares, with the
    caller's options), each member then alone against the canonical shared slice; the join, shared keys first."""
    joined = sliced_roots.normalize_sliced_section(_THING, {"b_y": 2, "a_x": 1, "z": 0}, scale=10)
    assert joined == {"z": 0, "total": 30, "a_x": 32, "b_y": 34}
    assert list(joined) == ["z", "total", "a_x", "b_y"]


def test_a_root_that_is_not_the_visualizer_is_split_and_shared_by_the_same_mechanism():
    flat = freeze({"a_x": 1, "b_y": [2], "shared": {"z": 3}, "a_w": 4})
    first = split_section(_THING, flat)
    assert dict(first.slices["a"]) == {"a_x": 1, "a_w": 4} and dict(first.slices[SHARED_SLICE]) == {"shared": {"z": 3}}
    second = split_section(_THING, share_unchanged(first, {**thaw(flat), "a_x": 5}), first)
    assert second.slices["a"] is not first.slices["a"]
    assert second.slices["b"] is first.slices["b"] and second.slices[SHARED_SLICE] is first.slices[SHARED_SLICE]


def test_the_store_slices_any_declared_root(tmp_path, monkeypatch):
    monkeypatch.setattr(sliced_roots, "_ROOTS", {"widgets": (_THING,)})
    store = JsonSettingsStore(storage_path=tmp_path / "settings_v3.json", profile="SlicedRootsTest")
    store.setValue("widgets", {"thing": {"a_x": 1, "b_y": 2}, "clock": {"enabled": True}})
    first = store.peek("widgets")["thing"]
    assert isinstance(first, SlicedSection) and set(first.slices) == {SHARED_SLICE, "a", "b"}
    store.setValue("widgets", {"thing": {"a_x": 1, "b_y": 3}, "clock": {"enabled": True}})
    second = store.peek("widgets")["thing"]
    assert second.slices["a"] is first.slices["a"] and second.slices["b"] is not first.slices["b"]
    assert slice_stored("display", None, freeze({"thing": {}})) == {"thing": {}}  # an undeclared key is untouched


def test_the_mechanism_imports_nothing_but_the_frozen_types():
    tree = ast.parse(Path(sliced_roots.__file__).read_text(encoding="utf-8"))
    imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} | {
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert {name for name in imported if name and name.startswith("core")} == {"core.settings.stored_values"}
