"""Framed 3D pose changes through real Quick window input and canonical Settings, in Edit as outside it."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent

from core.settings import SettingsManager
from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor, get_visualizer_view_pose_keys
from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
from engine.display_connections import pass_input
from rendering.quick.ctrl_coordinator import SharedCtrlCoordinator
from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner
from rendering.quick.display_unit import create_quick_display_unit
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from tests._display_manager_doubles import bare_display_manager
from tests.test_qtquick_custom_layout_owner import _configure_visualizer, _LiveCommitEngine
from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
from widgets.spotify_visualizer.view_orbit import view_pose_values

MODE = 'shockwave_grid'
NONE = Qt.KeyboardModifier.NoModifier


@pytest.fixture
def card(qt_app, tmp_path, monkeypatch):
    from rendering import runtime_input
    monkeypatch.setattr(runtime_input, 'suppress_runtime_pointer_input', lambda *a, **k: None)
    settings = SettingsManager(application='FramedScenePoseTest', storage_base_dir=tmp_path)
    widgets = settings.get_widgets_map()
    widgets['spotify_visualizer'].update({'enabled': True, 'mode': MODE, 'position': 'Custom', 'monitor': '1'})
    settings.set_widgets_map(widgets)
    factory = QuickSceneFactory()
    unit = create_quick_display_unit(screen=qt_app.primaryScreen(), screen_index=0, runtime_generation=617,
                                    scene_factory=factory, window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
                                    ctrl_coordinator=SharedCtrlCoordinator(), adapters=())
    unit.runtime.window.resize(1000, 700)
    visualizer = QuickDisplayVisualizerOwner(unit.runtime, bar_count=24, initial_mode=MODE,
        card_shadow_kwargs={'background_color': (0, 0, 0, 0), 'border_color': (255, 255, 255, 255),
                            'border_width': 4., 'corner_radius': 6., 'content_inset': 14.,
                            'shadow_enabled': False, 'shadow_color': (0, 0, 0, 0), 'shadow_blur': 0.,
                            'shadow_offset': (0., 0.), 'shadow_spread': 0., 'shadow_extensions': (0., 0., 0., 0.)},
        engine_factory=lambda count: _LiveCommitEngine())
    unit.attach_visualizer_owner(visualizer)
    layout = QuickCustomLayoutOwner(settings_manager=settings, participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (visualizer, unit), reload_request=lambda reason: None, live_config_commit=lambda: None)
    manager = bare_display_manager(
        visualizer=visualizer, visualizer_on=unit, _quick_custom_layout_owner=layout,
        _runtime_generation=617, shown_widgets=widgets, settings_manager=settings)
    manager.context_menus.refresh_all = lambda: None
    manager.visualizer_edit_frame.refresh = lambda *a: None
    _configure_visualizer(visualizer, playing=True)
    visualizer.place.configure_committed_layout(local_rect=(220., 180., 480., 210.), viewport_extent=(160., 90.))
    visualizer.bind(engine_generation=3, activation_id=5)
    visualizer.place.apply_presentation(visualizer.place.resolve_ordinary_presentation())
    # Wire the same generation-fenced product callbacks as runtime binding.
    for signal, callback in [('view_orbit_requested', manager.visualizer_view.orbit),
        ('view_orbit_rates_changed', manager.visualizer_view.set_orbit_rates),
        ('view_orbit_finished', manager.visualizer_view.save),
        ('scene_pan_started', manager.visualizer_view.start_pan),
        ('scene_pan_requested', manager.visualizer_view.pan),
        ('scene_pan_finished', manager.visualizer_view.finish)]:
        getattr(unit.runtime, signal).connect(lambda *args, cb=callback: pass_input(manager, unit, cb, *args))
    unit.runtime.input_controller.set_interaction_mode_enabled(True)
    unit.runtime.input_controller.set_view_orbit_enabled(True)
    unit.runtime.input_controller.set_scene_transform_enabled(True, mode_id=MODE)

    class Capture:  # never confine the real desktop pointer
        cleanup_pending = False

        def acquire(self, rect):
            pass

        def release(self):
            pass
    monkeypatch.setattr(unit.runtime.window, '_new_plain_orbit_capture', Capture)
    writes = []
    original = settings.write_visualizer_view
    def save(mode, values):
        writes.append(deepcopy(dict(values)))
        return original(mode, values)
    monkeypatch.setattr(settings, 'write_visualizer_view', save)
    try:
        yield SimpleNamespace(unit=unit, window=unit.runtime.window, scene=unit.runtime.scene_controller,
                              visualizer=visualizer, manager=manager, settings=settings, layout=layout,
                              writes=writes, tmp_path=tmp_path)
    finally:
        layout.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def point(card):
    presentation = card.scene.visualizer_item.presentation
    x, y, w, h = presentation.outer_rect
    return QPointF(x + w / 2, y + h / 2)


def polish_glyph_row(card):
    """Lay out the card's bottom-right glyph row (a ``Row``) as the next frame would: this unshown window runs no
    frames, so a positioner's change waits for a polish that never comes. Call after changing what the row offers."""
    from PySide6.QtQuick import QQuickItem

    row = card.scene._visualizer_root.findChild(QQuickItem, 'visualizerGlyphRow')
    assert row is not None
    row.ensurePolished()
    return row


