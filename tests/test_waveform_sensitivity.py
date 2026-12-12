"""Waveform Sensitivity (step 9, 12 Dec): one global factor over the Source Matrix's own curve exponents.

Every cell's curve on the music rows (Bass, Mids, Highs, Loudness) becomes curve / Sensitivity, clamped to the
matrix's admitted curve bounds; Head Wave and Onsets keep theirs. 1.0 is the former mapping byte for byte (every
published frame digest equal, with a negative control). Higher Sensitivity lifts a quiet passage's response more than
a loud one's and the loud one holds; the same relation check fails when the factor is applied as a plain gain.
Settings are the frozen test copy plus test-owned overrides; bounds come from the spec and the authoring owner.
"""
from __future__ import annotations

import hashlib
import random

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_settings import Slider, require_mode_settings
from core.waveform_ribbon_authoring import (
    CURVE_LIMITS, GAIN_LIMITS, SENSITIVE_SOURCES, SOURCES, admit_routing, sensitive_routing,
)
from core.waveform_ribbon_dynamics import WaveformDynamics
from tests._visualizer_frozen_settings import frozen_visualizer_settings
from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

P = 'waveform_ribbon_'
KEY = P + 'reaction_sensitivity'


def _control():
    return require_mode_settings('waveform_ribbon').control(KEY)


def _matrix(gain=1., curve=1., source='Loudness'):
    """A test-owned matrix: every target from ``source`` at ``gain``; every cell at ``curve``."""
    return {target: [[gain if name == source else 0., curve] for name in SOURCES] for target in admit_routing(
        frozen_visualizer_settings('waveform_ribbon')[P + 'routing'])}


def _compiled(**changes):
    overrides = {P + key: value for key, value in changes.items()}
    return CompiledWaveformSettings({**frozen_visualizer_settings('waveform_ribbon'), **overrides})


def test_spec_owns_sensitivity_in_the_reaction_bucket_with_a_neutral_default():
    control = _control()
    assert isinstance(control, Slider) and control.label == 'Sensitivity:' and control.bucket == 'pulse'
    assert control.low < 1. < control.high and control.tooltip
    # Neutral: the canonical default reshapes nothing (its compiled routing is the authored matrix).
    default = require_canonical_default('widgets.spotify_visualizer.' + KEY)
    routing = _compiled(reaction_sensitivity=default).controls.routing
    assert {key: [list(cell) for cell in row] for key, row in routing.items()} == \
        admit_routing(frozen_visualizer_settings('waveform_ribbon')[P + 'routing'])


def test_the_key_survives_settings_normalisation():
    """``<mode>_sensitivity`` is the technical Sensitivity's per-mode key and is dropped for a mode that does not own
    it; this key must persist."""
    from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping
    section = {**frozen_visualizer_settings('waveform_ribbon'), KEY: _control().high}
    assert normalize_visualizer_section_mapping(section)[KEY] == _control().high


def test_one_reshapes_nothing_and_other_values_reshape_only_music_rows():
    routing = _matrix(curve=1.5)
    assert sensitive_routing(routing, 1.) == routing
    for sensitivity in (_control().low, _control().high):
        reshaped = sensitive_routing(routing, sensitivity)
        for target, row in reshaped.items():
            for source, (gain, curve), (old_gain, old_curve) in zip(SOURCES, row, routing[target]):
                assert gain == old_gain
                expected = old_curve / sensitivity if source in SENSITIVE_SOURCES else old_curve
                assert curve == pytest.approx(min(CURVE_LIMITS[1], max(CURVE_LIMITS[0], expected)))


def test_curves_stay_inside_the_matrix_bounds():
    low, high = CURVE_LIMITS
    assert all(cell[1] == low for row in sensitive_routing(_matrix(curve=low), 2.).values() for cell in row[:4])
    assert all(cell[1] == high for row in sensitive_routing(_matrix(curve=high), .5).values() for cell in row[:4])
    for row in sensitive_routing(_matrix(curve=low), 2.).values():
        assert admit_routing({t: row for t in _matrix()})   # every result is an admitted matrix
    with pytest.raises(ValueError):
        sensitive_routing(_matrix(), 0.)


