"""Shadow maps in the native core (N4.h, Docs/Tasks/Design/N4_h_Shadows.md; ABI 83): what a program may declare, the
light's view, and the built core's own answers. The pictures (compare direction, clears, bias, contact and stillness) are
``native/core/python/shadow_map_check.py``'s, on a GPU."""
from __future__ import annotations

import numpy as np
import pytest

from rendering.native.light_fit import box_corners, fit_light, floor_basis, light_basis, light_block
from rendering.native.mode import ModePass, ModeTarget, PassSampler, TargetAttachment

SUN = (0.4, -1.0, -0.3)
LOW, HIGH = np.array((-3.0, 0.0, -1.0)), np.array((3.0, 1.5, 1.0))


def _place(fit, points):
    points = np.atleast_2d(points)
    return (np.c_[points, np.ones(len(points))] @ np.array(fit.place).reshape(4, 4, order="F").T)[:, :3]


# ------------------------------------------------------------------------------------------------------- declarations

def test_a_depth_alone_is_declared_whole_or_not_at_all():
    alone = ModeTarget("map", (), size=(1024, 512), depth=True, allocation="exact")
    assert alone.declaration() == {"name": "map", "size": [1024, 512], "colour": [], "depth": True,
                                   "allocation": "exact"}
    for wrong in ({"depth": False}, {"size": None}, {"samples": 4}, {"mips": True}, {"previous_frame": True},
                  {"allocation": "bucket"}, {"scale": (2, 3)}):
        with pytest.raises(ValueError):
            ModeTarget("map", (), **{"size": (1024, 512), "depth": True, "allocation": "exact", **wrong})


def test_a_comparing_sampler_reads_a_depth_and_an_ordinary_one_says_nothing_new():
    shadow = PassSampler("u_map", "map.depth", "linear", compare="less_equal")
    plain = PassSampler("u_plain", "map.depth", "nearest")
    assert shadow.declaration()["compare"] == "less_equal" and "compare" not in plain.declaration()
    for texture, compare in (("map.colour", "less"), ("map.depth", "equal")):
        with pytest.raises(ValueError):
            PassSampler("u_map", texture, compare=compare)
    ModePass("read", b"", samplers=(shadow, plain))         # the blocker's distance beside the comparison
    with pytest.raises(ValueError):
        ModePass("read", b"", samplers=(shadow, PassSampler("u_other", "map.depth", "nearest", compare="less_equal")))


def test_a_bias_is_for_a_pass_that_writes_its_depth():
    cast = ModePass("cast", b"", target="map", depth_test="less", depth_write=True, depth_bias=(2, 1.5))
    assert cast.declaration()["depth"] == {"test": "less", "write": True, "bias": [2, 1.5]}
    assert "bias" not in ModePass("cast", b"", target="map", depth_test="less", depth_write=True).declaration()["depth"]
    for wrong in ({"depth_write": False}, {"depth_test": None}, {"depth_bias": (0, 65.0)}):
        with pytest.raises(ValueError):
            ModePass("cast", b"", target="map", **{"depth_test": "less", "depth_write": True, "depth_bias": (1, 1.0),
                                                   **wrong})


# ------------------------------------------------------------------------------------------------------ the light's view

@pytest.mark.parametrize("sun", [SUN, (0.8, -0.22, 0.6), (0.0, -1.0, 0.0)])
def test_a_map_laid_on_the_floor_puts_a_caster_where_its_shadow_lands_and_keeps_its_texels_square_there(sun):
    corners = box_corners(LOW, HIGH)
    fit = fit_light(sun, corners, (1024, 512), on_floor=True)
    way = np.asarray(sun) / np.linalg.norm(sun)
    landed = corners - corners[:, 1:2] / way[1] * way               # along the light, down to y 0
    np.testing.assert_allclose(_place(fit, corners)[:, :2], _place(fit, landed)[:, :2], atol=1e-9)
    assert ((_place(fit, corners) >= 0.0) & (_place(fit, corners) <= 1.0)).all()
    step = _place(fit, [(0, 0, 0), (1, 0, 0), (0, 0, 1)])[:, :2] * fit.size
    np.testing.assert_allclose(step[1:] - step[0], np.eye(2) / fit.texel, atol=1e-6)     # as many texels each way
    np.testing.assert_allclose(floor_basis(sun)[2], way)            # what still tells how square a sheet is to the light


