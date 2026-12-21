"""Waveform's camera goes all the way round its ribbons (operator, 21 Dec): the front is as it was, the back is the
front mirrored, and between them the ribbons' ends, the mist and what the music hears change without a jump."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from core.settings import framed_camera as fc
from core.settings.waveform_ribbon_camera import DEPTH_KEY, FAR, FULL_TURN, RAISE_KEY
from core.waveform_ribbon_scene import SPEC
from core.waveform_ribbon_view import (FRONT_YAW, heard_view, mist_away, physical_view, ribbon_ends, visible_span,
                                       visible_top)
from tests.test_waveform_ribbon_camera import camera

MODE = 'waveform_ribbon'
TURN = SPEC.key('turn')


def turned(degrees, **values):
    return camera(turn=degrees/math.degrees(SPEC.yaw_span), **values)


def back_and_eye(parameters, aspect=1.6):
    view, _, eye, _ = physical_view(parameters, aspect)
    return view[2, :3], eye


@pytest.mark.parametrize('degrees', (0., 12., -20., 35., -35.))
@pytest.mark.parametrize('raised', (0., 60.))
def test_from_the_front_nothing_is_changed(degrees, raised):
    values = {**turned(degrees), RAISE_KEY: raised}
    back, eye = back_and_eye(values)
    begin, gone, light = ribbon_ends(back, eye)
    assert light == 1. and begin > 10*FAR and gone > begin
    away = mist_away(back)
    assert away == pytest.approx((0., -1.), abs=1e-12)
    view, projection, _, _ = physical_view(values, 1.6)
    heard = heard_view(values, 1.6)
    np.testing.assert_allclose(heard[0], view, atol=1e-9)
    np.testing.assert_array_equal(heard[1], projection)


@pytest.mark.parametrize('degrees', (0., 10., 35., 60., 85.))
def test_the_back_is_the_front_mirrored(degrees):
    front, behind = turned(degrees), turned(180.-degrees)
    assert visible_span(behind, 1.6) == pytest.approx(visible_span(front, 1.6), abs=1e-6)
    assert visible_top(behind, 1.6) == pytest.approx(visible_top(front, 1.6), abs=1e-6)
    (front_back, front_eye), (back_back, back_eye) = back_and_eye(front), back_and_eye(behind)
    assert ribbon_ends(back_back, back_eye) == pytest.approx(ribbon_ends(front_back, front_eye), rel=1e-6)
    x, z = mist_away(front_back)
    assert mist_away(back_back) == pytest.approx((x, -z), abs=1e-9)


def _yaw(degrees, aspect):
    from core.waveform_ribbon_view import SPEC

    _, _, eye, _ = physical_view({**turned(degrees), RAISE_KEY: 60.}, aspect)
    return np.degrees(np.arctan2(eye[0]-SPEC.pivot[0], eye[2]-SPEC.pivot[2]))


def _climb(degrees, aspect):
    """How far the ribbons' line rises across the frame, in shares of its half height."""
    from core.waveform_ribbon_view import SPEC

    view, projection, _, _ = physical_view({**turned(degrees), RAISE_KEY: 60.}, aspect)
    ends = (projection@view@np.array([[x, SPEC.pivot[1], SPEC.pivot[2], 1.] for x in (-1., 1.)]).T).T
    ends = ends[:, :2]/ends[:, 3:]
    return abs((ends[1, 1]-ends[0, 1])/(ends[1, 0]-ends[0, 0]))


@pytest.mark.parametrize('aspect', (2.4, 4.56, 8.66))
def test_a_wide_card_keeps_the_ribbons_in_frame_and_the_orbit_whole(aspect):
    for degrees in (8., 20., -20., 30.):
        # It was aspect/(16/9) times the 16:9 card's; what is left over keeps the orbit's speed even.
        assert _climb(degrees, aspect) <= _climb(degrees, 16/9)*min(1.25, .9*aspect*9/16)
        assert np.sign(_yaw(degrees, aspect)) == np.sign(_yaw(degrees, 16/9))
    way_round = np.unwrap([np.radians(_yaw(d, aspect)) for d in np.arange(-180., 180., .5)])
    steps = np.degrees(np.diff(way_round))*np.sign(way_round[-1]-way_round[0])
    assert steps.min() > 0. and steps.max() < 1.                          # onward always, never twice as fast
    assert _yaw(150., aspect) == pytest.approx(180.-_yaw(30., aspect), abs=1e-6)
    assert _yaw(90., aspect) == pytest.approx(_yaw(90., 16/9), abs=1e-6)


