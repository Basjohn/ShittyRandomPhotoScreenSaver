"""Extruded Bubble's sunlit shelf (N4.h, Canopy Cut): Ground's second choice, absent from every scene that does not ask for
it, and its shadow map stands still."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from core.settings.default_contract import require_canonical_default
from rendering.native import extruded_bubble_program as program
from core.extruded_shelf import SHELF_HEIGHT, WIDEST_SEEN
from rendering.native import extruded_bubble_shelf as shelf
from rendering.native import extruded_bubble_values as values

_SETTINGS = {key: value for key, value in require_canonical_default("widgets.spotify_visualizer").items()
             if key.startswith("extruded_bubble_")}


def _parameters(**own) -> dict:
    """A scene on the shelf, with these settings of its own."""
    scene = {"kelp": True, "kelp_ground": "Shelf", "light_type": "Sunlit Surface", **own}
    return {**_SETTINGS, "scene3d_detail": "High", **{f"extruded_bubble_{key}": value for key, value in scene.items()}}


def _drawn(monkeypatch, *, vrs=False, **own) -> dict:
    """The program that scene is drawn with, its packs only named."""
    monkeypatch.setattr("rendering.native.extruded_bubble_shaders.pack", lambda name: name.encode())
    parameters = {**_parameters(**own), "scene3d_vrs": vrs}
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters)))
    return program.program(program.variant_of(snapshot))


def _named(plan: dict) -> list[str]:
    """Everything a program declares: passes, targets, images, buffers, and the samplers of any pass."""
    named = [part.name for kind in ("passes", "targets", "images", "buffers") for part in plan[kind]]
    return named + [sampler.name for step in plan["passes"] for sampler in getattr(step, "samplers", ())]


def _of(plan: dict, *words: str) -> list[str]:
    return [name for name in _named(plan) if any(word in name.lower() for word in words)]


@pytest.mark.parametrize("scene", [{"kelp_ground": "Valley"}, {"kelp": False}, {"light_type": "Deep Light"}])
def test_a_scene_off_the_shelf_has_nothing_of_it(monkeypatch, scene):
    plan = _drawn(monkeypatch, **scene)
    assert _of(plan, "shelf") == []
    assert shelf.shelf_values(_parameters(**scene)) == {}


def test_a_shelf_without_leaf_shadows_has_no_map(monkeypatch):
    assert _of(_drawn(monkeypatch, shelf_shadow=0.0), "shelf_map") == []
    assert _of(_drawn(monkeypatch), "shelf_map")


@pytest.mark.parametrize("shadow", [0.0, 1.0])
def test_the_depth_map_replaces_the_light_grid(monkeypatch, shadow):
    assert _of(_drawn(monkeypatch, shelf_shadow=shadow), "shade") == []
    assert _of(_drawn(monkeypatch, kelp_ground="Valley"), "shade")


def test_the_fronds_are_cast_before_anything_reads_them(monkeypatch):
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP

    plan = _drawn(monkeypatch)
    held = next(target for target in plan["targets"] if target.name == SHELF_MAP)
    assert held.depth and not held.colour
    order = [step.name for step in plan["passes"]]
    casts = [i for i, step in enumerate(plan["passes"]) if getattr(step, "target", None) == SHELF_MAP]
    readers = [step for step in plan["passes"] if any(s.texture.startswith(f"{SHELF_MAP}.") for s in getattr(step, "samplers", ()))]
    assert casts and {step.name for step in readers} >= {"kelp_rock", "kelp_leaf"}      # the ledge and the blades behind
    assert max(casts) < min(order.index(step.name) for step in readers)


@pytest.mark.parametrize("shadow", [0.0, 1.0])
def test_the_net_of_light_is_traced_before_the_ledge_reads_it(monkeypatch, shadow):
    from rendering.gl_programs.extruded_bubble_shelf_net import NET

    passes = _drawn(monkeypatch, shelf_shadow=shadow)["passes"]
    traced = [i for i, step in enumerate(passes) if getattr(step, "target", None) == NET]
    readers = [i for i, step in enumerate(passes) if any(s.texture.startswith(NET) for s in getattr(step, "samplers", ()))]
    assert traced and readers and max(traced) < min(readers)
    assert _of(_drawn(monkeypatch, kelp_ground="Valley"), NET) == []


@pytest.mark.parametrize("shadow", [0.0, 1.0])
def test_the_broken_front_is_settled_before_it_is_drawn_and_only_on_the_shelf(monkeypatch, shadow):
    from rendering.gl_programs.extruded_bubble_shelf_slabs import SLABS

    order = [step.name for step in _drawn(monkeypatch, shelf_shadow=shadow)["passes"]]
    assert order.index("kelp_slabs") < order.index("kelp_slab")
    valley = _drawn(monkeypatch, kelp_ground="Valley")
    assert _of(valley, SLABS, "kelp_slab") == []


def _bubble(away: float, radius: float, steady: float) -> np.ndarray:
    row = np.zeros((1, 12), np.float32)
    row[0, 2], row[0, 3], row[0, 7] = -away, radius, steady
    return row


@pytest.mark.parametrize("away", [0.5, 2.0, 6.0, 40.0])
def test_a_bubble_near_the_eye_never_fills_the_picture_and_still_breathes(away):
    tangent = 0.5
    calm, loud = (shelf.held_small(_bubble(away, radius, 1.0), (0.0, 0.0, 0.0), tangent) for radius in (1.0, 1.3))
    assert calm[0, 3] / (away * tangent) <= WIDEST_SEEN * 1.001
    assert loud[0, 3] / calm[0, 3] == pytest.approx(1.3)            # the music's own share of it is kept
    assert calm[0, 3] <= 1.0


def test_a_bubble_far_off_keeps_its_size_and_nearer_is_never_seen_smaller():
    seen = [shelf.held_small(_bubble(away, 1.0, 1.0), (0.0, 0.0, 0.0), 0.5)[0, 3] / away for away in (60.0, 20.0, 8.0, 3.0, 1.0)]
    assert seen[0] * 60.0 == pytest.approx(1.0, abs=0.01)
    assert seen == sorted(seen)


def test_a_bubble_toward_the_pictures_edge_is_eased_smaller_without_a_jump_and_still_breathes():
    axes = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

    def seen(high: float, radius: float = 2.0) -> float:            # its share of the picture, ``high`` of the way up it
        row = _bubble(8.0, radius, 2.0)
        row[0, 1] = high * 4.0
        return float(shelf.held_small(row, (0.0, 0.0, 0.0), 0.5, axes=axes, aspect=1.78)[0, 3]) / 4.0

    way = [seen(0.02 * step) for step in range(51)]
    assert way[0] == pytest.approx(float(shelf.held_small(_bubble(8.0, 2.0, 2.0), (0.0, 0.0, 0.0), 0.5)[0, 3]) / 4.0)
    assert way[-1] < 0.5 * way[0]
    assert max(abs(a - b) for a, b in zip(way, way[1:])) < 0.1 * way[0]
    assert seen(0.7, 4.0) == pytest.approx(2.0 * seen(0.7))         # the music's own share of it is kept there too
    assert 0.7 + seen(0.7, 4.0) < 1.0                               # swelled to twice its size, it is not cut off


def test_a_shadow_keeps_its_edge_while_vrs_is_on(monkeypatch):
    def rate(ground):
        plan = _drawn(monkeypatch, vrs=True, kelp_ground=ground)
        return next(step.shading_rate for step in plan["passes"] if step.name == "kelp_rock")

    assert rate("Shelf") is None and rate("Valley") is not None


def test_changing_the_ground_settles_the_habitat_again_and_the_light_does_not():
    settled = values.kelp_layout(_parameters())
    assert settled != values.kelp_layout(_parameters(kelp_ground="Valley"))
    assert settled == values.kelp_layout(_parameters(shelf_sun_height=50.0, shelf_shadow=0.3, shelf_caustics=0.0))


def test_the_sun_stands_where_its_settings_put_it():
    left, right = (shelf.shelf_of(_parameters(light_direction=[x, 0.6, -0.3, -x, -0.6, 0.3])) for x in (-1.0, 1.0))
    for look, side in ((left, -1.0), (right, 1.0)):
        assert side * look.sun[0] > 0.0 and side * look.glare[0] > 0.0       # the light's Source is on that side
        assert -look.glare[2] / abs(look.glare[0]) > -look.sun[2] / abs(look.sun[0])    # its glare nearer the middle
    low, high = (shelf.shelf_of(_parameters(shelf_sun_height=height)) for height in (15.0, 60.0))
    assert high.sun[1] > low.sun[1] > 0.0
    crisp, soft = (shelf.shelf_of(_parameters(shelf_shadow_softness=softness)) for softness in (0.0, 1.0))
    assert soft.sun_width > crisp.sun_width > 0.0
    # Fixed Light Place is the valley's: the ledge has the far sun either way.
    fixed, far = (values._scene(_parameters(light_fixed=fixed))["knobs"] for fixed in (True, False))
    assert fixed["light_place"] == far["light_place"] and fixed["sun_below"] == far["sun_below"]


@pytest.mark.parametrize("way", [(1.0, 0.0), (-0.8, 0.6)])
@pytest.mark.parametrize("around, height", [(-75.0, 22.0), (10.0, 60.0), (140.0, 15.0), (180.0, 22.0)])
def test_every_blade_that_can_shadow_the_ledge_lies_in_the_map(around, height, way):
    """What the map does not cover is lit: a blade left out of it would lose its shadow at the map's border. A blade is
    tried at every slope, down the current and to both sides, and turned as far round its foot as its shadow is."""
    from rendering.gl_programs.extruded_bubble_shelf import (
        BLADE_LONGEST, SHADOW_FAN, SHELF_HIGH, SHELF_LOW, STALK_TALLEST, STAND_PLACE)

    sun = shelf._toward(np.radians(around), np.radians(height))
    place = np.asarray(shelf.shelf_fit(sun, 1.0, 1.0).place, float).reshape(4, 4, order="F")
    x, y, z = sun
    beside = np.array([-z, x]) / np.hypot(x, z)
    checked = 0
    for slope in np.radians(np.linspace(0.0, 90.0, 13)):
        for share in (0.25, 0.5, 0.75, 1.0):
            up = STALK_TALLEST + share * BLADE_LONGEST * np.sin(slope)
            for side in (0.0, 90.0, -90.0):
                turn = np.arctan2(way[1], way[0]) + np.radians(side)
                out = share * BLADE_LONGEST * np.cos(slope) * np.array([np.cos(turn), np.sin(turn)])
                for fan in (-SHADOW_FAN, 0.0, SHADOW_FAN):
                    at = np.array(STAND_PLACE) + out + fan * up * beside
                    lands = at[0] - x / y * up, at[1] - z / y * up
                    if up > 9.0 - SHELF_HEIGHT or not all(low <= v <= high for low, v, high in zip(SHELF_LOW, lands, SHELF_HIGH)):
                        continue
                    seen = (place @ np.array([at[0], SHELF_HEIGHT + up, at[1], 1.0]))[:3]
                    assert np.all(seen > 0.0) and np.all(seen < 1.0), (up, at, seen)
                    checked += 1
    assert checked


@pytest.mark.parametrize("ground, own, other", [("Shelf", "eb_shelf_", "eb_kelp_"), ("Valley", "eb_kelp_", "eb_shelf_")])
def test_each_ground_is_drawn_with_its_own_packs(monkeypatch, ground, own, other):
    """The rock, the stalks, the blades and what settles them; the pass that smooths the outlines is both grounds'."""
    plan = _drawn(monkeypatch, kelp_ground=ground)
    habitat = [step for step in plan["passes"] if step.name.startswith(("kelp_", "shelf_")) and step.name != "kelp_edges"]
    packs = {field for step in habitat for field in _packs(step)}
    assert {step.name for step in habitat} >= {"kelp_ground", "kelp_plants", "kelp_rock", "kelp_stem", "kelp_leaf"}
    assert any(name.startswith(own) for name in packs) and not [name for name in packs if name.startswith(other)]


