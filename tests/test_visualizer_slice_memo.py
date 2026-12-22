"""The slice memo (Settings_Architecture, proposals 1 and 4, step 3: ``sliced_roots.SliceMemo``).

The mechanism on a toy root (it knows no slice), then its one rule the Visualizer's models must meet:
- a section the memo gave back costs no pass; a section that changed one member slice pays that slice alone; a change
  to a key the shared model declares it reads pays the shared slice; each answer equals the reference join;
- controls: a shared model that declares no reads is never remembered; one that hides a read hands out a stale shared
  slice (so the declared reads are what keeps it right);
- another token never reuses; a token that changed during a pass labels nothing; what it hands out is frozen;
- every Visualizer mode's canonical slice is its own normalisation against any frozen fixture's shared slice (what
  lets the memo answer a member slice by its canonical form whatever the shared slice is).
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from core.settings import sliced_roots
from core.settings.sliced_roots import SHARED_SLICE, SliceMemo, SlicedRoot, normalize_sliced_section, slice_members
from core.settings.stored_values import StoredValueReadOnly, same_stored_value, thaw
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, VISUALIZER_SLICED_ROOT, is_mode_active
from tests._visualizer_frozen_settings import frozen_visualizer_settings


class _Shared:
    """The shared slice: its keys as they are, plus ``flag`` mirrored from member ``a``'s ``a_flag``."""

    @staticmethod
    def normalize_slice(values, members, *, scale=1):
        return {**values, "flag": scale * int(members["a"].get("a_flag", 0))}

    @staticmethod
    def read_keys(values):
        return (("a", "a_flag"),)


class _Member:
    """A member slice: each number clamped to 0..10, ``x`` falling back to the shared ``default_x`` (its canonical
    form holds every key, so it is its own normalisation whatever the shared slice is)."""

    @staticmethod
    def normalize_slice(values, shared):
        prefix = next(iter(values), "a_").partition("_")[0]
        out = {key: max(0, min(10, value)) for key, value in values.items()}
        out.setdefault(f"{prefix}_x", shared.get("default_x", 5))
        return out


_TOY = SlicedRoot(path=("widgets", "toy"), slice_ids=("a", "b"),
                  slice_of_key=lambda key: key.partition("_")[0] if key.partition("_")[0] in ("a", "b") else None,
                  slice_model=lambda slice_id: _Shared if slice_id == SHARED_SLICE else _Member)
_SECTION = {"default_x": 3, "a_flag": 1, "a_x": 12, "b_y": -4}


@pytest.fixture
def passes(monkeypatch):
    counted: Counter = Counter()
    original = sliced_roots._slice_pass

    def counting(root, slice_id, *args, **kwargs):
        counted[slice_id] += 1
        return original(root, slice_id, *args, **kwargs)
    monkeypatch.setattr(sliced_roots, "_slice_pass", counting)
    return counted


def _joined(slices):
    return {key: value for values in slices.values() for key, value in values.items()}


def _reference(section, **options):
    return normalize_sliced_section(_TOY, deepcopy(section), **options)


def test_a_section_given_back_costs_no_pass_and_one_changed_slice_pays_alone(passes):
    memo = SliceMemo(_TOY)
    reference = _reference(_SECTION)
    first = memo.slices(_SECTION)
    assert _joined(first) == reference
    passes.clear()
    assert _joined(memo.slices(thaw(_joined(first)))) == reference and not passes
    assert _joined(memo.slices(_SECTION)) == reference and not passes     # the input it was given
    changed = {**_SECTION, "b_y": 7}
    expected = _reference(changed)
    passes.clear()
    assert _joined(memo.slices(changed)) == expected and passes == Counter({"b": 1})
    read = {**reference, "a_flag": 0}                  # the canonical section, a read key changed
    expected = _reference(read)
    passes.clear()
    assert _joined(memo.slices(read)) == expected and passes == Counter({SHARED_SLICE: 1, "a": 1})
    passes.clear()                                     # an input form is answered only against the same shared slice
    assert _joined(memo.slices({**thaw(expected), "b_y": -4})) == expected and passes == Counter({"b": 1})
    passes.clear()
    assert _joined(memo.slices({**thaw(expected), "b_y": -4})) == expected and not passes
    expected = _reference(reference, scale=10)        # another option: the shared slice's own entry
    passes.clear()
    assert _joined(memo.slices(thaw(reference), scale=10)) == expected and passes == Counter({SHARED_SLICE: 1})


