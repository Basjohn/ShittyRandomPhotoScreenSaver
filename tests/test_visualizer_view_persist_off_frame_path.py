"""A camera view write (orbit save, camera reset, Studio camera save) costs what the view is, for every orbiting mode.

The operator's 28 Nov runs stalled the GUI 114-143 ms at each orbit save and camera reset: the save normalised the
whole Visualizer section and the Custom cache (57-60 ms on COMPUTE, holding the GIL), and its whole-section notice
made the engine re-read the 711-key section (9 ms) on the GUI. ``SettingsManager.write_visualizer_view`` now admits
each view key through its own control and patches only those keys into the stored section, telling each changed
leaf; the COMPUTE prepare, its ticket and its queue are gone.

Walked over every mode the registry admits to orbit (``view_orbit_settings``), so a new orbiting mode is covered
without an edit here. Cameras are derived from each mode's control ranges and its current home, never a preset
value; preset writes go to a tmp copy of the curated tree. The three flows the operator named (29 Nov) are held:
a Studio save into a preset is what a preset change loads and Reset returns to; an orbit save survives a reload
and a later preset change seeds the target's view, not the orbited one; a Settings owner on the same store sees
the saved view and its save does not put an older one back.
"""
from __future__ import annotations

import json
import uuid
from copy import deepcopy

import pytest

import core.settings.settings_manager as settings_module
import core.settings.visualizer_settings_snapshot as snapshot_module
from core.settings import visualizer_presets as vp
from core.settings.framed_camera import home_view, spec_for_mode
from core.settings.visualizer_mode_registry import get_preset_key, get_visualizer_view_pose_keys
from core.settings.visualizer_view_orbit import visualizer_view_keys
from tests.test_framed_camera_home_round_trip import (  # noqa: F401 - pytest fixtures
    ORBITING, _close, _curated_slot, _flat, _live_camera, _moved_camera, _save_into_preset, manager, preset_root,
)

_SECTION = "widgets.spotify_visualizer"


@pytest.fixture
def costs(monkeypatch):
    """Whole-section normalisations and the store notices made while armed."""
    seen = {"normalize": 0, "published": []}
    armed = [False]
    for module in (settings_module, snapshot_module):
        real = module.normalize_visualizer_section_mapping

        def normalize(*args, _real=real, **kwargs):
            if armed[0]:
                seen["normalize"] += 1
            return _real(*args, **kwargs)
        monkeypatch.setattr(module, "normalize_visualizer_section_mapping", normalize)
    real_publish = settings_module.SettingsManager._publish_store_change

    def publish(self, key, value, old):
        if armed[0]:
            seen["published"].append(key)
        return real_publish(self, key, value, old)
    monkeypatch.setattr(settings_module.SettingsManager, "_publish_store_change", publish)

    class _Costs(dict):
        def arm(self):
            seen.update(normalize=0, published=[])
            armed[0] = True

        def disarm(self):
            armed[0] = False
            return {"normalize": seen["normalize"], "published": list(seen["published"])}
    return _Costs()


def _assert_narrow(spent: dict, mode: str) -> None:
    assert spent["normalize"] == 0, f"{mode}: a view write normalised the whole section"
    assert spent["published"], f"{mode}: a changed view was not told"
    allowed = {f"{_SECTION}.{key}" for key in visualizer_view_keys(mode)}
    assert set(spent["published"]) <= allowed, \
        f"{mode}: a view write told more than its own leaves: {sorted(set(spent['published']) - allowed)}"


def _raw(mode: str, camera: dict) -> dict:
    """The camera as a caller may hand it: out of range, an int for a float, a tuple for the eye offset."""
    from core.settings.visualizer_mode_settings import require_mode_settings
    settings = require_mode_settings(mode)
    raw = dict(camera)
    pose = list(get_visualizer_view_pose_keys(mode))
    raw[pose[0]] = settings.control(pose[0]).high + 100.0
    if len(pose) > 1:
        raw[pose[1]] = int(round(float(camera[pose[1]])))
    spec = spec_for_mode(mode)
    if spec is not None:
        fov = spec.key("camera_fov")
        raw[fov] = float(camera[fov]) + 0.4
        position = spec.key("camera_position")
        raw[position] = tuple(float(v) + (100.0 if i == 0 else 0.0) for i, v in enumerate(camera[position]))
    return raw


