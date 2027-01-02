"""Diagnostic owners declare their card before Spectrum input; no audio/GPU work."""
from types import SimpleNamespace

import pytest

from tests._display_manager_doubles import visualizer_surface_double


@pytest.mark.parametrize('refused',[False,True])
def test_live_cost_sets_explicit_view_before_first_session_input(monkeypatch,refused):
    from tools.visualizer_replay import live_engine_cost as tool
    from core.visualizer_engine import engine_worker,packet_mailbox
    calls=[]
    class Reader:
        mapping_name='test-owned-offline-view'
        def __init__(self,**_):pass
        def take(self):calls.append('take')
        def close(self):calls.append('reader_closed')
    class Session:
        def __init__(self,**_):
            self._engine=object()
            self._controller=SimpleNamespace(logical_tick_state=object())
        def set_view(self,**view):
            assert view == tool._offline_spectrum_view()
            calls.append('view')
            if refused:raise RuntimeError('test-owned geometry refusal')
        def tick(self,_):
            assert calls[-1]=='view'
            calls.append('input')
        def close(self):calls.append('session_closed')
    monkeypatch.setattr(engine_worker,'EngineSession',Session)
    monkeypatch.setattr(packet_mailbox,'PacketMailbox',Reader)
    if refused:
        with pytest.raises(RuntimeError,match='geometry refusal'):tool._live([object()],'spectrum')
        assert 'input' not in calls
    else:
        tool._live([object()],'spectrum')
        assert calls[:2] == ['view','input']
    assert calls[-2:] == ['session_closed','reader_closed']


@pytest.mark.parametrize('refused',[False,True])
def test_worker_cost_waits_for_view_admission_before_first_input(monkeypatch,refused):
    from tools.visualizer_replay import live_engine_cost as tool
    from core.process import supervisor
    from core.process.types import MessageType
    from core.visualizer_engine import packet_mailbox
    calls=[]
    class Reader:
        mapping_name='test-owned-offline-worker-view'
        def __init__(self,**_):pass
        def take(self):pass
        def close(self):calls.append('reader_closed')
    class Supervisor:
        def register_worker_factory(self,*_):pass
        def start(self,*_):return True
        def get_detailed_health(self,*_):return {'pid':None}
        def send_request_and_await_response(self,_worker,message,payload,**_):
            if message==MessageType.VIS_SET_VIEW:
                assert payload == tool._offline_spectrum_view()
            if message==MessageType.VIS_INPUT:
                assert calls[-1]==MessageType.VIS_SET_VIEW
            calls.append(message)
            return SimpleNamespace(success=not(refused and message==MessageType.VIS_SET_VIEW),error='test-owned view refusal')
        def shutdown(self):calls.append('shutdown')
    monkeypatch.setattr(supervisor,'ProcessSupervisor',Supervisor)
    monkeypatch.setattr(packet_mailbox,'PacketMailbox',Reader)
    monkeypatch.setattr(tool,'_below_normal',lambda _:None)
    clip=SimpleNamespace(frames=[object()])
    if refused:
        with pytest.raises(RuntimeError,match='offline presentation refused'):tool._take([clip],['spectrum'])
        assert MessageType.VIS_INPUT not in calls
    else:
        assert tool._take([clip],['spectrum'])['spectrum']['frames']==1
        assert calls[:3]==[MessageType.VIS_CONFIGURE,MessageType.VIS_SET_VIEW,MessageType.VIS_INPUT]
    assert calls[-2:]==['reader_closed','shutdown']


@pytest.mark.usefixtures('qt_app')
def test_expanded_style_diagnostic_replaces_canonical_fact_before_input(monkeypatch,tmp_path):
    import numpy as np
    from tools import expanded_display_styles_evidence as tool,expanded_visualizer_evidence as evidence
    from widgets.spotify_visualizer import quick_presentation_sync,tick_pipeline
    from widgets.spotify_visualizer.feature_frame import FeatureClip
    from widgets.spotify_visualizer.feature_replay import offline_canonical_presentation
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    from tests.test_visualizer_replay_real_scale import _frame
    observed=[]
    current=[]
    class Host:
        def __init__(self,*_,**__):
            self.scene=SimpleNamespace(
                _visualizer_controls=SimpleNamespace(property=lambda _:0.),
                _expanded_overlay_stage=lambda:None,
                set_visualizer_expanded_overlay_config=lambda *_:None,
                announce_visualizer_preset=lambda *_,**__:None,set_visualizer_expanded_overlays_drawn=lambda *_:None,
                visualizer_surface=visualizer_surface_double(bind_source=lambda *_:None,
                    apply_presentation=lambda *_,**__:None,request_present=lambda:None))
        def render(self):pass
        def read(self):return np.zeros((2,2,4),dtype=np.uint8)
        def close(self):pass
    def sync(controller,*,resolve_presentation,**_):
        current[:]=[controller,resolve_presentation()]
        return SimpleNamespace(sync_latest=lambda:None)
    def tick(state):
        controller,record=current
        assert state is controller.logical_tick_state
        expected=resolve_spectrum_motion_span_px(record)
        assert controller.display_motion_span_px == expected
        assert expected > resolve_spectrum_motion_span_px(offline_canonical_presentation('spectrum'))
        observed.append(expected)
        return object()
    monkeypatch.setattr(evidence,'HiddenDisplayHost',Host)
    monkeypatch.setattr(tool,'style_settled',lambda _scene:True) # the fake scene has no stage to settle
    monkeypatch.setattr(evidence,'shipped_clip',lambda _:FeatureClip('test_owned_expanded_setup',(_frame(0,loudness=8.,presence=1.),)))
    monkeypatch.setattr(quick_presentation_sync,'QuickVisualizerPresentationSync',sync)
    monkeypatch.setattr(tick_pipeline,'logical_tick',tick)
    results=tool.render_mode('spectrum',logical=(1200,800),dpr=1.5,frames=1,photo=tmp_path/'absent.png')
    assert len(observed)==len(results)>0


