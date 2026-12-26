"""Waveform's stones (N6.7): which tiles of ground they stand on, two settings, and the ground they change."""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np
import pytest

from core.waveform_ribbon_scene import Floor
from rendering.gl_programs.stones import (GRADES, LEVELS, LEVEL_ENDS, MAX_TRIANGLES, MAX_VERTICES, TILE_CELLS,
                                          stone_tiles)
from tests.test_waveform_puddles import _MODULE, _P, _SCENE, _SIZE
from tests.test_waveform_ribbon_mode import parameters


def _looking(eye, at, height=1080.):
    """A plain perspective camera, column-major, and its eye."""
    eye, at = np.asarray(eye, float), np.asarray(at, float)
    back = (eye-at)/np.linalg.norm(eye-at)
    right = np.cross((0., 1., 0.), back)
    right /= np.linalg.norm(right)
    turn = np.array((right, np.cross(back, right), back))
    view = np.eye(4)
    view[:3, :3], view[:3, 3] = turn, -turn @ eye
    scale, near, far = 1.7, .1, 200.
    lens = np.array(((scale*9/16, 0, 0, 0), (0, scale, 0, 0), (0, 0, (far+near)/(near-far), 2*far*near/(near-far)),
                     (0, 0, -1, 0)))
    return (lens @ view).flatten(order="F"), eye, height


def test_the_tiles_hold_the_ground_in_view_and_never_more_than_the_limit():
    shown = _looking((0., 2., 12.), (0., 0., 0.))
    tiles = stone_tiles(*shown, 1., (.3, .6, 1.))
    assert tiles == stone_tiles(*shown, 1., (.3, .6, 1.))                       # one view, one set of stones
    for (x, z, across, deep), (cell, *_rest) in zip(tiles, GRADES):
        tile = cell*TILE_CELLS
        assert x*tile <= 0. <= (x+across)*tile and z*tile <= 0. <= (z+deep)*tile  # what is looked at stands on it
        assert float(x).is_integer() and across*deep <= 1600
    assert all(across*deep <= 40 for *_at, across, deep in stone_tiles(*shown, 1., (.3, .6, 1.), limit=40))
    assert stone_tiles(*shown, 1., (0., .6, 0.))[::2] == [(0., 0., 0., 0.)]*2                       # no share, no tiles
    up = _looking((0., 2., 12.), (0., 90., 0.))
    assert stone_tiles(*up, 1., (.3, .6, 1.)) == [(0., 0., 0., 0.)]*3                       # nor where no ground shows


def test_a_stones_outline_stays_within_about_a_pixel_of_round_at_every_size():
    """23 Dec: past 150 pixels a stone had 14 sides however large it stood, and read as a chip of slate."""
    for (sides, _rings, _stones, parts), widest in zip(LEVELS, (*LEVEL_ENDS, 700.), strict=True):
        flat = .5*widest*(1.-np.cos(np.pi/(sides*parts)))        # a side's middle, off the circle it stands for
        assert flat < 1.3, (sides*parts, widest, flat)
    assert list(LEVEL_ENDS) == sorted(LEVEL_ENDS)
    assert max(MAX_VERTICES, MAX_TRIANGLES) <= 256               # what every mesh shader device draws in one workgroup


def test_a_stone_hidden_by_another_is_never_shaded():
    """23 Dec: the clip to the item may throw a pixel away, so the driver tested depth after shading: 9 of 17 ms at 4K went to
    stones nobody saw. Depth comes first only while the fragment neither writes its own nor cuts a shape out by throwing away."""
    from rendering.gl_programs.waveform_stones import FRAGMENT

    assert "layout(early_fragment_tests) in;" in FRAGMENT
    main = FRAGMENT.split("void main() {")[1]
    assert "gl_FragDepth" not in FRAGMENT and "discard" not in main and main.count("srpssItemOnly(") == 1


def test_the_stone_settings_reach_the_floor_and_a_floor_has_none_by_itself():
    from core.settings.visualizer_mode_settings import require_mode_settings
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

    controls = {c.key: c for c in require_mode_settings("waveform_ribbon").controls}
    assert {controls[_P+name].bucket for name in ("floor_stones", "floor_stone_size")} == {"floor"}
    values = parameters()

    def floor():
        compiled = CompiledWaveformSettings(values)
        realized = {key: compiled.controls.ranges[key][0] for key in compiled.controls.ranges}
        return compiled.scene(NS(ready=True, passage=0., drives=dict.fromkeys(realized, 0.), realized=realized)).floor

    assert floor().stones == 0. == Floor().stones
    values.update({_P+"floor_stones": .7, _P+"floor_stone_size": 2.})
    assert (floor().stones, floor().stone_size) == (.7, 2.)


def test_cross_threads_reach_the_ribbons_and_older_looks_keep_theirs():
    from core.ribbon_style import RibbonMaterial
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

    values = parameters()

    def light():
        compiled = CompiledWaveformSettings(values)
        realized = {key: compiled.controls.ranges[key][0] for key in compiled.controls.ranges}
        shown = compiled.scene(NS(ready=True, passage=0., drives=dict.fromkeys(realized, 0.), realized=realized))
        return shown.material.uniforms()["uLattice"][3]

    assert light() == RibbonMaterial().uniforms()["uLattice"][3] > 0.
    values[_P+"material_lattice_light"] = (0., 0.)
    assert light() == 0.


def test_a_floor_without_stones_draws_none():
    from rendering.quick.visualizer.native_route import _stone_values

    values = _stone_values(NS(scene=NS(floor=Floor()), framed_view=True), _SIZE)
    assert values["stone_groups"] == values["stone_draws"] == 0.
    assert not any(any(v) for key, v in values.items() if key.lower().endswith("uStoneTiles".lower()))


