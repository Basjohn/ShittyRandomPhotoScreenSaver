"""Static, mode-owned landscape overscan lattice for Neon Lake.

The authored rectangle stays an exact 0..1 sub-lattice. The continuation extends
on every side with geometrically growing cell widths, so density is preserved
at the seam without tessellating the entire distant world at editor resolution.
Both triangles and point markers consume the exact same coordinates.
"""
from __future__ import annotations

import bisect
import math
from array import array
from functools import lru_cache

import numpy as np

from core.constants.neon_lake_world import FAR_OVERSCAN

# Outside the authored domain the land reaches on toward the horizon (left, right, front, back in UV units).
BASIN_OVERSCAN = FAR_OVERSCAN


def _axis(cells: int, before: float, after: float, lead: float = 0.0, trail: float = 0.0) -> tuple[float, ...]:
    """Fine cells across the authored grid (the basin's 0..1 plus ``lead``/``trail`` it reaches past it), then
    geometrically growing overscan."""
    if cells < 2 or not all(math.isfinite(v) and v > 0.0 for v in (before, after)) or min(lead, trail) < 0.0:
        raise ValueError('invalid basin mesh geometry')
    step = 1.0 / cells
    first, last = -math.ceil(lead * cells - 1e-9), cells + math.ceil(trail * cells - 1e-9)

    def extension(limit: float) -> list[float]:
        positions = []
        distance = 0.0
        stride = step
        while distance < limit:
            distance = min(limit, distance + stride)
            positions.append(distance)
            # Cells grow with distance (an even share of the view), so the far ring stays cheap.
            stride = min(0.04 + 0.12 * distance, stride * 1.20)
        return positions

    low, high = first / cells, last / cells
    return tuple([low - v for v in reversed(extension(before))] +
                 [index / cells for index in range(first, last + 1)] +
                 [high + v for v in extension(after)])


NO_EXTENT = (0.0, 0.0, 0.0, 0.0)
# On the camera's side of the basin (basin v rows BASIN_MESH_FINE_ROWS: the authored land in front of it, where the
# starting views stand) the surface triangles split each mark-lattice cell this many times per axis (marks
# unchanged): straight segments from mark to mark kinked every dune and ridge line there, where cells are largest
# on screen. Farther cells are a few pixels across; the overscan behind the eye is never seen up close.
BASIN_MESH_SUBDIVISION = 2
BASIN_MESH_FINE_ROWS = (-0.8, 0.0)


@lru_cache(maxsize=8)
def basin_lattice(cells: tuple[int, int], extent: tuple[float, float, float, float] = NO_EXTENT
                  ) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """``extent`` (left, right, front, back): how far the authored grid reaches past the basin, in basin uv."""
    columns, rows = cells
    left, right, front, back = BASIN_OVERSCAN
    lead_x, trail_x, lead_y, trail_y = extent
    return _axis(columns, left, right, lead_x, trail_x), _axis(rows, front, back, lead_y, trail_y)


def _subdivided(axis: tuple[float, ...], parts: int) -> tuple[float, ...]:
    """The axis with each interval split into ``parts`` equal steps; every original position is kept exactly."""
    if parts <= 1:
        return axis
    out = []
    for a, b in zip(axis, axis[1:]):
        out.extend(a + (b - a) * k / parts for k in range(parts))
    out.append(axis[-1])
    return tuple(out)


def _reach_parts(axis: tuple[float, ...], cells: int, lead: float, trail: float
                 ) -> tuple[list[int], list[bool]]:
    """Per lattice interval along one axis: how many equal steps bring it to the tier's own cell width (an even
    count past the origin, so it nests with the camera-side band's halves; 1 on the origin, already that fine) and
    whether it lies past the origin."""
    inner_low, inner_high = -lead, 1.0 + trail
    steps, past = [], []
    for a, b in zip(axis, axis[1:]):
        outside = a < inner_low - 1e-9 or b > inner_high + 1e-9
        steps.append(max(2, 2 * math.ceil((b - a) * cells / 2.0 - 1e-9)) if outside else 1)
        past.append(outside)
    return steps, past


def _reached(axis: tuple[float, ...], low: float, high: float) -> range:
    """The lattice intervals along one axis that ``low`` .. ``high`` (basin uv) reaches into."""
    first = bisect.bisect_right(axis, low + 1e-9) - 1
    last = bisect.bisect_left(axis, high - 1e-9)
    return range(max(0, first), min(len(axis) - 1, last))


