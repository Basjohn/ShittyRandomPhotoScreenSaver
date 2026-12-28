"""The shared sky library (``rendering/gl_programs/scene3d_sky.py``): its noise equals the CPU mirrors on the
GPU, and its clouds and nebula behave as their controls say."""
from __future__ import annotations

import random

import numpy as np
import pytest

from rendering.gl_programs import scene3d_sky as sky
from core.sky_lattice import sky_lattice2
from core.steady_clock import steady
from tests.test_scene3d_glsl_mirrors import _check, probe  # noqa: F401  (module-scoped GL probe)
from tests import _scene3d_maths as maths

pytestmark = pytest.mark.qt

DECL = sky.SCENE3D_SKY_GLSL   # with the full library already in the probe: the include guards hold


def _points(rng, count, span):
    return [(rng.uniform(-span, span), rng.uniform(-span, span), rng.uniform(-span, span)) for _ in range(count)]


def test_noise_and_octave_sums_equal_their_mirrors_including_negative_cells(probe):
    rng = random.Random(11)
    points = _points(rng, 192, 40.0)
    seeds = [rng.randrange(0, 4096) for _ in points]
    rows = [[(*p, s)] for p, s in zip(points, seeds)]
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(skyNoise2(a.xy, uint(a.w)), skyNoise3(a.xyz, uint(a.w)), "
                    "skyFbm2(a.xy, 5, uint(a.w)), skyFbm3(a.xyz, 4, uint(a.w)));", rows, DECL)
    cpu = [(maths.sky_noise2(p[0], p[1], s), maths.sky_noise3(*p, s), maths.sky_fbm2(p[0], p[1], 5, s),
            maths.sky_fbm3(*p, 4, s)) for p, s in zip(points, seeds)]
    _check(gpu, cpu, tolerance=2e-5)
    values = np.asarray(cpu)
    assert values.min() >= 0.0 and values.max() <= 1.0
    assert values[:, 0].std() > 0.15, "the noise varies"


def test_the_lattice_of_many_cells_is_the_one_of_each():
    cells = np.random.default_rng(3).integers(-2000, 2000, (200, 2))
    for seed in (0, 821, 4095):
        assert sky_lattice2(cells[:, 0], cells[:, 1], seed).tolist() == [maths._lattice2(int(x), int(y), seed) for x, y in cells]


def test_a_drifted_mirror_is_caught(probe):
    rng = random.Random(5)
    points = _points(rng, 64, 10.0)
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(skyNoise2(a.xy, 7u));", [[p] for p in points], DECL)
    drifted = [maths.sky_noise2(p[0] + 0.25, p[1], 7) for p in points]
    with pytest.raises(AssertionError):
        _check(gpu, drifted, tolerance=2e-5)


def _rays(rng, count, *, up=True):
    rays = []
    for _ in range(count):
        x, z = rng.uniform(-1, 1), rng.uniform(-1, 1)
        y = rng.uniform(0.1, 0.9) if up else rng.uniform(-0.9, 0.01)
        length = (x * x + y * y + z * z) ** 0.5
        rays.append((x / length, y / length, z / length))
    return rays


def _clock(seconds):
    return "vec2(" + ", ".join(map(repr, steady(seconds))) + ")"


def _clouds(probe, rays, cloud, drift=(0.0, 0.0), light=(1.0, 0.3, 0.0), ground=0.0, at=1.0):
    body = ("vec4 a = arg(0); FragColor = skyClouds(a.xyz, normalize(vec3(" + ",".join(map(str, light)) + ")), vec4("
            + ",".join(map(str, cloud)) + f"), vec2({drift[0]}, {drift[1]}), {_clock(at)}, vec3(0.1, 0.12, 0.2), "
            f"vec3(1.0, 0.9, 0.8), 3u, 5, {float(ground)});")
    return probe.run(body, [[r] for r in rays], DECL)


