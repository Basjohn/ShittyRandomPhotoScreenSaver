"""
Display manager for multi-monitor support.

Owns one authoritative Quick display unit for each selected screen.
"""
import logging
import random
import math
import weakref
from copy import deepcopy
from dataclasses import asdict, replace
from types import MappingProxyType
from typing import Any, Callable, Iterable, List, Dict, Optional, Set, Mapping
from PySide6.QtCore import QEvent, QObject, QPoint, Signal, Slot, QUrl, Qt
from PySide6.QtGui import QGuiApplication, QScreen, QDesktopServices

from core.logging.logger import (
    get_logger,
    is_perf_metrics_enabled,
    is_viz_diagnostics_enabled,
)
from core.resources.manager import ResourceManager
from core.screen_labels import screen_labels
from core.settings.capability_activation import (
    apply_transition_menu_selection,
    get_activated_transition_names,
    get_effective_random_pool,
    is_widget_family_effective,
)
from core.settings.defaults import get_default_setting
from core.settings.default_contract import require_canonical_default
from core.settings.stored_values import freeze
from core.constants.timing import TRANSITION_STAGGER_MS
from engine.pause_owner import MANUAL_RESUME_REASONS, PAUSE_SETTINGS_SESSION, PAUSE_USER, PauseState
from rendering.display_modes import DisplayMode
from rendering.transition_registry import (
    canonicalize_transition_name,
    is_transition_available_for_hw,
    is_transition_available_on_backend,
)
from rendering.quick.context_menu import (
    SELECT_PRESET_ACTION,
    QuickPresetMenuRows,
    build_quick_context_menu_entries,
    enforce_single_visible_context_menu,
    parse_preset_menu_payload,
)
from rendering.quick.ctrl_coordinator import SharedCtrlCoordinator
from rendering.quick.custom_layout_hydration import (
    apply_quick_committed_payloads,
    resolve_quick_committed_geometry,
    resolve_quick_committed_variant_state,
    resolve_quick_committed_entry,
    resolve_visualizer_custom_entry,
)
from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner
from rendering.quick.display_unit import QuickDisplayUnit, create_quick_display_unit
from rendering.quick.display_processing import DisplayProcessingDescriptor
from rendering.quick.image_state import PresentationImage
from rendering.quick.startup_desktop_capture import capture_startup_desktop_pixmap
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.startup_reveal import (
    QUICK_STARTUP_DESKTOP_CROSSFADE_DURATION_MS,
    QUICK_STARTUP_REVEAL_DELAY_MS,
    QUICK_STARTUP_REVEAL_DURATION_MS,
    QuickStartupRevealCoordinator,
)
from rendering.quick.state import (
    QuickSceneReadiness,
    QuickWindowPolicy,
    QuickWindowRole,
)
from rendering.quick.transitions.request_resolution import (
    RandomTransitionSelection,
    ResolvedQuickTransitionSpec,
    resolve_quick_transition_spec,
)
from rendering.quick.transitions.run_geometry import (
    has_run_geometry,
    prepare_display_run_geometry,
)
from core.authored_clock import authored_now

logger = get_logger(__name__)
REDDIT_FLUSH_LOGGING = True  # Set to False to silence deferred Reddit flush diagnostics once stable.
MONITOR_RECONCILE_DELAY_MS = 250
# Bound each off-frame GL preparation to one program/target operation, then
# space the next job through the already-owned one-shot scheduler. No redraw.
IDLE_TRANSITION_WARM_STEP_SPACING_MS = 200
IDLE_TRANSITION_WARM_MAX_STEPS_PER_DISPLAY = 96
# Once one display of a generation is reveal-ready, a sibling that has not
# reached its first frame within this bound no longer holds every other
# display's widgets behind the closed startup gate. Healthy staggered displays
# become ready within ~2 s of each other (100 ms show stagger, 200 ms image
# stagger, 1.3 s desktop crossfade), so the bound only ever expires for a stall.
QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS = 6000
MONITOR_TOPOLOGY_SCREEN_SIGNAL_NAMES = (
    "geometryChanged",
    "availableGeometryChanged",
    "virtualGeometryChanged",
    "logicalDotsPerInchChanged",
    "physicalDotsPerInchChanged",
)



def _links_open_in_place() -> bool:
    """The Dashboard route: the link opens directly and the product keeps running. The Diagnostic build shares it except
    on a secure desktop, where it hands the link to the helper and exits, as the saver does everywhere."""
    from core.build_profile import is_diagnostic_build
    from core.dashboard import is_dashboard_build
    from core.windows.secure_url_launcher import on_secure_desktop

    return bool(is_dashboard_build() or is_diagnostic_build()) and not on_secure_desktop()


try:  # Windows-only bridge for ProgramData queue
    from core.windows import reddit_helper_bridge
except Exception:  # pragma: no cover - non-Windows or optional import failure
    reddit_helper_bridge = None


class _IdleTransitionWarmReporter(QObject):
    """Qt-queued result ferry from a NoStage render job to its GUI owner."""

    finished = Signal(int, bool)



def _visualizer_host_binding(manager: Any) -> "VisualizerHostBinding":
    """The Visualizer host binding over this manager's "which unit" record.

    Every service reaches the manager through a weak reference: the binding's
    Media-docking observer lives on a display presenter and must never keep a
    retired manager alive.
    """

    from widgets.spotify_visualizer.visualizer_host_binding import (
        VisualizerHostBinding,
        VisualizerHostServices,
    )

    manager_ref = weakref.ref(manager)

    def _live() -> Any:
        live = manager_ref()
        if live is None:
            raise RuntimeError("visualizer host binding outlived its display manager")
        return live

    def _record_admission(owner: Any, unit: Any) -> None:
        live = _live()
        live._quick_visualizer_owner = owner
        live._quick_visualizer_unit = unit
        if owner is None:
            # The one place an admission ends (retire, reload, Settings, topology, a failed construction).
            live._drop_quick_visualizer_preparation()
            _takeover_owner_retired(live)
        else:
            # The first click of a run is prepared too, once the first activation has settled; from now every write of
            # its inputs prepares again.
            live._watch_prepared_step_inputs()
            live._prepare_quick_visualizer_next_steps()

    def _record_unit(unit: Any) -> None:
        live = _live()
        live._quick_visualizer_unit = unit
        countdown = live._quick_visualizer_settle_edge
        if countdown is not None and countdown.armed:
            live._prepare_quick_visualizer_next_steps()     # the count moves to the new unit's window

    def _caller_retired() -> bool:
        live = manager_ref()
        return live is None or bool(live._retired)

    def _edit_layout_profile_activator(target: str) -> bool:
        live = _live()
        layout = live._quick_custom_layout_owner
        # Fullscreen Edit, and an Edit beside the expanded view (plan 1B.1), hold no Visualizer item: a capable ->
        # capable switch has no profile to stage.
        return (not layout.is_editing or not _edit_holds_visualizer(live)
                or layout.activate_edit_visualizer_profile(target))

    def _release_view_state() -> None:
        live = _live()
        live._persist_quick_visualizer_view()
        live._quick_scene_view_gesture = None
        live._quick_view_pose_owner = None

    # Input admissions live on a scene controller: a late click after the
    # manager is gone is ignored, never raised into Qt's event handler.
    def _cycle_mode() -> None:
        live = manager_ref()
        if live is not None:
            live._cycle_quick_visualizer_mode()

    def _cycle_preset() -> None:
        live = manager_ref()
        if live is not None:
            live._cycle_quick_visualizer_preset()

    def _volume_step(direction: int) -> bool:
        live = manager_ref()
        return False if live is None else bool(
            live._request_quick_app_volume_step_from_visualizer(direction)
        )

    return VisualizerHostBinding(VisualizerHostServices(
        admitted_owner=lambda: _live()._quick_visualizer_owner,
        admitted_unit=lambda: _live()._quick_visualizer_unit,
        record_admission=_record_admission,
        record_unit=_record_unit,
        live_units=lambda: _live().displays,
        caller_retired=_caller_retired,
        widgets_config=lambda: _live()._widgets_config_snapshot,
        shadow_values=lambda: _live()._shadow_values_snapshot,
        thread_manager=lambda: _live()._thread_manager,
        process_supervisor=lambda: _live()._process_supervisor,
        display_power_on=lambda: _live()._display_power_on,
        paused=lambda: bool(_live()._pause_state.reasons - {PAUSE_SETTINGS_SESSION}),
        settings_session_paused=lambda: PAUSE_SETTINGS_SESSION in _live()._pause_state.reasons,
        set_construct_outcome=lambda *args: _live()._set_quick_visualizer_construct_outcome(*args),
        committed_layout_profile_resolver=lambda target: (
            _live()._resolve_quick_visualizer_layout_profile(target)
        ),
        edit_layout_profile_activator=_edit_layout_profile_activator,
        transition_failure=lambda _reason: _live()._request_custom_layout_runtime_reload(
            "visualizer_activation_failed"
        ),
        presentation_kwargs=lambda model, mode: _live()._visualizer_presentation_kwargs(model, mode),
        media_model_for=lambda unit: _live()._resolve_quick_visualizer_media_model(unit),
        bind_media=lambda model: _live()._bind_quick_visualizer_media(model),
        disconnect_media=lambda: _live()._disconnect_quick_visualizer_media_route(),
        publish_view_orbit_admission=lambda: _live()._publish_quick_view_orbit_admission(),
        release_view_state=_release_view_state,
        cycle_mode=_cycle_mode,
        cycle_preset=_cycle_preset,
        volume_step=_volume_step,
        refresh_context_menus=lambda: _live()._refresh_all_quick_context_menus(),
        refresh_transfer_glyphs=lambda: _live()._refresh_quick_visualizer_transfer_glyphs(),
    ))


# ---------------------------------------------------------------- Expanded Visualizer (plan 01 M2) helpers
# Module functions over the manager's one optional coordinator, so the routes that consult it read nothing that a
# manager without one (none created yet, or a partially built stand-in) lacks.


def _takeover_coordinator(manager: Any) -> Any | None:
    return getattr(manager, "_expanded_display_coordinator", None)


def _takeover_blocks_layout(manager: Any) -> bool:
    """An expanded (or changing) view: ordinary layout gestures, edit glyphs and transfers wait."""
    coordinator = _takeover_coordinator(manager)
    return coordinator is not None and coordinator.blocks_ordinary_layout


def _takeover_owner_retired(manager: Any) -> None:
    coordinator = _takeover_coordinator(manager)
    if coordinator is not None:
        coordinator.owner_retired()


def _fullscreen_edit_open(manager: Any) -> bool:
    """Fullscreen Edit (M3c) is open: the layout owner's session edits the expanded display's overlays only."""
    return getattr(getattr(manager, "_quick_custom_layout_owner", None), "is_fullscreen", False) is True


def _edit_open_on(manager: Any, unit: Any) -> bool:
    """Edit is open and its session edits ``unit``'s display (Edit edits the display it was entered on, plan 1B.1:
    in Fullscreen Edit only the expanded display, in an Edit beside it every other one, in a global Edit all)."""
    layout = getattr(manager, "_quick_custom_layout_owner", None)
    if layout is None or not layout.is_editing:
        return False
    edits_display = getattr(layout, "edits_display", None)
    return True if edits_display is None else bool(edits_display(unit))


def _edit_holds_visualizer(manager: Any) -> bool:
    """The open Edit session edits the Visualizer's ordinary card (never Fullscreen Edit, which edits the overlays,
    nor an Edit beside the expanded view, whose session leaves the view's display out)."""
    return (not _fullscreen_edit_open(manager)
            and _edit_open_on(manager, getattr(manager, "_quick_visualizer_unit", None)))


def _fullscreen_draft_pending(manager: Any) -> bool:
    """Fullscreen Edit holds an unsaved draft (Save or Cancel first)."""
    return getattr(getattr(manager, "_quick_custom_layout_owner", None), "fullscreen_draft_pending", False) is True


def _takeover_edit_exited(manager: Any, *, saved: bool) -> None:
    coordinator = _takeover_coordinator(manager)
    if coordinator is not None and not manager._quick_custom_layout_owner.is_active:
        coordinator.edit_exited(saved=saved)


def _publish_expand_glyph(unit: Any, available: bool, expanded: bool, *,
                          sides: tuple[bool, bool] = (False, False)) -> None:
    """``sides`` (plan 1B.12, relative form): whether a display lies to the left and to the right of ``unit``'s
    display (``core.display_neighbours``), so the card offers the diagonal glyphs beside its own display's glyph."""
    setter = getattr(unit.runtime.scene_controller, "set_visualizer_expand_glyph", None)
    if callable(setter):
        setter(available, expanded, sides=(bool(sides[0]), bool(sides[1])))


def _cover_ordinary_widgets(unit: Any, covered: bool, fade_s: float) -> None:
    """The expanded display's ordinary widgets fade out (and back in): a visual policy on its scene (plan 01 M3)."""
    setter = getattr(unit.runtime.scene_controller, "set_ordinary_widgets_covered", None)
    if callable(setter):
        setter(covered, fade_s=fade_s)


#: The open Settings session's PAUSED overlay fades in first (operator, 6 Dec: "The pause fade can be first"): the
#: start-up reveal's coordinator, one eased scalar with nothing else running, and the session builds and shows its
#: dialog once it is fully up (``fade_in_settings_paused``). An unpark without a renewal (an abandoned open) lifts it
#: the same way.
SETTINGS_PAUSED_FADE_MS = 600
#: The PAUSED glow's one gentle pulse (design decision 13): after the dim's fade in when pausing, before its fade out
#: when resuming (the resume's fade holds for it). The start-up reveal's coordinator and easing, sin-shaped.
PAUSED_GLOW_PULSE_MS = 1100        # operator, 12 Dec: 300 ms gentler and slower than the first 800
#: The longest a resume holds PAUSED for the Visualizer's renewed session (decision 13): its helper takes about 1 s, and
#: the pulse covers that; past this the rest of the display is worth more than the wait.
RESUME_LIFT_DEADLINE_MS = 3000
#: How long PAUSED stays on displays that just came back, by a wake or a lost one's return, before the pause that ends
#: with it lifts (decision 20; operator, 17 Dec: "a ~5 second buffer ... wakes take time to settle in windows").
WAKE_SETTLE_MS = 5000
#: PAUSED moves (burn-in; decision 16 of Docs/Future_Work/Pause_Controls_and_Hidden_Work.md; opt-in,
#: ``accessibility.pause.move_enabled``): every 10 minutes while the overlay is fully in and Float is off, one move
#: dips PAUSED's own opacity out and back in, changing its spot at the bottom (the dim stays). The spots (the centre,
#: then the four quadrant centres) are the scene's (``DisplayScene.qml``, ``pausedSpotOffset``).
PAUSED_MOVE_INTERVAL_MS = 600_000
PAUSED_MOVE_MS = 2400
PAUSED_SPOT_COUNT = 5
#: The Settings exit's reveal is the start-up's (operator, 6 Dec: "co-ordinated like our co-ordinator does our start ups,
#: nice and very gentle"): one shared scalar opens every renewed widget and the Visualizer behind the held PAUSED dim,
#: held after the unpark, then the start-up's easing over its length.
SETTINGS_EXIT_REVEAL_DELAY_MS = QUICK_STARTUP_REVEAL_DELAY_MS
SETTINGS_EXIT_REVEAL_DURATION_MS = QUICK_STARTUP_REVEAL_DURATION_MS
#: Only then do PAUSED and the dim lift (operator, 7 Dec: "the PAUSED+DIM should ideally last until the refade in is
#: complete behind it"), on the same coordinator. Lifting the dim brightens the whole screen (the one-phase reveal took
#: 2.5 s over it), so it is gentler than the open's fade in.
SETTINGS_EXIT_PAUSED_LIFT_MS = 1500
#: Before that, once the dialog is gone (operator, 6 Dec: "can't the old widgets ... fade out at settings close before
#: the new ones fade in? Fade out before the dim fades out? Gently."): the old widgets and the parked Visualizer fade out
#: behind the held PAUSED dim on the same coordinator, nothing else running, and only then does the renewal replace them
#: behind the closed gates. 800 ms (operator, 7 Dec: 200 ms gentler than the first 600).
SETTINGS_EXIT_FADE_OUT_MS = 800

#: The input an application-modal dialog keeps from every other window (``settings_session``: ``dialog.setModal(True)``).
# Presented frames after a Visualizer activation before the next click's settings are prepared: the preparation is
# pure Python on a worker, and started at the completion it held the GIL against the GUI thread's own apply work in
# every click of the 19 Dec hidden run. Counting swaps waits out slow frames by itself (~0.5 s at 90 Hz).
_NEXT_CLICK_SETTLE_FRAMES = 45

#: The stored inputs a prepared preset step is resolved from (``core.settings.visualizer_prepared_steps``): the Visualizer
#: section and the Custom cache, as the store names their changes (a structured root's changed child, or below it).
_PREPARED_STEP_INPUTS = ("widgets.spotify_visualizer", "visualizer_custom_presets")


def _touches_prepared_step_inputs(keys) -> bool:
    """Whether a store change named by ``keys`` replaced a prepared step's inputs (a reload, or a whole ``widgets`` root
    that was no mapping, replaced everything)."""
    from core.settings.session_changes import STORE_RELOADED

    for key in keys:
        if key in (STORE_RELOADED, "widgets"):
            return True
        for prefix in _PREPARED_STEP_INPUTS:
            if key == prefix or key.startswith(prefix + "."):
                return True
    return False


class _PreparedStepInputsWatch(QObject):
    """Settings proposal 2's first listener: every write that replaces a prepared step's inputs asks for the steps
    again, whatever wrote them (a Settings save, an orbit save, a route save that publishes no notice, a reset).

    ``observe`` is the store's change observer: it runs under the store's lock on the writing thread, so it only posts;
    ``posted`` is queued to the GUI thread, where the display manager prepares again once its window settles."""

    posted = Signal()

    def __init__(self, manager: Any) -> None:
        super().__init__()
        self._manager = weakref.ref(manager)
        self.posted.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def observe(self, keys, _previous) -> None:
        if _touches_prepared_step_inputs(keys):
            self.posted.emit()

    def _run(self) -> None:
        manager = self._manager()
        if manager is not None:
            manager.visualizer_settings_written()


class _PresentedFrameCountdown(QObject):
    """Calls ``fired`` once a window has presented ``count`` frames: one queued connection to its ``frameSwapped``
    while counting, dropped at zero or when disarmed or re-armed. An event count, never a timer or a poll; ``fired``
    is a weak method, so the countdown never keeps its owner alive (``DisplayManager._prepare_quick_visualizer_
    next_steps``). One class for every countdown: a class made per use is a Shiboken type the process keeps."""

    def __init__(self, fired: "weakref.WeakMethod") -> None:
        super().__init__()
        self._fired = fired
        self._window: Any = None
        self._left = 0

    @property
    def armed(self) -> bool:
        return self._window is not None

    def arm(self, window: Any, count: int) -> bool:
        """Start the count on ``window``; False (nothing armed) when it has no frames to count."""

        self.disarm()
        signal = getattr(window, "frameSwapped", None)
        if signal is None:
            return False
        try:
            signal.connect(self.swapped, Qt.ConnectionType.QueuedConnection)
        except (RuntimeError, TypeError):
            return False                                    # the window went first
        self._window = window
        self._left = max(1, int(count))
        return True

    def disarm(self) -> None:
        window, self._window = self._window, None
        if window is not None:
            try:
                window.frameSwapped.disconnect(self.swapped)
            except (RuntimeError, TypeError):
                pass                                        # the window went first

    def swapped(self) -> None:
        if self._window is None:
            return                                          # a frame queued before the disarm
        self._left -= 1
        if self._left > 0:
            return
        self.disarm()
        fired = self._fired()
        if fired is not None:
            fired()


_SETTINGS_HELD_INPUT = frozenset({
    QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride,
    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
    QEvent.Type.MouseMove, QEvent.Type.Wheel, QEvent.Type.ContextMenu, QEvent.Type.NativeGesture,
    QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd, QEvent.Type.TouchCancel,
    QEvent.Type.TabletPress, QEvent.Type.TabletMove, QEvent.Type.TabletRelease,
})


class _SettingsInputHold(QObject):
    """Holds every display window's input while an opening Settings session's PAUSED fade runs. The dialog is built
    once the fade is up, so until then nothing holds the displays as its application modality will: an Escape or a
    click (and, in the saver, any mouse move) would otherwise exit the runtime or act under the opening session.
    Installed only for the fade, on the windows alive at its start; removed before the manager forgets it."""

    def __init__(self, windows) -> None:
        super().__init__()
        self.held = 0
        self._windows = list(windows)
        for window in self._windows:
            window.installEventFilter(self)

    def eventFilter(self, _watched, event) -> bool:  # noqa: N802 (Qt override)
        if event.type() in _SETTINGS_HELD_INPUT:
            self.held += 1
            return True
        return False

    def release(self) -> None:
        import shiboken6

        windows, self._windows = self._windows, []
        for window in windows:
            if shiboken6.isValid(window):
                window.removeEventFilter(self)


def _prepare_upscalers(section: Any) -> None:
    """Each upscaler any mode's Render Method draws with starts on the core's devices (the Upscalers guide's P3, P4):
    at the first activation, or the first after an edit picks it, so a later switch to that mode finds it ready."""
    from core.settings.scene3d_quality_features import RENDER_METHOD_UPSCALERS, resolve_method_feature
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
    from rendering.quick.bootstrap import prepare_upscalers, report_upscalers

    report_upscalers()      # first: a start that failed since the last activation makes this one draw Native
    for method in {RENDER_METHOD_UPSCALERS[choice] for mode in VISUALIZER_MODE_IDS
                   if (choice := resolve_method_feature(section, mode, "render_method")) in RENDER_METHOD_UPSCALERS}:
        prepare_upscalers(method)


class DisplayManager(QObject):
    """
    Manage authoritative Quick display units across multiple monitors.
    
    Features:
    - Multi-monitor detection
    - Quick display-unit creation per selected monitor
    - Monitor hotplug handling
    - Same/different image modes
    - Coordinated exit
    
    Signals:
    - exit_requested: Emitted when any display requests exit
    - monitors_changed: Emitted when monitor configuration changes
    """
    
    exit_requested = Signal()
    monitors_changed = Signal(int)  # new monitor count
    pointer_moved = Signal()  # one pointer move on any display (AUTO-PAUSE's idle stamp)
    display_lost = Signal(str)  # a display SRPSS is shown on disconnected (its screen key; AUTO-PAUSE, decision 19)
    displays_kept = Signal()  # a settled monitor change that left every running display alone (no monitors_changed)
    # Not retired until retire_runtime; __init__ owns the instance value (a class default, like the owner's
    # display-power defaults, so a route reached on a manager built without __init__ reads it too).
    _retired = False
    displays_ready = Signal(int)  # startup generation ready for image replay
    wake_settled = Signal()  # the settle after a wake ran its length on this generation (AUTO-PAUSE, decision 20)
    # Startup generation in which every display's show failed (the last pending one included): nothing is on screen.
    no_display_shown = Signal(int)
    authoritative_first_frames_ready = Signal(int)  # runtime generation
    startup_reveal_completed = Signal(int)  # runtime generation
    transition_completed = Signal(int)  # screen index
    transition_batch_idle = Signal()  # whole dual-display batch really finalized
    previous_requested = Signal()  # Z key - go to previous image
    next_requested = Signal()  # X key - go to next image
    save_image_requested = Signal(int)  # context menu - save the image on this display
    ban_image_requested = Signal(int)  # current image on invoking display
    clear_image_bans_requested = Signal()  # explicit maintenance action
    cycle_transition_requested = Signal()  # C key - cycle transition mode
    settings_requested = Signal()  # context menu - open settings
    # The overlay Minimize glyph: the engine hides the displays to the tray. Parked, drawn by no product
    # (Docs/Future_Work/Minimize_Options.md).
    minimize_requested = Signal()
    # Console display power defaults (on); __init__ and set_display_power own the instance values.
    _display_power_on = True
    _display_power_generation = 0
    # The pause owner's composed state as this generation last applied it (``apply_pause_state``; engine.pause_owner):
    # new units and owners inherit it.
    _pause_state = PauseState()
    # An open Settings session's display windows out of the topmost band (set_settings_session_lowered, R-279).
    _settings_session_lowered = False
    # The store observer of a prepared step's inputs while a Visualizer is admitted (``_watch_prepared_step_inputs``).
    _prepared_step_inputs_watch: tuple[Any, Any] | None = None
    # The stored Visualizer section's shared slice the overlays were last published from (``_publish_expanded_overlays``;
    # settings proposal 2 step 3): every input they publish lives there.
    _published_overlay_inputs: Any = None
    # The displays whose ordinary widgets a Settings-exit renewal hid (weak references), revealed after the unpark.
    # The Settings exit's coordinated reveal (``_start_settings_exit_reveal``): pending from the renewal's gate close until
    # it starts after the unpark; callbacks run once it ends or is cancelled (the session's re-freeze).
    _settings_exit_reveal = None
    _settings_exit_reveal_pending = False
    _settings_exit_reveal_callbacks: tuple = ()
    _settings_exit_reveal_completes_startup = False
    _settings_exit_reveal_opens_gates = True
    # The PAUSED overlay: the value last projected on every display, and the open's (or a plain unpark's) fade.
    _settings_paused_opacity = 0.0
    _settings_paused_fade = None
    _paused_glow_pulse = None
    _wake_settle = None             # the settle after a wake (the coordinator holding its gate) while it runs
    _paused_move = None             # PAUSED's burn-in move (QuickStartupRevealCoordinator) while it runs
    _paused_move_deadline = None    # the next move's single-shot deadline (SingleShotHandle) while armed
    _paused_spot = 0                # PAUSED's spot: 0 the centre, 1-4 the quadrant centres
    _paused_indicator_opacity = 1.0  # PAUSED's own opacity: below 1 only inside a move's dip
    _paused_resumable = False       # what the live displays were last told about a click on PAUSED
    _overlay_controls_held = False  # what they were last told about the overlay glyphs (the Settings session's pause)
    _settings_paused_faded = None
    # The resume's wait for the Visualizer's renewed session: its serial (moved on when it ends or is dropped), its bound.
    _paused_lift_wait = 0
    _paused_lift_deadline = None
    _settings_input_hold = None     # _SettingsInputHold while a PAUSED fade or the exit's fade-out runs (no modal dialog)
    _settings_exit_fade_out = None  # the close's fade-out of the old layer (QuickStartupRevealCoordinator)
    _settings_exit_faded_out = None

    settings_target_requested = Signal(str)  # runtime widget -> semantic Settings target
    # The exact DisplayManager identity is a pointer-width Python integer.
    custom_layout_reload_requested = Signal(str, int, object)
    jedi_mode_requested = Signal(str, str)
    
    def __init__(
        self,
        display_mode: DisplayMode = DisplayMode.FILL,
        same_image_mode: bool = True,
        settings_manager=None,
        resource_manager: ResourceManager | None = None,
        thread_manager=None,
        runtime_generation: int | None = None,
        image_accounting_publisher=None,
        desktop_startup_crossfade_enabled: bool = False,
    ):
        """
        Initialize display manager.
        
        Args:
            display_mode: Display mode for all screens
            same_image_mode: True = same image on all screens, False = different images
            settings_manager: SettingsManager for widget configuration
        """
        super().__init__()

        self._runtime_generation = (
            int(runtime_generation) if runtime_generation is not None else None
        )
        # Application/session ownership lives above DisplayManager.  The engine
        # enables desktop staging only for the cold runtime generation; later
        # Settings/runtime replacements still use the flash-proof widget reveal
        # gate but must not replay the desktop -> wallpaper startup ceremony.
        self._desktop_startup_crossfade_enabled = bool(
            desktop_startup_crossfade_enabled
        )
        self._retired = False
        
        self.display_mode = display_mode
        self.same_image_mode = same_image_mode
        self.settings_manager = settings_manager
        self._resource_manager: ResourceManager | None = (
            resource_manager or ResourceManager.get_or_create_app_shared()
        )
        self._thread_manager = thread_manager
        self._process_supervisor = None
        self._image_accounting_publisher_ref = None
        if image_accounting_publisher is not None:
            try:
                self._image_accounting_publisher_ref = weakref.WeakMethod(
                    image_accounting_publisher
                )
            except TypeError:
                try:
                    self._image_accounting_publisher_ref = weakref.ref(
                        image_accounting_publisher
                    )
                except TypeError:
                    self._image_accounting_publisher_ref = None
        self._display_image_accounting_by_id: dict[int, Any] = {}
        self._display_image_accounting_snapshot = MappingProxyType(
            {
                "generation": self._runtime_generation,
                "total_tracked_bytes": 0,
                "resource_count": 0,
                "resources": (),
            }
        )
        self._runtime_signal_connections: list[tuple[str, Any]] = []
        self.displays: list[QuickDisplayUnit] = []
        self._quick_scene_factory: QuickSceneFactory | None = None
        self._quick_ctrl_coordinator = SharedCtrlCoordinator()
        self._quick_readiness_by_screen: dict[int, QuickSceneReadiness] = {}
        self._quick_visualizer_owner: Any | None = None
        # Expanded Visualizer (plan 01 M2): the takeover coordinator beside the host binding. Created only when a
        # capable mode or a saved intent needs it, so an incapable Visualizer constructs and imports nothing new.
        self._expanded_display_coordinator: Any | None = None
        # Console display power as last applied by the engine's process-scoped
        # core.display_power authority; new units and owners inherit it.
        self._display_power_on = True
        self._display_power_generation = 0
        # A live W/A/S/D view orbit not yet saved: (mode id, {setting: value}).
        self._quick_view_orbit_pending: tuple[str, dict[str, float]] | None = None
        # The worker job that prepares the next click's settings (``_prepare_quick_visualizer_next_steps``): one at a
        # time, and whether another was asked for while it ran.
        self._quick_visualizer_next_steps_running = False
        self._quick_visualizer_next_steps_again = False
        # The countdown of presented frames before that job starts (``_PresentedFrameCountdown``).
        self._quick_visualizer_settle_edge: _PresentedFrameCountdown | None = None
        self._quick_view_pose_owner = None
        # Press-scoped internal pan baseline: owner, mode, generation, pan x/y.
        self._quick_scene_view_gesture = None
        self._quick_visualizer_edit_orbit_sample: tuple[object, ...] | None = None
        self._quick_visualizer_unit: QuickDisplayUnit | None = None
        self._quick_visualizer_media_model: Any | None = None
        self._quick_visualizer_construct_result = "not_attempted"
        self._quick_visualizer_construct_reject_reason: str | None = None
        self._quick_visualizer_routing_trace_emitted = False
        self._quick_custom_layout_owner = QuickCustomLayoutOwner(
            settings_manager=settings_manager,
            participants_provider=lambda: tuple(self.displays),
            visualizer_provider=lambda: (
                self._quick_visualizer_owner,
                self._quick_visualizer_unit,
            ),
            reload_request=self._request_custom_layout_runtime_reload,
            visualizer_unit_transfer=self._transfer_quick_visualizer_unit,
            live_config_commit=self._commit_quick_custom_layout_config_snapshot,
            visualizer_presence_commit=self._commit_quick_visualizer_presence,
            # Fullscreen Edit (M3c): Settings waits while its draft is unsaved; the menus show it.
            fullscreen_draft_listener=lambda _pending: self._refresh_all_quick_context_menus(),
        )
        self._retiring_quick_units: dict[int, QuickDisplayUnit] = {}
        self._retire_manager_when_quick_complete = False
        self._widgets_config_snapshot: dict[str, Any] = {}
        self._shadow_values_snapshot: dict[str, Any] = {}
        self.current_images: Dict[int, str] = {}  # screen_index -> image_path
        self._deferred_reddit_urls: list[str] = []
        self._display_startup_generation = 0
        self._display_startup_ready_expected: Set[int] = set()
        self._display_startup_ready_seen: Set[int] = set()
        self._display_startup_ready_emitted_generation: int = -1
        self._authoritative_first_frame_screens: Set[int] = set()
        self._authoritative_first_frame_emitted = False
        # Screens whose retained base image is a one-session desktop snapshot.
        # This staging source makes the first authored wallpaper a real crossfade
        # without pretending the snapshot is queue/history/current-image truth.
        self._startup_desktop_seed_screens: Set[int] = set()
        self._startup_reveal_screens: Set[int] = set()
        # Screens whose Quick readiness failed this generation: they can never
        # present, so they are not awaited by the reveal/first-frame gates.
        self._startup_failed_screens: Set[int] = set()
        self._startup_reveal_started = False
        self._startup_reveal_emitted = False
        self._startup_reveal_deadline_armed = False
        self._quick_startup_reveal: QuickStartupRevealCoordinator | None = None
        # Screens the shared reveal drives, fixed when it starts (every awaited
        # display normally; only the ready ones after the stall deadline). A
        # display outside it keeps its widgets closed until its own first
        # wallpaper and Quick readiness, then gets its own one-shot reveal.
        self._startup_reveal_cohort: frozenset[int] | None = None
        self._late_startup_reveals: Dict[int, QuickStartupRevealCoordinator] = {}
        
        self._transition_work_pending = False
        self._quick_transition_batch_spec: ResolvedQuickTransitionSpec | None = None
        self._quick_transition_spec_resolved = False
        # The resolved batch's seed: each display's run re-draws its run seeds from it and that display's stable
        # identity (plan 1D.15), so seeded transitions differ per display under one shared type and Settings.
        self._quick_transition_batch_seed: int | None = None
        # The open batch's displays under the Expanded Visualizer (every display while paused), read once as it opens:
        # their run is a Crossfade (plan 01 E0, option C; step 13.3; crossfade_screens).
        self._quick_batch_crossfade_screens: frozenset[int] = frozenset()
        # Engine-made Random pick for the next resolved batch; kept until the
        # engine replaces it so Previous (no new pick) reuses the current one.
        self._random_transition_selection: RandomTransitionSelection | None = None
        # Plan 1D.12 C: the Visualizer modes whose 3D control hint has played. The engine hands each generation its
        # session's one set (set_control_hint_memory); this default serves a manager used alone.
        self._control_hint_shown_modes: set[str] = set()
        # Drawn when the next batch's transition is prepared while idle; the batch resolves
        # its randomised parameters from it, so it meets the same spec the displays warmed
        # and the geometry COMPUTE already built (unless Settings changed meanwhile).
        self._next_batch_seed: int | None = None
        self._quick_transition_paths: dict[int, str] = {}
        self._quick_batch_expected_screens: set[int] = set()
        self._quick_batch_published_screens: set[int] = set()
        # One owner across *all* displays: idle GL jobs never overlap and never
        # begin before the last selected display completes its transition.
        self._idle_warm_reporter = _IdleTransitionWarmReporter()
        self._idle_warm_shot = None
        self._idle_warm_reporter.finished.connect(
            self._on_idle_warm_step_finished, Qt.ConnectionType.QueuedConnection,
        )
        self._idle_warm_serial = 0
        self._idle_warm_ticket = -1
        self._idle_warm_seed: int | None = None
        self._idle_warm_generation = self._runtime_generation
        self._idle_warm_order: tuple[object, ...] = ()
        self._idle_warm_index = 0
        self._idle_warm_steps = 0
        self._idle_warm_transition_id = ""
        self._idle_warm_parameters: dict[str, object] = {}
        self._idle_warm_spec: ResolvedQuickTransitionSpec | None = None
        self._monitor_detection_app = None
        self._monitor_detection_connected = False
        self._monitor_reconcile_pending = False
        # A resume edge may arrive while another topology edge already owns the
        # coalesced one-shot. Preserve that semantic intent independently of the
        # first scheduling reason so same-signature native-window revalidation
        # cannot be lost to event ordering.
        self._monitor_resume_revalidation_pending = False
        self._monitor_detection_screens: list[QScreen] = []
        self._screen_signature: tuple[tuple[object, ...], ...] = ()
        # The screen list this generation was built on (``_screen_facts``), by the index its displays carry.
        self._generation_screens: tuple[tuple[str, int, int, float], ...] = ()
        # Its identities, once a monitor change left the running displays alone: their numbers are no longer the
        # live list's, so a route resolves against the list they came from.
        self._kept_screen_identities: tuple[str, ...] | None = None
        self._selection_suspended = False
        
        # Monitor hotplug detection
        self.screen_count = 0
        self._setup_monitor_detection()
        
        logger.info("DisplayManager initialized (mode=%s, same_image=%s)" % (display_mode, same_image_mode))

        self._publish_display_image_accounting()

    def _publish_display_image_accounting(self) -> None:
        """Publish one immutable, display-deduplicated GUI capture."""

        from rendering.quick.image_accounting import (
            aggregate_presentation_image_accounting,
        )

        self._display_image_accounting_snapshot = aggregate_presentation_image_accounting(
            self._display_image_accounting_by_id.values(),
            generation=self._runtime_generation,
        )
        publisher_ref = self._image_accounting_publisher_ref
        publisher = publisher_ref() if publisher_ref is not None else None
        if publisher is not None:
            publisher(self._display_image_accounting_snapshot)

    def _record_display_image_accounting(self, display: object, snapshot: Any) -> None:
        if self._retired:
            return
        self._display_image_accounting_by_id[id(display)] = snapshot
        self._publish_display_image_accounting()

    def get_image_accounting_snapshot(self):
        """Return the latest GUI-captured aggregate without touching widgets."""

        return self._display_image_accounting_snapshot

    def track_runtime_signal_connection(
        self,
        signal_name: str,
        callback: Any,
    ) -> None:
        """Record one engine-owned outgoing connection for exact retirement."""

        self._runtime_signal_connections.append((str(signal_name), callback))

    def disconnect_runtime_signal_connections(self) -> None:
        """Disconnect each tracked outgoing route exactly once."""

        connections, self._runtime_signal_connections = (
            self._runtime_signal_connections,
            [],
        )
        for signal_name, callback in reversed(connections):
            signal = getattr(self, signal_name, None)
            disconnect = getattr(signal, "disconnect", None)
            if not callable(disconnect):
                continue
            try:
                disconnect(callback)
            except (RuntimeError, TypeError):
                logger.debug(
                    "[DISPLAY_MANAGER] Runtime signal unavailable during retirement signal=%s",
                    signal_name,
                    exc_info=True,
                )
    
    def _setup_monitor_detection(self) -> None:
        """Setup event-driven monitor/topology detection.

        ``screenAdded``/``screenRemoved`` are not sufficient on Windows sleep/wake:
        Qt can keep the same ``QScreen`` wrapper while its geometry/DPI/virtual
        desktop facts change, or resume with the same final signature after the
        native fullscreen window was displaced.  Subscribe to Qt's existing
        topology/metric/application-state edges and coalesce all of them through
        the single monitor reconcile owner below.  There is no polling cadence.
        """

        app = QGuiApplication.instance()
        if app:
            app.screenAdded.connect(self._on_screen_added)
            app.screenRemoved.connect(self._on_screen_removed)
            primary_changed = getattr(app, "primaryScreenChanged", None)
            if primary_changed is not None:
                primary_changed.connect(self._on_primary_screen_changed)
            application_state_changed = getattr(app, "applicationStateChanged", None)
            if application_state_changed is not None:
                application_state_changed.connect(self._on_application_state_changed)
            self._monitor_detection_app = app
            self._monitor_detection_connected = True
            self._sync_monitor_screen_connections()

            # Store initial screen count/signature only after every live screen is
            # subscribed, so a wake edge cannot land in a construction gap.
            self._screen_signature = self._current_screen_signature()
            self.screen_count = len(self._screen_signature)
            logger.info("Monitor detection enabled (%d screens)" % self.screen_count)

    def _connect_monitor_screen(self, screen: QScreen) -> None:
        if any(bound is screen for bound in self._monitor_detection_screens):
            return
        for name in MONITOR_TOPOLOGY_SCREEN_SIGNAL_NAMES:
            try:
                signal = getattr(screen, name, None)
            except (RuntimeError, AttributeError):
                signal = None
            if signal is None:
                continue
            try:
                signal.connect(self._on_screen_metrics_changed)
            except (RuntimeError, TypeError, AttributeError):
                logger.debug(
                    "[DISPLAY_MANAGER] QScreen metric signal connect skipped signal=%s",
                    name,
                    exc_info=True,
                )
        self._monitor_detection_screens.append(screen)

    def _disconnect_monitor_screen(self, screen: QScreen) -> None:
        for name in MONITOR_TOPOLOGY_SCREEN_SIGNAL_NAMES:
            try:
                signal = getattr(screen, name, None)
            except (RuntimeError, AttributeError):
                signal = None
            if signal is None:
                continue
            try:
                signal.disconnect(self._on_screen_metrics_changed)
            except (RuntimeError, TypeError, AttributeError):
                pass
        self._monitor_detection_screens = [
            bound for bound in self._monitor_detection_screens if bound is not screen
        ]

    def _sync_monitor_screen_connections(self) -> None:
        if not self._monitor_detection_connected:
            return
        try:
            current = list(QGuiApplication.screens())
        except Exception:
            logger.debug(
                "[DISPLAY_MANAGER] Failed to synchronize QScreen metric signals",
                exc_info=True,
            )
            return
        current_ids = {id(screen) for screen in current}
        for screen in tuple(self._monitor_detection_screens):
            if id(screen) not in current_ids:
                self._disconnect_monitor_screen(screen)
        for screen in current:
            self._connect_monitor_screen(screen)

    def disconnect_monitor_detection(self) -> None:
        """Detach every manager-owned Qt topology edge before replacement."""

        app = self._monitor_detection_app
        if app is None or not self._monitor_detection_connected:
            self._monitor_reconcile_pending = False
            self._monitor_resume_revalidation_pending = False
            return
        try:
            app.screenAdded.disconnect(self._on_screen_added)
        except Exception:
            logger.debug("[DISPLAY_MANAGER] screenAdded disconnect skipped", exc_info=True)
        try:
            app.screenRemoved.disconnect(self._on_screen_removed)
        except Exception:
            logger.debug("[DISPLAY_MANAGER] screenRemoved disconnect skipped", exc_info=True)
        for signal_name, callback in (
            ("primaryScreenChanged", self._on_primary_screen_changed),
            ("applicationStateChanged", self._on_application_state_changed),
        ):
            signal = getattr(app, signal_name, None)
            if signal is None:
                continue
            try:
                signal.disconnect(callback)
            except Exception:
                logger.debug(
                    "[DISPLAY_MANAGER] %s disconnect skipped",
                    signal_name,
                    exc_info=True,
                )
        for screen in tuple(self._monitor_detection_screens):
            self._disconnect_monitor_screen(screen)
        self._monitor_reconcile_pending = False
        self._monitor_resume_revalidation_pending = False
        self._monitor_detection_connected = False
        self._monitor_detection_app = None

    @staticmethod
    def _call_screen_attr(obj: object, name: str, default: object = None) -> object:
        try:
            attr = getattr(obj, name)
        except Exception:
            return default
        try:
            return attr() if callable(attr) else attr
        except Exception:
            return default

    def _screen_signature_part(self, index: int, screen: QScreen) -> tuple[object, ...]:
        """Facts whose change requires a whole-generation rebuild.

        Work area (``availableGeometry``) is deliberately absent: a taskbar
        move or auto-hide edge changes no window, scene or routing fact, and
        each Quick window already re-applies its bound screen geometry on that
        edge. Rebuilding every healthy display for it was pure churn. The
        work-area signal stays subscribed as a wake/reconcile edge.
        """
        geometry = self._call_screen_attr(screen, "geometry")

        def _geom_part(rect: object) -> tuple[int, int, int, int]:
            if rect is None:
                return (0, 0, 0, 0)
            return (
                int(self._call_screen_attr(rect, "x", 0) or 0),
                int(self._call_screen_attr(rect, "y", 0) or 0),
                int(self._call_screen_attr(rect, "width", 0) or 0),
                int(self._call_screen_attr(rect, "height", 0) or 0),
            )

        dpr = self._call_screen_attr(screen, "devicePixelRatio", 1.0)
        try:
            dpr = round(float(dpr), 3)
        except Exception:
            dpr = 1.0
        try:
            primary = QGuiApplication.primaryScreen()
        except Exception:
            primary = None
        labels = screen_labels(screen)
        return (
            index,
            labels.name,
            labels.manufacturer,
            labels.model,
            labels.serial,
            bool(screen is primary),
            _geom_part(geometry),
            dpr,
        )

    def _screen_facts(self, screen: QScreen) -> tuple[str, int, int, float]:
        """What is a display's own: its identity, size and scale. Its place in the list, its position and which one is
        primary are not: a monitor SRPSS is not shown on moves them."""
        from rendering.custom_layout_contract import get_screen_signature, normalize_screen_signature

        geometry = screen.geometry()
        return (normalize_screen_signature(get_screen_signature(screen)), int(geometry.width()),
                int(geometry.height()), round(float(screen.devicePixelRatio()), 3))

    def _shown_displays_unchanged(self) -> bool:
        """Whether the displays the selection asks for now are exactly the ones running (``Docs/Contracts.md``, "Runtime
        replacement and monitor topology"). The caller has ruled out a lost screen binding."""
        units = self._live_quick_units()
        if not units or len(units) != len(self.displays):
            return False
        try:
            shown = {self._generation_screens[unit.screen_index] for unit in units}
            screens = [self._screen_facts(screen) for screen in QGuiApplication.screens()]
            wanted = [screens[index] for index in self._get_allowed_screen_indices(len(screens))]
        except Exception:
            logger.warning("[DISPLAY_MANAGER] Screen facts unreadable; the displays are rebuilt", exc_info=True)
            return False
        return len(wanted) == len(units) and set(wanted) == shown

    def _current_screen_signature(self) -> tuple[tuple[object, ...], ...]:
        try:
            screens = QGuiApplication.screens()
        except Exception:
            logger.debug("[DISPLAY_MANAGER] Failed to read screen signature", exc_info=True)
            return ()
        return tuple(self._screen_signature_part(index, screen) for index, screen in enumerate(screens))

    def _schedule_monitor_reconcile(self, reason: str) -> None:
        """Coalesce Qt screen churn into one settled topology reconcile.

        Windows display wake can emit screenAdded/screenRemoved while
        QGuiApplication.screens() still reports a stale count.  Rechecking a
        short moment later by full screen signature avoids both missed rebuilds
        and per-event rebuild storms.
        """

        if not self._monitor_detection_connected:
            return
        if reason == "applicationStateChanged":
            # Preserve resume semantics even when another edge (for example a
            # QScreen metric change) scheduled the coalesced pass first.
            self._monitor_resume_revalidation_pending = True
        if self._monitor_reconcile_pending:
            logger.debug("[DISPLAY_MANAGER] Monitor reconcile already pending reason=%s", reason)
            return
        self._monitor_reconcile_pending = True

        manager_ref = weakref.ref(self)

        def _run() -> None:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or not manager._monitor_detection_connected
            ):
                return
            manager._monitor_reconcile_pending = False
            resume_revalidation = manager._monitor_resume_revalidation_pending
            manager._monitor_resume_revalidation_pending = False
            manager._reconcile_monitor_topology(
                reason,
                resume_revalidation=resume_revalidation,
            )

        _run._srpss_runtime_generation = self._runtime_generation

        if self._thread_manager is None or not hasattr(self._thread_manager, "single_shot"):
            self._monitor_reconcile_pending = False
            self._monitor_resume_revalidation_pending = False
            logger.warning(
                "[DISPLAY_MANAGER][FALLBACK] Monitor topology reconcile skipped: "
                "ThreadManager single_shot unavailable"
            )
            return

        try:
            self._thread_manager.single_shot(MONITOR_RECONCILE_DELAY_MS, _run)
        except Exception:
            self._monitor_reconcile_pending = False
            self._monitor_resume_revalidation_pending = False
            logger.warning(
                "[DISPLAY_MANAGER][FALLBACK] Monitor topology reconcile scheduling failed; "
                "ThreadManager single_shot rejected the request",
                exc_info=True,
            )

    def _reconcile_monitor_topology(
        self,
        reason: str,
        *,
        resume_revalidation: bool = False,
    ) -> None:
        if not self._monitor_detection_connected:
            logger.debug("[DISPLAY_MANAGER] Ignoring monitor reconcile after manager disconnect reason=%s", reason)
            return

        self._sync_monitor_screen_connections()
        old_count = self.screen_count
        old_signature = self._screen_signature
        new_signature = self._current_screen_signature()
        new_count = len(new_signature)
        # Qt can replace a QScreen during wake with another object exposing the
        # same monitor facts. Binding loss permanently closes the old runtime;
        # identical signature facts do not make that generation usable again.
        binding_loss_screens = tuple(
            unit.screen_index
            for unit in self.displays
            if isinstance(unit, QuickDisplayUnit)
            and not unit.is_retired
            and getattr(unit.runtime, "binding_loss", None) is not None
        )
        if (new_count == old_count and new_signature == old_signature
                and not binding_loss_screens):
            if resume_revalidation:
                self._revalidate_quick_display_geometry_after_resume()
            logger.debug("[DISPLAY_MANAGER] Monitor reconcile no-op reason=%s count=%d", reason, new_count)
            return

        if not binding_loss_screens and self._shown_displays_unchanged():
            self.screen_count = new_count
            self._screen_signature = new_signature
            self._kept_screen_identities = tuple(facts[0] for facts in self._generation_screens)
            logger.info("[DISPLAY_MANAGER] Monitor change left the running displays alone reason=%s old_count=%d "
                        "new_count=%d shown=%s old_signature=%s new_signature=%s", reason, old_count, new_count,
                        [unit.screen_index for unit in self.displays], old_signature, new_signature)
            self._revalidate_quick_display_geometry_after_resume()      # the settled position, as after a resume
            self.displays_kept.emit()
            return

        if new_count < old_count:           # the topology-loss edge (the reconcile's own, beside screenRemoved)
            for key in sorted(self._live_screen_keys() - self._present_screen_keys()):
                self.display_lost.emit(key)
        self.screen_count = new_count
        self._screen_signature = new_signature
        logger.info(
            "[DISPLAY_MANAGER] Monitor topology reconciled reason=%s old_count=%d new_count=%d old_signature=%s new_signature=%s binding_loss_screens=%s",
            reason,
            old_count,
            new_count,
            old_signature,
            new_signature,
            binding_loss_screens,
        )
        self.monitors_changed.emit(new_count)

    def _revalidate_quick_display_geometry_after_resume(self) -> None:
        """Repair native Quick placement when resume keeps the same topology.

        A suspend/resume can restore the same final ``QScreen`` signature while
        leaving an existing borderless native window displaced across the virtual
        desktop.  Reapply each runtime's already-authoritative bound ``QScreen``
        geometry and then re-anchor retained content.  This is an event-edge
        repair only; it does not create a timer or a second topology authority.
        """

        for unit in tuple(self.displays):
            if not isinstance(unit, QuickDisplayUnit) or unit.is_retired:
                continue
            runtime = unit.runtime
            if getattr(runtime, "binding_loss", None) is not None:
                continue
            window = runtime.window
            revalidate = getattr(window, "revalidate_bound_screen_geometry", None)
            if not callable(revalidate):
                continue
            try:
                revalidate()
                if getattr(runtime, "binding_loss", None) is not None:
                    continue
                unit.reanchor_for_current_bounds()
            except Exception:
                logger.warning(
                    "[DISPLAY_MANAGER] Resume display revalidation failed screen=%s",
                    unit.screen_index,
                    exc_info=True,
                )

    def _on_screen_metrics_changed(self, *_args: object) -> None:
        """Treat live QScreen metric changes as topology evidence, not local-only geometry."""

        self._schedule_monitor_reconcile("screenMetricsChanged")

    def _on_primary_screen_changed(self, _screen: QScreen | None) -> None:
        self._sync_monitor_screen_connections()
        self._schedule_monitor_reconcile("primaryScreenChanged")

    def _on_application_state_changed(self, state: object) -> None:
        # Only the transition back to an active application is a resume/recovery
        # edge. Inactive/suspended transitions must not schedule redundant work.
        if state != Qt.ApplicationState.ApplicationActive:
            return
        # Resume/activation is an event edge, not a cadence. If the signature
        # changed the normal rebuild path runs; if it did not, the settled pass
        # reapplies the authoritative bound-screen geometry once.
        self._schedule_monitor_reconcile("applicationStateChanged")

    def _get_allowed_screen_indices(self, screen_count: int) -> set[int]:
        """Resolve physical saver selection before admitting any Quick resources.

        ``--only-display <index>`` (RUN only, ``core.diagnostics.experiment_flags``) replaces the profile's selection
        with that one screen for the run; an index no current screen has admits nothing (never another display).
        """
        from core.diagnostics.experiment_flags import only_display_index

        forced = only_display_index()
        if forced is not None:
            allowed = {forced} if 0 <= forced < screen_count else set()
            logger.info("[DISPLAY] --only-display %d allowed screen indices=%s (screens=%d)",
                        forced, sorted(allowed), screen_count)
            return allowed
        from core.settings.display_selection import resolve_monitor_numbers, enabled_monitor_numbers
        if self.settings_manager is None:
            numbers = enabled_monitor_numbers(require_canonical_default("display.show_on_monitors"), screen_count)
        else:
            numbers = resolve_monitor_numbers(self.settings_manager)
        allowed = {number - 1 for number in numbers if number <= screen_count}
        logger.info("[DISPLAY] Physical selection allowed screen indices=%s", sorted(allowed))
        return allowed

    def _on_screen_added(self, screen: QScreen) -> None:
        """Handle screen added event."""
        size = screen.geometry().size()
        logger.info("Screen added: %s (%dx%d)", screen_labels(screen).name, size.width(), size.height())
        self._connect_monitor_screen(screen)
        self._schedule_monitor_reconcile("screenAdded")
    
    def _on_screen_removed(self, screen: QScreen) -> None:
        """Handle screen removed event."""
        logger.info("Screen removed: %s", screen_labels(screen).name)
        from rendering.custom_layout_contract import get_screen_signature, screen_presence_key

        key = screen_presence_key(get_screen_signature(screen))
        if key in self._live_screen_keys():     # only a display SRPSS is shown on counts (decision 19)
            self.display_lost.emit(key)
        self._disconnect_monitor_screen(screen)
        self._schedule_monitor_reconcile("screenRemoved")

    def _live_screen_keys(self) -> set[str]:
        """The presence keys (``screen_presence_key``: the CUSTOM layout's screen key less geometry) of the displays
        SRPSS is shown on."""
        from rendering.custom_layout_contract import screen_presence_key

        keys = set()
        for unit in self._live_quick_units():
            try:
                keys.add(screen_presence_key(str(unit.runtime.display_identity.screen_key)))
            except Exception:
                logger.debug("[DISPLAY_MANAGER] No screen key screen=%s", unit.screen_index, exc_info=True)
        return keys

    def _present_screen_keys(self) -> set[str]:
        from rendering.custom_layout_contract import get_screen_signature, screen_presence_key

        try:
            return {screen_presence_key(get_screen_signature(screen)) for screen in QGuiApplication.screens()}
        except Exception:
            logger.debug("[DISPLAY_MANAGER] Failed to read the screen keys", exc_info=True)
            return set()

    def _quick_window_policy(self) -> QuickWindowPolicy:
        """Resolve the production top-level role without importing QWidget policy."""

        from core.dashboard import is_dashboard_build

        if not is_dashboard_build():
            return QuickWindowPolicy()
        from core.diagnostics.experiment_flags import dashboard_window_splash_admitted

        use_splash = dashboard_window_splash_admitted()
        if self.settings_manager is not None:
            always_on_top = self.settings_manager.get_bool("dashboard.always_on_top")
        else:
            from core.settings.default_contract import DASHBOARD_PROFILE, require_canonical_default

            always_on_top = bool(
                require_canonical_default("dashboard.always_on_top", DASHBOARD_PROFILE)
            )
        return QuickWindowPolicy(
            role=(
                QuickWindowRole.DASHBOARD_SPLASH
                if use_splash
                else QuickWindowRole.DASHBOARD_TOOL
            ),
            always_on_top=always_on_top,
        )

    def _interaction_mode_enabled(self) -> bool:
        from core.dashboard import effective_interaction_mode

        manager = self.settings_manager
        return effective_interaction_mode(manager is not None and manager.get_bool("input.interaction_mode"))

    def _set_quick_interaction_mode_enabled(self, enabled: bool) -> None:
        """Push one Settings/context-menu interaction change to live Quick inputs."""

        normalized = bool(enabled)
        for display in tuple(self.displays):
            if not isinstance(display, QuickDisplayUnit) or display.is_retired:
                continue
            try:
                display.runtime.input_controller.set_interaction_mode_enabled(
                    normalized
                )
            except RuntimeError:
                # A replacement generation can retire between snapshot and push.
                continue

    def _quick_view_orbit_admitted(self) -> bool:
        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return False
        from widgets.spotify_visualizer.view_orbit import view_orbit_settings

        return bool(view_orbit_settings(owner.controller.mode_id))

    def _publish_quick_view_orbit_admission(self) -> None:
        """Tell every live Quick input whether W/A/S/D orbit the shown Visualizer."""

        admitted = self._quick_view_orbit_admitted()
        owner = self._quick_visualizer_owner
        flight = getattr(owner.controller.presentation_state, '_view_framed_flight_motion', None) \
            if owner is not None else None
        if flight is not None and flight.mode_id != str(owner.controller.mode_id):
            # A flight abandoned by a mode switch must never resume in a new mode.
            setattr(owner.controller.presentation_state, '_view_framed_flight_motion', None)
        if admitted and owner is not None:
            # A completed startup or mode/preset swap starts Auto Rotate at once (when the mode has it on).
            from widgets.spotify_visualizer.view_orbit import arm_view_auto_rotate
            arm_view_auto_rotate(owner.controller.presentation_state, str(owner.controller.mode_id), authored_now(),
                                 immediate=True)
        for display in tuple(self.displays):
            if not isinstance(display, QuickDisplayUnit) or display.is_retired:
                continue
            try:
                self._configure_quick_visualizer_input_admission(display, admitted=admitted)
            except RuntimeError:
                # A replacement generation can retire between snapshot and push.
                continue

    def _configure_quick_visualizer_input_admission(
        self, unit: QuickDisplayUnit, *, admitted: bool | None = None,
    ) -> None:
        """One mode-capability projection for initial/replacement binds and mode edges."""
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

        admitted = self._quick_view_orbit_admitted() if admitted is None else admitted
        owner = self._quick_visualizer_owner
        mode = str(owner.controller.mode_id) if owner is not None and not owner.is_retired else ""
        framed = bool(admitted and mode and get_visualizer_mode_descriptor(mode).scene_transform_settings)
        runtime = unit.runtime
        runtime.input_controller.set_view_orbit_enabled(admitted)
        from core.settings.framed_camera import spec_for_mode
        from core.settings.visualizer_mode_registry import visualizer_camera_reset_offered
        physical = bool(admitted and mode and spec_for_mode(mode) is not None)
        runtime.input_controller.set_framed_flight_enabled(physical)
        runtime.scene_controller.set_visualizer_camera_reset_available(
            bool(admitted and mode and visualizer_camera_reset_offered(mode)))
        # This is *mode* availability, not 3D orbit admission: Studio and content rotation
        # also belong to Spectrum, Bubble and Oscilloscope (the orbit bit is false there).
        from ui.studio.registry import has_studio
        active = bool(owner is not None and owner.is_started and not owner.is_retired and mode)
        runtime.scene_controller.set_visualizer_studio_rotate_glyphs(
            bool(active and has_studio(mode)),
            bool(active and owner.controller.presentation_policy.content_rotation_capable),
        )
        runtime.scene_controller.set_visualizer_control_hints_available(framed)
        runtime.scene_controller.set_visualizer_control_hint_memory(
            mode if framed else "", self._control_hint_shown_modes)
        runtime.input_controller.set_scene_transform_enabled(framed, mode_id=mode)

    def _set_quick_view_orbit_rates(self, turn_steps: float, tilt_steps: float) -> None:
        """Held orbit keys changed: the shown 3D view turns at the new rates on the logical clock."""

        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return
        from widgets.spotify_visualizer.view_orbit import set_view_orbit_rates

        mode_id = str(owner.controller.mode_id)
        values = set_view_orbit_rates(
            owner.controller.presentation_state, mode_id, turn_steps, tilt_steps, authored_now()
        )
        if values:
            self._quick_view_orbit_pending = (mode_id, values)
            self._quick_view_pose_owner = owner
            self._refresh_quick_visualizer_edit_content_envelope()

    def _set_quick_framed_flight_rates(self, yaw: float, pitch: float,
                                       strafe: float, travel: float) -> None:
        """Framed physical camera flight and yaw/pitch on the existing capture clock."""
        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return
        from core.settings.framed_camera import spec_for_mode
        mode_id = str(owner.controller.mode_id)
        if spec_for_mode(mode_id) is None:
            return
        from widgets.spotify_visualizer.view_orbit import set_framed_flight_rates
        values = set_framed_flight_rates(owner.controller.presentation_state,
                                        mode_id, yaw, pitch, strafe, travel, authored_now())
        if values:
            self._quick_view_orbit_pending = (mode_id, values)
            self._quick_view_pose_owner = owner
            self._refresh_quick_visualizer_edit_content_envelope()

    def _orbit_quick_visualizer_view(self, turn_steps: float, tilt_steps: float) -> None:
        """Step the shown 3D Visualizer's view live (a drag); nothing is saved until orbiting stops."""

        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return
        from widgets.spotify_visualizer.view_orbit import orbit_visualizer_view

        mode_id = str(owner.controller.mode_id)
        now = authored_now()
        values = orbit_visualizer_view(
            owner.controller.presentation_state, mode_id, turn_steps, tilt_steps, now
        )
        if values:
            self._quick_view_orbit_pending = (mode_id, values)
            self._quick_view_pose_owner = owner
            self._refresh_quick_visualizer_edit_content_envelope()

    def _orbit_quick_visualizer_view_from_edit_drag(
        self, delta_x: float, delta_y: float
    ) -> None:
        """Route Edit's Alt-left pixels through the established orbit gesture scale."""

        from rendering.runtime_input import RuntimeInputOwner

        turn_steps, tilt_steps = RuntimeInputOwner.view_orbit_drag_steps(delta_x, delta_y)
        self._orbit_quick_visualizer_view(turn_steps, tilt_steps)

    def _refresh_quick_visualizer_edit_content_envelope(
        self, logical: Any = None, presentation: Any = None,
    ) -> None:
        """Publish one renderer-derived 3D framing record at an authored Edit edge.

        Geometry, selection, mode/preset and orbit edges call it. The existing
        GUI wake delivers frozen input during selected held orbit, or once for
        a pending first visible source. Ordinary audio has no framing observer.
        """

        owner = self._quick_visualizer_owner
        unit = self._quick_visualizer_unit
        if (
            owner is None
            or owner.is_retired
            or unit is None
            or unit.is_retired
        ):
            return
        scene = unit.runtime.scene_controller
        publish = getattr(scene, "set_visualizer_edit_content_envelope", None)
        if not callable(publish):
            return
        from core.settings.visualizer_mode_registry import get_visualizer_geometry_kind

        custom_owner = self._quick_custom_layout_owner
        # Fullscreen Edit frames the overlays, never the Visualizer, and an Edit beside the expanded view leaves the
        # Visualizer's display out: no 3D framing record for either.
        holds_visualizer = _edit_holds_visualizer(self)
        session = custom_owner.session if holds_visualizer else None
        selected = None if session is None else session.selected_item()
        from_publication = logical is not None
        # A non-present audio packet is never a new visible scene. Keep the
        # one-shot first-visible-source wake armed, but don't re-project cage
        # geometry on audio-only updates during an activation gap.
        if from_publication and not bool(getattr(logical, "present_frame", False)):
            return
        motion = getattr(owner.controller.presentation_state, "_view_orbit_motion", None)
        selected_visualizer = bool(
            selected is not None
            and selected.current_enabled
            and not selected.removed
            and selected.source_key.widget_id == "spotify_visualizer"
            and selected.geometry_kind == "freeform_3d"
        )
        track_orbit = bool(
            selected_visualizer
            and motion is not None
            and motion.mode_id == owner.controller.mode_id
            and (motion.turn_rate != 0.0 or motion.tilt_rate != 0.0)
        )
        if (
            not holds_visualizer
            or get_visualizer_geometry_kind(owner.controller.mode_id) != "freeform_3d"
        ):
            owner.set_edit_orbit_publication_callback(None)
            self._quick_visualizer_edit_orbit_sample = None
            publish(None)
            return
        if presentation is None:
            try:
                presentation = scene.visualizer_item.presentation
            except RuntimeError:
                return
        if presentation is None:
            owner.set_edit_orbit_publication_callback(None)
            return
        if from_publication and owner.controller.mode_id == "extruded_spectrum":
            from rendering.quick.visualizer.render_contract import snapshot_is_render_admissible

            accepted_snapshot = owner.controller.render_bridge.peek()
            if (accepted_snapshot is None or accepted_snapshot.logical is not logical
                    or not snapshot_is_render_admissible(accepted_snapshot)):
                logical = None
                from_publication = False
        if logical is None and owner.controller.mode_id == "extruded_spectrum":
            # Edit edges inspect the existing immutable render input. The node
            # keeps the consumed snapshot; the bridge may hold a newer accepted
            # publication before its first render. Neither is copied/cached here.
            item = scene.visualizer_item
            identity = owner.controller.render_identity
            snapshot = item.retained_snapshot(identity)
            if snapshot is None:
                snapshot = owner.controller.render_bridge.peek()
            if snapshot is not None and identity is not None:
                candidate = snapshot.logical
                from rendering.quick.visualizer.render_contract import snapshot_is_render_admissible

                if ((candidate.runtime_generation, candidate.engine_generation,
                     candidate.activation_id, candidate.mode_id) ==
                    (identity.runtime_generation, identity.engine_generation,
                     identity.activation_id, identity.mode_id)
                    and snapshot_is_render_admissible(snapshot)):
                    logical = candidate
        pending_first_frame = bool(
            selected_visualizer and owner.controller.mode_id == "extruded_spectrum"
            and (logical is None or presentation.content_fade <= 0.0)
        )
        # The same GUI wake admits one first visible source after Enter/preset
        # switch, then disarms even when that valid scene is legitimately empty.
        # Ordinary audio therefore has no ongoing framing observer.
        owner.set_edit_orbit_publication_callback(
            self._refresh_quick_visualizer_edit_content_envelope if track_orbit or pending_first_frame else None
        )
        from rendering.quick.visualizer.edit_content_envelope import (
            edit_content_envelope_parameters,
            resolve_edit_content_envelope,
            resolve_owner_edit_content_envelope,
        )
        accepted_parameters = None
        if from_publication:
            accepted_parameters = edit_content_envelope_parameters(
                logical.mode_id, logical.mode_state.parameters, bar_count=logical.common.bar_count,
            )
        if accepted_parameters is not None and logical.mode_id in ('sphere','shockwave_grid'):
            # A pointer drag changes the saved presentation view directly with
            # no held-key rate.  Use that same live camera for every accepted
            # Edit refresh, including after a new audio packet lands.
            from widgets.spotify_visualizer.view_orbit import view_pose_values
            accepted_parameters.update(view_pose_values(
                owner.controller.presentation_state, logical.mode_id, authored_now()))
        if track_orbit and accepted_parameters is not None:
            shadow_style = None
            alpha_style = None
            if logical.mode_id == "extruded_spectrum":
                alpha_style = (logical.common.style["fill_color"][3], logical.common.style["border_color"][3])
                if (accepted_parameters["extruded_spectrum_shadow_enabled"]
                        and float(accepted_parameters["extruded_spectrum_shadow_strength"]) > 0.0):
                    shadow_style = (presentation.shell_style["shadow_offset"], presentation.shell_style["shadow_color"])
            sample = (logical.mode_id, tuple(accepted_parameters.items()), presentation.outer_rect,
                      presentation.content_rect, presentation.logical_viewport_extent,
                      presentation.uniform_visual_scale, shadow_style, alpha_style)
            if sample == getattr(self, "_quick_visualizer_edit_orbit_sample", None):
                return
            self._quick_visualizer_edit_orbit_sample = sample
        else:
            self._quick_visualizer_edit_orbit_sample = None
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

        descriptor = get_visualizer_mode_descriptor(owner.controller.mode_id)
        def publish_footprint(record):
            # Semantic orbit admission survives an empty scene; it is never a
            # manufactured rectangle or an allocation-reach fallback.
            publish({**({"admitted": False} if record is None else record),
                     "mode": descriptor.mode_id, "orbit_admitted": bool(descriptor.view_orbit_settings)})

        if logical is not None and accepted_parameters is not None:
            publish_footprint(resolve_edit_content_envelope(
                logical.mode_id, presentation,
                accepted_parameters,
                logical=logical,
            ))
        else:
            publish_footprint(resolve_owner_edit_content_envelope(owner, presentation, logical=logical))

    def _reset_quick_visualizer_camera(self) -> None:
        """Reset the current mode's real camera home, independent of edit/card geometry.

        R and the card glyph share this single generation-scoped route. A reset
        also cancels held orbit/inertia, pending scene pan/zoom and auto-rotation.
        Preset starting_view is read but NEVER mutated; Custom's home is the camera last saved for it.
        """
        owner = self._quick_visualizer_owner
        settings = self.settings_manager
        if owner is None or owner.is_retired or settings is None:
            return
        mode = str(owner.controller.mode_id)
        from core.settings.visualizer_mode_registry import visualizer_camera_reset_offered
        if not visualizer_camera_reset_offered(mode):
            return
        from core.settings.framed_camera import custom_slot_camera, home_view
        from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys
        from core.settings.visualizer_presets import get_custom_preset_index
        from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
        pres = owner.controller.presentation_state
        # One key, not the whole section: a section read copied it (9 ms of the reset's own 17 ms, 29 Nov).
        from core.settings.visualizer_mode_registry import get_preset_key
        from core.settings.visualizer_drawable import drawable_preset_index
        preset_index = drawable_preset_index(
            mode, int(settings.get(f"widgets.spotify_visualizer.{get_preset_key(mode)}", 0)))
        # The one home record (framed_camera.home_view): the pose AND the lens/eye offset the preset's save wrote.
        custom = custom_slot_camera(mode, settings.get) if preset_index == get_custom_preset_index(mode) else None
        camera = home_view(mode, preset_index, custom=custom)
        pose_keys = frozenset(get_visualizer_view_pose_keys(mode))
        home = {key: value for key, value in camera.items() if key in pose_keys}
        lens = {key: value for key, value in camera.items() if key not in pose_keys}
        for display in tuple(self.displays):
            if isinstance(display, QuickDisplayUnit) and not display.is_retired:
                display.runtime.input_controller.cancel_view_orbit_for_camera_reset()
        for field in ("_view_orbit_motion", "_view_orbit_drag_velocity", "_view_orbit_inertia",
                      "_view_orbit_auto_rotate", "_view_framed_flight_motion"):
            setattr(pres, field, None)
        self._quick_scene_view_gesture = None
        self._quick_view_orbit_pending = None
        self._quick_view_pose_owner = None
        apply_presentation_vis_mode_kwargs(pres, {**home, **lens})
        logger.info("[VIS_ORBIT] Camera reset to preset home mode=%s index=%s view=%s lens=%s", mode, preset_index, home, lens)

        # The view and nothing else: the context menu reads no camera value and builds its rows when it opens
        # (Settings_Bucket_Persistence_Contract, scoped camera saves).
        self._write_quick_visualizer_view(mode, {**home, **lens})
        self._refresh_quick_visualizer_edit_content_envelope()

    def _toggle_quick_visualizer_auto_rotate(self) -> None:
        """O: the current mode's 3D view starts turning now at its Auto Rotate Speed, or stops where it has turned,
        that view then saved as a finished orbit's is (never re-armed: a stop stays stopped until the next camera
        gesture or swap). Not a setting: Auto Rotate and its After delay are untouched."""
        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return
        from widgets.spotify_visualizer.view_orbit import toggle_view_auto_rotate, view_pose_values

        mode_id = str(owner.controller.mode_id)
        pres = owner.controller.presentation_state
        now = authored_now()
        turning = toggle_view_auto_rotate(pres, mode_id, now)
        logger.info("[VIS_ORBIT] Auto rotate %s mode=%s", {True: "started", False: "stopped"}.get(turning, "unavailable"),
                    mode_id)
        if turning is False:
            self._quick_view_orbit_pending = (mode_id, view_pose_values(pres, mode_id, now))
            self._quick_view_pose_owner = owner
            self._persist_quick_visualizer_view(settle_motion=False)

    def _persist_quick_visualizer_view(self, *, settle_motion: bool = True) -> None:
        """Settle and save a finished orbit once (no key held and no drag on any more)."""

        owner = self._quick_visualizer_owner
        if owner is not None and settle_motion:
            from widgets.spotify_visualizer.view_orbit import stop_view_orbit_motion, settle_framed_flight

            now = authored_now()
            pres = owner.controller.presentation_state
            settle_framed_flight(pres, now)
            settled = stop_view_orbit_motion(pres, now)
            if settled is not None:
                self._quick_view_orbit_pending = settled
            from widgets.spotify_visualizer.view_orbit import arm_view_auto_rotate, release_view_orbit_inertia
            mode_id = str(owner.controller.mode_id)
            endpoint = release_view_orbit_inertia(pres, mode_id, now)
            if endpoint is not None:
                self._quick_view_orbit_pending = (mode_id, endpoint)
            # Orbiting stopped: the swivel resumes after the mode's Auto Rotate After without camera input.
            arm_view_auto_rotate(pres, mode_id, now, immediate=False)
        pending = self._quick_view_orbit_pending
        self._quick_view_orbit_pending = None
        pose_owner = getattr(self, '_quick_view_pose_owner', None)
        self._quick_view_pose_owner = None
        self._refresh_quick_visualizer_edit_content_envelope()
        settings = self.settings_manager
        if pending is None or settings is None:
            return
        mode_id, values = pending
        if (owner is None or owner.is_retired or str(owner.controller.mode_id) != mode_id
                or pose_owner is not None and pose_owner is not owner):
            return  # stale mode/generation gesture never writes another view
        from widgets.spotify_visualizer.view_orbit import view_pose_values
        current_pose = view_pose_values(owner.controller.presentation_state, mode_id, authored_now())
        saved_view = dict({**current_pose, **values} if settle_motion else current_pose)
        from core.settings.framed_camera import spec_for_mode
        spec = spec_for_mode(mode_id)
        if spec is not None:
            # A gesture moves the pose and the eye offset (never the lens). They belong to the live view, never a
            # curated preset: only a preset save moves the home (framed_camera.home_view) that Reset returns to.
            position_key = spec.key('camera_position')
            saved_view[position_key] = list(getattr(owner.controller.presentation_state, '_' + position_key))
        if self._write_quick_visualizer_view(mode_id, saved_view) is not None:   # no menu refresh: as the reset
            logger.info("[VIS_ORBIT] Saved mode=%s view=%s", mode_id, saved_view)

    def _write_quick_visualizer_view(self, mode_id: str, values: Mapping[str, Any]) -> dict | None:
        """Store a camera view (orbit save, camera reset) on the GUI, in proportion to its change.

        ``SettingsManager.write_visualizer_view`` patches only the view's keys into the stored section (no section or
        Custom-cache read, copy or normalisation) and announces each changed key alone, so no whole-section listener
        re-runs for a view the live presentation already shows. Measured on a copy of a real profile (29 Nov), it
        replaces a 57-60 ms COMPUTE prepare that held the GIL and an 11 ms GUI commit (30-38 ms under load). The
        write is in the store at once, so retirement and the Settings flush have nothing pending to drain. The
        manager's own section copy (``_widgets_config_snapshot``) takes the stored values. None when nothing was
        stored.
        """
        settings = self.settings_manager
        if settings is None:
            return None
        try:
            stored = settings.write_visualizer_view(mode_id, values)
        except Exception:
            logger.exception("[VIS_ORBIT] View write failed")
            return None
        if not stored:
            return None
        snapshot = self._widgets_config_snapshot.get("spotify_visualizer")
        if isinstance(snapshot, Mapping):
            self._widgets_config_snapshot["spotify_visualizer"] = {**snapshot, **stored}
        return stored

    def _quick_custom_layout_active(self) -> bool:
        # Edit's own keys (undo, lock, Save/Cancel) belong to Edit, never to a direct gesture.
        return bool(self._quick_custom_layout_owner.is_editing)

    def _begin_quick_visualizer_gesture(self) -> bool:
        """Open (or continue) a direct Visualizer gesture: never inside Edit, with authored
        placement quiesced for its duration exactly as Edit does."""
        owner = self._quick_custom_layout_owner
        if owner.is_direct:
            return True
        if owner.is_active or _takeover_blocks_layout(self) or self._layout_edit_refused():
            # Paused or dark: the Visualizer's session is ended (6B-1), so a gesture's Save would refuse until the
            # pause's end; the pause closes any open one (``_close_edit_for_pause``).
            return False
        self._set_quick_authored_layout_enabled(False, restore_base=False)
        try:
            began = owner.begin_direct_visualizer_gesture()
        except Exception:
            if self._authored_layout_allowed_by_settings():
                self._set_quick_authored_layout_enabled(True, restore_base=False)
            raise
        if not began and self._authored_layout_allowed_by_settings():
            self._set_quick_authored_layout_enabled(True, restore_base=False)
        return began

    def _quick_scene_view_context(self):
        """Descriptor-admitted internal transform using the current immutable interior."""
        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return None
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
        descriptor = get_visualizer_mode_descriptor(owner.controller.mode_id)
        if not descriptor.scene_transform_settings:
            return None
        item = owner.presentation_runtime.scene_controller.visualizer_item
        presentation = item.presentation if item is not None else None
        return owner, descriptor, presentation

    def _capture_quick_scene_view_gesture(self, owner, descriptor) -> None:
        _scale, pan_x, pan_y = descriptor.scene_transform_settings
        state = owner.controller.presentation_state
        self._quick_scene_view_gesture = (
            owner, descriptor.mode_id, getattr(self, '_runtime_generation', None),
            float(getattr(state, f'_{pan_x}')), float(getattr(state, f'_{pan_y}')),
        )

    def _quick_scene_view_gesture_current(self, owner, descriptor) -> bool:
        sample = getattr(self, '_quick_scene_view_gesture', None)
        return bool(sample is not None and sample[0] is owner and sample[1] == descriptor.mode_id
                    and sample[2] == getattr(self, '_runtime_generation', None))

    def _publish_quick_scene_view(self, owner, descriptor, values) -> None:
        from widgets.spotify_visualizer.view_orbit import transform_visualizer_scene
        pose = transform_visualizer_scene(owner.controller.presentation_state, descriptor.mode_id, values)
        if pose:
            self._quick_view_orbit_pending = (descriptor.mode_id, pose)
            self._quick_view_pose_owner = owner
            self._refresh_quick_visualizer_edit_content_envelope()

    def _start_quick_visualizer_move(self) -> None:
        """Rebase each native press; framed scenes never enter direct CUSTOM."""
        self._quick_scene_view_gesture = None
        context = self._quick_scene_view_context()
        if context is not None:
            owner, descriptor, _presentation = context
            self._capture_quick_scene_view_gesture(owner, descriptor)
            return
        if self._begin_quick_visualizer_gesture():
            self._quick_custom_layout_owner.rebase_direct_visualizer_drag()

    def _move_quick_visualizer(self, offset: QPoint, cursor: QPoint) -> None:
        context = self._quick_scene_view_context()
        if context is not None:
            self._pan_quick_scene_from_press(context, offset)   # Alt+right: the same pan rule as held-right
            return
        if getattr(self, '_quick_scene_view_gesture', None) is not None:
            return  # a mode replacement cannot turn an old pan into outer movement
        if self._begin_quick_visualizer_gesture():
            self._quick_custom_layout_owner.move_direct_visualizer(offset, cursor)

    def _start_quick_scene_pan(self) -> None:
        """Held-right pan began (plan 1B.13): rebase the press-scoped baseline (pan-capable modes only)."""
        self._quick_scene_view_gesture = None
        context = self._quick_scene_view_context()
        if context is not None:
            owner, descriptor, _presentation = context
            self._capture_quick_scene_view_gesture(owner, descriptor)

    def _pan_quick_visualizer_scene(self, offset: QPoint) -> None:
        """Held-right pan: the pointer's global offset since the press, in the Studios' own feel (plan 1B.13)."""
        context = self._quick_scene_view_context()
        if context is not None:
            self._pan_quick_scene_from_press(context, offset)

    def _pan_quick_scene_from_press(self, context, offset: QPoint) -> None:
        """Held-right and Alt+right pan: the press baseline plus ``scene_pan_delta`` (the Studio's rule, one owner:
        ``widgets/spotify_visualizer/view_orbit.py``) over the live card's content rect, bounded by the canonical
        spec (``transform_visualizer_scene`` clamps). A mode switch or replaced owner since the press pans nothing."""
        from widgets.spotify_visualizer.view_orbit import scene_pan_delta
        owner, descriptor, presentation = context
        if not self._quick_scene_view_gesture_current(owner, descriptor) or presentation is None:
            return
        width, height = presentation.content_rect[2:]
        if width <= 0 or height <= 0:
            return
        sample = self._quick_scene_view_gesture
        _scale, pan_x, pan_y = descriptor.scene_transform_settings
        delta_x, delta_y = scene_pan_delta(offset.x(), offset.y(), width, height)
        self._publish_quick_scene_view(owner, descriptor, {pan_x: sample[3] + delta_x, pan_y: sample[4] + delta_y})

    def _scale_quick_visualizer(self, angle_delta_y: int) -> None:
        context = self._quick_scene_view_context()
        if context is not None:
            owner, descriptor, _presentation = context
            if getattr(self, '_quick_scene_view_gesture', None) is None:
                self._capture_quick_scene_view_gesture(owner, descriptor)
            if not self._quick_scene_view_gesture_current(owner, descriptor):
                return
            scale_key, _pan_x, _pan_y = descriptor.scene_transform_settings
            state = owner.controller.presentation_state
            step = max(-100.0, min(100.0, float(angle_delta_y) / 120.0))
            self._publish_quick_scene_view(owner, descriptor, {
                scale_key: float(getattr(state, f'_{scale_key}')) * descriptor.scene_scale_step ** step,
            })
            return
        if getattr(self, '_quick_scene_view_gesture', None) is not None:
            return
        if self._begin_quick_visualizer_gesture():
            self._quick_custom_layout_owner.scale_direct_visualizer(angle_delta_y)

    def _finish_quick_visualizer_gesture(self) -> None:
        """Settle internal pose once; frameless direct gestures retain Edit's Save."""
        sample = getattr(self, '_quick_scene_view_gesture', None)
        if sample is not None:
            self._quick_scene_view_gesture = None
            owner = self._quick_visualizer_owner
            if (owner is sample[0] and owner is not None and not owner.is_retired
                    and str(owner.controller.mode_id) == sample[1]
                    and getattr(self, '_runtime_generation', None) == sample[2]):
                self._persist_quick_visualizer_view(settle_motion=False)
            elif getattr(self, '_quick_view_pose_owner', None) is sample[0]:
                self._quick_view_orbit_pending = None
                self._quick_view_pose_owner = None
            return
        self._finish_direct_visualizer_session()

    def _finish_direct_visualizer_session(self) -> None:
        """Commit and release the chrome-less direct session (a gesture's, or Rotate's outside Edit), then restore the
        authored placement it quiesced when Settings still allow it."""
        owner = self._quick_custom_layout_owner
        if not owner.is_direct:
            return
        owner.finish_direct_visualizer_gesture()
        if self._authored_layout_allowed_by_settings():
            self._set_quick_authored_layout_enabled(True, restore_base=False)

    def _rotate_quick_visualizer_outside_edit(self, source: QuickDisplayUnit, widget_id: str) -> bool:
        """The card's hover Rotate outside Edit (plan 1D.7; operator 13-14 Nov: Rotate never drops the user into Edit).

        One committed change with no Edit chrome: the direct session (Alt drag's: the Visualizer alone, its display
        bound with no overlay, guides or input block) runs Edit's own turn (``rotate_visualizer_content``, the overlay
        model's Rotate handler), whose working orientation the bound scene draws at once, and the session's end
        commits it through the owner's Save with the live promotion (no rebuild). Inside Edit, Rotate stays Edit's
        undoable draft step (``_route_hover_edit_action``). A direct gesture still held commits on its own first.
        """
        visualizer = self._quick_visualizer_owner
        layout = self._quick_custom_layout_owner
        if (widget_id != "spotify_visualizer" or source is not self._quick_visualizer_unit or visualizer is None
                or visualizer.is_retired or not visualizer.is_started
                or not visualizer.controller.presentation_policy.content_rotation_capable
                or not layout.visualizer_activation_idle):
            return False
        if layout.is_direct:
            self._finish_direct_visualizer_session()
        if not self._begin_quick_visualizer_gesture():
            return False
        rotated = False
        try:
            session = layout.session
            item = next(iter(session.items()), None) if session is not None else None
            rotated = item is not None and bool(layout.rotate_visualizer_content(item))
        finally:
            self._finish_direct_visualizer_session()
        return rotated and not layout.is_active

    def _route_quick_visualizer_input(self, unit, callback, *args) -> None:
        if (unit.is_retired or unit.runtime.runtime_generation != self._runtime_generation
                or not unit.runtime.input_controller.input_state.admission_open):
            return
        callback(*args)

    def _configure_quick_auxiliary(self, unit: QuickDisplayUnit) -> None:
        """Apply canonical generation-scoped auxiliary state once before show."""

        if self.settings_manager is None:
            return
        # The fresh-bind order, unchanged by the live entries' extraction: dimming, pixel shift, halo and glow, chrome.
        self._apply_quick_hud_presentation(unit)
        self._apply_quick_card_chrome(unit)

    def _apply_quick_hud_presentation(self, unit: QuickDisplayUnit) -> list[bool]:
        """Dimming, pixel shift, halo shape, widget glow and the PAUSED look from the store (one display), in the fresh bind's order.
        Re-callable: the controllers' setters compare before they publish, and an identical pixel-shift configuration
        neither stops nor restarts its timer. Returns each setter's answer, the PAUSED look's included (False: a closed
        admission, not applied)."""

        return (self._apply_quick_dimming(unit) + self._apply_quick_pixel_shift(unit)
                + self._apply_quick_halo_and_glow(unit) + self._apply_quick_paused_look(unit)
                + self._apply_quick_overlay_controls(unit))

    def _apply_quick_paused_look(self, unit: QuickDisplayUnit) -> list[bool]:
        """The PAUSED indicator's look (Accessibility, PAUSE; the active Widget Theme's ``overlay.paused.*`` roles) on one
        display, from the store. Re-callable; a value no setter refuses changes nothing."""
        settings = self.settings_manager
        if settings is None:
            return []
        from rendering.quick.paused_look import resolve_paused_look
        from ui.widget_theme_active import get_active_widget_theme

        try:
            theme = get_active_widget_theme()
        except Exception:
            theme = None
        look = resolve_paused_look(settings.get, theme=theme)
        applied = [bool(unit.runtime.scene_controller.set_paused_look(look))]
        # A display built mid-pause joins the spot; one mid-move keeps the dip (a look edit never pops PAUSED in).
        unit.runtime.scene_controller.set_paused_spot(self._paused_spot, self._paused_indicator_opacity)
        unit.runtime.scene_controller.set_paused_resumable(self._paused_click_resumes())
        self._sync_paused_move()                                                 # Float on or off decides the moves
        return applied

    def _apply_quick_overlay_controls(self, unit: QuickDisplayUnit) -> list[bool]:
        """The overlay control glyphs on one display (Pause_Controls_and_Hidden_Work decisions 6 and 7): the product's
        set (the display window policy's role), their tooltips and the active Widget Theme's ``overlay.control.glyph``
        colour, and whether they are held back (the Settings session's pause). Re-callable."""
        from rendering.quick.overlay_controls import CONTROL_TIPS, controls_for_role, resolve_overlay_controls_look
        from ui.widget_theme_active import get_active_widget_theme

        try:
            theme = get_active_widget_theme()
        except Exception:
            theme = None
        controller = unit.runtime.scene_controller
        applied = [bool(controller.set_overlay_controls(
            controls_for_role(self._quick_window_policy().role), CONTROL_TIPS, resolve_overlay_controls_look(theme=theme)))]
        controller.set_overlay_controls_held(PAUSE_SETTINGS_SESSION in self._pause_state.reasons)
        controller.set_hover_edit_held(self._layout_edit_refused())
        return applied

    def _apply_quick_pixel_shift(self, unit: QuickDisplayUnit) -> list[bool]:
        settings = self.settings_manager
        if settings is None:
            return []
        try:
            rate = int(settings.get("accessibility.pixel_shift.rate"))
        except (TypeError, ValueError):
            from core.settings.default_contract import require_canonical_default

            rate = int(require_canonical_default("accessibility.pixel_shift.rate", settings.get_application_name()))
        return [unit.runtime.auxiliary_controller.configure_pixel_shift(
            settings.get_bool("accessibility.pixel_shift.enabled"), rate)]

    def _apply_quick_dimming(self, unit: QuickDisplayUnit) -> list[bool]:
        settings = self.settings_manager
        if settings is None:
            return []
        auxiliary = unit.runtime.auxiliary_controller
        dimming_enabled = settings.get_bool("accessibility.dimming.enabled")
        try:
            dimming_opacity = max(
                10,
                min(90, int(settings.get("accessibility.dimming.opacity"))),
            )
        except (TypeError, ValueError):
            from core.settings.default_contract import require_canonical_default

            dimming_opacity = int(
                require_canonical_default(
                    "accessibility.dimming.opacity",
                    settings.get_application_name(),
                )
            )
        answer = auxiliary.set_dimming(dimming_enabled, dimming_opacity / 100.0)
        return [bool(answer) if isinstance(answer, bool) else True]

    def _apply_quick_halo_and_glow(self, unit: QuickDisplayUnit) -> list[bool]:
        settings = self.settings_manager
        if settings is None:
            return []
        auxiliary = unit.runtime.auxiliary_controller
        answers = [auxiliary.set_halo_shape(settings.get("input.halo_shape"))]

        from core.settings.models import InputSettings
        from ui.widget_glow_style import resolve_widget_glow_color

        input_options = InputSettings.from_settings(settings)
        answers.append(unit.runtime.input_controller.configure_widget_glow(
            on_hover=input_options.widget_glow_on_hover,
            on_click=input_options.widget_glow_on_click,
            intensity=input_options.widget_glow_intensity / 100.0,
            distance=float(input_options.widget_glow_distance),
            color=resolve_widget_glow_color(input_options.widget_glow_color),
            jedi_mode=input_options.widget_glow_jedi_mode,
            always_show_glyphs=input_options.always_show_glyphs,
            show_3d_control_hints=input_options.show_3d_control_hints,
        ))
        return [bool(answer) if isinstance(answer, bool) else True for answer in answers]

    def _apply_quick_card_chrome(self, unit: QuickDisplayUnit) -> list[bool]:
        """The context menu's shadow, palette and surface material and the Visualizer's frame material from this
        generation's snapshots (one display). The scene entries compare before they set. Returns each entry's answer."""

        # The retained context menu is a runtime-scene overlay, so its shadow
        # follows the canonical widget Card shadow contract for this generation.
        # This is one owner-time projection, not a menu-open poll/settings read.
        from rendering.quick.context_menu import (
            project_quick_context_menu_palette,
            project_quick_context_menu_shadow,
        )

        scene = unit.runtime.scene_controller
        answers = [scene.apply_context_menu_shadow_style(
            project_quick_context_menu_shadow(self._shadow_values_snapshot)
        )]
        # Context Menu has no family swatches; consume the active Widget Theme
        # directly once per display generation, alongside the shadow snapshot.
        answers.append(scene.apply_context_menu_palette_style(project_quick_context_menu_palette()))
        # The Context Menu's surface material is the Widget Theme baseline (it has no
        # per-family layer); Normal creates nothing (Card_Surface_Materials.md).
        from rendering.quick.widgets.surface_material import (
            resolve_global_surface_material, resolve_border_surface_mode,
        )

        baseline_material = resolve_global_surface_material(self._widgets_config_snapshot)
        from rendering.quick.widgets.theme_projection import drawn_opacity_adjust, theme_surface_mode
        from ui.widget_theme_active import get_active_widget_theme
        opacity_adjust = drawn_opacity_adjust(self._widgets_config_snapshot, "widget")
        answers.append(scene.apply_context_menu_surface_material(
            baseline_material, opacity_adjust, get_active_widget_theme().value("context.menu.guard")))
        # The Visualizer has independent frame chrome: share the ordinary widget
        # border choice while leaving its foreground pixels above the card face.
        answers.append(scene.apply_visualizer_surface_material(
            baseline_material, opacity_adjust,
            theme_surface_mode(resolve_border_surface_mode(self._widgets_config_snapshot), "card.border.material"),
            drawn_opacity_adjust(self._widgets_config_snapshot, "border_surface"),
        ))
        return [bool(answer) if isinstance(answer, bool) else True for answer in answers]

    # Live appearance apply (L2-b): the Settings session's close hands the kept generation a new snapshot --------------
    def replace_widgets_snapshots(self) -> None:
        """Replace the widgets snapshot and the shadow values with a new projection of the store (never an in-place
        edit of the held one: the geometry resolvers and the Visualizer binding read the attribute on every call)."""

        from core.settings.models import ShadowSettings

        settings = self.settings_manager
        if settings is None:
            raise RuntimeError("no Settings authority to project a new snapshot from")
        self._widgets_config_snapshot = settings.get_widgets_map()
        self._shadow_values_snapshot = asdict(ShadowSettings.from_settings(settings))

    def apply_live_card_chrome(self) -> None:
        """Re-project the menu and Visualizer frame chrome on every display. Raises when a scene refuses."""

        for unit in self._live_quick_units():
            if False in self._apply_quick_card_chrome(unit):
                raise RuntimeError("a scene refused the card chrome (its admission is closed)")
        owner = self._quick_visualizer_owner
        if owner is not None and not owner.is_retired:
            from widgets.spotify_visualizer.visualizer_host_binding import resolve_visualizer_card_shadow_kwargs

            owner.apply_card_chrome(resolve_visualizer_card_shadow_kwargs(
                self._widgets_config_snapshot, self._shadow_values_snapshot))

    def apply_live_theme_typography(self) -> None:
        """Commit shared Quick text inputs at the close; geometry keeps its existing signal owner."""
        for unit in self._live_quick_units():
            unit.runtime.scene_controller.apply_widget_theme_typography()

    def apply_live_family_appearance(self, widget_ids=None, *, theme_changed: bool = False) -> int:
        """Present every display's bound families with the current snapshots (``widget_ids``: only those; None: all).
        Raises ``LiveApplyUnavailable`` (family_binder) when a family cannot be presented faithfully. Returns the count."""

        applied = 0
        for unit in self._live_quick_units():
            if theme_changed:
                applied += len(unit.presenter.apply_live_appearance(
                    self._widgets_config_snapshot, self._shadow_values_snapshot, widget_ids, theme_changed=True))
            else:
                applied += len(unit.presenter.apply_live_appearance(
                    self._widgets_config_snapshot, self._shadow_values_snapshot, widget_ids))
        return applied

    def apply_live_hud_presentation(self, refresh_menus: bool = False) -> None:
        """Re-project dimming, pixel shift, halo and widget glow on every display. The controllers' setters answer "changed", not
        "applied", so only an exception (a refused value) is a failure here. ``refresh_menus``: the context menus show
        the dimming check, so a dimming change refreshes them as the menu's own toggle does."""

        for unit in self._live_quick_units():
            self._apply_quick_hud_presentation(unit)
        if refresh_menus:
            self._refresh_all_quick_context_menus()

    def apply_live_stacking(self) -> None:
        """L7-a: the stacking switch from the current widgets snapshot (as a bind reads it) on every live display's
        presenter (``QuickDisplayPresenter.set_stacking_enabled``)."""

        from core.settings.default_contract import require_canonical_default

        snapshot = self._widgets_config_snapshot if isinstance(self._widgets_config_snapshot, Mapping) else {}
        global_config = snapshot.get("global", {})
        if not isinstance(global_config, Mapping):
            global_config = {}
        enabled = bool(global_config.get("stacking_enabled",
                                         require_canonical_default("widgets.global.stacking_enabled")))
        for unit in self._live_quick_units():
            unit.presenter.set_stacking_enabled(enabled)

    def apply_live_interaction_mode(self) -> None:
        """Push the stored Interaction Mode (the effective one: the Dashboard forces it on) to every live display's input
        controller and rebuild the menus, as the context menu's own toggle does (L7-a)."""

        self._set_quick_interaction_mode_enabled(self._interaction_mode_enabled())
        self._refresh_all_quick_context_menus()

    def apply_live_context_menus(self) -> None:
        """Rebuild every display's context menu rows from the store (the transition rows list the activated
        transitions), as the menu's own transition selection does."""

        self._refresh_all_quick_context_menus()

    def apply_live_expanded_overlays(self, *, unless_unchanged: bool = False) -> None:
        """Publish the stored ``fullscreen_overlays`` to the scene (every option, the active preset's name, the media
        model), which includes the display style refresh: the one route a fresh bind's takeover creation also uses.

        ``unless_unchanged`` (the engine's settings route, settings proposal 2 step 3): nothing when the stored section's
        shared slice is the very object the last publish read, so a write that changed only a mode's own slice (an orbit
        save, a look edit) publishes nothing. The store keeps a slice's identity while nothing in it changes."""

        if unless_unchanged:
            inputs = self._overlay_inputs()
            if inputs is not None and inputs is self._published_overlay_inputs:
                return
        self._publish_expanded_overlays()

    def _overlay_inputs(self) -> Any:
        """The stored Visualizer section's shared slice, which holds every input the overlays publish (their options,
        the mode, its preset index, the preset references); None when the store cannot say."""

        from core.settings.sliced_roots import SHARED_SLICE

        peek = getattr(self.settings_manager, "peek_store_key", None)
        section = peek("widgets.spotify_visualizer") if callable(peek) else None
        slices = getattr(section, "slices", None)
        return slices.get(SHARED_SLICE) if isinstance(slices, Mapping) else None

    def has_visualizer_card(self) -> bool:
        """Whether a Visualizer owner is admitted."""

        owner = self._quick_visualizer_owner
        return owner is not None and not owner.is_retired

    def _reconcile_live_families(self) -> None:
        """The Settings exit's family renewal (``renew_live_presentation``): on every live display, every bound instance
        is retired through the presenter's Edit-disable route and every instance the snapshot admits there
        (``admitted_widget_ids``, a fresh bind's set) is admitted anew through its per-display two-phase batch
        (``admit_live_family_widgets``), then its committed payloads are hydrated as a fresh bind does. Nothing of the
        old presentation is kept.

        Every display's retirements run before any display's admissions: a family on two or more displays shares one
        runtime owner per generation (Gmail, System Stats, Media, the Feeds and Steam leases), which retires with its last
        lease, so the admissions build it from the snapshot as a fresh start does instead of joining the owner another
        display's old lease kept alive, with its first config (L7-a). Any refusal raises (``LiveApplyUnavailable`` or
        ``RuntimeError``): the caller rebuilds. (Before L7-b it could also be scoped to a plan's flipped families and
        instances; every close renews, so nothing reached that scope.)
        """

        snapshot, shadows = self._widgets_config_snapshot, self._shadow_values_snapshot
        changed = False
        admissions: list[tuple[Any, list[str], list[str]]] = []
        for unit in self._live_quick_units():
            presenter = unit.presenter
            bound = list(presenter.bound_widget_ids)
            wanted = list(presenter.admitted_widget_ids(snapshot))      # asked first: an invalid binder refuses untouched
            for widget_id in bound:
                if not presenter.retire_live_family_widget(widget_id):
                    raise RuntimeError(f"{widget_id} was not retired on screen {unit.screen_index}")
                changed = True
            admissions.append((unit, bound, wanted))
        for unit, bound, admitted in admissions:
            if admitted:
                unit.presenter.admit_live_family_widgets(admitted, snapshot, shadows)
                apply_quick_committed_payloads(unit, snapshot, widget_ids=admitted)
                changed = True
            logger.info("[SETTINGS_SESSION] Presentation renewal screen=%s retired=%s admitted=%s",
                        unit.screen_index, bound, admitted)
        if changed:
            self._refresh_all_quick_context_menus()

    def apply_live_geometry(self) -> None:
        """The Settings exit's geometry stage, after the renewal: the stored committed payloads and layout through the
        retained payload and layout owners on every display, and the Visualizer's stored layout.

        The renewal has just admitted every instance and the Visualizer from this snapshot, on the displays a fresh
        start chooses (the Visualizer through the start-up's own unit choice), so this stage admits, retires and moves
        nothing. (Before L7-b it could also reconcile moved instances and transfer or retire a Visualizer kept through
        the close; every close renews, so nothing reached those branches.)"""

        snapshot = self._widgets_config_snapshot
        self._set_quick_authored_layout_enabled(False, restore_base=False)
        for unit in self._live_quick_units():
            apply_quick_committed_payloads(unit, snapshot, reset_missing=unit.presenter.custom_widget_ids)
            unit.presenter.refresh_live_geometry(snapshot)
        owner = self._quick_visualizer_owner
        if owner is not None:
            owner.refresh_stored_layout()
        self._set_quick_authored_layout_enabled(self._authored_layout_allowed_by_settings(), restore_base=False)

    def finish_live_presence(self, admitted: tuple[str, ...]) -> None:
        """What a fresh start does for an admitted owner once it runs: the Visualizer's expanded-display intent is
        evaluated after the unpark (a restore issued while parked would wait on a clock that is not running). After a
        renewal (``renew_live_presentation``) the exit's coordinated reveal then starts: a restored takeover has covered
        its display again behind the closed gate, so its widgets never show."""

        from engine.settings_live_apply import VISUALIZER_PRESENCE

        if VISUALIZER_PRESENCE in admitted:
            self._expanded_display_ready()
        self._start_settings_exit_reveal()

    def renew_live_presentation(self) -> tuple[str, ...]:
        """The Settings exit's gentle partial rebuild (operator, 6 Dec: "reinits everything but the compositor with a
        gentle fade in"): from the current snapshot, while the Visualizer is still parked, every family instance on
        every live display is retired and admitted anew (``_reconcile_live_families``) and the Visualizer
        is retired and admitted fresh, out first and in last (L3-a's order: never bound to a retired Media model). The
        display windows, wallpaper, photo transitions, image sources and runtime data services stay.

        The start-up reveal gate closes first on every display (``_close_gates_for_renewal``), so the renewed widgets and
        Visualizer are admitted behind it and an Expanded Visualizer takeover's uncover at the retirement never shows;
        ``finish_live_presence`` opens it with the PAUSED overlay after the unpark. Returns what was admitted, for
        ``finish_live_presence``. Raises when an owner refuses (the caller takes the full rebuild, which replaces
        whatever was renewed). The close calls it only on the session's own live generation
        (``settings_session._manager_is_the_sessions``; a retired manager is no longer the engine's)."""

        from engine.settings_live_apply import VISUALIZER_PRESENCE

        units = list(self._live_quick_units())
        self._close_gates_for_renewal()
        if self._quick_visualizer_owner is not None and not self._commit_quick_visualizer_presence(False):
            raise RuntimeError("the Visualizer owner refused its retirement")
        self._reconcile_live_families()
        admitted = (VISUALIZER_PRESENCE,) if self._admit_live_visualizer(units) else ()
        logger.info("[SETTINGS_SESSION] Presentation renewed displays=%d visualizer=%s", len(units),
                    "admitted" if admitted else self._quick_visualizer_construct_reject_reason)
        return admitted

    def _close_gates_for_renewal(self) -> None:
        """Close the start-up reveal gate on every display before the renewal's retirements: each display's host and
        Visualizer controller store it for roots created later, so everything the renewal admits starts closed. A
        session opened during the start-up reveal ends it here; the exit's reveal publishes its completion. A start-up
        reveal still waiting for its displays (no first wallpaper yet) keeps the gates: it opens them when they are
        ready, and the exit's reveal lifts only the overlay."""

        self._cancel_settings_exit_reveal(open_gates=False)
        startup = self._quick_startup_reveal
        self._settings_exit_reveal_opens_gates = startup is None or startup.is_started
        if (startup is not None and startup.is_started and not startup.is_completed) or self._late_startup_reveals:
            self._settings_exit_reveal_completes_startup = not self._startup_reveal_emitted
            self._cancel_quick_startup_reveal()
        self._apply_quick_startup_reveal_opacity(0.0)
        self._settings_exit_reveal_pending = True

    def _start_settings_exit_reveal(self) -> None:
        """The Settings exit's coordinated reveal, the start-up's (``QuickStartupRevealCoordinator``), in two phases on
        the same coordinator: once the renewal is admitted and the Visualizer unparked, a hold, then one shared scalar
        opens every display's reveal gate behind the held PAUSED dim, so the renewed widgets, the Visualizer and the
        photo come back together and nothing fades while the exit's work still runs; only once the gates are open do
        PAUSED and the dim lift (``_start_settings_exit_paused_lift``, operator 7 Dec). A start-up reveal still waiting
        for its displays owns the gates: then the hold leads straight to the lift. No-op unless a renewal closed the
        gates."""

        if not self._settings_exit_reveal_pending or self._retired:
            return
        self._settings_exit_reveal_pending = False
        self._cancel_settings_paused_fade()
        generation = int(self._runtime_generation or 0)
        if not self._settings_exit_reveal_opens_gates:
            logger.info("[SETTINGS_SESSION] Exit reveal started generation=%s hold_ms=%d gates=start-up's", generation,
                        SETTINGS_EXIT_REVEAL_DELAY_MS)
            self._start_settings_exit_paused_lift(delay_ms=SETTINGS_EXIT_REVEAL_DELAY_MS)
            return
        manager_ref = weakref.ref(self)

        def _opacity_sink(opacity: float) -> int:
            manager = manager_ref()
            if manager is None or manager._retired or int(manager._runtime_generation or 0) != generation:
                return 0
            return manager._apply_quick_startup_reveal_opacity(opacity)

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_opacity_sink,
            duration_ms=SETTINGS_EXIT_REVEAL_DURATION_MS,
            delay_ms=SETTINGS_EXIT_REVEAL_DELAY_MS,
            parent=self,
        )
        coordinator.completed.connect(self._on_settings_exit_gates_opened)
        self._settings_exit_reveal = coordinator
        logger.info("[SETTINGS_SESSION] Exit reveal started generation=%s hold_ms=%d fade_ms=%d lift_ms=%d",
                    generation, SETTINGS_EXIT_REVEAL_DELAY_MS, SETTINGS_EXIT_REVEAL_DURATION_MS,
                    SETTINGS_EXIT_PAUSED_LIFT_MS)
        coordinator.start()

    def _on_settings_exit_gates_opened(self, generation: int) -> None:
        coordinator, self._settings_exit_reveal = self._settings_exit_reveal, None
        if coordinator is not None:
            coordinator.deleteLater()
        if self._retired or int(self._runtime_generation or 0) != int(generation):
            self._run_settings_exit_reveal_callbacks()          # the reveal ends here: nothing waits on a lift that never runs
            return
        logger.info("[SETTINGS_SESSION] Exit reveal: gates open, PAUSED lifting generation=%s", generation)
        self._start_settings_exit_paused_lift(delay_ms=0)

    def _start_settings_exit_paused_lift(self, *, delay_ms: int) -> None:
        """The exit reveal's second phase: PAUSED and the dim lift from where they stand (1 unless the session closed
        before its fade in ended), ``SETTINGS_EXIT_PAUSED_LIFT_MS`` eased; its completion ends the exit reveal (the
        re-freeze and the start-up's completion follow it). It is the exit reveal while it runs, so a session reopened
        during it cancels it and fades PAUSED back from where it stands."""

        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)
        # The lift lifts PAUSED only while nothing else pauses the saver (plan 13.6, the pause audit of 12 Dec): another
        # reason holding at Settings close (a user or AUTO-PAUSE pause) keeps it at full, and the end follows the state
        # as it changes during the lift (rebased from where the overlay stands, never a jump).
        base = {"opacity": self._settings_paused_opacity, "value": 0.0, "end": None}

        def _opacity_sink(value: float) -> int:
            manager = manager_ref()
            if manager is None or manager._retired or int(manager._runtime_generation or 0) != generation:
                return 0
            end = 1.0 if manager._pause_state.paused else 0.0
            if base["end"] is not None and end != base["end"]:
                base["opacity"], base["value"] = manager._settings_paused_opacity, previous_value[0]
            base["end"] = end
            previous_value[0] = value
            span = max(1e-6, 1.0 - base["value"])
            progress = min(1.0, max(0.0, (value - base["value"]) / span))
            manager._project_settings_paused_opacity(base["opacity"] + (end - base["opacity"]) * progress)
            return 1

        previous_value = [0.0]
        # Resuming from a full PAUSED: the glow's pulse plays where the lift would start and the lift holds for it
        # (decision 13). A reason still holding keeps PAUSED at full: no resume, no pulse.
        if not self._pause_state.paused and self._settings_paused_opacity >= 1.0:
            delay_ms = max(int(delay_ms), self._start_paused_glow_pulse(delay_ms=delay_ms))

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_opacity_sink,
            duration_ms=SETTINGS_EXIT_PAUSED_LIFT_MS,
            delay_ms=max(0, int(delay_ms)),
            parent=self,
        )
        coordinator.completed.connect(self._on_settings_exit_reveal_finished)
        self._settings_exit_reveal = coordinator
        coordinator.start()

    def _settings_gates_open(self) -> bool:
        """Every reveal gate is open and owned by nobody: the start-up reveal has completed (none primed, running or late)
        and no exit reveal is pending or running."""

        startup = self._quick_startup_reveal
        return bool(self._startup_reveal_emitted and (startup is None or startup.is_completed)
                    and not self._late_startup_reveals and self._settings_exit_reveal is None
                    and not self._settings_exit_reveal_pending)

    def fade_out_for_settings_exit(self, on_faded) -> bool:
        """Settings has closed (its dialog is gone): fade the old widgets and the parked Visualizer out behind the held
        PAUSED dim (``SETTINGS_EXIT_FADE_OUT_MS``, the start-up's coordinator, the reveal gates 1 -> 0), holding the
        displays' input, and run ``on_faded`` once they are gone: the session's close then renews behind the closed
        gates and the exit's reveal brings the new layer in behind the held dim, then lifts it. False when there is nothing to fade (a
        retired manager, no live display, a fade-out already running, or gates a start-up or exit reveal still owns):
        the caller goes on at once, as before. A cancelled fade-out never calls ``on_faded``."""

        if (self._retired or self._settings_exit_fade_out is not None or not self._live_quick_units()
                or not self._settings_gates_open()):
            return False
        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)

        def _opacity_sink(value: float) -> int:
            manager = manager_ref()
            if manager is None or manager._retired or int(manager._runtime_generation or 0) != generation:
                return 0
            return manager._apply_quick_startup_reveal_opacity(1.0 - value)

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_opacity_sink,
            duration_ms=SETTINGS_EXIT_FADE_OUT_MS,
            delay_ms=0,
            parent=self,
        )
        coordinator.completed.connect(self._on_settings_exit_fade_out_finished)
        self._settings_exit_fade_out = coordinator
        self._settings_exit_faded_out = on_faded
        self._hold_settings_input()
        logger.info("[SETTINGS_SESSION] Exit fade-out started generation=%s fade_ms=%d", generation,
                    SETTINGS_EXIT_FADE_OUT_MS)
        coordinator.start()
        return True

    def _on_settings_exit_fade_out_finished(self, generation: int) -> None:
        coordinator, self._settings_exit_fade_out = self._settings_exit_fade_out, None
        on_faded, self._settings_exit_faded_out = self._settings_exit_faded_out, None
        if coordinator is not None:
            coordinator.deleteLater()
        logger.info("[SETTINGS_SESSION] Exit fade-out complete generation=%s", generation)
        try:
            if on_faded is not None:
                on_faded()          # the renewal, behind the closed gates, and the exit's reveal
        finally:
            self._release_settings_input_hold()

    def _cancel_settings_exit_fade_out(self, *, restore: bool) -> None:
        """End a running fade-out without its continuation; ``restore`` reopens the gates it was closing."""

        coordinator, self._settings_exit_fade_out = self._settings_exit_fade_out, None
        self._settings_exit_faded_out = None
        if coordinator is None:
            return
        self._release_settings_input_hold()
        coordinator.cancel()
        coordinator.deleteLater()
        if restore and not self._retired:
            self._apply_quick_startup_reveal_opacity(1.0)
        logger.info("[SETTINGS_SESSION] Exit fade-out cancelled restore=%s", restore)

    def _on_settings_exit_reveal_finished(self, generation: int) -> None:
        coordinator, self._settings_exit_reveal = self._settings_exit_reveal, None
        if coordinator is not None:
            coordinator.deleteLater()
        logger.info("[SETTINGS_SESSION] Exit reveal complete generation=%s", generation)
        self._publish_startup_completion_after_exit_reveal()
        self._run_settings_exit_reveal_callbacks()

    def _cancel_settings_exit_reveal(self, *, open_gates: bool) -> None:
        """End a pending or running exit reveal (a session reopened during it, or a renewal again): ``open_gates`` snaps
        every gate open, so no widget stays part-faded behind the session's overlay."""

        was_pending, self._settings_exit_reveal_pending = self._settings_exit_reveal_pending, False
        coordinator, self._settings_exit_reveal = self._settings_exit_reveal, None
        if coordinator is None and not was_pending:
            return
        if coordinator is not None:
            coordinator.cancel()
            coordinator.deleteLater()
            # Only a reveal that had started opens the gates: one still pending (a refusal re-parking for the fallback
            # rebuild) keeps the renewal's half-built layer hidden until the rebuild replaces it.
            if open_gates and self._settings_exit_reveal_opens_gates and not self._retired:
                self._apply_quick_startup_reveal_opacity(1.0)
                self._publish_startup_completion_after_exit_reveal()
        logger.info("[SETTINGS_SESSION] Exit reveal cancelled started=%s open_gates=%s", coordinator is not None, open_gates)
        self._run_settings_exit_reveal_callbacks()

    def _publish_startup_completion_after_exit_reveal(self) -> None:
        if self._settings_exit_reveal_completes_startup and not self._retired:
            self._settings_exit_reveal_completes_startup = False
            self._on_quick_startup_reveal_finished(int(self._runtime_generation or 0))

    def call_after_settings_exit_reveal(self, callback) -> bool:
        """Run ``callback`` once the exit's coordinated reveal has ended (or was cancelled); False when none is pending
        or running (the caller runs it itself)."""

        if self._settings_exit_reveal is None and not self._settings_exit_reveal_pending:
            return False
        self._settings_exit_reveal_callbacks = (*self._settings_exit_reveal_callbacks, callback)
        return True

    def _run_settings_exit_reveal_callbacks(self) -> None:
        callbacks, self._settings_exit_reveal_callbacks = self._settings_exit_reveal_callbacks, ()
        for callback in callbacks:
            try:
                callback()
            except Exception:
                logger.debug("[SETTINGS_SESSION] Exit reveal callback failed", exc_info=True)

    def _admit_live_visualizer(self, units: list[QuickDisplayUnit]) -> bool:
        """The start-up admission itself (``_admit_quick_visualizer``: gates, unit choice, ``construct``, the outcome
        record, an "exception" outcome when construct raises) over the live units; it differs only in leaving the
        expanded-display evaluation to ``finish_live_presence`` and in writing no monitor bindings (a fresh start's
        ``ensure_widget_monitor_bindings`` runs before its snapshot; the live route reads the bindings the store holds)."""

        admitted = self._admit_quick_visualizer(units, defer_expanded_ready=True)
        logger.info("[SETTINGS_SESSION] Live Visualizer admission: %s",
                    "admitted" if admitted else self._quick_visualizer_construct_reject_reason)
        return admitted

    def _finish_quick_visualizer_activation(self) -> None:
        """What every completed same-mode activation does after its state is persisted (or already stored)."""

        self._refresh_all_quick_context_menus()
        self._refresh_quick_visualizer_edit_content_envelope()
        self._prepare_quick_visualizer_next_steps()

    def _prepare_quick_visualizer_next_steps(self) -> None:
        """After an activation, the first admission or a write of the Visualizer's settings, a worker resolves what the
        next click may ask for: the preset step either way and the next mode of the cycle. The click then takes it
        instead of resolving it on the GUI thread (Performance.md, "A preset or mode click pays for what it changes";
        ``core.settings.visualizer_prepared_steps``). The job starts once the window has presented
        ``_NEXT_CLICK_SETTLE_FRAMES`` frames, so it never holds the GIL against an apply's own GUI work. Asked again
        meanwhile, the count starts over. Best effort: a click that finds nothing prepared resolves as before."""

        if self._retired:
            return
        countdown = self._quick_visualizer_settle_edge
        if countdown is None:
            countdown = self._quick_visualizer_settle_edge = _PresentedFrameCountdown(
                weakref.WeakMethod(self._submit_quick_visualizer_next_steps))
        unit = self._quick_visualizer_unit
        try:
            window = unit.runtime.window if unit is not None else None
        except (AttributeError, RuntimeError):
            window = None                                   # the unit's runtime or window has retired
        if not countdown.arm(window, _NEXT_CLICK_SETTLE_FRAMES):
            self._submit_quick_visualizer_next_steps()     # no window that presents: prepare now

    def _drop_quick_visualizer_preparation(self) -> None:
        """The admission ended: a countdown still running never starts a job, and writes no longer prepare."""

        countdown = self._quick_visualizer_settle_edge
        if countdown is not None:
            countdown.disarm()
        watch, self._prepared_step_inputs_watch = self._prepared_step_inputs_watch, None
        if watch is not None and callable(watch[1]):
            watch[1]()

    def _watch_prepared_step_inputs(self) -> None:
        """Observe the store for writes of a prepared step's inputs (``_PreparedStepInputsWatch``), once per admission."""

        store = self.settings_manager
        if self._prepared_step_inputs_watch is not None or store is None:
            return
        observe = getattr(store, "observe_store_changes", None)
        if not callable(observe):
            return
        watch = _PreparedStepInputsWatch(self)
        self._prepared_step_inputs_watch = (watch, observe(watch.observe))

    def visualizer_settings_written(self) -> None:
        """The Visualizer section or its Custom presets were written (``_PreparedStepInputsWatch``, on the GUI thread):
        every prepared step was resolved from the old ones, so prepare again once the window settles. Not while
        Settings is open: the Visualizer is parked and its exit admits a new one, which prepares at its admission."""

        if self._quick_visualizer_owner is None or self._retired:
            return
        pause = getattr(self, "_pause_state", None)
        if pause is not None and PAUSE_SETTINGS_SESSION in pause.reasons:
            return
        self._prepare_quick_visualizer_next_steps()

    def _submit_quick_visualizer_next_steps(self) -> None:
        """The preparation job itself: one at a time; asked again while one runs, one more follows it."""

        owner = self._quick_visualizer_owner
        settings = self.settings_manager
        submit = getattr(self._thread_manager, "submit_compute_task", None)
        prepare_steps = getattr(settings, "prepare_visualizer_preset_steps", None)
        if self._retired or owner is None or owner.is_retired or not callable(submit) or not callable(prepare_steps):
            return
        if self._quick_visualizer_next_steps_running:
            self._quick_visualizer_next_steps_again = True
            return
        mode = str(owner.controller.mode_id)
        next_mode = None
        resolve_mode = getattr(settings, "resolve_visualizer_mode_activation", None)
        if callable(resolve_mode) and _takeover_coordinator(self) is None:
            # The expanded view's cycle skips modes it cannot expand; its next mode is not prepared.
            from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id

            model = getattr(owner.controller, "settings_model", None)
            candidate = str(next_visualizer_mode_id(mode, getattr(model, "mode_activation", None)))
            next_mode = candidate if candidate != mode else None
        manager_ref = weakref.ref(self)

        def prepare() -> None:
            try:
                # The next mode first: its first read may load its preset list, which changes the catalogue the
                # preset steps are keyed by. Each half on its own: one failing never costs the other.
                if next_mode is not None:
                    try:
                        resolve_mode(next_mode)
                    except Exception:
                        logger.warning("[VIS_PRESETS] Preparing the next mode failed mode=%s", next_mode,
                                       exc_info=True)
                try:
                    prepare_steps(mode)
                except Exception:
                    logger.warning("[VIS_PRESETS] Preparing the next preset steps failed mode=%s", mode,
                                   exc_info=True)
            finally:
                from core.threading.manager import ThreadManager

                ThreadManager.run_on_ui_thread(_prepared)

        def _prepared() -> None:
            manager = manager_ref()
            if manager is None:
                return
            manager._quick_visualizer_next_steps_running = False
            if manager._quick_visualizer_next_steps_again:
                manager._quick_visualizer_next_steps_again = False
                countdown = manager._quick_visualizer_settle_edge
                if countdown is None or not countdown.armed:   # an armed count submits when it ends
                    manager._submit_quick_visualizer_next_steps()

        self._quick_visualizer_next_steps_running = True
        try:
            submit(prepare, category="visualizer_next_click")
        except Exception:
            self._quick_visualizer_next_steps_running = False
            logger.debug("[VIS_PRESETS] Could not submit the next click's preparation", exc_info=True)

    def _announce_quick_visualizer_activation_to_takeover(self) -> None:
        """An activation advances the activation id; the takeover (and an expanded view) stays and hears it."""

        coordinator = _takeover_coordinator(self)
        if coordinator is not None:
            self._announce_expanded_overlay_preset()
            coordinator.mode_activated()

    def _quick_context_transition_state(
        self,
    ) -> tuple[dict[str, Any], str, bool, bool]:
        """Resolve current transition rows from canonical Settings state."""

        from core.settings.settings_manager import SettingsManager

        defaults = get_default_setting("transitions")
        transitions = (
            self.settings_manager.get("transitions")
            if self.settings_manager is not None
            else defaults
        )
        if not isinstance(transitions, dict):
            transitions = dict(defaults) if isinstance(defaults, dict) else {}
        canonical_type = defaults.get("type")
        canonical_random = defaults.get("random_always")
        canonical_hw = get_default_setting("display.hw_accel", missing=None)
        if not isinstance(canonical_type, str) or not canonical_type:
            raise KeyError("canonical transition defaults missing type")
        if not isinstance(canonical_random, bool):
            raise KeyError("canonical transition defaults missing random_always")
        if not isinstance(canonical_hw, bool):
            raise KeyError("canonical display defaults missing hw_accel")
        current = canonicalize_transition_name(
            transitions.get("type", canonical_type),
            fallback=canonicalize_transition_name(canonical_type, fallback=""),
        )
        random_enabled = SettingsManager.to_bool(
            transitions.get("random_always", canonical_random),
            canonical_random,
        )
        hw_enabled = (
            self.settings_manager.get_bool("display.hw_accel")
            if self.settings_manager is not None
            else canonical_hw
        )
        random_selectable = any(
            is_transition_available_for_hw(name, hw_enabled)
            for name in get_effective_random_pool(transitions)
        )
        return transitions, current, random_enabled, random_selectable

    def _refresh_quick_context_menu(self, unit: QuickDisplayUnit) -> None:
        """Refresh one retained menu from current product authorities."""

        from core.dashboard import interaction_mode_forced
        from core.settings.settings_manager import SettingsManager

        transitions, current, random_enabled, random_selectable = (
            self._quick_context_transition_state()
        )
        settings = self.settings_manager
        visualizer = self._quick_visualizer_owner
        visualizer_available = bool(
            visualizer is not None
            and visualizer.is_started
            and not visualizer.is_retired
        )
        if visualizer_available:
            from core.settings.visualizer_mode_registry import (
                get_visualizer_mode_descriptor,
                is_mode_available_on_backend,
                resolve_effective_enabled_modes,
            )

            # V3: the context menu lists only the effective enabled modes this
            # run can draw, so neither a disabled nor an undrawable mode is
            # reachable through direct menu selection.
            _vis_model = getattr(visualizer.controller, "settings_model", None)
            _enabled_ids = resolve_effective_enabled_modes(
                getattr(_vis_model, "mode_activation", None)
            )
            visualizer_modes = tuple(
                (mode_id, get_visualizer_mode_descriptor(mode_id).display_name)
                for mode_id in _enabled_ids
                if is_mode_available_on_backend(mode_id)
            )
            current_visualizer = str(visualizer.controller.mode_id)
        else:
            visualizer_modes = ()
            current_visualizer = "spectrum"
        preset_entries = ()
        if visualizer_available and settings is not None:
            from core.settings.visualizer_presets import get_active_preset_index

            # Select Preset: built from the preset owner's catalogue only when it, the mode or the active preset
            # changed (this refresh runs on every open).
            preset_rows = vars(self).setdefault("_quick_preset_menu_rows", QuickPresetMenuRows())
            preset_entries = preset_rows.rows(current_visualizer,
                                              get_active_preset_index(settings, current_visualizer))
        if settings is not None:
            dimming_enabled = settings.get_bool("accessibility.dimming.enabled")
        else:
            from core.settings.default_contract import require_canonical_default

            dimming_enabled = bool(
                require_canonical_default("accessibility.dimming.enabled")
            )
        entries = build_quick_context_menu_entries(
            transition_names=tuple(name for name in get_activated_transition_names(transitions)
                                   if is_transition_available_on_backend(name)),
            current_transition=current,
            random_enabled=random_enabled,
            random_selectable=random_selectable,
            visualizer_modes=visualizer_modes,
            current_visualizer=current_visualizer,
            visualizer_available=visualizer_available,
            dimming_enabled=dimming_enabled,
            interaction_mode_enabled=self._interaction_mode_enabled(),
            interaction_mode_locked=interaction_mode_forced(),
            # Per display (plan 1B.1): a display the open Edit does not edit offers Edit Layout (entering Edit there
            # edits it), never the other session's Save/Cancel.
            edit_mode_active=_edit_open_on(self, unit),
            layout_actions_available=self._quick_custom_layout_owner.can_start() and not self._layout_edit_refused(),
            # Fullscreen Edit (M3c): Settings waits for its unsaved draft (Save or Cancel first); the overlays have
            # no authored layout to reset to.
            settings_available=not _fullscreen_draft_pending(self),
            layout_reset_available=not _fullscreen_edit_open(self),
            preset_entries=preset_entries,
        )
        unit.configure_context_menu(
            entries,
            action_handler=lambda action_id, payload, display=unit: (
                self._handle_quick_context_action(display, action_id, payload)
            ),
        )

    def _refresh_all_quick_context_menus(self) -> None:
        self._refresh_quick_visualizer_transfer_glyphs()
        for display in tuple(self.displays):
            if isinstance(display, QuickDisplayUnit) and not display.is_retired:
                self._refresh_quick_context_menu(display)

    def _refresh_quick_visualizer_transfer_glyphs(self) -> None:
        live = tuple(display for display in self.displays
                     if isinstance(display, QuickDisplayUnit) and not display.is_retired)
        if not live:
            return
        source = self._quick_visualizer_unit
        options = ((False, False) if source not in live else
                   self._quick_custom_layout_owner.visualizer_display_transfer_options(source))
        for display in live:
            display.runtime.scene_controller.set_visualizer_display_transfer_available(
                *(options if display is source else (False, False)))

    def _enforce_single_quick_context_menu(
        self, opening_unit: QuickDisplayUnit
    ) -> None:
        """Keep exactly one retained context menu visible across all displays.

        Fired when one display's menu becomes visible. Every other live display's
        menu is dismissed so a second display cannot leave a stale menu on screen.
        Only the opening display keeps its menu; retired/absent units are skipped.
        """

        try:
            opened_model = opening_unit.runtime.context_menu_model
        except RuntimeError:
            return
        models = []
        for display in tuple(self.displays):
            if not isinstance(display, QuickDisplayUnit) or display.is_retired:
                continue
            try:
                models.append(display.runtime.context_menu_model)
            except RuntimeError:
                continue
        enforce_single_visible_context_menu(models, opened_model)

    @staticmethod
    def _context_toggle_value(payload: str) -> bool | None:
        normalized = str(payload or "").strip().lower()
        if normalized == "true":
            return True
        if normalized == "false":
            return False
        return None

    def _handle_quick_context_action(
        self,
        unit: QuickDisplayUnit,
        action_id: str,
        payload: str,
    ) -> bool:
        """Route one admitted retained-menu action to existing product owners."""

        # A retained-menu item is activated by a pointer tap. Because Qt Quick
        # TapHandlers take non-exclusive passive grabs, that same press/release
        # is also recognised by any widget TapHandler (Reddit post, Gmail row)
        # sitting beneath the menu surface - firing its browser-open/exit action
        # in the same gesture. Arm the shared pointer-input guard here, before
        # the action routes and before the menu dismisses, so the phantom widget
        # open that fires microseconds later on the same release is refused. This
        # is the arming site the Reddit open path already checks but that no
        # menu-action boundary previously supplied; the Gmail open path checks it
        # too. It is a passive monotonic-deadline flag, not a timer.
        from rendering.runtime_input import suppress_runtime_pointer_input

        suppress_runtime_pointer_input(700, reason="context_menu_action")

        action = str(action_id or "").strip()
        if action == "previous":
            self.previous_requested.emit()
            return True
        if action == "next":
            self.next_requested.emit()
            return True
        if action == "save_image":
            self.save_image_requested.emit(int(unit.screen_index))
            return True
        if action == "ban_image":
            self.ban_image_requested.emit(int(unit.screen_index))
            return True
        if action == "clear_image_bans":
            self.clear_image_bans_requested.emit()
            return True
        if action == "settings":
            if self._fullscreen_edit_holds_draft("Settings"):
                return False
            if self._quick_custom_layout_owner.is_active:
                if not self.cancel_custom_layout_session():
                    return False
            self.settings_requested.emit()
            return True
        if action == "exit":
            self._on_exit_requested()
            return True

        settings = self.settings_manager
        if settings is None:
            return False
        try:
            if action == "transition":
                transitions = apply_transition_menu_selection(settings.get("transitions"), payload)
                if transitions is None:
                    return False
                settings.set("transitions", transitions)
                settings.save()
                logger.info(
                    "Context menu: transition selection=%s screen=%s",
                    payload,
                    unit.screen_index,
                )
                self._refresh_all_quick_context_menus()
                return True
            if action == "visualizer":
                return self._request_quick_visualizer_mode(payload)
            if action == SELECT_PRESET_ACTION:
                return self._select_quick_visualizer_preset(payload)
            if action == "edit_layout":
                return self._start_quick_custom_layout_session(unit)
            if action == "save_layout":
                # The one Save route (Enter and the background double-click take it too): the takeover hears that
                # Edit ended, so Fullscreen Edit and an ordinary Edit's held expansion resolve exactly as with Enter.
                return self._save_quick_custom_layout()
            if action == "cancel_layout":
                return self.cancel_custom_layout_session()
            if action == "reset_layout":
                reset = self._quick_custom_layout_owner.reset_to_authored()
                if reset:
                    self._refresh_all_quick_context_menus()
                return reset

            enabled = self._context_toggle_value(payload)
            if enabled is None:
                return False
            if action == "toggle_dimming":
                settings.set("accessibility.dimming.enabled", enabled)
                settings.save()
                try:
                    opacity = max(
                        10,
                        min(
                            90,
                            int(settings.get("accessibility.dimming.opacity")),
                        ),
                    ) / 100.0
                except (TypeError, ValueError):
                    from core.settings.default_contract import require_canonical_default

                    opacity = float(
                        require_canonical_default(
                            "accessibility.dimming.opacity",
                            settings.get_application_name(),
                        )
                    ) / 100.0
                self.set_dimming_all_displays(enabled, opacity)
                self._refresh_all_quick_context_menus()
                return True
            if action == "toggle_interaction":
                from core.dashboard import effective_interaction_mode

                persisted = effective_interaction_mode(enabled)
                settings.set("input.interaction_mode", persisted)
                settings.save()
                self._set_quick_interaction_mode_enabled(persisted)
                self._refresh_all_quick_context_menus()
                return True
        except Exception:
            logger.error(
                "[CONTEXT_MENU] Quick action failed action=%s screen=%s",
                action,
                unit.screen_index,
                exc_info=True,
            )
            return False

        return False

    def _request_quick_visualizer_mode(
        self,
        mode_id: str,
        *,
        completion_observer: Callable[[str], None] | None = None,
        _through_takeover: bool = True,
    ) -> bool:
        """Resolve and request one canonical activation on the admitted owner.

        ``completion_observer`` is an OPTIONAL experimental hook (opt-in A/B/C
        driver) chained *after* the existing persistence completion. Ordinary
        callers pass nothing and behaviour is unchanged; the observer, when
        given, fires only on a genuine fully-presented target completion — never
        on a rejected or timed-out request.

        """

        owner = self._quick_visualizer_owner
        settings = self.settings_manager
        if owner is None or settings is None or owner.is_retired:
            return False
        from core.settings.visualizer_mode_registry import (
            coerce_visualizer_mode_id,
            is_mode_active,
            mode_unmet_reason,
            resolve_effective_enabled_modes,
        )
        from widgets.spotify_visualizer.technical_config import build_technical_cache

        target = str(mode_id or "").strip().lower()
        if coerce_visualizer_mode_id(target) != target or not is_mode_active(target):
            return False
        # The activation is the Settings authority's (resolved once per set of inputs, audit G6 item 1); one that
        # cannot resolve one (no stored section) admits no request, as a missing section did.
        resolve_activation = getattr(settings, "resolve_visualizer_mode_activation", None)
        if not callable(resolve_activation):
            return False
        # Deepest request-admission gate (pre-V5/V6): a normal runtime/UI request
        # must never silently route to, or re-enable, a mode outside the effective
        # enabled set — that would create a second enable authority. Startup/stale
        # persisted selection substitutes at the startup resolver with an explicit
        # log; this seam rejects instead. With every mode enabled (today's
        # default) this never rejects.
        enabled_modes = resolve_effective_enabled_modes(settings.get("widgets.spotify_visualizer.mode_activation"))
        if target not in enabled_modes:
            logger.info(
                "[VISUALIZER] Rejected runtime request for disabled mode=%s "
                "(enabled=%s)",
                target,
                ",".join(enabled_modes),
            )
            return False
        if reason := mode_unmet_reason(target):
            logger.info("[VISUALIZER] Rejected runtime request for mode=%s: %s", target, reason)
            return False
        controller = getattr(owner, "controller", None)
        current_mode = getattr(controller, "mode_id", None)
        if current_mode is not None:
            from core.settings.visualizer_mode_registry import get_visualizer_layout_profile

            if (
                get_visualizer_layout_profile(target)
                != get_visualizer_layout_profile(current_mode)
            ):
                layout = self._quick_custom_layout_owner
                # Edit drafts are exchanged at the HIDDEN activation edge by
                # the one session owner; Save/Cancel continue to span all modes.
                if layout.is_direct:
                    # Direct Alt placement has the same session identity but no
                    # chrome. Finish it through its one existing Save boundary
                    # before selecting the target profile.
                    self._finish_quick_visualizer_gesture()
                    if layout.is_active:
                        return False
        resolved = resolve_activation(target)
        if resolved is None:
            return False
        activation, model = resolved
        technical_cache = build_technical_cache(None, model)
        on_complete: Callable[[str], None] = self._complete_quick_visualizer_mode_change
        if completion_observer is not None:
            persist_completion = on_complete

            def on_complete(completed_mode_id: str) -> None:
                # Persist first (existing behaviour), then notify the experiment
                # observer on the same genuine completion edge.
                persist_completion(completed_mode_id)
                try:
                    completion_observer(completed_mode_id)
                except Exception:
                    # An optional experiment/diagnostic observer never owns
                    # product Settings or a completed retained activation.
                    logger.exception("[SPOTIFY_VIS] Optional mode-completion observer failed")

        def _forward() -> bool:
            return bool(
                owner.request_mode_change(
                    target,
                    settings_model=model,
                    resolved_activation=activation,
                    technical_cache=technical_cache,
                    logical_kwargs=model.kwargs(),
                    presentation_kwargs=self._visualizer_presentation_kwargs(model, target),
                    on_complete=on_complete,
                )
            )

        # Expanded Visualizer: capable -> incapable collapses first and only then requests the mode (§D3).
        if not _through_takeover:
            # The takeover coordinator already admitted this request (a cycle it resolved).
            return _forward()
        coordinator = _takeover_coordinator(self)
        if coordinator is None and self._expanded_display_mode_capable(target):
            coordinator = self._expanded_display(create=True)
            if coordinator is not None:
                coordinator.generation_ready()
        if coordinator is None:
            return _forward()
        return coordinator.mode_requested(target, _forward)

    def _cycle_quick_visualizer_mode(self) -> None:
        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return
        from rendering.quick.visualizer.double_click_admission import (
            next_visualizer_mode_id,
        )

        # Cycle only the effective enabled modes (V3): a disabled mode must never
        # be reachable by double-click/context-menu cycling.
        model = getattr(owner.controller, "settings_model", None)
        mode_activation = getattr(model, "mode_activation", None)
        coordinator = _takeover_coordinator(self)
        if coordinator is not None:
            # Expanded Visualizer: while expanded the cycle skips modes that cannot be expanded (operator, 7 Nov).
            from rendering.quick.visualizer.double_click_admission import visualizer_mode_cycle_order

            accepted = coordinator.mode_cycle_requested(
                visualizer_mode_cycle_order(owner.controller.mode_id, mode_activation),
                lambda target: self._request_quick_visualizer_mode(target, _through_takeover=False),
            )
        else:
            accepted = self._request_quick_visualizer_mode(
                next_visualizer_mode_id(owner.controller.mode_id, mode_activation)
            )
        if not accepted:
            # The Visualizer still owns this hit: do not turn a refused cycle
            # into the display's global next-image gesture.
            logger.info("[SPOTIFY_VIS] Visualizer mode cycle refused current=%s takeover=%s",
                        owner.controller.mode_id, coordinator is not None)

    def _select_quick_visualizer_preset(self, payload: str) -> bool:
        """The context menu's Select Preset: one preset of the running mode, through the same-mode preset activation
        the preset step uses. A pick naming another mode than the one running (it changed under the open menu), the
        preset already selected, or one this run cannot draw (the rows' own check, ``preset_unmet_reason``, asked again
        now) is refused."""

        picked = parse_preset_menu_payload(payload)
        owner = self._quick_visualizer_owner
        if picked is None or owner is None or owner.is_retired:
            return False
        mode, index = picked
        if str(owner.controller.mode_id) != mode:
            logger.info("[VIS_PRESETS] Select Preset refused: mode=%s is not the running %s", mode,
                        owner.controller.mode_id)
            return False
        from core.settings.visualizer_presets import get_active_preset_index

        if self.settings_manager is None or get_active_preset_index(self.settings_manager, mode) == index:
            return False
        from core.settings.visualizer_drawable import preset_unmet_reason

        if reason := preset_unmet_reason(mode, index):
            logger.info("[VIS_PRESETS] Select Preset refused: mode=%s preset=%d: %s", mode, index, reason)
            return False
        return self._request_quick_visualizer_preset_change(index=index)

    def _request_quick_visualizer_preset_change(self, direction: int = 1, *, index: int | None = None) -> bool:
        """Resolve one detached same-mode preset target on the admitted owner: the step in ``direction``, or preset
        ``index`` when one is named (Select Preset)."""

        owner = self._quick_visualizer_owner
        settings = self.settings_manager
        if owner is None or settings is None or owner.is_retired:
            return False

        from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
        from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
        from core.settings.visualizer_runtime_preset_cycle import (
            resolve_next_visualizer_runtime_preset,
            resolve_visualizer_runtime_preset,
        )
        from widgets.spotify_visualizer.technical_config import build_technical_cache

        # A step a worker prepared after the last activation (``_prepare_quick_visualizer_next_steps``) is taken
        # while the settings it was resolved from are still the stored ones; anything else resolves here, as before
        # (Performance.md, "A preset or mode click pays for what it changes").
        take = getattr(settings, "take_prepared_visualizer_preset_step", None)
        prepared = take(owner.controller.mode_id, direction) if index is None and callable(take) else None
        try:
            if prepared is not None:
                target, activation, model = prepared.target, prepared.activation, prepared.model
            else:
                section = settings.get("widgets.spotify_visualizer")
                custom_presets = settings.get(VISUALIZER_CUSTOM_STORAGE_KEY, {})
                if not isinstance(section, Mapping) or not isinstance(custom_presets, Mapping):
                    logger.warning(
                        "[VIS_PRESETS] Quick preset cycle rejected malformed settings roots"
                    )
                    return False
                # The step's section is normalised through the store's preparation: the slices it changed, each
                # remembered, so the completion's write costs identity checks.
                prepare = getattr(settings, "prepare_visualizer_section_for_write", None)
                if index is None:
                    target = resolve_next_visualizer_runtime_preset(
                        section,
                        custom_presets,
                        mode=owner.controller.mode_id,
                        direction=direction,
                        normalize_section=prepare,
                    )
                else:
                    target = resolve_visualizer_runtime_preset(
                        section,
                        custom_presets,
                        mode=owner.controller.mode_id,
                        index=index,
                        normalize_section=prepare,
                    )
                activation, model = resolve_visualizer_mode_activation(target.visualizer_config, target.mode)
            technical_cache = build_technical_cache(None, model)
        except (TypeError, ValueError):
            logger.warning(
                "[VIS_PRESETS] Quick preset cycle resolution failed mode=%s",
                owner.controller.mode_id,
                exc_info=True,
            )
            return False

        accepted = bool(
            owner.request_preset_change(
                target.mode,
                settings_model=model,
                resolved_activation=activation,
                technical_cache=technical_cache,
                logical_kwargs=model.kwargs(),
                presentation_kwargs=self._visualizer_presentation_kwargs(model, target.mode),
                on_complete=(
                    lambda completed_mode, expected_owner=owner, resolved=target:
                    self._complete_quick_visualizer_preset_change(
                        completed_mode,
                        expected_owner=expected_owner,
                        target=resolved,
                    )
                ),
            )
        )
        return accepted

    def _cycle_quick_visualizer_preset(self, direction: int = 1) -> None:
        self._request_quick_visualizer_preset_change(direction)

    def _visualizer_presentation_kwargs(self, model: Any, mode_id: str) -> dict[str, Any]:
        """The activation's presentation values: the model's, plus the 3D Detail tier the 3D
        Settings resolve for ``mode_id`` (renderers never read Settings themselves)."""
        from core.settings.scene3d_quality import read_scene3d_section, resolve_visualizer_tier
        from core.settings.scene3d_quality_features import resolved_quality_features
        from rendering.quick.bootstrap import last_validated_gpu

        section = None if self.settings_manager is None else read_scene3d_section(self.settings_manager.get)
        gpu = last_validated_gpu()
        _prepare_upscalers(section)
        # And each 3D quality feature the mode admits, resolved (``scene3d_vrs``: Native_Core_Vulkan_Performance_Research 6.2).
        return {**model.kwargs(), "scene3d_detail": resolve_visualizer_tier(section, str(mode_id), gpu=gpu),
                **resolved_quality_features(section, str(mode_id))}



    def _complete_quick_visualizer_mode_change(self, mode_id: str) -> None:
        """Persist one fully presented target activation and refresh menu truth."""

        settings = self.settings_manager
        if settings is None:
            raise RuntimeError("visualizer mode completion has no Settings authority")
        owner = self._quick_visualizer_owner
        legacy_profile = getattr(owner, "_legacy_layout_profile", None)
        legacy_source = getattr(owner, "_legacy_layout_source_variant", None)
        custom_map = self._widgets_config_snapshot.get("custom_layout", {})
        displays = custom_map.get("displays", {}) if isinstance(custom_map, Mapping) else {}
        has_default = isinstance(displays, Mapping) and any(
            isinstance(layouts, Mapping)
            and isinstance(layouts.get("spotify_visualizer"), Mapping)
            and "default" in layouts["spotify_visualizer"]
            for layouts in displays.values()
        )
        has_freeform_legacy = isinstance(displays, Mapping) and any(
            isinstance(layouts, Mapping)
            and isinstance(layouts.get("spotify_visualizer"), Mapping)
            and "freeform_3d" in layouts["spotify_visualizer"]
            for layouts in displays.values()
        )
        if legacy_profile is not None or legacy_source is not None or has_default or has_freeform_legacy:
            from rendering.custom_layout_commit import migrate_visualizer_legacy_geometry
            from core.settings.visualizer_mode_registry import (
                coerce_visualizer_mode_id,
                get_visualizer_geometry_kind,
                get_visualizer_layout_profile,
            )

            widgets = settings.get_widgets_map()
            section = widgets.get("spotify_visualizer", {})
            authored_mode = coerce_visualizer_mode_id(str(
                section.get("mode", "spectrum") if isinstance(section, Mapping) else "spectrum"
            ))
            claim_profile = legacy_profile or get_visualizer_layout_profile(authored_mode)
            source_variant = legacy_source
            if source_variant is None:
                if get_visualizer_geometry_kind(authored_mode) == "freeform_3d" and has_freeform_legacy:
                    source_variant = "freeform_3d"
                elif has_default:
                    source_variant = "default"
            if source_variant is not None:
                migrate_visualizer_legacy_geometry(
                    widgets,
                    target_profile=claim_profile,
                    source_variant=source_variant,
                )
                settings.set_widgets_map(widgets, emit_change=False)
                self._widgets_config_snapshot["custom_layout"] = deepcopy(widgets["custom_layout"])
        settings.set("widgets.spotify_visualizer.mode", str(mode_id))
        settings.save()
        if legacy_profile is not None or legacy_source is not None:
            owner._legacy_layout_profile = None
            owner._legacy_layout_source_variant = None
        section = self._widgets_config_snapshot.get("spotify_visualizer")
        if isinstance(section, dict):
            section["mode"] = str(mode_id)
        self._refresh_all_quick_context_menus()
        self._publish_quick_view_orbit_admission()
        self._refresh_quick_visualizer_edit_content_envelope()
        self._prepare_quick_visualizer_next_steps()
        logger.info("[SPOTIFY_VIS] Persisted Quick visualizer mode=%s", mode_id)
        coordinator = _takeover_coordinator(self)
        if coordinator is not None:
            # The active preset changed with the mode: the full-display preset toast shows it (M3b).
            self._announce_expanded_overlay_preset()
            coordinator.mode_activated()

    def _complete_quick_visualizer_preset_change(
        self,
        mode_id: str,
        *,
        expected_owner: Any,
        target: Any,
    ) -> None:
        """Persist only a fresh, fully visible same-owner preset activation."""

        owner = self._quick_visualizer_owner
        if (
            owner is not expected_owner
            or owner is None
            or owner.is_retired
            or str(mode_id) != str(target.mode)
            or owner.controller.mode_id != str(target.mode)
        ):
            logger.warning(
                "[VIS_PRESETS] Dropped stale Quick preset completion mode=%s target=%s",
                mode_id,
                getattr(target, "mode", None),
            )
            return
        settings = self.settings_manager
        if settings is None:
            raise RuntimeError("visualizer preset completion has no Settings authority")
        persist = getattr(
            settings,
            "replace_visualizer_runtime_preset_state",
            None,
        )
        if not callable(persist):
            raise RuntimeError(
                "Settings authority has no atomic visualizer preset persistence"
            )
        persist(target.visualizer_config, target.custom_presets)
        # Motion was rebased by the hidden activation transaction before its
        # first capture. Completion must not restart it at the authored pose.
        self._quick_view_orbit_pending = None
        # The manager's own top level (it assigns ``mode`` and the expanded intent into it) over the section's frozen
        # values (proposal 3): no copy of the section.
        self._widgets_config_snapshot["spotify_visualizer"] = {
            key: freeze(value) for key, value in target.visualizer_config.items()
        }
        self._finish_quick_visualizer_activation()
        logger.info(
            "[VIS_PRESETS] Persisted Quick preset mode=%s source=%s target=%s custom_cache_changed=%s",
            target.mode,
            target.source_index,
            target.target_index,
            target.custom_presets_changed,
        )
        self._announce_quick_visualizer_activation_to_takeover()

    def _route_quick_media_transport(self, source: QuickDisplayUnit, key: str) -> bool:
        """Route a shortcut to one live Media owner, regardless of focused screen.

        The focused display gets first refusal when it hosts Media; otherwise
        try other current units in display order.  Never fan a transport
        command out to multiple media controllers or retired generations.
        """
        if self._retired or source.is_retired or source not in self.displays:
            return False
        for unit in (source, *(unit for unit in self.displays if unit is not source)):
            if not unit.is_retired and unit.request_media_transport(key):
                return True
        return False

    def _connect_quick_runtime(
        self,
        unit: QuickDisplayUnit,
        *,
        startup_generation: int,
    ) -> None:
        """Connect one unit's explicit runtime events to product orchestration."""

        runtime = unit.runtime
        screen_index = int(unit.screen_index)
        # Qt retains callable slots separately from QObject wrapper lifetime.
        # These routes must not pin the Python display owner after destruction.
        unit_ref = weakref.ref(unit)

        def live_unit_route(callback, *args):
            active = unit_ref()
            if active is None or active.is_retired:
                return None
            return callback(active, *args)
        runtime.exit_requested.connect(self._on_exit_requested)
        runtime.previous_requested.connect(self.previous_requested.emit)
        runtime.next_requested.connect(self.next_requested.emit)
        runtime.cycle_transition_requested.connect(
            self.cycle_transition_requested.emit
        )
        runtime.view_orbit_rates_changed.connect(
            lambda *args, callback=self._set_quick_view_orbit_rates: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.view_framed_flight_rates_changed.connect(
            lambda *args, callback=self._set_quick_framed_flight_rates: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.view_orbit_requested.connect(
            lambda *args, callback=self._orbit_quick_visualizer_view: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.scene_controller.paused_resume_clicked.connect(lambda: live_unit_route(self._route_paused_click))
        runtime.scene_controller.overlay_control_clicked.connect(
            lambda control: live_unit_route(self._route_overlay_control, control))
        runtime.scene_controller.visualizer_preset_step_requested.connect(
            lambda direction: live_unit_route(
                lambda display, step: self._route_quick_visualizer_input(
                    display, self._cycle_quick_visualizer_preset, step), direction
            )
        )
        runtime.view_camera_reset_requested.connect(
            lambda *args, callback=self._reset_quick_visualizer_camera: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.view_auto_rotate_toggle_requested.connect(
            lambda *args, callback=self._toggle_quick_visualizer_auto_rotate: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.view_orbit_finished.connect(
            lambda *args, callback=self._persist_quick_visualizer_view: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.visualizer_move_started.connect(
            lambda *args, callback=self._start_quick_visualizer_move: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.visualizer_move_requested.connect(
            lambda *args, callback=self._move_quick_visualizer: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.visualizer_scale_requested.connect(
            lambda *args, callback=self._scale_quick_visualizer: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        runtime.visualizer_gesture_finished.connect(
            lambda *args, callback=self._finish_quick_visualizer_gesture: live_unit_route(
                lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
            )
        )
        # Held-right pan (plan 1B.13): the same press-scoped baseline and the live view pose's own save.
        for signal, callback in ((runtime.scene_pan_started, self._start_quick_scene_pan),
                                 (runtime.scene_pan_requested, self._pan_quick_visualizer_scene),
                                 (runtime.scene_pan_finished, self._finish_quick_visualizer_gesture)):
            signal.connect(
                lambda *args, callback=callback: live_unit_route(
                    lambda display, *values: self._route_quick_visualizer_input(display, callback, *values), *args
                )
            )
        self._configure_quick_visualizer_input_admission(unit)
        runtime.context_menu_requested.connect(
            lambda _position: live_unit_route(self._refresh_quick_context_menu)
        )
        # Exactly one product context menu globally: when this display's retained
        # menu becomes visible, retire any menu still open on another display.
        runtime.context_menu_model.visibilityChanged.connect(
            lambda visible: live_unit_route(self._enforce_single_quick_context_menu)
            if visible else None
        )
        runtime.pointer_moved.connect(self.pointer_moved.emit)
        runtime.play_pause_requested.connect(
            lambda: live_unit_route(self._route_space)
        )
        runtime.pause_toggle_requested.connect(
            lambda: live_unit_route(self._route_pause_key)
        )
        runtime.home_play_pause_requested.connect(
            lambda: live_unit_route(self._route_quick_media_transport, "play")
        )
        runtime.previous_track_requested.connect(
            lambda: live_unit_route(self._route_quick_media_transport, "previous")
        )
        runtime.next_track_requested.connect(
            lambda: live_unit_route(self._route_quick_media_transport, "next")
        )
        runtime.slider_volume_up_requested.connect(
            lambda: live_unit_route(lambda display: display.request_app_volume_step(+1))
        )
        runtime.slider_volume_down_requested.connect(
            lambda: live_unit_route(lambda display: display.request_app_volume_step(-1))
        )
        runtime.global_volume_up_requested.connect(
            lambda: live_unit_route(lambda display: display.request_system_volume_step(+0.05))
        )
        runtime.global_volume_down_requested.connect(
            lambda: live_unit_route(lambda display: display.request_system_volume_step(-0.05))
        )
        runtime.global_mute_toggle_requested.connect(
            lambda: live_unit_route(lambda display: display.request_system_mute_toggle())
        )
        runtime.layout_slot_load_requested.connect(self._load_layout_slot)
        runtime.layout_slot_save_requested.connect(self._save_layout_slot)
        runtime.custom_layout_edit_requested.connect(
            lambda: live_unit_route(self._start_quick_custom_layout_from_shortcut)
        )
        runtime.custom_layout_save_requested.connect(
            self._save_quick_custom_layout
        )
        runtime.custom_layout_cancel_requested.connect(
            self.cancel_custom_layout_session
        )
        runtime.custom_layout_undo_requested.connect(
            self._quick_custom_layout_owner.undo_last_change
        )
        runtime.scene_controller.jedi_mode_requested.connect(
            self.jedi_mode_requested.emit
        )
        runtime.scene_controller.hover_edit_glyph_requested.connect(
            lambda action, widget_id: live_unit_route(
                self._route_hover_edit_glyph, str(action), str(widget_id)
            )
        )
        runtime.scene_controller.visualizer_transfer_hover_changed.connect(
            lambda action, hovered: live_unit_route(
                self._route_hover_transfer_preparation, str(action), bool(hovered)
            )
        )
        runtime.scene_controller.visualizer_expand_requested.connect(
            lambda expand: live_unit_route(
                lambda display, value: self._route_quick_visualizer_input(
                    display, self._route_quick_visualizer_expand_glyph, display, value),
                bool(expand),
            )
        )
        runtime.scene_controller.visualizer_expand_to_side_requested.connect(
            lambda side: live_unit_route(
                lambda display, value: self._route_quick_visualizer_input(
                    display, self._route_quick_visualizer_expand_to_side, display, value),
                int(side),
            )
        )
        runtime.visualizer_expand_toggle_requested.connect(
            lambda: live_unit_route(
                lambda display: self._route_quick_visualizer_input(
                    display, self._toggle_quick_visualizer_expansion_from_key, display),
            )
        )
        runtime.scene_controller.visualizer_overlay_transport_requested.connect(
            lambda key: live_unit_route(
                lambda display, value: self._route_quick_visualizer_input(
                    display, self._route_expanded_overlay_transport, display, value),
                str(key),
            )
        )
        runtime.scene_controller.visualizer_overlay_seek_requested.connect(
            lambda fraction: live_unit_route(
                lambda display, value: self._route_quick_visualizer_input(
                    display, self._route_expanded_overlay_seek, display, value),
                float(fraction),
            )
        )
        runtime.scene_controller.custom_layout_visualizer_orbit_requested.connect(
            self._orbit_quick_visualizer_view_from_edit_drag
        )
        runtime.scene_controller.custom_layout_visualizer_orbit_finished.connect(
            self._persist_quick_visualizer_view
        )
        runtime.scene_controller.custom_layout_visualizer_geometry_changed.connect(
            self._refresh_quick_visualizer_edit_content_envelope
        )
        runtime.scene_controller.custom_layout_selection_changed.connect(
            self._refresh_quick_visualizer_edit_content_envelope
        )
        runtime.transition_finalized.connect(
            lambda completion: live_unit_route(self._on_quick_transition_finalized, completion)
        )
        runtime.readiness_changed.connect(
            lambda readiness, generation=startup_generation: live_unit_route(
                self._on_quick_readiness_changed, readiness, generation
            )
        )
        runtime.display_identity_changed.connect(
            lambda _identity: live_unit_route(lambda display: display.reanchor_for_current_bounds())
        )
        runtime.topology_loss_detected.connect(
            lambda _loss: self._schedule_monitor_reconcile("quick_binding_loss")
        )
        runtime.retirement_completed.connect(
            lambda _generation, idx=screen_index: self._on_quick_runtime_retired(idx)
        )
        self._quick_readiness_by_screen[screen_index] = runtime.scene_readiness

    def _commit_quick_custom_layout_config_snapshot(
        self, widgets: Mapping[str, object]
    ) -> None:
        """Advance retained widget-config truth after an in-generation Edit Save."""

        if self._retired:
            raise RuntimeError("cannot commit CUSTOM config into a retired manager")
        if not isinstance(widgets, Mapping):
            raise TypeError("CUSTOM live config commit requires a mapping")
        self._widgets_config_snapshot = deepcopy(dict(widgets))

    def _commit_quick_visualizer_presence(self, enabled: bool) -> bool:
        """Reconcile the single Visualizer owner without replacing DisplayManager.

        CUSTOM Edit disable retires the current logical and retained owner before
        dropping either ownership reference. A failed retirement stays attached
        for the runtime destruction barrier to retry.
        """

        if self._retired:
            return False
        if bool(enabled):
            return self._quick_visualizer_owner is not None
        retired = _visualizer_host_binding(self).retire()
        if retired is None:
            return True
        if not retired:
            return False
        return self._quick_visualizer_owner is None

    def _request_custom_layout_runtime_reload(self, request_kind: str) -> None:
        """Publish one manager-identity-fenced runtime layout reload request."""

        generation = self._runtime_generation
        self.custom_layout_reload_requested.emit(
            str(request_kind),
            int(generation) if generation is not None else -1,
            int(id(self)),
        )

    def _set_quick_authored_layout_enabled(
        self,
        enabled: bool,
        *,
        restore_base: bool = True,
    ) -> None:
        """Switch the authored stacking/adjacency subsystem at an event edge.

        CUSTOM is global. This is the single manager-level switch used by the
        live edit transaction and layout-slot reload path; persisted/effective
        CUSTOM is also enforced independently by each presenter's construction
        snapshot. There is no timer, polling loop or render-cadence owner here.
        """

        target = bool(enabled)
        owner = self._quick_visualizer_owner
        ordinary_runtime = getattr(owner, "ordinary_presentation_runtime", None)
        visualizer_unit = self._quick_visualizer_unit
        if ordinary_runtime is not None:
            visualizer_unit = next((unit for unit in self._live_quick_units() if unit.runtime is ordinary_runtime), None)
        for unit in tuple(self.displays):
            if not isinstance(unit, QuickDisplayUnit) or unit.is_retired:
                continue
            if not target:
                # Make dormant mean dormant: detach the stronger ordinary
                # relationship snapshot as well as disabling generic packing.
                # Cancel/recreation reinstalls it from current retained state.
                unit.presenter.set_layout_observer(None)
                unit.presenter.set_external_stack_obstacles(None, reflow=False)
            # On re-enable, defer the chosen Visualizer display's reflow until
            # its stronger Media+Visualizer obstacle snapshot is restored.
            unit.presenter.set_authored_layout_enabled(
                target,
                restore_base=restore_base,
                reflow=target and unit is not visualizer_unit,
            )

        if not target:
            # Slot transactions may explicitly restore authored geometry. Live
            # Edit instead freezes the currently visible placement before the
            # session captures it; detaching adjacency must not move the card.
            if restore_base:
                _visualizer_host_binding(self).project_base_authored_origin()
            return

        if owner is None or visualizer_unit is None or visualizer_unit.is_retired:
            return
        if not _visualizer_host_binding(self).install_authored_layout(
            visualizer_unit,
            owner,
            install_observer=True,
        ):
            # No ordinary adjacency applies (for example persisted CUSTOM). If
            # the presenter is otherwise eligible, allow its generic pack once.
            visualizer_unit.presenter.set_authored_layout_enabled(
                True,
                restore_base=False,
                reflow=True,
            )

    def _authored_layout_allowed_by_settings(self) -> bool:
        """Return whether the persisted/effective widgets map is non-CUSTOM."""

        settings = self.settings_manager
        if settings is None:
            return True
        try:
            widgets = settings.get_widgets_map()
        except Exception:
            logger.warning(
                "[CUSTOM_LAYOUT] Failed to inspect persisted layout mode",
                exc_info=True,
            )
            return False
        from rendering.widget_descriptors import is_global_custom_layout_mode_selected

        return not is_global_custom_layout_mode_selected(widgets)

    def _route_hover_transfer_preparation(self, source: QuickDisplayUnit, action: str, hovered: bool) -> bool:
        """The hover transfer arrow's edges (1C.2): entering prepares the display its click moves the Visualizer to,
        leaving releases it. While its own click runs (the Edit session it opens retires the hover chrome, whose leave
        then arrives), the preparation is kept for the hop that adopts it."""
        owner = self._quick_custom_layout_owner
        if owner is None or self._retired:
            return False
        if not hovered:
            if getattr(self, "_hover_transfer_click_active", False):
                return False
            return owner.release_visualizer_display_preparation()
        if (source.is_retired or source not in self.displays or source is not self._quick_visualizer_unit
                or _takeover_blocks_layout(self) or owner.is_active):
            return False
        direction = action.removeprefix("transfer_")
        return owner.prepare_visualizer_display_transfer(source, direction)

    def _route_hover_edit_glyph(
        self, source: QuickDisplayUnit, action: str, widget_id: str
    ) -> bool:
        """One Interaction/Ctrl click -> existing global Edit -> existing model action.

        The source QML draws chrome only; CUSTOM owns selection, permission,
        working geometry, undo and persistence. All identities are revalidated
        after admission, never carried as stale row indices between generations.
        """
        if (
            self._retired or source.is_retired or source not in self.displays
            or action not in {"close", "restore", "rotate", "lock", "studio", "transfer_left", "transfer_right"}
        ):
            return False
        if (widget_id == "spotify_visualizer" and action not in {"studio", "rotate"}
                and _takeover_blocks_layout(self)):
            return False
        scene = source.runtime.scene_controller
        state = getattr(scene, "_input_state", None)
        if (
            state is None or not state.admission_open or state.exiting
            or state.context_menu_active
            or not (state.interaction_mode_enabled or state.ctrl_held)
            or not state.always_show_glyphs
        ):
            return False
        if action == "studio":
            # A Studio is a separate Settings-owned lifetime, not a CUSTOM Edit
            # operation. Hand off primitive camera values while the live owner
            # exists, then use the established deferred full teardown path.
            visualizer = self._quick_visualizer_owner
            if (widget_id != "spotify_visualizer" or source is not self._quick_visualizer_unit
                    or visualizer is None or visualizer.is_retired or not visualizer.is_started):
                return False
            mode = str(visualizer.controller.mode_id)
            from ui.studio.registry import has_studio
            if not has_studio(mode):
                return False
            from core.authored_clock import authored_now
            from core.settings.framed_camera import spec_for_mode
            from widgets.spotify_visualizer.view_orbit import (view_pose_values, FramedFlightMotion,
                                                                framed_flight_position)
            from ui.settings_launch_targets import make_studio_launch_target

            state = visualizer.controller.presentation_state
            now = authored_now()
            values = view_pose_values(state, mode, now)
            spec = spec_for_mode(mode)
            if spec is not None:
                position_key = spec.key("camera_position")
                motion = getattr(state, "_view_framed_flight_motion", None)
                position = (framed_flight_position(motion, now)
                            if isinstance(motion, FramedFlightMotion) and motion.mode_id == mode
                            else getattr(state, "_" + position_key))
                values[position_key] = list(position)
                values[spec.key("camera_fov")] = getattr(state, "_" + spec.key("camera_fov"))
            # No QtWidgets imports: the engine resolves Settings/Studio only
            # after retiring this entire QQuickWindow generation.
            target = make_studio_launch_target(mode, values)
            logger.info("[STUDIO] Live glyph accepted mode=%s camera_keys=%s; requesting Settings teardown",
                        mode, tuple(sorted(values)))
            self.settings_target_requested.emit(target)
            return True
        if action == "rotate" and widget_id == "spotify_visualizer" and _takeover_blocks_layout(self):
            if source is not self._quick_visualizer_unit:
                return False
            visualizer = self._quick_visualizer_owner
            if (visualizer is None or visualizer.is_retired or not visualizer.is_started
                    or not visualizer.controller.presentation_policy.content_rotation_capable):
                return False
            coordinator = _takeover_coordinator(self)
            from core.expanded_visualizer_takeover import Phase
            if coordinator is None or coordinator.phase is not Phase.EXPANDED:
                return False
            layout = self._quick_custom_layout_owner
            # Outside Edit (plan 1D.7, operator 13-14 Nov: Rotate never drops the user into Edit) the turn is
            # committed at once: Fullscreen Edit's own card turn and Save, opened and closed inside this one call, so
            # no event-loop turn (and no frame) ever sees its chrome. Inside Edit it stays Edit's draft step.
            was_editing = layout.is_editing
            if not was_editing and not layout.visualizer_activation_idle:
                return False    # Save could not commit during an activation, and the click must not strand Edit
            if not self._start_quick_custom_layout_session(source):
                return False
            rotated = False
            if layout.is_fullscreen:
                from rendering.quick.fullscreen_overlay_edit import is_card_item
                model = source.runtime.scene_controller.custom_layout_overlay.model
                row = next((index for index, item in enumerate(model._items) if is_card_item(item)), -1)
                rotated = row >= 0 and bool(model.rotateContent(row))
            if was_editing:
                return rotated
            if rotated and self._save_quick_custom_layout():
                return True
            if layout.is_editing:
                self.cancel_custom_layout_session()
            return False
        if action == "rotate" and not self._quick_custom_layout_owner.is_editing:
            return self._rotate_quick_visualizer_outside_edit(source, widget_id)
        owner = self._quick_custom_layout_owner
        transfer_direction = action.removeprefix("transfer_") if action.startswith("transfer_") else None
        if transfer_direction is not None:
            if widget_id != "spotify_visualizer" or source is not self._quick_visualizer_unit:
                return False
            options = owner.visualizer_display_transfer_options(source)
            if not options[0 if transfer_direction == "left" else 1]:
                return False
            # The click's own Edit session retires the hover chrome; the arrow's leave must not release the display it
            # prepared before the hop adopts it (1C.2). A click that does not move releases it.
            self._hover_transfer_click_active = True
            try:
                moved = self._route_hover_edit_action(source, action, widget_id, transfer_direction)
            finally:
                self._hover_transfer_click_active = False
            if not moved:
                owner.release_visualizer_display_preparation()
            return moved
        return self._route_hover_edit_action(source, action, widget_id, None)

    def _route_hover_edit_action(
        self, source: QuickDisplayUnit, action: str, widget_id: str, transfer_direction: str | None
    ) -> bool:
        """``_route_hover_edit_glyph``'s Edit part: open (or join) the one Edit session and run the model action."""
        owner = self._quick_custom_layout_owner
        scene = source.runtime.scene_controller
        # Edit already open on this display (a request from a display it does not edit opens a new session there).
        was_editing = _edit_open_on(self, source)
        if not self._start_quick_custom_layout_session(source):
            return False
        session = owner.session
        binding = next(
            (entry for entry in owner._bindings.values() if entry.unit is source),
            None,
        )
        target = next(
            (item for item in session.items()
             if binding is not None
             and item.current_display_identity == binding.identity
             and item.source_key.widget_id == widget_id
             and item.current_enabled and not item.removed
             and not item.profile_parked),
            None,
        ) if session is not None else None
        if target is None:
            if not was_editing:
                self.cancel_custom_layout_session()
            return False
        if action == "restore" and not target.size_reset_capable:
            return False
        if action == "rotate" and not target.content_rotation_capable:
            return False
        if action == "lock":
            scene_item = scene.ordinary_widget_host.presentation_for_model_identity(widget_id)
            if scene_item is None or not scene_item.is_qt_alive:
                return False
            roles = scene_item.item.property("customEditableChildRoles")
            if hasattr(roles, "toVariant"):
                roles = roles.toVariant()
            if not isinstance(roles, (list, tuple)) or not roles:
                return False
        if session.selected_item() is not target:
            session.select_item(target)
        model = source.runtime.scene_controller.custom_layout_overlay.model
        row = next(
            (index for index, item in enumerate(model._items) if item is target),
            -1,
        )
        if row < 0:
            if not was_editing:
                self.cancel_custom_layout_session()
            return False
        if action == "close":
            model.closeItem(row)
            return True
        if action == "restore":
            return bool(model.restoreSize(row))
        if action == "rotate":
            return bool(model.rotateContent(row))
        if transfer_direction is not None:
            try:
                moved = bool(model.transferItem(row, transfer_direction))
            except Exception:
                if not was_editing:
                    self.cancel_custom_layout_session()
                raise
            if not moved and not was_editing:
                self.cancel_custom_layout_session()
            return moved
        model.requestToggleChildEditLockForWidget(widget_id)
        return True

    def _start_quick_custom_layout_from_shortcut(
        self, unit: QuickDisplayUnit
    ) -> bool:
        """Dismiss the first right-click menu, then enter the existing Edit owner."""

        try:
            unit.runtime.context_menu_model.dismiss()
        except RuntimeError:
            pass
        from rendering.runtime_input import suppress_runtime_pointer_input

        # The second right-click release belongs to the shortcut, not to the
        # freshly exposed widget scene underneath the dismissed menu.
        suppress_runtime_pointer_input(700, reason="double_right_edit")
        return self._start_quick_custom_layout_session(unit)

    def _start_quick_custom_layout_session(self, unit: QuickDisplayUnit | None = None) -> bool:
        """Enter CUSTOM edit mode from ``unit`` (the display the request came from) with authored layout dormant.

        Edit edits the display it was entered on (operator, 11 Nov; plan 1B.1). With no expanded Visualizer that is
        every display (one global Edit, from whichever display it was entered). With a resting expanded view, Edit
        entered on the view's display is Fullscreen Edit (its overlays, M3c), and Edit entered on another display is
        an ordinary Edit of every display but the view's, which stays expanded and running outside the session.
        ``unit`` None (no entry display named) is treated as the view's display. A request from a display the open
        session does not edit moves Edit there when the session holds nothing to lose; otherwise it waits for that
        session's own Save or Cancel (never discarded or saved implicitly).
        """

        if self._layout_edit_refused():
            # No Edit while paused or with the displays off (operator, 14 Dec; Pause_Controls_and_Hidden_Work.md
            # decision 2): the pause closes Edit (``_close_edit_for_pause``), and the menus offer no Edit row.
            logger.info("[CUSTOM_LAYOUT] Edit refused: %s", "paused" if self._pause_state.paused else "displays off")
            return False
        layout = self._quick_custom_layout_owner
        if layout.is_direct:
            self._finish_quick_visualizer_gesture()
        if layout.is_active:
            if unit is None or layout.edits_display(unit):
                return True
            if layout.unsaved_changes:
                logger.info("[CUSTOM_LAYOUT] Edit request from screen=%s waits: the open Edit edits another display "
                            "and has unsaved changes (Save or Cancel first)", getattr(unit, "screen_index", None))
                return False
            # Nothing to lose: end the open session through its own Cancel, then enter Edit on this display.
            if not self.cancel_custom_layout_session() or layout.is_active:
                return False
        # Wait for a cross-display handoff to settle so the session captures the correct retained display.
        # A resting expansion still admits Fullscreen Edit or an ordinary Edit beside it.
        coordinator = _takeover_coordinator(self)
        if coordinator is not None and coordinator.display_move_pending:
            return False
        excluded: tuple[QuickDisplayUnit, ...] = ()
        if coordinator is not None:
            coordinator.edit_entered(on_view_display=unit is None or unit is self._quick_visualizer_unit)
            if coordinator.fullscreen_edit:
                return self._start_fullscreen_overlay_edit()
            if coordinator.edit_elsewhere and self._quick_visualizer_unit is not None:
                excluded = (self._quick_visualizer_unit,)
        # Quiesce placement callbacks before capture, preserving the visible
        # stacked/Media-relative rectangles as the initial edit geometry.
        self._set_quick_authored_layout_enabled(False, restore_base=False)
        try:
            started = (self._quick_custom_layout_owner.start(excluded_units=excluded) if excluded
                       else self._quick_custom_layout_owner.start())
        except Exception:
            if self._authored_layout_allowed_by_settings():
                self._set_quick_authored_layout_enabled(True, restore_base=False)
            _takeover_edit_exited(self, saved=False)
            raise
        if not started:
            if self._authored_layout_allowed_by_settings():
                self._set_quick_authored_layout_enabled(True, restore_base=False)
            _takeover_edit_exited(self, saved=False)
            return False
        self._refresh_quick_visualizer_edit_content_envelope()
        self._refresh_all_quick_context_menus()
        return True

    def _start_fullscreen_overlay_edit(self) -> bool:
        """Open Fullscreen Edit on the expanded display's overlays (the owner's one session, overlays only).

        Nothing on the ordinary layout is quiesced or captured: no ordinary widget, Visualizer item or other display
        joins the session, so the ordinary layout and CUSTOM stay exactly as they are (other displays keep running
        without Edit chrome; their layout is edited from an ordinary Edit, after collapsing).
        """

        from core.settings.fullscreen_overlays import normalize_fullscreen_overlays

        unit = self._quick_visualizer_unit
        committed = normalize_fullscreen_overlays(self._visualizer_setting("fullscreen_overlays"))
        try:
            started = bool(unit is not None and not unit.is_retired
                           and self._quick_custom_layout_owner.start_fullscreen(unit, committed))
        except Exception:
            _takeover_edit_exited(self, saved=False)
            raise
        if not started:
            _takeover_edit_exited(self, saved=False)
            return False
        self._refresh_all_quick_context_menus()
        return True

    def _fullscreen_edit_holds_draft(self, what: str) -> bool:
        """Fullscreen Edit's unsaved draft is never discarded or saved implicitly: ``what`` waits for Save/Cancel."""

        if not _fullscreen_draft_pending(self):
            return False
        logger.info("[EXPANDED_VIS] %s refused: Fullscreen Edit has unsaved changes (Save or Cancel first)", what)
        return True

    def _end_fullscreen_overlay_edit(self) -> None:
        """The takeover's forced end of Fullscreen Edit (its view cannot stay expanded): Cancel, nothing saved."""

        if _fullscreen_edit_open(self):
            logger.warning("[EXPANDED_VIS] Fullscreen Edit cancelled with its view (the mode is no longer capable)")
            self.cancel_custom_layout_session()

    def _save_quick_custom_layout(self) -> bool:
        fullscreen = _fullscreen_edit_open(self)
        saved = self._quick_custom_layout_owner.save()
        if saved:
            # A geometry-only Save stays in this generation. Keep authored
            # placement dormant now that persisted CUSTOM owns the geometry.
            self._refresh_all_quick_context_menus()
            self._refresh_quick_visualizer_edit_content_envelope()
            _takeover_edit_exited(self, saved=True)
            if fullscreen:
                # The overlays show the committed value (the draft just saved).
                self._publish_expanded_overlays()
        return saved

    def cancel_custom_layout_session(self, *, closing: bool = False) -> bool:
        """Cancel CUSTOM and restore authored layout only when globally eligible. ``closing``: the pause's close
        (``_close_edit_for_pause``; ``QuickCustomLayoutOwner.cancel``)."""

        fullscreen = _fullscreen_edit_open(self)
        cancelled = self._quick_custom_layout_owner.cancel(closing=closing)
        if cancelled:
            # Fullscreen Edit never quiesced the authored layout, so there is nothing to restore there.
            if not fullscreen and self._authored_layout_allowed_by_settings():
                self._set_quick_authored_layout_enabled(True, restore_base=False)
            self._refresh_all_quick_context_menus()
            self._refresh_quick_visualizer_edit_content_envelope()
            _takeover_edit_exited(self, saved=False)
            if fullscreen:
                # The overlays return to the committed value (the pre-Edit geometry, exactly).
                self._publish_expanded_overlays()
        return cancelled

    def _layout_edit_refused(self) -> bool:
        """No Edit or direct Visualizer gesture while paused (any reason) or with the displays off."""
        return self._widget_work_held()

    def _close_edit_for_pause(self, what: str) -> None:
        """A pause or the displays going off cancels an open Edit or direct gesture before the Visualizer parks
        (operator, 14 Dec: "the pause cancelling edit"; Pause_Controls_and_Hidden_Work.md decision 2): its own Cancel,
        nothing saved (Fullscreen Edit's draft included), also during a Visualizer activation, which the park ends
        (``QuickCustomLayoutOwner.cancel(closing=True)``)."""
        if self._retired or not self._quick_custom_layout_owner.is_active:
            return
        if self.cancel_custom_layout_session(closing=True):
            logger.info("[CUSTOM_LAYOUT] Edit cancelled: %s", what)
        else:
            logger.warning("[CUSTOM_LAYOUT] Edit could not be cancelled: %s", what)

    def _save_layout_slot(self, slot_id: str) -> bool:
        """Persist one source-free layout slot through SettingsManager."""

        settings = self.settings_manager
        if settings is None:
            return False
        if _fullscreen_edit_open(self):
            # A slot holds the ordinary layout, which Fullscreen Edit does not edit (and its Save would save the
            # overlays' draft implicitly).
            logger.info("[LAYOUT_SLOT] Slot save refused during Fullscreen Edit: %s", slot_id)
            return False
        custom_save_completed = False
        try:
            if self._quick_custom_layout_owner.is_active:
                if not self._quick_custom_layout_owner.save(
                    defer_topology_reconciliation=True
                ):
                    return False
                custom_save_completed = True
            from core.settings.layout_slots import save_layout_slot

            widgets_map = save_layout_slot(settings.get_widgets_map(), slot_id)
            if widgets_map is None:
                logger.info(
                    "[LAYOUT_SLOT] Ignored invalid Quick layout slot save: %s",
                    slot_id,
                )
                return False
            settings.set_widgets_map(widgets_map, emit_change=False)
            settings.save()
            logger.info("[LAYOUT_SLOT] Saved Quick layout slot %s", slot_id)
            return True
        except Exception:
            logger.error(
                "[LAYOUT_SLOT] Quick layout slot save failed: %s",
                slot_id,
                exc_info=True,
            )
            return False
        finally:
            if custom_save_completed:
                topology_reason = (
                    self._quick_custom_layout_owner.take_deferred_topology_reconciliation()
                )
                if topology_reason is not None:
                    logger.info(
                        "[LAYOUT_SLOT] Reconcile persisted CUSTOM topology after slot attempt reason=%s",
                        topology_reason,
                    )
                    self._request_custom_layout_runtime_reload("save_continue")

    def _load_layout_slot(self, slot_id: str) -> bool:
        """Apply one saved layout slot and request a fenced runtime rebuild."""

        settings = self.settings_manager
        if settings is None:
            return False
        if _fullscreen_edit_open(self):
            # A slot load rebuilds the runtime and would discard Fullscreen Edit's draft implicitly.
            logger.info("[LAYOUT_SLOT] Slot load refused during Fullscreen Edit: %s", slot_id)
            return False
        try:
            from core.settings.layout_slots import apply_layout_slot

            widgets_map = apply_layout_slot(settings.get_widgets_map(), slot_id)
            if widgets_map is None:
                logger.info(
                    "[LAYOUT_SLOT] Empty or invalid Quick layout slot load: %s",
                    slot_id,
                )
                return False

            # Number-key slot loading is a third CUSTOM entry path. Quiesce the
            # authored subsystem before ending any live edit transaction and
            # before the fenced runtime rebuild, regardless of whether this
            # particular slot resolves to authored or CUSTOM. The replacement
            # generation derives the exact target mode from the applied map.
            self._set_quick_authored_layout_enabled(False, restore_base=True)
            if self._quick_custom_layout_owner.is_active:
                self._quick_custom_layout_owner.cancel()
            settings.set_widgets_map(widgets_map, emit_change=False)
            settings.save()
            logger.info("[LAYOUT_SLOT] Loaded Quick layout slot %s", slot_id)
            self._request_custom_layout_runtime_reload("slot_load")
            return True
        except Exception:
            logger.error(
                "[LAYOUT_SLOT] Quick layout slot load failed: %s",
                slot_id,
                exc_info=True,
            )
            return False

    def _on_quick_readiness_changed(
        self,
        unit: QuickDisplayUnit,
        readiness: object,
        startup_generation: int,
    ) -> None:
        if not isinstance(readiness, QuickSceneReadiness):
            raise TypeError("Quick runtime emitted invalid readiness state")
        if (
            startup_generation != self._display_startup_generation
            or unit not in self.displays
            or readiness.runtime_generation != self._runtime_generation
            or readiness.screen_index != unit.screen_index
        ):
            return
        self._quick_readiness_by_screen[unit.screen_index] = readiness
        if readiness.error is not None or readiness.scene_graph_invalidated:
            # Windows took the display away: its window's scene ends with it and the topology pass rebuilds.
            lost = readiness.error is None and getattr(unit.runtime, "binding_loss", None) is not None
            logger.log(
                logging.INFO if lost else logging.ERROR,
                "[DISPLAY] %s screen=%s state=%s",
                "Display lost; its scene ended" if lost else "Quick readiness failed",
                unit.screen_index,
                readiness.as_dict(),
            )
            # A failed display cannot present this generation; its siblings'
            # first-frame and reveal gates stop waiting for it.
            self._startup_failed_screens.add(int(unit.screen_index))
            self._evaluate_authoritative_first_frames()
            self._evaluate_startup_reveal()
            return
        if readiness.qml_root_created and readiness.admission_open:
            self._mark_display_startup_ready(unit, startup_generation)
        if self._startup_reveal_admits(unit.screen_index, readiness):
            self._mark_startup_reveal_ready(unit.screen_index)

    def _on_quick_runtime_retired(self, screen_index: int) -> None:
        self._retiring_quick_units.pop(int(screen_index), None)
        if self._retiring_quick_units:
            return
        self._quick_ctrl_coordinator.reset()
        if self._retire_manager_when_quick_complete:
            self.deleteLater()

    def _begin_quick_unit_retirement(self, unit: QuickDisplayUnit) -> bool:
        """Retain one unit until its asynchronous runtime retirement completes."""

        screen_index = int(unit.screen_index)
        existing = self._retiring_quick_units.get(screen_index)
        if existing is not None and existing is not unit:
            raise RuntimeError(
                f"screen {screen_index} already has a retiring Quick display unit"
            )
        self._retiring_quick_units[screen_index] = unit
        try:
            started = unit.retire()
        except Exception:
            if not unit.is_retired:
                self._retiring_quick_units.pop(screen_index, None)
            raise
        if not started and not unit.is_retired:
            self._retiring_quick_units.pop(screen_index, None)
            raise RuntimeError(
                f"Quick display unit retirement did not start for screen {screen_index}"
            )
        return started
    
    @property
    def display_power_on(self) -> bool:
        return self._display_power_on

    def set_display_power(self, on: bool, *, generation: int = 0) -> int:
        """Apply the console display power edge to this generation's per-frame consumers.

        The engine's ``core.display_power`` authority is the only caller. Each
        live Quick runtime snaps an in-flight transition to its destination and
        suspends transition frames; the Visualizer owner parks and ends its
        session (6B-1), renewed at the return unless a pause still holds it
        (``QuickDisplayVisualizerOwner.set_display_power``); the widgets' work
        stops as under a pause (``_project_widget_work_held``). Topology stays
        with the monitor reconciler: this neither hides, rebinds nor rebuilds
        anything, and a unit or owner built while off inherits the state.
        Returns how many consumers changed.
        """

        on = bool(on)
        generation = int(generation)
        if generation < self._display_power_generation:
            logger.info("[DISPLAY_POWER] Stale edge ignored on=%s generation=%d applied=%d",
                        on, generation, self._display_power_generation)
            return 0
        self._display_power_generation = generation
        self._display_power_on = on
        if self._retired:
            return 0
        if not on:
            self._close_edit_for_pause("displays off")       # before the park, as a pause's
        self._project_hover_edit_held()
        changed = 0
        for unit in tuple(self.displays):
            if not isinstance(unit, QuickDisplayUnit) or unit.is_retired:
                continue
            try:
                changed += int(bool(unit.runtime.set_display_power(on)))
            except Exception:
                logger.exception("[DISPLAY_POWER] Display runtime power edge failed screen=%s",
                                 unit.screen_index)
        owner = self._quick_visualizer_owner
        if owner is not None:
            try:
                changed += int(bool(owner.set_display_power(on)))
            except Exception:
                logger.exception("[DISPLAY_POWER] Visualizer power edge failed")
        self._project_widget_work_held()    # after the runtimes: a provider's catch-up may start a fade
        self._sync_paused_move()        # dark displays get no burn-in moves (decision 16)
        try:
            self._refresh_all_quick_context_menus()     # no Edit while dark: the menus' Edit row
        except Exception:
            logger.exception("[DISPLAY_POWER] Context menu refresh failed on=%s", on)
        logger.info("[DISPLAY_POWER] Displays %s applied generation=%d consumers_changed=%d",
                    "ON" if on else "OFF", generation, changed)
        return changed

    def set_settings_session_lowered(self, lowered: bool) -> int:
        """Move every display window kept on top out of the topmost band for an open Settings session, or back at its
        close (R-279, ``QuickDisplayWindow.set_settings_session_lowered``). The session is interactive: Settings, the
        Studio and what they open in other programs (Gmail's Authorize browser, the About links, Explorer) come over
        the paused displays, and at the close the saver covers everything again. A repeated edge changes nothing.
        Returns how many windows moved."""
        lowered = bool(lowered)
        if lowered == self._settings_session_lowered:
            return 0
        self._settings_session_lowered = lowered
        moved = 0
        for unit in list(getattr(self, "displays", ()) or ()):
            window = getattr(getattr(unit, "runtime", None), "window", None)
            setter = getattr(window, "set_settings_session_lowered", None)
            if not callable(setter):
                continue
            try:
                moved += bool(setter(lowered))
            except Exception:
                logger.exception("[SETTINGS_SESSION] Display window band edge failed lowered=%s", lowered)
        logger.info("[SETTINGS_SESSION] Display windows %s the topmost band moved=%d",
                    "left" if lowered else "returned to", moved)
        return moved

    def _widget_work_held(self) -> bool:
        """Paused (any reason) or the displays off: one rule (``PauseState.work_held``), from what this generation has
        applied."""
        return bool(self._pause_state.paused) or not self._display_power_on

    def _project_widget_work_held(self) -> None:
        """Every live display's draw-only widget work and provider cadences stop, or catch up once, at an edge of
        ``_widget_work_held``; an unchanged answer writes nothing (``QuickSceneController`` keeps it)."""
        held = self._widget_work_held()
        for unit in self._live_quick_units():
            setter = getattr(unit.runtime.scene_controller, "set_ordinary_widgets_held", None)
            if callable(setter):
                try:
                    setter(held)
                except Exception:
                    logger.exception("[PAUSE] Widget work edge failed screen=%s held=%s", unit.screen_index, held)

    def attach_pause_owner(self, owner: object) -> None:
        """The pause owner binding this generation hands itself over, for the manual resume (``_route_space``)."""
        self._pause_owner = owner

    def _paused_click_resumes(self) -> bool:
        """Clicking PAUSED resumes while a user or AUTO-PAUSE reason holds and the Settings session's does not (the
        session's pause is never resumed by hand; Pause_Controls_and_Hidden_Work.md, decision 17)."""
        reasons = self._pause_state.reasons
        return (not self._retired and PAUSE_SETTINGS_SESSION not in reasons
                and any(reason in reasons for reason in MANUAL_RESUME_REASONS))

    def _project_paused_resumable(self) -> None:
        """Tells the live displays when whether a click resumes changes (a display built later reads it in its PAUSED
        look's apply); a display power edge or an unchanged answer writes nothing."""
        resumable = self._paused_click_resumes()
        if resumable == self._paused_resumable:
            return
        self._paused_resumable = resumable
        for unit in self._live_quick_units():
            setter = getattr(unit.runtime.scene_controller, "set_paused_resumable", None)
            if callable(setter):
                try:
                    setter(resumable)
                except Exception:
                    logger.debug("[PAUSE] Resumable projection failed screen=%s", unit.screen_index, exc_info=True)

    def _project_paused_shield(self) -> None:
        """No click or wheel passes through PAUSED while any pause reason holds (decision 17); it ends with the pause,
        not with the overlay's fade."""
        paused = bool(self._pause_state.paused)
        for unit in self._live_quick_units():
            setter = getattr(unit.runtime.scene_controller, "set_paused_shield", None)
            if callable(setter):
                try:
                    setter(paused)
                except Exception:
                    logger.exception("[PAUSE] Shield projection failed screen=%s", unit.screen_index)

    def _route_paused_click(self, display: object) -> None:
        """A click on PAUSED: the one manual resume, like Space, only while a click resumes (a late click after the
        Settings session took over, or after the pause ended, changes nothing)."""
        del display
        owner = getattr(self, "_pause_owner", None)
        if owner is not None and self._paused_click_resumes() and owner.manually_resumable:
            from rendering.runtime_input import suppress_runtime_pointer_input

            logger.info("[PAUSE] PAUSED clicked: manual resume")
            owner.manual_resume()
            suppress_runtime_pointer_input(700, reason="paused_click")     # a double click's second press opens nothing

    def _route_overlay_control(self, display: object, control: str) -> None:
        """An overlay control glyph's click (Pause_Controls_and_Hidden_Work decision 7). Settings and Exit are the
        context menu's own routes, its checks and pointer guard included. Pause toggles the ``user`` reason: while a click
        resumes (PAUSED's own answer, which the glyph shows as Resume) it is the one manual resume, otherwise it adds
        ``user``. Minimize asks the engine to hide the displays to the tray; it is parked, drawn by no product
        (``Docs/Future_Work/Minimize_Options.md``), so the set check refuses it. A glyph the product does not draw, or a
        late click after the Settings session took over, changes nothing."""
        from rendering.quick.overlay_controls import EXIT, MINIMIZE, PAUSE, SETTINGS, controls_for_role

        control = str(control or "")
        if (self._retired or PAUSE_SETTINGS_SESSION in self._pause_state.reasons
                or control not in controls_for_role(self._quick_window_policy().role)):
            return
        if control in (SETTINGS, EXIT):
            self._handle_quick_context_action(display, control, "")
            return
        from rendering.runtime_input import suppress_runtime_pointer_input

        suppress_runtime_pointer_input(700, reason="overlay_control")   # a widget beneath never opens on this click
        if control == MINIMIZE:
            logger.info("[PAUSE] Minimize glyph clicked")
            self.minimize_requested.emit()
            return
        if control == PAUSE:
            self._toggle_user_pause("Pause glyph clicked")

    def _route_pause_key(self, _display: object) -> None:
        """P: the Pause glyph's toggle on every product, whether or not it draws the glyph. Nothing while the Settings
        session holds the pause (only its close ends that one)."""
        if self._retired or PAUSE_SETTINGS_SESSION in self._pause_state.reasons:
            return
        self._toggle_user_pause("P pressed")

    def _toggle_user_pause(self, source: str) -> None:
        """The one user pause toggle: the manual resume while a user or AUTO-PAUSE reason holds, otherwise ``user``."""
        owner = getattr(self, "_pause_owner", None)
        if owner is None:
            return
        if self._paused_click_resumes() and owner.manually_resumable:
            logger.info("[PAUSE] %s: manual resume", source)
            owner.manual_resume()
        else:
            logger.info("[PAUSE] %s: user pause", source)
            owner.set_reason(PAUSE_USER, True)

    def _project_overlay_controls_held(self) -> None:
        """Holds the overlay glyphs back while the Settings session's pause holds (its window owns the session: the cog
        and Pause would mean nothing, and Pause could never show Resume); an unchanged answer writes nothing."""
        held = PAUSE_SETTINGS_SESSION in self._pause_state.reasons
        if held == self._overlay_controls_held:
            return
        self._overlay_controls_held = held
        for unit in self._live_quick_units():
            try:
                unit.runtime.scene_controller.set_overlay_controls_held(held)
            except Exception:
                logger.debug("[PAUSE] Overlay glyph hold failed screen=%s", unit.screen_index, exc_info=True)

    def _project_hover_edit_held(self) -> None:
        """Edit refused (paused, or the displays off) fades the hover Edit glyphs out on every display (each
        opens Edit, so a click there did nothing). Each controller writes only a change."""
        held = self._layout_edit_refused()
        for unit in self._live_quick_units():
            try:
                unit.runtime.scene_controller.set_hover_edit_held(held)
            except Exception:
                logger.debug("[PAUSE] Hover Edit glyph hold failed screen=%s", unit.screen_index, exc_info=True)

    def _route_space(self, display: object) -> None:
        """Space (design decision 11): while a user or AUTO-PAUSE reason holds it resumes through the one owner call and
        is consumed; otherwise it is media Play/Pause. It never starts a pause and never clears Settings' pause."""
        owner = getattr(self, "_pause_owner", None)
        if owner is not None and owner.manually_resumable:
            owner.manual_resume()
            return
        self._route_quick_media_transport(display, "play")

    def apply_pause_state(self, state: PauseState, previous: PauseState | None) -> bool:
        """The pause owner's sink (``engine.pause_owner.PauseOwner``): apply its composed state to this generation.
        ``previous`` is what this generation last applied, None when it has just been bound (it is brought to the
        state at once: a generation built while the displays are off, or while paused, starts that way).

        Display power keeps its own effects (``set_display_power``). Paused (any pause reason), as one edge however
        many reasons compose it, so clearing one never unparks another:

        * the Visualizer parks with its last frame on screen, frozen (``_apply_visualizer_pause``): a user, AUTO-PAUSE
          or Minimize pause also ends its session and the pause's end renews it gently (6B-1); the Settings session's
          pause parks it warm and the session's close renews it with everything else;
        * every display's draw-only widget work and provider cadences stop through the widget hosts' suspension edge
          (``_project_widget_work_held``, as with the displays off); nothing is hidden or retired, and live edits still
          apply and render;
        * image batches opened from now on run as the Crossfade on every display (``crossfade_screens``);
        * the PAUSED overlay fades in. When the edge is the Settings session's open the fade is readied and the session
          starts it (``fade_in_settings_paused``: its dialog is built once the overlay is up); every other edge starts
          it at once. Unpaused, it lifts, unless the Settings exit's renewal reveal lifts it later.

        Returns whether the Visualizer's park changed (False: no owner, a retired manager, or no change)."""
        self._pause_state = state       # recorded like _display_power_on: units and owners built later inherit it
        self._project_paused_resumable()    # every reason change, edge or not (Settings opened during a user pause)
        self._project_overlay_controls_held()
        self._project_hover_edit_held()
        power = (state.display_power_on, state.display_power_generation)
        if previous is None and not state.display_power_on or previous is not None and power != (
                previous.display_power_on, previous.display_power_generation):
            self.set_display_power(state.display_power_on, generation=state.display_power_generation)
        paused = state.paused
        if paused == (previous.paused if previous is not None else False):
            # Display power only, or the reasons changed while paused (Settings during a user pause): only the
            # Visualizer's own split may move (6B-1: a pause reason other than the Settings session's ends its session).
            return self._apply_visualizer_pause(state)
        self._sync_paused_move()        # the burn-in moves' deadline: none until the overlay is fully in again
        lift = False
        if not self._retired:
            self._project_paused_shield()
            if paused:
                self._close_edit_for_pause("paused")             # before the park
                self._cancel_settings_exit_fade_out(restore=True)
                self._cancel_settings_exit_reveal(open_gates=True)        # reopened during the exit's reveal
                opening = previous is not None and PAUSE_SETTINGS_SESSION in state.reasons - previous.reasons
                self._fade_settings_paused(1.0, start=not opening)
            else:       # not the Settings exit's, whose reveal lifts the overlay later
                lift = not self._settings_exit_reveal_pending and self._settings_exit_reveal is None
            self._project_widget_work_held()
            try:
                self._refresh_all_quick_context_menus()     # no Edit while paused: the menus' Edit row
            except Exception:
                logger.exception("[PAUSE] Context menu refresh failed paused=%s", paused)
        logger.info("[PAUSE] Displays %s reasons=%s", "paused" if paused else "resumed",
                    ",".join(sorted(state.reasons)) or "-")
        changed = self._apply_visualizer_pause(state)
        if lift:
            self._fade_settings_paused(0.0, start=True)     # once the Visualizer renews: PAUSED lifts on its first frame
        return changed

    def _apply_visualizer_pause(self, state: PauseState) -> bool:
        """The Visualizer's part of the pause state (Pause_Controls_and_Hidden_Work.md decision 2, 6B-1): the
        Settings session's pause parks it warm (the session's close renews it with everything else); any other pause
        reason (the user's, AUTO-PAUSE's, Minimize) parks it with its frame on screen, frozen, and ends its session, and
        that pause's end renews it with a gentle fade out then in (``VisualizerHostBinding.apply_paused``). Whether the
        Visualizer's park changed (False: no owner, a retired manager, or no change)."""
        if self._quick_visualizer_owner is None or self._retired:
            return False
        settings_session = PAUSE_SETTINGS_SESSION in state.reasons
        paused = bool(state.reasons - {PAUSE_SETTINGS_SESSION})
        try:
            return _visualizer_host_binding(self).apply_paused(paused, settings_session=settings_session)
        except Exception:
            logger.exception("[PAUSE] Visualizer park edge failed paused=%s settings_session=%s", paused,
                             settings_session)
            return False

    def _fade_settings_paused(self, target: float, *, start: bool) -> None:
        """Bring the session's PAUSED overlay (operator, 6 Dec) to ``target`` on every live display, from where it stands,
        with the start-up reveal's coordinator (``SETTINGS_PAUSED_FADE_MS`` eased). At the open it waits for the
        session (``fade_in_settings_paused``), which builds its dialog once the fade is up. A renewed exit lifts it with
        its reveal."""

        self._cancel_settings_paused_fade()
        origin = self._settings_paused_opacity      # not `start`: that names whether the fade runs now
        target = max(0.0, min(1.0, float(target)))
        if origin == target:
            return
        # Resuming from a full PAUSED: the glow's pulse plays first and the dim's fade out holds for it (decision 13).
        hold_ms = self._start_paused_glow_pulse() if (target < origin and origin >= 1.0 and start) else 0
        if target < origin and start and self._lift_waits_for_the_visualizer():
            return
        self._run_settings_paused_fade(origin, target, delay_ms=hold_ms, start=start)

    def _lift_waits_for_the_visualizer(self) -> bool:
        """The resume's one sequence (decision 13): PAUSED lifts once the pulse has settled and the Visualizer's renewed
        session has brought a frame, so it never leaves an old, frozen picture behind; after ``RESUME_LIFT_DEADLINE_MS``
        it lifts all the same. False when no renewal is waiting (no Visualizer, the Settings session's warm park, dark
        displays): the fade runs at once."""

        owner = self._quick_visualizer_owner
        wait = getattr(owner, "call_when_renewed", None)
        if not callable(wait):
            return False
        serial, manager_ref = self._paused_lift_wait, weakref.ref(self)

        def lift(cause: str) -> None:
            manager = manager_ref()
            if manager is not None:
                manager._lift_after_the_visualizer(serial, cause)

        if not wait(lambda: lift("the Visualizer's first frame")):
            return False

        def _due() -> None:
            lift("the deadline")

        _due._srpss_runtime_generation = self._runtime_generation
        from core.threading.manager import ThreadManager

        scheduler = self._thread_manager or ThreadManager
        self._paused_lift_deadline = scheduler.single_shot(RESUME_LIFT_DEADLINE_MS, _due)
        return True

    def _drop_paused_lift_wait(self) -> None:
        self._paused_lift_wait += 1
        deadline, self._paused_lift_deadline = self._paused_lift_deadline, None
        if deadline is not None:
            deadline.cancel()

    def _lift_after_the_visualizer(self, serial: int, cause: str) -> None:
        if serial != self._paused_lift_wait or self._retired or self._pause_state.paused:
            return                  # already lifted, or paused again: that edge owns the overlay
        self._drop_paused_lift_wait()
        pulse = self._paused_glow_pulse
        delay_ms = int(pulse.remaining_ms) if pulse is not None else 0
        logger.info("[PAUSE] PAUSED lifts: %s, in %d ms", cause, delay_ms)
        self._run_settings_paused_fade(self._settings_paused_opacity, 0.0, delay_ms=delay_ms, start=True)

    def _run_settings_paused_fade(self, origin: float, target: float, *, delay_ms: int, start: bool) -> None:
        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)

        def _opacity_sink(value: float) -> int:
            manager = manager_ref()
            if manager is None or manager._retired or int(manager._runtime_generation or 0) != generation:
                return 0
            manager._project_settings_paused_opacity(origin + (target - origin) * value)
            return 1

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_opacity_sink,
            duration_ms=SETTINGS_PAUSED_FADE_MS,
            delay_ms=delay_ms,
            parent=self,
        )
        coordinator.completed.connect(self._on_settings_paused_fade_finished)
        self._settings_paused_fade = coordinator
        if start:
            coordinator.start()

    def fade_in_settings_paused(self, on_faded) -> bool:
        """The open session's PAUSED fade, readied by the park, runs now and ``on_faded`` runs once the overlay is fully
        up (the session builds and shows its dialog then, so nothing else shares the GUI thread with the fade). False
        when there is nothing to fade (no live display, the overlay already up, a retired manager): the caller goes on at
        once. A cancelled fade (an abandoned or aborted open) never calls ``on_faded``."""

        fade = self._settings_paused_fade
        if fade is None or fade.is_started or self._retired or not self._live_quick_units():
            return False
        self._settings_paused_faded = on_faded
        self._hold_settings_input()
        fade.start()
        return True

    def _on_settings_paused_fade_finished(self, _generation: int) -> None:
        fade, self._settings_paused_fade = self._settings_paused_fade, None
        on_faded, self._settings_paused_faded = self._settings_paused_faded, None
        if fade is not None:
            fade.deleteLater()
        # Pausing: the dim and PAUSED are fully in, so the glow's pulse plays now (decision 13), before the session's
        # dialog is built (its modal loop keeps the pulse's animation running).
        if self._pause_state.paused and self._settings_paused_opacity >= 1.0 and not self._retired:
            self._start_paused_glow_pulse()
        self._sync_paused_move()
        try:
            if on_faded is not None:
                on_faded()          # the session builds and shows its modal dialog: it holds the displays from here
        finally:
            self._release_settings_input_hold()

    def _cancel_settings_paused_fade(self) -> None:
        self._drop_paused_lift_wait()           # a lift still waiting for the Visualizer goes with it
        fade, self._settings_paused_fade = self._settings_paused_fade, None
        self._settings_paused_faded = None
        self._release_settings_input_hold()
        if fade is not None:
            fade.cancel()
            fade.deleteLater()

    def _paused_glow_strength(self) -> float:
        """The PAUSED glow's strength 0-1 from the store (0 when the toggle is off or there is no store)."""
        settings = self.settings_manager
        if settings is None:
            return 0.0
        from rendering.quick.paused_look import resolve_paused_look
        try:
            return float(resolve_paused_look(settings.get).resume_glow)
        except Exception:
            logger.debug("[PAUSE] Glow strength unreadable; no pulse", exc_info=True)
            return 0.0

    def _start_paused_glow_pulse(self, *, delay_ms: int = 0) -> int:
        """One gentle pulse of PAUSED's glow on every live display (design decision 13), after ``delay_ms``: the start-up
        reveal's coordinator, ``PAUSED_GLOW_PULSE_MS`` eased, its value shaped sin(pi * v) so it swells and settles to 0;
        nothing runs once it ends. Returns the milliseconds until the glow has settled, which a resume's fade holds for.
        A pulse already running is never cut or restarted (that would snap the glow): its remaining time is returned.
        0 (nothing started) when the glow is off, the manager is retired or no display shows."""

        running = self._paused_glow_pulse
        if running is not None and running.remaining_ms > 0:
            return int(running.remaining_ms)
        self._cancel_paused_glow_pulse()
        if self._retired or not self._live_quick_units() or self._paused_glow_strength() <= 0.0:
            return 0
        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)

        def _glow_sink(value: float) -> int:
            manager = manager_ref()
            if manager is None or manager._retired or int(manager._runtime_generation or 0) != generation:
                return 0
            return manager._project_paused_glow(math.sin(math.pi * value))

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_glow_sink,
            duration_ms=PAUSED_GLOW_PULSE_MS,
            delay_ms=max(0, int(delay_ms)),
            parent=self,
        )
        coordinator.completed.connect(self._on_paused_glow_pulse_finished)
        self._paused_glow_pulse = coordinator
        coordinator.start()
        return max(0, int(delay_ms)) + PAUSED_GLOW_PULSE_MS

    def begin_wake_settle(self) -> bool:
        """The displays just came back to an automatic pause: ``wake_settled`` follows once PAUSED has stayed
        ``WAKE_SETTLE_MS`` on them (decision 20). The resume's own animation owner holding its gate and nothing more: one
        finite pause, so no timer, poll or tick. Begun again it starts over; it ends with this generation, and False
        (no live display yet) leaves it to the next one's ready edge."""
        self._cancel_wake_settle()
        if self._retired or not self._live_quick_units():
            return False
        self._wake_settle = settle = QuickStartupRevealCoordinator(
            runtime_generation=int(self._runtime_generation or 0), opacity_sink=lambda _value: 0, duration_ms=0,
            delay_ms=WAKE_SETTLE_MS, parent=self)
        settle.completed.connect(self._on_wake_settle_finished)
        settle.start()
        logger.info("[PAUSE] The displays are back: PAUSED stays %d ms while they settle", WAKE_SETTLE_MS)
        return True

    def _on_wake_settle_finished(self, _generation: int) -> None:
        self._cancel_wake_settle()
        self.wake_settled.emit()

    def _cancel_wake_settle(self) -> None:
        settle, self._wake_settle = self._wake_settle, None
        if settle is not None:
            settle.cancel()
            settle.deleteLater()

    def _on_paused_glow_pulse_finished(self, _generation: int) -> None:
        pulse, self._paused_glow_pulse = self._paused_glow_pulse, None
        if pulse is not None:
            pulse.deleteLater()
        self._project_paused_glow(0.0)

    def _cancel_paused_glow_pulse(self) -> None:
        pulse, self._paused_glow_pulse = self._paused_glow_pulse, None
        if pulse is None:
            return
        pulse.cancel()
        pulse.deleteLater()
        self._project_paused_glow(0.0)

    def _paused_moves_wanted(self) -> bool:
        """Move Every 10 Minutes is on (opt-in) and Float, which moves PAUSED already, is off, both as the look reads
        them (``resolve_paused_look``), so the moves and the scene's Float never disagree."""
        settings = self.settings_manager
        if settings is None:
            return False
        from rendering.quick.paused_look import resolve_paused_look

        try:
            look = resolve_paused_look(settings.get)
            return look.move_enabled and not look.float_enabled
        except Exception:
            return False

    def _paused_fully_shown(self) -> bool:
        """PAUSED is fully in on lit displays: the only time its burn-in moves run (decision 16)."""
        return (not self._retired and self._pause_state.paused and self._settings_paused_opacity >= 1.0
                and self._display_power_on and bool(self._live_quick_units()))

    def _sync_paused_move(self) -> None:
        """PAUSED's burn-in moves (decision 16) follow the overlay, the display power, their setting and Float. Fully
        in on lit displays, the move on and Float off: the next move's deadline is armed (a running move arms it when it
        ends). The move off or Float on: no deadline, and PAUSED away from the centre makes one move home (Float's tick
        waits for the centre). Not fully in: no deadline; the spot returns to the centre once the overlay has faded out
        (``_project_settings_paused_opacity``). Dark: no deadline, and a running move ends with PAUSED whole at the spot
        it reached; the power-on edge arms a fresh deadline."""

        if not self._paused_fully_shown():
            self._disarm_paused_move()
            if not self._display_power_on and self._paused_move is not None:
                self._cancel_paused_move()
                self._project_paused_spot(self._paused_spot, 1.0)
            return
        if self._paused_move is not None:
            return
        if not self._paused_moves_wanted():
            self._disarm_paused_move()
            if self._paused_spot != 0:
                self._start_paused_move(0)
            return
        deadline = self._paused_move_deadline
        if deadline is not None and deadline.active:
            return
        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)

        def _due() -> None:
            manager = manager_ref()
            if manager is None or manager._retired or int(manager._runtime_generation or 0) != generation:
                return
            manager._paused_move_deadline = None
            manager._on_paused_move_due()

        _due._srpss_runtime_generation = self._runtime_generation
        from core.threading.manager import ThreadManager

        scheduler = self._thread_manager or ThreadManager
        self._paused_move_deadline = scheduler.single_shot(PAUSED_MOVE_INTERVAL_MS, _due)

    def _disarm_paused_move(self) -> None:
        deadline, self._paused_move_deadline = self._paused_move_deadline, None
        if deadline is not None:
            deadline.cancel()

    def _on_paused_move_due(self) -> None:
        if not self._paused_fully_shown() or self._paused_move is not None or not self._paused_moves_wanted():
            self._sync_paused_move()
            return
        self._start_paused_move((self._paused_spot + 1) % PAUSED_SPOT_COUNT)

    def _start_paused_move(self, spot: int) -> None:
        """One move to ``spot``: the start-up reveal's coordinator over ``PAUSED_MOVE_MS``, PAUSED's own opacity
        ``(1 + cos 2 pi v) / 2`` (out and back in), the spot changed at the bottom of the dip."""

        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)

        def _move_sink(value: float) -> int:
            manager = manager_ref()
            if manager is None or manager._retired or int(manager._runtime_generation or 0) != generation:
                return 0
            shown_spot = spot if value >= 0.5 else manager._paused_spot
            return manager._project_paused_spot(shown_spot, 0.5 * (1.0 + math.cos(2.0 * math.pi * value)))

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_move_sink,
            duration_ms=PAUSED_MOVE_MS,
            delay_ms=0,
            parent=self,
        )
        coordinator.completed.connect(self._on_paused_move_finished)
        self._paused_move = coordinator
        coordinator.start()
        logger.info("[PAUSE] PAUSED moves spot=%d->%d", self._paused_spot, spot)

    def _on_paused_move_finished(self, _generation: int) -> None:
        move, self._paused_move = self._paused_move, None
        if move is not None:
            move.deleteLater()
        self._project_paused_spot(self._paused_spot, 1.0)
        self._sync_paused_move()

    def _cancel_paused_move(self) -> None:
        move, self._paused_move = self._paused_move, None
        if move is not None:
            move.cancel()
            move.deleteLater()

    def _project_paused_spot(self, spot: int, opacity: float) -> int:
        self._paused_spot = int(spot)
        self._paused_indicator_opacity = max(0.0, min(1.0, float(opacity)))
        changed = 0
        for unit in self._live_quick_units():
            setter = getattr(unit.runtime.scene_controller, "set_paused_spot", None)
            if callable(setter):
                try:
                    changed += int(bool(setter(self._paused_spot, self._paused_indicator_opacity)))
                except Exception:
                    logger.debug("[PAUSE] Spot projection failed screen=%s", unit.screen_index, exc_info=True)
        return max(changed, 1)

    def _project_paused_glow(self, factor: float) -> int:
        changed = 0
        for unit in self._live_quick_units():
            setter = getattr(unit.runtime.scene_controller, "set_paused_glow_factor", None)
            if callable(setter):
                try:
                    changed += int(bool(setter(factor)))
                except Exception:
                    logger.debug("[PAUSE] Glow projection failed screen=%s", unit.screen_index, exc_info=True)
        return max(changed, 1)

    def _hold_settings_input(self) -> None:
        self._release_settings_input_hold()
        windows = []
        for unit in self._live_quick_units():
            try:
                windows.append(unit.runtime.window)
            except RuntimeError:
                continue                                    # a retired window takes no input
        self._settings_input_hold = _SettingsInputHold(windows)
        logger.info("[SETTINGS_SESSION] Display input held while PAUSED fades in windows=%d", len(windows))

    def _release_settings_input_hold(self) -> None:
        hold, self._settings_input_hold = self._settings_input_hold, None
        if hold is None:
            return
        hold.release()
        logger.info("[SETTINGS_SESSION] Display input released held_events=%d", hold.held)

    def _project_settings_paused_opacity(self, opacity: float) -> None:
        self._settings_paused_opacity = max(0.0, min(1.0, float(opacity)))
        if self._settings_paused_opacity <= 0.0 and (self._paused_spot != 0 or self._paused_move is not None):
            self._disarm_paused_move()          # faded out: the next pause starts at the centre
            self._cancel_paused_move()
            self._project_paused_spot(0, 1.0)
        for unit in self._live_quick_units():
            setter = getattr(unit.runtime.scene_controller, "set_settings_paused_opacity", None)
            if not callable(setter):
                continue
            try:
                setter(self._settings_paused_opacity)
            except Exception:
                logger.debug("[SETTINGS_SESSION] PAUSED overlay failed screen=%s", unit.screen_index, exc_info=True)

    def is_selection_suspended(self) -> bool:
        """No selected physical screen is present in this generation."""
        return self._selection_suspended

    def initialize_displays(self) -> int:
        """
        Create and show the one authoritative Quick unit for each selected monitor.
        
        Returns:
            Number of displays created
        """
        screens = QGuiApplication.screens()
        screen_count = len(screens)
        
        logger.info("Initializing displays for %d screens" % screen_count)
        
        if (
            self.displays
            or self._retiring_quick_units
            or self._quick_scene_factory is not None
        ):
            raise RuntimeError(
                "Quick display replacement requires a retired manager/destruction barrier"
            )
        self._display_startup_generation += 1
        startup_generation = self._display_startup_generation

        # Keep the existing topology observer alive when selection is NONE or
        # every assigned screen is absent. No Quick/provider owner is needed
        # until a normal topology replacement can admit a selected screen.
        allowed_indices = self._get_allowed_screen_indices(screen_count)
        self._generation_screens = tuple(self._screen_facts(screen) for screen in screens)
        self._selection_suspended = not allowed_indices
        if self._selection_suspended:
            logger.info("[DISPLAY] No selected physical screens present; awaiting topology change")
            return 0

        self._quick_scene_factory = QuickSceneFactory(parent=self)
        self._quick_ctrl_coordinator.reset()
        self._quick_readiness_by_screen.clear()
        from core.settings.models import ShadowSettings

        if self.settings_manager is not None:
            bind_routes = getattr(self.settings_manager, "ensure_widget_monitor_bindings", None)
            if callable(bind_routes):
                bind_routes()
            self._widgets_config_snapshot = self.settings_manager.get_widgets_map()
            self._shadow_values_snapshot = asdict(
                ShadowSettings.from_settings(self.settings_manager)
            )
        else:
            self._widgets_config_snapshot = {}
            # Headless/focused construction still receives the same canonical
            # resolved shadow contract; downstream Quick consumers are strict.
            self._shadow_values_snapshot = asdict(ShadowSettings())

        # Instantiate the full active display set before the first display runs
        # widget setup. Visualizer CUSTOM owner selection is participation-based,
        # so screen 0 must be able to see later requested displays as pending
        # startup instead of misclassifying them as absent.
        pending_displays: list[QuickDisplayUnit] = []
        for i in range(screen_count):
            if i in allowed_indices:
                display = self._create_display_for_screen(i, show_immediately=False)
                if display is not None:
                    pending_displays.append(display)
            else:
                logger.info(
                    "[DISPLAY] Skipping display for screen %d due to show_on_monitors",
                    i,
                )

        self._display_startup_ready_expected = {id(display) for display in pending_displays}
        self._display_startup_ready_seen = set()
        self._display_startup_ready_emitted_generation = -1

        self._admit_quick_visualizer(pending_displays)
        self._prime_quick_startup_desktop_sources(pending_displays)
        self._prepare_quick_startup_reveal(pending_displays)

        # Preserve staggered show behavior without processEvents() re-entry.
        # Display registration happens before this loop, so visualizer owner
        # selection sees the full active set while the expensive show/GL startup
        # work is still spread across UI turns. The generation guard prevents a
        # delayed show from firing after settings/edit cleanup has replaced the
        # display set.
        stagger_ms = 100
        for idx, display in enumerate(pending_displays):
            delay_ms = idx * stagger_ms
            if delay_ms <= 0:
                self._show_display_widget(display, startup_generation=startup_generation)
                continue

            manager_ref = weakref.ref(self)
            display_ref = weakref.ref(display)

            def _show_if_current(
                generation: int = startup_generation,
            ) -> None:
                manager = manager_ref()
                disp = display_ref()
                if manager is None or disp is None or manager._retired:
                    return
                if generation != manager._display_startup_generation:
                    logger.debug(
                        "[DISPLAY] Suppressed stale staggered show for screen %s",
                        getattr(disp, "screen_index", "?"),
                    )
                    return
                if disp not in manager.displays:
                    logger.debug(
                        "[DISPLAY] Suppressed staggered show for removed screen %s",
                        getattr(disp, "screen_index", "?"),
                    )
                    return
                manager._show_display_widget(disp, startup_generation=generation)

            _show_if_current._srpss_runtime_generation = self._runtime_generation

            try:
                from core.threading.manager import ThreadManager

                scheduler = self._thread_manager or ThreadManager
                scheduler.single_shot(delay_ms, _show_if_current)
            except Exception:
                logger.warning(
                    "[DISPLAY][FALLBACK] Stagger scheduler unavailable; showing screen %s immediately",
                    getattr(display, "screen_index", "?"),
                    exc_info=True,
                )
                self._show_display_widget(display, startup_generation=startup_generation)
        
        logger.info("Created %d Quick display units" % len(self.displays))
        return len(self.displays)

    @staticmethod
    def _requested_visualizer_screen_index(monitor: object) -> int:
        """Resolve the 1-based persisted monitor route; ALL means first live."""

        from rendering.quick.visualizer_admission import (
            requested_visualizer_screen_index,
        )

        requested = requested_visualizer_screen_index(monitor)
        normalized = str(monitor or "ALL").strip().upper()
        if requested < 0 and normalized != "ALL":
            logger.warning(
                "[SPOTIFY_VIS] Invalid Quick monitor route %r; using first participant",
                monitor,
            )
        return requested

    @classmethod
    def _resolve_visualizer_requested_screen_index(
            cls, widgets: object, screens: tuple[str, ...] | None = None) -> int:
        """Resolve the visualizer's canonical effective monitor route.

        Delegates to the descriptor/effective-routing authority so the product
        contract is honoured without duplicating it here: outside CUSTOM the
        ``spotify_visualizer`` edge follows Media's effective monitor route, while
        CUSTOM ownership makes the visualizer's own persisted monitor route
        authoritative. The resolved ``ALL``/1-based value is normalised to a
        zero-based requested screen index (``ALL`` -> first participant). ``screens``: the identities by the index the
        running displays carry (the list now, when omitted).
        """

        from rendering.widget_descriptors import (
            get_effective_monitor_value_for_widget,
            get_effective_monitor_settings_key_for_widget,
        )

        effective_monitor = get_effective_monitor_value_for_widget(
            "spotify_visualizer",
            widgets if isinstance(widgets, dict) else {},
        )
        if isinstance(widgets, dict):
            from core.settings.monitor_routes import (
                bound_monitor_identity, bound_monitor_index, current_screen_identities,
            )
            section = get_effective_monitor_settings_key_for_widget("spotify_visualizer", widgets)
            identity = bound_monitor_identity(widgets, section, effective_monitor)
            if identity is not None:
                return bound_monitor_index(identity, screens or current_screen_identities())
        return cls._requested_visualizer_screen_index(effective_monitor)

    def _set_quick_visualizer_construct_outcome(
        self,
        result: str,
        reject_reason: str | None = None,
    ) -> None:
        """Retain one bounded construction outcome for the generation trace."""

        self._quick_visualizer_construct_result = str(result)
        self._quick_visualizer_construct_reject_reason = (
            None if reject_reason is None else str(reject_reason)
        )

    def _log_quick_visualizer_routing_trace(
        self,
        participants: list[QuickDisplayUnit],
        *,
        chosen: QuickDisplayUnit | None,
        construct_result: str,
        reject_reason: str | None,
    ) -> None:
        """Emit one bounded, generation-level Visualizer routing record."""

        if getattr(self, "_quick_visualizer_routing_trace_emitted", False):
            return
        self._quick_visualizer_routing_trace_emitted = True

        from rendering.widget_descriptors import (
            get_effective_monitor_value_for_widget,
            is_custom_position_selected_for_widget,
        )

        widgets = (
            self._widgets_config_snapshot
            if isinstance(self._widgets_config_snapshot, dict)
            else {}
        )
        section = widgets.get("spotify_visualizer", {})
        if not isinstance(section, Mapping):
            section = {}
        media = widgets.get("media", {})
        if not isinstance(media, Mapping):
            media = {}
        effective_monitor = get_effective_monitor_value_for_widget(
            "spotify_visualizer",
            widgets,
        )
        requested = self._requested_visualizer_screen_index(effective_monitor)
        custom = bool(
            is_custom_position_selected_for_widget("spotify_visualizer", widgets)
        )

        participant_state: list[dict[str, object]] = []
        for unit in participants:
            probe = getattr(unit, "is_visualizer_participant", None)
            try:
                participating = bool(probe()) if callable(probe) else False
            except Exception:
                participating = False
            runtime = getattr(unit, "runtime", None)
            binding_loss = getattr(runtime, "binding_loss", None)
            if binding_loss is None:
                binding_loss_state = None
            else:
                as_dict = getattr(binding_loss, "as_dict", None)
                try:
                    binding_loss_state = (
                        as_dict() if callable(as_dict) else type(binding_loss).__name__
                    )
                except Exception:
                    binding_loss_state = type(binding_loss).__name__
            participant_state.append(
                {
                    "screen": getattr(unit, "screen_index", None),
                    "participating": participating,
                    "binding_loss": binding_loss_state,
                }
            )

        selected = chosen if chosen is not None else self._quick_visualizer_unit
        logger.info(
            "[VIS_ROUTING] runtime_generation=%s spotify_enabled=%r "
            "spotify_visualizers_enabled=%r spotify_position=%r spotify_monitor=%r "
            "media_enabled=%r media_position=%r media_monitor=%r custom=%s "
            "effective_monitor=%r requested_screen=%s participants=%s "
            "chosen_screen=%s construct_result=%s reject_reason=%s",
            self._runtime_generation,
            section.get("enabled"),
            section.get("visualizers_enabled"),
            section.get("position"),
            section.get("monitor"),
            media.get("enabled"),
            media.get("position"),
            media.get("monitor"),
            custom,
            effective_monitor,
            requested,
            participant_state,
            getattr(selected, "screen_index", None),
            construct_result,
            reject_reason,
        )

    def _admit_quick_visualizer(
        self,
        participants: list[QuickDisplayUnit],
        *,
        defer_expanded_ready: bool = False,
    ) -> bool:
        """Admit one owner on its participating assigned display.

        CUSTOM and Media-derived routes use the same admission boundary. An
        unavailable assignment stays suppressed until a topology replacement
        returns it; ALL chooses the first participating display.

        ``defer_expanded_ready`` (L3-b, the Settings close's live admission): the
        same gates, unit choice, construct and outcome record, but the expanded
        display's evaluation is left to the caller (it runs after the unpark).
        """

        if self._quick_visualizer_owner is not None:
            raise RuntimeError("Quick visualizer owner already admitted")
        self._set_quick_visualizer_construct_outcome("not_attempted")

        def _finish(
            admitted: bool,
            *,
            chosen: QuickDisplayUnit | None = None,
            result: str | None = None,
            reason: str | None = None,
        ) -> bool:
            resolved_result = result or self._quick_visualizer_construct_result
            if admitted:
                resolved_result = "admitted"
                reason = None
            elif reason is None:
                reason = self._quick_visualizer_construct_reject_reason
            elif result is not None:
                # A gate's refusal before construct is the outcome too (L3-b audit: the live route reports it).
                self._set_quick_visualizer_construct_outcome(result, reason)
            self._log_quick_visualizer_routing_trace(
                participants,
                chosen=chosen,
                construct_result=resolved_result,
                reject_reason=reason,
            )
            return admitted

        widgets = self._widgets_config_snapshot
        section = widgets.get("spotify_visualizer", {})
        if not isinstance(section, dict):
            return _finish(
                False,
                result="rejected",
                reason="invalid_visualizer_section",
            )
        if not is_widget_family_effective(widgets, "visualizers"):
            return _finish(
                False,
                result="rejected",
                reason="visualizer_capability_not_effective",
            )

        requested = self._resolve_visualizer_requested_screen_index(widgets, self._kept_screen_identities)

        from rendering.quick.visualizer_admission import (
            resolve_quick_visualizer_owner_unit,
        )

        chosen = resolve_quick_visualizer_owner_unit(requested, participants)
        if chosen is None:
            logger.warning(
                "[SPOTIFY_VIS] Requested display %s unavailable; visualizer suppressed",
                requested,
            )
            return _finish(
                False,
                result="rejected",
                reason=(
                    "requested_display_not_participating" if requested >= 0
                    else "no_participating_quick_display"
                ),
            )
        try:
            if defer_expanded_ready:
                admitted = bool(_visualizer_host_binding(self).construct(chosen))
            else:
                admitted = self._construct_quick_visualizer_owner_on(chosen)
        except Exception as exc:
            if self._quick_visualizer_construct_result != "exception":
                self._set_quick_visualizer_construct_outcome(
                    "exception",
                    f"construct_raised_{type(exc).__name__}",
                )
            _finish(False, chosen=chosen)
            raise
        return _finish(admitted, chosen=chosen)

    def _construct_quick_visualizer_owner_on(
        self,
        chosen: QuickDisplayUnit,
    ) -> bool:
        """Construct, bind and start the single visualizer owner on ``chosen``.

        The host binding owns construction, the one-owner rejection, authored
        layout and admissions; this manager only chose ``chosen``.
        """

        admitted = _visualizer_host_binding(self).construct(chosen)
        if admitted:
            # One evaluation of the persisted intent, before the generation is revealed.
            self._expanded_display_ready()
        return admitted

    # ------------------------------------------------------------- Expanded Visualizer (plan 01 M2)

    def _expanded_display(self, *, create: bool) -> Any | None:
        coordinator = _takeover_coordinator(self)
        if coordinator is not None or not create or self._retired:
            return coordinator
        from widgets.spotify_visualizer.expanded_display_coordinator import (
            ExpandedDisplayCoordinator,
            ExpandedDisplayServices,
        )

        manager_ref = weakref.ref(self)

        def _call(name: str, *args: Any, default: Any = None) -> Any:
            live = manager_ref()
            return default if live is None else getattr(live, name)(*args)

        coordinator = ExpandedDisplayCoordinator(ExpandedDisplayServices(
            admitted_owner=lambda: getattr(manager_ref(), "_quick_visualizer_owner", None),
            admitted_unit=lambda: getattr(manager_ref(), "_quick_visualizer_unit", None),
            requested=lambda: bool(_call("_expanded_display_requested", default=False)),
            persist_requested=lambda value: _call("_persist_expanded_display_requested", value),
            mode_capable=lambda mode_id: bool(_call("_expanded_display_mode_capable", mode_id, default=False)),
            edit_active=lambda: bool(_call("_quick_custom_layout_session_active", default=False)),
            publish_glyph=lambda unit, available, expanded: _publish_expand_glyph(
                unit, available, expanded,
                sides=_call("_expand_glyph_sides", unit, default=(False, False))),
            cover_widgets=_cover_ordinary_widgets,
            end_fullscreen_edit=lambda: _call("_end_fullscreen_overlay_edit"),
            move_to_display=lambda display: bool(_call("_move_quick_visualizer_to_display", display, default=False)),
            display_unit=lambda display: _call("_quick_unit_for_display", display, default=None),
        ))
        self._expanded_display_coordinator = coordinator
        # The full-display overlays' inputs exist only where a takeover can draw them (M3b).
        self._publish_expanded_overlays()
        return coordinator

    def _visualizer_section(self) -> Mapping[str, Any]:
        settings = self.settings_manager
        section = settings.get("widgets.spotify_visualizer") if settings is not None else None
        if not isinstance(section, Mapping):
            section = self._widgets_config_snapshot.get("spotify_visualizer", {})
        return section if isinstance(section, Mapping) else {}

    def _visualizer_setting(self, key: str, default: Any = None) -> Any:
        """One key of the Visualizer section: the stored, read-only value itself (proposal 3).

        A section read used to copy the whole section (every mode's settings, presets and references): ~14 ms a read on
        a real profile, asked once per candidate mode for ``mode_activation`` by the double-click cycle (audit G3a part
        1). A manager that has no value (None) falls back to the engine's snapshot, as the section read did."""

        settings = self.settings_manager
        value = None if settings is None else settings.get(f"widgets.spotify_visualizer.{key}")
        if value is None:
            snapshot = self._widgets_config_snapshot.get("spotify_visualizer", {})
            value = snapshot.get(key, default) if isinstance(snapshot, Mapping) else default
        return value

    def _expanded_display_mode_capable(self, mode_id: object) -> bool:
        from core.settings.visualizer_mode_registry import resolve_expanded_display_capable

        return bool(resolve_expanded_display_capable(mode_id, self._visualizer_setting("mode_activation")))

    def _expanded_display_requested(self) -> bool:
        from core.settings.models import normalize_expanded_display_requested

        return normalize_expanded_display_requested(self._visualizer_setting("expanded_display_requested", False))

    def _persist_expanded_display_requested(self, requested: bool) -> None:
        """The intent's one narrow canonical write (only the reducer asks for it)."""

        settings = self.settings_manager
        if settings is None:
            return
        settings.set("widgets.spotify_visualizer.expanded_display_requested", bool(requested))
        settings.save()
        section = self._widgets_config_snapshot.get("spotify_visualizer")
        if isinstance(section, dict):
            section["expanded_display_requested"] = bool(requested)
        logger.info("[EXPANDED_VIS] Persisted expanded_display_requested=%s", bool(requested))

    def _live_quick_units(self) -> tuple[QuickDisplayUnit, ...]:
        return tuple(display for display in self.displays
                     if isinstance(display, QuickDisplayUnit) and not display.is_retired)

    def _expand_glyph_neighbours(self, unit: Any) -> tuple[QuickDisplayUnit | None, QuickDisplayUnit | None]:
        """The live displays to the left and to the right of ``unit``'s display (plan 1B.12, relative form).

        The one place the card's side glyphs are resolved to displays, both for what the row offers and for a press:
        ``core.display_neighbours`` over the virtual-desktop geometry each unit carries (``display_identity``),
        never the display index (which only breaks an exact tie)."""
        from core.display_neighbours import side_neighbours

        def rect(live: Any) -> tuple[float, float, float, float] | None:
            try:
                x, y, width, height = live.runtime.display_identity.geometry
                return float(x), float(y), float(width), float(height)
            except Exception:
                return None

        source = rect(unit) if unit is not None else None
        if source is None:
            return None, None
        others = {int(live.screen_index): live for live in self._live_quick_units() if live is not unit}
        left, right = side_neighbours(source, {index: rect(live) for index, live in others.items()})
        return others.get(left), others.get(right)

    def _expand_glyph_sides(self, unit: Any) -> tuple[bool, bool]:
        """Whether the card on ``unit`` offers the up-left and the up-right glyph (a display on that side)."""
        left, right = self._expand_glyph_neighbours(unit)
        return left is not None, right is not None

    def _route_quick_visualizer_expand_to_side(self, unit: QuickDisplayUnit, side: int) -> bool:
        """A side glyph on ``unit`` (the card's): full display on the display to the left (-1) or right (+1).

        The relative choice is resolved to a display here, at the press, through the same neighbour rule the row was
        published with; the request is then "expand on display N" at the takeover owner (one transfer transaction:
        a collapsed view moves, then expands there; an expanded view moves expanded). Refused like the glyph (no
        admission, a menu open, no display on that side any more)."""
        if unit is not self._quick_visualizer_unit or unit.is_retired or int(side) not in (-1, 1):
            return False
        state = unit.runtime.input_controller.input_state
        if not state.admission_open or state.context_menu_active:
            return False
        left, right = self._expand_glyph_neighbours(unit)
        target = left if int(side) < 0 else right
        coordinator = _takeover_coordinator(self)
        if coordinator is None or target is None:
            return False
        return coordinator.expand_on_display(unit, target)

    def _quick_unit_for_display(self, display: str) -> QuickDisplayUnit | None:
        """The live unit a takeover event's display key names (the move's target, 1C.2)."""
        from widgets.spotify_visualizer.expanded_display_coordinator import display_key

        return next((live for live in self._live_quick_units() if display_key(live) == display), None)

    def _move_quick_visualizer_to_display(self, display: str) -> bool:
        """Retarget the takeover through the shared retained transfer without committing ordinary geometry."""
        target = self._quick_unit_for_display(display)
        if target is None:
            return False
        moved = self._quick_custom_layout_owner.transfer_visualizer_presentation_to(target)
        if moved:
            self._refresh_all_quick_context_menus()
        return moved

    def _quick_custom_layout_session_active(self) -> bool:
        layout = getattr(self, "_quick_custom_layout_owner", None)
        return bool(layout is not None and layout.is_active)

    def _expanded_display_ready(self) -> None:
        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired:
            return
        coordinator = _takeover_coordinator(self)
        if coordinator is None:
            if not (self._expanded_display_mode_capable(owner.controller.mode_id)
                    or self._expanded_display_requested()):
                return
            coordinator = self._expanded_display(create=True)
            if coordinator is None:
                return
        else:
            # A re-admitted owner (possibly on another unit): its scene gets the overlays' inputs before any restore.
            self._publish_expanded_overlays()
        coordinator.generation_ready()

    # ----------------------------------------------------- Expanded Visualizer overlays (plan 01 §G, M3b)

    def _publish_expanded_overlays(self) -> None:
        """Project the full-display overlays' inputs onto the admitted unit's scene: their options (Settings'
        ``fullscreen_overlays``), the active preset's name (no reveal) and the Media model the Visualizer already
        binds. Called where a takeover can draw them (the coordinator's creation, a re-admission, a transfer); the
        scene keeps them for its Visualizer card, whose overlay Loader stays inactive until the card is drawn
        display-wide."""

        unit = self._quick_visualizer_unit
        if unit is None or unit.is_retired:
            return
        from widgets.spotify_visualizer.expanded_overlays import (
            resolve_active_preset_display_name,
            resolve_expanded_overlay_config,
        )

        self._published_overlay_inputs = self._overlay_inputs()
        scene = unit.runtime.scene_controller
        self.refresh_expanded_display_style()
        configure = getattr(scene, "set_visualizer_expanded_overlay_config", None)
        if callable(configure):
            # Only the key the options are resolved from: the engine's settings route runs this on a write that changed
            # the section's shared slice, where a copy of the whole section cost ~5-14 ms of GUI time per preset click.
            configure(resolve_expanded_overlay_config(
                {"fullscreen_overlays": self._visualizer_setting("fullscreen_overlays")}))
        announce = getattr(scene, "announce_visualizer_preset", None)
        if callable(announce):
            announce(resolve_active_preset_display_name(self._active_preset_name_inputs()), reveal=False)
        self._publish_expanded_overlay_media(self._quick_visualizer_media_model)

    def refresh_expanded_display_style(self) -> bool:
        """Hand the admitted Visualizer owner the stored display style (1D.2, ``fullscreen_overlays.display_style``).

        Called where the overlays' inputs are published (a takeover's creation, a re-admission, a transfer, a
        Fullscreen Edit Save) and on a live settings change (the engine's ``settings.changed`` route). The owner keeps
        it, retargets an expanded card in place with a fade-through, and changes nothing when it is the same; a
        collapsed card takes it at its next expansion. True when the owner's style changed.
        """

        owner = self._quick_visualizer_owner
        if owner is None or owner.is_retired or self._retired:
            return False
        setter = getattr(owner, "set_expanded_display_style", None)
        if not callable(setter):
            return False
        from core.settings.fullscreen_overlays import resolve_display_style

        return bool(setter(resolve_display_style(self._visualizer_setting("fullscreen_overlays"))))

    def _publish_expanded_overlay_media(self, model: Any) -> None:
        unit = self._quick_visualizer_unit
        if unit is None or unit.is_retired:
            return
        setter = getattr(unit.runtime.scene_controller, "set_visualizer_overlay_media_model", None)
        if callable(setter):
            setter(model)

    def _announce_expanded_overlay_preset(self) -> None:
        """A preset (or mode) activation completed: the preset toast shows the new preset's name."""

        unit = self._quick_visualizer_unit
        if unit is None or unit.is_retired:
            return
        announce = getattr(unit.runtime.scene_controller, "announce_visualizer_preset", None)
        if not callable(announce):
            return
        from widgets.spotify_visualizer.expanded_overlays import resolve_active_preset_display_name

        announce(resolve_active_preset_display_name(self._active_preset_name_inputs()), reveal=True)

    def _active_preset_name_inputs(self) -> dict[str, Any]:
        """Only the keys the playing preset's name is resolved from (mode, its preset index, the stored references),
        not a copy of the whole section (~8.5 ms a read on a real profile, audit G6 item 1)."""

        from widgets.spotify_visualizer.expanded_overlays import active_preset_display_name_keys

        mode = self._visualizer_setting("mode")
        section: dict[str, Any] = {}
        for key in active_preset_display_name_keys(mode):
            value = mode if key == "mode" else self._visualizer_setting(key)
            if value is not None:
                section[key] = value
        return section

    def _route_expanded_overlay_transport(self, unit: QuickDisplayUnit, key: str) -> bool:
        """A Media Controls press on the full-display Now Playing: the Media card's own transport owner, through the
        one route keyboard shortcuts take (never a second controller, never fanned out)."""

        if unit is not self._quick_visualizer_unit or unit.is_retired:
            return False
        if str(key) not in {"previous", "play", "next"}:
            return False
        state = unit.runtime.input_controller.input_state
        if not state.admission_open or state.context_menu_active:
            return False
        return self._route_quick_media_transport(unit, str(key))

    def _route_expanded_overlay_seek(self, unit: QuickDisplayUnit, fraction: float) -> bool:
        """A seek on the full-display Now Playing's seek bar (plan 1B.7g): the Media card's own seek owner, with the
        Media Controls' admission and owner order (never a second controller, never fanned out)."""

        if unit is not self._quick_visualizer_unit or unit.is_retired or self._retired:
            return False
        state = unit.runtime.input_controller.input_state
        if not state.admission_open or state.context_menu_active:
            return False
        for candidate in (unit, *(other for other in self.displays if other is not unit)):
            if not candidate.is_retired and candidate.request_media_seek(float(fraction)):
                return True
        return False

    def _expanded_display_blocks_layout(self) -> bool:
        return _takeover_blocks_layout(self)

    def _route_quick_visualizer_expand_glyph(self, unit: QuickDisplayUnit, expand: bool) -> bool:
        if unit is not self._quick_visualizer_unit or unit.is_retired:
            return False
        state = unit.runtime.input_controller.input_state
        if not state.admission_open or state.context_menu_active:
            return False
        coordinator = _takeover_coordinator(self)
        return False if coordinator is None else coordinator.glyph_pressed(unit, bool(expand))

    def _toggle_quick_visualizer_expansion_from_key(self, source: QuickDisplayUnit) -> bool:
        """The V key, pressed on ``source``: exactly a press of the Visualizer's expand/collapse glyph.

        The press goes in the direction the glyph shows and through the glyph's own route, so every rule of the glyph
        holds (a capable mode, the Visualizer's own display, no context menu, Edit or closed input, the takeover's
        fences and its persisted intent). Where the glyph is not offered the press is refused as the glyph's would be.
        """

        if self._retired or source.is_retired:
            return False
        state = source.runtime.input_controller.input_state
        if not state.admission_open or state.context_menu_active:
            return False
        unit = self._quick_visualizer_unit
        if unit is None or unit.is_retired:
            return False
        _available, expanded = unit.runtime.scene_controller.visualizer_expand_glyph
        return self._route_quick_visualizer_expand_glyph(unit, not bool(expanded))

    def _request_quick_app_volume_step_from_visualizer(self, direction: int) -> bool:
        """Route Visualizer wheel input through an already-admitted Media owner.

        The Visualizer may be CUSTOM-routed to a different display from Media, so
        same-unit assumptions are invalid. This is a bounded event dispatch only:
        prefer the current Visualizer unit, then search the remaining live units;
        never construct/mirror Media and never add a cadence owner.
        """

        step = 1 if int(direction) > 0 else -1 if int(direction) < 0 else 0
        if step == 0:
            return False
        preferred = self._quick_visualizer_unit
        units: list[QuickDisplayUnit] = []
        if preferred is not None and not preferred.is_retired:
            units.append(preferred)
        units.extend(
            unit
            for unit in self.displays
            if isinstance(unit, QuickDisplayUnit)
            and not unit.is_retired
            and unit is not preferred
        )
        for unit in units:
            if unit.request_app_volume_step(step):
                return True
        return False

    def _resolve_quick_visualizer_media_model(
        self,
        preferred_unit: QuickDisplayUnit,
    ) -> Any | None:
        """Resolve one retained Media model without requiring local presentation.

        Same-display Media remains preferred so ordinary/non-CUSTOM and ``ALL``
        routes retain their existing identity.  A CUSTOM Visualizer may live on
        another display, so the remaining active units are then searched in
        their stable manager order.  This only discovers an already-admitted
        presentation; it never constructs or mirrors a Media card.
        """

        units = [preferred_unit]
        units.extend(
            unit for unit in self.displays if unit is not preferred_unit
        )
        for unit in units:
            presentation = unit.presenter.presentation_for_widget_id("media")
            if presentation is None:
                continue
            model = getattr(presentation, "model", None)
            if model is None:
                raise RuntimeError("Quick Media presentation has no model authority")
            return model
        return None

    def _bind_quick_visualizer_media(self, model: Any) -> None:
        """Bind canonical retained Media playback state to the sole owner."""

        changed = getattr(model, "stateChanged", None)
        if changed is None or not hasattr(changed, "connect"):
            raise RuntimeError("Quick Media model has no state-change authority")
        changed.connect(self._sync_quick_visualizer_playback)
        self._quick_visualizer_media_model = model
        self._sync_quick_visualizer_playback()
        if _takeover_coordinator(self) is not None:
            self._publish_expanded_overlay_media(model)

    def _sync_quick_visualizer_playback(self) -> None:
        owner = self._quick_visualizer_owner
        model = self._quick_visualizer_media_model
        if owner is None or model is None:
            return
        playing = (
            str(getattr(model, "playbackState", "unknown")).lower()
            == "playing"
        )
        observed_ts = authored_now()
        if is_viz_diagnostics_enabled():
            previous = getattr(self, "_quick_visualizer_diag_last_playing", None)
            if previous is None or bool(previous) != playing:
                logger.debug(
                    "[VIS_PLAYBACK_EDGE] stage=T0 mode=%s playing=%s ts=%.6f",
                    owner.controller.mode_id,
                    playing,
                    observed_ts,
                )
            self._quick_visualizer_diag_last_playing = playing
        owner.set_playing(playing, observed_ts=observed_ts)

    def _disconnect_quick_visualizer_media_route(self) -> None:
        """Detach the sole retained Media -> visualizer playback action route."""

        model = self._quick_visualizer_media_model
        if model is not None:
            changed = getattr(model, "stateChanged", None)
            if changed is not None and hasattr(changed, "disconnect"):
                try:
                    changed.disconnect(self._sync_quick_visualizer_playback)
                except (RuntimeError, TypeError):
                    logger.debug(
                        "[SPOTIFY_VIS] Media route already detached during retirement"
                    )
            # The full-display Now Playing reads the same model: it goes with the route.
            unit = self._quick_visualizer_unit
            setter = getattr(getattr(getattr(unit, "runtime", None), "scene_controller", None),
                             "set_visualizer_overlay_media_model", None)
            if callable(setter) and not bool(getattr(unit, "is_retired", True)):
                setter(None)
        self._quick_visualizer_media_model = None

    def _resolve_quick_visualizer_layout_profile(
        self, target_mode: str,
    ) -> tuple[
        tuple[float, float, float, float], tuple[float, float] | None, object
    ] | None:
        """Resolve one target family pose from the sole CUSTOM authority."""

        from rendering.custom_layout_session import normalize_viewport_extent
        from rendering.quick.custom_layout_hydration import (
            resolve_committed_visualizer_rect,
            resolve_visualizer_custom_entry,
        )
        from widgets.spotify_visualizer.presentation_orientation import (
            CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY,
            CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY,
        )

        unit = self._quick_visualizer_unit
        owner = self._quick_visualizer_owner
        if unit is None or owner is None:
            raise RuntimeError("visualizer profile activation has no admitted display owner")
        if owner.presentation_runtime is not unit.runtime:
            raise RuntimeError("visualizer profile display disagrees with presentation runtime")
        ordinary_runtime = getattr(owner, "ordinary_presentation_runtime", unit.runtime)
        screen = ordinary_runtime.window.bound_screen
        layout = getattr(self, "_quick_custom_layout_owner", None)
        if layout is not None and layout.is_editing and layout.session is not None:
            from core.settings.visualizer_mode_registry import get_visualizer_layout_profile
            profile = get_visualizer_layout_profile(target_mode)
            staged = next((entry for entry in layout.session.items()
                           if entry.model_identity == "spotify_visualizer"
                           and entry.source_key.geometry_variant == profile
                           and not entry.profile_parked and not entry.removed), None)
            if staged is not None:
                rect = staged.current_global_rect
                screen_geom = screen.geometry()
                return (
                    (float(rect.x() - screen_geom.x()), float(rect.y() - screen_geom.y()),
                     float(rect.width()), float(rect.height())),
                    staged.current_viewport_extent,
                    staged.current_size_payload.get("content_rotation_by_mode", {}),
                )
        # Keep transient legacy interpretation tied to the startup family until
        # the normal mode/CUSTOM Save boundary canonicalizes it. A missing
        # sibling uses its fitted baseline rather than cloning the old pose.
        entry = resolve_visualizer_custom_entry(
            self._widgets_config_snapshot,
            screen,
            target_mode,
            legacy_layout_profile=getattr(owner, "_legacy_layout_profile", None),
        )
        if entry is None:
            return None
        local_rect = resolve_committed_visualizer_rect(
            entry, screen.geometry().size()
        )
        return (
            (
                float(local_rect.x()),
                float(local_rect.y()),
                float(local_rect.width()),
                float(local_rect.height()),
            ),
            normalize_viewport_extent(entry.size_payload.get("viewport_extent")),
            entry.size_payload.get(
                CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY,
                entry.size_payload.get(CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY, 0),
            ),
        )

    def _transfer_quick_visualizer_unit(self, target: QuickDisplayUnit) -> bool:
        """Move the single visualizer to ``target`` through the host binding's transaction."""

        coordinator = _takeover_coordinator(self)
        # The takeover's own transfer (a display glyph, plan 1B.12) is the one move admitted while layout waits: it
        # runs inside the reducer's transfer transaction, so it is not reported back to it.
        own = coordinator is not None and coordinator.transfer_in_flight
        if _takeover_blocks_layout(self) and not own:
            raise RuntimeError("visualizer display transfer refused while the view is display-wide")
        moved = _visualizer_host_binding(self).transfer(target)
        if moved and coordinator is not None:
            if not own:
                coordinator.display_transferred()
            self._publish_expanded_overlays()
        return moved

    def _release_quick_visualizer_routes(
        self,
        unit: QuickDisplayUnit | None = None,
    ) -> bool:
        """Drop manager routing references; the chosen unit owns retirement."""

        return _visualizer_host_binding(self).release_routes(unit)

    def _quick_ordinary_family_adapters(self):
        """Build one generation's family adapters with weak product-action routes.

        Retained presentations emit semantic actions only. DisplayManager owns the
        product persistence/URL consequences, but adapters must not keep a strong
        manager reference alive through display -> presenter -> binder ownership.
        """

        from rendering.quick.widgets.family_binder import (
            default_ordinary_family_adapters,
        )

        manager_ref = weakref.ref(self)
        generation = self._runtime_generation

        def _persist_clock_mode(
            widget_id: str,
            display_identity: str,
            mode: str,
            geometry: object,
            size_payload: Mapping[str, object],
        ) -> None:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._runtime_generation != generation
            ):
                return
            manager._persist_quick_clock_mode_override(
                widget_id,
                display_identity,
                mode,
                geometry=geometry,
                size_payload=size_payload,
            )

        def _open_reddit(widget_id: str, url: str) -> bool:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._runtime_generation != generation
            ):
                return False
            return manager._open_quick_reddit_url(widget_id, url)

        def _open_feed(widget_id: str, url: str) -> bool:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._runtime_generation != generation
            ):
                return False
            return manager._open_quick_feed_url(widget_id, url)

        def _open_steam(widget_id: str, action_kind: str, target: str) -> bool:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._runtime_generation != generation
            ):
                return False
            return manager._open_quick_steam_target(
                widget_id,
                action_kind,
                target,
            )

        def _open_settings_target(target_id: str) -> bool:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._runtime_generation != generation
            ):
                return False
            target = str(target_id or "").strip()
            if not target:
                return False
            if manager._fullscreen_edit_holds_draft("Settings"):
                return False
            if manager._quick_custom_layout_owner.is_active:
                manager.cancel_custom_layout_session()
            manager.settings_target_requested.emit(target)
            return True

        def _open_gmail_inbox() -> bool:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._runtime_generation != generation
            ):
                return False
            from core.gmail.gmail_deeplinks import gmail_inbox_url
            from core.windows.secure_url_launcher import open_url

            interactive = _links_open_in_place()
            opened = bool(open_url(
                gmail_inbox_url(),
                prefer_direct=interactive,
                fallback=interactive,
                source="gmail:inbox",
            ))
            if opened and not interactive:
                manager._on_exit_requested()
            return opened

        def _gmail_browser_opened() -> None:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._runtime_generation != generation
            ):
                return
            if not _links_open_in_place():
                manager._on_exit_requested()

        return default_ordinary_family_adapters(
            clock_mode_toggle=_persist_clock_mode,
            reddit_open_requested=_open_reddit,
            feed_open_requested=_open_feed,
            steam_open_requested=_open_steam,
            gmail_open_inbox_requested=_open_gmail_inbox,
            gmail_browser_opened=_gmail_browser_opened,
            settings_target_requested=_open_settings_target,
        )

    def _persist_quick_clock_mode_override(
        self,
        widget_id: str,
        display_identity: str,
        mode: str,
        *,
        geometry: object | None = None,
        size_payload: Mapping[str, object] | None = None,
    ) -> None:
        """Persist one retained Clock's per-display mode and CUSTOM variant.

        The shared ``display_mode`` setting remains the authored baseline. Runtime
        double-click writes only the matching screen override. If this Clock is
        CUSTOM-positioned, the exact target mode rect + resize-derived font scale
        are committed under that mode's independent geometry variant as well.
        Behavior never leaks into the geometry payload.
        """

        if self._retired:
            return
        settings = self.settings_manager
        normalized_widget_id = str(widget_id or "")
        identity = str(display_identity or "").strip()
        if (
            settings is None
            or normalized_widget_id not in {"clock", "clock2", "clock3"}
            or not identity
        ):
            return

        from PySide6.QtCore import QRect

        from core.widget_product_actions import update_clock_display_mode_override
        from rendering.custom_layout_contract import (
            CustomLayoutEntry,
            canonicalize_screen_layout_bucket,
            clamp_local_rect_to_bounds,
            get_screen_signature,
            load_custom_layout_map,
            normalize_local_rect,
            set_screen_layout_entry,
            write_custom_layout_map,
        )
        from rendering.quick.widgets.clock import normalize_clock_display_mode
        from rendering.widget_descriptors import is_custom_position_selected_for_widget

        normalized_mode = normalize_clock_display_mode(mode)
        widgets, mode_changed = update_clock_display_mode_override(
            settings.get_widgets_map(),
            widget_id=normalized_widget_id,
            display_identity=identity,
            normalized_mode=normalized_mode,
        )

        geometry_changed = False
        if (
            geometry is not None
            and is_custom_position_selected_for_widget(normalized_widget_id, widgets)
        ):
            # CUSTOM's edit transaction owns working geometry. The edit overlay
            # normally consumes Clock double-clicks; if one leaks through, do not
            # bypass Save/Cancel by mutating committed geometry behind the session.
            if self._quick_custom_layout_owner.is_active:
                logger.debug(
                    "[CLOCK] Deferred CUSTOM variant persistence during active edit "
                    "widget=%s display=%s mode=%s",
                    normalized_widget_id,
                    identity,
                    normalized_mode,
                )
            else:
                live_screen = next(
                    (
                        screen
                        for screen in QGuiApplication.screens()
                        if get_screen_signature(screen) == identity
                    ),
                    None,
                )
                if live_screen is None:
                    logger.warning(
                        "[CLOCK] Could not resolve display for CUSTOM variant "
                        "widget=%s display=%s mode=%s",
                        normalized_widget_id,
                        identity,
                        normalized_mode,
                    )
                else:
                    try:
                        local = clamp_local_rect_to_bounds(
                            QRect(
                                int(round(float(getattr(geometry, "x")))),
                                int(round(float(getattr(geometry, "y")))),
                                max(1, int(round(float(getattr(geometry, "width"))))),
                                max(1, int(round(float(getattr(geometry, "height"))))),
                            ),
                            live_screen.geometry().size(),
                        )
                    except (TypeError, ValueError, AttributeError):
                        logger.warning(
                            "[CLOCK] Invalid CUSTOM target geometry "
                            "widget=%s display=%s mode=%s geometry=%r",
                            normalized_widget_id,
                            identity,
                            normalized_mode,
                            geometry,
                        )
                    else:
                        custom_map = load_custom_layout_map(widgets)
                        signature = canonicalize_screen_layout_bucket(
                            custom_map, live_screen
                        ) or identity
                        payload = (
                            dict(size_payload)
                            if isinstance(size_payload, Mapping)
                            else {}
                        )
                        payload.pop("display_mode", None)
                        payload.pop("geometry_variant", None)
                        if "font_size" in payload:
                            try:
                                payload["font_size"] = max(
                                    8, int(payload["font_size"])
                                )
                            except (TypeError, ValueError):
                                payload.pop("font_size", None)
                        set_screen_layout_entry(
                            custom_map,
                            signature,
                            normalized_widget_id,
                            CustomLayoutEntry(
                                widget_id=normalized_widget_id,
                                geometry_variant=normalized_mode,
                                rect=normalize_local_rect(
                                    local, live_screen.geometry().size()
                                ),
                                size_payload=payload,
                                resize_mode="clock_font",
                            ),
                        )
                        write_custom_layout_map(widgets, custom_map)
                        geometry_changed = True

        if not mode_changed and not geometry_changed:
            return

        settings.set_widgets_map(widgets, emit_change=False)
        settings.save()

        # Keep this generation's detached routing/config snapshot coherent so a
        # later owner-local operation cannot re-publish stale Clock state before
        # the next full Settings snapshot is taken.
        self._widgets_config_snapshot = dict(widgets)
        logger.info(
            "[CLOCK] Persisted Quick per-display mode%s "
            "widget=%s display=%s mode=%s",
            " + CUSTOM variant" if geometry_changed else "",
            normalized_widget_id,
            identity,
            normalized_mode,
        )

    def _open_quick_reddit_url(self, widget_id: str, url: str) -> bool:
        """Route one admitted Reddit URL through the existing product authority.

        Dashboard/diagnostic builds remain interactive and open directly. The ordinary
        saver uses the existing secure URL launcher, then exits normally after a
        successful handoff; helper readiness never gates saver teardown.
        """

        if self._retired:
            return False
        from rendering.runtime_input import runtime_pointer_input_is_suppressed

        if runtime_pointer_input_is_suppressed(
            "redditOpenRequested",
            screen_index="?",
        ):
            logger.info(
                "[REDDIT] Quick URL action suppressed across runtime/edit boundary "
                "widget=%s",
                str(widget_id or "reddit"),
            )
            return False
        normalized_url = str(url or "").strip()
        if not normalized_url:
            return False

        from core.windows.secure_url_launcher import open_url

        from core.widget_product_actions import (
            dispatch_reddit_url_product_action,
        )

        interactive = _links_open_in_place()

        def _open(target: str) -> bool:
            return bool(
                open_url(
                    target,
                    prefer_direct=interactive,
                    source=f"reddit:{str(widget_id or 'reddit')}",
                )
            )

        opened = dispatch_reddit_url_product_action(
            normalized_url,
            opener=_open,
            request_saver_exit=self._on_exit_requested,
            interactive_build=interactive,
        )
        if opened:
            logger.info(
                "[REDDIT] Quick URL action admitted widget=%s route=%s",
                str(widget_id or "reddit"),
                "interactive" if interactive else "screensaver-handoff",
            )
        return bool(opened)

    def _open_quick_feed_url(self, widget_id: str, url: str) -> bool:
        """Route one admitted Feed HTTP(S) item through product authority."""

        if self._retired:
            return False
        from rendering.runtime_input import runtime_pointer_input_is_suppressed

        if runtime_pointer_input_is_suppressed(
            "feedOpenRequested",
            screen_index="?",
        ):
            logger.info(
                "[FEEDS] Quick URL action suppressed across runtime/edit boundary "
                "widget=%s",
                str(widget_id or "feeds_custom_1"),
            )
            return False
        normalized_url = str(url or "").strip()
        if not normalized_url:
            return False

        from core.windows.secure_url_launcher import open_url
        from core.widget_product_actions import dispatch_feed_url_product_action

        interactive = _links_open_in_place()

        def _open(target: str) -> bool:
            return bool(
                open_url(
                    target,
                    prefer_direct=interactive,
                    source=f"feed:{str(widget_id or 'feeds_custom_1')}",
                )
            )

        opened = dispatch_feed_url_product_action(
            normalized_url,
            opener=_open,
            request_saver_exit=self._on_exit_requested,
            interactive_build=interactive,
        )
        if opened:
            logger.info(
                "[FEEDS] Quick URL action admitted widget=%s route=%s",
                str(widget_id or "feeds_custom_1"),
                "interactive" if interactive else "screensaver-handoff",
            )
        return bool(opened)

    def _open_quick_steam_target(
        self,
        widget_id: str,
        action_kind: str,
        target_value: str,
    ) -> bool:
        """Route a validated Steam semantic action outside retained QML."""

        if self._retired:
            return False
        from rendering.runtime_input import runtime_pointer_input_is_suppressed

        if runtime_pointer_input_is_suppressed(
            "steamOpenRequested",
            screen_index="?",
        ):
            logger.info(
                "[STEAM] Quick external action suppressed across runtime/edit "
                "boundary widget=%s kind=%s",
                str(widget_id or "steam"),
                str(action_kind or "unknown"),
            )
            return False

        from core.steam.links import (
            friend_message_target,
            friend_profile_target,
            normalize_steam_id,
            store_target,
            news_article_target,
            news_hub_target,
        )
        from core.widget_product_actions import dispatch_steam_link_product_action
        from core.windows.secure_url_launcher import open_steam_target

        kind = str(action_kind or "").strip().lower()
        if kind == "copy_steam_id":
            steam_id = normalize_steam_id(target_value)
            if steam_id is None:
                logger.warning(
                    "[STEAM] Rejected invalid clipboard action widget=%s",
                    str(widget_id or "steam"),
                )
                return False
            try:
                clipboard = QGuiApplication.clipboard()
                if clipboard is None:
                    return False
                clipboard.setText(steam_id)
            except Exception:
                logger.warning(
                    "[STEAM] Clipboard action failed widget=%s",
                    str(widget_id or "steam"),
                    exc_info=True,
                )
                return False
            logger.info(
                "[STEAM] Copied private Friend Pulse identifier widget=%s",
                str(widget_id or "steam"),
            )
            return True
        if kind == "friend_message":
            target = friend_message_target(target_value)
        elif kind == "friend_profile":
            target = friend_profile_target(target_value)
        elif kind == "store":
            target = store_target(target_value)
        elif kind == "news_hub" and widget_id == "steam_progress":
            # Exact, numeric app-bound index only. Never accept a caller-supplied
            # arbitrary URL or untrusted redirect from the QML action boundary.
            import re
            value = target_value if type(target_value) is str else ""
            hub_match = re.fullmatch(
                r"https://store\.steampowered\.com/news/app/([1-9][0-9]{0,9})/",
                value,
            )
            target = news_hub_target(int(hub_match[1])) if hub_match else None
            if target is not None and target.browser_url != value:
                target = None
        elif kind == "news_article" and widget_id == "steam_progress":
            # The private model already verified the app/news association.
            # Independently enforce Steam-only article shape at the final
            # action boundary; never infer a /view/ event ID from the API GID.
            import re
            value = target_value if isinstance(target_value, str) else ""
            store = re.fullmatch(
                r"https://store\.steampowered\.com/news/app/([1-9][0-9]*)/view/([0-9]{1,32})",
                value,
            )
            community_app = re.fullmatch(
                r"https://steamcommunity\.com/app/([1-9][0-9]*)/announcements/detail/([0-9]{1,32})",
                value,
            )
            community_game = re.fullmatch(
                r"https://steamcommunity\.com/games/[A-Za-z0-9_-]{1,80}/announcements/detail/([0-9]{1,32})",
                value,
            )
            externalpost = re.fullmatch(
                r"https://(?:steamstore-a\.akamaihd\.net|store\.steampowered\.com)/news/externalpost/([A-Za-z0-9_-]{1,80}(?:%20[A-Za-z0-9_-]+)*)/([0-9]{1,32})",
                value,
            )
            if store or community_app:
                match = store or community_app
                target = news_article_target(int(match[1]), match[2], value)
            elif community_game:
                # Vanity names do not expose an AppID. The source model did
                # the AppID-specific admission; the helper independently
                # verifies the restricted Steam article host/path here.
                target = news_article_target(1, community_game[1], value)
            elif externalpost:
                # The private source verified the AppID association. The
                # externalpost URL carries no AppID, but its exact Steam-owned
                # host/path and API GID remain independently validated here.
                target = news_article_target(1, externalpost[2], value)
            else:
                target = None
        else:
            target = None
        if target is None:
            logger.warning(
                "[STEAM] Rejected invalid external action widget=%s kind=%s",
                str(widget_id or "steam"),
                kind or "unknown",
            )
            return False

        interactive = _links_open_in_place()
        opened = dispatch_steam_link_product_action(
            target,
            opener=lambda resolved: bool(
                open_steam_target(
                    resolved,
                    source=f"steam:{str(widget_id or 'steam')}:{kind}",
                )
            ),
            request_saver_exit=self._on_exit_requested,
            interactive_build=interactive,
        )
        if opened:
            logger.info(
                "[STEAM] Quick external action admitted widget=%s kind=%s route=%s",
                str(widget_id or "steam"),
                kind,
                "interactive" if interactive else "screensaver-handoff",
            )
        return bool(opened)

    def _create_display_for_screen(
        self,
        screen_index: int,
        *,
        show_immediately: bool = True,
    ) -> Optional[QuickDisplayUnit]:
        """
        Create the authoritative Quick display unit for a specific screen.
        
        Args:
            screen_index: Screen index
        """
        try:
            screens = QGuiApplication.screens()
            if not 0 <= int(screen_index) < len(screens):
                raise IndexError(f"screen index out of range: {screen_index}")
            factory = self._quick_scene_factory
            if factory is None:
                raise RuntimeError("Quick scene factory is unavailable")
            display = create_quick_display_unit(
                screen=screens[int(screen_index)],
                screen_index=int(screen_index),
                runtime_generation=int(self._runtime_generation or 0),
                scene_factory=factory,
                window_policy=self._quick_window_policy(),
                ctrl_coordinator=self._quick_ctrl_coordinator,
                interaction_mode_enabled=self._interaction_mode_enabled(),
                custom_layout_active_provider=self._quick_custom_layout_active,
                adapters=self._quick_ordinary_family_adapters(),
            )
            self._connect_quick_runtime(display, startup_generation=self._display_startup_generation)
            screen = screens[int(screen_index)]
            display.bind_families(
                widgets_config=self._widgets_config_snapshot,
                shadow_values=self._shadow_values_snapshot,
                thread_manager=self._thread_manager,
                committed_rect_resolver=lambda widget_id, live_screen=screen: (
                    resolve_quick_committed_geometry(
                        self._widgets_config_snapshot,
                        live_screen,
                        widget_id,
                    )
                ),
                committed_entry_resolver=lambda widget_id, live_screen=screen: (
                    resolve_quick_committed_entry(
                        self._widgets_config_snapshot,
                        live_screen,
                        widget_id,
                    )
                ),
                committed_variant_state_resolver=(
                    lambda widget_id, variant, live_screen=screen: (
                        resolve_quick_committed_variant_state(
                            self._widgets_config_snapshot,
                            live_screen,
                            widget_id,
                            geometry_variant=variant,
                        )
                        if widget_id in {"clock", "clock2", "clock3"}
                        else None
                    )
                ),
            )
            apply_quick_committed_payloads(
                display,
                self._widgets_config_snapshot,
            )
            self._configure_quick_auxiliary(display)
            self._refresh_quick_context_menu(display)
            if not self._display_power_on:
                display.runtime.set_display_power(False)
            if self._widget_work_held():
                display.runtime.scene_controller.set_ordinary_widgets_held(True)
            if self._pause_state.paused:
                display.runtime.scene_controller.set_paused_shield(True)
            self.displays.append(display)
            self._refresh_quick_visualizer_transfer_glyphs()
            logger.info("Quick display unit created for screen %d" % screen_index)
            if show_immediately:
                self._show_display_widget(display)
            return display
        except Exception as e:
            logger.error("Failed to create display for screen %d: %s" % (screen_index, e), exc_info=True)
            return None

    def _show_display_widget(self, display: QuickDisplayUnit, *, startup_generation: int | None = None) -> bool:
        """Show a fully-bound authoritative Quick display unit."""
        try:
            display.show_on_screen()
            if startup_generation is not None:
                self._mark_display_startup_ready(display, startup_generation)
            return True
        except Exception as e:
            screen_index = getattr(display, "screen_index", "?")
            logger.error(
                "Failed to show display for screen %s: %s",
                screen_index,
                e,
                exc_info=True,
            )
            try:
                self._disconnect_quick_visualizer_media_route()
                self._begin_quick_unit_retirement(display)
            except Exception:
                logger.error(
                    "[DISPLAY_MANAGER] Failed to retire display after show failure",
                    exc_info=True,
                )
            else:
                self._release_quick_visualizer_routes(display)
                if display in self.displays:
                    self.displays.remove(display)
            if startup_generation is not None and startup_generation == self._display_startup_generation:
                expected = self._display_startup_ready_expected
                was_pending = id(display) in expected
                expected.discard(id(display))
                self._emit_display_startup_ready_if_complete(startup_generation)
                # The removed display no longer holds its siblings' gates.
                self._evaluate_authoritative_first_frames()
                self._evaluate_startup_reveal()
                # A shown display stays in the expected set, so an empty set after this failure means every
                # display of this startup generation failed to show. Said once, last, by the failure that emptied it.
                if was_pending and not expected and not self._retired:
                    logger.error(
                        "[DISPLAY] No display could be shown for startup generation %s", startup_generation
                    )
                    self.no_display_shown.emit(startup_generation)
            return False

    def _mark_display_startup_ready(self, display: QuickDisplayUnit, generation: int) -> None:
        """Record that one display finished generation-scoped startup setup."""

        if generation != self._display_startup_generation:
            logger.debug(
                "[DISPLAY] Ignoring stale startup-ready signal screen=%s generation=%s current=%s",
                getattr(display, "screen_index", "?"),
                generation,
                self._display_startup_generation,
            )
            return
        if display not in self.displays:
            logger.debug(
                "[DISPLAY] Ignoring startup-ready for removed display screen=%s generation=%s",
                getattr(display, "screen_index", "?"),
                generation,
            )
            return

        key = id(display)
        self._display_startup_ready_seen.add(key)
        expected = self._display_startup_ready_expected
        readiness = display.runtime.scene_readiness
        logger.info(
            "[DISPLAY] Quick startup display ready screen=%s generation=%s qml_root=%s admission=%s ready=%d/%d",
            getattr(display, "screen_index", "?"),
            generation,
            readiness.qml_root_created,
            readiness.admission_open,
            len(self._display_startup_ready_seen.intersection(expected)),
            len(expected),
        )

        self._emit_display_startup_ready_if_complete(generation)

    def _emit_display_startup_ready_if_complete(self, generation: int) -> None:
        expected = self._display_startup_ready_expected
        if not expected:
            return
        if self._display_startup_ready_emitted_generation == generation:
            return
        if not expected.issubset(self._display_startup_ready_seen):
            return

        self._display_startup_ready_emitted_generation = generation
        logger.info("[DISPLAY] Startup generation ready for image replay generation=%s", generation)
        self.displays_ready.emit(generation)

    def _cleanup_excess_displays(self) -> None:
        """Clean up displays for screens that no longer exist."""
        screen_count = len(QGuiApplication.screens())
        
        while len(self.displays) > screen_count:
            display = self.displays.pop()
            if not isinstance(display, QuickDisplayUnit):
                raise RuntimeError("display collection member is not a Quick display unit")
            self._disconnect_quick_visualizer_media_route()
            self._begin_quick_unit_retirement(display)
            self._release_quick_visualizer_routes(display)
            logger.info("Removed excess display runtime")
    
    def _on_exit_requested(self) -> None:
        """Handle exit request from any display."""
        logger.info("Exit requested from display widget")
        self.exit_requested.emit()

    def _selected_destination_screen_indices(self) -> set[int]:
        """Return screen identities owned by the destination collection."""

        return {
            int(getattr(display, "screen_index", position))
            for position, display in enumerate(self.displays)
        }

    def _reset_quick_transition_batch(self) -> None:
        self._quick_transition_batch_spec = None
        self._quick_transition_batch_seed = None
        self._quick_transition_spec_resolved = False
        self._quick_batch_crossfade_screens = frozenset()
        self._quick_transition_paths.clear()
        self._quick_batch_expected_screens.clear()
        self._quick_batch_published_screens.clear()

    def _begin_quick_transition_batch(
        self,
        expected_screens: Set[int] | None = None,
    ) -> None:
        """Open one accepted destination-image batch exactly once."""

        self._cancel_idle_transition_warmup()
        if self._transition_work_pending:
            if expected_screens:
                self._quick_batch_expected_screens.update(
                    int(screen) for screen in expected_screens
                )
            return
        if self._quick_transition_paths or self.has_running_transition():
            raise RuntimeError(
                "cannot admit a new image batch while a Quick transition is active"
            )
        self._reset_quick_transition_batch()
        self._quick_batch_expected_screens = {
            int(screen)
            for screen in (
                expected_screens
                if expected_screens is not None
                else self._selected_destination_screen_indices()
            )
        }
        # Coverage is read once, here: a display covered after this batch opened keeps the authored effect for it
        # (it then runs under the card and finishes intact), one uncovered after it keeps its Crossfade.
        self._quick_batch_crossfade_screens = self.crossfade_screens()
        self._transition_work_pending = True

    def _finish_quick_transition_batch_if_complete(self) -> bool:
        """Close the batch after every admitted destination is authoritative."""

        if not self._transition_work_pending:
            return False
        if self._quick_transition_paths or self.has_running_transition():
            return False
        if not self._quick_batch_expected_screens.issubset(
            self._quick_batch_published_screens
        ):
            return False
        self._transition_work_pending = False
        self._reset_quick_transition_batch()
        self.transition_batch_idle.emit()
        return True

    def set_random_transition_selection(
        self,
        selection: RandomTransitionSelection | None,
    ) -> None:
        """Adopt the engine's Random pick for batches resolved from now on."""

        if selection is not None and not isinstance(
            selection,
            RandomTransitionSelection,
        ):
            raise TypeError("selection must be a RandomTransitionSelection")
        self._random_transition_selection = selection

    def set_control_hint_memory(self, shown_modes: set[str]) -> None:
        """Adopt the session's control-hint memory (plan 1D.12 C) before any display binds.

        One plain set for the life of the saver session: mode switches, display moves, Expanded re-admission and new
        runtime generations (Settings opened from the saver) read it; nothing persists it.
        """

        if not isinstance(shown_modes, set):
            raise TypeError("shown_modes must be a set")
        self._control_hint_shown_modes = shown_modes

    def _resolve_quick_transition_batch_spec(
        self,
    ) -> ResolvedQuickTransitionSpec | None:
        """Resolve Settings intent once, then share it across this batch.

        Every batch has a seed: the one reserved while idle, else a fresh draw. Each display's run takes
        ``_display_transition_spec``'s copy of this spec, its run seeds re-drawn from that seed and the display.
        """

        if not self._quick_transition_spec_resolved:
            seed, self._next_batch_seed = self._next_batch_seed, None
            if seed is None:
                seed = random.getrandbits(64)
            self._quick_transition_batch_spec = resolve_quick_transition_spec(
                self.settings_manager,
                random_selection=self._random_transition_selection,
                random_source=random.Random(seed),
            )
            self._quick_transition_batch_seed = seed
            self._quick_transition_spec_resolved = True
            self._prepare_transition_run_geometry(self._quick_transition_batch_spec, seed, self.displays)
        return self._quick_transition_batch_spec

    @staticmethod
    def _display_seed_key(display: object) -> str:
        """The display's stable identity key (``get_screen_signature``, the one display moves bind to), never its
        index; empty when the unit has no live runtime."""

        try:
            identity = getattr(getattr(display, "runtime", None), "display_identity", None)
        except RuntimeError:
            return ""  # a retired unit
        return str(getattr(identity, "screen_key", "") or "")

    def _display_transition_spec(
        self,
        display: object,
        spec: ResolvedQuickTransitionSpec | None,
        batch_seed: int | None,
    ) -> ResolvedQuickTransitionSpec | None:
        """One display's copy of a batch spec: its own run seeds (plan 1D.15), the batch's type and Settings. The
        display under the Expanded Visualizer runs the batch as a Crossfade of the batch's duration (plan 01 E0,
        option C): the same request path, timing and accounting, only the effect differs."""

        if spec is not None and int(getattr(display, "screen_index", -1)) in self._crossfade_only_screens():
            return spec.as_crossfade()
        if spec is None or batch_seed is None or not spec.has_run_seed:
            return spec
        key = self._display_seed_key(display)
        if not key:
            logger.warning(
                "[TRANSITION] Display has no stable identity; its run keeps the batch seed screen=%s",
                getattr(display, "screen_index", None),
            )
            return spec
        return spec.for_display(batch_seed, key)

    def prepare_next_transition(self, random_selection: RandomTransitionSelection | None) -> None:
        """Reserve and prepare the next run only once the whole batch is idle.

        CPU geometry uses the existing COMPUTE owner. GPU preparation uses
        serial Qt NoStage render jobs, which do NOT request scene repaints.
        """

        if self.has_transition_work_pending() or not self._authoritative_first_frame_emitted:
            return
        if self._next_batch_seed is None:
            self._next_batch_seed = random.getrandbits(64)
        try:
            spec = resolve_quick_transition_spec(
                self.settings_manager,
                random_selection=random_selection,
                random_source=random.Random(self._next_batch_seed),
            )
        except Exception:
            logger.debug("[TRANSITION] Next transition not resolved for warm-up", exc_info=True)
            return
        if spec is None:
            return
        parameters = dict(spec.parameters)
        generation = self._runtime_generation
        reserved_seed = self._next_batch_seed
        if (self._idle_warm_seed == reserved_seed
                and self._idle_warm_generation == generation
                and self._idle_warm_transition_id == spec.transition_id
                and self._idle_warm_parameters == parameters
                and self._idle_warm_order == tuple(self.displays)):
            return  # no duplicate geometry submission, module import or GL job
        # Geometry is per display now (its own seed): the first display's here, each next one's when the spaced chain
        # reaches it (_on_idle_warm_step_finished), so the idle gap never builds more than one set at a time.
        self._prepare_transition_run_geometry(spec, reserved_seed, self.displays[:1])
        # The renderer module's import (its shader text build) is the chain's first unit, not a burst here: the
        # display's step runs it at a spaced, already-rendered frame (BackgroundRenderItem.schedule_warm_step).
        self._cancel_idle_transition_warmup()
        self._idle_warm_seed = reserved_seed
        self._idle_warm_generation = generation
        self._idle_warm_order = tuple(self.displays)
        self._idle_warm_transition_id = spec.transition_id
        self._idle_warm_parameters = parameters
        self._idle_warm_spec = spec
        self._arm_next_idle_warm_step()

    def _cancel_idle_transition_warmup(self) -> None:
        """Cancel the owned delay and invalidate results without touching active GL work."""
        shot, self._idle_warm_shot = self._idle_warm_shot, None
        if shot is not None:
            cancel = getattr(shot, "cancel", None)
            if callable(cancel):
                cancel()
        for display in self._idle_warm_order:
            cancel = getattr(display, "cancel_transition_warm_up", None)
            if callable(cancel):
                try:
                    cancel()
                except (RuntimeError, AttributeError):
                    pass  # a retired Quick unit already invalidated the node
        self._idle_warm_serial += 1
        self._idle_warm_ticket = -1
        self._idle_warm_seed = None
        self._idle_warm_spec = None
        self._idle_warm_order = ()
        self._idle_warm_index = 0
        self._idle_warm_steps = 0
        # Each display's node cancels its own queued job when a run starts or
        # its scene graph is invalidated. An in-flight job completes normally.

    def _idle_warm_valid(self, serial: int) -> bool:
        return bool(
            serial == self._idle_warm_serial
            and not self._retired
            and self._idle_warm_seed is not None
            and self._idle_warm_generation == self._runtime_generation
            and self._next_batch_seed == self._idle_warm_seed
            and self._idle_warm_order
            and all(display in self.displays for display in self._idle_warm_order)
            and not self.has_transition_work_pending()
        )

    def _arm_next_idle_warm_step(self) -> None:
        """Arm one generation-owned GUI continuation via ThreadManager.

        Bind the actual QObject owner and runtime generation instead of
        handing the timer service an anonymous closure with no ownership.
        """
        scheduler = self._thread_manager
        shot = getattr(scheduler, "single_shot", None)
        if not callable(shot):
            self._cancel_idle_transition_warmup()
            return
        try:
            handle = shot(
                IDLE_TRANSITION_WARM_STEP_SPACING_MS,
                self._admit_idle_warm_step,
                self._idle_warm_serial,
            )
            if handle is None or not getattr(handle, "active", True):
                self._cancel_idle_transition_warmup()
            else:
                self._idle_warm_shot = handle
        except Exception:
            logger.exception("[TRANSITION] Idle GL preparation scheduling failed")
            self._cancel_idle_transition_warmup()

    @Slot(int)
    def _admit_idle_warm_step(self, serial: int) -> None:
        """GUI owner: admit one GL operation only for the current reservation."""
        self._idle_warm_shot = None
        if not self._idle_warm_valid(serial):
            return
        if self._idle_warm_index >= len(self._idle_warm_order):
            self._cancel_idle_transition_warmup()
            return
        display = self._idle_warm_order[self._idle_warm_index]
        self._idle_warm_serial += 1
        ticket = self._idle_warm_serial
        self._idle_warm_ticket = ticket
        request = getattr(display, "schedule_transition_warm_step", None)
        admitted = False
        try:
            if callable(request):
                # The display warms its own run (its own seed, so its own geometry upload).
                own = self._display_transition_spec(display, self._idle_warm_spec, self._idle_warm_seed)
                admitted = bool(request(
                    # A covered display warms the Crossfade it will run, never the authored effect.
                    self._idle_warm_transition_id if own is None else own.transition_id,
                    self._idle_warm_parameters if own is None else dict(own.parameters),
                    self._idle_warm_reporter, ticket,
                ))
        except Exception:
            logger.debug("[TRANSITION] Idle GL warm-up step not admitted", exc_info=True)
        if not admitted:
            self._on_idle_warm_step_finished(ticket, True)

    @Slot(int, bool)
    def _on_idle_warm_step_finished(self, ticket: int, done: bool) -> None:
        """GUI-thread completion; only now may another display touch GL."""
        if ticket != self._idle_warm_ticket or not self._idle_warm_valid(ticket):
            return
        self._idle_warm_steps += 1
        advanced = False
        if done or self._idle_warm_steps >= IDLE_TRANSITION_WARM_MAX_STEPS_PER_DISPLAY:
            self._idle_warm_index += 1
            self._idle_warm_steps = 0
            advanced = True
        if self._idle_warm_index >= len(self._idle_warm_order):
            logger.debug("[TRANSITION] Idle NoStage preparation completed for all displays")
            self._cancel_idle_transition_warmup()
        else:
            if advanced:
                # The chain reached the next display: its own geometry set, one unit for this spaced step.
                self._prepare_transition_run_geometry(
                    self._idle_warm_spec, self._idle_warm_seed,
                    self._idle_warm_order[self._idle_warm_index:self._idle_warm_index + 1],
                )
            self._arm_next_idle_warm_step()

    def _prepare_transition_run_geometry(
        self,
        spec: ResolvedQuickTransitionSpec | None,
        batch_seed: int | None,
        displays: Iterable[object],
    ) -> None:
        """Build per-run fracture geometry on COMPUTE while the batch images process.

        Each of ``displays`` (in order: the next to run first) gets its own set, keyed by its own run seed and render
        aspect, in one COMPUTE task that builds them one after another. A set already prepared or in flight is not
        built again.

        The spec resolves in the pre-queue preflight, well before any display
        starts the run. The render thread uploads the prepared bytes, waits
        briefly for this preparation if it is still in flight, or builds the
        identical bytes itself. The key's aspect must be the renderer's own
        (the background item's size, i.e. the R-63 window, not the monitor
        rectangle), or every run misses and builds on the render thread.
        """

        if spec is None or not has_run_geometry(spec.transition_id):
            return
        submit = getattr(self._thread_manager, "submit_compute_task", None)
        if not callable(submit):
            return
        jobs: list[tuple[dict[str, object], float]] = []
        for display in displays:
            render_size = getattr(display, "transition_logical_size", None)
            if not callable(render_size):
                continue
            try:
                width, height = render_size()
            except Exception:
                logger.debug("[TRANSITION] Render size unavailable for geometry preparation", exc_info=True)
                continue
            if width > 0.0 and height > 0.0:
                own = self._display_transition_spec(display, spec, batch_seed)
                if own.transition_id != spec.transition_id:
                    continue  # the covered display's Crossfade has no run geometry
                jobs.append((dict(own.parameters), width / height))
        if not jobs:
            return
        try:
            submit(
                prepare_display_run_geometry,
                spec.transition_id,
                tuple(jobs),
                spec.direction,
                category="transition_geometry",
            )
        except Exception:
            logger.debug("[TRANSITION] Geometry preparation not submitted", exc_info=True)

    def has_admissible_transition_for_open_batch(self) -> bool:
        """Validate transition availability before producer queue mutation.

        The initial base frame legitimately has no source and therefore needs no
        transition.  Once any selected display owns image state, the already-open
        image batch must resolve one concrete transition spec before the engine is
        allowed to advance queue/history truth.
        """

        if not self._transition_work_pending:
            return False
        if not self.has_presented_image():
            return True
        try:
            return self._resolve_quick_transition_batch_spec() is not None
        except Exception:
            logger.exception(
                "[TRANSITION] Open image batch failed transition preflight"
            )
            return False

    def _present_quick_captured_image(
        self,
        display: object,
        destination: PresentationImage,
        image_path: str,
        *,
        implicit_expected_screens: Set[int] | None = None,
    ) -> str:
        """Publish or transition one already-detached image through a destination unit."""

        if not isinstance(destination, PresentationImage):
            raise TypeError("destination must be detached PresentationImage state")

        screen_index = int(getattr(display, "screen_index"))

        current_image = getattr(display, "current_image", None)
        publish = getattr(display, "present_captured_image", None)
        start_transition = getattr(display, "start_transition", None)
        if not all(
            callable(operation)
            for operation in (current_image, publish, start_transition)
        ):
            raise TypeError("display unit has no Quick image/transition contract")

        # Image-change admission is transactional at the engine/manager seam.
        # Reaching publication while this display still owns an active transition
        # is therefore an invariant failure: never cancel/snap that run merely to
        # make room for a newer image.  The active destination must finish intact;
        # the newer request is rejected before queue mutation by the batch owner.
        if bool(getattr(display, "has_running_transition")()):
            raise RuntimeError(
                f"screen {screen_index} still owns an active Quick transition "
                "during admitted image publication"
            )

        if not self._transition_work_pending:
            self._begin_quick_transition_batch(
                implicit_expected_screens or {screen_index}
            )

        source = current_image()
        if source is None:
            publish(destination)
            self._quick_batch_published_screens.add(screen_index)
            # Close the final first-frame batch before publishing authoritative
            # readiness.  Replacement-runtime reseeding runs synchronously from
            # that readiness signal and must observe genuinely idle batch state;
            # otherwise a direct first frame would wait forever for a transition
            # completion event that cannot exist.
            self._finish_quick_transition_batch_if_complete()
            self._on_image_displayed(screen_index, image_path)
            return "base_published"

        startup_desktop_transition = (
            screen_index in self._startup_desktop_seed_screens
            and screen_index not in self.current_images
        )
        spec = (
            self._startup_desktop_crossfade_spec()
            if startup_desktop_transition
            else self._resolve_quick_transition_batch_spec()
        )
        if spec is None:
            # Once a source image exists, a missing/invalid transition is not
            # permission to flash the destination directly.  Keep the current
            # image authoritative and fail the batch loudly; startup with no
            # source remains the only legitimate direct-publication path above.
            logger.error(
                "[TRANSITION] Image batch has no admissible transition; "
                "destination withheld screen=%s image=%s",
                screen_index,
                image_path,
            )
            raise RuntimeError(
                f"screen {screen_index} image batch has no admissible transition"
            )
        if not startup_desktop_transition:
            # This display's own run seeds (plan 1D.15); the native route takes them in the same request. Under the
            # Expanded Visualizer, or while paused, the run is the batch's Crossfade (plan 01 E0, option C; step 13.3).
            spec = self._display_transition_spec(display, spec, self._quick_transition_batch_seed)
            if screen_index in self._quick_batch_crossfade_screens:
                logger.info(
                    "[TRANSITION][BATCH] %s screen=%s runs Crossfade duration_ms=%s (batch effect %s)",
                    "paused" if self._pause_state.paused else "covered",
                    screen_index,
                    spec.duration_ms,
                    getattr(self._quick_transition_batch_spec, "transition_id", None),
                )

        request = spec.build_request(
            runtime_generation=int(self._runtime_generation or 0),
            source_image=source,
            destination_image=destination,
        )
        if not startup_desktop_transition and len(self._quick_batch_expected_screens) > 1:
            # The producer starts later displays after the authored long
            # stagger. Extend only that display's request by the identical
            # offset; do not mutate the shared Random/spec/settings authority.
            ordered = sorted(self._quick_batch_expected_screens)
            if screen_index in ordered:
                extra_ms = ordered.index(screen_index) * TRANSITION_STAGGER_MS
                if extra_ms:
                    request = replace(request, duration_ms=request.duration_ms + extra_ms)
        start_transition(request)
        if startup_desktop_transition:
            logger.info(
                "[STARTUP_DESKTOP] Crossfade admitted screen=%s duration_ms=%s",
                screen_index,
                spec.duration_ms,
            )
        self._quick_transition_paths[screen_index] = str(image_path or "")
        self._quick_batch_published_screens.add(screen_index)
        return "transition_started"

    def _on_quick_transition_finalized(
        self,
        display: QuickDisplayUnit,
        completion: object,
    ) -> None:
        """Commit image/accounting truth only after destination finalization."""

        screen_index = int(display.screen_index)
        image_path = self._quick_transition_paths.pop(screen_index, None)
        current = display.current_image()
        destination_identity = str(
            getattr(completion, "destination_image_identity", "") or ""
        )
        if (
            image_path is not None
            and current is not None
            and current.identity == destination_identity
        ):
            self._on_image_displayed(screen_index, image_path)
        elif image_path is not None and not self._retired:
            logger.error(
                "[TRANSITION] Finalized destination was not installed "
                "screen=%s expected=%s current=%s",
                screen_index,
                destination_identity,
                getattr(current, "identity", None),
            )
        # Reconcile whole-batch ownership before notifying downstream readiness
        # consumers.  The final display completion is the event that makes
        # transition work genuinely idle, allowing prefetch to resume without a
        # 100 ms polling loop.
        self._finish_quick_transition_batch_if_complete()
        self.transition_completed.emit(screen_index)
    
    def _on_image_displayed(self, screen_index: int, image_path: str) -> None:
        """Handle one authoritative authored image becoming fully displayed."""
        self._startup_desktop_seed_screens.discard(int(screen_index))
        self.current_images[screen_index] = image_path
        self._authoritative_first_frame_screens.add(int(screen_index))
        logger.debug(f"Image displayed on screen {screen_index}: {image_path}")
        self._evaluate_authoritative_first_frames()
        readiness = self._quick_readiness_by_screen.get(int(screen_index))
        if readiness is not None and self._startup_reveal_admits(int(screen_index), readiness):
            self._mark_startup_reveal_ready(int(screen_index))

    def _startup_reveal_admits(self, screen_index: int, readiness: QuickSceneReadiness) -> bool:
        """The reveal's one rule for one display, on every backend: its scene
        is presentable and presented a frame, its background drew a photo
        (the native core's background layer, or the degraded display's image
        node, ``QuickSceneReadiness.background_drawn``), and its first
        authored wallpaper was displayed (``_on_image_displayed``). Without
        the last two the widgets would fade in over black or the desktop
        (N5.2h audit item 1). The decision is logged once per display.
        """

        if not (
            readiness.scene_presentable
            and readiness.frame_presented
            and readiness.background_drawn
            and screen_index in self._authoritative_first_frame_screens
        ):
            return False
        if screen_index not in self._startup_reveal_screens:
            from rendering.quick.bootstrap import quick_backend_api

            logger.info(
                "[STARTUP_REVEAL] Display ready: its first wallpaper is "
                "displayed and its background drew it screen=%s "
                "generation=%s backend=%s",
                screen_index,
                int(self._runtime_generation or 0),
                quick_backend_api(),
            )
        return True

    def _startup_awaited_screens(self) -> Set[int]:
        """Selected screens this generation's startup gates still wait for."""

        return {
            int(getattr(display, "screen_index", -1))
            for display in self.displays
        } - self._startup_failed_screens

    def _evaluate_authoritative_first_frames(self) -> None:
        expected = self._startup_awaited_screens()
        if (
            not self._authoritative_first_frame_emitted
            and expected
            and expected.issubset(self._authoritative_first_frame_screens)
        ):
            self._authoritative_first_frame_emitted = True
            self.authoritative_first_frames_ready.emit(
                int(self._runtime_generation or 0)
            )

    def _prime_quick_startup_desktop_sources(
        self,
        pending_displays: list[QuickDisplayUnit],
    ) -> None:
        """Capture the visible desktop once and seed each hidden Quick scene.

        The windows are still hidden at this boundary, so ``QScreen.grabWindow(0)``
        captures what the operator is actually looking at rather than recursively
        capturing SRPSS. The seed is presentation-only and is explicitly excluded
        from queue/history/current-image authority. No timer or steady-state owner
        is introduced; the immutable capture is released by the first transition.
        """

        self._startup_desktop_seed_screens.clear()
        if not self._desktop_startup_crossfade_enabled:
            logger.debug(
                "[STARTUP_DESKTOP] Desktop staging skipped for replacement runtime "
                "generation=%s",
                self._runtime_generation,
            )
            return

        for display in pending_displays:
            if display.is_retired:
                continue
            screen = display.runtime.window.bound_screen
            if screen is None:
                logger.error(
                    "[STARTUP_DESKTOP] No QScreen available for startup capture "
                    "screen=%s; first image will use the explicit no-seed path",
                    display.screen_index,
                )
                continue
            try:
                desktop = screen.grabWindow(0)
            except Exception:
                logger.error(
                    "[STARTUP_DESKTOP] Desktop capture raised screen=%s; "
                    "first image will use the explicit no-seed path",
                    display.screen_index,
                    exc_info=True,
                )
                continue
            if desktop.isNull() or desktop.width() <= 0 or desktop.height() <= 0:
                logger.error(
                    "[STARTUP_DESKTOP] Desktop capture was null screen=%s; "
                    "first image will use the explicit no-seed path",
                    display.screen_index,
                )
                continue
            seed = capture_startup_desktop_pixmap(
                desktop,
                screen_index=int(display.screen_index),
            )
            display.present_captured_image(seed)
            self._startup_desktop_seed_screens.add(int(display.screen_index))
            logger.info(
                "[STARTUP_DESKTOP] Seeded hidden Quick scene screen=%s "
                "pixels=%sx%s dpr=%.3f",
                display.screen_index,
                desktop.width(),
                desktop.height(),
                float(desktop.devicePixelRatio()),
            )

    @staticmethod
    def _startup_desktop_crossfade_spec() -> ResolvedQuickTransitionSpec:
        """Return the fixed one-session desktop -> first-wallpaper transition."""

        return ResolvedQuickTransitionSpec(
            transition_id="crossfade",
            requested_name="Crossfade",
            selected_from_random=False,
            duration_ms=QUICK_STARTUP_DESKTOP_CROSSFADE_DURATION_MS,
            direction=None,
            parameters=(),
        )

    def _apply_quick_startup_reveal_opacity(
        self,
        opacity: float,
        *,
        screens: frozenset[int] | None = None,
    ) -> int:
        """Apply the startup gate to ``screens`` (all displays when ``None``).

        Family-authored fades are never rewritten; each display's host stores
        its own gate, so a root admitted later inherits that display's value.
        """

        affected = 0
        for display in tuple(self.displays):
            if display.is_retired:
                continue
            if screens is not None and int(display.screen_index) not in screens:
                continue
            affected += len(display.presenter.set_startup_reveal_opacity(opacity))
            try:
                if display.runtime.scene_controller.set_visualizer_startup_reveal_opacity(
                    opacity
                ):
                    affected += 1
            except (RuntimeError, TypeError, ValueError):
                logger.warning(
                    "[STARTUP_REVEAL] Failed visualizer startup gate screen=%s",
                    display.screen_index,
                    exc_info=True,
                )
        return affected

    def _prepare_quick_startup_reveal(
        self,
        pending_displays: list[QuickDisplayUnit],
    ) -> None:
        """Prime all admitted retained widgets at opacity zero before first show."""

        self._cancel_quick_startup_reveal()
        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)

        def _opacity_sink(opacity: float) -> int:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or int(manager._runtime_generation or 0) != generation
            ):
                return 0
            # Priming closes every display; once started, the shared fade
            # drives only its cohort and never a stalled sibling.
            return manager._apply_quick_startup_reveal_opacity(
                opacity,
                screens=manager._startup_reveal_cohort,
            )

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_opacity_sink,
            duration_ms=QUICK_STARTUP_REVEAL_DURATION_MS,
            parent=self,
        )
        coordinator.completed.connect(self._on_quick_startup_reveal_finished)
        self._quick_startup_reveal = coordinator
        target_count = coordinator.prime()
        logger.info(
            "[STARTUP_REVEAL] Primed coordinated retained reveal "
            "generation=%s displays=%d families=%d",
            generation,
            len(pending_displays),
            target_count,
        )

    def _mark_startup_reveal_ready(self, screen_index: int) -> None:
        """Start the coordinated reveal once every selected display is ready.

        A display that becomes ready after the shared reveal started without it
        gets its own one-shot reveal instead of joining (or restarting) the
        shared fade.
        """

        screen = int(screen_index)
        self._startup_reveal_screens.add(screen)
        if self._startup_reveal_started:
            self._start_late_display_reveal(screen)
            return
        self._evaluate_startup_reveal()

    def _evaluate_startup_reveal(self, *, stall_deadline_expired: bool = False) -> None:
        """Reveal together, but never hold ready displays behind a stalled sibling.

        The reveal waits for every selected, non-failed display. When at least
        one display is ready and another is not, one generation-fenced one-shot
        deadline bounds the wait; on expiry the shared reveal starts for the
        ready displays only and the stall is reported. A stalled display's
        widgets stay closed until it is ready on its own
        (``_start_late_display_reveal``).
        """

        if self._startup_reveal_emitted or self._startup_reveal_started:
            return
        expected = self._startup_awaited_screens()
        ready = expected & self._startup_reveal_screens
        if not expected or not ready:
            return
        stalled = expected - ready
        if stalled:
            if not stall_deadline_expired:
                self._arm_startup_reveal_stall_deadline()
                return
            logger.warning(
                "[STARTUP_REVEAL][FALLBACK] Revealing ready displays without a "
                "stalled sibling generation=%s ready=%s stalled=%s deadline_ms=%d",
                int(self._runtime_generation or 0),
                sorted(ready),
                sorted(stalled),
                QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS,
            )

        self._startup_reveal_started = True
        self._startup_reveal_cohort = frozenset(ready)
        coordinator = self._quick_startup_reveal
        if coordinator is None:
            # Defensive no-animation shape: completion must still reflect the
            # actual readiness gate rather than being emitted per display.
            self._on_quick_startup_reveal_finished(
                int(self._runtime_generation or 0)
            )
            return

        logger.info(
            "[STARTUP_REVEAL] Starting coordinated retained reveal "
            "generation=%s displays=%d families=%d",
            int(self._runtime_generation or 0),
            len(expected),
            coordinator.target_count,
        )
        coordinator.start()

    def _start_late_display_reveal(self, screen_index: int) -> None:
        """Give one display that missed the shared reveal its own one-shot fade.

        Same coordinator type and duration as the shared reveal, scoped to this
        display's gate; the shared fade and its lifecycle completion are not
        touched. Idempotent per display and generation.
        """

        cohort = self._startup_reveal_cohort
        if (
            self._retired
            or self._quick_startup_reveal is None
            or cohort is None
            or screen_index in cohort
            or screen_index in self._late_startup_reveals
        ):
            return
        generation = int(self._runtime_generation or 0)
        manager_ref = weakref.ref(self)
        screens = frozenset({screen_index})

        def _opacity_sink(opacity: float) -> int:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or int(manager._runtime_generation or 0) != generation
            ):
                return 0
            return manager._apply_quick_startup_reveal_opacity(opacity, screens=screens)

        def _on_completed(completed_generation: int) -> None:
            logger.info(
                "[STARTUP_REVEAL] Late display reveal complete generation=%s screen=%s",
                completed_generation,
                screen_index,
            )

        coordinator = QuickStartupRevealCoordinator(
            runtime_generation=generation,
            opacity_sink=_opacity_sink,
            duration_ms=QUICK_STARTUP_REVEAL_DURATION_MS,
            parent=self,
        )
        coordinator.completed.connect(_on_completed)
        self._late_startup_reveals[screen_index] = coordinator
        logger.info(
            "[STARTUP_REVEAL] Late display ready; starting its own reveal "
            "generation=%s screen=%s shared_cohort=%s",
            generation,
            screen_index,
            sorted(cohort),
        )
        coordinator.start()

    def _arm_startup_reveal_stall_deadline(self) -> None:
        """Arm the one bounded reveal wait for this startup generation."""

        if self._startup_reveal_deadline_armed:
            return
        self._startup_reveal_deadline_armed = True
        manager_ref = weakref.ref(self)
        startup_generation = self._display_startup_generation

        def _expire() -> None:
            manager = manager_ref()
            if (
                manager is None
                or manager._retired
                or manager._display_startup_generation != startup_generation
            ):
                return
            manager._evaluate_startup_reveal(stall_deadline_expired=True)

        _expire._srpss_runtime_generation = self._runtime_generation
        from core.threading.manager import ThreadManager

        scheduler = self._thread_manager or ThreadManager
        scheduler.single_shot(QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS, _expire)

    def _on_quick_startup_reveal_finished(self, generation: int) -> None:
        """Publish lifecycle completion only after the shared fade actually ends."""

        if (
            self._retired
            or self._startup_reveal_emitted
            or int(generation) != int(self._runtime_generation or 0)
        ):
            return
        self._startup_reveal_emitted = True
        logger.info(
            "[STARTUP_REVEAL] Coordinated retained reveal complete generation=%s",
            generation,
        )
        from rendering.quick.bootstrap import report_upscalers
        report_upscalers()      # started with the first activation, normally settled by now
        self.startup_reveal_completed.emit(int(generation))

    def _cancel_quick_startup_reveal(self) -> None:
        """Retire the generation's shared and late reveals without false completion."""

        late_reveals = tuple(self._late_startup_reveals.values())
        self._late_startup_reveals = {}
        self._startup_reveal_cohort = None
        for late in late_reveals:
            late.cancel()
            late.deleteLater()
        coordinator = self._quick_startup_reveal
        self._quick_startup_reveal = None
        if coordinator is None:
            return
        try:
            coordinator.completed.disconnect(self._on_quick_startup_reveal_finished)
        except (RuntimeError, TypeError):
            pass
        coordinator.cancel()
        coordinator.deleteLater()
    
    def set_process_supervisor(self, supervisor) -> None:
        """Retain the process owner used by admitted generation services."""

        self._process_supervisor = supervisor
        owner = self._quick_visualizer_owner
        if owner is not None:
            owner.controller.process_supervisor = supervisor
    
    def _display_for_screen_index(self, screen_index: int) -> object | None:
        """Return the selected Quick display bound to ``screen_index``."""

        for position, display in enumerate(self.displays):
            if int(getattr(display, "screen_index", position)) == int(screen_index):
                return display
        return None

    def present_processed_presentation_image(
        self,
        screen_index: int,
        presentation_image: PresentationImage,
        image_path: str,
    ) -> str:
        """Publish compute-owned detached image state without GUI pixel copying."""

        display = self._display_for_screen_index(screen_index)
        if display is None:
            raise IndexError(f"no selected display for screen index {screen_index}")
        return self._present_quick_captured_image(
            display,
            presentation_image,
            image_path,
        )
    
    def show_error(self, message: str, screen_index: Optional[int] = None) -> None:
        """
        Show error message on display(s).
        
        Args:
            message: Error message
            screen_index: Specific screen, or None for all screens
        """
        if screen_index is not None:
            display = self._display_for_screen_index(screen_index)
            if display is not None:
                logger.error(
                    "[DISPLAY] Runtime error for screen %s: %s",
                    screen_index,
                    message,
                )
        else:
            for display in self.displays:
                logger.error(
                    "[DISPLAY] Runtime error for screen %s: %s",
                    getattr(display, "screen_index", "?"),
                    message,
                )
    
    def clear_all(self) -> None:
        """Clear all displays (removes image but keeps windows visible)."""
        self._cancel_idle_transition_warmup()
        for display in self.displays:
            display.clear()
        self.current_images.clear()
        self._startup_desktop_seed_screens.clear()
        self._transition_work_pending = False
        self._reset_quick_transition_batch()
        logger.info("All displays cleared")

    def quiesce_all(self) -> None:
        """Suppress late display/widget work before clear/hide/cleanup proceeds."""
        for display in self.displays:
            display.quiesce()
        logger.info("All displays quiesced")
        from rendering.quick.bootstrap import report_upscalers
        report_upscalers(frames=True)
    
    def hide_all(self) -> None:
        """Hide all display widgets (for showing dialogs on top)."""
        for display in self.displays:
            display.hide()
        logger.info("All displays hidden")
    
    def show_all(self) -> None:
        """Show all Quick display windows after dialogs close."""
        for display in self.displays:
            display.show_on_screen()
        logger.info("All displays shown")
    
    def set_display_mode(self, mode: DisplayMode) -> None:
        """
        Change display mode for all screens.
        
        Args:
            mode: New display mode
        """
        self.display_mode = mode
        logger.info(f"Display mode changed to {mode} for all screens")
    
    def set_same_image_mode(self, enabled: bool) -> None:
        """
        Enable/disable same image mode.
        
        Args:
            enabled: True = same image on all screens, False = different images
        """
        self.same_image_mode = enabled
        logger.info(f"Same image mode: {enabled}")
    
    def set_dimming_all_displays(self, enabled: bool, opacity: float) -> None:
        """
        Update dimming on ALL displays.
        
        Called when dimming is toggled via context menu to ensure all displays
        stay synchronized.
        
        Args:
            enabled: True to enable dimming, False to disable
            opacity: Dimming opacity 0.0-1.0
        """
        for display in self.displays:
            try:
                display.runtime.auxiliary_controller.set_dimming(enabled, opacity)
            except Exception as e:
                logger.debug("[DISPLAY_MANAGER] Exception suppressed: %s", e)
        logger.debug("Dimming updated on all %d displays: enabled=%s, opacity=%.0f%%",
                     len(self.displays), enabled, opacity * 100)
    
    def get_display_count(self) -> int:
        """Get number of active displays."""
        return len(self.displays)

    def snapshot_processing_descriptors(
        self,
    ) -> tuple[DisplayProcessingDescriptor, ...]:
        """Return immutable per-display inputs without exposing presenter objects."""

        targets: list[DisplayProcessingDescriptor] = []
        for display in self.displays:
            snapshot = getattr(display, "processing_descriptor", None)
            if not callable(snapshot):
                raise TypeError(
                    "display collection member has no processing-target contract"
                )
            target = snapshot(self.display_mode)
            if not isinstance(target, DisplayProcessingDescriptor):
                raise TypeError(
                    "display unit returned an invalid processing-target snapshot"
                )
            targets.append(target)
        return tuple(targets)

    def has_presented_image(self) -> bool:
        """Return whether any selected display has accepted current image state."""

        if self.current_images:
            return True
        for display in self.displays:
            screen_index = int(getattr(display, "screen_index", -1))
            if screen_index in self._startup_desktop_seed_screens:
                continue
            runtime = getattr(display, "runtime", None)
            scene = getattr(runtime, "scene_controller", None)
            if scene is not None and getattr(scene, "presentation_image", None) is not None:
                return True
        return False

    def wake_media_runtime(self) -> int:
        """Wake every owned neutral Media runtime service from idle."""

        awakened = 0
        for display in self.displays:
            runtime = getattr(display, "runtime", None)
            runtime_manager = getattr(runtime, "widget_runtime_manager", None)
            service_getter = getattr(runtime_manager, "get_widget_service", None)
            service = service_getter("media") if callable(service_getter) else None
            wake = getattr(service, "wake_from_idle", None)
            if callable(wake):
                wake()
                awakened += 1
        return awakened

    def describe_display_states(self) -> tuple[dict[str, Any], ...]:
        """Return bounded runtime diagnostics without exposing display owners."""

        states: list[dict[str, Any]] = []
        for display in self.displays:
            try:
                describe = getattr(display, "describe_runtime_state", None)
                if callable(describe):
                    state = describe()
                else:
                    runtime = getattr(display, "runtime", None)
                    runtime_describe = getattr(runtime, "describe_runtime_state", None)
                    state = runtime_describe() if callable(runtime_describe) else None
            except Exception as exc:
                # Lifecycle snapshots are telemetry, never teardown authority. A
                # poisoned/deleted Qt wrapper must be visible in diagnostics but
                # cannot prevent the actual generation destruction from running.
                screen_index = getattr(display, "screen_index", "?")
                logger.exception(
                    "[LIFECYCLE] Display-state diagnostic failed screen=%s; "
                    "continuing teardown",
                    screen_index,
                )
                state = {
                    "screen_index": screen_index,
                    "diagnostic_error": f"{type(exc).__name__}: {exc}",
                }
            if isinstance(state, dict):
                states.append(state)
        return tuple(states)

    def describe_resource_ownership(self) -> dict[str, Any]:
        """Aggregate Quick-native display ownership for lifecycle sidecars."""

        count_fields = (
            "display_units",
            "quick_runtimes",
            "quick_windows",
            "runtime_managers",
            "family_presentations",
            "visualizer_owners",
            "first_frames_ready",
        )
        by_generation: dict[str, dict[str, Any]] = {}
        for display in self.displays:
            snapshot = display.resource_ownership_snapshot(
                first_frame_ready=(
                    display.screen_index in self._authoritative_first_frame_screens
                )
            )
            generation_key = str(snapshot["runtime_generation"])
            counts = by_generation.setdefault(
                generation_key,
                {
                    **{field: 0 for field in count_fields},
                    "visualizer_identities": [],
                },
            )
            for field in count_fields:
                counts[field] += int(snapshot[field])
            identities = snapshot["visualizer_identities"]
            if isinstance(identities, list):
                counts["visualizer_identities"].extend(
                    identities[: 8 - len(counts["visualizer_identities"])]
                )

        return {
            "display_manager_id": id(self),
            "by_generation": by_generation,
        }

    def collect_runtime_retirement_roots(
        self,
    ) -> tuple[list[QObject], list[object]]:
        """Collect exact Quick-generation roots for the replacement barrier."""
        from engine.runtime_destruction import qobject_descendants

        qobjects: list[QObject] = []
        python_owners: list[object] = []

        def _append_unique(values: list[object], candidate: object | None) -> None:
            if candidate is None:
                return
            candidate_id = id(candidate)
            if any(id(value) == candidate_id for value in values):
                return
            values.append(candidate)

        def _append_qobject_tree(candidate: object | None) -> None:
            if not isinstance(candidate, QObject):
                return
            _append_unique(qobjects, candidate)
            try:
                # Never findChildren: it re-parents the wrappers it returns, which outlive their objects.
                for child in qobject_descendants(candidate):
                    _append_unique(qobjects, child)
            except (RuntimeError, TypeError):
                logger.debug(
                    "[LIFECYCLE_BARRIER] Could not enumerate children for %s",
                    type(candidate).__name__,
                    exc_info=True,
                )

        _append_qobject_tree(self)
        for display in self.displays:
            roots = getattr(display, "runtime_retirement_roots", None)
            if not callable(roots):
                raise TypeError(
                    "display collection member has no retirement-root contract"
                )
            display_qobjects, display_python_owners = roots()
            for root in display_qobjects:
                _append_qobject_tree(root)
            for owner in display_python_owners:
                _append_unique(python_owners, owner)

        return qobjects, python_owners
    
    def get_screen_count(self) -> int:
        """Get number of detected screens."""
        return len(QGuiApplication.screens())
    
    def get_display_info(self) -> List[dict]:
        """
        Get information about all displays.
        
        Returns:
            List of display info dicts
        """
        result: list[dict] = []
        for display in self.displays:
            runtime = getattr(display, "runtime", None)
            identity = getattr(runtime, "display_identity", None)
            as_dict = getattr(identity, "as_dict", None)
            if callable(as_dict):
                result.append(as_dict())
        return result
    
    def has_running_transition(self) -> bool:
        """Return True if any display currently has a running transition."""
        try:
            for display in self.displays:
                try:
                    if hasattr(display, "has_running_transition") and display.has_running_transition():
                        return True
                except Exception as e:
                    logger.debug("[DISPLAY_MANAGER] Exception suppressed: %s", e)
                    continue
        except Exception as e:
            logger.debug("[DISPLAY_MANAGER] Exception suppressed: %s", e)
            return False
        return False

    def set_transition_work_pending(
        self,
        pending: bool,
        *,
        screen_index: int | None = None,
    ) -> None:
        """Open/reconcile one accepted image batch before transition start."""

        destination_screens = self._selected_destination_screen_indices()
        if pending and destination_screens:
            expected = (
                destination_screens
                if screen_index is None
                else {int(screen_index)}
            )
            self._begin_quick_transition_batch(expected)
        elif not pending and destination_screens:
            if screen_index is not None:
                missing_screen = int(screen_index)
                self._quick_batch_expected_screens.discard(missing_screen)
                self._quick_batch_published_screens.discard(missing_screen)
            else:
                # The producer has no more displays to publish for this batch.
                # Preserve every already-started/direct destination, but do not
                # let a failed/omitted screen pin accepted-work truth forever.
                self._quick_batch_expected_screens.intersection_update(
                    self._quick_batch_published_screens
                )
            self._finish_quick_transition_batch_if_complete()
        elif not destination_screens:
            self._transition_work_pending = bool(pending)

    def crossfade_screens(self) -> frozenset[int]:
        """Screens whose image transitions run as a Crossfade: every selected screen while the saver is paused
        (design ``Pause_Controls_and_Hidden_Work.md`` decision 2: rotation keeps its interval, the effect is the cheap
        one-pass Crossfade, which still guards against burn-in), else the one the Expanded Visualizer covers. One rule,
        the pause owner's (``PauseState.crossfade_screens``).

        Plan 01 E0 (``02_E0_Covered_Display_Admission.md``), option C (operator, 30 Nov 2026): the covered display stays
        an ordinary destination of every batch (same rotation edge, queue, decode, stagger, accounting and the batch
        spec's duration) and only its effect differs, a Crossfade, so the wallpaper under a translucent card still
        changes gently while no authored effect's geometry, 3D scene or multi-pass work competes with the expanded
        Visualizer's frame. Other displays keep the authored effect. The batch reads it once as it opens
        (``_quick_batch_crossfade_screens``), so a batch already running when the pause begins or ends finishes with
        the effect it opened with; the idle warm-up reads it for the next run.
        """

        coordinator = self._expanded_display_coordinator
        unit = getattr(coordinator, "covered_unit", None) if coordinator is not None else None
        covered = () if unit is None else (int(getattr(unit, "screen_index", -1)),)
        return self._pause_state.crossfade_screens(self._selected_destination_screen_indices(), covered)

    def _crossfade_only_screens(self) -> frozenset[int]:
        """The open batch's Crossfade screens while it runs, else the current rule (the idle warm-up's next run)."""

        if self._transition_work_pending:
            return self._quick_batch_crossfade_screens
        return self.crossfade_screens()

    def has_transition_work_pending(self) -> bool:
        """Return True if image-change work is pending or any transition is running."""
        if self._transition_work_pending:
            return True
        try:
            for display in self.displays:
                try:
                    has_pending = getattr(display, "has_transition_work_pending", None)
                    if callable(has_pending) and has_pending():
                        return True
                except Exception as e:
                    logger.debug("[DISPLAY_MANAGER] Exception suppressed: %s", e)
                    continue
        except Exception as e:
            logger.debug("[DISPLAY_MANAGER] Exception suppressed: %s", e)
            return False
        return False
    
    def cleanup(self) -> None:
        """Retire every display generation through its authoritative owner."""
        self._cancel_idle_transition_warmup()
        self._cancel_quick_startup_reveal()
        # A session's PAUSED fade (and its input hold), the exit's fade-out and its reveal end with the generation they
        # belong to, and so does the pause glow's pulse.
        self._cancel_settings_paused_fade()
        self._cancel_paused_glow_pulse()
        self._cancel_wake_settle()
        self._disarm_paused_move()
        self._cancel_paused_move()
        self._paused_spot = 0
        self._paused_resumable = False
        self._overlay_controls_held = False
        self._cancel_settings_exit_fade_out(restore=False)
        self._cancel_settings_exit_reveal(open_gates=False)
        self._display_startup_generation += 1
        self._display_startup_ready_expected = set()
        self._display_startup_ready_seen = set()
        self._display_startup_ready_emitted_generation = -1
        self._authoritative_first_frame_screens.clear()
        self._authoritative_first_frame_emitted = False
        self._startup_desktop_seed_screens.clear()
        self._startup_reveal_screens.clear()
        self._startup_failed_screens.clear()
        self._startup_reveal_started = False
        self._startup_reveal_emitted = False
        self._startup_reveal_deadline_armed = False
        count = len(self.displays)
        logger.info("Cleaning up %d display runtimes", count)

        if any(not isinstance(display, QuickDisplayUnit) for display in self.displays):
            raise RuntimeError(
                "display collection contains a non-Quick production presenter"
            )

        failed_units: list[QuickDisplayUnit] = []
        cleanup_errors: list[str] = []
        self._quick_custom_layout_owner.retire()
        self._disconnect_quick_visualizer_media_route()
        for unit in tuple(self.displays):
            screen_index = int(unit.screen_index)
            try:
                if is_perf_metrics_enabled():
                    logger.info(
                        "[PERF][DISPLAY_MANAGER] cleanup_display screen=%s state=%s",
                        screen_index,
                        unit.runtime.describe_runtime_state(),
                    )
                unit.quiesce()
                # Do not call the live ``clear`` contract during runtime
                # destruction. If a transition is active, ``clear`` cancels to
                # destination and dispatches finalization callbacks into the
                # generation we are tearing down. ``close_runtime`` owns silent
                # transition terminalization and scene retirement.
                self._begin_quick_unit_retirement(unit)
                self._release_quick_visualizer_routes(unit)
            except Exception as exc:
                failed_units.append(unit)
                cleanup_errors.append(
                    f"screen={screen_index} type={type(exc).__name__} error={exc}"
                )
                logger.error(
                    "Quick display retirement failed (screen_index=%s): %s",
                    screen_index,
                    exc,
                    exc_info=True,
                )

        self.displays = failed_units
        self.current_images.clear()
        self._startup_desktop_seed_screens.clear()
        self._transition_work_pending = False
        self._reset_quick_transition_batch()
        self._quick_readiness_by_screen.clear()
        self._display_image_accounting_by_id.clear()
        self._publish_display_image_accounting()
        if cleanup_errors:
            raise RuntimeError(
                "Quick display retirement incomplete: "
                + " | ".join(cleanup_errors)
            )
        logger.info(
            "Display manager began asynchronous retirement for %d Quick units",
            count,
        )

    def retire_runtime(self) -> None:
        """Detach process-level routes and queue this retired manager for deletion.

        This terminal method is called only when the engine is replacing or
        shutting down the entire runtime generation. A Quick manager and its
        scene factory remain alive until every top-level window/runtime reports
        retirement; replacement is admitted only by the destruction barrier.
        """

        if self._retired:
            return
        self._cancel_idle_transition_warmup()
        coordinator = _takeover_coordinator(self)
        if coordinator is not None:
            coordinator.retire()
        self._retired = True
        self._cancel_quick_startup_reveal()
        self.disconnect_monitor_detection()
        self.disconnect_runtime_signal_connections()
        self._display_startup_generation += 1
        self._display_startup_ready_expected.clear()
        self._display_startup_ready_seen.clear()
        self._startup_desktop_seed_screens.clear()
        self._monitor_reconcile_pending = False
        self._monitor_resume_revalidation_pending = False
        self._transition_work_pending = False
        self._reset_quick_transition_batch()
        self._display_image_accounting_by_id.clear()
        self._publish_display_image_accounting()
        self._image_accounting_publisher_ref = None

        self._quick_custom_layout_owner.retire()
        self.settings_manager = None
        self._thread_manager = None
        self._resource_manager = None
        self._retire_manager_when_quick_complete = True
        if self._retiring_quick_units:
            return
        if self.displays:
            raise RuntimeError(
                "DisplayManager.retire_runtime() requires cleanup() to retire displays first"
            )
        self.deleteLater()

    def take_deferred_reddit_urls(self) -> list[str]:
        """Retrieve and clear deferred Reddit URLs collected during cleanup."""
        urls, self._deferred_reddit_urls = self._deferred_reddit_urls, []
        return urls

    def flush_deferred_reddit_urls(self, *, ensure_widgets_dismissed: bool = False) -> None:
        """Open any deferred Reddit URLs collected during the last cleanup.

        Build-aware behaviour:
        - **Dashboard builds**: open directly via ``QDesktopServices.openUrl()``.
        - **SCR builds**: URLs were pre-queued to ProgramData at click time.
          This flush acts as a safety-net for any URLs collected during
          cleanup that weren't pre-queued (e.g. edge-case race).
        """
        urls = self.take_deferred_reddit_urls()
        if not urls:
            return

        if ensure_widgets_dismissed:
            logger.debug("[REDDIT] Deferred flush requested after widget dismissal; no UI event pump required")

        logger.info("[REDDIT] Deferred URL flush started (count=%d)", len(urls))

        from core.dashboard import is_dashboard_build
        if is_dashboard_build():
            for url in urls:
                try:
                    opened = QDesktopServices.openUrl(QUrl(url))
                    if opened:
                        logger.info("[REDDIT] Dashboard flush opened: %s", url)
                        try:
                            from core.windows.browser_window_routing import try_bring_browser_window_to_front
                            if self._thread_manager is None or not hasattr(self._thread_manager, "single_shot"):
                                logger.warning(
                                    "[REDDIT][FALLBACK] Dashboard flush foreground preference skipped: "
                                    "ThreadManager single_shot unavailable"
                                )
                            else:
                                self._thread_manager.single_shot(
                                    800,
                                    lambda target=url: try_bring_browser_window_to_front(
                                        target,
                                        preferred_display_index=0,
                                        fallback_keywords=("reddit",),
                                    ),
                                )
                        except Exception:
                            logger.warning(
                                "[REDDIT][FALLBACK] Dashboard flush foreground preference setup failed",
                                exc_info=True,
                            )
                    else:
                        logger.warning("[REDDIT] Dashboard flush rejected: %s", url)
                except Exception:
                    logger.warning("[REDDIT] Dashboard flush failed: %s", url, exc_info=True)
        else:
            # SCR build: URLs should have been pre-queued at click time.
            # Safety-net: queue any that weren't (collected during cleanup).
            helper_bridge = reddit_helper_bridge
            if helper_bridge is not None and helper_bridge.is_bridge_available():
                for url in urls:
                    try:
                        helper_bridge.enqueue_url(url, source="flush_safety_net")
                        logger.info("[REDDIT] Safety-net queued: %s", url)
                    except Exception:
                        logger.warning("[REDDIT] Safety-net queue failed: %s", url, exc_info=True)
            else:
                logger.warning("[REDDIT] Bridge unavailable; %d URLs will be lost", len(urls))
