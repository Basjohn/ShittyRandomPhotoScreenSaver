"""Generation-scoped Qt Quick runtime owner for one physical display."""

from __future__ import annotations

import weakref
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, QPoint, QSize, Signal
from PySide6.QtGui import QScreen

from rendering.widget_runtime_manager import WidgetRuntimeManager

from .auxiliary import QuickAuxiliaryController
from .context_menu import QuickContextMenuModel
from .cursor_controller import QuickCursorController
from .frame_pacer import QuickFramePacer
from .image_state import PresentationImage
from .input_controller import QuickInputController
from .layout_slot_preview import LayoutSlotPreviewModel
from .scene_controller import QuickSceneController, QuickSceneFactory
from .state import (
    QuickDisplayBindingLoss,
    QuickDisplayIdentity,
    QuickRuntimePhase,
    QuickSceneReadiness,
    QuickWindowPolicy,
)
from .transitions import (
    QuickTransitionController,
    TransitionCompletion,
    TransitionRequest,
    TransitionRun,
)
from .window import QuickDisplayWindow

if TYPE_CHECKING:
    from widgets.spotify_visualizer.render_bridge import VisualizerRenderIdentity
    from widgets.spotify_visualizer.render_state import ResolvedVisualizerPresentation, VisualizerRenderSnapshot

    from .visualizer.item import VisualizerRenderItem


