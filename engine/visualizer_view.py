"""Where the shown 3D Visualizer is seen from: turned, flown, moved and scaled by keys and mouse, reset, saved.

An input moves the live view at once (``view_orbit``, on the mode's presentation state) and stores nothing. When it
ends, ``save`` settles the motion and stores that view once. A view belongs to the Visualizer and the mode it was moved
in, so one that has changed meanwhile stores nothing.

A mode whose picture has a place of its own inside the card (``scene_transform_settings``) is moved and scaled there.
For every other mode the same gestures move and scale the card, by Edit's own session without its chrome
(``LayoutEdit.begin_gesture``).

``DisplayManager`` holds the owner, one for its display generation. GUI thread only."""
from __future__ import annotations

import weakref
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, NamedTuple

from PySide6.QtCore import QPoint, QPointF

from core.authored_clock import authored_now
from core.logging.logger import get_logger
from core.settings.framed_camera import custom_slot_camera, home_view, spec_for_mode
from core.settings.visualizer_mode_registry import (
    get_visualizer_mode_descriptor,
    get_visualizer_view_pose_keys,
    visualizer_camera_reset_offered,
)
from core.settings.visualizer_presets import get_active_preset_index, get_custom_preset_index
from rendering.runtime_input import RuntimeInputOwner

if TYPE_CHECKING:
    from widgets.spotify_visualizer.scene_pan import Hold

logger = get_logger(__name__)

_MOTIONS = ("_view_orbit_motion", "_view_orbit_drag_velocity", "_view_orbit_inertia", "_view_orbit_auto_rotate",
            "_view_framed_flight_motion")


def _rules():
    """``view_orbit``, loaded by its first use: a run without a Visualizer never needs it."""
    from widgets.spotify_visualizer import view_orbit

    return view_orbit


class _Press(NamedTuple):
    """What a gesture began on: the Visualizer, its mode, what the pointer has hold of, how far it has carried it and
    where it went down (of the desktop). ``hold`` is None for a scaling alone."""
    owner: Any
    mode_id: str
    hold: Hold | None = None
    at: QPoint = QPoint()
    down: QPoint = QPoint()