def test_style_settle_deadline_fires_under_the_replays_pinned_clock(monkeypatch):
    """The replay runs inside ``deterministic_clock`` (``time.monotonic`` pinned to the clip's frame time): the settle
    deadline must still pass and raise, not hang the caller forever on a style that never settles."""
    from tools import expanded_display_styles_evidence as tool
    from widgets.spotify_visualizer.feature_replay import deterministic_clock
    renders=[]
    host=SimpleNamespace(scene=object(),render=lambda:renders.append(1))
    monkeypatch.setattr(tool,'style_settled',lambda _scene:False)
    monkeypatch.setattr(tool,'overlay_slot_presences',lambda _scene:{})
    monkeypatch.setattr(tool,'native_item_fading',lambda _scene:False)
    with deterministic_clock():
        with pytest.raises(RuntimeError,match='did not settle'):
            tool.settle_style(host,timeout_s=0.2)
    assert renders


@pytest.mark.usefixtures('qt_app')
@pytest.mark.parametrize('sequence',[False,True])
def test_standalone_expanded_diagnostic_updates_motion_on_actual_route_edges(monkeypatch,sequence):
    import numpy as np
    from tools import expanded_visualizer_evidence as tool
    from widgets.spotify_visualizer import quick_presentation_sync,tick_pipeline
    from widgets.spotify_visualizer.feature_frame import FeatureClip
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    from tests.test_visualizer_replay_real_scale import _frame
    observed=[]
    sync_state=[]
    class Host:
        def __init__(self,*_,**__):
            self.pixels=(1800,1200)
            item=SimpleNamespace(presentation=None,native_route=None)
            self.scene=SimpleNamespace(visualizer_surface=visualizer_surface_double(item=item,
                bind_source=lambda *_:None,request_present=lambda:None,
                apply_presentation=lambda record,**_:setattr(item,'presentation',record)))
        def render(self):pass
        def read(self):return np.zeros((2,2,4),dtype=np.uint8)
        def close(self):pass
    def sync(controller,*,resolve_presentation,commit_presentation,**_):
        sync_state[:]=[controller,resolve_presentation]
        def latest():
            commit_presentation(resolve_presentation())
            return True
        return SimpleNamespace(sync_latest=latest)
    def tick(state):
        controller,resolve=sync_state
        record=resolve()
        assert record is not None
        assert state is controller.logical_tick_state
        assert controller.display_motion_span_px == resolve_spectrum_motion_span_px(record)
        observed.append((record.expanded_display,controller.display_motion_span_px))
        return object()
    monkeypatch.setattr(tool,'HiddenDisplayHost',Host)
    monkeypatch.setattr(quick_presentation_sync,'QuickVisualizerPresentationSync',sync)
    monkeypatch.setattr(tick_pipeline,'logical_tick',tick)
    clip=FeatureClip('test_owned_diagnostic_route',tuple(_frame(i,loudness=8.,presence=1.) for i in range(90)))
    kwargs={'sequence':(0,89),'enter_at':1,'collapse_at':45} if sequence else {}
    tool.render_views(clip,logical=(1200,800),dpr=1.5,capture_at=3,mode='spectrum',**kwargs)
    ordinary=[span for expanded,span in observed if not expanded]
    expanded=[span for is_expanded,span in observed if is_expanded]
    assert ordinary and expanded and min(expanded)>max(ordinary)
    if sequence:
        assert observed[0][0] is False and observed[-1][0] is False
        assert len(observed)==90
    else:
        assert len(observed)==8