def test_clouds_follow_coverage_opacity_and_stay_off_the_ground(probe):
    rng = random.Random(2)
    rays = _rays(rng, 256)
    none = _clouds(probe, rays, (0.0, 0.5, 0.5, 1.0))
    light = _clouds(probe, rays, (0.3, 0.5, 0.5, 1.0))
    heavy = _clouds(probe, rays, (0.8, 0.5, 0.5, 1.0))
    faint = _clouds(probe, rays, (0.8, 0.5, 0.5, 0.3))
    assert np.all(none == 0.0)
    assert 0.0 < light[:, 3].mean() < heavy[:, 3].mean()
    assert faint[:, 3].mean() == pytest.approx(0.3 * heavy[:, 3].mean(), rel=1e-3)
    assert np.all(heavy[:, :3] <= heavy[:, 3:4] + 1e-6), "premultiplied"
    below = _clouds(probe, _rays(rng, 64, up=False), (0.8, 0.5, 0.5, 1.0))
    assert np.all(below == 0.0), "no clouds below the horizon"
    moved = _clouds(probe, rays, (0.6, 0.5, 0.5, 1.0), drift=(0.7, 0.2))
    still = _clouds(probe, rays, (0.6, 0.5, 0.5, 1.0))
    assert np.abs(moved - still).max() > 0.05, "drift moves the clouds"


def test_cloud_light_comes_from_the_light_side(probe):
    rng = random.Random(9)
    rays = _rays(rng, 512)
    toward = _clouds(probe, rays, (0.8, 0.6, 0.5, 1.0), light=(1.0, 0.2, 0.0))
    away = _clouds(probe, rays, (0.8, 0.6, 0.5, 1.0), light=(-1.0, 0.2, 0.0))
    # Same clouds, lit from the other side: coverage identical, shading different.
    assert np.array_equal(toward[:, 3], away[:, 3])
    assert np.abs(toward[:, :3] - away[:, :3]).max() > 0.05


def test_clouds_reach_down_to_the_visible_horizon_and_no_further(probe):
    """Far land falls away below eye level; clouds end at its skyline, never in a bare band above it."""
    ground = -0.3
    rays = np.array(_rays(random.Random(11), 1024, up=False))
    cloud = _clouds(probe, [tuple(r) for r in rays], (0.9, 0.5, 0.5, 1.0), ground=ground)[:, 3]
    assert np.all(cloud[rays[:, 1] <= ground] == 0.0)
    assert cloud[rays[:, 1] > ground + 0.08].max() > 0.5


def test_thin_cloud_glows_before_the_light(probe):
    """The same thin cloud is brighter with the light right behind it than with the light across the sky."""
    rays = [(x, 0.4, -0.9) for x in np.linspace(-0.25, 0.25, 256)]
    rays = [tuple(np.array(r) / np.linalg.norm(r)) for r in rays]
    cloud = (0.6, 1.0, 0.5, 1.0)
    before, aside = (_clouds(probe, rays, cloud, light=light) for light in ((0.0, 0.4, -0.9), (0.0, 0.4, 0.9)))
    thin = (before[:, 3] > 0.05) & (before[:, 3] < 0.6)
    assert thin.any()
    assert (before[thin, 0] / before[thin, 3]).mean() > (aside[thin, 0] / aside[thin, 3]).mean() + 0.1


def _nebula(probe, rays, nebula, out="vec4(n.rgb, n.a)", focus=(0.0, 0.0, 0.0), drift=0.0, octaves=5, at=1.0):
    body = ("vec4 a = arg(0); float region; vec4 n = skyNebula(a.xyz, vec3(1.0, 0.1, 0.4), vec3(0.1, 0.4, 1.0), vec4("
            + ",".join(map(str, nebula)) + "), vec3(" + ",".join(map(str, focus)) + f"), {float(drift)}, {_clock(at)}, 5u, {octaves}, region); FragColor = {out};")
    return probe.run(body, [[r] for r in rays], DECL)


