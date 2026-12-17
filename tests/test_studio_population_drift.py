"""Extruded Bubble's Population Drift reaches a preview's picture (R-301).

The microbubbles', snow's and specks' drift is solved by the native core from geometry a stream hands it through an
arena. The screensaver's streams had one; the Studio's viewport and every capture had none, so the core was told of no
drift family and those three controls did nothing there. The settings are frozen test copies, never a preset.
"""
from __future__ import annotations

import numpy as np
import pytest

from tests._visualizer_frozen_settings import frozen_visualizer_settings

PREFIX = "extruded_bubble_"
STILL = {"drift": [1.0, 1.0], "drift_direction": "Right", "drift_chains": [0.0, 0.0], "drift_snow": [0.0, 0.0],
         "drift_specks": [0.0, 0.0]}


def _values(**changes):
    return {**frozen_visualizer_settings("extruded_bubble"),
            **{PREFIX + key: value for key, value in {**STILL, **changes}.items()}}


def _snapshot(evaluator, values, seconds, revision=1):
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    return studio_snapshot(evaluator.evaluate(seconds, values),
                           studio_presentation("extruded_bubble", (480.0, 320.0), None, (), dpr=1.0), revision)


@pytest.fixture
def evaluator():
    from ui.studio.extruded_bubble_adapter import ExtrudedBubbleStudioEvaluator
    made = ExtrudedBubbleStudioEvaluator()
    yield made
    made.release()


def _frames():
    from rendering.quick.visualizer.native_capture import _Frames
    return _Frames()


def _record(frames, snapshot):
    """What the core is told of one offered frame's drift."""
    from core.visualizer_engine.extruded_bubble_native_schema import DRIFT
    frames.offer(snapshot)
    return DRIFT.project(frames.take_for_render().logical)


def _named(fields):
    return {name for name in ("chains", "snow", "specks") if any(fields[f"{name}_geometry_key"])}


def test_a_preview_frame_names_every_drifting_family(evaluator):
    frames = _frames()
    try:
        assert _named(_record(frames, _snapshot(evaluator, _values(), 1.0))) == set()
        assert _named(_record(frames, _snapshot(evaluator, _values(drift_chains=[1.0, 1.0]), 1.1))) == {"chains"}
        every = _values(drift_chains=[1.0, 1.0], drift_snow=[1.0, 1.0], drift_specks=[1.0, 1.0])
        assert _named(_record(frames, _snapshot(evaluator, every, 1.2))) == {"chains", "snow", "specks"}
    finally:
        frames.close()


def test_a_preview_that_starts_over_is_drawn_again_from_fresh(evaluator):
    """Scrubbing back or changing a setting replays the Studio's simulation: its step serials begin again."""
    frames, values = _frames(), _values(drift_chains=[1.0, 1.0])
    try:
        late = _record(frames, _snapshot(evaluator, values, 4.0))
        early = _record(frames, _snapshot(evaluator, values, 1.0))
        assert early["drift_last_step"] < late["drift_last_step"]
        assert _named(early) == {"chains"} and early["chains_epoch"] > late["chains_epoch"]
        assert early["chains_rebase_from_epoch"] == 0
    finally:
        frames.close()


def test_a_second_preview_leaves_the_firsts_drift_alone(evaluator):
    """A tile's or Copy Frame's capture is a stream of its own beside the live preview."""
    from ui.studio.extruded_bubble_adapter import ExtrudedBubbleStudioEvaluator
    live, tile, other = _frames(), _frames(), ExtrudedBubbleStudioEvaluator()
    values = _values(drift_chains=[1.0, 1.0])
    try:
        first = _record(live, _snapshot(evaluator, values, 1.0))
        assert _named(_record(tile, _snapshot(other, values, 2.0))) == {"chains"}
        again = _record(live, _snapshot(evaluator, values, 1.1))
        assert again["chains_epoch"] == first["chains_epoch"], "the live history goes on"
        assert again["chains_geometry_key"] == first["chains_geometry_key"]
    finally:
        live.close()
        tile.close()
        other.release()


def test_a_frame_the_route_never_took_costs_the_last_one_nothing(evaluator):
    """Geometry the core was last told of stays in the arena until a frame after it is taken, however many are offered."""
    from dataclasses import replace

    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from core.visualizer_engine.geometry_arena import key_of_words
    frames, snapshot = _frames(), _snapshot(evaluator, _values(drift_chains=[1.0, 1.0]), 1.0)
    families = snapshot.logical.mode_state.drift_families

    def revised(step):
        state = replace(snapshot.logical.mode_state, drift_families=tuple(
            replace(family, revision=family.revision + step) for family in families))
        return replace(snapshot, logical=replace(snapshot.logical, mode_state=state))

    try:
        told = key_of_words(_record(frames, snapshot)["chains_geometry_key"])
        for step in (1, 2, 3):
            frames.offer(revised(step))
        assert schema.stream_arena(frames.identity(_identity()).runtime_generation).holds(told)
    finally:
        frames.close()


def _identity():
    from rendering.quick.visualizer.native_capture import CaptureIdentity
    return CaptureIdentity("extruded_bubble")


def test_a_closed_preview_leaves_no_arena(evaluator):
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    before = set(schema._ARENAS)
    frames = _frames()
    _record(frames, _snapshot(evaluator, _values(drift_chains=[1.0, 1.0]), 1.0))
    assert set(schema._ARENAS) - before
    frames.close()
    assert set(schema._ARENAS) == before


@pytest.mark.parametrize("family", ["drift_chains", "drift_snow", "drift_specks"])
def test_each_populations_drift_moves_it_in_the_picture(native_core, evaluator, family):
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from ui.studio.native_viewport import StudioVisualizerRoute

    def picture(values):
        capture = NativeFrameCapture(StudioVisualizerRoute)
        try:
            return capture.capture(_snapshot(evaluator, values, 3.0), CaptureIdentity("extruded_bubble"), (480, 320)
                                   ).astype(np.int16)[..., :3]
        finally:
            capture.close()

    still, again, moved = picture(_values()), picture(_values()), picture(_values(**{family: [2.0, 2.0]}))
    assert np.abs(again - still).max() <= 2, "the same settings draw the same picture"
    assert (np.abs(moved - still).max(axis=2) > 12).sum() > 40, f"{family} moved nothing"
