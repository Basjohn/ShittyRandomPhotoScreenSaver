"""The frame Edit draws around what a 3D Visualizer shows, which follows the picture and not the card.

The drawing side works it out from the frozen input of a picture and the live view (``edit_content_envelope``). It is
asked at an edge: Edit opened or closed, a selection, a size, a mode or preset, a movement of the view (``refresh``).
Music alone never asks. For two cases the Visualizer hands over each picture's input (``refresh`` with ``logical``): the
view turns by a held key while the Visualizer is selected, and Extruded Spectrum has not shown its first picture yet.

Fullscreen Edit frames the overlays and an Edit beside the expanded view leaves the Visualizer's display out: no frame
for either. ``DisplayManager`` holds the owner. GUI thread only."""
from __future__ import annotations

import weakref
from typing import Any

from core.authored_clock import authored_now
from core.settings.visualizer_mode_registry import get_visualizer_geometry_kind, get_visualizer_mode_descriptor
from engine.edit_state import edit_holds_visualizer

#: Its frame needs the picture's own input: the bars, not only the settings.
_SPECTRUM = "extruded_spectrum"
#: A drag changes their saved view with no key held, so the frame takes the live camera, not the picture's.
_LIVE_CAMERA = ("sphere", "shockwave_grid")


def _is_selected(session: Any) -> bool:
    """Whether the Visualizer is what Edit has selected."""
    item = None if session is None else session.selected_item()
    return bool(item is not None and item.current_enabled and not item.removed
                and item.source_key.widget_id == "spotify_visualizer" and item.geometry_kind == "freeform_3d")


def _turning(mode_id: str) -> dict[str, Any]:
    """Whether Edit offers to turn this mode's view: its Orbit glyph."""
    descriptor = get_visualizer_mode_descriptor(mode_id)
    return {"mode": descriptor.mode_id, "orbit_admitted": bool(descriptor.view_orbit_settings)}


def _shown_input(owner: Any, item: Any) -> Any | None:
    """The input of the picture that is shown, or of the one accepted before its first drawing. None: neither is this
    Visualizer's, or it may not be drawn."""
    from rendering.quick.visualizer.render_contract import snapshot_is_render_admissible

    identity = owner.controller.render_identity
    snapshot = item.retained_snapshot(identity)
    if snapshot is None:
        snapshot = owner.controller.render_bridge.peek()
    if snapshot is None or identity is None:
        return None
    logical = snapshot.logical
    is_own = all(getattr(logical, name) == getattr(identity, name)
                 for name in ("runtime_generation", "engine_generation", "activation_id", "mode_id"))
    return logical if is_own and snapshot_is_render_admissible(snapshot) else None


def _is_accepted(owner: Any, logical: Any) -> bool:
    from rendering.quick.visualizer.render_contract import snapshot_is_render_admissible

    snapshot = owner.controller.render_bridge.peek()
    return snapshot is not None and snapshot.logical is logical and snapshot_is_render_admissible(snapshot)


class VisualizerEditFrame:
    """One manager's frame around its Visualizer."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self._last: tuple[object, ...] | None = None        # what the frame of a turning view was last made of

    def refresh(self, logical: Any = None, presentation: Any = None) -> None:
        manager = self._manager_ref()
        if manager is None:
            return
        owner, unit = manager.visualizer_admission.visualizer, manager.visualizer_admission.display
        if owner is None or owner.is_retired or unit is None or unit.is_retired:
            return
        is_handed = logical is not None
        if is_handed and not logical.present_frame:
            return                                  # sound without a picture: the first picture is still to come
        controller, scene = owner.controller, unit.runtime.scene_controller
        mode_id = controller.mode_id
        is_held = edit_holds_visualizer(manager)
        if not is_held or get_visualizer_geometry_kind(mode_id) != "freeform_3d":
            owner.set_edit_orbit_publication_callback(None)
            self._last = None
            # A scene inside its card is framed by the card: only that its view can be turned is said.
            scene.set_visualizer_edit_content_envelope({"admitted": False, **_turning(mode_id)} if is_held else None)
            return
        if presentation is None:
            try:
                presentation = scene.visualizer_surface.item.presentation
            except RuntimeError:
                return
        if presentation is None:
            owner.set_edit_orbit_publication_callback(None)
            return
        if mode_id == _SPECTRUM:
            if is_handed and not _is_accepted(owner, logical):
                logical, is_handed = None, False
            if logical is None:
                logical = _shown_input(owner, scene.visualizer_surface.item)
        is_selected = _is_selected(manager._quick_custom_layout_owner.session)
        motion = getattr(controller.presentation_state, "_view_orbit_motion", None)
        is_turning = bool(is_selected and motion is not None and motion.mode_id == mode_id
                          and (motion.turn_rate != 0.0 or motion.tilt_rate != 0.0))
        waits = is_selected and mode_id == _SPECTRUM and (logical is None or presentation.content_fade <= 0.0)
        owner.set_edit_orbit_publication_callback(self.refresh if is_turning or waits else None)
        self._publish(owner, scene, presentation, logical, is_handed=is_handed, is_turning=is_turning)

    def _publish(self, owner: Any, scene: Any, presentation: Any, logical: Any, *, is_handed: bool,
                 is_turning: bool) -> None:
        from rendering.quick.visualizer.edit_content_envelope import (
            edit_content_envelope_parameters,
            resolve_edit_content_envelope,
            resolve_owner_edit_content_envelope,
        )

        mode_id, values = owner.controller.mode_id, None
        if is_handed:
            mode_id = logical.mode_id               # the picture's own, also while another mode is on its way
            values = edit_content_envelope_parameters(mode_id, logical.mode_state.parameters,
                                                      bar_count=logical.common.bar_count)
        if values is not None and mode_id in _LIVE_CAMERA:
            from widgets.spotify_visualizer.view_orbit import view_pose_values

            values.update(view_pose_values(owner.controller.presentation_state, mode_id, authored_now()))
        made_of = None if values is None or not is_turning else self._made_of(mode_id, values, presentation, logical)
        if made_of is not None and made_of == self._last:
            return
        self._last = made_of
        if values is not None:
            frame = resolve_edit_content_envelope(mode_id, presentation, values, logical=logical)
        else:
            frame = resolve_owner_edit_content_envelope(owner, presentation, logical=logical)
        # An empty picture has no frame, never an invented one; that its view can be turned is said all the same.
        scene.set_visualizer_edit_content_envelope({
            **({"admitted": False} if frame is None else frame), **_turning(owner.controller.mode_id)})

    @staticmethod
    def _made_of(mode_id: str, values: dict[str, Any], presentation: Any, logical: Any) -> tuple[object, ...]:
        shadow = alpha = None
        if mode_id == _SPECTRUM:
            style = logical.common.style
            alpha = (style["fill_color"][3], style["border_color"][3])
            if (values["extruded_spectrum_shadow_enabled"]
                    and float(values["extruded_spectrum_shadow_strength"]) > 0.0):
                shadow = (presentation.shell_style["shadow_offset"], presentation.shell_style["shadow_color"])
        return (mode_id, tuple(values.items()), presentation.outer_rect, presentation.content_rect,
                presentation.logical_viewport_extent, presentation.uniform_visual_scale, shadow, alpha)


__all__ = ["VisualizerEditFrame"]
