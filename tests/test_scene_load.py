"""``tools/scene_load.py``: a run's readings as shares of the whole card and the whole processor."""
from __future__ import annotations

import pytest

from tools import scene_load
from tools.visualizer_live_check import FULL_CLOCK_MHZ, summarise_process_samples


def _samples(busy, clock, cpu=80.0):
    return [{"perf_ns": i, "tree_3d_pct": busy, "gpu_pct": busy, "gpu_clock_mhz": clock, "cpu_core_pct": cpu} for i in range(5)]


def test_the_same_work_is_the_same_share_at_a_low_clock_and_at_the_full_one(monkeypatch):
    monkeypatch.setattr("os.cpu_count", lambda: 16)
    slow = summarise_process_samples(_samples(40.0, FULL_CLOCK_MHZ / 4), None, 90.0)
    fast = summarise_process_samples(_samples(10.0, FULL_CLOCK_MHZ), None, 90.0)
    assert slow["card_share_pct"] == fast["card_share_pct"] == 10.0
    assert slow["processor_share_pct"] == 5.0


def test_a_run_that_drew_too_few_pictures_is_not_called_lighter():
    process = {"card_share_pct": 50.0, "processor_share_pct": 5.0, "cpu_core_pct": 80.0}
    full = scene_load.row_of("a:1", {"process": process, "frames_per_s": 90.0})
    late = scene_load.row_of("a:1", {"process": process, "frames_per_s": 45.0})
    assert (full["card_pct"], late["card_pct"]) == (50.0, 100.0)
    assert full["slower_card_pct"] == 250


def test_a_run_without_readings_is_refused_and_no_zero():
    with pytest.raises(ValueError, match="no reading"):
        scene_load.row_of("a:1", {"process": {"card_share_pct": None, "processor_share_pct": 5.0}, "frames_per_s": 90.0})


def test_the_table_begins_with_the_heaviest_scene():
    rows = [scene_load.row_of(name, {"process": {"card_share_pct": share, "processor_share_pct": 1.0, "cpu_core_pct": 24.0},
                                     "frames_per_s": 90.0}) for name, share in (("light:1", 2.0), ("heavy:1", 40.0))]
    lines = scene_load.table(rows).splitlines()
    assert lines[2].startswith("| heavy:1 | 40 %") and lines[3].startswith("| light:1 | 2 %")


def test_a_swinging_scene_reads_its_mean_and_its_heavy_moments():
    readings = [r for busy in (20.0,) * 6 + (60.0,) * 4 for r in _samples(busy, FULL_CLOCK_MHZ)[:1]]
    process = summarise_process_samples(readings, None, 90.0)
    row = scene_load.row_of("a:1", {"process": process, "frames_per_s": 90.0})
    assert (row["card_pct"], row["heavy_pct"]) == (36.0, 60.0)


def test_a_clip_that_fills_the_time_of_a_picture_is_the_whole_card():
    whole = FULL_CLOCK_MHZ / scene_load.RATE                     # megacycles in one picture's time at the full clock
    row = scene_load.clip_row_of("a:1", {"gpu_megacycles": whole, "step_ms": 1000.0 / scene_load.RATE, "frames": 120, "clock_mhz": 900})
    assert (row["card_pct"], row["slower_card_pct"], row["of_one_thread_pct"]) == (100.0, 500, 100.0)
    with pytest.raises(ValueError, match="no reading"):
        scene_load.clip_row_of("a:1", {"gpu_megacycles": 0.0, "step_ms": 1.0, "frames": 0, "clock_mhz": 0})


def _known(times_as_long, mhz=2000):
    """The known load between the pictures, ``times_as_long`` as it takes alone."""
    from tools.visualizer_replay.mode_load import Waker

    return [(Waker.ALONE * 1000.0 / mhz * longer, mhz) for longer in times_as_long]


def test_a_game_beside_a_clip_does_not_make_the_scene_heavier():
    from tools.visualizer_replay.mode_load import work_of

    alone = work_of([(5.0, 2000)] * 40, _known([1.0] * 100))
    beside = work_of([(5.0, 2000), (15.0, 2000)] * 20, _known([1.0, 3.0] * 50))         # it had the card half of the time
    full = work_of([(10.0, 2000)] * 40, _known([2.0] * 100))                           # and here without a gap to learn from
    assert alone == pytest.approx((10.0, 1.0))
    assert beside == pytest.approx((10.0, 2.0))
    assert full == pytest.approx((10.0, 2.0))


def test_a_clip_that_swells_with_the_music_says_what_its_heaviest_moment_takes():
    from tools.visualizer_replay.mode_load import heaviest_of

    quiet, loud = [(2.0, 1000)] * 80, [(8.0, 1000)] * 10
    assert heaviest_of(quiet + loud + quiet, 1.0) == pytest.approx(8.0)
    assert heaviest_of(quiet + loud + quiet, 2.0) == pytest.approx(4.0)                 # and what others held up is taken out
    assert heaviest_of([(2.0, 1000), (8.0, 1000)], 1.0) == pytest.approx(5.0) and heaviest_of([], 1.0) == 0.0
    row = scene_load.clip_row_of("a:1", {"gpu_megacycles": 5.0, "heaviest_megacycles": 10.0, "step_ms": 1.0, "frames": 120, "clock_mhz": 900})
    assert row["heavy_pct"] == pytest.approx(2 * row["card_pct"], abs=0.2)


def test_each_picture_counts_at_the_clock_it_was_drawn_at_and_a_figure_is_always_given():
    from tools.visualizer_replay.mode_load import work_of

    slow, fast = [(20.0, 500)] * 3, [(5.0, 2000)] * 4
    assert work_of(slow + fast, _known([1.0] * 9, 500))[0] == pytest.approx(10.0)
    assert work_of(slow + fast, [])[0] == pytest.approx(10.0)                          # the known load was never read
    assert work_of([], _known([1.0])) == (0.0, 1.0)


def test_a_reading_says_what_clocks_the_card_ran_at():
    row = scene_load.clip_row_of("a:1", {"gpu_megacycles": 5.0, "step_ms": 1.0, "frames": 120, "clock_mhz": 900, "memory_lowest_mhz": 405})
    assert scene_load.clip_table([row]).splitlines()[2].endswith("| 900, 405 MHz |")
