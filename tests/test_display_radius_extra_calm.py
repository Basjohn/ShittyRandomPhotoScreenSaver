"""Extra Calm (Current_Plan 8.15): the display filter's band widens with the recent wobble, never holding a beat back.

Qt-free. The filter is ``widgets.spotify_visualizer.display_radius_filter``, shared by Bubble and Extruded Bubble; each
mode's own band, gain and cap are read from its module.
"""
from __future__ import annotations

from dataclasses import replace
import math

import pytest

from tools.visualizer_replay.eb_simulation_support import simulation_module
from widgets.spotify_visualizer import bubble_simulation, display_radius_filter as f

DT = 1.0 / 90.0


def _modes():
    eb = simulation_module()
    return {
        "bubble": (bubble_simulation.DISPLAY_REVERSAL_BAND, bubble_simulation.DISPLAY_CALM_GAIN,
                   bubble_simulation.DISPLAY_CALM_CAP, 1.0),
        "extruded_bubble": (eb.DISPLAY_REVERSAL_BAND, eb.DISPLAY_CALM_GAIN, eb.DISPLAY_CALM_CAP, 0.55),
    }


def _path(targets, mode, calm, dt=DT, start=1.0):
    band_ratio, gain, cap, amount = _modes()[mode]
    shown, latch, direction, speed, hold = start, 0.0, 0, 0.0, 0.0
    wobble, previous, raw_direction, path = 0.0, start, 0, []
    for target in targets:
        extra = 0.0
        if calm > 0.0:
            wobble, raw_direction = f.wobble_step(wobble, previous, raw_direction, target, 1.0, dt)
            extra = f.calm_band(wobble, calm, gain, cap, band_ratio, amount)
        previous = target
        shown, latch, direction, speed, hold, _held = f.step(shown, latch, direction, speed, hold, target, 1.0, amount,
                                                             dt, band_ratio, f.speed_alpha(dt), extra=extra)
        path.append(shown)
    return path


def _flips(path):
    steps = [b - a for a, b in zip(path, path[1:]) if abs(b - a) > 1e-6]
    return sum(1 for a, b in zip(steps, steps[1:]) if (a > 0) != (b > 0))


def _wobble(mode, ticks, size_of_band=1.2, centre=1.2):
    band_ratio, _gain, _cap, amount = _modes()[mode]
    size = size_of_band * band_ratio * amount / 2.0
    return [centre + (size if i % 2 else -size) for i in range(ticks)]


def test_calm_zero_is_the_plain_filter():
    for mode in _modes():
        targets = _wobble(mode, 90) + [1.8] * 10 + [1.0] * 30
        band_ratio, _gain, _cap, amount = _modes()[mode]
        shown, latch, direction, speed, hold, plain = 1.0, 0.0, 0, 0.0, 0.0, []
        for target in targets:
            shown, latch, direction, speed, hold, _ = f.step(shown, latch, direction, speed, hold, target, 1.0, amount,
                                                             DT, band_ratio, f.speed_alpha(DT))
            plain.append(shown)
        assert _path(targets, mode, 0.0) == plain


def test_the_wobble_estimate_follows_reversals_and_not_a_rise():
    wobble, previous, direction = 0.0, 1.0, 0
    for i in range(180):                                   # +-0.01 every tick: each reversal is a 0.02 step
        target = 1.0 + (0.01 if i % 2 else -0.01)
        wobble, direction = f.wobble_step(wobble, previous, direction, target, 1.0, DT)
        previous = target
    assert wobble == pytest.approx(0.02, rel=0.05)
    rise, previous, direction = 0.0, 1.0, 0
    for i in range(60):                                    # a swell moves one way: no reversal feeds the estimate
        target = 1.0 + 0.01 * i
        rise, direction = f.wobble_step(rise, previous, direction, target, 1.0, DT)
        previous = target
    assert rise == 0.0


