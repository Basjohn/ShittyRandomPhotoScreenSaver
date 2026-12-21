"""Extruded Bubble's sunlit shelf (N4.h, Canopy Cut): absent until it is asked for, and its shadow map stands still."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from core.settings.default_contract import require_canonical_default
from rendering.native import extruded_bubble_program as program
from rendering.native import extruded_bubble_shelf as shelf

_SETTINGS = {key: value for key, value in require_canonical_default("widgets.spotify_visualizer").items()
             if key.startswith("extruded_bubble_")}


def _drawn(monkeypatch, look, *, kelp=True) -> dict:
    """The program of a scene with this look, its packs only named."""
    monkeypatch.setattr(shelf, "LOOK", look)
    monkeypatch.setattr("rendering.native.extruded_bubble_shaders.pack", lambda name: name.encode())
    parameters = {**_SETTINGS, "extruded_bubble_kelp": kelp, "scene3d_detail": "High"}
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters)))
    return program.program(program.variant_of(snapshot))


def _shelf_parts(plan: dict) -> list[str]:
    """Everything of the shelf's a program declares: passes, targets, and samplers of any pass."""
    named = [step.name for step in plan["passes"]] + [target.name for target in plan["targets"]]
    named += [sampler.name for step in plan["passes"] for sampler in getattr(step, "samplers", ())]
    return [name for name in named if "shelf" in name.lower()]


@pytest.mark.parametrize("look, kelp", [(None, True), (None, False), (shelf.ShelfLook(), False)])
def test_a_scene_that_asks_for_no_shelf_has_nothing_of_it(monkeypatch, look, kelp):
    assert _shelf_parts(_drawn(monkeypatch, look, kelp=kelp)) == []


def test_a_shelf_without_its_shadow_has_no_map(monkeypatch):
    assert _shelf_parts(_drawn(monkeypatch, shelf.ShelfLook(shadow="none"))) == []


def test_the_fronds_are_cast_before_the_rock_reads_them(monkeypatch):
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_MAP

    plan = _drawn(monkeypatch, shelf.ShelfLook())
    held = next(target for target in plan["targets"] if target.name == SHELF_MAP)
    assert held.depth and not held.colour
    order = [step.name for step in plan["passes"]]
    casts = [i for i, step in enumerate(plan["passes"]) if getattr(step, "target", None) == SHELF_MAP]
    readers = [step for step in plan["passes"] if any(s.texture.startswith(f"{SHELF_MAP}.") for s in getattr(step, "samplers", ()))]
    assert casts and readers
    assert max(casts) < min(order.index(step.name) for step in readers)


@pytest.mark.parametrize("sun", [(-0.87, 0.36, -0.30), (0.2, 0.9, 0.1), (0.6, 0.3, 0.7)])
def test_every_blade_that_can_shadow_the_ledge_lies_in_the_map(sun):
    """What the map does not cover is lit: a blade left out of it would lose its shadow at the map's border."""
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_HEIGHT, SHELF_HIGH, SHELF_LOW, STAND_PLACE

    place = np.asarray(shelf.shelf_fit(shelf.ShelfLook(sun=sun), 1.0, 1.0).place, float).reshape(4, 4, order="F")
    x, y, z = shelf._unit(sun)
    checked = 0
    for up in np.linspace(0.0, 9.0 - SHELF_HEIGHT, 14):      # from the ledge to the surface, a blade's reach to each side
        for aside in ((0.0, 0.0), (6.0, 0.0), (-6.0, 0.0), (0.0, 6.0), (0.0, -6.0)):
            point = np.array([STAND_PLACE[0] + aside[0], SHELF_HEIGHT + up, STAND_PLACE[1] + aside[1], 1.0])
            lands = point[0] - x / y * up, point[2] - z / y * up
            if not all(low <= at <= high for low, at, high in zip(SHELF_LOW, lands, SHELF_HIGH)):
                continue
            seen = (place @ point)[:3]
            assert np.all(seen > 0.0) and np.all(seen < 1.0), (up, aside, seen)
            checked += 1
    assert checked
