"""The pointer's shape over what it can use, on a real display's own scene: a live control's pointing hand, Edit's links
and resize edges, and the Halo back on leaving (R-304). Shown and exposed, never on screen; the real pointer stays put."""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtTest import QTest

from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.window import QuickWindowPolicy

pytestmark = pytest.mark.qt
Shape = Qt.CursorShape
EDITED_CARD = (300, 300)                                        # on the edited card, beside every control of it
HALO = Shape.BitmapCursor                                       # the Halo is the only drawn cursor; the others are stock


def _find(item, name):
    pending = [item]
    while pending:
        found = pending.pop()
        if found.objectName() == name:
            return found
        pending += found.childItems()
    raise AssertionError(f"no {name}")


@pytest.fixture
def display(qt_app, qtbot):
    from tests._invisible_windows import keep_off_screen, keep_on_own_screen

    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(screen_index=0, runtime_generation=904, screen=qt_app.primaryScreen(),
                                  scene_factory=factory,
                                  window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=True))
    window, scene = runtime.window, runtime.scene_controller

    def at(x, y):
        """The pointer moves there; the shape the window then has."""
        QTest.mouseMove(window, QPoint(int(x), int(y)))
        return window.cursor().shape()

    def over(name, dx=0):
        item = _find(window.contentItem(), name)
        centre = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        return at(centre.x() + dx, centre.y())

    try:
        runtime.input_controller.set_interaction_mode_enabled(True)
        scene.apply_input_state(runtime.input_controller.input_state)
        runtime.auxiliary_controller.resume()
        window.resize(800, 600)
        keep_off_screen(window)
        keep_on_own_screen(window)
        window.show()
        qtbot.waitUntil(window.isExposed, timeout=5000)
        yield SimpleNamespace(runtime=runtime, window=window, scene=scene, root=scene.scene_root, at=at, over=over,
                              empty=(window.width() * 0.8, window.height() * 0.8))
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.fixture
def live(display, qtbot):
    """The corner glyphs, revealed by the pointer's arrival as in a run."""
    from rendering.quick.overlay_controls import CONTROL_TIPS, controls_for_role, resolve_overlay_controls_look

    display.scene.set_overlay_controls(controls_for_role(display.window.policy.role), CONTROL_TIPS,
                                       resolve_overlay_controls_look())
    corner = _find(display.root, "overlayControls")
    display.at(display.window.width() - 3, 3)
    qtbot.waitUntil(lambda: corner.property("presence") > 0.5, timeout=5000)
    return display


@pytest.fixture
def edit(display, qtbot):
    from rendering.custom_layout_session import CustomLayoutKey, CustomLayoutSession, CustomLayoutSessionItem

    rect = QRect(100, 100, 400, 300)
    session = CustomLayoutSession()
    session.add_item(CustomLayoutSessionItem(
        source_key=CustomLayoutKey("clock", "display:a", "default"), model_identity="clock",
        baseline_global_rect=rect, current_global_rect=rect, baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True, geometry_kind="planar", resize_capable=True))
    display.scene.bind_custom_layout_session(session, display_identity="display:a", display_origin=QPoint(0, 0))
    display.at(*EDITED_CARD)                                    # the card's own controls fade in under the pointer
    close = _find(display.root, "customLayoutClose-clock")
    qtbot.waitUntil(close.isEnabled, timeout=5000)
    return display


def _rest(display):
    """The pointer stays still until the Halo has faded and nothing is drawn."""
    cursor = display.runtime.cursor_controller
    cursor._last_motion_ns = 1
    while cursor.describe()["motion_visible"]:
        cursor._on_timer()
    assert display.window.cursor().shape() == Shape.BlankCursor


def test_a_live_control_shows_its_hand_and_the_halo_returns(live):
    assert live.at(*live.empty) == HALO
    assert live.over("overlayControl_pause") == Shape.PointingHandCursor
    assert live.at(*live.empty) == HALO


def test_edit_shows_the_hand_the_resize_arrows_and_the_move_hand(edit):
    empty = edit.at(*edit.empty)
    assert edit.over("customLayoutClose-clock") == Shape.PointingHandCursor
    assert edit.over("customLayoutResize-clock-top_left") == Shape.SizeFDiagCursor
    assert edit.over("customLayoutResize-clock-top_right") == Shape.SizeBDiagCursor
    assert edit.at(*EDITED_CARD) == Shape.OpenHandCursor
    assert edit.at(*edit.empty) == empty
    edit.scene.clear_custom_layout_session()
    assert edit.at(edit.empty[0] + 5, edit.empty[1]) == HALO


def test_the_halo_stays_over_the_paused_shield(display):
    """PAUSED takes every click beneath it; the pointer over it is still the Halo."""
    display.root.setProperty("pausedShielded", True)
    display.root.setProperty("pausedInputAdmitted", True)
    display.root.setProperty("settingsPausedOpacity", 1.0)
    assert _find(display.root, "pausedShield").isVisible()
    assert display.at(*display.empty) == HALO


def test_a_live_control_has_its_hand_again_after_the_pointer_rested_on_it(live):
    """The pointer at rest hides over a control too; the next motion on that control shows the control's shape."""
    assert live.over("overlayControl_pause") == Shape.PointingHandCursor
    _rest(live)
    assert live.over("overlayControl_pause", dx=1) == Shape.PointingHandCursor
    _rest(live)
    assert live.at(*live.empty) == HALO


def test_a_resize_edge_has_its_arrow_again_after_the_pointer_rested_on_it(edit):
    assert edit.over("customLayoutResize-clock-top_left") == Shape.SizeFDiagCursor
    _rest(edit)
    assert edit.over("customLayoutResize-clock-top_left", dx=1) == Shape.SizeFDiagCursor


@pytest.mark.parametrize("retired", ["auxiliary", "cursor"])
def test_a_display_retired_under_a_resting_pointer_ends_on_the_arrow(live, retired):
    """Letting go of the hidden cursor must not give the control its hand back on a retiring window (R-183)."""
    assert live.over("overlayControl_pause") == Shape.PointingHandCursor
    _rest(live)
    live.runtime.auxiliary_controller.close()
    if retired == "cursor":
        live.runtime.cursor_controller.close()
    assert live.window.cursor().shape() == Shape.ArrowCursor
