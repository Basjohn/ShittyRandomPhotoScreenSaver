"""Waveform's Bead (operator, 16 Dec): the motion owner (``core.waveform_ribbon_beads``) on the mode's logical clock.

Behaviour, on the frozen test settings and seeded music: the cloth is untouched, a bead runs downstream on the cloth it
is drawn with, the path picks its ribbon, echoes follow evenly, shrink and never touch, music quickens and brightens
it at once and lets go slowly, silence leaves one small bead at its own speed or none, it breathes as Extruded Bubble's large bubbles do, it never
leaves the waveform, and nothing pops inside the view.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from core.ribbon_packet import KNOT_ROWS
from core.settings.visualizer_mode_settings import require_mode_settings
from core.ribbon_continuation import cloth_values
from core.waveform_ribbon_beads import (
    BREATH, BeadControls, MAX_ECHOES, MIN_SPACING, MOST_BREATHING, PATHS, PAYLOAD_BYTES, STRIDE, WAYS, standing)
from core.waveform_ribbon_dynamics import WaveformDynamics
from tests.test_waveform_stream import _compiled, _inputs

VIEW = (-16., 16., 7.5)
TICK = 1. / 90.
LOUD = dict(bands=(1., 1., 1.), intensity=1., presence=1.)
SILENT = dict(bands=(0., 0., 0.), intensity=0., presence=0.)


def _controls(beads, **changes):
    controls = replace(_compiled(**changes).controls, beads=beads)
    assert controls.count == changes.get('count', controls.count)
    return controls


def _records(snapshot):
    return np.frombuffer(snapshot.beads, np.float32).reshape(-1, STRIDE)


def _play(beads, steps=None, *, view=VIEW, model=None, retain_from=0, **changes):
    """Run every tick; return (snapshots from ``retain_from``, model), using seeded music by default."""
    controls = _controls(beads, **changes)
    model = model or WaveformDynamics(controls)
    shots = []
    for index, step in enumerate(_inputs() if steps is None else steps):
        step = dict(step)
        snapshot = model.advance(step.pop('dt', TICK), **step, controls=controls, view_span=view)
        if index >= retain_from:
            shots.append(snapshot)
    return shots, model


def _steady(level, seconds):
    return [level] * int(seconds * 90)


def _cloth(snapshot, instance):
    """(history x, world y, world z) of a published ribbon's knots."""
    data = np.frombuffer(snapshot.packet.payload, np.float32).reshape(snapshot.packet.instances, -1, 4)[instance]
    count, start, capacity = int(data[0, 0]), int(data[1, 1]), int(data[1, 2])
    points = data[4:].reshape(-1, KNOT_ROWS, 4)[(start + np.arange(count)) % capacity, 0, :3].astype(float)
    return points + np.asarray(snapshot.packet.world_origin, float) + (snapshot.head_x - snapshot.travel, 0., 0.)


def _ribbon_of(snapshot, record):
    """The published ribbon the bead is on: the nearest cloth at its place."""
    gaps = []
    for instance in range(snapshot.packet.instances):
        cloth = _cloth(snapshot, instance)
        gaps.append(abs(np.interp(record[0], cloth[:, 0], cloth[:, 1]) - record[1])
                    + abs(np.interp(record[0], cloth[:, 0], cloth[:, 2]) - record[2]))
    return int(np.argmin(gaps)), min(gaps)


def _along(cloth):
    """The arc length at each of a ribbon's knots."""
    return np.concatenate(((0.,), np.cumsum(np.linalg.norm(np.diff(cloth, axis=0), axis=1))))


def _ahead(shots):
    """How fast W1's bead ran along its ribbon ahead of the cloth, tick by tick, inside the view."""
    speeds = []
    for a, b in zip(shots, shots[1:]):
        first, second = _records(a), _records(b)
        if len(first) and len(second) and second[0, 0] < first[0, 0] and abs(first[0, 0]) < 10.:
            cloth = _cloth(b, 0)
            carried = first[0, 0] + a.travel - b.travel
            if second[0, 0] < cloth[0, 0]:
                continue                              # past its history: no knots to measure along
            was, now = np.interp((carried, second[0, 0]), cloth[:, 0], _along(cloth))
            speeds.append((was - now) * 90.)
    return speeds


def test_switched_off_publishes_no_beads_and_the_cloth_never_changes():
    off, model = _play(None)
    on, _ = _play(BeadControls('All', echoes=MAX_ECHOES))
    assert model._beads is None and not any(shot.beads for shot in off)
    for without, with_beads in zip(off, on):
        assert (without.packet.payload, without.particles, without.strands, without.pulse) == (
            with_beads.packet.payload, with_beads.particles, with_beads.strands, with_beads.pulse)
    assert any(shot.beads for shot in on)
    assert max(len(shot.beads) for shot in on) <= PAYLOAD_BYTES


