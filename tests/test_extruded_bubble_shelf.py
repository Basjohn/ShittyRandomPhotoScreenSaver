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


@pytest.mark.parametrize("sun", [(-0.74, 0.36, -0.57), (0.2, 0.9, 0.1), (0.6, 0.3, 0.7)])
def test_the_ledge_lies_whole_under_the_map(sun):
    """What the map does not cover is lit, so no shadow may end at its border on the ledge the stand can reach."""
    from rendering.gl_programs.extruded_bubble_shelf import SHELF_HEIGHT, STAND_PLACE

    look = shelf.ShelfLook(sun=sun)
    fit = shelf.shelf_fit(look, 1.0, 1.0)
    place = np.asarray(fit.place, float).reshape(4, 4).T
    x, y, z = shelf._unit(sun)
    for height in np.linspace(0.0, 9.0, 10):                 # where each height of the stand's middle casts
        on = np.array([STAND_PLACE[0] - x / y * height, SHELF_HEIGHT, STAND_PLACE[1] - z / y * height, 1.0])
        if not (-12.0 <= on[0] <= 16.0 and -14.0 <= on[2] <= 14.0):
            continue
        seen = place @ on
        assert np.all(seen[:2] > 0.0) and np.all(seen[:2] < 1.0), (height, seen)
