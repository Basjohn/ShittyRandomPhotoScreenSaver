"""The view's owner and Edit's frame when what they work on changes under them: a mode, a preset or the whole Visualizer
swapped under a held key or button, a Reset in the middle of a pan, Edit closed. Nothing made for one picture may be
stored for, or moved in, another (``engine/visualizer_view.py``, ``engine/visualizer_edit_frame.py``)."""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint

from core.settings.framed_camera import spec_for_mode
from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
from tests._display_manager_doubles import (
    admit_double, bare_display_manager,
    display_runtime_double,
    display_unit_double,
    scene_controller_double,
    visualizer_owner_double,
    visualizer_surface_double,
)

FLOWN, TURNED, SPHERE, SPECTRUM = "extruded_bubble", "shockwave_grid", "sphere", "extruded_spectrum"


def _shown(mode_id):
    """A live Visualizer in ``mode_id`` with a presentation state of its own, in a card of 400 by 300."""
    from widgets.spotify_visualizer.presentation_state import install_default_presentation_state
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
    from ui.studio.framed import presentation

    state = VisualizerRuntimeController(runtime_generation=0, initial_mode=mode_id,
                                        engine_factory=lambda _bars: None).presentation_state
    install_default_presentation_state(state)
    owner = visualizer_owner_double(SimpleNamespace(mode_id=mode_id, presentation_state=state))
    owner.host = SimpleNamespace(visualizer_item=SimpleNamespace(
        presentation=presentation(mode_id, (400.0, 300.0), None, {}), mapFromGlobal=lambda place: place))
    return owner


@pytest.fixture
def at(qt_app, tmp_path, monkeypatch):
    from core.settings import SettingsManager
    from engine import visualizer_view

    clock = [100.0]
    monkeypatch.setattr(visualizer_view, "authored_now", lambda: clock[0])
    settings = SettingsManager(application=f"View_{uuid.uuid4().hex}", storage_base_dir=tmp_path)
    manager = bare_display_manager(settings_manager=settings)
    manager.visualizer_edit_frame.refresh = lambda *_args: None
    view, stored = manager.visualizer_view, []
    store = view.store
    view.store = lambda mode_id, values: stored.append((mode_id, dict(values))) or store(mode_id, values)

    def show(mode_id):
        admit_double(manager, _shown(mode_id), manager.visualizer_admission.display)
        return manager.visualizer_admission.visualizer

    return SimpleNamespace(manager=manager, view=view, stored=stored, show=show, clock=clock)


def _pan(owner):
    """All that a pan may move."""
    _scale, *keys = get_visualizer_mode_descriptor(owner.controller.mode_id).scene_transform_settings
    keys.append(spec_for_mode(owner.controller.mode_id).key("camera_position"))
    values = [getattr(owner.controller.presentation_state, f"_{key}") for key in keys]
    return [tuple(value) if isinstance(value, (list, tuple)) else float(value) for value in values]


def test_a_reset_in_the_middle_of_a_pan_is_the_last_word(at):
    owner = at.show(FLOWN)
    at.view.start_pan(QPoint(200, 150))
    at.view.pan(QPoint(60, 30))
    assert at.view._unsaved is not None                     # control: the pan is on and has moved the picture
    at.view.reset()
    home = _pan(owner)
    del at.stored[:]
    at.view.pan(QPoint(120, 60))                            # the button is still down
    at.view.finish()
    assert _pan(owner) == home and at.stored == []


@pytest.mark.parametrize("changed", ["the mode", "the Visualizer"])
def test_a_turned_view_is_never_stored_for_what_came_after_it(at, changed):
    owner = at.show(FLOWN)
    at.view.orbit(4.0, 2.0)
    assert at.view._unsaved is not None
    if changed == "the mode":
        owner.controller.mode_id = TURNED
    else:
        at.show(FLOWN)
    at.view.save(settle_motion=False)
    assert at.stored == []


def test_control_a_turned_view_is_stored_for_its_own_mode(at):
    at.show(FLOWN)
    at.view.orbit(4.0, 2.0)
    at.view.save(settle_motion=False)
    assert [mode_id for mode_id, _values in at.stored] == [FLOWN]


def test_a_key_let_go_in_another_mode_turns_and_stores_nothing_there(at):
    owner = at.show(FLOWN)
    at.view.set_orbit_rates(1.0, 0.0)
    at.view.drop_unsaved()                                  # the swap drops it, as a mode's completion does
    owner.controller.mode_id = TURNED
    owner.controller.presentation_state._view_orbit_motion = None
    at.view.set_orbit_rates(0.0, 0.0)
    assert at.view._unsaved is None
    at.view.save(settle_motion=False)
    assert at.stored == []


