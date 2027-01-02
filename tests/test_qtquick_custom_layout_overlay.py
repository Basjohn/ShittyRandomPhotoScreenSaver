"""G2 gates for the retained, session-backed CUSTOM edit overlay."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QPoint, QRect
from PySide6.QtGui import QColor
from PySide6.QtQuick import QQuickItem

from rendering.custom_layout_session import (
    CustomLayoutKey,
    CustomLayoutSession,
    CustomLayoutSessionItem,
)
from rendering.quick.custom_layout_overlay import (
    CustomLayoutOverlayModel,
    RetainedCustomLayoutOverlay,
)
from rendering.quick.custom_layout_scene import QuickCustomLayoutSceneCoordinator
from rendering.quick.scene_controller import QuickSceneController, QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.quick.window import QuickDisplayWindow
from tests._display_manager_doubles import visualizer_surface_double
from tests._visualizer_presentation import resolve_presentation as resolve_visualizer_presentation
from widgets.spotify_visualizer.render_bridge import VisualizerSnapshotBridge
from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy


ROOT = Path(__file__).resolve().parents[1]


def _quick_items_named(root: QQuickItem, object_name: str) -> list[QQuickItem]:
    matches: list[QQuickItem] = []
    for child in root.childItems():
        if child.objectName() == object_name:
            matches.append(child)
        matches.extend(_quick_items_named(child, object_name))
    return matches


def _item(
    widget_id: str,
    display_identity: str,
    rect: QRect,
    *,
    duplicate: bool = False,
    resizable: bool = False,
    viewport_capable: bool = False,
    baseline_viewport_extent: tuple[float, float] | None = None,
    content_rotation_capable: bool = False,
    content_extent_axes: frozenset[str] = frozenset(),
    baseline_content_extent: tuple[float, float] | None = None,
    size_reset_capable: bool = False,
    authored_reference_size: tuple[float, float] | None = None,
    child_collision_enabled: bool = True,
    geometry_variant: str = "default",
    geometry_kind: str = "planar",
) -> CustomLayoutSessionItem:
    return CustomLayoutSessionItem(
        source_key=CustomLayoutKey(widget_id, display_identity, geometry_variant),
        model_identity=widget_id,
        baseline_global_rect=rect,
        current_global_rect=rect,
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        geometry_kind=geometry_kind,
        is_duplicate=duplicate,
        resize_capable=resizable,
        viewport_resize_capable=viewport_capable,
        baseline_viewport_extent=baseline_viewport_extent,
        content_rotation_capable=content_rotation_capable,
        content_extent_axes=content_extent_axes,
        baseline_content_extent=baseline_content_extent,
        size_reset_capable=size_reset_capable,
        authored_reference_size=authored_reference_size,
        child_collision_enabled=child_collision_enabled,
    )


def test_overlay_model_exposes_widget_scoped_child_collision_preference() -> None:
    session = CustomLayoutSession()
    item = _item(
        "abandonment_issues",
        "display:a",
        QRect(100, 100, 600, 330),
        child_collision_enabled=False,
    )
    session.add_item(item)

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
    )
    roles = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    index = model.index(0, 0)

    assert "childCollisionEnabled" in roles
    assert model.data(index, roles["childCollisionEnabled"]) is False

    item.child_collision_enabled = True
    session.notify_item_changed(item)
    assert model.data(index, roles["childCollisionEnabled"]) is True


@pytest.mark.qt
def test_visualizer_edit_envelope_and_glyph_orbit_are_read_only_session_edges(qt_app) -> None:
    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(100, 80, 420, 280),
        resizable=True,
        viewport_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
        geometry_variant="3d:extruded_spectrum",
        geometry_kind="freeform_3d",
    )
    session.add_item(visualizer)
    envelope_root = QQuickItem()
    envelope_root.setProperty("editContentEnvelope", {
        "admitted": True, "mode": "extruded_spectrum",
        "left": 4.0, "top": 8.0, "right": 408.0, "bottom": 264.0,
        "pivot_x": 210.0, "pivot_y": 126.0,
    })
    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        content_envelope_item_resolver=lambda item: envelope_root if item is visualizer else None,
    )
    roles = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    index = model.index(0, 0)
    before_rect = QRect(visualizer.current_global_rect)
    before_payload = dict(visualizer.current_size_payload)
    orbit_events: list[tuple[float, float]] = []
    finished: list[bool] = []
    model.visualizer_edit_orbit_requested.connect(
        lambda turn, tilt: orbit_events.append((turn, tilt))
    )
    model.visualizer_edit_orbit_finished.connect(lambda: finished.append(True))

    assert "contentEnvelopeItem" in roles
    assert model.data(index, roles["contentEnvelopeItem"]) is envelope_root
    assert model.orbitVisualizerInEdit(0, 12.0, -4.0) is False
    model.selectItem(0)
    assert model.orbitVisualizerInEdit(0, 12.0, -4.0)
    model.finishVisualizerOrbitInEdit(0)
    assert orbit_events == [(12.0, -4.0)] and finished == [True]
    # The read-only envelope and semantic orbit request do not become a
    # session geometry/persistence/snap authority.
    assert visualizer.current_global_rect == before_rect
    assert visualizer.current_size_payload == before_payload


def test_overlay_model_mutates_shared_session_items_without_copying_authority() -> None:
    session = CustomLayoutSession()
    singleton = _item("clock", "display:a", QRect(110, 220, 180, 80))
    duplicate = _item(
        "weather",
        "display:a",
        QRect(320, 240, 220, 100),
        duplicate=True,
    )
    foreign = _item(
        "weather",
        "display:b",
        QRect(900, 40, 220, 100),
        duplicate=True,
    )
    for item in (singleton, duplicate, foreign):
        session.add_item(item)

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        display_origin=QPoint(100, 200),
    )

    assert model.rowCount() == 2
    singleton_identity = id(singleton)
    model.moveItem(0, 36.0, 48.0, 50.0, 60.0)
    assert id(session.item(singleton.source_key)) == singleton_identity
    assert singleton.current_global_rect == QRect(136, 248, 180, 80)

    model.closeItem(0)
    assert singleton.current_enabled is False
    assert singleton.removed is False
    assert model.rowCount() == 1

    model.closeItem(0)
    assert duplicate.current_enabled is True
    assert duplicate.removed is True
    assert model.rowCount() == 0
    assert foreign.current_enabled is True
    assert foreign.removed is False


@pytest.mark.parametrize(
    ("variant", "selected", "enabled"),
    (("planar", False, True), ("3d:extruded_spectrum", False, True), ("planar", True, False),
     ("3d:extruded_spectrum", True, False)),
)
def test_edit_orbit_rejects_unadmitted_python_rows(variant, selected, enabled):
    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer", "display:a", QRect(100, 80, 420, 280),
        geometry_variant=variant, geometry_kind=("freeform_3d" if variant != "planar" else "planar"),
    )
    session.add_item(visualizer)
    model = CustomLayoutOverlayModel(session=session, display_identity="display:a")
    events = []
    model.visualizer_edit_orbit_requested.connect(lambda *args: events.append(args))
    try:
        if selected:
            model.selectItem(0)
        visualizer.current_enabled = enabled
        assert model.orbitVisualizerInEdit(0, 12.0, -4.0) is False
        assert events == []
    finally:
        model.retire()


def test_overlay_restore_size_role_and_action_route_through_owner_handler() -> None:
    session = CustomLayoutSession()
    friend = _item(
        "friend_pulse",
        "display:a",
        QRect(110, 220, 700, 420),
        resizable=True,
        size_reset_capable=True,
        authored_reference_size=(420.0, 220.0),
    )
    session.add_item(friend)
    calls = []

    def restore(item):
        calls.append(id(item))
        current = item.current_global_rect
        item.restore_authored_size(
            QRect(current.x(), current.y(), 420, 220),
            size_payload={},
            resize_scale=1.0,
        )
        return True

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        size_reset_handler=restore,
    )
    roles = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    index = model.index(0, 0)

    assert model.data(index, roles["sizeResetCapable"]) is True
    assert model.restoreSize(0) is True
    assert calls == [id(friend)]
    assert friend.current_global_rect == QRect(110, 220, 420, 220)


def test_visualizer_overlay_exposes_content_turn_only_through_owner_handler() -> None:
    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(120, 80, 420, 280),
        resizable=True,
        viewport_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
        content_rotation_capable=True,
    )
    session.add_item(visualizer)
    calls: list[int] = []

    def rotate(item):
        calls.append(id(item))
        item.current_size_payload = {"content_rotation_quarters": 1}
        session.notify_item_changed(item)
        return True

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        content_rotation_handler=rotate,
    )
    roles = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    index = model.index(0, 0)

    assert model.data(index, roles["contentRotationCapable"]) is True
    assert model.rotateContent(0) is True
    assert calls == [id(visualizer)]
    assert visualizer.current_size_payload["content_rotation_quarters"] == 1


def test_visualizer_overlay_exposes_discrete_display_hop_without_copying_state() -> None:
    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(120, 80, 420, 280),
        resizable=True,
        viewport_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
    )
    session.add_item(visualizer)
    transfers: list[tuple[int, str]] = []

    def _can_transfer(item, direction):
        return item is visualizer and direction == "right"

    def _transfer(item, direction):
        transfers.append((id(item), direction))
        item.set_current_display("display:b", monitor_route="2")
        item.set_geometry(QRect(920, 80, 420, 280))
        return True

    source = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        display_transfer_capability=_can_transfer,
        display_transfer_handler=_transfer,
    )
    target = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:b",
        display_transfer_capability=lambda item, direction: direction == "left",
        display_transfer_handler=lambda _item, _direction: False,
    )

    roles = source.roleNames()
    role_by_name = {bytes(name).decode(): role for role, name in roles.items()}
    index = source.index(0, 0)
    assert source.data(index, role_by_name["canTransferLeft"]) is False
    assert source.data(index, role_by_name["canTransferRight"]) is True
    original_identity = id(visualizer)
    assert source.transferItem(0, "right") is True
    assert transfers == [(original_identity, "right")]
    assert source.rowCount() == 0
    assert target.rowCount() == 1
    assert id(session.item(visualizer.source_key)) == original_identity
    assert visualizer.current_global_rect == QRect(920, 80, 420, 280)


def test_overlay_resize_requests_route_through_python_and_keep_item_identity() -> None:
    session = CustomLayoutSession()
    clock = _item(
        "clock",
        "display:a",
        QRect(110, 220, 180, 80),
        resizable=True,
    )
    session.add_item(clock)
    events: list[tuple[object, ...]] = []

    def _begin(item, corner, cursor):
        events.append(("begin", id(item), corner, QPoint(cursor)))
        return True

    def _update(item, corner, cursor, finalize):
        events.append(("update", id(item), corner, QPoint(cursor), finalize))
        item.set_geometry(
            QRect(100, 200, 270, 120),
            size_payload={"font_size": 72},
            resize_scale=1.5,
        )
        return True

    def _wheel(item, delta):
        events.append(("wheel", id(item), delta))
        item.set_geometry(
            QRect(95, 200, 288, 128),
            size_payload={"font_size": 77},
            resize_scale=1.6,
        )
        return True

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        display_origin=QPoint(100, 200),
        resize_begin_handler=_begin,
        resize_update_handler=_update,
        resize_wheel_handler=_wheel,
    )
    identity = id(clock)

    assert model.beginResize(0, "bottom_right", 190.0, 100.0) is True
    assert model.resizeItem(0, "bottom_right", 280.0, 140.0, False) is True
    assert model.resizeWheel(0, 120) is True

    assert events == [
        ("begin", identity, "bottom_right", QPoint(290, 300)),
        ("update", identity, "bottom_right", QPoint(380, 340), False),
        ("wheel", identity, 120),
    ]
    assert id(session.item(clock.source_key)) == identity
    assert clock.current_global_rect == QRect(95, 200, 288, 128)
    assert clock.current_size_payload == {"font_size": 77}
    assert clock.resize_scale == pytest.approx(1.6)

    clock.resize_capable = False
    assert model.beginResize(0, "bottom_right", 0.0, 0.0) is False
    assert model.resizeItem(0, "bottom_right", 0.0, 0.0, True) is False
    assert model.resizeWheel(0, -120) is False


def test_overlay_exposes_viewport_capability_and_gates_edges_from_uniform_widgets() -> None:
    session = CustomLayoutSession()
    clock = _item("clock", "display:a", QRect(110, 220, 180, 80), resizable=True)
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(300, 240, 630, 420),
        resizable=True,
        viewport_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
    )
    session.add_item(clock)
    session.add_item(visualizer)
    begins: list[tuple[str, str]] = []
    updates: list[tuple[str, str, bool]] = []

    def _begin(item, handle, cursor):
        begins.append((item.source_key.widget_id, handle))
        return True

    def _update(item, handle, cursor, finalize):
        updates.append((item.source_key.widget_id, handle, finalize))
        return True

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        resize_begin_handler=_begin,
        resize_update_handler=_update,
    )
    role_names = {bytes(v).decode(): k for k, v in model.roleNames().items()}
    assert "viewportResizeCapable" in role_names
    viewport_role = role_names["viewportResizeCapable"]
    clock_row = next(
        r for r in range(model.rowCount())
        if model.data(model.index(r, 0), role_names["widgetId"]) == "clock"
    )
    vis_row = next(
        r for r in range(model.rowCount())
        if model.data(model.index(r, 0), role_names["widgetId"]) == "spotify_visualizer"
    )
    assert model.data(model.index(clock_row, 0), viewport_role) is False
    assert model.data(model.index(vis_row, 0), viewport_role) is True

    # The uniform clock accepts corners but is refused every viewport edge.
    assert model.beginResize(clock_row, "bottom_right", 1.0, 1.0) is True
    for edge in ("left", "right", "top", "bottom"):
        assert model.beginResize(clock_row, edge, 1.0, 1.0) is False
        assert model.resizeItem(clock_row, edge, 1.0, 1.0, False) is False

    # The visualizer accepts both corner (uniform) and edge (viewport) handles.
    assert model.beginResize(vis_row, "top_left", 1.0, 1.0) is True
    for edge in ("left", "right", "top", "bottom"):
        assert model.beginResize(vis_row, edge, 1.0, 1.0) is True
        assert model.resizeItem(vis_row, edge, 2.0, 2.0, True) is True

    assert ("clock", "bottom_right") in begins
    assert all(widget == "spotify_visualizer" for widget, edge in begins
               if edge in {"left", "right", "top", "bottom"})
    assert {edge for widget, edge, _ in updates} == {"left", "right", "top", "bottom"}


def test_overlay_selection_and_content_corner_gating_share_one_session_owner() -> None:
    session = CustomLayoutSession()
    media = _item(
        "media",
        "display:a",
        QRect(110, 220, 520, 210),
        resizable=True,
        content_extent_axes=frozenset({"horizontal", "vertical"}),
        baseline_content_extent=(520.0, 210.0),
    )
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(700, 240, 630, 420),
        resizable=True,
        viewport_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
    )
    session.add_item(media)
    session.add_item(visualizer)
    begins: list[tuple[str, str]] = []

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        resize_begin_handler=lambda item, handle, cursor: (
            begins.append((item.source_key.widget_id, handle)) or True
        ),
    )
    roles = {bytes(v).decode(): k for k, v in model.roleNames().items()}
    assert "selectedForChildEdit" in roles
    media_row = next(
        row for row in range(model.rowCount())
        if model.data(model.index(row, 0), roles["widgetId"]) == "media"
    )
    vis_row = next(
        row for row in range(model.rowCount())
        if model.data(model.index(row, 0), roles["widgetId"]) == "spotify_visualizer"
    )

    assert model.selectItem(media_row) is True
    assert model.data(
        model.index(media_row, 0), roles["selectedForChildEdit"]
    ) is True
    assert model.data(
        model.index(vis_row, 0), roles["selectedForChildEdit"]
    ) is False

    for corner in (
        "content_top_left",
        "content_top_right",
        "content_bottom_left",
        "content_bottom_right",
    ):
        assert model.beginResize(media_row, corner, 1.0, 1.0) is True
        assert model.beginResize(vis_row, corner, 1.0, 1.0) is False

    assert {handle for widget, handle in begins if widget == "media"} == {
        "content_top_left",
        "content_top_right",
        "content_bottom_left",
        "content_bottom_right",
    }


def test_shared_session_transfer_moves_frame_between_display_models_and_cancel_restores() -> None:
    session = CustomLayoutSession()
    clock = _item("clock", "display:a", QRect(120, 80, 180, 80))
    session.add_item(clock)
    source_publications: list[int] = []
    target_publications: list[int] = []
    transfer_cursors: list[QPoint] = []

    def _resolve_transfer(item, proposed, cursor):
        transfer_cursors.append(QPoint(cursor))
        item.set_current_display("display:b", monitor_route="2")
        return QRect(proposed)

    source = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        geometry_resolver=_resolve_transfer,
        item_change_publisher=lambda item: source_publications.append(id(item)),
    )
    target = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:b",
        display_origin=QPoint(800, 0),
        item_change_publisher=lambda item: target_publications.append(id(item)),
    )
    identity = id(clock)

    assert source.rowCount() == 1
    assert target.rowCount() == 0
    source.moveItem(0, 860.0, 120.0, 900.0, 150.0)

    assert source.rowCount() == 0
    assert target.rowCount() == 1
    assert clock.current_display_identity == "display:b"
    assert clock.current_monitor_route == "2"
    assert clock.current_global_rect == QRect(860, 120, 180, 80)
    assert transfer_cursors == [QPoint(900, 150)]
    assert source_publications[-1] == identity
    assert target_publications[-1] == identity

    session.restore_baseline()

    assert source.rowCount() == 1
    assert target.rowCount() == 0
    assert clock.current_display_identity == "display:a"
    assert clock.current_monitor_route == "ALL"
    assert clock.current_global_rect == QRect(120, 80, 180, 80)
    assert id(session.item(clock.source_key)) == identity

    source.retire()
    target.retire()


def test_visualizer_scene_coordinator_rejects_occupied_target_and_rolls_back() -> None:
    class _SceneStub:
        def __init__(self, identity) -> None:
            self.transfers: list[object] = []
            self.visualizer_surface = visualizer_surface_double(render_identity=identity,
                                                                hand_to=self.transfers.append)

    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(120, 90, 630, 420),
        resizable=True,
    )
    visualizer.current_monitor_route = "1"
    session.add_item(visualizer)

    # The occupied-target *decision* now belongs to the injected transfer handler
    # (the real one is QuickCustomLayoutOwner._transfer_visualizer_display_transaction,
    # which has DisplayManager/unit authority to discard a scene-local orphan but
    # treats a real target lifecycle owner as a hard conflict -- covered by
    # test_qtquick_visualizer_custom_geometry_regressions). This test pins the
    # *coordinator's* remaining contract: when the handler rejects, the coordinator
    # rolls the source placement back and re-raises, and never touches the source
    # scene. Simulate a live-owned target that the handler refuses.
    def _reject_occupied_target(source, target):
        if target.visualizer_surface.render_identity is not None:
            raise RuntimeError("target already has a retained scene admission")
        source.visualizer_surface.hand_to(target.visualizer_surface)

    coordinator = QuickCustomLayoutSceneCoordinator(
        session,
        visualizer_transfer_handler=_reject_occupied_target,
    )
    source = _SceneStub(object())
    target = _SceneStub(object())
    coordinator.register_scene("display:a", source)
    coordinator.register_scene("display:b", target)

    visualizer.set_current_display("display:b", monitor_route="2")
    visualizer.set_geometry(QRect(860, 140, 630, 420))
    with pytest.raises(
        RuntimeError,
        match="target already has a retained scene admission",
    ):
        session.notify_item_changed(visualizer)

    assert visualizer.current_display_identity == "display:a"
    assert visualizer.current_monitor_route == "1"
    assert visualizer.current_global_rect == QRect(120, 90, 630, 420)
    assert source.transfers == []
    coordinator.retire()


@pytest.mark.qt
def test_display_scene_layers_peer_edges_above_and_center_guides_below_widgets(qt_app) -> None:
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner,
        screen_index=0,
        runtime_generation=71,
    )
    root.setWidth(800.0)
    root.setHeight(600.0)

    overlay_items = root.findChildren(QQuickItem, "customLayoutOverlay")
    underlay_items = root.findChildren(QQuickItem, "customLayoutGuideUnderlay")
    pixel_layers = root.findChildren(QQuickItem, "pixelShiftLayer")
    assert len(overlay_items) == 1
    assert len(underlay_items) == 1
    assert len(pixel_layers) == 1

    overlay_item = overlay_items[0]
    underlay_item = underlay_items[0]
    pixel_layer = pixel_layers[0]
    assert underlay_item.z() < pixel_layer.z() < overlay_item.z()

    retained_identity = id(overlay_item)
    overlay = RetainedCustomLayoutOverlay(overlay_item)
    session = CustomLayoutSession()
    clock = _item("clock", "display:a", QRect(20, 30, 180, 80))
    session.add_item(clock)
    overlay.bind_session(session, display_identity="display:a")

    # Peer-edge lines live in the high edit overlay; centering lines are projected
    # into the low underlay so they cannot paint over retained widget content.
    overlay.set_guides(vertical=((260, "peer"),), horizontal=())
    underlay_item.setProperty(
        "verticalCenterGuides",
        [{"position": 400, "kind": "display_center"}],
    )
    underlay_item.setProperty(
        "horizontalCenterGuides",
        [{"position": 300, "kind": "peer_center"}],
    )
    underlay_item.setProperty("editActive", True)
    qt_app.processEvents()

    assert overlay_item.property("editActive") is True
    assert overlay_item.isVisible() is True
    assert underlay_item.property("editActive") is True
    assert underlay_item.isVisible() is True
    assert id(overlay.item) == retained_identity
    assert _quick_items_named(overlay_item, "customLayoutEditFrame-clock")

    vertical_edges = _quick_items_named(overlay_item, "customLayoutVerticalGuide")
    assert len(vertical_edges) == 1
    assert vertical_edges[0].property("guideKind") == "peer"
    assert vertical_edges[0].property("color") == QColor(105, 111, 119, 170)
    assert not _quick_items_named(overlay_item, "customLayoutHorizontalGuide")

    vertical_centers = _quick_items_named(
        underlay_item, "customLayoutVerticalCenterGuide"
    )
    horizontal_centers = _quick_items_named(
        underlay_item, "customLayoutHorizontalCenterGuide"
    )
    assert len(vertical_centers) == 1
    assert len(horizontal_centers) == 1
    assert vertical_centers[0].property("guideKind") == "display_center"
    assert horizontal_centers[0].property("guideKind") == "peer_center"
    assert vertical_centers[0].property("color") == QColor(115, 121, 129, 168)
    assert horizontal_centers[0].property("color") == QColor(115, 121, 129, 168)

    absolute_vertical = _quick_items_named(
        underlay_item, "customLayoutAbsoluteCenterVertical"
    )
    absolute_horizontal = _quick_items_named(
        underlay_item, "customLayoutAbsoluteCenterHorizontal"
    )
    assert len(absolute_vertical) == 1
    assert len(absolute_horizontal) == 1
    # Graphite Edit chrome is intentional; the old white centre cross is gone.
    assert absolute_vertical[0].property("color") == QColor(97, 102, 108, 112)
    assert absolute_horizontal[0].property("color") == QColor(97, 102, 108, 112)

    overlay.model.moveItem(0, 70.0, 90.0, 85.0, 105.0)
    qt_app.processEvents()
    assert clock.current_global_rect == QRect(70, 90, 180, 80)
    assert id(overlay.item) == retained_identity

    overlay.model.closeItem(0)
    qt_app.processEvents()
    assert clock.current_enabled is False
    assert clock.removed is False
    assert not _quick_items_named(overlay_item, "customLayoutEditFrame-clock")
    assert id(overlay.item) == retained_identity

    overlay.clear_session()
    underlay_item.setProperty("editActive", False)
    assert overlay_item.property("editActive") is False
    assert id(overlay.item) == retained_identity

    root.deleteLater()
    context.deleteLater()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_scene_controller_owns_overlay_for_exact_display_generation(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=83,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    overlay = controller.custom_layout_overlay
    item = overlay.item

    assert item.objectName() == "customLayoutOverlay"
    assert item.parentItem() is controller.scene_root

    # Two-phase retirement (2026-09-05 cross-display lifecycle work): quiesce
    # closes state admission and may only delete QML objects once the window has
    # no live render scene graph -- "item deletion waits for legal invalidation".
    # The window is never shown here, so whether quiesce can retire inline depends
    # purely on the platform's scene-graph timing: the offscreen platform keeps the
    # scene graph initialized (retirement defers), while a real windows platform
    # leaves an unshown window's scene graph uninitialized (quiesce retires inline).
    # Assert the render-safe invariant in whichever state this platform produces;
    # the terminal deletion under a live render loop is owned by the threaded
    # runtime teardown tests.
    controller.quiesce_for_retirement()
    assert controller.readiness.admission_open is False
    if window.isSceneGraphInitialized():
        # Deferred: retirement waits for scene-graph invalidation, finalize refuses
        # until then, and the controller still owns its exact overlay generation.
        assert controller.readiness.qml_objects_retired is False
        with pytest.raises(RuntimeError, match="before scene invalidation"):
            controller.finalize_retirement()
        assert overlay.item is item
        assert controller.custom_layout_overlay is overlay
    else:
        # No live scene graph: quiesce safely retired the QML objects inline, and
        # the retired overlay accessors refuse further use.
        assert controller.readiness.qml_objects_retired is True
        with pytest.raises(RuntimeError):
            _ = controller.custom_layout_overlay

    window.deleteLater()
    factory.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_scene_controller_drives_runtime_viewport_override_through_edit_lifecycle(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=131,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)

    # Owner-shaped: bind the real runtime controller's override seam and assert
    # the effective extent the authored Bubble step would consume, not just a
    # list-append sink. The runtime starts on a committed WIDE extent.
    runtime = VisualizerRuntimeController(
        runtime_generation=0,
        bar_count=24,
        initial_mode="bubble",
        engine_factory=lambda _bar_count: object(),
    )
    runtime.commit_presentation_metrics(
        resolve_visualizer_presentation(
            policy=get_visualizer_presentation_policy("bubble"),
            display_size=(1920.0, 1080.0),
            outer_origin=(40.0, 60.0),
            viewport_extent=(630.0, 280.0),
        )
    )
    assert runtime.presentation_viewport_extent == (630.0, 280.0)

    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(120, 90, 630, 420),
        viewport_capable=True,
        baseline_viewport_extent=(630.0, 280.0),
    )
    visualizer.current_monitor_route = "1"
    session.add_item(visualizer)
    controller.bind_custom_layout_session(
        session,
        display_identity="display:a",
        display_origin=QPoint(0, 0),
    )

    controller.set_visualizer_viewport_config_sink(runtime.set_custom_viewport_override)
    # Binding overrides with the current working extent (= committed at admission).
    assert runtime.has_custom_viewport_override is True
    assert runtime.presentation_viewport_extent == (630.0, 280.0)

    # A live edge drag overrides the effective extent while edit mode is active.
    visualizer.set_viewport_extent(840.0, 280.0)
    session.notify_item_changed(visualizer)
    assert runtime.presentation_viewport_extent == (840.0, 280.0)

    # An ordinary committed republish during CUSTOM cannot erase the override.
    runtime.commit_presentation_metrics(
        resolve_visualizer_presentation(
            policy=get_visualizer_presentation_policy("bubble"),
            display_size=(1920.0, 1080.0),
            outer_origin=(40.0, 60.0),
            viewport_extent=(420.0, 280.0),
        )
    )
    assert runtime.presentation_viewport_extent == (840.0, 280.0)

    # Ending CUSTOM retires the override and falls back to the committed extent -
    # not manufactured canonical.
    controller.clear_custom_layout_session()
    assert runtime.has_custom_viewport_override is False
    assert runtime.presentation_viewport_extent == (420.0, 280.0)

    controller.quiesce_for_retirement()
    window.deleteLater()
    factory.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_scene_binding_moves_hides_and_restores_same_retained_family_item(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=97,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    presentation = controller.ordinary_widget_host.create_widget(
        object_name="clock",
        model_identity="clock",
        geometry=OverlayWidgetGeometry(4.0, 5.0, 180.0, 80.0),
        fade_opacity=0.35,
    )
    presentation_item = presentation.item
    retained_identity = id(presentation_item)

    session = CustomLayoutSession()
    clock = _item(
        "clock",
        "display:a",
        QRect(130, 250, 200, 90),
        resizable=True,
    )
    session.add_item(clock)
    model = controller.bind_custom_layout_session(
        session,
        display_identity="display:a",
        display_origin=QPoint(100, 200),
    )

    assert controller.ordinary_widget_host.presentation_for_model_identity("clock") is presentation
    assert (presentation_item.x(), presentation_item.y()) == (30.0, 50.0)
    assert (presentation_item.width(), presentation_item.height()) == (200.0, 90.0)
    assert presentation_item.property("workingVisible") is True
    assert presentation_item.opacity() == pytest.approx(0.35)
    qt_app.processEvents()
    resize_handles = [
        item
        for item in _quick_items_named(
            controller.custom_layout_overlay.item,
            "customLayoutResize-clock-top_left",
        )
    ]
    assert len(resize_handles) == 1
    assert sum(
        len(
            _quick_items_named(
                controller.custom_layout_overlay.item,
                f"customLayoutResize-clock-{corner}",
            )
        )
        for corner in ("top_left", "top_right", "bottom_left", "bottom_right")
    ) == 4

    model.moveItem(0, 70.0, 95.0, 85.0, 110.0)
    assert clock.current_global_rect == QRect(170, 295, 200, 90)
    assert (presentation_item.x(), presentation_item.y()) == (70.0, 95.0)
    assert id(presentation.item) == retained_identity

    model.closeItem(0)
    assert clock.current_enabled is False
    assert presentation_item.property("workingVisible") is False
    assert presentation_item.opacity() == pytest.approx(0.35)
    assert id(presentation.item) == retained_identity

    session.restore_baseline()
    controller.refresh_custom_layout_session()
    assert clock.current_enabled is True
    assert presentation_item.property("workingVisible") is True
    assert (presentation_item.x(), presentation_item.y()) == (30.0, 50.0)
    assert id(presentation.item) == retained_identity

    controller.clear_custom_layout_session()
    assert controller.custom_layout_overlay.item.property("editActive") is False
    assert presentation_item.property("workingVisible") is True
    assert id(presentation.item) == retained_identity

    controller.quiesce_for_retirement()
    window.deleteLater()
    factory.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_cross_display_transfer_flips_one_visible_retained_family_owner(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    source_window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=101,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    target_window = QuickDisplayWindow(
        screen_index=1,
        runtime_generation=101,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    source_controller = QuickSceneController(window=source_window, factory=factory)
    target_controller = QuickSceneController(window=target_window, factory=factory)
    source_presentation = source_controller.ordinary_widget_host.create_widget(
        object_name="clock-source",
        model_identity="clock",
        geometry=OverlayWidgetGeometry(120.0, 80.0, 180.0, 80.0),
    )
    target_presentation = target_controller.ordinary_widget_host.create_widget(
        object_name="clock-target",
        model_identity="clock",
        geometry=OverlayWidgetGeometry(40.0, 120.0, 180.0, 80.0),
    )
    source_identity = id(source_presentation.item)
    target_identity = id(target_presentation.item)

    session = CustomLayoutSession()
    clock = _item("clock", "display:a", QRect(120, 80, 180, 80))
    session.add_item(clock)

    def _transfer(item, proposed, _cursor):
        item.set_current_display("display:b", monitor_route="2")
        return QRect(proposed)

    source_model = source_controller.bind_custom_layout_session(
        session,
        display_identity="display:a",
        geometry_resolver=_transfer,
    )
    target_controller.bind_custom_layout_session(
        session,
        display_identity="display:b",
        display_origin=QPoint(800, 0),
    )

    assert source_presentation.item.property("workingVisible") is True
    assert target_presentation.item.property("workingVisible") is False
    source_model.moveItem(0, 860.0, 120.0, 900.0, 150.0)

    assert source_presentation.item.property("workingVisible") is False
    assert target_presentation.item.property("workingVisible") is True
    assert (target_presentation.item.x(), target_presentation.item.y()) == (
        60.0,
        120.0,
    )
    assert id(source_presentation.item) == source_identity
    assert id(target_presentation.item) == target_identity

    session.restore_baseline()
    assert source_presentation.item.property("workingVisible") is True
    assert target_presentation.item.property("workingVisible") is False
    assert id(source_presentation.item) == source_identity
    assert id(target_presentation.item) == target_identity

    source_controller.quiesce_for_retirement()
    target_controller.quiesce_for_retirement()
    source_window.deleteLater()
    target_window.deleteLater()
    factory.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_visualizer_cross_display_transfer_rehomes_one_render_admission(
    qt_app,
    monkeypatch,
) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    source_window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=107,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    target_window = QuickDisplayWindow(
        screen_index=1,
        runtime_generation=107,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    source_controller = QuickSceneController(window=source_window, factory=factory)
    target_controller = QuickSceneController(window=target_window, factory=factory)
    monkeypatch.setattr(
        target_controller.visualizer_surface,
        "_window",
        SimpleNamespace(devicePixelRatio=lambda: 2.25),
    )
    presentation = resolve_visualizer_presentation(
        policy=get_visualizer_presentation_policy("spectrum"),
        display_size=(1920.0, 1080.0),
        outer_origin=(120.0, 90.0),
        uniform_visual_scale=1.5,
        scene_fade=0.8,
    )
    _outer_x, _outer_y, outer_width, outer_height = presentation.outer_rect

    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(120, 90, int(outer_width), int(outer_height)),
        resizable=True,
    )
    session.add_item(visualizer)
    coordinator = QuickCustomLayoutSceneCoordinator(
        session,
        visualizer_transfer_handler=lambda source, target: source.visualizer_surface.hand_to(
            target.visualizer_surface),
    )
    coordinator.register_scene("display:a", source_controller)
    coordinator.register_scene("display:b", target_controller)

    def _transfer(item, proposed, _cursor):
        item.set_current_display("display:b", monitor_route="2")
        return QRect(proposed)

    source_model = source_controller.bind_custom_layout_session(
        session,
        display_identity="display:a",
        geometry_resolver=_transfer,
    )
    target_controller.bind_custom_layout_session(
        session,
        display_identity="display:b",
        display_origin=QPoint(800, 0),
    )

    bridge = VisualizerSnapshotBridge()
    render_identity = bridge.begin_activation(
        runtime_generation=107,
        engine_generation=9,
        activation_id=13,
        mode_id="spectrum",
    )
    source_controller.visualizer_surface.bind_source(bridge, render_identity)
    source_controller.visualizer_surface.apply_presentation(presentation)
    source_item_identity = id(source_controller.visualizer_surface.item)

    source_model.moveItem(0, 860.0, 140.0, 900.0, 170.0)

    source_state = source_controller.describe_scene_state()["visualizer"]
    target_state = target_controller.describe_scene_state()["visualizer"]
    # Only the render admission rehomes. The source keeps its retained (now
    # idle) shell alive on purpose: deleting the Python-created child
    # mid-generation would invalidate unrelated Shiboken wrappers on a return
    # hop. Admission departure is proven by the cleared render identity below.
    assert source_state["instantiated"] is True
    assert source_state["render_identity"] is None
    assert target_state["instantiated"] is True
    assert target_controller.visualizer_surface.item.render_identity == render_identity
    assert target_controller.visualizer_surface.item.presentation is not None
    assert target_controller.visualizer_surface.item.presentation.dpr == pytest.approx(2.25)
    assert bridge.identity == render_identity
    assert id(target_controller.visualizer_surface.item) != source_item_identity
    target_root = target_controller.visualizer_surface.shell
    assert target_root is not None
    assert (target_root.x(), target_root.y()) == (60.0, 140.0)
    assert target_root.property("presentationActive") is True
    assert target_root.property("customLayoutWorkingVisible") is True

    session.restore_baseline()
    assert target_root.property("customLayoutWorkingVisible") is False
    source_state = source_controller.describe_scene_state()["visualizer"]
    target_state = target_controller.describe_scene_state()["visualizer"]
    assert source_state["instantiated"] is True
    # Same retention contract in the return direction: the target keeps its idle
    # shell alive; only the render admission moves back, proven by its cleared
    # render identity.
    assert target_state["instantiated"] is True
    assert target_state["render_identity"] is None
    assert source_controller.visualizer_surface.item.render_identity == render_identity
    assert source_controller.visualizer_surface.item.presentation is not None
    assert source_controller.visualizer_surface.item.presentation.dpr == pytest.approx(
        source_window.devicePixelRatio()
    )
    assert bridge.identity == render_identity
    source_root = source_controller.visualizer_surface.shell
    assert source_root is not None
    assert (source_root.x(), source_root.y()) == (120.0, 90.0)
    assert source_root.property("presentationActive") is True
    assert source_root.property("customLayoutWorkingVisible") is True

    coordinator.retire()
    source_controller.quiesce_for_retirement()
    target_controller.quiesce_for_retirement()
    source_window.deleteLater()
    target_window.deleteLater()
    factory.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_visualizer_custom_session_preserves_retained_item_and_render_identity(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=109,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    presentation = resolve_visualizer_presentation(
        policy=get_visualizer_presentation_policy("spectrum"),
        display_size=(1920.0, 1080.0),
        outer_origin=(207.0, 310.0),
        uniform_visual_scale=1.5,
        scene_fade=0.75,
    )
    outer_x, outer_y, outer_width, outer_height = presentation.outer_rect

    session = CustomLayoutSession()
    visualizer = _item(
        "spotify_visualizer",
        "display:a",
        QRect(
            100 + int(outer_x),
            200 + int(outer_y),
            int(outer_width),
            int(outer_height),
        ),
        resizable=True,
    )
    foreign_duplicate = _item(
        "spotify_visualizer",
        "display:b",
        QRect(1300, 400, int(outer_width), int(outer_height)),
        duplicate=True,
    )
    session.add_item(visualizer)
    session.add_item(foreign_duplicate)
    def _resize_wheel(item, _delta):
        rect = item.current_global_rect
        item.set_geometry(
            QRect(rect.x(), rect.y(), int(outer_width * 1.5), int(outer_height * 1.5)),
            size_payload={
                "width": int(outer_width * 1.5),
                "height": int(outer_height * 1.5),
            },
            resize_scale=1.5,
        )
        return True

    model = controller.bind_custom_layout_session(
        session,
        display_identity="display:a",
        display_origin=QPoint(100, 200),
        resize_wheel_handler=_resize_wheel,
    )
    assert controller.describe_scene_state()["visualizer"]["instantiated"] is False

    bridge = VisualizerSnapshotBridge()
    render_identity = bridge.begin_activation(
        runtime_generation=109,
        engine_generation=5,
        activation_id=7,
        mode_id="spectrum",
    )
    controller.visualizer_surface.bind_source(bridge, render_identity)
    controller.visualizer_surface.apply_presentation(presentation)
    render_item = controller.visualizer_surface.item
    render_item_identity = id(render_item)
    visualizer_root = controller.scene_root.findChild(
        QQuickItem,
        "visualizerPresentationRoot",
    )
    assert visualizer_root is not None
    root_identity = id(visualizer_root)

    assert (visualizer_root.x(), visualizer_root.y()) == (outer_x, outer_y)
    assert visualizer_root.property("presentationActive") is True
    assert visualizer_root.property("customLayoutWorkingVisible") is True
    assert render_item.presentation is presentation
    assert render_item.render_identity == render_identity

    assert model.resizeWheel(0, 120) is True
    resized_presentation = render_item.presentation
    assert resized_presentation is not None
    assert resized_presentation.uniform_visual_scale == pytest.approx(2.25)
    assert resized_presentation.viewport_extent == presentation.viewport_extent
    assert (visualizer_root.width(), visualizer_root.height()) == pytest.approx(
        (outer_width * 1.5, outer_height * 1.5)
    )
    assert id(controller.visualizer_surface.item) == render_item_identity
    assert render_item.render_identity == render_identity

    model.moveItem(
        0,
        outer_x + 80.0,
        outer_y + 45.0,
        outer_x + 100.0,
        outer_y + 65.0,
    )
    assert (visualizer_root.x(), visualizer_root.y()) == (outer_x + 80.0, outer_y + 45.0)
    assert id(controller.visualizer_surface.item) == render_item_identity
    assert id(visualizer_root) == root_identity
    moved_presentation = render_item.presentation
    assert moved_presentation is not None
    assert moved_presentation.uniform_visual_scale == pytest.approx(2.25)
    assert moved_presentation.viewport_extent == resized_presentation.viewport_extent
    assert render_item.render_identity == render_identity

    model.closeItem(0)
    assert visualizer.removed is True
    assert visualizer.current_enabled is True
    assert visualizer_root.property("presentationActive") is True
    assert visualizer_root.property("customLayoutWorkingVisible") is False
    assert id(controller.visualizer_surface.item) == render_item_identity
    assert render_item.render_identity == render_identity

    session.restore_baseline()
    controller.refresh_custom_layout_session()
    assert visualizer.current_enabled is True
    assert visualizer_root.property("customLayoutWorkingVisible") is True
    assert (visualizer_root.x(), visualizer_root.y()) == (outer_x, outer_y)
    assert id(controller.visualizer_surface.item) == render_item_identity
    assert render_item.render_identity == render_identity
    restored_presentation = render_item.presentation
    assert restored_presentation is not None
    assert restored_presentation.uniform_visual_scale == pytest.approx(1.5)
    assert restored_presentation.viewport_extent == presentation.viewport_extent

    controller.clear_custom_layout_session()
    assert visualizer_root.property("customLayoutWorkingVisible") is True
    assert id(visualizer_root) == root_identity
    assert id(controller.visualizer_surface.item) == render_item_identity

    controller.quiesce_for_retirement()
    window.deleteLater()
    factory.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
@pytest.mark.parametrize("dpr", [1.25, 1.5])
def test_visualizer_edit_outline_and_handles_sit_on_the_drawn_card(qt_app, dpr) -> None:
    """1C.4: the card is drawn on whole device pixels (R-191); Edit's outline and handles sit on it, not the record.

    The session rect's origin is a whole logical pixel that falls inside a device pixel at this DPR, so the exact
    record and the drawn card differ by a fraction of a device pixel; the frame must equal the drawn card.
    """
    from widgets.spotify_visualizer.presentation_geometry import resolve_card_drawn_rect
    from core.settings.visualizer_mode_registry import VisualizerShellPolicy

    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=111,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    policy = get_visualizer_presentation_policy("spectrum")
    assert policy.shell_policy is VisualizerShellPolicy.CARD
    origin = (207.0, 311.0)  # whole logical pixels, inside a device pixel at 125 % and 150 %
    presentation = resolve_visualizer_presentation(
        policy=policy,
        display_size=(1920.0, 1080.0),
        outer_origin=origin,
        dpr=dpr,
        uniform_visual_scale=1.37,
    )
    _x, _y, outer_width, outer_height = presentation.outer_rect
    session = CustomLayoutSession()
    session.add_item(_item(
        "spotify_visualizer",
        "display:a",
        QRect(100 + int(origin[0]), 200 + int(origin[1]), int(outer_width), int(outer_height)),
        resizable=True,
        viewport_capable=True,
        baseline_viewport_extent=tuple(presentation.viewport_extent),
    ))
    # As in the product: the Visualizer is presented before Edit opens.
    bridge = VisualizerSnapshotBridge()
    render_identity = bridge.begin_activation(
        runtime_generation=111, engine_generation=5, activation_id=9, mode_id="spectrum",
    )
    controller.visualizer_surface.bind_source(bridge, render_identity)
    controller.visualizer_surface.apply_presentation(presentation)
    model = controller.bind_custom_layout_session(
        session, display_identity="display:a", display_origin=QPoint(100, 200),
    )
    qt_app.processEvents()
    overlay = controller.scene_root.findChild(QQuickItem, "customLayoutOverlay")
    assert overlay is not None

    def frame_rect():
        frame = _quick_items_named(overlay, "customLayoutEditFrame-spotify_visualizer")[0]
        return frame, (frame.x(), frame.y(), frame.width(), frame.height())

    for step in range(2):
        record = controller.visualizer_surface.item.presentation
        assert record is not None and record.dpr == pytest.approx(dpr)
        drawn = resolve_card_drawn_rect(record)
        # The case is off the device grid: the exact record is not where the card is drawn.
        assert any(abs(a - b) > 1e-6 for a, b in zip(record.outer_rect, drawn))
        assert all(abs(v * dpr - round(v * dpr)) < 1e-6 for v in drawn)
        frame, rect = frame_rect()
        assert rect == pytest.approx(drawn, abs=1e-9)
        # The corner handles sit on the drawn card's corners.
        for corner, (cx, cy) in {
            "top_left": (drawn[0], drawn[1]),
            "bottom_right": (drawn[0] + drawn[2], drawn[1] + drawn[3]),
        }.items():
            handle = _quick_items_named(overlay, f"customLayoutResize-spotify_visualizer-{corner}")[0]
            centre = handle.mapToItem(overlay, handle.width() / 2.0, handle.height() / 2.0)
            assert (centre.x(), centre.y()) == pytest.approx((cx, cy), abs=1e-9)
        if step == 0:
            # A move goes through the session geometry; the frame follows the card it draws.
            model.moveItem(0, origin[0] + 80.0, origin[1] + 45.0, origin[0] + 90.0, origin[1] + 55.0)
            qt_app.processEvents()

    controller.clear_custom_layout_session()
    controller.quiesce_for_retirement()
    window.deleteLater()
    factory.deleteLater()
    qt_app.processEvents()


def test_quick_custom_layout_overlay_is_presentation_only() -> None:
    source = (
        ROOT / "rendering" / "quick" / "custom_layout_overlay.py"
    ).read_text(encoding="utf-8")
    qml = (
        ROOT / "rendering" / "quick" / "qml" / "CustomLayoutOverlay.qml"
    ).read_text(encoding="utf-8")

    for forbidden in (
        "QWidget",
        "QQuickWidget",
        "SettingsManager",
        "provider",
        "QQmlEngine(",
        "QQuickWindow(",
    ):
        assert forbidden not in source
    # The overlay may *receive* an injected display-transfer capability predicate
    # (it renders canTransferLeft/Right button state from it) but must never own
    # the decision -- that stays with QuickCustomLayoutOwner. Prove it is only the
    # injected callback form, never a self-derived capability computation.
    assert "display_transfer_capability" in source
    assert "CustomLayoutSessionItem" in source
    assert "item.apply_remove_action()" in source
    assert "drag.target" not in qml
    assert "sessionModel.moveItem(" in qml
    assert "sessionModel.closeItem(" in qml
    assert "sessionModel.rotateContent(editFrame.index)" in qml
    assert "contentRotationCapable" in qml
    close_block = qml[qml.index("id: closeControl"):qml.index("id: rotateContentControl")]
    assert "x: Math.max(1.0, editFrame.width - width - 10.0)" in close_block
    assert "y: Math.max(1.0, Math.min(10.0, editFrame.height - height - 1.0))" in close_block
    assert "z: 120" in close_block
    assert "width: closeControl.width * 0.484" in close_block
    assert "propagateComposedEvents: false" in close_block
    assert "onPressed: function(mouse) { mouse.accepted = true }" in close_block
    # Rotate Widget Content is the last member of Edit's bottom-right glyph row (the row places it; on a
    # Visualizer frame the row continues the card's own row from the card's geometry).
    row_block = qml[qml.index("id: editGlyphRow"):qml.index("// Passive tooltip observers")]
    assert row_block.index("id: presetControls") < row_block.index("id: rotateContentControl")
    rotate_block = row_block[row_block.index("id: rotateContentControl"):]
    assert not any(line.strip().startswith(("x:", "y:")) for line in rotate_block.splitlines())
    assert "editFrame.cardGlyphRow" in row_block and "transformOrigin: Item.BottomRight" in row_block
    assert "sessionModel.transferItem(editFrame.index, \"left\")" in qml
    assert "sessionModel.transferItem(editFrame.index, \"right\")" in qml
    assert "canTransferLeft" in qml
    assert "canTransferRight" in qml


def test_overlay_gates_content_extent_edges_per_axis_and_exposes_axes() -> None:
    session = CustomLayoutSession()
    both = _item(
        "friend_pulse",
        "display:a",
        QRect(100, 100, 610, 334),
        resizable=True,
        content_extent_axes=frozenset({"vertical", "horizontal"}),
        baseline_content_extent=(610.0, 334.0),
    )
    vertical_only = _item(
        "gmail",
        "display:a",
        QRect(0, 500, 420, 300),
        resizable=True,
        content_extent_axes=frozenset({"vertical"}),
        baseline_content_extent=(420.0, 300.0),
    )
    clock = _item("clock", "display:a", QRect(0, 0, 180, 80), resizable=True)
    session.add_item(both)
    session.add_item(vertical_only)
    session.add_item(clock)

    def _begin(item, handle, cursor):
        return True

    def _update(item, handle, cursor, finalize):
        return True

    model = CustomLayoutOverlayModel(
        session=session,
        display_identity="display:a",
        resize_begin_handler=_begin,
        resize_update_handler=_update,
    )
    role_names = {bytes(v).decode(): k for k, v in model.roleNames().items()}
    assert "contentExtentAxes" in role_names
    axes_role = role_names["contentExtentAxes"]

    def _row(widget_id: str) -> int:
        return next(
            r
            for r in range(model.rowCount())
            if model.data(model.index(r, 0), role_names["widgetId"]) == widget_id
        )

    both_row = _row("friend_pulse")
    vertical_row = _row("gmail")
    clock_row = _row("clock")

    assert sorted(model.data(model.index(both_row, 0), axes_role)) == [
        "horizontal",
        "vertical",
    ]
    assert model.data(model.index(vertical_row, 0), axes_role) == ["vertical"]
    assert model.data(model.index(clock_row, 0), axes_role) == []

    # Both-axis item accepts every side edge and corners.
    for edge in ("left", "right", "top", "bottom", "bottom_right"):
        assert model.beginResize(both_row, edge, 0.0, 0.0) is True
    # Vertical-only item accepts top/bottom, refuses left/right, keeps corners.
    assert model.beginResize(vertical_row, "top", 0.0, 0.0) is True
    assert model.beginResize(vertical_row, "bottom", 0.0, 0.0) is True
    assert model.beginResize(vertical_row, "left", 0.0, 0.0) is False
    assert model.beginResize(vertical_row, "right", 0.0, 0.0) is False
    assert model.beginResize(vertical_row, "bottom_right", 0.0, 0.0) is True
    # Uniform clock is refused every side edge but keeps corners.
    for edge in ("left", "right", "top", "bottom"):
        assert model.beginResize(clock_row, edge, 0.0, 0.0) is False
    assert model.beginResize(clock_row, "bottom_right", 0.0, 0.0) is True

@pytest.mark.qt
def test_parent_resize_and_floor_do_not_advance_child_edit_revision(qt_app) -> None:
    """Only a real normalized child edit may invalidate the child revision.

    The old model incremented this on *every* parent rect/extent broadcast.
    In QML that turned a child-content growth publication into another child
    measurement pass, which could feed the same already-grown parent again.
    """
    from rendering.custom_child_geometry import CustomChildSize

    session = CustomLayoutSession()
    child = _item("abandonment_issues", "display:revision", QRect(30, 40, 600, 330))
    session.add_item(child)
    model = CustomLayoutOverlayModel(session=session, display_identity="display:revision")
    roles = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    idx = model.index(0, 0)
    revision = model.data(idx, roles["childStateRevision"])

    child.current_global_rect = QRect(30, 40, 750, 440)
    child.current_content_extent = (750.0, 440.0)
    session.notify_item_changed(child)
    assert model.data(idx, roles["childStateRevision"]) == revision

    child.current_child_sizes["backlog_block"] = CustomChildSize(x_offset=0.125)
    session.notify_item_changed(child)
    revision += 1
    assert model.data(idx, roles["childStateRevision"]) == revision

    # Re-publishing identical child records is not a new edit either.
    session.notify_item_changed(child)
    assert model.data(idx, roles["childStateRevision"]) == revision
    child.current_child_sizes["backlog_block"] = CustomChildSize(x_offset=0.20)
    session.notify_item_changed(child)
    assert model.data(idx, roles["childStateRevision"]) == revision + 1


def test_glyph_tip_hosts_reparent_onto_their_controls_without_stacking_warnings(qt_app) -> None:
    # Each glyph tip host reparents onto its own control; a Repeater stacked it
    # after the previous host (another parent) and warned per glyph, per frame.
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(owner=owner, screen_index=0, runtime_generation=72)
    root.setWidth(800.0)
    root.setHeight(600.0)
    overlay_item = root.findChildren(QQuickItem, "customLayoutOverlay")[0]
    overlay = RetainedCustomLayoutOverlay(overlay_item)
    session = CustomLayoutSession()
    for index, widget_id in enumerate(("clock", "weather")):
        session.add_item(_item(widget_id, "display:a", QRect(20 + 300 * index, 30, 180, 80), resizable=True))
    warnings: list[str] = []
    previous = qInstallMessageHandler(
        lambda kind, _context, message: warnings.append(message) if kind != QtMsgType.QtDebugMsg else None)
    try:
        overlay.bind_session(session, display_identity="display:a")
        overlay_item.setProperty("editActive", True)
        qt_app.processEvents()
    finally:
        qInstallMessageHandler(previous)

    assert not [message for message in warnings if "stackAfter" in message]
    for widget_id in ("clock", "weather"):
        frame = _quick_items_named(overlay_item, "customLayoutEditFrame-" + widget_id)[0]
        hosts = frame.findChildren(QObject, "customLayoutGlyphTipHosts-" + widget_id)
        assert len(hosts) == 1
        count = hosts[0].property("count")
        assert count > 1
        tips = [child for child in hosts[0].children() if isinstance(child, QQuickItem)]
        assert len(tips) == count
        # Glyphs a frame does not offer (orbit, display hops) have no control.
        parents = [tip.parentItem() for tip in tips if tip.parentItem() is not None]
        assert len(parents) > 1
        assert len({id(parent) for parent in parents}) == len(parents)
    overlay.clear_session()
    del context


@pytest.mark.qt
@pytest.mark.parametrize("root_first", [True, False], ids=["root-before-edit", "root-after-edit"])
def test_the_visualizer_frame_reads_its_envelope_whichever_comes_first(qt_app, root_first) -> None:
    """1C.4: Edit's Visualizer frame reads the retained root (its envelope, glyph row and drawn card rect) through
    ``contentEnvelopeItem``. The product shows the Visualizer before Edit binds; a root created after Edit bound (a
    display move's target, a late admission) must reach the frame at its creation edge, without a model reset.
    Negative control (checked 12 Nov on the pre-change scene): root-after-edit kept the frame's envelope null."""
    window = QuickDisplayWindow(screen_index=0, runtime_generation=219, screen=qt_app.primaryScreen(),
                                policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    try:
        presentation = resolve_visualizer_presentation(policy=get_visualizer_presentation_policy("spectrum"),
                                                       display_size=(1920.0, 1080.0), outer_origin=(207.0, 310.0))
        x, y, width, height = presentation.outer_rect
        session = CustomLayoutSession()
        session.add_item(_item("spotify_visualizer", "display:a", QRect(int(x), int(y), int(width), int(height)),
                               resizable=True))
        bridge = VisualizerSnapshotBridge()
        identity = bridge.begin_activation(runtime_generation=219, engine_generation=5, activation_id=7,
                                           mode_id="spectrum")

        def admit() -> None:
            controller.visualizer_surface.bind_source(bridge, identity)
            controller.visualizer_surface.apply_presentation(presentation)

        if root_first:
            admit()
        controller.bind_custom_layout_session(session, display_identity="display:a", display_origin=QPoint(0, 0))
        qt_app.processEvents()
        frame = _quick_items_named(controller.custom_layout_overlay.item,
                                   "customLayoutEditFrame-spotify_visualizer")[0]
        if not root_first:
            assert not frame.property("contentEnvelopeItem")      # no root yet
            admit()
            qt_app.processEvents()
        root = controller.scene_root.findChild(QQuickItem, "visualizerPresentationRoot")
        assert root is not None
        assert frame.property("contentEnvelopeItem") is controller._visualizer_controls
        assert controller._visualizer_controls.property("shell") is root
        drawn = frame.property("drawnCardRect")
        assert drawn.width() > 0.0 and drawn.height() > 0.0
        controller.clear_custom_layout_session()
    finally:
        controller.quiesce_for_retirement()
        window.deleteLater()
        factory.deleteLater()
        qt_app.processEvents()
