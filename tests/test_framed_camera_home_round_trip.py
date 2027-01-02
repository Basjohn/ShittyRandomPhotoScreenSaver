"""Save a camera into a preset, Reset Camera, get that camera back: every orbiting mode (operator, 22 Nov).

Preset 9's Reset Camera came back somewhere other than where the Studio saved it: the save wrote the pose
(``starting_view``) AND the lens and eye offset (``camera_fov``, ``camera_position``) into the preset, while Reset took
the pose from the preset and the lens from the canonical defaults. One owner now holds the home
(``core.settings.framed_camera.home_view``); Reset, preset selection and the in-saver live save all read or write
that one record. The saved camera is derived from each mode's own control ranges and its current home, never a
preset value; writes go to a test-owned temporary catalogue. Nothing is shown.
"""
from __future__ import annotations

import json
import uuid

import pytest

from core.settings import visualizer_presets as vp
from core.settings import visualizer_preset_file as preset_file
from core.settings.framed_camera import spec_for_mode
from core.settings.visualizer_mode_registry import (
    get_visualizer_view_pose_keys, iter_visualizer_mode_descriptors,
)
from tests._display_manager_doubles import admit_double

ORBITING = tuple(d.mode_id for d in iter_visualizer_mode_descriptors() if d.view_orbit_settings)


def _authored_cameras(mode):
    """Two admitted test-owned cameras, independent of the home/save functions under test."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.framed_camera import admit_camera_parameters
    from core.settings.visualizer_mode_settings import require_mode_settings

    settings = require_mode_settings(mode)
    spec = spec_for_mode(mode)
    cameras = []
    for fraction, eye in ((.4, (.05, -.03, .04)), (.6, (-.07, .02, -.03))):
        camera = {}
        for key in get_visualizer_view_pose_keys(mode):
            control = settings.control(key)
            value = control.low + fraction * (control.high - control.low)
            camera[key] = float(control.admit(value, value))
        if spec is not None:
            fov = spec.key('camera_fov')
            control = settings.control(fov)
            value = control.low + fraction * (control.high - control.low)
            camera[fov] = float(control.admit(value, value))
            position = spec.key('camera_position')
            values = {key: require_canonical_default('widgets.spotify_visualizer.' + key) for key in spec.input_keys}
            values.update(camera)
            values[position] = list(eye)
            camera[position] = settings.control(position).admit(list(admit_camera_parameters(spec, values)), list(eye))
            assert any(camera[position]), 'the fixture must exercise a nonzero eye offset'
        cameras.append(camera)
    assert cameras[0] != cameras[1]
    return cameras


_SAVED: list = []              # the preset files a test meant to change (``_save_into_preset``)


@pytest.fixture
def preset_root(tmp_path, monkeypatch, mode):
    from core.settings import visualizer_preset_indices as indices

    root = tmp_path / "presets"
    for selected in vp.MODES:
        pose_keys = set(get_visualizer_view_pose_keys(selected))
        cameras = _authored_cameras(selected) if selected == mode else ({},)
        folder = root / selected
        folder.mkdir(parents=True)
        for slot, (name, camera) in enumerate(zip(('near', 'far'), cameras), start=1):
            payload = {'mode': selected, 'snapshot': {'widgets': {'spotify_visualizer': {
                'mode': selected, **{key: value for key, value in camera.items() if key not in pose_keys}}}}}
            if camera:
                payload['starting_view'] = {key: camera[key] for key in pose_keys}
            (folder / f'preset_{slot}_{name}.json').write_text(json.dumps(payload), encoding='utf-8')
    before = {path.relative_to(root): path.read_bytes() for path in root.rglob('*.json')}
    monkeypatch.setattr(vp, "_presets_root", lambda: root)
    monkeypatch.setattr(vp, '_snapshot_presets_root', lambda: root / 'no_overrides')
    monkeypatch.setattr(vp, '_PRESETS', {selected: [vp._custom_preset()] for selected in vp.MODES})
    for name in ('_PRESET_SOURCE_PATHS', '_PRESET_SOURCE_SLOTS', '_LOADED_SOURCE_PATHS', '_LOADED_FOLDER_STATE'):
        monkeypatch.setattr(vp, name, {selected: type(value)() for selected, value in getattr(vp, name).items()})
    monkeypatch.setattr(indices, '_REPORTED', set())
    yield root
    saved, _SAVED[:] = {path.relative_to(root) for path in _SAVED}, []
    after = {path.relative_to(root): path.read_bytes() for path in root.rglob('*.json')}
    assert after.keys() == before.keys()
    assert {path for path in before if before[path] != after[path]} <= saved


@pytest.fixture
def manager(qt_app, tmp_path, preset_root):
    from core.settings import SettingsManager
    from tests._display_manager_doubles import bare_display_manager, visualizer_owner_double
    settings = SettingsManager(application=f"CameraHome_{uuid.uuid4().hex}", storage_base_dir=tmp_path / "profile")
    manager = bare_display_manager(settings_manager=settings)
    manager.visualizer_edit_frame.refresh = lambda *a: None
    manager.context_menus.refresh_all = lambda: None
    manager.visualizer_view.can_orbit = lambda: True

    def own(mode_id, preset_index):
        from widgets.spotify_visualizer.presentation_state import install_default_presentation_state
        from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
        widgets = settings.get_widgets_map()
        widgets["spotify_visualizer"].update({"enabled": True, "mode": mode_id, f"preset_{mode_id}": preset_index})
        settings.set_widgets_map(widgets)
        controller = VisualizerRuntimeController(runtime_generation=0, initial_mode=mode_id,
                                                 engine_factory=lambda _n: None)
        install_default_presentation_state(controller.presentation_state)
        admit_double(manager, visualizer_owner_double(controller), manager.visualizer_admission.display)
        return controller
    manager.own = own
    return manager


def _flat(camera: dict) -> dict:
    """pytest.approx compares flat mappings only: the eye offset's axes become their own entries."""
    out = {}
    for key, value in camera.items():
        if isinstance(value, (list, tuple)):
            out.update({f"{key}[{i}]": float(v) for i, v in enumerate(value)})
        else:
            out[key] = float(value)
    return out


