"""
Thread Manager for Screensaver Application

Centralized thread management with specialized pools for IO and compute operations.
Adapted from SPQDocker reusable modules for screensaver use.
"""
import os
import threading
import time
import weakref
from concurrent.futures import ThreadPoolExecutor, Future, wait as wait_futures
from dataclasses import dataclass
from enum import Enum
from functools import partial
from typing import Any, Callable, Dict, List, Optional
import shiboken6
from PySide6.QtCore import QTimer, QObject, QThread, QCoreApplication, Signal, Qt
from core.logging.logger import (
    get_logger,
    is_perf_metrics_enabled,
    is_usage_logging_enabled,
    is_verbose_logging,
)
from core.logging.tags import (
    KNOWN_LOG_FAMILIES,
    LOG_FAMILY_FIELD,
    LOG_SIDECAR_ONLY_FIELD,
    PERF_NOTICE_EXTRA,
)
from core.task_control import ExpectedTaskCancellation
from core.threading.listener_threads import snapshot as _listener_snapshot

logger = get_logger(__name__)

_ui_diagnostic_lock = threading.Lock()
_single_shot_registry_lock = threading.RLock()
_single_shot_timers: Dict[str, set[QTimer]] = {}
_cancelled_single_shot_generations: set[str] = set()
_cancelled_ui_generations: set[str] = set()
_ui_diagnostics: Dict[str, Any] = {
    "queued": 0,
    "delivered": 0,
    "failed": 0,
    "rejected": 0,
    "active": 0,
    "queue_depth": 0,
    "last_callback": "<none>",
    "last_duration_ms": 0.0,
    "last_completed_ts": 0.0,
    "queued_by_generation": {},
    "delivered_by_generation": {},
    "scheduled_single_shots": 0,
    "scheduled_single_shots_by_generation": {},
    "scheduled_single_shot_owners": {},      # generation -> {callback name: pending}; the barrier timeout names them
}


def _task_log_extra(category: str, *, sidecar_only: bool = False) -> dict[str, object]:
    """Route task-manager evidence back to a declared subsystem sidecar.

    Task execution is centralized in this module, so logger-name matching cannot
    identify the originating family.  Stable task categories restore that
    ownership without coupling the scheduler to subsystem implementations.
    """

    family = str(category or "").strip().lower().split(".", 1)[0]
    if family not in KNOWN_LOG_FAMILIES:
        return {}
    extra: dict[str, object] = {LOG_FAMILY_FIELD: (family,)}
    if sidecar_only:
        extra[LOG_SIDECAR_ONLY_FIELD] = True
    return extra


#: The longest recurring period that keeps Qt's precise timer. On Windows a precise timer is a multimedia timer
#: (``timeSetEvent``), a scarce kind: measured on this Qt (6.12), the 17th live one in a process is refused with "Failed
#: to create a precise timer ... downgrading to a coarse one", so every second- or minute-long refresh holding one
#: starves the 20 ms ones. Qt's coarse timers hold the interval within 5 % and a Windows tick is 15.625 ms, so from
#: 313 ms up (15.625 / 0.05) coarse is as accurate as the contract promises and takes no slot; shorter periods stay
#: precise. (Qt itself keeps any interval under 20 ms on a multimedia timer whatever its type.)
PRECISE_TIMER_MAX_MS = 312


def recurring_timer_type(interval_ms: int) -> Qt.TimerType:
    """A recurring timer's type: precise only up to ``PRECISE_TIMER_MAX_MS``, coarse beyond it."""
    return Qt.TimerType.PreciseTimer if int(interval_ms) <= PRECISE_TIMER_MAX_MS else Qt.TimerType.CoarseTimer


def _qt_dispatch_available() -> bool:
    """Return whether creating or delivering Qt work is still safe."""

    return (
        QCoreApplication.instance() is not None
        and not QCoreApplication.closingDown()
    )


def _generation_key(generation: object | None) -> str:
    return str(generation) if generation is not None else "process_or_unknown"


def _record_ui_queue(func: Callable | None = None) -> None:
    _owner, _owner_class, _owner_id, generation = _callable_runtime_identity(func)
    key = _generation_key(generation)
    with _ui_diagnostic_lock:
        _ui_diagnostics["queued"] += 1
        _ui_diagnostics["queue_depth"] += 1
        queued = _ui_diagnostics["queued_by_generation"]
        queued[key] = int(queued.get(key, 0)) + 1


def _ui_generation_cancelled(generation: object | None) -> bool:
    if generation is None:
        return False
    key = _generation_key(generation)
    with _ui_diagnostic_lock:
        return key in _cancelled_ui_generations


def _record_single_shot_scheduled(generation: object | None, label: str) -> None:
    key = _generation_key(generation)
    with _ui_diagnostic_lock:
        _ui_diagnostics["scheduled_single_shots"] += 1
        scheduled = _ui_diagnostics["scheduled_single_shots_by_generation"]
        scheduled[key] = int(scheduled.get(key, 0)) + 1
        owners = _ui_diagnostics["scheduled_single_shot_owners"].setdefault(key, {})
        owners[label] = int(owners.get(label, 0)) + 1


def _record_single_shot_delivered(generation: object | None, label: str) -> None:
    key = _generation_key(generation)
    with _ui_diagnostic_lock:
        _ui_diagnostics["scheduled_single_shots"] = max(
            0, int(_ui_diagnostics["scheduled_single_shots"]) - 1
        )
        scheduled = _ui_diagnostics["scheduled_single_shots_by_generation"]
        remaining = max(0, int(scheduled.get(key, 0)) - 1)
        if remaining:
            scheduled[key] = remaining
            owners = _ui_diagnostics["scheduled_single_shot_owners"].get(key, {})
            if int(owners.get(label, 0)) > 1:
                owners[label] -= 1
            else:
                owners.pop(label, None)
        else:
            scheduled.pop(key, None)
            _ui_diagnostics["scheduled_single_shot_owners"].pop(key, None)
    _prune_cancelled_single_shot_generation(key)


def _prune_cancelled_single_shot_generation(key: str) -> None:
    with _ui_diagnostic_lock:
        pending = int(
            _ui_diagnostics["scheduled_single_shots_by_generation"].get(key, 0)
        )
    with _single_shot_registry_lock:
        if pending == 0 and not _single_shot_timers.get(key):
            _cancelled_single_shot_generations.discard(key)
            _single_shot_timers.pop(key, None)


def _single_shot_generation_cancelled(key: str) -> bool:
    with _single_shot_registry_lock:
        return key in _cancelled_single_shot_generations


def forget_idle_generation_cancellations_for_tests() -> int:
    """Test-boundary hook: forget cancelled generations with no work left.

    Production never calls this: a retired generation must keep rejecting
    late publications forever. Tests reuse small generation numbers, so a
    generation cancelled by one test would otherwise reject the next test's
    callbacks. Only a generation with no queued UI callback and no pending
    single-shot is forgotten; one that still has queued work stays cancelled,
    so its stale callbacks are still rejected. Returns the number forgotten.
    """
    with _ui_diagnostic_lock:
        queued = _ui_diagnostics["queued_by_generation"]
        scheduled = _ui_diagnostics["scheduled_single_shots_by_generation"]
        idle_ui = {key for key in _cancelled_ui_generations
                   if not queued.get(key) and not scheduled.get(key)}
        _cancelled_ui_generations.difference_update(idle_ui)
        pending_shots = {key for key, count in scheduled.items() if count}
    with _single_shot_registry_lock:
        idle_shots = {key for key in _cancelled_single_shot_generations
                      if key not in pending_shots and not _single_shot_timers.get(key)}
        _cancelled_single_shot_generations.difference_update(idle_shots)
    return len(idle_ui) + len(idle_shots)


def _register_single_shot_timer(key: str, timer: QTimer) -> bool:
    with _single_shot_registry_lock:
        if key in _cancelled_single_shot_generations:
            return False
        _single_shot_timers.setdefault(key, set()).add(timer)
        return True


_SINGLE_SHOT_PENDING = "pending"
_SINGLE_SHOT_SCHEDULED = "scheduled"
_SINGLE_SHOT_FIRED = "fired"
_SINGLE_SHOT_CANCELLED = "cancelled"


