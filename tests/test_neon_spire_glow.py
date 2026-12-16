"""Neon Lake's Spire Glow: the land Growth raises lights in a chosen colour on each hit and lets go.

The light is the terrain reaction owner's own hit (``terrain_forms``' third value) times how far Growth raised the
point, so it needs Growth, follows the kick and draws nothing at 0. Values are test-owned, never preset values.
"""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from core.settings.visualizer_mode_settings import Colour, Slider, require_mode_settings
from rendering.native import loader
from tests.test_neon_terrain_forms import STEP, _Song

_AMOUNT, _COLOUR = "shockwave_grid_terrain_spire_glow", "shockwave_grid_terrain_spire_glow_color"
_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_GREEN = [0, 255, 0, 255]
_LAND = {"shockwave_grid_terrain_reaction_enabled": True, "shockwave_grid_terrain_reaction_strength": 1.0,
         "shockwave_grid_terrain_growth": 1.0, "shockwave_grid_terrain_growth_shape": 1.0,
         "shockwave_grid_sky_enabled": False, "shockwave_grid_sun_enabled": False, "shockwave_grid_glow": 0.5,
         "shockwave_grid_crest_color": [255, 0, 0, 255], "shockwave_grid_line_color": [255, 0, 0, 255],
         "shockwave_grid_vertex_color": [255, 0, 0, 255], "shockwave_grid_vertex_accent_color": [255, 0, 0, 255],
         "shockwave_grid_wire_display": "Vertices", "shockwave_grid_contour_lines": 1.0, _COLOUR: _GREEN}


def test_settings_and_studio_offer_the_glow_and_its_colour_beside_growth():
    from ui.studio.shockwave_grid_adapter import build_schema

    spec = require_mode_settings("shockwave_grid")
    amount, colour = spec.control(_AMOUNT), spec.control(_COLOUR)
    assert isinstance(amount, Slider) and (amount.low, amount.high) == (0.0, 1.0) and isinstance(colour, Colour)
    reaction = [entry.key for entry in spec.controls if entry.bucket == "reaction"]
    at = reaction.index("shockwave_grid_terrain_growth_region")
    assert reaction[at + 1:at + 3] == [_AMOUNT, _COLOUR]
    assert {_AMOUNT, _COLOUR} <= {prop.id for prop in build_schema().properties}


def test_the_hit_rises_over_a_few_frames_lets_go_and_never_stands_at_its_ceiling():
    song = _Song()
    song.play(4.0, 0.8)
    assert song.trace[-1][2] == 0.0                                   # a passage without hits lights nothing
    start = len(song.trace)
    song.play(1.5, 0.8, kicks=[0.1])
    hit = [row[2] for row in song.trace[start:]]
    peak = max(range(len(hit)), key=hit.__getitem__)
    assert hit[peak] > 0.2 and peak - round(0.1 / STEP) >= 3          # it ramps in
    assert hit[-1] < 0.05 * hit[peak]                                 # and lets go before the next bar
    # A dense loud passage keeps falling between its hits, so the next one still reads.
    start = len(song.trace)
    song.play(4.0, 1.0, kicks=[0.25 * k for k in range(16)])
    dense = [row[2] for row in song.trace[start:]][-round(1.0 / STEP):]
    assert max(dense) < 1.0 and min(dense) < 0.75 * max(dense)


@pytest.mark.parametrize("change,forms,shown", [
    ({}, (0.8, 0.0, 0.6), True),
    ({_AMOUNT: 0.0}, (0.8, 0.0, 0.6), False),
    ({"shockwave_grid_terrain_growth": 0.0}, (0.8, 0.0, 0.6), False),
    ({"shockwave_grid_terrain_reaction_enabled": False}, (0.8, 0.0, 0.6), False),
    ({}, (0.8, 0.0, 0.0), False),
])
def test_the_shaders_are_given_an_amount_only_while_there_is_something_to_light(change, forms, shown):
    from tests.test_neon_lake_renderer import _snapshot
    from rendering.quick.visualizer.implementations.shockwave_grid import bind_reaction

    state = _snapshot(**{**_LAND, _AMOUNT: 0.7, **change}).logical.mode_state
    values: dict = {}
    bind_reaction(values, state.parameters, replace(state, terrain_forms=forms),
                  state.parameters["shockwave_grid_terrain"])
    assert (values["uReactionForms"][3] > 0.0) is shown
    assert tuple(values["uReactionDrives"]) == forms


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")
def test_native_pixels_take_the_chosen_colour_on_a_hit_and_only_then(native_core):
    from tests.test_neon_lake_renderer import _snapshot
    from tools.neon_lake_capture import _draw, open_capture

    size = (480, 300)
    capture = open_capture(size, 1.0)

    def green(amount, hit, colour=_GREEN):
        snapshot = _snapshot(**{**_LAND, _AMOUNT: amount, _COLOUR: colour})
        state = replace(snapshot.logical.mode_state, terrain_forms=(0.9, 0.0, hit))
        rgba = _draw(capture, replace(snapshot, logical=replace(snapshot.logical, mode_state=state)), *size, size)
        return np.asarray(rgba)[..., 1].astype(int)

    try:
        rest, soft, full = green(1.0, 0.0), green(1.0, 0.45), green(1.0, 0.9)
        off, other = green(0.0, 0.9), green(0.0, 0.9, [0, 0, 255, 255])
    finally:
        capture.close()
    assert np.percentile(full - rest, 99) > 40                        # raised land lights in the colour
    assert rest.mean() < soft.mean() < full.mean()                    # more the harder the hit
    assert np.abs(off - rest).max() <= 2 and np.abs(off - other).max() <= 2   # at 0 neither hit nor colour shows