def mouse(card, kind, position, button, modifiers=NONE):
    global_position = QPointF(card.window.mapToGlobal(position.toPoint()))
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    # A move names no button, as Windows' own: one that does is taken for a press by what lies under the pointer.
    named = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else button
    event = QMouseEvent(kind, position, global_position, named, buttons, modifiers)
    QCoreApplication.sendEvent(card.window, event)


def pose(card):
    return view_pose_values(card.visualizer.controller.presentation_state, MODE)


def drag(card, start, *ways, button=Qt.MouseButton.RightButton):
    mouse(card, QEvent.Type.MouseButtonPress, start, button)
    for way in ways:
        mouse(card, QEvent.Type.MouseMove, start + way, button)
    mouse(card, QEvent.Type.MouseButtonRelease, start + ways[-1], button)


@pytest.mark.parametrize('editing', [False, True])
def test_a_native_pan_never_changes_card_layout(card, editing):
    if editing:
        assert card.layout.start()
    baseline = deepcopy(card.settings.get_widgets_map())
    presentation = card.scene.visualizer_item.presentation
    viewport = deepcopy(card.visualizer.controller.committed_viewport_extent)
    # TEST INPUT: the committed 480x210 stage is intentionally unlike its 160x90 viewport. Since
    # 7ef02b38 framed 3D modes share the planar presentation, which resolves that saved stage at
    # the viewport's aspect from its width; the gestures below must leave that card untouched.
    assert presentation.outer_rect[2] == 480.
    assert presentation.outer_rect[3] == pytest.approx(480. * 90. / 160.)
    assert presentation.viewport_extent == (160., 90.)
    assert presentation.border_width == 4.
    before = pose(card)
    p = point(card)
    delta = QPointF(46., 23.)
    mouse(card, QEvent.Type.MouseButtonPress, p, Qt.MouseButton.RightButton)
    mouse(card, QEvent.Type.MouseMove, p + delta, Qt.MouseButton.RightButton)
    # The picture goes with the pointer (how far: tests/test_visualizer_pan_follows_pointer.py).
    panned = pose(card)
    assert panned['shockwave_grid_scene_pan_x'] > before['shockwave_grid_scene_pan_x']
    assert panned['shockwave_grid_scene_pan_y'] > before['shockwave_grid_scene_pan_y']
    assert card.writes == []
    mouse(card, QEvent.Type.MouseMove, p + delta + QPointF(10., 5.), Qt.MouseButton.RightButton)
    assert pose(card)['shockwave_grid_scene_pan_x'] > panned['shockwave_grid_scene_pan_x']
    assert card.writes == []
    mouse(card, QEvent.Type.MouseButtonRelease, p + delta, Qt.MouseButton.RightButton)
    assert len(card.writes) == 1
    live = pose(card)
    assert {key: card.settings.get('widgets.spotify_visualizer')[key] for key in live} == pytest.approx(live)
    assert card.scene.visualizer_item.presentation == presentation
    assert card.visualizer.controller.committed_viewport_extent == viewport
    after = card.settings.get_widgets_map()
    for key, value in baseline.items():
        if key != 'spotify_visualizer':
            assert after[key] == value
    # Camera Position is admitted jointly with the pose and the framed flight (core/settings/framed_camera.py,
    # view_orbit.py): a gesture that takes the eye to a bound persists the bounded offset. Which presets reach a bound
    # depends on their authored terrain and camera (6 Nov: the operator's Preset 1 does), so the check is the rule
    # itself: the persisted offset is either untouched or a legal one, i.e. its own admission for the persisted pose
    # with the runtime's complete camera inputs.
    from core.settings.framed_camera import admit_camera_parameters, spec_for_mode
    from widgets.spotify_visualizer.view_orbit import _camera_values
    spec = spec_for_mode(MODE)
    position = spec.key('camera_position')
    stored = after['spotify_visualizer']
    for key, value in baseline['spotify_visualizer'].items():
        if key in get_visualizer_view_pose_keys(MODE):
            continue
        if key == position and list(stored[key]) != list(value):
            inputs = {name: stored[name] for name in spec.input_keys if name in stored}
            admitted = admit_camera_parameters(spec, _camera_values(card.visualizer.controller.presentation_state,
                                                                    spec, inputs))
            assert list(stored[key]) == pytest.approx(list(admitted), abs=1e-6), key
            continue
        assert stored[key] == value
    # Next native press captures the current pan, not an old baseline.
    drag(card, p, QPointF(12., 0.))
    assert 0. < pose(card)['shockwave_grid_scene_pan_x'] - live['shockwave_grid_scene_pan_x'] < .1
    assert len(card.writes) == 2
    assert card.scene.visualizer_item.presentation == presentation


