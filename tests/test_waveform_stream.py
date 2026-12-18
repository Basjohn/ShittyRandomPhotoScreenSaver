"""The Waveform's stream (step 9, 12 Dec): Stream Speed is a quiet -> loud Range placed by a follower of the calibrated
level, with Stream Attack and Stream Decay.

Equal ends are the former constant History Speed byte for byte: every published frame is compared with the
constant-speed form (the follower's contribution removed), a stored single speed with its equal-ends list, and a
negative control proves the digest sees a follower applied wrongly at equal ends. Differing ends travel faster with
louder music, stay between the ends and survive the Studio's exact step-state capture. Settings are the frozen test
copy plus test-owned overrides; ends and bounds are read from the spec and canonical defaults, never pinned.
"""
from __future__ import annotations

import hashlib
import math
import random
from unittest.mock import patch

import pytest

import core.waveform_ribbon_dynamics as dyn
from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_settings import Range, Slider, require_mode_settings
from core.waveform_ribbon_dynamics import WaveformDynamics, carrier_wavelength, stream_speed
from tests._visualizer_frozen_settings import frozen_visualizer_settings
from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

P = 'waveform_ribbon_'
SPEED, ATTACK, DECAY = P + 'flow_speed', P + 'stream_attack', P + 'stream_decay'
_TICKS = 900


def _spec():
    return require_mode_settings('waveform_ribbon')


def _ends():
    """Two distinct speeds inside the control's own range (a third and two thirds of the way)."""
    control = _spec().control(SPEED)
    span = control.high - control.low
    return control.low + span / 3., control.low + 2. * span / 3.


def _compiled(**changes):
    overrides = {P + key: value for key, value in {'sparks_enabled': True, 'strands_enabled': True, **changes}.items()}
    return CompiledWaveformSettings({**frozen_visualizer_settings('waveform_ribbon'), **overrides})


def _inputs(seed=7):
    """Seeded music: a quiet stretch, a loud stretch, silence, then mixed, with beats."""
    rng = random.Random(seed)
    bands = [.2, .15, .1]
    for tick in range(_TICKS):
        loud = 250 <= tick < 500
        aim = .85 if loud else .2
        bands = [min(1., max(0., value + rng.uniform(-.06, .06) + .02 * (aim - value))) for value in bands]
        beat = tick % 40 == 0 or rng.random() < .03
        yield dict(dt=1 / 90 + rng.uniform(-.002, .002), bands=tuple(bands), intensity=.2 + .7 * bands[0],
                   presence=0. if 600 <= tick < 660 else 1., hit=rng.uniform(.3, 1.) if beat else 0.,
                   hit_components=(rng.random(), rng.random(), rng.random()) if beat else None,
                   accent=rng.uniform(.1, .6) if beat else 0.)


def _published(compiled, model=None):
    """Per tick: a digest of the packet, sparks, strands, pulse field, travel and resolved scene; and the model."""
    model = model or WaveformDynamics(compiled.controls)
    digests = []
    for step in _inputs():
        dt = step.pop('dt')
        snapshot = model.advance(dt, **step, controls=compiled.controls, view_span=(-16., 16., 7.5))
        digest = hashlib.sha256()
        for part in (snapshot.packet.payload, snapshot.particles, snapshot.strands, snapshot.pulse):
            digest.update(part)
        digest.update(repr((snapshot.time, snapshot.travel, snapshot.drives, snapshot.passage)).encode())
        digest.update(repr(compiled.scene(snapshot)).encode())
        digests.append(digest.hexdigest())
    assert model.ready
    return digests, model


def _constant(low, high, share):
    """The former stream: the constant speed, no follower."""
    assert low == high
    return low


@pytest.mark.parametrize('mode', ('Travelling Pulse', 'Frozen Past'))
def test_equal_ends_publish_exactly_the_constant_stream(mode):
    speed = _ends()[0]
    stored_scalar, _ = _published(_compiled(flow_speed=speed, reaction_mode=mode))
    stored_pair, _ = _published(_compiled(flow_speed=[speed, speed], reaction_mode=mode))
    with patch.object(dyn, 'stream_speed', _constant):
        constant, _ = _published(_compiled(flow_speed=speed, reaction_mode=mode))
    assert stored_scalar == stored_pair == constant
    assert len(set(constant)) > _TICKS // 2