def test_a_bead_sits_on_the_cloth_drawn_with_it_and_runs_downstream_ahead_of_it():
    shots, _ = _play(BeadControls('W1', speed=6.))
    before, on_cloth = None, 0
    for shot in shots:
        records = _records(shot)
        if not len(records):
            before = None
            continue
        assert len(records) == 1 and np.isfinite(records).all()
        x, y, _z, radius = (float(v) for v in records[0, :4])
        ribbon, gap = _ribbon_of(shot, records[0])
        assert ribbon == 0 and gap < radius
        on_cloth += 1
        if before is not None:
            moved, carried = x - before[0], before[1] - shot.travel
            assert moved < carried < 0.                              # downstream, and faster than the cloth
        before = (x, shot.travel)
    assert on_cloth > 400


def _band(record, camber):
    """(low, high) world y of the cambered sheet across the ribbon at a bead, sampled edge to edge."""
    across = np.linspace(-1., 1., 401)
    roll, half_width = float(record[10]), float(record[11])
    heights = float(record[1]) + half_width * (across * np.cos(roll) - camber * np.sin(roll) * (1. - across ** 2))
    return heights.min(), heights.max()


@pytest.fixture(scope='module', params=(1., MOST_BREATHING))
def fullest_breath_payloads(request):
    """Camber is applied after playback; share only immutable bead bytes, never a live model."""
    beads = BeadControls('All', size=1.5, echoes=MAX_ECHOES, breathing=request.param)
    shots, _ = _play(beads, [dict(step, breath=1.) for step in _inputs()])
    return tuple(shot.beads for shot in shots)


@pytest.mark.parametrize('camber', (0., .35, 1.))
def test_the_largest_bead_at_its_fullest_breath_stays_inside_the_waveform(camber, fullest_breath_payloads):
    """Operator, 16 Dec: beads "must not escape the waveform, generally travel the center of the waveform"."""
    checked = held_back = 0
    for payload in fullest_breath_payloads[::5]:
        drawn = np.frombuffer(standing(payload, camber), np.float32).reshape(-1, STRIDE)
        for raw, bead in zip(np.frombuffer(payload, np.float32).reshape(-1, STRIDE), drawn):
            y, radius = float(bead[1]), float(bead[3])
            assert y >= radius                                       # never in the floor
            low, high = _band(raw, camber)
            if low < 3. * radius or high - low < .5 * float(raw[11]):
                continue                                             # lifted off the floor, or the sheet is edge-on
            assert low <= y - radius and y + radius <= high
            assert abs(y - .5 * (low + high)) < .02 * (high - low)   # in the middle of what the ribbon shows
            checked += 1
            held_back += radius < .9 * float(raw[3])
    assert checked > 500 and held_back


def test_breathing_swings_the_size_by_its_intensity_and_not_at_all_when_off():
    def radius(breath, amount):
        beads = BeadControls('W1', size=.5, breathing=amount, speed=.5)
        shots, _ = _play(beads, [dict(LOUD, breath=breath)] * 900)
        return max(float(record[3]) for shot in shots[-90:] for record in _records(shot))
    steady = radius(0., 0.)
    assert radius(1., 0.) == steady
    assert radius(0., 1.) / steady == pytest.approx(1. - BREATH, rel=.02)
    assert radius(1., 1.) / steady == pytest.approx(1. + BREATH, rel=.02)
    assert radius(1., .4) / steady == pytest.approx(1. + .4 * BREATH, rel=.02)
    assert MOST_BREATHING > 1.
    for amount in (MOST_BREATHING, 2. * MOST_BREATHING):             # wider than 100 %, and never past its limit
        assert radius(0., amount) / steady == pytest.approx(1. - MOST_BREATHING * BREATH, rel=.02)
        assert radius(1., amount) / steady == pytest.approx(1. + MOST_BREATHING * BREATH, rel=.02)
    assert .74 < 1. - BREATH < 1. + BREATH < 1.26                    # "75%-125% size difference potential"


def test_a_breathing_bead_that_is_switched_off_keeps_its_breath_while_it_fades():
    beads = BeadControls('W1', size=.5, breathing=1., speed=.5)
    level = dict(LOUD, breath=1.)
    shots, model = _play(beads, [level] * 600)
    swollen = float(_records(shots[-1])[0, 3])
    fading, _ = _play(None, [dict(LOUD, breath=.5)] * 30, model=model)      # the runtime stops following it
    sizes = [float(_records(shot)[0, 3]) for shot in fading if len(_records(shot))]
    assert len(sizes) > 10 and sizes == sorted(sizes, reverse=True)
    assert max(a - b for a, b in zip([swollen, *sizes], sizes)) < .05 * swollen      # no step: it only fades


