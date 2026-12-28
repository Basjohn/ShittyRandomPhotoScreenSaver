"""Selected Spline Curve proof inputs; this does not establish native draws or accepted references."""
import copy
import json

import pytest

from tools import recording_corpus as corpus
from tools.visualizer_replay import reactivity_settings as settings, reactivity_store as store

MODE = 'devcurve'
WINDOWS = {
    'anything_mixed2': ('devcurve_extent_excursion', 180, 720),
    'human_heavy1': ('devcurve_sustained_extent', 4680, 5220),
    'ragdoll_quiet_intro_loud_end1': ('devcurve_extent_rise', 4500, 5040),
}


def test_candidate_material_selects_exact_mode_local_windows_without_extra_sentinels():
    items = store.select_material(MODE, all_material=True)
    assert not store.material_problems(MODE)
    assert not store.uncovered_variants(MODE)
    assert not store.SENTINELS.get(MODE)
    selected = [item for item in items if item['window'] is not None]
    assert len(selected) == len(WINDOWS)
    for item in selected:
        name, start, end = WINDOWS[item['recording']]
        assert (item['window'], item['start_input'], item['length'], item['layers'], item['run']) == (
            name, start, end - start, ['L'], '')
        assert store.select_material(MODE, recording=item['recording'], window=name) == [item]
    assert len({store.material_key(item) for item in items}) == len(items)


def test_frozen_fixture_is_valid_and_resolves_through_explicit_high_owner_boundary():
    raw = store.fixture(MODE).read_bytes()
    assert raw.endswith(b'\n') and b'\r' not in raw
    document = json.loads(raw)
    assert document['mode'] == MODE and document['acceptance_fixture']['tier'] == store.tier(MODE)
    selected = settings.resolved_configuration(MODE)
    assert selected.presentation.mode == MODE
    assert selected.presentation.scene3d_detail == store.CANONICAL_DETAIL
    assert selected.visualizer['mode'] == MODE
    projected = settings.projected_presentation(selected)
    assert projected is not None
    facts = store.fixture_identity(MODE)
    assert facts['fixture'] == store.fixture(MODE).name and len(facts['sha256']) == 64


@pytest.mark.parametrize('change', ['unselected', 'bounds', 'layers'])
def test_selected_candidate_refuses_missing_bounds_or_unadmitted_layers(change):
    manifest = copy.deepcopy(corpus.load_manifest())
    recording = next(iter(WINDOWS))
    name, _start, _end = WINDOWS[recording]
    entry = corpus.admitted(manifest)[recording]
    spec = entry['windows'][name]
    if change == 'unselected':
        spec['start_input'] = None
    elif change == 'bounds':
        spec['start_input'] = entry['inputs']
    else:
        spec['modes'][MODE] = []
    with pytest.raises(store.Refused):
        store.select_material(MODE, recording=recording, window=name, manifest=manifest)


def test_code_variant_identity_remains_explicit_for_a_mode_without_fixture(monkeypatch):
    monkeypatch.delitem(store.FIXTURES, MODE)
    assert store.fixture_identity(MODE) == {'code_variant': store.CODE_VARIANT}
