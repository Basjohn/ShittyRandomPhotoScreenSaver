"""The logical capture's repeated work is skipped while nothing it reads has changed (7 Nov side findings).

* the Waveform capture reads every control and compares the whole configuration only when a settings epoch of its
  hosts moved (``config_applier.bump_settings_epoch``: the appliers are the only writers of the stored controls);
* the common style is frozen through the capture host's ``FrozenFieldsMemo``: an unchanged style is the very same
  frozen object, a changed field is seen.
Settings are the frozen test copy; no preset or default value is pinned.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.settings.visualizer_mode_settings import control_runtime_attr, require_mode_settings
from tests._visualizer_frozen_settings import frozen_visualizer_settings
from widgets.spotify_visualizer import config_applier
from widgets.spotify_visualizer import logical_frame_capture as capture
from widgets.spotify_visualizer import waveform_ribbon_capture as waveform

MODE = 'waveform_ribbon'
SPEC = require_mode_settings(MODE)
LOGICAL_KEY = next(c.key for c in SPEC.body_controls if c.logical and c.key not in waveform._CAMERA_KEYS)
PRESENTATION_KEY = next(c.key for c in SPEC.body_controls
                        if not c.logical and c.key not in waveform._CAMERA_KEYS and c.key.startswith(MODE + '_material_'))


class _Counting(SimpleNamespace):
    """A host that counts reads of the Waveform controls' attributes."""

    def __getattribute__(self, name):
        if name.startswith('_' + MODE):
            object.__getattribute__(self, '__dict__')['_reads'] = object.__getattribute__(self, '_reads') + 1
        return object.__getattribute__(self, name)


class _Runtime:
    """The frame runtime as the capture sees it up to ``advance`` (which ends the capture)."""

    def __init__(self):
        self.settings_read = None
        self.configured = []
        self.onset_serial = 0
        self.camera_admission = None

    def configure(self, values):
        self.configured.append(dict(values))
        return SimpleNamespace(controls=None, values=dict(values))

    def advance(self, **_):
        return None


@pytest.fixture()
def hosts(monkeypatch):
    runtime = _Runtime()
    monkeypatch.setattr(waveform, '_resolve_current_mode_runtime', lambda *_: runtime)
    monkeypatch.setattr(waveform, '_mode_frame_runtime_type', lambda _mode: object)
    monkeypatch.setattr(waveform, 'apply_view_orbit_motion', lambda _pres, _mode, camera, *_: camera)
    monkeypatch.setattr(waveform, 'view_camera_operated', lambda *_: False)
    monkeypatch.setattr(waveform, 'card_span', lambda *_: (-16.0, 16.0))
    settings = frozen_visualizer_settings(MODE)
    widget = _Counting(_reads=0, runtime_controller=SimpleNamespace(framed_view=None))
    pres = _Counting(_reads=0, _scene3d_vrs=False)
    config_applier.apply_logical_vis_mode_kwargs(widget, settings)
    config_applier.apply_presentation_vis_mode_kwargs(pres, settings)
    widget.presentation_config_host = None            # a bare host reads its own attributes; the presentation is apart
    monkeypatch.setattr(config_applier, '_presentation_source', lambda _widget: pres)
    return widget, pres, runtime, settings


def _tick(widget):
    return waveform.capture_waveform_ribbon(widget, None, SimpleNamespace(now_ts=0.0, playing=False, runtime_generation=0, engine_generation=0,
                                                                                activation_id=0, source_generation=0, source_activation_id=0))


def test_a_tick_without_a_settings_write_reads_nothing_and_configures_once(hosts):
    widget, pres, runtime, _settings = hosts
    for _ in range(5):
        _tick(widget)
    assert len(runtime.configured) == 1
    first = (widget._reads, pres._reads)
    for _ in range(5):
        _tick(widget)
    assert (widget._reads, pres._reads) == first and len(runtime.configured) == 1


