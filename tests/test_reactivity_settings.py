import json
import pytest

from tools.visualizer_replay import reactivity_settings as settings


def test_declared_edge_survives_canonical_custom_activation(tmp_path, monkeypatch):
    from tools.visualizer_replay import reactivity_store as rs
    from core.settings.visualizer_presets import get_custom_preset_index
    path = tmp_path / 'fixture.json'
    original = {'mode': 'oscilloscope', 'osc_glow': .73, 'osc_display': 'Trace'}
    path.write_text(json.dumps({'mode': 'oscilloscope', 'acceptance_fixture': {'tier': rs.tier('oscilloscope')},
                                'snapshot': {'widgets': {'spotify_visualizer': original}}}))
    monkeypatch.setattr(rs, 'fixture', lambda mode: path)
    result = settings.resolved_settings('oscilloscope', ':osc_glow=0')
    assert result['osc_glow'] == 0 and result['osc_display'] == original['osc_display']
    assert result['preset_oscilloscope'] == get_custom_preset_index('oscilloscope')
    assert original['osc_glow'] == .73
    assert settings.resolved_settings('oscilloscope')['osc_glow'] == .73


@pytest.mark.parametrize('edge', [{'unknown': 0}, {'osc_glow': -1}, {'osc_glow': float('nan')},
                                 {'osc_glow': float('inf')}, {'osc_glow': True}])
def test_invalid_or_clamped_edge_is_refused(edge):
    with pytest.raises(ValueError):
        settings._validate_edge('oscilloscope', edge)


def test_existing_choice_and_tier_sentinels_keep_fixture_overlay():
    from tools import conventions_identity
    from tools.visualizer_replay import reactivity_store as rs
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS
    mode = 'extruded_bubble'
    fixture = {'unrelated_test_key': 42}
    runs = dict(conventions_identity.mode_runs(mode, True))
    b = settings.acceptance_settings(mode, ':b', fixture)
    assert b['unrelated_test_key'] == 42
    admitted = settings.admitted_settings_keys(mode)            # a newer control stays off (guide, 11.2)
    assert all(b[key] == value for key, value in runs[':b'].items()
               if runs[''].get(key) != value and key in admitted)
    tier = rs.CANONICAL_DETAIL
    selected = settings.acceptance_configuration(mode, rs.TIER_RUN + tier, fixture)
    assert selected.presentation.scene3d_detail == tier
    assert 'scene3d_detail' not in selected.visualizer
    assert 'scene3d_detail' not in settings.resolved_settings(mode, rs.TIER_RUN + tier)
    with pytest.raises(ValueError, match='unknown acceptance sentinel'):
        settings.acceptance_settings(mode, ':osc_glow=0', fixture)
    with pytest.raises(ValueError, match='unknown 3D Detail'):
        settings.acceptance_settings(mode, rs.TIER_RUN + 'invalid', fixture)
    for excluded in set(SCENE3D_DETAIL_TIERS) - {tier}:
        with pytest.raises(ValueError, match='outside the proof scope'):
            settings.acceptance_configuration(mode, rs.TIER_RUN + excluded, fixture)


def test_recorder_reexports_single_settings_owner():
    from tools.visualizer_replay import native_record_identity as recorder
    assert recorder.acceptance_settings is settings.acceptance_settings
    assert recorder.load_settings_fixture is settings.load_settings_fixture


@pytest.mark.usefixtures('qt_app')
@pytest.mark.parametrize('has_activation', [False, True])
def test_selected_disabled_mode_reaches_actual_initial_and_target_binding_without_mutating_fixture(has_activation):
    from tools.visualizer_replay import owner_worker_gate as gate
    from tests._visualizer_frozen_settings import frozen_visualizer_settings

    mode = 'extruded_spectrum'
    fixture = frozen_visualizer_settings(mode)
    fixture['mode'] = 'extruded_bubble' if has_activation else mode
    fixture.pop('mode_activation', None)
    if has_activation:
        fixture['mode_activation'] = {mode: False, 'extruded_bubble': True}
    selected = settings.acceptance_configuration(mode, '', fixture)
    assert selected.visualizer['mode'] == mode
    if has_activation:
        assert selected.visualizer['mode_activation'] == {mode: True, 'extruded_bubble': True}
        assert fixture['mode'] == 'extruded_bubble'
        assert fixture['mode_activation'] == {mode: False, 'extruded_bubble': True}
    else:
        assert 'mode_activation' not in selected.visualizer and 'mode_activation' not in fixture
        # Apart from the documented Custom preset/retired quality key overlay, preserve exact prior inputs.
        prior = {**fixture, f'preset_{mode}': selected.visualizer[f'preset_{mode}']}
        prior.pop('scene3d_detail', None)
        assert selected.visualizer == prior
    rig = gate.OwnerRig(mode, worker=False, playing=False, clock=[1.], settings=selected.visualizer,
                        acceptance_presentation=selected.presentation)
    try:
        owner = rig.build()
        assert owner.controller.mode_id == mode
        inputs = gate.activation_inputs(rig.widgets, mode, acceptance_presentation=selected.presentation)
        assert owner.request_preset_change(mode, **inputs)
        owner._activate_pending_mode(2.)
        assert owner.controller.mode_id == mode
        assert owner.controller.presentation_state._scene3d_detail == selected.presentation.scene3d_detail
    finally:
        rig.close()


