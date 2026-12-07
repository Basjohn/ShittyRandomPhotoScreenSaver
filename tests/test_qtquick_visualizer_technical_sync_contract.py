"""Current Visualizer technical-routing and retained-item sync contracts.

These tests protect the post-cutover rule that canonical technical settings reach
the shared engine/controller-owned logical state and that presentation sync commits
the same resolved presentation consumed by the retained Quick render item.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from core.settings.models import SpotifyVisualizerSettings
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from widgets.spotify_visualizer import tick_pipeline
from widgets.spotify_visualizer.quick_display_visualizer_owner import (
    QuickDisplayVisualizerOwner,
)

# Construct owners the way the display owner does (card kwargs + technical cache).
from tests._visualizer_presentation import make_visualizer_owner as _make_owner

from widgets.spotify_visualizer.technical_config import build_technical_cache


class _TechnicalWorker:
    def __init__(self) -> None:
        self.audio_block_size = None
        self._kick_lane_gain = None
        self._spectrum_lane_transient_mix = None

    def set_audio_block_size(self, value: int) -> None:
        self.audio_block_size = int(value)

    def set_transient_lane_config(
        self,
        kick_lane_gain: float,
        spectrum_lane_transient_mix: float,
        transient_clamp: float = 0.0,
    ) -> None:
        self._kick_lane_gain = float(kick_lane_gain)
        self._spectrum_lane_transient_mix = float(spectrum_lane_transient_mix)
        self._transient_clamp = float(transient_clamp)


class _TechnicalEngine:
    """Small production-shaped engine recording destination technical apply."""

    def __init__(self) -> None:
        self._audio_worker = _TechnicalWorker()
        self.reconfigured_bar_counts: list[int] = []
        self.floor_configs: list[tuple[bool, float]] = []
        self.sensitivity_configs: list[tuple[bool, float]] = []
        self.energy_boosts: list[float] = []
        self.agc_strengths: list[float] = []
        self.input_gains: list[float] = []
        self.spectrum_shaping_calls: list[bool] = []

    def set_raw_musical_signals(self, enabled: bool) -> None:
        self.raw_musical_signals = bool(enabled)

    def set_spectrum_shaping_enabled(self, enabled: bool) -> None:
        self.spectrum_shaping_calls.append(bool(enabled))

    def reconfigure_bar_count(self, value: int) -> None:
        self.reconfigured_bar_counts.append(int(value))

    def set_floor_config(self, dynamic: bool, manual: float) -> None:
        self.floor_configs.append((bool(dynamic), float(manual)))

    def set_sensitivity_config(self, adaptive: bool, sensitivity: float) -> None:
        self.sensitivity_configs.append((bool(adaptive), float(sensitivity)))

    def set_energy_boost(self, value: float) -> None:
        self.energy_boosts.append(float(value))

    def set_agc_strength(self, value: float) -> None:
        self.agc_strengths.append(float(value))

    def set_input_gain(self, value: float) -> None:
        self.input_gains.append(float(value))

    def set_transient_lane_config(
        self,
        kick_lane_gain: float,
        spectrum_lane_transient_mix: float,
        transient_clamp: float = 0.0,
    ) -> None:
        self._audio_worker.set_transient_lane_config(
            kick_lane_gain, spectrum_lane_transient_mix, transient_clamp
        )


def _bubble_technical_model() -> SpotifyVisualizerSettings:
    return SpotifyVisualizerSettings.from_mapping(
        {
            "mode": "bubble",
            # Per-mode technical state.  These are intentionally non-default so
            # a no-op/default-only destination cannot accidentally pass.
            "bubble_bar_count": 18,
            "bubble_dynamic_floor": False,
            "bubble_manual_floor": 0.27,
            "bubble_adaptive_sensitivity": False,
            "bubble_sensitivity": 0.44,
            "bubble_audio_block_size": 256,
            "bubble_dynamic_range_enabled": True,
            "bubble_agc_strength": 0.63,
            "bubble_input_gain": 1.25,
            "bubble_kick_lane_gain": 1.37,
            "bubble_transient_pulse_gain": 1.63,
            "bubble_transient_clamp": 1.77,
            # Special technical inputs consumed by authored Bubble evolution.
            "bubble_transient_mix_bass": 0.61,
            "bubble_transient_mix_vocal": 0.22,
        },
        apply_preset_overlay=False,
    )


def _mode_technical_model(mode: str) -> SpotifyVisualizerSettings:
    payload: dict[str, object] = {
        "mode": mode,
        f"{mode}_transient_clamp": 1.66,
    }
    if mode != "oscilloscope":
        payload[f"{mode}_bar_count"] = 16
        payload[f"{mode}_transient_pulse_gain"] = 1.41
    if mode == "bubble":
        payload.update(
            bubble_transient_mix_bass=0.58,
            bubble_transient_mix_vocal=0.29,
        )
    return SpotifyVisualizerSettings.from_mapping(
        payload,
        apply_preset_overlay=False,
    )


def _owner_with_cached_model(
    model: SpotifyVisualizerSettings,
    *,
    engine: _TechnicalEngine | None = None,
) -> tuple[QuickDisplayVisualizerOwner, _TechnicalEngine, dict[str, object]]:
    mode = str(model.mode)
    engine = engine or _TechnicalEngine()
    owner = _make_owner(
        SimpleNamespace(runtime_generation=31, screen_index=0),
        bar_count=32,
        initial_mode=mode,
        engine_factory=lambda _count: engine,
    )
    owner.controller.settings_model = model
    cache = build_technical_cache(None, model)
    owner.controller.technical_config_cache = cache
    return owner, engine, cache[mode]


def test_canonical_technical_cache_resolution_is_already_widget_free() -> None:
    """Prove the settings/model resolver is not the thing that needs rewriting."""

    model = _bubble_technical_model()
    cache = build_technical_cache(None, model)
    bubble = cache["bubble"]

    assert bubble["bar_count"] == 18
    assert bubble["dynamic_floor"] is False
    assert bubble["manual_floor"] == pytest.approx(0.27)
    assert bubble["adaptive_sensitivity"] is False
    assert bubble["sensitivity"] == pytest.approx(0.44)
    assert bubble["audio_block_size"] == 256
    assert bubble["dynamic_range_enabled"] is True
    assert bubble["agc_strength"] == pytest.approx(0.63)
    assert bubble["input_gain"] == pytest.approx(1.25)
    assert bubble["kick_lane_gain"] == pytest.approx(1.37)
    assert bubble["transient_pulse_gain"] == pytest.approx(1.63)
    assert bubble["transient_clamp"] == pytest.approx(1.77)
    assert bubble["bubble_transient_mix_bass"] == pytest.approx(0.61)
    assert bubble["bubble_transient_mix_vocal"] == pytest.approx(0.22)


def test_quick_owner_applies_cached_technical_config_to_shared_engine() -> None:
    """The Quick destination must not need SpotifyVisualizerWidget to tune engine."""

    model = _bubble_technical_model()
    owner, engine, config = _owner_with_cached_model(model)

    owner.configure(playing=True)

    assert engine.floor_configs[-1] == (False, pytest.approx(0.27))
    assert engine.sensitivity_configs[-1] == (False, pytest.approx(0.44))
    assert bool(config["dynamic_range_enabled"]) is True
    assert engine.energy_boosts[-1] == pytest.approx(1.18)
    assert engine.agc_strengths[-1] == pytest.approx(0.63)
    assert engine.input_gains[-1] == pytest.approx(1.25)
    assert engine._audio_worker.audio_block_size == 256
    assert engine._audio_worker._kick_lane_gain == pytest.approx(1.37)


@pytest.mark.parametrize(
    ("mode", "expected"),
    (
        (
            "bubble",
            {
                "_transient_pulse_gain": 1.41,
                "_transient_clamp": 1.66,
                "_bubble_transient_mix_bass": 0.58,
                "_bubble_transient_mix_vocal": 0.29,
            },
        ),
    ),
)
def test_technical_values_consumed_by_authored_runtime_reach_logical_state(
    mode: str,
    expected: dict[str, float],
) -> None:
    """Technical provenance does not override actual authored consumer ownership."""

    model = _mode_technical_model(mode)
    owner, _engine, _config = _owner_with_cached_model(model)
    owner.configure(playing=True)
    state = owner.controller.logical_tick_state

    for attr, value in expected.items():
        assert hasattr(state, attr), (
            f"{mode}: {attr} is consumed by authored logical evolution but is "
            "still absent from controller-owned logical state"
        )
        assert getattr(state, attr) == pytest.approx(value)


def test_technical_bar_count_updates_controller_engine_and_logical_buffer() -> None:
    """Bar count is runtime state, not a QWidget-buffer ownership requirement."""

    model = _bubble_technical_model()
    owner, engine, _config = _owner_with_cached_model(model)
    owner.configure(playing=True)

    assert owner.controller.bar_count == 18
    assert engine.reconfigured_bar_counts[-1] == 18
    state = owner.controller.logical_tick_state
    assert len(state._display_bars) == 18
    assert state._display_bars_source_generation == -1
    assert state._display_bars_source_activation == -1


# ---------------------------------------------------------------------------
# Retained consumer proof: bridge publication is not enough.
# ---------------------------------------------------------------------------

_ENGINE_GEN = 5
_ACT_ID = 7


class _CaptureEngine:
    def __init__(self) -> None:
        self.spectrum_shaping_calls: list[bool] = []

    def set_raw_musical_signals(self, enabled: bool) -> None:
        self.raw_musical_signals = bool(enabled)

    def set_spectrum_shaping_enabled(self, enabled: bool) -> None:
        self.spectrum_shaping_calls.append(bool(enabled))

    def get_activation_id(self):
        return _ACT_ID

    def get_generation_id(self):
        return _ENGINE_GEN

    def get_latest_generation_with_frame(self):
        return _ENGINE_GEN

    def get_latest_generation_with_waveform(self):
        return _ENGINE_GEN

    def get_latest_authoritative_frame(self):
        return (0.0, _ENGINE_GEN, _ACT_ID)

    def get_waveform(self):
        return (0.0, 0.1, -0.1, 0.05)

    def get_waveform_count(self):
        return 4

    def get_energy_bands(self):
        return SimpleNamespace(bass=0.2, mid=0.1, high=0.05, overall=0.15)

    def get_bubble_energy_bands(self):
        return SimpleNamespace(bass=0.2, mid=0.1, high=0.05, overall=0.15)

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

    def get_floor_snapshot(self):
        return None

    def get_perf_diagnostics(self):
        return {}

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


@pytest.fixture(autouse=True)
def _no_native_core_runs_here(monkeypatch):
    """These contracts are written for a display with no native core (the item has no route until a test gives it
    one). A module before this one in the process may have loaded the core (the first hidden host loads it and it stays
    with the process), after which every display unit attaches a real route and the contracts read another display. The
    owner's core is withheld for the test and restored after."""
    from rendering.quick import bootstrap

    monkeypatch.setattr(bootstrap._owner, "core", None)


