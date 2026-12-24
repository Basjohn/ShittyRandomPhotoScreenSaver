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
from widgets.spotify_visualizer.heard_music import VOICE_BAND, music_drive_target
from widgets.spotify_visualizer.raw_audio_scale import analysis_band_centres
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

    def step(self, onsets=(), intensity=0.5, playing=True, dt=1.0 / 60.0, drive=0.6):
        self.now += dt
        self.runtime.record_onsets(onsets=onsets, now_ts=self.now, playing=playing, passage_intensity=intensity)
        self.last = self.runtime.advance_terrain_reaction(
            (), now_ts=self.now, playing=playing, identity=(1, 2, 3), source_identity=(2, 3), attack=0.3, release=1.0,
            motion_speed=0.5, trace=self.length, passage_intensity=intensity, music_drive=drive)
        return self.last.trace

    def play(self, seconds, hits=(), *, intensity=0.5, playing=True, drive=0.6):
        start, pending, seen = self.now, sorted(hits), []
        while self.now - start < seconds - 1e-9:
            onsets = []
            while pending and start + pending[0][0] <= self.now + 1.0 / 60.0:
                when, loudness = pending.pop(0)
                self.serial += 1
                onsets.append(SimpleNamespace(serial=self.serial, timestamp=start + when, loudness=loudness,
                                              magnitude=1.0, presence=1.0, kind="kick"))
            seen.append(self.step(onsets, intensity, playing, drive=drive))
        return seen


def _voice(level: float, bins: int = 128, count: int = 35) -> tuple[float, ...]:
    """An analysis spectrum of ``count`` bands over ``bins`` whose voice-range bands (and nothing else) hold ``level``."""
    return tuple(level if VOICE_BAND[0] <= centre <= VOICE_BAND[1] else 0.0
                 for centre in analysis_band_centres(count, bins))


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


def test_the_voice_sets_the_pace_from_a_crawl_to_a_race_and_harder_hits_go_deeper():
    levels = np.linspace(0.0, 1.0, 11)
    crossing, depth = [trace_crossing(v) for v in levels], [trace_depth(v) for v in levels]
    assert crossing == sorted(crossing, reverse=True) and depth == sorted(depth)
    assert crossing[0] > 12.0 and crossing[-1] < 1.5                     # a crawl on no voice, a race on a full one
    ratios = np.asarray(crossing[1:]) / np.asarray(crossing[:-1])
    assert np.ptp(ratios) < 1e-9                                         # every step of the drive, the same share
    assert min(np.diff(depth)) > 0.0 and depth[-1] < 1.0


def test_the_music_drive_reads_the_voice_on_a_fixed_scale_and_never_pins():
    loud = MUSICAL_USUAL_LOUDNESS
    lanes = np.linspace(0.0, 8.0, 33)
    drive = [music_drive_target(_voice(lane), 128, loud) for lane in lanes]
    assert drive[0] == 0.0 and drive == sorted(drive)
    assert drive[-1] < 1.0                                               # never at 1
    assert music_drive_target(_voice(4.0), 128, loud) - music_drive_target(_voice(3.2), 128, loud) > 1e-3
    middle = music_drive_target(_voice(2.0), 128, loud)
    assert 0.3 < middle < 0.7                                            # an ordinary voice sits mid-range
    assert music_drive_target(_voice(6.0), 128, 0.0) == 0.0              # near-silence drives nothing
    assert music_drive_target((), 128, loud) == 0.0
    # The voice is a range of frequencies, not a share of the bands: other bands move nothing, at any block.
    for bins in (128, 256, 512):
        outside = tuple(0.0 if VOICE_BAND[0] <= centre <= VOICE_BAND[1] else 9.0
                        for centre in analysis_band_centres(35, bins))
        assert music_drive_target(outside, bins, loud) == 0.0 < music_drive_target(_voice(2.0, bins), bins, loud)
    # A longer block reads the same voice a little higher (median 2.08 at 512 samples, 1.94 at 256, nine recordings);
    # the drive reads it at the reference block.
    assert abs(music_drive_target(_voice(2.08, 256), 256, loud) - music_drive_target(_voice(1.94), 128, loud)) < 0.03


