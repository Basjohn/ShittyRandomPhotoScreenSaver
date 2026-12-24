"""Neon Lake's Water Swell: the passage raises a sea, the voice a chop on it, a hit runs out as a ring.

What is heard (``neon_swell_runtime``) is read on fixed scales, so the same music does the same later in a song, and
nothing stands at its limit through a loud passage. What is drawn (``neon_swell``) is one shape: the height that lifts
the mesh and the slope the light reads are of the same water. Test-owned music and values, never a preset's.
"""
from __future__ import annotations

import numpy as np
import pytest

from rendering.gl_programs.neon_swell import SWELL_GLSL, SWELL_RING_APART, SWELL_RING_LIFE, SWELL_RINGS
from rendering.gl_programs.steady_clock import steady
from tests.test_scene3d_glsl_mirrors import probe  # noqa: F401  (module-scoped GL probe)
from widgets.spotify_visualizer.neon_swell_runtime import LONGEST_STEP, WaterSwellState, ring_place, sea_level
from widgets.spotify_visualizer.transient_bus import MusicalOnset

STEP = 1.0 / 90.0
QUIET, USUAL, LOUD, LOUDEST = 5.3, 8.4, 11.0, 12.7


class _Song:
    """The swell stepped at the analysis' own rate; ``bands`` and ``voice`` may follow the seconds of a passage."""

    def __init__(self) -> None:
        self.state, self.now, self.serial, self.seen = WaterSwellState(), 10.0, 0, []

    def play(self, seconds, loudness, *, voice=0.4, bands=(0.3, 0.3, 0.3), hits=(), playing=True, step=STEP):
        """``hits``: (seconds into the passage, kind)."""
        at = lambda value, t: value(t) if callable(value) else value  # noqa: E731
        due = sorted(hits)
        for k in range(1, round(seconds / step) + 1):
            t = k * step
            self.now += step
            onsets = []
            while due and due[0][0] <= t:
                self.serial += 1
                onsets.append(MusicalOnset(self.serial, self.now, due.pop(0)[1], 1.0, 2.0, loudness, 1.0))
            self.seen.append(self.state.advance(now_ts=self.now, playing=playing, intensity=0.6, loudness=loudness, voice=at(voice, t),
                                                bands=at(bands, t), onsets=onsets))
        return self.seen[-1]


def _jump(low, high, begins, takes):
    """The bass at ``low``, up to ``high`` within ``takes`` seconds from ``begins`` on, and away again."""
    def bass(t):
        up = min(max((t - begins) / max(takes, 1e-6), 0.0), 1.0)
        return (low + (high - low) * (up if t < begins + takes else np.exp(-(t - begins - takes) / 0.12)), 0.3, 0.3)
    return bass


# ------------------------------------------------------------------------------------------- what is heard

def test_a_louder_passage_raises_a_higher_sea_and_none_reaches_the_top():
    levels = [_Song().play(6.0, loudness).sea for loudness in (0.0, QUIET, USUAL, LOUD, LOUDEST, 2.0 * LOUDEST)]
    assert levels[0] == 0.0 and all(a < b for a, b in zip(levels, levels[1:])) and levels[-1] < 1.0
    assert levels[1] < 0.15 and levels[4] - levels[3] > 0.04           # calm when quiet; the loudest still stands out


def test_the_same_passage_does_the_same_after_a_loud_one():
    fresh, later = _Song(), _Song()
    first = fresh.play(8.0, USUAL)
    later.play(30.0, LOUDEST, voice=0.9)
    after = later.play(8.0, USUAL)
    assert abs(first.sea - after.sea) < 0.01 and abs(first.chop - after.chop) < 1e-3


