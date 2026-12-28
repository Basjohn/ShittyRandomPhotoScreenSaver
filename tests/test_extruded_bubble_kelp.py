"""Extruded Bubble's Kelp Habitat (N6.2): settled once by the core, rooted, bent without coming apart, and lit through itself.

The product's own compute entries and its bend run here in OpenGL on this file's own numbers (the habitat itself is
drawn on Vulkan alone); nothing here is a preset's.
"""
from __future__ import annotations

import struct
from types import SimpleNamespace

import numpy as np
import pytest
from OpenGL import GL as gl

from core.settings.default_contract import require_canonical_default
from core.steady_clock import steady
from rendering.gl_programs import extruded_bubble_habitat as kelp
from rendering.native import extruded_bubble_values as values
from tools.gl_reference.gl_resources import delete_program

_PROBE = "#version 460 core\n" + kelp.SCENE3D_HASH_GLSL + kelp._GRID_GLSL + kelp._STEM_UNIFORMS_GLSL + kelp._STEM_GLSL + kelp._LEAF_GLSL + """
layout(local_size_x = 64) in;
layout(std430, binding = 5) writeonly buffer Out { vec4 found[]; };
const int SAMPLES = 33;
void main() {
    int at = int(gl_GlobalInvocationID.x), plant = at / SAMPLES, k = at % SAMPLES;
    if (plant >= STEMS) return;
    KelpPlant p = kelpPlant(plant);
    vec3 point = kelpStem(p, float(k) / float(SAMPLES - 1));
    KelpLeaf leaf = KelpLeaf(point, vec2(0.6, 0.8), 1.0, 2.0, 2.0, 0.1, 0.4, 0.3, 0.0);
    found[2 * at] = vec4(point, 1.0);
    found[2 * at + 1] = vec4(leafPoint(leaf, 0.0, 0.0), 1.0);
}
"""
_SAMPLES = 33
#: The drawn ground round an eye: how high it stands at each place of a square, in steps of ``STEP``.
_GROUND_PROBE = (kelp._SHADE_HEAD % "layout(local_size_x = 8, local_size_y = 8) in;") + kelp._GROUND_HERE_GLSL + """
layout(std430, binding = 5) writeonly buffer Out { float found[]; };
void main() {
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    found[at.y * 64 + at.x] = groundHere(uEye.xz + (vec2(at) - 31.5) * 0.25);
}
"""
#: Each stalk as an eye finds it: its foot and its crown.
_SEEN_PROBE = (kelp._SHADE_HEAD % "layout(local_size_x = 64) in;") + kelp._STEM_GLSL + kelp._SEEN_GLSL + """
layout(std430, binding = 5) writeonly buffer Out { vec4 found[]; };
void main() {
    int i = int(gl_GlobalInvocationID.x);
    if (i >= STEMS) return;
    KelpPlant k = kelpSeen(i);
    found[2 * i] = vec4(kelpStem(k, 0.0), k.height);
    found[2 * i + 1] = vec4(kelpStem(k, 1.0), kelpAside(k.root.xz));
}
"""
_ENTRIES = ("ground", "plants", "shade_count", "shade_sweep")
_SETTINGS = {key: value for key, value in require_canonical_default("widgets.spotify_visualizer").items() if key.startswith("extruded_bubble_")}
_PLACE = (0.0, 13.0, -2.0)                              # where the light's rays meet, over a surface at 8.5


def _texture(name: str, image_unit: int, size: tuple[int, ...]) -> int:
    made = int(gl.glGenTextures(1))
    target, store = ((gl.GL_TEXTURE_3D, gl.glTexStorage3D) if len(size) == 3 else (gl.GL_TEXTURE_2D, gl.glTexStorage2D))
    gl.glBindTexture(target, made)
    layered, kind = len(size) == 3, gl.GL_R16F if len(size) == 3 else gl.GL_RGBA16F
    store(target, 1, kind, *size)
    gl.glBindImageTexture(image_unit, made, 0, layered, 0, gl.GL_READ_WRITE, kind)
    return made