def _packs(part) -> list[str]:
    """Every pack a pass names, its geometry's among them (``_drawn`` gives a pack's name for its bytes)."""
    found = []
    for value in vars(part).values():
        if isinstance(value, bytes):
            found.append(value.decode())
        elif hasattr(value, "vertices"):
            found += _packs(value)
    return found


def test_kelp_density_grows_the_shelf_s_one_stand():
    counts = [values.kelp_counts(_parameters(kelp_density=density)) for density in (0.0, 0.3, 0.6, 1.0)]
    stems, leaves = ([count[name] for count in counts] for name in ("kelp_stems", "kelp_leaves"))
    assert stems[0] == leaves[0] == 0
    assert stems == sorted(set(stems)) and leaves == sorted(set(leaves))        # each fuller than the last
    assert stems[-1] < values.kelp_counts(_parameters(kelp_ground="Valley", kelp_density=1.0))["kelp_stems"]


def test_near_kelp_is_the_valley_s_alone(monkeypatch):
    assert not values.kelp_blurs(_parameters(kelp_near="Blurs"))
    assert values.kelp_blurs(_parameters(kelp_near="Blurs", kelp_ground="Valley"))
    assert "kelp_near" not in [step.name for step in _drawn(monkeypatch, kelp_near="Blurs")["passes"]]


