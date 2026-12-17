"""Neon Lake's shoreline is one smooth curve near the painted one, and the water and the land meet on it.

The product's compute entries (``neon_shore``) run here in OpenGL on test-owned land; the core's own dispatches are
counted. Nothing here is a preset's.
"""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from rendering.gl_programs.heightfield import normalize_heightfield
from rendering.gl_programs.neon_shore import HOLD
from rendering.native import loader
from tests.test_neon_lake_reaction import _SurfaceProbe

SIZE = 65
_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_T = "shockwave_grid_terrain_"


def _land(height) -> dict:
    v, u = np.meshgrid(np.linspace(0.0, 1.0, SIZE), np.linspace(0.0, 1.0, SIZE), indexing="ij")
    return normalize_heightfield({"version": 1, "size": SIZE, "heights": np.clip(height(u, v), 0.0, 1.0).ravel().tolist()})


def _ellipse(u, v):
    """A lake with a steep bank: its painted edge is a staircase."""
    return np.where(((u - 0.5) / 0.36) ** 2 + ((v - 0.5) / 0.22) ** 2 < 1.0, 0.0, 0.3)


# The core's own test comes first: a GL probe's context must not outlive a core opened after it.
@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")
def test_the_core_traces_the_shoreline_once_a_land_and_never_for_the_music(native_core):
    from rendering.gl_programs.heightfield import heightfield_surface_bytes
    from rendering.quick import bootstrap
    from tests.test_neon_lake_renderer import _snapshot
    from tools.neon_lake_capture import _draw, open_capture

    size = (320, 200)
    still = {"shockwave_grid_sky_enabled": False, _T + "growth": 0.0}
    capture = open_capture(size, 1.0)

    def land(heights) -> dict:
        record = _land(heights)
        return {"shockwave_grid_terrain": {"size": SIZE, "data": heightfield_surface_bytes(record), "maximum": 0.5}}

    def dispatched(snapshot, hits) -> int:
        before = bootstrap.native_core().composite_live()["compute_dispatches"]
        for hit in hits:
            state = replace(snapshot.logical.mode_state, terrain_forms=(hit, 0.0, hit), animation_time=10.0 * hit)
            _draw(capture, replace(snapshot, logical=replace(snapshot.logical, mode_state=state)), *size, size)
        return bootstrap.native_core().composite_live()["compute_dispatches"] - before

    try:
        dispatched(_snapshot(**still, **land(_ellipse)), (0.2,))        # a fresh program runs each entry once
        assert dispatched(_snapshot(**still, **land(_ellipse)), (0.4, 0.6, 0.9)) == 0
        other = _snapshot(**still, **land(lambda u, v: np.where(u < 0.5, 0.0, 0.3)))
        assert dispatched(other, (0.5,)) >= 3       # the shoreline's three steps (Growth's follow the land too)
        assert dispatched(other, (0.6, 0.9)) == 0   # once a land
    finally:
        capture.close()


@pytest.fixture
def probe(qt_app):
    probes = []

    def make(height):
        while probes:                           # one GL context at a time
            probes.pop().close()
        probes.append(_SurfaceProbe(_land(height)))
        return probes[-1]

    yield make
    for item in probes:
        item.close()


def _shore(surface) -> np.ndarray:
    surface.draw()
    return surface.tracer.shore()


def _crossings(shore: np.ndarray) -> np.ndarray:
    """Where the shoreline crosses each row, in cells, and its row (cells), the first crossing from the left."""
    places = np.linspace(0.5, shore.shape[1] - 0.5, shore.shape[1]) / shore.shape[1] * (SIZE - 1)
    out = []
    for y, row in enumerate(shore):
        at = np.nonzero((row[:-1] <= 0.0) & (row[1:] > 0.0))[0]
        if len(at):
            k = at[0]
            out.append((places[k] + (places[k + 1] - places[k]) * row[k] / (row[k] - row[k + 1]), places[y]))
    return np.asarray(out)


