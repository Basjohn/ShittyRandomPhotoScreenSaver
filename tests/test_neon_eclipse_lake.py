"""Neon Lake under an eclipsed Moon: its rays on the land and the lake, the water that answers the music, Cloud Threads.

Drawn by the built native core, hidden, from a scene of this file's own (level land round one wide lake, the Moon over its
far shore). What is judged is what a viewer would notice: where the light lies, that bright water keeps the Moon's colour,
that the lake shows none of the desktop, and that sea, voice and hit are each seen in it. Never a preset's values.
"""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from rendering.native import loader
from widgets.spotify_visualizer.render_state import WaterSwell

_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_S = "shockwave_grid_"
SIZE = (640, 360)
#: A full sea, a voice and two hits' rings, one of them running through the Moon's path.
REST = WaterSwell(0.0, 0.0, (), True, 20.0)
RING = ((-0.25, -0.95, 0.35, 1.0, 0.8),)
_SCENE = {"sky_enabled": True, "sky_strength": 1.0, "sky_color": [0, 8, 5, 255], "horizon_color": [0, 60, 34, 120],
          "nebula_enabled": False, "volumetric_clouds": False, "sun_enabled": True, "sun_mode": "Moon", "moon_style": "Eclipse",
          "moon_phase": 0.9, "moon_tilt": 20.0, "sun_orbit_enabled": False, "sun_x": -0.6, "sun_y": 1.3, "sun_z": -2.4, "sun_size": 0.36,
          "moon_color": [190, 255, 220, 255], "sun_rays_enabled": True, "sun_rays_strength": 0.8, "sun_rays_length": 1.0,
          "sun_rays_color": [120, 255, 180, 255], "sun_rays_beams": 1.0, "glow": 0.3, "wire_display": "Vertices", "terrain_reaction_enabled": False,
          "contour_lines": 0.0, "rain": 0.0, "water_color": [0, 14, 9, 255], "water_shine": 1.0, "water_detail": 0.3, "water_glint": 0.8,
          "water_lines": 0.0, "water_reaction": 0.0, "water_reflection": 0.6, "water_swell": 0.9, "floor": 1.0, "terrain_fill_color": [0, 8, 5, 255],
          "crest_color": [40, 220, 120, 255], "line_color": [20, 160, 90, 255], "turn": 0.0, "tilt": 0.2, "scene_scale": 2.75,
          "scene_pan_x": 0.0, "scene_pan_y": 0.0, "camera_position": [0.0, 0.0, 0.0]}

