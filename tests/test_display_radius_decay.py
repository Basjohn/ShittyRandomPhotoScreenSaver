"""Decay (Current_Plan 8.17): after the display filter, the drawn radius rises at once and falls slowly.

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