class QuickDisplayRuntime(QObject):
    """Own one window/scene/pacer generation with only explicit runtime APIs."""

    readiness_changed = Signal(object)
    display_identity_changed = Signal(object)
    topology_loss_detected = Signal(object)
    transition_started = Signal(object)
    transition_finalized = Signal(object)
    retirement_completed = Signal(int)
    input_state_changed = Signal(object)
    exit_requested = Signal()
    previous_requested = Signal()
    next_requested = Signal()
    cycle_transition_requested = Signal()
    play_pause_requested = Signal()
    pointer_moved = Signal()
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
    layout_slot_preview_dismiss_requested = Signal()
    visualizer_expand_toggle_requested = Signal()
    pause_toggle_requested = Signal()
    # Floats: a drag's steps are fractions (an int signature truncated them all to nothing).
    view_orbit_rates_changed = Signal(float, float)
    view_framed_flight_rates_changed = Signal(float, float, float, float)
    view_orbit_requested = Signal(float, float)
    view_orbit_finished = Signal()
    view_camera_reset_requested = Signal()
    view_auto_rotate_toggle_requested = Signal()
    visualizer_move_started = Signal(QPoint)
    # Held-right pan over a pan-capable card (plan 1B.13): the global press, the offset since the press, end.
    scene_pan_started = Signal(QPoint)
    scene_pan_requested = Signal(QPoint)
    scene_pan_finished = Signal()
    visualizer_move_requested = Signal(QPoint, QPoint)
    visualizer_scale_requested = Signal(int)
    visualizer_gesture_finished = Signal()
    custom_layout_edit_requested = Signal()
    custom_layout_save_requested = Signal()
    custom_layout_cancel_requested = Signal()
    custom_layout_undo_requested = Signal()

    def __init__(
        self,
        *,
        screen_index: int,
        runtime_generation: int,
        screen: QScreen,
        scene_factory: QuickSceneFactory,
        window_policy: QuickWindowPolicy,
        interaction_mode_enabled: bool = False,
        ctrl_state_publisher: Callable[[bool], None] | None = None,
        custom_layout_active_provider: Callable[[], bool] | None = None,
        widget_runtime_manager: WidgetRuntimeManager | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._screen_index = int(screen_index)
        self._runtime_generation = int(runtime_generation)
        self._phase = QuickRuntimePhase.CONSTRUCTED
        self._window: QuickDisplayWindow | None = QuickDisplayWindow(
            screen_index=self._screen_index,
            runtime_generation=self._runtime_generation,
            screen=screen,
            policy=window_policy,
        )
        try:
            self._build(scene_factory, interaction_mode_enabled, ctrl_state_publisher, custom_layout_active_provider,
                        widget_runtime_manager)
        except BaseException:
            self.abandon()
            raise

    def abandon(self) -> None:
        """This display could not be finished, and nobody will retire it. Qt ends its window on this thread; left to
        Python's collector it would end on whichever thread that runs (R-318)."""
        self._window.queue_close()
        self._window.deleteLater()

    def _build(self, scene_factory: QuickSceneFactory, interaction_mode_enabled: bool,
               ctrl_state_publisher: Callable[[bool], None] | None,
               custom_layout_active_provider: Callable[[], bool] | None,
               widget_runtime_manager: WidgetRuntimeManager | None) -> None:
        """Everything behind the window, in the order in which the parts need each other."""
        self._display_identity = self._window.display_identity
        self._binding_loss: QuickDisplayBindingLoss | None = None
        self._input: QuickInputController | None = QuickInputController(
            screen_index=self._screen_index,
            runtime_generation=self._runtime_generation,
            interaction_mode_enabled=interaction_mode_enabled,
            ctrl_state_publisher=ctrl_state_publisher,
            custom_layout_active_provider=custom_layout_active_provider,
            parent=self,
        )
        self._window.bind_input_controller(self._input)
        self._cursor: QuickCursorController | None = QuickCursorController(
            window=self._window,
            screen_index=self._screen_index,
            runtime_generation=self._runtime_generation,
            parent=self,
        )
        self._window.bind_cursor_controller(self._cursor)
        refresh_rate = float(self._display_identity.refresh_rate_hz)
        if refresh_rate <= 0.0:
            raise RuntimeError(
                f"screen {self._screen_index} has invalid refresh rate: {refresh_rate}"
            )
        self._scene: QuickSceneController | None = QuickSceneController(
            window=self._window,
            factory=scene_factory,
        )
        self._scene_readiness = self._scene.readiness
        self._auxiliary: QuickAuxiliaryController | None = QuickAuxiliaryController(
            screen_index=self._screen_index,
            runtime_generation=self._runtime_generation,
            parent=self,
        )
        self._context_menu: QuickContextMenuModel | None = QuickContextMenuModel(
            screen_index=self._screen_index,
            runtime_generation=self._runtime_generation,
            parent=self,
        )
        self._scene.bind_context_menu_model(self._context_menu)
        self._layout_slot_preview: LayoutSlotPreviewModel | None = LayoutSlotPreviewModel(
            screen_index=self._screen_index, runtime_generation=self._runtime_generation, parent=self)
        self._scene.bind_layout_slot_preview_model(self._layout_slot_preview)
        self._input.set_view_orbit_hit_test(self._scene.visualizer_contains_scene_position)
        self._pacer: QuickFramePacer | None = QuickFramePacer(
            self._window,
            refresh_rate,
            driver_state_setter=self._scene.set_transition_frame_driver_state,
            driver_state_provider=self._scene.describe_transition_frame_driver,
        )
        self._transition: QuickTransitionController | None = (
            QuickTransitionController(
                runtime_generation=self._runtime_generation,
                frame_pacer=self._pacer,
                parent=self,
            )
        )
        self._scene.bind_perf_pacer_state_provider(self._pacer.describe)
        # Both links reach this runtime's parts weakly: a closure over ``self`` stored on its own child is a cycle that
        # keeps a retired runtime past its destruction barrier (reference counting alone) until a teardown step clears it.
        runtime_ref = weakref.ref(self)

        def _transition_active() -> bool:
            runtime = runtime_ref()
            transition = runtime._transition if runtime is not None else None
            return transition is not None and transition.is_active

        self._auxiliary.set_pixel_shift_defer_check(_transition_active)
        # Edit's suspension of the shift holds this display's walk at the origin (1C.4; operator, 6 Dec: an Edit
        # Save must not jump the whole layout back to an older offset).
        self._scene.set_pixel_shift_hold_target(self._auxiliary)
        # Exactly one presentation-neutral runtime capability/lifecycle/service
        # owner per display generation (H §7 cardinality). It is constructed
        # hostless; the per-display family presentation binder binds a registry
        # host and drives admission/service lifetimes through it. Never run a
        # second neutral manager in parallel for this display. A caller may hand
        # its own (Theme Studio's preview: made-up content, no provider).
        self._widget_runtime_manager: WidgetRuntimeManager | None = (
            widget_runtime_manager or WidgetRuntimeManager()
        )
        self._close_meta_calls_queued = False
        self._window_delete_queued = False
        self._retirement_emitted = False
        self._retired_window_state: dict[str, Any] | None = None
        self._retired_scene_state: dict[str, Any] | None = None
        self._retired_pacer_state: dict[str, Any] | None = None
        self._retired_input_state: dict[str, Any] | None = None
        self._retired_auxiliary_state: dict[str, Any] | None = None
        self._retired_cursor_state: dict[str, Any] | None = None
        self._retired_context_menu_state: dict[str, Any] | None = None
        self._retired_transition_state: dict[str, Any] | None = None

        self._visualizer_place_listener: Callable[[], None] | None = None
        self._window.display_identity_changed.connect(
            self._on_display_identity_changed
        )
        self._window.scene_rect_changed.connect(self._tell_visualizer_place)
        self._window.binding_lost.connect(self._on_window_binding_lost)
        self._window.visibleChanged.connect(self._on_visibility_changed)
        self._window.destroyed.connect(self._on_window_destroyed)
        self._window.orbit_cleanup_completed.connect(self._maybe_queue_window_deletion)
        self._scene.readiness_changed.connect(self._on_scene_readiness_changed)
        self._scene.custom_layout_save_requested.connect(
            self.custom_layout_save_requested.emit
        )
        self._auxiliary.state_changed.connect(self._scene.apply_auxiliary_state)
        self._scene.apply_auxiliary_state(self._auxiliary.state)
        self._auxiliary.state_changed.connect(self._cursor.apply_auxiliary_state)
        self._cursor.apply_auxiliary_state(self._auxiliary.state)
        self._input.input_state_changed.connect(self._auxiliary.apply_input_state)
        self._auxiliary.apply_input_state(self._input.input_state)
        self._context_menu.visibilityChanged.connect(
            self._input.set_context_menu_active
        )
        self._input.input_state_changed.connect(self._scene.apply_input_state)
        self._input.widget_glow_pressed.connect(self._scene.apply_widget_glow_press)
        self._input.admitted_pointer_pressed.connect(
            self._scene.apply_admitted_pointer_press
        )
        self._scene.apply_input_state(self._input.input_state)
        self._transition.run_changed.connect(self._scene.set_transition_run)
        self._scene.transition_first_frame.connect(self._on_transition_first_frame)
        self._input.input_state_changed.connect(self.input_state_changed.emit)
        self._input.exit_requested.connect(self.exit_requested.emit)
        self._input.previous_image_requested.connect(self.previous_requested.emit)
        self._input.next_image_requested.connect(self.next_requested.emit)
        self._input.cycle_transition_requested.connect(
            self.cycle_transition_requested.emit
        )
        self._input.play_pause_requested.connect(self.play_pause_requested.emit)
        self._input.pointer_moved.connect(self.pointer_moved.emit)
        self._input.home_play_pause_requested.connect(
            self.home_play_pause_requested.emit
        )
        self._input.previous_track_requested.connect(
            self.previous_track_requested.emit
        )
        self._input.next_track_requested.connect(self.next_track_requested.emit)
        self._input.slider_volume_up_requested.connect(
            self.slider_volume_up_requested.emit
        )
        self._input.slider_volume_down_requested.connect(
            self.slider_volume_down_requested.emit
        )
        self._input.global_volume_up_requested.connect(
            self.global_volume_up_requested.emit
        )
        self._input.global_volume_down_requested.connect(
            self.global_volume_down_requested.emit
        )
        self._input.global_mute_toggle_requested.connect(
            self.global_mute_toggle_requested.emit
        )
        # Order matters (direct connections run in connection order): the product
        # owner refreshes the retained entries first, so the menu never becomes
        # visible with stale rows that rebuild on screen.
        self._input.context_menu_requested.connect(self.context_menu_requested.emit)
        self._input.context_menu_requested.connect(
            self._on_context_menu_requested
        )
        self._input.layout_slot_load_requested.connect(
            self.layout_slot_load_requested.emit
        )
        self._input.layout_slot_save_requested.connect(
            self.layout_slot_save_requested.emit
        )
        self._input.layout_slot_preview_dismiss_requested.connect(self.layout_slot_preview_dismiss_requested.emit)
        self._input.visualizer_expand_toggle_requested.connect(
            self.visualizer_expand_toggle_requested.emit
        )
        self._input.pause_toggle_requested.connect(self.pause_toggle_requested.emit)
        self._input.view_orbit_rates_changed.connect(self.view_orbit_rates_changed.emit)
        self._input.view_framed_flight_rates_changed.connect(self.view_framed_flight_rates_changed.emit)
        self._input.view_orbit_requested.connect(self.view_orbit_requested.emit)
        self._input.view_orbit_finished.connect(self.view_orbit_finished.emit)
        self._input.view_camera_reset_requested.connect(self.view_camera_reset_requested.emit)
        self._input.view_auto_rotate_toggle_requested.connect(self.view_auto_rotate_toggle_requested.emit)
        self._scene.visualizer_camera_reset_requested.connect(self.view_camera_reset_requested.emit)
        self._input.visualizer_move_started.connect(self.visualizer_move_started.emit)
        self._input.visualizer_move_requested.connect(self.visualizer_move_requested.emit)
        self._input.visualizer_scale_requested.connect(self.visualizer_scale_requested.emit)
        self._input.visualizer_gesture_finished.connect(self.visualizer_gesture_finished.emit)
        self._input.scene_pan_started.connect(self.scene_pan_started.emit)
        self._input.scene_pan_requested.connect(self.scene_pan_requested.emit)
        self._input.scene_pan_finished.connect(self.scene_pan_finished.emit)
        self._input.diagnostic_capture_requested.connect(self._capture_diagnostic_key_edge)
        self._input.screen_capture_requested.connect(self._capture_whole_screen)
        self._input.custom_layout_edit_requested.connect(
            self.custom_layout_edit_requested.emit
        )
        self._input.custom_layout_save_requested.connect(
            self.custom_layout_save_requested.emit
        )
        self._input.custom_layout_cancel_requested.connect(
            self.custom_layout_cancel_requested.emit
        )
        self._input.custom_layout_undo_requested.connect(
            self.custom_layout_undo_requested.emit
        )
        # The child-lock glyph is display-local transient QML chrome, unlike
        # session-owned geometry undo. Route L to the same on-screen control.
        self._input.custom_layout_lock_requested.connect(
            self._scene.toggle_selected_child_edit_lock
        )

    def _capture_diagnostic_key_edge(self) -> None:
        # No persistent capture objects. Reject a late key delivered across the
        # beginning of retirement (the strict lifecycle barrier is untouched).
        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            return
        if self._window is None or self._scene is None:
            return
        from .diagnostic_capture import capture_key_edge
        capture_key_edge(window=self._window, scene=self._scene,
                         screen_index=self._screen_index)

    def _capture_whole_screen(self) -> None:
        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED) or self._window is None:
            return
        from .diagnostic_capture import capture_whole_screen
        capture_whole_screen(screen=self._window.bound_screen, screen_index=self._screen_index)

    @property
    def screen_index(self) -> int:
        return self._screen_index

    @property
    def runtime_generation(self) -> int:
        return self._runtime_generation

    @property
    def phase(self) -> QuickRuntimePhase:
        return self._phase

    @property
    def display_identity(self) -> QuickDisplayIdentity:
        return self._display_identity

    @property
    def binding_loss(self) -> QuickDisplayBindingLoss | None:
        return self._binding_loss

    @property
    def scene_readiness(self) -> QuickSceneReadiness:
        return self._scene_readiness

    @property
    def window(self) -> QuickDisplayWindow:
        window = self._window
        if window is None:
            raise RuntimeError("Quick display window has retired")
        return window

    @property
    def scene_controller(self) -> QuickSceneController:
        scene = self._scene
        if scene is None:
            raise RuntimeError("Quick scene controller has retired")
        return scene

    @property
    def frame_pacer(self) -> QuickFramePacer:
        pacer = self._pacer
        if pacer is None:
            raise RuntimeError("Quick frame pacer has retired")
        return pacer

    @property
    def input_controller(self) -> QuickInputController:
        controller = self._input
        if controller is None:
            raise RuntimeError("Quick input controller has retired")
        return controller

    @property
    def auxiliary_controller(self) -> QuickAuxiliaryController:
        controller = self._auxiliary
        if controller is None:
            raise RuntimeError("Quick auxiliary controller has retired")
        return controller

    @property
    def context_menu_model(self) -> QuickContextMenuModel:
        model = self._context_menu
        if model is None:
            raise RuntimeError("Quick context menu model has retired")
        return model

    @property
    def layout_slot_preview(self) -> LayoutSlotPreviewModel:
        model = self._layout_slot_preview
        if model is None:
            raise RuntimeError("Quick layout slot preview has retired")
        return model

    @property
    def transition_controller(self) -> QuickTransitionController:
        controller = self._transition
        if controller is None:
            raise RuntimeError("Quick transition controller has retired")
        return controller

    @property
    def cursor_controller(self) -> QuickCursorController:
        controller = self._cursor
        if controller is None:
            raise RuntimeError("Quick cursor controller has retired")
        return controller

    @property
    def widget_runtime_manager(self) -> WidgetRuntimeManager:
        manager = self._widget_runtime_manager
        if manager is None:
            raise RuntimeError("Quick widget runtime manager has retired")
        return manager

    def show_on_screen(self) -> None:
        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            raise RuntimeError("cannot show a retiring Quick display runtime")
        if self._binding_loss is not None:
            raise RuntimeError("cannot show a topology-displaced Quick display runtime")
        self.auxiliary_controller.resume()
        self.input_controller.reset_initial_position()
        self.window.show_on_screen()

    def hide(self) -> None:
        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            return
        was_visible = self.window.isVisible()
        self.context_menu_model.dismiss()
        self.layout_slot_preview.dismiss()
        self.frame_pacer.pause()
        self.auxiliary_controller.pause()
        self.input_controller.reset_initial_position()
        self.window.queue_hide()
        if not was_visible:
            self._set_phase(QuickRuntimePhase.PAUSED)

    def quiesce_for_runtime_pause(self) -> None:
        self.hide()

    def set_display_power(self, on: bool) -> bool:
        """Console displays off/on (``core.display_power``): stop or allow transition frames.

        Off snaps an in-flight transition to its authored destination once, so
        nothing is left mid-run to jump on resume, then suspends native frame demand. PAUSED Float's tick
        pauses with it. The window stays visible and bound: wake input must
        still reach it, and visibility and topology keep their own pause
        owners. Returns whether demand changed.
        """

        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            return False
        scene = self._scene
        if scene is not None:
            scene.set_paused_float_power(on)                  # PAUSED Float's tick pauses while dark (decision 15)
        pacer, transition = self._pacer, self._transition
        if pacer is None or transition is None:
            return False
        if not on:
            transition.cancel_current(reason="display-power-off")
        return pacer.set_power_suspended(not on)

    # ------------------------------------------------------------------ this display as a ``VisualizerHost``
    # (``widgets.spotify_visualizer.visualizer_host``; a QObject cannot inherit a Protocol, so a test compares the two.)

    @property
    def visualizer_screen(self) -> QScreen | None:
        return self.window.bound_screen

    @property
    def visualizer_area(self) -> tuple[float, float]:
        _x, _y, width, height = self._display_identity.geometry
        return (float(width), float(height))

    @property
    def visualizer_exact_area(self) -> tuple[float, float]:
        size = None if self._scene is None else self._scene.visible_display_size()
        return self.visualizer_area if size is None else size

    @property
    def visualizer_pixel_ratio(self) -> float:
        ratio = float(self._display_identity.device_pixel_ratio)
        return ratio if ratio > 0.0 else 1.0

    @property
    def visualizer_item(self) -> VisualizerRenderItem:
        return self.scene_controller.visualizer_item

    @property
    def visualizer_environment(self) -> tuple[PresentationImage | None, float | None]:
        """A running transition's photograph wins from its start (``announce_incoming_image``)."""
        scene = self.scene_controller
        incoming = scene.incoming_image
        return incoming if incoming is not None else (scene.presentation_image, None)

    def apply_visualizer_presentation(self, presentation: ResolvedVisualizerPresentation) -> None:
        self.scene_controller.apply_visualizer_presentation(presentation, active=True)

    def request_visualizer_present(self) -> bool:
        return self.scene_controller.request_visualizer_present()

    def drop_visualizer_retained_frame(self) -> None:
        self.scene_controller.drop_visualizer_retained_frame()

    def resolve_visualizer_framed_view(self, presentation: ResolvedVisualizerPresentation) -> None:
        self.scene_controller.resolve_visualizer_framed_view(presentation)

    def begin_visualizer_prewarm(self, identity: VisualizerRenderIdentity,
                                 presentation: ResolvedVisualizerPresentation) -> bool:
        scene = self._scene
        return scene is not None and scene.begin_visualizer_prewarm(identity, presentation)

    def feed_visualizer_prewarm(self, snapshot: VisualizerRenderSnapshot | None) -> None:
        if self._scene is not None:
            self._scene.feed_visualizer_prewarm(snapshot)

    def visualizer_prewarm_prepared(self, identity: VisualizerRenderIdentity) -> bool:
        scene = self._scene
        return scene is not None and scene.visualizer_prewarm_prepared(identity)

    def end_visualizer_prewarm(self) -> None:
        if self._scene is not None:
            self._scene.end_visualizer_prewarm()

    def capture_visualizer_history(self) -> bool:
        scene = self._scene
        return scene is not None and scene.capture_visualizer_history()

    def visualizer_history_captured(self) -> bool:
        scene = self._scene
        return scene is None or scene.visualizer_history_captured()

    def admit_visualizer_input(self, *, double_click: Any, middle_click: Any,
                               volume_wheel: Callable[[int], bool]) -> None:
        scene = self.scene_controller
        scene.set_visualizer_double_click_admission(double_click)
        scene.set_visualizer_middle_click_admission(middle_click)
        scene.set_visualizer_volume_wheel_handler(volume_wheel)

    def clear_visualizer_input(self) -> None:
        scene = self._scene
        if scene is not None:
            scene.set_visualizer_double_click_admission(None)
            scene.set_visualizer_middle_click_admission(None)
            scene.set_visualizer_volume_wheel_handler(None)

    def visualizer_contains_scene_position(self, scene_position: Any) -> bool:
        scene = self._scene
        return scene is not None and scene.visualizer_contains_scene_position(scene_position)

    def set_visualizer_expanded_overlays_drawn(self, drawn: bool) -> None:
        if self._scene is not None:
            self._scene.set_visualizer_expanded_overlays_drawn(drawn)

    def show_visualizer_preparation(self, name: str, share: float) -> None:
        if self._scene is not None:
            self._scene.show_visualizer_preparation(name, share)

    def set_visualizer_quiet(self, quiet: bool, fade_s: float) -> None:
        if self._scene is not None:
            self._scene.set_visualizer_quiet(quiet, fade_s)

    def discard_unowned_visualizer_admission(self) -> None:
        if self._scene is not None:
            self._scene.discard_unowned_visualizer_admission()

    def bind_visualizer_render_source(
        self,
        controller: Any,
        *,
        engine_generation: int,
        activation_id: int,
    ) -> Any:
        """Bind one exact visualizer activation's render bridge into this scene.

        The display owner opens render admission on the presentation-neutral
        runtime controller and hands its latest-state snapshot bridge to the
        retained scene item for the current runtime generation. Logical ownership
        stays with the controller; only the bounded immutable bridge crosses into
        render. Returns the exact ``VisualizerRenderIdentity`` for caller proof.
        """

        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            raise RuntimeError("cannot bind a visualizer source on a retiring runtime")
        identity = controller.begin_render_activation(
            engine_generation=int(engine_generation),
            activation_id=int(activation_id),
        )
        self.scene_controller.set_visualizer_render_source(
            controller.render_bridge,
            identity,
        )
        return identity

    def bind_visualizer_view(
        self,
        override_sink: Callable[[tuple[float, float] | None, object], None],
        *,
        framed_view_sink: Callable[[object], None],
        motion_span_sink: Callable[[float | None], None],
        environment_listener: Callable[[], None],
        place_listener: Callable[[], None],
    ) -> None:
        """Bind the visualizer CUSTOM viewport/orientation ownership once.

        The display owner wires the retained CUSTOM config sink to the visualizer
        runtime controller's ``set_custom_viewport_override`` so edge drags and
        discrete quarter-turn edits drive only temporary working layout state.
        Ordinary committed physical extent/orientation stay on the controller's
        commit path. Retiring CUSTOM falls back to that committed truth. Only
        plain typed values cross this seam; no QQuickItem/QScreen/render-thread
        object enters logical state, and no second config map/queue/timer/clock
        is introduced. ``framed_view_sink`` (the controller's ``set_framed_view``)
        receives the drawn card's framed view at the scene's geometry edges (N0.4);
        ``environment_listener`` hears that ``visualizer_environment`` changed, ``place_listener`` that
        ``visualizer_area``, ``visualizer_exact_area`` or ``visualizer_pixel_ratio`` did.
        """

        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            raise RuntimeError("cannot bind the visualizer's view on a retiring runtime")
        for name, sink in (("viewport override sink", override_sink), ("framed view sink", framed_view_sink),
                           ("motion span sink", motion_span_sink), ("environment listener", environment_listener),
                           ("place listener", place_listener)):
            if not callable(sink):
                raise TypeError(f"visualizer {name} must be callable")
        scene = self.scene_controller
        scene.set_visualizer_viewport_config_sink(
            override_sink, framed_view_sink=framed_view_sink, motion_span_sink=motion_span_sink)
        scene.set_presentation_image_listener(environment_listener)
        self._visualizer_place_listener = place_listener

    def release_visualizer_view(self) -> None:
        self._visualizer_place_listener = None
        scene = self._scene
        if scene is not None:
            scene.set_visualizer_viewport_config_sink(None)
            scene.set_presentation_image_listener(None)

    def get_target_size(self) -> QSize:
        """Return this display's target image pixel size (logical size x DPR).

        This is the physical pixel extent the image pipeline should process to for
        this display, derived from the bound display identity - no legacy widget
        or compositor surface is consulted.
        """

        _x, _y, width, height = self._display_identity.geometry
        dpr = float(self._display_identity.device_pixel_ratio)
        if dpr <= 0.0:
            dpr = 1.0
        return QSize(
            max(1, int(round(float(width) * dpr))),
            max(1, int(round(float(height) * dpr))),
        )

    def set_presentation_image(self, image: PresentationImage | None) -> None:
        """Publish immutable base-image state into this display generation."""

        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            raise RuntimeError("cannot update a retiring Quick display runtime")
        if self.transition_controller.is_active:
            raise RuntimeError("cannot replace the base image during a transition run")
        self.scene_controller.set_presentation_image(image)

    def start_transition(
        self,
        request: TransitionRequest,
        *,
        on_finalized: Callable[[TransitionCompletion], None] | None = None,
    ) -> TransitionRun:
        """Start one presentation-neutral run against the current base image."""

        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            raise RuntimeError("cannot transition a retiring Quick display runtime")
        if self._binding_loss is not None:
            raise RuntimeError("cannot transition a topology-displaced Quick runtime")
        current = self.scene_controller.presentation_image
        if current != request.source_image:
            raise ValueError("transition source does not match the current base image")

        def _finalize_destination(completion: TransitionCompletion) -> None:
            try:
                scene = self._scene
                if scene is not None and scene.readiness.admission_open:
                    scene.set_presentation_image(request.destination_image)
            finally:
                self.transition_finalized.emit(completion)
                if on_finalized is not None:
                    on_finalized(completion)

        run = self.transition_controller.start(
            request,
            waiting=self.scene_controller.tells_transition_first_frame,
            on_finalized=_finalize_destination,
        )
        # What follows the photograph (a reflecting Visualizer's wallpaper) changes with the
        # transition, from its start and over its duration, not after it.
        self.scene_controller.announce_incoming_image(request.destination_image, request.duration_ms / 1000.0)
        self.transition_started.emit(run)
        return run

    def _on_transition_first_frame(self, run: TransitionRun, first_frame_ns: int) -> None:
        """The scene drew the waiting run's first frame (or can no longer draw one): its course begins there."""

        if self._transition is not None:
            self._transition.begin_if_current(
                run_id=run.run_id,
                runtime_generation=run.request.runtime_generation,
                first_frame_ns=first_frame_ns,
            )

    def cancel_transition(self, *, reason: str) -> bool:
        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            return False
        return self.transition_controller.cancel_current(reason=reason)

    def close_runtime(self) -> bool:
        """Begin exact retirement without blocking Python on the render thread."""

        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            if self._window is not None and self._window.orbit_cleanup_pending:
                self._window.cancel_plain_orbit()
            return False

        self._set_phase(QuickRuntimePhase.RETIRING)
        self.input_controller.close_input()
        self.context_menu_model.close()
        self.layout_slot_preview.close()
        self.auxiliary_controller.close()
        self.cursor_controller.close()
        self.transition_controller.close()
        # Retire the neutral capability/service owner's generation-owned provider
        # and model lifetimes exactly once before scene/render teardown, so no
        # generation-owned runtime service outlives its display generation.
        if self._widget_runtime_manager is not None:
            self._widget_runtime_manager.cleanup()
        self.frame_pacer.close()
        self.scene_controller.quiesce_for_retirement()
        # This is the only legal window retirement entry: QuickDisplayWindow
        # queues C++ meta-calls so Python does not hold the GIL while Qt waits
        # for the threaded scene graph.
        self.window.queue_close()
        self._close_meta_calls_queued = True
        self._maybe_queue_window_deletion()
        return True

    def describe_runtime_state(self) -> dict[str, Any]:
        window_state = self._retired_window_state
        if window_state is None and self._window is not None:
            window_state = self._window.describe_window_state()
        scene_state = self._retired_scene_state
        if scene_state is None and self._scene is not None:
            scene_state = self._scene.describe_scene_state()
        pacer_state = self._retired_pacer_state
        if pacer_state is None and self._pacer is not None:
            pacer_state = self._pacer.describe()
        input_state = self._retired_input_state
        if input_state is None and self._input is not None:
            input_state = self._input.describe_input_state()
        transition_state = self._retired_transition_state
        if transition_state is None and self._transition is not None:
            transition_state = self._transition.describe()
        auxiliary_state = self._retired_auxiliary_state
        if auxiliary_state is None and self._auxiliary is not None:
            auxiliary_state = self._auxiliary.describe()
        cursor_state = self._retired_cursor_state
        if cursor_state is None and self._cursor is not None:
            cursor_state = self._cursor.describe()
        context_menu_state = self._retired_context_menu_state
        if context_menu_state is None and self._context_menu is not None:
            context_menu_state = self._context_menu.describe()
        return {
            "screen_index": self._screen_index,
            "runtime_generation": self._runtime_generation,
            "phase": self._phase.value,
            "display_identity": self._display_identity.as_dict(),
            "binding_loss": (
                None if self._binding_loss is None else self._binding_loss.as_dict()
            ),
            "scene_readiness": self._scene_readiness.as_dict(),
            "window": window_state,
            "scene": scene_state,
            "frame_pacer": pacer_state,
            "input": input_state,
            "auxiliary": auxiliary_state,
            "cursor": cursor_state,
            "context_menu": context_menu_state,
            "transition": transition_state,
            "close_meta_calls_queued": self._close_meta_calls_queued,
            "window_delete_queued": self._window_delete_queued,
            "retirement_completed": self._retirement_emitted,
            "widget_runtime_manager": {
                "present": self._widget_runtime_manager is not None,
                "retired": (
                    self._widget_runtime_manager is None
                    or self._widget_runtime_manager.is_retired
                ),
            },
        }

    def _on_display_identity_changed(self, identity: QuickDisplayIdentity) -> None:
        if (
            self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED)
            or self._binding_loss is not None
        ):
            return
        self._display_identity = identity
        if self._pacer is not None:
            self._pacer.set_target_hz(identity.refresh_rate_hz)
        if self._cursor is not None:
            self._cursor.refresh_display_metrics()
        self.display_identity_changed.emit(identity)
        self._tell_visualizer_place()

    def _tell_visualizer_place(self, *_args: object) -> None:
        if self._visualizer_place_listener is not None:
            self._visualizer_place_listener()

    def _on_window_binding_lost(self, loss: QuickDisplayBindingLoss) -> None:
        if (
            self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED)
            or self._binding_loss is not None
        ):
            return
        if (
            loss.screen_index != self._screen_index
            or loss.runtime_generation != self._runtime_generation
            or loss.expected_screen_key != self._display_identity.screen_key
        ):
            raise RuntimeError("Quick display binding-loss identity mismatch")

        self._binding_loss = loss
        self.transition_controller.cancel_current(reason="topology-loss")
        self.frame_pacer.pause()
        self.context_menu_model.close()
        self.layout_slot_preview.close()
        self.auxiliary_controller.close()
        self.cursor_controller.close()
        self.input_controller.close_input()
        self._set_phase(QuickRuntimePhase.PAUSED)
        self.topology_loss_detected.emit(loss)

    def _on_visibility_changed(self, visible: bool) -> None:
        if self._phase not in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            if self._binding_loss is not None:
                self.frame_pacer.pause()
                self._set_phase(QuickRuntimePhase.PAUSED)
                if visible:
                    self.window.queue_hide()
            elif visible:
                self.frame_pacer.resume()
            else:
                self.frame_pacer.pause()
                self.input_controller.reset_initial_position()
            if self._binding_loss is None:
                self._set_phase(
                    QuickRuntimePhase.VISIBLE if visible else QuickRuntimePhase.PAUSED
                )

    def _on_context_menu_requested(self, global_pos: QPoint) -> None:
        if self._phase in (QuickRuntimePhase.RETIRING, QuickRuntimePhase.RETIRED):
            return
        local_pos = self.window.mapFromGlobal(global_pos)
        self.context_menu_model.open_at(local_pos.x(), local_pos.y())

    def _on_scene_readiness_changed(self, readiness: QuickSceneReadiness) -> None:
        self._scene_readiness = readiness
        self.readiness_changed.emit(readiness)
        self._maybe_queue_window_deletion()

    def _maybe_queue_window_deletion(self) -> None:
        if (
            self._phase is not QuickRuntimePhase.RETIRING
            or not self._close_meta_calls_queued
            or self._window_delete_queued
            or not self._scene_readiness.qml_objects_retired
        ):
            return
        window = self._window
        scene = self._scene
        if window is None or scene is None:
            return
        if window.orbit_cleanup_pending or window.isSceneGraphInitialized():
            return
        scene.finalize_retirement()
        self._retired_scene_state = scene.describe_scene_state()
        self._retired_window_state = window.describe_window_state()
        if self._pacer is not None:
            self._retired_pacer_state = self._pacer.describe()
        if self._input is not None:
            self._retired_input_state = self._input.describe_input_state()
        if self._auxiliary is not None:
            self._retired_auxiliary_state = self._auxiliary.describe()
        if self._cursor is not None:
            self._retired_cursor_state = self._cursor.describe()
        if self._context_menu is not None:
            self._retired_context_menu_state = self._context_menu.describe()
        if self._transition is not None:
            self._retired_transition_state = self._transition.describe()
        self._window_delete_queued = True
        window.deleteLater()

    def _on_window_destroyed(self, *_args: object) -> None:
        if self._phase is not QuickRuntimePhase.RETIRING:
            return
        self._window = None
        self._scene = None
        self._pacer = None
        self._transition = None
        if self._widget_runtime_manager is not None:
            self._widget_runtime_manager.cleanup()
            self._widget_runtime_manager = None
        if self._auxiliary is not None:
            self._retired_auxiliary_state = self._auxiliary.describe()
            self._auxiliary.deleteLater()
            self._auxiliary = None
        if self._cursor is not None:
            self._retired_cursor_state = self._cursor.describe()
            self._cursor.deleteLater()
            self._cursor = None
        if self._context_menu is not None:
            self._retired_context_menu_state = self._context_menu.describe()
            self._context_menu.deleteLater()
            self._context_menu = None
        if self._input is not None:
            self._retired_input_state = self._input.describe_input_state()
            self._input.deleteLater()
            self._input = None
        self._set_phase(QuickRuntimePhase.RETIRED)
        if not self._retirement_emitted:
            self._retirement_emitted = True
            self.retirement_completed.emit(self._runtime_generation)

    def _set_phase(self, phase: QuickRuntimePhase) -> None:
        self._phase = phase
