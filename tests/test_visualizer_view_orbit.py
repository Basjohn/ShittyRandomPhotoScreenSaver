"""Live view orbiting for 3D freeform Visualizers: which modes offer it; held W/A/S/D turning at
a steady rate on the logical clock (whatever the OS key repeat does, several keys at once); Alt +
left drag in interaction mode, through the real display window and runtime relay; wrapping and
clamping; and saving: once, when orbiting stops, never per step; on a curated preset the view
moves the mode to Custom."""
from __future__ import annotations

import math
from copy import deepcopy
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent

from core.settings.default_contract import get_raw_default_settings
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_visualizer_mode_descriptor
from widgets.spotify_visualizer.view_orbit import (
    orbit_visualizer_view,
    view_orbit_settings,
    view_orbit_values,
    view_pose_values,
)

_DEFAULTS = get_raw_default_settings()["widgets"]["spotify_visualizer"]
_ORBITING = [mode for mode in VISUALIZER_MODE_IDS if view_orbit_settings(mode)]


def _key(kind, key, *, repeat=False):
    return QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier, "", repeat)


def _host():
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs

    from core.settings.scene3d_quality import resolve_visualizer_tier

    host = SimpleNamespace()
    # The activation adds the resolved 3D Detail tier beside the Visualizer section's values.
    apply_presentation_vis_mode_kwargs(
        host, {**dict(_DEFAULTS), "scene3d_detail": resolve_visualizer_tier(None, "extruded_spectrum")})
    return host


def test_only_3d_freeform_modes_orbit_through_their_own_view_settings():
    assert "extruded_spectrum" in _ORBITING
    for mode in VISUALIZER_MODE_IDS:
        keys = view_orbit_settings(mode)
        if not keys:
            continue
        descriptor = get_visualizer_mode_descriptor(mode)
        # Framed-camera modes orbit their physical camera over a planar card layout.
        assert descriptor.geometry_kind == "freeform_3d" or descriptor.framed_camera, mode
        assert descriptor.presentation_policy.shell_policy.value == (
            "card" if descriptor.scene_transform_settings else "frameless"), mode
        assert len(keys) == 2 and all(key.startswith(descriptor.setting_prefixes) for key in keys)
        assert all(key in _DEFAULTS for key in keys)


@pytest.mark.parametrize("mode", [mode for mode in _ORBITING if mode != "shockwave_grid"
                                  and get_visualizer_mode_descriptor(mode).view_orbit_turn_wraps])
def test_turn_goes_round_a_full_circle_and_tilt_stops_at_its_ends(mode):
    turn, tilt = view_orbit_settings(mode)
    turn_step, tilt_step = get_visualizer_mode_descriptor(mode).view_orbit_steps
    from core.settings.framed_camera import spec_for_mode
    from widgets.spotify_visualizer.config_applier import presentation_setting_range
    start, end = presentation_setting_range(turn)
    spec = spec_for_mode(mode)                                    # the range is one full circle, whatever its unit
    assert (end - start) * (abs(spec.yaw_span) if spec else math.pi) == pytest.approx(math.tau)
    host = _host()
    before = view_orbit_values(host, mode)
    after = orbit_visualizer_view(host, mode, 1, 0)
    assert after == view_orbit_values(host, mode)                 # the live state the capture reads
    assert after[turn] == pytest.approx((before[turn] + turn_step - start) % (end - start) + start)
    # Turning on and on goes round and comes back.
    steps = round((end - start) / turn_step)
    seen = [orbit_visualizer_view(host, mode, 1, 0)[turn] for _ in range(steps)]
    assert min(seen) < 0.9 * start and max(seen) > 0.9 * end and all(start <= value <= end for value in seen)
    assert seen[-1] == pytest.approx(after[turn], abs=1e-6)
    # Tilt stops at its ends.
    for _ in range(round(2.0 / tilt_step)):
        orbit_visualizer_view(host, mode, 0, 1)
    high = view_orbit_values(host, mode)[tilt]
    assert orbit_visualizer_view(host, mode, 0, 1)[tilt] == high
    for _ in range(round(2.0 / tilt_step)):
        orbit_visualizer_view(host, mode, 0, -1)
    low = view_orbit_values(host, mode)[tilt]
    assert low < high and orbit_visualizer_view(host, mode, 0, -1)[tilt] == low


def _neon_range(key):
    from widgets.spotify_visualizer.config_applier import presentation_setting_range
    return presentation_setting_range(key)