def test_remembered_slices_cost_identity_checks(passes):
    memo = SliceMemo(_TOY)
    slices = {slice_id: values for slice_id, values in SliceMemo(_TOY).slices(_SECTION).items()}
    memo.remember(slices)
    passes.clear()
    again = memo.slices(_joined(slices))
    assert not passes and all(again[slice_id] is slices[slice_id] for slice_id in slices)


def test_a_form_asked_for_again_outlives_newer_ones_nothing_asked_for(passes):
    """A preset step prepared for the next click is asked for again by its write: normalising other sections between
    the two never evicts it, under any option set its form is kept for."""
    memo = SliceMemo(_TOY, size=4, fixed_under=lambda options: () if options else ({"scale": 1},))
    kept = _joined(memo.slices(_SECTION))
    for number in range(4, 12):
        memo.slices({**_SECTION, "default_x": number, "b_y": number - 3})
        passes.clear()
        assert _joined(memo.slices(kept)) == kept and _joined(memo.slices(kept, scale=1)) == kept
        assert not passes, number


class _ListShared:
    """A shared slice whose ``levels`` list is clamped item by item (``read_keys``: none of the members)."""

    @staticmethod
    def normalize_slice(values, members):
        return {**values, "levels": [max(0, min(10, item)) for item in values.get("levels", ())]}

    @staticmethod
    def read_keys(values):
        return ()


class _ListMember:
    """A member slice whose ``<prefix>_list`` is clamped item by item."""

    @staticmethod
    def normalize_slice(values, shared):
        return {key: [max(0, min(10, item)) for item in value] for key, value in values.items()}


_LIST_TOY = SlicedRoot(path=("widgets", "toy"), slice_ids=("a",),
                       slice_of_key=lambda key: "a" if key.startswith("a_") else None,
                       slice_model=lambda slice_id: _ListShared if slice_id == SHARED_SLICE else _ListMember)


def test_a_given_slice_changed_in_place_is_normalised_again():
    """Audit of steps 2 and 3 (20 Dec): an entry keeps the slice it was given frozen, so a caller that changes its own
    list in place and asks again is answered for the values it holds now, not by the identity of the old list."""
    memo = SliceMemo(_LIST_TOY)
    given = {"levels": [1, 20], "a_list": [2, 30]}              # TEST INPUT: both need a repair
    first = memo.slices(given)
    assert list(first[SHARED_SLICE]["levels"]) == [1, 10] and list(first["a"]["a_list"]) == [2, 10]
    given["levels"][1] = -3                                      # the caller changes its own lists in place
    given["a_list"][1] = -4
    again = memo.slices(given)
    assert list(again[SHARED_SLICE]["levels"]) == [1, 0]
    assert list(again["a"]["a_list"]) == [2, 0]


def test_only_the_slices_asked_for_are_given():
    assert set(SliceMemo(_TOY).slices(_SECTION, only=("b",))) == {SHARED_SLICE, "b"}


def test_the_control_a_shared_model_that_declares_no_reads_is_never_remembered(monkeypatch, passes):
    monkeypatch.delattr(_Shared, "read_keys")
    memo = SliceMemo(_TOY)
    memo.slices(_SECTION)
    passes.clear()
    memo.slices(_SECTION)
    assert passes[SHARED_SLICE] == 1


def test_the_control_a_shared_model_that_hides_a_read_hands_out_a_stale_slice(monkeypatch):
    monkeypatch.setattr(_Shared, "read_keys", staticmethod(lambda values: ()))
    memo = SliceMemo(_TOY)
    memo.slices(_SECTION)
    read = {**_SECTION, "a_flag": 0}
    assert _joined(memo.slices(read))["flag"] != _reference(read)["flag"]


