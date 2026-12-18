"""The vocal-tracking tool's own measures: the PCM vocal band it scores against and Vertex Trace's front speed."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from tools.visualizer_replay.vocal_tracking import VOCAL_WINDOW, _front_speed, vocal_band


def _history(frequency: float, amplitude: float = 0.3, rate: int = 48000):
    t = np.arange(VOCAL_WINDOW * 2) / rate
    pcm = (amplitude * np.sin(2.0 * np.pi * frequency * t)).astype("<f4")
    return SimpleNamespace(pcm_f32le=pcm.tobytes(), sample_rate=rate)


def test_the_vocal_band_hears_the_voice_range_and_not_the_bass_or_the_air():
    voice, bass, air = vocal_band(_history(1000.0)), vocal_band(_history(60.0)), vocal_band(_history(9000.0))
    assert voice > bass + 5.0 and voice > air + 5.0
    assert vocal_band(_history(1000.0, 0.6)) > voice                     # louder, higher
    assert vocal_band(None) == 0.0
    short = SimpleNamespace(pcm_f32le=np.zeros(100, "<f4").tobytes(), sample_rate=48000)
    assert vocal_band(short) == 0.0


def test_the_front_speed_matches_each_front_to_itself_across_a_launch_and_a_leaving():
    before = ((0.50, 0.8), (0.20, 0.6))
    after = ((-0.035, 0.9), (0.52, 0.8), (0.22, 0.6))                    # a launch at the front of the list
    assert np.isclose(_front_speed(before, after, 0.01), 2.0)
    assert np.isclose(_front_speed(before, ((0.24, 0.6),), 0.02), 2.0)  # the oldest left
    assert np.isnan(_front_speed((), after, 0.01)) and np.isnan(_front_speed(before, after, 0.0))
