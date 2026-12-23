"""
Main screensaver engine - orchestrates all components.

The ScreensaverEngine is the central controller that:
- Initializes all core systems
- Manages image sources and queue
- Handles display across monitors
- Controls image rotation timing
- Processes events and user input

State Management:
    The engine uses an EngineState enum to track lifecycle state.
    This replaces the previous ad-hoc boolean flags (_running, _shutting_down, etc.)
    that caused bugs when state transitions were inconsistent.
    
    Valid state transitions:
        UNINITIALIZED -> INITIALIZING -> STOPPED
        STOPPED -> STARTING -> RUNNING
        RUNNING -> STOPPING -> STOPPED
        RUNNING -> REINITIALIZING -> RUNNING (for settings changes)
        Any state -> SHUTTING_DOWN (terminal)
"""
import sys
import threading
import weakref
import random
from enum import Enum, auto
from pathlib import Path
from typing import Callable, Optional, List, Dict, Tuple
from PySide6.QtCore import QObject, Signal, QTimer
from PySide6.QtGui import QImage

from core.events import EventSystem
from core.resources import ResourceManager
from core.threading import ThreadManager
from core.settings import SettingsManager
from core.sources.folder_paths import contains_folder, display_folder_path
from core.settings.default_contract import require_canonical_default
from core.logging.logger import get_logger
from core.process.types import WorkerType
from core.process.supervisor import ProcessSupervisor
from core.process.workers import (
    image_worker_main,
    speculative_image_worker_main,
)

from engine.display_manager import DisplayManager
from engine.image_queue import ImageQueue
from engine.image_change_trace import ImageChangePerfTrace
from engine.layout_slot_previews import PICTURES_FOLDER, LayoutSlotPictures
from sources.folder_source import FolderSource
from sources.rss.coordinator import RSSCoordinator
from sources.base_provider import ImageMetadata
from rendering.display_modes import DisplayMode
from rendering.runtime_input import suppress_runtime_pointer_input
from rendering.transition_registry import (
    canonicalize_transition_name,
    get_cycle_transition_names,
    get_transition_setting_names,
    is_transition_available_for_hw,
)
from core.settings.capability_activation import (
    get_effective_random_pool,
    is_transition_activated,
    normalize_transition_capability_state,
)
from rendering.quick.transitions.request_resolution import RandomTransitionSelection
from utils.image_cache import ImageCache
from utils.image_prefetcher import ImagePrefetcher

logger = get_logger(__name__)

_JEDI_MODE_EVENT = "widget.jedi_mode_requested"

_RANDOM_SLIDE_DIRECTIONS = ('Left to Right', 'Right to Left', 'Top to Bottom', 'Bottom to Top')
_RANDOM_WIPE_DIRECTIONS = (
    'Left to Right',
    'Right to Left',
    'Top to Bottom',
    'Bottom to Top',
    'Diagonal TL-BR',
    'Diagonal TR-BL',
)


class RandomTransitionHistory:
    """Session memory for Random rotation: current pick plus anti-repeat history.

    Random rotation must not use persisted Settings as scratch space: authored
    Slide/Wipe directions stay the user's, and a rotation costs no store copy,
    change fan-out or file rewrite.
    """

    __slots__ = ("current", "upcoming", "last_choice", "last_directions")

    def __init__(self) -> None:
        self.current: RandomTransitionSelection | None = None
        # The next rotation's pick, made as soon as the displays go idle so they can
        # warm it gradually (S11); taken by the next rotation while still in the pool.
        self.upcoming: RandomTransitionSelection | None = None
        self.last_choice: str | None = None
        self.last_directions: dict[str, str] = {}

    def reserve(self, available: list[str]) -> RandomTransitionSelection:
        """The next rotation's pick, made ahead and kept while it stays in the pool."""
        if self.upcoming is None or self.upcoming.transition_name not in available:
            self.upcoming = self._pick(available)
        return self.upcoming

    def take(self, available: list[str]) -> RandomTransitionSelection:
        """This rotation's pick: the reserved one while still in the pool, else a fresh one."""
        selection = self.reserve(available)
        self.upcoming = None
        self.current = selection
        self.last_choice = selection.transition_name
        if selection.direction is not None:
            self.last_directions[selection.transition_name] = selection.direction
        return selection

    def _pick(self, available: list[str]) -> RandomTransitionSelection:
        # Avoid immediate repeats of this session's previous pick.
        last_type = self.last_choice
        candidates = [t for t in available if t != last_type] if last_type in available else available
        choice = random.choice(candidates or available)
        # Slide/Wipe directions are picked with the transition so every display of the
        # batch shares them. They ride in the selection; the authored direction settings
        # are never overwritten.
        direction = None
        if choice == "Slide":
            direction = self._pick_direction(choice, _RANDOM_SLIDE_DIRECTIONS)
        elif choice == "Wipe":
            direction = self._pick_direction(choice, _RANDOM_WIPE_DIRECTIONS)
        return RandomTransitionSelection(transition_name=choice, direction=direction)

    def _pick_direction(self, transition_name: str, choices: tuple[str, ...]) -> str:
        last = self.last_directions.get(transition_name)
        candidates = [d for d in choices if d != last] if last in choices else list(choices)
        return random.choice(candidates)


def _transition_rotation_pool(settings_manager) -> tuple[str | None, list[str] | None]:
    """(fixed transition, None) when Random is off, else (None, effective Random pool)."""

    canonical_transitions = require_canonical_default("transitions")
    if not isinstance(canonical_transitions, dict):
        raise TypeError("canonical transitions default must be a mapping")
    transitions = settings_manager.get('transitions')
    if not isinstance(transitions, dict):
        transitions = dict(canonical_transitions)
    # Canonical activation normalization (the one authority): ensure >=1
    # activated transition and reconcile Random with an empty effective
    # pool before selecting. Persist only on an actual repair (rare).
    repaired = normalize_transition_capability_state(transitions)
    if repaired is not None:
        transitions = repaired
        settings_manager.set('transitions', transitions)
        settings_manager.save()
    # random_always is the single live random-mode authority (E2.6). A
    # legacy type="Random" is migrated once by the normalization above,
    # never treated as a second live random trigger here.
    canonical_random = bool(canonical_transitions["random_always"])
    raw_rnd = transitions.get('random_always', canonical_random)
    rnd = SettingsManager.to_bool(raw_rnd, canonical_random)
    if not rnd:
        canonical_type = str(canonical_transitions["type"])
        return canonicalize_transition_name(
            transitions.get("type", canonical_type),
            fallback=canonicalize_transition_name(canonical_type, fallback=""),
        ), None
    # Effective Random membership is centralized in capability_activation:
    # activated ∩ saved pool, with missing members repaired from canonical
    # defaults.  This engine seam adds only hardware availability.
    canonical_hw = bool(require_canonical_default("display.hw_accel"))
    try:
        hw = settings_manager.get_bool('display.hw_accel')
    except Exception as e:
        logger.debug("[ENGINE] Exception suppressed: %s", e)
        hw = canonical_hw
    return None, [
        name
        for name in get_effective_random_pool(transitions)
        if is_transition_available_for_hw(name, hw)
    ]


class EngineState(Enum):
    """Engine lifecycle states.
    
    This enum replaces the previous boolean flags (_running, _shutting_down, 
    _initialized, _display_initialized) which had complex interdependencies
    and caused bugs when state transitions were inconsistent.
    
    State Transition Diagram:
        UNINITIALIZED ──► INITIALIZING ──► STOPPED
                                              │
                                              ▼
                                          STARTING ──► RUNNING
                                              ▲            │
                                              │            ▼
                                          STOPPED ◄── STOPPING
                                              │
                                              ▼
                                       SHUTTING_DOWN (terminal)
        
        RUNNING ──► REINITIALIZING ──► RUNNING (for settings changes)
    """
    UNINITIALIZED = auto()    # Initial state before initialize()
    INITIALIZING = auto()     # During initialize()
    STOPPED = auto()          # Initialized but not running
    STARTING = auto()         # During start()
    RUNNING = auto()          # Active and displaying images
    STOPPING = auto()         # During stop() with exit_app=False
    REINITIALIZING = auto()   # During _on_sources_changed()
    SHUTTING_DOWN = auto()    # During stop() with exit_app=True (terminal)


