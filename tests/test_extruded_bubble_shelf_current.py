"""The sunlit shelf's one current (N4.h, Canopy Cut): the kelp, the surface and the bubbles go the same way whatever
Stream Direction holds, and nothing that rises from the ledge is seen under it or half through it."""
from __future__ import annotations

import dataclasses
import math
from types import SimpleNamespace

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_paths import direction_of
from core.extruded_shelf import ledge
from widgets.spotify_visualizer.extruded_bubble_geometry import open_water
from core.steady_clock import steady
from rendering.native import extruded_bubble_shelf as shelf
from rendering.native import extruded_bubble_values as values
from rendering.native.extruded_bubble_shaders import HABITAT, member_name
from widgets.spotify_visualizer.extruded_bubble_frame_runtime import controls_from_parameters
from widgets.spotify_visualizer.extruded_bubble_simulation import (
    ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput, under_floor)

_SETTINGS = {key: value for key, value in require_canonical_default("widgets.spotify_visualizer").items()
             if key.startswith("extruded_bubble_")}
_GEOMETRY = {"size": (640, 360), "allocation": (640, 368), "aperture": 1.0, "shafts": (320, 180)}
UP = [0.0, -1.0, 0.0, 0.0, 1.0, 0.0]
RIGHT, LEFT = [-0.3, -1.0, -0.1, 0.3, 1.0, 0.1], [0.3, -1.0, -0.1, -0.3, 1.0, 0.1]


def _parameters(**own) -> dict:
    scene = {"kelp": True, "kelp_ground": "Shelf", "light_type": "Sunlit Surface", "stream_direction": UP, **own}
    return {**_SETTINGS, "scene3d_detail": "High", **{f"extruded_bubble_{key}": value for key, value in scene.items()}}


def _settled(**own) -> dict:
    return values.settings_values(_parameters(**own), _GEOMETRY)


@pytest.mark.parametrize("stream", [RIGHT, LEFT])
def test_kelp_surface_and_bubbles_go_one_way(stream):
    held = _settled(stream_direction=stream)
    x, _y, z = direction_of(controls_from_parameters(_parameters(stream_direction=stream)).stream_path)
    bubbles = (x / math.hypot(x, z), z / math.hypot(x, z))
    assert held[member_name(HABITAT, "uKelpAlong")] == pytest.approx(bubbles)
    for water in ("backdrop", "probe_backdrop"):            # the picture's water, and the water the bubbles mirror
        carried = held[member_name(water, "uSurfaceWay")]   # added to the place looked up: the waves go the other way
        assert [-v / math.hypot(*carried) for v in carried] == pytest.approx(bubbles)


def test_a_stream_straight_up_still_has_a_current():
    along = _settled()[member_name(HABITAT, "uKelpAlong")]
    assert math.hypot(*along) == pytest.approx(1.0, abs=1e-3)


def test_off_the_shelf_the_stream_turns_neither_kelp_nor_surface():
    names = [member_name(HABITAT, "uKelpAlong"), member_name("backdrop", "uSurfaceWay"), member_name("beads", "uBirthFloor")]
    valley = _settled(kelp_ground="Valley")                     # the valley's own current: its surface goes the kelp's way too
    assert [-v / math.hypot(*valley[names[1]]) for v in valley[names[1]]] == pytest.approx(valley[names[0]], abs=1e-3)
    up, left = (_settled(kelp_ground="Valley", stream_direction=stream) for stream in (UP, LEFT))
    assert [up[name] for name in names] == [left[name] for name in names]
    assert up[names[2]][3] == 0.0 < _settled()[names[2]][3]                     # no ground for the chains to rise from


def test_what_mirrors_the_shelf_s_water_sees_its_waves_whatever_the_style():
    """Water Surface has no row on the shelf: a value held from another scene must not reach the bubbles' cube."""
    assert _settled(surface_style="Ripples") == _settled(surface_style="Wavelets")