def _quads(u0, u1, v0, v1, out: np.ndarray | None = None) -> np.ndarray:
    """Each step's two triangles (u0 v0, u0 v1, u1 v1; u0 v0, u1 v1, u1 v0) over the broadcast shape of the four
    coordinate arrays, the twelve values on the last axis: C order emits them step after step. ``out`` (that
    shape) receives them in place."""
    if out is None:
        out = np.empty(np.broadcast_shapes(*(np.shape(v) for v in (u0, u1, v0, v1))) + (12,), dtype=np.float64)
    for index, value in enumerate((u0, v0, u0, v1, u1, v1, u0, v0, u1, v1, u1, v0)):
        out[..., index] = value
    return out


def _exact(values: np.ndarray) -> array:
    """The float64 values as the ``array('d')`` the callers take (one copy)."""
    out = array("d")
    out.frombytes(memoryview(np.ascontiguousarray(values, dtype=np.float64)).cast("B"))
    return out


def basin_mesh_vertices(cells: tuple[int, int], extent: tuple[float, float, float, float] = NO_EXTENT,
                        subdivide: int = 1, fine_rows: tuple[float, float] = (-math.inf, math.inf),
                        reach: tuple[tuple[float, float, float, float], ...] | None = None) -> array:
    """Triangles over the mark lattice. Rows inside ``fine_rows`` (basin v from, to; the camera's side of the basin)
    split every lattice cell ``subdivide`` times along both axes, so the surface (and the ridge lines drawn from its
    silhouette) follows the smooth land between marks there instead of straight segments from mark to mark, where
    the cells are largest on screen. The coarse rows either side fan to the fine rows' extra vertices, so the two
    never leave a crack; every mark stays exactly a triangle vertex.

    ``extent`` is the authored origin's reach past the basin (the mark lattice's fine part). ``reach`` is the tiles
    the terrain brush has painted past the origin (each left, front, right, back in basin uv; None while nothing
    is): the overscan cells under them are split to the tier's own cell width, so land painted there has triangles
    to stand on, while the marks and every triangle outside them stay exactly as they were.

    Returned as a compact ``array('d')`` (exact coordinates; ``upload_bytes`` turns it into the float32 bytes the
    upload takes) and built per call, never cached: the renderer keeps the uploaded mesh by its key and holds no
    copy. (It was an eight-entry cache of Python float tuples keyed by the painted reach: 22-30 MB each, kept after
    upload and after the mode left.) Shared edges compute the very same coordinates on both sides, so they round
    to the same float32 and stay crack-free.

    Built a row (or a run of like cells) at a time with NumPy: the same float64 operations in the same order as
    a per-element build, so the same values in the same emission order (``tests/test_neon_lake_basin_mesh_bytes``
    pins them); a preset switch rebuilt it on the GUI thread one element at a time (Red Sun Desert 1.2 s)."""
    parts = int(subdivide)
    if parts < 1:
        raise ValueError('invalid basin mesh subdivision')
    if reach:
        return _grown_mesh_vertices(cells, extent, parts, fine_rows, tuple(tuple(tile) for tile in reach))
    xs, ys = basin_lattice(cells, extent)
    lattice_x = np.asarray(xs, dtype=np.float64)
    fine_x = np.asarray(_subdivided(xs, parts), dtype=np.float64)
    chunks = []
    half = parts // 2
    # A coarse cell whose edge at the fine row carries that row's extra vertices: its edge points, (u1 - u0) * k
    # / parts past u0 as the fine row's own, and the apex each fan triangle leans on.
    u0, u1 = lattice_x[:-1, None], lattice_x[1:, None]
    edge = np.concatenate((u0 + (u1 - u0) * np.arange(parts, dtype=np.float64) / parts, u1), axis=1)
    apex = np.where(np.arange(parts) < half, u0, u1)

    def fan(fine_v, coarse_v):
        spokes = np.stack(np.broadcast_arrays(edge[:, :-1], fine_v, apex, coarse_v, edge[:, 1:], fine_v), axis=-1)
        closing = np.stack(np.broadcast_arrays(edge[:, half], fine_v, u0[:, 0], coarse_v, u1[:, 0], coarse_v),
                           axis=-1)
        chunks.append(np.concatenate((spokes, closing[:, None, :]), axis=1))

    def fine(v0, v1):
        return parts > 1 and fine_rows[0] <= v0 and v1 <= fine_rows[1]

    rows = list(zip(ys, ys[1:]))
    for index, (v0, v1) in enumerate(rows):
        if fine(v0, v1):
            sub = np.asarray(_subdivided((v0, v1), parts), dtype=np.float64)
            chunks.append(_quads(fine_x[None, :-1], fine_x[None, 1:], sub[:-1, None], sub[1:, None]))
        elif index > 0 and fine(*rows[index - 1]):
            fan(v0, v1)
        elif index + 1 < len(rows) and fine(*rows[index + 1]):
            fan(v1, v0)
        else:
            chunks.append(_quads(lattice_x[:-1], lattice_x[1:], v0, v1))
    return _exact(np.concatenate([np.ravel(chunk) for chunk in chunks]))


