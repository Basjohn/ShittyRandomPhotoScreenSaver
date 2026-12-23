"""Voxel Sphere's zones: each part of the music moves its own small places, the voice always answered, nothing held at
the end of its travel (``widgets/spotify_visualizer/sphere_zones.py``, ``sphere_frame_runtime.py``)."""
from __future__ import annotations

import itertools
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
import pytest

from tools.visualizer_replay.sphere_zones import (
    fragment_radial, mounds, shell, tracer_measures, turned, voice_hills, zone_weights,
)
from widgets.spotify_visualizer import sphere_zones as zones
from widgets.spotify_visualizer.render_state import (
    FrozenFields, SphereFrame, VisualizerEnergyState, VisualizerTransientState,
)
from widgets.spotify_visualizer.sphere_frame_runtime import (
    _LANE_RISE, _VOICE_TOP, _ZONE_TOP, SphereFrameRuntime, body_top,
)

FRAME = 1.0 / 90.0
BANDS = 33
_CENTRES, DIRECTIONS, SEEDS, POLARITY = shell()
WEIGHTS = zone_weights(DIRECTIONS)
SHELL = range(zones.SHELL_ZONES)
ALONE = np.eye(zones.ZONE_COUNT)[:zones.SHELL_ZONES]
VOICE = list(zones.VOICE_ZONES)
STRENGTH = zones.STRENGTH_WHOLE
BLOCK = 0.2                                                                 # one block's width, in shell radii
NEAR = np.linalg.norm(_CENTRES[:, None] - _CENTRES[None], axis=2) < 0.36    # the lattice's neighbours
NOWHERE = np.zeros(3 * zones.VOICE_PLACES)


def _seen(phases):
    """The shell as the camera sees it at these rotation phases, (frames, voxels, 3)."""
    return turned(phases, DIRECTIONS, {"sphere_spin_direction": "Default"})


def _raised(drives, places=NOWHERE):
    drives = np.atleast_2d(drives)
    return fragment_radial(drives, np.broadcast_to(places, (len(drives), len(NOWHERE))), DIRECTIONS, WEIGHTS, POLARITY, STRENGTH)


def _clusters(mask):
    """The sizes of the pieces of the shell these voxels make up."""
    left, sizes = mask.copy(), []
    while left.any():
        piece = np.zeros(len(mask), bool)
        piece[np.flatnonzero(left)[0]] = True
        while (grown := left & (NEAR @ piece)).sum() > piece.sum():
            piece = grown
        sizes.append(int(piece.sum()))
        left &= ~piece
    return sizes


QUIET = (0.5,) * BANDS


@dataclass
class _Event:
    strength: float


class _Kicks:
    def __init__(self, strength, name="kick"):
        self._strength, self._name = strength, name

    def consume_next(self, name, *, max_age_s):
        return _Event(self._strength) if name == self._name else None


class _Song:
    """Sphere's runtime fed one spectrum per frame at 90 Hz."""

    def __init__(self, *, interpolated=False, **settings):
        self.runtime, self.now = SphereFrameRuntime(), 10.0
        self.parameters = FrozenFields(tuple(sorted({
            "sphere_vocal_response": 1.0, "sphere_base_rotation_speed": 0.026, "sphere_rotation_speed": 0.32,
            "sphere_size_response": 2.54, "sphere_light_tracer_enabled": True,
            "sphere_fragment_interpolation_enabled": interpolated, "sphere_incoming_density_response_enabled": True,
            "sphere_incoming_transient_velocity_enabled": True, "sphere_particle_outtake_enabled": False,
            "sphere_fade_incoming_blocks": True, **settings}.items())))

    def step(self, spectrum=QUIET, *, loudness=11.0, intensity=1.0, kick=0.0, vocal=0.0, playing=True, activation=1):
        self.now += FRAME
        band = VisualizerEnergyState(bass=0.5, mid=0.5, high=0.3, overall=0.45)
        live = VisualizerEnergyState(bass=2.0, mid=2.0, high=1.0, overall=1.7)
        return self.runtime.resolve(
            now_ts=self.now, runtime_generation=1, engine_generation=1, activation_id=activation,
            source_active=playing,
            energy=band, reactive_energy=band, presence_energy=live, musical_level=(loudness, 1.0),
            musical_intensity=intensity, transient=VisualizerTransientState(), analysis_spectrum=tuple(spectrum),
            event_scheduler=_Kicks(kick) if kick else _Kicks(vocal, "vocal_swell") if vocal else None, parameters=self.parameters)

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
    """The voxels a frame's drives have pushed out by half a block or more."""
    return np.abs(_raised(frame.section_drives, frame.voice_places)[0]) > 0.5 * BLOCK


def _peak(song, spectrum, frames=8, **kwargs):
    return max((song.step(spectrum, **kwargs) for _ in range(frames)), key=lambda frame: _moved(frame).sum())


# --------------------------------------------------------------------------------------------------- the map

def test_the_zones_cover_the_shell_without_seams_and_every_lane_is_spread_over_it():
    assert np.isfinite(WEIGHTS).all() and WEIGHTS.max(1).min() > 0.0        # every voxel stands on some place
    assert (WEIGHTS.max(1) > 0.1).mean() > 0.9
    assert sorted(zone for lane in zones.LANE_ZONES for zone in lane) == list(range(zones.ZONE_COUNT))
    # Neighbouring voxels never take very different zones: no seam where two places meet.
    near = DIRECTIONS @ DIRECTIONS.T > np.cos(np.radians(12.0))
    first, second = np.nonzero(np.triu(near, 1))
    assert len(first) > 100
    assert np.abs(WEIGHTS[first] - WEIGHTS[second]).max() < 0.6
    assert 24 <= zones.SHELL_ZONES <= 40 and zones.LANE_ZONES[zones.VOWEL] == zones.VOICE_ZONES
    for lane in (lane for index, lane in enumerate(zones.LANE_ZONES) if index != zones.VOWEL):
        directions = np.array(zones.ZONE_DIRECTIONS)[list(lane)]
        views = np.array(zones.ZONE_DIRECTIONS)
        assert ((views @ directions.T).max(1) > 0.15).all()                 # some of it faces any viewer


def test_a_place_is_a_small_hill_of_a_few_blocks_with_a_falloff():
    raised = _raised(ALONE)
    assert raised.min() >= 0.0                                              # none of its blocks sinks and opens a gap
    chord = np.linalg.norm(DIRECTIONS[:, None] - np.array(zones.ZONE_DIRECTIONS)[None], axis=2)
    for zone, travel in enumerate(raised):
        assert (travel[chord[:, zone] > zones.PATCH_REACH] == 0.0).all()    # its own place, nothing beside it
        assert 3 <= (travel > 0.4 * travel.max()).sum() <= 9
        assert (travel > 0.02 * travel.max()).sum() > (travel > 0.4 * travel.max()).sum()   # and what stands round it
        assert 1.5 * BLOCK < travel.max() <= 3.0 * BLOCK                     # it stands plainly out of the ball
        assert _clusters(travel > 0.3 * travel.max()) == [(travel > 0.3 * travel.max()).sum()]
        for calmer in (POLARITY > 0.0, POLARITY <= 0.0):                    # it falls all the way from the middle
            assert (np.diff(travel[calmer][np.argsort(chord[calmer, zone])]) <= 1e-9).all()


