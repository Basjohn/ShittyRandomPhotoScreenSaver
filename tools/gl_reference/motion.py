"""Motion blur's passes (``rendering/quick/scene3d/motion.py``) drawn for the reference scene target."""
from __future__ import annotations

import ctypes

from OpenGL import GL as gl

from tools.gl_reference.compute import DispatchBlocks, bound_image, dispatch
from rendering.quick.scene3d.post import FULLSCREEN_VERTEX_SOURCE
from tools.gl_reference.uniforms import PassBlocks
from rendering.quick.scene3d.motion import (_GATHER_BLOCK, _GATHER_FRAGMENT, _TILE_MAX_BLOCK, _TILE_MAX_COMPUTE,
                                            motion_blur_tile)


class MotionBlur:
    def __init__(self, label: str) -> None:
        self.label = label
        self._key: tuple[int, int] | None = None
        # (texture, fbo, width, height): the tile max (a compute-written image, no framebuffer), blurred scene.
        self._passes: list[tuple[int, int, int, int]] = []
        self._blocks = DispatchBlocks(f"{label} motion blur")
        self._gather_blocks = PassBlocks(f"{label} motion gather")

    @property
    def has_resources(self) -> bool:
        return bool(self._passes) or self._blocks.has_resources or self._gather_blocks.has_resources

    def apply(self, scene_texture: int, velocity_texture: int, allocation: tuple[int, int], resources,
              vao: int) -> int:
        """Blur ``scene_texture`` along ``velocity_texture``; returns the blurred scene.

        Both cover the whole allocation (outside the drawn rect: black, no motion);
        so does the result. The caller has turned depth testing and writes off, and
        the host fence restores texture units 0-2 and the program, so none of that is
        repeated here (every GL call costs the render thread ~2 us). Image unit 1 is
        handed back by ``bound_image``; the tile size travels in the pass's dispatch block.
        """
        self.warm(allocation)
        width, height = allocation
        tile = motion_blur_tile(height)
        (tiles, _tiles_fbo, tile_w, tile_h), (blurred, blurred_fbo, _bw, _bh) = self._passes

        # The gather samples the tile image, so the dispatch owns a texture-fetch barrier.
        gl.glUseProgram(resources.compute_program("motion_tile_max", _TILE_MAX_COMPUTE))
        gl.glBindTextureUnit(0, velocity_texture)
        with self._blocks.bound(_TILE_MAX_BLOCK.pack({"uTile": tile})), \
                bound_image(1, tiles, gl.GL_WRITE_ONLY, gl.GL_RGBA16F):
            dispatch((tile_w, tile_h, 1), gl.GL_TEXTURE_FETCH_BARRIER_BIT)

        gl.glBindVertexArray(vao)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        program = resources.program("motion_gather", FULLSCREEN_VERTEX_SOURCE, _GATHER_FRAGMENT)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, blurred_fbo)
        gl.glViewport(0, 0, width, height)
        gl.glUseProgram(program)
        gl.glBindTexture(gl.GL_TEXTURE_2D, scene_texture)
        gl.glActiveTexture(gl.GL_TEXTURE1)
        gl.glBindTexture(gl.GL_TEXTURE_2D, velocity_texture)
        gl.glActiveTexture(gl.GL_TEXTURE2)
        gl.glBindTexture(gl.GL_TEXTURE_2D, tiles)
        with self._gather_blocks.bound(_GATHER_BLOCK.pack({"uTile": tile, "uSize": (width, height),
                                                           "uLongest": 2.0 * tile})):
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        return blurred

    def warm(self, allocation: tuple[int, int]) -> bool:
        """Allocate for ``allocation`` if not yet (ahead of a run, or at first use), one unit per call (the textures,
        the dispatch blocks, then the gather's pass blocks); True if all of it was."""
        if self._key == allocation:
            return self._blocks.warm() and self._gather_blocks.warm()
        self.release()
        self._allocate(*allocation)
        self._key = allocation
        return False

    def _allocate_texture(self, width: int, height: int, internal: int) -> int:
        """Register a pass texture before its named immutable allocation can fail."""
        texture_name = (ctypes.c_uint * 1)()
        gl.glCreateTextures(gl.GL_TEXTURE_2D, 1, texture_name)
        texture = int(texture_name[0])
        if not texture:
            raise RuntimeError(f"{self.label} motion blur texture allocation failed")
        self._passes.append((texture, 0, width, height))
        for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
            gl.glTextureParameteri(texture, parameter, gl.GL_NEAREST)
        gl.glTextureStorage2D(texture, 1, internal, width, height)
        return texture

    def _allocate(self, width: int, height: int) -> None:
        tile = motion_blur_tile(height)
        tile_w, tile_h = -(-width // tile), -(-height // tile)
        # The tile max is a compute-written image; only the blurred scene is drawn.
        self._allocate_texture(tile_w, tile_h, gl.GL_RGBA16F)   # .xy used (N1.7: QRhi has no RG16F)
        texture = self._allocate_texture(width, height, gl.GL_RGBA8)
        # The blurred scene is the bloom chain's source when both run: bilinear taps, an edge that clamps.
        for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
            gl.glTextureParameteri(texture, parameter, gl.GL_LINEAR)
        for wrap in (gl.GL_TEXTURE_WRAP_S, gl.GL_TEXTURE_WRAP_T):
            gl.glTextureParameteri(texture, wrap, gl.GL_CLAMP_TO_EDGE)
        framebuffer_name = (ctypes.c_uint * 1)()
        gl.glCreateFramebuffers(1, framebuffer_name)
        fbo = int(framebuffer_name[0])
        if not fbo:
            raise RuntimeError(f"{self.label} motion blur framebuffer allocation failed")
        self._passes[-1] = (texture, fbo, width, height)
        gl.glNamedFramebufferTexture(fbo, gl.GL_COLOR_ATTACHMENT0, texture, 0)
        if gl.glCheckNamedFramebufferStatus(fbo, gl.GL_FRAMEBUFFER) != gl.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"{self.label} motion blur pass incomplete at {width}x{height}")

    def release(self) -> None:
        errors: list[str] = []
        kept: list[tuple[int, int, int, int]] = []
        for texture, fbo, width, height in self._passes:
            try:
                if fbo:
                    gl.glDeleteFramebuffers(1, [fbo])
                    fbo = 0
                if texture:
                    gl.glDeleteTextures([texture])
                    texture = 0
            except Exception as exc:
                errors.append(str(exc))
            if texture or fbo:
                kept.append((texture, fbo, width, height))
        self._passes = kept
        self._key = None
        for blocks in (self._blocks, self._gather_blocks):
            try:
                blocks.release()
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError(f"{self.label} motion blur cleanup incomplete: {' | '.join(errors)}")


def set_motion_values(values: dict, frame, before: float, time_uniform: str = "uProgress") -> None:
    """A motion-writing variant's own inputs (``scene3d_motion_vertex`` / ``scene3d_motion_fragment``) into its pass
    block's ``values`` (``MeshResources.values``): the time input one shutter ago (``<time_uniform>Before``) and the
    viewport the motion is measured in."""
    values[f"{time_uniform}Before"] = float(before)
    values["uViewport"] = (float(frame.viewport[2]), float(frame.viewport[3]))