def test_the_wobble_estimate_does_not_depend_on_the_frame_rate():
    """The same wobble speed reads the same at 90 Hz and at 180 Hz (half the step per tick)."""
    found = []
    for dt, step in ((DT, 0.02), (DT / 2.0, 0.01)):
        wobble, previous, direction = 0.0, 1.0, 0
        for i in range(int(2.0 / dt)):
            target = 1.0 + (step / 2.0 if i % 2 else -step / 2.0)
            wobble, direction = f.wobble_step(wobble, previous, direction, target, 1.0, dt)
            previous = target
        found.append(wobble)
    assert found[0] == pytest.approx(found[1], rel=0.05)


@pytest.mark.parametrize("mode", ["bubble", "extruded_bubble"])
def test_extra_calm_hides_wobble_just_wider_than_the_band(mode):
    targets = _wobble(mode, 270)
    plain, calm = _flips(_path(targets, mode, 0.0)[90:]), _flips(_path(targets, mode, 1.0)[90:])
    assert plain > 40                                      # the plain band lets it through (every few ticks)
    assert calm < 0.25 * plain


@pytest.mark.parametrize("mode", ["bubble", "extruded_bubble"])
def test_a_beat_after_wobble_still_arrives_at_once_both_ways(mode):
    for calm in (0.0, 1.0):
        up = _path(_wobble(mode, 180) + [1.8] * 3, mode, calm)[180:]
        # The widened band holds back at most its own width on the first tick (wobble of a tenth of the radius every
        # tick widens Bubble's to about a third); the second tick draws most of the beat, the third all of it.
        assert up[0] - 1.2 > 0.15 * 0.6 and up[1] - 1.2 > 0.85 * 0.6 and 1.8 - up[2] < 0.05 * 0.6, (calm, up)
        down = _path(_wobble(mode, 180, centre=1.8) + [1.2] * 3, mode, calm)[180:]
        assert 1.8 - down[0] > 0.15 * 0.6 and 1.8 - down[1] > 0.85 * 0.6 and down[2] - 1.2 < 0.05 * 0.6, (calm, down)


def test_extruded_bubble_extra_calm_draws_only_small_bubbles_differently():
    mod = simulation_module()
    plain = mod.ExtrudedBubbleSimulation(1005)
    calm = mod.ExtrudedBubbleSimulation(1005)
    controls = mod.ExtrudedBubbleControls(large_count=(5, 5), mid_count=(8, 8), smoothing=0.55,
                                          stream_speed=(0.02, 0.20), drift=(0.1, 0.8), collision_scope='all',
                                          breathing=(0.1, 0.6), small_pulse=(0.1, 0.8))
    small_differs = False
    for tick in range(360):
        level = 0.5 + (0.12 if tick % 2 else -0.12) + (0.3 if tick % 90 < 10 else 0.0)
        music = mod.MusicInput(1 / 90, True, 1, (), (level, level * 0.8, level * 0.6))
        plain.advance(music, controls)
        calm.advance(music, replace(controls, extra_calm=1.0))
        for x, y in zip(plain._bubbles, calm._bubbles, strict=True):
            assert x.ident == y.ident and x.current_radius == y.current_radius and (x.x, x.y, x.z) == (y.x, y.y, y.z)
            if x.large:
                assert x.visual_radius == y.visual_radius
            elif abs(x.visual_radius - y.visual_radius) > 1e-6:
                small_differs = True
    assert small_differs


def test_bubble_extra_calm_is_display_only():
    from widgets.spotify_visualizer.bubble_simulation import BubbleState, BubbleSimulation

    sim = BubbleSimulation.__new__(BubbleSimulation)
    sim._last_tick_dt = DT
    sim._tracked_big_smoothing_rate_hz = sim._tracked_big_smoothing_mix = sim._tracked_big_smoothing_step = 0.0
    plain, calm = BubbleState(x=0.0, y=0.0, radius=1.0), BubbleState(x=0.0, y=0.0, radius=1.0)
    drawn = []
    for target in _wobble("bubble", 270):
        drawn.append((sim._apply_display_radius_smoothing(plain, target, 1.0),
                      sim._apply_display_radius_smoothing(calm, target, 1.0, extra_calm=1.0)))
    assert _flips([d[1] for d in drawn[90:]]) < 0.25 * _flips([d[0] for d in drawn[90:]])
    assert all(math.isfinite(v) and v > 0.0 for pair in drawn for v in pair)
