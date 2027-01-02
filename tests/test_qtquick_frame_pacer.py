"""Contracts for Qt-owned retained-scene transition frame demand."""

from __future__ import annotations

import ast
import math
from pathlib import Path

import pytest
from PySide6.QtCore import QObject

from rendering.quick.frame_pacer import QuickFrameDemand, QuickFramePacer, QuickPacerState
from tests._visualizer_surface_doubles import surface_over

ROOT = Path(__file__).resolve().parents[1]


class _Window(QObject):
    def __init__(self, *, visible: bool = True) -> None:
        super().__init__()
        self._visible = bool(visible)

    def isVisible(self) -> bool:  # noqa: N802 - mirrors QWindow API
        return self._visible


class _NativeDriver:
    def __init__(self) -> None:
        self.calls: list[tuple[bool, float]] = []
        self.animation_ticks = 0
        self.update_requests = 0

    def publish(self, active: bool, target_hz: float) -> None:
        self.calls.append((bool(active), float(target_hz)))

    def describe(self) -> dict[str, object]:
        active, target_hz = self.calls[-1] if self.calls else (False, 0.0)
        return {
            "animation_running": active,
            "target_hz": target_hz,
            "animation_ticks": self.animation_ticks,
            "update_requests": self.update_requests,
        }


def _pacer(target_hz: float = 100.0, *, visible: bool = True):
    window = _Window(visible=visible)
    native = _NativeDriver()
    pacer = QuickFramePacer(
        window,  # type: ignore[arg-type]
        target_hz,
        driver_state_setter=native.publish,
        driver_state_provider=native.describe,
    )
    return pacer, window, native


@pytest.mark.parametrize("rate", (0.0, -1.0, math.inf, -math.inf, math.nan))
def test_target_rate_must_be_finite_and_positive(rate):
    with pytest.raises(ValueError):
        QuickPacerState(rate)