class _Habitat:
    """Its entries run for one layout, read back; and the bend worked out for any current."""

    def __init__(self) -> None:
        from tools.gl_reference.gl_resources import compile_compute_program
        from tools.labs.render_target import OffscreenRenderTarget

        self.capture = OffscreenRenderTarget(16, 16)
        self.programs = {name: compile_compute_program(text, label=f"kelp {name}")
                         for name, text in (*((name, self._text(name)) for name in _ENTRIES), ("probe", _PROBE),
                                            ("ground_probe", _GROUND_PROBE), ("seen_probe", _SEEN_PROBE))}
        self.buffers = {name: int(gl.glGenBuffers(1)) for name in ("ground", "plants", "shade", "block", "out")}
        sizes = kelp.buffer_bytes()
        for name, size, binding in (("ground", sizes[kelp.GROUND], kelp.GROUND_BINDING),
                                    ("plants", sizes[kelp.PLANTS], kelp.PLANTS_BINDING),
                                    ("shade", sizes[kelp.SHADE_COUNT], kelp.SHADE_COUNT_BINDING),
                                    ("out", 32 * _SAMPLES * kelp.STEMS, 5)):
            gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.buffers[name])
            gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, size, None, gl.GL_DYNAMIC_COPY)
            gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, binding, self.buffers[name])

        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.buffers["shade"])
        gl.glClearBufferData(gl.GL_SHADER_STORAGE_BUFFER, gl.GL_R32UI, gl.GL_RED_INTEGER, gl.GL_UNSIGNED_INT, None)
        self.image = _texture("shade", 3, kelp.SHADE_SIZE)

    @staticmethod
    def _text(name: str) -> str:
        """The entry's own text, its image on a unit OpenGL has."""
        return kelp.HABITAT_COMPUTE[name].replace(f"layout(r16f, binding = {kelp.SHADE_IMAGE_BINDING})", "layout(r16f, binding = 3)")

    def _block(self, block: bytes) -> None:
        gl.glBindBuffer(gl.GL_UNIFORM_BUFFER, self.buffers["block"])
        gl.glBufferData(gl.GL_UNIFORM_BUFFER, len(block), block, gl.GL_DYNAMIC_DRAW)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, kelp.COMPUTE_BLOCK_BINDING, self.buffers["block"])

    def _seen(self, eye, density: float, blurs: bool = False) -> None:
        self._block(struct.pack("<16f", 0.0, 0.0, 0.0, density, 0.94, 0.342, 0.0, 0.0,
                                *eye, 1.0, *_PLACE, float(blurs)))

    def stalks(self, eye, *, blurs: bool) -> np.ndarray:
        """Each stalk as that eye finds it: (foot and height, crown and how far it stands from the eye's way)."""
        self._seen(eye, 1.0, blurs)
        gl.glUseProgram(self.programs["seen_probe"])
        gl.glDispatchCompute(-(-kelp.STEMS // 64), 1, 1)
        return self._read("out", (kelp.STEMS, 2, 4))

    def lit(self, eye=(0.0, 2.4, 15.0), *, density: float = 1.0) -> np.ndarray:
        """How much light arrives in every cell of the light grid: (rows down, along, across)."""
        self._seen(eye, density)
        for name, key in (("shade_count", "count"), ("shade_sweep", "sweep")):
            gl.glUseProgram(self.programs[name])
            gl.glDispatchCompute(*kelp.shade_groups()[key])
            gl.glMemoryBarrier(gl.GL_ALL_BARRIER_BITS)
        gl.glBindTexture(gl.GL_TEXTURE_3D, self.image)
        across, along, rows = kelp.SHADE_SIZE
        return np.frombuffer(bytes(gl.glGetTexImage(gl.GL_TEXTURE_3D, 0, gl.GL_RED, gl.GL_FLOAT)), np.float32).reshape(rows, along, across)

    def ground_round(self, eye) -> np.ndarray:
        """How high the drawn ground stands within eight units of the eye, every quarter unit."""
        self._seen(eye, 1.0)
        gl.glUseProgram(self.programs["ground_probe"])
        gl.glDispatchCompute(8, 8, 1)
        return self._read("out", (64, 64))

    def _read(self, name: str, shape: tuple[int, ...]) -> np.ndarray:
        gl.glMemoryBarrier(gl.GL_ALL_BARRIER_BITS)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.buffers[name])
        size = 4 * int(np.prod(shape))
        return np.frombuffer(bytes(gl.glGetBufferSubData(gl.GL_SHADER_STORAGE_BUFFER, 0, size)), np.float32).reshape(shape)

    def settle(self, *, layout: int = 1, slopes: float = 1.0, boulders: float = 1.0, height: float = 1.0):
        self._block(struct.pack("<Ifff", layout, slopes, boulders, height))
        across, along = kelp.GROUND_NODES
        for name, groups in (("ground", (-(-across // 8), -(-along // 8), 1)),
                             ("plants", (-(-(kelp.STEMS + kelp.TUFTS) // 64), 1, 1))):
            gl.glUseProgram(self.programs[name])
            gl.glDispatchCompute(*groups)
        ground = self._read("ground", (along, across, kelp.GROUND_ROWS, 4))[:, :, 0]
        return (ground[..., 0] + ground[..., 3],                          # the bank and the boulders on it
                self._read("plants", (kelp.STEMS + kelp.TUFTS, kelp.PLANT_ROWS, 4)))

    def bend(self, current, *, density: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
        """(the stalks' points, root to tip; where a leaf growing at each point starts). ``current``: the sway's phase, the
        lean, the sway's width, the flutter."""
        program = self.programs["probe"]
        gl.glUseProgram(program)
        gl.glUniform2f(gl.glGetUniformLocation(program, "uKelpSway"), *steady(current[0]))
        gl.glUniform3f(gl.glGetUniformLocation(program, "uKelpCurrent"), *current[1:])
        gl.glUniform2f(gl.glGetUniformLocation(program, "uKelpAlong"), 0.94, 0.342)
        gl.glUniform1f(gl.glGetUniformLocation(program, "uKelpDensity"), density)
        gl.glDispatchCompute(-(-_SAMPLES * kelp.STEMS // 64), 1, 1)
        found = self._read("out", (kelp.STEMS, _SAMPLES, 2, 4))
        return found[:, :, 0, :3], found[:, :, 1, :3]

    def close(self) -> None:
        for program in self.programs.values():
            delete_program(program)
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
        out.append(middle + reach * u * (kelp.GROUND_SPREAD[0] + kelp.GROUND_SPREAD[1] * u ** 4))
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
        near = ground[max(j - 2, 0):j + 3, max(i - 2, 0):i + 3]
        assert near.min() - cell <= root[1] <= near.max() + 0.05         # on the rock, never over it
    stems = plants[:kelp.STEMS]
    tops, middle = stems[:, 0, 1] + stems[:, 0, 3], np.abs(stems[:, 0, 0]) < 3.0
    assert middle.any() and tops[middle].max() < 2.0 < 6.0 < tops[~middle].max()   # the lit middle holds low kelp alone
    home = np.hypot(grown[:, 0, 0], grown[:, 0, 2] - 15.0)
    assert home.min() > 2.0                                              # nothing grows in the home view's face


def test_another_layout_is_another_habitat_and_the_same_one_is_the_same(habitat):
    first, again, other = (habitat.settle(layout=layout) for layout in (3, 3, 4))
    assert all(np.array_equal(a, b) for a, b in zip(first, again))
    assert not np.array_equal(first[0], other[0]) and not np.array_equal(first[1], other[1])


def test_the_ground_gives_way_under_the_eye_from_every_side_in_every_layout(habitat):
    """No view starts inside a rock, however low the camera goes and wherever it orbits to."""
    steps = (np.arange(64) - 31.5) * 0.25
    under = np.hypot(steps[None, :], steps[:, None]) < 1.5
    for layout in range(1, 25):
        habitat.settle(layout=layout)
        for turn in np.linspace(0.0, 2.0 * np.pi, 7)[:-1]:
            for height in (-5.0, 2.4, 7.0):
                eye = (15.0 * np.sin(turn), height, 15.0 * np.cos(turn))
                assert habitat.ground_round(eye)[under].max() < height - 0.8


def test_what_stands_in_the_eyes_way_withers_or_keeps_its_place_for_the_lens(habitat):
    _ground, plants = habitat.settle()
    grown = plants[:kelp.STEMS, 0, 3] > 0.0
    crowns = []
    for turn in np.linspace(0.0, 2.0 * np.pi, 9)[:-1]:
        eye = (15.0 * np.sin(turn), 2.4, 15.0 * np.cos(turn))
        withers, stands = habitat.stalks(eye, blurs=False), habitat.stalks(eye, blurs=True)
        aside = withers[:, 1, 3]
        assert not withers[aside < 1.4, 0, 3].any()                      # gone where the eye looks
        assert np.allclose(withers[aside > 3.2, 0], stands[aside > 3.2, 0], atol=0.15)      # beside it nothing changes
        assert np.allclose(stands[grown, 0, 3], plants[:kelp.STEMS][grown, 0, 3])        # none of it shrinks
        assert np.allclose(stands[grown, 0], np.c_[withers[grown, 0, :3], stands[grown, 0, 3]], atol=0.15)   # its foot is on the same rock
        crowns.append(stands[grown, 1, :3])
    assert np.ptp(np.array(crowns), axis=0).max() < 1e-3                 # and its crown never moves as the view turns


@pytest.mark.parametrize("density", [1.0, 0.45])
def test_the_nearest_stalks_are_drawn_first_and_every_one_of_them_once(habitat, density):
    _ground, plants = habitat.settle()
    for turn in (0.0, 2.1, 4.4):
        eye = (15.0 * np.sin(turn), 2.4, 15.0 * np.cos(turn))
        habitat.lit(eye, density=density)                                # its first entry works the order out
        rows = habitat._read("plants", (len(plants) * kelp.PLANT_ROWS + kelp.STEMS, 4))
        order = rows[len(plants) * kelp.PLANT_ROWS:, 0].astype(int)
        assert sorted(order) == list(range(kelp.STEMS))
        drawn = [i for i in order if plants[i, 0, 3] > 0.0 and i // kelp.STAND < density * kelp.STEMS / kelp.STAND]
        assert list(order[:len(drawn)]) == drawn                         # what is left out stands behind them
        away = np.hypot(plants[drawn, 0, 0] - eye[0], plants[drawn, 0, 2] - eye[2])
        assert (np.diff(away) > -1e-3).all()


def test_only_what_the_lens_blurs_is_drawn_a_second_time():
    from rendering.native.extruded_bubble_values import kelp_counts

    withers, blurs = (kelp_counts({**_SETTINGS, "extruded_bubble_kelp_near": near, "extruded_bubble_kelp_density": 0.5}) for near in ("Withers", "Blurs"))
    assert withers["kelp_near_strips"] == 0 < blurs["kelp_near_strips"]
    assert {k: v for k, v in withers.items() if k != "kelp_near_strips"} == {k: v for k, v in blurs.items() if k != "kelp_near_strips"}


def test_what_stands_in_the_light_leaves_less_of_it_and_never_gives_any_back(habitat):
    habitat.settle()
    full, bare = habitat.lit(density=1.0), habitat.lit(density=0.0)
    for lit in (full, bare):
        assert lit.min() >= 0.0 and lit.max() <= 1.0 and lit.max() > 0.99
        assert (np.diff(lit, axis=0) <= 1e-3).all()                      # down a column the light only lessens
        assert np.median(lit[-1]) < 0.05                                 # none of it reaches through the rock
    assert (full <= bare + 1e-3).all() and full.mean() < bare.mean() - 0.01      # kelp shades, and only shades
    assert np.array_equal(habitat.lit(density=0.0), bare)                # nothing of one record is left for the next


@pytest.fixture
def relief(habitat):
    """Every relief copy as the one entry writes it, by the image's name."""
    from rendering.gl_programs.extruded_bubble_relief import RELIEF_BINDING, RELIEF_COMPUTE, RELIEF_COPIES
    from tools.gl_reference.gl_resources import compile_compute_program

    text = RELIEF_COMPUTE
    for i in range(len(RELIEF_COPIES)):
        text = text.replace(f"binding = {RELIEF_BINDING + i})", f"binding = {i})")
    made = [_texture("relief", i, (width, height)) for i, (_n, _s, width, height, _t) in enumerate(RELIEF_COPIES)]
    program = compile_compute_program(text, label="relief")
    gl.glUseProgram(program)
    gl.glDispatchCompute(-(-RELIEF_COPIES[0][2] // 8), -(-RELIEF_COPIES[0][3] // 8), 1)
    gl.glMemoryBarrier(gl.GL_ALL_BARRIER_BITS)
    copies = {}
    for texture, (name, _sampler, width, height, _taps) in zip(made, RELIEF_COPIES):
        gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
        copies[name] = np.frombuffer(bytes(gl.glGetTexImage(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA, gl.GL_FLOAT)),
                                     np.float32).reshape(height, width, 4)
    gl.glDeleteTextures(len(made), made)
    delete_program(program)
    return copies


@pytest.mark.parametrize("tile", ["stone", "blade"])
def test_a_relief_tile_is_worn_rock_or_a_blade_and_the_stone_repeats(relief, tile):
    from rendering.gl_programs.extruded_bubble_relief import RELIEF_TILES

    copies = [relief[copy[0]] for copy in RELIEF_TILES[tile]]
    fine, small = copies[0], copies[-1]
    assert np.isfinite(fine).all() and fine[..., :2].std() > 0.05        # it has relief
    assert not fine[..., 3].any() and small[..., 3].mean() > 0.0         # a smaller copy knows what it lost
    if tile == "stone":
        inside = np.abs(np.diff(fine[..., 2], axis=1)).mean()
        assert np.abs(fine[:, 0, 2] - fine[:, -1, 2]).mean() < 3.0 * inside      # no seam where it repeats
        assert np.abs(fine[0, :, 2] - fine[-1, :, 2]).mean() < 3.0 * inside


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

_ON = {**_SETTINGS, "extruded_bubble_kelp": True}


@pytest.mark.parametrize("key, value", [("_layout", 5), ("_slopes", 1.4), ("_boulders", 0.3), ("_height", 0.8)])
def test_the_habitat_settles_again_for_what_shapes_it(key, value):
    assert values.kelp_layout({**_ON, f"extruded_bubble_kelp{key}": value}) != values.kelp_layout(_ON)


def test_the_look_the_density_and_the_music_settle_nothing_again():
    for key, value in (("_density", 0.2), ("_colour", [1, 2, 3, 255]), ("_glow", 0.1), ("_current", 1.0),
                       ("_bend", 1.0), ("_flutter", 1.0), ("_leaf_size", 1.5)):
        assert values.kelp_layout({**_ON, f"extruded_bubble_kelp{key}": value}) == values.kelp_layout(_ON)
    off = {**_SETTINGS, "extruded_bubble_kelp": False}
    assert values.kelp_layout(off) == values.kelp_layout({**off, "extruded_bubble_kelp_layout": 5}) == 0      # off: one number


def test_a_held_passage_leans_the_kelp_and_a_hit_shakes_the_leaves():
    def current(**state):
        return values.kelp_current(_ON, SimpleNamespace(**{"motion_phase": 4.0, "sustain": 0.0, "flash": 0.0, **state}))

    quiet, held, hit = current(), current(sustain=1.0), current(flash=1.0)
    assert held[0] > quiet[0] and held[1:] == quiet[1:]
    assert hit[2] > quiet[2] == 0.0 and hit[:2] == quiet[:2]


def _light_place(**parameters):
    return _lit(**parameters)["light_place"]


def _lit(**parameters):
    knobs = {"mode": parameters.pop("mode", "surface"), "surface": 7.0, "sun_below": (0.3, 0.9, -0.3),
             "light_source": (0.0, 7.0, -2.0), "light_end": (0.0, -7.0, 2.0)}
    return values._placed_light(knobs, {**_SETTINGS, **{f"extruded_bubble_{name}": value for name, value in parameters.items()}})


def test_the_fixed_light_has_a_place_over_the_water_and_a_deep_light_none():
    assert _light_place() == (0.0, 0.0, 0.0, 0.0) == _light_place(mode="deep", light_fixed=True)
    fixed = _light_place(light_fixed=True)
    assert fixed[3] > 0.0 and fixed[1] > 7.0 and fixed[0] > 0.0 > fixed[2]                   # under the sun, over the water


def test_a_wider_opening_lies_under_a_farther_light_over_the_same_place():
    near, wide = _lit(light_fixed=True), _lit(light_fixed=True, light_width=2.0)
    assert (near["light_place"][0], near["light_place"][2]) == (wide["light_place"][0], wide["light_place"][2])
    assert wide["light_place"][3] > near["light_place"][3] and wide["light_place"][1] > near["light_place"][1]
    assert wide["light_source"][1] > near["light_source"][1] and wide["light_seen"] == near["light_seen"]


def test_the_shadows_under_a_fixed_light_start_where_its_rays_meet():
    look = values._kelp_look(_SETTINGS, _lit(light_fixed=True, light_width=2.0))
    assert look["uKelpPlace"] == _light_place(light_fixed=True, light_width=2.0)[:3]


def test_each_gain_is_a_control_of_its_own_and_undrawn_by_default():
    """A preset takes one without the others: none of them switches another on, and each rests where nothing changes."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.controls import control_condition
    from core.settings.visualizer_mode_settings import spec_control

    gains = ("surface_style", "murk", "light_fixed", "atmosphere", "lane_count", "stream_wander", "kelp")
    defaults = require_canonical_default("widgets.spotify_visualizer")
    for gain in gains:
        control = spec_control(f"extruded_bubble_{gain}")
        assert defaults[control.key] == control.needs.off
        assert not {key for key, *_rest in control_condition(control)} & {f"extruded_bubble_{other}" for other in gains}


def test_without_the_habitat_the_program_has_none_of_it():
    from rendering.native.extruded_bubble_program import program
    from rendering.native.mode import MAX_PASSES

    without, with_ = program((4, False, False)), program((4, True, False))
    names = [p.name for p in without["passes"]]
    added = [p.name for p in with_["passes"] if p.name not in names]
    assert added and all(name.startswith("kelp_") for name in added)
    assert [p.name for p in with_["passes"] if p.name not in added] == names
    assert {b.name for b in with_["buffers"]} - {b.name for b in without["buffers"]} == {kelp.GROUND, kelp.PLANTS, kelp.SHADE_COUNT}
    assert not without["images"] and kelp.SHADE in {i.name for i in with_["images"]}
    assert len(with_["passes"]) <= MAX_PASSES                            # the core's passes