def _store_file(settings) -> dict:
    assert settings.flush(timeout=10.0), "the ordered writer did not reach the disk"
    from core.settings.owner_files import join_snapshot, owner_paths

    # The profile on disk is the join of its owner files (the Visualizer section is in the Visualizer owner's file).
    return join_snapshot({
        owner: json.loads(path.read_text(encoding="utf-8"))["snapshot"]
        for owner, path in owner_paths(settings.get_storage_path()).items()
        if path.exists()
    })


@pytest.mark.parametrize("mode", ORBITING)
def test_a_view_write_stores_what_the_whole_section_normaliser_stores_and_tells_only_its_leaves(manager, costs, mode):
    settings = manager.settings_manager
    index = _curated_slot(mode)
    manager.own(mode, index)
    before = settings.get(_SECTION)
    camera = {key: value for key, value in _moved_camera(mode, home_view(mode, index)).items()
              if key in visualizer_view_keys(mode)}
    raw = _raw(mode, camera)
    expected = snapshot_module.normalize_visualizer_section_mapping(
        {**before, **deepcopy(raw)}, apply_preset_overlay=False, resolve_preset_indices=False)

    costs.arm()
    stored = settings.write_visualizer_view(mode, raw)
    spent = costs.disarm()

    _assert_narrow(spent, mode)
    assert settings.get(_SECTION) == expected, f"{mode}: the narrow write stored another section than the normaliser"
    assert stored == {key: expected[key] for key in raw}
    # The next whole-widgets write (a Settings save) derives the same section from the remembered canonical form.
    settings.set_widgets_map(settings.get_widgets_map())
    assert settings.get(_SECTION) == expected, f"{mode}: a later widgets write changed the written view"
    # Writing the same view again stores and tells nothing.
    revision = settings._store_state_revision()
    costs.arm()
    settings.write_visualizer_view(mode, raw)
    assert costs.disarm()["published"] == [] and settings._store_state_revision() == revision


@pytest.mark.parametrize("mode", ORBITING)
def test_an_orbit_save_and_a_reset_are_narrow_reach_the_disk_and_reset_goes_home(manager, costs, mode):
    """Flow 2's first half: the orbit save is the stored view after a reload (the file the next start reads)."""
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    settings = manager.settings_manager
    index = _curated_slot(mode)
    home = home_view(mode, index)
    controller = manager.own(mode, index)
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    spec = spec_for_mode(mode)
    flown = {key: value for key, value in _moved_camera(mode, home).items()
             if key in pose_keys or spec is not None and key == spec.key("camera_position")}
    apply_presentation_vis_mode_kwargs(controller.presentation_state, flown)
    manager.visualizer_view._unsaved = (manager._quick_visualizer_owner, mode, {key: flown[key] for key in pose_keys})
    manager._widgets_config_snapshot["spotify_visualizer"] = settings.get(_SECTION)   # as the runtime's start holds it

    costs.arm()
    manager.visualizer_view.save(settle_motion=False)
    spent = costs.disarm()

    _assert_narrow(spent, mode)
    live = _live_camera(controller, mode, flown)
    assert _flat({key: settings.get(f"{_SECTION}.{key}") for key in flown}) == _close(live)
    on_disk = _store_file(settings)["widgets"]["spotify_visualizer"]
    assert _flat({key: on_disk[key] for key in flown}) == _close(live), f"{mode}: the orbit save did not reach the disk"
    snapshot = manager._widgets_config_snapshot["spotify_visualizer"]
    assert _flat({key: snapshot[key] for key in flown}) == _close(live)

    costs.arm()
    manager.visualizer_view.reset()
    spent = costs.disarm()
    _assert_narrow(spent, mode)
    assert _flat(_live_camera(controller, mode, home)) == _close(home)
    assert _flat({key: settings.get(f"{_SECTION}.{key}") for key in home}) == _close(home), \
        f"{mode}: the reset stored another camera than its home"