def test_a_voice_shows_inside_a_held_loud_passage():
    song = _Song()
    song.play(6.0, LOUDEST, voice=0.2)
    before = song.seen[-1]
    song.play(0.35, LOUDEST, voice=0.8)
    sung = song.seen[-1]
    song.play(1.5, LOUDEST, voice=0.2)
    assert sung.chop > before.chop + 0.4 and abs(sung.sea - before.sea) < 0.02
    assert song.seen[-1].chop < before.chop + 0.05
    # It comes at once and goes slowly: a syllable's gap does not blink the path.
    song.play(2.0, LOUDEST, voice=0.8)
    song.play(0.09, LOUDEST, voice=0.0)
    assert song.seen[-1].chop > 0.75 * 0.8


def test_a_harder_hit_leaves_a_stronger_ring_and_a_held_note_none():
    def ring(high):
        song = _Song()
        song.play(3.0, LOUD, bands=(0.3, 0.3, 0.3))
        return song.play(0.5, LOUD, bands=_jump(0.3, high, 0.1, 0.02), hits=[(0.13, "kick")]).rings

    soft, hard = ring(0.48), ring(0.62)
    assert len(soft) == len(hard) == 1 and 0.0 < soft[0][3] < hard[0][3]
    assert ring(0.3) == ()                                              # an onset over a bass that does not move


def test_a_sudden_hit_has_a_steeper_front_than_one_that_swells_and_a_snare_than_a_kick():
    def attack(kind, takes, late=0.0):
        song = _Song()
        song.play(3.0, LOUD, bands=(0.2, 0.2, 0.2))
        bass = _jump(0.2, 0.8, 0.2 - takes, takes)
        return song.play(0.5, LOUD, bands=lambda t: (bass(t)[0],) * 3, hits=[(0.2 + late, kind)]).rings[0][4]

    for kind in ("kick", "snare"):
        assert attack(kind, 0.01) > attack(kind, 0.06) + 0.1
        assert abs(attack(kind, 0.01, late=STEP) - attack(kind, 0.01)) < 0.05      # told a step late it is the same hit
    assert attack("snare", 0.06) > attack("kick", 0.01) + 0.2


def test_one_hits_two_sounds_are_one_ring_and_a_ring_is_spent():
    song = _Song()
    song.play(3.0, LOUD)
    near = SWELL_RING_APART / 3.0
    song.play(0.4, LOUD, bands=_jump(0.3, 0.6, 0.08, 0.02), hits=[(0.11, "kick"), (0.11 + near, "snare")])
    assert len(song.seen[-1].rings) == 1
    song.play(SWELL_RING_LIFE, LOUD)
    assert song.seen[-1].rings == ()
    # However dense the hits, there are no more rings than the shader draws, the newest first.
    beats = [0.05 + 0.1 * k for k in range(60)]
    song.play(6.0, LOUD, bands=lambda t: (0.3 + 0.4 * (((t - 0.03) % 0.1) < 0.04), 0.3, 0.3), hits=[(t, "kick") for t in beats])
    ages = [r[2] for r in song.seen[-1].rings]
    assert 2 < len(ages) <= SWELL_RINGS and ages == sorted(ages)


def test_a_hits_second_sound_raises_its_ring_by_degrees_and_from_the_first_picture_on():
    """A snare close on a kick: the ring that has only begun to show does not stand there whole from one picture to the next."""
    song = _Song()
    song.play(3.0, LOUD, bands=(0.3, 0.3, 0.3))
    song.seen.clear()
    second = 0.13 + 0.8 * SWELL_RING_APART
    song.play(0.8, LOUD, bands=lambda t: (_jump(0.3, 0.5, 0.10, 0.02)(t)[0], 0.3, _jump(0.3, 0.8, second - 0.03, 0.02)(t)[0]),
              hits=[(0.13, "kick"), (second, "snare")])
    rings = [swell.rings[0] for swell in song.seen if swell.rings]
    assert max(len(swell.rings) for swell in song.seen) == 1
    for part in (3, 4):                                                 # its height, and how steep it stands
        shown = np.array([ring[part] for ring in rings])
        grows, steps = shown[-1] - shown[0], np.diff(shown)
        assert grows > 0.2 and steps.min() >= 0.0 and steps.max() < 0.3 * grows
        first = int(np.flatnonzero(steps > 0.0)[0])
        assert shown[first + 6] - shown[0] > 0.6 * grows                # most of it within a fifteenth of a second


