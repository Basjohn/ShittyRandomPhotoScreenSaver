"""Canonical authored heightfields, independent of Qt, GL and runtime displacement.

Rows run from the near/front edge (v=0) to the far/back edge (v=1). Normalize once at
input/configure boundaries; sampling and packing consume that canonical record. Water
is exactly an authored sampled height of zero, regardless of any rendered displacement.
"""
from __future__ import annotations

from collections.abc import Mapping
import math
import struct
import threading

_FLOAT32_MIN_NORMAL = 2.0 ** -126
# The largest admitted grid side. Every consumer (the GPU texture included) takes this one limit: an editor
# extension toward the horizon grows a 65-cell basin past 65, and a narrower texture bound rejected it mid-frame.
HEIGHTFIELD_MAX_SIZE = 257
_SIZE_ERROR = f"heightfield size must be a whole number within 2..{HEIGHTFIELD_MAX_SIZE}"


def _size(value: object) -> int:
    if isinstance(value, bool):
        raise ValueError(_SIZE_ERROR)
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(_SIZE_ERROR) from exc
    if not math.isfinite(number) or number != int(number) or not 2 <= number <= HEIGHTFIELD_MAX_SIZE:
        raise ValueError(_SIZE_ERROR)
    return int(number)


# The last few canonical records, keyed by their whole input (each height's type included, so a bool or an int never
# passes for the float it equals): a settings pass admits the same grid twice and every pass after it again (a preset
# click re-admitted an unchanged 65x65 terrain at 0.64 ms a time on the GUI thread, 18 Dec). Only inputs that passed
# validation are stored, so an invalid record still fails loudly every time.
_MEMO: "dict[tuple, dict]" = {}
_MEMO_SIZE = 4
_MEMO_LOCK = threading.Lock()   # settings passes run on the GUI thread and on workers


def _memo_key(value: object) -> tuple | None:
    if not isinstance(value, Mapping):
        return None
    raw = value.get("heights")
    if not isinstance(raw, (list, tuple)):
        return None
    try:
        extras = tuple((name, type(value[name]), repr(value[name])) for name in ("version", "size", "basin", "origin")
                       if name in value)
        key = (extras, tuple(raw), tuple(map(type, raw)))
        hash(key)   # an unhashable height (a nested list) is not remembered; validation rejects it as before
        return key
    except Exception:
        return None


def _record_copy(record: dict) -> dict:
    copy = dict(record)
    copy["heights"] = list(record["heights"])
    for name in ("basin", "origin"):
        if name in copy:
            copy[name] = list(copy[name])
    return copy


def normalize_heightfield(value: object) -> dict:
    key = _memo_key(value)
    if key is not None:
        with _MEMO_LOCK:
            known = _MEMO.get(key)
        if known is not None:
            return _record_copy(known)
    record = _normalize_heightfield(value)
    if key is not None:
        kept = _record_copy(record)
        with _MEMO_LOCK:
            while len(_MEMO) >= _MEMO_SIZE:
                _MEMO.pop(next(iter(_MEMO)))
            _MEMO[key] = kept
    return record


def _normalize_heightfield(value: object) -> dict:
    if not isinstance(value, Mapping) or value.get("version") != 1 or isinstance(value.get("version"), bool):
        raise ValueError("heightfield requires a version-1 record")
    size = _size(value.get("size"))
    raw = value.get("heights")
    if not isinstance(raw, (list, tuple)) or len(raw) != size * size:
        raise ValueError("heightfield requires exactly size squared heights")
    heights = []
    for height in raw:
        if isinstance(height, bool):
            raise ValueError("heightfield heights must be finite numbers within 0..1")
        try:
            number = float(height)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("heightfield heights must be finite numbers within 0..1") from exc
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            raise ValueError("heightfield heights must be finite numbers within 0..1")
        if 0.0 < number < _FLOAT32_MIN_NORMAL:
            raise ValueError("positive heightfield heights must be representable as normal float32 values")
        heights.append(0.0 if number == 0.0 else number)
    record = {"version": 1, "size": size, "heights": heights}
    basin = heightfield_basin({"size": size, **({"basin": value["basin"]} if "basin" in value else {})})
    if basin != (0, 0, size - 1):
        record["basin"] = list(basin)
    origin = heightfield_origin({"size": size, **({"origin": value["origin"]} if "origin" in value else {})})
    if origin != (0, 0, size - 1):
        if not (origin[0] <= basin[0] and origin[1] <= basin[1] and basin[0] + basin[2] <= origin[0] + origin[2]
                and basin[1] + basin[2] <= origin[1] + origin[2]):
            raise ValueError("heightfield origin must contain the basin")
        record["origin"] = list(origin)
    return record


