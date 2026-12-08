"""Extruded Bubble's own logical simulation (``widgets/spotify_visualizer/extruded_bubble_simulation.py``): pure,
deterministic, driven only by the inputs it is given (no Qt, GL or clock of its own). Control values here are the
test's own, never presets or defaults."""
from __future__ import annotations

import math

import pytest

from widgets.spotify_visualizer.extruded_bubble_simulation import (
    BUBBLE_STRIDE,
    CLUSTER_STRIDE,
    MAX_BUBBLES,
    ExtrudedBubbleControls,
    ExtrudedBubbleSimulation,
    MusicInput,
    stream_vector,
)

STEP = 1.0 / 60.0


def _music(dt, playing, intensity=0.0, onsets=()):
    """Synthetic bands explicitly enter the same input branch as production."""
    return MusicInput(dt, playing, intensity, onsets, (intensity,) * 3)


def _run(simulation, controls, seconds, *, intensity=0.5, onsets_every=0.0, kind="kick"):
    snapshot = None
    steps = int(round(seconds / STEP))
    for i in range(steps):
        onsets = ((kind, 1.0),) if onsets_every and i % int(onsets_every / STEP) == 0 else ()
        snapshot = simulation.advance(_music(STEP, True, intensity, onsets), controls)
    return snapshot


def _records(snapshot):
    values = snapshot.bubbles
    return [values[i:i + BUBBLE_STRIDE] for i in range(0, len(values), BUBBLE_STRIDE)]


@pytest.mark.parametrize('large', [True, False])
def test_reaction_handles_have_independent_quiet_and_crest_authority(large):
    from widgets.spotify_visualizer.extruded_bubble_simulation import _reaction_scale, _LARGE_REACTION, _SMALL_REACTION
    policy = _LARGE_REACTION if large else _SMALL_REACTION
    scale = lambda pair, drive: _reaction_scale(pair,drive,*policy)
    assert scale((.15,.3),0.) == scale((.15,.9),0.)
    # The quiet handle is a contraction depth, monotonic over its whole travel (it once turned back above .15).
    rests = [scale((i/20,.8),0.) for i in range(21)]
    assert rests == sorted(rests, reverse=True) and rests[0] == 1. and rests[-1] < rests[1]
    assert scale((.05,.8),1.) == scale((.15,.8),1.)
    assert scale((.15,.9),1.) > scale((.15,.3),1.)
    for drive in (0.,.1,.5,.9,1.):
        assert scale((0.,0.),drive) == 1.
    samples = [scale((.15,.8),i/100) for i in range(101)]
    assert samples == sorted(samples)
    assert max(b-a for a,b in zip(samples,samples[1:])) < .1


def test_class_calibration_retains_large_contraction_and_strong_small_excursion():
    from widgets.spotify_visualizer.extruded_bubble_simulation import _reaction_scale, _LARGE_REACTION, _SMALL_REACTION
    # Full quiet handle: large contracts far deeper than small, which keeps a readable rest.
    large_rest, small_rest = (_reaction_scale((1.,.6),0.,*p) for p in (_LARGE_REACTION, _SMALL_REACTION))
    assert 0 < large_rest < .2 and large_rest < small_rest < .5
    # The loud handle is the crest above nominal, independent of the rest.
    for policy in (_LARGE_REACTION, _SMALL_REACTION):
        crest = _reaction_scale((.2,.6),1.,*policy)
        assert crest == pytest.approx(_reaction_scale((.9,.6),1.,*policy)) and crest > 2.


def test_light_and_particle_release_extension_is_bounded_without_changing_attacks(monkeypatch):
    import widgets.spotify_visualizer.extruded_bubble_simulation as module
    original = module._follow
    calls = []
    def follow(current,target,dt,attack,release):
        calls.append((attack,release))
        return original(current,target,dt,attack,release)
    monkeypatch.setattr(module,'_follow',follow)
    controls = ExtrudedBubbleControls(large_count=(0,0),mid_count=(0,0))
    sim = ExtrudedBubbleSimulation(34)
    sim._rays = .8
    sim._emission = .9
    state = sim.advance(MusicInput(.1,False),controls)
    assert (.12,.98) in calls  # .83s silence release plus the 150ms ceiling
    assert (.08,1.65) in calls
    assert state.rays == pytest.approx(.8*math.exp(-.1/.98))
    calls.clear()
    sim.advance(MusicInput(.1,True,body_bands=(1.,1.,1.)),controls)
    assert (.12,pytest.approx(.696)) in calls  # .58s plus 20%
    assert (.08,.3) in calls


def test_the_same_inputs_give_the_same_frames():
    controls = ExtrudedBubbleControls()
    first = _run(ExtrudedBubbleSimulation(7), controls, 4.0, onsets_every=0.5)
    second = _run(ExtrudedBubbleSimulation(7), controls, 4.0, onsets_every=0.5)
    assert first == second
    other = _run(ExtrudedBubbleSimulation(8), controls, 4.0, onsets_every=0.5)
    assert other.bubbles != first.bubbles