#: The display runtime's contracts read a core-less display (no route on the item): Windows' degraded display. Linux
#: has none (an unhosted window is refused; hosted, the item carries the native route).
_CORE_LESS_DISPLAY = pytest.mark.skipif(sys.platform != "win32", reason="reads Windows' core-less display; Linux "
                                        "refuses an unhosted window")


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


class _TakingRoute:
    """The item's native route as far as these contracts see it: at each ``sync`` the take the route makes
    (``NativeVisualizerRoute._sync``): ``admit_at_sync`` outside CUSTOM, then ``take_for_render`` under the item's
    committed presentation; the drawn snapshot is the new take, else the one retained."""

    def __init__(self) -> None:
        self.snapshot = None
        self.takes = 0
        # A closed route ignores the item's update requests, so a test can let the GUI hop publish and then make the
        # take at an instant of its own choosing (``qt_sync``), as Qt's sync followed the GUI hop.
        self.open = True

    def sync(self, *, bridge, identity, presentation, authority, scene_opacity=1.0) -> bool:
        if not self.open or bridge is None or identity is None or presentation is None:
            return False
        if not authority:
            bridge.admit_at_sync()
        taken = bridge.take_for_render(
            runtime_generation=identity.runtime_generation,
            engine_generation=identity.engine_generation,
            activation_id=identity.activation_id,
            mode_id=identity.mode_id,
            required_presentation=presentation,
            allow_presentation_rebase=authority,
        )
        if taken is not None:
            self.snapshot = taken
            self.takes += 1
        return taken is not None

    def drop(self) -> None:
        self.snapshot = None

    def close(self) -> None:
        pass

    def retained_snapshot(self, identity):
        return self.snapshot


