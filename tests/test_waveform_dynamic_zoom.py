"""Auto-Zoom (step 9; Waveform_Ribbon_Migration_Plan.md § Auto-Zoom): one Choice, Off / Follow Loudness / Follow Pulse.

Follow Loudness (the former Dynamic Zoom): sustained heavy passages widen the view quickly, soft/idle ones narrow it
slowly. Follow Pulse: the view narrows toward the lit pulse and lets it back out as the pulse travels to the edge,
never framing it out. Test-owned controls and amounts only, never preset or default values; relations, never an
editable value. The zoom is logical state on the sole clock and scales only the visible extent, never the eye.
"""
import copy
from dataclasses import replace
from types import SimpleNamespace
import numpy as np
import pytest
from core.settings.visualizer_mode_settings import Choice, require_mode_settings
from core.settings.waveform_ribbon_camera import (AUTO_ZOOM_KEY, AUTO_ZOOM_MODES, ZOOM_AMOUNT_KEY, ZOOM_FOCUS_KEY,
                                                  AutoZoom, auto_zoom, auto_zoom_mode)
from core.waveform_ribbon_dynamics import PulseControls
from rendering.quick.visualizer.implementations.waveform_ribbon import physical_view
from widgets.spotify_visualizer.view_orbit import view_camera_operated
from tests.test_waveform_ribbon_dynamics import controls, primed

HEAVY = dict(bands=(.85, .8, .7), intensity=.95, presence=1.)
SOFT = dict(bands=(.2, .12, .05), intensity=.1, presence=1.)
SILENT = dict(bands=(0., 0., 0.), intensity=0., presence=0.)
QUIET = dict(bands=(.5, .4, .3), intensity=.6, presence=1.)
SPAN = (-16., 16.)
AMOUNT = .25    # test-owned
LOUDNESS = AutoZoom('Follow Loudness', AMOUNT, .5)


def run(model, seconds, inputs, **zoom):
    for _ in range(round(seconds*90)):
        snapshot = model.advance(1/90, **inputs, **zoom)
    return snapshot


def pulse_model(direction='Head To Tail', count=1):
    pulse = PulseControls(direction=direction, width=3., speed=6., fade=20., mode='Travelling Pulse', count=count)
    model = primed(replace(controls(), rotation_enabled=False, pulse=pulse))
    model.advance(1/90, **SILENT, view_span=SPAN)
    return model


def launch(model, zoom):
    """One kick on quiet music: a band born at the view's entry edge."""
    model.advance(1/90, hit=1., **QUIET, auto_zoom=zoom, view_span=SPAN)


# --- The control ------------------------------------------------------------------------------------------------

def test_one_choice_in_the_camera_bucket_admitting_the_former_toggle():
    spec = require_mode_settings('waveform_ribbon')
    control = spec.control(AUTO_ZOOM_KEY)
    assert isinstance(control, Choice) and control.bucket == 'camera' and control.choices == AUTO_ZOOM_MODES
    assert control.tooltip
    # A stored bool (every profile and preset before 12 Dec) keeps its look: on is Follow Loudness, off is Off.
    assert control.admit(True, 'Off') == 'Follow Loudness' and control.admit(False, 'Follow Pulse') == 'Off'
    assert control.admit_runtime(True, 'Off') == 'Follow Loudness'
    assert control.admit('Follow Pulse', 'Off') == 'Follow Pulse' and control.admit('nonsense', 'Off') == 'Off'
    amount, focus = spec.control(ZOOM_AMOUNT_KEY), spec.control(ZOOM_FOCUS_KEY)
    assert amount.bucket == focus.bucket == 'camera' and amount.tooltip and focus.tooltip
    assert set(amount.enabled_when[1]) == {'Follow Loudness', 'Follow Pulse'}
    assert focus.enabled_when == (AUTO_ZOOM_KEY, 'Follow Pulse')


def test_the_settings_reader_and_its_admission():
    assert auto_zoom({}).mode == 'Off' and auto_zoom({AUTO_ZOOM_KEY: False}).mode == 'Off'
    zoom = auto_zoom({AUTO_ZOOM_KEY: True, ZOOM_AMOUNT_KEY: AMOUNT, ZOOM_FOCUS_KEY: .4})
    assert (zoom.mode, zoom.amount, zoom.focus) == ('Follow Loudness', AMOUNT, .4)
    assert auto_zoom_mode(True) == 'Follow Loudness' and auto_zoom_mode('Follow Pulse') == 'Follow Pulse'
    for bad in (dict(mode='Sideways'), dict(amount=5.), dict(focus=0.)):
        with pytest.raises(ValueError):
            AutoZoom(**{'mode': 'Follow Pulse', 'amount': AMOUNT, 'focus': .5, **bad})