def test_the_population_follows_the_passage_between_its_quiet_and_loud_counts():
    controls = ExtrudedBubbleControls(large_count=(4.0, 12.0), mid_count=(10.0, 40.0), collision_scope="off")

    def live(snapshot, large):
        return sum(1 for r in _records(snapshot) if r[4] > 0.5 and ((r[3] >= 0.07) == large))

    simulation = ExtrudedBubbleSimulation(3)
    quiet = _run(simulation, controls, 12.0, intensity=0.0)
    assert 9 <= len(_records(quiet)) <= 22                     # about 4 + 10
    loud = _run(simulation, controls, 25.0, intensity=1.0)
    assert 40 <= len(_records(loud)) <= MAX_BUBBLES             # grew toward 12 + 40, upstream, never a burst
    assert loud.level > 0.9 and quiet.level < 0.1


def test_bubbles_travel_along_the_stream_direction_and_stay_near_the_volume():
    for around, height in ((0.0, 0.0), (90.0, 0.0), (35.0, 30.0)):
        controls = ExtrudedBubbleControls(stream_direction=(around, height), drift=(0.0, 0.0), sway=0.0,
                                          collision_scope="off")
        simulation = ExtrudedBubbleSimulation(11)
        before = {r[6]: r[:3] for r in _records(_run(simulation, controls, STEP))}
        after = {r[6]: r[:3] for r in _records(_run(simulation, controls, 1.0))}
        shared = [k for k in before if k in after]
        dx = sum(after[k][0] - before[k][0] for k in shared) / len(shared)
        dy = sum(after[k][1] - before[k][1] for k in shared) / len(shared)
        dz = sum(after[k][2] - before[k][2] for k in shared) / len(shared)
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        expected = stream_vector(around, height)
        assert sum(a * b for a, b in zip((dx / length, dy / length, dz / length), expected)) > 0.99
        for x, y, z, radius, *_rest in _records(_run(simulation, controls, 10.0)):
            assert abs(x) < 25 and abs(y) < 15 and abs(z) < 25


def test_clean_body_onset_grows_large_bubbles_and_smoothing_softens_the_release():
    controls = ExtrudedBubbleControls(breathing=(0.1, 0.3), collision_scope="off")
    simulation = ExtrudedBubbleSimulation(5)
    calm = _run(simulation, controls, 3.0, intensity=0.)
    large_ids = {b.ident for b in simulation._bubbles if b.large}
    kicked = simulation.advance(_music(STEP, True, 0.5, (("kick", 1.0),)), controls)
    assert kicked.flash > calm.flash + 0.5
    baseline = {int(r[6]): r[5] for r in _records(calm) if int(r[6]) in large_ids}
    for _ in range(12):
        kicked = simulation.advance(_music(STEP, True, 0.5), controls)
    changes = [r[5] - baseline[int(r[6])] for r in _records(kicked) if int(r[6]) in baseline]
    assert changes and min(changes) > 0.1  # eased onset growth, not a positive-only radius floor
    soft = ExtrudedBubbleSimulation(5)
    snappy = ExtrudedBubbleSimulation(5)
    for sim, smoothing in ((soft, 1.0), (snappy, 0.0)):
        c = ExtrudedBubbleControls(breathing=(0.1, 0.3), collision_scope="off", smoothing=smoothing)
        _run(sim, c, 3.0)
        sim.advance(_music(STEP, True, 0.5, (("kick", 1.0),)), c)
    after_soft = _run(soft, ExtrudedBubbleControls(collision_scope="off", smoothing=1.0), 0.3)
    after_snappy = _run(snappy, ExtrudedBubbleControls(collision_scope="off", smoothing=0.0), 0.3)
    assert after_soft.flash == pytest.approx(after_snappy.flash)  # display smoothing MUST NOT smooth transients
    assert after_soft.bubbles[3] != pytest.approx(after_snappy.bubbles[3])  # only displayed radius differs


def test_discrete_event_tails_cannot_hold_sizes_up_at_identical_body_input():
    controls = ExtrudedBubbleControls(large_count=(2,2),mid_count=(4,4),
        breathing=(.15,.6),small_pulse=(.15,.8),stream_speed=(0,0),drift=(0,0),sway=0,collision_scope="off")
    plain, accented = ExtrudedBubbleSimulation(23), ExtrudedBubbleSimulation(23)
    for i in range(480):
        bands=(.6,.4,.2) if i<240 else (.25,.2,.1)
        a=plain.advance(MusicInput(STEP,True,1.,(),bands),controls)
        events=(("kick",1.),("snare",1.)) if i%30==0 else ()
        b=accented.advance(MusicInput(STEP,True,1.,events,bands),controls)
        assert a.bubbles[3::8]==b.bubbles[3::8]
    assert b.rays>a.rays and b.shimmer>a.shimmer  # events retain their motion/light consumers


def test_vocal_phrase_changes_are_not_masked_by_held_bass_in_large_bodies():
    controls=ExtrudedBubbleControls(large_count=(2,2),mid_count=(0,0),breathing=(.15,.6),
        stream_speed=(0,0),drift=(0,0),sway=0,collision_scope="off")
    sim=ExtrudedBubbleSimulation(24)
    for _ in range(480):
        before=sim.advance(MusicInput(STEP,True,1.,(),(.6,.1,.05)),controls)
    states=[sim.advance(MusicInput(STEP,True,1.,(),(.6,.75,.3)),controls) for _ in range(24)]
    assert max(s.bubbles[5] for s in states)>before.bubbles[5]+.5