def test_the_digest_sees_a_follower_applied_at_equal_ends():
    """Negative control: the follower added on top of the speed (low + high x share) instead of across the span."""
    speed = _ends()[0]
    production, _ = _published(_compiled(flow_speed=[speed, speed]))
    with patch.object(dyn, 'stream_speed', lambda low, high, share: low + high * share):
        slipped, _ = _published(_compiled(flow_speed=[speed, speed]))
    assert slipped != production


def test_differing_ends_travel_faster_with_louder_music_and_stay_between_the_ends():
    low, high = _ends()
    model = WaveformDynamics(_compiled(flow_speed=[low, high]).controls)
    compiled = _compiled(flow_speed=[low, high])
    speeds, levels = [], []
    for step in _inputs():
        dt = step.pop('dt')
        model.advance(dt, **step, controls=compiled.controls)
        if model.ready:                                                 # the stream's own speed (idle: its own test)
            speeds.append(model.speed / (dyn.IDLE_STREAM + (1. - dyn.IDLE_STREAM) * model.awake))
            levels.append(model.power)
    assert all(low - 1e-9 <= speed <= high + 1e-9 for speed in speeds)
    assert min(speeds) < low + .5 * (high - low) < max(speeds)
    quiet = sorted(speed for speed, level in zip(speeds, levels) if level <= sorted(levels)[len(levels) // 4])
    loud = sorted(speed for speed, level in zip(speeds, levels) if level >= sorted(levels)[3 * len(levels) // 4])
    assert sum(loud) / len(loud) > sum(quiet) / len(quiet)


def test_idle_travels_at_half_speed_and_music_ramps_it_gently_to_the_full_stream():
    """Operator, 18 Dec: idle travel at half speed for the whole mode, a gentle ramp to playback speed, and a break
    inside a song barely slows it (the idle bead's own eases)."""
    low, high = _ends()
    compiled = _compiled(flow_speed=[low, high])
    model = WaveformDynamics(compiled.controls)
    quiet = dict(bands=(0., 0., 0.), intensity=0., presence=0.)
    while not model.ready:
        model.advance(1 / 60, **quiet, controls=compiled.controls)
    for _ in range(120):
        before = model.travel
        model.advance(1 / 60, **quiet, controls=compiled.controls)
    assert model.speed == pytest.approx(dyn.IDLE_STREAM * low) and model.travel - before == pytest.approx(
        dyn.IDLE_STREAM * low / 60)
    music = dict(bands=(.3, .25, .2), intensity=.4, presence=1.)
    ramp = []
    for _ in range(90):                                                   # 1.5 s of music
        model.advance(1 / 60, **music, controls=compiled.controls)
        ramp.append(model.speed)
    assert all(b >= a for a, b in zip(ramp, ramp[1:]))                    # it only rises
    assert max(b - a for a, b in zip(ramp, ramp[1:])) < .05 * low         # no jump: about a second to wake
    assert ramp[-1] > .97 * stream_speed(low, high, model.stream)
    for _ in range(30):                                                   # a half-second break in the song
        model.advance(1 / 60, **quiet, controls=compiled.controls)
    assert model.speed > .85 * stream_speed(low, high, model.stream)


def test_idle_history_keeps_the_quiet_streams_places_and_reaches_as_far():
    """The ring is a number of knots: primed in silence its knots sit where the quiet stream lays them (only their
    times stretch), so the idle ribbon reaches across the view as far as it does in music."""
    import numpy as np
    low, _high = _ends()
    compiled = _compiled(flow_speed=[low, low])

    def prime(presence):
        model = WaveformDynamics(compiled.controls)
        while not model.ready:
            model.advance(1 / 60, bands=(0., 0., 0.), intensity=0., presence=presence, controls=compiled.controls)
        snapshot = model.advance(1e-6, bands=(0., 0., 0.), intensity=0., presence=presence, controls=compiled.controls)
        payload = np.frombuffer(snapshot.packet.payload, np.float32).reshape(snapshot.packet.instances, -1, 4)
        return model, payload[:, 4::5, :3].astype(np.float64) + np.asarray(snapshot.packet.world_origin)   # world

    idle, idle_knots = prime(0.)
    music, music_knots = prime(1.)
    assert idle.speed == pytest.approx(dyn.IDLE_STREAM * low) and music.speed == pytest.approx(low)
    assert np.allclose(idle_knots, music_knots, atol=1e-3)


def test_a_presence_that_wavers_while_the_history_primes_lays_it_in_order():
    low, high = _ends()
    compiled = _compiled(flow_speed=[low, high])
    model = WaveformDynamics(compiled.controls)
    wavering = iter([1., .96, .3, 1., 0., .7, 1., .5, .9, .2])
    while not model.ready:                                                # the ring refuses a knot out of order
        model.advance(1 / 90, bands=(0., 0., 0.), intensity=0., presence=next(wavering), controls=compiled.controls)


def test_the_knot_clock_is_the_logical_clock_while_awake_and_slower_at_idle():
    low, high = _ends()
    compiled = _compiled(flow_speed=[low, high])
    model = WaveformDynamics(compiled.controls)
    music = dict(bands=(.3, .25, .2), intensity=.4, presence=1.)
    for _ in range(600):
        model.advance(1 / 90, **music, controls=compiled.controls)
    assert model._knot_clock == model.time                                # bit for bit while awake
    for _ in range(900):                                                  # ten seconds of idle
        model.advance(1 / 90, bands=(0., 0., 0.), intensity=0., presence=0., controls=compiled.controls)
    assert model.time - model._knot_clock > 3.5                         # about half of the idle, less the sleep ease


def test_attack_is_faster_than_decay_and_both_shape_the_follower():
    attack, decay = (float(require_canonical_default('widgets.spotify_visualizer.' + key)) for key in (ATTACK, DECAY))
    assert attack < decay
    low, high = _ends()
    rise = {}
    for name, times in (('default', {}), ('slow', {'stream_attack': 4. * attack, 'stream_decay': 4. * decay})):
        compiled = _compiled(flow_speed=[low, high], **times)
        model = WaveformDynamics(compiled.controls)
        while not model.ready:
            model.advance(1 / 90, bands=(0., 0., 0.), intensity=0., presence=0.)
        for _ in range(int(attack * 90)):
            model.advance(1 / 90, bands=(1., 1., 1.), intensity=1., presence=1., controls=compiled.controls)
        rise[name] = model.stream
    assert 0. < rise['slow'] < rise['default'] < 1.


def test_the_stream_survives_the_studios_exact_step_state():
    from ui.studio.replay_engine import StepState
    low, high = _ends()
    compiled = _compiled(flow_speed=[low, high])
    model = WaveformDynamics(compiled.controls)
    steps = list(_inputs())
    for step in steps[:400]:
        model.advance(step['dt'], **{k: v for k, v in step.items() if k != 'dt'}, controls=compiled.controls)
    assert model.stream > 0.
    state = StepState(None, keep=(compiled,), owners=(model,))

    def run():
        out = []
        for step in steps[400:]:
            snap = model.advance(step['dt'], **{k: v for k, v in step.items() if k != 'dt'}, controls=compiled.controls)
            out.append((snap.travel, model.speed, hashlib.sha256(snap.packet.payload).hexdigest()))
        return out
    first = run()
    state.restore()
    assert run() == first


def _sustained(speed, seconds):
    from dataclasses import replace
    # The controls directly: the Settings admission clamps to the ceiling, the dynamics take what they are given.
    model = WaveformDynamics(replace(_compiled().controls, stream_speed=(speed, speed)))
    for _ in range(int(seconds * 90)):
        model.advance(1 / 90, bands=(.5, .5, .5), intensity=.8, presence=1.)
    return model


def test_the_loud_end_tops_out_at_the_fastest_stream_the_history_ring_holds():
    """Stream Speed's ceiling is the ring's: a whole history at it is admitted, a little faster is refused."""
    from core.ribbon_geometry import MAX_PATH_SAMPLES
    from core.waveform_ribbon_dynamics import stream_speed_ceiling
    ceiling = _spec().control(SPEED).high
    assert ceiling == stream_speed_ceiling()
    history = (MAX_PATH_SAMPLES - 1) / _compiled().controls.scene.flow.knot_hz
    assert _sustained(ceiling, history + 5.).ready
    with pytest.raises(ValueError, match='float32 local domain'):
        _sustained(ceiling + .2, history + 5.)


def _with_flow_speed(controls, speed):
    """The controls with the scene's flow speed set apart from the stream's ends (they agree by construction)."""
    from dataclasses import replace
    return replace(controls, scene=replace(controls.scene, flow=replace(controls.scene.flow, speed=speed)))


def _slowest(controls):
    flow = controls.scene.flow
    rates = [abs(float(card['rate'])) for card in controls.cards[:max(1, controls.count)]]
    return min(rates) * .7 * flow.head_hz * (1. - .31 * min(1., abs(flow.phase_swell)))


def test_the_wavelength_cap_is_the_quiet_ends_where_the_head_rate_is_free():
    """Read from the stream's ends, never the scene's flow speed: set apart, the cap does not move."""
    low, high = _ends()
    controls = _compiled(flow_speed=[low, high]).controls
    assert dyn.head_rate_limit(controls) > high / low
    expected = min(dyn.GEOM_MAX_WAVELENGTH, low / _slowest(controls))
    for speed in (low, high, 2. * high):
        assert carrier_wavelength(_with_flow_speed(controls, speed)) == pytest.approx(expected, rel=1e-12)


def _corner():
    """Wave Rate's top, every card at the authoring maximum rate, Stream Speed's widest ends: the head rate binds."""
    from dataclasses import replace
    from core.waveform_ribbon_authoring import CARD_LIMITS
    speed, wave = _spec().control(SPEED), _spec().control(P + 'wave_rate')
    controls = _compiled(flow_speed=[speed.low, speed.high], wave_rate=wave.high).controls
    cards = type(controls.cards)({**card, 'rate': CARD_LIMITS['rate'][1]} for card in controls.cards)
    return replace(controls, cards=cards), speed.low, speed.high


def test_the_wavelength_cap_is_the_loud_ends_where_the_head_rate_binds():
    """Bound, the loud end lays max(low, high / limit): the cap must be that longest wavelength, or the slope bound
    is too loose and the envelope too narrow there."""
    controls, low, high = _corner()
    limit = dyn.head_rate_limit(controls)
    assert high / limit > low                                               # the loud end really is longer
    expected = min(dyn.GEOM_MAX_WAVELENGTH, high / limit / _slowest(controls))
    assert carrier_wavelength(controls) == pytest.approx(expected, rel=1e-12)
    assert carrier_wavelength(controls) > low / _slowest(controls)


def test_the_bound_counts_hidden_cards():
    """All four ribbons are laid shown or not, so a hidden fast card bounds the head rate too."""
    from dataclasses import replace
    from core.waveform_ribbon_authoring import CARD_LIMITS
    controls, low, high = _corner()
    slow = type(controls.cards)({**card, 'rate': CARD_LIMITS['rate'][0]} for card in controls.cards[:1])
    shown_slow = replace(controls, cards=slow + controls.cards[1:], count=1)
    assert dyn.head_rate_limit(shown_slow) == dyn.head_rate_limit(controls)


def _laid_knots(low, high, mode='Travelling Pulse'):
    """Every knot laid (position, phase), and whether the history was complete when it was laid."""
    compiled = _compiled(flow_speed=[low, high], reaction_mode=mode)
    model = WaveformDynamics(compiled.controls)
    laid, append = [], model._append

    def record(when, position, phase, *rest):
        laid.append((position, phase, model.ready))
        return append(when, position, phase, *rest)
    model._append = record
    speeds = []
    for step in _inputs():
        dt = step.pop('dt')
        model.advance(dt, **step, controls=compiled.controls)
        speeds.append(model.speed)
    assert max(speeds) - min(speeds) > .25 * (high - low)                   # the stream really changed speed
    return laid, 2 * math.pi * compiled.controls.scene.flow.head_hz / low


def test_every_knot_is_laid_at_the_quiet_ends_phase_per_unit_of_position():
    """The initial fill and the lag placement of each knot (between ticks) keep the head wave's phase per unit of
    position the quiet end's: a knot laid at the current speed with the time-driven lag would break it."""
    laid, expected = _laid_knots(*_ends())
    fill = [knot for knot in laid if not knot[2]]
    live = [knot for knot in laid if knot[2]]
    assert len(fill) > 100 and len(live) > 30
    for knots in (fill, live):
        ratios = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(knots, knots[1:])]
        assert min(ratios) == pytest.approx(expected, rel=1e-9) and max(ratios) == pytest.approx(expected, rel=1e-9)


def test_the_head_wave_source_keeps_its_time_phase_whatever_the_speed():
    """The Head Wave routing source is music-timed: with differing ends it advances at head_hz, not with the stream."""
    low, high = _ends()
    compiled = _compiled(flow_speed=[low, high])
    model = WaveformDynamics(compiled.controls)
    seen, clamp = [], dyn.clamp_sources
    flow = compiled.controls.scene.flow
    with patch.object(dyn, 'clamp_sources', lambda sources: seen.append(sources[-1]) or clamp(sources)):
        phase, expected, speeds = flow.phase, [], []
        for step in _inputs():
            dt = step.pop('dt')
            ready = model.ready
            model.advance(dt, **step, controls=compiled.controls)
            if ready:
                phase += 2 * math.pi * flow.head_hz * dt
                expected.append(.5 + .5 * math.sin(phase))
                speeds.append(model.speed)
    assert max(speeds) > low + .25 * (high - low)
    assert seen == pytest.approx(expected, abs=1e-9)


def test_frozen_past_advects_with_the_current_speed():
    """Frozen Past's held grid travels with the cloth: each tick it moves as far as the stream did."""
    low, high = _ends()
    compiled = _compiled(flow_speed=[low, high], reaction_mode='Frozen Past')
    model = WaveformDynamics(compiled.controls)
    moved, advect = [], model._frozen_advect
    model._frozen_advect = lambda flow: moved.append(flow) or advect(flow)
    pairs = []
    for step in _inputs():
        dt = step.pop('dt')
        before, count = model.travel, len(moved)
        model.advance(dt, **step, controls=compiled.controls)
        if model.ready and len(moved) == count + 1:
            pairs.append((moved[-1], model.travel - before, model.speed))
    assert len(pairs) > 100 and max(speed for *_, speed in pairs) > low + .25 * (high - low)
    assert [flow for flow, *_ in pairs] == pytest.approx([travel for _, travel, _ in pairs], rel=1e-9)


def test_a_stored_value_that_is_not_a_speed_admits_as_the_default():
    default = [float(v) for v in require_canonical_default('widgets.spotify_visualizer.' + SPEED)]
    for junk in (True, float('nan'), 'fast', None):
        assert list(_compiled(flow_speed=junk).controls.stream_speed) == default


def _laid_phase_per_distance():
    """(min, max) of the laid head wave's phase advance per unit of travel, tick by tick, over the seeded music."""
    low, high = _ends()
    compiled = _compiled(flow_speed=[low, high])
    model = WaveformDynamics(compiled.controls)
    ratios, speeds = [], []
    for step in _inputs():
        dt = step.pop('dt')
        phase, travel = model.phase, model.travel
        model.advance(dt, **step, controls=compiled.controls)
        if model.ready and model.travel > travel:
            ratios.append((model.phase - phase) / (model.travel - travel))
            speeds.append(model.speed)
    assert max(speeds) - min(speeds) > .25 * (high - low)        # the stream really changed speed
    return min(ratios), max(ratios), 2 * math.pi * compiled.controls.scene.flow.head_hz / low


def test_the_laid_wave_keeps_the_quiet_ends_spacing_at_every_speed():
    """The same ribbon travelling faster: the head wave is laid at a fixed phase per unit of travel (the quiet end's),
    so a varying speed never stretches or crowds the crests."""
    lowest, highest, expected = _laid_phase_per_distance()
    assert lowest == pytest.approx(expected, rel=1e-9) and highest == pytest.approx(expected, rel=1e-9)


def test_the_spacing_check_sees_a_head_wave_on_time_negative_control():
    with patch.object(dyn, 'head_rate', lambda speed, low, limit=math.inf: 1.):
        lowest, highest, expected = _laid_phase_per_distance()
    assert highest / lowest > 1.25


def test_knots_sample_every_crest_at_the_authorable_corner():
    """Knots stay music-timed, so the faster laid head wave is bounded: at Wave Rate's top, a card at the authoring
    maximum rate and Stream Speed's widest ends, the fastest carrier advances at most HEAD_PHASE_PER_KNOT a knot
    (the most a constant speed lays), and the bound never binds at the quiet end."""
    dyn.head_phase_per_knot.cache_clear()
    from dataclasses import replace
    from core.waveform_ribbon_authoring import CARD_LIMITS
    speed = _spec().control(SPEED)
    wave = _spec().control(P + 'wave_rate')
    compiled = _compiled(flow_speed=[speed.low, speed.high], wave_rate=wave.high)
    controls = compiled.controls
    cards = type(controls.cards)({**card, 'rate': CARD_LIMITS['rate'][1]} for card in controls.cards)
    controls = replace(controls, cards=cards)
    limit = dyn.head_rate_limit(controls)
    assert limit < speed.high / speed.low                                  # the corner really binds
    flow = controls.scene.flow
    per_knot = .7 * CARD_LIMITS['rate'][1] * 2 * math.pi * flow.head_hz * dyn.head_rate(speed.high, speed.low, limit) \
        / flow.knot_hz
    assert per_knot == pytest.approx(dyn.head_phase_per_knot())
    assert dyn.head_rate(speed.low, speed.low, limit) == 1.
    typical = _compiled(flow_speed=list(_ends())).controls
    assert dyn.head_rate_limit(typical) > _ends()[1] / _ends()[0]           # never binds at the canonical cards


def test_stream_controls_are_declared_once_in_the_spec():
    spec = _spec()
    speed, attack, decay = (spec.control(key) for key in (SPEED, ATTACK, DECAY))
    assert isinstance(speed, Range) and speed.scalar and speed.label == 'Stream Speed:'
    assert isinstance(attack, Slider) and isinstance(decay, Slider)
    direction = spec.control(P + 'travel_direction')
    assert speed.bucket == attack.bucket == decay.bucket == direction.bucket
    assert all(control.tooltip for control in (speed, attack, decay))
    assert not any(getattr(control, 'label', '') == 'History Speed:' for control in spec.controls)
    keys = [control.key for control in spec.controls]
    assert keys.index(SPEED) == keys.index(direction.key) + 1      # beside Travel Direction
    default = require_canonical_default('widgets.spotify_visualizer.' + SPEED)
    assert speed.admit(default, default) == [float(v) for v in default]


def test_range_scalar_admission_is_equal_ends_and_opt_in():
    control = _spec().control(SPEED)
    default = require_canonical_default('widgets.spotify_visualizer.' + SPEED)
    middle = (control.low + control.high) / 2.
    assert control.admit(middle, default) == [middle, middle]
    assert control.admit(control.high + 1., default) == [control.high, control.high]
    assert control.admit(True, default) == [float(v) for v in default]
    assert control.admit([control.high, control.low], default) == [control.low, control.high]
    plain = Range('x', 'X:', control.low, control.high)
    assert plain.admit(middle, default) == [float(v) for v in default]


def test_the_studio_places_the_stream_beside_travel_direction():
    from ui.studio.waveform_adapter import build_schema
    schema = build_schema()
    speed, direction = schema.find(SPEED), schema.find(P + 'travel_direction')
    assert (speed.workspace, speed.group) == (direction.workspace, direction.group)
    for key in (ATTACK, DECAY):
        assert schema.find(key).group == direction.group