def test_off_by_default_and_never_moves_the_framing():
    assert run(primed(), 8., HEAVY).zoom == 1.
    model = pulse_model()
    launch(model, auto_zoom({}))
    assert run(model, 4., QUIET, view_span=SPAN).zoom == 1.


# --- Follow Loudness --------------------------------------------------------------------------------------------

def test_heavy_sustained_passage_zooms_out_quickly_and_soft_idle_zooms_in_slowly():
    model = primed()
    heavy = run(model, 6., HEAVY, auto_zoom=LOUDNESS).zoom
    assert 1.+.75*AMOUNT < heavy <= 1.+AMOUNT+1e-9
    early = run(model, 3., SILENT, auto_zoom=LOUDNESS).zoom
    assert early > 1.+.25*AMOUNT  # slow way in: three seconds of silence barely start the return
    late = run(model, 45., SILENT, auto_zoom=LOUDNESS).zoom
    assert 1.-AMOUNT-1e-9 <= late < 1.-.85*AMOUNT
    soft = run(primed(), 45., SOFT, auto_zoom=LOUDNESS).zoom
    assert soft < 1.-.5*AMOUNT


def test_zoom_amount_scales_the_excursion():
    excursion = []
    for amount in (AMOUNT, 2*AMOUNT):
        excursion.append(run(primed(), 6., HEAVY, auto_zoom=AutoZoom('Follow Loudness', amount, .5)).zoom-1.)
    assert excursion[0] > 0. and excursion[1] == pytest.approx(2.*excursion[0], rel=1e-9)


def test_a_single_loud_hit_does_not_pump_the_camera():
    model = primed()
    run(model, 6., SOFT, auto_zoom=LOUDNESS)
    before = model.zoom
    after = run(model, .3, HEAVY, auto_zoom=LOUDNESS).zoom
    assert abs(after-before) < .15*AMOUNT


def test_camera_operation_freezes_and_switching_off_eases_back_without_a_jump():
    model = primed()
    held = run(model, 6., HEAVY, auto_zoom=LOUDNESS).zoom
    assert run(model, 3., SILENT, auto_zoom=LOUDNESS, zoom_hold=True).zoom == held
    values = []
    for _ in range(270):
        values.append(model.advance(1/90, **HEAVY, auto_zoom=auto_zoom({})).zoom)
    assert max(abs(np.diff(values))) < .05*AMOUNT and values[-1] < values[0]


# --- Follow Pulse -----------------------------------------------------------------------------------------------

HALF = .5*(SPAN[1]-SPAN[0])


def follow(model, zoom, seconds, inputs=QUIET, **extra):
    """(followed section's reach, the zoom's target, the zoom, the section's centre, the truck) every tick."""
    rows = []
    for _ in range(round(seconds*90)):
        model.advance(1/90, **inputs, auto_zoom=zoom, view_span=SPAN, **extra)
        _lit, centre, reach = model.lit_section()
        rows.append((reach, model._zoom_target, model.zoom, centre, model.truck))
    return np.asarray(rows)


def test_the_frame_reframes_toward_the_band_across_the_view():
    focus = .8
    zoom = AutoZoom('Follow Pulse', AMOUNT, focus)
    model = pulse_model()
    launch(model, zoom)
    rows = follow(model, zoom, 6.)
    reach, target, z, centre, truck = rows.T
    seen = reach > 0.
    assert seen.sum() > 270
    # The band crosses the view toward -x (Head To Tail); the frame's centre follows it across, the same side.
    assert np.all(np.diff(centre[seen]) <= 1e-9)
    off = seen & (np.abs(centre) > .25*HALF)
    assert off.sum() > 90
    # It follows with the followers' lag (two cascaded stages): best correlation with the band's centre within 1.5 s.
    best = max(np.corrcoef(centre[seen][:len(centre[seen])-lag], truck[seen][lag:])[0, 1] for lag in range(0, 136, 9))
    assert best > .9
    # It reframes, not only narrows: the band sits nearer the frame's centre than the authored centre, and the
    # truck uses a real share of the room the zoom frees.
    moved = off & (truck*centre > 0.)
    assert moved.sum() > 90 and np.all(np.abs(centre[moved]-truck[moved]) < np.abs(centre[moved]))
    assert np.abs(truck).max() > .5*AMOUNT*HALF
    # The bound, every tick: the zoomed window stays inside the unzoomed frame.
    assert np.all(np.abs(truck) <= (1.-z)*HALF+1e-12)
    # The zoom narrows toward the band, never pinned on its bound, never below what keeps the band in the trucked
    # frame (z >= reach - Focus*|centre|/half), and both move smoothly (two cascaded stages: no step).
    assert np.all(target > 1.-AMOUNT) and target[seen].min() < 1.-.5*AMOUNT
    assert np.all(target[seen] >= reach[seen]-focus*np.abs(centre[seen])/HALF-1e-12)
    assert max(abs(np.diff(z))) < .02*AMOUNT and max(abs(np.diff(truck))) < .02*HALF


