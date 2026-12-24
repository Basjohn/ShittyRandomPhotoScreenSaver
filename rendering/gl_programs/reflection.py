"""Planar floor reflection: the mirror maths and the receiver's declarations (S3D-5). Pure; no GL state.

A flat reflector at height ``h`` is rendered by drawing the scene through the camera mirrored in the plane
(``mirror_view``) into ``rendering.quick.scene3d.reflection.PlanarReflection``. For a flat mirror the reflected image
then lines up with the receiver pixel for pixel from any pose, so the receiver
samples it at its own screen position. Preconditions: everything drawn into the
reflection lies above the plane (no clip plane is applied), and the receiver itself is not drawn into it.
"""
import numpy as np

from rendering.gl_programs.anisotropic import ANISOTROPIC_GLSL


def mirror_matrix(plane_y: float) -> np.ndarray:
    """World -> mirrored world across the horizontal plane y = plane_y (4x4, row-major numpy)."""
    mirror = np.diag((1., -1., 1., 1.))
    mirror[1, 3] = 2.*float(plane_y)
    return mirror


def mirror_view(view: np.ndarray, plane_y: float) -> np.ndarray:
    """The view of the mirrored camera: draw the unmirrored scene with this view to get its reflection.
    Triangle winding flips; reflection passes must not cull faces by winding."""
    return np.asarray(view, float) @ mirror_matrix(plane_y)


# The receiver's declarations. The reflection target covers the same view at its own resolution; roughness makes the
# footprint long toward the viewer, as on a wet rough floor. Contact hardening (optional): emitters that write
# luminance-weighted world height into the reflection's alpha (the ribbon light and spark passes do) reflect crisply near
# the plane and spread with height. The footprint's anisotropy is the shader's own taps
# (``rendering.gl_programs.anisotropic``, N5.4: the reflection target carries no hardware anisotropy, as the native
# core's sampler has none), included here once for every receiver. The sampling is the receiver's: Waveform's floor reads
# the target with its own column taps.
PLANAR_REFLECTION_UNIFORMS = ANISOTROPIC_GLSL + """
uniform sampler2D uReflection;
uniform vec4 uReflectionLook;   // streak half-length (uv), min/max optical mip, Gaussian sigma (receiver pixels)
uniform vec4 uReflectionContact; // plane height (world), spread (uv per world unit of height; 0 off), along/across, probe mip
"""
