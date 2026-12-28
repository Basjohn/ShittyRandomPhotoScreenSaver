"""H production-cutover integration bars.

These prove the production Quick pieces connect correctly at the display/runtime
owner. They assert semantic owner cardinality and the corrected-G4 visualizer
viewport-config ownership through the real QuickDisplayRuntime +
QuickSceneController + runtime controller chain, not a stand-in sink.
"""

from __future__ import annotations

from copy import deepcopy
import inspect
import sys
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QPoint, QRect, QSize
from PySide6.QtGui import QColor, QImage

from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    get_visualizer_presentation_policy,
)
from core.settings.settings_manager import SettingsManager
import engine.engine_handlers as engine_handlers_module
import engine.display_manager as display_manager_module
import engine.screensaver_engine as screensaver_engine_module
from engine.display_manager import DisplayManager
from rendering.custom_layout_session import (
    CustomLayoutKey,
    CustomLayoutSession,
    CustomLayoutSessionItem,
)
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.display_unit import QuickDisplayUnit
from rendering.quick.display_image_route import (
    presentation_image_from_processed_qimage,
)
from rendering.quick.display_processing import DisplayProcessingDescriptor
from rendering.display_modes import DisplayMode
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.frame_pacer import QuickFrameDemand
from rendering.widget_runtime_manager import WidgetRuntimeManager
from widgets.spotify_visualizer import tick_pipeline
from tests._visualizer_presentation import neutral_card_shadow_kwargs
from widgets.spotify_visualizer.presentation_geometry import (
    resolve_visualizer_presentation,
)
from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
from tests._products import SCREENSAVER, run_as


def _presentation_image(width: int, height: int, path: str):
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#224466"))
    return presentation_image_from_processed_qimage(image, image_path=path)


class _ManagerVisualizerEngine:
    def __init__(self) -> None:
        self.acquire_count = 0
        self.release_count = 0
        self.playback: list[bool] = []
        self.generation = 17
        self.activation = 23
        self.transaction_depth = 0
        self.transaction_pending = False
        self.begin_count = 0
        self.end_count = 0
        self.reset_count = 0
        self.cancel_count = 0
        self.floor_reset_count = 0
        self.bar_count = 32
        self.source_config_calls: list[tuple[str, object]] = []
        self._audio_worker = SimpleNamespace(
            set_audio_block_size=lambda _size: None,
        )

    def set_floor_config(self, *_args) -> None:
        pass

    def set_sensitivity_config(self, *_args) -> None:
        pass

    def set_energy_boost(self, *_args) -> None:
        pass

    def set_agc_strength(self, *_args) -> None:
        pass

    def set_input_gain(self, *_args) -> None:
        pass

    def set_transient_lane_config(
        self,
        kick_lane_gain: float,
        spectrum_lane_transient_mix: float,
        transient_clamp: float,
    ) -> None:
        # Recorded on a dedicated field so it does not perturb the exact
        # source_config_calls ordering assertions elsewhere in this file.
        self.transient_lane_config = (
            float(kick_lane_gain),
            float(spectrum_lane_transient_mix),
            float(transient_clamp),
        )

    def set_raw_musical_signals(self, enabled: bool) -> None:
        self.raw_musical_signals = bool(enabled)

    def set_spectrum_shaping_enabled(self, enabled: bool) -> None:
        self.spectrum_shaping_enabled = bool(enabled)

    def set_spectrum_mirrored(self, mirrored: bool) -> None:
        self.source_config_calls.append(("mirrored", bool(mirrored)))

    def set_spectrum_shape_nodes(self, nodes: list) -> None:
        self.source_config_calls.append(("shape_nodes", list(nodes)))

    def set_notch_positions(self, positions: list) -> None:
        self.source_config_calls.append(("notches", list(positions)))

    def set_spectrum_shape_config(self, config) -> None:
        self.source_config_calls.append(("shape_config", config))

    def set_drop_speed(self, speed: float) -> None:
        self.source_config_calls.append(("drop_speed", float(speed)))

    def get_generation_id(self) -> int:
        return self.generation

    def get_activation_id(self) -> int:
        return self.activation

    def begin_activation_transaction(self) -> None:
        self.begin_count += 1
        self.transaction_depth += 1

    def end_activation_transaction(self, *, reason: str) -> int:
        assert reason.startswith(("quick_mode_change:", "quick_preset_change:"))
        self.end_count += 1
        self.transaction_depth -= 1
        if self.transaction_depth == 0 and self.transaction_pending:
            self.transaction_pending = False
            self.generation += 1
            self.activation += 1
        return self.activation

    def reconfigure_bar_count(self, count: int) -> None:
        if int(count) != self.bar_count:
            self.bar_count = int(count)
            self.transaction_pending = True

    def cancel_pending_compute_tasks(self) -> None:
        self.cancel_count += 1

    def reset_smoothing_state(self) -> None:
        self.reset_count += 1
        self.transaction_pending = True

    def reset_floor_state(self) -> None:
        self.floor_reset_count += 1

    def set_thread_manager(self, _manager) -> None:
        pass

    def set_runtime_generation(self, _generation) -> None:
        pass

    def set_playback_state(self, playing: bool) -> None:
        self.playback.append(bool(playing))

    def acquire(self) -> None:
        self.acquire_count += 1

    def release(self) -> None:
        self.release_count += 1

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


def test_display_manager_has_no_legacy_presenter_compatibility_surface() -> None:
    source = inspect.getsource(display_manager_module)
    for retired_token in (
        "DisplayWidget",
        "rendering.display_widget",
        "_gl_compositor",
        "_custom_layout_manager",
        "spotify_visualizer_widget",
        "quiesce_for_runtime_pause",
        "set_processed_image",
    ):
        assert retired_token not in source


def test_engine_callers_have_no_legacy_presenter_or_custom_owner_import() -> None:
    source = "\n".join(
        (
            inspect.getsource(engine_handlers_module),
            inspect.getsource(screensaver_engine_module),
        )
    )
    for retired_token in (
        "DisplayWidget",
        "rendering.display_widget",
        "CustomLayoutManager",
        "rendering.custom_layout_manager",
        "rendering.multi_monitor_coordinator",
        "suppress_pointer_input_globally",
    ):
        assert retired_token not in source


