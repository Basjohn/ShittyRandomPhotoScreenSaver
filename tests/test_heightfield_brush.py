"""The heightfield brush (``rendering.gl_programs.heightfield_brush``): the one owner of how a stroke paints the
authored terrain, used by the Studio's brush instrument. Pure: no Qt, no window."""
from __future__ import annotations

import math

import pytest

from rendering.gl_programs.heightfield_brush import (
    MIN_LAND, MODES, RADIUS_RANGE, BrushSettings, HeightfieldStroke, apply_brush, brush_reach, brush_weight,
    stroke_rate,
)


def _field(size=25, value=0.0):
    return {"version": 1, "size": size, "heights": [value] * (size * size)}


def _stroke(record, settings, path):
    stroke = HeightfieldStroke(record, settings)
    stroke.press(path[0])
    for point in path[1:]:
        stroke.to(point)
    return stroke.record()


def test_raise_lower_flatten_and_water_paint_where_the_stroke_runs():
    blank = _field()
    hard = BrushSettings(falloff=0.0)
    raised = _stroke(blank, hard, [(0.5, 0.25), (0.7, 0.25)])
    heights = raised["heights"]
    assert max(heights) > 0.0
    assert sum(heights[:13 * 25]) > 0.0 and sum(heights[13 * 25:]) == 0.0, "only the near rows were painted"
    lowered = _stroke(raised, BrushSettings(mode="Lower", falloff=0.0), [(0.5, 0.25)])
    assert sum(lowered["heights"]) < sum(heights)
    flatten = BrushSettings(mode="Flatten", falloff=0.0, strength=0.5, flatten_height=0.8)
    partway = max(_stroke(lowered, flatten, [(0.5, 0.25)])["heights"])
    assert max(lowered["heights"]) < partway < 0.79, "below 100% Flatten moves toward its height gradually"
    snapped = _stroke(lowered, BrushSettings(mode="Flatten", falloff=0.0, strength=1.0, flatten_height=0.8),
                      [(0.5, 0.25)])
    assert max(snapped["heights"]) == pytest.approx(0.8), "100% snaps the core"
    # Lower keeps land above water, so only Water paints the raised area back to exact water.
    flooded = _stroke(raised, BrushSettings(mode="Water", radius=RADIUS_RANGE[1], falloff=0.0),
                      [(0.4, 0.25), (0.8, 0.25)])
    assert flooded == blank
    assert set(flooded) == {"version", "size", "heights"}


@pytest.mark.parametrize("mode", ["Raise", "Lower", "Flatten"])
def test_a_stroke_depends_on_its_path_not_on_how_many_points_carry_it(mode):
    start = _field(value=0.3)
    results = []
    for steps in (1, 4, 23):
        results.append(_stroke(start, BrushSettings(mode=mode), [(0.2 + 0.6 * i / steps, 0.5)
                                                                  for i in range(steps + 1)])["heights"])
    changed = [abs(a - b) for a, b in zip(results[0], start["heights"])]
    assert max(changed) > 0.0
    for other in results[1:]:
        assert max(abs(a - b) for a, b in zip(results[0], other)) < 1e-9


def test_low_strength_is_gradual_and_strength_scales_smoothly():
    assert stroke_rate(0.01) < 1e-4 < stroke_rate(0.2) < stroke_rate(0.5) < stroke_rate(1.0)
    gains = [max(_stroke(_field(value=0.3), BrushSettings(strength=s), [(0.3, 0.5), (0.7, 0.5)])["heights"]) - 0.3
             for s in (0.01, 0.25, 1.0)]
    assert gains[0] < 0.002, "1% barely changes the land"
    assert 0.0 < gains[0] < gains[1] < gains[2]


def test_brush_profile_falls_off_softly_and_hardens_at_zero():
    distances = [i / 40 for i in range(80)]
    for falloff in (0.0, 0.3, 0.7, 1.0):
        weights = [brush_weight(d, falloff) for d in distances]
        assert all(a >= b for a, b in zip(weights, weights[1:])), "the profile only falls"
        assert brush_weight(0.0, falloff) == 1.0 and brush_weight(brush_reach(falloff) + 1e-9, falloff) == 0.0
    assert brush_weight(0.99, 0.0) == 1.0 and brush_weight(1.01, 0.0) == 0.0, "no falloff is a hard disc"
    assert brush_weight(0.6, 1.0) < brush_weight(0.6, 0.3) == 1.0
    assert brush_weight(1.1, 1.0) > brush_weight(1.1, 0.3) > 0.0
    assert brush_reach(1.0) > brush_reach(0.3) > 1.0


