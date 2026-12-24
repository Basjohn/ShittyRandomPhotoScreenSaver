"""A shader's clock stays as fine after days as at the start, and nothing jumps when its count or a pace comes round."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pytest

from rendering.gl_programs.steady_clock import PACES, ROUND, STEADY_CLOCK_GLSL, TICKS, steady

ROOT = Path(__file__).resolve().parents[1]
#: After so many seconds the count of ticks begins again.
AROUND = 2.0 ** 32 / TICKS


def _runs(seconds, pace: float) -> np.ndarray:
    """``clockRuns`` in the numbers a card has: 32-bit floats and whole numbers that go round."""
    high, low = np.array([steady(float(s)) for s in seconds], np.float32).T
    own = np.uint32(np.float32(abs(pace)) * np.float32(PACES) + np.float32(0.5))
    with np.errstate(over="ignore"):
        at = ((high.astype(np.uint32) << np.uint32(16)) + low.astype(np.uint32)) * own + ((low - np.floor(low)) * np.float32(own)).astype(np.uint32)
    return math.copysign(1.0, pace) * at.astype(np.float32) / np.float32(2 ** 32 // ROUND)


def _steps(values: np.ndarray) -> np.ndarray:
    return (np.diff(values.astype(np.float64)) + ROUND / 2) % ROUND - ROUND / 2


@pytest.mark.parametrize("pace", (0.037, 0.46, 3.1, 7.0, -30.0, 90.0))
@pytest.mark.parametrize("start", (0.0, 86400.0, 3 * 86400.0, 60 * 86400.0, AROUND - 0.5, 1000.0 * 86400.0))
def test_every_frame_moves_as_far_after_days_as_at_the_start(pace, start):
    steps = _steps(_runs(start + np.arange(181) / 90.0, pace))
    meant = pace / 90.0
    assert np.abs(steps - meant).max() < max(0.02 * abs(meant), 2e-4), (steps.min(), steps.max(), meant)
    assert steps.sum() == pytest.approx(2.0 * pace, abs=max(2e-3 * abs(pace), 2.0 / PACES * 2 + 1e-3))


def test_a_float_of_seconds_does_grow_coarse():
    """Control: what the clock is there for."""
    now = (3 * 86400.0 + np.arange(181) / 90.0).astype(np.float32)
    assert np.diff(now).max() > 1.3 / 90.0 and np.diff(now).min() == 0.0


def test_the_card_says_what_the_numbers_here_say(qt_app):
    from tests.test_scene3d_glsl_mirrors import _GlslProbe

    paces, at = (0.037, 3.1, -30.0, 90.0), [5.0, 86400.0 + 0.3, 3 * 86400.0 + 1 / 90.0, AROUND - 0.001, AROUND + 0.25]
    probe = _GlslProbe()
    try:
        for pace in paces:
            seen = probe.run("FragColor = vec4(clockRuns(arg(0).xy, arg(0).z), clockTurns(arg(0).xy, arg(0).z, 3.25), clockSwings(arg(0).xy, arg(0).z), clockRound(-513.0));",
                             [[(*steady(s), pace)] for s in at], STEADY_CLOCK_GLSL)
            runs = _runs(at, pace)
            assert seen[:, 0] == pytest.approx(runs, abs=2e-3)
            assert seen[:, 1] == pytest.approx((runs + 3.25) % ROUND, abs=2e-3)
            assert np.sin(seen[:, 2]) == pytest.approx(np.sin(2 * math.pi * _runs(at, pace / (2 * math.pi)).astype(float)), abs=0.02)
            assert (seen[:, 3] == 511.0).all()
    finally:
        probe.close()


def test_concrete_rain_never_works_anything_out_from_a_float_of_seconds():
    """No reader takes the count apart by hand: a new one that did would be smooth on the day it was built and jump two days on."""
    for path in sorted((ROOT / "rendering/gl_programs").glob("concrete_*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            bare = re.sub(r"clock(Runs|Turns|Swings)\((SECONDS|FALLING|WEATHER),", "", line)
            if not line.startswith(("CLOCKS_GLSL", "#")):
                assert not re.search(r"\b(SECONDS|FALLING|WEATHER)\b|u_clock\.|u_waves\.[zw]", bare), (path.name, line[:120])