def test_another_token_never_reuses_and_a_token_changed_mid_pass_labels_nothing(passes):
    memo = SliceMemo(_TOY)
    memo.slices(_SECTION, token="one")
    passes.clear()
    memo.slices(_SECTION, token="two")
    assert passes == Counter({SHARED_SLICE: 1, "a": 1, "b": 1})
    memo.clear()
    memo.slices(_SECTION, token="one", token_now=lambda: "changed")
    passes.clear()
    memo.slices(_SECTION, token="one")
    assert passes == Counter({SHARED_SLICE: 1, "a": 1, "b": 1})


def test_what_it_hands_out_is_frozen():
    slices = SliceMemo(_TOY).slices(_SECTION)
    with pytest.raises((StoredValueReadOnly, TypeError)):
        slices["a"]["a_x"] = 0


_FROZEN = Path(__file__).parent / "fixtures" / "visualizer_frozen_settings"
_FIXTURES = sorted(path.stem for path in _FROZEN.glob("*.json") if is_mode_active(path.stem))


def _canonical_members(fixture):
    section = frozen_visualizer_settings(fixture)
    section["mode"] = fixture
    return slice_members(VISUALIZER_SLICED_ROOT, normalize_sliced_section(VISUALIZER_SLICED_ROOT, section))


@pytest.mark.parametrize("mode", VISUALIZER_MODE_IDS)
def test_a_canonical_mode_slice_is_its_own_normalisation_against_any_shared_slice(mode):
    model = VISUALIZER_SLICED_ROOT.slice_model(mode)
    canonical = {fixture: _canonical_members(fixture) for fixture in _FIXTURES}
    for own in _FIXTURES:
        for other in _FIXTURES:
            values = canonical[own][mode]
            assert same_stored_value(model.normalize_slice(values, canonical[other][SHARED_SLICE]), values), (
                own, other)


def _rainbow_modes():
    from core.settings.visualizer_mode_registry import mode_owns_setting_family
    fixtures = Path(__file__).parent / "fixtures" / "visualizer_frozen_settings"
    return tuple(mode for mode in VISUALIZER_MODE_IDS if is_mode_active(mode)
                 and mode_owns_setting_family(mode, "rainbow") and (fixtures / f"{mode}.json").is_file())


def test_some_frozen_mode_owns_a_rainbow_member():
    assert _rainbow_modes()


@pytest.mark.parametrize("mode", _rainbow_modes())
def test_the_real_shared_slice_follows_an_edit_of_the_active_rainbow_member(mode):
    """Audit of steps 2 and 3 (20 Dec): the real shared model's ``read_keys`` names what its normalisation reads, so an
    edit of the active mode's own Rainbow member reaches the shared mirror through the memo, as it does with nothing
    remembered. The member values are written by the test; the expectation is the uncached normaliser's."""
    from core.settings.models.visualizer import VisualizerSharedModel
    from core.settings.visualizer_settings_snapshot import (
        forget_canonical_visualizer_sections,
        normalize_visualizer_section_mapping,
    )

    section = {**frozen_visualizer_settings(mode), "mode": mode}
    forget_canonical_visualizer_sections()
    first = normalize_visualizer_section_mapping(dict(section), apply_preset_overlay=False)
    member = next(name for _, name in VisualizerSharedModel.read_keys(first) if name in first)
    edited = {**thaw(first), member: not bool(first[member])}        # TEST INPUT: the member flipped
    remembered = normalize_visualizer_section_mapping(dict(edited), apply_preset_overlay=False)
    forget_canonical_visualizer_sections()
    fresh = normalize_visualizer_section_mapping(dict(edited), apply_preset_overlay=False)
    assert same_stored_value(dict(remembered), dict(fresh))
    assert remembered["rainbow_enabled"] != first["rainbow_enabled"]
