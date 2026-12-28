"""The sun as it is seen from under water; the water itself is ``rendering.gl_programs.scene3d_water``."""
from __future__ import annotations

import math

WATER_IOR = 1.33


def water_sun_below(sun: tuple[float, float, float]) -> tuple[float, float, float]:
    """CPU mirror of ``waterSunBelow``."""
    length = math.sqrt(sum(c * c for c in sun))
    ix, iy, iz = (-c / length for c in sun)
    eta = 1.0 / WATER_IOR
    cos_i = -iy
    k = 1.0 - eta * eta * (1.0 - cos_i * cos_i)
    bx, by, bz = eta * ix, eta * iy + (eta * cos_i - math.sqrt(k)), eta * iz
    norm = math.sqrt(bx * bx + by * by + bz * bz)
    return -bx / norm, -by / norm, -bz / norm


__all__ = ["WATER_IOR", "water_sun_below"]
