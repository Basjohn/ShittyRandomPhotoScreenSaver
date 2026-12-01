"""Spectrum's display-only shared filter: response, zero/reset and canonical ownership."""
import pytest

from widgets.spotify_visualizer.spectrum_frame_runtime import SpectrumFrameRuntime
from widgets.spotify_visualizer.spectrum_temporal_contract import spectrum_display_band_ratio


def step(runtime, value, index, **overrides):
    kwargs = dict(bar_count=1, now_ts=1 + index / 90, runtime_generation=1, engine_generation=1,
                  activation_id=1, source_generation=1, source_activation_id=1, playing=True,
                  first_frame=index == 0, smoothing_enabled=True, smoothing_strength=1.,
                  single_piece=False, segments=40, ghosting_enabled=False, ghost_decay=0.,
                  animation_enabled=False, filter_kind='shared_display_radius', display_motion_span_px=268.)
    kwargs.update(overrides)
    return runtime.resolve([value], **kwargs).bars[0]


def test_zero_is_valid_and_meaningful_rises_and_falls_are_not_held_inside_the_band():
    runtime = SpectrumFrameRuntime()
    assert step(runtime, 0., 0) == 0.
    rise = step(runtime, .8, 1)
    assert .4 < rise < .8  # at least half of a meaningful test-owned hit in one input
    for i in range(2, 25):
        step(runtime, .8, i)
    before = runtime._presentation_bars[0]
    fall = step(runtime, .05, 25)
    assert .05 < fall < (.05 + before) / 2
    # Settling a real zero must neither invent a floor nor restart every tick.
    for i in range(26, 230):
        last = step(runtime, 0., i)
    assert last == 0.
    assert runtime._display_filter[0].speed == 0.


def test_small_alternating_travel_is_calmed_without_holding_a_large_same_direction_hit():
    runtime = SpectrumFrameRuntime()
    step(runtime, .5, 0)
    band = spectrum_display_band_ratio(268., 280.)
    targets = [.5 + (band / 5 if i % 2 else -band / 5) for i in range(1, 80)]
    shown = [step(runtime, target, i, extra_calm=1.) for i, target in enumerate(targets, 1)]
    shown_travel=sum(abs(b-a) for a,b in zip(shown,shown[1:]))
    assert shown_travel < sum(abs(b-a) for a,b in zip(targets,targets[1:])) / 3
    old=SpectrumFrameRuntime()
    step(old,.5,0,filter_kind='one_pole')
    old_shown=[step(old,target,i,filter_kind='one_pole') for i,target in enumerate(targets,1)]
    # Negative quality control: the retired pole passes substantially more of
    # this tiny motion. Calm must coexist with the large rise tested below.
    assert shown_travel < sum(abs(b-a) for a,b in zip(old_shown,old_shown[1:])) / 3
    assert step(runtime, .9, 80, extra_calm=1.) > shown[-1] + .05


@pytest.mark.parametrize('boundary', ['activation_id', 'source_activation_id', 'bar_count', 'first_frame'])
def test_state_does_not_cross_activation_source_or_count_boundaries(boundary):
    runtime = SpectrumFrameRuntime()
    step(runtime, .4, 0)
    step(runtime, .9, 1)
    if boundary == 'activation_id':
        kwargs = dict(activation_id=2, source_activation_id=2)
    elif boundary == 'source_activation_id':
        # An unready publication holds; the next ready one initializes afresh.
        step(runtime, .7, 2, source_activation_id=-1)
        assert runtime.display_filter_kind == 'unready' and runtime._display_filter is None
        kwargs = {}
    elif boundary == 'bar_count':
        kwargs = dict(bar_count=2)
    else:
        kwargs = dict(first_frame=True)
    assert step(runtime, .2, 3, **kwargs) == .2


def test_disable_idle_and_missing_geometry_have_explicit_laws_and_no_inactive_state():
    runtime = SpectrumFrameRuntime()
    assert step(runtime, .2, 0, display_motion_span_px=None) == .2  # neutral first seed needs no band
    with pytest.raises(RuntimeError, match='motion span'):
        step(runtime, .8, 1, display_motion_span_px=None)
    assert step(runtime, .8, 2, smoothing_enabled=False) == .8
    assert runtime.display_filter_kind == 'bypass' and runtime._display_filter is None
    step(runtime, .2, 3, playing=False)
    assert runtime.display_filter_kind == 'idle' and runtime._display_filter is None
    assert step(runtime, .6, 4) == .6


