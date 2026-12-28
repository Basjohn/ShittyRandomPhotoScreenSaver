"""Stored widget settings that nothing reads go from an older profile, a settings file and every stored layout, once
(``core/settings/retired_widget_leaves.py``)."""
from __future__ import annotations

import json
import uuid
from copy import deepcopy

import pytest

from core.settings.default_settings import DEFAULT_SETTINGS
from core.settings.layout_slots import apply_layout_slot, save_layout_slot
from core.settings.retired_widget_leaves import RETIRED_WIDGET_LEAVES, drop_retired_widget_leaves
from core.settings.settings_manager import SettingsManager
from core.settings.sst_io import import_from_sst

HELD = {(name, key) for name, retired in RETIRED_WIDGET_LEAVES.items() for key in retired}


def _held(widgets) -> set[tuple[str, str]]:
    return {(name, key) for name, key in HELD if key in widgets.get(name, {})}


def _older() -> dict:
    """A ``widgets`` root as an older version stored it, with one layout saved by it."""
    widgets = deepcopy(DEFAULT_SETTINGS["widgets"])
    for name, key in HELD:
        widgets[name][key] = 390
    widgets["friend_pulse"]["preferred_width"] = 612           # this one is read, and stays
    widgets["layout_slots"] = save_layout_slot(widgets, "1")["layout_slots"]
    slot = widgets["layout_slots"]["slots"]["1"]["widgets"]
    for name, key in HELD:
        slot[name][key] = 391
    return widgets


def _load(tmp_path, name) -> SettingsManager:
    return SettingsManager(organization="Test", application=name, storage_base_dir=tmp_path)


def test_no_default_brings_one_back():
    assert _held(DEFAULT_SETTINGS["widgets"]) == set()


def test_they_go_and_everything_else_stays():
    older = _older()
    assert _held(older) == HELD
    kept = deepcopy(older)
    current, changed = drop_retired_widget_leaves(older)
    assert changed and older == kept                            # the stored value itself is never changed
    for name, key in HELD:
        del kept[name][key], kept["layout_slots"]["slots"]["1"]["widgets"][name][key]
    assert current == kept
    assert drop_retired_widget_leaves(current) == (current, False)


@pytest.mark.parametrize("widgets", (
    {}, {"clock": None, "layout_slots": None}, {"clock": "broken", "layout_slots": {"slots": []}},
    {"layout_slots": {"slots": {"1": None, "2": {"widgets": 3}, "3": {}}}}))
def test_what_is_not_a_profile_of_ours_is_left_alone(widgets):
    assert drop_retired_widget_leaves(widgets) == (widgets, False)


def test_an_older_profile_loses_them_at_its_load_and_once(tmp_path):
    name = f"retired_{uuid.uuid4().hex}"
    manager = _load(tmp_path, name)
    manager._settings.setValue("widgets", _older())             # past every guard, as another version wrote it
    assert manager._settings.sync(wait=True)

    manager = _load(tmp_path, name)
    widgets = manager.get("widgets")
    assert _held(widgets) == set() and widgets["friend_pulse"]["preferred_width"] == 612
    assert _held(apply_layout_slot(widgets, "1")) == set()      # and the layout it saved brings none back
    assert manager.flush(timeout=5.0)

    before = {path: path.read_bytes() for path in tmp_path.rglob("*.json")}
    manager = _load(tmp_path, name)
    assert manager.flush(timeout=5.0)
    assert {path: path.read_bytes() for path in tmp_path.rglob("*.json")} == before


@pytest.mark.parametrize("merge", (True, False))
def test_an_older_settings_file_brings_none(tmp_path, merge):
    path = tmp_path / "older.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": {"widgets": _older()}}), encoding="utf-8")
    manager = _load(tmp_path, f"retired_{uuid.uuid4().hex}")
    assert import_from_sst(manager, str(path), merge=merge) is True
    widgets = manager.get("widgets")
    assert widgets["friend_pulse"]["preferred_width"] == 612
    assert _held(widgets) == set() and _held(widgets["layout_slots"]["slots"]["1"]["widgets"]) == set()
