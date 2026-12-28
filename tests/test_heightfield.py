"""Strict authoring format, normalized sampling and GPU payload contract."""
import math
import struct

import pytest

from rendering.gl_programs.heightfield import (
    basin_profile, heightfield_bytes, heightfield_surface_bytes, normalize_heightfield,
)
from collections.abc import Mapping


def sample_heightfield(data: Mapping, u: float, v: float) -> float:
    """Bilinear sampling of a canonical record; finite UV coordinates clamp to its edges."""
    u, v = float(u), float(v)
    if not math.isfinite(u) or not math.isfinite(v):
        raise ValueError("heightfield sample coordinates must be finite")
    n = data["size"]
    x, y = max(0.0, min(1.0, u)) * (n - 1), max(0.0, min(1.0, v)) * (n - 1)
    x0, y0 = int(x), int(y)
    x1, y1 = min(n - 1, x0 + 1), min(n - 1, y0 + 1)
    fx, fy = x - x0, y - y0
    heights = data["heights"]
    near = heights[y0 * n + x0] * (1.0 - fx) + heights[y0 * n + x1] * fx
    far = heights[y1 * n + x0] * (1.0 - fx) + heights[y1 * n + x1] * fx
    return near * (1.0 - fy) + far * fy


def _distance_transform_1d(costs: list[float]) -> list[float]:
    """Squared Euclidean distance to the nearest finite site in one dimension."""
    size = len(costs)
    first = next((index for index, cost in enumerate(costs) if math.isfinite(cost)), None)
    if first is None:
        return [math.inf] * size

    sites = [0] * size
    boundaries = [0.0] * (size + 1)
    envelope = 0
    sites[0] = first
    boundaries[0] = -math.inf
    boundaries[1] = math.inf
    for index in range(first + 1, size):
        if not math.isfinite(costs[index]):
            continue
        site = sites[envelope]
        crossing = ((costs[index] + index * index) - (costs[site] + site * site)) / (2 * (index - site))
        while crossing <= boundaries[envelope]:
            envelope -= 1
            site = sites[envelope]
            crossing = ((costs[index] + index * index) - (costs[site] + site * site)) / (2 * (index - site))
        envelope += 1
        sites[envelope] = index
        boundaries[envelope] = crossing
        boundaries[envelope + 1] = math.inf

    result = [0.0] * size
    envelope = 0
    for index in range(size):
        while boundaries[envelope + 1] < index:
            envelope += 1
        delta = index - sites[envelope]
        result[index] = delta * delta + costs[sites[envelope]]
    return result


def _surface_bytes_reference(data: Mapping) -> bytes:
    """The scalar form of ``heightfield_surface_bytes`` (test oracle; nothing in the product calls it)."""
    size = data["size"]
    heights = data["heights"]
    support = [False] * (size * size)
    has_land = False
    for y in range(size):
        for x in range(size):
            if heights[y * size + x] <= 0.0:
                continue
            has_land = True
            for support_y in range(max(0, y - 1), min(size, y + 2)):
                start = support_y * size
                for support_x in range(max(0, x - 1), min(size, x + 2)):
                    support[start + support_x] = True

    if has_land:
        horizontal = [math.inf] * (size * size)
        for y in range(size):
            start = y * size
            row = [0.0 if support[start + x] else math.inf for x in range(size)]
            horizontal[start:start + size] = _distance_transform_1d(row)

        squared_distance = [math.inf] * (size * size)
        for x in range(size):
            column = _distance_transform_1d([horizontal[y * size + x] for y in range(size)])
            for y, distance in enumerate(column):
                squared_distance[y * size + x] = distance
        distances = [math.sqrt(distance) / (size - 1) for distance in squared_distance]
    else:
        distances = [1.0] * (size * size)

    interleaved = []
    for height, distance in zip(heights, distances):
        interleaved.extend((height, distance))
    return struct.pack(f"<{len(interleaved)}f", *interleaved)


def sample_heightfield_curve(data: Mapping, u: float, v: float) -> float:
    """Positive cubic B-spline surface; authored bilinear zero still owns water.

    Positive weights preserve the local height range without Catmull-Rom's
    overshoot/dents. This is opt-in geometric smoothing, not input migration.
    """
    u,v=float(u),float(v)
    if not math.isfinite(u) or not math.isfinite(v):
        raise ValueError("heightfield sample coordinates must be finite")
    n=data["size"]
    x,y=max(0.0,min(1.0,u))*(n-1),max(0.0,min(1.0,v))*(n-1)
    ix,iy=int(x),int(y)

    def weights(t):
        return ((1-t)**3/6, (3*t**3-6*t*t+4)/6,
                (-3*t**3+3*t*t+3*t+1)/6, t**3/6)

    wx,wy=weights(x-ix),weights(y-iy)
    heights=data["heights"]
    return sum(wx[a]*wy[b]*heights[max(0,min(n-1,iy+b-1))*n+max(0,min(n-1,ix+a-1))]
               for b in range(4) for a in range(4))


