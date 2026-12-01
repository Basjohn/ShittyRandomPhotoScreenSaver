"""Spectrum pixel-band geometry replaces the retired tall one-pole delay; solid hysteresis remains authored."""
from pathlib import Path

import pytest

from widgets.spotify_visualizer.spectrum_frame_runtime import SpectrumFrameRuntime
from widgets.spotify_visualizer.spectrum_solid_hysteresis import canonical_spectrum_solid_hysteresis_segments
from widgets.spotify_visualizer.spectrum_temporal_contract import spectrum_display_band_ratio, spectrum_visual_alpha


def _step(runtime, value, ts, *, height=280., span=268., first=False, smoothing=True, solid=False, kind='shared_display_radius'):
    return runtime.resolve([value], bar_count=1, now_ts=ts, runtime_generation=1, engine_generation=1,
        activation_id=1, source_generation=1, source_activation_id=1, playing=True, first_frame=first,
        smoothing_enabled=smoothing, smoothing_strength=.5, single_piece=solid, segments=8,
        viewport_height=height, ghosting_enabled=False, ghost_decay=.4, animation_enabled=False,
        filter_kind=kind, display_motion_span_px=span).bars[0]


def test_physical_travel_changes_band_without_a_tall_time_constant_delay():
    ordinary, expanded = SpectrumFrameRuntime(), SpectrumFrameRuntime()
    for runtime, span in ((ordinary,268.),(expanded,2144.)):
        _step(runtime, .1, 1., span=span, first=True)
    ordinary_rise=_step(ordinary,.9,1+1/90,span=268.)
    expanded_rise=_step(expanded,.9,1+1/90,span=2144.)
    assert ordinary_rise == expanded_rise
    assert spectrum_display_band_ratio(2144.,280.) < spectrum_display_band_ratio(268.,280.)


def test_geometry_change_preserves_continuity_without_overshoot():
    runtime=SpectrumFrameRuntime()
    _step(runtime,.1,1.,first=True)
    first=_step(runtime,.8,1+1/90)
    after=_step(runtime,.8,1+2/90,span=2144.)
    assert .1 < first <= after <= .8
    assert runtime._display_motion_span_px == 2144.


def test_unmodified_family_one_pole_remains_an_explicit_selected_law():
    runtime=SpectrumFrameRuntime()
    _step(runtime,.1,1.,first=True,kind='one_pole')
    result=_step(runtime,.9,1+1/90,kind='one_pole')
    assert result == pytest.approx(.1 + .8*spectrum_visual_alpha(1/90,.5,viewport_height=280.))
    assert runtime.display_filter_kind == 'one_pole' and runtime._display_filter is None


def test_solid_hysteresis_keeps_its_authored_domain_and_is_independent_of_motion_pixels():
    small, expanded = SpectrumFrameRuntime(), SpectrumFrameRuntime()
    outputs=[]
    for runtime,span in ((small,268.),(expanded,2144.)):
        _step(runtime,.3,1.,span=span,first=True,smoothing=False,solid=True)
        outputs.append(_step(runtime,.329,1+1/90,span=span,smoothing=False,solid=True))
        assert runtime._spectrum_solid_hysteresis_segments == canonical_spectrum_solid_hysteresis_segments()
    assert outputs[0] == outputs[1]


def test_retired_presentation_loop_helper_does_not_return_as_a_second_owner():
    root=Path(__file__).resolve().parents[1]
    assert not (root/'widgets/spotify_visualizer/spectrum_presentation_smoothing.py').exists()