pytestmark = [pytest.mark.qt, pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")]


def _land() -> dict:
    """Level land with one wide lake from before the eye to a low far shore, a hill at each side of it."""
    from rendering.gl_programs.heightfield import normalize_heightfield

    n = 65
    v, u = np.meshgrid(np.linspace(0.0, 1.0, n), np.linspace(0.0, 1.0, n), indexing="ij")
    land = 0.10 + 0.30 * np.exp(-((u - 0.92) ** 2 + (v - 0.6) ** 2) / 0.02) + 0.30 * np.exp(-((u - 0.08) ** 2 + (v - 0.6) ** 2) / 0.02)
    land[(np.abs(u - 0.5) < 0.36) & (v < 0.72)] = 0.0
    return normalize_heightfield({"version": 1, "size": n, "heights": land.ravel().tolist()})


def _snapshot(swell=REST, **settings):
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from tools.onboarding_preview_foundry import _build_spectrum_preview_snapshot

    chosen = {**frozen_visualizer_settings("shockwave_grid"), _S + "terrain": _land(), **{_S + k: v for k, v in {**_SCENE, **settings}.items()}}
    snapshot = _build_spectrum_preview_snapshot(width=SIZE[0], height=SIZE[1], mode="shockwave_grid", settings=chosen)
    return replace(snapshot, logical=replace(snapshot.logical, mode_state=replace(snapshot.logical.mode_state, water_swell=swell)))


@pytest.fixture(scope="module")
def drawn(native_core):
    """``drawn(swell, background, **settings)``: the picture's RGB as numbers, each kind drawn once."""
    from tools import _native_snapshot_capture as native

    captures, kept = {}, {}

    def draw(swell=REST, background=(12, 14, 18), **settings):
        key = (swell, background, repr(sorted(settings.items())))
        if key not in kept:
            if background not in captures:
                captures[background] = native.open_capture(*SIZE, background=background)
            rgba = native.draw(captures[background], _snapshot(swell, **settings), SIZE, mode="shockwave_grid", item_rect=(0.0, 0.0, *map(float, SIZE)))
            kept[key] = np.asarray(rgba)[4:-4, 4:-4, :3].astype(int)
        return kept[key]

    yield draw
    for capture in captures.values():
        capture.close()


def _water(picture):
    """The lower middle of the picture: nothing but the lake."""
    h, w = picture.shape[:2]
    return picture[round(0.62 * h):round(0.97 * h), round(0.2 * w):round(0.8 * w)]


def _light(picture) -> float:
    return float((picture @ np.array([0.2126, 0.7152, 0.0722])).mean())


def test_the_lake_shows_none_of_the_desktop(drawn):
    dark, bright = (_water(drawn(WaterSwell(0.8, 0.6, RING, True, 20.0), background=b)) for b in ((12, 14, 18), (235, 120, 60)))
    assert np.abs(dark - bright).max() <= 1


def test_sea_voice_and_hit_are_each_seen_in_the_lake_and_none_darkens_it(drawn):
    rest = _water(drawn())
    seen = {}
    for name, swell in (("sea", WaterSwell(0.9, 0.0, (), True, 20.0)), ("voice", WaterSwell(0.0, 0.9, (), True, 20.0)),
                        ("hit", WaterSwell(0.0, 0.0, RING, True, 20.0))):
        picture = _water(drawn(swell))
        seen[name] = float((np.abs(picture - rest).max(axis=2) > 12).mean())
        assert _light(picture) > _light(rest) - 0.5, name
    assert seen["sea"] > 0.15 and seen["voice"] > 0.03 and seen["hit"] > 0.02, seen


def test_a_voice_is_seen_inside_a_held_loud_passage(drawn):
    down, up = (_water(drawn(WaterSwell(0.92, voice, (), True, 20.0))) for voice in (0.35, 0.95))
    assert float((np.abs(up - down).max(axis=2) > 16).mean()) > 0.06
    assert _light(up) > 1.08 * _light(down)


def test_the_brightest_water_keeps_the_moons_colour(drawn):
    """Path, lit waves and rays together are more light than fits: it is the Moon's pale green there, never flat grey."""
    loud = _water(drawn(WaterSwell(1.0, 1.0, RING, True, 20.0), sun_rays_strength=1.0, water_glint=1.0))
    bright = loud[loud.max(axis=2) > 120]
    assert len(bright) > 50
    assert (bright[:, 1] - bright[:, 0] > 8).all() and (bright[:, 1] >= bright[:, 2]).all()


def test_the_rays_lie_on_the_ground_and_go_on_over_the_lake(drawn):
    swell = WaterSwell(0.3, 0.3, (), True, 20.0)
    lit = drawn(swell).astype(float) - drawn(swell, sun_rays_strength=0.0)
    h, w = lit.shape[:2]
    assert lit.min() > -30                                             # the rays only ever add (but for the crest lines' pen)
    over_water = _water(lit)[..., 1]
    assert np.percentile(over_water, 90) > 4.0
    # They come from the Moon: nearer its foot there is more of them than at the far lower corner.
    assert lit[round(0.55 * h):round(0.7 * h), round(0.2 * w):round(0.6 * w), 1].mean() > 2.0 * lit[round(0.85 * h):, round(0.8 * w):, 1].mean()


def test_only_an_eclipses_ground_takes_the_rays_itself():
    from rendering.native.shockwave_grid_values import eclipsed

    def record(**settings):
        from core.visualizer_engine import shockwave_grid_native_schema as schema

        return schema.decode(schema.encode_drawn(_snapshot(**settings)))

    eclipse, disc = record(), record(moon_style="Disc")
    assert eclipsed(_snapshot().logical.mode_state.parameters) and not eclipsed(_snapshot(moon_style="Disc").logical.mode_state.parameters)
    for name in eclipse:
        if name.endswith(("uRayLight", "uRayFan", "uRayColour", "uRidgeLight")):
            assert np.any(np.asarray(eclipse[name]) != 0.0), name
            if not name.endswith("uRidgeLight"):
                assert not np.any(np.asarray(disc[name])), name


def test_cloud_threads_draw_the_clouds_out_and_do_nothing_without_clouds(drawn):
    clouds = {"volumetric_clouds": True, "cloud_opacity": 0.9, "cloud_coverage": 0.6, "cloud_color": [150, 255, 200, 255], "cloud_drift": 0.0}
    sky = lambda picture: picture[:round(0.4 * len(picture)), round(0.4 * picture.shape[1]):, 1].astype(float)  # noqa: E731
    billows, threads = sky(drawn(**clouds)), sky(drawn(**clouds, cloud_threads=1.0))
    bare = sky(drawn())
    assert np.abs(threads - bare).max() > 12 and np.abs(threads - billows).max() > 12
    # Long and level: along a row it changes far less than from row to row.
    added = threads - bare
    assert np.abs(np.diff(added, axis=1)).mean() < 0.5 * np.abs(np.diff(added, axis=0)).mean()
    assert np.array_equal(drawn(cloud_threads=1.0), drawn())
