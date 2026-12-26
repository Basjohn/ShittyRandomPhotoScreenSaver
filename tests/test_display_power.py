"""Console display power: one event-driven authority pauses every per-frame consumer and resumes them clean.

Each test drives a production seam (the real window procedure, the authority's queued dispatch, the logical
runtime's park, the owners' power edges) and carries a negative control that the pre-authority code fails: there
was no listener, no park and no rebase, so a display-off changed nothing and a resume integrated the whole gap.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from core.display_power import (
    DisplayPowerAuthority,
    InertDisplayPowerBackend,
    create_display_power_backend,
    mutter_power_save_mode_is_on,
)
from core.shader_preparation import running
from engine.application_kernel import ApplicationKernel

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="needs the real Windows message pump")


class _Backend:
    name = "test"

    def __init__(self, *_args, **_kwargs):
        self.started = self.closed = 0

    def start(self):
        self.started += 1
        return True

    def close(self):
        self.closed += 1


def _authority(qt_app):
    backends = []

    def factory(*args, **kwargs):
        backends.append(_Backend())
        return backends[-1]

    authority = DisplayPowerAuthority(backend_factory=factory)
    edges = []
    authority.power_changed.connect(lambda on, generation: edges.append((on, generation)))
    authority.start()
    return authority, edges, backends


# -- authority: coalescing, generations, retirement -------------------------------------------------------------

def test_a_burst_in_one_event_loop_turn_is_one_edge_and_a_round_trip_is_none(qt_app):
    authority, edges, _ = _authority(qt_app)
    for state in (0, 1, 0):
        authority.deliver_console_state(state)
    assert edges == []                     # queued, never re-entrant from the delivering call
    qt_app.processEvents()
    assert edges == [(False, 1)] and authority.is_on is False
    authority.deliver_console_state(1)
    authority.deliver_console_state(0)     # off -> on -> off ends where it started: no rebuild, no edge
    qt_app.processEvents()
    assert edges == [(False, 1)] and authority.generation == 1
    authority.deliver_console_state(2)     # dimmed counts as on
    qt_app.processEvents()
    assert edges == [(False, 1), (True, 2)]
    authority.deliver_console_state(1)     # dimmed -> on is not an edge
    qt_app.processEvents()
    assert edges == [(False, 1), (True, 2)]
    assert authority.describe()["coalesced"] >= 3


def test_retirement_closes_the_backend_once_and_ignores_later_deliveries(qt_app):
    authority, edges, backends = _authority(qt_app)
    authority.deliver_console_state(0)
    authority.retire()
    authority.retire()
    qt_app.processEvents()
    assert backends[0].closed == 1 and edges == [] and authority.is_retired
    authority.deliver_console_state(0)
    qt_app.processEvents()
    assert edges == []
    with pytest.raises(RuntimeError):
        authority.start()


def test_an_unregistrable_platform_source_falls_back_to_the_explicit_inert_backend(qt_app):
    class Failing(_Backend):
        def start(self):
            return False

    authority = DisplayPowerAuthority(backend_factory=lambda *a, **k: Failing())
    authority.start()
    assert isinstance(authority.backend, InertDisplayPowerBackend) and authority.is_on
    authority.retire()


def test_inert_and_linux_mapping_report_on_unless_the_platform_says_off(qt_app, monkeypatch):
    # The Linux branch itself is exercised in tests/test_linux_display_power.py; this is the shared contract.
    monkeypatch.setattr(sys, "platform", "sunos5")
    backend = create_display_power_backend(lambda _s: None, lambda _o: None)
    assert isinstance(backend, InertDisplayPowerBackend) and backend.start() is True
    assert [mutter_power_save_mode_is_on(v) for v in (0, 1, 2, 3, -1, "x", None)] == [
        True, False, False, False, None, None, None]


# -- the Windows production seam --------------------------------------------------------------------------------

@windows_only
def test_the_real_window_procedure_turns_the_console_state_into_one_edge_and_unregisters(qt_app):
    from ctypes import wintypes

    from core.windows.display_power_notifier import (
        GUID, PBT_POWERSETTINGCHANGE, WM_POWERBROADCAST, WindowsDisplayPowerNotifier, display_state_payload,
    )

    user32 = ctypes.WinDLL("user32")
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    user32.IsWindow.argtypes = [wintypes.HWND]
    authority = DisplayPowerAuthority()
    edges = []
    authority.power_changed.connect(lambda on, generation: edges.append((on, generation)))
    authority.start()
    notifier = authority.backend
    assert isinstance(notifier, WindowsDisplayPowerNotifier) and notifier.registered
    hwnd = notifier.hwnd
    qt_app.processEvents()                 # Windows' immediate current-state notification (on): no edge
    if not authority.is_on:
        authority.retire()
        pytest.skip("the console display is really off")
    assert edges == []

    def send(payload):
        return user32.SendMessageW(hwnd, WM_POWERBROADCAST, PBT_POWERSETTINGCHANGE, ctypes.addressof(payload))

    # Negative controls: another power setting, and another broadcast kind, are not the display state.
    other = GUID(0x02731015, 0x4510, 0x4526, (ctypes.c_ubyte * 8)(0x99, 0xE6, 0xE5, 0xA1, 0x7E, 0xBD, 0x1A, 0xEA))
    send(display_state_payload(0, setting=other))
    user32.SendMessageW(hwnd, WM_POWERBROADCAST, 0x0004, 0)    # PBT_APMSUSPEND
    qt_app.processEvents()
    assert edges == [] and authority.is_on

    assert send(display_state_payload(0)) == 1
    qt_app.processEvents()
    assert edges == [(False, 1)]
    send(display_state_payload(1))
    qt_app.processEvents()
    assert edges == [(False, 1), (True, 2)]

    authority.retire()
    assert not notifier.registered and not user32.IsWindow(hwnd)


# -- the logical runtime parks with no cadence and resumes on a fresh deadline sequence --------------------------

def _counting_runtime(**kwargs):
    from widgets.spotify_visualizer.logical_runtime import VisualizerLogicalRuntime

    steps, stepped = [], threading.Event()

    def step(now):
        steps.append(now)
        stepped.set()

    return VisualizerLogicalRuntime(step=step, interval_s=0.005, generation=0, **kwargs), steps, stepped


def test_a_parked_logical_runtime_takes_no_steps_and_resumes_without_counting_the_gap():
    runtime, steps, stepped = _counting_runtime()
    runtime.start()
    try:
        assert stepped.wait(2.0)
        assert runtime.park() is True and runtime.is_parked()
        parked_at = len(steps)
        time.sleep(0.25)                   # ~50 deadlines of wall time
        assert len(steps) == parked_at     # no cadence at all while parked
        skipped = runtime.describe()["skipped_deadlines"]
        stepped.clear()
        assert runtime.unpark() is True
        assert stepped.wait(2.0)
        # The parked interval is not a run of missed deadlines (it would be ~50 on a continuing sequence).
        assert runtime.describe()["skipped_deadlines"] - skipped < 5
        assert runtime.describe()["parks"] == 1
    finally:
        assert runtime.stop() is True      # stop also releases a parked loop


def test_stop_releases_a_parked_runtime_and_a_runtime_started_parked_never_steps():
    runtime, steps, _ = _counting_runtime(parked=True)
    runtime.start()
    time.sleep(0.05)
    assert steps == [] and runtime.is_parked()
    assert runtime.stop(timeout_s=2.0) is True and not runtime.is_running()


def test_the_controller_keeps_the_park_request_for_a_runtime_started_later():
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    controller = VisualizerRuntimeController(runtime_generation=0, engine_factory=lambda _n: None)
    steps = []
    assert controller.set_logical_parked(True) is True
    runtime = controller.start_logical_runtime(step=steps.append, interval_s=0.005)
    try:
        time.sleep(0.05)
        assert steps == [] and runtime.park_requested
        controller.set_logical_parked(False)
        deadline = time.monotonic() + 2.0
        while not steps and time.monotonic() < deadline:
            time.sleep(0.005)
        assert steps
    finally:
        controller.stop_logical_runtime()


# -- resume integrates no parked gap -----------------------------------------------------------------------------

def test_resume_rebase_keeps_an_unclamped_phase_from_integrating_the_parked_hours():
    from tests.test_neon_terrain_reaction import _advance, _lanes
    from widgets.spotify_visualizer.shockwave_frame_runtime import ShockwaveGridFrameRuntime
    from widgets.spotify_visualizer.tick_pipeline import rebase_logical_clocks_after_park

    hit = _lanes(1, 3, 1, 1, 1)
    control, resumed = ShockwaveGridFrameRuntime(), ShockwaveGridFrameRuntime()
    for runtime in (control, resumed):
        for t in (10.0, 10.011, 10.022):
            _advance(runtime, t, hit)
    before = resumed._terrain_phase
    state = SimpleNamespace(_last_update_ts=10.022, _bubble_last_tick_ts=10.022, _perf_tick_last_ts=10.022)
    assert rebase_logical_clocks_after_park(state, (resumed, object())) == 1
    assert (state._last_update_ts, state._bubble_last_tick_ts, state._perf_tick_last_ts) == (-1.0, 0.0, None)
    later = 10.022 + 3 * 3600.0
    resumed_phase = _advance(resumed, later, hit).phase
    # Negative control: the old resume integrated three hours of phase in one step.
    assert abs(_advance(control, later, hit).phase - before) > 1.0
    assert resumed_phase == pytest.approx(before)
    # Warm state survives the rebase: the next ordinary step advances from it.
    assert _advance(resumed, later + 0.011, hit).phase != pytest.approx(0.0)


def test_every_dt_integrating_mode_state_exposes_the_rebase():
    from widgets.spotify_visualizer.devcurve_frame_runtime import DevCurveFrameRuntime
    from widgets.spotify_visualizer.extruded_bubble_frame_runtime import ExtrudedBubbleFrameRuntime
    from widgets.spotify_visualizer.oscilloscope_frame_runtime import OscilloscopeFrameRuntime
    from widgets.spotify_visualizer.sphere_frame_runtime import SphereFrameRuntime
    from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime

    eb, waveform, sphere = ExtrudedBubbleFrameRuntime(), WaveformRibbonFrameRuntime(), SphereFrameRuntime()
    eb._last_ts = waveform._last_ts = 5.0
    sphere._activation_identity, sphere._last_ts = (0, 0, 0), 5.0
    devcurve, scope = DevCurveFrameRuntime(), OscilloscopeFrameRuntime()
    devcurve._last_timestamp = scope._last_timestamp = 5.0
    for runtime in (eb, waveform, sphere, devcurve, scope):
        runtime.rebase_clock()
    assert eb._last_ts is None and waveform._last_ts is None and sphere._last_ts is None
    assert devcurve._last_timestamp == 0.0 and scope._last_timestamp == 0.0


# -- consumers: frame pacer, display runtime, Visualizer owner, DisplayManager, engine, clock ---------------------

def test_power_suspension_stops_transition_frames_independently_of_visibility():
    from tests.test_qtquick_frame_pacer import _pacer

    pacer, window, native = _pacer()
    pacer.set_transition_active(True)
    assert pacer.is_active() and native.calls[-1][0] is True
    assert pacer.set_power_suspended(True) is True
    assert not pacer.is_active() and native.calls[-1][0] is False
    assert pacer.set_power_suspended(True) is False
    pacer.pause()                                  # hidden while off: power-on must not restart frames
    pacer.set_power_suspended(False)
    assert not pacer.is_active()
    pacer.resume()
    assert pacer.is_active() and native.calls[-1][0] is True
    assert pacer.describe()["power_suspended"] is False


def test_display_runtime_off_snaps_the_transition_and_suspends_its_frames():
    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.state import QuickRuntimePhase
    from tests.test_qtquick_frame_pacer import _pacer

    pacer, _window, _native = _pacer()
    pacer.set_transition_active(True)
    cancelled, float_power = [], []
    fake = SimpleNamespace(_phase=QuickRuntimePhase.VISIBLE, _pacer=pacer,
                           _transition=SimpleNamespace(cancel_current=lambda *, reason: cancelled.append(reason)),
                           _scene=SimpleNamespace(set_paused_float_power=float_power.append))
    assert QuickDisplayRuntime.set_display_power(fake, False) is True
    assert cancelled == ["display-power-off"] and not pacer.is_active()
    assert QuickDisplayRuntime.set_display_power(fake, True) is True
    assert cancelled == ["display-power-off"] and pacer.is_active()
    assert float_power == [False, True]                    # PAUSED Float's tick follows the power (decision 15)
    fake._phase = QuickRuntimePhase.RETIRING
    assert QuickDisplayRuntime.set_display_power(fake, False) is False


class _Engine:
    def __init__(self):
        self.refs, self.events = 0, []
        self.playing = None          # the playback state the owner last gave it

    def acquire(self):
        self.refs += 1
        self.events.append("acquire")

    def release(self):
        self.refs -= 1
        self.events.append("release")

    def ensure_started(self):
        self.events.append("ensure_started")

    def set_playback_state(self, playing):
        self.playing = bool(playing)

    def get_latest_authoritative_frame(self):
        return 12.0, 3, 4

    def get_generation_id(self):
        return 3

    def get_activation_id(self):
        return 4

    def get_authoritative_frame_commit_seq(self):
        return 77

    def end_session(self):
        self.events.append("end_session")


def _owner(engine):
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    controller = VisualizerRuntimeController(runtime_generation=0, engine_factory=lambda _n: engine)
    controller.ensure_engine()
    controller.playing = True
    owner = QuickDisplayVisualizerOwner.__new__(QuickDisplayVisualizerOwner)
    owner._retired, owner._started, owner._controller = False, True, controller
    owner._unparked, owner._engine_released_for_park = True, False
    # Unbound (no render admission): a session's end holds and reveals nothing, so only the logical side is exercised.
    owner._bound, owner._mode_transition_phase = False, "idle"
    engine.acquire()
    owner._engine_acquired = True
    return owner, controller


def _park_and_resume(park, unpark, *, ends_session):
    """In process, through one park reason: the park releases capture and clears the reader once; the resume
    reacquires, arms the fresh-frame fence and rebases the clocks. ``ends_session``: the engine's session ends at the
    park (6B-1: display power and the pauses, ``BeatEngine.end_session`` after the release), or not (the Settings
    session's warm park)."""
    engine = _Engine()
    owner, controller = _owner(engine)
    steps = []
    owner._say_whether_it_runs()
    assert running.any_runs()                                   # the app compiles nothing ahead meanwhile
    runtime = controller.start_logical_runtime(step=steps.append, interval_s=0.005)
    state = controller.logical_tick_state
    try:
        deadline = time.monotonic() + 2.0
        while not steps and time.monotonic() < deadline:
            time.sleep(0.005)
        controller.logical_mailbox.publish(object(), generation=0)
        assert park(owner) is True
        assert runtime.is_parked() and controller.logical_mailbox.peek() is None
        assert engine.refs == 0 and not running.any_runs()
        assert engine.events[-2:] == (["release", "end_session"] if ends_session else ["acquire", "release"])
        assert owner._session_ended is ends_session
        events = list(engine.events)
        assert park(owner) is False                             # idempotent: no double release, no second end
        assert engine.events == events
        state._last_update_ts = 99.0
        assert unpark(owner) is True
        assert engine.refs == 1 and engine.events[-2:] == ["acquire", "ensure_started"]
        assert engine.playing is (True if ends_session else None)   # the renewal carries Media's state (warm: kept)
        assert engine.events.count("end_session") == (1 if ends_session else 0)
        assert state._waiting_for_fresh_engine_frame is True and state._pending_engine_frame_epoch == 77
        assert state._last_update_ts == -1.0                    # rebased while parked
        assert not runtime.park_requested and controller.logical_runtime is runtime
        assert owner._session_ended is False and owner.is_unparked and running.any_runs()
    finally:
        running.tell(owner, False)
        controller.stop_logical_runtime()


def test_visualizer_off_ends_the_session_and_on_renews_it_fenced_and_rebased():
    _park_and_resume(lambda owner: owner.set_display_power(False), lambda owner: owner.set_display_power(True),
                     ends_session=True)


def test_the_settings_session_park_is_warm_released_and_resumed_fenced_and_rebased():
    from widgets.spotify_visualizer.visualizer_park import PARK_REASON_SETTINGS_SESSION

    _park_and_resume(lambda owner: owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True),
                     lambda owner: owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False), ends_session=False)


