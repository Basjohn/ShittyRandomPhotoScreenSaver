"""The particle budget: how many of an effect's particles its 3D Detail tier draws."""
from __future__ import annotations


def particle_budget(count: int, detail) -> int:
    """How many of an effect's ``count`` particles its 3D Detail tier draws."""
    return round(count * detail.particles)