def test_very_quiet_phrase_release_has_no_threshold_jump_and_stays_gentle():
    controls=ExtrudedBubbleControls(large_count=(2,2),mid_count=(2,2),breathing=(.15,.6),small_pulse=(.15,.8),
        stream_speed=(0,0),drift=(0,0),sway=0,collision_scope="off")
    results=[]
    for level in (.00999,.01001):
        sim=ExtrudedBubbleSimulation(25)
        _run(sim,controls,1.,intensity=.8)
        states=[sim.advance(MusicInput(STEP,True,1.,(),(level,)*3),controls) for _ in range(60)]
        results.append(states[-1])
        assert 1+states[-1].bubbles[5]>.3  # no rapid collapse into silence
    assert max(abs(a-b) for a,b in zip(results[0].bubbles[5::8],results[1].bubbles[5::8]))<.003


def test_soft_large_breathes_downward_instead_of_carrying_a_generic_hold():
    controls=ExtrudedBubbleControls(large_count=(2,2),mid_count=(0,0),breathing=(1.,.6),
        sustained=1.,stream_speed=(0,0),drift=(0,0),sway=0,collision_scope="off")
    sim=ExtrudedBubbleSimulation(26)
    for _ in range(360):sim.advance(MusicInput(STEP,True,1.,(),(.1,.1,.05)),controls)
    # EB's body feed is a fixed real scale (beat_engine.get_extruded_bubble_body_bands):
    # (.35,.4,.2) is now about p5-p10 of real playing music, where large deliberately
    # stays contracted. The onset step uses the pooled real-music median passage.
    peak=max(1.+sim.advance(MusicInput(STEP,True,1.,(),(.6,.55,.35)),controls).bubbles[5] for _ in range(24))
    held=_run(sim,controls,6.,intensity=.2)
    assert peak>1.3 and 1.+held.bubbles[5]<.5
    assert held.sustain<.01  # soft music never acquires loud-passage hold


def test_changing_vocals_inside_held_bass_drives_body_lanes_while_master_drift_holds_its_passage():
    controls=ExtrudedBubbleControls(large_count=(2,2),mid_count=(4,4),breathing=(.15,.6),small_pulse=(.15,.8),
        stream_speed=(.05,.5),drift=(.1,.9),emission=(.1,.9),sway=0,collision_scope="off")
    sim=ExtrudedBubbleSimulation(27)
    usual=.65  # Deliberately hold the standalone simulation's passage input.
    for _ in range(720):
        before=sim.advance(MusicInput(STEP,True,usual,(),(.9,.1,.05)),controls)
    states=[sim.advance(MusicInput(STEP,True,usual,(),(.9,.8,.5)),controls) for _ in range(36)]
    # Max-level would be exactly .9 throughout: a shared max cannot explain
    # these changes, and no discrete onset is injected.
    assert all(abs(s.level-before.level)<1e-9 for s in states)
    assert max(sim._body_small_envelope,0)>0.4
    for name,minimum in (('stream_speed',.1),('emission',.10),('rays',.1)):
        assert max(getattr(s,name) for s in states)>getattr(before,name)+minimum,name
    # Master Drift's handles are passage endpoints. Runtime ingress derives that
    # passage from the body feed; this component test intentionally fixes it.
    assert all(s.drift == pytest.approx(before.drift) for s in states)
    for _ in range(720):
        held=sim.advance(MusicInput(STEP,True,usual,(),(.9,.8,.5)),controls)
    kinds={b.ident:b.large for b in sim._bubbles}
    small=[1.+r[5] for r in _records(held) if not kinds[int(r[6])]]
    big=[1.+r[5] for r in _records(held) if kinds[int(r[6])]]
    assert small and max(small)<1.1 and big and min(big)>1.5


def _crowded(collision, scope="all"):
    return ExtrudedBubbleControls(large_count=(20.0, 20.0), mid_count=(60.0, 60.0), collision=collision,
                                  collision_scope=scope, stream_speed=(0.1, 0.1))


def test_only_fuse_joins_bubbles_into_clusters_of_at_most_three():
    from copy import deepcopy
    from dataclasses import replace
    controls = ExtrudedBubbleControls(large_count=(4.,4.), mid_count=(0.,0.),
        collision=(1.,0.,0.), stream_speed=(0.,0.), drift=(0.,0.), sway=0.)
    seed = ExtrudedBubbleSimulation(2)
    seed.advance(_music(STEP,True,.5),controls)
    # Four mature, known contacts: equal shared stream speeds no longer create
    # random size-dependent catchups in a sparse tank. Exercise production contact
    # discovery and response, including the refused fourth cluster member.
    assert len(seed._bubbles) == 4
    for i,bubble in enumerate(seed._bubbles):
        bubble.x,bubble.y,bubble.z = i*.25*bubble.current_radius,0.,0.
        bubble.alpha=1.
    simulation=deepcopy(seed)
    snapshot=simulation.advance(_music(STEP,True,.5),controls)
    clusters = [snapshot.clusters[i:i + CLUSTER_STRIDE] for i in range(0, len(snapshot.clusters), CLUSTER_STRIDE)]
    assert clusters
    assert all(2 <= c[0] <= 3 for c in clusters)
    assert max(c[0] for c in clusters) == 3
    records = _records(snapshot)
    for c in clusters:                                     # members point back at their cluster and touch
        members = [records[int(i)] for i in c[1:1 + int(c[0])]]
        assert len({m[7] for m in members}) == 1 and members[0][7] >= 0
    none = deepcopy(seed).advance(_music(STEP,True,.5),replace(controls,collision=(0.,0.,1.)))
    assert none.clusters == ()


