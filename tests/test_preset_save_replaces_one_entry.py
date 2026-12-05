"""A Studio save into a curated preset replaces that one preset in the catalogue (camera save stall, ruling A).

The save used to end in ``reload_presets(mode)``: every preset of the mode read, normalised and copied again on the
GUI thread (160 to 780 ms on the 3D modes). Now the catalogue takes the one preset from the payload just written.
Everything runs on a scratch copy of the curated tree; nothing here pins an authored preset's values.
"""
from __future__ import annotations

import shutil

import pytest

from core.settings import visualizer_preset_file as preset_file
from core.settings import visualizer_presets as vp
from core.settings.framed_camera import spec_for_mode
from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys

MODES = ("shockwave_grid", "extruded_bubble")


@pytest.fixture
def preset_root(tmp_path, monkeypatch):
    root = tmp_path / "presets"
    shutil.copytree(vp.get_visualizer_presets_dir(), root)
    monkeypatch.setattr(vp, "_presets_root", lambda: root)
    vp.reload_presets()
    yield root
    monkeypatch.undo()
    vp.reload_presets()


def _catalogue(mode):
    return [(p.name, p.description, p.is_custom, dict(p.settings), p.starting_view) for p in vp.get_presets(mode)]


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
    monkeypatch.setattr(vp, "reload_presets", no_reload)
    result = preset_file.save_changes_to_preset(mode, index, changes, starting_view=view)
    assert result.written
    saved = _catalogue(mode)
    assert saved != before, "the save changed nothing in the catalogue"
    assert vp.catalogue_token() != token, "the catalogue list was not replaced as a new list"
    # Every other preset is untouched, the saved one carries the new view.
    assert [e for i, e in enumerate(saved) if i != index] == [e for i, e in enumerate(before) if i != index]
    assert saved[index][4] == view
    assert vp.get_preset_file_path(mode, index) == result.path

    # The next open sees nothing changed on disk.
    assert vp.reload_presets_if_changed(mode) is False

    # What a full reload gives is exactly this catalogue.
    monkeypatch.undo()
    monkeypatch.setattr(vp, "_presets_root", lambda: preset_root)
    vp.reload_presets(mode)
    assert _catalogue(mode) == saved


def test_another_files_change_still_shows_at_the_next_open(preset_root):
    mode = MODES[0]
    changes, view = _camera_change(mode, 0)
    preset_file.save_changes_to_preset(mode, 0, changes, starting_view=view)
    other = vp.get_preset_file_path(mode, 1)
    other.write_bytes(other.read_bytes() + b"\n")
    assert vp.reload_presets_if_changed(mode) is True
