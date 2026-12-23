"""High Neon settings reachability and record gates; no native/material admission."""
from dataclasses import replace
import json

import pytest

from tools.visualizer_replay import reactivity_settings as settings
from tools.visualizer_replay import reactivity_store as store

MODE = 'shockwave_grid'
RUNS = tuple(settings.SETTING_EDGES[MODE])


@pytest.fixture(scope='module')
def authored_fixtures(tmp_path_factory):
    root = tmp_path_factory.mktemp('neon_authored')
    paths = {}
    for grown in (False, True):
        selected = settings.acceptance_settings(MODE, '', None)
        terrain = {'version': 1, 'size': 5, 'heights': [0.0] * 25}
        if grown:
            terrain.update(basin=[1, 1, 2], origin=[1, 1, 2])
        selected['shockwave_grid_terrain'] = terrain
        path = root / f'terrain_{int(grown)}.json'
        path.write_text(json.dumps({'mode': MODE, 'acceptance_fixture': {'tier': store.tier(MODE)},
            'snapshot': {'widgets': {'spotify_visualizer': selected}}}), encoding='utf-8')
        paths[grown] = path
    return paths


def _select_fixture(monkeypatch, authored_fixtures, grown):
    monkeypatch.setattr(store, 'fixture', lambda mode: authored_fixtures[grown])


def _configuration(**updates):
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    selected = settings.acceptance_configuration(MODE, '', None)
    selected.visualizer.update(updates)
    resolved = resolve_visualizer_activation_payload(selected.visualizer, mode=MODE).resolved_config
    return replace(selected, visualizer=dict(resolved))


@pytest.mark.parametrize('run', RUNS)
def test_named_edges_and_static_authored_terrain_reach_real_predicate_and_builder(
        run):
    from rendering.native import shockwave_grid_program as program
    from rendering.native.shockwave_grid_shaders import pass_name
    from widgets.spotify_visualizer.config_applier import shockwave_grid_parameters

    configuration = settings.resolved_configuration(MODE, run)
    edge = settings.SETTING_EDGES[MODE][run]
    grown = edge['shockwave_grid_terrain'].policy == 'stored'
    from rendering.gl_programs.scene3d import scene3d_detail, scene_samples
    expected = (scene_samples(scene3d_detail(store.CANONICAL_DETAIL)), edge['shockwave_grid_glow'] > 0, edge['shockwave_grid_sky_enabled'],
        edge['shockwave_grid_sun_enabled'], edge['shockwave_grid_sun_rays_enabled'],
        edge['shockwave_grid_wire_display'] != 'Glass', edge['shockwave_grid_water_lines'] > 0,
        edge['shockwave_grid_water_reflection'] > 0, grown, edge['shockwave_grid_rain'] > 0, False, False)
    actual = store._neon_variant_of_configuration(configuration)
    assert actual == expected and actual in store._neon_variants()
    parameters = shockwave_grid_parameters(settings.projected_presentation(configuration))
    delta = parameters['shockwave_grid_terrain'].get('delta')
    assert (delta is not None) == grown
    if grown:
        assert len(delta) == configuration.visualizer['shockwave_grid_terrain']['size'] ** 2 * 4
    built = program.program(actual)
    assert built['targets'][0].samples == actual[0]
    passes = {draw.name: draw for draw in built['passes']}
    _samples, glow, sky, sun, rays, marks, lines, reflection, _grown, rain, _eclipse, _swell = actual
    prepared = sky or sun
    for key, variant, present in [('sky', 'background', sky), ('basin', 'prepass', prepared),
            ('basin', 'mirror_lines', reflection and lines), ('basin', 'mirror_marks', reflection and marks),
            ('basin', 'marks', marks), ('sky', 'body', sun), ('sky', 'shaft_source', rays)]:
        assert (pass_name(key, variant) in passes) == present
    surface = passes[pass_name('basin', 'surface')]
    assert surface.depth_write == (not prepared)
    assert surface.depth_test == ('less_equal' if prepared else 'less')
    assert {sampler.texture for sampler in surface.samplers} == (
        {'terrain', 'growth_sites', 'shore', 'sky_map_image'} | ({'terrain_delta'} if grown else set()) | ({'field_shape'} if rain else set()))
    assert ('field_strike' in passes) == ('rain_crown' in passes) == rain
    assert ('bloom' in passes) == glow and 'composite' in passes
    for name in ('rays_down', 'rays_wide', 'rays_fine'):
        assert (name in passes) == rays
        if rays:
            assert passes[name].when == 'shaft_on'
    for variant in ('mirror_lines', 'mirror_marks'):
        draw = passes.get(pass_name('basin', variant))
        if draw is not None:
            assert draw.when == 'reflections' and not draw.depth_write


