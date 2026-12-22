"""Waveform's axial projection (operator, 18 Dec: "the side edges looked warped ... on both sides").

On the wide live card the true perspective turned a cross-section's depth into sideways shift toward the frame's sides,
leaning the ripples and folding twisted edges into cusps. ``axial_clip`` takes every ribbon-attached point's screen x
at the depth of the reference line beside it (the rest axis's foot on the floor's mirror plane). Checked on the camera
the frozen settings author (never a preset's), at the card aspect the operator runs and turned: the reference line
projects as before, height and depth are untouched, a frontal camera draws a cross-section exactly where its reference
point projects, a twisted edge that the true perspective folds at the frame's sides stays unfolded (the negative
control is the true perspective itself), the floor's reflection pass draws a point where the main pass draws its
mirror image, the packet-rebased frame draws as the world frame does, and the renderer's culled span holds every point
drawn in the frame.
"""
from __future__ import annotations

import numpy as np
import pytest

from core.ribbon_continuation import frustum_axial_span
from core.waveform_ribbon_view import (AXIAL_REST, DEPTH_LEAN, MIRROR_PLANE_Y, PACKET_REST, axial_clip, axial_share, axial_w_row, depth_drawn,
                                       physical_view, visible_span)
from rendering.gl_programs.reflection import mirror_matrix
from tests._visualizer_frozen_settings import frozen_visualizer_settings

WIDE = 6024.6 / 782.1      # the live card's aspect


def _camera(turn=0., aspect=WIDE):
    parameters = dict(frozen_visualizer_settings('waveform_ribbon'))
    parameters['waveform_ribbon_turn'] = turn
    view, projection, _eye, _lens = physical_view(parameters, aspect)
    return projection @ view, visible_span(parameters, aspect)


def _plain(matrix, points):
    return np.c_[points, np.ones(len(points))] @ matrix.T


def _ndc_x(clip):
    return clip[:, 0] / clip[:, 3]


@pytest.mark.parametrize('turn', (0., .6))
def test_the_reference_line_height_and_depth_are_the_true_perspectives(turn):
    matrix, (low, high) = _camera(turn)
    xs = np.linspace(low, high, 41)
    axis = np.c_[xs, np.full_like(xs, AXIAL_REST[0]), np.full_like(xs, AXIAL_REST[1])]
    assert np.allclose(axial_clip(matrix, axis), _plain(matrix, axis))
    rng = np.random.default_rng(3)
    around = axis + (0., PACKET_REST[0], 0.) + rng.uniform(-2., 2., axis.shape) * (0., 1., 1.)
    drawn, true = axial_clip(matrix, around), _plain(matrix, around)
    assert np.allclose(drawn[:, 1:], true[:, 1:])                  # y, depth and w as they were
    assert not np.allclose(drawn[:, 0], true[:, 0])                # only the sideways shift goes


def test_a_frontal_camera_draws_every_cross_section_where_its_reference_point_projects():
    matrix, (low, high) = _camera()
    xs = np.linspace(low, high, 41)
    axis = np.c_[xs, np.full_like(xs, AXIAL_REST[0]), np.full_like(xs, AXIAL_REST[1])]
    for offset in ((0., 3.5, 0.), (0., 2., 1.5), (0., 1., -1.2)):
        assert np.allclose(_ndc_x(axial_clip(matrix, axis + offset)), _ndc_x(_plain(matrix, axis)), atol=1e-9)


