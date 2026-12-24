"""A stored preset choice names the preset, so an update that adds, inserts or reorders presets never moves it.

Contract (``Docs/Architecture/Persisted_Input_Compatibility.md``, "Visualizer preset references"): every writer of the
choice stores the preset's identity with its slot (``visualizer_preset_indices.preset_choice``), Custom as "Custom", and
the next start finds it in whatever catalogue it loads. What nobody chose is the mode's first preset, whichever stands
there. Presets here are synthetic: a temporary folder of this file's own, never the shipped ones.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.settings import visualizer_preset_indices as indices
from core.settings import visualizer_presets as vp
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import thaw
from core.settings.visualizer_mode_registry import get_preset_key, get_visualizer_mode_descriptor
from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY, preset_identity, preset_reference, with_section_edits
from core.settings.visualizer_runtime_preset_cycle import resolve_visualizer_runtime_preset
from ui.tabs.media.visualizer_mode_binding import collect_visualizer_preset_indices

pytestmark = pytest.mark.usefixtures("native_core")

MODE = "bubble"
KEY = "bubble_bar_count"                      # any setting of the mode: only which values play is asked
CUSTOM_VALUE = 21
SECTION = "widgets.spotify_visualizer"


@pytest.fixture(autouse=True)
def _restore_registry():
    registries = (vp._PRESETS, vp._PRESET_SOURCE_PATHS, vp._PRESET_SOURCE_SLOTS, vp._LOADED_SOURCE_PATHS,
                  vp._LOADED_FOLDER_STATE)
    originals = [dict(registry) for registry in registries]
    yield
    for registry, original in zip(registries, originals):
        registry.clear()
        registry.update(original)


@pytest.fixture
def shipped(tmp_path, monkeypatch):
    """``shipped("One", "Two")``: the mode's catalogue is now those presets in that order, as an update leaves it."""
    root = tmp_path / "presets"
    monkeypatch.setattr(vp, "_presets_root", lambda: root)
    monkeypatch.setattr(vp, "_snapshot_presets_root", lambda: tmp_path / "no_overrides")

    def ship(*titles: str) -> None:
        folder = root / MODE
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.json"):
            old.unlink()
        for slot, title in enumerate(titles, start=1):
            (folder / f"preset_{slot}_{title.lower().replace(' ', '_')}.json").write_text(json.dumps(
                {"mode": MODE, "preset_index": slot - 1, "settings": {KEY: 30 + len(title)}}), encoding="utf-8")
        vp.reload_presets(MODE)
        assert _titles() == [*(title.title() for title in titles), "Custom"]
    return ship


def _titles() -> list[str]:
    return [preset_identity(name) for name in vp.get_preset_names(MODE)]


def _start(tmp_path: Path) -> SettingsManager:
    """The profile as a start of the application loads it."""
    return SettingsManager(organization="SRPSSFocusedTests", application="StoredPresetChoice",
                           storage_base_dir=tmp_path / "profile")


def _on_custom(tmp_path: Path) -> SettingsManager:
    """A profile whose Custom slot holds a value of its own, on preset 1."""
    manager = _start(tmp_path)
    entry = vp.build_normalized_custom_snapshot(MODE, {**manager.get(SECTION), KEY: CUSTOM_VALUE})
    manager.set(vp.VISUALIZER_CUSTOM_STORAGE_KEY, {MODE: entry})
    manager.set(SECTION, {**manager.get(SECTION), "mode": MODE})
    return manager


def _plays(manager: SettingsManager) -> tuple[str, int]:
    """The preset that plays and the value it plays with."""
    active = vp.resolve_visualizer_activation_payload(manager.get(SECTION), mode=MODE)
    return preset_identity(active.preset_name), active.resolved_config[KEY]


def _choose_on_the_settings_page(manager: SettingsManager, index: int) -> None:
    """The page's save: the slider's slot collected, merged over the stored section and written."""
    descriptor = get_visualizer_mode_descriptor(MODE)

    class Slider:
        preset_index = staticmethod(lambda: index)
        preset_names = staticmethod(lambda: vp.get_preset_names(MODE))

    tab = type("Tab", (), {descriptor.preset_slider_attr: Slider})()
    edits: dict = {"mode": MODE}
    collect_visualizer_preset_indices(tab, edits)
    widgets = dict(manager.get("widgets"))
    widgets["spotify_visualizer"] = with_section_edits(widgets["spotify_visualizer"], edits)
    manager.set("widgets", widgets)


def _choose_in_the_saver(manager: SettingsManager, index: int) -> None:
    target = resolve_visualizer_runtime_preset(
        manager.get(SECTION), manager.get(vp.VISUALIZER_CUSTOM_STORAGE_KEY), mode=MODE, index=index,
        normalize_section=manager.prepare_visualizer_section_for_write)
    manager.replace_visualizer_runtime_preset_state(target.visualizer_config, target.custom_presets)


