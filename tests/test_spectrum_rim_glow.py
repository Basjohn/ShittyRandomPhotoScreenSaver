"""Spectrum's rim glow and the border band it sits inside (plan 1D.14).

What stays here is the rim placement's side envelopes (``SpectrumDecorFade``); the pixel renders of the border band
and the rim glow went with the Python renderer, and the native draw is judged by the stored digests.
"""
from __future__ import annotations



GLOW = {"spectrum_glow_enabled": True, "spectrum_glow_color": [0, 255, 0, 255], "spectrum_glow_intensity": 0.55}


# ------------------------------------------------------------------------------------------- Rim Placement, Sharpness
BARS = (0.6,) * 37


def _placements():
    from core.settings.visualizer_mode_settings import require_mode_settings
    return require_mode_settings("spectrum").control("spectrum_glow_placement").choices


def test_a_placement_change_fades_the_side_in_and_out():
    """Rim Placement's sides are envelopes on the capture clock: a side leaving fades out, never vanishes."""
    from tests.test_spectrum_decor import _owner
    from widgets.spotify_visualizer.spectrum_decor import FADE_SECONDS, SpectrumDecorFade
    first, second, both = _placements()[0], _placements()[1], _placements()[2]
    owner = _owner(spectrum_glow_placement=both)
    fade = SpectrumDecorFade(owner)
    fade.advance(owner, 0.0)
    assert (fade.mixes()["spectrum_glow_left_mix"], fade.mixes()["spectrum_glow_right_mix"]) == (1.0, 1.0)
    owner._spectrum_glow_placement = first
    levels, t = [], 0.0
    while t < FADE_SECONDS + 0.2:
        t += 1.0 / 60.0
        fade.advance(owner, t)
        levels.append((fade.mixes()["spectrum_glow_left_mix"], fade.mixes()["spectrum_glow_right_mix"]))
    kept = 0 if levels[-1][0] == 1.0 else 1
    assert all(pair[kept] == 1.0 for pair in levels)               # the side the placement keeps never moves
    leaving = [pair[1 - kept] for pair in levels]
    assert leaving == sorted(leaving, reverse=True) and leaving[-1] == 0.0
    assert any(0.3 < v < 0.7 for v in leaving)                     # a real ramp, not a cut
    owner._spectrum_glow_placement = second
    fade.advance(owner, t + 0.1)
    assert 0.0 < min(fade.mixes()["spectrum_glow_left_mix"], fade.mixes()["spectrum_glow_right_mix"]) < 1.0
