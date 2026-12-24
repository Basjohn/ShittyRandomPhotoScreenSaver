"""Photo reflections: the size of a photograph's small mipmapped copy, and how a new wallpaper's reflection arrives.

Glossy pieces reflect the picture's colours through ``sceneEnvironment`` (blurred by roughness from the copy's mip
levels) at ``sceneReflectionUv`` (the reflected ray's direction, so a reflection moves with the piece's turn, not with
where it sits on screen). The native core makes the copy (``rendering.native.mode.EnvironmentStep``: box-filtered, its
levels by the shared kernel of ``rendering/gl_programs/mip_chain.py``).

A Visualizer reflects the wallpaper, which never switches in one frame (operator 2026-10-04): the reflection crossfades
from the old one over the transition that brings the new one, or ``BACKDROP_BLEND_S`` without one
(``rendering.native.extruded_spectrum_values.Reflection``).
"""
from __future__ import annotations

from rendering.gl_programs.scene3d import SCENE3D_ENVIRONMENT_SIZE

BACKDROP_BLEND_S = 2.0


def environment_size(pixel_size: tuple[int, int]) -> tuple[int, int]:
    """The copy's size: the photograph's aspect, ``SCENE3D_ENVIRONMENT_SIZE`` on the longer side."""
    width, height = max(1, int(pixel_size[0])), max(1, int(pixel_size[1]))
    scale = SCENE3D_ENVIRONMENT_SIZE / max(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))
