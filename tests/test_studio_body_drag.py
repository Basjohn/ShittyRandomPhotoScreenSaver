"""Neon Lake's Studio: the Sun or Moon is dragged itself on the preview, and lands under the pointer.

The picks run on the production framed camera; the last test sends real mouse events to the hidden Studio window.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.test_neon_lake_studio import (  # noqa: F401  (fixtures)
    LightAdapter, MODE, PREFIX, _no_open_studio, _surfaces, dialog_tab, no_gl_checks, settings_manager, spec,
)
from ui.studio.shockwave_grid_adapter import BODY, BODY_AXES, BODY_SIZE, body_handles, canonical, owned_keys, place_body

GEOMETRY = ((900.0, 560.0), (900.0, 560.0), ())


def _open_live(tab, adapter):
    """Open the Studio on a hidden surface and pump until its viewport has drawn a frame. The wait is bounded by time,
    not by a frame count: how many pumps the first frame needs depends on the graphics backend's start-up."""
    import time
    from ui.studio.settings_link import open_mode_studio
    surfaces = []
    controller = open_mode_studio(tab, MODE, adapter=adapter, surface_factory=_surfaces(surfaces))
    surface = surfaces[0]
    deadline = time.monotonic() + 60.0
    while controller.bridge.viewportStatus == "preparing" and time.monotonic() < deadline:
        surface.pump()
    assert controller.bridge.viewportStatus == "live", controller.bridge.viewportError
    return controller, surface


def _scene(time=0.0, **changes):
    values = {key: canonical(key) for key in owned_keys()}
    values.update({PREFIX + key: value for key, value in {"sun_enabled": True, **changes}.items()})
    return SimpleNamespace(mode_state=SimpleNamespace(parameters=values, animation_time=time)), values


def _handle(frame, values):
    handles = body_handles(frame, values, GEOMETRY)["handles"]
    assert [h["id"] for h in handles] == [BODY]
    return handles[0]


@pytest.mark.parametrize("pose", [{}, {"turn": 0.12, "tilt": 0.1}, {"turn": -0.1, "camera_fov": 50.0}])
@pytest.mark.parametrize("orbit", [{}, {"sun_orbit_enabled": True, "sun_orbit_speed": 0.01}])
def test_the_body_lands_under_the_pointer_and_keeps_its_size(pose, orbit):
    frame, values = _scene(time=3.0, sun_size=0.2, **pose, **orbit)
    before = None
    for point in ((250.0, 120.0), (450.0, 90.0), (640.0, 200.0)):
        placed = place_body(frame, values, point, GEOMETRY)
        for key in placed:
            control = spec().control(key)
            assert control.low <= placed[key] <= control.high
        handle = _handle(frame, {**values, **placed})
        assert not handle["away"]
        assert (handle["x"], handle["y"]) == (pytest.approx(point[0], abs=0.5), pytest.approx(point[1], abs=0.5))
        # The disc keeps its apparent size wherever it goes (a lens stretches it a little toward the corners).
        before = before or handle["radius"]
        assert handle["radius"] == pytest.approx(before, rel=0.12)


def test_a_drag_out_and_back_ends_where_it_began():
    """Placed from the values the drag began with, an excursion past the sliders' ranges leaves nothing behind."""
    frame, values = _scene(sun_size=0.2)
    point = (420.0, 150.0)
    first = {**values, **place_body(frame, values, point, GEOMETRY)}
    home = _handle(frame, first)
    back = place_body(frame, first, (home["x"], home["y"]), GEOMETRY)
    assert all(back[key] == pytest.approx(first[key], abs=1e-3) for key in BODY_AXES)
    assert back[BODY_SIZE] == first[BODY_SIZE]


def test_a_drag_past_the_ranges_and_back_gives_the_size_back():
    """Where a slider's range ends first the body stands nearer and Size makes up for it; back inside, Size is its own."""
    frame, values = _scene(sun_size=0.2, sun_z=-5.5)
    sizes = {point: place_body(frame, values, point, GEOMETRY)[BODY_SIZE]
             for point in ((450.0, 150.0), (900.0, 0.0), (0.0, 0.0), (900.0, 300.0))}
    home = _handle(frame, values)
    assert any(size != pytest.approx(0.2) for size in sizes.values()), "no place here was past a range"
    assert place_body(frame, values, (home["x"], home["y"]), GEOMETRY)[BODY_SIZE] == 0.2


@pytest.mark.parametrize("turn", [-0.5, 0.0, 0.5])
def test_every_pointer_place_stays_within_the_sliders(turn):
    frame, values = _scene(turn=turn)
    for point in ((-40.0, -40.0), (0.0, 560.0), (900.0, 0.0), (2000.0, 900.0), (450.0, 280.0)):
        for key, value in place_body(frame, values, point, GEOMETRY).items():
            assert spec().control(key).low <= value <= spec().control(key).high