def _idle_layout_owner():
    """A real ``QuickCustomLayoutOwner`` with no session open (the edge's Edit close, ``_close_edit_for_pause``, finds
    nothing to cancel; its own behaviour is ``test_qtquick_custom_layout_owner.py``'s)."""
    from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner

    return QuickCustomLayoutOwner(settings_manager=None, participants_provider=lambda: (),
                                  visualizer_provider=lambda: (None, None), reload_request=lambda _kind: None)


def test_display_manager_applies_edges_in_generation_order_to_units_and_owner():
    from engine.display_manager import DisplayManager
    from rendering.quick.display_unit import QuickDisplayUnit

    calls = []
    unit = QuickDisplayUnit.__new__(QuickDisplayUnit)
    unit._retired, unit._screen_index = False, 1
    unit._runtime = SimpleNamespace(
        set_display_power=lambda on: calls.append(("runtime", on)) or True,
        scene_controller=SimpleNamespace(set_ordinary_widgets_held=lambda held: calls.append(("widget work", held))))
    from tests._display_manager_doubles import bare_display_manager, visualizer_owner_double

    # The bare SimpleNamespace() display is deliberate: a display entry that is not a unit must be skipped.
    manager = bare_display_manager(
        _retired=False, displays=[unit, SimpleNamespace()], _display_power_on=True, _display_power_generation=0,
        _quick_visualizer_owner=visualizer_owner_double(
            None, set_display_power=lambda on: calls.append(("owner", on))),
        _quick_custom_layout_owner=_idle_layout_owner(),
        _refresh_all_quick_context_menus=lambda: calls.append(("menus",)))     # no Edit row while dark
    assert DisplayManager.set_display_power(manager, False, generation=2) == 1
    off = [("runtime", False), ("owner", False), ("widget work", True), ("menus",)]
    assert calls == off and manager.display_power_on is False
    assert DisplayManager.set_display_power(manager, True, generation=1) == 0   # stale edge
    assert calls == off and manager.display_power_on is False