def _close(camera: dict):
    """Saved settings keep six decimals and the eye is re-admitted on apply: equal to well under any visible step."""
    return pytest.approx(_flat(camera), abs=1e-5)


def _curated_slot(mode: str) -> int:
    assert vp.get_custom_preset_index(mode) == 2
    presets = vp.get_presets(mode)
    assert len(presets) == 3 and presets[-1].is_custom
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    for index, (name, expected) in enumerate(zip(('near', 'far'), _authored_cameras(mode))):
        path = vp.get_preset_file_path(mode, index)
        assert path is not None and path.parent == vp._presets_root() / mode
        assert path.name == f'preset_{index + 1}_{name}.json'
        assert presets[index].starting_view == {key: expected[key] for key in pose_keys}
        assert {key: presets[index].settings[key] for key in expected if key not in pose_keys} == {
            key: expected[key] for key in expected if key not in pose_keys}
    return 0


def _between(low: float, high: float, current: float) -> float:
    """A value inside [low, high] well away from ``current``."""
    a, b = low + 0.3 * (high - low), low + 0.7 * (high - low)
    return a if abs(a - current) > abs(b - current) else b


def _moved_camera(mode: str, home: dict) -> dict:
    """A different, admitted camera: every pose leaf and, for a framed camera, the lens and the eye offset."""
    from core.settings.framed_camera import admit_camera_parameters, spec_for_mode
    from core.settings.visualizer_mode_settings import require_mode_settings
    settings = require_mode_settings(mode)
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    moved = {}
    for key in pose_keys:
        control = settings.control(key)
        moved[key] = float(control.admit(_between(control.low, control.high, float(home[key])), home[key]))
    spec = spec_for_mode(mode)
    if spec is not None:
        fov = spec.key("camera_fov")
        # Lens values pass the mode's own controls, as every Settings/Studio save does.
        moved[fov] = float(settings.control(fov).admit(_between(*spec.fov_range, float(home[fov])), home[fov]))
        position = spec.key("camera_position")
        requested = [float(v) + d for v, d in zip(home[position], (0.11, -0.07, 0.05))]
        context = {spec.key(s): moved.get(spec.key(s), home.get(spec.key(s))) for s in ("turn", "tilt")}
        from core.settings.default_contract import require_canonical_default
        values = {key: require_canonical_default("widgets.spotify_visualizer." + key) for key in spec.input_keys}
        values.update(home)
        values.update(moved)
        values.update(context)
        values[position] = requested
        admitted = settings.control(position).admit(list(admit_camera_parameters(spec, values)), home[position])
        moved[position] = [float(v) for v in admitted]
    assert all(moved[key] != home[key] for key in moved), f"{mode}: the saved camera must differ from the home"
    return moved


