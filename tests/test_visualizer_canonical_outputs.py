"""The Visualizer normaliser remembers its last outputs; re-normalising a canonical section is a comparison and a copy.

Performance.md, "A preset or mode click pays for what it changes" (operator, 18 Dec: "Make sure activation is clean and
doesn't leave potential poison"). What the memo and the activation's skip rely on is proven here per mode, on the
frozen settings (never curated presets, which are mutable authored content): the normaliser is idempotent for every
parameter set; a section canonical with preset indices resolved is a fixed point without; a remembered output is never
handed out or changed by a caller; anything else (a retyped value, another catalogue) is normalised whole.

The slice-built normaliser (Settings_Architecture_For_Growth, proposals 1 and 4, step 2: the shared slice, then each
mode's slice alone, joined) equals the whole pass here, for every parameter set it serves, on each frozen section and
across each control's range.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from core.settings import visualizer_preset_indices as indices_module
from core.settings import visualizer_settings_snapshot as snapshot
from core.settings.stored_values import StoredValueReadOnly, same_stored_value, thaw
from core.settings.visualizer_mode_registry import is_mode_active
from tests._visualizer_frozen_settings import frozen_visualizer_settings

_FROZEN = Path(__file__).parent / "fixtures" / "visualizer_frozen_settings"
_MODES = sorted(path.stem for path in _FROZEN.glob("*.json") if is_mode_active(path.stem))
# The parameter sets the memo serves. The preset overlay is not idempotent (Bubble), so it is never remembered.
_PARAMETER_SETS = (
    {"apply_preset_overlay": False},
    {"apply_preset_overlay": False, "resolve_preset_indices": False},
)


def _frozen(mode):
    section = frozen_visualizer_settings(mode)       # migrated where it is loaded, like any stored input
    section["mode"] = mode
    return section


def _whole(section, **params):
    params = {"apply_preset_overlay": False, "resolve_preset_indices": True, **params}
    return snapshot._normalize_visualizer_section_whole(deepcopy(section), prefix=snapshot._PREFIX, **params)


@pytest.fixture(autouse=True)
def _fresh_memo():
    snapshot.forget_canonical_visualizer_sections()
    yield
    snapshot.forget_canonical_visualizer_sections()


@pytest.fixture
def whole_calls(monkeypatch):
    calls = []
    original = snapshot._normalize_visualizer_section_whole

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(snapshot, "_normalize_visualizer_section_whole", counting)
    return calls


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
def test_a_remembered_output_is_read_only_and_a_caller_cannot_poison_it(mode, whole_calls):
    first = snapshot.normalize_visualizer_section_mapping(_frozen(mode))
    expected = deepcopy(first)
    again = snapshot.normalize_visualizer_section_mapping(deepcopy(first))
    assert len(whole_calls) == 1 and again is not first and same_stored_value(again, expected)
    nested = next(key for key, value in again.items() if isinstance(value, (list, dict)) and value)
    with pytest.raises(StoredValueReadOnly):                   # a nested value it hands out is read-only...
        again[nested].clear()
    changed = thaw(again[nested])                              # ...so a caller edits a thaw of it
    changed.clear()
    again[nested] = changed
    first[nested] = None
    third = snapshot.normalize_visualizer_section_mapping(deepcopy(expected))
    assert same_stored_value(third, expected)                  # ...and the memo still hands out the canonical value
    edited = snapshot.normalize_visualizer_section_mapping(again)
    assert same_stored_value(edited, _whole(again))            # an edited section is normalised whole


def _payload_whole(mode, data):
    return snapshot._normalize_visualizer_mode_payload_whole(mode, deepcopy(data), prefix=snapshot._PREFIX)


@pytest.mark.parametrize("mode", _MODES)
def test_normalising_a_canonical_mode_payload_again_changes_nothing(mode):
    """What the payload memo relies on: a mode's Custom snapshot seeded from its section is its own normalisation."""
    once = _payload_whole(mode, _frozen(mode))
    assert same_stored_value(_payload_whole(mode, once), once)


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
    others = [_payload_whole(mode, spread[name]) for name in spread if name != case]
    assert not any(same_stored_value(once, other) for other in others)       # the inputs really differ


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("params", _PARAMETER_SETS, ids=("resolved", "unresolved"))
def test_the_slices_normalised_alone_join_to_the_whole_pass(mode, params):
    resolve = params.get("resolve_preset_indices", True)
    by_slices = snapshot.normalize_visualizer_section_by_slices(_frozen(mode), resolve_preset_indices=resolve)
    assert same_stored_value(by_slices, _whole(_frozen(mode), **params))
    assert same_stored_value(                                   # and it is a fixed point of itself
        snapshot.normalize_visualizer_section_by_slices(thaw(by_slices), resolve_preset_indices=resolve), by_slices)


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("case", ("low", "high", "mixed_view"))
def test_the_slices_normalised_alone_join_to_the_whole_pass_across_each_controls_range(mode, case):
    section = _spread(mode)[case]
    assert same_stored_value(snapshot.normalize_visualizer_section_by_slices(deepcopy(section)), _whole(section))


