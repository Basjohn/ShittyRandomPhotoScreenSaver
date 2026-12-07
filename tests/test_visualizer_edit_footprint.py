"""Actual accepted bar geometry and native Edit controls, not allocation chrome."""
from __future__ import annotations

import dataclasses

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt

from rendering.quick.visualizer.edit_content_envelope import resolve_edit_content_envelope
from tests.test_qtquick_extruded_spectrum import _snapshot
from tests.test_visualizer_edit_native_input import edit_scene, _mouse
from tests.test_qtquick_edit_pointer_delivery import _one


def _reveal_parent_chrome(edit, glyph):
    from PySide6.QtCore import QEventLoop, QTimer
    point = glyph.mapToItem(edit.window.contentItem(), glyph.width()/2., glyph.height()/2.)
    _mouse(edit, QEvent.MouseMove, point, Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    # qWait holds the binding bridge across threaded-Quick synchronization on
    # this runtime. Let Qt's real loop run the existing 700ms reveal instead, in
    # slices until it shows: a fixed 750 ms wait lost the race on a loaded
    # machine (7 Dec, the chunked suite beside another run). Bounded.
    import time
    loop = QEventLoop()
    deadline = time.monotonic() + 5.0
    while not (glyph.isEnabled() and glyph.opacity() > .05) and time.monotonic() < deadline:
        QTimer.singleShot(50, loop.quit)
        loop.exec()
    assert glyph.isEnabled() and glyph.opacity() > .05
    return point


@pytest.mark.qt
def test_orbit_glyph_delivers_native_drag_from_fixed_restore_adjacent_slot(edit_scene):
    from widgets.spotify_visualizer.view_orbit import view_orbit_values

    edit = edit_scene
    glyph = _one(edit.scene.scene_root, "customLayoutOrbit-spotify_visualizer")
    primary = _one(edit.scene.scene_root, "customLayoutContentEnvelope-spotify_visualizer")
    reset = _one(edit.scene.scene_root, "customLayoutRestoreSize-spotify_visualizer")
    assert glyph.isVisible()
    assert glyph.x() == pytest.approx(reset.x() + reset.width() + 6.0)
    assert glyph.y() == pytest.approx(reset.y())
    point = _reveal_parent_chrome(edit, glyph)
    before = view_orbit_values(edit.visualizer.controller.presentation_state, "extruded_spectrum")
    stage = edit.item.current_global_rect
    _mouse(edit, QEvent.MouseButtonPress, point, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    frozen = (glyph.x(), glyph.y(), edit.frame.property("orbitRect"))
    before_paint = (primary.x(), primary.y(), primary.width(), primary.height())
    edit.scene.set_visualizer_edit_content_envelope({
        "admitted": True, "orbit_admitted": True, "mode": "extruded_spectrum", "left": -60., "top": 5.,
        "right": 200., "bottom": 60., "pivot_x": 80., "pivot_y": 30.,
    })
    edit.qt_app.processEvents()
    assert (glyph.x(), glyph.y(), edit.frame.property("orbitRect")) == frozen
    # The fixed parent glyph stays beside Restore while the derived graphite
    # frame follows the new projected item. Restoring orbitRect as paint geometry
    # fails this native bar.
    assert (primary.x(), primary.y(), primary.width(), primary.height()) != before_paint
    live = edit.frame.property("liveOrbitRect")
    paint = edit.frame.property("contentEnvelopePaintRect")
    assert primary.x() == pytest.approx(paint.x())
    assert primary.y() == pytest.approx(paint.y())
    assert primary.width() == pytest.approx(max(1.0, paint.width()))
    assert primary.height() == pytest.approx(max(1.0, paint.height()))
    assert paint.x() <= live.x() and paint.y() <= live.y()
    assert paint.x() + paint.width() >= live.x() + live.width()
    assert paint.y() + paint.height() >= live.y() + live.height()
    _mouse(edit, QEvent.MouseMove, point + QPointF(24, 12), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    _mouse(edit, QEvent.MouseButtonRelease, point + QPointF(24, 12), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    assert view_orbit_values(edit.visualizer.controller.presentation_state, "extruded_spectrum") != before
    assert edit.item.current_global_rect == stage
    assert not edit.frame.property("contentOrbitDragging")
    assert edit.window.mouseGrabberItem() is None
    assert edit.settings.save_calls == 0


@pytest.mark.qt
def test_alt_left_over_overflow_content_orbits_without_stage_move(edit_scene):
    from widgets.spotify_visualizer.view_orbit import view_orbit_values

    edit = edit_scene
    edit.scene.set_visualizer_edit_content_envelope({
        "admitted": True, "orbit_admitted": True, "mode": "extruded_spectrum", "left": -80., "top": 20.,
        "right": 400., "bottom": 220., "pivot_x": 160., "pivot_y": 100.,
    })
    edit.qt_app.processEvents()
    point = edit.frame.mapToItem(edit.window.contentItem(), -40., 130.)
    before = view_orbit_values(edit.visualizer.controller.presentation_state, "extruded_spectrum")
    stage = edit.item.current_global_rect
    _mouse(edit, QEvent.MouseButtonPress, point, Qt.LeftButton, Qt.LeftButton)
    _mouse(edit, QEvent.MouseMove, point + QPointF(24, 12), Qt.NoButton, Qt.LeftButton)
    _mouse(edit, QEvent.MouseButtonRelease, point + QPointF(24, 12), Qt.LeftButton, Qt.NoButton)
    assert view_orbit_values(edit.visualizer.controller.presentation_state, "extruded_spectrum") != before
    assert edit.item.current_global_rect == stage
    assert not edit.frame.property("contentOrbitDragging")
    assert edit.window.mouseGrabberItem() is None


@pytest.mark.qt
def test_stage_alt_drag_freezes_overflow_hit_rect_while_fixed_orbit_glyph_stays_put(edit_scene):
    edit = edit_scene
    glyph = _one(edit.scene.scene_root, "customLayoutOrbit-spotify_visualizer")
    point = edit.frame.mapToItem(edit.window.contentItem(), 180.0, 130.0)
    before = (glyph.x(), glyph.y(), edit.frame.property("orbitRect"))
    _mouse(edit, QEvent.MouseButtonPress, point, Qt.LeftButton, Qt.LeftButton)
    assert edit.frame.property("orbitHitFrozen")
    edit.scene.set_visualizer_edit_content_envelope({
        "admitted": True, "orbit_admitted": True, "mode": "extruded_spectrum", "left": 30., "top": 5.,
        "right": 250., "bottom": 80., "pivot_x": 80., "pivot_y": 30.,
    })
    edit.qt_app.processEvents()
    assert (glyph.x(), glyph.y(), edit.frame.property("orbitRect")) == before
    _mouse(edit, QEvent.MouseButtonRelease, point, Qt.LeftButton, Qt.NoButton)
    assert not edit.frame.property("orbitHitFrozen")


@pytest.mark.qt
def test_retained_input_accessor_is_fenced_and_does_not_copy(qt_app):
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from widgets.spotify_visualizer.render_bridge import VisualizerRenderIdentity

    snapshot = _snapshot()
    frame = snapshot.logical
    identity = VisualizerRenderIdentity(frame.runtime_generation, frame.engine_generation,
                                       frame.activation_id, frame.mode_id)

    class _Route:                                  # the native route's retained input, the item's only source
        retained = None

        def set_update_request(self, _request):
            pass

        def sync(self, **_kwargs):
            return False

        def retained_snapshot(self, asked):
            return self.retained if asked == identity else None

    item = VisualizerRenderItem()
    item._identity = identity
    item.set_presentation(snapshot.presentation)
    assert item.retained_snapshot(identity) is None            # no route (a degraded display): nothing
    route = _Route()
    item._native_route = route
    assert item.retained_snapshot(identity) is None            # nothing retained yet
    route.retained = snapshot
    assert item.retained_snapshot(identity) is snapshot        # the route's own object, never a copy
    stale = dataclasses.replace(identity, activation_id=identity.activation_id + 1)
    assert item.retained_snapshot(stale) is None
    item._identity = stale
    assert item.retained_snapshot(stale) is None
    item._identity = identity
    item._presentation = None
    assert item.retained_snapshot(identity) is None            # a hidden card exposes nothing
    item.set_presentation(snapshot.presentation)
    item.clear_render_source()
    assert item.retained_snapshot(identity) is None


def test_fully_transparent_body_has_no_footprint_but_independent_passes_are_real():
    snapshot = _snapshot(extruded_spectrum_colouring="Bar Colours",
        extruded_spectrum_reflection=0.0, spectrum_ghosting_enabled=False,
        extruded_spectrum_shadow_enabled=False)
    style = snapshot.logical.common.style.as_dict()
    style.update(fill_color=(0, 0, 0, 0), border_color=(0, 0, 0, 0))
    logical = dataclasses.replace(snapshot.logical,
        common=dataclasses.replace(snapshot.logical.common, style=style))
    parameters = dict(logical.mode_state.parameters)
    assert resolve_edit_content_envelope("extruded_spectrum", snapshot.presentation, parameters, logical=logical) is None
    parameters["extruded_spectrum_colouring"] = "Spectral Edges"
    assert resolve_edit_content_envelope("extruded_spectrum", snapshot.presentation, parameters, logical=logical) is not None
    parameters["extruded_spectrum_colouring"] = "Bar Colours"
    parameters["extruded_spectrum_reflection"] = 0.4
    assert resolve_edit_content_envelope("extruded_spectrum", snapshot.presentation, parameters, logical=logical) is not None


@pytest.mark.qt
def test_empty_scene_has_semantically_admitted_orbit_without_fabricated_frame(edit_scene):
    from widgets.spotify_visualizer.view_orbit import view_orbit_values
    edit = edit_scene
    edit.scene.set_visualizer_edit_content_envelope({
        "admitted": False, "orbit_admitted": True, "mode": "extruded_spectrum",
    })
    edit.qt_app.processEvents()
    frame = _one(edit.scene.scene_root, "customLayoutContentEnvelope-spotify_visualizer")
    glyph = _one(edit.scene.scene_root, "customLayoutOrbit-spotify_visualizer")
    assert not frame.isVisible()
    assert glyph.isVisible()
    before = view_orbit_values(edit.visualizer.controller.presentation_state, "extruded_spectrum")
    stage = edit.item.current_global_rect
    # The compact Orbit glyph is 22px wide: click its actual hit area.
    point = _reveal_parent_chrome(edit, glyph)
    _mouse(edit, QEvent.MouseButtonPress, point, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    _mouse(edit, QEvent.MouseMove, point + QPointF(24, 12), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    _mouse(edit, QEvent.MouseButtonRelease, point + QPointF(24, 12), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    assert view_orbit_values(edit.visualizer.controller.presentation_state, "extruded_spectrum") != before
    assert edit.item.current_global_rect == stage
    assert edit.settings.save_calls == 0


@pytest.mark.qt
def test_empty_audio_scene_shows_projected_3d_cage_without_claiming_mesh_reach(edit_scene):
    edit = edit_scene
    points = (
        (35, 40), (265, 40), (265, 185), (35, 185),
        (90, 20), (320, 20), (320, 165), (90, 165),
    )
    assert edit.scene.set_visualizer_edit_content_envelope({
        "admitted": False, "cage_admitted": True,
        "orbit_admitted": True, "mode": "extruded_spectrum",
        "cage_points": tuple({"x": float(x), "y": float(y)} for x, y in points),
        "north_x": 190.0, "north_y": 90.0, "north_angle": 0.0,
    })
    edit.qt_app.processEvents()
    frame = _one(edit.scene.scene_root, "customLayoutContentEnvelope-spotify_visualizer")
    assert frame.isVisible(), "3D structural cage must not depend on audio footprint admission"
    parent = frame.parentItem()
    assert parent.property("hasContentCage") is True
    assert parent.property("hasContentEnvelope") is False
