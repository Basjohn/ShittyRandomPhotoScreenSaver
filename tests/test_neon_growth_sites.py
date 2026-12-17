"""Neon Lake's Growth stands where the land already rises: each site settles on its hill's own summit.

The product's two compute entries (``neon_growth_sites``) run here in OpenGL on test-owned land, and the core's own
dispatches are counted: they follow the land and Growth's settings, never the music. Nothing here is a preset's.
"""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from rendering.gl_programs.heightfield import normalize_heightfield
from rendering.gl_programs.neon_growth_sites import SHARED_SUMMIT, SLOPE_GIVES_WAY
from rendering.gl_programs.neon_terrain_reaction import GROWTH_BLOCK, GROWTH_CELL, GROWTH_FIRST, GROWTH_PATCHES
from rendering.native import loader
from tests.test_neon_lake_reaction import _SurfaceProbe

SIZE = 33
HALF_WIDTH, DEPTH, HEIGHT = 1.7, 2.4, 1.5                  # the probe's basin and Terrain Height
_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_GROWN = {"movement": 1.0, "level": 0.0, "forms": (1.0, 1.0, 0.0)}
_T = "shockwave_grid_terrain_"


def _land(height) -> dict:
    v, u = np.meshgrid(np.linspace(0.0, 1.0, SIZE), np.linspace(0.0, 1.0, SIZE), indexing="ij")
    return normalize_heightfield({"version": 1, "size": SIZE, "heights": np.clip(height(u, v), 0.0, 1.0).ravel().tolist()})


def _hill(at_u: float, at_v: float, width: float = 0.11) -> dict:
    """One broad hill on low level land."""
    return _land(lambda u, v: 0.2 + 0.4 * np.exp(-((u - at_u) ** 2 + (v - at_v) ** 2) / (2.0 * width ** 2)))


@pytest.fixture
def probe(qt_app):
    probes = []

    def make(terrain):
        probes.append(_SurfaceProbe(terrain))
        return probes[-1]

    yield make
    for item in probes:
        item.close()


def _standing(patches: np.ndarray) -> np.ndarray:
    """(x, z, height share) in cells of every site the land is given, once each."""
    given = np.unique(patches[patches[..., 2] > 0.0], axis=0)
    return np.stack([given[:, 0] + GROWTH_FIRST[0], given[:, 1] + GROWTH_FIRST[1], (given[:, 3] % 8192.0) / 8191.0], axis=1)


def _lattice(x: int, z: int) -> tuple[float, float]:
    """A cell's site at its own place on the lattice, in cells (the shader's hash)."""
    mask = 0xFFFFFFFF
    n = ((x * 0x9E3779B1) ^ (z * 0x85EBCA77) ^ (11 * 0xC2B2AE3D)) & mask
    n ^= n >> 15
    n = n * 0x2C1B3C6D & mask
    n ^= n >> 12
    n = n * 0x297A2D39 & mask
    n ^= n >> 15
    return x + 0.25 + 0.5 * (n & 1023) / 1023.0, z + 0.25 + 0.5 * (n >> 10 & 1023) / 1023.0


@pytest.mark.parametrize("at", [(0.30, 0.35), (0.52, 0.60), (0.71, 0.48), (0.44, 0.22)])
def test_a_hill_grows_at_its_own_summit_wherever_it_stands(probe, at):
    surface = probe(_hill(*at))
    rest = surface.draw(movement=1.0, level=0.0)[..., 0]
    raised = surface.draw(**_GROWN, drives=(1.0, 0.0))[..., 0]
    assert raised.max() > rest.max() + 0.2                             # it grew
    summit, tip = (np.array(np.unravel_index(np.argmax(land), land.shape)) / (surface.SIZE - 1) for land in (rest, raised))
    off = np.hypot((tip[1] - summit[1]) * 2.0 * HALF_WIDTH, (tip[0] - summit[0]) * DEPTH)
    assert off < 0.08, f"the tip stands {off:.2f} world units off the hill's summit"
    # The control: the lattice's own places miss these summits, so the settling is what lines them up.
    places = GROWTH_CELL[1] * np.array([_lattice(x, z) for x in range(-4, 4) for z in range(-5, 1)])
    summit_world = ((2.0 * summit[1] - 1.0) * HALF_WIDTH, -summit[0] * DEPTH)
    assert np.hypot(places[:, 0] - summit_world[0], places[:, 1] - summit_world[1]).min() > 0.08