def test_only_pop_fades_bubbles_out_and_only_bounce_leaves_nothing_overlapping():
    popping = ExtrudedBubbleSimulation(4)
    seen_pop = False
    controls = _crowded((0.0, 1.0, 0.0))
    for _ in range(int(6.0 / STEP)):
        snapshot = popping.advance(_music(STEP, True, 0.5, ()), controls)
        seen_pop = seen_pop or any(0.0 < r[4] < 1.0 and r[3] > 0 for r in _records(snapshot))
    assert seen_pop and snapshot.clusters == ()
    bouncing = _run(ExtrudedBubbleSimulation(4), _crowded((0.0, 0.0, 1.0)), 6.0)
    records = [r for r in _records(bouncing) if r[4] > 0.9]
    overlaps = 0
    for i, a in enumerate(records):
        for b in records[i + 1:]:
            if math.dist(a[:3], b[:3]) < (a[3] + b[3]) * 0.6:
                overlaps += 1
    assert overlaps <= 2                                   # pushed apart (a fresh arrival may just be meeting)


def test_collision_off_lets_bubbles_pass_through_and_scope_picks_who_collides():
    passing = _run(ExtrudedBubbleSimulation(4), _crowded((1.0, 0.0, 0.0), scope="off"), 6.0)
    assert passing.clusters == () and all(r[7] == -1.0 for r in _records(passing))
    big_only = _run(ExtrudedBubbleSimulation(4), _crowded((1.0, 0.0, 0.0), scope="big"), 8.0)
    records = _records(big_only)
    for c in (big_only.clusters[i:i + CLUSTER_STRIDE] for i in range(0, len(big_only.clusters), CLUSTER_STRIDE)):
        for slot in c[1:1 + int(c[0])]:
            assert records[int(slot)][3] >= 0.06          # only large bubbles fused


def test_silence_keeps_a_gentle_idle_and_reset_starts_over():
    simulation = ExtrudedBubbleSimulation(9)
    idle = None
    for _ in range(120):
        idle = simulation.advance(_music(STEP, False), ExtrudedBubbleControls())
    assert idle.count > 0 and idle.level == 0.0 and idle.stream_speed > 0.0
    simulation.reset()
    assert simulation.time == 0.0
    restarted = simulation.advance(_music(STEP, False), ExtrudedBubbleControls())
    fresh = ExtrudedBubbleSimulation(9).advance(_music(STEP, False), ExtrudedBubbleControls())
    assert restarted == fresh


# --- the frame runtime ------------------------------------------------------------------------------------------

def _onset(serial, kind="kick", magnitude=1.5, loudness=12.0, presence=1.0):
    from widgets.spotify_visualizer.transient_bus import MusicalOnset
    return MusicalOnset(serial, 0.0, kind, 1.0, magnitude, loudness, presence)


def _capture(runtime, now, onsets=(), *, identity=(1, 2, 3), source=(2, 3), playing=True):
    return runtime.advance(onsets=onsets, now_ts=now, playing=playing, identity=identity,
                           source_identity=source, controls=ExtrudedBubbleControls(), body_bands=(0.6,) * 3)


def test_the_runtime_steps_on_logical_time_takes_each_onset_once_and_fences_activations():
    from widgets.spotify_visualizer.extruded_bubble_frame_runtime import ExtrudedBubbleFrameRuntime, MAX_STEP_SECONDS

    runtime = ExtrudedBubbleFrameRuntime(1)
    assert _capture(runtime, 100.0).time == 0.0                       # the first capture only starts the clock
    assert _capture(runtime, 100.05).time == pytest.approx(0.05)
    assert _capture(runtime, 105.0).time == pytest.approx(0.05 + MAX_STEP_SECONDS)   # a stall never leaps
    kicked = _capture(runtime, 105.02, (_onset(7),))
    assert kicked.flash > 0.5 and runtime.onset_serial == 7
    again = _capture(runtime, 105.04, (_onset(7),))                    # the same onset is not taken twice
    assert again.flash < kicked.flash
    quiet = _capture(runtime, 105.06, (_onset(8, loudness=0.1, presence=0.05),))
    assert runtime.onset_serial == 8 and quiet.flash < kicked.flash  # a near-silent onset barely counts
    # A new activation, or a clock that went back, starts over.
    assert _capture(runtime, 106.0, identity=(1, 2, 4), source=(2, 4)).time == 0.0
    _capture(runtime, 106.1, identity=(1, 2, 4), source=(2, 4))
    assert _capture(runtime, 50.0, identity=(1, 2, 4), source=(2, 4)).time == 0.0
    # A source that is not ready is silent: no level, no onsets.
    silent = [_capture(runtime, 50.0 + i * 0.05, (_onset(20 + i),), source=(9, 9), identity=(1, 2, 4)) for i in range(3)]
    assert silent[-1].level == 0.0 and silent[-1].flash < 0.2      # only the idle sway, no onsets taken
    runtime.retire()
    assert _capture(runtime, 60.0, identity=(1, 2, 4), source=(2, 4)) is None



