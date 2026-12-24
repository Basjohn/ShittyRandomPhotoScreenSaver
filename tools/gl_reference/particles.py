"""The additive particle draw of the reference scenes: one instanced quad a particle."""
from __future__ import annotations

from OpenGL import GL as gl

from tools.gl_reference.passes import blend_scope


def draw_particles(frame, count: int) -> None:
    """Draw ``count`` particles with the program already in use."""
    gl.glDepthMask(gl.GL_FALSE)
    gl.glBindVertexArray(frame.quad_vao)
    with blend_scope(gl.GL_FUNC_ADD, accumulate_alpha=True):
        gl.glDrawArraysInstanced(gl.GL_TRIANGLE_STRIP, 0, 4, count)