def test_a_stairs_shoreline_runs_straight(probe):
    """A coast painted as a staircase (a slope of one cell in five) becomes a line: the steps are gone, not rounded."""
    edge = _crossings(_shore(probe(lambda u, v: np.where(u * 64.0 < np.floor(20.0 + v * 64.0 / 5.0), 0.3, 0.0))))
    edge = edge[(edge[:, 1] > 12.0) & (edge[:, 1] < 52.0)]
    line = np.polyfit(edge[:, 1], edge[:, 0], 1)
    assert abs(line[0] - 0.2) < 0.01
    assert np.abs(edge[:, 0] - np.polyval(line, edge[:, 1])).max() < 0.15      # the staircase itself leaves 0.4


def test_the_distance_is_in_cells_and_signed(probe):
    shore = _shore(probe(lambda u, v: np.where(u < 0.5, 0.3, 0.0)))
    places = np.linspace(0.5, 511.5, 512) / 512.0 * 64.0
    row = shore[256]
    edge = np.interp(0.0, row, places)
    near = np.abs(places - edge) < 3.0
    assert np.abs(row[near] - (places[near] - edge)).max() < 0.15
    assert np.all(np.diff(row[places < 50.0]) > -1e-3), "it never turns back on the way out"
    assert row[places > edge + 12.0].min() > 8.0, "far out it runs on as the distance to the bank"


def test_small_islands_and_narrow_water_stay(probe):
    """A dot of land and a two-cell inlet are below what the smoothing would keep: they are held to the painted land."""
    def land(u, v):
        x, z = u * 64.0, v * 64.0
        island = np.hypot(x - 40.0, z - 32.0) < 1.5
        inlet = (x < 16.0) & (np.abs(z - 32.0) > 1.5)
        return np.where(island | inlet, 0.4, 0.0)

    shore = _shore(probe(land))
    at = lambda x, z: shore[int(z * 8.0), int(x * 8.0)]
    assert at(40.0, 32.0) < -HOLD, "the island is land"
    assert at(36.0, 32.0) > 1.0, "in open water"
    assert at(10.0, 32.0) > 0.0 and at(10.0, 28.0) < 0.0, "the inlet is water between its banks"


def test_water_and_land_meet_on_the_smooth_shoreline(probe):
    """No height steps along the shore at rest or under a wave, whatever the painted cells do; the wave is whole again
    a cell out, and stands still on the shoreline itself."""
    surface = probe(_ellipse)
    waves = [(0.4, 0.0, -1.2, 2.0)]
    rest, moving = surface.draw(movement=0.0), surface.draw(waves, movement=0.0)
    shore = surface.tracer.shore()
    # The image at the probe's own places, between its texels as the sampler reads it.
    at = np.clip(np.linspace(0.0, 1.0, _SurfaceProbe.SIZE) * 512.0 - 0.5, 0.0, 511.0)
    low, part = np.minimum(at.astype(int), 510), at - np.minimum(at.astype(int), 510)
    rows = shore[low] * (1.0 - part)[:, None] + shore[low + 1] * part[:, None]
    distance = rows[:, low] * (1.0 - part) + rows[:, low + 1] * part
    moved = np.abs(moving[..., 0] - rest[..., 0])
    assert np.abs(rest[..., 0][distance > 0.1]).max() < 1e-6, "still water is level up to its edge"
    assert np.abs(moving[..., 0][np.abs(distance) < 0.05]).max(initial=0.0) < 2e-3, "the shoreline never moves"
    assert moved[distance < -0.1].max() == 0.0, "nor does the bank"
    assert moved[distance > 1.2].max() > 0.01


def test_shallow_land_under_the_water_is_water(probe):
    """Land painted lower than the visible shoreline is covered: the distance runs on over it to the real bank, and the
    shallows' own square edge, ten cells out, is not a shore."""
    places = np.linspace(0.5, 511.5, 512) / 512.0 * 64.0
    bank = _shore(probe(lambda u, v: np.where(u < 0.4, 0.3, 0.0)))[256]
    row = _shore(probe(lambda u, v: np.where(u < 0.4, 0.3, np.where(u < 0.55, 0.008, 0.0))))[256]
    edge = np.interp(0.0, row, places)
    assert abs(edge - np.interp(0.0, bank, places)) < 1.0
    assert row[(places > edge + 1.0) & (places < 0.6 * 64.0)].min() > 0.5
