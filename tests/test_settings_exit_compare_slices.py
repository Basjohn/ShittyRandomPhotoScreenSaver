"""Settings proposal 2 step 2: the Settings exit's classifier compares only the Visualizer slices a write changed, and
asks the slice owner (``visualizer_setting_slice``) which mode a leaf belongs to.

Behaviour, never exact values: a mode leaf is moved from whatever it holds, the classification is the same as a
compare over every leaf, and the counted compare looks only at the changed slices' leaves. The control compares two
plain copies of the same sections (no slices), which looks at every leaf.
"""
from __future__ import annotations

from core.settings.sliced_roots import keys_of_changed_slices
from core.settings.stored_values import SlicedSection, same_stored_value
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    iter_all_visualizer_mode_descriptors,
    visualizer_setting_slice,
)
from engine import settings_live_apply as live

_ROOT = "widgets.spotify_visualizer"


def _a_moved_mode_leaf(section):
    """A bool leaf of some mode's slice and its other value."""
    for mode_id, values in section.slices.items():
        for key, value in values.items():
            if type(value) is bool:
                return mode_id, key, not value
    raise AssertionError("no mode slice holds a bool leaf")


def _counting(monkeypatch):
    calls = []

    def counted(a, b):
        calls.append(1)
        return same_stored_value(a, b)

    monkeypatch.setattr(live, "same_stored_value", counted)
    return calls


def _one_mode_edit(settings_manager):
    before = settings_manager.peek_store_key(_ROOT)
    assert isinstance(before, SlicedSection)
    mode_id, key, moved = _a_moved_mode_leaf(before)
    settings_manager.set(f"{_ROOT}.{key}", moved)
    after = settings_manager.peek_store_key(_ROOT)
    assert isinstance(after, SlicedSection)
    return before, after, mode_id, key


def test_a_mode_edit_compares_only_the_changed_slices_and_finds_the_same_leaves(settings_manager, monkeypatch):
    before, after, mode_id, key = _one_mode_edit(settings_manager)
    every_leaf = set(before) | set(after)
    reference = sorted(name for name in every_leaf if not same_stored_value(before.get(name), after.get(name)))
    assert key in reference

    calls = _counting(monkeypatch)
    leaves = live._changed_leaves(_ROOT, before, after)

    assert leaves == reference
    looked_at = keys_of_changed_slices(before, after)
    assert key in looked_at
    assert len(calls) <= len(looked_at) < len(every_leaf)
    assert after.slices[mode_id] is not before.slices[mode_id]
    unchanged = [slice_id for slice_id in VISUALIZER_MODE_IDS
                 if slice_id != mode_id and after.slices[slice_id] is before.slices[slice_id]]
    assert unchanged, "the store kept no other mode's slice"
    assert not looked_at & {name for slice_id in unchanged for name in after.slices[slice_id]}


def test_control_plain_copies_of_the_same_sections_compare_every_leaf(settings_manager, monkeypatch):
    before, after, _mode_id, key = _one_mode_edit(settings_manager)
    plain_before, plain_after = dict(before), dict(after)

    calls = _counting(monkeypatch)
    leaves = live._changed_leaves(_ROOT, plain_before, plain_after)

    assert key in leaves
    assert len(calls) == len(set(plain_before) | set(plain_after) - live.INERT_LEAVES.get(_ROOT, frozenset()))
    assert keys_of_changed_slices(plain_before, plain_after) is None


def test_the_classification_of_a_mode_edit_is_the_same_as_over_every_leaf(settings_manager):
    before, after, _mode_id, _key = _one_mode_edit(settings_manager)

    sliced = live.classify_changes({_ROOT: (before, after)})
    plain = live.classify_changes({_ROOT: (dict(before), dict(after))})

    assert sliced == plain
    assert sliced[0] is not None and sliced[0].groups


def test_the_slice_owner_answers_which_mode_a_look_leaf_belongs_to_as_the_prefixes_did(settings_manager):
    section = settings_manager.peek_store_key(_ROOT)
    descriptors = iter_all_visualizer_mode_descriptors()
    leaves = [*section, *(f"preset_{mode_id}" for mode_id in VISUALIZER_MODE_IDS), "mode", "not_a_leaf"]
    for leaf in leaves:
        for descriptor in descriptors:
            by_prefix = (leaf == f"preset_{descriptor.mode_id}"
                         or any(leaf.startswith(prefix) for prefix in descriptor.setting_prefixes))
            assert live.visualizer_leaf_belongs_to_mode(leaf, descriptor.mode_id) is by_prefix, (leaf, descriptor.mode_id)
        assert live._visualizer_look_leaf(leaf) is (visualizer_setting_slice(leaf) is not None
                                                   or leaf in {f"preset_{m}" for m in VISUALIZER_MODE_IDS})
