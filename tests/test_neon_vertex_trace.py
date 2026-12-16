"""Neon Lake's Vertex Trace: hits send fronts of a chosen colour through the land's points in a chosen order.

The frame runtime launches and runs the fronts on the logical tick; the vertex stage works out each point's place in the
order. Values here are test-owned, never preset values.
"""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from core.settings.visualizer_mode_settings import Choice, Colour, Slider, require_mode_settings
from rendering.gl_programs.neon_lake_basin_options import BASIN_TRACE_STARTS
from rendering.gl_programs.neon_vertex_trace import TRACE_FRONTS, trace_horizon
from rendering.native import loader
from widgets.spotify_visualizer.shockwave_frame_runtime import ShockwaveGridFrameRuntime, trace_crossing, trace_depth
from widgets.spotify_visualizer.transient_bus import MUSICAL_USUAL_LOUDNESS

_P = "shockwave_grid_vertex_trace"
_KEYS = [_P, _P + "_color", _P + "_start", _P + "_length"]
_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_SIZE = (480, 300)
_LAND = {"shockwave_grid_terrain_reaction_enabled": True, "shockwave_grid_sky_enabled": False,
         "shockwave_grid_sun_enabled": False, "shockwave_grid_crest_color": [255, 0, 0, 255],
         "shockwave_grid_line_color": [255, 0, 0, 255], "shockwave_grid_vertex_color": [255, 0, 0, 255],
         "shockwave_grid_vertex_accent_color": [255, 0, 0, 255], "shockwave_grid_wire_display": "Vertices",
         "shockwave_grid_contour_lines": 0.0, _P: 1.0, _P + "_color": [0, 255, 0, 255], _P + "_length": 0.3}


class _Song:
    """A runtime with the trace on, stepped at 60 Hz: onsets as (time from the start of the stretch, loudness)."""

    def __init__(self, length=0.35):
        self.runtime, self.now, self.serial, self.length = ShockwaveGridFrameRuntime(), 100.0, 0, length
        self.step()

    def step(self, onsets=(), intensity=0.5, playing=True, dt=1.0 / 60.0):
        self.now += dt
        self.runtime.record_onsets(onsets=onsets, now_ts=self.now, playing=playing, passage_intensity=intensity)
        self.last = self.runtime.advance_terrain_reaction(
            (), now_ts=self.now, playing=playing, identity=(1, 2, 3), source_identity=(2, 3), attack=0.3, release=1.0,
            motion_speed=0.5, trace=self.length, passage_intensity=intensity)
        return self.last.trace

    def play(self, seconds, hits=(), *, intensity=0.5, playing=True):
        start, pending, seen = self.now, sorted(hits), []
        while self.now - start < seconds - 1e-9:
            onsets = []
            while pending and start + pending[0][0] <= self.now + 1.0 / 60.0:
                when, loudness = pending.pop(0)
                self.serial += 1
                onsets.append(SimpleNamespace(serial=self.serial, timestamp=start + when, loudness=loudness,
                                              magnitude=1.0, presence=1.0, kind="kick"))
            seen.append(self.step(onsets, intensity, playing))
        return seen


def _launches(seen) -> int:
    """How often the newest front is a new one: its place goes back."""
    heads = [fronts[0][0] if fronts else None for fronts in seen]
    return sum(now is not None and (before is None or now < before) for before, now in zip([None, *heads], heads))


def test_settings_and_studio_offer_the_trace():
    from ui.studio.shockwave_grid_adapter import build_schema

    spec = require_mode_settings("shockwave_grid")
    amount, colour, start, length = (spec.control(key) for key in _KEYS)
    assert isinstance(amount, Slider) and (amount.low, amount.high) == (0.0, 1.0)
    assert isinstance(colour, Colour) and isinstance(start, Choice) and isinstance(length, Slider)
    assert tuple(start.choices) == tuple(BASIN_TRACE_STARTS)
    assert {entry.bucket for entry in (amount, colour, start, length)} == {"reaction"}
    assert set(_KEYS) <= {prop.id for prop in build_schema().properties}


