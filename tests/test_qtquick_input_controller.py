"""Phase B gates for shared runtime input policy and Quick event ownership."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent

from PySide6.QtTest import QTest
from rendering.quick.ctrl_coordinator import SharedCtrlCoordinator
from rendering.quick.input_controller import QuickInputController
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.window import QuickDisplayWindow
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.runtime_input import (
    RuntimeInputOwner,
    clear_runtime_pointer_input_suppression,
    suppress_runtime_pointer_input,
)
from tests.test_cursor_shapes_over_controls import display  # noqa: F401  (fixture)


ROOT = Path(__file__).resolve().parents[1]


def _key_press(key: Qt.Key, text: str = "") -> QKeyEvent:
    return QKeyEvent(
        QEvent.Type.KeyPress,
        key,
        Qt.KeyboardModifier.NoModifier,
        text,
    )


def _key_release(key: Qt.Key) -> QKeyEvent:
    return QKeyEvent(
        QEvent.Type.KeyRelease,
        key,
        Qt.KeyboardModifier.NoModifier,
    )


def test_edit_only_undo_and_lock_hotkeys_leave_plain_z_alone_and_ignore_repeats() -> None:
    edit_active = [False]
    controller = QuickInputController(
        screen_index=0, runtime_generation=1,
        custom_layout_active_provider=lambda: edit_active[0],
    )
    routed: list[str] = []
    controller.custom_layout_undo_requested.connect(lambda: routed.append("undo"))
    controller.custom_layout_lock_requested.connect(lambda: routed.append("lock"))
    controller.widgets_toggle_requested.connect(lambda: routed.append("widgets"))

    def press(key: Qt.Key, modifiers=Qt.KeyboardModifier.NoModifier,
              text: str = "", repeat: bool = False):
        return controller.handle_key_press(QKeyEvent(
            QEvent.Type.KeyPress, key, modifiers, text, repeat, 1,
        ))

    try:
        assert press(Qt.Key.Key_Z, text="z")
        assert press(Qt.Key.Key_Z, text="z", repeat=True)
        assert routed == ["widgets"]
        press(Qt.Key.Key_L, text="l")
        assert routed == ["widgets"]
        edit_active[0] = True
        assert press(Qt.Key.Key_Z, text="z")                        # Edit never hides what it edits
        assert press(Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier, "z")
        assert press(Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier, "z", True)
        assert press(Qt.Key.Key_L, text="l")
        assert press(Qt.Key.Key_L, text="l", repeat=True)
        assert routed == ["widgets", "undo", "lock"]
        # Ctrl+L must not steal an unrelated shortcut or toggle child chrome.
        press(Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier, "l")
        assert routed == ["widgets", "undo", "lock"]
    finally:
        controller.deleteLater()


def test_v_requests_the_expanded_visualizer_toggle_once_and_leaves_other_hotkeys_alone() -> None:
    edit_active = [False]
    controller = QuickInputController(
        screen_index=0, runtime_generation=1,
        custom_layout_active_provider=lambda: edit_active[0],
    )
    routed: list[str] = []
    for name in ("visualizer_expand_toggle_requested", "next_image_requested", "widgets_toggle_requested",
                 "exit_requested", "custom_layout_cancel_requested"):
        getattr(controller, name).connect(lambda name=name: routed.append(name))

    def press(key: Qt.Key, text: str = "", repeat: bool = False) -> bool:
        return controller.handle_key_press(QKeyEvent(
            QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text, repeat, 1,
        ))

    try:
        # Outside interaction mode an unbound letter exits the saver; V is bound and never does.
        assert press(Qt.Key.Key_V, "v") is True
        assert routed == ["visualizer_expand_toggle_requested"]
        assert press(Qt.Key.Key_V, "v", repeat=True) is True        # key repeat never re-toggles
        assert press(Qt.Key.Key_V, "v") is True                     # a second press is a second toggle
        assert routed == ["visualizer_expand_toggle_requested"] * 2
        # Z keeps its own route; X and C are letters like any other (operator, 29 Dec).
        routed.clear()
        press(Qt.Key.Key_Z, "z")
        assert routed == ["widgets_toggle_requested"]
        press(Qt.Key.Key_X, "x")
        press(Qt.Key.Key_C, "c")
        assert routed == ["widgets_toggle_requested", "exit_requested", "exit_requested"]
        # Negative control: an unbound letter still exits (V's consumption is its own binding, not a blanket one).
        routed.clear()
        press(Qt.Key.Key_B, "b")
        assert routed == ["exit_requested"]

        # Under the context menu V is consumed and requests nothing; once the menu closes it works again.
        other = QuickInputController(screen_index=1, runtime_generation=1)
        other_routed: list[str] = []
        other.visualizer_expand_toggle_requested.connect(lambda: other_routed.append("toggle"))
        other.exit_requested.connect(lambda: other_routed.append("exit"))
        try:
            other.set_context_menu_active(True)
            assert other.handle_key_press(_key_press(Qt.Key.Key_V, "v")) is True
            assert other_routed == []
            other.set_context_menu_active(False)
            assert other.handle_key_press(_key_press(Qt.Key.Key_V, "v")) is True
            assert other_routed == ["toggle"]
            # Closed input (a retiring generation) consumes V and emits nothing.
            other_routed.clear()
            other.close_input()
            assert other.handle_key_press(_key_press(Qt.Key.Key_V, "v")) is True
            assert other_routed == []
        finally:
            other.deleteLater()
    finally:
        controller.deleteLater()


def test_p_asks_for_the_pause_toggle_and_nothing_under_the_menu_or_in_edit() -> None:
    edit_active = [False]
    controller = QuickInputController(
        screen_index=0, runtime_generation=1, custom_layout_active_provider=lambda: edit_active[0],
    )
    routed: list[str] = []
    for name in ("pause_toggle_requested", "exit_requested", "play_pause_requested"):
        getattr(controller, name).connect(lambda name=name: routed.append(name))
    try:
        assert controller.handle_key_press(_key_press(Qt.Key.Key_P, "p")) is True
        assert routed == ["pause_toggle_requested"]                    # never the exit an unbound letter is
        controller.set_context_menu_active(True)
        assert controller.handle_key_press(_key_press(Qt.Key.Key_P, "p")) is True
        controller.set_context_menu_active(False)
        edit_active[0] = True
        assert controller.handle_key_press(_key_press(Qt.Key.Key_P, "p")) is True
        assert routed == ["pause_toggle_requested"]
    finally:
        controller.deleteLater()


def test_v_is_refused_in_edit_without_touching_edits_own_keys() -> None:
    controller = QuickInputController(
        screen_index=0, runtime_generation=1, custom_layout_active_provider=lambda: True,
    )
    routed: list[str] = []
    for name in ("visualizer_expand_toggle_requested", "exit_requested", "custom_layout_cancel_requested",
                 "custom_layout_lock_requested"):
        getattr(controller, name).connect(lambda name=name: routed.append(name))
    try:
        assert controller.handle_key_press(_key_press(Qt.Key.Key_V, "v")) is True
        assert routed == []
        # Negative control: Edit's own keys still reach Edit.
        controller.handle_key_press(_key_press(Qt.Key.Key_L, "l"))
        controller.handle_key_press(_key_press(Qt.Key.Key_Escape))
        assert routed == ["custom_layout_lock_requested", "custom_layout_cancel_requested"]
    finally:
        controller.deleteLater()


def test_double_right_click_requests_existing_custom_edit_owner_not_next_image() -> None:
    controller = QuickInputController(screen_index=0, runtime_generation=2)
    routed: list[str] = []
    controller.custom_layout_edit_requested.connect(lambda: routed.append("edit"))
    controller.next_image_requested.connect(lambda: routed.append("next"))
    clear_runtime_pointer_input_suppression()  # isolate this shortcut from a previous test's replacement guard
    controller.set_context_menu_active(True)
    event = QMouseEvent(
        QEvent.Type.MouseButtonDblClick,
        QPointF(40.0, 50.0),
        QPointF(40.0, 50.0),
        Qt.MouseButton.RightButton,
        Qt.MouseButton.RightButton,
        Qt.KeyboardModifier.NoModifier,
    )
    try:
        assert controller.handle_mouse_double_click(event) is True
        assert routed == ["edit"]
    finally:
        controller.deleteLater()

def test_quick_input_uses_the_single_neutral_policy_owner():
    assert issubclass(QuickInputController, RuntimeInputOwner)

    neutral_source = (ROOT / "rendering" / "runtime_input.py").read_text(
        encoding="utf-8"
    )
    quick_source = (
        ROOT / "rendering" / "quick" / "input_controller.py"
    ).read_text(encoding="utf-8")
    window_source = (ROOT / "rendering" / "quick" / "window.py").read_text(
        encoding="utf-8"
    )
    runtime_source = (ROOT / "rendering" / "quick" / "runtime.py").read_text(
        encoding="utf-8"
    )

    assert "def handle_key_press(" in neutral_source
    assert "def handle_mouse_move(" in neutral_source
    assert "RuntimeInputOwner" in quick_source
    assert "bind_input_controller" in window_source
    compact_runtime_source = "".join(runtime_source.split())
    assert (
        "self._input.input_state_changed.connect(self._scene.apply_input_state)"
        in compact_runtime_source
    )
    for event_method in (
        "keyPressEvent",
        "keyReleaseEvent",
        "mousePressEvent",
        "mouseMoveEvent",
        "mouseReleaseEvent",
        "mouseDoubleClickEvent",
    ):
        assert f"super().{event_method}(event)" in window_source

    # Double-right Edit is a display-level shortcut. It must be admitted before
    # retained QML family double-click semantics so the first right-click menu
    # cannot steal the second click or turn it into an unrelated widget action.
    double_click_body = window_source.split("def mouseDoubleClickEvent", 1)[1].split(
        "def _runtime_discrete_pointer_event_is_suppressed", 1
    )[0]
    assert double_click_body.index("Qt.MouseButton.RightButton") < double_click_body.index(
        "_semantic_double_click_hit_test"
    )
    assert "custom_layout_edit_requested = Signal()" in runtime_source
    assert "self._input.custom_layout_edit_requested.connect(" in runtime_source
    for signal_name in (
        "exit_requested",
        "next_requested",
        "widgets_toggle_requested",
        "play_pause_requested",
        "home_play_pause_requested",
        "previous_track_requested",
        "next_track_requested",
        "slider_volume_up_requested",
        "slider_volume_down_requested",
        "global_volume_up_requested",
        "global_volume_down_requested",
        "global_mute_toggle_requested",
        "context_menu_requested",
        "layout_slot_load_requested",
        "layout_slot_save_requested",
        "pause_toggle_requested",
        "visualizer_expand_toggle_requested",
        "view_orbit_requested",
        "view_orbit_finished",
    ):
        assert f"{signal_name} = Signal(" in runtime_source
        input_signal_name = {
            "next_requested": "next_image_requested",
        }.get(signal_name, signal_name)
        assert (
            f"self._input.{input_signal_name}.connect(self.{signal_name}.emit)"
            in compact_runtime_source
        )
    for forbidden in (
        "QtWidgets",
        "QWidget",
        "DisplayWidget",
        "WidgetManager",
        "SettingsManager",
    ):
        assert forbidden not in quick_source
        assert forbidden not in window_source
    assert not (ROOT / "rendering" / "input_handler.py").exists()


def test_every_retained_double_click_owner_declares_fallback_admission() -> None:
    qml_root = ROOT / "rendering" / "quick" / "qml"
    expected = {
        "AbandonmentIssuesPresentation.qml": (
            "semanticDoubleClickEnabled: abandonmentModel.interactionEnabled",
            "enabled: abandonmentRoot.abandonmentModel.interactionEnabled",
        ),
        "AchievementPulsePresentation.qml": (
            "semanticDoubleClickEnabled: achievementModel.interactionEnabled",
            "enabled: achievementRoot.achievementModel.interactionEnabled",
        ),
        "ClockPresentation.qml": ("semanticDoubleClickEnabled: true",),
        "FriendPulsePresentation.qml": (
            "semanticDoubleClickEnabled: friendPulseModel.interactionEnabled",
            "enabled: friendRoot.friendPulseModel.interactionEnabled",
        ),
        "GmailPresentation.qml": (
            "semanticDoubleClickEnabled: gmailModel.interactionEnabled",
            "enabled: gmailRoot.gmailModel.interactionEnabled",
        ),
        "MediaPresentation.qml": ("semanticDoubleClickEnabled: true",),
        "WeatherPresentation.qml": (
            'semanticDoubleClickEnabled: weatherModel.viewState !== "missing"',
            'enabled: weatherRoot.weatherModel.viewState !== "missing"',
        ),
    }
    actual = {
        path.name
        for path in qml_root.glob("*.qml")
        if "onDoubleTapped" in path.read_text(encoding="utf-8")
    }
    assert actual == set(expected)
    for filename, markers in expected.items():
        source = (qml_root / filename).read_text(encoding="utf-8")
        assert all(marker in source for marker in markers)
    assert "property bool semanticDoubleClickEnabled: false" in (
        qml_root / "OverlayWidget.qml"
    ).read_text(encoding="utf-8")


def test_runtime_input_state_reaches_retained_presenters_without_recreation(
    qt_app,
) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=37,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    try:
        host = runtime.scene_controller.ordinary_widget_host
        widget = host.create_widget(
            geometry=OverlayWidgetGeometry(5.0, 6.0, 120.0, 70.0),
        )
        item = widget.item
        received = []
        host.set_widget_input_state_handler(widget, received.append)

        assert len(received) == 1
        assert received[-1].screen_index == 0
        assert received[-1].runtime_generation == 37
        assert received[-1].ctrl_held is False

        runtime.input_controller.set_ctrl_held(True)

        assert widget.item is item
        assert received[-1].screen_index == 0
        assert received[-1].runtime_generation == 37
        assert received[-1].ctrl_held is True
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def test_quick_window_forwards_hotkeys_to_generation_zero_owner(qt_app):
    screen = qt_app.primaryScreen()
    assert screen is not None
    controller = QuickInputController(
        screen_index=0,
        runtime_generation=0,
    )
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=0,
        screen=screen,
        policy=QuickWindowPolicy(
            accepts_focus=False,
            blank_cursor=False,
        ),
    )
    window.bind_input_controller(controller)

    routed: list[str] = []
    controller.widgets_toggle_requested.connect(lambda: routed.append("widgets"))
    controller.visualizer_expand_toggle_requested.connect(lambda: routed.append("expand"))
    controller.pause_toggle_requested.connect(lambda: routed.append("pause"))
    controller.exit_requested.connect(lambda: routed.append("exit"))

    for key, text in (
        (Qt.Key.Key_Z, "z"),
        (Qt.Key.Key_V, "v"),
        (Qt.Key.Key_P, "p"),
    ):
        event = _key_press(key, text)
        QCoreApplication.sendEvent(window, event)
        assert event.isAccepted() is True

    assert routed == ["widgets", "expand", "pause"]
    assert controller.input_state.runtime_generation == 0
    assert window.describe_window_state()["input_controller_bound"] is True

    control_press = _key_press(Qt.Key.Key_Control)
    QCoreApplication.sendEvent(window, control_press)
    assert controller.input_state.ctrl_held is True
    QCoreApplication.sendEvent(window, _key_press(Qt.Key.Key_A, "a"))
    assert routed == ["widgets", "expand", "pause"]

    QCoreApplication.sendEvent(window, _key_release(Qt.Key.Key_Control))
    assert controller.input_state.ctrl_held is False
    QCoreApplication.sendEvent(window, _key_press(Qt.Key.Key_A, "a"))
    assert routed[-1] == "exit"
    assert controller.input_state.exiting is True

    window.deleteLater()
    controller.deleteLater()


def test_closed_quick_input_consumes_stale_events_without_emitting():
    controller = QuickInputController(
        screen_index=2,
        runtime_generation=0,
    )
    routed: list[str] = []
    controller.widgets_toggle_requested.connect(lambda: routed.append("widgets"))

    assert controller.close_input() is True
    assert controller.input_state.admission_open is False
    assert controller.handle_key_press(_key_press(Qt.Key.Key_Z, "z")) is True
    assert routed == []
    assert controller.close_input() is False


def test_replacement_pointer_guard_suppresses_quick_double_click_route():
    controller = QuickInputController(
        screen_index=2,
        runtime_generation=1,
    )
    routed: list[str] = []
    controller.next_image_requested.connect(lambda: routed.append("next"))
    controller.custom_layout_edit_requested.connect(lambda: routed.append("edit"))

    try:
        suppress_runtime_pointer_input(500, reason="test_replacement")
        # Replacement-guarded events are consumed before the Quick layer is even
        # allowed to inspect presentation-specific mouse fields. This opaque object
        # deliberately proves neither Next nor the double-right Edit shortcut leaks.
        assert controller.handle_mouse_double_click(object()) is True
        assert routed == []
    finally:
        clear_runtime_pointer_input_suppression()


def test_ctrl_state_is_not_stuck_when_global_clears_after_focus_moves():
    # G8 focus invariant: when focus has moved to another display and the shared
    # coordinator clears Ctrl (the physical release lands on the other display),
    # this display must follow the authoritative global clear, never staying
    # stuck on a stale local Ctrl-held that it never received a release for.
    coord = SharedCtrlCoordinator()
    key_a = (0, 0)
    display_a = QuickInputController(
        screen_index=0,
        runtime_generation=0,
        ctrl_state_publisher=coord.publisher_for(key_a),
    )
    coord.subscribe(key_a, display_a.set_shared_ctrl_held)

    assert display_a.handle_key_press(_key_press(Qt.Key.Key_Control)) is True
    assert coord.is_held() is True
    assert display_a.is_ctrl_mode_active() is True

    # Focus moved to display B; the physical release landed there and the shared
    # coordinator broadcasts the authoritative global clear to this display,
    # which never received its own key release.
    display_a.set_shared_ctrl_held(False)

    assert display_a.is_ctrl_mode_active() is False
    assert display_a.input_state.ctrl_held is False


def test_quick_input_uses_injected_cross_display_ctrl_state():
    # Event-driven cross-display Ctrl: each display publishes only its own
    # contribution and the coordinator broadcasts the authoritative global OR to
    # every subscribed display, so a peer that never saw the key press still
    # observes Ctrl-held and does not exit on an ordinary key.
    coord = SharedCtrlCoordinator()
    key_owner = (0, 0)
    key_peer = (0, 1)
    owner = QuickInputController(
        screen_index=0,
        runtime_generation=0,
        ctrl_state_publisher=coord.publisher_for(key_owner),
    )
    peer = QuickInputController(
        screen_index=1,
        runtime_generation=0,
        ctrl_state_publisher=coord.publisher_for(key_peer),
    )
    coord.subscribe(key_owner, owner.set_shared_ctrl_held)
    coord.subscribe(key_peer, peer.set_shared_ctrl_held)
    peer_exits: list[bool] = []
    peer.exit_requested.connect(lambda: peer_exits.append(True))

    assert owner.handle_key_press(_key_press(Qt.Key.Key_Control)) is True
    assert coord.is_held() is True
    assert peer.handle_key_press(_key_press(Qt.Key.Key_A, "a")) is False
    assert peer.input_state.ctrl_held is True
    assert peer_exits == []

    assert owner.handle_key_release(_key_release(Qt.Key.Key_Control)) is True
    assert coord.is_held() is False
    assert peer.handle_key_press(_key_press(Qt.Key.Key_A, "a")) is True
    assert peer_exits == [True]


@pytest.mark.qt
def test_r_asks_the_display_once_to_put_the_view_back(display) -> None:  # noqa: F811
    """While a 3D Visualizer is shown; another picture has no view to put back."""
    asked = []
    display.runtime.view_camera_reset_requested.connect(lambda: asked.append(1))
    QTest.keyClick(display.window, Qt.Key.Key_R)
    assert asked == []
    display.runtime.input_controller.set_view_orbit_enabled(True)
    QTest.keyClick(display.window, Qt.Key.Key_R)
    assert asked == [1]
