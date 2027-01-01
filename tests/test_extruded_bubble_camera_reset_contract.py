"""Qt-free checks: one reset semantics, signed physical pan, and generation-scoped UI routing.

These are source-contract and preset metadata gates, NOT installed gesture/visual acceptance.
"""
import json
from copy import deepcopy

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_presets import get_custom_preset_index, get_presets
from core.settings.visualizer_view_orbit import starting_camera_pose
from tools.visualizer_replay.eb_simulation_support import simulation_module

simulation_module()
from rendering.gl_programs.extruded_bubble_scene import physical_camera

MODE = 'extruded_bubble'
POSE_KEYS = (
    'extruded_bubble_turn', 'extruded_bubble_tilt', 'extruded_bubble_scene_scale',
    'extruded_bubble_scene_pan_x', 'extruded_bubble_scene_pan_y')
FOV_KEY = 'extruded_bubble_camera_fov'


@pytest.fixture
def owned_camera_catalogue(tmp_path, monkeypatch, caplog):
    from core.settings import visualizer_presets as catalog
    from core.settings import visualizer_preset_indices as indices

    cases = ((dict(zip(POSE_KEYS, (.23, -.17, .85, .13, -.19))), 31.),
             (dict(zip(POSE_KEYS, (-.41, .29, 1.65, -.21, .27))), 53.))
    root = tmp_path / 'owned_presets'
    folder = root / MODE
    folder.mkdir(parents=True)
    for slot, (pose, fov) in zip((1, 3), cases):
        payload = {'mode': MODE, 'starting_view': pose,
                   'snapshot': {'widgets': {'spotify_visualizer': {'mode': MODE, FOV_KEY: fov}}}}
        (folder / f'preset_{slot}_owned.json').write_text(json.dumps(payload), encoding='utf-8')
    malformed = deepcopy(payload)
    malformed['starting_view'][FOV_KEY] = cases[1][1]
    bad_name = 'preset_2_bad_lens.json'
    (folder / bad_name).write_text(json.dumps(malformed), encoding='utf-8')
    before = {path.name: path.read_bytes() for path in folder.glob('*.json')}

    monkeypatch.setattr(catalog, '_presets_root', lambda: root)
    monkeypatch.setattr(catalog, '_snapshot_presets_root', lambda: root / 'no_overrides')
    monkeypatch.setattr(catalog, '_PRESETS', {mode: [catalog._custom_preset()] for mode in catalog.MODES})
    for name in ('_PRESET_SOURCE_PATHS', '_PRESET_SOURCE_SLOTS', '_LOADED_SOURCE_PATHS', '_LOADED_FOLDER_STATE'):
        monkeypatch.setattr(catalog, name, {mode: type(value)() for mode, value in getattr(catalog, name).items()})
    monkeypatch.setattr(indices, '_REPORTED', set())

    # A real cold build compacts the sparse valid slots and rejects only the
    # sibling whose pose metadata incorrectly includes the otherwise valid lens.
    assert len(get_presets(MODE)) == len(cases) + 1
    assert get_custom_preset_index(MODE) == len(cases)
    assert any(bad_name in record.getMessage() and 'starting_view' in record.getMessage()
               for record in caplog.records)
    yield cases
    assert {path.name: path.read_bytes() for path in folder.glob('*.json')} == before


def test_reset_home_uses_existing_curated_starting_poses_without_mutation(owned_camera_catalogue):
    for index, (expected, _fov) in enumerate(owned_camera_catalogue):
        preset = get_presets(MODE)[index]
        pose = starting_camera_pose(MODE, index)
        assert pose == expected
        assert preset.starting_view == expected
        assert set(pose) == set(POSE_KEYS)
        pose[POSE_KEYS[0]] += .1
        assert starting_camera_pose(MODE, index) == expected
        assert preset.starting_view == expected


def test_custom_reset_has_canonical_home_and_starting_view_excludes_lens_intrinsics(owned_camera_catalogue):
    result = starting_camera_pose(MODE, get_custom_preset_index(MODE))
    assert result == {k: require_canonical_default('widgets.spotify_visualizer.' + k)
                      for k in POSE_KEYS}
    # Starting-view metadata owns pose only. Camera FOV is a separately admitted
    # mode control, which the operator may author in the normal preset snapshot.
    from core.settings.visualizer_mode_settings import require_mode_settings
    control = require_mode_settings(MODE).control(FOV_KEY)
    for index, (_pose, fov) in enumerate(owned_camera_catalogue):
        preset = get_presets(MODE)[index]
        assert FOV_KEY not in preset.starting_view
        assert preset.settings[FOV_KEY] == fov
        assert control.coerce(preset.settings[FOV_KEY]) == fov


def test_physical_pan_screen_axes_match_alt_right_drag():
    import numpy as np

    def ndc(pose, world):
        vtw, wtv, eye, tan, _ = pose
        xyz = np.asarray(wtv).reshape(3,3).T @ (np.asarray(world) - np.asarray(eye))
        return float(xyz[0] / (-xyz[2]*tan[0])), float(xyz[1] / (-xyz[2]*tan[1]))

    original = physical_camera(0,0,16/9)
    panned = physical_camera(0,0,16/9,pan_x=.1,pan_y=.1)
    for world in ((0,0,-7),(0,0,-30)):
        a, b = ndc(original,world), ndc(panned,world)
        assert b[0] > a[0], 'drag right must move the subject right'
        assert b[1] < a[1], 'drag down must move the subject down in screen coordinates'


def test_idle_motion_ten_percent_more_without_changing_surface_phase():
    from widgets.spotify_visualizer.extruded_bubble_simulation import (
        ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput,
    )
    ctl = ExtrudedBubbleControls(collision_scope='off')
    sim = ExtrudedBubbleSimulation(510)
    for i in range(240):
        snap = sim.advance(MusicInput(1/60, False), ctl)
    idle_rate = 0.03 + 0.06 * ctl.idle
    assert sim._motion_rate == pytest.approx(idle_rate)
    assert snap.motion_phase == pytest.approx(4.0 * idle_rate)
    # Snapshot speed is in world units. Use its actual world scalar, not a
    # camera-dependent screen displacement for the resting-boost gate.
    from widgets.spotify_visualizer.extruded_bubble_geometry import WORLD_UNIT
    # At rest the stream keeps moving at its quiet handle scaled by Idle (as 2D Bubble rests at its baseline), with
    # the +10% resting boost; it never freezes (the old ~6% resting factor stopped bubbles and particles).
    rest = (0.15 + 0.45 * ctl.idle) * 1.10      # the resting floor (Idle-scaled) with the +10% resting boost
    assert snap.stream_speed == pytest.approx(ctl.stream_speed[0] * rest * WORLD_UNIT)
    assert snap.stream_speed >= 0.25 * ctl.stream_speed[0] * WORLD_UNIT     # slow, never frozen
    assert snap.shimmer == pytest.approx(4.0 * idle_rate * 1.10)