@pytest.mark.parametrize("value", [
    None, [], {}, {"version": 2, "size": 2, "heights": [0.0] * 4},
    {"version": True, "size": 2, "heights": [0.0] * 4},
    {"version": 1, "size": True, "heights": [0.0] * 4},
    {"version": 1, "size": 1, "heights": [0.0]},
    {"version": 1, "size": 258, "heights": [0.0] * (258 * 258)},
    {"version": 1, "size": 2.1, "heights": [0.0] * 4},
    {"version": 1, "size": 2, "heights": [0.0] * 3},
    *({"version": 1, "size": 2, "heights": [0.0, 0.0, 0.0, bad]}
      for bad in (True, None, "bad", -0.01, 1.01, float("nan"), float("inf"))),
])
def test_explicit_malformed_terrain_is_never_replaced(value):
    with pytest.raises(ValueError):
        normalize_heightfield(value)


def test_rows_sampling_exact_water_and_packing_share_one_normalized_domain():
    source = {"version": 1, "size": 2.0, "heights": [-0.0, 0.25, 0.5, 1.0]}
    terrain = normalize_heightfield(source)
    assert terrain == {"version": 1, "size": 2, "heights": [0.0, 0.25, 0.5, 1.0]}
    assert sample_heightfield(terrain, -1.0, -1.0) == 0.0
    assert sample_heightfield(terrain, 1.0, 0.0) == 0.25
    assert sample_heightfield(terrain, 0.0, 1.0) == 0.5
    assert sample_heightfield(terrain, 2.0, 2.0) == 1.0
    assert sample_heightfield(terrain, 0.5, 0.5) == 0.4375
    payload = heightfield_bytes(terrain)
    assert isinstance(payload, bytes)
    assert payload[:8] == b"\x00\x00\x00\x00\x00\x00\x80>"
    assert struct.unpack("<4f", payload) == tuple(terrain["heights"])
    source["heights"][1] = 0.99
    assert terrain["heights"][1] == 0.25
    with pytest.raises(ValueError):
        sample_heightfield(terrain, float("nan"), 0.0)
    # Water is defined solely by authored sample zero; positive interpolated shore is solid land.
    assert sample_heightfield(terrain, 0.0, 0.0) == 0.0
    assert sample_heightfield(terrain, 0.1, 0.0) > 0.0


def test_basin_seed_is_deterministic_and_keeps_a_real_flat_lake_with_ridges_and_islands():
    terrain = basin_profile()
    assert terrain == basin_profile()
    assert normalize_heightfield(terrain) == terrain
    water = sum(height == 0.0 for height in terrain["heights"])
    assert 0.20 < water / len(terrain["heights"]) < 0.80
    assert sample_heightfield(terrain, 0.5, 0.4) == 0.0
    assert max(terrain["heights"]) > 0.35
    assert sample_heightfield(terrain, 0.24, 0.57) > 0.0
    for size in (2, 65):
        assert normalize_heightfield(basin_profile(size))["size"] == size


def test_positive_cubic_curve_preserves_constant_and_control_point_range():
    constant = normalize_heightfield({
        "version": 1, "size": 4, "heights": [0.375] * 16,
    })
    for u in (-0.5, 0.0, 0.13, 0.5, 0.91, 1.0, 1.5):
        for v in (-0.25, 0.0, 0.37, 0.72, 1.0, 1.25):
            assert sample_heightfield_curve(constant, u, v) == pytest.approx(0.375, abs=1e-14)

    values = [0.0, 1.0, 0.1, 0.9, 0.8, 0.2, 1.0, 0.0, 0.3,
              0.7, 0.05, 0.95, 0.6, 0.4, 0.85, 0.15]
    terrain = normalize_heightfield({"version": 1, "size": 4, "heights": values})
    for y in range(25):
        for x in range(25):
            height = sample_heightfield_curve(terrain, x / 24.0, y / 24.0)
            assert min(values) <= height <= max(values)


