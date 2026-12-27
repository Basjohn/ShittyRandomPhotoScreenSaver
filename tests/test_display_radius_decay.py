"""Decay: after the display filter, the drawn radius rises at once and falls slowly.

Qt-free. ``display_radius_filter.decay_step`` is shared by Bubble and Extruded Bubble; both draw the filter's own output
when Decay is 0, and with Decay never draw less than it (an envelope over the same filtered radius), so a swell arrives
on the same tick and only the fall is slowed.
"""
from __future__ import annotations

from dataclasses import replace
import math

import pytest

from tools.visualizer_replay.eb_simulation_support import simulation_module
from widgets.spotify_visualizer import display_radius_filter as f

DT = 1.0 / 90.0


def test_decay_zero_and_rises_draw_the_filter_output():
    assert f.decay_step(1.0, 0.6, DT, 0.0) == 0.6
    assert f.decay_step(1.0, 1.4, DT, 1.0) == 1.4
    assert f.decay_step(0.0, 0.6, DT, 1.0) == 0.6


def test_decay_falls_slower_with_more_decay_and_never_below_the_target():
    drawn = {decay: 1.0 for decay in (0.25, 0.5, 1.0)}
    for _ in range(9):                                       # 100 ms toward 0.5
        drawn = {decay: f.decay_step(value, 0.5, DT, decay) for decay, value in drawn.items()}
    assert 0.5 < drawn[0.25] < drawn[0.5] < drawn[1.0] < 1.0
    expected = 0.5 + 0.5 * math.exp(-9 * DT / f.DECAY_MAX_S)
    assert drawn[1.0] == pytest.approx(expected)


def test_decay_does_not_depend_on_the_frame_rate():
    at_90 = f.decay_step(1.0, 0.5, DT, 0.6)
    at_180 = f.decay_step(f.decay_step(1.0, 0.5, DT / 2.0, 0.6), 0.5, DT / 2.0, 0.6)
    assert at_90 == pytest.approx(at_180)


def _bubble_pair(targets, decay):
    from widgets.spotify_visualizer.bubble_simulation import BubbleSimulation, BubbleState

    sim = BubbleSimulation.__new__(BubbleSimulation)
    sim._last_tick_dt = DT
    sim._tracked_big_smoothing_rate_hz = sim._tracked_big_smoothing_mix = sim._tracked_big_smoothing_step = 0.0
    plain, slow = BubbleState(x=0.0, y=0.0, radius=1.0), BubbleState(x=0.0, y=0.0, radius=1.0)
    return [(sim._apply_display_radius_smoothing(plain, t, 0.5),
             sim._apply_display_radius_smoothing(slow, t, 0.5, decay=decay)) for t in targets]


def _beats(ticks):
    return [1.0 + 0.8 * (tick % 30 < 4) + (0.1 if tick % 2 else -0.1) for tick in range(ticks)]


def test_bubble_decay_zero_is_the_plain_filter():
    assert all(a == b for a, b in _bubble_pair(_beats(240), 0.0))


def test_bubble_decay_rises_with_the_filter_and_falls_slower():
    pairs = _bubble_pair(_beats(240), 0.6)
    assert all(slow >= plain - 1e-12 for plain, slow in pairs)
    beat_ticks = [i for i in range(240) if i % 30 == 0 and i]
    assert all(pairs[i][1] == pairs[i][0] for i in beat_ticks)            # a beat's first tick is drawn as without
    assert sum(slow - plain for plain, slow in pairs) > 1.0                # the fall between beats is held up
    steps = [abs(b[1] - a[1]) for a, b in zip(pairs, pairs[1:])]
    plain_steps = [abs(b[0] - a[0]) for a, b in zip(pairs, pairs[1:])]
    assert sum(steps) < 0.8 * sum(plain_steps)                              # less churn on screen


def test_extruded_bubble_decay_is_display_only_and_an_envelope():
    mod = simulation_module()
    plain, slow = mod.ExtrudedBubbleSimulation(1005), mod.ExtrudedBubbleSimulation(1005)
    controls = mod.ExtrudedBubbleControls(large_count=(5, 5), mid_count=(8, 8), smoothing=0.55,
                                          stream_speed=(0.02, 0.20), drift=(0.1, 0.8), collision_scope='all',
                                          breathing=(0.1, 0.6), small_pulse=(0.1, 0.8))
    held = False
    for tick in range(360):
        level = 0.5 + (0.12 if tick % 2 else -0.12) + (0.3 if tick % 90 < 10 else 0.0)
        music = mod.MusicInput(1 / 90, True, 1, (), (level, level * 0.8, level * 0.6))
        plain.advance(music, controls)
        slow.advance(music, replace(controls, decay=0.6))
        for x, y in zip(plain._bubbles, slow._bubbles, strict=True):
            assert x.ident == y.ident and x.current_radius == y.current_radius and (x.x, x.y, x.z) == (y.x, y.y, y.z)
            assert y.visual_radius >= x.visual_radius - 1e-9
            held = held or y.visual_radius > x.visual_radius + 1e-4
    assert held