@pytest.mark.parametrize("mode", ORBITING)
def test_a_studio_preset_camera_is_what_a_later_preset_change_loads_after_an_orbit(manager, costs, mode):
    """Flow 1 and flow 2's second half: the Studio saves camera X into preset B (``_write_preset`` ->
    ``save_changes_to_preset``); on preset A the viewer orbits to Y (the narrow write); the preset change to B seeds
    X from the store's section, not Y, and Reset on B returns to X."""
    from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    from core.settings.visualizer_drawable import drawable_preset_index, step_preset_index
    custom = vp.get_custom_preset_index(mode)
    count = vp.get_preset_count(mode)
    # The step's own target from each curated preset (it skips a preset this run does not draw), never an assumed
    # neighbour: presets are authored content whose order and needs change (18 Dec: presets 2 and 10 swapped).
    steps = [(a, step_preset_index(mode, drawable_preset_index(mode, a), 1, count)) for a in range(count)]
    pairs = [(a, b) for a, b in steps
             if custom not in (a, b) and a != b and vp.get_preset_file_path(mode, a) is not None
             and vp.get_preset_file_path(mode, b) is not None]
    if not pairs:
        pytest.skip(f"{mode} has no curated preset that steps to another curated preset")
    source, target = pairs[0]
    studio_camera = _moved_camera(mode, home_view(mode, target))
    _save_into_preset(mode, target, studio_camera)

    settings = manager.settings_manager
    controller = manager.own(mode, source)
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    orbited = {key: value for key, value in _moved_camera(mode, home_view(mode, source)).items() if key in pose_keys}
    apply_presentation_vis_mode_kwargs(controller.presentation_state, orbited)
    manager.visualizer_view._unsaved = (manager._quick_visualizer_owner, mode, orbited)
    manager.visualizer_view.save(settle_motion=False)
    assert _flat({key: settings.get(f"{_SECTION}.{key}") for key in orbited}) == _close(orbited)

    cycle = resolve_next_visualizer_runtime_preset(
        settings.get(_SECTION), settings.get(vp.VISUALIZER_CUSTOM_STORAGE_KEY, {}), mode=mode, direction=1)
    assert cycle.target_index == target
    seeded = cycle.visualizer_config
    assert _flat({key: seeded[key] for key in studio_camera}) == _close(studio_camera), \
        f"{mode}: the preset change seeded another camera than the Studio saved into the preset"
    settings.replace_visualizer_runtime_preset_state(cycle.visualizer_config, cycle.custom_presets)
    apply_presentation_vis_mode_kwargs(controller.presentation_state, orbited)
    manager.visualizer_view.reset()
    assert _flat(_live_camera(controller, mode, studio_camera)) == _close(studio_camera), \
        f"{mode}: Reset on the preset did not return to the Studio's saved camera"


@pytest.mark.parametrize("mode", ORBITING)
def test_a_settings_owner_on_the_same_store_sees_the_view_and_its_save_keeps_it(manager, costs, mode):
    """Flow 3: a Settings dialog (or the Studio's Settings tab) on another manager of the same store reads the saved
    view, its save (``_merge_visualizer_section_save`` over a fresh ``get('widgets')``, as the Widgets tab saves)
    keeps it, and the Studio's own camera save goes through the same narrow write."""
    from core.settings import SettingsManager
    from tests.test_visualizer_settings_context import _ContextHarness
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    settings = manager.settings_manager
    index = _curated_slot(mode)
    controller = manager.own(mode, index)
    other = SettingsManager(application=settings.get_application_name(),
                            storage_base_dir=settings._storage_base_dir)
    assert other._settings is settings._settings, "the second manager does not share the store"
    told = []
    other.settings_changed.connect(lambda key, _value: told.append(key))
    tab = _ContextHarness()
    tab._settings, tab._active_visualizer_mode_id = other, mode

    pose_keys = set(get_visualizer_view_pose_keys(mode))
    orbited = {key: value for key, value in _moved_camera(mode, home_view(mode, index)).items() if key in pose_keys}
    apply_presentation_vis_mode_kwargs(controller.presentation_state, orbited)
    manager.visualizer_view._unsaved = (manager._quick_visualizer_owner, mode, orbited)
    manager.visualizer_view.save(settle_motion=False)
    assert told and all(key.startswith(f"{_SECTION}.") for key in told), f"{mode}: the other manager was not told"
    assert _flat({key: other.get(f"{_SECTION}.{key}") for key in orbited}) == _close(orbited)

    widgets = dict(other.get("widgets"))           # the merge assigns the root's section: a top level of its own
    section, _mode, _index = tab._merge_visualizer_section_save(
        widgets, {get_preset_key(mode): index}, hydrated=True)
    other.set("widgets", widgets)
    assert _flat({key: settings.get(f"{_SECTION}.{key}") for key in orbited}) == _close(orbited), \
        f"{mode}: a Settings save put an older view back"

    studio = {key: value for key, value in _moved_camera(mode, settings.get(_SECTION)).items()
              if key in visualizer_view_keys(mode)}
    costs.arm()
    tab.save_visualizer_camera(mode, studio)
    spent = costs.disarm()
    _assert_narrow(spent, mode)
    assert _flat({key: settings.get(f"{_SECTION}.{key}") for key in studio}) == _close(studio)