@pytest.mark.qt
def test_display_manager_constructs_only_authoritative_quick_units(
    qt_app,
    qtbot,
    monkeypatch,
    visualizer_in_process,          # the manager has no process supervisor: its Visualizer runs in process
) -> None:
    """The production constructor owns one factory and only Quick units."""

    screens = tuple(qt_app.screens())
    assert screens
    actions = []
    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", lambda _unit: None)
    monkeypatch.setattr(
        QuickDisplayUnit,
        "request_media_transport",
        lambda unit, key: actions.append((unit.screen_index, "transport", key))
        or True,
    )
    monkeypatch.setattr(
        QuickDisplayUnit,
        "request_app_volume_step",
        lambda unit, direction: actions.append(
            (unit.screen_index, "app_volume", direction)
        )
        or True,
    )
    monkeypatch.setattr(
        QuickDisplayUnit,
        "request_system_volume_step",
        lambda unit, delta: actions.append(
            (unit.screen_index, "system_volume", delta)
        )
        or 0.5,
    )
    monkeypatch.setattr(
        QuickDisplayUnit,
        "request_system_mute_toggle",
        lambda unit: actions.append((unit.screen_index, "mute")) or True,
    )

    manager = DisplayManager(runtime_generation=701)
    try:
        assert manager.initialize_displays() == len(screens)
        assert manager._quick_scene_factory is not None
        assert len(manager.displays) == len(screens)
        assert all(isinstance(unit, QuickDisplayUnit) for unit in manager.displays)
        assert [unit.screen_index for unit in manager.displays] == list(
            range(len(screens))
        )
        assert len({id(unit.runtime) for unit in manager.displays}) == len(screens)
        assert all(
            unit._ctrl_coordinator is manager._quick_ctrl_coordinator
            for unit in manager.displays
        )

        runtime = manager.displays[0].runtime
        runtime.play_pause_requested.emit()
        runtime.home_play_pause_requested.emit()
        runtime.previous_track_requested.emit()
        runtime.next_track_requested.emit()
        runtime.slider_volume_up_requested.emit()
        runtime.slider_volume_down_requested.emit()
        runtime.global_volume_up_requested.emit()
        runtime.global_volume_down_requested.emit()
        runtime.global_mute_toggle_requested.emit()
        assert actions == [
            (0, "transport", "play"),
            (0, "transport", "play"),
            (0, "transport", "previous"),
            (0, "transport", "next"),
            (0, "app_volume", 1),
            (0, "app_volume", -1),
            (0, "system_volume", 0.05),
            (0, "system_volume", -0.05),
            (0, "mute"),
        ]
        asked = list(actions)

        manager.cleanup()
        assert manager.displays == []
        assert len(manager._retiring_quick_units) == len(screens)
        runtime.next_track_requested.emit()                 # a key on its way when the display ended
        runtime.global_mute_toggle_requested.emit()
        assert actions == asked
        qtbot.waitUntil(
            lambda: not manager._retiring_quick_units,
            timeout=3000,
        )
    finally:
        if manager.displays:                                # a failed test must not leave pytest waiting for them
            manager.cleanup()
        if not manager._retired:
            manager.retire_runtime()
        qt_app.processEvents()


@pytest.mark.qt
def test_a_display_built_while_the_screens_are_off_does_not_draw(qt_app, qtbot, monkeypatch) -> None:
    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", lambda _unit: None)
    manager = DisplayManager(runtime_generation=702)
    try:
        manager.pause.set_display_power(False)
        assert manager.initialize_displays() == len(qt_app.screens())
        for unit in manager.displays:
            assert unit.runtime.set_display_power(False) is False       # it was told: nothing left to change
            assert unit.runtime.set_display_power(True) is True
        manager.cleanup()
        qtbot.waitUntil(lambda: not manager._retiring_quick_units, timeout=3000)
    finally:
        if manager.displays:
            manager.cleanup()
        manager.retire_runtime()
        qt_app.processEvents()


@pytest.mark.qt
@pytest.mark.skipif(sys.platform != "win32", reason="reads the core-less display's admission (the card fades in at "
                    "once); Linux hosts every display, where the card waits for its native target first")