def test_focus_centres_tighter_and_amount_sets_the_depth():
    model = pulse_model()
    launch(model, AutoZoom('Follow Pulse', AMOUNT, .5))
    follow(model, AutoZoom('Follow Pulse', AMOUNT, .5), 1.5)
    assert abs(model.lit_section()[1]) > .25*HALF
    result = {}
    for focus, amount in ((.3, AMOUNT), (.9, AMOUNT), (.9, 2*AMOUNT)):
        twin = copy.deepcopy(model)
        twin.advance(1/90, **QUIET, auto_zoom=AutoZoom('Follow Pulse', amount, focus), view_span=SPAN)
        result[focus, amount] = (twin._zoom_target, abs(twin._truck_target))
    assert result[.9, AMOUNT][1] > result[.3, AMOUNT][1] > 0.
    assert 1.-AMOUNT < result[.9, AMOUNT][0] < 1. and result[.9, 2*AMOUNT][0] < result[.9, AMOUNT][0]


def test_centre_out_pulses_stay_centred_and_open_the_view_as_they_travel_out():
    zoom = AutoZoom('Follow Pulse', AMOUNT, .8)
    model = pulse_model('Centre Out')
    launch(model, zoom)
    rows = follow(model, zoom, 2.5)
    seen = rows[:, 0] > 0.
    reach, target = rows[seen, 0], rows[seen, 1]
    assert np.all(np.diff(reach) >= -1e-9) and np.abs(rows[:, 4]).max() < 1e-6 * HALF
    # The pair is born at the centre: the view draws in while its light rises, then opens as the pair travels out.
    deepest = int(np.argmin(target))
    assert reach[deepest] < .5 and target[deepest] < 1.-.5*AMOUNT
    assert np.all(np.diff(target[deepest:]) >= -1e-9) and target[-1] > target[deepest]+.5*AMOUNT


def test_nothing_lit_returns_to_the_authored_framing():
    zoom = AutoZoom('Follow Pulse', AMOUNT, .8)
    model = pulse_model()
    rows = follow(model, zoom, 3., SILENT)
    assert np.all(rows[:, 0] == 0.) and np.all(rows[:, 1] == 1.) and np.all(rows[:, 2] == 1.)
    assert np.all(rows[:, 4] == 0.)
    # After a band has gone, the frame comes home: centred and unzoomed.
    model = pulse_model()
    launch(model, zoom)
    assert abs(follow(model, zoom, 1.5)[-1, 4]) > 0.
    pulse = replace(model.controls.pulse, fade=.2)
    model.controls = replace(model.controls, pulse=pulse)
    home = follow(model, zoom, 12., SILENT)
    assert abs(home[-1, 4]) < 1e-3*HALF and home[-1, 2] > 1.-1e-3*AMOUNT
    assert np.all(np.abs(home[:, 4]) <= (1.-home[:, 2])*HALF+1e-12)


def test_follow_pulse_holds_while_the_camera_is_operated():
    zoom = AutoZoom('Follow Pulse', AMOUNT, .8)
    model = pulse_model()
    launch(model, zoom)
    follow(model, zoom, 1.5)
    held = model.zoom, model.truck
    assert held[0] < 1. and held[1] != 0.
    rows = follow(model, zoom, 2., zoom_hold=True)
    assert np.all(rows[:, 2] == held[0]) and np.all(rows[:, 4] == held[1])
    released = follow(model, zoom, .5)
    assert max(abs(np.diff(np.r_[held[0], released[:, 2]]))) < .02*AMOUNT   # resumes without a jump
    assert max(abs(np.diff(np.r_[held[1], released[:, 4]]))) < .02*HALF