def _grown_mesh_vertices(cells, extent, parts: int, fine_rows, reach) -> array:
    """The same triangles with the overscan cells under painted far land split finer (``basin_mesh_vertices``).

    Each lattice cell takes whole equal steps per axis: the camera-side band's ``parts``, the grown region's
    ``_reach_parts`` (even, so the two nest), their product where both apply. A cell whose four edges carry
    exactly its own steps is a regular patch (an unsplit one is the ordinary two triangles, a band cell the ordinary
    split); a cell beside a finer neighbour keeps its own triangles where the ordinary fan fits and otherwise fans
    from its centre to every vertex on its border, so no edge is ever left with a vertex only one side uses.

    A cell whose four edges carry only its own steps (plain) is a grid of ordinary quads, emitted step row after
    step row: every plain cell with the same steps is built at once and placed where the row-major cell loop puts
    it. Every other cell takes the per-cell code below, unchanged."""
    columns, rows = cells
    xs, ys = basin_lattice(cells, extent)
    lead_x, trail_x, lead_y, trail_y = extent
    steps_x, past_x = _reach_parts(xs, columns, lead_x, trail_x)
    steps_y, past_y = _reach_parts(ys, rows, lead_y, trail_y)
    nx, ny = len(xs) - 1, len(ys) - 1
    # The lattice cells under any painted tile.
    reached = np.zeros((ny, nx), dtype=bool)
    for left, front, right, back in reach:
        across, along = _reached(xs, left, right), _reached(ys, front, back)
        reached[along.start:along.stop, across.start:across.stop] = True
    half = parts // 2
    # Under a painted tile and past the origin (on either axis): the grown ring. A cell's steps along one axis
    # depend only on its column (or row) when it is grown, so a grown and an ungrown neighbour's counts along
    # their shared edge still nest (one of them is 1). Outside the lattice a neighbour counts one step.
    band = np.array([parts > 1 and fine_rows[0] <= ys[j] and ys[j + 1] <= fine_rows[1] for j in range(ny)],
                    dtype=bool)
    scale = np.where(band, parts, 1)[:, None]
    grown = reached & (np.asarray(past_x, dtype=bool)[None, :] | np.asarray(past_y, dtype=bool)[:, None])
    step_u = np.pad(np.where(grown, np.asarray(steps_x)[None, :], 1) * scale, 1, constant_values=1)
    step_v = np.pad(np.where(grown, np.asarray(steps_y)[:, None], 1) * scale, 1, constant_values=1)
    own_u, own_v = step_u[1:-1, 1:-1], step_v[1:-1, 1:-1]
    # A shared edge takes the finer side's steps (the counts nest, so the coarser side's are among them): per cell,
    # how many of the neighbour's steps lie along each of its own.
    below = np.maximum(own_u, step_u[:-2, 1:-1]) // own_u
    above = np.maximum(own_u, step_u[2:, 1:-1]) // own_u
    left_of = np.maximum(own_v, step_v[1:-1, :-2]) // own_v
    right_of = np.maximum(own_v, step_v[1:-1, 2:]) // own_v
    plain = (below == 1) & (above == 1) & (left_of == 1) & (right_of == 1)
    lattice_x, lattice_y = np.asarray(xs, dtype=np.float64), np.asarray(ys, dtype=np.float64)
    points = array("d")

    def split(a: float, b: float, count: int) -> list[float]:
        # The share first: k / count is the same number however a finer neighbour counts the same point (2/8, 1/4),
        # so both sides of a shared edge place it identically.
        return [a + (b - a) * (k / count) for k in range(count)] + [b]

    def patch(below: list, right: list, above: list, left: list) -> None:
        """One step of a cell from its four edges' points (each low to high; more than two where a finer
        neighbour's steps lie along it)."""
        (u0, v0), (u1, v1) = (below[0], left[0]), (below[-1], left[-1])
        if len(below) == len(right) == len(above) == len(left) == 2:
            points.extend((u0, v0, u0, v1, u1, v1, u0, v0, u1, v1, u1, v0))
        elif len(left) == len(right) == 2 and sorted((len(below), len(above))) == [2, parts + 1]:
            # The ordinary fan of a coarse step beside the camera-side band's halves.
            fine_v, coarse_v, edge = (v0, v1, below) if len(below) > 2 else (v1, v0, above)
            for k in range(parts):
                apex = u0 if k < half else u1
                points.extend((edge[k], fine_v, apex, coarse_v, edge[k + 1], fine_v))
            points.extend((edge[half], fine_v, u0, coarse_v, u1, coarse_v))
        else:
            border = ([(u, v0) for u in below[:-1]] + [(u1, v) for v in right[:-1]]
                      + [(u, v1) for u in reversed(above[1:])] + [(u0, v) for v in reversed(left[1:])])
            centre = (0.5 * (u0 + u1), 0.5 * (v0 + v1))
            for a, b in zip(border, border[1:] + border[:1]):
                points.extend((*centre, *b, *a))

    def cell(i: int, j: int) -> None:
        sx, sy = int(own_u[j, i]), int(own_v[j, i])
        below_, above_ = int(below[j, i]), int(above[j, i])
        left, right = int(left_of[j, i]), int(right_of[j, i])
        us, vs = split(xs[i], xs[i + 1], sx), split(ys[j], ys[j + 1], sy)
        edges = {"below": split(xs[i], xs[i + 1], sx * below_), "above": split(xs[i], xs[i + 1], sx * above_),
                 "left": split(ys[j], ys[j + 1], sy * left), "right": split(ys[j], ys[j + 1], sy * right)}
        for b in range(sy):
            for a in range(sx):
                patch(edges["below"][a * below_:(a + 1) * below_ + 1] if b == 0 else us[a:a + 2],
                      edges["right"][b * right:(b + 1) * right + 1] if a == sx - 1 else vs[b:b + 2],
                      edges["above"][a * above_:(a + 1) * above_ + 1] if b == sy - 1 else us[a:a + 2],
                      edges["left"][b * left:(b + 1) * left + 1] if a == 0 else vs[b:b + 2])

    # Each cell's values in row-major cell order: a plain cell's sx * sy quads, any other cell's from cell().
    size = np.where(plain, own_u * own_v * 12, 0)
    other = {}
    for j, i in zip(*(index.tolist() for index in np.nonzero(~plain))):
        cell(i, j)
        other[j, i] = np.array(points, dtype=np.float64)
        size[j, i] = len(points)
        del points[:]
    start = (np.cumsum(size) - size.ravel()).reshape(size.shape)
    out = np.empty(int(size.sum()), dtype=np.float64)
    for (j, i), values in other.items():
        out[start[j, i]:start[j, i] + len(values)] = values
    # The plain cells grouped by their steps (one sort, not a mask per group).
    js, cs = np.nonzero(plain)
    keys_u, keys_v = own_u[js, cs], own_v[js, cs]
    order = np.lexsort((keys_v, keys_u))
    js, cs, keys_u, keys_v = js[order], cs[order], keys_u[order], keys_v[order]
    edges = np.flatnonzero((keys_u[1:] != keys_u[:-1]) | (keys_v[1:] != keys_v[:-1])) + 1
    for first, stop in zip([0, *edges.tolist()], [*edges.tolist(), len(js)]):
        # Every plain cell split sx by sy: split()'s a + (b - a) * (k / count) along both axes.
        sx, sy, gj, gc = int(keys_u[first]), int(keys_v[first]), js[first:stop], cs[first:stop]
        u0, u1 = lattice_x[gc, None], lattice_x[gc + 1, None]
        v0, v1 = lattice_y[gj, None], lattice_y[gj + 1, None]
        us = np.concatenate((u0 + (u1 - u0) * (np.arange(sx) / sx), u1), axis=1)
        vs = np.concatenate((v0 + (v1 - v0) * (np.arange(sy) / sy), v1), axis=1)
        at, count = start[gj, gc], sx * sy * 12
        if len(gc) <= 64:  # few large cells (the far grown ring): each written in place
            for index, offset in enumerate(at.tolist()):
                _quads(us[index, None, :-1], us[index, None, 1:], vs[index, :-1, None], vs[index, 1:, None],
                       out[offset:offset + count].reshape(sy, sx, 12))
        else:
            block = _quads(us[:, None, :-1], us[:, None, 1:], vs[:, :-1, None], vs[:, 1:, None])
            out[at[:, None] + np.arange(count)] = block.reshape(len(gc), count)
    return _exact(out)


def basin_mesh_points(cells: tuple[int, int], extent: tuple[float, float, float, float] = NO_EXTENT) -> array:
    """The marks (every lattice point, row after row: u, v), built per call like ``basin_mesh_vertices`` and never
    cached."""
    xs, ys = basin_lattice(cells, extent)
    grid = np.empty((len(ys), len(xs), 2), dtype=np.float64)
    grid[..., 0], grid[..., 1] = np.asarray(xs)[None, :], np.asarray(ys)[:, None]
    return array("d", grid.tobytes())


def upload_bytes(values) -> bytes:
    """Coordinates as the float32 bytes a mesh upload takes (the GPU's own precision); the caller drops both. The
    same C cast as ``array('f', values)``, done at once rather than one Python float at a time (281 ms for Red Sun
    Desert's mesh)."""
    return np.asarray(values, dtype=np.float64).astype(np.float32).tobytes()