def test_display_manager_admits_exactly_one_configured_quick_visualizer_owner(
    qt_app,
    qtbot,
    monkeypatch,
    visualizer_in_process,          # the patched shared beat engine and tick run in this process
    core_less_display,              # the admission read is the core-less display's
) -> None:
    """Production orchestration resolves settings once and owns one destination."""
    from core.settings.visualizer_presets import get_preset_count

    # Start on the first curated Bubble preset; one middle-click advances to the next runtime slot
    # (another curated preset or Custom; the curated count is authored, never pinned here).
    start_preset = 0
    next_preset = (start_preset + 1) % get_preset_count("bubble")

    class _Settings:
        def __init__(self) -> None:
            self.widgets = {
                "family_activation": {"media": True, "visualizers": True},
                "clock": {"enabled": False},
                "weather": {"enabled": False},
                "media": {"enabled": True, "monitor": "ALL"},
                "reddit": {"enabled": False},
                "gmail": {"enabled": False},
                "achievement_pulse": {"enabled": False},
                "abandonment_issues": {"enabled": False},
                "spotify_visualizer": {
                    "enabled": True,
                    "visualizers_enabled": True,
                    "monitor": "ALL",
                    "mode": "bubble",
                    # Cycling admits only enabled modes; pin the set this test
                    # walks (bubble -> devcurve, then spectrum) instead of
                    # inheriting the operator-editable default activation.
                    "mode_activation": {
                        mode_id: mode_id in {"bubble", "devcurve", "spectrum"}
                        for mode_id in VISUALIZER_MODE_IDS
                    },
                    "preset_bubble": start_preset,
                    "bubble_bar_count": 32,
                    "bubble_big_count": 7,
                    "bubble_small_count": 19,
                },
            }
            self.custom_presets = {}
            self.save_calls = 0

        prepare_visualizer_section_for_write = None         # each step is resolved at the click, from the whole section

        def take_prepared_visualizer_preset_step(self, mode, direction):
            return None

        def get_widgets_map(self):
            return deepcopy(self.widgets)

        def get_application_name(self) -> str:
            return "Screensaver"

        def get(self, key: str, default=None):
            if key == "widgets":
                return deepcopy(self.widgets)
            if key == "visualizer_custom_presets":
                return deepcopy(self.custom_presets)
            value = {"widgets": self.widgets}
            for part in key.split("."):
                if not isinstance(value, dict) or part not in value:
                    return default
                value = value[part]
            return value

        @staticmethod
        def to_bool(value, default: bool = False) -> bool:
            return SettingsManager.to_bool(value, default)

        def get_bool(self, key: str, default: bool = False) -> bool:
            return self.to_bool(self.get(key, default), default)

        def resolve_visualizer_mode_activation(self, mode: str):
            # SettingsManager's seam for a mode request (Spec: the Settings owner resolves the activation),
            # uncached here; without it every mode request is refused.
            from core.settings.visualizer_mode_activation import (
                resolve_visualizer_mode_activation,
            )

            section = self.widgets.get("spotify_visualizer")
            return (
                resolve_visualizer_mode_activation(deepcopy(section), mode)
                if isinstance(section, dict)
                else None
            )

        def set(self, key: str, value) -> None:
            if key == "visualizer_custom_presets":
                self.custom_presets = deepcopy(value)
                return
            target = {"widgets": self.widgets}
            parts = key.split(".")
            for part in parts[:-1]:
                target = target.setdefault(part, {})
            target[parts[-1]] = value

        def save(self) -> None:
            self.save_calls += 1

        def replace_visualizer_runtime_preset_state(
            self,
            visualizer_section,
            custom_presets,
        ) -> None:
            self.widgets["spotify_visualizer"] = deepcopy(visualizer_section)
            self.custom_presets = deepcopy(custom_presets)
            self.save_calls += 1

    engine = _ManagerVisualizerEngine()
    monkeypatch.setattr(
        "widgets.spotify_visualizer.beat_engine.get_shared_spotify_beat_engine",
        lambda _count: engine,
    )
    monkeypatch.setattr(
        tick_pipeline, "consume_engine_bars", lambda _owner, _now: (True, True)
    )
    monkeypatch.setattr(
        tick_pipeline, "record_tick_perf", lambda _owner, _now: None
    )
    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", lambda _unit: None)

    settings = _Settings()
    manager = DisplayManager(
        settings_manager=settings,
        runtime_generation=702,
    )
    owner = None
    owner_runtime = None
    try:
        assert manager.initialize_displays() == len(qt_app.screens())
        owner = manager._quick_visualizer_owner
        chosen = manager._quick_visualizer_unit
        assert owner is not None
        assert chosen in manager.displays
        participating = [
            unit for unit in manager.displays if unit.is_visualizer_participant()
        ]
        assert chosen.screen_index == min(
            unit.screen_index for unit in participating
        )
        assert [unit._visualizer_owner is not None for unit in manager.displays].count(True) == 1
        assert owner.controller.mode_id == "bubble"
        assert (
            owner.controller.logical_tick_state._bubble_big_count
            == owner.controller.settings_model.bubble_big_count
        )
        assert owner.render_identity.runtime_generation == 702
        assert owner.render_identity.engine_generation == 17
        assert owner.render_identity.activation_id == 23
        assert engine.acquire_count == 1
        assert engine.release_count == 0
        assert [name for name, _value in engine.source_config_calls] == ["notches"]
        assert engine.spectrum_shaping_enabled is False
        assert owner.is_started is True
        assert owner._publication_wake is not None
        assert not hasattr(QuickFrameDemand, "VISUALIZER")
        ownership = manager.describe_resource_ownership()["by_generation"]["702"]
        assert ownership["display_units"] == len(qt_app.screens())
        assert ownership["visualizer_owners"] == 1
        assert ownership["visualizer_identities"] == [
            {
                "runtime_generation": 702,
                "engine_generation": 17,
                "activation_id": 23,
                "mode_id": "bubble",
            }
        ]
        owner_runtime = owner.controller.logical_runtime
        assert owner_runtime is not None and owner_runtime.is_running()

        media_presentation = chosen.presenter.presentation_for_widget_id("media")
        assert media_presentation is not None
        media_model = media_presentation.model
        assert manager.expanded_overlays.media_model is media_model
        assert engine.playback[-1] is False
        owner.set_playing(True)             # who tells it: tests/test_visualizer_hears_media.py
        assert engine.playback[-1] is True

        # Middle-click advances one preset through this exact same-mode owner.
        # Persistence is withheld until a fresh target is fully visible, and a
        # second request during the transition is consumed but cannot overlap.
        media_before = deepcopy(settings.widgets["media"])
        preset_admission = (
            chosen.runtime.scene_controller._visualizer_middle_click_admission
        )
        assert preset_admission is not None
        preset_admission._region_contains = lambda _position: True
        transition_now = [0.0]
        owner._transition_clock = lambda: transition_now[0]
        owner._transition_half_duration_s = 0.25
        owner._sync = SimpleNamespace(
            sync_latest=lambda: True,
            set_authored_view_publication_callback=lambda _callback: None,
        )
        assert preset_admission.handles_semantic_middle_click_at(object()) is True
        assert preset_admission.handles_semantic_middle_click_at(object()) is True
        assert owner._mode_transition_phase == "fading_out"
        assert engine.begin_count == 0
        assert settings.get("widgets.spotify_visualizer.preset_bubble") == start_preset
        assert settings.save_calls == 0

        preset_outgoing_runtime = owner_runtime
        transition_now[0] = 0.125
        assert owner.sync_present() is True
        assert owner._mode_transition_fade == pytest.approx(0.5)
        assert preset_outgoing_runtime.is_running() is True
        transition_now[0] = 0.25
        assert owner.sync_present() is True
        assert preset_outgoing_runtime.is_running() is False
        assert owner.controller.mode_id == "bubble"
        assert owner.render_identity.engine_generation == 18
        assert owner.render_identity.activation_id == 24
        assert engine.begin_count == engine.end_count == 1
        assert engine.acquire_count == 1
        assert engine.release_count == 0
        assert settings.save_calls == 0
        assert owner.controller.logical_runtime is not preset_outgoing_runtime
        assert owner.controller.logical_runtime.is_running() is True

        owner.controller.logical_tick_state._waiting_for_fresh_engine_frame = False
        assert owner.sync_present() is True
        assert owner._mode_transition_phase == "fading_in"
        transition_now[0] = 0.375
        assert owner.sync_present() is True
        assert owner._mode_transition_fade == pytest.approx(0.5)
        transition_now[0] = 0.5
        assert owner.sync_present() is True
        assert owner._mode_transition_phase == "idle"
        assert owner.controller.mode_id == "bubble"
        assert settings.get("widgets.spotify_visualizer.preset_bubble") == next_preset
        assert settings.custom_presets["bubble"]["bubble_big_count"] == 7
        assert settings.widgets["media"] == media_before
        assert settings.save_calls == 1
        wake_callback = owner.controller.logical_mailbox._wake_callback
        assert wake_callback is not None
        assert wake_callback.__self__ is owner._publication_wake
        assert [
            unit._visualizer_owner is not None for unit in manager.displays
        ].count(True) == 1

        # The retained menu and visualizer-region double-click still route into
        # this exact owner after the same-mode transaction.
        menu = chosen.runtime.context_menu_model
        visualizer_menu = next(
            entry for entry in menu.entries if entry["label"] == "Change Visualizer"
        )
        assert next(
            child for child in visualizer_menu["children"] if child["payload"] == "bubble"
        )["checked"] is True
        admission = chosen.runtime.scene_controller._visualizer_double_click_admission
        assert admission is not None
        admission._region_contains = lambda _position: True
        transition_now[0] = 1.0
        assert admission.handles_semantic_double_click_at(object()) is True
        assert owner._mode_transition_phase == "fading_out"

        outgoing_runtime = owner.controller.logical_runtime
        transition_now[0] = 1.125
        assert owner.sync_present() is True
        assert owner._mode_transition_fade == pytest.approx(0.5)
        assert outgoing_runtime.is_running() is True
        transition_now[0] = 1.25
        assert owner.sync_present() is True
        assert outgoing_runtime.is_running() is False
        assert owner.controller.mode_id == "devcurve"
        assert owner.render_identity.engine_generation == 19
        assert owner.render_identity.activation_id == 25
        assert engine.begin_count == engine.end_count == 2
        assert engine.reset_count == 2
        assert engine.floor_reset_count == 2
        assert owner.controller.logical_runtime is not outgoing_runtime
        assert owner.controller.logical_runtime.is_running() is True
        assert engine.acquire_count == 1
        assert engine.release_count == 0

        owner.controller.logical_tick_state._waiting_for_fresh_engine_frame = False
        assert owner.sync_present() is True
        assert owner._mode_transition_phase == "fading_in"
        transition_now[0] = 1.375
        assert owner.sync_present() is True
        assert owner._mode_transition_fade == pytest.approx(0.5)
        assert owner._mode_transition_phase == "fading_in"
        transition_now[0] = 1.5
        assert owner.sync_present() is True
        assert owner._mode_transition_phase == "idle"
        assert settings.get("widgets.spotify_visualizer.mode") == "devcurve"
        assert settings.save_calls == 2
        visualizer_menu = next(
            entry for entry in menu.entries if entry["label"] == "Change Visualizer"
        )
        assert next(
            child for child in visualizer_menu["children"] if child["payload"] == "devcurve"
        )["checked"] is True

        # Context-menu selection uses the same transaction/runtime owner.
        owner._transition_half_duration_s = 0.0
        assert menu.open_at(10.0, 12.0) is True
        assert menu.requestAction("visualizer", "spectrum", True) is True
        second_outgoing_runtime = owner.controller.logical_runtime
        assert owner.sync_present() is True
        assert second_outgoing_runtime.is_running() is False
        owner.controller.logical_tick_state._waiting_for_fresh_engine_frame = False
        assert owner.sync_present() is True
        assert owner.sync_present() is True
        assert owner.controller.mode_id == "spectrum"
        assert settings.get("widgets.spotify_visualizer.mode") == "spectrum"
        assert settings.save_calls == 3
        assert engine.begin_count == engine.end_count == 3
        assert engine.acquire_count == 1
        assert [unit._visualizer_owner is not None for unit in manager.displays].count(True) == 1

        manager.cleanup()
        assert manager._quick_visualizer_owner is None
        assert owner.is_retired is True
        assert owner_runtime.is_running() is False
        assert engine.release_count == 1
        qtbot.waitUntil(
            lambda: not manager._retiring_quick_units,
            timeout=3000,
        )
    finally:
        if not manager._retired:
            if manager.displays:
                manager.cleanup()
                qtbot.waitUntil(
                    lambda: not manager._retiring_quick_units,
                    timeout=3000,
                )
            manager.retire_runtime()
        qt_app.processEvents()


