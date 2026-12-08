"""The scene's shadow geometry (moved from ``rendering.quick.scene3d.shadows`` 8 Dec, step 6): GL-free, so Extruded
Spectrum's native values and the edit envelope never load PyOpenGL (that module imports them back)."""
from __future__ import annotations

from collections.abc import Sequence
import math


def extruded_shadow_length(reach: str) -> float:
    """Two authored distances, never a new shadow-direction authority."""
    if reach == 'Nearby':
        return 0.045
    if reach == 'Distant':
        return 0.22
    raise ValueError(f'unsupported Extruded shadow reach {reach!r}')

def directional_shadow_vector(resolved_offset: Sequence[object], length: float) -> tuple[float, float]:
    """Return a world-space shadow vector using the canonical resolved direction only.

    The display owner has already projected ``widgets.shadows.direction`` into a signed card
    offset.  A Scene3D consumer keeps its own geometry magnitude, while this shared seam keeps
    the one global orientation authority: a cardinal direction has a zero perpendicular axis and
    a diagonal retains both signs.  It deliberately does not reuse the card offset's magnitude.
    """
    if len(resolved_offset) != 2:
        raise ValueError("resolved shadow offset needs two coordinates")
    magnitude = float(length)
    if not math.isfinite(magnitude) or magnitude < 0.0:
        raise ValueError("directional shadow length must be finite and non-negative")
    x, y = (float(value) for value in resolved_offset)
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("resolved shadow offset must be finite")
    return (
        math.copysign(magnitude, x) if abs(x) > 1e-9 else 0.0,
        math.copysign(magnitude, y) if abs(y) > 1e-9 else 0.0,
    )