def test_stream_speed_rises_quickly_decays_slowly_and_never_jumps_or_stops():
    controls = ExtrudedBubbleControls(stream_speed=(0.04, 0.2), collision_scope="off")
    simulation = ExtrudedBubbleSimulation(6)
    speeds = []
    for i in range(int(4.0 / STEP)):                               # quiet
        speeds.append(simulation.advance(_music(STEP, True, 0.0), controls).stream_speed)
    quiet = speeds[-1]
    for i in range(int(4.0 / STEP)):                               # a saturated passage with a hit every beat
        onsets = (("kick", 1.0),) if i % 30 == 0 else ()
        speeds.append(simulation.advance(_music(STEP, True, 1.0, onsets), controls).stream_speed)
    loud = speeds[-1]
    rise = next(i for i, s in enumerate(speeds[int(4.0 / STEP):]) if s > quiet + 0.6 * (loud - quiet))
    for i in range(int(6.0 / STEP)):                               # the music stops
        speeds.append(simulation.advance(_music(STEP, False), controls).stream_speed)
    assert loud > quiet * 2.5
    assert rise * STEP < 1.6                                       # quick attack
    one_second_later = speeds[int(8.0 / STEP) + int(1.0 / STEP)]
    assert one_second_later > quiet + 0.55 * (loud - quiet)        # slow decay: most of it still there after 1 s
    assert speeds[-1] > 0.0                                        # never a sudden stop
    steps = [abs(b - a) for a, b in zip(speeds, speeds[1:])]
    span = max(speeds) - min(speeds)
    # Never a jump: a beat's surge eases in over about a tenth of a second (no frame moves it by 8% of its span).
    assert max(steps) < 0.08 * span


def test_active_stream_speed_endpoints_are_literal_without_an_inner_plateau():
    from core.constants.extruded_bubble_world import WORLD_UNIT

    controls = ExtrudedBubbleControls(large_count=(0, 0), mid_count=(0, 0),
                                      stream_speed=(0.035, 0.21))
    low, high = (value * WORLD_UNIT for value in controls.stream_speed)
    # A cold join at each held level seeds the follower without carrying another level's history.
    speeds = [
        ExtrudedBubbleSimulation(6).advance(_music(STEP, True, level), controls).stream_speed
        for level in (0.0, 0.05, 0.2, 0.4, 0.6, 0.8, 0.9, 0.95, 1.0)
    ]
    assert speeds[0] == pytest.approx(low)
    assert speeds[-1] == pytest.approx(high)
    assert all(a < b for a, b in zip(speeds, speeds[1:]))


def test_active_stream_accelerates_faster_than_it_releases():
    from core.constants.extruded_bubble_world import WORLD_UNIT

    controls = ExtrudedBubbleControls(large_count=(0, 0), mid_count=(0, 0),
                                      stream_speed=(0.035, 0.21))
    simulation = ExtrudedBubbleSimulation(6)
    soft_passage = _music(STEP, True, 0.25)
    loud_passage = _music(STEP, True, 0.95)
    loud_simulation = ExtrudedBubbleSimulation(6)
    for _ in range(360):
        quiet = simulation.advance(soft_passage, controls).stream_speed
        loud = loud_simulation.advance(loud_passage, controls).stream_speed
    high = controls.stream_speed[1] * WORLD_UNIT
    midpoint = quiet + 0.5 * (loud - quiet)
    rising = [simulation.advance(loud_passage, controls).stream_speed for _ in range(120)]
    falling = [simulation.advance(soft_passage, controls).stream_speed for _ in range(360)]
    assert max(rising + falling) <= high
    assert rising[30] > midpoint
    assert next(i for i, speed in enumerate(falling) if speed < midpoint) > 2 * next(
        i for i, speed in enumerate(rising) if speed > midpoint
    )


def test_travel_is_the_distance_the_stream_carried_the_water_so_procedural_layers_never_jump():
    """The bead chains and snow move by ``travel`` (the integral of stream speed on the logical clock), not by time x
    the current speed: a change of speed changes how fast it grows, never where it is."""
    controls = ExtrudedBubbleControls(stream_speed=(0.04, 0.2), collision_scope="off")
    simulation = ExtrudedBubbleSimulation(6)
    previous = simulation.advance(_music(STEP, True, 0.0), controls)
    expected = previous.travel
    for i in range(int(6.0 / STEP)):
        intensity = 0.0 if i < 120 else 1.0                       # a sudden loud passage
        onsets = (("kick", 1.0),) if i % 30 == 0 else ()
        snapshot = simulation.advance(_music(STEP, True, intensity, onsets), controls)
        expected += snapshot.stream_speed * STEP
        assert snapshot.travel > previous.travel                  # always moving on
        assert snapshot.travel - previous.travel <= max(previous.stream_speed, snapshot.stream_speed) * STEP * 1.0001
        previous = snapshot
    assert previous.travel == pytest.approx(expected, rel=1e-9)

def _lane_offsets(snapshot, stream):
    """Each bubble's distance across the stream from its nearest lane."""
    ax, ay = -stream[1], stream[0]
    length = math.hypot(ax, ay)
    offsets = []
    for record in _records(snapshot):
        across = (record[0] * ax + record[1] * ay) / length
        offsets.append(abs(across - round(across / 2.34) * 2.34))
    return offsets