@pytest.mark.qt
def test_preset_completion_drops_replaced_and_retired_visualizer_owners(
    qt_app,
) -> None:
    """A stale transition callback cannot persist into another owner generation."""

    class _Settings:
        def __init__(self) -> None:
            self.persisted: list[tuple[object, object]] = []

        def replace_visualizer_runtime_preset_state(
            self,
            visualizer_section,
            custom_presets,
        ) -> None:
            self.persisted.append((visualizer_section, custom_presets))

    settings = _Settings()
    manager = DisplayManager(settings_manager=settings, runtime_generation=703)
    target = SimpleNamespace(
        mode="bubble",
        visualizer_config={"mode": "bubble", "preset_bubble": 4},
        custom_presets={"bubble": {"mode": "bubble"}},
    )
    expected_owner = SimpleNamespace(
        is_retired=False,
        controller=SimpleNamespace(mode_id="bubble"),
    )
    replacement_owner = SimpleNamespace(
        is_retired=False,
        controller=SimpleNamespace(mode_id="bubble"),
    )
    try:
        manager._quick_visualizer_owner = replacement_owner
        manager.visualizer_change.preset_completed(
            "bubble",
            expected_owner=expected_owner,
            target=target,
        )

        expected_owner.is_retired = True
        manager._quick_visualizer_owner = expected_owner
        manager.visualizer_change.preset_completed(
            "bubble",
            expected_owner=expected_owner,
            target=target,
        )

        assert settings.persisted == []
    finally:
        manager._quick_visualizer_owner = None
        manager.retire_runtime()
        qt_app.processEvents()