@pytest.mark.parametrize('degrees, aspect', ((0., 8.66), (25., 16/9), (25., .75)))
def test_a_square_view_and_a_narrower_card_keep_their_pose(degrees, aspect):
    from core.waveform_ribbon_view import wide_card_pose

    axes, eye = (.9, 0., -.4, 0., 1., 0., 0. if not degrees else .4, 0., .9), (1., 2., 3.)
    assert wide_card_pose(axes, eye, aspect) == (axes, eye)


def test_what_the_music_hears_is_bounded_and_never_jumps_on_the_way_round():
    spans = np.array([visible_span(turned(d), 1.6) for d in np.arange(-180., 180.1, .5)])
    front = np.array([visible_span(turned(d), 1.6) for d in np.arange(-35., 35.1, .5)])
    assert spans[:, 0].min() >= front[:, 0].min()-1e-6 and spans[:, 1].max() <= front[:, 1].max()+1e-6
    step = np.abs(np.diff(front, axis=0)).max()
    # Right at the end-on view its side changes hands: the two sides' spans mirror each other.
    jumps = np.abs(np.diff(spans, axis=0)).max(axis=1)
    middle = np.abs(np.abs(np.arange(-180., 180., .5)+.25)-90.) < .5
    assert jumps[~middle].max() <= step*1.01
    np.testing.assert_allclose(np.sort(np.abs(visible_span(turned(89.9), 1.6))),
                               np.sort(np.abs(visible_span(turned(-89.9), 1.6))), atol=1e-6)


@pytest.mark.parametrize('scale', (.25, 1., 4.))
@pytest.mark.parametrize('depth', (0., 1.))
def test_along_the_ribbons_they_are_gone_before_the_camera_and_before_the_far_plane(scale, depth):
    for degrees in (84., 90., 96., -90.):
        back, eye = back_and_eye({**turned(degrees, scene_scale=scale), DEPTH_KEY: depth})
        begin, gone, light = ribbon_ends(back, eye)
        assert 0. < begin < gone and 0. < light < .5
        assert abs(eye[0])+gone < FAR
        assert gone < abs(eye[0]) or gone < 12.             # the camera brought right up to them stands among them


def test_ends_light_and_mist_change_smoothly_all_the_way_round():
    ends, away = [], []
    for degrees in np.arange(0., 360.1, .25):
        back, eye = back_and_eye(turned(degrees))
        begin, gone, light = ribbon_ends(back, eye)
        ends.append((1./gone, light)); away.append(mist_away(back))
    assert np.abs(np.diff(np.array(ends)[:, 1])).max() < .02
    assert np.abs(np.diff(np.array(ends)[:, 0])).max() < .002
    assert np.abs(np.diff(np.array(away), axis=0)).max() < .01
    np.testing.assert_allclose(np.linalg.norm(away, axis=1), 1.)


def _host(**values):
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    host = SimpleNamespace()
    keys = {f'{MODE}_auto_rotate': True, f'{MODE}_auto_rotate_after': 20., f'{MODE}_auto_rotate_speed': 6.,
            f'{MODE}_auto_rotate_width': 35., **camera(), **values}
    apply_presentation_vis_mode_kwargs(host, keys)
    return host


def _swing(host, seconds):
    from widgets.spotify_visualizer.view_orbit import arm_view_auto_rotate, auto_rotate_turn
    record = arm_view_auto_rotate(host, MODE, 0., immediate=True)
    return np.degrees([auto_rotate_turn(record, TURN, t)*SPEC.yaw_span for t in seconds])