def test_columns_line_bubbles_up_along_the_stream():
    stream = stream_vector(40.0, 0.0)
    lined = ExtrudedBubbleControls(columns=1.0, stream_direction=(40.0, 0.0), drift=(0.0, 0.0), sway=0.0,
                                   collision_scope="off")
    loose = ExtrudedBubbleControls(columns=0.0, stream_direction=(40.0, 0.0), drift=(0.0, 0.0), sway=0.0,
                                   collision_scope="off")
    lined_offsets = _lane_offsets(_run(ExtrudedBubbleSimulation(9), lined, 0.5), stream)
    loose_offsets = _lane_offsets(_run(ExtrudedBubbleSimulation(9), loose, 0.5), stream)
    assert sum(lined_offsets) / len(lined_offsets) < 0.3 * sum(loose_offsets) / len(loose_offsets)


def test_the_rays_move_through_a_saturated_passage_rise_quickly_fall_slowly_and_never_stutter():
    """The passage level holds at 1 through loud music; the rays' driver must still move with its hits, stay below
    the top, and never step abruptly."""
    controls = ExtrudedBubbleControls(collision_scope="off")
    simulation = ExtrudedBubbleSimulation(5)
    quiet = _run(simulation, controls, 4.0, intensity=0.0)
    baseline = ExtrudedBubbleSimulation(5)
    _run(baseline, controls, 4.0, intensity=0.0)
    rays, shimmer, without_hits = [], [], []
    for i in range(int(10.0 / STEP)):                               # saturated, a hit every 0.75 s
        onsets = (("kick", 1.0),) if i % 45 == 0 else ()
        snapshot = simulation.advance(_music(STEP, True, 1.0, onsets), controls)
        rays.append(snapshot.rays)
        shimmer.append(snapshot.shimmer)
        without_hits.append(baseline.advance(_music(STEP,True,1.0),controls).rays)
    assert rays[int(0.6 / STEP)] > quiet.rays + 0.4                 # quick attack
    held = rays[int(4.0 / STEP):]
    assert max(held) < 1.0                                          # never on the top
    # Full body + passage saturates the held driver. Hits must still add an
    # accent versus the same held source without them; a required oscillation
    # span would conflict with the absolute held-light contract.
    assert any(hit > flat + 1e-6 for hit,flat in zip(held,without_hits[int(4.0/STEP):]))
    # Never a jump: even the quick attack out of silence takes several frames to cross a tenth of the range.
    assert max(abs(b - a) for a, b in zip(rays, rays[1:])) < 0.1
    assert all(b > a for a, b in zip(shimmer, shimmer[1:]))         # the shimmer runs on, never back
    loud = rays[-1]
    after = _run(simulation, controls, 1.0, intensity=0.0)
    assert after.rays > quiet.rays + 0.4 * (loud - quiet.rays)      # slow decay


def test_the_shimmer_runs_faster_on_the_hits():
    controls = ExtrudedBubbleControls(collision_scope="off")
    calm, busy = ExtrudedBubbleSimulation(2), ExtrudedBubbleSimulation(2)
    calm_start = _run(calm, controls, 2.0, intensity=0.6).shimmer
    busy_start = _run(busy, controls, 2.0, intensity=0.6).shimmer
    calm_gain = _run(calm, controls, 4.0, intensity=0.6).shimmer - calm_start
    busy_gain = _run(busy, controls, 4.0, intensity=0.6, onsets_every=0.5).shimmer - busy_start
    assert busy_gain > 1.5 * calm_gain > 0.0


def test_drift_and_emission_follow_music_then_settle_without_an_idle_size_oscillator():
    controls = ExtrudedBubbleControls(drift=(0.2, 0.9), emission=(0.1, 0.9), collision_scope="off", idle=0.6)
    simulation = ExtrudedBubbleSimulation(4)
    quiet = _run(simulation, controls, 5.0, intensity=0.0)
    loud = _run(simulation, controls, 6.0, intensity=1.0)
    # Idle emission now retains its authored .1 endpoint rather than the former
    # motion-attenuated .025; the active response must still span over .5.
    assert loud.drift > quiet.drift + 0.5 and loud.emission > quiet.emission + 0.5
    for _ in range(1440):
        idle = simulation.advance(_music(STEP, False), controls)
    assert idle.flash < 1e-5
    assert 0.0 < idle.stream_speed < loud.stream_speed * 0.5    # bubbles keep drifting slowly at rest
    assert idle.emission == pytest.approx(controls.emission[0], abs=1e-5)
    assert all(r[5] < 0 for r in _records(idle))


def test_idle_particle_amount_keeps_the_authored_quiet_endpoint_without_motion_attenuation():
    for amount in (0., .1, .4):
        controls = ExtrudedBubbleControls(emission=(amount, amount), collision_scope="off")
        simulation = ExtrudedBubbleSimulation(4)
        for _ in range(540):
            idle = simulation.advance(_music(STEP, False), controls)
        assert idle.emission == pytest.approx(amount, abs=1e-7)


