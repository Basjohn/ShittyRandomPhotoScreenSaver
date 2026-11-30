"""Qt-free candidate gate: smoothing may change only the stable-ID displayed radius.

Run on Windows: py -3.14 tests/test_extruded_bubble_display_only_smoothing.py
No native renderer or recorded-audio acceptance is implied by passing.
"""
from __future__ import annotations

from dataclasses import replace
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.visualizer_replay.eb_simulation_support import simulation_module


def test_display_only_smoothing():
    mod = simulation_module()
    raw = mod.ExtrudedBubbleSimulation(1005)
    soft = mod.ExtrudedBubbleSimulation(1005)
    controls = mod.ExtrudedBubbleControls(
        large_count=(5, 5), mid_count=(8, 8), smoothing=0.0,
        stream_speed=(0.02, 0.20), drift=(0.1, 0.8),
        collision_scope='all', breathing=(0.1, 0.6), small_pulse=(0.1, 0.8),
    )
    differing = False
    for tick in range(390):
        bands = ((0.08, 0.12, 0.06) if tick < 90 else
                 (0.78, 0.55, 0.35) if tick < 180 else
                 (0.25, 0.2, 0.12) if tick < 280 else (0.68, 0.7, 0.5))
        music = mod.MusicInput(1 / 90, True, 1, (), bands)
        a = raw.advance(music, controls)
        b = soft.advance(music, replace(controls, smoothing=1.0))
        # Music, movement, ray/light and emission OWNED data must remain identical.
        for key in ('level', 'flash', 'stream_speed', 'drift', 'emission', 'sustain',
                    'travel', 'rays', 'shimmer', 'motion_phase'):
            assert math.isclose(getattr(a, key), getattr(b, key), rel_tol=0, abs_tol=1e-10), (tick, key)
        assert a.stream == b.stream
        assert len(raw._bubbles) == len(soft._bubbles)
        assert raw._clusters.keys() == soft._clusters.keys()
        assert raw._contacts == soft._contacts
        for x, y in zip(raw._bubbles, soft._bubbles):
            assert x.ident == y.ident and x.large == y.large
            for key in ('x', 'y', 'z', 'radius', 'current_radius', 'alpha', 'cluster', 'leaving', 'popping'):
                v, w = getattr(x, key), getattr(y, key)
                assert math.isclose(v, w, rel_tol=0, abs_tol=1e-9) if isinstance(v, float) else v == w, (tick, x.ident, key)
            if abs(x.visual_radius-y.visual_radius)>0.005:
                differing = True
    assert differing, 'Smoothing needs to visibly affect the displayed radius rather than becoming inert'



def test_smoothing_off_draws_the_physical_radius():
    mod = simulation_module()
    sim = mod.ExtrudedBubbleSimulation(1005)
    controls = mod.ExtrudedBubbleControls(
        large_count=(5, 5), mid_count=(8, 8), smoothing=0.0,
        stream_speed=(0.02, 0.20), drift=(0.1, 0.8),
        collision_scope='all', breathing=(0.1, 0.6), small_pulse=(0.1, 0.8),
    )
    for tick in range(120):
        bands = (0.08, 0.12, 0.06) if tick % 30 < 15 else (0.78, 0.55, 0.35)
        sim.advance(mod.MusicInput(1 / 90, True, 1, (), bands), controls)
        assert all(b.visual_radius == b.current_radius for b in sim._bubbles)


def _eb_path(targets, amount, start=1.0):
    from widgets.spotify_visualizer import display_radius_filter as f
    mod = simulation_module()
    dt = 1 / 90
    shown, latch, direction, speed, hold, path = start, 0.0, 0, 0.0, 0.0, []
    for target in targets:
        shown, latch, direction, speed, hold, _held = f.step(shown, latch, direction, speed, hold, target, 1.0,
                                                             amount, dt, mod.DISPLAY_REVERSAL_BAND, f.speed_alpha(dt))
        path.append(shown)
    return path


def test_smoothing_lets_a_beat_through_at_once_both_ways():
    """A swell and a fall on a beat are mostly drawn on their first frame, at the presets' Smoothing and at the top."""
    for amount in (0.55, 1.0):
        up = _eb_path([1.6] * 3, amount)
        assert up[0] - 1.0 > 0.5 * 0.6 and 1.6 - up[2] < 0.1 * 0.6
        down = _eb_path([1.6] * 30 + [1.0] * 3, amount)[30:]
        assert 1.6 - down[0] > 0.5 * 0.6 - mod_band(amount) and down[2] - 1.0 < 0.1 * 0.6 + mod_band(amount)


def mod_band(amount):
    return simulation_module().DISPLAY_REVERSAL_BAND * amount


def test_smoothing_hides_wobble_inside_the_band():
    amount = 0.55
    wobble = 0.4 * mod_band(amount)
    path = _eb_path([1.2 + (wobble if i % 2 else -wobble) for i in range(90)], amount)
    steps = [b - a for a, b in zip(path, path[1:]) if abs(b - a) > 1e-9]
    flips = sum(1 for a, b in zip(steps, steps[1:]) if (a > 0) != (b > 0))
    assert flips <= 2
    assert max(path[10:]) - min(path[10:]) < 2.0 * wobble



def test_a_held_offset_settles_to_rest():
    """A fall smaller than the band (a pause onto the rest, a sag) still reaches the target within about a second."""
    amount = 0.55
    small = 0.6 * mod_band(amount)
    path = _eb_path([1.4] * 30 + [1.4 - small] * 120, amount)
    assert abs(path[-1] - (1.4 - small)) < 0.05 * small


if __name__ == '__main__':
    test_display_only_smoothing()
    print('DISPLAY_ONLY_SMOOTHING_CANDIDATE: PASS; visual acceptance still outstanding')