def test_flatten_approaches_its_height_with_falloff_and_snaps_only_at_full_strength():
    for start in (0.1, 0.9):
        value, previous_gap = start, abs(start - 0.5)
        for _ in range(12):
            value = apply_brush(value, "Flatten", 1.0, 0.15, 0.6, 0.5)
            gap = abs(value - 0.5)
            assert gap < previous_gap and (value - 0.5) * (start - 0.5) > 0, "monotone, never overshooting"
            previous_gap = gap
    assert apply_brush(0.1, "Flatten", 1.0, 0.25, 1.0, 0.5) == pytest.approx(0.5)
    assert 0.1 < apply_brush(0.1, "Flatten", 0.4, 0.25, 1.0, 0.5) < 0.5, "the skirt blends even at 100%"
    assert apply_brush(0.1, "Flatten", 1.0, 0.25, 0.99, 0.5) < 0.5


def test_lower_never_makes_water_and_water_stays_exact():
    record = _field(value=0.05)
    for _ in range(6):
        record = _stroke(record, BrushSettings(mode="Lower", strength=1.0), [(0.2, 0.5), (0.8, 0.5), (0.2, 0.5)])
    assert min(record["heights"]) == pytest.approx(MIN_LAND) and min(record["heights"]) > 0.0
    assert 0.0 in _stroke(record, BrushSettings(mode="Water"), [(0.5, 0.5)])["heights"]
    assert apply_brush(0.0, "Lower", 1.0, 1.0, 1.0, 0.0) == 0.0, "lowering water leaves it water"


def test_a_round_brush_is_round_in_the_terrains_cells():
    size = 41
    heights = _stroke(_field(size), BrushSettings(), [(0.5, 0.5)])["heights"]
    centre = size // 2
    row = [heights[centre * size + x] for x in range(size)]
    column = [heights[y * size + centre] for y in range(size)]
    assert max(row) > 0.0
    assert row == pytest.approx(column, abs=1e-12)


def test_painting_never_resamples_the_record_and_keeps_its_basin():
    size = 17
    authored = [round((x * 7 + y * 3) % 11 / 10.0, 3) for y in range(size) for x in range(size)]
    record = {"version": 1, "size": size, "heights": list(authored), "basin": [2, 2, 12]}
    after = _stroke(record, BrushSettings(), [(0.1, 0.1)])
    assert after["size"] == size and len(after["heights"]) == size * size and after["basin"] == [2, 2, 12]
    far = (size - 1) * size + (size - 1)
    assert after["heights"][far] == authored[far]
    assert record["heights"] == authored, "the stroke paints a copy"


def test_brush_settings_admit_their_own_bounds():
    settings = BrushSettings()
    assert settings.admitted("radius", 9.0).radius == RADIUS_RANGE[1]
    assert settings.admitted("radius", -1.0).radius == RADIUS_RANGE[0]
    assert 0.0 < settings.admitted("strength", 0.0).strength
    assert settings.admitted("falloff", 2.0).falloff == 1.0
    assert settings.admitted("mode", "Not A Mode") == settings
    for mode in MODES:
        assert settings.admitted("mode", mode).mode == mode
    with pytest.raises(KeyError):
        settings.admitted("colour", 1.0)
    assert RADIUS_RANGE[0] <= settings.radius <= RADIUS_RANGE[1]


def test_the_studio_slider_takes_the_radius_range_from_the_brush():
    """The Studio's Radius row reads its range from the brush's one owner (it once kept its own copy)."""
    from pathlib import Path
    from types import SimpleNamespace

    from ui.studio.brush import StudioBrush
    brush = StudioBrush(SimpleNamespace(label="Terrain"), None, lambda: None, lambda: None)
    assert brush.as_map()["radius_range"] == list(RADIUS_RANGE)
    shell = (Path(__file__).resolve().parents[1] / "ui" / "studio" / "qml" / "StudioShell.qml").read_text("utf-8")
    row = shell[shell.index('name: "radius"'):shell.index('name: "strength"')]
    assert "radius_range" in row and f"{RADIUS_RANGE[1]}" not in row.replace("[0.0, 1.0]", "")


def _blocky(size=25):
    """A square plateau at 0.6 on land at 0.2, with a moat of water round the board's edge."""
    heights = []
    for y in range(size):
        for x in range(size):
            if min(x, y, size - 1 - x, size - 1 - y) < 2:
                heights.append(0.0)
            elif 8 <= x <= 16 and 8 <= y <= 16:
                heights.append(0.6)
            else:
                heights.append(0.2)
    return {"version": 1, "size": size, "heights": heights}


def _steepest(heights, size=25):
    """The largest height step between two neighbouring land cells."""
    return max(abs(heights[y * size + x] - heights[y * size + x + 1])
               for y in range(size) for x in range(size - 1)
               if heights[y * size + x] > 0.0 and heights[y * size + x + 1] > 0.0)


