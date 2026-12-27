"""Focused post-cutover runtime-reality regressions.

Added after the first real source-mode Quick production run
(`logs/evidence_chest/08_30_RuntimeSwap_03_37/`, source 413ee365...) exposed
live product seams that the otherwise-green H destination profile did not
falsify.

The file intentionally proves end-to-end facts rather than restating ownership:
- successive Visualizer logical revisions reach the retained item;
- a valid image replacement during an active transition is admitted;
- real QWindow pointer dispatch leaves the retained QML menu visibly open;
- controller-owned logical state contains diagnostics its tick path reads.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtQuick import QQuickItem

from core.settings.visualizer_mode_registry import (
    VisualizerClipPolicy,
    VisualizerShellPolicy,
    get_visualizer_presentation_policy,
)
from engine.display_manager import DisplayManager
from rendering.quick.context_menu import build_quick_context_menu_entries
from rendering.quick.display_image_route import presentation_image_from_processed_qimage
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from widgets.spotify_visualizer import tick_helpers
from widgets.spotify_visualizer.logical_tick_state import (
    install_default_logical_tick_state,
)
from widgets.spotify_visualizer.quick_display_visualizer_owner import (
    QuickDisplayVisualizerOwner,
)

# Construct owners the way the display owner does (card kwargs + technical cache).
from tests._visualizer_presentation import make_visualizer_owner as _make_owner
from tests._invisible_windows import keep_off_screen, keep_on_own_screen

from widgets.spotify_visualizer.render_state import (
    ResolvedVisualizerPresentation,
    SpectrumFrame,
    VisualizerCommonState,
    VisualizerLogicalFrame,
)
from widgets.spotify_visualizer.runtime_controller import (
    VisualizerRuntimeController,
)




def _presentation_image(width: int, height: int, path: str):
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#224466"))
    return presentation_image_from_processed_qimage(image, image_path=path)

def _logical_frame(
    *,
    runtime_generation: int,
    engine_generation: int,
    activation_id: int,
    logical_timestamp: float,
    bars: tuple[float, ...],
) -> VisualizerLogicalFrame:
    return VisualizerLogicalFrame(
        runtime_generation=runtime_generation,
        engine_generation=engine_generation,
        activation_id=activation_id,
        source_generation=-1,
        source_activation_id=-1,
        mode_id="spectrum",
        playing=False,
        logical_timestamp=logical_timestamp,
        source_timestamp=None,
        changed=True,
        present_frame=True,
        mode_reveal_ready=False,
        common=VisualizerCommonState(
            bars=bars,
            bar_count=len(bars),
        ),
        mode_state=SpectrumFrame(animation_time=logical_timestamp),
        protected_edges=(),
    )


def _visualizer_presentation() -> ResolvedVisualizerPresentation:
    policy = get_visualizer_presentation_policy("spectrum")
    assert policy.shell_policy is VisualizerShellPolicy.CARD
    assert policy.clip_policy is VisualizerClipPolicy.CARD_INTERIOR
    # Resolve through the production resolver so the shell_style carries the full
    # card contract (background/border/shadow) that sync composition consumes.
    # A 4 px border at 1.0 scale yields the same (40,60,420,280) outer /
    # (44,64,412,272) content geometry this test previously hand-authored.
    from tests._visualizer_presentation import resolve_presentation

    return resolve_presentation(
        policy=policy,
        display_size=(1920.0, 1080.0),
        outer_origin=(40.0, 60.0),
        border_width=4.0,
        corner_radius=8.0,
    )


@pytest.mark.qt
def test_successive_visualizer_revisions_reach_retained_sync_item(
    qt_app,
    qtbot,
    monkeypatch,
) -> None:
    """A healthy logical producer is useless if the retained item syncs once."""

    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=901,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(
            always_on_top=False,
            blank_cursor=False,
        ),
    )
    owner = _make_owner(
        runtime,
        bar_count=2,
        initial_mode="spectrum",
        engine_factory=lambda _count: object(),
        presentation_resolver=_visualizer_presentation,
    )
    try:
        # The native core does not host this test's window, so the item would have no route; the route is the seam its sync
        # reaches (``VisualizerRenderItem.update`` -> ``route.sync``), recorded here as the newest logical revision the
        # bridge held at each sync.
        class _RecordingRoute:
            def __init__(self):
                self.synced = []

            def sync(self, *, bridge, **_kwargs):
                self.synced.append(0 if bridge is None else bridge.last_revision)
                return True

            def renderer_prepared(self, _identity):
                return True

            def close(self):
                pass

        route = _RecordingRoute()
        monkeypatch.setattr(
            "rendering.quick.visualizer.native_route.attach_native_route",
            lambda item, _host: item.attach_native_route(route) or route,
        )
        owner.bind(engine_generation=3, activation_id=7)
        # The real runtime window, shown and rendered but never on screen (show_on_screen would place it on a
        # physical display; the conftest display guard refuses that).
        keep_off_screen(runtime.window)
        keep_on_own_screen(runtime.window)
        runtime.window.show()
        qtbot.waitUntil(runtime.window.isVisible, timeout=3000)

        controller = owner.controller
        mailbox = controller.logical_mailbox

        mailbox.publish(
            _logical_frame(
                runtime_generation=901,
                engine_generation=3,
                activation_id=7,
                logical_timestamp=1.0,
                bars=(0.15, 0.55),
            ),
            generation=901,
            activation_id=7,
        )
        assert owner.sync_present() is True
        runtime.window.update()
        qtbot.waitUntil(lambda: bool(route.synced) and route.synced[-1] >= 1, timeout=3000)
        first_revision = route.synced[-1]

        # Same presentation geometry, different authored logical revision.
        # The retained item must still become dirty so updatePaintNode consumes
        # the new bridge snapshot. QQuickWindow.update() alone is not proof.
        mailbox.publish(
            _logical_frame(
                runtime_generation=901,
                engine_generation=3,
                activation_id=7,
                logical_timestamp=2.0,
                bars=(0.85, 0.25),
            ),
            generation=901,
            activation_id=7,
        )
        assert owner.sync_present() is True
        runtime.window.update()

        qtbot.waitUntil(lambda: route.synced[-1] > first_revision, timeout=1500)
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_active_transition_admission_is_transactional_and_rejects_a_newer_image(
    qt_app,
) -> None:
    """R7: a C request reaching publication during A->B is rejected, not snapped.

    The transactional admission owner never cancels/snaps an in-flight transition
    to make room for a newer image; the active destination must finish intact and
    the newer request is rejected before any queue mutation.
    """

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
        def __init__(self, manager: DisplayManager) -> None:
            self.manager = manager
            self.screen_index = 0
            self._current = _presentation_image(4, 3, "a.jpg")
            self.active_request = None
            self.history = []
            self.cancel_reasons = []

        def current_image(self):
            return self._current

        def present_captured_image(self, image) -> None:
            self._current = image

        def start_transition(self, request) -> None:
            assert self.active_request is None
            self.active_request = request
            self.history.append(request)

        def has_running_transition(self) -> bool:
            return self.active_request is not None

        def cancel_transition(self, *, reason: str) -> bool:
            request = self.active_request
            if request is None:
                return False
            self.cancel_reasons.append(str(reason))
            self._current = request.destination_image
            self.active_request = None
            self.manager._on_quick_transition_finalized(
                self,
                SimpleNamespace(
                    destination_image_identity=self._current.identity,
                ),
            )
            return True

        def finalize_active(self) -> None:
            request = self.active_request
            assert request is not None
            self._current = request.destination_image
            self.active_request = None
            self.manager._on_quick_transition_finalized(
                self,
                SimpleNamespace(
                    destination_image_identity=self._current.identity,
                ),
            )

    manager = DisplayManager(
        settings_manager=_Settings(),
        runtime_generation=902,
    )
    unit = _Unit(manager)
    manager.displays = [unit]
    try:
        manager.present_processed_presentation_image(
            0,
            _presentation_image(8, 6, "b.jpg"),
            "b.jpg",
        )
        assert unit.active_request is not None
        first = unit.active_request
        assert first.source_image.source_path == "a.jpg"
        assert first.destination_image.source_path == "b.jpg"

        # Reaching publication while A->B still runs is an invariant failure:
        # the newer C request is rejected loudly, never cancel/snapped in.
        with pytest.raises(RuntimeError, match="active Quick transition"):
            manager.present_processed_presentation_image(
                0,
                _presentation_image(10, 7, "c.jpg"),
                "c.jpg",
            )

        # A->B is untouched: no cancel, no second run admitted.
        assert unit.cancel_reasons == []
        assert len(unit.history) == 1
        assert unit.active_request is first

        # A->B finishes intact and becomes the authoritative image.
        unit.finalize_active()
        assert manager.current_images == {0: "b.jpg"}
        assert manager.has_transition_work_pending() is False

        # Normal async image rotation now reaches DisplayManager already detached;
        # it must reuse the same transition/accounting contract without recapture.
        detached = _presentation_image(6, 4, "detached.jpg")
        manager.present_processed_presentation_image(0, detached, "detached.jpg")
        assert unit.active_request is not None
        assert unit.active_request.destination_image is detached
        unit.finalize_active()
        assert manager.current_images == {0: "detached.jpg"}
        assert manager.has_transition_work_pending() is False
    finally:
        manager.displays = []
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()


def _menu_entries():
    return build_quick_context_menu_entries(
        transition_names=("Crossfade", "Wipe"),
        current_transition="Crossfade",
        random_enabled=False,
        random_selectable=False,
        visualizer_modes=(("spectrum", "Spectrum"), ("bubble", "Bubble")),
        current_visualizer="bubble",
        visualizer_available=True,
        dimming_enabled=False,
        interaction_mode_enabled=True,
        interaction_mode_locked=False,
        edit_mode_active=False,
        layout_actions_available=True,
    )


@pytest.mark.qt
def test_qwindow_right_click_leaves_retained_qml_context_menu_visibly_open(
    qt_app,
    qtbot,
) -> None:
    """Model admission alone is not proof that the operator can see the menu."""

    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=903,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(
            always_on_top=False,
            blank_cursor=False,
        ),
        interaction_mode_enabled=True,
    )
    model = runtime.context_menu_model
    model.replace_entries(_menu_entries())
    model.set_action_handler(lambda _action_id, _payload: True)
    try:
        keep_off_screen(runtime.window)
        keep_on_own_screen(runtime.window)
        runtime.window.show()
        qtbot.waitUntil(runtime.window.isVisible, timeout=3000)

        root = runtime.scene_controller.scene_root
        menu = root.findChild(QQuickItem, "retainedContextMenu")
        surface = root.findChild(QQuickItem, "retainedContextMenuSurface")
        assert menu is not None
        assert surface is not None

        # Drive the right-click through the QQuickWindow delivery agent
        # (QCoreApplication.sendEvent) rather than QTest.mouseClick's OS input
        # queue: this is the SAME real delivery path that flips menuVisible and
        # then re-delivers the opening press to the retained dismiss scrim - the
        # path that reproduced the self-dismiss - and it is deterministic and
        # hang-free, whereas the OS-queue synthetic click is unreliable headless.
        local = QPointF(120.0, 120.0)
        global_pos = QPointF(runtime.window.mapToGlobal(local.toPoint()))
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            local,
            global_pos,
            Qt.MouseButton.RightButton,
            Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier,
        )
        release = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            local,
            global_pos,
            Qt.MouseButton.RightButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QCoreApplication.sendEvent(runtime.window, press)
        QCoreApplication.sendEvent(runtime.window, release)
        qtbot.waitUntil(lambda: model.menuVisible, timeout=1000)

        # Give the retained QML delivery/dismiss-scrim arming a full stable turn;
        # the opening event must NOT have self-dismissed the menu.
        qtbot.wait(60)

        assert model.menuVisible is True
        assert menu.isVisible() is True
        assert surface.isVisible() is True
        assert model.anchorX == pytest.approx(120.0)
        assert model.anchorY == pytest.approx(120.0)
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def test_controller_owned_logical_state_installs_tick_spike_diagnostics(
    monkeypatch,
) -> None:
    """Every field read by the neutral tick diagnostic must exist before tick 1."""

    controller = VisualizerRuntimeController(
        runtime_generation=904,
        bar_count=2,
        initial_mode="spectrum",
        engine_factory=lambda _count: object(),
    )
    state = controller.logical_tick_state
    install_default_logical_tick_state(state, bar_count=2)

    # The 413ee365 runtime run raised AttributeError for the first of these.
    assert state._last_tick_spike_log_ts == 0.0
    assert float(state._dt_spike_log_cooldown) > 0.0

    warnings = []
    monkeypatch.setattr(__import__("core.authored_clock").authored_clock, "authored_clock_source", lambda: 100.0)
    monkeypatch.setattr(
        tick_helpers.logger,
        "warning",
        lambda *args, **kwargs: warnings.append((args, kwargs)),
    )

    state._log_tick_spike(
        0.050,
        {
            "running": False,
            "name": None,
            "elapsed": None,
            "idle_age": None,
        },
    )

    assert state._last_tick_spike_log_ts == 100.0
    assert len(warnings) == 1


@pytest.mark.qt
def test_a_runs_course_begins_with_the_first_frame_its_scene_drew(qt_app, monkeypatch) -> None:
    """The scene tells the runtime that a waiting run was drawn; the run it hands back has begun there, and the scene
    takes it although it is the run it has. Where nothing is drawn the run keeps to the clock from its start."""
    from rendering.quick.render.background_item import BackgroundRenderItem
    from rendering.quick.transitions.state import TransitionRequest

    tells = {"value": True}
    monkeypatch.setattr(BackgroundRenderItem, "tells_first_frame", property(lambda _self: tells["value"]))
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0, runtime_generation=905, screen=qt_app.primaryScreen(), scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    try:
        pictures = [_presentation_image(4, 3, name) for name in ("a.jpg", "b.jpg", "c.jpg")]
        scene, item = runtime.scene_controller, runtime.scene_controller.background_item
        item._native_layer_wanted = False                             # the test itself says what was drawn
        runtime.set_presentation_image(pictures[0])

        def request(source, destination):
            return TransitionRequest(905, "crossfade", "Crossfade", False, 60_000, None, {}, source, destination)

        run = runtime.start_transition(request(pictures[0], pictures[1]))
        assert run.waiting and item._transition_run is run
        first_frame = run.start_ns + 80_000_000
        item.transition_first_frame.emit(run, first_frame)
        begun = item._transition_run
        assert begun is runtime.transition_controller.active_run
        assert not begun.waiting and begun.run_id == run.run_id
        assert begun.sample(first_frame).linear_progress == run.sample(first_frame).linear_progress > 0.0
        assert begun.end_ns > run.end_ns                              # and it lasts its whole time from there
        assert scene.set_transition_run(run) is False                 # the run that waited is over
        item.transition_first_frame.emit(run, first_frame + 1)        # and a second telling changes nothing
        assert item._transition_run is begun

        runtime.cancel_transition(reason="test")
        tells["value"] = False
        assert not runtime.start_transition(request(pictures[1], pictures[2])).waiting
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()
