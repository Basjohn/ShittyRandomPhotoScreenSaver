"""The Visualizer normaliser is the join of its slices, each remembered: re-normalising a canonical section costs
comparisons, and a section pays the slices that differ (Settings_Architecture_For_Growth, proposals 1 and 4, step 3).

Performance.md, "A preset or mode click pays for what it changes" (operator, 18 Dec: "Make sure activation is clean and
doesn't leave potential poison"). What the slice memo and the activation's skip rely on is proven here per mode, on the
frozen settings (never curated presets, which are mutable authored content), against the reference: every slice
normalised alone with nothing remembered, joined in stored order (``sliced_roots.normalize_sliced_section``; step 2
proved it equal to the deleted flat pass, and the 286 outputs of step 2 and the 508 of step 3 stayed the same):
- the reference is idempotent for every parameter set; a section canonical with preset indices resolved is a fixed
  point without;
- the normaliser equals the reference on each frozen section and across each control's range, cold and remembered,
  and so does a mode payload;
- a remembered slice is read-only, never changed by a caller, and anything else (a retyped value, another catalogue)
  pays its own slice again; a catalogue that changed during a pass labels nothing.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from core.settings import sliced_roots
from core.settings import visualizer_preset_indices as indices_module
from core.settings import visualizer_settings_snapshot as snapshot
from core.settings.models.visualizer import visualizer_section_order
from core.settings.stored_values import StoredValueReadOnly, freeze, same_stored_value, thaw
from core.settings.visualizer_mode_registry import VISUALIZER_SLICED_ROOT, is_mode_active, visualizer_setting_slice
from tests._visualizer_frozen_settings import frozen_visualizer_settings

_FROZEN = Path(__file__).parent / "fixtures" / "visualizer_frozen_settings"
_MODES = sorted(path.stem for path in _FROZEN.glob("*.json") if is_mode_active(path.stem))
_PARAMETER_SETS = (
    {"apply_preset_overlay": False},
    {"apply_preset_overlay": False, "resolve_preset_indices": False},
)


def _frozen(mode):
    section = frozen_visualizer_settings(mode)       # migrated where it is loaded, like any stored input
    section["mode"] = mode
    return section


def _whole(section, **params):
    """The reference: every slice normalised alone, nothing remembered, joined in stored order."""
    joined = sliced_roots.normalize_sliced_section(
        VISUALIZER_SLICED_ROOT, deepcopy(section), resolve_preset_indices=params.get("resolve_preset_indices", True))
    return {key: freeze(joined[key]) for key in visualizer_section_order()}


def _payload_whole(mode, data):
    """A mode payload's reference: the mode's keys of the reference join (its view keys aside), then ``mode``."""
    from core.settings.visualizer_presets import _filter_settings_for_mode
    return _filter_settings_for_mode(mode, _whole(data, resolve_preset_indices=False))


@pytest.fixture(autouse=True)
def _fresh_memo():
    snapshot.forget_canonical_visualizer_sections()
    yield
    snapshot.forget_canonical_visualizer_sections()


@pytest.fixture
def passes(monkeypatch):
    """The slice passes run, by slice id (the memo's misses)."""
    counted: Counter = Counter()
    original = sliced_roots._slice_pass

    def counting(root, slice_id, *args, **kwargs):
        counted[slice_id] += 1
        return original(root, slice_id, *args, **kwargs)
    monkeypatch.setattr(sliced_roots, "_slice_pass", counting)
    return counted


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("params", _PARAMETER_SETS, ids=("resolved", "unresolved"))
def test_normalising_a_canonical_section_again_changes_nothing(mode, params):
    once = _whole(_frozen(mode), **params)
    assert same_stored_value(_whole(once, **params), once)


@pytest.mark.parametrize("mode", _MODES)
def test_an_overlay_pass_on_its_own_output_changes_nothing(mode):
    """The preset overlay writes current Bubble gradient labels: a legacy section's stored label is migrated, a
    preset's never is (it flipped on every pass, SideDefects 18 Dec)."""
    once = snapshot.normalize_visualizer_section_mapping(_frozen(mode), apply_preset_overlay=True)
    assert same_stored_value(snapshot.normalize_visualizer_section_mapping(once, apply_preset_overlay=True), once)


@pytest.mark.parametrize("mode", _MODES)
def test_a_section_canonical_with_indices_resolved_is_canonical_without(mode):
    """The activation skips its second pass (indices unresolved) when its overlays changed nothing."""
    resolved = _whole(_frozen(mode))
    assert same_stored_value(_whole(resolved, resolve_preset_indices=False), resolved)


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("params", _PARAMETER_SETS, ids=("resolved", "unresolved"))
def test_the_normaliser_equals_the_reference_cold_and_remembered(mode, params, passes):
    expected = _whole(_frozen(mode), **params)
    cold = snapshot.normalize_visualizer_section_mapping(_frozen(mode), **params)
    assert list(cold) == list(expected) and same_stored_value(cold, expected)
    assert set(passes) == {sliced_roots.SHARED_SLICE, *VISUALIZER_SLICED_ROOT.slice_ids}   # every slice, once
    passes.clear()
    remembered = snapshot.normalize_visualizer_section_mapping(thaw(cold), **params)
    assert list(remembered) == list(expected) and same_stored_value(remembered, expected)
    assert not passes                                           # a canonical section costs comparisons


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("case", ("low", "high", "mixed_view"))
def test_the_normaliser_equals_the_reference_across_each_controls_range(mode, case):
    section = _spread(mode)[case]
    expected = _whole(section)
    assert same_stored_value(snapshot.normalize_visualizer_section_mapping(deepcopy(section)), expected)
    assert same_stored_value(snapshot.normalize_visualizer_section_mapping(deepcopy(section)), expected)


@pytest.mark.parametrize("mode", _MODES)
def test_a_remembered_output_is_read_only_and_a_caller_cannot_poison_it(mode, passes):
    first = snapshot.normalize_visualizer_section_mapping(_frozen(mode))
    expected = deepcopy(first)
    passes.clear()
    again = snapshot.normalize_visualizer_section_mapping(deepcopy(first))
    assert not passes and again is not first and same_stored_value(again, expected)
    nested = next(key for key, value in again.items() if isinstance(value, (list, dict)) and value)
    with pytest.raises(StoredValueReadOnly):                   # a nested value it hands out is read-only...
        again[nested].clear()
    changed = thaw(again[nested])                              # ...so a caller edits a thaw of it
    changed.clear()
    again[nested] = changed
    first[nested] = None
    third = snapshot.normalize_visualizer_section_mapping(deepcopy(expected))
    assert same_stored_value(third, expected)                  # ...and the memo still hands out the canonical value
    expected_edit = _whole(again)
    passes.clear()
    edited = snapshot.normalize_visualizer_section_mapping(again)
    assert same_stored_value(edited, expected_edit)            # an edited section pays the slice it changed
    owner = visualizer_setting_slice(nested) or sliced_roots.SHARED_SLICE
    assert passes[owner] == 1 and set(passes) <= {owner, sliced_roots.SHARED_SLICE}


@pytest.mark.parametrize("mode", _MODES)
def test_normalising_a_canonical_mode_payload_again_changes_nothing(mode):
    """A mode's Custom snapshot seeded from its section is its own normalisation, and the normaliser gives the
    reference's payload."""
    once = _payload_whole(mode, _frozen(mode))
    assert same_stored_value(_payload_whole(mode, once), once)
    assert same_stored_value(snapshot.normalize_visualizer_mode_payload(mode, _frozen(mode)), once)


def _spread(mode):
    """The frozen section moved across its controls' range (code-owned bounds): every slider at its low end, every
    slider at its high end, and a mixed view (the view keys and every other slider alternating ends)."""
    from core.settings.visualizer_mode_settings import Slider, require_mode_settings
    from core.settings.visualizer_view_orbit import visualizer_view_keys
    section = _frozen(mode)
    sliders = [control for control in require_mode_settings(mode).controls if isinstance(control, Slider)]
    view = set(visualizer_view_keys(mode))

    def moved(pick):
        out = dict(section)
        for number, control in enumerate(sliders):
            end = pick(number, control)
            if end is not None:
                out[control.key] = control.admit(end, section.get(control.key))
        return out
    return {
        "low": moved(lambda _n, c: c.low),
        "high": moved(lambda _n, c: c.high),
        "mixed_view": moved(lambda n, c: (c.low + 0.37 * (c.high - c.low)) if c.key in view
                            else (c.low if n % 2 else c.high)),
    }


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("case", ("low", "high", "mixed_view"))
def test_a_mode_payload_across_its_controls_range_is_its_own_normalisation(mode, case):
    spread = _spread(mode)
    once = _payload_whole(mode, spread[case])
    assert same_stored_value(_payload_whole(mode, once), once)
    assert same_stored_value(snapshot.normalize_visualizer_mode_payload(mode, spread[case]), once)
    others = [_payload_whole(mode, spread[name]) for name in spread if name != case]
    assert not any(same_stored_value(once, other) for other in others)       # the inputs really differ


@pytest.mark.parametrize("mode", _MODES)
def test_a_remembered_mode_payload_is_never_shared_and_a_caller_cannot_poison_it(mode, passes):
    first = snapshot.normalize_visualizer_mode_payload(mode, _frozen(mode))
    expected = deepcopy(first)
    passes.clear()
    again = snapshot.normalize_visualizer_mode_payload(mode, deepcopy(first))
    assert passes[mode] <= 1 and again is not first and same_stored_value(again, expected)
    passes.clear()
    key = next(key for key, value in again.items() if isinstance(value, (int, float)) and not isinstance(value, bool))
    first[key] = "poison"                                       # a caller edits what it was handed...
    assert same_stored_value(snapshot.normalize_visualizer_mode_payload(mode, deepcopy(expected)), expected)
    assert not passes                                           # ...and the memo still hands out the canonical value
    other = next(name for name in _MODES if name != mode)
    snapshot.normalize_visualizer_mode_payload(other, deepcopy(expected))
    assert passes[other] == 1 and passes[mode] == 0             # another mode's payload is its own slice


@pytest.mark.parametrize("mode", _MODES)
def test_a_retyped_value_pays_its_own_slice(mode, passes):
    canonical = snapshot.normalize_visualizer_section_mapping(_frozen(mode))
    key = next(key for key, value in canonical.items() if type(value) is float and value == int(value))
    retyped = deepcopy(canonical)
    retyped[key] = int(retyped[key])
    expected = _whole(retyped)
    passes.clear()
    assert same_stored_value(snapshot.normalize_visualizer_section_mapping(retyped), expected)
    owner = visualizer_setting_slice(key) or sliced_roots.SHARED_SLICE
    assert passes[owner] == 1 and set(passes) <= {owner, sliced_roots.SHARED_SLICE}


def test_an_overlay_pass_equals_the_reference_of_the_overlaid_section():
    from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping
    from core.settings.visualizer_presets import apply_lender_presets_to_config, apply_preset_to_config
    for mode in _MODES:
        section = _frozen(mode)
        overlaid = apply_lender_presets_to_config(
            mode, apply_preset_to_config(mode, resolve_preset_index_from_mapping(mode, section), dict(section)))
        assert same_stored_value(snapshot.normalize_visualizer_section_mapping(section, apply_preset_overlay=True),
                                 _whole(overlaid))


def test_another_catalogue_never_reuses_and_a_catalogue_changing_mid_pass_stores_nothing(monkeypatch, passes):
    canonical = snapshot.normalize_visualizer_section_mapping(_frozen(_MODES[0]))
    current = indices_module.catalogue_state()
    monkeypatch.setattr(indices_module, "catalogue_state", lambda: current + (("another",),))
    passes.clear()
    snapshot.normalize_visualizer_section_mapping(deepcopy(canonical))
    assert passes[sliced_roots.SHARED_SLICE] == 1 and sum(passes.values()) == 1 + len(VISUALIZER_SLICED_ROOT.slice_ids)
    reads = []                                                  # "a" when the pass starts, "b" from then on

    def changing():
        reads.append(1)
        return current + (("a",),) if len(reads) == 1 else current + (("b",),)
    monkeypatch.setattr(indices_module, "catalogue_state", changing)
    snapshot.forget_canonical_visualizer_sections()
    snapshot.normalize_visualizer_section_mapping(deepcopy(canonical))
    monkeypatch.setattr(indices_module, "catalogue_state", lambda: current + (("a",),))
    passes.clear()
    snapshot.normalize_visualizer_section_mapping(deepcopy(canonical))       # nothing was labelled with "a"
    assert sum(passes.values()) == 1 + len(VISUALIZER_SLICED_ROOT.slice_ids)


def _activation_without_the_skip(monkeypatch, section, mode=None):
    """The activation as it was: its second pass always runs."""
    from core.settings import visualizer_presets
    monkeypatch.setattr(snapshot, "same_canonical_section", lambda data, canonical: False)
    try:
        return visualizer_presets.resolve_visualizer_activation_payload(deepcopy(section), mode=mode)
    finally:
        monkeypatch.undo()


@pytest.mark.parametrize("mode", _MODES)
def test_the_activation_skip_resolves_what_the_full_activation_resolves(monkeypatch, mode):
    from core.settings import visualizer_presets
    section = snapshot.normalize_visualizer_section_mapping(_frozen(mode))   # canonical, as a preset step hands it
    expected = _activation_without_the_skip(monkeypatch, section)
    actual = visualizer_presets.resolve_visualizer_activation_payload(deepcopy(section))
    assert same_stored_value(actual.resolved_config, expected.resolved_config)
    assert (actual.mode, actual.preset_index) == (expected.mode, expected.preset_index)


def test_an_activation_for_another_mode_than_the_sections_own_is_never_skipped(monkeypatch):
    from core.settings import visualizer_presets
    own, other = _MODES[0], _MODES[1]
    section = snapshot.normalize_visualizer_section_mapping(_frozen(own))
    expected = _activation_without_the_skip(monkeypatch, section, mode=other)
    actual = visualizer_presets.resolve_visualizer_activation_payload(deepcopy(section), mode=other)
    assert same_stored_value(actual.resolved_config, expected.resolved_config)