def _attach_taking_route(runtime) -> _TakingRoute:
    """No native core runs in these tests, so the item has no route: give it the recording take once the bind made
    the item.  ``attach_native_route`` refuses a bound item (a real route attaches before any render source), so the
    double is set where the item keeps its route."""
    route = _TakingRoute()
    item = runtime.scene_controller.visualizer_item
    assert item.native_route is None
    item._native_route = route
    return route


def _qt_sync(item, route: _TakingRoute) -> None:
    """One sync of the item at an instant the test chooses (the route is otherwise closed)."""
    route.open = True
    try:
        item.update()
    finally:
        route.open = False


def _quiet(monkeypatch) -> None:
    monkeypatch.setattr(
        tick_pipeline, "consume_engine_bars", lambda _owner, _now: (True, True)
    )
    monkeypatch.setattr(tick_pipeline, "record_tick_perf", lambda _owner, _now: None)


@_CORE_LESS_DISPLAY
@pytest.mark.qt
def test_sync_commits_same_presentation_to_retained_item_and_item_consumes_snapshot(
    qt_app,
    monkeypatch,
) -> None:
    """Resolved presentation and bridge snapshot must meet at the retained item."""

    _quiet(monkeypatch)
    runtime, factory = _make_runtime(qt_app, 72)
    try:
        owner = _make_owner(
            runtime,
            bar_count=32,
            initial_mode="spectrum",
            engine_factory=lambda _count: _CaptureEngine(),
        )
        owner.configure(
            logical_kwargs={
                "spectrum_visual_smoothing": 0.3,
                "spectrum_ghost_decay": 0.5,
            },
            presentation_kwargs={
                "spectrum_glow_color": [0, 120, 255, 255],
                "bar_fill_color": [10, 20, 30, 255],
            },
            # Paused Spectrum is deliberately legal visible idle state and avoids
            # making this presentation-boundary test depend on live source timing.
            playing=False,
        )
        assert owner.controller.engine.spectrum_shaping_calls == [True]
        identity = owner.bind(
            engine_generation=_ENGINE_GEN,
            activation_id=_ACT_ID,
        )
        route = _attach_taking_route(runtime)
        state = owner.controller.logical_tick_state
        state._mode_teardown_block_until_ready = False
        state._mode_transition_ready = True
        state._waiting_for_fresh_engine_frame = False

        published = None
        for _ in range(6):
            published = tick_pipeline.logical_tick(state)
            if published is not None:
                break
        assert published is not None

        assert owner.sync_present() is True

        item = runtime.scene_controller.visualizer_item
        assert item.presentation is not None, (
            "sync published the bridge snapshot but did not commit the resolved "
            "presentation to the retained VisualizerRenderItem"
        )
        assert item.render_identity == identity

        # The item's update request is the sync boundary (no Python render node
        # exists any more).  It must hand the route the bridge, the item's
        # committed identity and presentation, and the route's take must be the
        # snapshot taken under that presentation.
        item.update()
        assert route.snapshot is not None
        assert route.snapshot.logical.mode_id == "spectrum"
        assert route.snapshot.presentation == item.presentation

        assert owner.retire() is True
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def _publish(state) -> None:
    for _ in range(6):
        if tick_pipeline.logical_tick(state) is not None:
            return
    raise AssertionError("no logical publication")


