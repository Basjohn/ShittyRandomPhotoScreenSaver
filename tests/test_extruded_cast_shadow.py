"""Extruded Spectrum's cast shadow: flat on the floor on the far side of the bars, square to them, from their feet, the
longer the higher each bar stands (operator, 22 and 23 Dec 2026). The bounds that hold it, the pass that draws it, and its pixels."""
from __future__ import annotations

import itertools

import numpy as np
import pytest

from rendering.gl_programs.extruded_spectrum_program import (
    EXTRUDED_CEILING, EXTRUDED_MAX_TILT, EXTRUDED_MAX_TURN, EXTRUDED_SHADOW_LENGTHS,
    extruded_fit, extruded_footprint, extruded_height, extruded_project, extruded_reach, extruded_shadow_corners,
    extruded_shadow_kept, extruded_shadow_length)
from tests.test_qtquick_extruded_spectrum import H, W, _snapshot, _with_bar_alpha

_VIEWS = [(tilt * EXTRUDED_MAX_TILT, turn * EXTRUDED_MAX_TURN)
          for tilt, turn in itertools.product((0.0, 0.22, 0.6, 1.0), (-1.0, -0.6, -0.15, 0.0, 0.3, 0.8))]
_BARE = dict(extruded_spectrum_reflection=0.0, spectrum_ghosting_enabled=False, extruded_spectrum_allow_overflow=True)
_STRENGTH = 0.8


def test_it_lies_on_the_floor_from_the_foot_away_and_grows_with_the_bar():
    depth, before = 0.2, 0.0
    for height in (0.1, 0.4, 0.9):
        for length in (0.9, -0.9):
            points = np.array(extruded_shadow_corners(-0.05, 0.05, height, depth, length))
            assert (points[:, 1] == 0.0).all()                       # on the floor
            assert np.ptp(points[:, 0]) < 0.1 + 0.2 * height         # straight: no wider than its soft edges
            behind, ahead = -points[:, 2].min() - depth, points[:, 2].max()
            assert min(behind, ahead) == 0.0                         # to one side only, from under the bar
            assert max(behind, ahead) == (behind if length > 0 else ahead)
        assert max(behind, ahead) > max(before, 0.8 * height)
        before = max(behind, ahead)
    assert extruded_shadow_corners(-0.05, 0.05, 0.9, depth, 0.0) == []


def _length(turn, reach="Distant"):
    return extruded_shadow_length(EXTRUDED_SHADOW_LENGTHS[reach], turn * EXTRUDED_MAX_TURN)


@pytest.mark.parametrize("reach", sorted(EXTRUDED_SHADOW_LENGTHS))
@pytest.mark.parametrize("tilt", (0.1, 0.2222, 0.5, 0.9))
def test_it_lies_on_the_far_side_of_the_row_from_every_view(tilt, reach):
    """23 Dec 2026 (operator): behind the bars, not toward us. On the floor, farther from the eye is higher in the picture."""
    depth, height = 0.1, 0.5
    for turn in np.linspace(-1.0, 1.0, 41):
        length = _length(turn, reach)
        if abs(abs(turn) - 0.5) < 0.02:                              # along the row there is no far side
            assert abs(length) < 0.12
            continue
        foot, end = ((0.0, 0.0, -depth), (0.0, 0.0, -depth - length * height)) if length > 0.0 else (
            (0.0, 0.0, 0.0), (0.0, 0.0, -length * height))
        view = tilt * EXTRUDED_MAX_TILT, turn * EXTRUDED_MAX_TURN
        assert extruded_project(end, *view)[1] > extruded_project(foot, *view)[1]


def test_it_changes_sides_without_a_jump_and_lies_longest_square_on():
    turns = np.linspace(-1.0, 1.0, 1441)                             # a quarter of a degree a step
    lengths = np.array([_length(turn) for turn in turns])
    assert np.abs(np.diff(lengths)).max() < 0.01
    assert lengths.max() == _length(0.0) and lengths.min() == _length(1.0) == -_length(0.0)
    assert np.sum(np.diff(np.sign(lengths[np.abs(lengths) > 1e-9])) != 0) == 2          # once a side, along the row
    assert all(abs(_length(turn, "Nearby")) < abs(_length(turn)) for turn in (0.0, 0.2, 0.7, 1.0))