@pytest.mark.parametrize('tier',['High','Balanced','Performance'])
@pytest.mark.usefixtures('qt_app')
def test_actual_owner_initial_and_target_activation_select_native_program_samples(tier,monkeypatch):
    from types import SimpleNamespace
    from tools.visualizer_replay import owner_worker_gate as gate,reactivity_store as rs
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from rendering.quick import bootstrap
    from widgets.spotify_visualizer.config_applier import extruded_bubble_parameters,apply_presentation_vis_mode_kwargs
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from rendering.gl_programs.scene3d import scene3d_detail,scene_samples
    from rendering.native import extruded_bubble_shaders
    from rendering.native.extruded_bubble_program import SCENE
    mode='extruded_bubble'
    fixture={**frozen_visualizer_settings(mode),'mode':mode,'mode_activation':{mode:True}}
    # Functional transport control for all product tiers; acceptance itself is High-only.
    selected=settings.AcceptanceConfiguration(settings.acceptance_settings(mode,'',fixture),
                                              settings.AcceptancePresentation(mode,tier))
    # A conflicting ambient Auto tier cannot select the acceptance program.
    monkeypatch.setattr(bootstrap,'last_validated_gpu',lambda:('software','llvmpipe'))
    # The program target declaration is real; this CPU-only test does not load
    # or execute shader packs. Sample selection is independent of their bytes.
    monkeypatch.setattr(extruded_bubble_shaders,'pack',lambda _name:b'test-owned-unused-shader-pack')
    rig=gate.OwnerRig(mode,worker=False,playing=False,clock=[1.],settings=selected.visualizer,
                      acceptance_presentation=selected.presentation)
    try:
        owner=rig.build()
        def samples():
            params=extruded_bubble_parameters(owner.controller.presentation_state)
            assert params['scene3d_detail']==tier
            snapshot=SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=params)))
            variant,build=GENERIC_MODE_PROGRAM_VARIANTS[mode]
            program=build(variant(snapshot))
            scene=next(target for target in program['targets'] if target.name==SCENE)
            return variant(snapshot)[0],scene.samples      # the variant leads with the scene's samples
        expected=scene_samples(scene3d_detail(tier),at_least=1)
        assert samples()==(expected,expected)
        # The target tier's count differs, so only a replaced presentation passes.
        other='High' if tier=='Performance' else 'Performance'
        assert expected!=scene_samples(scene3d_detail(other),at_least=1)
        # A target activation must replace stale presentation state as the
        # initial binding does; the stripped logical config cannot do this.
        apply_presentation_vis_mode_kwargs(owner.controller.presentation_state,
                                          {'scene3d_detail':other})
        inputs=gate.activation_inputs(rig.widgets,mode,acceptance_presentation=selected.presentation)
        assert 'scene3d_detail' not in inputs['resolved_activation'].resolved_config
        assert owner.request_preset_change(mode,**inputs)
        owner._activate_pending_mode(2.)
        assert samples()==(expected,expected)
    finally:
        rig.close()


def test_acceptance_presentation_is_concrete_mode_bound_and_separate_from_legacy_values():
    from dataclasses import FrozenInstanceError
    from tools.visualizer_replay import reactivity_store as rs
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    original=frozen_visualizer_settings('extruded_bubble')
    original['scene3d_detail']='Performance'
    selected=settings.acceptance_configuration('extruded_bubble','',original)
    assert selected.presentation.scene3d_detail==rs.CANONICAL_DETAIL
    assert 'scene3d_detail' not in selected.visualizer and original['scene3d_detail']=='Performance'
    with pytest.raises(FrozenInstanceError):selected.presentation.scene3d_detail='Balanced'
    with pytest.raises(ValueError,match='unknown 3D Detail'):
        settings.AcceptancePresentation('extruded_bubble','Auto')
    with pytest.raises(ValueError,match='cannot configure'):
        selected.presentation.parameters(None,'oscilloscope')


def test_tier_only_changes_explicit_presentation_provenance_not_logical_activation():
    import hashlib
    from tools.visualizer_replay import reactivity_store as rs
    fixture={'mode':'extruded_bubble','mode_activation':{'extruded_bubble':True}}
    high=settings.acceptance_configuration('extruded_bubble','',fixture)
    balanced=settings.AcceptanceConfiguration(high.visualizer, settings.AcceptancePresentation('extruded_bubble','Balanced'))
    assert high.visualizer==balanced.visualizer
    assert high.presentation!=balanced.presentation
    def digest(value):
        return hashlib.sha256(json.dumps(value.provenance(),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert digest(high)!=digest(balanced)
    assert 'scene3d_detail' not in high.visualizer


def test_eb_deep_light_edge_reaches_actual_scene_knobs():
    from rendering.gl_programs.extruded_bubble_scene import scene_knobs
    from widgets.spotify_visualizer.config_applier import extruded_bubble_parameters

    configuration = settings.resolved_configuration('extruded_bubble', ':eb_deep_light')
    params = extruded_bubble_parameters(settings.projected_presentation(configuration))
    assert params['extruded_bubble_light_type'] == 'Deep Light'
    assert scene_knobs(params)['mode'] == 'deep'
    with pytest.raises(ValueError):
        settings._validate_edge('extruded_bubble', {'extruded_bubble_light_type': 'invalid light'})