@pytest.mark.qt
def test_display_manager_populates_and_routes_retained_context_menu(
    qt_app,
    qtbot,
    monkeypatch,
) -> None:
    class _Settings:
        def __init__(self) -> None:
            self.data = {
                "widgets": {
                    # No widgets and no visualizer are active here, so the menu
                    # must omit the visualizer submenu and the layout-edit entry.
                    "family_activation": {"visualizers": False},
                    **{
                        widget_id: {"enabled": False}
                        for widget_id in (
                            "clock",
                            "weather",
                            "media",
                            "reddit",
                            "gmail",
                            "achievement_pulse",
                            "abandonment_issues",
                        )
                    },
                },
                "transitions": {
                    "type": "Crossfade",
                    "random_always": False,
                    "pool": {"Wipe": True},
                },
                "accessibility": {
                    "dimming": {"enabled": False, "opacity": 40},
                    "pixel_shift": {"enabled": False, "rate": 1},
                },
                "display": {"hw_accel": False},
                "input": {"interaction_mode": False},
            }
            self.save_calls = 0

        def get(self, key: str, default=None):
            value = self.data
            for part in key.split("."):
                if not isinstance(value, dict) or part not in value:
                    return default
                value = value[part]
            return value

        @staticmethod
        def to_bool(value, default: bool = False) -> bool:
            return SettingsManager.to_bool(value, default)

        def get_bool(self, key: str, default: bool = False) -> bool:
            return self.to_bool(self.get(key, default), default)

        def set(self, key: str, value) -> None:
            target = self.data
            parts = key.split(".")
            for part in parts[:-1]:
                target = target.setdefault(part, {})
            target[parts[-1]] = value

        def save(self) -> None:
            self.save_calls += 1

        def get_widgets_map(self):
            return deepcopy(self.data["widgets"])

    settings = _Settings()
    run_as(monkeypatch, SCREENSAVER)
    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", lambda _unit: None)
    manager = DisplayManager(settings_manager=settings, runtime_generation=704)
    previous = []
    next_images = []
    settings_requests = []
    exits = []
    manager.previous_requested.connect(lambda: previous.append(True))
    manager.next_requested.connect(lambda: next_images.append(True))
    manager.settings_requested.connect(lambda: settings_requests.append(True))
    manager.exit_requested.connect(lambda: exits.append(True))
    try:
        assert manager.initialize_displays() == len(qt_app.screens())
        unit = manager.displays[0]
        model = unit.runtime.context_menu_model
        labels = [entry["label"] for entry in model.entries]
        assert "Edit Widget Layout" not in labels
        assert "Change Visualizer" not in labels

        def _request(action_id: str, payload: str = "", checked: bool = True):
            assert model.open_at(10.0, 12.0) is True
            assert model.requestAction(action_id, payload, checked) is True

        _request("previous")
        _request("next")
        _request("settings")
        assert previous == [True]
        assert next_images == [True]
        assert settings_requests == [True]

        _request("transition", "Wipe")
        assert settings.get("transitions.type") == "Wipe"
        assert settings.get("transitions.random_always") is False

        _request("toggle_dimming", checked=True)
        assert settings.get("accessibility.dimming.enabled") is True
        assert all(
            display.runtime.auxiliary_controller.state.dimming_enabled
            for display in manager.displays
        )

        _request("toggle_interaction", checked=True)
        assert settings.get("input.interaction_mode") is True
        _request("exit")
        assert exits == [True]
        assert settings.save_calls == 3

        manager.cleanup()
        qtbot.waitUntil(
            lambda: not manager._retiring_quick_units,
            timeout=3000,
        )
    finally:
        if manager.displays:                                # a failed test must not leave pytest waiting for them
            manager.cleanup()
        if not manager._retired:
            manager.retire_runtime()
        qt_app.processEvents()


def test_context_menu_entries_are_refreshed_before_the_menu_becomes_visible(
    qt_app,
    qtbot,
    monkeypatch,
) -> None:
    """LC-05: the retained menu must never show (then rebuild) stale rows.

    Product state changed since the last open (here: dimming) must already be in
    the model's entries at the instant the menu turns visible.
    """

    class _Settings:
        def __init__(self) -> None:
            self.data = {
                "widgets": {"family_activation": {"visualizers": False}},
                "transitions": {"type": "Crossfade", "random_always": False},
                "accessibility": {
                    "dimming": {"enabled": False, "opacity": 40},
                    "pixel_shift": {"enabled": False, "rate": 1},
                },
                "display": {"hw_accel": False},
                "input": {"interaction_mode": False},
            }

        def get(self, key: str, default=None):
            value = self.data
            for part in key.split("."):
                if not isinstance(value, dict) or part not in value:
                    return default
                value = value[part]
            return value

        @staticmethod
        def to_bool(value, default: bool = False) -> bool:
            return SettingsManager.to_bool(value, default)

        def get_bool(self, key: str, default: bool = False) -> bool:
            return self.to_bool(self.get(key, default), default)

        def save(self) -> None:
            pass

        def get_widgets_map(self):
            return deepcopy(self.data["widgets"])

    settings = _Settings()
    run_as(monkeypatch, SCREENSAVER)
    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", lambda _unit: None)
    manager = DisplayManager(settings_manager=settings, runtime_generation=705)
    try:
        assert manager.initialize_displays() == len(qt_app.screens())
        unit = manager.displays[0]
        model = unit.runtime.context_menu_model

        def _dimming_checked() -> bool:
            return next(
                entry["checked"]
                for entry in model.entries
                if entry["actionId"] == "toggle_dimming"
            )

        assert _dimming_checked() is False
        # Product state changes while the menu is closed; nothing refreshes it yet.
        settings.data["accessibility"]["dimming"]["enabled"] = True
        seen_at_open = []
        model.visibilityChanged.connect(
            lambda visible: seen_at_open.append(_dimming_checked()) if visible else None
        )

        unit.runtime._input.context_menu_requested.emit(QPoint(10, 12))

        assert model.menuVisible is True
        assert seen_at_open == [True]
    finally:
        if manager.displays:
            manager.cleanup()
            qtbot.waitUntil(lambda: not manager._retiring_quick_units, timeout=3000)
        if not manager._retired:
            manager.retire_runtime()
        qt_app.processEvents()


