"""The beat yardstick (``tools/visualizer_replay/beat_yardstick``) finds what was put in, and says nothing where it
cannot. Nothing here is a mark for a mode or for the analysis."""
from __future__ import annotations

import numpy as np
import pytest

from tools.visualizer_replay import beat_yardstick as yard
from tools.visualizer_replay.beat_songs import RATE, clip_of, make_song

FRAME = 1.0 / 90.0
T = np.arange(0.0, 30.0, FRAME)
BEATS = np.array(make_song("steady120").beats)


def planted(delay: float, every: int = 1, beats=BEATS, seed: int = 0) -> np.ndarray:
    """A line that jumps ``delay`` after every ``every``-th beat and dies away, over a little restlessness."""
    line = 0.01 * np.random.default_rng(seed).random(len(T))
    for beat in beats[::every]:
        on = T >= beat + delay
        line[on] += np.exp(-(T[on] - beat - delay) / 0.08)
    return line


@pytest.mark.parametrize("delay", (0.0, 0.05, 0.12))
def test_a_planted_answer_and_its_delay_are_found(delay):
    result = yard.measure(T, planted(delay), BEATS, 1.0)
    assert result["figures"] and result["share"] > 0.95
    assert abs(result["delay_ms"] / 1000 - delay) <= FRAME            # within one frame
    assert result["between"] < 0.3 < result["chance_between"]
    text = yard.describe(result)
    assert f"beats counted {len(BEATS)}" in text and "by chance" in text and "95% interval" in text


def test_an_answer_to_every_second_beat_reads_as_half():
    result = yard.measure(T, planted(0.05, every=2), BEATS, 1.0)
    assert result["figures"] and 0.4 < result["share"] < 0.6


@pytest.mark.parametrize("tempo", ("slow90", "fast160", "tempo_change", "waltz"))
def test_other_tempos_and_meters_are_followed(tempo):
    beats = np.array(make_song(tempo).beats)
    result = yard.measure(T, planted(0.05, beats=beats), beats, 1.0)
    assert result["figures"] and result["share"] > 0.9 and abs(result["delay_ms"] - 50) <= 1000 * FRAME


@pytest.mark.parametrize("delay", (0.0, 0.05))
def test_the_same_beats_moved_half_a_beat_or_shuffled_give_no_figure(delay):
    line = planted(delay)
    moved = BEATS + np.median(np.diff(BEATS)) / 2
    shuffled = np.sort(np.random.default_rng(3).uniform(0.5, 29.5, len(BEATS)))
    for wrong in (moved, shuffled):
        result = yard.measure(T, line, wrong, 1.0)
        assert not result["figures"] and "inside chance" in result["why"]
        assert "share" not in result and "No figure" in yard.describe(result)


def test_on_fast_beats_half_a_beat_late_is_still_another_beats():
    beats = np.arange(0.5, 29.5, 60.0 / 180.0)            # half a beat is 167 ms, inside the 200 ms of a slow song
    assert yard.measure(T, planted(0.0, beats=beats), beats, 1.0)["figures"]
    assert not yard.measure(T, planted(0.0, beats=beats), beats + 30.0 / 180.0, 1.0)["figures"]


def test_the_dying_away_of_a_movement_is_no_answer():
    beats = np.array(make_song("fast160").beats)        # half a beat later, the jump's tail is still falling
    assert not yard.measure(T, planted(0.12, beats=beats), beats + np.median(np.diff(beats)) / 2, 1.0)["figures"]


def test_a_movement_that_is_only_busy_does_not_score():
    results = [yard.measure(T, np.random.default_rng(seed).random(len(T)), BEATS, 1.0, seed=seed)
               for seed in range(12)]
    scored = [r["share"] for r in results if r["figures"]]
    assert len(scored) <= 2 and all(share < 0.4 for share in scored)      # about one in twenty slips through


