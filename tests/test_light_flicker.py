"""The flicker measurement (``tools/visualizer_replay/light_flicker.py``) tells a light that strobes from one that
breathes, and neither from fine detail that moves."""
from __future__ import annotations

import numpy as np

from tools.visualizer_replay.light_flicker import CEILING, GRID, cell_means, measure

FRAME = 1.0 / 90.0
SECONDS = 6.0
TIMES = np.arange(int(SECONDS / FRAME)) * FRAME
GREY, RED = np.ones(3), np.array((1.0, 0.0, 0.0))


def _picture(level, *, rows=slice(4, 12), columns=slice(6, 18), colour=GREY, ground=0.02):
    """Cells of a dark picture with one lamp that follows ``level`` (0..1, one per frame)."""
    cells = np.full((len(TIMES), GRID[1], GRID[0], 3), ground, np.float32)
    cells[:, rows, columns] = (ground + np.asarray(level)[:, None, None, None] * colour).astype(np.float32)
    return cells


def _strobe(hertz):
    return 0.6 * ((TIMES * hertz) % 1.0 < 0.5)


def _breath(hertz, low=0.05, high=0.4):
    return low + (high - low) * (0.5 - 0.5 * np.cos(2.0 * np.pi * hertz * TIMES))


def test_a_strobing_lamp_fails_and_a_steady_or_a_breathing_one_does_not():
    strobe = measure(TIMES, _picture(_strobe(8.0)))
    assert strobe["verdict"] == "FAIL" and 7.0 <= strobe["general_field"] <= 9.0
    assert strobe["light_worst"] >= 7.0 and strobe["light_rise_frame"] > 30.0
    steady = measure(TIMES, _picture(np.full(len(TIMES), 0.4)))
    assert steady["verdict"] == "ok" and steady["light_worst"] == 0.0 and steady["detail"] == 0.0
    breath = measure(TIMES, _picture(_breath(0.5), ground=0.0))
    assert breath["verdict"] == "ok" and breath["light_worst"] <= 1.0
    assert breath["light_range"] > 30.0 and breath["light_rise_frame"] < 3.0      # it still goes from dark to bright


def test_flashes_below_the_ceiling_are_counted_and_pass_and_a_small_lamp_is_still_seen_to_flicker():
    twice = measure(TIMES, _picture(_strobe(2.0)))
    assert twice["verdict"] == "ok" and 1.5 <= twice["general_field"] <= 2.5
    small = measure(TIMES, _picture(_strobe(8.0), rows=slice(8, 11), columns=slice(10, 14)))
    assert small["verdict"] == "ok" and small["general_field"] == 0.0             # under a quarter of a 10 degree field
    assert small["light_worst"] >= 7.0                                           # but a lamp flickers, and is named
    screen = measure(TIMES, _picture(_strobe(8.0), rows=slice(0, 18), columns=slice(0, 32)))
    assert screen["general_screen"] > CEILING


def test_two_groups_of_cells_that_swing_against_each_other_are_not_counted_frame_by_frame():
    level = _strobe(1.0)
    cells = _picture(level, rows=slice(4, 12), columns=slice(6, 12))
    cells[:, 4:12, 12:18] = (0.62 - level)[:, None, None, None]
    assert measure(TIMES, cells)["general_field"] <= 2.5


def test_a_saturated_red_that_comes_and_goes_is_a_red_flash_however_dim():
    dim = measure(TIMES, _picture(0.5 * _strobe(6.0), colour=RED, ground=0.0))
    assert dim["red_field"] > CEILING and dim["verdict"] == "FAIL"
    assert dim["general_field"] == 0.0                                            # its luminance swings by 6 % only
    assert measure(TIMES, _picture(0.5 * _strobe(6.0), colour=np.array((1.0, 0.9, 0.8)), ground=0.0))["red_field"] == 0.0


def test_fine_detail_that_moves_is_reported_apart_and_is_no_flicker():
    rng = np.random.default_rng(3)
    cells = np.full((len(TIMES), GRID[1], GRID[0], 3), 0.05, np.float32)
    columns = np.arange(0, GRID[0], 4)                                            # rain: a drop in every fourth column
    offset = rng.integers(0, 6, len(columns))
    for index, t in enumerate(TIMES):
        for start in range(0, GRID[1], 6):
            rows = (start + offset + int(t * 40.0)) % GRID[1]
            cells[index, rows, columns] = 0.2
    rain = measure(TIMES, cells)
    assert rain["detail"] > 20.0
    assert rain["verdict"] == "ok" and rain["light_worst"] == 0.0


def test_a_cell_is_the_mean_light_of_its_pixels_not_of_their_codes():
    rows = np.zeros((GRID[1] * 4, GRID[0] * 4, 4), np.uint8)
    rows[::2, :, :3] = 255                                                        # half white, half black
    assert np.allclose(cell_means(rows), 0.5, atol=1e-3)


def test_a_bright_patch_that_moves_flashes_nothing_and_the_strict_reading_still_shows_it():
    cells = np.full((len(TIMES), GRID[1], GRID[0], 3), 0.05, np.float32)
    for index, t in enumerate(TIMES):                                             # blocks two cells wide march past
        columns = (np.arange(GRID[0]) + int(t * 12.0)) % 4 < 2
        cells[index][:, columns] = 0.5
    marching = measure(TIMES, cells)
    assert marching["verdict"] == "ok" and marching["general_field"] == 0.0 and marching["cells_field"] > 3.0


def test_the_light_alone_is_told_from_the_shape_it_lies_on():
    shape = _picture(_strobe(4.0), ground=0.0)                                    # a shape that comes and goes four times a second
    steady, strobing = 1.5 * shape, shape * (1.0 + 2.0 * (_strobe(8.0) > 0.0))[:, None, None, None]
    moved = measure(TIMES, steady, shape)
    assert moved["verdict"] == "ok" and moved["own_field"] == 0.0 and moved["general_field"] > 3.0
    still = _picture(np.full(len(TIMES), 0.2), ground=0.0)
    lamp = measure(TIMES, still * (1.0 + 2.0 * (_strobe(8.0) > 0.0))[:, None, None, None], still)
    assert lamp["verdict"] == "FAIL" and lamp["own_field"] >= 7.0
    assert measure(TIMES, strobing, shape)["own_worst"] > moved["own_worst"]