@pytest.mark.parametrize("spacing, at", [
    (1.4, (0.10, 0.607)), (1.4, (0.10, 0.836)), (1.4, (0.95, 0.264)),       # a spire stood on these hills' shoulders,
    (1.4, (0.31, 0.50)), (1.15, (0.74, 0.378)), (1.0, (0.42, 0.722))])      # some cut by the grid's edge
def test_a_spire_stands_on_the_summit_or_clear_of_it(probe, spacing, at):
    """Operator, 17 Dec: one hill's spire stood beside its summit. Its climb had run out of reach on the shoulder, and
    being on the same summit by the sharing rule, it also kept the summit's own site down."""
    surface = probe(_hill(*at, 0.07))
    rest = surface.draw(movement=1.0, level=0.0)[..., 0]
    surface.draw(**_GROWN, drives=(1.0, 0.0), place=(spacing, 0.0))
    cell = spacing * GROWTH_CELL[1]
    v, u = np.array(np.unravel_index(np.argmax(rest), rest.shape)) / (surface.SIZE - 1)
    sites = _standing(surface.settler.sites())
    away = np.hypot(sites[:, 0] * cell - (2.0 * u - 1.0) * HALF_WIDTH, sites[:, 1] * cell + v * DEPTH)
    beside = (sites[:, 2] > 0.1) & (away > 0.08) & (away < SHARED_SUMMIT * cell)
    assert not beside.any(), f"a spire {away[beside]} world units beside the hill's summit"
    assert away[sites[:, 2] > 0.5].min() <= 0.08, "the hill carries no spire on its summit"


def test_two_sites_never_share_a_summit(probe):
    surface = probe(_land(lambda u, v: 0.3 + 0.12 * np.sin(13.0 * u + 1.0) * np.cos(11.0 * v)))
    for shape in (0.0, 1.0):
        surface.draw(movement=1.0, level=0.0, forms=(1.0, shape, 0.0), drives=(1.0, 0.0))
        sites = _standing(surface.settler.sites())
        assert len(sites) > 20
        for k, (x, z, share) in enumerate(sites):
            near = np.hypot(sites[:, 0] - x, sites[:, 1] - z) < SHARED_SUMMIT - 1e-4
            near[k] = False
            # A site that stands alone keeps at least 0.55 of the tallest; of two on one summit, one is under half.
            assert not near.any() or min(share, sites[near, 2].max()) <= 0.5 + 1e-3


def test_level_land_keeps_the_lattice(probe):
    level = probe(_land(lambda u, v: np.full_like(u, 0.3)))
    level.draw(**_GROWN, drives=(1.0, 0.0), place=(0.5, 0.0))         # small cells: many wholly on the level land
    sites = _standing(level.settler.sites())
    for x in range(-3, 3):
        for z in range(-5, -1):
            at = _lattice(x, z)
            assert np.hypot(sites[:, 0] - at[0], sites[:, 1] - at[1]).min() < 1e-4, (x, z)


def test_a_long_steep_slope_carries_nothing(probe):
    steep = probe(_land(lambda u, v: 0.05 + 0.9 * v))                  # rises all the way back
    assert 0.9 * HEIGHT / DEPTH > SLOPE_GIVES_WAY[1]
    steep.draw(**_GROWN, drives=(1.0, 0.0))
    sites = _standing(steep.settler.sites())
    x, z = sites[:, 0] * GROWTH_CELL[1], -sites[:, 1] * GROWTH_CELL[1]
    on_the_slope = (np.abs(x) < 0.8 * HALF_WIDTH) & (z > 0.25 * DEPTH) & (z < 0.6 * DEPTH)
    assert not on_the_slope.any()


def _record_ground(*, silent=False, **settings) -> int:
    from core.visualizer_engine import shockwave_grid_native_schema as schema
    from tests.test_neon_lake_renderer import _snapshot

    snapshot = _snapshot(**{_T + "reaction_enabled": True, _T + "reaction_strength": 1.0, _T + "growth": 0.8, **settings})
    state = snapshot.logical.mode_state
    drive = {"events": (), "terrain_bands": tuple(0.0 for _ in state.terrain_bands),
             "terrain_forms": (0.0, 0.0, 0.0)} if silent else {"terrain_forms": (0.8, 0.0, 0.8)}
    snapshot = replace(snapshot, logical=replace(snapshot.logical, mode_state=replace(state, **drive)))
    return schema.decode(schema.encode_drawn(snapshot))["growth_ground"]


