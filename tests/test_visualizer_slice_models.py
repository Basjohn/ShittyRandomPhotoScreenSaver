"""The Visualizer's slice models (Settings_Architecture_For_Growth, proposals 1 and 4, steps 2 and 3).

One shared model and one model per mode, each built from its own slice; the sliced root names them. Proven here on
the frozen settings (never curated presets):
- every registered mode has its model, and each model's fields (with its stamps) are exactly its slice's keys;
- each model round-trips its slice of every frozen fixture's canonical section;
- the normaliser (each slice from the slice memo or normalised alone) equals the reference join of the slices
  normalised alone with nothing remembered (``sliced_roots.normalize_sliced_section``, which step 2 proved equal to
  the deleted flat pass) on input every hand rule repairs, cold and remembered (the frozen sections and each
  control's range are in ``test_visualizer_canonical_outputs.py``, the memo's own rules in
  ``test_visualizer_slice_memo.py``);
- controls: a rule given to another mode is refused where the model is built; a hand rule taken from its owner
  changes what the owner's slice normaliser gives; a shared slice that loses its declared read of the active slice
  no longer gives the mirrors the composite reads from the same section.
"""
from __future__ import annotations

import dataclasses
import pickle
from copy import deepcopy
from pathlib import Path

import pytest

from core.settings import visualizer_settings_snapshot as snapshot
from core.settings.default_contract import require_canonical_default
from core.settings.models.visualizer import (
    VISUALIZER_MODE_MODELS,
    DevCurveModel,
    VisualizerSettings,
    VisualizerSharedModel,
    mode_model,
    visualizer_section_order,
    visualizer_slice_model,
)
from core.settings.models.visualizer import _shared as shared_module
from core.settings.sliced_roots import SHARED_SLICE, normalize_sliced_section, slice_members
from core.settings.stored_values import freeze, same_stored_value, thaw
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, VISUALIZER_SLICED_ROOT, is_mode_active
from tests._visualizer_frozen_settings import frozen_visualizer_settings

_FROZEN = Path(__file__).parent / "fixtures" / "visualizer_frozen_settings"
_MODES = sorted(path.stem for path in _FROZEN.glob("*.json") if is_mode_active(path.stem))
_SLICES = (SHARED_SLICE, *VISUALIZER_MODE_IDS)
_LAYERS = ("bass", "vocals", "mids", "transients")


def _frozen(mode):
    section = frozen_visualizer_settings(mode)
    section["mode"] = mode
    return section


def _whole(section, *, resolve_preset_indices=True):
    """The reference: every slice normalised alone, nothing remembered, joined in stored order."""
    joined = normalize_sliced_section(VISUALIZER_SLICED_ROOT, deepcopy(section),
                                      resolve_preset_indices=resolve_preset_indices)
    return {key: freeze(joined[key]) for key in visualizer_section_order()}


def _by_slices(section, *, resolve_preset_indices=True):
    """The normaliser every path calls: each slice from the memo or normalised alone."""
    return snapshot.normalize_visualizer_section_mapping(deepcopy(section),
                                                         resolve_preset_indices=resolve_preset_indices)


