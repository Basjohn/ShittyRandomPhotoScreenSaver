"""Motion trails' ghosts and edges (``rendering/quick/scene3d/trails.py``) drawn over the reference scene target."""
from __future__ import annotations

import ctypes
from typing import Callable, Iterable, Mapping

from OpenGL import GL as gl

from rendering.gl_programs.portable import pack_block
from tools.gl_reference import gl_query
from tools.gl_reference.passes import blend_scope
from rendering.quick.scene3d.post import FULLSCREEN_VERTEX_SOURCE
from tools.gl_reference.uniforms import PassBlocks
from rendering.quick.scene3d.trails import TRAIL_STRENGTH, _EDGE_BLOCK, _EDGE_FRAGMENT, trail_line


def draw_ghosts(pass_blocks, block, values: dict, ghosts: Iterable[tuple[float, float]],
                at: Callable[[float], Mapping[str, object]], draw: Callable[[], None]) -> None:
    """One prepared ghost pass of a program whose values are one std140 pass block (N1.6): each ghost draws with its
    own copy of ``block`` packed from ``values`` (the pass's invariant values, set once), the members ``at(time)``
    gives to place it at its moment, and its ``uGhostFade``. One bound scope (``pass_blocks``: its owner holds a copy
    per ghost, ``SCENE3D_TRAIL_GHOSTS``); a draw already submitted keeps the copy it was given. No ghost: nothing is
    bound or drawn."""
    ghosts = tuple(ghosts)
    if not ghosts:
        return

    def place(time: float, fade: float) -> bytes:
        values.update(at(time))
        values["uGhostFade"] = fade
        return pack_block(block, values)

    with pass_blocks.bound(place(*ghosts[0])) as rebind:
        for index, (time, fade) in enumerate(ghosts):
            if index:
                rebind(place(time, fade))
            draw()


class MotionTrails:
    def __init__(self, label: str) -> None:
        self.label = label
        self._texture = 0
        self._fbo = 0
        self._size: tuple[int, int] | None = None
        self._blocks = PassBlocks(f"{label} trail edges")   # the edge pass's block

    @property
    def has_resources(self) -> bool:
        return bool(self._texture or self._fbo) or self._blocks.has_resources

    def draw(self, target, frame, resources, ghosts: Iterable[tuple[float, float]],
             draw_ghosts: Callable[[Iterable[tuple[float, float]]], None]) -> None:
        """Inside ``target.scope``, let an effect draw its ghosts, then lay their outlines over the scene.

        The callback owns one prepared ghost pass: invariant program, geometry, texture and frame uniforms bind
        once, while its loop changes only each ghost's time and fade.  A multi-program effect may group its
        ghosts by program; MAX blending makes that ordering pixel-equivalent.
        """
        self.warm(target)
        width, height = self._size
        scene = gl_query.get_int(gl.GL_DRAW_FRAMEBUFFER_BINDING)
        viewport = gl_query.get_ints(gl.GL_VIEWPORT, 4)
        clear = gl_query.get_floats(gl.GL_COLOR_CLEAR_VALUE, 4)
        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._fbo)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)
        gl.glClearColor(*clear)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        with blend_scope(gl.GL_MAX):
            draw_ghosts(ghosts)
        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, scene)
        gl.glViewport(0, 0, width, height)
        program = resources.program("trail_edges", FULLSCREEN_VERTEX_SOURCE, _EDGE_FRAGMENT)
        gl.glUseProgram(program)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self._texture)
        gl.glBindVertexArray(frame.quad_vao)
        with blend_scope(gl.GL_FUNC_ADD, gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA), \
                self._blocks.bound(_EDGE_BLOCK.pack({"uSize": (width, height), "uRadius": trail_line(height),
                                                     "uStrength": TRAIL_STRENGTH})):
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        gl.glViewport(*viewport)

    def warm(self, target) -> bool:
        """Allocate for ``target``'s allocation if not yet (ahead of a run, or at first use), one unit per call (the
        ghost buffer, then the edge pass's block); True if all of it was."""
        width, height, _samples = target.allocation
        if self._size == (width, height):
            return self._blocks.warm()
        self.release()
        self._allocate(width, height)
        return False

    def _allocate(self, width: int, height: int) -> None:
        texture_name, framebuffer_name = (ctypes.c_uint * 1)(), (ctypes.c_uint * 1)()
        gl.glCreateTextures(gl.GL_TEXTURE_2D, 1, texture_name)
        self._texture = int(texture_name[0])
        if not self._texture:
            raise RuntimeError(f"{self.label} motion trails texture allocation failed")
        for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
            gl.glTextureParameteri(self._texture, parameter, gl.GL_NEAREST)
        gl.glTextureStorage2D(self._texture, 1, gl.GL_R8, width, height)
        gl.glCreateFramebuffers(1, framebuffer_name)
        self._fbo = int(framebuffer_name[0])
        if not self._fbo:
            raise RuntimeError(f"{self.label} motion trails framebuffer allocation failed")
        gl.glNamedFramebufferTexture(self._fbo, gl.GL_COLOR_ATTACHMENT0, self._texture, 0)
        if gl.glCheckNamedFramebufferStatus(self._fbo, gl.GL_FRAMEBUFFER) != gl.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"{self.label} motion trails incomplete at {width}x{height}")
        self._size = (width, height)

    def release(self) -> None:
        errors: list[str] = []
        if self._fbo:
            try:
                gl.glDeleteFramebuffers(1, [self._fbo])
                self._fbo = 0
            except Exception as exc:
                errors.append(str(exc))
        if self._texture:
            try:
                gl.glDeleteTextures([self._texture])
                self._texture = 0
            except Exception as exc:
                errors.append(str(exc))
        self._size = None
        try:
            self._blocks.release()
        except Exception as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError(f"{self.label} motion trails cleanup incomplete: {' | '.join(errors)}")
