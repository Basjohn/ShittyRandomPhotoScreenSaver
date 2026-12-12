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
from core.waveform_ribbon_dynamics import PulseControls, WaveformDynamics
from core.waveform_ribbon_view import (CONTENT_REACH, axis_line, axis_window, truck_room, visible_mvp, visible_span,
                                       visible_top)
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


def pulse_model(direction='Head To Tail', count=1, span=SPAN, flow=1.):
    """Test-owned pulse controls; ``flow`` -1 is Travel Direction Left To Right (the history mirrored)."""
    pulse = PulseControls(direction=direction, width=3., speed=6., fade=20., mode='Travelling Pulse', count=count)
    base = controls()
    scene = replace(base.scene, flow=replace(base.scene.flow, direction=flow))
    model = primed(replace(base, rotation_enabled=False, pulse=pulse, scene=scene))
    model.advance(1/90, **SILENT, view_span=span)
    return model


def launch(model, zoom, span=SPAN):
    """One kick on quiet music: a band born at the view's entry edge."""
    model.advance(1/90, hit=1., **QUIET, auto_zoom=zoom, view_span=span)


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


def follow(model, zoom, seconds, inputs=QUIET, span=SPAN, **extra):
    """(followed section's reach, the zoom's target, the zoom, the section's centre, the truck) every tick; the
    centre in world x (``lit_section``'s share of the half span, times the half span)."""
    rows = []
    half = .5*(span[1]-span[0])
    for _ in range(round(seconds*90)):
        model.advance(1/90, **inputs, auto_zoom=zoom, view_span=span, **extra)
        _lit, centre, reach = model.lit_section()
        rows.append((reach, model._zoom_target, model.zoom, centre*half, model.truck))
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
    assert abs(model.lit_section()[1]) > .25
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