def _save_into_preset(mode: str, index: int, camera: dict) -> None:
    """The Studio's Save To Preset write (``SettingsLink._write_preset``): lens as settings, pose as starting_view."""
    _SAVED.append(vp.get_preset_file_path(mode, index))
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    changes = {key: value for key, value in camera.items() if key not in pose_keys}
    preset_file.save_changes_to_preset(mode, index, changes,
                                       starting_view={key: camera[key] for key in pose_keys})


def _live_camera(controller, mode: str, keys) -> dict:
    from widgets.spotify_visualizer.view_orbit import view_pose_values
    state = controller.presentation_state
    pose = view_pose_values(state, mode)
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    out = {}
    for key in keys:
        value = pose[key] if key in pose_keys else getattr(state, "_" + key)
        out[key] = float(value) if isinstance(value, (int, float)) else [float(v) for v in value]
    return out


@pytest.mark.parametrize("mode", ORBITING)
def test_reset_camera_returns_to_the_camera_saved_into_the_preset(manager, mode):
    from core.settings.framed_camera import home_view
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    index = _curated_slot(mode)
    saved = _moved_camera(mode, home_view(mode, index))
    _save_into_preset(mode, index, saved)
    assert _flat(home_view(mode, index)) == _close((saved)), f"{mode}: the home is not the record the save wrote"

    controller = manager.own(mode, index)
    elsewhere = _moved_camera(mode, saved)              # the viewer flies away from the saved camera
    apply_presentation_vis_mode_kwargs(controller.presentation_state, elsewhere)
    assert _flat(_live_camera(controller, mode, saved)) != _close((saved))
    manager.visualizer_view.reset()
    assert _flat(_live_camera(controller, mode, saved)) == _close((saved)), \
        f"{mode}: Reset Camera did not return to the camera saved into the preset"
    persisted = manager.settings_manager.get("widgets.spotify_visualizer")
    assert _flat({key: persisted[key] for key in saved}) == _close((saved)), f"{mode}: reset persisted another camera"


@pytest.mark.parametrize("mode", ORBITING)
def test_selecting_the_preset_seeds_the_same_home_as_reset(preset_root, mode):
    from core.settings.framed_camera import home_view
    index = _curated_slot(mode)
    saved = _moved_camera(mode, home_view(mode, index))
    _save_into_preset(mode, index, saved)
    seeded = vp.apply_preset_starting_view(mode, index, {})
    assert _flat({key: seeded[key] for key in saved}) == _close((saved)), \
        f"{mode}: preset selection seeds another camera than its home"


@pytest.mark.parametrize("mode", ORBITING)
def test_custom_home_is_the_canonical_camera_until_one_is_saved(preset_root, mode):
    from core.settings.default_contract import require_canonical_default
    from core.settings.framed_camera import home_view
    home = home_view(mode, vp.get_custom_preset_index(mode))
    canonical = {key: require_canonical_default("widgets.spotify_visualizer." + key) for key in home}
    assert _flat(home) == _close((canonical))