def test_a_raised_place_is_a_closed_heap_of_blocks():
    """From its foot on the ball to its top every column is filled, at every height any setting gives a place."""
    from rendering.quick.visualizer.implementations.sphere_voxel import raises
    from tools.visualizer_replay.sphere_zones import heap

    assert raises(9.0) < 1.0 + zones.STRENGTH_ROOM and raises(9.0) > raises(6.0) > raises(STRENGTH) == 1.0
    assert np.isclose(raises(0.5 * STRENGTH), 0.5) and raises(0.0) == 0.0
    highest = raises(9.0) * max(zones.VOICE_HEIGHT * _VOICE_TOP, zones.PATCH_HEIGHT * _ZONE_TOP ** zones.PATCH_RISE)
    for body in (1.0, 1.2, 1.5):
        for lift in np.linspace(0.0, highest * body, 31):
            out, half = heap(lift, body)
            assert np.isclose(out[0], body + lift) and (np.diff(out) <= 1e-9).all()
            assert out[-1] - half[-1] <= body                               # its foot stays behind the blocks beside it
            assert (out[:-1] - half[:-1] <= out[1:] + half[1:] + 1e-9).all(), (body, lift)
            assert (half[1:] >= 0.98 * 0.1 * np.maximum(body, out[1:])).all(), (body, lift)     # no slit beside it
            assert half[0] < 0.115 * (body + lift)                          # and none so wide that it buries its neighbours
    # A calm ball looks as it always did: what lies under a block stays behind it.
    out, half = heap(0.0, 1.0)
    assert (out[1:] + half[1:] < out[0] + half[0]).all()


def _hue(colour):
    red, green, blue = colour
    return np.degrees(np.arctan2(np.sqrt(3.0) * (green - blue), 2.0 * red - green - blue))


def test_the_voice_is_the_balls_own_colour_lighter_and_a_little_warmer():
    from tools.visualizer_replay.sphere_zones import sung_colour

    before = None
    for degrees in range(0, 360, 5):
        wheel = np.radians(degrees) - np.radians((0.0, 120.0, 240.0))
        seen = 0.45 + 0.25 * np.cos(wheel)
        soft, sung = sung_colour(seen, sings=0.15), sung_colour(seen)
        assert 1.1 < soft.max() / seen.max() < sung.max() / seen.max() - 0.1     # lighter the louder it sings
        turn = (_hue(sung) - _hue(seen) + 180.0) % 360.0 - 180.0
        assert abs(turn) < 42.0
        warm = lambda colour: abs((_hue(colour) - zones.VOICE_WARM + 180.0) % 360.0 - 180.0)
        assert warm(sung) <= warm(seen) + 1.0
        assert before is None or np.abs(sung - before).max() < 0.10         # no hue on the wheel jumps
        before = sung
        assert sung_colour(seen, edge=1.0).min() > sung.min() + 0.1         # and a paler edge
        white, shaded = sung_colour(seen, every=1.0), sung_colour(0.5 * seen, every=1.0)
        assert white.min() > 0.7 * white.max() and white[0] > white[2]      # a ball in every hue: all but white, warm
        assert shaded.max() < 0.85 * white.max()                            # and still each face by its own shade
    red, green, blue = sung_colour(np.full(3, 0.6))                         # a grey ball: a warm white
    assert red > green > blue > 0.7 * red and red > 0.7


def test_on_a_ball_in_every_hue_the_voice_stands_off_a_warm_band_from_its_start():
    from tools.visualizer_replay.sphere_zones import sung_colour

    luma, pure = np.array((0.2126, 0.7152, 0.0722)), lambda colour: 1.0 - colour.min() / colour.max()
    for degrees in (0, 20, 40, 60, 75):                                     # rose, orange, gold
        seen = 0.55 + 0.30 * np.cos(np.radians(degrees) - np.radians((0.0, 120.0, 240.0)))
        full, soft = sung_colour(seen, every=1.0), sung_colour(seen, sings=0.1, every=1.0, shown=0.4)
        assert pure(full) < 0.12 and full @ luma > seen @ luma + 0.12       # white, and clearly lighter than the band
        assert pure(soft) < 0.6 * pure(seen) and soft @ luma > seen @ luma  # already as it begins
    cool = 0.55 + 0.30 * np.cos(np.radians(220.0) - np.radians((0.0, 120.0, 240.0)))
    white = sung_colour(cool, every=1.0)
    assert white[2] < 0.85 * white[0]                                       # over a cool one it stays the warm white
    assert np.allclose(sung_colour(cool, every=1.0, shown=0.4), cool + 0.4 * (white - cool))


def _voice_at(direction, drive):
    drives, places = np.zeros(zones.ZONE_COUNT), NOWHERE.copy()
    drives[VOICE[1]], places[3:6] = drive, direction
    return drives, places


def test_a_place_of_the_voice_is_one_round_cluster_that_belongs_to_the_ball():
    for block in range(0, len(DIRECTIONS), 7):
        middle = DIRECTIONS[block]
        sizes = np.array([_raised(*_voice_at(middle, drive))[0] for drive in (0.2, 0.4, 0.6, 0.8, 1.0)])
        assert (np.diff(sizes, axis=0) >= 0.0).all() and 2.0 * BLOCK < sizes.max() <= 3.5 * BLOCK
        apart = np.arccos(np.clip(DIRECTIONS @ middle, -1.0, 1.0))
        for travel in sizes:                                                # louder: wider and higher, never with a hole
            assert travel.argmax() == block and apart[travel > 0.0].max() < apart[travel == 0.0].min()
        drives, places = _voice_at(middle, 0.7)
        own = voice_hills(drives[None], places[None], DIRECTIONS)[1][0] > 0.5
        assert 4 <= own.sum() <= 11
        for phase in (0.0, 3.0, 9.0):                                       # never more than this of what is seen
            front = _seen([phase])[0][:, 2] > 0.0
            assert (own & front).sum() / front.sum() < 0.15


def test_the_voices_own_blocks_stand_alone_whatever_else_sounds():
    drives, places = _voice_at(DIRECTIONS[40], 0.6)
    alone = _raised(drives, places)[0]
    own = voice_hills(drives[None], places[None], DIRECTIONS)[1][0]
    drives[:zones.SHELL_ZONES] = 1.0
    crowded = _raised(drives, places)[0]
    assert (own > 0.95).any() and np.allclose(crowded[own > 0.95], alone[own > 0.95], atol=0.1 * BLOCK)


def test_a_phrase_opens_in_view_well_away_from_the_last_one():
    rng = np.random.default_rng(3)
    for spin in ("Default", "Reverse", "Y Clockwise", "Y Counterclockwise"):
        last, standing, phase = None, [], 0.0
        for _ in range(40):
            phase += rng.uniform(0.1, 2.0)
            view = rng.uniform(-0.9, 0.9), rng.uniform(-0.9, 0.9)
            place = zones.open_voice_place(last, standing, lambda seen: zones.seen_on_shell(seen, phase, spin, *view),
                                           lambda seen: zones.seen_on_shell(seen, phase + 0.8, spin, *view))
            toward = turned([phase], np.array([place]),
                            {"sphere_spin_direction": spin, "sphere_turn": view[0], "sphere_tilt": view[1]})[0, 0]
            assert toward[2] > 0.25                                         # it faces the viewer
            assert (DIRECTIONS @ np.array(place)).max() > 0.9999            # on a block, so a whole cluster stands there
            if last is not None:
                assert np.dot(place, last) <= 0.5 + 1e-9                    # sixty degrees and more from the last
            standing, last = [place] if last is None else [last, place], place


def test_the_runtime_knows_where_on_the_shell_a_place_in_the_picture_lies():
    for spin in ("Default", "Reverse", "Y Clockwise", "Y Counterclockwise"):
        for phase in (0.0, 1.7, 23.0):
            for seen in ((0.0, 0.0, 1.0), (0.48, 0.36, 0.8)):
                at = np.array(zones.seen_on_shell(seen, phase, spin, 0.2, -0.3))
                back = turned([phase], at[None], {"sphere_spin_direction": spin, "sphere_turn": 0.2, "sphere_tilt": -0.3})
                assert np.allclose(back[0, 0], seen, atol=1e-6)