def test_no_known_beats_or_too_few_give_no_figure():
    assert make_song("no_beat").beats == ()
    line = planted(0.05)
    assert yard.measure(T, line, (), 1.0)["why"] == "no known beats"
    assert yard.measure(T, line, BEATS, 0.0)["why"] == "no known beats"          # nobody knows where they are
    few = yard.measure(T, line, BEATS[:yard.MIN_BEATS - 1], 1.0)
    assert not few["figures"] and "too few beats" in few["why"] and "share" not in few
    assert "not stated" in yard.describe(yard.measure(T, line, BEATS))


def test_a_line_is_compared_with_its_earlier_self():
    same = yard.compare((T, planted(0.05)), (T, planted(0.05)), BEATS, 1.0)
    assert "cannot be told apart" in yard.describe_comparison(same) and same["share"] == 0.0
    changed = yard.compare((T, planted(0.05)), (T, planted(0.12, every=2)), BEATS, 1.0)
    low, high = changed["share_interval"]
    assert high < 0.0 and changed["share"] < -0.4 and changed["delay_ms"] > 40
    assert "a real difference" in yard.describe_comparison(changed)
    lost = yard.compare((T, planted(0.05)), (T, np.random.default_rng(1).random(len(T))), BEATS, 1.0)
    assert not lost["figures"] and "No figure" in yard.describe_comparison(lost)


def test_a_made_song_is_exact_seeded_and_has_its_drums_where_it_says():
    song = make_song("bass_between", 12)
    assert np.array_equal(song.pcm, make_song("bass_between", 12).pcm)
    assert not np.array_equal(song.pcm, make_song("bass_between", 12, seed=2).pcm)
    for place in (*song.kicks, *song.bass):
        at = int(round(place * RATE))
        before, after = song.pcm[at - 960:at], song.pcm[at:at + 960]
        assert np.abs(after).max() > 4 * np.abs(before).max()          # it starts at that sample
    gaps = np.diff(make_song("tempo_change").beats)
    assert gaps[0] > 1.2 * gaps[-1] and make_song("waltz").beats_per_bar == 3


@pytest.fixture(scope="module")
def heard(qapp):
    """A made song with a beat and one without, each as the mode's own runtime moved to it."""
    songs = {name: make_song(name, 12) for name in ("steady120", "no_beat")}
    return songs, {name: yard.record_mode(clip_of(song), "concrete_rain") for name, song in songs.items()}


def test_a_mode_replayed_on_a_made_song_is_told_from_the_song_moved(heard):
    songs, lines = heard
    beats = np.array(songs["steady120"].beats)
    real = yard.measure(*lines["steady120"], beats, 1.0)
    moved = yard.measure(*lines["steady120"], beats + 0.25, 1.0)
    assert real["figures"] and not moved["figures"]


def test_the_song_without_a_beat_gives_no_figure_even_against_a_made_up_one(heard):
    _songs, lines = heard
    assert yard.measure(*lines["no_beat"], (), 1.0)["why"] == "no known beats"
    assert not yard.measure(*lines["no_beat"], 0.5 + 0.5 * np.arange(22), 1.0)["figures"]


def test_onsets_are_sorted_to_the_kick_or_the_bass_note_they_follow():
    kicks, bass = (1.0, 2.0), (1.5, 2.5)
    rows = yard.sort_onsets([(1.02, "kick"), (1.53, "kick"), (2.51, "kick"), (2.8, "kick"), (2.03, "snare")],
                            kicks, bass)
    assert rows["kick"] == {"events": 4, "on_kick": 1, "kicks_with_one": 1, "kicks": 2, "on_bass": 2,
                            "notes_with_one": 2, "notes": 2, "elsewhere": 1}
    assert rows["snare"]["on_kick"] == 1 and rows["snare"]["on_bass"] == 0


def test_the_analysis_own_onsets_reach_the_count(qapp):
    song = make_song("bass_between", 8)
    rows = yard.sort_onsets(yard.onsets_of(clip_of(song), "concrete_rain"), song.kicks, song.bass)
    assert sum(r["on_kick"] for r in rows.values()) and sum(r["on_bass"] for r in rows.values())
    assert sum(r["elsewhere"] for r in rows.values()) < sum(r["events"] for r in rows.values()) / 2