def _custom_with_a_saved_camera(manager, mode):
    """Custom running with its own lens, a camera saved for it, and the live view flown somewhere else since."""
    from core.settings.framed_camera import home_view
    from core.settings.visualizer_view_orbit import custom_home_record
    custom = vp.get_custom_preset_index(mode)
    settings = manager.settings_manager
    controller = manager.own(mode, custom)
    saved = _moved_camera(mode, home_view(mode, custom))
    settings.write_visualizer_view(mode, saved)
    section = settings.get("widgets.spotify_visualizer")
    entry = vp.custom_slot_entry(mode, vp.build_normalized_custom_snapshot(mode, section),
                                 home=custom_home_record(mode, saved))
    settings.set(vp.VISUALIZER_CUSTOM_STORAGE_KEY, {mode: entry})
    flown = {key: value for key, value in home_view(mode, custom).items()
             if spec_for_mode(mode) is None or key != spec_for_mode(mode).key("camera_fov")}
    settings.write_visualizer_view(mode, flown)
    return controller, saved


@pytest.mark.parametrize("mode", ORBITING)
def test_custom_returns_to_the_camera_saved_for_it(manager, mode):
    """Operator, 17 Dec: after saving Custom's camera in the Studio, Reset Camera on the card went to the mode's
    factory view and wrote the factory lens over Custom's own."""
    controller, saved = _custom_with_a_saved_camera(manager, mode)
    manager.visualizer_view.reset()
    assert _flat(_live_camera(controller, mode, saved)) == _close(saved)
    stored = manager.settings_manager.get("widgets.spotify_visualizer")
    assert _flat({key: stored[key] for key in saved}) == _close(saved)


@pytest.mark.parametrize("mode", ORBITING)
def test_stepping_away_from_custom_and_back_shows_its_saved_camera(manager, mode):
    from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
    _controller, saved = _custom_with_a_saved_camera(manager, mode)
    settings = manager.settings_manager
    step = None
    for direction in (1, -1):
        step = resolve_next_visualizer_runtime_preset(
            settings.get("widgets.spotify_visualizer") if step is None else step.visualizer_config,
            settings.get(vp.VISUALIZER_CUSTOM_STORAGE_KEY) if step is None else step.custom_presets,
            mode=mode, direction=direction)
    assert step.target_index == vp.get_custom_preset_index(mode)
    assert _flat({key: step.visualizer_config[key] for key in saved}) == _close(saved)


@pytest.mark.parametrize("mode", ORBITING)
def test_the_in_saver_save_writes_the_flown_camera_and_leaves_the_home(manager, mode):
    """A finished gesture saves what it moves (pose and eye offset; the lens is never a gesture's) into the live view,
    never into the curated preset, and Reset still returns to the preset's home."""
    from core.settings.framed_camera import home_view
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    index = _curated_slot(mode)
    home = home_view(mode, index)
    controller = manager.own(mode, index)
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    spec = spec_for_mode(mode)
    flown = {key: value for key, value in _moved_camera(mode, home).items()
             if key in pose_keys or spec is not None and key == spec.key("camera_position")}
    apply_presentation_vis_mode_kwargs(controller.presentation_state, flown)
    manager.visualizer_view._unsaved = (manager.visualizer_admission.visualizer, mode, {key: flown[key] for key in pose_keys})
    manager.visualizer_view.save(settle_motion=False)
    persisted = manager.settings_manager.get("widgets.spotify_visualizer")
    assert _flat({key: persisted[key] for key in flown}) == _close((_live_camera(controller, mode, flown))), \
        f"{mode}: the in-saver save left part of the flown camera unsaved"
    assert _flat(home_view(mode, index)) == _close((home)), f"{mode}: a gesture moved the preset's home"
    manager.visualizer_view.reset()
    assert _flat(_live_camera(controller, mode, home)) == _close((home))


