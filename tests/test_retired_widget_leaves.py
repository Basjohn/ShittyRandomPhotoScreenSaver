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
from core.settings.surface_materials import SURFACE_MATERIALS
from rendering.quick.widgets.surface_material import resolve_media_controls_surface_mode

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


def test_a_layout_of_the_first_format_still_resets_the_faces_of_every_clock():
    """It could not store them; that it knew Clock 2 showed by the look which goes."""
    then = {"enabled": True, "position": "Top Left", "display_mode": "digital"}
    widgets = {**deepcopy(DEFAULT_SETTINGS["widgets"]), "layout_slots": {"slots": {
        "1": {"version": 1, "widgets": {name: dict(then) for name in ("clock", "clock2")}}}}}
    for name in ("clock", "clock2", "clock3"):
        widgets[name]["display_mode_overrides"] = {"serial:A": "analog"}
    loaded = apply_layout_slot(drop_retired_widget_leaves(widgets)[0], "1")
    assert [bool(loaded[name].get("display_mode_overrides")) for name in ("clock", "clock2", "clock3")] == [False, False, True]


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


# The Media bar's surface: the one of them that says something ----------------------------------------------------------

THEN, NOW = "controls_surface_material", "media_controls_surface_mode"


def _older_bar(said, now=None) -> dict:
    """An older profile: no present key unless ``now`` says one, and a layout that somebody wrote the older one into."""
    widgets = deepcopy(DEFAULT_SETTINGS["widgets"])
    del widgets["global"][NOW]
    if now is not None:
        widgets["global"][NOW] = now
    if said is not None:
        widgets["media"][THEN] = said
    widgets["layout_slots"] = save_layout_slot(widgets, "1")["layout_slots"]
    widgets["layout_slots"]["slots"]["1"]["widgets"]["media"][THEN] = "normal"
    return widgets


def _drawn_then(widgets) -> str:
    """The bar's surface as it was read while both keys were: the present key, else the older one."""
    said = str(widgets["global"].get(NOW, widgets["media"].get(THEN, "inherit")) or "inherit").strip().lower()
    said = "normal" if said == "flat" else said
    return said if said in SURFACE_MATERIALS else "inherit"


BARS = [(None, None), ("normal", None), ("flat", None), (" Normal ", None), ("glass", None), ("inherit", None),
        ("of another version", None), (None, "glass"), ("normal", "inherit"), ("inherit", "normal"), ("normal", "mica")]


@pytest.mark.parametrize("said, now", BARS)
def test_the_older_choice_of_the_bars_surface_is_kept_at_the_load_and_moved_once(tmp_path, said, now):
    older, name = _older_bar(said, now), f"bar_{uuid.uuid4().hex}"
    manager = _load(tmp_path, name)
    manager._settings.setValue("widgets", older)
    assert manager._settings.sync(wait=True)

    manager = _load(tmp_path, name)
    widgets = manager.get("widgets")
    seen = _drawn_then(older)
    assert resolve_media_controls_surface_mode(widgets) == seen == widgets["global"][NOW]
    assert THEN not in widgets["media"] and _held(widgets["layout_slots"]["slots"]["1"]["widgets"]) == set()
    loaded = apply_layout_slot(widgets, "1")                    # a layout never said what surface the bar has
    assert resolve_media_controls_surface_mode(loaded) == seen and THEN not in loaded["media"]
    assert manager.flush(timeout=5.0)

    other = "glass" if seen != "glass" else "inherit"           # chosen now: no later start gives the older one back
    manager.set(f"widgets.global.{NOW}", other)
    assert manager.flush(timeout=5.0)
    assert _load(tmp_path, name).get(f"widgets.global.{NOW}") == other


@pytest.mark.parametrize("merge", (True, False))
@pytest.mark.parametrize("said, now", BARS)
def test_an_older_settings_file_says_the_bars_surface_as_it_did(tmp_path, said, now, merge):
    older = _older_bar(said, now)
    path = tmp_path / "older.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": {"widgets": older}}), encoding="utf-8")
    manager = _load(tmp_path, f"bar_{uuid.uuid4().hex}")
    assert import_from_sst(manager, str(path), merge=merge) is True
    widgets = manager.get("widgets")
    assert resolve_media_controls_surface_mode(widgets) == _drawn_then(older) and THEN not in widgets["media"]


def test_a_file_that_says_nothing_of_the_bar_leaves_the_users_choice(tmp_path):
    path = tmp_path / "part.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": {"widgets": {"media": {THEN: "inherit"}}}}),
                    encoding="utf-8")
    manager = _load(tmp_path, f"bar_{uuid.uuid4().hex}")
    manager.set(f"widgets.global.{NOW}", "glass")
    assert import_from_sst(manager, str(path), merge=True) is True
    assert manager.get(f"widgets.global.{NOW}") == "glass"


def test_reddit_2_keeps_its_own_and_loses_what_its_page_says_it_inherits():
    own = {"subreddit": "cats", "limit": 9, "enabled": True, "margin": 44}
    stored = {**own, "bg_color": [1, 2, 3, 4], "show_background": False, "font_size": 40, "provider": "html", "show_separators": False}
    kept, changed = drop_retired_widget_leaves(
        {"reddit2": stored, "layout_slots": {"slots": {"1": {"widgets": {"reddit2": stored}}}}})
    assert changed and kept["reddit2"] == own and kept["layout_slots"]["slots"]["1"]["widgets"]["reddit2"] == own
