"""When Nothing Plays: Pause, from the display manager's side (Pause_Controls_and_Hidden_Work.md decision 22): what a
user does to a Visualizer that stands still, or has only just been woken, happens once it runs, or is given up with its
asker told. The REAL owner on the unshown rig, the real ``DisplayManager`` routes, the real CUSTOM owner and a real store.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QKeyEvent

from engine.display_connections import pass_touch
from tests._display_manager_doubles import bare_display_manager, display_unit_double, visualizer_host_double
from tests.test_visualizer_nothing_plays import (  # noqa: F401  (fixtures)
    HOLD_MS, _fall_silent, _no_device_and_a_fresh_run, _short_hold, _shown, _stands_still, pcm, rigs)
from tests.test_visualizer_owner_engine_worker import _pump
from widgets.spotify_visualizer import visualizer_park
from widgets.spotify_visualizer.visualizer_park import (
    PARK_REASON_DISPLAY_POWER, PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, ParkState)

pytestmark = pytest.mark.qt


class _Desk:
    """The rig's owner under a display manager and the CUSTOM owner: one display, its input open."""

    def __init__(self, qt_app, rigs, root, *, mode="spectrum") -> None:  # noqa: F811
        from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner
        from rendering.quick.state import QuickInputState
        from tests.test_visualizer_expansion_fullscreen_edit import _manager

        _stand_in, self.rig, self.owner = rigs(False, mode)
        runtime = self.owner.host
        self.runtime = runtime
        self.settings = _manager(root)
        self.unit = display_unit_double(runtime, screen_index=0, presenter=SimpleNamespace(
            bound_widget_ids=(), presentation_for_widget_id=lambda _id: None))
        self.manager = bare_display_manager(
            _retired=False, displays=[self.unit], settings_manager=self.settings, _quick_visualizer_unit=self.unit,
            _quick_visualizer_owner=self.owner, _widgets_config_snapshot={}, _runtime_generation=runtime.runtime_generation,
            layout_edit=dict(rest_authored_layout=lambda: None, resume_authored_layout=lambda: None))
        self.edit = self.manager._quick_custom_layout_owner = QuickCustomLayoutOwner(
            settings_manager=self.settings, participants_provider=lambda: (self.unit,),
            visualizer_provider=lambda: (self.owner, self.unit), reload_request=lambda _reason: None,
            live_config_commit=self.manager._commit_quick_custom_layout_config_snapshot)
        self.input = QuickInputState(screen_index=0, runtime_generation=runtime.runtime_generation)
        self.interact(interaction_mode_enabled=True)

    def interact(self, **state) -> None:
        from dataclasses import replace

        self.input = replace(self.input, **state)
        self.runtime.scene_controller.apply_input_state(self.input)

    def touch(self, route, *args) -> None:
        pass_touch(self.manager, self.unit, getattr(self.manager.visualizer_view, route), *args)

    def glyph(self, action) -> bool:
        return self.manager.hover_edit_glyphs.press(self.unit, action, "spotify_visualizer")

    def layout(self):
        """(the Visualizer's stored place, its turn) of the store."""
        from rendering.quick.custom_layout_hydration import resolve_visualizer_custom_entry
        from widgets.spotify_visualizer.presentation_orientation import normalize_content_rotation_by_mode

        entry = resolve_visualizer_custom_entry(self.settings.get_widgets_map(), self.runtime.window.bound_screen,
                                                self.owner.controller.mode_id)
        if entry is None:
            return None, 0
        turns = normalize_content_rotation_by_mode(entry.size_payload.get("content_rotation_quarters_by_mode"))
        return entry.rect, turns.get(self.owner.controller.mode_id, 0)

    def until(self, done, seconds: float = 15.0) -> None:
        _pump(self.rig, seconds, until=done)
        assert done()

    def rest(self) -> None:
        """Longer than the hold, with nothing touched."""
        _pump(self.rig, HOLD_MS / 1000.0 + 0.4)


