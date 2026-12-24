"""The compacted population (``rendering/quick/scene3d/population.py``) run on an OpenGL context."""
from __future__ import annotations

import ctypes
from contextlib import contextmanager
from functools import lru_cache
from typing import Callable, Iterator

from OpenGL import GL as gl

from tools.gl_reference import gl_query
from tools.gl_reference.compute import DispatchBlocks, dispatch
from rendering.quick.scene3d.population import (POPULATION_GROUP, POPULATION_SCAN_SOURCE, _COMMAND, _COUNTS,
                                                _DISPATCH_BLOCK, _IDS, _OFFSETS, _STATES, population_count_source,
                                                population_scatter_source)


@lru_cache(maxsize=16)
def population_programs(key: str, hooks: str) -> tuple[tuple[str, str], ...]:
    """(key, compute source) of the three programs a population with these hooks uses (for warm-up)."""
    return ((f"{key}_count", population_count_source(hooks)),
            ("population_scan", POPULATION_SCAN_SOURCE),
            (f"{key}_scatter", population_scatter_source(hooks)))


class CompactedPopulation:
    def __init__(self, label: str) -> None:
        self.label = label
        self._names: dict[int, int] = {}      # binding -> buffer
        self._capacity = 0
        self._groups = 0
        self._population = 0
        self._blocks = DispatchBlocks(f"{label} population")

    @property
    def has_resources(self) -> bool:
        return bool(self._names) or self._blocks.has_resources

    @property
    def capacity(self) -> int:
        return self._capacity

    def warm(self, capacity: int) -> bool:
        """Allocate for ``capacity`` members if not yet (ahead of a run, or at first use); True if it was."""
        if capacity < 1:
            raise ValueError(f"{self.label}: a population needs at least one member")
        if self._names and self._capacity == capacity:
            return self._blocks.warm()
        self.release()
        groups = -(-capacity // POPULATION_GROUP)
        sizes = {_COUNTS: 4 * groups, _OFFSETS: 4 * groups, _COMMAND: 16, _IDS: 4 * capacity, _STATES: 16 * capacity}
        try:
            for binding, size in sizes.items():
                name = (ctypes.c_uint * 1)()
                gl.glCreateBuffers(1, name)
                if not name[0]:
                    raise RuntimeError(f"{self.label} population buffer allocation failed")
                self._names[binding] = int(name[0])
                gl.glNamedBufferStorage(self._names[binding], size, None, 0)
            self._blocks.warm()   # the dispatch blocks belong to the same allocation
        except Exception:
            self.release()
            raise
        self._capacity, self._groups = capacity, groups
        return False

    @contextmanager
    def bound(self) -> Iterator[None]:
        """Bind the population's storage buffers and indirect command for the scope; restore after."""
        if not self._names:
            raise RuntimeError(f"{self.label} population is not allocated")
        target = gl.GL_SHADER_STORAGE_BUFFER
        bindings = sorted(self._names)
        # Range queries only for points something is actually bound to (usually none).
        previous = []
        for b in bindings:
            name = gl_query.get_indexed_int(gl.GL_SHADER_STORAGE_BUFFER_BINDING, b)
            previous.append((name, gl_query.get_indexed_int64(gl.GL_SHADER_STORAGE_BUFFER_START, b),
                             gl_query.get_indexed_int64(gl.GL_SHADER_STORAGE_BUFFER_SIZE, b)) if name else (0, 0, 0))
        indirect = gl_query.get_int(gl.GL_DRAW_INDIRECT_BUFFER_BINDING)
        names = (ctypes.c_uint * len(bindings))(*(self._names[b] for b in bindings))
        gl.glBindBuffersBase(target, bindings[0], len(bindings), names)
        gl.glBindBuffer(gl.GL_DRAW_INDIRECT_BUFFER, self._names[_COMMAND])
        try:
            yield
        finally:
            gl.glBindBuffer(gl.GL_DRAW_INDIRECT_BUFFER, indirect)
            if not any(name for name, _start, _size in previous):
                gl.glBindBuffersBase(target, bindings[0], len(bindings), (ctypes.c_uint * len(bindings))())
            else:
                for binding, (name, start, size) in zip(bindings, previous):
                    if name and size:
                        gl.glBindBufferRange(target, binding, name, start, size)
                    else:
                        gl.glBindBufferBase(target, binding, name)

    def update(self, resources, key: str, hooks: str, population: int, vertices: int,
               configure: Callable[[str, int], None]) -> None:
        """Find, evaluate and count this frame's live members (inside ``bound``).

        ``configure(program_key, program)`` sets the hooks' uniforms on each hook program."""
        if population < 1 or population > self._capacity:
            raise RuntimeError(f"{self.label}: population {population} exceeds its capacity {self._capacity}")
        self._population = population
        groups = -(-population // POPULATION_GROUP)
        (count_key, count), (scan_key, scan), (scatter_key, scatter) = population_programs(key, hooks)
        block = _DISPATCH_BLOCK.pack({"uPopulation": population, "uGroups": groups, "uVertices": vertices})
        with self._blocks.bound(block):
            # Each pass's reader: the next pass's storage reads; the draw's storage and command reads.
            for program_key, source, barrier in (
                    (count_key, count, gl.GL_SHADER_STORAGE_BARRIER_BIT),
                    (scan_key, scan, gl.GL_SHADER_STORAGE_BARRIER_BIT),
                    (scatter_key, scatter, gl.GL_SHADER_STORAGE_BARRIER_BIT | gl.GL_COMMAND_BARRIER_BIT)):
                program = resources.compute_program(program_key, source)
                gl.glUseProgram(program)
                if program_key == scan_key:
                    dispatch((1, 1, 1), barrier)
                    continue
                configure(program_key, program)
                dispatch((groups, 1, 1), barrier)

    def draw(self, mode: int) -> None:
        """Draw the live members with the program in use (inside ``bound``, after ``update``)."""
        gl.glDrawArraysIndirect(mode, ctypes.c_void_p(0))

    def release(self) -> None:
        """Delete the buffers; a failed deletion keeps its name for a retry."""
        for binding, name in tuple(self._names.items()):
            gl.glDeleteBuffers(1, [name])
            del self._names[binding]
        self._capacity = self._groups = self._population = 0
        self._blocks.release()
