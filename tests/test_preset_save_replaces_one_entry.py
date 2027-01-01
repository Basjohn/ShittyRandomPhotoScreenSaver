"""A Studio save into a curated preset replaces that one preset in the catalogue (camera save stall, ruling A).

The save used to end in ``reload_presets(mode)``: every preset of the mode read, normalised and copied again on the
GUI thread (160 to 780 ms on the 3D modes). Now the catalogue takes the one preset from the payload just written.
Each case owns its camera files, catalogue and notification state; no operator-authored files are read or changed.
"""
from __future__ import annotations

import json
import os
from collections import deque
from copy import deepcopy

import pytest

from core.settings import visualizer_preset_file as preset_file
from core.settings import visualizer_presets as vp
from core.settings.framed_camera import spec_for_mode
from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys

MODES = ("shockwave_grid", "extruded_bubble")


@pytest.fixture
def preset_root(tmp_path, monkeypatch, request):
    from core.settings import session_changes, visualizer_preset_indices as indices
    from core.settings.visualizer_mode_settings import require_mode_settings

    parameters = getattr(getattr(request.node, 'callspec', None), 'params', {})
    mode = parameters.get('mode', MODES[0])
    root = tmp_path / 'presets'
    folder = root / mode
    folder.mkdir(parents=True)
    settings = require_mode_settings(mode)
    keys = get_visualizer_view_pose_keys(mode)
    fov = spec_for_mode(mode).key('camera_fov')
    for slot, (name, fraction) in enumerate((('near', .4), ('far', .6)), start=1):
        values = {}
        for key in (*keys, fov):
            control = settings.control(key)
            value = control.low + fraction * (control.high - control.low)
            values[key] = float(control.admit(value, value))
        payload = {'mode': mode, 'description': f'owned {name}',
                   'starting_view': {key: values[key] for key in keys},
                   'snapshot': {'widgets': {'spotify_visualizer': {'mode': mode, fov: values[fov]}}}}
        (folder / f'preset_{slot}_{name}.json').write_text(json.dumps(payload), encoding='utf-8')
    # Saving normalizes profile-owned lender choices outside the selected mode's build.
    for selected in vp.MODES:
        if selected != mode:
            sibling = root / selected
            sibling.mkdir()
            (sibling / 'preset_1_owned.json').write_text(json.dumps({'mode': selected,
                'snapshot': {'widgets': {'spotify_visualizer': {'mode': selected}}}}), encoding='utf-8')
    other_bytes = {path.relative_to(root): path.read_bytes() for path in root.rglob('*.json')
                   if path.parent != folder}
    monkeypatch.setattr(vp, '_presets_root', lambda: root)
    monkeypatch.setattr(vp, '_snapshot_presets_root', lambda: root / 'no_overrides')
    monkeypatch.setattr(vp, '_PRESETS', {selected: [vp._custom_preset()] for selected in vp.MODES})
    for name in ('_PRESET_SOURCE_PATHS', '_PRESET_SOURCE_SLOTS', '_LOADED_SOURCE_PATHS', '_LOADED_FOLDER_STATE'):
        monkeypatch.setattr(vp, name, {selected: type(value)() for selected, value in getattr(vp, name).items()})
    monkeypatch.setattr(indices, '_REPORTED', set())
    monkeypatch.setattr(session_changes, '_outside_count', 0)
    monkeypatch.setattr(session_changes, '_outside_last_not_carried', 0)
    monkeypatch.setattr(session_changes, '_outside_recent', deque(maxlen=session_changes._outside_recent.maxlen))
    assert vp.get_custom_preset_index(mode) == 2
    for index, name in enumerate(('near', 'far')):
        path = vp.get_preset_file_path(mode, index)
        assert path == folder / f'preset_{index + 1}_{name}.json'
        payload = json.loads(path.read_text(encoding='utf-8'))
        preset = vp.get_presets(mode)[index]
        assert preset.starting_view == payload['starting_view']
        assert preset.settings[fov] == payload['snapshot']['widgets']['spotify_visualizer'][fov]
    yield root
    assert {path.name for path in folder.iterdir()} == {'preset_1_near.json', 'preset_2_far.json'}
    assert {path.relative_to(root): path.read_bytes() for path in root.rglob('*.json')
            if path.parent != folder} == other_bytes


def _catalogue(mode):
    return deepcopy([(p.name, p.description, p.is_custom, dict(p.settings), p.starting_view)
                     for p in vp.get_presets(mode)])


