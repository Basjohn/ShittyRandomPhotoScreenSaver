"""The transitions' keyed pictures (tools/visualizer_replay/transition_keys.py): every transition has one, the store is
whole, and it was held against the shaders and the core of today. Nothing is drawn here."""
from __future__ import annotations

from rendering.transition_registry import iter_transition_descriptors
from tools.visualizer_replay import transition_keys as tk


def test_every_transition_has_a_key_and_the_store_is_whole():
    store = tk.stored(tk.STORE)
    assert {tk.transition_of(key) for key in tk.KEYS} == {item.stable_id for item in iter_transition_descriptors()}
    assert set(store["entries"]) == set(tk.KEYS), "take the new key: transition_keys.py take KEY --why"
    for key, entry in store["entries"].items():
        assert len(entry["pictures"]) == len(store["points"]) and entry["why"], key
        assert {"to"} <= set(store["parameters"][tk.transition_of(key)]), key


def test_a_variant_shows_what_it_names():
    pictures = {key: tuple(entry["pictures"]) for key, entry in tk.stored(tk.STORE)["entries"].items()}
    assert len(set(pictures.values())) == len(pictures), "two keys hold the same pictures: one of them protects nothing"


def test_the_store_was_held_against_todays_shaders_and_core():
    assert tk.stored(tk.STORE)["packs"] == tk.packs_sum(), (
        "a transition's shaders or the core changed: python tools/visualizer_replay/transition_keys.py check (seconds). "
        "Meant to change the look? Then first: take the changed keys, with --why")
