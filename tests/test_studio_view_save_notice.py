"""The Studio has one way to keep a previewed view, Save Camera, and says so in every mode.

The toolbar once held a second button, Keep View, that committed only the lens, and the notices named three save
routes by the mode's capabilities (operator, 28 Nov: "either useless or poorly explained"). Save Camera already saves
the whole view, so the button and its routes went (16 Dec). The checks read the rule, never fixed wording.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.test_studio_drag_io_churn import opened, settings_manager  # noqa: F401  (fixtures)
from ui.studio.controller import StudioController
from ui.studio.registry import studio_modes

MODES = [entry.mode_id for entry in studio_modes()]


def _finished_gesture(*, save_camera: bool, allowed: bool = False, pose=("turn",)):
    notes, store = [], SimpleNamespace(camera_commit_allowed=lambda: allowed)
    if save_camera:
        store.save_camera = lambda values: ""
    session = SimpleNamespace(begin_gesture=lambda label: None, preview=lambda path, value: None,
                              end_gesture=lambda: True)
    stand_in = SimpleNamespace(
        store=store, session=session, _pose={key: 0.5 for key in pose}, refresh_preset_previews=lambda: None,
        navigation=lambda: SimpleNamespace(saved_with_camera_policy=frozenset({"turn"})),
        bridge=SimpleNamespace(notify=notes.append))
    stand_in.view_save_hint = lambda: StudioController.view_save_hint(stand_in)
    StudioController.end_orbit(stand_in)
    return notes


@pytest.mark.parametrize("save_camera", [True, False])
def test_a_view_left_as_a_preview_names_save_camera_only_where_it_works(save_camera):
    notes = _finished_gesture(save_camera=save_camera)
    assert len(notes) == 1 and ("Save Camera" in notes[0]) == save_camera


def test_the_camera_policy_saves_the_orbit_and_the_notice_speaks_only_of_what_is_left():
    assert _finished_gesture(save_camera=True, allowed=True) == []
    assert len(_finished_gesture(save_camera=True, allowed=True, pose=("turn", "camera_fov"))) == 1


@pytest.mark.parametrize("mode", MODES)
def test_save_camera_saves_every_navigated_value_and_reopens_on_it(opened, mode):
    """Orbit, lens, dolly and pan, as far as the mode navigates them: one press saves them all."""
    from ui.studio.settings_link import VisualizerSettingsStore
    controller, surface, _counter = opened(mode)
    nav = controller.navigation()
    if nav is None:
        assert not controller.bridge.viewModified
        return
    controller.store.set_include_view(False)
    moved = {}
    for axis in (nav.orbit_h, nav.orbit_v, nav.zoom, nav.dolly, nav.pan_x, nav.pan_y):
        if axis is None:
            continue
        low, high = axis.bounds
        now = float(controller.evaluation_values()[axis.key])
        controller.set_pose(axis.key, low + (0.6 if now < (low + high) / 2 else 0.4) * (high - low))
        moved[axis.key] = float(controller.evaluation_values()[axis.key])
        assert moved[axis.key] != pytest.approx(now), axis.key
    surface.pump(2)
    assert controller.bridge.viewModified
    controller.bridge.saveCamera()
    surface.pump(2)
    assert not controller.bridge.viewModified
    reopened = VisualizerSettingsStore(controller.store._tab, mode).snapshot()
    for key, value in moved.items():
        assert controller.evaluation_values()[key] == pytest.approx(value), f"{mode}: {key} moved back"
        assert reopened[key] == pytest.approx(value), f"{mode}: {key} lost on reopen"