def test_compiled_default_routing_is_the_authored_matrix_exactly():
    settings = frozen_visualizer_settings('waveform_ribbon')
    compiled = _compiled(reaction_sensitivity=1.0)
    assert {key: [list(cell) for cell in row] for key, row in compiled.controls.routing.items()} == \
        admit_routing(settings[P + 'routing'])


def _music(ticks=900, seed=11):
    rng = random.Random(seed)
    bands = [.2, .15, .1]
    for tick in range(ticks):
        aim = .85 if 300 <= tick < 600 else .2
        bands = [min(1., max(0., v + rng.uniform(-.05, .05) + .03 * (aim - v))) for v in bands]
        beat = tick % 45 == 0
        yield dict(dt=1 / 90, bands=tuple(bands), intensity=.2 + .7 * bands[0], presence=1.,
                   hit=rng.uniform(.3, 1.) if beat else 0., hit_components=None, accent=0.)


def _digest(controls):
    model = WaveformDynamics(controls)
    while not model.ready:
        model.advance(1 / 90, bands=(0., 0., 0.), intensity=0., presence=0.)
    digest = hashlib.sha256()
    for row in _music():
        snapshot = model.advance(**row, view_span=(-16., 16.))
        digest.update(snapshot.packet.payload)
        digest.update(repr(snapshot.drives).encode())
    return digest.hexdigest()


def test_default_is_byte_identical_to_the_unreshaped_mapping_with_a_negative_control():
    from dataclasses import replace
    compiled = _compiled(reaction_sensitivity=1.0).controls
    unreshaped = replace(compiled, routing=admit_routing(frozen_visualizer_settings('waveform_ribbon')[P + 'routing']))
    assert _digest(compiled) == _digest(unreshaped)
    # Negative control: the digest sees a reshaping (the control's top end).
    assert _digest(_compiled(reaction_sensitivity=_control().high).controls) != _digest(unreshaped)


def _settled_height(controls, level):
    """The height drive after a steady passage at ``level`` (0..1 on every lane)."""
    model = WaveformDynamics(controls)
    while not model.ready:
        model.advance(1 / 90, bands=(0., 0., 0.), intensity=0., presence=0.)
    for _ in range(600):
        model.advance(1 / 90, bands=(level, level, level), intensity=level, presence=1.)
    return model.drive['height']


QUIET, LOUD = .35, .95


def _behaves_as_sensitivity(controls_at):
    """Higher Sensitivity lifts the quiet passage more than the loud one, and the loud one holds within a band."""
    low, high = controls_at(1.), controls_at(_control().high)
    quiet_lift = _settled_height(high, QUIET) - _settled_height(low, QUIET)
    loud_base = _settled_height(low, LOUD)
    loud_lift = _settled_height(high, LOUD) - loud_base
    return quiet_lift > 0. and quiet_lift > 2. * abs(loud_lift) and abs(loud_lift) <= .1 * loud_base


def _with_routing(routing):
    from dataclasses import replace
    return replace(_compiled().controls, routing=routing)


def test_higher_sensitivity_lifts_quiet_more_than_loud():
    base = _matrix(gain=.6, curve=1.)
    assert _behaves_as_sensitivity(lambda s: _with_routing(sensitive_routing(base, s)))


def test_negative_control_a_plain_gain_fails_the_relation():
    base = _matrix(gain=.6, curve=1.)
    gain_high = GAIN_LIMITS[1]
    as_gain = lambda s: _with_routing({t: [[min(gain_high, g * s), c] for g, c in row] for t, row in base.items()})
    assert not _behaves_as_sensitivity(as_gain)


def test_the_studio_shows_sensitivity_with_the_reaction_controls():
    from ui.studio.waveform_adapter import build_schema
    schema = build_schema()
    item, breathing = schema.find(KEY), schema.find(P + 'breathing')
    assert (item.workspace, item.group) == (breathing.workspace, breathing.group)
