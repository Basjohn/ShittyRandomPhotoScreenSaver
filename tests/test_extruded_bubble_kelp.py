"""Extruded Bubble's Kelp Habitat (N6.2): settled once by the core, rooted, and bent without coming apart.

The product's own two compute entries and its bend run here in OpenGL on this file's own numbers (the habitat itself is
drawn on Vulkan alone); nothing here is a preset's.
"""
from __future__ import annotations

import struct
from types import SimpleNamespace

import numpy as np
import pytest
from OpenGL import GL as gl

from rendering.gl_programs import extruded_bubble_habitat as kelp
from rendering.native import extruded_bubble_values as values

_PROBE = "#version 460 core\n" + kelp._GRID_GLSL + kelp._STEM_GLSL + kelp._LEAF_GLSL + """
layout(local_size_x = 64) in;
layout(std430, binding = 5) writeonly buffer Out { vec4 found[]; };
const int SAMPLES = 33;
void main() {
    int at = int(gl_GlobalInvocationID.x), plant = at / SAMPLES, k = at % SAMPLES;
    if (plant >= STEMS) return;
    KelpPlant p = kelpPlant(plant);
    vec3 point = kelpStem(p, float(k) / float(SAMPLES - 1));
    KelpLeaf leaf = KelpLeaf(point, vec2(0.6, 0.8), 1.0, 2.0, 2.0, 0.1, 0.4, 0.3);
    found[2 * at] = vec4(point, 1.0);
    found[2 * at + 1] = vec4(leafPoint(leaf, 0.0, 0.0), 1.0);
}
"""
_SAMPLES = 33


