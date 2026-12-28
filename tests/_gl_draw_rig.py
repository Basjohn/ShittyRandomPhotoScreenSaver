"""The small rig for the product's drawing texts: one shader text drawn on a hidden OpenGL context, read back.

It is no renderer: no scene, no order of passes, nothing kept for a next frame. A test names the program, its mesh and
its values. ``ribbon`` draws one ribbon packet with the values the product hands the native core
(``RibbonValues``)."""
from __future__ import annotations

import ctypes
from contextlib import contextmanager

import numpy as np
from OpenGL import GL as gl

from core.ribbon_style import RibbonMaterial
from rendering.gl_programs import ribbon as texts
from rendering.gl_programs.portable import pack_block, portable_program
from rendering.gl_programs.scene3d import SCENE3D_PASS_BLOCK_BINDING
from rendering.quick.scene3d.ribbon_values import _FRAGMENTS, STRAY_SEGMENTS, RibbonValues, _sweep_axis
from tools.gl_reference.gl_resources import compile_compute_program, compile_program, delete_program

#: One free strand as its text is written: the product draws it only in cohorts, whose text is made from this one.
_STRAY_VERTEX, (_STRAY_FRAGMENT,), _STRAY_BLOCK = portable_program(
    texts.FREE_STRAND["vertex"], (texts.FREE_STRAND["fragment"],), block="RibbonStrayDraw", samplers=texts._SAMPLERS)