def test_rings_begin_about_the_lights_path_and_never_twice_at_one_spot():
    for kind in ("kick", "snare"):
        spots = [ring_place(k, kind, -0.4) for k in range(24)]
        assert all(np.hypot(a[0] - b[0], a[1] - b[1]) > 0.05 for a, b in zip(spots, spots[1:]))
        beside = [x - 0.4 * z for x, z in spots]                       # the path runs to -0.4 for each step (-z) up the lake
        assert min(beside) < 0.0 < max(beside) and abs(np.mean(beside)) < 0.1


def test_the_lake_runs_on_slowly_at_rest_and_faster_within_a_second_of_music():
    song = _Song()
    song.play(4.0, 0.0, playing=False)
    idle = song.seen[-1].clock - song.seen[-91].clock
    song.play(2.0, USUAL)
    second = song.seen[-91].clock - song.seen[-181].clock              # the first second of music
    playing = song.seen[-1].clock - song.seen[-91].clock
    assert 0.2 < idle < 0.6 < second < playing
    song.play(8.0, 0.0, playing=False)
    rest = song.seen[-1]
    assert rest.sea < 0.01 and rest.chop < 0.01 and rest.rings == () and rest.moving
    assert abs((rest.clock - song.seen[-91].clock) - idle) < 0.02      # and settles back


def test_where_the_waves_stand_is_the_songs_own():
    """Two songs of one length, one loud where the other is quiet, meet the same loud bar at other waves."""
    clocks = []
    for passages in ((QUIET, LOUD, LOUD), (LOUD, QUIET, LOUD), (QUIET, QUIET, LOUD)):
        song = _Song()
        for loudness in passages:
            song.play(9.0, loudness)
        clocks.append(song.seen[-1].clock)
    assert clocks[0] - clocks[2] > 2.0 and abs(clocks[0] - clocks[1]) > 0.02


def test_the_lake_begins_at_another_water_each_time_and_a_replay_at_the_same():
    """Two equally loud songs, each from its own start, showed one and the same sea."""
    def begun(at):
        song = _Song()
        song.now = at
        return song.play(9.0, LOUDEST).clock

    clocks = [begun(at) for at in (3.0, 4.0, 77.1, 1041.25, 1042.25)]
    assert min(abs(a - b) for k, a in enumerate(clocks) for b in clocks[k + 1:]) > 0.4
    assert begun(77.1) == clocks[2]


def test_a_stall_or_a_park_moves_no_water():
    song = _Song()
    song.play(3.0, USUAL)
    clock = song.seen[-1].clock
    song.now += 10.0 * LONGEST_STEP
    song.play(STEP, USUAL)
    assert song.seen[-1].clock - clock < 2.0 * STEP
    clock = song.seen[-1].clock
    song.state.rebase_clock()
    song.now += 0.8 * LONGEST_STEP
    song.play(STEP, USUAL)
    assert song.seen[-1].clock == clock


def test_it_is_the_same_water_however_time_is_cut():
    fine, coarse = _Song(), _Song()
    a, b = fine.play(3.0, LOUD, step=1.0 / 180.0), coarse.play(3.0, LOUD, step=1.0 / 45.0)
    assert abs(a.sea - b.sea) < 0.01 and abs(a.chop - b.chop) < 0.01 and abs(a.clock - b.clock) < 0.03


