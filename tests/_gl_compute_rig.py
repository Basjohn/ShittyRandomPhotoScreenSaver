"""The small rig for the product's compute texts: the dispatches the native core records, run on a hidden OpenGL
context.

It holds no owner of its own: a test gives it the texts, the values and the dispatch list the product hands the core,
and reads the storage back. ``ComputeRig.recipe`` runs a ``NativeFieldRecipe`` that samples no picture."""
from __future__ import annotations

import ctypes

import numpy as np

from tools.gl_reference.gl_resources import compile_compute_program, delete_program
from tools.labs.render_target import OffscreenRenderTarget


class ComputeRig:
    def __init__(self) -> None:
        from OpenGL import GL as gl

        self.gl = gl
        self.context = OffscreenRenderTarget(16, 16)
        self._programs: dict[str, int] = {}

    def program(self, source: str) -> int:
        if source not in self._programs:
            self._programs[source] = compile_compute_program(source, label="compute rig")
        return self._programs[source]

    def buffer(self, content: bytes | int) -> int:
        """A buffer holding ``content``, or that many bytes of nothing in particular; its maker deletes it."""
        gl, name = self.gl, (ctypes.c_uint * 1)()
        gl.glCreateBuffers(1, name)
        data = None if isinstance(content, int) else content
        gl.glNamedBufferStorage(int(name[0]), content if data is None else len(data), data, 0)
        return int(name[0])

    def read_buffer(self, buffer: int, count: int, dtype) -> np.ndarray:
        self.gl.glMemoryBarrier(self.gl.GL_BUFFER_UPDATE_BARRIER_BIT)
        out = np.zeros(count, dtype=dtype)
        if count:
            self.gl.glGetNamedBufferSubData(buffer, 0, out.nbytes, out)
        return out

    def dispatch(self, source: str, groups: tuple[int, int, int], block: int, uniforms=()) -> None:
        """One dispatch of ``source`` with its one uniform block read from the buffer ``block``; ``uniforms``: (setter,
        name, value) of a text's loose ones. Everything it writes is visible to what follows."""
        gl, program = self.gl, self.program(source)
        binding = (ctypes.c_int * 1)()
        gl.glGetActiveUniformBlockiv(program, 0, gl.GL_UNIFORM_BLOCK_BINDING, binding)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, int(binding[0]), block)
        gl.glUseProgram(program)
        for setter, name, value in uniforms:
            setter(gl.glGetUniformLocation(program, name), value)
        gl.glDispatchCompute(*groups)
        gl.glMemoryBarrier(gl.GL_ALL_BARRIER_BITS)

    def recipe(self, recipe, sources: dict[str, str]) -> dict[str, np.ndarray]:
        """Run ``recipe`` from its packs' ``sources`` (by file name): its one-channel float outputs by texture name."""
        gl = self.gl
        assert recipe.recipe["input"] is None, "the rig lends no picture"
        images: dict[str, tuple[int, tuple[int, int]]] = {}
        blocks = [self.buffer(block) for block in recipe.blocks]
        try:
            for image in recipe.recipe["images"]:
                assert image["format"] == "r32f", image
                name = (ctypes.c_uint * 1)()
                gl.glCreateTextures(gl.GL_TEXTURE_2D, 1, name)
                images[image["name"]] = (int(name[0]), tuple(image["size"]))
                gl.glTextureStorage2D(int(name[0]), 1, gl.GL_R32F, *image["size"])
            access = {"read": gl.GL_READ_ONLY, "write": gl.GL_WRITE_ONLY}
            for step in recipe.recipe["dispatches"]:
                source = sources[f"{recipe.packs[step['pack']]}.comp"]
                program = self.program(source)
                for member, bound in step["bindings"].items():
                    unit = (ctypes.c_int * 1)()
                    gl.glGetUniformiv(program, gl.glGetUniformLocation(program, member), unit)
                    gl.glBindImageTexture(int(unit[0]), images[bound["image"]][0], 0, gl.GL_FALSE, 0,
                                          access[bound["access"]], gl.GL_R32F)
                self.dispatch(source, tuple(step["groups"]), blocks[step["block"]])
            out = {}
            for output in recipe.recipe["outputs"]:
                texture, (width, height) = images[output["image"]]
                data = np.zeros((height, width), np.float32)
                gl.glGetTextureImage(texture, 0, gl.GL_RED, gl.GL_FLOAT, data.nbytes, data)
                out[output["texture"]] = data
            return out
        finally:
            for texture, _size in images.values():
                gl.glDeleteTextures([texture])
            if blocks:
                gl.glDeleteBuffers(len(blocks), blocks)

    def close(self) -> None:
        with self.context.current():
            for program in self._programs.values():
                delete_program(program)
        self.context.close()
