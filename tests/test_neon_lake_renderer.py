"""Neon renderer resource contracts and actual GL/QSG clipping; no preset art goldens."""
from dataclasses import replace


from rendering.gl_programs.heightfield import heightfield_surface_bytes
from tests.test_qtquick_extruded_spectrum import H, W
from tests._visualizer_frozen_settings import frozen_visualizer_settings


def _snapshot(**parameters):
    # Same production seam as the Shockwave fixture, without importing its
    # retired flat-grid shader oracles while the renderer replacement lands.
    from tools.onboarding_preview_foundry import _build_spectrum_preview_snapshot
    snapshot = _build_spectrum_preview_snapshot(width=W, height=H, mode='shockwave_grid',
                                               settings=frozen_visualizer_settings('shockwave_grid'))
    state = snapshot.logical.mode_state
    return replace(snapshot, logical=replace(snapshot.logical, mode_state=replace(
        state, parameters={**dict(state.parameters), **parameters})))


def test_raised_terrain_lifts_a_low_eye_above_the_new_land():
    """Terrain Height reaches the shared camera's floor: the eye never sinks into raised land."""
    from rendering.gl_programs.neon_lake_basin_program import basin_view
    from core.settings.neon_lake_camera import SPEC
    parameters = dict(_snapshot(shockwave_grid_terrain_reaction_enabled=False).logical.mode_state.parameters)
    terrain = dict(parameters['shockwave_grid_terrain'])
    terrain.update(data=heightfield_surface_bytes({'size': terrain['size'], 'heights': [.5] * terrain['size'] ** 2}),
                   maximum=.5)
    # Look level from straight above the land's centre, pushed far below it.
    low = {**parameters, 'shockwave_grid_terrain': terrain, 'shockwave_grid_tilt': 0., 'shockwave_grid_turn': 0.,
           'shockwave_grid_scene_scale': 8., 'shockwave_grid_scene_pan_x': 0., 'shockwave_grid_scene_pan_y': 0.,
           'shockwave_grid_camera_position': [0., -1., 0.]}
    field = (0., 0., 1600., 900.)
    eyes = [basin_view({**low, 'shockwave_grid_terrain_height': height}, field).eye for height in (.4, 1.)]
    for eye, height in zip(eyes, (.4, 1.)):
        assert eye[1] >= .5 * height + SPEC.clearance - 1e-9
    assert eyes[1][1] > eyes[0][1]


def test_the_camera_floor_is_evaluated_only_when_its_inputs_change(monkeypatch):
    """At rest every frame asks for the same eye: the floor (cells round the eye) is evaluated once, again only when
    the terrain record, Terrain Height, the reaction's lift or the pose changes, and the eye is the same either way."""
    from core.settings import neon_lake_camera
    from rendering.gl_programs import neon_lake_basin_program as program
    parameters = dict(_snapshot(shockwave_grid_terrain_reaction_enabled=True).logical.mode_state.parameters)
    field = (0., 0., 1600., 900.)
    built = []
    real = neon_lake_camera.terrain_floor
    # The basin program binds terrain_floor at import (per-frame imports hoisted, e16af05d): count it there.
    monkeypatch.setattr(program, "terrain_floor", lambda *a, **k: built.append(1) or real(*a, **k))
    program._EYE_MEMO[:] = [None, None, None]
    first = program.basin_view(parameters, field).eye
    for _frame in range(5):
        assert program.basin_view(parameters, field).eye == first
    assert len(built) == 1
    for change in ({"shockwave_grid_terrain": dict(parameters["shockwave_grid_terrain"])},
                   {"shockwave_grid_terrain_height": float(parameters["shockwave_grid_terrain_height"]) + 0.3},
                   {"shockwave_grid_terrain_peaks": 0.0}, {"shockwave_grid_turn": 0.1},
                   {"shockwave_grid_camera_position": [0.0, 0.1, 0.0]}):
        count = len(built)
        program.basin_view({**parameters, **change}, field)
        assert len(built) == count + 1, change
    # The memo never changes the answer: a fresh evaluation of the same inputs gives the same eye.
    program._EYE_MEMO[:] = [None, None, None]
    assert program.basin_view(parameters, field).eye == first