def test_positive_cubic_curve_is_continuous_and_clamps_finite_uv_edges():
    terrain = normalize_heightfield({
        "version": 1,
        "size": 5,
        "heights": [
            0.0, 0.8, 0.1, 0.9, 0.3,
            0.7, 0.2, 1.0, 0.4, 0.6,
            0.1, 0.9, 0.3, 0.8, 0.0,
            1.0, 0.4, 0.7, 0.2, 0.5,
            0.3, 0.6, 0.0, 0.9, 0.1,
        ],
    })
    epsilon = 1e-6
    for seam in (0.25, 0.5, 0.75):
        for v in (0.0, 0.17, 0.53, 0.88, 1.0):
            left = sample_heightfield_curve(terrain, seam - epsilon, v)
            at = sample_heightfield_curve(terrain, seam, v)
            right = sample_heightfield_curve(terrain, seam + epsilon, v)
            assert max(abs(left - at), abs(right - at)) < 2e-5
        for u in (0.0, 0.21, 0.58, 0.91, 1.0):
            below = sample_heightfield_curve(terrain, u, seam - epsilon)
            at = sample_heightfield_curve(terrain, u, seam)
            above = sample_heightfield_curve(terrain, u, seam + epsilon)
            assert max(abs(below - at), abs(above - at)) < 2e-5

    for v in (0.0, 0.31, 0.67, 1.0):
        assert sample_heightfield_curve(terrain, -3.0, v) == sample_heightfield_curve(terrain, 0.0, v)
        assert sample_heightfield_curve(terrain, 4.0, v) == sample_heightfield_curve(terrain, 1.0, v)
    for u in (0.0, 0.27, 0.64, 1.0):
        assert sample_heightfield_curve(terrain, u, -2.0) == sample_heightfield_curve(terrain, u, 0.0)
        assert sample_heightfield_curve(terrain, u, 2.0) == sample_heightfield_curve(terrain, u, 1.0)
    for u, v in ((float("nan"), 0.0), (0.0, float("inf")), (float("-inf"), 0.5)):
        with pytest.raises(ValueError, match="coordinates must be finite"):
            sample_heightfield_curve(terrain, u, v)


def test_bilinear_authored_zero_owns_water_when_curve_rises_at_the_coast():
    terrain = normalize_heightfield({
        "version": 1,
        "size": 3,
        "heights": [0.0, 0.6, 0.0, 0.0, 0.8, 0.0, 0.0, 0.4, 0.0],
    })
    authored_height = sample_heightfield(terrain, 0.0, 0.0)
    curved_surface_height = sample_heightfield_curve(terrain, 0.0, 0.0)
    assert authored_height == 0.0
    assert curved_surface_height > 0.0
    assert authored_height == 0.0  # Water classification uses the authored bilinear field.


def test_surface_payload_interleaves_height_and_distance_from_bilinear_shore_support():
    size = 5
    heights = [0.0] * (size * size)
    heights[2 * size + 2] = 0.75
    terrain = normalize_heightfield({"version": 1, "size": size, "heights": heights})
    payload = heightfield_surface_bytes(terrain)
    pairs = struct.unpack(f"<{size * size * 2}f", payload)

    for y in range(size):
        for x in range(size):
            index = (y * size + x) * 2
            expected_distance = math.hypot(max(abs(x - 2) - 1, 0), max(abs(y - 2) - 1, 0)) / (size - 1)
            assert pairs[index] == heights[y * size + x]
            assert pairs[index + 1] == pytest.approx(expected_distance, abs=1e-7)
            assert math.isfinite(pairs[index + 1])

    # The one-texel Chebyshev expansion includes bilinear-positive zero samples.
    assert pairs[(1 * size + 1) * 2 + 1] == 0.0
    assert pairs[(0 * size + 2) * 2 + 1] == pytest.approx(0.25)
    assert pairs[(0 * size + 0) * 2 + 1] == pytest.approx(math.sqrt(2) / 4.0)