def _choose_with_the_preset_switch(manager: SettingsManager, index: int) -> None:
    section = manager.get(SECTION)
    cache = manager.get(vp.VISUALIZER_CUSTOM_STORAGE_KEY)
    selection = vp.select_visualizer_preset(MODE, index, section, custom_entry=cache.get(MODE),
                                            source_index=vp.get_active_preset_index(manager, MODE))
    widgets = dict(manager.get("widgets"))
    widgets["spotify_visualizer"] = selection.config
    manager.set("widgets", widgets)


WRITERS = {"settings page": _choose_on_the_settings_page, "saver": _choose_in_the_saver,
           "preset switch": _choose_with_the_preset_switch}

UPDATES = {
    "one more at the end": ("one", "two", "three", "four"),
    "one inserted first": ("new", "one", "two", "three"),
    "one inserted in the middle": ("one", "new", "two", "three"),
    "reordered": ("three", "one", "two"),
    "fewer": ("two",),
}


@pytest.mark.parametrize("update", UPDATES)
@pytest.mark.parametrize("writer", [name for name in WRITERS if name != "settings page"])
def test_custom_is_still_custom_after_an_update(tmp_path, shipped, writer, update):
    shipped("one", "two", "three")
    manager = _on_custom(tmp_path)
    WRITERS[writer](manager, vp.get_custom_preset_index(MODE))
    assert _plays(manager) == ("Custom", CUSTOM_VALUE)
    assert manager.flush(timeout=5.0)

    shipped(*UPDATES[update])
    assert _plays(_start(tmp_path)) == ("Custom", CUSTOM_VALUE)


@pytest.mark.parametrize("update", UPDATES)
@pytest.mark.parametrize("writer", WRITERS)
def test_a_chosen_preset_is_the_same_preset_after_an_update(tmp_path, shipped, writer, update):
    shipped("one", "two", "three")
    manager = _on_custom(tmp_path)
    WRITERS[writer](manager, _titles().index("Two"))
    before = _plays(manager)
    assert before[0] == "Two" and manager.flush(timeout=5.0)

    shipped(*UPDATES[update])
    assert _plays(_start(tmp_path)) == before


@pytest.mark.parametrize("writer", WRITERS)
@pytest.mark.parametrize("held", ["Custom", "Two"])
def test_a_preset_added_while_running_can_be_chosen_in_the_slot_the_old_choice_had(tmp_path, shipped, writer, held):
    """A preset saved or imported while Settings is open takes the slot the stored choice was written with. Choosing it
    chooses it: the old choice's name no longer speaks for that slot."""
    shipped("one", "two", "three")
    manager = _on_custom(tmp_path)
    slot = _titles().index(held)
    _choose_with_the_preset_switch(manager, slot)
    titles = ["one", "two", "three"]
    shipped(*titles[:slot], "new", *titles[slot:])
    assert _plays(manager)[0] == held                     # nothing chosen yet: the stored choice stands

    WRITERS[writer](manager, slot)
    assert _plays(manager)[0] == "New"
    assert manager.flush(timeout=5.0)
    assert _plays(_start(tmp_path))[0] == "New"


def test_an_older_builds_choice_wins_over_the_reference_it_did_not_write(tmp_path, shipped):
    """A build before the references stores the slot alone and leaves the reference as it was: a slot that is not the
    reference's is that build's choice."""
    shipped("one", "two", "three")
    manager = _on_custom(tmp_path)
    _choose_with_the_preset_switch(manager, 0)
    section = {**thaw(manager.get(SECTION)), get_preset_key(MODE): _titles().index("Two")}
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    manager._settings.sync()
    assert manager.flush(timeout=5.0)
    reloaded = _start(tmp_path)
    assert _plays(reloaded)[0] == "Two"
    assert reloaded.get(SECTION)[PRESET_REFERENCES_KEY][MODE]["preset"] == "Two"


# ------------------------------------------------------------------------------- the default preset
@pytest.mark.parametrize("titles", (("one", "two"), ("two", "one"), ("new", "one", "two")))
def test_a_new_profile_and_a_reset_start_on_the_first_preset_whichever_that_is(tmp_path, shipped, titles):
    """24 Dec: the default named its preset, so after a swap new profiles went on starting on the one that had left first
    place."""
    shipped(*titles)
    first, last = titles[0].title(), titles[-1].title()
    manager = _start(tmp_path)
    assert _plays(manager)[0] == first
    for reset in (manager.reset_visualizers_to_defaults, manager.reset_to_defaults):
        _choose_on_the_settings_page(manager, _titles().index(last))
        assert _plays(manager)[0] == last
        reset()
        assert _plays(manager)[0] == first