def test_larger_pixel_span_changes_spatial_band_without_slowing_large_rise():
    small, large = SpectrumFrameRuntime(), SpectrumFrameRuntime()
    for runtime in (small, large):
        step(runtime, .1, 0)
    assert step(small, .9, 1, display_motion_span_px=268.) == step(large, .9, 1, display_motion_span_px=2144.)
    assert small._display_band > large._display_band


def test_pixel_band_bounds_the_unchanged_shader_height_transfer():
    from widgets.spotify_visualizer.spectrum_solid_hysteresis import compute_spectrum_height_scale, spectrum_bar_to_boosted
    from widgets.spotify_visualizer.spectrum_temporal_contract import SPECTRUM_DISPLAY_REVERSAL_PIXELS
    for span in (268., 800., 2000.):
        band = spectrum_display_band_ratio(span, 280.)
        height = compute_spectrum_height_scale(280.)
        for value in (.0, .05, .4, .8):
            delta = spectrum_bar_to_boosted(min(1., value + band), height_scale=height) - spectrum_bar_to_boosted(value, height_scale=height)
            assert 0 <= delta * span <= SPECTRUM_DISPLAY_REVERSAL_PIXELS + 1e-10


def test_extra_calm_is_one_canonical_owned_logical_control_and_studio_value():
    from core.settings.models._spotify_visualizer import SpotifyVisualizerSettings
    from core.settings.visualizer_mode_settings import require_mode_settings
    from widgets.spotify_visualizer.config_applier import apply_logical_vis_mode_kwargs
    from ui.studio.spectrum_adapter import build_schema, engine_values
    control = require_mode_settings('spectrum').control('spectrum_extra_calm')
    model = SpotifyVisualizerSettings.from_mapping({'mode':'spectrum', 'spectrum_extra_calm':.63}, apply_preset_overlay=False)
    assert model.spectrum_extra_calm == .63
    from types import SimpleNamespace
    state = SimpleNamespace()
    apply_logical_vis_mode_kwargs(state, {'spectrum_extra_calm':.63})
    assert state._spectrum_extra_calm == .63
    assert control.logical and 'spectrum_extra_calm' not in engine_values({'spectrum_extra_calm':.63})
    schema = build_schema()
    assert any(prop.id == 'spectrum_extra_calm' for prop in schema.properties)


def test_actual_card_span_is_oriented_scaled_and_independent_of_world_height():
    from tests.test_framed_view_record import _card
    from widgets.spotify_visualizer.presentation_geometry import resolve_expanded_visualizer_presentation
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    ordinary = _card('spectrum', 1.5)
    expanded = resolve_expanded_visualizer_presentation(ordinary, display_size=(2560/1.5,1440/1.5))
    assert expanded.viewport_extent[1] == ordinary.viewport_extent[1]
    assert resolve_spectrum_motion_span_px(expanded) > resolve_spectrum_motion_span_px(ordinary)
    turned = _card('spectrum', 1.5, quarters=1)
    expected=(turned.content_rect[2] - 12*turned.uniform_visual_scale)*turned.dpr
    assert resolve_spectrum_motion_span_px(turned) == pytest.approx(expected)


def test_worker_refuses_bad_motion_geometry_before_mutating_other_view_facts():
    from tests.test_framed_view_record import _Session
    from core.framed_view import VIEW_MESSAGE_VERSION
    session = _Session()
    before = session._controller.layout_metrics_snapshot
    for value in (float('nan'), float('inf'), 0., -1.):
        with pytest.raises(ValueError, match='motion span'):
            session.set_view(version=VIEW_MESSAGE_VERSION, extent=(123.,456.), rotations={}, display_motion_span_px=value)
        assert session._controller.layout_metrics_snapshot == before


