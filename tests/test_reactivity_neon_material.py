"""Neon candidate coverage/selection contract; native acceptance remains a separate lead-owned gate."""
import copy

import pytest

from tools import recording_corpus as corpus
from tools.visualizer_replay import reactivity_settings as settings, reactivity_store as store

MODE = 'shockwave_grid'
WINDOWS = {
    'anything_mixed2': ('neon_sky_pulse_excursion', 1170, 1710),
    'human_heavy1': ('neon_sustained_terrain_drives', 2250, 2790),
    'ragdoll_quiet_intro_loud_end1': ('neon_terrain_drive_rise', 0, 540),
}


def test_literal_sentinels_cover_every_high_tuple_once_except_actual_canonical():
    canonical = store._neon_variant_of_configuration(settings.resolved_configuration(MODE))
    sentinels = store.SENTINELS[MODE]
    assert len(sentinels) == len({s.name for s in sentinels}) == len({s.run for s in sentinels}) == 191
    assert all(s.run in settings.SETTING_EDGES[MODE] and s.layers == ('L', 'P')
               and s.window == ('human_heavy1', 'neon_branch') for s in sentinels)
    reached = [store._neon_variant_of_configuration(settings.resolved_configuration(MODE, s.run)) for s in sentinels]
    assert canonical not in reached and len(set(reached)) == len(reached)
    assert {canonical, *reached} == set(store._neon_variants())


def test_candidate_material_has_only_fixed_regimes_short_branches_and_canonical():
    material = store.select_material(MODE, all_material=True, layers=('L', 'P'))
    assert not store.material_problems(MODE)
    assert len({store.material_key(item) for item in material}) == len(material)
    regimes = [item for item in material if item['role'].startswith('window:')]
    assert len(regimes) == len(WINDOWS)
    for item in regimes:
        name, start, end = WINDOWS[item['recording']]
        assert (item['window'], item['start_input'], item['length'], item['layers']) == (
            name, start, end - start, ['L'])
        assert store.select_material(MODE, recording=item['recording'], window=name) == [item]
    branches = [item for item in material if item['role'].startswith('branch:')]
    assert len(branches) == 191
    assert all((item['recording'], item['window'], item['start_input'], item['length'], item['layers']) == (
        'human_heavy1', 'neon_branch', 20, 12, ['L', 'P']) for item in branches)
    assert all(item['window'] is None for item in material if item['role'] == 'canonical')


def test_short_branch_run_is_required_to_disambiguate_the_shared_window():
    with pytest.raises(store.Refused, match='matched 0'):
        store.select_material(MODE, recording='human_heavy1', window='neon_branch')
    selected = store.SENTINELS[MODE][0]
    found = store.select_material(MODE, recording='human_heavy1', window='neon_branch', run=selected.run)
    assert len(found) == 1 and found[0]['run'] == selected.run


def test_candidate_policy_is_canonical_and_terrain_remains_frozen_authored_input():
    from tools.visualizer_replay.virtual_display import normalize
    from rendering.gl_programs.heightfield import normalize_heightfield, heightfield_origin
    descriptor = store.P_PRESENTATIONS[MODE]
    assert normalize(descriptor) == descriptor
    terrain = settings.load_settings_fixture(store.fixture(MODE), MODE)['shockwave_grid_terrain']
    before = copy.deepcopy(terrain)
    assert normalize_heightfield(terrain) == terrain
    origin = heightfield_origin(terrain)
    assert origin != (0, 0, terrain['size'] - 1)
    assert terrain == before


def test_fixed_regime_rejects_unselected_or_out_of_bounds_material():
    for start in (None, 999999):
        manifest = copy.deepcopy(corpus.load_manifest())
        spec = corpus.admitted(manifest)['anything_mixed2']['windows']['neon_sky_pulse_excursion']
        spec['start_input'] = start
        with pytest.raises(store.Refused):
            store.select_material(MODE, recording='anything_mixed2', window='neon_sky_pulse_excursion', manifest=manifest)