def _neon_pan_limit(scale, pan_x, pan_y):
    """The declared envelope at this zoom, inside the pan settings' own ranges."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
    from widgets.spotify_visualizer.view_orbit import bounded_scene_pan
    x, y = bounded_scene_pan(get_visualizer_mode_descriptor("shockwave_grid").scene_pan_envelope, scale, pan_x, pan_y)
    (lx, hx), (ly, hy) = _neon_range("shockwave_grid_scene_pan_x"), _neon_range("shockwave_grid_scene_pan_y")
    return max(lx, min(hx, x)), max(ly, min(hy, y))


def test_neon_lake_landscape_turn_tilt_are_bounded_for_drag_and_held_keys():
    from widgets.spotify_visualizer.view_orbit import (ViewOrbitMotion, orbit_motion_values)
    (turn_low, turn_high), (tilt_low, tilt_high) = _neon_range("shockwave_grid_turn"), _neon_range("shockwave_grid_tilt")
    host = _host()
    for _ in range(400):
        view = orbit_visualizer_view(host, "shockwave_grid", 1, 1)
    assert view["shockwave_grid_turn"] == pytest.approx(turn_high)   # a landscape saturates, never wraps
    assert view["shockwave_grid_tilt"] == pytest.approx(tilt_high)
    for _ in range(400):
        view = orbit_visualizer_view(host, "shockwave_grid", -1, -1)
    assert view["shockwave_grid_turn"] == pytest.approx(turn_low)
    assert view["shockwave_grid_tilt"] == pytest.approx(tilt_low)
    motion = ViewOrbitMotion("shockwave_grid", 0.0, 0.4, 1.0, -1.0, 10.0)
    assert orbit_motion_values(motion, 50.0) == {
        "shockwave_grid_turn": turn_high, "shockwave_grid_tilt": tilt_low}
    motion = ViewOrbitMotion("shockwave_grid", 0.0, 0.4, -1.0, 1.0, 10.0)
    assert orbit_motion_values(motion, 50.0) == {
        "shockwave_grid_turn": turn_low, "shockwave_grid_tilt": tilt_high}


def test_neon_lake_pan_bound_reapplies_on_zoom_and_configuration_reload():
    from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    host = _host()
    mode = "shockwave_grid"
    pose = transform_visualizer_scene(host, mode, {
        "shockwave_grid_scene_scale": 1.,
        "shockwave_grid_scene_pan_x": 2.0, "shockwave_grid_scene_pan_y": 2.0})
    expected = _neon_pan_limit(1., 2., 2.)
    assert (pose["shockwave_grid_scene_pan_x"], pose["shockwave_grid_scene_pan_y"]) == pytest.approx(expected)
    pose = transform_visualizer_scene(host, mode, {"shockwave_grid_scene_scale": 4.0})
    assert pose["shockwave_grid_scene_pan_y"] == pytest.approx(_neon_pan_limit(4., 0., expected[1])[1])
    apply_presentation_vis_mode_kwargs(host, {"shockwave_grid_scene_scale": 4.0,
                                             "shockwave_grid_scene_pan_y": -2.0})
    assert host._shockwave_grid_scene_pan_y == pytest.approx(_neon_pan_limit(4., 0., -2.)[1])


@pytest.mark.parametrize('scale',[.25,.65,1.,1.90333,4.])
def test_neon_sky_framing_is_reachable_but_pan_and_orbit_remain_bounded(scale):
    from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
    host=_host()
    sky=transform_visualizer_scene(host,'shockwave_grid',{
        'shockwave_grid_scene_scale':scale,'shockwave_grid_scene_pan_x':100.,
        'shockwave_grid_scene_pan_y':100.})
    assert (sky['shockwave_grid_scene_pan_x'],sky['shockwave_grid_scene_pan_y'])==pytest.approx(
        _neon_pan_limit(scale,100.,100.))
    ground=transform_visualizer_scene(host,'shockwave_grid',{'shockwave_grid_scene_pan_y':-100.})
    assert ground['shockwave_grid_scene_pan_y']==pytest.approx(_neon_pan_limit(scale,0.,-100.)[1])
    # Raising the eye (sky) and lowering it (ground) both remain reachable and bounded.
    assert ground['shockwave_grid_scene_pan_y'] < 0. < sky['shockwave_grid_scene_pan_y']


def test_neon_run_tail_camera_can_pan_higher_without_changing_rotation_or_zoom():
    from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
    host=_host()
    initial={'shockwave_grid_scene_scale':1.90333,'shockwave_grid_scene_pan_x':-.0114366764,
             'shockwave_grid_scene_pan_y':.0774006}
    transform_visualizer_scene(host,'shockwave_grid',initial)
    original=view_pose_values(host,'shockwave_grid')
    moved=transform_visualizer_scene(host,'shockwave_grid',{'shockwave_grid_scene_pan_y':.65})
    assert moved['shockwave_grid_scene_pan_y']==pytest.approx(.65)
    for key,value in original.items():
        if key!='shockwave_grid_scene_pan_y':
            assert moved[key]==value


def test_a_mode_without_a_view_ignores_orbiting():
    host = _host()
    snapshot = dict(vars(host))
    assert orbit_visualizer_view(host, "spectrum", 1, 1) == {}
    assert vars(host) == snapshot


def _owner():
    from rendering.runtime_input import RuntimeInputOwner

    owner = RuntimeInputOwner()
    steps, finished, exits = [], [], []
    owner.view_orbit_rates_changed.connect(lambda turn, tilt: steps.append((turn, tilt)))
    owner.view_orbit_finished.connect(lambda: finished.append(True))
    owner.exit_requested.connect(lambda: exits.append(True))
    return owner, steps, finished, exits


def test_wasd_orbit_only_when_a_3d_visualizer_is_shown_and_s_no_longer_opens_settings(qt_app):
    owner, steps, finished, exits = _owner()
    assert not hasattr(owner, "settings_requested")
    assert owner.handle_key_press(_key(QEvent.Type.KeyPress, Qt.Key.Key_W)) is True
    assert steps == [] and exits == [True]                        # no 3D view: any key exits, as before

    owner, steps, finished, exits = _owner()
    owner.set_view_orbit_enabled(True)
    for key in (Qt.Key.Key_W, Qt.Key.Key_A, Qt.Key.Key_S, Qt.Key.Key_D):
        assert owner.handle_key_press(_key(QEvent.Type.KeyPress, key)) is True
        assert owner.handle_key_release(_key(QEvent.Type.KeyRelease, key)) is True
    # Each press starts that key's direction, each release stops it.
    assert steps == [(0, 1), (0, 0), (1, 0), (0, 0), (0, -1), (0, 0), (-1, 0), (0, 0)]
    assert finished == [True] * 4 and exits == []


def test_held_keys_turn_together_and_finish_once_whatever_the_key_repeat_does(qt_app):
    owner, steps, finished, _exits = _owner()
    owner.set_view_orbit_enabled(True)
    owner.handle_key_press(_key(QEvent.Type.KeyPress, Qt.Key.Key_W))
    for _ in range(10):                                           # key repeat: release/press pairs
        owner.handle_key_release(_key(QEvent.Type.KeyRelease, Qt.Key.Key_W, repeat=True))
        owner.handle_key_press(_key(QEvent.Type.KeyPress, Qt.Key.Key_W, repeat=True))
    assert steps == [(0, 1)]                                      # repeat changes nothing
    # The OS stops repeating W once D is pressed; both still turn the view, and releasing D
    # leaves W turning it (the "stuck" orbit of OS-repeat stepping).
    owner.handle_key_press(_key(QEvent.Type.KeyPress, Qt.Key.Key_D))
    owner.handle_key_release(_key(QEvent.Type.KeyRelease, Qt.Key.Key_D))
    assert steps == [(0, 1), (-1, 1), (0, 1)] and finished == []
    owner.handle_key_release(_key(QEvent.Type.KeyRelease, Qt.Key.Key_W))
    assert steps[-1] == (0, 0) and finished == [True]
    # Losing the 3D view mid-orbit (mode change, retirement) ends the orbit too.
    owner.handle_key_press(_key(QEvent.Type.KeyPress, Qt.Key.Key_A))
    owner.set_view_orbit_enabled(False)
    assert finished == [True, True]


class _Settings:
    def __init__(self, section):
        from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

        self.values = {"widgets.spotify_visualizer": section, VISUALIZER_CUSTOM_STORAGE_KEY: {}}
        self.writes = []

    def get(self, key, default=None):
        return deepcopy(self.values.get(key, default))

    def write_visualizer_view(self, mode, values):
        """The live view's one write: only the view's keys, never the Custom cache."""
        from core.settings.visualizer_view_orbit import canonical_visualizer_view
        stored = canonical_visualizer_view(mode, values)
        self.writes.append((mode, deepcopy(stored)))
        self.values["widgets.spotify_visualizer"].update(deepcopy(stored))
        return deepcopy(stored)


def _manager(section, mode="extruded_spectrum"):
    from tests._display_manager_doubles import bare_display_manager, visualizer_owner_double

    controller = SimpleNamespace(mode_id=mode, presentation_state=_host())
    return bare_display_manager(
        _quick_visualizer_owner=visualizer_owner_double(controller),
        _quick_view_orbit_pending=None,
        settings_manager=_Settings(section),
        _widgets_config_snapshot={},
        _refresh_all_quick_context_menus=lambda: None,
        _refresh_quick_visualizer_edit_content_envelope=lambda: None,
    )


def test_held_keys_turn_the_view_on_the_logical_clock_and_settle_when_released():
    from widgets.spotify_visualizer.view_orbit import (
        VIEW_ORBIT_STEPS_PER_SECOND,
        apply_view_orbit_motion,
        set_view_orbit_rates,
        stop_view_orbit_motion,
    )

    mode = "extruded_spectrum"
    turn, tilt = view_orbit_settings(mode)
    turn_step, _tilt_step = get_visualizer_mode_descriptor(mode).view_orbit_steps
    host = _host()
    start = view_orbit_values(host, mode)
    set_view_orbit_rates(host, mode, 1.0, 0.0, now=100.0)
    rate = turn_step * VIEW_ORBIT_STEPS_PER_SECOND
    # The capture (logical thread) sees the view its own frame time has reached; nothing is written.
    for now in (100.0, 100.5, 101.0):
        seen = apply_view_orbit_motion(host, mode, dict(start), now)
        assert seen[turn] == pytest.approx((start[turn] + rate * (now - 100.0) + 1.0) % 2.0 - 1.0)
        assert seen[tilt] == pytest.approx(start[tilt])
    assert view_orbit_values(host, mode) == start                 # settings untouched while held
    # The production capture reads its parameters through the same evaluation at its frame time.
    from widgets.spotify_visualizer.config_applier import extruded_spectrum_parameters

    captured = extruded_spectrum_parameters(host, 101.0)
    assert captured[turn] == pytest.approx(apply_view_orbit_motion(host, mode, dict(start), 101.0)[turn])
    assert captured[turn] != pytest.approx(start[turn])
    settled = stop_view_orbit_motion(host, now=101.0)
    assert settled[0] == mode and view_orbit_values(host, mode) == pytest.approx(settled[1])
    assert apply_view_orbit_motion(host, mode, {"x": 1}, 999.0) == {"x": 1}   # no motion any more
    assert stop_view_orbit_motion(host, now=102.0) is None


def test_the_view_is_saved_once_when_orbiting_stops_never_per_step():
    from core.settings.visualizer_presets import get_custom_preset_index
    from engine.display_manager import DisplayManager

    section = {**deepcopy(_DEFAULTS), "mode": "extruded_spectrum",
               "preset_extruded_spectrum": get_custom_preset_index("extruded_spectrum")}
    manager = _manager(section)
    for _ in range(30):
        DisplayManager._orbit_quick_visualizer_view(manager, 0.5, 0.25)    # a drag's steps
    DisplayManager._set_quick_view_orbit_rates(manager, 1.0, 0.0)          # then a held key
    assert manager.settings_manager.writes == []                  # live only while orbiting
    DisplayManager._persist_quick_visualizer_view(manager)
    DisplayManager._persist_quick_visualizer_view(manager)        # a second release saves nothing
    assert len(manager.settings_manager.writes) == 1
    mode, saved = manager.settings_manager.writes[0]
    live = view_orbit_values(manager._quick_visualizer_owner.controller.presentation_state, "extruded_spectrum")
    assert {key: saved[key] for key in live} == pytest.approx(live)
    assert mode == "extruded_spectrum"


def test_orbiting_a_curated_preset_preserves_preset_and_updates_only_persistent_view():
    from core.settings.visualizer_presets import get_custom_preset_index, get_presets
    from core.settings.visualizer_view_orbit import resolve_visualizer_view_orbit

    mode = "extruded_spectrum"
    turn, tilt = view_orbit_settings(mode)
    preset = next(p for p in get_presets(mode) if not p.is_custom and p.settings)
    index = get_presets(mode).index(preset)
    section = {**deepcopy(_DEFAULTS), "mode": "bubble", f"preset_{mode}": index}
    original = deepcopy(section)
    config, cache = resolve_visualizer_view_orbit(section, {}, mode=mode, values={turn: .42, tilt: .13})
    assert section == original
    assert config["mode"] == "bubble"
    assert config[f"preset_{mode}"] == index  # camera gestures never choose Custom
    assert (config[turn], config[tilt]) == (.42, .13)
    assert {key: value for key, value in config.items() if key not in (turn, tilt)} == {
        key: value for key, value in original.items() if key not in (turn, tilt)}
    assert cache == {}
    config, cache = resolve_visualizer_view_orbit(
        {**original, f"preset_{mode}": get_custom_preset_index(mode)}, {},
        mode=mode, values={turn: -.3, tilt: .9})
    assert config[f"preset_{mode}"] == get_custom_preset_index(mode)
    assert (config[turn], config[tilt]) == (-.3, .9) and cache == {}

def test_saving_an_orbit_normalizes_only_the_snapshot_it_replaces(tmp_path, monkeypatch, qt_app):
    """A finished orbit is saved on the GUI thread between frames, so it must stay cheap: only the
    orbited mode's Custom snapshot is (re)built, every other stored snapshot passes through as it
    is (normalizing each one built a whole settings model, ~50 ms a save: a visible jump). What
    is persisted is exactly what normalizing everything would have persisted."""
    import core.settings.visualizer_presets as presets
    from core.settings.settings_manager import SettingsManager
    from core.settings.visualizer_presets import (
        VISUALIZER_CUSTOM_STORAGE_KEY,
        build_normalized_custom_snapshot,
        get_custom_preset_index,
        get_presets,
        normalize_visualizer_custom_snapshot_cache,
    )
    from core.settings.visualizer_view_orbit import resolve_visualizer_view_orbit

    mode = "extruded_spectrum"
    turn, tilt = view_orbit_settings(mode)
    settings = SettingsManager(application="orbit_save_test", storage_base_dir=tmp_path)
    stored = {other: build_normalized_custom_snapshot(other, {**deepcopy(_DEFAULTS), "mode": other})
              for other in VISUALIZER_MODE_IDS}
    curated = next(index for index, p in enumerate(get_presets(mode)) if not p.is_custom and p.settings)
    for index, values in ((get_custom_preset_index(mode), {turn: -0.3, tilt: 0.2}),
                          (curated, {turn: 0.42, tilt: 0.13})):
        section = {**deepcopy(_DEFAULTS), "mode": mode, f"preset_{mode}": index}
        settings.replace_visualizer_runtime_preset_state(section, stored)
        normalized = []
        real = presets.normalize_visualizer_mode_payload
        monkeypatch.setattr(presets, "normalize_visualizer_mode_payload",
                            lambda key, payload: normalized.append(key) or real(key, payload))
        config, cache = resolve_visualizer_view_orbit(settings.get("widgets.spotify_visualizer"),
                                                      settings.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}),
                                                      mode=mode, values=values)
        settings.replace_visualizer_runtime_preset_state(config, cache)
        monkeypatch.undo()
        assert set(normalized) <= {mode}                         # never the modes it left alone
        assert len(normalized) <= 2                               # built once, checked once
        persisted = settings.get(VISUALIZER_CUSTOM_STORAGE_KEY, {})
        assert persisted == normalize_visualizer_custom_snapshot_cache(cache)
        assert {key: persisted[key] for key in stored if key != mode} == {
            key: value for key, value in stored.items() if key != mode}


def test_canonical_defaults_are_never_handed_out_mutable():
    """Default lookups are cached per key; a caller mutating what it got must not change the next."""
    from core.settings.default_contract import require_canonical_default

    key = "widgets.spotify_visualizer.spectrum_shape_nodes"
    first = require_canonical_default(key)
    assert isinstance(first, list) and first
    first.clear()
    assert require_canonical_default(key) and require_canonical_default(key) is not first


def _mouse(kind, x, y, *, button=Qt.MouseButton.LeftButton, alt=True):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMouseEvent

    modifiers = Qt.KeyboardModifier.AltModifier if alt else Qt.KeyboardModifier.NoModifier
    buttons = button if kind != QEvent.Type.MouseButtonRelease else Qt.MouseButton.NoButton
    return QMouseEvent(kind, QPointF(x, y), QPointF(x, y), button, buttons, modifiers)


def _quick_owner(*, interaction=True, on_visualizer=lambda point: point.x() < 500):
    from rendering.quick.input_controller import QuickInputController
    from rendering.runtime_input import clear_runtime_pointer_input_suppression

    clear_runtime_pointer_input_suppression()
    owner = QuickInputController(screen_index=0, runtime_generation=1, interaction_mode_enabled=interaction)
    steps, finished, exits = [], [], []
    owner.view_orbit_requested.connect(lambda turn, tilt: steps.append((turn, tilt)))
    owner.view_orbit_finished.connect(lambda: finished.append(True))
    owner.exit_requested.connect(lambda: exits.append(True))
    owner.set_view_orbit_enabled(True)
    owner.set_view_orbit_hit_test(on_visualizer)
    return owner, steps, finished, exits


def test_alt_drag_on_the_visualizer_orbits_it_in_interaction_mode(qt_app):
    owner, steps, finished, exits = _quick_owner()
    assert owner.handle_mouse_press(_mouse(QEvent.Type.MouseButtonPress, 100, 100)) is True
    assert owner.passive_mouse_move_requires_routing                 # routed even in interaction mode
    owner.handle_mouse_move(_mouse(QEvent.Type.MouseMove, 108, 100))  # right: the scene turns toward it
    owner.handle_mouse_move(_mouse(QEvent.Type.MouseMove, 108, 96))   # up: the camera lowers
    step = owner.VIEW_ORBIT_DRAG_PIXELS_PER_STEP
    assert steps == [(8 / step, 0.0), (0.0, -4 / step)] and finished == []
    assert owner.handle_mouse_release(_mouse(QEvent.Type.MouseButtonRelease, 108, 96)) is True
    assert finished == [True] and exits == []
    assert not owner.passive_mouse_move_requires_routing             # back to interaction routing
    owner.deleteLater()


def test_alt_drag_needs_interaction_alt_and_the_visualizer_under_the_pointer(qt_app):
    for kwargs, event in ((dict(), _mouse(QEvent.Type.MouseButtonPress, 700, 100)),        # off the Visualizer
                          (dict(), _mouse(QEvent.Type.MouseButtonPress, 100, 100, alt=False)),
                          (dict(), _mouse(QEvent.Type.MouseButtonPress, 100, 100,
                                          button=Qt.MouseButton.RightButton))):
        owner, steps, finished, exits = _quick_owner(**kwargs)
        handled = owner.handle_mouse_press(event)
        if event.button() == Qt.MouseButton.LeftButton:
            assert handled is False                                 # the widgets get it as before
        owner.handle_mouse_move(_mouse(QEvent.Type.MouseMove, 150, 120))
        assert steps == [] and finished == []
        owner.deleteLater()
    # Outside interaction mode a click still exits, Alt or not.
    owner, steps, _finished, exits = _quick_owner(interaction=False)
    owner.handle_mouse_press(_mouse(QEvent.Type.MouseButtonPress, 100, 100))
    assert steps == [] and exits == [True]
    owner.deleteLater()


def test_orbiting_finishes_once_after_both_keys_and_drag_end_and_retirement_drops_the_drag(qt_app):
    owner, steps, finished, _exits = _quick_owner()
    owner.handle_key_press(_key(QEvent.Type.KeyPress, Qt.Key.Key_W))
    owner.handle_mouse_press(_mouse(QEvent.Type.MouseButtonPress, 100, 100))
    owner.handle_key_release(_key(QEvent.Type.KeyRelease, Qt.Key.Key_W))
    assert finished == []                                            # still dragging
    owner.handle_mouse_release(_mouse(QEvent.Type.MouseButtonRelease, 100, 100))
    assert finished == [True]
    owner.handle_mouse_press(_mouse(QEvent.Type.MouseButtonPress, 100, 100))
    owner.set_view_orbit_hit_test(None)                              # the display's runtime retires
    assert not owner.passive_mouse_move_requires_routing
    owner.handle_mouse_move(_mouse(QEvent.Type.MouseMove, 140, 100))
    assert steps == []                                               # the drag is gone
    owner.deleteLater()


def test_alt_drag_through_the_real_display_window_reaches_the_runtime_in_fractions(qt_app):
    """The production seam: window events -> input owner -> QuickDisplayRuntime relay. A drag's
    steps are fractions of a step per mouse move; the relay must carry them (an int signature
    once truncated every one to zero, so dragging did nothing)."""
    from PySide6.QtCore import QPointF

    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.state import QuickWindowPolicy
    from rendering.runtime_input import clear_runtime_pointer_input_suppression

    clear_runtime_pointer_input_suppression()
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(screen_index=0, runtime_generation=31, screen=qt_app.primaryScreen(),
                                  scene_factory=factory,
                                  window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
                                  interaction_mode_enabled=True)
    steps, rates, finished = [], [], []
    runtime.view_orbit_requested.connect(lambda turn, tilt: steps.append((turn, tilt)))
    runtime.view_orbit_rates_changed.connect(lambda turn, tilt: rates.append((turn, tilt)))
    runtime.view_orbit_finished.connect(lambda: finished.append(True))
    controller = runtime.input_controller
    try:
        # The runtime lends its own scene's Visualizer hit test (no Visualizer here: it says no).
        assert controller._view_orbit_hit_test == runtime.scene_controller.visualizer_contains_scene_position
        assert not controller._view_orbit_hit_test(QPointF(10.0, 10.0))
        controller.set_view_orbit_enabled(True)
        controller.set_view_orbit_hit_test(lambda point: True)    # stand in for a shown Visualizer
        window = runtime.window
        window.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress, 100, 100))
        window.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, 102, 101))
        window.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, 103, 101))
        window.mouseReleaseEvent(_mouse(QEvent.Type.MouseButtonRelease, 103, 101))
        step = controller.VIEW_ORBIT_DRAG_PIXELS_PER_STEP
        assert steps == [pytest.approx((2 / step, 1 / step)), pytest.approx((1 / step, 0.0))]
        assert finished == [True]
        window.keyPressEvent(_key(QEvent.Type.KeyPress, Qt.Key.Key_A))
        window.keyReleaseEvent(_key(QEvent.Type.KeyRelease, Qt.Key.Key_A))
        assert rates == [(1.0, 0.0), (0.0, 0.0)] and finished == [True, True]
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()
    assert controller._view_orbit_hit_test is None                # retirement dropped the scene's test


def test_sphere_drag_inertia_uses_existing_capture_clock_then_matches_saved_endpoint():
    from widgets.spotify_visualizer.view_orbit import (
        VIEW_ORBIT_INERTIA_SECONDS, release_view_orbit_inertia, view_orbit_values,
    )
    host = _host()
    original = view_orbit_values(host, 'sphere', 100.0)
    # Drag right, let go. The endpoint is written once, but presentation glides
    # toward it on the same clock Sphere already uses for its base spin.
    orbit_visualizer_view(host, 'sphere', 1.0, 0.0, 100.0)
    orbit_visualizer_view(host, 'sphere', 1.0, 0.0, 100.016)
    at_release = view_orbit_values(host, 'sphere', 100.03)
    endpoint = release_view_orbit_inertia(host, "sphere", 100.03)
    assert endpoint is not None
    assert endpoint['sphere_turn'] != pytest.approx(at_release['sphere_turn'])
    assert view_orbit_values(host, 'sphere', 100.03) == pytest.approx(at_release)
    mid = view_orbit_values(host, 'sphere', 100.03 + VIEW_ORBIT_INERTIA_SECONDS / 2)
    assert mid['sphere_turn'] != pytest.approx(at_release['sphere_turn'])
    assert mid['sphere_turn'] != pytest.approx(endpoint['sphere_turn'])
    assert view_orbit_values(host, 'sphere', 100.03 + VIEW_ORBIT_INERTIA_SECONDS) == pytest.approx(endpoint)
    assert view_orbit_values(host, 'sphere', 200.0) == pytest.approx(endpoint)
    assert view_orbit_values(host, 'sphere') == pytest.approx(endpoint)  # persisted pose matches
    assert release_view_orbit_inertia(host, "sphere", 200.0) is None


def test_sphere_inertia_expired_or_new_drag_does_not_snap_to_old_pose():
    from widgets.spotify_visualizer.view_orbit import release_view_orbit_inertia
    host = _host()
    orbit_visualizer_view(host, 'sphere', 2.0, 0.0, 50.0)
    assert release_view_orbit_inertia(host, "sphere", 51.0) is None  # stale drag has no inertia
    orbit_visualizer_view(host, 'sphere', -2.0, 0.0, 52.0)
    endpoint = release_view_orbit_inertia(host, "sphere", 52.01)
    assert endpoint is not None
    moving = view_orbit_values(host, 'sphere', 52.15)
    after = orbit_visualizer_view(host, 'sphere', 0.5, 0.0, 52.15)
    assert after['sphere_turn'] == pytest.approx((moving['sphere_turn'] + get_visualizer_mode_descriptor('sphere').view_orbit_steps[0] * 0.5 + 1) % 2 - 1)
    assert release_view_orbit_inertia(host, "sphere", 53.1) is None


def test_sphere_inertia_cleared_when_preset_rebases_without_held_keys():
    from widgets.spotify_visualizer.view_orbit import (
        OrbitDragVelocity, OrbitInertia, rebase_view_orbit_motion,
    )
    from types import SimpleNamespace
    host = SimpleNamespace(_view_orbit_motion=None, _view_orbit_drag_velocity=OrbitDragVelocity('sphere', 4.0, .1, .1),
                           _view_orbit_inertia=OrbitInertia('sphere', 4.0, .9, 0.0, .0, .1, .1))
    rebase_view_orbit_motion(host, 4.1)
    assert host._view_orbit_drag_velocity is None
    assert host._view_orbit_inertia is None


def test_framed_orbit_settlement_preserves_the_complete_internal_pose():
    from engine.display_manager import DisplayManager
    from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
    from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys
    mode = 'shockwave_grid'
    section = {**deepcopy(_DEFAULTS), 'mode': mode}
    manager = _manager(section, mode)
    transform_visualizer_scene(manager._quick_visualizer_owner.controller.presentation_state, mode, {
        'shockwave_grid_scene_scale': 1.7, 'shockwave_grid_scene_pan_x': .4, 'shockwave_grid_scene_pan_y': -.3,
    })
    DisplayManager._orbit_quick_visualizer_view(manager, 1., .5)
    DisplayManager._persist_quick_visualizer_view(manager)
    written_mode, saved = manager.settings_manager.writes[0]
    assert written_mode == mode
    assert saved['shockwave_grid_scene_scale'] == 1.7
    assert saved['shockwave_grid_scene_pan_x'] == .4
    assert saved['shockwave_grid_scene_pan_y'] == -.3
    assert set(get_visualizer_view_pose_keys(mode)) <= set(saved)


# --- Auto Rotate (framed camera, FC) ---------------------------------------------------------------------------

def _auto_rotating(monkeypatch, mode="extruded_spectrum", after=5.0, speed=18.0):
    """``mode`` lent a test Auto Rotate declaration (After ``after`` s, Speed ``speed`` deg/s) on a real host."""
    import dataclasses
    import widgets.spotify_visualizer.view_orbit as view_orbit

    real = view_orbit.get_visualizer_mode_descriptor

    def descriptor(mode_id):
        found = real(mode_id)
        return dataclasses.replace(found, view_auto_rotate_settings=("t_auto_after", "t_auto_speed")) \
            if mode_id == mode else found

    monkeypatch.setattr(view_orbit, "get_visualizer_mode_descriptor", descriptor)
    host = _host()
    host._t_auto_after, host._t_auto_speed = after, speed
    return host


def _turn_difference(a, b):
    return (a - b + 1.0) % 2.0 - 1.0


def test_auto_rotate_swivels_turn_only_round_a_full_circle_from_a_completed_swap(monkeypatch):
    from widgets.spotify_visualizer.view_orbit import apply_view_orbit_motion, arm_view_auto_rotate

    host = _auto_rotating(monkeypatch)
    turn, tilt = view_orbit_settings("extruded_spectrum")
    base, tilt_value = float(getattr(host, f"_{turn}")), float(getattr(host, f"_{tilt}"))
    assert arm_view_auto_rotate(host, "extruded_spectrum", 100.0, immediate=True) is not None
    # 18 degrees a second = 0.1 turn units (a full circle is 2): moving at once, tilt untouched.
    view = view_orbit_values(host, "extruded_spectrum", 105.0)
    assert _turn_difference(view[turn], base) == pytest.approx(0.5)
    assert view[tilt] == tilt_value
    assert _turn_difference(view_orbit_values(host, "extruded_spectrum", 120.0)[turn], base) == pytest.approx(0.0, abs=1e-9)
    # The logical capture reads the same swivel; nothing was written to the settings.
    assert apply_view_orbit_motion(host, "extruded_spectrum", {}, 105.0)[turn] == pytest.approx(view[turn])
    assert float(getattr(host, f"_{turn}")) == base


def test_auto_rotate_waits_its_time_after_camera_input_and_input_takes_the_swivelled_view(monkeypatch):
    from widgets.spotify_visualizer.view_orbit import arm_view_auto_rotate

    host = _auto_rotating(monkeypatch)
    turn, _tilt = view_orbit_settings("extruded_spectrum")
    arm_view_auto_rotate(host, "extruded_spectrum", 100.0, immediate=True)
    swivelled = view_orbit_values(host, "extruded_spectrum", 103.0)[turn]
    # Camera input: the view continues from what was shown (no snap back) and the swivel stops.
    after_input = orbit_visualizer_view(host, "extruded_spectrum", 0.0, 0.0, 103.0)[turn]
    assert after_input == pytest.approx(swivelled)
    assert view_orbit_values(host, "extruded_spectrum", 150.0)[turn] == pytest.approx(swivelled)
    # Orbiting stopped: still for Auto Rotate After (5 s), then swivelling again from there.
    arm_view_auto_rotate(host, "extruded_spectrum", 200.0, immediate=False)
    assert view_orbit_values(host, "extruded_spectrum", 204.9)[turn] == pytest.approx(swivelled)
    assert _turn_difference(view_orbit_values(host, "extruded_spectrum", 207.0)[turn], swivelled) == pytest.approx(0.2)


def test_auto_rotate_off_publishes_nothing(monkeypatch):
    from widgets.spotify_visualizer.view_orbit import arm_view_auto_rotate

    for after, speed in ((0.0, 18.0), (5.0, 0.0)):
        host = _auto_rotating(monkeypatch, after=after, speed=speed)
        assert arm_view_auto_rotate(host, "extruded_spectrum", 1.0, immediate=True) is None
    # A mode without the declaration: nothing.
    assert arm_view_auto_rotate(_host(), "sphere", 1.0, immediate=True) is None


def test_auto_rotate_sweeps_a_landscape_back_and_forth_inside_its_turn_range(monkeypatch):
    from widgets.spotify_visualizer.config_applier import presentation_setting_range
    from widgets.spotify_visualizer.view_orbit import arm_view_auto_rotate

    host = _auto_rotating(monkeypatch, mode="shockwave_grid", speed=18.0)   # 0.1 turn units per second
    turn, _tilt = view_orbit_settings("shockwave_grid")
    low, high = presentation_setting_range(turn)
    record = arm_view_auto_rotate(host, "shockwave_grid", 100.0, immediate=True)
    assert record is not None and record.sweep == (low, high)
    times = [100.0 + i * 0.05 for i in range(1200)]          # one minute
    turns = [view_orbit_values(host, "shockwave_grid", t)[turn] for t in times]
    assert all(low - 1e-9 <= value <= high + 1e-9 for value in turns)
    assert min(turns) == pytest.approx(low, abs=1e-3) and max(turns) == pytest.approx(high, abs=1e-3)
    steps = [abs(b - a) / 0.05 for a, b in zip(turns, turns[1:])]
    # The rate is the speed through the middle; the sweep eases to a stop at each end, never jumping.
    assert max(steps) == pytest.approx(0.1, rel=0.02)
    for value, step in zip(turns, steps):
        if min(value - low, high - value) < 0.005:
            assert step < 0.03


@pytest.mark.parametrize("mode", [mode for mode in _ORBITING
                                  if not get_visualizer_mode_descriptor(mode).view_orbit_turn_wraps])
def test_a_landscape_turn_stops_at_its_ends_instead_of_wrapping(mode):
    turn, _tilt = view_orbit_settings(mode)
    turn_step, _ = get_visualizer_mode_descriptor(mode).view_orbit_steps
    host = _host()
    seen = [orbit_visualizer_view(host, mode, 1, 0)[turn] for _ in range(round(4.0 / turn_step))]
    assert all(b >= a for a, b in zip(seen, seen[1:]))  # never jumps back round
    assert orbit_visualizer_view(host, mode, 1, 0)[turn] == seen[-1]
    back = [orbit_visualizer_view(host, mode, -1, 0)[turn] for _ in range(round(4.0 / turn_step))]
    assert all(b <= a for a, b in zip(back, back[1:])) and back[-1] < seen[-1]


def test_o_starts_the_swivel_at_once_and_stops_it_where_it_turned(monkeypatch):
    """The O key (operator, 19 Dec): turning now at the mode's Auto Rotate Speed, whatever Auto Rotate After says,
    and stopped where it has turned; the stopped view is the settled view and holds still."""
    from widgets.spotify_visualizer.view_orbit import toggle_view_auto_rotate

    host = _auto_rotating(monkeypatch, after=60.0, speed=18.0)
    turn, _tilt = view_orbit_settings("extruded_spectrum")
    base = float(getattr(host, f"_{turn}"))
    assert toggle_view_auto_rotate(host, "extruded_spectrum", 100.0) is True
    assert _turn_difference(view_orbit_values(host, "extruded_spectrum", 105.0)[turn], base) == pytest.approx(0.5)
    assert toggle_view_auto_rotate(host, "extruded_spectrum", 105.0) is False
    stopped = float(getattr(host, f"_{turn}"))
    assert _turn_difference(stopped, base) == pytest.approx(0.5)
    assert view_orbit_values(host, "extruded_spectrum", 200.0)[turn] == pytest.approx(stopped)
    # A swivel only armed (its After not yet passed) is not turning: O starts one now.
    from widgets.spotify_visualizer.view_orbit import arm_view_auto_rotate
    arm_view_auto_rotate(host, "extruded_spectrum", 300.0, immediate=False)
    assert toggle_view_auto_rotate(host, "extruded_spectrum", 301.0) is True
    assert _turn_difference(view_orbit_values(host, "extruded_spectrum", 306.0)[turn], stopped) == pytest.approx(0.5)


def test_o_turns_extruded_bubble_at_its_speed_with_auto_rotate_off():
    """Extruded Bubble's real declaration: its Auto Rotate toggle off (the default) does not stop O."""
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    from widgets.spotify_visualizer.view_orbit import AutoRotate, toggle_view_auto_rotate

    host = _host()
    apply_presentation_vis_mode_kwargs(host, {"extruded_bubble_auto_rotate": False})
    speed = float(getattr(host, "_extruded_bubble_auto_rotate_speed"))
    assert speed > 0.0
    assert toggle_view_auto_rotate(host, "extruded_bubble", 10.0) is True
    record = getattr(host, "_view_orbit_auto_rotate")
    assert isinstance(record, AutoRotate) and record.start == 10.0 and record.rate == pytest.approx(speed / 180.0)


