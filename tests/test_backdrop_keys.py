"""The backdrop pyramid's keyed levels (tools/visualizer_replay/backdrop_keys.py): each is its own picture, and the store
was held against the shaders and the core of today. Nothing is drawn here."""
from __future__ import annotations

from tools.visualizer_replay import backdrop_keys as bk


def test_every_level_has_a_key_of_its_own():
    entries = bk.stored(bk.STORE)["entries"]
    assert entries and all(entry["why"] and len(entry["pictures"]) == 1 for entry in entries.values())
    sums = [entry["pictures"][0] for entry in entries.values()]
    assert len(set(sums)) == len(sums), "two levels hold the same picture: one of them protects nothing"
    for name, entry in entries.items():
        parts = {entry["pictures"][0][8 * k:8 * k + 8] for k in range(bk.PARTS[0] * bk.PARTS[1])}
        assert len(parts) > 1, f"{name} is one plain colour: its key protects nothing"


def test_the_store_was_held_against_todays_shaders_and_core():
    assert bk.stored(bk.STORE)["packs"] == bk.packs_sum(), (
        "the pyramid's shaders or its code changed: build the core, then python tools/visualizer_replay/backdrop_keys.py "
        "check (seconds). Meant to change the look? Then take, with --why")