def test_a_twisted_edge_folded_by_the_true_perspective_at_the_sides_stays_unfolded():
    """A band edge turning about the axis (a twist of one turn per wavelength) whose depth swing the true perspective
    folds back on itself at the frame's sides, though not at its centre."""
    matrix, (low, high) = _camera()
    xs = np.linspace(low, high, 6000)
    edge_at = np.abs(_ndc_x(_plain(matrix, np.c_[[high], [AXIAL_REST[0]], [AXIAL_REST[1]]])))[0]
    assert edge_at == pytest.approx(1., abs=.05)
    # Depth over distance at the side: the swing that folds the true perspective there with room to spare.
    eye_depth = _plain(matrix, np.c_[[0.], [AXIAL_REST[0]], [AXIAL_REST[1]]])[0, 3]
    side_slope = (high - 0.) / eye_depth                            # sideways shift per unit of depth at the side
    wavelength = 2.
    radius = 2. / (2. * np.pi / wavelength * side_slope)          # twice the folding swing
    angle = 2. * np.pi * xs / wavelength
    edge = np.c_[xs, PACKET_REST[0] + radius * np.sin(angle), PACKET_REST[1] + radius * np.cos(angle)]

    def folds(clip, where):
        x = _ndc_x(clip)
        return int(np.sum((np.diff(x) < 0.) & where[1:]))

    centre, sides = np.abs(xs) < .1 * high, np.abs(xs) > .85 * high
    true = _plain(matrix, edge)
    assert folds(true, sides) > 0 and folds(true, centre) == 0      # the warp the operator saw
    assert folds(axial_clip(matrix, edge), np.ones_like(xs, bool)) == 0


def test_a_packet_rebased_frame_draws_the_same_points_as_the_world_frame():
    """The ribbons, sparks and strays draw packet-local points through a matrix carrying the packet origin; the beads
    and bursts draw world points. The published packet rests on the axis, so both frames draw a point alike."""
    from core.waveform_ribbon_dynamics import WaveformDynamics
    from core.waveform_ribbon_view import AXIAL_REST_PACKET
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

    compiled = CompiledWaveformSettings(frozen_visualizer_settings('waveform_ribbon'))
    model = WaveformDynamics(compiled.controls)
    while not model.ready:
        model.advance(1 / 60, bands=(.3, .2, .1), intensity=.3, presence=1., controls=compiled.controls)
    origin = np.asarray(model.advance(1e-6, bands=(.3, .2, .1), intensity=.3, presence=1.,
                                      controls=compiled.controls).packet.world_origin, float)
    assert tuple(origin[1:]) == PACKET_REST
    matrix, (low, high) = _camera(.4)
    rebased = matrix.copy()
    rebased[:, 3] = matrix @ np.r_[origin, 1.]
    rng = np.random.default_rng(5)
    world = np.c_[rng.uniform(low, high, 64), PACKET_REST[0] + rng.uniform(-2., 2., 64),
                  PACKET_REST[1] + rng.uniform(-2., 2., 64)]
    assert np.allclose(axial_clip(rebased, world - origin, AXIAL_REST_PACKET), axial_clip(matrix, world))


TRAVEL = (None, np.diag((-1., 1., 1., 1.)))     # Travel Direction: the history axis mirrored into the world, or not


@pytest.mark.parametrize('turn', (0., .6))
@pytest.mark.parametrize('travel', TRAVEL)
def test_the_reflection_pass_draws_a_point_where_the_main_pass_draws_its_mirror_image(turn, travel):
    """The floor's reflection draws the unmirrored scene through the mirrored camera; a ribbon and its reflection meet
    at the floor (a floor point draws alike in both)."""
    matrix, (low, high) = _camera(turn)
    mirror = mirror_matrix(MIRROR_PLANE_Y)
    if travel is not None:
        matrix, mirror = matrix @ travel, travel @ mirror @ travel
    rng = np.random.default_rng(9)
    points = np.c_[rng.uniform(low, high, 64), PACKET_REST[0] + rng.uniform(-2., 2., 64), rng.uniform(-2., 2., 64)]
    reflected = (np.c_[points, np.ones(64)] @ mirror.T)[:, :3]
    assert np.allclose(axial_clip(matrix @ mirror, points), axial_clip(matrix, reflected))
    floor = points * (1., 0., 1.) + (0., MIRROR_PLANE_Y, 0.)
    main, mirrored = axial_clip(matrix, floor), axial_clip(matrix @ mirror, floor)
    assert np.allclose(main[:, :2] / main[:, 3:], mirrored[:, :2] / mirrored[:, 3:])