def test_hills_that_meet_join_and_never_pile_up():
    places = np.zeros((zones.SHELL_ZONES, 3 * zones.VOICE_PLACES))
    lone = mounds(ALONE * 0.8, places, DIRECTIONS, WEIGHTS)[0].max(0)
    together = mounds(np.full((1, zones.ZONE_COUNT), 0.8) * (np.arange(zones.ZONE_COUNT) < zones.SHELL_ZONES),
                      places[:1], DIRECTIONS, WEIGHTS)[0][0]
    assert (together >= lone - 1e-9).all() and together.max() < 1.15 * lone.max()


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
        pieces = _clusters(_moved(peak))
        assert pieces and max(pieces) < 0.10 * len(DIRECTIONS)              # each a small place of its own
        assert len(pieces) <= 2                                             # and so few that each is told apart
        places[lane] = lit
    assert len(set().union(*places.values())) == sum(map(len, places.values()))


def test_the_next_hit_moves_other_places():
    song, seen = _Song(), []
    song.settle()
    for _ in range(6):
        drives = np.array(_peak(song, _sound(zones.LOW)).section_drives)
        seen.append(frozenset(np.flatnonzero(drives > 0.6 * drives.max())))
        song.settle(seconds=0.4)
    for first, second in zip(seen, seen[1:]):
        assert 1 <= len(first) <= 2 and not first & second
    assert len(frozenset().union(*seen)) >= 5                               # a few hits go all round the lane's places


def test_a_patch_answers_by_how_loud_its_own_band_is():
    first, stop = zones.lane_bands(BANDS, 0)[zones.AIR]
    top = list(QUIET)
    top[stop - 2:stop] = [3.0, 3.0]
    top[first:stop - 2] = [1.2] * (stop - 2 - first)
    song, best, light = _Song(), np.zeros(zones.ZONE_COUNT), np.zeros(zones.SHELL_ZONES)
    song.settle()
    for _ in range(9):                                                      # until each of its patches has had its turn
        for index in range(44):                                             # (its light comes after its height)
            frame = song.step(top if index < 8 else QUIET)
            best = np.maximum(best, frame.section_drives)
            light = np.maximum(light, frame.zone_lights[:zones.SHELL_ZONES])
    bands = np.array(zones.zone_bands(BANDS, 0))
    own = np.array(zones.LANE_ZONES[zones.AIR])
    loudest = own[bands[own] >= stop - 2]
    struck = own[best[own] > 0.3]                                           # the ones the viewer sees
    loudest, others = np.intersect1d(struck, loudest), np.setdiff1d(struck, loudest)
    # In its light as in its height (at the outline every place is eased, the higher the more).
    assert len(loudest) and len(others) and light[loudest].min() > 1.05 * light[others].max()
    assert best[loudest].min() > best[others].max()


def test_everything_at_once_still_moves_only_a_few_small_places():
    song = _Song()
    song.settle()
    song.runtime._last_big_ts = song.now + 100.0                            # not the rare moment that moves them all
    for _ in range(6):
        peak = _peak(song, _struck(*range(len(zones.LANES))))
        strong = np.array(peak.section_drives)[:zones.SHELL_ZONES] > 0.4    # (one at the outline stands lower)
        assert 4 <= strong.sum() <= 9                                       # each lane's one or two, the rest at home
        travel = _raised(peak.section_drives, peak.voice_places)[0]
        assert max(_clusters(travel > 1.4 * BLOCK)) < 0.15 * len(DIRECTIONS)
        song.settle(seconds=0.4)


def test_a_hit_is_struck_where_the_viewer_sees_it_whichever_way_the_ball_is_turned():
    for lane in (zones.LOW, zones.MID, zones.SNAP, zones.AIR):
        song = _Song(sphere_base_rotation_speed=0.4)
        song.settle()
        for _ in range(12):
            frame = _peak(song, _sound(lane))
            struck = int(np.argmax(frame.section_drives))
            toward = turned([frame.rotation_phase], np.array([zones.ZONE_DIRECTIONS[struck]]), {"sphere_spin_direction": "Default"})
            assert toward[0, 0, 2] > -0.1, zones.LANES[lane][0]
            song.settle(seconds=0.7)


def test_hits_lie_on_the_face_rather_than_at_the_outline():
    facing = []
    for lane in (zones.LOW, zones.MID, zones.SNAP, zones.AIR):
        song = _Song(sphere_base_rotation_speed=0.4)
        song.settle()
        for _ in range(16):
            frame = _peak(song, _sound(lane))
            struck = np.array([zones.ZONE_DIRECTIONS[int(np.argmax(frame.section_drives))]])
            facing.append(turned([frame.rotation_phase], struck, {"sphere_spin_direction": "Default"})[0, 0, 2])
            song.settle(seconds=0.7)
    assert np.median(facing) > 0.74 and np.percentile(facing, 10) > 0.4     # the rest of a lane's places have their turn


def test_sounds_struck_together_land_apart():
    song, nearest = _Song(sphere_base_rotation_speed=0.4), []
    song.settle()
    song.runtime._last_big_ts = song.now + 100.0
    for _ in range(12):
        song.step(_struck(zones.LOW, zones.MID, zones.SNAP, zones.AIR, times=2.0), intensity=0.6)
        struck = [zone for zone in SHELL if song.runtime._patch_struck[zone] == song.now]
        assert len(struck) >= 4
        at = np.array(zones.ZONE_DIRECTIONS)[struck]
        nearest.append(np.max(at @ at.T - 2.0 * np.eye(len(at))))
        song.settle(seconds=1.0)
    assert np.mean(nearest) < 0.68                                          # neighbours stand at 0.75 and more


def _as_drawn(drives):
    """The drives a frame draws of these, and how far each patch faces the viewer."""
    song = _Song()
    song.settle()
    song.runtime._section_drives = list(drives)
    drawn = np.array(song.runtime._eased_at_the_outline())
    return drawn, np.array(zones.ZONE_DIRECTIONS)[:zones.SHELL_ZONES] @ np.array(song.runtime._viewer())


def _hanging(runtime):
    """How far down in the picture each patch lies, where it lies at the outline and has few blocks; 0 for any other."""
    at = np.array(zones.ZONE_DIRECTIONS)[:zones.SHELL_ZONES]
    down, toward = at @ np.array(runtime._downward()), at @ np.array(runtime._viewer())
    return np.where((np.abs(toward) < 0.55) & (np.array(zones.patch_blocks())[:zones.SHELL_ZONES] <= 6), np.maximum(down, 0.0), 0.0)


def test_a_place_at_the_outline_stands_lower_alone_or_not_and_one_on_the_face_has_its_whole_height():
    toward = _as_drawn(np.zeros(zones.ZONE_COUNT))[1]
    edges, middle = [zone for zone in SHELL if abs(toward[zone]) < 0.35], int(toward.argmax())
    song = _Song()
    song.settle()
    hanging, tails, plain = _hanging(song.runtime), [], []
    assert len(edges) >= 6
    for zone in edges:
        heights = []
        for drive in (0.3, 0.45, 0.6, 0.76, 0.86):
            lone = np.zeros(zones.ZONE_COUNT)
            lone[zone] = lone[middle] = drive
            drawn = _as_drawn(lone)[0]
            assert np.isclose(drawn[middle], drive)                         # on the face it makes no snout
            heights.append(drawn[zone])
        assert np.diff(heights).min() > 0.004                               # eased: louder is still higher
        share = (heights[3] / 0.76) ** zones.PATCH_RISE
        assert 0.25 < share < 0.75                                          # about a third less, or
        (tails if hanging[zone] > 0.6 else plain if hanging[zone] == 0.0 else []).append(share)
    assert tails and plain and max(tails) < 0.75 * max(plain)               # a few blocks hanging at the foot: a stub
    voice = np.zeros(zones.ZONE_COUNT)
    voice[VOICE] = 0.8
    assert np.allclose(_as_drawn(voice)[0], voice)


def test_places_that_come_and_go_beside_one_another_move_without_a_jump():
    song = _Song(interpolated=True)
    song.settle()
    trace = []
    for index in range(90 * 8):
        lanes = [lane for lane in range(len(zones.LANES)) if (index + 7 * lane) % (23 + 4 * lane) < 5]
        trace.append(song.step(_struck(*lanes) if lanes else QUIET).section_drives)
    steps = np.diff(np.array(trace), axis=0)[:, :zones.SHELL_ZONES]
    assert np.max(trace) > 0.6 and steps.max() < 0.20 and steps.min() > -0.14