# --------------------------------------------------------------------------------------------------------- Soft Fall
def _fall(soft, dt=DT, seconds=0.5):
    drawn, speed, said = 1.0, 0.0, [1.0]
    for _ in range(round(seconds / dt)):
        drawn, speed = f.soft_fall(drawn, speed, 0.5, dt, 0.8, soft)
        said.append(drawn)
    return said


def test_a_soft_fall_rises_at_once_begins_gently_and_never_goes_below_the_target():
    assert f.soft_fall(1.0, 3.0, 1.4, DT, 0.8, 0.5) == (1.4, 0.0)
    said = _fall(0.5)
    steps = [a - b for a, b in zip(said, said[1:])]
    assert all(step >= 0.0 for step in steps) and min(said) >= 0.5 and said[-1] < 0.65
    plain = 1.0 - f.decay_step(1.0, 0.5, DT, 0.8)
    assert steps[0] < 0.15 * plain                                       # today's first step is its largest: the jerk
    assert max(abs(b - a) for a, b in zip(steps, steps[1:])) < 0.15 * plain


def test_a_soft_fall_is_never_faster_than_decay_alone_so_it_never_catches_the_target_up():
    """Carried past Decay's speed it reached the filter's size, and every small rise inside a fall showed (audit, 27 Dec)."""
    drawn, speed, plain = 1.0, 0.0, 1.0
    for tick in range(90):
        target = 0.5 + (0.03 if tick % 12 > 8 else 0.0)                    # small rises while it falls
        before, (drawn, speed), plain = drawn, f.soft_fall(drawn, speed, target, DT, 0.8, 0.5), f.decay_step(plain, target, DT, 0.8)
        assert target < drawn <= before and drawn >= plain - 1e-12


def test_softer_begins_slower_and_the_frame_rate_does_not_matter():
    assert _fall(1.0)[9] > _fall(0.5)[9] > _fall(0.1)[9]
    assert _fall(0.5)[-1] == pytest.approx(_fall(0.5, DT / 2.0)[-1], abs=0.01)


def _large_and_small(**changes):
    from tests.test_extruded_bubble_swell import STREAM, _big, _run, _small

    return _run(replace(STREAM, **changes), _big(), _small())


def test_a_large_bubble_begins_to_shrink_gently_and_its_swells_arrive_as_they_did():
    now, soft = _large_and_small(), _large_and_small(soft_fall=0.5)

    def lets_go(said):
        size = [step[1][1] for step in said]
        moves = [b - a for a, b in zip(size, size[1:])]
        return max(a - b for a, b in zip(moves, moves[1:]) if a <= 1e-3 and b < 0.0)

    assert lets_go(soft) < 0.35 * lets_go(now)

    def swells(said):
        size = [step[1][1] for step in said]
        return [k for k in range(1, len(size)) if size[k] - size[k - 1] > 0.05]

    assert swells(now) and min(swells(soft)) <= min(swells(now))
    assert max(step[1][1] for step in soft) >= 0.97 * max(step[1][1] for step in now)
    assert [step[2] for step in soft] == [step[2] for step in now]        # a small one is drawn as it was, to the bit


def test_a_dip_too_short_to_be_a_fall_is_not_drawn_with_a_soft_fall_either():
    """Tried without the filter's band, every tremor of the music came through (audit, 27 Dec)."""
    from tests.test_extruded_bubble_swell import STREAM, _big, _run

    def sinks(soft):
        size = [step[1][1] for step in _run(replace(STREAM, soft_fall=soft), _big(), beats=False, seconds=3.3, dip=0.1)]
        return size[269] - min(size[269:])

    assert sinks(0.0) < 0.002 and sinks(0.5) < 0.002


def test_the_presets_value_reaches_the_bubbles():
    from core.settings.default_contract import require_canonical_default
    from widgets.spotify_visualizer.extruded_bubble_frame_runtime import controls_from_parameters

    own = dict(require_canonical_default("widgets.spotify_visualizer"))
    assert controls_from_parameters({**own, "extruded_bubble_soft_fall": 0.7}).soft_fall == 0.7