def test_paused_and_dark_hold_the_same_widget_work_until_neither_holds():
    """Decision 2's one rule (C4), through the pause owner and the manager to each display: before it, the displays
    going off left every provider fetching."""
    from engine.pause_owner import PAUSE_USER
    from rendering.quick.display_unit import QuickDisplayUnit
    from tests._display_manager_doubles import bare_display_manager, bound_pause_owner, display_runtime_double

    held = []
    unit = QuickDisplayUnit.__new__(QuickDisplayUnit)
    unit._retired, unit._screen_index = False, 0
    unit._runtime = display_runtime_double()
    unit._runtime.set_display_power = lambda _on: True
    unit._runtime.scene_controller.set_ordinary_widgets_held = lambda value: held.append(value)
    manager = bare_display_manager(_retired=False, displays=[unit], _quick_custom_layout_owner=_idle_layout_owner(),
                                   _refresh_all_quick_context_menus=lambda: None,
                                   _fade_settings_paused=lambda _target, *, start: None)
    owner = bound_pause_owner(manager)
    assert not owner.state.work_held
    owner.set_display_power(False, generation=1)
    assert held[-1] is True and owner.state.work_held
    owner.set_reason(PAUSE_USER, True)
    owner.set_display_power(True, generation=2)         # awake under a pause: still held
    assert held[-1] is True and owner.state.work_held
    owner.set_display_power(False, generation=3)
    owner.set_reason(PAUSE_USER, False)                 # resumed in the dark: still held
    assert held[-1] is True and owner.state.work_held
    owner.set_display_power(True, generation=4)
    assert held[-1] is False and not owner.state.work_held