def test_off_nothing_is_heard_and_on_again_starts_calm():
    from widgets.spotify_visualizer.render_state import WATER_STILL
    from widgets.spotify_visualizer.shockwave_frame_runtime import ShockwaveGridFrameRuntime

    runtime = ShockwaveGridFrameRuntime()
    heard = dict(playing=True, intensity=0.6, loudness=LOUDEST, voice=0.8, bands=(0.3, 0.3, 0.3), onsets=())
    for k in range(200):
        on = runtime.advance_water_swell(enabled=True, now_ts=5.0 + k * STEP, **heard)
    assert on.sea > 0.5
    assert runtime.advance_water_swell(enabled=False, now_ts=8.0, **heard) is WATER_STILL
    assert runtime.advance_water_swell(enabled=True, now_ts=8.0 + STEP, **heard).sea == 0.0


# ------------------------------------------------------------------------------------------- what is drawn

#: The swell's text with its uniforms as plain globals, so each sample can have its own.
_GLOBALS = SWELL_GLSL.replace("uniform ", "")
_SET = "uSwell = arg(0); uSwellRings[0] = arg(1); uSwellFronts[0] = arg(2).x; float fine = arg(2).y; vec2 p = arg(3).xy, at = arg(3).zw; vec4 ring; vec3 lamp;"


def _swell(probe, points, *, sea=0.0, chop=0.0, ring=None, front=0.0, on=1.0, time=3.7, finest=0.0,  # noqa: F811
           says="vec4(s.xyz + ring.xyz, s.w)"):
    """At each of ``points``: the running waves' height and slope with the rings' added, and how much of a crest is here."""
    rings, times = 1.0 if ring else 0.0, np.broadcast_to(time, len(points))
    rows = [[(sea, chop, rings, on), ring or (0.0,) * 4, (front, finest), (*p, *steady(t))] for p, t in zip(points, times)]
    return probe.run(_SET + f"vec4 s = basinSwell(p, fine, at, ring, lamp); FragColor = {says};", rows, _GLOBALS)


def _lake(count=600, seed=5):
    return np.random.default_rng(seed).uniform((-1.0, -2.0), (1.0, -0.5), size=(count, 2))


def test_off_there_is_no_swell_whatever_the_music_says(probe):  # noqa: F811
    drawn = _swell(probe, _lake(), sea=0.9, chop=0.9, ring=(0.0, -1.0, 0.3, 1.0), front=1.0, on=0.0)
    assert np.abs(drawn).max() == 0.0


def test_the_slope_the_light_reads_is_the_height_that_lifts_the_mesh(probe):  # noqa: F811
    """But for what changes slowly along a crest (a train's groups, a ring that stands higher here than there)."""
    ring, step = (0.1, -1.1, 0.5, 0.9), 1e-3
    points = np.concatenate([_lake(), np.array(ring[:2]) + 0.27 * np.array([(np.cos(a), np.sin(a)) for a in np.linspace(0, 6.2, 60)])])
    for kind in (dict(sea=0.7, chop=0.6), dict(ring=ring, front=0.5), dict(sea=0.7, chop=0.6, ring=ring, front=0.5)):
        here = _swell(probe, points, **kind)[:, 1:3]
        rise = np.stack([np.subtract(*(_swell(probe, points + sign * np.array(offset), **kind)[:, 0] for sign in (1, -1))) / (2.0 * step)
                         for offset in ((step, 0.0), (0.0, step))], axis=1)
        assert np.abs(rise).max() > 0.1
        assert np.sqrt(((rise - here) ** 2).mean()) < 0.35 * np.sqrt((rise ** 2).mean())
        assert np.corrcoef(rise.ravel(), here.ravel())[0, 1] > 0.94


def test_a_louder_passage_is_a_higher_sea_and_the_voice_lies_on_it(probe):  # noqa: F811
    points = _lake(1500)
    high = [np.ptp(_swell(probe, points, sea=level)[:, 0]) for level in (0.0, 0.1, 0.5, 0.95)]
    assert high[0] == 0.0 and high[1] < 0.25 * high[3] and high[1] < high[2] < high[3]
    calm, sung = (_swell(probe, points, sea=0.1, chop=voice) for voice in (0.0, 0.9))
    slope = [np.hypot(s[:, 1], s[:, 2]).mean() for s in (calm, sung)]
    assert slope[1] > 1.5 * slope[0]