class DrawRig:
    """Programs, meshes and buffers by name, for one context; ``release`` in that context."""

    def __init__(self) -> None:
        self.values = RibbonValues()
        self._programs: dict[str, int] = {}
        self._meshes: dict[str, tuple[int, int, int]] = {}
        self._buffers: dict[tuple[int, int], int] = {}

    def program(self, name: str, vertex: str, fragment: str) -> int:
        """The program of that name; the first texts given for a name are the ones it draws with."""
        if name not in self._programs:
            self._programs[name] = compile_program(vertex, fragment, label=name)
        return self._programs[name]

    def compute_program(self, name: str, source: str) -> int:
        if name not in self._programs:
            self._programs[name] = compile_compute_program(source, label=name)
        return self._programs[name]

    def mesh(self, name: str, vertices, sizes: tuple[int, ...]) -> tuple[int, int]:
        """(vertex array, vertex count) of interleaved floats, one attribute a size."""
        if name not in self._meshes:
            data = bytes(vertices) if isinstance(vertices, (bytes, bytearray)) else np.asarray(vertices, np.float32).tobytes()
            vao, vbo = int(gl.glGenVertexArrays(1)), int(gl.glGenBuffers(1))
            gl.glBindVertexArray(vao)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, vbo)
            gl.glBufferData(gl.GL_ARRAY_BUFFER, len(data), data, gl.GL_STATIC_DRAW)
            for location, size in enumerate(sizes):
                gl.glVertexAttribPointer(location, size, gl.GL_FLOAT, gl.GL_FALSE, 4*sum(sizes),
                                         ctypes.c_void_p(4*sum(sizes[:location])))
                gl.glEnableVertexAttribArray(location)
            gl.glBindVertexArray(0)
            self._meshes[name] = (vao, vbo, len(data)//(4*sum(sizes)))
        vao, _vbo, count = self._meshes[name]
        return vao, count

    def _bind(self, target: int, binding: int, data: bytes) -> None:
        key = (int(target), binding)
        if key not in self._buffers:
            self._buffers[key] = int(gl.glGenBuffers(1))
        gl.glBindBuffer(target, self._buffers[key])
        gl.glBufferData(target, len(data), data, gl.GL_STREAM_DRAW)
        gl.glBindBuffer(target, 0)
        gl.glBindBufferBase(target, binding, self._buffers[key])

    def block(self, data: bytes) -> None:
        """The next draws' pass block."""
        self._bind(gl.GL_UNIFORM_BUFFER, SCENE3D_PASS_BLOCK_BINDING, data)

    def storage(self, binding: int, data: bytes) -> None:
        self._bind(gl.GL_SHADER_STORAGE_BUFFER, binding, data)

    def ribbon(self, packet, mvp, *, shading: str = "diagnostic", viewport=None, material=None, sweep_axis=None,
               continuation=None, now=None, strays=None, strand_births=None, strand_origin=0., **values) -> None:
        """One draw of ``packet`` on what is bound: ``shading`` diagnostic, body or light, or strays (free strands)."""
        if viewport is None:
            viewport = tuple(float(v) for v in np.ravel(gl.glGetIntegerv(gl.GL_VIEWPORT))[2:4])
        material = material or RibbonMaterial()
        if shading == "strays":
            cohorts = strand_births is not None
            found = self.values.strays(packet, mvp, strays, now, None, (0., 0., 0.), None, material, _sweep_axis(sweep_axis),
                                       None, strand_births, strand_origin, continuation, None, viewport)
            if found is None:
                return
            drawn, _first, knots = found
            block, vertices = (texts.RIBBON_COHORT_STRAY_BLOCK if cohorts else _STRAY_BLOCK,
                               knots*strays.per_knot*STRAY_SEGMENTS*6)
            program = (self.program("cohort strays", texts.RIBBON_COHORT_STRAY_VERTEX, texts.RIBBON_COHORT_STRAY_FRAGMENT)
                       if cohorts else self.program("strays", _STRAY_VERTEX, _STRAY_FRAGMENT))
            if cohorts:
                self.storage(1, strand_births)
        else:
            found = self.values.ribbon(packet, mvp, shading=shading, viewport=viewport, material=material,
                                       sweep_axis=sweep_axis, continuation=continuation, **values)
            if found is None:
                return
            (drawn, vertices), block = found, texts.RIBBON_BLOCK
            program = (self.program(shading + " continued", texts.RIBBON_CONTINUOUS_VERTEX, _FRAGMENTS[shading])
                       if continuation is not None else self.program(shading, texts.RIBBON_VERTEX, _FRAGMENTS[shading]))
        self.storage(0, packet.payload)
        self.block(pack_block(block, drawn))
        gl.glUseProgram(program)
        gl.glBindVertexArray(self.mesh("nothing", (0., 0.), (2,))[0])
        gl.glDrawArraysInstanced(gl.GL_TRIANGLES, 0, vertices, packet.instances)

    @contextmanager
    def floating(self, width: int, height: int, samples: int = 1):
        """A cleared half-float target instead of the bound one; yields a call that reads its (resolved) picture."""
        before = int(gl.glGetIntegerv(gl.GL_DRAW_FRAMEBUFFER_BINDING))
        frames, textures = [int(n) for n in gl.glGenFramebuffers(2)], [int(n) for n in gl.glGenTextures(2)]
        for frame, texture, count in zip(frames, textures, (samples, 1)):
            kind = gl.GL_TEXTURE_2D_MULTISAMPLE if count > 1 else gl.GL_TEXTURE_2D
            gl.glBindTexture(kind, texture)
            if count > 1:
                gl.glTexStorage2DMultisample(kind, count, gl.GL_RGBA16F, width, height, gl.GL_TRUE)
            else:
                gl.glTexStorage2D(kind, 1, gl.GL_RGBA16F, width, height)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, frame)
            gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, kind, texture, 0)
            gl.glBindTexture(kind, 0)

        def read() -> np.ndarray:
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, frames[0])
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, frames[1])
            gl.glBlitFramebuffer(0, 0, width, height, 0, 0, width, height, gl.GL_COLOR_BUFFER_BIT, gl.GL_NEAREST)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, frames[1])
            raw = gl.glReadPixels(0, 0, width, height, gl.GL_RGBA, gl.GL_FLOAT)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, frames[0])
            return np.frombuffer(bytes(raw), np.float32).reshape(height, width, 4).astype(float)

        try:
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, frames[0])
            gl.glViewport(0, 0, width, height)
            gl.glClearColor(0., 0., 0., 0.)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT)
            yield read
        finally:
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, before)
            gl.glDeleteFramebuffers(2, frames)
            gl.glDeleteTextures(textures)

    def release(self) -> None:
        for program in self._programs.values():
            delete_program(program)
        for vao, vbo, _count in self._meshes.values():
            gl.glDeleteVertexArrays(1, [vao])
            gl.glDeleteBuffers(1, [vbo])
        if self._buffers:
            gl.glDeleteBuffers(len(self._buffers), list(self._buffers.values()))
        self._programs, self._meshes, self._buffers = {}, {}, {}