def test_nebula_is_regions_of_two_coloured_light_that_intensity_scales(probe):
    rng = random.Random(4)
    rays = _rays(rng, 768) + _rays(rng, 256, up=False)
    assert np.all(_nebula(probe, rays, (0.0, 0.5, 0.5, 0.5)) == 0.0)
    full, half = _nebula(probe, rays, (1.0, 0.5, 0.5, 0.0)), _nebula(probe, rays, (0.5, 0.5, 0.5, 0.0))
    assert np.allclose(half[:, :3], 0.5 * full[:, :3], atol=1e-6)
    assert np.all(full >= 0.0) and np.all(full[:, 3] == 0.0), "no dust, nothing absorbed"
    glow = full[:, :3].sum(axis=1)
    # Regions of gas with dark space between them, not a fill over the whole sky.
    assert 0.1 < (glow > 0.02).mean() < 0.8 and (glow == 0.0).mean() > 0.1
    region = _nebula(probe, rays, (1.0, 0.5, 0.5, 0.0), out="vec4(region)")[:, 0]
    assert np.all((region >= 0.0) & (region <= 1.0)) and np.all(glow[region == 0.0] == 0.0)
    lit = full[glow > 0.05]
    assert (lit[:, 0] > lit[:, 2]).any() and (lit[:, 2] > lit[:, 0]).any(), "rim and core both show"
    assert np.abs(_nebula(probe, rays, (1.0, 0.1, 0.5, 0.0)) - full).max() > 0.05, "scale changes the pattern"
    assert np.abs(_nebula(probe, rays, (1.0, 0.5, 1.0, 0.0)) - full).max() > 0.05, "filaments change the gas"


def test_nebula_dust_absorbs_and_only_ever_dims(probe):
    rays = _rays(random.Random(8), 768)
    clear, dusty = _nebula(probe, rays, (1.0, 0.5, 0.5, 0.0)), _nebula(probe, rays, (1.0, 0.5, 0.5, 1.0))
    assert dusty[:, 3].max() > 0.3 and np.all((dusty[:, 3] >= 0.0) & (dusty[:, 3] <= 1.0))
    assert np.all(dusty[:, :3] <= clear[:, :3] + 1e-6)
    assert (dusty[:, :3].sum(axis=1) < clear[:, :3].sum(axis=1) - 0.02).any()


def test_the_gas_streams_with_its_drift_and_stands_without_it(probe):
    rays = _rays(random.Random(21), 1024)
    for octaves in (5, 2):                                  # the sky itself, and the broad gas a mirror shows
        still = _nebula(probe, rays, (1.0, 0.5, 0.5, 0.0), octaves=octaves)[:, :3].sum(axis=1)
        assert np.array_equal(still, _nebula(probe, rays, (1.0, 0.5, 0.5, 0.0), octaves=octaves)[:, :3].sum(axis=1))
        moved = [np.abs(_nebula(probe, rays, (1.0, 0.5, 0.5, 0.0), drift=d, octaves=octaves)[:, :3].sum(axis=1) - still)
                 for d in (0.0005, 0.25)]
        assert moved[0].max() < 0.05, "a small drift never jumps"
        assert moved[1].mean() > 0.1 * still.mean(), "a longer one is another sky"


RUNNING = ("vec4 a = arg(0), b = arg(1); FragColor = vec4(skyNoise2(a.xy, b.xy, arg(2).xy, 7u), skyNoise3(a.xyz, b.xyz, arg(2).xy, 7u), "
           "skyFbm2(a.xy, b.xy, arg(2).xy, 5, 7u), skyFbm3(a.xyz, b.xyz, arg(2).xy, 4, 7u));")


