"""Offline response floors across the real authored tick and Quick snapshot seam."""
from __future__ import annotations

import json
import shutil
import struct
from types import SimpleNamespace

import pytest

from tools.visualizer_replay.driver import FIXTURES, MODES, load_clips, mode_output, replay_clip
from tests._visualizer_frozen_settings import frozen_visualizer_settings
from tools.visualizer_replay.engine import ReplayBeatEngine
from tools.visualizer_replay.floors import REFERENCE, check_floors

CASES = tuple(json.loads(REFERENCE.read_text(encoding="utf-8"))["cases"])
# The replay driver retires its own engine immediately; ensure a Qt app exists
# even when this file is run by itself in the isolated destination profile.
pytestmark = pytest.mark.usefixtures("qt_app")


@pytest.fixture(scope="module")
def clips():
    return load_clips()


@pytest.mark.parametrize("case", CASES)
def test_current_reactivity_passes_fixed_floors(clips, case):
    fixture, mode = case.split("__")
    result = replay_clip(clips[fixture], mode, settings=frozen_visualizer_settings)
    assert len(result["metrics"]) == 32
    assert len(result["logical_series"]) == len(clips[fixture].frames)
    check_floors(result, case)


@pytest.mark.parametrize("mode", MODES)
def test_presentation_stalls_cannot_change_authored_series(clips, mode):
    ordinary = replay_clip(clips["beats_120_bpm"], mode, settings=frozen_visualizer_settings)
    stalled = replay_clip(clips["beats_120_bpm"], mode, present_every=7, settings=frozen_visualizer_settings)
    assert ordinary["logical_series"] == stalled["logical_series"]
    assert ordinary["metrics"] == stalled["metrics"]
    assert len(stalled["presentation_trace"]) < len(ordinary["presentation_trace"])


def test_fixture_integrity_rejects_tampering(tmp_path):
    target = tmp_path / "fixtures"
    shutil.copytree(FIXTURES, target)
    path = target / "silence.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="fixture integrity mismatch: silence"):
        load_clips(target)


def test_silent_bar_regression_fails_floor_at_engine_consumer(clips, monkeypatch):
    monkeypatch.setattr(ReplayBeatEngine, "get_smoothed_bars", lambda self: [0.0] * self._bar_count)
    result = replay_clip(clips["beats_120_bpm"], "spectrum", settings=frozen_visualizer_settings)
    with pytest.raises(AssertionError, match="below floor"):
        check_floors(result, "beats_120_bpm__spectrum")


def test_frozen_devcurve_runtime_fails_own_output_floor(clips, monkeypatch):
    from widgets.spotify_visualizer.devcurve_frame_runtime import DevCurveFrameRuntime

    advance = DevCurveFrameRuntime.advance
    def freeze_after_first(self, **kwargs):
        if self.latest.curves:
            return self.latest
        return advance(self, **kwargs)
    monkeypatch.setattr(DevCurveFrameRuntime, "advance", freeze_after_first)
    result = replay_clip(clips["beats_120_bpm"], "devcurve", settings=frozen_visualizer_settings)
    assert result["metrics"]["bar_peak"] > 0.5
    with pytest.raises(AssertionError, match="output_flux=.*below floor"):
        check_floors(result, "beats_120_bpm__devcurve")


def _held(clip, seconds=8.0):
    """The clip's last frame held on at its own cadence: DevCurve's body is slow by design (two stages of 0.45
    and 0.8 s), so the shipped 0.5-2 s fixtures only ever see its cold start."""
    from dataclasses import replace

    from widgets.spotify_visualizer.feature_frame import FeatureClip

    step = clip.frames[1].timestamp_us - clip.frames[0].timestamp_us
    count = int(seconds * 1_000_000 / step)
    last = len(clip.frames) - 1
    frames = tuple(replace(clip.frames[min(i, last)], timestamp_us=i * step) for i in range(count))
    return FeatureClip(clip.name, frames), step


def _flux_per_second(result, step_us, first_s, last_s):
    from tools.visualizer_replay.driver import mode_output

    vectors = [mode_output(frame) for frame in result["logical_series"]]
    first, last = int(first_s * 1e6 / step_us), int(last_s * 1e6 / step_us)
    flux = sum(sum(abs(a - b) for a, b in zip(left, right))
               for left, right in zip(vectors[first:last], vectors[first + 1:last + 1]))
    return flux / (last_s - first_s)


def _idle_result(clips):
    clip, _ = _held(clips["silence"])
    return replay_clip(clip, "devcurve", settings=frozen_visualizer_settings)


def _assert_settled_field_alive(result, idle, step):
    settled_rate = _flux_per_second(result, step, 6.0, 8.0)
    assert settled_rate > 100.0 * _flux_per_second(idle, step, 6.0, 8.0), "settled field no livelier than the idle wave"


@pytest.mark.parametrize("fixture", ["sudden_volume_step", "sustained_bass", "broadband_noise"])
def test_devcurve_held_input_keeps_moving_the_field_after_its_slow_body_settles(clips, fixture):
    """DevCurve's floors measure the shipped fixtures' first second, where the slow body is still rising (that is
    why their output_flux floors sit well under the pre-rework values). The settled field must still be alive:
    the same input held for 8 s moves the curves far more in its last 2 s than the idle wave does."""
    clip, step = _held(clips[fixture])
    settled = replay_clip(clip, "devcurve", settings=frozen_visualizer_settings)
    _assert_settled_field_alive(settled, _idle_result(clips), step)