class SingleShotHandle:
    """Cancellation token returned by :meth:`ThreadManager.single_shot`.

    It exists before the UI-thread ``QTimer`` does (a call made off the UI thread
    creates its timer later), so it is never the timer itself. It is not a
    registry either: the timer binds to it, cancellation routes through that
    timer's normal ``_finish(execute=False)``, and generation retirement stays
    the lifecycle authority. ``cancel()`` is idempotent and callable from any
    thread; once it returns True the callback can no longer run.
    """

    __slots__ = ("_lock", "_state", "_on_cancel")

    def __init__(self, *, state: str = _SINGLE_SHOT_PENDING) -> None:
        self._lock = threading.Lock()
        self._state = state
        self._on_cancel: Callable[[], None] | None = None

    @property
    def active(self) -> bool:
        return self._state in (_SINGLE_SHOT_PENDING, _SINGLE_SHOT_SCHEDULED)

    @property
    def fired(self) -> bool:
        return self._state == _SINGLE_SHOT_FIRED

    @property
    def cancelled(self) -> bool:
        return self._state == _SINGLE_SHOT_CANCELLED

    def cancel(self) -> bool:
        """Cancel if still pending/scheduled; False once fired or cancelled."""

        with self._lock:
            if self._state not in (_SINGLE_SHOT_PENDING, _SINGLE_SHOT_SCHEDULED):
                return False
            self._state = _SINGLE_SHOT_CANCELLED
            on_cancel, self._on_cancel = self._on_cancel, None
        if on_cancel is not None:
            on_cancel()
        return True

    def _set_pending_release(self, release: Callable[[], None]) -> None:
        with self._lock:
            if self._state == _SINGLE_SHOT_PENDING:
                self._on_cancel = release

    def _bind_timer(self, cancel_timer: Callable[[], None]) -> bool:
        """Attach the created timer; False when cancelled before creation."""

        with self._lock:
            if self._state != _SINGLE_SHOT_PENDING:
                return False
            self._state = _SINGLE_SHOT_SCHEDULED
            self._on_cancel = cancel_timer
            return True

    def _claim_fire(self) -> bool:
        with self._lock:
            if self._state != _SINGLE_SHOT_SCHEDULED:
                return False
            self._state = _SINGLE_SHOT_FIRED
            self._on_cancel = None
            return True

    def _settle(self) -> None:
        """The timer finished without firing (cancel, retirement, owner death)."""

        with self._lock:
            if self._state in (_SINGLE_SHOT_PENDING, _SINGLE_SHOT_SCHEDULED):
                self._state = _SINGLE_SHOT_CANCELLED
            self._on_cancel = None


def _category_queue_wait_enabled() -> bool:
    """Per-category executor queue wait is diagnostics (--perf/--usage) only."""

    return is_perf_metrics_enabled() or is_usage_logging_enabled()


def _on_qt_ui_thread() -> bool:
    app = QCoreApplication.instance()
    return app is not None and QThread.currentThread() is app.thread()


def _unregister_single_shot_timer(key: str, timer: QTimer | None) -> None:
    if timer is not None:
        with _single_shot_registry_lock:
            timers = _single_shot_timers.get(key)
            if timers is not None:
                timers.discard(timer)
                if not timers:
                    _single_shot_timers.pop(key, None)
    _prune_cancelled_single_shot_generation(key)


def _run_tracked_ui_callable(
    func: Callable,
    args: tuple,
    kwargs: dict,
    *,
    was_queued: bool,
) -> None:
    label = _callable_debug_name(func)
    _owner, _owner_class, _owner_id, generation = _callable_runtime_identity(func)
    generation_key = _generation_key(generation)
    started = time.perf_counter()
    rejected = _ui_generation_cancelled(generation) or not _qt_dispatch_available()
    with _ui_diagnostic_lock:
        if was_queued:
            _ui_diagnostics["queue_depth"] = max(
                0,
                int(_ui_diagnostics["queue_depth"]) - 1,
            )
            queued = _ui_diagnostics["queued_by_generation"]
            remaining = max(0, int(queued.get(generation_key, 0)) - 1)
            if remaining:
                queued[generation_key] = remaining
            else:
                queued.pop(generation_key, None)
        _ui_diagnostics["last_callback"] = label
        if rejected:
            _ui_diagnostics["delivered"] += 1
            _ui_diagnostics["rejected"] += 1
            delivered = _ui_diagnostics["delivered_by_generation"]
            delivered[generation_key] = int(delivered.get(generation_key, 0)) + 1
            _ui_diagnostics["last_duration_ms"] = 0.0
            _ui_diagnostics["last_completed_ts"] = time.time()
            return
        _ui_diagnostics["active"] += 1
    failed = False
    try:
        func(*args, **(kwargs or {}))
    except Exception:
        failed = True
        raise
    finally:
        duration_ms = (time.perf_counter() - started) * 1000.0
        with _ui_diagnostic_lock:
            _ui_diagnostics["active"] = max(
                0,
                int(_ui_diagnostics["active"]) - 1,
            )
            _ui_diagnostics["delivered"] += 1
            delivered = _ui_diagnostics["delivered_by_generation"]
            delivered[generation_key] = int(delivered.get(generation_key, 0)) + 1
            if failed:
                _ui_diagnostics["failed"] += 1
            _ui_diagnostics["last_callback"] = label
            _ui_diagnostics["last_duration_ms"] = duration_ms
            _ui_diagnostics["last_completed_ts"] = time.time()
        if duration_ms >= 16.0 and is_perf_metrics_enabled():
            logger.warning(
                "[PERF][UI_CALLBACK] duration_ms=%.2f callback=%s generation=%s queued=%s failed=%s",
                duration_ms, label, generation_key, was_queued, failed,
                extra=None if failed else PERF_NOTICE_EXTRA,      # a callback that raised stays central
            )


def _callable_debug_name(func: Callable | None) -> str:
    """Return a compact callable label for async diagnostics."""
    if func is None:
        return "None"
    while isinstance(func, partial):
        func = func.func        # its repr prints every argument: 33 MB of a frame took 250 ms of the GUI thread
    try:
        owner = getattr(func, "__self__", None)
        name = getattr(func, "__qualname__", None) or getattr(func, "__name__", None)
        if owner is not None and name:
            return f"{owner.__class__.__name__}.{name}"
        if name:
            return str(name)
    except Exception:
        pass
    return repr(func)


def _callable_runtime_identity(
    func: Callable | None,
) -> tuple[object | None, str | None, int | None, object | None]:
    """Return passive owner/generation metadata without retaining new owners."""

    if func is None:
        return None, None, None, None
    owner = getattr(func, "__self__", None)
    if owner is None:
        owner = getattr(func, "_srpss_timer_owner", None)
    generation = getattr(func, "_srpss_runtime_generation", None)
    if owner is None:
        return None, None, None, generation

    current = owner
    for _ in range(16):
        value = getattr(current, "_runtime_generation", None)
        if value is not None:
            generation = value
            break
        parent_getter = getattr(current, "parent", None)
        if not callable(parent_getter):
            break
        try:
            current = parent_getter()
        except RuntimeError:
            break
        if current is None:
            break
    return owner, type(owner).__name__, id(owner), generation


def _describe_timer_callable_context(func: Callable) -> dict | None:
    """Best-effort owner facts for recurring-timer gap diagnostics."""
    owner = getattr(func, "__self__", None)
    if owner is None:
        owner = getattr(func, "_srpss_timer_owner", None)
    if owner is None:
        return None

    context: Dict[str, Any] = {
        "owner_type": owner.__class__.__name__,
    }
    try:
        object_name_getter = getattr(owner, "objectName", None)
        if callable(object_name_getter):
            object_name = object_name_getter()
        else:
            object_name = object_name_getter
        if object_name:
            context["object_name"] = object_name
    except Exception:
        pass
    try:
        if hasattr(owner, "isVisible"):
            context["owner_visible"] = bool(owner.isVisible())
        if hasattr(owner, "isEnabled"):
            context["owner_enabled"] = bool(owner.isEnabled())
    except Exception:
        pass
    try:
        if hasattr(owner, "screen_index"):
            context["screen_index"] = getattr(owner, "screen_index")
    except Exception:
        pass
    try:
        parent = owner.parent() if hasattr(owner, "parent") else None
        if parent is not None and hasattr(parent, "screen_index"):
            context["parent_screen_index"] = getattr(parent, "screen_index")
    except Exception:
        logger.debug("[THREADING] Failed to describe timer callable context", exc_info=True)
    return context