def _pairs(variants, switches):
    from itertools import combinations
    rows = [switches(v) for v in variants]
    return {(i, r[i], j, r[j]) for r in rows for i, j in combinations(range(len(r)), 2)}


def test_every_program_variant_is_reachable_and_the_branch_set_is_pairwise(monkeypatch):
    every = store._neon_variants()
    full = settings._neon_edges(True)
    assert len(every) == len(full) == 384 and len(RUNS) == 9
    assert all(not variant[4] or variant[3] for variant in every)
    monkeypatch.setitem(settings.SETTING_EDGES, MODE, full)    # reachability is proved over the whole product
    assert {store._neon_variant_of_configuration(settings.resolved_configuration(MODE, run)) for run in full} == set(every)
    monkeypatch.setitem(settings.SETTING_EDGES, MODE, {run: settings._neon_edges()[run] for run in RUNS})
    reached = {store._neon_variant_of_configuration(settings.resolved_configuration(MODE, run)) for run in RUNS}
    assert reached <= set(every)
    # Pairwise: every pair of values of any two switches, over the program variants Neon can draw, is in some run.
    assert _pairs(reached, store._neon_switches) == _pairs(every, store._neon_switches)


def test_the_coverage_contract_names_the_missing_pairs(monkeypatch):
    every = store._neon_variants()
    monkeypatch.setitem(store.SENTINELS, MODE, ())
    canonical = store._neon_variant_of_configuration(settings.resolved_configuration(MODE))
    expected = (_pairs(every, store._neon_switches) - _pairs([canonical], store._neon_switches))
    missing = store.uncovered_variants(MODE)
    assert len(missing) == len(expected) > 0 and all('has no sentinel' in line for line in missing)
    monkeypatch.undo()
    assert not store.uncovered_variants(MODE)
    # Mutation control: with one run dropped from the shipped set, some pair is reported.
    shipped = store.SENTINELS[MODE]
    losses = []
    for drop in range(len(shipped)):
        monkeypatch.setitem(store.SENTINELS, MODE, shipped[:drop] + shipped[drop + 1:])
        losses.append(bool(store.uncovered_variants(MODE)))
    assert any(losses)


def test_edges_preserve_selected_authored_terrain_and_colours(authored_fixtures):
    fixture = settings.load_settings_fixture(authored_fixtures[True], MODE)
    fixture['shockwave_grid_sun_color'] = [19, 47, 101, 199]
    for run in RUNS:
        selected = settings.acceptance_settings(MODE, run, fixture)
        assert {k: v for k, v in selected['shockwave_grid_terrain'].items() if k != 'origin'} == {
            k: v for k, v in fixture['shockwave_grid_terrain'].items() if k != 'origin'}
        if settings.SETTING_EDGES[MODE][run]['shockwave_grid_terrain'].policy == 'stored':
            assert selected['shockwave_grid_terrain'] == fixture['shockwave_grid_terrain']
        else:
            assert 'origin' not in selected['shockwave_grid_terrain']
        assert selected['shockwave_grid_sun_color'] == [19, 47, 101, 199]
    assert fixture['shockwave_grid_terrain']['origin'] == [1, 1, 2]


def test_production_growth_preserves_test_owned_authored_cells_without_input_mutation():
    from copy import deepcopy
    from rendering.gl_programs.neon_terrain_extent import GROW_STEP, grow_heightfield

    terrain = {'version': 1, 'size': 5, 'heights': [index / 32 for index in range(25)]}
    before = deepcopy(terrain)
    left = GROW_STEP // 2
    grown = grow_heightfield(terrain, left, GROW_STEP - left, 0, GROW_STEP)
    assert terrain == before
    size, n = grown['size'], terrain['size']
    assert all(grown['heights'][row * size + left:row * size + left + n] == terrain['heights'][row * n:(row + 1) * n]
               for row in range(n))