def _parameters(turn=0., tilt=0.):
    return {key: value for key, value in (
        ('waveform_ribbon_turn', turn), ('waveform_ribbon_tilt', tilt), ('waveform_ribbon_scene_scale', 1.),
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


def _shown_outside(parameters, zoom, truck_view):
    """The largest overshoot past the authored frame, in authored-frame half widths (ndc), of the content volume's
    points (CONTENT_REACH about the axis, across the frame) that the trucked, zoomed camera shows."""
    from core.waveform_ribbon_scene import SPEC
    view, projection, _, _ = physical_view(parameters, 2.)
    low, high = visible_span(parameters, 2.)
    _, y0, z0 = SPEC.pivot
    reach = np.linspace(-CONTENT_REACH, CONTENT_REACH, 9)
    grid = np.array([(x, y0+y, z0+z, 1.) for x in np.linspace(2*low-high, 2*high-low, 241) for y in reach
                     for z in reach]).T
    authored, shown = (projection@view)@grid, truck_view@grid
    seen = (shown[3] > 0) & (np.abs(shown[0]) <= shown[3]) & (np.abs(shown[1]) <= shown[3])
    over = np.maximum(np.abs(authored[0]), np.abs(authored[1]))/authored[3]-1.
    return float(np.max(np.where(seen, over, 0.)))


@pytest.mark.parametrize('turn', (-1., 0., .6))
@pytest.mark.parametrize('tilt', (-.5, 0., .5))
def test_the_drawn_truck_keeps_the_content_inside_the_authored_frame(turn, tilt):
    """A truck far past its bound, every zoom, turn and tilt: the renderer bounds it so nothing it shows of the
    content's volume lies outside the authored frame (exact: under 1e-9 of the half width); a zoom of 1 or wider
    trucks none."""
    parameters = _parameters(turn, tilt)
    eye = physical_view(parameters, 2.)[2]
    for zoom in (.5, .8, .95, 1., 1.25):
        for side in (-1., 1.):
            view, projection, moved, _ = physical_view(parameters, 2., zoom=zoom, truck=side*1e3)
            truck = moved[0]-eye[0]
            if zoom >= 1.:
                assert truck == 0.
                continue
            assert side*truck > 0., (zoom, side)
            assert _shown_outside(parameters, zoom, projection@view) < 1e-9, (zoom, side, truck)


def test_without_the_render_bound_the_truck_shows_world_outside_the_frame(monkeypatch):
    """Negative controls: past its bound (the render clamp removed), or bound on the scene axis alone, the trucked
    frame shows content beyond the authored frame by more than a 4K pixel (2/3840 of the half width)."""
    import core.waveform_ribbon_view as view_module
    parameters = _parameters(-1., .5)
    mvp = visible_mvp(parameters, 2.)
    low, high = truck_room(.8, mvp)
    monkeypatch.setattr(view_module, 'bounded_truck', lambda truck, zoom, mvp: truck)
    view, projection, _, _ = physical_view(parameters, 2., zoom=.8, truck=high+.1*(high-low))
    assert _shown_outside(parameters, .8, projection@view) > 2./3840.
    # The scene axis alone: its window slid to the authored frame's edge (the bound before 12 Dec's audit).
    line = axis_line(mvp)
    outer, inner = axis_window(line), axis_window(line, .5)
    view, projection, _, _ = physical_view(parameters, 2., zoom=.5, truck=outer[1]-inner[1])
    assert _shown_outside(parameters, .5, projection@view) > 2./3840.


def real_span(turn, tilt=0.):
    """A camera's parameters and the view span the capture supplies for it (``card_span``'s (low, high, top, mvp))."""
    parameters = _parameters(turn, tilt)
    return parameters, visible_span(parameters, 2.)+(visible_top(parameters, 2.), visible_mvp(parameters, 2.))


def drawn_truck(parameters, model):
    """The truck the renderer draws for the model's zoom and truck (its eye's slide along world x)."""
    return physical_view(parameters, 2., zoom=model.zoom, truck=model.truck)[2][0]-physical_view(parameters, 2.)[2][0]


@pytest.mark.parametrize('turn', (.6, -1.))
def test_a_turned_camera_frames_in_its_own_window_and_draws_the_dynamics_truck(turn):
    parameters, span = real_span(turn)
    low, high, _top, mvp = span
    assert abs(low+high) > .02*(high-low)   # the turned frame's span is not centred where the frame is
    zoom = AutoZoom('Follow Pulse', 2*AMOUNT, 1.)
    model = pulse_model(span=span)
    launch(model, zoom, span)
    line, used, framed = axis_line(mvp), [0., 0.], 0
    for _ in range(540):
        model.advance(1/90, **QUIET, auto_zoom=zoom, view_span=span)
        # The renderer draws exactly the dynamics' truck: one bound, from the same camera.
        assert drawn_truck(parameters, model) == pytest.approx(model.truck, abs=1e-12)
        room = truck_room(model.zoom, mvp)
        if room is not None and model.truck:
            side = int(model.truck > 0.)
            used[side] = max(used[side], model.truck/room[side])
        # The target framing holds the followed section whenever the authored frame does.
        band = model._lit_band(line)
        if band is not None and band[0] > 0. and low <= band[1] and band[3] <= high:
            framed += 1
            target, truck = model._pulse_framing(zoom)
            window = axis_window(line, target)
            assert window[0]+truck <= band[1]+1e-9 and band[3] <= window[1]+truck+1e-9
    # The truck uses most of the frame's own, asymmetric room on both sides (a bound symmetric about the span's
    # middle would be drawn clamped on the tight side), and the section crosses the frame.
    assert min(used) > .75 and framed > 90


def test_left_to_right_mirrors_the_reframe():
    """Travel Direction Left To Right mirrors the band into the world: the truck mirrors with it (same zoom,
    opposite truck), and follows the band's published world side (the snapshot's direction x its history x)."""
    zoom = AutoZoom('Follow Pulse', AMOUNT, .8)
    rows, sides = {}, {}
    for flow in (1., -1.):
        model = pulse_model(flow=flow)
        launch(model, zoom)
        rows[flow], sides[flow] = [], []
        for _ in range(360):
            snapshot = model.advance(1/90, **QUIET, auto_zoom=zoom, view_span=SPAN)
            seen = [band for band in model._bands if abs(band[0]) < HALF]
            rows[flow].append((model.zoom, model.truck))
            sides[flow].append(snapshot.direction*np.mean([band[0] for band in seen]) if seen else 0.)
        rows[flow], sides[flow] = np.asarray(rows[flow]), np.asarray(sides[flow])
    np.testing.assert_allclose(rows[-1.][:, 0], rows[1.][:, 0], atol=1e-12)
    np.testing.assert_allclose(rows[-1.][:, 1], -rows[1.][:, 1], atol=1e-9*HALF)
    assert np.abs(rows[-1.][:, 1]).max() > .5*AMOUNT*HALF
    for flow in (1., -1.):
        truck, side = rows[flow][:, 1], sides[flow]
        off = np.abs(side) > .25*HALF
        assert off.sum() > 90 and np.mean(truck[off]*side[off] > 0.) > .8, flow


def test_turning_the_camera_during_a_hold_keeps_the_drawn_truck_continuous():
    """The camera operated mid-reframe, turned either way: zoom and truck hold, the truck only meeting the re-aimed
    frame's bound as it turns (the drawn truck is the dynamics' every tick), and on release it eases on from there:
    no step. One way narrows the room on the side the truck sits, so the hold does clamp it."""
    zoom = AutoZoom('Follow Pulse', 2*AMOUNT, 1.)
    clamped = {}
    for end in (-1., 1.):
        parameters, span = real_span(0.)
        model = pulse_model(span=span)
        launch(model, zoom, span)
        follow(model, zoom, 1.2, span=span)
        held, trucks, clamped[end] = model.zoom, [model.truck], 0
        for turn in np.linspace(0., end, 181)[1:]:
            parameters, span = real_span(float(turn))
            model.advance(1/90, **QUIET, auto_zoom=zoom, zoom_hold=True, view_span=span)
            assert model.zoom == held
            assert drawn_truck(parameters, model) == pytest.approx(model.truck, abs=1e-12)
            clamped[end] += model.truck != trucks[-1]
            trucks.append(model.truck)
        released = follow(model, zoom, 1., span=span)
        trucks = np.r_[trucks, released[:, 4]]
        assert max(abs(np.diff(trucks))) < .02*.5*(span[1]-span[0]), end
    assert max(clamped.values()) > 10, clamped


def test_leaving_the_waveform_and_returning_starts_unzoomed_and_centred():
    """A mode switch retires the Waveform's logical state (the runtime controller clears its mode states), so the
    Waveform's next activation builds a new frame runtime, whose dynamics start at zoom 1 and truck 0."""
    from widgets.spotify_visualizer.logical_frame_capture import _mode_frame_runtime_type
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
    from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime
    controller = VisualizerRuntimeController(runtime_generation=1, initial_mode='waveform_ribbon')
    runtime = controller.resolve_logical_mode_state('waveform_ribbon', _mode_frame_runtime_type('waveform_ribbon'))
    assert isinstance(runtime, WaveformRibbonFrameRuntime)
    model = pulse_model()
    launch(model, AutoZoom('Follow Pulse', AMOUNT, .8))
    follow(model, AutoZoom('Follow Pulse', AMOUNT, .8), 1.5)
    assert model.zoom < 1. and model.truck != 0.
    runtime._model = model                       # mid-reframe when the mode changes
    controller.set_mode('spectrum')
    controller.set_mode('waveform_ribbon')
    fresh = controller.resolve_logical_mode_state('waveform_ribbon', _mode_frame_runtime_type('waveform_ribbon'))
    assert fresh is not runtime and fresh._model is None
    assert (WaveformDynamics(controls()).zoom, WaveformDynamics(controls()).truck) == (1., 0.)


def test_camera_operation_is_read_from_orbit_motion_or_flight():
    assert not view_camera_operated(SimpleNamespace(), 'waveform_ribbon')
    host = SimpleNamespace(_view_orbit_motion=SimpleNamespace(mode_id='waveform_ribbon'))
    assert view_camera_operated(host, 'waveform_ribbon')
    assert not view_camera_operated(host, 'extruded_bubble')
