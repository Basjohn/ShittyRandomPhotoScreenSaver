"""Thin Quick visualizer ownership edge bars (H).

Prove the edge constructs/configures/starts the existing VisualizerRuntimeController
per display generation, binds its render source + viewport-config seam into the
QuickDisplayRuntime, and retires cleanly across a generation replacement - with no
SpotifyVisualizerWidget and no duplicate engine/logical owner.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from widgets.spotify_visualizer import tick_pipeline
from widgets.spotify_visualizer.quick_display_visualizer_owner import (
    QuickDisplayVisualizerOwner,
)
from widgets.spotify_visualizer.quick_presentation_sync import (
    QuickVisualizerPublicationWake,
)

# Construct owners the way the display owner does (card kwargs + technical cache).
from tests._visualizer_presentation import make_visualizer_owner as _make_owner



class _Engine:
    """Production-shaped fake engine (energy/transient snapshots)."""

    def __init__(self) -> None:
        self.acquire_count = 0
        self.release_count = 0
        self.spectrum_shaping_calls: list[bool] = []

    def set_raw_musical_signals(self, enabled: bool) -> None:
        self.raw_musical_signals = bool(enabled)

    def set_spectrum_shaping_enabled(self, enabled: bool) -> None:
        self.spectrum_shaping_calls.append(bool(enabled))

    def set_notch_positions(self, positions) -> None:
        self.analysis_notches = positions

    def get_bubble_energy_bands(self):
        return SimpleNamespace(bass=0.0, mid=0.0, high=0.0, overall=0.0)

    get_extruded_bubble_body_bands = get_bubble_energy_bands

    def get_transient_energy_bands(self):
        return SimpleNamespace(
            bass_transient=0.0,
            mid_transient=0.0,
            high_transient=0.0,
            onset_detected=False,
            onset_type="",
            onset_strength=0.0,
        )

    def get_event_scheduler(self):
        return None

    def get_perf_diagnostics(self):
        return {}

    def set_playback_state(self, _playing: bool) -> None:
        pass

    def acquire(self) -> None:
        self.acquire_count += 1

    def release(self) -> None:
        self.release_count += 1

    # Technical-config application authority (signature-agnostic no-ops).
    _audio_worker = SimpleNamespace(set_audio_block_size=lambda *a, **k: None)

    def reconfigure_bar_count(self, *args, **kwargs):
        pass

    def set_floor_config(self, *args, **kwargs):
        pass

    def set_sensitivity_config(self, *args, **kwargs):
        pass

    def set_transient_lane_config(self, *args, **kwargs):
        pass

    def set_agc_strength(self, *args, **kwargs):
        pass

    def set_energy_boost(self, *args, **kwargs):
        pass

    def set_input_gain(self, *args, **kwargs):
        pass


_BUBBLE_CONFIG = {
    "bubble_big_count": 8,
    "bubble_small_count": 25,
    "bubble_drift_direction": "random",
    "bubble_stream_direction": "up",
}


def _make_runtime(qt_app, generation: int):
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=generation,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    return runtime, factory


def _quiet_tick(monkeypatch):
    # Isolate lifecycle from engine consumption; the real Bubble dispatch is
    # covered by the ownership/acceptance bars.
    monkeypatch.setattr(
        tick_pipeline, "consume_engine_bars", lambda owner, now: (True, True)
    )
    monkeypatch.setattr(tick_pipeline, "record_tick_perf", lambda owner, now: None)
    monkeypatch.setattr(tick_pipeline, "dispatch_devcurve_field", lambda owner, now: None)


@pytest.mark.qt
def test_edge_constructs_configures_binds_starts_and_retires(qt_app, monkeypatch) -> None:
    _quiet_tick(monkeypatch)
    runtime, factory = _make_runtime(qt_app, 40)
    try:
        engine = _Engine()
        owner = _make_owner(
            runtime,
            bar_count=32,
            initial_mode="bubble",
            engine_factory=lambda _bc: engine,
        )
        # Exactly one controller for this generation, tagged with it.
        assert owner.controller.runtime_generation == 40

        owner.configure(logical_kwargs=_BUBBLE_CONFIG, playing=True)
        assert engine.spectrum_shaping_calls == [False]
        assert owner.controller.enabled is True
        assert owner.controller.engine is not None
        assert owner.controller.logical_tick_state._bubble_big_count == 8

        identity = owner.bind(engine_generation=6, activation_id=9)
        assert identity.runtime_generation == 40
        assert identity.engine_generation == 6
        assert identity.activation_id == 9
        assert identity.mode_id == "bubble"
        assert runtime.scene_controller.visualizer_render_identity == identity

        owner.start()
        logical = owner.controller.logical_runtime
        assert logical is not None
        assert logical.is_running() is True
        assert engine.acquire_count == 1
        owner._committed_layout_profile_resolver = lambda _mode: None

        assert owner.retire() is True
        # The sole logical runtime is joined/stopped and detached from the controller.
        assert logical.is_running() is False
        assert owner.controller.logical_runtime is None
        assert engine.release_count == 1
        assert owner._sync is None
        assert owner._pending_mode_activation is None
        assert owner._presentation_resolver is None
        assert owner._committed_layout_profile_resolver is None
        assert owner._runtime is None
        assert owner.presentation_runtime is None
        assert owner.render_identity is None
        # Idempotent.
        assert owner.retire() is False
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_prestart_playback_observation_defers_capture_until_acquired_and_bound(qt_app,monkeypatch):
    _quiet_tick(monkeypatch)
    runtime,factory=_make_runtime(qt_app,54)
    class Engine(_Engine):
        manager=None;admissions=0;wake_count=0
        def set_thread_manager(self,manager):self.manager=manager
        def ensure_started(self):
            assert self.manager is manager and self.acquire_count>0
            self.admissions+=1
        def wake(self):self.wake_count+=1;self.ensure_started()
    manager=object();engine=Engine()
    owner=_make_owner(runtime,bar_count=32,initial_mode='bubble',engine_factory=lambda _:engine)
    try:
        owner.configure(logical_kwargs=_BUBBLE_CONFIG,playing=False,thread_manager=manager)
        owner.bind(engine_generation=0,activation_id=0)
        owner.set_playing(True)
        assert engine.wake_count==0 and engine.admissions==0
        owner.start()
        assert engine.admissions==1 and engine.acquire_count==1
        owner.set_playing(True)
        assert engine.admissions==1
        owner.set_playing(False);owner.set_playing(True)
        assert engine.wake_count==1 and engine.admissions==2
    finally:
        owner.retire();runtime.close_runtime();factory.deleteLater();qt_app.processEvents()


@pytest.mark.qt
@pytest.mark.parametrize('fail',(False,True))
def test_cold_source_paused_start_and_failed_admission_release_correctly(qt_app,monkeypatch,fail):
    _quiet_tick(monkeypatch);runtime,factory=_make_runtime(qt_app,55)
    class Engine(_Engine):
        admissions=0
        def set_thread_manager(self,manager):self.manager=manager
        def ensure_started(self):
            self.admissions+=1
            raise RuntimeError('capture admission failed')
    engine=Engine();owner=_make_owner(runtime,bar_count=32,initial_mode='bubble',engine_factory=lambda _:engine)
    try:
        owner.configure(logical_kwargs=_BUBBLE_CONFIG,playing=False,thread_manager=object())
        owner.bind(engine_generation=0,activation_id=0)
        owner.set_playing(True)
        if not fail:owner.set_playing(False)
        if fail:
            with pytest.raises(RuntimeError,match='capture admission failed'):owner.start()
            assert not owner._started and not owner._engine_acquired
            assert owner.controller.logical_runtime is None and engine.release_count==1
        else:
            owner.start()
            assert engine.admissions==0 and engine.acquire_count==1
    finally:
        owner.retire();runtime.close_runtime();factory.deleteLater();qt_app.processEvents()
    assert engine.release_count==1


@pytest.mark.qt
@pytest.mark.parametrize('mode,visible',(('waveform_ribbon',True),('spectrum',False)))
def test_persistent_waveform_world_publishes_while_current_audio_is_pending(qt_app,monkeypatch,mode,visible):
    _quiet_tick(monkeypatch);runtime,factory=_make_runtime(qt_app,56)
    owner=_make_owner(runtime,bar_count=32,initial_mode=mode,engine_factory=lambda _:_Engine())
    try:
        owner.configure(logical_kwargs={'mode':mode},playing=True)
        state=owner.controller.logical_tick_state
        state._waiting_for_fresh_engine_frame=True
        monkeypatch.setattr(tick_pipeline,'consume_engine_bars',lambda *_:(False,False))
        seen=[]
        monkeypatch.setattr(tick_pipeline,'_publish_logical_state',lambda *_,**kw:seen.append(kw.get('present_frame',True)))
        tick_pipeline.logical_tick(state)
        assert seen==[visible]
    finally:owner.retire();runtime.close_runtime();factory.deleteLater();qt_app.processEvents()




@pytest.mark.qt
def test_publication_wake_coalesces_duplicate_qt_events(qt_app) -> None:
    deliveries: list[int] = []
    wake = QuickVisualizerPublicationWake(lambda: deliveries.append(1) or True)
    try:
        wake.request()
        wake.request()
        wake.request()
        assert wake.pending is True
        qt_app.processEvents()
        assert deliveries == [1]
        assert wake.pending is False

        wake.request()
        qt_app.processEvents()
        assert deliveries == [1, 1]
    finally:
        wake.close()


@pytest.mark.qt
def test_bound_but_never_started_owner_retires_publication_wake(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 43)
    try:
        owner = _make_owner(
            runtime, bar_count=32, initial_mode="bubble",
            engine_factory=lambda _bc: _Engine(),
        )
        owner.configure(logical_kwargs=_BUBBLE_CONFIG, playing=True)
        owner.bind(engine_generation=7, activation_id=11)
        wake = owner._publication_wake
        assert wake is not None
        assert owner.controller.logical_mailbox._wake_callback.__self__ is wake

        assert owner.retire() is True
        assert owner.controller.logical_mailbox._wake_callback is None
        assert wake._closed is True
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_generation_replacement_builds_fresh_owner_no_duplicate(qt_app, monkeypatch) -> None:
    _quiet_tick(monkeypatch)
    first_runtime, first_factory = _make_runtime(qt_app, 41)
    try:
        first = _make_owner(
            first_runtime, bar_count=32, initial_mode="bubble",
            engine_factory=lambda _bc: _Engine(),
        )
        first.configure(logical_kwargs=_BUBBLE_CONFIG, playing=True)
        first.bind(engine_generation=1, activation_id=1)
        first.start()
        first_logical = first.controller.logical_runtime
        assert first_logical.is_running() is True

        # Replacement retires the old owner's sole logical runtime first.
        assert first.retire() is True
        assert first_logical.is_running() is False
        assert first._runtime is None
        assert first.presentation_runtime is None
        assert first.render_identity is None
    finally:
        first_runtime.close_runtime()
        first_factory.deleteLater()
        qt_app.processEvents()

    second_runtime, second_factory = _make_runtime(qt_app, 42)
    try:
        second = _make_owner(
            second_runtime, bar_count=32, initial_mode="bubble",
            engine_factory=lambda _bc: _Engine(),
        )
        second.configure(logical_kwargs=_BUBBLE_CONFIG, playing=True)
        # A replacement generation owns its own distinct controller + logical runtime.
        assert second.controller is not first.controller
        assert second.controller.runtime_generation == 42
        second.bind(engine_generation=2, activation_id=2)
        second.start()
        assert second.controller.logical_runtime is not first_logical
        assert second.controller.logical_runtime.is_running() is True
        second.retire()
    finally:
        second_runtime.close_runtime()
        second_factory.deleteLater()
        qt_app.processEvents()


def test_display_transfer_moves_publication_edge_without_recreating_controller() -> None:
    class _Scene:
        def __init__(self) -> None:
            self.sinks = []
            self.double = []
            self.middle = []
            self.image_listeners = []
            self.framed_view_sinks = []
            self.presentation_image = None

        def set_visualizer_viewport_config_sink(self, sink, *, framed_view_sink=None, motion_span_sink=None):
            self.sinks.append(sink)
            self.framed_view_sinks.append(framed_view_sink)

        def set_presentation_image_listener(self, listener):
            self.image_listeners.append(listener)

        def set_visualizer_double_click_admission(self, value):
            self.double.append(value)

        def set_visualizer_middle_click_admission(self, value):
            self.middle.append(value)

    def _runtime():
        scene = _Scene()
        runtime = SimpleNamespace(
            runtime_generation=17,
            screen_index=0,
            scene_controller=scene,
        )
        runtime.bind_visualizer_viewport_config = scene.set_visualizer_viewport_config_sink
        return runtime

    source, target = _runtime(), _runtime()
    owner = _make_owner(source, bar_count=8, initial_mode="bubble")
    controller = owner.controller

    class _Wake:
        def __init__(self) -> None:
            self.requests = 0
            self.closed = False

        def request(self) -> None:
            self.requests += 1

        def close(self) -> None:
            self.closed = True

    wake = _Wake()
    owner._publication_wake = wake
    owner._bound = True
    owner._started = True
    # Simulate a logical publication already waiting while CUSTOM moves the
    # retained visualizer item. Transfer must wake the *same* single owner on
    # the target presentation edge rather than recreate a pacer/controller.
    controller.logical_mailbox.publish(
        SimpleNamespace(), generation=17, activation_id=1
    )

    assert owner.set_presentation_runtime(target) is True
    assert owner.controller is controller
    assert owner.presentation_runtime is target
    assert owner._runtime is target
    assert wake.requests == 1
    assert source.scene_controller.sinks[-1] is None
    # The reflected wallpaper follows the photograph of the display the Visualizer is on.
    assert source.scene_controller.image_listeners[-1] is None
    assert target.scene_controller.image_listeners[-1] == owner._refresh_backdrop
    assert target.scene_controller.sinks[-1] == controller.set_custom_viewport_override
    # The drawn card's framed view follows the display too (N0.4).
    assert target.scene_controller.framed_view_sinks[-1] == controller.set_framed_view

    assert owner.retire() is True
    assert wake.closed is True
    assert controller.logical_mailbox._wake_callback is None
    assert target.scene_controller.sinks[-1] is None

def test_fresh_visualizer_sync_requires_a_retained_item_update_request() -> None:
    class _Scene:
        @staticmethod
        def request_visualizer_present() -> bool:
            return False

    owner = object.__new__(QuickDisplayVisualizerOwner)
    owner._retired = False
    owner._presentation_runtime = SimpleNamespace(scene_controller=_Scene())

    with pytest.raises(
        RuntimeError,
        match="fresh visualizer publication has no retained presentation item",
    ):
        owner._request_retained_present()


def test_visualizer_presentation_is_not_owned_by_the_continuous_frame_pacer() -> None:
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "rendering" / "quick" / "frame_pacer.py").read_text(encoding="utf-8")
    owner_source = (Path(__file__).resolve().parents[1] / "widgets" / "spotify_visualizer" / "quick_display_visualizer_owner.py").read_text(encoding="utf-8")
    assert "set_visualizer_active" not in source
    assert "set_visualizer_sync" not in source
    assert "logical_mailbox.set_wake_callback" in owner_source
    assert "request_visualizer_present" in owner_source
