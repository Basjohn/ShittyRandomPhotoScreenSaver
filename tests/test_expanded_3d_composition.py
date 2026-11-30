"""Expanded 3D composition keeps ordinary geometry and native bar coordinates intact."""
import dataclasses
import itertools
from types import SimpleNamespace

import pytest

from rendering.gl_programs.extruded_spectrum_program import (
    EXTRUDED_CEILING, EXTRUDED_FULLSCREEN_GROUND_HEIGHT, extruded_fullscreen_fit, extruded_project,
)
from rendering.native import extruded_spectrum_values as native
from rendering.quick.visualizer.implementations.extruded_spectrum import extruded_fit_memo, extruded_scene
from rendering.quick.visualizer.implementations.sphere_voxel import SPHERE_MAX_SIZE_PULSE, sphere_pixel_geometry
from tests.test_qtquick_extruded_spectrum import _snapshot


@pytest.mark.parametrize('aspect', [0.6, 1.0, 1.78, 3.0])
@pytest.mark.parametrize('tilt,turn,reflection', [(0, 0, 0), (0.6, -0.8, 0), (0.4, 0.7, 0.5)])
def test_expanded_fit_centres_and_uniformly_enlarges_projected_scene(aspect, tilt, turn, reflection):
    half, depth = 1.2, 0.45
    scale, floor, offset = extruded_fullscreen_fit(half, depth, tilt, reflection, aspect, turn)
    heights = (-EXTRUDED_CEILING, 0, EXTRUDED_CEILING) if reflection else (0, EXTRUDED_CEILING)
    points = [extruded_project((x, y, z), tilt, turn) for x in (-half, half)
              for y in heights for z in (-depth, 0)]
    xs = [offset + scale*p[0] for p in points]
    ys = [floor + scale*p[1] for p in points]
    assert (min(xs) + max(xs)) / 2 == pytest.approx(0)
    if reflection:
        ground = extruded_project((0.0, 0.0, 0.0), tilt, turn)
        assert ground[1] != pytest.approx(0.0)  # orbit projects the ground around the scene pivot
        assert floor + scale * ground[1] == pytest.approx(EXTRUDED_FULLSCREEN_GROUND_HEIGHT)
        assert floor + scale * ground[1] < 0.5
    else:
        assert (min(ys) + max(ys)) / 2 == pytest.approx(0.5)
    assert max((max(xs)-min(xs))/aspect, max(ys)-min(ys)) > 1.0
    assert (max(xs)-min(xs)) / (max(ys)-min(ys)) == pytest.approx(
        (max(p[0] for p in points)-min(p[0] for p in points)) /
        (max(p[1] for p in points)-min(p[1] for p in points)))


def test_sphere_expanded_body_fits_at_peak_and_ordinary_restores():
    p = SimpleNamespace(content_rect=(10, 20, 800, 400), outer_rect=(4, 5, 812, 430), expanded_display=False)
    ordinary = sphere_pixel_geometry(p)
    p.expanded_display = True
    expanded = sphere_pixel_geometry(p)
    assert expanded[:2] == ordinary[:2]
    assert expanded[2] > 0 and expanded[2] != ordinary[2]
    assert 2 * expanded[2] * (1 + SPHERE_MAX_SIZE_PULSE) < 400
    p.expanded_display = False
    assert sphere_pixel_geometry(p) == ordinary


def test_sphere_peak_voxel_corners_fit_under_camera_orbit():
    from rendering.gl_programs.scene3d import scene3d_sphere_item_position
    from rendering.quick.visualizer.implementations.sphere_voxel_geometry import (
        VOXEL_HALF_EXTENT, build_voxel_shell_instances,
    )

    p = SimpleNamespace(content_rect=(0, 0, 800, 400), outer_rect=(0, 0, 800, 400), expanded_display=True)
    geometry = sphere_pixel_geometry(p)
    old = (geometry[0], geometry[1], 400 * 0.48 / (1 + SPHERE_MAX_SIZE_PULSE))
    old_max = 0.0
    for cx, cy, cz, seed, _ in build_voxel_shell_instances().reshape(-1, 5):
        half = VOXEL_HALF_EXTENT * (1 + (float(seed) - 0.5) * 0.18) * (1 + 0.28 * SPHERE_MAX_SIZE_PULSE)
        for corner in itertools.product((-1, 1), repeat=3):
            point = tuple(float(c) * (1 + SPHERE_MAX_SIZE_PULSE) + half * v
                          for c, v in zip((cx, cy, cz), corner))
            for view in ((0, 0), (0.7, 0.4), (-1.2, -0.8)):
                x, y = scene3d_sphere_item_position(point, geometry, 1.0, view)
                assert abs(x - geometry[0]) <= 0.48 * 400 + 1e-6
                assert abs(y - geometry[1]) <= 0.48 * 400 + 1e-6
                ox, oy = scene3d_sphere_item_position(point, old, 1.0, view)
                old_max = max(old_max, abs(ox - old[0]), abs(oy - old[1]))
    assert old_max > 0.5 * 400  # the former pulse-only radius visibly clips the core body


def test_native_expanded_geometry_fit_and_cache_restoration():
    snapshot = _snapshot(extruded_spectrum_turn=0.7, extruded_spectrum_reflection=0.6)
    expanded = dataclasses.replace(snapshot.presentation, expanded_display=True)
    ordinary_geometry = native.card_geometry(snapshot.presentation)
    geometry = native.card_geometry(expanded)
    assert not ordinary_geometry['expanded_display'] and geometry['expanded_display']
    params = snapshot.logical.mode_state.parameters
    count = snapshot.logical.common.bar_count
    ordinary = native._scene_terms(params, native._scene_key(ordinary_geometry), count)
    actual = native._scene_terms(params, native._scene_key(geometry), count)
    layout, field, centre, *_ = actual['scene']
    assert actual['first'] == pytest.approx(ordinary['first'])
    assert actual['step'] == pytest.approx(ordinary['step'])
    assert actual['scene'][-1] != ordinary['scene'][-1]
    expected_first = (layout.bars_left + 0.5*layout.bar_width - (layout.bars_left + 0.5*layout.bar_span))/field[3]
    assert actual['first'] == pytest.approx(expected_first)
    assert centre != pytest.approx(ordinary['scene'][2])
    fill, border = native.style_colours(snapshot.logical)
    settings = native.settings_values(params, geometry, count, fill, border)
    assert settings[native.member_name('uCentre')][0] == pytest.approx(centre)
    assert settings[native.member_name('uFit')] == pytest.approx(actual['scene'][-1])
    from rendering.quick.visualizer.framed_view import drawn_card_frame
    drawn = drawn_card_frame(snapshot.presentation)
    frame = SimpleNamespace(snapshot=snapshot, logical_content_rect=drawn.logical_content_rect)
    memo = extruded_fit_memo()
    before = extruded_scene(frame, memo)
    changed_frame = SimpleNamespace(snapshot=dataclasses.replace(snapshot, presentation=expanded),
                                    logical_content_rect=frame.logical_content_rect)
    assert extruded_scene(changed_frame, memo)[-1] != before[-1]
    assert extruded_scene(frame, memo) == before

