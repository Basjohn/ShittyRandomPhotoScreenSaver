"""Where a ray meets Neon Lake's drawn land or water, on the CPU (``neon_terrain_surface``: the land without the music's
reaction or the fine detail).

Two ask: the Studio's terrain brush for the place under the pointer (``ui/studio/shockwave_grid_adapter.py``), and a pan
for how far away that place is (``core.settings.neon_lake_camera.SPEC``'s ``sight_hook``). Pure numpy: no Qt, no GL.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from core.constants.neon_lake_world import DEPTH, FAR_PLANE, NOMINAL_HALF_WIDTH
from rendering.gl_programs.heightfield import heightfield_basin, heightfield_origin
from rendering.gl_programs.neon_terrain_surface import scene_surface, terrain_delta

PICK_SAMPLES = 512          # samples along a ray, spaced geometrically from the eye to the far plane
PICK_REFINE = 24            # bisection steps on the first crossing
SIGHT = (160, 3)            # a pan's samples and steps: within a hundredth of the way, in a tenth of the time


@dataclass(frozen=True)
class Terrain:
    """An authored terrain as a ray reads it: the stored grid, where the basin and the authored origin sit in it, a
    grown grid's overlay on the generated land and the scene's Terrain Height."""
    size: int
    grid: Any
    basin: tuple[int, int, int]
    origin: tuple[int, int, int]
    delta: Any
    height: float


_SURFACE: list = [None, None]      # the newest record (by identity) and its arrays: a stroke picks on one record


def terrain_of(record: Mapping[str, Any], height: float) -> Terrain:
    """``record`` is a normalized settings record or the presentation's packed one."""
    if _SURFACE[0] is not record:
        size = int(record["size"])
        if "heights" in record:
            grid = np.asarray(record["heights"], dtype=np.float64)
            origin = heightfield_origin(record)
        else:
            grid = np.frombuffer(record["data"], dtype="<f4")[::2].astype(np.float64)
            left, front, right, _back = (round(v * (size - 1)) for v in record.get("origin_rect", (0., 0., 1., 1.)))
            origin = (left, front, right - left)
        grid, basin = grid.reshape(size, size), heightfield_basin(record)
        _SURFACE[:] = [record, (size, grid, basin, origin, terrain_delta(grid, basin, origin))]
    return Terrain(*_SURFACE[1], float(height))


def ground(terrain: Terrain, gu, gv):
    """The drawn ground's world height at grid uv, on the stored grid or past it (land scaled by Terrain Height,
    water at the scene's level)."""
    land, water = scene_surface(terrain.grid, terrain.basin, gu, gv, terrain.origin, terrain.delta)
    return np.where(water, land, land * terrain.height)


def grid_uv(size: int, basin, x, z):
    """World x / z -> grid uv (the inverse of ``neon_terrain_surface.world_points``)."""
    x0, y0, cells = basin
    n1 = size - 1
    return (((x / (2.0 * NOMINAL_HALF_WIDTH) + 0.5) * cells + x0) / n1, ((-z / DEPTH) * cells + y0) / n1)


def ray_to_ground(terrain: Terrain, eye, direction, samples: int = PICK_SAMPLES,
                  refine: int = PICK_REFINE) -> float | None:
    """How many times ``direction`` lies between ``eye`` and the first drawn ground along it; None on the sky."""
    eye, direction = np.asarray(eye, dtype=np.float64), np.asarray(direction, dtype=np.float64)

    def above(t):
        p = eye + np.multiply.outer(t, direction)
        gu, gv = grid_uv(terrain.size, terrain.basin, p[..., 0], p[..., 2])
        return p[..., 1] - ground(terrain, gu, gv)

    t = np.geomspace(0.01, FAR_PLANE, samples)
    crossing = np.flatnonzero(above(t) <= 0.0)
    if crossing.size == 0:
        return None
    index = int(crossing[0])
    near, far = (0.0, float(t[0])) if index == 0 else (float(t[index - 1]), float(t[index]))
    for _ in range(refine):
        middle = 0.5 * (near + far)
        if float(above(np.array([middle]))[0]) > 0.0:
            near = middle
        else:
            far = middle
    return far


def sight(values: Mapping[str, Any], axes, eye, across: float, upward: float) -> float | None:
    """``FramedCameraSpec.sight_hook``: how far ahead the land or water stands there; None on the sky."""
    direction = tuple(across * axes[i] + upward * axes[3 + i] - axes[6 + i] for i in range(3))
    terrain = terrain_of(values["shockwave_grid_terrain"], float(values["shockwave_grid_terrain_height"]))
    return ray_to_ground(terrain, eye, direction, *SIGHT)


__all__ = ["PICK_REFINE", "PICK_SAMPLES", "Terrain", "grid_uv", "ground", "ray_to_ground", "sight", "terrain_of"]
