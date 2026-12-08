"""Window Motion's slide path and edge choice, pure (``ui/window_motion.py``; Spec.md "Window Motion"; plan step 7
rung 5). Synthetic screen layouts in logical pixels; the timings and the overshoot are the module's own constants."""
from __future__ import annotations

import random

import pytest

from ui.window_motion import (OVERSHOOT_PX, SLIDE_MS, SLIDE_OUT_MS, choose_edge, edge_order, slide_path,
                              start_rect)

EDGES = ("top", "bottom", "left", "right")
_AXIS = {"top": (1, 1), "bottom": (1, -1), "left": (0, 1), "right": (0, -1)}   # travel axis index, sign


def _overlaps(a, b) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _samples(path, step_ms: int = 5):
    return [path.position(t) for t in range(0, SLIDE_MS + step_ms, step_ms)]


DISPLAY = (0, 0, 2560, 1440)
SETTLED = (600, 300, 1100, 760)


@pytest.mark.parametrize("edge", EDGES)
def test_the_path_starts_wholly_past_the_edge_and_ends_exactly_on_the_settled_rect(edge):
    path = slide_path(edge, SETTLED, DISPLAY)
    start = (*path.start, SETTLED[2], SETTLED[3])
    assert not _overlaps(start, DISPLAY)                              # wholly off the display
    assert start == start_rect(edge, SETTLED, DISPLAY)
    assert path.position(0) == path.start
    assert path.position(SLIDE_MS) == path.end == SETTLED[:2]
    assert path.position(SLIDE_MS + 1000) == SETTLED[:2]


@pytest.mark.parametrize("edge", EDGES)
def test_the_overshoot_peaks_at_its_size_along_the_travel_and_settles_back(edge):
    path = slide_path(edge, SETTLED, DISPLAY)
    axis, sign = _AXIS[edge]
    across = 1 - axis
    samples = _samples(path, 1)
    travel = [sign * (point[axis] - SETTLED[axis]) for point in samples]
    assert max(travel) == OVERSHOOT_PX                                # 10 px past, never more
    assert path.position(SLIDE_OUT_MS) == path.peak
    assert sign * (path.peak[axis] - SETTLED[axis]) == OVERSHOOT_PX
    assert all(point[across] == SETTLED[across] for point in samples)  # along the travel only
    out = travel[:SLIDE_OUT_MS + 1]
    back = travel[SLIDE_OUT_MS:]
    assert out == sorted(out) and back == sorted(back, reverse=True)   # in, past, back: no other wobble


def test_the_operators_rig_right_falls_back_to_the_opposite_free_edge():
    display_1, display_2 = (0, 0, 2560, 1440), (2560, 0, 2560, 1440)  # DISPLAY2 to the right of DISPLAY1
    screens = (display_1, display_2)
    assert choose_edge("right", SETTLED, display_1, screens) == "left"
    for edge in ("left", "top", "bottom"):
        assert choose_edge(edge, SETTLED, display_1, screens) == edge


def test_after_the_opposite_edge_the_nearer_perpendicular_edge_is_taken():
    display = (0, 0, 2560, 1440)
    above, below = (0, -1440, 2560, 1440), (0, 1440, 2560, 1440)
    near_right = (1500, 300, 900, 700)
    near_left = (100, 300, 900, 700)
    assert edge_order("top", near_right, display) == ("top", "bottom", "right", "left")
    assert choose_edge("top", near_right, display, (display, above, below)) == "right"
    assert choose_edge("top", near_left, display, (display, above, below)) == "left"


def test_an_enclosed_display_gives_no_slide():
    width, height = 1920, 1080
    grid = [(column * width, row * height, width, height) for row in range(3) for column in range(3)]
    centre = grid[4]
    settled = (centre[0] + 400, centre[1] + 200, 1000, 700)
    assert choose_edge("top", settled, centre, grid) is None


def test_a_neighbour_beside_only_part_of_the_edge_blocks_only_where_the_window_would_pass():
    display = (0, 0, 2560, 1440)
    above_left_half = (0, -1080, 1280, 1080)
    under_free_half = (1400, 300, 1000, 700)
    under_neighbour = (100, 300, 1000, 700)
    screens = (display, above_left_half)
    assert choose_edge("top", under_free_half, display, screens) == "top"
    assert choose_edge("top", under_neighbour, display, screens) == "bottom"


def test_a_settled_rect_reaching_onto_another_screen_gets_no_slide():
    display_1, display_2 = (0, 0, 2560, 1440), (2560, 0, 2560, 1440)
    straddling = (2000, 300, 1100, 760)                               # mostly on DISPLAY1, partly on DISPLAY2
    assert choose_edge("top", straddling, display_1, (display_1, display_2)) is None
    assert choose_edge("top", straddling, display_1, (display_1,)) == "top"   # control: alone, it slides


def test_the_overshoot_never_leaves_the_display():
    display = (0, 0, 2560, 1440)
    flush_bottom = (600, 1440 - 760, 1100, 760)
    path = slide_path("top", flush_bottom, display)
    assert path.peak == path.end                                       # no room past the far side: no overshoot
    near_bottom = (600, 1440 - 760 - 4, 1100, 760)
    path = slide_path("top", near_bottom, display)
    assert path.peak[1] - near_bottom[1] == 4
    assert max(point[1] for point in _samples(path, 1)) + 760 <= 1440


def test_over_random_layouts_no_part_of_any_chosen_path_lies_on_another_screen():
    generator = random.Random(20261208)
    checked = 0
    for _ in range(400):
        display = (0, 0, generator.choice((1920, 2560, 3840)), generator.choice((1080, 1440, 2160)))
        screens = [display]
        for _neighbour in range(generator.randint(0, 4)):
            width, height = generator.choice(((1920, 1080), (2560, 1440), (1080, 1920)))
            side = generator.choice(EDGES)
            if side == "right":
                origin = (display[2], generator.randint(-height + 1, display[3] - 1))
            elif side == "left":
                origin = (-width, generator.randint(-height + 1, display[3] - 1))
            elif side == "bottom":
                origin = (generator.randint(-width + 1, display[2] - 1), display[3])
            else:
                origin = (generator.randint(-width + 1, display[2] - 1), -height)
            candidate = (*origin, width, height)
            if not any(_overlaps(candidate, other) for other in screens):
                screens.append(candidate)
        width = generator.randint(700, min(1600, display[2]))
        height = generator.randint(500, min(1000, display[3]))
        settled = (generator.randint(0, display[2] - width), generator.randint(0, display[3] - height), width, height)
        edge = choose_edge(generator.choice(EDGES), settled, display, screens)
        if edge is None:
            continue
        path = slide_path(edge, settled, display)
        for point in _samples(path):
            rect = (*point, width, height)
            assert not any(_overlaps(rect, other) for other in screens[1:]), (edge, settled, screens, point)
        checked += 1
    assert checked > 200                                               # the layouts exercised real slides


def test_an_unknown_edge_is_refused():
    with pytest.raises(ValueError):
        edge_order("diagonal", SETTLED, DISPLAY)
    with pytest.raises(ValueError):
        start_rect("diagonal", SETTLED, DISPLAY)