class _Habitat:
    """The two entries run for one layout, read back; and the bend worked out for any current."""

    def __init__(self) -> None:
        from rendering.quick.render.gl_resources import compile_compute_program
        from tools.labs.render_target import OffscreenRenderTarget

        self.capture = OffscreenRenderTarget(16, 16)
        self.programs = {name: compile_compute_program(text, label=f"kelp {name}")
                         for name, text in (*kelp.HABITAT_COMPUTE.items(), ("probe", _PROBE))}
        self.buffers = {name: int(gl.glGenBuffers(1)) for name in ("ground", "plants", "block", "out")}
        sizes = kelp.buffer_bytes()
        for name, size, binding in (("ground", sizes[kelp.GROUND], kelp.GROUND_BINDING),
                                    ("plants", sizes[kelp.PLANTS], kelp.PLANTS_BINDING),
                                    ("out", 32 * _SAMPLES * kelp.STEMS, 5)):
            gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.buffers[name])
            gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, size, None, gl.GL_DYNAMIC_COPY)
            gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, binding, self.buffers[name])

    def _read(self, name: str, shape: tuple[int, ...]) -> np.ndarray:
        gl.glMemoryBarrier(gl.GL_ALL_BARRIER_BITS)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.buffers[name])
        size = 4 * int(np.prod(shape))
        return np.frombuffer(bytes(gl.glGetBufferSubData(gl.GL_SHADER_STORAGE_BUFFER, 0, size)), np.float32).reshape(shape)

    def settle(self, *, layout: int = 1, slopes: float = 1.0, boulders: float = 1.0, height: float = 1.0):
        block = struct.pack("<Ifff", layout, slopes, boulders, height)
        gl.glBindBuffer(gl.GL_UNIFORM_BUFFER, self.buffers["block"])
        gl.glBufferData(gl.GL_UNIFORM_BUFFER, len(block), block, gl.GL_DYNAMIC_DRAW)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, kelp.COMPUTE_BLOCK_BINDING, self.buffers["block"])
        across, along = kelp.GROUND_NODES
        for name, groups in (("ground", (-(-across // 8), -(-along // 8), 1)),
                             ("plants", (-(-(kelp.STEMS + kelp.TUFTS) // 64), 1, 1))):
            gl.glUseProgram(self.programs[name])
            gl.glDispatchCompute(*groups)
        return (self._read("ground", (along, across, 4)),
                self._read("plants", (kelp.STEMS + kelp.TUFTS, kelp.PLANT_ROWS, 4)))

    def bend(self, current, *, density: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
        """(the stalks' points, root to tip; where a leaf growing at each point starts)."""
        program = self.programs["probe"]
        gl.glUseProgram(program)
        gl.glUniform4f(gl.glGetUniformLocation(program, "uKelpCurrent"), *current)
        gl.glUniform2f(gl.glGetUniformLocation(program, "uKelpAlong"), 0.94, 0.342)
        gl.glUniform1f(gl.glGetUniformLocation(program, "uKelpDensity"), density)
        gl.glDispatchCompute(-(-_SAMPLES * kelp.STEMS // 64), 1, 1)
        found = self._read("out", (kelp.STEMS, _SAMPLES, 2, 4))
        return found[:, :, 0, :3], found[:, :, 1, :3]

    def close(self) -> None:
        for program in self.programs.values():
            gl.glDeleteProgram(program)
        gl.glDeleteBuffers(len(self.buffers), list(self.buffers.values()))
        self.capture.close()


@pytest.fixture
def habitat(qt_app):
    made = _Habitat()
    yield made
    made.close()


def _places() -> tuple[np.ndarray, np.ndarray]:
    """The grid's x and z, as the shader spaces them (``groundPlace``)."""
    out = []
    for count, reach, middle in zip(kelp.GROUND_NODES, kelp.GROUND_REACH, kelp.GROUND_MIDDLE):
        u = np.linspace(-1.0, 1.0, count)
        out.append(middle + reach * np.sign(u) * np.abs(u) * (0.36 + 0.64 * u * u))
    return out[0], out[1]


@pytest.mark.parametrize("layout", [1, 2, 9])
def test_every_plant_is_rooted_on_the_rock_and_leaves_the_middle_open(habitat, layout):
    ground, plants = habitat.settle(layout=layout)
    grown = plants[plants[:, 0, 3] > 0.0]
    assert len(grown) > 0.8 * len(plants)                                # nearly every plant finds a place
    xs, zs = _places()
    cell = 0.35                                                          # a root stands between grid nodes
    for root in grown[:, 0, :3]:
        i, j = np.argmin(np.abs(xs - root[0])), np.argmin(np.abs(zs - root[2]))
        near = ground[max(j - 2, 0):j + 3, max(i - 2, 0):i + 3, 0]
        assert near.min() - cell <= root[1] <= near.max() + 0.05         # on the rock, never over it
    stems = plants[:kelp.STEMS]
    tall = stems[stems[:, 0, 3] > 6.0]
    assert len(tall) > 20 and np.abs(tall[:, 0, 0]).min() > 3.0          # the bubbles' way stays clear of tall kelp
    home = np.hypot(grown[:, 0, 0], grown[:, 0, 2] - 15.0)
    assert home.min() > 2.0                                              # nothing grows in the home view's face


def test_another_layout_is_another_habitat_and_the_same_one_is_the_same(habitat):
    first, again, other = (habitat.settle(layout=layout) for layout in (3, 3, 4))
    assert all(np.array_equal(a, b) for a, b in zip(first, again))
    assert not np.array_equal(first[0][..., 0], other[0][..., 0]) and not np.array_equal(first[1], other[1])


def test_the_home_view_starts_in_open_water_in_every_layout(habitat):
    xs, zs = _places()
    near = np.hypot(xs[None, :], zs[:, None] - 15.0) < 1.5
    for layout in range(1, 25):
        ground, _plants = habitat.settle(layout=layout)
        assert ground[..., 0][near].max() < -5.5                         # the lowest the camera may stand is -5


def test_the_current_bends_the_tips_and_never_moves_a_root_or_parts_a_leaf(habitat):
    _ground, plants = habitat.settle()
    grown = plants[:kelp.STEMS, 0, 3] > 0.0
    still, _ = habitat.bend((0.0, 0.0, 0.0, 0.0))
    for current in ((0.7, 0.10, 0.05, 0.0), (2.9, 0.26, 0.05, 1.0)):
        stems, leaves = habitat.bend(current)
        assert np.array_equal(stems[grown, 0], still[grown, 0])          # rooted
        assert np.allclose(leaves[grown], stems[grown], atol=1e-5)       # a leaf starts on its stalk's bent point
        moved = np.linalg.norm(stems - still, axis=2)[grown]
        assert np.median(moved[:, -1]) > 3.0 * np.median(moved[:, 8]) > 0.0      # the tip most, the foot least
        length = np.linalg.norm(np.diff(stems, axis=1), axis=2).sum(axis=1)[grown]
        rest = np.linalg.norm(np.diff(still, axis=1), axis=2).sum(axis=1)[grown]
        assert (np.abs(length / rest - 1.0) < 0.12).all()                # bent, not stretched
        assert stems[grown][..., 1].max() < 9.0                          # under the water's surface


def test_density_grows_the_stands_one_after_another(habitat):
    _ground, plants = habitat.settle()
    heights = [np.ptp(habitat.bend((0.0, 0.0, 0.0, 0.0), density=density)[0][..., 1], axis=1)
               for density in np.linspace(0.0, 1.0, 41)]
    assert not heights[0].any() and (heights[-1][plants[:kelp.STEMS, 0, 3] > 0.0] > 0.0).all()
    for less, more in zip(heights, heights[1:]):
        assert (more >= less - 1e-4).all()                               # none shrinks as the density rises
    partly = heights[10][(heights[10] > 0.0) & (heights[10] < heights[-1] - 1e-3)]
    assert len(partly) <= kelp.STAND                                     # only the newest stand is part grown


# --- what asks the core to settle it --------------------------------------------------------------------------------

_ON = {"extruded_bubble_kelp": True}


@pytest.mark.parametrize("key, value", [("_layout", 5), ("_slopes", 1.4), ("_boulders", 0.3), ("_height", 0.8)])
def test_the_habitat_settles_again_for_what_shapes_it(key, value):
    assert values.kelp_layout({**_ON, f"extruded_bubble_kelp{key}": value}) != values.kelp_layout(_ON)


def test_the_look_the_density_and_the_music_settle_nothing_again():
    for key, value in (("_density", 0.2), ("_colour", [1, 2, 3, 255]), ("_glow", 0.1), ("_current", 1.0),
                       ("_bend", 1.0), ("_flutter", 1.0), ("_leaf_size", 1.5)):
        assert values.kelp_layout({**_ON, f"extruded_bubble_kelp{key}": value}) == values.kelp_layout(_ON)
    assert values.kelp_layout({}) == values.kelp_layout({"extruded_bubble_kelp_layout": 5}) == 0      # off: one number


def test_a_held_passage_leans_the_kelp_and_a_hit_shakes_the_leaves():
    def current(**state):
        return values.kelp_current(_ON, SimpleNamespace(**{"motion_phase": 4.0, "sustain": 0.0, "flash": 0.0, **state}))

    quiet, held, hit = current(), current(sustain=1.0), current(flash=1.0)
    assert held[1] > quiet[1] and held[0] == quiet[0] and held[3] == quiet[3]
    assert hit[3] > quiet[3] == 0.0 and hit[:3] == quiet[:3]


def test_without_the_habitat_the_program_has_none_of_it():
    from rendering.native.extruded_bubble_program import program

    without, with_ = program((4, False)), program((4, True))
    names = [p.name for p in without["passes"]]
    added = [p.name for p in with_["passes"] if p.name not in names]
    assert added and all(name.startswith("kelp_") for name in added)
    assert [p.name for p in with_["passes"] if p.name not in added] == names
    assert {b.name for b in with_["buffers"]} - {b.name for b in without["buffers"]} == {kelp.GROUND, kelp.PLANTS}
    assert len(added) <= 10 and len(with_["passes"]) <= 48               # the core's passes, with room left