class _GapTrackedTimer(QTimer):
    """Recurring QTimer whose gap oracle restarts with its countdown.

    ``start()`` and ``setInterval()`` (which restarts an active timer) begin a
    new expected period. Measuring the next fire from the previous *natural*
    fire instead reported manual rotation rebases and pause/resume as UI-thread
    stalls (R-87's 172,987 ms ``_on_rotation_timer`` warnings).

    ``deleteLater()`` releases the callback payload *before* queuing deletion.
    The callback usually holds the timer's parent (its owner) strongly; left to
    the deferred delete, the last owner reference would drop inside the timer's
    own C++ destructor, so the owner's destructor would delete this
    half-destroyed child again (a native abort in the next nested event loop).
    """

    _srpss_gap_epoch_reset: Optional[Callable[[], None]] = None
    _srpss_release_callback: Optional[Callable[[], None]] = None

    def deleteLater(self) -> None:  # noqa: N802 - Qt override
        release = self._srpss_release_callback
        self._srpss_release_callback = None
        if release is not None:
            release()
        # Releasing the callback may have dropped the owner's last reference,
        # and deleting the owner deletes this child with it.
        if shiboken6.isValid(self):
            super().deleteLater()

    def _reset_gap_epoch(self) -> None:
        reset = self._srpss_gap_epoch_reset
        if reset is not None:
            reset()

    def start(self, *args) -> None:  # noqa: D401 - Qt override
        self._reset_gap_epoch()
        super().start(*args)

    def setInterval(self, *args) -> None:  # noqa: N802 - Qt override
        self._reset_gap_epoch()
        super().setInterval(*args)


# UI-thread invoker for reliable main thread dispatch
class _UiInvoker(QObject):
    invoke = Signal(object, object, object)

    def __init__(self):
        super().__init__()
        self.invoke.connect(self._on_invoke)

    def _on_invoke(self, func, args, kwargs):
        try:
            _run_tracked_ui_callable(
                func,
                tuple(args or ()),
                dict(kwargs or {}),
                was_queued=True,
            )
        except Exception as e:
            logger.exception("UI invoker callable raised: %s", e)


_ui_invoker: Optional[_UiInvoker] = None


def _ensure_ui_invoker() -> Optional[_UiInvoker]:
    global _ui_invoker
    try:
        app = QCoreApplication.instance()
        if app is None or QCoreApplication.closingDown():
            logger.debug("run_on_ui_thread: Qt event loop is unavailable")
            return None
        if _ui_invoker is None:
            inv = _UiInvoker()
            inv.moveToThread(app.thread())
            _ui_invoker = inv
        return _ui_invoker
    except Exception as e:
        logger.exception("Failed to initialize UI invoker: %s", e)
        return None


class TaskPriority(Enum):
    """Task priority levels"""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


class ThreadPoolType(Enum):
    """Thread pool types for screensaver workloads"""
    IO = "io"               # File I/O, network operations, RSS feeds
    COMPUTE = "compute"     # Image processing, transitions


@dataclass
class TaskResult:
    """Container for task execution results"""
    success: bool
    result: Any = None
    error: Optional[Exception] = None
    execution_time: float = 0.0
    task_id: Optional[str] = None


class Task:
    """Wrapper for executable tasks with metadata."""

    def __init__(
        self,
        func: Callable,
        *args,
        task_id: str = None,
        priority: TaskPriority = TaskPriority.NORMAL,
        category: str = "uncategorized",
        **kwargs,
    ):
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.task_id = task_id or f"task_{id(self)}"
        self.priority = priority
        self.category = str(category or "uncategorized")
        self.created_at = time.time()
        self.future: Optional[Future] = None
        _owner, owner_class, owner_id, generation = _callable_runtime_identity(func)
        self.owner_class = owner_class
        self.owner_id = owner_id
        self.runtime_generation = generation

    def __lt__(self, other):
        return self.priority.value > other.priority.value