@pytest.mark.parametrize('logical', [True, False])
def test_a_write_through_either_applier_is_read_in_full_at_the_next_tick_and_then_quiet_again(hosts, logical):
    widget, pres, runtime, settings = hosts
    _tick(widget)
    quiet = widget._reads + pres._reads
    _tick(widget)
    assert widget._reads + pres._reads == quiet
    if logical:
        config_applier.apply_logical_vis_mode_kwargs(widget, {LOGICAL_KEY: settings[LOGICAL_KEY]})
    else:
        config_applier.apply_presentation_vis_mode_kwargs(pres, {PRESENTATION_KEY: settings[PRESENTATION_KEY]})
    _tick(widget)
    full = widget._reads + pres._reads - quiet
    assert full > 100                                                        # every control, read again
    _tick(widget)
    assert widget._reads + pres._reads == quiet + full


def test_a_changed_value_reaches_the_configuration(hosts):
    widget, pres, runtime, settings = hosts
    _tick(widget)
    key = MODE + '_count'
    current = getattr(widget, '_' + key)
    config_applier.apply_logical_vis_mode_kwargs(widget, {key: current + 1 if current < 3 else current - 1})
    assert getattr(widget, '_' + key) != current
    _tick(widget)
    assert len(runtime.configured) == 2
    assert runtime.configured[-1][key] == getattr(widget, '_' + key) != runtime.configured[0][key]


def test_a_host_without_an_epoch_is_read_in_full_every_tick(hosts):
    widget, pres, runtime, _settings = hosts
    plain_widget, plain_pres = _Counting(_reads=0, runtime_controller=widget.runtime_controller), _Counting(_reads=0)
    for host, source in ((plain_widget, widget), (plain_pres, pres)):
        for control in SPEC.body_controls:
            if (control.logical and host is plain_widget) or (not control.logical and host is plain_pres):
                setattr(host, control_runtime_attr(control), getattr(source, control_runtime_attr(control)))
    plain_pres._scene3d_vrs = False
    runtime.settings_read = None
    import widgets.spotify_visualizer.config_applier as applier
    applier_pres = applier._presentation_source
    try:
        applier._presentation_source = lambda _widget: plain_pres
        _tick(plain_widget)
        first = plain_widget._reads + plain_pres._reads
        _tick(plain_widget)
        assert plain_widget._reads + plain_pres._reads == 2 * first          # nothing was reused
    finally:
        applier._presentation_source = applier_pres


def test_the_worker_side_forwarding_counts_as_a_write():
    pres = SimpleNamespace()
    assert config_applier.settings_epoch(pres) is None
    from widgets.spotify_visualizer.logical_edges import apply_presentation_inputs
    apply_presentation_inputs(pres, {})
    assert config_applier.settings_epoch(pres) is not None


def _style_host():
    return SimpleNamespace(_spectrum_ghosting_enabled=True, _spectrum_ghost_alpha=0.4, _spectrum_ghost_decay=0.9,
                           _spectrum_single_piece=False, _spectrum_border_radius=2.0, _spectrum_bar_gap=1.0,
                           _bar_fill_color=(10, 20, 30, 255), _bar_border_color=(1, 2, 3, 255))


def test_the_common_style_is_frozen_once_while_it_does_not_change():
    from widgets.spotify_visualizer.render_state import freeze_render_fields
    host = _style_host()
    first = capture._frozen_common_style(host)
    assert capture._frozen_common_style(host) is first
    assert first == freeze_render_fields(capture._common_style(host))
    host._bar_fill_color = (11, 20, 30, 255)
    second = capture._frozen_common_style(host)
    assert second is not first and second == freeze_render_fields(capture._common_style(host))
    assert second['fill_color'] == (11, 20, 30, 255)
    assert capture._frozen_common_style(host) is second


def test_a_host_that_cannot_keep_a_memo_still_freezes_the_style():
    class Closed:
        __slots__ = tuple(_style_host().__dict__)

        def __init__(self):
            for name, value in _style_host().__dict__.items():
                setattr(self, name, value)

    host = Closed()
    assert capture._frozen_common_style(host) == capture._frozen_common_style(host)
