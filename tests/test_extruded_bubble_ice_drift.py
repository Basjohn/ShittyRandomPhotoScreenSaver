"""Drift in Extruded Bubble's ice (N6.8): the lumps, their dust and the finest bubbles are never stored, so what Drift has done to
them is summed once for all (``DriftCourse``); and what lies behind a bubble lies along the way Drift took it.
"""
from __future__ import annotations

import math
import os

import numpy as np
import pytest

from tests.test_extruded_bubble_ice import _MODULE, _SIZE, drawings, drawn  # noqa: F401  (the fixtures)
from widgets.spotify_visualizer import extruded_bubble_drift as drift
from widgets.spotify_visualizer.extruded_bubble_geometry import stream_basis

_STREAM = tuple(v / math.sqrt(1.0 + 0.4 * 0.4) for v in (1.0, 0.4, 0.0))


def _flow(seconds, kind, amount=1.8, speed=2.0, course=None, bodies=(), dt=1 / 60):
    """The course after so long, and where the field itself, asked step by step, took each body (phase, across, deep) since it
    set out ``begins`` seconds in: rows of (across, deep)."""
    made = course or drift.DriftCourse()
    across, deep = stream_basis(_STREAM)
    at = [np.array(across) * a + np.array(deep) * d for _phase, a, d, _begins in bodies]
    for step in range(round(seconds / dt)):
        t = 0.7 * step * dt
        loud = amount * (0.6 + 0.4 * math.sin(0.9 * step * dt))            # the music never holds still
        made.advance(dt, made.reached + speed * dt, t, kind, loud)
        for k, (phase, _a, _d, begins) in enumerate(bodies):
            if step * dt >= begins:
                at[k] = at[k] + dt * np.array(drift.velocity(kind, at[k], phase, t, _STREAM, across, deep, (0.0, 0.0, 0.0), loud))
    return made, np.array([(p @ np.array(across), p @ np.array(deep)) for p in at])


@pytest.mark.parametrize("kind", drift.DRIFT_DIRECTIONS)
def test_what_the_course_says_of_a_body_is_where_the_field_took_it(kind):
    bodies = ((0.4, 5.0, -3.0, 0.0), (2.9, -8.0, 4.0, 6.0), (5.5, 2.0, 9.0, 15.0))
    course, went = _flow(22.0, kind, bodies=bodies)
    for (phase, a, d, begins), place in zip(bodies, went):
        sums = course.at(course.reached) - course.at(2.0 * begins)
        said = np.array([a, d]) + np.array(drift.carried(sums, phase, a, d))
        moved = np.linalg.norm(place - (a, d))
        assert moved > 0.03 and np.linalg.norm(said - place) < 0.06 * moved + 0.003, (kind, said, place)


def test_the_course_forgets_only_what_no_lump_asks_and_no_number_of_it_grows():
    """A lump that set out long ago is where it was a moment ago, and a day of it is as fine for the shader as a minute."""
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import _lumps_of

    _along, _side, _deep, whole, pace, *_rest = _lumps_of((18.0, 8.0, 18.0))          # the longest way through the water
    slowest = 1.0 / pace.min()
    assert slowest < drift.COURSE_STEP * (drift.COURSE_PLACES - 2)
    course, _none = _flow(60.0, "right")
    then = course.reached - 60.0
    before = course.at(then)
    _flow(5.0, "right", course=course)
    assert course.at(then) == pytest.approx(before, abs=1e-9)
    course.advance(3600.0, course.reached + 0.1, 0.0, "right", 5.0)                    # so much has been summed
    _flow(60.0, "right", course=course)
    rows = np.frombuffer(course.rows(), np.float32).reshape(-1, 4)
    assert np.abs(rows[1:]).max() < 100.0 and len(rows) == 1 + 4 * (1 + drift.COURSE_PLACES)


@pytest.mark.parametrize("share, way", [(1.0, 1.0), (0.0, 0.0), (-1.0, -1.0)])
def test_the_lumps_follow_their_own_share_of_drift(share, way):
    from tests.test_extruded_bubble_ice_scene import _voyage
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LumpsUnderWay

    def aside(made, _there):
        lumps = [LumpsUnderWay((18.0, 0.78 * 8.0, 0.0), 1.0, all_of_them=True).at(made._travel, course)[0][0] for course in (None, made._course)]
        return (lumps[1] - lumps[0]) @ np.array(stream_basis((18.0 / math.hypot(18.0, 6.24), 6.24 / math.hypot(18.0, 6.24), 0.0))[0])

    moved = np.array(_voyage(seconds=12.0, seed=5, lumps=0.42, see=aside, every=60, drift=(0.5, 1.0), drift_direction="right", drift_ice=(share, share))[-1])
    if not way:
        assert not moved.any()
    else:
        # Those that had Drift all the way were set out against it, so they stand on both sides of their old ways and go one way.
        assert (np.sign(way) * moved).max() > 0.5 and moved.std() > 0.2