@pytest.mark.parametrize("holds", [("pause",), ("dark",), ("pause", "dark"), ("dark", "pause")])
def test_the_rss_refresh_and_medias_reconcile_wait_and_catch_up_once(qt_app, monkeypatch, holds):
    """The two timers no display owns (C4). Neither asked about a pause or the dark before."""
    from core.threading.manager import ThreadManager
    from engine.engine_rss import background_refresh_rss
    from engine.pause_owner import PAUSE_USER
    from engine.screensaver_engine import EngineState, ScreensaverEngine
    from widgets import media_runtime

    jobs, reconciles = [], []
    engine = ScreensaverEngine()
    engine._state = EngineState.RUNNING
    engine.thread_manager = SimpleNamespace(submit_io_task=lambda task, category: jobs.append(category))
    engine.image_queue = SimpleNamespace(get_all_images=lambda: [])
    engine.rss_coordinator = SimpleNamespace(is_stopped=False, source_count=1)
    engine._display_selection_suspended = lambda: False
    monkeypatch.setattr("engine.engine_rss.get_rss_background_cap", lambda _engine: 30)
    media = media_runtime._SharedMediaRuntimeOwner(provider="spotify", thread_manager=ThreadManager,
                                                   runtime_generation=7, controller=SimpleNamespace())
    media._running = True
    media.refresh = lambda **kwargs: reconciles.append(kwargs["reason"])
    monkeypatch.setitem(media_runtime._SharedMediaRuntimeOwner.owners._owners, ("runtime", 7), media)
    generation = iter(range(1, 10))

    def apply(hold, on):
        if hold == "pause":
            engine.pause_owner.set_reason(PAUSE_USER, on)
        else:
            engine.pause_owner.set_display_power(not on, generation=next(generation))

    def due():
        background_refresh_rss(engine)
        media._reconcile()

    try:
        due()
        assert len(jobs) == 1 and len(reconciles) == 1          # running: both do their work
        for hold in holds:
            apply(hold, True)
        for hold in holds:
            apply(hold, False)
        assert len(jobs) == 1 and len(reconciles) == 1          # nothing fell due: nothing to catch up
        for hold in holds:
            apply(hold, True)
        for _ in range(5):
            due()
        assert len(jobs) == 1 and len(reconciles) == 1          # held
        for index, hold in enumerate(holds):
            apply(hold, False)
            last = index == len(holds) - 1
            assert len(jobs) == len(reconciles) == (2 if last else 1)
    finally:
        media._running = False
        media_runtime.reset_shared_media_runtime_for_tests()
        engine._state = EngineState.SHUTTING_DOWN