def test_the_shelf_s_surface_goes_by_its_own_clock_and_nothing_else_does():
    from tests.test_native_eb_program_record import _snapshot

    state = dataclasses.replace(_snapshot(motion_phase=2.5).logical.mode_state, surface=(0.75, 0.5, 0.25))
    (ledge, ledge_counts, _s), (valley, valley_counts, _t) = (values.state_values(dataclasses.replace(
        state, parameters={**state.parameters, **_parameters(kelp_ground=ground)}), _GEOMETRY) for ground in ("Shelf", "Valley"))
    for program in ("backdrop", "probe_backdrop", HABITAT):
        assert ledge[program]["uSurfaceTravel"] == pytest.approx(steady(0.75))
        assert valley[program]["uSurfaceTravel"] == pytest.approx(steady(2.5))
    assert ledge_counts[shelf.SURFACE_FIELD][:2] == (0.5, 0.25) and not any(valley_counts[shelf.SURFACE_FIELD])
    assert all(ledge[HABITAT][name] == valley[HABITAT][name] for name in ("uKelpSway", "uKelpCurrent"))
    assert ledge["beads"]["uBeadTravel"] == valley["beads"]["uBeadTravel"]


def _heard(loud: float, seconds: float = 12.0, *, hits: float = 0.0, simulation=None):
    """The ledge's frames under music held that loud (0: a pause)."""
    simulation = simulation or ExtrudedBubbleSimulation(7)
    controls = controls_from_parameters(_parameters(stream_direction=RIGHT))
    frames = []
    for step in range(int(seconds * 60)):
        hit = (("kick", hits),) if hits and step % 30 == 0 else ()
        frames.append(simulation.advance(MusicInput(1 / 60, loud > 0.0, intensity=loud, onsets=hit, body_bands=(loud,) * 3), controls))
    return frames


def test_loud_music_hurries_the_ledge_s_surface_only_a_little():
    def pace(frames):
        return (frames[-1].surface[0] - frames[-240].surface[0]) / (frames[-1].time - frames[-240].time)

    rest, loudest = pace(_heard(0.0)), pace(_heard(1.0, hits=1.0))
    assert 0.0 < rest < loudest < 1.6 * rest
    whole = _heard(1.0, hits=1.0)
    assert whole[-1].motion_phase - whole[-240].motion_phase > 5.0 * (whole[-1].surface[0] - whole[-240].surface[0])


def test_music_lifts_the_ledge_s_swells_and_no_beat_shakes_them():
    quiet, loud = _heard(0.0), _heard(0.9, hits=1.0)
    assert quiet[-1].surface[1:] == pytest.approx((0.0, 0.0), abs=1e-3)
    assert loud[-1].surface[1] > 0.6 and max(f.surface[2] for f in loud[-120:]) > 0.3
    settled = [f.surface[1] for f in loud[-240:]]
    assert max(settled) - min(settled) < 0.05
    fastest = max(abs(b.surface[1] - a.surface[1]) for a, b in zip(loud, loud[1:]))
    assert fastest * 60.0 < 3.0                                               # it takes a third of a second and more


def test_off_the_shelf_a_frame_has_no_surface_of_its_own():
    controls = controls_from_parameters(_parameters(kelp_ground="Valley"))
    assert controls.floor is None and controls.open_water is None
    assert ExtrudedBubbleSimulation(7).advance(MusicInput(1 / 60, True, intensity=0.8), controls).surface == ()


