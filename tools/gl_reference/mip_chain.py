"""The shared box kernel's mip chain (``rendering/gl_programs/mip_chain.py``) dispatched on an OpenGL context."""
from __future__ import annotations

from OpenGL import GL as gl

from rendering.gl_programs.mip_chain import MIP_BOX_GROUP


def dispatch_mip_chain(program: int, texture: int, size: tuple[int, int], levels: int, fmt: str = "rgba16f") -> None:
    """Every level of ``texture`` (``fmt``: RGBA16F or RGBA8, ``levels`` levels, level 0 of ``size``) from the one above
    it, with the compiled ``MIP_BOX_TEXTS[fmt]`` ``program`` (the caller's current GL context; an image barrier after
    each level)."""
    internal = {"rgba16f": gl.GL_RGBA16F, "rgba8": gl.GL_RGBA8}[fmt]
    gl.glUseProgram(program)
    for level in range(1, levels):
        width, height = max(1, size[0] >> level), max(1, size[1] >> level)
        gl.glBindImageTexture(0, texture, level - 1, gl.GL_FALSE, 0, gl.GL_READ_ONLY, internal)
        gl.glBindImageTexture(1, texture, level, gl.GL_FALSE, 0, gl.GL_WRITE_ONLY, internal)
        gl.glDispatchCompute((width + MIP_BOX_GROUP - 1) // MIP_BOX_GROUP, (height + MIP_BOX_GROUP - 1) // MIP_BOX_GROUP,
                             1)
        gl.glMemoryBarrier(gl.GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | gl.GL_TEXTURE_FETCH_BARRIER_BIT)
    gl.glUseProgram(0)