@pytest.mark.parametrize("tilt", (0.0, 0.2222, 0.35, 0.45))
def test_up_to_a_middling_tilt_it_stays_below_its_bars_top_in_the_picture(tilt):
    """Longer, it stood over the picture above the bars as dark beams (23 Dec 2026)."""
    depth = 0.1
    for turn, height in itertools.product((0.0, 0.1, -0.1, 0.9, 1.0), (0.2, 0.5, 0.95)):
        view, length = (tilt * EXTRUDED_MAX_TILT, turn * EXTRUDED_MAX_TURN), _length(turn)
        end = (0.0, 0.0, -depth - length * height if length > 0.0 else -length * height)
        assert extruded_project(end, *view)[1] < max(
            extruded_project((0.0, height, z), *view)[1] for z in (0.0, -depth))


@pytest.mark.parametrize("reach_of", sorted(EXTRUDED_SHADOW_LENGTHS))
def test_the_target_the_edit_frame_and_the_fitted_scene_hold_it_from_every_side(reach_of):
    field, centre, half_span, depth = (0.0, 0.0, 640.0, 220.0), 320.0, 1.3, 0.12
    levels, peaks, first, step, half_width = (0.25, 0.7, 0.48, 0.3), (0.6, 0.8, 0.48, 0.9), -1.2, 0.8, 0.055
    outgrown = 0
    for tilt, turn in _VIEWS:
        length = extruded_shadow_length(EXTRUDED_SHADOW_LENGTHS[reach_of], turn)
        fit = extruded_fit(half_span, depth, tilt, 0.0, field[2] / field[3], turn, True, length)
        args = (field, centre, half_span, depth, tilt, turn, fit, 0.0)
        reach, without = extruded_reach(*args, length), extruded_reach(*args)
        edit = extruded_footprint(field, centre, first, step, half_width, depth, tilt, turn, fit, levels, peaks, 1.0,
                                  body_visible=False, ghost_alpha=0.5, reflection=0.0, shadow=length)
        for index, peak in enumerate(peaks):                     # a ghost casts too, so its peak is the shadow's end
            middle = first + index * step
            for point in extruded_shadow_corners(middle - half_width, middle + half_width, extruded_height(peak, 1.0),
                                                 depth, length):
                x, y, _ = extruded_project(point, tilt, turn)
                x, y = centre + x * fit[0] * field[3], field[1] + field[3] - (fit[1] + y * fit[0]) * field[3]
                for left, top, right, bottom in (reach, edit):
                    assert left - 1e-7 <= x <= right + 1e-7 and top - 1e-7 <= y <= bottom + 1e-7
                outgrown += not (without[0] <= x <= without[2] and without[1] <= y <= without[3])
        # Kept to the card, the scene makes room for as much of it as the row can spare, and all that is drawn is inside.
        view = (half_span, depth, tilt, 0.0, 3.0, turn, False)
        kept = extruded_shadow_kept(*view, length)
        scale, floor = extruded_fit(*view, kept)
        assert 0.0 <= kept / length <= 1.0 and scale > 0.8 * extruded_fit(*view)[0]
        for point in extruded_shadow_corners(-half_span, half_span, EXTRUDED_CEILING, depth, kept):
            x, y, _ = extruded_project(point, tilt, turn)
            assert abs(x * scale) <= 1.5 + 1e-9 and -1e-9 <= floor + y * scale <= 1.0 + 1e-9
    assert outgrown > 20                                         # the bounds without it would have cut it


def test_only_its_option_draws_it_and_nothing_casts_one_that_does_not_show():
    from rendering.native.extruded_spectrum_program import pass_names, variant_of

    on = dict(extruded_spectrum_shadow_enabled=True, extruded_spectrum_shadow_strength=_STRENGTH)
    names = pass_names(variant_of(_snapshot(**on, extruded_spectrum_reflection=0.6)))
    assert names[0] == "shadow"                          # under everything that stands on the floor
    assert "shadow" not in pass_names(variant_of(_snapshot(**{**on, "extruded_spectrum_shadow_enabled": False})))
    assert "shadow" not in pass_names(variant_of(_snapshot(**{**on, "extruded_spectrum_shadow_strength": 0.0})))
    unseen = _with_bar_alpha(_snapshot(**on, extruded_spectrum_colouring="Bar Colours"), fill_alpha=0, border_alpha=0)
    assert "shadow" not in pass_names(variant_of(unseen))


def _shade(shot_of=_snapshot, **parameters):
    """How much of a white floor the shadow alone takes, a pixel (0..1): the frame with it against the one without."""
    from tools._native_snapshot_capture import draw, open_capture

    frames = []
    for enabled in (False, True):
        capture = open_capture(W, H, background=(255, 255, 255))
        try:
            shot = shot_of(extruded_spectrum_shadow_enabled=enabled, **{**_BARE, **parameters})
            frames.append(draw(capture, shot, (W, H), mode="extruded_spectrum")[..., :3].astype(np.float32).mean(-1))
        finally:
            capture.close()
    return (frames[0] - frames[1]) / np.maximum(frames[0], 1.0)


