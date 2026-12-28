"""Reference views and points of the Neon Lake scene for its tests, by the product's own camera and ground."""
from __future__ import annotations

import numpy as np

from core.settings import framed_camera as fc
from rendering.gl_programs.neon_lake_basin_program import SPEC, BasinView
from rendering.gl_programs.neon_terrain_surface import scene_surface, world_points


def orbit_view(turn: float, tilt: float, field=(0.0, 0.0, 1800.0, 1000.0), *, scale: float = 1.0,
               pan=(0.0, 0.0), fov: float = 30.0, position=(0.0, 0.0, 0.0)) -> BasinView:
    """A view from settings-unit pose values with no terrain floor."""
    axes = fc.camera_axes(SPEC, turn, tilt)
    eye, _offset = fc.resolve_camera_position(SPEC, turn, tilt, scale, pan[0], pan[1], fov, position, axes=axes)
    tan = fc.viewport_tangents(fov, field[2] / field[3], 1., SPEC.fov_range)
    return BasinView(eye, axes[:3], axes[3:6], axes[6:9], tan, tuple(field))


def surface_points(size: int, heights, basin, u, v, terrain_height: float = 1.0, origin=None) -> np.ndarray:
    """World positions of grid uv points resting on the scene's surface."""
    grid = np.asarray(heights, dtype=np.float64).reshape(size, size)
    land, _water = scene_surface(grid, basin, u, v, origin)
    return world_points(size, basin, np.asarray(u, dtype=np.float64), np.asarray(v, dtype=np.float64),
                        land * float(terrain_height))