def test_display_manager_owns_layout_slot_persistence_and_fenced_reload(
    qt_app,
) -> None:
    class _Settings:
        def __init__(self) -> None:
            self.widgets = {
                "clock": {
                    "enabled": True,
                    "position": "Top Left",
                    "display_mode": "digital",
                    "display_mode_overrides": {"screen:A": "analog"},
                },
            }
            self.save_calls = 0

        def get_widgets_map(self):
            return deepcopy(self.widgets)

        def peek_store_key(self, _key):
            return self.widgets

        def set_widgets_map(self, widgets, *, emit_change=True) -> None:
            self.widgets = deepcopy(widgets)

        def save(self) -> None:
            self.save_calls += 1

    settings = _Settings()
    manager = DisplayManager(settings_manager=settings, runtime_generation=702)
    reloads = []
    manager.custom_layout_reload_requested.connect(
        lambda kind, generation, identity: reloads.append(
            (kind, generation, identity)
        )
    )
    try:
        assert manager.layout_slots.save("1") is True
        settings.widgets["clock"]["position"] = "Bottom Right"
        settings.widgets["clock"]["display_mode"] = "analog"
        settings.widgets["clock"]["display_mode_overrides"] = {"screen:A": "digital"}
        assert manager.layout_slots.load("1") is True
        assert settings.widgets["clock"]["position"] == "Top Left"
        assert settings.widgets["clock"]["display_mode"] == "digital"
        assert settings.widgets["clock"]["display_mode_overrides"] == {"screen:A": "analog"}
        assert settings.save_calls == 2
        assert reloads == [("slot_load", 702, id(manager))]
        assert manager.layout_slots.save("bad") is False
        assert manager.layout_slots.load("9") is False
    finally:
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_display_manager_routes_descriptors_and_images_by_screen_identity(qt_app) -> None:
    published = []
    media_wakes = []

    class _MediaService:
        def wake_from_idle(self) -> None:
            media_wakes.append(True)

    class _RuntimeManager:
        def get_widget_service(self, widget_id: str):
            return _MediaService() if widget_id == "media" else None

    class _Unit:
        def __init__(self, screen_index: int, size: QSize, dpr: float) -> None:
            self.screen_index = screen_index
            self._size = QSize(size)
            self._dpr = dpr
            self.runtime = SimpleNamespace(
                widget_runtime_manager=_RuntimeManager(),
                scene_controller=SimpleNamespace(presentation_image=None),
                describe_runtime_state=lambda: {"screen_index": self.screen_index},
                auxiliary_controller=SimpleNamespace(
                    set_dimming=lambda enabled, opacity: published.append(
                        (self.screen_index, "dimming", enabled, opacity)
                    )
                ),
                display_identity=SimpleNamespace(
                    as_dict=lambda: {"screen_index": self.screen_index}
                ),
            )
            self.retirement_qobject = QObject()
            self.retirement_owner = SimpleNamespace(screen_index=screen_index)
            self.clear_calls = 0
            self.quiesce_calls = 0
            self.transitions = []
            self._running_request = None
            self.manager = None

        def processing_descriptor(self, display_mode: DisplayMode):
            return DisplayProcessingDescriptor(
                screen_index=self.screen_index,
                target_size=QSize(self._size),
                logical_size=QSize(
                    int(round(self._size.width() / self._dpr)),
                    int(round(self._size.height() / self._dpr)),
                ),
                display_mode=display_mode,
                device_pixel_ratio=self._dpr,
            )

        def current_image(self):
            return self.runtime.scene_controller.presentation_image

        def present_captured_image(self, image) -> None:
            self.runtime.scene_controller.presentation_image = image
            published.append(
                (self.screen_index, QSize(*image.pixel_size), image.source_path)
            )

        def start_transition(self, request) -> None:
            # Once a source image exists, a newer image transitions rather than
            # snapping in (R7 transactional admission). The route resolves the
            # transition from Settings; record it here for the test.
            self.transitions.append(request)
            self._running_request = request

        def finalize_transition(self) -> None:
            request = self._running_request
            assert request is not None
            self.runtime.scene_controller.presentation_image = (
                request.destination_image
            )
            self._running_request = None
            self.manager.image_batch.finalized(
                self,
                SimpleNamespace(
                    destination_image_identity=request.destination_image.identity,
                ),
            )

        def runtime_retirement_roots(self):
            return ((self.retirement_qobject,), (self.retirement_owner,))

        def clear(self) -> None:
            self.clear_calls += 1
            self.runtime.scene_controller.presentation_image = None

        def quiesce(self) -> None:
            self.quiesce_calls += 1

        def has_running_transition(self) -> bool:
            return self._running_request is not None

    class _Settings:
        def get(self, key: str, default=None):
            if key == "transitions":
                return {
                    "type": "Slide",
                    "random_always": False,
                    "durations": {"Slide": 275},
                    "slide": {"direction": "Random"},
                }
            if key == "display.hw_accel":
                return False
            return default

    manager = DisplayManager(
        display_mode=DisplayMode.FIT,
        settings_manager=_Settings(),
    )
    manager.displays = [
        _Unit(2, QSize(1920, 1080), 1.0),
        _Unit(5, QSize(2560, 1440), 2.0),
    ]
    for _unit in manager.displays:
        _unit.manager = manager
    try:
        descriptors = manager.snapshot_processing_descriptors()
        assert [item.screen_index for item in descriptors] == [2, 5]
        assert [item.target_size for item in descriptors] == [
            QSize(1920, 1080),
            QSize(2560, 1440),
        ]
        assert [item.logical_size for item in descriptors] == [
            QSize(1920, 1080),
            QSize(1280, 720),
        ]
        assert all(item.display_mode is DisplayMode.FIT for item in descriptors)
        assert manager.has_presented_image() is False
        assert manager.media_routes.wake() == 2
        assert media_wakes == [True, True]
        assert manager.describe_display_states() == (
            {"screen_index": 2},
            {"screen_index": 5},
        )
        qobjects, python_owners = manager.collect_runtime_retirement_roots()
        assert qobjects[0] is manager
        assert qobjects[1:] == [
            manager.transition_warmup,               # the helpers it has here end with it (R-318)
            manager.monitor_watch,
            manager.displays[0].retirement_qobject,
            manager.displays[1].retirement_qobject,
        ]
        assert python_owners == [
            manager.displays[0].retirement_owner,
            manager.displays[1].retirement_owner,
        ]

        # First image on each screen has no prior source, so it is published
        # directly and becomes that screen's authoritative image.
        manager.present_processed_presentation_image(
            5, _presentation_image(8, 6, "five.jpg"), "five.jpg"
        )
        manager.present_processed_presentation_image(
            2, _presentation_image(8, 6, "two.jpg"), "two.jpg"
        )
        assert published == [
            (5, QSize(8, 6), "five.jpg"),
            (2, QSize(8, 6), "two.jpg"),
        ]
        assert manager.current_images == {5: "five.jpg", 2: "two.jpg"}

        # A newer broadcast image now has a source on each screen, so it routes a
        # per-screen transition (R7) rather than snapping in; nothing new is
        # direct-published.
        manager.image_batch.open({2, 5})
        manager.present_processed_presentation_image(
            2, _presentation_image(8, 6, "all.jpg"), "all.jpg"
        )
        manager.present_processed_presentation_image(
            5, _presentation_image(8, 6, "all.jpg"), "all.jpg"
        )
        assert published == [
            (5, QSize(8, 6), "five.jpg"),
            (2, QSize(8, 6), "two.jpg"),
        ]
        assert manager.displays[0].transitions[-1].source_image.source_path == "two.jpg"
        assert manager.displays[1].transitions[-1].source_image.source_path == "five.jpg"
        for _dest in manager.displays:
            assert _dest.transitions[-1].destination_image.source_path == "all.jpg"

        # Each routed transition finalizes to the broadcast image.
        for _dest in manager.displays:
            _dest.finalize_transition()
        assert manager.current_images == {2: "all.jpg", 5: "all.jpg"}
        manager.set_transition_work_pending(True, screen_index=5)
        assert manager.has_transition_work_pending() is True
        manager.set_transition_work_pending(False)
        assert manager.has_transition_work_pending() is False
        manager.quiesce_all()
        assert [unit.quiesce_calls for unit in manager.displays] == [1, 1]
        manager.clear_all()
        assert [unit.clear_calls for unit in manager.displays] == [1, 1]
        assert manager.current_images == {}
        manager.displays[1].runtime.scene_controller.presentation_image = object()
        assert manager.has_presented_image() is True
        with pytest.raises(IndexError):
            manager.present_processed_presentation_image(
                1, _presentation_image(8, 6, "missing.jpg"), "missing.jpg"
            )
    finally:
        manager.displays = []
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_display_manager_resolves_one_transition_spec_and_commits_on_finalize(
    qt_app,
) -> None:
    class _Settings:
        def get(self, key: str, default=None):
            if key == "transitions":
                return {
                    "type": "Slide",
                    "random_always": False,
                    "durations": {"Slide": 275},
                    "slide": {"direction": "Random"},
                }
            if key == "display.hw_accel":
                return False
            return default

    class _Unit:
        def __init__(self, screen_index: int, source_path: str) -> None:
            self.screen_index = screen_index
            self._current = _presentation_image(4, 3, source_path)
            self.request = None
            self.active = False

        def current_image(self):
            return self._current

        def present_captured_image(self, image) -> None:
            self._current = image

        def start_transition(self, request) -> None:
            assert self.request is None
            self.request = request
            self.active = True

        def has_running_transition(self) -> bool:
            return self.active

        def finalize(self, manager: DisplayManager) -> None:
            assert self.request is not None
            self._current = self.request.destination_image
            self.active = False
            manager.image_batch.finalized(
                self,
                SimpleNamespace(
                    destination_image_identity=self._current.identity,
                ),
            )

    manager = DisplayManager(
        settings_manager=_Settings(),
        runtime_generation=703,
    )
    first = _Unit(2, "old-two.jpg")
    second = _Unit(5, "old-five.jpg")
    manager.displays = [first, second]
    completed = []
    manager.transition_completed.connect(completed.append)
    try:
        manager.set_transition_work_pending(True)
        manager.present_processed_presentation_image(
            2, _presentation_image(8, 6, "two.jpg"), "two.jpg"
        )
        manager.present_processed_presentation_image(
            5, _presentation_image(10, 7, "five.jpg"), "five.jpg"
        )

        assert first.request is not None
        assert second.request is not None
        assert first.request.transition_id == second.request.transition_id == "slide"
        # R146 compensates the delayed secondary presentation with 400 ms
        # of additional duration; both displays still share one specification.
        assert first.request.duration_ms == 275
        assert second.request.duration_ms == 675
        assert first.request.direction == second.request.direction
        assert first.request.parameters == second.request.parameters
        assert first.request.source_image.source_path == "old-two.jpg"
        assert second.request.source_image.source_path == "old-five.jpg"
        assert first.request.destination_image.source_path == "two.jpg"
        assert second.request.destination_image.source_path == "five.jpg"
        assert manager.current_images == {}
        assert manager.has_transition_work_pending() is True

        first.finalize(manager)
        assert manager.current_images == {2: "two.jpg"}
        assert manager.has_transition_work_pending() is True
        second.finalize(manager)
        assert manager.current_images == {2: "two.jpg", 5: "five.jpg"}
        assert manager.has_transition_work_pending() is False
        assert completed == [2, 5]
    finally:
        manager.displays = []
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()