def test_auto_orbit_swings_its_width_and_goes_all_the_way_round_at_180():
    seconds = np.arange(0., 60., .05)
    swing = _swing(_host(), seconds)
    assert swing.min() == pytest.approx(-35., abs=.05) and swing.max() == pytest.approx(35., abs=.05)
    assert np.abs(np.diff(swing)).max()/.05 == pytest.approx(6., rel=.02)           # degrees a second, as it says
    round_ = _swing(_host(**{f'{MODE}_auto_rotate_width': 180.}), seconds)
    assert np.unwrap(np.radians(round_))[-1] == pytest.approx(math.radians(6.*seconds[-1]), rel=1e-6)


def test_auto_orbit_starts_where_the_view_stands_even_behind():
    behind = 170./math.degrees(SPEC.yaw_span)
    swing = _swing(_host(**{TURN: behind}), np.arange(0., 60., .05))
    assert swing[0] == pytest.approx(170., abs=1e-6)
    path = np.degrees(np.unwrap(np.radians(swing)))
    assert np.abs(np.diff(path)).max() < .5
    assert path.min() == pytest.approx(135., abs=.05) and path.max() == pytest.approx(205., abs=.05)


def test_the_studio_drags_past_the_back():
    from ui.studio.controller import StudioController
    from ui.studio.framed import camera_navigation
    nav, poses = camera_navigation(MODE, MODE+'_'), {TURN: FULL_TURN-.01, SPEC.key('tilt'): 0.}
    host = SimpleNamespace(navigation=lambda: nav, evaluation_values=lambda: poses,
                           set_pose=lambda key, value: poses.__setitem__(key, value))
    host._nudge = lambda axis, delta: StudioController._nudge(host, axis, delta)
    StudioController.orbit_by(host, 9., 0.)
    assert -FULL_TURN < poses[TURN] < -.9*FULL_TURN
    before = poses[TURN]
    StudioController.orbit_by(host, 900., 0.)                # the whole viewport drags it once round
    assert poses[TURN] == pytest.approx(before, abs=1e-9)


def test_stored_turns_keep_their_unit():
    eye = fc.grounded_orbit_eye(SPEC, 80., 1.)
    assert math.degrees(math.atan2(eye[0], eye[2])) == pytest.approx(35.) == math.degrees(FRONT_YAW)


def _shifted(degrees, **values):
    return {**turned(degrees, **values), RAISE_KEY: 60., SPEC.key('camera_shift'): .2}


def _moved(parameters):
    """How far Frame Shift moves what stands at the pivot (clip space: 2 is the frame's height)."""
    def seen(values):
        view, projection, _eye, _lens = physical_view(values, 1.5)
        clip = projection @ view @ np.array((*SPEC.pivot, 1.))
        return clip[:2] / clip[3]
    return seen(parameters) - seen({**parameters, SPEC.key('camera_shift'): 0., SPEC.key('scene_pan_y'): 0.})


def test_a_shifted_frame_turns_about_the_scene_not_about_the_ribbons():
    """Frame Shift leaves room before the ribbons for what they throw on the floor. Looking down from behind, that is
    above them: they stand below the middle there, and the way round has no jump in it (21 Dec)."""
    front, behind = _moved(_shifted(0.))[1], _moved(_shifted(180.))[1]
    assert front == pytest.approx(.4, abs=1e-6) and -.4 < behind < -.1
    path = np.array([_moved(_shifted(float(degrees))) for degrees in range(-180, 181)])
    assert np.abs(np.diff(path, axis=0)).max() < .012
    assert path[0] == pytest.approx(path[-1], abs=1e-6)
    for degrees in (-35., -11.5, 35.):                          # today's range: straight up the picture, as it was
        assert _moved(_shifted(degrees)) == pytest.approx((0., .4), abs=1e-6)


def test_a_vertical_pan_still_follows_the_picture_behind_a_shifted_frame():
    still, moved = (_moved(_shifted(180., scene_pan_y=pan)) for pan in (0., .1))
    assert still - moved == pytest.approx((0., .2), abs=5e-3)


def test_a_shifted_frame_is_heard_the_same_from_every_side():
    spans = [visible_span(_shifted(degrees), 1.5) for degrees in (35., 60., 90., 145.)]
    for span in spans[1:]:
        assert span == pytest.approx(spans[0], rel=1e-6)
