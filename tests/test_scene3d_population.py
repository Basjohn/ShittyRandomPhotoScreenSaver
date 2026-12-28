"""The compacted GPU population's three compute texts (S16/S18), run on a real offscreen context (no window) with the
values and sizes the native core is given: the live members, their slots and states and the indirect command equal a CPU
reference exactly and in id order, and dropping members never reorders the rest."""
from __future__ import annotations

import numpy as np
import pytest

from rendering.gl_programs.scene3d import SCENE3D_GLSL
from tests._scene3d_maths import scene3d_random
from rendering.quick.scene3d.population import (_COMMAND, _COUNTS, _DISPATCH_BLOCK, _IDS, _OFFSETS, _STATES,
                                                POPULATION_GROUP, POPULATION_SCAN_SOURCE, population_count_source,
                                                population_scatter_source)
from rendering.quick.transitions.native_scene import NativeScenePopulation, population_values
from tests._gl_compute_rig import ComputeRig

pytestmark = pytest.mark.qt

_HOOKS = SCENE3D_GLSL + """
uniform float uThreshold;
uniform uint uSeed;
bool populationActive(uint id) { return sceneRandom(id, 1u, uSeed) < uThreshold; }
vec4 populationState(uint id) { return vec4(float(id), sceneRandom(id, 2u, uSeed), uThreshold, 1.0); }
"""


def _live(population: int, threshold: float, seed: int) -> list[int]:
    return [i for i in range(population) if scene3d_random(i, 1, seed) < threshold]


@pytest.fixture
def rig(qt_app):
    rig = ComputeRig()
    yield rig
    rig.close()


def _run(rig, members: int, threshold: float, seed: int, live: int):
    """(command, ids, states) of one frame of the population, ``live`` members read back."""
    gl = rig.gl
    pool = NativeScenePopulation("probe", _HOOKS, "", "", population_count_source(_HOOKS),
                                 population_scatter_source(_HOOKS))
    values = population_values(pool, members, 4)
    groups = values[pool.resource("groups")]
    sizes = {_COUNTS: values[pool.resource("group_bytes")], _OFFSETS: values[pool.resource("group_bytes")], _COMMAND: 16,
             _IDS: values[pool.resource("id_bytes")], _STATES: values[pool.resource("state_bytes")]}
    buffers = {binding: rig.buffer(size) for binding, size in sizes.items()}
    block = rig.buffer(_DISPATCH_BLOCK.pack({name: values[name] for name, _kind in _DISPATCH_BLOCK.fields}))
    hooks = ((gl.glUniform1f, "uThreshold", threshold), (gl.glUniform1ui, "uSeed", seed))
    try:
        for binding, buffer in buffers.items():
            gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, binding, buffer)
        rig.dispatch(pool.count, (groups, 1, 1), block, hooks)
        rig.dispatch(POPULATION_SCAN_SOURCE, (1, 1, 1), block)
        rig.dispatch(pool.scatter, (groups, 1, 1), block, hooks)
        return (rig.read_buffer(buffers[_COMMAND], 4, np.uint32), rig.read_buffer(buffers[_IDS], live, np.uint32),
                rig.read_buffer(buffers[_STATES], 4 * live, np.float32).reshape(-1, 4))
    finally:
        gl.glDeleteBuffers(len(buffers) + 1, [*buffers.values(), block])


@pytest.mark.parametrize("population,threshold", ((1, 1.0), (255, 0.5), (256, 0.0), (POPULATION_GROUP * 37 + 11, 0.3),
                                                  (300_000, 0.12)))
def test_live_members_their_slots_states_and_count_match_the_reference(rig, population, threshold):
    expected = _live(population, threshold, 77)
    command, ids, states = _run(rig, population, threshold, 77, len(expected))
    assert list(command) == [4, len(expected), 0, 0]
    assert ids.tolist() == expected                                        # every live member, in id order
    if expected:
        assert np.array_equal(states[:, 0], np.asarray(expected, np.float32))
        assert np.allclose(states[:, 1], [scene3d_random(i, 2, 77) for i in expected], atol=1e-6)


def test_membership_changes_keep_survivors_in_order(rig):
    orders = [_run(rig, 20_000, threshold, 9, len(_live(20_000, threshold, 9)))[1].tolist()
              for threshold in (0.5, 0.3, 0.5)]
    assert orders[0] == orders[2]                                           # the same membership, the same order
    survivors = set(orders[1])
    assert [i for i in orders[0] if i in survivors] == orders[1]            # dropping members never reorders the rest