def _square(data: Mapping, name: str) -> tuple[int, int, int]:
    """A square of whole cells inside the grid (first column, first row, span); the whole grid when absent."""
    size = int(data["size"])
    raw = data.get(name)
    if raw is None:
        return 0, 0, size - 1
    try:
        x0, y0, cells = (int(v) for v in raw)
        if any(float(v) != int(v) or isinstance(v, bool) for v in raw):
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError(f"heightfield {name} must be three whole numbers: column, row, cells") from exc
    if cells < 1 or x0 < 0 or y0 < 0 or x0 + cells > size - 1 or y0 + cells > size - 1:
        raise ValueError(f"heightfield {name} must lie inside the grid")
    return x0, y0, cells


def heightfield_basin(data: Mapping) -> tuple[int, int, int]:
    """Where the scene's basin sits in the grid: first column, first row and its span in cells.

    A grid extended toward the horizon keeps the basin's own cells exactly (no resampling); the default
    is the whole grid. ``x0 + cells`` and ``y0 + cells`` stay inside the grid.
    """
    return _square(data, "basin")


def heightfield_origin(data: Mapping) -> tuple[int, int, int]:
    """The authored origin: the square of cells the scene's generated landscape starts from (first column, first
    row, span in cells); the whole grid by default.

    A grid the terrain brush grew past its edge keeps the square it had: the land beyond that square is still the
    generated landscape (its heights, the distant curvature, the fade of detail and glow are all measured from the
    origin's edge), now with stored cells over it that the brush can paint. Growing therefore changes nothing on
    screen; only painting does.
    """
    return _square(data, "origin")


def heightfield_origin_rect(data: Mapping) -> tuple[float, float, float, float]:
    """The authored origin in grid uv: (left, front, right, back); (0, 0, 1, 1) for a grid that never grew."""
    x0, y0, cells = heightfield_origin(data)
    n1 = int(data["size"]) - 1
    return x0 / n1, y0 / n1, (x0 + cells) / n1, (y0 + cells) / n1


def heightfield_grid_transform(data: Mapping) -> tuple[float, float, float]:
    """(left, front, scale): grid uv = (basin uv + (left, front)) * scale; identity for an unextended grid."""
    x0, y0, cells = heightfield_basin(data)
    return x0 / cells, y0 / cells, cells / (int(data["size"]) - 1)


def heightfield_extent(data: Mapping) -> tuple[float, float, float, float]:
    """How far the grid reaches past the basin on each side (left, right, front, back), in basin uv units."""
    x0, y0, cells = heightfield_basin(data)
    span = (int(data["size"]) - 1) / cells
    return x0 / cells, span - 1.0 - x0 / cells, y0 / cells, span - 1.0 - y0 / cells


def heightfield_origin_extent(data: Mapping) -> tuple[float, float, float, float]:
    """How far the authored origin reaches past the basin on each side (left, right, front, back), in basin uv."""
    x0, y0, cells = heightfield_basin(data)
    ox, oy, span = heightfield_origin(data)
    return ((x0 - ox) / cells, (ox + span - x0) / cells - 1.0, (y0 - oy) / cells, (oy + span - y0) / cells - 1.0)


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


