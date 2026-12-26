"""Generation-scoped input admission for one Qt Quick display runtime."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent

from rendering.runtime_input import RuntimeInputOwner

from .state import QuickInputState


class QuickInputController(RuntimeInputOwner):
    """Apply shared product input policy without hot-path Settings/provider reads."""

    input_state_changed = Signal(object)
    scene_transform_admission_changed = Signal(bool)
    widget_glow_pressed = Signal(object, object)
    admitted_pointer_pressed = Signal(object, object)
    custom_layout_edit_requested = Signal()
    custom_layout_save_requested = Signal()
    custom_layout_cancel_requested = Signal()
    custom_layout_undo_requested = Signal()
    custom_layout_lock_requested = Signal()
    diagnostic_capture_requested = Signal()
    screen_capture_requested = Signal()        # Ctrl+\: the whole display, uncropped
    plain_orbit_cancel_requested = Signal(str)
    # Held-right pan over a pan-capable card (plan 1B.13): its start (rebase the press-scoped baseline), each move
    # (the pointer's global offset since the press) and its end (the live view pose's own save).
    scene_pan_started = Signal()
    scene_pan_requested = Signal(QPoint)
    scene_pan_finished = Signal()

    def __init__(
        self,
        *,
        screen_index: int,
        runtime_generation: int | None,
        interaction_mode_enabled: bool = False,
        ctrl_state_publisher: Callable[[bool], None] | None = None,
        custom_layout_active_provider: Callable[[], bool] | None = None,
        parent: QObject | None = None,
    ) -> None:
        # Quick owns interaction/Ctrl as event-updated generation-scoped facts.
        # Do not retain live providers here: passive pointer motion must never
        # query Settings or cross-display state at mouse polling frequency.
        super().__init__(
            parent,
            interaction_mode_provider=None,
            global_ctrl_held_provider=None,
            ctrl_state_publisher=ctrl_state_publisher,
            consume_control_key=True,
        )
        self._state = QuickInputState(
            screen_index=int(screen_index),
            runtime_generation=(
                None if runtime_generation is None else int(runtime_generation)
            ),
            interaction_mode_enabled=bool(interaction_mode_enabled),
        )
        self._custom_layout_active_provider = custom_layout_active_provider
        self._scene_transform_enabled = False
        self._scene_transform_mode = ""
        self._projected_mode = ""           # the mode the last capability projection was for (framed or freeform)
        self._scene_pan_origin: QPoint | None = None   # held-right pan: the global press point while it pans

    def set_scene_transform_enabled(self, enabled: bool, *, mode_id: str = "") -> None:
        """Event-published descriptor capability, with no passive Settings reads. ``mode_id`` is the mode the
        projection is for, framed or not: a mode edge ends a held orbit (``'mode'``) even between two freeform modes
        (Sphere and Extruded Spectrum), whose scene transform stays off on both sides of the switch."""
        enabled = bool(enabled)
        projected = str(mode_id)
        mode_switched = bool(self._projected_mode) and projected != self._projected_mode
        self._projected_mode = projected
        mode_id = projected if enabled else ""
        changed = self._scene_transform_enabled != enabled or self._scene_transform_mode != mode_id
        if mode_switched or (self._scene_transform_enabled and (not enabled or self._scene_transform_mode != mode_id)):
            self.plain_orbit_cancel_requested.emit('mode')
            self._end_visualizer_gesture()
            if self._view_orbit_drag is not None:
                self._view_orbit_drag = None
                self._finish_view_orbit_if_idle()
        self._scene_transform_enabled = enabled
        self._scene_transform_mode = str(mode_id) if enabled else ""
        if changed:
            self.scene_transform_admission_changed.emit(enabled)

    @property
    def scene_transform_enabled(self) -> bool:
        return self._scene_transform_enabled

    @property
    def plain_orbit_admitted(self) -> bool:
        # Every orbiting 3D mode (framed or freeform: the descriptor's view_orbit_settings, published as
        # view-orbit admission) takes held-left orbit; the framed scene transform is a separate capability.
        state = self._state
        return bool(state.admission_open and not state.exiting and not state.context_menu_active
                    and self._view_orbit_enabled
                    and (state.interaction_mode_enabled or state.ctrl_held))

    def begin_plain_orbit(self, position) -> bool:
        """Promote a retained-UI-declined press into the single orbit owner."""
        if not self.plain_orbit_admitted:
            return False
        from PySide6.QtCore import QPointF
        self._view_orbit_drag = QPointF(position)
        return True

    def finish_plain_orbit(self, *, settle: bool = True) -> None:
        if self._view_orbit_drag is not None:
            self._view_orbit_drag = None
            if settle:
                self._finish_view_orbit_if_idle()

    @property
    def plain_pan_admitted(self) -> bool:
        """Held-right pan (plan 1B.13): the held-left orbit's admission (not in Edit, not exiting, no menu open,
        interaction or Ctrl mode) on a mode whose scene pans (its descriptor's ``scene_transform_settings``)."""
        return bool(self.plain_orbit_admitted and self._scene_transform_enabled)

    def begin_plain_pan(self, global_origin: QPoint) -> bool:
        """Promote a held right press past the drag distance into the scene pan (the window owns capture)."""
        if not self.plain_pan_admitted:
            return False
        self._scene_pan_origin = QPoint(global_origin)
        self.scene_pan_started.emit()
        return True

    def finish_plain_pan(self) -> None:
        if self._scene_pan_origin is not None:
            self._scene_pan_origin = None
            self.scene_pan_finished.emit()

    def finish_pointer_gestures(self) -> None:
        """Settle held pointer gestures at an input ownership or window lifecycle edge."""
        self.finish_plain_orbit()
        self.finish_plain_pan()
        self._end_visualizer_gesture()

    def request_context_menu_at(self, global_point: QPoint) -> bool:
        """A held-right press over a pan-capable card released without a pan: the retained menu opens at the
        release point through the one ``context_menu_requested`` route (plan 1B.13)."""
        if not self._state.admission_open or self._state.exiting:
            return False
        self.context_menu_requested.emit(QPoint(global_point))
        return True

    def cancel_view_orbit_for_camera_reset(self) -> None:
        self.plain_orbit_cancel_requested.emit('reset')
        super().cancel_view_orbit_for_camera_reset()

    def set_view_orbit_enabled(self, enabled: bool) -> None:
        if not enabled:
            self.plain_orbit_cancel_requested.emit('admission')
        super().set_view_orbit_enabled(enabled)

    def eventFilter(self, watched, event) -> bool:
        # Installed only while Edit is active on a framed scene. Qt Quick's
        # retained wheel delivery precedes wheelEvent, so intercept that narrow
        # Alt pose gesture before QML can also resize its outer card.
        kind = event.type()
        if kind == QEvent.Type.Wheel:
            return self.handle_framed_scene_wheel(event)
        if kind == QEvent.Type.MouseButtonPress:
            return self.handle_framed_scene_press(event)
        if self.framed_scene_gesture_active:
            if kind == QEvent.Type.MouseMove:
                return self.handle_mouse_move(event)
            if kind == QEvent.Type.MouseButtonRelease:
                return self.handle_mouse_release(event)
        return False

    @property
    def framed_scene_gesture_active(self) -> bool:
        return bool(self._state.admission_open and self._scene_transform_enabled
                    and (self._view_orbit_drag is not None or self._visualizer_drag_origin is not None))

    def handle_framed_scene_press(self, event: QMouseEvent) -> bool:
        """Edit retains geometry handles; Alt over a framed scene owns its pose."""
        if not (self._state.admission_open and self._scene_transform_enabled
                and event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton)
                and self._alt_gesture_on_visualizer(event.modifiers(), event.position(), True)):
            return False
        return super().handle_mouse_press(event, global_ctrl_held=True)

    def handle_framed_scene_wheel(self, event) -> bool:
        if not (self._state.admission_open and self._scene_transform_enabled
                and self._alt_gesture_on_visualizer(event.modifiers(), event.position(), True)):
            return False
        return super().handle_wheel(event, global_ctrl_held=True)

    @property
    def screen_index(self) -> int:
        return self._state.screen_index

    @property
    def runtime_generation(self) -> int | None:
        return self._state.runtime_generation

    @property
    def input_state(self) -> QuickInputState:
        return self._state

    @property
    def passive_mouse_move_requires_routing(self) -> bool:
        """Whether pointer motion can still trigger the non-interaction exit gesture."""

        state = self._state
        if state.admission_open and (self._view_orbit_drag is not None
                                     or self._visualizer_drag_origin is not None
                                     or self._scene_pan_origin is not None):
            return True                       # an orbit, move or pan follows the pointer in any mode
        return bool(
            state.admission_open
            and not state.exiting
            and not state.context_menu_active
            and not state.interaction_mode_enabled
            and not state.ctrl_held
        )

    def set_interaction_mode_enabled(self, enabled: bool) -> bool:
        """Publish event-driven interaction admission; never re-read Settings here."""

        if not self._state.admission_open:
            return False
        return self._publish_state(interaction_mode_enabled=bool(enabled))

    def is_interaction_mode_enabled(self) -> bool:
        return bool(self._state.interaction_mode_enabled)

    def configure_widget_glow(
        self,
        *,
        on_hover: bool,
        on_click: bool,
        intensity: float,
        color: tuple[int, int, int, int],
        distance: float = 14.0,
        jedi_mode: bool = False,
        always_show_glyphs: bool = True,
        show_3d_control_hints: bool = True,
    ) -> bool:
        """Cache resolved presentation options at the Settings event boundary."""

        if not self._state.admission_open:
            return False
        level = float(intensity)
        if not 0.0 <= level <= 1.0:
            raise ValueError("widget glow intensity must be in [0, 1]")
        distance_px = float(distance)
        if not 6.0 <= distance_px <= 48.0:
            raise ValueError("widget glow distance must be in [6, 48] pixels")
        if len(color) != 4 or any(not 0 <= channel <= 255 for channel in color):
            raise ValueError("widget glow requires four RGBA channels in [0, 255]")
        return self._publish_state(
            widget_glow_on_hover=bool(on_hover),
            widget_glow_on_click=bool(on_click),
            widget_glow_intensity=level,
            widget_glow_distance=distance_px,
            widget_glow_color=tuple(int(channel) for channel in color),
            widget_glow_jedi_mode=bool(jedi_mode),
            always_show_glyphs=bool(always_show_glyphs),
            show_3d_control_hints=bool(show_3d_control_hints),
        )

    def set_ctrl_held(self, held: bool) -> None:
        """Publish this display's Ctrl contribution to the shared coordinator."""

        has_shared_publisher = self._ctrl_state_publisher is not None
        super().set_ctrl_held(held)
        if not has_shared_publisher:
            self.set_shared_ctrl_held(bool(held))

    def set_shared_ctrl_held(self, held: bool) -> bool:
        """Accept the coordinator's event-driven global Ctrl truth."""

        if not self._state.admission_open:
            return False
        return self._publish_state(ctrl_held=bool(held))

    def is_ctrl_mode_active(self) -> bool:
        return bool(self._state.ctrl_held)

    def set_context_menu_active(self, active: bool) -> None:
        super().set_context_menu_active(active)
        self._publish_state(context_menu_active=bool(active))

    def handle_key_press(self, event: QKeyEvent) -> bool:
        if not self._state.admission_open:
            return not self._is_media_key(event)          # Windows', at every moment of ours
        provider = self._custom_layout_active_provider
        custom_active = bool(provider is not None and provider())
        if (custom_active and event.key() == Qt.Key.Key_Z
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier):
            # One physical press, never auto-repeat one of the three undo steps. Outside
            # Edit, the existing plain-Z previous-image shortcut is untouched.
            if not event.isAutoRepeat():
                self.custom_layout_undo_requested.emit()
            return True
        if (custom_active and event.key() == Qt.Key.Key_L
                and event.modifiers() == Qt.KeyboardModifier.NoModifier):
            # Edit chrome only; never toggle ordinary widget enabled/visible state.
            if not event.isAutoRepeat():
                self.custom_layout_lock_requested.emit()
            return True
        if custom_active and event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            self.custom_layout_save_requested.emit()
            return True
        if custom_active and event.key() == Qt.Key.Key_Escape:
            if not self._takes_escape(event):
                self.custom_layout_cancel_requested.emit()
            return True
        if custom_active and (self.is_expand_toggle_key(event) or self.is_pause_toggle_key(event)):
            # Edit never shows an expanded or paused state: V and P are consumed and do nothing there.
            return True
        # Development/diagnostic-only, single physical key edge. No subscription,
        # polling or readback in the compiled release build.
        if event.key() == Qt.Key.Key_Backslash:
            from .diagnostic_capture import capture_allowed
            if capture_allowed():
                if not event.isAutoRepeat():
                    held = event.modifiers()
                    # Ctrl without Alt: where \ is typed with AltGr, Windows reports Ctrl+Alt for a plain \.
                    if held & Qt.KeyboardModifier.ControlModifier and not held & Qt.KeyboardModifier.AltModifier:
                        self.screen_capture_requested.emit()
                    else:
                        self.diagnostic_capture_requested.emit()
                return True
        return super().handle_key_press(event)

    def handle_key_release(self, event: QKeyEvent) -> bool:
        if not self._state.admission_open:
            return True
        return super().handle_key_release(event)

    def handle_mouse_press(
        self,
        event: QMouseEvent,
        global_ctrl_held: bool = False,
    ) -> bool:
        if not self._state.admission_open:
            return True
        handled = super().handle_mouse_press(event, global_ctrl_held)
        state = self._state
        # Every admitted press (independent of Click-Glow) can dismiss a widget's
        # transient action popup when it lands outside that widget. A press inside
        # the widget is left to the widget's own in-bounds scrim.
        self.admitted_pointer_pressed.emit(state, event.position())
        if (
            not handled and state.widget_glow_on_click
            and state.admission_open and not state.exiting
            and not state.context_menu_active
            and (state.interaction_mode_enabled or state.ctrl_held)
        ):
            self.widget_glow_pressed.emit(state, event.position())
        return handled

    def handle_custom_layout_context_press(self, event: QMouseEvent) -> bool:
        """Open the normal retained context menu while CUSTOM owns pointer input.

        CUSTOM suppresses ordinary runtime pointer semantics at the native window
        boundary, but the product context menu remains an editor command surface.
        Keep this path deliberately narrower than ``handle_mouse_press``: no exit
        gesture, widget-glow publication, family action, or other runtime semantic
        is admitted here.
        """

        if not self._state.admission_open or event.button() != Qt.MouseButton.RightButton:
            return False
        self.context_menu_requested.emit(self._global_mouse_point(event))
        return True

    def handle_mouse_move(
        self,
        event: QMouseEvent,
        global_ctrl_held: bool = False,
    ) -> bool:
        if not self._state.admission_open:
            return True
        if self._scene_pan_origin is not None:
            self.scene_pan_requested.emit(self._global_mouse_point(event) - self._scene_pan_origin)
            return True
        return super().handle_mouse_move(event, global_ctrl_held)

    def handle_mouse_release(
        self,
        event: QMouseEvent,
        global_ctrl_held: bool = False,
    ) -> bool:
        if not self._state.admission_open:
            return True
        return super().handle_mouse_release(event, global_ctrl_held)

    def handle_mouse_double_click(self, event: QMouseEvent) -> bool:
        if not self._state.admission_open:
            return True
        # Replacement admission owns the event before any presentation-specific
        # inspection. Apart from preserving the neutral RuntimeInputOwner contract,
        # this is important because stale/replacement events are intentionally
        # opaque to callers and must be consumable without dereferencing them.
        if self._should_suppress_runtime_pointer_input("mouseDoubleClickEvent"):
            return True
        if (
            event.button() == Qt.MouseButton.RightButton
            and not event.modifiers() & Qt.KeyboardModifier.AltModifier
        ):
            # The first right press may have opened the retained context menu.
            # Double-right is an explicit editor shortcut, so bypass the neutral
            # next-image double-click fallback and let the product owner dismiss
            # that menu before entering the one existing CUSTOM session.
            self.custom_layout_edit_requested.emit()
            return True
        return super().handle_mouse_double_click(event)

    def handle_wheel(self, event, global_ctrl_held: bool = False) -> bool:
        if not self._state.admission_open:
            return False
        return super().handle_wheel(event, global_ctrl_held)

    def close_input(self) -> bool:
        """Close admission before scene/window retirement begins."""

        if not self._state.admission_open:
            return False
        self.plain_orbit_cancel_requested.emit('close')
        super().cleanup()
        self.set_scene_transform_enabled(False)
        self._custom_layout_active_provider = None
        self._publish_state(
            admission_open=False,
            interaction_mode_enabled=False,
            ctrl_held=False,
            context_menu_active=False,
        )
        return True

    def describe_input_state(self) -> dict[str, object]:
        state = self._state.as_dict()
        state["interaction_owner"] = "event_cached"
        state["ctrl_owner"] = "event_cached_shared"
        state["passive_mouse_move_requires_routing"] = (
            self.passive_mouse_move_requires_routing
        )
        return state

    def _request_exit(self) -> None:
        self._exiting = True
        self._publish_state(exiting=True)
        self.exit_requested.emit()

    def _publish_state(self, **changes: object) -> bool:
        next_state = replace(self._state, **changes)
        if next_state == self._state:
            return False
        self._state = next_state
        self.input_state_changed.emit(next_state)
        return True
