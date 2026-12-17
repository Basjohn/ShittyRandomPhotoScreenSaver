"""Permanent Qt Quick dimming/pixel-shift/native-cursor ownership gates."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtQuick import QQuickItem

from rendering.quick.auxiliary import QuickAuxiliaryController, QuickAuxiliaryState
from rendering.quick.ctrl_coordinator import SharedCtrlCoordinator
from rendering.quick.cursor_controller import QuickCursorController
from rendering.quick.input_controller import QuickInputController
from rendering.quick.scene_controller import QuickSceneController, QuickSceneFactory
from rendering.quick.state import QuickInputState, QuickWindowPolicy
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.quick.window import QuickDisplayWindow


def test_auxiliary_controller_owns_bounded_state_and_visible_cadence(monkeypatch, qt_app) -> None:
    controller = QuickAuxiliaryController(screen_index=2, runtime_generation=17)
    published = []
    controller.state_changed.connect(published.append)

    assert controller.set_dimming(True, 1.4) is True
    assert controller.state.dimming_enabled is True
    assert controller.state.dimming_opacity == pytest.approx(1.0)
    assert controller.configure_pixel_shift(True, 9) is True
    assert controller.state.shifts_per_minute == 5
    assert controller.describe()["pixel_shift_timer_active"] is False

    assert controller.resume() is True
    assert controller.describe()["pixel_shift_timer_active"] is True
    monkeypatch.setattr(controller, "_next_pixel_shift", lambda _x, _y: (2, -1))
    controller.set_pixel_shift_defer_check(lambda: True)
    controller._advance_pixel_shift()
    assert (controller.state.pixel_shift_x, controller.state.pixel_shift_y) == (0, 0)
    controller.set_pixel_shift_defer_check(lambda: False)
    controller._advance_pixel_shift()
    assert (controller.state.pixel_shift_x, controller.state.pixel_shift_y) == (2, -1)
    assert published[-1] is controller.state

    assert controller.pause() is True
    assert controller.describe()["pixel_shift_timer_active"] is False
    assert controller._pixel_shift_defer_check is not None
    assert controller.configure_pixel_shift(False, 1) is True
    assert (controller.state.pixel_shift_x, controller.state.pixel_shift_y) == (0, 0)
    assert controller.close() is True
    assert controller.state.admission_open is False
    assert controller._pixel_shift_defer_check is None
    assert controller.set_dimming(True, 0.5) is False


def test_pixel_shift_walk_stays_bounded_and_turns_inward_at_the_edge() -> None:
    x = 0
    y = 0
    for _ in range(200):
        x, y = QuickAuxiliaryController._next_pixel_shift(x, y)
        assert abs(x) <= QuickAuxiliaryController.MAX_PIXEL_SHIFT
        assert abs(y) <= QuickAuxiliaryController.MAX_PIXEL_SHIFT

    edge_x, edge_y = QuickAuxiliaryController._next_pixel_shift(4, 4)
    assert abs(edge_x) <= 4
    assert abs(edge_y) <= 4
    assert abs(edge_x) < 4 or abs(edge_y) < 4


def test_halo_follows_cross_display_ctrl_clear_after_focus_moves(qt_app) -> None:
    coord = SharedCtrlCoordinator()
    key_a = (7, 0)
    display_a = QuickInputController(
        screen_index=0,
        runtime_generation=7,
        ctrl_state_publisher=coord.publisher_for(key_a),
    )
    coord.subscribe(key_a, display_a.set_shared_ctrl_held)
    aux_a = QuickAuxiliaryController(screen_index=0, runtime_generation=7)
    aux_a.resume()

    display_a.handle_key_press(
        QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.NoModifier)
    )
    assert display_a.is_ctrl_mode_active() is True
    assert aux_a.apply_input_state(display_a.input_state) is True
    assert aux_a.state.halo_enabled is True
    assert aux_a.state.native_cursor_visible is False

    # Focus moved away; the coordinator broadcasts the authoritative global Ctrl
    # clear and the halo must follow it rather than staying on a stale press.
    display_a.set_shared_ctrl_held(False)
    assert display_a.input_state.ctrl_held is False
    aux_a.apply_input_state(display_a.input_state)
    assert aux_a.state.halo_enabled is False
    aux_a.close()


def test_halo_visibility_is_input_admitted_suppressed_and_shape_bounded(qt_app) -> None:
    controller = QuickAuxiliaryController(screen_index=1, runtime_generation=8)
    controller.resume()
    assert controller.state.halo_enabled is False

    assert controller.apply_input_state(
        QuickInputState(screen_index=1, runtime_generation=9, ctrl_held=True)
    ) is False
    assert controller.apply_input_state(
        QuickInputState(screen_index=1, runtime_generation=8, ctrl_held=True)
    ) is True
    assert controller.state.halo_enabled is True
    assert controller.state.native_cursor_visible is False

    assert controller.set_halo_shape("diamond") is True
    assert controller.state.halo_shape == "diamond"
    assert controller.set_halo_shape("not-a-shape") is True
    assert controller.state.halo_shape == "cursor_light"

    assert controller.set_halo_suppressed(True) is True
    assert controller.state.halo_enabled is False
    assert controller.set_halo_suppressed(False) is True
    assert controller.state.halo_enabled is True

    assert controller.apply_input_state(
        QuickInputState(
            screen_index=1,
            runtime_generation=8,
            ctrl_held=True,
            context_menu_active=True,
        )
    ) is True
    assert controller.state.halo_enabled is False
    assert controller.state.native_cursor_visible is True
    controller.close()


@pytest.mark.qt
def test_scene_projects_matching_auxiliary_state_without_item_recreation(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=44,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    try:
        root = controller.scene_root
        layer = root.findChild(QQuickItem, "pixelShiftLayer")
        dimming = root.findChild(QQuickItem, "backgroundDimming")
        ordinary_host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
        visualizer_loader = root.findChild(QQuickItem, "visualizerPresentationLoader")
        assert layer is not None
        assert dimming is not None
        assert ordinary_host_item is not None
        assert visualizer_loader is not None
        # R-64: Halo is native QCursor presentation; it must not return to the scene.
        assert root.findChild(QQuickItem, "cursorHalo") is None
        assert ordinary_host_item.parentItem() is layer
        assert visualizer_loader.parentItem() is layer

        retained = controller.ordinary_widget_host.create_widget(
            geometry=OverlayWidgetGeometry(10.0, 12.0, 100.0, 60.0)
        )
        retained_item = retained.item

        assert controller.apply_auxiliary_state(
            QuickAuxiliaryState(
                screen_index=0,
                runtime_generation=45,
                dimming_enabled=True,
                dimming_opacity=0.8,
                pixel_shift_enabled=True,
                pixel_shift_x=4,
                pixel_shift_y=4,
            )
        ) is False
        assert root.property("dimmingEnabled") is False

        assert controller.apply_auxiliary_state(
            QuickAuxiliaryState(
                screen_index=0,
                runtime_generation=44,
                dimming_enabled=True,
                dimming_opacity=0.35,
                pixel_shift_enabled=True,
                pixel_shift_x=3,
                pixel_shift_y=-2,
                halo_enabled=True,
                halo_shape="circle",
            )
        ) is True
        qt_app.processEvents()

        assert retained.item is retained_item
        assert root.property("dimmingEnabled") is True
        assert root.property("dimmingOpacity") == pytest.approx(0.35)
        # The shift moves the cards by whole device pixels (1C.4), within half a device pixel of the logical step.
        dpr = float(window.effectiveDevicePixelRatio())
        shift = (root.property("pixelShiftX"), root.property("pixelShiftY"))
        for value, logical in zip(shift, (3.0, -2.0)):
            assert value * dpr == pytest.approx(round(value * dpr))
            assert abs(value - logical) * dpr <= 0.5 + 1e-9
        assert dimming.property("opacity") == pytest.approx(0.35)
        mapped_origin = layer.mapToScene(QPointF(0.0, 0.0))
        assert mapped_origin.x() == pytest.approx(shift[0])
        assert mapped_origin.y() == pytest.approx(shift[1])

        assert controller.apply_auxiliary_state(
            QuickAuxiliaryState(screen_index=0, runtime_generation=44, admission_open=False)
        ) is True
        qt_app.processEvents()
        assert root.property("dimmingEnabled") is False
        assert root.property("pixelShiftX") == pytest.approx(0.0)
        assert root.property("pixelShiftY") == pytest.approx(0.0)
    finally:
        controller.quiesce_for_retirement()
        window.deleteLater()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_edit_suspends_pixel_shift_so_its_frame_sits_on_the_card(qt_app) -> None:
    """1C.4: the Edit overlay lies outside ``pixelShiftLayer``; with pixel shift active its Visualizer frame sat up to
    the shift away from the card it frames. Edit (its chrome) suspends the shift on its display: the cards return to
    their unshifted place (the place Edit edits, snaps and saves, and where Settings' Arrange shows them), shift steps
    during Edit do not move them, and the latest shift returns when Edit ends. Negative control (checked 12 Nov on the
    pre-change scene): the cards' layer stayed shifted by (3.33, -2) under Edit's frames at 150 %."""
    from rendering.custom_layout_session import CustomLayoutKey, CustomLayoutSession, CustomLayoutSessionItem
    from tests._visualizer_presentation import resolve_presentation
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from widgets.spotify_visualizer.render_bridge import VisualizerSnapshotBridge
    from PySide6.QtCore import QPoint, QRect

    window = QuickDisplayWindow(screen_index=0, runtime_generation=46, screen=qt_app.primaryScreen(),
                                policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)

    def shift_state(x: int, y: int) -> QuickAuxiliaryState:
        return QuickAuxiliaryState(screen_index=0, runtime_generation=46, pixel_shift_enabled=True,
                                   pixel_shift_x=x, pixel_shift_y=y)

    def find(item, name):
        if item.objectName() == name:
            return item
        for child in item.childItems():
            found = find(child, name)
            if found is not None:
                return found
        return None

    try:
        root = controller.scene_root
        layer = root.findChild(QQuickItem, "pixelShiftLayer")
        presentation = resolve_presentation(policy=get_visualizer_presentation_policy("spectrum"),
                                            display_size=(1920.0, 1080.0), outer_origin=(207.0, 310.0))
        bridge = VisualizerSnapshotBridge()
        controller.set_visualizer_render_source(bridge, bridge.begin_activation(
            runtime_generation=46, engine_generation=5, activation_id=7, mode_id="spectrum"))
        controller.apply_visualizer_presentation(presentation)
        assert controller.apply_auxiliary_state(shift_state(3, -2)) is True
        shifted = (root.property("pixelShiftX"), root.property("pixelShiftY"))
        assert shifted != (0.0, 0.0)

        x, y, width, height = presentation.outer_rect
        session = CustomLayoutSession()
        session.add_item(CustomLayoutSessionItem(
            source_key=CustomLayoutKey("spotify_visualizer", "display:a", "default"),
            model_identity="spotify_visualizer", baseline_global_rect=QRect(int(x), int(y), int(width), int(height)),
            current_global_rect=QRect(int(x), int(y), int(width), int(height)), baseline_size_payload={},
            current_size_payload={}, baseline_enabled=True, current_enabled=True, geometry_kind="planar",
            resize_capable=True))
        controller.bind_custom_layout_session(session, display_identity="display:a", display_origin=QPoint(0, 0))
        qt_app.processEvents()
        frame = find(controller.custom_layout_overlay.item, "customLayoutEditFrame-spotify_visualizer")
        card = controller.scene_root.findChild(QQuickItem, "visualizerPresentationRoot")

        def frame_offset():
            frame_origin = frame.mapToScene(QPointF(0.0, 0.0))
            card_origin = card.mapToScene(QPointF(0.0, 0.0))
            return (card_origin.x() - frame_origin.x(), card_origin.y() - frame_origin.y())

        assert layer.mapToScene(QPointF(0.0, 0.0)) == QPointF(0.0, 0.0)
        assert frame_offset() == pytest.approx((0.0, 0.0), abs=0.5)
        controller.apply_auxiliary_state(shift_state(2, -1))       # a shift step while Edit is open
        qt_app.processEvents()
        assert layer.mapToScene(QPointF(0.0, 0.0)) == QPointF(0.0, 0.0)
        controller.clear_custom_layout_session()
        qt_app.processEvents()
        latest = layer.mapToScene(QPointF(0.0, 0.0))
        assert (latest.x(), latest.y()) != (0.0, 0.0)
        assert (latest.x(), latest.y()) == pytest.approx((root.property("pixelShiftX"), root.property("pixelShiftY")))
        assert abs(latest.x() - 2.0) <= 1.0 and abs(latest.y() + 1.0) <= 1.0
    finally:
        controller.quiesce_for_retirement()
        window.deleteLater()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
@pytest.mark.parametrize("hold_bound", [True, False], ids=["runtime", "negative_control_unbound"])
def test_edit_end_leaves_the_layout_where_edit_showed_it(qt_app, monkeypatch, hold_bound) -> None:
    """Operator, 6 Dec: an Edit Save shifted the whole layout, untouched cards included. Edit suspends the shift
    (1C.4) and its end returned the cards to the walk's latest offset ((-2, 4) in that run, 3 and 6 device pixels at
    150 %). The runtime's auxiliary owner now restarts its walk from the origin and holds it while Edit is open, so
    Edit's end leaves every card where Edit showed it and the next step is one pixel from there. Negative control: with
    the runtime's hold unbound the cards jump back to the old offset at Edit's end."""
    from PySide6.QtCore import QPoint, QRect

    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from rendering.custom_layout_session import CustomLayoutKey, CustomLayoutSession, CustomLayoutSessionItem
    from rendering.quick.runtime import QuickDisplayRuntime
    from tests._visualizer_presentation import resolve_presentation
    from widgets.spotify_visualizer.render_bridge import VisualizerSnapshotBridge

    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(screen_index=0, runtime_generation=47, screen=qt_app.primaryScreen(),
                                  scene_factory=factory,
                                  window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    try:
        scene = runtime.scene_controller
        auxiliary = runtime.auxiliary_controller
        if not hold_bound:
            scene.set_pixel_shift_hold_target(None)
        root = scene.scene_root
        layer = root.findChild(QQuickItem, "pixelShiftLayer")

        def layer_origin() -> tuple[float, float]:
            origin = layer.mapToScene(QPointF(0.0, 0.0))
            return origin.x(), origin.y()

        steps = iter([(-1, 1), (-2, 2), (-2, 3), (-2, 4)])
        monkeypatch.setattr(auxiliary, "_next_pixel_shift", lambda _x, _y: next(steps))
        auxiliary.configure_pixel_shift(True, 1)
        auxiliary.resume()
        for _ in range(4):
            auxiliary._advance_pixel_shift()
        qt_app.processEvents()
        assert (auxiliary.state.pixel_shift_x, auxiliary.state.pixel_shift_y) == (-2, 4)
        before_edit = layer_origin()
        assert before_edit != (0.0, 0.0)

        presentation = resolve_presentation(policy=get_visualizer_presentation_policy("spectrum"),
                                            display_size=(1920.0, 1080.0), outer_origin=(207.0, 310.0))
        bridge = VisualizerSnapshotBridge()
        scene.set_visualizer_render_source(bridge, bridge.begin_activation(
            runtime_generation=47, engine_generation=5, activation_id=7, mode_id="spectrum"))
        scene.apply_visualizer_presentation(presentation)
        x, y, width, height = presentation.outer_rect
        session = CustomLayoutSession()
        session.add_item(CustomLayoutSessionItem(
            source_key=CustomLayoutKey("spotify_visualizer", "display:a", "default"),
            model_identity="spotify_visualizer", baseline_global_rect=QRect(int(x), int(y), int(width), int(height)),
            current_global_rect=QRect(int(x), int(y), int(width), int(height)), baseline_size_payload={},
            current_size_payload={}, baseline_enabled=True, current_enabled=True, geometry_kind="planar",
            resize_capable=True))
        scene.bind_custom_layout_session(session, display_identity="display:a", display_origin=QPoint(0, 0))
        qt_app.processEvents()
        assert layer_origin() == (0.0, 0.0)                   # Edit edits the unshifted layout (1C.4)
        monkeypatch.setattr(auxiliary, "_next_pixel_shift", lambda _x, _y: (1, -1))
        auxiliary._advance_pixel_shift()                      # a timer step while Edit is open
        qt_app.processEvents()
        assert layer_origin() == (0.0, 0.0)

        scene.clear_custom_layout_session()
        qt_app.processEvents()
        if not hold_bound:
            assert layer_origin() != (0.0, 0.0)               # the defect: the whole layout jumps at Edit's end
            return
        assert layer_origin() == (0.0, 0.0)                   # no jump at Save/Cancel
        assert (auxiliary.state.pixel_shift_x, auxiliary.state.pixel_shift_y) == (0, 0)
        assert auxiliary.describe()["pixel_shift_held"] is False
        assert auxiliary.describe()["pixel_shift_timer_active"] is True
        auxiliary._advance_pixel_shift()                      # the walk resumes one pixel from the origin
        qt_app.processEvents()
        assert (auxiliary.state.pixel_shift_x, auxiliary.state.pixel_shift_y) == (1, -1)
        dpr = float(runtime.window.effectiveDevicePixelRatio())
        for value, logical in zip(layer_origin(), (1.0, -1.0)):   # whole device pixels (1C.4)
            assert abs(value - logical) * dpr <= 0.5 + 1e-6
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_the_pixel_shift_links_hold_neither_the_runtime_nor_its_auxiliary(qt_app) -> None:
    """6 Dec: the hold link was a closure over the runtime stored on its scene controller (the runtime's own Qt child), a
    cycle that kept retired runtimes past their destruction barrier until a teardown step cleared it. Both links are
    weak now: no owner is kept alive by them and no teardown step is needed."""
    import weakref

    from rendering.quick.runtime import QuickDisplayRuntime

    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(screen_index=0, runtime_generation=48, screen=qt_app.primaryScreen(),
                                  scene_factory=factory,
                                  window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    try:
        scene, auxiliary = runtime.scene_controller, runtime.auxiliary_controller
        link = scene._pixel_shift_hold_target
        assert type(link) is weakref.ReferenceType and link() is auxiliary
        check = auxiliary._pixel_shift_defer_check
        cells = [cell.cell_contents for cell in (check.__closure__ or ())]
        assert not any(value is runtime or value is auxiliary for value in cells)
        assert any(type(value) is weakref.ReferenceType and value() is runtime for value in cells)
        assert check() is False                                   # no transition is active
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_quick_window_routes_motion_only_to_native_cursor_owner(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=3,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )

    class _CursorProbe:
        tracks_pointer_motion = True

        def __init__(self) -> None:
            self.calls = 0

        def note_pointer_motion(self) -> bool:
            self.calls += 1
            return True

    cursor = _CursorProbe()
    window.bind_cursor_controller(cursor)
    try:
        event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(45.5, 36.25),
            QPointF(45.5, 36.25),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QCoreApplication.sendEvent(window, event)
        assert cursor.calls == 1
        assert not hasattr(window, "pointer_position_changed")
    finally:
        window.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_all_native_halo_shapes_render_real_cursor_pixels(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=1,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    cursor = QuickCursorController(window=window, screen_index=0, runtime_generation=1)
    try:
        for shape in (
            "circle",
            "ring",
            "crosshair",
            "diamond",
            "dot",
            "cursor_light",
            "cursor_dark",
        ):
            pixmap, _hot_x, _hot_y = cursor._render_halo_pixmap(
                shape=shape, dpr=1.0, opacity=1.0
            )
            image = pixmap.toImage()
            assert not image.isNull(), shape
            visible_pixels = sum(
                image.pixelColor(x, y).alpha() > 8
                for y in range(image.height())
                for x in range(image.width())
            )
            assert visible_pixels >= 12, (shape, visible_pixels)
    finally:
        cursor.close()
        window.deleteLater()
        qt_app.processEvents()


def test_quick_auxiliary_and_cursor_owners_preserve_native_halo_contract() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    auxiliary = (root / "rendering" / "quick" / "auxiliary.py").read_text(encoding="utf-8")
    cursor = (root / "rendering" / "quick" / "cursor_controller.py").read_text(encoding="utf-8")
    window = (root / "rendering" / "quick" / "window.py").read_text(encoding="utf-8")

    for forbidden in ("QWidget", "SettingsManager", "DisplayWidget", "PixelShiftManager"):
        assert forbidden not in auxiliary
    for retired in ("update_halo_pointer", "halo_x", "halo_y", "halo_visible"):
        assert retired not in auxiliary
    assert '"halo_pointer_owner": "native_qcursor"' in auxiliary
    assert "QCursor" in cursor
    assert '"scene_position_binding": False' in cursor
    assert "def note_pointer_motion" in cursor
    assert "pointer_position_changed" not in window
    assert "cursor.note_pointer_motion()" in window

    qml_dir = root / "rendering" / "quick" / "qml"
    for qml_path in qml_dir.glob("*.qml"):
        if qml_path.name == "CursorHalo.qml":
            continue  # orphan resource is an explicit Phase-I deletion candidate
        assert "CursorHalo" not in qml_path.read_text(encoding="utf-8")


@pytest.mark.qt
@pytest.mark.parametrize("exit_state", ["halo", "native_menu", "orbit_held", "auxiliary_closed"])
def test_native_cursor_returns_to_arrow_when_display_retires(qt_app, exit_state: str) -> None:
    """Retiring a Quick display must not leave the desktop pointer blank."""

    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=87,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=True),
    )
    cursor = QuickCursorController(window=window, screen_index=0, runtime_generation=87)
    auxiliary = QuickAuxiliaryController(screen_index=0, runtime_generation=87)
    auxiliary.state_changed.connect(cursor.apply_auxiliary_state)
    try:
        if exit_state == "halo":
            cursor.apply_auxiliary_state(QuickAuxiliaryState(
                screen_index=0, runtime_generation=87, halo_enabled=True,
            ))
            cursor.note_pointer_motion()
            assert window.cursor().shape() != Qt.CursorShape.ArrowCursor
        elif exit_state == "native_menu":
            cursor.apply_auxiliary_state(QuickAuxiliaryState(
                screen_index=0, runtime_generation=87, native_cursor_visible=True,
            ))
            assert window.cursor().shape() == Qt.CursorShape.ArrowCursor
        elif exit_state == "orbit_held":
            assert cursor.begin_orbit_fade() is True
            assert window.cursor().shape() == Qt.CursorShape.BlankCursor
        else:
            # Production closes Auxiliary before Cursor. An admission-close
            # publication must restore the arrow, without skipping final cleanup.
            auxiliary.close()
            assert cursor.tracks_pointer_motion is False
            assert window.cursor().shape() == Qt.CursorShape.ArrowCursor

        assert cursor.close() is True
        assert window.cursor().shape() == Qt.CursorShape.ArrowCursor
        assert cursor.describe()["inactivity_timer_active"] is False
        assert cursor.close() is False

        # Reentrant display-metric or obsolete auxiliary updates cannot install
        # a blank/custom Halo cursor after this generation has retired.
        cursor.refresh_display_metrics()
        assert cursor.apply_auxiliary_state(QuickAuxiliaryState(
            screen_index=0, runtime_generation=87, halo_enabled=True,
        )) is False
        assert window.cursor().shape() == Qt.CursorShape.ArrowCursor
    finally:
        cursor.close()
        auxiliary.close()
        window.deleteLater()
        qt_app.processEvents()


@pytest.mark.parametrize("destroyed", [False, True])
def test_the_halo_returns_when_the_pointer_leaves_a_link(qt_app, destroyed: bool) -> None:
    """A hovered link shows its hand cursor; once the pointer leaves it, or it is destroyed under the pointer, the Halo
    is back on the next motion (operator: "clicking a link ... completely kills the cursor halo": Qt unset the window's
    cursor, and the Halo's owner had no reason to set it again while the pointer kept moving)."""
    import shiboken6
    from PySide6.QtCore import QEvent, QPointF, QUrl
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow

    window = QQuickWindow()
    window.resize(400, 300)
    window.contentItem().setSize(window.size())         # a window never shown lays nothing out
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(b"import QtQuick\nRectangle { x: 100; y: 100; width: 100; height: 40\n"
                      b"HoverHandler { cursorShape: Qt.PointingHandCursor } }", QUrl())
    link = component.create()
    link.setParentItem(window.contentItem())
    cursor = QuickCursorController(window=window, screen_index=0, runtime_generation=3)

    def move(x: float, y: float):
        at = QPointF(x, y)
        cursor.note_pointer_motion()                # the display window's handler, which Qt calls before its scene
        QCoreApplication.sendEvent(window, QMouseEvent(
            QEvent.Type.MouseMove, at, at, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier))
        qt_app.processEvents()
        return window.cursor().shape()

    try:
        cursor.apply_auxiliary_state(QuickAuxiliaryState(screen_index=0, runtime_generation=3, halo_enabled=True))
        halo = move(20, 20)
        assert halo == Qt.CursorShape.BitmapCursor
        assert move(150, 120) == Qt.CursorShape.PointingHandCursor
        if destroyed:
            shiboken6.delete(link)
            link = None
            assert move(151, 121) == halo
        assert move(20, 20) == halo and move(40, 60) == halo
        cursor.close()
        assert window.cursor().shape() == Qt.CursorShape.ArrowCursor
        assert move(150, 120) != halo and move(20, 20) == Qt.CursorShape.ArrowCursor    # nothing of it survives
    finally:
        cursor.close()
        if link is not None:
            shiboken6.delete(link)
        window.destroy()
