"""The propagation field (shared primitive) as the recipe the native core runs, on a real offscreen context, no window:
the GPU's arrival equals the CPU mirror's geodesic arrival, never exceeds the straight-line bound, starts at each
source's head start and runs ahead along a cheap channel (a front fingers rather than swelling round); the extent is the
largest arrival; and one recipe gives the same bytes on every run (R-203)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from rendering.quick.scene3d.native_fields import propagation_recipe, propagation_seed_layout, propagation_sources
from rendering.quick.scene3d.propagation_field import PROPAGATION_PASSES, propagation_size
from tests._gl_compute_rig import ComputeRig

pytestmark = pytest.mark.qt

# A cheap horizontal channel through the middle on otherwise uniform cost 2.
_COST_GLSL = "uniform float uChannel;\nfloat propagationCost(vec2 p) { return abs(p.y) < 0.03 ? uChannel : 2.0; }\n"
# A cost that varies everywhere, so a race between neighbouring texels shows in the result.
_VARIED_COST_GLSL = ("uniform float uChannel;\nfloat propagationCost(vec2 p) {"
                     " return abs(p.y) < 0.03 ? uChannel : 2.0 + sin(9.0 * p.x) * cos(7.0 * p.y); }\n")
_SIZE = (256, 144)
_SOURCES = [(-0.7, 0.0, 0.0), (0.5, 0.3, 0.2)]


def propagation_reference(cost, sources, bound: float, passes: int):
    """CPU mirror (numpy, Jacobi order) of seed + relax on a ``cost`` grid (rows, columns), picture
    heights per texel 1 / rows; ``sources`` (x, y, head start) in picture heights, centred, y up."""
    rows, columns = cost.shape
    aspect = columns / rows
    xs = ((np.arange(columns) + 0.5) / columns - 0.5) * aspect
    ys = 0.5 - (np.arange(rows) + 0.5) / rows
    px, py = np.meshgrid(xs, ys)
    arrival = np.full(cost.shape, 1e30)
    for x, y, head in sources:
        arrival = np.minimum(arrival, head + np.hypot(px - x, py - y) * bound)
    texel = 1.0 / rows
    steps = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1),
             (2, 1), (-2, 1), (2, -1), (-2, -1), (1, 2), (-1, 2), (1, -2), (-1, -2)]
    for _ in range(passes):
        best = arrival.copy()
        for dx, dy in steps:
            shifted = np.full(cost.shape, np.inf)
            shifted_cost = np.ones(cost.shape)
            ys0, ys1 = max(0, -dy), rows - max(0, dy)
            xs0, xs1 = max(0, -dx), columns - max(0, dx)
            shifted[ys0:ys1, xs0:xs1] = arrival[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx]
            shifted_cost[ys0:ys1, xs0:xs1] = cost[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx]
            best = np.minimum(best, shifted + math.hypot(dx, dy) * texel * 0.5 * (cost + shifted_cost))
        if np.array_equal(best, arrival):
            break
        arrival = best
    return arrival


def _cost_grid(channel: float) -> np.ndarray:
    columns, rows = propagation_size(_SIZE)
    ys = 0.5 - (np.arange(rows) + 0.5) / rows
    return np.where(np.abs(ys)[:, None] < 0.03, channel, 2.0) * np.ones((rows, columns))


@pytest.fixture
def rig(qt_app):
    rig = ComputeRig()
    yield rig
    rig.close()


def _run(rig, cost_glsl: str, channel: float, size=_SIZE, sources=_SOURCES, bound: float = 2.0):
    recipe = propagation_recipe("test", propagation_seed_layout(cost_glsl), size, sources, bound,
                                {"uChannel": channel}, arrival="arrival", extent="extent")
    out = rig.recipe(recipe, propagation_sources("test", cost_glsl))
    return out["arrival"], out["extent"]


def _straight(shape) -> np.ndarray:
    """Each texel's arrival along the straight line to its best source at the costliest rate."""
    rows, columns = shape
    xs = ((np.arange(columns) + 0.5) / columns - 0.5) * (columns / rows)
    ys = 0.5 - (np.arange(rows) + 0.5) / rows
    px, py = np.meshgrid(xs, ys)
    return np.minimum.reduce([head + 2.0 * np.hypot(px - x, py - y) for x, y, head in _SOURCES])


def test_the_gpu_arrival_matches_the_cpu_geodesic_and_fingers_along_a_channel(rig):
    gpu, extent = _run(rig, _COST_GLSL, 0.3)
    cpu = propagation_reference(_cost_grid(0.3), _SOURCES, 2.0, passes=4 * PROPAGATION_PASSES)
    assert np.abs(gpu - cpu).mean() < 0.01 * cpu.mean() and np.abs(gpu - cpu).max() < 0.06 * cpu.max()
    assert float(extent[0, 0]) == pytest.approx(float(gpu.max()))
    # Never above the straight-line bound, and zero-ish at the first source.
    assert (gpu <= _straight(gpu.shape) + 1e-4).all()
    assert gpu.min() < 0.02
    # Along the channel the dye arrives far sooner than the same distance off it.
    rows, columns = gpu.shape
    middle, off = rows // 2, rows // 2 - 20
    assert gpu[middle, columns // 2] < 0.6 * gpu[off, columns // 2]


@pytest.mark.parametrize("size", [(1920, 1080), _SIZE])
def test_one_recipe_gives_the_same_bytes_on_every_run(rig, size):
    """Relax never reads the field it writes (ping-pong), so ten runs of one recipe are bit-identical."""
    sources = [(-0.7, 0.0, 0.0), (0.5, 0.3, 0.2), (0.1, -0.35, 0.05)]
    runs = [_run(rig, _VARIED_COST_GLSL, 0.3, size, sources, 2.6) for _ in range(10)]
    differing = [index for index, (arrival, extent) in enumerate(runs)
                 if arrival.tobytes() != runs[0][0].tobytes() or extent.tobytes() != runs[0][1].tobytes()]
    assert differing == [], (f"runs {differing} differ from run 0 in up to "
                             f"{max(np.count_nonzero(a != runs[0][0]) for a, _ in runs)} values")


def test_without_a_channel_the_front_is_round(rig):
    flat, _extent = _run(rig, _COST_GLSL, 2.0)
    straight = _straight(flat.shape)
    assert np.abs(flat - straight).max() < 0.03 * straight.max()