def test_bubbles_rise_from_all_of_the_ledge_s_water():
    """Near and far, left, middle and right of the home view; about as many far as near and more; in loose groups, and few
    before the stand."""
    water = open_water(_parameters())
    seen: dict[int, tuple[float, float]] = {}
    small = []
    for bubbles in _swum(ledge(_parameters()), seconds=80.0, water=water):
        for b in bubbles:
            if b.ident not in seen:
                seen[b.ident] = (b.at[0], water.eye - b.at[2])
                if not b.large:
                    small.append(seen[b.ident])
    places = list(seen.values())
    assert len(places) > 80
    middle = 0.5 * (water.near + water.far)
    far = [p for p in places if p[1] > middle]
    assert 0.4 * len(places) < len(far) < 0.9 * len(places)
    for third in (lambda x: x < -1 / 3, lambda x: abs(x) <= 1 / 3, lambda x: x > 1 / 3):
        assert sum(third(x / (water.broad * away)) for x, away in places) > 0.12 * len(places)
    before = [p for p in places if p[0] < water.stand[0] and p[1] < water.stand[1]]
    assert len(before) < 0.08 * len(places)
    # In loose groups: most rise beside the one before them, where any two of them stand far apart.
    apart = sorted(math.dist(a, b) for a, b in zip(small, small[1:]))
    any_two = sorted(math.dist(a, b) for i, a in enumerate(small) for b in small[i + 1:])
    assert apart[len(apart) // 2] < 0.65 * any_two[len(any_two) // 2]        # a scatter: about as far as any two


def _seen(bubbles, eye):
    """Each bubble well in view as the home view sees it: (its way from the eye, how far off, its radius as an angle)."""
    out = []
    for b in bubbles:
        way = [p - e for p, e in zip(b.at, (0.0, 0.0, eye))]
        away = math.hypot(*way)
        if b.alpha > 0.25:
            out.append(([w / away for w in way], away, b.radius / away))
    return out


def test_bubbles_at_one_depth_never_cross_like_linked_rings():
    water = open_water(_parameters())
    crossed = frames = pairs = 0
    for step, bubbles in enumerate(_swum(ledge(_parameters()), seconds=40.0, water=water)):
        if step % 20:
            continue
        frames += 1
        seen = _seen(bubbles, water.eye)
        for i, (way, away, radius) in enumerate(seen):
            for other, far, wide in seen[i + 1:]:
                if abs(away - far) < 0.125 * min(away, far):
                    pairs += 1
                    crossed += math.dist(way, other) < radius + wide
    assert pairs > 4 * frames                                                  # there is company at one depth to cross
    assert crossed < 0.05 * frames


def test_no_one_bubble_takes_the_ledge_s_view():
    """However loud it is, none covers more than a seventh of the picture's height (a view 60 degrees high)."""
    water = open_water(_parameters())
    widest = max(radius for bubbles in _swum(ledge(_parameters()), seconds=40.0, water=water)
                 for _way, _away, radius in _seen(bubbles, water.eye))
    assert 0.05 < widest / math.tan(math.radians(30.0)) < 1 / 7


def test_a_hit_that_stands_out_sends_up_more_bubbles():
    def born(hits):
        return len({row for frame in _heard(0.5, 20.0, hits=hits) for row in frame.bubbles[6::8]})

    assert born(1.0) > born(0.0) + 20


def test_the_ledge_s_water_is_full_from_the_first_frame():
    frame = ExtrudedBubbleSimulation(5).advance(
        MusicInput(1 / 60, False), controls_from_parameters(_parameters(stream_direction=RIGHT, mid_bubbles=[24, 40], large_bubbles=[2, 4])))
    rows = [frame.bubbles[i:i + 8] for i in range(0, len(frame.bubbles), 8)]
    assert len(rows) > 18
    heights = [row[1] for row in rows]
    assert min(heights) < 0.0 < 4.0 < max(heights)


def test_a_far_bubble_is_paler_than_a_near_one():
    import numpy as np

    rows = np.zeros((3, 8), np.float32)
    rows[:, 2], rows[:, 3], rows[:, 6] = (-5.0, -20.0, -30.0), 0.5, 1.0
    near, middle, far = shelf.paled(rows, (0.0, 0.0, 0.0), (6,))[:, 6]
    assert near == 1.0 > middle > far > 0.25
    assert rows[2, 6] == 1.0                                                   # the frame's own rows are left as they were


def _swum(floor, *, seed=5, seconds=14.0, doublets=0.0, water=None):
    """Every bubble's record at every step of a loud and quiet passage."""
    controls = ExtrudedBubbleControls(
        large_count=(3.0, 6.0), mid_count=(8.0, 14.0), breathing=(0.5, 0.9), small_pulse=(0.2, 0.8), doublets=doublets,
        stream_path=tuple(RIGHT), stream_speed=(0.12, 0.2), bubble_spread=2.0 if water is None else 1.0, surface_scene=True, floor=floor,
        open_water=water, collision_scope="off")
    simulation = ExtrudedBubbleSimulation(seed)
    for step in range(int(seconds * 60)):
        loud = 0.5 + 0.5 * math.sin(step / 25.0)
        simulation.advance(MusicInput(1 / 60, True, intensity=loud, body_bands=(loud,) * 3), controls)
        yield [SimpleNamespace(ident=b.ident, at=(b.x, b.y, b.z), radius=b.visual_radius, alpha=b.alpha, large=b.large)
               for b in simulation._bubbles]


@pytest.mark.parametrize("doublets", [0.0, 1.0])
@pytest.mark.parametrize("everywhere", [False, True])
def test_a_bubble_fades_in_over_the_ledge_and_never_through_it(doublets, everywhere):
    floor = ledge(_parameters())
    first: dict[int, float] = {}
    whole = set()
    steps = _swum(floor, doublets=doublets, water=open_water(_parameters()) if everywhere else None)
    if everywhere:
        grown = {b.ident for b in next(steps)}                                  # those the water is full of at the start
    for bubbles in steps:
        bubbles = [b for b in bubbles if not everywhere or b.ident not in grown]
        for b in bubbles:
            first.setdefault(b.ident, b.alpha)
            if b.alpha > 0.0:
                assert under_floor(b.at, 0.0, floor) < 0.0                      # its middle never in the ground
            if b.alpha > 0.5:
                whole.add(b.ident)
                assert under_floor(b.at, b.radius, floor) <= 1e-6               # nor any of it once it is seen well
    assert len(whole) > 8 and max(first.values()) < 0.1


def test_births_on_the_ledge_keep_apart_where_they_stand():
    """The room a birth takes is judged where it comes in, over the ledge, never down where the stream starts."""
    floor = ledge(_parameters())
    simulation = ExtrudedBubbleSimulation(96)
    controls = ExtrudedBubbleControls(large_count=(12.0, 12.0), mid_count=(0.0, 0.0), stream_path=tuple(RIGHT), bubble_spread=2.0,
                                      floor=floor, collision_scope="off")
    for _ in range(12):
        simulation._spawn(True, controls, direction_of(tuple(RIGHT)), anywhere=False)
    born = simulation._bubbles
    assert len(born) >= 3
    for i, a in enumerate(born):
        assert under_floor((a.x, a.y, a.z), a.current_radius, floor) <= 1e-6
        for b in born[i + 1:]:
            assert math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) >= a.current_radius + b.current_radius