@pytest.fixture
def desk(qt_app, rigs, tmp_path):  # noqa: F811
    built: list = []

    def build(**kwargs) -> _Desk:
        built.append(_Desk(qt_app, rigs, tmp_path, **kwargs))
        return built[-1]

    yield build
    for one in built:
        one.edit.retire()


def test_a_drag_that_rests_keeps_it_awake_until_it_is_let_go_and_is_saved(desk):
    at = desk()
    _fall_silent(at.rig, at.owner)
    at.touch("start_move")                             # wakes it; the drag takes hold once it runs
    assert at.owner.is_unparked and not at.edit.is_direct
    _shown(at.rig, at.owner)
    before = at.layout()[0]
    at.touch("start_move")
    at.touch("move", QPoint(30, 20), QPoint(130, 120))
    assert at.edit.is_direct
    at.rest()
    assert at.owner.park_state is ParkState.RUNNING                      # held still, but still held
    at.touch("finish")
    assert not at.edit.is_active and at.layout()[0] not in (None, before)
    _stands_still(at.rig, at.owner)
    assert at.manager.layout_edit.start(at.unit) and at.edit.is_editing      # Edit opens as ever


@pytest.mark.parametrize("ends", (PARK_REASON_PAUSED, PARK_REASON_DISPLAY_POWER, PARK_REASON_SETTINGS_SESSION))
def test_what_waits_for_the_waking_is_given_up_when_another_reason_parks_it(desk, ends):
    at = desk()
    _fall_silent(at.rig, at.owner)
    hopped, told = [], []
    assert at.glyph("rotate")
    assert at.owner.move_display(visualizer_host_double(), end_expanded=False, on_complete=told.append,
                                 hop=lambda: hopped.append(True) or True)
    assert at.owner.is_unparked and told == []
    at.owner.set_park_reason(ends, True)
    assert told == [False]                                               # at once, not at the next song
    _pump(at.rig, 0.3)
    at.owner.set_park_reason(ends, False)
    at.owner.set_playing(True)                                           # minutes later
    _shown(at.rig, at.owner)
    at.rest()
    assert at.layout()[1] == 0 and hopped == [] and told == [False]


def test_the_end_of_the_owner_gives_up_what_waits(desk):
    at = desk()
    _fall_silent(at.rig, at.owner)
    told: list = []
    assert at.owner.move_display(visualizer_host_double(), end_expanded=False, on_complete=told.append, hop=lambda: True)
    at.owner.retire()
    assert told == [False]


def test_a_waking_slower_than_the_hold_still_does_what_was_asked(desk, monkeypatch):
    at = desk()
    monkeypatch.setattr(visualizer_park, "NOTHING_PLAYS_HOLD_MS", 1)
    at.owner._paused_frame_drawn = lambda *_args: True                   # as on a shown window, which has drawn the way in
    _fall_silent(at.rig, at.owner)
    assert at.glyph("rotate")
    at.until(lambda: at.owner.park_state is ParkState.FRAME_OWED)        # the hold is over before it is shown
    at.until(lambda: at.layout()[1] == 1)
    _stands_still(at.rig, at.owner)
    assert at.layout()[1] == 1


@pytest.mark.parametrize("action", ("rotate", "transfer_right"))
def test_a_ctrl_click_counts_though_ctrl_is_let_go_while_it_wakes(desk, monkeypatch, action):
    at = desk()
    moved: list = []
    monkeypatch.setattr(at.edit, "visualizer_display_transfer_options", lambda _unit: (True, True))   # a second display
    monkeypatch.setattr(at.manager.hover_edit_glyphs, "_edit", lambda *click: moved.append(click[-2]) or True)
    at.interact(interaction_mode_enabled=False, ctrl_held=True)
    _fall_silent(at.rig, at.owner)
    assert at.glyph(action) and at.owner.returning
    at.interact(ctrl_held=False)
    at.until(lambda: at.layout()[1] == 1 if action == "rotate" else moved == ["transfer_right"])
    assert not at.glyph(action)                                          # a new click is judged as ever