def heightfield_bytes(data: Mapping) -> bytes:
    """Pack a canonical record into immutable little-endian float32 texels."""
    return struct.pack(f"<{len(data['heights'])}f", *data["heights"])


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


def heightfield_surface_bytes(data: Mapping) -> bytes:
    """Pack row-major RG32F heights and distance-to-bank authored channels.

    The distance is measured from the bilinear-positive support: positive control
    samples are expanded by one Chebyshev texel, then an exact squared Euclidean
    distance transform is normalized by ``size - 1``. An all-water field uses
    distance 1, while every sample in the expanded solid support uses distance 0.

    Squared distances are whole numbers, so this array form is the same bytes as the scalar transform
    (``_surface_bytes_reference``, kept as the test oracle); it is what a brush preview pays per frame, and the
    scalar one cost 128 ms on the largest grid (this: a few).
    """
    import numpy as np

    size = int(data["size"])
    heights = np.asarray(data["heights"], dtype=np.float64).reshape(size, size)
    land = heights > 0.0
    if land.any():
        padded = np.pad(land, 1)
        support = np.zeros_like(land)
        for dy in range(3):
            for dx in range(3):
                support |= padded[dy:dy + size, dx:dx + size]
        # Along each row: the squared distance to the nearest support cell (a far sentinel where the row has none).
        index = np.arange(size)
        far = 4 * size
        left = np.maximum.accumulate(np.where(support, index, -far), axis=1)
        right = np.minimum.accumulate(np.where(support, index, far)[:, ::-1], axis=1)[:, ::-1]
        horizontal = np.minimum(index - left, right - index).astype(np.float64) ** 2
        # Down each column: the least of a row's squared distance plus the squared rows between.
        squared = np.empty((size, size))
        for y in range(size):
            squared[y] = (((index - y) ** 2)[:, None] + horizontal).min(axis=0)
        distances = np.sqrt(squared) / (size - 1)
    else:
        distances = np.ones((size, size))
    return np.stack([heights, distances], axis=-1).astype("<f4").tobytes()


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


def basin_profile(size: int = 65) -> dict:
    """Editable synthwave basin: broad zero lake, pointed banks and small islands."""
    n = _size(size)
    heights = []
    for y in range(n):
        v = y / (n - 1)
        for x in range(n):
            u = x / (n - 1)
            radius = math.hypot((u - 0.50) / 0.38, (v - 0.46) / 0.34)
            radius += 0.035*math.sin(17*u+13*v)+0.030*math.cos(23*u-19*v)
            bank = max(0.0, min(1.0, (radius - 1.0) / 0.35))
            peaks = max(amplitude * max(0.0, 1.0-math.hypot((u-px)/wx, (v-py)/wy))
                        for px,py,wx,wy,amplitude in (
                            (0.12,0.65,0.22,0.35,0.76), (0.43,0.94,0.20,0.29,1.0),
                            (0.84,0.72,0.24,0.30,0.70), (0.08,0.18,0.25,0.27,0.44),
                            (0.86,0.12,0.25,0.26,0.50), (0.23,0.94,0.22,0.20,0.46)))
            facets = 0.035 * (math.sin(63*u+19*v) + math.cos(47*v-23*u))
            land = bank * max(0.0, 0.045 + peaks + facets)
            # Three overlapping curved foreground lobes give the near bank
            # depth; the existing exact-zero lake remains enclosed behind it.
            foreground = max(amplitude*max(0.0,1.0-((u-centre)/width)**2-((v-0.02)/0.12)**2)**2
                             for centre,width,amplitude in ((0.16,0.15,0.10),(0.49,0.18,0.08),(0.82,0.16,0.12)))
            land += bank*foreground
            for ix, iy, radius, height in ((0.24,0.57,0.045,0.14),(0.75,0.48,0.035,0.08)):
                distance = math.hypot(u - ix, v - iy) / radius
                if distance < 1.0:
                    land += height * (1.0 - distance * distance) ** 2
            heights.append(min(1.0, land) if land > 0.0 else 0.0)
    return {"version": 1, "size": n, "heights": heights}
