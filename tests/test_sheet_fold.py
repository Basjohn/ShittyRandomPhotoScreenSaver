"""Sheets that turn (shared primitive, proved on its own): the two-sided helpers pick the side facing
the viewer and mirror the back's print, and a twisted cross-section keeps its width and lands back up."""
from __future__ import annotations

import math
import random

import pytest

from rendering.gl_programs.scene3d import SCENE3D_CAMERA
from rendering.gl_programs.sheet_fold import SHEET_SIDES_GLSL, SHEET_TWIST_GLSL


def sheet_twist(p: tuple[float, float], axis: tuple[float, float], pivot: tuple[float, float], angle: float,
                half_width: float) -> tuple[float, float, float]:
    """CPU mirror of ``sheetTwist``."""
    across = (-axis[1], axis[0])
    rel = (p[0] - pivot[0], p[1] - pivot[1])
    along = rel[0] * axis[0] + rel[1] * axis[1]
    off = rel[0] * across[0] + rel[1] * across[1]
    c, s = math.cos(angle), math.sin(angle)
    return (pivot[0] + axis[0] * along + across[0] * off * c, pivot[1] + axis[1] * along + across[1] * off * c,
            (off + half_width) * s)


@pytest.mark.qt
def test_the_sides_match_their_mirror_on_the_gpu(qt_app):
    from tests.test_scene3d_glsl_mirrors import _GlslProbe, _check

    probe = _GlslProbe()
    try:
        rng = random.Random(3)
        sides = []
        for _ in range(64):
            normal = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
            world = (rng.uniform(-0.8, 0.8), rng.uniform(-0.5, 0.5), rng.uniform(-0.2, 0.4))
            uv, mirror = (rng.random(), rng.random()), rng.choice(((1.0, 0.0), (0.0, 1.0)))
            sides.append((normal, world, uv, mirror))
        gpu = probe.run("vec2 uv = sheetBackUv(arg(2).xy, arg(2).zw);"
                        "FragColor = vec4(sheetShowsBack(arg(0).xyz, arg(1).xyz) ? 1.0 : 0.0, uv, 0.0);",
                        [[n, w, (*uv, *m)] for n, w, uv, m in sides],
                        declarations=SHEET_SIDES_GLSL)
        expected = []
        for normal, world, uv, mirror in sides:
            view = (-world[0], -world[1], SCENE3D_CAMERA - world[2])
            back = sum(n * v for n, v in zip(normal, view)) < 0.0
            expected.append((1.0 if back else 0.0, uv[0] + mirror[0] * (1.0 - 2.0 * uv[0]),
                             uv[1] + mirror[1] * (1.0 - 2.0 * uv[1]), 0.0))
        _check(gpu, expected)
    finally:
        probe.close()


def test_a_twisted_cross_section_keeps_its_width_stays_in_front_and_lands_back_up():
    axis, pivot, half = (1.0, 0.0), (0.0, 0.0), 0.5
    for angle in (0.0, 0.7, math.pi / 2, 2.4, math.pi):
        top, bottom = (sheet_twist((0.3, y), axis, pivot, angle, half) for y in (half, -half))
        assert math.dist(top, bottom) == pytest.approx(2 * half)
        assert min(top[2], bottom[2]) >= -1e-12
        assert top[0] == bottom[0] == pytest.approx(0.3)         # turns about the axis, never along it
    assert sheet_twist((0.3, 0.2), axis, pivot, 0.0, half) == pytest.approx((0.3, 0.2, 0.0))
    # Turned over, it lies flat again with the cross-section reversed.
    assert sheet_twist((0.3, 0.2), axis, pivot, math.pi, half) == pytest.approx((0.3, -0.2, 0.0), abs=1e-12)


@pytest.mark.qt
def test_the_twist_matches_its_mirror_on_the_gpu(qt_app):
    from tests.test_scene3d_glsl_mirrors import _GlslProbe, _check

    probe = _GlslProbe()
    try:
        rng = random.Random(6)
        cases = []
        for _ in range(96):
            a = rng.uniform(0, 2 * math.pi)
            cases.append(((rng.uniform(-0.9, 0.9), rng.uniform(-0.5, 0.5)), (math.cos(a), math.sin(a)),
                          (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2)), rng.uniform(0, math.pi), rng.uniform(0.3, 1.0)))
        gpu = probe.run("vec4 a = arg(0), b = arg(1); FragColor = vec4(sheetTwist(a.xy, a.zw, b.xy, b.z, b.w), 0.0);",
                        [[(*p, *axis), (*pivot, angle, half)] for p, axis, pivot, angle, half in cases],
                        declarations=SHEET_TWIST_GLSL)
        _check(gpu, [(*sheet_twist(*case), 0.0) for case in cases])
    finally:
        probe.close()