@pytest.mark.usefixtures('qt_app')
@pytest.mark.parametrize('mode', ['extruded_spectrum', 'shockwave_grid'])
def test_other_spectrum_family_production_capture_keeps_the_old_law_exactly(mode, monkeypatch):
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.feature_frame import FeatureClip
    from tests.test_visualizer_replay_real_scale import _frame
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from widgets.spotify_visualizer import display_radius_filter
    clip = FeatureClip('test_owned_family_filter',tuple(_frame(i,loudness=9.,presence=1.) for i in range(18)))
    original = SpectrumFrameRuntime.resolve
    def verify(self, source, **kwargs):
        assert kwargs['filter_kind'] == 'one_pole'
        assert kwargs['extra_calm'] == 0. and kwargs['display_motion_span_px'] is None
        before=list(self._presentation_bars)
        prior_ts=self._presentation_last_ts
        identity=self._presentation_identity
        result=original(self,source,**kwargs)
        if before and identity == self._presentation_identity and not kwargs['first_frame'] and kwargs['playing'] and result.reactive_source_ready:
            from widgets.spotify_visualizer.spectrum_temporal_contract import spectrum_visual_alpha, SPECTRUM_SETTLED_EPSILON
            alpha=spectrum_visual_alpha(kwargs['now_ts']-prior_ts, kwargs['smoothing_strength'],viewport_height=kwargs['viewport_height'])
            expected=[a+(b-a)*alpha for a,b in zip(before,source)]
            expected=[b if abs(b-a)<=SPECTRUM_SETTLED_EPSILON else a for a,b in zip(expected,source)]
            assert self._presentation_bars == pytest.approx(expected)
        return result
    monkeypatch.setattr(SpectrumFrameRuntime,'resolve',verify)
    monkeypatch.setattr(display_radius_filter,'step',lambda *args,**kwargs: pytest.fail('unrelated family entered new filter'))
    replay_clip(clip,mode,settings=frozen_visualizer_settings)


@pytest.mark.usefixtures('qt_app')
@pytest.mark.parametrize('ordered', [True,False])
def test_queued_worker_start_installs_geometry_before_multiple_ticks_without_gui_delivery(monkeypatch,ordered):
    from core.process.types import MessageType
    from widgets.spotify_visualizer.engine_worker_link import EngineWorkerLink
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
    from tests.test_visualizer_owner_engine_worker_liveness import _ManualSupervisor
    from tests.test_framed_view_record import _Session
    supervisor=_ManualSupervisor()
    main=VisualizerRuntimeController(runtime_generation=1,initial_mode='spectrum')
    main.set_display_motion_span_px(721.)  # test-owned exact prospective card
    link=EngineWorkerLink(supervisor,on_lost=lambda *_:None)
    link.set_view_source(lambda:(main.layout_metrics_snapshot,{}))
    session=_Session()
    if not ordered:
        monkeypatch.setattr(link,'send_view',lambda **_:False)
    try:
        link.start(True)
        for (message,_),payload in zip(supervisor.sent,supervisor.payloads):
            if message == MessageType.VIS_SET_VIEW:
                session.set_view(**payload)
            elif message == MessageType.VIS_START:
                runtime=SpectrumFrameRuntime()
                def ticks():
                    for index in range(5):
                        step(runtime,.2+index*.1,index,display_motion_span_px=session._controller.display_motion_span_px)
                if ordered:
                    ticks()
                else:
                    with pytest.raises(RuntimeError,match='motion span'):
                        ticks()
        if ordered:
            assert [entry[0] for entry in supervisor.sent] == [MessageType.VIS_SET_VIEW,MessageType.VIS_START]
    finally:
        link.close()


@pytest.mark.usefixtures('qt_app')
def test_real_owner_prepares_geometry_before_any_logical_input_and_restores_transfer_rollback(monkeypatch,qt_app):
    from tests.test_qtquick_visualizer_owner_edge import _make_runtime
    from tests._visualizer_presentation import make_visualizer_owner
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    source,factory=_make_runtime(qt_app,71)
    target,target_factory=_make_runtime(qt_app,71)
    owner=make_visualizer_owner(source,initial_mode='spectrum',bar_count=8)
    try:
        owner.configure(playing=False)
        owner.bind(engine_generation=1,activation_id=1)
        original=owner.controller.display_motion_span_px
        assert original == resolve_spectrum_motion_span_px(owner._resolve_current_presentation())
        assert owner.controller.logical_mailbox.peek() is None
        # Binding a new unpresented scene explicitly clears the old fact, then
        # the owner resolves its exact new record before producer work resumes.
        observed=[]
        setter=owner.controller.set_display_motion_span_px
        monkeypatch.setattr(owner.controller,'set_display_motion_span_px',lambda value: (observed.append(value),setter(value))[-1])
        assert owner.set_presentation_runtime(target)
        assert observed[0] is None and owner.controller.display_motion_span_px is not None
        owner.set_presentation_runtime(source)
        def fail(_record):
            raise RuntimeError('test-owned target geometry refusal')
        monkeypatch.setattr(target.scene_controller,'_resolve_visualizer_framed_view',fail)
        with pytest.raises(RuntimeError,match='target geometry refusal'):
            owner.set_presentation_runtime(target)
        assert owner.presentation_runtime is source
        assert owner.controller.display_motion_span_px == original
    finally:
        owner.retire()
        source.close_runtime()
        target.close_runtime()
        factory.deleteLater()
        target_factory.deleteLater()


