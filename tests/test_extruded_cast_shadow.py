"""Extruded Spectrum's cast shadow: flat on the floor behind the bars, square to them, from their feet, as long as each
bar stands high (operator, 22 Dec 2026). The bounds that hold it, the pass that draws it, and its pixels."""
from __future__ import annotations

import itertools

import numpy as np
import pytest

from rendering.gl_programs.extruded_spectrum_program import (
    EXTRUDED_CEILING, EXTRUDED_MAX_TILT, EXTRUDED_MAX_TURN, EXTRUDED_SHADOW_LOOKS,
    extruded_fit, extruded_footprint, extruded_height, extruded_project, extruded_reach, extruded_shadow_corners,
    extruded_shadow_kept, extruded_shadow_length)
from tests.test_qtquick_extruded_spectrum import H, W, _snapshot, _with_bar_alpha

_VIEWS = [(tilt * EXTRUDED_MAX_TILT, turn * EXTRUDED_MAX_TURN)
          for tilt, turn in itertools.product((0.0, 0.22, 0.6, 1.0), (-1.0, -0.6, -0.15, 0.0, 0.3, 0.8))]
_BARE = dict(extruded_spectrum_reflection=0.0, spectrum_ghosting_enabled=False, extruded_spectrum_allow_overflow=True)
_STRENGTH = 0.8


def test_it_lies_on_the_floor_from_the_foot_back_and_grows_with_the_bar():
    depth, before = 0.2, 0.0
    for height in (0.1, 0.4, 0.9):
        points = np.array(extruded_shadow_corners(-0.05, 0.05, height, depth, 2.0))
        assert (points[:, 1] == 0.0).all()                       # on the floor
        assert points[:, 2].max() == 0.0                         # from the bar's own foot, never before it
        assert np.ptp(points[:, 0]) < 0.1 + 0.2 * height         # straight back: no wider than its soft edges
        behind = -points[:, 2].min() - depth
        assert behind > max(before, 1.9 * height)
        before = behind
    assert extruded_shadow_corners(-0.05, 0.05, 0.9, depth, 0.0) == []
    for view in _VIEWS:                                          # (level, both are as long as a shadow gets)
        near, distant = (extruded_shadow_length(EXTRUDED_SHADOW_LOOKS[reach], *view) for reach in ("Nearby", "Distant"))
        assert near < distant or (view[0] < 0.1 and near == distant)


def _ends(height, tilt, turn, reach="Distant", depth=0.1):
    """Where in the field (0 its foot, 1 its top) the shadow of a bar ``height`` high ends, and the bar's own top."""
    tilt, turn = tilt * EXTRUDED_MAX_TILT, turn * EXTRUDED_MAX_TURN
    length = extruded_shadow_length(EXTRUDED_SHADOW_LOOKS[reach], tilt, turn)
    scale, floor = extruded_fit(1.6, depth, tilt, 0.25, 3.3, turn, True, length)
    end, front, back = (floor + scale * extruded_project(point, tilt, turn)[1] for point in (
        (0.0, 0.0, -(depth + length * height)), (0.0, height, 0.0), (0.0, height, -depth)))
    return end, max(front, back)


@pytest.mark.parametrize("tilt", (0.18, 0.2222, 0.35, 0.5))
def test_an_ordinary_bars_shadow_ends_in_sight_from_the_front_and_from_behind(tilt):
    """23 Dec 2026: at one length for every view it hid behind its bar from the front and ran out of the window from
    behind, so nothing in it moved with the music."""
    for turn in (0.0, -0.1, 0.1):
        end, top = _ends(0.4, tilt, turn)
        assert top + 0.15 < end < 1.0                            # it comes out above its bar, inside the field
    for turn in (1.0, -0.9, 0.9):
        assert _ends(0.4, tilt, turn)[0] > -0.15                 # it ends at the field's foot or just past it
        assert _ends(0.95, tilt, turn)[0] < -0.2                 # and only a loud one runs on
        assert _ends(0.2, tilt, turn)[0] > _ends(0.4, tilt, turn)[0] + 0.1


@pytest.mark.parametrize("looks", sorted(EXTRUDED_SHADOW_LOOKS.values()))
def test_the_target_the_edit_frame_and_the_fitted_scene_hold_it_from_every_side(looks):
    field, centre, half_span, depth = (0.0, 0.0, 640.0, 220.0), 320.0, 1.3, 0.12
    levels, peaks, first, step, half_width = (0.25, 0.7, 0.48, 0.3), (0.6, 0.8, 0.48, 0.9), -1.2, 0.8, 0.055
    outgrown = 0
    for tilt, turn in _VIEWS:
        length = extruded_shadow_length(looks, tilt, turn)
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
        assert 0.0 <= kept <= length and scale > 0.8 * extruded_fit(*view)[0]
        for point in extruded_shadow_corners(-half_span, half_span, EXTRUDED_CEILING, depth, kept):
            x, y, _ = extruded_project(point, tilt, turn)
            assert abs(x * scale) <= 1.5 + 1e-9 and -1e-9 <= floor + y * scale <= 1.0 + 1e-9
    assert outgrown > 20                                         # the bounds without it would have cut it


def test_only_its_option_draws_it_and_nothing_casts_one_that_does_not_show():
    from rendering.native.extruded_spectrum_program import pass_names, variant_of

    on = dict(extruded_spectrum_shadow_enabled=True, extruded_spectrum_shadow_strength=_STRENGTH)
    names = pass_names(variant_of(_snapshot(**on, extruded_spectrum_reflection=0.6)))
    assert names[:2] == ["reflection", "shadow"]        # over what is seen in the floor, under everything on it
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
    view = dict(extruded_spectrum_tilt=0.45, extruded_spectrum_turn=0.12, extruded_spectrum_shadow_strength=_STRENGTH)
    far = _shade(**view, extruded_spectrum_shadow_reach="Distant")
    near = _shade(**view, extruded_spectrum_shadow_reach="Nearby")
    for shade in (near, far):
        assert shade.min() > -0.02                                   # it only darkens
        # Side by side the bars' shadows meet and never add up past the strength asked for.
        assert 0.75 * _STRENGTH < shade.max() < _STRENGTH + 0.02
    assert (far > 0.1).sum() > 1.3 * (near > 0.1).sum() > 500
    # Turned right round, the same shadow comes out on the viewer's side of the bars: it belongs to them, not to the view.
    front = _shade(**{**view, "extruded_spectrum_turn": 1.0}, extruded_spectrum_shadow_reach="Distant")
    back = _shade(**{**view, "extruded_spectrum_turn": 0.0}, extruded_spectrum_shadow_reach="Distant")
    rows = np.arange(H)[:, None]
    middle = [float((rows * (s > 0.1)).sum() / (s > 0.1).sum()) for s in (front, back)]
    assert middle[0] > middle[1] + 0.1 * H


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
def test_from_behind_it_shows_on_a_glossy_floor(qt_app):
    """There the bars' mirror image lies where their shadow does, and the shadow is not hidden by it. (The mirror image
    makes itself room below the bars, so the two pictures are compared by how much lies in deep shade.)"""
    view = dict(extruded_spectrum_tilt=0.35, extruded_spectrum_turn=1.0, extruded_spectrum_shadow_strength=_STRENGTH,
                extruded_spectrum_shadow_reach="Distant")
    plain, glossy = _shade(**view), _shade(**{**view, "extruded_spectrum_reflection": 1.0})
    deep = [int((shade > 0.5).sum()) for shade in (plain, glossy)]
    assert deep[0] > 500 and deep[1] > 0.8 * deep[0], deep