def test_a_hit_moves_in_its_first_frame_and_lights_its_place_with_it():
    for interpolated in (True, False):                                      # whatever the setting
        song = _Song(interpolated=interpolated)
        song.settle()
        frames = [song.step(_struck(zones.LOW, times=3.0) if index < 6 else QUIET, intensity=0.7) for index in range(120)]
        drives, lights = np.array([f.section_drives for f in frames]), np.array([f.zone_lights for f in frames])
        zone = int(drives[5][:zones.SHELL_ZONES].argmax())
        height, light = drives[:, zone] ** zones.PATCH_RISE, lights[:, zone]
        assert drives[:, zone].max() > 0.3
        assert height[0] > 0.3 * height.max() and height[1] > 0.5 * height.max()
        whole, top = int(np.argmax(light >= 0.9 * light.max())), int(light.argmax())
        assert 1 <= whole <= 8 and np.diff(light, prepend=0.0).max() < 0.6 * light.max()    # at once, never in a frame
        assert light.max() > 0.25 and light[top + 36] < 0.5 * light.max()   # and low enough for the next within 0.4 s
        assert np.diff(light).min() > -0.06 * light.max()                   # yet it fades, it is never put out


def test_a_place_struck_again_while_it_is_out_lights_up_again_and_goes_on_falling():
    song = _Song(interpolated=True)
    song.settle()
    song.runtime._patches_for, choose = None, song.runtime._patches_for
    zone = zones.LANE_ZONES[zones.LOW][0]

    def the_same(lane, *, now, count):                                      # the lane has no other place in view
        drive = song.runtime._section_drives[zone]
        most = next(most for _zone, _share, most in choose(lane, now=now, count=7) if _zone == zone)
        assert (most < 1.0) == (drive > 0.15)
        return ((zone, 1.0, most),)

    song.runtime._patches_for = the_same
    drives, lights = [], []
    for index in range(90 * 3):
        frame = song.step(_struck(zones.LOW) if index % 14 < 3 else QUIET)
        drives.append(frame.section_drives[zone])
        lights.append(frame.zone_lights[zone])
    drives, lights = np.array(drives), np.array(lights)
    first, later = drives[:14].max(), drives[90:]
    assert first > 0.45 and later.max() < 0.75 * first                      # never held up there by hit after hit
    assert later.min() < 0.6 * later.max()                                  # and always on its way
    hits = lights[14 * 6:14 * 18].reshape(12, 14)
    assert (hits.max(1) > hits[:, 0] + 0.12).all()                          # each hit is seen in its light
    assert hits.max() > 0.4 and hits.min() > 0.3 * hits.max()               # which glows on between them


def test_what_sounds_together_lights_every_place_it_strikes_at_once():
    song = _Song(interpolated=True)
    before = np.array(song.settle().zone_lights)
    everything = _struck(*range(len(zones.LANES)))
    lights = np.array([before] + [song.step(everything if index < 6 else QUIET, loudness=16.0).zone_lights
                                  for index in range(40)])[:, :zones.SHELL_ZONES]      # every lane, and a big moment
    struck = lights[:, lights.max(0) > 0.3]
    assert struck.shape[1] >= 6
    assert (struck[:12].max(0) > 0.9 * struck.max(0)).all()                 # none waits for another: within 0.13 s


def test_the_voices_colour_comes_with_its_first_syllable_and_never_in_a_frame():
    song = _Song(interpolated=True)
    song.settle()
    voice = _sound(*zones.SUNG_LANES, level=3.4)
    frames = [song.step(voice) for _ in range(40)]
    lights = np.array([frame.zone_lights for frame in frames])[:, VOICE]
    slot = int(lights[-1].argmax())
    low, high = zones.VOICE_SHOWN
    share = np.clip((lights[:, slot] - low) / (high - low), 0.0, 1.0)
    shown = share * share * (3.0 - 2.0 * share)
    assert shown[4] > 0.9 and np.diff(shown, prepend=0.0).max() < 0.5       # the voice's own within some 50 ms


def test_the_voices_light_glows_on_from_syllable_to_syllable():
    song = _Song(interpolated=True)
    song.settle()
    voice = _sound(*zones.SUNG_LANES, level=3.4)
    lights = np.array([song.step(voice if index % 24 < 12 else QUIET).zone_lights for index in range(24 * 10)])
    sung = lights[24 * 4:, VOICE].max(1)
    assert sung.max() > 0.3 and sung.min() > 0.6 * sung.max()               # four syllables a second: one light, breathing


def test_the_tracer_travels_round_the_picture_whichever_way_the_ball_turns():
    speeds = []
    for spin in ("Default", "Reverse", "Y Clockwise", "Y Counterclockwise"):
        song = _Song(interpolated=True, sphere_spin_direction=spin, sphere_rotation_speed=0.95)
        song.settle()
        states = [song.step(_struck(zones.LOW) if index % 40 < 4 else QUIET, kick=0.9 if index % 40 == 0 else 0.0,
                            loudness=13.0) for index in range(90 * 40)]
        travel = tracer_measures([SimpleNamespace(
            tracer_phase=state.tracer_phase, tracer_drive=state.tracer_drive, rotation_phase=state.rotation_phase,
            parameters={"sphere_spin_direction": spin}) for state in states[90:]])
        assert travel["tracer_speed"] > 45.0 and travel["tracer_stay_max"] < 1.0, spin
        assert travel["tracer_blocks"] > 0.6, spin                          # and over most of the ball, not one band
        speeds.append(travel["tracer_speed"])
    assert max(speeds) < 1.15 * min(speeds), speeds                         # the ball's own turn neither holds it nor hurries it


def test_the_tracer_may_go_back_past_where_it_began():
    """A ball that turns fast the other way takes the tracer's longitude below its start: still a frame to show. (Refused,
    it ended the engine worker's session, and the Sphere with it.)"""
    song = _Song(interpolated=True, sphere_spin_direction="Reverse", sphere_base_rotation_speed=0.5, sphere_rotation_speed=2.0)
    phases = []
    for index in range(90 * 6):
        state = song.step(_struck(zones.LOW) if index % 40 < 4 else QUIET, kick=0.9 if index % 40 == 0 else 0.0,
                          intensity=0.0, loudness=13.0)
        phases.append(SphereFrame(tracer_phase=state.tracer_phase, tracer_drive=state.tracer_drive,
                                  rotation_phase=state.rotation_phase).tracer_phase)
    assert min(phases) < 0.0 and np.abs(np.diff(phases)).max() < 0.1        # and it goes there without a leap


def test_a_place_of_few_blocks_at_the_foot_of_the_picture_is_taken_last():
    counts = {True: 0, False: 0}
    for start in range(12):
        song = _Song(interpolated=True)
        song.settle(seconds=0.3 + 0.7 * start)
        for lane in (zones.LOW, zones.MID, zones.SNAP, zones.AIR):
            hanging = _hanging(song.runtime)
            for zone, _share, _most in song.runtime._patches_for(lane, now=song.now, count=2):
                counts[bool(hanging[zone] > 0.5)] += 1
    assert counts[False] > 60 and counts[True] <= 0.04 * sum(counts.values())


def test_the_voice_stands_off_a_ball_of_any_colour_from_its_first_breath():
    from tools.visualizer_replay.sphere_zones import sung_colour

    for seen in ((0.43, 0.78, 0.27), (0.20, 0.60, 0.25), (0.20, 0.50, 0.65), (0.45, 0.70, 0.90), (0.20, 0.25, 0.60)):
        seen = np.array(seen)
        begins, loud = sung_colour(seen, sings=0.1, shown=0.35), sung_colour(seen, sings=0.8)
        assert np.abs(begins - seen).max() > 0.24 and begins.sum() > seen.sum() + 0.3   # clearly another, lighter
        assert np.linalg.norm(loud - seen) > np.linalg.norm(begins - seen)              # and the more so the louder