def test_a_scene_without_ice_carries_no_course_and_no_leans():
    from tests.test_extruded_bubble_ice import _parameters
    from widgets.spotify_visualizer.extruded_bubble_frame_runtime import controls_from_parameters
    from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleSimulation, MusicInput

    def told(**changes):
        names = {f"extruded_bubble_{key}": value for key, value in changes.items()}
        controls = controls_from_parameters({**_whole_parameters(_parameters()), **names})
        made = ExtrudedBubbleSimulation(3)
        for _ in range(30):
            shown = made.advance(MusicInput(1 / 60, True, 0.8, (), (0.8, 0.6, 0.4)), controls)
        return shown

    plain, iced = told(soft_tails=0.0), told(ice=True, ice_chunks=[0.2, 0.5], ice_dust=0.5)
    assert plain.ice_course == b"" and plain.leans == ()
    assert iced.ice_course and len(iced.leans) >= 4 * iced.count // 2


def _whole_parameters(read):
    from core.settings.default_contract import require_canonical_default

    return {**dict(require_canonical_default("widgets.spotify_visualizer")), **dict(read)}


@pytest.mark.parametrize("kind", ("left", "right", "diagonal"))
def test_what_lies_behind_a_bubble_lies_along_the_way_it_came(kind):
    """Its dust and its soft tail stood straight down the stream while Drift took the bubble aside, and pointed away from its wake."""
    from tests.test_extruded_bubble_ice_scene import _voyage

    ways, leans = {}, {}

    def see(made, _there):
        for b in made._bubbles:
            if b.cluster < 0 and b.popping < 0:
                ways.setdefault(b.ident, []).append((b.x, b.y, b.z))
                leans[b.ident] = b.lean

    _voyage(seconds=14.0, seed=5, see=see, every=6, drift=(1.0, 1.0), drift_direction=kind, drift_large=(1.0, 1.0), drift_small=(1.0, 1.0), sway=0.0, leans=True, collision_scope="off")
    stream = np.array((18.0, 0.78 * 8.0, 0.0)) / math.hypot(18.0, 6.24)
    off, straight = [], []
    for ident, way in ways.items():
        if len(way) < 30:
            continue
        came = np.array(way[-1]) - np.array(way[-9])                  # about as far as a tail is long
        came /= np.linalg.norm(came)
        for goes, into in ((stream + leans[ident], off), (stream, straight)):
            into.append(math.degrees(math.acos(min(1.0, float(goes / np.linalg.norm(goes) @ came)))))
    assert len(off) > 8 and np.median(off) < 4.5 and max(off) < 10.0, off
    assert np.median(straight) > 2.0 * np.median(off) + 3.0                          # straight down the stream was plainly another way


def test_a_soft_tail_leans_as_its_dust_does():
    from core.constants.extruded_bubble_world import WAKE_PATH, WAKE_SPACING, WAKE_STRIDE
    from rendering.native.extruded_bubble_values import soft_tails

    row = np.zeros((1, WAKE_STRIDE), np.float32)
    row[0, (3, 7)], row[0, 4], row[0, WAKE_SPACING] = 1.0, 7.0, 0.5
    row[0, WAKE_PATH:] = np.outer(np.arange(1, (WAKE_STRIDE - WAKE_PATH) // 3 + 1), (-0.5, 0.0, 0.0)).reshape(-1)
    for leans in ({}, {7.0: (0.0, 0.0, 0.6)}, {9.0: (0.0, 0.0, 0.6)}):
        (tail,) = soft_tails(row, row.copy(), 1.0, (1.0, 0.0, 0.0), leans)
        last = tail[-3:]
        assert last[2] / last[0] == pytest.approx(leans.get(7.0, (0.0, 0.0, 0.0))[2], abs=1e-5)
        assert np.linalg.norm(last) == pytest.approx(np.linalg.norm(row[0, -3:]), rel=1e-4)      # as long as it was


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
@pytest.mark.parametrize("kind", ("right", "wander", "swirl_ccw"))
def test_drawn_a_drifting_lump_is_where_the_bubbles_take_it_to_be(drawn, monkeypatch, kind):
    from widgets.spotify_visualizer import extruded_bubble_ice_lumps as ice
    from tests import test_extruded_bubble_ice_scene as scene

    here, without = [], []
    for seconds in (25.0, 45.0):
        course = drift.DriftCourse()
        for step in range(round(seconds * 30)):
            course.advance(1 / 30, course.reached + 1.7 / 30, 0.6 * step / 30, kind, 12.0 if kind == "wander" else 2.5)
        there, none = (drawn(1.0, None, ice_chunks=(much, much), ice_dust=0.0, travel=course.reached, course=course.rows(), **scene._LUMPS_SCENE) for much in (1.0, 0.0))
        lumps, plain = np.abs(there - none).sum(-1) > 24, ice.LumpsUnderWay.at
        for asked, into in ((course, here), (None, without)):
            monkeypatch.setattr(ice.LumpsUnderWay, "at", lambda self, travel, asked=asked: plain(self, travel, asked))
            for column, row, across, back, _left in scene._lumps_seen(course.reached, 1.0):
                if back > -7.0 or across < 5.0 or not (across < column < _SIZE[0] - across and across < row < _SIZE[1] - across):
                    continue
                r, c, w = round(row), round(column), round(0.4 * across)
                into.append(lumps[r - w:r + w + 1, c - w:c + w + 1].mean())
            monkeypatch.setattr(ice.LumpsUnderWay, "at", plain)
    assert len(here) >= 4 and np.median(here) > 0.9 and np.mean(np.array(here) > 0.4) > 0.8, here
    assert np.median(without) < 0.5, without                                          # and Drift had taken them elsewhere
