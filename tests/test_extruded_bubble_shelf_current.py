"""The sunlit shelf's one current (N4.h, Canopy Cut): the kelp, the surface and the bubbles go the same way whatever
Stream Direction holds, and nothing that rises from the ledge is seen under it or half through it."""
from __future__ import annotations

import dataclasses
import math
from types import SimpleNamespace

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_paths import direction_of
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


def test_the_shelf_s_surface_keeps_its_own_pace_and_nothing_else_does():
    from tests.test_native_eb_program_record import _snapshot

    state = _snapshot(motion_phase=2.5).logical.mode_state
    ledge, valley = (values.state_values(dataclasses.replace(
        state, parameters={**state.parameters, **_parameters(kelp_ground=ground)}), _GEOMETRY)[0]
        for ground in ("Shelf", "Valley"))
    for program in ("backdrop", "probe_backdrop", HABITAT):
        assert ledge[program]["uSurfaceTravel"] == pytest.approx(shelf.SURFACE_PACE * valley[program]["uSurfaceTravel"])
    assert ledge[HABITAT]["uKelpCurrent"] == valley[HABITAT]["uKelpCurrent"]
    assert ledge["beads"]["uBeadTravel"] == valley["beads"]["uBeadTravel"]


def _swum(floor, *, seed=5, seconds=14.0, doublets=0.0):
    """Every bubble's record at every step of a loud and quiet passage."""
    controls = ExtrudedBubbleControls(
        large_count=(3.0, 6.0), mid_count=(8.0, 14.0), breathing=(0.5, 0.9), small_pulse=(0.2, 0.8), doublets=doublets,
        stream_path=tuple(RIGHT), stream_speed=(0.12, 0.2), bubble_spread=2.0, surface_scene=True, floor=floor,
        collision_scope="off")
    simulation = ExtrudedBubbleSimulation(seed)
    for step in range(int(seconds * 60)):
        loud = 0.5 + 0.5 * math.sin(step / 25.0)
        simulation.advance(MusicInput(1 / 60, True, intensity=loud, body_bands=(loud,) * 3), controls)
        yield [SimpleNamespace(ident=b.ident, at=(b.x, b.y, b.z), radius=b.visual_radius, alpha=b.alpha)
               for b in simulation._bubbles]


@pytest.mark.parametrize("doublets", [0.0, 1.0])
def test_a_bubble_fades_in_over_the_ledge_and_never_through_it(doublets):
    floor = shelf.ledge(_parameters())
    first: dict[int, float] = {}
    whole = set()
    for bubbles in _swum(floor, doublets=doublets):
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
    floor = shelf.ledge(_parameters())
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
    floor = shelf.ledge(_parameters())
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
    floor = shelf.ledge(_parameters())
    assert shelf.ledge(_parameters(kelp_ground="Valley")) is None
    assert any(b.alpha > 0.5 and under_floor(b.at, b.radius, floor) > 0.0 for bubbles in _swum(None) for b in bubbles)


def test_every_shadow_on_the_shelf_is_read_with_the_tier_s_taps():
    import re

    from rendering.gl_programs import extruded_bubble_shelf as texts

    reads = [call for text in (texts._ROCK_MAP_GLSL, texts._KELP_MAP_GLSL)
             for call in re.findall(r"return lightDepthLit\((.*)\);", text)]
    assert len(reads) == 2 and all("int(shelf_map.w)" in call for call in reads)