def test_a_hit_that_stands_out_sends_one_front_that_runs_through_and_leaves():
    song = _Song()
    assert not any(song.play(1.0))                                       # a passage without hits sends none
    assert _launches(song.play(0.5, [(0.1, 0.25 * MUSICAL_USUAL_LOUDNESS)])) == 0   # nor does a faint one
    seen = song.play(6.0, [(0.1, 1.5 * MUSICAL_USUAL_LOUDNESS)])
    heads = [fronts[0][0] for fronts in seen if fronts]
    assert _launches(seen) == 1 and heads == sorted(heads)
    assert heads[0] < 0.0 and heads[-1] > 1.0 and not seen[-1]           # from before the first point to past the last
    depths = {fronts[0][1] for fronts in seen if fronts}
    assert len(depths) == 1 and 0.0 < depths.pop() < 1.0


def test_louder_music_runs_faster_and_deeper_and_neither_reaches_its_limit():
    levels = np.linspace(0.0, 1.0, 11)
    crossing, depth = [trace_crossing(v) for v in levels], [trace_depth(v) for v in levels]
    assert crossing == sorted(crossing, reverse=True) and depth == sorted(depth)
    assert min(abs(np.diff(crossing))) > 0.0 and min(np.diff(depth)) > 0.0   # still moving at the loudest
    assert crossing[-1] > 0.8 and depth[-1] < 1.0


def test_dense_loud_music_keeps_launching_within_the_fronts_there_are():
    song = _Song(length=1.0)
    thirds = [_launches(song.play(10.0, [(0.1 * k, 2.0 * MUSICAL_USUAL_LOUDNESS) for k in range(100)], intensity=1.0))
              for _third in range(3)]
    assert min(thirds) >= 20 and max(thirds) - min(thirds) <= 2          # a long loud stretch starves nothing
    assert len(song.last.trace) <= TRACE_FRONTS


def test_a_stopped_song_lets_its_fronts_finish_and_sends_no_more():
    song = _Song()
    assert song.play(0.4, [(0.1, 2.0 * MUSICAL_USUAL_LOUDNESS)])[-1]
    seen = song.play(6.0, [(1.0, 2.0 * MUSICAL_USUAL_LOUDNESS)], playing=False)
    assert seen[0] and _launches(seen[1:]) <= 1 and not seen[-1]
    assert song.last.pending is False                                    # and the clock may rest


def test_off_collects_nothing_and_starts_from_rest():
    song = _Song()
    song.play(0.4, [(0.1, 2.0 * MUSICAL_USUAL_LOUDNESS)])
    song.length = 0.0
    assert not any(song.play(0.5, [(0.1, 2.0 * MUSICAL_USUAL_LOUDNESS)]))
    assert song.runtime._trace_onset == 0.0 and not song.runtime._trace_on


def test_the_horizon_is_where_the_curving_ground_ends_not_the_flat_plane():
    from rendering.gl_programs.neon_lake_basin_program import orbit_view

    low = trace_horizon(orbit_view(0.0, 0.15), 2.1)
    high = trace_horizon(orbit_view(0.0, 0.5), 2.1)
    assert -1.0 < high <= 1.0 and high > low                             # looking down, the horizon climbs the card


def test_the_lake_s_middle_is_where_its_water_lies():
    from rendering.native.shockwave_grid_values import _ground_facts

    size = 33
    cells = np.ones((size, size, 4), np.float32)
    cells[20:28, 4:12, 0] = 0.0                                          # water toward one corner
    land = {"data": cells.tobytes(), "size": size, "grid": (0.0, 0.0, 1.0)}
    u, v = _ground_facts(land)[1]
    assert u == pytest.approx(7.5 / 32.0) and v == pytest.approx(23.5 / 32.0)
    assert _ground_facts({**land, "data": np.ones((size, size, 4), np.float32).tobytes()})[1] == (0.5, 0.5)


@pytest.fixture(scope="module")
def drawn(native_core):
    from tests.test_neon_lake_renderer import _snapshot
    from tools.neon_lake_capture import _draw, open_capture

    if not (os.name == "nt" and _MODULE.is_file()):
        pytest.skip("the native core module is not built here")
    capture = open_capture(_SIZE, 1.0)

    def draw(fronts, **changes):
        snapshot = _snapshot(**{**_LAND, **changes})
        state = replace(snapshot.logical.mode_state, terrain_trace=tuple(fronts))
        rgba = _draw(capture, replace(snapshot, logical=replace(snapshot.logical, mode_state=state)), *_SIZE, _SIZE)
        return np.asarray(rgba).astype(int)

    yield draw
    capture.close()