@pytest.mark.usefixtures('qt_app')
@pytest.mark.parametrize('outgoing,expanded', [('extruded_spectrum',False),('shockwave_grid',False),('spectrum',True)])
def test_hidden_worker_activation_uses_target_geometry_on_actual_route_and_restores_failure(qt_app,outgoing,expanded):
    from types import SimpleNamespace
    from tests.test_qtquick_visualizer_owner_edge import _make_runtime
    from tests._visualizer_presentation import make_visualizer_owner
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    runtime,factory=_make_runtime(qt_app,72)
    owner=make_visualizer_owner(runtime,initial_mode=outgoing,bar_count=8)
    try:
        owner.configure(playing=False)
        owner.bind(engine_generation=1,activation_id=1)
        owner.controller.set_display_motion_span_px(123.)
        source=object()
        owner._expanded_display=expanded
        owner._expanded_display_style='hide_borders'
        owner._expanded_source=source
        owner._committed_layout_profile_resolver=lambda _mode: ((30.,40.,630.,315.),(630.,315.),{'spectrum':1})
        owner.controller.commit_content_rotation_map({'spectrum':1})
        sent=[]
        link=SimpleNamespace(send_view=lambda **_:sent.append(('view',owner.controller.display_motion_span_px)),
                             set_mode=lambda *args,**kwargs:sent.append(('mode',owner.controller.display_motion_span_px)))
        owner._worker=link
        pending={key:None for key in ('settings_model','resolved_activation','technical_cache','logical_kwargs','presentation_kwargs')}
        owner._activate_pending_mode_on_worker(1.,pending,kind='preset' if outgoing=='spectrum' else 'mode',
                                                target='spectrum',outgoing_mode=outgoing,edit_profile_switched=False)
        expected=resolve_spectrum_motion_span_px(owner._resolve_motion_presentation('spectrum'))
        assert sent[-2:] == [('view',expected),('mode',expected)]
        assert expected != 123.
        if expanded:
            ordinary=resolve_spectrum_motion_span_px(owner._resolve_current_presentation(mode_id='spectrum'))
            assert expected > ordinary
            assert owner._expanded_source is source  # prospective resolve is not a route publication
        else:
            assert owner._resolve_motion_presentation('spectrum').content_rotation_quarters == 1
        owner._abandon_worker_commit()
        assert owner.controller.display_motion_span_px == 123.
    finally:
        owner._worker=None
        owner._worker_commit=None
        owner.retire()
        runtime.close_runtime()
        factory.deleteLater()


@pytest.mark.usefixtures('qt_app')
def test_inprocess_start_callback_commits_expanded_motion_before_cadence(qt_app,monkeypatch):
    from tests.test_qtquick_visualizer_owner_edge import _make_runtime
    from tests._visualizer_presentation import make_visualizer_owner
    from widgets.spotify_visualizer import quick_display_visualizer_owner as module
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    runtime,factory=_make_runtime(qt_app,73)
    owner=make_visualizer_owner(runtime,initial_mode='spectrum',bar_count=8)
    try:
        owner.configure(playing=False)
        owner.bind(engine_generation=1,activation_id=1)
        ordinary=owner.controller.display_motion_span_px
        owner._expanded_display=True
        owner._expanded_display_style='hide_borders'
        expected=resolve_spectrum_motion_span_px(owner._resolve_motion_presentation('spectrum'))
        entered=[]
        monkeypatch.setattr(module,'start_logical_cadence',lambda controller,**_:entered.append(controller.display_motion_span_px))
        owner._start_logical_runtime()
        assert entered == [expected] and expected > ordinary
    finally:
        owner.retire()
        runtime.close_runtime()
        factory.deleteLater()


@pytest.mark.usefixtures('qt_app')
def test_prospective_custom_same_extent_does_not_reuse_outgoing_shell_policy(qt_app):
    from tests.test_qtquick_visualizer_owner_edge import _make_runtime
    from tests._visualizer_presentation import make_visualizer_owner
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    runtime,factory=_make_runtime(qt_app,74)
    owner=make_visualizer_owner(runtime,initial_mode='sphere',bar_count=8)
    try:
        owner.configure(playing=False)
        owner.bind(engine_generation=1,activation_id=1)
        owner.controller.set_custom_viewport_override((600.,360.))
        working=owner._resolve_current_presentation()
        runtime.scene_controller.apply_visualizer_presentation(working,active=True)
        owner.controller.set_custom_viewport_override((600.,360.))
        assert owner._resolve_current_presentation().shell_policy == working.shell_policy
        target=owner._resolve_current_presentation(mode_id='spectrum')
        assert target.viewport_extent == working.viewport_extent
        assert target.content_rotation_quarters == working.content_rotation_quarters
        assert target.shell_policy == get_visualizer_presentation_policy('spectrum').shell_policy
        assert target.shell_policy != working.shell_policy
    finally:
        owner.retire()
        runtime.close_runtime()
        factory.deleteLater()


