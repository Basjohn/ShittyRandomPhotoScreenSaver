"""Qt-free contract for EB's physical camera and per-pass eye ownership.

Run on a machine without Qt using a test runner with --noconftest, after the
simulator's dependency-light package bootstrap (see eb_simulation_support).
Native GPU render, Windows gesture and operator visual acceptance are separate.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from tools.visualizer_replay.eb_simulation_support import simulation_module
simulation_module()
from rendering.gl_programs.extruded_bubble_scene import ORBIT_DISTANCE, ORBIT_PIVOT, physical_camera
from tests._eb_program_source import program_source


ROOT = Path(__file__).resolve().parents[1]


def _camera_point(pose, point):
    _axes, wtv, eye, _tan, _projection = pose
    return np.asarray(wtv).reshape(3, 3).T @ (np.asarray(point) - np.asarray(eye))


def test_default_physical_camera_frames_the_fixed_tank_at_reference_depth():
    from core.constants.extruded_bubble_world import WORLD_CENTER

    pose = physical_camera(0.0, 0.0, 16 / 9)
    # The former eye at the tank origin looked toward an unrelated forward
    # pivot: the ordinary source stream was behind/below the framed viewport.
    assert _camera_point(pose, WORLD_CENTER) == pytest.approx((0., 0., -ORBIT_DISTANCE))
    assert pose[4][8] == pose[4][9] == 0.0
    assert _camera_point(pose, ORBIT_PIVOT)[2] == pytest.approx(-ORBIT_DISTANCE)


@pytest.mark.parametrize('pan_x,pan_y', [(0.2, 0.0), (0.0, -0.2), (0.2, -0.2)])
def test_pan_translates_eye_not_orientation_fov_or_world(pan_x, pan_y):
    original = physical_camera(0.0, 0.0, 16 / 9)
    panned = physical_camera(0.0, 0.0, 16 / 9, pan_x=pan_x, pan_y=pan_y)
    assert panned[:2] == original[:2]
    assert panned[3:] == original[3:]
    assert panned[2] != original[2]


def test_dolly_preserves_fov_and_moves_eye_depth():
    far = physical_camera(0, 0, 16 / 9, scale=0.5)
    near = physical_camera(0, 0, 16 / 9, scale=2.0)
    assert near[:2] == far[:2]
    assert near[3:] == far[3:]
    assert math.dist(near[2], ORBIT_PIVOT) == pytest.approx(ORBIT_DISTANCE / 2)
    # Dolly stops at the legal tank clearance; the lens remains unchanged.
    from core.settings.extruded_bubble_camera import CAMERA_CLEARANCE
    from core.constants.extruded_bubble_world import WORLD_HALF
    assert all(abs(p) <= h-CAMERA_CLEARANCE for p,h in zip(far[2], WORLD_HALF))
    assert math.dist(far[2], ORBIT_PIVOT) > math.dist(near[2], ORBIT_PIVOT)


def test_orbit_changes_eye_and_axes_while_preserving_fixed_world_pivot():
    a = physical_camera(0, 0, 16 / 9)
    b = physical_camera(0.3, 0.02, 16 / 9)  # both complete orbits fit the inner box
    assert a[0] != b[0] and a[2] != b[2]
    assert math.dist(a[2], ORBIT_PIVOT) == pytest.approx(ORBIT_DISTANCE)
    assert math.dist(b[2], ORBIT_PIVOT) == pytest.approx(ORBIT_DISTANCE)
    for pose in (a, b):
        assert _camera_point(pose, ORBIT_PIVOT) == pytest.approx((0, 0, -ORBIT_DISTANCE))


def test_camera_pan_moves_near_more_than_far():
    a = physical_camera(0, 0, 16 / 9)
    b = physical_camera(0, 0, 16 / 9, pan_x=0.1)
    for depth in (6., 24.):
        # Camera translation at reference depth yields depth-dependent movement.
        world = tuple(a[2][i] - a[0][6+i] * depth for i in range(3))
        a_view, b_view = _camera_point(a, world), _camera_point(b, world)
        delta = (b_view[0] / -b_view[2] - a_view[0] / -a_view[2]) / a[3][0]
        assert delta > 0
        if depth == 6.:
            near_delta = abs(delta)
        else:
            assert near_delta > abs(delta) * 3.0


def test_all_render_pass_world_positions_use_same_physical_eye():
    shader = program_source()
    # The native route draws the scene (N5): its values module assembles the camera and the lens terms, and the
    # implementation module holds the terms every program reads (``_common``, ``_glass``, ``LENS_SHIFT``).
    terms = (ROOT / 'rendering/quick/visualizer/implementations/extruded_bubble.py').read_text()
    values = (ROOT / 'rendering/native/extruded_bubble_values.py').read_text()
    owner = terms + values
    scene = (ROOT / 'rendering/gl_programs/extruded_bubble_scene.py').read_text()
    # The renderer's camera is the scene's one assembly of the physical camera (N0.4: the logical side builds it too).
    assert 'parameter_camera(parameters, card_w / card_h' in values and 'return physical_camera(' in scene
    assert 'camera_look_pan' not in owner
    assert 'lens_shift(' not in owner
    assert '"uEye": _floats(eye)' in terms and '"uEye": _floats(eye)' in values
    assert 'uWorldToView * (aSphere.xyz - uEye)' in shader
    assert 'uWorldToView * (world[i].xyz - uEye)' in shader
    assert 'uWorldToView * (centre - uEye)' in shader
    assert 'toView * (aPoint.xyz - uEye)' in shader
    assert 'uWorldToView * (p - uEye)' in shader
    # Full-screen passes march from the physical eye.
    eye_origin = 'vec3 rayOrigin = uEye + uViewToWorld * framedRayOrigin(vNdc, uTan);'
    assert shader.count(eye_origin) >= 2  # water and shaft mains
    assert 'vec3 p = rayOrigin + ray * s;' in shader
    assert 'vec3 p = rayOrigin + ray*s;' in shader
    # The surface hit is measured from the physical eye (the divisor is floored against a grazing ray).
    assert 'float distance_ = (SURFACE_Y - rayOrigin.y) / max(ray.y, 0.015);' in shader
    assert 'vec2 hit = rayOrigin.xz + (ray * distance_).xz;' in shader
    assert 'near_coc, near_max = 22.0 * card_optical / 941.0, eb._near_spread(card_optical)' in values  # the glass's, on the card
    assert '"uNearCoc": near_coc' in values and '"uNearMax": near_max' in values
    # The product's lens shift is zero; the owner's one constant (a proof sets it on both routes) is all it reads.
    assert 'LENS_SHIFT: tuple[float, float] = (0.0, 0.0)' in terms
    assert 'shift = tuple(float(v) for v in eb.LENS_SHIFT)' in values


def test_pan_follow_screen_pointer_sign_is_not_inverted_again():
    # Scene Pan is screen-normalised with Y down: a positive pan X/Y MUST carry
    # the visible world right/down (the gestures' own direction is
    # view_orbit.scene_pan_delta's, one owner). The previous physical-camera
    # candidate accidentally negated X (and its initial implementation Y).
    original = physical_camera(0, 0, 16/9)
    panned = physical_camera(0, 0, 16/9, pan_x=0.1, pan_y=0.1)
    world = (0, 0, -10)
    before = _camera_point(original, world)
    after = _camera_point(panned, world)
    assert after[0]/-after[2] > before[0]/-before[2]
    assert after[1]/-after[2] < before[1]/-before[2]  # negative NDC Y = down
