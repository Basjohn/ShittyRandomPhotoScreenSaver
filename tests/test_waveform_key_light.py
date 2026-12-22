"""Waveform's key light and the shadow the ribbons cast in it (N4.h): off casts nothing, everything whose shadow lands in
the frame is in the light's view, the view holds still while the camera orbits, and Travel Direction mirrors the ribbons
and not the light. Off meaning no pass, target or sampler is ``tests/test_native_waveform_route.py``'s; the light's own
view is ``tests/test_native_core_shadow_maps.py``'s. Lights are test-owned, the camera is the frozen settings' (never a
preset's)."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from core.waveform_ribbon_scene import Flow, KeyLight, Recipe, key_light_direction
from rendering.native.light_fit import box_corners, fit_light, light_block
from rendering.quick.scene3d.waveform_plan import SHADOW_SOFTEST, shadow_fit, shadow_reach, shadow_values
from tests.test_waveform_axial_projection import _camera
from tests.test_waveform_ribbon_mode import parameters

MIRROR = np.diag((-1., 1., 1., 1.))
TRANSVERSE = ((0., 6.), (-4., 3.))          # the ribbons' (y, z) bounds
#: (the light's turn and height in degrees): from either side, ahead and behind, high and low.
LIGHTS = [(30., 40.), (-55., 25.), (150., 60.), (-120., 18.), (0., 75.)]


def _recipe(turn=30., height=30., side=1.):
    key = KeyLight(light=(1., 1., 1.), direction=key_light_direction(turn, height), shadow=.7, softness=.5)
    return replace(Recipe(), key=key, flow=replace(Flow(), direction=side))


def _history_camera(camera_turn, side):
    """The history axis's clip matrix: the camera, through Travel Direction's mirror."""
    matrix, _span = _camera(camera_turn)
    return matrix if side > 0 else matrix @ MIRROR


def _place(members, size, points):
    """``points`` (world) in the light map, in texels."""
    place = np.asarray(members[0]['uShadowLight']).reshape(4, 4, order='F')
    return (np.c_[points, np.ones(len(points))] @ place.T)[:, :2] * size


@pytest.mark.parametrize('enabled, strength, shadow, casts', [
    (True, 3., .7, True), (False, 3., .7, False), (True, 0., .7, False), (True, 3., 0., False)])
def test_a_shadow_is_cast_only_by_a_key_light_that_is_on_and_stops_something(enabled, strength, shadow, casts):
    from rendering.quick.visualizer.native_route import waveform_variant
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

    values = dict(parameters(), waveform_ribbon_key_enabled=enabled, waveform_ribbon_key_light=strength,
                  waveform_ribbon_key_shadow=shadow, waveform_ribbon_key_colour=[255, 255, 255, 255])
    scene = CompiledWaveformSettings(values).base
    state = SimpleNamespace(scene=scene, parameters={'scene3d_vrs': False})
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=state))
    assert scene.key.casts is casts and waveform_variant(snapshot)[2] is casts


@pytest.mark.parametrize('side', (1., -1.))
@pytest.mark.parametrize('camera_turn', (0., .6, -.9))
@pytest.mark.parametrize('light_turn, light_height', LIGHTS)
def test_whatever_throws_its_shadow_into_the_frame_is_in_the_lights_view(light_turn, light_height, camera_turn, side):
    recipe = _recipe(light_turn, light_height, side)
    main = _history_camera(camera_turn, side)
    _span, box = shadow_reach(recipe.key, main, TRANSVERSE, side)
    (low_y, top), (near_z, far_z) = TRANSVERSE
    rng = np.random.default_rng(3)
    casters = rng.uniform((-200., low_y, near_z), (200., top, far_z), (60000, 3))      # history axis
    world = casters * (side, 1., 1.)
    way = np.asarray(recipe.key.direction)
    landed = world + way * (world[:, 1:2] / -way[1])                                   # along the light, to the floor
    clip = np.c_[landed * (side, 1., 1.), np.ones(len(landed))] @ main.T
    seen = (clip[:, 3] > 0.) & np.all(np.abs(clip[:, :3]) <= clip[:, 3:4], axis=1)
    assert seen.sum() > 100
    low, high = np.asarray(box)
    assert (world[seen] >= low - 1e-6).all() and (world[seen] <= high + 1e-6).all()
    size = np.asarray(recipe.key.map_size)
    placed = _place(shadow_values(recipe, box), size, world[seen])
    assert (placed > 0.).all() and (placed < size).all()


@pytest.mark.parametrize('light_turn, light_height', LIGHTS[:3])
def test_the_lights_view_holds_still_while_the_camera_orbits(light_turn, light_height):
    """What the camera sees changes with every step round, and with it what is fitted; a texel of one size stays on one
    lattice in the world, so a shadow does not crawl."""
    recipe = _recipe(light_turn, light_height)
    size = np.asarray(recipe.key.map_size)
    point = np.array(((.3, 1.2, -.4),))
    by_texel: dict[float, list] = {}
    for camera_turn in np.linspace(0., .5, 41):
        _span, box = shadow_reach(recipe.key, _history_camera(camera_turn, 1.), TRANSVERSE, 1.)
        members = shadow_values(recipe, box)
        texel = round(recipe.key.softness / members[0]['uShadowRead'][0], 9)
        by_texel.setdefault(texel, []).append((box, _place(members, size, point)[0]))
    texel, held = max(by_texel.items(), key=lambda item: len(item[1]))
    block = light_block(SHADOW_SOFTEST / texel)
    assert len({box for box, _at in held}) > 5                                 # what is fitted did move
    steps = (np.array([at for _box, at in held]) - held[0][1]) / block
    assert np.abs(steps - np.round(steps)).max() < 1e-6                        # and the map by whole blocks


@pytest.mark.parametrize('camera_turn', (0., .6))
@pytest.mark.parametrize('light_turn, light_height', LIGHTS[:4])
def test_travel_direction_mirrors_the_ribbons_and_not_the_light(light_turn, light_height, camera_turn):
    """One camera and one light in the world: whichever way the ribbons travel, what can shadow the frame stands in the
    same place, and the pass that casts takes the history axis into the world by the frame's own mirror."""
    boxes, sides = [], []
    for side in (1., -1.):
        recipe = _recipe(light_turn, light_height, side)
        _span, box = shadow_reach(recipe.key, _history_camera(camera_turn, side), TRANSVERSE, side)
        boxes.append(np.asarray(box))
        sides.append(shadow_values(recipe, box)[1]['uShadow'][1])
    np.testing.assert_allclose(boxes[0], boxes[1], atol=1e-6)
    assert sides == [1., -1.]