@pytest.fixture(scope="module")
def told(native_core, tmp_path_factory):
    """The stones' own stages drawing a list of what they send (``_stones_told``)."""
    from tests._stones_told import Told

    with Told(native_core, tmp_path_factory.mktemp("stones_told")) as stages:
        yield stages


def _over(turn: float, grade: int):
    """A camera that looks over the whole patch the list is drawn from, toward ``turn`` degrees (0: along -z)."""
    wide = GRADES[grade][0]*TILE_CELLS*3
    way = np.array((-np.sin(np.radians(turn)), 0., -np.cos(np.radians(turn))))
    mvp, _eye, _height = _looking(-wide*way+(0., 1.3*wide, 0.), (0., 0., 0.))
    axis = np.eye(3)[int(np.abs(way).argmax())]*np.sign(way)
    return grade, 1., np.asarray(mvp).reshape(4, 4, order="F"), axis[[0, 2]]


@pytest.mark.qt
@pytest.mark.skipif(not _MODULE.is_file(), reason="the native core module is not built here")
@pytest.mark.parametrize("turn", (0., 30., 90., 115., 180., 205., 270., 300.))
def test_a_tiles_stones_come_nearest_first_and_each_once_whichever_way_the_camera_looks(told, turn):
    """What a nearer stone covers is not shaded only while the nearer is drawn first (26 Dec: .3 ms of the stones' 2)."""
    for grade in range(3):
        got = told.read(*_over(turn, grade))
        stands = got["each"][..., 0]
        assert 100 < stands.sum() < stands.size-100 and stands.max() == 1              # some cells hold one, some none
        np.testing.assert_array_equal(got["sent"][..., 0], stands)                     # each of them once, no other
        # A tile's stones of one fineness: none nearer came after another.
        drawn = got["sent"][..., 1].reshape(6, TILE_CELLS, 6, TILE_CELLS)
        for level in range(1, len(LEVELS)+1):
            some = (drawn == level).any(axis=(1, 3))
            np.testing.assert_array_equal(got["order"][::TILE_CELLS, level-1::TILE_CELLS, 0], some.astype(int))


@pytest.mark.qt
@pytest.mark.skipif(not _MODULE.is_file(), reason="the native core module is not built here")
def test_every_stone_is_drawn_once_at_the_fineness_its_own_size_asks_for(told):
    """26 Dec: a tile's stones were all as fine as its largest could be; now one tile sends groups of unlike fineness."""
    seen, mixed = set(), 0
    for grade, height in ((0, 540.), (0, 2160.), (0, 8640.), (1, 1080.), (1, 4320.), (2, 2160.)):       # the card's, in pixels
        got = told.read(*_over(20., grade), height=height)
        stands = got["each"][..., 0]
        np.testing.assert_array_equal(got["sent"][..., 0], stands)                     # each once, whatever its neighbours are
        shown = stands > 0.
        fine, asked, wide = (got["sent"][shown][:, k] for k in (1, 2, 3))
        np.testing.assert_array_equal(fine, asked)                                     # no coarser, and no finer for nothing
        for level, (sides, _rings, _stones, parts) in enumerate(LEVELS):
            flat = .5*wide[(fine == level+1) & (wide < 700.)]*(1.-np.cos(np.pi/(sides*parts)))
            assert flat.max(initial=0.) < 1.3, (level, flat.max())                     # about a pixel off round, as above
        seen |= set(fine)
        most, least = (np.where(shown, got["sent"][..., 1], none).reshape(6, TILE_CELLS, 6, TILE_CELLS) for none in (0., 99.))
        mixed += int((most.max(axis=(1, 3)) > least.min(axis=(1, 3))).sum())
    assert seen == set(range(1, len(LEVELS)+1)) and mixed > 25, (seen, mixed)


@pytest.mark.qt
@pytest.mark.skipif(not _MODULE.is_file(), reason="the native core module is not built here")
def test_stones_stand_on_the_ground_and_what_they_hide_does_not_glow(native_core):
    """A stone under water glowed through it (22 Dec): the glow target kept the light of everything hidden."""
    from core.settings.default_contract import require_canonical_default
    from rendering.quick.visualizer.native_capture import CaptureIdentity
    from tools._native_snapshot_capture import open_capture
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from ui.studio.waveform_adapter import WaveformStudioEvaluator

    extent = tuple(float(v) for v in _SIZE)
    base = {**dict(require_canonical_default("widgets.spotify_visualizer")), **{_P+k: v for k, v in _SCENE.items()}}
    evaluator = WaveformStudioEvaluator()
    evaluator.set_viewport_extent(extent)
    presentation = studio_presentation("waveform_ribbon", extent, extent, (), dpr=1.)
    capture, pictures = open_capture(*_SIZE), []
    try:
        for at, change in enumerate(((.5, 0.), (.5, 1.), (1., 0.), (1., 1.))):
            settings = {**base, _P+"floor_puddles": change[0], _P+"floor_stones": change[1], _P+"floor_stone_size": .6}
            frame = evaluator.evaluate(6., settings, revision=at+1)
            picture = capture.capture(studio_snapshot(frame, presentation, at+1), CaptureIdentity("waveform_ribbon"),
                                      _SIZE, dpr=1.)
            pictures.append(np.asarray(picture, float)[..., :3].reshape(_SIZE[1], _SIZE[0], 3))
    finally:
        capture.close()
    among, under = (np.abs(pictures[i+1]-pictures[i]).max(axis=-1).mean() for i in (0, 2))
    assert among > 4. and under < .1*among, (among, under)       # with the water over them they are gone, light and all