def test_a_transfer_arrow_that_is_given_up_lets_the_prepared_display_go(desk, monkeypatch):
    at = desk()
    released: list = []
    monkeypatch.setattr(at.edit, "visualizer_display_transfer_options", lambda _unit: (True, True))
    monkeypatch.setattr(at.edit, "release_visualizer_display_preparation", lambda: released.append(True))
    _fall_silent(at.rig, at.owner)
    assert at.glyph("transfer_left") and released == []
    at.owner.set_park_reason(PARK_REASON_PAUSED, True)
    assert released == [True] and not at.edit.is_active


@pytest.mark.parametrize("route, key, clears", [
    ("set_orbit_rates", Qt.Key.Key_A, lambda keys: keys.cancel_view_orbit_for_camera_reset()),
    ("set_orbit_rates", Qt.Key.Key_A, lambda keys: keys.set_framed_flight_enabled(True)),
    ("set_orbit_rates", Qt.Key.Key_A, lambda keys: keys.set_view_orbit_enabled(False)),
    ("set_flight_rates", Qt.Key.Key_W, lambda keys: keys.cancel_view_orbit_for_camera_reset()),
    ("set_flight_rates", Qt.Key.Key_W, lambda keys: keys.set_view_orbit_enabled(False)),
], ids=("orbit-reset", "orbit-to-flight", "orbit-off", "flight-reset", "flight-off"))
def test_a_held_camera_key_keeps_it_awake_only_until_somebody_clears_it(desk, route, key, clears):
    from rendering.runtime_input import RuntimeInputOwner

    flies = "flight" in route
    at = desk(mode="extruded_bubble" if flies else "sphere")
    keys = RuntimeInputOwner(interaction_mode_provider=lambda: True)
    keys.view_orbit_rates_changed.connect(lambda *rates: at.touch("set_orbit_rates", *rates))
    keys.view_framed_flight_rates_changed.connect(lambda *rates: at.touch("set_flight_rates", *rates))
    keys.set_view_orbit_enabled(True)
    keys.set_framed_flight_enabled(flies)
    _fall_silent(at.rig, at.owner)
    assert keys.handle_key_press(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
    _shown(at.rig, at.owner)
    at.rest()
    assert at.owner.park_state is ParkState.RUNNING                      # it turns for as long as the key is down
    clears(keys)
    _stands_still(at.rig, at.owner)


@pytest.mark.parametrize("ending", ("save", "cancel"))
def test_save_and_cancel_asked_while_it_wakes_close_edit_once_it_runs(desk, ending):
    at = desk()
    _fall_silent(at.rig, at.owner)
    assert at.manager.layout_edit.start(at.unit)
    item = next(iter(at.edit.session.items()))
    item.set_geometry(item.current_global_rect.translated(25, 15))
    at.edit.session.notify_item_changed(item)
    assert at.edit.unsaved_changes and at.owner.returning
    assert (at.manager.layout_edit.save if ending == "save" else at.manager.layout_edit.cancel)()
    at.until(lambda: not at.edit.is_active)
    assert (at.layout()[0] is not None) is (ending == "save")
    _stands_still(at.rig, at.owner)


@pytest.mark.parametrize("stage", ("recovering", "fading_in"))
@pytest.mark.parametrize("through", ("edit", "slot"))
def test_a_save_on_a_waking_card_is_done_at_once_and_nothing_can_take_it_back(desk, monkeypatch, stage, through):
    """A pause a moment later used to drop the Save that waited, and a slot said "Not saved"."""
    from core.settings.layout_slots import stored_layout_slot

    at = desk()
    asked: list = []
    monkeypatch.setattr(at.edit, "_reload_request", asked.append)
    _fall_silent(at.rig, at.owner)
    assert at.manager.layout_edit.start(at.unit)
    item = next(iter(at.edit.session.items()))
    item.set_geometry(item.current_global_rect.translated(25, 15))
    at.edit.session.notify_item_changed(item)
    moved = item.current_global_rect
    at.until(lambda: at.owner._mode_transition_phase == stage)
    assert at.owner.returning
    at.manager.layout_slots.previews = SimpleNamespace(loaded=lambda *_args: None)
    assert at.manager.layout_edit.save() if through == "edit" else at.manager.layout_slots.save("1")
    placed = at.layout()[0]
    assert placed is not None and not at.edit.is_active
    assert through == "edit" or stored_layout_slot(at.settings.get_widgets_map(), "1") is not None
    at.owner.set_park_reason(PARK_REASON_PAUSED, True)
    _pump(at.rig, 0.3)
    at.owner.set_park_reason(PARK_REASON_PAUSED, False)
    at.owner.set_playing(True)
    _shown(at.rig, at.owner)
    assert at.owner.host.visualizer_item.presentation.outer_rect == moved.getRect()
    assert at.layout()[0] == placed and asked == []


def test_a_cancel_is_never_lost_to_what_parks_it_meanwhile(desk):
    at = desk()
    _fall_silent(at.rig, at.owner)
    assert at.manager.layout_edit.start(at.unit)
    assert at.manager.layout_edit.cancel()
    at.owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
    assert not at.edit.is_active


def test_a_layout_loaded_over_an_edit_on_a_waking_card_closes_it_at_once(desk, monkeypatch):
    from core.settings.layout_slots import save_layout_slot

    at = desk()
    at.settings.set_widgets_map(save_layout_slot(at.settings.get_widgets_map(), "1"))
    asked: list = []
    monkeypatch.setattr(at.manager, "_request_custom_layout_runtime_reload", lambda kind, **_kw: asked.append(kind))
    at.manager.layout_slots.previews = SimpleNamespace(loaded=lambda *_args: None)
    _fall_silent(at.rig, at.owner)
    place = at.owner.host.visualizer_item.presentation.outer_rect
    assert at.manager.layout_edit.start(at.unit)
    item = next(iter(at.edit.session.items()))
    item.set_geometry(item.current_global_rect.translated(25, 15))
    at.edit.session.notify_item_changed(item)
    assert at.manager.layout_slots.load("1") and asked == ["slot_load"]
    assert not at.edit.is_active
    _shown(at.rig, at.owner)
    assert at.owner.host.visualizer_item.presentation.outer_rect == place    # what Edit had moved is back


def test_a_paused_card_that_shows_its_one_frame_takes_nothing_to_do_later(desk):
    at = desk()
    _fall_silent(at.rig, at.owner)
    at.owner.set_park_reason(PARK_REASON_PAUSED, True)
    at.owner.set_display_power(False)
    at.owner.set_display_power(True)
    assert at.owner.park_state is ParkState.FRAME_OWED and at.owner.returning
    assert not at.owner.when_awake(lambda: None)


def test_a_glyph_that_comes_to_nothing_on_a_waking_card_leaves_no_edit_open(desk, monkeypatch):
    at = desk()
    _fall_silent(at.rig, at.owner)
    start = at.manager.layout_edit.start
    monkeypatch.setattr(at.manager.layout_edit, "start", lambda unit: (start(unit), at.edit._bindings.clear())[0])
    assert not at.glyph("close")                                         # its card is not on this display any more
    at.until(lambda: not at.edit.is_active)


def test_a_visualizer_that_stands_still_takes_its_dim_to_another_display(desk):
    at = desk()
    said = {"here": [], "there": []}
    there = visualizer_host_double(set_visualizer_quiet=lambda *dim: said["there"].append(dim))
    here = at.owner.host
    draw = here.set_visualizer_quiet
    here.set_visualizer_quiet = lambda *dim: (said["here"].append(dim), draw(*dim))
    try:
        _fall_silent(at.rig, at.owner)
        assert said["here"][-1][0] is True
        at.owner.set_host(there)
        assert said["here"][-1] == (False, 0.0) and said["there"] == [(True, 0.0)]      # as it is, no second fade
    finally:
        at.owner.set_host(here)
        del here.set_visualizer_quiet
