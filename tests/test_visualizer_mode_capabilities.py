"""What a Visualizer mode does while playback is paused, and which engine frame its picture answers for.

A mode says these on its registry entry; ``mode_capabilities`` gives the answers and the logical capture acts on them.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
from widgets.spotify_visualizer import mode_capabilities
from widgets.spotify_visualizer.logical_frame_capture import _source_identity

BARS, WAVEFORM, FRAME = 3, 5, 7
_ENGINE = SimpleNamespace(
    get_latest_authoritative_frame=lambda: (1.5, FRAME, 1),
    get_latest_generation_with_frame=lambda: FRAME,
    get_latest_generation_with_waveform=lambda: WAVEFORM,
    get_activation_id=lambda: 1,
)
_WIDGET = SimpleNamespace(_display_bars_source_generation=BARS, _display_bars_source_activation=1)


@pytest.mark.parametrize("mode, generation, timestamp", [
    ("spectrum", BARS, None), ("extruded_spectrum", BARS, None), ("shockwave_grid", BARS, None),
    ("devcurve", BARS, None), ("extruded_bubble", BARS, None),
    ("oscilloscope", WAVEFORM, None),
    ("bubble", FRAME, 1.5), ("sphere", FRAME, 1.5), ("waveform_ribbon", FRAME, 1.5), ("concrete_rain", FRAME, 1.5),
])
def test_a_frame_answers_for_the_source_its_mode_draws(mode, generation, timestamp):
    assert _source_identity(_WIDGET, _ENGINE, mode) == (generation, 1, timestamp)


def test_a_paused_mode_moves_by_engine_ticks_or_rests_in_a_scene_of_its_own():
    """Exactly one of the two: with neither nothing would be shown, with both the wait for a source would be broken."""
    for mode in VISUALIZER_MODE_IDS:
        ticks = mode_capabilities.is_idle_self_animating(mode)
        assert mode_capabilities.has_presentation_owned_idle_scene(mode) is not ticks, mode
        # What rests while paused has nothing true to show in playback before its first fresh source.
        assert mode_capabilities.requires_authoritative_first_source(mode) is not ticks, mode


@pytest.mark.parametrize("mode", ["", None, "a_mode_nobody_registered"])
def test_an_unknown_mode_claims_nothing_and_waits_for_its_source(mode):
    assert not mode_capabilities.is_idle_self_animating(mode)
    assert not mode_capabilities.has_presentation_owned_idle_scene(mode)
    assert not mode_capabilities.has_source_independent_scene(mode)
    assert not mode_capabilities.consumes_waveform_samples(mode)
    assert mode_capabilities.requires_authoritative_first_source(mode)


def test_a_persistent_world_keeps_presenting_while_it_waits():
    kept = [mode for mode in VISUALIZER_MODE_IDS if mode_capabilities.has_source_independent_scene(mode)]
    assert {"waveform_ribbon", "concrete_rain"} <= set(kept)
    assert "spectrum" not in kept and "bubble" not in kept