@pytest.mark.parametrize('surface_scene',[False,True])
def test_settled_idle_keeps_source_births_constant_size_and_physical_exits(surface_scene):
    controls=ExtrudedBubbleControls(large_count=(2,2),mid_count=(2,2),
        breathing=(.15,.6),small_pulse=(.15,.8),stream_speed=(.25,.25),
        stream_path=(0.,-1.,-.5,0.,1.,-.5),surface_scene=surface_scene,
        drift=(0.,0.),sway=0.,collision_scope='off')
    simulation=ExtrudedBubbleSimulation(12)
    seen=set();first=set();last_y={};radii={};saw_exit=False
    for step in range(3000):  # Five physical minutes; no real-time waiting.
        state=simulation.advance(_music(.1,False),controls)
        for bubble in simulation._bubbles:
            if bubble.ident not in seen:
                assert bubble.y < -8.  # Genuine Source admission, including after old IDs leave.
                seen.add(bubble.ident)
            if step==100:first.add(bubble.ident)
            if bubble.ident in last_y:
                assert bubble.y > last_y[bubble.ident]
                assert bubble.visual_radius==pytest.approx(radii[bubble.ident],abs=1e-10)
            last_y[bubble.ident]=bubble.y;radii[bubble.ident]=bubble.visual_radius
            if bubble.leaving:
                saw_exit=True
                assert bubble.y >= (9. if surface_scene else 8.)
        assert state.level==0 and state.stream_speed>0
    assert first and saw_exit and len(seen)>len(first)
    assert first.isdisjoint({b.ident for b in simulation._bubbles})


def test_sustained_response_holds_large_loud_bodies_but_does_not_inflate_held_smalls():
    from dataclasses import replace
    controls = ExtrudedBubbleControls(large_count=(2, 2), mid_count=(4, 4),
        breathing=(.15,.6),small_pulse=(0.15, 0.8),stream_speed=(0,0),drift=(0,0),sway=0,collision_scope="off")
    cold, supported = ExtrudedBubbleSimulation(12), ExtrudedBubbleSimulation(12)
    low = _run(cold, replace(controls, sustained=0), 12, intensity=0.8)
    high = _run(supported, replace(controls, sustained=1), 12, intensity=0.8)
    large = lambda snap: snap.bubbles[5]
    small = lambda snap: snap.bubbles[2*8+5]
    assert high.sustain > 0.8
    assert large(high) > large(low) + 1.
    assert small(high)==pytest.approx(small(low),abs=.002)
    assert 1.+small(high)<1.1  # near nominal smalls, distinct from sustained large bodies
    later = _run(supported, replace(controls, sustained=1), 4, intensity=0.8)
    assert abs(small(later)-small(high))<.002  # constant sound holds; no fabricated per-bubble sine


def test_large_size_tracks_changing_body_bands_even_when_presence_stays_saturated():
    controls = ExtrudedBubbleControls(large_count=(8, 8), mid_count=(0, 0),
        breathing=(0.15, 0.6), collision_scope="off")
    sim = ExtrudedBubbleSimulation(14)
    values = []
    for i in range(600):
        bass = 0.2 if i % 60 < 30 else 0.75
        snap = sim.advance(MusicInput(STEP, True, 1, (), (bass, 0.1, 0.05)), controls)
        values.append(sum(r[5] for r in _records(snap)) / snap.count)
    assert min(values[-120:]) < 0 and max(values[-120:]) > 0.5



def test_nothing_pins_flat_at_the_top_of_its_range():
    from widgets.spotify_visualizer.extruded_bubble_simulation import _soft_top
    assert _soft_top(0.5) == 0.5
    assert 0.8 < _soft_top(0.95) < _soft_top(1.2) < _soft_top(3.0) < 1.0      # still rising, never flat on 1


def test_large_contracts_deeply_while_small_keeps_a_readable_nonpulsing_rest():
    from widgets.spotify_visualizer.extruded_bubble_simulation import _reaction_scale, _LARGE_REACTION, _SMALL_REACTION
    controls = ExtrudedBubbleControls(large_count=(8, 8), mid_count=(16, 16), collision_scope="off",
                                     breathing=(.15, .6), small_pulse=(.15, .8),
                                     stream_speed=(0, 0), drift=(0, 0))   # resting contraction only, no travel
    sim = ExtrudedBubbleSimulation(88)
    snap = _run(sim, controls, 20, intensity=0)
    bases = {b.ident: (b.radius,b.large) for b in sim._bubbles}
    assert snap.count == 24
    for r in _records(snap):
        nominal, large = bases[int(r[6])]
        rest = _reaction_scale(controls.breathing if large else controls.small_pulse, 0.,
                               *(_LARGE_REACTION if large else _SMALL_REACTION))
        assert r[3]/nominal == pytest.approx(rest) and rest < 1.


def test_resting_sway_velocity_is_slow_as_well_as_its_phase():
    controls = ExtrudedBubbleControls(large_count=(8,8),mid_count=(0,0),stream_speed=(0,0),
                                     drift=(0,0),sway=1.,collision_scope="off")
    sim=ExtrudedBubbleSimulation(19)
    before=_run(sim,controls,20,intensity=0)
    after=_run(sim,controls,1,intensity=0)
    previous={r[6]:r for r in _records(before)}
    shifts=[math.dist(r[:3],previous[r[6]][:3]) for r in _records(after) if r[6] in previous]
    assert shifts and max(shifts)<.045  # world conversion: the same slow velocity at the fixed reference depth


def test_full_normalized_bands_cannot_extrapolate_beyond_authored_population_range():
    controls=ExtrudedBubbleControls(large_count=(0,4),mid_count=(20,50),stream_speed=(0,0),
                                   drift=(0,0),sway=0,collision_scope="off")
    sim=ExtrudedBubbleSimulation(36)
    for _ in range(1200):
        snap=sim.advance(MusicInput(STEP,True,1.,(),(1.,1.,1.)),controls)
        assert 0 <= snap.level <= 1
        assert sum(b.large for b in sim._bubbles) <= 4
        assert sum(not b.large for b in sim._bubbles) <= 50
    assert snap.count == 54


