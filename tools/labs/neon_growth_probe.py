"""What the native core works out from Neon Lake's land, for the OpenGL probes that evaluate the basin's own surface
(``basinSurface``): the product's compute texts run as the core runs them, into the images the land reads. Growth's
settled sites (``neon_growth_sites``) and the smooth shoreline (``neon_shore``).
"""
from __future__ import annotations

from typing import Mapping

import numpy as np
from OpenGL import GL as gl

from rendering.gl_programs.neon_growth_sites import (
    NEON_GROWTH_BLOCK, growth_groups, growth_image_size, growth_sources)
from rendering.gl_programs.neon_lake_basin_program import NEON_DEFAULTS, NEON_HEIGHT_UNIT, NEON_OVERLAY_UNIT
from rendering.gl_programs.neon_shore import NEON_SHORE_BLOCK, NEON_SHORE_SIZE, shore_groups, shore_sources
from rendering.gl_programs.neon_terrain_reaction import GROWTH_BLOCK, GROWTH_PATCHES, GROWTH_SLOTS
from rendering.gl_programs.portable import pack_block
from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING
from tools.gl_reference.gl_resources import compile_compute_program, delete_program


class GrowthSettler:
    """Settles Growth's sites on a prepared heightfield in the current context and keeps their image."""

    def __init__(self, *, grown: bool = False) -> None:
        self._programs = [compile_compute_program(text, label=f"growth {name} probe")
                          for name, text in growth_sources(grown).items()]
        self._images = [int(name) for name in np.atleast_1d(gl.glGenTextures(2))]
        for image, size in zip(self._images, (GROWTH_BLOCK, growth_image_size())):
            gl.glBindTexture(gl.GL_TEXTURE_2D, image)
            gl.glTexStorage2D(gl.GL_TEXTURE_2D, 1, gl.GL_RGBA32F, *size)
            for name in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
                gl.glTexParameteri(gl.GL_TEXTURE_2D, name, gl.GL_NEAREST)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        self._block = int(gl.glGenBuffers(1))
        self._key: tuple | None = None

    def settle(self, terrain, values: Mapping[str, object], overlay=None) -> int:
        """The settled image for ``values`` (the basin's members by name) on ``terrain`` and its overlay
        (``HeightfieldTexture``, both prepared), worked out again only when a value the entries read changed."""
        data = pack_block(NEON_GROWTH_BLOCK, {**NEON_DEFAULTS, **values})
        sites = self._images[1]
        if self._key == (data, terrain, overlay):
            return sites
        gl.glBindBuffer(gl.GL_UNIFORM_BUFFER, self._block)
        gl.glBufferData(gl.GL_UNIFORM_BUFFER, len(data), data, gl.GL_STREAM_DRAW)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, SCENE3D_COMPUTE_BLOCK_BINDING, self._block)
        groups = ((-(-GROWTH_BLOCK[0] // 8), -(-GROWTH_BLOCK[1] // 8), 1), growth_groups())
        with terrain.bound(NEON_HEIGHT_UNIT), (overlay or terrain).bound(NEON_OVERLAY_UNIT):
            for program, access, count in zip(self._programs, ((gl.GL_WRITE_ONLY,), (gl.GL_READ_ONLY, gl.GL_WRITE_ONLY)),
                                              groups):
                gl.glUseProgram(program)
                for unit, mode in enumerate(access):
                    gl.glBindImageTexture(unit, self._images[unit], 0, gl.GL_FALSE, 0, mode, gl.GL_RGBA32F)
                gl.glDispatchCompute(*count)
                gl.glMemoryBarrier(gl.GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | gl.GL_TEXTURE_FETCH_BARRIER_BIT
                                   | gl.GL_TEXTURE_UPDATE_BARRIER_BIT)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, SCENE3D_COMPUTE_BLOCK_BINDING, 0)
        gl.glUseProgram(0)
        self._key = (data, terrain, overlay)
        return sites

    def sites(self) -> np.ndarray:
        """The sites the land is given, ``[slot, row, column]`` of patches: each one's place in cells from the block's
        corner (2), its radius (0: no site in this slot), its kind. As the shaders read it: nothing after a patch's first
        empty slot (an earlier settling's longer list may still lie there)."""
        gl.glBindTexture(gl.GL_TEXTURE_2D, self._images[1])
        raw = gl.glGetTexImage(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA, gl.GL_FLOAT)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        slots = np.frombuffer(bytes(raw), np.float32).reshape(
            GROWTH_SLOTS, GROWTH_BLOCK[1] * GROWTH_PATCHES, GROWTH_BLOCK[0] * GROWTH_PATCHES, 4).copy()
        slots[np.cumsum(slots[..., 2] <= 0.0, axis=0) > 0] = 0.0
        return slots

    def close(self) -> None:
        for program in self._programs:
            delete_program(program)
        gl.glDeleteTextures(self._images)
        gl.glDeleteBuffers(1, [self._block])


class ShoreTracer:
    """Works out the smooth shoreline of a prepared heightfield in the current context and keeps its image."""

    def __init__(self, *, grown: bool = False) -> None:
        self._programs = [compile_compute_program(text, label=f"shore {name} probe")
                          for name, text in shore_sources(grown).items()]
        self._images = [int(name) for name in np.atleast_1d(gl.glGenTextures(3))]       # level, edge, shore
        for image in self._images:
            gl.glBindTexture(gl.GL_TEXTURE_2D, image)
            gl.glTexStorage2D(gl.GL_TEXTURE_2D, 1, gl.GL_R32F, NEON_SHORE_SIZE, NEON_SHORE_SIZE)
            for name in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
                gl.glTexParameteri(gl.GL_TEXTURE_2D, name, gl.GL_LINEAR)
            for name in (gl.GL_TEXTURE_WRAP_S, gl.GL_TEXTURE_WRAP_T):
                gl.glTexParameteri(gl.GL_TEXTURE_2D, name, gl.GL_CLAMP_TO_EDGE)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        self._block = int(gl.glGenBuffers(1))
        self._key: tuple | None = None

    def trace(self, terrain, values: Mapping[str, object], overlay=None) -> int:
        """The shoreline's image for ``terrain`` (``HeightfieldTexture``, prepared, as its overlay) placed by ``values``
        (the basin's members by name), worked out again only when one of them changed."""
        data = pack_block(NEON_SHORE_BLOCK, {**NEON_DEFAULTS, **values})
        if self._key == (data, terrain, overlay):
            return self._images[2]
        gl.glBindBuffer(gl.GL_UNIFORM_BUFFER, self._block)
        gl.glBufferData(gl.GL_UNIFORM_BUFFER, len(data), data, gl.GL_STREAM_DRAW)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, SCENE3D_COMPUTE_BLOCK_BINDING, self._block)
        with terrain.bound(NEON_HEIGHT_UNIT), (overlay or terrain).bound(NEON_OVERLAY_UNIT):
            for program, images in zip(self._programs, (self._images[:1], self._images[:2], self._images[1:])):
                gl.glUseProgram(program)
                for unit, image in enumerate(images):
                    mode = gl.GL_WRITE_ONLY if image is images[-1] else gl.GL_READ_ONLY
                    gl.glBindImageTexture(unit, image, 0, gl.GL_FALSE, 0, mode, gl.GL_R32F)
                gl.glDispatchCompute(*shore_groups())
                gl.glMemoryBarrier(gl.GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | gl.GL_TEXTURE_FETCH_BARRIER_BIT
                                   | gl.GL_TEXTURE_UPDATE_BARRIER_BIT)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, SCENE3D_COMPUTE_BLOCK_BINDING, 0)
        gl.glUseProgram(0)
        self._key = (data, terrain, overlay)
        return self._images[2]

    def shore(self) -> np.ndarray:
        """The image's cells from the shoreline, ``[row, column]``, above 0 over water."""
        gl.glBindTexture(gl.GL_TEXTURE_2D, self._images[2])
        raw = gl.glGetTexImage(gl.GL_TEXTURE_2D, 0, gl.GL_RED, gl.GL_FLOAT)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        return np.frombuffer(bytes(raw), np.float32).reshape(NEON_SHORE_SIZE, NEON_SHORE_SIZE).copy()

    def close(self) -> None:
        for program in self._programs:
            delete_program(program)
        gl.glDeleteTextures(self._images)
        gl.glDeleteBuffers(1, [self._block])


__all__ = ["GrowthSettler", "ShoreTracer"]