def test_hit_test_and_closed_input_reject_scene_changes(card):
    before = pose(card)
    outside = QPointF(20., 20.)
    drag(card, outside, QPointF(40., 20.))
    assert pose(card) == before and card.writes == []
    card.unit.runtime.input_controller.set_context_menu_active(False)
    card.unit.runtime.input_controller.set_view_orbit_enabled(False)
    drag(card, point(card), QPointF(40., 20.))
    assert pose(card) == before
    card.unit.runtime.input_controller.close_input()
    card.unit.runtime.scene_pan_started.emit(QPoint(300, 300))
    card.unit.runtime.scene_pan_requested.emit(QPoint(40, 20))
    assert pose(card) == before and card.writes == []


def test_stale_generation_or_mode_pan_cannot_write_or_move_geometry(card):
    p = point(card)
    before = pose(card)
    card.manager._runtime_generation += 1
    drag(card, p, QPointF(20., 10.))
    assert pose(card) == before and card.writes == []
    card.manager._runtime_generation = 617
    card.manager.visualizer_view.forget()
    mouse(card, QEvent.Type.MouseButtonPress, p, Qt.MouseButton.RightButton)
    mouse(card, QEvent.Type.MouseMove, p + QPointF(20., 10.), Qt.MouseButton.RightButton)
    begun = pose(card)
    assert begun != before
    card.visualizer.controller._mode_id = 'extruded_spectrum'
    mouse(card, QEvent.Type.MouseMove, p + QPointF(40., 20.), Qt.MouseButton.RightButton)
    mouse(card, QEvent.Type.MouseButtonRelease, p, Qt.MouseButton.RightButton)
    assert card.writes == []
    card.visualizer.controller._mode_id = MODE
    assert pose(card) == begun


def test_saved_view_survives_reload_import_and_stays_outside_presets(card):
    from core.settings.visualizer_presets import apply_preset_to_config, build_normalized_custom_snapshot, get_presets
    from core.settings.visualizer_settings_snapshot import normalize_visualizer_mode_payload
    from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
    transform_visualizer_scene(card.visualizer.controller.presentation_state, MODE, {'shockwave_grid_scene_scale': 1.3})
    drag(card, point(card), QPointF(40., 20.))
    live = pose(card)
    section = card.settings.get('widgets.spotify_visualizer')
    snapshot = build_normalized_custom_snapshot(MODE, section)
    assert not set(live) & set(snapshot)
    assert not set(live) & set(normalize_visualizer_mode_payload(MODE, section))
    for index, preset in enumerate(get_presets(MODE)):
        if not preset.is_custom:
            applied = apply_preset_to_config(MODE, index, section)
            assert {key: applied[key] for key in live} == live
    card.settings.save()
    reopened = SettingsManager(application='FramedScenePoseTest', storage_base_dir=card.tmp_path)
    assert {key: reopened.get('widgets.spotify_visualizer')[key] for key in live} == pytest.approx(live)
    target = card.tmp_path / 'pose.sst'
    assert card.settings.export_to_sst(str(target))
    imported = SettingsManager(application='FramedPoseImportTest', storage_base_dir=card.tmp_path)
    assert imported.import_from_sst(str(target))
    assert {key: imported.get('widgets.spotify_visualizer')[key] for key in live} == pytest.approx(live)
    assert card.settings.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}) == {}     # a view save writes no Custom snapshot


def test_plain_edit_wheel_retains_outer_geometry_authoring(card):
    assert card.layout.start()
    item = card.layout.session.items()[0]
    original_scale = item.resize_scale
    original_pose = pose(card)
    p = point(card)
    event = QWheelEvent(p, QPointF(card.window.mapToGlobal(p.toPoint())), QPoint(), QPoint(0, 120),
                        Qt.MouseButton.NoButton, NONE, Qt.ScrollPhase.NoScrollPhase, False)
    QCoreApplication.sendEvent(card.window, event)
    assert item.resize_scale > original_scale
    assert pose(card) == original_pose and card.writes == []
    assert card.layout.cancel()


