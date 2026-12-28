"""The edit glyphs a card shows under the pointer, outside Edit: close, restore size, child lock, rotate, move to the
display beside it, and the Studio.

The scene draws them and says which one was pressed (``press``). Everything a press relies on is looked up again here:
the card may have changed since it was drawn. Close, restore and child lock open Edit, or join the open one, and run the
overlay model's own action there, as its draft. Rotate never leaves the user in Edit (operator, 13 and 14 Nov): the turn
is saved within the same call. The arrow to another display is Edit's own transfer; pointing at it already prepares that
display (``point_at_arrow``). The Studio belongs to Settings: it takes the live camera with it.

A Visualizer that stands still because nothing plays wakes first, and the press goes on once it runs. It was judged when
it was made, so a Ctrl let go meanwhile takes nothing back.

``DisplayManager`` holds the owner. GUI thread only."""
from __future__ import annotations

import weakref
from typing import Any

from core.authored_clock import authored_now
from core.logging.logger import get_logger
from core.settings.framed_camera import spec_for_mode
from engine.edit_state import edit_open_on, takeover_blocks_layout, takeover_coordinator

logger = get_logger(__name__)

_VISUALIZER = "spotify_visualizer"
_ARROWS = {"transfer_left": "left", "transfer_right": "right"}
_ACTIONS = frozenset({"close", "restore", "rotate", "lock", "studio", *_ARROWS})


def _live_camera(state: Any, mode_id: str) -> dict[str, Any]:
    """Where the view stands at this moment, also in the middle of a flight."""
    from widgets.spotify_visualizer.view_orbit import FramedFlightMotion, framed_flight_position, view_pose_values

    now = authored_now()
    values = view_pose_values(state, mode_id, now)
    spec = spec_for_mode(mode_id)
    if spec is not None:
        position, fov = spec.key("camera_position"), spec.key("camera_fov")
        flight = getattr(state, "_view_framed_flight_motion", None)
        flies = isinstance(flight, FramedFlightMotion) and flight.mode_id == mode_id
        values[position] = list(framed_flight_position(flight, now) if flies else getattr(state, "_" + position))
        values[fov] = getattr(state, "_" + fov)
    return values


def _has_editable_children(scene: Any, widget_id: str) -> bool:
    item = scene.ordinary_widget_host.presentation_for_model_identity(widget_id)
    if item is None or not item.is_qt_alive:
        return False
    roles = item.item.property("customEditableChildRoles")
    if hasattr(roles, "toVariant"):
        roles = roles.toVariant()
    return isinstance(roles, (list, tuple)) and bool(roles)


