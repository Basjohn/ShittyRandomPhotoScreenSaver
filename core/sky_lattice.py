"""The whole cells of the sky's noise on the CPU, for whoever steps with them; the noise itself, for shaders and on the CPU, is
``rendering.gl_programs.scene3d_sky``."""
from __future__ import annotations

import numpy as np

MASK32 = 0xFFFFFFFF
#: What a cell's place along each axis is multiplied by for its key.
X, Y, Z = 0x8DA6B343, 0xD8163841, 0xCB1AB31F


def sky_lattice2(cx, cy, seed):
    """``skyLattice2`` of many whole cells and seeds at once (arrays), to the bit."""
    def mixed(x):
        for shift, times in ((16, 0x7FEB352D), (15, 0x846CA68B)):
            x = ((x ^ (x >> np.uint64(shift))) * np.uint64(times)) & np.uint64(MASK32)
        return x ^ (x >> np.uint64(16))

    whole = lambda v, times: (np.asarray(v, np.int64).astype(np.uint64) & np.uint64(MASK32)) * np.uint64(times) & np.uint64(MASK32)
    key = whole(cx, X) ^ whole(cy, Y)
    inner = mixed(whole(seed, 0x85EBCA6B))
    return mixed((key * np.uint64(0x9E3779B9) & np.uint64(MASK32)) ^ inner) / 4294967295.0


__all__ = ["MASK32", "X", "Y", "Z", "sky_lattice2"]