@pytest.mark.parametrize('turn', (0., .6, -.9))
@pytest.mark.parametrize('travel', TRAVEL)
@pytest.mark.parametrize('reflected', (False, True))
def test_the_culled_span_holds_every_point_drawn_in_the_frame(turn, travel, reflected):
    matrix, (low, high) = _camera(turn)
    if reflected:
        matrix = matrix @ mirror_matrix(MIRROR_PLANE_Y)
    if travel is not None:
        matrix, (low, high) = matrix @ travel, (-high, -low)
    transverse = ((PACKET_REST[0] - 2.5, PACKET_REST[0] + 2.5), (PACKET_REST[1] - 2.5, PACKET_REST[1] + 2.5))
    span = frustum_axial_span(matrix, transverse, axial_w_row(matrix))
    rng = np.random.default_rng(11)
    width = high - low
    points = np.c_[rng.uniform(low - width, high + width, 20000), rng.uniform(*transverse[0], 20000),
                   rng.uniform(*transverse[1], 20000)]
    clip = axial_clip(matrix, points)
    ndc = clip[:, :3] / clip[:, 3:]
    drawn = (clip[:, 3] > 0.) & (np.abs(ndc) <= 1.).all(1)
    assert drawn.any()
    assert span[0] <= points[drawn, 0].min() and points[drawn, 0].max() <= span[1]


def test_each_program_takes_the_reference_in_its_own_matrixs_frame():
    """The ribbons, their continuation, sparks and strays draw through a matrix rebased by the packet origin; the
    bursts and beads through a world one (``rendering.quick.scene3d.ribbon_values``, ``waveform_plan``). Each text
    carries its frame's reference, so a ribbon and a bead beside it draw at one depth's x."""
    from rendering.gl_programs import ribbon, ribbon_bursts, waveform_beads
    packet, world = ribbon.AXIAL_CLIP_PACKET_GLSL, ribbon.AXIAL_CLIP_WORLD_GLSL
    for text in (ribbon.RIBBON_VERTEX, ribbon.RIBBON_CONTINUOUS_VERTEX, ribbon.RIBBON_SPARK_VERTEX,
                 ribbon.RIBBON_STRAY_VERTEX):
        assert packet in text and world not in text
    for text in (ribbon_bursts.VERTEX, waveform_beads.GLASS_VERTEX, waveform_beads.GLASS_FRAGMENT,
                 waveform_beads.HALO_VERTEX):
        assert world in text and packet not in text


def test_it_eases_into_the_true_perspective_before_the_ribbons_run_into_the_picture():
    """All of it up to 35 degrees of turn either side and in the mirror behind, none from 65, never a jump between.
    On a card no wider than 16:9: a wider one turns the view back (``wide_card_pose``), and the share follows the view."""
    turned = [float(degrees) for degrees in range(0, 361)]
    share = [axial_share(_camera(degrees / 35., 16 / 9)[0]) for degrees in turned]
    for degrees, part in zip(turned, share, strict=True):
        square = min(degrees % 180., 180. - degrees % 180.)
        assert part == 1. if square <= 35. else part == 0. if square >= 66. else 0. < part <= 1., degrees
    assert max(abs(b - a) for a, b in zip(share, share[1:])) < .08
    matrix, _span = _camera(90. / 35.)
    around = np.random.default_rng(5).uniform((-15., 0., -3.), (15., 6., 3.), (200, 3))
    assert np.allclose(axial_clip(matrix, around), _plain(matrix, around))


@pytest.mark.parametrize('degrees', (0., 35., 50., 60., 80., 88., 89.5, 90., 91., 120., 180.))
def test_a_drawn_ribbon_never_strays_far_from_where_it_stands(degrees):
    """The key light's shadow is moved along the ribbons to stay under the drawn ribbon. Looking along them there was
    next to no distance on screen to the unit, so it ran far off and the floor went dark (21 Dec, from 87 degrees)."""
    matrix, _span = _camera(degrees / 35.)
    rng = np.random.default_rng(7)
    points = np.c_[rng.uniform(-14., 14., 400), rng.uniform(0., 7., 400), rng.uniform(-4., 4., 400)]
    drawn, true = axial_clip(matrix, points), _plain(matrix, points)
    shown = np.all(np.abs(drawn[:, :2]) <= drawn[:, 3:4], axis=1) & (true[:, 3] > 1.)
    assert shown.any()
    seen = drawn[:, 0] / true[:, 3]
    moved = (seen * true[:, 3] - true[:, 0]) / (matrix[0, 0] - seen * matrix[3, 0])
    assert np.abs(moved[shown]).max() < 3.


