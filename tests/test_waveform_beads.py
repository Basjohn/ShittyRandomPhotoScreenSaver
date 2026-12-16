"""Waveform's Bead (operator, 16 Dec): the motion owner (``core.waveform_ribbon_beads``) on the mode's logical clock.

Behaviour, on the frozen test settings and seeded music: the cloth is untouched, a bead runs downstream on the cloth it
is drawn with, the path picks its ribbon, echoes follow evenly and shrink, music quickens and brightens it at once and
lets go slowly, silence leaves one small bead or none, and nothing pops inside the view.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from core.ribbon_packet import KNOT_ROWS
from core.waveform_ribbon_beads import BeadControls, MAX_ECHOES, PATHS, PAYLOAD_BYTES, STRIDE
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


def _play(beads, steps=None, *, view=VIEW, model=None, **changes):
    """(snapshots, model) of ``steps`` (the seeded music by default) under ``beads``."""
    controls = _controls(beads, **changes)
    model = model or WaveformDynamics(controls)
    shots = []
    for step in (_inputs() if steps is None else steps):
        step = dict(step)
        shots.append(model.advance(step.pop('dt', TICK), **step, controls=controls, view_span=view))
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
        assert y >= radius                                           # never in the floor
        if y > 2. * radius:                                          # clear of the floor's soft lower bound
            ribbon, gap = _ribbon_of(shot, records[0])
            assert ribbon == 0 and gap < radius
            on_cloth += 1
        if before is not None:
            moved, carried = x - before[0], before[1] - shot.travel
            assert moved < carried < 0.                              # downstream, and faster than the cloth
        before = (x, shot.travel)
    assert on_cloth > 400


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


@pytest.mark.parametrize('echoes', range(MAX_ECHOES + 1))
def test_echoes_follow_at_even_distances_each_smaller_and_dimmer(echoes):
    beads = BeadControls('W1', echoes=echoes, size=.7, echo_spacing=1.8)
    shots, _ = _play(beads, _steady(LOUD, 12.))
    full = [shot for shot in shots if len(_records(shot)) == echoes + 1 and abs(_records(shot)[:, 0]).max() < 12.]
    assert full
    shot = full[len(full) // 2]
    records = _records(shot)
    cloth = _cloth(shot, 0)
    length = np.concatenate(((0.,), np.cumsum(np.linalg.norm(np.diff(cloth, axis=0), axis=1))))
    along = np.interp(records[:, 0], cloth[:, 0], length)
    assert np.allclose(np.diff(along), beads.echo_spacing * beads.size, atol=.02)     # behind it, evenly along the cloth
    assert (np.diff(records[:, 3]) < 0.).all() and (np.diff(records[:, 9]) < 0.).all()
    assert (records[:, 3] > .25 * records[0, 3]).all()                                # the last one still reads


def test_music_quickens_and_brightens_the_bead_at_once_and_lets_go_slowly():
    controls = _controls(BeadControls('W1', speed_reactivity=1.))
    model = WaveformDynamics(controls)
    quiet = dict(bands=(.05, .05, .05), intensity=.1, presence=1.)

    def advance(level, seconds):
        for step in _steady(level, seconds):
            model.advance(TICK, **step, controls=controls, view_span=VIEW)
        return model._beads.pace, model._beads.slots[0][3]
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
        shots, _ = _play(beads, _steady(level, 30.), flow_speed=2.)
        ahead = []
        for a, b in zip(shots[900:], shots[901:]):
            first, second = _records(a), _records(b)
            if len(first) and len(second) and second[0, 0] < first[0, 0] and abs(first[0, 0]) < 10.:
                cloth = _cloth(b, 0)
                length = np.concatenate(((0.,), np.cumsum(np.linalg.norm(np.diff(cloth, axis=0), axis=1))))
                carried = first[0, 0] + a.travel - b.travel
                ahead.append((np.interp(carried, cloth[:, 0], length) - np.interp(second[0, 0], cloth[:, 0], length)) * 90.)
        return float(np.median(ahead))
    quiet, loud = pace(dict(bands=(.1, .1, .1), intensity=.1, presence=1.)), pace(LOUD)
    assert loud == pytest.approx(quiet, rel=.05) if reactivity == 0. else loud > 1.3 * quiet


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
                    light = [float(r[7]) for r in records if abs(r[0] - slot[1]) < 1e-4]
                    now[index] = slot[1], light[0] if light else 0.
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
    _shots, model = _play(beads, list(_inputs())[:500])
    rest = list(_inputs())[500:]
    state = StepState(None, keep=(), owners=(model,))
    first = [shot.beads for shot in _play(beads, rest, model=model)[0]]
    state.restore()
    again = [shot.beads for shot in _play(beads, rest, model=model)[0]]
    assert first == again and any(first)


def test_controls_refuse_what_the_settings_cannot_hold():
    for wrong in (dict(path='W5'), dict(echoes=MAX_ECHOES + 1), dict(echoes=1.5), dict(size=0.), dict(speed=float('nan')),
                  dict(speed_reactivity=-1.)):
        with pytest.raises(ValueError):
            BeadControls(**wrong)
