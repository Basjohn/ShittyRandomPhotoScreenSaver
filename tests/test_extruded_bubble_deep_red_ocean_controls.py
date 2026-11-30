"""The deep red ocean controls (Lit Glass, Stream Lanes, Ember Band, Wake Tint): each reaches the native
pixels when raised and is dormant at 0. Inputs are test-owned (a short simulation run on synthetic music); no preset
values and no pixel goldens. HEAD pixel identity of the accepted presets is recorded evidence
(Extruded_Bubble/Investigation.md section 73), not a golden here."""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from widgets.spotify_visualizer.extruded_bubble_simulation import (
    ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput, gather_toward_stream_axis,
)

PATH = (-1.0, 0.375, 0.15, 1.0, -0.975, -0.15)


def _axis_and_direction(path=PATH):
    from core.constants.extruded_bubble_world import WORLD_HALF
    from core.settings.visualizer_paths import direction_of, world_point
    source, end = np.asarray(world_point(path[:3], WORLD_HALF)), np.asarray(world_point(path[3:], WORLD_HALF))
    return (source + end) / 2, np.asarray(direction_of(path))


def _perpendicular(point, axis, direction):
    rel = np.asarray(point) - axis
    return np.linalg.norm(rel - direction * rel.dot(direction))


def test_stream_lanes_draw_births_toward_the_stream_axis_keeping_their_place_along_it():
    axis, direction = _axis_and_direction()
    point = axis + np.asarray((3.0, 5.0, -7.0))
    for amount in (0.25, 0.5, 1.0):
        gathered = np.asarray(gather_toward_stream_axis(tuple(point), tuple(direction), PATH, amount))
        assert (gathered - axis).dot(direction) == pytest.approx((point - axis).dot(direction))
        assert _perpendicular(gathered, axis, direction) < _perpendicular(point, axis, direction)
    assert gather_toward_stream_axis(tuple(point), tuple(direction), PATH, 0.0) == pytest.approx(tuple(point))


def _run(controls, seconds=6.0, seed=73):
    sim = ExtrudedBubbleSimulation(seed)
    snapshot = None
    for i in range(int(seconds * 60)):
        loud = 0.55 + 0.35 * math.sin(i / 37.0)
        onsets = (("kick", 0.9),) if i % 30 == 0 else ()
        snapshot = sim.advance(MusicInput(1 / 60, True, loud, onsets, (loud, loud * 0.6, loud * 0.3)), controls)
    return snapshot


def test_stream_lanes_zero_leaves_the_population_exactly_as_it_was_and_one_gathers_it():
    plain = ExtrudedBubbleControls(emission_geometry="SCENE", stream_path=PATH, large_count=(8, 8),
                                   mid_count=(30, 30), collision_scope="off")
    assert _run(plain) == _run(dataclasses.replace(plain, stream_lanes=0.0))
    axis, direction = _axis_and_direction()

    def spread(snapshot):
        rows = np.asarray(snapshot.bubbles).reshape(-1, 8)
        return np.median([_perpendicular(row[:3], axis, direction) for row in rows if row[4] > 0.5])
    assert spread(_run(dataclasses.replace(plain, stream_lanes=1.0))) < 0.8 * spread(_run(plain))


