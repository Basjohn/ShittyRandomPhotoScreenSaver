"""A bubble that meets the surface goes there from its top down, by a wet edge or softly (N6.8, box 13): which do, when, how far, and
what is drawn."""
from __future__ import annotations

import os
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from core.constants.extruded_bubble_world import WATER_SURFACE_Y, WORLD_HALF
from tests.test_extruded_bubble_exit_authority import _controls, _simulation, _step
from tests.test_extruded_bubble_ice import _MODULE, drawings, drawn  # noqa: F401
from widgets.spotify_visualizer.extruded_bubble_simulation import MusicInput, _Bubble, _Cluster

_RISES = (0.0, -1.0, 0.0, 0.0, 1.0, 0.0)


def _shares(snapshot):
    """How much of each bubble is gone."""
    return snapshot.dissolved[::2]


def _rising(*bubbles, dissolves=True, surface=True, path=_RISES, **changes):
    """These bubbles, step by step until they are gone: (alphas, how much of each has dissolved) a step."""
    sim, _one = _simulation((0.0, 0.0, 0.0))
    sim._bubbles = list(bubbles)
    controls = replace(_controls(surface=surface), stream_path=path, dissolves=dissolves, **changes)
    said = []
    while sim._bubbles and len(said) < 40:
        snapshot = _step(sim, controls)
        said.append((snapshot.bubbles[4::8], _shares(snapshot)))
    return said


def _bubble(ident, *point, **changes):
    return _Bubble(ident, True, *point, 0.4, 0.0, **{"alpha": 1.0, **changes})


def test_an_even_fade_is_what_it_was():
    fades = _rising(_bubble(1, 0.0, WATER_SURFACE_Y + 0.05, 0.0), dissolves=False)
    assert [alphas[0] for alphas, _gone in fades if alphas] == pytest.approx([1.0 - 0.1 * k / 0.9 for k in range(1, 9)])
    assert all(gone == () for _alphas, gone in fades)


@pytest.mark.parametrize("way", [{"dissolves": True}, {"dissolves": False, "fades_down": True}])
def test_what_stands_above_the_surface_is_gone_and_the_edge_runs_on_from_there(way):
    """A large one stood half out of the water for seconds (operator, 27 Dec)."""
    sim, bubble = _simulation((0.0, WATER_SURFACE_Y - 0.1, 0.0))
    bubble.radius = 0.4
    controls = replace(_controls(surface=True), stream_path=_RISES, **way)
    snapshot = _step(sim, controls)
    assert not bubble.leaving and bubble.alpha == 1.0
    assert snapshot.dissolved == pytest.approx([(bubble.visual_radius - 0.1) / (2.0 * bubble.visual_radius), 0.0])
    bubble.y = WATER_SURFACE_Y
    shares = [_shares(snapshot)[0]]
    while sim._bubbles and len(shares) < 40:
        shares += _shares(_step(sim, controls))
    # From the half that is out of the water on, at the pace the whole of it has: no step back, no stand.
    assert shares[1] == pytest.approx(0.5 + 0.1 / 0.9) and all(b > a for a, b in zip(shares, shares[1:])) and len(shares) == 5


@pytest.mark.parametrize("radius, sooner", [(0.4, 1.4), (2.5, 3.5)])
def test_it_leaves_so_far_below_the_surface_by_its_top_and_takes_as_long_as_it_is_told(radius, sooner):
    for how in ({}, {"dissolves": True}, {"fades_down": True}):
        controls = replace(_controls(surface=True), stream_path=_RISES, leaves_below=1.0, surface_seconds=0.45, **how)
        for off, leaves in ((-0.01, False), (0.01, True)):
            sim, bubble = _simulation((0.0, WATER_SURFACE_Y - sooner + off, 0.0))
            bubble.radius = radius
            _step(sim, controls)
            assert bubble.leaving is leaves
        steps = 1
        while sim._bubbles:
            _step(sim, controls)
            steps += 1
        assert steps == 5                                       # 0.45 s in steps of a tenth


@pytest.mark.parametrize("how", ["at a side", "without a surface", "still coming into sight"])
def test_what_leaves_otherwise_fades_as_it_did(how):
    bubble = {"at a side": _bubble(1, WORLD_HALF[0] + 9.0, 0.0, 0.0), "without a surface": _bubble(1, 0.0, WORLD_HALF[1] + 9.0, 0.0),
              "still coming into sight": _bubble(1, 0.0, WATER_SURFACE_Y + 0.05, 0.0, alpha=0.4)}[how]
    said = _rising(bubble, surface=how != "without a surface")
    assert said[0][0] and bubble.leaving and not bubble.dissolves
    assert how == "still coming into sight" or all(gone == () for _alphas, gone in said)       # (that one is cut where the water ends)


