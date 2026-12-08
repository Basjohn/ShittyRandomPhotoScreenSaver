"""The scene probe's cube lookup GLSL library and its faces' rotation and projection (moved from
``rendering.quick.scene3d.probe`` 8 Dec, step 6): GL-free, so the native programs and Extruded Bubble's values never
load PyOpenGL (that module's ``SceneProbe`` imports them back)."""
from __future__ import annotations

SCENE3D_PROBE_GLSL = """
#ifndef SCENE3D_PROBE_GLSL
#define SCENE3D_PROBE_GLSL
vec3 sceneProbe(samplerCube probe, vec3 direction, float blur, float levels) {
    return textureLod(probe, direction, clamp(blur, 0.0, 1.0) * max(levels - 1.0, 0.0)).rgb;
}
#endif
"""


# (forward, up) per face in GL's cube-map order and convention.
_FACES = (
    ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
    ((-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
    ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    ((0.0, -1.0, 0.0), (0.0, 0.0, -1.0)),
    ((0.0, 0.0, 1.0), (0.0, -1.0, 0.0)),
    ((0.0, 0.0, -1.0), (0.0, -1.0, 0.0)),
)

def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]

def scene3d_probe_face_rotation(face: int) -> tuple[float, ...]:
    """The face's world-to-view rotation, row-major: rows right, up, -forward."""
    forward, up = _FACES[face]
    right = _cross(forward, up)
    back = tuple(-v for v in forward)
    return (*right, *up, *back)

def scene3d_probe_projection(near: float, far: float) -> tuple[float, ...]:
    """A 90-degree square perspective projection, column-major."""
    return (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, (far + near) / (near - far), -1.0,
            0.0, 0.0, 2.0 * far * near / (near - far), 0.0)


__all__ = ['SCENE3D_PROBE_GLSL', '_FACES', '_cross', 'scene3d_probe_face_rotation', 'scene3d_probe_projection']
