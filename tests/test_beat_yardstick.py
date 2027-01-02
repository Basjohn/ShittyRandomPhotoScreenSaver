"""The beat yardstick (``tools/visualizer_replay/beat_yardstick``) finds what was put in, and says nothing where it
cannot. Nothing here is a mark for a mode or for the analysis. How often its intervals hold over many tries is counted by
``beat_yardstick_odds``, not here."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from tools.visualizer_replay import beat_yardstick as yard
from tools.visualizer_replay.beat_songs import RATE, clip_of, make_song

FRAME = 1.0 / 90.0
T = np.arange(0.0, 30.0, FRAME)
BEATS = np.array(make_song("steady120").beats)
HALF_BEATS = BEATS + 0.25


@pytest.fixture(autouse=True)
def fewer_chance_draws(monkeypatch):
    monkeypatch.setattr(yard, "DRAWS", 100)


def jumps(places, size=1.0, noise: float = 0.01, seed: int = 0, t=T) -> np.ndarray:
    """A line that jumps at each place, by ``size`` (one, or one each), and dies away, over a little restlessness."""
    line = noise * np.random.default_rng(seed).random(len(t))
    for place, height in zip(places, np.broadcast_to(size, (len(places),))):
        on = t >= place
        line[on] += height * np.exp(-(t[on] - place) / 0.08)
    return line


def planted(delay: float, every: int = 1, beats=BEATS, seed: int = 0) -> np.ndarray:
    return jumps(beats[::every] + delay, seed=seed)


def wandering(delay: float, seed: int, answered=slice(None)) -> np.ndarray:
    """An answer to each beat (or to those ``answered``) that comes now earlier, now later, by 15 ms."""
    places = BEATS + delay + np.random.default_rng(seed).normal(0.0, 0.015, len(BEATS)).clip(-0.045, 0.045)
    return jumps(places[answered], noise=0.05, seed=seed)


@pytest.mark.parametrize("delay", (0.0, 0.05, 0.12))
def test_a_planted_answer_and_its_delay_are_found(delay):
    result = yard.measure(T, planted(delay), BEATS, 1.0)
    assert result["figures"] and result["share"] > 0.95
    low, high = result["delay_interval_ms"]
    assert low - 0.01 <= 1000 * delay <= high + 0.01 and high - low < 1100 * FRAME      # it hides inside one frame
    assert result["between"] < 0.1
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
    shuffled = 0.4 + np.cumsum(np.random.default_rng(3).uniform(0.36, 0.63, len(BEATS) - 1))
    for wrong in (moved, shuffled):
        result = yard.measure(T, line, wrong, 1.0)
        assert not result["figures"] and "no answer between -40 and 200 ms" in yard.describe(result)
        assert "share" not in result and "by chance" in yard.describe(result)


def test_on_fast_beats_half_a_beat_late_is_still_another_beats():
    beats = np.arange(0.5, 29.5, 60.0 / 180.0)            # half a beat is 167 ms, inside the 200 ms of a slow song
    assert yard.measure(T, planted(0.0, beats=beats), beats, 1.0)["figures"]
    assert not yard.measure(T, planted(0.0, beats=beats), beats + 30.0 / 180.0, 1.0)["figures"]


def test_on_slow_beats_an_answer_later_than_the_limit_is_none():
    beats = np.arange(0.5, 29.5, 1.0)
    assert yard.measure(T, planted(0.15, beats=beats), beats, 1.0)["figures"]
    assert not yard.measure(T, planted(0.3, beats=beats), beats, 1.0)["figures"]


def test_the_dying_away_of_a_movement_is_no_answer():
    beats = np.array(make_song("fast160").beats)        # half a beat later, the jump's tail is still falling
    assert not yard.measure(T, planted(0.12, beats=beats), beats + np.median(np.diff(beats)) / 2, 1.0)["figures"]


def test_a_movement_that_is_only_busy_does_not_score():
    for line in (lambda r: r.random(len(T)), lambda r: jumps(np.sort(r.uniform(0.0, 30.0, len(BEATS))))):
        results = [yard.measure(T, line(np.random.default_rng(seed)), BEATS, 1.0, seed=seed) for seed in range(12)]
        scored = [r["share"] for r in results if r["figures"]]
        assert len(scored) <= 2 and all(share < 0.4 for share in scored)      # about one in twenty slips through


def test_no_known_beats_or_too_few_give_no_figure():
    assert make_song("no_beat").beats == ()
    line = planted(0.05)
    assert yard.measure(T, line, (), 1.0)["why"] == "no known beats"
    assert yard.measure(T, line, BEATS, 0.0)["why"] == "no known beats"          # nobody knows where they are
    few = yard.measure(T, line, BEATS[:15], 1.0)
    assert not few["figures"] and "too few beats" in few["why"] and "share" not in few
    assert "not stated" in yard.describe(yard.measure(T, line, BEATS))


def test_a_line_is_compared_with_its_earlier_self():
    same = yard.compare((T, planted(0.05)), (T, planted(0.05)), BEATS, 1.0)
    assert "cannot be told apart" in yard.describe_comparison(same) and same["share"] == 0.0
    assert same["share_interval"][0] < -0.01 and same["share_interval"][1] > 0.01          # nor are they surely equal
    changed = yard.compare((T, planted(0.05)), (T, planted(0.12, every=2)), BEATS, 1.0)
    low, high = changed["share_interval"]
    assert high < 0.0 and changed["share"] < -0.4 and changed["delay_ms"] > 40
    assert "a real difference" in yard.describe_comparison(changed)


def test_a_comparison_says_that_an_answer_was_lost_or_won():
    answer, none = (T, planted(0.05)), (T, 0.01 * np.random.default_rng(1).random(len(T)))
    lost = yard.compare(answer, none, BEATS, 1.0)
    assert not lost["figures"] and "EARLIER 100% of the beats were answered, NOW" in yard.describe_comparison(lost)
    assert "NOW 100% of the beats are answered" in yard.describe_comparison(yard.compare(none, answer, BEATS, 1.0))
    late = yard.describe_comparison(yard.compare(answer, (T, planted(0.21)), BEATS, 1.0))
    assert "EARLIER 100%" in late and "just outside" in late


def test_equal_lines_are_not_told_apart_and_changed_ones_are():
    def told(now, earlier=wandering(0.08, 1), t=T):
        return ["a real difference" in line for line in
                yard.describe_comparison(yard.compare((T, earlier), (t, now), BEATS, 1.0)).splitlines()[-3:]]
    assert told(wandering(0.08, 2)) == [False, False, False]
    assert told(wandering(0.10, 2)) == [False, True, False]
    assert told(wandering(0.08, 2) + 0.4 * jumps(HALF_BEATS, noise=0.0)) == [False, False, True]
    assert told(wandering(0.08, 2, np.arange(len(BEATS)) % 3 > 0))[0]
    # the same jumps caught by frames that stand 5 ms later are the same answer
    apart = T + 0.005
    assert told(jumps(BEATS + 0.08, t=apart), jumps(BEATS + 0.08), apart) == [False, False, False]


# ----------------------------------------------------------------------------------- movement between the beats

def loud_half(loud: float, between: float) -> np.ndarray:
    size = np.where(BEATS < 15, 1.0, loud)
    return jumps(np.r_[BEATS + 0.05, HALF_BEATS + 0.05], np.r_[size, between * size])


def swelling(seconds: float) -> np.ndarray:
    line = 0.002 * np.random.default_rng(0).random(len(T))
    for beat in BEATS:
        up, on = (T >= beat) & (T < beat + seconds), T >= beat + seconds
        line[up] += 0.5 * (1 - np.cos(np.pi * (T[up] - beat) / seconds))
        line[on] += np.exp(-(T[on] - beat - seconds) / 0.15)
    return line


@pytest.mark.parametrize("line", (
    *(jumps(np.r_[BEATS, HALF_BEATS[np.random.default_rng(seed).random(len(BEATS)) < share]] + 0.05)
      for share in (0.3, 0.45) for seed in (1, 2)),
    jumps(np.r_[BEATS, HALF_BEATS] + 0.05, np.repeat((1.0, 0.5), len(BEATS))),
    loud_half(5.0, 0.3), loud_half(10.0, 0.2), swelling(0.2), jumps(BEATS + 0.05, noise=0.3)),
    ids=("30% a", "30% b", "45% a", "45% b", "half as large", "loud x5", "loud x10", "swell", "noise"))
def test_every_beat_answered_reads_so_whatever_moves_between_them(line):
    result = yard.measure(T, line, BEATS, 1.0)
    assert result["figures"] and result["share"] > 0.95


@pytest.mark.parametrize("line", (
    jumps(np.r_[BEATS, HALF_BEATS] + 0.05), jumps(BEATS + 0.05, noise=1.0),
    jumps(np.r_[BEATS, HALF_BEATS[np.random.default_rng(1).random(len(BEATS)) < 0.75]] + 0.05)),
    ids=("every half beat", "noise", "most half beats"))
def test_no_share_where_as_much_moves_between_the_beats(line):
    result = yard.measure(T, line, BEATS, 1.0)
    assert not result["figures"] and "share" not in result and "between the beats" in yard.describe(result)


def test_silence_says_how_much_moves_between_the_beats():
    every_half = yard.measure(T, jumps(np.r_[BEATS, HALF_BEATS] + 0.05, noise=0.0), BEATS, 1.0)["why"]
    assert float(every_half.split("largest is ")[1].split()[0]) == pytest.approx(1.0, abs=0.1)
    assert "largest is" not in yard.measure(T, np.ones(len(T)), BEATS, 1.0)["why"]


@pytest.mark.parametrize("noise", (0.01, 0.3))
def test_sparse_answers_read_as_what_they_are(noise):
    result = yard.measure(T, jumps(BEATS[::4] + 0.05, noise=noise), BEATS, 1.0)
    assert result["figures"] and result["share"] == pytest.approx(len(BEATS[::4]) / len(BEATS), abs=0.02)


def test_a_loud_passage_is_compared_with_itself():
    quiet = BEATS < 15
    line = jumps(BEATS[quiet] + 0.05, 0.5) + np.where(T > 15, 0.2, 0.0) * np.random.default_rng(3).random(len(T))
    result = yard.measure(T, line, BEATS, 1.0)
    assert result["figures"] and result["share"] == pytest.approx(quiet.mean(), abs=0.03)


def test_a_few_large_movements_neither_choose_the_delay_nor_hide_the_answers():
    line = planted(0.05) + 7.0 * jumps(BEATS[3::5] + 0.17, noise=0.0)
    result = yard.measure(T, line, BEATS, 1.0)
    assert result["share"] > 0.9 and abs(result["delay_ms"] - 50) <= 1000 * FRAME


@pytest.mark.parametrize("slow", (0.2 * T, np.sin(2 * np.pi * T / 7.0)), ids=("drift", "sway"))
def test_slow_movement_without_any_restlessness_is_no_answer(slow):
    line = slow + jumps(BEATS[::4] + 0.05, 0.3, noise=0.0)
    assert yard.measure(T, line, BEATS, 1.0)["share"] == pytest.approx(len(BEATS[::4]) / len(BEATS), abs=0.02)


def test_beats_in_doubt_widen_the_interval_of_the_share():
    results = [yard.measure(T, jumps(BEATS + 0.05, noise=0.5, seed=seed), BEATS, 1.0) for seed in range(4)]
    assert all(r["figures"] and r["share_interval"][1] > 0.995 for r in results)
    assert min(r["share"] for r in results) < 0.97


# ------------------------------------------------------------------------------------- what is refused, and why

def test_a_map_with_a_hole_is_refused():
    line = planted(0.05)
    middle = np.abs(BEATS - 15) < 3
    for beats, sure in ((BEATS, np.where(middle, 0.0, 1.0)), (BEATS[~middle], 1.0), (np.delete(BEATS, 30), 1.0)):
        result = yard.measure(T, line, beats, sure)
        assert not result["figures"] and "hole" in result["why"]
    assert yard.measure(T, line, BEATS, np.where(BEATS > 20, 0.0, 1.0))["figures"]      # unknown at the end: shorter
    half_time = np.r_[BEATS[BEATS < 15], BEATS[BEATS >= 15][::2]]
    assert yard.measure(T, jumps(half_time + 0.05), half_time, 1.0)["figures"]


def test_lines_and_maps_that_cannot_be_read_are_refused():
    line, doubled = planted(0.05), T.copy()
    doubled[1000] = doubled[999]
    for t in (doubled, np.roll(T, 1350)):
        assert "time does not rise" in yard.measure(t, line, BEATS, 1.0)["why"]
    comes_and_goes = np.column_stack((line, np.where(T > 10, 1.0, np.nan)))
    assert "come and go" in yard.measure(T, comes_and_goes, BEATS, 1.0)["why"]
    assert "too close" in yard.measure(T, line, np.arange(0.5, 29.5, 0.2), 1.0)["why"]


def test_beats_outside_the_line_do_not_count():
    beats = np.r_[BEATS, BEATS[-1] + 0.5 * np.arange(1, 20)]
    result = yard.measure(T, planted(0.05), beats, 1.0)
    assert result["beats"] == len(BEATS) and result["share"] > 0.95


@pytest.mark.parametrize("delay, inside", ((-0.06, False), (-0.04, True), (0.195, True), (0.205, False), (0.22, False)))
def test_an_answer_just_past_the_limits_is_hinted_at(delay, inside):
    result = yard.measure(T, planted(delay), BEATS, 1.0)
    assert result["figures"] == inside
    if not inside:
        assert result["past_share"] > 0.95 and abs(result["past_ms"] - 1000 * delay) <= 1000 * FRAME
        assert "just outside" in yard.describe(result)
    assert "just outside" not in yard.describe(yard.measure(T, 0.01 * T, BEATS, 1.0))


def test_chance_searches_for_its_delay_as_widely(monkeypatch):
    looked, score = [], yard._score
    monkeypatch.setattr(yard, "_score", lambda line, beats, early, late: looked.append((early, late)) or score(
        line, beats, early, late))
    yard.measure(T, planted(0.05), BEATS, 1.0)
    early, late = np.array(looked).T
    assert len(looked) == yard.DRAWS + 1 and set(early) == {early[0]} and min(late) > 0.14


def test_movement_is_change_a_second_up_or_down():
    t = np.cumsum(np.random.default_rng(0).uniform(0.005, 0.03, 50))
    for slope in (3.0, -3.0):
        assert yard.movement(t, slope * t)[1:] == pytest.approx(np.full(49, 3.0))
    assert yard.movement(t, np.column_stack((3.0 * t, 0.0 * t)))[1:] == pytest.approx(np.full(49, 1.5))


# ------------------------------------------------------------------------------------------------- how sure it is

def test_the_interval_of_the_share_has_width_even_when_all_are_answered():
    low, high = yard.measure(T, planted(0.05), BEATS, 1.0)["share_interval"]
    assert 0.92 < low < 0.95 and high == pytest.approx(1.0)
    few = yard.measure(T, planted(0.05), BEATS[:17], 1.0)
    assert 0.78 < few["share_interval"][0] < 0.85 and "So few beats" in yard.describe(few)


def test_answers_in_long_stretches_make_it_less_sure_and_it_says_so():
    stretches, scattered = np.arange(len(BEATS)) % 20 < 10, np.random.default_rng(2).permutation(len(BEATS)) % 2 == 0
    wide, narrow = (yard.measure(T, jumps(BEATS[yes] + 0.05), BEATS, 1.0) for yes in (stretches, scattered))
    widths = [r["share_interval"][1] - r["share_interval"][0] for r in (wide, narrow)]
    assert widths[0] > 1.8 * widths[1] and 0.22 < widths[1] < 0.4
    assert "come in long stretches: these" in yard.describe(wide) and "stretches" not in yard.describe(narrow)
    rare = [yard.describe(yard.measure(T, jumps(places + 0.05), BEATS, 1.0)) for places in (BEATS, BEATS[3::16])]
    assert "Too few beats are unanswered" in rare[0] and "Too few beats are answered" in rare[1]


def test_few_beats_do_not_hide_how_alike_neighbours_are():
    found = []
    for seed in range(200):
        r = np.random.default_rng(seed)
        yes = [r.random() < 0.5]
        while len(yes) < 59:
            yes.append(yes[-1] if r.random() > 0.25 else r.random() < 0.5)
        found.append(yard._alike(np.array(yes, float)))
    assert 7.0 <= np.median(found) < 14.0           # stretches of four: seven beats say what one alone would


def test_a_mean_is_as_sure_as_its_beats_allow():
    values = np.random.default_rng(4).normal(0.0, 1.0, 400)
    assert 0.09 < yard._mean_reach(values) < 0.13
    few = np.random.default_rng(5).normal(0.0, 1.0, (600, 6))
    assert np.mean([abs(six.mean()) <= yard._mean_reach(six) for six in few]) > 0.955


def test_a_delay_that_wanders_is_known_more_finely_than_a_frame():
    result = yard.measure(T, wandering(0.08, 3), BEATS, 1.0)
    low, high = result["delay_interval_ms"]
    assert low < 80 < high and 5.0 < high - low < 14.0
    others = [yard.measure(T, wandering(0.08, seed), BEATS, 1.0)["delay_ms"] for seed in range(4, 10)]
    assert abs(np.mean(others) - 80) < 3.0                           # neither early nor late on the whole
    b_low, b_high = result["between_interval"]
    assert 0.0 <= b_low < result["between"] < b_high < 0.2


def test_a_steady_tempo_is_said_out_loud():
    assert "own clock" in yard.describe(yard.measure(T, planted(0.05), BEATS, 1.0))
    steps = 0.5 + np.cumsum(np.random.default_rng(1).normal(0.0, 0.02, 60)).clip(-0.15, 0.15)
    free = 0.5 + np.cumsum(steps)
    free = free[free < 29.5]
    result = yard.measure(T, jumps(free + 0.05), free, 1.0)
    assert result["share"] > 0.95 and "own clock" not in yard.describe(result)


# ------------------------------------------------------------------------------------------- what a mode is read by

def frames(mode: str, *states) -> list:
    return [SimpleNamespace(mode_id=mode, mode_state=SimpleNamespace(**state)) for state in states]


def moved(mode: str, *states) -> list:
    first, values = yard.figures_of(frames(mode, *states), mode)
    assert first == 0
    return np.abs(np.diff(values, axis=0)).sum(1).tolist()


def test_a_wave_or_hit_moves_the_line_when_it_comes_and_not_when_it_leaves():
    old, new = (5.99, 0.0, 0.0, 0.8), (0.0, 0.1, 0.1, 0.6)
    came, left = moved("shockwave_grid", {"events": (old,)}, {"events": (old, new)}, {"events": (new,)})
    assert came > 0.5 and left < 0.02
    rest = dict(loud=0.5, runoff=0.0, stir=0.0, voice=0.0, window=0.0, surge=0.0, glitter=0.0, flares=(0.0,) * 8,
                past=(0.2, 0.0, 0.0))
    old, new = (0.0, 0.0, 0.4, 0.98), (1.0, 1.0, -0.5, 0.0)
    came, left = moved("concrete_rain", rest | {"strikes": old}, rest | {"strikes": new + old}, rest | {"strikes": new})
    assert came > 0.4 and left < 0.02


@pytest.mark.parametrize("mode, field, one, two", (
    ("bubble", "positions", (0.1, 0.1, 0.2, 1.0), (0.7, 0.6, 0.3, 1.0)),
    ("extruded_bubble", "bubbles", (1, 2, 3, 0.2, 1.0, 0, 7, -1), (4, 5, 6, 0.3, 1.0, 0, 8, -1))))
def test_bubbles_are_read_by_the_area_they_cover_and_not_by_their_places(mode, field, one, two):
    popped = one[:-5] + (0.0,) + one[-4:] if mode == "extruded_bubble" else one[:2] + (0.0, 1.0)
    changed, gone = moved(mode, {field: one + two}, {field: two + one}, {field: two})
    assert changed == pytest.approx(0.0) and gone == pytest.approx(0.04)
    assert moved(mode, {field: popped + two}, {field: two}) == pytest.approx([0.0])


def test_a_mode_whose_figures_come_and_go_or_that_names_none_is_refused(monkeypatch):
    with pytest.raises(ValueError, match="names no figures"):
        yard.figures_of(frames("new_mode", {}), "new_mode")
    monkeypatch.setitem(yard.READ_BY, "new_mode", ("its list", lambda f: f.mode_state.rows))
    with pytest.raises(ValueError, match="come and go"):
        yard.figures_of(frames("new_mode", {"rows": (1.0, 2.0)}, {"rows": (1.0,)}, {"rows": (1.0, 2.0)}), "new_mode")
    first, values = yard.figures_of(frames("new_mode", {"rows": ()}, {"rows": (1.0,)}, {"rows": (2.0,)}), "new_mode")
    assert first == 1 and values.tolist() == [[1.0], [2.0]]                # before it began it had nothing to say


def test_a_line_keeps_what_it_is(tmp_path):
    yard.save_line(tmp_path / "line.npz", T, planted(0.05), "a planted line")
    t, values, what = yard.load_line(tmp_path / "line.npz")
    assert "line: a planted line" in yard.describe(yard.measure(t, values, BEATS, 1.0), "", what)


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
