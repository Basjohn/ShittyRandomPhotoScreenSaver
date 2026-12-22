"""Voxel Sphere's zones: each part of the music moves its own small places, the voice always answered, nothing held at
the end of its travel (``widgets/spotify_visualizer/sphere_zones.py``, ``sphere_frame_runtime.py``)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tools.visualizer_replay.sphere_zones import fragment_radial, mounds, shell, zone_weights
from widgets.spotify_visualizer import sphere_zones as zones
from widgets.spotify_visualizer.render_state import FrozenFields, VisualizerEnergyState, VisualizerTransientState
from widgets.spotify_visualizer.sphere_frame_runtime import _LANE_RISE, SphereFrameRuntime, body_top

FRAME = 1.0 / 90.0
BANDS = 33
_CENTRES, DIRECTIONS, _SEEDS, POLARITY = shell()
WEIGHTS = zone_weights(DIRECTIONS)
QUIET = (0.5,) * BANDS


@dataclass
class _Event:
    strength: float


class _Kicks:
    def __init__(self, strength):
        self._strength = strength

    def consume_next(self, name, *, max_age_s):
        return _Event(self._strength) if name == "kick" else None


class _Song:
    """Sphere's runtime fed one spectrum per frame at 90 Hz."""

    def __init__(self, *, interpolated=False, **settings):
        self.runtime, self.now = SphereFrameRuntime(), 10.0
        self.parameters = FrozenFields(tuple(sorted({
            "sphere_vocal_response": 1.0, "sphere_base_rotation_speed": 0.026, "sphere_rotation_speed": 0.32,
            "sphere_size_response": 2.54, "sphere_light_tracer_enabled": True,
            "sphere_fragment_interpolation_enabled": interpolated, "sphere_incoming_density_response_enabled": True,
            "sphere_incoming_transient_velocity_enabled": True, "sphere_particle_outtake_enabled": False, **settings}.items())))

    def step(self, spectrum=QUIET, *, loudness=11.0, intensity=1.0, kick=0.0, playing=True, activation=1):
        self.now += FRAME
        band = VisualizerEnergyState(bass=0.5, mid=0.5, high=0.3, overall=0.45)
        live = VisualizerEnergyState(bass=2.0, mid=2.0, high=1.0, overall=1.7)
        return self.runtime.resolve(
            now_ts=self.now, runtime_generation=1, engine_generation=1, activation_id=activation,
            source_active=playing,
            energy=band, reactive_energy=band, presence_energy=live, musical_level=(loudness, 1.0),
            musical_intensity=intensity, transient=VisualizerTransientState(), analysis_spectrum=tuple(spectrum),
            event_scheduler=_Kicks(kick) if kick else None, parameters=self.parameters)

    def settle(self, spectrum=QUIET, seconds=1.0):
        for _ in range(int(seconds / FRAME)):
            frame = self.step(spectrum)
        return frame


def _sound(*lanes, level=3.0, rest=0.5):
    """A spectrum with these lanes sounding at ``level``."""
    spectrum = [rest] * BANDS
    for lane in lanes:
        first, stop = zones.lane_bands(BANDS, 0)[lane]
        spectrum[first:stop] = [level] * (stop - first)
    return tuple(spectrum)


def _struck(*lanes, times=6.0, rest=0.5):
    """These lanes struck equally hard: each rises this many times what it takes to be an onset there."""
    spectrum = [rest] * BANDS
    for lane in lanes:
        first, stop = zones.lane_bands(BANDS, 0)[lane]
        spectrum[first:stop] = [rest + times * _LANE_RISE[lane]] * (stop - first)
    return tuple(spectrum)


def _moved(frame):
    """The voxels a frame's drives have pushed out by a tenth of the shell's radius or more."""
    return np.abs(fragment_radial([frame.section_drives], WEIGHTS, POLARITY, 1.0, _SEEDS)[0]) > 0.10


def _peak(song, spectrum, frames=8, **kwargs):
    return max((song.step(spectrum, **kwargs) for _ in range(frames)), key=lambda frame: _moved(frame).sum())


# --------------------------------------------------------------------------------------------------- the map