def test_no_spot_of_the_lake_keeps_the_high_waves(probe):  # noqa: F811
    """Through a long loud passage every place along the shore sees the same sea: no hump comes back at one of them."""
    across, times = np.linspace(-1.2, 1.2, 25), np.arange(0.0, 60.0, 0.17)
    points = np.array([(x, -0.8) for _t in times for x in across])
    high = _swell(probe, points, sea=0.95, time=np.repeat(times, len(across)))[:, 0].reshape(len(times), len(across))
    spread = high.std(axis=0)
    assert spread.min() > 0.8 * spread.max(), spread.round(4)


def test_a_rings_light_is_even_all_along_it_and_gone_before_the_ring(probe):  # noqa: F811
    turns = np.linspace(0.0, 2.0 * np.pi, 60, endpoint=False)

    def lamp(age):
        away = 0.50 * age + 0.02 - 0.03                                 # on its lit side, a little behind the crest
        points = np.array([(away * np.cos(a), -1.1 + away * np.sin(a)) for a in turns])
        return _swell(probe, points, sea=0.95, ring=(0.0, -1.1, age, 0.9), front=0.8, says="vec4(lamp, 0.0)")[:, 0]

    lights = [lamp(age) for age in (0.03, 0.4, 0.9, 1.6, 2.2, 0.97 * SWELL_RING_LIFE)]
    assert all(np.ptp(light) < 0.02 for light in lights)
    means = [light.mean() for light in lights]
    assert means[0] < 0.3 and min(means[1:3]) > 0.95 and means[2] > means[3] > means[4] > means[5] and means[5] < 0.03


def test_a_young_rings_light_comes_up_softly_across_it_and_it_soon_is_a_ring_like_the_others(probe):  # noqa: F811
    """At full strength over its whole width it was a stamped band; its strokes only suit it once it is wider."""
    turns = np.linspace(0.0, 2.0 * np.pi, 40, endpoint=False)

    def light(age, off):
        away = 0.50 * age + 0.02 + off
        points = np.array([(away * np.cos(a), -1.1 + away * np.sin(a)) for a in turns])
        drawn = _swell(probe, points, ring=(0.0, -1.1, age, 0.7), front=0.5, says="vec4(lamp, 0.0)")
        return drawn[:, 1].mean(), drawn[:, 2].mean()

    across = [light(0.10, off)[1] for off in np.linspace(0.003, 0.06, 25)]
    assert across[0] < 0.25 and max(across) > 0.8 and np.abs(np.diff(across)).max() < 0.25
    youth = [light(age, 0.02)[0] for age in (0.05, 0.10, 0.30, 0.80)]
    assert youth[0] > 0.95 and youth[1] > 0.95 and 0.0 < youth[2] < 1.0 and youth[3] < 0.05


def test_a_ring_runs_out_from_its_hit_and_calm_water_lies_inside_and_outside_it(probe):  # noqa: F811
    away = np.linspace(0.01, 1.2, 500)
    points = np.stack([away, np.full_like(away, -1.0)], axis=1)

    def height(age, front=0.5, strength=1.0):
        return np.abs(_swell(probe, points, ring=(0.0, -1.0, age, strength), front=front)[:, 0])

    crests = [away[height(age).argmax()] for age in (0.2, 0.5, 0.9)]
    assert crests[0] + 0.05 < crests[1] < crests[2] - 0.05              # it runs
    late = height(0.9)
    assert late[away < 0.1].max() < 0.02 * late.max() and late[away > 0.9].max() < 0.02 * late.max()
    assert height(0.5, strength=0.3).max() < 0.5 * height(0.5, strength=0.9).max()
    # A sudden hit's front is a step, a swelling one's a slope: ahead of the crest the water is reached later.
    ahead = away > crests[1] + 0.03
    assert height(0.5, front=1.0)[ahead].sum() < 0.8 * height(0.5, front=0.0)[ahead].sum()