def test_a_flight_let_go_by_a_change_of_mode_does_not_fly_on(at):
    owner = at.show(FLOWN)
    assert spec_for_mode(FLOWN) is not None
    at.view.set_flight_rates(0.0, 0.0, 0.0, 1.0)
    state = owner.controller.presentation_state
    assert state._view_framed_flight_motion is not None
    at.view.publish_admission()
    assert state._view_framed_flight_motion is not None     # control: in its own mode it goes on
    owner.controller.mode_id = TURNED
    at.view.publish_admission()
    assert state._view_framed_flight_motion is None


def test_auto_rotate_comes_back_after_a_gesture(at):
    owner = at.show(FLOWN)
    state = owner.controller.presentation_state
    enabled = get_visualizer_mode_descriptor(FLOWN).view_auto_rotate_settings[0]
    for on in (False, True):
        setattr(state, f"_{enabled}", on)
        state._view_orbit_auto_rotate = None
        at.view.orbit(4.0, 0.0)
        assert getattr(state, "_view_orbit_auto_rotate", None) is None
        at.view.save()
        assert (state._view_orbit_auto_rotate is not None) is on


def test_a_held_pan_moves_only_the_visualizer_it_was_pressed_on(at):
    at.show(FLOWN)
    at.view.start_pan(QPoint(200, 150))
    other = at.show(FLOWN)
    before = _pan(other)
    at.view.pan(QPoint(90, 40))
    assert _pan(other) == before
    at.view.start_pan(QPoint(200, 150))                                     # control: pressed anew, it moves
    at.view.pan(QPoint(90, 40))
    assert _pan(other) != before


# Edit's frame --------------------------------------------------------------------------------------------------------
@pytest.fixture
def framed(qt_app, monkeypatch):
    import rendering.quick.visualizer.edit_content_envelope as framing

    made, shown, callbacks = [], [], []
    monkeypatch.setattr(framing, "resolve_edit_content_envelope",
                        lambda mode_id, _presentation, values, logical=None: made.append(("picture", dict(values))) or {})
    monkeypatch.setattr(framing, "resolve_owner_edit_content_envelope",
                        lambda *_args, logical=None: made.append(("own", logical)) or {})
    monkeypatch.setattr(framing, "edit_content_envelope_parameters",
                        lambda _mode, parameters, bar_count: dict(parameters))

    def show(mode_id):
        owner = _shown(mode_id)
        owner.controller.render_identity = None
        owner.controller.render_bridge = SimpleNamespace(peek=lambda: None)
        owner.set_edit_orbit_publication_callback = callbacks.append
        presentation = SimpleNamespace(content_fade=1.0, content_rect=(0.0, 0.0, 400.0, 300.0))
        scene = scene_controller_double(
            visualizer_surface=visualizer_surface_double(item=SimpleNamespace(
                presentation=presentation, retained_snapshot=lambda _identity: None)),
            set_visualizer_edit_content_envelope=shown.append)
        session = SimpleNamespace(selected_item=lambda: None)
        edit = SimpleNamespace(is_editing=True, session=session)
        manager = bare_display_manager(
            visualizer=owner, _quick_custom_layout_owner=edit,
            visualizer_on=display_unit_double(display_runtime_double(scene_controller=scene)))
        return SimpleNamespace(owner=owner, edit=edit, frame=manager.visualizer_edit_frame, manager=manager)

    return SimpleNamespace(show=show, made=made, shown=shown, callbacks=callbacks)


def _picture(mode_id, **parameters):
    return SimpleNamespace(present_frame=True, mode_id=mode_id, mode_state=SimpleNamespace(parameters=parameters),
                           common=SimpleNamespace(bar_count=32))


def test_the_frame_goes_with_edit(framed):
    at = framed.show(SPHERE)
    at.frame.refresh()
    assert framed.shown[-1] is not None                     # control: Edit is open, the frame is there
    at.edit.is_editing = False
    at.frame.refresh()
    assert framed.shown[-1] is None and framed.callbacks[-1] is None


def test_a_picture_that_was_not_accepted_frames_nothing(framed):
    at = framed.show(SPECTRUM)
    at.frame.refresh(_picture(SPECTRUM, extruded_spectrum_turn=40.0))
    assert [kind for kind, _made in framed.made] == ["own"]


def test_a_dragged_sphere_is_framed_by_the_camera_of_this_moment(framed):
    at = framed.show(SPHERE)
    turn = get_visualizer_mode_descriptor(SPHERE).view_orbit_settings[0]
    setattr(at.owner.controller.presentation_state, f"_{turn}", 37.0)
    at.frame.refresh(_picture(SPHERE, **{turn: 5.0}))
    (kind, values), = framed.made
    assert kind == "picture" and values[turn] == pytest.approx(37.0)
