"""The struck water's reference (``core/surface_field.py``, N6.1): what its steps are, whatever the frames. The core's own
steps are checked against it by ``native/core/python/surface_field_check.py``, which needs a GPU."""
from __future__ import annotations

import numpy as np
import pytest

from core import surface_field as field

FIELD = field.SurfaceField((48, 40), .01, speed=.4, skin=.6, seed=3)


def _made(splits) -> list[int]:
    before, made = None, []
    for steps in splits:
        made += [step for _slot, step in field.steps_made(before, steps)]
        before = steps
    return made


def test_the_steps_are_the_same_however_the_frames_split_them():
    first = _made([4])
    assert first == [1, 2, 3, 4]                                  # new storage runs every slot
    whole = first + list(range(5, 41))
    for stride in (1, 2, 3, 4):
        assert _made([4, *range(4 + stride, 41, stride)]) == whole[:len(range(4 + stride, 41, stride)) * stride + 4]
    assert _made([4, 5, 9, 9, 10, 14]) == list(range(1, 15))       # uneven, and a frame with nothing due


def test_a_gap_is_left_out_and_a_clock_that_goes_back_starts_again():
    assert _made([4, 104]) == [1, 2, 3, 4, 101, 102, 103, 104]
    assert _made([104, 10]) == [101, 102, 103, 104, 7, 8, 9, 10]


def test_each_due_step_runs_one_slot_and_no_more_run_than_there_are():
    for before in range(4, 20):
        for due in range(0, 9):
            ran = field.steps_made(before, before + due)
            assert len(ran) == min(due, field.SLOTS) and len({slot for slot, _step in ran}) == len(ran)


def _stepped(water, steps, hits=(), rate=60.):
    reference = field.Reference(FIELD, water)
    for step in range(1, steps + 1):
        reference.step(step, rate, .01, hits if step == 1 else ())
    return reference.state


def test_struck_water_stays_within_bounds_and_settles_when_nothing_falls():
    water = np.ones((40, 48))
    struck = _stepped(water, 240, rate=400.)
    assert np.isfinite(struck).all() and .0005 < np.abs(struck[..., 0]).max() < .1
    calm = field.Reference(FIELD, water)
    calm.state = struck
    for step in range(1000, 1600):
        calm.step(step, 0., 0.)
    # No ring is left; the little water the outer edge swallowed or gave still levels, without a slope to be seen.
    assert np.ptp(calm.state[..., 0]) < .02 * np.ptp(struck[..., 0])


def test_a_hit_spreads_out_from_where_it_lands_and_never_onto_land():
    water = np.ones((40, 48))
    water[:, 30:] = 0.
    state = _stepped(water, 30, hits=((-.1, 0., 1.),), rate=0.)
    assert not state[:, 30:].any()                                # the land holds nothing
    x, z = field.places(FIELD)
    away = np.hypot(x + .1, z)
    height = np.abs(state[..., 0])
    assert height[(away > .06) & (away < .12)].max() > 1e-5        # a ring has run out
    open_water = _stepped(np.ones((40, 48)), 30, hits=((-.1, 0., 1.),), rate=0.)
    assert open_water[:, 30:].any()                               # control: it would have gone there


def test_the_strikes_come_from_the_seed_and_the_steps_number_alone():
    one = [field.strikes(FIELD, step, 200., .01) for step in range(200)]
    assert one == [field.strikes(FIELD, step, 200., .01) for step in range(200)]
    other = field.SurfaceField(FIELD.cells, FIELD.cell, speed=.4, seed=4)
    assert one != [field.strikes(other, step, 200., .01) for step in range(200)]
    fallen = sum(map(len, one)) / 200. * field.STEPS_PER_SECOND
    assert 130. < fallen < 270.                                   # about as many a second as asked for


def test_a_wave_too_fast_for_its_cells_is_refused():
    with pytest.raises(ValueError, match="0.4 of a cell"):
        field.SurfaceField((48, 40), .001, speed=.4)