@_CORE_LESS_DISPLAY
@pytest.mark.qt
def test_quick_sync_consumes_the_newest_logical_revision_not_the_gui_snapshot_it_waited_with(
    qt_app,
    monkeypatch,
) -> None:
    """Revisions published while the GUI waits on Qt's sync are drawn at that sync, under the GUI's presentation.

    The mailbox is left empty, so the next publication's wake still drives the next frame; Edit framing and mode
    transitions keep every presentable frame on the GUI path.
    """

    _quiet(monkeypatch)
    runtime, factory = _make_runtime(qt_app, 73)
    try:
        owner = _make_owner(runtime, bar_count=32, initial_mode="spectrum",
                            engine_factory=lambda _count: _CaptureEngine())
        owner.configure(logical_kwargs={}, presentation_kwargs={}, playing=False)
        owner.bind(engine_generation=_ENGINE_GEN, activation_id=_ACT_ID)
        route = _attach_taking_route(runtime)
        route.open = False
        state = owner.controller.logical_tick_state
        state._mode_teardown_block_until_ready = False
        state._mode_transition_ready = True
        state._waiting_for_fresh_engine_frame = False
        mailbox = owner.controller.logical_mailbox
        item = runtime.scene_controller.visualizer_item

        def gui_hop_then_publish(count: int) -> tuple[int, int]:
            _publish(state)
            assert owner.sync_present() is True
            gui_revision = owner.controller.render_bridge.peek().logical_revision
            for _ in range(count):
                _publish(state)
            return gui_revision, mailbox.peek().revision

        gui_revision, newest = gui_hop_then_publish(2)
        assert newest > gui_revision
        _qt_sync(item, route)
        assert route.snapshot.logical_revision == newest
        assert route.snapshot.presentation == item.presentation
        assert mailbox.peek() is None
        assert owner.sync_present() is False          # nothing left for the GUI hop: no extra frame request

        # Nothing pending from the GUI: the sync neither consumes nor re-presents anything.
        _publish(state)
        unread = mailbox.peek().revision
        _qt_sync(item, route)
        assert mailbox.peek().revision == unread

        # Edit framing observes every presentable frame on the GUI edge.
        owner.set_edit_orbit_publication_callback(lambda *_args: None)
        gui_revision, newest = gui_hop_then_publish(1)
        _qt_sync(item, route)
        assert route.snapshot.logical_revision == gui_revision
        assert mailbox.peek().revision == newest
        owner.set_edit_orbit_publication_callback(None)

        # A mode transition sequences its fades one GUI publication at a time.
        monkeypatch.setattr(owner, "_mode_transition_phase", "fading_in")
        assert owner._admit_latest_at_sync() is False
        assert mailbox.peek().revision == newest

        assert owner.retire() is True
        assert owner.controller.render_bridge._sync_admission is None
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()