def test_frozen_fixture_has_valid_extended_authored_origin_and_stable_lf_bytes():
    from rendering.gl_programs.heightfield import heightfield_basin, heightfield_origin, normalize_heightfield

    terrain = settings.load_settings_fixture(store.fixture(MODE), MODE)['shockwave_grid_terrain']
    assert normalize_heightfield(terrain) == terrain
    origin = heightfield_origin(terrain)
    basin = heightfield_basin(terrain)
    assert origin != (0, 0, terrain['size'] - 1)
    assert origin[0] <= basin[0] and origin[1] <= basin[1]
    assert origin[0] + origin[2] >= basin[0] + basin[2]
    assert origin[1] + origin[2] >= basin[1] + basin[2]
    raw = store.fixture(MODE).read_bytes()
    assert b'\r' not in raw and raw.endswith(b'\n')


@pytest.mark.parametrize('policy', ['stored', 'whole'])
def test_zero_delta_and_whole_origin_use_real_static_terrain_admission(monkeypatch, authored_fixtures, policy):
    from copy import deepcopy
    from core.settings.models import _visualizer_helpers
    from widgets.spotify_visualizer.config_applier import shockwave_grid_parameters

    _select_fixture(monkeypatch, authored_fixtures, True)
    selected = settings.load_settings_fixture(authored_fixtures[True], MODE)
    before = deepcopy(selected)
    original = _visualizer_helpers.admit_heightfield_key
    calls = []
    def admitted(key, value, default):
        calls.append(key)
        return original(key, value, default)
    monkeypatch.setattr(_visualizer_helpers, 'admit_heightfield_key', admitted)
    run = next(name for name in RUNS if f'_origin_{policy}_' in name)
    configuration = settings.resolved_configuration(MODE, run)
    parameters = shockwave_grid_parameters(settings.projected_presentation(configuration))
    delta = parameters['shockwave_grid_terrain'].get('delta')
    assert (delta is not None) == (policy == 'stored')
    if delta is not None:
        assert len(delta) == 25 * 4 and not any(delta)
    assert selected == before and 'shockwave_grid_terrain' in calls


@pytest.mark.parametrize('bad', [None, {'version': 1, 'size': 5, 'heights': []},
    {'version': 1, 'size': 2, 'heights': [float('nan')] * 4},
    {'version': 1, 'size': 5, 'heights': [0.] * 25, 'origin': [1, 1, 2]}])
def test_malformed_terrain_refuses_before_product_repair_can_substitute_default(monkeypatch, bad):
    from core.settings.models import _visualizer_helpers

    def forbidden(*args):
        pytest.fail('malformed proof input reached repairing admission')
    monkeypatch.setattr(_visualizer_helpers, 'admit_heightfield_key', forbidden)
    with pytest.raises(ValueError):
        settings._validate_edge(MODE, {'shockwave_grid_terrain': settings.TerrainOrigin('whole')},
                                settings={'shockwave_grid_terrain': bad})


def test_origin_edge_refuses_whole_stored_source_wrong_owner_policy_and_changed_admission(monkeypatch, authored_fixtures):
    from core.settings.models import _visualizer_helpers

    whole = settings.load_settings_fixture(authored_fixtures[False], MODE)
    grown = settings.load_settings_fixture(authored_fixtures[True], MODE)
    edge = {'shockwave_grid_terrain': settings.TerrainOrigin('stored')}
    with pytest.raises(ValueError, match='extended authored fixture'):
        settings._validate_edge(MODE, edge, settings=whole)
    with pytest.raises(ValueError, match='selected Neon terrain'):
        settings._validate_edge('oscilloscope', edge, settings=grown)
    with pytest.raises(ValueError):
        settings._validate_edge(MODE, {'shockwave_grid_terrain': grown['shockwave_grid_terrain']}, settings=grown)
    with pytest.raises(ValueError, match='stored or whole'):
        settings.TerrainOrigin('grow')
    monkeypatch.setattr(_visualizer_helpers, 'admit_heightfield_key', lambda key, value, default:
        {**value, 'heights': [1.] * len(value['heights'])})
    with pytest.raises(ValueError, match='changed by Custom admission'):
        settings._validate_edge(MODE, edge, settings=grown)


def test_neon_edges_do_not_mutate_other_modes_configuration_or_material(authored_fixtures):
    from copy import deepcopy
    from tools import recording_corpus as corpus
    from tools.visualizer_replay.native_record_identity import _material_manifest_sha256

    manifest = corpus.load_manifest()
    material = store.material('oscilloscope', manifest)
    def identity():
        return {'fixture': store.fixture_identity('oscilloscope'), 'runs': [
            (item, _material_manifest_sha256('oscilloscope', item, manifest),
             settings.resolved_configuration('oscilloscope', item.get('run', '')).provenance())
            for item in material]}
    before = deepcopy(identity())
    fixture = settings.load_settings_fixture(authored_fixtures[True], MODE)
    for run in RUNS:
        settings.acceptance_settings(MODE, run, fixture)
    assert identity() == before and store.material('oscilloscope', manifest) == material