class ScreensaverEngine(QObject):
    """
    Main screensaver engine orchestrating all components.
    
    Responsibilities:
    - Initialize and coordinate all subsystems
    - Manage image sources (folder, RSS)
    - Build and maintain image queue
    - Control image rotation timing
    - Load images asynchronously
    - Handle display across monitors
    - Process events (exit, errors, etc.)
    - Clean up resources
    
    Signals:
    - started: Engine started successfully
    - stopped: Engine stopped
    - image_changed: New image displayed (path)
    - error_occurred: Error occurred (message)
    """
    
    started = Signal()
    stopped = Signal()
    image_changed = Signal(str)  # image path
    error_occurred = Signal(str)  # error message
    
    # Class-level tracking for engine running state
    _instance_running = False
    _instance_lock = threading.Lock()
    
    @classmethod
    def _is_engine_running(cls) -> bool:
        """Check if any engine instance is currently running."""
        with cls._instance_lock:
            return cls._instance_running
    
    def __init__(self):
        """Initialize screensaver engine."""
        super().__init__()
        
        # Core systems (initialized later)
        self.event_system: Optional[EventSystem] = None
        self.resource_manager: Optional[ResourceManager] = None
        self.thread_manager: Optional[ThreadManager] = None
        self.settings_manager: Optional[SettingsManager] = None
        
        # Engine components
        self.display_manager: Optional[DisplayManager] = None
        self._refresh_transition_gate = None  # one admission owner per display generation
        # Random rotation history is session memory; it never writes Settings.
        self._random_transition_history = RandomTransitionHistory()
        # The Visualizer modes whose 3D control hint has played: session memory too, never Settings (plan 1D.12 C).
        self._control_hint_shown_modes: set[str] = set()
        self._layout_slot_pictures = None      # LayoutSlotPictures: the slots' pictures, across generations
        self.image_queue: Optional[ImageQueue] = None
        
        # Image sources
        self.folder_sources: List[FolderSource] = []
        self.rss_coordinator: Optional[RSSCoordinator] = None
        
        # State - using EngineState enum for coherent lifecycle management
        # This replaces the previous boolean flags that caused the RSS reload bug
        self._state: EngineState = EngineState.UNINITIALIZED
        self._state_lock = threading.Lock()  # Protect state transitions
        
        # Legacy compatibility properties (read-only, derived from _state)
        # These are kept for backwards compatibility but should not be set directly
        
        self._display_initialized: bool = False  # Still needed for display-specific init
        self._rotation_timer: Optional[QTimer] = None
        # Process-scoped console display power truth (core.display_power):
        # created in initialize(), retired in cleanup(), outliving every display
        # runtime generation and Settings round trip.
        self._display_power = None
        # Which of our other apps run (core.running_apps): created in initialize(), retired in cleanup().
        self._running_apps = None
        # The one pause owner (engine.pause_owner, step 13.3): every pause reason and the display power edge compose
        # here, outliving display generations; the live DisplayManager is its sink (bound at construction).
        from engine.pause_owner import PauseOwner

        self.pause_owner = PauseOwner()
        self._work_held = False             # PauseState.work_held as last applied (``_apply_work_held``)
        self.pause_owner.observe(self._apply_work_held)
        self._settings_bridge = None        # (signal, slot) of the store's change connection, kept to disconnect at cleanup
        # AUTO-PAUSE (13.6) and Auto-Resume: the triggers enter through the owner, the counters end them as a click on
        # Pause would; the settings manager is read when evaluated.
        from core.user_activity import system_idle_seconds, watch_user_activity
        from rendering.runtime_input import note_auto_resume
        from engine.auto_pause import AutoPause

        self.auto_pause = AutoPause(
            self.pause_owner, lambda key: self.settings_manager.get(key),
            schedule=self._schedule_auto_pause_deadline,
            activity=system_idle_seconds,       # the PC's own idle time, asked at the idle deadline (decision 18)
            present=self._screen_key_present,   # a lost display's return (decision 19)
            watch=watch_user_activity,          # the next input on the PC while an automatic pause holds (decision 20)
            input_taken=note_auto_resume,       # and that input does nothing else
            settle=self._begin_wake_settle,     # what ends a pause at a wake waits for the displays (decision 20)
        )
        # The application-service tier (core.application_services): created in
        # initialize(), excluded from every non-terminal stop (Settings, CUSTOM,
        # monitor topology), retired only by terminal shutdown. Generations
        # lease its services; they never own them.
        self.application_services = None
        self._current_image: Optional[ImageMetadata] = None
        # A sources.* key this engine is writing itself (see _register_collection_folder).
        self._own_sources_write: Optional[str] = None
        self._pending_monitor_replay_image: Optional[ImageMetadata] = None
        self._display_image_accounting_snapshot = {
            "generation": None,
            "total_tracked_bytes": 0,
            "resource_count": 0,
            "resources": (),
        }
        self._display_initializing: bool = False
        self._pending_displays_ready_generation: Optional[tuple[int, object, int]] = None
        self._settings_dialog_active: bool = False
        self._sources_changed_during_settings: bool = False
        # One owner-wide generation fences every delayed/worker publication.
        # It advances before runtime teardown, so callbacks from the old display
        # stack cannot publish into a newly-created stack.
        self._runtime_generation: int = 0
        self._pending_runtime_destruction_barrier = None
        self._pending_settings_request_intent = None
        self._pending_custom_layout_reload_intent = None
        self._terminal_shutdown_requested = False
        self._active_settings_dialog = None
        # The Dashboard's Settings session over a running display generation (engine/settings_session.py); None when closed.
        self._settings_session = None
        # True when an open Settings session made the reveal's GC freeze return early (settings_session retries it once).
        self._reveal_freeze_skipped_for_session = False
        self._runtime_lifecycle_event = "cold_start"
        # Hang-watchdog window of the replacement generation still on its way
        # to the coordinated reveal (engine_handlers owns arming it).
        self._replacement_watchdog_label: Optional[str] = None
        self._lifecycle_rejected_callbacks: int = 0
        self._loading_in_progress: bool = False
        self._loading_lock = threading.Lock()  # FIX: Protect loading flag from race conditions
        # Per-display image history for multi-monitor "previous" support.
        # Each entry is a list of ImageMetadata, one per display, representing
        # what was shown during that rotation.  Newest entry is at the end.
        self._display_image_history: List[List[ImageMetadata]] = []
        self._image_ban_store = None  # lazy persistent owner, not a Settings list
        self._ban_advance_pending = False  # consumed by an existing completion edge
        # Canonical list of transition types used for C-key cycling. Legacy
        # "Claw Marks" entries have been fully removed from the engine and are
        # mapped to "Crossfade" at selection time for back-compat only. The
        # Shuffle transition has been retired for v1.2 and no longer appears in
        # the active rotation.
        self._transition_types: List[str] = get_cycle_transition_names()
        self._current_transition_index: int = 0  # Will sync with settings in initialize()
        # Caching / prefetch
        self._image_cache: Optional[ImageCache] = None
        self._prefetcher: Optional[ImagePrefetcher] = None
        self._prefetch_ahead: int = int(require_canonical_default("cache.prefetch_ahead"))
        # One generation/token-scoped deferred prefetch intent.  The claim can
        # wait on an active image batch without polling; a replacement generation
        # simply supersedes an older claim rather than inheriting a stale bool.
        self._prefetch_resume_claim: tuple[int, int, str] | None = None
        self._prefetch_resume_token: int = 0
        # Background RSS refresh
        self._rss_refresh_timer: Optional[QTimer] = None
        self._rss_refresh_due = False       # a background refresh fell due while held (``_apply_work_held``)
        self._rss_merge_lock = threading.Lock()
        
        # Process Supervisor for multiprocessing workers
        self._process_supervisor: Optional[ProcessSupervisor] = None
        self._workers_waiting_for_display = False
        self._image_sources_waiting_for_display = False
        # The Visualizer's engine worker held across a display reload (engine_lifecycle; engine-worker path only).
        self._engine_worker_reload_hold: int | None = None

        logger.info("ScreensaverEngine created")
    
    # -------------------------------------------------------------------------
    # State Management - EngineState enum with thread-safe transitions
    # -------------------------------------------------------------------------
    
    @property
    def _running(self) -> bool:
        """Legacy compatibility: True if engine is in RUNNING state."""
        return self._state == EngineState.RUNNING

    def _set_display_image_accounting_snapshot(self, snapshot) -> None:
        """Accept one detached GUI-thread capture for background telemetry."""

        self._display_image_accounting_snapshot = snapshot
    
    @property
    def _initialized(self) -> bool:
        """Legacy compatibility: True if engine has been initialized."""
        return self._state not in (EngineState.UNINITIALIZED, EngineState.INITIALIZING)
    
    @property
    def _shutting_down(self) -> bool:
        """Legacy compatibility: True if engine is shutting down or stopping.
        
        This is the critical property that async tasks check to abort.
        Returns True for STOPPING and SHUTTING_DOWN states.
        Returns False for REINITIALIZING (settings changes should NOT abort RSS).
        """
        return self._state in (EngineState.STOPPING, EngineState.SHUTTING_DOWN)
    
    def _transition_state(self, new_state: EngineState, expected_from: Optional[List[EngineState]] = None) -> bool:
        """Thread-safe state transition with validation.
        
        Args:
            new_state: The state to transition to
            expected_from: Optional list of valid source states. If provided,
                          transition only succeeds if current state is in this list.
        
        Returns:
            True if transition succeeded, False if invalid transition
        """
        with self._state_lock:
            old_state = self._state
            
            # Validate transition if expected_from is specified
            if expected_from is not None and old_state not in expected_from:
                logger.warning(
                    f"Invalid state transition: {old_state.name} -> {new_state.name} "
                    f"(expected from: {[s.name for s in expected_from]})"
                )
                return False
            
            # Prevent transitions from terminal state
            if old_state == EngineState.SHUTTING_DOWN and new_state != EngineState.SHUTTING_DOWN:
                logger.warning(f"Cannot transition from SHUTTING_DOWN to {new_state.name}")
                return False
            
            self._state = new_state
            logger.info(f"Engine state: {old_state.name} -> {new_state.name}")
            return True
    
    def _get_state(self) -> EngineState:
        """Thread-safe state getter."""
        with self._state_lock:
            return self._state
    
    def _arm_replacement_watchdog(self, label: str | None = None) -> None:
        """Arm/rearm this generation's one construction-to-reveal hang owner."""
        if label is not None:
            self._replacement_watchdog_label = label
        if self._replacement_watchdog_label is not None:
            from core.diagnostics.hang_watchdog import arm
            arm(self._replacement_watchdog_label, timeout_s=20.0)

    def _end_replacement_watchdog(self, reason: str) -> None:
        """Close the replacement generation's construction-to-reveal hang window."""

        label = self._replacement_watchdog_label
        if label is None:
            return
        self._replacement_watchdog_label = None
        from core.diagnostics.hang_watchdog import disarm

        disarm(label)
        logger.debug("[LIFECYCLE] Replacement hang window closed reason=%s", reason)

    def _advance_runtime_generation(self, reason: str) -> int:
        """Invalidate all delayed publications owned by the current runtime."""
        gate = self._refresh_transition_gate
        if gate is not None:
            gate.close()
            from core.threading.refresh_transition_gate import install_gate
            install_gate(None)
            self._refresh_transition_gate = None
        # A retiring generation's reveal window closes with it; its replacement
        # arms its own.
        self._end_replacement_watchdog("generation_retired")
        with self._state_lock:
            self._runtime_generation += 1
            generation = self._runtime_generation
        logger.info(
            "[LIFECYCLE] Runtime generation advanced generation=%d reason=%s",
            generation,
            reason,
        )
        return generation

    def _capture_runtime_identity(self) -> tuple[int, object | None]:
        """Capture the generation and exact DisplayManager owning new work."""
        with self._state_lock:
            generation = self._runtime_generation
        return generation, self.display_manager

    def _is_runtime_identity_current(
        self,
        generation: int,
        display_manager: object | None,
    ) -> bool:
        """Return whether a delayed publication still belongs to this runtime."""
        with self._state_lock:
            current_generation = self._runtime_generation
            current_state = self._state
        return (
            int(generation) == current_generation
            and display_manager is self.display_manager
            and current_state not in {
                EngineState.STOPPING,
                EngineState.SHUTTING_DOWN,
                EngineState.UNINITIALIZED,
            }
        )

    def _freeze_revealed_generation(self) -> None:
        """The generation's coordinated reveal is its warm-up end: freeze the long-lived heap it built.

        Every display generation's Qt/QML wrappers, programs, settings and caches exist by its reveal; freezing them
        here takes them out of every later gen2 scan (``RuntimeGCPolicy.freeze_stable_generation``). Each generation
        is thawed again before it retires (``engine_lifecycle.teardown_display_runtime``), so a retired generation's
        cycles are never pinned past its barrier. Only a RUNNING engine freezes: a Settings pause or a replacement
        that has not revealed never does. The reveal's end is a visible frame, so nothing here walks the heap: the
        frozen count and the ``--frame-trace`` census are taken at the thaw (R-289: they stalled the just-revealed
        Visualizer ~350 ms here).
        """
        policy = getattr(self, "_gc_policy", None)
        freeze = getattr(policy, "freeze_stable_generation", None)
        if not (callable(freeze) and getattr(self._get_state(), "name", "") == "RUNNING"):
            return
        if getattr(self, "_settings_session", None) is not None:
            self._reveal_freeze_skipped_for_session = True   # the kept close retries it once (settings_session)
            return          # never a freeze while a Settings session is open (its close collects the dialog's cycles)
        self._reveal_freeze_skipped_for_session = False
        freeze()

    def _record_stale_runtime_callback(self, label: str, generation: int) -> None:
        self._lifecycle_rejected_callbacks += 1
        logger.info(
            "[LIFECYCLE] Rejected stale runtime callback label=%s callback_generation=%d current_generation=%d",
            label,
            generation,
            self._runtime_generation,
        )
    def _is_state(self, *states: EngineState) -> bool:
        """Thread-safe check if current state is one of the given states."""
        with self._state_lock:
            return self._state in states
    
    def initialize(self) -> bool:
        """
        Initialize all engine components.
        
        State transition: UNINITIALIZED -> INITIALIZING -> STOPPED
        
        Returns:
            True if initialization successful, False otherwise
        """
        # Validate and transition state
        if not self._transition_state(
            EngineState.INITIALIZING, 
            expected_from=[EngineState.UNINITIALIZED]
        ):
            logger.error("Cannot initialize: invalid state")
            return False
        from core.diagnostics import lifecycle_window

        lifecycle_window.open_window("cold_start")   # closed by the first coordinated reveal
        
        try:
            logger.info("=" * 60)
            logger.info("Initializing Screensaver Engine 🚦🚦🚦🚦🚦")
            logger.info("=" * 60)
            
            # Initialize core systems
            if not self._initialize_core_systems():
                logger.error("Failed to initialize core systems")
                return False

            self._initialize_display_power()
            self._initialize_running_apps()
            self._initialize_application_services()

            # Load settings
            if not self._load_settings():
                logger.error("Failed to load settings")
                return False
            
            from core.settings.display_selection import resolve_monitor_numbers

            self._image_sources_waiting_for_display = not resolve_monitor_numbers(self.settings_manager)
            if not self._image_sources_waiting_for_display:
                if not self._initialize_image_sources():
                    return False
            
            # Initialize display manager
            if not self._initialize_display():
                logger.error("Failed to initialize display")
                return False

            # Start workers, but do not launch speculative prescale against the
            # foreground first-image batch. The first-frame/transition-complete
            # edges already own the generation-fenced idle prefetch admission.
            # In particular, a second display must not double startup decode,
            # RGBA transfer and memory pressure while initial frames are pending.
            self._start_workers()
            
            # Setup rotation timer
            self._setup_rotation_timer()
            
            # Subscribe to events
            self._subscribe_to_events()

            # Enable background RSS refresh if applicable
            self._start_rss_background_refresh_if_needed()
            
            # Transition to STOPPED state (ready to start)
            self._transition_state(EngineState.STOPPED)
            
            logger.info("Engine initialization complete")
            return True
        
        except Exception as e:
            logger.exception(f"Engine initialization failed: {e}")
            self.error_occurred.emit(f"Initialization failed: {e}")
            # Revert to UNINITIALIZED on failure
            self._transition_state(EngineState.UNINITIALIZED)
            return False
    
    def _initialize_core_systems(self) -> bool:
        """Initialize core framework systems."""
        try:
            logger.info("Initializing core systems...")
            
            # Event system
            self.event_system = EventSystem()
            logger.debug("EventSystem initialized")
            
            # Resource manager
            self.resource_manager = ResourceManager()
            ResourceManager.set_app_shared(self.resource_manager)
            logger.debug("ResourceManager initialized")
            
            # Thread manager
            self.thread_manager = ThreadManager(resource_manager=self.resource_manager, terminal_owner=True)
            ThreadManager.set_app_shared(self.thread_manager)
            logger.debug("ThreadManager initialized")

            # Settings manager (skip if pre-assigned, e.g. by tests)
            if self.settings_manager is None:
                self.settings_manager = SettingsManager()
            logger.debug("SettingsManager initialized")
            from core.sources.image_bans import ImageBanStore
            self._image_ban_store = ImageBanStore(self.settings_manager._storage_path)

            # Retained Quick families resolve theme colours only at generation/configuration boundaries. Activate the
            # stored Appearance Theme before any display runtime can construct; no recurring theme owner or Settings
            # polling is introduced.
            try:
                from ui.appearance_selection import activate_persisted_appearance
                activate_persisted_appearance(self.settings_manager)
            except Exception:
                # Compiled Default Dark remains process-local fallback authority.
                logger.warning("Failed to activate the stored Appearance Theme before runtime construction", exc_info=True)
            
            # Bridge SettingsManager Qt Signal to EventSystem
            # This allows the engine to receive settings changes via EventSystem
            def _on_settings_signal(key: str, value: object) -> None:
                self.auto_pause.on_setting_changed(key, value)
                if self.event_system:
                    self.event_system.publish('settings.changed', {'key': key, 'value': value})
            
            self.settings_manager.settings_changed.connect(_on_settings_signal)
            self._settings_bridge = (self.settings_manager.settings_changed, _on_settings_signal)
            logger.debug("SettingsManager signal bridged to EventSystem")
            
            # Sync transition cycle index with current settings
            transitions_state = self.settings_manager.get('transitions')
            default_transition = str(require_canonical_default('transitions.type'))
            current_transition = (
                transitions_state.get('type', default_transition)
                if isinstance(transitions_state, dict)
                else default_transition
            )
            try:
                self._current_transition_index = self._transition_types.index(current_transition)
                logger.debug(f"Transition cycle index synced to {self._current_transition_index} ({current_transition})")
            except ValueError:
                self._current_transition_index = 0
                logger.debug(f"Unknown transition '{current_transition}', defaulting to index 0")
            
            # Initialize ProcessSupervisor for multiprocessing workers
            self._process_supervisor = ProcessSupervisor(
                resource_manager=self.resource_manager,
                settings_manager=self.settings_manager,
                event_system=self.event_system,
            )
            
            # Register worker factories
            self._process_supervisor.register_worker_factory(WorkerType.IMAGE, image_worker_main)
            self._process_supervisor.register_worker_factory(
                WorkerType.IMAGE_PREFETCH,
                speculative_image_worker_main,
            )
            logger.info("ProcessSupervisor initialized with 2 worker factories")
            
            logger.info("Core systems initialized successfully")
            return True
        
        except Exception as e:
            logger.exception(f"Core system initialization failed: {e}")
            return False
    
    def _load_settings(self) -> bool:
        """Load settings from configuration."""
        try:
            logger.info("Loading settings...")
            
            # Settings already loaded by SettingsManager on init
            # Just verify key settings exist
            
            interval = self.settings_manager.get('timing.interval')
            logger.info(f"Image rotation interval: {interval}s")
            
            display_mode = self.settings_manager.get('display.mode')
            logger.info(f"Display mode: {display_mode}")
            
            shuffle = self.settings_manager.get('queue.shuffle')
            logger.info(f"Shuffle enabled: {shuffle}")
            # Cache-related settings
            self._prefetch_ahead = int(self.settings_manager.get('cache.prefetch_ahead'))
            logger.info(f"Prefetch ahead: {self._prefetch_ahead}")
            
            return True
        
        except Exception as e:
            logger.exception(f"Settings load failed: {e}")
            return False
    
    def _initialize_image_sources(self) -> bool:
        """Initialize the existing queue/cache owners when a display can consume them."""
        if self.image_queue is not None and not self._sources_changed_during_settings:
            # The old coordinator is terminal after stop(). Re-admit its source
            # settings after retirement, without discarding unchanged playback.
            self._initialize_rss_source()
            if self.rss_coordinator is not None:
                self._load_rss_images_async()
            self._image_sources_waiting_for_display = False
            return True

        if self._sources_changed_during_settings:
            # Retain the established source-rebuild ordering: invalidate work
            # before decoded cache/queue membership changes.
            if self._prefetcher is not None:
                self._prefetcher.clear_inflight()
            if self._image_cache is not None:
                self._image_cache.clear()
        if not self._initialize_sources():
            logger.warning("[FALLBACK] No image sources initialized")
        if not self._build_image_queue():
            logger.error("Failed to build image queue")
            return False
        self._initialize_cache_prefetcher()
        self._sources_changed_during_settings = False
        self._image_sources_waiting_for_display = False
        return True

    def _initialize_rss_source(self) -> bool:
        """Construct the one wallpaper coordinator from current source settings."""
        from engine.engine_rss import get_rss_startup_target_total
        from sources.rss.pools import read_pool_selection

        previous = self.rss_coordinator
        self.rss_coordinator = None
        if previous is not None and not previous.is_stopped:
            previous.request_stop()
        rss_feeds = self.settings_manager.get('sources.rss_feeds')
        pool_selection = read_pool_selection(self.settings_manager)
        if not rss_feeds and not pool_selection.active_ids:
            return False
        rss_save_to_disk = self.settings_manager.get('sources.rss_save_to_disk')
        rss_save_directory = self.settings_manager.get('sources.rss_save_directory')
        self.rss_coordinator = RSSCoordinator(
            feed_urls=rss_feeds,
            pool_selection=pool_selection,
            target_total_images=get_rss_startup_target_total(self),
            required_size=self._wallpaper_required_size(),
            save_to_disk=bool(rss_save_to_disk and rss_save_directory),
            save_directory=Path(rss_save_directory) if rss_save_directory else None,
            thread_manager=self.thread_manager,
            resource_manager=self.resource_manager,
            shutdown_check=lambda: not self._shutting_down,
        )
        logger.info("RSSCoordinator created with %d custom feeds and %d pools", len(rss_feeds), len(pool_selection.active_ids))
        return True

    def _initialize_sources(self) -> bool:
        """Initialize image sources from settings."""
        try:
            logger.info("Initializing image sources...")
            
            sources_initialized = 0
            self.folder_sources.clear()
            
            # Get folder sources from settings (using dot notation)
            folder_paths = self.settings_manager.get('sources.folders')
            for folder_path in folder_paths:
                try:
                    folder_source = FolderSource(Path(folder_path))
                    self.folder_sources.append(folder_source)
                    logger.info(f"Folder source added: {folder_path}")
                    sources_initialized += 1
                except Exception as e:
                    logger.warning(f"[FALLBACK] Failed to add folder source {folder_path}: {e}")
            
            if self._initialize_rss_source():
                sources_initialized += 1
            
            rss_count = self.rss_coordinator.source_count if self.rss_coordinator else 0
            logger.info(f"Initialized {sources_initialized} image sources "
                       f"({len(self.folder_sources)} folder, {rss_count} RSS feeds)")
            
            return sources_initialized > 0
        
        except Exception as e:
            logger.exception(f"Source initialization failed: {e}")
            return False
    
    def _build_image_queue(self) -> bool:
        """Build image queue from all sources.
        
        Local images are loaded synchronously for immediate startup.
        RSS images are loaded asynchronously to avoid blocking.
        """
        try:
            logger.info("Building image queue...")
            
            # Get queue settings
            shuffle = self.settings_manager.get('queue.shuffle')
            history_size = self.settings_manager.get('queue.history_size')
            local_ratio = self.settings_manager.get('sources.local_ratio')
            
            # Create queue with ratio-based source selection
            self.image_queue = ImageQueue(
                shuffle=shuffle,
                history_size=history_size,
                local_ratio=local_ratio
            )
            if self._image_ban_store is not None and self._image_ban_store.has_banned_images:
                self.image_queue.set_image_ban_predicate(self._image_ban_store.is_banned)
            
            # Collect LOCAL images first (synchronous - fast)
            local_images: List[ImageMetadata] = []
            for folder_source in self.folder_sources:
                try:
                    images = folder_source.get_images()
                    local_images.extend(images)
                    logger.info(f"Added {len(images)} images from {folder_source.folder_path}")
                except Exception as e:
                    logger.warning(f"[FALLBACK] Failed to get images from folder source: {e}")
            
            # Add local images to queue immediately
            if local_images:
                count = self.image_queue.add_images(local_images)
                logger.info(f"Queue initialized with {count} local images")
            
            # If we have no local images and no RSS sources at all, fail
            if not local_images and not self.rss_coordinator:
                logger.error("No images found from any source")
                self.error_occurred.emit("No images found")
                return False

            # When RSS feeds exist, warm the disk cache first so cached
            # images are available immediately without network I/O.
            if self.rss_coordinator:
                try:
                    cached_count = self.rss_coordinator.warm_cache()
                    if cached_count > 0:
                        cached_imgs = self.rss_coordinator.get_cached_images()
                        if cached_imgs:
                            import random as _rnd
                            from engine.engine_rss import get_rss_rotating_cache_size

                            cap = get_rss_rotating_cache_size(self)
                            if len(cached_imgs) > cap:
                                _rnd.shuffle(cached_imgs)
                                cached_imgs = cached_imgs[:cap]
                            n = self.image_queue.add_images(cached_imgs)
                            logger.info(f"Pre-loaded {n} cached RSS images from disk (of {cached_count} in cache)")
                except Exception as exc:
                    logger.debug("[ENGINE] RSS cache warm failed: %s", exc)

            # Start async RSS loading for fresh images (non-blocking)
            if self.rss_coordinator:
                self._load_rss_images_async()

            # An empty configured RSS queue waits for its one existing IO job.
            # A second sync load raced that job's pass lock and blocked the GUI;
            # its zero return could fail startup before other pools got a turn.
            if self.image_queue.total_images() == 0 and self.rss_coordinator:
                logger.info("No cached/local images; awaiting bounded RSS startup IO completion")
            
            logger.info(f"Image queue ready with {self.image_queue.total_images()} images")
            
            # Log queue stats
            stats = self.image_queue.get_stats()
            logger.debug(f"Queue stats: {stats}")
            
            return True
        
        except Exception as e:
            logger.exception(f"Image queue build failed: {e}")
            return False
    
    @staticmethod
    def _wallpaper_required_size():
        from sources.rss.display_size import wallpaper_required_size
        return wallpaper_required_size()

    def _load_rss_images_async(self) -> None:
        """Delegates to engine.engine_rss."""
        from engine.engine_rss import load_rss_images_async
        load_rss_images_async(self)

    def _rss_startup_image_pending(self) -> bool:
        from engine.engine_rss import startup_image_pending
        return startup_image_pending(self)

    def _get_rss_background_cap(self) -> int:
        """Delegates to engine.engine_rss."""
        from engine.engine_rss import get_rss_background_cap
        return get_rss_background_cap(self)

    def _get_dynamic_rss_settings(self):
        """Delegates to engine.engine_rss."""
        from engine.engine_rss import get_dynamic_rss_settings
        return get_dynamic_rss_settings(self)

    def _get_rss_stale_minutes(self) -> int:
        """Delegates to engine.engine_rss."""
        from engine.engine_rss import get_rss_stale_minutes
        return get_rss_stale_minutes(self)

    def _start_rss_background_refresh_if_needed(self) -> None:
        """Delegates to engine.engine_rss."""
        if self._display_selection_suspended():
            return
        from engine.engine_rss import start_rss_background_refresh_if_needed
        start_rss_background_refresh_if_needed(self)

    def _background_refresh_rss(self) -> None:
        """Delegates to engine.engine_rss."""
        if self._display_selection_suspended():
            return
        from engine.engine_rss import background_refresh_rss
        background_refresh_rss(self)

    def _merge_rss_images_from_refresh(self, images) -> None:
        """Delegates to engine.engine_rss."""
        from engine.engine_rss import merge_rss_images_from_refresh
        merge_rss_images_from_refresh(self, images)

    def _initialize_cache_prefetcher(self) -> None:
        try:
            configured_items = int(self.settings_manager.get('cache.max_items'))
            configured_mem_mb = int(self.settings_manager.get('cache.max_memory_mb'))
            max_items = max(2, min(32, configured_items))
            max_mem_mb = max(64, min(256, configured_mem_mb))
            configured_conc = int(self.settings_manager.get('cache.max_concurrent'))
            max_conc = max(1, min(4, configured_conc))
            if (
                max_items != configured_items
                or max_mem_mb != configured_mem_mb
                or max_conc != configured_conc
            ):
                logger.warning(
                    "[CACHE] Clamped legacy cache budget items=%d->%d memory_mb=%d->%d concurrent=%d->%d",
                    configured_items,
                    max_items,
                    configured_mem_mb,
                    max_mem_mb,
                    configured_conc,
                    max_conc,
                )
            self._image_cache = ImageCache(max_items=max_items, max_memory_mb=max_mem_mb)
            if self.thread_manager:
                from engine.image_pipeline import build_image_prefetcher
                self._prefetcher = build_image_prefetcher(self, max_concurrent=max_conc)
            logger.info(f"Image prefetcher initialized (ahead={self._prefetch_ahead}, max_concurrent={max_conc})")
        except Exception as e:
            logger.error("[CACHE] Cache/prefetch initialization failed: %s: %s", type(e).__name__, e)
            raise

    def _schedule_prefetch(self) -> None:
        """Delegates to engine.image_pipeline."""
        if self._display_selection_suspended():
            return
        from engine.image_pipeline import schedule_prefetch
        schedule_prefetch(self)

    def _on_transition_batch_idle(self) -> None:
        """Only the last finalized display releases deferred feed admissions."""
        gate = self._refresh_transition_gate
        if gate is not None:
            gate.end_transition()

    def _on_display_transition_completed(self, screen_index: int) -> None:
        """Notify the shared prefetch pipeline when a display transition finishes."""
        from engine.image_pipeline import notify_transition_complete

        notify_transition_complete(self, screen_index)
        self._prepare_next_transition()
        if self._ban_advance_pending and not self._has_active_image_change_work():
            self._ban_advance_pending = False
            if self._show_next_image(origin='manual_ban_deferred'):
                self._rebase_rotation_timer(reason='manual_ban')
            else:
                logger.warning('[IMAGE_BAN] Deferred ban could not advance: no admitted image available')

    def _display_selection_suspended(self) -> bool:
        """Read this generation's admission decision, without querying topology."""
        probe = getattr(self.display_manager, "is_selection_suspended", None)
        return bool(probe()) if callable(probe) else False

    def _initialize_display_power(self) -> None:
        """Create the one display-power authority for this process (idempotent)."""
        if self._display_power is not None:
            return
        from core.display_power import DisplayPowerAuthority

        authority = DisplayPowerAuthority(parent=self)
        authority.power_changed.connect(self._on_display_power_changed)
        authority.start(thread_manager=self.thread_manager)
        self._display_power = authority
        # The pause owner starts from the authority's truth (a generation built while off starts paused).
        self.pause_owner.set_display_power(bool(authority.is_on), generation=int(authority.generation))

    def _initialize_running_apps(self) -> None:
        """Say to our other apps that this one runs, and hear of theirs (idempotent). The Dashboard pauses while a
        Screensaver runs: one Visualizer and one listener at a time (operator, 23 Dec)."""
        if self._running_apps is not None:
            return
        from core.running_apps import RunningApps
        from core.settings.storage_paths import detect_current_profile

        apps = RunningApps(detect_current_profile(), parent=self)
        apps.changed.connect(self._on_running_apps_changed)
        self._running_apps = apps
        apps.start()

    def _on_running_apps_changed(self, _role: str) -> None:
        """Heard in every state of the engine, a rebuild included: the pause owner keeps the reason for the displays that
        come, and a saver's end missed here would leave them paused for good."""
        from core.dashboard import is_dashboard_build
        from core.running_apps import SCREENSAVER
        from engine.pause_owner import PAUSE_SAVER

        apps = self._running_apps
        if apps is not None and is_dashboard_build():
            self.pause_owner.set_reason(PAUSE_SAVER, apps.is_running(SCREENSAVER))

    def _initialize_application_services(self) -> None:
        """Create the one application-service registry for this process (idempotent).

        Registers only the declared services whose product gate is open; creates none of them (the first lease
        does). Standard SRPSS declares none.
        """
        if self.application_services is not None:
            return
        from core import application_services

        registry = application_services.ApplicationServices()
        registry.register_catalog(application_services.APPLICATION_SERVICE_CATALOG)
        self.application_services = registry

    def _display_power_on(self) -> bool:
        authority = self._display_power
        return True if authority is None else bool(authority.is_on)

    def _apply_work_held(self, _reason: str, _active: bool) -> None:
        """The pause owner's hidden-work rule on the two timers no display owns: the background RSS refresh and Media's
        reconcile wait while paused or dark, and each runs once at the end if it fell due (the widget providers follow
        the same rule on their displays, ``DisplayManager._project_widget_work_held``)."""
        held = self.pause_owner.state.work_held
        if held == self._work_held:
            return
        self._work_held = held
        media = sys.modules.get("widgets.media_runtime")        # a pause never loads it: Media switched off stays dormant
        if media is not None:
            media.set_media_reconcile_held(held)
        if not held and self._rss_refresh_due:
            self._background_refresh_rss()

    def _on_display_power_changed(self, on: bool, generation: int) -> None:
        """Console displays off/on: pause or resume rotation and every display consumer.

        Off stops the rotation schedule (nothing new is admitted to a dark panel);
        DisplayManager then snaps any in-flight transition to its destination,
        suspends transition frames, parks the Visualizer and stops the widgets'
        work as under a pause, and the shared clock ticker stops. On re-applies the manager first, ticks the clock at once and
        restarts rotation from a full interval: a fresh hold,
        never a catch-up. A stale edge (an older generation reaching here after
        a newer one) is ignored.
        """
        authority = self._display_power
        if authority is None or int(generation) != authority.generation or self._shutting_down:
            return
        from rendering.runtime_input import note_display_power

        note_display_power(bool(on))        # the key or click that wakes the displays only wakes them
        timer = self._rotation_timer
        if not on and timer is not None:
            try:
                if timer.isActive():
                    timer.stop()
                    logger.info("[DISPLAY_POWER] Rotation paused")
            except Exception:
                logger.debug("[DISPLAY_POWER] Rotation pause failed", exc_info=True)
        if on:
            self.auto_pause.settle_before_wake()        # a trigger due in the dark is decided before the wake is applied
        # Registered with the pause owner, which has the live generation apply it (``set_display_power``'s effects).
        self.pause_owner.set_display_power(bool(on), generation=int(generation))
        from widgets.clock_ticker import get_global_clock_ticker

        get_global_clock_ticker().set_display_power_suspended(not on)
        if on and timer is not None and self._running and not self._display_selection_suspended():
            try:
                if not timer.isActive():
                    timer.start()
                    logger.info("[DISPLAY_POWER] Rotation resumed with a fresh %dms hold", int(timer.interval()))
            except Exception:
                logger.debug("[DISPLAY_POWER] Rotation resume failed", exc_info=True)

    def _initialize_display(self) -> bool:
        """Initialize display manager."""
        pending_barrier = self._pending_runtime_destruction_barrier
        if pending_barrier is not None and not bool(
            getattr(pending_barrier, "is_complete", False)
        ):
            logger.critical(
                "[LIFECYCLE] Replacement display construction rejected while "
                "retired-runtime destruction is pending"
            )
            return False
        try:
            logger.info("Initializing display...")
            self._display_initializing = True
            self._pending_displays_ready_generation = None
            
            # Get display settings
            display_mode_str = self.settings_manager.get('display.mode')
            display_mode = DisplayMode.from_string(display_mode_str)
            
            same_image = self.settings_manager.get('display.same_image_all_monitors')
            
            # One event-driven refresh/transition admission authority for this
            # runtime generation; no new timer or source-presentation owner.
            from core.threading.refresh_transition_gate import RefreshTransitionGate, install_gate
            previous_gate = self._refresh_transition_gate
            if previous_gate is not None:
                previous_gate.close()
            self._refresh_transition_gate = RefreshTransitionGate(self._runtime_generation)
            install_gate(self._refresh_transition_gate)

            # This generation may lease application services until
            # teardown_display_runtime retires it.
            services = self.application_services
            if services is not None:
                services.admit_generation(self._runtime_generation)

            # Create display manager (inject core managers)
            self.display_manager = DisplayManager(
                display_mode=display_mode,
                same_image_mode=same_image,
                settings_manager=self.settings_manager,
                resource_manager=self.resource_manager,
                thread_manager=self.thread_manager,
                runtime_generation=self._runtime_generation,
                image_accounting_publisher=self._set_display_image_accounting_snapshot,
                desktop_startup_crossfade_enabled=(self._runtime_generation == 0),
            )
            
            display_manager = self.display_manager
            # The pause owner's sink from here: a generation built while the displays are off, or while paused, starts
            # that way.
            self.pause_owner.bind(display_manager)
            display_manager.set_random_transition_selection(
                self._random_transition_history.current
            )
            display_manager.set_control_hint_memory(self._control_hint_shown_modes)
            if self._layout_slot_pictures is None:
                self._layout_slot_pictures = LayoutSlotPictures(
                    self.settings_manager.get_settings_dir() / PICTURES_FOLDER)
            display_manager.set_layout_slot_pictures(self._layout_slot_pictures)

            def _connect_runtime_signal(signal_name: str, callback) -> None:
                signal = getattr(display_manager, signal_name)
                signal.connect(callback)
                tracker = getattr(
                    display_manager,
                    "track_runtime_signal_connection",
                    None,
                )
                if callable(tracker):
                    tracker(signal_name, callback)

            # Engine-owned routes are retired exactly once before the old
            # DisplayManager is queued for destruction.
            _connect_runtime_signal("exit_requested", self._on_exit_requested)
            _connect_runtime_signal(
                "transition_completed",
                self._on_display_transition_completed,
            )
            _connect_runtime_signal("transition_batch_idle", self._on_transition_batch_idle)
            _connect_runtime_signal("previous_requested", self._on_previous_requested)
            _connect_runtime_signal("next_requested", self._on_next_requested)
            _connect_runtime_signal("save_image_requested", self._on_save_image_requested)
            _connect_runtime_signal("ban_image_requested", self._on_ban_image_requested)
            _connect_runtime_signal("clear_image_bans_requested", self._on_clear_image_bans_requested)
            _connect_runtime_signal("cycle_transition_requested", self._on_cycle_transition)
            _connect_runtime_signal("settings_requested", self._on_settings_requested)
            _connect_runtime_signal("minimize_requested", self._on_minimize_requested)
            _connect_runtime_signal(
                "settings_target_requested",
                self._on_settings_target_requested,
            )
            _connect_runtime_signal(
                "custom_layout_reload_requested",
                self._on_custom_layout_reload_requested,
            )
            _connect_runtime_signal(
                "jedi_mode_requested",
                self._on_jedi_mode_requested,
            )
            _connect_runtime_signal("monitors_changed", self._on_monitors_changed)
            for signal_name, callback in self._auto_pause_routes():
                _connect_runtime_signal(signal_name, callback)
            runtime_generation = int(getattr(self, "_runtime_generation", 0))
            _connect_runtime_signal(
                "displays_ready",
                lambda generation, manager=display_manager, runtime=runtime_generation: self._on_displays_ready(
                    generation,
                    manager,
                    runtime,
                ),
            )
            _connect_runtime_signal(
                "no_display_shown",
                lambda generation, manager=display_manager, runtime=runtime_generation: self._on_no_display_shown(
                    generation,
                    manager,
                    runtime,
                ),
            )
            _connect_runtime_signal(
                "authoritative_first_frames_ready",
                lambda generation, manager=display_manager, runtime=runtime_generation: self._on_authoritative_first_frames_ready(
                    generation,
                    manager,
                    runtime,
                ),
            )
            _connect_runtime_signal(
                "startup_reveal_completed",
                lambda generation, manager=display_manager, runtime=runtime_generation: self._on_startup_reveal_completed(
                    generation,
                    manager,
                    runtime,
                ),
            )
            
            # Wire up ProcessSupervisor to displays for worker integration. Before the displays initialise: the
            # Visualizer owner is admitted synchronously inside ``initialize_displays`` and reads the supervisor at its
            # configure, so wired afterwards the first owner never had it (native core P2b slice 5.7: on the
            # engine-worker path it ran in process, logged once; in process the controller only stores it).
            if self._process_supervisor:
                self.display_manager.set_process_supervisor(self._process_supervisor)
                logger.debug("ProcessSupervisor wired to display manager")

            # Initialize displays
            display_count = self.display_manager.initialize_displays()
            logger.info(f"Display initialized with {display_count} screens")

            # Set flag on success
            if display_count > 0 or self._display_selection_suspended():
                if display_count > 0 and self._image_sources_waiting_for_display:
                    if not self._initialize_image_sources():
                        self._display_initializing = False
                        self._pending_displays_ready_generation = None
                        return False
                    self._start_rss_background_refresh_if_needed()
                self._display_initialized = True
                self._display_initializing = False
                pending_ready = self._pending_displays_ready_generation
                self._pending_displays_ready_generation = None
                if pending_ready is not None:
                    self._on_displays_ready(*pending_ready)
                return True
            
            self._display_initializing = False
            self._pending_displays_ready_generation = None
            return False
        
        except Exception as e:
            logger.exception(f"Display initialization failed: {e}")
            self._display_initialized = False
            self._display_initializing = False
            self._pending_displays_ready_generation = None
            return False

    def _on_no_display_shown(
        self,
        generation: int,
        display_manager: object | None = None,
        runtime_generation: int | None = None,
    ) -> None:
        """Every display of this startup failed to show: a failed start, ended through the lifecycle owner.

        A show that fails inside ``_initialize_display`` already makes it return False (no display counted), so
        only a staggered show failing after it returned reaches the stop here. A partial failure never emits.
        """
        if display_manager is not None and runtime_generation is not None:
            if not self._is_runtime_identity_current(runtime_generation, display_manager):
                self._record_stale_runtime_callback("no_display_shown", runtime_generation)
                return
        if getattr(self, "_display_initializing", False) or self._shutting_down:
            return
        logger.error(
            "[LIFECYCLE] No display could be shown (startup generation %s); stopping as a failed start", generation
        )
        self.stop(exit_app=True, reason="no_display_shown")

    def _on_displays_ready(
        self,
        generation: int,
        display_manager: object | None = None,
        runtime_generation: int | None = None,
    ) -> None:
        """Replay only when the rebuilt manager still owns this callback."""
        if display_manager is not None and runtime_generation is not None:
            if not self._is_runtime_identity_current(runtime_generation, display_manager):
                self._record_stale_runtime_callback("displays_ready", runtime_generation)
                return
        self.auto_pause.on_displays_changed()   # a lost display back during the rebuild (decision 19)

        if getattr(self, "_display_initializing", False):
            pending_runtime = (
                int(runtime_generation)
                if runtime_generation is not None
                else int(getattr(self, "_runtime_generation", 0))
            )
            pending_manager = display_manager if display_manager is not None else self.display_manager
            self._pending_displays_ready_generation = (
                int(generation),
                pending_manager,
                pending_runtime,
            )
            return

        if self._display_selection_suspended():
            return
        image = self._pending_monitor_replay_image
        if image is None:
            return
        self._pending_monitor_replay_image = None
        logger.info("[DISPLAY] Display generation ready; replaying current image generation=%s", generation)
        if self._admit_monitor_replay_image(image):
            return
        # The replay is this generation's first-image owner; only a rejected
        # admission hands the first image to the bounded startup retry.
        logger.error(
            "[DISPLAY][FALLBACK] Current-image replay was not admitted; "
            "first image passes to the bounded startup retry generation=%s",
            generation,
        )
        self._schedule_startup_first_image_retry()

    def _admit_monitor_replay_image(self, image: ImageMetadata, *, _gate_reserved: bool = False) -> bool:
        """Admit the topology replay as the replacement generation's one image batch.

        The replay claims the same image-change owner as every other request.
        Without the claim, the startup first-image retry (and the rotation
        timer) saw no loading work and admitted a second batch into the same
        fresh generation, advancing the queue and doubling foreground worker
        work while the replacement was still bringing up its windows.
        """

        if self._display_selection_suspended():
            return False
        perf_trace = ImageChangePerfTrace(origin="monitor_replay")
        generation, manager = self._capture_runtime_identity()
        def _resume_monitor_replay() -> None:
            if (generation != self._runtime_generation
                or manager is not self.display_manager
                or self._terminal_shutdown_requested):
                gate = self._refresh_transition_gate
                if gate is not None:
                    gate.end_transition()
                return
            if not self._admit_monitor_replay_image(image, _gate_reserved=True):
                gate = self._refresh_transition_gate
                if gate is not None:
                    gate.end_transition()
                self._schedule_startup_first_image_retry()

        deferred = [False]
        if not self._try_begin_image_change_work(
            deferred_callback=_resume_monitor_replay if not _gate_reserved else None,
            gate_reserved=_gate_reserved,
            deferred_flag=deferred,
        ):
            if deferred[0]:
                perf_trace.finish("deferred", reason="active_widget_refresh")
                return True  # replacement owns one pending replay; no duplicate retry
            perf_trace.finish("rejected", reason="image_change_active")
            logger.error(
                "[TRANSITION][IMAGE_CHANGE] request_rejected origin=monitor_replay "
                "reason=image_change_active"
            )
            return False
        perf_trace.mark("owner_claimed")
        accepted = bool(
            self._load_and_display_image_async(image, perf_trace=perf_trace)
        )
        if not accepted:
            self._clear_unaccepted_image_change_work()
            perf_trace.finish("submission_rejected")
        return accepted

    def _on_authoritative_first_frames_ready(
        self,
        signalled_generation: int,
        display_manager: object,
        runtime_generation: int,
    ) -> None:
        """Snapshot only the current manager's compositor-first-frame seam."""

        if (
            int(signalled_generation) != int(runtime_generation)
            or not self._is_runtime_identity_current(
                runtime_generation,
                display_manager,
            )
        ):
            self._record_stale_runtime_callback(
                "authoritative_first_frames_ready",
                runtime_generation,
            )
            return
        from core.performance.resource_metrics import log_lifecycle_resource_snapshot

        log_lifecycle_resource_snapshot(
            self,
            event=self._runtime_lifecycle_event,
            stage="authoritative_first_frame_ready",
        )
        # Both cold start and replacement runtimes publish first images across
        # potentially staggered displays. Cold start no longer speculatively
        # decodes wallpaper-sized derivatives during that foreground admission.
        # A direct first-frame publish may have no transition-complete signal,
        # so seed once through the existing generation-fenced idle retry after
        # all authoritative first frames are visible. This also preserves the
        # historical replacement-generation liveness guardrail.
        from engine.image_pipeline import schedule_prefetch_after_runtime_ready

        schedule_prefetch_after_runtime_ready(self)

    def _on_startup_reveal_completed(
        self,
        signalled_generation: int,
        display_manager: object,
        runtime_generation: int,
    ) -> None:
        """Snapshot completion of the coordinated retained-Quick reveal path."""

        if (
            int(signalled_generation) != int(runtime_generation)
            or not self._is_runtime_identity_current(
                runtime_generation,
                display_manager,
            )
        ):
            self._record_stale_runtime_callback(
                "startup_reveal_completed",
                runtime_generation,
            )
            return
        self._end_replacement_watchdog("startup_reveal_completed")
        from core.diagnostics import lifecycle_window

        lifecycle_window.close_window()
        self._freeze_revealed_generation()
        self._prepare_next_transition()
        from core.logging.logger import (
            is_lifecycle_logging_enabled,
            is_perf_metrics_enabled,
        )
        from core.performance.resource_metrics import log_lifecycle_resource_snapshot

        event = self._runtime_lifecycle_event
        log_lifecycle_resource_snapshot(
            self,
            event=event,
            stage="fade_reveal_completed",
        )
        if not (
            is_perf_metrics_enabled() or is_lifecycle_logging_enabled()
        ):
            return
        engine_ref = weakref.ref(self)
        try:
            manager_ref = weakref.ref(display_manager)
        except TypeError:
            manager_ref = lambda: display_manager

        def _snapshot_settled() -> None:
            engine = engine_ref()
            manager = manager_ref()
            if engine is None or manager is None:
                return
            if not engine._is_runtime_identity_current(
                runtime_generation,
                manager,
            ):
                engine._record_stale_runtime_callback(
                    "runtime_settled_snapshot",
                    runtime_generation,
                )
                return
            log_lifecycle_resource_snapshot(
                engine,
                event=event,
                stage="replacement_settled",
            )

        _snapshot_settled._srpss_runtime_generation = runtime_generation
        scheduler = self.thread_manager
        if scheduler is not None:
            scheduler.single_shot(2000, _snapshot_settled)

    def _setup_rotation_timer(self) -> None:
        """Setup timer for image rotation."""
        if self._rotation_timer:
            self._stop_qtimer_safe(self._rotation_timer, description="Engine rotation timer (reconfigure)")
            self._rotation_timer = None

        if self._display_selection_suspended():
            return
        interval_seconds = self.settings_manager.get('timing.interval')
        interval_ms = interval_seconds * 1000

        if not self.thread_manager:
            logger.error("Cannot configure rotation timer without ThreadManager")
            return

        try:
            self._rotation_timer = self.thread_manager.schedule_recurring(
                interval_ms,
                self._on_rotation_timer,
            )
            logger.info(f"Rotation timer configured: {interval_seconds}s")
        except Exception as e:
            logger.exception("Failed to configure rotation timer: %s", e)
            self._rotation_timer = None
    
    def _on_jedi_mode_requested(self, trigger: str, widget_id: str) -> None:
        """Bridge one finite Quick interaction edge onto the process EventSystem."""

        event_system = self.event_system
        if event_system is None:
            return
        event_system.publish(
            _JEDI_MODE_EVENT,
            {"trigger": str(trigger), "widget_id": str(widget_id)},
            source="qtquick_widget_interaction",
        )

    def _on_jedi_mode_event(self, _event) -> None:
        """Lazily admit one Jedi sound event; no player exists while unused."""

        from core.audio.jedi_mode_sound import JediModeSoundPlayer

        JediModeSoundPlayer.instance().request_play()

    def _subscribe_to_events(self) -> None:
        """Subscribe to relevant events."""
        if not self.event_system:
            return
        
        # Subscribe to settings changes
        self.event_system.subscribe('settings.changed', self._on_settings_changed)
        self.event_system.subscribe(_JEDI_MODE_EVENT, self._on_jedi_mode_event)
        
        logger.debug("Event subscriptions configured")
    
    def _start_workers(self) -> None:
        """Start multiprocessing workers based on settings.

        Foreground and admitted speculative derivatives use separate existing
        worker roles so speculative batches cannot block requested images.

        Respects max_workers setting: 'auto' = half CPU cores, or explicit 1-8.
        """
        if self._display_selection_suspended():
            self._workers_waiting_for_display = True
            return
        self._workers_waiting_for_display = False
        if not self._process_supervisor:
            logger.debug("ProcessSupervisor not initialized, skipping worker startup")
            return
        
        # Determine max workers based on settings and CPU cores
        import os
        cpu_count = os.cpu_count() or 4
        max_workers_setting = self.settings_manager.get('workers.max_workers')
        
        if max_workers_setting == 'auto':
            # Half CPU cores for background app, minimum 2, maximum 4
            max_workers = max(2, min(4, cpu_count // 2))
        else:
            try:
                max_workers = int(max_workers_setting)
                max_workers = max(1, min(8, max_workers))
            except (ValueError, TypeError):
                # Malformed persisted state repairs to the canonical ``auto``
                # policy rather than inventing a local worker-count default.
                max_workers = max(2, min(4, cpu_count // 2))
        
        logger.info(f"Worker pool: max_workers={max_workers} (CPU cores={cpu_count})")
        
        workers_started = 0
        workers_deferred = 0
        workers_failed = 0

        worker_configs = [
            (WorkerType.IMAGE, 'workers.image.enabled', "ImageWorker", "image publication unavailable"),
        ]
        if self._prefetch_ahead > 0:
            worker_configs.append((
                WorkerType.IMAGE_PREFETCH, 'workers.image.enabled',
                "SpeculativeImageWorker", "speculative derivatives unavailable",
            ))
        
        for worker_type, setting_key, name, failure_msg in worker_configs:
            if workers_started >= max_workers:
                logger.warning("[WORKER] %s skipped: max_workers limit reached (%d)", name, max_workers)
                continue
                
            if bool(self.settings_manager.get(setting_key)):
                if worker_type == WorkerType.IMAGE_PREFETCH:
                    # Speculation is optional: startup never waits for it. The
                    # role is unavailable until its child signals ready, and
                    # every caller already treats that as "no speculation yet".
                    if self._start_optional_worker(worker_type, name, failure_msg):
                        workers_deferred += 1
                        workers_started += 1  # admitted against max_workers
                    else:
                        workers_failed += 1
                elif self._process_supervisor.start(worker_type):
                    logger.info(f"{name} started successfully")
                    workers_started += 1
                else:
                    logger.warning(f"[LIFECYCLE] {name} failed to start - {failure_msg}")
                    workers_failed += 1

        logger.info(
            f"Worker startup complete: {workers_started} started "
            f"({workers_deferred} optional starting in the background), {workers_failed} failed"
        )

    def _start_optional_worker(self, worker_type: WorkerType, name: str, failure_msg: str) -> bool:
        """Start an optional child on a ThreadManager IO worker; return True once queued.

        ``ProcessSupervisor.start`` waits for the child's ready signal (seconds
        on a loaded machine). The required foreground worker keeps that wait on
        the init path; an optional helper must not hold the engine's first
        image behind it. The supervisor owns the work's retirement:
        ``shutdown()`` aborts the ready wait and the engine stops the supervisor
        before the ThreadManager, so nothing here outlives teardown.
        """
        manager = getattr(self, "thread_manager", None)
        supervisor = self._process_supervisor

        def _start_in_background() -> None:
            try:
                if supervisor.start(worker_type):
                    logger.info(f"{name} started successfully")
                else:
                    logger.warning(f"[LIFECYCLE] {name} failed to start - {failure_msg}")
            except Exception:
                logger.exception("[LIFECYCLE] %s background start raised", name)

        try:
            if manager is None:
                raise RuntimeError("ThreadManager unavailable")
            manager.submit_io_task(_start_in_background, category="optional_worker_start")
        except Exception as exc:
            logger.warning(f"[LIFECYCLE] {name} not started - {failure_msg}: {exc}")
            return False
        return True
    
    def start(self, *, show_first_image: bool = True) -> bool:
        """
        Start the screensaver engine.
        
        State transition: STOPPED -> STARTING -> RUNNING
        
        Returns:
            True if started successfully, False otherwise
        """
        # Check if already running (using property)
        if self._running:
            logger.warning("Engine already running")
            return True
        
        # Validate and transition state
        if not self._transition_state(
            EngineState.STARTING,
            expected_from=[EngineState.STOPPED]
        ):
            logger.error("Cannot start: invalid state")
            return False
        
        try:
            logger.info("Starting screensaver engine...")

            suspended = self._display_selection_suspended()
            if suspended:
                logger.info("[DISPLAY] Engine observing topology with no selected live display")
                self._end_replacement_watchdog("no_selected_live_display")
                from core.diagnostics import lifecycle_window

                lifecycle_window.close_window()
            else:
                if self._workers_waiting_for_display:
                    self._start_workers()
            
            # Show first image immediately unless a topology rebuild replays the
            # current image into this generation. That replay owns the first
            # image once the generation's displays are ready; a parallel retry
            # here would race it into a second batch.
            if show_first_image and not suspended:
                if self._rss_startup_image_pending():
                    logger.info("[RSS] First wallpaper awaits startup IO completion")
                    if self._replacement_watchdog_label is not None:
                        from core.diagnostics.hang_watchdog import disarm
                        disarm(self._replacement_watchdog_label)
                        logger.info("[RSS] Reveal watchdog awaits bounded source IO; display construction completed")
                elif not self._show_next_image(origin="startup"):
                    logger.warning("[FALLBACK] Failed to show first image")
                    self._schedule_startup_first_image_retry()
            
            self.auto_pause.begin_run()         # the one AUTO-PAUSE deadline (armed only while a time trigger is on)
            # Start rotation timer
            if self._rotation_timer and not suspended and self._display_power_on():
                self._rotation_timer.start()
                logger.info(f"Rotation timer started ({self._rotation_timer.interval()}ms)")
            elif self._rotation_timer and not suspended:
                logger.info("[DISPLAY_POWER] Rotation waits for the displays to come back on")
            
            # Transition to RUNNING state
            self._transition_state(EngineState.RUNNING)
            
            # Set class-level flag for widget perf logging
            with self._instance_lock:
                self.__class__._instance_running = True
            
            self.started.emit()
            logger.info("Screensaver engine started")
            
            return True
        
        except Exception as e:
            logger.exception(f"Engine start failed: {e}")
            self.error_occurred.emit(f"Start failed: {e}")
            # Revert to STOPPED on failure
            self._transition_state(EngineState.STOPPED)
            return False
    
    def stop(
        self,
        exit_app: bool = True,
        *,
        reason: str | None = None,
    ) -> None:
        """Delegates to engine.engine_lifecycle."""
        from engine.engine_lifecycle import stop
        stop(self, exit_app, reason=reason)

    def _stop_qtimer_safe(self, timer=None, *, description: str) -> None:
        """Delegates to engine.engine_lifecycle."""
        from engine.engine_lifecycle import stop_qtimer_safe
        stop_qtimer_safe(self, timer, description=description)

    def _auto_pause_routes(self) -> tuple[tuple[str, Callable[..., None]], ...]:
        """AUTO-PAUSE's edges from one display generation (connected with it, retired with it): the idle stamp, a
        selected display's loss, and a lost display's return at each settled topology change. The return is also asked
        at each generation's ready edge (``_on_displays_ready``): one back during a rebuild is already in the new
        generation's first screen list, so no change edge follows (decision 19)."""
        auto = self.auto_pause
        return (("pointer_moved", auto.note_move),
                ("display_lost", auto.on_display_lost),
                ("monitors_changed", lambda _count: auto.on_displays_changed()),
                ("displays_kept", auto.on_displays_changed),
                ("wake_settled", auto.on_wake_settled))

    def _begin_wake_settle(self) -> bool:
        """On the live generation; a replaced one's settle went with it."""
        manager = self.display_manager
        return manager is not None and manager.begin_wake_settle()

    @staticmethod
    def _screen_key_present(key: str) -> bool:
        """Whether a screen with this presence key (``screen_presence_key``) is in the screen list now."""
        from PySide6.QtGui import QGuiApplication

        from rendering.custom_layout_contract import get_screen_signature, screen_presence_key

        return any(screen_presence_key(get_screen_signature(screen)) == key for screen in QGuiApplication.screens())

    def _schedule_auto_pause_deadline(self, seconds: float, callback):
        """AUTO-PAUSE's one single-shot deadline (a ``QTimer`` through the ThreadManager); +1 ms so a coarse timer that
        fires a hair early still finds the deadline passed (or re-arms for the sliver)."""
        manager = self.thread_manager
        return None if manager is None else manager.single_shot(int(seconds * 1000) + 1, callback)

    def _stop_auto_pause(self) -> None:
        self.auto_pause.close()

    def _disconnect_settings_bridge(self) -> None:
        """Drop the store's change connection (the EventSystem bridge and AUTO-PAUSE's live switch-off); a late signal
        after cleanup changes nothing."""
        bridge, self._settings_bridge = self._settings_bridge, None
        if bridge is not None:
            try:
                bridge[0].disconnect(bridge[1])
            except (RuntimeError, TypeError):
                pass

    def cleanup(self) -> None:
        """Delegates to engine.engine_lifecycle."""
        from engine.engine_lifecycle import cleanup
        cleanup(self)

    def _show_next_image(self, *, origin: str = "unspecified", _gate_reserved: bool = False) -> bool:
        """Load and display next image from queue with passive admission tracing."""
        if self._display_selection_suspended():
            return False
        if self._rss_startup_image_pending():
            return False
        perf_trace = ImageChangePerfTrace(origin=origin)
        if self.image_queue is None or self.display_manager is None:
            perf_trace.finish("unavailable", reason="queue_or_display_missing")
            logger.warning("[FALLBACK] Queue or display not initialized")
            return False

        # Claim the complete image-change transaction before queue/history
        # mutation.  A running/pending transition is authoritative busy state:
        # timer/manual requests are rejected here rather than cancelling the
        # active run to its destination or advancing the queue underneath it.
        admitted_from_refresh_gate = [False]
        generation, expected_display = self._capture_runtime_identity()

        def _resume_after_refresh() -> None:
            # The admission gate has reserved transition precedence. Never
            # replay into a retired display generation or after Settings/exit.
            if (self._runtime_generation != generation
                or self.display_manager is not expected_display
                or self._terminal_shutdown_requested):
                gate = self._refresh_transition_gate
                if gate is not None:
                    gate.end_transition()
                return
            if not self._show_next_image(origin=origin, _gate_reserved=True):
                gate = self._refresh_transition_gate
                if gate is not None:
                    gate.end_transition()

        if not self._try_begin_image_change_work(
            deferred_callback=_resume_after_refresh if not _gate_reserved else None,
            gate_reserved=_gate_reserved,
            deferred_flag=admitted_from_refresh_gate,
        ):
            if admitted_from_refresh_gate[0]:
                perf_trace.finish("deferred", reason="active_widget_refresh")
                logger.debug("[REFRESH_GATE] transition_deferred origin=%s", origin)
                return True  # accepted intent; never advance the image queue yet
            reason = (
                "transition_work_pending"
                if self._has_active_image_change_work()
                else "load_owner_unavailable"
            )
            perf_trace.finish("rejected", reason=reason)
            logger.info(
                "[TRANSITION][IMAGE_CHANGE] request_rejected origin=%s reason=%s",
                origin,
                reason,
            )
            return False
        perf_trace.mark("owner_claimed")

        try:
            # Resolve the batch transition *before* queue/history mutation.  The
            # transition is image-independent, so there is no reason to advance
            # image truth and only then discover that the selected transition
            # cannot be admitted.  Random selection happens once here (session
            # memory, never persisted) and the display manager caches the
            # resolved spec for the whole batch.
            transition_choice = None
            try:
                transition_choice = self._prepare_random_transition_if_needed()
            except Exception as e:
                logger.exception("[TRANSITION] Failed to prepare image-batch transition: %s", e)
                self._clear_unaccepted_image_change_work()
                perf_trace.finish("rejected", reason="transition_prepare_failed")
                return False
            perf_trace.mark("transition_resolved", transition=transition_choice)

            validate_transition = getattr(
                self.display_manager,
                "has_admissible_transition_for_open_batch",
                None,
            )
            if not callable(validate_transition):
                self._clear_unaccepted_image_change_work()
                perf_trace.finish("rejected", reason="transition_preflight_unavailable")
                logger.error(
                    "[TRANSITION][IMAGE_CHANGE] request_rejected origin=%s "
                    "reason=transition_preflight_unavailable",
                    origin,
                )
                return False
            if not bool(validate_transition()):
                self._clear_unaccepted_image_change_work()
                perf_trace.finish("rejected", reason="no_admissible_transition")
                logger.error(
                    "[TRANSITION][IMAGE_CHANGE] request_rejected origin=%s "
                    "reason=no_admissible_transition",
                    origin,
                )
                return False

            # The Quick image path has no parent-process decode/scale fallback.
            # Refuse a known worker outage before mutating queue/history truth;
            # image_pipeline repeats this preflight to close the admission race.
            from engine.image_pipeline import image_processing_authority_available

            if not image_processing_authority_available(self):
                logger.error(
                    "[IMAGE] Foreground ImageWorker unavailable before queue selection; "
                    "leaving image queue/history unchanged"
                )
                self._clear_unaccepted_image_change_work()
                perf_trace.finish("worker_authority_unavailable_preflight")
                return False

            # Queue selection is deliberately measured on the caller/UI thread.
            # Natural rotations have shown visible disturbance before worker
            # admission, so this boundary must not be hidden inside one broad
            # transition measurement.
            image_meta = self.image_queue.next()
            image_identity = ""
            if image_meta is not None:
                image_identity = str(
                    image_meta.local_path or image_meta.url or "unknown"
                )
            perf_trace.mark("queue_selected", image=image_identity)

            if not image_meta:
                logger.warning("[FALLBACK] No image from queue")
                # No first frame can follow; this is not a wedged generation.
                self._end_replacement_watchdog("no_image")
                self.display_manager.show_error("No images available")
                with self._loading_lock:
                    self._loading_in_progress = False
                try:
                    mark_pending = getattr(self.display_manager, "set_transition_work_pending", None)
                    if callable(mark_pending):
                        mark_pending(False)
                except Exception as e:
                    logger.debug("[TRANSITION] Failed to clear transition work pending: %s", e)
                if self._refresh_transition_gate is not None:
                    self._refresh_transition_gate.end_transition()
                perf_trace.finish("no_image")
                return False

            self._current_image = image_meta

            # Quick runtime has one image authority: asynchronous QImage ->
            # detached PresentationImage. A missing ThreadManager is an invalid
            # runtime state, never permission to revive the legacy QPixmap path.
            if not self.thread_manager:
                logger.error("[IMAGE] ThreadManager unavailable; refusing legacy sync fallback")
                self._clear_unaccepted_image_change_work()
                perf_trace.finish("thread_manager_missing")
                return False
            accepted = bool(
                self._load_and_display_image_async(
                    image_meta,
                    perf_trace=perf_trace,
                )
            )
            if not accepted:
                self._clear_unaccepted_image_change_work()
                perf_trace.finish("submission_rejected")
            return accepted

        except Exception as e:
            perf_trace.finish("exception", error=type(e).__name__)
            logger.exception(f"Show next image failed: {e}")
            self._loading_in_progress = False
            try:
                mark_pending = getattr(self.display_manager, "set_transition_work_pending", None)
                if callable(mark_pending):
                    mark_pending(False)
            except Exception as pending_exc:
                logger.debug("[TRANSITION] Failed to clear transition work pending: %s", pending_exc)
            if self._refresh_transition_gate is not None:
                self._refresh_transition_gate.end_transition()
            return False

    def _schedule_startup_first_image_retry(self, attempt: int = 1) -> None:
        """Best-effort bounded retry owned by one runtime generation."""
        if self._display_selection_suspended():
            return
        if self._rss_startup_image_pending():
            return  # the existing IO completion, rather than GUI polling, resumes admission
        max_attempts = 4
        if attempt > max_attempts:
            logger.error(
                "[LIFECYCLE][FALLBACK] Startup first-image retry exhausted (%s attempts)",
                max_attempts,
            )
            self._end_replacement_watchdog("first_image_retry_exhausted")
            return

        delay_ms = 180
        runtime_generation, display_manager = self._capture_runtime_identity()

        def _retry() -> None:
            if not self._is_runtime_identity_current(runtime_generation, display_manager):
                self._record_stale_runtime_callback("startup_first_image_retry", runtime_generation)
                return
            if self._loading_in_progress:
                logger.warning(
                    "[LIFECYCLE][FALLBACK] Startup first-image retry deferred; load still in progress (attempt %s/%s)",
                    attempt,
                    max_attempts,
                )
                self._schedule_startup_first_image_retry(attempt + 1)
                return
            if display_manager.has_presented_image():
                return
            if self._show_next_image(origin="startup_retry"):
                logger.warning(
                    "[LIFECYCLE][FALLBACK] Startup first-image retry succeeded (attempt %s/%s)",
                    attempt,
                    max_attempts,
                )
                return
            logger.warning(
                "[LIFECYCLE][FALLBACK] Startup first-image retry failed (attempt %s/%s)",
                attempt,
                max_attempts,
            )
            self._schedule_startup_first_image_retry(attempt + 1)

        _retry._srpss_runtime_generation = runtime_generation
        ThreadManager.single_shot(delay_ms, _retry)
    def _load_and_display_image_async(
        self,
        image_meta: ImageMetadata,
        retry_count: int = 0,
        *,
        perf_trace: ImageChangePerfTrace | None = None,
    ) -> bool:
        """Delegates to engine.image_pipeline."""
        if self._display_selection_suspended():
            return False
        from engine.image_pipeline import load_and_display_image_async
        return bool(
            load_and_display_image_async(
                self,
                image_meta,
                retry_count,
                perf_trace=perf_trace,
            )
        )


    def _on_rotation_timer(self) -> None:
        """Handle rotation timer timeout."""
        logger.debug("Rotation timer triggered")
        if self._has_active_image_change_work():
            logger.info(
                "[TRANSITION][ROTATION] expiry_coalesced reason=active_image_change"
            )
            return
        self._show_next_image(origin="timer")

    def _has_active_image_change_work(self) -> bool:
        """Return whether a timer-driven rotation would overlap accepted work."""

        if bool(getattr(self, "_loading_in_progress", False)):
            return True
        display_manager = self.display_manager
        if display_manager is None:
            return False
        checker = getattr(display_manager, "has_transition_work_pending", None)
        if not callable(checker):
            return False
        try:
            return bool(checker())
        except Exception:
            logger.debug(
                "[TRANSITION][ROTATION] Failed to inspect active image-change work",
                exc_info=True,
            )
            return False

    def _try_begin_image_change_work(
        self,
        *,
        deferred_callback=None,
        gate_reserved: bool = False,
        deferred_flag=None,
    ) -> bool:
        """Atomically admit one whole image-change batch before queue mutation.

        The destination transition batch is part of the ownership claim, not a
        best-effort side effect.  If another image batch/transition is active, or
        the display owner cannot open a new batch, the caller must leave queue,
        history and current-image truth untouched and try again later (or skip
        that request entirely).
        """

        display_manager = self.display_manager
        if display_manager is None:
            return False

        with self._loading_lock:
            if self._loading_in_progress:
                return False

            checker = getattr(display_manager, "has_transition_work_pending", None)
            if not callable(checker):
                logger.error(
                    "[TRANSITION] Image-change admission rejected: destination "
                    "has no transition-state inspection contract"
                )
                return False
            try:
                if bool(checker()):
                    return False
            except Exception:
                logger.exception(
                    "[TRANSITION] Image-change admission could not inspect "
                    "destination transition state"
                )
                return False

            gate = self._refresh_transition_gate
            if gate is not None and not gate_reserved:
                decision = gate.begin_transition(deferred_callback)
                if decision != "started":
                    if decision == "deferred" and deferred_flag is not None:
                        deferred_flag[0] = True
                    return False

            mark_pending = getattr(display_manager, "set_transition_work_pending", None)
            if not callable(mark_pending):
                logger.error(
                    "[TRANSITION] Image-change admission rejected: destination "
                    "has no transition-batch ownership contract"
                )
                if gate is not None:
                    gate.end_transition()
                return False
            try:
                mark_pending(True)
            except Exception:
                logger.exception(
                    "[TRANSITION] Image-change admission rejected while opening "
                    "destination transition batch"
                )
                if gate is not None:
                    gate.end_transition()
                return False

            self._loading_in_progress = True
            return True

    def _clear_unaccepted_image_change_work(self) -> None:
        """Release a claimed image-change owner when no submission was accepted."""

        with self._loading_lock:
            self._loading_in_progress = False
        try:
            mark_pending = getattr(self.display_manager, "set_transition_work_pending", None)
            if callable(mark_pending):
                mark_pending(False)
        except Exception:
            logger.debug(
                "[TRANSITION] Failed to clear unaccepted image-change work",
                exc_info=True,
            )
        if self._refresh_transition_gate is not None:
            self._refresh_transition_gate.end_transition()

    def _rebase_rotation_timer(self, *, reason: str) -> bool:
        """Restart the existing active timer from an accepted manual change."""

        timer = self._rotation_timer
        if timer is None:
            return False
        try:
            if not timer.isActive():
                return False
            interval_ms = int(timer.interval())
            timer.start()
        except Exception:
            logger.debug(
                "[ROTATION] Failed to rebase timer reason=%s",
                reason,
                exc_info=True,
            )
            return False
        logger.info(
            "[ROTATION] Timer rebased reason=%s interval_ms=%d",
            reason,
            interval_ms,
        )
        return True

    def _prepare_random_transition_if_needed(self) -> str | None:
        try:
            fixed, available = _transition_rotation_pool(self.settings_manager)
            if available is None:
                return fixed
            history = self._random_transition_history
            if not available:
                # Effective pool (activated ∩ saved pool ∩ hardware) is empty.
                # FAIL CLOSED: never broaden Random beyond the saved pool and
                # never run an out-of-pool transition merely because hardware
                # filtering removed every pooled candidate. Clear the current
                # pick and select nothing this rotation.
                history.current = None
                history.upcoming = None
                self._publish_random_transition_selection(None)
                logger.info(
                    "Random transition selection failed closed: empty effective "
                    "pool (activated ∩ saved pool ∩ hardware)."
                )
                return None
            selection = history.take(available)
            self._publish_random_transition_selection(selection)
            logger.info(f"Random transition choice for this rotation: {selection.transition_name}")
            return selection.transition_name
        except Exception as e:
            logger.debug(f"Random transition selection failed: {e}")
            return None

    def _prepare_next_transition(self) -> None:
        """Once the displays are idle, settle the next rotation's transition and let
        every display warm it gradually, one program per frame it renders anyway (S11).

        A Random pick is reserved now and taken by the next rotation while it is still
        in the pool, so the warm-up has the whole display interval instead of the few
        milliseconds between an image change and its transition's first frame.
        """

        manager = self.display_manager
        prepare = getattr(manager, "prepare_next_transition", None)
        if not callable(prepare) or manager.has_transition_work_pending():
            return
        try:
            _fixed, available = _transition_rotation_pool(self.settings_manager)
            selection = self._random_transition_history.reserve(available) if available else None
            prepare(selection)
        except Exception as e:
            logger.debug(f"Next transition warm-up not prepared: {e}")

    def _publish_random_transition_selection(
        self,
        selection: RandomTransitionSelection | None,
    ) -> None:
        display_manager = self.display_manager
        if display_manager is not None:
            display_manager.set_random_transition_selection(selection)

    def _get_primary_display_size(self):
        """Return primary display size (width, height) for pre-scaling, or None.
        Safe helper for pre-scaling; returns None if displays not ready.
        """
        try:
            if self.display_manager:
                targets = self.display_manager.snapshot_processing_descriptors()
                if not targets:
                    return None
                logical_size = targets[0].logical_size
                w, h = logical_size.width(), logical_size.height()
                if w > 0 and h > 0:
                    return (w, h)
        except Exception as e:
            logger.debug("[ENGINE] Exception suppressed: %s", e)
            return None
        return None

    def _get_distinct_display_sizes(self) -> List[Tuple[int, int]]:
        """Return distinct (width, height) pairs for all displays for prescaling.

        This is used by the prefetch pipeline to decide which `|scaled:WxH` keys
        to generate via COMPUTE tasks. It is intentionally conservative and
        returns logical display sizes rather than attempting to second-guess DPR;
        physical-pixel processing remains a separate display-target contract.
        """

        sizes: List[Tuple[int, int]] = []
        seen: set[Tuple[int, int]] = set()
        try:
            dm = self.display_manager
            if not dm:
                return sizes
            for target in dm.snapshot_processing_descriptors():
                w, h = target.logical_size.width(), target.logical_size.height()
                if w <= 0 or h <= 0:
                    continue
                key = (w, h)
                if key in seen:
                    continue
                seen.add(key)
                sizes.append(key)
        except Exception:
            # On any unexpected error fall back to an empty list; prescaling is
            # strictly an optimisation and must never break image loading.
            return []
        return sizes
    
    def _on_previous_requested(self, *, _gate_reserved: bool = False) -> None:
        """Handle previous image request (Z key).

        Uses per-display history so each display reverts to its own
        previous image instead of sharing a single queue pointer.
        """
        logger.info("Previous image requested")
        if not self.image_queue:
            return

        generation, manager = self._capture_runtime_identity()
        def _resume_previous() -> None:
            if (generation != self._runtime_generation
                or manager is not self.display_manager
                or self._terminal_shutdown_requested):
                gate = self._refresh_transition_gate
                if gate is not None:
                    gate.end_transition()
                return
            self._on_previous_requested(_gate_reserved=True)

        if not self._try_begin_image_change_work(
            deferred_callback=_resume_previous if not _gate_reserved else None,
            gate_reserved=_gate_reserved,
        ):
            if _gate_reserved and self._refresh_transition_gate is not None:
                self._refresh_transition_gate.end_transition()
            logger.debug("Image load busy or deferred; previous request not admitted yet")
            return

        accepted = False
        try:
            # Pop the current rotation entry (what's on screen now)
            if len(self._display_image_history) >= 2:
                self._display_image_history.pop()  # discard current
                prev_entry = self._display_image_history[-1]  # peek at previous
                while (self._image_ban_store is not None
                       and any(self._image_ban_store.is_banned(meta) for meta in prev_entry if meta is not None)
                       and len(self._display_image_history) > 1):
                    self._display_image_history.pop()
                    prev_entry = self._display_image_history[-1]
                # Also step the queue history back so single-display code stays in sync
                self.image_queue.previous()
                self._current_image = prev_entry[0] if prev_entry else self.image_queue.current()
                accepted = self._show_images_for_displays(prev_entry)
            elif len(self._display_image_history) == 1:
                # Only one entry — just redisplay it
                self.image_queue.previous()
                self._current_image = self._display_image_history[0][0] if self._display_image_history[0] else self.image_queue.current()
                accepted = self._show_images_for_displays(self._display_image_history[0])
            else:
                # No per-display history yet — fall back to queue-based previous
                self.image_queue.previous()
                accepted = self._show_current_image()

            if accepted:
                self._rebase_rotation_timer(reason="manual_previous")
        finally:
            if not accepted:
                self._clear_unaccepted_image_change_work()

    def _on_next_requested(self) -> None:
        """Handle next image request (X key)."""
        logger.info("Next image requested")
        if self._show_next_image(origin="manual_next"):
            self._rebase_rotation_timer(reason="manual_next")
    
    def _image_on_display(self, screen_index: int) -> Optional[ImageMetadata]:
        """The image currently shown on one display (per-display history first)."""
        history = self._display_image_history
        if history and 0 <= int(screen_index) < len(history[-1]) and history[-1][int(screen_index)] is not None:
            return history[-1][int(screen_index)]
        return self._current_image

    def _on_ban_image_requested(self, screen_index: int) -> None:
        """Persistent context action. Advance through the existing image transaction."""
        image = self._image_on_display(screen_index)
        store = self._image_ban_store
        if image is None or store is None or self.image_queue is None:
            return
        try:
            store.ban(image)
        except OSError:
            logger.exception('[IMAGE_BAN] Failed to persist banned image; keeping current image')
            return
        self.image_queue.set_image_ban_predicate(store.is_banned)
        self._ban_advance_pending = True
        if not self._has_active_image_change_work():
            self._ban_advance_pending = False
            if self._show_next_image(origin='manual_ban'):
                self._rebase_rotation_timer(reason='manual_ban')
            else:
                # A failed immediate admission with no active transaction has
                # no completion edge to wake a deferred request. Avoid leaving
                # a perpetual, silently reattempted pending flag behind.
                if self._has_active_image_change_work():
                    self._ban_advance_pending = True
                else:
                    logger.warning('[IMAGE_BAN] No replacement image admitted; no deferred transaction pending')

    def _on_clear_image_bans_requested(self) -> None:
        store = self._image_ban_store
        if store is None:
            return
        try:
            store.clear_all()
        except OSError:
            logger.exception('[IMAGE_BAN] Failed to clear ban sentinels')
            return
        if self.image_queue is not None:
            self.image_queue.set_image_ban_predicate(None)
        self._ban_advance_pending = False

    def _on_save_image_requested(self, screen_index: int) -> None:
        """Context menu "Save Image": one copy of the file on disk, off the UI thread."""
        from core.sources.image_collection import resolve_collection_target, save_image_to_collection

        image = self._image_on_display(screen_index)
        source = getattr(image, "local_path", None)
        if not source or self.settings_manager is None or self.thread_manager is None:
            logger.info("[COLLECTION] Save Image: nothing saveable on display %s", screen_index)
            return
        target = resolve_collection_target(self.settings_manager)

        def _finished(task_result) -> None:
            def _apply() -> None:
                saved = task_result.result if task_result.success else None
                if saved is None:
                    logger.warning("[COLLECTION] Save Image failed for %s", source)
                    return
                logger.info("[COLLECTION] Saved %s -> %s", source, saved)
                if target.is_default:
                    self._register_collection_folder(target.directory)
            ThreadManager.run_on_ui_thread(_apply)

        self.thread_manager.submit_io_task(
            save_image_to_collection, Path(source), target.directory,
            task_id=f"save_image_{screen_index}", callback=_finished,
        )

    def _register_collection_folder(self, directory: Path) -> None:
        """Add the default collection to local sources once, without a live rebuild.

        The saved image is already in rotation, so rebuilding every source (and
        clearing prefetch) for this one write would be pure cost; the running
        engine records its own write and skips the rebuild. It takes effect on
        the next source load like any other folder.
        """
        folders = list(self.settings_manager.get("sources.folders") or [])
        if contains_folder(folders, directory):
            return
        self._own_sources_write = "sources.folders"
        try:
            self.settings_manager.set("sources.folders", [*folders, display_folder_path(directory)])
            self.settings_manager.save()
        finally:
            self._own_sources_write = None
        logger.info("[COLLECTION] Added %s to local sources", directory)

    def _on_cycle_transition(self) -> None:
        """Delegates to engine.engine_handlers."""
        from engine.engine_handlers import on_cycle_transition
        on_cycle_transition(self)

    def _on_settings_requested(self) -> None:
        """Delegates to engine.engine_handlers."""
        from engine.engine_handlers import request_settings_requested
        request_settings_requested(self)

    def _on_settings_target_requested(self, target_id: str) -> None:
        """Route one semantic runtime-widget Settings target through lifecycle admission."""
        from engine.engine_handlers import request_settings_requested

        request_settings_requested(self, target=str(target_id or ""))

    def _on_custom_layout_reload_requested(
        self,
        request_kind: str,
        runtime_generation: int,
        display_manager_identity: int,
    ) -> None:
        """Delegates to engine.engine_handlers."""
        from engine.engine_handlers import on_custom_layout_reload_requested
        on_custom_layout_reload_requested(
            self,
            request_kind,
            runtime_generation,
            display_manager_identity,
        )

    def _on_minimize_requested(self) -> None:
        """The overlay Minimize glyph (Pause_Controls_and_Hidden_Work decision 7). Parked: no product draws it, so
        nothing calls this (``Docs/Future_Work/Minimize_Options.md``: the hide below drops the windows' scene graph,
        which the readiness owner reads as a failed start; the operator chooses among that file's options). The
        displays hide to the tray under the ``minimized`` pause reason. The pause comes first, so the Visualizer parks
        with its frame held before the windows hide. The tray's double click or Restore brings them back
        (``restore_from_minimized``)."""
        from engine.pause_owner import PAUSE_MINIMIZED

        manager = self.display_manager
        if manager is None or PAUSE_MINIMIZED in self.pause_owner.reasons:
            return
        logger.info("[PAUSE] Minimize: displays hidden to the tray")
        self.pause_owner.set_reason(PAUSE_MINIMIZED, True)
        manager.hide_all()

    def restore_from_minimized(self) -> bool:
        """The tray's double click or Restore: the displays show again, then the ``minimized`` reason clears, so the
        Visualizer's renewal fades in on visible windows. Returns whether the displays were minimized. Parked with
        Minimize (``Docs/Future_Work/Minimize_Options.md``): nothing sets the reason, so it returns False."""
        from engine.pause_owner import PAUSE_MINIMIZED

        if PAUSE_MINIMIZED not in self.pause_owner.reasons:
            return False
        logger.info("[PAUSE] Restore: displays shown from the tray")
        manager = self.display_manager
        if manager is not None:
            try:
                manager.show_all()
            except Exception:
                logger.exception("[PAUSE] Restore could not show every display")
        self.pause_owner.set_reason(PAUSE_MINIMIZED, False)
        return True

    def _on_exit_requested(self) -> None:
        """Handle exit request coming from any display window."""
        logger.info("Exit requested from display")
        self.stop()
    
    def _show_current_image(self) -> bool:
        """Show the current image from queue without advancing.

        Uses the async path when a thread_manager is available to avoid
        blocking the UI thread (matching _show_next_image behaviour).
        """
        if not self.image_queue:
            return False

        current = self.image_queue.current()
        if not current:
            return False
        if self._image_ban_store is not None and self._image_ban_store.is_banned(current):
            return False

        if not self.thread_manager:
            logger.error("[IMAGE] Current-image replay requires ThreadManager")
            return False
        return bool(self._load_and_display_image_async(current))

    def _show_images_for_displays(self, image_metas: "List[ImageMetadata]") -> bool:
        """Display specific images on each display (used by previous-image).

        Delegates to the async pipeline with pre-resolved metas so no
        queue advancement occurs.
        """
        if not self.display_manager:
            return False
        if not image_metas:
            return self._show_current_image()
        if self._image_ban_store is not None and self._image_ban_store.has_banned_images:
            if any(self._image_ban_store.is_banned(meta) for meta in image_metas if meta is not None):
                return False

        if not self.thread_manager:
            logger.error("[IMAGE] Previous-image replay requires ThreadManager")
            return False
        from engine.image_pipeline import load_and_display_image_async_with_metas
        return bool(load_and_display_image_async_with_metas(self, image_metas))
    
    def _on_settings_changed(self, event) -> None:
        """Handle settings changed event."""
        # Event is an Event object with data attribute, not a dict
        data = getattr(event, 'data', None) or {}
        setting_key = data.get('key', '') if isinstance(data, dict) else ''
        logger.debug(f"Setting changed event: {setting_key}")
        
        # Handle specific settings changes
        if setting_key.startswith('timing.interval'):
            self._update_rotation_interval()
        elif setting_key.startswith('display.mode'):
            self._update_display_mode()
        elif setting_key.startswith('queue.shuffle'):
            self._update_shuffle_mode()
        elif setting_key.startswith('sources'):
            if setting_key == getattr(self, "_own_sources_write", None):
                return  # the collection folder this engine just registered itself
            self._on_sources_changed()
        elif setting_key in ('widgets', 'widgets.spotify_visualizer') or setting_key.startswith(
                'widgets.spotify_visualizer.fullscreen_overlays'):
            # Publish through the same owner/config route as a kept Settings close or a fresh takeover, only when the
            # write changed what the overlays read (the section's shared slice; settings proposal 2 step 3).
            if getattr(self, "_settings_session", None) is not None:
                # An open Settings session parks the Visualizer: a style fade started now would run on a parked owner
                # whose transition clock is stopped. The session's close presents the stored overlays itself (L2-b/L2-c:
                # the Visualizer HUD group after the unpark), or rebuilds.
                return
            manager = self.display_manager
            publish = getattr(manager, "apply_live_expanded_overlays", None)
            if callable(publish):
                publish(unless_unchanged=True)
    
    def _on_monitors_changed(self, new_count: int) -> None:
        """Handle monitor configuration change."""
        logger.info(f"Monitor configuration changed: {new_count} monitors")

        if not self.display_manager:
            return
        if getattr(self, "_settings_session", None) is not None:
            # Checked before the barrier: the session's own close seals a barrier while it is still CLOSING. An open
            # Settings session keeps this display generation (parked Visualizer, owned dialog): the rebuild waits for the
            # session's end, which replays it once (engine.settings_session.replay_deferred_monitor_change).
            self._deferred_monitor_count = new_count
            logger.info("[LIFECYCLE] Monitor rebuild deferred until the Settings session closes")
            return
        if self._pending_runtime_destruction_barrier is not None:
            logger.info(
                "[LIFECYCLE] Monitor rebuild ignored while another destruction barrier is active"
            )
            return

        replay_image = self._current_image
        try:
            self.stop(exit_app=False, reason="monitor_topology")
        except Exception:
            logger.critical(
                "[LIFECYCLE] Monitor rebuild aborted because full teardown failed",
                exc_info=True,
            )
            from engine.runtime_destruction import exit_application_after_quick_release

            exit_application_after_quick_release(1, "monitor_teardown_failed", engine=self)
            return

        self._pending_monitor_replay_image = replay_image

        def _rebuild_after_destruction() -> None:
            from engine.engine_handlers import _construct_and_start_replacement_runtime
            from engine.runtime_destruction import qt_replacement_may_run

            if not qt_replacement_may_run(self):
                return
            suppress_runtime_pointer_input(
                700,
                reason="monitor_topology_runtime_reload",
            )
            had_replay = self._pending_monitor_replay_image is not None
            if not _construct_and_start_replacement_runtime(
                self,
                event="monitor_topology",
                show_first_image=not had_replay,
            ):
                self._pending_monitor_replay_image = None

        from engine.runtime_destruction import continue_after_runtime_destruction

        continue_after_runtime_destruction(self, _rebuild_after_destruction)
    
    def _update_rotation_interval(self) -> None:
        """Update rotation timer interval from settings."""
        if not self._rotation_timer:
            return
        
        interval_seconds = self.settings_manager.get('timing.interval')
        interval_ms = interval_seconds * 1000
        
        self._rotation_timer.setInterval(interval_ms)
        logger.info(f"Rotation interval updated: {interval_seconds}s")
    
    def _update_display_mode(self) -> None:
        """Update display mode from settings."""
        if not self.display_manager:
            return
        
        display_mode_str = self.settings_manager.get('display.mode')
        display_mode = DisplayMode.from_string(display_mode_str)
        
        self.display_manager.set_display_mode(display_mode)
        logger.info(f"Display mode updated: {display_mode}")
    
    def _update_shuffle_mode(self) -> None:
        """Update shuffle mode from settings."""
        if not self.image_queue:
            return
        
        shuffle = self.settings_manager.get('queue.shuffle')
        self.image_queue.set_shuffle_enabled(shuffle)
        logger.info(f"Shuffle mode updated: {shuffle}")
    
    def _on_sources_changed(self) -> None:
        """Delegates to engine.engine_handlers."""
        from engine.engine_handlers import on_sources_changed
        on_sources_changed(self)

    def get_stats(self) -> Dict:
        """
        Get engine statistics.
        
        Returns:
            Dict with engine stats
        """
        stats = {
            'state': self._get_state().name,
            'running': self._running,
            'shutting_down': self._shutting_down,
            'current_image': str(self._current_image.local_path) if self._current_image and self._current_image.local_path else None,
            'loading': self._loading_in_progress,
            'folder_sources': len(self.folder_sources),
            'rss_sources': self.rss_coordinator.source_count if self.rss_coordinator else 0,
        }
        
        if self.image_queue:
            stats['queue'] = self.image_queue.get_stats()
        
        if self.display_manager:
            stats['displays'] = self.display_manager.get_display_count()
        
        return stats
    
    def is_running(self) -> bool:
        """Check if engine is running."""
        return self._running