def test_the_drive_follows_the_voice_now_and_learns_nothing_from_before():
    runtime = ShockwaveGridFrameRuntime()
    now = 100.0
    for target, seconds in ((0.9, 10.0), (0.3, 10.0)):
        for _ in range(int(seconds * 60)):
            now += 1.0 / 60.0
            drive = runtime.advance_music_drive(target, now_ts=now)
    fresh = ShockwaveGridFrameRuntime()
    for k in range(600):
        settled = fresh.advance_music_drive(0.3, now_ts=100.0 + k / 60.0)
    assert drive == pytest.approx(0.3, abs=1e-3) and settled == pytest.approx(drive, abs=1e-3)
    rises = [runtime.advance_music_drive(1.0, now_ts=now + k / 60.0) for k in range(1, 61)]
    assert rises == sorted(rises) and rises[-1] > 0.9                    # a louder voice is met within a second
    assert runtime.advance_music_drive(0.5, now_ts=now - 5.0) == 0.0     # a clock that went back starts from rest
    with pytest.raises(ValueError):
        runtime.advance_music_drive(1.2, now_ts=now)


def test_every_front_slows_and_races_with_the_voice():
    song = _Song(length=1.0)
    song.play(1.2, [(0.1, 2.0 * MUSICAL_USUAL_LOUDNESS), (0.9, 2.0 * MUSICAL_USUAL_LOUDNESS)], drive=1.0)
    assert len(song.last.trace) == 2
    paces = []
    for drive in (1.0, 0.0, 1.0):
        before = song.last.trace
        after = song.step(drive=drive)
        steps = [now - then for (now, _), (then, _) in zip(after, before)]
        assert steps[0] == pytest.approx(steps[1]) and steps[0] > 0.0     # all at one pace, and a crawl still moves
        paces.append(steps[0])
    assert paces[1] < paces[0] / 10.0 and paces[2] == pytest.approx(paces[0])


def test_launches_wait_for_the_newest_front_and_a_long_loud_stretch_starves_nothing():
    hits = [(0.1 * k, 2.0 * MUSICAL_USUAL_LOUDNESS) for k in range(100)]
    song = _Song(length=1.0)
    thirds = [_launches(song.play(10.0, hits, intensity=1.0, drive=1.0)) for _third in range(3)]
    assert min(thirds) >= 15 and max(thirds) - min(thirds) <= 2
    assert len(song.last.trace) <= TRACE_FRONTS
    crawl = _Song(length=1.0)
    assert _launches(crawl.play(10.0, hits, intensity=1.0, drive=0.0)) <= 3   # a soft voice spaces them far apart


def test_a_stopped_song_lets_its_fronts_finish_at_their_pace_and_sends_no_more():
    song = _Song()
    assert song.play(0.4, [(0.1, 2.0 * MUSICAL_USUAL_LOUDNESS)], drive=0.6)[-1]
    seen = song.play(6.0, [(1.0, 2.0 * MUSICAL_USUAL_LOUDNESS)], playing=False, drive=0.0)
    assert seen[0] and _launches(seen) == 1 and not seen[-1]             # the pace it had, not the silence's crawl
    assert song.last.pending is False                                    # and the clock may rest


def test_the_analysis_bands_are_the_dsp_s_own_and_sit_at_their_frequencies():
    """One owner of the banding (``bar_computation`` measures with it), and its centres where the FFT puts them."""
    from widgets.spotify_visualizer.raw_audio_scale import ANALYSIS_SAMPLE_RATE, analysis_band_edges

    for count, bins in ((35, 128), (33, 256), (40, 1024), (64, 512)):
        old = np.logspace(np.log10(1), np.log10(bins), count + 1, dtype="float32").astype("int32")
        edges = analysis_band_edges(count, bins)
        assert edges.dtype == old.dtype and list(edges) == list(old)
        freqs = np.fft.rfftfreq(2 * bins, 1.0 / ANALYSIS_SAMPLE_RATE)   # magnitude index i is the FFT's bin i + 1
        for band, centre in enumerate(analysis_band_centres(count, bins)):
            start, end = int(edges[band]), max(int(edges[band + 1]), int(edges[band]) + 1)
            assert centre == pytest.approx(0.5 * (freqs[start + 1] + freqs[end]))


def test_the_sky_drifts_up_to_a_third_faster_with_the_music_and_never_slower():
    runtime = ShockwaveGridFrameRuntime()
    assert runtime.advance_sky_drift(5.0, 0.0) == 5.0                    # it starts where the animation clock is
    assert runtime.advance_sky_drift(6.0, 0.0) == pytest.approx(6.0)     # silence: the authored drift
    assert runtime.advance_sky_drift(7.0, 1.0) == pytest.approx(7.3)     # full drive: 30 % faster
    assert runtime.advance_sky_drift(8.0, 0.5) == pytest.approx(8.45)
    assert runtime.advance_sky_drift(8.0, 1.0) == pytest.approx(8.45)    # no animation time, no drift
    assert runtime.advance_sky_drift(1.0, 1.0) == 1.0                    # a clock that went back: followed there
    runtime.advance_sky_drift(2.0, 1.0)
    runtime.advance_music_drive(0.5, now_ts=50.0)
    runtime.advance_music_drive(0.5, now_ts=40.0)                        # the capture clock went back
    assert runtime.advance_sky_drift(3.0, 0.0) == pytest.approx(2.3 + 1.0)    # the sky keeps its course, no jump