def test_the_map_and_its_taps_follow_3d_detail():
    def cost(detail):
        parameters = {**_parameters(), "scene3d_detail": detail}
        (side, _), = shelf.map_sizes(parameters).values()
        return side, sum(shelf.shelf_values(parameters)["shelf_map"][2:])

    high, balanced, performance = (cost(detail) for detail in ("High", "Balanced", "Performance"))
    assert high > balanced > performance and all(a > b for a, b in zip(high, performance))


def test_the_studio_shows_each_ground_the_rows_it_reads():
    """Deep Light has no shelf whatever Ground holds: the valley it draws keeps its rows."""
    from ui.studio.extruded_bubble_adapter import build_schema
    from ui.studio.schema import condition_hidden

    schema = build_schema()

    def shown(**scene):
        hidden = condition_hidden(schema, _parameters(light_fixed=True, **scene))
        return {row for row in ("kelp_near", "kelp_slopes", "light_fixed", "light_width", "surface_style", "shelf_stone")
                if not hidden.get(f"extruded_bubble_{row}")}

    valley, sunlit, ledge = {"kelp_near", "kelp_slopes"}, {"light_fixed", "light_width", "surface_style"}, {"shelf_stone"}
    assert shown() == ledge
    assert shown(kelp_ground="Valley") == valley | sunlit
    assert shown(light_type="Deep Light") == valley
    assert shown(kelp=False) == sunlit