@pytest.mark.parametrize('sun,enabled,strength,expected', [
    (False, True, 1.0, False), (True, False, 1.0, False),
    (True, True, 0.0, False), (True, True, .25, True)])
def test_rays_require_all_three_production_dependencies(sun, enabled, strength, expected):
    configuration = _configuration(shockwave_grid_sun_enabled=sun,
        shockwave_grid_sun_rays_enabled=enabled, shockwave_grid_sun_rays_strength=strength)
    assert store._neon_variant_of_configuration(configuration)[4] == expected


@pytest.mark.parametrize('style,marks', [('Glass', False), ('Vertices', True), ('Glass + Vertices', True)])
def test_production_style_bits_control_marks(style, marks):
    assert store._neon_variant_of_configuration(_configuration(shockwave_grid_wire_display=style))[5] == marks


@pytest.mark.parametrize('damage', ['quality', 'setting', 'terrain'])
def test_projection_loss_refuses_instead_of_selecting_a_default(monkeypatch, damage):
    configuration = _configuration()
    original = settings.projected_presentation

    def changed(config):
        state = original(config)
        if damage == 'quality':
            state._scene3d_detail = 'Performance'
        elif damage == 'setting':
            state._shockwave_grid_sun_enabled = not config.visualizer['shockwave_grid_sun_enabled']
        else:
            state._shockwave_grid_terrain = {**state._shockwave_grid_terrain, 'delta': b''}
        return state

    monkeypatch.setattr(settings, 'projected_presentation', changed)
    with pytest.raises(store.Refused, match='changed frame parameter projection'):
        store._neon_variant_of_configuration(configuration)


def test_enumerator_invokes_registered_snapshot_predicate(monkeypatch):
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    original, build = GENERIC_MODE_PROGRAM_VARIANTS[MODE]
    seen = []
    monkeypatch.setitem(GENERIC_MODE_PROGRAM_VARIANTS, MODE,
                       (lambda snapshot: seen.append(snapshot) or original(snapshot), build))
    # Every control moved turns Water Swell on too, which no run draws.
    assert store._neon_variant_of_configuration(_configuration(shockwave_grid_water_swell=0.0)) in store._neon_variants()
    assert len(seen) == 1 and seen[0].logical.mode_state.parameters['scene3d_detail'] == 'High'


def test_record_gates_use_actual_draw_geometry_fade_and_view():
    from core.visualizer_engine import shockwave_grid_native_schema as schema
    from rendering.native import shockwave_grid_values as values
    from tests.test_neon_lake_renderer import _snapshot

    snapshot = _snapshot(scene3d_detail='High', shockwave_grid_water_reflection=.5,
        shockwave_grid_sun_enabled=True, shockwave_grid_sun_rays_enabled=True,
        shockwave_grid_sun_rays_strength=.5)
    geometry = values.drawn_geometry(snapshot.presentation)
    terms = values.frame_terms(snapshot.logical, geometry)
    from rendering.quick.visualizer.implementations import shockwave_grid as ng
    body, _size = ng.bind_celestial({}, snapshot.logical.mode_state.parameters, terms['half_width'],
                                  snapshot.logical.mode_state.animation_time, terms['view'],
                                  snapshot.logical.mode_state.sky_drift_time)
    record = schema.decode(schema.encode_drawn(snapshot))
    assert snapshot.presentation.content_fade > 0 and min(geometry['field'][2:]) > 0
    assert record['drawn'] == 1
    assert record['reflections'] == int(terms['view'].eye[1] > .001)
    assert record['shaft_on'] == int(terms['view'].depth(body) >= .05)
    faded = replace(snapshot, presentation=replace(snapshot.presentation, content_fade=0.0))
    refused = schema.decode(schema.encode_drawn(faded))
    assert (refused['drawn'], refused['reflections'], refused['shaft_on']) == (0, 0, 0)
    # Degenerate geometry is refused by the real camera before record emission.
    with pytest.raises(ValueError, match='dimensions must be finite and positive'):
        values.state_values(snapshot.logical, snapshot.presentation,
            {**geometry, 'field': (*geometry['field'][:2], 0.0, geometry['field'][3])})
