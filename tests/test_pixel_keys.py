"""The keyed pixel proofs (tools/visualizer_replay/pixel_keys.py): what is stored is whole, shows what it names, and was
held against the shaders and the core of today. Nothing is drawn here."""
from __future__ import annotations

import numpy as np
import pytest

from tools.visualizer_replay import pixel_keys as pk

STORED = [mode for mode in pk.FEATURES if pk.path_of(mode).is_file()]


def test_one_changed_pixel_moves_the_one_part_it_lies_in():
    rows = np.zeros((90, 160, 4), np.uint8)
    before = pk.picture_sums(rows)
    assert len(before) == 8 * pk.PARTS[0] * pk.PARTS[1]
    rows[89, 159, 2] = 1
    assert pk.moved_parts(before, pk.picture_sums(rows)) == [(pk.PARTS[0] - 1, pk.PARTS[1] - 1)]
    rows[89, 159, 2] = 0
    rows[0, 0, 3] = 9                                           # what covers the card is no colour of the picture
    assert pk.moved_parts(before, pk.picture_sums(rows)) == []


@pytest.mark.parametrize("mode", pk.FEATURES)
def test_every_switch_with_settings_of_its_own_has_a_key(mode):
    from core.settings.visualizer_mode_settings import Toggle, require_mode_settings

    controls = require_mode_settings(mode).controls
    asked = set()
    for control in controls:
        when = getattr(control, "enabled_when", None) or ()
        asked |= {key for key, value in ((when,) if when and isinstance(when[0], str) else when) if value is True}
    switches = {control.key for control in controls if isinstance(control, Toggle)} & asked
    keyed = {name for key in pk.FEATURES[mode].values() for name in key.off}
    assert switches - keyed - set(pk.NOT_IN_A_PICTURE) == set(), "give the new feature its key in FEATURES and take it"


@pytest.mark.parametrize("mode", pk.FEATURES)
def test_a_key_turns_on_its_own_feature_and_what_it_stands_under(mode):
    bare, table = pk.entry_settings(mode, pk.BARE), pk.FEATURES[mode]
    assert all(bare[name] == value for key in table.values() for name, value in key.off.items())
    for feature, key in table.items():
        settings = pk.entry_settings(mode, feature)
        assert key.size or any(settings[name] != value for name, value in key.off.items()), feature
        allowed, at = set(), feature
        while at != pk.BARE:
            allowed |= {*table[at].off, *table[at].on}
            at = table[at].under
        assert {name for name in settings if settings[name] != bare[name]} <= allowed, feature


def test_a_setting_newer_than_an_entry_stays_off_in_it():
    mode = "shockwave_grid"
    known = [key for key in pk.mode_keys(mode) if key != "shockwave_grid_nebula_enabled"]
    assert pk.entry_settings(mode, pk.ALL)["shockwave_grid_nebula_enabled"] is True
    assert pk.entry_settings(mode, pk.ALL, known)["shockwave_grid_nebula_enabled"] is False


@pytest.mark.parametrize("mode", STORED)
def test_a_stored_proof_is_whole_and_shows_what_it_names(mode):
    store = pk.stored(mode)
    assert set(store["entries"]) == {pk.BARE, *pk.FEATURES[mode], pk.ALL}, "take the new key, or drop the one that is gone"
    for name, entry in store["entries"].items():
        assert len(entry["pictures"]) == len(store["music"][2]) and entry["why"], name
        assert 0 < entry["settings"] <= len(store["settings"]), name
    assert pk.unseen(mode, store) == []


@pytest.mark.parametrize("mode", STORED)
def test_a_stored_proof_was_held_against_todays_shaders_and_core(mode):
    assert pk.stored(mode)["packs"] == pk.packs_sum(mode), (
        f"the shaders or the core changed: python tools/visualizer_replay/pixel_keys.py check {mode} (under a minute). "
        "Meant to change the look? Then first: take the changed feature's key, and all, with --why")
