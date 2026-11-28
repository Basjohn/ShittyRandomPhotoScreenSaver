"""Blend scopes for 3D scene passes (MIN-blended shadows, additive light)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from rendering.lazy_gl import gl_module

gl = gl_module("OpenGL.GL", __name__, "gl")


@contextmanager
def blend_scope(equation: int, source: int | None = None, destination: int | None = None,
                *, accumulate_alpha: bool = False) -> Iterator[None]:
    """Blend one pass (``source`` and ``destination`` default to ONE, ONE). Alpha is left untouched unless
    ``accumulate_alpha`` adds the pass's alpha (emissive light for the bloom). The consumer's fence restores the rest."""
    source = gl.GL_ONE if source is None else source
    destination = gl.GL_ONE if destination is None else destination
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendEquationSeparate(equation, gl.GL_FUNC_ADD)
    gl.glBlendFuncSeparate(source, destination, gl.GL_ONE if accumulate_alpha else gl.GL_ZERO, gl.GL_ONE)
    try:
        yield
    finally:
        gl.glBlendEquationSeparate(gl.GL_FUNC_ADD, gl.GL_FUNC_ADD)
        gl.glBlendFuncSeparate(gl.GL_ONE, gl.GL_ZERO, gl.GL_ONE, gl.GL_ZERO)
        gl.glDisable(gl.GL_BLEND)
