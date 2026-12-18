"""Neon Lake's mirrored sky is drawn into a map for every direction, and again only when it changes; and the look ahead
behind a near hill's crest line keeps to its column of the screen. Nothing here is a preset's.
"""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from rendering.gl_programs.neon_celestial import NEON_SKY_MAP_GLSL, NEON_SKY_MAP_SIZE
from rendering.gl_programs.neon_lake_basin_program import COLUMN_AWAY_GLSL
from rendering.native import loader
from tests.test_scene3d_glsl_mirrors import probe  # noqa: F401  (module-scoped GL probe)

_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_S = "shockwave_grid_"
_SKY = {_S + "sky_enabled": True, _S + "sky_strength": 1.0, _S + "nebula_enabled": True, _S + "nebula_intensity": 1.0,
        _S + "nebula_drift": 0.0, _S + "volumetric_clouds": False, _S + "cloud_drift": 0.0, _S + "sun_orbit_enabled": False}


def _record_sky(at: float = 0.0, **settings) -> int:
    from core.visualizer_engine import shockwave_grid_native_schema as schema

    return schema.decode(schema.encode_drawn(_snapshot(at, **settings)))["sky_map"]


def _snapshot(at: float = 0.0, **settings):
    from tests.test_neon_lake_renderer import _snapshot as preview

    snapshot = preview(**{**_SKY, **settings})
    # In silence the clouds' and the nebula's drift clock is the animation clock.
    return replace(snapshot, logical=replace(snapshot.logical, mode_state=replace(snapshot.logical.mode_state,
                                                                                   animation_time=at,
                                                                                   sky_drift_time=at)))


# The core's own test comes first: the GL probe's module-long context must not outlive a core opened after it.
@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")
def test_the_core_draws_the_map_once_and_again_only_for_another_sky(native_core):
    from rendering.quick import bootstrap
    from tools.neon_lake_capture import _draw, open_capture

    size = (320, 200)
    capture = open_capture(size, 1.0)
    growth = {_S + "terrain_reaction_enabled": False}

    def dispatched(*snapshots) -> int:
        before = bootstrap.native_core().composite_live()["compute_dispatches"]
        for snapshot in snapshots:
            _draw(capture, snapshot, *size, size)
        return bootstrap.native_core().composite_live()["compute_dispatches"] - before

    try:
        dispatched(_snapshot(**growth))
        assert dispatched(*(_snapshot(at, **growth) for at in (1.0, 2.0, 60.0))) == 0
        assert dispatched(*(_snapshot(at, **growth, **{_S + "nebula_position": 0.37}) for at in (1.0, 2.0))) == 1
        assert dispatched(*(_snapshot(at, **growth, **{_S + "nebula_drift": 1.0}) for at in (10.0, 20.0, 30.0))) == 3
    finally:
        capture.close()


def _directions(count: int) -> np.ndarray:
    rays = np.random.default_rng(3).normal(size=(count, 3))
    return rays / np.linalg.norm(rays, axis=1, keepdims=True)


def test_a_direction_is_read_where_it_was_drawn(probe):  # noqa: F811
    """Every direction's place in the map is the texel whose own direction is nearest, the sky under the horizon too."""
    rays = _directions(2048)
    back = probe.run("vec2 uv = basinSkyMapUv(arg(0).xyz); ivec2 at = ivec2(uv * float(NEON_SKY_MAP_SIZE));"
                     " FragColor = vec4(basinSkyMapRay(at), 1.0);", [[tuple(r)] for r in rays], NEON_SKY_MAP_GLSL)[:, :3]
    assert (np.sum(back * rays, axis=1)).min() > np.cos(4.0 / NEON_SKY_MAP_SIZE)


def test_the_maps_edge_folds_onto_itself(probe):  # noqa: F811
    """An edge texel and the one it folds onto see the same direction, so filtering leaves no seam in the glass."""
    last = NEON_SKY_MAP_SIZE - 1
    spots = [(i, 0, last - i, 0) for i in range(0, last, 7)] + [(0, i, 0, last - i) for i in range(0, last, 7)]
    gap = probe.run("ivec4 at = ivec4(arg(0) + 0.5); FragColor = vec4(distance(basinSkyMapRay(at.xy),"
                    " basinSkyMapRay(at.zw)));", [[s] for s in spots], NEON_SKY_MAP_GLSL)[:, 0]
    assert gap.max() < 1e-3


def test_the_look_ahead_keeps_the_points_column_of_the_screen(probe):  # noqa: F811
    """Wherever a point lies in the picture, the land behind it on the screen is the land looked at."""
    cases, wanted = [], []
    for turn, pitch, side in ((0.0, 0.1, 0.0), (0.7, 0.35, 0.9), (2.4, 0.6, -0.8), (-1.3, 0.05, 1.4)):
        ahead = np.array((np.sin(turn) * np.cos(pitch), -np.sin(pitch), -np.cos(turn) * np.cos(pitch)))
        right = np.array((np.cos(turn), 0.0, np.sin(turn)))
        up = np.cross(right, ahead)
        # A point on level ground under the eye at this column, and another further along the same column.
        ground = [ray * (-1.0 / ray[1]) for ray in (ahead + side * right + rise * up for rise in (-0.4, -0.35))
                  if ray[1] < 0.0]
        if len(ground) < 2:
            ground = [ray * (-1.0 / ray[1]) for ray in (ahead + side * right + rise * up for rise in (-1.2, -1.1))]
        step = (ground[1] - ground[0])[[0, 2]]
        cases.append([tuple(right), tuple(-ahead), (side, 0.0, 0.0)])
        wanted.append(step / np.linalg.norm(step))
    got = probe.run("FragColor = vec4(basinColumnAway(arg(0).xyz, arg(1).xyz, arg(2).x), 0.0, 0.0);", cases,
                    COLUMN_AWAY_GLSL)[:, :2]
    assert np.allclose(got, wanted, atol=1e-4)


def test_the_record_says_when_the_mirrored_sky_changes():
    usual = _record_sky()
    assert usual and usual == _record_sky(at=500.0)                    # a still sky is one sky
    assert usual == _record_sky(**{_S + "star_size": 0.9, _S + "glow": 0.3})        # stars and bloom are not in it
    for change in ({_S + "nebula_position": 0.37}, {_S + "nebula_color_a": [10, 200, 30, 255]},
                   {_S + "sky_color": [90, 10, 20, 255]}, {_S + "volumetric_clouds": True}):
        assert _record_sky(**change) not in (0, usual), change
    assert _record_sky(**{_S + "sky_enabled": False}) == 0
    without = {_S + "nebula_enabled": False}
    assert _record_sky(**without) == _record_sky(**without, **{_S + "nebula_position": 0.37})


def test_a_drifting_sky_changes_in_small_steps():
    drifting = {_S + "nebula_drift": 1.0}
    seen = [_record_sky(at=t / 30.0, **drifting) for t in range(120)]
    assert 4 < len(set(seen)) < 120                                    # it moves, and not on every frame