@pytest.mark.parametrize('degrees', (0., 35., 45., 55., 64., 75., 90., 125., 180.))
def test_the_culled_span_holds_every_drawn_point_at_any_turn(degrees):
    from rendering.quick.scene3d.waveform_plan import _drawn_span
    matrix, _span = _camera(degrees / 35.)
    low, high = _drawn_span(matrix, ((0., 6.), (-4., 4.)))
    rng = np.random.default_rng(11)
    points = np.c_[rng.uniform(-150., 150., 20000), rng.uniform(0., 6., 20000), rng.uniform(-4., 4., 20000)]
    drawn = axial_clip(matrix, points)
    shown = points[np.all(np.abs(drawn[:, :3]) <= drawn[:, 3:4], axis=1), 0]
    assert len(shown) and low - 1e-6 <= shown.min() and shown.max() <= high + 1e-6


@pytest.mark.parametrize('turn', (-1.28, -.6, .3, 1.))
def test_a_turned_camera_never_sees_a_ribbon_lean_past_its_own_length(turn):
    """Seen from the side a ribbon's swing in depth, as large as its height, folded every crest over itself: the waves
    stood as a row of pinched arches (operator, 22 Dec: "why is there this pattern instead of ribbon shape?")."""
    matrix, (low, high) = _camera(turn, 16/9)
    x = np.linspace(low, high, 200)
    share = depth_drawn(matrix, x)

    def at(x, depth):
        return _ndc_x(axial_clip(matrix, np.c_[x, np.full_like(x, AXIAL_REST[0]), AXIAL_REST[1]+depth+0.*x]))
    if axial_share(matrix) == 1.:                           # the picture moves as the drawn frame does
        lean = np.abs((at(x, 1e-3)-at(x, -1e-3))/(at(x+1e-3, 0*x)-at(x-1e-3, 0*x)))
        assert (lean.max() > DEPTH_LEAN or abs(turn) < .5) and (lean*share).max() <= DEPTH_LEAN+.02
    assert (share > 0.).all() and (share <= 1.).all() and np.abs(np.diff(share)).max() < .05


def test_an_unturned_camera_and_one_along_the_ribbons_draw_the_whole_depth():
    x = np.linspace(-20., 20., 9)
    assert depth_drawn(_camera(0., 16/9)[0], x) == 1.
    assert np.all(depth_drawn(_camera(90/35, 16/9)[0], x) == 1.)


def test_the_turn_changes_the_depth_alone():
    """What the music moves, the heights, is the same from every side."""
    from core.waveform_ribbon_dynamics import KNOT_ROWS, WaveformDynamics
    from tests.test_waveform_ribbon_dynamics import controls

    def rows(turn):
        matrix, (low, high) = _camera(turn, 16/9)
        model = WaveformDynamics(controls())
        for tick in range(180):
            model.advance(1/90, bands=(.6, .4, .3), intensity=.6, presence=1., hit=float(tick % 40 == 0),
                          view_span=(-16., 16., None, tuple(map(tuple, matrix.tolist()))))
        packet = model.snapshot().packet
        return np.frombuffer(packet.payload, np.float32).reshape(packet.instances, -1, 4)[:, 4::KNOT_ROWS]
    front, turned = rows(0.), rows(-.6)
    np.testing.assert_allclose(turned[:, :, [0, 1, 3]], front[:, :, [0, 1, 3]], atol=1e-5)
    assert np.ptp(turned[0, :, 2]) < .8*np.ptp(front[0, :, 2])
