"""Smoke as moving sheets (N6.3): the clock both frame rates share, and Waveform's smoke from its settings to the picture."""
from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
import pytest

from core import smoke_sheets as smoke
from rendering.native import loader
from tests.test_waveform_ribbon_mode import parameters

_P = "waveform_ribbon_"
_SIZE = (480, 270)
_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_AIR = smoke.SmokeAir()


def _run(rate: int, seconds: float, *, hits=(), amount=lambda _t: 1.0, speed: float = 1.5):
    clock, frames, travel = smoke.SmokeClock(), [], 0.0
    due = sorted(hits)
    for n in range(int(seconds * rate)):
        now, hit = (n + 1) / rate, 0.0
        while due and due[0] <= now:
            due.pop(0)
            hit = 1.0
        travel += speed / rate
        frames.append(clock.advance(1.0 / rate, _AIR, amount=amount(now), travel=travel, speed=speed, hit=hit, whirl=2.0))
    return frames


def test_the_frame_rate_changes_neither_the_steps_nor_the_air_nor_the_whirls():
    slow, fast = (_run(rate, 8.0, hits=(1.0, 1.5, 4.0, 7.0))[-1] for rate in (30, 90))
    assert abs(slow.step + slow.past - fast.step - fast.past) < 1e-6
    assert slow.moved == pytest.approx(fast.moved) and slow.amount == pytest.approx(fast.amount, abs=1e-3)
    assert len([w for w in slow.whirls if w[3] > 0.0]) == 3                # the hit at 1.5 s came too soon after another
    for one, other in zip(slow.whirls, fast.whirls):
        assert one == pytest.approx(other, abs=2.0)


def test_a_spot_never_stops_smoking_and_its_wicks_ride_with_the_ribbon():
    before = None
    for frame in _run(60, 12.0):
        shares = [share for _along, share, _serial in frame.rides]
        assert shares[0] + shares[1] == pytest.approx(1.0) == shares[2] + shares[3]
        for wick, (along, share, serial) in enumerate(frame.rides):
            if before is not None and before[wick][2] == serial:
                assert before[wick][0] - along == pytest.approx(1.5 / 60)  # as far as the ribbon went, no more
            elif before is not None:
                assert share < 1e-2                                        # it changes places while it lets nothing go
        before = frame.rides


def test_music_that_drops_out_for_a_frame_leaves_no_gap_in_the_smoke():
    frames = _run(60, 6.0, amount=lambda now: 0.0 if abs(now - 5.0) < 0.012 else 1.0)
    amounts = [frame.amount for frame in frames[240:]]
    assert min(amounts) > 0.95
    silent = _run(60, 12.0, amount=lambda now: 1.0 if now < 5.0 else 0.0)[-1]
    assert silent.amount < 0.01                                            # control: music that stays away does end it


def test_a_line_outlives_the_longest_life_there_is():
    from core.settings.visualizer_mode_settings import require_mode_settings

    controls = {c.key: c for c in require_mode_settings("waveform_ribbon").controls}
    assert controls[_P + "smoke_life"].high < smoke.LONGEST


def test_the_smoke_controls_reach_what_moves_it_and_what_draws_it():
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

    values = parameters()
    off = CompiledWaveformSettings(values)
    assert off.controls.smoke is None and off.base.smoke is None
    values.update({_P + "smoke_enabled": True, _P + "smoke_amount": [0.2, 0.8], _P + "smoke_rise": [0.5, 2.0],
                   _P + "smoke_wind": -1.0, _P + "smoke_life": 5.0, _P + "smoke_strands": 0.4})
    on = CompiledWaveformSettings(values)
    quiet, loud = on.controls.smoke.air(0.0), on.controls.smoke.air(1.0)
    assert (quiet.rise, loud.rise, quiet.wind) == pytest.approx((0.5, 2.0, -1.0))
    assert (on.controls.smoke.amount_at(0.0), on.controls.smoke.amount_at(1.0)) == pytest.approx((0.2, 0.8))
    assert (on.base.smoke.life, on.base.smoke.strands) == (5.0, 0.4)


def test_without_smoke_nothing_of_it_is_stored_run_or_drawn():
    from core.waveform_ribbon_scene import Recipe, SmokeLook
    from dataclasses import replace
    from rendering.quick.visualizer.native_route import _smoke_values

    recipe = Recipe()
    off, on = _smoke_values(recipe), _smoke_values(replace(recipe, smoke=SmokeLook()))
    assert set(off) == set(on) and all(on.values())
    assert not any(value for name, value in off.items() if name != "smoke_bytes")
    assert off["smoke_bytes"] == smoke.POINT_BYTES                          # a buffer has to hold something


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")
def test_the_drawn_smoke_is_seen_and_is_the_same_at_any_frame_rate(native_core):
    from core.settings.default_contract import require_canonical_default
    from rendering.quick.visualizer.native_capture import CaptureIdentity
    from tools._native_snapshot_capture import open_capture
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from ui.studio.waveform_adapter import WaveformStudioEvaluator

    capture = open_capture(*_SIZE)
    size = tuple(map(float, _SIZE))
    presentation = studio_presentation("waveform_ribbon", size, size, (), dpr=1.0)
    counter = iter(range(1, 10**6))
    base = {**dict(require_canonical_default("widgets.spotify_visualizer")), _P + "sparks_enabled": False,
            _P + "strands_enabled": False}

    def drawn(revision: int, rate: int, **changes):
        values = {**base, **{_P + key: value for key, value in changes.items()}}
        evaluator = WaveformStudioEvaluator()
        evaluator.set_viewport_extent(size)
        evaluator.select("peak")
        for n in range(int(3.0 * rate) + 1):
            frame = evaluator.evaluate(n / rate, values, revision=revision)
            rows = capture.capture(studio_snapshot(frame, presentation, next(counter)), CaptureIdentity("waveform_ribbon"),
                                   _SIZE, dpr=1.0)
        return np.asarray(rows)[..., :3].reshape(_SIZE[1], _SIZE[0], 3).astype(int)

    try:
        plain = drawn(1, 30)
        unused = drawn(2, 30, smoke_light=4.0, smoke_wind=3.0, smoke_whirls=3.0)
        slow = drawn(3, 30, smoke_enabled=True, smoke_amount=(1.0, 1.0), smoke_light=2.0)
        fast = drawn(4, 60, smoke_enabled=True, smoke_amount=(1.0, 1.0), smoke_light=2.0)
    finally:
        capture.close()
    assert np.array_equal(plain, unused)                    # off, the other controls draw nothing
    smoke_, apart = np.abs(slow - plain).sum(-1), np.abs(slow - fast).sum(-1)
    assert (smoke_ > 24).mean() > 0.01
    assert apart.mean() < 0.35 * smoke_.mean()