def test_frozen_devcurve_runtime_fails_the_held_settled_response(clips, monkeypatch):
    from widgets.spotify_visualizer.devcurve_frame_runtime import DevCurveFrameRuntime

    advance = DevCurveFrameRuntime.advance

    def freeze_after_first(self, **kwargs):
        return self.latest if self.latest.curves else advance(self, **kwargs)

    monkeypatch.setattr(DevCurveFrameRuntime, "advance", freeze_after_first)
    clip, step = _held(clips["sustained_bass"])
    result = replay_clip(clip, "devcurve", settings=frozen_visualizer_settings)
    assert _flux_per_second(result, step, 6.0, 8.0) < 1e-6
    with pytest.raises(AssertionError, match="no livelier than the idle wave"):
        _assert_settled_field_alive(result, _idle_result(clips), step)


def test_oscilloscope_output_reads_live_trace_and_beam_reactions():
    from widgets.spotify_visualizer.render_state import OscilloscopeFrame

    # Test-owned traces: the first is afterglow, the last is the live beam.
    state = OscilloscopeFrame(
        points=struct.pack("<12f", -1.0, 9.0, 0.0, 8.0, 1.0, 7.0,
                           -1.0, -0.25, 0.0, 0.5, 1.0, 0.75),
        trace_alphas=(0.4, 1.0), flare=0.3, drive=0.6, tone=0.9,
        animation_time=12.0,
    )
    frame = SimpleNamespace(mode_id="oscilloscope", mode_state=state)
    assert mode_output(frame) == (-0.25, 0.5, 0.75, 0.6, 0.3)


def test_frozen_oscilloscope_runtime_fails_own_output_floor(clips, monkeypatch):
    from widgets.spotify_visualizer.oscilloscope_frame_runtime import OscilloscopeFrameRuntime

    resolve = OscilloscopeFrameRuntime.resolve
    first = None

    def freeze_after_first(self, **kwargs):
        nonlocal first
        if first is None:
            first = resolve(self, **kwargs)
        return first

    monkeypatch.setattr(OscilloscopeFrameRuntime, "resolve", freeze_after_first)
    result = replay_clip(clips["beats_120_bpm"], "oscilloscope", settings=frozen_visualizer_settings)
    assert result["metrics"]["bar_peak"] > 0.5
    assert all(not frame.common.waveform for frame in result["logical_series"])
    with pytest.raises(AssertionError, match="output_flux=.*below floor"):
        check_floors(result, "beats_120_bpm__oscilloscope")


@pytest.mark.parametrize("fixture, pre_calm_floor", (("sustained_bass", 30.0081), ("sustained_treble", 29.6817)))
def test_oscilloscope_held_tone_floors_are_trace_calm_alone(clips, fixture, pre_calm_floor):
    """The sustained Oscilloscope floors were recalibrated (7 Dec) for Trace Calm (``osc_calm``, 30 Nov), which carries
    a held tone's trace over instead of redrawing it, so a steady tone moves the trace about half as much. With Trace
    Calm off the same input still reaches the pre-calm floors: the drop is that intended steadiness, not a lost
    response, and Trace Calm still steadies the trace."""
    calm_off = replay_clip(clips[fixture], "oscilloscope",
                           settings=lambda mode: {**frozen_visualizer_settings(mode), "osc_calm": 0.0})
    calmed = replay_clip(clips[fixture], "oscilloscope", settings=frozen_visualizer_settings)
    assert calm_off["mode_metrics"]["output_flux"] >= pre_calm_floor
    assert calmed["mode_metrics"]["output_flux"] < 0.75 * calm_off["mode_metrics"]["output_flux"]


def test_control_fixture_keeps_mode_and_visibility_events(clips):
    clip = clips["mode_visibility_switch"]
    result = replay_clip(clip, "control", settings=frozen_visualizer_settings)
    assert [frame.mode_id for frame in result["logical_series"]] == [frame.mode for frame in clip.frames]
    assert result["presentation_trace"] == [i for i, frame in enumerate(clip.frames) if frame.visible]


def test_waveform_floors_apply_only_to_sample_consuming_modes():
    from widgets.spotify_visualizer import mode_capabilities

    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    for case, bounds in reference["cases"].items():
        mode = case.split("__")[1]
        if not mode_capabilities.consumes_waveform_samples(mode):
            assert "waveform_rms" not in bounds["minimums"], case


def test_every_retained_v1_case_has_a_floor_entry():
    prior = {path.stem for path in (REFERENCE.parent / "v1").glob("*.json") if path.stem != "manifest"}
    assert set(CASES) == prior


def test_sustained_lanes_remain_distinct(clips):
    bass = replay_clip(clips["sustained_bass"], "spectrum", settings=frozen_visualizer_settings)
    treble = replay_clip(clips["sustained_treble"], "spectrum", settings=frozen_visualizer_settings)
    assert bass["metrics"]["bar_centroid"] < treble["metrics"]["bar_centroid"]


def test_devcurve_travel_holds_its_passage_through_the_beats(clips):
    from widgets.spotify_visualizer.devcurve_runtime import (
        DEVCURVE_MATERIAL_TRAVEL_CRUISE_RATE as cruise,
        DEVCURVE_PASSAGE_TRAVEL as passage,
    )

    rates = replay_clip(clips["beats_180_bpm"], "devcurve", settings=frozen_visualizer_settings)["travel_rates"]
    # The passage sets the cruise (quietest..loudest passage) and nothing else moves it: one
    # steady 180 bpm passage travels at one rate through every beat, never the old per-frame
    # energy throttle (~12x, lurching) nor a transient nudge breathing with the beat.
    assert min(rates) >= cruise * passage[0] - 1e-9
    assert max(rates) <= cruise * passage[1] + 1e-9
    assert max(rates) - min(rates) < 1e-9
    assert max(abs(b - a) for a, b in zip(rates, rates[1:])) < 0.02 * cruise