def test_a_body_out_of_view_waits_at_the_edge_and_an_off_body_has_no_handle():
    frame, values = _scene(sun_x=-2.0, sun_z=1.5, turn=0.4)
    handle = _handle(frame, values)
    assert handle["away"] and 0.0 <= handle["x"] <= 900.0 and 0.0 <= handle["y"] <= 560.0
    frame, values = _scene(sun_enabled=False)
    assert body_handles(frame, values, GEOMETRY)["handles"] == []


def test_dragging_the_body_in_the_studio_is_one_saved_edit(qt_app, dialog_tab, no_gl_checks):  # noqa: F811
    from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent
    from tests.test_waveform_studio_editors import _named
    _dialog, tab = dialog_tab()
    controller, surface = _open_live(tab, LightAdapter())
    bridge, clock = controller.bridge, [1000]

    def send(kind, pos):
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
        buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
        event = QMouseEvent(kind, pos, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier)
        clock[0] += 16
        event.setTimestamp(clock[0])
        QCoreApplication.sendEvent(surface.window, event)

    def on_screen():
        items = _named(surface, "sceneHandle")
        assert len(items) == 1
        return items[0].mapToScene(QPointF(items[0].width() / 2.0, items[0].height() / 2.0))

    try:
        bridge.commitValue(PREFIX + "sun_enabled", 0, True)
        bridge.setWorkspace("land")
        surface.pump(3)
        assert not _named(surface, "sceneHandle"), "the handle belongs to Sky & Light"
        bridge.setWorkspace("sky")
        surface.pump(3)
        before = {key: controller.session.values[key] for key in BODY_AXES}
        view = controller.evaluation_values()[PREFIX + "turn"]

        def drag(grip, by):
            """The handle's centre after a held drag of ``by`` px that grabbed it ``grip`` px off centre."""
            grabbed = on_screen() + grip
            send(QEvent.Type.MouseButtonPress, grabbed)
            for step in range(1, 9):
                send(QEvent.Type.MouseMove, grabbed + by * (step / 8.0))
                surface.pump()
            surface.pump(2)
            assert controller.session.gesture_active
            held = on_screen()
            send(QEvent.Type.MouseButtonRelease, grabbed + by)
            surface.pump(2)
            assert not controller.session.gesture_active
            return held, grabbed + by

        # Out of view it waits at the edge, where a press reaches it; the pointer fetches it by its middle.
        assert bridge.handles["handles"][0]["away"]
        held, pointer = drag(QPointF(5.0, 4.0), QPointF(-72.0, 40.0))
        assert not bridge.handles["handles"][0]["away"]
        assert (held.x(), held.y()) == (pytest.approx(pointer.x(), abs=1.5), pytest.approx(pointer.y(), abs=1.5))
        # In view it keeps its place under the pointer, wherever on the disc it was grabbed.
        start = on_screen()
        held, _pointer = drag(QPointF(5.0, 4.0), QPointF(-90.0, 24.0))
        moved = held - start
        assert (moved.x(), moved.y()) == (pytest.approx(-90.0, abs=1.5), pytest.approx(24.0, abs=1.5))
        assert {key: controller.session.values[key] for key in BODY_AXES} != before
        assert "Move" in controller.session.undo_label
        assert controller.evaluation_values()[PREFIX + "turn"] == view, "the camera stayed where it was"
        controller.session.undo()
        controller.session.undo()
        assert {key: controller.session.values[key] for key in BODY_AXES} == before, "each drag was one edit"
        # Esc takes the drag in hand back, and the pointer moves nothing more until it presses again.
        start = on_screen()
        send(QEvent.Type.MouseButtonPress, start)
        send(QEvent.Type.MouseMove, start + QPointF(-30.0, 10.0))
        surface.pump(2)
        assert {key: controller.session.values[key] for key in BODY_AXES} != before
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QCoreApplication.sendEvent(surface.window, QKeyEvent(kind, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
        send(QEvent.Type.MouseMove, start + QPointF(-60.0, 20.0))
        surface.pump(2)
        send(QEvent.Type.MouseButtonRelease, start + QPointF(-60.0, 20.0))
        surface.pump(2)
        assert {key: controller.session.values[key] for key in BODY_AXES} == before
        assert not controller.session.gesture_active and controller.state == "presented"
        # The brush takes the whole preview while it paints.
        bridge.setBrushActive(True)
        surface.pump(2)
        assert not _named(surface, "sceneHandle")
    finally:
        controller.close()