def test_a_point_finds_every_site_that_reaches_it_in_its_own_patch(probe):
    """The land reads its patch's list instead of the nine cells round it: whatever reaches a point is in it."""
    surface = probe(_land(lambda u, v: 0.3 + 0.12 * np.sin(13.0 * u + 1.0) * np.cos(11.0 * v)))
    surface.draw(**_GROWN, drives=(1.0, 0.0))
    patches = surface.settler.sites()
    everyone = np.unique(patches[patches[..., 2] > 0.0], axis=0)
    rng = np.random.default_rng(7)
    for x, z in rng.uniform((0.0, 0.0), GROWTH_BLOCK, (400, 2)):
        reaching = everyone[np.hypot(everyone[:, 0] - x, everyone[:, 1] - z) < everyone[:, 2] - 1e-4]
        mine = patches[:, int(z * GROWTH_PATCHES), int(x * GROWTH_PATCHES)]
        assert all((np.abs(mine - site).max(axis=1) == 0.0).any() for site in reaching)


def test_the_record_says_when_the_ground_under_growth_changes():
    usual = _record_ground()
    assert usual and usual == _record_ground()                         # the same ground is the same number
    assert usual == _record_ground(shockwave_grid_glow=0.3, **{_T + "growth": 0.4, _T + "indents": 0.5})
    for change in ({_T + "growth_shape": 0.9}, {_T + "growth_density": 0.8}, {_T + "height": 0.77}):
        assert _record_ground(**change) not in (0, usual), change
    assert _record_ground(silent=True) == usual, "silence is no change of ground"
    for off in ({_T + "growth": 0.0}, {_T + "reaction_enabled": False}, {_T + "reaction_strength": 0.0}):
        assert _record_ground(**off) == 0, off


def test_another_land_is_another_ground():
    from rendering.native import shockwave_grid_values as values

    data = np.zeros((4, 4, 2), np.float32).tobytes()
    painted = np.ones((4, 4, 2), np.float32).tobytes()
    marks = {values._ground_mark({"size": 4, "data": cells, "delta": delta, "grid": grid})
             for cells in (data, painted) for delta in (None, b"\0" * 64) for grid in ((0.0, 0.0, 1.0), (0.1, 0.0, 0.8))}
    assert len(marks) == 8
    assert values._ground_mark({"size": 4, "data": data, "grid": (0.0, 0.0, 1.0)}) == values._ground_mark(
        {"size": 4, "data": bytes(bytearray(data)), "grid": (0.0, 0.0, 1.0)})      # its content, whichever process holds it


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")
def test_the_core_settles_the_sites_once_and_not_again_for_the_music(native_core):
    from rendering.quick import bootstrap
    from tests.test_neon_lake_renderer import _snapshot
    from tools.neon_lake_capture import _draw, open_capture

    size = (320, 200)
    grown = {_T + "reaction_enabled": True, _T + "reaction_strength": 1.0, _T + "growth": 1.0,
             "shockwave_grid_sky_enabled": False}                         # the mirrored sky is another entry
    capture = open_capture(size, 1.0)

    def dispatched(snapshot, hits) -> int:
        before = bootstrap.native_core().composite_live()["compute_dispatches"]
        for hit in hits:
            state = replace(snapshot.logical.mode_state, terrain_forms=(hit, 0.0, hit))
            _draw(capture, replace(snapshot, logical=replace(snapshot.logical, mode_state=state)), *size, size)
        return bootstrap.native_core().composite_live()["compute_dispatches"] - before

    try:
        dispatched(_snapshot(**{**grown, _T + "growth": 0.0}), (0.2,))  # a fresh program runs each entry once
        first = _snapshot(**grown, **{_T + "growth_shape": 0.2})
        assert dispatched(first, (0.2,)) == 2                          # climb, then settle
        assert dispatched(first, (0.4, 0.6, 0.9, 0.3)) == 0            # the music moves nothing in them
        assert dispatched(_snapshot(**grown, **{_T + "growth_shape": 0.9}), (0.5, 0.6)) == 2
    finally:
        capture.close()
