"""Sheets that turn: two-sided shading and the twist for paper-like surfaces on the bendable grid
(``scene3d_grid_vertex_source``), used by Membrane Turnover. Import-safe: GLSL text and a CPU
mirror, no GL.

* ``SHEET_SIDES_GLSL``: which side of a two-sided sheet faces the viewer, the back's mirrored
  print, and a flat face's normal from screen-space derivatives (fragment shaders only);
* ``SHEET_TWIST_GLSL`` / ``sheet_twist``: a ribbon twist (Membrane Turnover first): each
  cross-section of the sheet across an axis turns about that axis by its own angle, the axis
  rising by the sheet's half-width times ``sin(angle)`` so the turning sheet stays in front of the
  picture plane and lands back on it, back up, at ``angle = pi``. Each cross-section turns
  rigidly (its width is kept); varying the angle along the axis stretches the sheet between
  them, as a membrane would.
"""

from __future__ import annotations

import math

SHEET_SIDES_GLSL = """
// True where the viewer sees the sheet's back (its geometric normal faces away).
bool sheetShowsBack(vec3 normal, vec3 world) {
    return dot(normal, normalize(vec3(0.0, 0.0, SCENE_CAMERA) - world)) < 0.0;
}
// The back's print: mirrored across the axis the sheet turned over (mirror (1, 0) for a
// horizontal fold axis, (0, 1) for a vertical one), so laid flat it reads the right way round.
vec2 sheetBackUv(vec2 uv, vec2 mirror) {
    return mix(uv, 1.0 - uv, mirror);
}
// A flat pleat face's normal, facing the viewer: from screen-space derivatives, so every
// face shades as one plane however coarse the grid.
vec3 sheetFaceNormal(vec3 world) {
    vec3 n = normalize(cross(dFdx(world), dFdy(world)));
    return dot(n, vec3(0.0, 0.0, SCENE_CAMERA) - world) < 0.0 ? -n : n;
}
"""


SHEET_TWIST_GLSL = """
// Turn the plane point p (z = 0) about the axis through pivot along unit axis by angle, the axis
// rising by halfWidth * sin(angle): every point stays at or in front of the plane.
vec3 sheetTwist(vec2 p, vec2 axis, vec2 pivot, float angle, float halfWidth) {
    vec2 across = vec2(-axis.y, axis.x);
    vec2 rel = p - pivot;
    float along = dot(rel, axis), off = dot(rel, across);
    float c = cos(angle), s = sin(angle);
    return vec3(pivot + axis * along + across * (off * c), (off + halfWidth) * s);
}
"""


def sheet_twist(p: tuple[float, float], axis: tuple[float, float], pivot: tuple[float, float], angle: float,
                half_width: float) -> tuple[float, float, float]:
    """CPU mirror of ``sheetTwist``."""
    across = (-axis[1], axis[0])
    rel = (p[0] - pivot[0], p[1] - pivot[1])
    along = rel[0] * axis[0] + rel[1] * axis[1]
    off = rel[0] * across[0] + rel[1] * across[1]
    c, s = math.cos(angle), math.sin(angle)
    return (pivot[0] + axis[0] * along + across[0] * off * c, pivot[1] + axis[1] * along + across[1] * off * c,
            (off + half_width) * s)