def test_o_does_nothing_without_auto_rotate_or_its_speed(monkeypatch):
    from widgets.spotify_visualizer.view_orbit import toggle_view_auto_rotate

    assert toggle_view_auto_rotate(_auto_rotating(monkeypatch, speed=0.0), "extruded_spectrum", 1.0) is None
    assert toggle_view_auto_rotate(_host(), "sphere", 1.0) is None


def test_the_o_key_asks_for_the_toggle_once_and_never_exits_while_the_view_orbits(qt_app):
    from rendering.runtime_input import RuntimeInputOwner

    owner = RuntimeInputOwner(interaction_mode_provider=lambda: False)
    toggles, exits = [], []
    owner.view_auto_rotate_toggle_requested.connect(lambda: toggles.append(True))
    owner.exit_requested.connect(lambda: exits.append(True))
    owner.set_view_orbit_enabled(True)
    press = _key(QEvent.Type.KeyPress, Qt.Key.Key_O)
    assert not owner._key_exits(press) and owner.handle_key_press(press)
    assert owner.handle_key_press(_key(QEvent.Type.KeyPress, Qt.Key.Key_O, repeat=True))   # a held key: once
    assert toggles == [True] and not exits
    ctrl = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier, "", False)
    owner.handle_key_press(ctrl)
    assert toggles == [True]                                                    # Ctrl+O is not the toggle