def _repaired_input(mode):
    """The frozen section with values each hand rule and read rule repairs, retyped values, and missing keys: the
    active mode's Rainbow pair (its stored pair then comes from the shared mirrors) and one key of every mode."""
    section = _frozen(mode)
    section.update({"enabled": 1, "monitor": 2, "expanded_display_requested": "off", "preset_spectrum": "1",
                    "rainbow_enabled": 1, "rainbow_speed": "0.7", "devcurve_active_layer": " MIDS ",
                    "devcurve_layer_vocals_shape_nodes": [], "devcurve_layer_bass_alpha": "0.5",
                    "sphere_analysis_notch_positions": [[0.0, "a"], [0.6, "b"], [0.2, "c"], [0.9, "d"], [1.0, "e"]],
                    "shockwave_grid_terrain_shaper": {"nodes": [[0.5, 2.0]], "lanes": {"x": 3}},
                    "spectrum_lane_strengths_mirrored": {"Bass": -3}, "spectrum_mirrored": 0,
                    "spectrum_visual_smoothing": "0.4", "spectrum_notch_positions_linear": "bad"})
    for layer, width, colour, rank in zip(_LAYERS, (5.0, -1.0, 0.01, 0.002),
                                          ([10, 20, 30], [1, 2, 3, 0], [9, 9, 9, 9, 9], [4, 5, 6]), (7, 3, 9, 1)):
        section.update({f"devcurve_layer_{layer}_outline_width": width, f"devcurve_layer_{layer}_outline_color": colour,
                        f"devcurve_layer_{layer}_order": rank})
    for profile in ("extruded_spectrum", "shockwave_grid"):
        section.update({f"{profile}_shape_nodes": [], f"{profile}_lane_strengths_linear": {"Bass": 7, "Vocal": -2},
                        f"{profile}_mirrored": 1, f"{profile}_visual_smoothing": 4.0,
                        f"{profile}_visual_smoothing_enabled": 0, f"{profile}_solid_bar_hysteresis_enabled": ""})
    for key in [key for key in section if key.endswith("_bar_border_opacity")]:
        section[key] = "bad"
    for key in [key for key in section if key.endswith("_bar_fill_color")]:
        section[key] = None
    for key in [key for key in section if key.endswith("_bar_count")]:
        section[key] = "40"
    for key in [key for key in section if key.startswith(f"{mode}_rainbow_")]:
        del section[key]
    for other in VISUALIZER_MODE_IDS:
        owned = sorted(key for key in section if key.startswith(f"{other}_") and not key.endswith("_bar_count"))
        if owned:
            del section[owned[len(owned) // 2]]
    return section


def test_every_mode_has_its_model_and_the_root_names_each_slices_model():
    assert set(VISUALIZER_MODE_MODELS) == set(VISUALIZER_MODE_IDS)
    for slice_id in _SLICES:
        assert VISUALIZER_SLICED_ROOT.slice_model(slice_id) is visualizer_slice_model(slice_id)
    assert visualizer_slice_model(SHARED_SLICE) is VisualizerSharedModel


@pytest.mark.parametrize("slice_id", _SLICES)
def test_each_models_fields_are_exactly_its_slices_keys(slice_id):
    canonical = slice_members(VISUALIZER_SLICED_ROOT, require_canonical_default("widgets.spotify_visualizer"))
    model = visualizer_slice_model(slice_id)
    held = {item.name for item in dataclasses.fields(model)} | set(getattr(model, "stamps", {}))
    assert held == set(canonical[slice_id])
    assert set(model.store_rules()) == set(canonical[slice_id])


@pytest.mark.parametrize("fixture", _MODES)
@pytest.mark.parametrize("slice_id", _SLICES)
def test_each_model_round_trips_its_slice_of_every_frozen_fixture(fixture, slice_id):
    canonical = _whole(_frozen(fixture))
    members = slice_members(VISUALIZER_SLICED_ROOT, canonical)
    model = visualizer_slice_model(slice_id)
    if slice_id == SHARED_SLICE:
        built = model.from_slice(members[SHARED_SLICE], members)
        assert same_stored_value(built.to_slice(), thaw(members[SHARED_SLICE]))
        return
    built = model.from_slice(members[slice_id], members[SHARED_SLICE])
    assert same_stored_value(built.to_slice(), thaw(members[slice_id]))
    assert same_stored_value(model.normalize_slice(members[slice_id], members[SHARED_SLICE]), thaw(members[slice_id]))


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("resolve", (True, False), ids=("resolved", "unresolved"))
def test_the_normaliser_equals_the_reference_join_on_input_the_hand_rules_repair_cold_and_remembered(mode, resolve):
    section = _repaired_input(mode)
    expected = _whole(section, resolve_preset_indices=resolve)
    snapshot.forget_canonical_visualizer_sections()
    cold = _by_slices(section, resolve_preset_indices=resolve)
    remembered = _by_slices(section, resolve_preset_indices=resolve)
    assert list(cold) == list(expected) == list(remembered)              # the order the section is written in
    assert same_stored_value(cold, expected) and same_stored_value(remembered, expected)
    assert same_stored_value(_by_slices(thaw(cold), resolve_preset_indices=resolve), expected)   # its fixed point


def test_the_control_a_rule_or_key_given_to_another_mode_is_refused_where_the_model_is_built():
    ranks = DevCurveModel.hand_rules[-1]                                   # DevCurve's layer ranks
    with pytest.raises(ValueError, match="devcurve_layer_bass_order"):
        mode_model("sphere", "MisownedSphereModel", module=__name__, hand_rules=(ranks,))
    with pytest.raises(ValueError, match="devcurve_active_layer"):
        mode_model("sphere", "MisownedSphereModel", module=__name__,
                   own_rules={"devcurve_active_layer": DevCurveModel.own_rules["devcurve_active_layer"]})
    with pytest.raises(ValueError, match="sphere_turn"):                   # a control's key is the control's
        mode_model("sphere", "DoubledSphereModel", module=__name__,
                   own_rules={"sphere_turn": DevCurveModel.own_rules["devcurve_active_layer"]})


def test_the_control_a_hand_rule_taken_from_its_owner_changes_what_its_slice_normaliser_gives(monkeypatch):
    section = _repaired_input("devcurve")
    members = slice_members(VISUALIZER_SLICED_ROOT, section)
    shared = VisualizerSharedModel.normalize_slice(members[SHARED_SLICE], members)
    order_keys = [f"devcurve_layer_{layer}_order" for layer in _LAYERS]

    def ranks():
        normalized = DevCurveModel.normalize_slice(members["devcurve"], shared)
        return sorted(normalized[key] for key in order_keys)
    assert ranks() == [1, 2, 3, 4]
    rule = DevCurveModel.hand_rules[-1]
    assert set(rule.keys) == set(order_keys)
    monkeypatch.setattr(DevCurveModel, "hand_rules", DevCurveModel.hand_rules[:-1])
    assert ranks() != [1, 2, 3, 4]


def test_the_control_a_shared_slice_that_loses_its_read_of_the_active_slice_no_longer_gives_the_mirrors(
        monkeypatch, request):
    section = _frozen("spectrum")
    section["spectrum_rainbow_enabled"] = not require_canonical_default(
        "widgets.spotify_visualizer.rainbow_enabled")                     # the mirror differs from its default
    composite = VisualizerSettings.from_mapping(section, apply_preset_overlay=False)

    def mirrors(values):
        return {key: values[key] for key in snapshot.ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS}
    assert mirrors(_by_slices(section)) == mirrors(composite.kwargs())
    snapshot.forget_canonical_visualizer_sections()
    request.addfinalizer(snapshot.forget_canonical_visualizer_sections)   # nothing the broken model gave is kept
    monkeypatch.setattr(shared_module, "active_mode_reader",
                        lambda read_value, mode: (lambda key, default: default))
    assert mirrors(_by_slices(section)) != mirrors(composite.kwargs())


@pytest.mark.parametrize("slice_id", _SLICES)
def test_a_model_pickles_and_copies_as_itself(slice_id):
    model = visualizer_slice_model(slice_id)()
    assert pickle.loads(pickle.dumps(model)) == model
    assert deepcopy(model) == model and dataclasses.asdict(model).keys() == {
        item.name for item in dataclasses.fields(model)}


# --- the Rainbow pair (SideDefects 19 Dec, closed in step 3) ------------------------------------------------------

def _rainbow_modes():
    from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys
    return [mode for mode in _MODES if get_owned_mode_setting_keys(mode, "rainbow")]


@pytest.mark.parametrize("mode", _rainbow_modes())
@pytest.mark.parametrize("raw", (50.0, -3.0), ids=("high", "low"))
def test_an_out_of_range_rainbow_speed_is_stored_in_its_sliders_range_and_the_mirror_follows(mode, raw):
    """A hand-edited or imported speed the Settings UI cannot write is stored as its slider admits it, for the active
    mode (and the mirror the runtime reads) and for another mode; the composite reads the same values."""
    from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys
    from core.settings.visualizer_mode_settings import require_mode_settings
    other = next(name for name in _rainbow_modes() if name != mode)
    section = _frozen(mode)
    expected = {}
    for owner in (mode, other):
        key = get_owned_mode_setting_keys(owner, "rainbow")["rainbow_speed"]
        slider = require_mode_settings(owner).control(key)
        section[key] = raw
        expected[key] = slider.admit(raw, None)
        assert expected[key] != raw and slider.low <= expected[key] <= slider.high
    stored = _by_slices(section)
    composite = VisualizerSettings.from_mapping(section, apply_preset_overlay=False)
    own = get_owned_mode_setting_keys(mode, "rainbow")["rainbow_speed"]
    for key, value in expected.items():
        assert stored[key] == value and type(stored[key]) is float
    assert stored["rainbow_speed"] == expected[own] == composite.rainbow_speed == getattr(composite, own)


@pytest.mark.parametrize("mode", _rainbow_modes())
def test_a_missing_active_rainbow_member_reads_as_the_shared_mirror_in_the_store_and_the_composite(mode):
    """The flat model's two readers disagreed here (``from_mapping`` the mirror's default, ``from_settings`` the stored
    mirror); the composite's one reader takes the shared model's mirror, as the normaliser stores it."""
    from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys, get_setting_prefixes
    section = _frozen(mode)
    keys = get_owned_mode_setting_keys(mode, "rainbow")
    for member in ("rainbow_enabled", "rainbow_speed"):
        for name in (keys[member], *(f"{prefix}{member}" for prefix in get_setting_prefixes(mode))):
            section.pop(name, None)
    stored = _by_slices(section)
    composite = VisualizerSettings.from_mapping(section, apply_preset_overlay=False)
    for member in ("rainbow_enabled", "rainbow_speed"):
        assert stored[keys[member]] == stored[member] == getattr(composite, keys[member]) == getattr(composite, member)