def test_a_sinking_bubble_leaves_as_it_touches_the_ledge():
    floor = ledge(_parameters())
    controls = ExtrudedBubbleControls(
        large_count=(0.0, 0.0), mid_count=(6.0, 6.0), stream_path=(0.0, 1.0, 0.0, 0.0, -1.0, 0.0), stream_speed=(0.2, 0.2),
        drift=(0.0, 0.0), sway=0.0, surface_scene=True, floor=floor, collision_scope="off")
    simulation = ExtrudedBubbleSimulation(3)
    touched = set()
    for _step in range(int(25.0 * 60)):
        simulation.advance(MusicInput(1 / 60, True, intensity=0.8, body_bands=(0.8,) * 3), controls)
        for b in simulation._bubbles:
            if under_floor((b.x, b.y, b.z), b.visual_radius, floor) > 0.0:
                assert b.leaving
                touched.add(b.ident)
    assert touched - {b.ident for b in simulation._bubbles}                     # they went: none is left lying there


def test_without_the_ledge_the_bubbles_rise_out_of_the_deep():
    floor = ledge(_parameters())
    assert ledge(_parameters(kelp_ground="Valley")) is None
    assert any(b.alpha > 0.5 and under_floor(b.at, b.radius, floor) > 0.0 for bubbles in _swum(None) for b in bubbles)


def test_every_shadow_on_the_shelf_is_read_with_the_tier_s_taps():
    import re

    from rendering.gl_programs import extruded_bubble_shelf as texts

    reads = [call for text in (texts._ROCK_MAP_GLSL, texts._KELP_MAP_GLSL)
             for call in re.findall(r"lightDepthLit\((.*)\);", text)]
    assert len(reads) == 2 and all("int(shelf_map.w)" in call for call in reads)