@pytest.mark.parametrize('light_turn, light_height', LIGHTS[:3])
def test_a_shadow_is_as_soft_whatever_the_maps_texel_is(light_turn, light_height):
    """Shadow Quality and the card's width change the texel, never the shadow: both widths it is read by are the same
    in the world, and the map is laid by blocks its widest blur stays inside."""
    texels, soft = set(), []
    for size in ((1024, 512), (2048, 1024), (4096, 2048)):
        for reach in (6., 12., 18.):
            recipe = _recipe(light_turn, light_height)
            key = replace(recipe.key, map_size=size)
            box = ((-reach, 0., -4.), (reach, 6., 3.))
            wide, widest = shadow_values(replace(recipe, key=key), box)[0]['uShadowRead'][:2]
            texel = shadow_fit(key, box).texel
            texels.add(texel)
            soft.append((wide * texel, widest * texel))
            # A step of the same map without blocks has the same texel or a smaller one, so the block is large enough.
            finest = fit_light(key.direction, box_corners(*box), size, on_floor=True).texel
            assert light_block(SHADOW_SOFTEST / finest) >= light_block(widest)
    assert len(texels) > 4
    np.testing.assert_allclose(soft, [(recipe.key.softness, SHADOW_SOFTEST)] * len(soft), rtol=1e-6)
