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


@pytest.mark.parametrize('grown', [False, True])
@pytest.mark.parametrize('run', RUNS)
def test_named_edges_and_static_authored_terrain_reach_real_predicate_and_builder(
        monkeypatch, authored_fixtures, grown, run):
    from rendering.native import shockwave_grid_program as program
    from rendering.native.shockwave_grid_shaders import pass_name
    from widgets.spotify_visualizer.config_applier import shockwave_grid_parameters

    _select_fixture(monkeypatch, authored_fixtures, grown)
    configuration = settings.resolved_configuration(MODE, run)
    edge = settings.SETTING_EDGES[MODE][run]
    expected = (4, edge['shockwave_grid_glow'] > 0, edge['shockwave_grid_sky_enabled'],
        edge['shockwave_grid_sun_enabled'], edge['shockwave_grid_sun_rays_enabled'],
        edge['shockwave_grid_wire_display'] != 'Glass', edge['shockwave_grid_water_lines'] > 0,
        edge['shockwave_grid_water_reflection'] > 0, grown)
    actual = store._neon_variant_of_configuration(configuration)
    assert actual == expected and actual in store._neon_variants()
    parameters = shockwave_grid_parameters(settings.projected_presentation(configuration))
    delta = parameters['shockwave_grid_terrain'].get('delta')
    assert (delta is not None) == grown
    if grown:
        # The real terrain overlay owner emits a present all-zero delta for this water-only authored grid.
        assert len(delta) == 25 * 4 and not any(delta)
    built = program.program(actual)
    assert built['targets'][0].samples == actual[0]
    passes = {draw.name: draw for draw in built['passes']}
    _samples, glow, sky, sun, rays, marks, lines, reflection, _grown = actual
    prepared = sky or sun
    for key, variant, present in [('sky', 'background', sky), ('basin', 'prepass', prepared),
            ('basin', 'mirror_lines', reflection and lines), ('basin', 'mirror_marks', reflection and marks),
            ('basin', 'marks', marks), ('sky', 'body', sun), ('sky', 'shaft_source', rays)]:
        assert (pass_name(key, variant) in passes) == present
    surface = passes[pass_name('basin', 'surface')]
    assert surface.depth_write == (not prepared)
    assert surface.depth_test == ('less_equal' if prepared else 'less')
    assert {sampler.texture for sampler in surface.samplers} == ({'terrain', 'terrain_delta'} if grown else {'terrain'})
    assert ('bloom' in passes) == glow and 'composite' in passes
    for name in ('rays_down', 'rays_wide', 'rays_fine'):
        assert (name in passes) == rays
        if rays:
            assert passes[name].when == 'shaft_on'
    for variant in ('mirror_lines', 'mirror_marks'):
        draw = passes.get(pass_name('basin', variant))
        if draw is not None:
            assert draw.when == 'reflections' and not draw.depth_write


def test_registry_stays_complete_without_promoting_named_edges_to_material(monkeypatch, authored_fixtures):
    _select_fixture(monkeypatch, authored_fixtures, False)
    every = store._neon_variants()
    assert len(every) == 192 and len(RUNS) == 96
    assert all(not variant[4] or variant[3] for variant in every)
    reached = {store._neon_variant_of_configuration(settings.resolved_configuration(MODE, run)) for run in RUNS}
    assert len(reached) == 96 and all(not variant[-1] for variant in reached)
    monkeypatch.setitem(store.SENTINELS, MODE, ())
    canonical = store._neon_variant_of_configuration(settings.resolved_configuration(MODE))
    missing = store.uncovered_variants(MODE)
    assert missing == [f'{MODE}: variant {variant} ({meaning}) has no sentinel'
                       for variant, meaning in every.items() if variant != canonical]
    assert len(missing) == 191


def test_edges_preserve_selected_authored_terrain_and_colours(authored_fixtures):
    fixture = settings.load_settings_fixture(authored_fixtures[True], MODE)
    fixture['shockwave_grid_sun_color'] = [19, 47, 101, 199]
    for run in RUNS:
        selected = settings.acceptance_settings(MODE, run, fixture)
        assert selected['shockwave_grid_terrain'] == fixture['shockwave_grid_terrain']
        assert selected['shockwave_grid_sun_color'] == [19, 47, 101, 199]
    assert fixture['shockwave_grid_terrain']['origin'] == [1, 1, 2]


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
    assert store._neon_variant_of_configuration(_configuration()) in store._neon_variants()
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
                                  snapshot.logical.mode_state.animation_time, terms['view'])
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
