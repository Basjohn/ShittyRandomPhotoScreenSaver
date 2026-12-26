"""Presentation-neutral runtime keyboard and pointer input ownership."""

from __future__ import annotations

from collections.abc import Callable
import math
import time

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent

from core.logging.logger import get_logger


logger = get_logger(__name__)


_pointer_input_suppressed_until_ts = 0.0
_pointer_input_suppression_reason = ""


def suppress_runtime_pointer_input(
    duration_ms: int = 700,
    *,
    reason: str = "",
) -> None:
    """Arm the process-wide pointer guard across a runtime replacement, or past a click that did its one thing: no press
    reaches a window's own actions or its scene."""

    global _pointer_input_suppressed_until_ts
    global _pointer_input_suppression_reason

    duration_sec = max(0.0, float(duration_ms) / 1000.0)
    _pointer_input_suppressed_until_ts = max(
        _pointer_input_suppressed_until_ts,
        time.monotonic() + duration_sec,
    )
    _pointer_input_suppression_reason = str(reason or "").strip()


def clear_runtime_pointer_input_suppression() -> None:
    """Clear the replacement pointer guard (primarily for deterministic tests)."""

    global _pointer_input_suppressed_until_ts
    global _pointer_input_suppression_reason

    _pointer_input_suppressed_until_ts = 0.0
    _pointer_input_suppression_reason = ""


def runtime_pointer_input_is_suppressed(
    source: str,
    *,
    screen_index: int | str = "?",
) -> bool:
    """Return whether one pointer event belongs to the replacement guard window."""

    deadline = float(_pointer_input_suppressed_until_ts or 0.0)
    if deadline <= 0.0:
        return False
    now = time.monotonic()
    if now >= deadline:
        clear_runtime_pointer_input_suppression()
        return False
    logger.debug(
        "[INPUT_GUARD] Suppressed %s on screen=%s during runtime recreation "
        "(reason=%s, remaining_ms=%.1f)",
        source,
        screen_index,
        _pointer_input_suppression_reason or "unspecified",
        max(0.0, (deadline - now) * 1000.0),
    )
    return True


#: How long after the waking input, and after the displays' return, a key or click still belongs to the wake.
WAKE_GUARD_S = 0.7

_wake_dark = False          # the displays are off
_wake_taken = False         # this dark spell's first key or click has been taken
_wake_until = 0.0

#: How long after an Auto-Resume a click or wheel still belongs to it: PAUSED is still lifting, and a hand on its way to
#: it would press what lies beneath, or pause again on the Pause glyph. Keys keep ``WAKE_GUARD_S``.
RESUME_CLICK_GUARD_S = 1.5

_clicks_until = 0.0


def note_auto_resume() -> None:
    """An input is ending a pause by Auto-Resume On Activity (decision 20), told before it reaches a window: it does
    nothing else (``waking_input``)."""

    global _wake_until, _clicks_until

    now = time.monotonic()
    _wake_until = max(_wake_until, now + WAKE_GUARD_S)
    _clicks_until = max(_clicks_until, now + RESUME_CLICK_GUARD_S)


def note_display_power(on: bool) -> None:
    """The console display power edge (``ScreensaverEngine._on_display_power_changed``), for ``waking_input``."""

    global _wake_dark, _wake_taken, _wake_until

    if not on:
        _wake_dark, _wake_taken, _wake_until = True, False, 0.0
    elif _wake_dark:
        _wake_dark = False
        _wake_until = max(_wake_until, time.monotonic() + WAKE_GUARD_S)


def forget_display_wake() -> None:
    """No dark spell and no guard (deterministic tests)."""

    global _wake_dark, _wake_taken, _wake_until, _clicks_until

    _wake_dark, _wake_taken, _wake_until, _clicks_until = False, False, 0.0, 0.0


def waking_input(source: str, *, screen_index: int | str = "?") -> bool:
    """Whether this key, click or wheel only wakes the displays (decision 17 of
    ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``) or only ended a pause (decision 20).

    Windows may deliver the waking input before or after it says the displays are on, so the first one of a dark spell
    is taken, and any within ``WAKE_GUARD_S`` of it or of the displays' return. Only the first: a display state that is
    wrong never blocks input. Callers let through what exits the saver."""

    global _wake_taken, _wake_until

    now = time.monotonic()
    if _wake_dark and not _wake_taken:
        _wake_taken = True
        _wake_until = now + WAKE_GUARD_S
    if now >= (_wake_until if source == "keyPressEvent" else max(_wake_until, _clicks_until)):
        return False
    logger.info("[INPUT_GUARD] %s on screen=%s only woke the displays or ended the pause", source, screen_index)
    return True