@pytest.mark.parametrize("mode", _MODES)
def test_a_remembered_mode_payload_is_never_shared_and_a_caller_cannot_poison_it(mode, whole_calls):
    first = snapshot.normalize_visualizer_mode_payload(mode, _frozen(mode))
    expected = deepcopy(first)
    calls = len(whole_calls)
    again = snapshot.normalize_visualizer_mode_payload(mode, deepcopy(first))
    assert len(whole_calls) == calls and again is not first and same_stored_value(again, expected)
    key = next(key for key, value in again.items() if isinstance(value, (int, float)) and not isinstance(value, bool))
    first[key] = "poison"                                       # a caller edits what it was handed...
    assert same_stored_value(snapshot.normalize_visualizer_mode_payload(mode, deepcopy(expected)), expected)
    assert len(whole_calls) == calls                            # ...and the memo still hands out the canonical value
    other = next(name for name in _MODES if name != mode)
    snapshot.normalize_visualizer_mode_payload(other, deepcopy(expected))
    assert len(whole_calls) == calls + 1                        # another mode's payload is its own


@pytest.mark.parametrize("mode", _MODES)
def test_a_retyped_value_is_normalised_whole(mode, whole_calls):
    canonical = snapshot.normalize_visualizer_section_mapping(_frozen(mode))
    key = next(key for key, value in canonical.items() if type(value) is float and value == int(value))
    retyped = deepcopy(canonical)
    retyped[key] = int(retyped[key])
    expected = _whole(retyped)
    calls = len(whole_calls)
    assert same_stored_value(snapshot.normalize_visualizer_section_mapping(retyped), expected)
    assert len(whole_calls) == calls + 1


def test_an_overlay_pass_is_never_remembered(whole_calls):
    section = _frozen(_MODES[0])
    snapshot.normalize_visualizer_section_mapping(section, apply_preset_overlay=True)
    snapshot.normalize_visualizer_section_mapping(section, apply_preset_overlay=True)
    assert len(whole_calls) == 2 and snapshot._CANONICAL_OUTPUTS == []


def test_another_catalogue_never_reuses_and_a_catalogue_changing_mid_pass_stores_nothing(monkeypatch, whole_calls):
    canonical = snapshot.normalize_visualizer_section_mapping(_frozen(_MODES[0]))
    current = indices_module.catalogue_state()
    monkeypatch.setattr(indices_module, "catalogue_state", lambda: current + (("another",),))
    snapshot.normalize_visualizer_section_mapping(deepcopy(canonical))
    assert len(whole_calls) == 2
    states = iter([current + (("a",),), current + (("b",),)])
    monkeypatch.setattr(indices_module, "catalogue_state", lambda: next(states))
    snapshot.forget_canonical_visualizer_sections()
    snapshot.normalize_visualizer_section_mapping(deepcopy(canonical))
    assert snapshot._CANONICAL_OUTPUTS == []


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