class HoverEditGlyphs:
    """One manager's glyphs under the pointer."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self._is_moving = False         # an arrow's own press runs: the display it prepared stays prepared

    # What the glyphs offer --------------------------------------------------------------------------------------------
    def refresh_arrows(self) -> None:
        """Which sides the Visualizer can be moved to, on the display it is on."""
        manager = self._manager_ref()
        live = manager._live_quick_units()
        if not live:
            return
        source, neither = manager._quick_visualizer_unit, (False, False)
        options = (manager._quick_custom_layout_owner.visualizer_display_transfer_options(source)
                   if source in live else neither)
        for unit in live:
            unit.runtime.scene_controller.set_visualizer_display_transfer_available(
                *(options if unit is source else neither))

    def refresh_held(self) -> None:
        """Paused, or with the displays off, Edit is refused: the glyphs fade out, for a press would do nothing."""
        manager = self._manager_ref()
        held = manager._layout_edit_refused()
        for unit in manager._live_quick_units():
            try:
                unit.runtime.scene_controller.set_hover_edit_held(held)
            except Exception:
                logger.debug("[PAUSE] Hover Edit glyph hold failed screen=%s", unit.screen_index, exc_info=True)

    def point_at_arrow(self, source: Any, action: str, is_over: bool) -> bool:
        """The pointer comes to an arrow, and the display its press would move the Visualizer to is prepared; it goes,
        and that is released. A press opens Edit, which takes the glyphs away: that leaving releases nothing."""
        manager = self._manager_ref()
        layout = None if manager is None or manager._retired else manager._quick_custom_layout_owner
        if layout is None:
            return False
        if not is_over:
            return False if self._is_moving else layout.release_visualizer_display_preparation()
        if (source.is_retired or source not in manager.displays or source is not manager._quick_visualizer_unit
                or takeover_blocks_layout(manager) or layout.is_active):
            return False
        return layout.prepare_visualizer_display_transfer(source, _ARROWS[action])

    # A press ----------------------------------------------------------------------------------------------------------
    def press(self, source: Any, action: str, widget_id: str) -> bool:
        """Whether the press did something. Only while widgets take clicks (Interaction Mode, or Ctrl held)."""
        manager = self._manager_ref()
        if (manager is None or manager._retired or source.is_retired or source not in manager.displays
                or action not in _ACTIONS):
            return False
        if widget_id == _VISUALIZER and action not in {"studio", "rotate"} and takeover_blocks_layout(manager):
            return False
        state = source.runtime.scene_controller._input_state
        if (state is None or not state.admission_open or state.exiting or state.context_menu_active
                or not (state.interaction_mode_enabled or state.ctrl_held) or not state.always_show_glyphs):
            return False
        return self._run(source, action, widget_id)

    def _run(self, source: Any, action: str, widget_id: str) -> bool:
        manager = self._manager_ref()
        if manager is None or source.is_retired or source not in manager.displays:
            return False
        if action == "studio":
            return self._open_studio(manager, source, widget_id)
        if action in _ARROWS:
            return self._move(manager, source, action, widget_id)
        if action == "rotate":
            if widget_id == _VISUALIZER and takeover_blocks_layout(manager):
                return self._turn_expanded(manager, source)
            if not manager._quick_custom_layout_owner.is_editing:
                return self._turn(source, widget_id)
        return self._edit(manager, source, action, widget_id)

    def _visualizer_on(self, manager: Any, source: Any) -> Any | None:
        """The running Visualizer, if ``source`` is its display."""
        owner = manager._quick_visualizer_owner
        runs = owner is not None and not owner.is_retired and owner.is_started
        return owner if runs and source is manager._quick_visualizer_unit else None

    def _open_studio(self, manager: Any, source: Any, widget_id: str) -> bool:
        """The mode's Studio, a window of Settings: the engine ends these displays first, so it gets plain values."""
        from ui.settings_launch_targets import make_studio_launch_target
        from ui.studio.registry import has_studio

        visualizer = self._visualizer_on(manager, source) if widget_id == _VISUALIZER else None
        mode_id = "" if visualizer is None else str(visualizer.controller.mode_id)
        if not mode_id or not has_studio(mode_id):
            return False
        camera = _live_camera(visualizer.controller.presentation_state, mode_id)
        logger.info("[STUDIO] Live glyph accepted mode=%s camera_keys=%s; requesting Settings teardown", mode_id,
                    tuple(sorted(camera)))
        manager.settings_target_requested.emit(make_studio_launch_target(mode_id, camera))
        return True

    # Rotate -----------------------------------------------------------------------------------------------------------
    def _turn(self, source: Any, widget_id: str) -> bool:
        """The Visualizer's card, outside Edit: a direct session (Alt drag's: the Visualizer alone, with no overlay,
        guides or input block) runs Edit's own turn and saves it as it closes, with no rebuild. A direct gesture that is
        still held is saved on its own first."""
        manager = self._manager_ref()
        visualizer = None
        if manager is not None and widget_id == _VISUALIZER:
            visualizer = self._visualizer_on(manager, source)
        if visualizer is None or not visualizer.controller.presentation_policy.content_rotation_capable:
            return False
        layout = manager._quick_custom_layout_owner
        if visualizer.when_awake(lambda: self._turn(source, widget_id)):
            return True
        if not layout.visualizer_activation_idle:
            return False
        if layout.is_direct:
            manager._finish_direct_visualizer_session()
        if not manager._begin_quick_visualizer_gesture():
            return False
        turned = False
        try:
            session = layout.session
            item = next(iter(session.items()), None) if session is not None else None
            turned = item is not None and bool(layout.rotate_visualizer_content(item))
        finally:
            manager._finish_direct_visualizer_session()
        return turned and not layout.is_active

    def _turn_expanded(self, manager: Any, source: Any) -> bool:
        """The card inside the expanded view: Fullscreen Edit's own turn. Outside Edit it is opened, saved and closed
        within this call, so no frame shows it; inside Edit the turn is a step of the draft."""
        from core.expanded_visualizer_takeover import Phase     # never loaded before a view can be expanded

        visualizer, coordinator = self._visualizer_on(manager, source), takeover_coordinator(manager)
        if (visualizer is None or not visualizer.controller.presentation_policy.content_rotation_capable
                or coordinator is None or coordinator.phase is not Phase.EXPANDED):
            return False
        if visualizer.when_awake(lambda: self._run(source, "rotate", _VISUALIZER)):
            return True
        layout = manager._quick_custom_layout_owner
        was_editing = layout.is_editing
        if not was_editing and not layout.visualizer_activation_idle:
            return False                            # its Save would be refused, and the press must not strand Edit
        if not manager._start_quick_custom_layout_session(source):
            return False
        turned = False
        if layout.is_fullscreen:
            from rendering.quick.fullscreen_overlay_edit import is_card_item

            model = source.runtime.scene_controller.custom_layout_overlay.model
            row = next((index for index, item in enumerate(model._items) if is_card_item(item)), -1)
            turned = row >= 0 and bool(model.rotateContent(row))
        if was_editing:
            return turned
        if turned and manager._save_quick_custom_layout():
            return True
        if layout.is_editing:
            manager.cancel_custom_layout_session()
        return False

    # Edit's own actions -----------------------------------------------------------------------------------------------
    def _move(self, manager: Any, source: Any, action: str, widget_id: str) -> bool:
        if widget_id != _VISUALIZER or source is not manager._quick_visualizer_unit:
            return False
        layout = manager._quick_custom_layout_owner
        if not layout.visualizer_display_transfer_options(source)[tuple(_ARROWS).index(action)]:
            return False
        visualizer = manager._quick_visualizer_owner
        if visualizer is not None and visualizer.when_awake(lambda: self._run(source, action, widget_id),
                                                            given_up=layout.release_visualizer_display_preparation):
            return True
        self._is_moving = True
        try:
            moved = self._edit(manager, source, action, widget_id)
        finally:
            self._is_moving = False
        if not moved:
            layout.release_visualizer_display_preparation()
        return moved

    def _edit(self, manager: Any, source: Any, action: str, widget_id: str) -> bool:
        """Open Edit, or join the one that is open on this display, and run the overlay model's action on the card. An
        Edit this press opened is cancelled where the card is gone or cannot do it."""
        layout, scene = manager._quick_custom_layout_owner, source.runtime.scene_controller
        was_editing = edit_open_on(manager, source)
        if not manager._start_quick_custom_layout_session(source):
            return False

        def nothing_done() -> bool:
            if not was_editing:
                manager.cancel_custom_layout_session()
            return False

        session = layout.session
        shown_on = next((binding.identity for binding in layout._bindings.values() if binding.unit is source), None)
        card = next((item for item in session.items()
                     if item.current_display_identity == shown_on and item.source_key.widget_id == widget_id
                     and item.current_enabled and not item.removed and not item.profile_parked),
                    None) if session is not None and shown_on is not None else None
        if card is None:
            return nothing_done()
        if (action == "restore" and not card.size_reset_capable
                or action == "rotate" and not card.content_rotation_capable
                or action == "lock" and not _has_editable_children(scene, widget_id)):
            return nothing_done()
        if session.selected_item() is not card:
            session.select_item(card)
        model = scene.custom_layout_overlay.model
        row = next((index for index, item in enumerate(model._items) if item is card), -1)
        if row < 0:
            return nothing_done()
        if action == "close":
            model.closeItem(row)
            return True
        if action == "restore":
            return bool(model.restoreSize(row)) or nothing_done()
        if action == "rotate":
            return bool(model.rotateContent(row)) or nothing_done()
        if action == "lock":
            model.requestToggleChildEditLockForWidget(widget_id)
            return True
        try:
            moved = bool(model.transferItem(row, _ARROWS[action]))
        except Exception:
            nothing_done()
            raise
        return moved or nothing_done()


__all__ = ["HoverEditGlyphs"]
