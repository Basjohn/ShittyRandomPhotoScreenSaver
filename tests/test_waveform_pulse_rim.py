"""Pulse Rim: the Waveform ribbons' rims brighten further where the travelling pulse is.

The logical owner publishes its pulse appearance field (``pulse_at`` on ``PULSE_GRID``, history-axis x) in every
snapshot; the scene uploads it once per frame and only the light pass's rims (crisp line and rim glow) read it, at the
fragment's history-axis x. Off (0) is pixel-identical to the light pass without any of the Pulse Rim source. On, the
added light lies exactly where the published field is, for both Travel Directions and every Reaction Mode, and
nothing but the rims changes. Test-owned fields, controls and strengths only; no preset value is read.
"""
from dataclasses import replace
import numpy as np
import pytest
from core.waveform_ribbon_dynamics import PULSE_GRID, WaveformDynamics
from tests.test_waveform_ribbon_mode import parameters

STRENGTH = 3.


def _camera(values):
    return {key: value for key, value in values.items() if key.startswith('waveform_ribbon_camera_')
            or key in ('waveform_ribbon_turn', 'waveform_ribbon_tilt', 'waveform_ribbon_scene_scale',
                       'waveform_ribbon_scene_pan_x', 'waveform_ribbon_scene_pan_y')}


def _model(**overrides):
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings
    values = parameters()
    values['waveform_ribbon_mist_enabled'] = True
    values.update({'waveform_ribbon_'+key: value for key, value in overrides.items()})
    configuration = CompiledWaveformSettings(values)
    return values, configuration, WaveformDynamics(configuration.controls)


def _state(values, configuration, snapshot, pulse=None):
    from widgets.spotify_visualizer.render_state import WaveformRibbonFrame, freeze_render_fields
    return WaveformRibbonFrame(snapshot.packet, configuration.scene(snapshot), snapshot.time, snapshot.travel,
        snapshot.rotation_angle, snapshot.rotation_speed, snapshot.drives, snapshot.realized, ready=True,
        parameters=freeze_render_fields({**_camera(values), "scene3d_vrs": False}), pulse=snapshot.pulse if pulse is None else pulse)


def _settled(**overrides):
    values, configuration, model = _model(**overrides)
    for _ in range(80):
        snapshot = model.advance(1/90, bands=(.6, .4, .3), intensity=.6, presence=1.)
    return values, configuration, model, snapshot


def test_pulse_rim_is_one_canonical_logical_setting_resolved_into_the_scene():
    from core.settings.visualizer_mode_settings import require_mode_settings
    from core.waveform_ribbon_scene import Recipe
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings
    control = next(c for c in require_mode_settings('waveform_ribbon').controls
                   if c.key == 'waveform_ribbon_pulse_rim')
    assert control.bucket == 'pulse' and control.logical
    assert Recipe().pulse_rim == 0.
    from types import SimpleNamespace as NS
    snapshot = NS(ready=False, passage=0., drives={}, realized={})
    values = parameters()
    for strength in (0., .5, 3.):
        values['waveform_ribbon_pulse_rim'] = strength
        assert CompiledWaveformSettings(values).scene(snapshot).pulse_rim == strength


def test_snapshot_publishes_the_pulse_appearance_field_and_the_frame_carries_it():
    from widgets.spotify_visualizer.render_state import WaveformRibbonFrame
    values, configuration, model, snapshot = _settled()
    for tick in range(40):
        snapshot = model.advance(1/90, bands=(.6, .4, .3), intensity=.6, presence=1., hit=1. if tick < 3 else 0.)
    field = np.frombuffer(snapshot.pulse, np.float32)
    assert field.shape == PULSE_GRID.shape and field.max() > .05
    share = model._rim_share   # RIM_EDGE_SHARE for bands (every band carries a full release), 1 for the set modes
    expected = model.pulse_at(PULSE_GRID) if share == 1. else model.pulse_at(PULSE_GRID)*share
    np.testing.assert_array_equal(field, expected.astype(np.float32))
    state = _state(values, configuration, snapshot)
    assert state.pulse == snapshot.pulse
    with pytest.raises(ValueError):
        replace(state, pulse=b'\0'*12)