def test_a_pause_never_loads_media_that_is_switched_off(qt_app, monkeypatch):
    import sys

    from engine.pause_owner import PAUSE_USER
    from engine.screensaver_engine import ScreensaverEngine

    engine = ScreensaverEngine()
    monkeypatch.delitem(sys.modules, "widgets.media_runtime", raising=False)
    engine.pause_owner.set_reason(PAUSE_USER, True)
    engine.pause_owner.set_reason(PAUSE_USER, False)
    assert "widgets.media_runtime" not in sys.modules


def _auto_pause_off(owner):
    """The engine's AUTO-PAUSE, switched off (its default)."""
    from engine.auto_pause import AutoPause

    return AutoPause(owner, lambda _key: False)


def test_engine_pauses_rotation_and_clock_and_resumes_with_a_fresh_hold(monkeypatch):
    from engine.screensaver_engine import EngineState, ScreensaverEngine
    import widgets.clock_ticker as clock_ticker

    class Timer:
        def __init__(self):
            self.active, self.starts = True, 0

        def isActive(self):  # noqa: N802
            return self.active

        def stop(self):
            self.active = False

        def start(self):
            self.active, self.starts = True, self.starts + 1

        def interval(self):
            return 30_000

    ticker = []
    monkeypatch.setattr(clock_ticker, "get_global_clock_ticker",
                        lambda: SimpleNamespace(set_display_power_suspended=ticker.append))
    applied = []
    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.kernel = ApplicationKernel()
    engine._state = EngineState.RUNNING
    engine._rotation_timer = timer = Timer()
    engine._display_power = authority = SimpleNamespace(generation=1, is_on=False)
    from engine.pause_owner import PauseOwner

    # The edge registers with the pause owner, whose sink (the live generation) applies it.
    engine.pause_owner = PauseOwner()
    engine.auto_pause = _auto_pause_off(engine.pause_owner)
    engine.pause_owner.bind(SimpleNamespace(apply_pause_state=lambda state, previous: applied.append(
        (state.display_power_on, state.display_power_generation)) if previous is not None else None))
    engine._display_selection_suspended = lambda: False
    engine._on_display_power_changed(False, 1)
    assert not timer.active and applied == [(False, 1)] and ticker == [True]
    engine._on_display_power_changed(True, 0)                   # stale: ignored
    assert not timer.active and applied == [(False, 1)]
    authority.generation, authority.is_on = 2, True
    engine._on_display_power_changed(True, 2)
    assert timer.active and timer.starts == 1 and applied[-1] == (True, 2) and ticker == [True, False]


