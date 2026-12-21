"""A directional light's view of a scene (N4.h, Docs/Tasks/Design/N4_h_Shadows.md): the few numbers a shadow map is drawn
and read with. Pure: no Qt, no GPU, no mode; ``rendering.gl_programs.light_view_glsl`` holds the shader's side.

The view is laid round what casts, cut to where something receives, and it holds still: its texels lie on a lattice fixed
in the world for as long as the light's direction is, and their size moves in small steps, so what a texel covers never
depends on the camera. A shadow drawn through it does not crawl when the camera orbits or the bounds breathe.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

#: Texels kept clear at each side of the map: a filter's reach at the edge, and room for the lattice's own rounding.
GUARD_TEXELS = 4.0
#: How many sizes a texel takes per doubling: the map covers at most a tenth more a side than it needs.
SIZE_STEPS = 8


@dataclass(frozen=True)
class LightFit:
    """``place``: world to (across, down, depth), each 0 to 1 in the map (a column-major 4x4; depth 0 nearest the light).
    ``texel``: world units a texel covers, both ways. ``reach``: world units from depth 0 to depth 1. ``size``: the map."""

    place: tuple[float, ...]
    texel: float
    reach: float
    size: tuple[int, int]


def light_basis(direction: Sequence[float], along: Sequence[float] = (1.0, 0.0, 0.0)) -> np.ndarray:
    """Rows (across, down, forward): forward the way the light travels, across the world direction ``along`` as the light
    sees it, so a scene that is long one way lies along the map's long side."""
    forward = np.asarray(direction, float)
    length = float(np.linalg.norm(forward))
    if not math.isfinite(length) or length < 1e-9:
        raise ValueError("a light's direction is a finite vector with a length")
    forward = forward / length
    for candidate in (np.asarray(along, float), np.array((0.0, 0.0, 1.0)), np.array((1.0, 0.0, 0.0))):
        across = candidate - forward * float(candidate @ forward)
        if float(np.linalg.norm(across)) > 1e-3 * max(1.0, float(np.linalg.norm(candidate))):
            across = across / np.linalg.norm(across)
            return np.array((across, np.cross(forward, across), forward))
    raise ValueError("no direction across the light was found")


def floor_basis(direction: Sequence[float]) -> np.ndarray:
    """Rows (x, z, forward): where on the floor the light through a point lands, and forward the way the light travels. For
    what shadows a level floor alone: seen from a low light a floor is a sliver, and a map laid face-on to that light
    covers it with texels several times longer than wide. Laid on the floor itself, its texels are square there."""
    forward = light_basis(direction)[2]
    if forward[1] > -1e-3:
        raise ValueError("a light that shadows a floor travels down to it")
    return np.array(((1.0, -forward[0] / forward[1], 0.0), (0.0, -forward[2] / forward[1], 1.0), forward))


def box_corners(low: Sequence[float], high: Sequence[float]) -> np.ndarray:
    """The eight corners of a world box."""
    return np.array([(x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])], float)


def light_block(softest: float) -> int:
    """The block a light map is laid by when its widest blur is ``softest`` texels: a texel of the coarsest level that
    blur reads (``light_view_glsl.lightThroughLeft``: between the levels either side of log2(softest) - 1)."""
    return 2 ** max(math.ceil(math.log2(max(float(softest), 1.0)) - 1.0), 0)


def fit_light(direction: Sequence[float], casters, size: tuple[int, int], *, receivers=None,
              along: Sequence[float] = (1.0, 0.0, 0.0), guard: float = GUARD_TEXELS, block: int = 1,
              on_floor: bool = False) -> LightFit | None:
    """The view of a light travelling along ``direction`` over ``casters`` (N x 3 world points: the corners of what may
    cast), for a map of ``size`` texels. ``receivers``: the corners of what may be shadowed; the map covers only casters
    whose shadow can land there, and its depth reaches past the farthest receiver. ``block``: the map moves by whole
    blocks of this many texels, for one read through its levels (``light_block``): a coarser level's texels then cover the
    same places too. ``on_floor``: laid on the level floor it shadows (``floor_basis``), not face-on to the light. None:
    nothing casts on anything."""
    points = np.atleast_2d(np.asarray(casters, float))
    if points.size == 0 or not np.isfinite(points).all():
        return None
    basis = floor_basis(direction) if on_floor else light_basis(direction, along)
    seen = points @ basis.T
    low, high = seen.min(axis=0), seen.max(axis=0)
    near, far = float(low[2]), float(high[2])
    if receivers is not None:
        landed = np.atleast_2d(np.asarray(receivers, float)) @ basis.T
        if landed.size == 0 or not np.isfinite(landed).all():
            return None
        low, high = np.maximum(low, landed.min(axis=0)), np.minimum(high, landed.max(axis=0))
        far = max(far, float(landed[:, 2].max()))
        if low[0] >= high[0] or low[1] >= high[1]:
            return None
    width, height = int(size[0]), int(size[1])
    block = max(int(block), 1)
    spare = 2 * guard + 2 * block             # the guard, and what the lattice's own rounding may take off a side
    if width <= spare or height <= spare:
        raise ValueError(f"a {width} x {height} map leaves nothing inside its guard")
    # One texel size both ways, so a round penumbra is round in the map.
    need = max((high[0] - low[0]) / (width - spare), (high[1] - low[1]) / (height - spare), 1e-6)
    texel = 2.0 ** (math.ceil(math.log2(need) * SIZE_STEPS - 1e-9) / SIZE_STEPS)
    corner = [math.floor((0.5 * (low[a] + high[a]) / texel - 0.5 * side) / block + 0.5) * block * texel
              for a, side in ((0, width), (1, height))]
    # The depth's ends move with what is there: the stored depth and the compared one move together.
    pad = max(1e-3 * (far - near), 2.0 * texel)
    near, far = near - pad, far + pad
    rows = np.zeros((4, 4))
    rows[0, :3], rows[0, 3] = basis[0] / (texel * width), -corner[0] / (texel * width)
    rows[1, :3], rows[1, 3] = basis[1] / (texel * height), -corner[1] / (texel * height)
    rows[2, :3], rows[2, 3] = basis[2] / (far - near), -near / (far - near)
    rows[3, 3] = 1.0
    return LightFit(tuple(float(v) for v in rows.flatten(order="F")), float(texel), float(far - near), (width, height))


__all__ = ["GUARD_TEXELS", "LightFit", "box_corners", "fit_light", "floor_basis", "light_basis", "light_block"]
