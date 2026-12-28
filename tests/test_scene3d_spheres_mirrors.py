"""Sphere impostor GLSL equals its CPU mirrors on the GPU (its own module: the probe owns a module-scoped context)."""
from __future__ import annotations

import random

import pytest

from rendering.gl_programs import scene3d_spheres as spheres
from tests.test_scene3d_glsl_mirrors import _check, probe  # noqa: F401  (module-scoped GL probe)
from tests import _scene3d_maths as maths

pytestmark = pytest.mark.qt


def test_sphere_ray_and_corner_equal_their_mirrors(probe):
    rng = random.Random(3)
    rows, cpu_ray, cpu_corner = [], [], []
    for _ in range(96):
        centre = (rng.uniform(-2, 2), rng.uniform(-2, 2), rng.uniform(-9, -3))
        radius = rng.uniform(0.1, 1.2)
        ray = maths._normalize((centre[0] + rng.uniform(-1, 1), centre[1] + rng.uniform(-1, 1), centre[2]))
        corner = (rng.choice((-1.0, 1.0)), rng.choice((-1.0, 1.0)))
        blur = rng.uniform(0.0, 0.3)
        rows.append([(*centre, radius), (*ray, blur), (*corner, 0.0, 0.0)])
        hit, near, far = maths.scene3d_sphere_ray(ray, centre, radius)
        cpu_ray.append((float(hit), near, far, 0.0))
        cpu_corner.append((*maths.scene3d_sphere_corner(centre, radius, blur, corner), 0.0))
    decl = spheres.SCENE3D_SPHERES_GLSL
    gpu_ray = probe.run("vec4 s = arg(0); vec4 r = arg(1); float n, f; bool hit = sceneSphereRay(r.xyz, s.xyz, s.w, n, f);"
                        " FragColor = vec4(float(hit), n, f, 0.0);", rows, decl)
    gpu_corner = probe.run("vec4 s = arg(0); vec4 r = arg(1); vec4 c = arg(2);"
                           " FragColor = vec4(sceneSphereCorner(s.xyz, s.w, r.w, c.xy), 0.0);", rows, decl)
    _check(gpu_ray, cpu_ray, tolerance=2e-4)
    _check(gpu_corner, cpu_corner, tolerance=2e-4)


def test_facing_rays_equal_their_mirror_and_draw_every_sphere_round(probe):
    import math
    rng = random.Random(9)
    rows, cpu = [], []
    for _ in range(64):
        centre = (rng.uniform(-6, 6), rng.uniform(-4, 4), rng.uniform(-9, -2))
        reach = rng.uniform(0.1, 1.0)
        corner = (rng.uniform(-1, 1), rng.uniform(-1, 1))
        rows.append([(*centre, reach), (*corner, 0.0, 0.0)])
        cpu.append((*maths.scene3d_sphere_facing_ray(centre, reach, corner), 0.0))
    gpu = probe.run("vec4 s = arg(0); vec4 c = arg(1); FragColor = vec4(sceneSphereFacingRay(s.xyz, s.w, c.xy), 0.0);",
                    rows, spheres.SCENE3D_SPHERES_GLSL)
    _check(gpu, cpu, tolerance=2e-4)
    # Far off axis, every corner direction on the unit circle grazes the sphere: the drawn disc is the silhouette.
    centre, reach = (5.0, 3.0, -4.0), 0.8
    for angle in range(0, 360, 30):
        corner = (math.cos(math.radians(angle)), math.sin(math.radians(angle)))
        ray = maths.scene3d_sphere_facing_ray(centre, reach, corner)
        along = maths._dot(centre, ray)
        miss = math.sqrt(max(maths._dot(centre, centre) - along * along, 0.0))
        assert miss == pytest.approx(reach, rel=1e-6)
    assert maths.scene3d_sphere_facing_ray(centre, reach, (0.0, 0.0)) == pytest.approx(
        maths._normalize(centre), abs=1e-9)


def test_cluster_distance_equals_its_mirror(probe):
    rng = random.Random(8)
    rows, cpu = [], []
    for _ in range(64):
        a = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-6, -4), rng.uniform(0.3, 1.0))
        b = (a[0] + rng.uniform(0.5, 1.6), a[1] + rng.uniform(-0.4, 0.4), a[2], rng.uniform(0.2, 0.8))
        p = (rng.uniform(-2, 3), rng.uniform(-1.5, 1.5), rng.uniform(-7, -3))
        blend = rng.choice((0.0, 0.2, 0.5))
        rows.append([a, b, (*p, blend)])
        cpu.append((maths.scene3d_cluster_distance(p, [a, b], blend), 0.0, 0.0, 0.0))
    gpu = probe.run("vec4 s[4] = vec4[4](arg(0), arg(1), vec4(0), vec4(0)); vec4 p = arg(2);"
                    " FragColor = vec4(sceneClusterDistance(p.xyz, s, 2, p.w), 0.0, 0.0, 0.0);", rows,
                    spheres.SCENE3D_SPHERES_GLSL)
    _check(gpu, cpu, tolerance=2e-5)


def test_glint_point_and_starburst_shape(probe):
    decl = spheres.SCENE3D_SPHERES_GLSL
    glint = probe.run("FragColor = vec4(sceneSphereGlint(vec3(0.0, 0.0, -5.0), 1.0, vec3(0.0, 0.0, 1.0)), 0.0);",
                      [[(0.0, 0.0, 0.0, 0.0)]], decl)[0][:3]
    assert tuple(glint) == pytest.approx((0.0, 0.0, -4.0), abs=1e-5)     # light behind the eye: the nearest point
    up = probe.run("FragColor = vec4(sceneSphereGlint(vec3(0.0, 0.0, -5.0), 1.0, vec3(0.0, 1.0, 0.0)), 0.0);",
                   [[(0.0, 0.0, 0.0, 0.0)]], decl)[0][:3]
    assert up[1] > 0.5 and up[2] > -5.0                                    # light above: on the upper front
    rows = [[(dx, dy, 20.0, diag)] for dx, dy, diag in ((0, 0, 0), (12, 0, 0), (0, 12, 0), (5, 5, 0), (5, 5, 1), (30, 0, 0))]
    light = probe.run("vec4 a = arg(0); FragColor = vec4(sceneStarburst(a.xy, a.z, a.w));", rows, decl)[:, 0]
    assert light[0] > light[1] > 0.1 and light[1] == pytest.approx(light[2], rel=1e-5)   # bright core, equal spikes
    assert light[4] - light[3] > 0.02                                                     # diagonals only when asked
    assert light[5] < 0.02                                                               # nothing past the reach
