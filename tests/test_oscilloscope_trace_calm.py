"""Oscilloscope trace steadiness (operator, 30 Nov 2026: "the noise moves so fast it looks like static").

Two parts: the trigger reaches back over more than one capture block, so it finds the previous trace again instead of
drawing an unrelated slice of the music every frame; and Trace Calm carries the drawn shape over from frame to frame
while the loudness stays the new trace's own and a louder trace arrives at once. Signals are test vectors, never
curated-preset values. Qt-free.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from rendering.gl_programs import oscilloscope_program as scope
from widgets.spotify_visualizer.oscilloscope_frame_runtime import OscilloscopeFrameRuntime

RATE = scope.SAMPLE_RATE
BLOCK = 480                      # a 10 ms capture block
DT = 1.0 / 90.0


def _music(seconds: float, seed: int = 3) -> np.ndarray:
    """A chord whose notes never line up (no short period) with a little noise: music-like for the trigger."""
    t = np.arange(int(seconds * RATE)) / RATE
    rng = np.random.default_rng(seed)
    chord = sum(a * np.sin(math.tau * f * t + p) for f, a, p in ((97.0, 0.35, 0.0), (151.3, 0.25, 1.0),
                                                                (233.9, 0.2, 2.0), (371.1, 0.12, 0.5)))
    return (chord + 0.03 * rng.standard_normal(t.size)).astype(np.float32)


def _resolve(runtime, history, now, **changes):
    values = dict(history=history, waveform=(), waveform_count=0, now_ts=now, runtime_generation=1,
                  engine_generation=1, activation_id=1, source_generation=1, source_activation_id=1,
                  source_timestamp=now, playing=True, display="Trace", span_ms=22.0, gain=1.0, delay_ms=1.0,
                  afterglow=0.0, detail=1.0, calm=0.0, sample_rate=RATE)
    values.update(changes)
    return np.frombuffer(runtime.resolve(**values).points, dtype=np.float32).reshape(-1, 2)[-scope.TRACE_POINTS:]


def _replay(pcm, **changes):
    runtime, traces = OscilloscopeFrameRuntime(), []
    for i, end in enumerate(range(4096, pcm.size, BLOCK)):
        traces.append(_resolve(runtime, pcm[end - 4096:end].copy(), 1.0 + i * BLOCK / RATE, **changes))
    return np.stack(traces)


def _churn(traces, column=1):
    y = traces[:, :, column]
    return float(np.mean(np.abs(np.diff(y, axis=0))) / np.mean(np.abs(y)))


def test_the_trigger_reaches_back_past_one_capture_block():
    assert scope.TRIGGER_SEARCH > 2 * BLOCK


def test_the_trigger_finds_the_previous_trace_again_in_music(monkeypatch):
    """With the search narrower than a capture block (the old 512 samples) a chord's trace is a new slice every
    frame; reaching back finds its continuation."""
    pcm = _music(2.0)
    steady = _churn(_replay(pcm))
    monkeypatch.setattr(scope, "TRIGGER_SEARCH", 512)
    monkeypatch.setattr(scope, "TRIGGER_NEWEST_BIAS", 0.02)
    narrow = _churn(_replay(pcm))
    assert steady < 0.6 * narrow, (steady, narrow)


def test_calm_zero_draws_the_new_trace_itself():
    y = np.linspace(-0.5, 0.5, scope.TRACE_POINTS, dtype=np.float32)
    shown = np.zeros_like(y) + 0.1
    assert scope.calm_trace(shown, y, DT, 0.0) is y
    assert scope.calm_trace(None, y, DT, 1.0) is y


def test_calm_keeps_the_new_traces_loudness():
    rng = np.random.default_rng(1)
    shown = (0.3 * rng.standard_normal(scope.TRACE_POINTS)).astype(np.float32)
    for level in (0.05, 0.3, 0.6):
        y = (level * rng.standard_normal(scope.TRACE_POINTS)).astype(np.float32)
        drawn = scope.calm_trace(shown, np.clip(y, -1, 1), DT, 1.0)
        assert np.sqrt(np.mean(drawn ** 2)) == pytest.approx(np.sqrt(np.mean(np.clip(y, -1, 1) ** 2)), rel=0.05)


def test_a_louder_trace_arrives_at_once():
    x = np.linspace(0.0, 1.0, scope.TRACE_POINTS, dtype=np.float32)
    quiet = (0.1 * np.sin(math.tau * 3 * x)).astype(np.float32)
    hit = (0.6 * np.sign(np.sin(math.tau * 7 * x + 1.0))).astype(np.float32)
    drawn = scope.calm_trace(quiet, hit, DT, 1.0)
    assert np.corrcoef(drawn, hit)[0, 1] > 0.98
    # A trace of the same loudness is carried over instead.
    same = (0.1 * np.sin(math.tau * 5 * x + 2.0)).astype(np.float32)
    assert np.corrcoef(scope.calm_trace(quiet, same, DT, 1.0), quiet)[0, 1] > 0.6


@pytest.mark.parametrize("display", ["Trace", "Ring"])
def test_calm_steadies_the_runtimes_trace_without_changing_its_size(display):
    pcm = _music(2.0, seed=5)
    column = 1
    plain, calm = _replay(pcm, display=display), _replay(pcm, display=display, calm=0.5)
    if display == "Ring":
        plain, calm = (np.hypot(t[:, :, 0], t[:, :, 1])[:, :, None] - scope.RING_RADIUS for t in (plain, calm))
        column = 0
    assert _churn(calm, column) < 0.75 * _churn(plain, column)
    plain_size = np.sqrt(np.mean(plain[:, :, column] ** 2, axis=1))
    calm_size = np.sqrt(np.mean(calm[:, :, column] ** 2, axis=1))
    assert np.max(np.abs(calm_size - plain_size) / plain_size) < 0.08


def _sizes(figures):
    return np.sqrt(np.mean(figures ** 2, axis=1))            # one per frame and axis


def test_phase_at_calm_zero_is_the_newest_window_itself():
    pcm = _music(1.0, seed=7)
    window, delay = round(22.0 * RATE / 1000), round(1.0 * RATE / 1000)
    expected = [scope.phase_points(scope.condition(pcm[end - 4096:end], 1.0), window, delay)
                for end in range(4096, pcm.size, BLOCK)]
    np.testing.assert_array_equal(_replay(pcm, display="Phase"), np.stack(expected))


def test_calm_holds_the_phase_figure_at_its_own_size_on_both_axes():
    pcm = _music(2.0, seed=5)
    plain, calm = _replay(pcm, display="Phase"), _replay(pcm, display="Phase", calm=0.5)
    for axis in (0, 1):
        assert _churn(calm, axis) < 0.5 * _churn(plain, axis)
    np.testing.assert_allclose(_sizes(calm), _sizes(plain), rtol=0.01)


def test_calm_keeps_a_tones_phase_figure_its_own_shape():
    """A tone against itself a quarter cycle later is a circle; blending the axes apart, or figures that do not
    line up, would flatten or collapse it."""
    tone = (0.5 * np.sin(math.tau * 125.0 * np.arange(RATE) / RATE)).astype(np.float32)
    figures = _replay(tone, display="Phase", delay_ms=2.0, calm=1.0)
    radius = np.hypot(figures[:, :, 0], figures[:, :, 1])
    assert np.all(radius.std(axis=1) < 0.05 * radius.mean(axis=1))


def test_a_louder_phase_figure_arrives_at_once():
    quiet = _music(0.2, seed=2) * 0.1
    pcm = np.concatenate((quiet, _music(0.2, seed=11)))
    plain, calm = _replay(pcm, display="Phase"), _replay(pcm, display="Phase", calm=1.0)
    first = next(i for i, size in enumerate(_sizes(plain)) if size[1] > 3.0 * _sizes(plain)[0][1])
    np.testing.assert_array_equal(calm[first], plain[first])


@pytest.mark.parametrize("change", [{"delay_ms": 3.0}, {"span_ms": 40.0}, {"display": "Trace"}, {"display": "Ring"}])
def test_calm_never_blends_two_phase_figures(change):
    """A changed delay or span, or another display, starts afresh: nothing of the old figure is carried."""
    pcm = _music(1.0, seed=7)
    runtime, history = OscilloscopeFrameRuntime(), pcm[-4096:].copy()
    _resolve(runtime, pcm[:4096].copy(), 1.0, calm=1.0, display="Phase")
    values = {"display": "Phase", "calm": 1.0, **change}
    np.testing.assert_array_equal(_resolve(runtime, history, 1.0 + DT, **values),
                                  _resolve(OscilloscopeFrameRuntime(), history, 1.0 + DT, **values))


def test_the_phase_delay_leaves_a_calmed_trace_alone():
    pcm = _music(1.0, seed=7)
    one, other = OscilloscopeFrameRuntime(), OscilloscopeFrameRuntime()
    for runtime in (one, other):
        _resolve(runtime, pcm[:4096].copy(), 1.0, calm=1.0)
    history = pcm[480:4576].copy()
    np.testing.assert_array_equal(_resolve(one, history, 1.0 + DT, calm=1.0, delay_ms=3.0),
                                  _resolve(other, history, 1.0 + DT, calm=1.0))


def test_calm_restarts_on_a_new_shape():
    pcm = _music(1.0, seed=7)
    runtime, history = OscilloscopeFrameRuntime(), pcm[-4096:].copy()
    _resolve(runtime, pcm[:4096].copy(), 1.0, calm=1.0)
    # A new span starts afresh: the trace is the new audio's own, nothing of the old shape carried.
    longer = _resolve(runtime, history, 1.0 + DT, calm=1.0, span_ms=40.0)
    fresh = _resolve(OscilloscopeFrameRuntime(), history, 1.0 + DT, calm=1.0, span_ms=40.0)
    np.testing.assert_array_equal(longer, fresh)