def test_noise_that_runs_is_the_same_noise_further_on(probe):
    """Near the start it is the noise at the place it has come to, each octave as far as the turned and scaled whole."""
    rng = random.Random(31)
    points, paces, times = _points(rng, 128, 20.0), _points(rng, 128, 0.3), [rng.uniform(0.0, 40.0) for _ in range(128)]
    got = probe.run(RUNNING, [[p, v, steady(t)] for p, v, t in zip(points, paces, times)], DECL)
    come = [tuple(p + v * t for p, v in zip(point, pace)) for point, pace, t in zip(points, paces, times)]
    want = [(maths.sky_noise2(*p[:2], 7), maths.sky_noise3(*p, 7), maths.sky_fbm2(*p[:2], 5, 7), maths.sky_fbm3(*p, 4, 7)) for p in come]
    _check(got, want, tolerance=0.02)                       # a pace is kept to 1/16384 a second
    still = [(maths.sky_noise2(*p[:2], 7), maths.sky_noise3(*p, 7), maths.sky_fbm2(*p[:2], 5, 7), maths.sky_fbm3(*p, 4, 7)) for p in points]
    assert np.abs(got - np.asarray(still)).max() > 0.3, "control: it has moved"


@pytest.mark.parametrize("day", (1.0, 3.0, 100.0, 2.0 ** 24 / 86400.0))
def test_noise_that_runs_flows_as_finely_after_months_and_comes_round(probe, day):
    """Every 90th of a second it goes on by about as much as at the start, across the clock's round too; a round on it is the same."""
    around, at = 2.0 ** 24, 86400.0 * day - 0.5
    places = [((3.1 * k, 2.7 * k - 9.0, 1.3 * k), (0.03, 0.011, -0.02)) for k in range(8)]

    def seen(start):
        return probe.run(RUNNING, [[p, v, steady(start + n / 90.0)] for p, v in places for n in range(90)], DECL).reshape(8, 90, 4)

    early, late = (np.abs(np.diff(seen(start), axis=1)) for start in (5.0, at))
    assert late.max() < 3.0 * early.max() and np.median(late) > 0.2 * np.median(early)
    assert np.abs(np.diff(seen(at), n=2, axis=1)).max() < 3.0 * np.abs(np.diff(seen(5.0), n=2, axis=1)).max() + 1e-5, "no frame stands still or leaps"
    assert np.array_equal(seen(5.0), seen(5.0 + around))


def test_a_mirrors_gas_is_the_skys_without_its_threads(probe):
    """Two octaves draw the same clouds in the same places, smoother than the sky's own, with no dust to absorb."""
    rays = _rays(random.Random(22), 2048)
    near = [tuple(np.asarray(r) + (0.004, 0.0, 0.0)) for r in rays]
    full, broad = (_nebula(probe, rays, (1.0, 0.5, 0.9, 0.5), octaves=o) for o in (5, 2))
    assert np.all(broad[:, 3] == 0.0)
    glow, soft = full[:, :3].sum(axis=1), broad[:, :3].sum(axis=1)
    assert np.corrcoef(glow, soft)[0, 1] > 0.4
    step = [np.abs(_nebula(probe, near, (1.0, 0.5, 0.9, 0.5), octaves=o)[:, :3].sum(axis=1) - lit).sum() / lit.sum()
            for o, lit in ((5, glow), (2, soft))]
    assert step[1] < 0.5 * step[0]


def test_nebula_gathers_around_its_focus(probe):
    rays = _rays(random.Random(12), 1024) + _rays(random.Random(13), 512, up=False)
    focus = (0.0, 0.33, -0.944)
    glow = _nebula(probe, rays, (1.0, 0.5, 0.5, 0.0), focus=focus)[:, :3].sum(axis=1)
    toward = np.asarray(rays) @ np.asarray(focus)
    assert glow[toward > 0.6].mean() > 2.0 * glow[toward < -0.6].mean()
    assert np.all(glow[toward < -0.9] < glow.max()), "and thins away from it"