def test_smooth_rounds_a_sharp_edge_without_raising_or_lowering_the_land():
    blocky = _blocky()
    smooth = BrushSettings(mode="Smooth", radius=RADIUS_RANGE[1], falloff=0.0, strength=1.0)
    rounded = _stroke(blocky, smooth, [(0.3, 0.5), (0.7, 0.5)])["heights"]
    assert _steepest(rounded) < 0.75 * _steepest(blocky["heights"])     # the cliff becomes a slope
    land = [i for i, h in enumerate(blocky["heights"]) if h > 0.0]
    before, after = (sum(blocky["heights"][i] for i in land) / len(land), sum(rounded[i] for i in land) / len(land))
    assert after == pytest.approx(before, abs=0.01)                      # rounded, not raised or lowered
    assert min(rounded[i] for i in land) >= 0.2 - 1e-9 and max(rounded) <= 0.6 + 1e-9


def test_smooth_keeps_water_and_land_and_leaves_a_plain_slope_as_it_is():
    blocky = _blocky()
    smooth = BrushSettings(mode="Smooth", radius=RADIUS_RANGE[1], falloff=0.0, strength=1.0)
    rounded = _stroke(blocky, smooth, [(0.05, 0.05), (0.95, 0.95)])["heights"]
    water = [i for i, h in enumerate(blocky["heights"]) if h == 0.0]
    assert all(rounded[i] == 0.0 for i in water)                         # water stays exact water
    assert all(rounded[i] >= MIN_LAND for i, h in enumerate(blocky["heights"]) if h > 0.0)
    slope = {"version": 1, "size": 25, "heights": [0.1 + 0.02 * x for _y in range(25) for x in range(25)]}
    kept = _stroke(slope, smooth, [(0.5, 0.5)])["heights"]
    interior = [y * 25 + x for y in range(1, 24) for x in range(1, 24)]
    assert max(abs(kept[i] - slope["heights"][i]) for i in interior) < 1e-9


def _ring(x, y):
    """A lake (water) rising to a plateau that drops by a cliff to flat land well inside the brush's rim."""
    d = math.hypot(x / 24 - 0.5, y / 24 - 0.5)
    return 0.0 if d < 0.08 else 0.2 + 3.0 * (d - 0.08) if d < 0.25 else 0.71 if d < 0.3 else 0.4


def _ridge(x, y):
    """A ridge against the grid's left edge, flat land everywhere else."""
    return 0.8 if x <= 2 and 8 <= y <= 16 else 0.4


@pytest.mark.parametrize("shape, centre", [(_ring, (0.5, 0.5)), (_ridge, (0.0, 0.5))])
def test_smooth_holds_the_land_s_total_at_a_coast_and_the_grid_s_edge(shape, centre):
    """Cells share height only with land (water and the grid's edge reflect), so under an even brush the land's total
    holds exactly where a one-sided mean lifts a coast or pulls the edge inward."""
    heights = [shape(x, y) for y in range(25) for x in range(25)]
    smooth = BrushSettings(mode="Smooth", radius=RADIUS_RANGE[1], falloff=0.0, strength=1.0)
    once = HeightfieldStroke({"version": 1, "size": 25, "heights": heights}, smooth)
    once.press(centre)
    rounded = once.record()["heights"]
    assert sum(rounded) == pytest.approx(sum(heights), abs=1e-9)
    assert _steepest(rounded) < _steepest(heights)
    assert all(r == 0.0 for r, h in zip(rounded, heights) if h == 0.0)


def test_smooth_paints_only_under_the_brush_and_depends_on_its_path():
    big = 49
    plateau = {"version": 1, "size": big, "heights": [0.6 if 20 <= x <= 28 and 20 <= y <= 28 else 0.2
                                                      for y in range(big) for x in range(big)]}
    small = BrushSettings(mode="Smooth", radius=RADIUS_RANGE[0], falloff=0.0, strength=1.0)
    touched = _stroke(plateau, small, [(20 / 48, 0.5)])["heights"]
    changed = {i for i, (a, b) in enumerate(zip(touched, plateau["heights"])) if a != b}
    assert changed and all(abs(i % big - 20) <= 3 and abs(i // big - 24) <= 3 for i in changed)
    results = [_stroke(plateau, BrushSettings(mode="Smooth"), [(0.3 + 0.4 * i / steps, 0.5) for i in range(steps + 1)])
               ["heights"] for steps in (1, 4, 23)]
    assert results[0] != plateau["heights"]
    assert all(max(abs(a - b) for a, b in zip(results[0], other)) < 1e-9 for other in results[1:])


def test_smooth_reads_the_land_as_the_dab_found_it():
    blocky = _blocky()
    once = HeightfieldStroke(blocky, BrushSettings(mode="Smooth", radius=RADIUS_RANGE[1], falloff=0.0))
    once.press((0.5, 0.5))
    heights = once.record()["heights"]
    mirrored = [heights[y * 25 + (24 - x)] for y in range(25) for x in range(25)]
    flipped = [heights[(24 - y) * 25 + x] for y in range(25) for x in range(25)]
    assert heights == pytest.approx(mirrored) and heights == pytest.approx(flipped)   # symmetric both ways