def test_the_zones_cover_the_shell_without_seams_and_every_lane_is_spread_over_it():
    assert np.isfinite(WEIGHTS).all() and WEIGHTS.max(1).min() > 0.2        # every voxel stands on some place
    assert sorted(zone for lane in zones.LANE_ZONES for zone in lane) == list(range(zones.ZONE_COUNT))
    # Neighbouring voxels never take very different zones: no seam where two places meet.
    near = DIRECTIONS @ DIRECTIONS.T > np.cos(np.radians(12.0))
    first, second = np.nonzero(np.triu(near, 1))
    assert len(first) > 100
    assert np.abs(WEIGHTS[first] - WEIGHTS[second]).max() < 0.45
    for lane in zones.LANE_ZONES:
        assert zones.alignment(lane[0], lane[1]) < -0.5                     # the next place is across the shell
        directions = np.array(zones.ZONE_DIRECTIONS)[list(lane)]
        views = np.array(zones.ZONE_DIRECTIONS)
        assert ((views @ directions.T).max(1) > 0.15).all()                 # some of it faces any viewer
    assert sum(len(zones.LANE_ZONES[lane]) for lane in zones.VOICE_LANES) >= zones.ZONE_COUNT // 2


def test_a_loud_place_is_a_mound_with_one_peak_standing_on_the_ball():
    raised = fragment_radial(np.eye(zones.ZONE_COUNT) * 0.55, WEIGHTS, POLARITY, 1.0, _SEEDS)
    assert raised.min() >= 0.0                                              # none of its blocks sinks and opens a gap
    chord = np.linalg.norm(DIRECTIONS[:, None] - np.array(zones.ZONE_DIRECTIONS)[None], axis=2)
    for zone, travel in enumerate(raised):
        assert (travel[chord[:, zone] > 0.65] == 0.0).all()                 # its own place, nothing beside it
        assert (travel > 0.9 * travel.max()).sum() <= 5                     # a peak, no raft of blocks
        assert (travel > 0.1 * travel.max()).sum() >= 12                    # that carries its neighbours with it
        for calmer in (POLARITY > 0.0, POLARITY <= 0.0):                    # and falls all the way from the middle
            assert (np.diff(travel[calmer][np.argsort(chord[calmer, zone])]) <= 1e-9).all()


def test_a_dome_steps_down_ring_by_ring_and_its_blocks_stay_blocks():
    from tools.visualizer_replay.sphere_zones import block_shape, zone_weights

    first, middle = np.array(zones.ZONE_DIRECTIONS[0]), []
    aside = np.cross(first, (1.0, 0.0, 0.0))
    aside /= np.linalg.norm(aside)
    for chord in (0.0, 0.2, 0.4, 0.7):                                      # the lattice's own step, ring by ring
        angle = 2.0 * np.arcsin(chord / 2.0)
        middle.append(zone_weights((first * np.cos(angle) + aside * np.sin(angle))[None])[0, 0])
    assert middle[0] == 1.0 and middle[3] == 0.0
    assert 0.52 < middle[1] < 0.72 and 0.22 < middle[2] < 0.40
    half, stretch = block_shape(np.linspace(0.0, 3.0, 61), 0.09)
    assert stretch[0] == 1.0 and stretch.max() <= 1.5 + 1e-9                # never a rod, however far it stands out
    assert (np.diff(half) >= 0.0).all() and half.max() < 1.6 * half[0]


def test_the_voice_has_a_hue_of_its_own_against_any_body():
    from tools.visualizer_replay.sphere_zones import voice_hue

    bodies = np.linspace(0.0, 1.0, 721)
    voice = voice_hue(bodies)
    apart = np.abs(np.mod(voice - bodies + 0.5, 1.0) - 0.5)
    assert apart.min() > 0.33                                               # never near the body's own
    steps = np.abs(np.mod(np.diff(voice) + 0.5, 1.0) - 0.5)
    assert steps.max() < 0.01                                               # and never jumps as a rainbow drifts
    cool = (bodies > 0.40) & (bodies < 0.72)
    assert ((voice[cool] < 0.17) | (voice[cool] > 0.93)).all()              # warm against a cool body


def test_mounds_that_meet_join_and_never_pile_up():
    lone = mounds(np.eye(zones.ZONE_COUNT) * 0.8, WEIGHTS)[0].max(0)
    together = mounds(np.full((1, zones.ZONE_COUNT), 0.8), WEIGHTS)[0][0]
    assert (together >= lone - 1e-9).all() and together.max() < 1.1 * lone.max()


