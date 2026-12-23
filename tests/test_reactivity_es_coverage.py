"""ES's finite High settings reachability, not native/material coverage admission."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tools.visualizer_replay import reactivity_settings as settings
from tools.visualizer_replay import reactivity_store as store

MODE = 'extruded_spectrum'
RUNS = tuple(settings.SETTING_EDGES[MODE])


def _configuration(**updates):
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    selected = settings.acceptance_configuration(MODE, '', None)
    selected.visualizer.update(updates)
    resolved = resolve_visualizer_activation_payload(selected.visualizer, mode=MODE).resolved_config
    return replace(selected, visualizer=dict(resolved))


@pytest.mark.parametrize('run', RUNS)
def test_named_settings_reach_every_high_tuple_through_actual_capture_and_builder(run):
    from rendering.native import extruded_spectrum_program as program
    from rendering.gl_programs.scene3d import scene3d_detail, scene_samples

    configuration = settings.resolved_configuration(MODE, run)
    edge = settings.SETTING_EDGES[MODE][run]
    alpha = edge['extruded_spectrum_bar_fill_color'].alpha
    tier = scene_samples(scene3d_detail(configuration.presentation.scene3d_detail))
    expected = (tier if edge['extruded_spectrum_smooth_edges'] else min(1, tier),
                {255: 'opaque', 128: 'translucent', 0: None}[alpha],
                edge['extruded_spectrum_reflection'] > 0, edge['extruded_spectrum_ghosting_enabled'],
                edge['extruded_spectrum_shadow_enabled'])
    actual = store._es_variant_of_configuration(configuration)
    assert actual == expected and actual in store._es_variants()
    built = program.program(actual)
    assert built['targets'][0].samples == actual[0]
    assert [p.name for p in built['passes'][:-1]] == program.declared_passes(actual)
    drawn = [p.name for p in built['passes'][:-1]]
    floor = [name for name in ('reflection', 'shadow') if name in drawn] if actual[4] else []
    assert drawn[:len(floor)] == floor      # with a cast shadow, what lies in and on the floor is drawn first ...
    for draw in built['passes'][:-1]:
        opaque = actual[1] == 'opaque'
        assert draw.depth_write == (draw.name == 'bars_opaque')
        assert draw.depth_test == ('less' if opaque and draw.name not in floor else None)      # ... and needs no depth


def _pairs(variants):
    from itertools import combinations
    return {(i, v[i], j, v[j]) for v in variants for i, j in combinations(range(len(v)), 2)}


def test_all_forty_classes_stay_reachable_and_the_branch_set_is_pairwise(monkeypatch):
    from rendering.native import extruded_spectrum_program as program

    every = store._es_variants()
    full = settings._es_edges(True)
    assert len(every) == len(full) == 40 and len(RUNS) < 12
    monkeypatch.setitem(settings.SETTING_EDGES, MODE, full)    # reachability is proved over the whole product
    assert {store._es_variant_of_configuration(settings.resolved_configuration(MODE, run)) for run in full} == set(every)
    monkeypatch.undo()
    negatives = {variant for variant in every if not program.pass_names(variant)}
    assert len(negatives) == 2
    assert all(not any(variant[1:]) for variant in negatives)
    assert all('negative' in every[variant] for variant in negatives)
    assert len(set(every) - negatives) == 38
    material = store._es_material_variants()
    assert set(store._es_skipped_variants()) == negatives
    assert set(material).isdisjoint(negatives) and set(material) | negatives == set(every)
    reached = {store._es_variant_of_configuration(settings.resolved_configuration(MODE, run)) for run in RUNS}
    assert reached <= set(material)
    assert _pairs(reached) == _pairs(material)                  # pairwise over what draws something
    monkeypatch.setitem(store.SENTINELS, MODE, ())
    canonical = store._es_variant_of_configuration(settings.resolved_configuration(MODE))
    missing = store.uncovered_variants(MODE)
    assert len(missing) == len(_pairs(material) - _pairs([canonical])) > 0
    monkeypatch.undo()
    assert not store.uncovered_variants(MODE)
    shipped = store.SENTINELS[MODE]                    # mutation control: some run is the only holder of some pair
    losses = []
    for drop in range(len(shipped)):
        monkeypatch.setitem(store.SENTINELS, MODE, shipped[:drop] + shipped[drop + 1:])
        losses.append(bool(store.uncovered_variants(MODE)))
    assert any(losses)


@pytest.mark.parametrize('smooth', [False, True])
def test_skipped_partition_is_an_actual_record_gate_with_valid_frame_and_positive_bars(smooth):
    from core.visualizer_engine import extruded_spectrum_native_schema as schema
    from rendering.native import extruded_spectrum_program as program, extruded_spectrum_values as values
    from tests.test_qtquick_extruded_spectrum import _snapshot, _with_bar_alpha

    snapshot = _with_bar_alpha(_snapshot(scene3d_detail='High', extruded_spectrum_smooth_edges=smooth,
        extruded_spectrum_colouring='Bar Colours', extruded_spectrum_reflection=0.0,
        spectrum_ghosting_enabled=False), fill_alpha=0, border_alpha=0)
    variant = program.variant_of(snapshot)
    assert variant in store._es_skipped_variants()
    assert snapshot.logical.common.bar_count > 0 and snapshot.presentation.content_fade > 0
    geometry = values.drawn_geometry(snapshot.presentation)
    assert geometry['content'][3] > 12 * geometry['scale']
    record = schema.decode(schema.encode_drawn(snapshot))
    assert record['bars_u_bar_count'] > 0 and (record['drawn'], record['bar_instances']) == (0, 0)
    for effect in ({'extruded_spectrum_reflection': .5},
                   {'spectrum_ghosting_enabled': True, 'spectrum_ghost_alpha': .5}):
        parameters = {**dict(snapshot.logical.mode_state.parameters), **effect}
        changed = replace(snapshot, logical=replace(snapshot.logical,
            mode_state=replace(snapshot.logical.mode_state, parameters=parameters)))
        assert program.variant_of(changed) in store._es_material_variants()
        record = schema.decode(schema.encode_drawn(changed))
        assert record['drawn'] == 1 and record['bar_instances'] > 0


def test_alpha_edges_preserve_selected_fixture_rgb_and_do_not_mutate_it():
    fixture = settings.acceptance_settings(MODE, '', None)
    fixture['extruded_spectrum_bar_fill_color'] = [19, 47, 101, 199]
    fixture['extruded_spectrum_bar_border_color'] = [43, 97, 173, 221]
    for run in RUNS:
        selected = settings.acceptance_settings(MODE, run, fixture)
        assert selected['extruded_spectrum_bar_fill_color'][:3] == [19, 47, 101]
        assert selected['extruded_spectrum_bar_border_color'] == [43, 97, 173, 221]
    assert fixture['extruded_spectrum_bar_fill_color'] == [19, 47, 101, 199]


@pytest.mark.parametrize('edge', [
    {'extruded_spectrum_smooth_edges': 'false'},
    {'extruded_spectrum_colouring': 'invalid'},
    {'extruded_spectrum_bar_fill_color': [1, 2, 3, 4]},  # only alpha replacement is authorized
    {'extruded_spectrum_bar_fill_color': settings.ColourAlpha(True)},
    {'extruded_spectrum_bar_fill_color': settings.ColourAlpha(256)},
    {'extruded_spectrum_reflection': float('nan')},
    {'extruded_spectrum_reflection': -1},
    {'unknown': True},
])
def test_invalid_or_unowned_named_edge_refuses(edge):
    with pytest.raises(ValueError):
        settings._validate_edge(MODE, edge, settings={'extruded_spectrum_bar_fill_color': [1, 2, 3, 4]})


def test_alpha_edge_requires_real_selected_colour_and_exact_activation(monkeypatch):
    from core.settings import visualizer_presets

    edge = {'extruded_spectrum_bar_fill_color': settings.ColourAlpha(0)}
    with pytest.raises(ValueError, match='fixture RGBA'):
        settings._validate_edge(MODE, edge)
    original = visualizer_presets.resolve_visualizer_activation_payload

    def dropped(*args, **kwargs):
        result = original(*args, **kwargs)
        config = dict(result.resolved_config)
        config['extruded_spectrum_smooth_edges'] = not config['extruded_spectrum_smooth_edges']
        return SimpleNamespace(resolved_config=config)

    monkeypatch.setattr(visualizer_presets, 'resolve_visualizer_activation_payload', dropped)
    with pytest.raises(ValueError, match='changed declared edge'):
        settings.resolved_configuration(MODE, RUNS[0])


def test_spectral_edges_override_transparent_border_and_effects_have_independent_gates():
    transparent = dict(extruded_spectrum_bar_fill_color=[19, 47, 101, 0],
                       extruded_spectrum_bar_border_color=[43, 97, 173, 0],
                       extruded_spectrum_bar_border_opacity=0.0,
                       extruded_spectrum_colouring='Bar Colours', extruded_spectrum_reflection=0.0,
                       extruded_spectrum_ghosting_enabled=False, extruded_spectrum_ghost_alpha=1.0,
                       extruded_spectrum_shadow_enabled=False)
    empty = store._es_variant_of_configuration(_configuration(**transparent))
    assert empty[1:] == (None, False, False, False)
    shadowed = {'extruded_spectrum_shadow_enabled': True, 'extruded_spectrum_shadow_strength': 1.0}
    assert store._es_variant_of_configuration(_configuration(**{**transparent, **shadowed})) == empty   # nothing shows, none cast
    edges = store._es_variant_of_configuration(_configuration(**{**transparent,
        'extruded_spectrum_colouring': 'Spectral Edges'}))
    assert edges[1:] == ('translucent', False, False, False)
    cast = {**transparent, **shadowed, 'extruded_spectrum_colouring': 'Spectral Edges'}
    assert store._es_variant_of_configuration(_configuration(**cast))[1:] == ('translucent', False, False, True)
    assert store._es_variant_of_configuration(_configuration(**{**cast,
        'extruded_spectrum_shadow_strength': 0.0})) == edges
    reflection = store._es_variant_of_configuration(_configuration(**{**transparent,
        'extruded_spectrum_reflection': .25}))
    assert reflection[1:] == (None, True, False, False)
    enabled = {**transparent, 'extruded_spectrum_ghosting_enabled': True}
    assert store._es_variant_of_configuration(_configuration(**enabled))[1:] == (None, False, True, False)
    assert store._es_variant_of_configuration(_configuration(**{**enabled,
        'extruded_spectrum_ghost_alpha': 0.0}))[1:] == (None, False, False, False)


@pytest.mark.parametrize('damage', ['style', 'setting', 'quality', 'ghost', 'shadow'])
def test_lost_presentation_or_logical_projection_refuses_instead_of_selecting_defaults(monkeypatch, damage):
    from widgets.spotify_visualizer import config_applier

    configuration = _configuration(extruded_spectrum_smooth_edges=False,
        extruded_spectrum_ghosting_enabled=True, extruded_spectrum_ghost_alpha=.43,
        extruded_spectrum_shadow_enabled=True, extruded_spectrum_shadow_strength=.37)
    original = settings.projected_capture_host

    def changed(config):
        host = original(config)
        state = host.presentation_config_host
        if damage == 'style':
            state._bar_fill_color = (*state._bar_fill_color[:3], 0)
        elif damage == 'setting':
            state._extruded_spectrum_smooth_edges = True
        elif damage == 'quality':
            state._scene3d_detail = 'Performance'
        elif damage == 'shadow':
            state._extruded_spectrum_shadow_enabled = False
        else:
            host._spectrum_ghosting_enabled = False
        return host

    monkeypatch.setattr(settings, 'projected_capture_host', changed)
    with pytest.raises(store.Refused, match='changed frame parameter/style projection'):
        store._es_variant_of_configuration(configuration)


def test_coverage_reuses_the_registered_production_snapshot_predicate(monkeypatch):
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    original, build = GENERIC_MODE_PROGRAM_VARIANTS[MODE]
    seen = []

    def predicate(snapshot):
        seen.append(snapshot)
        return original(snapshot)

    monkeypatch.setitem(GENERIC_MODE_PROGRAM_VARIANTS, MODE, (predicate, build))
    configuration = _configuration(extruded_spectrum_smooth_edges=False)
    actual = store._es_variant_of_configuration(configuration)
    assert len(seen) == 1 and seen[0].logical.common.bar_count > 0
    assert actual[0] == 1  # Smooth Edges off renders single-sampled (D14 point 7).



def test_admitted_es_material_covers_every_pair_of_positive_switch_values_without_skipped_pixel_cases():
    configuration = settings.resolved_configuration(MODE)
    selected = [configuration, *(settings.resolved_configuration(MODE, sentinel.run)
                                 for sentinel in store.SENTINELS[MODE])]
    reached = {store._es_variant_of_configuration(item) for item in selected}
    assert reached <= set(store._es_material_variants()) and _pairs(reached) == _pairs(store._es_material_variants())
    assert reached.isdisjoint(store._es_skipped_variants())
    assert not store.uncovered_variants(MODE)
    assert not store.material_problems(MODE)
    assert store.select_material(MODE, all_material=True, layers=('L', 'P'))
    from tools.visualizer_replay.virtual_display import normalize
    assert normalize(store.P_PRESENTATIONS[MODE]) == store.P_PRESENTATIONS[MODE]