def test_a_profile_left_on_the_default_keeps_its_preset_after_a_swap(tmp_path, shipped):
    shipped("one", "two")
    manager = _start(tmp_path)
    assert _plays(manager)[0] == "One" and manager.flush(timeout=5.0)
    shipped("two", "one")
    reloaded = _start(tmp_path)
    assert _plays(reloaded)[0] == "One"
    assert reloaded.get(SECTION)[PRESET_REFERENCES_KEY][MODE]["preset"] == "One"


def _forget_the_choice(manager: SettingsManager) -> dict:
    section = thaw(manager.get(SECTION))
    del section[get_preset_key(MODE)]
    section[PRESET_REFERENCES_KEY].pop(MODE, None)
    return section


def test_a_mode_an_older_profile_does_not_know_starts_on_its_first_preset(tmp_path, shipped):
    shipped("two", "one")
    manager = _start(tmp_path)
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": _forget_the_choice(manager)})
    manager._settings.sync()
    assert manager.flush(timeout=5.0)
    assert _plays(_start(tmp_path))[0] == "Two"


def test_a_default_that_names_a_preset_is_filled_in_with_its_name_and_follows_it(tmp_path, shipped, monkeypatch):
    """The Defaults editor may still start a mode on another preset than its first."""
    shipped("one", "two", "three")
    section = _forget_the_choice(_start(tmp_path))
    real, named = require_canonical_default, {MODE: preset_reference(MODE, 1)}
    monkeypatch.setattr(indices, "require_canonical_default", lambda key: named if key.endswith(PRESET_REFERENCES_KEY)
                        else 1 if key.endswith(get_preset_key(MODE)) else real(key))
    for titles in (("one", "two", "three"), ("three", "one", "two")):
        shipped(*titles)
        filled = indices.repair_preset_references(indices.with_default_choices(section))
        assert filled[get_preset_key(MODE)] == titles.index("two")


def test_a_default_does_not_rename_an_older_profiles_slot(tmp_path, shipped):
    """A profile from before the names holds a slot alone: the slot stays its choice."""
    shipped("one", "two", "three")
    manager = _start(tmp_path)
    _written_by_an_older_build(manager, 1)
    assert _plays(_start(tmp_path))[0] == "Two"


# ------------------------------------------------------------- profiles from before the names (5.1.3 and older)
def _written_by_an_older_build(manager: SettingsManager, slot: int) -> None:
    """The stored section with the choice as a slot alone, as a build before 12 Nov 2026 left it."""
    section = {**thaw(manager.get(SECTION)), get_preset_key(MODE): slot}
    section.pop(PRESET_REFERENCES_KEY)
    manager._settings.setValue("widgets", {**manager.get("widgets"), "spotify_visualizer": section})
    manager._settings.sync()
    assert manager.flush(timeout=5.0)


def test_an_older_profile_on_custom_is_known_by_its_values(tmp_path, shipped):
    shipped("one", "two", "three")
    manager = _on_custom(tmp_path)
    slot = vp.get_custom_preset_index(MODE)
    _choose_with_the_preset_switch(manager, slot)
    _written_by_an_older_build(manager, slot)

    shipped("one", "two", "three", "four")
    reloaded = _start(tmp_path)
    assert _plays(reloaded) == ("Custom", CUSTOM_VALUE)
    assert reloaded.get(SECTION)[PRESET_REFERENCES_KEY][MODE]["preset"] == "Custom"


def test_an_older_profile_on_a_preset_keeps_its_slot(tmp_path, shipped):
    """What its slot was called is not known, so nothing is guessed from it, and a Custom slot it also holds is no
    reason to leave the preset."""
    shipped("one", "two", "three")
    manager = _on_custom(tmp_path)
    slot = _titles().index("Two")
    _choose_with_the_preset_switch(manager, slot)
    _written_by_an_older_build(manager, slot)

    shipped("one", "two", "three", "four")
    reloaded = _start(tmp_path)
    assert _plays(reloaded)[0] == "Two"
    assert reloaded.get(vp.VISUALIZER_CUSTOM_STORAGE_KEY)[MODE][KEY] == CUSTOM_VALUE


def test_an_older_settings_export_on_custom_is_known_by_its_values(tmp_path, shipped):
    from core.settings.sst_io import normalize_sst_snapshot

    shipped("one", "two", "three")
    manager = _on_custom(tmp_path)
    slot = vp.get_custom_preset_index(MODE)
    _choose_with_the_preset_switch(manager, slot)
    section = {**thaw(manager.get(SECTION)), get_preset_key(MODE): slot}
    section.pop(PRESET_REFERENCES_KEY)
    export = {"widgets": {"spotify_visualizer": section},
              "visualizer_custom_presets": thaw(manager.get(vp.VISUALIZER_CUSTOM_STORAGE_KEY))}

    shipped("one", "two", "three", "four")
    imported = normalize_sst_snapshot(export)["widgets"]["spotify_visualizer"]
    active = vp.resolve_visualizer_activation_payload(imported, mode=MODE)
    assert active.is_custom and active.resolved_config[KEY] == CUSTOM_VALUE