def _green(drawn, start, head, **changes):
    """How much green the front adds, by pixel."""
    changes = {_P + "_start": start, **changes}
    return np.clip(drawn([(head, 0.9)], **changes)[..., 1] - drawn([], **changes)[..., 1], 0, None)


def _middle(light, axis) -> float:
    """The light's centre along an axis of the card, 0..1 (0 left or top)."""
    along = light.sum(axis=1 - axis)
    return float((along * np.linspace(0.0, 1.0, len(along))).sum() / along.sum())


@pytest.mark.qt
def test_each_start_runs_the_way_it_says(drawn):
    def run(start, axis):
        return _middle(_green(drawn, start, 0.3), axis), _middle(_green(drawn, start, 0.8), axis)

    early, late = run("Left To Right", 1)
    assert late > early + 0.2
    early, late = run("Back To Front", 0)
    assert late > early + 0.05                                           # down the card, toward the eye
    early, late = run("Front To Back", 0)
    assert late < early - 0.05
    # Center Out spreads; Random lights points all over the land at once.
    near, far = _green(drawn, "Center Out", 0.25), _green(drawn, "Center Out", 0.75)
    assert far[:, : _SIZE[0] // 8].sum() > near[:, : _SIZE[0] // 8].sum()
    scattered = _green(drawn, "Random", 0.5).sum(axis=0).reshape(8, -1).sum(axis=1)
    assert (scattered > 0.05 * scattered.sum()).sum() >= 6


@pytest.mark.qt
def test_the_colour_goes_as_deep_as_the_front_and_the_amount_say_and_zero_draws_nothing(drawn):
    faint, deep = drawn([(0.6, 0.3)]), drawn([(0.6, 0.9)])
    rest, off = drawn([]), drawn([(0.6, 0.9)], **{_P: 0.0})
    assert rest[..., 1].mean() < faint[..., 1].mean() < deep[..., 1].mean()
    assert np.percentile(deep[..., 1] - rest[..., 1], 99) > 30
    assert np.abs(off - rest).max() <= 2 and np.abs(drawn([(0.6, 0.9)], **{_P: 0.5}) - deep).max() > 30


def test_the_capture_runs_the_trace_alone_and_reads_no_level_and_no_spectrum(monkeypatch):
    from tests.test_neon_terrain_forms import _capture
    from tests.test_neon_terrain_reaction import _reaction_parameters

    parameters = _reaction_parameters(shockwave_grid_terrain_peaks=0.0, shockwave_grid_terrain_pulses=0.0,
                                      shockwave_grid_terrain_reaction_strength=0.0, shockwave_grid_vertex_trace=0.5)
    capture, widget, engine, context, runtime, _reads, _spectrum, _controller = _capture(parameters, monkeypatch)
    engine.get_musical_level = lambda: pytest.fail("the trace must not read the loudness / presence level")
    engine.get_pre_agc_analysis_spectrum = lambda: pytest.fail("the trace must not read the spectrum")
    frame, _extra = capture._capture_shockwave_grid(widget, engine, context(10.0))
    assert runtime._trace_on and frame.terrain_trace == () and frame.terrain_bands == (0.0,) * 5
    runtime._trace_onset = 1.0                                           # an onset that stands out was taken
    frame, extra = capture._capture_shockwave_grid(widget, engine, context(10.1))
    assert len(frame.terrain_trace) == 1 and extra["_quick_mode_changed"] and runtime.terrain_reaction_pending
    with pytest.raises(ValueError):
        replace(frame, terrain_trace=((0.1, 0.5),) * (TRACE_FRONTS + 1))
    parameters.update(shockwave_grid_terrain_reaction_enabled=False)
    frame, _extra = capture._capture_shockwave_grid(widget, engine, context(10.2))
    assert frame.terrain_trace == () and not runtime._trace_on