def test_a_breath_rises_with_the_music_at_once_and_settles_slowly():
    from widgets.spotify_visualizer.large_body_breathing import BeadBreathing
    breathing = BeadBreathing()

    def advance(bands, seconds, playing=True):
        places = [breathing.advance(TICK, bands, playing, False) for _ in range(int(seconds * 90))]
        assert all(0. <= place <= 1. for place in places)
        return places
    assert max(advance((0., 0., 0.), 2., playing=False)) == 0.       # silence never moves it: no clock of its own
    soft = advance((.25, .2, .1), 8.)[-1]
    rise = advance((.95, .9, .8), 8.)
    assert rise[-1] > soft + .4
    assert rise[22] > soft + .5 * (rise[-1] - soft)                  # within a quarter of a second
    fall = advance((.25, .2, .1), 8.)
    assert fall[22] > soft + .5 * (rise[-1] - soft) > fall[-1]       # still more than half way up after the same time
    assert max(abs(b - a) for a, b in zip(rise + fall, (rise + fall)[1:])) < .12


def test_the_breath_is_extruded_bubbles_own():
    """The same music moves the Bead's breath and Extruded Bubble's large bubbles through one follower."""
    from widgets.spotify_visualizer.extruded_bubble_simulation import (
        ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput)
    from widgets.spotify_visualizer.large_body_breathing import BeadBreathing
    bubbles, bead, seen = ExtrudedBubbleSimulation(), BeadBreathing(), set()
    controls = ExtrudedBubbleControls(breathing=BeadBreathing.BREATHING, sustained=BeadBreathing.SUSTAINED)
    for tick, step in enumerate(list(_inputs())[:700]):
        playing, ramping = not 300 <= tick < 340, tick < 60
        bubbles.advance(MusicInput(TICK, playing, step['intensity'], (), step['bands'], ramping), controls)
        bead.advance(TICK, step['bands'], playing, ramping)
        assert bead._breath.envelope == bubbles._breath.envelope
        seen.add(round(bead._breath.envelope, 2))
    assert len(seen) > 20


def test_the_settings_reach_the_bead():
    off = _compiled().controls.beads
    on = _compiled(bead_enabled=True, bead_path='W3', bead_size=.8, bead_echoes=4, bead_echo_spacing=2.5,
                   bead_idle=False, bead_idle_speed=2., bead_speed=9., bead_speed_reactivity=1.5,
                   bead_breathing_amount=.6).controls.beads
    assert off is None
    assert on == BeadControls('W3', .8, 9., 1.5, 4, 2.5, False, 2., 0.)  # an intensity alone does not breathe
    assert _compiled(bead_enabled=True, bead_breathing=True, bead_breathing_amount=.6).controls.beads.breathing == .6


def test_the_frame_runtime_breathes_only_while_asked():
    from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime

    def run(amount):
        runtime, breaths = WaveformRibbonFrameRuntime(), []
        controls = _controls(BeadControls('W1', breathing=amount))
        for tick in range(400):
            runtime.advance(onsets=(), now_ts=tick * TICK, playing=True, identity=(1, 2, 3), source_identity=(2, 3),
                            controls=controls, body_bands=(.9, .8, .7) if tick > 200 else (.2, .2, .1), intensity=.7,
                            loudness=8., presence=1.)
            if runtime._model._beads is not None:                    # none before the cloth is ready
                breaths.append(runtime._model._beads.breath)
        return runtime, breaths
    runtime, breaths = run(1.)
    assert runtime._breathing is not None and breaths[-1] > breaths[-205] + .3
    runtime, breaths = run(0.)
    assert runtime._breathing is None and set(breaths) == {.5}


@pytest.mark.parametrize('path', PATHS)
def test_the_path_says_which_ribbons_carry_a_bead(path):
    count = 3
    steps = _steady(dict(bands=(.4, .4, .4), intensity=.5, presence=1.), 40.)
    shots, model = _play(BeadControls(path, speed=14.), steps, count=count)
    ribbons = [{_ribbon_of(shot, record)[0] for record in _records(shot)} for shot in shots[200::7]]
    seen = set().union(*ribbons)
    if path == 'All':
        assert seen == set(range(count)) and max(len(_records(shot)) for shot in shots) == count
    elif path == 'Shuffle':
        assert seen == set(range(count)) and max(len(_records(shot)) for shot in shots) == 1
        assert model._beads.serial >= count
    else:
        assert seen == {min(PATHS.index(path) - 1, count - 1)}       # beyond Ribbon Count: the last one shown


def test_shuffle_changes_ribbon_on_every_pass():
    controls = _controls(BeadControls('Shuffle', speed=20.), count=4)
    model, taken, serial = WaveformDynamics(controls), [], -1
    for step in _steady(dict(bands=(.4, .4, .4), intensity=.5, presence=1.), 60.):
        model.advance(TICK, **step, controls=controls, view_span=VIEW)
        beads = model._beads
        if beads is not None and beads.slots[0] is not None and beads.serial != serial:
            serial = beads.serial
            taken.append(beads.slots[0][0])
    assert len(taken) > 8
    assert all(a != b for a, b in zip(taken, taken[1:]))
    assert len(set(taken)) == 4