def test_target_reversal_waits_for_retiring_slots_without_exceeding_the_large_ceiling():
    controls=ExtrudedBubbleControls(large_count=(0,4),mid_count=(0,0),stream_speed=(0,0),
                                   drift=(0,0),sway=0,collision_scope="off")
    sim=ExtrudedBubbleSimulation(2)
    _run(sim,controls,3,intensity=1)
    before={b.ident for b in sim._bubbles}
    low=_run(sim,controls,.35,intensity=0)
    # Target reduction closes new admissions, preserving every in-flight ID;
    # retirement/fade occurs only on reaching the physical EOL or world edge.
    assert low.count == 4 and {b.ident for b in sim._bubbles} == before
    assert all(not b.leaving for b in sim._bubbles)
    for _ in range(120):
        snap=sim.advance(MusicInput(STEP,True,1.,(),(1.,1.,1.)),controls)
        assert snap.count<=4  # old code reached five while the old pair was still fading
    # A zero-speed stream cannot reach End, so the original identities remain;
    # their slots MUST prevent admission beyond the authored cap.
    assert {b.ident for b in sim._bubbles} == before


def test_water_and_bead_motion_are_slow_in_idle_and_speed_up_during_playback_without_phase_jumps():
    controls = ExtrudedBubbleControls(stream_speed=(0.0625, 0.2), idle=0.5, collision_scope="off")
    sim = ExtrudedBubbleSimulation(101)
    def segment(playing, intensity, seconds):
        data = []
        for _ in range(round(seconds / STEP)):
            data.append(sim.advance(_music(STEP, playing, intensity), controls))
        assert all(b.motion_phase >= a.motion_phase and b.travel >= a.travel
                   for a, b in zip(data, data[1:]))
        return (data[-1].motion_phase - data[-61].motion_phase,
                5.0 / 9.0 * (data[-1].travel - data[-61].travel))
    quiet_surface, quiet_beads = segment(False, 0.0, 5.0)
    loud_surface, loud_beads = segment(True, 1.0, 9.0)
    assert quiet_surface < 0.35 and quiet_beads < 0.4
    assert loud_surface > quiet_surface * 4.0
    assert loud_beads > quiet_beads * 2.5
    segment(False, 0.0, 12.0)  # gentle release, no reversal or snap to another phase


@pytest.mark.parametrize("fate, second_alpha", [("pop", 1.0), ("leave", 1.0), ("pop", .7), ("leave", .7)])
def test_a_formation_pops_and_retires_as_one(fate, second_alpha):
    """Formations never unfuse (operator, 8 Dec): one member popping (a Pop collision picks one) or leaving (per
    member at the water surface, end plane or world edge) takes the whole formation, at the same step and the same
    opacity, so a fused surface never fades on one side. A member still fading in when it fused (alpha .7) keeps its
    share and reaches zero at the same step. Control: the same start without fusion fades one alone."""
    from copy import deepcopy
    from dataclasses import replace
    controls = ExtrudedBubbleControls(large_count=(2., 2.), mid_count=(0., 0.), collision=(1., 0., 0.),
                                      stream_speed=(0., 0.), drift=(0., 0.), sway=0.)
    seed = ExtrudedBubbleSimulation(2)
    seed.advance(_music(STEP, True, .5), controls)
    assert len(seed._bubbles) == 2
    for i, bubble in enumerate(seed._bubbles):
        bubble.x, bubble.y, bubble.z = i * .25 * bubble.current_radius, 0., 0.
        bubble.alpha = 1.

    def run(simulation, controls):
        first, second = simulation._bubbles[0], simulation._bubbles[1]
        second.alpha = second_alpha
        if fate == "pop":
            first.pop_alpha, first.popping = first.alpha, 0.0
        else:
            first.leaving = True
        alphas = []
        for _ in range(int(4.0 / STEP)):
            simulation.advance(_music(STEP, True, .5), controls)
            alphas.append((first.alpha, second.alpha))
        return alphas

    fused = deepcopy(seed)
    fused.advance(_music(STEP, True, .5), controls)
    assert fused._clusters and fused._bubbles[0].cluster == fused._bubbles[1].cluster >= 0
    members = {b.ident for b in fused._bubbles}
    alphas = run(fused, controls)
    assert all(b == pytest.approx(a * second_alpha, abs=1e-9) for a, b in alphas)  # one fade, in proportion
    assert next(i for i, (a, _b) in enumerate(alphas) if a == 0.0) == next(i for i, (_a, b) in enumerate(alphas)
                                                                           if b == 0.0)  # gone at the same step
    assert alphas[0][0] < 1.0 and alphas[-1] == (0.0, 0.0) and fused._clusters == {}
    assert not members & {b.ident for b in fused._bubbles}  # both retired (the inlet may refill with new ones)
    apart = deepcopy(seed)
    bounce = replace(controls, collision=(0., 0., 1.))
    apart.advance(_music(STEP, True, .5), bounce)
    assert not apart._clusters
    control = run(apart, bounce)
    assert control[-1][0] == 0.0 and control[-1][1] == 1.0  # unfused: only the one fades