def test_on_a_high_sea_a_ring_calms_what_it_ran_over_and_stands_above_it(probe):  # noqa: F811
    away, turns = np.linspace(0.02, 1.0, 120), np.linspace(0.0, 2.0 * np.pi, 48, endpoint=False)
    points = np.array([(r * np.cos(a), -1.1 + r * np.sin(a)) for r in away for a in turns])
    hit = (0.0, -1.1, 0.8, 0.9)

    def rough(**kind):
        swell = _swell(probe, points, **kind)
        return np.hypot(swell[:, 1], swell[:, 2]).reshape(len(away), len(turns)).mean(axis=1)

    waves, both, alone = rough(sea=0.95), rough(sea=0.95, ring=hit, front=0.8), rough(ring=hit, front=0.8)
    front = away[alone.argmax()]
    behind, beyond = (away > front - 0.22) & (away < front - 0.14), away > front + 0.26
    assert both[behind].mean() < 0.75 * waves[behind].mean()            # a calm band follows the front
    assert np.allclose(both[beyond], waves[beyond], rtol=0.02)          # what it has not reached runs on
    at = np.abs(away - front) < 0.03
    assert both[at].mean() > 1.3 * both[behind].mean()
    # On a lake with no sea a ring is what it was: nothing in it depends on the waves it would calm.
    calm = _swell(probe, points, sea=0.2, ring=hit, front=0.8) - _swell(probe, points, sea=0.2)
    assert np.allclose(calm[:, :3], _swell(probe, points, ring=hit, front=0.8)[:, :3], atol=2e-4)


def test_waves_finer_than_a_pixel_lie_flat(probe):  # noqa: F811
    near, far = (_swell(probe, _lake(), sea=0.9, chop=0.9, ring=(0.0, -1.0, 0.4, 1.0), finest=finest) for finest in (0.0, 0.5))
    assert np.abs(far[:, :3]).max() < 0.05 * np.abs(near[:, :3]).max()


# ------------------------------------------------------------------------------------------- what the record carries

@pytest.mark.parametrize("bad", [dict(sea=1.2), dict(chop=-0.1), dict(clock=-1.0), dict(rings=((0.0, 0.0, float("nan"), 1.0, 0.0),))])
def test_a_swell_out_of_range_is_refused(bad):
    from dataclasses import replace

    from tests.test_neon_lake_renderer import _snapshot
    from widgets.spotify_visualizer.render_state import WaterSwell

    state = _snapshot().logical.mode_state
    with pytest.raises(ValueError, match="Water Swell"):
        replace(state, water_swell=WaterSwell(**bad))


def test_the_record_carries_the_lakes_own_clock_only_under_the_swell():
    from dataclasses import replace

    from core.visualizer_engine import shockwave_grid_native_schema as schema
    from rendering.native.shockwave_grid_values import member_name
    from tests.test_neon_lake_renderer import _snapshot
    from widgets.spotify_visualizer.render_state import WaterSwell

    def times(amount):
        snapshot = _snapshot(shockwave_grid_water_swell=amount)
        state = replace(snapshot.logical.mode_state, animation_time=40.0, water_swell=WaterSwell(0.5, 0.5, (), True, 7.0))
        record = schema.decode(schema.encode_drawn(replace(snapshot, logical=replace(snapshot.logical, mode_state=state))))
        return record[member_name("basin", "uWaterTime")], record[member_name("basin", "uTime")]

    assert times(0.0)[0] == times(0.0)[1] and times(0.0)[1] == steady(40.0) and times(0.8)[0] == steady(7.0)


def test_sea_level_is_zero_in_silence_and_never_falls_with_loudness():
    levels = [sea_level(v) for v in np.linspace(0.0, 40.0, 200)]
    assert levels[0] == 0.0 and all(a <= b for a, b in zip(levels, levels[1:])) and levels[-1] <= 1.0