def test_the_clouds_and_the_nebula_drift_on_their_own_clock():
    from rendering.quick.visualizer.implementations import shockwave_grid as ng
    from rendering.quick.visualizer.implementations.shockwave_grid import NEBULA_STREAM
    from rendering.gl_programs.steady_clock import steady
    from tests.test_neon_lake_renderer import _snapshot as preview

    snapshot = preview(**{"shockwave_grid_sky_enabled": True, "shockwave_grid_volumetric_clouds": True,
                          "shockwave_grid_cloud_drift": 0.5, "shockwave_grid_nebula_enabled": True,
                          "shockwave_grid_nebula_drift": 0.5})
    from rendering.native import shockwave_grid_values as values_owner

    parameters = snapshot.logical.mode_state.parameters
    terms = values_owner.frame_terms(snapshot.logical, values_owner.drawn_geometry(snapshot.presentation))
    bound = [{}, {}]
    for values, drift in zip(bound, (5.0, 7.0)):
        ng.bind_celestial(values, parameters, terms["half_width"], 5.0, terms["view"], drift)
    assert [values["uSkyClock"] for values in bound] == [steady(5.0), steady(7.0)]
    assert bound[1]["uCloudDrift"] == bound[0]["uCloudDrift"] and bound[0]["uCloudDrift"][0] > 0.0      # how fast, not how far
    assert bound[1]["uNebulaDrift"] == bound[0]["uNebulaDrift"] == pytest.approx(NEBULA_STREAM * 0.5)
    assert bound[1]["uBodyPosition"] == bound[0]["uBodyPosition"]       # the Sun / Moon keeps the animation clock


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


def test_the_capture_reads_the_voice_only_while_the_trace_or_a_drifting_sky_runs(monkeypatch):
    from tests.test_neon_terrain_forms import _capture
    from tests.test_neon_terrain_reaction import _reaction_parameters

    parameters = _reaction_parameters(shockwave_grid_terrain_peaks=0.0, shockwave_grid_terrain_pulses=0.0,
                                      shockwave_grid_terrain_reaction_strength=0.0, shockwave_grid_vertex_trace=0.5)
    capture, widget, engine, context, runtime, _reads, _spectrum, _controller = _capture(parameters, monkeypatch)
    engine.get_musical_level = lambda: (MUSICAL_USUAL_LOUDNESS, 1.0)
    engine.get_pre_agc_analysis_spectrum = lambda: _voice(2.8)
    engine.get_analysis_fft_bins = lambda: 128
    frame, _extra = capture._capture_shockwave_grid(widget, engine, context(10.0))
    assert runtime._trace_on and frame.terrain_trace == () and frame.terrain_bands == (0.0,) * 5
    runtime._trace_onset = 1.0                                           # an onset that stands out was taken
    frame, extra = capture._capture_shockwave_grid(widget, engine, context(10.1))
    assert len(frame.terrain_trace) == 1 and extra["_quick_mode_changed"] and runtime.terrain_reaction_pending
    assert runtime._music_drive > 0.0                                    # the voice is driving it
    with pytest.raises(ValueError):
        replace(frame, terrain_trace=((0.1, 0.5),) * (TRACE_FRONTS + 1))
    with pytest.raises(ValueError):
        replace(frame, sky_drift_time=-1.0)
    # The trace off and the sky drifting: the voice still drives the sky's clock past the animation clock.
    parameters.update(shockwave_grid_vertex_trace=0.0, shockwave_grid_sky_enabled=True,
                      shockwave_grid_volumetric_clouds=True, shockwave_grid_cloud_drift=0.5,
                      shockwave_grid_nebula_enabled=False, shockwave_grid_nebula_drift=0.0)
    for k in range(1, 121):
        frame, _extra = capture._capture_shockwave_grid(widget, engine, context(10.1 + k / 60.0))
    assert frame.sky_drift_time > frame.animation_time > 0.0 and not runtime._trace_on
    parameters.update(shockwave_grid_sky_enabled=False, shockwave_grid_vertex_trace=0.5,
                      shockwave_grid_terrain_reaction_enabled=False)   # the trace off and the sky still: no reads
    engine.get_musical_level = lambda: pytest.fail("nothing that runs needs the level")
    engine.get_pre_agc_analysis_spectrum = lambda: pytest.fail("nothing that runs needs the spectrum")
    frame, _extra = capture._capture_shockwave_grid(widget, engine, context(10.2))
    assert frame.terrain_trace == () and not runtime._trace_on