def test_only_the_hardest_hits_throw_a_few_blocks_and_the_voice_never():
    loud, middling = (fragment_radial(np.eye(zones.ZONE_COUNT) * drive, WEIGHTS, POLARITY, 1.0, _SEEDS)
                      for drive in (0.9, 0.55))
    share = mounds(np.eye(zones.ZONE_COUNT) * 0.9, WEIGHTS)[0] / np.maximum(
        mounds(np.eye(zones.ZONE_COUNT) * 0.55, WEIGHTS)[0], 1e-9)
    clear = loud - middling * share > 0.02                                  # farther than their mound carries them
    voice = np.isin(zones.ZONE_LANES, zones.VOICE_LANES)
    assert not clear[voice].any()
    crests = mounds(np.eye(zones.ZONE_COUNT) * 0.9, WEIGHTS)[0] > 0.7
    assert 0.0 < clear[~voice][crests[~voice]].mean() < 0.5                 # most of a crest stays on its mound


def test_a_lane_keeps_its_music_when_the_analysis_block_changes():
    from widgets.spotify_visualizer.raw_audio_scale import analysis_band_centres

    for count in (17, 33, 64):
        for bins in (128, 256, 512):
            centres = analysis_band_centres(count, bins)
            for (first, stop), (name, low, high, _zones) in zip(zones.lane_bands(count, bins), zones.LANES):
                assert stop > first, (name, count, bins)
                inside = centres[first:stop]
                if name == "low":                       # a short block's first bin already lies above its limit
                    assert first == 0 and all(centre < high or centre == centres[0] for centre in inside)
                else:
                    assert all(low <= centre < high and centre > centres[0] for centre in inside)
    for bins in (0, 64):                                # unknown, and the shortest block: no band in two lanes
        taken = [band for first, stop in zones.lane_bands(33, bins) for band in range(first, stop)]
        assert sorted(taken) == list(range(33))


# ------------------------------------------------------------------------------------------------- the reactions

def test_each_part_of_the_music_answers_at_once_in_its_own_small_places():
    places = {}
    for lane in range(len(zones.LANES)):
        song = _Song()
        assert max(song.settle().section_drives) == 0.0
        first = song.step(_sound(lane))
        assert max(first.section_drives) > 0.10                             # in the very frame it is heard
        peak = _peak(song, _sound(lane))
        lit = {zone for zone, drive in enumerate(peak.section_drives) if drive > 0.10}
        assert lit and all(zones.ZONE_LANES[zone] == lane for zone in lit), zones.LANES[lane][0]
        assert 0.0 < _moved(peak).mean() < 0.15
        places[lane] = lit
    assert len(set().union(*places.values())) == sum(map(len, places.values()))


def test_the_next_hit_moves_another_place():
    song, seen = _Song(), []
    song.settle()
    for _ in range(4):
        peak = _peak(song, _sound(zones.LOW))
        seen.append(int(np.argmax(peak.section_drives)))
        song.settle(seconds=0.4)
    assert len(set(seen)) == 4


def test_sounds_that_strike_together_move_places_apart():
    song = _Song()
    song.settle()
    for _ in range(6):
        peak = _peak(song, _struck(zones.LOW, zones.SNAP))
        lit = [zone for zone, drive in enumerate(peak.section_drives) if drive > 0.3]
        assert len(lit) >= 2
        assert max(zones.alignment(a, b) for a in lit for b in lit if a != b) < 0.5
        song.settle(seconds=0.4)


def test_loud_bass_and_kicks_never_take_the_voices_places_or_its_turn():
    def sing(bass):
        song = _Song()
        rest = _sound(zones.LOW, level=4.5) if bass else QUIET
        voice = _sound(*((zones.LOW, zones.VOWEL) if bass else (zones.VOWEL,)), level=4.5 if bass else 3.0)
        voice = tuple(min(value, 3.0) if zones.lane_bands(BANDS, 0)[zones.VOWEL][0] <= band else value
                      for band, value in enumerate(voice))
        # Kicks up to the very frame before the voice starts.
        for index in range(90):
            song.step(rest, kick=1.0 if bass and index % 9 == 8 else 0.0)
        frames = [song.step(voice, kick=1.0 if bass and index % 9 == 0 else 0.0) for index in range(18)]
        own = list(zones.LANE_ZONES[zones.VOWEL])
        heard = [max(frame.section_drives[zone] for zone in own) for frame in frames]
        return heard[0], max(heard)

    (alone_first, alone), (over_first, over) = sing(False), sing(True)
    assert alone > 0.4 and over > 0.9 * alone
    assert alone_first > 0.10 and over_first > 0.10