@pytest.mark.parametrize('echoes', (0, 1, 5, MAX_ECHOES))
def test_echoes_follow_at_even_distances_each_smaller_and_dimmer(echoes):
    beads = BeadControls('W1', echoes=echoes, size=.7, echo_spacing=1.8)
    shots, _ = _play(beads, _steady(LOUD, 12.))
    full = [shot for shot in shots if len(_records(shot)) == echoes + 1 and abs(_records(shot)[:, 0]).max() < 12.]
    assert full
    shot = full[len(full) // 2]
    records = _records(shot)
    cloth = _cloth(shot, 0)
    along = np.interp(records[:, 0], cloth[:, 0], _along(cloth))
    assert np.allclose(np.diff(along), beads.echo_spacing * beads.size, atol=.02)     # behind it, evenly along the cloth
    assert (np.diff(records[:, 3]) < 0.).all() and (np.diff(records[:, 9]) < 0.).all()
    assert (records[:, 3] > .25 * records[0, 3]).all()                                # the last one still reads


def _clearance(amount):
    """The nearest two neighbours of the longest, closest train come along the ribbon at its fullest breath, in sums of
    their radii: 1 is touching."""
    beads = BeadControls('W1', echoes=MAX_ECHOES, echo_spacing=MIN_SPACING, breathing=amount)
    shots, _ = _play(beads, [dict(step, breath=1., presence=1.) for step in _inputs()])
    nearest = []
    for shot in shots:
        records = _records(shot).astype(float)
        if len(records) > 1:
            cloth = _cloth(shot, 0)
            gaps = np.diff(np.interp(records[:, 0], cloth[:, 0], _along(cloth)))
            nearest.append((gaps / (records[1:, 3] + records[:-1, 3])).min())
    assert len(nearest) > 300
    return min(nearest)


def test_two_beads_never_touch_even_at_the_fullest_breath(monkeypatch):
    import core.waveform_ribbon_beads as owner
    at_full = _clearance(1.)
    assert at_full > 1. and _clearance(MOST_BREATHING) == pytest.approx(at_full, abs=.02)
    # Negative control: the widest breath on the spacing that only holds for 100 %.
    monkeypatch.setattr(owner, 'least_spacing', lambda breathing: MIN_SPACING)
    assert _clearance(MOST_BREATHING) < 1.


@pytest.mark.parametrize('amount', (0., 1., MOST_BREATHING))
def test_the_echoes_keep_their_distance_while_the_bead_breathes(amount):
    """The least distance follows the intensity, never the breath, and up to 100 % it is the slider's own."""
    def distances(breath):
        beads = BeadControls('W1', echoes=4, echo_spacing=MIN_SPACING, breathing=amount)
        shots, _ = _play(beads, [dict(LOUD, breath=breath(tick)) for tick in range(900)])
        found = []
        for shot in shots[200:]:
            records = _records(shot)
            if len(records) == 5 and abs(records[:, 0]).max() < 12.:
                cloth = _cloth(shot, 0)
                found.extend(np.diff(np.interp(records[:, 0], cloth[:, 0], _along(cloth))) / beads.size)
        assert len(found) > 100
        return found
    still, pumping = distances(lambda tick: .5), distances(lambda tick: float(tick // 30 % 2))
    assert max(still + pumping) - min(still + pumping) < .06
    least = float(np.median(still))
    assert least == pytest.approx(MIN_SPACING, abs=.02) if amount <= 1. else least > MIN_SPACING + .02


def test_music_quickens_and_brightens_the_bead_at_once_and_lets_go_slowly():
    controls = _controls(BeadControls('W1', speed_reactivity=1.))
    model = WaveformDynamics(controls)
    quiet = dict(bands=(.05, .05, .05), intensity=.1, presence=1.)

    def advance(level, seconds):
        for step in _steady(level, seconds):
            model.advance(TICK, **step, controls=controls, view_span=VIEW)
        return model._beads.pace, model._beads.slots[0][1][0][3]
    still, loud = advance(quiet, 12.), advance(LOUD, 4.)
    assert all(after > before + .2 for before, after in zip(still, loud))
    # From the follower's own ends: what it has covered of the way after the same short time, up and down.
    from core.waveform_ribbon_beads import GLOW_ATTACK, GLOW_DECAY, PACE_ATTACK, PACE_DECAY
    assert GLOW_ATTACK * 5. < GLOW_DECAY and PACE_ATTACK * 5. < PACE_DECAY
    let_go = advance(quiet, .25)
    assert all(value > before + .5 * (top - before) for before, top, value in zip(still, loud, let_go))
    assert all(value < before + .2 * (top - before) for before, top, value in zip(still, loud, advance(quiet, 14.)))


@pytest.mark.parametrize('reactivity', (0., 1.))
def test_speed_reactivity_is_the_only_thing_that_makes_music_hurry_the_bead(reactivity):
    beads = BeadControls('W1', speed=4., speed_reactivity=reactivity)

    def pace(level):
        shots, _ = _play(beads, _steady(level, 30.), flow_speed=2., retain_from=900)
        return float(np.median(_ahead(shots)))
    quiet, loud = pace(dict(bands=(.1, .1, .1), intensity=.1, presence=1.)), pace(LOUD)
    assert loud == pytest.approx(quiet, rel=.05) if reactivity == 0. else loud > 1.3 * quiet


def test_an_idle_bead_runs_at_idle_speed_and_a_playing_one_at_speed():
    def pace(level, speed, idle_speed):
        beads = BeadControls('W1', speed=speed, idle_speed=idle_speed, speed_reactivity=0.)
        return float(np.median(_ahead(_play(beads, _steady(level, 30.), retain_from=900)[0])))
    for speed, idle_speed in ((3., 8.), (12., 1.)):
        assert pace(SILENT, speed, idle_speed) == pytest.approx(idle_speed, rel=.05)
        assert pace(LOUD, speed, idle_speed) == pytest.approx(speed, rel=.05)


def test_a_bead_eases_between_its_two_speeds_and_takes_a_new_one_live():
    """Music starts and stops while the bead is in the view: its speed crosses from one to the other, never at once."""
    slow, fast = .5, 3.
    beads = BeadControls('W1', speed=fast, idle_speed=slow, speed_reactivity=0.)
    crossings = {'up': 0, 'down': 0}
    warmup = _steady(SILENT, 8.)
    _shots, model = _play(beads, warmup, flow_speed=1., retain_from=len(warmup))
    for _ in range(8):
        for way, level, seconds in (('up', LOUD, 1.5), ('down', SILENT, 3.)):
            shots, model = _play(beads, _steady(level, seconds), model=model, flow_speed=1.)
            speeds = np.asarray(_ahead(shots))
            if len(speeds) < len(shots) - 1:
                continue                                             # it left the view meanwhile
            assert abs(np.diff(speeds)).max() < .08 * (fast - slow)
            assert (speeds[-1] - speeds[0]) * (1. if way == 'up' else -1.) > .6 * (fast - slow)
            crossings[way] += 1
    assert all(crossings.values())
    live, _ = _play(replace(beads, idle_speed=5.), _steady(SILENT, 30.), model=model)
    assert np.median(_ahead(live)) == pytest.approx(5., rel=.05)     # the same bead, from the next tick on


def test_a_bead_that_fades_out_in_silence_keeps_its_speed():
    """Bead While Idle off: there is no idle bead, so nothing reads Idle Speed."""
    def fading(idle_speed):
        beads = BeadControls('W1', speed=3., idle_speed=idle_speed, speed_reactivity=0., idle=False)
        shots, model = _play(beads, _steady(LOUD, 5.))
        for _ in range(200):
            if len(_records(shots[-1])) and 4. < _records(shots[-1])[0, 0] < 9.:
                return _play(beads, _steady(SILENT, 12.), model=model)[0]
            shots, model = _play(beads, _steady(LOUD, .1), model=model)
        raise AssertionError('the bead never came into the view')
    slow, fast = fading(.1), fading(20.)
    assert [shot.beads for shot in slow] == [shot.beads for shot in fast]
    assert len(_records(slow[0])) and not len(_records(slow[-1]))
    speeds = _ahead(slow)
    assert len(speeds) > 60 and speeds == pytest.approx([3.] * len(speeds), rel=.05)


def test_bead_while_idle_fades_when_it_is_switched_in_silence():
    beads = BeadControls('W1', idle=True)

    def light(shot):
        return max((float(record[7]) for record in _records(shot)), default=0.)
    shots, model = _play(beads, _steady(SILENT, 40.))
    last, full = light(shots[-1]), max(map(light, shots))
    for idle in (False, True):
        shots, model = _play(replace(beads, idle=idle), _steady(SILENT, 1.2), model=model)
        lights = [last, *map(light, shots)]
        assert max(abs(b - a) for a, b in zip(lights, lights[1:])) < .1 * full
        assert lights[-1] > .9 * full if idle else lights[-1] < .02
        last = lights[-1]


def test_the_whole_of_speed_reactivity_reaches_the_motion():
    """Nothing on the way flattens its upper end: at one level the gain grows with the setting, up to the slider's top.
    Without music it does nothing."""
    top = require_mode_settings('waveform_ribbon').control('waveform_ribbon_bead_speed_reactivity').high
    assert _compiled(bead_enabled=True, bead_speed_reactivity=top).controls.beads.speed_reactivity == top

    def pace(level, reactivity):
        beads = BeadControls('W1', speed=3., idle_speed=3., speed_reactivity=reactivity)
        return float(np.median(_ahead(_play(beads, _steady(level, 25.), retain_from=900)[0])))
    steady, most, lower = (pace(LOUD, reactivity) for reactivity in (0., top, top * 2. / 3.))
    assert most > lower > steady
    assert (most - steady) / (lower - steady) == pytest.approx(1.5, rel=.05)
    assert pace(SILENT, top) == pytest.approx(3., rel=.05)


def test_the_fastest_bead_there_is_still_makes_whole_passes():
    """Speed and Speed Reactivity at their tops and the loudest music: every pass crosses the view in steps far smaller
    than it, the echoes keep their distance, and Shuffle goes on to another ribbon each time."""
    spec = require_mode_settings('waveform_ribbon')
    speed, reactivity = (spec.control('waveform_ribbon_bead_' + key).high for key in ('speed', 'speed_reactivity'))
    beads = BeadControls('Shuffle', speed=speed, speed_reactivity=reactivity, echoes=5)
    controls = _controls(beads, count=4)
    model, passes, last, trains = WaveformDynamics(controls), [], None, 0
    for tick in range(20 * 90):
        shot = model.advance(TICK, **LOUD, hit=1. if tick % 36 == 0 else 0., controls=controls, view_span=VIEW)
        owner = model._beads
        if owner is None or owner.slots[0] is None:
            continue
        ribbon, ((x, *_),) = owner.slots[0][:2]
        if last is None or owner.serial != last:
            passes.append((ribbon, []))
            last = owner.serial
        if abs(x) < VIEW[1]:
            passes[-1][1].append(x)
        records = _records(shot)
        if len(records) == 6 and abs(records[:, 0]).max() < 12.:
            cloth = _cloth(shot, ribbon)
            along = np.interp(records[:, 0], cloth[:, 0], _along(cloth))
            assert np.allclose(np.diff(along), beads.echo_spacing * beads.size, atol=.02)
            trains += 1
    whole = passes[1:-1]
    assert len(whole) > 10 and trains > 50
    assert all(a != b for (a, _), (b, _) in zip(whole, whole[1:]))
    for _ribbon, places in whole:
        steps = -np.diff(places)
        assert len(places) > 10 and steps.min() > 0. and steps.max() < .1 * (VIEW[1] - VIEW[0])


def test_the_spec_offers_idle_speed_under_bead_while_idle_and_the_motions_own_breathing_limit():
    spec = require_mode_settings('waveform_ribbon')
    prefix = 'waveform_ribbon_bead_'
    idle, speed, own = (spec.control(prefix + key) for key in ('idle', 'speed', 'idle_speed'))
    keys = [control.key for control in spec.controls]
    assert keys.index(own.key) == keys.index(idle.key) + 1 and own.bucket == idle.bucket
    assert set(own.when) == {(prefix + 'enabled', True), (idle.key, True)}
    assert own.low < speed.low and own.high >= speed.high
    assert spec.control(prefix + 'breathing_amount').high == MOST_BREATHING


def test_silence_leaves_one_small_bead_or_none():
    for echoes in (0, MAX_ECHOES):
        shots, model = _play(BeadControls('W1', echoes=echoes, idle=True), _steady(LOUD, 6.) + _steady(SILENT, 30.))
        visible = [_records(shot) for shot in shots[-1800:] if len(_records(shot))]
        assert visible and max(len(records) for records in visible) == 1
        awake = max(_records(shot)[:, 3].max() for shot in shots[:540] if len(_records(shot)))
        assert max(records[0, 3] for records in visible) < awake
        assert max(records[0, 7] for records in visible) > .5         # modestly bright, not gone
    shots, _ = _play(BeadControls('W1', idle=False), _steady(LOUD, 6.) + _steady(SILENT, 30.))
    assert any(len(_records(shot)) for shot in shots[:540])
    assert not any(len(_records(shot)) for shot in shots[-900:])


def test_an_idle_bead_does_not_wait_for_the_echoes_nobody_sees():
    """The longest train there is, in silence: the lone bead is back soon after it leaves."""
    beads = BeadControls('W1', size=1.5, idle_speed=5., echoes=MAX_ECHOES, echo_spacing=5.)
    shots, model = _play(beads, _steady(SILENT, 60.))
    seen = [bool(len(_records(shot))) for shot in shots]
    gaps = ''.join('x' if visible else '.' for visible in seen[seen.index(True):]).split('x')
    assert model._beads.serial >= 3 and max(map(len, gaps)) < 6 * 90


def test_a_travel_direction_change_dims_the_beads_with_their_ribbons():
    from core.waveform_ribbon_beads import dimmed
    shots, _ = _play(BeadControls('All', echoes=2), _steady(LOUD, 4.))
    payload = next(shot.beads for shot in reversed(shots) if shot.beads)
    half, whole = (np.frombuffer(part, np.float32).reshape(-1, STRIDE) for part in (dimmed(payload, .5), payload))
    assert np.allclose(half[:, (7, 9)], .5 * whole[:, (7, 9)]) and dimmed(payload, 1.) == payload
    places = [column for column in range(STRIDE) if column not in (7, 9)]
    assert np.array_equal(half[:, places], whole[:, places]) and dimmed(b'', .5) == b''


def test_nothing_pops_inside_the_view():
    """The switch, another path and another Ribbon Count all fade the bead; a pass starts and ends out of sight."""
    level = dict(bands=(.5, .5, .5), intensity=.6, presence=1.)
    stages = ((BeadControls('All'), 3), (BeadControls('W2'), 3), (BeadControls('All'), 4), (BeadControls('All'), 2),
              (None, 2), (BeadControls('W1'), 2), (BeadControls('Shuffle'), 4))
    model, before, worst, seen = None, {}, 0., 0
    for beads, count in stages:
        controls = _controls(beads, count=count)
        model = model or WaveformDynamics(controls)
        for step in _steady(level, 6.):
            records = _records(model.advance(TICK, **step, controls=controls, view_span=VIEW))
            slots = [] if model._beads is None else model._beads.slots
            now = {}
            for index, slot in enumerate(slots):
                if slot is not None:
                    light = [float(r[7]) for r in records if abs(r[0] - slot[1][0][0]) < 1e-4]
                    now[index] = slot[1][0][0], light[0] if light else 0.
            for index in now.keys() | before.keys():
                places = [state[index][0] for state in (now, before) if index in state]
                if all(abs(x) < VIEW[1] for x in places):
                    worst = max(worst, abs(now.get(index, (0., 0.))[1] - before.get(index, (0., 0.))[1]))
                    seen += 1
            before = now
        if beads is not None and beads.path == 'All':
            assert sum(slot is not None for slot in model._beads.slots) == count       # the count's beads, no more
    assert seen > 1000
    assert worst < .12


def test_a_switched_off_bead_fades_out_and_is_then_dropped():
    shots, model = _play(BeadControls('W1'), _steady(LOUD, 5.))
    assert len(_records(shots[-1]))
    fading, model = _play(None, _steady(LOUD, 3.), model=model)
    lights = [float(_records(shot)[0, 7]) for shot in fading if len(_records(shot))]
    assert len(lights) > 10 and lights == sorted(lights, reverse=True)
    assert model._beads is None and not fading[-1].beads


def test_the_bead_survives_the_studios_exact_step_state():
    from ui.studio.replay_engine import StepState
    beads = BeadControls('Shuffle', echoes=2)
    warmup = list(_inputs())[:500]
    _shots, model = _play(beads, warmup, retain_from=len(warmup))
    rest = list(_inputs())[500:]
    state = StepState(None, keep=(), owners=(model,))
    first = [shot.beads for shot in _play(beads, rest, model=model)[0]]
    state.restore()
    again = [shot.beads for shot in _play(beads, rest, model=model)[0]]
    assert first == again and any(first)


def _places(direction, seconds=14., **bead):
    """Per tick, the history x of every bead that shows (no echoes)."""
    shots, _ = _play(BeadControls('W1', .4, 6., 0., 0, direction=direction, **bead), _steady(LOUD, seconds))
    return [np.sort(_records(shot)[:, 0]) for shot in shots]


@pytest.fixture(scope='module')
def centre_in_payloads():
    """Two independent claims about the same 1,260-tick run; bytes retain the original float32 precision."""
    return tuple(places.tobytes() for places in _places('Centre In'))


@pytest.fixture
def centre_in_places(centre_in_payloads):
    # Each consumer gets its own container; frombuffer's byte-backed arrays are read-only.
    return [np.frombuffer(payload, np.float32) for payload in centre_in_payloads]


def test_each_direction_runs_its_own_way(centre_in_places):
    """One bead for the two plain ways, a pair for the two Centre ways; which way each one moves, from the picture."""
    for direction, expected in (('Head To Tail', (-1,)), ('Tail To Head', (1,)), ('Centre Out', (-1, 1)),
                                ('Centre In', (1, -1))):
        places = centre_in_places if direction == 'Centre In' else _places(direction)
        assert max(map(len, places)) == len(expected), direction
        ways = set()
        for before, after in zip(places, places[1:]):
            if len(before) == len(after) == len(expected) and np.abs(after - before).max() < .5:
                ways.add(tuple(np.sign(after - before).astype(int)))
        assert expected in ways, direction
        if direction == 'Centre In':
            assert (-1, 1) in ways                    # after they met: past each other, each still on its way
        else:
            assert ways == {expected}, direction


@pytest.mark.parametrize('direction', ('Head To Tail', 'Tail To Head'))
def test_a_bead_crosses_the_whole_view_where_the_history_is_shorter(direction, monkeypatch):
    """A slow stream or a very wide card: the ribbon is drawn on past its history, and so runs the bead."""
    def crossing():
        shots, _ = _play(BeadControls('W1', .4, 14., 0., 0, direction=direction), _steady(LOUD, 11.), view=view)
        shots = [shot for shot in shots if shot.packet.instances]
        first = min(_cloth(shot, 0)[0, 0] for shot in shots)
        assert first > view[0] + 4.                   # the history really is short of it
        places = np.concatenate([_records(shot)[:, 0] for shot in shots])
        return places.min(), places.max()
    view = (-44., 44., 7.5)
    low, high = crossing()
    assert low < view[0] and high > view[1], (low, high)
    monkeypatch.setattr('core.waveform_ribbon_beads.reaching', lambda knots, *_: knots)
    assert crossing()[0] > view[0] + 1.               # the control: held to the history, it stops short


def test_past_its_history_a_bead_sits_on_the_ribbon_as_it_is_drawn():
    """The drawn cloth there is ``cloth_values``, the shader's own continuation."""
    shots, _ = _play(BeadControls('W1', .4, 14., 0., 6), _steady(LOUD, 11.), view=(-44., 44., 7.5))
    worst, past = 0., 0
    for shot in shots:
        packet = shot.packet
        if not packet.instances:
            continue
        path = np.frombuffer(packet.payload, np.float32).reshape(packet.instances, -1, 4)[0]
        count, start, capacity = int(path[0, 0]), int(path[1, 1]), int(path[1, 2])
        knots = path[4:].reshape(-1, KNOT_ROWS, 4)[(start + np.arange(count)) % capacity]
        origin = np.asarray(packet.world_origin, float) + (shot.head_x - shot.travel, 0., 0.)
        records = _records(shot)
        records = records[records[:, 0] < origin[0] + knots[0, 0, 0]]
        if len(records):
            drawn = cloth_values(knots, records[:, 0] - origin[0], phase=float(path[1, 3]), wave=float(path[3, 3]))
            worst = max(worst, float(np.abs(records[:, 1:3] - drawn[:, :2] - origin[1:]).max()))
            past += len(records)
    assert past > 200 and worst < .02, (past, worst)


def test_a_centre_in_pair_meets_in_the_middle_at_one_pace(centre_in_places):
    gaps = [(places[1] - places[0], places.mean()) for places in centre_in_places if len(places) == 2]
    gap, middle = min(gaps)
    assert gap < .5 and abs(middle) < 1.5, (gap, middle)


def test_a_pair_shares_its_ribbon_and_starts_a_pass_together():
    shots, model = _play(BeadControls('Shuffle', .4, 14., 0., 0, direction='Centre In'), _steady(LOUD, 14.), count=3)
    assert model._beads.serial > 1
    for shot in shots[::45]:
        records = _records(shot)
        assert len({_ribbon_of(shot, record)[0] for record in records}) <= 1


@pytest.mark.parametrize('direction', sorted(WAYS))
def test_no_direction_pops_a_bead_into_view(direction):
    shots, _ = _play(BeadControls('W1', .4, 9., .5, 3, direction=direction), _steady(LOUD, 12.))
    new = 0.
    for before, after in zip(shots, shots[1:]):
        old, now = _records(before), _records(after)
        for record in now:
            near = old[np.abs(old[:, 0] - record[0]) < .6] if len(old) else old
            if not len(near) and abs(record[0]) < VIEW[1]:
                new = max(new, float(record[7]))
    assert new < .12, new


def test_a_new_direction_fades_the_bead_out_first():
    one, two = (BeadControls('W1', .4, 6., 0., 0, direction=way) for way in ('Head To Tail', 'Tail To Head'))
    shots, model = _play(one, _steady(LOUD, 6.))
    before = _records(shots[-1])[0]
    after, _ = _play(two, _steady(LOUD, 1.), model=model)
    light = [float(_records(shot)[:, 7].max()) if shot.beads else 0. for shot in after]
    assert light[0] > .5*before[7] and min(light) < .05
    assert max(abs(b - a) for a, b in zip(light, light[1:])) < .12


def test_controls_refuse_what_the_settings_cannot_hold():
    for wrong in (dict(path='W5'), dict(echoes=MAX_ECHOES + 1), dict(echoes=1.5), dict(size=0.), dict(speed=float('nan')),
                  dict(speed_reactivity=-1.), dict(idle_speed=-1.)):
        with pytest.raises(ValueError):
            BeadControls(**wrong)
