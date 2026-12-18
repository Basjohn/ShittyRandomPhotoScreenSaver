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
from core.waveform_ribbon_view import (AXIAL_REST, MIRROR_PLANE_Y, PACKET_REST, axial_clip, axial_w_row,
                                       physical_view, visible_span)
from rendering.gl_programs.reflection import mirror_matrix
from tests._visualizer_frozen_settings import frozen_visualizer_settings

WIDE = 6024.6 / 782.1      # the live card's aspect


def _camera(turn=0.):
    parameters = dict(frozen_visualizer_settings('waveform_ribbon'))
    parameters['waveform_ribbon_turn'] = turn
    view, projection, _eye, _lens = physical_view(parameters, WIDE)
    return projection @ view, visible_span(parameters, WIDE)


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