def _camera_change(mode, index):
    """A lens change and a moved view, both different from what the preset holds."""
    spec = spec_for_mode(mode)
    baseline = vp.get_preset_settings(mode, index)
    changes = {}
    if spec is not None:
        fov = spec.key("camera_fov")
        low, high = spec.fov_range
        current = baseline.get(fov)
        pick = low + 0.3 * (high - low)
        if current is not None and abs(pick - float(current)) < 1e-6:
            pick = low + 0.7 * (high - low)
        from core.settings.visualizer_mode_settings import require_mode_settings
        changes[fov] = float(require_mode_settings(mode).control(fov).admit(pick, current))
    view = dict(vp.get_presets(mode)[index].starting_view or {})
    pose = get_visualizer_view_pose_keys(mode)
    from core.settings.visualizer_view_orbit import validate_visualizer_starting_view
    seed = {key: view.get(key, 0.0) for key in pose}
    moved = {key: (value + 0.1 if value < 0.5 else value - 0.1) for key, value in seed.items()}
    return changes, validate_visualizer_starting_view(mode, moved)


@pytest.mark.parametrize("mode", MODES)
def test_save_replaces_one_preset_and_equals_a_full_reload(preset_root, monkeypatch, mode):
    index = 0
    before = _catalogue(mode)
    changes, view = _camera_change(mode, index)
    token = vp.catalogue_token()

    def no_reload(*_a, **_k):
        raise AssertionError("the save reloaded the mode")
    original = vp.get_presets(mode)
    paths = [vp.get_preset_file_path(mode, slot) for slot in (0, 1)]
    sibling_bytes = paths[1].read_bytes()
    with monkeypatch.context() as guard:
        guard.setattr(vp, 'reload_presets', no_reload)
        result = preset_file.save_changes_to_preset(mode, index, changes, starting_view=view)
        assert result.written
        saved = _catalogue(mode)
        assert saved != before, 'the save changed nothing in the catalogue'
        assert vp.catalogue_token() != token, 'the catalogue list was not replaced as a new list'
        current = vp.get_presets(mode)
        assert current is not original and current[index] is not original[index]
        # Deep snapshots catch content mutations; identities catch needless sibling/Custom replacement.
        assert [e for i, e in enumerate(saved) if i != index] == [e for i, e in enumerate(before) if i != index]
        assert all(current[slot] is original[slot] for slot in (1, 2))
        assert saved[index][4] == view
        assert {key: saved[index][3][key] for key in changes} == changes
        assert [vp.get_preset_file_path(mode, slot) for slot in (0, 1)] == paths
        assert paths[0] == result.path
        assert paths[1].read_bytes() == sibling_bytes
        written = json.loads(paths[0].read_text(encoding='utf-8'))
        assert written['starting_view'] == view
        actual = written['snapshot']['widgets']['spotify_visualizer']
        assert {key: actual[key] for key in changes} == changes
        assert vp.reload_presets_if_changed(mode) is False

    # The real full reload still uses this case's roots/maps, after only no_reload is restored.
    vp.reload_presets(mode)
    assert _catalogue(mode) == saved


def test_another_files_change_still_shows_at_the_next_open(preset_root):
    mode = MODES[0]
    other = vp.get_preset_file_path(mode, 1)
    original = other.read_bytes()
    payload = json.loads(original)
    description = payload['description'].swapcase()
    payload['description'] = description
    replacement = json.dumps(payload).encode('utf-8')
    assert len(replacement) == len(original)
    old = other.stat()
    other.write_bytes(replacement)
    os.utime(other, ns=(old.st_atime_ns, old.st_mtime_ns + 1_000_000_000))
    assert other.stat().st_mtime_ns != old.st_mtime_ns
    changes, view = _camera_change(mode, 0)
    assert preset_file.save_changes_to_preset(mode, 0, changes, starting_view=view).written
    # Saving slot 0 must not acknowledge a pre-existing outside change to slot 1.
    assert vp.reload_presets_if_changed(mode) is True
    assert vp.get_presets(mode)[1].description == description
    assert vp.reload_presets_if_changed(mode) is False

    # Preserve the original post-save size-change check as a separate invalidation route.
    changes, view = _camera_change(mode, 0)
    assert preset_file.save_changes_to_preset(mode, 0, changes, starting_view=view).written
    assert vp.reload_presets_if_changed(mode) is False
    other.write_bytes(other.read_bytes() + b"\n")
    assert vp.reload_presets_if_changed(mode) is True
    assert vp.reload_presets_if_changed(mode) is False
