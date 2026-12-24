"""Waveform's sole program identity and separate CPU stage/hold controls; no material admission."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tools.visualizer_replay import reactivity_settings as settings
from tools.visualizer_replay import reactivity_store as store

MODE = 'waveform_ribbon'


def _configuration(**updates):
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    selected = settings.acceptance_configuration(MODE, '', None)
    selected.visualizer.update({'waveform_ribbon_' + key: value for key, value in updates.items()})
    resolved = resolve_visualizer_activation_payload(selected.visualizer, mode=MODE).resolved_config
    return replace(selected, visualizer=dict(resolved))


def test_one_code_owned_program_uses_real_capture_compiler_and_registered_predicate(monkeypatch):
    from core.waveform_ribbon_scene import Recipe
    from rendering.quick.scene3d.waveform_plan import SCENE_SAMPLES
    from rendering.quick.visualizer import native_route as route
    from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime

    configured, predicates = [], []
    configure = WaveformRibbonFrameRuntime.configure
    variant, build = route.GENERIC_MODE_PROGRAM_VARIANTS[MODE]

    def compile_actual(runtime, values):
        configured.append(values)
        return configure(runtime, values)

    def actual_predicate(snapshot):
        predicates.append(snapshot)
        return variant(snapshot)

    monkeypatch.setattr(WaveformRibbonFrameRuntime, 'configure', compile_actual)
    monkeypatch.setitem(route.GENERIC_MODE_PROGRAM_VARIANTS, MODE, (actual_predicate, build))
    configuration = settings.resolved_configuration(MODE)
    actual = store._waveform_variant_of_configuration(configuration)
    assert len(configured) == len(predicates) == 1
    assert configured[0]['waveform_ribbon_mist_enabled'] == configuration.visualizer['waveform_ribbon_mist_enabled']
    plain = (Recipe().environment.backdrop, False, False)     # the backdrop, a full shading rate, no shadow cast
    assert actual == plain and set(store._waveform_variants()) == {plain, (*plain[:2], True)}
    program = build(actual)
    scene = next(target for target in program['targets'] if target.name == route.WAVEFORM_SCENE)
    assert scene.samples == SCENE_SAMPLES
    assert scene.colour[0].clear == (*(value * .35 for value in actual[0]), 1.)
    names = {draw.name for draw in program['passes']}
    assert {'give_section', 'give_blur', 'field', 'medium', 'integrate', 'sky', 'sky_mirror',
            'strays', 'strays_mirror', 'bursts', 'bursts_mirror', 'floor_prepass',
            'floor', 'ribbon_body', 'ribbon_light', 'waveform_show'} <= names
    # With no shadow cast nothing draws one, so its one value is the only one the record holds and no pass reads.
    assert program['unread'] == ['ribbon_shadow_u_shadow']
    assert [edge for edge, moved in settings.SETTING_EDGES[MODE].items() if moved.get('waveform_ribbon_key_shadow')], \
        'the shadow has a run of its own'
    assert build((*actual[:2], True))['unread'] == []
    monkeypatch.setitem(store.SENTINELS, MODE, ())
    # Reachability only, no sentinel or native admission: the default settings cast no shadow, so without a sentinel that
    # does, exactly that program is named as uncovered.
    uncovered = store.uncovered_variants(MODE)
    assert len(uncovered) == 1 and 'casting a shadow' in uncovered[0]


@pytest.mark.parametrize('control,value,attribute', [
    ('mist_enabled', True, 'fog'), ('strands_enabled', True, 'strays'),
    ('sparks_enabled', True, 'sparks'), ('floor_give', .4, 'floor')])
def test_spec_owned_stage_controls_change_compiled_scene_without_new_program(control, value, attribute):
    off = dict(mist_enabled=False, strands_enabled=False, sparks_enabled=False, floor_give=0.)
    disabled = _configuration(**off)
    enabled = _configuration(**{**off, control: value})
    assert store._waveform_variant_of_configuration(disabled) == store._waveform_variant_of_configuration(enabled)
    compiled = settings.projected_waveform_configuration(enabled)
    from core.waveform_ribbon_dynamics import WaveformDynamics
    scene = compiled.scene(WaveformDynamics(compiled.controls).snapshot())
    assert getattr(scene, attribute) is not None
    if attribute == 'floor':
        assert scene.floor.give == value
    else:
        disabled_compiled = settings.projected_waveform_configuration(disabled)
        assert getattr(disabled_compiled.scene(WaveformDynamics(disabled_compiled.controls).snapshot()), attribute) is None


@pytest.fixture(scope='module')
def actual_dynamic_state():
    from core.waveform_ribbon_dynamics import WaveformDynamics
    from widgets.spotify_visualizer.render_state import WaveformRibbonFrame, freeze_render_fields

    configuration = _configuration(mist_enabled=True, strands_enabled=True, sparks_enabled=True,
        floor_give=.4, strand_count=[8., 8.], strand_chance=[1., 1.], spark_count=[8., 8.],
        strand_span=[128., 128.], spark_span=[128., 128.], sparkle=[1., 1.],
        routing={**settings.resolved_configuration(MODE).visualizer['waveform_ribbon_routing'],
                 'sparkle': [[1., 1.] for _ in range(6)]})
    compiled = settings.projected_waveform_configuration(configuration)
    model = WaveformDynamics(compiled.controls)
    for _ in range(90):
        snapshot = model.advance(1 / 90, bands=(.6, .4, .3), intensity=.6, presence=1.)
    assert snapshot.ready
    snapshot = model.advance(1 / 90, bands=(.6, .4, .3), intensity=.6, presence=1., hit=1., accent=1.)
    camera = {key: value for key, value in configuration.visualizer.items()
              if key.startswith('waveform_ribbon_camera_') or key in
              ('waveform_ribbon_turn', 'waveform_ribbon_tilt', 'waveform_ribbon_scene_scale',
               'waveform_ribbon_scene_pan_x', 'waveform_ribbon_scene_pan_y')}
    return WaveformRibbonFrame(snapshot.packet, compiled.scene(snapshot), snapshot.time, snapshot.travel,
        snapshot.rotation_angle, snapshot.rotation_speed, snapshot.drives, snapshot.realized,
        ready=snapshot.ready, particles=snapshot.particles, particle_origin=snapshot.particle_origin,
        particle_serial=snapshot.particle_serial, passage=snapshot.passage,
        parameters=freeze_render_fields({**camera, 'scene3d_vrs': False}),
        strands=snapshot.strands, strand_origin=snapshot.strand_origin, zoom=snapshot.zoom,
        pulse=snapshot.pulse, framed_view=(1.5, 1., 1.))


def test_real_dynamics_frame_has_positive_counts_but_disabled_stages_emit_none(actual_dynamic_state):
    from core.visualizer_engine import waveform_native_schema as schema
    from rendering.quick.visualizer.implementations.waveform_ribbon import waveform_pass_values

    state = actual_dynamic_state
    passes, counts = waveform_pass_values(state, (320, 200))
    record = schema.decode(schema.encode(SimpleNamespace(mode_id=MODE, mode_state=state)))
    assert counts['ribbon_vertices'] > 0 and record['ribbon_instances'] > 0
    assert counts['field_samples'] > 0 and record['field_groups'] > 0
    assert counts['give_samples'] > 0 and record['give_groups'] > 0
    assert state.particles and record['ribbon_burst_floats'] > 0 and record['bursts_instances'] > 0
    assert state.strands and counts['strays_vertices'] > 0 and record['strays_vertices'] > 0
    assert {'medium', 'medium_mirror', 'strays', 'strays_mirror', 'bursts', 'bursts_mirror'} <= set(passes)
    disabled = replace(state, scene=replace(state.scene, fog=None, strays=None, sparks=None,
        floor=replace(state.scene.floor, give=0.)))
    off_passes, off_counts = waveform_pass_values(disabled, (320, 200))
    off = schema.decode(schema.encode(SimpleNamespace(mode_id=MODE, mode_state=disabled)))
    assert not {'give_section', 'give_blur', 'field', 'medium', 'medium_mirror', 'strays', 'bursts'} & set(off_passes)
    assert (off['field_groups'], off['give_groups'], off['strays_vertices'], off['bursts_instances']) == (0, 0, 0, 0)
    assert off_counts['ribbon_vertices'] > 0  # optional stages do not invent a second program or disable ribbons
    # A configured spark stage alone cannot draw bursts before/after its birth payload exists.
    unborn = replace(state, particles=b'')
    assert 'bursts' not in waveform_pass_values(unborn, (320, 200))[0]
    assert schema.decode(schema.encode(SimpleNamespace(mode_id=MODE, mode_state=unborn)))['bursts_instances'] == 0


def test_size_dependent_floor_prepass_and_fog_dispatch_are_card_settings(actual_dynamic_state):
    from rendering.quick.visualizer import native_route as route

    state = actual_dynamic_state
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=state))
    threshold = state.scene.floor.specular_max_height
    inline = route.waveform_settings_values(snapshot, (320, threshold))
    prepass = route.waveform_settings_values(snapshot, (320, threshold + 1))
    assert inline['floor_prepass_draws'] == 0 and prepass['floor_prepass_draws'] == 1
    assert inline['fog_draws'] == 1 and inline['medium_groups_z'] > 0
    fog_off = SimpleNamespace(logical=SimpleNamespace(mode_state=replace(state, scene=replace(state.scene, fog=None))))
    disabled = route.waveform_settings_values(fog_off, (320, threshold))
    assert disabled['fog_draws'] == 0 and disabled['medium_groups_z'] == 0
    assert route.waveform_variant(snapshot) == route.waveform_variant(fog_off)


@pytest.mark.parametrize('damage', ['missing', 'changed'])
def test_lost_applied_capture_configuration_refuses(monkeypatch, damage):
    original = settings.projected_capture_host

    def changed(configuration):
        host = original(configuration)
        if damage == 'missing':
            del host.presentation_config_host._waveform_ribbon_mist_enabled
        else:
            host.presentation_config_host._waveform_ribbon_mist_enabled = not configuration.visualizer['waveform_ribbon_mist_enabled']
        return host

    monkeypatch.setattr(settings, 'projected_capture_host', changed)
    with pytest.raises(store.Refused, match='frame configuration projection'):
        store._waveform_variant_of_configuration(settings.resolved_configuration(MODE))


def test_actual_route_holds_priming_and_geometry_mismatch_until_matching_view(actual_dynamic_state):
    from rendering.quick.visualizer import framed_view, native_route as route
    from tests.test_neon_lake_renderer import _snapshot

    presentation = _snapshot().presentation
    view = framed_view.resolve_framed_view(presentation)
    assert view is not None
    state = replace(actual_dynamic_state, framed_view=tuple(view))
    def ready(value):
        return route.waveform_frame_ready(SimpleNamespace(logical=SimpleNamespace(mode_state=value),
                                                         presentation=presentation))
    assert ready(state)
    assert not ready(replace(state, ready=False))
    assert not ready(replace(state, framed_view=()))
    assert not ready(replace(state, framed_view=(view[0] * 1.1, *tuple(view)[1:])))
    assert ready(state)