def test_surface_payload_is_finite_deterministic_at_boundaries_and_all_water_or_solid():
    size = 4
    water = normalize_heightfield({"version": 1, "size": size, "heights": [0.0] * (size * size)})
    water_payload = heightfield_surface_bytes(water)
    water_pairs = struct.unpack(f"<{size * size * 2}f", water_payload)
    assert water_payload == heightfield_surface_bytes(water)
    assert all(math.isfinite(value) for value in water_pairs)
    assert water_pairs[0::2] == (0.0,) * (size * size)
    assert water_pairs[1::2] == (1.0,) * (size * size)

    solid = normalize_heightfield({"version": 1, "size": size, "heights": [0.2] * (size * size)})
    solid_payload = heightfield_surface_bytes(solid)
    solid_pairs = struct.unpack(f"<{size * size * 2}f", solid_payload)
    assert all(math.isfinite(value) for value in solid_pairs)
    assert solid_pairs[0::2] == pytest.approx((0.2,) * (size * size))
    assert solid_pairs[1::2] == (0.0,) * (size * size)

    edge_heights = [0.0] * (size * size)
    edge_heights[0] = 1.0
    edge = normalize_heightfield({"version": 1, "size": size, "heights": edge_heights})
    edge_pairs = struct.unpack(f"<{size * size * 2}f", heightfield_surface_bytes(edge))
    distance = lambda x, y: edge_pairs[(y * size + x) * 2 + 1]
    assert distance(1, 1) == 0.0
    assert distance(2, 2) == pytest.approx(math.sqrt(2) / 3.0)
    assert distance(3, 3) == pytest.approx(math.sqrt(8) / 3.0)
    assert all(math.isfinite(value) for value in edge_pairs)


def test_the_surface_payload_is_the_scalar_transforms_bytes_on_every_shape_of_field():
    """The array form a brush preview pays for per frame packs exactly what the scalar transform does: random
    fields at every small size, all water, all land, sparse cells of each, and the largest grid."""
    import random

    from rendering.gl_programs.heightfield import HEIGHTFIELD_MAX_SIZE
    rng = random.Random(5)
    fields = []
    for size in list(range(2, 24)) + [33, 65]:
        for water in (0.0, 0.1, 0.5, 0.9, 0.99, 1.0):
            fields.append((size, [0.0 if rng.random() < water else rng.uniform(1e-6, 1.0) for _ in range(size * size)]))
    size = HEIGHTFIELD_MAX_SIZE
    fields.append((size, [0.0 if (x - 90) ** 2 + (y - 140) ** 2 < 70 ** 2 or rng.random() < 0.02 else 0.3
                          for y in range(size) for x in range(size)]))
    for size, heights in fields:
        record = normalize_heightfield({"version": 1, "size": size, "heights": heights})
        assert heightfield_surface_bytes(record) == _surface_bytes_reference(record), size


def test_heightfield_rejects_positive_float32_underflow_and_keeps_minimum_normal():
    minimum_normal = 2.0 ** -126
    terrain = normalize_heightfield({
        "version": 1,
        "size": 2,
        "heights": [minimum_normal, 0.25, 0.0, 0.0],
    })
    assert terrain["heights"] == [minimum_normal, 0.25, 0.0, 0.0]
    assert struct.unpack_from("<f", heightfield_bytes(terrain), 0)[0] == minimum_normal
    assert struct.unpack_from("<f", heightfield_surface_bytes(terrain), 0)[0] == minimum_normal

    for too_small in (1e-50, math.nextafter(minimum_normal, 0.0)):
        with pytest.raises(ValueError, match="normal float32"):
            normalize_heightfield({"version": 1, "size": 2,
                                   "heights": [too_small, 0.0, 0.0, 0.0]})

    zero = normalize_heightfield({"version": 1, "size": 2, "heights": [-0.0, 0.0, 0.0, 0.0]})
    assert zero["heights"] == [0.0, 0.0, 0.0, 0.0]


def test_a_remembered_grid_still_rejects_every_malformed_record_the_way_validation_does():
    """The canonical memo (18 Dec) never lets a malformed record through or changes its error: an unhashable height,
    a bool or an int beside an equal float, and a repeat of an invalid record all fail as validation fails."""
    import pytest
    from rendering.gl_programs.heightfield import normalize_heightfield

    good = {"version": 1, "size": 2, "heights": [0.0, 0.25, 0.5, 1.0]}
    first = normalize_heightfield(good)
    again = normalize_heightfield(dict(good))
    assert again == first and again["heights"] is not first["heights"]   # remembered, handed out as its own copy
    again["heights"][0] = 0.75
    assert normalize_heightfield(good)["heights"][0] == 0.0               # a caller's edit never reaches the memo
    for heights in ([[0.0], 0.25, 0.5, 1.0], [0.0, 0.25, 0.5, True], [0.0, 0.25, 0.5, float("nan")]):
        for _ in range(2):
            with pytest.raises(ValueError):
                normalize_heightfield({"version": 1, "size": 2, "heights": heights})
    assert normalize_heightfield({"version": 1, "size": 2, "heights": [0, 0.25, 0.5, 1]})["heights"] == [
        0.0, 0.25, 0.5, 1.0]