def test_one_power_edge_pauses_the_whole_chain_and_the_next_resumes_it(qt_app, monkeypatch):
    """Authority -> engine -> DisplayManager -> display runtime + Visualizer owner, through production methods."""
    from engine.display_manager import DisplayManager
    from engine.screensaver_engine import EngineState, ScreensaverEngine
    from rendering.quick.display_unit import QuickDisplayUnit
    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.state import QuickRuntimePhase
    from tests.test_qtquick_frame_pacer import _pacer
    import widgets.clock_ticker as clock_ticker

    monkeypatch.setattr(clock_ticker, "get_global_clock_ticker",
                        lambda: SimpleNamespace(set_display_power_suspended=lambda _s: None))
    authority, _edges, _ = _authority(qt_app)
    pacer, _window, _native = _pacer()
    pacer.set_transition_active(True)
    display_runtime = SimpleNamespace(_phase=QuickRuntimePhase.VISIBLE, _pacer=pacer,
                                      _transition=SimpleNamespace(cancel_current=lambda *, reason: True),
                                      _scene=SimpleNamespace(set_paused_float_power=lambda _on: True),
                                      scene_controller=SimpleNamespace())
    display_runtime.set_display_power = lambda on: QuickDisplayRuntime.set_display_power(display_runtime, on)
    unit = QuickDisplayUnit.__new__(QuickDisplayUnit)
    unit._retired, unit._screen_index, unit._runtime = False, 0, display_runtime
    engine_source = _Engine()
    owner, controller = _owner(engine_source)
    steps = []
    logical = controller.start_logical_runtime(step=steps.append, interval_s=0.005)
    from tests._display_manager_doubles import bare_display_manager, bound_pause_owner

    try:            # from the logical runtime's start: a failing setup must still stop its thread (else the run hangs)
        manager = bare_display_manager(_retired=False, displays=[unit], _quick_visualizer_owner=owner,
                                       _display_power_on=True, _display_power_generation=0,
                                       _quick_custom_layout_owner=_idle_layout_owner(),
                                       _refresh_all_quick_context_menus=lambda: None)
        engine = ScreensaverEngine.__new__(ScreensaverEngine)
        engine.kernel = ApplicationKernel()
        engine._state, engine._rotation_timer, engine.display_manager = EngineState.RUNNING, None, manager
        engine.pause_owner = bound_pause_owner(manager)
        engine.auto_pause = _auto_pause_off(engine.pause_owner)
        engine._display_power = authority
        engine._display_selection_suspended = lambda: False
        authority.power_changed.connect(engine._on_display_power_changed)
        authority.deliver_console_state(0)
        assert pacer.is_active() and not logical.is_parked()      # nothing acts inside the delivering call
        qt_app.processEvents()
        assert not pacer.is_active() and logical.is_parked() and engine_source.refs == 0
        assert engine_source.events[-2:] == ["release", "end_session"] and owner._session_ended   # 6B-1
        parked_steps = len(steps)
        time.sleep(0.05)
        assert len(steps) == parked_steps
        authority.deliver_console_state(1)
        qt_app.processEvents()
        assert pacer.is_active() and not logical.park_requested and engine_source.refs == 1
        assert not owner._session_ended                          # renewed
        deadline = time.monotonic() + 2.0
        while len(steps) == parked_steps and time.monotonic() < deadline:
            time.sleep(0.005)
        assert len(steps) > parked_steps
    finally:
        controller.stop_logical_runtime()
        authority.retire()


