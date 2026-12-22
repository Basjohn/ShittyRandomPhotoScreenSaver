"""The photograph-darkening planar shadow of the 3D transitions, MIN-blended."""
from __future__ import annotations

from OpenGL import GL as gl

from .passes import blend_scope


def draw_planar_shadows(frame, count: int) -> None:
    """Draw ``count`` pieces' shadows with the program already in use."""
    gl.glBindVertexArray(frame.quad_vao)
    with blend_scope(gl.GL_MIN):
        gl.glDrawArraysInstanced(gl.GL_TRIANGLE_STRIP, 0, 4, count)
