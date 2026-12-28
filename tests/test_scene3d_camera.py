"""The shared camera: at rest the photograph fills the view exactly; when it moves,
the overscan zoom keeps every frame edge covered (R-63: black = 0). GL cases draw offscreen; no window is shown.
"""
from __future__ import annotations

import random


from rendering.gl_programs import scene3d as lib


def _covered(distance, offset, tilt, aspect, zoom) -> bool:
    a, b = (distance, zoom, *offset), (*tilt, 0.0, 0.0)
    half = aspect / 2
    quad = [lib.scene3d_camera_uv((x, y, 0.0), aspect, a, b) for x, y in ((-half, .5), (half, .5), (half, -.5), (-half, -.5))]
    return all(lib._inside_convex(corner, quad) for corner in ((0, 0), (1, 0), (1, 1), (0, 1)))


def test_overscan_is_the_least_zoom_that_covers_the_view():
    rng = random.Random(3)
    assert lib.scene3d_camera_overscan(3.4, (0.0, 0.0), (0.0, 0.0), 16 / 9) == 1.0
    for _ in range(300):
        aspect = rng.choice((16 / 9, 4 / 3, 9 / 16, 21 / 9))
        offset = (rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04))
        tilt = (rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08))
        distance = rng.uniform(2.5, 4.0)
        zoom = lib.scene3d_camera_overscan(distance, offset, tilt, aspect)
        assert zoom >= 1.0 and _covered(distance, offset, tilt, aspect, zoom)
        if zoom > 1.01:
            assert not _covered(distance, offset, tilt, aspect, 1.0 + (zoom - 1.0) * 0.9)