def test_pacer_has_no_python_timer_frame_swap_feedback_or_visualizer_demand() -> None:
    source = (ROOT / "rendering" / "quick" / "frame_pacer.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_names: set[str] = set()
    referenced_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported_names.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            imported_names.update(alias.asname or alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.Name):
            referenced_names.add(node.id)
    assert "QTimer" not in imported_names
    assert "QTimer" not in referenced_names
    assert "PreciseTimer" not in referenced_names
    assert "frameSwapped.connect" not in source
    assert "requestUpdate()" not in source
    for forbidden in ("set_visualizer_active", "set_visualizer_sync"):
        assert forbidden not in source
    assert not hasattr(QuickFrameDemand, "VISUALIZER")


def test_qml_frame_driver_uses_native_animation_and_per_display_gate() -> None:
    qml = (ROOT / "rendering" / "quick" / "qml" / "DisplayScene.qml").read_text(encoding="utf-8")
    assert "FrameAnimation {" in qml
    assert "running: displayScene.transitionFrameDriverActive" in qml
    assert "transitionFrameTargetHz" in qml
    assert "const intervalS = 1.0 / Math.max(1.0, targetHz)" in qml
    assert "intervalsPassed" in qml
    assert "transitionRenderItem.update()" in qml
    assert "onTransitionFrameTargetHzChanged" in qml
    assert "transitionFrameNextDueS = 0.0" in qml
    assert "if (running)" in qml
    assert "reset()" in qml
    assert "Timer {" not in qml



def test_qml_native_driver_discards_old_deadline_on_restart_and_display_retarget() -> None:
    qml = (ROOT / "rendering" / "quick" / "qml" / "DisplayScene.qml").read_text(encoding="utf-8")

    retarget = qml.split("onTransitionFrameTargetHzChanged", 1)[1].split("FrameAnimation {", 1)[0]
    assert "transitionFrameNextDueS = 0.0" in retarget

    running_changed = qml.split("onRunningChanged:", 1)[1].split("onTriggered:", 1)[0]
    assert "transitionFrameNextDueS = 0.0" in running_changed
    assert "if (running)" in running_changed
    assert "reset()" in running_changed

    triggered = qml.split("onTriggered:", 1)[1].split("}", 1)[0]
    # No while/catch-up loop may repay elapsed time after a stall. The gate
    # computes how many intervals were missed and still issues one update only.
    assert "while" not in triggered


def test_hidden_window_keeps_native_driver_stopped_until_resume() -> None:
    pacer, window, native = _pacer(60.0, visible=False)
    pacer.set_transition_active(True)

    assert pacer.describe()["paused"] is True
    assert native.calls == [(False, 60.0)]

    window._visible = True
    assert pacer.resume() is True
    assert native.calls[-1] == (True, 60.0)


def test_transition_demand_publishes_native_state_only_on_control_edges() -> None:
    pacer, _window, native = _pacer(165.0)
    assert pacer.is_active() is False
    pacer.set_transition_active(True)
    pacer.set_transition_active(True)
    assert pacer.is_active() is True
    assert native.calls == [(True, 165.0)]

    pacer.set_transition_active(False)
    assert native.calls[-1] == (False, 165.0)
    assert len(native.calls) == 2


def test_pause_resume_stop_preserve_demand_without_per_frame_python_work() -> None:
    pacer, _window, native = _pacer(60.0)
    pacer.set_transition_active(True)
    assert native.calls[-1] == (True, 60.0)

    assert pacer.pause() is True
    assert pacer.pause() is False
    assert pacer.demands == QuickFrameDemand.TRANSITION
    assert native.calls[-1] == (False, 60.0)

    assert pacer.resume() is True
    assert pacer.resume() is False
    assert native.calls[-1] == (True, 60.0)

    pacer.stop()
    assert pacer.is_active() is False
    assert native.calls[-1] == (False, 60.0)


def test_stop_does_not_clear_hidden_window_pause_ownership() -> None:
    pacer, window, native = _pacer(60.0, visible=False)
    pacer.set_transition_active(True)
    assert pacer.describe()["paused"] is True
    assert native.calls[-1] == (False, 60.0)

    pacer.stop()
    assert pacer.demands == QuickFrameDemand.NONE
    assert pacer.describe()["paused"] is True
    assert native.calls[-1] == (False, 60.0)

    # Re-admission while the window is still hidden remains inactive. Only the
    # visibility owner may clear the pause via resume().
    pacer.set_transition_active(True)
    assert pacer.is_active() is False
    assert native.calls[-1] == (False, 60.0)
    window._visible = True
    assert pacer.resume() is True
    assert native.calls[-1] == (True, 60.0)


def test_target_retarget_updates_native_per_display_gate() -> None:
    pacer, _window, native = _pacer(60.0)
    pacer.set_transition_active(True)
    pacer.set_target_hz(120.0)
    assert pacer.target_hz == 120.0
    assert native.calls[-1] == (True, 120.0)
    assert pacer.describe()["interval_ns"] == pytest.approx(round(1_000_000_000 / 120), abs=1)


def test_describe_samples_native_counters_without_per_frame_callback() -> None:
    pacer, _window, native = _pacer(165.0)
    pacer.set_transition_active(True)
    native.animation_ticks = 17
    native.update_requests = 11

    described = pacer.describe()
    assert described["driver"] == "qml_frame_animation"
    assert described["requested_opportunities"] == 17
    assert described["issued_update_requests"] == 11
    assert "skipped_deadlines" not in described
    assert "frame_swaps" not in described
    assert "update_pending" not in described
    assert described["animation_running"] is True


def test_close_stops_native_driver_and_rejects_new_admission() -> None:
    pacer, _window, native = _pacer()
    pacer.set_transition_active(True)
    pacer.close()
    assert native.calls[-1] == (False, 100.0)
    assert pacer.describe()["closed"] is True
    with pytest.raises(RuntimeError, match="closed"):
        pacer.set_transition_active(True)


def test_only_supported_nonzero_demand_bits_are_accepted() -> None:
    pacer, _window, _native = _pacer()
    with pytest.raises(ValueError, match="unsupported"):
        pacer.set_demand(QuickFrameDemand.NONE, True)
    with pytest.raises(ValueError, match="unsupported"):
        pacer.set_demand(QuickFrameDemand(8), True)


def test_describe_names_only_actual_custom_quick_demands() -> None:
    pacer, _window, _native = _pacer()
    pacer.set_transition_active(True)
    assert pacer.describe()["demands"] == ["transition"]


_GATE_ENGINE = []


def _qml_transition_gate():
    """DisplayScene.qml's pure per-tick gate, evaluated by a real JS engine (one engine for the
    module; only JSON text crosses it, so no JS value outlives it)."""
    import json

    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QJSEngine

    QGuiApplication.instance() or QGuiApplication([])  # GUI app: a plain QCoreApplication breaks later GL tests
    if not _GATE_ENGINE:
        qml = (ROOT / "rendering" / "quick" / "qml" / "DisplayScene.qml").read_text(encoding="utf-8")
        start = qml.index("function transitionFrameGate(")
        end = qml.index("\n    }\n", start) + len("\n    }\n")
        body = qml[start:end]
        engine = QJSEngine()
        engine.evaluate(body)
        _GATE_ENGINE.append(engine)
    engine = _GATE_ENGINE[0]

    def tick(gate, elapsed_s, target_hz, visualizer_frames, fill_s=0.025):
        text = engine.evaluate(
            f"JSON.stringify(transitionFrameGate({json.dumps(gate)}, {elapsed_s!r}, {target_hz!r}, "
            f"{visualizer_frames!r}, {fill_s!r}))"
        ).toString()
        result = json.loads(text)
        return result, {"nextDueS": result["nextDueS"], "lastVisualizerS": result["lastVisualizerS"],
                        "seenVisualizerFrames": result["seenVisualizerFrames"]}

    return engine, tick


def test_transition_rides_visualizer_frames_and_fills_in_when_they_stop() -> None:
    """Bubble micro-flicker (2026-10-03): on a 165 Hz display the transition's own ~115 Hz ticks,
    unaligned with the Visualizer's 90 Hz frames, drew ~210 frames a second, ~120 of them an
    unchanged Visualizer state. While Visualizer frames arrive the transition requests none of
    its own (it samples wall time on every frame); once they stop it fills in at its own rate."""
    _engine, tick = _qml_transition_gate()
    gate = {"nextDueS": 0.0, "lastVisualizerS": -1.0, "seenVisualizerFrames": 0}
    requests, t, frames = 0, 0.0, 0
    for i in range(115):                         # one second of ~115 Hz ticks
        t = i / 115.0
        frames = int(t * 90.0) + 1               # Visualizer frames requested so far (90 Hz)
        result, gate = tick(gate, t, 165.0, frames)
        requests += bool(result["request"])
    assert requests == 0
    # The Visualizer stops (pause, mode change): within the fill gap the transition resumes on
    # its own ticks and never stalls.
    stopped_at = t
    own = []
    for i in range(1, 40):
        now = stopped_at + i / 115.0
        result, gate = tick(gate, now, 165.0, frames)
        if result["request"]:
            own.append(now)
    assert own and own[0] - stopped_at <= 0.025 + 1 / 115.0
    assert len(own) >= 30


def test_transition_gate_without_a_visualizer_keeps_its_display_rate() -> None:
    _engine, tick = _qml_transition_gate()
    gate = {"nextDueS": 0.0, "lastVisualizerS": -1.0, "seenVisualizerFrames": 0}
    requests = 0
    for i in range(1000):                         # 1 kHz ticks for one second, 60 Hz display
        result, gate = tick(gate, i / 1000.0, 60.0, 0)
        requests += bool(result["request"])
    assert 59 <= requests <= 61


def test_scene_counts_visualizer_frames_into_the_gate_only_while_a_transition_runs() -> None:
    """Dormant cost is zero: Visualizer frames touch the QML gate only while this display's
    transition driver runs."""
    from PySide6.QtGui import QGuiApplication

    from rendering.quick.scene_controller import QuickSceneController

    QGuiApplication.instance() or QGuiApplication([])  # GUI app: a plain QCoreApplication breaks later GL tests

    class _Item:
        updates = 0

        def update(self) -> None:
            _Item.updates += 1

    root = QObject()
    root.setProperty("transitionVisualizerFrames", 0.0)
    from types import SimpleNamespace

    scene = SimpleNamespace(_scene_root=root, _transition_frames_active=False, _transition_visualizer_frames=0,
                            _perf_hud_enabled=False)
    surface = surface_over(item=_Item(), presented=lambda: QuickSceneController._on_visualizer_presented(scene))

    assert surface.request_present()
    assert root.property("transitionVisualizerFrames") == 0.0
    scene._transition_frames_active = True
    for _ in range(3):
        assert surface.request_present()
    assert root.property("transitionVisualizerFrames") == 3.0
    scene._transition_frames_active = False
    surface.request_present()
    assert root.property("transitionVisualizerFrames") == 3.0
    assert _Item.updates == 5


def _hud_scene(item_updates: list):
    """A scene controller's PERF HUD state on plain doubles: the scene and the Visualizer's controls record each text write
    together with how many Visualizer update requests had been made at that moment."""
    from types import SimpleNamespace

    from rendering.quick.scene_controller import QuickSceneController

    writes: list[tuple[str, int]] = []

    class _Root:
        def __init__(self, name: str) -> None:
            self.name = name

        def setProperty(self, key: str, value) -> bool:
            if key == "perfHudText":
                writes.append((self.name, len(item_updates)))
            return True

    class _Item:
        native_route = None

        def update(self) -> None:
            item_updates.append(1)

    telemetry = SimpleNamespace(snapshot=lambda: SimpleNamespace(
        draw_count=0, last_logical_revision=0, last_logical_timestamp=0.0, drawn_mode_id="bubble"))
    scene = SimpleNamespace(
        _perf_hud_enabled=True, _perf_hud_pending=None, _perf_hud_visualizer_presenting=False,
        _perf_last_swap_ns=0, _perf_window_swaps=0, _perf_window_started_ns=0, _perf_window_dt_max_ms=0.0,
        _perf_pacer_state_provider=None, _perf_last_pacer_requested=0, _perf_last_pacer_issued=0,
        _perf_last_pacer_skipped=0, _background_item=None, _perf_last_transition_duration_ms=0.0,
        _window=SimpleNamespace(screen_index=1), _visualizer_telemetry=telemetry,
        _perf_last_visualizer_draw_count=0, _perf_last_visualizer_revision=0, _perf_last_native_visualizer=None,
        _frame_trace=None, _scene_root=_Root("scene"),
        _transition_frames_active=False, _transition_visualizer_frames=0)
    scene._visualizer_surface = surface_over(
        item=_Item(), presented=lambda: QuickSceneController._on_visualizer_presented(scene))
    controls = _Root("visualizer")
    scene._tell_visualizer_controls = lambda **told: [controls.setProperty(*fact) for fact in told.items()]
    scene._write_perf_hud_text = lambda: QuickSceneController._write_perf_hud_text(scene)
    scene._perf_visualizer_window = lambda elapsed_s: QuickSceneController._perf_visualizer_window(scene, elapsed_s)
    scene._perf_gpu_window = lambda: QuickSceneController._perf_gpu_window(scene)
    return scene, writes


def test_perf_hud_text_rides_the_visualizer_present_request_while_it_presents() -> None:
    """Layer T (N5.1 Bubble): the HUD's once-a-second texts never begin a Qt frame of their own
    while the Visualizer presents. Written at the swap, their update request started Qt's update timer between two
    Visualizer frames, so a frame began early and the next waited for the next publication. They are held and written
    with the Visualizer's next present request instead; with no present request since the last swap they are written
    at the swap."""
    from rendering.quick.scene_controller import QuickSceneController

    updates: list = []
    scene, writes = _hud_scene(updates)
    # Presenting: a request, then the swap whose HUD window has elapsed (started at 0 ns, long past 1 s).
    scene._visualizer_surface.request_present()
    QuickSceneController._update_perf_hud_on_swap(scene)
    assert writes == [], "the HUD wrote its texts at the swap while the Visualizer presents"
    scene._visualizer_surface.request_present()
    # Written inside the next request, before its own item update (one Qt timer for both).
    assert sorted(writes) == [("scene", 1), ("visualizer", 1)]
    assert len(updates) == 2

    # Not presenting: no request since the last swap, so the texts are written at the swap itself.
    updates2: list = []
    idle, idle_writes = _hud_scene(updates2)
    QuickSceneController._update_perf_hud_on_swap(idle)
    assert sorted(idle_writes) == [("scene", 0), ("visualizer", 0)]


def _drawing_hud(monkeypatch, *, reading, surfaces):
    """A HUD whose mode draws between its seconds, over a made-up timer and card. ``surfaces``: the timer's rows."""
    from collections import deque
    from types import SimpleNamespace

    from core import gpu_load
    from core.authored_clock import authored_now
    from rendering.native.gpu_timing import samples_from
    from rendering.quick import bootstrap, scene_controller
    from rendering.quick.visualizer.native_route import NativeHudReading

    asked = SimpleNamespace(timer=0, card=0, seconds=deque())
    monkeypatch.setattr(bootstrap, "window_gpu_samples",
                        lambda _window: setattr(asked, "timer", asked.timer + 1) or samples_from(surfaces))
    monkeypatch.setattr(gpu_load, "text_seconds", asked.seconds)
    monkeypatch.setattr(scene_controller, "_PERF_GPU", SimpleNamespace(
        busy=False, reading=None, reader=SimpleNamespace(
            read=lambda: setattr(asked, "card", asked.card + 1) or reading)))
    monkeypatch.setattr(scene_controller.ThreadManager, "require_app_shared", classmethod(
        lambda _cls: SimpleNamespace(submit_io_task=lambda work, **_options: work())))
    composite, draws = object(), iter(range(100, 10_000, 60))
    scene, _writes = _hud_scene([])
    scene._visualizer_surface.item.native_route = SimpleNamespace(
        hud_reading=lambda: NativeHudReading("spectrum", composite, next(draws), 40, authored_now()))
    texts: list[str] = []
    scene._tell_visualizer_controls = lambda perfHudText: texts.append(perfHudText)

    def second() -> str:
        scene._perf_window_started_ns = 0
        scene_controller.QuickSceneController._update_perf_hud_on_swap(scene)
        return texts[-1]

    return scene, second, asked


def test_perf_hud_names_the_modes_own_gpu_time_and_the_whole_cards_figures(monkeypatch) -> None:
    from core.gpu_load import GpuReading

    card = GpuReading(22.4, 1290, 78.0)
    # A photo moves: its layer (5 ms) stands before the mode (1.5 ms) in a frame, or alone in one without the mode.
    rows = [row for frame in range(20) for row in ((2, frame, frame + 2, 5_000_000), (2, frame, frame + 2, 1_500_000))]
    rows += [(2, frame, frame + 2, 5_000_000) for frame in range(20, 60)] + [(4, 70, 72, 9_000_000)]
    _scene, second, asked = _drawing_hud(monkeypatch, reading=card, surfaces=rows)
    assert "gpu" not in second() and (asked.timer, asked.card) == (0, 0)        # nothing seen drawn yet: nothing asked
    second()
    own, whole = second().splitlines()[-1].split("|")
    assert "1.50ms" in own and all(figure in whole for figure in ("all programs", "22%", "1290MHz", "78W"))
    assert list(asked.seconds) == [(1.5, None), (1.5, card)]                    # what the log's usage line gets


def test_perf_hud_leaves_out_what_no_driver_tells(monkeypatch) -> None:
    rows = [(2, frame, frame + 2, 1_500_000) for frame in range(60)]
    _scene, second, _asked = _drawing_hud(monkeypatch, reading=None, surfaces=rows)
    second()
    second()
    assert second().splitlines()[-1] == "gpu 1.50ms/frame"


def test_with_the_performance_text_off_no_gpu_figure_is_asked_for(monkeypatch) -> None:
    scene, second, asked = _drawing_hud(monkeypatch, reading=None, surfaces=[])
    second()
    scene._perf_hud_enabled = False
    second()
    second()
    assert (asked.timer, asked.card, len(asked.seconds)) == (0, 0, 0)


def test_perf_hud_reports_the_native_route_draws() -> None:
    """Operator, 28 Nov (Vulkan, Extruded Bubble then Waveform Ribbon): the HUD's Visualizer line read only the Python
    node's telemetry, which the native route never feeds, so it logged ``viz_mode=none viz_draw_fps=0.00`` all run long
    while the core drew. A bound native route is read instead: the core's draw count of its composite and the route's
    last published revision, once a HUD second. Negative control: with the route's reading ignored (the old wiring)
    the reading is the Python node's, which reports no mode and no draws."""
    from types import SimpleNamespace

    from rendering.quick.scene_controller import QuickSceneController
    from rendering.quick.visualizer.native_route import NativeHudReading
    from core.authored_clock import authored_now

    composite = object()
    readings = iter([
        NativeHudReading("extruded_bubble", composite, 100, 40, authored_now()),
        NativeHudReading("extruded_bubble", composite, 160, 100, authored_now()),
    ])
    route = SimpleNamespace(hud_reading=lambda: next(readings))
    scene, _writes = _hud_scene([])
    scene._visualizer_telemetry = SimpleNamespace(snapshot=lambda: SimpleNamespace(
        draw_count=0, last_logical_revision=0, last_logical_timestamp=0.0, drawn_mode_id=None))
    scene._visualizer_surface.item.native_route = route

    # Through a whole HUD second (the window started at 0 ns, long past 1 s): the Visualizer text carries the native
    # mode, not the Python node's "-" (the old wiring's, and the [PERF_HUD] row's "none").
    texts: list[str] = []
    scene._tell_visualizer_controls = lambda perfHudText: texts.append(perfHudText)
    QuickSceneController._update_perf_hud_on_swap(scene)
    assert texts and texts[-1].startswith("extruded_bubble draw"), texts

    # That first reading had no baseline (no deltas); the next reports its deltas over its own elapsed time.
    mode, draw_fps, revision_rate, stamp = QuickSceneController._perf_visualizer_window(scene, 2.0)
    assert (mode, draw_fps, revision_rate) == ("extruded_bubble", 30.0, 30.0) and stamp > 0.0

    # A different composite (Spectrum's own item, or a remade one) starts a new count: no delta across it.
    scene._visualizer_surface.item.native_route = SimpleNamespace(
        hud_reading=lambda: NativeHudReading("spectrum", object(), 5, 1, authored_now()))
    assert QuickSceneController._perf_visualizer_window(scene, 1.0)[:3] == ("spectrum", 0.0, 0.0)

    # Negative control: the old wiring (no route reading) reports no mode and no draws, as the operator's log did.
    scene._visualizer_surface.item.native_route = None
    assert QuickSceneController._perf_visualizer_window(scene, 1.0)[:3] == (None, 0.0, 0.0)
