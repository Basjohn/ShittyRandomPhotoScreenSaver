"""Small OpenGL resource helpers: every program of the reference stage and of the shader tests is linked here.

A program that declares the conventions block (``rendering.gl_programs.conventions``; an active block after link)
holds that context's one conventions buffer, bound at its reserved point; every program linked here is deleted with
``delete_program``, which hands a hold back (the last one deletes the buffer).
"""
from __future__ import annotations

import ctypes
import threading

from OpenGL import GL as gl
from OpenGL.raw.GL.VERSION import GL_4_4 as _gl44

from core.logging.logger import get_logger
from rendering.gl_programs.conventions import (CONVENTIONS_BLOCK_NAME, SCENE3D_CONVENTIONS_BLOCK_BINDING,
                                               conventions_block)

logger = get_logger(__name__)


def _info_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def compile_program(vertex_source: str, fragment_source: str, *, label: str,
                    geometry_source: str | None = None) -> int:
    """Compile and link one program in the caller's current GL context (optionally with a geometry stage)."""

    stages = [(gl.GL_VERTEX_SHADER, vertex_source, "vertex")]
    if geometry_source is not None:
        stages.append((gl.GL_GEOMETRY_SHADER, geometry_source, "geometry"))
    stages.append((gl.GL_FRAGMENT_SHADER, fragment_source, "fragment"))
    return _link(tuple(stages), label)


def compile_compute_program(source: str, *, label: str) -> int:
    """Compile and link one compute program in the caller's current GL context."""

    return _link(((gl.GL_COMPUTE_SHADER, source, "compute"),), label)


def _link(stages, label: str) -> int:
    program = _link_program(stages, label)
    # The text only says a source may declare the block: the mapping-only include carries the name inside a false
    # ``#if``. The linked program says whether it declares it (a std140 block declared is an active block).
    if any(CONVENTIONS_BLOCK_NAME in source for _shader_type, source, _stage in stages) and _declares_conventions(program):
        _acquire_conventions(program)
    return program


def _declares_conventions(program: int) -> bool:
    index = int(gl.glGetUniformBlockIndex(program, CONVENTIONS_BLOCK_NAME.encode("ascii"))) & 0xFFFFFFFF
    return index != 0xFFFFFFFF            # GL_INVALID_INDEX: no active block of that name


def delete_program(program: int) -> None:
    """Delete a program linked here (in its own current context), releasing its hold on the conventions block. Every
    owner of a program linked through ``compile_program``/``compile_compute_program`` deletes it here, never with a raw
    ``glDeleteProgram``: whether a program holds is decided at link, by the driver."""

    gl.glDeleteProgram(program)
    _release_conventions(program)


# The conventions block (``rendering.gl_programs.conventions``): one buffer per context, created and bound at its
# reserved point when the first program declaring the block links there, deleted with the last such program. Its
# values never change for a context, so nothing is written or bound per frame.
#
# A context is identified by its native QOpenGLContext pointer, never by ``id()`` of the Python wrapper: for a context
# Qt created in C++ (Qt Quick's render-thread context) PySide makes a new wrapper per ``currentContext()`` call
# whenever Python holds none, so ``id()`` changed between two calls in one context and was reused across contexts
# (R-198: one buffer per link, none released, another context left unbound at the block's binding). The native pointer
# lives exactly as long as the context and is never kept alive by the registry (holding the wrapper would extend the
# life of a context Python owns). Its ``aboutToBeDestroyed`` is connected once per context (the connection is Qt's and
# outlives any wrapper) and forgets the context's entry, so a pointer reused by a later context starts clean. Buffer
# and programs belong to the share group, which outlives the context when others share it; they are not deleted then.
_conventions_lock = threading.Lock()
_conventions: dict[int, list] = {}              # native context -> [buffer, holding programs, native share group]
_convention_programs: set[tuple[int, int]] = set()   # (native context, program)
_watched_contexts: set[int] = set()             # native contexts whose aboutToBeDestroyed is connected


def _native(qobject) -> int:
    import shiboken6

    return int(shiboken6.getCppPointer(qobject)[0])


def _current_context():
    from PySide6.QtGui import QOpenGLContext

    return QOpenGLContext.currentContext()


def _forget_context(key: int) -> None:
    with _conventions_lock:
        _conventions.pop(key, None)
        _watched_contexts.discard(key)
        for entry in [entry for entry in _convention_programs if entry[0] == key]:
            _convention_programs.discard(entry)


def _acquire_conventions(program: int) -> None:
    context = _current_context()
    if context is None:
        raise RuntimeError("the conventions block needs the program's current context")
    key = _native(context)
    with _conventions_lock:
        if (key, program) in _convention_programs:
            return
        entry = _conventions.get(key)
        if entry is None:
            data = conventions_block()
            name = (ctypes.c_uint * 1)()
            gl.glCreateBuffers(1, name)
            buffer = int(name[0])
            gl.glNamedBufferStorage(buffer, len(data), data, 0)
            # Multi-bind sets the indexed point only, never the generic uniform-buffer binding Qt Quick may hold.
            _gl44.glBindBuffersBase(gl.GL_UNIFORM_BUFFER, SCENE3D_CONVENTIONS_BLOCK_BINDING, 1, name)
            entry = _conventions[key] = [buffer, 0, _native(context.shareGroup())]
            if key not in _watched_contexts:
                _watched_contexts.add(key)
                context.aboutToBeDestroyed.connect(lambda key=key: _forget_context(key))
        entry[1] += 1
        _convention_programs.add((key, program))


def _release_conventions(program: int) -> None:
    context = _current_context()
    key = None if context is None else _native(context)
    with _conventions_lock:
        if (key, program) not in _convention_programs:
            group = None if context is None else _native(context.shareGroup())
            if any(held == program and _conventions[other][2] == group for other, held in _convention_programs):
                # Deleted in another context of the share group than the one that holds it: the hold stays rather
                # than unbinding the block in a context that may still draw with it.
                logger.error("[GL_CONVENTIONS] program %d deleted outside the context that holds its conventions "
                             "buffer; the hold is kept", program)
            return
        _convention_programs.discard((key, program))
        entry = _conventions[key]
        entry[1] -= 1
        if entry[1] > 0:
            return
        del _conventions[key]
        buffer = entry[0]
    gl.glDeleteBuffers(1, [buffer])


def _link_program(stages, label: str) -> int:
    shaders: list[int] = []
    program = 0
    try:
        for shader_type, source, stage in stages:
            shader = int(gl.glCreateShader(shader_type))
            if not shader:
                raise RuntimeError(f"{label} {stage} shader creation failed")
            shaders.append(shader)
            gl.glShaderSource(shader, source)
            gl.glCompileShader(shader)
            if not gl.glGetShaderiv(shader, gl.GL_COMPILE_STATUS):
                info = _info_text(gl.glGetShaderInfoLog(shader))
                raise RuntimeError(f"{label} {stage} shader compile failed: {info}")

        program = int(gl.glCreateProgram())
        if not program:
            raise RuntimeError(f"{label} program creation failed")
        for shader in shaders:
            gl.glAttachShader(program, shader)
        gl.glLinkProgram(program)
        if not gl.glGetProgramiv(program, gl.GL_LINK_STATUS):
            info = _info_text(gl.glGetProgramInfoLog(program))
            raise RuntimeError(f"{label} program link failed: {info}")
        linked_program = program
        program = 0
        return linked_program
    finally:
        if program:
            gl.glDeleteProgram(program)
        for shader in shaders:
            gl.glDeleteShader(shader)