def test_scene_gesture_settlement_does_not_stop_held_wasd(card, monkeypatch):
    from widgets.spotify_visualizer.view_orbit import view_orbit_values
    clock = [100.]
    monkeypatch.setattr(__import__("core.authored_clock").authored_clock, "authored_clock_source", lambda: clock[0])
    QCoreApplication.sendEvent(card.window, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, NONE))
    host = card.visualizer.controller.presentation_state
    assert host._view_orbit_motion is not None
    clock[0] = 100.5
    drag(card, point(card), QPointF(40., 20.))
    assert len(card.writes) == 1
    assert host._view_orbit_motion is not None and host._view_orbit_motion.turn_rate != 0
    live_orbit = view_orbit_values(host, MODE, clock[0])
    assert {key: card.writes[-1][key] for key in live_orbit} == pytest.approx(live_orbit)
    panned = pose(card)['shockwave_grid_scene_pan_x']
    clock[0] = 101.
    QCoreApplication.sendEvent(card.window, QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_A, NONE))
    assert host._view_orbit_motion is None and len(card.writes) == 2
    assert pose(card)['shockwave_grid_scene_pan_x'] == panned


def _envelope_limit(scale, pan_x, pan_y):
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
    from widgets.spotify_visualizer.config_applier import presentation_setting_range
    from widgets.spotify_visualizer.view_orbit import bounded_scene_pan
    x, y = bounded_scene_pan(get_visualizer_mode_descriptor(MODE).scene_pan_envelope, scale, pan_x, pan_y)
    lx, hx = presentation_setting_range('shockwave_grid_scene_pan_x')
    ly, hy = presentation_setting_range('shockwave_grid_scene_pan_y')
    return max(lx, min(hx, x)), max(ly, min(hy, y))


def test_internal_transform_uses_spec_limits_without_changing_frame(card):
    from widgets.spotify_visualizer.config_applier import presentation_setting_range
    presentation = card.scene.visualizer_item.presentation
    before = pose(card)['shockwave_grid_scene_pan_y']
    p = point(card)
    mouse(card, QEvent.Type.MouseButtonPress, p, Qt.MouseButton.RightButton)
    mouse(card, QEvent.Type.MouseMove, p + QPointF(10000., -10000.), Qt.MouseButton.RightButton)
    mouse(card, QEvent.Type.MouseButtonRelease, p, Qt.MouseButton.RightButton)
    scale=pose(card)['shockwave_grid_scene_scale']
    # The far drag saturates at the mode's declared envelope (and the pan setting range), or up where the ground stops the eye.
    expected = _envelope_limit(scale, 1e9, -1e9)
    assert pose(card)['shockwave_grid_scene_pan_x'] == pytest.approx(expected[0])
    assert expected[1] <= pose(card)['shockwave_grid_scene_pan_y'] < before
    from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
    transform_visualizer_scene(card.visualizer.controller.presentation_state, MODE, {'shockwave_grid_scene_scale': 1e6})
    assert pose(card)['shockwave_grid_scene_scale'] == presentation_setting_range('shockwave_grid_scene_scale')[1]
    assert card.scene.visualizer_item.presentation == presentation


def test_native_pan_can_frame_sky_at_the_reported_zoom_and_persist_within_limits(card):
    from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
    host=card.visualizer.controller.presentation_state
    transform_visualizer_scene(host,MODE,{'shockwave_grid_scene_scale':1.90333,
                                         'shockwave_grid_scene_pan_y':.0774006})
    outer=card.scene.visualizer_item.presentation
    p=point(card)
    mouse(card,QEvent.Type.MouseButtonPress,p,Qt.MouseButton.RightButton)
    mouse(card,QEvent.Type.MouseMove,p+QPointF(0.,10000.),Qt.MouseButton.RightButton)
    mouse(card,QEvent.Type.MouseButtonRelease,p,Qt.MouseButton.RightButton)
    live=pose(card)
    upper = _envelope_limit(1.90333, 0., 1e9)[1]
    assert upper > .0774006  # looking up toward the sky is admitted at this zoom
    assert live['shockwave_grid_scene_pan_y']==pytest.approx(upper)
    assert card.settings.get('widgets.spotify_visualizer')['shockwave_grid_scene_pan_y']==pytest.approx(upper)
    assert card.scene.visualizer_item.presentation==outer
    assert len(card.writes)==1