def test_going_it_only_goes_however_it_breathes():
    sim, bubble = _simulation((0.0, WATER_SURFACE_Y - 0.001, 0.0))
    bubble.radius = 0.6
    controls, shares = replace(_controls(surface=True), stream_path=_RISES, stream_speed=(0.01, 0.01), fades_down=True, breathing=(0.0, 0.8), surface_seconds=2.0), []
    for step in range(60):
        loud = float(step % 8 < 4)
        snapshot = sim.advance(MusicInput(0.02, True, loud, body_bands=(loud, loud, loud)), controls)
        shares += _shares(snapshot) if bubble.leaving else ()
    assert len(shares) > 40 and all(b > a for a, b in zip(shares, shares[1:]))


def test_the_music_decides_no_bubbles_leave():
    """Swollen three times as large it still waits until its steady top is there."""
    sim, bubble = _simulation((0.0, WATER_SURFACE_Y - 1.5, 0.0))
    bubble.radius = 0.4
    controls = replace(_controls(surface=True), stream_path=_RISES, leaves_below=1.0, breathing=(0.0, 0.5))
    for _ in range(20):
        sim.advance(MusicInput(0.1, True, 1.0, body_bands=(1.0, 1.0, 1.0)), controls)
    assert bubble.visual_radius > 0.8 and not bubble.leaving


def test_a_formation_dissolves_as_one_body():
    high, low = _bubble(1, 0.0, WATER_SURFACE_Y + 0.05, 0.0, cluster=5), _bubble(2, 0.0, WATER_SURFACE_Y - 0.6, 0.0, cluster=5)
    sim, _one = _simulation((0.0, 0.0, 0.0))
    sim._bubbles = [high, low]
    sim._clusters = {5: _Cluster(5, 0.0, WATER_SURFACE_Y - 0.3, 0.0, [1, 2], [(1, 2, (0.0, -1.0, 0.0), 0.8)])}
    high.offset, low.offset = (0.0, 0.35, 0.0), (0.0, -0.3, 0.0)
    snapshot = _step(sim, replace(_controls(surface=True), stream_path=_RISES, dissolves=True))
    assert len(_shares(snapshot)) == 2 and _shares(snapshot)[0] == _shares(snapshot)[1] > 0.0


def _rows(alphas, gone, clusters=(), whole=None, dissolve=True):
    from rendering.gl_programs.extruded_bubble_scene import bubble_instances, cluster_instances
    from rendering.native.extruded_bubble_values import surface_opacity

    joined = {int(slot) for i in range(0, len(clusters), 4) for slot in clusters[i + 1:i + 1 + int(clusters[i])]}
    records = tuple(float(v) for k, alpha in enumerate(alphas) for v in (3.0 * k, 0.0, 0.0, 1.0, alpha, 0.0, k + 1, 5.0 if k in joined else -1.0))
    shells, bodies = bubble_instances(records), cluster_instances(records, clusters)
    return shells, bodies, surface_opacity(SimpleNamespace(
        bubbles=records, clusters=clusters, parameters={"extruded_bubble_dissolve": dissolve},
        dissolved=tuple(float(v) for far, own in zip(gone, whole or (1.0,) * len(gone)) for v in (far, own))), shells, bodies)


def test_a_row_says_how_much_is_gone_and_every_other_row_is_as_it_was():
    from rendering.gl_programs.extruded_bubble_glass_glsl import DISSOLVE_STEPS

    def read(opacity):
        """As the glass reads it: how opaque, how much of it gone."""
        pairs = np.floor(0.5 * np.asarray(opacity, np.float32))
        return np.asarray(opacity, np.float32) - 2.0 * pairs, pairs / DISSOLVE_STEPS

    clusters = (2.0, 1.0, 3.0, -1.0)
    shells, bodies, (drawn_shells, drawn_bodies) = _rows((0.6, 0.25, 0.3, 0.25, 0.0), (0.0, 0.75, 0.7, 0.75, 1.0), clusters)
    opaque, gone = read(drawn_shells[:, 6])
    assert drawn_shells[0].tobytes() == shells[0].tobytes() and len(shells) == 2      # one that fades in is not touched, one that is gone not drawn
    assert opaque[1] == pytest.approx(1.0, abs=1e-3) and gone == pytest.approx([0.0, 0.7], abs=1e-3)
    opaque, gone = read(drawn_bodies[0, 16:18])
    assert opaque == pytest.approx([1.0, 1.0], abs=1e-3) and gone == pytest.approx([0.75, 0.75], abs=1e-3)
    assert np.array_equal(drawn_bodies[:, :16], bodies[:, :16]) and bodies[0, 16] == 0.25               # the fade stays for all else that reads it
    shells, bodies, still = _rows((0.6, 1.0), ())
    assert still[0] is shells and still[1] is bodies
    # What only stands above the surface keeps its own opacity; a soft fade says so by more pairs than a dissolve has.
    _shells, _bodies, (standing, _drawn) = _rows((0.5, 0.5), (0.25, 0.25), whole=(0.0, 1.0), dissolve=False)
    opaque, gone = read(standing[:, 6])
    assert opaque == pytest.approx([0.5, 1.0], abs=1e-3) and gone == pytest.approx([1.25, 1.25], abs=1e-3)