def test_singing_rises_and_falls_with_the_voice_and_a_held_note_eases():
    song = _Song()
    song.settle()
    own = list(zones.LANE_ZONES[zones.VOWEL])

    def sung(level, seconds):
        frames = [song.step(_sound(zones.VOWEL, level=level)) for _ in range(int(seconds / FRAME))]
        return [max(frame.section_drives[zone] for zone in own) for frame in frames]

    loud = sung(3.2, 0.8)
    soft = sung(1.6, 0.6)
    assert 0.05 < soft[-1] < 0.6 * loud[-1]                                 # it follows the voice down
    louder = sung(3.2, 0.5)
    assert louder[-1] > 1.5 * soft[-1]                                      # and up again
    held = sung(3.2, 6.0)
    assert held[-1] < 0.4 * louder[-1]                                      # one held note does not hold its place out
    # The swell of the voice's other places joins the leading pair within half a second; from there it only eases.
    assert all(b <= a + 1e-6 for a, b in zip(held[45:], held[46:]))
    sung(0.5, 0.6)
    assert max(song.step().section_drives) < 0.05                           # silence of the voice sends it home


# --------------------------------------------------------------------------------------------- never at the end of its travel

def test_nothing_is_held_at_its_ceiling_through_a_long_loud_passage():
    song = _Song(interpolated=True)
    rng = np.random.default_rng(7)
    drives, sizes = [], []
    for index in range(90 * 24):
        beat, phrase = index % 30, (index // 200) % 2
        spectrum = np.array(QUIET) + 2.6
        for lane, (first, stop) in enumerate(zones.lane_bands(BANDS, 0)):
            if (index + 7 * lane) % 30 < 5:
                spectrum[first:stop] += 6.0 * _LANE_RISE[lane]
        spectrum += rng.uniform(0.0, 0.3, BANDS)
        loud = 15.0 + 2.0 * phrase + (1.0 if beat < 5 else 0.0)
        frame = song.step(spectrum, loudness=loud, kick=1.0 if beat == 0 else 0.0)
        drives.append(frame.section_drives)
        sizes.append(frame.size_pulse)
    drives, sizes = np.array(drives[270:]), np.array(sizes[270:])
    assert drives.max() > 0.6
    high = drives >= 0.9 * drives.max()
    longest = max(max((len(run) for run in "".join("1" if on else "0" for on in column).split("0")), default=0)
                  for column in high.T)
    assert longest * FRAME < 0.35
    assert (sizes < 0.9 * body_top(2.54)).all()
    assert sizes.max() - sizes.min() > 0.02                                 # loud music still moves the body


def test_louder_music_has_a_fuller_body_all_the_way_up():
    sizes = []
    for loudness, intensity in ((4.0, 0.2), (7.0, 0.5), (8.5, 0.65), (10.0, 0.9), (11.5, 1.0), (13.0, 1.0),
                                (15.0, 1.0), (17.0, 1.0)):
        song = _Song()
        for _ in range(90 * 6):
            frame = song.step(loudness=loudness, intensity=intensity)
        sizes.append(frame.size_pulse)
    assert all(later > earlier + 0.008 for earlier, later in zip(sizes, sizes[1:]))
    # Quiet stays small and loud is large: the range is wide, not only its top high.
    assert sizes[0] < 0.10 * body_top(2.54) and sizes[-1] > 0.75 * body_top(2.54)


def test_the_body_stands_largest_at_the_crest_and_is_no_beat_pulse():
    song = _Song()
    for _ in range(90 * 4):
        calm = song.step(loudness=7.0).size_pulse
    crest = [song.step(loudness=13.0).size_pulse for _ in range(45)]        # half a second of a loud crest
    after = [song.step(loudness=7.0).size_pulse for _ in range(90)]
    assert crest[-1] > 3.0 * calm                                           # it is there while the crest lasts
    assert after[0] <= crest[-1] and all(b <= a for a, b in zip(after, after[1:]))
    assert after[-1] < 0.4 * crest[-1]                                      # and gone a second later
    assert max(np.diff([calm, *crest])) < 0.05
    # Beats inside a steady loud passage barely move it.
    beats = [song.step(loudness=12.0 if index % 45 < 6 else 11.0).size_pulse for index in range(90 * 6)][270:]
    assert max(beats) - min(beats) < 0.08 * max(beats)


def _singing(loudness, *, bass=0.5, voice=2.2, seconds=1.6):
    """The voice's own places, frame by frame, under this much bass."""
    song = _Song(interpolated=True)
    for _ in range(90):
        song.step(_sound(zones.LOW, level=bass), loudness=loudness)
    spectrum = [0.5] * BANDS
    for lane, level in ((zones.LOW, bass), (zones.VOWEL, voice)):
        first, stop = zones.lane_bands(BANDS, 0)[lane]
        spectrum[first:stop] = [level] * (stop - first)
    own = list(zones.LANE_ZONES[zones.VOWEL])
    return np.array([song.step(spectrum, loudness=loudness).section_drives
                     for _ in range(int(seconds / FRAME))])[:, own]


def test_the_voices_places_reach_further_in_louder_music_and_all_of_them_sing():
    calm, loud = _singing(6.0), _singing(12.0, bass=4.5)
    assert loud[-1].mean() > 1.3 * calm[-1].mean()                          # louder music around it: further
    assert (loud.max(0) > 0.45).all()                                       # every place of the voice joins in
    # The singing travels: the pairs join one after another, and none of them jumps out.
    pairs = loud[:, ::2]
    joined = np.sort([int(np.argmax(pair > 0.2)) for pair in pairs.T])
    assert (np.diff(joined) >= 2).all() and joined[-1] * FRAME < 0.8
    assert np.diff(np.sort(loud, axis=1)[:, :6], axis=0).max() < 0.04
    assert loud.max() > 0.45 and loud[:9].max() > 0.10                      # the leading pair is there at once


def test_when_everything_strikes_the_voice_keeps_its_size_and_the_rest_give_way():
    def struck(*lanes):
        song = _Song()
        song.settle()
        song.runtime._last_big_ts = song.now                                # not the rare whole-side moment
        peak = _peak(song, _struck(*lanes))
        return [max(peak.section_drives[zone] for zone in own) for own in zones.LANE_ZONES], _moved(peak).mean()

    over_bass, _ = struck(zones.LOW, zones.VOWEL)
    together, area = struck(*range(len(zones.LANES)))
    assert together[zones.VOWEL] > 0.95 * over_bass[zones.VOWEL] > 0.4
    for lane in (zones.LOW, zones.SNAP, zones.AIR):
        assert 0.0 < together[lane] < 0.5 * struck(lane)[0][lane]
    assert area < 0.30


def test_a_late_frame_never_throws_a_place():
    song = _Song(interpolated=True)
    song.settle()
    before = np.array(song.step(_sound(zones.LOW, zones.VOWEL, level=5.0)).section_drives)
    song.now += 0.03                                                        # three frames missed mid-attack
    after = np.array(song.step(_sound(zones.LOW, zones.VOWEL, level=5.0)).section_drives)
    assert (after - before).max() < 0.23


def _rising(song, seconds=1.5, **kwargs):
    """The drives while the loudness climbs from 5 to 12 with nothing striking or singing."""
    steps = int(seconds / FRAME)
    return np.array([song.step(loudness=5.0 + 7.0 * index / steps, **kwargs).section_drives for index in range(steps)])


OTHERS = [zone for zone in range(zones.ZONE_COUNT) if zones.ZONE_LANES[zone] != zones.VOWEL]


def test_below_the_fragment_floor_nothing_moves_while_the_music_grows_louder():
    settled = _Song(interpolated=True)
    settled.settle()
    assert _rising(settled)[:, OTHERS].max() > 0.02                         # the crest does breathe
    held = _Song(interpolated=True, sphere_fragment_energy_floor=1.0)
    for _ in range(90):
        held.step(loudness=5.0, intensity=0.6)
    assert _rising(held, intensity=0.6).max() == 0.0
    sung = [held.step(_sound(zones.VOWEL), loudness=12.0, intensity=0.6).section_drives for _ in range(90)]
    assert np.max(sung) == 0.0
    # When the passage climbs past the floor the singing comes in from its leading pair; it does not appear at full size.
    joined = np.array([held.step(_sound(zones.VOWEL), loudness=12.0).section_drives for _ in range(30)])
    assert np.diff(np.sort(joined, axis=1)[:, :-2], axis=0).max() < 0.04
    assert (joined[8] > 0.2).sum() <= 2


def test_music_that_resumes_or_starts_anew_does_not_swell_the_shell():
    song = _Song(interpolated=True)
    for _ in range(90):
        song.step(loudness=11.0)
    for _ in range(45):
        song.step(playing=False)
    resumed = np.array([song.step(loudness=11.0).section_drives for _ in range(60)])
    assert resumed[:, OTHERS].max() < 0.01

    # A new activation keeps nothing of the one before: neither its singing nor how quiet it had been.
    for index in range(90):
        song.step(_sound(zones.VOWEL), loudness=9.0)
    assert max(song.runtime._choir) > 0.05
    first = song.step(loudness=14.0, activation=2)
    assert max(first.section_drives) == 0.0
    assert np.max([song.step(loudness=14.0, activation=2).section_drives for _ in range(60)]) < 0.01


def test_the_places_that_breathe_with_a_crest_ease_home_after_it():
    song = _Song(interpolated=True)
    song.settle()
    up = _rising(song)[:, OTHERS]
    down = np.array([song.step(loudness=5.0).section_drives for _ in range(90)])[:, OTHERS]
    assert up[-1].min() > 0.02
    assert down[8].min() > 0.4 * up[-1].min()                               # a tenth of a second later it still shows
    assert down[-1].max() < 0.2 * up[-1].max()                              # a second later it is gone
    assert np.diff(np.vstack([up[-1:], down]), axis=0).max() <= 1e-6


def test_a_block_comes_home_to_the_zone_its_sound_struck():
    """The drawn record names the struck zone itself, wherever on the shell it lies."""
    from rendering.quick.visualizer.implementations.sphere_voxel import sphere_particle_cohort_values
    from widgets.spotify_visualizer.render_state import SphereParticleCohort

    for zone in range(zones.ZONE_COUNT):
        cohort = SphereParticleCohort(progress=0.5, strength=0.9, density=1.0, section=zone, lane=1,
                                      velocity_accent=1.0, vocal_bounce=0.0, outtake=False)
        assert sphere_particle_cohort_values((cohort,))["uCohortSection"][0] == zone


def test_a_whole_side_moves_only_at_a_rare_big_moment():
    everything = _struck(*range(len(zones.LANES)))
    song, areas = _Song(), []
    song.settle()
    for _ in range(20):                                                     # a tutti every 0.6 s for 12 s
        areas.append(_moved(_peak(song, everything, frames=10, loudness=16.0)).mean())
        song.settle(seconds=0.5)
    big = [area > 2.0 * np.median(areas) for area in areas]
    assert big[0] and 1 < sum(big) <= 3
    quieter = _Song()
    quieter.settle()
    assert _moved(_peak(quieter, everything, frames=10, loudness=9.0)).mean() < 0.5 * areas[0]


def test_the_places_move_out_and_home_without_a_jump():
    song = _Song(interpolated=True)
    trace = [song.settle().section_drives]
    trace += [song.step(_sound(zones.VOWEL, zones.LOW, level=4.0) if index < 12 else QUIET).section_drives
              for index in range(120)]
    steps = np.diff(np.array(trace), axis=0)
    assert np.max(trace) > 0.5
    assert steps.max() < 0.30 and steps.min() > -0.08                       # fast out, gentle home


def test_a_place_that_lets_go_eases_home_over_several_pictures_and_a_hit_is_up_at_once():
    song = _Song(interpolated=True)
    song.settle()
    sung = [song.step(_sound(zones.VOWEL, level=5.0), loudness=11.0).section_drives for _ in range(40)]
    gone = [song.step(QUIET, loudness=2.0).section_drives for _ in range(60)]
    trace = np.array(sung[-1:] + gone)
    out = trace[:-1] > 0.05
    assert trace[0].max() > 0.4 and (trace[1:][out] > 0.80 * trace[:-1][out]).all()
    lead = trace[:, trace[0].argmax()]
    assert 4 <= int(np.argmax(lead < 0.4 * lead[0])) <= 36                  # a few pictures, not one and not many
    fresh = _Song(interpolated=True)
    fresh.settle()
    struck = np.array([fresh.step(_struck(zones.LOW)).section_drives for _ in range(9)]).max(1)
    assert struck[2] > 0.25 and struck[-1] > 0.6                            # the way up knows nothing of it


def test_an_arriving_block_never_blinks_off_the_shell():
    """An intake's voxel fades out of its slot, jumps outward unseen, and fades in on its way home."""
    from tools.visualizer_replay.sphere_zones import cohort_flow, flow_selection
    from widgets.spotify_visualizer.render_state import SphereParticleCohort

    def cohort(progress):
        return SphereParticleCohort(progress=progress, strength=0.9, density=1.0, section=3, lane=1,
                                    velocity_accent=1.0, vocal_bounce=0.0, outtake=False)

    chosen = flow_selection(DIRECTIONS, _SEEDS, 3, 1, 1.0, 1.0)
    assert 0 < (chosen > 0).sum() < len(chosen) // 2
    radial, alpha = zip(*(cohort_flow(cohort(step * FRAME / 0.84), chosen) for step in range(76)))
    radial, alpha = np.array(radial), np.array(alpha)
    assert np.abs(np.diff(alpha, axis=0)).max() < 0.30
    jumps = np.abs(np.diff(radial, axis=0)) > 0.20
    assert jumps.any()
    assert np.minimum(alpha[1:], alpha[:-1])[jumps].max() < 0.10
    assert (radial[:, chosen == 0] == 0.0).all() and (alpha[:, chosen == 0] == 1.0).all()


def test_the_shader_draws_the_zone_map_the_runtime_uses():
    from rendering.quick.visualizer.implementations.sphere_voxel import _VERTEX_SOURCE

    assert zones.zone_table_glsl() in _VERTEX_SOURCE
    for text in (f"/ {zones.MOUND_REACH:.9f})", f"pow(flank, {zones.MOUND_POWER:.9f})", f"1.0), {zones.MOUND_RISE:.9f})",
                 f"({zones.MOUND_HEIGHT:.9f} * uFragmentStrength)", f"1.0 + {zones.MOUND_GROWTH:.9f} * clamp(rooted",
                 f"min({2.0 * zones.MOUND_ROOT_MOST:.9f} * extent, {zones.MOUND_ROOT:.9f} * max(0.0, min(rooted, radial)))",
                 f"{zones.VOICE_LEAN:.9f} * sin(6.2831853 * ({zones.VOICE_WARM:.9f} - hue))"):
        assert text in _VERTEX_SOURCE, text


# ------------------------------------------------------------------------------------------ home, and inside the picture

def _syllables(song, seconds, *, loudness, sing=0.22, rest=0.11):
    """Singing without a pause: a syllable every third of a second; the frames."""
    beat, sung = round((sing + rest) / FRAME), round(sing / FRAME)
    return [song.step(_sound(*zones.VOICE_LANES) if index % beat < sung else QUIET, loudness=loudness)
            for index in range(int(seconds / FRAME))]


def _longest_out(frames, above=0.30):
    longest = run = np.zeros(zones.ZONE_COUNT, int)
    for frame in frames:
        run = np.where(np.array(frame.section_drives) > above, run + 1, 0)
        longest = np.maximum(longest, run)
    return longest.max() * FRAME


def test_no_place_stays_out_through_unbroken_singing_and_a_softer_passage_brings_them_home():
    song = _Song()
    song.settle()
    assert _longest_out(_syllables(song, 20.0, loudness=9.5)) < 2.0
    song = _Song()
    song.settle()
    loud = _syllables(song, 3.0, loudness=14.0)[-90:]
    after = _syllables(song, 1.5, loudness=7.0)
    reach = lambda frames: np.mean([sum(frame.section_drives) for frame in frames])
    assert reach(after[45:]) < 0.55 * reach(loud)               # half a second later, the voice still singing


def _travels(room, asked=4.0, body=1.3, perspective=1.0):
    """(drawn places, camera depth, travel) of every block sent ``asked`` radii out, over many turns of the ball."""
    from tools.visualizer_replay.sphere_zones import eased_travel, projected, turned

    toward = turned(np.linspace(0.0, 40.0, 60), DIRECTIONS, {"sphere_spin_direction": "Default", "sphere_turn": 0.1,
                                                             "sphere_tilt": 0.2})
    travel = eased_travel(np.full(toward.shape[:2], asked), body, toward, _SEEDS, room, perspective)
    place, w = projected(body + travel, toward, perspective)
    return place, w, travel


def test_syllables_under_loud_bass_still_move_the_voices_places_far():
    song = _Song(interpolated=True)
    song.settle()
    own, frames = list(zones.LANE_ZONES[zones.VOWEL]), []
    for index in range(270):
        singing = index % 30 < 20
        spectrum = [max(pair) for pair in zip(_sound(zones.LOW, level=4.5),
                                              _sound(zones.VOWEL, level=3.0) if singing else QUIET)]
        frames.append(song.step(spectrum, loudness=11.0).section_drives)
    mean = np.array(frames)[90:, own].mean(1)
    low, high = np.percentile(mean, [10, 90])
    assert high > 0.33 and high - low > 0.15                                # all eight together, syllable by syllable


def test_a_pair_that_was_out_long_goes_home_and_rests_while_the_singing_goes_on():
    song = _Song()
    song.settle()
    # Singing that dips between its notes and never stops.
    frames = [song.step(_sound(zones.VOWEL, level=3.2 if index % 18 < 9 else 2.2), loudness=11.0) for index in range(1080)]
    own = np.array([frame.section_drives for frame in frames])[:, list(zones.LANE_ZONES[zones.VOWEL])]
    assert _longest_out(frames) < 2.0                                       # it never looks stuck out there
    assert (own[180:].max(1) > 0.4).mean() > 0.95                           # and the voice is never without places


def test_a_block_eases_off_before_the_pictures_edge_and_the_camera():
    for room in ((3.6,) * 4, (2.3,) * 4, (1.9, 2.9, 2.9, 2.4)):
        place, w, travel = _travels(room)
        assert (place[..., 0] > -room[0]).all() and (place[..., 0] < room[2]).all()
        assert (place[..., 1] < room[1]).all() and (place[..., 1] > -room[3]).all()
        assert (travel > 0.0).all()                              # it still answers
        assert (1.0 / w).max() < 2.0                             # and never fills the view
    # A short travel is drawn whole, farther never lands nearer, and inward is free.
    _place, _w, near = _travels((3.6,) * 4, asked=0.2)
    assert np.allclose(near[near > 0.19], 0.2) and (near > 0.19).mean() > 0.95
    steps = np.array([_travels((2.3,) * 4, asked=asked)[2] for asked in np.linspace(0.0, 4.0, 40)])
    assert (np.diff(steps, axis=0) >= 0.0).all()
    assert np.allclose(_travels((2.3,) * 4, asked=-0.7)[2], -0.7)


def test_the_room_around_the_ball_ends_at_the_card_or_with_overflow_at_the_window():
    from rendering.native.sphere_values import card_frame
    from rendering.quick.visualizer.implementations.sphere_voxel import sphere_pixel_geometry, sphere_room
    from tools.visualizer_replay.sphere_golden import _custom_presentation

    parameters = {"sphere_allow_overflow": False, "sphere_fragment_strength": 3.6, "sphere_particle_distance": 2.25,
                  "sphere_shadow_enabled": False}
    card = _custom_presentation(400.0, 300.0, (30.0, 300.0))
    radius = sphere_pixel_geometry(card)[2]
    frame = card_frame(card, viewport=(0, 0, 1600, 1000))
    assert np.allclose(np.array(sphere_room(card, parameters, frame)) * radius, (200.0, 150.0, 200.0, 150.0))
    left, top, right, bottom = sphere_room(card, {**parameters, "sphere_allow_overflow": True}, frame)
    assert np.isclose(left * radius, 230.0, atol=0.01)           # the window's left edge, 30 past the card's
    assert right == bottom == top and top * radius < 450.0       # as far as the scene is drawn, well inside the window


# ------------------------------------------------------------------------------------------------------- the lights

def _lit(song, spectrum, frames=6):
    from tools.visualizer_replay.sphere_zones import music_light

    return music_light([song.step(spectrum).section_drives for _ in range(frames)], WEIGHTS, _SEEDS)


def test_the_voice_lights_the_core_and_the_highs_glint_each_by_itself_and_at_once():
    here, core, glint = _lit(_Song(), QUIET)
    assert here.max() == core.max() == glint.max() == 0.0
    for lane in range(len(zones.LANES)):
        song = _Song()
        song.settle()
        here, core, glint = _lit(song, _sound(lane))
        voice, high = lane in (zones.VOICE, zones.VOWEL), lane in (zones.SNAP, zones.AIR)
        assert (core[0].max() > 0.0) == (here[0].max() > 0.0) == voice      # in the frame it is heard
        assert (glint[0].max() > 0.0) == high
        if voice:                                                           # brightest where it sings
            brightest = np.argmax(here[-1])
            assert zones.ZONE_LANES[int(np.argmax(WEIGHTS[brightest]))] == lane
        if high:                                                            # a few blocks, all over the ball
            lit = glint[-1] > 0.0
            assert 0.03 < lit.mean() < 0.40
            assert (DIRECTIONS[lit].max(0) > 0.4).all() and (DIRECTIONS[lit].min(0) < -0.4).all()


def test_the_lights_ease_off_and_never_flicker_through_a_loud_passage():
    song = _Song(interpolated=True)
    song.settle()
    frames = [_lit(song, _sound(*range(5)) if index % 30 < 15 else QUIET, frames=1) for index in range(270)]
    core = np.array([frame[1][0, 0] for frame in frames])
    glint = np.array([frame[2][0] for frame in frames])
    assert np.abs(np.diff(core)).max() < 0.12                               # the whole ball never flashes
    fall = np.diff(glint, axis=0)
    assert (-fall).max() < 0.7 * fall.max()                                 # a glint fades slower than it comes
    dark = [_lit(song, QUIET, frames=1) for _ in range(180)][-1]
    assert max(light.max() for light in dark) < 0.02


def test_the_lights_are_off_until_they_are_asked_for():
    from core.settings.default_contract import require_canonical_default

    section = require_canonical_default("widgets.spotify_visualizer")
    assert all(section[key] == 0.0 for key in ("sphere_inner_glow", "sphere_edge_glints", "sphere_body_light"))