def test_the_engine_settles_auto_pause_before_it_applies_the_wake(monkeypatch):
    """C9: due in the dark, the wake is one edge, to a paused saver; nothing is told "on and running" in between."""
    import widgets.clock_ticker as clock_ticker
    from engine.auto_pause import AutoPause
    from engine.pause_owner import PauseOwner
    from engine.screensaver_engine import EngineState, ScreensaverEngine

    monkeypatch.setattr(clock_ticker, "get_global_clock_ticker",
                        lambda: SimpleNamespace(set_display_power_suspended=lambda _s: None))
    now, told = [0.0], []
    values = {"auto_enabled": True, "auto_time_enabled": True, "auto_time_minutes": 5}
    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.kernel = ApplicationKernel()
    engine._state, engine._rotation_timer, engine.pause_owner = EngineState.RUNNING, None, PauseOwner()
    engine.auto_pause = AutoPause(engine.pause_owner, lambda key: values.get(key.rsplit(".", 1)[1], False),
                                  clock=lambda: now[0], schedule=lambda _s, _cb: SimpleNamespace(cancel=lambda: None))
    engine.auto_pause.begin_run()
    engine.pause_owner.bind(SimpleNamespace(
        apply_pause_state=lambda state, _previous: told.append((state.display_power_on, state.paused)) or False))
    engine._display_power = SimpleNamespace(generation=1, is_on=False)
    engine._on_display_power_changed(False, 1)
    now[0] = 3600.0
    told.clear()
    engine._display_power = SimpleNamespace(generation=2, is_on=True)
    engine._on_display_power_changed(True, 2)
    assert (True, False) not in told and told[-1] == (True, True)