class ThreadManager:
    """
    Centralized thread manager for screensaver application.
    
    Features:
    - Separate IO and COMPUTE thread pools
    - Task prioritization and result handling
    - Resource cleanup integration
    - UI thread dispatch utilities
    - Lock-free statistics
    """
    _app_shared_manager: Optional["ThreadManager"] = None
    _app_shared_lock = threading.RLock()
    _max_task_categories = 64
    _max_task_category_length = 80
    supports_persistent_compute_lanes = True

    @classmethod
    def set_app_shared(cls, manager: Optional["ThreadManager"]) -> Optional["ThreadManager"]:
        """Register the app-shared ThreadManager used by runtime/helper fallback paths."""
        with cls._app_shared_lock:
            cls._app_shared_manager = manager
            return cls._app_shared_manager

    @classmethod
    def get_app_shared(cls) -> Optional["ThreadManager"]:
        """Return the currently registered app-shared ThreadManager, if any."""
        with cls._app_shared_lock:
            manager = cls._app_shared_manager
            if manager is not None and getattr(manager, "_shutdown", False):
                cls._app_shared_manager = None
                return None
            return manager

    @classmethod
    def require_app_shared(cls) -> "ThreadManager":
        """Return the registered app-shared ThreadManager or fail loudly.

        Helper sites (Settings tabs, Guided Setup, Gmail) never build private
        managers: the runtime engine registers one for its generation, and a
        Settings-only (CONFIG) session's dialog registers its own helper manager
        for its lifetime (``SettingsDialog._register_config_helper_threads``).
        """
        manager = cls.get_app_shared()
        if manager is None:
            raise RuntimeError(
                "No app-shared ThreadManager is registered; the runtime engine or "
                "the Settings dialog owns it"
            )
        return manager

    @classmethod
    def get_or_create_app_shared(
        cls,
        *,
        resource_manager: Optional[Any] = None,
        config: Optional[Dict[ThreadPoolType, int]] = None,
    ) -> "ThreadManager":
        """Return the app-shared ThreadManager, creating one if necessary."""
        with cls._app_shared_lock:
            manager = cls._app_shared_manager
            if manager is None or getattr(manager, "_shutdown", False):
                manager = cls(config=config, resource_manager=resource_manager)
                cls._app_shared_manager = manager
            return manager

    @classmethod
    def create_helper_manager(
        cls,
        *,
        resource_manager: Optional[Any] = None,
        io_workers: int = 2,
        compute_workers: int = 1,
    ) -> "ThreadManager":
        """Create a narrow helper manager for small UI-only/background helper tasks."""
        config = {
            ThreadPoolType.IO: max(1, int(io_workers)),
            ThreadPoolType.COMPUTE: max(1, int(compute_workers)),
        }
        return cls(config=config, resource_manager=resource_manager)

    def __init__(self, config: Optional[Dict[ThreadPoolType, int]] = None,
                 resource_manager: Optional[Any] = None, *, terminal_owner: bool = False):
        """
        Initialize thread manager.

        Args:
            config: Dictionary mapping ThreadPoolType to max_workers count
            resource_manager: Optional ResourceManager for cleanup tracking
            terminal_owner: True only for the runtime engine's manager. Its
                shutdown is the process's terminal one and cancels every
                pending ``single_shot`` in the process; any other manager's
                shutdown (a Settings/CONFIG helper) cancels only its own pools,
                never another owner's delayed callbacks.
        """
        self._shutdown = False
        self._terminal_owner = bool(terminal_owner)
        
        # Default configuration for screensaver
        cpu_count = os.cpu_count() or 1
        compute_workers = max(1, cpu_count - 1)
        default_config = {
            ThreadPoolType.IO: 4,        # RSS feeds, file I/O
            ThreadPoolType.COMPUTE: compute_workers,  # Image processing
        }
        self.config = {**default_config, **(config or {})}
        
        self._executors: Dict[ThreadPoolType, ThreadPoolExecutor] = {}
        self._active_tasks: Dict[str, Task] = {}
        # Active ownership, category totals, and public pool totals describe
        # one task lifecycle. Keep them under one authority so admission and
        # terminal updates are atomic and do not acquire three independent
        # locks for every short-lived task.
        self._task_accounting_lock = threading.RLock()
        self._active_tasks_lock = self._task_accounting_lock
        self._category_stats_lock = self._task_accounting_lock
        self._category_stats: Dict[str, Dict[str, int]] = {}
        self._diagnostic_lock = threading.Lock()
        self._diagnostic_pools: Dict[str, Dict[str, Any]] = {
            pool_type.value: {
                "worker_active": 0,
                "tasks_started": 0,
                "tasks_finished": 0,
                "callbacks_active": 0,
                "callbacks_delivered": 0,
                "callbacks_failed": 0,
                "queue_wait_ms_total": 0.0,
                "queue_wait_ms_max": 0.0,
                "execution_ms_total": 0.0,
                "execution_ms_max": 0.0,
                "callback_ms_total": 0.0,
                "callback_ms_max": 0.0,
                "last_task_category": "<none>",
                "last_task": "<none>",
                "last_queue_wait_ms": 0.0,
                "last_execution_ms": 0.0,
                "last_callback": "<none>",
                "last_callback_ms": 0.0,
            }
            for pool_type in ThreadPoolType
        }
        self._stats = {pool_type: {'submitted': 0, 'completed': 0, 'failed': 0} 
                      for pool_type in ThreadPoolType}
        self._stats_lock = self._task_accounting_lock
        
        self._resource_manager = resource_manager
        self._resource_id = None
        self._compute_lane_lock = threading.RLock()
        self._compute_lane_scheduler = None
        self._affinity_lane_lock = threading.RLock()
        self._affinity_lane_scheduler = None
        # Named single-thread workers for owners that must not share the
        # thread-affine worker above (PW-02: Media queries/commands).
        self._dedicated_affinity_schedulers: Dict[str, Any] = {}
        self._background_task_lock = threading.RLock()
        self._background_task_scheduler = None
        
        # Initialize pools
        self._initialize_pools()
        
        logger.info("ThreadManager initialized with IO=%d, COMPUTE=%d workers",
                   self.config[ThreadPoolType.IO], self.config[ThreadPoolType.COMPUTE])
        
        # Instrumentation: log stack trace when new ThreadManager is created
        # This helps identify code paths creating rogue managers that prevent clean exit
        if is_perf_metrics_enabled():
            import traceback
            stack = ''.join(traceback.format_stack()[:-1])  # Exclude this call itself
            logger.info("[PERF] [THREADING] ThreadManager instantiated from:\n%s", stack)

    def _initialize_pools(self):
        """Initialize thread pools based on configuration."""
        for pool_type, max_workers in self.config.items():
            try:
                executor = ThreadPoolExecutor(
                    max_workers=max_workers,
                    thread_name_prefix=f"{pool_type.value}_pool"
                )
                
                # Register with resource manager if available
                if self._resource_manager:
                    try:
                        from core.resources.types import ResourceType
                        self._resource_manager.register(
                            executor,
                            ResourceType.THREAD_POOL,
                            f"Thread pool for {pool_type.value}",
                            cleanup_handler=lambda e: e.shutdown(wait=True),
                            pool_type=pool_type.value
                        )
                    except Exception as e:
                        logger.debug("Could not register executor: %s", e)
                
                self._executors[pool_type] = executor
                logger.info(f"Initialized {pool_type.value} pool with {max_workers} workers")
            except Exception as e:
                logger.error(f"Failed to initialize {pool_type.value} pool: %s", e)
                self.shutdown()
                raise RuntimeError(f"Failed to initialize {pool_type.value} thread pool")

    def submit_task(self, pool_type: ThreadPoolType, func: Callable, *args,
                   task_id: str = None, priority: TaskPriority = TaskPriority.NORMAL,
                   callback: Callable[[TaskResult], None] = None,
                   category: str = "uncategorized", **kwargs) -> str:
        """
        Submit a task to the specified thread pool.
        
        Args:
            pool_type: Which thread pool to use
            func: Function to execute
            *args: Positional arguments for func
            task_id: Optional unique identifier
            priority: Task priority
            callback: Optional callback for result
            category: Stable diagnostics category. This passive metadata never
                affects scheduling.
            **kwargs: Keyword arguments for func
        
        Returns:
            str: Task ID for tracking
        """
        if self._shutdown:
            raise RuntimeError("Thread manager is shut down")
        
        task = Task(
            func,
            *args,
            task_id=task_id,
            priority=priority,
            category=category,
            **kwargs,
        )
        task.pool_type = pool_type
        executor = self._executors[pool_type]
        
        def wrapped_func():
            queue_wait_ms = max(0.0, (time.time() - task.created_at) * 1000.0)
            start_time = time.time()
            outcome = "failed"
            pool_diag = self._diagnostic_pools[pool_type.value]
            with self._diagnostic_lock:
                pool_diag["worker_active"] += 1
                pool_diag["tasks_started"] += 1
                pool_diag["queue_wait_ms_total"] += queue_wait_ms
                pool_diag["queue_wait_ms_max"] = max(
                    float(pool_diag["queue_wait_ms_max"]),
                    queue_wait_ms,
                )
                pool_diag["last_task_category"] = task.category
                pool_diag["last_task"] = _callable_debug_name(task.func)
                pool_diag["last_queue_wait_ms"] = queue_wait_ms
            if _category_queue_wait_enabled():
                self._note_category_queue_wait(task.category, queue_wait_ms)
            try:
                result = task.func(*task.args, **task.kwargs)
                execution_time = time.time() - start_time
                task_result = TaskResult(
                    success=True,
                    result=result,
                    execution_time=execution_time,
                    task_id=task.task_id
                )
                outcome = "completed"
            except ExpectedTaskCancellation as e:
                execution_time = time.time() - start_time
                task_result = TaskResult(
                    success=False,
                    error=e,
                    execution_time=execution_time,
                    task_id=task.task_id
                )
                logger.warning(
                    "Task %s cancelled by lifecycle: %s (pool=%s category=%s func=%s)",
                    task.task_id,
                    str(e),     # the text: a handler that keeps its last record must not keep the worker's frames
                    pool_type.value,
                    task.category,
                    _callable_debug_name(task.func),
                    extra=_task_log_extra(task.category, sidecar_only=True),
                )
                outcome = "cancelled"
            except Exception as e:
                execution_time = time.time() - start_time
                task_result = TaskResult(
                    success=False,
                    error=e,
                    execution_time=execution_time,
                    task_id=task.task_id
                )
                logger.error(
                    "Task %s failed: %r (pool=%s category=%s func=%s)",
                    task.task_id,
                    e,
                    pool_type.value,
                    task.category,
                    _callable_debug_name(task.func),
                    exc_info=True,
                    extra=_task_log_extra(task.category),
                )
                outcome = "failed"
            finally:
                self._unregister_active_task(task.task_id, outcome=outcome)

            execution_ms = execution_time * 1000.0
            with self._diagnostic_lock:
                pool_diag["tasks_finished"] += 1
                pool_diag["execution_ms_total"] += execution_ms
                pool_diag["execution_ms_max"] = max(
                    float(pool_diag["execution_ms_max"]),
                    execution_ms,
                )
                pool_diag["last_execution_ms"] = execution_ms

            try:
                # Execute callback on the worker by contract.
                if callback:
                    callback_label = _callable_debug_name(callback)
                    callback_started = time.perf_counter()
                    callback_failed = False
                    with self._diagnostic_lock:
                        pool_diag["callbacks_active"] += 1
                        pool_diag["last_callback"] = callback_label
                    try:
                        callback(task_result)
                    except Exception as e:
                        callback_failed = True
                        logger.exception(
                            "Callback for task %s failed: %s "
                            "(pool=%s func=%s callback=%s execution_ms=%.2f)",
                            task.task_id,
                            e,
                            pool_type.value,
                            _callable_debug_name(task.func),
                            callback_label,
                            execution_ms,
                        )
                    finally:
                        callback_ms = (
                            time.perf_counter() - callback_started
                        ) * 1000.0
                        with self._diagnostic_lock:
                            pool_diag["callbacks_active"] = max(
                                0,
                                int(pool_diag["callbacks_active"]) - 1,
                            )
                            pool_diag["callbacks_delivered"] += 1
                            if callback_failed:
                                pool_diag["callbacks_failed"] += 1
                            pool_diag["callback_ms_total"] += callback_ms
                            pool_diag["callback_ms_max"] = max(
                                float(pool_diag["callback_ms_max"]),
                                callback_ms,
                            )
                            pool_diag["last_callback"] = callback_label
                            pool_diag["last_callback_ms"] = callback_ms
                return task_result
            finally:
                with self._diagnostic_lock:
                    pool_diag["worker_active"] = max(
                        0,
                        int(pool_diag["worker_active"]) - 1,
                    )
        
        # Active-task bookkeeping is authoritative at submit time. Register before
        # the executor can run a fast task and unregister itself.
        self._register_active_task(task)
        try:
            future = executor.submit(wrapped_func)
        except Exception:
            self._unregister_active_task(
                task.task_id,
                outcome="rejected",
                undo_pool_submission=True,
            )
            raise
        task.future = future
        
        # ThreadManager's active-task registry is the sole task/future lifetime
        # authority.  Mirroring every short-lived Future into ResourceManager
        # duplicated ownership metadata and weakref/UUID allocation on the
        # highest-rate path without adding cleanup or lifecycle information.

        if is_verbose_logging():
            logger.debug(f"Submitted task {task.task_id} to {pool_type.value} pool")
        return task.task_id

    def submit_io_task(self, func: Callable, *args, **kwargs) -> str:
        """Convenience method for IO pool submissions"""
        return self.submit_task(ThreadPoolType.IO, func, *args, **kwargs)

    def submit_compute_task(self, func: Callable, *args, **kwargs) -> str:
        """Convenience method for COMPUTE pool submissions.

        This is primarily used for CPU-heavy work such as image processing
        and pre-scaling so callers do not need to reference ThreadPoolType
        directly.
        """
        return self.submit_task(ThreadPoolType.COMPUTE, func, *args, **kwargs)

    def submit_background_task(
        self,
        func: Callable,
        *args,
        task_id: str | None = None,
        callback: Callable[[Any], None] | None = None,
        category: str = "background",
        **kwargs,
    ) -> str:
        """Submit best-effort CPU work to one lazy OS-demoted serial lane.

        This is intentionally *not* another generic executor.  On Windows the
        lane installs a below-normal native thread priority and disables
        dynamic priority boosts before running work.  It exists for speculative
        work that may be delayed without changing product semantics.
        """
        if self._shutdown:
            raise RuntimeError("Thread manager is shut down")

        def _invoke():
            return func(*args, **kwargs)

        _owner, owner_class, owner_id, generation = _callable_runtime_identity(func)
        del _owner
        with self._background_task_lock:
            scheduler = self._background_task_scheduler
            if scheduler is None:
                from core.threading.background_tasks import BackgroundTaskScheduler

                scheduler = BackgroundTaskScheduler(max_pending=1)
                self._background_task_scheduler = scheduler
        resolved_task_id = task_id or f"background_{id(func)}_{time.time_ns()}"
        return scheduler.submit(
            _invoke,
            callback=callback,
            task_id=resolved_task_id,
            category=category,
            runtime_generation=generation,
            owner_class=owner_class,
            owner_id=owner_id,
        )

    def create_compute_lane(
        self,
        worker: Callable[[Any], Any],
        callback: Callable[..., None],
        *,
        lane_id: str,
        category: str,
        runtime_generation: object | None = None,
    ):
        """Create a bounded high-frequency lane without per-step Futures.

        The lane scheduler is a distinct, lazily-created process service. Its
        sleeping workers never occupy the general COMPUTE executor, while each
        logical step remains visible in lane diagnostics and lifecycle owner
        snapshots.
        """

        if self._shutdown:
            raise RuntimeError("Cannot create a compute lane after shutdown")
        from core.threading.compute_lanes import ComputeLaneScheduler

        with self._compute_lane_lock:
            scheduler = self._compute_lane_scheduler
            if scheduler is None:
                scheduler = ComputeLaneScheduler(
                    worker_count=min(
                        2,
                        max(1, int(self.config[ThreadPoolType.COMPUTE])),
                    )
                )
                self._compute_lane_scheduler = scheduler

        owner, owner_class, owner_id, inferred_generation = (
            _callable_runtime_identity(worker)
        )
        del owner
        generation = (
            runtime_generation
            if runtime_generation is not None
            else inferred_generation
        )
        return scheduler.register_lane(
            lane_id=lane_id,
            category=category,
            worker=worker,
            callback=callback,
            runtime_generation=generation,
            owner_class=owner_class,
            owner_id=owner_id,
        )

    def create_affinity_lane(
        self,
        *,
        lane_id: str,
        category: str,
        runtime_generation: object | None = None,
        owner: object | None = None,
        worker: str | None = None,
    ):
        """Create a logical lane on the process-owned thread-affinity worker.

        Use this only for retained native resources whose create/mutate/release
        operations must execute on one OS thread (for example COM/WinRT
        subscription objects). The lane is event-driven and owns no cadence.

        ``worker`` names a separate lazy single-thread worker instead of the
        shared one, for serial work that must neither share that thread nor
        queue behind the FIFO IO pool (PW-02: the Media runtime lane). Each
        named worker is created once, idles on a condition, and is shut down
        with this manager.
        """

        if self._shutdown:
            raise RuntimeError("Cannot create an affinity lane after shutdown")
        from core.threading.affinity_lanes import AffinityLaneScheduler

        with self._affinity_lane_lock:
            if self._shutdown:
                raise RuntimeError("Cannot create an affinity lane after shutdown")
            if worker:
                worker_name = str(worker)
                scheduler = self._dedicated_affinity_schedulers.get(worker_name)
                if scheduler is None:
                    scheduler = AffinityLaneScheduler(
                        thread_name=f"affinity_io_lane:{worker_name}"
                    )
                    self._dedicated_affinity_schedulers[worker_name] = scheduler
            else:
                scheduler = self._affinity_lane_scheduler
                if scheduler is None:
                    scheduler = AffinityLaneScheduler()
                    self._affinity_lane_scheduler = scheduler

        owner_class = type(owner).__name__ if owner is not None else None
        owner_id = id(owner) if owner is not None else None
        generation = runtime_generation
        if generation is None and owner is not None:
            generation = getattr(owner, "_runtime_generation", None)
        return scheduler.register_lane(
            lane_id=lane_id,
            category=category,
            runtime_generation=generation,
            owner_class=owner_class,
            owner_id=owner_id,
        )

    def get_task_result(self, task_id: str, timeout: Optional[float] = None) -> TaskResult:
        """Get the result of a specific task"""
        with self._active_tasks_lock:
            task = self._active_tasks.get(task_id)
        if not task:
            raise KeyError(f"Task {task_id} not found")
        try:
            return task.future.result(timeout=timeout)
        except TimeoutError:
            raise TimeoutError(f"Task {task_id} did not complete within {timeout}s")

    def cancel_task(self, task_id: str) -> bool:
        """Attempt to cancel a task"""
        with self._active_tasks_lock:
            task = self._active_tasks.get(task_id)
        if task and task.future:
            cancelled = task.future.cancel()
            if cancelled:
                self._unregister_active_task(task_id, outcome="cancelled")
                logger.info(f"Cancelled task {task_id}")
            return cancelled
        return False

    def get_active_tasks(self) -> List[str]:
        """Get list of currently active task IDs"""
        with self._active_tasks_lock:
            return list(self._active_tasks.keys())

    def get_pool_stats(self) -> Dict[str, Dict[str, int]]:
        """Get statistics for all thread pools"""
        with self._stats_lock:
            return {
                pool_type.value: stats.copy()
                for pool_type, stats in self._stats.items()
            }

    def get_task_category_stats(self) -> Dict[str, Dict[str, int]]:
        """Return an authoritative passive snapshot of task counts by category."""
        with self._category_stats_lock:
            return {
                category: counts.copy()
                for category, counts in sorted(self._category_stats.items())
            }

    def get_diagnostic_snapshot(self) -> Dict[str, Any]:
        """Return bounded passive queue, worker, callback and UI-delivery counters."""
        with self._diagnostic_lock:
            pools = {
                pool_name: values.copy()
                for pool_name, values in self._diagnostic_pools.items()
            }
        for pool_type, executor in self._executors.items():
            queue_depth = -1
            try:
                queue_depth = int(executor._work_queue.qsize())
            except Exception:
                pass
            pools.setdefault(pool_type.value, {})["queue_depth"] = queue_depth
        with _ui_diagnostic_lock:
            ui = dict(_ui_diagnostics)
        scheduler = self._compute_lane_scheduler
        return {
            "pools": pools,
            "ui": ui,
            "compute_lanes": (
                scheduler.diagnostic_snapshot()
                if scheduler is not None
                else {
                    "worker_threads": 0,
                    "worker_active": 0,
                    "queue_depth": 0,
                    "registered_lanes": 0,
                    "logical_steps_completed": 0,
                }
            ),
            "affinity_lanes": (
                self._affinity_lane_scheduler.diagnostic_snapshot()
                if self._affinity_lane_scheduler is not None
                else {
                    "worker_threads": 0,
                    "worker_active": 0,
                    "queue_depth": 0,
                    "registered_lanes": 0,
                    "tasks_completed": 0,
                }
            ),
            "dedicated_affinity_lanes": {
                name: scheduler.diagnostic_snapshot()
                for name, scheduler in tuple(
                    self._dedicated_affinity_schedulers.items()
                )
            },
            "background_cpu": (
                self._background_task_scheduler.diagnostic_snapshot()
                if self._background_task_scheduler is not None
                else {
                    "worker_threads": 0,
                    "worker_active": 0,
                    "queue_depth": 0,
                    "tasks_completed": 0,
                    "priority_applied": False,
                    "priority_mode": "not_started",
                }
            ),
            # Process-wide blocking listeners (``listener_threads``: one thread per open source, e.g. the visualizer
            # engine's wake pipe); not this manager's to stop: each ends when its owner closes the source.
            "listeners": _listener_snapshot(),
        }

    def get_lifecycle_ownership_snapshot(self) -> Dict[str, Any]:
        """Return active task and queued-UI ownership grouped by generation."""

        with self._active_tasks_lock:
            tasks = tuple(
                {
                    "task_id": task.task_id,
                    "category": task.category,
                    "pool": getattr(getattr(task, "pool_type", None), "value", None),
                    "owner_class": task.owner_class,
                    "owner_id": task.owner_id,
                    "runtime_generation": task.runtime_generation,
                }
                for task in self._active_tasks.values()
            )
        scheduler = self._compute_lane_scheduler
        if scheduler is not None:
            tasks = tasks + scheduler.lifecycle_work_snapshot()
        affinity_scheduler = self._affinity_lane_scheduler
        if affinity_scheduler is not None:
            tasks = tasks + affinity_scheduler.lifecycle_work_snapshot()
        for dedicated in tuple(self._dedicated_affinity_schedulers.values()):
            tasks = tasks + dedicated.lifecycle_work_snapshot()
        background_scheduler = self._background_task_scheduler
        if background_scheduler is not None:
            tasks = tasks + background_scheduler.lifecycle_work_snapshot()
        with _ui_diagnostic_lock:
            ui = {
                "queue_depth": int(_ui_diagnostics["queue_depth"]),
                "queued_by_generation": dict(
                    _ui_diagnostics["queued_by_generation"]
                ),
                "scheduled_single_shots": int(
                    _ui_diagnostics["scheduled_single_shots"]
                ),
                "scheduled_single_shots_by_generation": dict(
                    _ui_diagnostics["scheduled_single_shots_by_generation"]
                ),
                "scheduled_single_shot_owners": {
                    key: dict(owners)
                    for key, owners in _ui_diagnostics["scheduled_single_shot_owners"].items()
                },
            }
        return {"active_tasks": tasks, "ui": ui}

    def shutdown(self, wait: bool = True, timeout: Optional[float] = None) -> bool:
        """
        Shutdown all thread pools and clean up resources.
        
        Args:
            wait: Whether to wait for active tasks
            timeout: Maximum time to wait
        """
        logger.info("Shutting down thread manager...")
        
        if self._shutdown:
            complete = True
            scheduler = self._compute_lane_scheduler
            if scheduler is not None:
                compute_complete = bool(scheduler.shutdown(wait=wait, timeout=timeout))
                complete = complete and compute_complete
                if compute_complete:
                    self._compute_lane_scheduler = None
            affinity_scheduler = self._affinity_lane_scheduler
            if affinity_scheduler is not None:
                affinity_complete = bool(
                    affinity_scheduler.shutdown(wait=wait, timeout=timeout)
                )
                complete = complete and affinity_complete
                if affinity_complete:
                    self._affinity_lane_scheduler = None
            complete = (
                self._shutdown_dedicated_affinity_schedulers(wait=wait, timeout=timeout)
                and complete
            )
            background_scheduler = self._background_task_scheduler
            if background_scheduler is not None:
                background_complete = bool(
                    background_scheduler.shutdown(wait=wait, timeout=timeout)
                )
                complete = complete and background_complete
                if background_complete:
                    self._background_task_scheduler = None
            return complete
        self._shutdown = True
        # ``single_shot`` callbacks are process-wide and owned by their runtime
        # generation, not by a manager: only the terminal owner cancels them all.
        if self._terminal_owner:
            try:
                self.cancel_all_scheduled_single_shots()
            except RuntimeError:
                logger.debug(
                    "ThreadManager delayed-callback cancellation was not on the UI thread"
                )
        with self.__class__._app_shared_lock:
            if self.__class__._app_shared_manager is self:
                self.__class__._app_shared_manager = None

        scheduler = self._compute_lane_scheduler
        lane_shutdown_complete = True
        if scheduler is not None:
            try:
                lane_shutdown_complete = bool(
                    scheduler.shutdown(wait=wait, timeout=timeout)
                )
            except Exception:
                logger.exception("Compute lane scheduler shutdown failed")
                lane_shutdown_complete = False
            if lane_shutdown_complete:
                self._compute_lane_scheduler = None

        affinity_shutdown_complete = True
        affinity_scheduler = self._affinity_lane_scheduler
        if affinity_scheduler is not None:
            try:
                affinity_shutdown_complete = bool(
                    affinity_scheduler.shutdown(wait=wait, timeout=timeout)
                )
            except Exception:
                logger.exception("Affinity lane scheduler shutdown failed")
                affinity_shutdown_complete = False
            if affinity_shutdown_complete:
                self._affinity_lane_scheduler = None
        affinity_shutdown_complete = (
            self._shutdown_dedicated_affinity_schedulers(wait=wait, timeout=timeout)
            and affinity_shutdown_complete
        )

        background_shutdown_complete = True
        background_scheduler = self._background_task_scheduler
        if background_scheduler is not None:
            try:
                background_shutdown_complete = bool(
                    background_scheduler.shutdown(wait=wait, timeout=timeout)
                )
            except Exception:
                logger.exception("Background task scheduler shutdown failed")
                background_shutdown_complete = False
            if background_shutdown_complete:
                self._background_task_scheduler = None
        
        # Cancel active tasks
        with self._active_tasks_lock:
            active_ids = list(self._active_tasks.keys())
        if active_ids:
            logger.info("Cancelling %d active tasks before shutdown: %s", len(active_ids), active_ids)
        for task_id in active_ids:
            self.cancel_task(task_id)
        
        if wait and timeout is not None:
            with self._active_tasks_lock:
                futures = [
                    task.future for task in self._active_tasks.values()
                    if task.future is not None
                ]
            if futures:
                done, not_done = wait_futures(futures, timeout=max(0.0, float(timeout)))
                if not_done:
                    with self._active_tasks_lock:
                        stuck_ids = [
                            task.task_id for task in self._active_tasks.values()
                            if task.future in not_done
                        ]
                    logger.warning(
                        "ThreadManager shutdown timed out after %.1fs with %d active tasks: %s",
                        float(timeout),
                        len(not_done),
                        stuck_ids,
                    )
                    for future in not_done:
                        future.cancel()
                    wait = False

        # Shutdown executors
        for pool_type, executor in self._executors.items():
            try:
                with self._active_tasks_lock:
                    pool_active = [t.task_id for t in self._active_tasks.values()
                                   if getattr(t, 'pool_type', None) == pool_type]
                if pool_active:
                    logger.info("Pool %s has %d pending tasks during shutdown: %s",
                                pool_type.value, len(pool_active), pool_active)
                logger.debug(f"Shutting down {pool_type.value} pool...")
                # FIX: cancel_futures added in Python 3.9, handle older versions
                try:
                    executor.shutdown(wait=wait, cancel_futures=not wait)
                except TypeError:
                    # Python < 3.9 doesn't support cancel_futures parameter
                    executor.shutdown(wait=wait)
                    logger.debug("Using Python < 3.9 shutdown (no cancel_futures)")
            except Exception as e:
                logger.error(f"Error shutting down {pool_type.value} pool: {e}")
        
        # Clear executors to release references
        self._executors.clear()
        with self._active_tasks_lock:
            self._active_tasks.clear()
        
        if (
            not lane_shutdown_complete
            or not affinity_shutdown_complete
            or not background_shutdown_complete
        ):
            logger.critical(
                "Thread manager shutdown retained lane workers or native resources "
                "(compute_complete=%s affinity_complete=%s background_complete=%s); "
                "lifecycle accounting remains armed until ownership drains",
                lane_shutdown_complete,
                affinity_shutdown_complete,
                background_shutdown_complete,
            )
            return False
        logger.info("Thread manager shut down complete")
        return True

    def _register_active_task(self, task: Task) -> None:
        """Synchronously register an in-flight task so bookkeeping is immediately authoritative."""
        with self._task_accounting_lock:
            self._active_tasks[task.task_id] = task
            category = task.category.strip()[: self._max_task_category_length] or "uncategorized"
            if (
                category not in self._category_stats
                and len(self._category_stats) >= self._max_task_categories - 1
            ):
                category = "other"
            task.category = category
            counts = self._category_stats.setdefault(
                category,
                {
                    "submitted": 0,
                    "completed": 0,
                    "failed": 0,
                    "cancelled": 0,
                    "rejected": 0,
                    "active": 0,
                },
            )
            counts["submitted"] += 1
            counts["active"] += 1
            pool_counts = self._stats.get(getattr(task, "pool_type", None))
            if pool_counts is not None:
                pool_counts["submitted"] += 1

    def _shutdown_dedicated_affinity_schedulers(
        self, *, wait: bool, timeout: Optional[float]
    ) -> bool:
        complete = True
        for name, scheduler in tuple(self._dedicated_affinity_schedulers.items()):
            try:
                worker_complete = bool(scheduler.shutdown(wait=wait, timeout=timeout))
            except Exception:
                logger.exception("Dedicated affinity worker shutdown failed: %s", name)
                worker_complete = False
            if worker_complete:
                self._dedicated_affinity_schedulers.pop(name, None)
            complete = complete and worker_complete
        return complete

    def _note_category_queue_wait(self, category: str, queue_wait_ms: float) -> None:
        """Diagnostics only: attribute executor queue wait to the task category."""

        with self._category_stats_lock:
            counts = self._category_stats.get(category)
            if counts is None:
                return
            counts["queue_wait_ms_total"] = (
                float(counts.get("queue_wait_ms_total", 0.0)) + queue_wait_ms
            )
            counts["queue_wait_ms_max"] = max(
                float(counts.get("queue_wait_ms_max", 0.0)), queue_wait_ms
            )

    def _unregister_active_task(
        self,
        task_id: str,
        *,
        outcome: str | None = None,
        undo_pool_submission: bool = False,
    ) -> None:
        """Synchronously remove an in-flight task from the authoritative registry."""
        with self._task_accounting_lock:
            task = self._active_tasks.pop(task_id, None)
            if task is None:
                return
            counts = self._category_stats.get(task.category)
            if counts is not None:
                counts["active"] = max(0, int(counts.get("active", 0)) - 1)
                if outcome in {"completed", "failed", "cancelled", "rejected"}:
                    counts[outcome] = int(counts.get(outcome, 0)) + 1
            pool_counts = self._stats.get(getattr(task, "pool_type", None))
            if pool_counts is not None:
                if undo_pool_submission:
                    pool_counts["submitted"] = max(
                        0,
                        int(pool_counts["submitted"]) - 1,
                    )
                elif outcome in {"completed", "failed"}:
                    pool_counts[outcome] = int(pool_counts[outcome]) + 1

    # Internal: pool statistics ------------------------------------------
    def _record_pool_stat(
        self,
        pool_type: ThreadPoolType,
        kind: str,
        *,
        delta: int = 1,
    ) -> None:
        """Update low-rate public counters without creating GUI work."""
        with self._stats_lock:
            counts = self._stats.get(pool_type)
            if counts is not None and kind in counts:
                counts[kind] = max(0, int(counts[kind]) + int(delta))

    def _gather_stats(self) -> Dict[str, Dict[str, Any]]:
        info: Dict[str, Dict[str, Any]] = {}
        try:
            with self._stats_lock:
                for pool_type, executor in self._executors.items():
                    info[pool_type.value] = {
                        'max_workers': executor._max_workers,
                        'stats': self._stats[pool_type].copy()
                    }
        except Exception as e:
            logger.debug("get_pool_info failed: %s", e)
            with self._stats_lock:
                info = {
                    pool.value: self._stats[pool].copy()
                    for pool in ThreadPoolType
                }
        return info

    def get_stats_snapshot(self) -> Dict[str, Dict[str, Any]]:
        """Return a current thread-pool statistics snapshot."""
        return self._gather_stats()

    # UI dispatch utilities ----------------------------------------------
    @staticmethod
    def run_on_ui_thread(func: Callable, *args, **kwargs) -> bool:
        """Dispatch a callable to the Qt UI thread and report admission."""
        try:
            app = QCoreApplication.instance()
            if app is None or QCoreApplication.closingDown():
                logger.debug("run_on_ui_thread called without a live Qt event loop")
                return False
            _owner, _owner_class, _owner_id, generation = (
                _callable_runtime_identity(func)
            )
            if _ui_generation_cancelled(generation):
                logger.debug(
                    "Rejected retired-generation UI callback generation=%s callback=%s",
                    generation,
                    _callable_debug_name(func),
                )
                return False
            
            if QThread.currentThread() is app.thread():
                _run_tracked_ui_callable(
                    func,
                    tuple(args or ()),
                    dict(kwargs or {}),
                    was_queued=False,
                )
                return True
            
            inv = _ensure_ui_invoker()
            if inv is None:
                raise RuntimeError("UI invoker unavailable")
            _record_ui_queue(func)
            inv.invoke.emit(func, args, kwargs or {})
            return True
        except Exception as e:
            logger.exception("run_on_ui_thread dispatch failed: %s", e)
            return False

    @staticmethod
    def single_shot(
        delay_ms: int, func: Callable, *args, **kwargs
    ) -> SingleShotHandle:
        """Schedule a cancellable, generation-owned UI callback.

        Returns a :class:`SingleShotHandle`; callers that never cancel may ignore
        it. A call that cannot schedule returns an already-cancelled handle.
        """
        handle = SingleShotHandle()
        try:
            app = QCoreApplication.instance()
            if app is None or QCoreApplication.closingDown():
                logger.debug("single_shot ignored without a live Qt event loop")
                handle._settle()
                return handle

            owner, owner_class, owner_id, generation = _callable_runtime_identity(func)
            generation_key = _generation_key(generation)
            weak_method = None
            if owner is not None and getattr(func, "__func__", None) is not None:
                try:
                    weak_method = weakref.WeakMethod(func)
                except TypeError:
                    weak_method = None
            # Keep the callback payload in one mutable holder so cancellation
            # can release closure owners synchronously.  Capturing ``func`` and
            # ``args`` directly in ``_finish`` leaves them reachable through
            # Qt's timeout/destroyed callback graph until cyclic GC, which is
            # too late for the retiring-generation destruction barrier.
            callback_payload = {
                "strong_func": None if weak_method is not None else func,
                "args": tuple(args or ()),
                "kwargs": dict(kwargs or {}),
            }

            def _release_payload() -> None:
                callback_payload["strong_func"] = None
                callback_payload["args"] = ()
                callback_payload["kwargs"] = {}

            # Cancelled before the UI thread creates the timer: drop the payload
            # now; creation below then sees the cancelled handle and skips.
            handle._set_pending_release(_release_payload)
            label = _callable_debug_name(func)
            _record_single_shot_scheduled(generation, label)

            def _create_timer_on_ui() -> None:
                if (
                    not handle.active
                    or not _qt_dispatch_available()
                    or _single_shot_generation_cancelled(generation_key)
                    or _ui_generation_cancelled(generation)
                ):
                    handle._settle()
                    _release_payload()
                    _record_single_shot_delivered(generation, label)
                    return
                try:
                    timer_parent = owner if isinstance(owner, QObject) else app
                    timer = QTimer(timer_parent)
                except Exception:
                    handle._settle()
                    _release_payload()
                    _record_single_shot_delivered(generation, label)
                    raise

                timer.setSingleShot(True)
                timer._runtime_generation = generation
                timer._srpss_owner_class = owner_class
                timer._srpss_owner_id = owner_id
                timer_ref = weakref.ref(timer)
                state = {"finished": False}

                def _finish(*, execute: bool) -> None:
                    if state["finished"]:
                        return
                    state["finished"] = True
                    if not execute:
                        handle._settle()
                    target = (
                        weak_method()
                        if weak_method is not None
                        else callback_payload["strong_func"]
                    )
                    call_args = callback_payload["args"]
                    call_kwargs = callback_payload["kwargs"]
                    _release_payload()
                    current_timer = timer_ref()
                    _unregister_single_shot_timer(
                        generation_key,
                        current_timer,
                    )
                    _record_single_shot_delivered(generation, label)
                    if current_timer is not None:
                        try:
                            current_timer.stop()
                            current_timer.timeout.disconnect()
                        except (RuntimeError, TypeError):
                            pass
                        try:
                            current_timer._srpss_cancel_single_shot = None
                        except RuntimeError:
                            pass
                    if execute and target is not None:
                        ThreadManager.run_on_ui_thread(
                            target,
                            *call_args,
                            **call_kwargs,
                        )
                    if current_timer is not None and _qt_dispatch_available():
                        try:
                            current_timer.deleteLater()
                        except RuntimeError:
                            pass

                def _invoke() -> None:
                    # A handle cancelled off the UI thread may race the timeout;
                    # only a claimed fire executes.
                    _finish(execute=handle._claim_fire())

                def _on_destroyed(*_args: object) -> None:
                    _finish(execute=False)

                def _cancel_from_handle() -> None:
                    if _on_qt_ui_thread():
                        _finish(execute=False)
                    else:
                        ThreadManager.run_on_ui_thread(
                            lambda: _finish(execute=False)
                        )

                timer._srpss_cancel_single_shot = lambda: _finish(execute=False)
                timer.timeout.connect(_invoke)
                timer.destroyed.connect(_on_destroyed)
                if not handle._bind_timer(_cancel_from_handle):
                    _finish(execute=False)
                    return
                if not _register_single_shot_timer(generation_key, timer):
                    _finish(execute=False)
                    return
                try:
                    timer.start(max(0, int(delay_ms)))
                except Exception:
                    _finish(execute=False)
                    raise

            if QThread.currentThread() is app.thread():
                _create_timer_on_ui()
            else:
                def _schedule_on_ui() -> None:
                    try:
                        _create_timer_on_ui()
                    except Exception:
                        logger.exception("single_shot UI timer creation failed")
                # Never tagged with the generation: a retired one's queued turn is thrown away unrun, and this turn is
                # what gives the count back. It refuses a retired generation itself (R-292).
                if not ThreadManager.run_on_ui_thread(_schedule_on_ui):
                    handle._settle()
                    _release_payload()
                    _record_single_shot_delivered(generation, label)
        except Exception as e:
            logger.exception("single_shot failed: %s", e)
            handle._settle()
        return handle

    @staticmethod
    def cancel_scheduled_single_shots(runtime_generation: object) -> int:
        """Synchronously cancel all delayed callbacks for one retired runtime."""

        app = QCoreApplication.instance()
        if app is None:
            return 0
        if QThread.currentThread() is not app.thread():
            raise RuntimeError(
                "Runtime single-shot cancellation must run on the Qt UI thread"
            )
        key = _generation_key(runtime_generation)
        with _single_shot_registry_lock:
            _cancelled_single_shot_generations.add(key)
            timers = tuple(_single_shot_timers.get(key, ()))
        cancelled = 0
        for timer in timers:
            cancel = getattr(timer, "_srpss_cancel_single_shot", None)
            if callable(cancel):
                cancel()
                cancelled += 1
        _prune_cancelled_single_shot_generation(key)
        return cancelled

    @staticmethod
    def cancel_queued_ui_callbacks(runtime_generation: object) -> int:
        """Reject queued and future UI publications from a retired generation."""

        key = _generation_key(runtime_generation)
        with _ui_diagnostic_lock:
            _cancelled_ui_generations.add(key)
            return int(_ui_diagnostics["queued_by_generation"].get(key, 0))

    @staticmethod
    def cancel_all_scheduled_single_shots() -> int:
        """Cancel every delayed callback while terminal shutdown owns the UI."""

        app = QCoreApplication.instance()
        if app is None:
            return 0
        if QThread.currentThread() is not app.thread():
            raise RuntimeError(
                "Global single-shot cancellation must run on the Qt UI thread"
            )
        with _ui_diagnostic_lock:
            scheduled_keys = tuple(
                _ui_diagnostics["scheduled_single_shots_by_generation"]
            )
        with _single_shot_registry_lock:
            keys = tuple(set(_single_shot_timers).union(scheduled_keys))
            _cancelled_single_shot_generations.update(keys)
            timers = tuple(
                timer
                for group in _single_shot_timers.values()
                for timer in group
            )
        cancelled = 0
        for timer in timers:
            cancel = getattr(timer, "_srpss_cancel_single_shot", None)
            if callable(cancel):
                cancel()
                cancelled += 1
        for key in keys:
            _prune_cancelled_single_shot_generation(key)
        return cancelled

    def schedule_recurring(
        self,
        interval_ms: int,
        func: Callable,
        *args,
        description: Optional[str] = None,
        **kwargs,
    ) -> QTimer:
        """
        Schedule a recurring task on the UI thread.
        
        Args:
            interval_ms: Interval in milliseconds
            func: Function to call
            *args, **kwargs: Arguments for func
        
        Returns:
            QTimer: Timer instance (keep reference to prevent GC)
        """
        if self._shutdown:
            raise RuntimeError("Cannot schedule a recurring timer after shutdown")
        if not _qt_dispatch_available():
            raise RuntimeError(
                "Cannot schedule a recurring timer without a live Qt event loop"
            )
        _last_invoke_ts = [0.0]
        # One mutable holder so terminal retirement can drop the callback (and
        # the owner it usually holds) synchronously; see _GapTrackedTimer.
        callback_payload = {"func": func, "args": args, "kwargs": kwargs}
        timer_desc = description
        if not timer_desc:
            try:
                timer_desc = getattr(func, "__qualname__", None) or func.__name__
            except Exception as e:
                logger.debug("[THREADING] Exception suppressed: %s", e)
                timer_desc = "recurring_timer"

        timer_ref: list[Optional[QTimer]] = [None]

        def _invoke():
            target = callback_payload["func"]
            if target is None:
                return
            try:
                now = time.time()
                if _last_invoke_ts[0] > 0.0:
                    gap_ms = (now - _last_invoke_ts[0]) * 1000.0
                    active_interval_ms = int(interval_ms)
                    timer = timer_ref[0]
                    if timer is not None:
                        try:
                            active_interval_ms = int(timer.interval())
                        except Exception:
                            active_interval_ms = int(interval_ms)
                    # Only warn if gap exceeds 2x the expected interval AND is
                    # significant (>100ms). For slow timers (e.g. 1000ms weather
                    # refresh) a gap of 1007ms is normal jitter, not a problem.
                    # Modal dialogs (settings) also block the event loop, causing
                    # expected gaps that should not spam warnings.
                    threshold_ms = max(100.0, float(active_interval_ms) * 2.0)
                    if gap_ms > threshold_ms and is_perf_metrics_enabled():
                        logger.warning(
                            "[PERF] [TIMER] Large gap for %s: %.2fms (interval=%dms context=%s)",
                            timer_desc,
                            gap_ms,
                            active_interval_ms,
                            _describe_timer_callable_context(target),
                            extra=PERF_NOTICE_EXTRA,
                        )
                _last_invoke_ts[0] = now
                target(
                    *callback_payload["args"],
                    **(callback_payload["kwargs"] or {}),
                )
            except Exception as e:
                logger.exception("Recurring task raised: %s", e)
        
        owner, owner_class, owner_id, runtime_generation = _callable_runtime_identity(func)
        timer_parent = owner if isinstance(owner, QObject) else None
        timer = _GapTrackedTimer(timer_parent)
        timer._runtime_generation = runtime_generation
        timer._srpss_owner_class = owner_class
        timer._srpss_owner_id = owner_id
        timer._srpss_gap_epoch_reset = lambda: _last_invoke_ts.__setitem__(0, 0.0)

        def _release_callback() -> None:
            callback_payload["func"] = None
            callback_payload["args"] = ()
            callback_payload["kwargs"] = {}
            current = timer_ref[0]
            timer_ref[0] = None
            if current is not None and shiboken6.isValid(current):
                try:
                    current.stop()
                    current.timeout.disconnect(_invoke)
                except (RuntimeError, TypeError):
                    pass

        timer._srpss_release_callback = _release_callback
        timer_ref[0] = timer
        timer.setTimerType(recurring_timer_type(interval_ms))
        timer.timeout.connect(_invoke)
        timer.start(max(1, int(interval_ms)))
        
        # Register with resource manager
        if self._resource_manager:
            try:
                from core.resources.types import ResourceType
                self._resource_manager.register(
                    timer,
                    ResourceType.TIMER,
                    f"Recurring timer ({interval_ms}ms) - {timer_desc}",
                    cleanup_handler=lambda t: t.stop(),
                    runtime_generation=runtime_generation,
                    lifetime_scope=(
                        "runtime" if runtime_generation is not None else "process"
                    ),
                    owner_class=owner_class,
                    owner_id=owner_id,
                )
            except Exception as e:
                logger.debug("Could not register timer: %s", e)
        
        return timer