class RuntimeInputOwner(QObject):
    """Own shared runtime hotkeys and exit gestures for any presentation host."""

    exit_requested = Signal()
    next_image_requested = Signal()
    previous_image_requested = Signal()
    cycle_transition_requested = Signal()
    play_pause_requested = Signal()
    pointer_moved = Signal()        # every pointer move, before any gesture or exit rule (AUTO-PAUSE's idle stamp)
    home_play_pause_requested = Signal()
    previous_track_requested = Signal()
    next_track_requested = Signal()
    slider_volume_up_requested = Signal()
    slider_volume_down_requested = Signal()
    global_volume_up_requested = Signal()
    global_volume_down_requested = Signal()
    global_mute_toggle_requested = Signal()
    context_menu_requested = Signal(QPoint)
    layout_slot_load_requested = Signal(str)
    layout_slot_save_requested = Signal(str)
    layout_slot_preview_dismiss_requested = Signal()    # Esc while a layout slot's preview shows, on any display
    # V: toggle the Expanded (fullscreen) Visualizer, one physical press. The product owner
    # routes it to the expand/collapse glyph's own press, with every admission rule it has.
    visualizer_expand_toggle_requested = Signal()
    pause_toggle_requested = Signal()       # P: the overlay Pause glyph's own toggle, one physical press
    # While a 3D freeform Visualizer is shown: W/A/S/D publish the held keys' combined direction
    # (turn, tilt) whenever it changes (the view turns at a steady rate while held, whatever the
    # OS key repeat does); an Alt + left drag on it in interaction/Ctrl mode steps it (a step per
    # DRAG_PIXELS_PER_STEP pixels); orbiting finishes once no key is held and no drag is on.
    view_orbit_rates_changed = Signal(float, float)
    # EB framed flight: yaw, pitch, strafe, travel. One logical-clock motion, not OS repeats.
    view_framed_flight_rates_changed = Signal(float, float, float, float)
    view_orbit_requested = Signal(float, float)
    view_orbit_finished = Signal()
    view_camera_reset_requested = Signal()
    view_auto_rotate_toggle_requested = Signal()   # O: the 3D view turns or stops at its Auto Rotate Speed
    VIEW_ORBIT_DRAG_PIXELS_PER_STEP = 4.0
    # On the same shown 3D Visualizer, Alt + right drag moves it and Alt + wheel resizes it,
    # outside Edit (in interaction or Ctrl mode, like the orbit): the move as the pointer's
    # global offset since the press (and its global position), the resize one wheel step at a
    # time. The gesture finishes at the drag's release, or when Alt is released after wheeling.
    visualizer_move_started = Signal()
    visualizer_move_requested = Signal(QPoint, QPoint)
    visualizer_scale_requested = Signal(int)
    visualizer_gesture_finished = Signal()

    MOUSE_EXIT_THRESHOLD = 10
    # The camera moves around the scene: W up over it, S down, A left, D right.
    _VIEW_ORBIT_KEYS = {
        Qt.Key.Key_W: (0, 1), Qt.Key.Key_S: (0, -1), Qt.Key.Key_A: (1, 0), Qt.Key.Key_D: (-1, 0),
    }
    _VIEW_ORBIT_VK = {0x57: Qt.Key.Key_W, 0x53: Qt.Key.Key_S, 0x41: Qt.Key.Key_A, 0x44: Qt.Key.Key_D}
    _FLIGHT_KEYS = frozenset((Qt.Key.Key_W, Qt.Key.Key_A, Qt.Key.Key_S, Qt.Key.Key_D,
                             Qt.Key.Key_Q, Qt.Key.Key_E))
    _FLIGHT_VK = {0x57: Qt.Key.Key_W, 0x41: Qt.Key.Key_A, 0x53: Qt.Key.Key_S,
                  0x44: Qt.Key.Key_D, 0x51: Qt.Key.Key_Q, 0x45: Qt.Key.Key_E}

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        interaction_mode_provider: Callable[[], bool] | None = None,
        global_ctrl_held_provider: Callable[[], bool] | None = None,
        ctrl_state_publisher: Callable[[bool], None] | None = None,
        consume_control_key: bool = False,
    ) -> None:
        super().__init__(parent)
        self._interaction_mode_provider = interaction_mode_provider
        self._global_ctrl_held_provider = global_ctrl_held_provider
        self._ctrl_state_publisher = ctrl_state_publisher
        self._consume_control_key = bool(consume_control_key)
        self._mouse_press_pos: QPoint | None = None
        self._mouse_press_time = 0.0
        self._last_mouse_pos: QPoint | None = None
        self._initial_mouse_pos: QPoint | None = None
        self._ctrl_held = False
        self._exit_gesture_active = False
        self._exiting = False
        self._context_menu_active = False
        self._layout_slot_preview_shown = False
        self._escape_taken = False           # the last Esc press closed a preview: its repeats do nothing
        self._view_orbit_enabled = False
        self._view_orbit_held: set[Qt.Key] = set()
        self._framed_flight_enabled = False
        self._framed_flight_held: set[Qt.Key] = set()
        self._framed_shift = False
        # Whether a scene point lies on the shown Visualizer (set by the display's runtime).
        self._view_orbit_hit_test: Callable[[QPointF], bool] | None = None
        self._view_orbit_drag: QPointF | None = None      # the last drag position while dragging
        self._visualizer_drag_origin: QPoint | None = None   # Alt + right drag: the global press point
        self._visualizer_wheeling = False                    # Alt + wheel steps since Alt went down
        self._waking_key: int | None = None                  # the key that woke the displays, while it repeats

    def is_interaction_mode_enabled(self) -> bool:
        provider = self._interaction_mode_provider
        if provider is None:
            return False
        try:
            return bool(provider())
        except Exception:
            logger.exception("[RUNTIME_INPUT] Interaction-mode provider failed")
            return False

    def set_ctrl_held(self, held: bool) -> None:
        normalized = bool(held)
        self._ctrl_held = normalized
        publisher = self._ctrl_state_publisher
        if publisher is not None:
            try:
                publisher(normalized)
            except Exception:
                logger.exception("[RUNTIME_INPUT] Ctrl-state publisher failed")

    def is_ctrl_held(self) -> bool:
        return self._ctrl_held

    def _global_ctrl_held(self) -> bool | None:
        """Coordinator Ctrl state, or None when no cross-display coordinator wired."""

        provider = self._global_ctrl_held_provider
        if provider is None:
            return None
        try:
            return bool(provider())
        except Exception:
            logger.exception("[RUNTIME_INPUT] Global Ctrl-state provider failed")
            return None

    def is_ctrl_mode_active(self) -> bool:
        if self._ctrl_held:
            return True
        global_state = self._global_ctrl_held()
        return bool(global_state) if global_state is not None else False

    def clicks_reach_scene(self) -> bool:
        """Interaction mode, or Ctrl held: a click is the scene's. Elsewhere it exits the saver."""
        return self.is_interaction_mode_enabled() or self.is_ctrl_mode_active()

    def set_context_menu_active(self, active: bool) -> None:
        self._context_menu_active = bool(active)

    def set_layout_slot_preview_shown(self, shown: bool) -> None:
        """Event-published fact: a layout slot's preview shows on some display, and the next Esc only closes it."""
        self._layout_slot_preview_shown = bool(shown)

    def _escape_closes_preview(self, event: QKeyEvent) -> bool:
        return self._layout_slot_preview_shown or (event.isAutoRepeat() and self._escape_taken)

    def _takes_escape(self, event: QKeyEvent) -> bool:
        """Esc closes the layout slots' previews and does nothing else; held, it stays that one press."""
        taken = self._escape_closes_preview(event)
        if taken and not event.isAutoRepeat():
            self.layout_slot_preview_dismiss_requested.emit()
        self._escape_taken = taken
        return taken

    def set_view_orbit_enabled(self, enabled: bool) -> None:
        """Event-published fact: a 3D mode owns camera keys; routing is mode-scoped."""
        enabled = bool(enabled)
        if not enabled:
            self.set_framed_flight_enabled(False)
        if not enabled and self._view_orbiting():
            self._let_go_of_orbit_keys()
            self._view_orbit_drag = None
            self.view_orbit_finished.emit()
        if not enabled:
            self._end_visualizer_gesture()
        self._view_orbit_enabled = enabled

    def set_framed_flight_enabled(self, enabled: bool) -> None:
        """Only the framed EB physical-camera mode. Freeform 3D keeps legacy WASD orbit."""
        enabled = bool(enabled)
        if enabled and not self._framed_flight_enabled and self._view_orbit_held:
            # Legacy freeform key holds must not become phantom EB orbit intent.
            self._let_go_of_orbit_keys()
        if not enabled and self._framed_flight_held:
            self._let_go_of_flight_keys()
            self._finish_view_orbit_if_idle()
        self._framed_flight_enabled = enabled

    def _let_go_of_orbit_keys(self) -> None:
        """Forget the held orbit keys and say so (zero rates): whoever follows the rates hears no release for them."""
        if self._view_orbit_held:
            self._view_orbit_held.clear()
            self.view_orbit_rates_changed.emit(0.0, 0.0)

    def _let_go_of_flight_keys(self) -> None:
        """``_let_go_of_orbit_keys``, for the framed camera's flight."""
        self._framed_shift = False
        if self._framed_flight_held:
            self._framed_flight_held.clear()
            self.view_framed_flight_rates_changed.emit(0.0, 0.0, 0.0, 0.0)

    def _framed_flight_rates(self) -> tuple[float, float, float, float]:
        """EB flight: ordinary WASD translates, Shift+WASD rotates; Q/E always yaw.

        Transitioning Shift while keys are held changes their *role*, not their
        identity. Rates remain logical-clock driven and freeform mode stays separate.
        """
        from core.settings.framed_camera import held_flight_rates

        return held_flight_rates({key.name[-1].lower() for key in self._framed_flight_held}, self._framed_shift)

    def _flight_key(self, event: QKeyEvent) -> Qt.Key | None:
        key = event.key()
        if key in self._FLIGHT_KEYS:
            return Qt.Key(key)
        try:
            return self._FLIGHT_VK.get(int(event.nativeVirtualKey() or 0))
        except Exception:
            return None

    def set_view_orbit_hit_test(self, hit_test: Callable[[QPointF], bool] | None) -> None:
        """The display runtime's test for a scene point on its shown Visualizer (None at retirement)."""
        self._view_orbit_hit_test = hit_test
        if hit_test is None:
            self._view_orbit_drag = None

    def cancel_view_orbit_for_camera_reset(self) -> None:
        """Discard held-key and drag intent; reset must not resume the old orbit."""
        self._let_go_of_orbit_keys()
        self._let_go_of_flight_keys()
        self._view_orbit_drag = None
        self._end_visualizer_gesture()

    def _held_view_orbit_rates(self) -> tuple[float, float]:
        turn = sum(self._VIEW_ORBIT_KEYS[key][0] for key in self._view_orbit_held)
        tilt = sum(self._VIEW_ORBIT_KEYS[key][1] for key in self._view_orbit_held)
        return float(turn), float(tilt)

    def _view_orbiting(self) -> bool:
        return bool(self._view_orbit_held or self._framed_flight_held) or self._view_orbit_drag is not None

    @classmethod
    def view_orbit_drag_steps(cls, delta_x: float, delta_y: float) -> tuple[float, float]:
        """Convert a physical drag delta through the one shared orbit gesture scale."""

        step = cls.VIEW_ORBIT_DRAG_PIXELS_PER_STEP
        return float(delta_x) / step, float(delta_y) / step

    def _finish_view_orbit_if_idle(self) -> None:
        if not self._view_orbiting():
            self.view_orbit_finished.emit()

    def _alt_gesture_on_visualizer(self, modifiers, position: QPointF, ctrl_mode_active: bool) -> bool:
        """Alt held over the shown 3D Visualizer, in interaction or Ctrl mode."""
        hit_test = self._view_orbit_hit_test
        return bool(
            self._view_orbit_enabled
            and hit_test is not None
            and modifiers & Qt.KeyboardModifier.AltModifier
            and (self.is_interaction_mode_enabled() or ctrl_mode_active)
            and hit_test(position)
        )

    def _starts_view_orbit_drag(self, event: QMouseEvent, ctrl_mode_active: bool) -> bool:
        return (event.button() == Qt.MouseButton.LeftButton
                and self._alt_gesture_on_visualizer(event.modifiers(), event.position(), ctrl_mode_active))

    def _visualizer_gesture_active(self) -> bool:
        return self._visualizer_drag_origin is not None or self._visualizer_wheeling

    def _end_visualizer_gesture(self) -> None:
        """End any direct Visualizer gesture (finished once, by whichever part ends last)."""
        active = self._visualizer_gesture_active()
        self._visualizer_drag_origin = None
        self._visualizer_wheeling = False
        if active:
            self.visualizer_gesture_finished.emit()

    def handle_wheel(self, event: QWheelEvent, global_ctrl_held: bool = False) -> bool:
        """Alt + wheel over the shown 3D Visualizer resizes it (before its volume wheel)."""
        if self._should_suppress_runtime_pointer_input("wheelEvent"):
            return False
        ctrl_mode_active = self.is_ctrl_mode_active() or bool(global_ctrl_held)
        if not self._alt_gesture_on_visualizer(event.modifiers(), event.position(), ctrl_mode_active):
            return False
        # With Alt held Qt may report the vertical wheel as horizontal.
        delta = event.angleDelta()
        step = self.wheel_angle_step(delta.x(), delta.y())
        if step:
            self._visualizer_wheeling = True
            self.visualizer_scale_requested.emit(step)
        return True

    @staticmethod
    def wheel_angle_step(delta_x: int, delta_y: int) -> int:
        """Preserve Qt's signed wheel delta, including its Alt axis remapping."""
        return int(delta_y or delta_x)

    def is_view_orbit_enabled(self) -> bool:
        return self._view_orbit_enabled

    def _view_orbit_key(self, event: QKeyEvent) -> Qt.Key | None:
        key = event.key()
        if key in self._VIEW_ORBIT_KEYS:
            return Qt.Key(key)
        try:
            return self._VIEW_ORBIT_VK.get(int(event.nativeVirtualKey() or 0))
        except Exception:
            return None

    def is_context_menu_active(self) -> bool:
        return self._context_menu_active

    @staticmethod
    def is_expand_toggle_key(event: QKeyEvent) -> bool:
        """The V key (by key, text or native virtual key, like the other letter hotkeys)."""
        return RuntimeInputOwner._is_letter_key(event, Qt.Key.Key_V, "v", 0x56)

    @staticmethod
    def is_pause_toggle_key(event: QKeyEvent) -> bool:
        """The P key: pauses the saver, or resumes a user or AUTO-PAUSE pause."""
        return RuntimeInputOwner._is_letter_key(event, Qt.Key.Key_P, "p", 0x50)

    @staticmethod
    def _is_letter_key(event: QKeyEvent, key: Qt.Key, text: str, native: int) -> bool:
        if event.key() == key:
            return True
        try:
            if (event.text() or "").lower() == text:
                return True
        except Exception:
            pass
        try:
            return int(event.nativeVirtualKey() or 0) == native
        except Exception:
            return False

    _SHORTCUT_KEYS = frozenset({
        Qt.Key.Key_Z, Qt.Key.Key_X, Qt.Key.Key_C, Qt.Key.Key_Space, Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up,
        Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown, Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_Q,
    })

    def _key_exits(self, event: QKeyEvent) -> bool:
        """Whether ``handle_key_press`` would end the saver on this key: Escape, and outside interaction mode any key
        that is no shortcut (``tests/test_waking_input.py`` holds the two to the same answer for every key)."""
        key = event.key()
        if key == Qt.Key.Key_Escape:
            return not self._escape_closes_preview(event)
        if self.clicks_reach_scene():
            return False
        text, native = (event.text() or "").lower(), int(event.nativeVirtualKey() or 0)
        if (key in self._SHORTCUT_KEYS or text in ("z", "x", "c") or native in (0x5A, 0x58, 0x43)
                or self._layout_slot_id_for_key_event(event) is not None or self.is_expand_toggle_key(event)
                or self.is_pause_toggle_key(event)):
            return False
        if not self._view_orbit_enabled:
            return True
        camera_reset = (key == Qt.Key.Key_R or text == "r" or native == 0x52) and not event.modifiers() & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        return not (camera_reset or self._auto_rotate_key(event) or self._view_orbit_key(event) is not None
                    or self._framed_flight_enabled and self._flight_key(event) is not None)

    @staticmethod
    def _auto_rotate_key(event: QKeyEvent) -> bool:
        """O without Ctrl or Alt: the 3D view starts or stops turning at its mode's Auto Rotate Speed."""
        text = (event.text() or "").lower()
        try:
            native = int(event.nativeVirtualKey() or 0)
        except Exception:
            native = 0
        return (event.key() == Qt.Key.Key_O or text == "o" or native == 0x4F) and not event.modifiers() & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)

    def _takes_waking_key(self, event: QKeyEvent) -> bool:
        """The key that wakes the displays does nothing else (``waking_input``), nor does its repeat while held."""
        if event.isAutoRepeat() and event.key() == self._waking_key:
            return True
        taken = waking_input("keyPressEvent", screen_index=getattr(self, "screen_index", "?"))
        self._waking_key = event.key() if taken else None
        return taken

    def handle_key_press(self, event: QKeyEvent) -> bool:
        """Route the shared hotkey/exit policy and report event consumption."""

        key = event.key()
        try:
            key_text = event.text().lower() if event.text() else ""
        except Exception:
            key_text = ""
        try:
            native_vk = int(event.nativeVirtualKey() or 0)
        except Exception:
            native_vk = 0

        logger.debug(
            "[RUNTIME_INPUT] Key press: key=%s text=%s native_vk=%s",
            key,
            key_text,
            native_vk,
        )

        if key == Qt.Key.Key_Control:
            if self._consume_control_key:
                self.set_ctrl_held(True)
                return True
            return False
        if key == Qt.Key.Key_Shift:
            if self._framed_flight_enabled and self._framed_flight_held and not self._framed_shift:
                self._framed_shift = True
                self.view_framed_flight_rates_changed.emit(*self._framed_flight_rates())
            return True
        if self._is_media_key(event):
            self._handle_media_key_passthrough(event)
            return False
        if not self._key_exits(event) and self._takes_waking_key(event):
            return True

        slot_id = self._layout_slot_id_for_key_event(event)
        if slot_id is not None:
            if event.isAutoRepeat():
                return True             # a held digit is one press: its repeats would load what it only showed
            if bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self.layout_slot_save_requested.emit(slot_id)
            else:
                self.layout_slot_load_requested.emit(slot_id)
            return True
        if key_text == "z" or key == Qt.Key.Key_Z or native_vk == 0x5A:
            self.previous_image_requested.emit()
            return True
        if key == Qt.Key.Key_Left:
            self.previous_track_requested.emit()
            return True
        if key_text == "x" or key == Qt.Key.Key_X or native_vk == 0x58:
            self.next_image_requested.emit()
            return True
        if key == Qt.Key.Key_Right:
            self.next_track_requested.emit()
            return True
        if key_text == "c" or key == Qt.Key.Key_C or native_vk == 0x43:
            self.cycle_transition_requested.emit()
            return True
        if self.is_expand_toggle_key(event):
            # Key repeat never re-toggles; under the context menu the key does nothing.
            if not event.isAutoRepeat() and not self._context_menu_active:
                self.visualizer_expand_toggle_requested.emit()
            return True
        if self.is_pause_toggle_key(event):
            if not event.isAutoRepeat() and not self._context_menu_active:
                self.pause_toggle_requested.emit()
            return True
        if (self._view_orbit_enabled and (key == Qt.Key.Key_R or key_text == "r" or native_vk == 0x52)
                and not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                            | Qt.KeyboardModifier.AltModifier))):
            if not event.isAutoRepeat():
                self.view_camera_reset_requested.emit()
            return True
        if self._view_orbit_enabled and self._auto_rotate_key(event):
            if not event.isAutoRepeat():
                self.view_auto_rotate_toggle_requested.emit()
            return True
        if self._view_orbit_enabled and self._framed_flight_enabled:
            flight_key = self._flight_key(event)
            if flight_key is not None:
                shifted = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                changed = shifted != self._framed_shift
                self._framed_shift = shifted
                if not event.isAutoRepeat() and flight_key not in self._framed_flight_held:
                    self._framed_flight_held.add(flight_key)
                    changed = True
                if changed:
                    self.view_framed_flight_rates_changed.emit(*self._framed_flight_rates())
                return True
        if self._view_orbit_enabled:
            orbit_key = self._view_orbit_key(event)
            if orbit_key is not None:
                # Key repeat changes nothing: the view already turns while the key is held.
                if not event.isAutoRepeat() and orbit_key not in self._view_orbit_held:
                    self._view_orbit_held.add(orbit_key)
                    self.view_orbit_rates_changed.emit(*self._held_view_orbit_rates())
                return True
        if key == Qt.Key.Key_Space:
            self.play_pause_requested.emit()
            return True
        if key == Qt.Key.Key_Up:
            self.slider_volume_up_requested.emit()
            return True
        if key == Qt.Key.Key_Down:
            self.slider_volume_down_requested.emit()
            return True
        if key == Qt.Key.Key_PageUp:
            self.global_volume_up_requested.emit()
            return True
        if key == Qt.Key.Key_PageDown:
            self.global_volume_down_requested.emit()
            return True
        if key == Qt.Key.Key_Home:
            self.home_play_pause_requested.emit()
            return True
        if key == Qt.Key.Key_End:
            self.global_mute_toggle_requested.emit()
            return True
        if key == Qt.Key.Key_Escape:
            if not self._takes_escape(event):
                self._request_exit()
            return True
        # Q is no longer an exit binding, including in non-flight modes.
        if key == Qt.Key.Key_Q:
            return False
        if self.is_interaction_mode_enabled() or self.is_ctrl_mode_active():
            return False

        self._request_exit()
        return True

    def handle_key_release(self, event: QKeyEvent) -> bool:
        if event.key() == Qt.Key.Key_Shift and self._framed_flight_enabled:
            if not event.isAutoRepeat() and self._framed_shift:
                self._framed_shift = False
                if self._framed_flight_held:
                    self.view_framed_flight_rates_changed.emit(*self._framed_flight_rates())
            return True
        if self._framed_flight_enabled:
            flight_key = self._flight_key(event)
            if flight_key is not None:
                if not event.isAutoRepeat() and flight_key in self._framed_flight_held:
                    self._framed_flight_held.discard(flight_key)
                    self.view_framed_flight_rates_changed.emit(*self._framed_flight_rates())
                    self._finish_view_orbit_if_idle()
                return True
        if event.key() == Qt.Key.Key_Control and self._consume_control_key:
            self.set_ctrl_held(False)
            return True
        if event.key() == Qt.Key.Key_Alt and self._visualizer_wheeling and not event.isAutoRepeat():
            self._visualizer_wheeling = False
            if self._visualizer_drag_origin is None:
                self.visualizer_gesture_finished.emit()
            return True
        orbit_key = self._view_orbit_key(event) if self._view_orbit_held else None
        if orbit_key is not None:
            # Key repeat delivers release/press pairs while the key stays down: orbiting ends
            # only on the real release of the last held key, so the result is saved once.
            if not event.isAutoRepeat() and orbit_key in self._view_orbit_held:
                self._view_orbit_held.discard(orbit_key)
                self.view_orbit_rates_changed.emit(*self._held_view_orbit_rates())
                self._finish_view_orbit_if_idle()
            return True
        return False

    def handle_mouse_press(
        self,
        event: QMouseEvent,
        global_ctrl_held: bool = False,
    ) -> bool:
        if self._should_suppress_runtime_pointer_input("mousePressEvent"):
            return True
        ctrl_mode_active = self.is_ctrl_mode_active() or bool(global_ctrl_held)
        if self._starts_view_orbit_drag(event, ctrl_mode_active):
            self._view_orbit_drag = QPointF(event.position())
            return True
        if (event.button() == Qt.MouseButton.RightButton
                and self._alt_gesture_on_visualizer(event.modifiers(), event.position(), ctrl_mode_active)):
            # Alt + right on the Visualizer moves it; no context menu while Alt is held there.
            self._visualizer_drag_origin = self._global_mouse_point(event)
            self.visualizer_move_started.emit()
            return True
        self._mouse_press_pos = self._local_mouse_point(event)
        self._mouse_press_time = time.time()

        if event.button() == Qt.MouseButton.RightButton:
            if self.is_interaction_mode_enabled() or ctrl_mode_active:
                self.context_menu_requested.emit(self._global_mouse_point(event))
                return True
        if event.button() == Qt.MouseButton.LeftButton:
            if ctrl_mode_active or self.is_interaction_mode_enabled():
                return False
            if not self._context_menu_active:
                self._request_exit()
                return True
        return False

    def handle_mouse_move(
        self,
        event: QMouseEvent,
        global_ctrl_held: bool = False,
    ) -> bool:
        self.pointer_moved.emit()
        if self._should_suppress_runtime_pointer_input("mouseMoveEvent"):
            return True
        if self._visualizer_drag_origin is not None:
            cursor = self._global_mouse_point(event)
            self.visualizer_move_requested.emit(cursor - self._visualizer_drag_origin, cursor)
            return True
        if self._view_orbit_drag is not None:
            # Dragging right moves the camera left round the scene (it turns toward the drag);
            # dragging down raises the camera over it.
            position = QPointF(event.position())
            delta = position - self._view_orbit_drag
            self._view_orbit_drag = position
            if delta.x() or delta.y():
                self.view_orbit_requested.emit(*self.view_orbit_drag_steps(delta.x(), delta.y()))
            return True
        if self._context_menu_active:
            return False
        if (
            self.is_interaction_mode_enabled()
            or self.is_ctrl_mode_active()
            or bool(global_ctrl_held)
        ):
            return False

        current_pos = self._local_mouse_point(event)
        if self._initial_mouse_pos is None:
            self._initial_mouse_pos = current_pos
            return False
        delta = current_pos - self._initial_mouse_pos
        if math.hypot(delta.x(), delta.y()) > self.MOUSE_EXIT_THRESHOLD:
            self._request_exit()
            return True
        return False

    def handle_mouse_release(
        self,
        _event: QMouseEvent,
        global_ctrl_held: bool = False,
    ) -> bool:
        if self._should_suppress_runtime_pointer_input("mouseReleaseEvent"):
            return True
        del global_ctrl_held
        if self._view_orbit_drag is not None and _event.button() == Qt.MouseButton.LeftButton:
            self._view_orbit_drag = None
            self._finish_view_orbit_if_idle()
            return True
        if self._visualizer_drag_origin is not None and _event.button() == Qt.MouseButton.RightButton:
            self._visualizer_drag_origin = None
            if not self._visualizer_wheeling:
                self.visualizer_gesture_finished.emit()
            return True
        self._mouse_press_pos = None
        self._mouse_press_time = 0.0
        return False

    def handle_mouse_double_click(self, _event: QMouseEvent) -> bool:
        if self._should_suppress_runtime_pointer_input("mouseDoubleClickEvent"):
            return True
        if self._context_menu_active:
            return False
        self.next_image_requested.emit()
        return True

    def reset_initial_position(self) -> None:
        self._initial_mouse_pos = None

    def is_exiting(self) -> bool:
        return self._exiting

    def set_exiting(self, exiting: bool) -> None:
        self._exiting = bool(exiting)

    def _should_suppress_runtime_pointer_input(self, source: str) -> bool:
        return runtime_pointer_input_is_suppressed(
            source,
            screen_index=getattr(self, "screen_index", "?"),
        )

    def cleanup(self) -> None:
        if self._ctrl_held:
            self.set_ctrl_held(False)
        self._mouse_press_pos = None
        self._last_mouse_pos = None
        self._initial_mouse_pos = None
        self._ctrl_held = False
        self._exit_gesture_active = False
        self._context_menu_active = False
        self._interaction_mode_provider = None
        self._global_ctrl_held_provider = None
        self._ctrl_state_publisher = None
        # A closed input holds nothing of its scene; an orbit in progress ends here.
        orbiting = self._view_orbiting()
        self._end_visualizer_gesture()
        self._view_orbit_hit_test = None
        self._view_orbit_drag = None
        self._let_go_of_orbit_keys()
        self._let_go_of_flight_keys()
        self._framed_flight_enabled = False
        self._view_orbit_enabled = False
        if orbiting:
            self.view_orbit_finished.emit()

    def _request_exit(self) -> None:
        self._exiting = True
        self.exit_requested.emit()

    def _handle_media_key_passthrough(self, _event: QKeyEvent) -> None:
        """Extension point for legacy visual key feedback."""

    @staticmethod
    def _local_mouse_point(event: QMouseEvent) -> QPoint:
        position = getattr(event, "position", None)
        if callable(position):
            return position().toPoint()
        return event.pos()

    @staticmethod
    def _global_mouse_point(event: QMouseEvent) -> QPoint:
        position = getattr(event, "globalPosition", None)
        if callable(position):
            return position().toPoint()
        return event.globalPos()

    @staticmethod
    def _layout_slot_id_for_key_event(event: QKeyEvent) -> str | None:
        key_map = {
            Qt.Key.Key_1: "1",
            Qt.Key.Key_2: "2",
            Qt.Key.Key_3: "3",
            Qt.Key.Key_4: "4",
            Qt.Key.Key_5: "5",
            Qt.Key.Key_6: "6",
            Qt.Key.Key_7: "7",
            Qt.Key.Key_8: "8",
            Qt.Key.Key_9: "9",
            Qt.Key.Key_0: "0",
            Qt.Key.Key_Exclam: "1",
            Qt.Key.Key_At: "2",
            Qt.Key.Key_NumberSign: "3",
            Qt.Key.Key_Dollar: "4",
            Qt.Key.Key_Percent: "5",
            Qt.Key.Key_AsciiCircum: "6",
            Qt.Key.Key_Ampersand: "7",
            Qt.Key.Key_Asterisk: "8",
            Qt.Key.Key_ParenLeft: "9",
            Qt.Key.Key_ParenRight: "0",
        }
        slot_id = key_map.get(event.key())
        if slot_id is not None:
            return slot_id
        try:
            native_vk = int(event.nativeVirtualKey() or 0)
        except Exception:
            native_vk = 0
        if 0x30 <= native_vk <= 0x39:
            return chr(native_vk)
        return None

    @staticmethod
    def _is_media_key(event: QKeyEvent) -> bool:
        if event.key() in {
            Qt.Key.Key_MediaPlay,
            Qt.Key.Key_MediaPause,
            Qt.Key.Key_MediaTogglePlayPause,
            Qt.Key.Key_MediaNext,
            Qt.Key.Key_MediaPrevious,
            Qt.Key.Key_VolumeUp,
            Qt.Key.Key_VolumeDown,
            Qt.Key.Key_VolumeMute,
        }:
            return True
        try:
            native_vk = int(event.nativeVirtualKey() or 0)
        except Exception:
            native_vk = 0
        return native_vk in {
            0xAD,
            0xAE,
            0xAF,
            0xB0,
            0xB1,
            0xB2,
            0xB3,
        }