@pytest.mark.qt
def test_its_pixels_lie_behind_the_bars_no_darker_than_asked_and_longer_when_distant(qt_app):
    view = dict(extruded_spectrum_tilt=0.75, extruded_spectrum_turn=0.08, extruded_spectrum_shadow_strength=_STRENGTH)
    far = _shade(**view, extruded_spectrum_shadow_reach="Distant")
    near = _shade(**view, extruded_spectrum_shadow_reach="Nearby")
    for shade in (near, far):
        assert shade.min() > -0.02                                   # it only darkens
        # Side by side the bars' shadows meet and never add up past the strength asked for.
        assert 0.75 * _STRENGTH < shade.max() < _STRENGTH + 0.02
    assert (far > 0.1).sum() > 1.3 * (near > 0.1).sum() > 500
    # Turned right round, it lies on the other side of the bars: behind them for the viewer again. Along the row, none.
    front, back, along = (_shade(**{**view, "extruded_spectrum_turn": turn}, extruded_spectrum_shadow_reach="Distant")
                          for turn in (0.0, 1.0, 0.5))
    rows = np.arange(H)[:, None]
    middle = [float((rows * (s > 0.1)).sum() / (s > 0.1).sum()) for s in (front, back)]
    assert abs(middle[0] - middle[1]) < 0.05 * H and max(middle) < 0.6 * H
    assert (along > 0.1).sum() < 0.1 * min((front > 0.1).sum(), (back > 0.1).sum())


@pytest.mark.qt
def test_its_edge_is_sharp_at_the_foot_and_soft_far_from_it(qt_app):
    """Seen from straight above: how steeply the shade falls off across the side of a strip, a pixel, near the foot and
    half way out."""
    shade = _shade(extruded_spectrum_tilt=1.0, extruded_spectrum_turn=0.0, extruded_spectrum_shadow_strength=1.0,
                   extruded_spectrum_shadow_reach="Distant", extruded_spectrum_depth=0.25)
    rows = np.flatnonzero((shade > 0.3).any(axis=1))
    foot, tip = rows.max(), rows.min()
    assert tip < foot - 60                                           # straight up the picture, away from the bars
    steep = [float(np.abs(np.diff(shade[row])).max() / shade[row].max()) for row in (foot - 6, (foot + tip) // 2)]
    assert steep[0] > 0.4 and steep[1] < 0.5 * steep[0], steep


@pytest.mark.qt
def test_a_ghost_casts_a_lighter_shadow_past_its_bars(qt_app):
    """The ghost column on a bar is see-through: past the bar's own shadow lies a fainter one, and none without ghosts."""
    from dataclasses import replace

    def with_peaks(**parameters):
        shot = _snapshot(**parameters)
        logical, state = shot.logical, shot.logical.mode_state
        return replace(shot, logical=replace(
            logical, common=replace(logical.common, bars=tuple(0.2 for _ in logical.common.bars)),
            mode_state=replace(state, peaks=tuple(0.45 for _ in state.peaks))))

    view = dict(extruded_spectrum_tilt=1.0, extruded_spectrum_turn=0.0, extruded_spectrum_shadow_strength=1.0,
                extruded_spectrum_shadow_reach="Nearby", spectrum_ghost_alpha=0.5)
    with_ghost = _shade(with_peaks, **{**view, "spectrum_ghosting_enabled": True})
    without = _shade(with_peaks, **view)
    past = (without < 0.02) & (with_ghost > 0.05)
    assert past.sum() > 500
    assert with_ghost[past].max() < 0.6 * without.max()


@pytest.mark.qt
@pytest.mark.parametrize("turn", (0.0, 1.0))
def test_it_and_the_mirror_image_do_not_cross(qt_app, turn):
    """The mirror image comes toward the viewer and the shadow goes away: a glossy floor takes nothing from it."""
    view = dict(extruded_spectrum_tilt=0.75, extruded_spectrum_turn=turn, extruded_spectrum_shadow_strength=_STRENGTH,
                extruded_spectrum_shadow_reach="Distant")
    plain, glossy = _shade(**view), _shade(**{**view, "extruded_spectrum_reflection": 1.0})
    deep = [int((shade > 0.5).sum()) for shade in (plain, glossy)]
    assert deep[0] > 500 and deep[1] > 0.8 * deep[0], deep