def test_engine_start_while_off_leaves_rotation_waiting():
    from engine.screensaver_engine import ScreensaverEngine

    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.kernel = ApplicationKernel()
    engine._display_power = SimpleNamespace(is_on=False)
    assert engine._display_power_on() is False
    engine._display_power = None
    assert engine._display_power_on() is True


def test_clock_ticker_stops_while_off_and_ticks_at_once_on_resume(qt_app, monkeypatch):
    from widgets.clock_ticker import get_global_clock_ticker

    class Timer:
        stopped = 0

        def stop(self):
            Timer.stopped += 1

    ticker = get_global_clock_ticker()
    scheduled, ticks = [], []
    for name, value in (("_subscribers", []), ("_timer_handle", None), ("_is_running", False),
                        ("_display_power_suspended", False),
                        ("_thread_manager", SimpleNamespace(schedule_recurring=lambda interval_ms, func, description:
                                                            scheduled.append(interval_ms) or Timer()))):
        monkeypatch.setattr(ticker, name, value)
    callback = lambda: ticks.append(1)  # noqa: E731
    ticker.subscribe(callback)
    assert scheduled == [1000]
    assert ticker.set_display_power_suspended(True) is True
    assert ticker._timer_handle is None and Timer.stopped == 1
    ticker._start()
    assert scheduled == [1000]                                  # nothing restarts it while off
    assert ticker.set_display_power_suspended(False) is True
    assert scheduled == [1000, 1000] and ticks == [1]           # one immediate tick, then the cadence
    ticker.unsubscribe(callback)


# -- the power source, by the same mechanism (core/power_source.py) -----------------------------------------------

def test_a_power_source_tells_a_change_once_and_from_the_event_loop(qt_app):
    from types import SimpleNamespace

    from core.power_source import PowerSource

    told, said = [], []
    source = PowerSource(backend_factory=lambda deliver, **_: (told.append(deliver), SimpleNamespace(
        start=lambda: True, close=lambda: said.append("closed")))[1])
    source.changed.connect(said.append)
    for on_battery in (False, True, True, False):
        told[0](on_battery)
        assert "closed" not in said and (not said or said[-1] is not on_battery or on_battery == source.on_battery)
        qt_app.processEvents()
        assert source.on_battery is on_battery
    source.close()
    assert said == [True, False, "closed"]


def test_where_nobody_can_say_it_counts_as_the_mains(qt_app):
    from core.power_source import PowerSource

    assert PowerSource(backend_factory=lambda _deliver, **_: None).on_battery is False


@windows_only
def test_windows_power_source_messages_become_the_battery(qt_app):
    from ctypes import wintypes

    from core.power_source import PowerSource
    from core.windows.display_power_notifier import (
        GUID_ACDC_POWER_SOURCE, PBT_POWERSETTINGCHANGE, WM_POWERBROADCAST, display_state_payload,
    )

    user32 = ctypes.WinDLL("user32")
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    source = PowerSource()
    hwnd = source._backend.hwnd

    def send(value, **setting):
        payload = display_state_payload(value, **setting)
        user32.SendMessageW(hwnd, WM_POWERBROADCAST, PBT_POWERSETTINGCHANGE, ctypes.addressof(payload))
        qt_app.processEvents()
        return source.on_battery

    assert send(0, setting=GUID_ACDC_POWER_SOURCE) is False
    assert send(1) is False                                      # control: the display's state is not the power's
    assert send(1, setting=GUID_ACDC_POWER_SOURCE) is True
    assert send(0, setting=GUID_ACDC_POWER_SOURCE) is False
    source.close()