def test_a_hit_never_lights_a_whole_side_of_the_ball():
    from tools.visualizer_replay.sphere_zones import hit_light

    light = hit_light(ALONE * 0.8, np.zeros((zones.SHELL_ZONES, len(NOWHERE))), DIRECTIONS, ALONE * 0.8 ** zones.LIGHT_BY_STRENGTH)
    front = np.array(zones.ZONE_DIRECTIONS)[:zones.SHELL_ZONES] @ DIRECTIONS.T > 0.0
    assert ((light > 0.08) & front).sum(1).max() < 0.25 * front.sum(1).min()


def test_hits_stand_back_from_the_place_that_sings():
    song, beside, away = _Song(), [], []
    song.settle()
    for index in range(90 * 12):
        singing = index % 30 < 20
        hit = _struck(zones.LOW, zones.SNAP) if index % 27 < 4 else QUIET
        voice = _sound(*zones.SUNG_LANES, level=3.4) if singing else QUIET
        frame = song.step([max(pair) for pair in zip(hit, voice)])
        drives = np.array(song.runtime._section_drives)                     # (before the outline's own easing)
        slot = int(np.argmax(drives[VOICE]))
        place = np.array(frame.voice_places).reshape(-1, 3)[slot]
        if index > 90 and drives[VOICE].max() > 0.3:
            near = np.array(zones.ZONE_DIRECTIONS) @ place > 0.75
            beside.append(drives[:zones.SHELL_ZONES][near].max(initial=0.0))
            away.append(drives[:zones.SHELL_ZONES][~near].max())
    assert np.mean(away) > 3.0 * np.mean(beside)


def test_a_hit_lights_its_cluster_by_its_strength_and_spills_on_its_neighbours():
    from tools.visualizer_replay.sphere_zones import hit_light

    drives = np.zeros((2, zones.ZONE_COUNT))
    drives[:, 4] = 0.35, 0.8
    light = hit_light(drives, np.zeros((2, len(NOWHERE))), DIRECTIONS, drives ** zones.LIGHT_BY_STRENGTH)
    chord = np.linalg.norm(DIRECTIONS - np.array(zones.ZONE_DIRECTIONS[4]), axis=1)
    middle, beside = int(chord.argmin()), (chord > zones.PATCH_REACH) & (chord < 0.7)
    assert light[1, middle] > 0.6 and light[1, middle] > 2.0 * light[0, middle]     # by the hit's strength
    assert (light[1, beside] > 0.01).all() and light[1, beside].max() < 0.4 * light[1, middle]
    assert (light[:, chord > zones.HIT_REACH] == 0.0).all()                         # and the rest of the ball stays dark


def test_a_voice_that_opens_on_a_raised_place_lets_it_down_without_a_jump():
    drives, places = np.zeros((12, zones.ZONE_COUNT)), np.zeros((12, len(NOWHERE)))
    drives[:, 4], places[:, :3] = 0.78, zones.ZONE_DIRECTIONS[4]
    drives[:, VOICE[0]] = np.minimum(0.17 * np.arange(12), 0.8)
    travel = fragment_radial(drives, places, DIRECTIONS, WEIGHTS, POLARITY, STRENGTH)
    assert np.abs(np.diff(travel, axis=0)).max() < 1.1 * BLOCK
    from tools.visualizer_replay.sphere_zones import hit_light
    lights = drives.copy()                                                          # the voice's comes over a dozen frames
    lights[:, VOICE[0]] = 0.8 * np.arange(12) / 11.0
    light = hit_light(drives, places, DIRECTIONS, lights)
    assert light[0].max() > 0.5 and np.abs(np.diff(light, axis=0)).max() < 0.55 * light.max()