def test_display_manager_shares_engine_random_selection_across_batch_and_previous(
    qt_app,
) -> None:
    """TX-02: the engine's in-memory Random pick, not persisted Settings, drives batches."""

    from rendering.quick.transitions.request_resolution import RandomTransitionSelection

    transitions = {
        "type": "Crossfade",
        "random_always": True,
        "pool": {"Slide": True, "Wipe": True},
        "durations": {"Slide": 275, "Wipe": 300},
        "slide": {"direction": "Right to Left"},
        "wipe": {"direction": "Bottom to Top"},
        # Stale value left by older builds; it must not select anything.
        "random_choice": "Crossfade",
    }

    class _Settings:
        def get(self, key: str, default=None):
            if key == "transitions":
                return transitions
            if key == "display.hw_accel":
                return False
            return default

        def get_bool(self, key: str, default: bool = False) -> bool:
            return bool(self.get(key, default))

    manager = DisplayManager(settings_manager=_Settings(), runtime_generation=704)
    try:
        manager.set_transition_work_pending(True)
        assert manager.image_batch.resolve() is None

        manager.image_batch._forget()
        manager.set_random_transition_selection(
            RandomTransitionSelection("Slide", direction="Top to Bottom")
        )
        spec = manager.image_batch.resolve()
        assert spec is not None
        assert (spec.transition_id, spec.direction) == ("slide", "down")
        assert manager.image_batch.resolve() is spec

        # Previous/implicit batches make no new pick and reuse the current one.
        manager.image_batch._forget()
        again = manager.image_batch.resolve()
        assert again is not None
        assert (again.transition_id, again.direction) == ("slide", "down")

        manager.image_batch._forget()
        manager.set_random_transition_selection(
            RandomTransitionSelection("Wipe", direction="Diagonal TL-BR")
        )
        wipe = manager.image_batch.resolve()
        assert wipe is not None
        assert (wipe.transition_id, wipe.direction) == ("wipe", "diag_tl_br")

        assert transitions["slide"] == {"direction": "Right to Left"}
        assert transitions["wipe"] == {"direction": "Bottom to Top"}
        with pytest.raises(TypeError):
            manager.set_random_transition_selection("Slide")
    finally:
        manager.displays = []
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()