@pytest.mark.parametrize('span', [260.,2032.6286])
@pytest.mark.parametrize('calm', [0.,1.])
def test_full_strength_preserves_meaningful_rise_and_fall_steps_and_ramps(span,calm):
    # Test-owned normalized motion, independently of mutable settings/presets.
    targets=[.2]*90+[.8]*90+[.2]*90
    ramps=([.2]*90+[.2+.6*(i+1)/20 for i in range(20)]+[.8]*30
           +[.8-.6*(i+1)/20 for i in range(20)]+[.2]*30)
    def resolve(values,kind):
        runtime=SpectrumFrameRuntime()
        final=[]
        pre=[]
        for i,target in enumerate(values):
            final.append(step(runtime,target,i,filter_kind=kind,single_piece=True,
                              display_motion_span_px=span,extra_calm=calm))
            pre.append(runtime._presentation_bars[0])
        return pre,final
    adaptive_pre,adaptive_final=resolve(targets,'shared_display_radius')
    old_pre,old_final=resolve(targets,'one_pole')
    assert adaptive_pre[90] >= .5 and adaptive_pre[180] <= .5
    assert adaptive_final[90] >= old_final[90]
    assert adaptive_final[180] <= old_final[180]
    adaptive=resolve(ramps,'shared_display_radius')
    old=resolve(ramps,'one_pole')
    for actual,prior in zip(adaptive,old):
        assert abs(actual[109]-.8) <= abs(prior[109]-.8)
        assert abs(actual[159]-.2) <= abs(prior[159]-.2)


@pytest.mark.parametrize('span', [260.,2032.6286])
def test_zero_strength_is_exact_before_existing_hysteresis_with_no_filter_state(span):
    runtime=SpectrumFrameRuntime()
    for i,target in enumerate([.4,.402,.398,.8,.2,0.,.7]):
        step(runtime,target,i,smoothing_strength=0.,single_piece=True,
             display_motion_span_px=span,extra_calm=1.)
        assert runtime._presentation_bars == [target]
        assert runtime._display_filter is None
        assert runtime.display_filter_kind == 'bypass'


@pytest.mark.usefixtures('qt_app')
def test_direct_offline_controller_has_explicit_geometry_before_multiple_logical_ticks():
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from tests.test_visualizer_replay_real_scale import _frame
    from widgets.spotify_visualizer.feature_replay import (
        ReplayBeatEngine,configure_offline_controller,deterministic_clock,offline_canonical_presentation)
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
    from widgets.spotify_visualizer.tick_pipeline import logical_tick
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    with deterministic_clock() as clock:
        engine=ReplayBeatEngine(32)
        controller=VisualizerRuntimeController(runtime_generation=1,initial_mode='spectrum',engine_factory=lambda _:engine)
        controller.engine=engine
        try:
            settings=frozen_visualizer_settings('spectrum')
            settings.update(spectrum_visual_smoothing_enabled=True,spectrum_visual_smoothing=.7)
            configure_offline_controller(controller,'spectrum',settings=settings)
            card=offline_canonical_presentation('spectrum')
            assert card.dpr == 1. and card.uniform_visual_scale == 1.
            assert controller.display_motion_span_px == resolve_spectrum_motion_span_px(card)
            frames=[]
            for i in range(8):
                feature=_frame(i,loudness=5.+i,presence=1.)
                clock[0]=feature.timestamp_us/1e6
                engine.set_playback_state(True)
                assert engine.accept_feature_frame(feature)
                frame=logical_tick(controller.logical_tick_state)
                assert frame is not None
                frames.append(frame)
            runtime=controller.peek_logical_mode_state('spectrum')
            assert runtime.display_filter_kind == 'shared_display_radius'
            assert runtime._display_filter is not None
            assert len(frames) == 8 and any(frame.common.bars != frames[0].common.bars for frame in frames[1:])
        finally:
            controller.close_render_admission()
            engine.deleteLater()