def test_switching_between_options_never_jumps():
    model = pulse_model()
    zoom = AutoZoom('Follow Pulse', AMOUNT, .8)
    launch(model, zoom)
    rows = [follow(model, zoom, 1.5)]
    for option in (LOUDNESS, auto_zoom({}), zoom):
        rows.append(follow(model, option, 1.5))
    rows = np.concatenate(rows)
    assert max(abs(np.diff(rows[:, 2]))) < .02*AMOUNT and max(abs(np.diff(rows[:, 4]))) < .02*HALF
    assert np.all(np.abs(rows[:, 4]) <= np.maximum(0., 1.-rows[:, 2])*HALF+1e-12)


# --- The lens -----------------------------------------------------------------------------------------------------

def test_zoom_scales_the_visible_extent_only():
    parameters = {key: value for key, value in (
        ('waveform_ribbon_turn', 0.), ('waveform_ribbon_tilt', 0.), ('waveform_ribbon_scene_scale', 1.),
        ('waveform_ribbon_scene_pan_x', 0.), ('waveform_ribbon_scene_pan_y', 0.), ('waveform_ribbon_camera_fov', 5),
        ('waveform_ribbon_camera_position', [0., 0., 0.]))}
    view, _, eye, lens = physical_view(parameters, 2.)
    zoomed_view, _, zoomed_eye, zoomed_lens = physical_view(parameters, 2., zoom=1.2)
    np.testing.assert_array_equal(view, zoomed_view)
    np.testing.assert_array_equal(eye, zoomed_eye)
    np.testing.assert_allclose(np.asarray(zoomed_lens[:2]), 1.2*np.asarray(lens[:2]))


def _parameters(turn=0.):
    return {key: value for key, value in (
        ('waveform_ribbon_turn', turn), ('waveform_ribbon_tilt', 0.), ('waveform_ribbon_scene_scale', 1.),
        ('waveform_ribbon_scene_pan_x', 0.), ('waveform_ribbon_scene_pan_y', 0.), ('waveform_ribbon_camera_fov', 5),
        ('waveform_ribbon_camera_position', [0., 0., 0.]))}


def test_the_truck_moves_the_eye_and_its_look_at_along_world_x_only():
    parameters = _parameters()
    view, projection, eye, lens = physical_view(parameters, 2.)
    same = physical_view(parameters, 2., truck=0.)
    for a, b in zip((view, projection, eye, lens), same):
        np.testing.assert_array_equal(np.asarray(a), np.asarray(b))   # no truck: byte for byte the authored camera
    moved_view, moved_projection, moved_eye, moved_lens = physical_view(parameters, 2., zoom=.8, truck=1.)
    np.testing.assert_array_equal(moved_view[:3, :3], view[:3, :3])                  # the same pose
    np.testing.assert_allclose(np.asarray(moved_eye)-np.asarray(eye), (1., 0., 0.))
    point = np.array((3., 1., -2., 1.))
    np.testing.assert_allclose(moved_view@(point+(1., 0., 0., 0.)), view@point)   # the world slides by the truck


@pytest.mark.parametrize('turn', (0., .6, -1.))
def test_the_bounded_truck_keeps_the_zoomed_window_inside_the_unzoomed_frame(turn):
    from core.ribbon_continuation import frustum_axial_span
    from core.waveform_ribbon_scene import SPEC
    parameters = _parameters(turn)
    y, z = SPEC.pivot[1], SPEC.pivot[2]

    def span(**camera):
        view, projection, _, _ = physical_view(parameters, 2., **camera)
        return frustum_axial_span(projection@view, ((y, y), (z, z)))
    low, high = span()
    half = .5*(high-low)
    for zoom in (.95, .8, .6):
        for side in (-1., 1.):
            inner = span(zoom=zoom, truck=side*(1.-zoom)*half)
            assert low-1e-3*half <= inner[0] < inner[1] <= high+1e-3*half, (turn, zoom, side, inner, (low, high))


def test_camera_operation_is_read_from_orbit_motion_or_flight():
    assert not view_camera_operated(SimpleNamespace(), 'waveform_ribbon')
    host = SimpleNamespace(_view_orbit_motion=SimpleNamespace(mode_id='waveform_ribbon'))
    assert view_camera_operated(host, 'waveform_ribbon')
    assert not view_camera_operated(host, 'extruded_bubble')