def _visualizer_item(display_identity: str, extent: tuple[float, float]):
    return CustomLayoutSessionItem(
        source_key=CustomLayoutKey("spotify_visualizer", display_identity),
        model_identity="spotify_visualizer",
        baseline_global_rect=QRect(120, 90, int(extent[0]), int(extent[1])),
        current_global_rect=QRect(120, 90, int(extent[0]), int(extent[1])),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        viewport_resize_capable=True,
        baseline_viewport_extent=extent,
    )


def _committed(controller: VisualizerRuntimeController, extent) -> None:
    controller.commit_presentation_metrics(
        resolve_visualizer_presentation(
            policy=get_visualizer_presentation_policy("bubble"),
            display_size=(1920.0, 1080.0),
            outer_origin=(40.0, 60.0),
            viewport_extent=extent,
            **neutral_card_shadow_kwargs(),
        )
    )


@pytest.mark.qt
def test_runtime_owns_exactly_one_widget_runtime_manager_and_retires_it(
    qt_app,
) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=70,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    try:
        # Exactly one neutral capability/service owner exists for this display
        # generation, and the accessor returns that same instance every time.
        manager = runtime.widget_runtime_manager
        assert isinstance(manager, WidgetRuntimeManager)
        assert runtime.widget_runtime_manager is manager
        assert manager.is_retired is False

        state = runtime.describe_runtime_state()["widget_runtime_manager"]
        assert state == {
            "present": True,
            "retired": False,
        }
    finally:
        # Closing the runtime retires the neutral owner exactly once. Retirement
        # is idempotent: a second close does not re-run service teardown.
        assert runtime.close_runtime() is True
        assert manager.is_retired is True
        retired_state = runtime.describe_runtime_state()["widget_runtime_manager"]
        assert retired_state["retired"] is True
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_replacement_generation_builds_its_own_widget_runtime_manager(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    first = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=71,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    first_manager = first.widget_runtime_manager
    assert first.close_runtime() is True
    assert first_manager.is_retired is True

    second = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=72,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    try:
        # A replacement generation owns its own live neutral manager, never the
        # retired one from the prior generation.
        assert second.widget_runtime_manager is not first_manager
        assert second.widget_runtime_manager.is_retired is False
    finally:
        second.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_runtime_binds_visualizer_render_source_with_exact_identity(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=62,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    controller = VisualizerRuntimeController(
        runtime_generation=62,
        bar_count=24,
        initial_mode="bubble",
        engine_factory=lambda _bar_count: object(),
    )
    try:
        identity = runtime.bind_visualizer_render_source(
            controller, engine_generation=3, activation_id=7
        )
        assert identity.runtime_generation == 62
        assert identity.engine_generation == 3
        assert identity.activation_id == 7
        assert identity.mode_id == "bubble"
        # The retained scene item now owns exactly that activation identity.
        assert runtime.scene_controller.visualizer_render_identity == identity
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_runtime_binds_visualizer_viewport_config_with_committed_and_custom_override(
    qt_app,
) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=61,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    controller = VisualizerRuntimeController(
        runtime_generation=61,
        bar_count=24,
        initial_mode="bubble",
        engine_factory=lambda _bar_count: object(),
    )
    try:
        # Ordinary runtime truth: a saved WIDE committed extent.
        _committed(controller, (630.0, 280.0))
        assert controller.presentation_viewport_extent == (630.0, 280.0)

        # Bind the corrected-G4 config seam once at the display owner. Binding
        # with no CUSTOM session retires any override -> committed still wins.
        runtime.bind_visualizer_view(
            controller.set_custom_viewport_override, framed_view_sink=controller.set_framed_view,
            motion_span_sink=controller.set_display_motion_span_px, environment_listener=lambda: None)
        assert controller.presentation_viewport_extent == (630.0, 280.0)

        # Enter CUSTOM; a live edge drag drives only the temporary override.
        session = CustomLayoutSession()
        item = _visualizer_item("display:a", (630.0, 280.0))
        session.add_item(item)
        runtime.scene_controller.bind_custom_layout_session(
            session,
            display_identity="display:a",
            display_origin=QPoint(0, 0),
        )
        assert controller.presentation_viewport_extent == (630.0, 280.0)

        item.set_viewport_extent(840.0, 280.0)
        session.notify_item_changed(item)
        assert controller.presentation_viewport_extent == (840.0, 280.0)

        # An ordinary committed republish during CUSTOM cannot erase the override.
        _committed(controller, (420.0, 280.0))
        assert controller.presentation_viewport_extent == (840.0, 280.0)

        # Ending CUSTOM retires the override -> falls back to committed, never a
        # manufactured canonical.
        runtime.scene_controller.clear_custom_layout_session()
        assert controller.presentation_viewport_extent == (420.0, 280.0)
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def test_media_shortcuts_cross_displays_once_and_ignore_retired_owners() -> None:
    """Transport is one GUI admission, not one action per display or per focus."""
    from types import SimpleNamespace

    commands: list[tuple[str, str]] = []

    class _Unit:
        def __init__(self, name: str, *, accepts: bool = False) -> None:
            self.name = name
            self.accepts = accepts
            self.is_retired = False

        def request_media_transport(self, key: str) -> bool:
            commands.append((self.name, key))
            return self.accepts

    focused = _Unit("focused")
    media_owner = _Unit("media", accepts=True)
    another_owner = _Unit("another", accepts=True)
    from tests._display_manager_doubles import bare_display_manager

    # _Unit stays hand-built on purpose: it records each transport request and answers accept/refuse per display.
    manager = bare_display_manager(_retired=False, displays=[focused, media_owner, another_owner])

    for action in ("play", "previous", "next"):
        assert manager.media_routes.press(focused, action)
        assert commands[-2:] == [("focused", action), ("media", action)]
    assert not any(name == "another" for name, _ in commands)

    commands.clear()
    focused.accepts = True
    assert manager.media_routes.press(focused, "play")
    assert commands == [("focused", "play")]

    commands.clear()
    focused.is_retired = True
    assert not manager.media_routes.press(focused, "play")
    assert commands == []

    focused.is_retired = False
    media_owner.is_retired = True
    focused.accepts = False
    assert manager.media_routes.press(focused, "next")
    assert commands == [("focused", "next"), ("another", "next")]
    commands.clear()
    manager._retired = True
    assert not manager.media_routes.press(focused, "play")
    manager._retired = False
    assert not manager.media_routes.press(_Unit("stale"), "play")
    assert commands == []