def test_a_light_that_never_comes_down_has_no_floor_to_shadow():
    with pytest.raises(ValueError):
        fit_light((1.0, 0.0, 0.0), box_corners(LOW, HIGH), (1024, 512), on_floor=True)


@pytest.mark.parametrize("sun", [SUN, (0.0, -1.0, 0.0), (1.0, -0.2, 0.0), (0.0, 0.0, -1.0)])
def test_everything_that_casts_is_inside_the_map_and_square_to_the_light(sun):
    corners = box_corners(LOW, HIGH)
    fit = fit_light(sun, corners, (1024, 512))
    placed = _place(fit, corners)
    assert (placed > 0.0).all() and (placed < 1.0).all()
    along = np.asarray(sun, float) / np.linalg.norm(sun)
    # A step along the light moves nothing across the map, and the depth by its share of the reach.
    moved = _place(fit, corners + 0.25 * along) - placed
    assert np.allclose(moved, (0.0, 0.0, 0.25 / fit.reach), atol=1e-9)
    # A texel is one size both ways.
    across, down, _forward = light_basis(sun)
    assert np.allclose(_place(fit, corners + across * fit.texel) - placed, (1 / 1024, 0.0, 0.0), atol=1e-9)
    assert np.allclose(_place(fit, corners + down * fit.texel) - placed, (0.0, 1 / 512, 0.0), atol=1e-9)


@pytest.mark.parametrize("block", [1, 32])
def test_the_view_holds_still_as_the_bounds_breathe(block):
    size = np.array((1024, 512))
    texels, phases = set(), []
    for step in range(12):
        grown = box_corners(LOW * (1.0 + 0.003 * step), HIGH * (1.0 + 0.0017 * step))
        fit = fit_light(SUN, grown, tuple(size), block=block)
        texels.add(fit.texel)
        phases.append(_place(fit, (0.3, 0.2, 0.1))[0, :2] * size)
    assert len(texels) == 1
    # One world point stays at the same place within its block: the map moved by whole blocks.
    steps = (np.array(phases) - phases[0]) / block
    assert np.abs(steps - np.round(steps)).max() < 1e-6


def test_the_view_is_cut_to_what_can_be_shadowed():
    corners = box_corners(LOW, HIGH)
    whole = fit_light(SUN, corners, (1024, 512))
    near = fit_light(SUN, corners, (1024, 512), receivers=box_corners((-0.5, 0.0, -0.5), (0.5, 0.0, 0.5)))
    assert near.texel < 0.5 * whole.texel
    assert fit_light(SUN, corners, (1024, 512), receivers=box_corners((50, 0, 50), (51, 0, 51))) is None
    assert fit_light(SUN, np.empty((0, 3)), (1024, 512)) is None
    # A receiver below the casters is inside the depth range.
    deep = fit_light(SUN, corners, (1024, 512), receivers=box_corners((-9, -4, -9), (9, 0, 9)))
    assert _place(deep, (0.0, -4.0, 0.0))[0, 2] < 1.0


def test_a_block_is_the_coarsest_level_a_blur_reads():
    assert [light_block(softest) for softest in (0.0, 1.0, 2.0, 3.0, 4.0, 48.0, 64.0)] == [1, 1, 1, 2, 2, 32, 32]


# ------------------------------------------------------------------------------------------------------- the built core

def test_the_core_and_the_python_side_name_the_same_comparisons():
    from pathlib import Path

    from rendering.native.mode import SAMPLER_COMPARES

    source = (Path(__file__).resolve().parents[1] / "native/core/src/mode_content.cpp").read_text(encoding="utf-8")
    line = next(l for l in source.splitlines() if "kCompareNames[] =" in l)
    assert [part.split('"')[1] for part in line.split("{")[1].split("}")[0].split(",")] == ["none", *SAMPLER_COMPARES]


def test_a_colour_target_declares_as_it_did():
    assert ModeTarget("scene", (TargetAttachment("colour", "rgba16f"),), depth=True).declaration() == {
        "name": "scene", "size": "surface", "colour": [{"name": "colour", "format": "rgba16f"}], "depth": True}