_SCENE = {"dissolve": True, "light_type": "Sunlit Surface", "light_fixed": True, "light_direction": [0.0, 1.0, 0.0, 0.0, -1.0, 0.0]}


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
@pytest.mark.parametrize("ice", [False, True])
@pytest.mark.parametrize("dissolve", [True, False])
def test_drawn_it_goes_from_the_top_to_the_bottom_and_takes_the_whole_time(drawn, ice, dissolve):  # noqa: F811
    how = {**_SCENE, "dissolve": dissolve, "frost": (0.0, 0.8 if ice else 0.0), "ice": ice}
    empty = drawn(1.0, identity=None, **how)
    whole = np.abs(drawn(1.0, **how) - empty).sum(-1) > 14
    rows = np.nonzero(whole.any(1))[0]
    middle = (rows[0] + rows[-1]) // 2
    stands = []
    for gone in (0.05, 0.3, 0.5, 0.7, 0.9):
        there = (np.abs(drawn(1.0, gone=gone, **how) - empty).sum(-1) > 14) & whole
        stands.append((there.sum() / whole.sum(), there[:middle].sum() / whole[:middle].sum(), there[middle:].sum() / whole[middle:].sum()))
    shares = [share for share, _top, _bottom in stands]
    assert shares[0] > 0.9 and shares == sorted(shares, reverse=True) and shares[-1] < 0.25, stands
    assert all(0.03 < a - b < 0.6 for a, b in zip(shares, shares[1:])), stands           # some of it goes all the while (a ball's top is little of it), never all at once
    assert stands[2][2] > stands[2][1] + 0.3, stands                                    # half-way its lower half still stands


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_top_goes_before_all_and_the_ice_a_little_after_the_clear_glass(drawn):  # noqa: F811
    """With the sun low at one side the ice climbs the other: that side stands a little longer, but both go from the top down
    (operator, 27 Dec: "start at the top of their bubbles downward")."""
    how = {**_SCENE, "light_direction": [1.0, 0.6, 0.0, -1.0, -0.6, 0.0], "frost": (0.0, 0.8)}
    empty = drawn(1.0, identity=None, **how)
    whole, left = (np.abs(drawn(1.0, gone=gone, **how) - empty).sum(-1) > 14 for gone in (0.0, 0.6))
    columns = np.nonzero(whole.any(0))[0]
    middle = (columns[0] + columns[-1]) // 2
    away, toward = left[:, :middle].sum() / whole[:, :middle].sum(), left[:, middle:].sum() / whole[:, middle:].sum()
    rows = np.nonzero(whole.any(1))[0]
    middle = (rows[0] + rows[-1]) // 2
    upper, lower = left[:middle].sum() / whole[:middle].sum(), left[middle:].sum() / whole[middle:].sum()
    assert away > toward + 0.03 and lower > upper + 0.3 and lower - upper > 2.0 * (away - toward), (away, toward, upper, lower)


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_formation_opens_at_its_highest_and_ends_at_its_lowest(drawn):  # noqa: F811
    pair = [(0.0, -0.75, 6.0, 0.9, 3), (0.0, 0.75, 6.0, 0.9, 11)]
    how = {**_SCENE, "frost": (0.0, 0.0), "ice": False, "shells": pair, "joined": 1.0}
    empty = drawn(1.0, **{**how, "shells": None, "joined": None, "identity": None})
    whole, left = (np.abs(drawn(1.0, gone=gone, **how) - empty).sum(-1) > 14 for gone in (0.0, 0.5))
    rows = np.nonzero(whole.any(1))[0]
    middle = (rows[0] + rows[-1]) // 2
    upper, lower = left[:middle].sum() / whole[:middle].sum(), left[middle:].sum() / whole[middle:].sum()
    assert upper < 0.35 and lower > 0.6, (upper, lower)