@pytest.mark.parametrize("mode", ORBITING)
def test_a_camera_save_and_reset_write_the_view_and_refresh_no_context_menu(manager, mode):
    """The context menu reads no camera value and builds its rows when opened, so neither gesture rebuilds it
    (Settings_Bucket_Persistence_Contract, scoped camera saves: 1.6-2.5 ms of each gesture under game60). Both are
    seen to write first, so a gesture that returned early cannot pass."""
    from core.settings.framed_camera import home_view
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    refreshed = []
    manager.context_menus.refresh_all = lambda: refreshed.append(True)
    writes = []
    write = manager.visualizer_view.store
    manager.visualizer_view.store = lambda *args: writes.append(args[0]) or write(*args)
    custom = vp.get_custom_preset_index(mode)      # Custom: no authored preset is read (presets are mutable)
    controller = manager.own(mode, custom)
    pose_keys = set(get_visualizer_view_pose_keys(mode))
    flown = {key: value for key, value in _moved_camera(mode, home_view(mode, custom)).items() if key in pose_keys}
    apply_presentation_vis_mode_kwargs(controller.presentation_state, flown)
    manager.visualizer_view._unsaved = (manager.visualizer_admission.visualizer, mode, flown)
    manager.visualizer_view.save(settle_motion=False)
    manager.visualizer_view.reset()
    assert writes == [mode, mode], f"{mode}: the save and the reset each write the view once"
    assert refreshed == [], f"{mode}: a camera gesture rebuilt the context menus"


FRAMED = tuple(mode for mode in ORBITING if spec_for_mode(mode) is not None)


@pytest.mark.parametrize("mode", FRAMED)
def test_a_preset_saved_without_its_view_keeps_its_lens_but_no_eye_offset(preset_root, mode):
    """Save Preset As with "Include current camera view" off drops the starting view; the eye offset is relative to
    that view, so the home is the canonical pose and offset, and only the lens comes from the preset."""
    import json
    from core.settings.default_contract import require_canonical_default
    from core.settings.framed_camera import home_view
    spec = spec_for_mode(mode)
    index = _curated_slot(mode)
    saved = _moved_camera(mode, home_view(mode, index))
    _save_into_preset(mode, index, saved)
    path = vp.get_preset_file_path(mode, index)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload.pop("starting_view")
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    vp.reload_presets(mode)
    home = home_view(mode, index)
    canonical = {key: require_canonical_default("widgets.spotify_visualizer." + key) for key in home}
    fov = spec.key("camera_fov")
    assert home[fov] == pytest.approx(saved[fov]), f"{mode}: the preset's lens was dropped"
    canonical[fov] = saved[fov]
    assert _flat(home) == _close(canonical), f"{mode}: a view-less preset kept an eye offset from another view"


@pytest.mark.parametrize("mode", [d.mode_id for d in iter_visualizer_mode_descriptors()
                                  if d.view_orbit_settings and d.view_auto_rotate_settings])
def test_o_turns_the_view_and_its_stop_saves_where_it_turned_without_rearming(manager, mode, monkeypatch):
    """The O key's route (operator, 19 Dec): the view turns at once at the mode's Auto Rotate Speed; the second press
    stops it, saves the turned view once as a finished gesture does, and leaves no swivel armed (a stop stays
    stopped). Custom: no authored preset is read (presets are mutable)."""
    from engine import visualizer_view
    clock = [100.0]
    monkeypatch.setattr(visualizer_view, "authored_now", lambda: clock[0])
    writes = []
    write = manager.visualizer_view.store
    manager.visualizer_view.store = lambda *args: writes.append(dict(args[1])) or write(*args)
    controller = manager.own(mode, vp.get_custom_preset_index(mode))
    pres = controller.presentation_state
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
    turn_key = get_visualizer_mode_descriptor(mode).view_orbit_settings[0]
    before = float(getattr(pres, f"_{turn_key}"))
    manager.visualizer_view.toggle_auto_rotate()
    assert getattr(pres, "_view_orbit_auto_rotate") is not None and writes == []
    clock[0] = 103.0
    manager.visualizer_view.toggle_auto_rotate()
    turned = float(getattr(pres, f"_{turn_key}"))
    assert turned != pytest.approx(before), f"{mode}: three seconds of O left the view where it was"
    assert getattr(pres, "_view_orbit_auto_rotate") is None, f"{mode}: the stop re-armed the swivel"
    assert len(writes) == 1 and writes[0][turn_key] == pytest.approx(turned)
