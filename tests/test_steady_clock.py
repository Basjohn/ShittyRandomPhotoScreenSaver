"""A shader's clock stays as fine after days as at the start, and nothing jumps when its count or a pace comes round."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pytest

from core.steady_clock import PACES, ROUND, TICKS, steady
from rendering.gl_programs.steady_clock import STEADY_CLOCK_GLSL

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


def test_neon_lake_never_works_anything_out_from_a_float_of_seconds():
    """The same for its clocks (the scene's, the lake's, the sky's): each is asked for a pace, or handed on whole to the text that asks."""
    asked = r"clock(Runs|Turns|Swings|Cells)\((uTime|uWaterTime|time|clock),"
    handed = r"(basinSwell(Height)?|sceneHeightfieldWaterCurveCoordinates)\([^;]*?\b(uTime|uWaterTime|time)[,)]|(uniform )?vec2 (uTime|uWaterTime|uSkyClock|time|clock)[;,)]"
    whole = r"(?<=, )(uSkyClock|clock)(?=,)|^ +uSkyClock(?=,)"
    read = 0
    for path in (*sorted((ROOT / "rendering/gl_programs").glob("neon_*.py")), *(ROOT / f"rendering/gl_programs/{name}.py" for name in ("heightfield_glsl", "scene3d_sky"))):
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split("//")[0]
            read += len(re.findall(asked, code))
            bare = re.sub(handed, "", re.sub(asked, "", re.sub(whole, "", code)))
            assert not re.search(r"\b(uTime|uWaterTime|uSkyClock)\b|\bclock *[-+*/.]|[-+*/] +clock\b", bare), (path.name, line[:120])
            if path.name == "neon_swell.py" and ";" in code:
                assert not re.search(r"\btime\b", bare), (path.name, line[:120])
    assert read > 40


#: Extruded Bubble's clocks: each a way gone or a time, summed in Python and handed over whole.
EB_CLOCKS = ("uBeadTravel", "uSnowDrift", "uSpeckTravel", "uSurfaceTravel", "uKelpSway", "uTime", "uTrailTime", "uShimmer", "lantern_counts.yz")


def test_extruded_bubble_hands_its_clocks_on_whole():
    """Each is two numbers from ``steady`` and reaches nothing but a function that takes a clock."""
    names, read = "|".join(map(re.escape, EB_CLOCKS)), 0
    whole = rf"(?<=[(,])({names})(?=[,)])|(?<=, )({names})(?=[,)])"
    held = rf"uniform vec2 ({names});|\"({names})\"|^#define ({names}) \w+$|= ({names});"
    for path in sorted((ROOT / "rendering/gl_programs").glob("extruded_bubble_*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split("//")[0]
            read += len(re.findall(whole, code))
            if not line.startswith(("#:", "# ")):
                assert not re.search(rf"\b({names}|lantern_counts\.[yz]+)\b", re.sub(whole, "", re.sub(held, "", code))), (path.name, line[:120])
    assert read >= 3 * len(EB_CLOCKS)
    values = (ROOT / "rendering/native/extruded_bubble_values.py").read_text(encoding="utf-8")
    for name in EB_CLOCKS[:-1]:                          # the lanterns' lies among four numbers
        given = re.findall(rf'"{name}": (\w+)\(', values)
        assert given and set(given) <= {"steady", "kelp_sway"}, name
    assert "*steady(swim), sway)" in values


@pytest.mark.parametrize("start", (5.0, 86400.0, 60 * 86400.0, AROUND - 0.2))
def test_a_splash_grows_older_evenly_whatever_side_of_a_step_a_frame_falls(qt_app, start):
    """Its age is whole steps from the record and what the clock is past the newest: together they are the time."""
    from core.surface_field import STEPS_PER_SECOND, steps_due, steps_since
    from rendering.gl_programs import neon_rain
    from tests.test_scene3d_glsl_mirrors import _GlslProbe

    past = re.search(r"float now = .*?;", neon_rain._SPLASH).group()
    # Every 180th of a second, on a step and a hair to both sides of it.
    first = math.ceil(start * STEPS_PER_SECOND)
    times = sorted(first / STEPS_PER_SECOND + n / 180.0 + off for n in range(60) for off in (-2e-6, 0.0, 2e-6))
    rows = [[(*steady(t), *divmod(steps_due(t), 4096))] for t in times]
    probe = _GlslProbe()
    try:
        now = probe.run(f"ivec2 due = ivec2(0, 4096 * int(arg(0).z) + int(arg(0).w)); vec2 uTime = arg(0).xy; {past} FragColor = vec4(now);",
                        rows, STEADY_CLOCK_GLSL + neon_rain._HEAD.replace("#version 460 core\n", ""))[:, 0]
    finally:
        probe.close()
    age = np.array([steps_since(steps_due(times[0]), steps_due(t)) for t in times]) + now.astype(float)
    assert np.abs((age - age[0]) - (np.array(times) - times[0]) * STEPS_PER_SECOND).max() < 0.01


def test_a_round_of_its_own_is_as_fine_in_the_last_as_in_the_first(qt_app):
    from rendering.gl_programs.steady_clock import STEADY_ROUNDS_GLSL
    from tests.test_scene3d_glsl_mirrors import _GlslProbe

    probe = _GlslProbe()
    try:
        for start in (0.0, 86400.0, 60 * 86400.0, AROUND - 0.5):
            seen = probe.run("FragColor = vec4(clockFract(arg(0).xy, 0.23), clockAngle(arg(0).xy, 1.7), clockFract(arg(0).xy, vec2(-0.4, 6.1)));",
                             [[steady(start + n / 90.0)] for n in range(90)], STEADY_ROUNDS_GLSL).astype(float)
            for column, pace, whole in ((0, 0.23, 1.0), (1, 1.7, 2.0 * math.pi), (2, -0.4, 1.0), (3, 6.1, 1.0)):
                steps = (np.diff(seen[:, column]) + whole / 2) % whole - whole / 2
                assert np.abs(steps - pace / 90.0).max() < 0.01 * abs(pace) / 90.0, (start, pace)
    finally:
        probe.close()


def test_the_beams_come_round_to_the_first_and_their_drift_never_grows(qt_app):
    from rendering.gl_programs.neon_rays import BEAM_NOISE_GLSL, BEAM_SETS
    from rendering.native.shockwave_grid_values import shaft_drift
    from tests.test_scene3d_glsl_mirrors import _GlslProbe

    late = [shaft_drift(1000.0 * 86400.0 + n / 90.0) for n in range(90)]
    assert max(late) < BEAM_SETS and np.diff(np.float32(late)).min() > 0.0
    assert shaft_drift(AROUND + 5.0) == shaft_drift(5.0)
    probe = _GlslProbe()
    try:
        for pace in (1.0, 1.2, 1.3, 1.4, 1.7):
            seen = probe.run("FragColor = vec4(rayRing(arg(0).x, 53, arg(0).y * arg(0).z, 3));",
                             [[(turn, drift, pace)] for turn in np.linspace(0.0, 0.97, 40) for drift in (BEAM_SETS - 0.001, 0.0)], BEAM_NOISE_GLSL)[:, 0]
            assert np.abs(seen[::2] - seen[1::2]).max() < 1e-3 and np.ptp(seen) > 0.3
    finally:
        probe.close()