def test_loud_bass_and_kicks_never_take_the_voices_places_or_its_turn():
    def sing(bass):
        song = _Song()
        rest = _sound(zones.LOW, level=4.5) if bass else QUIET
        voice = _sound(*((zones.LOW, *zones.SUNG_LANES) if bass else zones.SUNG_LANES), level=4.5 if bass else 3.0)
        voice = tuple(min(value, 3.0) if zones.lane_bands(BANDS, 0)[zones.MID][0] <= band else value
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
        frames = [song.step(_sound(*zones.SUNG_LANES, level=level)) for _ in range(int(seconds / FRAME))]
        return [max(frame.section_drives[zone] for zone in own) for frame in frames]

    loud = sung(3.2, 0.8)
    soft = sung(1.6, 0.6)
    assert 0.05 < soft[-1] < 0.6 * loud[-1]                                 # it follows the voice down
    louder = sung(3.2, 0.5)
    assert louder[-1] > 1.5 * soft[-1]                                      # and up again
    held = sung(3.2, 6.0)
    assert held[-1] < 0.4 * louder[-1]                                      # one held note does not hold its place out
    # Within half a second the swell is up; from there it only eases.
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


def _singing(loudness, *, bass=0.5, voice=3.0, seconds=1.6):
    """The voice's own places, frame by frame, under this much bass."""
    song = _Song(interpolated=True)
    for _ in range(90):
        song.step(_sound(zones.LOW, level=bass), loudness=loudness)
    spectrum = [0.5] * BANDS
    for lane, level in ((zones.LOW, bass), *((lane, voice) for lane in zones.SUNG_LANES)):
        first, stop = zones.lane_bands(BANDS, 0)[lane]
        spectrum[first:stop] = [level] * (stop - first)
    own = list(zones.LANE_ZONES[zones.VOWEL])
    return np.array([song.step(spectrum, loudness=loudness).section_drives
                     for _ in range(int(seconds / FRAME))])[:, own]


def test_loud_bass_leaves_the_voice_as_high_as_it_sings_alone():
    alone, over = _singing(12.0), _singing(12.0, bass=4.5)
    assert over.max() > 0.9 * alone.max() > 0.3
    assert over[:9].max() > 0.10                                            # there at once


def test_the_voice_travels_from_phrase_to_phrase_and_each_phrase_keeps_its_place():
    """The next phrase opens elsewhere, in view; what still stands never moves; none sings on the side turned away."""
    song = _Song(interpolated=True, sphere_base_rotation_speed=0.2)
    song.settle()
    places, frames = [], []
    for _phrase in range(12):
        for index in range(90):
            frames.append(song.step(_sound(*zones.SUNG_LANES) if index % 30 < 20 else QUIET, loudness=11.0))
        for _ in range(60):
            frames.append(song.step(QUIET, loudness=9.0))
    drives = np.array([frame.section_drives for frame in frames])[:, VOICE]
    at = np.array([frame.voice_places for frame in frames]).reshape(len(frames), -1, 3)
    moved = np.abs(np.diff(at, axis=0)).max(2) > 1e-9
    assert (drives[:-1][moved] < 0.05).all()                                # only a place that is home is given away
    for frame, slot in np.argwhere(moved):
        places.append(at[frame + 1, slot])
        assert turned([frames[frame + 1].rotation_phase], places[-1][None], {"sphere_spin_direction": "Default"})[0, 0, 2] > 0.25
    assert len(places) >= 11 and all(np.dot(a, b) <= 0.5 + 1e-9 for a, b in zip(places, places[1:]))
    # What is heard of the voice is in view all the while.
    lead = drives.argmax(1)
    near = np.array([turned([frame.rotation_phase], at[index, slot][None], {"sphere_spin_direction": "Default"})[0, 0, 2]
                     for index, (frame, slot) in enumerate(zip(frames, lead))])
    assert (near[drives.max(1) > 0.3] > 0.1).mean() > 0.97


def test_when_everything_strikes_the_voice_keeps_its_size():
    def struck(*lanes):
        song = _Song()
        song.settle()
        return max(_peak(song, _struck(*lanes)).section_drives[zone] for zone in VOICE)

    assert struck(*range(len(zones.LANES))) > 0.95 * struck(zones.LOW, zones.VOWEL) > 0.1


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


OTHERS = list(SHELL)


def test_below_the_fragment_floor_nothing_moves_while_the_music_grows_louder():
    held = _Song(interpolated=True, sphere_fragment_energy_floor=1.0)
    for _ in range(90):
        held.step(loudness=5.0, intensity=0.6)
    assert _rising(held, intensity=0.6).max() == 0.0
    sung = [held.step(_sound(*zones.SUNG_LANES), loudness=12.0, intensity=0.6).section_drives for _ in range(90)]
    assert np.max(sung) == 0.0
    # When the passage climbs past the floor the singing comes in from the ball; it does not appear at full size.
    joined = np.array([held.step(_sound(*zones.SUNG_LANES, level=level), loudness=12.0).section_drives
                       for level in [3.0] * 15 + [0.5] * 9 + [3.0] * 21])        # at its next syllable
    assert joined[-1, VOICE].max() > 0.2 and np.diff(np.vstack([sung[-1:], joined]), axis=0)[:, VOICE].max() < 0.23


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
    assert song.runtime._voice_peak > 0.05
    first = song.step(loudness=14.0, activation=2)
    assert max(first.section_drives) == 0.0
    assert np.max([song.step(loudness=14.0, activation=2).section_drives for _ in range(60)]) < 0.01


def test_nothing_moves_on_the_ball_without_a_sound_that_moves_it():
    song = _Song(interpolated=True)
    song.settle()
    assert _rising(song).max() == 0.0                                       # louder alone is the body's to show


def test_between_two_syllables_the_voice_sinks_and_never_blinks():
    song = _Song(interpolated=True)
    song.settle()
    frames = []
    for index in range(270):                                                # the music falls away with each syllable
        singing = index % 30 < 18
        frames.append(song.step(_sound(*zones.SUNG_LANES, level=3.2) if singing else QUIET,
                                loudness=12.0 if singing else 6.0))
    drives, places = np.array([f.section_drives for f in frames]), np.array([f.voice_places for f in frames])
    voice = drives[90:, VOICE].max(1).reshape(-1, 30)
    assert (voice.min(1) > 0.15 * voice.max(1)).all() and (voice.min(1) < 0.8 * voice.max(1)).all()
    own = voice_hills(drives, places, DIRECTIONS, np.array([f.zone_lights for f in frames]))[1][90:]
    assert own.max(1).min() > 0.6                                           # its colour holds from one to the next


def test_a_travelling_piece_comes_home_beside_what_its_sound_raised():
    """The piece leaves the struck hill its blocks; the drawn record names its zone, wherever on the shell it lies."""
    from rendering.quick.visualizer.implementations.sphere_voxel import sphere_particle_cohort_values
    from widgets.spotify_visualizer.render_state import SphereParticleCohort

    song = _Song()
    song.settle()
    frame = song.step(_struck(zones.LOW), kick=1.0)
    (cohort,), struck = frame.particle_cohorts, int(np.argmax(frame.section_drives))
    assert zones.ZONE_LANES[struck] == zones.ZONE_LANES[cohort.section] == zones.LOW
    assert cohort.section != struck and frame.section_drives[cohort.section] < 0.6 * frame.section_drives[struck]
    for zone in SHELL:
        cohort = SphereParticleCohort(progress=0.5, strength=0.9, density=1.0, section=zone, lane=1,
                                      velocity_accent=1.0, vocal_bounce=0.0, outtake=False)
        assert sphere_particle_cohort_values((cohort,))["uCohortSection"][0] == zone


def test_half_the_places_move_at_once_only_at_a_rare_big_moment():
    everything = _struck(*range(len(zones.LANES)))

    def out(song, loudness):
        peak = max((song.step(everything, loudness=loudness) for _ in range(10)), key=lambda frame: sum(frame.section_drives))
        return (np.array(peak.section_drives)[:zones.SHELL_ZONES] > 0.15).mean()     # (a stub at the foot is out too)

    song, shares = _Song(), []
    song.settle()
    for _ in range(20):                                                     # a tutti every 0.6 s for 12 s
        shares.append(out(song, 16.0))
        song.settle(seconds=0.5)
    big = [share > 0.45 for share in shares]
    assert big[0] and 1 < sum(big) <= 3 and np.median(shares) < 0.35 and max(shares) < 0.75
    quieter = _Song()
    quieter.settle()
    assert out(quieter, 9.0) < 0.35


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


def _cohort(**changes):
    from widgets.spotify_visualizer.render_state import SphereParticleCohort

    return SphereParticleCohort(**{**dict(progress=0.5, strength=0.9, density=1.0, section=3, lane=1, velocity_accent=1.0,
                                          vocal_bounce=0.0, outtake=False), **changes})


def test_fragments_are_single_blocks_round_the_place_their_sound_struck():
    from tools.visualizer_replay.sphere_zones import in_cohort

    for zone in SHELL:
        apart = np.linalg.norm(DIRECTIONS - np.array(zones.ZONE_DIRECTIONS[zone]), axis=1)
        few, many = (in_cohort(DIRECTIONS, SEEDS, _cohort(section=zone, density=density), 1.0) for density in (0.1, 1.0))
        assert 2 <= few.sum() < many.sum() < 60
        for piece in (few, many):
            round_it = apart <= apart[piece].max()
            assert piece.sum() < 0.9 * round_it.sum()                       # not a slab of the shell: others stay
        assert apart[many].max() < 1.0                                      # and none from the far side
        others = in_cohort(DIRECTIONS, SEEDS, _cohort(section=zone, lane=2), 1.0)
        assert (others != many).any()                                       # the next hit there breaks off others


def test_a_fragment_leaves_whole_and_goes_without_a_speck_or_a_leap():
    from tools.visualizer_replay.sphere_zones import cohort_flow

    steps = [step * FRAME / 0.82 for step in range(int(0.82 / FRAME) + 2)]
    far, size = np.array([cohort_flow(_cohort(progress=min(1.0, at), outtake=True), SEEDS) for at in steps]).transpose(1, 0, 2)
    assert size[0].max() == 0.0 and size[-1].max() == 0.0 and far[0].max() == 0.0
    assert size.max(0).min() > 0.95                                         # every block is seen whole
    assert not ((size > 0.0) & (size < 0.45)).any()                          # and never a speck
    under_way = size > 0.0
    leap = np.abs(np.diff(far, axis=0))[under_way[1:] & under_way[:-1]]
    assert leap.max() < 0.08 and (np.diff(far, axis=0)[under_way[1:] & under_way[:-1]] >= 0.0).all()        # always outward
    first = np.argmax(under_way, axis=0)
    assert first.max() - first.min() > 8                                    # a burst: not all in one frame


@pytest.mark.parametrize("duration", (0.84, 1.9))
def test_a_fragment_that_comes_home_is_first_seen_to_leave_its_own_place(duration):
    """23 Dec 2026: it stood clear of the ball from its first frame, half as large as the rest."""
    from tools.visualizer_replay.sphere_zones import cohort_flow

    steps = [step * FRAME / duration for step in range(int(duration / FRAME) + 2)]
    for bounce in (0.0, 1.0):
        far, size = np.array([cohort_flow(_cohort(progress=min(1.0, at), vocal_bounce=bounce), SEEDS)
                              for at in steps]).transpose(1, 0, 2)
        assert (size == 1.0).all()                                          # whole all the way
        assert far[0].max() == far[-1].max() == 0.0 and far.max(0).min() > 0.8      # from its place, well out, and back
        first = np.argmax(far > 0.0, axis=0)
        beside = far[first, np.arange(len(first))]
        assert beside.max() < 0.12 and (far[first + 2, np.arange(len(first))] > beside).all()
        assert (np.argmax(far, axis=0) - first > 5).all()                   # its way out is several pictures long
        landing = np.diff(far, axis=0)[(far[:-1] > 0.0) & (far[1:] == 0.0)]
        assert np.abs(landing).max() < 0.02                                 # it settles, it does not drop


def test_a_fragment_turns_back_before_any_corner_of_it_leaves_the_picture():
    from tools.visualizer_replay.sphere_zones import flight_travel, projected, turned

    corner, draw = 0.23, np.random.default_rng(3)
    axes = draw.normal(size=(len(DIRECTIONS), 3))
    ways = DIRECTIONS + zones.FLOW_STRAY * axes / np.linalg.norm(axes, axis=1, keepdims=True)
    ways /= np.linalg.norm(ways, axis=1, keepdims=True)
    view = {"sphere_spin_direction": "Default", "sphere_turn": 0.1, "sphere_tilt": 0.2}
    toward, way = (turned(np.linspace(0.0, 40.0, 60), these, view) for these in (DIRECTIONS, ways))
    round_it = draw.normal(size=(40, 3))
    round_it *= corner / np.linalg.norm(round_it, axis=1, keepdims=True)
    for room, body in itertools.product(((3.6,) * 4, (2.3,) * 4, (2.0, 2.9, 2.9, 2.4)), (1.1, 1.4)):
        def outside(centre):
            """How far any corner stands past the picture's edge (above 0: it is cut)."""
            place = centre[..., None, :] + round_it
            seen, _w = projected(np.ones(place.shape[:-1]), place, 1.0)
            return np.maximum(np.maximum(-room[0] - seen[..., 0], seen[..., 0] - room[2]),
                              np.maximum(seen[..., 1] - room[1], -room[3] - seen[..., 1])).max(-1)
        start = toward * body
        travel = flight_travel(4.0, start, way, corner, SEEDS, room, 1.0)
        inside = outside(start) < -0.12
        assert inside.mean() > 0.8 and outside(start + way * travel[..., None])[inside].max() < -0.1     # nor comes near
        assert np.median(travel) > 0.3                                       # and still flies
        # Each turns back at a distance of its own: from one place and one way they do not gather as if under glass.
        up = np.broadcast_to((0.0, 1.0, 0.0), (len(SEEDS), 3))
        rise = flight_travel(4.0, up * body, up, corner, SEEDS, room, 1.0)
        assert np.ptp(np.percentile(rise, (10, 90))) > 0.5 * rise.max()


def _flown(cohorts=(), **parameters):
    """The ball with these cohorts under way, drawn by the native core, black round it: rows of red, green, blue."""
    from dataclasses import replace

    from tests.test_qtquick_extruded_spectrum import H, W, _snapshot
    from tools._native_snapshot_capture import draw, open_capture

    shot = _snapshot("sphere", **{**dict(sphere_fade_incoming_blocks=True, sphere_taste_the_rainbow_surfaces=True,
                                          sphere_gloss=0.05, sphere_specular=0.1), **parameters})
    shot = replace(shot, logical=replace(shot.logical, mode_state=replace(shot.logical.mode_state, particle_cohorts=tuple(cohorts))))
    capture = open_capture(W, H)
    try:
        return draw(capture, shot, (W, H), mode="sphere")[..., :3].astype(float)
    finally:
        capture.close()


TOP = max(SHELL, key=lambda zone: zones.ZONE_DIRECTIONS[zone][1])


@pytest.mark.qt
def test_a_flying_fragment_is_as_bright_as_its_cube_and_leaves_a_gap_that_closes_as_it_lands(qt_app):
    """23 Dec 2026: pieces flew olive beside yellow cubes, over a ball that was missing nothing."""
    ball = _flown().max(-1)
    away = _flown([_cohort(section=TOP, progress=0.45)]).max(-1)
    on_ball = ball > 12.0
    pieces, cubes = away[~on_ball & (away > 12.0)], ball[on_ball & (np.abs(away - ball) > 12.0)]
    assert pieces.size > 2000 and cubes.size > 1000
    assert np.median(pieces) > 0.95 * np.median(cubes) and np.percentile(pieces, 10) > 0.85 * np.percentile(cubes, 10)
    assert (on_ball & (away < 6.0)).sum() > 200                              # seen against the dark, the gap is a gap
    landed = _flown([_cohort(section=TOP, progress=0.9999)]).max(-1)
    assert np.abs(landed - ball).max() < 12.0                                # and nothing of it is left


def test_what_leaves_breaks_off_where_the_sound_struck_and_the_voices_where_it_sings():
    song = _Song(sphere_particle_outtake_enabled=True)
    song.settle()
    frame = song.step(_struck(zones.LOW), kick=1.0)
    (cohort,) = frame.particle_cohorts
    assert cohort.outtake and cohort.section == int(np.argmax(frame.section_drives[:zones.SHELL_ZONES]))
    voice = _Song(sphere_particle_outtake_enabled=True)
    voice.settle()
    leaving = []
    for index in range(120):
        frame = voice.step(_sound(*zones.SUNG_LANES), vocal=1.0 if index % 40 == 3 else 0.0)
        leaving += [(cohort.section, frame.voice_places) for cohort in frame.particle_cohorts if cohort.progress == 0.0]
    assert leaving
    for zone, places in leaving:
        place = np.array(places).reshape(-1, 3)
        assert (place @ np.array(zones.ZONE_DIRECTIONS[zone])).max() > 0.85


def test_a_hit_is_brighter_in_its_own_hue_and_pale_is_the_voices_alone():
    from rendering.quick.visualizer.implementations.sphere_voxel import _FRAGMENT_SOURCE

    start = _FRAGMENT_SOURCE.index("color *= mix(REST_LIGHT, HIT_LIGHT, hit);")
    lit = _FRAGMENT_SOURCE[start:_FRAGMENT_SOURCE.index("vec3 musicEmission", start)]
    assert "mix(color, own, HIT_RIM * hit * edgeDefinition)" in lit         # the rim is the block's own hue
    assert "vec3(1.0)" not in lit and "color / max(over, 1.0)" in lit       # as bright as it goes, never towards white
    assert "mix(VOICE_PALE_FACE * mix(0.3, 1.0, sings), VOICE_PALE_RAINBOW, every)" in _FRAGMENT_SOURCE


def test_the_shader_draws_the_zone_map_the_runtime_uses():
    from rendering.quick.visualizer.implementations.sphere_voxel import _VERTEX_SOURCE

    assert zones.zone_table_glsl() in _VERTEX_SOURCE
    for text in (f"/ {zones.PATCH_REACH:.9f}) / {1.0 - zones.PATCH_TOP:.9f}", f"pow(drive, {zones.PATCH_RISE:.9f})", f"{zones.PATCH_HEIGHT ** 4:.12f}",
                 f"{zones.VOICE_HEIGHT ** 4:.12f}", f"uFragmentStrength / {zones.STRENGTH_WHOLE:.9f}",
                 f"{zones.MOUND_GROWTH:.9f} * stands)", f"lowest ? {zones.FILL_STANDS[1]:.9f} : {zones.FILL_STANDS[0]:.9f}",
                 f"light * mix({zones.HIT_SPILL:.9f} * spill, 1.0",
                 f"middle * smoothstep(0.0, {zones.VOICE_QUIETS:.9f}, drive)",
                 f"mix({zones.VOICE_REACH[0]:.9f}, {zones.VOICE_REACH[1]:.9f}, drive)",
                 f"smoothstep({zones.VOICE_RIM[0]:.9f}, {zones.VOICE_RIM[1]:.9f}, dome)",
                 f"smoothstep({zones.VOICE_SHOWN[0]:.9f}, {zones.VOICE_SHOWN[1]:.9f}, light)",
                 f"smoothstep({zones.VOICE_WHOLE[0]:.9f}, {zones.VOICE_WHOLE[1]:.9f}, drive)",
                 f"{zones.TRACER_COURSE[0]:.9f} * sin(course)", f"{zones.TRACER_COURSE[1]:.9f} * (uTracerPhase + longitudinal)",
                 f"mix({zones.FLOW_REACH[0]:.9f}, {zones.FLOW_REACH[1]:.9f}, fullness)",
                 f"mix({zones.FLOW_SHARE[0]:.9f}, {zones.FLOW_SHARE[1]:.9f}, fullness)",
                 f"mix({zones.FLOW_OWN[0]:.9f}, {zones.FLOW_OWN[1]:.9f}, ownShare(73.9))",
                 f"{1.0 + zones.FLOW_LATE:.9f} - {zones.FLOW_LATE:.9f} * ownShare(131.7)",
                 f"max(progress - {zones.FLOW_SHRINKS:.9f}, 0.0)", f"max(progress - {zones.FLOW_OUT:.9f}, 0.0)",
                 f"{zones.FLOW_HOMEWARD:.9f} * smoothstep(0.0, {zones.FLOW_OUT:.9f}, progress)", f"step({zones.FLOW_CRUMB:.9f}, whole)", f"ahead)) - {zones.FLOW_CLEAR:.9f}, vec2(1.0e-3))"):
        assert text in _VERTEX_SOURCE, text


# ------------------------------------------------------------------------------------------ home, and inside the picture

def _syllables(song, seconds, *, loudness, sing=0.22, rest=0.11, intensity=1.0):
    """Singing without a pause: a syllable every third of a second; the frames."""
    beat, sung = round((sing + rest) / FRAME), round(sing / FRAME)
    return [song.step(_sound(*zones.SUNG_LANES) if index % beat < sung else QUIET, loudness=loudness,
                      intensity=intensity)
            for index in range(int(seconds / FRAME))]


def _longest_out(frames, own, above=0.30):
    """The longest any of these places stays out."""
    drives = np.array([frame.section_drives for frame in frames])[:, own]
    return max(_longest_run(column > above) for column in drives.T) * FRAME


def _longest_run(mask):
    return max(map(len, "".join("1" if on else "0" for on in mask).split("0")))


def test_no_place_stays_out_through_unbroken_singing_and_a_softer_passage_brings_them_home():
    song = _Song()
    song.settle()
    frames = _syllables(song, 20.0, loudness=9.5)
    assert _longest_out(frames, list(SHELL)) < 2.0
    assert _longest_out(frames, VOICE) < 3.0                    # an endless phrase moves on to another place
    # The voice stands under unbroken singing, and moves with every syllable of it: never still, never held high.
    home = np.array([[frame.section_drives[zone] for zone in VOICE] for frame in frames])[90:].max(1)
    beats = home[:len(home) // 30 * 30].reshape(-1, 30)
    assert (np.ptp(beats, axis=1) > 0.2 * beats.max(1)).all()
    assert _longest_run(home > 0.9 * home.max()) * FRAME < 0.35
    song = _Song()
    song.settle()
    loud = _syllables(song, 3.0, loudness=14.0)[-90:]
    after = _syllables(song, 1.5, loudness=7.0, intensity=0.5)
    reach = lambda frames: np.mean([sum(frame.section_drives) for frame in frames])
    assert reach(after[45:]) < 0.55 * reach(loud)               # half a second later, the voice still singing


def _travels(room, asked=4.0, body=1.3, perspective=1.0):
    """(drawn places, camera depth, travel) of every block sent ``asked`` radii out, over many turns of the ball."""
    from tools.visualizer_replay.sphere_zones import eased_travel, projected, turned

    toward = turned(np.linspace(0.0, 40.0, 60), DIRECTIONS, {"sphere_spin_direction": "Default", "sphere_turn": 0.1,
                                                             "sphere_tilt": 0.2})
    travel = eased_travel(np.full(toward.shape[:2], asked), body, toward, SEEDS, room, perspective)
    place, w = projected(body + travel, toward, perspective)
    return place, w, travel


def test_syllables_under_loud_bass_still_move_the_voices_places_far():
    song = _Song(interpolated=True)
    song.settle()
    own, frames = list(zones.LANE_ZONES[zones.VOWEL]), []
    for index in range(270):
        singing = index % 30 < 20
        spectrum = [max(pair) for pair in zip(_sound(zones.LOW, level=4.5),
                                              _sound(*zones.SUNG_LANES, level=3.4) if singing else QUIET)]
        frames.append(song.step(spectrum, loudness=11.0).section_drives)
    low, high = np.percentile(np.array(frames)[90:, own].max(1), [10, 90])
    assert high > 0.45 and high - low > 0.15                                # syllable by syllable


def test_the_voice_is_never_without_a_place_while_it_sings():
    song = _Song()
    song.settle()
    # Singing that dips between its notes and never stops.
    frames = [song.step(_sound(zones.VOWEL, level=3.2 if index % 18 < 9 else 2.2), loudness=11.0) for index in range(1080)]
    voice = np.array([[frame.section_drives[zone] for zone in VOICE] for frame in frames]).max(1)
    assert voice[45:].min() > 0.1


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
                  "sphere_shadow_enabled": False, "sphere_fade_incoming_blocks": False}
    card = _custom_presentation(400.0, 300.0, (10.0, 300.0))
    radius = sphere_pixel_geometry(card)[2]
    frame = card_frame(card, viewport=(0, 0, 1600, 1000))
    assert np.allclose(np.array(sphere_room(card, parameters, frame)) * radius, (200.0, 150.0, 200.0, 150.0))
    left, top, right, bottom = sphere_room(card, {**parameters, "sphere_allow_overflow": True}, frame)
    assert np.isclose(left * radius, 210.0, atol=0.01)           # the window's left edge, 10 past the card's
    assert np.allclose((right, bottom), top) and top * radius < 450.0       # as far as the scene is drawn, well inside the window


# ------------------------------------------------------------------------------------------------------- the lights

def _lit(song, spectrum, frames=6):
    from tools.visualizer_replay.sphere_zones import music_light

    states = [song.step(spectrum) for _ in range(frames)]
    return music_light([state.section_drives for state in states], [state.voice_places for state in states], DIRECTIONS, SEEDS,
                       [state.zone_lights for state in states])


def test_the_voice_lights_the_core_and_the_highs_glint_each_by_itself_and_at_once():
    here, core, glint = _lit(_Song(), QUIET)
    assert here.max() == core.max() == glint.max() == 0.0
    for lane in range(len(zones.LANES)):
        song = _Song()
        song.settle()
        here, core, glint = _lit(song, _sound(lane))
        voice, high = lane == zones.VOWEL, lane in (zones.SNAP, zones.AIR)
        assert (core[0].max() > 0.0) == (here[0].max() > 0.0) == voice      # in the frame it is heard
        assert (glint[0].max() > 0.0) == high
        if voice:                                                           # brightest where it sings
            at = 3 * song.runtime._voice_slot
            assert DIRECTIONS[np.argmax(here[-1])] @ np.array(song.runtime._voice_places[at:at + 3]) > 0.9
        if high:                                                            # a few blocks, all over the ball
            lit = glint[-1] > 0.0
            assert 0.03 < lit.mean() < 0.40
            assert (DIRECTIONS[lit].max(0) > 0.4).all() and (DIRECTIONS[lit].min(0) < -0.4).all()


def test_the_lights_ease_off_through_a_loud_passage():
    song = _Song(interpolated=True)
    song.settle()
    frames = [_lit(song, _sound(*range(5)) if index % 30 < 15 else QUIET, frames=1) for index in range(270)]
    core = np.array([frame[1][0, 0] for frame in frames])
    glint = np.array([frame[2][0] for frame in frames])
    assert core.max() > 0.2 and np.abs(np.diff(core)).max() < 0.12          # the whole ball never flashes
    fall = np.diff(glint, axis=0)
    assert (-fall).max() < 0.7 * fall.max()                                 # a glint fades slower than it comes
    dark = [_lit(song, QUIET, frames=1) for _ in range(180)][-1]
    assert max(light.max() for light in dark) < 0.02


def test_the_lights_are_off_until_they_are_asked_for():
    from core.settings.default_contract import require_canonical_default

    section = require_canonical_default("widgets.spotify_visualizer")
    assert all(section[key] == 0.0 for key in ("sphere_inner_glow", "sphere_edge_glints", "sphere_body_light"))
