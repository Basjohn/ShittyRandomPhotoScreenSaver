"""What a display's keys, pointer, menu and scene ask for, tied to whoever does it: once, before the display shows.

Qt keeps a connected Python callable for as long as the signal lives, past the display's own end. So nothing here holds the
display, and nothing is asked for one that has retired."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any
import weakref

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit


def connect_display(manager: Any, unit: QuickDisplayUnit, startup_generation: int) -> None:
    runtime, scene = unit.runtime, unit.runtime.scene_controller
    unit_ref = weakref.ref(unit)

    def on(signal: Any, asked: Callable[..., Any]) -> None:
        """``asked(display, ...)``, while the display lives."""
        def route(*args: Any) -> None:
            display = unit_ref()
            if display is not None and not display.is_retired:
                asked(display, *args)
        signal.connect(route)

    def alone(asked: Callable[..., Any]) -> Callable[..., None]:
        """For who needs no word on which display it was."""
        return lambda _display, *args: asked(*args)

    def input_to(asked: Callable[..., Any]) -> Callable[..., None]:
        return lambda display, *args: pass_input(manager, display, asked, display, *args)

    index = int(unit.screen_index)              # its end first: whatever fails from here on, the manager hears of that
    runtime.retirement_completed.connect(lambda _generation: manager._on_quick_runtime_retired(index))

    # The engine's -----------------------------------------------------------------------------------------------------
    for signal, asked in (
        (runtime.exit_requested, manager._on_exit_requested),
        (runtime.previous_requested, manager.previous_requested.emit),
        (runtime.next_requested, manager.next_requested.emit),
        (runtime.cycle_transition_requested, manager.cycle_transition_requested.emit),
        (runtime.pointer_moved, manager.pointer_moved.emit),
        (scene.jedi_mode_requested, manager.jedi_mode_requested.emit),
    ):
        signal.connect(asked)

    # Menu, pause, sound and slots -------------------------------------------------------------------------------------
    menus, pause, media, slots = manager.context_menus, manager.pause, manager.media_routes, manager.layout_slots.previews
    on(runtime.context_menu_requested, menus.refresh)
    on(runtime.context_menu_model.visibilityChanged, lambda display, visible: visible and menus.keep_one_open(display))
    on(scene.paused_resume_clicked, alone(pause.click_paused))
    on(scene.overlay_control_clicked, pause.press_glyph)
    on(runtime.play_pause_requested, pause.press_space)
    on(runtime.pause_toggle_requested, alone(pause.press_key))
    on(runtime.home_play_pause_requested, lambda display: media.press(display, "play"))
    on(runtime.previous_track_requested, lambda display: media.press(display, "previous"))
    on(runtime.next_track_requested, lambda display: media.press(display, "next"))
    on(runtime.slider_volume_up_requested, lambda display: display.request_app_volume_step(+1))
    on(runtime.slider_volume_down_requested, lambda display: display.request_app_volume_step(-1))
    on(runtime.global_volume_up_requested, lambda display: display.request_system_volume_step(+0.05))
    on(runtime.global_volume_down_requested, lambda display: display.request_system_volume_step(-0.05))
    on(runtime.global_mute_toggle_requested, lambda display: display.request_system_mute_toggle())
    slots.attach(unit)
    on(runtime.layout_slot_load_requested, slots.load_pressed)
    on(runtime.layout_slot_save_requested, slots.save_pressed)
    runtime.layout_slot_preview_dismiss_requested.connect(slots.dismiss)

    # The Visualizer ---------------------------------------------------------------------------------------------------
    view = manager.visualizer_view
    for signal, moves in (
        (runtime.view_orbit_rates_changed, view.set_orbit_rates),
        (runtime.view_framed_flight_rates_changed, view.set_flight_rates),
        (runtime.view_orbit_requested, view.orbit),
        (runtime.view_orbit_finished, view.save),
        (runtime.view_camera_reset_requested, view.reset),
        (runtime.view_auto_rotate_toggle_requested, view.toggle_auto_rotate),
        (runtime.visualizer_move_started, view.start_move),
        (runtime.visualizer_move_requested, view.move),
        (runtime.visualizer_scale_requested, view.scale),
        (runtime.visualizer_gesture_finished, view.finish),
        (runtime.scene_pan_started, view.start_pan),
        (runtime.scene_pan_requested, view.pan),
        (runtime.scene_pan_finished, view.finish),
    ):
        on(signal, lambda display, *args, moves=moves: pass_touch(manager, display, moves, *args))
    view.admit_input(unit)
    on(scene.visualizer_preset_step_requested, lambda display, step: pass_input(
        manager, display, manager.visualizer_change.request_preset, step))
    on(scene.visualizer_expand_requested, input_to(manager.expanded_view.press_glyph))
    on(scene.visualizer_expand_to_side_requested, input_to(manager.expanded_view.press_side))
    on(runtime.visualizer_expand_toggle_requested, input_to(manager.expanded_view.press_key))
    on(scene.visualizer_overlay_transport_requested, input_to(manager.expanded_overlays.press_media_control))
    on(scene.visualizer_overlay_seek_requested, input_to(manager.expanded_overlays.seek))

    # Edit -------------------------------------------------------------------------------------------------------------
    edit, frame, glyphs = manager.layout_edit, manager.visualizer_edit_frame, manager.hover_edit_glyphs
    on(runtime.custom_layout_edit_requested, edit.start_from_shortcut)
    on(scene.hover_edit_glyph_requested, glyphs.press)
    on(scene.visualizer_transfer_hover_changed, glyphs.point_at_arrow)
    for signal, asked in (
        (runtime.custom_layout_save_requested, edit.save),
        (runtime.custom_layout_cancel_requested, edit.cancel),
        (runtime.custom_layout_undo_requested, manager._quick_custom_layout_owner.undo_last_change),
        (scene.custom_layout_visualizer_orbit_requested, view.orbit_by_edit_drag),
        (scene.custom_layout_visualizer_orbit_finished, view.save),
        (scene.custom_layout_visualizer_geometry_changed, frame.refresh),
        (scene.custom_layout_selection_changed, frame.refresh),
    ):
        signal.connect(asked)

    # The picture and the display's own life ---------------------------------------------------------------------------
    on(runtime.transition_finalized, manager.image_batch.finalized)
    on(runtime.readiness_changed, lambda display, readiness: manager._on_quick_readiness_changed(
        display, readiness, startup_generation))
    on(runtime.display_identity_changed, lambda display, _identity: display.reanchor_for_current_bounds())
    runtime.topology_loss_detected.connect(lambda _loss: manager.monitor_watch.look_again("quick_binding_loss"))


def pass_input(manager: Any, unit: QuickDisplayUnit, asked: Callable[..., Any], *args: Any) -> None:
    """Something done to the Visualizer on ``unit``, while that display is this generation's and takes input."""
    if (not unit.is_retired and unit.runtime.runtime_generation == manager._runtime_generation
            and unit.runtime.input_controller.input_state.admission_open):
        asked(*args)


def pass_touch(manager: Any, unit: QuickDisplayUnit, moves: Callable[..., Any], *args: Any) -> None:
    """The same for what moves its view or its card: one that stands still because nothing plays wakes for it
    (``VisualizerPark.stir``)."""
    def touched() -> None:
        owner = manager.visualizer_admission.visualizer
        if owner is not None and not owner.is_retired:
            owner.stir()
        moves(*args)

    pass_input(manager, unit, touched)


__all__ = ["connect_display", "pass_input", "pass_touch"]