class VisualizerView:
    """One manager's view of its Visualizer."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self.forget()

    def forget(self) -> None:
        """Drop what is not saved yet: another Visualizer or another view takes its place."""
        self._unsaved: tuple[Any, str, dict[str, Any]] | None = None        # (Visualizer, mode, {setting: value})
        self._press: _Press | None = None

    def drop_unsaved(self) -> None:
        """A preset or mode came with a view of its own: the movement before it is not stored over that."""
        self._unsaved = None

    def _owner(self) -> Any | None:
        """The live Visualizer."""
        manager = self._manager_ref()
        owner = None if manager is None else manager.visualizer_admission.visualizer
        return None if owner is None or owner.is_retired else owner

    def _moved(self, owner: Any, mode_id: str, values: dict[str, Any] | None) -> None:
        """The live view stands at ``values`` now. None: the mode has no such movement."""
        if values:
            self._unsaved = (owner, mode_id, values)
            self._manager_ref().visualizer_edit_frame.refresh()

    # What the keys and the mouse may do -------------------------------------------------------------------------------
    def can_orbit(self) -> bool:
        owner = self._owner()
        return owner is not None and bool(_rules().view_orbit_settings(owner.controller.mode_id))

    def publish_admission(self) -> None:
        """Another Visualizer, mode or preset is shown: every live display's input learns what it can do."""
        manager, owner, admitted = self._manager_ref(), self._owner(), self.can_orbit()
        if owner is not None:
            state, mode_id = owner.controller.presentation_state, str(owner.controller.mode_id)
            flight = getattr(state, "_view_framed_flight_motion", None)
            if flight is not None and flight.mode_id != mode_id:
                state._view_framed_flight_motion = None         # let go in another mode: it never flies on in this one
            if admitted:
                _rules().arm_view_auto_rotate(state, mode_id, authored_now(), immediate=True)
        for unit in manager._live_quick_units():
            try:
                self.admit_input(unit, admitted=admitted)
            except RuntimeError:
                continue                            # retired between the list and the push

    def admit_input(self, unit: Any, *, admitted: bool | None = None) -> None:
        """What one display's keys, mouse and hover glyphs offer for the shown mode."""
        from ui.studio.registry import has_studio

        manager = self._manager_ref()
        if admitted is None:
            admitted = self.can_orbit()
        owner = self._owner()
        mode_id = "" if owner is None else str(owner.controller.mode_id)
        orbits = bool(admitted and mode_id)
        framed = orbits and bool(get_visualizer_mode_descriptor(mode_id).scene_transform_settings)
        # The Studio and the turning of the content are the mode's own; modes without a 3D view have them too.
        started = bool(mode_id and owner.is_started)
        keys, scene = unit.runtime.input_controller, unit.runtime.scene_controller
        keys.set_view_orbit_enabled(admitted)
        keys.set_framed_flight_enabled(orbits and spec_for_mode(mode_id) is not None)
        scene.set_visualizer_camera_reset_available(orbits and bool(visualizer_camera_reset_offered(mode_id)))
        scene.set_visualizer_studio_rotate_glyphs(
            started and bool(has_studio(mode_id)),
            started and bool(owner.controller.presentation_policy.content_rotation_capable))
        scene.set_visualizer_control_hints_available(framed)
        scene.set_visualizer_control_hint_memory(mode_id if framed else "", manager._control_hint_shown_modes)
        keys.set_scene_transform_enabled(framed, mode_id=mode_id)

    # Turning and flying -----------------------------------------------------------------------------------------------
    def set_orbit_rates(self, turn_steps: float, tilt_steps: float) -> None:
        """Keys pressed or let go: the view turns at these rates from now on, on the logical clock."""
        owner = self._owner()
        if owner is None:
            return
        owner.keep_awake("orbit keys", bool(turn_steps or tilt_steps))
        state, mode_id = owner.controller.presentation_state, str(owner.controller.mode_id)
        turning = getattr(state, "_view_orbit_motion", None)
        if not (turn_steps or tilt_steps) and (turning is None or turning.mode_id != mode_id):
            return                                  # let go in another mode than it was pressed in: nothing turns here
        self._moved(owner, mode_id,
                    _rules().set_view_orbit_rates(state, mode_id, turn_steps, tilt_steps, authored_now()))

    def set_flight_rates(self, yaw: float, pitch: float, strafe: float, travel: float) -> None:
        """The same for a mode with a camera one flies."""
        owner = self._owner()
        if owner is None:
            return
        mode_id = str(owner.controller.mode_id)
        flies = spec_for_mode(mode_id) is not None
        # Said for every mode: the mode may have changed under a held key, and its release counts all the same.
        owner.keep_awake("flight keys", flies and bool(yaw or pitch or strafe or travel))
        if flies:
            self._moved(owner, mode_id, _rules().set_framed_flight_rates(
                owner.controller.presentation_state, mode_id, yaw, pitch, strafe, travel, authored_now()))

    def orbit(self, turn_steps: float, tilt_steps: float) -> None:
        """One step of a drag."""
        owner = self._owner()
        if owner is not None:
            mode_id = str(owner.controller.mode_id)
            self._moved(owner, mode_id, _rules().orbit_visualizer_view(
                owner.controller.presentation_state, mode_id, turn_steps, tilt_steps, authored_now()))

    def orbit_by_edit_drag(self, delta_x: float, delta_y: float) -> None:
        """Edit's Alt and left drag, in pixels, at the scale every other drag has."""
        self.orbit(*RuntimeInputOwner.view_orbit_drag_steps(delta_x, delta_y))

    def toggle_auto_rotate(self) -> None:
        """O: the view starts to turn by itself, at the mode's Auto Rotate Speed, or stops where it is and is saved
        there. Not a setting: Auto Rotate and its After stay as they are, and a stop stays stopped until the next camera
        gesture or swap."""
        owner = self._owner()
        if owner is None:
            return
        state, mode_id, now = owner.controller.presentation_state, str(owner.controller.mode_id), authored_now()
        turning = _rules().toggle_view_auto_rotate(state, mode_id, now)
        logger.info("[VIS_ORBIT] Auto rotate %s mode=%s",
                    {True: "started", False: "stopped"}.get(turning, "unavailable"), mode_id)
        if turning is False:
            self._unsaved = (owner, mode_id, _rules().view_pose_values(state, mode_id, now))
            self.save(settle_motion=False)

    # Its home and its saving ------------------------------------------------------------------------------------------
    def reset(self) -> None:
        """R and the card's Camera glyph: back to the home of the shown preset, and every movement ends.

        A preset's home is only read. Custom's is the camera last saved for it."""
        manager, owner = self._manager_ref(), self._owner()
        settings = None if manager is None else manager.settings_manager
        if owner is None or settings is None:
            return
        mode_id = str(owner.controller.mode_id)
        if not visualizer_camera_reset_offered(mode_id):
            return
        from core.settings.visualizer_drawable import drawable_preset_index
        from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs

        preset = drawable_preset_index(mode_id, get_active_preset_index(settings, mode_id))
        custom = custom_slot_camera(mode_id, settings.get) if preset == get_custom_preset_index(mode_id) else None
        camera = home_view(mode_id, preset, custom=custom)      # the pose, and the lens and eye offset saved with it
        for unit in manager._live_quick_units():
            unit.runtime.input_controller.cancel_view_orbit_for_camera_reset()
        state = owner.controller.presentation_state
        for motion in _MOTIONS:
            setattr(state, motion, None)
        self.forget()
        apply_presentation_vis_mode_kwargs(state, dict(camera))
        pose = frozenset(get_visualizer_view_pose_keys(mode_id))
        logger.info("[VIS_ORBIT] Camera reset to preset home mode=%s index=%s view=%s lens=%s", mode_id, preset,
                    {key: value for key, value in camera.items() if key in pose},
                    {key: value for key, value in camera.items() if key not in pose})
        # The view and nothing else: the menu reads no camera value and builds its rows when it opens.
        self.store(mode_id, camera)
        manager.visualizer_edit_frame.refresh()

    def save(self, *, settle_motion: bool = True) -> None:
        """No key is held and no drag is on any more: the motion settles, and the view is stored once."""
        manager = self._manager_ref()
        if manager is None:
            return
        shown = manager.visualizer_admission.visualizer      # settled also as it retires; stored only while it lives
        if shown is not None and settle_motion:
            self._settle(shown)
        unsaved, self._unsaved = self._unsaved, None
        manager.visualizer_edit_frame.refresh()
        owner = self._owner()
        if unsaved is None or manager.settings_manager is None or owner is None:
            return
        moved, mode_id, values = unsaved
        if moved is not owner or str(owner.controller.mode_id) != mode_id:
            return
        state = owner.controller.presentation_state
        view = _rules().view_pose_values(state, mode_id, authored_now())
        if settle_motion:
            view = {**view, **values}
        flown = spec_for_mode(mode_id)
        if flown is not None:
            # A gesture moves the pose and the eye's offset, never the lens. Both belong to the live view: only the
            # saving of a preset moves the home that Reset goes back to.
            key = flown.key("camera_position")
            view[key] = list(getattr(state, "_" + key))
        if self.store(mode_id, view) is not None:
            logger.info("[VIS_ORBIT] Saved mode=%s view=%s", mode_id, view)

    def _settle(self, owner: Any) -> None:
        rules, now = _rules(), authored_now()
        state, mode_id = owner.controller.presentation_state, str(owner.controller.mode_id)
        rules.settle_framed_flight(state, now)
        settled = rules.stop_view_orbit_motion(state, now)
        if settled is not None:
            self._unsaved = (owner, *settled)
        endpoint = rules.release_view_orbit_inertia(state, mode_id, now)
        if endpoint is not None:
            self._unsaved = (owner, mode_id, endpoint)
        # Auto Rotate goes on after the mode's Auto Rotate After without camera input.
        rules.arm_view_auto_rotate(state, mode_id, now, immediate=False)

    def store(self, mode_id: str, values: Mapping[str, Any]) -> dict | None:
        """Write a view, and only its keys (``SettingsManager.write_visualizer_view``): each changed key is announced
        alone, so nothing that reads the whole section runs again for a view that is already shown. It is in the store
        at once: a retirement and the settings' flush have nothing to wait for. None: nothing was stored."""
        manager = self._manager_ref()
        settings = None if manager is None else manager.settings_manager
        if settings is None:
            return None
        try:
            stored = settings.write_visualizer_view(mode_id, values)
        except Exception:
            logger.exception("[VIS_ORBIT] View write failed")
            return None
        return stored or None

    # Moving and scaling -----------------------------------------------------------------------------------------------
    def _framed(self) -> tuple[Any, Any] | None:
        """The Visualizer and its mode's descriptor where the picture has a place of its own inside the card."""
        owner = self._owner()
        descriptor = None if owner is None else get_visualizer_mode_descriptor(owner.controller.mode_id)
        return (owner, descriptor) if descriptor is not None and descriptor.scene_transform_settings else None

    def _holds(self, owner: Any, descriptor: Any) -> bool:
        """Whether the press was made on this Visualizer in this mode: a change under it moves nothing."""
        return self._press is not None and self._press.owner is owner and self._press.mode_id == descriptor.mode_id

    def start_pan(self, pointer: QPoint) -> None:
        """The right button went down at ``pointer`` (of the desktop), on something in the picture."""
        self._press = None
        framed = self._framed()
        if framed is None:
            return
        owner, mode_id = framed[0], framed[1].mode_id
        self._press = _Press(owner, mode_id, self._hold_at(owner, mode_id, pointer), down=QPoint(pointer))

    @staticmethod
    def _hold_at(owner: Any, mode_id: str, pointer: QPoint) -> Hold | None:
        from widgets.spotify_visualizer.scene_pan import take_hold

        item = owner.host.visualizer_item
        if item.presentation is None:
            return None
        place = item.mapFromGlobal(QPointF(pointer))
        return take_hold(mode_id, _rules().live_scene_values(owner.controller.presentation_state, mode_id, authored_now()),
                         item.presentation, (place.x(), place.y()))

    def pan(self, offset: QPoint) -> None:
        """The pointer stands ``offset`` from the press: what it has hold of goes with it (``scene_pan``)."""
        framed = self._framed()
        if framed is None or not self._holds(*framed):
            return
        press = self._press
        way = offset - press.at
        if press.hold is None or way.isNull():
            return
        self._press = press._replace(at=QPoint(offset))
        self._moved(press.owner, press.mode_id, _rules().pan_visualizer_scene(
            press.owner.controller.presentation_state, press.hold, way.x(), way.y()))

    def start_move(self, pointer: QPoint) -> None:
        """Alt and the right button went down: the picture in its card, or the card."""
        self.start_pan(pointer)
        if self._framed() is None:
            manager = self._manager_ref()
            if manager.layout_edit.begin_gesture():
                manager._quick_custom_layout_owner.rebase_direct_visualizer_drag()

    def move(self, offset: QPoint, cursor: QPoint) -> None:
        if self._framed() is not None:
            self.pan(offset)
        elif self._press is None:                   # else the mode changed under it: a pan never becomes a move
            manager = self._manager_ref()
            if manager.layout_edit.begin_gesture():
                manager._quick_custom_layout_owner.move_direct_visualizer(offset, cursor)

    def scale(self, angle_delta_y: int) -> None:
        """Alt and the wheel."""
        framed = self._framed()
        if framed is not None:
            owner, descriptor = framed
            if self._press is None:
                self._press = _Press(owner, descriptor.mode_id)
            if self._holds(owner, descriptor):
                key = descriptor.scene_transform_settings[0]
                now = float(getattr(owner.controller.presentation_state, f"_{key}"))
                notches = max(-100.0, min(100.0, float(angle_delta_y) / 120.0))
                self._moved(owner, descriptor.mode_id, _rules().transform_visualizer_scene(
                    owner.controller.presentation_state, descriptor.mode_id,
                    {key: now * descriptor.scene_scale_step ** notches}))
                press = self._press
                if press.hold is not None:          # a drag goes on: what lies under the pointer now is what it holds
                    self._press = press._replace(hold=self._hold_at(owner, press.mode_id, press.down + press.at))
        elif self._press is None:
            manager = self._manager_ref()
            if manager.layout_edit.begin_gesture():
                manager._quick_custom_layout_owner.scale_direct_visualizer(angle_delta_y)

    def finish(self) -> None:
        """The button or Alt is up: the picture's place is saved, or the card's by Edit's own Save."""
        press, self._press = self._press, None
        if press is None:
            self._manager_ref().layout_edit.finish_gesture()
            return
        owner = self._owner()
        if owner is press.owner and str(owner.controller.mode_id) == press.mode_id:
            self.save(settle_motion=False)
        elif self._unsaved is not None and self._unsaved[0] is press.owner:
            self._unsaved = None


__all__ = ["VisualizerView"]
